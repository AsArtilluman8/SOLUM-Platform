package com.solum.engine.runtime.locomotion;

/** Conservative reusable traversal measurement and selection owner. */
public final class SolumTraversalQuery {
    public interface FloorSampler {
        float height(float x, float z);
    }

    public enum Action { VAULT, HURDLE, MANTLE, CLIMB, NONE }

    public static final class Result {
        public final SolumTraversalObstacle obstacle;
        public final SolumTraversalObstacle.RayHit hit;
        public final Action action;
        public final float heightMeters;
        public final float structuralHeightMeters;
        public final float depthMeters;
        public final float widthMeters;
        public final float approachAngleDegrees;
        public final float landingX;
        public final float landingZ;
        public final float landingHeight;
        public final boolean topSurfaceValid;
        public final boolean landingValid;
        public final String reason;

        private Result(
                SolumTraversalObstacle obstacle,
                SolumTraversalObstacle.RayHit hit,
                Action action,
                float heightMeters,
                float structuralHeightMeters,
                float depthMeters,
                float widthMeters,
                float approachAngleDegrees,
                float landingX,
                float landingZ,
                float landingHeight,
                boolean topSurfaceValid,
                boolean landingValid,
                String reason) {
            this.obstacle = obstacle;
            this.hit = hit;
            this.action = action;
            this.heightMeters = heightMeters;
            this.structuralHeightMeters = structuralHeightMeters;
            this.depthMeters = depthMeters;
            this.widthMeters = widthMeters;
            this.approachAngleDegrees = approachAngleDegrees;
            this.landingX = landingX;
            this.landingZ = landingZ;
            this.landingHeight = landingHeight;
            this.topSurfaceValid = topSurfaceValid;
            this.landingValid = landingValid;
            this.reason = reason;
        }

        public boolean isUsable() {
            return action != Action.NONE && landingValid;
        }
    }

    public Result measure(
            SolumTraversalObstacle obstacle,
            SolumTraversalActionProfile profile,
            float originX,
            float originZ,
            float directionX,
            float directionZ,
            float capsuleBottom,
            float capsuleRadius,
            float playerSpeed,
            FloorSampler floor) {
        if (obstacle == null || profile == null || floor == null) {
            throw new IllegalArgumentException("traversal_query_input_missing");
        }
        if (!obstacle.family.equals(profile.family)) {
            return rejected(obstacle, "profile_family_mismatch");
        }
        requireFinite(originX, originZ, directionX, directionZ,
            capsuleBottom, capsuleRadius, playerSpeed);
        float directionLength = (float)Math.sqrt(
            directionX * directionX + directionZ * directionZ);
        if (!(directionLength > 0.0001f) || capsuleRadius <= 0.0f || playerSpeed < 0.0f) {
            return rejected(obstacle, "invalid_direction_or_body");
        }
        float dx = directionX / directionLength;
        float dz = directionZ / directionLength;
        SolumTraversalObstacle.RayHit hit = obstacle.rayCenterHit(
            originX, originZ, dx, dz);
        if (hit == null) return rejected(obstacle, "no_front_face");

        float ground = floor.height(originX, originZ);
        if (!Float.isFinite(ground)) return rejected(obstacle, "origin_floor_invalid");
        if (Math.abs(capsuleBottom - ground)
                > SolumTraversalObstacle.SUPPORT_CONTACT_TOLERANCE_METERS + 0.08f) {
            return rejected(obstacle, "capsule_not_on_floor");
        }
        // The action profile describes the immutable obstacle mesh/AABB. Comparing it with
        // top-minus-player-floor made the profile change while approaching the same object on
        // sloped Meadow terrain and rejected every real fixture.
        float structuralHeight = obstacle.maxY - obstacle.minY;
        float terrainClearance = obstacle.maxY - ground;
        float extentX = obstacle.maxX - obstacle.minX;
        float extentZ = obstacle.maxZ - obstacle.minZ;
        float depth = Math.abs(dx) * extentX + Math.abs(dz) * extentZ;
        float width = Math.abs(dz) * extentX + Math.abs(dx) * extentZ;
        float approachCos = clamp(
            -(dx * hit.normalX + dz * hit.normalZ), -1.0f, 1.0f);
        float approachAngle = (float)Math.toDegrees(Math.acos(approachCos));
        float landingDistance = hit.centerDistance + depth * 0.5f + capsuleRadius + 0.20f;
        float landingX = originX + dx * landingDistance;
        float landingZ = originZ + dz * landingDistance;
        float landingHeight = floor.height(landingX, landingZ);
        boolean topValid = terrainClearance > 0.0f
            && width >= capsuleRadius * 2.0f;
        boolean landingValid = Float.isFinite(landingHeight);
        boolean approachValid = approachAngle
            <= profile.maximumApproachAngleDegrees + 1.0e-4f;
        boolean structuralProfileMatch = profile.matches(
            structuralHeight, depth, width);
        Action action = structuralProfileMatch
                && topValid && approachValid
            ? profile.action : Action.NONE;
        // The old 42 degree rejection was a SOLUM-only guess and contradicted the source
        // trajectory query: a diagonal approach is valid when the swept ray actually reaches
        // the obstacle, the projected width contains the capsule and the landing is valid.
        if (!landingValid) action = Action.NONE;
        String reason = !landingValid
            ? "landing_floor_invalid_" + profile.id
            : !topValid
                ? "top_surface_invalid_" + profile.id
                : !approachValid
                    ? "approach_angle_outside_profile_" + profile.id
                    : !structuralProfileMatch
                        ? "structural_geometry_outside_exact_profile_" + profile.id
                        : "measured_exact_profile_" + profile.id;
        return new Result(obstacle, hit, action,
            terrainClearance, structuralHeight, depth, width,
            approachAngle, landingX, landingZ, landingHeight,
            topValid, landingValid, reason);
    }

    private static Result rejected(SolumTraversalObstacle obstacle, String reason) {
        return new Result(obstacle, null, Action.NONE,
            0.0f, 0.0f, 0.0f, 0.0f, 180.0f,
            0.0f, 0.0f, Float.NaN, false, false, reason);
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("traversal_query_non_finite");
        }
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
