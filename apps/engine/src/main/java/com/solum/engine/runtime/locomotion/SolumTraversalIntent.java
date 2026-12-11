package com.solum.engine.runtime.locomotion;

/** Resolves traversal intent from the same camera-relative trajectory that moves the capsule. */
public final class SolumTraversalIntent {
    public enum Gait { STAND, WALK, RUN }

    public static final class Direction {
        public final float x;
        public final float z;
        public final String source;

        private Direction(float x, float z, String source) {
            this.x = x;
            this.z = z;
            this.source = source;
        }
    }

    private SolumTraversalIntent() {}

    /**
     * Selects the authored traversal gait from requested motion, before obstacle collision can
     * zero Character velocity. This mirrors UE movement intent/current acceleration ownership:
     * collision response may stop translation, but it cannot silently turn a held run into a
     * standing traversal request.
     */
    public static Gait requestedGait(
            float inputX, float inputY, float inputDeadZone,
            boolean sprintRequested, float retainedSpeed,
            float walkSampleSpeed, float jogSampleSpeed, float sprintSpeed) {
        requireFinite(inputX, inputY, inputDeadZone, retainedSpeed,
            walkSampleSpeed, jogSampleSpeed, sprintSpeed);
        if (inputDeadZone < 0.0f || inputDeadZone >= 1.0f
                || retainedSpeed < 0.0f || walkSampleSpeed <= 0.0f
                || jogSampleSpeed <= walkSampleSpeed || sprintSpeed < jogSampleSpeed) {
            throw new IllegalArgumentException("traversal_gait_input_invalid");
        }
        float inputLength = Math.min(1.0f,
            (float)Math.sqrt(inputX * inputX + inputY * inputY));
        float requestedSpeed = inputLength > inputDeadZone
            ? inputLength * (sprintRequested ? sprintSpeed : jogSampleSpeed)
            : retainedSpeed;
        float idleWalkMidpoint = walkSampleSpeed * 0.5f;
        float walkRunMidpoint = (walkSampleSpeed + jogSampleSpeed) * 0.5f;
        if (requestedSpeed < idleWalkMidpoint) return Gait.STAND;
        return requestedSpeed < walkRunMidpoint ? Gait.WALK : Gait.RUN;
    }

    public static Direction resolve(
            float inputX, float inputY, float inputDeadZone,
            float cameraYawDegrees,
            float velocityX, float velocityZ) {
        requireFinite(inputX, inputY, inputDeadZone, cameraYawDegrees, velocityX, velocityZ);
        if (inputDeadZone < 0.0f || inputDeadZone >= 1.0f) {
            throw new IllegalArgumentException("traversal_intent_dead_zone_invalid");
        }
        float inputLength = (float)Math.sqrt(inputX * inputX + inputY * inputY);
        if (inputLength > inputDeadZone) {
            float normalizedX = inputX / inputLength;
            float normalizedY = inputY / inputLength;
            float yaw = (float)Math.toRadians(cameraYawDegrees);
            return normalized(
                (float)Math.sin(yaw) * normalizedY
                    + (float)Math.cos(yaw) * normalizedX,
                -(float)Math.cos(yaw) * normalizedY
                    + (float)Math.sin(yaw) * normalizedX,
                "camera_relative_input");
        }
        float speed = (float)Math.sqrt(velocityX * velocityX + velocityZ * velocityZ);
        return speed > 0.10f
            ? new Direction(velocityX / speed, velocityZ / speed, "retained_velocity")
            : null;
    }

    private static Direction normalized(float x, float z, String source) {
        float length = (float)Math.sqrt(x * x + z * z);
        if (!(length > 0.0001f)) return null;
        return new Direction(x / length, z / length, source);
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("traversal_intent_non_finite");
        }
    }
}
