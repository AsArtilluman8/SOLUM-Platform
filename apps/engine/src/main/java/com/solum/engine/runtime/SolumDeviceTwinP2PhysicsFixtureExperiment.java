package com.solum.engine.runtime;

import com.solum.engine.physics.SolumP2PhysicsFixtureGroup;

import org.json.JSONObject;

/** One bounded Device Twin proof for the invisible P2 shared-runtime fixture group. */
public final class SolumDeviceTwinP2PhysicsFixtureExperiment implements SolumDeviceTwinExperiment {
    private SolumDeviceTwinExperimentContext context;
    private SolumP2PhysicsFixtureGroup.Readback latest;
    private boolean prepared;
    private boolean presented;

    @Override public void prepare(SolumDeviceTwinExperimentContext next) {
        context = next;
        latest = context.getCore().activateP2PhysicsFixtureProof(System.nanoTime());
        prepared = latest != null && latest.active;
    }

    @Override public void beforeFrame(SolumDeviceTwinExperimentContext ignored, Phase phase,
            int frameIndex) throws Exception {
        // This is a physics correctness proof, never a timing sample. Real wall time is allowed
        // to pass so the fixed-step bridge cannot be falsely advanced by harness timestamps.
        if (prepared && phase != Phase.RESOURCE_LOAD) Thread.sleep(17L);
    }

    @Override public void afterFrame(SolumDeviceTwinExperimentContext ignored, Phase phase,
            int frameIndex, SolumSceneRuntimeCore.FrameResult frame) {
        if (frame != null && frame.presented) presented = true;
        latest = context.getCore().getP2PhysicsFixtureReadback();
    }

    @Override public boolean isEffective() {
        // Runner precheck happens before the first admitted frame. Final physical effectiveness
        // is reported independently by readback after writes/ticks have occurred.
        return prepared;
    }

    @Override public JSONObject readback() throws Exception {
        boolean actual = latest != null && latest.sinkWrites > 0L && latest.bridgeTicks > 0L;
        boolean rested = latest != null && Float.isFinite(latest.dynamicTransformY)
            && latest.dynamicTransformY >= 0.45f && latest.dynamicTransformY <= 0.65f;
        boolean effective = actual && latest.bridgeContacts > 0 && rested && presented;
        return new JSONObject()
            .put("schema", "solum.device_twin.p2_physics_fixture/v1")
            .put("owner", "SolumP2PhysicsFixtureGroup")
            .put("requested", true)
            .put("actual", actual)
            .put("effective", effective)
            .put("healthy", effective)
            .put("fallback", !prepared)
            .put("fallbackReason", prepared ? "NONE" : latest == null ? "GROUP_MISSING"
                : latest.reason)
            .put("actionTaken", "EXPLICIT_INVISIBLE_FIXTURE_NO_SCENE_MEMBERSHIP")
            .put("scenePopulationChanged", false)
            .put("geometryChanged", false)
            .put("materialChanged", false)
            .put("shadowChanged", false)
            .put("duplicateExecution", 0)
            .put("presented", presented)
            .put("fixtureEntities", latest == null ? 0 : latest.fixtureEntities)
            .put("filamentTransformWrites", latest == null ? 0L : latest.sinkWrites)
            .put("fixedTicks", latest == null ? 0L : latest.bridgeTicks)
            .put("committedContacts", latest == null ? 0 : latest.bridgeContacts)
            .put("dynamicTransformY", latest == null ? JSONObject.NULL : latest.dynamicTransformY)
            .put("status", latest == null ? "NOT_RUN" : latest.status)
            .put("reason", latest == null ? "NOT_RUN" : latest.reason);
    }

    @Override public void release(SolumDeviceTwinExperimentContext ignored) {
        if (context != null) context.getCore().releaseP2PhysicsFixtureProof();
        prepared = false;
    }
}
