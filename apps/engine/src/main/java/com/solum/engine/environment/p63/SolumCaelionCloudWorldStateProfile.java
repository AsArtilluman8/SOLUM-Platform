package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Data-only Patch 6 SOURCE/V1 bracket plus bounded camera and world-change proofs. */
public final class SolumCaelionCloudWorldStateProfile {
    public static final String SCHEMA = "solum.patch6.caelion_profile/v1";
    public static final int MINIMUM_CLOUD_SAMPLES = 20;
    public static final long STATIC_WARMUP_NANOS = 3_000_000_000L;
    public static final long STATIC_MEASUREMENT_NANOS = 20_000_000_000L;
    public static final long MOTION_WARMUP_NANOS = 2_000_000_000L;
    public static final long MOTION_MEASUREMENT_NANOS = 10_000_000_000L;
    public static final long SAFETY_WARMUP_NANOS = 1_000_000_000L;
    public static final long SAFETY_MEASUREMENT_NANOS = 5_000_000_000L;

    public enum Scenario {
        STATIC,
        CAMERA_MOTION,
        WEATHER_CHANGE,
        LIGHT_CHANGE,
        LIGHTNING_DEADLINE
    }

    public static final class Step {
        public final String id;
        public final String role;
        public final boolean candidateEnabled;
        public final Scenario scenario;
        public final long warmupNanos;
        public final long measurementNanos;

        Step(String id, String role, boolean candidateEnabled, Scenario scenario,
                long warmupNanos, long measurementNanos) {
            this.id = id;
            this.role = role;
            this.candidateEnabled = candidateEnabled;
            this.scenario = scenario;
            this.warmupNanos = warmupNanos;
            this.measurementNanos = measurementNanos;
        }

        public boolean requiresCameraMotion() {
            return scenario == Scenario.CAMERA_MOTION;
        }

        public boolean requiresWorldMutation() {
            return scenario == Scenario.WEATHER_CHANGE
                || scenario == Scenario.LIGHT_CHANGE
                || scenario == Scenario.LIGHTNING_DEADLINE;
        }
    }

    private static final Step[] PLAN = {
        new Step("CAELION_A0_SOURCE_STATIC", "A0", false, Scenario.STATIC,
            STATIC_WARMUP_NANOS, STATIC_MEASUREMENT_NANOS),
        new Step("CAELION_B_V1_STATIC", "B", true, Scenario.STATIC,
            STATIC_WARMUP_NANOS, STATIC_MEASUREMENT_NANOS),
        new Step("CAELION_A1_SOURCE_STATIC", "A1", false, Scenario.STATIC,
            STATIC_WARMUP_NANOS, STATIC_MEASUREMENT_NANOS),
        new Step("CAELION_C0_SOURCE_CAMERA", "C0", false,
            Scenario.CAMERA_MOTION, MOTION_WARMUP_NANOS, MOTION_MEASUREMENT_NANOS),
        new Step("CAELION_C1_V1_CAMERA", "C1", true,
            Scenario.CAMERA_MOTION, MOTION_WARMUP_NANOS, MOTION_MEASUREMENT_NANOS),
        new Step("CAELION_W1_WEATHER", "W1", true,
            Scenario.WEATHER_CHANGE, SAFETY_WARMUP_NANOS, SAFETY_MEASUREMENT_NANOS),
        new Step("CAELION_W2_LIGHT", "W2", true,
            Scenario.LIGHT_CHANGE, SAFETY_WARMUP_NANOS, SAFETY_MEASUREMENT_NANOS),
        new Step("CAELION_W3_LIGHTNING", "W3", true,
            Scenario.LIGHTNING_DEADLINE, SAFETY_WARMUP_NANOS,
            SAFETY_MEASUREMENT_NANOS)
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
    }

    private final List<Capture> captures = new ArrayList<>();
    private JSONObject preflight = new JSONObject();
    private boolean active;
    private int stepIndex;
    private String sessionId = "NOT_STARTED";
    private String status = "NOT_STARTED";
    private String restoreStatus = "NOT_ATTEMPTED";

    public void start(String session, String preflightJson) {
        captures.clear();
        stepIndex = 0;
        active = true;
        sessionId = safe(session);
        status = "RUNNING_SOURCE_V1_CAMERA_WORLD_PROOF";
        restoreStatus = "PENDING";
        try { preflight = new JSONObject(preflightJson); }
        catch (Throwable error) {
            preflight = new JSONObject();
            try { preflight.put("status", "INVALID_JSON_"
                + error.getClass().getSimpleName()); }
            catch (Throwable ignored) { }
        }
    }

    public void cancel(String reason) {
        active = false;
        status = "CANCELLED_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public int completedSteps() { return captures.size(); }
    public int totalSteps() { return PLAN.length; }
    public String status() { return status; }
    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < PLAN.length
            ? PLAN[stepIndex] : null;
    }

    public String progressText() {
        Step step = currentStep();
        return step == null ? status : step.role + " " + (stepIndex + 1)
            + "/" + PLAN.length;
    }

    public boolean record(String raw) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("caelion_step_missing");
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
        if (!"PASS".equals(capture.validation)) {
            active = false;
            status = "INVALID_" + capture.validation;
            return true;
        }
        stepIndex++;
        if (stepIndex >= PLAN.length) {
            active = false;
            status = "COMPLETE_DEVICE_DATA_VISUAL_REVIEW_REQUIRED";
            return true;
        }
        return false;
    }

    public void markRestore(boolean restored) {
        restoreStatus = restored ? "EXACT_SOURCE_CAMERA_ENVIRONMENT_OWNERS_RESTORED"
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
            out.put("minimumCloudSamples", MINIMUM_CLOUD_SAMPLES);
            out.put("fixedShadowMode", "SOURCE");
            out.put("fixedMaterionMode", "SOURCE");
            out.put("frequencyDirtyFinalSnapshotReuse", false);
            out.put("preflight", preflight);
            JSONArray rows = new JSONArray();
            for (Capture capture : captures) {
                rows.put(new JSONObject()
                    .put("stepId", capture.step.id)
                    .put("role", capture.step.role)
                    .put("candidateEnabled", capture.step.candidateEnabled)
                    .put("scenario", capture.step.scenario.name())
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
            if (result == null) return "PATCH 6 Caelion: INCOMPLETE";
            return String.format(Locale.US,
                "PATCH 6 Caelion\nstatus=%s restore=%s\n"
                    + "Cloud p50 A0/B/A1=%.3f/%.3f/%.3f ms\n"
                    + "saving=%.3f ms drift=%.3f ms CPU/frame=%.4f ms\n"
                    + "camera world reuse=%d/%d visual=USER_REVIEW_REQUIRED",
                status, restoreStatus,
                result.optDouble("a0CloudP50Ms", Double.NaN),
                result.optDouble("candidateCloudP50Ms", Double.NaN),
                result.optDouble("a1CloudP50Ms", Double.NaN),
                result.optDouble("cloudSavingMs", Double.NaN),
                result.optDouble("baselineCloudDriftMs", Double.NaN),
                result.optDouble("optimizationCpuPerFrameMs", Double.NaN),
                result.optLong("cameraOnlyWorldReuseCount", 0L),
                result.optLong("cameraOnlyChangeCount", 0L));
        } catch (Throwable error) {
            return "PATCH 6 Caelion: SERIALIZATION_ERROR_"
                + error.getClass().getSimpleName();
        }
    }

    private String validate(JSONObject payload, Step step) {
        if (!"complete".equals(payload.optString("status", ""))) {
            return "ONE_TAP_NOT_COMPLETE";
        }
        JSONObject truth = payload.optJSONObject("caelionPatch6");
        if (truth == null) return "CAELION_TRUTH_MISSING";
        if (!"SOURCE".equals(truth.optString("shadowModeFixed", ""))) {
            return "PATCH4_NOT_FIXED_SOURCE";
        }
        JSONObject materion = truth.optJSONObject("materion");
        if (materion == null || !"SOURCE".equals(
                materion.optString("actualMode", ""))) {
            return "MATERION_NOT_FIXED_SOURCE";
        }
        if (truth.optBoolean("frequencyDirtySnapshotReuseEnabled", true)) {
            return "FINAL_SNAPSHOT_REUSE_NOT_DISABLED";
        }
        JSONObject caelion = truth.optJSONObject("caelion");
        if (caelion == null) return "CAELION_READBACK_MISSING";
        boolean requested = caelion.optBoolean("requested", false);
        boolean effective = caelion.optBoolean("effective", false);
        if (step.candidateEnabled) {
            if (!requested || !caelion.optBoolean("actual", false)
                    || !effective || !caelion.optBoolean("healthy", false)
                    || !caelion.optBoolean("worldBaseValid", false)
                    || !SolumCaelionCloudWorldStateV1.CANDIDATE.equals(
                        caelion.optString("candidateId", ""))) {
                return "V1_NOT_ACTUAL_EFFECTIVE_HEALTHY";
            }
        } else if (requested || effective
                || !SolumCaelionCloudWorldStateV1.SOURCE.equals(
                    caelion.optString("candidateId", ""))) {
            return "SOURCE_NOT_EXACT";
        }
        if (caelion.optLong("currentViewFrames", 0L) <= 0L) {
            return "CURRENT_VIEW_NOT_RENDERED";
        }
        if (step.scenario == Scenario.CAMERA_MOTION && step.candidateEnabled
                && (caelion.optLong("cameraOnlyChangeCount", 0L) <= 0L
                    || caelion.optLong("cameraOnlyWorldReuseCount", 0L) <= 0L)) {
            return "CAMERA_WORLD_REUSE_NOT_PROVEN";
        }
        if (step.scenario == Scenario.WEATHER_CHANGE
                && caelion.optLong("weatherInvalidationCount", 0L) <= 0L) {
            return "WEATHER_INVALIDATION_NOT_PROVEN";
        }
        if (step.scenario == Scenario.LIGHT_CHANGE
                && caelion.optLong("lightInvalidationCount", 0L) <= 0L) {
            return "LIGHT_INVALIDATION_NOT_PROVEN";
        }
        if (step.scenario == Scenario.LIGHTNING_DEADLINE
                && caelion.optLong("lightningDeadlineCount", 0L) <= 0L) {
            return "LIGHTNING_DEADLINE_NOT_PROVEN";
        }
        if (step.scenario == Scenario.STATIC) {
            JSONObject passCosts = truth.optJSONObject("passCosts");
            Metric density = metric(passCosts, "cloudDensity");
            Metric optical = metric(passCosts, "cloudComposite");
            Metric reconstruct = metric(passCosts, "cloudReconstruct");
            if (density == null || optical == null || reconstruct == null
                    || density.samples < MINIMUM_CLOUD_SAMPLES
                    || optical.samples < MINIMUM_CLOUD_SAMPLES
                    || reconstruct.samples < MINIMUM_CLOUD_SAMPLES) {
                return "CLOUD_GPU_INSUFFICIENT_SAMPLES";
            }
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
        return "PASS";
    }

    private void appendResult(JSONObject out) throws Exception {
        Capture a0 = capture("A0");
        Capture b = capture("B");
        Capture a1 = capture("A1");
        Capture camera = capture("C1");
        JSONObject result = new JSONObject();
        if (a0 == null || b == null || a1 == null || camera == null) {
            result.put("status", "INCOMPLETE");
            out.put("result", result);
            return;
        }
        Metric m0 = cloudTotalMetric(a0.payload);
        Metric mb = cloudTotalMetric(b.payload);
        Metric m1 = cloudTotalMetric(a1.payload);
        if (m0 == null || mb == null || m1 == null) {
            result.put("status", "GPU_NOT_MEASURED");
            out.put("result", result);
            return;
        }
        double baseline = (m0.p50 + m1.p50) * 0.5;
        double drift = Math.abs(m1.p50 - m0.p50);
        double saving = baseline - mb.p50;
        JSONObject bCaelion = b.payload.getJSONObject("caelionPatch6")
            .getJSONObject("caelion");
        long currentFrames = Math.max(1L,
            bCaelion.optLong("currentViewFrames", 1L));
        double cpuPerFrame = bCaelion.optDouble(
            "optimizationCpuNanos", Double.NaN) / currentFrames / 1_000_000.0;
        JSONObject cameraCaelion = camera.payload.getJSONObject("caelionPatch6")
            .getJSONObject("caelion");
        result.put("status", "MEASURED_USER_VISUAL_REVIEW_REQUIRED");
        result.put("a0CloudP50Ms", m0.p50);
        result.put("candidateCloudP50Ms", mb.p50);
        result.put("a1CloudP50Ms", m1.p50);
        result.put("a0CloudP95Ms", m0.p95);
        result.put("candidateCloudP95Ms", mb.p95);
        result.put("a1CloudP95Ms", m1.p95);
        result.put("baselineCloudP50Ms", baseline);
        result.put("cloudSavingMs", saving);
        result.put("baselineCloudDriftMs", drift);
        result.put("optimizationCpuPerFrameMs", cpuPerFrame);
        result.put("residentBytesAdded",
            bCaelion.optLong("residentBytesAdded", -1L));
        result.put("cameraOnlyChangeCount",
            cameraCaelion.optLong("cameraOnlyChangeCount", 0L));
        result.put("cameraOnlyWorldReuseCount",
            cameraCaelion.optLong("cameraOnlyWorldReuseCount", 0L));
        result.put("savingAboveDriftAndCpu",
            Double.isFinite(cpuPerFrame) && saving > drift + cpuPerFrame);
        result.put("positiveNetSaving", "PENDING_USER_VISUAL_REVIEW");
        result.put("visual", "USER_REVIEW_REQUIRED");
        out.put("result", result);
    }

    private Capture capture(String role) {
        for (Capture capture : captures) {
            if (role.equals(capture.step.role)) return capture;
        }
        return null;
    }

    private static Metric cloudTotalMetric(JSONObject root) {
        JSONObject truth = root.optJSONObject("caelionPatch6");
        return metric(truth == null ? null : truth.optJSONObject("passCosts"),
            "cloudTotal");
    }

    private static Metric metric(JSONObject passCosts, String key) {
        JSONObject value = passCosts == null ? null : passCosts.optJSONObject(key);
        if (value == null) return null;
        Metric out = new Metric();
        out.samples = value.optInt("sampleCount", 0);
        out.p50 = value.optDouble("p50Ms", Double.NaN);
        out.p95 = value.optDouble("p95Ms", Double.NaN);
        return out.samples > 0 && Double.isFinite(out.p50) ? out : null;
    }

    public static Step[] steps() { return PLAN.clone(); }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
