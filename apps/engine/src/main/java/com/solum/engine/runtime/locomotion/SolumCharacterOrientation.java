package com.solum.engine.runtime.locomotion;

/**
 * Camera-independent body orientation with a fail-closed neutral head/spine fallback.
 *
 * <p>No complete runtime AimOffset/PoseSearch asset or hash-bound Quinn bone-local look basis is
 * available. Procedural head/spine writes are therefore disabled. The requested root turn uses
 * the already verified ULS 90-degree clips and exact root curves.</p>
 */
public final class SolumCharacterOrientation {
    public static final String POLICY = "NEUTRAL_HEAD_SPINE_PLUS_EXACT_ULS_TURN_V2";
    public static final float AIM_YAW_LIMIT_DEGREES = 0.0f;
    public static final float AIM_PITCH_LIMIT_DEGREES = 0.0f;
    public static final float PIVOT_TRIGGER_DEGREES = 90.0f;
    public static final float PIVOT_HOLD_SECONDS = 0.25f;

    public static final class Frame {
        public final float aimYawDegrees;
        public final float aimPitchDegrees;
        public final boolean turnRequested;
        public final String turnAnimation;

        private Frame(float aimYawDegrees, float aimPitchDegrees,
                boolean turnRequested, String turnAnimation) {
            this.aimYawDegrees = aimYawDegrees;
            this.aimPitchDegrees = aimPitchDegrees;
            this.turnRequested = turnRequested;
            this.turnAnimation = turnAnimation;
        }
    }

    private float sustainedLargeDeltaSeconds;

    public void reset() { sustainedLargeDeltaSeconds = 0.0f; }

    public Frame update(
            float cameraYawDegrees, float cameraPitchDegrees,
            float bodyYawDegrees, float movementIntentMagnitude,
            float deltaSeconds, boolean actionBlocksPivot) {
        requireFinite(cameraYawDegrees, cameraPitchDegrees, bodyYawDegrees,
            movementIntentMagnitude, deltaSeconds);
        if (movementIntentMagnitude < 0.0f || deltaSeconds < 0.0f) {
            throw new IllegalArgumentException("character_orientation_input_invalid");
        }
        float delta = shortestDelta(cameraYawDegrees, bodyYawDegrees);
        // Fail closed: the camera may request an authored Turn/Pivot, but it cannot directly
        // rotate head/spine until their bone-local forward/up bases are proven.
        float aimYaw = 0.0f;
        float aimPitch = 0.0f;
        boolean idle = movementIntentMagnitude <= 0.08f;
        if (!idle || actionBlocksPivot || Math.abs(delta) < PIVOT_TRIGGER_DEGREES) {
            sustainedLargeDeltaSeconds = 0.0f;
            return new Frame(aimYaw, aimPitch, false, "none");
        }
        sustainedLargeDeltaSeconds += deltaSeconds;
        boolean request = sustainedLargeDeltaSeconds >= PIVOT_HOLD_SECONDS;
        if (request) sustainedLargeDeltaSeconds = 0.0f;
        return new Frame(aimYaw, aimPitch, request,
            request ? (delta < 0.0f
                ? "MM_Unarmed_TurnLeft_90" : "MM_Unarmed_TurnRight_90") : "none");
    }

    public static boolean proceduralLookEnabled() { return false; }

    private static float shortestDelta(float desired, float current) {
        float result = (desired - current) % 360.0f;
        if (result > 180.0f) result -= 360.0f;
        if (result < -180.0f) result += 360.0f;
        return result;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("character_orientation_non_finite");
        }
    }
}
