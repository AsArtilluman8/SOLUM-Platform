package com.solum.engine.runtime.locomotion;

/**
 * ULS controller-facing locomotion adapter.
 *
 * <p>The source Controlled blend space contains Forward, Backward, Left and Right cycles. The
 * serialized movement enum also supplies the exact diagonal centres at +/-45 and +/-135 degrees.
 * Physical trajectory, visual facing and animation direction remain separate owners.</p>
 */
public final class SolumDirectionalLocomotion {
    public enum RotationMode { CONTROLLER_DESIRED, ROTATION_TO_MOVEMENT }
    public enum Direction { FORWARD, BACKWARD, LEFT, RIGHT }

    public static final float TURN_CLAMP_MIN_DEGREES = -90.0f;
    public static final float TURN_CLAMP_MAX_DEGREES = 90.0f;
    public static final float FORWARD_DIAGONAL_DEGREES = 45.0f;
    public static final float BACKWARD_DIAGONAL_DEGREES = 135.0f;
    public static final float TURN_ROOT_SAMPLE_RATE_HZ = 30.0f;
    public static final String TURN_LEFT_SOURCE_CONTRACT_SHA256 =
        "295f53b3bf9fc0c3cb21f1e5e5e8c2c3712f8595894317881eedf3e395df97b0";
    public static final String TURN_RIGHT_SOURCE_CONTRACT_SHA256 =
        "1ed58bdd4ad9880a1cb7d67ab029d919e45d0beefe92c1b5795f963892f0c68e";

    // Exact root_CONTROL yaw samples from the verified ULS turn contracts. Both clips keep
    // their final +/-90 degree root value for the remainder of their 1.833333 s duration, so
    // only the non-constant prefix is stored here. The packaged GLB applies UE force-root-lock;
    // this curve is consumed by the world transform owner, as CharacterMovement consumes
    // extracted root motion in UE.
    private static final float[] TURN_LEFT_ROOT_YAW_DEGREES = {
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        -0.897618473f, -3.443925142f, -7.419099808f, -12.603317261f,
        -18.776720047f, -25.719501495f, -33.211910248f, -41.034000397f,
        -48.966003418f, -56.788093567f, -64.280494690f, -71.223266602f,
        -77.396690369f, -82.580902100f, -86.556076050f, -89.102378845f,
        -89.999992371f
    };
    private static final float[] TURN_RIGHT_ROOT_YAW_DEGREES = {
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        0.652499974f, 2.519999981f, 5.467504025f, 9.360013008f,
        14.062520027f, 19.440000534f, 25.357473373f, 31.680017471f,
        38.272480011f, 44.999996185f, 51.727523804f, 58.319976807f,
        64.642517090f, 70.559997559f, 75.937469482f, 80.639991760f,
        84.532493591f, 87.479995728f, 89.347496033f, 89.999992371f
    };

    private SolumDirectionalLocomotion() {}

    /**
     * Hybrid ULS intent policy: exploration and equipment stance turn into trajectory, while an
     * explicit target lock alone preserves controller-facing directional locomotion. Traversal, mount and swim
     * are intentionally not inputs here because each owns its own orientation profile.
     */
    public static RotationMode rotationModeForIntent(
            boolean targetLocked, boolean combatStance) {
        return targetLocked
            ? RotationMode.CONTROLLER_DESIRED
            : RotationMode.ROTATION_TO_MOVEMENT;
    }

    /** Rotation-to-movement consumes its source forward cycle after the root faces trajectory. */
    public static Direction animationDirection(
            RotationMode mode,
            float worldX,
            float worldZ,
            float facingYawDegrees) {
        if (mode == null) {
            throw new IllegalArgumentException("directional_rotation_mode_missing");
        }
        return mode == RotationMode.ROTATION_TO_MOVEMENT
            ? Direction.FORWARD
            : direction(worldX, worldZ, facingYawDegrees);
    }

    public static Direction direction(
            float worldX, float worldZ, float facingYawDegrees) {
        requireFinite(worldX, worldZ, facingYawDegrees);
        float length = (float)Math.sqrt(worldX * worldX + worldZ * worldZ);
        if (!(length > 0.0001f)) return Direction.FORWARD;
        float yaw = (float)Math.toRadians(facingYawDegrees);
        float forwardX = (float)Math.sin(yaw);
        float forwardZ = -(float)Math.cos(yaw);
        float rightX = (float)Math.cos(yaw);
        float rightZ = (float)Math.sin(yaw);
        float localForward = worldX * forwardX + worldZ * forwardZ;
        float localRight = worldX * rightX + worldZ * rightZ;
        float angle = (float)Math.toDegrees(Math.atan2(localRight, localForward));
        if (angle >= -FORWARD_DIAGONAL_DEGREES
                && angle <= FORWARD_DIAGONAL_DEGREES) {
            return Direction.FORWARD;
        }
        if (angle > FORWARD_DIAGONAL_DEGREES
                && angle < BACKWARD_DIAGONAL_DEGREES) {
            return Direction.RIGHT;
        }
        if (angle < -FORWARD_DIAGONAL_DEGREES
                && angle > -BACKWARD_DIAGONAL_DEGREES) {
            return Direction.LEFT;
        }
        return Direction.BACKWARD;
    }

    public static float desiredFacingYaw(
            RotationMode mode,
            float controllerYawDegrees,
            float movementIntentX,
            float movementIntentZ,
            float currentYawDegrees) {
        requireFinite(
            controllerYawDegrees, movementIntentX, movementIntentZ, currentYawDegrees);
        if (mode == RotationMode.CONTROLLER_DESIRED) {
            return wrapDegrees(controllerYawDegrees);
        }
        float length = (float)Math.sqrt(
            movementIntentX * movementIntentX + movementIntentZ * movementIntentZ);
        return length > 0.0001f
            ? wrapDegrees((float)Math.toDegrees(
                Math.atan2(movementIntentX, -movementIntentZ)))
            : wrapDegrees(currentYawDegrees);
    }

    public static float stepFacingYaw(
            float currentYawDegrees,
            float desiredYawDegrees,
            float rotationRateDegreesPerSecond,
            float deltaSeconds) {
        requireFinite(
            currentYawDegrees, desiredYawDegrees,
            rotationRateDegreesPerSecond, deltaSeconds);
        if (rotationRateDegreesPerSecond < 0.0f || deltaSeconds < 0.0f) {
            throw new IllegalArgumentException("directional_facing_rate_invalid");
        }
        float delta = shortestDeltaDegrees(
            desiredYawDegrees, currentYawDegrees);
        float maximum = rotationRateDegreesPerSecond * deltaSeconds;
        return wrapDegrees(currentYawDegrees + clamp(delta, -maximum, maximum));
    }

    public static String cycle(Direction direction, boolean walking, boolean sprinting) {
        if (sprinting && direction == Direction.FORWARD) return "MF_Run_Fwd";
        return "MM_Unarmed_" + (walking ? "Walk_" : "Jog_") + token(direction);
    }

    public static String start(Direction direction, boolean walking) {
        // The verified local contract set does not contain the MF_Unarmed_Walk_*_Start clips
        // selected by the ULS DataAsset. Walking therefore enters its cycle through the normal
        // Hermite cross-fade instead of substituting similarly named MM clips.
        return walking ? null : "MM_Unarmed_Jog_" + token(direction) + "_Start";
    }

    public static String stop(Direction direction, boolean walking) {
        return "MM_Unarmed_" + (walking ? "Walk_" : "Jog_")
            + token(direction) + "_Stop";
    }

    /** Returns the exact consumed world-root yaw for a verified 90 degree turn clip. */
    public static float turnRootYawDegrees(String animationName, float elapsedSeconds) {
        requireFinite(elapsedSeconds);
        if (elapsedSeconds < 0.0f) {
            throw new IllegalArgumentException("directional_turn_elapsed_invalid");
        }
        float[] samples;
        if ("MM_Unarmed_TurnLeft_90".equals(animationName)) {
            samples = TURN_LEFT_ROOT_YAW_DEGREES;
        } else if ("MM_Unarmed_TurnRight_90".equals(animationName)) {
            samples = TURN_RIGHT_ROOT_YAW_DEGREES;
        } else {
            throw new IllegalArgumentException("directional_turn_animation_unverified");
        }
        float sample = elapsedSeconds * TURN_ROOT_SAMPLE_RATE_HZ;
        int lower = Math.min((int)Math.floor(sample), samples.length - 1);
        if (lower >= samples.length - 1) return samples[samples.length - 1];
        float alpha = sample - lower;
        return samples[lower] + (samples[lower + 1] - samples[lower]) * alpha;
    }

    public static boolean isCycle(String animationName) {
        if ("MF_Run_Fwd".equals(animationName)) return true;
        if (animationName == null) return false;
        for (Direction direction : Direction.values()) {
            if (cycle(direction, true, false).equals(animationName)
                    || cycle(direction, false, false).equals(animationName)) {
                return true;
            }
        }
        return false;
    }

    public static boolean isWalkCycle(String animationName) {
        if (animationName == null) return false;
        for (Direction direction : Direction.values()) {
            if (cycle(direction, true, false).equals(animationName)) return true;
        }
        return false;
    }

    private static String token(Direction direction) {
        if (direction == null) direction = Direction.FORWARD;
        switch (direction) {
            case BACKWARD: return "Bwd";
            case LEFT: return "Left";
            case RIGHT: return "Right";
            default: return "Fwd";
        }
    }

    private static float shortestDeltaDegrees(float desired, float current) {
        float delta = wrapDegrees(desired) - wrapDegrees(current);
        if (delta > 180.0f) delta -= 360.0f;
        if (delta < -180.0f) delta += 360.0f;
        return delta;
    }

    private static float wrapDegrees(float value) {
        float wrapped = value % 360.0f;
        return wrapped < 0.0f ? wrapped + 360.0f : wrapped;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("directional_locomotion_non_finite");
        }
    }
}
