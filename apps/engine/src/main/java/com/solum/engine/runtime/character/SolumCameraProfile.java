package com.solum.engine.runtime.character;

/** Immutable, data-owned third-person camera profile. */
public final class SolumCameraProfile {
    public final String id;
    public final float distanceMeters;
    public final float rightOffsetMeters;
    public final float upOffsetMeters;
    public final float targetHeightMeters;
    public final float minimumDistanceMeters;
    public final float maximumDistanceMeters;

    public SolumCameraProfile(
            String id,
            float distanceMeters,
            float rightOffsetMeters,
            float upOffsetMeters,
            float targetHeightMeters,
            float minimumDistanceMeters,
            float maximumDistanceMeters) {
        this.id = requireText(id, "camera_profile_id");
        requireFinite(distanceMeters, rightOffsetMeters, upOffsetMeters,
            targetHeightMeters, minimumDistanceMeters, maximumDistanceMeters);
        if (distanceMeters <= 0.0f || minimumDistanceMeters <= 0.0f
                || maximumDistanceMeters < minimumDistanceMeters
                || distanceMeters < minimumDistanceMeters
                || distanceMeters > maximumDistanceMeters) {
            throw new IllegalArgumentException("camera_profile_distance_invalid");
        }
        this.distanceMeters = distanceMeters;
        this.rightOffsetMeters = rightOffsetMeters;
        this.upOffsetMeters = upOffsetMeters;
        this.targetHeightMeters = targetHeightMeters;
        this.minimumDistanceMeters = minimumDistanceMeters;
        this.maximumDistanceMeters = maximumDistanceMeters;
    }

    public static SolumCameraProfile centeredLocomotion() {
        return new SolumCameraProfile(
            "locomotion_centered", 2.80f, 0.0f, 0.30f,
            0.18492264f, 1.20f, 6.0f);
    }

    private static String requireText(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }

    private static void requireFinite(float... values) {
        for (float value : values) {
            if (!Float.isFinite(value)) {
                throw new IllegalArgumentException("camera_profile_non_finite");
            }
        }
    }
}
