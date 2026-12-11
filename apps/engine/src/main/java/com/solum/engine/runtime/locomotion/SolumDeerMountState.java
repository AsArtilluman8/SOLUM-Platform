package com.solum.engine.runtime.locomotion;

/**
 * Exact ULS deer possession state shared by the Android Play adapter and host tests.
 *
 * <p>This class owns admission, gait selection and socket transforms only. It deliberately does
 * not synthesize a mounting montage: the verified source set provides deer ground/air and rider
 * ground/air clips, but no translated enter/exit montage.</p>
 */
public final class SolumDeerMountState {
    public enum State { ON_FOOT, MOUNTED }
    public enum Side { LEFT, RIGHT }

    public static final String ROOT_NODE = "SOLUM_DEER_MOUNT_ROOT";
    public static final String ROOT_BONE = "SOLUM_DEER_BONE_root";
    public static final String RIDER_BONE = "SOLUM_DEER_BONE_spine_3";
    public static final String RIDER_IDLE_ANIMATION = "Rider_Idle";
    public static final String RIDER_WALK_ANIMATION = "Rider_Walk";
    public static final String RIDER_JOG_ANIMATION = "Rider_Jog";
    public static final String RIDER_JUMP_ANIMATION = "Rider_Jump";
    public static final String RIDER_JUMP_LOOP_ANIMATION = "Rider_JumpLoop";

    public static final float CAPSULE_HALF_HEIGHT_METERS = 0.9150214386f;
    public static final float CAPSULE_RADIUS_METERS = 0.35f;
    public static final float WALK_SPEED_METERS_PER_SECOND = 3.0f;
    public static final float JOG_SPEED_METERS_PER_SECOND = 11.0f;
    public static final float SPRINT_SPEED_METERS_PER_SECOND = 16.0f;
    public static final float ACCELERATION_METERS_PER_SECOND_SQUARED = 6.0f;
    public static final float BRAKING_METERS_PER_SECOND_SQUARED = 20.0f;
    public static final float JUMP_Z_VELOCITY_METERS_PER_SECOND = 7.0f;
    public static final float GRAVITY_METERS_PER_SECOND_SQUARED = -17.15f;
    public static final float AIR_CONTROL = 0.35f;
    public static final float ROTATION_RATE_YAW_DEGREES_PER_SECOND = 500.0f;
    public static final float AUTHORED_SPAWN_X_METERS = -5.544709291f;
    public static final float AUTHORED_SPAWN_Z_METERS = -11.191910003f;

    // BP_PossessingSlotTrigger.CollisionComp exact source dimensions.
    public static final float ENTRY_TRIGGER_RADIUS_METERS = 0.1067640877f;
    public static final float ENTRY_TRIGGER_HALF_HEIGHT_METERS = 0.6585926819f;
    public static final float RIDER_CAPSULE_RADIUS_METERS = 0.42f;
    public static final float RIDER_CAPSULE_HALF_HEIGHT_METERS = 0.96f;

    private static final float[] RIDER_TRANSLATION = {
        -0.061295129f, -0.131291897f, -0.025125612f
    };
    private static final float[] RIDER_ROTATION = {
        0.68566619f, -0.007791241f, 0.72782743f, 0.00827032f
    };
    private static final float[] ENTER_LEFT_TRANSLATION = {
        -0.790190048f, 0.353253613f, -0.486116577f
    };
    private static final float[] ENTER_LEFT_ROTATION = {
        0.49497175f, -0.49866805f, 0.50128142f, 0.50502483f
    };
    private static final float[] ENTER_RIGHT_TRANSLATION = {
        -0.749669201f, 0.430301812f, 0.512007687f
    };
    private static final float[] ENTER_RIGHT_ROTATION = {
        0.50968629f, -0.48977286f, 0.51003547f, 0.49010840f
    };

    private State state = State.ON_FOOT;
    private Side side = Side.RIGHT;

    public State state() { return state; }
    public Side side() { return side; }
    public boolean isMounted() { return state == State.MOUNTED; }

    public void reset() {
        state = State.ON_FOOT;
        side = Side.RIGHT;
    }

    public Side admissibleSide(
            float characterX, float characterY, float characterZ,
            float leftX, float leftY, float leftZ,
            float rightX, float rightY, float rightZ) {
        float leftDistance = admissionDistanceSquared(
            characterX, characterY, characterZ, leftX, leftY, leftZ);
        float rightDistance = admissionDistanceSquared(
            characterX, characterY, characterZ, rightX, rightY, rightZ);
        boolean left = Float.isFinite(leftDistance);
        boolean right = Float.isFinite(rightDistance);
        if (!left && !right) return null;
        return left && (!right || leftDistance <= rightDistance) ? Side.LEFT : Side.RIGHT;
    }

    public boolean mount(boolean explicitRequest, boolean runtimeBound, Side admittedSide) {
        if (!explicitRequest || !runtimeBound || state != State.ON_FOOT
                || admittedSide == null) return false;
        side = admittedSide;
        state = State.MOUNTED;
        return true;
    }

    public boolean dismount(boolean explicitRequest, boolean runtimeBound) {
        if (!explicitRequest || !runtimeBound || state != State.MOUNTED) return false;
        state = State.ON_FOOT;
        return true;
    }

    public float targetSpeed(float inputMagnitude, boolean sprint) {
        float magnitude = Math.max(0.0f, Math.min(1.0f, inputMagnitude));
        return magnitude * (sprint
            ? SPRINT_SPEED_METERS_PER_SECOND : JOG_SPEED_METERS_PER_SECOND);
    }

    /** Nearest exact source speed sample; no animation name is inferred from a guessed curve. */
    public String selectAnimation(float speed, boolean grounded, boolean rising) {
        return selectAnimation(speed, grounded, rising,
            WALK_SPEED_METERS_PER_SECOND, JOG_SPEED_METERS_PER_SECOND,
            SPRINT_SPEED_METERS_PER_SECOND);
    }

    public String selectAnimation(float speed, boolean grounded, boolean rising,
            float walkSpeed, float jogSpeed, float sprintSpeed) {
        if (!grounded) return rising ? "Deer_Jump" : "Deer_JumpApex";
        float value = Math.max(0.0f, speed);
        if (value < walkSpeed * 0.5f) return "Deer_Idle";
        if (value < (walkSpeed + jogSpeed) * 0.5f) {
            return "Deer_Walk";
        }
        if (value < (jogSpeed + sprintSpeed) * 0.5f) {
            return "Deer_Jog";
        }
        return "Deer_Sprint";
    }

    /** Exact Data_AnimSet_UE5_Riding mapping kept in the same owner as the deer gait. */
    public String selectRiderAnimation(
            float speed, boolean grounded, boolean rising, boolean jumpStartFinished) {
        return selectRiderAnimation(speed, grounded, rising, jumpStartFinished,
            WALK_SPEED_METERS_PER_SECOND, JOG_SPEED_METERS_PER_SECOND,
            SPRINT_SPEED_METERS_PER_SECOND);
    }

    public String selectRiderAnimation(
            float speed, boolean grounded, boolean rising, boolean jumpStartFinished,
            float walkSpeed, float jogSpeed, float sprintSpeed) {
        if (!grounded) {
            return rising && !jumpStartFinished
                ? RIDER_JUMP_ANIMATION : RIDER_JUMP_LOOP_ANIMATION;
        }
        String deerAnimation = selectAnimation(
            speed, true, false, walkSpeed, jogSpeed, sprintSpeed);
        if ("Deer_Walk".equals(deerAnimation)) return RIDER_WALK_ANIMATION;
        if ("Deer_Jog".equals(deerAnimation)
                || "Deer_Sprint".equals(deerAnimation)) return RIDER_JOG_ANIMATION;
        return RIDER_IDLE_ANIMATION;
    }

    public float[] riderLocalTransform() {
        return matrix(RIDER_TRANSLATION, RIDER_ROTATION);
    }

    public float[] entryLocalTransform(Side requestedSide) {
        return requestedSide == Side.LEFT
            ? matrix(ENTER_LEFT_TRANSLATION, ENTER_LEFT_ROTATION)
            : matrix(ENTER_RIGHT_TRANSLATION, ENTER_RIGHT_ROTATION);
    }

    private static float admissionDistanceSquared(
            float characterX, float characterY, float characterZ,
            float slotX, float slotY, float slotZ) {
        float verticalLimit = RIDER_CAPSULE_HALF_HEIGHT_METERS
            + ENTRY_TRIGGER_HALF_HEIGHT_METERS;
        if (Math.abs(characterY - slotY) > verticalLimit) return Float.NaN;
        float dx = characterX - slotX;
        float dz = characterZ - slotZ;
        float radius = RIDER_CAPSULE_RADIUS_METERS + ENTRY_TRIGGER_RADIUS_METERS;
        float distance = dx * dx + dz * dz;
        return distance <= radius * radius ? distance : Float.NaN;
    }

    private static float[] matrix(float[] translation, float[] rotation) {
        float x = rotation[0], y = rotation[1], z = rotation[2], w = rotation[3];
        float norm = (float)Math.sqrt(x * x + y * y + z * z + w * w);
        if (!Float.isFinite(norm) || norm <= 1.0e-6f) {
            throw new IllegalStateException("deer_socket_quaternion_invalid");
        }
        x /= norm; y /= norm; z /= norm; w /= norm;
        return new float[] {
            1.0f - 2.0f * (y * y + z * z),
            2.0f * (x * y + z * w),
            2.0f * (x * z - y * w), 0.0f,
            2.0f * (x * y - z * w),
            1.0f - 2.0f * (x * x + z * z),
            2.0f * (y * z + x * w), 0.0f,
            2.0f * (x * z + y * w),
            2.0f * (y * z - x * w),
            1.0f - 2.0f * (x * x + y * y), 0.0f,
            translation[0], translation[1], translation[2], 1.0f,
        };
    }
}
