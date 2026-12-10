package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Data-only A0/B/A1 device proof for Patch 4B bounded native Shadow History V1. */
public final class SolumShadowHistoryProfile {
    public static final String SCHEMA = "solum.patch4.shadow_history_profile/v1";
    public static final String TARGET_VIEW = "SOLUM_MainScene";
    public static final String TARGET_PASS = "Shadow Pass";
    public static final long WARMUP_NANOS = 3_000_000_000L;
    public static final long MEASUREMENT_NANOS = 20_000_000_000L;
    public static final int MINIMUM_TARGET_SAMPLES = 20;

    public static final class Step {
        public final String id;
        public final String role;
        public final boolean historyEnabled;

        Step(String id, String role, boolean historyEnabled) {
            this.id = id;
            this.role = role;
            this.historyEnabled = historyEnabled;
        }
    }

    private static final Step[] PLAN = {
        new Step("SHADOW_HISTORY_A0_SOURCE", "A0", false),
        new Step("SHADOW_HISTORY_B_V1", "B", true),
        new Step("SHADOW_HISTORY_A1_SOURCE", "A1", false),
    };

    private static final class Capture {
        Step step;
        JSONObject payload;
        String validation;
    }

    private static final class Metric {
        int samples;
        double p50;
        double p95;
        double p99;
        String source;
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
        if (step == null) throw new IllegalStateException("shadow_step_missing");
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
        restoreStatus = restored ? "EXACT_MODE_AND_STATIC_ISOLATION_RESTORED"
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
            out.put("targetView", TARGET_VIEW);
            out.put("targetPass", TARGET_PASS);
            out.put("minimumTargetSamples", MINIMUM_TARGET_SAMPLES);
            out.put("worldStableBase", "EXACT_DIRECTIONAL_ATLAS_WHILE_ALL_KEYS_MATCH");
            out.put("dynamicDelta", "UNSUPPORTED_V1_FULL_CURRENT_INVALIDATION");
            out.put("currentView", "EXACT_CAMERA_KEY_REQUIRED");
            JSONArray rows = new JSONArray();
            for (Capture capture : captures) {
                rows.put(new JSONObject()
                    .put("stepId", capture.step.id)
                    .put("role", capture.step.role)
                    .put("historyEnabled", capture.step.historyEnabled)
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
            if (result == null) return "PATCH 4B Shadow History: INCOMPLETE";
            return String.format(Locale.US,
                "PATCH 4B Shadow History A0/B/A1\nstatus=%s restore=%s\n"
                    + "Shadow p50 A0/B/A1=%.3f/%.3f/%.3f ms\n"
                    + "saving=%.3f ms drift=%.3f ms overhead=%.4f ms net=%s\n"
                    + "visual=USER_REVIEW_REQUIRED",
                status, restoreStatus,
                result.optDouble("a0ShadowP50Ms", Double.NaN),
                result.optDouble("candidateShadowP50Ms", Double.NaN),
                result.optDouble("a1ShadowP50Ms", Double.NaN),
                result.optDouble("shadowSavingMs", Double.NaN),
                result.optDouble("baselineDriftMs", Double.NaN),
                result.optDouble("optimizationCpuMs", Double.NaN),
                result.optString("positiveNetSaving", "UNKNOWN"));
        } catch (Throwable error) {
            return "PATCH 4B Shadow History: SERIALIZATION_ERROR_"
                + error.getClass().getSimpleName();
        }
    }

    private String validate(JSONObject payload, Step step) {
        JSONObject truth = payload.optJSONObject("shadowHistoryPatch4");
        JSONObject nativeState = truth == null ? null : truth.optJSONObject("native");
        if (nativeState == null) return "NATIVE_READBACK_MISSING";
        if (!nativeState.optBoolean("nativeShadowHookActive", false)) {
            return "NATIVE_HOOK_INACTIVE";
        }
        Metric target = metric(payload, step);
        if (target == null) return "SHADOW_GPU_NOT_MEASURED";
        if (target.samples < MINIMUM_TARGET_SAMPLES) {
            return "SHADOW_GPU_INSUFFICIENT_SAMPLES_" + target.samples
                + "_LT_" + MINIMUM_TARGET_SAMPLES;
        }
        if (!step.historyEnabled) {
            return !nativeState.optBoolean("requested", true)
                    && !nativeState.optBoolean("actual", true)
                    && !nativeState.optBoolean("effective", true)
                ? "PASS" : "SOURCE_NOT_EXACT";
        }
        if (!nativeState.optBoolean("requested", false)
                || !nativeState.optBoolean("actual", false)
                || !nativeState.optBoolean("effective", false)
                || !nativeState.optBoolean("healthy", false)
                || nativeState.optLong("shadowReusedPassesTotal", 0L) <= 0L) {
            return "V1_NOT_REUSING_REAL_ATLAS";
        }
        JSONObject delta = truth.optJSONObject("measurementNativeDelta");
        if (delta == null
                || delta.optLong("candidatePasses", -1L) <= 0L
                || delta.optLong("reusedPasses", -1L) <= 0L
                || delta.optLong("currentPasses", -1L) != 0L) {
            return "V1_NOT_EXACT_REUSE_FOR_CAPTURE_WINDOW";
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
        Metric a0Metric = metric(a0.payload, a0.step);
        Metric bMetric = metric(b.payload, b.step);
        Metric a1Metric = metric(a1.payload, a1.step);
        if (a0Metric == null || bMetric == null || a1Metric == null) {
            result.put("status", "SHADOW_GPU_NOT_MEASURED");
            out.put("result", result);
            return;
        }
        double baseline = (a0Metric.p50 + a1Metric.p50) * 0.5;
        double drift = Math.abs(a1Metric.p50 - a0Metric.p50);
        double saving = baseline - bMetric.p50;
        JSONObject truth = b.payload.optJSONObject("shadowHistoryPatch4");
        JSONObject nativeState = truth == null ? null : truth.optJSONObject("native");
        if (nativeState == null) {
            result.put("status", "NATIVE_READBACK_MISSING");
            out.put("result", result);
            return;
        }
        long candidates = Math.max(1L,
            nativeState.optLong("shadowCandidatePassesTotal", 0L));
        double overhead = nativeState.optDouble("optimizationCpuNanos", 0.0)
            / candidates / 1_000_000.0;
        result.put("status", "MEASURED_USER_VISUAL_REVIEW_REQUIRED");
        result.put("a0ShadowP50Ms", a0Metric.p50);
        result.put("candidateShadowP50Ms", bMetric.p50);
        result.put("a1ShadowP50Ms", a1Metric.p50);
        result.put("a0Samples", a0Metric.samples);
        result.put("candidateSamples", bMetric.samples);
        result.put("a1Samples", a1Metric.samples);
        result.put("a0MetricSource", a0Metric.source);
        result.put("candidateMetricSource", bMetric.source);
        result.put("a1MetricSource", a1Metric.source);
        result.put("baselineShadowP50Ms", baseline);
        result.put("shadowSavingMs", saving);
        result.put("baselineDriftMs", drift);
        result.put("optimizationCpuMs", overhead);
        result.put("positiveNetSaving", saving > drift + overhead ? "YES" : "NO");
        result.put("visual", "USER_REVIEW_REQUIRED");
        out.put("result", result);
    }

    private Capture capture(String role) {
        for (Capture capture : captures) {
            if (role.equals(capture.step.role)) return capture;
        }
        return null;
    }

    private static Metric metric(JSONObject root, Step step) {
        JSONObject profile = root.optJSONObject("filamentGpuProfile");
        JSONArray rows = profile == null ? null : profile.optJSONArray("distributions");
        if (rows != null) {
            for (int index = 0; index < rows.length(); index++) {
                JSONObject row = rows.optJSONObject(index);
                if (row == null || !"pass".equals(row.optString("kind"))
                        || !TARGET_VIEW.equals(row.optString("view"))
                        || !TARGET_PASS.equals(row.optString("pass"))) continue;
                Metric value = new Metric();
                value.samples = row.optInt("sampleCount", 0);
                value.p50 = row.optDouble("p50Ms", Double.NaN);
                value.p95 = row.optDouble("p95Ms", Double.NaN);
                value.p99 = row.optDouble("p99Ms", Double.NaN);
                value.source = "EXACT_GPU_TIMESTAMP_DISTRIBUTION";
                return value.samples > 0 && Double.isFinite(value.p50)
                    ? value : null;
            }
        }
        // Exact full-atlas reuse removes renderShadowMaps(), therefore a successful B window has
        // no Shadow Pass timestamp record. Zero is accepted only when the same capture proves
        // native reuse, no current shadow submission, and enough accepted GPU frame samples.
        if (step != null && step.historyEnabled && profile != null) {
            JSONObject truth = root.optJSONObject("shadowHistoryPatch4");
            JSONObject nativeState = truth == null
                ? null : truth.optJSONObject("native");
            JSONObject delta = truth == null
                ? null : truth.optJSONObject("measurementNativeDelta");
            int frameSamples = profile.optInt("filamentFrameSampleCount", 0);
            if (nativeState != null && delta != null
                    && nativeState.optBoolean("requested", false)
                    && nativeState.optBoolean("actual", false)
                    && nativeState.optBoolean("effective", false)
                    && nativeState.optBoolean("healthy", false)
                    && delta.optLong("candidatePasses", -1L) > 0L
                    && delta.optLong("reusedPasses", -1L) >= frameSamples
                    && delta.optLong("currentPasses", -1L) == 0L
                    && frameSamples > 0) {
                Metric value = new Metric();
                value.samples = frameSamples;
                value.p50 = 0.0;
                value.p95 = 0.0;
                value.p99 = 0.0;
                value.source = "EXACT_PASS_NOT_SUBMITTED_NATIVE_REUSE_DELTA";
                return value;
            }
        }
        return null;
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
