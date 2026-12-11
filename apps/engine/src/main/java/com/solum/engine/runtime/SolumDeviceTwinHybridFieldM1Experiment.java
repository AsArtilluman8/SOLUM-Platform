package com.solum.engine.runtime;

import com.google.android.filament.Camera;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/** Bounded universal Hybrid Field progressive error-bounded probe; owns no scene policy. */
public final class SolumDeviceTwinHybridFieldM1Experiment
        implements SolumDeviceTwinExperiment {
    private static final int EXPECTED_POPULATION = 26_719;

    private final float[] cameraPosition = new float[3];
    private final float[] cameraForward = new float[3];
    private final float[] dynamicScale = { 1.0f, 1.0f };
    private final double[] projection = new double[16];
    private SolumPremiumGrassRenderer vegetation;
    private boolean requested;
    private boolean prepareAccepted;
    private boolean cameraEvaluated;
    private boolean effective;
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;
    private int updateCalls;
    private JSONObject truth = new JSONObject();

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        try {
            vegetation = context.getCore().replaceVegetation(
                SolumSceneRuntimeCore.SOURCE_TEXTURE_TIER,
                SolumPremiumGrassRenderer.RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1,
                SolumPremiumGrassRenderer.GeometryMode
                    .SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1,
                SolumPremiumGrassRenderer.CandidateResidencyProfile.FIELD_F0_ONLY);
            prepareAccepted = vegetation.setHybridFieldM1Enabled(true);
            truth = new JSONObject(vegetation.getHybridFieldM1ReadbackJson());
            fallbackReason = prepareAccepted ? "NONE_WAITING_LIVE_CAMERA"
                : truth.optString("status", "HYBRID_FIELD_PREPARE_FAILED");
            if (!prepareAccepted) restoreSource();
        } catch (Throwable error) {
            prepareAccepted = false;
            effective = false;
            fallbackReason = "HYBRID_FIELD_PREPARE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            restoreSource();
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex) {
        if (!prepareAccepted || vegetation == null) return;
        try {
            View view = context.getViewer().getView();
            Camera camera = context.getViewer().getCamera();
            Viewport viewport = view.getViewport();
            view.getLastDynamicResolutionScale(dynamicScale);
            int width = viewport == null ? 0 : viewport.width;
            int height = viewport == null ? 0 : viewport.height;
            float scaleX = finiteScale(dynamicScale[0]);
            float scaleY = finiteScale(dynamicScale[1]);
            camera.getPosition(cameraPosition);
            camera.getForwardVector(cameraForward);
            camera.getProjectionMatrix(projection);
            vegetation.updateHybridFieldM1(
                cameraPosition[0], cameraPosition[1], cameraPosition[2],
                cameraForward[0], cameraForward[1], cameraForward[2],
                (float)projection[0], (float)projection[5],
                Math.max(1, Math.round(width * scaleX)),
                Math.max(1, Math.round(height * scaleY)));
            updateCalls++;
            cameraEvaluated = true;
            refreshTruth();
            effective = vegetation.isHybridFieldM1Actual()
                && truth.optBoolean("effective", false)
                && truth.optInt("representedPopulation", -1) == EXPECTED_POPULATION
                && (truth.optInt("representationSURFACE_ELEMENTS", 0) > 0
                    || truth.optInt("representationCLUSTER_MICRO_MESH", 0) > 0
                    || truth.optInt("representationAGGREGATE_COVERAGE", 0) > 0)
                && truth.optInt("duplicateExecution", -1) == 0
                && truth.optBoolean("sourceMaterialExact", false)
                && !truth.optBoolean("assetNamesInfluenceDecision", true);
            fallbackReason = effective ? "NONE"
                : truth.optString("status", "HYBRID_FIELD_NOT_EFFECTIVE");
            // Zero eligible work is a valid bounded preflight result. Keep the classifier active
            // through READBACK so exact SOURCE/cluster/surface error truth is not erased.
            if (!vegetation.isHybridFieldM1Actual()) restoreSource();
        } catch (Throwable error) {
            effective = false;
            fallbackReason = "HYBRID_FIELD_CAMERA_UPDATE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            restoreSource();
        }
    }

    @Override public boolean isEffective() {
        return cameraEvaluated ? effective : prepareAccepted;
    }

    @Override public JSONObject readback() throws Exception {
        if (vegetation != null && cameraEvaluated && effective) refreshTruth();
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.hybrid_field_m4_probe/v1");
        out.put("owner", "SolumPremiumGrassRenderer.updateHybridFieldM1");
        out.put("requested", requested);
        out.put("actual", cameraEvaluated && vegetation != null
            && vegetation.isHybridFieldM1Actual());
        out.put("effective", effective);
        out.put("fallback", cameraEvaluated && !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("actionTaken", effective
            ? "CAPABILITY_ADAPTIVE_AGGREGATE_COVERAGE_FIELD"
            : cameraEvaluated ? "SOURCE_FAIL_CLOSED" : "WAITING_LIVE_CAMERA");
        out.put("prepareNanos", prepareNanos);
        out.put("updateCalls", updateCalls);
        out.put("candidateResidencyProfile", vegetation == null
            ? "UNKNOWN" : vegetation.getCandidateResidencyProfile());
        out.put("optimizationCandidateResidentCount", vegetation == null
            ? -1 : vegetation.getOptimizationCandidateResidentCount());
        for (String key : new String[] {
                "selectionOwner", "clusterConstructionOwner",
                "fixedFiftyPercentClusterRejected", "assetNamesInfluenceDecision",
                "representationSOURCE", "representationCLUSTER_MICRO_MESH",
                "representationSURFACE_ELEMENTS", "representationAGGREGATE_COVERAGE",
                "sourcePopulation", "clusterPopulation", "surfaceElementPopulation",
                "aggregateCoveragePopulation", "representedPopulation",
                "sourcePrimitivesExecuted", "surfaceElementPrimitivesExecuted",
                "clusterPrimitivesExecuted", "aggregateCoveragePrimitivesExecuted",
                "sourcePrimitivesAvoided", "enterErrorPixels", "exitErrorPixels",
                "minimumProjectedErrorPixels", "maximumProjectedErrorPixels",
                "minimumClusterProjectedErrorPixels",
                "maximumClusterProjectedErrorPixels",
                "minimumSelectedClusterProjectedErrorPixels",
                "maximumSelectedClusterProjectedErrorPixels",
                "adaptiveClusterGeometryCandidateCount",
                "minimumSelectedClusterPrimitives",
                "maximumSelectedClusterPrimitives",
                "sourceMaterialExact", "sourceTexturesExact", "currentLightingEvaluated",
                "currentView", "screenHistoryUsed", "duplicateExecution",
                "sourceAndFieldResident", "candidateResidencyContamination"
            }) {
            if (truth.has(key)) out.put(key, truth.get(key));
        }
        out.put("fieldTruth", new JSONObject(truth.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        restoreSource();
    }

    private void refreshTruth() throws Exception {
        truth = new JSONObject(vegetation.getHybridFieldM1ReadbackJson());
    }

    private void restoreSource() {
        try {
            if (vegetation != null) vegetation.setHybridFieldM1Enabled(false);
        } catch (Throwable ignored) { }
    }

    private static float finiteScale(float value) {
        return Float.isFinite(value) && value > 0.0f ? value : 1.0f;
    }

    private static String safe(String value) {
        return value == null ? "unknown"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
