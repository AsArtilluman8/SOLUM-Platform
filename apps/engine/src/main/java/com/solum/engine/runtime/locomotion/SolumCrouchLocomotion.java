package com.solum.engine.runtime.locomotion;

/** Exact ULS Crouch stance, directional speed and animation-state owner. */
public final class SolumCrouchLocomotion {
    public enum Direction { FORWARD, BACKWARD, LEFT, RIGHT }

    private enum Phase { STANDING, ENTRY, IDLE, START, CYCLE, STOP, EXIT }

    public static final float STANDING_HALF_HEIGHT_METERS = 0.96f;
    public static final float CROUCHED_HALF_HEIGHT_METERS = 0.60f;
    public static final float FORWARD_SPEED_METERS_PER_SECOND = 2.50f;
    public static final float LATERAL_SPEED_METERS_PER_SECOND = 2.00f;
    public static final float BACKWARD_SPEED_METERS_PER_SECOND = 1.50f;

    private Phase phase = Phase.STANDING;
    private Direction direction = Direction.FORWARD;

    public boolean toggle(boolean grounded, boolean traversalActive) {
        if (!SolumLocomotionTransitionCoordinator.canBegin(
                SolumLocomotionTransitionCoordinator.Action.CROUCH_TOGGLE,
                true, grounded, isCrouchedCapsule(), traversalActive, false)) {
            return false;
        }
        if (phase == Phase.STANDING) {
            phase = Phase.ENTRY;
            direction = Direction.FORWARD;
            return true;
        }
        if (phase != Phase.EXIT) {
            phase = Phase.EXIT;
            return true;
        }
        return false;
    }

    public void reset() {
        phase = Phase.STANDING;
        direction = Direction.FORWARD;
    }

    public String selectAnimation(
            boolean moving, Direction requestedDirection,
            String currentAnimation, boolean currentAnimationFinished) {
        if (requestedDirection == null) requestedDirection = direction;
        if (phase == Phase.STANDING) return null;
        if (phase == Phase.ENTRY) {
            if (!SolumLocomotionTransitionCoordinator
                    .useStationaryTransitionPose(true, moving)) {
                phase = Phase.START;
                direction = requestedDirection;
            } else if (!finished("MM_Unarmed_Crouch_Entry",
                    currentAnimation, currentAnimationFinished)) {
                return "MM_Unarmed_Crouch_Entry";
            } else {
                phase = Phase.IDLE;
                direction = requestedDirection;
            }
        } else if (phase == Phase.EXIT) {
            if (!SolumLocomotionTransitionCoordinator
                    .useStationaryTransitionPose(true, moving)) {
                phase = Phase.STANDING;
                return null;
            } else if (!finished("MM_Unarmed_Crouch_Exit",
                    currentAnimation, currentAnimationFinished)) {
                return "MM_Unarmed_Crouch_Exit";
            }
            phase = Phase.STANDING;
            return null;
        }
        if (moving) {
            if (phase == Phase.IDLE || phase == Phase.STOP) {
                phase = Phase.START;
                direction = requestedDirection;
            } else if (phase == Phase.START
                    && finished(animation(direction, "Start"),
                        currentAnimation, currentAnimationFinished)) {
                phase = Phase.CYCLE;
            } else if (phase == Phase.CYCLE && direction != requestedDirection) {
                // Direction changes while already moving stay in the cyclic locomotion
                // family. ULS only selects Start from a stationary transition.
                direction = requestedDirection;
            }
            if (phase == Phase.START) return animation(direction, "Start");
            return animation(direction, null);
        }
        if (phase == Phase.START || phase == Phase.CYCLE) {
            phase = Phase.STOP;
        } else if (phase == Phase.STOP
                && finished(animation(direction, "Stop"),
                    currentAnimation, currentAnimationFinished)) {
            phase = Phase.IDLE;
        }
        if (phase == Phase.STOP) return animation(direction, "Stop");
        phase = Phase.IDLE;
        return "MM_Unarmed_Crouch_Idle";
    }

    public boolean isCrouchedCapsule() {
        return phase != Phase.STANDING;
    }

    public boolean isExiting() { return phase == Phase.EXIT; }

    public float capsuleHalfHeightMeters() {
        return isCrouchedCapsule()
            ? CROUCHED_HALF_HEIGHT_METERS : STANDING_HALF_HEIGHT_METERS;
    }

    public float maximumSpeedMetersPerSecond(Direction value) {
        if (value == Direction.BACKWARD) return BACKWARD_SPEED_METERS_PER_SECOND;
        if (value == Direction.LEFT || value == Direction.RIGHT) {
            return LATERAL_SPEED_METERS_PER_SECOND;
        }
        return FORWARD_SPEED_METERS_PER_SECOND;
    }

    public static Direction direction(
            float worldX, float worldZ, float characterYawDegrees) {
        float yaw = (float)Math.toRadians(characterYawDegrees);
        float forwardX = (float)Math.sin(yaw);
        float forwardZ = -(float)Math.cos(yaw);
        float rightX = (float)Math.cos(yaw);
        float rightZ = (float)Math.sin(yaw);
        float localForward = worldX * forwardX + worldZ * forwardZ;
        float localRight = worldX * rightX + worldZ * rightZ;
        if (Math.abs(localForward) >= Math.abs(localRight)) {
            return localForward >= 0.0f ? Direction.FORWARD : Direction.BACKWARD;
        }
        return localRight >= 0.0f ? Direction.RIGHT : Direction.LEFT;
    }

    private static String animation(Direction value, String suffix) {
        String token;
        switch (value) {
            case BACKWARD: token = "Bwd"; break;
            case LEFT: token = "Left"; break;
            case RIGHT: token = "Right"; break;
            default: token = "Fwd"; break;
        }
        return "MM_Unarmed_Crouch_Walk_" + token
            + (suffix == null ? "" : "_" + suffix);
    }

    private static boolean finished(
            String expected, String current, boolean currentFinished) {
        return expected.equals(current) && currentFinished;
    }
}
