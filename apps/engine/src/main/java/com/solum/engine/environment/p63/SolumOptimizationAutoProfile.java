package com.solum.engine.environment.p63;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Data-only plan for one-button, non-persistent Mobile V1 acceptance. */
public final class SolumOptimizationAutoProfile {
    public static final String SCHEMA = "solum.optimization_auto_profile/v3";
    public static final String PLAN_KIND =
        "VEGETATION_PREMIUM_MOBILE_V1_ACCEPTANCE";
    public static final int BASELINE_DRIFT_TARGET_PERCENT = 5;
    public static final int BASELINE_DRIFT_LIMIT_PERCENT = 10;
    public static final int MINIMUM_GPU_SAMPLED_FRAMES = 30;
    private static final double FIXED_SCALE = 0.95;
    private static final double FIXED_SCALE_TOLERANCE = 0.01;

    public static final class Step {
        public final String id;
        public final String pairId;
        public final String role;
        public final String changedOwner;
        public final boolean grassVisible;
        public final boolean flowersVisible;
        public final boolean aoEnabled;
        public final boolean shadowsEnabled;
        public final String vegetationMode;
        public final boolean doubleSided;
        public final String promptRu;

        Step(
                String id,
                String pairId,
                String role,
                String changedOwner,
                boolean grassVisible,
                boolean flowersVisible,
                boolean aoEnabled,
                boolean shadowsEnabled,
                String vegetationMode,
                boolean doubleSided,
                String promptRu) {
            this.id = id;
            this.pairId = pairId;
            this.role = role;
            this.changedOwner = changedOwner;
            this.grassVisible = grassVisible;
            this.flowersVisible = flowersVisible;
            this.aoEnabled = aoEnabled;
            this.shadowsEnabled = shadowsEnabled;
            this.vegetationMode = vegetationMode;
            this.doubleSided = doubleSided;
            this.promptRu = promptRu;
        }

        /** Material identity is independent from the one-sided raster diagnostic. */
        public String expectedMaterialMode() {
            return vegetationMode;
        }
    }

    private static final class Capture {
        Step step;
        String oneTapJson;
        boolean valid;
        String invalidReason;
        boolean gpuRobustMediansValid;
        boolean gpuExactMaximaValid;
        String gpuEvidenceStatus;
    }

    private final List<Capture> captures = new ArrayList<>();
    private Step[] plan = new Step[0];
    private int stepIndex;
    private String sessionId = "not_started";
    private String status = "not_started";
    private boolean active;
    private boolean restored;
    private boolean fixedBenchmarkStateRestored;
    private String restoreStatus = "not_attempted";

    public void start(
            String requestedSessionId,
            boolean baselineAoEnabled,
            boolean baselineShadowsEnabled) {
        captures.clear();
        plan = buildPlan(baselineAoEnabled, baselineShadowsEnabled);
        stepIndex = 0;
        sessionId = safe(requestedSessionId);
        status = "running";
        active = true;
        restored = false;
        fixedBenchmarkStateRestored = false;
        restoreStatus = "pending";
    }

    public void cancel(String reason) {
        active = false;
        status = "cancelled_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public boolean hasResult() { return !captures.isEmpty(); }
    public int completedSteps() { return captures.size(); }
    public int totalSteps() { return plan.length; }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < plan.length
            ? plan[stepIndex] : null;
    }

    /** Records one complete passive capture and advances to the next requested state. */
    public boolean recordCurrentCapture(String rawJson) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("optimization_step_missing");
        Capture capture = new Capture();
        capture.step = step;
        capture.oneTapJson = validJsonObject(rawJson) ? rawJson.trim() : "{}";
        capture.invalidReason = validate(capture.oneTapJson, step);
        capture.valid = "none".equals(capture.invalidReason);
        capture.gpuEvidenceStatus = gpuEvidenceStatus(capture.oneTapJson);
        capture.gpuRobustMediansValid = robustGpuMediansAvailable(
            capture.gpuEvidenceStatus);
        capture.gpuExactMaximaValid = gpuExactMaximaValid(capture.oneTapJson);
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= plan.length) {
            active = false;
            status = "complete_pending_restore";
            return true;
        }
        return false;
    }

    public void markRestoreResult(
            boolean grassVisible,
            boolean flowersVisible,
            boolean aoEnabled,
            boolean shadowsEnabled,
            String vegetationMode,
            boolean doubleSided,
            boolean benchmarkStateRestored) {
        fixedBenchmarkStateRestored = benchmarkStateRestored;
        restored = grassVisible && flowersVisible
            && (plan.length == 0 || aoEnabled == plan[0].aoEnabled)
            && (plan.length == 0 || shadowsEnabled == plan[0].shadowsEnabled)
            && "CURRENT".equals(vegetationMode)
            && doubleSided
            && fixedBenchmarkStateRestored;
        restoreStatus = restored
            ? "RESTORED_OBSERVABLE_STATE_SHADOWS_REQUESTED_NO_READBACK"
            : "RESTORE_MISMATCH";
        if (status.startsWith("complete")) {
            status = restored
                ? "complete_restored_shadow_requested_no_readback"
                : "complete_restore_failed";
        }
    }

    public String progressText() {
        Step step = currentStep();
        if (step == null) {
            return "Оптимизация: " + status + " · " + captures.size() + "/" + plan.length;
        }
        return "Оптимизация " + (stepIndex + 1) + "/" + plan.length
            + " · " + step.id;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(262144);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "planKind", PLAN_KIND).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", status).append(',');
        out.append("\"nonPersistent\":true,")
            .append("\"premiumStateRestored\":").append(restored).append(',')
            .append("\"fixedBenchmarkStateRestored\":")
                .append(fixedBenchmarkStateRestored).append(',');
        field(out, "restoreStatus", restoreStatus).append(',');
        out.append("\"completedSteps\":").append(captures.size()).append(',')
            .append("\"totalSteps\":").append(plan.length).append(',')
            .append("\"captures\":[");
        for (int i = 0; i < captures.size(); i++) {
            if (i > 0) out.append(',');
            Capture capture = captures.get(i);
            out.append('{');
            appendStep(out, capture.step).append(',');
            out.append("\"validForPresentedStep\":").append(capture.valid).append(',');
            field(out, "invalidReason", capture.invalidReason).append(',');
            out.append("\"gpuRobustMediansValid\":")
                .append(capture.gpuRobustMediansValid).append(',')
                .append("\"gpuExactMaximaValid\":")
                .append(capture.gpuExactMaximaValid).append(',');
            field(out, "gpuEvidenceStatus", capture.gpuEvidenceStatus).append(',');
            out.append("\"oneTap\":").append(capture.oneTapJson).append('}');
        }
        out.append("],\"comparisons\":[");
        String[] pairs = comparisonIds();
        for (int i = 0; i < pairs.length; i++) {
            if (i > 0) out.append(',');
            appendComparison(out, pairs[i]);
        }
        out.append("],\"derivedCalibration\":");
        appendDerivedCalibration(out);
        return out.append('}').toString();
    }

    public String toRussianSummary() {
        StringBuilder out = new StringBuilder(4096);
        out.append("SOLUM: ПРИЁМКА VEGETATION PREMIUM MOBILE V1\n\n")
            .append("Статус: ").append(status).append('\n')
            .append("Состояние Premium восстановлено: ").append(restored).append('\n')
            .append("Шаги: ").append(captures.size()).append('/').append(plan.length)
            .append("\n\nСравнения:\n");
        for (String pair : comparisonIds()) {
            Capture before = comparisonBefore(pair);
            Capture variant = comparisonVariant(pair);
            Capture after = comparisonAfter(pair);
            out.append("- ").append(pair).append(": ");
            if (!comparisonInputsValid(before, variant, after)) {
                out.append("UNKNOWN — неполный/недействительный bracketed A/B\n");
                continue;
            }
            double beforeMs = frameMs(before);
            double afterMs = frameMs(after);
            double baseMs = (beforeMs + afterMs) * 0.5;
            double variantMs = frameMs(variant);
            double drift = driftPercent(beforeMs, afterMs);
            out.append("frame ").append(one(baseMs)).append(" → ")
                .append(one(variantMs)).append(" ms; экономия ")
                .append(one(baseMs - variantMs)).append(" ms; drift ")
                .append(one(drift)).append("%; ")
                .append(drift <= BASELINE_DRIFT_TARGET_PERCENT
                    ? "BRACKETED_TARGET_STABLE"
                    : drift <= BASELINE_DRIFT_LIMIT_PERCENT
                        ? "RETRY_RECOMMENDED_DRIFT" : "REJECTED_DRIFT")
                .append('\n');
        }
        return out.append("\nMobile V1 не сохраняется и не становится default.\n")
            .append("Принятие требует и GPU-выигрыш, и сохранение Premium-картинки.\n")
            .toString();
    }

    private void appendComparison(StringBuilder out, String pair) {
        Capture before = comparisonBefore(pair);
        Capture variant = comparisonVariant(pair);
        Capture after = comparisonAfter(pair);
        boolean inputsValid = comparisonInputsValid(before, variant, after);
        double beforeMs = inputsValid ? frameMs(before) : Double.NaN;
        double afterMs = inputsValid ? frameMs(after) : Double.NaN;
        double baselineMs = inputsValid ? (beforeMs + afterMs) * 0.5 : Double.NaN;
        double variantMs = inputsValid ? frameMs(variant) : Double.NaN;
        double drift = inputsValid ? driftPercent(beforeMs, afterMs) : Double.NaN;
        boolean presentedValid = inputsValid
            && drift <= BASELINE_DRIFT_TARGET_PERCENT;
        boolean gpuInputsValid = presentedValid
            && before.gpuRobustMediansValid
            && variant.gpuRobustMediansValid
            && after.gpuRobustMediansValid;
        double beforeGpuMs = gpuInputsValid ? gpuP50(before.oneTapJson) : Double.NaN;
        double afterGpuMs = gpuInputsValid ? gpuP50(after.oneTapJson) : Double.NaN;
        double gpuDrift = gpuInputsValid
            ? driftPercent(beforeGpuMs, afterGpuMs) : Double.NaN;
        boolean robustGpuValid = gpuInputsValid
            && Double.isFinite(gpuDrift)
            && gpuDrift <= BASELINE_DRIFT_TARGET_PERCENT;
        boolean exactMaximaValid = robustGpuValid
            && before.gpuExactMaximaValid
            && variant.gpuExactMaximaValid
            && after.gpuExactMaximaValid;
        out.append('{');
        field(out, "pairId", pair).append(',');
        out.append("\"validForAttribution\":").append(robustGpuValid).append(',')
            .append("\"validForPresentedBracket\":").append(presentedValid).append(',')
            .append("\"validForGpuRobustMedianAttribution\":")
                .append(robustGpuValid).append(',')
            .append("\"validForExactGpuMaximaAttribution\":")
                .append(exactMaximaValid).append(',');
        field(out, "confidence", robustGpuValid
            ? "BOUNDED_BRACKETED_R6_ROBUST_MEDIANS"
            : presentedValid ? "PRESENTED_ONLY_GPU_EVIDENCE_PARTIAL"
            : inputsValid && drift <= BASELINE_DRIFT_LIMIT_PERCENT
                ? "RETRY_RECOMMENDED_BASELINE_DRIFT"
                : inputsValid ? "REJECTED_BASELINE_DRIFT" : "UNKNOWN").append(',');
        out.append("\"baselineDriftTargetPercent\":")
            .append(BASELINE_DRIFT_TARGET_PERCENT).append(',');
        out.append("\"baselineDriftLimitPercent\":")
            .append(BASELINE_DRIFT_LIMIT_PERCENT).append(',')
            .append("\"baselineDriftPercent\":").append(jsonNumber(drift)).append(',')
            .append("\"baselineGpuDriftPercent\":")
                .append(jsonNumber(gpuDrift)).append(',')
            .append("\"baselineFrameMs\":").append(jsonNumber(baselineMs)).append(',')
            .append("\"variantFrameMs\":").append(jsonNumber(variantMs)).append(',')
            .append("\"savedFrameMs\":").append(jsonNumber(baselineMs - variantMs)).append(',')
            .append("\"baselinePresentedFps\":")
                .append(jsonNumber(baselineMs > 0.0 ? 1000.0 / baselineMs : Double.NaN))
                .append(',')
            .append("\"variantPresentedFps\":")
                .append(jsonNumber(variantMs > 0.0 ? 1000.0 / variantMs : Double.NaN))
                .append(',')
            .append("\"baselineGpuP50Ms\":")
                .append(jsonNumber(gpuInputsValid
                    ? (beforeGpuMs + afterGpuMs) * 0.5
                    : Double.NaN)).append(',')
            .append("\"variantGpuP50Ms\":")
                .append(jsonNumber(gpuInputsValid
                    ? gpuP50(variant.oneTapJson) : Double.NaN))
                .append(',');
        long removed = inputsValid
            ? Math.max(0L, visibleTriangles(before) - visibleTriangles(variant)) : 0L;
        out.append("\"sourceTrianglesRemoved\":").append(removed).append(',')
            .append("\"savedFrameMsPerMillionSourceTriangles\":")
            .append(jsonNumber(presentedValid && removed > 0L
                ? (baselineMs - variantMs) * 1_000_000.0 / removed : Double.NaN))
            .append(',');
        field(out, "triangleCoefficientScope", removed > 0L
            ? "LOW_SCENE_EMBEDDED_SOURCE_TRIANGLES_NOT_SCREEN_FRAGMENTS"
            : "NOT_APPLICABLE_SAME_GEOMETRY");
        out.append('}');
    }

    private void appendDerivedCalibration(StringBuilder out) {
        out.append('{');
        field(out, "status", "MOBILE_V1_SINGLE_CANDIDATE_NOT_ADDITIVE").append(',');
        out.append("\"activeCacheBudgetBytes\":0,");
        field(out, "warning",
            "PACKED_TEXTURE_LOOKUPS_REMAIN_NOT_A_BANDWIDTH_DECOMPOSITION");
        out.append('}');
    }

    private static StringBuilder appendStep(StringBuilder out, Step step) {
        field(out, "stepId", step.id).append(',');
        field(out, "pairId", step.pairId).append(',');
        field(out, "role", step.role).append(',');
        field(out, "changedOwner", step.changedOwner).append(',');
        field(out, "vegetationMode", step.vegetationMode).append(',');
        field(out, "expectedMaterialMode", step.expectedMaterialMode()).append(',');
        field(out, "promptRu", step.promptRu).append(',');
        return out.append("\"requestedGrassVisible\":").append(step.grassVisible).append(',')
            .append("\"requestedFlowersVisible\":").append(step.flowersVisible).append(',')
            .append("\"requestedAoEnabled\":").append(step.aoEnabled).append(',')
            .append("\"requestedShadowsEnabled\":").append(step.shadowsEnabled).append(',')
            .append("\"requestedDoubleSided\":").append(step.doubleSided);
    }

    private Capture capture(String stepId) {
        for (Capture capture : captures) {
            if (stepId.equals(capture.step.id)) return capture;
        }
        return null;
    }

    private Capture comparisonBefore(String pair) {
        if ("vegetation_premium_mobile_v1".equals(pair)) {
            return capture("mobile_v1_current_a");
        }
        return null;
    }

    private Capture comparisonVariant(String pair) {
        if ("vegetation_premium_mobile_v1".equals(pair)) return capture("mobile_v1");
        return null;
    }

    private Capture comparisonAfter(String pair) {
        if ("vegetation_premium_mobile_v1".equals(pair)) {
            return capture("mobile_v1_current_b");
        }
        return null;
    }

    private static boolean comparisonInputsValid(
            Capture before, Capture variant, Capture after) {
        return before != null && variant != null && after != null
            && before.valid && variant.valid && after.valid
            && fingerprintMatches(before.oneTapJson, variant.oneTapJson)
            && fingerprintMatches(before.oneTapJson, after.oneTapJson)
            && thermalStatus(before) == thermalStatus(variant)
            && thermalStatus(before) == thermalStatus(after);
    }

    private static boolean fingerprintMatches(String left, String right) {
        String a = object(left, "startContext");
        String b = object(right, "startContext");
        return string(a, "buildId").equals(string(b, "buildId"))
            && string(a, "installedApkSha256").equals(string(b, "installedApkSha256"))
            && string(a, "stageHash").equals(string(b, "stageHash"))
            && string(a, "settingsHash").equals(string(b, "settingsHash"))
            && string(a, "cameraHash").equals(string(b, "cameraHash"))
            && string(a, "weather").equals(string(b, "weather"))
            && string(a, "quality").equals(string(b, "quality"))
            && Double.doubleToLongBits(number(a, "timeOfDay"))
                == Double.doubleToLongBits(number(b, "timeOfDay"))
            && bool(a, "timePaused", false) && bool(b, "timePaused", false)
            && !bool(a, "timeTransitioning", true)
            && !bool(b, "timeTransitioning", true)
            && resolutionFingerprintMatches(left, right);
    }

    private static double frameMs(Capture capture) {
        double fps = capture == null ? Double.NaN
            : number(capture.oneTapJson, "presentedFps");
        return fps > 0.0 ? 1000.0 / fps : Double.NaN;
    }

    private static int thermalStatus(Capture capture) {
        double value = capture == null ? Double.NaN : number(
            object(capture.oneTapJson, "system"), "maximumThermalStatus");
        return Double.isFinite(value) ? (int)value : -1;
    }

    private static double driftPercent(double beforeMs, double afterMs) {
        double center = (beforeMs + afterMs) * 0.5;
        return center > 0.0 ? Math.abs(afterMs - beforeMs) * 100.0 / center
            : Double.NaN;
    }

    private static long visibleTriangles(Capture capture) {
        double value = capture == null ? Double.NaN : number(
            object(capture.oneTapJson, "startContext"),
            "visibleVegetationSourceTriangleCount");
        return Double.isFinite(value) && value >= 0.0 ? (long)value : 0L;
    }

    private static String validate(String json, Step step) {
        if (!validJsonObject(json)) return "one_tap_missing";
        if (!string(json, "status").startsWith("complete")) return "one_tap_not_complete";
        if (!bool(json, "contextMatches", false)) return "context_changed_inside_step";
        if (!SolumOneTapPerformanceCapture.FIXED_SCALE_CAPTURE_MODE.equals(
                string(json, "captureMode"))) return "fixed_capture_mode_missing";
        if (number(json, "configuredWarmupSeconds") != 3.0
                || number(json, "configuredMeasurementSeconds") != 20.0) {
            return "fixed_capture_window_mismatch";
        }
        if (!"PRESENTED_INTERVAL_MEDIAN_STABLE".equals(
                string(json, "warmupStabilityStatus"))) {
            return "fixed_warmup_not_stable";
        }
        if (!"TARGET_PRESENTED_AND_PENDING_DRAIN_COMPLETE".equals(
                string(json, "measurementTargetStatus"))) {
            return "fixed_measurement_target_incomplete";
        }
        if (number(json, "measuredPresented")
                < SolumOneTapPerformanceCapture.OPT_G4_MINIMUM_PRESENTED_FRAMES) {
            return "insufficient_presented_frames";
        }
        String resolutionFailure = validateFixedResolution(json);
        if (!"none".equals(resolutionFailure)) return resolutionFailure;
        String start = object(json, "startContext");
        String end = object(json, "endContext");
        if (!matches(start, step) || !matches(end, step)) return "actual_state_mismatch";
        if (number(json, "presentedFps") <= 0.0) return "no_presented_frames";
        String system = object(json, "system");
        if (bool(system, "lowMemoryObserved", false)) return "android_low_memory_observed";
        double minimumThermal = number(system, "minimumThermalStatus");
        double maximumThermal = number(system, "maximumThermalStatus");
        if (Double.isFinite(maximumThermal) && maximumThermal > 1.0) {
            return "thermal_above_light";
        }
        if (Double.isFinite(minimumThermal) && Double.isFinite(maximumThermal)
                && minimumThermal != maximumThermal) {
            return "thermal_changed_inside_step";
        }
        return "none";
    }

    private static String gpuEvidenceStatus(String json) {
        String timingStatus = string(json, "gpuPassTimingStatus");
        boolean completeSnapshot =
            "AVAILABLE_ASYNC_FILAMENT_GPU_FRAME_VIEW_PASS".equals(timingStatus);
        boolean boundedPendingTail =
            "PARTIAL_FILAMENT_GPU_PROFILER_SNAPSHOT".equals(timingStatus);
        if (!completeSnapshot && !boundedPendingTail) {
            return "PARTIAL_OR_UNAVAILABLE_" + safe(timingStatus);
        }
        String profile = object(json, "filamentGpuProfile");
        if (!validJsonObject(profile)) return "PARTIAL_PROFILE_OBJECT_MISSING";
        if (!"AVAILABLE_NO_STRUCTURAL_VIOLATION_DETECTED".equals(
                string(profile, "integrityStatus"))) {
            return "PARTIAL_INTEGRITY_" + safe(string(profile, "integrityStatus"));
        }
        if (number(profile, "rejectedFrames") != 0.0
                || number(profile, "rejectedRecords") != 0.0) {
            return "PARTIAL_REJECTED_ASYNC_GENERATION_RECORDS";
        }
        double frameSamples = number(profile, "filamentFrameSampleCount");
        double frameP50 = number(profile, "filamentFrameP50Ms");
        if (number(profile, "sampledFrames") < MINIMUM_GPU_SAMPLED_FRAMES
                || frameSamples < MINIMUM_GPU_SAMPLED_FRAMES
                || !Double.isFinite(frameP50) || frameP50 <= 0.0) {
            return "PARTIAL_INSUFFICIENT_GPU_SAMPLES";
        }
        return completeSnapshot
            ? "ROBUST_MEDIANS_AVAILABLE_R6_MAXIMA_FAIL_CLOSED"
            : "ROBUST_MEDIANS_AVAILABLE_R6_PENDING_TAIL_MAXIMA_FAIL_CLOSED";
    }

    private static String validateFixedResolution(String oneTap) {
        String resolution = object(oneTap, "renderResolution");
        if (!"COMPLETE_PER_PRESENTED_FRAME".equals(
                string(resolution, "readbackStatus"))) {
            return "actual_resolution_readback_incomplete";
        }
        double presented = number(oneTap, "measuredPresented");
        double samples = number(resolution, "sampleCount");
        if (!(presented > 0.0) || samples != presented) {
            return "actual_resolution_sample_count_mismatch";
        }
        String scaleX = object(resolution, "actualScaleX");
        String scaleY = object(resolution, "actualScaleY");
        if (!fixedScaleDistribution(scaleX) || !fixedScaleDistribution(scaleY)) {
            return "actual_fixed_scale_mismatch";
        }
        String pixels = object(resolution, "internalPixels");
        if (!(number(pixels, "p50") > 0.0)
                || number(pixels, "min") != number(pixels, "max")) {
            return "internal_pixel_count_unstable";
        }
        return "none";
    }

    private static boolean fixedScaleDistribution(String json) {
        double min = number(json, "min");
        double max = number(json, "max");
        double p50 = number(json, "p50");
        return Double.isFinite(min) && Double.isFinite(max) && Double.isFinite(p50)
            && Math.abs(min - FIXED_SCALE) <= FIXED_SCALE_TOLERANCE
            && Math.abs(max - FIXED_SCALE) <= FIXED_SCALE_TOLERANCE
            && Math.abs(p50 - FIXED_SCALE) <= FIXED_SCALE_TOLERANCE
            && max - min <= 0.001;
    }

    private static boolean resolutionFingerprintMatches(String left, String right) {
        String a = object(left, "renderResolution");
        String b = object(right, "renderResolution");
        return string(a, "mode").equals(string(b, "mode"))
            && number(object(a, "viewportWidth"), "p50")
                == number(object(b, "viewportWidth"), "p50")
            && number(object(a, "viewportHeight"), "p50")
                == number(object(b, "viewportHeight"), "p50")
            && number(object(a, "internalPixels"), "p50")
                == number(object(b, "internalPixels"), "p50")
            && number(object(a, "actualScaleX"), "p50")
                == number(object(b, "actualScaleX"), "p50")
            && number(object(a, "actualScaleY"), "p50")
                == number(object(b, "actualScaleY"), "p50");
    }

    private static boolean gpuExactMaximaValid(String json) {
        return robustGpuMediansAvailable(gpuEvidenceStatus(json))
            && bool(object(json, "filamentGpuProfile"), "maximaAccepted", false);
    }

    private static boolean matches(String context, Step step) {
        return validJsonObject(context)
            && bool(context, "diagnosticGrassVisible", !step.grassVisible)
                == step.grassVisible
            && bool(context, "diagnosticFlowersVisible", !step.flowersVisible)
                == step.flowersVisible
            && bool(context, "diagnosticAoEnabled", !step.aoEnabled) == step.aoEnabled
            && bool(context, "diagnosticShadowsEnabled", !step.shadowsEnabled)
                == step.shadowsEnabled
            && "APPLIED_READBACK_MATCH".equals(
                string(context, "diagnosticAoApplyStatus"))
            && "APPLIED_PUBLIC_SETTER_NO_GETTER".equals(
                string(context, "diagnosticShadowsApplyStatus"))
            && step.expectedMaterialMode().equals(
                string(context, "diagnosticVegetationMode"))
            && bool(context, "diagnosticDoubleSided", !step.doubleSided)
                == step.doubleSided
            && "VERIFIED_EXACT".equals(
                string(context, "diagnosticVegetationReadbackStatus"))
            && number(context, "diagnosticActiveMaterialCount") > 0.0
            && !string(context, "diagnosticMaterialHandleFingerprint").isEmpty()
            && !"UNKNOWN".equals(
                string(context, "diagnosticMaterialHandleFingerprint"))
            && Math.abs(number(context, "diagnosticMaskThresholdMinimum") - 0.3333)
                <= 1.0e-6
            && Math.abs(number(context, "diagnosticMaskThresholdMaximum") - 0.3333)
                <= 1.0e-6;
    }

    private static double gpuP50(String oneTap) {
        return number(object(oneTap, "filamentGpuProfile"), "filamentFrameP50Ms");
    }

    private static boolean robustGpuMediansAvailable(String status) {
        return status != null && status.startsWith("ROBUST_MEDIANS_AVAILABLE_R6_");
    }

    private static Step[] buildPlan(boolean ao, boolean shadows) {
        return new Step[] {
            step("mobile_v1_current_a", "vegetation_premium_mobile_v1",
                "baseline", "none", true, true, ao, shadows,
                "CURRENT", true,
                "Mobile V1 A: точный Premium-эталон"),
            step("mobile_v1", "vegetation_premium_mobile_v1", "variant",
                "PremiumVegetationTangentNormalAndInstanceRotation",
                true, true, ao, shadows,
                "MOBILE_V1", true,
                "Mobile V1: цвет, opacity и packed AO сохранены"),
            step("mobile_v1_current_b", "vegetation_premium_mobile_v1",
                "baseline", "none", true, true, ao, shadows,
                "CURRENT", true,
                "Mobile V1 B: Premium должен вернуться точно")
        };
    }

    private static Step step(
            String id, String pair, String role, String owner,
            boolean grass, boolean flowers, boolean ao, boolean shadows,
            String mode, boolean doubleSided, String prompt) {
        return new Step(id, pair, role, owner, grass, flowers, ao, shadows,
            mode, doubleSided, prompt);
    }

    private static String[] comparisonIds() {
        return new String[] {"vegetation_premium_mobile_v1"};
    }

    private static String object(String json, String name) {
        int value = valueStart(json, name);
        if (value < 0 || value >= json.length() || json.charAt(value) != '{') return "{}";
        int depth = 0;
        boolean quoted = false;
        boolean escaped = false;
        for (int i = value; i < json.length(); i++) {
            char c = json.charAt(i);
            if (quoted) {
                if (escaped) escaped = false;
                else if (c == '\\') escaped = true;
                else if (c == '"') quoted = false;
                continue;
            }
            if (c == '"') quoted = true;
            else if (c == '{') depth++;
            else if (c == '}' && --depth == 0) return json.substring(value, i + 1);
        }
        return "{}";
    }

    private static String string(String json, String name) {
        int value = valueStart(json, name);
        if (value < 0 || value >= json.length() || json.charAt(value) != '"') return "";
        StringBuilder out = new StringBuilder();
        boolean escaped = false;
        for (int i = value + 1; i < json.length(); i++) {
            char c = json.charAt(i);
            if (escaped) {
                out.append(c);
                escaped = false;
            } else if (c == '\\') escaped = true;
            else if (c == '"') return out.toString();
            else out.append(c);
        }
        return "";
    }

    private static boolean bool(String json, String name, boolean fallback) {
        int value = valueStart(json, name);
        if (value < 0) return fallback;
        if (json.startsWith("true", value)) return true;
        if (json.startsWith("false", value)) return false;
        return fallback;
    }

    private static double number(String json, String name) {
        int value = valueStart(json, name);
        if (value < 0) return Double.NaN;
        int end = value;
        while (end < json.length()) {
            char c = json.charAt(end);
            if (!(c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E'
                    || (c >= '0' && c <= '9'))) break;
            end++;
        }
        if (end == value) return Double.NaN;
        try { return Double.parseDouble(json.substring(value, end)); }
        catch (Throwable ignored) { return Double.NaN; }
    }

    private static int valueStart(String json, String name) {
        if (json == null) return -1;
        String key = "\"" + name + "\"";
        int index = json.indexOf(key);
        if (index < 0) return -1;
        index = json.indexOf(':', index + key.length());
        if (index < 0) return -1;
        index++;
        while (index < json.length() && Character.isWhitespace(json.charAt(index))) index++;
        return index;
    }

    private static boolean validJsonObject(String value) {
        if (value == null) return false;
        String trimmed = value.trim();
        return trimmed.length() >= 2
            && trimmed.charAt(0) == '{'
            && trimmed.charAt(trimmed.length() - 1) == '}';
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        return out.append('"').append(escape(name)).append("\":\"")
            .append(escape(safe(value))).append('"');
    }

    private static String escape(String value) {
        return safe(value).replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "UNKNOWN" : value.trim();
    }

    private static String jsonNumber(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String one(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.1f", value) : "UNKNOWN";
    }
}
