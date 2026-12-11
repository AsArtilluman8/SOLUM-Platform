package com.solum.engine.runtime.vehicle;

/** Hash-pinned ULS SportsCar values with explicit SOLUM terrain-adapter derivations. */
public final class SolumSportsCarProfile {
    public static final String ROOT_NODE = "SOLUM_SPORTSCAR_ROOT";
    public static final String ROOT_BONE = "SOLUM_SPORTSCAR_BONE_Root";
    public static final String RIDER_ANIMATION = "Car_Rider";

    public static final float SPAWN_X_METERS = -26.0f;
    public static final float SPAWN_Z_METERS = -17.0f;
    public static final float MODEL_SCALE = 1.1f;
    public static final float MESH_MIN_Y_METERS = -0.142669f;
    public static final float HALF_WIDTH_METERS = 1.140804f * MODEL_SCALE;
    public static final float HALF_LENGTH_METERS = 2.475161f * MODEL_SCALE;
    public static final float WHEELBASE_METERS = 2.642f * MODEL_SCALE;
    public static final float FRONT_WHEEL_RADIUS_METERS = 0.39f * MODEL_SCALE;
    public static final float REAR_WHEEL_RADIUS_METERS = 0.40f * MODEL_SCALE;

    public static final float MASS_KILOGRAMS = 1500.0f;
    public static final float MAX_TORQUE_NEWTON_METERS = 750.0f;
    public static final float MAX_RPM = 7000.0f;
    public static final float IDLE_RPM = 900.0f;
    public static final float ENGINE_BRAKE_EFFECT = 0.2f;
    public static final float FINAL_DRIVE_RATIO = 2.81f;
    public static final float TRANSMISSION_EFFICIENCY = 0.9f;
    public static final float[] FORWARD_GEAR_RATIOS = {
        4.25f, 2.52f, 1.66f, 1.22f, 1.0f
    };
    public static final float REVERSE_GEAR_RATIO = 4.04f;
    public static final float CHANGE_UP_RPM = 6000.0f;
    public static final float FRONT_MAX_STEER_DEGREES = 40.0f;
    public static final float STEERING_ANGLE_RATIO = 0.7f;
    public static final float FRONT_BRAKE_TORQUE_PER_WHEEL = 4500.0f;

    private SolumSportsCarProfile() {
    }

    /** Drivetrain kinematic ceiling; this is not claimed as full Chaos Vehicle equivalence. */
    public static float maximumForwardSpeedMetersPerSecond() {
        return rpmToSpeed(MAX_RPM, FORWARD_GEAR_RATIOS[FORWARD_GEAR_RATIOS.length - 1]);
    }

    public static float maximumReverseSpeedMetersPerSecond() {
        return rpmToSpeed(MAX_RPM, REVERSE_GEAR_RATIO);
    }

    public static float driveAccelerationMetersPerSecondSquared(int gearIndex) {
        int gear = Math.max(0, Math.min(FORWARD_GEAR_RATIOS.length - 1, gearIndex));
        float wheelForce = MAX_TORQUE_NEWTON_METERS
            * FORWARD_GEAR_RATIOS[gear] * FINAL_DRIVE_RATIO
            * TRANSMISSION_EFFICIENCY / REAR_WHEEL_RADIUS_METERS;
        return wheelForce / MASS_KILOGRAMS;
    }

    public static float brakingMetersPerSecondSquared() {
        float frontAxleForce = 2.0f * FRONT_BRAKE_TORQUE_PER_WHEEL
            / FRONT_WHEEL_RADIUS_METERS;
        return frontAxleForce / MASS_KILOGRAMS;
    }

    public static float engineRpm(float absoluteSpeed, int gearIndex) {
        int gear = Math.max(0, Math.min(FORWARD_GEAR_RATIOS.length - 1, gearIndex));
        float wheelRpm = Math.abs(absoluteSpeed)
            / (2.0f * (float)Math.PI * REAR_WHEEL_RADIUS_METERS) * 60.0f;
        return Math.max(IDLE_RPM,
            wheelRpm * FORWARD_GEAR_RATIOS[gear] * FINAL_DRIVE_RATIO);
    }

    private static float rpmToSpeed(float rpm, float gearRatio) {
        float wheelRpm = rpm / (gearRatio * FINAL_DRIVE_RATIO);
        return wheelRpm * (2.0f * (float)Math.PI * REAR_WHEEL_RADIUS_METERS) / 60.0f;
    }
}
