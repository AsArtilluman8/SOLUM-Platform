package com.solum.engine.environment.p63;

/**
 * Authoritative Patch 6 split between immutable world Cloud data, dynamic semantic deltas and
 * the current camera observation. It owns no renderer resources and is host-testable.
 */
public final class SolumCaelionCloudWorldStateV1 {
    public static final String SOURCE = "SOURCE";
    public static final String CANDIDATE =
        "CAELION_WORLD_EXACT_R_OCCUPANCY_V1";

    private boolean requested;
    private boolean resourceAvailable;
    private long resourceKey = Long.MIN_VALUE;
    private long worldStateKey = Long.MIN_VALUE;
    private long weatherKey = Long.MIN_VALUE;
    private long lightKey = Long.MIN_VALUE;
    private long previousCameraRevision = Long.MIN_VALUE;

    private long worldStateRevision;
    private long cameraRevision;
    private long currentViewRevision;
    private long worldBaseGeneration;
    private long worldBaseAgeFrames;
    private long worldBaseReuseFrames;
    private long worldBaseCurrentFrames;
    private long dynamicDeltaGeneration;
    private long dynamicDeltaCurrentFrames;
    private long currentViewGeneration;
    private long currentViewFrames;
    private long worldInvalidationCount;
    private long cameraOnlyChangeCount;
    private long cameraOnlyWorldReuseCount;
    private long staleCameraObservationCount;
    private long weatherInvalidationCount;
    private long lightInvalidationCount;
    private long lightningDeadlineCount;
    private long optimizationCpuNanos;
    private long residentBytesAdded;
    private long residentBytesReused;
    private String lastWorldInvalidationReason = "NOT_INITIALIZED";
    private String fallbackReason = "SOURCE_REQUESTED";

    public void configure(boolean requested, boolean available,
            long newResourceKey, long addedBytes, long reusedBytes) {
        long start = System.nanoTime();
        boolean availabilityChanged = available != resourceAvailable;
        this.requested = requested;
        resourceAvailable = available;
        residentBytesAdded = Math.max(0L, addedBytes);
        residentBytesReused = Math.max(0L, reusedBytes);
        if (available && (availabilityChanged || newResourceKey != resourceKey)) {
            resourceKey = newResourceKey;
            worldBaseGeneration++;
            worldBaseAgeFrames = 0L;
            worldBaseCurrentFrames++;
            worldInvalidationCount++;
            lastWorldInvalidationReason = "FORMATION_RESOURCE_GENERATION_CHANGED";
        }
        fallbackReason = !requested ? "SOURCE_REQUESTED"
            : !available ? "WORLD_OCCUPANCY_RESOURCE_UNAVAILABLE_SOURCE"
            : "NONE";
        optimizationCpuNanos += Math.max(0L, System.nanoTime() - start);
    }

    public void observe(long newWorldStateKey, long newWeatherKey,
            long newLightKey, long newCameraRevision, boolean lightningActive,
            boolean currentViewRendered, long frameCpuNanos) {
        if (previousCameraRevision != Long.MIN_VALUE
                && newCameraRevision < previousCameraRevision) {
            staleCameraObservationCount++;
            lastWorldInvalidationReason = "STALE_CAMERA_OBSERVATION_REJECTED_CURRENT_REQUIRED";
            optimizationCpuNanos += Math.max(0L, frameCpuNanos);
            return;
        }
        long oldWorldKey = worldStateKey;
        boolean worldChanged = newWorldStateKey != worldStateKey;
        boolean weatherChanged = newWeatherKey != weatherKey;
        boolean lightChanged = newLightKey != lightKey;
        boolean cameraChanged = newCameraRevision != previousCameraRevision;
        if (worldChanged) {
            worldStateKey = newWorldStateKey;
            worldStateRevision++;
            dynamicDeltaGeneration++;
            currentViewRevision++;
            lastWorldInvalidationReason =
                "DYNAMIC_DELTA_CHANGED_WORLD_OCCUPANCY_RETAINED";
        }
        if (weatherChanged && weatherKey != Long.MIN_VALUE) {
            weatherInvalidationCount++;
        }
        if (lightChanged && lightKey != Long.MIN_VALUE) {
            lightInvalidationCount++;
        }
        weatherKey = newWeatherKey;
        lightKey = newLightKey;
        if (lightningActive) lightningDeadlineCount++;
        cameraRevision = newCameraRevision;
        if (cameraChanged) {
            currentViewRevision++;
            if (previousCameraRevision != Long.MIN_VALUE && !worldChanged) {
                cameraOnlyChangeCount++;
                if (isEffective()) cameraOnlyWorldReuseCount++;
            }
            previousCameraRevision = newCameraRevision;
        }
        if (isEffective()) {
            worldBaseAgeFrames++;
            worldBaseReuseFrames++;
            dynamicDeltaCurrentFrames++;
        }
        if (currentViewRendered) {
            currentViewGeneration++;
            currentViewFrames++;
        }
        optimizationCpuNanos += Math.max(0L, frameCpuNanos);
        // Preserve the old key for tests/readability: camera-only means world really was equal.
        if (!worldChanged && oldWorldKey == newWorldStateKey && cameraChanged
                && isEffective()) {
            lastWorldInvalidationReason =
                "CAMERA_ONLY_CURRENT_VIEW_REGENERATED_WORLD_BASE_REUSED";
        }
    }

    public boolean isRequested() { return requested; }

    public void resetTelemetry() {
        worldStateKey = Long.MIN_VALUE;
        weatherKey = Long.MIN_VALUE;
        lightKey = Long.MIN_VALUE;
        previousCameraRevision = Long.MIN_VALUE;
        worldStateRevision = 0L;
        cameraRevision = 0L;
        currentViewRevision = 0L;
        worldBaseAgeFrames = 0L;
        worldBaseReuseFrames = 0L;
        dynamicDeltaGeneration = 0L;
        dynamicDeltaCurrentFrames = 0L;
        currentViewGeneration = 0L;
        currentViewFrames = 0L;
        worldInvalidationCount = 0L;
        cameraOnlyChangeCount = 0L;
        cameraOnlyWorldReuseCount = 0L;
        staleCameraObservationCount = 0L;
        weatherInvalidationCount = 0L;
        lightInvalidationCount = 0L;
        lightningDeadlineCount = 0L;
        optimizationCpuNanos = 0L;
        lastWorldInvalidationReason = resourceAvailable
            ? "TELEMETRY_RESET_WORLD_BASE_RETAINED" : "WORLD_BASE_UNAVAILABLE";
    }
    public boolean isActual() { return requested && resourceAvailable; }
    public boolean isEffective() { return isActual(); }
    public boolean isHealthy() { return !requested || resourceAvailable; }
    public String candidateId() { return requested ? CANDIDATE : SOURCE; }
    public long worldStateRevision() { return worldStateRevision; }
    public long worldStateKey() { return worldStateKey; }
    public long cameraRevision() { return cameraRevision; }
    public long currentViewRevision() { return currentViewRevision; }
    public long worldBaseGeneration() { return worldBaseGeneration; }
    public boolean worldBaseValid() { return resourceAvailable && worldBaseGeneration > 0L; }
    public long worldBaseAgeFrames() { return worldBaseAgeFrames; }
    public long worldBaseReuseFrames() { return worldBaseReuseFrames; }
    public long worldBaseCurrentFrames() { return worldBaseCurrentFrames; }
    public long dynamicDeltaGeneration() { return dynamicDeltaGeneration; }
    public long dynamicDeltaCurrentFrames() { return dynamicDeltaCurrentFrames; }
    public long currentViewGeneration() { return currentViewGeneration; }
    public long currentViewFrames() { return currentViewFrames; }
    public long worldInvalidationCount() { return worldInvalidationCount; }
    public String lastWorldInvalidationReason() { return lastWorldInvalidationReason; }
    public long cameraOnlyChangeCount() { return cameraOnlyChangeCount; }
    public long cameraOnlyWorldReuseCount() { return cameraOnlyWorldReuseCount; }
    public long staleCameraObservationCount() { return staleCameraObservationCount; }
    public long weatherInvalidationCount() { return weatherInvalidationCount; }
    public long lightInvalidationCount() { return lightInvalidationCount; }
    public long lightningDeadlineCount() { return lightningDeadlineCount; }
    public long optimizationCpuNanos() { return optimizationCpuNanos; }
    public long residentBytesAdded() { return residentBytesAdded; }
    public long residentBytesReused() { return residentBytesReused; }
    public String fallbackReason() { return fallbackReason; }
}
