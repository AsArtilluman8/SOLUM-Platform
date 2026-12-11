package com.solum.engine.runtime.locomotion;

/**
 * Exact, renderer-independent ULS swimming movement contract.
 *
 * <p>The movement tables are the resolved values of the verified
 * {@code Data_Movement_UE5Human_Default} asset over its
 * {@code PDA_MovementDataSettings} class defaults. State admission mirrors the decoded ULS
 * movement owner: Surface Swim cannot start while Flying, Swim uses UE movement mode 5, and Exit
 * returns to Walking mode 1. This class does not pretend that the supplied two-frame T-pose/sample
 * animations or the missing Engine Water material are a production visual implementation.</p>
 */
public final class SolumSwimLocomotion {
    public enum Mode { WALKING, SURFACE, DIVING }
    public enum VerticalIntent { NEUTRAL, DESCEND, ASCEND }
    public enum Gait { SLOW, NORMAL, FAST }
    public enum Direction {
        FORWARD,
        BACKWARD,
        LEFT,
        RIGHT,
        FORWARD_LEFT,
        FORWARD_RIGHT,
        BACKWARD_LEFT,
        BACKWARD_RIGHT
    }

    public static final int UE_MOVEMENT_MODE_WALKING = 1;
    public static final int UE_MOVEMENT_MODE_SWIMMING = 5;
    public static final float INTERPOLATION_SPEED = 10.0f;
    public static final float HUMAN_ACCELERATION_METERS_PER_SECOND_SQUARED = 2.5f;
    public static final float ENTER_MESH_OFFSET_Y_METERS = -1.3f;
    public static final float SOURCE_ENTER_MESH_YAW_DEGREES = -90.0f;

    private Mode mode = Mode.WALKING;
    private VerticalIntent verticalIntent = VerticalIntent.NEUTRAL;

    public Mode mode() { return mode; }
    public boolean isSwimming() { return mode != Mode.WALKING; }
    public VerticalIntent verticalIntent() { return verticalIntent; }

    public void reset() {
        mode = Mode.WALKING;
        verticalIntent = VerticalIntent.NEUTRAL;
    }

    /**
     * Enter only from a bound, observed water body. ULS EnterSurfaceSwim explicitly rejects Flying.
     */
    public boolean enterSurface(
            boolean explicitRequest,
            boolean waterRuntimeBound,
            boolean inWaterBody,
            boolean flying) {
        if (!explicitRequest || !waterRuntimeBound || !inWaterBody || flying
                || mode != Mode.WALKING) return false;
        mode = Mode.SURFACE;
        verticalIntent = VerticalIntent.NEUTRAL;
        return true;
    }

    /** Dive stays fail-closed until the decoded water-depth predicate is true end-to-end. */
    public boolean enterDive(
            boolean explicitRequest,
            boolean waterRuntimeBound,
            boolean inWaterBody,
            boolean depthPredicateSatisfied) {
        if (!explicitRequest || !waterRuntimeBound || !inWaterBody || !depthPredicateSatisfied
                || mode != Mode.SURFACE) return false;
        mode = Mode.DIVING;
        verticalIntent = VerticalIntent.DESCEND;
        return true;
    }

    public boolean requestAscend(boolean explicitRequest, boolean inWaterBody) {
        if (!explicitRequest || !inWaterBody || mode != Mode.DIVING) return false;
        verticalIntent = VerticalIntent.ASCEND;
        return true;
    }

    public boolean completeSurface(boolean reachedSurface, boolean inWaterBody) {
        if (!reachedSurface || !inWaterBody || mode != Mode.DIVING
                || verticalIntent != VerticalIntent.ASCEND) return false;
        mode = Mode.SURFACE;
        verticalIntent = VerticalIntent.NEUTRAL;
        return true;
    }

    public void stopVerticalAtBoundary() {
        if (mode == Mode.DIVING) verticalIntent = VerticalIntent.NEUTRAL;
    }

    public boolean exit(boolean explicitRequest, boolean runtimeBound) {
        if (!explicitRequest || !runtimeBound || mode == Mode.WALKING) return false;
        mode = Mode.WALKING;
        verticalIntent = VerticalIntent.NEUTRAL;
        return true;
    }

    /**
     * ULS UpdateBuoyancyCharLocation preserves the horizontal actor coordinates and replaces only
     * the vertical coordinate with the current pontoon WaterSurfacePosition coordinate.
     */
    public float surfaceLockedY(float currentX, float currentZ, float waterSurfaceY) {
        if (mode != Mode.SURFACE || !Float.isFinite(currentX)
                || !Float.isFinite(currentZ) || !Float.isFinite(waterSurfaceY)) {
            throw new IllegalStateException("swim_surface_lock_observation_invalid");
        }
        return waterSurfaceY;
    }

    /**
     * Places the Character owner so the measured reference-pose pelvis, not an arbitrary actor
     * origin, meets the physical water surface. The offset is derived from BodyProfile and must
     * stay within the capsule rather than becoming a hand-tuned submersion constant.
     */
    public float surfacePresentationY(
            float waterSurfaceY, float rootOffsetY, float pelvisOffsetY,
            float capsuleHalfHeightMeters) {
        if (mode != Mode.SURFACE || !Float.isFinite(waterSurfaceY)
                || !Float.isFinite(rootOffsetY) || !Float.isFinite(pelvisOffsetY)
                || !Float.isFinite(capsuleHalfHeightMeters)
                || capsuleHalfHeightMeters <= 0.0f) {
            throw new IllegalStateException("swim_surface_body_profile_invalid");
        }
        float rootToPelvis = rootOffsetY + pelvisOffsetY;
        if (Math.abs(rootToPelvis) > capsuleHalfHeightMeters) {
            throw new IllegalStateException("swim_surface_pelvis_outside_capsule");
        }
        return waterSurfaceY - rootToPelvis;
    }

    public float targetSpeedMetersPerSecond(Gait gait, Direction direction) {
        if (gait == null || direction == null) {
            throw new IllegalArgumentException("swim_gait_or_direction_missing");
        }
        float centimetersPerSecond;
        if (mode == Mode.SURFACE) {
            if (gait == Gait.FAST) {
                centimetersPerSecond = directionalSpeed(direction, 500.0f, 450.0f, 400.0f);
            } else {
                // Human Default explicitly overrides Surface Normal with the exact Slow table.
                centimetersPerSecond = directionalSpeed(direction, 250.0f, 200.0f, 150.0f);
            }
        } else if (mode == Mode.DIVING) {
            centimetersPerSecond = gait == Gait.SLOW
                ? directionalSpeed(direction, 250.0f, 200.0f, 150.0f)
                : directionalSpeed(direction, 500.0f, 450.0f, 400.0f);
        } else {
            return 0.0f;
        }
        return centimetersPerSecond * 0.01f;
    }

    public float accelerationMetersPerSecondSquared(Gait gait, Direction direction) {
        if (gait == null || direction == null) {
            throw new IllegalArgumentException("swim_gait_or_direction_missing");
        }
        return HUMAN_ACCELERATION_METERS_PER_SECOND_SQUARED;
    }

    public float brakingMetersPerSecondSquared(Gait gait) {
        if (gait == null) throw new IllegalArgumentException("swim_gait_missing");
        switch (gait) {
            case SLOW: return 6.0f;
            case NORMAL: return 4.0f;
            case FAST: return 3.0f;
            default: throw new AssertionError(gait);
        }
    }

    public float rotationRateDegreesPerSecond(Gait gait) {
        if (gait == null) throw new IllegalArgumentException("swim_gait_missing");
        switch (gait) {
            case SLOW: return 200.0f;
            case NORMAL: return 300.0f;
            case FAST: return 400.0f;
            default: throw new AssertionError(gait);
        }
    }

    private static float directionalSpeed(
            Direction direction,
            float forward,
            float lateralOrForwardDiagonal,
            float backwardOrBackwardDiagonal) {
        switch (direction) {
            case FORWARD: return forward;
            case LEFT:
            case RIGHT:
            case FORWARD_LEFT:
            case FORWARD_RIGHT:
                return lateralOrForwardDiagonal;
            case BACKWARD:
            case BACKWARD_LEFT:
            case BACKWARD_RIGHT:
                return backwardOrBackwardDiagonal;
            default: throw new AssertionError(direction);
        }
    }
}
