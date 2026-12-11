package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import com.solum.engine.runtime.tessera.TesseraCardinalLabContract;

/**
 * Data-only acceptance owner for the one-button Sensus foliage proof.
 * Android/Filament state and capture scheduling remain in the Activity and the existing
 * TesseraDeviceProofBenchmark machinery; this class owns fail-closed admission and verdicts.
 */
public final class SolumSensusFoliageTestHarness {
    public static final String SCHEMA = "solum.sensus_foliage_test/v3";
    public static final String FILAMENT_AUTHORITY = "1.71.4-ci-perf-r24-shadow-history-v1";
    public static final double MINIMUM_MEANINGFUL_GPU_GAIN_PERCENT = 3.0;
    public static final double MAXIMUM_PSS_REGRESSION_PERCENT = 5.0;

    public enum Status {
        IDLE,
        PRECHECK,
        WAITING_READINESS,
        ACTIVATION_SEARCH,
        ACTIVATION_FOUND,
        ACTIVATION_NOT_FOUND,
        STATIC,
        CAMERA_MOTION,
        CHARACTER_MOTION,
        PLAYER_PLUS_CAMERA,
        CLOUD_HISTORY_CHECK,
        INTERACTION,
        SELECTOR_CAUSAL,
        DREAM_PROOF,
        VISUAL_HOLD,
        RESTORE,
        EXPORT,
        COMPLETE,
        PASS,
        REJECT,
        INVALID
    }

    public enum Result {
        RUNNING,
        VISUAL_REVIEW_REQUIRED,
        REJECT,
        USER_CANCELLED,
        INVALID
    }

    public static final class Precheck {
        public String buildId = "UNKNOWN";
        public String apkSha256 = "UNKNOWN";
        public String sessionId = "UNKNOWN";
        public String filamentVersion = "UNKNOWN";
        public String scene = "none";
        public float actualRenderScale = Float.NaN;
        public int vegetationTextureTier;
        public int logicalPopulation;
        public int grassPopulation;
        public int flowerPopulation;
        public String representationRequested = "UNKNOWN";
        public String representationActual = "UNKNOWN";
        public boolean proofReady;
        public boolean clusterAssetsPackaged;
        public boolean clusterRenderablesAvailable;
        public boolean selectorAvailable;
        public boolean diagnosticsIdentityCurrent;
    }

    public static final class Capture {
        public String stepId = "";
        public String scenario = "";
        public String bracketRole = "";
        public String buildId = "UNKNOWN";
        public String apkSha256 = "UNKNOWN";
        public String stageHash = "UNKNOWN";
        public String settingsHash = "UNKNOWN";
        public boolean oneTapComplete;
        public boolean contextMatches;
        public boolean motionContextValid;
        public double measurementSeconds = Double.NaN;
        public int minimumPresentedFrameTarget;
        public int measuredPresented;
        public String measurementTargetStatus = "UNKNOWN";
        public float renderScale = Float.NaN;
        public double presentedFps = Double.NaN;
        public double gpuFrameP50Ms = Double.NaN;
        public double gpuFrameP95Ms = Double.NaN;
        public double gpuFrameP99Ms = Double.NaN;
        public int gpuFrameSamples;
        public double mainColorP50Ms = Double.NaN;
        public double mainColorP95Ms = Double.NaN;
        public double mainColorP99Ms = Double.NaN;
        public int mainColorSamples;
        public double structureP50Ms = Double.NaN;
        public double structureP95Ms = Double.NaN;
        public double structureP99Ms = Double.NaN;
        public int structureSamples;
        public double cloudDensityP50Ms = Double.NaN;
        public double cloudDensityP95Ms = Double.NaN;
        public double cloudDensityP99Ms = Double.NaN;
        public int cloudDensitySamples;
        public double cloudOpticalP50Ms = Double.NaN;
        public double cloudOpticalP95Ms = Double.NaN;
        public double cloudOpticalP99Ms = Double.NaN;
        public int cloudOpticalSamples;
        public double cloudReconstructP50Ms = Double.NaN;
        public double cloudReconstructP95Ms = Double.NaN;
        public double cloudReconstructP99Ms = Double.NaN;
        public int cloudReconstructSamples;
        public double presentedIntervalP50Ms = Double.NaN;
        public double presentedIntervalP95Ms = Double.NaN;
        public double presentedIntervalP99Ms = Double.NaN;
        public double presentedIntervalWorstMs = Double.NaN;
        public int presentedIntervalSamples;
        public long processPssKb = -1L;
        public int thermalStatus = -1;
        public String representationRequested = "UNKNOWN";
        public String representationActual = "UNKNOWN";
        public int sourceGroups;
        public int clusterGroups;
        public final long[] representationGroupsSelected =
            new long[SolumMeadowProjectedErrorSelector.Representation.values().length];
        public String cameraDomain = "UNKNOWN";
        public boolean cameraFramingValid;
        public boolean characterVisible;
        public double characterScreenX = Double.NaN;
        public double characterScreenY = Double.NaN;
        public double cameraDistance = Double.NaN;
        public boolean followCameraActual;
        public boolean cameraTruthAvailable;
        public String cameraTruthMissingFields = "none";
        public int unsafeFramingSamples = -1;
        public int offscreenSamples = -1;
        public int frustumSkippedClusters;
        public int occlusionSkippedClusters;
        public int uncertainRenderedClusters;
        public long sceneMembershipTrianglesSkipped;
        public long representationToRepresentationTransitions;
        public long visibilitySkipToRenderTransitions;
        public long visibilityRenderToSkipTransitions;
        public double representationTransitionsPerSecond;
        public double visibilityTransitionsPerSecond;
        public long sourceBaselineTriangles;
        public long sourceActuallySubmittedTriangles;
        public long clusterSubmittedTriangles;
        public long sourceTrianglesNotSubmitted;
        public long submittedTriangleWorkRemoved;
        public long candidateTriangleWorkAdded;
        public double removedPercent;
        public long sourceToClusterTransitions;
        public long clusterToSourceTransitions;
        public long interactionPromotions;
        public long motionPromotions;
        public long failClosedFallbacks;
        public long clusterBytes;
        public boolean forceMidDiagnostic;
        public boolean performanceEligible;
        public String footprintHistogram = "[]";
        public String representationErrorHistogram = "[]";
        public String sourceReasonHistogram = "{}";
        public long sourceReasonInteraction;
        public long selectorEvalCalls;
        public long selectorEvalNanos;
        public long snapshotBuildCalls;
        public long snapshotBuildNanos;
        public long selectorFrozenBypassCalls;
        public long membershipApplyCalls;
        public long membershipApplyNanos;
        public long sceneAddCount;
        public long sceneAddNanos;
        public long sceneRemoveCount;
        public long sceneRemoveNanos;
        public long receiptPublishCount;
        public long receiptDeferredCount;
        public long receiptBytes;
        public long receiptAtomicFileNanos;
        public long receiptMediaStoreNanos;
        public String membershipSetHash = "UNKNOWN";
        public int membershipHashSamples;
        public long membershipHashChanges = -1L;
        public boolean membershipHashStable;
        public boolean selectorFrozen;
        public String frozenMembershipSnapshot = "{}";
        public long gcCountDelta = -1L;
        public long gcTimeNsDelta = -1L;
        public boolean cleanCaptureContract;
        public String dreamRequested = "NOT_APPLICABLE";
        public String dreamActual = "NOT_APPLICABLE";
        public int dreamBands;
        public long dreamCoefficientHash;
        public long dreamAppliedRevision = Long.MIN_VALUE;
        public long dreamOutputRevision = Long.MIN_VALUE;
        public long dreamParameterFingerprint = Long.MIN_VALUE;
        public long dreamParameterRevision = Long.MIN_VALUE;
        public long dreamIndirectBuildCount;
        public long dreamIndirectSetCount;
        public long dreamIndirectDestroyCount;
        public long dreamIndirectCpuNanos;
        public int dreamIndirectLightIdentity;
        public int dreamReflectionTextureIdentity;
        public String rawJson = "{}";
        public String validation = "NOT_RECORDED";
    }

    public static final class Transition {
        public Status state = Status.IDLE;
        public long entryEpochMs;
        public long exitEpochMs;
        public String requiredCondition = "none";
        public String actualCondition = "none";
        public String owner = "none";
        public String failureReason = "none";
    }

    private static final String[][] PLAN = {
        {"SENSUS_STATIC_A0", "STATIC", "REFERENCE_A0"},
        {"SENSUS_STATIC_B", "STATIC", "CANDIDATE_B"},
        {"SENSUS_STATIC_A1", "STATIC", "REFERENCE_A1"},
        {"SENSUS_CAMERA_A0", "CAMERA_MOTION", "REFERENCE_A0"},
        {"SENSUS_CAMERA_B", "CAMERA_MOTION", "CANDIDATE_B"},
        {"SENSUS_CAMERA_A1", "CAMERA_MOTION", "REFERENCE_A1"},
        {"SENSUS_CHARACTER_A0", "PLAYER_MOTION", "REFERENCE_A0"},
        {"SENSUS_CHARACTER_B", "PLAYER_MOTION", "CANDIDATE_B"},
        {"SENSUS_CHARACTER_A1", "PLAYER_MOTION", "REFERENCE_A1"},
        {"SENSUS_PLAYER_PLUS_CAMERA_A0", "CAMERA_PLAYER_MOTION", "REFERENCE_A0"},
        {"SENSUS_PLAYER_PLUS_CAMERA_B", "CAMERA_PLAYER_MOTION", "CANDIDATE_B"},
        {"SENSUS_PLAYER_PLUS_CAMERA_A1", "CAMERA_PLAYER_MOTION", "REFERENCE_A1"},
        {"SENSUS_SELECTOR_DYNAMIC_D0", "STATIC", "DYNAMIC_D0"},
        {"SENSUS_SELECTOR_FROZEN_F", "STATIC", "FROZEN_F"},
        {"SENSUS_SELECTOR_DYNAMIC_D1", "STATIC", "DYNAMIC_D1"},
        {"SENSUS_DREAM_OFF", "STATIC", "DREAM_OFF"},
        {"SENSUS_DREAM_ON", "STATIC", "DREAM_ON"},
    };

    private final List<Capture> captures = new ArrayList<>();
    private final List<Transition> transitions = new ArrayList<>();
    private final List<TesseraCardinalLabContract.StepApplyResult> stepApplyResults =
        new ArrayList<>();
    private Precheck precheck = new Precheck();
    private Status status = Status.IDLE;
    private Result result = Result.RUNNING;
    private String reason = "not_started";
    private boolean interactionChecked;
    private boolean interactionPassed;
    private String interactionDetail = "not_run";
    private int interactionProtectedChunks;
    private int interactionPromotionRequired;
    private int interactionPromotionsPerformed;
    private int interactionPromotionFailures;
    private boolean runtimeRestored;
    private String runtimeRestoreDetail = "not_run";
    private boolean gameplayRelevantPlan = true;
    private long testStartEpochMs;
    private long testEndEpochMs;
    private long lastProgressEpochMs;
    private String terminalState = "NOT_TERMINAL";
    private String primaryFailure = "none";
    private String primaryDetail = "none";
    private String primaryOwner = "none";
    private String secondaryRestoreResult = "NOT_RUN";
    private String performanceEvidenceStatus = "NOT_EVALUATED";
    private String selectorCausalStatus = "NOT_EVALUATED";
    private String dreamRuntimeProofStatus = "NOT_EVALUATED";
    private boolean cardinalActivationObserved;
    private int nonFatalOutcomeCount;

    public boolean start(Precheck value) {
        captures.clear();
        transitions.clear();
        stepApplyResults.clear();
        precheck = value == null ? new Precheck() : value;
        testStartEpochMs = now();
        testEndEpochMs = 0L;
        lastProgressEpochMs = testStartEpochMs;
        terminalState = "NOT_TERMINAL";
        primaryFailure = "none";
        primaryDetail = "none";
        primaryOwner = "none";
        secondaryRestoreResult = "NOT_RUN";
        performanceEvidenceStatus = "NOT_EVALUATED";
        selectorCausalStatus = "NOT_EVALUATED";
        dreamRuntimeProofStatus = "NOT_EVALUATED";
        cardinalActivationObserved = false;
        nonFatalOutcomeCount = 0;
        enter(Status.PRECHECK,
            "BUILD_ID+APK_SHA+SESSION+R22+SCENE+POPULATION+CLUSTER+SELECTOR",
            "precheck_started", "SolumSensusFoliageTestHarness.start", "none");
        result = Result.RUNNING;
        reason = validatePrecheck(precheck);
        interactionChecked = false;
        interactionPassed = false;
        interactionDetail = "not_run";
        interactionProtectedChunks = 0;
        interactionPromotionRequired = 0;
        interactionPromotionsPerformed = 0;
        interactionPromotionFailures = 0;
        runtimeRestored = false;
        runtimeRestoreDetail = "not_run";
        gameplayRelevantPlan = true;
        cardinalActivationObserved = false;
        if (!"PASS".equals(reason)) {
            failPrimary(reason, "precheck_contract_failed",
                "SolumSensusFoliageTestHarness.validatePrecheck");
            return false;
        }
        status = Status.PRECHECK;
        reason = "activation_search_pending";
        return true;
    }

    public void beginWaitingReadiness(String actual) {
        if (result != Result.RUNNING || status != Status.PRECHECK) {
            failPrimary("INVALID_READINESS_SEQUENCE", safe(actual),
                "SolumSensusFoliageTestHarness.beginWaitingReadiness");
            return;
        }
        enter(Status.WAITING_READINESS,
            "CAMERA_STATE=READY;DISPLAY_STATE=READY;PROJECTION_STATE=READY;"
                + "SELECTOR_STATE=READY;PRESENTED_FRAME_PROGRESS>0",
            safe(actual), "FilamentGlbPreviewActivity.pollSensusFoliageReadiness",
            "none");
        reason = "waiting_camera_display_projection";
    }

    public void beginActivationSearch(String actual) {
        if (result != Result.RUNNING || status != Status.WAITING_READINESS) {
            failPrimary("INVALID_ACTIVATION_SEARCH_SEQUENCE", safe(actual),
                "SolumSensusFoliageTestHarness.beginActivationSearch");
            return;
        }
        enter(Status.ACTIVATION_SEARCH,
            "NORMAL_SELECTOR;VALID_CAMERA_DISPLAY_PROJECTION",
            safe(actual), "FilamentGlbPreviewActivity.beginSensusFoliageActivationSearch",
            "none");
        reason = "activation_search_running";
    }

    public void markProgress(String actual) {
        lastProgressEpochMs = now();
        Transition current = currentTransition();
        if (current != null) current.actualCondition = safe(actual);
    }

    public void markActivationNotFound(String detail) {
        enter(Status.ACTIVATION_NOT_FOUND, "MID>0;REMOVED>0", safe(detail),
            "SolumSensusFoliageActivationSearch.finish",
            "NO_NATURAL_ACTIVATION_IN_TEST_RANGE");
        nonFatalOutcomeCount++;
        reason = "NOT_APPLICABLE_NO_ACTIVATION_AT_SEARCH_PROBES";
    }

    public void beginAfterActivationSearch(boolean gameplayRelevant) {
        boolean searchCompleted = status == Status.ACTIVATION_SEARCH
            || status == Status.ACTIVATION_NOT_FOUND;
        if (result != Result.RUNNING || !searchCompleted) {
            failPrimary("INVALID_ACTIVATION_SEARCH_SEQUENCE",
                "activation_found_from_" + status.name(),
                "SolumSensusFoliageTestHarness.beginAfterActivationSearch");
            return;
        }
        enter(gameplayRelevant ? Status.ACTIVATION_FOUND : Status.ACTIVATION_NOT_FOUND,
            "MID>0;REMOVED>0_OR_FULL_MATRIX_CONTINUES",
            gameplayRelevant ? "GAMEPLAY_RELEVANT_ACTIVE"
                : "NOT_APPLICABLE_AT_SEARCH_PROBES_FULL_MATRIX_CONTINUES",
            "SolumSensusFoliageActivationSearch.finish", "none");
        // The completion matrix is always full. Relevance affects the verdict, never scheduling.
        gameplayRelevantPlan = true;
        cardinalActivationObserved = gameplayRelevant;
        enter(Status.STATIC, "A0/B/A1_SAME_POSE_AND_SCALE",
            "capture_matrix_starting",
            "TesseraDeviceProofBenchmark.SENSUS_FOLIAGE", "none");
        reason = gameplayRelevant
            ? "gameplay_relevant_activation_matrix_running"
            : "cardinal_zero_activation_full_matrix_running";
        if (!gameplayRelevant) {
            interactionDetail = "NOT_APPLICABLE_NO_NATURAL_MID_TARGET";
        }
    }

    public boolean record(Capture capture) {
        if (result != Result.RUNNING || status == Status.PRECHECK || capture == null
                || captures.size() >= activePlanLength()) {
            invalidate("INVALID_CAPTURE_SEQUENCE");
            return false;
        }
        String[] expected = PLAN[captures.size()];
        capture.validation = validateCapture(capture, expected);
        captures.add(capture);
        if (isFatalValidation(capture.validation)) {
            invalidate(capture.validation);
            return false;
        }
        if (!"PASS".equals(capture.validation)) nonFatalOutcomeCount++;
        if ("CANDIDATE_B".equals(capture.bracketRole)
                || "DYNAMIC_D0".equals(capture.bracketRole)
                || "FROZEN_F".equals(capture.bracketRole)
                || "DYNAMIC_D1".equals(capture.bracketRole)) {
            String activation = validateCandidateActivation(capture);
            if ("PASS".equals(activation)) {
                cardinalActivationObserved = true;
            } else if (isFatalValidation(activation)) {
                capture.validation = activation;
                invalidate(activation);
                return false;
            } else {
                capture.validation = activation;
                nonFatalOutcomeCount++;
            }
        }
        if (captures.size() < activePlanLength()) {
            String scenario = PLAN[captures.size()][1];
            String nextRole = PLAN[captures.size()][2];
            Status next = "DYNAMIC_D0".equals(nextRole)
                    || "FROZEN_F".equals(nextRole)
                    || "DYNAMIC_D1".equals(nextRole) ? Status.SELECTOR_CAUSAL
                : "DREAM_OFF".equals(nextRole) || "DREAM_ON".equals(nextRole)
                    ? Status.DREAM_PROOF
                : "STATIC".equals(scenario) ? Status.STATIC
                : "CAMERA_MOTION".equals(scenario) ? Status.CAMERA_MOTION
                : "CAMERA_PLAYER_MOTION".equals(scenario)
                    ? Status.PLAYER_PLUS_CAMERA : Status.CHARACTER_MOTION;
            if (next != status) {
                enter(next, "MATCHED_A0_B_A1", "previous_capture_passed",
                    "TesseraDeviceProofBenchmark.SENSUS_FOLIAGE", "none");
            }
        } else {
            enter(Status.VISUAL_HOLD, "ALL_CAPTURE_EVIDENCE_COMPLETE",
                "capture_matrix_complete", "SolumSensusFoliageTestHarness", "none");
        }
        return true;
    }

    /** Records a stage that could not produce optional evidence while preserving plan order. */
    public boolean recordStageOutcome(String code, String detail) {
        if (result != Result.RUNNING || captures.size() >= activePlanLength()) {
            failPrimary("INVALID_CAPTURE_SEQUENCE", safe(detail),
                "SolumSensusFoliageTestHarness.recordStageOutcome");
            return false;
        }
        TesseraCardinalLabContract.Severity severity =
            TesseraCardinalLabContract.classify(code);
        if (!TesseraCardinalLabContract.continuesMatrix(severity)) {
            failPrimary(safe(code), safe(detail),
                "SolumSensusFoliageTestHarness.recordStageOutcome");
            return false;
        }
        String[] expected = PLAN[captures.size()];
        Capture capture = new Capture();
        capture.stepId = expected[0];
        capture.scenario = expected[1];
        capture.bracketRole = expected[2];
        capture.buildId = precheck.buildId;
        capture.apkSha256 = precheck.apkSha256;
        capture.validation = safe(code)
            + (safe(detail).isEmpty() ? "" : ":" + safe(detail));
        captures.add(capture);
        nonFatalOutcomeCount++;
        advanceAfterCapture();
        return true;
    }

    public void recordStepApplyResult(
            TesseraCardinalLabContract.StepApplyResult value) {
        if (value != null) stepApplyResults.add(value);
    }

    public void cancelUser(String detail) {
        if (result == Result.INVALID) return;
        result = Result.USER_CANCELLED;
        reason = "USER_CANCELLED";
        primaryDetail = safe(detail);
        primaryOwner = "FilamentGlbPreviewActivity.toggleTesseraDeviceProof";
    }

    public void markInteraction(boolean passed, String detail) {
        interactionChecked = true;
        interactionPassed = passed;
        interactionDetail = safe(detail);
        if (!passed) invalidate("INVALID_INTERACTION_CORRECTNESS");
    }

    public void markInteractionProof(
            int protectedChunks,
            int promotionRequired,
            int promotionsPerformed,
            int promotionFailures,
            String detail) {
        interactionProtectedChunks = Math.max(0, protectedChunks);
        interactionPromotionRequired = Math.max(0, promotionRequired);
        interactionPromotionsPerformed = Math.max(0, promotionsPerformed);
        interactionPromotionFailures = Math.max(0, promotionFailures);
        boolean passed = interactionProtectedChunks > 0
            && interactionPromotionsPerformed == interactionPromotionRequired
            && interactionPromotionFailures == 0;
        markInteraction(passed, detail);
    }

    public void markInteractionNotRequired(String detail) {
        interactionChecked = true;
        interactionPassed = true;
        interactionDetail = safe(detail);
    }

    public void markRuntimeRestored(boolean restored, String detail) {
        enter(Status.RESTORE, "EXACT_STATE_RESTORE",
            (restored ? "PASS:" : "FAIL:") + safe(detail),
            "FilamentGlbPreviewActivity.restoreTesseraDeviceProofState",
            restored ? "none" : "restore_failed");
        runtimeRestored = restored;
        runtimeRestoreDetail = safe(detail);
        secondaryRestoreResult = restored ? "PASS" : "FAIL";
        if (!restored && "none".equals(primaryFailure)) {
            failPrimary("INVALID_STATE_RESTORE", safe(detail),
                "FilamentGlbPreviewActivity.restoreTesseraDeviceProofState");
        }
    }

    public Result finish() {
        if (result == Result.USER_CANCELLED) {
            finishTerminal(Status.COMPLETE);
            terminalState = "USER_CANCELLED";
            return result;
        }
        if (result == Result.INVALID) {
            finishTerminal(Status.INVALID);
            return result;
        }
        if (captures.size() != activePlanLength()) {
            invalidate("INVALID_CAPTURE_INCOMPLETE");
            return result;
        }
        if (gameplayRelevantPlan && (!interactionChecked || !interactionPassed)) {
            invalidate("INVALID_INTERACTION_INCOMPLETE");
            return result;
        }
        if (!runtimeRestored) {
            invalidate("INVALID_STATE_RESTORE");
            return result;
        }
        performanceEvidenceStatus = validatePerformanceEvidence();
        selectorCausalStatus = validateSelectorCausalEvidence();
        dreamRuntimeProofStatus = validateDreamRuntimeProof();
        if (!cardinalActivationObserved) {
            result = Result.REJECT;
            reason = "CARDINAL_ZERO_ACTIVATION_FAIL";
            finishTerminal(Status.COMPLETE);
            return result;
        }
        // Runtime integrity and numeric evidence cannot accept visual identity automatically.
        result = Result.VISUAL_REVIEW_REQUIRED;
        status = Status.PASS;
        reason = nonFatalOutcomeCount > 0
            || dreamRuntimeProofStatus.startsWith("DREAM_")
            || selectorCausalStatus.startsWith("INVALID_")
            ? "COMPLETE_WITH_PARTIAL_EVIDENCE" : "VISUAL_REVIEW_REQUIRED";
        finishTerminal(Status.COMPLETE);
        return result;
    }

    public void beginExport() {
        enter(Status.EXPORT, "RESULT_TXT+DIAGNOSTICS_ZIP",
            "export_started", "FilamentGlbPreviewActivity.exportSensusFoliageResult",
            "none");
    }

    public void cancelInvalid(String detail) {
        failPrimary("INVALID_" + safe(detail).toUpperCase(Locale.US), safe(detail),
            "FilamentGlbPreviewActivity.abortTesseraDeviceProof");
    }

    public void failPrimary(String code, String detail, String owner) {
        if ("none".equals(primaryFailure)) {
            primaryFailure = safe(code);
            primaryDetail = safe(detail);
            primaryOwner = safe(owner);
        }
        result = Result.INVALID;
        reason = primaryFailure;
        enter(Status.INVALID, "terminal_failure", primaryDetail, primaryOwner,
            primaryFailure);
    }

    public Status status() { return status; }
    public Result result() { return result; }
    public String reason() { return reason; }
    public Precheck precheck() { return precheck; }
    public boolean interactionChecked() { return interactionChecked; }
    public boolean interactionPassed() { return interactionPassed; }
    public String interactionDetail() { return interactionDetail; }
    public int interactionProtectedChunks() { return interactionProtectedChunks; }
    public int interactionPromotionRequired() { return interactionPromotionRequired; }
    public int interactionPromotionsPerformed() { return interactionPromotionsPerformed; }
    public int interactionPromotionFailures() { return interactionPromotionFailures; }
    public boolean runtimeRestored() { return runtimeRestored; }
    public String runtimeRestoreDetail() { return runtimeRestoreDetail; }
    public int completedCaptures() { return captures.size(); }
    public int totalCaptures() { return activePlanLength(); }
    public boolean gameplayRelevantPlan() { return gameplayRelevantPlan; }
    public long testStartEpochMs() { return testStartEpochMs; }
    public long testEndEpochMs() { return testEndEpochMs; }
    public long elapsedMs() {
        long end = testEndEpochMs > 0L ? testEndEpochMs : now();
        return testStartEpochMs > 0L ? Math.max(0L, end - testStartEpochMs) : 0L;
    }
    public long lastProgressEpochMs() { return lastProgressEpochMs; }
    public String terminalState() { return terminalState; }
    public String primaryFailure() { return primaryFailure; }
    public String primaryDetail() { return primaryDetail; }
    public String primaryOwner() { return primaryOwner; }
    public String secondaryRestoreResult() { return secondaryRestoreResult; }
    public String performanceEvidenceStatus() { return performanceEvidenceStatus; }
    public String selectorCausalStatus() { return selectorCausalStatus; }
    public String dreamRuntimeProofStatus() { return dreamRuntimeProofStatus; }
    public boolean cardinalActivationObserved() { return cardinalActivationObserved; }
    public int nonFatalOutcomeCount() { return nonFatalOutcomeCount; }
    public List<Transition> transitions() {
        return Collections.unmodifiableList(transitions);
    }
    public List<Capture> captures() {
        return Collections.unmodifiableList(captures);
    }
    public List<TesseraCardinalLabContract.StepApplyResult> stepApplyResults() {
        return Collections.unmodifiableList(stepApplyResults);
    }

    public String compactStatus() {
        return status.name() + " · " + captures.size() + "/" + activePlanLength()
            + (reason.isEmpty() ? "" : " · " + reason);
    }

    public String resultText() {
        StringBuilder out = new StringBuilder(24 * 1024);
        out.append("SOLUM SENSUS FOLIAGE ONE-BUTTON TEST\n\n")
            .append("SCHEMA: ").append(SCHEMA).append('\n')
            .append("RESULT: ").append(result.name()).append('\n')
            .append("REASON: ").append(reason).append('\n')
            .append("PRIMARY FAILURE: ").append(primaryFailure).append('\n')
            .append("PRIMARY DETAIL: ").append(primaryDetail).append('\n')
            .append("PRIMARY OWNER: ").append(primaryOwner).append('\n')
            .append("SECONDARY RESTORE RESULT: ")
                .append(secondaryRestoreResult).append('\n')
            .append("PERFORMANCE EVIDENCE: ").append(performanceEvidenceStatus).append('\n')
            .append("SELECTOR CAUSAL: ").append(selectorCausalStatus).append('\n')
            .append("DREAM RUNTIME PROOF: ").append(dreamRuntimeProofStatus).append('\n')
            .append("CARDINAL ACTIVATION OBSERVED: ")
                .append(cardinalActivationObserved).append('\n')
            .append("NON-FATAL OUTCOMES: ").append(nonFatalOutcomeCount).append('\n')
            .append("STEP APPLY RESULTS: ").append(stepApplyResults.size()).append('\n')
            .append("TEST START EPOCH MS: ").append(testStartEpochMs).append('\n')
            .append("TEST END EPOCH MS: ").append(testEndEpochMs).append('\n')
            .append("ELAPSED MS: ").append(elapsedMs()).append('\n')
            .append("LAST PROGRESS EPOCH MS: ").append(lastProgressEpochMs).append('\n')
            .append("TERMINAL STATE: ").append(terminalState).append('\n')
            .append("BUILD ID: ").append(precheck.buildId).append('\n')
            .append("APK SHA256: ").append(precheck.apkSha256).append('\n')
            .append("SESSION ID: ").append(precheck.sessionId).append('\n')
            .append("FILAMENT VERSION: ").append(precheck.filamentVersion).append('\n')
            .append("SCENE: ").append(precheck.scene).append('\n')
            .append("RENDER SCALE: ").append(format(precheck.actualRenderScale)).append('\n')
            .append("TEXTURE TIER: ").append(precheck.vegetationTextureTier).append('\n')
            .append("VEGETATION: ").append(precheck.logicalPopulation)
            .append(" (grass=").append(precheck.grassPopulation)
            .append(", flowers=").append(precheck.flowerPopulation).append(")\n")
            .append("INTERACTION: ").append(!gameplayRelevantPlan ? "NOT_APPLICABLE" :
                interactionDetail.startsWith("NOT_APPLICABLE") ? "NOT_APPLICABLE" :
                interactionPassed ? "PASS" : "FAIL")
            .append(" · protected=").append(interactionProtectedChunks)
            .append(" required=").append(interactionPromotionRequired)
            .append(" performed=").append(interactionPromotionsPerformed)
            .append(" failures=").append(interactionPromotionFailures)
            .append(" · ").append(interactionDetail).append('\n')
            .append("RESTORE: ").append(runtimeRestored ? "PASS" : "FAIL")
            .append(" · ").append(runtimeRestoreDetail).append("\n\n")
            .append("STATE | BRACKET | FPS | GPU p50/p95/p99(n) | MAIN p50/p95/p99(n) | ")
            .append("STRUCTURE p50/p95/p99(n) | PSS KB | DOMAIN | SOURCE/MID | ")
            .append("FRUSTUM/OCCLUSION/UNCERTAIN | REMOVED % | VALIDATION\n");
        for (Capture capture : captures) {
            out.append(capture.scenario).append(" | ")
                .append(capture.bracketRole).append(" | ")
                .append(format(capture.presentedFps)).append(" | ")
                .append(format(capture.gpuFrameP50Ms)).append('/')
                .append(format(capture.gpuFrameP95Ms)).append('/')
                .append(format(capture.gpuFrameP99Ms)).append('(')
                .append(capture.gpuFrameSamples).append(") | ")
                .append(format(capture.mainColorP50Ms)).append('/')
                .append(format(capture.mainColorP95Ms)).append('/')
                .append(format(capture.mainColorP99Ms)).append('(')
                .append(capture.mainColorSamples).append(") | ")
                .append(format(capture.structureP50Ms)).append('/')
                .append(format(capture.structureP95Ms)).append('/')
                .append(format(capture.structureP99Ms)).append('(')
                .append(capture.structureSamples).append(") | ")
                .append(capture.processPssKb).append(" | ")
                .append(capture.cameraDomain).append(" | ")
                .append(capture.sourceGroups).append('/')
                .append(capture.clusterGroups).append(" | ")
                .append(capture.frustumSkippedClusters).append('/')
                .append(capture.occlusionSkippedClusters).append('/')
                .append(capture.uncertainRenderedClusters).append(" | ")
                .append(format(capture.removedPercent)).append(" | ")
                .append(capture.validation).append('\n');
        }
        out.append("\nSTEP APPLY TRUTH\n");
        for (TesseraCardinalLabContract.StepApplyResult apply : stepApplyResults) {
            out.append(apply.toJson()).append('\n');
        }
        out.append("\nBANDWIDTH: UNKNOWN — no exact target-device bandwidth counter in R22.\n")
            .append("ACCEPT POLICY: automatic ACCEPT is forbidden; a valid numeric proof ends ")
            .append("at VISUAL_REVIEW_REQUIRED.\n");
        return out.toString();
    }

    private String validatePrecheck(Precheck value) {
        if (emptyOrUnknown(value.buildId) || !isSha256(value.apkSha256)
                || emptyOrUnknown(value.sessionId)) {
            return "INVALID_BUILD_IDENTITY";
        }
        if (!FILAMENT_AUTHORITY.equals(value.filamentVersion)) {
            return "INVALID_FILAMENT_VERSION";
        }
        if (emptyOrUnknown(value.scene) || "none".equalsIgnoreCase(value.scene)) {
            return "INVALID_SCENE";
        }
        if (!Float.isFinite(value.actualRenderScale)
                || value.actualRenderScale <= 0.0f) {
            return "INVALID_RENDER_SCALE";
        }
        if (value.logicalPopulation != 26719 || value.grassPopulation != 21207
                || value.flowerPopulation != 5512) {
            return "INVALID_VEGETATION_POPULATION";
        }
        if (!value.proofReady || !value.clusterAssetsPackaged
                || !value.clusterRenderablesAvailable) {
            return "INVALID_CLUSTER_PATH";
        }
        if (!value.selectorAvailable) return "INVALID_SELECTOR";
        if (!value.diagnosticsIdentityCurrent) {
            return "INVALID_BUILD_IDENTITY";
        }
        return "PASS";
    }

    private String validateCapture(Capture value, String[] expected) {
        if (!expected[0].equals(value.stepId)
                || !expected[1].equals(value.scenario)
                || !expected[2].equals(value.bracketRole)) {
            return "INVALID_CAPTURE_SEQUENCE";
        }
        if (!precheck.buildId.equals(value.buildId)
                || !precheck.apkSha256.equals(value.apkSha256)) {
            return "INVALID_BUILD_IDENTITY";
        }
        boolean playerScenario = "PLAYER_MOTION".equals(value.scenario)
            || "CAMERA_PLAYER_MOTION".equals(value.scenario);
        if (playerScenario && (!value.cameraTruthAvailable
                || !"none".equals(value.cameraTruthMissingFields)
                || value.unsafeFramingSamples != 0
                || value.offscreenSamples != 0
                || !value.cameraFramingValid
                || !value.characterVisible || !value.followCameraActual
                || !Double.isFinite(value.characterScreenX)
                || !Double.isFinite(value.characterScreenY)
                || !Double.isFinite(value.cameraDistance)
                || value.cameraDistance <= 0.0)) {
            return "STAGE_NOT_MEASURED_CAMERA_FRAMING";
        }
        if (!value.oneTapComplete || !value.contextMatches
                || !value.motionContextValid) {
            return "STAGE_NOT_MEASURED_CAPTURE_CONTEXT";
        }
        if (!Double.isFinite(value.measurementSeconds)
                || value.measurementSeconds <= 0.0
                || value.minimumPresentedFrameTarget <= 0
                || value.measuredPresented < value.minimumPresentedFrameTarget
                || !"TARGET_PRESENTED_AND_PENDING_DRAIN_COMPLETE".equals(
                    value.measurementTargetStatus)) {
            return "PERFORMANCE_UNSTABLE_CAPTURE_SAMPLE_TARGET";
        }
        if (!Float.isFinite(value.renderScale)
                || !Float.isFinite(precheck.actualRenderScale)
                || Math.abs(value.renderScale - precheck.actualRenderScale) > 0.001f) {
            return "INVALID_RENDER_SCALE_MISMATCH";
        }
        String optionalMeasurementStatus = !Double.isFinite(value.presentedFps)
            ? "NOT_MEASURED_PRESENTED_FPS" : "PASS";
        if (!Double.isFinite(value.gpuFrameP50Ms)
                || !Double.isFinite(value.gpuFrameP95Ms)
                || !Double.isFinite(value.gpuFrameP99Ms)
                || value.gpuFrameSamples <= 0
                || value.gpuFrameP50Ms <= 0.0 || value.gpuFrameP95Ms <= 0.0
                || value.gpuFrameP99Ms <= 0.0) {
            optionalMeasurementStatus = "NOT_MEASURED_GPU_QUERY";
        }
        if (!value.cleanCaptureContract || value.receiptPublishCount != 0L
                || value.receiptAtomicFileNanos != 0L
                || value.receiptMediaStoreNanos != 0L) {
            return "INVALID_BENCHMARK_IO_CONTAMINATION";
        }
        if (value.forceMidDiagnostic || !value.performanceEligible) {
            return "INVALID_FORCE_MID_NOT_PERFORMANCE_EVIDENCE";
        }
        int totalGroups = value.sourceGroups + value.clusterGroups;
        if (emptyOrUnknown(value.cameraDomain)
                || value.frustumSkippedClusters < 0
                || value.occlusionSkippedClusters != 0
                || value.uncertainRenderedClusters < 0
                || value.frustumSkippedClusters + value.uncertainRenderedClusters
                    != totalGroups
                || value.sceneMembershipTrianglesSkipped < 0L
                || value.submittedTriangleWorkRemoved
                    != value.sourceBaselineTriangles
                        - value.sourceActuallySubmittedTriangles
                        - value.clusterSubmittedTriangles
                || value.candidateTriangleWorkAdded
                    != value.clusterSubmittedTriangles) {
            return "INVALID_VISIBILITY_OR_WORK_ACCOUNTING";
        }
        boolean candidate = "CANDIDATE_B".equals(value.bracketRole)
            || "DYNAMIC_D0".equals(value.bracketRole)
            || "FROZEN_F".equals(value.bracketRole)
            || "DYNAMIC_D1".equals(value.bracketRole);
        if (!candidate) {
            if (!"MEADOW_REP_BASELINE_R22".equals(value.representationRequested)
                    || !"MEADOW_REP_BASELINE_R22".equals(
                        value.representationActual)) {
                return "INVALID_BASELINE_NOT_EXACT_R22";
            }
        }
        return optionalMeasurementStatus;
    }

    private String validateCandidateActivation(Capture value) {
        if (!"MEADOW_REP_PROJECTED_ERROR_V1".equals(
                    value.representationRequested)
                || !"MEADOW_REP_PROJECTED_ERROR_V1".equals(
                    value.representationActual)) {
            return "INVALID_CANDIDATE_NOT_ACTUAL";
        }
        if (value.clusterGroups <= 0
                || value.sourceTrianglesNotSubmitted <= 0L
                || value.removedPercent <= 0.0
                || value.clusterSubmittedTriangles <= 0L) {
            return "NOT_APPLICABLE_NO_ACTIVATION_AT_THIS_PROBE";
        }
        long representedGroups = 0L;
        for (long count : value.representationGroupsSelected) {
            if (count < 0L) return "INVALID_REPRESENTATION_DISTRIBUTION";
            representedGroups += count;
        }
        if (representedGroups != value.clusterGroups
                || value.uncertainRenderedClusters <= 0) {
            return "INVALID_REPRESENTATION_DISTRIBUTION";
        }
        if (value.failClosedFallbacks > 0L) {
            return "CARDINAL_FALLBACK_CONTAMINATED";
        }
        return "PASS";
    }

    private String validatePerformanceEvidence() {
        int pairedMatrixLength = gameplayRelevantPlan ? 12 : 3;
        for (int index = 0; index < pairedMatrixLength; index += 3) {
            Capture a0 = captures.get(index);
            Capture b = captures.get(index + 1);
            Capture a1 = captures.get(index + 2);
            if (!evidenceCapture(a0) || !evidenceCapture(b) || !evidenceCapture(a1)) {
                return "PERFORMANCE_UNSTABLE_PARTIAL_STAGE_EVIDENCE";
            }
            if (!same(a0.stageHash, b.stageHash, a1.stageHash)
                    || !same(a0.settingsHash, b.settingsHash, a1.settingsHash)) {
                return "INVALID_SCENE_OR_SETTINGS_MISMATCH";
            }
            if (!comparableSamples(a0.gpuFrameSamples, b.gpuFrameSamples)
                    || !comparableSamples(a1.gpuFrameSamples, b.gpuFrameSamples)
                    || !comparableOptionalSamples(
                        a0.mainColorSamples, b.mainColorSamples, a1.mainColorSamples)
                    || !comparableOptionalSamples(
                        a0.structureSamples, b.structureSamples, a1.structureSamples)) {
                return "PERFORMANCE_RESULT_UNSTABLE_QUERY_COVERAGE_" + a0.scenario;
            }
        }
        return "MEASURED_NO_AUTOMATIC_PERFORMANCE_CLAIM";
    }

    private String validateSelectorCausalEvidence() {
        if (!gameplayRelevantPlan || captures.size() < 15) return "NOT_RUN";
        Capture d0 = captures.get(12);
        Capture frozen = captures.get(13);
        Capture d1 = captures.get(14);
        if (!evidenceCapture(d0) || !evidenceCapture(frozen)
                || !evidenceCapture(d1)) {
            return "STAGE_NOT_MEASURED_SELECTOR_CAUSAL";
        }
        if (!d0.membershipSetHash.equals(frozen.membershipSetHash)
                || !d0.membershipSetHash.equals(d1.membershipSetHash)) {
            return "INVALID_EXPERIMENT_MEMBERSHIP_CHANGED";
        }
        if (!d0.membershipHashStable || !frozen.membershipHashStable
                || !d1.membershipHashStable) {
            return "INVALID_EXPERIMENT_MEMBERSHIP_CHANGED_DURING_BRACKET";
        }
        if (!frozen.selectorFrozen || frozen.selectorFrozenBypassCalls <= 0L
                || frozen.selectorEvalCalls != 0L
                || frozen.membershipApplyCalls != 0L
                || frozen.sceneAddCount != 0L || frozen.sceneRemoveCount != 0L) {
            return "INVALID_FROZEN_SELECTOR_CONTRACT";
        }
        return "CAPTURED_CAUSAL_INTERPRETATION_PENDING_DEVICE_DATA";
    }

    private String validateDreamRuntimeProof() {
        if (!gameplayRelevantPlan || captures.size() < 17) return "NOT_RUN";
        Capture off = captures.get(15);
        Capture on = captures.get(16);
        if (!evidenceCapture(off) || !evidenceCapture(on)) {
            return "STAGE_NOT_MEASURED_DREAM_PAIR";
        }
        boolean different = !off.dreamActual.equals(on.dreamActual)
            || off.dreamCoefficientHash != on.dreamCoefficientHash
            || off.dreamAppliedRevision != on.dreamAppliedRevision
            || off.dreamOutputRevision != on.dreamOutputRevision
            || off.dreamParameterFingerprint != on.dreamParameterFingerprint
            || off.dreamParameterRevision != on.dreamParameterRevision;
        return different && "false".equals(off.dreamActual)
                && "true".equals(on.dreamActual)
                && off.dreamParameterFingerprint != Long.MIN_VALUE
                && on.dreamParameterFingerprint != Long.MIN_VALUE
                && off.dreamParameterFingerprint != on.dreamParameterFingerprint
            ? "RUNTIME_STATE_DISTINCT_COST_CAPTURED_DEVICE_VISUAL_PENDING"
            : "DREAM_RUNTIME_PROOF_FAIL";
    }

    private static boolean comparableSamples(int left, int right) {
        if (left <= 0 || right <= 0) return false;
        int maximum = Math.max(left, right);
        int minimum = Math.min(left, right);
        return minimum * 100 >= maximum * 80;
    }

    private static boolean comparableOptionalSamples(int a0, int b, int a1) {
        if (a0 == 0 && b == 0 && a1 == 0) return true;
        return comparableSamples(a0, b) && comparableSamples(a1, b);
    }

    private int activePlanLength() { return PLAN.length; }

    private static boolean isFatalValidation(String value) {
        if (value == null || "PASS".equals(value)) return false;
        return TesseraCardinalLabContract.terminatesMatrix(
            TesseraCardinalLabContract.classify(value));
    }

    private static boolean evidenceCapture(Capture value) {
        return value != null && ("PASS".equals(value.validation)
            || "NOT_MEASURED_GPU_QUERY".equals(value.validation)
            || "NOT_MEASURED_PRESENTED_FPS".equals(value.validation)
            || "CARDINAL_FALLBACK_CONTAMINATED".equals(value.validation));
    }

    private void advanceAfterCapture() {
        if (captures.size() >= activePlanLength()) {
            enter(Status.VISUAL_HOLD, "ALL_CAPTURE_EVIDENCE_COMPLETE",
                "capture_matrix_complete", "SolumSensusFoliageTestHarness", "none");
            return;
        }
        String scenario = PLAN[captures.size()][1];
        String nextRole = PLAN[captures.size()][2];
        Status next = "DYNAMIC_D0".equals(nextRole)
                || "FROZEN_F".equals(nextRole)
                || "DYNAMIC_D1".equals(nextRole) ? Status.SELECTOR_CAUSAL
            : "DREAM_OFF".equals(nextRole) || "DREAM_ON".equals(nextRole)
                ? Status.DREAM_PROOF
            : "STATIC".equals(scenario) ? Status.STATIC
            : "CAMERA_MOTION".equals(scenario) ? Status.CAMERA_MOTION
            : "CAMERA_PLAYER_MOTION".equals(scenario)
                ? Status.PLAYER_PLUS_CAMERA : Status.CHARACTER_MOTION;
        if (next != status) {
            enter(next, "MATCHED_A0_B_A1", "previous_stage_recorded",
                "TesseraDeviceProofBenchmark.SENSUS_FOLIAGE", "none");
        }
    }

    private void invalidate(String value) {
        failPrimary(safe(value), "harness_validation_failed",
            "SolumSensusFoliageTestHarness");
    }

    private void enter(Status next, String required, String actual,
            String owner, String failure) {
        long timestamp = now();
        Transition previous = currentTransition();
        if (previous != null && previous.exitEpochMs == 0L) {
            previous.exitEpochMs = timestamp;
        }
        Transition transition = new Transition();
        transition.state = next;
        transition.entryEpochMs = timestamp;
        transition.requiredCondition = safe(required);
        transition.actualCondition = safe(actual);
        transition.owner = safe(owner);
        transition.failureReason = safe(failure);
        transitions.add(transition);
        status = next;
        lastProgressEpochMs = timestamp;
    }

    private Transition currentTransition() {
        return transitions.isEmpty() ? null : transitions.get(transitions.size() - 1);
    }

    private void finishTerminal(Status terminal) {
        long timestamp = now();
        Transition current = currentTransition();
        if (current != null && current.exitEpochMs == 0L) {
            current.exitEpochMs = timestamp;
        }
        testEndEpochMs = timestamp;
        lastProgressEpochMs = timestamp;
        terminalState = terminal.name();
        if (terminal == Status.COMPLETE) status = Status.PASS;
        else status = terminal;
    }

    private static long now() { return System.currentTimeMillis(); }

    private static boolean same(String a, String b, String c) {
        return !emptyOrUnknown(a) && a.equals(b) && a.equals(c);
    }

    private static double mean(double a, double b) {
        return Double.isFinite(a) && Double.isFinite(b) ? (a + b) * 0.5
            : Double.NaN;
    }

    private static double percentGain(double reference, double candidate) {
        return reference > 0.0 && Double.isFinite(reference)
                && Double.isFinite(candidate)
            ? 100.0 * (reference - candidate) / reference : Double.NaN;
    }

    private static boolean emptyOrUnknown(String value) {
        String clean = safe(value);
        return clean.isEmpty() || "UNKNOWN".equalsIgnoreCase(clean)
            || "UNAVAILABLE".equalsIgnoreCase(clean);
    }

    private static boolean isSha256(String value) {
        return value != null && value.matches("[0-9a-fA-F]{64}");
    }

    private static String safe(String value) {
        return value == null ? "" : value.trim();
    }

    private static String format(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%.3f", value) : "N/A";
    }
}
