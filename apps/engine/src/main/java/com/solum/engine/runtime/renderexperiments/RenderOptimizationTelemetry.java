package com.solum.engine.runtime.renderexperiments;

import java.util.Arrays;

/** Bounded, allocation-free-per-frame telemetry for the Render Lab overlay and one-tap capture. */
public final class RenderOptimizationTelemetry {
    private static final int CAPACITY = 128;
    private final float[] callbackMs = new float[CAPACITY];
    private int callbackSequence;
    private long presentedFrames;
    private long rejectedFrames;
    private long cacheReused;
    private long cacheInvalidated;
    private long shade1x;
    private long shade2x;
    private long shade4x;
    private float gpuFrameP50Ms = -1.0f;
    private float gpuFrameP95Ms = -1.0f;
    private float mainColorP50Ms = -1.0f;
    private long pssBytes = -1L;
    private int thermalStatus = -1;

    public synchronized void recordFrame(float cpuCallbackMs, boolean presented) {
        callbackMs[callbackSequence++ % CAPACITY] = finiteNonNegative(cpuCallbackMs);
        if (presented) presentedFrames++;
        else rejectedFrames++;
    }

    public synchronized void updateGpuPassSnapshot(
            float frameP50Ms,
            float frameP95Ms,
            float colorP50Ms) {
        gpuFrameP50Ms = finiteOrUnavailable(frameP50Ms);
        gpuFrameP95Ms = finiteOrUnavailable(frameP95Ms);
        mainColorP50Ms = finiteOrUnavailable(colorP50Ms);
    }

    public synchronized void recordCache(boolean reused) {
        if (reused) cacheReused++;
        else cacheInvalidated++;
    }

    public synchronized void recordSpatialRates(long count1x, long count2x, long count4x) {
        shade1x += Math.max(0L, count1x);
        shade2x += Math.max(0L, count2x);
        shade4x += Math.max(0L, count4x);
    }

    public synchronized void updateSlowState(long currentPssBytes, int currentThermalStatus) {
        pssBytes = currentPssBytes < 0L ? -1L : currentPssBytes;
        thermalStatus = currentThermalStatus;
    }

    public synchronized float callbackP95Ms() {
        int count = Math.min(callbackSequence, CAPACITY);
        if (count <= 0) return -1.0f;
        float[] copy = Arrays.copyOf(callbackMs, count);
        Arrays.sort(copy);
        return copy[Math.min(count - 1, (int)Math.ceil(count * 0.95) - 1)];
    }

    public synchronized float presentedFps(float measurementSeconds) {
        return measurementSeconds > 0.0f
            ? presentedFrames / measurementSeconds : -1.0f;
    }

    public synchronized float cacheReusePercent() {
        long total = cacheReused + cacheInvalidated;
        return total > 0L ? 100.0f * cacheReused / total : -1.0f;
    }

    public synchronized float invalidationPercent() {
        long total = cacheReused + cacheInvalidated;
        return total > 0L ? 100.0f * cacheInvalidated / total : -1.0f;
    }

    public synchronized float spatialPercent1x() { return spatialPercent(shade1x); }
    public synchronized float spatialPercent2x() { return spatialPercent(shade2x); }
    public synchronized float spatialPercent4x() { return spatialPercent(shade4x); }
    public synchronized float gpuFrameP50Ms() { return gpuFrameP50Ms; }
    public synchronized float gpuFrameP95Ms() { return gpuFrameP95Ms; }
    public synchronized float mainColorP50Ms() { return mainColorP50Ms; }
    public synchronized long pssBytes() { return pssBytes; }
    public synchronized int thermalStatus() { return thermalStatus; }
    public synchronized long presentedFrames() { return presentedFrames; }
    public synchronized long rejectedFrames() { return rejectedFrames; }

    public synchronized void resetModuleCounters() {
        cacheReused = 0L;
        cacheInvalidated = 0L;
        shade1x = 0L;
        shade2x = 0L;
        shade4x = 0L;
    }

    private float spatialPercent(long value) {
        long total = shade1x + shade2x + shade4x;
        return total > 0L ? 100.0f * value / total : -1.0f;
    }

    private static float finiteNonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private static float finiteOrUnavailable(float value) {
        return Float.isFinite(value) && value >= 0.0f ? value : -1.0f;
    }
}
