package com.solum.engine.vfx;

/**
 * One allocation-free owner for the exact UDS weather camera-motion variables.
 *
 * <p>The UDS module stores world-position velocity in UE centimeters/second and its authored
 * “angular velocity” is the normalized camera-forward derivative in 1/second. SOLUM keeps both
 * source units for spawn scaling and renderer meters/second for Filament sprite alignment.</p>
 */
public final class SolumWeatherCameraMotion {
    private static final float EPSILON = 1.0e-6f;
    private static final float UE_CENTIMETERS_PER_METER = 100.0f;

    private long frameId = Long.MIN_VALUE;
    private boolean previousValid;
    private float previousX;
    private float previousY;
    private float previousZ;
    private float previousForwardX;
    private float previousForwardY;
    private float previousForwardZ = -1.0f;
    private float linearX;
    private float linearY;
    private float linearZ;
    private float angularX;
    private float angularY;
    private float angularZ;
    private boolean cameraCutThisFrame;

    public void advance(SolumVfxFrameContext frame) {
        advanceWithCameraCut(frame, Float.POSITIVE_INFINITY);
    }

    /**
     * Advances the exact UDS camera variables and rebases history across an engine camera cut.
     * The caller supplies the source-authored weather spawn radius, so a teleport cannot become
     * a several-screen-long motion-stretched particle.
     */
    public boolean advanceWithCameraCut(
            SolumVfxFrameContext frame, float cameraCutDistanceMeters) {
        if (frame == null) {
            clearCurrent();
            cameraCutThisFrame = false;
            return false;
        }
        if (frame.frameId == frameId) return cameraCutThisFrame;
        frameId = frame.frameId;
        float dt = frame.deltaSeconds;
        cameraCutThisFrame = previousValid
            && Float.isFinite(cameraCutDistanceMeters)
            && cameraCutDistanceMeters > EPSILON
            && length(
                frame.cameraX - previousX,
                frame.cameraY - previousY,
                frame.cameraZ - previousZ) >= cameraCutDistanceMeters;
        if (previousValid && dt > EPSILON) {
            if (cameraCutThisFrame) {
                clearCurrent();
            } else {
                linearX = (frame.cameraX - previousX) / dt;
                linearY = (frame.cameraY - previousY) / dt;
                linearZ = (frame.cameraZ - previousZ) / dt;
                angularX = (frame.cameraForwardX - previousForwardX) / dt;
                angularY = (frame.cameraForwardY - previousForwardY) / dt;
                angularZ = (frame.cameraForwardZ - previousForwardZ) / dt;
            }
        } else {
            clearCurrent();
        }
        previousX = frame.cameraX;
        previousY = frame.cameraY;
        previousZ = frame.cameraZ;
        previousForwardX = frame.cameraForwardX;
        previousForwardY = frame.cameraForwardY;
        previousForwardZ = frame.cameraForwardZ;
        previousValid = true;
        return cameraCutThisFrame;
    }

    /** Exact Scale_Weather_Spawn_Count multiplier; caller provides the proven call-site maximum. */
    public float spawnMultiplier(float maximum) {
        float linearCmPerSecond = length(linearX, linearY, linearZ)
            * UE_CENTIMETERS_PER_METER;
        float angularPerSecond = length(angularX, angularY, angularZ);
        float value = 1.0f
            + Math.min(linearCmPerSecond, 2000.0f) / 555.0f
            + Math.min(angularPerSecond / 3.0f, 3.0f);
        return Math.min(value, Math.max(1.0f, maximum));
    }

    public void clear() {
        frameId = Long.MIN_VALUE;
        previousValid = false;
        previousX = previousY = previousZ = 0.0f;
        previousForwardX = previousForwardY = 0.0f;
        previousForwardZ = -1.0f;
        cameraCutThisFrame = false;
        clearCurrent();
    }

    public float linearX() { return linearX; }
    public float linearY() { return linearY; }
    public float linearZ() { return linearZ; }
    public float angularX() { return angularX; }
    public float angularY() { return angularY; }
    public float angularZ() { return angularZ; }
    public boolean cameraCutThisFrame() { return cameraCutThisFrame; }

    private void clearCurrent() {
        linearX = linearY = linearZ = 0.0f;
        angularX = angularY = angularZ = 0.0f;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }
}
