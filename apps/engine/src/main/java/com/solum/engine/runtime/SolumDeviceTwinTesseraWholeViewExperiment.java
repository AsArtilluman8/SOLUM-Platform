package com.solum.engine.runtime;

import com.solum.engine.render.SolumFilamentV1ShadingReuseBridge;

import org.json.JSONObject;

/**
 * Static-only R30C value probe for native Tessera read-only whole-view shading history.
 *
 * <p>This deliberately does not claim a moving-camera architecture. The Device Twin scenario is
 * frozen, each A/B/A stage owns a fresh process, and native history is accepted only when the
 * Filament owner proves valid generation identity and real reused frames. The probe changes no scene, material,
 * geometry, quality, resolution, population, camera or environment input.</p>
 */
public final class SolumDeviceTwinTesseraWholeViewExperiment
        implements SolumDeviceTwinExperiment {
    private static final long STATIC_STATE_KEY = 0x5445535345524131L; // "TESSERA1"

    private SolumFilamentV1ShadingReuseBridge bridge;
    private SolumDeviceTwinExperimentContext context;
    private boolean requested;
    private boolean actual;
    private boolean diagnosticRefractionGateBypass;
    private boolean originalScreenSpaceRefraction;
    private boolean refractionGateBypassActual;
    private String fallbackReason = "SOURCE_IDLE";

    @Override public void prepare(SolumDeviceTwinExperimentContext nextContext) {
        requested = true;
        context = nextContext;
        try {
            diagnosticRefractionGateBypass = context.getConfig()
                .optBoolean("diagnosticRefractionGateBypass", false);
            originalScreenSpaceRefraction = readScreenSpaceRefraction();
            if (diagnosticRefractionGateBypass) {
                context.getViewer().getView().setScreenSpaceRefractionEnabled(false);
                refractionGateBypassActual = !readScreenSpaceRefraction();
                if (!refractionGateBypassActual) {
                    fallbackReason = "DIAGNOSTIC_REFRACTION_GATE_BYPASS_FAILED";
                    return;
                }
            }
            bridge = new SolumFilamentV1ShadingReuseBridge(
                context.getViewer().getRenderer());
            if (!bridge.isSupported()) {
                fallbackReason = bridge.getStatus();
                return;
            }
            bridge.resetMeasurements();
            actual = bridge.configure(context.getViewer().getView(), true, true,
                STATIC_STATE_KEY);
            fallbackReason = actual ? "NONE" : bridge.getStatus();
        } catch (Throwable error) {
            actual = false;
            fallbackReason = "TESSERA_STATIC_PREPARE_"
                + error.getClass().getSimpleName();
        }
    }

    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext ignored, Phase phase, int frameIndex) {
        if (!actual || bridge == null || context == null) return;
        boolean configured = bridge.configure(context.getViewer().getView(), true, true,
            STATIC_STATE_KEY);
        if (!configured) {
            actual = false;
            fallbackReason = bridge.getStatus();
        }
    }

    @Override public boolean isEffective() {
        // The harness checks this immediately after prepare. Exact execution is checked again in
        // readback from native reused_frames after the measured window.
        return actual;
    }

    @Override public JSONObject readback() throws Exception {
        JSONObject bridgeTruth = bridge == null ? new JSONObject()
            : new JSONObject(bridge.statsJson());
        JSONObject nativeTruth = bridgeTruth.optJSONObject("native");
        long considered = nativeTruth == null ? 0L
            : nativeTruth.optLong("considered_frames", 0L);
        long current = nativeTruth == null ? 0L
            : nativeTruth.optLong("current_frames", 0L);
        long reused = nativeTruth == null ? 0L
            : nativeTruth.optLong("reused_frames", 0L);
        String lastDecision = nativeTruth == null ? "UNAVAILABLE"
            : nativeTruth.optString("last_decision", "UNAVAILABLE");
        long importedGeneration = nativeTruth == null ? 0L
            : nativeTruth.optLong("history_imported_generation", 0L);
        long presentedGeneration = nativeTruth == null ? 0L
            : nativeTruth.optLong("history_presented_generation", 0L);
        boolean contentValid = nativeTruth != null
            && nativeTruth.optBoolean("history_content_valid", false);
        long historyAttachmentWrites = nativeTruth == null ? -1L
            : nativeTruth.optLong("whole_history_attachment_writes", -1L);
        String historyLoadPolicy = nativeTruth == null ? "UNAVAILABLE"
            : nativeTruth.optString("history_load_policy", "UNAVAILABLE");
        boolean executed = actual && considered > 0L && current > 0L && reused > 0L
            && "reused_read_only_history".equals(lastDecision)
            && contentValid && importedGeneration > 0L
            && importedGeneration == presentedGeneration
            && historyAttachmentWrites == 0L
            && "READ_ONLY_SAMPLE_NO_ATTACHMENT".equals(historyLoadPolicy);

        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.r30_tessera_whole_view_static/v1");
        out.put("probeOnly", true);
        out.put("movingCameraAuthorized", false);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", executed);
        out.put("healthy", executed);
        out.put("fallback", !executed);
        out.put("fallbackReason", executed ? "NONE"
            : ("NONE".equals(fallbackReason)
                ? "NATIVE_ZERO_REUSE_" + lastDecision : fallbackReason));
        out.put("duplicateExecution", executed ? 0 : -1);
        out.put("diagnosticRefractionGateBypass", diagnosticRefractionGateBypass);
        out.put("originalScreenSpaceRefraction", originalScreenSpaceRefraction);
        out.put("refractionGateBypassActual", refractionGateBypassActual);
        out.put("stateKey", Long.toUnsignedString(STATIC_STATE_KEY));
        out.put("consideredFrames", considered);
        out.put("currentFrames", current);
        out.put("reusedFrames", reused);
        out.put("lastDecision", lastDecision);
        out.put("historyContentValid", contentValid);
        out.put("historyImportedGeneration", importedGeneration);
        out.put("historyPresentedGeneration", presentedGeneration);
        out.put("historyAttachmentWrites", historyAttachmentWrites);
        out.put("historyLoadPolicy", historyLoadPolicy);
        out.put("bridge", bridgeTruth);
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext ignored) {
        try {
            if (bridge != null && context != null) {
                bridge.configure(context.getViewer().getView(), false, false, 0L);
            }
            if (context != null && diagnosticRefractionGateBypass) {
                context.getViewer().getView().setScreenSpaceRefractionEnabled(
                    originalScreenSpaceRefraction);
            }
        } catch (Throwable ignoredError) { }
    }

    private boolean readScreenSpaceRefraction() throws Exception {
        java.lang.reflect.Method method = context.getViewer().getView().getClass()
            .getDeclaredMethod("isScreenSpaceRefractionEnabled");
        method.setAccessible(true);
        Object value = method.invoke(context.getViewer().getView());
        if (!(value instanceof Boolean)) {
            throw new IllegalStateException("refraction_readback_not_boolean");
        }
        return (Boolean) value;
    }
}
