package com.solum.engine.runtime.vehicle;

/**
 * Deterministic mobile terrain vehicle adapter for the exact ULS SportsCar content.
 * It preserves drivetrain, steering and braking evidence without pretending to run Chaos.
 */
public final class SolumSportsCarMotionController {
    public static final class State {
        public final float speedMetersPerSecond;
        public final float yawDegrees;
        public final int forwardGear;
        public final float engineRpm;
        public final float wheelSpinRadians;
        public final boolean gearShiftActive;

        private State(float speed, float yaw, int gear, float rpm, float wheelSpin,
                boolean gearShiftActive) {
            speedMetersPerSecond = speed;
            yawDegrees = yaw;
            forwardGear = gear;
            engineRpm = rpm;
            wheelSpinRadians = wheelSpin;
            this.gearShiftActive = gearShiftActive;
        }
    }

    private float speed;
    private float yaw;
    private int gear;
    private float wheelSpin;
    private float filteredThrottle;
    private float filteredSteering;
    private float filteredBrake;
    private float yawRateDegreesPerSecond;
    private float gearShiftSecondsRemaining;
    private int driveDirection;
    private final SolumVehicleMovementProfile profile;

    public SolumSportsCarMotionController() {
        this(SolumVehicleMovementProfile.fallback());
    }

    public SolumSportsCarMotionController(SolumVehicleMovementProfile profile) {
        if (profile == null) throw new IllegalArgumentException("vehicle_profile_missing");
        this.profile = profile;
    }

    public void reset(float initialYawDegrees) {
        speed = 0.0f;
        yaw = wrap(initialYawDegrees);
        gear = 0;
        wheelSpin = 0.0f;
        filteredThrottle = 0.0f;
        filteredSteering = 0.0f;
        filteredBrake = 0.0f;
        yawRateDegreesPerSecond = 0.0f;
        gearShiftSecondsRemaining = 0.0f;
        driveDirection = 0;
    }

    public State update(float throttle, float steering, float deltaSeconds) {
        return update(throttle, steering, false, deltaSeconds);
    }

    public State update(
            float throttle, float steering, boolean brake, float deltaSeconds) {
        if (!Float.isFinite(throttle) || !Float.isFinite(steering)
                || !Float.isFinite(deltaSeconds) || deltaSeconds < 0.0f) {
            throw new IllegalArgumentException("sports_car_motion_input_invalid");
        }
        throttle = clamp(throttle, -1.0f, 1.0f);
        steering = clamp(steering, -1.0f, 1.0f);
        deltaSeconds = Math.min(deltaSeconds, 0.1f);
        float inputDelta = profile.inputResponsePerSecond * deltaSeconds;
        filteredThrottle = approach(filteredThrottle, throttle, inputDelta);
        filteredSteering = approach(
            filteredSteering, steering,
            profile.steeringResponsePerSecond * deltaSeconds);
        filteredBrake = approach(
            filteredBrake, brake ? 1.0f : 0.0f, inputDelta);

        gearShiftSecondsRemaining = Math.max(
            0.0f, gearShiftSecondsRemaining - deltaSeconds);
        float requestedSign = Math.signum(filteredThrottle);
        int requestedDirection = requestedSign > 0.0f ? 1 : requestedSign < 0.0f ? -1 : 0;
        if (requestedDirection != 0 && Math.abs(speed) <= 1.0e-3f
                && requestedDirection != driveDirection
                && gearShiftSecondsRemaining <= 0.0f) {
            driveDirection = requestedDirection;
            gearShiftSecondsRemaining = profile.gearChangeSeconds;
        }
        float rpm = SolumSportsCarProfile.engineRpm(speed, gear);
        if (gearShiftSecondsRemaining <= 0.0f && requestedDirection >= 0) {
            int nextGear = gear;
            if (gear + 1 < SolumSportsCarProfile.FORWARD_GEAR_RATIOS.length
                    && rpm > SolumSportsCarProfile.CHANGE_UP_RPM) {
                nextGear++;
            } else if (gear > 0 && rpm < SolumSportsCarProfile.IDLE_RPM * 1.5f) {
                nextGear--;
            }
            if (nextGear != gear) {
                gear = nextGear;
                gearShiftSecondsRemaining = profile.gearChangeSeconds;
                rpm = SolumSportsCarProfile.engineRpm(speed, gear);
            }
        }

        if (filteredBrake > 1.0e-3f) {
            speed = approach(speed, 0.0f,
                profile.brakingMetersPerSecondSquared
                    * filteredBrake * deltaSeconds);
        }
        if (requestedSign != 0.0f && Math.signum(speed) != 0.0f
                && requestedSign != Math.signum(speed)) {
            speed = approach(speed, 0.0f,
                profile.brakingMetersPerSecondSquared * deltaSeconds);
        } else if (filteredBrake <= 1.0e-3f && Math.abs(filteredThrottle) > 1.0e-3f) {
            float maximum = filteredThrottle > 0.0f
                ? profile.maximumForwardSpeedMetersPerSecond
                : -profile.maximumReverseSpeedMetersPerSecond;
            float acceleration = SolumSportsCarProfile.driveAccelerationMetersPerSecondSquared(
                filteredThrottle > 0.0f ? gear : 0) * Math.abs(filteredThrottle);
            acceleration = Math.min(
                acceleration, profile.maximumDriveAccelerationMetersPerSecondSquared);
            if (gearShiftSecondsRemaining > 0.0f) {
                acceleration = 0.0f;
            }
            speed = approach(speed, maximum, acceleration * deltaSeconds);
        } else if (filteredBrake <= 1.0e-3f) {
            float engineBrake = SolumSportsCarProfile.driveAccelerationMetersPerSecondSquared(
                gear) * SolumSportsCarProfile.ENGINE_BRAKE_EFFECT;
            float dragForce = 0.5f * profile.airDensityKilogramsPerCubicMeter
                * profile.frontalAreaSquareMeters * profile.dragCoefficient
                * speed * speed;
            float dragAcceleration = dragForce / SolumSportsCarProfile.MASS_KILOGRAMS;
            speed = approach(speed, 0.0f,
                (engineBrake + profile.rollingResistanceMetersPerSecondSquared
                    + dragAcceleration) * deltaSeconds);
        }

        float steeringRadians = (float)Math.toRadians(
            filteredSteering * SolumSportsCarProfile.FRONT_MAX_STEER_DEGREES
                * SolumSportsCarProfile.STEERING_ANGLE_RATIO
                * profile.steeringScale(speed));
        float targetYawRateDegrees = (float)Math.toDegrees(
            speed / SolumSportsCarProfile.WHEELBASE_METERS
            * (float)Math.tan(steeringRadians));
        yawRateDegreesPerSecond = approach(
            yawRateDegreesPerSecond, targetYawRateDegrees,
            profile.yawRateResponsePerSecond
                * SolumSportsCarProfile.FRONT_MAX_STEER_DEGREES * deltaSeconds);
        yaw = wrap(yaw + yawRateDegreesPerSecond * deltaSeconds);
        wheelSpin += speed / SolumSportsCarProfile.REAR_WHEEL_RADIUS_METERS
            * deltaSeconds;
        return new State(speed, yaw, gear + 1,
            SolumSportsCarProfile.engineRpm(speed, gear), wheelSpin,
            gearShiftSecondsRemaining > 0.0f);
    }

    private static float approach(float value, float target, float maximumDelta) {
        if (value < target) return Math.min(target, value + maximumDelta);
        return Math.max(target, value - maximumDelta);
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static float wrap(float degrees) {
        float value = degrees % 360.0f;
        if (value > 180.0f) value -= 360.0f;
        if (value < -180.0f) value += 360.0f;
        return value;
    }
}
