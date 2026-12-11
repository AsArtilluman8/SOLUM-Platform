package com.solum.engine.runtime.locomotion;

/** Bounded SpringArm-style sphere sweep independent from Android and the renderer. */
public final class SolumCameraCollisionSweep {
    /** UE 5.5 USpringArmComponent constructor default, converted cm -> m. */
    public static final float UE_DEFAULT_PROBE_RADIUS_METERS = 0.12f;
    public static final int MAXIMUM_STEPS = 128;
    public static final int CONTACT_REFINEMENT_STEPS = 6;

    public interface SceneQuery {
        boolean blocked(float centerX, float centerY, float centerZ, float radiusMeters);
    }

    public static final SceneQuery NONE = (x, y, z, radius) -> false;

    public static final class Result {
        public final float clearFraction;
        public final boolean blocked;
        public final int samples;

        private Result(float clearFraction, boolean blocked, int samples) {
            this.clearFraction = clearFraction;
            this.blocked = blocked;
            this.samples = samples;
        }
    }

    private SolumCameraCollisionSweep() {}

    public static Result sweep(
            float startX, float startY, float startZ,
            float endX, float endY, float endZ,
            float radiusMeters,
            SceneQuery query) {
        requireFinite(startX, startY, startZ, endX, endY, endZ, radiusMeters);
        if (!(radiusMeters > 0.0f) || query == null) {
            throw new IllegalArgumentException("camera_collision_query_invalid");
        }
        float dx = endX - startX;
        float dy = endY - startY;
        float dz = endZ - startZ;
        float distance = (float)Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (!(distance > 0.0001f)) return new Result(1.0f, false, 0);
        if (query.blocked(startX, startY, startZ, radiusMeters)) {
            return new Result(0.0f, true, 1);
        }
        int steps = Math.min(
            MAXIMUM_STEPS,
            Math.max(1, (int)Math.ceil(distance / radiusMeters)));
        float previousClear = 0.0f;
        int samples = 1;
        for (int step = 1; step <= steps; step++) {
            float fraction = step / (float)steps;
            samples++;
            if (!blockedAt(
                    startX, startY, startZ, dx, dy, dz,
                    fraction, radiusMeters, query)) {
                previousClear = fraction;
                continue;
            }
            float blocked = fraction;
            float clear = previousClear;
            for (int refine = 0; refine < CONTACT_REFINEMENT_STEPS; refine++) {
                float middle = (clear + blocked) * 0.5f;
                samples++;
                if (blockedAt(
                        startX, startY, startZ, dx, dy, dz,
                        middle, radiusMeters, query)) {
                    blocked = middle;
                } else {
                    clear = middle;
                }
            }
            return new Result(clear, true, samples);
        }
        return new Result(1.0f, false, samples);
    }

    private static boolean blockedAt(
            float startX, float startY, float startZ,
            float dx, float dy, float dz,
            float fraction, float radiusMeters, SceneQuery query) {
        return query.blocked(
            startX + dx * fraction,
            startY + dy * fraction,
            startZ + dz * fraction,
            radiusMeters);
    }

    private static void requireFinite(float... values) {
        for (float value : values) {
            if (!Float.isFinite(value)) {
                throw new IllegalArgumentException("camera_collision_non_finite");
            }
        }
    }
}
