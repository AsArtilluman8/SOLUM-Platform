package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/** Data-only Patch 3 Session D final Main Color owner closure. */
public final class SolumMaterionFormaMainColorProfile {
    public static final String SCHEMA = "solum.patch3.main_color_owner_closure/v2";
    public static final long WARMUP_NANOS = 3_000_000_000L;
    public static final long MEASUREMENT_NANOS = 20_000_000_000L;
    public static final String TARGET_VIEW = "SOLUM_MainScene";
    public static final String TARGET_PASS = "Color Pass (opaque)";
    public static final int MINIMUM_TARGET_SAMPLES = 20;

    public static final class Step {
        public final String id;
        public final String role;
        public final String tournamentMode;
        public final String componentState;

        Step(String id, String role, String tournamentMode, String componentState) {
            this.id = id;
            this.role = role;
            this.tournamentMode = tournamentMode;
            this.componentState = componentState;
        }
    }

    private static final class Capture {
        Step step;
        JSONObject payload;
        String validation;
        String failureField = "NONE";
        String failureExpected = "NONE";
        String failureActual = "NONE";
        String failureDetail = "NONE";
        JSONObject unavailableEvidence;
    }

    private static final class ValidationIssue {
        final String code;
        final String field;
        final String expected;
        final String actual;
        final String detail;

        ValidationIssue(String code, String field, Object expected, Object actual,
                String detail) {
            this.code = code;
            this.field = field;
            this.expected = String.valueOf(expected);
            this.actual = String.valueOf(actual);
            this.detail = detail;
        }

        static ValidationIssue pass() {
            return new ValidationIssue("PASS", "NONE", "NONE", "NONE", "NONE");
        }

        boolean passed() { return "PASS".equals(code); }
    }

    private static final class PassMetric {
        int samples;
        double p50;
        double p95;
        double p99;
    }

    private static final Step[] PLAN = {
        new Step("OWNER_A0_SOURCE", "A0", "SOURCE", "CURRENT_SOURCE_A0"),
        new Step("OWNER_T1_ONE_SIDED", "T1", "T1_ONE_SIDED",
            "EXACT_ONE_VARIABLE_BACKFACE_CULL_BOUND"),
        new Step("OWNER_A1_SOURCE", "A1", "SOURCE", "CURRENT_SOURCE_A1"),
        new Step("OWNER_F1_FAMILY_HIDDEN", "F1", "F1_TARGET_FAMILY_HIDDEN",
            "AGGREGATE_TARGET_FAMILY_UPPER_BOUND_NOT_PURE_FILL"),
        new Step("OWNER_A2_SOURCE", "A2", "SOURCE", "CURRENT_SOURCE_A2"),
        new Step("OWNER_L0_BASE_LIT", "L0", "D1_BASE_LIT",
            "SAME_BASE_COLOR_MINIMAL_LIT_CONTROL"),
        new Step("OWNER_L1_UNLIT_BASE", "L1", "L1_UNLIT_BASE",
            "SAME_BASE_COLOR_UNLIT_BOUND"),
        new Step("OWNER_L2_BASE_LIT", "L2", "D1_BASE_LIT",
            "SAME_BASE_COLOR_MINIMAL_LIT_RESTORE"),
        new Step("OWNER_A3_SOURCE", "A3", "SOURCE", "CURRENT_SOURCE_FINAL_RESTORE")
    };

    /** Session D validator classes. These are audit/report truth, not production quality knobs. */
    private static final String[] STABLE_INVARIANT_FIELDS = {
        "buildId", "installedApkSha256", "stagePath", "stageHash", "settingsHash",
        "cameraHash", "weather", "timeOfDay", "timePaused", "timeTransitioning",
        "quality", "renderScale", "viewport", "internalResolution", "population",
        "membershipHash", "frozenMembershipHash", "selectorFrozen",
        "representationPolicy", "targetFamily", "scenexusAuthorityGeneration",
        "cardinalDecisionDomain", "javaSceneChurn"
    };
    private static final String[] INTENTIONAL_DIAGNOSTIC_DELTA_FIELDS = {
        "T1:cullingModeActual,doubleSidedActual,diagnosticIsolation",
        "F1:targetFamilyVisibleActual,fillBoundType,diagnosticIsolation",
        "L0/L1/L2:actualMaterialIdentityHash,lightingMode,diagnosticIsolation,shaderFeatures"
    };
    private static final String[] DERIVED_OUTPUT_ALLOWED_TO_CHANGE_FIELDS = {
        "F1:emittedCommands,commandsRemoved,emittedPrimitives,primitivesRemoved",
        "L0/L1/L2:diagnosticMaterialHandleFingerprint,logicalContentFingerprint"
    };
    private static final String[] FATAL_CONTEXT_FIELDS = {
        "sourceRestore", "frozenMembership", "geometryPolicy", "buildId", "apkSha",
        "stage", "camera", "settings", "renderScale", "scenexus", "sensus",
        "unexpectedJavaSceneChurn"
    };

    private final List<Capture> captures = new ArrayList<>();
    private boolean active;
    private int stepIndex;
    private String sessionId = "NOT_STARTED";
    private String status = "NOT_STARTED";
    private String restoreStatus = "NOT_ATTEMPTED";
    private JSONObject applyPreflight = new JSONObject();
    private JSONObject lastApplyFailure = new JSONObject();
    private JSONObject t1UnavailableEvidence;

    public void start(String session) {
        captures.clear();
        stepIndex = 0;
        active = true;
        sessionId = safe(session);
        status = "RUNNING_FINAL_MAIN_COLOR_OWNER_CLOSURE";
        restoreStatus = "PENDING";
        applyPreflight = new JSONObject();
        lastApplyFailure = new JSONObject();
        t1UnavailableEvidence = null;
    }

    public void cancel(String reason) {
        active = false;
        status = "CANCELLED_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public boolean hasResult() { return !captures.isEmpty(); }
    public int completedSteps() { return captures.size(); }
    public int totalSteps() { return PLAN.length; }
    public String status() { return status; }

    public static Step[] steps() { return PLAN.clone(); }

    public void recordApplyPreflight(String json) {
        try { applyPreflight = new JSONObject(json); }
        catch (Throwable error) {
            applyPreflight = new JSONObject();
            try { applyPreflight.put("status", "INVALID_JSON_"
                + error.getClass().getSimpleName()); }
            catch (Throwable ignored) { }
        }
    }

    public void recordApplyFailure(String json) {
        try { lastApplyFailure = new JSONObject(json); }
        catch (Throwable error) {
            lastApplyFailure = new JSONObject();
            try { lastApplyFailure.put("failureCode", "READBACK_MISMATCH"); }
            catch (Throwable ignored) { }
        }
    }

    /** Only a proven independent T1 API blocker may use this path. */
    public boolean markIndependentBoundUnavailable(String tournamentMode,
            String evidenceJson) {
        if (!"T1_ONE_SIDED".equals(tournamentMode)) return false;
        try {
            JSONObject evidence = new JSONObject(evidenceJson);
            if (!"NATIVE_FILAMENT_HOOK_REQUIRED".equals(
                    evidence.optString("failureCode", ""))
                    || !evidence.optBoolean("sourceFallbackAvailable", false)) {
                return false;
            }
            t1UnavailableEvidence = evidence;
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    public boolean currentStepUnavailable() {
        Step step = currentStep();
        return step != null && "T1_ONE_SIDED".equals(step.tournamentMode)
            && t1UnavailableEvidence != null;
    }

    public boolean recordCurrentUnavailable() {
        if (!currentStepUnavailable()) return false;
        Capture capture = new Capture();
        capture.step = currentStep();
        capture.payload = new JSONObject();
        capture.validation = "UNAVAILABLE_WITH_PROVEN_BLOCKER";
        capture.unavailableEvidence = t1UnavailableEvidence;
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= PLAN.length) {
            active = false;
            status = "COMPLETE_WITH_UNAVAILABLE_OWNER_DECISION_PENDING_ANALYSIS";
        }
        return true;
    }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < PLAN.length
            ? PLAN[stepIndex] : null;
    }

    public boolean record(String json) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("tournament_step_missing");
        Capture capture = new Capture();
        capture.step = step;
        try {
            capture.payload = new JSONObject(json);
            String basic = validate(capture.payload, step);
            ValidationIssue issue = "PASS".equals(basic)
                ? ValidationIssue.pass()
                : basicIssue(basic, capture.payload, step);
            if (issue.passed() && !captures.isEmpty()) {
                issue = crossStepContextIssue(
                    captures.get(0).payload, capture.payload, step);
            }
            if (issue.passed()
                    && !diagnosticIdentityMatches(step, capture.payload)) {
                issue = new ValidationIssue(
                    "DIAGNOSTIC_IDENTITY_OR_ISOLATION_CHANGED",
                    "actualMaterialIdentityHash",
                    expectedMaterialIdentity(step), actualMaterialIdentity(capture.payload),
                    "diagnostic material identity does not match the explicit step contract");
            }
            capture.validation = issue.code;
            capture.failureField = issue.field;
            capture.failureExpected = issue.expected;
            capture.failureActual = issue.actual;
            capture.failureDetail = issue.detail;
        } catch (Throwable error) {
            capture.payload = new JSONObject();
            capture.validation = "JSON_" + error.getClass().getSimpleName();
            capture.failureField = "payload";
            capture.failureExpected = "valid JSON";
            capture.failureActual = error.getClass().getSimpleName();
            capture.failureDetail = "capture JSON decode failed";
        }
        captures.add(capture);
        if (!"PASS".equals(capture.validation)) {
            active = false;
            status = "INVALID_" + capture.validation;
            return true;
        }
        stepIndex++;
        if (stepIndex >= PLAN.length) {
            active = false;
            status = "COMPLETE_OWNER_DECISION_PENDING_ANALYSIS";
            return true;
        }
        return false;
    }

    public void markRestore(boolean restored) {
        restoreStatus = restored ? "SOURCE_RESTORED_SELECTOR_UNFROZEN"
            : "SOURCE_RESTORE_OR_UNFREEZE_FAILED";
        if (!restored) status = "INVALID_SOURCE_RESTORE_OR_UNFREEZE_FAILED";
    }

    public String progressText() {
        Step step = currentStep();
        return step == null ? status + " " + captures.size() + "/" + PLAN.length
            : step.role + " " + (stepIndex + 1) + "/" + PLAN.length;
    }

    public String toJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", SCHEMA);
            out.put("sessionId", sessionId);
            out.put("status", status);
            out.put("restoreStatus", restoreStatus);
            out.put("targetView", TARGET_VIEW);
            out.put("targetPass", TARGET_PASS);
            out.put("minimumTargetSamples", MINIMUM_TARGET_SAMPLES);
            out.put("completedSteps", captures.size());
            out.put("totalSteps", PLAN.length);
            out.put("applyPreflight", applyPreflight);
            out.put("lastApplyFailure", lastApplyFailure);
            JSONArray rows = new JSONArray();
            for (Capture capture : captures) {
                JSONObject row = new JSONObject();
                row.put("stepId", capture.step.id);
                row.put("role", capture.step.role);
                row.put("tournamentMode", capture.step.tournamentMode);
                row.put("componentState", capture.step.componentState);
                row.put("validation", capture.validation);
                row.put("validationResult", "PASS".equals(capture.validation)
                    ? "APPLIED_VALID" : capture.validation);
                row.put("failureCode", "PASS".equals(capture.validation)
                    ? "NONE" : capture.validation);
                row.put("failureField", capture.failureField);
                row.put("failureExpected", capture.failureExpected);
                row.put("failureActual", capture.failureActual);
                row.put("failureDetail", capture.failureDetail);
                row.put("oneTap", capture.payload);
                if (capture.unavailableEvidence != null) {
                    row.put("unavailableEvidence", capture.unavailableEvidence);
                }
                rows.put(row);
            }
            out.put("captures", rows);
            out.put("validatorModel", new JSONObject()
                .put("stableInvariant", stringArray(STABLE_INVARIANT_FIELDS))
                .put("intentionalDiagnosticDelta",
                    stringArray(INTENTIONAL_DIAGNOSTIC_DELTA_FIELDS))
                .put("derivedOutputAllowedToChange",
                    stringArray(DERIVED_OUTPUT_ALLOWED_TO_CHANGE_FIELDS))
                .put("fatalContextField", stringArray(FATAL_CONTEXT_FIELDS)));
            appendResult(out);
        } catch (Throwable error) {
            try { out.put("serializationError", error.getClass().getSimpleName()); }
            catch (Throwable ignored) { }
        }
        return out.toString();
    }

    public String toRussianSummary() {
        try {
            JSONObject json = new JSONObject(toJson());
            JSONObject result = json.optJSONObject("result");
            StringBuilder out = new StringBuilder();
            out.append("SOLUM PATCH 3 SESSION D — FINAL MAIN COLOR OWNER CLOSURE\n")
                .append("status=").append(status).append(" restore=")
                .append(restoreStatus).append('\n')
                .append("target=").append(TARGET_VIEW).append('/')
                .append(TARGET_PASS).append('\n');
            for (Step step : PLAN) {
                out.append(step.role).append(' ').append(step.componentState)
                    .append(" p50/p95/p99=").append(metricText(step.role)).append('\n');
            }
            if (result != null) {
                out.append("SOURCE baseline p50=")
                    .append(String.format(Locale.US, "%.3f ms",
                        result.optDouble("sourceBaselineP50Ms", Double.NaN)))
                    .append(" range drift=")
                    .append(String.format(Locale.US, "%.3f ms",
                        result.optDouble("sourceBaselineRangeDriftMs", Double.NaN)))
                    .append('\n');
                JSONArray deltas = result.optJSONArray("componentDeltas");
                for (int index = 0; deltas != null && index < deltas.length(); index++) {
                    JSONObject row = deltas.optJSONObject(index);
                    if (row == null) continue;
                    out.append(row.optString("component", "UNKNOWN"))
                        .append(" delta=")
                        .append(String.format(Locale.US, "%.3f ms",
                            row.optDouble("estimatedMainColorDeltaMs", Double.NaN)))
                        .append(" noise=")
                        .append(String.format(Locale.US, "%.3f ms",
                            row.optDouble("noiseFloorMs", Double.NaN)))
                        .append(" aboveNoise=")
                        .append(row.optBoolean("aboveNoise", false)).append('\n');
                }
            }
            out.append("MAIN_COLOR_NEXT_OWNER=").append(result == null ? "UNRESOLVED"
                : result.optString("mainColorNextOwner", "UNRESOLVED")).append('\n')
                .append("residual=NON_ADDITIVE_BOUNDS_NOT_SUMMED\n")
                .append("PATCH3=PARTIAL_NO_PROFITABLE_PRODUCTION_CANDIDATE\n")
                .append("visual=DIAGNOSTIC_ONLY_NOT_PRODUCTION_ACCEPTANCE\n");
            return out.toString();
        } catch (Throwable error) {
            return "SOLUM PATCH 3 SESSION D — FINAL MAIN COLOR OWNER CLOSURE\n"
                + "status=SERIALIZATION_ERROR_" + error.getClass().getSimpleName() + "\n";
        }
    }

    private String metricText(String role) {
        Capture capture = capture(role);
        PassMetric value = capture == null ? null : metric(
            capture.payload, TARGET_VIEW, TARGET_PASS);
        return value == null ? "UNKNOWN" : String.format(Locale.US,
            "%.3f/%.3f/%.3f ms n=%d", value.p50, value.p95, value.p99,
            value.samples);
    }

    private void appendResult(JSONObject out) throws Exception {
        JSONObject result = new JSONObject();
        if (captures.size() != PLAN.length) {
            result.put("status", "INCOMPLETE");
            result.put("mainColorNextOwner", "UNRESOLVED");
            out.put("result", result);
            return;
        }
        PassMetric a0 = pass("A0");
        PassMetric t1 = pass("T1");
        PassMetric a1 = pass("A1");
        PassMetric f1 = pass("F1");
        PassMetric a2 = pass("A2");
        PassMetric l0 = pass("L0");
        PassMetric l1 = pass("L1");
        PassMetric l2 = pass("L2");
        PassMetric a3 = pass("A3");
        boolean t1Unavailable = unavailable("T1");
        if (a0 == null || (!t1Unavailable && t1 == null) || a1 == null
                || f1 == null || a2 == null
                || l0 == null || l1 == null || l2 == null || a3 == null) {
            result.put("status", "MISSING_TARGET_PASS");
            result.put("mainColorNextOwner", "UNRESOLVED");
            out.put("result", result);
            return;
        }
        double sourceMin = Math.min(Math.min(a0.p50, a1.p50),
            Math.min(a2.p50, a3.p50));
        double sourceMax = Math.max(Math.max(a0.p50, a1.p50),
            Math.max(a2.p50, a3.p50));
        double sourceDrift = sourceMax - sourceMin;
        double twoSidedNoise = Math.max(0.1, Math.abs(a1.p50 - a0.p50));
        double fillNoise = Math.max(0.1, Math.abs(a2.p50 - a1.p50));
        double lightingNoise = Math.max(0.1, Math.abs(l2.p50 - l0.p50));
        double twoSidedDelta = t1Unavailable ? Double.NaN
            : average(a0.p50, a1.p50) - t1.p50;
        double fillAggregateDelta = average(a1.p50, a2.p50) - f1.p50;
        double lightingDelta = average(l0.p50, l2.p50) - l1.p50;

        JSONArray deltas = new JSONArray();
        List<JSONObject> ranked = new ArrayList<>();
        if (!t1Unavailable) {
            appendDelta(deltas, ranked, "TWO_SIDED_RASTER", twoSidedDelta,
                twoSidedNoise, "EXACT_ONE_VARIABLE_RENDER_STATE_BOUND");
        } else {
            JSONObject unavailable = new JSONObject();
            unavailable.put("component", "TWO_SIDED_RASTER");
            unavailable.put("status", "UNAVAILABLE_WITH_PROVEN_BLOCKER");
            unavailable.put("evidence", capture("T1").unavailableEvidence);
            deltas.put(unavailable);
        }
        appendDelta(deltas, ranked, "FILL_OVERLAP_VISIBILITY", fillAggregateDelta,
            fillNoise, "AGGREGATE_TARGET_FAMILY_UPPER_BOUND_NOT_PURE_FILL");
        appendDelta(deltas, ranked, "ILLUMINATION", lightingDelta,
            lightingNoise, "SAME_BASE_COLOR_MINIMAL_LIT_TO_UNLIT_BOUND");
        ranked.sort(Comparator.comparingDouble(
            (JSONObject value) -> value.optDouble("estimatedMainColorDeltaMs", 0.0))
            .reversed());
        JSONArray ranking = new JSONArray();
        for (JSONObject value : ranked) ranking.put(value);
        String nextOwner = "UNRESOLVED";
        if (!ranked.isEmpty()) {
            JSONObject largest = ranked.get(0);
            if (largest.optBoolean("aboveNoise", false)
                    && largest.optDouble("estimatedMainColorDeltaMs", 0.0) > 0.0) {
                nextOwner = largest.optString("component", "UNRESOLVED");
            }
        }
        result.put("status", t1Unavailable
            ? "DEVICE_OWNER_BOUNDS_COMPLETE_WITH_T1_UNAVAILABLE"
            : "DEVICE_OWNER_BOUNDS_COMPLETE");
        result.put("sourceBaselineRangeDriftMs", sourceDrift);
        result.put("sourceBaselineP50Ms", median4(
            a0.p50, a1.p50, a2.p50, a3.p50));
        result.put("twoSidedBracketNoiseMs", twoSidedNoise);
        result.put("fillBracketNoiseMs", fillNoise);
        result.put("lightingBracketNoiseMs", lightingNoise);
        result.put("componentDeltas", deltas);
        result.put("rankedOwners", ranking);
        result.put("mainColorNextOwner", nextOwner);
        result.put("twoSidedBoundAvailability", t1Unavailable
            ? "UNAVAILABLE_WITH_PROVEN_BLOCKER"
            : "AVAILABLE_PUBLIC_MI_CULLING_STATE");
        result.put("fillOverlapBoundAvailability",
            "AVAILABLE_AGGREGATE_FAMILY_UPPER_BOUND_ONLY");
        result.put("fillOverlapLimitation",
            "NO_PUBLIC_FRAGMENT_COVERAGE_OR_OVERDRAW_COUNTER_BOUND_IS_NON_ADDITIVE");
        result.put("lightingBoundAvailability",
            "AVAILABLE_MINIMAL_LIT_TO_UNLIT_AGGREGATE");
        result.put("lightingSubcomponentBreakdown",
            "UNAVAILABLE_NO_PUBLIC_PER_MATERIAL_DIRECT_IBL_SHADOW_RECEIVE_GATES");
        result.put("materialFeatureTruthSessionC", new JSONObject()
            .put("aoDeltaMs", 0.570)
            .put("normalDeltaMs", -2.398)
            .put("specularDeltaMs", 1.037)
            .put("noiseDriftMs", 0.879));
        result.put("residual", "NON_ADDITIVE_BOUNDS_NOT_SUMMED_FALSE_PRECISION_AVOIDED");
        result.put("productionCandidateAuthorized", false);
        result.put("visualStatus", "DIAGNOSTIC_ONLY_NOT_APPLICABLE");
        out.put("result", result);
    }

    private static void appendDelta(JSONArray rows, List<JSONObject> ranked,
            String component, double delta, double noise, String method) throws Exception {
        JSONObject row = new JSONObject();
        row.put("component", component);
        row.put("estimatedMainColorDeltaMs", delta);
        row.put("noiseFloorMs", noise);
        row.put("aboveNoise", delta > noise);
        row.put("method", method);
        rows.put(row);
        ranked.add(row);
    }

    private PassMetric pass(String role) {
        Capture capture = capture(role);
        return capture == null ? null : metric(capture.payload, TARGET_VIEW, TARGET_PASS);
    }

    private static double average(double left, double right) {
        return (left + right) * 0.5;
    }

    private static double median4(double a, double b, double c, double d) {
        double[] values = {a, b, c, d};
        java.util.Arrays.sort(values);
        return (values[1] + values[2]) * 0.5;
    }

    private Capture capture(String role) {
        for (Capture value : captures) if (role.equals(value.step.role)) return value;
        return null;
    }

    private boolean unavailable(String role) {
        Capture value = capture(role);
        return value != null
            && "UNAVAILABLE_WITH_PROVEN_BLOCKER".equals(value.validation);
    }

    private static String validate(JSONObject root, Step step) {
        if (!root.optString("status", "").startsWith("complete")) {
            return "CAPTURE_INCOMPLETE";
        }
        if (!root.optBoolean("contextMatches", false)) return "CONTEXT_CHANGED";
        JSONObject truth = root.optJSONObject("materionFormaPatch3");
        JSONObject tournament = truth == null ? null : truth.optJSONObject("tournament");
        JSONObject forma = truth == null ? null : truth.optJSONObject("materionForma");
        JSONObject scenexus = truth == null ? null : truth.optJSONObject("scenexus");
        JSONObject veritas = truth == null ? null : truth.optJSONObject("veritas");
        JSONObject cardinal = truth == null ? null : truth.optJSONObject("cardinalNative");
        if (tournament == null || forma == null || scenexus == null || veritas == null
                || cardinal == null) {
            return "TOURNAMENT_READBACK_MISSING";
        }
        if (!step.tournamentMode.equals(tournament.optString("requestedMode"))
                || !step.tournamentMode.equals(tournament.optString("actualMode"))
                || !tournament.optBoolean("actual", false)
                || !tournament.optBoolean("healthy", false)
                || !tournament.optBoolean("selectorFrozen", false)
                || tournament.optLong("membershipHash", Long.MIN_VALUE)
                    != tournament.optLong("frozenMembershipHash", Long.MAX_VALUE)
                || tournament.optInt("eligibleActiveRecords", 0) <= 0
                || tournament.optInt("effectiveRecords", 0)
                    != tournament.optInt("eligibleActiveRecords", -1)
                || tournament.optInt("fallbackRecords", -1) != 0) {
            return "TOURNAMENT_MODE_OR_MEMBERSHIP_INVALID";
        }
        boolean expectedDoubleSided = !"T1".equals(step.role);
        boolean expectedVisible = !"F1".equals(step.role);
        if (tournament.optBoolean("doubleSidedActual", !expectedDoubleSided)
                    != expectedDoubleSided
                || tournament.optBoolean("targetFamilyVisibleActual", !expectedVisible)
                    != expectedVisible) {
            return "DIAGNOSTIC_RASTER_OR_VISIBILITY_STATE_INVALID";
        }
        if ("T1".equals(step.role)
                && (!"BACK".equals(tournament.optString("cullingModeActual"))
                    || !"TWO_SIDED_ONE_VARIABLE_RENDER_STATE_BOUND".equals(
                        tournament.optString("isolationClass")))) {
            return "TWO_SIDED_ISOLATION_INVALID";
        }
        if ("F1".equals(step.role)
                && (!"AGGREGATE_TARGET_FAMILY_UPPER_BOUND_NOT_PURE_FILL".equals(
                        tournament.optString("fillBoundType"))
                    || !"FILL_OVERLAP_AGGREGATE_FAMILY_UPPER_BOUND".equals(
                        tournament.optString("isolationClass")))) {
            return "FILL_BOUND_LABEL_INVALID";
        }
        if (("L0".equals(step.role) || "L2".equals(step.role))
                && !"BASE_COLOR_MINIMAL_LIT".equals(
                    tournament.optString("lightingMode"))) {
            return "LIGHTING_LIT_CONTROL_INVALID";
        }
        if ("L1".equals(step.role)
                && !"BASE_COLOR_UNLIT".equals(
                    tournament.optString("lightingMode"))) {
            return "LIGHTING_UNLIT_BOUND_INVALID";
        }
        if (forma.optBoolean("requested", true) || forma.optBoolean("actual", true)
                || !forma.optBoolean("healthy", false)) {
            return "REJECTED_CANDIDATE2_STILL_ACTIVE";
        }
        if (scenexus.optInt("totalRecords", -1) != 699
                || scenexus.optInt("authorityRecords", -1) != 699
                || scenexus.optInt("alternateEligibleRecords", -1) != 164
                || scenexus.optInt("sourceOnlyRecords", -1) != 535
                || !"PASS".equals(scenexus.optString("runtimeInputParity"))
                || scenexus.optInt("parityMatched", -1) != 164
                || scenexus.optInt("localFallbackRecords", -1) != 0
                || !scenexus.optBoolean("healthy", false)) {
            return "SCENEXUS_REGRESSION";
        }
        if (!"UNIVERSAL_AUTHORITY_V1".equals(veritas.optString("actual"))
                || !veritas.optBoolean("actualActive", false)
                || !veritas.optBoolean("healthy", false)
                || veritas.optInt("authorityRecords", -1) != 699
                || veritas.optInt("eligibleRecords", -1) != 164
                || veritas.optInt("sourceOnlyRecords", -1) != 535
                || veritas.optInt("fallbackRecords", -1) != 0) {
            return "VERITAS_REGRESSION";
        }
        if (truth.optLong("javaSceneAdds", -1L) != 0L
                || truth.optLong("javaSceneRemoves", -1L) != 0L) {
            return "SCENE_CHURN";
        }
        if (!"CARDINAL_FULL_V1".equals(cardinal.optString("actualModeName"))
                || !cardinal.optBoolean("structureReuseActual", false)
                || cardinal.optInt("structureReusedCommands", 0) <= 0
                || cardinal.optLong("structureAvoidedPrimitives", 0L) <= 0L
                || !"NONE".equals(
                    cardinal.optString("structureFallbackReasonName", "UNKNOWN"))) {
            return "STRUCTURE_NOT_SETTLED";
        }
        PassMetric target = metric(root, TARGET_VIEW, TARGET_PASS);
        if (target == null || target.samples < MINIMUM_TARGET_SAMPLES) {
            return "TARGET_PASS_SAMPLE_FLOOR";
        }
        if (frameMetric(root) == null || viewMetric(root, TARGET_VIEW) == null) {
            return "FRAME_OR_VIEW_UNMEASURED";
        }
        return "PASS";
    }

    private static ValidationIssue basicIssue(
            String code, JSONObject root, Step step) {
        JSONObject truth = root.optJSONObject("materionFormaPatch3");
        JSONObject tournament = truth == null ? null : truth.optJSONObject("tournament");
        if ("CAPTURE_INCOMPLETE".equals(code)) {
            return new ValidationIssue(code, "status", "complete*",
                root.optString("status", "MISSING"), "measured capture did not complete");
        }
        if ("CONTEXT_CHANGED".equals(code)) {
            return new ValidationIssue(code, "withinCaptureContext", true,
                root.optBoolean("contextMatches", false),
                "start/end context changed inside one measured state");
        }
        if ("TOURNAMENT_READBACK_MISSING".equals(code)) {
            return new ValidationIssue(code, "materionFormaPatch3", "all owners present",
                truth == null ? "MISSING" : "OWNER_MISSING",
                "tournament/foundation readback is incomplete");
        }
        if ("TOURNAMENT_MODE_OR_MEMBERSHIP_INVALID".equals(code)) {
            return new ValidationIssue(code, "requestedActualMembership",
                step.tournamentMode + "/frozen/healthy/fallback=0",
                tournament == null ? "MISSING" : tournament.toString(),
                "requested/actual mode or frozen membership contract failed");
        }
        if ("DIAGNOSTIC_RASTER_OR_VISIBILITY_STATE_INVALID".equals(code)) {
            return new ValidationIssue(code, "diagnosticRasterVisibility",
                expectedDiagnosticState(step), tournament == null ? "MISSING"
                    : tournament.toString(), "step-specific diagnostic state mismatch");
        }
        return new ValidationIssue(code, ownerFieldFor(code), "contract PASS", "FAIL",
            "fatal Session D owner validation failed");
    }

    private static String ownerFieldFor(String code) {
        if ("SCENEXUS_REGRESSION".equals(code)) return "scenexus";
        if ("VERITAS_REGRESSION".equals(code)) return "veritas";
        if ("SCENE_CHURN".equals(code)) return "javaSceneChurn";
        if ("STRUCTURE_NOT_SETTLED".equals(code)) return "cardinalStructure";
        if ("TARGET_PASS_SAMPLE_FLOOR".equals(code)) return "targetPassSamples";
        if ("FRAME_OR_VIEW_UNMEASURED".equals(code)) return "gpuFrameViewMetrics";
        if ("REJECTED_CANDIDATE2_STILL_ACTIVE".equals(code)) return "candidate2";
        if (code != null && code.startsWith("LIGHTING_")) return "lightingMode";
        if ("TWO_SIDED_ISOLATION_INVALID".equals(code)) return "cullingModeActual";
        if ("FILL_BOUND_LABEL_INVALID".equals(code)) return "fillBoundType";
        return "unknownOwner";
    }

    private static ValidationIssue crossStepContextIssue(
            JSONObject left, JSONObject right, Step step) {
        JSONObject a = left.optJSONObject("startContext");
        JSONObject b = right.optJSONObject("startContext");
        if (a == null || b == null) {
            return crossIssue("startContext", "present", "missing");
        }
        String[] stableStrings = {
            "buildId", "installedApkSha256", "stagePath", "stageHash", "settingsHash",
            "cameraHash", "requestedIsolation", "actualIsolation", "actualPassSet",
            "weather", "quality", "dynamicResolutionPolicyActual",
            "cloudStateFingerprint"
        };
        for (String key : stableStrings) {
            String expected = a.optString(key, "MISSING");
            String actual = b.optString(key, "MISSING");
            if (!expected.equals(actual)) return crossIssue(key, expected, actual);
        }
        String[] stableBooleans = {"timePaused", "timeTransitioning",
            "dynamicResolutionHomogeneousActual"};
        for (String key : stableBooleans) {
            boolean expected = a.optBoolean(key, false);
            boolean actual = b.optBoolean(key, !expected);
            if (expected != actual) return crossIssue(key, expected, actual);
        }
        String[] stableInts = {"grassInstanceCount", "flowerInstanceCount",
            "vegetationTextureResolution", "sceneEntityCount", "sceneRenderableCount",
            "sceneLightCount", "primitiveCount", "environmentRevision",
            "postStateRevision", "indirectLightRevision"};
        for (String key : stableInts) {
            long expected = a.optLong(key, Long.MIN_VALUE);
            long actual = b.optLong(key, Long.MAX_VALUE);
            if (expected != actual) return crossIssue(key, expected, actual);
        }
        if (Float.floatToIntBits((float)a.optDouble("timeOfDay", Double.NaN))
                != Float.floatToIntBits((float)b.optDouble("timeOfDay", Double.NaN))) {
            return crossIssue("timeOfDay", a.optDouble("timeOfDay", Double.NaN),
                b.optDouble("timeOfDay", Double.NaN));
        }
        if (a.optLong("renderableInstanceCount", Long.MIN_VALUE)
                != b.optLong("renderableInstanceCount", Long.MAX_VALUE)) {
            return crossIssue("renderableInstanceCount",
                a.optLong("renderableInstanceCount", Long.MIN_VALUE),
                b.optLong("renderableInstanceCount", Long.MAX_VALUE));
        }
        ValidationIssue resolution = renderResolutionIssue(left, right);
        if (!resolution.passed()) return resolution;
        ValidationIssue geometry = geometryWorkIssue(left, right, step);
        if (!geometry.passed()) return geometry;

        boolean materialDelta = "L0".equals(step.role) || "L1".equals(step.role)
            || "L2".equals(step.role);
        if (!materialDelta) {
            String expectedMaterial = a.optString(
                "diagnosticMaterialHandleFingerprint", "MISSING");
            String actualMaterial = b.optString(
                "diagnosticMaterialHandleFingerprint", "MISSING");
            if (!expectedMaterial.equals(actualMaterial)) {
                return crossIssue("diagnosticMaterialHandleFingerprint",
                    expectedMaterial, actualMaterial);
            }
            String expectedContent = a.optString("logicalContentFingerprint", "MISSING");
            String actualContent = b.optString("logicalContentFingerprint", "MISSING");
            if (!expectedContent.equals(actualContent)) {
                return crossIssue("logicalContentFingerprint",
                    expectedContent, actualContent);
            }
        }
        return ValidationIssue.pass();
    }

    private static ValidationIssue renderResolutionIssue(
            JSONObject left, JSONObject right) {
        JSONObject a = left.optJSONObject("renderResolution");
        JSONObject b = right.optJSONObject("renderResolution");
        if (a == null || b == null) return crossIssue(
            "renderResolution", "present", "missing");
        String[] fields = {"actualScaleX", "actualScaleY", "viewportWidth",
            "viewportHeight", "internalWidth", "internalHeight"};
        for (String field : fields) {
            JSONObject av = a.optJSONObject(field);
            JSONObject bv = b.optJSONObject(field);
            if (av == null || bv == null) return crossIssue(
                "renderResolution." + field, "present", "missing");
            double expected = av.optDouble("p50", Double.NaN);
            double actual = bv.optDouble("p50", Double.NaN);
            if (Double.doubleToLongBits(expected) != Double.doubleToLongBits(actual)) {
                return crossIssue("renderResolution." + field + ".p50",
                    expected, actual);
            }
        }
        return ValidationIssue.pass();
    }

    private static ValidationIssue geometryWorkIssue(
            JSONObject left, JSONObject right, Step step) {
        JSONObject l = left.optJSONObject("materionFormaPatch3");
        JSONObject r = right.optJSONObject("materionFormaPatch3");
        JSONObject lc = l == null ? null : l.optJSONObject("cardinalNative");
        JSONObject rc = r == null ? null : r.optJSONObject("cardinalNative");
        if (l == null || r == null || lc == null || rc == null) {
            return crossIssue("cardinalDecisionDomain", "present", "missing");
        }
        long expectedMembership = l.optLong("geometryMembershipHash", Long.MIN_VALUE);
        long actualMembership = r.optLong("geometryMembershipHash", Long.MAX_VALUE);
        if (expectedMembership != actualMembership) return crossIssue(
            "geometryMembershipHash", expectedMembership, actualMembership);
        String[] invariant = {"sourceClusters", "midHqClusters", "midClusters",
            "farClusters", "skippedClusters", "candidateCommands",
            "candidatePrimitives"};
        for (String key : invariant) {
            long expected = lc.optLong(key, Long.MIN_VALUE);
            long actual = rc.optLong(key, Long.MAX_VALUE);
            if (expected != actual) return crossIssue(
                "cardinalNative." + key, expected, actual);
        }
        // F1 intentionally removes target-family submissions. Those emitted/removed counters
        // are derived output, not geometry/membership/policy drift.
        if (!"F1".equals(step.role)) {
            String[] derivedButStableOutsideF1 = {"emittedCommands", "commandsRemoved",
                "emittedPrimitives", "primitivesRemoved"};
            for (String key : derivedButStableOutsideF1) {
                long expected = lc.optLong(key, Long.MIN_VALUE);
                long actual = rc.optLong(key, Long.MAX_VALUE);
                if (expected != actual) return crossIssue(
                    "cardinalNative." + key, expected, actual);
            }
        }
        return ValidationIssue.pass();
    }

    private static ValidationIssue crossIssue(String field, Object expected, Object actual) {
        return new ValidationIssue("CROSS_STEP_CONTEXT_CHANGED", field,
            expected, actual, "unexpected change in a Session D stable invariant");
    }

    private static String expectedDiagnosticState(Step step) {
        if ("T1".equals(step.role)) return "visible=true,doubleSided=false,cull=BACK";
        if ("F1".equals(step.role)) return "visible=false,doubleSided=true,cull=NONE";
        return "visible=true,doubleSided=true,cull=NONE";
    }

    private long expectedMaterialIdentity(Step step) {
        Capture control = capture(("L0".equals(step.role) || "L2".equals(step.role))
            ? "L0" : "A0");
        return control == null ? Long.MIN_VALUE : actualMaterialIdentity(control.payload);
    }

    private static long actualMaterialIdentity(JSONObject payload) {
        JSONObject truth = payload.optJSONObject("materionFormaPatch3");
        JSONObject tournament = truth == null ? null : truth.optJSONObject("tournament");
        return tournament == null ? Long.MIN_VALUE
            : tournament.optLong("actualMaterialIdentityHash", Long.MIN_VALUE);
    }

    private boolean diagnosticIdentityMatches(Step step, JSONObject payload) {
        JSONObject truth = payload.optJSONObject("materionFormaPatch3");
        JSONObject current = truth == null ? null : truth.optJSONObject("tournament");
        if (current == null) return false;
        long identity = current.optLong("actualMaterialIdentityHash", Long.MIN_VALUE);
        if (identity == Long.MIN_VALUE) return false;
        if ("L1".equals(step.role)) {
            Capture control = capture("L0");
            return control != null && identity != actualMaterialIdentity(control.payload);
        }
        String controlRole = ("L0".equals(step.role) || "L2".equals(step.role))
            ? "L0" : "A0";
        Capture control = capture(controlRole);
        if (control == null) return true;
        JSONObject controlTruth = control.payload.optJSONObject("materionFormaPatch3");
        JSONObject controlTournament = controlTruth == null ? null
            : controlTruth.optJSONObject("tournament");
        return controlTournament != null
            && identity == controlTournament.optLong(
                "actualMaterialIdentityHash", Long.MAX_VALUE);
    }

    private static boolean contextMatches(JSONObject left, JSONObject right, Step step) {
        return crossStepContextIssue(left, right, step).passed();
    }

    private static PassMetric metric(JSONObject root, String view, String pass) {
        JSONObject profile = root.optJSONObject("filamentGpuProfile");
        JSONArray rows = profile == null ? null : profile.optJSONArray("distributions");
        if (rows == null) return null;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.optJSONObject(index);
            if (row != null && "pass".equals(row.optString("kind"))
                    && view.equals(row.optString("view"))
                    && pass.equals(row.optString("pass"))) return metric(row);
        }
        return null;
    }

    private static PassMetric viewMetric(JSONObject root, String view) {
        JSONObject profile = root.optJSONObject("filamentGpuProfile");
        JSONArray rows = profile == null ? null : profile.optJSONArray("distributions");
        if (rows == null) return null;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.optJSONObject(index);
            if (row != null && "view".equals(row.optString("kind"))
                    && view.equals(row.optString("view"))) return metric(row);
        }
        return null;
    }

    private static PassMetric frameMetric(JSONObject root) {
        JSONObject profile = root.optJSONObject("filamentGpuProfile");
        JSONArray rows = profile == null ? null : profile.optJSONArray("distributions");
        if (rows == null) return null;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.optJSONObject(index);
            if (row != null && "frame".equals(row.optString("kind"))
                    && "FILAMENT_FRAME".equals(row.optString("owner"))) return metric(row);
        }
        return null;
    }

    private static PassMetric metric(JSONObject row) {
        PassMetric out = new PassMetric();
        out.samples = row.optInt("sampleCount", 0);
        out.p50 = row.optDouble("p50Ms", Double.NaN);
        out.p95 = row.optDouble("p95Ms", Double.NaN);
        out.p99 = row.optDouble("p99Ms", Double.NaN);
        return out.samples > 0 && Double.isFinite(out.p50)
            && Double.isFinite(out.p95) && Double.isFinite(out.p99) ? out : null;
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static JSONArray stringArray(String[] values) {
        JSONArray out = new JSONArray();
        if (values != null) for (String value : values) out.put(value);
        return out;
    }
}
