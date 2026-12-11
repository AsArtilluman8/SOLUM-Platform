package com.solum.engine.runtime;

import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/**
 * PROBE: compact Field geometry only for source-proven opaque coverage, with exact SOURCE
 * MaterialInstances. Masked surfaces and flowers remain on SOURCE.
 */
public final class SolumDeviceTwinFieldExactOpaqueExperiment
        implements SolumDeviceTwinExperiment {
    private static final int EXPECTED_TOTAL_POPULATION = 26_719;

    private boolean requested;
    private boolean actual;
    private boolean effective;
    private boolean fallback;
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;
    private SolumPremiumGrassRenderer vegetation;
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
            actual = vegetation.setFieldExactOpaqueCapabilityProbeEnabled(true);
            truth = new JSONObject(
                vegetation.getFieldExactOpaqueCapabilityReadbackJson());
            effective = actual
                && vegetation.isFieldExactOpaqueCapabilityProbeActual()
                && truth.optBoolean("effective", false)
                && truth.optInt("representedPopulation", -1)
                    == EXPECTED_TOTAL_POPULATION
                && truth.optBoolean("sourceMaterialExact", false)
                && truth.optBoolean("flowersRemainSource", false)
                && truth.optInt("eligibleGroups", 0) > 0;
            fallback = !effective;
            fallbackReason = effective ? "NONE"
                : "FIELD_EXACT_OPAQUE_CONTRACT_MISMATCH";
            if (!effective && vegetation != null) {
                vegetation.setFieldExactOpaqueCapabilityProbeEnabled(false);
            }
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallback = true;
            fallbackReason = "FIELD_EXACT_OPAQUE_PREPARE_EXCEPTION_"
                + error.getClass().getSimpleName();
            try {
                if (vegetation != null) {
                    vegetation.setFieldExactOpaqueCapabilityProbeEnabled(false);
                }
            } catch (Throwable ignored) { }
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public boolean isEffective() {
        return effective;
    }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.field_exact_opaque_probe/v1");
        out.put("owner",
            "SolumPremiumGrassRenderer.setFieldExactOpaqueCapabilityProbeEnabled");
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("fallback", fallback);
        out.put("fallbackReason", fallbackReason);
        out.put("prepareNanos", prepareNanos);
        out.put("candidateResidencyProfile", vegetation == null
            ? "UNKNOWN" : vegetation.getCandidateResidencyProfile());
        out.put("optimizationCandidateResidentCount", vegetation == null
            ? -1 : vegetation.getOptimizationCandidateResidentCount());
        out.put("duplicateExecution", effective ? 0 : -1);
        for (String key : new String[] {
                "selectionOwner", "assetNamesInfluenceDecision",
                "sourceMaterialExact", "sourceTexturesExact", "sourceSubsurfaceExact",
                "sourceNormalExact", "sourceAoExact", "sourceSpecularExact",
                "sourceInteractionExact", "maskedSurfacesRemainSource",
                "flowersRemainSource", "eligibleGroups", "sourcePreservedGroups",
                "eligiblePopulation", "sourcePreservedPopulation",
                "representedPopulation", "fieldPrimitiveCount",
                "sourcePreservedPrimitiveCount", "eligibleSourcePrimitiveCount",
                "eligibleFlowerGroups", "fieldTrianglesPerEligibleInstance",
                "screenHistoryUsed", "currentView", "currentLightingEvaluated"
            }) {
            if (truth.has(key)) out.put(key, truth.get(key));
        }
        out.put("fieldTruth", new JSONObject(truth.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (vegetation != null) {
                vegetation.setFieldExactOpaqueCapabilityProbeEnabled(false);
            }
        } catch (Throwable ignored) { }
    }
}
