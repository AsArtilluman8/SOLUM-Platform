package com.solum.engine.runtime.tessera;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Data-only owner for the bounded Tessera device proof. Runtime state is applied by the Activity;
 * this class owns the exact plan, validation, persisted results and the human-readable summary.
 */
public final class TesseraDeviceProofBenchmark {
    public static final String SCHEMA = "solum.tessera_regional_proof/v7";
    public static final String PLAN_REVISION =
        "PERF_V3_180_PRESENTED_ACCEPTED_STATIC_RUNNING_PLUS_R19_1_V1";
    public static final String GATE0_PLAN_REVISION =
        "PERF_V3_G0_DIAGNOSTICS_OFF_MIN_OFF_180_PRESENTED_V1";
    public static final String T3_PLAN_REVISION =
        "PERF_V3_T3_MASK_AWARE_COVERAGE_A0_B_A1_180_PRESENTED_V2_R21";
    public static final String SENSUS_FOLIAGE_PLAN_REVISION =
        "SENSUS_PATCH2_COMPLETION_FULL_MATRIX_NON_FATAL_OPTIONALS_V5";
    public static final float REFERENCE_SCALE = 0.95f;

    public enum Scenario {
        STATIC,
        CAMERA_MOTION,
        PLAYER_MOTION,
        CAMERA_PLAYER_MOTION,
        STOP_AFTER_MOTION
    }

    public enum Profile {
        BASELINE_OFF,
        LEGACY_V2_072,
        TESSERA_QUALITY_SPATIAL_ONLY,
        TESSERA_QUALITY,
        TESSERA_BALANCED,
        TESSERA_PERFORMANCE,
        TESSERA_ADAPTIVE
    }

    public enum RunMode {
        REGIONAL_PROOF,
        PERF_V3_GATE0,
        PERF_V3_T3,
        SENSUS_FOLIAGE
    }

    public static final class Step {
        public final String id;
        public final Scenario scenario;
        public final Profile profile;
        public final TesseraMode tesseraMode;
        public final float expectedScale;
        public final boolean expectsTessera;
        public final boolean expectsSpatial;
        public final boolean forceCurrent;
        public final String pairedControlId;
        public final boolean performanceMarkersEnabled;
        public final boolean collectExactGpuTiming;
        public final String bracketRole;
        public final boolean expectsMaskAwareCoverage;

        Step(String id, Scenario scenario, Profile profile,
                TesseraMode tesseraMode, float expectedScale,
                boolean expectsTessera, boolean expectsSpatial,
                boolean forceCurrent, String pairedControlId,
                boolean performanceMarkersEnabled, boolean collectExactGpuTiming,
                String bracketRole, boolean expectsMaskAwareCoverage) {
            this.id = id;
            this.scenario = scenario;
            this.profile = profile;
            this.tesseraMode = tesseraMode;
            this.expectedScale = expectedScale;
            this.expectsTessera = expectsTessera;
            this.expectsSpatial = expectsSpatial;
            this.forceCurrent = forceCurrent;
            this.pairedControlId = pairedControlId == null
                ? "" : pairedControlId.trim();
            this.performanceMarkersEnabled = performanceMarkersEnabled;
            this.collectExactGpuTiming = collectExactGpuTiming;
            this.bracketRole = bracketRole == null ? "NONE" : bracketRole.trim();
            this.expectsMaskAwareCoverage = expectsMaskAwareCoverage;
        }

        public boolean cameraMotion() {
            return scenario == Scenario.CAMERA_MOTION
                || scenario == Scenario.CAMERA_PLAYER_MOTION;
        }

        public boolean playerMotion() {
            return scenario == Scenario.PLAYER_MOTION
                || scenario == Scenario.CAMERA_PLAYER_MOTION;
        }

        /** PLAYER_MOTION owns a fixed-relative ARPG follow camera, not a static world camera. */
        public boolean followCamera() {
            return scenario == Scenario.PLAYER_MOTION
                || scenario == Scenario.CAMERA_PLAYER_MOTION;
        }

        public boolean cameraMatrixChanges() {
            return cameraMotion() || followCamera();
        }

        public boolean normalRuntimeDt() {
            // Regional proof isolates renderer motion. Character/controller and scripted camera
            // still advance from frame time; environment dt remains frozen for comparability.
            return false;
        }

        public boolean adaptiveScale() {
            return tesseraMode == TesseraMode.ADAPTIVE;
        }

        public boolean requestsRegionalMotion() {
            return !forceCurrent && scenario != Scenario.STATIC
                && scenario != Scenario.STOP_AFTER_MOTION;
        }

        public boolean sensusCandidateRepresentation() {
            return "CANDIDATE_B".equals(bracketRole)
                || "DYNAMIC_D0".equals(bracketRole)
                || "FROZEN_F".equals(bracketRole)
                || "DYNAMIC_D1".equals(bracketRole);
        }

        public boolean freezesSensusSelector() {
            return "FROZEN_F".equals(bracketRole);
        }

        public boolean dreamStep() {
            return "DREAM_OFF".equals(bracketRole)
                || "DREAM_ON".equals(bracketRole);
        }

        public boolean dreamRequested() {
            return "DREAM_ON".equals(bracketRole);
        }

        /** Same natural D0 decision set, but executed through native Structure Reuse V1. */
        public boolean cardinalStructureReuseStep() {
            return "SENSUS_SELECTOR_DYNAMIC_D1".equals(id);
        }
    }

    private static final class Capture {
        Step step;
        String validation;
        JSONObject oneTap;
    }

    private final List<Step> plan = new ArrayList<>();
    private final List<Capture> captures = new ArrayList<>();
    private String sessionId = "not_started";
    private String status = "not_started";
    private int stepIndex;
    private boolean active;
    private boolean runtimeRestored;
    private String runtimeRestoreDetail = "not_run";
    private JSONObject staticStability = new JSONObject();
    private RunMode runMode = RunMode.REGIONAL_PROOF;

    public TesseraDeviceProofBenchmark() {
        configureRegionalPlan();
    }

    private void configureRegionalPlan() {
        runMode = RunMode.REGIONAL_PROOF;
        plan.clear();
        add("P_static_accepted_current", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "");
        add("Q_running_accepted_current", Scenario.PLAYER_MOTION,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "");
        add("A_player_force_current", Scenario.PLAYER_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, true, "");
        add("B_player_regional_requested", Scenario.PLAYER_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, false,
            "A_player_force_current");
        add("C_camera_force_current", Scenario.CAMERA_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, true, "");
        add("D_camera_regional_requested", Scenario.CAMERA_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, false,
            "C_camera_force_current");
        add("E_camera_player_force_current", Scenario.CAMERA_PLAYER_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, true, "");
        add("F_camera_player_regional_requested", Scenario.CAMERA_PLAYER_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, false,
            "E_camera_player_force_current");
        add("G_stop_after_motion", Scenario.STOP_AFTER_MOTION,
            Profile.TESSERA_BALANCED, TesseraMode.BALANCED,
            TesseraMode.BALANCED.initialSpatialScale, true, true, false, "");
    }

    private void configureGate0Plan() {
        runMode = RunMode.PERF_V3_GATE0;
        plan.clear();
        add("G0_A0_DIAGNOSTICS_OFF", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "",
            false, false, "REFERENCE_A0");
        add("G0_B_METRICS_MIN", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true,
            "G0_A0_DIAGNOSTICS_OFF", true, true, "CANDIDATE_B");
        add("G0_A1_DIAGNOSTICS_OFF", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true,
            "G0_A0_DIAGNOSTICS_OFF", false, false, "REFERENCE_A1");
    }

    private void configureT3Plan() {
        runMode = RunMode.PERF_V3_T3;
        plan.clear();
        add("T3_A0_BASELINE", Scenario.CAMERA_PLAYER_MOTION,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "",
            true, true, "REFERENCE_A0", false);
        add("T3_B_MASK_AWARE_COVERAGE", Scenario.CAMERA_PLAYER_MOTION,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "T3_A0_BASELINE",
            true, true, "CANDIDATE_B", true);
        add("T3_A1_BASELINE", Scenario.CAMERA_PLAYER_MOTION,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            REFERENCE_SCALE, false, false, true, "T3_A0_BASELINE",
            true, true, "REFERENCE_A1", false);
    }

    private void configureSensusFoliagePlan(
            boolean gameplayRelevant, float referenceScale) {
        runMode = RunMode.SENSUS_FOLIAGE;
        plan.clear();
        addSensusBracket("STATIC", Scenario.STATIC, referenceScale);
        // Optional activation/interaction availability never shortens the diagnostic matrix.
        addSensusBracket("CAMERA", Scenario.CAMERA_MOTION, referenceScale);
        addSensusBracket("CHARACTER", Scenario.PLAYER_MOTION, referenceScale);
        addSensusBracket(
            "PLAYER_PLUS_CAMERA", Scenario.CAMERA_PLAYER_MOTION, referenceScale);
        add("SENSUS_SELECTOR_DYNAMIC_D0", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, "",
            true, true, "DYNAMIC_D0");
        add("SENSUS_SELECTOR_FROZEN_F", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true,
            "SENSUS_SELECTOR_DYNAMIC_D0", true, true, "FROZEN_F");
        add("SENSUS_SELECTOR_DYNAMIC_D1", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true,
            "SENSUS_SELECTOR_DYNAMIC_D0", true, true, "DYNAMIC_D1");
        add("SENSUS_DREAM_OFF", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, "",
            true, true, "DREAM_OFF");
        add("SENSUS_DREAM_ON", Scenario.STATIC,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, "",
            true, true, "DREAM_ON");
    }

    private void addSensusBracket(
            String prefix, Scenario scenario, float referenceScale) {
        String a0 = "SENSUS_" + prefix + "_A0";
        add(a0, scenario, Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, "",
            true, true, "REFERENCE_A0");
        add("SENSUS_" + prefix + "_B", scenario,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, a0,
            true, true, "CANDIDATE_B");
        add("SENSUS_" + prefix + "_A1", scenario,
            Profile.BASELINE_OFF, TesseraMode.OFF,
            referenceScale, false, false, true, a0,
            true, true, "REFERENCE_A1");
    }

    private void add(String id, Scenario scenario, Profile profile,
            TesseraMode mode, float expectedScale, boolean tessera,
            boolean spatial, boolean forceCurrent, String pairedControlId) {
        add(id, scenario, profile, mode, expectedScale, tessera, spatial,
            forceCurrent, pairedControlId, true, true, "NONE", false);
    }

    private void add(String id, Scenario scenario, Profile profile,
            TesseraMode mode, float expectedScale, boolean tessera,
            boolean spatial, boolean forceCurrent, String pairedControlId,
            boolean performanceMarkersEnabled, boolean collectExactGpuTiming,
            String bracketRole) {
        plan.add(new Step(id, scenario, profile, mode, expectedScale,
            tessera, spatial, forceCurrent, pairedControlId,
            performanceMarkersEnabled, collectExactGpuTiming, bracketRole, false));
    }

    private void add(String id, Scenario scenario, Profile profile,
            TesseraMode mode, float expectedScale, boolean tessera,
            boolean spatial, boolean forceCurrent, String pairedControlId,
            boolean performanceMarkersEnabled, boolean collectExactGpuTiming,
            String bracketRole, boolean expectsMaskAwareCoverage) {
        plan.add(new Step(id, scenario, profile, mode, expectedScale,
            tessera, spatial, forceCurrent, pairedControlId,
            performanceMarkersEnabled, collectExactGpuTiming, bracketRole,
            expectsMaskAwareCoverage));
    }

    public void start(String requestedSessionId) {
        configureRegionalPlan();
        startConfigured(requestedSessionId);
    }

    public void startGate0(String requestedSessionId) {
        configureGate0Plan();
        startConfigured(requestedSessionId);
    }

    public void startT3(String requestedSessionId) {
        configureT3Plan();
        startConfigured(requestedSessionId);
    }

    public void startSensusFoliage(
            String requestedSessionId, boolean gameplayRelevant,
            float referenceScale) {
        configureSensusFoliagePlan(gameplayRelevant, referenceScale);
        startConfigured(requestedSessionId);
    }

    private void startConfigured(String requestedSessionId) {
        captures.clear();
        sessionId = safe(requestedSessionId);
        status = "running";
        stepIndex = 0;
        active = true;
        runtimeRestored = false;
        runtimeRestoreDetail = "not_run";
        staticStability = new JSONObject();
    }

    /** Restores only a contiguous prefix of locally validated captures. */
    public boolean resumeFromJson(String requestedSessionId, String rawJson) {
        configureRegionalPlan();
        captures.clear();
        try {
            JSONObject root = new JSONObject(rawJson == null ? "{}" : rawJson);
            if (!SCHEMA.equals(root.optString("schema", ""))) return false;
            if (!PLAN_REVISION.equals(root.optString("planRevision", ""))) return false;
            JSONArray previous = root.optJSONArray("captures");
            if (previous == null) return false;
            int count = Math.min(previous.length(), plan.size());
            for (int index = 0; index < count; index++) {
                JSONObject item = previous.optJSONObject(index);
                Step step = plan.get(index);
                JSONObject oneTap = item == null ? null : item.optJSONObject("oneTap");
                String validation = oneTap == null
                    ? "FAIL_ONE_TAP_INCOMPLETE" : validate(oneTap, step);
                if ("PASS".equals(validation) && !step.pairedControlId.isEmpty()) {
                    validation = validatePairStart(
                        oneTap, find(step.pairedControlId), step);
                }
                if (item == null || oneTap == null
                        || !step.id.equals(item.optString("id", ""))
                        || !"PASS".equals(item.optString("validation", ""))
                        || !"PASS".equals(validation)) break;
                Capture capture = new Capture();
                capture.step = step;
                capture.validation = "PASS";
                capture.oneTap = oneTap;
                captures.add(capture);
            }
        } catch (Throwable ignored) {
            captures.clear();
        }
        if (captures.isEmpty() || captures.size() >= plan.size()) {
            captures.clear();
            return false;
        }
        sessionId = safe(requestedSessionId);
        stepIndex = captures.size();
        status = "running_resumed_from_" + captures.get(captures.size() - 1).step.id;
        active = true;
        runtimeRestored = false;
        runtimeRestoreDetail = "not_run";
        staticStability = new JSONObject();
        return true;
    }

    public void cancel(String reason) {
        active = false;
        status = "cancelled_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public boolean hasResult() { return !captures.isEmpty(); }
    public int completedCaptures() { return captures.size(); }
    public int maximumCaptures() { return plan.size(); }
    public RunMode runMode() { return runMode; }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < plan.size()
            ? plan.get(stepIndex) : null;
    }

    public String progressText() {
        Step step = currentStep();
        return step == null ? status + " · " + captures.size() + "/" + plan.size()
            : (stepIndex + 1) + "/" + plan.size() + " · " + step.id;
    }

    public String lastValidation() {
        return captures.isEmpty() ? "NOT_CAPTURED"
            : captures.get(captures.size() - 1).validation;
    }

    public boolean recordCurrentCapture(String rawJson) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("tessera_device_step_missing");
        Capture capture = new Capture();
        capture.step = step;
        try {
            capture.oneTap = new JSONObject(rawJson == null ? "{}" : rawJson);
        } catch (Throwable ignored) {
            capture.oneTap = new JSONObject();
        }
        capture.validation = validate(capture.oneTap, step);
        if (runMode == RunMode.SENSUS_FOLIAGE) {
            capture.validation = normalizeSensusStageValidation(capture.validation);
        }
        if ("PASS".equals(capture.validation) && !step.pairedControlId.isEmpty()) {
            capture.validation = validatePairStart(
                capture.oneTap, find(step.pairedControlId), step);
        }
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= plan.size()) {
            active = false;
            status = "complete_pending_restore";
            return true;
        }
        return false;
    }

    private static String normalizeSensusStageValidation(String validation) {
        String value = safe(validation);
        if ("FAIL_INVALID_CAMERA_FRAMING".equals(value)
                || "FAIL_R18_3_MANNEQUIN_OFFSCREEN".equals(value)) {
            return "STAGE_NOT_MEASURED_CAMERA_FRAMING";
        }
        if ("FAIL_NO_PRESENTED_FRAMES".equals(value)
                || "FAIL_ONE_TAP_INCOMPLETE".equals(value)
                || "FAIL_R18_3_ONE_TAP_INCOMPLETE".equals(value)) {
            return "PERFORMANCE_UNSTABLE_CAPTURE_SAMPLE_TARGET";
        }
        if ("FAIL_R18_3_MOTION_CONTEXT_INVALID".equals(value)
                || "FAIL_R18_3_ROUTE_INCOMPLETE".equals(value)
                || "FAIL_R18_3_ROUTE_COUNTER_SCOPE".equals(value)
                || "FAIL_R18_3_SCENARIO_MOTION_COUNTERS".equals(value)
                || "FAIL_R18_3_CAMERA_ROUTE_NOT_OBSERVED".equals(value)
                || "FAIL_R18_3_PLAYER_ROUTE_NOT_OBSERVED".equals(value)) {
            return "STAGE_NOT_MEASURED_MOTION_CONTEXT";
        }
        return value;
    }

    /** Advances one unavailable optional stage without manufacturing performance samples. */
    public boolean recordCurrentStageOutcome(
            TesseraCardinalLabContract.Severity severity, String detail) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("tessera_device_step_missing");
        if (!TesseraCardinalLabContract.continuesMatrix(severity)) {
            throw new IllegalArgumentException("terminal_stage_outcome_" + severity.name());
        }
        Capture capture = new Capture();
        capture.step = step;
        capture.validation = severity.name() + "_" + safe(detail);
        capture.oneTap = new JSONObject();
        try {
            capture.oneTap.put("status", severity.name());
            capture.oneTap.put("detail", safe(detail));
            capture.oneTap.put("performanceEvidence", JSONObject.NULL);
        } catch (Throwable ignored) { }
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= plan.size()) {
            active = false;
            status = "complete_pending_restore";
            return true;
        }
        status = "running_after_" + severity.name().toLowerCase(Locale.US);
        return false;
    }

    public void markRuntimeRestored(boolean restored) {
        markRuntimeRestored(restored,
            restored ? "all_components_restored" : "unknown_failure");
    }

    public void markRuntimeRestored(boolean restored, String detail) {
        runtimeRestored = restored;
        runtimeRestoreDetail = safe(detail);
        if (status.startsWith("complete")) {
            String validation = overallValidation();
            status = "PASS".equals(validation)
                ? "complete_restored"
                : "complete_" + validation.toLowerCase(Locale.US);
        }
    }

    public void markStaticStability(JSONObject evidence) {
        try {
            staticStability = evidence == null
                ? new JSONObject() : new JSONObject(evidence.toString());
        } catch (Throwable ignored) {
            staticStability = new JSONObject();
        }
    }

    public String overallValidation() {
        if (captures.size() != plan.size()) return "INCOMPLETE";
        boolean partial = false;
        for (Capture capture : captures) {
            if ("PASS".equals(capture.validation)) continue;
            TesseraCardinalLabContract.Severity severity =
                TesseraCardinalLabContract.classify(capture.validation);
            if (TesseraCardinalLabContract.terminatesMatrix(severity)) {
                return capture.validation;
            }
            partial = true;
        }
        String performance = runMode == RunMode.PERF_V3_GATE0
            ? gate0Validation() : runMode == RunMode.PERF_V3_T3
            ? t3Validation() : runMode == RunMode.SENSUS_FOLIAGE
            ? "PASS" : performanceValidation();
        if (!"PASS".equals(performance)) return performance;
        if (runMode == RunMode.PERF_V3_GATE0
                || runMode == RunMode.PERF_V3_T3
                || runMode == RunMode.SENSUS_FOLIAGE) {
            return runtimeRestored
                ? partial ? "COMPLETE_WITH_PARTIAL_EVIDENCE" : "PASS"
                : "FAIL_RUNTIME_RESTORE";
        }
        String stability = staticStability.optString("status", "INCOMPLETE");
        if (!"STABLE_SPATIAL_ALIASING".equals(stability)
                && !"TEMPORAL_SHIMMER".equals(stability)
                && !"INCONCLUSIVE".equals(stability)) {
            return "FAIL_R18_3_V2_NOISE_CLASSIFICATION_INCOMPLETE";
        }
        return runtimeRestored ? "PASS" : "FAIL_RUNTIME_RESTORE";
    }

    public String toJson() {
        JSONObject root = new JSONObject();
        JSONArray output = new JSONArray();
        try {
            root.put("schema", SCHEMA);
            root.put("planRevision", runMode == RunMode.PERF_V3_GATE0
                ? GATE0_PLAN_REVISION : runMode == RunMode.PERF_V3_T3
                ? T3_PLAN_REVISION : runMode == RunMode.SENSUS_FOLIAGE
                ? SENSUS_FOLIAGE_PLAN_REVISION : PLAN_REVISION);
            root.put("runMode", runMode.name());
            root.put("sessionId", sessionId);
            root.put("status", status);
            root.put("runtimeRestored", runtimeRestored);
            root.put("runtimeRestoreDetail", runtimeRestoreDetail);
            String validation = overallValidation();
            root.put("overallValidation",
                "PASS".equals(validation) ? "PASS" : "FAIL");
            root.put("overallFailureReason", validation);
            root.put("captureCount", captures.size());
            root.put("maximumCaptures", plan.size());
            root.put("publicStageCount", runMode == RunMode.REGIONAL_PROOF
                ? 8 : runMode == RunMode.SENSUS_FOLIAGE ? 5 : 3);
            root.put("acceptedCurrentSceneCaptureCount",
                runMode == RunMode.REGIONAL_PROOF ? 2
                    : runMode == RunMode.SENSUS_FOLIAGE ? 8 : 3);
            root.put("regionalMatchedCaptureCount",
                runMode == RunMode.REGIONAL_PROOF ? 6
                    : runMode == RunMode.SENSUS_FOLIAGE ? 12 : 0);
            root.put("recoveryCaptureCount",
                runMode == RunMode.REGIONAL_PROOF ? 1 : 0);
            root.put("regionalPhase",
                runMode == RunMode.PERF_V3_GATE0
                    ? "NOT_APPLICABLE_MEASUREMENT_INTEGRITY"
                    : runMode == RunMode.PERF_V3_T3
                    ? "NOT_APPLICABLE_T3_CURRENT_COVERAGE_DEPTH"
                    : runMode == RunMode.SENSUS_FOLIAGE
                    ? "SENSUS_PROJECTED_ERROR_A0_B_A1"
                    : "R19_1_EXACT_COVERAGE_AND_ADAPTIVE_GATE");
            root.put("cameraReprojection", runMode == RunMode.REGIONAL_PROOF);
            root.put("earlySkipEnabled", runMode == RunMode.REGIONAL_PROOF);
            root.put("deterministicRouteContract",
                TesseraDeterministicRoute.CONTRACT);
            root.put("staticStability", staticStability);
            for (Capture capture : captures) {
                JSONObject item = new JSONObject();
                item.put("id", capture.step.id);
                item.put("scenario", capture.step.scenario.name());
                item.put("profile", capture.step.profile.name());
                item.put("pairedControlId", capture.step.pairedControlId);
                item.put("performanceMarkersEnabled",
                    capture.step.performanceMarkersEnabled);
                item.put("collectExactGpuTiming", capture.step.collectExactGpuTiming);
                item.put("bracketRole", capture.step.bracketRole);
                item.put("maskAwareCoverageRequested",
                    capture.step.expectsMaskAwareCoverage);
                item.put("validation", capture.validation);
                item.put("oneTap", capture.oneTap);
                output.put(item);
            }
            root.put("captures", output);
            root.put("derived", runMode == RunMode.PERF_V3_GATE0
                ? gate0DerivedJson() : runMode == RunMode.PERF_V3_T3
                ? t3DerivedJson() : runMode == RunMode.SENSUS_FOLIAGE
                ? new JSONObject().put("owner", "SolumSensusFoliageTestHarness")
                : derivedJson());
        } catch (Throwable ignored) {
            // JSONObject created above remains a valid best-effort diagnostic.
        }
        return root.toString();
    }

    public String toRussianSummary() {
        if (runMode == RunMode.PERF_V3_GATE0) return gate0RussianSummary();
        if (runMode == RunMode.PERF_V3_T3) return t3RussianSummary();
        if (runMode == RunMode.SENSUS_FOLIAGE) {
            return "SOLUM SENSUS FOLIAGE CAPTURE SCHEDULER\n"
                + "Status: " + status + "\n"
                + "Restore: " + runtimeRestoreDetail + "\n"
                + "Captures: " + captures.size() + "/" + plan.size() + "\n"
                + "Verdict owner: SolumSensusFoliageTestHarness\n";
        }
        StringBuilder out = new StringBuilder(16384);
        out.append("SOLUM — TESSERA REGIONAL R19.1 EXACT COVERAGE\n")
            .append("Status: ").append(status).append('\n')
            .append("Restore: ").append(runtimeRestoreDetail).append('\n')
            .append("Captures: ").append(captures.size()).append('/')
            .append(plan.size()).append("\n\n")
            .append("ID | PAIR | SCENARIO | GPU p50/p95 | FPS | COLOR p50 | SCALE | REUSE/CURRENT | VALIDATION\n");
        for (Capture capture : captures) {
            JSONObject gpu = capture.oneTap.optJSONObject("filamentGpuProfile");
            JSONObject truth = capture.oneTap.optJSONObject("tesseraDeviceTruth");
            out.append(capture.step.id).append(" | ")
                .append(capture.step.pairedControlId.isEmpty()
                    ? "CONTROL/RECOVERY" : capture.step.pairedControlId).append(" | ")
                .append(capture.step.scenario.name()).append(" | ")
                .append(display(number(gpu, "filamentFrameP50Ms"))).append('/')
                .append(display(number(gpu, "filamentFrameP95Ms"))).append(" | ")
                .append(display(capture.oneTap.optDouble("presentedFps", Double.NaN)))
                .append(" | ").append(display(number(gpu, "mainColorP50Ms")))
                .append(" | ").append(display(number(truth, "effectiveScale")))
                .append(" | ").append(display(number(truth, "reusePercent")))
                .append('/').append(display(number(truth, "currentPercent")))
                .append(" | ").append(capture.validation).append('\n');
        }
        JSONObject derived = derivedJson();
        out.append("\nAccepted current scene static GPU p50/p95: ")
            .append(display(derived.optDouble(
                "acceptedStaticGpuP50Ms", Double.NaN))).append('/')
            .append(display(derived.optDouble(
                "acceptedStaticGpuP95Ms", Double.NaN))).append(" ms")
            .append("; FPS=")
            .append(display(derived.optDouble(
                "acceptedStaticPresentedFps", Double.NaN))).append('\n')
            .append("Accepted current scene running GPU p50/p95: ")
            .append(display(derived.optDouble(
                "acceptedRunningGpuP50Ms", Double.NaN))).append('/')
            .append(display(derived.optDouble(
                "acceptedRunningGpuP95Ms", Double.NaN))).append(" ms")
            .append("; FPS=")
            .append(display(derived.optDouble(
                "acceptedRunningPresentedFps", Double.NaN))).append('\n')
            .append("Accepted static/running audit: ")
            .append(derived.optString(
                "acceptedSceneAuditStatus", "INCOMPLETE")).append('\n');
        out.append("\nMatched player GPU delta: ")
            .append(displaySigned(derived.optDouble(
                "playerMotionGpuDeltaPercent", Double.NaN))).append("%\n")
            .append("Matched camera GPU delta: ")
            .append(displaySigned(derived.optDouble(
                "cameraMotionGpuDeltaPercent", Double.NaN))).append("%\n")
            .append("Matched camera+player GPU delta: ")
            .append(displaySigned(derived.optDouble(
                "cameraPlayerGpuDeltaPercent", Double.NaN))).append("%\n")
            .append("Exact GPU coverage: ")
            .append(derived.optString("exactCoverageStatus", "UNAVAILABLE"))
            .append('\n')
            .append("Stop reuse recovery: ")
            .append(display(derived.optDouble("stopReusePercent", Double.NaN)))
            .append("%\nRegional path: R19_OPAQUE_EARLY_SKIP_FAIL_CLOSED\n")
            .append("Static final-output stability: ")
            .append(staticStability.optString("status", "INCOMPLETE"))
            .append('\n')
            .append("Optimization: ")
            .append(derived.optString("performanceVerdict", "INCOMPLETE"))
            .append('\n')
            .append("Device visual verdict: PENDING_DEVICE\n");
        return out.toString();
    }

    private String gate0RussianSummary() {
        JSONObject derived = gate0DerivedJson();
        return "SOLUM PERF V3 — G0 MEASUREMENT INTEGRITY\n"
            + "Status: " + status + "\n"
            + "Validation: " + overallValidation() + "\n"
            + "Restore: " + runtimeRestoreDetail + "\n"
            + "Captures: " + captures.size() + "/" + plan.size() + "\n"
            + "Bracket: A0 diagnostics-off → B exact metrics → A1 diagnostics-off\n"
            + "Reference Presented p50 drift: "
                + display(derived.optDouble(
                    "referencePresentedP50DriftPercent", Double.NaN)) + "%\n"
            + "Metrics-min Presented p50 overhead: "
                + display(derived.optDouble(
                    "metricsMinPresentedP50OverheadMs", Double.NaN)) + " ms\n"
            + "Metrics-min callback mean/p95 overhead: "
                + display(derived.optDouble(
                    "metricsMinCallbackMeanOverheadMs", Double.NaN)) + "/"
                + display(derived.optDouble(
                    "metricsMinCallbackP95OverheadMs", Double.NaN)) + " ms\n"
            + "Thermal stable: " + derived.optBoolean("thermalStable", false) + "\n"
            + "Video: NONE; I/O in measured window: NONE\n"
            + "Device visual verdict: PENDING_USER\n";
    }

    private String t3RussianSummary() {
        JSONObject derived = t3DerivedJson();
        return "SOLUM PERF V3 — T3 MASK-AWARE COVERAGE\n"
            + "Status: " + status + "\n"
            + "Validation: " + overallValidation() + "\n"
            + "Restore: " + runtimeRestoreDetail + "\n"
            + "Captures: " + captures.size() + "/" + plan.size() + "\n"
            + "Bracket: A0 baseline → B T3 current masked depth → A1 baseline\n"
            + "Route: deterministic camera + player; 25 Meadow families unchanged\n"
            + "Reference GPU p50/p95: "
                + display(derived.optDouble("referenceGpuP50Ms", Double.NaN)) + "/"
                + display(derived.optDouble("referenceGpuP95Ms", Double.NaN)) + " ms\n"
            + "T3 GPU p50/p95: "
                + display(derived.optDouble("candidateGpuP50Ms", Double.NaN)) + "/"
                + display(derived.optDouble("candidateGpuP95Ms", Double.NaN)) + " ms\n"
            + "Main Color delta p50: "
                + displaySigned(derived.optDouble(
                    "mainColorP50DeltaPercent", Double.NaN)) + "%\n"
            + "Presented FPS delta: "
                + displaySigned(derived.optDouble(
                    "presentedFpsDeltaPercent", Double.NaN)) + "%\n"
            + "Native T3 actual: "
                + derived.optBoolean("candidateNativeActual", false) + "\n"
            + "No asset/instance/two-sided/texture/render-scale change\n"
            + "Device visual verdict: PENDING_USER\n";
    }

    private String t3Validation() {
        Capture a0 = find("T3_A0_BASELINE");
        Capture candidate = find("T3_B_MASK_AWARE_COVERAGE");
        Capture a1 = find("T3_A1_BASELINE");
        if (a0 == null || candidate == null || a1 == null
                || !"PASS".equals(a0.validation)
                || !"PASS".equals(candidate.validation)
                || !"PASS".equals(a1.validation)) {
            return "FAIL_T3_BRACKET_EVIDENCE_INVALID";
        }
        if (!thermalStable(a0) || !thermalStable(candidate) || !thermalStable(a1)) {
            return "FAIL_T3_THERMAL_CHANGED_INSIDE_SEGMENT";
        }
        double a0Gpu = gpuP50(a0);
        double a1Gpu = gpuP50(a1);
        if (!Double.isFinite(a0Gpu) || !Double.isFinite(a1Gpu)
                || percentDifference(a0Gpu, a1Gpu) > 7.5) {
            return "FAIL_T3_REFERENCE_ORDER_OR_THERMAL_DRIFT";
        }
        JSONObject a0Profile = a0.oneTap.optJSONObject("filamentGpuProfile");
        JSONObject candidateProfile =
            candidate.oneTap.optJSONObject("filamentGpuProfile");
        JSONObject a1Profile = a1.oneTap.optJSONObject("filamentGpuProfile");
        if (a0Profile == null || candidateProfile == null || a1Profile == null
                || a0Profile.optInt("sampledFrames", 0) < 30
                || candidateProfile.optInt("sampledFrames", 0) < 30
                || a1Profile.optInt("sampledFrames", 0) < 30) {
            return "FAIL_T3_GPU_SAMPLE_COUNT_BELOW_30";
        }
        double referenceP50 = medianPair(a0Gpu, a1Gpu);
        double candidateP50 = number(candidateProfile, "filamentFrameP50Ms");
        double referenceP95 = medianPair(
            number(a0Profile, "filamentFrameP95Ms"),
            number(a1Profile, "filamentFrameP95Ms"));
        double candidateP95 = number(candidateProfile, "filamentFrameP95Ms");
        double referenceFps = medianPair(
            a0.oneTap.optDouble("presentedFps", Double.NaN),
            a1.oneTap.optDouble("presentedFps", Double.NaN));
        double candidateFps =
            candidate.oneTap.optDouble("presentedFps", Double.NaN);
        if (!finite(referenceP50, candidateP50, referenceP95, candidateP95,
                referenceFps, candidateFps)) {
            return "FAIL_T3_METRICS_INCOMPLETE";
        }
        if (!(candidateP50 < referenceP50)) return "FAIL_T3_GPU_P50_NOT_LOWER";
        if (!(candidateP95 <= referenceP95)) return "FAIL_T3_GPU_P95_REGRESSION";
        double referenceColor = medianPair(
            number(a0Profile, "mainColorP50Ms"),
            number(a1Profile, "mainColorP50Ms"));
        double candidateColor = number(candidateProfile, "mainColorP50Ms");
        if (Double.isFinite(referenceColor) && Double.isFinite(candidateColor)
                && !(candidateColor < referenceColor)) {
            return "FAIL_T3_MAIN_COLOR_NOT_LOWER";
        }
        if (!(candidateFps > referenceFps)) return "FAIL_T3_PRESENTED_FPS_NOT_HIGHER";
        return "PASS";
    }

    private JSONObject t3DerivedJson() {
        JSONObject result = new JSONObject();
        Capture a0 = find("T3_A0_BASELINE");
        Capture candidate = find("T3_B_MASK_AWARE_COVERAGE");
        Capture a1 = find("T3_A1_BASELINE");
        try {
            double referenceGpuP50 = medianPair(gpuP50(a0), gpuP50(a1));
            double referenceGpuP95 = medianPair(
                number(a0 == null ? null : a0.oneTap.optJSONObject("filamentGpuProfile"),
                    "filamentFrameP95Ms"),
                number(a1 == null ? null : a1.oneTap.optJSONObject("filamentGpuProfile"),
                    "filamentFrameP95Ms"));
            JSONObject candidateGpu = candidate == null ? null
                : candidate.oneTap.optJSONObject("filamentGpuProfile");
            double candidateGpuP50 = number(candidateGpu, "filamentFrameP50Ms");
            double candidateGpuP95 = number(candidateGpu, "filamentFrameP95Ms");
            double referenceColor = medianPair(
                number(a0 == null ? null : a0.oneTap.optJSONObject("filamentGpuProfile"),
                    "mainColorP50Ms"),
                number(a1 == null ? null : a1.oneTap.optJSONObject("filamentGpuProfile"),
                    "mainColorP50Ms"));
            double candidateColor = number(candidateGpu, "mainColorP50Ms");
            double candidateCoverage = number(
                candidateGpu, "maskAwareCoverageP50Ms");
            double referenceFps = medianPair(
                a0 == null ? Double.NaN
                    : a0.oneTap.optDouble("presentedFps", Double.NaN),
                a1 == null ? Double.NaN
                    : a1.oneTap.optDouble("presentedFps", Double.NaN));
            double candidateFps = candidate == null ? Double.NaN
                : candidate.oneTap.optDouble("presentedFps", Double.NaN);
            JSONObject candidateTruth = candidate == null ? null
                : candidate.oneTap.optJSONObject("tesseraDeviceTruth");
            result.put("validation", t3Validation());
            result.put("referenceGpuP50Ms", finiteOrNull(referenceGpuP50));
            result.put("referenceGpuP95Ms", finiteOrNull(referenceGpuP95));
            result.put("candidateGpuP50Ms", finiteOrNull(candidateGpuP50));
            result.put("candidateGpuP95Ms", finiteOrNull(candidateGpuP95));
            result.put("gpuP50DeltaPercent", finiteOrNull(referenceGpuP50 > 0.0
                ? (candidateGpuP50 - referenceGpuP50) * 100.0 / referenceGpuP50
                : Double.NaN));
            result.put("mainColorP50DeltaPercent", finiteOrNull(referenceColor > 0.0
                ? (candidateColor - referenceColor) * 100.0 / referenceColor
                : Double.NaN));
            result.put("candidateCoverageP50Ms", finiteOrNull(candidateCoverage));
            result.put("presentedFpsDeltaPercent", finiteOrNull(referenceFps > 0.0
                ? (candidateFps - referenceFps) * 100.0 / referenceFps
                : Double.NaN));
            result.put("candidateNativeActual", candidateTruth != null
                && candidateTruth.optBoolean("t3MaskAwareCoverageActual", false));
            result.put("candidateEligibleDrawCommands", candidateTruth == null ? 0L
                : candidateTruth.optLong("t3EligibleDrawCommands", 0L));
            result.put("qualityContract",
                "CURRENT_VISIBILITY_FULL_RES_DEPTH_MASKED_GE_READ_ONLY_"
                    + "DOUBLE_SIDED_SOURCE_PBR_UNCHANGED_A2C_DEVICE_VISUAL_GATE");
            result.put("promotion", "PENDING_DEVICE_VISUAL_EQUIVALENCE");
        } catch (Throwable ignored) { }
        return result;
    }

    private JSONObject derivedJson() {
        JSONObject result = new JSONObject();
        Capture acceptedStatic = find("P_static_accepted_current");
        Capture acceptedRunning = find("Q_running_accepted_current");
        Capture playerControl = find("A_player_force_current");
        Capture playerRequested = find("B_player_regional_requested");
        Capture cameraControl = find("C_camera_force_current");
        Capture cameraRequested = find("D_camera_regional_requested");
        Capture combinedControl = find("E_camera_player_force_current");
        Capture combinedRequested = find("F_camera_player_regional_requested");
        Capture stopped = find("G_stop_after_motion");
        try {
            appendAcceptedSceneCapture(result, "acceptedStatic", acceptedStatic);
            appendAcceptedSceneCapture(result, "acceptedRunning", acceptedRunning);
            double staticGpu = gpuP50(acceptedStatic);
            double runningGpu = gpuP50(acceptedRunning);
            result.put("acceptedRunningVsStaticGpuDeltaPercent", finiteOrNull(
                staticGpu > 0.0 && Double.isFinite(runningGpu)
                    ? (runningGpu - staticGpu) * 100.0 / staticGpu
                    : Double.NaN));
            result.put("acceptedSceneAuditStatus",
                acceptedStatic != null && acceptedRunning != null
                        && "PASS".equals(acceptedStatic.validation)
                        && "PASS".equals(acceptedRunning.validation)
                    ? "PASS_EXACT_STATIC_AND_DETERMINISTIC_RUNNING"
                    : "INCOMPLETE_OR_INVALID");
            appendPair(result, "playerMotion", playerControl, playerRequested);
            appendPair(result, "cameraMotion", cameraControl, cameraRequested);
            appendPair(result, "cameraPlayer", combinedControl, combinedRequested);
            JSONObject requestedTruth = playerRequested == null ? null
                : playerRequested.oneTap.optJSONObject("tesseraDeviceTruth");
            result.put("exactCoverageStatus", requestedTruth != null
                    && requestedTruth.optBoolean("actualCoverageAvailable", false)
                ? "AVAILABLE" : "UNAVAILABLE");
            result.put("optimizationDecision",
                "R19_EXACT_COVERAGE_AND_MATCHED_GPU_GATE");
            result.put("performanceVerdict", performanceValidation());
            result.put("tesseraProductionAuthorization",
                "PASS".equals(performanceValidation())
                    ? "PENDING_DEVICE_VISUAL_EQUIVALENCE"
                    : "NOT_AUTHORIZED_FAIL_CLOSED");
            result.put("qualityNeutralDecision",
                "NO_RUNTIME_QUALITY_REDUCTION_FROM_PROFILER_"
                    + "OPTIMIZE_ONLY_MEASURED_OWNER_AFTER_MATCHING_ZIP");
            JSONObject stopTruth = stopped == null ? null
                : stopped.oneTap.optJSONObject("tesseraDeviceTruth");
            result.put("stopReusePercent", finiteOrNull(
                number(stopTruth, "reusePercent")));
        } catch (Throwable ignored) { }
        return result;
    }

    private static void appendAcceptedSceneCapture(
            JSONObject output, String prefix, Capture capture) throws Exception {
        JSONObject oneTap = capture == null ? null : capture.oneTap;
        JSONObject gpu = oneTap == null ? null
            : oneTap.optJSONObject("filamentGpuProfile");
        output.put(prefix + "Validation",
            capture == null ? "MISSING" : capture.validation);
        output.put(prefix + "PresentedFps", finiteOrNull(
            oneTap == null ? Double.NaN
                : oneTap.optDouble("presentedFps", Double.NaN)));
        output.put(prefix + "GpuP50Ms", finiteOrNull(
            number(gpu, "filamentFrameP50Ms")));
        output.put(prefix + "GpuP95Ms", finiteOrNull(
            number(gpu, "filamentFrameP95Ms")));
        output.put(prefix + "GpuP99Ms", finiteOrNull(
            number(gpu, "filamentFrameP99Ms")));
        output.put(prefix + "FilamentDistributions",
            gpu == null || gpu.optJSONArray("distributions") == null
                ? new JSONArray() : gpu.optJSONArray("distributions"));
    }

    private static void appendPair(JSONObject output, String prefix,
            Capture control, Capture requested) throws Exception {
        double controlGpu = gpuP50(control);
        double requestedGpu = gpuP50(requested);
        double delta = controlGpu > 0.0 && Double.isFinite(requestedGpu)
            ? (requestedGpu - controlGpu) * 100.0 / controlGpu : Double.NaN;
        output.put(prefix + "ControlGpuP50Ms", finiteOrNull(controlGpu));
        output.put(prefix + "RequestedGpuP50Ms", finiteOrNull(requestedGpu));
        output.put(prefix + "GpuDeltaPercent", finiteOrNull(delta));
    }

    private Capture find(String id) {
        for (Capture capture : captures) {
            if (capture.step.id.equals(id)) return capture;
        }
        return null;
    }

    private static double gpuP50(Capture capture) {
        return capture == null ? Double.NaN
            : number(capture.oneTap.optJSONObject("filamentGpuProfile"),
                "filamentFrameP50Ms");
    }

    private String performanceValidation() {
        String player = validatePerformancePair(
            find("A_player_force_current"), find("B_player_regional_requested"));
        if (!"PASS".equals(player)) return "FAIL_R19_PLAYER_" + player;
        String camera = validatePerformancePair(
            find("C_camera_force_current"), find("D_camera_regional_requested"));
        if (!"PASS".equals(camera)) return "FAIL_R19_CAMERA_" + camera;
        String combined = validatePerformancePair(
            find("E_camera_player_force_current"),
            find("F_camera_player_regional_requested"));
        return "PASS".equals(combined)
            ? "PASS" : "FAIL_R19_COMBINED_" + combined;
    }

    private String gate0Validation() {
        Capture a0 = find("G0_A0_DIAGNOSTICS_OFF");
        Capture b = find("G0_B_METRICS_MIN");
        Capture a1 = find("G0_A1_DIAGNOSTICS_OFF");
        if (a0 == null || b == null || a1 == null
                || !"PASS".equals(a0.validation)
                || !"PASS".equals(b.validation)
                || !"PASS".equals(a1.validation)) {
            return "FAIL_G0_BRACKET_EVIDENCE_INVALID";
        }
        double a0Frame = timing(a0, "acceptedFrameInterval", "p50");
        double bFrame = timing(b, "acceptedFrameInterval", "p50");
        double a1Frame = timing(a1, "acceptedFrameInterval", "p50");
        double a0Callback = timing(a0, "callback", "mean");
        double bCallback = timing(b, "callback", "mean");
        double a1Callback = timing(a1, "callback", "mean");
        double a0CallbackP95 = timing(a0, "callback", "p95");
        double bCallbackP95 = timing(b, "callback", "p95");
        double a1CallbackP95 = timing(a1, "callback", "p95");
        if (!finite(a0Frame, bFrame, a1Frame, a0Callback, bCallback, a1Callback,
                a0CallbackP95, bCallbackP95, a1CallbackP95)) {
            return "FAIL_G0_METRICS_INCOMPLETE";
        }
        double frameCenter = medianPair(a0Frame, a1Frame);
        double frameDrift = percentDifference(a0Frame, a1Frame);
        if (!(frameDrift <= 5.0)) return "FAIL_G0_REFERENCE_THERMAL_OR_ORDER_DRIFT";
        if (!thermalStable(a0) || !thermalStable(b) || !thermalStable(a1)) {
            return "FAIL_G0_THERMAL_CHANGED_INSIDE_SEGMENT";
        }
        double callbackOverhead = bCallback - medianPair(a0Callback, a1Callback);
        double callbackP95Overhead = bCallbackP95
            - medianPair(a0CallbackP95, a1CallbackP95);
        if (callbackOverhead > 1.0) return "FAIL_G0_MEAN_OVERHEAD_ABOVE_1MS";
        if (callbackP95Overhead > 1.0) return "FAIL_G0_P95_SPIKE_ABOVE_1MS";
        double frameTolerance = Math.max(1.0, frameCenter * 0.02);
        if (bFrame - frameCenter > frameTolerance) {
            return "FAIL_G0_PRESENTED_OVERHEAD_ABOVE_NOISE_GATE";
        }
        return "PASS";
    }

    private JSONObject gate0DerivedJson() {
        JSONObject result = new JSONObject();
        Capture a0 = find("G0_A0_DIAGNOSTICS_OFF");
        Capture b = find("G0_B_METRICS_MIN");
        Capture a1 = find("G0_A1_DIAGNOSTICS_OFF");
        try {
            double a0Frame = timing(a0, "acceptedFrameInterval", "p50");
            double bFrame = timing(b, "acceptedFrameInterval", "p50");
            double a1Frame = timing(a1, "acceptedFrameInterval", "p50");
            double a0Callback = timing(a0, "callback", "mean");
            double bCallback = timing(b, "callback", "mean");
            double a1Callback = timing(a1, "callback", "mean");
            double a0CallbackP95 = timing(a0, "callback", "p95");
            double bCallbackP95 = timing(b, "callback", "p95");
            double a1CallbackP95 = timing(a1, "callback", "p95");
            result.put("bracket", "A0_DIAGNOSTICS_OFF_B_METRICS_MIN_A1_DIAGNOSTICS_OFF");
            result.put("validation", gate0Validation());
            result.put("referencePresentedP50DriftPercent",
                finiteOrNull(percentDifference(a0Frame, a1Frame)));
            result.put("metricsMinPresentedP50OverheadMs",
                finiteOrNull(bFrame - medianPair(a0Frame, a1Frame)));
            result.put("metricsMinCallbackMeanOverheadMs",
                finiteOrNull(bCallback - medianPair(a0Callback, a1Callback)));
            result.put("metricsMinCallbackP95OverheadMs",
                finiteOrNull(bCallbackP95
                    - medianPair(a0CallbackP95, a1CallbackP95)));
            result.put("meanOverheadLimitMs", 1.0);
            result.put("p95OverheadLimitMs", 1.0);
            result.put("thermalStable", thermalStable(a0)
                && thermalStable(b) && thermalStable(a1));
            result.put("noVideo", true);
            result.put("noIoDuringMeasuredWindow", true);
            result.put("referenceInstrumentation",
                "PRESENTED_COUNTER_AND_CPU_RING_ONLY_NO_GPU_PROFILER_NO_NAMED_MARKERS");
            result.put("candidateInstrumentation",
                "EXACT_GPU_TIMESTAMPS_PLUS_NAMED_SCOPES_AND_CPU_RING");
        } catch (Throwable ignored) { }
        return result;
    }

    private static double timing(Capture capture, String owner, String metric) {
        if (capture == null || capture.oneTap == null) return Double.NaN;
        JSONObject timings = capture.oneTap.optJSONObject("timingsMs");
        JSONObject values = timings == null ? null : timings.optJSONObject(owner);
        return number(values, metric);
    }

    private static boolean thermalStable(Capture capture) {
        if (capture == null || capture.oneTap == null) return false;
        JSONObject system = capture.oneTap.optJSONObject("system");
        JSONObject start = system == null ? null : system.optJSONObject("start");
        JSONObject end = system == null ? null : system.optJSONObject("end");
        int startStatus = start == null ? -1 : start.optInt("thermalStatus", -1);
        int endStatus = end == null ? -1 : end.optInt("thermalStatus", -1);
        return startStatus >= 0 && startStatus == endStatus;
    }

    private static double medianPair(double left, double right) {
        return Double.isFinite(left) && Double.isFinite(right)
            ? (left + right) * 0.5 : Double.NaN;
    }

    private static double percentDifference(double left, double right) {
        double center = medianPair(left, right);
        return center > 0.0 ? Math.abs(left - right) * 100.0 / center : Double.NaN;
    }

    private static boolean finite(double... values) {
        if (values == null) return false;
        for (double value : values) if (!Double.isFinite(value)) return false;
        return true;
    }

    private static String validatePerformancePair(
            Capture control, Capture requested) {
        if (control == null || requested == null
                || !"PASS".equals(control.validation)
                || !"PASS".equals(requested.validation)) {
            return "EVIDENCE_INVALID";
        }
        JSONObject controlGpu = control.oneTap.optJSONObject("filamentGpuProfile");
        JSONObject requestedGpu = requested.oneTap.optJSONObject("filamentGpuProfile");
        double controlP50 = number(controlGpu, "filamentFrameP50Ms");
        double requestedP50 = number(requestedGpu, "filamentFrameP50Ms");
        double controlP95 = number(controlGpu, "filamentFrameP95Ms");
        double requestedP95 = number(requestedGpu, "filamentFrameP95Ms");
        int controlSamples = controlGpu == null ? 0
            : controlGpu.optInt("sampledFrames", 0);
        int requestedSamples = requestedGpu == null ? 0
            : requestedGpu.optInt("sampledFrames", 0);
        double controlColor = number(controlGpu, "mainColorP50Ms");
        double requestedColor = number(requestedGpu, "mainColorP50Ms");
        double controlFps = control.oneTap.optDouble("presentedFps", Double.NaN);
        double requestedFps = requested.oneTap.optDouble("presentedFps", Double.NaN);
        if (!Double.isFinite(controlP50) || !Double.isFinite(requestedP50)
                || !Double.isFinite(controlP95) || !Double.isFinite(requestedP95)
                || !Double.isFinite(controlFps) || !Double.isFinite(requestedFps)) {
            return "METRICS_INCOMPLETE";
        }
        if (controlSamples < 30 || requestedSamples < 30) {
            return "GPU_SAMPLE_COUNT_BELOW_30";
        }
        if (!(requestedP50 < controlP50)) return "GPU_P50_NOT_LOWER";
        if (!(requestedP95 <= controlP95)) return "GPU_P95_REGRESSION";
        // The pinned R19 profiler can exhaust its pass-query budget before reaching Color in a
        // force-current window. Whole-frame GPU timestamps remain exact; compare Main Color only
        // when the same metric is present in both members of the matched pair.
        if (Double.isFinite(controlColor) && Double.isFinite(requestedColor)
                && !(requestedColor < controlColor)) {
            return "MAIN_COLOR_NOT_LOWER";
        }
        if (!(requestedFps > controlFps)) return "PRESENTED_FPS_NOT_HIGHER";
        return "PASS";
    }

    private static String validate(JSONObject root, Step step) {
        if (root == null) {
            return "FAIL_ONE_TAP_INCOMPLETE";
        }
        if (!(root.optDouble("presentedFps", 0.0) > 0.0)) {
            return "FAIL_NO_PRESENTED_FRAMES";
        }
        JSONObject truth = root.optJSONObject("tesseraDeviceTruth");
        if (truth == null) return "FAIL_RUNTIME_TRUTH_MISSING";
        if (!"solum.tessera_device_runtime_truth/v6".equals(
                truth.optString("schema", ""))) {
            return "FAIL_RUNTIME_TRUTH_SCHEMA";
        }
        String oneTapStatus = root.optString("status", "");
        if (!"complete".equals(oneTapStatus)
                && !"complete_context_changed".equals(oneTapStatus)) {
            return "FAIL_R18_3_ONE_TAP_INCOMPLETE";
        }
        if (step.playerMotion()
                && (!truth.optBoolean("characterFramingValid", false)
                    || !truth.optBoolean("characterVisible", false)
                    || !truth.optBoolean("followCameraActual", false))) {
            return "FAIL_INVALID_CAMERA_FRAMING";
        }
        if (!truth.optBoolean("motionContextValid", false)) {
            return "FAIL_R18_3_MOTION_CONTEXT_INVALID";
        }
        if (!truth.optBoolean("routeComplete", false)
                || truth.optInt("routeSampleCount", -1)
                    != TesseraDeterministicRoute.MEASUREMENT_SAMPLE_COUNT
                || truth.optString("routeDigest", "").isEmpty()) {
            return "FAIL_R18_3_ROUTE_INCOMPLETE";
        }
        if (!"FIRST_180_ACCEPTED_FILAMENT_FRAMES".equals(
                truth.optString("routeCounterScope", ""))) {
            return "FAIL_R18_3_ROUTE_COUNTER_SCOPE";
        }
        if (!truth.optBoolean("scenarioMotionValid", false)) {
            return "FAIL_R18_3_SCENARIO_MOTION_COUNTERS";
        }
        if (step.cameraMatrixChanges()
                && truth.optInt("cameraChangedSamples", 0) <= 0) {
            return "FAIL_R18_3_CAMERA_ROUTE_NOT_OBSERVED";
        }
        if (!step.cameraMatrixChanges()
                && truth.optInt("cameraChangedSamples", -1) != 0) {
            return "FAIL_R18_3_UNEXPECTED_CAMERA_MOTION";
        }
        if (step.playerMotion()
                && truth.optInt("playerChangedSamples", 0) <= 0) {
            return "FAIL_R18_3_PLAYER_ROUTE_NOT_OBSERVED";
        }
        if (!step.playerMotion()
                && truth.optInt("playerChangedSamples", -1) != 0) {
            return "FAIL_R18_3_UNEXPECTED_PLAYER_MOTION";
        }
        if (!"FILAMENT_VIEW_PROJECTION_MATRIX".equals(
                truth.optString("cameraTruthOwner", ""))) {
            return "FAIL_R18_3_CAMERA_TRUTH_OWNER";
        }
        if (truth.optInt("mannequinCoverageSampleCount", -1)
                    != TesseraDeterministicRoute.MEASUREMENT_SAMPLE_COUNT
                || truth.optInt("mannequinOffscreenSamples", -1) != 0
                || !(truth.optDouble(
                        "mannequinMinimumVisibleFraction", 0.0) > 0.0)
                || truth.optString("mannequinCoverageDigest", "").isEmpty()) {
            return "FAIL_R18_3_MANNEQUIN_OFFSCREEN";
        }
        if (!"STAGE_LOCAL_DELTA".equals(
                truth.optString("counterScope", ""))) {
            return "FAIL_COUNTER_SCOPE_NOT_STAGE_LOCAL";
        }
        if (!step.id.equals(truth.optString("stepId", ""))) {
            return "FAIL_STEP_ID_MISMATCH";
        }
        if (truth.optBoolean("taaActual", true)) return "FAIL_TAA_ACTIVE";
        if (!"NONE".equals(truth.optString("ditheringActual", ""))) {
            return "FAIL_DITHERING_ACTIVE";
        }
        boolean effectiveV1 = truth.optBoolean("effectiveV1", false);
        boolean effectiveV2 = truth.optBoolean("effectiveV2", false);
        if (step.expectsTessera) {
            if (!truth.optBoolean("tesseraEffective", false)) {
                return "FAIL_TESSERA_NOT_EFFECTIVE";
            }
            if (!effectiveV1 || !effectiveV2) return "FAIL_TESSERA_V1_V2_MISMATCH";
            if (truth.optBoolean("fallbackActive", true)) {
                return "FAIL_UNEXPECTED_FALLBACK";
            }
        } else if (effectiveV1) {
            return "FAIL_UNEXPECTED_V1";
        }
        if (step.expectsSpatial != effectiveV2) return "FAIL_V2_EFFECTIVE_MISMATCH";
        if (step.expectsSpatial) {
            if (!truth.optBoolean("sgsrActual", false)) return "FAIL_SGSR_INACTIVE";
            double scale = truth.optDouble("effectiveScale", Double.NaN);
            if (step.adaptiveScale()) {
                if (!supportedAdaptiveScale(scale)) return "FAIL_ADAPTIVE_SCALE_INVALID";
            } else if (!Double.isFinite(scale)
                    || Math.abs(scale - step.expectedScale) > 0.0001) {
                return "FAIL_SCALE_MISMATCH";
            }
        }
        if (step.expectsMaskAwareCoverage) {
            if (!"T3_MASK_AWARE_DEPTH_V1".equals(
                    truth.optString("t3VegetationMaterialTier", ""))
                    || truth.optInt("t3AlphaToCoverageMaterialCount", -1) != 0) {
                return "FAIL_T3_CANDIDATE_MATERIAL_READBACK";
            }
            if (!truth.optBoolean("t3MaskAwareCoverageSupported", false)) {
                return "FAIL_T3_NATIVE_API_UNAVAILABLE";
            }
            if (!truth.optBoolean("t3MaskAwareCoverageRequested", false)
                    || !truth.optBoolean("t3MaskAwareCoverageActual", false)) {
                return "FAIL_T3_REQUESTED_ACTUAL_MISMATCH";
            }
            if (truth.optLong("t3ActiveFrames", 0L) <= 0L
                    || truth.optLong("t3CoveragePassFrames", 0L) <= 0L
                    || truth.optLong("t3EligibleDrawCommands", 0L) <= 0L
                    || !truth.optString("t3LastReason", "")
                        .startsWith("active_current_full_resolution_depth")) {
                return "FAIL_T3_NATIVE_WORK_NOT_EVIDENCED";
            }
        } else if (step.id.startsWith("T3_")
                && (!"SOURCE_SEMANTIC_FOLIAGE_V1".equals(
                    truth.optString("t3VegetationMaterialTier", ""))
                    || !validT3BaselineMaterialReadback(root, truth))) {
            return "FAIL_T3_BASELINE_MATERIAL_READBACK";
        } else if (truth.optBoolean("t3MaskAwareCoverageRequested", false)
                || truth.optBoolean("t3MaskAwareCoverageActual", false)) {
            return "FAIL_T3_BASELINE_NOT_RESTORED";
        }
        if (step.forceCurrent && truth.optBoolean("reuseSafe", true)) {
            return "FAIL_FORCE_CURRENT_NOT_EFFECTIVE";
        }
        if (step.forceCurrent
                && (truth.optLong("regionalOpaqueEarlySkipFrames", 0L) != 0L
                    || truth.optLong("coverageReadbackRequests", 0L) != 0L)) {
            return "FAIL_R19_FORCE_CURRENT_EXECUTED_REGIONAL_WORK";
        }
        if (step.requestsRegionalMotion()) {
            if (!truth.optBoolean("actualCoverageAvailable", false)) {
                return "FAIL_R19_EXACT_COVERAGE_UNAVAILABLE";
            }
            if (!"PASS_EXACT_R19_COVERAGE_OUTSIDE_PERF_WINDOW".equals(
                    truth.optString("coverageEvidenceScope", ""))) {
                return "FAIL_R19_COVERAGE_SCOPE";
            }
            if (!truth.optBoolean("regionalEnabled", false)
                    || !truth.optBoolean("historyValid", false)
                    || truth.optLong("regionalFrames", 0L) <= 0L
                    || truth.optLong("regionalReprojectionFrames", 0L) <= 0L
                    || truth.optLong("regionalStencilCurrentColorFrames", 0L) <= 0L
                    || truth.optLong("regionalOpaqueEarlySkipFrames", 0L) <= 0L) {
                return "FAIL_R19_EARLY_SKIP_NOT_EXECUTED";
            }
            if (truth.optLong("coverageReadbackRequests", 0L) != 1L
                    || truth.optLong("coverageCompletedSamples", 0L) != 1L
                    || truth.optLong("coverageFailedSamples", 0L) != 0L
                    || truth.optBoolean("coverageReadbackPending", true)) {
                return "FAIL_R19_COVERAGE_READBACK_COUNTERS";
            }
            long reusePixels = truth.optLong("coverageReusePixels", -1L);
            long currentPixels = truth.optLong("coverageCurrentPixels", -1L);
            long totalPixels = truth.optLong("coverageTotalPixels", -1L);
            if (reusePixels < 0L || currentPixels < 0L || totalPixels <= 0L
                    || reusePixels + currentPixels != totalPixels) {
                return "FAIL_R19_COVERAGE_PIXEL_CONSERVATION";
            }
            if (!truth.optString("optimizationStatus", "")
                    .startsWith("OPAQUE_EARLY_SKIP_ACTIVE")) {
                return "FAIL_R19_OPTIMIZATION_STATUS";
            }
        }
        if (!step.forceCurrent && step.cameraMotion()
                && !step.requestsRegionalMotion()
                && !truth.optBoolean("cameraReprojection", false)) {
            return "FAIL_CAMERA_REPROJECTION_INACTIVE";
        }
        return "PASS";
    }

    private static boolean validT3BaselineMaterialReadback(
            JSONObject root, JSONObject truth) {
        JSONObject start = root.optJSONObject("startContext");
        JSONObject end = root.optJSONObject("endContext");
        if (start == null || end == null) return false;
        int startGrassGroups = start.optInt("grassTileCount", -1);
        int startFlowerGroups = start.optInt("flowerRenderGroupCount", -1);
        int startActiveMaterials = start.optInt("diagnosticActiveMaterialCount", -1);
        int endGrassGroups = end.optInt("grassTileCount", -1);
        int endFlowerGroups = end.optInt("flowerRenderGroupCount", -1);
        int endActiveMaterials = end.optInt("diagnosticActiveMaterialCount", -1);
        int truthActiveMaterials = truth.optInt("t3AlphaToCoverageMaterialCount", -1);
        return startGrassGroups >= 0
            && startFlowerGroups >= 0
            && startActiveMaterials > 0
            && startActiveMaterials == startGrassGroups + startFlowerGroups
            && endGrassGroups == startGrassGroups
            && endFlowerGroups == startFlowerGroups
            && endActiveMaterials == startActiveMaterials
            && truthActiveMaterials == startActiveMaterials;
    }

    private static String validatePairStart(
            JSONObject requested, Capture control, Step requestedStep) {
        if (control == null || control.oneTap == null
                || !"PASS".equals(control.validation)) {
            return "FAIL_R18_3_PAIR_CONTROL_MISSING_OR_INVALID";
        }
        JSONObject requestedTruth = requested.optJSONObject("tesseraDeviceTruth");
        JSONObject controlTruth = control.oneTap.optJSONObject("tesseraDeviceTruth");
        JSONObject requestedStart = requested.optJSONObject("startContext");
        JSONObject controlStart = control.oneTap.optJSONObject("startContext");
        if (requestedTruth == null || controlTruth == null
                || requestedStart == null || controlStart == null) {
            return "FAIL_R18_3_PAIR_START_TRUTH_MISSING";
        }
        String requestedMotion = requestedTruth.optString("motionStartHash", "");
        String controlMotion = controlTruth.optString("motionStartHash", "");
        if (requestedMotion.isEmpty() || !requestedMotion.equals(controlMotion)) {
            return "FAIL_R18_3_PAIR_MOTION_START_MISMATCH";
        }
        String requestedRoute = requestedTruth.optString("routeDigest", "");
        String controlRoute = controlTruth.optString("routeDigest", "");
        int requestedCount = requestedTruth.optInt("routeSampleCount", -1);
        int controlCount = controlTruth.optInt("routeSampleCount", -1);
        if (requestedRoute.isEmpty() || !requestedRoute.equals(controlRoute)
                || requestedCount != TesseraDeterministicRoute.MEASUREMENT_SAMPLE_COUNT
                || controlCount != requestedCount) {
            return "FAIL_R18_3_PAIR_ACCEPTED_FRAME_ROUTE_MISMATCH";
        }
        String requestedCoverage = requestedTruth.optString(
            "mannequinCoverageDigest", "");
        String controlCoverage = controlTruth.optString(
            "mannequinCoverageDigest", "");
        if (requestedCoverage.isEmpty()
                || !requestedCoverage.equals(controlCoverage)
                || requestedTruth.optInt("mannequinCoverageSampleCount", -1)
                    != TesseraDeterministicRoute.MEASUREMENT_SAMPLE_COUNT
                || controlTruth.optInt("mannequinCoverageSampleCount", -1)
                    != TesseraDeterministicRoute.MEASUREMENT_SAMPLE_COUNT
                || requestedTruth.optInt("mannequinOffscreenSamples", -1) != 0
                || controlTruth.optInt("mannequinOffscreenSamples", -1) != 0) {
            return "FAIL_R18_3_PAIR_MANNEQUIN_COVERAGE_MISMATCH";
        }
        if (!samePairString(requestedStart, controlStart, "proofStableContextHash")
                || !samePairString(requestedStart, controlStart, "buildId")
                || !samePairString(requestedStart, controlStart, "installedApkSha256")
                || !samePairString(requestedStart, controlStart, "stageHash")
                || !samePairString(requestedStart, controlStart, "settingsHash")
                || !samePairString(requestedStart, controlStart, "weather")
                || !samePairString(requestedStart, controlStart, "quality")
                || !samePairNumber(requestedStart, controlStart, "timeOfDay")
                || !samePairNumber(requestedStart, controlStart, "sceneLightCount")
                || !samePairNumber(requestedStart, controlStart, "environmentRevision")
                || !samePairNumber(requestedStart, controlStart, "postStateRevision")
                || !samePairNumber(requestedStart, controlStart, "indirectLightRevision")
                || !samePairString(requestedStart, controlStart, "cloudStateFingerprint")
                || !samePairString(requestedStart, controlStart,
                    "logicalContentFingerprint")
                || !samePairString(requestedStart, controlStart,
                    "diagnosticMaterialHandleFingerprint")) {
            return "FAIL_R18_3_PAIR_START_CONTEXT_MISMATCH";
        }
        if (requestedStep != null && requestedStep.freezesSensusSelector()) {
            JSONObject requestedSensus = requested.optJSONObject("sensusFoliageTruth");
            JSONObject controlSensus = control.oneTap.optJSONObject("sensusFoliageTruth");
            JSONObject requestedMeadow = requestedSensus == null ? null
                : requestedSensus.optJSONObject("meadowProjectedError");
            JSONObject controlMeadow = controlSensus == null ? null
                : controlSensus.optJSONObject("meadowProjectedError");
            if (requestedMeadow == null || controlMeadow == null
                    || !samePairString(requestedMeadow, controlMeadow,
                        "membershipSetHash")
                    || !samePairNumber(requestedStart, controlStart,
                        "sceneEntityCount")
                    || !samePairNumber(requestedStart, controlStart,
                        "sceneRenderableCount")
                    || !samePairNumber(requestedStart, controlStart,
                        "primitiveCount")
                    || !samePairNumber(requestedStart, controlStart,
                        "renderableInstanceCount")) {
                return "FAIL_SENSUS_FROZEN_OUTPUT_SET_MISMATCH";
            }
        }
        return "PASS";
    }

    private static boolean samePairString(JSONObject left, JSONObject right, String key) {
        String leftValue = left.optString(key, "").trim();
        String rightValue = right.optString(key, "").trim();
        return !leftValue.isEmpty() && !"UNKNOWN".equalsIgnoreCase(leftValue)
            && leftValue.equals(rightValue);
    }

    private static boolean samePairNumber(JSONObject left, JSONObject right, String key) {
        double leftValue = left.optDouble(key, Double.NaN);
        double rightValue = right.optDouble(key, Double.NaN);
        return Double.isFinite(leftValue) && Double.isFinite(rightValue)
            && Double.doubleToLongBits(leftValue)
                == Double.doubleToLongBits(rightValue);
    }

    private boolean allCapturesPass() {
        if (captures.size() != plan.size()) return false;
        for (Capture capture : captures) {
            if (!"PASS".equals(capture.validation)) return false;
        }
        return true;
    }

    private static boolean supportedAdaptiveScale(double value) {
        return Double.isFinite(value)
            && (Math.abs(value - TesseraMode.QUALITY.initialSpatialScale) <= 0.0001
                || Math.abs(value - TesseraMode.BALANCED.initialSpatialScale) <= 0.0001
                || Math.abs(value - TesseraMode.PERFORMANCE.initialSpatialScale) <= 0.0001);
    }

    private static double number(JSONObject object, String key) {
        return object == null ? Double.NaN : object.optDouble(key, Double.NaN);
    }

    private static Object finiteOrNull(double value) {
        return Double.isFinite(value) ? value : JSONObject.NULL;
    }

    private static String display(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%.3f", value) : "N/A";
    }

    private static String displaySigned(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%+.3f", value) : "N/A";
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unknown" : value.trim();
    }
}
