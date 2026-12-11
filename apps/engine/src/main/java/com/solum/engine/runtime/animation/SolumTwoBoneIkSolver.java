package com.solum.engine.runtime.animation;

/** Bounded analytic two-bone contact solver. It produces targets; final bone application is native. */
public final class SolumTwoBoneIkSolver {
    public enum Status { SOLVED, CLAMPED_REACH, REJECTED }

    public static final class Result {
        public final Status status;
        public final float jointX;
        public final float jointY;
        public final float jointZ;
        public final float endX;
        public final float endY;
        public final float endZ;
        public final float reachRatio;
        public final String reason;

        private Result(
                Status status,
                float jointX, float jointY, float jointZ,
                float endX, float endY, float endZ,
                float reachRatio, String reason) {
            this.status = status;
            this.jointX = jointX;
            this.jointY = jointY;
            this.jointZ = jointZ;
            this.endX = endX;
            this.endY = endY;
            this.endZ = endZ;
            this.reachRatio = reachRatio;
            this.reason = reason;
        }
    }

    public Result solve(
            float rootX, float rootY, float rootZ,
            float targetX, float targetY, float targetZ,
            float poleX, float poleY, float poleZ,
            float upperLength, float lowerLength,
            float maximumStretchRatio) {
        requireFinite(rootX, rootY, rootZ, targetX, targetY, targetZ,
            poleX, poleY, poleZ, upperLength, lowerLength, maximumStretchRatio);
        if (upperLength <= 0.0f || lowerLength <= 0.0f
                || maximumStretchRatio < 1.0f || maximumStretchRatio > 1.10f) {
            return rejected(rootX, rootY, rootZ, "invalid_limb_profile");
        }
        float tx = targetX - rootX;
        float ty = targetY - rootY;
        float tz = targetZ - rootZ;
        float rawDistance = length(tx, ty, tz);
        if (!Float.isFinite(rawDistance))
            return rejected(rootX, rootY, rootZ, "derived_distance_non_finite");
        if (!(rawDistance > 1.0e-5f)) {
            return rejected(rootX, rootY, rootZ, "target_at_root");
        }
        float nominalReach = upperLength + lowerLength;
        float maximumReach = nominalReach * maximumStretchRatio;
        if (!Float.isFinite(maximumReach))
            return rejected(rootX, rootY, rootZ, "derived_reach_non_finite");
        float minimumReach = Math.min(nominalReach, Math.abs(upperLength - lowerLength)
            + Math.min(1.0e-4f, nominalReach * 1.0e-4f));
        float distance = clamp(rawDistance, minimumReach, maximumReach);
        float dx = tx / rawDistance;
        float dy = ty / rawDistance;
        float dz = tz / rawDistance;

        float px = poleX - rootX;
        float py = poleY - rootY;
        float pz = poleZ - rootZ;
        float along = px * dx + py * dy + pz * dz;
        px -= dx * along;
        py -= dy * along;
        pz -= dz * along;
        float poleLength = length(px, py, pz);
        if (!Float.isFinite(poleLength))
            return rejected(rootX, rootY, rootZ, "derived_pole_non_finite");
        if (!(poleLength > 1.0e-5f)) {
            // Stable perpendicular fallback, never NaN.
            if (Math.abs(dy) < 0.90f) {
                px = -dz; py = 0.0f; pz = dx;
            } else {
                px = 0.0f; py = dz; pz = -dy;
            }
            poleLength = length(px, py, pz);
        }
        px /= poleLength;
        py /= poleLength;
        pz /= poleLength;

        // Stretch both segments uniformly before the cosine rule. Moving only the end target
        // beyond nominal reach produces an impossible triangle and unequal segment stretching.
        double stretch = Math.max(1.0, (double) distance / nominalReach);
        double upper = upperLength * stretch, lower = lowerLength * stretch;
        float projected = (float)((upper * upper - lower * lower
            + (double) distance * distance) / (2.0 * distance));
        float perpendicular = (float)Math.sqrt(Math.max(0.0, upper * upper
            - (double) projected * projected));
        float jointX = rootX + dx * projected + px * perpendicular;
        float jointY = rootY + dy * projected + py * perpendicular;
        float jointZ = rootZ + dz * projected + pz * perpendicular;
        float endDistanceScale = distance / rawDistance;
        float endX = rootX + tx * endDistanceScale;
        float endY = rootY + ty * endDistanceScale;
        float endZ = rootZ + tz * endDistanceScale;
        if (!Float.isFinite(jointX) || !Float.isFinite(jointY) || !Float.isFinite(jointZ)
                || !Float.isFinite(endX) || !Float.isFinite(endY) || !Float.isFinite(endZ))
            return rejected(rootX, rootY, rootZ, "derived_result_non_finite");
        Status status = Math.abs(distance - rawDistance) <= 1.0e-5f
            ? Status.SOLVED : Status.CLAMPED_REACH;
        return new Result(status, jointX, jointY, jointZ,
            endX, endY, endZ, rawDistance / (upperLength + lowerLength),
            status == Status.SOLVED ? "contact_solved" : "contact_reach_clamped");
    }

    private static Result rejected(float x, float y, float z, String reason) {
        return new Result(Status.REJECTED, x, y, z, x, y, z, 0.0f, reason);
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt((double)x * x + (double)y * y + (double)z * z);
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("two_bone_ik_non_finite");
        }
    }
}
