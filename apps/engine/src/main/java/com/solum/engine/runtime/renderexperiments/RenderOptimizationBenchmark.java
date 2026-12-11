package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Data-only plan for the one-button V1/V2/V3 device matrix.
 *
 * <p>Every output-changing candidate is measured inside a baseline/candidate/baseline bracket.
 * Three brackets are scheduled when the first candidate capture proves a real output change. If
 * the controller reports an output-neutral fallback, later duplicate brackets are skipped and the
 * exact fallback remains visible in the report. Runtime ownership and state changes stay in the
 * Activity.</p>
 */
public final class RenderOptimizationBenchmark {
    public static final String SCHEMA = "solum.render_v123_benchmark/v1";
    public static final int REQUESTED_REPEATS = 3;

    public static final class Step {
        public final String id;
        public final String candidateId;
        public final int repeat;
        public final String role;
        public final RenderOptimizationMode mode;

        Step(
                String id,
                String candidateId,
                int repeat,
                String role,
                RenderOptimizationMode mode) {
            this.id = id;
            this.candidateId = candidateId;
            this.repeat = repeat;
            this.role = role;
            this.mode = mode;
        }
    }

    private static final class Capture {
        Step step;
        String oneTapJson;
        String validation;
        boolean outputChanged;
    }

    private static final class CandidateState {
        final RenderOptimizationMode mode;
        final RenderOptimizationMode baselineMode;
        boolean firstVariantSeen;
        boolean outputChanged;
        int skippedSteps;
        String actualMode = "NOT_CAPTURED";
        String fallbackReason = "not_captured";
        String validation = "NOT_CAPTURED";

        CandidateState(
                RenderOptimizationMode mode,
                RenderOptimizationMode baselineMode) {
            this.mode = mode;
            this.baselineMode = baselineMode;
        }
    }

    private final List<Step> plan = new ArrayList<>();
    private final List<Capture> captures = new ArrayList<>();
    private final List<CandidateState> candidates = new ArrayList<>();
    private int stepIndex;
    private String sessionId = "not_started";
    private String status = "not_started";
    private boolean active;
    private RenderOptimizationMode restoreMode = RenderOptimizationMode.BASELINE_CURRENT;
    private boolean modeRestored;
    private boolean benchmarkStateRestored;
    private boolean timeRestored;
    private String suiteId = "full_v123";
    private int requestedRepeats = REQUESTED_REPEATS;

    public RenderOptimizationBenchmark() {
        configureFullSuite();
    }

    private void configureFullSuite() {
        plan.clear();
        candidates.clear();
        suiteId = "full_v123";
        requestedRepeats = REQUESTED_REPEATS;
        addCandidate(RenderOptimizationMode.SINGLE_TAAU_ONLY);
        addCandidate(RenderOptimizationMode.V1_CACHE_ONLY);
        addCandidate(RenderOptimizationMode.V2_RECON_ONLY);
        addCandidate(RenderOptimizationMode.V3_SURFACE_ONLY);
        addCandidate(RenderOptimizationMode.HYBRID_BALANCED);
        addCandidate(RenderOptimizationMode.HYBRID_STRETCH);
    }

    private void addCandidate(RenderOptimizationMode candidate) {
        addCandidate(candidate, RenderOptimizationMode.BASELINE_CURRENT);
    }

    private void addCandidate(
            RenderOptimizationMode candidate,
            RenderOptimizationMode baselineMode) {
        candidates.add(new CandidateState(candidate, baselineMode));
        String candidateId = candidate.name().toLowerCase(Locale.US);
        for (int repeat = 1; repeat <= requestedRepeats; repeat++) {
            plan.add(new Step(
                candidateId + "_r" + repeat + "_baseline_before",
                candidateId, repeat, "baseline_before",
                baselineMode));
            plan.add(new Step(
                candidateId + "_r" + repeat + "_candidate",
                candidateId, repeat, "candidate", candidate));
            plan.add(new Step(
                candidateId + "_r" + repeat + "_baseline_after",
                candidateId, repeat, "baseline_after",
                baselineMode));
        }
    }

    public void start(String requestedSessionId, RenderOptimizationMode requestedRestoreMode) {
        configureFullSuite();
        startConfigured(requestedSessionId, requestedRestoreMode);
    }

    /** One short fixed-context discriminator: Baseline -> candidate -> Baseline. */
    public void startSingleCandidate(
            String requestedSessionId,
            RenderOptimizationMode requestedRestoreMode,
            RenderOptimizationMode candidate) {
        startSingleCandidate(
            requestedSessionId, requestedRestoreMode,
            RenderOptimizationMode.BASELINE_CURRENT, candidate);
    }

    /** Short discriminator with an explicit production baseline, e.g. V2 -> V2+V3 -> V2. */
    public void startSingleCandidate(
            String requestedSessionId,
            RenderOptimizationMode requestedRestoreMode,
            RenderOptimizationMode baselineMode,
            RenderOptimizationMode candidate) {
        if (candidate == null || candidate.isOutputNeutralByContract()) {
            throw new IllegalArgumentException("render_candidate_must_change_output");
        }
        if (baselineMode == null || baselineMode == candidate) {
            throw new IllegalArgumentException("render_baseline_must_be_distinct");
        }
        plan.clear();
        candidates.clear();
        suiteId = "short_" + candidate.name().toLowerCase(Locale.US);
        requestedRepeats = 1;
        addCandidate(candidate, baselineMode);
        startConfigured(requestedSessionId, requestedRestoreMode);
    }

    private void startConfigured(
            String requestedSessionId,
            RenderOptimizationMode requestedRestoreMode) {
        captures.clear();
        stepIndex = 0;
        sessionId = safe(requestedSessionId);
        restoreMode = requestedRestoreMode == null
            ? RenderOptimizationMode.BASELINE_CURRENT : requestedRestoreMode;
        status = "running";
        active = true;
        modeRestored = false;
        benchmarkStateRestored = false;
        timeRestored = false;
        for (CandidateState candidate : candidates) {
            candidate.firstVariantSeen = false;
            candidate.outputChanged = false;
            candidate.skippedSteps = 0;
            candidate.actualMode = "NOT_CAPTURED";
            candidate.fallbackReason = "not_captured";
            candidate.validation = "NOT_CAPTURED";
        }
    }

    public void cancel(String reason) {
        active = false;
        status = "cancelled_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public boolean hasResult() { return !captures.isEmpty(); }
    public int completedCaptures() { return captures.size(); }
    public int maximumCaptures() { return plan.size(); }
    public int scheduledPosition() { return Math.min(stepIndex + 1, plan.size()); }
    public RenderOptimizationMode restoreMode() { return restoreMode; }
    public String lastCaptureValidation() {
        return captures.isEmpty()
            ? "NOT_CAPTURED" : captures.get(captures.size() - 1).validation;
    }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < plan.size()
            ? plan.get(stepIndex) : null;
    }

    /** Records one complete one-tap capture and returns true when all candidates are finished. */
    public boolean recordCurrentCapture(String rawJson) {
        Step step = currentStep();
        if (step == null) {
            throw new IllegalStateException("render_v123_benchmark_step_missing");
        }
        Capture capture = new Capture();
        capture.step = step;
        capture.oneTapJson = validJsonObject(rawJson) ? rawJson.trim() : "{}";
        capture.validation = validate(capture.oneTapJson, step);
        capture.outputChanged = contextBoolean(
            capture.oneTapJson, "renderOptimizationOutputChanged", false);
        captures.add(capture);

        CandidateState candidate = candidate(step.candidateId);
        if (candidate != null && "candidate".equals(step.role)
                && step.repeat == 1) {
            candidate.firstVariantSeen = true;
            candidate.outputChanged = capture.outputChanged;
            String context = object(capture.oneTapJson, "startContext");
            candidate.actualMode = safe(string(
                context, "renderOptimizationActualMode"));
            candidate.fallbackReason = safe(string(
                context, "renderOptimizationFallbackReason"));
            candidate.validation = capture.validation;
        }

        stepIndex++;
        if (candidate != null && "baseline_after".equals(step.role)
                && step.repeat == 1 && candidate.firstVariantSeen
                && !candidate.outputChanged) {
            while (stepIndex < plan.size()
                    && step.candidateId.equals(plan.get(stepIndex).candidateId)) {
                candidate.skippedSteps++;
                stepIndex++;
            }
        }
        if (stepIndex >= plan.size()) {
            active = false;
            status = "complete_pending_restore";
            return true;
        }
        return false;
    }

    public void markRestoreResult(
            boolean requestedModeRestored,
            boolean fixedBenchmarkRestored,
            boolean fixedTimeRestored) {
        modeRestored = requestedModeRestored;
        benchmarkStateRestored = fixedBenchmarkRestored;
        timeRestored = fixedTimeRestored;
        if (status.startsWith("complete")) {
            status = modeRestored && benchmarkStateRestored && timeRestored
                ? "complete_restored" : "complete_restore_failed";
        }
    }

    public String progressText() {
        Step step = currentStep();
        if (step == null) {
        return suiteId + ": " + status + " · " + captures.size() + " captures";
        }
        return suiteId + " " + scheduledPosition() + "/" + plan.size()
            + " · " + step.id;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(512 * 1024);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "suiteId", suiteId).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", status).append(',');
        field(out, "restoreMode", restoreMode.name()).append(',');
        out.append("\"nonPersistent\":true,")
            .append("\"requestedRepeats\":").append(requestedRepeats).append(',')
            .append("\"maximumCaptures\":").append(plan.size()).append(',')
            .append("\"completedCaptures\":").append(captures.size()).append(',')
            .append("\"modeRestored\":").append(modeRestored).append(',')
            .append("\"benchmarkStateRestored\":")
                .append(benchmarkStateRestored).append(',')
            .append("\"timeRestored\":").append(timeRestored).append(',')
            .append("\"candidates\":[");
        for (int index = 0; index < candidates.size(); index++) {
            if (index > 0) out.append(',');
            CandidateState candidate = candidates.get(index);
            out.append('{');
            field(out, "mode", candidate.mode.name()).append(',');
            field(out, "baselineMode", candidate.baselineMode.name()).append(',');
            out.append("\"firstVariantSeen\":")
                .append(candidate.firstVariantSeen).append(',')
                .append("\"outputChanged\":")
                .append(candidate.outputChanged).append(',')
                .append("\"skippedDuplicateSteps\":")
                .append(candidate.skippedSteps).append(',');
            field(out, "actualMode", candidate.actualMode).append(',');
            field(out, "fallbackReason", candidate.fallbackReason).append(',');
            field(out, "validation", candidate.validation).append(',');
            field(out, "executionClass", candidate.firstVariantSeen
                ? (candidate.outputChanged
                    ? (requestedRepeats == REQUESTED_REPEATS
                        ? "THREE_BRACKET_REPEATS_REQUIRED"
                        : "ONE_BRACKET_SHORT_DISCRIMINATOR")
                    : "OUTPUT_NEUTRAL_OR_FALLBACK_SINGLE_BRACKET")
                : "NOT_CAPTURED");
            out.append('}');
        }
        out.append("],\"captures\":[");
        for (int index = 0; index < captures.size(); index++) {
            if (index > 0) out.append(',');
            Capture capture = captures.get(index);
            out.append('{');
            field(out, "stepId", capture.step.id).append(',');
            field(out, "candidateId", capture.step.candidateId).append(',');
            out.append("\"repeat\":").append(capture.step.repeat).append(',');
            field(out, "role", capture.step.role).append(',');
            field(out, "requestedMode", capture.step.mode.name()).append(',');
            field(out, "validation", capture.validation).append(',');
            String gpuProfile = object(
                capture.oneTapJson, "filamentGpuProfile");
            out.append("\"valid\":")
                .append("PASS".equals(capture.validation)).append(',')
                .append("\"outputChanged\":")
                .append(capture.outputChanged).append(',')
                .append("\"presentedFps\":")
                .append(jsonNumber(number(
                    capture.oneTapJson, "presentedFps"))).append(',')
                .append("\"gpuFrameP50Ms\":")
                .append(jsonNumber(number(
                    gpuProfile, "filamentFrameP50Ms"))).append(',')
                .append("\"gpuFrameP95Ms\":")
                .append(jsonNumber(number(
                    gpuProfile, "filamentFrameP95Ms"))).append(',')
                .append("\"gpuFrameP99Ms\":")
                .append(jsonNumber(number(
                    gpuProfile, "filamentFrameP99Ms"))).append(',')
                .append("\"mainColorP50Ms\":")
                .append(jsonNumber(number(
                    gpuProfile, "mainColorP50Ms"))).append(',')
                .append("\"mainColorP95Ms\":")
                .append(jsonNumber(number(
                    gpuProfile, "mainColorP95Ms"))).append(',')
                .append("\"oneTap\":").append(capture.oneTapJson)
                .append('}');
        }
        out.append("]}");
        return out.toString();
    }

    public String toRussianSummary() {
        StringBuilder out = new StringBuilder(4096);
        out.append("SOLUM RENDER V123 — АВТОМАТИЧЕСКИЙ СРАВНИТЕЛЬНЫЙ ЗАМЕР\n")
            .append("Набор: ").append(suiteId).append("\n\n")
            .append("Статус: ").append(status).append('\n')
            .append("Сделано capture: ").append(captures.size())
            .append(" из максимум ").append(plan.size()).append('\n')
            .append("Исходный режим восстановлен: ").append(modeRestored).append('\n')
            .append("Камера/разрешение/HUD восстановлены: ")
                .append(benchmarkStateRestored).append('\n')
            .append("Время восстановлено: ").append(timeRestored).append("\n\nРежимы:\n");
        for (CandidateState candidate : candidates) {
            out.append("- Запрошено: ").append(candidate.mode.name()).append('\n');
            if (!candidate.firstVariantSeen) {
                out.append("  Фактически: не измерен\n")
                    .append("  Статус: NOT_CAPTURED\n")
                    .append("  Причина: замер не дошёл до режима\n");
            } else if (!candidate.outputChanged) {
                boolean fallback = !"none".equals(candidate.fallbackReason)
                    && !"unknown".equals(candidate.fallbackReason);
                out.append("  Фактически: ").append(candidate.actualMode).append('\n')
                    .append("  Статус: ")
                    .append(fallback ? "FALLBACK" : "OUTPUT_NEUTRAL")
                    .append("; один A/B/A bracket, без пустых повторов\n")
                    .append("  Проверка: ").append(candidate.validation).append('\n')
                    .append("  Причина: ")
                    .append(fallback
                        ? fallbackExplanationRu(candidate.fallbackReason)
                        : "режим не изменил изображение; это не ошибка")
                    .append('\n');
            } else {
                out.append("  Фактически: ").append(candidate.actualMode).append('\n')
                    .append("  Статус: ACTIVE; реально меняет рендер, выполнены три A/B/A повтора\n")
                    .append("  Проверка: ").append(candidate.validation).append('\n')
                    .append("  Причина fallback: нет\n");
            }
        }
        out.append("\nРезультат не является визуальной приёмкой. ")
            .append("GPU/FPS принимаются только из валидных capture и текущего APK.\n");
        return out.toString();
    }

    private static String fallbackExplanationRu(String reason) {
        String exact = safe(reason);
        if (exact.contains("filament_render_controller_not_ready")) {
            return "владелец Filament View ещё не готов (" + exact + ")";
        }
        if (exact.contains("taa_not_enabled")) {
            return "TAA выключен текущим профилем качества (" + exact + ")";
        }
        if (exact.contains("solum_engine_load_failed")) {
            return "не загрузился локальный native-мост SOLUM (" + exact + ")";
        }
        if (exact.contains("pinned_r6_abi_unavailable")
                || exact.contains("symbols_missing")) {
            return "APK содержит несовместимый Filament R6 или отсутствуют нужные native-символы ("
                + exact + ")";
        }
        if (exact.contains("native_readback")
                || exact.contains("native_apply_failed")) {
            return "native-значение не применилось или не подтвердилось чтением (" + exact + ")";
        }
        if (exact.contains("frame_history_clear_failed")) {
            return "не удалось безопасно очистить историю TAA при смене масштаба (" + exact + ")";
        }
        if (exact.contains("fork_required")) {
            return "для режима ещё нет честного native-пути в текущем Filament; baseline сохранён ("
                + exact + ")";
        }
        return exact;
    }

    private CandidateState candidate(String id) {
        for (CandidateState candidate : candidates) {
            if (candidate.mode.name().toLowerCase(Locale.US).equals(id)) {
                return candidate;
            }
        }
        return null;
    }

    private static String validate(String json, Step step) {
        if (!validJsonObject(json)) return "FAIL_ONE_TAP_MISSING";
        if (!string(json, "status").startsWith("complete")) {
            return "FAIL_ONE_TAP_INCOMPLETE";
        }
        if (!bool(json, "contextMatches", false)) {
            return "FAIL_CONTEXT_CHANGED_INSIDE_CAPTURE";
        }
        String start = object(json, "startContext");
        String end = object(json, "endContext");
        if (!step.mode.name().equals(
                string(start, "renderOptimizationRequestedMode"))
                || !step.mode.name().equals(
                    string(end, "renderOptimizationRequestedMode"))) {
            return "FAIL_REQUESTED_MODE_MISMATCH";
        }
        if (RenderOptimizationMode.BASELINE_CURRENT == step.mode
                && (bool(start, "renderOptimizationOutputChanged", true)
                    || bool(end, "renderOptimizationOutputChanged", true)
                    || !bool(start, "renderOptimizationBaselineRestored", false)
                    || !bool(end, "renderOptimizationBaselineRestored", false)
                    || !RenderOptimizationMode.BASELINE_CURRENT.name().equals(
                        string(start, "renderOptimizationActualMode"))
                    || !RenderOptimizationMode.BASELINE_CURRENT.name().equals(
                        string(end, "renderOptimizationActualMode")))) {
            return "FAIL_BASELINE_NOT_RESTORED";
        }
        if (RenderOptimizationMode.SINGLE_TAAU_ONLY == step.mode) {
            boolean changed = bool(start,
                "renderOptimizationOutputChanged", false);
            if (changed != bool(end,
                    "renderOptimizationOutputChanged", false)) {
                return "FAIL_SINGLE_TAAU_STATE_CHANGED_INSIDE_CAPTURE";
            }
            String expectedActual = changed
                ? RenderOptimizationMode.SINGLE_TAAU_ONLY.name()
                : RenderOptimizationMode.BASELINE_CURRENT.name();
            if (!expectedActual.equals(string(start,
                    "renderOptimizationActualMode"))
                    || !expectedActual.equals(string(end,
                        "renderOptimizationActualMode"))) {
                return "FAIL_SINGLE_TAAU_ACTUAL_ROUTE_MISMATCH";
            }
            if (!changed && ("none".equals(string(start,
                    "renderOptimizationFallbackReason"))
                    || "none".equals(string(end,
                        "renderOptimizationFallbackReason")))) {
                return "FAIL_SINGLE_TAAU_FALLBACK_REASON_MISSING";
            }
        }
        if (step.mode != RenderOptimizationMode.BASELINE_CURRENT
                && step.mode != RenderOptimizationMode.OBSERVE_ONLY
                && step.mode != RenderOptimizationMode.FULL_TRUTH_ROLLBACK) {
            boolean changed = bool(start,
                "renderOptimizationOutputChanged", false);
            if (changed != bool(end,
                    "renderOptimizationOutputChanged", false)) {
                return "FAIL_CANDIDATE_STATE_CHANGED_INSIDE_CAPTURE";
            }
            String expectedActual = changed
                ? step.mode.name() : RenderOptimizationMode.BASELINE_CURRENT.name();
            if (!expectedActual.equals(string(start,
                    "renderOptimizationActualMode"))
                    || !expectedActual.equals(string(end,
                        "renderOptimizationActualMode"))) {
                return "FAIL_CANDIDATE_ACTUAL_ROUTE_MISMATCH";
            }
            if (!changed && ("none".equals(string(start,
                    "renderOptimizationFallbackReason"))
                    || "none".equals(string(end,
                        "renderOptimizationFallbackReason")))) {
                return "FAIL_CANDIDATE_FALLBACK_REASON_MISSING";
            }
        }
        if (number(json, "presentedFps") <= 0.0) return "FAIL_NO_PRESENTED_FRAMES";
        return "PASS";
    }

    private static boolean contextBoolean(String json, String key, boolean fallback) {
        return bool(object(json, "startContext"), key, fallback)
            || bool(object(json, "endContext"), key, fallback);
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
            else if (value == '}' && --depth == 0) {
                return json.substring(start, index + 1);
            }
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
            if (escaped) {
                escaped = false;
                out.append(value);
            } else if (value == '\\') {
                escaped = true;
            } else if (value == '"') {
                return out.toString();
            } else {
                out.append(value);
            }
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
        try {
            return Double.parseDouble(json.substring(start, end));
        } catch (RuntimeException ignored) {
            return Double.NaN;
        }
    }

    private static StringBuilder field(StringBuilder out, String key, String value) {
        return out.append('"').append(escape(key)).append("\":\"")
            .append(escape(safe(value))).append('"');
    }

    private static String jsonNumber(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "unknown";
        return value.trim();
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\")
            .replace("\"", "\\\"")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t");
    }
}
