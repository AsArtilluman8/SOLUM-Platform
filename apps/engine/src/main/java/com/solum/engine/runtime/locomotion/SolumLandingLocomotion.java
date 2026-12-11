package com.solum.engine.runtime.locomotion;

/**
 * Adapts the source-selected additive FallLand recovery to Filament's current
 * single full-body animation owner.
 *
 * ULS layers FallLand over the already selected grounded locomotion pose. Until
 * SOLUM has an additive bone layer, a moving character must return to its base
 * locomotion instead of sliding in a full-body Recovery pose.
 */
public final class SolumLandingLocomotion {
    public static final String GROUNDED_PHASE = "grounded";
    public static final String RECOVERY_PHASE = "recovery";

    private SolumLandingLocomotion() {}

    public static String phaseAfterGroundContact(
            float horizontalSpeedMetersPerSecond,
            float groundedLocomotionThresholdMetersPerSecond) {
        return usesGroundedBase(
            horizontalSpeedMetersPerSecond,
            groundedLocomotionThresholdMetersPerSecond)
            ? GROUNDED_PHASE : RECOVERY_PHASE;
    }

    public static boolean releaseFullBodyRecovery(
            float horizontalSpeedMetersPerSecond,
            float groundedLocomotionThresholdMetersPerSecond) {
        return usesGroundedBase(
            horizontalSpeedMetersPerSecond,
            groundedLocomotionThresholdMetersPerSecond);
    }

    private static boolean usesGroundedBase(float speed, float threshold) {
        if (!Float.isFinite(speed) || !Float.isFinite(threshold)
                || speed < 0.0f || threshold < 0.0f) {
            throw new IllegalArgumentException("landing_locomotion_input_invalid");
        }
        return speed >= threshold;
    }
}
