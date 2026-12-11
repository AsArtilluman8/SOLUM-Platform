package com.solum.engine.physics;

import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;
import com.solum.engine.matter.SolumMatterNative;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Sole scene-side owner of transforms for its explicitly registered physics fixtures.
 *
 * <p>This is a bridge, not a solver: {@link Backend} is authoritative for body state and the
 * bridge only publishes committed snapshots to a renderer sink after fixed simulation steps.
 * It deliberately cannot target an arbitrary scene entity; the caller supplies one owned
 * fixture binding at registration time. A missing, stale, scaled or non-finite snapshot leaves
 * the previous displayed pose intact and reports an exact fail-closed reason.</p>
 */
public final class SolumPhysicsSceneBridge {
    public static final String OWNER = "SolumPhysicsSceneBridge";
    public static final float FIXED_STEP_SECONDS = 1.0f / 60.0f;
    public static final int MAX_SUBSTEPS_PER_ADVANCE = 4;
    public static final float MAX_WALL_DELTA_SECONDS = 0.250f;
    public static final float MAX_BACKLOG_SECONDS = 0.250f;

    public enum BodyKind { DYNAMIC, KINEMATIC, STATIC }
    public enum ContactPhase { BEGIN, STAY, END }
    public enum Status {
        CREATED,
        RUNNING,
        PAUSED,
        BACKEND_UNAVAILABLE,
        WALL_TIME_CAPPED,
        BACKLOG_CAPPED,
        SNAPSHOT_REJECTED_NONFINITE,
        SNAPSHOT_REJECTED_SCALE_OR_SHEAR,
        SNAPSHOT_REJECTED_STALE,
        CONTACT_REJECTED_STALE,
        FIXTURE_REMOVED,
        BACKEND_FAILURE
    }

    /** Native adapter contract. Implementations must expose actual backend state, never a timer. */
    public interface Backend {
        boolean isReady();
        BodyRef createFixture(FixtureSpec spec) throws Exception;
        void destroyBody(BodyRef body) throws Exception;
        void step(float fixedStepSeconds) throws Exception;
        Snapshot readCommittedSnapshot(BodyRef body) throws Exception;
        List<Contact> drainCommittedContacts() throws Exception;
        void queueKinematicTarget(BodyRef body, RigidTransform target) throws Exception;
        void queueStaticRebuild(BodyRef body, RigidTransform target) throws Exception;
    }

    /** The only rendering write endpoint used by this bridge. */
    public interface TransformSink {
        void writePhysicsSnapshot(FixtureBinding binding, Snapshot snapshot);
        void clearPhysicsFixture(FixtureBinding binding);
    }

    /** Read-only downstream event endpoint for VFX/audio/gameplay consumers. */
    public interface ContactSink {
        void onCommittedContacts(List<Contact> contacts, long worldGeneration,
                long snapshotRevision);
    }

    public static final class BodyRef {
        public final long bodyId;
        public final long bodyGeneration;

        public BodyRef(long bodyId, long bodyGeneration) {
            if (bodyId <= 0 || bodyGeneration <= 0) {
                throw new IllegalArgumentException("physics_body_ref_invalid");
            }
            this.bodyId = bodyId;
            this.bodyGeneration = bodyGeneration;
        }
    }

    /** Fixture geometry and entity identity are deliberately separate from authored Matter. */
    public static final class FixtureSpec {
        public final String stableId;
        public final String rendererFixtureId;
        public final BodyKind bodyKind;
        public final RigidTransform initialTransform;
        /** P2 supports only explicit box colliders; unknown collider kinds must not approximate. */
        public final BoxCollider collider;
        /** Authoritative contact surface properties; never inferred from a visual material. */
        public final SolumMatterProfile matterProfile;
        /** Required for dynamic bodies; static/kinematic bodies deliberately have no fake mass. */
        public final SolumBodyMatterBinding dynamicMatterBinding;
        public final SolumBuoyantBox buoyancy;

        public FixtureSpec(String stableId, String rendererFixtureId, BodyKind bodyKind,
                RigidTransform initialTransform, BoxCollider collider,
                SolumMatterProfile matterProfile,
                SolumBodyMatterBinding dynamicMatterBinding) {
            this(stableId,rendererFixtureId,bodyKind,initialTransform,collider,matterProfile,dynamicMatterBinding,null);
        }
        public FixtureSpec(String stableId,String rendererFixtureId,BodyKind bodyKind,
                RigidTransform initialTransform,BoxCollider collider,SolumMatterProfile matterProfile,
                SolumBodyMatterBinding dynamicMatterBinding,SolumBuoyantBox buoyancy) {
            if (!validStableId(stableId) || !validStableId(rendererFixtureId)
                    || bodyKind == null || initialTransform == null || collider == null
                    || matterProfile == null) {
                throw new IllegalArgumentException("physics_fixture_spec_invalid");
            }
            if (bodyKind == BodyKind.DYNAMIC && dynamicMatterBinding == null) {
                throw new IllegalArgumentException("physics_dynamic_matter_binding_required");
            }
            if (dynamicMatterBinding != null && dynamicMatterBinding.profile != matterProfile) {
                throw new IllegalArgumentException("physics_fixture_matter_profile_mismatch");
            }
            if (dynamicMatterBinding != null && dynamicMatterBinding.massPolicy
                    == SolumBodyMatterBinding.MassPolicy.SOLID_COLLIDER_VOLUME) {
                SolumMatterNative.requireSolidMass(matterProfile, collider.solidVolumeM3(), dynamicMatterBinding.massKg);
            }
            if(buoyancy!=null){
                if(bodyKind!=BodyKind.DYNAMIC)throw new IllegalArgumentException("BUOYANCY_REQUIRES_DYNAMIC_BODY");
                double mass=buoyancy.properties(collider,matterProfile.densityKgM3)[0];
                if(Math.abs(mass-dynamicMatterBinding.massKg)>mass*1e-9)
                    throw new IllegalArgumentException("BUOYANCY_CONSTRUCTION_MASS_MISMATCH");
            }
            this.stableId = stableId;
            this.rendererFixtureId = rendererFixtureId;
            this.bodyKind = bodyKind;
            this.initialTransform = initialTransform;
            this.collider = collider;
            this.matterProfile = matterProfile;
            this.dynamicMatterBinding = dynamicMatterBinding;
            this.buoyancy=buoyancy;
        }

        /** Only for authored solid boxes, NOT hollow shells or renderable bounds. */
        public static FixtureSpec solidBox(String stableId, String rendererFixtureId,
                BodyKind kind, RigidTransform transform, BoxCollider collider,
                SolumMatterProfile profile) {
            if (collider == null) throw new IllegalArgumentException("physics_collider_required");
            SolumBodyMatterBinding binding = kind == BodyKind.DYNAMIC
                ? SolumBodyMatterBinding.solid(profile, collider.solidVolumeM3(), true) : null;
            return new FixtureSpec(stableId, rendererFixtureId, kind, transform, collider,
                profile, binding);
        }
    }

    /** Collider truth is in meters, not a renderable AABB or visual bounds proxy. */
    public static final class BoxCollider {
        public final float halfExtentX;
        public final float halfExtentY;
        public final float halfExtentZ;

        public BoxCollider(float halfExtentX, float halfExtentY, float halfExtentZ) {
            SolumMatterNative.requireReady();
            SolumMatterNative.boxVolume(halfExtentX, halfExtentY, halfExtentZ);
            this.halfExtentX = halfExtentX;
            this.halfExtentY = halfExtentY;
            this.halfExtentZ = halfExtentZ;
        }

        public double solidVolumeM3() {
            SolumMatterNative.requireReady();
            return SolumMatterNative.boxVolume(halfExtentX, halfExtentY, halfExtentZ);
        }
    }

    /** Immutable renderer binding. Only an explicitly owned fixture may receive a physics pose. */
    public static final class FixtureBinding {
        public final String stableId;
        public final String rendererFixtureId;
        public final BodyKind bodyKind;
        public final BodyRef body;
        public final long worldGeneration;

        private FixtureBinding(FixtureSpec spec, BodyRef body, long worldGeneration) {
            this.stableId = spec.stableId;
            this.rendererFixtureId = spec.rendererFixtureId;
            this.bodyKind = spec.bodyKind;
            this.body = body;
            this.worldGeneration = worldGeneration;
        }
    }

    /** A rigid, column-major 4x4 transform. Non-unit scale and shear are not silently discarded. */
    public static final class RigidTransform {
        public final float[] matrix;

        public RigidTransform(float[] matrix) {
            if (!isRigid(matrix)) {
                throw new IllegalArgumentException("physics_rigid_transform_required");
            }
            this.matrix = matrix.clone();
        }

        public static RigidTransform identity() {
            return new RigidTransform(new float[] {
                1, 0, 0, 0,
                0, 1, 0, 0,
                0, 0, 1, 0,
                0, 0, 0, 1
            });
        }
    }

    /** Snapshot comes from the backend after a step; source IDs guard against ABA reuse. */
    public static final class Snapshot {
        public final long worldGeneration;
        public final long bodyId;
        public final long bodyGeneration;
        public final long tick;
        public final RigidTransform transform;

        public Snapshot(long worldGeneration, long bodyId, long bodyGeneration, long tick,
                RigidTransform transform) {
            if (worldGeneration <= 0 || bodyId <= 0 || bodyGeneration <= 0 || tick < 0
                    || transform == null) {
                throw new IllegalArgumentException("physics_snapshot_invalid");
            }
            this.worldGeneration = worldGeneration;
            this.bodyId = bodyId;
            this.bodyGeneration = bodyGeneration;
            this.tick = tick;
            this.transform = transform;
        }
    }

    /** Contact delivery is a committed backend fact, not a VFX timer or inferred impact. */
    public static final class Contact {
        public final ContactPhase phase;
        public final long worldGeneration;
        public final long tick;
        public final long firstBodyId;
        public final long firstBodyGeneration;
        public final long secondBodyId;
        public final long secondBodyGeneration;
        public final float[] point;
        public final float[] normal;
        /** NaN means the backend did not provide an impulse. */
        public final float impulse;

        public Contact(ContactPhase phase, long worldGeneration, long tick,
                long firstBodyId, long firstBodyGeneration,
                long secondBodyId, long secondBodyGeneration,
                float[] point, float[] normal, float impulse) {
            if (phase == null || worldGeneration <= 0 || tick < 0 || firstBodyId <= 0
                    || firstBodyGeneration <= 0 || secondBodyId <= 0
                    || secondBodyGeneration <= 0 || !finiteVec3(point) || !finiteVec3(normal)) {
                throw new IllegalArgumentException("physics_contact_invalid");
            }
            this.phase = phase;
            this.worldGeneration = worldGeneration;
            this.tick = tick;
            this.firstBodyId = firstBodyId;
            this.firstBodyGeneration = firstBodyGeneration;
            this.secondBodyId = secondBodyId;
            this.secondBodyGeneration = secondBodyGeneration;
            this.point = point.clone();
            this.normal = normal.clone();
            this.impulse = impulse;
        }
    }

    public static final class Readback {
        public final Status status;
        public final String reason;
        public final long worldGeneration;
        public final long snapshotRevision;
        public final long fixedTicks;
        public final int activeFixtures;
        public final int transformWrites;
        public final int staleContactsRejected;
        public final int staleSnapshotsRejected;
        public final int invalidSnapshotsRejected;
        public final int backendFailures;
        public final int overloadEvents;
        public final float backlogSeconds;
        public final float discardedWallSeconds;

        private Readback(Status status, String reason, long worldGeneration,
                long snapshotRevision, long fixedTicks, int activeFixtures,
                int transformWrites, int staleContactsRejected, int staleSnapshotsRejected,
                int invalidSnapshotsRejected, int backendFailures, int overloadEvents,
                float backlogSeconds, float discardedWallSeconds) {
            this.status = status;
            this.reason = reason;
            this.worldGeneration = worldGeneration;
            this.snapshotRevision = snapshotRevision;
            this.fixedTicks = fixedTicks;
            this.activeFixtures = activeFixtures;
            this.transformWrites = transformWrites;
            this.staleContactsRejected = staleContactsRejected;
            this.staleSnapshotsRejected = staleSnapshotsRejected;
            this.invalidSnapshotsRejected = invalidSnapshotsRejected;
            this.backendFailures = backendFailures;
            this.overloadEvents = overloadEvents;
            this.backlogSeconds = backlogSeconds;
            this.discardedWallSeconds = discardedWallSeconds;
        }
    }

    private final Backend backend;
    private final TransformSink transformSink;
    private final ContactSink contactSink;
    private final Map<String, FixtureBinding> bindings = new HashMap<>();
    private final ArrayDeque<QueuedTarget> queuedKinematicTargets = new ArrayDeque<>();
    private final ArrayDeque<QueuedTarget> queuedStaticRebuilds = new ArrayDeque<>();
    private long worldGeneration = 1L;
    private long snapshotRevision;
    private long fixedTicks;
    private long lastAdvanceNanos = Long.MIN_VALUE;
    private float accumulatorSeconds;
    private float discardedWallSeconds;
    private boolean paused = true;
    private Status status = Status.CREATED;
    private String reason = "CREATED";
    private int transformWrites;
    private int staleContactsRejected;
    private int staleSnapshotsRejected;
    private int invalidSnapshotsRejected;
    private int backendFailures;
    private int overloadEvents;

    public SolumPhysicsSceneBridge(Backend backend, TransformSink transformSink,
            ContactSink contactSink) {
        if (backend == null || transformSink == null || contactSink == null) {
            throw new IllegalArgumentException("physics_scene_bridge_dependencies_missing");
        }
        this.backend = backend;
        this.transformSink = transformSink;
        this.contactSink = contactSink;
    }

    /** Creates an explicitly owned fixture. No arbitrary existing stage entity can be claimed. */
    public FixtureBinding createFixture(FixtureSpec spec) {
        if (spec == null) throw new IllegalArgumentException("physics_fixture_missing");
        if (bindings.containsKey(spec.stableId)) {
            throw new IllegalStateException("physics_fixture_duplicate_stable_id");
        }
        if (!backend.isReady()) {
            status = Status.BACKEND_UNAVAILABLE;
            reason = "OWNER=Backend;REASON=NOT_READY;ACTION=NO_FIXTURE_CREATED";
            throw new IllegalStateException("physics_backend_not_ready");
        }
        try {
            BodyRef body = backend.createFixture(spec);
            if (body == null) throw new IllegalStateException("physics_backend_body_missing");
            FixtureBinding binding = new FixtureBinding(spec, body, worldGeneration);
            bindings.put(spec.stableId, binding);
            status = paused ? Status.PAUSED : Status.RUNNING;
            reason = "FIXTURE_CREATED";
            return binding;
        } catch (RuntimeException error) {
            status = Status.BACKEND_FAILURE;
            reason = "OWNER=Backend;REASON=CREATE_FAILED;ACTION=NO_FIXTURE_CREATED";
            backendFailures++;
            throw error;
        } catch (Exception error) {
            status = Status.BACKEND_FAILURE;
            reason = "OWNER=Backend;REASON=CREATE_FAILED;ACTION=NO_FIXTURE_CREATED";
            backendFailures++;
            throw new IllegalStateException("physics_backend_create_failed", error);
        }
    }

    public void removeFixture(String stableId) {
        FixtureBinding binding = bindings.remove(stableId);
        if (binding == null) return;
        queuedKinematicTargets.removeIf(target -> target.binding == binding);
        queuedStaticRebuilds.removeIf(target -> target.binding == binding);
        try {
            backend.destroyBody(binding.body);
        } catch (Exception error) {
            status = Status.BACKEND_FAILURE;
            reason = "OWNER=Backend;REASON=DESTROY_FAILED;ACTION=RENDER_FIXTURE_CLEARED";
            backendFailures++;
        } finally {
            transformSink.clearPhysicsFixture(binding);
            if (status != Status.BACKEND_FAILURE) {
                status = Status.FIXTURE_REMOVED;
                reason = "FIXTURE_REMOVED_STALE_CONTACTS_REJECTED";
            }
        }
    }

    /** Kinematic input is queued and consumed only at the next fixed simulation boundary. */
    public void queueKinematicTarget(String stableId, RigidTransform target) {
        FixtureBinding binding = requireBinding(stableId);
        if (binding.bodyKind != BodyKind.KINEMATIC) {
            throw new IllegalStateException("physics_kinematic_target_body_kind_invalid");
        }
        queuedKinematicTargets.addLast(new QueuedTarget(binding, target));
    }

    /** Static edits are legal only while paused, then committed at an explicit safe boundary. */
    public void queueStaticRebuild(String stableId, RigidTransform target) {
        FixtureBinding binding = requireBinding(stableId);
        if (binding.bodyKind != BodyKind.STATIC) {
            throw new IllegalStateException("physics_static_rebuild_body_kind_invalid");
        }
        if (!paused) throw new IllegalStateException("physics_static_rebuild_requires_paused_boundary");
        queuedStaticRebuilds.addLast(new QueuedTarget(binding, target));
    }

    /** Applies queued static collider edits only at the caller-declared paused safe boundary. */
    public void commitPausedStaticRebuilds() {
        if (!paused) throw new IllegalStateException("physics_static_rebuild_requires_paused_boundary");
        while (!queuedStaticRebuilds.isEmpty()) {
            QueuedTarget target = queuedStaticRebuilds.removeFirst();
            if (!isCurrent(target.binding)) continue;
            try {
                backend.queueStaticRebuild(target.binding.body, target.target);
            } catch (Exception error) {
                status = Status.BACKEND_FAILURE;
                reason = "OWNER=Backend;REASON=STATIC_REBUILD_FAILED;ACTION=LAST_VALID_SNAPSHOT";
                backendFailures++;
                throw new IllegalStateException("physics_backend_static_rebuild_failed", error);
            }
        }
    }

    public void resume(long nowNanos) {
        paused = false;
        accumulatorSeconds = 0.0f;
        lastAdvanceNanos = validNanos(nowNanos) ? nowNanos : Long.MIN_VALUE;
        status = Status.RUNNING;
        reason = "RESUMED_ACCUMULATOR_RESET";
    }

    /** Background/pause intentionally drops wall time to prevent unbounded catch-up. */
    public void pause() {
        paused = true;
        accumulatorSeconds = 0.0f;
        lastAdvanceNanos = Long.MIN_VALUE;
        status = Status.PAUSED;
        reason = "PAUSED_ACCUMULATOR_RESET";
    }

    /**
     * Runs bounded fixed substeps and publishes only committed backend snapshots. It never sends
     * an interpolated display pose back to {@link Backend}.
     */
    public void advance(long nowNanos) {
        if (paused) return;
        if (!backend.isReady()) {
            status = Status.BACKEND_UNAVAILABLE;
            reason = "OWNER=Backend;REASON=NOT_READY;ACTION=LAST_VALID_SNAPSHOT";
            return;
        }
        if (!validNanos(nowNanos)) {
            status = Status.BACKEND_FAILURE;
            reason = "OWNER=Bridge;REASON=TIME_INVALID;ACTION=NO_STEP";
            return;
        }
        if (lastAdvanceNanos == Long.MIN_VALUE) {
            lastAdvanceNanos = nowNanos;
            return;
        }
        float elapsed = Math.max(0.0f, (nowNanos - lastAdvanceNanos) / 1_000_000_000.0f);
        lastAdvanceNanos = nowNanos;
        if (elapsed > MAX_WALL_DELTA_SECONDS) {
            discardedWallSeconds += elapsed - MAX_WALL_DELTA_SECONDS;
            elapsed = MAX_WALL_DELTA_SECONDS;
            overloadEvents++;
            status = Status.WALL_TIME_CAPPED;
            reason = "OWNER=Bridge;REASON=WALL_TIME_CAPPED;ACTION=BOUNDED_SUBSTEPS";
        }
        accumulatorSeconds += elapsed;
        int steps = 0;
        try {
            while (accumulatorSeconds + 0.0000001f >= FIXED_STEP_SECONDS
                    && steps < MAX_SUBSTEPS_PER_ADVANCE) {
                applyQueuedKinematicTargets();
                backend.step(FIXED_STEP_SECONDS);
                accumulatorSeconds -= FIXED_STEP_SECONDS;
                fixedTicks++;
                steps++;
                publishCommittedSnapshots();
                publishCommittedContacts();
            }
        } catch (Exception error) {
            status = Status.BACKEND_FAILURE;
            reason = "OWNER=Backend;REASON=STEP_OR_SNAPSHOT_FAILED;ACTION=LAST_VALID_SNAPSHOT";
            backendFailures++;
            return;
        }
        if (accumulatorSeconds > MAX_BACKLOG_SECONDS) {
            discardedWallSeconds += accumulatorSeconds - MAX_BACKLOG_SECONDS;
            accumulatorSeconds = MAX_BACKLOG_SECONDS;
            overloadEvents++;
            status = Status.BACKLOG_CAPPED;
            reason = "OWNER=Bridge;REASON=BACKLOG_CAPPED;ACTION=VISIBLE_BACKLOG";
        } else if (steps > 0 && status == Status.RUNNING) {
            reason = "FIXED_STEP_SNAPSHOT_PUBLISHED";
        }
    }

    /** Display helper only. Callers may render it, but no bridge method writes it to backend. */
    public static float[] interpolateForRenderOnly(RigidTransform previous,
            RigidTransform current, float alpha) {
        if (previous == null || current == null || !Float.isFinite(alpha)) {
            throw new IllegalArgumentException("physics_interpolation_input_invalid");
        }
        alpha = Math.max(0.0f, Math.min(1.0f, alpha));
        float[] out = new float[16];
        for (int i = 0; i < 16; i++) out[i] = previous.matrix[i]
            + (current.matrix[i] - previous.matrix[i]) * alpha;
        // This simplified bridge exposes no rotational interpolation; rejecting invalid output is
        // preferable to accidentally feeding a scaled/sheared matrix back into simulation.
        if (!isFiniteMatrix(out)) throw new IllegalStateException("physics_interpolation_nonfinite");
        return out;
    }

    public Readback readback() {
        return new Readback(status, reason, worldGeneration, snapshotRevision, fixedTicks,
            bindings.size(), transformWrites, staleContactsRejected, staleSnapshotsRejected,
            invalidSnapshotsRejected, backendFailures, overloadEvents, accumulatorSeconds,
            discardedWallSeconds);
    }

    public void resetWorldGeneration() {
        if (!bindings.isEmpty()) {
            throw new IllegalStateException("physics_world_reset_requires_fixtures_removed");
        }
        pause();
        if (worldGeneration == Long.MAX_VALUE) throw new IllegalStateException("physics_world_generation_exhausted");
        worldGeneration++;
        snapshotRevision = 0L;
        fixedTicks = 0L;
        staleContactsRejected = 0;
        staleSnapshotsRejected = 0;
        invalidSnapshotsRejected = 0;
        backendFailures = 0;
        overloadEvents = 0;
        discardedWallSeconds = 0.0f;
        reason = "WORLD_GENERATION_RESET";
    }

    private void applyQueuedKinematicTargets() throws Exception {
        while (!queuedKinematicTargets.isEmpty()) {
            QueuedTarget target = queuedKinematicTargets.removeFirst();
            if (isCurrent(target.binding)) {
                backend.queueKinematicTarget(target.binding.body, target.target);
            }
        }
    }

    private void publishCommittedSnapshots() throws Exception {
        for (FixtureBinding binding : new ArrayList<>(bindings.values())) {
            Snapshot snapshot = backend.readCommittedSnapshot(binding.body);
            if (snapshot == null) continue;
            if (snapshot.worldGeneration != worldGeneration
                    || snapshot.bodyId != binding.body.bodyId
                    || snapshot.bodyGeneration != binding.body.bodyGeneration) {
                status = Status.SNAPSHOT_REJECTED_STALE;
                reason = "OWNER=Bridge;REASON=SNAPSHOT_GENERATION_MISMATCH;ACTION=LAST_VALID_SNAPSHOT";
                staleSnapshotsRejected++;
                continue;
            }
            // RigidTransform constructors reject non-finite/scale/shear before this point. The
            // split catches remain in the reason surface for native adapters that validate late.
            if (!isFiniteMatrix(snapshot.transform.matrix)) {
                status = Status.SNAPSHOT_REJECTED_NONFINITE;
                reason = "OWNER=Bridge;REASON=SNAPSHOT_NONFINITE;ACTION=LAST_VALID_SNAPSHOT";
                invalidSnapshotsRejected++;
                continue;
            }
            if (!isRigid(snapshot.transform.matrix)) {
                status = Status.SNAPSHOT_REJECTED_SCALE_OR_SHEAR;
                reason = "OWNER=Bridge;REASON=SNAPSHOT_SCALE_OR_SHEAR;ACTION=LAST_VALID_SNAPSHOT";
                invalidSnapshotsRejected++;
                continue;
            }
            snapshotRevision++;
            transformSink.writePhysicsSnapshot(binding, snapshot);
            transformWrites++;
            status = Status.RUNNING;
            reason = "SNAPSHOT_PUBLISHED_ONE_TRANSFORM_WRITER";
        }
    }

    private void publishCommittedContacts() throws Exception {
        List<Contact> pending = backend.drainCommittedContacts();
        if (pending == null || pending.isEmpty()) return;
        List<Contact> accepted = new ArrayList<>(pending.size());
        for (Contact contact : pending) {
            if (contact.worldGeneration != worldGeneration
                    || !bodyCurrent(contact.firstBodyId, contact.firstBodyGeneration)
                    || !bodyCurrent(contact.secondBodyId, contact.secondBodyGeneration)) {
                staleContactsRejected++;
                status = Status.CONTACT_REJECTED_STALE;
                reason = "OWNER=Bridge;REASON=STALE_CONTACT;ACTION=NOT_DELIVERED";
            } else {
                accepted.add(contact);
            }
        }
        if (!accepted.isEmpty()) {
            contactSink.onCommittedContacts(Collections.unmodifiableList(accepted),
                worldGeneration, snapshotRevision);
        }
    }

    private FixtureBinding requireBinding(String stableId) {
        FixtureBinding binding = bindings.get(stableId);
        if (binding == null) throw new IllegalStateException("physics_fixture_not_registered");
        return binding;
    }

    private boolean bodyCurrent(long bodyId, long bodyGeneration) {
        for (FixtureBinding binding : bindings.values()) {
            if (binding.body.bodyId == bodyId && binding.body.bodyGeneration == bodyGeneration
                    && binding.worldGeneration == worldGeneration) return true;
        }
        return false;
    }

    private boolean isCurrent(FixtureBinding binding) {
        return binding != null && binding.worldGeneration == worldGeneration
            && bindings.get(binding.stableId) == binding;
    }

    private static final class QueuedTarget {
        final FixtureBinding binding;
        final RigidTransform target;
        QueuedTarget(FixtureBinding binding, RigidTransform target) {
            this.binding = binding;
            this.target = target;
        }
    }

    private static boolean validStableId(String value) {
        return value != null && value.matches("[A-Za-z0-9_.-]{1,128}");
    }

    private static boolean validNanos(long value) { return value >= 0L; }

    private static boolean finiteVec3(float[] value) {
        return value != null && value.length == 3 && Float.isFinite(value[0])
            && Float.isFinite(value[1]) && Float.isFinite(value[2]);
    }

    private static boolean isFiniteMatrix(float[] matrix) {
        if (matrix == null || matrix.length != 16) return false;
        for (float value : matrix) if (!Float.isFinite(value)) return false;
        return true;
    }

    private static boolean isRigid(float[] m) {
        if (!isFiniteMatrix(m) || Math.abs(m[3]) > 0.0001f || Math.abs(m[7]) > 0.0001f
                || Math.abs(m[11]) > 0.0001f || Math.abs(m[15] - 1.0f) > 0.0001f) return false;
        float x2 = dot(m[0], m[1], m[2], m[0], m[1], m[2]);
        float y2 = dot(m[4], m[5], m[6], m[4], m[5], m[6]);
        float z2 = dot(m[8], m[9], m[10], m[8], m[9], m[10]);
        return Math.abs(x2 - 1.0f) < 0.001f && Math.abs(y2 - 1.0f) < 0.001f
            && Math.abs(z2 - 1.0f) < 0.001f
            && Math.abs(dot(m[0], m[1], m[2], m[4], m[5], m[6])) < 0.001f
            && Math.abs(dot(m[0], m[1], m[2], m[8], m[9], m[10])) < 0.001f
            && Math.abs(dot(m[4], m[5], m[6], m[8], m[9], m[10])) < 0.001f;
    }

    private static float dot(float ax, float ay, float az, float bx, float by, float bz) {
        return ax * bx + ay * by + az * bz;
    }
}
