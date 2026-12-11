package com.solum.engine.environment.p63;

/**
 * Pure-data, observe-only RAM admission estimate.
 *
 * <p>This class does not allocate, evict, poll Android, or infer Vulkan residency. It only turns
 * already captured slow samples into conservative upper bounds. The production cache budget stays
 * zero until a later device-measured policy explicitly promotes it.</p>
 */
public final class SolumDynamicRamBudget {
    public static final String SCHEMA = "solum.dynamic_ram_budget/v1";
    public static final String POLICY = "OBSERVE_ONLY_ACTIVE_CACHE_BUDGET_ZERO";
    public static final String STATUS_READY = "OBSERVE_READY";
    public static final String STATUS_MEMORY_UNAVAILABLE =
        "UNAVAILABLE_REQUIRED_SYSTEM_MEMORY";
    public static final String STATUS_THERMAL_UNAVAILABLE =
        "UNAVAILABLE_THERMAL_STATUS";
    public static final String STATUS_LOW_MEMORY = "BLOCKED_ANDROID_LOW_MEMORY";
    public static final String STATUS_THERMAL =
        "BLOCKED_THERMAL_MODERATE_OR_HIGHER";
    public static final String STATUS_NO_HEADROOM =
        "BLOCKED_NO_CONSERVATIVE_HEADROOM";
    public static final String RESIDENCY_UNAVAILABLE = "UNAVAILABLE_NO_PUBLIC_READBACK";

    public static final String ZONE_UNAVAILABLE = "UNAVAILABLE";
    public static final String ZONE_NORMAL = "NORMAL";
    public static final String ZONE_ALLOWED_HEAVY = "ALLOWED_HEAVY";
    public static final String ZONE_WARNING = "WARNING";
    public static final String ZONE_INVESTIGATE_REWORK = "INVESTIGATE_REWORK";
    public static final String ZONE_DANGER = "DANGER";

    public static final long NORMAL_LIMIT_BYTES = 1_200_000_000L;
    public static final long ALLOWED_HEAVY_LIMIT_BYTES = 1_500_000_000L;
    public static final long WARNING_LIMIT_BYTES = 1_700_000_000L;
    public static final long DANGER_LIMIT_BYTES = 2_000_000_000L;

    /** Android thermal status 2 is MODERATE; status 0/1 is NONE/LIGHT. */
    public static final int FIRST_BLOCKING_THERMAL_STATUS = 2;

    public static final class Sample {
        public long systemTotalBytes = -1L;
        public long systemAvailableBytes = -1L;
        public long systemThresholdBytes = -1L;
        public boolean androidMemoryInfoAvailable;
        public boolean androidLowMemory;
        public long javaHeapUsedBytes = -1L;
        public long javaHeapMaxBytes = -1L;
        public long processPssKb = -1L;
        public long processPrivateDirtyKb = -1L;
        public int thermalStatus = -1;
    }

    public static final class Snapshot {
        public final String schema;
        public final String policy;
        public final String status;
        public final String reason;
        public final int sampleCount;
        public final int validSystemSampleCount;
        public final int validJavaHeapSampleCount;
        public final int validProcessSampleCount;
        public final int validThermalSampleCount;
        public final long minimumSystemTotalBytes;
        public final long minimumSystemAvailableBytes;
        public final long maximumSystemAvailableBytes;
        public final long maximumSystemThresholdBytes;
        public final long observedAvailableRangeBytes;
        public final long protectedReserveBytes;
        public final long systemAdmissionUpperBoundBytes;
        public final long peakJavaHeapUsedBytes;
        public final long minimumJavaHeapMaxBytes;
        public final long javaAdmissionUpperBoundBytes;
        public final long nativeOrMappedAdmissionUpperBoundBytes;
        public final long peakProcessPssKb;
        public final long peakProcessPrivateDirtyKb;
        public final String processPssZone;
        public final boolean lowMemoryObserved;
        public final int worstThermalStatus;
        public final String vulkanHeapBudgetStatus;
        public final String gpuResidencyStatus;
        public final long activeCacheBudgetBytes;

        private Snapshot(
                String status,
                String reason,
                int sampleCount,
                int validSystemSampleCount,
                int validJavaHeapSampleCount,
                int validProcessSampleCount,
                int validThermalSampleCount,
                long minimumSystemTotalBytes,
                long minimumSystemAvailableBytes,
                long maximumSystemAvailableBytes,
                long maximumSystemThresholdBytes,
                long observedAvailableRangeBytes,
                long protectedReserveBytes,
                long systemAdmissionUpperBoundBytes,
                long peakJavaHeapUsedBytes,
                long minimumJavaHeapMaxBytes,
                long javaAdmissionUpperBoundBytes,
                long nativeOrMappedAdmissionUpperBoundBytes,
                long peakProcessPssKb,
                long peakProcessPrivateDirtyKb,
                String processPssZone,
                boolean lowMemoryObserved,
                int worstThermalStatus) {
            this.schema = SCHEMA;
            this.policy = POLICY;
            this.status = status;
            this.reason = reason;
            this.sampleCount = sampleCount;
            this.validSystemSampleCount = validSystemSampleCount;
            this.validJavaHeapSampleCount = validJavaHeapSampleCount;
            this.validProcessSampleCount = validProcessSampleCount;
            this.validThermalSampleCount = validThermalSampleCount;
            this.minimumSystemTotalBytes = minimumSystemTotalBytes;
            this.minimumSystemAvailableBytes = minimumSystemAvailableBytes;
            this.maximumSystemAvailableBytes = maximumSystemAvailableBytes;
            this.maximumSystemThresholdBytes = maximumSystemThresholdBytes;
            this.observedAvailableRangeBytes = observedAvailableRangeBytes;
            this.protectedReserveBytes = protectedReserveBytes;
            this.systemAdmissionUpperBoundBytes = systemAdmissionUpperBoundBytes;
            this.peakJavaHeapUsedBytes = peakJavaHeapUsedBytes;
            this.minimumJavaHeapMaxBytes = minimumJavaHeapMaxBytes;
            this.javaAdmissionUpperBoundBytes = javaAdmissionUpperBoundBytes;
            this.nativeOrMappedAdmissionUpperBoundBytes =
                nativeOrMappedAdmissionUpperBoundBytes;
            this.peakProcessPssKb = peakProcessPssKb;
            this.peakProcessPrivateDirtyKb = peakProcessPrivateDirtyKb;
            this.processPssZone = processPssZone;
            this.lowMemoryObserved = lowMemoryObserved;
            this.worstThermalStatus = worstThermalStatus;
            this.vulkanHeapBudgetStatus = RESIDENCY_UNAVAILABLE;
            this.gpuResidencyStatus = RESIDENCY_UNAVAILABLE;
            this.activeCacheBudgetBytes = 0L;
        }
    }

    private int sampleCount;
    private int validSystemSampleCount;
    private int validJavaHeapSampleCount;
    private int validProcessSampleCount;
    private int validThermalSampleCount;
    private long minimumSystemTotalBytes = -1L;
    private long minimumSystemAvailableBytes = -1L;
    private long maximumSystemAvailableBytes = -1L;
    private long maximumSystemThresholdBytes = -1L;
    private long peakJavaHeapUsedBytes = -1L;
    private long minimumJavaHeapMaxBytes = -1L;
    private long peakProcessPssKb = -1L;
    private long peakProcessPrivateDirtyKb = -1L;
    private boolean lowMemoryObserved;
    private int worstThermalStatus = -1;

    public void reset() {
        sampleCount = 0;
        validSystemSampleCount = 0;
        validJavaHeapSampleCount = 0;
        validProcessSampleCount = 0;
        validThermalSampleCount = 0;
        minimumSystemTotalBytes = -1L;
        minimumSystemAvailableBytes = -1L;
        maximumSystemAvailableBytes = -1L;
        maximumSystemThresholdBytes = -1L;
        peakJavaHeapUsedBytes = -1L;
        minimumJavaHeapMaxBytes = -1L;
        peakProcessPssKb = -1L;
        peakProcessPrivateDirtyKb = -1L;
        lowMemoryObserved = false;
        worstThermalStatus = -1;
    }

    public void addSample(Sample sample) {
        sampleCount++;
        if (sample == null) return;

        if (sample.androidMemoryInfoAvailable
                && sample.systemTotalBytes > 0L
                && sample.systemAvailableBytes >= 0L
                && sample.systemThresholdBytes >= 0L) {
            validSystemSampleCount++;
            minimumSystemTotalBytes = minKnown(
                minimumSystemTotalBytes, sample.systemTotalBytes);
            minimumSystemAvailableBytes = minKnown(
                minimumSystemAvailableBytes, sample.systemAvailableBytes);
            maximumSystemAvailableBytes = maxKnown(
                maximumSystemAvailableBytes, sample.systemAvailableBytes);
            maximumSystemThresholdBytes = maxKnown(
                maximumSystemThresholdBytes, sample.systemThresholdBytes);
            lowMemoryObserved |= sample.androidLowMemory;
        }

        if (sample.javaHeapUsedBytes >= 0L && sample.javaHeapMaxBytes >= 0L) {
            validJavaHeapSampleCount++;
            peakJavaHeapUsedBytes = maxKnown(
                peakJavaHeapUsedBytes, sample.javaHeapUsedBytes);
            minimumJavaHeapMaxBytes = minKnown(
                minimumJavaHeapMaxBytes, sample.javaHeapMaxBytes);
        }

        if (sample.processPssKb >= 0L) {
            validProcessSampleCount++;
            peakProcessPssKb = maxKnown(peakProcessPssKb, sample.processPssKb);
        }
        if (sample.processPrivateDirtyKb >= 0L) {
            peakProcessPrivateDirtyKb = maxKnown(
                peakProcessPrivateDirtyKb, sample.processPrivateDirtyKb);
        }
        if (sample.thermalStatus >= 0) {
            validThermalSampleCount++;
            worstThermalStatus = Math.max(worstThermalStatus, sample.thermalStatus);
        }
    }

    public Snapshot snapshot() {
        long observedRange = validSystemSampleCount <= 0
            ? -1L
            : subtractFloorZero(maximumSystemAvailableBytes,
                minimumSystemAvailableBytes);
        long protectedReserve = validSystemSampleCount <= 0
            ? -1L
            : saturatingAdd(maximumSystemThresholdBytes,
                Math.max(maximumSystemThresholdBytes, observedRange));

        String status;
        String reason;
        long systemUpperBound = 0L;
        if (validSystemSampleCount <= 0) {
            status = STATUS_MEMORY_UNAVAILABLE;
            reason = "Android total/available/threshold memory sample is unavailable";
        } else if (lowMemoryObserved) {
            status = STATUS_LOW_MEMORY;
            reason = "Android lowMemory was observed";
        } else if (validThermalSampleCount <= 0) {
            status = STATUS_THERMAL_UNAVAILABLE;
            reason = "Thermal status is unavailable for a guarded admission estimate";
        } else if (worstThermalStatus >= FIRST_BLOCKING_THERMAL_STATUS) {
            status = STATUS_THERMAL;
            reason = "Thermal status reached MODERATE or higher";
        } else if (minimumSystemAvailableBytes <= protectedReserve) {
            status = STATUS_NO_HEADROOM;
            reason = "Minimum available memory does not exceed the protected reserve";
        } else {
            status = STATUS_READY;
            reason = "Conservative observe-only upper bounds are available";
            systemUpperBound = subtractFloorZero(
                minimumSystemAvailableBytes, protectedReserve);
        }

        long javaHeadroom = validJavaHeapSampleCount <= 0
            ? 0L
            : subtractFloorZero(minimumJavaHeapMaxBytes, peakJavaHeapUsedBytes);
        long javaUpperBound = Math.min(systemUpperBound, javaHeadroom);
        return new Snapshot(
            status,
            reason,
            sampleCount,
            validSystemSampleCount,
            validJavaHeapSampleCount,
            validProcessSampleCount,
            validThermalSampleCount,
            minimumSystemTotalBytes,
            minimumSystemAvailableBytes,
            maximumSystemAvailableBytes,
            maximumSystemThresholdBytes,
            observedRange,
            protectedReserve,
            systemUpperBound,
            peakJavaHeapUsedBytes,
            minimumJavaHeapMaxBytes,
            javaUpperBound,
            systemUpperBound,
            peakProcessPssKb,
            peakProcessPrivateDirtyKb,
            classifyProcessPssKb(peakProcessPssKb),
            lowMemoryObserved,
            worstThermalStatus);
    }

    public static String classifyProcessPssKb(long processPssKb) {
        if (processPssKb < 0L) return ZONE_UNAVAILABLE;
        return classifyProcessPssBytes(saturatingMultiply(processPssKb, 1024L));
    }

    public static String classifyProcessPssBytes(long processPssBytes) {
        if (processPssBytes < 0L) return ZONE_UNAVAILABLE;
        if (processPssBytes >= DANGER_LIMIT_BYTES) return ZONE_DANGER;
        if (processPssBytes >= WARNING_LIMIT_BYTES) return ZONE_INVESTIGATE_REWORK;
        if (processPssBytes >= ALLOWED_HEAVY_LIMIT_BYTES) return ZONE_WARNING;
        if (processPssBytes >= NORMAL_LIMIT_BYTES) return ZONE_ALLOWED_HEAVY;
        return ZONE_NORMAL;
    }

    static long saturatingAdd(long left, long right) {
        if (left < 0L || right < 0L) return 0L;
        if (left > Long.MAX_VALUE - right) return Long.MAX_VALUE;
        return left + right;
    }

    static long saturatingMultiply(long left, long right) {
        if (left < 0L || right < 0L) return 0L;
        if (left == 0L || right == 0L) return 0L;
        if (left > Long.MAX_VALUE / right) return Long.MAX_VALUE;
        return left * right;
    }

    private static long subtractFloorZero(long left, long right) {
        if (left <= right || left < 0L || right < 0L) return 0L;
        return left - right;
    }

    private static long minKnown(long current, long value) {
        return current < 0L ? value : Math.min(current, value);
    }

    private static long maxKnown(long current, long value) {
        return current < 0L ? value : Math.max(current, value);
    }
}
