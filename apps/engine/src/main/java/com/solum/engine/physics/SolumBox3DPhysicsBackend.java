package com.solum.engine.physics;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Narrow Android JNI adapter for the pinned Box3D P2 bridge. It is not loaded as a fallback
 * solver: absent/unusable native code reports unavailable and the scene bridge preserves its
 * last valid display state. This adapter owns no Filament object and no Scene entity.
 */
public final class SolumBox3DPhysicsBackend
        implements SolumPhysicsSceneBridge.Backend, AutoCloseable {
    public static final String BACKEND_ID = "SOLUM_BOX3D_PHYSICS_P2_V1";
    public static final String BOX3D_PIN = "c49bcc63b0a4adabab43042cdcafd6cf9d5cedf3";
    private static final int CONTACT_STRIDE = 13;
    // JNI wire values are deliberately not BodyKind.ordinal(): the public enum is ordered by
    // gameplay semantics while the native adapter reserves 0 for static broadphase bodies.
    private static final int NATIVE_STATIC = 0;
    private static final int NATIVE_DYNAMIC = 1;
    private static final int NATIVE_KINEMATIC = 2;

    private static final boolean LIBRARY_LOADED;
    private static final String LOAD_STATUS;
    static {
        boolean loaded = false;
        String status = "NOT_ATTEMPTED";
        try {
            System.loadLibrary("solum_box3d_physics");
            loaded = true;
            status = "LOADED";
        } catch (Throwable error) {
            status = "LOAD_FAILED_" + error.getClass().getSimpleName();
        }
        LIBRARY_LOADED = loaded;
        LOAD_STATUS = status;
    }

    private long nativeWorld;
    private String status = LOAD_STATUS;
    private long worldGeneration = 1L;

    public SolumBox3DPhysicsBackend() {
        if (!LIBRARY_LOADED) return;
        nativeWorld = nativeCreateWorld();
        status = nativeWorld == 0L ? "OWNER=Box3D;REASON=WORLD_CREATE_FAILED;ACTION=UNAVAILABLE"
            : "BOX3D_WORLD_READY";
    }

    @Override public boolean isReady() {
        return nativeWorld != 0L && nativeIsReady(nativeWorld);
    }

    @Override public SolumPhysicsSceneBridge.BodyRef createFixture(
            SolumPhysicsSceneBridge.FixtureSpec spec) {
        requireReady();
        if (spec == null || spec.collider == null || spec.matterProfile == null) {
            throw new IllegalArgumentException("box3d_fixture_spec_missing");
        }
        if (spec.buoyancy != null) throw new UnsupportedOperationException("box3d_buoyancy_unsupported");
        double mass = spec.bodyKind == SolumPhysicsSceneBridge.BodyKind.DYNAMIC
            ? spec.dynamicMatterBinding.massKg : 0.0;
        long[] raw = nativeCreateBoxBody(nativeWorld, nativeBodyKind(spec.bodyKind),
            spec.collider.halfExtentX, spec.collider.halfExtentY, spec.collider.halfExtentZ,
            mass, spec.matterProfile.friction, spec.matterProfile.restitution,
            spec.initialTransform.matrix);
        if (raw == null || raw.length != 2 || raw[0] <= 0L || raw[1] <= 0L) {
            status = "OWNER=Box3D;REASON=BODY_CREATE_FAILED;ACTION=NO_FIXTURE";
            throw new IllegalStateException("box3d_body_create_failed");
        }
        status = "BOX3D_BODY_CREATED";
        return new SolumPhysicsSceneBridge.BodyRef(raw[0], raw[1]);
    }

    @Override public void destroyBody(SolumPhysicsSceneBridge.BodyRef body) {
        if (body == null || nativeWorld == 0L) return;
        if (!nativeDestroyBody(nativeWorld, body.bodyId, body.bodyGeneration)) {
            status = "OWNER=Box3D;REASON=BODY_DESTROY_REJECTED;ACTION=STALE_SAFE";
            return;
        }
        status = "BOX3D_BODY_DESTROYED";
    }

    @Override public void step(float fixedStepSeconds) {
        requireReady();
        if (Float.floatToIntBits(fixedStepSeconds)
                != Float.floatToIntBits(SolumPhysicsSceneBridge.FIXED_STEP_SECONDS)) {
            throw new IllegalArgumentException("box3d_fixed_step_contract_violation");
        }
        if (!nativeStep(nativeWorld, fixedStepSeconds)) {
            status = "OWNER=Box3D;REASON=UPDATE_FAILED;ACTION=LAST_VALID";
            throw new IllegalStateException("box3d_step_failed");
        }
        status = "BOX3D_FIXED_STEP_COMMITTED";
    }

    @Override public SolumPhysicsSceneBridge.Snapshot readCommittedSnapshot(
            SolumPhysicsSceneBridge.BodyRef body) {
        requireReady();
        if (body == null) return null;
        float[] matrix = nativeReadRigidSnapshot(
            nativeWorld, body.bodyId, body.bodyGeneration);
        if (matrix == null || matrix.length != 16) return null;
        return new SolumPhysicsSceneBridge.Snapshot(worldGeneration, body.bodyId,
            body.bodyGeneration, nativeCurrentTick(nativeWorld),
            new SolumPhysicsSceneBridge.RigidTransform(matrix));
    }

    @Override public List<SolumPhysicsSceneBridge.Contact> drainCommittedContacts() {
        requireReady();
        double[] packed = nativeDrainContactsPacked(nativeWorld);
        if (packed == null || packed.length == 0) return Collections.emptyList();
        if (packed.length % CONTACT_STRIDE != 0) {
            status = "OWNER=Box3D;REASON=CONTACT_PACKET_INVALID;ACTION=CONTACTS_REJECTED";
            return Collections.emptyList();
        }
        List<SolumPhysicsSceneBridge.Contact> contacts = new ArrayList<>(
            packed.length / CONTACT_STRIDE);
        for (int offset = 0; offset < packed.length; offset += CONTACT_STRIDE) {
            int phaseOrdinal = (int) packed[offset];
            if (phaseOrdinal < 0
                    || phaseOrdinal >= SolumPhysicsSceneBridge.ContactPhase.values().length) {
                status = "OWNER=Box3D;REASON=CONTACT_PHASE_INVALID;ACTION=CONTACT_REJECTED";
                continue;
            }
            try {
                contacts.add(new SolumPhysicsSceneBridge.Contact(
                    SolumPhysicsSceneBridge.ContactPhase.values()[phaseOrdinal],
                    worldGeneration, (long) packed[offset + 1],
                    (long) packed[offset + 2], (long) packed[offset + 3],
                    (long) packed[offset + 4], (long) packed[offset + 5],
                    new float[] {(float) packed[offset + 6], (float) packed[offset + 7],
                        (float) packed[offset + 8]},
                    new float[] {(float) packed[offset + 9], (float) packed[offset + 10],
                        (float) packed[offset + 11]},
                    (float) packed[offset + 12]));
            } catch (IllegalArgumentException rejected) {
                status = "OWNER=Box3D;REASON=CONTACT_DECODE_INVALID;ACTION=CONTACT_REJECTED";
            }
        }
        return Collections.unmodifiableList(contacts);
    }

    @Override public void queueKinematicTarget(SolumPhysicsSceneBridge.BodyRef body,
            SolumPhysicsSceneBridge.RigidTransform target) {
        requireReady();
        if (body == null || target == null || !nativeSetKinematicTarget(nativeWorld,
                body.bodyId, body.bodyGeneration, target.matrix)) {
            status = "OWNER=Box3D;REASON=KINEMATIC_TARGET_REJECTED;ACTION=LAST_VALID";
            throw new IllegalStateException("box3d_kinematic_target_rejected");
        }
        status = "BOX3D_KINEMATIC_TARGET_QUEUED";
    }

    @Override public void queueStaticRebuild(SolumPhysicsSceneBridge.BodyRef body,
            SolumPhysicsSceneBridge.RigidTransform target) {
        requireReady();
        if (body == null || target == null || !nativeSetStaticTransformAtSafeBoundary(
                nativeWorld, body.bodyId, body.bodyGeneration, target.matrix)) {
            status = "OWNER=Box3D;REASON=STATIC_SAFE_BOUNDARY_REJECTED;ACTION=LAST_VALID";
            throw new IllegalStateException("box3d_static_safe_boundary_rejected");
        }
        status = "BOX3D_STATIC_TRANSFORM_COMMITTED_SAFE_BOUNDARY";
    }

    public String status() { return status; }
    public String loadStatus() { return LOAD_STATUS; }
    public static boolean isLibraryLoaded() { return LIBRARY_LOADED; }

    /** Actual native Box3D values after accepted body creation; never inferred from UI state. */
    public double[] readActualBodyProperties(SolumPhysicsSceneBridge.BodyRef body) {
        requireReady();
        if (body == null) throw new IllegalArgumentException("box3d_body_ref_missing");
        double[] values = nativeReadBodyProperties(
            nativeWorld, body.bodyId, body.bodyGeneration);
        if (values == null || values.length != 3
                || !Double.isFinite(values[0]) || !Double.isFinite(values[1])
                || !Double.isFinite(values[2])) {
            status = "OWNER=Box3D;REASON=BODY_PROPERTY_READBACK_FAILED;ACTION=NO_APPLIED_CLAIM";
            throw new IllegalStateException("box3d_body_property_readback_failed");
        }
        return values;
    }
    @Override public void close() {
        if (nativeWorld != 0L) nativeDestroyWorld(nativeWorld);
        nativeWorld = 0L;
        worldGeneration++;
        status = "BOX3D_WORLD_RELEASED";
    }

    private void requireReady() {
        if (!isReady()) {
            status = "OWNER=Box3D;REASON=BACKEND_UNAVAILABLE;ACTION=SOURCE_LAST_VALID";
            throw new IllegalStateException("box3d_backend_unavailable_" + LOAD_STATUS);
        }
    }

    private static int nativeBodyKind(SolumPhysicsSceneBridge.BodyKind bodyKind) {
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.STATIC) return NATIVE_STATIC;
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.DYNAMIC) return NATIVE_DYNAMIC;
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.KINEMATIC) return NATIVE_KINEMATIC;
        throw new IllegalArgumentException("box3d_body_kind_unknown");
    }

    private static native long nativeCreateWorld();
    private static native void nativeDestroyWorld(long world);
    private static native boolean nativeIsReady(long world);
    private static native long[] nativeCreateBoxBody(long world, int bodyKind,
        float halfExtentX, float halfExtentY, float halfExtentZ, double massKg,
        float friction, float restitution, float[] initialRigidMatrix);
    private static native boolean nativeDestroyBody(long world, long bodyId, long bodyGeneration);
    private static native boolean nativeStep(long world, float fixedStepSeconds);
    private static native long nativeCurrentTick(long world);
    private static native float[] nativeReadRigidSnapshot(long world, long bodyId,
        long bodyGeneration);
    private static native double[] nativeReadBodyProperties(long world, long bodyId,
        long bodyGeneration);
    private static native double[] nativeDrainContactsPacked(long world);
    private static native boolean nativeSetKinematicTarget(long world, long bodyId,
        long bodyGeneration, float[] targetRigidMatrix);
    private static native boolean nativeSetStaticTransformAtSafeBoundary(long world,
        long bodyId, long bodyGeneration, float[] targetRigidMatrix);
    /** Returns hit flag, id, generation, fraction, point xyz and normal xyz. */
    public double[] raycast(float[] originAndDisplacement) {
        requireReady();
        double[] hit = nativeRaycast(nativeWorld, originAndDisplacement);
        if (hit == null) throw new IllegalArgumentException("box3d_invalid_ray");
        return hit;
    }
    private static native double[] nativeRaycast(long world, float[] originAndDisplacement);
}
