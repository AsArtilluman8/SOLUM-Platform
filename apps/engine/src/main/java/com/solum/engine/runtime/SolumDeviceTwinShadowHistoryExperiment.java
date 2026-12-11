package com.solum.engine.runtime;

import org.json.JSONObject;

/**
 * Bounded Hardware-Oracle adapter for the existing native exact shadow-atlas history owner.
 * Camera, light, caster, representation and atlas descriptor validity remain native/fail-closed.
 */
public final class SolumDeviceTwinShadowHistoryExperiment
        implements SolumDeviceTwinExperiment {
    private static final long LIGHT_REVISION = 1L;
    private static final long CASTER_REVISION = 1L;
    private static final long SETTINGS_REVISION = 0x534841444f575631L;

    private SolumDeviceTwinExperimentContext context;
    private JSONObject nativeTruth = new JSONObject();
    private boolean effective;

    @Override
    public void prepare(SolumDeviceTwinExperimentContext nextContext) throws Exception {
        context = nextContext;
        context.getViewer().getRenderer().setSolumShadowHistory(
            context.getViewer().getView(), true, true,
            LIGHT_REVISION, CASTER_REVISION, SETTINGS_REVISION);
        refresh();
    }

    @Override
    public void afterFrame(
            SolumDeviceTwinExperimentContext ignored, Phase phase, int frameIndex,
            SolumSceneRuntimeCore.FrameResult result) throws Exception {
        // Read once after the first frame and at phase boundaries; never emit per-frame files.
        if (frameIndex == 0 || phase == Phase.READBACK) refresh();
    }

    @Override
    public boolean isEffective() {
        try { refresh(); } catch (Throwable ignored) { effective = false; }
        return effective;
    }

    @Override
    public JSONObject readback() throws Exception {
        refresh();
        boolean requested = nativeTruth.optBoolean("requested", false);
        boolean actual = nativeTruth.optBoolean("actual", false);
        boolean healthy = nativeTruth.optBoolean("healthy", false);
        String nativeFallback = nativeTruth.optString("fallbackReason", "UNKNOWN");
        return new JSONObject()
            .put("schema", "solum.device_twin.shadow_history_experiment/v1")
            .put("owner", "FILAMENT_NATIVE_EXACT_DIRECTIONAL_ATLAS_HISTORY")
            .put("requested", requested)
            .put("actual", actual)
            .put("effective", effective)
            .put("healthy", healthy)
            .put("fallback", !effective)
            .put("fallbackReason", effective ? "NONE" : nativeFallback)
            .put("actionTaken", effective
                ? "REUSE_EXACT_SHADOW_ATLAS" : "CURRENT_SHADOW_PASS_FAIL_CLOSED")
            .put("duplicateExecution", 0)
            .put("native", nativeTruth);
    }

    @Override
    public void release(SolumDeviceTwinExperimentContext ignored) {
        if (context == null) return;
        try {
            context.getViewer().getRenderer().setSolumShadowHistory(
                context.getViewer().getView(), false, false, 0L, 0L, 0L);
        } catch (Throwable ignoredError) { }
        effective = false;
    }

    private void refresh() throws Exception {
        if (context == null) {
            nativeTruth = new JSONObject().put("fallbackReason", "CONTEXT_MISSING");
            effective = false;
            return;
        }
        nativeTruth = new JSONObject(
            context.getViewer().getRenderer().getSolumShadowHistoryStats());
        effective = nativeTruth.optBoolean("requested", false)
            && nativeTruth.optBoolean("actual", false)
            && nativeTruth.optBoolean("effective", false)
            && nativeTruth.optBoolean("healthy", false)
            && nativeTruth.optLong("shadowReusedPassesTotal", 0L) > 0L;
    }
}
