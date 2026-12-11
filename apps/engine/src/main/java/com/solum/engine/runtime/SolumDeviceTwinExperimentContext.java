package com.solum.engine.runtime;

import android.content.res.AssetManager;

import com.solum.engine.environment.p63.SolumEnvironmentController;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/** Read-only harness context plus the real shared runtime owners used by an experiment. */
public final class SolumDeviceTwinExperimentContext {
    private final AssetManager assets;
    private final SolumSceneRuntimeCore core;
    private final String candidateId;
    private final String stageId;
    private final String scenarioId;
    private final JSONObject config;
    private SolumDeviceTwinExperiment.Phase phase =
        SolumDeviceTwinExperiment.Phase.RESOURCE_LOAD;
    private int phaseFrameIndex = -1;
    private int sequenceFrameIndex = -1;
    private String requestedFrameCapture;

    SolumDeviceTwinExperimentContext(
            AssetManager assets, SolumSceneRuntimeCore core,
            String candidateId, String stageId, String scenarioId, JSONObject config)
            throws Exception {
        if (assets == null || core == null) {
            throw new IllegalArgumentException("device_twin_experiment_context_missing_owner");
        }
        this.assets = assets;
        this.core = core;
        this.candidateId = safe(candidateId, "SOURCE");
        this.stageId = safe(stageId, "SOURCE");
        this.scenarioId = safe(scenarioId, "STATIC");
        this.config = config == null ? new JSONObject()
            : new JSONObject(config.toString());
    }

    void setFrameState(
            SolumDeviceTwinExperiment.Phase nextPhase, int nextFrameIndex,
            int nextSequenceFrameIndex) {
        phase = nextPhase;
        phaseFrameIndex = nextFrameIndex;
        sequenceFrameIndex = nextSequenceFrameIndex;
    }

    public AssetManager getAssets() { return assets; }
    public SolumSceneRuntimeCore getCore() { return core; }
    public SolumFilamentFrameViewer getViewer() { return core.getViewer(); }
    public SolumEnvironmentController getEnvironmentController() {
        return core.getController();
    }
    public SolumPremiumGrassRenderer getVegetation() { return core.getVegetation(); }
    public String getCandidateId() { return candidateId; }
    public String getStageId() { return stageId; }
    public String getScenarioId() { return scenarioId; }
    public JSONObject getConfig() throws Exception { return new JSONObject(config.toString()); }
    public SolumDeviceTwinExperiment.Phase getPhase() { return phase; }
    public int getPhaseFrameIndex() { return phaseFrameIndex; }
    public int getSequenceFrameIndex() { return sequenceFrameIndex; }

    /** Requests one real framebuffer capture for the frame currently entering beforeFrame. */
    public void requestFrameCapture(String label) {
        String value = label == null ? "" : label.trim();
        if (!value.matches("[A-Z0-9_]{1,48}")) {
            throw new IllegalArgumentException("device_twin_capture_label_invalid");
        }
        if (requestedFrameCapture != null) {
            throw new IllegalStateException("device_twin_capture_already_requested");
        }
        requestedFrameCapture = value;
    }

    String consumeFrameCaptureRequest() {
        String value = requestedFrameCapture;
        requestedFrameCapture = null;
        return value;
    }

    private static String safe(String value, String fallback) {
        return value == null || value.trim().isEmpty() ? fallback : value.trim();
    }
}
