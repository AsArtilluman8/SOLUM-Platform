package com.solum.engine.runtime;

import com.google.android.filament.SolumCascadeLocalShadowAdmission;

import org.json.JSONObject;

/**
 * One-variable physical probe for per-cascade conservative directional caster admission.
 * A0/A1 use the exact SOURCE union admission with the same Java/JNI overlay as B.
 */
public final class SolumDeviceTwinCascadeLocalShadowAdmissionExperiment
        implements SolumDeviceTwinExperiment {
    private SolumDeviceTwinExperimentContext context;
    private JSONObject nativeTruth = new JSONObject();
    private boolean candidateRequested;
    private boolean armed;
    private boolean presented;

    @Override
    public void prepare(SolumDeviceTwinExperimentContext nextContext) throws Exception {
        context = nextContext;
        String stage = context.getStageId();
        candidateRequested = stage != null && stage.startsWith("B");
        SolumCascadeLocalShadowAdmission.set(
            context.getViewer().getRenderer(), context.getViewer().getView(),
            candidateRequested);
        refresh();
        armed = true;
    }

    @Override
    public void afterFrame(SolumDeviceTwinExperimentContext ignored, Phase phase,
            int frameIndex, SolumSceneRuntimeCore.FrameResult result) throws Exception {
        if (result != null && result.presented) presented = true;
        if (frameIndex == 0 || phase == Phase.READBACK) refresh();
    }

    @Override
    public boolean isEffective() {
        if (!armed) return false;
        if (!presented) return true;
        try { refresh(); } catch (Throwable ignored) { return false; }
        if (!candidateRequested) {
            return !nativeTruth.optBoolean("requested", true)
                && !nativeTruth.optBoolean("actual", true);
        }
        return nativeTruth.optBoolean("requested", false)
            && nativeTruth.optBoolean("actual", false)
            && nativeTruth.optBoolean("effective", false)
            && nativeTruth.optBoolean("healthy", false)
            && nativeTruth.optLong("renderablesRemoved", 0L) > 0L
            && nativeTruth.optLong("newGpuPasses", -1L) == 0L;
    }

    @Override
    public JSONObject readback() throws Exception {
        refresh();
        boolean actual = nativeTruth.optBoolean("actual", false);
        boolean effective = candidateRequested
            ? nativeTruth.optBoolean("effective", false)
            : !nativeTruth.optBoolean("requested", true) && !actual;
        return new JSONObject()
            .put("schema", "solum.device_twin.cascade_local_shadow_admission/v1")
            .put("owner", "FILAMENT_DIRECTIONAL_CASCADE_COMMAND_ADMISSION")
            .put("stageRole", candidateRequested ? "CANDIDATE" : "SOURCE_CONTROL")
            .put("requested", candidateRequested)
            .put("actual", actual)
            .put("effective", effective)
            .put("healthy", nativeTruth.optBoolean("healthy", false))
            .put("fallback", candidateRequested && !effective)
            .put("fallbackReason", candidateRequested && !effective
                ? nativeTruth.optString("fallbackReason", "UNKNOWN") : "NONE")
            .put("actionTaken", candidateRequested
                ? "CULL_EXISTING_UNION_BY_AUTHORITATIVE_CASCADE_LIGHT_FRUSTUM"
                : "SOURCE_WHOLE_CAMERA_FRUSTUM_UNION")
            .put("geometryChanged", false)
            .put("materialChanged", false)
            .put("populationChanged", false)
            .put("shadowProjectionChanged", false)
            .put("newGpuPasses", nativeTruth.optLong("newGpuPasses", -1L))
            .put("duplicateExecution", 0)
            .put("native", new JSONObject(nativeTruth.toString()));
    }

    @Override
    public void release(SolumDeviceTwinExperimentContext ignored) {
        if (context != null) {
            try {
                SolumCascadeLocalShadowAdmission.set(
                    context.getViewer().getRenderer(), context.getViewer().getView(), false);
            } catch (Throwable ignoredError) { }
        }
        armed = false;
        presented = false;
    }

    private void refresh() throws Exception {
        if (context == null) {
            nativeTruth = new JSONObject().put("fallbackReason", "CONTEXT_MISSING");
            return;
        }
        nativeTruth = new JSONObject(SolumCascadeLocalShadowAdmission.getStats(
            context.getViewer().getRenderer()));
    }
}
