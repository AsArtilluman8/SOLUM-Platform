package com.solum.engine.runtime.character;

/** Immutable movement values selected by a Character Descriptor. */
public final class SolumLocomotionProfile {
    public final String id;
    public final float walkSampleSpeed;
    public final float jogSampleSpeed;
    public final float sprintSpeed;
    public final float maximumAcceleration;
    public final float brakingDeceleration;
    public final float jumpVelocity;
    public final float airControl;
    public final float gravity;
    public final float rotationRateDegreesPerSecond;
    public final float poseBlendSpeedPerSecond;

    public SolumLocomotionProfile(
            String id,
            float walkSampleSpeed,
            float jogSampleSpeed,
            float sprintSpeed,
            float maximumAcceleration,
            float brakingDeceleration,
            float jumpVelocity,
            float airControl,
            float gravity,
            float rotationRateDegreesPerSecond,
            float poseBlendSpeedPerSecond) {
        this.id = text(id, "locomotion_profile_id");
        positive(walkSampleSpeed, "walk_sample_speed");
        positive(jogSampleSpeed, "jog_sample_speed");
        positive(sprintSpeed, "sprint_speed");
        positive(maximumAcceleration, "maximum_acceleration");
        positive(brakingDeceleration, "braking_deceleration");
        positive(jumpVelocity, "jump_velocity");
        if (!Float.isFinite(airControl) || airControl < 0.0f || airControl > 1.0f) {
            throw new IllegalArgumentException("locomotion_air_control_invalid");
        }
        if (!Float.isFinite(gravity) || gravity >= 0.0f) {
            throw new IllegalArgumentException("locomotion_gravity_invalid");
        }
        positive(rotationRateDegreesPerSecond, "rotation_rate");
        positive(poseBlendSpeedPerSecond, "pose_blend_speed");
        if (!(walkSampleSpeed < jogSampleSpeed && jogSampleSpeed <= sprintSpeed)) {
            throw new IllegalArgumentException("locomotion_speed_order_invalid");
        }
        this.walkSampleSpeed = walkSampleSpeed;
        this.jogSampleSpeed = jogSampleSpeed;
        this.sprintSpeed = sprintSpeed;
        this.maximumAcceleration = maximumAcceleration;
        this.brakingDeceleration = brakingDeceleration;
        this.jumpVelocity = jumpVelocity;
        this.airControl = airControl;
        this.gravity = gravity;
        this.rotationRateDegreesPerSecond = rotationRateDegreesPerSecond;
        this.poseBlendSpeedPerSecond = poseBlendSpeedPerSecond;
    }

    public static SolumLocomotionProfile quinnUls() {
        return new SolumLocomotionProfile(
            "quinn_uls_ground_v1",
            0.9375f, 3.75f, 5.0f,
            15.0f, 20.0f, 7.0f, 0.35f, -17.15f, 500.0f, 5.0f);
    }

    private static void positive(float value, String label) {
        if (!Float.isFinite(value) || value <= 0.0f) {
            throw new IllegalArgumentException("locomotion_" + label + "_invalid");
        }
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
