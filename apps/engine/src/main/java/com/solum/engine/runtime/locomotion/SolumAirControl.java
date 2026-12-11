package com.solum.engine.runtime.locomotion;

/** Deterministic UE CharacterMovement air-acceleration adapter. */
public final class SolumAirControl {
    public static final class Velocity {
        public final float x;
        public final float z;

        private Velocity(float x, float z) {
            this.x = x;
            this.z = z;
        }
    }

    private SolumAirControl() {}

    public static Velocity step(
            float velocityX, float velocityZ,
            float directionX, float directionZ, float inputMagnitude,
            float deltaSeconds, float maxAcceleration,
            float airControl, float maxSpeed) {
        if (!finite(velocityX) || !finite(velocityZ)
                || !finite(directionX) || !finite(directionZ)
                || !finite(inputMagnitude) || !finite(deltaSeconds)
                || !finite(maxAcceleration) || !finite(airControl)
                || !finite(maxSpeed) || deltaSeconds < 0.0f
                || maxAcceleration < 0.0f || airControl < 0.0f
                || maxSpeed <= 0.0f) {
            throw new IllegalArgumentException("air_control_input_invalid");
        }
        float magnitude = Math.max(0.0f, Math.min(1.0f, inputMagnitude));
        float acceleration = maxAcceleration * airControl;
        float resultX = velocityX
            + directionX * magnitude * acceleration * deltaSeconds;
        float resultZ = velocityZ
            + directionZ * magnitude * acceleration * deltaSeconds;
        float speed = (float)Math.sqrt(resultX * resultX + resultZ * resultZ);
        if (speed > maxSpeed) {
            float scale = maxSpeed / speed;
            resultX *= scale;
            resultZ *= scale;
        }
        return new Velocity(resultX, resultZ);
    }

    private static boolean finite(float value) {
        return !Float.isNaN(value) && !Float.isInfinite(value);
    }
}
