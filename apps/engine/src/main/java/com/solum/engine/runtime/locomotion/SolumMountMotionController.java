package com.solum.engine.runtime.locomotion;

/**
 * Deterministic mount steering owner. It produces motion/pose intent; animation and transforms
 * stay owned by the runtime adapter.
 */
public final class SolumMountMotionController {
    public enum Turn { NONE, LEFT, RIGHT }
    public enum Gait { IDLE, WALK, JOG, SPRINT, AIRBORNE }
    public enum GaitRequest { WALK, JOG, SPRINT }

    public static final class State {
        public final float yawDegrees;
        public final float yawRateDegreesPerSecond;
        public final float bodyLeanDegrees;
        public final float targetSpeedMetersPerSecond;
        public final float velocityX;
        public final float velocityZ;
        public final float lateralSpeedMetersPerSecond;
        public final Turn turn;
        public final Gait gait;
        public final boolean turnInPlace;

        private State(
                float yawDegrees, float yawRateDegreesPerSecond,
                float bodyLeanDegrees, float targetSpeedMetersPerSecond,
                float velocityX, float velocityZ,
                float lateralSpeedMetersPerSecond,
                Turn turn, Gait gait, boolean turnInPlace) {
            this.yawDegrees = yawDegrees;
            this.yawRateDegreesPerSecond = yawRateDegreesPerSecond;
            this.bodyLeanDegrees = bodyLeanDegrees;
            this.targetSpeedMetersPerSecond = targetSpeedMetersPerSecond;
            this.velocityX = velocityX;
            this.velocityZ = velocityZ;
            this.lateralSpeedMetersPerSecond = lateralSpeedMetersPerSecond;
            this.turn = turn;
            this.gait = gait;
            this.turnInPlace = turnInPlace;
        }
    }

    private final SolumMountMovementProfile profile;
    private float yawRate;
    private float lean;

    public SolumMountMotionController(SolumMountMovementProfile profile) {
        if (profile == null) throw new IllegalArgumentException("mount_profile_missing");
        this.profile = profile;
    }

    public void reset() {
        yawRate = 0.0f;
        lean = 0.0f;
    }

    public State update(
            float currentYawDegrees, float desiredYawDegrees,
            float currentVelocityX, float currentVelocityZ,
            float inputMagnitude,
            boolean sprint, boolean grounded, float deltaSeconds) {
        return update(
            currentYawDegrees, desiredYawDegrees,
            currentVelocityX, currentVelocityZ, inputMagnitude,
            sprint ? GaitRequest.SPRINT : GaitRequest.JOG,
            grounded, deltaSeconds);
    }

    public State update(
            float currentYawDegrees, float desiredYawDegrees,
            float currentVelocityX, float currentVelocityZ,
            float inputMagnitude, GaitRequest requestedGait,
            boolean grounded, float deltaSeconds) {
        if (!Float.isFinite(currentYawDegrees) || !Float.isFinite(desiredYawDegrees)
                || !Float.isFinite(currentVelocityX) || !Float.isFinite(currentVelocityZ)
                || !Float.isFinite(inputMagnitude)
                || !Float.isFinite(deltaSeconds) || deltaSeconds < 0.0f) {
            throw new IllegalArgumentException("mount_motion_input_invalid");
        }
        if (requestedGait == null) {
            throw new IllegalArgumentException("mount_gait_request_missing");
        }
        float currentSpeed = (float)Math.sqrt(
            currentVelocityX * currentVelocityX + currentVelocityZ * currentVelocityZ);
        float input = clamp(inputMagnitude, 0.0f, 1.0f);
        float requestedMaximum = requestedGait == GaitRequest.WALK
            ? profile.walkSpeed
            : requestedGait == GaitRequest.JOG
                ? profile.jogSpeed : profile.sprintSpeed;
        float targetSpeed = input * requestedMaximum;
        float speedRatio = clamp(Math.abs(currentSpeed) / profile.sprintSpeed, 0.0f, 1.0f);
        float yawLimit = lerp(profile.turnRateAtRest, profile.turnRateAtSprint, speedRatio);
        float yawError = input > 0.0001f
            ? shortestDegrees(desiredYawDegrees - currentYawDegrees) : 0.0f;
        float desiredRate = clamp(yawError * profile.steeringResponse, -yawLimit, yawLimit);
        if (!grounded) desiredRate *= SolumDeerMountState.AIR_CONTROL;
        yawRate = moveTowards(
            yawRate, desiredRate, profile.steeringAcceleration * deltaSeconds);
        float yawStep = yawRate * deltaSeconds;
        if (Math.abs(yawStep) > Math.abs(yawError)) {
            yawStep = yawError;
            yawRate = deltaSeconds > 0.0f ? yawStep / deltaSeconds : 0.0f;
        }
        float outputYaw = wrapDegrees(currentYawDegrees + yawStep);
        float targetLean = grounded && input > 0.0001f
            ? clamp(yawRate / yawLimit, -1.0f, 1.0f)
                * profile.maximumBodyLeanDegrees
            : 0.0f;
        lean = moveTowards(
            lean, targetLean,
            profile.maximumBodyLeanDegrees * profile.bodyLeanResponse * deltaSeconds);
        boolean turnInPlace = grounded
            && currentSpeed < profile.walkSpeed * 0.35f
            && Math.abs(yawError) >= profile.turnInPlaceThresholdDegrees;
        Turn turn = yawRate < -0.5f ? Turn.LEFT : yawRate > 0.5f ? Turn.RIGHT : Turn.NONE;

        // The deer's facing direction owns grounded travel. The previous adapter accelerated a
        // free world-space velocity vector toward the new heading, so old lateral velocity kept
        // sliding after the body had turned. Decompose in the new local frame, accelerate only
        // the forward component, and brake side-slip explicitly. This preserves smooth yaw while
        // preventing the mount from behaving like a drifting vehicle.
        float yawRadians = (float)Math.toRadians(outputYaw);
        float forwardX = (float)Math.sin(yawRadians);
        float forwardZ = -(float)Math.cos(yawRadians);
        float rightX = (float)Math.cos(yawRadians);
        float rightZ = (float)Math.sin(yawRadians);
        float forwardSpeed = currentVelocityX * forwardX + currentVelocityZ * forwardZ;
        float lateralSpeed = currentVelocityX * rightX + currentVelocityZ * rightZ;
        float forwardRate = input > 0.0001f ? profile.acceleration : profile.braking;
        float lateralRate = profile.braking;
        if (!grounded) {
            forwardRate *= SolumDeerMountState.AIR_CONTROL;
            lateralRate *= SolumDeerMountState.AIR_CONTROL;
        }
        forwardSpeed = moveTowards(
            forwardSpeed, targetSpeed, forwardRate * deltaSeconds);
        lateralSpeed = moveTowards(
            lateralSpeed, 0.0f, lateralRate * deltaSeconds);
        float outputVelocityX = forwardX * forwardSpeed + rightX * lateralSpeed;
        float outputVelocityZ = forwardZ * forwardSpeed + rightZ * lateralSpeed;
        return new State(
            outputYaw, yawRate, lean, targetSpeed,
            outputVelocityX, outputVelocityZ, lateralSpeed, turn,
            gait((float)Math.sqrt(
                outputVelocityX * outputVelocityX + outputVelocityZ * outputVelocityZ),
                grounded), turnInPlace);
    }

    public boolean admitsObstacleJump(
            float obstacleHeight, float obstacleDepth,
            float landingDepth, boolean landingClear, boolean grounded) {
        return grounded && landingClear
            && Float.isFinite(obstacleHeight) && Float.isFinite(obstacleDepth)
            && Float.isFinite(landingDepth)
            && obstacleHeight > 0.0f && obstacleHeight <= profile.maximumAutoJumpHeight
            && obstacleDepth > 0.0f && obstacleDepth <= profile.maximumAutoJumpDepth
            && landingDepth >= profile.minimumLandingDepth;
    }

    private Gait gait(float speed, boolean grounded) {
        if (!grounded) return Gait.AIRBORNE;
        float value = Math.abs(speed);
        if (value < profile.walkSpeed * 0.5f) return Gait.IDLE;
        if (value < (profile.walkSpeed + profile.jogSpeed) * 0.5f) return Gait.WALK;
        if (value < (profile.jogSpeed + profile.sprintSpeed) * 0.5f) return Gait.JOG;
        return Gait.SPRINT;
    }

    private static float shortestDegrees(float value) {
        float wrapped = wrapDegrees(value);
        return wrapped > 180.0f ? wrapped - 360.0f : wrapped;
    }

    private static float wrapDegrees(float value) {
        float wrapped = value % 360.0f;
        return wrapped < 0.0f ? wrapped + 360.0f : wrapped;
    }

    private static float moveTowards(float value, float target, float maximumDelta) {
        float delta = target - value;
        if (Math.abs(delta) <= maximumDelta) return target;
        return value + Math.copySign(maximumDelta, delta);
    }

    private static float lerp(float a, float b, float t) { return a + (b - a) * t; }
    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
