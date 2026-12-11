package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Data-only owner for the short eight-mode STATIC/MOTION matrix. */
public final class RenderOptimizationMatrixBenchmark {
    public static final String SCHEMA = "solum.render_v123_full_matrix/v1";

    public enum Scenario { STATIC, MOTION }

    public static final class Step {
        public final String id;
        public final Scenario scenario;
        public final RenderOptimizationMode mode;
        public final boolean baselineAnchor;

        Step(String id, Scenario scenario, RenderOptimizationMode mode,
                boolean baselineAnchor) {
            this.id = id;
            this.scenario = scenario;
            this.mode = mode;
            this.baselineAnchor = baselineAnchor;
        }

        public boolean isMotion() { return scenario == Scenario.MOTION; }
    }

    private static final class Capture {
        Step step;
        String json;
        String validation;
    }

    private final List<Step> plan = new ArrayList<>();
    private final List<Capture> captures = new ArrayList<>();
    private int stepIndex;
    private String sessionId = "not_started";
    private String status = "not_started";
    private boolean active;
    private RenderOptimizationMode restoreMode = RenderOptimizationMode.BASELINE_CURRENT;
    private boolean modeRestored;
    private boolean rendererRestored;
    private boolean timeRestored;
    private boolean cameraRestored;
    private boolean shortV1V2Proof;

    public RenderOptimizationMatrixBenchmark() { configurePlan(); }

    private void configurePlan() {
        plan.clear();
        addScenario(Scenario.STATIC);
        addScenario(Scenario.MOTION);
    }

    private void addScenario(Scenario scenario) {
        add(scenario, RenderOptimizationMode.BASELINE_CURRENT, true, "anchor_0");
        add(scenario, RenderOptimizationMode.V1_CACHE_ONLY, false, "v1");
        add(scenario, RenderOptimizationMode.BASELINE_CURRENT, true, "anchor_1");
        add(scenario, RenderOptimizationMode.V2_RECON_ONLY, false, "v2");
        add(scenario, RenderOptimizationMode.V3_SURFACE_ONLY, false, "v3");
        add(scenario, RenderOptimizationMode.BASELINE_CURRENT, true, "anchor_2");
        add(scenario, RenderOptimizationMode.V1_V2_RAW, false, "v1_v2");
        add(scenario, RenderOptimizationMode.V1_V3_RAW, false, "v1_v3");
        add(scenario, RenderOptimizationMode.BASELINE_CURRENT, true, "anchor_3");
        add(scenario, RenderOptimizationMode.V2_V3_RAW, false, "v2_v3");
        add(scenario, RenderOptimizationMode.V1_V2_V3_RAW, false, "v1_v2_v3");
        add(scenario, RenderOptimizationMode.BASELINE_CURRENT, true, "anchor_4");
    }

    private void add(Scenario scenario, RenderOptimizationMode mode,
            boolean baselineAnchor, String suffix) {
        plan.add(new Step(scenario.name().toLowerCase(Locale.US) + "_" + suffix,
            scenario, mode, baselineAnchor));
    }

    public void start(String requestedSessionId, RenderOptimizationMode requestedRestoreMode) {
        configurePlan();
        startConfigured(requestedSessionId, requestedRestoreMode, false);
    }

    /** Three-capture Clear-Skies discriminator; no V3, motion matrix or Governor. */
    public void startShortV1V2Proof(
            String requestedSessionId, RenderOptimizationMode requestedRestoreMode) {
        plan.clear();
        add(Scenario.STATIC, RenderOptimizationMode.BASELINE_CURRENT, true, "baseline_095");
        add(Scenario.STATIC, RenderOptimizationMode.V2_RECON_ONLY, false, "v2_072");
        add(Scenario.STATIC, RenderOptimizationMode.V1_V2_RAW, false, "v1_v2_072");
        startConfigured(requestedSessionId, requestedRestoreMode, true);
    }

    /** Restores only a validated COMPLETE prefix; the next step remains the first missing one. */
    public void resumeShortV1V2Proof(String requestedSessionId,
            RenderOptimizationMode requestedRestoreMode,
            List<String> completedRawCaptures) {
        startShortV1V2Proof(requestedSessionId, requestedRestoreMode);
        if (completedRawCaptures == null) return;
        for (String rawCapture : completedRawCaptures) {
            if (!active) {
                throw new IllegalArgumentException("short_proof_recovery_too_many_captures");
            }
            recordCurrentCapture(rawCapture);
            if (!"PASS".equals(lastCaptureValidation())) {
                throw new IllegalArgumentException(
                    "short_proof_recovery_" + lastCaptureValidation().toLowerCase(Locale.US));
            }
        }
        if (active) status = "resumed_at_" + currentStep().id;
    }

    private void startConfigured(String requestedSessionId,
            RenderOptimizationMode requestedRestoreMode, boolean shortProof) {
        captures.clear();
        stepIndex = 0;
        shortV1V2Proof = shortProof;
        sessionId = safe(requestedSessionId);
        restoreMode = requestedRestoreMode == null
            ? RenderOptimizationMode.BASELINE_CURRENT : requestedRestoreMode;
        status = "running";
        active = true;
        modeRestored = false;
        rendererRestored = false;
        timeRestored = false;
        cameraRestored = false;
    }

    public void cancel(String reason) {
        active = false;
        status = "cancelled_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public boolean hasResult() { return !captures.isEmpty(); }
    public int completedCaptures() { return captures.size(); }
    public int maximumCaptures() { return plan.size(); }
    public RenderOptimizationMode restoreMode() { return restoreMode; }
    public String lastCaptureValidation() {
        return captures.isEmpty() ? "NOT_CAPTURED"
            : captures.get(captures.size() - 1).validation;
    }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < plan.size()
            ? plan.get(stepIndex) : null;
    }

    public boolean recordCurrentCapture(String rawJson) {
        Step step = currentStep();
        if (step == null) throw new IllegalStateException("render_matrix_step_missing");
        Capture capture = new Capture();
        capture.step = step;
        capture.json = validJsonObject(rawJson) ? rawJson.trim() : "{}";
        capture.validation = validate(capture.json, step);
        captures.add(capture);
        stepIndex++;
        if (stepIndex >= plan.size()) {
            active = false;
            status = "complete_pending_restore";
            return true;
        }
        return false;
    }

    public void markRestoreResult(boolean requestedModeRestored,
            boolean fixedRendererRestored, boolean fixedTimeRestored,
            boolean deterministicCameraRestored) {
        modeRestored = requestedModeRestored;
        rendererRestored = fixedRendererRestored;
        timeRestored = fixedTimeRestored;
        cameraRestored = deterministicCameraRestored;
        if (status.startsWith("complete")) {
            status = modeRestored && rendererRestored && timeRestored && cameraRestored
                ? "complete_restored" : "complete_restore_failed";
        }
    }

    public String progressText() {
        Step step = currentStep();
        return step == null
            ? status + " · " + captures.size() + "/" + plan.size()
            : (stepIndex + 1) + "/" + plan.size() + " · " + step.id;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(1024 * 1024);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", status).append(',');
        field(out, "restoreMode", restoreMode.name()).append(',');
        out.append("\"nonPersistent\":false,")
            .append("\"rawCombinedNotGovernor\":true,")
            .append("\"shortV1V2Proof\":").append(shortV1V2Proof).append(',')
            .append("\"v2TestScale\":0.72,")
            .append("\"testWeather\":\"")
            .append(shortV1V2Proof ? "Clear_Skies" : "UNCHANGED_SESSION_STATE")
            .append("\",")
            .append("\"maximumCaptures\":").append(plan.size()).append(',')
            .append("\"completedCaptures\":").append(captures.size()).append(',')
            .append("\"modeRestored\":").append(modeRestored).append(',')
            .append("\"rendererRestored\":").append(rendererRestored).append(',')
            .append("\"timeRestored\":").append(timeRestored).append(',')
            .append("\"cameraRestored\":").append(cameraRestored).append(',')
            .append("\"captures\":[");
        for (int index = 0; index < captures.size(); index++) {
            if (index > 0) out.append(',');
            Capture capture = captures.get(index);
            String gpu = object(capture.json, "filamentGpuProfile");
            String timing = object(capture.json, "timingsMs");
            String callback = object(timing, "callback");
            String resolution = object(capture.json, "renderResolution");
            String scale = object(resolution, "actualScaleX");
            String width = object(resolution, "internalWidth");
            String height = object(resolution, "internalHeight");
            String truth = object(capture.json, "renderMatrixTruth");
            double gpuP50 = number(gpu, "filamentFrameP50Ms");
            double colorP50 = number(gpu, "mainColorP50Ms");
            double baselineGpuP50 = baselineMetric(index, true);
            double baselineColorP50 = baselineMetric(index, false);
            out.append('{');
            field(out, "stepId", capture.step.id).append(',');
            field(out, "scenario", capture.step.scenario.name()).append(',');
            field(out, "mode", capture.step.mode.name()).append(',');
            out.append("\"baselineAnchor\":").append(capture.step.baselineAnchor).append(',');
            field(out, "validation", capture.validation).append(',');
            out.append("\"gpuFrameP50Ms\":")
                .append(jsonNumber(gpuP50)).append(',')
                .append("\"gpuFrameP95Ms\":")
                .append(jsonNumber(number(gpu, "filamentFrameP95Ms"))).append(',')
                .append("\"mainColorP50Ms\":")
                .append(jsonNumber(colorP50)).append(',')
                .append("\"mainColorP95Ms\":")
                .append(jsonNumber(number(gpu, "mainColorP95Ms"))).append(',')
                .append("\"presentedFps\":")
                .append(jsonNumber(number(capture.json, "presentedFps"))).append(',')
                .append("\"cpuCallbackP50Ms\":")
                .append(jsonNumber(number(callback, "p50"))).append(',')
                .append("\"cpuCallbackP95Ms\":")
                .append(jsonNumber(number(callback, "p95"))).append(',')
                .append("\"effectiveScale\":")
                .append(jsonNumber(number(scale, "p50"))).append(',')
                .append("\"internalWidth\":")
                .append(jsonNumber(number(width, "p50"))).append(',')
                .append("\"internalHeight\":")
                .append(jsonNumber(number(height, "p50"))).append(',')
                .append("\"baselineGpuP50Ms\":")
                .append(jsonNumber(baselineGpuP50)).append(',')
                .append("\"gpuDeltaPercent\":")
                .append(jsonNumber(deltaPercent(gpuP50, baselineGpuP50))).append(',')
                .append("\"baselineMainColorP50Ms\":")
                .append(jsonNumber(baselineColorP50)).append(',')
                .append("\"mainColorDeltaPercent\":")
                .append(jsonNumber(deltaPercent(colorP50, baselineColorP50))).append(',')
                .append("\"runtimeTruth\":").append(validJsonObject(truth) ? truth : "{}")
                .append(',').append("\"oneTap\":").append(capture.json).append('}');
        }
        return out.append("]}").toString();
    }

    public String toRussianSummary() {
        StringBuilder out = new StringBuilder(16384);
        out.append("SOLUM V1/V2/V3 — FULL STATIC/MOTION MATRIX\n")
            .append("Status: ").append(status).append('\n')
            .append("Captures: ").append(captures.size()).append('/')
            .append(plan.size()).append('\n')
            .append("Raw V1+V2+V3 is not Hybrid/Governor.\n\n")
            .append("MODE | SCENARIO | GPU p50/p95 | GPU delta | COLOR p50/p95 | COLOR delta | FPS | CPU p50/p95 | SCALE | V1 reuse\n");
        for (int index = 0; index < captures.size(); index++) {
            Capture capture = captures.get(index);
            String gpu = object(capture.json, "filamentGpuProfile");
            String callback = object(object(capture.json, "timingsMs"), "callback");
            String scale = object(object(capture.json, "renderResolution"), "actualScaleX");
            String truth = object(capture.json, "renderMatrixTruth");
            out.append(capture.step.mode.label).append(" | ")
                .append(capture.step.scenario.name()).append(" | ")
                .append(display(number(gpu, "filamentFrameP50Ms"))).append('/')
                .append(display(number(gpu, "filamentFrameP95Ms"))).append(" | ")
                .append(displayPercent(deltaPercent(
                    number(gpu, "filamentFrameP50Ms"), baselineMetric(index, true))))
                .append(" | ")
                .append(display(number(gpu, "mainColorP50Ms"))).append('/')
                .append(display(number(gpu, "mainColorP95Ms"))).append(" | ")
                .append(displayPercent(deltaPercent(
                    number(gpu, "mainColorP50Ms"), baselineMetric(index, false))))
                .append(" | ")
                .append(display(number(capture.json, "presentedFps"))).append(" | ")
                .append(display(number(callback, "p50"))).append('/')
                .append(display(number(callback, "p95"))).append(" | ")
                .append(display(number(scale, "p50"))).append(" | ")
                .append(display(number(truth, "v1ReusePercent"))).append("% | ")
                .append(capture.validation).append('\n');
        }
        out.append("\nVisual quality: PENDING_DEVICE\n")
            .append("Numeric best STATIC: ").append(numericBest(Scenario.STATIC)).append('\n')
            .append("Numeric best MOTION: ").append(numericBest(Scenario.MOTION)).append('\n')
            .append("Final winner is intentionally not selected until device visual review.\n");
        return out.toString();
    }

    /** Average of nearest before/after anchors suppresses monotonic thermal drift. */
    private double baselineMetric(int captureIndex, boolean gpuMetric) {
        if (captureIndex < 0 || captureIndex >= captures.size()) return Double.NaN;
        Capture target = captures.get(captureIndex);
        if (target.step.baselineAnchor) {
            return captureMetric(target, gpuMetric);
        }
        double before = Double.NaN;
        double after = Double.NaN;
        for (int index = captureIndex - 1; index >= 0; index--) {
            Capture candidate = captures.get(index);
            if (candidate.step.scenario != target.step.scenario) break;
            if (candidate.step.baselineAnchor) {
                before = captureMetric(candidate, gpuMetric);
                break;
            }
        }
        for (int index = captureIndex + 1; index < captures.size(); index++) {
            Capture candidate = captures.get(index);
            if (candidate.step.scenario != target.step.scenario) break;
            if (candidate.step.baselineAnchor) {
                after = captureMetric(candidate, gpuMetric);
                break;
            }
        }
        if (Double.isFinite(before) && Double.isFinite(after)) {
            return (before + after) * 0.5;
        }
        return Double.isFinite(before) ? before : after;
    }

    private static double captureMetric(Capture capture, boolean gpuMetric) {
        String gpu = object(capture == null ? "{}" : capture.json,
            "filamentGpuProfile");
        return number(gpu, gpuMetric ? "filamentFrameP50Ms" : "mainColorP50Ms");
    }

    private String numericBest(Scenario scenario) {
        Capture best = null;
        double bestGpu = Double.POSITIVE_INFINITY;
        for (Capture capture : captures) {
            if (capture.step.scenario != scenario || capture.step.baselineAnchor
                    || !"PASS".equals(capture.validation)) continue;
            double gpu = captureMetric(capture, true);
            if (Double.isFinite(gpu) && gpu < bestGpu) {
                best = capture;
                bestGpu = gpu;
            }
        }
        return best == null ? "N/A"
            : best.step.mode.label + " GPU=" + display(bestGpu)
                + " ms (visual PENDING_DEVICE)";
    }

    private static double deltaPercent(double value, double baseline) {
        return Double.isFinite(value) && Double.isFinite(baseline) && baseline > 0.0
            ? (value - baseline) * 100.0 / baseline : Double.NaN;
    }

    private static String validate(String json, Step step) {
        if (!validJsonObject(json)) return "FAIL_ONE_TAP_MISSING";
        if (!string(json, "status").startsWith("complete")) {
            return "FAIL_ONE_TAP_INCOMPLETE";
        }
        String start = object(json, "startContext");
        String end = object(json, "endContext");
        if (!step.mode.name().equals(string(start, "renderOptimizationRequestedMode"))
                || !step.mode.name().equals(string(end,
                    "renderOptimizationRequestedMode"))) {
            return "FAIL_REQUESTED_MODE_MISMATCH";
        }
        if (!step.isMotion() && !bool(json, "contextMatches", false)) {
            return "FAIL_STATIC_CONTEXT_CHANGED";
        }
        if (step.mode == RenderOptimizationMode.BASELINE_CURRENT
                && (bool(start, "renderOptimizationOutputChanged", true)
                    || bool(end, "renderOptimizationOutputChanged", true)
                    || !bool(start, "renderOptimizationBaselineRestored", false)
                    || !bool(end, "renderOptimizationBaselineRestored", false))) {
            return "FAIL_BASELINE_NOT_RESTORED";
        }
        if (number(json, "presentedFps") <= 0.0) return "FAIL_NO_PRESENTED_FRAMES";
        String truth = object(json, "renderMatrixTruth");
        if (!step.mode.name().equals(string(truth, "selectedMode"))) {
            return "FAIL_RUNTIME_TRUTH_MODE_MISMATCH";
        }
        if (step.mode.usesV2()) {
            if (!bool(truth, "effectiveV2", false)) {
                return "FAIL_V2_NOT_EFFECTIVE";
            }
            double minScale = number(truth, "effectiveScaleMin");
            double maxScale = number(truth, "effectiveScaleMax");
            if (!Double.isFinite(minScale) || !Double.isFinite(maxScale)
                    || Math.abs(minScale - 0.72) > 0.0001
                    || Math.abs(maxScale - 0.72) > 0.0001) {
                return "FAIL_V2_SCALE_NOT_072";
            }
            if (!bool(truth, "sgsrActual", false)) {
                return "FAIL_V2_SGSR_NOT_ACTIVE";
            }
        }
        return "PASS";
    }

    private static boolean validJsonObject(String value) {
        if (value == null) return false;
        String text = value.trim();
        return text.length() >= 2 && text.charAt(0) == '{'
            && text.charAt(text.length() - 1) == '}';
    }

    private static String object(String json, String key) {
        int keyIndex = json == null ? -1 : json.indexOf("\"" + key + "\"");
        if (keyIndex < 0) return "{}";
        int start = json.indexOf('{', keyIndex);
        if (start < 0) return "{}";
        int depth = 0;
        boolean quoted = false;
        boolean escaped = false;
        for (int index = start; index < json.length(); index++) {
            char value = json.charAt(index);
            if (quoted) {
                if (escaped) escaped = false;
                else if (value == '\\') escaped = true;
                else if (value == '"') quoted = false;
                continue;
            }
            if (value == '"') quoted = true;
            else if (value == '{') depth++;
            else if (value == '}' && --depth == 0) return json.substring(start, index + 1);
        }
        return "{}";
    }

    private static String string(String json, String key) {
        int keyIndex = json == null ? -1 : json.indexOf("\"" + key + "\"");
        if (keyIndex < 0) return "";
        int colon = json.indexOf(':', keyIndex);
        int start = colon < 0 ? -1 : json.indexOf('"', colon + 1);
        if (start < 0) return "";
        StringBuilder out = new StringBuilder();
        boolean escaped = false;
        for (int index = start + 1; index < json.length(); index++) {
            char value = json.charAt(index);
            if (escaped) { escaped = false; out.append(value); }
            else if (value == '\\') escaped = true;
            else if (value == '"') return out.toString();
            else out.append(value);
        }
        return "";
    }

    private static boolean bool(String json, String key, boolean fallback) {
        int keyIndex = json == null ? -1 : json.indexOf("\"" + key + "\"");
        if (keyIndex < 0) return fallback;
        int colon = json.indexOf(':', keyIndex);
        if (colon < 0) return fallback;
        int start = colon + 1;
        while (start < json.length() && Character.isWhitespace(json.charAt(start))) start++;
        if (json.startsWith("true", start)) return true;
        if (json.startsWith("false", start)) return false;
        return fallback;
    }

    private static double number(String json, String key) {
        int keyIndex = json == null ? -1 : json.indexOf("\"" + key + "\"");
        if (keyIndex < 0) return Double.NaN;
        int colon = json.indexOf(':', keyIndex);
        if (colon < 0) return Double.NaN;
        int start = colon + 1;
        while (start < json.length() && Character.isWhitespace(json.charAt(start))) start++;
        int end = start;
        while (end < json.length()) {
            char value = json.charAt(end);
            if (!(value == '-' || value == '+' || value == '.' || value == 'e'
                    || value == 'E' || Character.isDigit(value))) break;
            end++;
        }
        try { return Double.parseDouble(json.substring(start, end)); }
        catch (RuntimeException ignored) { return Double.NaN; }
    }

    private static StringBuilder field(StringBuilder out, String key, String value) {
        return out.append('"').append(escape(key)).append("\":\"")
            .append(escape(safe(value))).append('"');
    }

    private static String jsonNumber(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String display(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.3f", value) : "N/A";
    }

    private static String displayPercent(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%+.2f%%", value) : "N/A";
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unknown" : value.trim();
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t");
    }
}
