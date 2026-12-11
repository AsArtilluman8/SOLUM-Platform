package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/** Pure-Java authority for PERF V3 identity, preflight validity and visual feedback. */
public final class PerfV3MeasurementContract {
    public static final String SCHEMA = "solum.perf_v3_measurement_contract/v1";
    public static final long SETTLE_NANOS = 10_000_000_000L;
    public static final long MIN_MEASURE_NANOS = 30_000_000_000L;
    public static final long MAX_MEASURE_NANOS = 90_000_000_000L;
    public static final int MIN_PRESENTED_FRAMES = 180;
    public static final int MAX_PRIMARY_THERMAL_STATUS = 1;

    public enum Mode { MEASURE, VISUAL_QA }
    public enum VariantRole { REFERENCE_A0, CANDIDATE_B, REFERENCE_A1 }
    public enum VisualRating { OK, BETTER, SAME, WORSE, BUG }
    public enum VisualTag {
        GHOST, SHIMMER, POP, CRACKS, BLUR, WRONG_COLOR,
        DELAYED, MISSING, LATENCY, OTHER
    }

    public static final class Preflight {
        public String patchId = "PERF-V3-G0";
        public String technologyId = "G0";
        public String candidateId = "MEASUREMENT_INTEGRITY";
        public String route = "STATIC";
        public int repeat = 1;
        public String buildId = "UNKNOWN";
        public String apkSha256 = "UNKNOWN";
        public String scene = "UNKNOWN";
        public String settingsHash = "UNKNOWN";
        public String cameraHash = "UNKNOWN";
        public String quality = "UNKNOWN";
        public float requestedRenderScale = Float.NaN;
        public float actualRenderScale = Float.NaN;
        public int thermalStatus = -1;
        public boolean charging;
        public boolean lowMemory;
        public boolean contextValid;
        public long settleNanos = SETTLE_NANOS;
        public long minimumMeasureNanos = MIN_MEASURE_NANOS;
        public long maximumMeasureNanos = MAX_MEASURE_NANOS;
        public int minimumPresentedFrames = MIN_PRESENTED_FRAMES;
        public boolean videoCaptureRequested;
        public boolean screenshotDuringMeasureRequested;
    }

    public static final class Step {
        public final String id;
        public final VariantRole role;
        public final String variant;

        private Step(String id, VariantRole role, String variant) {
            this.id = id;
            this.role = role;
            this.variant = variant;
        }
    }

    public static final class Feedback {
        public final VisualRating rating;
        public final List<VisualTag> tags;
        public final String comment;

        public Feedback(VisualRating rating, List<VisualTag> tags, String comment) {
            if (rating == null) throw new IllegalArgumentException("visual_rating_missing");
            this.rating = rating;
            this.tags = tags == null ? Collections.emptyList()
                : Collections.unmodifiableList(new ArrayList<>(tags));
            this.comment = safe(comment);
        }
    }

    private final Preflight preflight;
    private final Mode mode;
    private final String testId;
    private final String uuid;
    private final List<Step> plan;
    private final String validation;
    private boolean measurementFinished;
    private String measurementOutcome = "NOT_RUN";
    private boolean runtimeRestored;
    private String completionEvidence = "NOT_RUN";
    private Feedback feedback;

    public PerfV3MeasurementContract(Preflight preflight, Mode mode) {
        if (preflight == null || mode == null) {
            throw new IllegalArgumentException("preflight_or_mode_missing");
        }
        this.preflight = copy(preflight);
        this.mode = mode;
        this.uuid = UUID.randomUUID().toString();
        this.testId = buildTestId(this.preflight);
        this.plan = Collections.unmodifiableList(buildPlan(this.preflight));
        this.validation = validate(this.preflight, mode);
    }

    public String testId() { return testId; }
    public String uuid() { return uuid; }
    public Mode mode() { return mode; }
    public String validation() { return validation; }
    public boolean canStart() { return "PASS".equals(validation); }
    public List<Step> plan() { return plan; }
    public boolean measurementFinished() { return measurementFinished; }
    public String measurementOutcome() { return measurementOutcome; }

    /** Records outcome only after the measured window and atomic restore have ended. */
    public void markMeasurementFinished(String outcome, boolean restored, String evidence) {
        if (mode != Mode.MEASURE) {
            throw new IllegalStateException("measurement_outcome_requires_measure_mode");
        }
        measurementFinished = true;
        measurementOutcome = safe(outcome);
        runtimeRestored = restored;
        completionEvidence = safe(evidence);
    }

    public void recordFeedback(Feedback value) {
        if (mode != Mode.VISUAL_QA && !measurementFinished) {
            throw new IllegalStateException("feedback_requires_finished_measurement");
        }
        feedback = value;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(8192);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "testId", testId).append(',');
        field(out, "uuid", uuid).append(',');
        field(out, "mode", mode.name()).append(',');
        field(out, "validation", validation).append(',');
        out.append("\"noVideo\":true,")
            .append("\"noIoDuringMeasuredWindow\":true,")
            .append("\"measurementResult\":{")
            .append("\"finished\":").append(measurementFinished).append(',');
        field(out, "outcome", measurementOutcome).append(',')
            .append("\"runtimeRestored\":").append(runtimeRestored).append(',');
        field(out, "evidence", completionEvidence).append("},")
            .append("\"identity\":{");
        field(out, "patchId", preflight.patchId).append(',');
        field(out, "technologyId", preflight.technologyId).append(',');
        field(out, "candidateId", preflight.candidateId).append(',');
        field(out, "buildId", preflight.buildId).append(',');
        field(out, "apkSha256", preflight.apkSha256).append(',');
        field(out, "scene", preflight.scene).append(',');
        field(out, "route", preflight.route).append(',');
        field(out, "settingsHash", preflight.settingsHash).append(',');
        field(out, "cameraHash", preflight.cameraHash).append(',');
        field(out, "quality", preflight.quality).append(',');
        out.append("\"repeat\":").append(preflight.repeat).append(',')
            .append("\"requestedRenderScale\":")
            .append(number(preflight.requestedRenderScale)).append(',')
            .append("\"actualRenderScale\":")
            .append(number(preflight.actualRenderScale)).append(',')
            .append("\"thermalStatus\":").append(preflight.thermalStatus).append(',')
            .append("\"charging\":").append(preflight.charging).append(',')
            .append("\"lowMemory\":").append(preflight.lowMemory).append(',')
            .append("\"contextValid\":").append(preflight.contextValid)
            .append("},\"window\":{")
            .append("\"settleSeconds\":")
            .append(number(preflight.settleNanos / 1_000_000_000.0)).append(',')
            .append("\"minimumMeasureSeconds\":")
            .append(number(preflight.minimumMeasureNanos / 1_000_000_000.0))
            .append(',').append("\"maximumMeasureSeconds\":")
            .append(number(preflight.maximumMeasureNanos / 1_000_000_000.0))
            .append(',').append("\"minimumPresentedFrames\":")
            .append(preflight.minimumPresentedFrames).append("},\"plan\":[");
        for (int index = 0; index < plan.size(); index++) {
            if (index > 0) out.append(',');
            Step step = plan.get(index);
            out.append('{');
            field(out, "id", step.id).append(',');
            field(out, "role", step.role.name()).append(',');
            field(out, "variant", step.variant);
            out.append('}');
        }
        out.append("],\"feedback\":");
        if (feedback == null) {
            out.append("null");
        } else {
            out.append('{');
            field(out, "rating", feedback.rating.name()).append(',');
            out.append("\"tags\":[");
            for (int index = 0; index < feedback.tags.size(); index++) {
                if (index > 0) out.append(',');
                out.append('\"').append(feedback.tags.get(index).name()).append('\"');
            }
            out.append("],");
            field(out, "comment", feedback.comment);
            out.append('}');
        }
        return out.append('}').toString();
    }

    private static String validate(Preflight value, Mode mode) {
        if (value.videoCaptureRequested) return "FAIL_VIDEO_FORBIDDEN";
        if (mode == Mode.MEASURE && value.screenshotDuringMeasureRequested) {
            return "FAIL_SCREENSHOT_DURING_MEASURE_FORBIDDEN";
        }
        if (!value.contextValid) return "FAIL_CONTEXT_INVALID";
        if (value.lowMemory) return "FAIL_LOW_MEMORY";
        if (mode == Mode.MEASURE && value.charging) return "FAIL_CHARGER_CONNECTED";
        if (mode == Mode.MEASURE && value.thermalStatus > MAX_PRIMARY_THERMAL_STATUS) {
            return "FAIL_THERMAL_NOT_READY";
        }
        if (!known(value.buildId)) return "FAIL_BUILD_ID_UNKNOWN";
        if (!sha256(value.apkSha256)) return "FAIL_APK_SHA256_UNKNOWN";
        if (!known(value.scene) || !known(value.settingsHash)
                || !known(value.cameraHash)) return "FAIL_CONTEXT_IDENTITY_UNKNOWN";
        if (!Float.isFinite(value.requestedRenderScale)
                || !Float.isFinite(value.actualRenderScale)
                || value.requestedRenderScale <= 0.0f
                || value.actualRenderScale <= 0.0f) {
            return "FAIL_RENDER_SCALE_UNKNOWN";
        }
        if (mode == Mode.MEASURE
                && (value.settleNanos < SETTLE_NANOS
                    || value.minimumMeasureNanos < MIN_MEASURE_NANOS
                    || value.maximumMeasureNanos < value.minimumMeasureNanos
                    || value.maximumMeasureNanos > MAX_MEASURE_NANOS
                    || value.minimumPresentedFrames < MIN_PRESENTED_FRAMES)) {
            return "FAIL_MEASUREMENT_WINDOW_TOO_SMALL";
        }
        return "PASS";
    }

    private static List<Step> buildPlan(Preflight value) {
        List<Step> result = new ArrayList<>();
        String prefix = value.technologyId + "_" + value.route + "_R" + value.repeat;
        result.add(new Step(prefix + "_A0", VariantRole.REFERENCE_A0,
            "REFERENCE_CURRENT"));
        result.add(new Step(prefix + "_B", VariantRole.CANDIDATE_B,
            value.candidateId));
        result.add(new Step(prefix + "_A1", VariantRole.REFERENCE_A1,
            "REFERENCE_CURRENT"));
        return result;
    }

    private static String buildTestId(Preflight value) {
        return clean(value.patchId) + "-" + clean(value.technologyId) + "-"
            + clean(value.candidateId) + "-R" + Math.max(1, value.repeat) + "-"
            + clean(value.route);
    }

    private static Preflight copy(Preflight source) {
        Preflight out = new Preflight();
        out.patchId = source.patchId;
        out.technologyId = source.technologyId;
        out.candidateId = source.candidateId;
        out.route = source.route;
        out.repeat = source.repeat;
        out.buildId = source.buildId;
        out.apkSha256 = source.apkSha256;
        out.scene = source.scene;
        out.settingsHash = source.settingsHash;
        out.cameraHash = source.cameraHash;
        out.quality = source.quality;
        out.requestedRenderScale = source.requestedRenderScale;
        out.actualRenderScale = source.actualRenderScale;
        out.thermalStatus = source.thermalStatus;
        out.charging = source.charging;
        out.lowMemory = source.lowMemory;
        out.contextValid = source.contextValid;
        out.settleNanos = source.settleNanos;
        out.minimumMeasureNanos = source.minimumMeasureNanos;
        out.maximumMeasureNanos = source.maximumMeasureNanos;
        out.minimumPresentedFrames = source.minimumPresentedFrames;
        out.videoCaptureRequested = source.videoCaptureRequested;
        out.screenshotDuringMeasureRequested = source.screenshotDuringMeasureRequested;
        return out;
    }

    private static boolean known(String value) {
        String clean = safe(value);
        return !"UNKNOWN".equalsIgnoreCase(clean)
            && !"UNAVAILABLE".equalsIgnoreCase(clean)
            && !"NONE".equalsIgnoreCase(clean);
    }

    private static boolean sha256(String value) {
        return value != null && value.trim().matches("(?i)[0-9a-f]{64}");
    }

    private static String clean(String value) {
        return safe(value).toUpperCase(Locale.US)
            .replaceAll("[^A-Z0-9]+", "_").replaceAll("^_+|_+$", "");
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        return out.append('\"').append(escape(name)).append("\":\"")
            .append(escape(safe(value))).append('\"');
    }

    private static String number(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "UNKNOWN" : value.trim();
    }

    private static String escape(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }
}
