package com.solum.engine.runtime.locomotion;

/** Exact ULS movement evidence plus a separately labelled SOLUM gameplay profile. */
public final class SolumMountMovementProfile {
    public final String id;
    public final String gameplayPolicy;
    public final float sourceWalkSpeed;
    public final float sourceJogSpeed;
    public final float sourceSprintSpeed;
    public final float sourceAcceleration;
    public final float sourceBraking;
    public final float walkSpeed;
    public final float jogSpeed;
    public final float sprintSpeed;
    public final float acceleration;
    public final float braking;
    public final float turnRateAtRest;
    public final float turnRateAtSprint;
    public final float steeringAcceleration;
    public final float steeringResponse;
    public final float maximumBodyLeanDegrees;
    public final float bodyLeanResponse;
    public final float turnInPlaceThresholdDegrees;
    public final float jumpVelocity;
    public final float maximumAutoJumpHeight;
    public final float maximumAutoJumpDepth;
    public final float minimumLandingDepth;

    public SolumMountMovementProfile(
            String id, String gameplayPolicy,
            float sourceWalkSpeed, float sourceJogSpeed, float sourceSprintSpeed,
            float sourceAcceleration, float sourceBraking,
            float walkSpeed, float jogSpeed, float sprintSpeed,
            float acceleration, float braking,
            float turnRateAtRest, float turnRateAtSprint,
            float steeringAcceleration, float steeringResponse,
            float maximumBodyLeanDegrees, float bodyLeanResponse,
            float turnInPlaceThresholdDegrees,
            float jumpVelocity,
            float maximumAutoJumpHeight, float maximumAutoJumpDepth,
            float minimumLandingDepth) {
        if (id == null || id.trim().isEmpty() || gameplayPolicy == null
                || gameplayPolicy.trim().isEmpty()) {
            throw new IllegalArgumentException("mount_profile_id_missing");
        }
        float[] positive = {
            sourceWalkSpeed, sourceJogSpeed, sourceSprintSpeed,
            sourceAcceleration, sourceBraking,
            walkSpeed, jogSpeed, sprintSpeed, acceleration, braking,
            turnRateAtRest, turnRateAtSprint, steeringAcceleration,
            steeringResponse, maximumBodyLeanDegrees, bodyLeanResponse,
            turnInPlaceThresholdDegrees,
            jumpVelocity, maximumAutoJumpHeight, maximumAutoJumpDepth,
            minimumLandingDepth,
        };
        for (float value : positive) {
            if (!Float.isFinite(value) || value <= 0.0f) {
                throw new IllegalArgumentException("mount_profile_value_invalid");
            }
        }
        if (!(sourceWalkSpeed < sourceJogSpeed && sourceJogSpeed < sourceSprintSpeed)
                || !(walkSpeed < jogSpeed && jogSpeed < sprintSpeed)
                || turnRateAtSprint > turnRateAtRest) {
            throw new IllegalArgumentException("mount_profile_order_invalid");
        }
        this.id = id;
        this.gameplayPolicy = gameplayPolicy;
        this.sourceWalkSpeed = sourceWalkSpeed;
        this.sourceJogSpeed = sourceJogSpeed;
        this.sourceSprintSpeed = sourceSprintSpeed;
        this.sourceAcceleration = sourceAcceleration;
        this.sourceBraking = sourceBraking;
        this.walkSpeed = walkSpeed;
        this.jogSpeed = jogSpeed;
        this.sprintSpeed = sprintSpeed;
        this.acceleration = acceleration;
        this.braking = braking;
        this.turnRateAtRest = turnRateAtRest;
        this.turnRateAtSprint = turnRateAtSprint;
        this.steeringAcceleration = steeringAcceleration;
        this.steeringResponse = steeringResponse;
        this.maximumBodyLeanDegrees = maximumBodyLeanDegrees;
        this.bodyLeanResponse = bodyLeanResponse;
        this.turnInPlaceThresholdDegrees = turnInPlaceThresholdDegrees;
        this.jumpVelocity = jumpVelocity;
        this.maximumAutoJumpHeight = maximumAutoJumpHeight;
        this.maximumAutoJumpDepth = maximumAutoJumpDepth;
        this.minimumLandingDepth = minimumLandingDepth;
    }

    public static SolumMountMovementProfile deerDefault() {
        return new SolumMountMovementProfile(
            "uls_deer_source_plus_solum_gameplay_v2",
            "SOLUM_MEADOW_MOUNT_GAMEPLAY_V1",
            SolumDeerMountState.WALK_SPEED_METERS_PER_SECOND,
            SolumDeerMountState.JOG_SPEED_METERS_PER_SECOND,
            SolumDeerMountState.SPRINT_SPEED_METERS_PER_SECOND,
            SolumDeerMountState.ACCELERATION_METERS_PER_SECOND_SQUARED,
            SolumDeerMountState.BRAKING_METERS_PER_SECOND_SQUARED,
            SolumDeerMountState.WALK_SPEED_METERS_PER_SECOND,
            6.5f, 9.0f,
            4.5f, 9.0f,
            300.0f, 120.0f,
            540.0f, 4.0f,
            10.0f,
            6.0f,
            42.0f,
            SolumDeerMountState.JUMP_Z_VELOCITY_METERS_PER_SECOND,
            1.15f,
            1.80f,
            1.20f);
    }
}
