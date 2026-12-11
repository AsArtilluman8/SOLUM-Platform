package com.solum.engine.environment.p63;

/**
 * Single runtime owner for the verified UDS cloud-position movement topology.
 *
 * <p>UDS caches two LinearColor positions and interpolates them before writing MPC Clouds
 * Position. SOLUM integrates the same linear movement continuously in source UE centimetres,
 * then maps the saved current position at the Filament boundary. This removes the redundant
 * A/B representation without changing the world-space field for a linear movement segment.
 * Loads, rerolls and manual discontinuities own their saved position explicitly and therefore
 * start a new segment instead of blending against stale history.</p>
 */
public final class SolumUdsCloudMovement {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_AB_CACHE_TO_CONTINUOUS_WORLD_POSITION_ADAPTER";
    public static final String INCREMENT_GRAPH_SHA256 =
        "a7d2aaf62c355dd0f91bbd53ad964133eb41815e3e4c780a0b2d27e34de791d7";
    public static final String UPDATE_GRAPH_SHA256 =
        "eb4ebd925e5c81926075ce5f139c910edb96ef5bec18a3615a583a7c88d952fc";

    private SolumUdsCloudMovement() { }

    /** Advances one continuous UDS movement segment and returns true when state changed. */
    public static boolean advance(SolumCelestialControlState controls, float deltaSeconds) {
        if (controls == null) throw new IllegalArgumentException("cloud_controls_missing");
        if (!controls.udsExactCloudValues
                || !Float.isFinite(deltaSeconds) || deltaSeconds <= 0.0f) {
            return false;
        }
        float vertical = controls.udsCloudNoiseVerticalMovement;
        float inverseLength = 1.0f / (float)Math.sqrt(1.0f + vertical * vertical);
        double angle = Math.toRadians(controls.udsCloudDirectionDegrees - 180.0f);
        float velocityX = (float)Math.cos(angle) * inverseLength * 0.02f;
        float velocityY = (float)Math.sin(angle) * inverseLength * 0.02f;
        float velocityZ = -vertical * inverseLength * 0.02f;
        float ordinaryCloudOffset = controls.udsCloudSpeed
            * SolumUdsCloudValues.udwWindMultiplier(
                controls.udsUdwWindValue)
            * deltaSeconds;
        float panScaleCm = SolumUdsCloudValues.currentBaseCloudScaleKm(
            controls.udsCloudFormationTextureScale,
            controls.udsVolumetricCloudsScale) * 100_000.0f;
        controls.udsCloudPositionXCm += velocityX * ordinaryCloudOffset * panScaleCm;
        controls.udsCloudPositionYCm += velocityY * ordinaryCloudOffset * panScaleCm;
        controls.udsCloudPositionZCm += velocityZ * ordinaryCloudOffset * panScaleCm;
        controls.udsCloudsBTime += ordinaryCloudOffset;
        // UDS keeps Time-of-Day movement separate from ordinary Cloud Speed. Its Update Cloud
        // Movement graph writes Time Based Phase = Total Time Elapsed / 25 * multiplier only
        // behind `Clouds Move with Time of Day`; it does not accelerate Clouds Position.
        if (controls.udsCloudsMoveWithTimeOfDay && !controls.timePaused) {
            controls.udsCloudsBTime += deltaSeconds * controls.timeSpeed
                * controls.udsCloudTimeOfDayMovementMultiplier / 25.0f;
        }
        return true;
    }
}
