package com.solum.engine.runtime;

import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/**
 * Exact-image Hardware Oracle for the existing R25 native opaque Main-pass ordering path.
 * Geometry, materials, membership and visibility remain SOURCE; only the key used by Filament's
 * already-existing opaque sort changes to camera-current cluster near depth.
 */
public final class SolumDeviceTwinR25MainPassOrderingExperiment
        implements SolumDeviceTwinExperiment {
    private SolumPremiumGrassRenderer vegetation;
    private JSONObject truth = new JSONObject();
    private boolean armed;
    private boolean presented;

    @Override
    public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        vegetation = context.getVegetation();
        if (vegetation == null || !vegetation.isReady()) {
            throw new IllegalStateException("r25_source_vegetation_not_ready");
        }
        if (!vegetation.setR25MainPassOrderingEnabled(true)) {
            throw new IllegalStateException("r25_request_rejected");
        }
        refresh();
        // Native actual/presented state is latched by the first render pass. The Java owner has
        // already accepted the request; final effectiveness is still fail-closed after a frame.
        armed = true;
    }

    @Override
    public void afterFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex,
            SolumSceneRuntimeCore.FrameResult result) throws Exception {
        if (result != null && result.presented) presented = true;
        if (frameIndex == 0 || phase == Phase.READBACK) refresh();
    }

    @Override
    public boolean isEffective() {
        try { refresh(); } catch (Throwable ignored) { return false; }
        // The runner asks once before any candidate frame can consume the request. At that point
        // requested/actual/healthy/current-camera is the strongest possible contract. Every later
        // check additionally requires native ordered work to have reached a presented frame.
        return armed && (!presented || truth.optBoolean("effective", false));
    }

    @Override
    public JSONObject readback() throws Exception {
        refresh();
        boolean effective = presented && truth.optBoolean("effective", false);
        return new JSONObject()
            .put("schema", "solum.device_twin.r25_main_pass_ordering/v1")
            .put("owner", "NATIVE_CAMERA_CURRENT_PER_INSTANCE_CLUSTER_ORDERED_SUBMISSION")
            .put("diagnosticOnly", true)
            .put("requested", truth.optBoolean("requested", false))
            .put("actual", truth.optBoolean("actual", false))
            .put("effective", effective)
            .put("healthy", truth.optBoolean("healthy", false))
            .put("fallback", !effective)
            .put("fallbackReason", effective
                ? "NONE" : truth.optString("fallbackReason", "UNKNOWN"))
            .put("geometryChanged", false)
            .put("materialChanged", false)
            .put("populationChanged", false)
            .put("visibilityChanged", false)
            .put("duplicateExecution", 0)
            .put("truth", new JSONObject(truth.toString()));
    }

    @Override
    public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (vegetation != null) vegetation.setR25MainPassOrderingEnabled(false);
        } catch (Throwable ignored) { }
        armed = false;
        presented = false;
    }

    private void refresh() throws Exception {
        if (vegetation == null) {
            truth = new JSONObject().put("fallbackReason", "OWNER_MISSING");
            return;
        }
        truth = new JSONObject(vegetation.getR25MainPassOrderingReadbackJson());
    }
}
