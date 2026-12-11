package com.solum.engine.physics;

import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;

import java.util.List;

/**
 * Bounded Android-host proof for P2. This intentionally owns only two isolated fixture bodies,
 * never an Activity or existing Solum scene entity.
 */
public final class SolumJoltP2LiveFixture {
    private static final class Sink implements SolumPhysicsSceneBridge.TransformSink,
            SolumPhysicsSceneBridge.ContactSink {
        int writes;
        int clears;
        int contactEvents;
        float dynamicY = Float.NaN;

        @Override public void writePhysicsSnapshot(SolumPhysicsSceneBridge.FixtureBinding binding,
                SolumPhysicsSceneBridge.Snapshot snapshot) {
            writes++;
            if ("p2_dynamic_box".equals(binding.stableId)) dynamicY = snapshot.transform.matrix[13];
        }

        @Override public void clearPhysicsFixture(SolumPhysicsSceneBridge.FixtureBinding binding) {
            clears++;
        }

        @Override public void onCommittedContacts(List<SolumPhysicsSceneBridge.Contact> contacts,
                long worldGeneration, long snapshotRevision) {
            contactEvents += contacts.size();
        }
    }

    private static SolumPhysicsSceneBridge.RigidTransform at(float x, float y, float z) {
        return new SolumPhysicsSceneBridge.RigidTransform(new float[] {
            1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1
        });
    }

    private static SolumPhysicsSceneBridge.FixtureSpec fixture(String stableId,
            SolumPhysicsSceneBridge.BodyKind kind,
            SolumPhysicsSceneBridge.RigidTransform initial, SolumMatterProfile profile,
            SolumBodyMatterBinding binding) {
        return new SolumPhysicsSceneBridge.FixtureSpec(stableId, "p2_fixture_" + stableId,
            kind, initial, new SolumPhysicsSceneBridge.BoxCollider(0.5f, 0.5f, 0.5f), profile,
            binding);
    }

    public static void main(String[] args) throws Exception {
        SolumMatterProfile stone = new SolumMatterProfile("p2.stone", 1L,
            2600.0, 0.72f, 0.05f, "P2_LIVE_FIXTURE");
        Sink sink = new Sink();
        try (SolumJoltPhysicsBackend backend = new SolumJoltPhysicsBackend()) {
            if (!backend.isReady()) throw new IllegalStateException("P2_NATIVE_NOT_READY_" + backend.status());
            SolumPhysicsSceneBridge bridge = new SolumPhysicsSceneBridge(backend, sink, sink);
            bridge.createFixture(fixture("p2_static_ground", SolumPhysicsSceneBridge.BodyKind.STATIC,
                at(0, -0.5f, 0), stone, null));
            SolumPhysicsSceneBridge.FixtureBinding dynamic = bridge.createFixture(
                fixture("p2_dynamic_box", SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                at(0, 3.0f, 0), stone, SolumBodyMatterBinding.explicit(stone, 2.0)));
            double[] actual = backend.readActualBodyProperties(dynamic.body);
            if (actual == null || actual.length != 3 || Math.abs(actual[0] - 2.0) > 0.001
                    || Math.abs(actual[1] - stone.friction) > 0.001
                    || Math.abs(actual[2] - stone.restitution) > 0.001) {
                throw new IllegalStateException("P2_JOLT_PROPERTY_READBACK_MISMATCH");
            }
            bridge.resume(0L);
            for (int tick = 1; tick <= 360; tick++) {
                bridge.advance(tick * 16_666_667L);
            }
            SolumPhysicsSceneBridge.Readback beforeRelease = bridge.readback();
            if (beforeRelease.fixedTicks < 350L || sink.writes <= 0 || sink.contactEvents <= 0
                    || !Float.isFinite(sink.dynamicY) || sink.dynamicY < 0.45f || sink.dynamicY > 0.65f
                    || beforeRelease.backendFailures != 0) {
                throw new IllegalStateException("P2_LIVE_PHYSICS_ASSERTION_FAILED ticks="
                    + beforeRelease.fixedTicks + " writes=" + sink.writes + " contacts="
                    + sink.contactEvents + " y=" + sink.dynamicY + " failures="
                    + beforeRelease.backendFailures);
            }
            bridge.pause();
            bridge.removeFixture("p2_dynamic_box");
            bridge.removeFixture("p2_static_ground");
            bridge.resetWorldGeneration();
            System.out.println("P2_JOLT_LIVE_FIXTURE=PASS backend=" + backend.status()
                + " ticks=" + beforeRelease.fixedTicks + " writes=" + sink.writes
                + " contacts=" + sink.contactEvents + " restY=" + sink.dynamicY
                + " actualMass=" + actual[0] + " actualFriction=" + actual[1]
                + " actualRestitution=" + actual[2]
                + " clears=" + sink.clears + " sourceFallback=LAST_VALID_ON_FAILURE");
        }
    }
}
