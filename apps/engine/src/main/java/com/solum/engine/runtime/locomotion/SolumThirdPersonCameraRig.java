package com.solum.engine.runtime.locomotion;

import com.solum.engine.runtime.character.SolumCameraProfile;

/**
 * Stateful SOLUM adapter for the exact ULS third-person SpringArm contract.
 *
 * <p>The desired view rotation and arm distance are owned by touch/controller input. Character
 * movement and traversal never write either value. The current device-accepted policy applies
 * target-position lag and the exact local socket offset, but deliberately does not recover zoom
 * or continue rotating after a manual gesture.</p>
 */
public final class SolumThirdPersonCameraRig {
    public static final String SOURCE_BP_SHA256 =
        "7c6a44105f807934458e8f7968d328a2867deaf7d49fb135e4dbcd3e6aaa6d5c";

    public static final float SOURCE_DEFAULT_ARM_LENGTH_METERS = 1.70f;
    public static final float MANUAL_DEFAULT_ARM_LENGTH_METERS = 2.80f;
    public static final float CAMERA_LAG_SPEED_PER_SECOND = 15.0f;
    public static final float CAMERA_ROTATION_LAG_SPEED_PER_SECOND = 30.0f;
    public static final float CAMERA_LAG_MAX_TIME_STEP_SECONDS = 1.0f / 60.0f;
    public static final float SPRING_ARM_RELATIVE_Z_METERS =
        0.18492263793945312f;
    /** Source shoulder offset retained for explicit shoulder profiles only. */
    public static final float SOURCE_SOCKET_OFFSET_RIGHT_METERS = 0.60f;
    /** Normal locomotion is centered by product requirement. */
    public static final float SOCKET_OFFSET_RIGHT_METERS = 0.0f;
    public static final float SOCKET_OFFSET_UP_METERS = 0.30f;
    public static final float SOURCE_ARM_INTERP_SPEED_PER_SECOND = 3.0f;

    public static final class Frame {
        public final float eyeX;
        public final float eyeY;
        public final float eyeZ;
        public final float viewTargetX;
        public final float viewTargetY;
        public final float viewTargetZ;
        public final float armOriginX;
        public final float armOriginY;
        public final float armOriginZ;
        public final float armDistanceMeters;
        public final float desiredArmDistanceMeters;
        public final float userBaselineDistanceMeters;
        public final float speedOffsetMeters;
        public final float actionOffsetMeters;
        public final float targetOffsetMeters;
        public final float collisionFraction;
        public final boolean collisionBlocked;
        public final int collisionSamples;
        public final float laggedYawDegrees;
        public final float laggedPitchDegrees;

        private Frame(
                float eyeX, float eyeY, float eyeZ,
                float viewTargetX, float viewTargetY, float viewTargetZ,
                float armOriginX, float armOriginY, float armOriginZ,
                float armDistanceMeters, float desiredArmDistanceMeters,
                float userBaselineDistanceMeters,
                float speedOffsetMeters,
                float actionOffsetMeters,
                float targetOffsetMeters,
                float collisionFraction,
                boolean collisionBlocked,
                int collisionSamples,
                float laggedYawDegrees, float laggedPitchDegrees) {
            this.eyeX = eyeX;
            this.eyeY = eyeY;
            this.eyeZ = eyeZ;
            this.viewTargetX = viewTargetX;
            this.viewTargetY = viewTargetY;
            this.viewTargetZ = viewTargetZ;
            this.armOriginX = armOriginX;
            this.armOriginY = armOriginY;
            this.armOriginZ = armOriginZ;
            this.armDistanceMeters = armDistanceMeters;
            this.desiredArmDistanceMeters = desiredArmDistanceMeters;
            this.userBaselineDistanceMeters = userBaselineDistanceMeters;
            this.speedOffsetMeters = speedOffsetMeters;
            this.actionOffsetMeters = actionOffsetMeters;
            this.targetOffsetMeters = targetOffsetMeters;
            this.collisionFraction = collisionFraction;
            this.collisionBlocked = collisionBlocked;
            this.collisionSamples = collisionSamples;
            this.laggedYawDegrees = laggedYawDegrees;
            this.laggedPitchDegrees = laggedPitchDegrees;
        }
    }

    private boolean initialized;
    private Quaternion laggedRotation = Quaternion.identity();
    private float laggedTargetX;
    private float laggedTargetY;
    private float laggedTargetZ;
    private float userBaselineDistanceMeters = MANUAL_DEFAULT_ARM_LENGTH_METERS;
    private float speedOffsetMeters;
    private float actionOffsetMeters;
    private float targetOffsetMeters;
    private float collisionFraction = 1.0f;
    private SolumCameraProfile profile = SolumCameraProfile.centeredLocomotion();

    public void setProfile(SolumCameraProfile profile) {
        if (profile == null) throw new IllegalArgumentException("camera_profile_missing");
        this.profile = profile;
        userBaselineDistanceMeters = clamp(
            userBaselineDistanceMeters,
            profile.minimumDistanceMeters, profile.maximumDistanceMeters);
        initialized = false;
    }

    public SolumCameraProfile profile() {
        return profile;
    }

    public void reset(
            float desiredYawDegrees,
            float desiredPitchDegrees,
            float characterX,
            float characterY,
            float characterZ) {
        reset(
            desiredYawDegrees, desiredPitchDegrees,
            MANUAL_DEFAULT_ARM_LENGTH_METERS,
            characterX, characterY, characterZ);
    }

    public void reset(
            float desiredYawDegrees,
            float desiredPitchDegrees,
            float manualArmDistanceMeters,
            float characterX,
            float characterY,
            float characterZ) {
        requireFinite(
            desiredYawDegrees, desiredPitchDegrees, manualArmDistanceMeters,
            characterX, characterY, characterZ);
        if (manualArmDistanceMeters <= 0.0f) {
            throw new IllegalArgumentException("third_person_camera_arm_reset_invalid");
        }
        laggedRotation = Quaternion.fromYawPitchDegrees(
            desiredYawDegrees, desiredPitchDegrees);
        laggedTargetX = characterX;
        laggedTargetY = characterY + profile.targetHeightMeters;
        laggedTargetZ = characterZ;
        userBaselineDistanceMeters = clamp(
            manualArmDistanceMeters,
            profile.minimumDistanceMeters,
            profile.maximumDistanceMeters);
        speedOffsetMeters = 0.0f;
        actionOffsetMeters = 0.0f;
        targetOffsetMeters = 0.0f;
        collisionFraction = 1.0f;
        initialized = true;
    }

    /** Preserve direct pinch ownership until the user changes it again. */
    public void overrideArmDistanceMeters(float distanceMeters) {
        if (!Float.isFinite(distanceMeters) || distanceMeters <= 0.0f) {
            throw new IllegalArgumentException("third_person_camera_arm_override_invalid");
        }
        userBaselineDistanceMeters = clamp(
            distanceMeters,
            profile.minimumDistanceMeters,
            profile.maximumDistanceMeters);
    }

    /** Action/profile contributions are additive and never mutate the user's zoom baseline. */
    public void setActionOffsetMeters(float value) {
        requireFinite(value);
        actionOffsetMeters = value;
    }

    /** Target-framing contribution is an interface layer; no target policy is invented here. */
    public void setTargetOffsetMeters(float value) {
        requireFinite(value);
        targetOffsetMeters = value;
    }

    public float userBaselineDistanceMeters() {
        return userBaselineDistanceMeters;
    }

    public Frame update(
            float deltaSeconds,
            float desiredYawDegrees,
            float desiredPitchDegrees,
            float horizontalSpeedMetersPerSecond,
            float slopePitchDegrees,
            float characterX,
            float characterY,
            float characterZ) {
        return update(
            deltaSeconds,
            desiredYawDegrees,
            desiredPitchDegrees,
            horizontalSpeedMetersPerSecond,
            slopePitchDegrees,
            characterX,
            characterY,
            characterZ,
            SolumCameraCollisionSweep.NONE);
    }

    public Frame update(
            float deltaSeconds,
            float desiredYawDegrees,
            float desiredPitchDegrees,
            float horizontalSpeedMetersPerSecond,
            float slopePitchDegrees,
            float characterX,
            float characterY,
            float characterZ,
            SolumCameraCollisionSweep.SceneQuery collisionQuery) {
        requireFinite(
            deltaSeconds, desiredYawDegrees, desiredPitchDegrees,
            horizontalSpeedMetersPerSecond, slopePitchDegrees,
            characterX, characterY, characterZ);
        if (deltaSeconds < 0.0f || horizontalSpeedMetersPerSecond < 0.0f) {
            throw new IllegalArgumentException("third_person_camera_update_invalid");
        }
        if (!initialized) {
            reset(
                desiredYawDegrees, desiredPitchDegrees,
                userBaselineDistanceMeters,
                characterX, characterY, characterZ);
        }

        float desiredTargetX = characterX;
        float desiredTargetY = characterY + profile.targetHeightMeters;
        float desiredTargetZ = characterZ;
        Quaternion desiredRotation = Quaternion.fromYawPitchDegrees(
            desiredYawDegrees, desiredPitchDegrees);

        if (deltaSeconds > 0.0f) {
            updateLaggedTarget(
                desiredTargetX, desiredTargetY, desiredTargetZ, deltaSeconds);
        }
        // Manual view is direct. Keeping rotation lag here made the camera continue to move after
        // ACTION_UP, which is indistinguishable from an automatic camera owner on touch devices.
        laggedRotation = desiredRotation;
        float desiredSpeedOffset = desiredArmDistanceMeters(
            horizontalSpeedMetersPerSecond, slopePitchDegrees)
            - SOURCE_DEFAULT_ARM_LENGTH_METERS;
        if (deltaSeconds > 0.0f) {
            speedOffsetMeters = fInterpTo(
                speedOffsetMeters, desiredSpeedOffset,
                deltaSeconds, SOURCE_ARM_INTERP_SPEED_PER_SECOND);
        }
        float desiredArmDistance = clamp(
            userBaselineDistanceMeters
                + speedOffsetMeters
                + actionOffsetMeters
                + targetOffsetMeters,
            profile.minimumDistanceMeters,
            profile.maximumDistanceMeters);

        float[] forward = laggedRotation.rotate(0.0f, 0.0f, -1.0f);
        float[] right = laggedRotation.rotate(1.0f, 0.0f, 0.0f);
        float[] up = laggedRotation.rotate(0.0f, 1.0f, 0.0f);
        float desiredEyeX = laggedTargetX - forward[0] * desiredArmDistance
            + right[0] * profile.rightOffsetMeters
            + up[0] * profile.upOffsetMeters;
        float desiredEyeY = laggedTargetY - forward[1] * desiredArmDistance
            + right[1] * profile.rightOffsetMeters
            + up[1] * profile.upOffsetMeters;
        float desiredEyeZ = laggedTargetZ - forward[2] * desiredArmDistance
            + right[2] * profile.rightOffsetMeters
            + up[2] * profile.upOffsetMeters;
        SolumCameraCollisionSweep.Result collision =
            SolumCameraCollisionSweep.sweep(
                laggedTargetX, laggedTargetY, laggedTargetZ,
                desiredEyeX, desiredEyeY, desiredEyeZ,
                SolumCameraCollisionSweep.UE_DEFAULT_PROBE_RADIUS_METERS,
                collisionQuery == null
                    ? SolumCameraCollisionSweep.NONE : collisionQuery);
        if (collision.clearFraction < collisionFraction) {
            collisionFraction = collision.clearFraction;
        } else if (deltaSeconds > 0.0f) {
            // The exact source BlendLocations retracts immediately. Recovery uses the already
            // verified ULS arm FInterpTo response so clearing a wall cannot pop the camera.
            collisionFraction = fInterpTo(
                collisionFraction, collision.clearFraction,
                deltaSeconds, SOURCE_ARM_INTERP_SPEED_PER_SECOND);
        } else {
            collisionFraction = collision.clearFraction;
        }
        collisionFraction = clamp(collisionFraction, 0.0f, 1.0f);
        float eyeX = laggedTargetX
            + (desiredEyeX - laggedTargetX) * collisionFraction;
        float eyeY = laggedTargetY
            + (desiredEyeY - laggedTargetY) * collisionFraction;
        float eyeZ = laggedTargetZ
            + (desiredEyeZ - laggedTargetZ) * collisionFraction;
        float laggedPitch = (float)Math.toDegrees(
            Math.asin(clamp(forward[1], -1.0f, 1.0f)));
        float laggedYaw = (float)Math.toDegrees(
            Math.atan2(forward[0], -forward[2]));
        return new Frame(
            eyeX, eyeY, eyeZ,
            eyeX + forward[0], eyeY + forward[1], eyeZ + forward[2],
            laggedTargetX, laggedTargetY, laggedTargetZ,
            desiredArmDistance * collisionFraction, desiredArmDistance,
            userBaselineDistanceMeters,
            speedOffsetMeters,
            actionOffsetMeters,
            targetOffsetMeters,
            collisionFraction,
            collision.blocked,
            collision.samples,
            wrapDegrees(laggedYaw), laggedPitch);
    }

    /** Exact normal unarmed/non-aiming DEMO_Camera_Update graph, converted cm -> m. */
    public static float desiredArmDistanceMeters(
            float horizontalSpeedMetersPerSecond,
            float slopePitchDegrees) {
        requireFinite(horizontalSpeedMetersPerSecond, slopePitchDegrees);
        if (horizontalSpeedMetersPerSecond < 0.0f) {
            throw new IllegalArgumentException("third_person_camera_speed_invalid");
        }
        float displacementCentimetersPerSecond =
            horizontalSpeedMetersPerSecond * 100.0f;
        float defaultCentimeters = SOURCE_DEFAULT_ARM_LENGTH_METERS * 100.0f;
        float maximumCentimeters = defaultCentimeters
            + displacementCentimetersPerSecond / 5.0f;
        float clampedCentimeters = clamp(
            displacementCentimetersPerSecond,
            defaultCentimeters,
            maximumCentimeters);
        return (clampedCentimeters
            + Math.abs(slopePitchDegrees) * 3.0f) * 0.01f;
    }

    /** UE FMath::FInterpTo. */
    public static float fInterpTo(
            float current,
            float target,
            float deltaSeconds,
            float interpSpeedPerSecond) {
        requireFinite(current, target, deltaSeconds, interpSpeedPerSecond);
        if (deltaSeconds < 0.0f) {
            throw new IllegalArgumentException("third_person_camera_interp_invalid");
        }
        if (interpSpeedPerSecond <= 0.0f) return target;
        float distance = target - current;
        if (distance * distance < 1.0e-8f) return target;
        float alpha = clamp(
            deltaSeconds * interpSpeedPerSecond, 0.0f, 1.0f);
        return current + distance * alpha;
    }

    private void updateLaggedTarget(
            float targetX, float targetY, float targetZ, float deltaSeconds) {
        float startX = laggedTargetX;
        float startY = laggedTargetY;
        float startZ = laggedTargetZ;
        float remaining = deltaSeconds;
        float elapsed = 0.0f;
        while (remaining > 0.0f) {
            float step = Math.min(CAMERA_LAG_MAX_TIME_STEP_SECONDS, remaining);
            elapsed += step;
            float targetAlpha = clamp(elapsed / deltaSeconds, 0.0f, 1.0f);
            float stepTargetX = startX + (targetX - startX) * targetAlpha;
            float stepTargetY = startY + (targetY - startY) * targetAlpha;
            float stepTargetZ = startZ + (targetZ - startZ) * targetAlpha;
            float interpAlpha = clamp(
                step * CAMERA_LAG_SPEED_PER_SECOND, 0.0f, 1.0f);
            laggedTargetX += (stepTargetX - laggedTargetX) * interpAlpha;
            laggedTargetY += (stepTargetY - laggedTargetY) * interpAlpha;
            laggedTargetZ += (stepTargetZ - laggedTargetZ) * interpAlpha;
            remaining -= step;
        }
    }

    private static final class Quaternion {
        final float x;
        final float y;
        final float z;
        final float w;

        Quaternion(float x, float y, float z, float w) {
            float length = (float)Math.sqrt(x * x + y * y + z * z + w * w);
            if (!(length > 0.0f) || !Float.isFinite(length)) {
                throw new IllegalArgumentException("third_person_camera_quaternion_invalid");
            }
            this.x = x / length;
            this.y = y / length;
            this.z = z / length;
            this.w = w / length;
        }

        static Quaternion identity() {
            return new Quaternion(0.0f, 0.0f, 0.0f, 1.0f);
        }

        static Quaternion fromYawPitchDegrees(float yawDegrees, float pitchDegrees) {
            float halfYaw = (float)Math.toRadians(-yawDegrees) * 0.5f;
            float halfPitch = (float)Math.toRadians(pitchDegrees) * 0.5f;
            Quaternion yaw = new Quaternion(
                0.0f, (float)Math.sin(halfYaw), 0.0f,
                (float)Math.cos(halfYaw));
            Quaternion pitch = new Quaternion(
                (float)Math.sin(halfPitch), 0.0f, 0.0f,
                (float)Math.cos(halfPitch));
            return multiply(yaw, pitch);
        }

        static Quaternion multiply(Quaternion left, Quaternion right) {
            return new Quaternion(
                left.w * right.x + left.x * right.w
                    + left.y * right.z - left.z * right.y,
                left.w * right.y - left.x * right.z
                    + left.y * right.w + left.z * right.x,
                left.w * right.z + left.x * right.y
                    - left.y * right.x + left.z * right.w,
                left.w * right.w - left.x * right.x
                    - left.y * right.y - left.z * right.z);
        }

        float[] rotate(float vx, float vy, float vz) {
            float tx = 2.0f * (y * vz - z * vy);
            float ty = 2.0f * (z * vx - x * vz);
            float tz = 2.0f * (x * vy - y * vx);
            return new float[] {
                vx + w * tx + (y * tz - z * ty),
                vy + w * ty + (z * tx - x * tz),
                vz + w * tz + (x * ty - y * tx),
            };
        }
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static float wrapDegrees(float value) {
        float out = value;
        while (out > 180.0f) out -= 360.0f;
        while (out < -180.0f) out += 360.0f;
        return out;
    }

    private static void requireFinite(float... values) {
        for (float value : values) {
            if (!Float.isFinite(value)) {
                throw new IllegalArgumentException("third_person_camera_input_invalid");
            }
        }
    }
}
