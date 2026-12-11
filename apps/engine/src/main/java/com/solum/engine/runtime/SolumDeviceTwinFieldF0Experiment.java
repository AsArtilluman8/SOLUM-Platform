package com.solum.engine.runtime;

import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/**
 * PROBE-only adapter for the existing FIELD_F0 renderer path.
 *
 * <p>This class owns no representation or material policy. It asks the shared runtime to rebuild
 * its one vegetation owner with the already-existing candidate residency, then selects the
 * existing F0 layer. SOURCE anchors run in fresh processes without candidate residency.</p>
 */
public final class SolumDeviceTwinFieldF0Experiment
        implements SolumDeviceTwinExperiment {
    private static final int EXPECTED_POPULATION = 26_719;
    private static final int EXPECTED_FIELD_GROUPS = 698;

    private boolean requested;
    private boolean actual;
    private boolean effective;
    private boolean fallback;
    private String fallbackReason = "SOURCE_IDLE";
    private String actionTaken = "SOURCE_RENDER";
    private long prepareNanos;
    private long vegetationGenerationBefore;
    private long vegetationGenerationAfter;
    private SolumPremiumGrassRenderer vegetation;
    private JSONObject fieldTruth = new JSONObject();
    private int requestedGrassTriangles = 8;
    private int requestedFlowerTriangles = 10;
    private long expectedFieldPrimitives = 224_776L;
    private boolean balancedSameProcessProofRequested;
    private String sameProcessProofStatus = "NOT_REQUESTED";
    private String activeProofSegment = "NONE";
    private final JSONObject sameProcessProof = new JSONObject();
    private boolean maskedFlowersOnly;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        vegetationGenerationBefore = context.getCore().getVegetationGeneration();
        try {
            JSONObject config = context.getConfig();
            balancedSameProcessProofRequested = config.optBoolean(
                "balancedSameProcessProof", false);
            maskedFlowersOnly = config.optBoolean("maskedFlowersOnly", false);
            requestedGrassTriangles = config.optInt("aetherGrassTriangles", 8);
            requestedFlowerTriangles = config.optInt("aetherFlowerTriangles", 10);
            if (requestedGrassTriangles < 1 || requestedGrassTriangles > 64
                    || requestedFlowerTriangles < 1 || requestedFlowerTriangles > 64) {
                throw new IllegalArgumentException("field_f0_triangle_budget_invalid");
            }
            expectedFieldPrimitives = config.optLong("expectedFieldPrimitives",
                21_207L * requestedGrassTriangles + 5_512L * requestedFlowerTriangles);
            if (expectedFieldPrimitives <= 0L) {
                throw new IllegalArgumentException("field_f0_expected_primitives_invalid");
            }
            SolumPremiumGrassRenderer.configureDeviceTwinAetherTriangleBudgetsForProcess(
                requestedGrassTriangles, requestedFlowerTriangles);
            vegetation = context.getCore().replaceVegetation(
                SolumSceneRuntimeCore.SOURCE_TEXTURE_TIER,
                SolumPremiumGrassRenderer.RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1,
                SolumPremiumGrassRenderer.GeometryMode
                    .SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1,
                SolumPremiumGrassRenderer.CandidateResidencyProfile.FIELD_F0_ONLY);
            vegetationGenerationAfter = context.getCore().getVegetationGeneration();

            // Explicitly retain the existing Stage-1 F0 material. Compact Field was a separate,
            // previously rejected candidate and is not part of this probe.
            boolean f0MaterialApplied =
                vegetation.setFieldFoliageCompactResolveEnabled(false);
            boolean fieldLayerApplied = applyFieldState(true);
            fieldTruth = new JSONObject(vegetation.getAetherValueProofReadbackJson());

            actual = f0MaterialApplied
                && fieldLayerApplied
                && (maskedFlowersOnly
                    ? vegetation.isMaskedFlowerFieldProbeActual()
                    : vegetation.isAetherValueProofActual())
                && !vegetation.isFieldFoliageCompactResolveActual();
            effective = actual
                && fieldTruth.optInt("fieldActualPopulation", -1)
                    == EXPECTED_POPULATION
                && fieldTruth.optLong("fieldActualPrimitives", -1L)
                    == expectedFieldPrimitives
                && fieldTruth.optInt("grassTrianglesPerInstance", -1)
                    == requestedGrassTriangles
                && fieldTruth.optInt("flowerTrianglesPerInstance", -1)
                    == requestedFlowerTriangles
                && fieldTruth.optInt("fieldRenderGroupCount", -1)
                    == EXPECTED_FIELD_GROUPS
                && "FIELD_F0_STANDARD_LIT".equals(
                    fieldTruth.optString("fieldAppearanceActual", "UNKNOWN"));
            fallback = !effective;
            fallbackReason = effective ? "NONE"
                : "FIELD_F0_ACTUAL_CONTRACT_MISMATCH";
            actionTaken = effective
                ? "EXISTING_FIELD_F0_WORLD_SPACE_CURRENT_VIEW_RENDER"
                : "SOURCE_FAIL_CLOSED";
            if (effective && balancedSameProcessProofRequested) {
                requireAetherState(false, "P0_SOURCE_SETTLE");
                sameProcessProofStatus = "SOURCE_SETTLE";
            }
            if (!effective && vegetation != null) {
                applyFieldState(false);
            }
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallback = true;
            fallbackReason = "FIELD_F0_PREPARE_EXCEPTION_"
                + error.getClass().getSimpleName();
            actionTaken = "SOURCE_FAIL_CLOSED";
            try {
                if (vegetation != null) applyFieldState(false);
            } catch (Throwable ignored) { }
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public boolean isEffective() {
        return effective;
    }

    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex)
            throws Exception {
        if (!balancedSameProcessProofRequested || phase != Phase.WARMUP) return;
        if (frameIndex == 10) {
            startProof(context);
            sameProcessProofStatus = "BALANCED_SOURCE_0";
        } else if (frameIndex == 30) {
            requireAetherState(true, "BALANCED_FIELD_0_1");
            sameProcessProofStatus = "BALANCED_FIELD_0_1";
        } else if (frameIndex == 70) {
            requireAetherState(false, "BALANCED_SOURCE_1_2");
            sameProcessProofStatus = "BALANCED_SOURCE_1_2";
        } else if (frameIndex == 110) {
            requireAetherState(true, "BALANCED_FIELD_2_3");
            sameProcessProofStatus = "BALANCED_FIELD_2_3";
        } else if (frameIndex == 150) {
            requireAetherState(false, "BALANCED_SOURCE_3");
            sameProcessProofStatus = "BALANCED_SOURCE_3";
        } else if (frameIndex == 170) {
            stopProof(context);
            requireAetherState(true, "BALANCED_FINAL_FIELD");
            fieldTruth = new JSONObject(vegetation.getAetherValueProofReadbackJson());
            sameProcessProofStatus = "PASS_BALANCED_S_B_B_S_S_B_B_S";
        }
    }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.field_f0_probe/v1");
        out.put("owner", "SolumPremiumGrassRenderer.setAetherValueProofEnabled");
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("fallback", fallback);
        out.put("fallbackReason", fallbackReason);
        out.put("actionTaken", actionTaken);
        out.put("prepareNanos", prepareNanos);
        out.put("vegetationGenerationBefore", vegetationGenerationBefore);
        out.put("vegetationGenerationAfter", vegetationGenerationAfter);
        out.put("sourceAndFieldResident", fieldTruth.optBoolean(
            "sourceAndFieldResident", false));
        out.put("candidateResidencyProfile", vegetation == null
            ? "UNKNOWN" : vegetation.getCandidateResidencyProfile());
        out.put("optimizationCandidateResidentCount", vegetation == null
            ? -1 : vegetation.getOptimizationCandidateResidentCount());
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("fieldActualPopulation", fieldTruth.optInt(
            "fieldActualPopulation", -1));
        out.put("fieldActualPrimitives", fieldTruth.optLong(
            "fieldActualPrimitives", -1L));
        out.put("requestedGrassTriangles", requestedGrassTriangles);
        out.put("requestedFlowerTriangles", requestedFlowerTriangles);
        out.put("expectedFieldPrimitives", expectedFieldPrimitives);
        out.put("balancedSameProcessProofRequested", balancedSameProcessProofRequested);
        out.put("sameProcessProofStatus", sameProcessProofStatus);
        out.put("sameProcessProof", new JSONObject(sameProcessProof.toString()));
        out.put("maskedFlowersOnly", maskedFlowersOnly);
        if (vegetation != null && maskedFlowersOnly) {
            out.put("maskedFlowerTruth", new JSONObject(
                vegetation.getMaskedFlowerFieldProbeReadbackJson()));
        }
        out.put("probeOnly", true);
        out.put("sourceDerived", true);
        out.put("populationUnchanged", true);
        out.put("renderScaleUnchanged", true);
        out.put("currentLightingEvaluated", true);
        out.put("screenHistoryUsed", false);
        out.put("sourceFallbackAvailable", true);
        out.put("fieldRenderGroupCount", fieldTruth.optInt(
            "fieldRenderGroupCount", -1));
        out.put("sourcePrimitiveCount", fieldTruth.optLong(
            "sourcePrimitiveCount", -1L));
        out.put("fieldAppearanceActual", fieldTruth.optString(
            "fieldAppearanceActual", "UNKNOWN"));
        out.put("fieldGeometryFingerprint", fieldTruth.optString(
            "fieldGeometryFingerprint", "UNKNOWN"));
        out.put("fieldMembershipFingerprint", fieldTruth.optString(
            "fieldMembershipFingerprint", "UNKNOWN"));
        out.put("persistentDataKnownBytes", fieldTruth.optLong(
            "persistentDataKnownBytes", -1L));
        out.put("fieldStackPersistentKnownBytes", fieldTruth.optLong(
            "fieldStackPersistentKnownBytes", -1L));
        out.put("uploadPerFrameBytes", fieldTruth.optLong(
            "uploadPerFrameBytes", -1L));
        out.put("fieldTruth", new JSONObject(fieldTruth.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (vegetation != null) applyFieldState(false);
        } catch (Throwable ignored) { }
    }

    private void requireAetherState(boolean enabled, String stage) {
        boolean applied = applyFieldState(enabled);
        boolean actualState = maskedFlowersOnly
            ? vegetation.isMaskedFlowerFieldProbeActual()
            : vegetation.isAetherValueProofActual();
        if (!applied || actualState != enabled) {
            throw new IllegalStateException(stage + "_AETHER_STATE_MISMATCH");
        }
    }

    private boolean applyFieldState(boolean enabled) {
        return maskedFlowersOnly
            ? vegetation.setMaskedFlowerFieldProbeEnabled(enabled)
            : vegetation.setAetherValueProofEnabled(enabled);
    }

    private void startProof(SolumDeviceTwinExperimentContext context) {
        if (!"NONE".equals(activeProofSegment)) {
            throw new IllegalStateException("field_proof_profiler_already_active");
        }
        String status = context.getViewer().startFilamentGpuProfiler(160, 1);
        if (status == null || !status.startsWith("CAPTURING_")) {
            throw new IllegalStateException("field_proof_profiler_start_failed_" + status);
        }
        activeProofSegment = "BALANCED_S_B_B_S_S_B_B_S";
    }

    private void stopProof(SolumDeviceTwinExperimentContext context) throws Exception {
        if (!"BALANCED_S_B_B_S_S_B_B_S".equals(activeProofSegment)) {
            throw new IllegalStateException("field_proof_segment_mismatch");
        }
        com.solum.engine.render.SolumFilamentGpuProfilerBridge.Snapshot snapshot =
            context.getViewer().stopFilamentGpuProfiler();
        if (snapshot.json == null || snapshot.json.isEmpty()) {
            throw new IllegalStateException("field_proof_profiler_snapshot_missing_"
                + snapshot.status);
        }
        sameProcessProof.put(activeProofSegment, new JSONObject(snapshot.json));
        activeProofSegment = "NONE";
    }
}
