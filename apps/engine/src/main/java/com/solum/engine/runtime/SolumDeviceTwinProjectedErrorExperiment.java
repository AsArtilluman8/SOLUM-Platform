package com.solum.engine.runtime;

import com.google.android.filament.Camera;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;
import com.solum.engine.runtime.renderexperiments.SolumMeadowProjectedErrorSelector;
import com.solum.engine.runtime.scenexus.SolumScenexusProvider;

import org.json.JSONObject;

/**
 * PROBE-only Device Twin adapter for the existing normal Projected Error / Cardinal path.
 *
 * <p>No selector policy lives here.  This adapter supplies the same live Camera/View inputs used
 * by the Activity, binds the existing Scenexus authority and requests the existing normal
 * selector.  FORCE MID and threshold changes are deliberately absent.</p>
 */
public final class SolumDeviceTwinProjectedErrorExperiment
        implements SolumDeviceTwinExperiment {
    private static final String SCENEXUS_MEADOW_PACKAGE =
        "private_premium/scenexus/scenexus_meadow_universal_v1.slpk";
    private static final int EXPECTED_TOTAL_RECORDS = 699;
    private static final int EXPECTED_ELIGIBLE_RECORDS = 164;
    private static final int EXPECTED_SOURCE_ONLY_RECORDS = 535;

    private final float[] cameraPosition = new float[3];
    private final float[] cameraForward = new float[3];
    private final float[] dynamicScale = new float[] {1.0f, 1.0f};
    private final float[] viewMatrix = new float[16];
    private final double[] projectionMatrix = new double[16];

    private SolumPremiumGrassRenderer vegetation;
    private boolean requested;
    private boolean prepareAccepted;
    private boolean selectorUpdated;
    private boolean actual;
    private boolean effective;
    private boolean healthy;
    private String fallbackReason = "SOURCE_IDLE";
    private String actionTaken = "SOURCE_RENDER";
    private long prepareNanos;
    private int updateCalls;
    private int maximumPendingDwellGroups;
    private int activationUpdateCall = -1;
    private JSONObject telemetry = new JSONObject();
    private JSONObject conductor = new JSONObject();
    private JSONObject cardinal = new JSONObject();

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        try {
            vegetation = context.getCore().replaceVegetation(
                SolumSceneRuntimeCore.SOURCE_TEXTURE_TIER,
                SolumPremiumGrassRenderer.RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1,
                SolumPremiumGrassRenderer.GeometryMode
                    .SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1,
                SolumPremiumGrassRenderer.CandidateResidencyProfile.ALL);
            SolumScenexusProvider.LoadResult authority =
                SolumScenexusProvider.loadAsset(
                    context.getAssets(), SCENEXUS_MEADOW_PACKAGE, true);
            if (!authority.ready()) {
                throw new IllegalStateException(
                    "scenexus_authority_" + authority.status.name() + "_" + authority.detail);
            }
            vegetation.bindScenexusAuthority(
                authority.provider, 1, "MAPPED_READY", authority.detail);
            vegetation.setMeadowProjectedErrorForceMidDiagnostic(false);
            vegetation.setMeadowRepresentationMode(
                SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_PROJECTED_ERROR_V1);
            refreshTruth(false);
            prepareAccepted = telemetry.optBoolean("proofReady", false)
                && "MEADOW_REP_PROJECTED_ERROR_V1".equals(
                    telemetry.optString("requested"))
                && !telemetry.optBoolean("forceMidDiagnosticActual", true)
                && conductor.optBoolean("requested", false)
                && conductor.optBoolean("actual", false)
                && authorityHealthy(conductor);
            actual = prepareAccepted;
            effective = prepareAccepted;
            healthy = prepareAccepted;
            fallbackReason = prepareAccepted ? "NONE"
                : "PROJECTED_ERROR_PREPARE_CONTRACT_MISMATCH";
            actionTaken = prepareAccepted
                ? "NORMAL_PROJECTED_ERROR_SELECTOR_PENDING_LIVE_CAMERA"
                : "SOURCE_FAIL_CLOSED";
            if (!prepareAccepted) restoreSource();
        } catch (Throwable error) {
            prepareAccepted = false;
            actual = false;
            effective = false;
            healthy = false;
            fallbackReason = "PROJECTED_ERROR_PREPARE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            actionTaken = "SOURCE_FAIL_CLOSED";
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
            int displayWidth = viewport == null ? 0 : viewport.width;
            int displayHeight = viewport == null ? 0 : viewport.height;
            float scaleX = finiteScale(dynamicScale[0]);
            float scaleY = finiteScale(dynamicScale[1]);
            camera.getPosition(cameraPosition);
            camera.getForwardVector(cameraForward);
            camera.getViewMatrix(viewMatrix);
            camera.getProjectionMatrix(projectionMatrix);
            vegetation.updateMeadowProjectedError(
                Math.max(0L, context.getCore().getPresentedFrames() + 1L),
                System.nanoTime(),
                cameraPosition[0], cameraPosition[1], cameraPosition[2],
                cameraForward[0], cameraForward[1], cameraForward[2],
                (float)projectionMatrix[0], (float)projectionMatrix[5],
                displayWidth, displayHeight,
                Math.max(1, Math.round(displayWidth * scaleX)),
                Math.max(1, Math.round(displayHeight * scaleY)),
                scaleX, scaleY, viewMatrix, projectionMatrix);
            selectorUpdated = true;
            updateCalls++;
            refreshTruth(true);
            maximumPendingDwellGroups = Math.max(maximumPendingDwellGroups,
                vegetation.getMeadowProjectedErrorPendingStabilityDwellCount());
            if (activationUpdateCall < 0
                    && telemetry.optBoolean("activationReady", false)) {
                activationUpdateCall = updateCalls;
            }
        } catch (Throwable error) {
            selectorUpdated = true;
            actual = false;
            effective = false;
            healthy = false;
            fallbackReason = "PROJECTED_ERROR_LIVE_CAMERA_UPDATE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            actionTaken = "SOURCE_FAIL_CLOSED";
            restoreSource();
        }
    }

    @Override public boolean isEffective() {
        // The runner checks immediately after prepare, before a live Camera/View frame exists.
        // Final capture truth always comes from the post-update value.
        return selectorUpdated ? effective : prepareAccepted;
    }

    @Override public JSONObject readback() throws Exception {
        if (vegetation != null && selectorUpdated) refreshTruth(true);
        JSONObject authority = conductor.optJSONObject("scenexus");
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.projected_error_cardinal_probe/v1");
        out.put("owner",
            "SolumSensusConductor->SolumMeadowProjectedErrorSelector->Filament::FCardinalManager");
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("healthy", healthy);
        out.put("fallback", !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("actionTaken", actionTaken);
        out.put("prepareNanos", prepareNanos);
        out.put("updateCalls", updateCalls);
        out.put("maximumPendingDwellGroups", maximumPendingDwellGroups);
        out.put("pendingDwellGroups",
            vegetation == null ? -1
                : vegetation.getMeadowProjectedErrorPendingStabilityDwellCount());
        out.put("activationUpdateCall", activationUpdateCall);
        out.put("normalSelectorOnly", true);
        out.put("thresholdsChanged", false);
        out.put("forceMidDiagnosticActual",
            telemetry.optBoolean("forceMidDiagnosticActual", true));
        out.put("activationReady", telemetry.optBoolean("activationReady", false));
        out.put("sourceGroupsSelected", telemetry.optInt("sourceGroupsSelected", -1));
        out.put("clusterGroupsSelected", telemetry.optInt("clusterGroupsSelected", -1));
        out.put("sourceTrianglesNotSubmitted",
            telemetry.optLong("sourceTrianglesNotSubmitted", -1L));
        out.put("submittedTriangleWorkRemoved",
            telemetry.optLong("submittedTriangleWorkRemoved", -1L));
        out.put("percentageSubmittedTriangleWorkRemoved",
            telemetry.optDouble("percentageSubmittedTriangleWorkRemoved", -1.0));
        out.put("finalSceneTrianglesSubmitted",
            telemetry.optLong("finalSceneTrianglesSubmitted", -1L));
        out.put("sceneAddEntityCount", telemetry.optLong("sceneAddEntityCount", -1L));
        out.put("sceneRemoveEntityCount", telemetry.optLong("sceneRemoveEntityCount", -1L));
        out.put("candidateResidencyProfile", vegetation == null
            ? "UNKNOWN" : vegetation.getCandidateResidencyProfile());
        out.put("optimizationCandidateResidentCount", vegetation == null
            ? -1 : vegetation.getOptimizationCandidateResidentCount());
        out.put("authorityTotalRecords", authority == null
            ? -1 : authority.optInt("totalRecords", -1));
        out.put("authorityEligibleRecords", authority == null
            ? -1 : authority.optInt("alternateEligibleRecords", -1));
        out.put("authoritySourceOnlyRecords", authority == null
            ? -1 : authority.optInt("sourceOnlyRecords", -1));
        out.put("authorityParityMatched", authority == null
            ? -1 : authority.optInt("parityMatched", -1));
        out.put("authorityLocalFallbackRecords", authority == null
            ? -1 : authority.optInt("localFallbackRecords", -1));
        out.put("cardinalActualModeName",
            cardinal.optString("actualModeName", "UNKNOWN"));
        out.put("cardinalPresentedModeName",
            cardinal.optString("presentedModeName", "UNKNOWN"));
        out.put("cardinalFallbackReason", cardinal.optInt("fallbackReason", -1));
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("telemetry", new JSONObject(telemetry.toString()));
        out.put("sensusConductor", new JSONObject(conductor.toString()));
        out.put("cardinalNative", new JSONObject(cardinal.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        restoreSource();
    }

    private void refreshTruth(boolean requireRemoval) throws Exception {
        telemetry = new JSONObject(vegetation.getMeadowProjectedErrorTelemetryJson());
        conductor = new JSONObject(vegetation.getSensusConductorReadbackJson());
        cardinal = new JSONObject(vegetation.getCardinalNativeReadbackJson());
        JSONObject authority = conductor.optJSONObject("scenexus");
        boolean authorityValid = authorityHealthy(conductor);
        boolean cardinalValid = "CARDINAL_FULL_V1".equals(
                cardinal.optString("actualModeName"))
            && cardinal.optInt("fallbackReason", -1) == 0;
        boolean removalValid = telemetry.optBoolean("activationReady", false)
            && telemetry.optInt("clusterGroupsSelected", 0) > 0
            && telemetry.optLong("sourceTrianglesNotSubmitted", 0L) > 0L;
        actual = prepareAccepted || (!requireRemoval
            && "MEADOW_REP_PROJECTED_ERROR_V1".equals(
                telemetry.optString("actual")));
        effective = actual && authorityValid && cardinalValid
            && (!requireRemoval || removalValid);
        healthy = effective
            && authority.optInt("totalRecords", -1) == EXPECTED_TOTAL_RECORDS
            && authority.optInt("alternateEligibleRecords", -1)
                == EXPECTED_ELIGIBLE_RECORDS
            && authority.optInt("sourceOnlyRecords", -1)
                == EXPECTED_SOURCE_ONLY_RECORDS
            && authority.optInt("parityMatched", -1) == EXPECTED_ELIGIBLE_RECORDS
            && authority.optInt("localFallbackRecords", -1) == 0
            && !telemetry.optBoolean("forceMidDiagnosticActual", true);
        if (healthy) {
            fallbackReason = "NONE";
            actionTaken = "NORMAL_SELECTOR_CARDINAL_PRE_COMMAND_WORK_REMOVED";
        } else if (requireRemoval) {
            fallbackReason = removalValid ? "PROJECTED_ERROR_RUNTIME_CONTRACT_MISMATCH"
                : "PROJECTED_ERROR_NO_NATURAL_WORK_REMOVAL";
            actionTaken = "SOURCE_FAIL_CLOSED";
        }
    }

    private static boolean authorityHealthy(JSONObject conductor) {
        JSONObject authority = conductor.optJSONObject("scenexus");
        return authority != null
            && authority.optBoolean("authorityActive", false)
            && authority.optBoolean("healthy", false)
            && authority.optInt("totalRecords", -1) == EXPECTED_TOTAL_RECORDS
            && authority.optInt("alternateEligibleRecords", -1)
                == EXPECTED_ELIGIBLE_RECORDS
            && authority.optInt("sourceOnlyRecords", -1)
                == EXPECTED_SOURCE_ONLY_RECORDS
            && authority.optInt("parityMatched", -1) == EXPECTED_ELIGIBLE_RECORDS
            && authority.optInt("localFallbackRecords", -1) == 0;
    }

    private void restoreSource() {
        try {
            if (vegetation != null) {
                vegetation.setMeadowProjectedErrorForceMidDiagnostic(false);
                vegetation.setMeadowRepresentationMode(
                    SolumMeadowProjectedErrorSelector.Mode.MEADOW_REP_BASELINE_R22);
            }
        } catch (Throwable ignored) { }
    }

    private static float finiteScale(float value) {
        return Float.isFinite(value) && value > 0.0f ? value : 1.0f;
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "none";
        return value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
