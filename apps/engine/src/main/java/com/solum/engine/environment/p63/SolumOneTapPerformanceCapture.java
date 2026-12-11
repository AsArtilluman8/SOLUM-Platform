package com.solum.engine.environment.p63;

import com.solum.engine.runtime.renderexperiments.PerfV3MeasurementContract;
import java.util.Arrays;
import java.util.Locale;

/**
 * Passive one-tap performance capture for the currently visible SOLUM scene.
 *
 * <p>The capture never changes stage, camera, time, weather, isolation, quality or persisted
 * controls. Android/Filament ownership stays in the Activity; this class only aggregates the
 * explicitly supplied counters and timings. Exact GPU frame/view/pass attribution is appended
 * when the pinned Filament fork exposes its asynchronous profiler API; older artifacts remain
 * explicit fail-closed rather than substituting CPU submit time.</p>
 */
public final class SolumOneTapPerformanceCapture {
    public static final String SCHEMA = "solum.one_tap_performance/v2";
    public static final long WARMUP_NANOS = 2_000_000_000L;
    public static final long MEASUREMENT_NANOS = 10_000_000_000L;
    public static final long OPT_G4_WARMUP_NANOS = 3_000_000_000L;
    public static final long OPT_G4_MEASUREMENT_NANOS = 20_000_000_000L;
    public static final long OPT_G4_MAX_WARMUP_NANOS = 20_000_000_000L;
    public static final long OPT_G4_MAX_MEASUREMENT_NANOS = 45_000_000_000L;
    public static final long OPT_G4_GPU_DRAIN_NANOS = 2_000_000_000L;
    public static final int OPT_G4_STABILITY_WINDOW_PRESENTED = 8;
    public static final int OPT_G4_MINIMUM_PRESENTED_FRAMES = 120;
    public static final float OPT_G4_WARMUP_DRIFT_LIMIT_PERCENT = 5.0f;
    public static final String PASSIVE_CAPTURE_MODE = "PASSIVE_CURRENT_STATE";
    public static final String FIXED_SCALE_CAPTURE_MODE = "FIXED_SCALE_NO_ADAPTATION";
    public static final String PERF_V3_CAPTURE_MODE =
        "PERF_V3_FIXED_SCALE_NO_IO_NO_VIDEO";
    public static final String SENSUS_L0_CAPTURE_MODE =
        "SENSUS_V2_L0_FIXED_SCALE_NO_IO";
    public static final String GATE0_SOURCE_FORENSIC_CAPTURE_MODE =
        "GATE0_SOURCE_FORENSIC_FIXED_SCALE_NO_IO";
    public static final String GPU_PASS_TIMING_STATUS =
        "UNAVAILABLE_PINNED_FILAMENT_AAR_HAS_NO_JNI_TIMESTAMP_QUERY_API";
    // 90 s at 90 Presented FPS is 8,100 samples. Keep the measured window allocation-free and
    // large enough for the complete PERF V3 contract instead of silently truncating at 2,048.
    private static final int MAX_SAMPLES = 8192;

    public static final class ContextSnapshot {
        public String buildId = "UNKNOWN";
        public String installedApkSha256 = "UNKNOWN";
        public String stagePath = "none";
        public String stageHash = "UNKNOWN";
        public String stageHashStatus = "UNKNOWN";
        public String stageKind = "unknown";
        public int stageRenderableCount;
        public String settingsHash = "UNKNOWN";
        public String cameraHash = "UNKNOWN";
        /** Stable proof state, deliberately excluding an expected moving camera/character pose. */
        public String proofStableContextHash = "NOT_TESSERA_PROOF";
        /** Expected renderer output, kept separate from invariant test inputs. */
        public String proofOutputContextHash = "NOT_TESSERA_PROOF";
        /** Exact pose/camera state armed at the capture epoch for matched-control validation. */
        public String proofMotionStartHash = "NOT_TESSERA_PROOF";
        public String requestedIsolation = "unknown";
        public String actualIsolation = "unknown";
        public String actualPassSet = "unknown";
        public String weather = "unknown";
        public float timeOfDay;
        public boolean timePaused;
        public boolean timeTransitioning;
        public String quality = "unknown";
        public String dynamicResolutionPolicy = "unknown";
        public boolean dynamicResolutionHomogeneousRequested;
        public String dynamicResolutionPolicyActual = "unknown";
        public boolean dynamicResolutionHomogeneousActual;
        public int sceneEntityCount;
        public int sceneRenderableCount;
        public int sceneLightCount;
        public int primitiveCount;
        public long renderableInstanceCount;
        public int shadowCasterCount;
        public int shadowReceiverCount;
        public int grassInstanceCount;
        public int grassTileCount;
        public int flowerInstanceCount;
        public int flowerRenderGroupCount;
        public int vegetationTextureResolution;
        public String diagnosticMode = "passive";
        public String renderOptimizationRequestedMode = "BASELINE_CURRENT";
        public String renderOptimizationActualMode = "BASELINE_CURRENT";
        public String renderOptimizationGovernorState = "DISABLED";
        public boolean renderOptimizationOutputChanged;
        public boolean renderOptimizationBaselineRestored = true;
        public String renderOptimizationFallbackReason = "none";
        public String renderOptimizationStatus = "not_wired";
        public boolean taaFeedbackDiscriminatorActive;
        public float taaFeedbackRequested = 0.08f;
        public float taaFeedbackActual = 0.08f;
        public String taaHistoryRequestedMode = "LEGACY_008";
        public String taaHistoryActualMode = "LEGACY_008";
        public long taaFeedbackHistoryClearCount;
        public String taaFeedbackStatus = "current_profile_0_08";
        public boolean diagnosticGrassVisible = true;
        public boolean diagnosticFlowersVisible = true;
        public boolean diagnosticAoEnabled;
        public boolean diagnosticShadowsEnabled;
        public String diagnosticAoApplyStatus = "passive";
        public String diagnosticShadowsApplyStatus = "passive";
        public int visibleGrassInstanceCount;
        public int visibleFlowerInstanceCount;
        public long grassSourceTriangleCount;
        public long flowerSourceTriangleCount;
        public long visibleVegetationSourceTriangleCount;
        public String diagnosticVegetationMode = "CURRENT";
        public String runtimeVegetationMaterialTier = "EXACT";
        public String tesseraVegetationImportanceStatus = "INACTIVE";
        public int tesseraVegetationExactGroups;
        public int tesseraVegetationMobileGroups;
        public int tesseraVegetationMaskedGroups;
        public int tesseraVegetationOpaqueGroups;
        public long tesseraVegetationImportanceRevision;
        public long tesseraVegetationMaterialSwitches;
        public boolean diagnosticDoubleSided = true;
        public String diagnosticVegetationReadbackStatus = "passive";
        public int diagnosticActiveMaterialCount;
        public String diagnosticMaterialHandleFingerprint = "UNKNOWN";
        public float diagnosticMaskThresholdMinimum = Float.NaN;
        public float diagnosticMaskThresholdMaximum = Float.NaN;
        public long environmentRevision;
        public long postStateRevision;
        public long indirectLightRevision;
        public String cloudStateFingerprint = "UNKNOWN";
        public String logicalContentFingerprint = "UNKNOWN";
    }

    public static final class CounterSnapshot {
        public long callbacks;
        public long presented;
        public long skipped;
        public long cloudFrames;
        public long cloudPreMainAttempts;
        public long cloudPreMainComplete;
        public long cloudPreMainFailures;
        public long postPresentAttempts;
        public long postPresentComplete;
        public long postPresentSkippedMain;
        public long postPresentSkippedNoConsumer;
        public long lightFrames;
        public long lightWrites;
        public long lightSkips;
        public long skyWrites;
        public long skySkips;
        public long playTransformWrites;
        public long playTransformSkips;
        public long audioWrites;
        public long audioSkips;
        public long vfxPresentedUpdates;
        public long vfxBackendFrames;
        public long vfxBackendDispatches;
        public long vfxUploadSubmissions;
        public long vfxFenceReleases;
        public long vfxBackpressureFrames;
        public long vfxFenceErrors;
        public long vfxVisibilityWrites;
        public long vfxVisibilitySkips;
        public long vfxMaterialWrites;
        public long vfxMaterialSkips;
        public long vfxGeometryWrites;
        public long vfxGeometrySkips;
        public long vfxBoundsWrites;
        public long vfxBoundsSkips;
        public long cloudDensitySubmitCalls;
        public long cloudDensitySubmitNanos;
        public long cloudLightingSubmitCalls;
        public long cloudLightingSubmitNanos;
        public long cloudReconstructSubmitCalls;
        public long cloudReconstructSubmitNanos;
        public long cloudTemporalResetCount;
        public long cloudPrepassReuseCount;
        public long cloudFrequencyUpdateCount;
        public long cloudFrequencyReuseCount;
        public long cloudFrequencyForcedUpdateCount;
        public long cloudFrequencyFailedUpdateCount;
        public long cloudUniformWrites;
        public long cloudUniformSkips;
        public long environmentRevision;
        public long postStateRevision;
        public long indirectLightRevision;
        public long indirectLightUpdateCount;
        public long vegetationInteractionUpdates;
        public long sunLensFlareUpdates;
        public long sunLensFlareSubmitted;
        public long celestialVisibilityRenders;
        public long celestialVisibilityCameraReuses;
        public long sensusSelectorEvalCalls;
        public long sensusSelectorEvalNanos;
        public long sensusSnapshotBuildCalls;
        public long sensusSnapshotBuildNanos;
        public long sensusSelectorFrozenBypassCalls;
        public long sensusMembershipApplyCalls;
        public long sensusMembershipApplyNanos;
        public long sensusSceneAddCount;
        public long sensusSceneAddNanos;
        public long sensusSceneRemoveCount;
        public long sensusSceneRemoveNanos;
        public long receiptPublishCount;
        public long receiptDeferredCount;
        public long receiptBytes;
        public long receiptAtomicFileNanos;
        public long receiptMediaStoreNanos;
        public long dreamIndirectBuildCount;
        public long dreamIndirectSetCount;
        public long dreamIndirectDestroyCount;
        public long dreamIndirectCpuNanos;
        public long gate0SourceCleanFrames;
        public long gate0FieldInitCalls;
        public long gate0FieldCloneCreateCount;
        public long gate0FieldSyncCalls;
        public long gate0FieldTransformWrites;
        public long gate0FieldBoneUpdateCalls;
        public long gate0FieldSelectorCalls;
        public long gate0SensusWorkUnitsVisited;
        public long gate0SensusOcclusionCalls;
        public long gate0TesseraCalls;
        public long gate0CandidateJniCalls;
        public long gate0CandidateSceneAdds;
        public long gate0CandidateSceneRemoves;
        public long gate0DiagnosticHeavyOps;
    }

    public static final class SystemSnapshot {
        public long systemTotalBytes = -1L;
        public long systemAvailableBytes = -1L;
        public long systemThresholdBytes = -1L;
        public boolean systemLowMemory;
        public String systemMemoryStatus = "unavailable";
        public long javaHeapUsedBytes = -1L;
        public long javaHeapCommittedBytes = -1L;
        public long javaHeapMaxBytes = -1L;
        public long nativeHeapAllocatedBytes = -1L;
        public long nativeHeapSizeBytes = -1L;
        public long nativeHeapFreeBytes = -1L;
        public long processPssKb = -1L;
        public long processRssKb = -1L;
        public long processPrivateDirtyKb = -1L;
        public long processPrivateCleanKb = -1L;
        public long processSharedDirtyKb = -1L;
        public long processSharedCleanKb = -1L;
        public String processMemoryStatus = "unavailable";
        public long runtimeMappedBytes;
        public long runtimeReadBytes;
        public long runtimeKnownUploadBytes;
        public long vegetationSourceReadBytes;
        public long vegetationKnownUploadBytes;
        public long vegetationLogicalPayloadBytes;
        public long runtimeResidentCacheBytes = -1L;
        public long runtimeDecodeScratchBytes = -1L;
        public String runtimeMemoryStatus = "unavailable";
        public int thermalStatus = -1;
        public String thermalStatusSource = "unavailable";
        /** Wall time of this on-demand snapshot only; never sampled in ordinary rendering. */
        public long samplingDurationNs = -1L;
        public long gcCount = -1L;
        public long gcTimeNs = -1L;
    }

    public static final class FrameTiming {
        public long callbackFrameId;
        public long presentedFrameId;
        public long monotonicFrameStartNs;
        public long monotonicFrameEndNs;
        public boolean presented;
        public long selectorRevisionBefore;
        public long selectorRevisionAfter;
        public long sourceToClusterTransitions;
        public long clusterToSourceTransitions;
        public long visibilitySkipToRenderTransitions;
        public long visibilityRenderToSkipTransitions;
        public long sceneAddCount;
        public long sceneRemoveCount;
        public float totalCallbackMs;
        public float clockMs;
        public float playMs;
        public float cameraSyncMs;
        public float environmentUpdateMs;
        public float characterMs;
        public float cloudPreMainMs;
        public float modelViewerRenderMs;
        public float vfxAfterPresentedMs;
        public float postPresentMs;
        public float selectorEvalMs;
        public float snapshotBuildMs;
        public float membershipApplyMs;
        public float sceneAddMs;
        public float sceneRemoveMs;
        public float sceneAddMaxMs;
        public float sceneRemoveMaxMs;
        public float asyncUpdateLoadMs;
        public float populateSceneMs;
        public float beginFrameMs;
        public float cloudSubmitMs;
        public float mainRenderSubmitMs;
        public float endFrameMs;
        public boolean membershipHashValid;
        public long membershipSetHash;
    }

    private static final class Samples {
        private final float[] values = new float[MAX_SAMPLES];
        private int count;
        private double sum;
        private float max;

        void add(float value) {
            if (!Float.isFinite(value) || value < 0.0f) return;
            if (count >= values.length) return;
            values[count++] = value;
            sum += value;
            max = Math.max(max, value);
        }

        float mean() {
            return count <= 0 ? 0.0f : (float)(sum / count);
        }

        float percentile(float fraction) {
            if (count <= 0) return 0.0f;
            float[] copy = Arrays.copyOf(values, count);
            Arrays.sort(copy);
            int index = Math.min(copy.length - 1,
                Math.max(0, (int)Math.ceil(copy.length * fraction) - 1));
            return copy[index];
        }

        int count() { return count; }
        float max() { return max; }

        float value(int index) {
            return index >= 0 && index < count ? values[index] : Float.NaN;
        }

        float windowMedian(int start, int length) {
            if (start < 0 || length <= 0 || start + length > count) return 0.0f;
            float[] copy = Arrays.copyOfRange(values, start, start + length);
            Arrays.sort(copy);
            int middle = copy.length / 2;
            return (copy.length & 1) == 0
                ? (copy[middle - 1] + copy[middle]) * 0.5f : copy[middle];
        }
    }

    private static final class LongSamples {
        private final long[] values = new long[MAX_SAMPLES];
        private int count;
        private long min = Long.MAX_VALUE;
        private long max = Long.MIN_VALUE;

        void add(long value) {
            if (value < 0L) return;
            if (count >= values.length) return;
            values[count++] = value;
            min = Math.min(min, value);
            max = Math.max(max, value);
        }

        long percentile(float fraction) {
            if (count <= 0) return 0L;
            long[] copy = Arrays.copyOf(values, count);
            Arrays.sort(copy);
            int index = Math.min(copy.length - 1,
                Math.max(0, (int)Math.ceil(copy.length * fraction) - 1));
            return copy[index];
        }

        int count() { return count; }
        long min() { return count <= 0 ? 0L : min; }
        long max() { return count <= 0 ? 0L : max; }

        void reset() {
            count = 0;
            min = Long.MAX_VALUE;
            max = Long.MIN_VALUE;
            Arrays.fill(values, 0L);
        }
    }

    private final Samples acceptedIntervalsMs = new Samples();
    private final Samples warmupAcceptedIntervalsMs = new Samples();
    private final Samples callbackMs = new Samples();
    private final Samples clockMs = new Samples();
    private final Samples playMs = new Samples();
    private final Samples cameraSyncMs = new Samples();
    private final Samples environmentUpdateMs = new Samples();
    private final Samples characterMs = new Samples();
    private final Samples cloudPreMainMs = new Samples();
    private final Samples modelViewerRenderMs = new Samples();
    private final Samples vfxAfterPresentedMs = new Samples();
    private final Samples postPresentMs = new Samples();
    private final Samples selectorEvalMs = new Samples();
    private final Samples snapshotBuildMs = new Samples();
    private final Samples membershipApplyMs = new Samples();
    private final Samples sceneAddMs = new Samples();
    private final Samples sceneRemoveMs = new Samples();
    private final Samples sceneAddMaxMs = new Samples();
    private final Samples sceneRemoveMaxMs = new Samples();
    private final Samples asyncUpdateLoadMs = new Samples();
    private final Samples populateSceneMs = new Samples();
    private final Samples beginFrameMs = new Samples();
    private final Samples cloudSubmitMs = new Samples();
    private final Samples mainRenderSubmitMs = new Samples();
    private final Samples endFrameMs = new Samples();
    private static final int FRAME_RECORD_CAPACITY = 4096;
    private final long[] frameRecordCallbackId = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordPresentedId = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordStartNs = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordEndNs = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSelectorRevisionBefore =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSelectorRevisionAfter =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordMembershipHash = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSourceToClusterDelta =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordClusterToSourceDelta =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSkipToRenderDelta =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordRenderToSkipDelta =
        new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSceneAddDelta = new long[FRAME_RECORD_CAPACITY];
    private final long[] frameRecordSceneRemoveDelta = new long[FRAME_RECORD_CAPACITY];
    private final float[][] frameRecordCpuMs = new float[13][FRAME_RECORD_CAPACITY];
    private int frameRecordCount;
    private long frameRecordOverflow;
    private long frameRecordPreviousSourceToCluster;
    private long frameRecordPreviousClusterToSource;
    private long frameRecordPreviousSkipToRender;
    private long frameRecordPreviousRenderToSkip;
    private long frameRecordPreviousSceneAdd;
    private long frameRecordPreviousSceneRemove;
    private boolean frameRecordPreviousValid;
    private final Samples androidTotalMs = new Samples();
    private final Samples androidGpuMs = new Samples();
    private final Samples androidDrawMs = new Samples();
    private final Samples androidSwapMs = new Samples();
    private final Samples actualDynamicScaleX = new Samples();
    private final Samples actualDynamicScaleY = new Samples();
    private final LongSamples viewportWidthPx = new LongSamples();
    private final LongSamples viewportHeightPx = new LongSamples();
    private final LongSamples internalWidthPx = new LongSamples();
    private final LongSamples internalHeightPx = new LongSamples();
    private final LongSamples internalPixels = new LongSamples();
    private final SolumDynamicRamBudget dynamicRamBudget =
        new SolumDynamicRamBudget();

    private String sessionId = "not_started";
    private String status = "not_started";
    private boolean active;
    private long startedNs;
    private long measurementStartedNs;
    private long finishedNs;
    private long lastAcceptedNs;
    private long lastWarmupAcceptedNs;
    private long measurementTargetReachedNs;
    private int measuredCallbacks;
    private int measuredPresented;
    private int measuredSkipped;
    private ContextSnapshot startContext;
    private ContextSnapshot endContext;
    private CounterSnapshot startCounters;
    private CounterSnapshot endCounters;
    private SystemSnapshot startSystem;
    private SystemSnapshot endSystem;
    private long peakJavaHeapUsedBytes;
    private long peakNativeHeapAllocatedBytes;
    private long peakProcessPssKb;
    private long peakProcessRssKb;
    private long peakProcessPrivateDirtyKb;
    private long minimumSystemAvailableBytes;
    private long maximumSystemAvailableBytes;
    private int systemSampleCount;
    private long systemSamplingTotalNs;
    private long systemSamplingWorstNs;
    private int minimumThermalStatus;
    private int maximumThermalStatus;
    private boolean lowMemoryObserved;
    private String gpuPassTimingStatus = GPU_PASS_TIMING_STATUS;
    private String filamentGpuProfileJson = "";
    private String captureMode = PASSIVE_CAPTURE_MODE;
    private long configuredWarmupNanos = WARMUP_NANOS;
    private long configuredMeasurementNanos = MEASUREMENT_NANOS;
    private boolean measurementBaselineClaimed;
    private String warmupStabilityStatus = "NOT_APPLICABLE";
    private float warmupOlderMedianMs;
    private float warmupNewerMedianMs;
    private float warmupMedianDriftPercent;
    private String measurementTargetStatus = "NOT_APPLICABLE";
    private int membershipHashSamples;
    private long membershipHashFirst;
    private long membershipHashLast;
    private long membershipHashChanges;

    public synchronized void start(
            String requestedSessionId,
            long nowNs,
            ContextSnapshot context,
            CounterSnapshot counters,
            SystemSnapshot system) {
        start(requestedSessionId, nowNs, context, counters, system,
            PASSIVE_CAPTURE_MODE, WARMUP_NANOS, MEASUREMENT_NANOS);
    }

    public synchronized void start(
            String requestedSessionId,
            long nowNs,
            ContextSnapshot context,
            CounterSnapshot counters,
            SystemSnapshot system,
            String requestedCaptureMode,
            long warmupNanos,
            long measurementNanos) {
        if (warmupNanos < 0L || measurementNanos <= 0L) {
            throw new IllegalArgumentException("invalid_capture_window");
        }
        resetSamples();
        sessionId = safe(requestedSessionId);
        captureMode = safe(requestedCaptureMode);
        configuredWarmupNanos = warmupNanos;
        configuredMeasurementNanos = measurementNanos;
        status = "warming_up";
        active = true;
        startedNs = nowNs;
        measurementStartedNs = 0L;
        finishedNs = 0L;
        lastAcceptedNs = 0L;
        lastWarmupAcceptedNs = 0L;
        measurementTargetReachedNs = 0L;
        measuredCallbacks = 0;
        measuredPresented = 0;
        measuredSkipped = 0;
        startContext = copy(context);
        endContext = copy(context);
        startCounters = copy(counters);
        endCounters = copy(counters);
        startSystem = copy(system);
        endSystem = copy(system);
        peakJavaHeapUsedBytes = -1L;
        peakNativeHeapAllocatedBytes = -1L;
        peakProcessPssKb = -1L;
        peakProcessRssKb = -1L;
        peakProcessPrivateDirtyKb = -1L;
        minimumSystemAvailableBytes = -1L;
        maximumSystemAvailableBytes = -1L;
        systemSampleCount = 0;
        systemSamplingTotalNs = 0L;
        systemSamplingWorstNs = 0L;
        minimumThermalStatus = -1;
        maximumThermalStatus = -1;
        lowMemoryObserved = false;
        dynamicRamBudget.reset();
        recordSystemSample(system);
        gpuPassTimingStatus = GPU_PASS_TIMING_STATUS;
        filamentGpuProfileJson = "";
        measurementBaselineClaimed = false;
        warmupStabilityStatus = fixedScaleCapture()
            ? "WARMING_UP_PRESENTED_INTERVALS" : "FIXED_DURATION";
        warmupOlderMedianMs = 0.0f;
        warmupNewerMedianMs = 0.0f;
        warmupMedianDriftPercent = Float.NaN;
        measurementTargetStatus = fixedScaleCapture()
            ? "WAITING_FOR_" + minimumPresentedFrames()
                + "_PRESENTED_FRAMES" : "FIXED_DURATION";
        membershipHashSamples = 0;
        membershipHashFirst = 0L;
        membershipHashLast = 0L;
        membershipHashChanges = 0L;
    }

    public synchronized void setFilamentGpuProfile(String timingStatus, String profileJson) {
        gpuPassTimingStatus = safe(timingStatus);
        String candidate = profileJson == null ? "" : profileJson.trim();
        filamentGpuProfileJson = isJsonObject(candidate) ? candidate : "";
    }

    public synchronized void cancel(String reason) {
        if (!active) return;
        active = false;
        status = "cancelled_" + safe(reason);
        finishedNs = System.nanoTime();
    }

    /** Returns true exactly once when this frame completes the passive capture. */
    public synchronized boolean recordFrame(
            long nowNs,
            boolean presented,
            FrameTiming timing,
            ContextSnapshot context,
            CounterSnapshot counters,
            SystemSnapshot system,
            float actualScaleX,
            float actualScaleY,
            int viewportWidth,
            int viewportHeight) {
        if (!active) return false;
        if (system != null) recordSystemSample(system);
        long elapsed = Math.max(0L, nowNs - startedNs);
        if (measurementStartedNs == 0L) recordWarmupPresented(nowNs, presented);
        if (measurementStartedNs == 0L) {
            if (!fixedScaleCapture()
                    && elapsed >= configuredWarmupNanos) {
                measurementBaselineClaimed = true;
            }
            if (!measurementBaselineClaimed) {
                status = fixedScaleCapture()
                    ? "warming_up_stability" : "warming_up";
                return false;
            }
            measurementStartedNs = nowNs;
            if (context != null) startContext = copy(context);
            if (counters != null) startCounters = copy(counters);
            if (system != null) startSystem = copy(system);
            lastAcceptedNs = 0L;
            status = "measuring";
        }

        measuredCallbacks++;
        if (presented) {
            measuredPresented++;
            recordPresentedResolution(
                actualScaleX, actualScaleY, viewportWidth, viewportHeight);
            if (lastAcceptedNs > 0L && nowNs > lastAcceptedNs) {
                acceptedIntervalsMs.add((nowNs - lastAcceptedNs) / 1_000_000.0f);
            }
            lastAcceptedNs = nowNs;
        } else {
            measuredSkipped++;
        }
        add(timing);

        long measuredElapsed = Math.max(0L, nowNs - measurementStartedNs);
        if (fixedScaleCapture()) {
            if (measuredPresented >= minimumPresentedFrames()
                    && measurementTargetReachedNs == 0L) {
                measurementTargetReachedNs = nowNs;
            }
            boolean targetComplete = measurementTargetReachedNs > 0L
                && measuredElapsed >= configuredMeasurementNanos
                && nowNs - measurementTargetReachedNs >= OPT_G4_GPU_DRAIN_NANOS;
            boolean timedOut = measuredElapsed >= maximumMeasurementNanos();
            if (!targetComplete && !timedOut) return false;
            measurementTargetStatus = targetComplete
                ? "TARGET_PRESENTED_AND_PENDING_DRAIN_COMPLETE"
                : "MAX_DURATION_INSUFFICIENT_PRESENTED_TARGET";
        } else if (measuredElapsed < configuredMeasurementNanos) {
            return false;
        }
        active = false;
        finishedNs = nowNs;
        status = measuredPresented > 0
            ? (contextMatches() ? "complete" : "complete_context_changed")
            : "complete_no_presented_frames";
        return true;
    }

    /** Supplies the exact final scene/counter/system fingerprint before export. */
    public synchronized void finishSnapshots(
            ContextSnapshot context,
            CounterSnapshot counters,
            SystemSnapshot system) {
        if (context != null) endContext = copy(context);
        if (counters != null) endCounters = copy(counters);
        if (system != null) {
            endSystem = copy(system);
            recordSystemSample(system);
        }
        if (finishedNs > 0L && measuredPresented > 0) {
            status = contextMatches() ? "complete" : "complete_context_changed";
        }
    }

    public synchronized void recordAndroidFrameMetrics(
            long nowNs, float totalMs, float gpuMs, float drawMs, float swapMs) {
        if (!active || measurementStartedNs == 0L || nowNs < measurementStartedNs) return;
        if (totalMs > 0.0f && totalMs < 1000.0f) androidTotalMs.add(totalMs);
        if (gpuMs > 0.0f && gpuMs < 1000.0f) androidGpuMs.add(gpuMs);
        if (drawMs > 0.0f && drawMs < 1000.0f) androidDrawMs.add(drawMs);
        if (swapMs > 0.0f && swapMs < 1000.0f) androidSwapMs.add(swapMs);
    }

    public synchronized boolean isActive() { return active; }
    public synchronized boolean isMeasuring() {
        return active && measurementStartedNs > 0L;
    }
    public synchronized boolean hasResult() { return finishedNs > 0L && !status.startsWith("cancelled_"); }
    public synchronized String getSessionId() { return sessionId; }
    public synchronized String getStatus() { return status; }

    private boolean fixedScaleCapture() {
        return FIXED_SCALE_CAPTURE_MODE.equals(captureMode)
            || PERF_V3_CAPTURE_MODE.equals(captureMode)
            || SENSUS_L0_CAPTURE_MODE.equals(captureMode)
            || GATE0_SOURCE_FORENSIC_CAPTURE_MODE.equals(captureMode);
    }

    private int minimumPresentedFrames() {
        if (GATE0_SOURCE_FORENSIC_CAPTURE_MODE.equals(captureMode)) {
            return 60;
        }
        if (SENSUS_L0_CAPTURE_MODE.equals(captureMode)) {
            return SolumPerformanceProbePackV1.MIN_GPU_FRAME_SAMPLES;
        }
        return PERF_V3_CAPTURE_MODE.equals(captureMode)
            ? PerfV3MeasurementContract.MIN_PRESENTED_FRAMES
            : OPT_G4_MINIMUM_PRESENTED_FRAMES;
    }

    private long maximumWarmupNanos() {
        return PERF_V3_CAPTURE_MODE.equals(captureMode)
            ? Math.max(PerfV3MeasurementContract.SETTLE_NANOS,
                OPT_G4_MAX_WARMUP_NANOS)
            : OPT_G4_MAX_WARMUP_NANOS;
    }

    private long maximumMeasurementNanos() {
        if (GATE0_SOURCE_FORENSIC_CAPTURE_MODE.equals(captureMode)) {
            return 90_000_000_000L;
        }
        return PERF_V3_CAPTURE_MODE.equals(captureMode)
            ? PerfV3MeasurementContract.MAX_MEASURE_NANOS
            : OPT_G4_MAX_MEASUREMENT_NANOS;
    }
    public synchronized boolean needsMeasurementBaseline(long nowNs) {
        if (!active || measurementStartedNs != 0L || measurementBaselineClaimed) {
            return false;
        }
        long elapsed = Math.max(0L, nowNs - startedNs);
        boolean ready = fixedScaleCapture()
            ? ("PRESENTED_INTERVAL_MEDIAN_STABLE".equals(warmupStabilityStatus)
                || elapsed >= maximumWarmupNanos())
            : elapsed >= configuredWarmupNanos;
        if (!ready) return false;
        if (fixedScaleCapture()
                && !"PRESENTED_INTERVAL_MEDIAN_STABLE".equals(warmupStabilityStatus)) {
            warmupStabilityStatus = "MAX_DURATION_NOT_STABLE";
        }
        measurementBaselineClaimed = true;
        return true;
    }

    public synchronized String progressText(long nowNs) {
        if (!active) return "One-tap: " + status;
        long elapsed = Math.max(0L, nowNs - startedNs);
        if (elapsed < configuredWarmupNanos) {
            return "One-tap: прогрев " + seconds(elapsed) + "/"
                + seconds(configuredWarmupNanos) + " с";
        }
        if (measurementStartedNs == 0L) {
            return "One-tap: стабилизация " + warmupAcceptedIntervalsMs.count()
                + "/" + (OPT_G4_STABILITY_WINDOW_PRESENTED * 2);
        }
        long measured = measurementStartedNs == 0L
            ? 0L : Math.max(0L, nowNs - measurementStartedNs);
        return "One-tap: замер " + seconds(measured) + " с · presented "
            + measuredPresented + (fixedScaleCapture()
                ? "/" + minimumPresentedFrames() : "");
    }

    public synchronized String toRussianSummary() {
        long durationNs = measurementDurationNs();
        double durationSec = durationNs / 1_000_000_000.0;
        double presentedFps = durationSec <= 0.0 ? 0.0 : measuredPresented / durationSec;
        double skipRatio = measuredCallbacks <= 0 ? 0.0
            : measuredSkipped / (double)measuredCallbacks;
        long cloudDelta = delta(endCounters == null ? 0L : endCounters.cloudFrames,
            startCounters == null ? 0L : startCounters.cloudFrames);
        long presentedDelta = delta(endCounters == null ? 0L : endCounters.presented,
            startCounters == null ? 0L : startCounters.presented);
        double cloudAmplification = presentedDelta <= 0L ? 0.0
            : cloudDelta / (double)presentedDelta;
        return "SOLUM: АВТОМАТИЧЕСКИЙ ПАССИВНЫЙ ЗАМЕР\n\n"
            + "Статус: " + status + "\n"
            + "Сессия: " + sessionId + "\n"
            + "Режим разрешения: " + captureMode + "\n"
            + "Сцена/настройки не переключались: да\n"
            + "Контекст остался тем же: " + contextMatches() + "\n"
            + "Измерено: " + one((float)durationSec) + " с, callbacks="
                + measuredCallbacks + ", presented/skipped=" + measuredPresented + "/"
                + measuredSkipped + "\n"
            + "Presented FPS: " + one((float)presentedFps)
                + ", skip=" + one((float)(skipRatio * 100.0)) + "%\n"
            + "Интервал принятых кадров p50/p95/worst: "
                + one(acceptedIntervalsMs.percentile(0.50f)) + "/"
                + one(acceptedIntervalsMs.percentile(0.95f)) + "/"
                + one(acceptedIntervalsMs.max()) + " мс\n"
            + "Android общий GPU p50/p95/worst: "
                + one(androidGpuMs.percentile(0.50f)) + "/"
                + one(androidGpuMs.percentile(0.95f)) + "/"
                + one(androidGpuMs.max()) + " мс\n"
            + "CloudFrame delta/main presented delta/amplification: "
                + cloudDelta + "/" + presentedDelta + "/"
                + two((float)cloudAmplification) + "x\n"
            + "CPU submit mean/p95, мс:\n"
            + "- весь callback: " + meanP95(callbackMs) + "\n"
            + "- environment update: " + meanP95(environmentUpdateMs) + "\n"
            + "- Cloud pre-main: " + meanP95(cloudPreMainMs) + "\n"
            + "- ModelViewer render: " + meanP95(modelViewerRenderMs) + "\n"
            + "- VFX after presented: " + meanP95(vfxAfterPresentedMs) + "\n"
            + "- post-present: " + meanP95(postPresentMs) + "\n"
            + "Память PSS start/end/sampled peak: "
                + pss(startSystem) + "/" + pss(endSystem) + "/"
                + peakProcessPssKb + " KiB\n"
            + "RAM устройства available start/end/min: "
                + available(startSystem) + "/" + available(endSystem) + "/"
                + minimumSystemAvailableBytes + " bytes\n"
            + "SOLUM RSS peak/private dirty peak: "
                + peakProcessRssKb + "/" + peakProcessPrivateDirtyKb + " KiB\n"
            + "Runtime mapped/read/upload known: "
                + runtimeMapped(endSystem) + "/" + runtimeRead(endSystem) + "/"
                + runtimeUpload(endSystem) + " bytes\n"
            + "Vegetation source read/upload/logical payload: "
                + vegetationRead(endSystem) + "/" + vegetationUpload(endSystem) + "/"
                + vegetationLogical(endSystem) + " bytes (не residency)\n"
            + "Thermal start/end: " + thermal(startSystem) + "/"
                + thermal(endSystem) + "\n"
            + "RAM-класс: " + ramZone() + ", headroom=" + ramHeadroomStatus() + "\n"
            + "Стоимость RAM-замеров: " + systemSampleCount + " samples, "
                + one((float)(systemSamplingTotalNs / 1_000_000.0
                    / Math.max(1, measuredPresented))) + " ms/presented frame\n"
            + "GPU Filament frame/view/pass: " + gpuPassTimingStatus + "\n"
            + "Прогрев/цель замера: " + warmupStabilityStatus + "/"
                + measurementTargetStatus + "\n"
            + "Actual scale X/Y p50: "
                + one(actualDynamicScaleX.percentile(0.50f)) + "/"
                + one(actualDynamicScaleY.percentile(0.50f))
                + ", internal pixels p50: "
                + internalPixels.percentile(0.50f) + "\n"
            + "Важно: CPU submit не выдаётся за GPU execution time.\n";
    }

    public synchronized String toJson() {
        StringBuilder out = new StringBuilder(32768);
        long durationNs = measurementDurationNs();
        double durationSec = durationNs / 1_000_000_000.0;
        double fps = durationSec <= 0.0 ? 0.0 : measuredPresented / durationSec;
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "sessionId", sessionId).append(',');
        field(out, "status", status).append(',');
        field(out, "captureMode", captureMode).append(',');
        out.append("\"passiveNoStateChanges\":true,")
            .append("\"contextMatches\":").append(contextMatches()).append(',')
            .append("\"configuredWarmupSeconds\":")
                .append(number(configuredWarmupNanos / 1_000_000_000.0)).append(',')
            .append("\"configuredMeasurementSeconds\":")
                .append(number(configuredMeasurementNanos / 1_000_000_000.0)).append(',')
            .append("\"actualWarmupSeconds\":")
                .append(number(measurementStartedNs <= 0L ? 0.0
                    : (measurementStartedNs - startedNs) / 1_000_000_000.0)).append(',');
        field(out, "warmupStabilityStatus", warmupStabilityStatus).append(',');
        out.append("\"warmupPresentedIntervalSamples\":")
                .append(warmupAcceptedIntervalsMs.count()).append(',')
            .append("\"warmupOlderMedianMs\":")
                .append(number(warmupOlderMedianMs)).append(',')
            .append("\"warmupNewerMedianMs\":")
                .append(number(warmupNewerMedianMs)).append(',')
            .append("\"warmupMedianDriftPercent\":")
                .append(number(warmupMedianDriftPercent)).append(',')
            .append("\"minimumPresentedFrameTarget\":")
                .append(fixedScaleCapture()
                    ? minimumPresentedFrames() : 0).append(',')
            .append("\"maximumMeasurementSeconds\":")
                .append(number(fixedScaleCapture()
                    ? maximumMeasurementNanos() / 1_000_000_000.0
                    : configuredMeasurementNanos / 1_000_000_000.0)).append(',')
            .append("\"postTargetDrainSeconds\":")
                .append(number(fixedScaleCapture()
                    ? OPT_G4_GPU_DRAIN_NANOS / 1_000_000_000.0 : 0.0)).append(',');
        field(out, "measurementTargetStatus", measurementTargetStatus).append(',');
        out
            .append("\"measurementSeconds\":").append(number(durationSec)).append(',')
            .append("\"measuredCallbacks\":").append(measuredCallbacks).append(',')
            .append("\"measuredPresented\":").append(measuredPresented).append(',')
            .append("\"measuredSkipped\":").append(measuredSkipped).append(',')
            .append("\"presentedFps\":").append(number(fps)).append(',')
            .append("\"skipRatio\":").append(number(measuredCallbacks <= 0 ? 0.0
                : measuredSkipped / (double)measuredCallbacks)).append(',');
        field(out, "gpuPassTimingStatus", gpuPassTimingStatus).append(',');
        out.append("\"filamentGpuProfile\":");
        if (filamentGpuProfileJson.isEmpty()) {
            out.append("null");
        } else {
            out.append(filamentGpuProfileJson);
        }
        out.append(',');
        field(out, "markerPolicy",
            "ANDROID_TRACE_SECTIONS_PLUS_IN_PROCESS_CPU_AGGREGATES").append(',');
        appendContext(out, "startContext", startContext).append(',');
        appendContext(out, "endContext", endContext).append(',');
        appendCounters(out).append(',');
        appendTiming(out).append(',');
        appendFrameRecords(out).append(',');
        out.append("\"sensusMembershipTrace\":{")
            .append("\"samples\":").append(membershipHashSamples).append(',')
            .append("\"first\":\"")
                .append(String.format(Locale.US, "%016x", membershipHashFirst))
                .append("\",")
            .append("\"last\":\"")
                .append(String.format(Locale.US, "%016x", membershipHashLast))
                .append("\",")
            .append("\"changes\":").append(membershipHashChanges).append(',')
            .append("\"stable\":")
                .append(membershipHashSamples > 0 && membershipHashChanges == 0L)
            .append("},");
        appendPresentedFrameDistribution(out).append(',');
        appendRenderResolution(out).append(',');
        appendSystem(out);
        out.append('}');
        return out.toString();
    }

    private void add(FrameTiming timing) {
        if (timing == null) return;
        callbackMs.add(timing.totalCallbackMs);
        clockMs.add(timing.clockMs);
        playMs.add(timing.playMs);
        cameraSyncMs.add(timing.cameraSyncMs);
        environmentUpdateMs.add(timing.environmentUpdateMs);
        characterMs.add(timing.characterMs);
        cloudPreMainMs.add(timing.cloudPreMainMs);
        modelViewerRenderMs.add(timing.modelViewerRenderMs);
        vfxAfterPresentedMs.add(timing.vfxAfterPresentedMs);
        postPresentMs.add(timing.postPresentMs);
        selectorEvalMs.add(timing.selectorEvalMs);
        snapshotBuildMs.add(timing.snapshotBuildMs);
        membershipApplyMs.add(timing.membershipApplyMs);
        sceneAddMs.add(timing.sceneAddMs);
        sceneRemoveMs.add(timing.sceneRemoveMs);
        sceneAddMaxMs.add(timing.sceneAddMaxMs);
        sceneRemoveMaxMs.add(timing.sceneRemoveMaxMs);
        asyncUpdateLoadMs.add(timing.asyncUpdateLoadMs);
        populateSceneMs.add(timing.populateSceneMs);
        beginFrameMs.add(timing.beginFrameMs);
        cloudSubmitMs.add(timing.cloudSubmitMs);
        mainRenderSubmitMs.add(timing.mainRenderSubmitMs);
        endFrameMs.add(timing.endFrameMs);
        if (timing.membershipHashValid) {
            if (membershipHashSamples == 0) {
                membershipHashFirst = timing.membershipSetHash;
            } else if (membershipHashLast != timing.membershipSetHash) {
                membershipHashChanges++;
            }
            membershipHashLast = timing.membershipSetHash;
            membershipHashSamples++;
        }
        recordFrameTiming(timing);
    }

    private void recordFrameTiming(FrameTiming timing) {
        if (!timing.presented) return;
        long sourceToClusterDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousSourceToCluster, timing.sourceToClusterTransitions) : 0L;
        long clusterToSourceDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousClusterToSource, timing.clusterToSourceTransitions) : 0L;
        long skipToRenderDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousSkipToRender, timing.visibilitySkipToRenderTransitions) : 0L;
        long renderToSkipDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousRenderToSkip, timing.visibilityRenderToSkipTransitions) : 0L;
        long sceneAddDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousSceneAdd, timing.sceneAddCount) : 0L;
        long sceneRemoveDelta = frameRecordPreviousValid ? nonNegativeDelta(
            frameRecordPreviousSceneRemove, timing.sceneRemoveCount) : 0L;
        frameRecordPreviousSourceToCluster = timing.sourceToClusterTransitions;
        frameRecordPreviousClusterToSource = timing.clusterToSourceTransitions;
        frameRecordPreviousSkipToRender = timing.visibilitySkipToRenderTransitions;
        frameRecordPreviousRenderToSkip = timing.visibilityRenderToSkipTransitions;
        frameRecordPreviousSceneAdd = timing.sceneAddCount;
        frameRecordPreviousSceneRemove = timing.sceneRemoveCount;
        frameRecordPreviousValid = true;
        if (frameRecordCount >= FRAME_RECORD_CAPACITY) {
            frameRecordOverflow++;
            return;
        }
        int index = frameRecordCount++;
        frameRecordCallbackId[index] = timing.callbackFrameId;
        frameRecordPresentedId[index] = timing.presentedFrameId;
        frameRecordStartNs[index] = timing.monotonicFrameStartNs;
        frameRecordEndNs[index] = timing.monotonicFrameEndNs;
        frameRecordSelectorRevisionBefore[index] = timing.selectorRevisionBefore;
        frameRecordSelectorRevisionAfter[index] = timing.selectorRevisionAfter;
        frameRecordMembershipHash[index] = timing.membershipSetHash;
        frameRecordSourceToClusterDelta[index] = sourceToClusterDelta;
        frameRecordClusterToSourceDelta[index] = clusterToSourceDelta;
        frameRecordSkipToRenderDelta[index] = skipToRenderDelta;
        frameRecordRenderToSkipDelta[index] = renderToSkipDelta;
        frameRecordSceneAddDelta[index] = sceneAddDelta;
        frameRecordSceneRemoveDelta[index] = sceneRemoveDelta;
        frameRecordCpuMs[0][index] = timing.selectorEvalMs;
        frameRecordCpuMs[1][index] = timing.snapshotBuildMs;
        frameRecordCpuMs[2][index] = timing.membershipApplyMs;
        frameRecordCpuMs[3][index] = timing.sceneAddMs;
        frameRecordCpuMs[4][index] = timing.sceneRemoveMs;
        frameRecordCpuMs[5][index] = timing.sceneAddMaxMs;
        frameRecordCpuMs[6][index] = timing.sceneRemoveMaxMs;
        frameRecordCpuMs[7][index] = timing.asyncUpdateLoadMs;
        frameRecordCpuMs[8][index] = timing.populateSceneMs;
        frameRecordCpuMs[9][index] = timing.beginFrameMs;
        frameRecordCpuMs[10][index] = timing.cloudSubmitMs;
        frameRecordCpuMs[11][index] = timing.mainRenderSubmitMs;
        frameRecordCpuMs[12][index] = timing.endFrameMs;
    }

    private static long nonNegativeDelta(long before, long after) {
        return after >= before ? after - before : 0L;
    }

    private void recordPresentedResolution(
            float scaleX, float scaleY, int width, int height) {
        if (!Float.isFinite(scaleX) || !Float.isFinite(scaleY)
                || scaleX <= 0.0f || scaleY <= 0.0f
                || width <= 0 || height <= 0) return;
        int scaledWidth = Math.max(1, Math.round(width * scaleX));
        int scaledHeight = Math.max(1, Math.round(height * scaleY));
        actualDynamicScaleX.add(scaleX);
        actualDynamicScaleY.add(scaleY);
        viewportWidthPx.add(width);
        viewportHeightPx.add(height);
        internalWidthPx.add(scaledWidth);
        internalHeightPx.add(scaledHeight);
        internalPixels.add((long)scaledWidth * scaledHeight);
    }

    private void recordWarmupPresented(long nowNs, boolean presented) {
        if (!presented || measurementBaselineClaimed) return;
        if (lastWarmupAcceptedNs > 0L && nowNs > lastWarmupAcceptedNs) {
            warmupAcceptedIntervalsMs.add(
                (nowNs - lastWarmupAcceptedNs) / 1_000_000.0f);
        }
        lastWarmupAcceptedNs = nowNs;
        if (!fixedScaleCapture()
                || nowNs - startedNs < configuredWarmupNanos) return;
        int window = OPT_G4_STABILITY_WINDOW_PRESENTED;
        int count = warmupAcceptedIntervalsMs.count();
        if (count < window * 2) return;
        warmupOlderMedianMs = warmupAcceptedIntervalsMs.windowMedian(
            count - window * 2, window);
        warmupNewerMedianMs = warmupAcceptedIntervalsMs.windowMedian(
            count - window, window);
        float center = (warmupOlderMedianMs + warmupNewerMedianMs) * 0.5f;
        warmupMedianDriftPercent = center > 0.0f
            ? Math.abs(warmupNewerMedianMs - warmupOlderMedianMs) * 100.0f / center
            : Float.POSITIVE_INFINITY;
        if (warmupMedianDriftPercent <= OPT_G4_WARMUP_DRIFT_LIMIT_PERCENT) {
            warmupStabilityStatus = "PRESENTED_INTERVAL_MEDIAN_STABLE";
        }
    }

    private StringBuilder appendCounters(StringBuilder out) {
        CounterSnapshot start = startCounters == null ? new CounterSnapshot() : startCounters;
        CounterSnapshot end = endCounters == null ? new CounterSnapshot() : endCounters;
        out.append("\"counterDeltas\":{");
        deltaField(out, "callbacks", start.callbacks, end.callbacks).append(',');
        deltaField(out, "presented", start.presented, end.presented).append(',');
        deltaField(out, "skipped", start.skipped, end.skipped).append(',');
        deltaField(out, "cloudFrames", start.cloudFrames, end.cloudFrames).append(',');
        long presented = delta(end.presented, start.presented);
        long cloud = delta(end.cloudFrames, start.cloudFrames);
        out.append("\"cloudAmplification\":")
            .append(presented <= 0L ? "null" : number(cloud / (double)presented)).append(',');
        deltaField(out, "cloudPreMainAttempts", start.cloudPreMainAttempts, end.cloudPreMainAttempts).append(',');
        deltaField(out, "cloudPreMainComplete", start.cloudPreMainComplete, end.cloudPreMainComplete).append(',');
        deltaField(out, "cloudPreMainFailures", start.cloudPreMainFailures, end.cloudPreMainFailures).append(',');
        deltaField(out, "postPresentAttempts", start.postPresentAttempts, end.postPresentAttempts).append(',');
        deltaField(out, "postPresentComplete", start.postPresentComplete, end.postPresentComplete).append(',');
        deltaField(out, "postPresentSkippedMain", start.postPresentSkippedMain, end.postPresentSkippedMain).append(',');
        deltaField(out, "postPresentSkippedNoConsumer", start.postPresentSkippedNoConsumer, end.postPresentSkippedNoConsumer).append(',');
        deltaField(out, "lightFrames", start.lightFrames, end.lightFrames).append(',');
        deltaField(out, "lightWrites", start.lightWrites, end.lightWrites).append(',');
        deltaField(out, "lightSkips", start.lightSkips, end.lightSkips).append(',');
        deltaField(out, "skyWrites", start.skyWrites, end.skyWrites).append(',');
        deltaField(out, "skySkips", start.skySkips, end.skySkips).append(',');
        deltaField(out, "playTransformWrites", start.playTransformWrites, end.playTransformWrites).append(',');
        deltaField(out, "playTransformSkips", start.playTransformSkips, end.playTransformSkips).append(',');
        deltaField(out, "audioWrites", start.audioWrites, end.audioWrites).append(',');
        deltaField(out, "audioSkips", start.audioSkips, end.audioSkips).append(',');
        deltaField(out, "vfxPresentedUpdates", start.vfxPresentedUpdates, end.vfxPresentedUpdates).append(',');
        deltaField(out, "vfxBackendFrames", start.vfxBackendFrames, end.vfxBackendFrames).append(',');
        deltaField(out, "vfxBackendDispatches", start.vfxBackendDispatches, end.vfxBackendDispatches).append(',');
        deltaField(out, "vfxUploadSubmissions", start.vfxUploadSubmissions, end.vfxUploadSubmissions).append(',');
        deltaField(out, "vfxFenceReleases", start.vfxFenceReleases, end.vfxFenceReleases).append(',');
        deltaField(out, "vfxBackpressureFrames", start.vfxBackpressureFrames, end.vfxBackpressureFrames).append(',');
        deltaField(out, "vfxFenceErrors", start.vfxFenceErrors, end.vfxFenceErrors).append(',');
        deltaField(out, "vfxVisibilityWrites", start.vfxVisibilityWrites, end.vfxVisibilityWrites).append(',');
        deltaField(out, "vfxVisibilitySkips", start.vfxVisibilitySkips, end.vfxVisibilitySkips).append(',');
        deltaField(out, "vfxMaterialWrites", start.vfxMaterialWrites, end.vfxMaterialWrites).append(',');
        deltaField(out, "vfxMaterialSkips", start.vfxMaterialSkips, end.vfxMaterialSkips).append(',');
        deltaField(out, "vfxGeometryWrites", start.vfxGeometryWrites, end.vfxGeometryWrites).append(',');
        deltaField(out, "vfxGeometrySkips", start.vfxGeometrySkips, end.vfxGeometrySkips).append(',');
        deltaField(out, "vfxBoundsWrites", start.vfxBoundsWrites, end.vfxBoundsWrites).append(',');
        deltaField(out, "vfxBoundsSkips", start.vfxBoundsSkips, end.vfxBoundsSkips).append(',');
        deltaField(out, "cloudDensitySubmitCalls", start.cloudDensitySubmitCalls, end.cloudDensitySubmitCalls).append(',');
        deltaField(out, "cloudDensitySubmitNanos", start.cloudDensitySubmitNanos, end.cloudDensitySubmitNanos).append(',');
        deltaField(out, "cloudLightingSubmitCalls", start.cloudLightingSubmitCalls, end.cloudLightingSubmitCalls).append(',');
        deltaField(out, "cloudLightingSubmitNanos", start.cloudLightingSubmitNanos, end.cloudLightingSubmitNanos).append(',');
        deltaField(out, "cloudReconstructSubmitCalls", start.cloudReconstructSubmitCalls, end.cloudReconstructSubmitCalls).append(',');
        deltaField(out, "cloudReconstructSubmitNanos", start.cloudReconstructSubmitNanos, end.cloudReconstructSubmitNanos).append(',');
        deltaField(out, "cloudTemporalResetCount", start.cloudTemporalResetCount, end.cloudTemporalResetCount).append(',');
        deltaField(out, "cloudPrepassReuseCount", start.cloudPrepassReuseCount, end.cloudPrepassReuseCount).append(',');
        deltaField(out, "cloudFrequencyUpdateCount", start.cloudFrequencyUpdateCount, end.cloudFrequencyUpdateCount).append(',');
        deltaField(out, "cloudFrequencyReuseCount", start.cloudFrequencyReuseCount, end.cloudFrequencyReuseCount).append(',');
        deltaField(out, "cloudFrequencyForcedUpdateCount", start.cloudFrequencyForcedUpdateCount, end.cloudFrequencyForcedUpdateCount).append(',');
        deltaField(out, "cloudFrequencyFailedUpdateCount", start.cloudFrequencyFailedUpdateCount, end.cloudFrequencyFailedUpdateCount).append(',');
        deltaField(out, "cloudUniformWrites", start.cloudUniformWrites, end.cloudUniformWrites).append(',');
        deltaField(out, "cloudUniformSkips", start.cloudUniformSkips, end.cloudUniformSkips).append(',');
        deltaField(out, "environmentRevision", start.environmentRevision, end.environmentRevision).append(',');
        deltaField(out, "postStateRevision", start.postStateRevision, end.postStateRevision).append(',');
        deltaField(out, "indirectLightRevision", start.indirectLightRevision, end.indirectLightRevision).append(',');
        deltaField(out, "indirectLightUpdateCount", start.indirectLightUpdateCount, end.indirectLightUpdateCount).append(',');
        deltaField(out, "vegetationInteractionUpdates", start.vegetationInteractionUpdates, end.vegetationInteractionUpdates).append(',');
        deltaField(out, "sunLensFlareUpdates", start.sunLensFlareUpdates, end.sunLensFlareUpdates).append(',');
        deltaField(out, "sunLensFlareSubmitted", start.sunLensFlareSubmitted, end.sunLensFlareSubmitted).append(',');
        deltaField(out, "celestialVisibilityRenders", start.celestialVisibilityRenders, end.celestialVisibilityRenders).append(',');
        deltaField(out, "celestialVisibilityCameraReuses", start.celestialVisibilityCameraReuses, end.celestialVisibilityCameraReuses).append(',');
        deltaField(out, "sensusSelectorEvalCalls", start.sensusSelectorEvalCalls, end.sensusSelectorEvalCalls).append(',');
        deltaField(out, "sensusSelectorEvalNanos", start.sensusSelectorEvalNanos, end.sensusSelectorEvalNanos).append(',');
        deltaField(out, "sensusSnapshotBuildCalls", start.sensusSnapshotBuildCalls, end.sensusSnapshotBuildCalls).append(',');
        deltaField(out, "sensusSnapshotBuildNanos", start.sensusSnapshotBuildNanos, end.sensusSnapshotBuildNanos).append(',');
        deltaField(out, "sensusSelectorFrozenBypassCalls", start.sensusSelectorFrozenBypassCalls, end.sensusSelectorFrozenBypassCalls).append(',');
        deltaField(out, "sensusMembershipApplyCalls", start.sensusMembershipApplyCalls, end.sensusMembershipApplyCalls).append(',');
        deltaField(out, "sensusMembershipApplyNanos", start.sensusMembershipApplyNanos, end.sensusMembershipApplyNanos).append(',');
        deltaField(out, "sensusSceneAddCount", start.sensusSceneAddCount, end.sensusSceneAddCount).append(',');
        deltaField(out, "sensusSceneAddNanos", start.sensusSceneAddNanos, end.sensusSceneAddNanos).append(',');
        deltaField(out, "sensusSceneRemoveCount", start.sensusSceneRemoveCount, end.sensusSceneRemoveCount).append(',');
        deltaField(out, "sensusSceneRemoveNanos", start.sensusSceneRemoveNanos, end.sensusSceneRemoveNanos).append(',');
        deltaField(out, "receiptPublishCount", start.receiptPublishCount, end.receiptPublishCount).append(',');
        deltaField(out, "receiptDeferredCount", start.receiptDeferredCount, end.receiptDeferredCount).append(',');
        deltaField(out, "receiptBytes", start.receiptBytes, end.receiptBytes).append(',');
        deltaField(out, "receiptAtomicFileNanos", start.receiptAtomicFileNanos, end.receiptAtomicFileNanos).append(',');
        deltaField(out, "receiptMediaStoreNanos", start.receiptMediaStoreNanos, end.receiptMediaStoreNanos).append(',');
        deltaField(out, "dreamIndirectBuildCount", start.dreamIndirectBuildCount, end.dreamIndirectBuildCount).append(',');
        deltaField(out, "dreamIndirectSetCount", start.dreamIndirectSetCount, end.dreamIndirectSetCount).append(',');
        deltaField(out, "dreamIndirectDestroyCount", start.dreamIndirectDestroyCount, end.dreamIndirectDestroyCount).append(',');
        deltaField(out, "dreamIndirectCpuNanos", start.dreamIndirectCpuNanos, end.dreamIndirectCpuNanos).append(',');
        deltaField(out, "gate0SourceCleanFrames", start.gate0SourceCleanFrames, end.gate0SourceCleanFrames).append(',');
        deltaField(out, "gate0FieldInitCalls", start.gate0FieldInitCalls, end.gate0FieldInitCalls).append(',');
        deltaField(out, "gate0FieldCloneCreateCount", start.gate0FieldCloneCreateCount, end.gate0FieldCloneCreateCount).append(',');
        deltaField(out, "gate0FieldSyncCalls", start.gate0FieldSyncCalls, end.gate0FieldSyncCalls).append(',');
        deltaField(out, "gate0FieldTransformWrites", start.gate0FieldTransformWrites, end.gate0FieldTransformWrites).append(',');
        deltaField(out, "gate0FieldBoneUpdateCalls", start.gate0FieldBoneUpdateCalls, end.gate0FieldBoneUpdateCalls).append(',');
        deltaField(out, "gate0FieldSelectorCalls", start.gate0FieldSelectorCalls, end.gate0FieldSelectorCalls).append(',');
        deltaField(out, "gate0SensusWorkUnitsVisited", start.gate0SensusWorkUnitsVisited, end.gate0SensusWorkUnitsVisited).append(',');
        deltaField(out, "gate0SensusOcclusionCalls", start.gate0SensusOcclusionCalls, end.gate0SensusOcclusionCalls).append(',');
        deltaField(out, "gate0TesseraCalls", start.gate0TesseraCalls, end.gate0TesseraCalls).append(',');
        deltaField(out, "gate0CandidateJniCalls", start.gate0CandidateJniCalls, end.gate0CandidateJniCalls).append(',');
        deltaField(out, "gate0CandidateSceneAdds", start.gate0CandidateSceneAdds, end.gate0CandidateSceneAdds).append(',');
        deltaField(out, "gate0CandidateSceneRemoves", start.gate0CandidateSceneRemoves, end.gate0CandidateSceneRemoves).append(',');
        deltaField(out, "gate0DiagnosticHeavyOps", start.gate0DiagnosticHeavyOps, end.gate0DiagnosticHeavyOps);
        return out.append('}');
    }

    private StringBuilder appendTiming(StringBuilder out) {
        out.append("\"timingsMs\":{");
        timing(out, "acceptedFrameInterval", acceptedIntervalsMs).append(',');
        timing(out, "callback", callbackMs).append(',');
        timing(out, "clock", clockMs).append(',');
        timing(out, "play", playMs).append(',');
        timing(out, "cameraSync", cameraSyncMs).append(',');
        timing(out, "environmentUpdate", environmentUpdateMs).append(',');
        timing(out, "character", characterMs).append(',');
        timing(out, "cloudPreMainCpuSubmit", cloudPreMainMs).append(',');
        timing(out, "modelViewerRenderCpuSubmit", modelViewerRenderMs).append(',');
        timing(out, "vfxAfterPresentedCpu", vfxAfterPresentedMs).append(',');
        timing(out, "postPresentCpuSubmit", postPresentMs).append(',');
        timing(out, "sensusSelectorEval", selectorEvalMs).append(',');
        timing(out, "sensusSnapshotBuild", snapshotBuildMs).append(',');
        timing(out, "sensusMembershipApply", membershipApplyMs).append(',');
        timing(out, "sensusSceneAdd", sceneAddMs).append(',');
        timing(out, "sensusSceneRemove", sceneRemoveMs).append(',');
        timing(out, "sensusSceneAddMaxOperation", sceneAddMaxMs).append(',');
        timing(out, "sensusSceneRemoveMaxOperation", sceneRemoveMaxMs).append(',');
        timing(out, "asyncUpdateLoad", asyncUpdateLoadMs).append(',');
        timing(out, "populateScene", populateSceneMs).append(',');
        timing(out, "beginFrame", beginFrameMs).append(',');
        timing(out, "cloudSubmit", cloudSubmitMs).append(',');
        timing(out, "mainRenderSubmit", mainRenderSubmitMs).append(',');
        timing(out, "endFrame", endFrameMs).append(',');
        timing(out, "androidTotal", androidTotalMs).append(',');
        timing(out, "androidGpuAggregate", androidGpuMs).append(',');
        timing(out, "androidDraw", androidDrawMs).append(',');
        timing(out, "androidSwap", androidSwapMs);
        return out.append('}');
    }

    /** Fixed-ring accepted-frame truth; serialized only after the measured bracket. */
    private StringBuilder appendFrameRecords(StringBuilder out) {
        out.append("\"captureLocalFrameRecords\":{")
            .append("\"capacity\":").append(FRAME_RECORD_CAPACITY).append(',')
            .append("\"count\":").append(frameRecordCount).append(',')
            .append("\"overflow\":").append(frameRecordOverflow).append(',')
            .append("\"cpuColumns\":[\"selectorEval\",\"snapshotBuild\","
                + "\"membershipApply\",\"sceneAdd\",\"sceneRemove\","
                + "\"sceneAddMaxOperation\",\"sceneRemoveMaxOperation\","
                + "\"asyncUpdateLoad\",\"populateScene\",\"beginFrame\","
                + "\"cloudSubmit\",\"mainRenderSubmit\",\"endFrame\"],")
            .append("\"frames\":[");
        for (int index = 0; index < frameRecordCount; index++) {
            if (index > 0) out.append(',');
            out.append('{')
                .append("\"callbackFrameId\":")
                    .append(frameRecordCallbackId[index]).append(',')
                .append("\"presentedFrameId\":")
                    .append(frameRecordPresentedId[index]).append(',')
                .append("\"startNs\":").append(frameRecordStartNs[index]).append(',')
                .append("\"endNs\":").append(frameRecordEndNs[index]).append(',')
                .append("\"selectorRevisionBefore\":")
                    .append(frameRecordSelectorRevisionBefore[index]).append(',')
                .append("\"selectorRevisionAfter\":")
                    .append(frameRecordSelectorRevisionAfter[index]).append(',')
                .append("\"membershipSetHash\":\"")
                    .append(String.format(Locale.US, "%016x",
                        frameRecordMembershipHash[index])).append("\",")
                .append("\"sourceToClusterDelta\":")
                    .append(frameRecordSourceToClusterDelta[index]).append(',')
                .append("\"clusterToSourceDelta\":")
                    .append(frameRecordClusterToSourceDelta[index]).append(',')
                .append("\"skipToRenderDelta\":")
                    .append(frameRecordSkipToRenderDelta[index]).append(',')
                .append("\"renderToSkipDelta\":")
                    .append(frameRecordRenderToSkipDelta[index]).append(',')
                .append("\"sceneAddDelta\":")
                    .append(frameRecordSceneAddDelta[index]).append(',')
                .append("\"sceneRemoveDelta\":")
                    .append(frameRecordSceneRemoveDelta[index]).append(',')
                .append("\"cpuMs\":[");
            for (int column = 0; column < frameRecordCpuMs.length; column++) {
                if (column > 0) out.append(',');
                out.append(number(frameRecordCpuMs[column][index]));
            }
            out.append("]}");
        }
        return out.append("]}");
    }

    /** Serialized only after capture finalization; recordFrame performs no JSON or storage I/O. */
    private StringBuilder appendPresentedFrameDistribution(StringBuilder out) {
        out.append("\"presentedFrameDistribution\":{")
            .append("\"sampleCount\":").append(acceptedIntervalsMs.count()).append(',')
            .append("\"onePercentLowFps\":")
            .append(fpsFromInterval(acceptedIntervalsMs.percentile(0.99f))).append(',')
            .append("\"zeroPointOnePercentLowFps\":")
            .append(fpsFromInterval(acceptedIntervalsMs.percentile(0.999f))).append(',')
            .append("\"histogramMs\":{");
        int[] bins = new int[10];
        for (int index = 0; index < acceptedIntervalsMs.count(); index++) {
            float value = acceptedIntervalsMs.value(index);
            int bin = value <= 16.7f ? 0
                : value <= 20.0f ? 1
                : value <= 22.2f ? 2
                : value <= 25.0f ? 3
                : value <= 33.3f ? 4
                : value <= 40.0f ? 5
                : value <= 50.0f ? 6
                : value <= 100.0f ? 7
                : value <= 200.0f ? 8 : 9;
            bins[bin]++;
        }
        String[] labels = {
            "le16_7", "gt16_7_le20", "gt20_le22_2", "gt22_2_le25",
            "gt25_le33_3", "gt33_3_le40", "gt40_le50", "gt50_le100",
            "gt100_le200", "gt200"
        };
        for (int index = 0; index < labels.length; index++) {
            if (index > 0) out.append(',');
            out.append('"').append(labels[index]).append("\":").append(bins[index]);
        }
        out.append("},\"rawIntervalsMs\":[");
        for (int index = 0; index < acceptedIntervalsMs.count(); index++) {
            if (index > 0) out.append(',');
            out.append(number(acceptedIntervalsMs.value(index)));
        }
        return out.append("]}");
    }

    private static String fpsFromInterval(float intervalMs) {
        return intervalMs > 0.0f && Float.isFinite(intervalMs)
            ? number(1000.0 / intervalMs) : "null";
    }

    private StringBuilder appendRenderResolution(StringBuilder out) {
        out.append("\"renderResolution\":{");
        field(out, "mode", captureMode).append(',');
        field(out, "readbackStatus", actualDynamicScaleX.count() == measuredPresented
                && actualDynamicScaleY.count() == measuredPresented
                && internalPixels.count() == measuredPresented
            ? "COMPLETE_PER_PRESENTED_FRAME" : "PARTIAL_OR_MISSING").append(',');
        field(out, "pixelPolicy", "ROUND_VIEWPORT_TIMES_LAST_DYNAMIC_SCALE").append(',');
        out.append("\"sampleCount\":").append(internalPixels.count()).append(',');
        sample(out, "actualScaleX", actualDynamicScaleX).append(',');
        sample(out, "actualScaleY", actualDynamicScaleY).append(',');
        longSample(out, "viewportWidth", viewportWidthPx).append(',');
        longSample(out, "viewportHeight", viewportHeightPx).append(',');
        longSample(out, "internalWidth", internalWidthPx).append(',');
        longSample(out, "internalHeight", internalHeightPx).append(',');
        longSample(out, "internalPixels", internalPixels);
        return out.append('}');
    }

    private StringBuilder appendSystem(StringBuilder out) {
        out.append("\"system\":{");
        system(out, "start", startSystem).append(',');
        system(out, "end", endSystem).append(',');
        field(out, "samplingPolicy",
            "capture_start_plus_warmup_only_plus_post_gpu_end_no_poll_inside_measurement")
            .append(',');
        out.append("\"sampledPeakJavaHeapUsedBytes\":").append(peakJavaHeapUsedBytes).append(',')
            .append("\"sampledPeakNativeHeapAllocatedBytes\":").append(peakNativeHeapAllocatedBytes).append(',')
            .append("\"sampledPeakProcessPssKb\":").append(peakProcessPssKb).append(',')
            .append("\"sampledPeakProcessRssKb\":").append(peakProcessRssKb).append(',')
            .append("\"sampledPeakProcessPrivateDirtyKb\":")
                .append(peakProcessPrivateDirtyKb).append(',')
            .append("\"sampledMinimumSystemAvailableBytes\":")
                .append(minimumSystemAvailableBytes).append(',')
            .append("\"sampledMaximumSystemAvailableBytes\":")
                .append(maximumSystemAvailableBytes).append(',')
            .append("\"systemSampleCount\":").append(systemSampleCount).append(',')
            .append("\"systemSamplingTotalNs\":").append(systemSamplingTotalNs).append(',')
            .append("\"systemSamplingWorstNs\":").append(systemSamplingWorstNs).append(',')
            .append("\"systemSamplingAmortizedMsPerPresentedFrame\":")
                .append(number(systemSamplingTotalNs / 1_000_000.0
                    / Math.max(1, measuredPresented))).append(',')
            .append("\"minimumThermalStatus\":").append(minimumThermalStatus).append(',')
            .append("\"maximumThermalStatus\":").append(maximumThermalStatus).append(',')
            .append("\"lowMemoryObserved\":").append(lowMemoryObserved).append(',');
        field(out, "ramBudgetPolicy", "OBSERVE_ONLY_ACTIVE_CACHE_BUDGET_ZERO").append(',');
        field(out, "ramZone", ramZone()).append(',');
        field(out, "ramHeadroomStatus", ramHeadroomStatus()).append(',');
        appendDynamicRamBudget(out);
        return out.append('}');
    }

    private boolean contextMatches() {
        if (startContext == null || endContext == null) return false;
        boolean proofContext = !"NOT_TESSERA_PROOF".equals(
                safe(startContext.proofStableContextHash))
            && !"NOT_TESSERA_PROOF".equals(
                safe(endContext.proofStableContextHash));
        if (proofContext) {
            // A proof capture may intentionally move the camera and may change Scene output.
            // The stable hash contains only build/content/settings/environment/material inputs;
            // output membership is validated by the Sensus contract and fixed-ring trace.
            return safe(startContext.buildId).equals(safe(endContext.buildId))
                && safe(startContext.installedApkSha256).equals(
                    safe(endContext.installedApkSha256))
                && safe(startContext.proofStableContextHash).equals(
                    safe(endContext.proofStableContextHash));
        }
        return safe(startContext.buildId).equals(safe(endContext.buildId))
            && safe(startContext.installedApkSha256).equals(safe(endContext.installedApkSha256))
            && safe(startContext.stageHash).equals(safe(endContext.stageHash))
            && safe(startContext.settingsHash).equals(safe(endContext.settingsHash))
            && safe(startContext.cameraHash).equals(safe(endContext.cameraHash))
            && safe(startContext.requestedIsolation).equals(safe(endContext.requestedIsolation))
            && safe(startContext.actualIsolation).equals(safe(endContext.actualIsolation))
            && safe(startContext.actualPassSet).equals(safe(endContext.actualPassSet))
            && safe(startContext.weather).equals(safe(endContext.weather))
            && Float.floatToIntBits(startContext.timeOfDay)
                == Float.floatToIntBits(endContext.timeOfDay)
            && startContext.timePaused == endContext.timePaused
            && startContext.timeTransitioning == endContext.timeTransitioning
            && safe(startContext.quality).equals(safe(endContext.quality))
            && safe(startContext.dynamicResolutionPolicy).equals(
                safe(endContext.dynamicResolutionPolicy))
            && startContext.dynamicResolutionHomogeneousRequested
                == endContext.dynamicResolutionHomogeneousRequested
            && safe(startContext.dynamicResolutionPolicyActual).equals(
                safe(endContext.dynamicResolutionPolicyActual))
            && startContext.dynamicResolutionHomogeneousActual
                == endContext.dynamicResolutionHomogeneousActual
            && startContext.sceneEntityCount == endContext.sceneEntityCount
            && startContext.sceneRenderableCount == endContext.sceneRenderableCount
            && startContext.sceneLightCount == endContext.sceneLightCount
            && startContext.primitiveCount == endContext.primitiveCount
            && startContext.renderableInstanceCount == endContext.renderableInstanceCount
            && startContext.shadowCasterCount == endContext.shadowCasterCount
            && startContext.shadowReceiverCount == endContext.shadowReceiverCount
            && safe(startContext.diagnosticMode).equals(safe(endContext.diagnosticMode))
            && safe(startContext.renderOptimizationRequestedMode).equals(
                safe(endContext.renderOptimizationRequestedMode))
            && safe(startContext.renderOptimizationActualMode).equals(
                safe(endContext.renderOptimizationActualMode))
            && safe(startContext.renderOptimizationGovernorState).equals(
                safe(endContext.renderOptimizationGovernorState))
            && startContext.renderOptimizationOutputChanged
                == endContext.renderOptimizationOutputChanged
            && startContext.renderOptimizationBaselineRestored
                == endContext.renderOptimizationBaselineRestored
            && safe(startContext.renderOptimizationFallbackReason).equals(
                safe(endContext.renderOptimizationFallbackReason))
            && safe(startContext.renderOptimizationStatus).equals(
                safe(endContext.renderOptimizationStatus))
            && startContext.taaFeedbackDiscriminatorActive
                == endContext.taaFeedbackDiscriminatorActive
            && Float.floatToIntBits(startContext.taaFeedbackRequested)
                == Float.floatToIntBits(endContext.taaFeedbackRequested)
            && Float.floatToIntBits(startContext.taaFeedbackActual)
                == Float.floatToIntBits(endContext.taaFeedbackActual)
            && safe(startContext.taaHistoryRequestedMode).equals(
                safe(endContext.taaHistoryRequestedMode))
            && safe(startContext.taaHistoryActualMode).equals(
                safe(endContext.taaHistoryActualMode))
            && startContext.taaFeedbackHistoryClearCount
                == endContext.taaFeedbackHistoryClearCount
            && safe(startContext.taaFeedbackStatus).equals(
                safe(endContext.taaFeedbackStatus))
            && startContext.diagnosticGrassVisible == endContext.diagnosticGrassVisible
            && startContext.diagnosticFlowersVisible == endContext.diagnosticFlowersVisible
            && startContext.diagnosticAoEnabled == endContext.diagnosticAoEnabled
            && startContext.diagnosticShadowsEnabled == endContext.diagnosticShadowsEnabled
            && safe(startContext.diagnosticAoApplyStatus).equals(
                safe(endContext.diagnosticAoApplyStatus))
            && safe(startContext.diagnosticShadowsApplyStatus).equals(
                safe(endContext.diagnosticShadowsApplyStatus))
            && startContext.visibleGrassInstanceCount == endContext.visibleGrassInstanceCount
            && startContext.visibleFlowerInstanceCount == endContext.visibleFlowerInstanceCount
            && startContext.grassSourceTriangleCount == endContext.grassSourceTriangleCount
            && startContext.flowerSourceTriangleCount == endContext.flowerSourceTriangleCount
            && startContext.visibleVegetationSourceTriangleCount
                == endContext.visibleVegetationSourceTriangleCount
            && safe(startContext.diagnosticVegetationMode).equals(
                safe(endContext.diagnosticVegetationMode))
            && safe(startContext.runtimeVegetationMaterialTier).equals(
                safe(endContext.runtimeVegetationMaterialTier))
            && startContext.diagnosticDoubleSided == endContext.diagnosticDoubleSided
            && safe(startContext.diagnosticVegetationReadbackStatus).equals(
                safe(endContext.diagnosticVegetationReadbackStatus))
            && startContext.diagnosticActiveMaterialCount
                == endContext.diagnosticActiveMaterialCount
            && safe(startContext.diagnosticMaterialHandleFingerprint).equals(
                safe(endContext.diagnosticMaterialHandleFingerprint))
            && Float.floatToIntBits(startContext.diagnosticMaskThresholdMinimum)
                == Float.floatToIntBits(endContext.diagnosticMaskThresholdMinimum)
            && Float.floatToIntBits(startContext.diagnosticMaskThresholdMaximum)
                == Float.floatToIntBits(endContext.diagnosticMaskThresholdMaximum);
    }

    private long measurementDurationNs() {
        if (measurementStartedNs <= 0L) return 0L;
        long end = finishedNs > 0L ? finishedNs : System.nanoTime();
        return Math.max(0L, end - measurementStartedNs);
    }

    private void recordSystemSample(SystemSnapshot system) {
        if (system == null) return;
        systemSampleCount++;
        if (system.samplingDurationNs >= 0L) {
            systemSamplingTotalNs += system.samplingDurationNs;
            systemSamplingWorstNs = Math.max(systemSamplingWorstNs, system.samplingDurationNs);
        }
        lowMemoryObserved |= system.systemLowMemory;
        SolumDynamicRamBudget.Sample ram = new SolumDynamicRamBudget.Sample();
        ram.systemTotalBytes = system.systemTotalBytes;
        ram.systemAvailableBytes = system.systemAvailableBytes;
        ram.systemThresholdBytes = system.systemThresholdBytes;
        ram.androidMemoryInfoAvailable = system.systemMemoryStatus != null
            && system.systemMemoryStatus.startsWith("AVAILABLE_");
        ram.androidLowMemory = system.systemLowMemory;
        ram.javaHeapUsedBytes = system.javaHeapUsedBytes;
        ram.javaHeapMaxBytes = system.javaHeapMaxBytes;
        ram.processPssKb = system.processPssKb;
        ram.processPrivateDirtyKb = system.processPrivateDirtyKb;
        ram.thermalStatus = system.thermalStatus;
        dynamicRamBudget.addSample(ram);
        peakJavaHeapUsedBytes = maxKnown(peakJavaHeapUsedBytes, system.javaHeapUsedBytes);
        peakNativeHeapAllocatedBytes = maxKnown(
            peakNativeHeapAllocatedBytes, system.nativeHeapAllocatedBytes);
        peakProcessPssKb = maxKnown(peakProcessPssKb, system.processPssKb);
        peakProcessRssKb = maxKnown(peakProcessRssKb, system.processRssKb);
        peakProcessPrivateDirtyKb = maxKnown(
            peakProcessPrivateDirtyKb, system.processPrivateDirtyKb);
        long available = system.systemAvailableBytes;
        if (available >= 0L) {
            minimumSystemAvailableBytes = minimumSystemAvailableBytes < 0L
                ? available : Math.min(minimumSystemAvailableBytes, available);
            maximumSystemAvailableBytes = maximumSystemAvailableBytes < 0L
                ? available : Math.max(maximumSystemAvailableBytes, available);
        }
        if (system.thermalStatus >= 0) {
            minimumThermalStatus = minimumThermalStatus < 0
                ? system.thermalStatus : Math.min(minimumThermalStatus, system.thermalStatus);
            maximumThermalStatus = Math.max(maximumThermalStatus, system.thermalStatus);
        }
    }

    private void resetSamples() {
        // A capture object is deliberately one-shot between starts. Recreate through clearing the
        // fixed arrays without allocations on the render path.
        for (Samples samples : new Samples[] {
                acceptedIntervalsMs, warmupAcceptedIntervalsMs,
                callbackMs, clockMs, playMs, cameraSyncMs,
                environmentUpdateMs, characterMs, cloudPreMainMs, modelViewerRenderMs,
                vfxAfterPresentedMs, postPresentMs, selectorEvalMs, snapshotBuildMs,
                membershipApplyMs, sceneAddMs, sceneRemoveMs,
                sceneAddMaxMs, sceneRemoveMaxMs, asyncUpdateLoadMs,
                populateSceneMs, beginFrameMs, cloudSubmitMs, mainRenderSubmitMs,
                endFrameMs, androidTotalMs, androidGpuMs,
                androidDrawMs, androidSwapMs, actualDynamicScaleX,
                actualDynamicScaleY}) {
            samples.count = 0;
            samples.sum = 0.0;
            samples.max = 0.0f;
            Arrays.fill(samples.values, 0.0f);
        }
        viewportWidthPx.reset();
        viewportHeightPx.reset();
        internalWidthPx.reset();
        internalHeightPx.reset();
        internalPixels.reset();
        frameRecordCount = 0;
        frameRecordOverflow = 0L;
        frameRecordPreviousSourceToCluster = 0L;
        frameRecordPreviousClusterToSource = 0L;
        frameRecordPreviousSkipToRender = 0L;
        frameRecordPreviousRenderToSkip = 0L;
        frameRecordPreviousSceneAdd = 0L;
        frameRecordPreviousSceneRemove = 0L;
        frameRecordPreviousValid = false;
    }

    private static ContextSnapshot copy(ContextSnapshot source) {
        ContextSnapshot out = new ContextSnapshot();
        if (source == null) return out;
        out.buildId = source.buildId;
        out.installedApkSha256 = source.installedApkSha256;
        out.stagePath = source.stagePath;
        out.stageHash = source.stageHash;
        out.stageHashStatus = source.stageHashStatus;
        out.stageKind = source.stageKind;
        out.stageRenderableCount = source.stageRenderableCount;
        out.settingsHash = source.settingsHash;
        out.cameraHash = source.cameraHash;
        out.proofStableContextHash = source.proofStableContextHash;
        out.proofOutputContextHash = source.proofOutputContextHash;
        out.proofMotionStartHash = source.proofMotionStartHash;
        out.requestedIsolation = source.requestedIsolation;
        out.actualIsolation = source.actualIsolation;
        out.actualPassSet = source.actualPassSet;
        out.weather = source.weather;
        out.timeOfDay = source.timeOfDay;
        out.timePaused = source.timePaused;
        out.timeTransitioning = source.timeTransitioning;
        out.quality = source.quality;
        out.sceneEntityCount = source.sceneEntityCount;
        out.sceneRenderableCount = source.sceneRenderableCount;
        out.sceneLightCount = source.sceneLightCount;
        out.primitiveCount = source.primitiveCount;
        out.renderableInstanceCount = source.renderableInstanceCount;
        out.shadowCasterCount = source.shadowCasterCount;
        out.shadowReceiverCount = source.shadowReceiverCount;
        out.grassInstanceCount = source.grassInstanceCount;
        out.grassTileCount = source.grassTileCount;
        out.flowerInstanceCount = source.flowerInstanceCount;
        out.flowerRenderGroupCount = source.flowerRenderGroupCount;
        out.vegetationTextureResolution = source.vegetationTextureResolution;
        out.dynamicResolutionPolicy = source.dynamicResolutionPolicy;
        out.dynamicResolutionHomogeneousRequested =
            source.dynamicResolutionHomogeneousRequested;
        out.dynamicResolutionPolicyActual = source.dynamicResolutionPolicyActual;
        out.dynamicResolutionHomogeneousActual =
            source.dynamicResolutionHomogeneousActual;
        out.diagnosticMode = source.diagnosticMode;
        out.renderOptimizationRequestedMode =
            source.renderOptimizationRequestedMode;
        out.renderOptimizationActualMode = source.renderOptimizationActualMode;
        out.renderOptimizationGovernorState =
            source.renderOptimizationGovernorState;
        out.renderOptimizationOutputChanged =
            source.renderOptimizationOutputChanged;
        out.renderOptimizationBaselineRestored =
            source.renderOptimizationBaselineRestored;
        out.renderOptimizationFallbackReason =
            source.renderOptimizationFallbackReason;
        out.renderOptimizationStatus = source.renderOptimizationStatus;
        out.taaFeedbackDiscriminatorActive =
            source.taaFeedbackDiscriminatorActive;
        out.taaFeedbackRequested = source.taaFeedbackRequested;
        out.taaFeedbackActual = source.taaFeedbackActual;
        out.taaHistoryRequestedMode = source.taaHistoryRequestedMode;
        out.taaHistoryActualMode = source.taaHistoryActualMode;
        out.taaFeedbackHistoryClearCount =
            source.taaFeedbackHistoryClearCount;
        out.taaFeedbackStatus = source.taaFeedbackStatus;
        out.diagnosticGrassVisible = source.diagnosticGrassVisible;
        out.diagnosticFlowersVisible = source.diagnosticFlowersVisible;
        out.diagnosticAoEnabled = source.diagnosticAoEnabled;
        out.diagnosticShadowsEnabled = source.diagnosticShadowsEnabled;
        out.diagnosticAoApplyStatus = source.diagnosticAoApplyStatus;
        out.diagnosticShadowsApplyStatus = source.diagnosticShadowsApplyStatus;
        out.visibleGrassInstanceCount = source.visibleGrassInstanceCount;
        out.visibleFlowerInstanceCount = source.visibleFlowerInstanceCount;
        out.grassSourceTriangleCount = source.grassSourceTriangleCount;
        out.flowerSourceTriangleCount = source.flowerSourceTriangleCount;
        out.visibleVegetationSourceTriangleCount =
            source.visibleVegetationSourceTriangleCount;
        out.diagnosticVegetationMode = source.diagnosticVegetationMode;
        out.runtimeVegetationMaterialTier = source.runtimeVegetationMaterialTier;
        out.tesseraVegetationImportanceStatus =
            source.tesseraVegetationImportanceStatus;
        out.tesseraVegetationExactGroups = source.tesseraVegetationExactGroups;
        out.tesseraVegetationMobileGroups = source.tesseraVegetationMobileGroups;
        out.tesseraVegetationMaskedGroups = source.tesseraVegetationMaskedGroups;
        out.tesseraVegetationOpaqueGroups = source.tesseraVegetationOpaqueGroups;
        out.tesseraVegetationImportanceRevision =
            source.tesseraVegetationImportanceRevision;
        out.tesseraVegetationMaterialSwitches =
            source.tesseraVegetationMaterialSwitches;
        out.diagnosticDoubleSided = source.diagnosticDoubleSided;
        out.diagnosticVegetationReadbackStatus =
            source.diagnosticVegetationReadbackStatus;
        out.diagnosticActiveMaterialCount = source.diagnosticActiveMaterialCount;
        out.diagnosticMaterialHandleFingerprint =
            source.diagnosticMaterialHandleFingerprint;
        out.diagnosticMaskThresholdMinimum = source.diagnosticMaskThresholdMinimum;
        out.diagnosticMaskThresholdMaximum = source.diagnosticMaskThresholdMaximum;
        out.environmentRevision = source.environmentRevision;
        out.postStateRevision = source.postStateRevision;
        out.indirectLightRevision = source.indirectLightRevision;
        out.cloudStateFingerprint = source.cloudStateFingerprint;
        out.logicalContentFingerprint = source.logicalContentFingerprint;
        return out;
    }

    private static CounterSnapshot copy(CounterSnapshot source) {
        CounterSnapshot out = new CounterSnapshot();
        if (source == null) return out;
        out.callbacks = source.callbacks;
        out.presented = source.presented;
        out.skipped = source.skipped;
        out.cloudFrames = source.cloudFrames;
        out.cloudPreMainAttempts = source.cloudPreMainAttempts;
        out.cloudPreMainComplete = source.cloudPreMainComplete;
        out.cloudPreMainFailures = source.cloudPreMainFailures;
        out.postPresentAttempts = source.postPresentAttempts;
        out.postPresentComplete = source.postPresentComplete;
        out.postPresentSkippedMain = source.postPresentSkippedMain;
        out.postPresentSkippedNoConsumer = source.postPresentSkippedNoConsumer;
        out.lightFrames = source.lightFrames;
        out.lightWrites = source.lightWrites;
        out.lightSkips = source.lightSkips;
        out.skyWrites = source.skyWrites;
        out.skySkips = source.skySkips;
        out.playTransformWrites = source.playTransformWrites;
        out.playTransformSkips = source.playTransformSkips;
        out.audioWrites = source.audioWrites;
        out.audioSkips = source.audioSkips;
        out.vfxPresentedUpdates = source.vfxPresentedUpdates;
        out.vfxBackendFrames = source.vfxBackendFrames;
        out.vfxBackendDispatches = source.vfxBackendDispatches;
        out.vfxUploadSubmissions = source.vfxUploadSubmissions;
        out.vfxFenceReleases = source.vfxFenceReleases;
        out.vfxBackpressureFrames = source.vfxBackpressureFrames;
        out.vfxFenceErrors = source.vfxFenceErrors;
        out.vfxVisibilityWrites = source.vfxVisibilityWrites;
        out.vfxVisibilitySkips = source.vfxVisibilitySkips;
        out.vfxMaterialWrites = source.vfxMaterialWrites;
        out.vfxMaterialSkips = source.vfxMaterialSkips;
        out.vfxGeometryWrites = source.vfxGeometryWrites;
        out.vfxGeometrySkips = source.vfxGeometrySkips;
        out.vfxBoundsWrites = source.vfxBoundsWrites;
        out.vfxBoundsSkips = source.vfxBoundsSkips;
        out.cloudDensitySubmitCalls = source.cloudDensitySubmitCalls;
        out.cloudDensitySubmitNanos = source.cloudDensitySubmitNanos;
        out.cloudLightingSubmitCalls = source.cloudLightingSubmitCalls;
        out.cloudLightingSubmitNanos = source.cloudLightingSubmitNanos;
        out.cloudReconstructSubmitCalls = source.cloudReconstructSubmitCalls;
        out.cloudReconstructSubmitNanos = source.cloudReconstructSubmitNanos;
        out.cloudTemporalResetCount = source.cloudTemporalResetCount;
        out.cloudPrepassReuseCount = source.cloudPrepassReuseCount;
        out.cloudFrequencyUpdateCount = source.cloudFrequencyUpdateCount;
        out.cloudFrequencyReuseCount = source.cloudFrequencyReuseCount;
        out.cloudFrequencyForcedUpdateCount = source.cloudFrequencyForcedUpdateCount;
        out.cloudFrequencyFailedUpdateCount = source.cloudFrequencyFailedUpdateCount;
        out.cloudUniformWrites = source.cloudUniformWrites;
        out.cloudUniformSkips = source.cloudUniformSkips;
        out.environmentRevision = source.environmentRevision;
        out.postStateRevision = source.postStateRevision;
        out.indirectLightRevision = source.indirectLightRevision;
        out.indirectLightUpdateCount = source.indirectLightUpdateCount;
        out.vegetationInteractionUpdates = source.vegetationInteractionUpdates;
        out.sunLensFlareUpdates = source.sunLensFlareUpdates;
        out.sunLensFlareSubmitted = source.sunLensFlareSubmitted;
        out.celestialVisibilityRenders = source.celestialVisibilityRenders;
        out.celestialVisibilityCameraReuses = source.celestialVisibilityCameraReuses;
        out.sensusSelectorEvalCalls = source.sensusSelectorEvalCalls;
        out.sensusSelectorEvalNanos = source.sensusSelectorEvalNanos;
        out.sensusSnapshotBuildCalls = source.sensusSnapshotBuildCalls;
        out.sensusSnapshotBuildNanos = source.sensusSnapshotBuildNanos;
        out.sensusSelectorFrozenBypassCalls = source.sensusSelectorFrozenBypassCalls;
        out.sensusMembershipApplyCalls = source.sensusMembershipApplyCalls;
        out.sensusMembershipApplyNanos = source.sensusMembershipApplyNanos;
        out.sensusSceneAddCount = source.sensusSceneAddCount;
        out.sensusSceneAddNanos = source.sensusSceneAddNanos;
        out.sensusSceneRemoveCount = source.sensusSceneRemoveCount;
        out.sensusSceneRemoveNanos = source.sensusSceneRemoveNanos;
        out.receiptPublishCount = source.receiptPublishCount;
        out.receiptDeferredCount = source.receiptDeferredCount;
        out.receiptBytes = source.receiptBytes;
        out.receiptAtomicFileNanos = source.receiptAtomicFileNanos;
        out.receiptMediaStoreNanos = source.receiptMediaStoreNanos;
        out.dreamIndirectBuildCount = source.dreamIndirectBuildCount;
        out.dreamIndirectSetCount = source.dreamIndirectSetCount;
        out.dreamIndirectDestroyCount = source.dreamIndirectDestroyCount;
        out.dreamIndirectCpuNanos = source.dreamIndirectCpuNanos;
        out.gate0SourceCleanFrames = source.gate0SourceCleanFrames;
        out.gate0FieldInitCalls = source.gate0FieldInitCalls;
        out.gate0FieldCloneCreateCount = source.gate0FieldCloneCreateCount;
        out.gate0FieldSyncCalls = source.gate0FieldSyncCalls;
        out.gate0FieldTransformWrites = source.gate0FieldTransformWrites;
        out.gate0FieldBoneUpdateCalls = source.gate0FieldBoneUpdateCalls;
        out.gate0FieldSelectorCalls = source.gate0FieldSelectorCalls;
        out.gate0SensusWorkUnitsVisited = source.gate0SensusWorkUnitsVisited;
        out.gate0SensusOcclusionCalls = source.gate0SensusOcclusionCalls;
        out.gate0TesseraCalls = source.gate0TesseraCalls;
        out.gate0CandidateJniCalls = source.gate0CandidateJniCalls;
        out.gate0CandidateSceneAdds = source.gate0CandidateSceneAdds;
        out.gate0CandidateSceneRemoves = source.gate0CandidateSceneRemoves;
        out.gate0DiagnosticHeavyOps = source.gate0DiagnosticHeavyOps;
        return out;
    }

    private static SystemSnapshot copy(SystemSnapshot source) {
        SystemSnapshot out = new SystemSnapshot();
        if (source == null) return out;
        out.systemTotalBytes = source.systemTotalBytes;
        out.systemAvailableBytes = source.systemAvailableBytes;
        out.systemThresholdBytes = source.systemThresholdBytes;
        out.systemLowMemory = source.systemLowMemory;
        out.systemMemoryStatus = source.systemMemoryStatus;
        out.javaHeapUsedBytes = source.javaHeapUsedBytes;
        out.javaHeapCommittedBytes = source.javaHeapCommittedBytes;
        out.javaHeapMaxBytes = source.javaHeapMaxBytes;
        out.nativeHeapAllocatedBytes = source.nativeHeapAllocatedBytes;
        out.nativeHeapSizeBytes = source.nativeHeapSizeBytes;
        out.nativeHeapFreeBytes = source.nativeHeapFreeBytes;
        out.processPssKb = source.processPssKb;
        out.processRssKb = source.processRssKb;
        out.processPrivateDirtyKb = source.processPrivateDirtyKb;
        out.processPrivateCleanKb = source.processPrivateCleanKb;
        out.processSharedDirtyKb = source.processSharedDirtyKb;
        out.processSharedCleanKb = source.processSharedCleanKb;
        out.processMemoryStatus = source.processMemoryStatus;
        out.runtimeMappedBytes = source.runtimeMappedBytes;
        out.runtimeReadBytes = source.runtimeReadBytes;
        out.runtimeKnownUploadBytes = source.runtimeKnownUploadBytes;
        out.vegetationSourceReadBytes = source.vegetationSourceReadBytes;
        out.vegetationKnownUploadBytes = source.vegetationKnownUploadBytes;
        out.vegetationLogicalPayloadBytes = source.vegetationLogicalPayloadBytes;
        out.runtimeResidentCacheBytes = source.runtimeResidentCacheBytes;
        out.runtimeDecodeScratchBytes = source.runtimeDecodeScratchBytes;
        out.runtimeMemoryStatus = source.runtimeMemoryStatus;
        out.thermalStatus = source.thermalStatus;
        out.thermalStatusSource = source.thermalStatusSource;
        out.samplingDurationNs = source.samplingDurationNs;
        out.gcCount = source.gcCount;
        out.gcTimeNs = source.gcTimeNs;
        return out;
    }

    private static StringBuilder appendContext(
            StringBuilder out, String name, ContextSnapshot context) {
        ContextSnapshot value = context == null ? new ContextSnapshot() : context;
        field(out, name, null);
        out.setLength(out.length() - 4);
        out.append('{');
        field(out, "buildId", value.buildId).append(',');
        field(out, "installedApkSha256", value.installedApkSha256).append(',');
        field(out, "stagePath", value.stagePath).append(',');
        field(out, "stageHash", value.stageHash).append(',');
        field(out, "stageHashStatus", value.stageHashStatus).append(',');
        field(out, "stageKind", value.stageKind).append(',');
        out.append("\"stageRenderableCount\":").append(value.stageRenderableCount).append(',');
        field(out, "settingsHash", value.settingsHash).append(',');
        field(out, "cameraHash", value.cameraHash).append(',');
        field(out, "proofStableContextHash", value.proofStableContextHash).append(',');
        field(out, "proofOutputContextHash", value.proofOutputContextHash).append(',');
        field(out, "proofMotionStartHash", value.proofMotionStartHash).append(',');
        field(out, "requestedIsolation", value.requestedIsolation).append(',');
        field(out, "actualIsolation", value.actualIsolation).append(',');
        field(out, "actualPassSet", value.actualPassSet).append(',');
        field(out, "weather", value.weather).append(',');
        out.append("\"timeOfDay\":").append(number(value.timeOfDay)).append(',');
        out.append("\"timePaused\":").append(value.timePaused).append(',')
            .append("\"timeTransitioning\":").append(value.timeTransitioning).append(',');
        field(out, "quality", value.quality).append(',');
        field(out, "dynamicResolutionPolicy",
            value.dynamicResolutionPolicy).append(',');
        out.append("\"dynamicResolutionHomogeneousRequested\":")
            .append(value.dynamicResolutionHomogeneousRequested).append(',');
        field(out, "dynamicResolutionPolicyActual",
            value.dynamicResolutionPolicyActual).append(',');
        out.append("\"dynamicResolutionHomogeneousActual\":")
            .append(value.dynamicResolutionHomogeneousActual).append(',');
        out.append("\"sceneEntityCount\":").append(value.sceneEntityCount).append(',')
            .append("\"sceneRenderableCount\":").append(value.sceneRenderableCount).append(',')
            .append("\"sceneLightCount\":").append(value.sceneLightCount).append(',')
            .append("\"primitiveCount\":").append(value.primitiveCount).append(',')
            .append("\"renderableInstanceCount\":").append(value.renderableInstanceCount).append(',')
            .append("\"shadowCasterCount\":").append(value.shadowCasterCount).append(',')
            .append("\"shadowReceiverCount\":").append(value.shadowReceiverCount).append(',')
            .append("\"grassInstanceCount\":").append(value.grassInstanceCount).append(',')
            .append("\"grassTileCount\":").append(value.grassTileCount).append(',')
            .append("\"flowerInstanceCount\":").append(value.flowerInstanceCount).append(',')
            .append("\"flowerRenderGroupCount\":").append(value.flowerRenderGroupCount).append(',')
            .append("\"vegetationTextureResolution\":")
            .append(value.vegetationTextureResolution).append(',');
        field(out, "diagnosticMode", value.diagnosticMode).append(',');
        field(out, "renderOptimizationRequestedMode",
            value.renderOptimizationRequestedMode).append(',');
        field(out, "renderOptimizationActualMode",
            value.renderOptimizationActualMode).append(',');
        field(out, "renderOptimizationGovernorState",
            value.renderOptimizationGovernorState).append(',');
        out.append("\"renderOptimizationOutputChanged\":")
            .append(value.renderOptimizationOutputChanged).append(',')
            .append("\"renderOptimizationBaselineRestored\":")
            .append(value.renderOptimizationBaselineRestored).append(',');
        field(out, "renderOptimizationFallbackReason",
            value.renderOptimizationFallbackReason).append(',');
        field(out, "renderOptimizationStatus",
            value.renderOptimizationStatus).append(',');
        out.append("\"taaFeedbackDiscriminatorActive\":")
            .append(value.taaFeedbackDiscriminatorActive).append(',')
            .append("\"taaFeedbackRequested\":")
            .append(value.taaFeedbackRequested).append(',')
            .append("\"taaFeedbackActual\":")
            .append(value.taaFeedbackActual).append(',')
            .append("\"taaFeedbackHistoryClearCount\":")
            .append(value.taaFeedbackHistoryClearCount).append(',');
        field(out, "taaHistoryRequestedMode", value.taaHistoryRequestedMode).append(',');
        field(out, "taaHistoryActualMode", value.taaHistoryActualMode).append(',');
        field(out, "taaFeedbackStatus", value.taaFeedbackStatus).append(',');
        out.append("\"diagnosticGrassVisible\":").append(value.diagnosticGrassVisible).append(',')
            .append("\"diagnosticFlowersVisible\":").append(value.diagnosticFlowersVisible).append(',')
            .append("\"diagnosticAoEnabled\":").append(value.diagnosticAoEnabled).append(',')
            .append("\"diagnosticShadowsEnabled\":").append(value.diagnosticShadowsEnabled).append(',');
        field(out, "diagnosticAoApplyStatus", value.diagnosticAoApplyStatus).append(',');
        field(out, "diagnosticShadowsApplyStatus", value.diagnosticShadowsApplyStatus).append(',');
        out.append("\"visibleGrassInstanceCount\":").append(value.visibleGrassInstanceCount).append(',')
            .append("\"visibleFlowerInstanceCount\":").append(value.visibleFlowerInstanceCount).append(',')
            .append("\"grassSourceTriangleCount\":").append(value.grassSourceTriangleCount).append(',')
            .append("\"flowerSourceTriangleCount\":").append(value.flowerSourceTriangleCount).append(',')
            .append("\"visibleVegetationSourceTriangleCount\":")
                .append(value.visibleVegetationSourceTriangleCount).append(',');
        field(out, "diagnosticVegetationMode", value.diagnosticVegetationMode).append(',');
        field(out, "runtimeVegetationMaterialTier",
            value.runtimeVegetationMaterialTier).append(',');
        field(out, "tesseraVegetationImportanceStatus",
            value.tesseraVegetationImportanceStatus).append(',');
        out.append("\"tesseraVegetationExactGroups\":")
            .append(value.tesseraVegetationExactGroups).append(',');
        out.append("\"tesseraVegetationMobileGroups\":")
            .append(value.tesseraVegetationMobileGroups).append(',');
        out.append("\"tesseraVegetationMaskedGroups\":")
            .append(value.tesseraVegetationMaskedGroups).append(',');
        out.append("\"tesseraVegetationOpaqueGroups\":")
            .append(value.tesseraVegetationOpaqueGroups).append(',');
        out.append("\"tesseraVegetationImportanceRevision\":")
            .append(value.tesseraVegetationImportanceRevision).append(',');
        out.append("\"tesseraVegetationMaterialSwitches\":")
            .append(value.tesseraVegetationMaterialSwitches).append(',');
        out.append("\"diagnosticDoubleSided\":").append(value.diagnosticDoubleSided).append(',');
        field(out, "diagnosticVegetationReadbackStatus",
            value.diagnosticVegetationReadbackStatus).append(',');
        out.append("\"diagnosticActiveMaterialCount\":")
            .append(value.diagnosticActiveMaterialCount).append(',');
        field(out, "diagnosticMaterialHandleFingerprint",
            value.diagnosticMaterialHandleFingerprint).append(',');
        out.append("\"diagnosticMaskThresholdMinimum\":")
            .append(number(value.diagnosticMaskThresholdMinimum)).append(',')
            .append("\"diagnosticMaskThresholdMaximum\":")
            .append(number(value.diagnosticMaskThresholdMaximum)).append(',')
            .append("\"environmentRevision\":").append(value.environmentRevision).append(',')
            .append("\"postStateRevision\":").append(value.postStateRevision).append(',')
            .append("\"indirectLightRevision\":").append(value.indirectLightRevision).append(',');
        field(out, "cloudStateFingerprint", value.cloudStateFingerprint).append(',');
        field(out, "logicalContentFingerprint", value.logicalContentFingerprint);
        return out.append('}');
    }

    private static StringBuilder timing(StringBuilder out, String name, Samples samples) {
        field(out, name, null);
        out.setLength(out.length() - 4);
        return out.append('{')
            .append("\"samples\":").append(samples.count()).append(',')
            .append("\"mean\":").append(number(samples.mean())).append(',')
            .append("\"p50\":").append(number(samples.percentile(0.50f))).append(',')
            .append("\"p95\":").append(number(samples.percentile(0.95f))).append(',')
            .append("\"p99\":").append(number(samples.percentile(0.99f))).append(',')
            .append("\"worst\":").append(number(samples.max())).append('}');
    }

    private static StringBuilder sample(StringBuilder out, String name, Samples samples) {
        field(out, name, null);
        out.setLength(out.length() - 4);
        return out.append('{')
            .append("\"samples\":").append(samples.count()).append(',')
            .append("\"min\":").append(number(samples.percentile(0.0f))).append(',')
            .append("\"p50\":").append(number(samples.percentile(0.50f))).append(',')
            .append("\"p95\":").append(number(samples.percentile(0.95f))).append(',')
            .append("\"max\":").append(number(samples.max())).append('}');
    }

    private static StringBuilder longSample(
            StringBuilder out, String name, LongSamples samples) {
        field(out, name, null);
        out.setLength(out.length() - 4);
        return out.append('{')
            .append("\"samples\":").append(samples.count()).append(',')
            .append("\"min\":").append(samples.min()).append(',')
            .append("\"p50\":").append(samples.percentile(0.50f)).append(',')
            .append("\"p95\":").append(samples.percentile(0.95f)).append(',')
            .append("\"max\":").append(samples.max()).append('}');
    }

    private static StringBuilder system(
            StringBuilder out, String name, SystemSnapshot system) {
        SystemSnapshot value = system == null ? new SystemSnapshot() : system;
        field(out, name, null);
        out.setLength(out.length() - 4);
        out.append('{')
            .append("\"systemTotalBytes\":").append(value.systemTotalBytes).append(',')
            .append("\"systemAvailableBytes\":").append(value.systemAvailableBytes).append(',')
            .append("\"systemUsedBytes\":")
                .append(differenceKnown(
                    value.systemTotalBytes, value.systemAvailableBytes)).append(',')
            .append("\"systemThresholdBytes\":").append(value.systemThresholdBytes).append(',')
            .append("\"systemLowMemory\":").append(value.systemLowMemory).append(',')
            ;
        field(out, "systemMemoryStatus", value.systemMemoryStatus).append(',');
        out
            .append("\"javaHeapUsedBytes\":").append(value.javaHeapUsedBytes).append(',')
            .append("\"javaHeapCommittedBytes\":").append(value.javaHeapCommittedBytes).append(',')
            .append("\"javaHeapMaxBytes\":").append(value.javaHeapMaxBytes).append(',')
            .append("\"nativeHeapAllocatedBytes\":").append(value.nativeHeapAllocatedBytes).append(',')
            .append("\"nativeHeapSizeBytes\":").append(value.nativeHeapSizeBytes).append(',')
            .append("\"nativeHeapFreeBytes\":").append(value.nativeHeapFreeBytes).append(',')
            .append("\"processPssKb\":").append(value.processPssKb).append(',')
            .append("\"processRssKb\":").append(value.processRssKb).append(',')
            .append("\"processPrivateDirtyKb\":").append(value.processPrivateDirtyKb).append(',')
            .append("\"processPrivateCleanKb\":").append(value.processPrivateCleanKb).append(',')
            .append("\"processSharedDirtyKb\":").append(value.processSharedDirtyKb).append(',')
            .append("\"processSharedCleanKb\":").append(value.processSharedCleanKb).append(',');
        field(out, "processMemoryStatus", value.processMemoryStatus).append(',');
        out
            .append("\"runtimeMappedBytes\":").append(value.runtimeMappedBytes).append(',')
            .append("\"runtimeReadBytes\":").append(value.runtimeReadBytes).append(',')
            .append("\"runtimeKnownUploadBytes\":").append(value.runtimeKnownUploadBytes).append(',')
            .append("\"vegetationSourceReadBytes\":")
                .append(value.vegetationSourceReadBytes).append(',')
            .append("\"vegetationKnownUploadBytes\":")
                .append(value.vegetationKnownUploadBytes).append(',')
            .append("\"vegetationLogicalPayloadBytes\":")
                .append(value.vegetationLogicalPayloadBytes).append(',')
            .append("\"runtimeResidentCacheBytes\":").append(value.runtimeResidentCacheBytes).append(',')
            .append("\"runtimeDecodeScratchBytes\":").append(value.runtimeDecodeScratchBytes).append(',');
        field(out, "runtimeMemoryStatus", value.runtimeMemoryStatus).append(',');
        out
            .append("\"thermalStatus\":").append(value.thermalStatus).append(',');
        field(out, "thermalStatusSource", value.thermalStatusSource).append(',');
        out.append("\"samplingDurationNs\":").append(value.samplingDurationNs).append(',')
            .append("\"gcCount\":").append(value.gcCount).append(',')
            .append("\"gcTimeNs\":").append(value.gcTimeNs);
        return out.append('}');
    }

    private String ramZone() {
        if (peakProcessPssKb < 0L) return "UNKNOWN";
        long pssBytes = peakProcessPssKb > Long.MAX_VALUE / 1024L
            ? Long.MAX_VALUE : peakProcessPssKb * 1024L;
        if (lowMemoryObserved || pssBytes >= 2_000_000_000L) return "DANGER";
        if (pssBytes >= 1_700_000_000L) return "INVESTIGATE_REWORK";
        if (pssBytes >= 1_500_000_000L) return "WARNING";
        if (pssBytes >= 1_200_000_000L) return "ALLOWED_HEAVY";
        return "NORMAL";
    }

    private String ramHeadroomStatus() {
        if (lowMemoryObserved) return "ANDROID_LOW_MEMORY";
        if (minimumSystemAvailableBytes < 0L) return "UNKNOWN";
        long threshold = startSystem == null ? -1L : startSystem.systemThresholdBytes;
        if (threshold < 0L && endSystem != null) threshold = endSystem.systemThresholdBytes;
        if (threshold < 0L) return "AVAILABLE_THRESHOLD_UNKNOWN";
        long headroom = minimumSystemAvailableBytes - threshold;
        if (headroom <= 0L) return "BELOW_THRESHOLD";
        if (headroom < 512L * 1024L * 1024L) return "WARNING_LT_512_MIB";
        if (headroom < 1024L * 1024L * 1024L) return "CAUTION_LT_1_GIB";
        return "AVAILABLE";
    }

    private StringBuilder appendDynamicRamBudget(StringBuilder out) {
        SolumDynamicRamBudget.Snapshot value = dynamicRamBudget.snapshot();
        out.append("\"dynamicRamBudget\":{");
        field(out, "schema", value.schema).append(',');
        field(out, "policy", value.policy).append(',');
        field(out, "status", value.status).append(',');
        field(out, "reason", value.reason).append(',');
        out.append("\"sampleCount\":").append(value.sampleCount).append(',')
            .append("\"validSystemSampleCount\":")
                .append(value.validSystemSampleCount).append(',')
            .append("\"minimumSystemAvailableBytes\":")
                .append(value.minimumSystemAvailableBytes).append(',')
            .append("\"maximumSystemAvailableBytes\":")
                .append(value.maximumSystemAvailableBytes).append(',')
            .append("\"observedAvailableRangeBytes\":")
                .append(value.observedAvailableRangeBytes).append(',')
            .append("\"protectedReserveBytes\":")
                .append(value.protectedReserveBytes).append(',')
            .append("\"systemAdmissionUpperBoundBytes\":")
                .append(value.systemAdmissionUpperBoundBytes).append(',')
            .append("\"javaAdmissionUpperBoundBytes\":")
                .append(value.javaAdmissionUpperBoundBytes).append(',')
            .append("\"nativeOrMappedAdmissionUpperBoundBytes\":")
                .append(value.nativeOrMappedAdmissionUpperBoundBytes).append(',')
            .append("\"peakProcessPssKb\":").append(value.peakProcessPssKb).append(',');
        field(out, "processPssZone", value.processPssZone).append(',');
        out.append("\"lowMemoryObserved\":").append(value.lowMemoryObserved).append(',')
            .append("\"worstThermalStatus\":").append(value.worstThermalStatus).append(',');
        field(out, "vulkanHeapBudgetStatus", value.vulkanHeapBudgetStatus).append(',');
        field(out, "gpuResidencyStatus", value.gpuResidencyStatus).append(',');
        out.append("\"activeCacheBudgetBytes\":")
            .append(value.activeCacheBudgetBytes).append('}');
        return out;
    }

    private static StringBuilder deltaField(
            StringBuilder out, String name, long start, long end) {
        return out.append('\"').append(escape(name)).append("\":")
            .append(delta(end, start));
    }

    private static long delta(long end, long start) {
        return Math.max(0L, end - start);
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        out.append('\"').append(escape(name)).append("\":");
        if (value == null) return out.append("null");
        return out.append('\"').append(escape(safe(value))).append('\"');
    }

    private static String escape(String value) {
        return safe(value).replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN" : value;
    }

    private static boolean isJsonObject(String value) {
        return value != null && value.length() >= 2
            && value.charAt(0) == '{'
            && value.charAt(value.length() - 1) == '}';
    }

    private static String number(double value) {
        if (!Double.isFinite(value)) return "null";
        return String.format(Locale.US, "%.6f", value);
    }

    private static String one(float value) {
        return String.format(Locale.US, "%.1f", value);
    }

    private static String two(float value) {
        return String.format(Locale.US, "%.2f", value);
    }

    private static String meanP95(Samples samples) {
        return one(samples.mean()) + "/" + one(samples.percentile(0.95f));
    }

    private static long pss(SystemSnapshot snapshot) {
        return snapshot == null ? -1L : snapshot.processPssKb;
    }

    private static long available(SystemSnapshot snapshot) {
        return snapshot == null ? -1L : snapshot.systemAvailableBytes;
    }

    private static long runtimeMapped(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.runtimeMappedBytes;
    }

    private static long runtimeRead(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.runtimeReadBytes;
    }

    private static long runtimeUpload(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.runtimeKnownUploadBytes;
    }

    private static long vegetationRead(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.vegetationSourceReadBytes;
    }

    private static long vegetationUpload(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.vegetationKnownUploadBytes;
    }

    private static long vegetationLogical(SystemSnapshot snapshot) {
        return snapshot == null ? 0L : snapshot.vegetationLogicalPayloadBytes;
    }

    private static String thermal(SystemSnapshot snapshot) {
        return snapshot == null ? "unavailable"
            : snapshot.thermalStatus + "(" + safe(snapshot.thermalStatusSource) + ")";
    }

    private static long seconds(long nanos) {
        return Math.min(nanos, Long.MAX_VALUE - 999_999_999L) / 1_000_000_000L;
    }

    private static long maxKnown(long current, long candidate) {
        if (candidate < 0L) return current;
        return current < 0L ? candidate : Math.max(current, candidate);
    }

    private static long differenceKnown(long total, long available) {
        if (total < 0L || available < 0L) return -1L;
        return Math.max(0L, total - available);
    }
}
