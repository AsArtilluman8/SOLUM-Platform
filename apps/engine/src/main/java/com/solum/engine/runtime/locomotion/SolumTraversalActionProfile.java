package com.solum.engine.runtime.locomotion;

/** Data-owned geometry envelope for one verified traversal family. */
public final class SolumTraversalActionProfile {
    public enum LandingPolicy { GROUND_RECOVERY, PLATFORM_TOP }

    public final String id;
    public final String family;
    public final SolumTraversalQuery.Action action;
    public final float obstacleHeightMeters;
    public final float obstacleDepthMeters;
    public final float obstacleWidthMeters;
    public final float maximumApproachAngleDegrees;
    public final LandingPolicy landingPolicy;

    public SolumTraversalActionProfile(
            String id,
            String family,
            SolumTraversalQuery.Action action,
            float obstacleHeightMeters,
            float obstacleDepthMeters,
            float obstacleWidthMeters,
            float maximumApproachAngleDegrees,
            LandingPolicy landingPolicy) {
        this.id = text(id, "traversal_profile_id");
        this.family = text(family, "traversal_profile_family");
        if (action == null || action == SolumTraversalQuery.Action.NONE) {
            throw new IllegalArgumentException("traversal_profile_action_invalid");
        }
        positive(obstacleHeightMeters, "height");
        positive(obstacleDepthMeters, "depth");
        positive(obstacleWidthMeters, "width");
        if (!Float.isFinite(maximumApproachAngleDegrees)
                || maximumApproachAngleDegrees < 0.0f
                || maximumApproachAngleDegrees > 90.0f) {
            throw new IllegalArgumentException(
                "traversal_profile_approach_angle_invalid");
        }
        if (landingPolicy == null) {
            throw new IllegalArgumentException("traversal_profile_landing_missing");
        }
        this.action = action;
        this.obstacleHeightMeters = obstacleHeightMeters;
        this.obstacleDepthMeters = obstacleDepthMeters;
        this.obstacleWidthMeters = obstacleWidthMeters;
        this.maximumApproachAngleDegrees = maximumApproachAngleDegrees;
        this.landingPolicy = landingPolicy;
    }

    public boolean matches(float height, float depth, float width) {
        float minimumProjected = Math.min(obstacleDepthMeters, obstacleWidthMeters);
        float maximumProjected = (float)Math.sqrt(
            obstacleDepthMeters * obstacleDepthMeters
                + obstacleWidthMeters * obstacleWidthMeters);
        return sameSerializedFloat(height, obstacleHeightMeters)
            && withinProjectedExtent(depth, minimumProjected, maximumProjected)
            && withinProjectedExtent(width, minimumProjected, maximumProjected);
    }

    private static boolean withinProjectedExtent(
            float actual, float minimum, float maximum) {
        float tolerance = Math.max(1.0e-5f, Math.ulp(Math.max(1.0f, maximum)) * 8.0f);
        return actual >= minimum - tolerance && actual <= maximum + tolerance;
    }

    private static boolean sameSerializedFloat(float actual, float expected) {
        float magnitude = Math.max(1.0f, Math.abs(expected));
        float numericTolerance = Math.max(1.0e-5f, Math.ulp(magnitude) * 8.0f);
        return Math.abs(actual - expected) <= numericTolerance;
    }

    private static void positive(float value, String label) {
        if (!Float.isFinite(value) || value <= 0.0f) {
            throw new IllegalArgumentException("traversal_profile_" + label + "_invalid");
        }
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
