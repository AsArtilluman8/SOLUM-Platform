package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Data-only owner for one machine benchmark followed by bounded device visual reviews.
 * Runtime mutation, camera ownership and screenshots remain Activity responsibilities.
 */
public final class RenderOptimizationVisualBenchmark {
    public static final String SCHEMA =
        "solum.auto_optimization_human_visual_benchmark/v1";
    private static final double V3_MAX_ANCHOR_DRIFT_PERCENT = 10.0;

    public enum Phase {
        IDLE, FULL_MATRIX, V2_SCALE_SWEEP, HUMAN_REVIEW, V3_COST, COMPLETE, CANCELLED
    }

    public enum Rating { OK, ISSUES, FAIL }

    public enum V3Variant {
        FULL_CURRENT("V3_FULL_CURRENT", true, "captured_reference"),
        NO_IBL("V3_NO_IBL", false,
            "NOT_CHEAP_TO_ISOLATE_per_material_IBL_requires_renderer_or_material_interface_change"),
        NO_SHADOW_RECEIVE("V3_NO_SHADOW_RECEIVE", true, "captured_public_renderable_flag"),
        NO_NORMAL_RESPONSE("V3_NO_NORMAL_RESPONSE", false,
            "NOT_APPLICABLE_current_opaque_grass_has_no_normal_map_fetch"),
        NO_SPECULAR("V3_NO_SPECULAR", true, "captured_compile_time_lambert_variant"),
        NO_FOG("V3_NO_FOG", false,
            "NOT_CHEAP_TO_ISOLATE_fog_is_view_surface_pipeline_not_grass_material_flag");

        public final String id;
        public final boolean executable;
        public final String status;

        V3Variant(String id, boolean executable, String status) {
            this.id = id;
            this.executable = executable;
            this.status = status;
        }
    }

    public static final class V2Step {
        public final String id;
        public final float scale;
        public final boolean baselineAnchor;
        public final boolean reviewAfterCapture;

        V2Step(String id, float scale, boolean baselineAnchor,
                boolean reviewAfterCapture) {
            this.id = id;
            this.scale = scale;
            this.baselineAnchor = baselineAnchor;
            this.reviewAfterCapture = reviewAfterCapture;
        }

        public RenderOptimizationMode mode() {
            return scale >= 0.9499f
                ? RenderOptimizationMode.BASELINE_CURRENT
                : RenderOptimizationMode.V2_RECON_ONLY;
        }
    }

    public static final class V3Step {
        public final String id;
        public final V3Variant variant;
        public final boolean baselineAnchor;

        V3Step(String id, V3Variant variant, boolean baselineAnchor) {
            this.id = id;
            this.variant = variant;
            this.baselineAnchor = baselineAnchor;
        }
    }

    private static final class Capture {
        String id;
        String rawJson;
        String validation;
        float scale;
        boolean baselineAnchor;
        String variant;
    }

    private static final class Review {
        String candidateId;
        Rating rating;
        String comment;
        String timestamp;
        String runtimeTruth;
        String screenshotPath;
    }

    private final List<V2Step> v2Plan = new ArrayList<>();
    private final List<Capture> v2Captures = new ArrayList<>();
    private final List<V3Step> v3Plan = new ArrayList<>();
    private final List<Capture> v3Captures = new ArrayList<>();
    private final List<Review> reviews = new ArrayList<>();
    private Phase phase = Phase.IDLE;
    private String sessionId = "not_started";
    private String status = "not_started";
    private String fullMatrixJson = "{}";
    private String fullMatrixSummary = "";
    private int v2Index;
    private int v3Index;
    private String pendingReviewCandidate = "";
    private String pendingReviewTruth = "{}";
    private int skippedReviews;
    private double v1MaxReusePercent = Double.NaN;
    private String v1ReviewStatus = "not_evaluated";
    private boolean runtimeRestored;
    private boolean recoveryProofOnly;

    public RenderOptimizationVisualBenchmark() {
        configureV2Plan();
        configureV3Plan();
    }

    private void configureV2Plan() {
        v2Plan.clear();
        // Each candidate is bracketed by 0.95 references. Long human review happens only after
        // a finalized capture; the following reference therefore measures thermal drift.
        v2Plan.add(new V2Step("v2_reference_095", 0.95f, true, true));
        v2Plan.add(new V2Step("v2_scale_072", 0.72f, false, true));
        v2Plan.add(new V2Step("v2_anchor_after_072", 0.95f, true, false));
        v2Plan.add(new V2Step("v2_scale_058", 0.58f, false, true));
        v2Plan.add(new V2Step("v2_anchor_after_058", 0.95f, true, false));
        v2Plan.add(new V2Step("v2_scale_050", 0.50f, false, true));
        v2Plan.add(new V2Step("v2_anchor_after_050", 0.95f, true, false));
    }

    private void configureV3Plan() {
        v3Plan.clear();
        v3Plan.add(new V3Step("v3_reference_0", V3Variant.FULL_CURRENT, true));
        v3Plan.add(new V3Step("v3_no_shadow_receive",
            V3Variant.NO_SHADOW_RECEIVE, false));
        v3Plan.add(new V3Step("v3_reference_1", V3Variant.FULL_CURRENT, true));
        v3Plan.add(new V3Step("v3_no_specular", V3Variant.NO_SPECULAR, false));
        v3Plan.add(new V3Step("v3_reference_2", V3Variant.FULL_CURRENT, true));
    }

    /** Isolated A/B/A pairs; references are not shared across shadow and specular tests. */
    private void configureV3RecoveryPlan() {
        v3Plan.clear();
        v3Plan.add(new V3Step("v3_shadow_reference_a", V3Variant.FULL_CURRENT, true));
        v3Plan.add(new V3Step("v3_no_shadow_receive",
            V3Variant.NO_SHADOW_RECEIVE, false));
        v3Plan.add(new V3Step("v3_shadow_reference_b", V3Variant.FULL_CURRENT, true));
        v3Plan.add(new V3Step("v3_specular_reference_a", V3Variant.FULL_CURRENT, true));
        v3Plan.add(new V3Step("v3_no_specular", V3Variant.NO_SPECULAR, false));
        v3Plan.add(new V3Step("v3_specular_reference_b", V3Variant.FULL_CURRENT, true));
    }

    public void start(String requestedSessionId) {
        configureV2Plan();
        configureV3Plan();
        startConfigured(requestedSessionId, false);
    }

    /** Short Clear-Skies V1/V2 proof followed directly by clean Grass V3 A/B/A. */
    public void startRecoveryProof(String requestedSessionId) {
        configureV2Plan();
        configureV3RecoveryPlan();
        startConfigured(requestedSessionId, true);
    }

    /** Restores a completed short matrix and only the validated prefix of V3 captures. */
    public void resumeRecoveryProof(String requestedSessionId,
            String completedMatrixJson, String completedMatrixSummary,
            List<String> completedV3RawCaptures) {
        startRecoveryProof(requestedSessionId);
        completeFullMatrix(completedMatrixJson, completedMatrixSummary);
        if (completedV3RawCaptures == null) return;
        for (String rawCapture : completedV3RawCaptures) {
            if (phase != Phase.V3_COST) {
                throw new IllegalArgumentException("v3_recovery_too_many_captures");
            }
            recordV3Capture(rawCapture);
        }
        if (phase == Phase.V3_COST) status = "resumed_v3_at_" + currentV3Step().id;
    }

    private void startConfigured(String requestedSessionId, boolean recoveryOnly) {
        v2Captures.clear();
        v3Captures.clear();
        reviews.clear();
        v2Index = 0;
        v3Index = 0;
        pendingReviewCandidate = "";
        pendingReviewTruth = "{}";
        skippedReviews = 0;
        v1MaxReusePercent = Double.NaN;
        v1ReviewStatus = "not_evaluated";
        runtimeRestored = false;
        recoveryProofOnly = recoveryOnly;
        sessionId = safe(requestedSessionId);
        fullMatrixJson = "{}";
        fullMatrixSummary = "";
        phase = Phase.FULL_MATRIX;
        status = "running_full_matrix";
    }

    public void cancel(String reason) {
        phase = Phase.CANCELLED;
        status = "cancelled_" + safe(reason);
    }

    public boolean isActive() {
        return phase != Phase.IDLE && phase != Phase.COMPLETE
            && phase != Phase.CANCELLED;
    }

    public boolean isPerformanceCapturePhase() {
        return phase == Phase.V2_SCALE_SWEEP || phase == Phase.V3_COST;
    }

    public boolean isHumanReviewPhase() { return phase == Phase.HUMAN_REVIEW; }
    public Phase phase() { return phase; }
    public String status() { return status; }
    public String pendingReviewCandidate() { return pendingReviewCandidate; }
    public String pendingReviewTruth() { return pendingReviewTruth; }
    public int completedPerformanceCaptures() {
        return v2Captures.size() + v3Captures.size();
    }
    public int maximumPerformanceCaptures() {
        return (recoveryProofOnly ? 0 : v2Plan.size()) + v3Plan.size();
    }
    public int completedReviews() { return reviews.size(); }
    public int skippedReviews() { return skippedReviews; }

    public void completeFullMatrix(String json, String summary) {
        requirePhase(Phase.FULL_MATRIX);
        fullMatrixJson = validJsonObject(json) ? json.trim() : "{}";
        fullMatrixSummary = summary == null ? "" : summary;
        v1MaxReusePercent = maxNumber(fullMatrixJson, "v1ReusePercent");
        if (!Double.isFinite(v1MaxReusePercent) || v1MaxReusePercent <= 0.0) {
            v1ReviewStatus = "SKIPPED_no_real_reuse";
        } else {
            // Normal-dt unlocked review invalidates current conservative V1; showing it would
            // silently review fallback current shading instead of real reuse.
            v1ReviewStatus =
                "SKIPPED_reuse_not_valid_during_unlocked_normal_dt_review";
        }
        skippedReviews++;
        if (recoveryProofOnly) {
            phase = Phase.V3_COST;
            status = "running_v3_shadow_specular_aba";
        } else {
            phase = Phase.V2_SCALE_SWEEP;
            status = "running_v2_scale_sweep";
        }
    }

    public V2Step currentV2Step() {
        return phase == Phase.V2_SCALE_SWEEP && v2Index < v2Plan.size()
            ? v2Plan.get(v2Index) : null;
    }

    public void recordV2Capture(String rawJson) {
        V2Step step = currentV2Step();
        if (step == null) throw new IllegalStateException("v2_sweep_step_missing");
        Capture capture = new Capture();
        capture.id = step.id;
        capture.rawJson = validJsonObject(rawJson) ? rawJson.trim() : "{}";
        capture.scale = step.scale;
        capture.baselineAnchor = step.baselineAnchor;
        capture.variant = "V2_SCALE_" + scaleId(step.scale);
        capture.validation = validateCapture(capture.rawJson, step.mode(), step.scale);
        v2Captures.add(capture);
        v2Index++;
        if (!"PASS".equals(capture.validation)) {
            throw new IllegalStateException(
                "v2_capture_validation_" + capture.validation.toLowerCase(Locale.US));
        }
        if (step.reviewAfterCapture) {
            pendingReviewCandidate = "v2_" + scaleId(step.scale);
            pendingReviewTruth = object(capture.rawJson, "renderMatrixTruth");
            phase = Phase.HUMAN_REVIEW;
            status = "waiting_human_review_" + pendingReviewCandidate;
        } else {
            advanceAfterV2IfNeeded();
        }
    }

    public void recordReview(Rating rating, String comment, String timestamp,
            String runtimeTruth, String screenshotPath) {
        requirePhase(Phase.HUMAN_REVIEW);
        if (rating == null) throw new IllegalArgumentException("visual_rating_missing");
        Review review = new Review();
        review.candidateId = pendingReviewCandidate;
        review.rating = rating;
        review.comment = comment == null ? "" : comment.trim();
        review.timestamp = safe(timestamp);
        review.runtimeTruth = validJsonObject(runtimeTruth)
            ? runtimeTruth.trim() : pendingReviewTruth;
        review.screenshotPath = screenshotPath == null ? "" : screenshotPath;
        reviews.add(review);
        pendingReviewCandidate = "";
        pendingReviewTruth = "{}";
        phase = Phase.V2_SCALE_SWEEP;
        status = "review_saved_resuming_v2_sweep";
        advanceAfterV2IfNeeded();
    }

    public void skipPendingReview(String reason) {
        requirePhase(Phase.HUMAN_REVIEW);
        skippedReviews++;
        pendingReviewCandidate = "";
        pendingReviewTruth = "{}";
        phase = Phase.V2_SCALE_SWEEP;
        status = "review_skipped_" + safe(reason);
        advanceAfterV2IfNeeded();
    }

    private void advanceAfterV2IfNeeded() {
        if (v2Index < v2Plan.size()) return;
        phase = Phase.V3_COST;
        status = "running_v3_cost_discriminators";
    }

    public V3Step currentV3Step() {
        return phase == Phase.V3_COST && v3Index < v3Plan.size()
            ? v3Plan.get(v3Index) : null;
    }

    public void recordV3Capture(String rawJson) {
        V3Step step = currentV3Step();
        if (step == null) throw new IllegalStateException("v3_cost_step_missing");
        Capture capture = new Capture();
        capture.id = step.id;
        capture.rawJson = validJsonObject(rawJson) ? rawJson.trim() : "{}";
        capture.scale = 0.95f;
        capture.baselineAnchor = step.baselineAnchor;
        capture.variant = step.variant.id;
        capture.validation = validateCapture(
            capture.rawJson, RenderOptimizationMode.V3_SURFACE_ONLY, 0.95f);
        v3Captures.add(capture);
        v3Index++;
        if (!"PASS".equals(capture.validation)) {
            throw new IllegalStateException(
                "v3_capture_validation_" + capture.validation.toLowerCase(Locale.US));
        }
        advanceAfterV3IfNeeded();
    }

    public void skipCurrentV3(String reason) {
        V3Step step = currentV3Step();
        if (step == null) throw new IllegalStateException("v3_skip_step_missing");
        Capture capture = new Capture();
        capture.id = step.id;
        capture.rawJson = "{}";
        capture.scale = 0.95f;
        capture.baselineAnchor = step.baselineAnchor;
        capture.variant = step.variant.id;
        capture.validation = "SKIPPED_" + safe(reason);
        v3Captures.add(capture);
        v3Index++;
        advanceAfterV3IfNeeded();
    }

    private void advanceAfterV3IfNeeded() {
        if (v3Index < v3Plan.size()) return;
        phase = Phase.COMPLETE;
        status = "complete_pending_restore_export";
    }

    public void markRuntimeRestored(boolean restored) {
        runtimeRestored = restored;
        if (phase == Phase.COMPLETE) {
            status = restored ? "complete_restored" : "complete_restore_failed";
        }
    }

    public String progressText() {
        if (phase == Phase.FULL_MATRIX) return "FULL MATRIX";
        if (phase == Phase.HUMAN_REVIEW) return "VISUAL " + pendingReviewCandidate;
        if (phase == Phase.V2_SCALE_SWEEP) {
            V2Step step = currentV2Step();
            return step == null ? "V2 complete" : "V2 " + (v2Index + 1)
                + "/" + v2Plan.size() + " " + step.id;
        }
        if (phase == Phase.V3_COST) {
            V3Step step = currentV3Step();
            return step == null ? "V3 complete" : "V3 " + (v3Index + 1)
                + "/" + v3Plan.size() + " " + step.id;
        }
        return status;
    }

    public String toJson() {
        StringBuilder out = new StringBuilder(1024 * 1024);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", status).append(',');
        field(out, "phase", phase.name()).append(',');
        out.append("\"runtimeRestored\":").append(runtimeRestored).append(',')
            .append("\"recoveryProofOnly\":").append(recoveryProofOnly).append(',')
            .append("\"v3MaximumAnchorDriftPercent\":")
            .append(number(V3_MAX_ANCHOR_DRIFT_PERCENT)).append(',')
            .append("\"fullMatrix\":")
            .append(validJsonObject(fullMatrixJson) ? fullMatrixJson : "{}").append(',')
            .append("\"v2ScaleSweep\":");
        capturesJson(out, v2Captures);
        out.append(',').append("\"v1ReviewPolicy\":{")
            .append("\"reviewedOnlyWhenReuseAboveZero\":true,")
            .append("\"maximumMeasuredReusePercent\":")
            .append(number(v1MaxReusePercent)).append(',');
        field(out, "currentStatus", v1ReviewStatus).append("},")
            .append("\"v3CostDiscriminators\":{")
            .append("\"captures\":");
        capturesJson(out, v3Captures);
        out.append(',').append("\"availability\":[");
        int variantIndex = 0;
        for (V3Variant variant : V3Variant.values()) {
            if (variantIndex++ > 0) out.append(',');
            out.append('{');
            field(out, "variant", variant.id).append(',');
            out.append("\"executable\":").append(variant.executable).append(',');
            field(out, "status", variant.status);
            out.append('}');
        }
        out.append("],\"evaluations\":[");
        int evaluationIndex = 0;
        for (V3Variant variant : V3Variant.values()) {
            if (!variant.executable || variant == V3Variant.FULL_CURRENT) continue;
            if (evaluationIndex++ > 0) out.append(',');
            out.append('{');
            field(out, "variant", variant.id).append(',');
            out.append("\"anchorDriftPercent\":")
                .append(number(v3AnchorDriftPercent(variant))).append(',')
                .append("\"gpuDeltaMs\":").append(number(v3DeltaMs(variant, true)))
                .append(',').append("\"gpuDeltaPercent\":")
                .append(number(v3DeltaPercent(variant, true))).append(',')
                .append("\"mainColorDeltaMs\":")
                .append(number(v3DeltaMs(variant, false))).append(',')
                .append("\"mainColorDeltaPercent\":")
                .append(number(v3DeltaPercent(variant, false))).append(',');
            field(out, "validity", v3Validity(variant));
            out.append('}');
        }
        out.append("]},\"humanVisualReviews\":[");
        for (int index = 0; index < reviews.size(); index++) {
            if (index > 0) out.append(',');
            Review review = reviews.get(index);
            out.append('{');
            field(out, "candidate", review.candidateId).append(',');
            field(out, "rating", review.rating.name()).append(',');
            field(out, "comment", review.comment).append(',');
            field(out, "timestamp", review.timestamp).append(',');
            field(out, "screenshotPath", review.screenshotPath).append(',');
            out.append("\"effectiveRuntimeTruth\":")
                .append(validJsonObject(review.runtimeTruth)
                    ? review.runtimeTruth : "{}").append('}');
        }
        return out.append("],\"skippedReviews\":")
            .append(skippedReviews).append('}').toString();
    }

    public String toRussianSummary() {
        StringBuilder out = new StringBuilder(16384);
        out.append("SOLUM — AUTO OPTIMIZATION + HUMAN VISUAL REVIEW\n")
            .append("Status: ").append(status).append('\n')
            .append("Full matrix preserved: ")
            .append(validJsonObject(fullMatrixJson) && fullMatrixJson.length() > 2)
            .append("\n\nV2 SCALE SWEEP\n")
            .append("SCALE | GPU p50/p95 | COLOR p50/p95 | FPS | HUMAN\n");
        for (Capture capture : v2Captures) {
            if (capture.baselineAnchor && !"v2_reference_095".equals(capture.id)) continue;
            String gpu = object(capture.rawJson, "filamentGpuProfile");
            out.append(String.format(Locale.US, "%.2f", capture.scale)).append(" | ")
                .append(display(number(gpu, "filamentFrameP50Ms"))).append('/')
                .append(display(number(gpu, "filamentFrameP95Ms"))).append(" | ")
                .append(display(number(gpu, "mainColorP50Ms"))).append('/')
                .append(display(number(gpu, "mainColorP95Ms"))).append(" | ")
                .append(display(number(capture.rawJson, "presentedFps"))).append(" | ")
                .append(reviewRating("v2_" + scaleId(capture.scale))).append('\n');
        }
        out.append("Best visually accepted V2 scale: ")
            .append(recoveryProofOnly ? "NOT_RUN_RECOVERY_PROOF" : bestAcceptedV2())
            .append("\n\nV1\n")
            .append("Exact rejection counters are embedded per matrix capture and in v1_rejection_reasons.json.\n")
            .append("Maximum measured reuse: ")
            .append(display(v1MaxReusePercent)).append("%; review: ")
            .append(v1ReviewStatus).append(".\n\nV3 COST\n");
        for (V3Variant variant : V3Variant.values()) {
            if (!variant.executable) {
                out.append(variant.id).append(": ").append(variant.status).append('\n');
            } else if (variant != V3Variant.FULL_CURRENT) {
                out.append(variant.id).append(": GPU delta ")
                    .append(displaySignedMs(v3DeltaMs(variant, true)))
                    .append(" (").append(displayPercent(v3DeltaPercent(variant, true)))
                    .append("); Main Color delta ")
                    .append(displaySignedMs(v3DeltaMs(variant, false)))
                    .append(" (").append(displayPercent(
                        v3DeltaPercent(variant, false))).append("); anchor drift ")
                    .append(displayPercent(v3AnchorDriftPercent(variant)))
                    .append("; validity ").append(v3Validity(variant)).append('\n');
            }
        }
        out.append("Largest measured V3 discriminator: ")
            .append(largestV3Discriminator()).append('\n');
        out.append("\nHuman reviews: ").append(reviews.size())
            .append("; skipped: ").append(skippedReviews).append('\n')
            .append("Final visual decision remains device/user-owned.\n");
        return out.toString();
    }

    private String bestAcceptedV2() {
        Capture best = null;
        double bestGpu = Double.POSITIVE_INFINITY;
        for (Review review : reviews) {
            if (review.rating != Rating.OK || !review.candidateId.startsWith("v2_")) continue;
            Capture capture = captureForReview(review.candidateId);
            double gpu = number(object(capture == null ? "{}" : capture.rawJson,
                "filamentGpuProfile"), "filamentFrameP50Ms");
            if (Double.isFinite(gpu) && gpu < bestGpu) {
                best = capture;
                bestGpu = gpu;
            }
        }
        return best == null ? "PENDING_DEVICE"
            : String.format(Locale.US, "%.2f (GPU %.3f ms)", best.scale, bestGpu);
    }

    private Capture captureForReview(String candidate) {
        for (Capture capture : v2Captures) {
            if (("v2_" + scaleId(capture.scale)).equals(candidate)
                    && (!capture.baselineAnchor
                        || "v2_reference_095".equals(capture.id))) return capture;
        }
        return null;
    }

    private String reviewRating(String candidate) {
        for (Review review : reviews) {
            if (review.candidateId.equals(candidate)) return review.rating.name();
        }
        return "PENDING_DEVICE";
    }

    private double v3DeltaMs(V3Variant variant, boolean gpuMetric) {
        int candidateIndex = -1;
        for (int index = 0; index < v3Captures.size(); index++) {
            if (variant.id.equals(v3Captures.get(index).variant)) {
                candidateIndex = index;
                break;
            }
        }
        if (candidateIndex < 0) return Double.NaN;
        double before = nearestV3Reference(candidateIndex, -1, gpuMetric);
        double after = nearestV3Reference(candidateIndex, 1, gpuMetric);
        double baseline = Double.isFinite(before) && Double.isFinite(after)
            ? (before + after) * 0.5 : (Double.isFinite(before) ? before : after);
        double candidate = captureMetric(v3Captures.get(candidateIndex), gpuMetric);
        return Double.isFinite(candidate) && Double.isFinite(baseline)
            ? candidate - baseline : Double.NaN;
    }

    private double v3DeltaPercent(V3Variant variant, boolean gpuMetric) {
        double delta = v3DeltaMs(variant, gpuMetric);
        int candidateIndex = -1;
        for (int index = 0; index < v3Captures.size(); index++) {
            if (variant.id.equals(v3Captures.get(index).variant)) {
                candidateIndex = index;
                break;
            }
        }
        if (candidateIndex < 0) return Double.NaN;
        double before = nearestV3Reference(candidateIndex, -1, gpuMetric);
        double after = nearestV3Reference(candidateIndex, 1, gpuMetric);
        double baseline = Double.isFinite(before) && Double.isFinite(after)
            ? (before + after) * 0.5 : (Double.isFinite(before) ? before : after);
        return Double.isFinite(delta) && Double.isFinite(baseline) && baseline > 0.0
            ? delta * 100.0 / baseline : Double.NaN;
    }

    private double v3AnchorDriftPercent(V3Variant variant) {
        int candidateIndex = v3CandidateIndex(variant);
        if (candidateIndex < 0) return Double.NaN;
        double before = nearestV3Reference(candidateIndex, -1, true);
        double after = nearestV3Reference(candidateIndex, 1, true);
        double midpoint = (before + after) * 0.5;
        return Double.isFinite(before) && Double.isFinite(after) && midpoint > 0.0
            ? Math.abs(after - before) * 100.0 / midpoint : Double.NaN;
    }

    private String v3Validity(V3Variant variant) {
        double drift = v3AnchorDriftPercent(variant);
        if (!Double.isFinite(drift)) return "INVALID_MISSING_BRACKETING_REFERENCE";
        return drift <= V3_MAX_ANCHOR_DRIFT_PERCENT
            ? "VALID_LOCAL_ABA" : "INVALID_THERMAL_OR_RUNTIME_DRIFT";
    }

    private int v3CandidateIndex(V3Variant variant) {
        for (int index = 0; index < v3Captures.size(); index++) {
            if (variant.id.equals(v3Captures.get(index).variant)) return index;
        }
        return -1;
    }

    private String largestV3Discriminator() {
        V3Variant best = null;
        double bestSaving = 0.0;
        for (V3Variant variant : V3Variant.values()) {
            if (!variant.executable || variant == V3Variant.FULL_CURRENT) continue;
            if (!"VALID_LOCAL_ABA".equals(v3Validity(variant))) continue;
            double delta = v3DeltaMs(variant, false);
            if (Double.isFinite(delta) && -delta > bestSaving) {
                bestSaving = -delta;
                best = variant;
            }
        }
        return best == null ? "N/A"
            : best.id + " Main Color "
                + String.format(Locale.US, "-%.3f ms", bestSaving);
    }

    private double nearestV3Reference(int from, int direction, boolean gpuMetric) {
        for (int index = from + direction;
                index >= 0 && index < v3Captures.size(); index += direction) {
            Capture capture = v3Captures.get(index);
            if (capture.baselineAnchor && "PASS".equals(capture.validation)) {
                return captureMetric(capture, gpuMetric);
            }
        }
        return Double.NaN;
    }

    private static double captureMetric(Capture capture, boolean gpuMetric) {
        String gpu = object(capture == null ? "{}" : capture.rawJson,
            "filamentGpuProfile");
        return number(gpu, gpuMetric ? "filamentFrameP50Ms" : "mainColorP50Ms");
    }

    private static void capturesJson(StringBuilder out, List<Capture> captures) {
        out.append('[');
        for (int index = 0; index < captures.size(); index++) {
            if (index > 0) out.append(',');
            Capture capture = captures.get(index);
            out.append('{');
            field(out, "id", capture.id).append(',');
            field(out, "variant", capture.variant).append(',');
            field(out, "validation", capture.validation).append(',');
            out.append("\"scale\":").append(number(capture.scale)).append(',')
                .append("\"baselineAnchor\":").append(capture.baselineAnchor).append(',')
                .append("\"oneTap\":")
                .append(validJsonObject(capture.rawJson) ? capture.rawJson : "{}")
                .append('}');
        }
        out.append(']');
    }

    private static String validateCapture(
            String json, RenderOptimizationMode expectedMode, float expectedScale) {
        if (!validJsonObject(json)) return "FAIL_ONE_TAP_MISSING";
        if (!string(json, "status").startsWith("complete")) {
            return "FAIL_ONE_TAP_INCOMPLETE";
        }
        if (number(json, "presentedFps") <= 0.0) return "FAIL_NO_PRESENTED_FRAMES";
        String truth = object(json, "renderMatrixTruth");
        if (!expectedMode.name().equals(string(truth, "selectedMode"))) {
            return "FAIL_MODE_MISMATCH";
        }
        double actualScale = number(truth, "effectiveScaleMin");
        if (!Double.isFinite(actualScale)
                || Math.abs(actualScale - expectedScale) > 0.0002) {
            return "FAIL_SCALE_MISMATCH";
        }
        if (expectedScale < 0.9499f && !bool(truth, "sgsrActual", false)) {
            return "FAIL_SGSR_NOT_ACTIVE";
        }
        if (bool(truth, "taaActual", true)) return "FAIL_TAA_ACTIVE";
        if (!"NONE".equals(string(truth, "ditheringActual"))) {
            return "FAIL_DITHERING_ACTIVE";
        }
        return "PASS";
    }

    private void requirePhase(Phase expected) {
        if (phase != expected) throw new IllegalStateException(
            "visual_benchmark_phase_" + phase + "_expected_" + expected);
    }

    private static String scaleId(float scale) {
        return String.format(Locale.US, "%03d", Math.round(scale * 100.0f));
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

    private static double maxNumber(String json, String key) {
        if (json == null || key == null) return Double.NaN;
        String token = "\"" + key + "\"";
        int from = 0;
        double maximum = Double.NaN;
        while (from < json.length()) {
            int keyIndex = json.indexOf(token, from);
            if (keyIndex < 0) break;
            double value = number(json.substring(keyIndex), key);
            if (Double.isFinite(value)
                    && (!Double.isFinite(maximum) || value > maximum)) {
                maximum = value;
            }
            from = keyIndex + token.length();
        }
        return maximum;
    }

    private static StringBuilder field(StringBuilder out, String key, String value) {
        return out.append('"').append(escape(key)).append("\":\"")
            .append(escape(safe(value))).append('"');
    }

    private static String number(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String display(double value) {
        return Double.isFinite(value) ? String.format(Locale.US, "%.3f", value) : "N/A";
    }

    private static String displayPercent(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%+.2f%%", value) : "N/A";
    }

    private static String displaySignedMs(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%+.3f ms", value) : "N/A";
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unknown" : value.trim();
    }

    private static String escape(String value) {
        return safe(value).replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t");
    }
}
