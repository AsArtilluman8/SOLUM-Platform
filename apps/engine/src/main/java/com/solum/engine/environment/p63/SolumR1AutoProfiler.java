package com.solum.engine.environment.p63;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Data-only R1 automatic device profiler.
 *
 * <p>The Activity owns stage/time/isolation commands. This class owns only the deterministic
 * test matrix, warmup/stability gate, repeated samples and the exportable evidence. It never
 * changes persistent UDS controls or renderer state.</p>
 */
public final class SolumR1AutoProfiler {
    public static final String SCHEMA = "solum_r1_auto_profile/v1";
    public static final int REPEATS_PER_PROBE = 3;
    public static final int WARMUP_WINDOWS = 2;
    public static final int STABLE_WINDOWS = 3;
    public static final int MAX_MEASUREMENT_WINDOWS = 10;
    public static final float MAX_RELATIVE_FPS_SPREAD = 0.10f;
    public static final float MIN_ABSOLUTE_FPS_SPREAD = 1.0f;
    public static final float MAX_BACKPRESSURE_SPREAD = 0.10f;

    public enum Period {
        DAY("day", false),
        NIGHT("night", true);

        public final String id;
        public final boolean night;

        Period(String id, boolean night) {
            this.id = id;
            this.night = night;
        }
    }

    public static final class Step {
        public final String probeId;
        public final String changedOwner;
        public final Period period;
        public final String role;
        public final int repeat;
        public final SolumEnvironmentIsolationMode mode;
        public final boolean singleOwnerEligible;

        Step(
                String probeId,
                String changedOwner,
                Period period,
                String role,
                int repeat,
                SolumEnvironmentIsolationMode mode,
                boolean singleOwnerEligible) {
            this.probeId = probeId;
            this.changedOwner = changedOwner;
            this.period = period;
            this.role = role;
            this.repeat = repeat;
            this.mode = mode;
            this.singleOwnerEligible = singleOwnerEligible;
        }
    }

    public static final class Window {
        public long sequence;
        public String requestedMode;
        public String actualMode;
        public String actualPassSet;
        public String stageHashStatus;
        public String stageKind;
        public int stageRenderableCount;
        public String settingsHash;
        public String cameraHash;
        public String primarySource;
        public String measurementConfidence;
        public String cloudCompositeStatus;
        public float time;
        public float presentedFps;
        public float backpressure;
        public float callbackP50Ms;
        public float callbackP95Ms;
        public float callbackWorstMs;
        public float cpuSubmitMs;
        public float diagnosticsOverheadMs;
        public float nightFilter;
        public float auroraCurrentIntensity;
        public int acceptedFrames;
        public int rejectedFrames;
        public boolean timingDisagreement;
    }

    public static final class Outcome {
        public final boolean sampleCaptured;
        public final boolean finished;
        public final boolean valid;
        public final String reason;

        private Outcome(
                boolean sampleCaptured, boolean finished, boolean valid, String reason) {
            this.sampleCaptured = sampleCaptured;
            this.finished = finished;
            this.valid = valid;
            this.reason = reason;
        }

        static Outcome waiting(String reason) {
            return new Outcome(false, false, false, reason);
        }

        static Outcome captured(boolean finished, boolean valid, String reason) {
            return new Outcome(true, finished, valid, reason);
        }
    }

    private static final class Capture {
        Step step;
        boolean stable;
        boolean validForAttribution;
        String invalidReason;
        int warmupWindows;
        int measurementWindows;
        float durationSec;
        float presentedFpsMean;
        float presentedFpsMin;
        float presentedFpsMax;
        float presentedFrameMsP50;
        float presentedFrameMsP95;
        float backpressureMean;
        Window last;
    }

    private final Step[] plan = buildPlan();
    private final List<Capture> captures = new ArrayList<>();
    private final List<Window> candidateWindows = new ArrayList<>();
    private int stepIndex;
    private int phaseWindowCount;
    private int measurementWindowCount;
    private long lastWindowSequence = -1L;
    private long phaseStartedNs;
    private String sessionId = "not_started";
    private String terminalStatus = "not_started";
    private boolean active;
    private boolean stepApplied;

    public void start(String requestedSessionId) {
        captures.clear();
        candidateWindows.clear();
        stepIndex = 0;
        phaseWindowCount = 0;
        measurementWindowCount = 0;
        lastWindowSequence = -1L;
        phaseStartedNs = 0L;
        sessionId = safe(requestedSessionId);
        terminalStatus = "running";
        active = true;
        stepApplied = false;
    }

    public void cancel(String reason) {
        active = false;
        stepApplied = false;
        terminalStatus = "cancelled_" + safe(reason);
    }

    public boolean isActive() {
        return active;
    }

    public boolean isFinished() {
        return !active && ("complete".equals(terminalStatus)
            || terminalStatus.startsWith("cancelled_"));
    }

    public Step currentStep() {
        return active && stepIndex >= 0 && stepIndex < plan.length
            ? plan[stepIndex] : null;
    }

    public int totalSteps() {
        return plan.length;
    }

    public int completedSteps() {
        return captures.size();
    }

    public String getSessionId() {
        return sessionId;
    }

    public void markStepApplied(long currentWindowSequence, long nowNs) {
        candidateWindows.clear();
        phaseWindowCount = 0;
        measurementWindowCount = 0;
        lastWindowSequence = currentWindowSequence;
        phaseStartedNs = nowNs;
        stepApplied = true;
    }

    public Outcome record(Window window, long nowNs) {
        if (!active) return Outcome.waiting("not_active");
        if (!stepApplied) return Outcome.waiting("step_not_applied");
        if (window == null || window.sequence <= lastWindowSequence) {
            return Outcome.waiting("waiting_for_next_presented_window");
        }
        lastWindowSequence = window.sequence;
        phaseWindowCount++;
        if (phaseWindowCount <= WARMUP_WINDOWS) {
            return Outcome.waiting(
                "warmup_" + phaseWindowCount + "_of_" + WARMUP_WINDOWS);
        }

        measurementWindowCount++;
        candidateWindows.add(window);
        while (candidateWindows.size() > STABLE_WINDOWS) candidateWindows.remove(0);

        boolean stable = candidateWindows.size() == STABLE_WINDOWS
            && isStable(candidateWindows);
        if (!stable && measurementWindowCount < MAX_MEASUREMENT_WINDOWS) {
            return Outcome.waiting(
                "stabilizing_" + measurementWindowCount + "_of_"
                    + MAX_MEASUREMENT_WINDOWS);
        }

        Capture capture = capture(stable, nowNs);
        captures.add(capture);
        stepIndex++;
        stepApplied = false;
        boolean finished = stepIndex >= plan.length;
        if (finished) {
            active = false;
            terminalStatus = "complete";
        }
        return Outcome.captured(
            finished,
            capture.validForAttribution,
            capture.validForAttribution ? "stable_valid_capture" : capture.invalidReason);
    }

    public String progressText() {
        if (!active) {
            return "R1 Auto: " + terminalStatus + " · samples " + captures.size()
                + "/" + plan.length;
        }
        Step step = currentStep();
        if (step == null) return "R1 Auto: invalid_plan_state";
        return "R1 Auto " + (stepIndex + 1) + "/" + plan.length
            + " · " + step.period.id + " · " + step.probeId
            + " · " + step.role + " #" + step.repeat
            + " · warmup " + Math.min(phaseWindowCount, WARMUP_WINDOWS)
            + "/" + WARMUP_WINDOWS
            + " · stable windows " + Math.min(candidateWindows.size(), STABLE_WINDOWS)
            + "/" + STABLE_WINDOWS;
    }

    public String toRussianSummary() {
        StringBuilder out = new StringBuilder(4096);
        out.append("SOLUM R1 AUTO PROFILE\n\n")
            .append("Статус: ").append(terminalStatus).append('\n')
            .append("Сессия: ").append(sessionId).append('\n')
            .append("Снято повторов: ").append(captures.size())
            .append('/').append(plan.length).append('\n')
            .append("Политика: ").append(WARMUP_WINDOWS)
            .append(" окна прогрева + ").append(STABLE_WINDOWS)
            .append(" стабильных секундных окна, максимум ")
            .append(MAX_MEASUREMENT_WINDOWS).append(" окон.\n\n");
        appendProbeSummaries(out, true);
        out.append("\nВажно:\n")
            .append("- primary FPS — только принятые ModelViewer/Filament кадры;\n")
            .append("- день и ночь не сравниваются между собой;\n")
            .append("- нелинейные deltas разных owners не складываются;\n")
            .append("- format/quality лечение разрешено только отдельным before/after A/B.\n");
        return out.toString();
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(32768);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", terminalStatus).append(',');
        out.append("\"policy\":{")
            .append("\"warmupWindows\":").append(WARMUP_WINDOWS).append(',')
            .append("\"stableWindows\":").append(STABLE_WINDOWS).append(',')
            .append("\"maxMeasurementWindows\":").append(MAX_MEASUREMENT_WINDOWS).append(',')
            .append("\"maxRelativeFpsSpread\":").append(number(MAX_RELATIVE_FPS_SPREAD)).append(',')
            .append("\"minAbsoluteFpsSpread\":").append(number(MIN_ABSOLUTE_FPS_SPREAD)).append(',')
            .append("\"maxBackpressureSpread\":").append(number(MAX_BACKPRESSURE_SPREAD))
            .append("},\"captures\":[");
        for (int i = 0; i < captures.size(); i++) {
            if (i > 0) out.append(',');
            appendCaptureJson(out, captures.get(i));
        }
        out.append("],\"probeSummaries\":[");
        boolean comma = false;
        for (String probeId : probeIds()) {
            if (comma) out.append(',');
            appendProbeSummaryJson(out, probeId);
            comma = true;
        }
        out.append("]}");
        return out.toString();
    }

    private Capture capture(boolean stable, long nowNs) {
        Capture capture = new Capture();
        capture.step = currentStep();
        capture.stable = stable;
        capture.warmupWindows = Math.min(phaseWindowCount, WARMUP_WINDOWS);
        capture.measurementWindows = measurementWindowCount;
        capture.durationSec = phaseStartedNs <= 0L ? 0.0f
            : Math.max(0.0f, (nowNs - phaseStartedNs) / 1_000_000_000.0f);
        capture.last = candidateWindows.isEmpty()
            ? new Window() : candidateWindows.get(candidateWindows.size() - 1);

        float sumFps = 0.0f;
        float minFps = Float.POSITIVE_INFINITY;
        float maxFps = 0.0f;
        float sumBackpressure = 0.0f;
        float[] frameMs = new float[candidateWindows.size()];
        boolean exactContext = !candidateWindows.isEmpty();
        String settings = null;
        String camera = null;
        for (int i = 0; i < candidateWindows.size(); i++) {
            Window window = candidateWindows.get(i);
            float fps = Math.max(0.0f, window.presentedFps);
            sumFps += fps;
            minFps = Math.min(minFps, fps);
            maxFps = Math.max(maxFps, fps);
            sumBackpressure += Math.max(0.0f, window.backpressure);
            frameMs[i] = fps > 0.0f ? 1000.0f / fps : Float.POSITIVE_INFINITY;
            boolean first = i == 0;
            if (first) {
                settings = safe(window.settingsHash);
                camera = safe(window.cameraHash);
            }
            exactContext &= safe(window.requestedMode).equals(safe(window.actualMode))
                && capture.step.mode.actualPassSet().equals(safe(window.actualPassSet))
                && "VERIFIED".equals(window.stageHashStatus)
                && "R1_LEAN_17".equals(window.stageKind)
                && window.stageRenderableCount == SolumDiagnosticDoctor.TARGET_STAGE_RENDERABLES
                && safe(settings).equals(safe(window.settingsHash))
                && safe(camera).equals(safe(window.cameraHash))
                && "vsync_window_modelViewer_render_beginFrame_result".equals(
                    safe(window.primarySource))
                && (capture.step.period.night
                    ? window.nightFilter >= 0.90f
                    : window.nightFilter <= 0.10f)
                && (!"night_aurora".equals(capture.step.probeId)
                    || !"baseline".equals(capture.step.role)
                    || window.auroraCurrentIntensity > 0.0f)
                && fps > 0.0f;
        }
        java.util.Arrays.sort(frameMs);
        int count = Math.max(1, candidateWindows.size());
        capture.presentedFpsMean = sumFps / count;
        capture.presentedFpsMin = Float.isFinite(minFps) ? minFps : 0.0f;
        capture.presentedFpsMax = maxFps;
        capture.presentedFrameMsP50 = percentile(frameMs, 0.50f);
        capture.presentedFrameMsP95 = percentile(frameMs, 0.95f);
        capture.backpressureMean = sumBackpressure / count;
        capture.validForAttribution = stable && exactContext
            && capture.step.singleOwnerEligible;
        if (!stable) capture.invalidReason = "stability_timeout";
        else if (!exactContext) capture.invalidReason = "fingerprint_or_actual_state_mismatch";
        else if (!capture.step.singleOwnerEligible) {
            capture.invalidReason = "multi_owner_baseline_not_attribution_eligible";
        } else capture.invalidReason = "none";
        return capture;
    }

    private static boolean isStable(List<Window> windows) {
        float sumFps = 0.0f;
        float minFps = Float.POSITIVE_INFINITY;
        float maxFps = 0.0f;
        float minBackpressure = Float.POSITIVE_INFINITY;
        float maxBackpressure = 0.0f;
        for (Window window : windows) {
            float fps = Math.max(0.0f, window.presentedFps);
            sumFps += fps;
            minFps = Math.min(minFps, fps);
            maxFps = Math.max(maxFps, fps);
            float pressure = Math.max(0.0f, Math.min(1.0f, window.backpressure));
            minBackpressure = Math.min(minBackpressure, pressure);
            maxBackpressure = Math.max(maxBackpressure, pressure);
        }
        float mean = sumFps / Math.max(1, windows.size());
        float allowedSpread = Math.max(
            MIN_ABSOLUTE_FPS_SPREAD, mean * MAX_RELATIVE_FPS_SPREAD);
        return mean > 0.0f
            && maxFps - minFps <= allowedSpread
            && maxBackpressure - minBackpressure <= MAX_BACKPRESSURE_SPREAD;
    }

    private void appendProbeSummaries(StringBuilder out, boolean russian) {
        out.append(russian ? "Результаты A/B:\n" : "Probe summaries:\n");
        for (String probeId : probeIds()) {
            ProbeAggregate baseline = aggregate(probeId, "baseline");
            ProbeAggregate variant = aggregate(probeId, "variant");
            boolean matchingFingerprints = matchingFingerprints(baseline, variant);
            out.append("- ").append(probeId)
                .append(": valid ").append(baseline.validCount).append('/')
                .append(REPEATS_PER_PROBE).append(" vs ")
                .append(variant.validCount).append('/').append(REPEATS_PER_PROBE);
            if (baseline.validCount == REPEATS_PER_PROBE
                    && variant.validCount == REPEATS_PER_PROBE
                    && matchingFingerprints) {
                float savedMs = baseline.meanFrameMs() - variant.meanFrameMs();
                out.append(", baseline ").append(one(baseline.meanFps()))
                    .append(" FPS, variant ").append(one(variant.meanFps()))
                    .append(" FPS, saved ").append(one(savedMs)).append(" ms");
            } else {
                out.append(", attribution UNKNOWN");
                if (!matchingFingerprints) out.append(" (fingerprint mismatch)");
            }
            out.append('\n');
        }
    }

    private void appendProbeSummaryJson(StringBuilder out, String probeId) {
        ProbeAggregate baseline = aggregate(probeId, "baseline");
        ProbeAggregate variant = aggregate(probeId, "variant");
        boolean valid = baseline.validCount == REPEATS_PER_PROBE
            && variant.validCount == REPEATS_PER_PROBE
            && matchingFingerprints(baseline, variant);
        out.append('{');
        field(out, "probeId", probeId).append(',');
        out.append("\"baselineValidCount\":").append(baseline.validCount).append(',')
            .append("\"variantValidCount\":").append(variant.validCount).append(',')
            .append("\"repeatTarget\":").append(REPEATS_PER_PROBE).append(',')
            .append("\"fingerprintsMatch\":")
                .append(matchingFingerprints(baseline, variant)).append(',')
            .append("\"baselinePresentedFps\":").append(number(baseline.meanFps())).append(',')
            .append("\"variantPresentedFps\":").append(number(variant.meanFps())).append(',')
            .append("\"baselinePresentedFrameMs\":").append(number(baseline.meanFrameMs())).append(',')
            .append("\"variantPresentedFrameMs\":").append(number(variant.meanFrameMs())).append(',');
        if (valid) {
            out.append("\"savedFrameMs\":")
                .append(number(baseline.meanFrameMs() - variant.meanFrameMs())).append(',');
        } else {
            out.append("\"savedFrameMs\":null,");
        }
        out.append("\"validForAttribution\":").append(valid);
        out.append('}');
    }

    private void appendCaptureJson(StringBuilder out, Capture capture) {
        Window last = capture.last == null ? new Window() : capture.last;
        out.append('{');
        field(out, "probeId", capture.step.probeId).append(',');
        field(out, "changedOwner", capture.step.changedOwner).append(',');
        field(out, "period", capture.step.period.id).append(',');
        field(out, "role", capture.step.role).append(',');
        out.append("\"repeat\":").append(capture.step.repeat).append(',');
        field(out, "requestedMode", capture.step.mode.id).append(',');
        field(out, "actualMode", last.actualMode).append(',');
        field(out, "actualPassSet", last.actualPassSet).append(',');
        out.append("\"stable\":").append(capture.stable).append(',')
            .append("\"validForAttribution\":").append(capture.validForAttribution).append(',');
        field(out, "invalidReason", capture.invalidReason).append(',');
        out.append("\"warmupWindows\":").append(capture.warmupWindows).append(',')
            .append("\"measurementWindows\":").append(capture.measurementWindows).append(',')
            .append("\"durationSec\":").append(number(capture.durationSec)).append(',')
            .append("\"time\":").append(number(last.time)).append(',')
            .append("\"presentedFpsMean\":").append(number(capture.presentedFpsMean)).append(',')
            .append("\"presentedFpsMin\":").append(number(capture.presentedFpsMin)).append(',')
            .append("\"presentedFpsMax\":").append(number(capture.presentedFpsMax)).append(',')
            .append("\"presentedFrameMsP50\":").append(number(capture.presentedFrameMsP50)).append(',')
            .append("\"presentedFrameMsP95\":").append(number(capture.presentedFrameMsP95)).append(',')
            .append("\"backpressureMean\":").append(number(capture.backpressureMean)).append(',')
            .append("\"callbackP50Ms\":").append(number(last.callbackP50Ms)).append(',')
            .append("\"callbackP95Ms\":").append(number(last.callbackP95Ms)).append(',')
            .append("\"callbackWorstMs\":").append(number(last.callbackWorstMs)).append(',')
            .append("\"cpuSubmitMs\":").append(number(last.cpuSubmitMs)).append(',')
            .append("\"diagnosticsOverheadMs\":")
                .append(number(last.diagnosticsOverheadMs)).append(',')
            .append("\"acceptedFrames\":").append(last.acceptedFrames).append(',')
            .append("\"rejectedFrames\":").append(last.rejectedFrames).append(',')
            .append("\"backpressure\":").append(number(last.backpressure)).append(',')
            .append("\"nightFilter\":").append(number(last.nightFilter)).append(',')
            .append("\"auroraCurrentIntensity\":")
                .append(number(last.auroraCurrentIntensity)).append(',')
            .append("\"timingDisagreement\":").append(last.timingDisagreement).append(',');
        field(out, "primarySource", last.primarySource).append(',');
        field(out, "measurementConfidence", last.measurementConfidence).append(',');
        field(out, "stageHashStatus", last.stageHashStatus).append(',');
        field(out, "stageKind", last.stageKind).append(',');
        out.append("\"stageRenderableCount\":").append(last.stageRenderableCount).append(',');
        field(out, "settingsHash", last.settingsHash).append(',');
        field(out, "cameraHash", last.cameraHash).append(',');
        field(out, "cloudCompositeStatus", last.cloudCompositeStatus);
        out.append('}');
    }

    private static Step[] buildPlan() {
        List<Step> steps = new ArrayList<>();
        addAlternatingProbe(
            steps, "day_clouds", "CloudLightingCompositeRenderer", Period.DAY,
            SolumEnvironmentIsolationMode.CLOUDS_OFF, true);
        addAlternatingProbe(
            steps, "day_sun_visual", "SunVisualFamily", Period.DAY,
            SolumEnvironmentIsolationMode.SUN_FAMILY_OFF, true);
        addAlternatingProbe(
            steps, "day_post_fx", "EnvironmentPostFxRenderer", Period.DAY,
            SolumEnvironmentIsolationMode.POST_FX_OFF, true);
        addAlternatingProbe(
            steps, "day_stage_baseline", "EnvironmentCompositeFamily", Period.DAY,
            SolumEnvironmentIsolationMode.STAGE_BASELINE, false);
        addAlternatingProbe(
            steps, "night_moon", "MoonRenderer", Period.NIGHT,
            SolumEnvironmentIsolationMode.MOON_OFF, true);
        addAlternatingProbe(
            steps, "night_stars", "StarsRenderer", Period.NIGHT,
            SolumEnvironmentIsolationMode.STARS_OFF, true);
        addAlternatingProbe(
            steps, "night_aurora", "AuroraRenderer", Period.NIGHT,
            SolumEnvironmentIsolationMode.AURORA_OFF, true);
        return steps.toArray(new Step[0]);
    }

    private static void addAlternatingProbe(
            List<Step> steps,
            String probeId,
            String changedOwner,
            Period period,
            SolumEnvironmentIsolationMode variant,
            boolean eligible) {
        for (int repeat = 1; repeat <= REPEATS_PER_PROBE; repeat++) {
            steps.add(new Step(
                probeId, changedOwner, period, "baseline", repeat,
                SolumEnvironmentIsolationMode.ACCEPTED_COMBINED, eligible));
            steps.add(new Step(
                probeId, changedOwner, period, "variant", repeat, variant, eligible));
        }
    }

    private static String[] probeIds() {
        return new String[] {
            "day_clouds",
            "day_sun_visual",
            "day_post_fx",
            "day_stage_baseline",
            "night_moon",
            "night_stars",
            "night_aurora",
        };
    }

    private ProbeAggregate aggregate(String probeId, String role) {
        ProbeAggregate aggregate = new ProbeAggregate();
        for (Capture capture : captures) {
            if (!probeId.equals(capture.step.probeId)
                    || !role.equals(capture.step.role)
                    || !capture.validForAttribution) continue;
            aggregate.validCount++;
            aggregate.fpsSum += capture.presentedFpsMean;
            aggregate.frameMsSum += capture.presentedFrameMsP50;
            String settingsHash = safe(capture.last.settingsHash);
            String cameraHash = safe(capture.last.cameraHash);
            if (aggregate.validCount == 1) {
                aggregate.settingsHash = settingsHash;
                aggregate.cameraHash = cameraHash;
            } else {
                aggregate.fingerprintsConsistent &=
                    aggregate.settingsHash.equals(settingsHash)
                        && aggregate.cameraHash.equals(cameraHash);
            }
        }
        return aggregate;
    }

    private static boolean matchingFingerprints(
            ProbeAggregate baseline, ProbeAggregate variant) {
        return baseline.fingerprintsConsistent
            && variant.fingerprintsConsistent
            && baseline.validCount > 0
            && variant.validCount > 0
            && baseline.settingsHash.equals(variant.settingsHash)
            && baseline.cameraHash.equals(variant.cameraHash);
    }

    private static final class ProbeAggregate {
        int validCount;
        float fpsSum;
        float frameMsSum;
        String settingsHash = "UNKNOWN";
        String cameraHash = "UNKNOWN";
        boolean fingerprintsConsistent = true;

        float meanFps() {
            return validCount <= 0 ? 0.0f : fpsSum / validCount;
        }

        float meanFrameMs() {
            return validCount <= 0 ? 0.0f : frameMsSum / validCount;
        }
    }

    private static float percentile(float[] sorted, float fraction) {
        if (sorted == null || sorted.length == 0) return 0.0f;
        int index = Math.min(sorted.length - 1,
            Math.max(0, (int)Math.ceil(sorted.length * fraction) - 1));
        float value = sorted[index];
        return Float.isFinite(value) ? value : 0.0f;
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        string(out, name);
        out.append(':');
        string(out, safe(value));
        return out;
    }

    private static void string(StringBuilder out, String value) {
        out.append('"');
        String safe = safe(value);
        for (int i = 0; i < safe.length(); i++) {
            char c = safe.charAt(i);
            if (c == '"' || c == '\\') out.append('\\').append(c);
            else if (c == '\n') out.append("\\n");
            else if (c == '\r') out.append("\\r");
            else if (c == '\t') out.append("\\t");
            else out.append(c);
        }
        out.append('"');
    }

    private static String number(float value) {
        if (!Float.isFinite(value)) return "null";
        return String.format(Locale.US, "%.5f", value);
    }

    private static String one(float value) {
        return String.format(Locale.US, "%.1f", value);
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN" : value;
    }
}
