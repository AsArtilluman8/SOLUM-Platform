package com.solum.engine.physics;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.TransformManager;
import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;

import java.util.List;

/**
 * Explicit, invisible P2 integration fixture. It proves the shared-runtime physics boundary
 * without claiming an imported stage, character, VFX, camera, vegetation or Scene membership.
 */
public final class SolumP2PhysicsFixtureGroup implements SolumPhysicsSceneBridge.ContactSink,
        AutoCloseable {
    public static final String OWNER = "SolumP2PhysicsFixtureGroup";
    private static final String STATIC_ID = "p2.fixture.static_ground";
    private static final String DYNAMIC_ID = "p2.fixture.dynamic_box";

    public static final class Readback {
        public final String status;
        public final String reason;
        public final boolean active;
        public final int fixtureEntities;
        public final long sinkWrites;
        public final long bridgeTicks;
        public final int bridgeContacts;
        public final float dynamicTransformY;

        private Readback(String status, String reason, boolean active, int fixtureEntities,
                long sinkWrites, long bridgeTicks, int bridgeContacts, float dynamicTransformY) {
            this.status = status;
            this.reason = reason;
            this.active = active;
            this.fixtureEntities = fixtureEntities;
            this.sinkWrites = sinkWrites;
            this.bridgeTicks = bridgeTicks;
            this.bridgeContacts = bridgeContacts;
            this.dynamicTransformY = dynamicTransformY;
        }
    }

    private final Engine engine;
    private SolumJoltPhysicsBackend backend;
    private SolumPhysicsSceneBridge bridge;
    private SolumFilamentPhysicsTransformSink transformSink;
    private int staticEntity;
    private int dynamicEntity;
    private int committedContactCount;
    private String status = "CREATED";
    private String reason = "OWNER=P2;REASON=NOT_ACTIVATED;ACTION=SOURCE_UNCHANGED";

    public SolumP2PhysicsFixtureGroup(Engine engine) {
        if (engine == null) throw new IllegalArgumentException("p2_fixture_engine_missing");
        this.engine = engine;
    }

    /**
     * Must be called only by the shared runtime. A missing native library creates no entity and
     * leaves SOURCE untouched. Fixtures have transforms but no renderable and are never added to
     * a Filament Scene, so they cannot alter source population, shadows or Main Color.
     */
    public Readback activate(long frameTimeNanos) {
        if (bridge != null) return readback();
        backend = new SolumJoltPhysicsBackend();
        if (!backend.isReady()) {
            status = "BACKEND_UNAVAILABLE";
            reason = "OWNER=Jolt;REASON=" + backend.status() + ";ACTION=NO_FIXTURE_SOURCE_UNCHANGED";
            return readback();
        }
        transformSink = new SolumFilamentPhysicsTransformSink(engine);
        bridge = new SolumPhysicsSceneBridge(backend, transformSink, this);
        try {
            TransformManager transforms = engine.getTransformManager();
            staticEntity = EntityManager.get().create();
            dynamicEntity = EntityManager.get().create();
            transforms.create(staticEntity);
            transforms.create(dynamicEntity);
            SolumMatterProfile stone = new SolumMatterProfile("p2.fixture.stone", 1L,
                2600.0, 0.72f, 0.05f, "P2_SHARED_RUNTIME_FIXTURE");
            SolumPhysicsSceneBridge.FixtureBinding ground = bridge.createFixture(
                fixture(STATIC_ID, SolumPhysicsSceneBridge.BodyKind.STATIC,
                    rigidAt(0.0f, -0.5f, 0.0f), stone, null));
            SolumPhysicsSceneBridge.FixtureBinding box = bridge.createFixture(
                fixture(DYNAMIC_ID, SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                    rigidAt(0.0f, 3.0f, 0.0f), stone,
                    SolumBodyMatterBinding.explicit(stone, 2.0)));
            transformSink.registerOwnedFixture(ground, staticEntity);
            transformSink.registerOwnedFixture(box, dynamicEntity);
            bridge.resume(Math.max(0L, frameTimeNanos));
            status = "P2_FIXTURE_ACTIVE_NO_SCENE_MEMBERSHIP";
            reason = "OWNER=P2;REASON=EXPLICIT_PROOF_FIXTURE;ACTION=ACCEPTED_FRAME_ONLY";
        } catch (Throwable error) {
            status = "P2_FIXTURE_ACTIVATION_FAILED";
            reason = "OWNER=P2;REASON=" + error.getClass().getSimpleName()
                + ";ACTION=RELEASE_PARTIAL_SOURCE_UNCHANGED";
            releaseInternal();
        }
        return readback();
    }

    /** Called inside the already admitted shared Filament frame before Main work. */
    public void advanceInsideAcceptedFrame(long frameTimeNanos) {
        if (bridge == null) return;
        bridge.advance(Math.max(0L, frameTimeNanos));
        SolumPhysicsSceneBridge.Readback result = bridge.readback();
        if (result.backendFailures != 0) {
            status = "P2_FIXTURE_BACKEND_FAILURE";
            reason = result.reason;
        } else if (transformSink.writes() > 0) {
            status = "P2_FILAMENT_TRANSFORM_WRITTEN";
            reason = "OWNER=P2;REASON=COMMITTED_JOLT_SNAPSHOT;ACTION=ONE_TRANSFORM_WRITER";
        }
    }

    @Override public void onCommittedContacts(List<SolumPhysicsSceneBridge.Contact> contacts,
            long worldGeneration, long snapshotRevision) {
        // P2 only proves committed contact ownership. VFX/audio/gameplay integration is later.
        committedContactCount += contacts == null ? 0 : contacts.size();
    }

    public Readback readback() {
        SolumPhysicsSceneBridge.Readback result = bridge == null ? null : bridge.readback();
        float dynamicY = Float.NaN;
        if (transformSink != null && bridge != null) {
            try {
                SolumPhysicsSceneBridge.FixtureBinding binding = null;
                // The group has exactly the explicit dynamic fixture; use a native TransformManager
                // readback below, independently of the bridge's source snapshot.
                if (dynamicEntity != 0) {
                    int instance = engine.getTransformManager().getInstance(dynamicEntity);
                    if (instance != 0) dynamicY = engine.getTransformManager()
                        .getTransform(instance, new float[16])[13];
                }
            } catch (Throwable ignored) { }
        }
        return new Readback(status, reason, bridge != null && backend != null && backend.isReady(),
            (staticEntity == 0 ? 0 : 1) + (dynamicEntity == 0 ? 0 : 1),
            transformSink == null ? 0L : transformSink.writes(),
            result == null ? 0L : result.fixedTicks, committedContactCount, dynamicY);
    }

    @Override public void close() { releaseInternal(); }

    private void releaseInternal() {
        if (bridge != null) {
            try { bridge.pause(); } catch (Throwable ignored) { }
            try { bridge.removeFixture(DYNAMIC_ID); } catch (Throwable ignored) { }
            try { bridge.removeFixture(STATIC_ID); } catch (Throwable ignored) { }
            bridge = null;
        }
        TransformManager transforms = engine.getTransformManager();
        if (dynamicEntity != 0) {
            try { transforms.destroy(dynamicEntity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(dynamicEntity); } catch (Throwable ignored) { }
            dynamicEntity = 0;
        }
        if (staticEntity != 0) {
            try { transforms.destroy(staticEntity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(staticEntity); } catch (Throwable ignored) { }
            staticEntity = 0;
        }
        if (backend != null) {
            try { backend.close(); } catch (Throwable ignored) { }
            backend = null;
        }
        transformSink = null;
        if (!"P2_FIXTURE_ACTIVATION_FAILED".equals(status)) {
            status = "P2_FIXTURE_RELEASED";
            reason = "OWNER=P2;REASON=EXPLICIT_RELEASE;ACTION=SOURCE_UNCHANGED";
        }
    }

    private static SolumPhysicsSceneBridge.FixtureSpec fixture(String id,
            SolumPhysicsSceneBridge.BodyKind kind,
            SolumPhysicsSceneBridge.RigidTransform initial, SolumMatterProfile profile,
            SolumBodyMatterBinding binding) {
        return new SolumPhysicsSceneBridge.FixtureSpec(id, id + ".transform", kind, initial,
            new SolumPhysicsSceneBridge.BoxCollider(0.5f, 0.5f, 0.5f), profile, binding);
    }

    private static SolumPhysicsSceneBridge.RigidTransform rigidAt(float x, float y, float z) {
        return new SolumPhysicsSceneBridge.RigidTransform(new float[] {
            1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1
        });
    }
}
