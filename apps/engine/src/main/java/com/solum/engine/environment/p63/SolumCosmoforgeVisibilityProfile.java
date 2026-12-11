package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Same-build A0/B/A1 device bracket for Patch 5 Cosmoforge Visibility V1. */
public final class SolumCosmoforgeVisibilityProfile {
    public static final String SCHEMA = "solum.patch5.cosmoforge_visibility_profile/v1";
    public static final long WARMUP_NANOS = 3_000_000_000L;
    public static final long MEASUREMENT_NANOS = 20_000_000_000L;
    public static final int MINIMUM_MAIN_SAMPLES = 20;

    public static final class Step {
        public final String id;
        public final String role;
        public final boolean visibilityEnabled;

        Step(String id, String role, boolean visibilityEnabled) {
            this.id = id;
            this.role = role;
            this.visibilityEnabled = visibilityEnabled;
        }
    }

    private static final Step[] PLAN = {
        new Step("COSMOFORGE_A0_SOURCE", "A0", false),
        new Step("COSMOFORGE_B_VISIBILITY_V1", "B", true),
        new Step("COSMOFORGE_A1_SOURCE", "A1", false),
    };

    private static final class Capture {
        Step step;
        JSONObject payload;
        String validation;
    }

    private static final class Metric {
        int samples;
        double mainP50;
        double mainP95;
        double gpuP50;
        double gpuP95;
        double presentedFps;
    }

    private final List<Capture> captures = new ArrayList<>();
    private boolean active;
    private int stepIndex;
    private String sessionId = "NOT_STARTED";
    private String status = "NOT_STARTED";
    private String restoreStatus = "NOT_ATTEMPTED";

    public void start(String session) {
        captures.clear();
        stepIndex = 0;
        active = true;
        sessionId = safe(session);
        status = "RUNNING_A0_B_A1";
        restoreStatus = "PENDING";
    }

    public void cancel(String reason) {
        active = false;
        status = "CANCELLED_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public String status() { return status; }
    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < PLAN.length
            ? PLAN[stepIndex] : null;
    }

    public String progressText() {
        Step step = currentStep();
        return step == null ? status : step.role + " " + (stepIndex + 1) + "/3";
    }

    public boolean record(String raw) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("cosmoforge_step_missing");
        Capture capture = new Capture();
        capture.step = step;
        try {
            capture.payload = new JSONObject(raw);
            capture.validation = validate(capture.payload, step);
        } catch (Throwable error) {
            capture.payload = new JSONObject();
            capture.validation = "INVALID_JSON_" + error.getClass().getSimpleName();
        }
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= PLAN.length) {
            active = false;
            status = captures.stream().allMatch(row -> "PASS".equals(row.validation))
                ? "COMPLETE_DEVICE_DATA" : "COMPLETE_WITH_INVALID_READBACK";
            return true;
        }
        return false;
    }

    public void markRestore(boolean restored) {
        restoreStatus = restored ? "EXACT_VISIBILITY_SHADOW_AND_FREEZE_STATE_RESTORED"
            : "RESTORE_FAILED";
        if (!restored) status = "INVALID_RESTORE_FAILED";
    }

    public String toJson() {
        JSONObject out = new JSONObject();
        try {
            out.put("schema", SCHEMA);
            out.put("sessionId", sessionId);
            out.put("status", status);
            out.put("restoreStatus", restoreStatus);
            out.put("minimumMainColorSamples", MINIMUM_MAIN_SAMPLES);
            out.put("fixedShadowMode", "SOURCE");
            out.put("fixedRepresentationPolicy", "FROZEN_CARDINAL_MEMBERSHIP");
            out.put("occlusionPolicy", "R24_DEPTH_HZB_UNAVAILABLE_UNCERTAIN_RENDER");
            JSONArray rows = new JSONArray();
            for (Capture capture : captures) {
                rows.put(new JSONObject()
                    .put("stepId", capture.step.id)
                    .put("role", capture.step.role)
                    .put("visibilityEnabled", capture.step.visibilityEnabled)
                    .put("validation", capture.validation)
                    .put("oneTap", capture.payload));
            }
            out.put("captures", rows);
            appendResult(out);
        } catch (Throwable error) {
            try { out.put("serializationError", error.getClass().getSimpleName()); }
            catch (Throwable ignored) { }
        }
        return out.toString();
    }

    public String toRussianSummary() {
        try {
            JSONObject result = new JSONObject(toJson()).optJSONObject("result");
            if (result == null) return "PATCH 5 Cosmoforge: INCOMPLETE";
            return String.format(Locale.US,
                "PATCH 5 Cosmoforge A0/B/A1\nstatus=%s restore=%s\n"
                    + "Main p50 A0/B/A1=%.3f/%.3f/%.3f ms\n"
                    + "GPU p50 A0/B/A1=%.3f/%.3f/%.3f ms\n"
                    + "saving=%.3f ms drift=%.3f ms overhead=%.4f ms net=%s\n"
                    + "visual=USER_REVIEW_REQUIRED",
                status, restoreStatus,
                result.optDouble("a0MainP50Ms", Double.NaN),
                result.optDouble("candidateMainP50Ms", Double.NaN),
                result.optDouble("a1MainP50Ms", Double.NaN),
                result.optDouble("a0GpuP50Ms", Double.NaN),
                result.optDouble("candidateGpuP50Ms", Double.NaN),
                result.optDouble("a1GpuP50Ms", Double.NaN),
                result.optDouble("mainSavingMs", Double.NaN),
                result.optDouble("baselineDriftMs", Double.NaN),
                result.optDouble("optimizationCpuMs", Double.NaN),
                result.optString("positiveNetSaving", "UNKNOWN"));
        } catch (Throwable error) {
            return "PATCH 5 Cosmoforge: SERIALIZATION_ERROR_"
                + error.getClass().getSimpleName();
        }
    }

    private String validate(JSONObject payload, Step step) {
        JSONObject truth = payload.optJSONObject("cosmoforgePatch5");
        JSONObject visibility = truth == null ? null : truth.optJSONObject("visibility");
        if (visibility == null) return "VISIBILITY_READBACK_MISSING";
        if (!"SOURCE".equals(truth.optString("shadowModeFixed", ""))) {
            return "PATCH4_MODE_NOT_FIXED_SOURCE";
        }
        JSONObject cardinal = truth.optJSONObject("cardinalNative");
        if (cardinal == null || !"CARDINAL_FULL_V1".equals(
                cardinal.optString("actualModeName", ""))) {
            return "CARDINAL_FULL_NOT_ACTUAL";
        }
        JSONObject scenexus = truth.optJSONObject("scenexus");
        if (scenexus == null || scenexus.optInt("totalRecords", -1) != 699
                || scenexus.optInt("alternateEligibleRecords", -1) != 164
                || scenexus.optInt("sourceOnlyRecords", -1) != 535
                || scenexus.optInt("parityMatched", -1) != 164
                || scenexus.optInt("localFallbackRecords", -1) != 0
                || !scenexus.optBoolean("healthy", false)) {
            return "SCENEXUS_FOUNDATION_REGRESSION";
        }
        if (truth.optLong("javaSceneAdds", -1L) != 0L
                || truth.optLong("javaSceneRemoves", -1L) != 0L) {
            return "SCENE_CHURN";
        }
        Metric metric = metric(payload);
        if (metric == null || metric.samples < MINIMUM_MAIN_SAMPLES) {
            return "MAIN_GPU_INSUFFICIENT_SAMPLES_"
                + (metric == null ? 0 : metric.samples);
        }
        if (!step.visibilityEnabled) {
            return !visibility.optBoolean("requested", true)
                    && !visibility.optBoolean("effective", true)
                ? "PASS" : "SOURCE_VISIBILITY_NOT_EXACT";
        }
        if (!visibility.optBoolean("requested", false)
                || !visibility.optBoolean("actual", false)
                || !visibility.optBoolean("effective", false)
                || !visibility.optBoolean("healthy", false)
                || visibility.optInt("testedClusters", 0) <= 0
                || visibility.optInt("frustumHiddenClusters", 0) <= 0
                || visibility.optLong("nativeFrustumSkippedClusters", 0L) <= 0L) {
            return "V1_NOT_REMOVING_PROVEN_HIDDEN_WORK";
        }
        return "PASS";
    }

    private void appendResult(JSONObject out) throws Exception {
        Capture a0 = capture("A0");
        Capture b = capture("B");
        Capture a1 = capture("A1");
        JSONObject result = new JSONObject();
        if (a0 == null || b == null || a1 == null) {
            result.put("status", "INCOMPLETE");
            out.put("result", result);
            return;
        }
        Metric m0 = metric(a0.payload);
        Metric mb = metric(b.payload);
        Metric m1 = metric(a1.payload);
        if (m0 == null || mb == null || m1 == null) {
            result.put("status", "GPU_NOT_MEASURED");
            out.put("result", result);
            return;
        }
        double baseline = (m0.mainP50 + m1.mainP50) * 0.5;
        double drift = Math.abs(m1.mainP50 - m0.mainP50);
        double saving = baseline - mb.mainP50;
        JSONObject truth = b.payload.optJSONObject("cosmoforgePatch5");
        JSONObject visibility = truth == null ? null : truth.optJSONObject("visibility");
        double overhead = visibility == null ? Double.NaN
            : visibility.optDouble("optimizationCpuNanos", Double.NaN) / 1_000_000.0;
        result.put("status", "MEASURED_USER_VISUAL_REVIEW_REQUIRED");
        result.put("a0MainP50Ms", m0.mainP50);
        result.put("candidateMainP50Ms", mb.mainP50);
        result.put("a1MainP50Ms", m1.mainP50);
        result.put("a0GpuP50Ms", m0.gpuP50);
        result.put("candidateGpuP50Ms", mb.gpuP50);
        result.put("a1GpuP50Ms", m1.gpuP50);
        result.put("a0PresentedFps", m0.presentedFps);
        result.put("candidatePresentedFps", mb.presentedFps);
        result.put("a1PresentedFps", m1.presentedFps);
        result.put("a0Samples", m0.samples);
        result.put("candidateSamples", mb.samples);
        result.put("a1Samples", m1.samples);
        result.put("baselineMainP50Ms", baseline);
        result.put("mainSavingMs", saving);
        result.put("baselineDriftMs", drift);
        result.put("optimizationCpuMs", overhead);
        result.put("positiveNetSaving",
            Double.isFinite(overhead) && saving > drift + overhead ? "YES" : "NO");
        result.put("visual", "USER_REVIEW_REQUIRED");
        out.put("result", result);
    }

    private Capture capture(String role) {
        for (Capture capture : captures) {
            if (role.equals(capture.step.role)) return capture;
        }
        return null;
    }

    private static Metric metric(JSONObject root) {
        JSONObject profile = root.optJSONObject("filamentGpuProfile");
        if (profile == null) return null;
        Metric out = new Metric();
        out.samples = profile.optInt("mainColorSampleCount", 0);
        out.mainP50 = profile.optDouble("mainColorP50Ms", Double.NaN);
        out.mainP95 = profile.optDouble("mainColorP95Ms", Double.NaN);
        out.gpuP50 = profile.optDouble("filamentFrameP50Ms", Double.NaN);
        out.gpuP95 = profile.optDouble("filamentFrameP95Ms", Double.NaN);
        out.presentedFps = root.optDouble("presentedFps", Double.NaN);
        return out.samples > 0 && Double.isFinite(out.mainP50)
            && Double.isFinite(out.gpuP50) ? out : null;
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
