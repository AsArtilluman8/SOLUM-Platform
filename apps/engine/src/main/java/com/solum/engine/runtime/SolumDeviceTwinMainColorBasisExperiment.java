package com.solum.engine.runtime;

import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/**
 * R27 destructive oracle: exact SOURCE scene with only proven-opaque Grass Main Color switched
 * from source PBR/subsurface to native base-colour unlit. It measures a cost basis and is never a
 * production candidate.
 */
public final class SolumDeviceTwinMainColorBasisExperiment
        implements SolumDeviceTwinExperiment {
    private static final int EXPECTED_ELIGIBLE_GROUPS = 365;
    private static final int EXPECTED_ELIGIBLE_POPULATION = 17_831;
    private static final int EXPECTED_TOTAL_POPULATION = 26_719;

    private SolumPremiumGrassRenderer vegetation;
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;
    private JSONObject truth = new JSONObject();

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        try {
            vegetation = context.getCore().getVegetation();
            if (vegetation == null || !vegetation.isReady()) {
                throw new IllegalStateException("source_vegetation_not_ready");
            }
            actual = vegetation.setMainColorBasisOpaqueGrassUnlitEnabled(true);
            truth = new JSONObject(
                vegetation.getMainColorBasisOpaqueGrassUnlitReadbackJson());
            effective = actual
                && truth.optBoolean("actual", false)
                && truth.optBoolean("effective", false)
                && truth.optBoolean("healthy", false)
                && truth.optBoolean("geometryUnchanged", false)
                && truth.optBoolean("instanceBuffersUnchanged", false)
                && truth.optBoolean("populationUnchanged", false)
                && truth.optBoolean("flowersRemainSource", false)
                && truth.optBoolean("maskedGrassRemainsSource", false)
                && truth.optBoolean("selectionExact", false)
                && truth.optInt("eligibleGroups", -1) == EXPECTED_ELIGIBLE_GROUPS
                && truth.optInt("eligiblePopulation", -1)
                    == EXPECTED_ELIGIBLE_POPULATION
                && truth.optInt("totalPopulation", -1) == EXPECTED_TOTAL_POPULATION;
            fallbackReason = effective ? "NONE"
                : "R27_MAIN_COLOR_BASIS_CONTRACT_MISMATCH";
            if (!effective) {
                vegetation.setMainColorBasisOpaqueGrassUnlitEnabled(false);
            }
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "R27_MAIN_COLOR_BASIS_PREPARE_"
                + error.getClass().getSimpleName();
            try {
                if (vegetation != null) {
                    vegetation.setMainColorBasisOpaqueGrassUnlitEnabled(false);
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
        out.put("schema", "solum.device_twin.r27_main_color_cost_basis/v1");
        out.put("diagnosticOnly", true);
        out.put("productionCandidate", false);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("fallback", !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("prepareNanos", prepareNanos);
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("experimentOwner",
            "SolumPremiumGrassRenderer.setMainColorBasisOpaqueGrassUnlitEnabled");
        out.put("truth", new JSONObject(truth.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (vegetation != null) {
                vegetation.setMainColorBasisOpaqueGrassUnlitEnabled(false);
            }
        } catch (Throwable ignored) { }
    }
}
