package com.solum.engine.runtime;

import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;

import org.json.JSONObject;

/**
 * Destructive, non-production oracle for the masked shadow-casting vegetation capability class.
 * It performs apply/restore/apply preflight before measurement and leaves all GPU resources alive.
 */
public final class SolumDeviceTwinMaskedShadowVegetationOwnerExperiment
        implements SolumDeviceTwinExperiment {
    private static final int EXPECTED_GROUPS = 117;
    private static final int EXPECTED_LOGICAL_INSTANCES = 5_512;
    private static final long EXPECTED_SOURCE_TRIANGLES_SUBMITTED = 154_711L;

    private SolumPremiumGrassRenderer vegetation;
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private boolean restorePreflightPassed;
    private boolean sameProcessProofRequested;
    private boolean balancedSameProcessProofRequested;
    private String sameProcessProofStatus = "NOT_REQUESTED";
    private String activeProofSegment = "NONE";
    private final JSONObject sameProcessProof = new JSONObject();
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;
    private JSONObject truth = new JSONObject();

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        try {
            sameProcessProofRequested = context.getConfig().optBoolean(
                "sameProcessOwnerProof", false);
            balancedSameProcessProofRequested = context.getConfig().optBoolean(
                "balancedSameProcessOwnerProof", false);
            vegetation = context.getVegetation();
            if (vegetation == null || !vegetation.isReady()) {
                throw new IllegalStateException("source_vegetation_not_ready");
            }
            JSONObject firstApply = apply(false);
            requireExactHidden(firstApply, "P0_HIDE");
            JSONObject restore = apply(true);
            requireExactVisible(restore, "P1_RESTORE");
            restorePreflightPassed = true;
            truth = apply(false);
            requireExactHidden(truth, "P2_HIDE_MEASURED");
            if (sameProcessProofRequested) {
                truth = apply(true);
                requireExactVisible(truth, "P3_SOURCE_FOR_SAME_PROCESS_PROOF");
                sameProcessProofStatus = "SOURCE_SETTLE";
            }
            actual = true;
            effective = true;
            fallbackReason = "NONE";
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "MASKED_SHADOW_OWNER_PREPARE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            restoreSource();
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    /**
     * Three profiler windows share one Engine/process so Mali DVFS/process-start drift cannot be
     * mistaken for the physical Main+Shadow owner bound. This remains a destructive oracle: the
     * selected plants are restored before A1 and hidden again only for the normal B capture.
     */
    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex)
            throws Exception {
        if (!sameProcessProofRequested || phase != Phase.WARMUP) return;
        if (balancedSameProcessProofRequested) {
            beforeBalancedProofFrame(context, frameIndex);
            return;
        }
        if (frameIndex == 10) {
            startProofSegment(context, "A0_SOURCE");
        } else if (frameIndex == 34) {
            stopProofSegment(context, "A0_SOURCE");
            truth = apply(false);
            requireExactHidden(truth, "A0_TO_B_HIDE");
            sameProcessProofStatus = "B_SETTLE";
        } else if (frameIndex == 44) {
            startProofSegment(context, "B_OWNER_REMOVED");
        } else if (frameIndex == 68) {
            stopProofSegment(context, "B_OWNER_REMOVED");
            truth = apply(true);
            requireExactVisible(truth, "B_TO_A1_RESTORE");
            sameProcessProofStatus = "A1_SETTLE";
        } else if (frameIndex == 78) {
            startProofSegment(context, "A1_SOURCE");
        } else if (frameIndex == 102) {
            stopProofSegment(context, "A1_SOURCE");
            truth = apply(false);
            requireExactHidden(truth, "A1_TO_MEASURED_B_HIDE");
            sameProcessProofStatus = "PASS_A0_B_A1_SAME_PROCESS";
        }
    }

    /**
     * Drift-balanced destructive owner bound. Four 20-frame SOURCE blocks and four 20-frame
     * hidden blocks have the same time centroid (S/B/B/S/S/B/B/S). Scene membership changes
     * only at block boundaries; no per-frame production mechanism is implied.
     */
    private void beforeBalancedProofFrame(
            SolumDeviceTwinExperimentContext context, int frameIndex) throws Exception {
        if (frameIndex == 10) {
            startProofSegment(context, "BALANCED_S_B_B_S_S_B_B_S");
            sameProcessProofStatus = "BALANCED_SOURCE_0";
        } else if (frameIndex == 30) {
            truth = apply(false);
            requireExactHidden(truth, "BALANCED_HIDE_0");
            sameProcessProofStatus = "BALANCED_HIDDEN_0_1";
        } else if (frameIndex == 70) {
            truth = apply(true);
            requireExactVisible(truth, "BALANCED_SOURCE_1_2");
            sameProcessProofStatus = "BALANCED_SOURCE_1_2";
        } else if (frameIndex == 110) {
            truth = apply(false);
            requireExactHidden(truth, "BALANCED_HIDE_2_3");
            sameProcessProofStatus = "BALANCED_HIDDEN_2_3";
        } else if (frameIndex == 150) {
            truth = apply(true);
            requireExactVisible(truth, "BALANCED_SOURCE_3");
            sameProcessProofStatus = "BALANCED_SOURCE_3";
        } else if (frameIndex == 170) {
            stopProofSegment(context, "BALANCED_S_B_B_S_S_B_B_S");
            sameProcessProofStatus = "PASS_BALANCED_S_B_B_S_S_B_B_S";
        }
    }

    @Override public boolean isEffective() { return effective; }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.masked_shadow_vegetation_owner/v1");
        out.put("oracleOnly", true);
        out.put("productionAcceptable", false);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("healthy", effective);
        out.put("fallback", !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("selectionOwner", "LIVE_COVERAGE_AND_RENDERABLE_CAPABILITY");
        out.put("coverageClass", "MASKED");
        out.put("castShadows", true);
        out.put("assetNamesUsedForSelection", false);
        out.put("selectedWorkUnits", truth.optInt("selectedGroups", -1));
        out.put("selectedLogicalInstances",
            truth.optInt("selectedLogicalInstances", -1));
        out.put("sourceTrianglesSubmitted",
            truth.optLong("selectedSourceTrianglesSubmitted", -1L));
        out.put("sourceTrianglesNotSubmitted", effective
            ? truth.optLong("selectedSourceTrianglesSubmitted", 0L) : 0L);
        out.put("restorePreflightPassed", restorePreflightPassed);
        out.put("sameProcessProofRequested", sameProcessProofRequested);
        out.put("balancedSameProcessProofRequested", balancedSameProcessProofRequested);
        out.put("sameProcessProofStatus", sameProcessProofStatus);
        out.put("sameProcessProof", new JSONObject(sameProcessProof.toString()));
        out.put("sceneEntityDelta", truth.optInt("sceneEntityDelta", 0));
        out.put("sceneRenderableDelta", truth.optInt("sceneRenderableDelta", 0));
        out.put("resourcesResident", truth.optBoolean("resourcesResident", false));
        out.put("geometryUnchanged", truth.optBoolean("geometryUnchanged", false));
        out.put("materialsUnchanged", truth.optBoolean("materialsUnchanged", false));
        out.put("renderScaleUnchanged",
            truth.optBoolean("renderScaleUnchanged", false));
        out.put("prepareNanos", prepareNanos);
        out.put("truth", new JSONObject(truth.toString()));
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        restoreSource();
    }

    private JSONObject apply(boolean visible) throws Exception {
        return new JSONObject(
            vegetation.setDiagnosticMaskedShadowCasterVisibility(visible));
    }

    private void startProofSegment(
            SolumDeviceTwinExperimentContext context, String id) {
        if (!"NONE".equals(activeProofSegment)) {
            throw new IllegalStateException("owner_proof_profiler_already_active");
        }
        int requestedFrames = id.startsWith("BALANCED_") ? 160 : 24;
        String status = context.getViewer().startFilamentGpuProfiler(requestedFrames, 1);
        if (status == null || !status.startsWith("CAPTURING_")) {
            throw new IllegalStateException(
                "owner_proof_profiler_start_failed_" + safe(status));
        }
        activeProofSegment = id;
        sameProcessProofStatus = "CAPTURING_" + id;
    }

    private void stopProofSegment(
            SolumDeviceTwinExperimentContext context, String id) throws Exception {
        if (!id.equals(activeProofSegment)) {
            throw new IllegalStateException("owner_proof_segment_mismatch_" + id);
        }
        com.solum.engine.render.SolumFilamentGpuProfilerBridge.Snapshot snapshot =
            context.getViewer().stopFilamentGpuProfiler();
        if (snapshot.json == null || snapshot.json.isEmpty()) {
            throw new IllegalStateException(
                "owner_proof_profiler_snapshot_missing_" + safe(snapshot.status));
        }
        sameProcessProof.put(id, new JSONObject(snapshot.json));
        activeProofSegment = "NONE";
        sameProcessProofStatus = "CAPTURED_" + id;
    }

    private static void requireExactHidden(JSONObject value, String stage) {
        requireCommon(value, stage);
        require(!value.optBoolean("actualVisible", true), stage + "_VISIBLE");
        require(value.optInt("sceneEntityDelta", 0) == -EXPECTED_GROUPS,
            stage + "_ENTITY_DELTA");
        require(value.optInt("sceneRenderableDelta", 0) == -EXPECTED_GROUPS,
            stage + "_RENDERABLE_DELTA");
    }

    private static void requireExactVisible(JSONObject value, String stage) {
        requireCommon(value, stage);
        require(value.optBoolean("actualVisible", false), stage + "_NOT_VISIBLE");
        require(value.optInt("sceneEntityDelta", 0) == EXPECTED_GROUPS,
            stage + "_ENTITY_DELTA");
        require(value.optInt("sceneRenderableDelta", 0) == EXPECTED_GROUPS,
            stage + "_RENDERABLE_DELTA");
    }

    private static void requireCommon(JSONObject value, String stage) {
        require(value.optBoolean("applied", false), stage + "_NOT_APPLIED");
        require(value.optBoolean("healthy", false), stage + "_NOT_HEALTHY");
        require(!value.optBoolean("assetNamesUsedForSelection", true),
            stage + "_ASSET_NAME_SELECTION");
        require(value.optInt("selectedGroups", -1) == EXPECTED_GROUPS,
            stage + "_GROUPS");
        require(value.optInt("selectedLogicalInstances", -1)
            == EXPECTED_LOGICAL_INSTANCES, stage + "_INSTANCES");
        require(value.optLong("selectedSourceTrianglesSubmitted", -1L)
            == EXPECTED_SOURCE_TRIANGLES_SUBMITTED, stage + "_TRIANGLES");
    }

    private void restoreSource() {
        try {
            if (vegetation != null && vegetation.isReady()) apply(true);
        } catch (Throwable ignored) { }
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalStateException(reason);
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "UNKNOWN";
        return value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
