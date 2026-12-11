package com.solum.engine.runtime.locomotion;

/** Immutable world-space AABB and semantic identity for one traversal fixture. */
public final class SolumTraversalObstacle {
    public static final float SUPPORT_CONTACT_TOLERANCE_METERS = 0.12f;

    public static final class RayHit {
        public final float entryDistance;
        public final float entryX;
        public final float entryZ;
        public final float normalX;
        public final float normalZ;
        public final float centerDistance;
        public final float centerX;
        public final float centerZ;

        private RayHit(
                float entryDistance, float entryX, float entryZ,
                float normalX, float normalZ,
                float centerDistance, float centerX, float centerZ) {
            this.entryDistance = entryDistance;
            this.entryX = entryX;
            this.entryZ = entryZ;
            this.normalX = normalX;
            this.normalZ = normalZ;
            this.centerDistance = centerDistance;
            this.centerX = centerX;
            this.centerZ = centerZ;
        }
    }

    public final String nodeName;
    public final String family;
    public final boolean targetAtEntryFace;
    public final float minX;
    public final float minY;
    public final float minZ;
    public final float maxX;
    public final float maxY;
    public final float maxZ;

    public SolumTraversalObstacle(
            String nodeName,
            String family,
            boolean targetAtEntryFace,
            float minX, float minY, float minZ,
            float maxX, float maxY, float maxZ) {
        if (nodeName == null || nodeName.isEmpty() || family == null || family.isEmpty()
                || !(maxX > minX) || !(maxY > minY) || !(maxZ > minZ)) {
            throw new IllegalArgumentException("traversal_obstacle_invalid");
        }
        this.nodeName = nodeName;
        this.family = family;
        this.targetAtEntryFace = targetAtEntryFace;
        this.minX = minX;
        this.minY = minY;
        this.minZ = minZ;
        this.maxX = maxX;
        this.maxY = maxY;
        this.maxZ = maxZ;
    }

    public RayHit rayCenterHit(float originX, float originZ, float directionX, float directionZ) {
        float enter = 0.0f;
        float exit = Float.POSITIVE_INFINITY;
        float entryNormalX = 0.0f;
        float entryNormalZ = 0.0f;
        float epsilon = Math.ulp(1.0f);
        if (Math.abs(directionX) <= epsilon) {
            if (originX < minX || originX > maxX) return null;
        } else {
            float first = (minX - originX) / directionX;
            float second = (maxX - originX) / directionX;
            float near = Math.min(first, second);
            if (near > enter) {
                enter = near;
                entryNormalX = directionX > 0.0f ? -1.0f : 1.0f;
                entryNormalZ = 0.0f;
            }
            exit = Math.min(exit, Math.max(first, second));
        }
        if (Math.abs(directionZ) <= epsilon) {
            if (originZ < minZ || originZ > maxZ) return null;
        } else {
            float first = (minZ - originZ) / directionZ;
            float second = (maxZ - originZ) / directionZ;
            float near = Math.min(first, second);
            if (near > enter) {
                enter = near;
                entryNormalX = 0.0f;
                entryNormalZ = directionZ > 0.0f ? -1.0f : 1.0f;
            }
            exit = Math.min(exit, Math.max(first, second));
        }
        if (exit < enter || exit < 0.0f
                || (entryNormalX == 0.0f && entryNormalZ == 0.0f)) return null;
        float centerDistance = targetAtEntryFace
            ? Math.max(0.0f, enter)
            : (Math.max(0.0f, enter) + exit) * 0.5f;
        return new RayHit(
            enter,
            originX + directionX * enter,
            originZ + directionZ * enter,
            entryNormalX,
            entryNormalZ,
            centerDistance,
            originX + directionX * centerDistance,
            originZ + directionZ * centerDistance);
    }

    public boolean overlapsHorizontal(float x, float z, float radius) {
        return x > minX - radius && x < maxX + radius
            && z > minZ - radius && z < maxZ + radius;
    }

    public float resolveSideX(
            float previousX,
            float candidateX,
            float fixedZ,
            float radius,
            float capsuleBottom,
            float capsuleTop) {
        if (!blocksSide(previousX, fixedZ, radius, capsuleBottom, capsuleTop)
                || fixedZ <= minZ - radius || fixedZ >= maxZ + radius) {
            return candidateX;
        }
        return resolveExpandedAxis(
            previousX, candidateX, minX - radius, maxX + radius);
    }

    public float resolveSideZ(
            float previousZ,
            float candidateZ,
            float fixedX,
            float radius,
            float capsuleBottom,
            float capsuleTop) {
        if (!blocksSide(fixedX, previousZ, radius, capsuleBottom, capsuleTop)
                || fixedX <= minX - radius || fixedX >= maxX + radius) {
            return candidateZ;
        }
        return resolveExpandedAxis(
            previousZ, candidateZ, minZ - radius, maxZ + radius);
    }

    public boolean supports(float x, float z, float capsuleBottom) {
        return x >= minX && x <= maxX && z >= minZ && z <= maxZ
            && capsuleBottom >= maxY - SUPPORT_CONTACT_TOLERANCE_METERS;
    }

    /** Same physical floor-contact tolerance used by traversal platform support. */
    public static boolean hasFloorContact(float capsuleBottom, float floorHeight) {
        if (!Float.isFinite(capsuleBottom) || !Float.isFinite(floorHeight)) return false;
        return Math.abs(capsuleBottom - floorHeight)
            <= SUPPORT_CONTACT_TOLERANCE_METERS;
    }

    private boolean blocksSide(
            float x,
            float z,
            float radius,
            float capsuleBottom,
            float capsuleTop) {
        // A walkable top is floor support, not a simultaneous side penetration. The same
        // 12 cm contact tolerance is already the authoritative support classification.
        if (supports(x, z, capsuleBottom)) return false;
        return capsuleBottom < maxY && capsuleTop > minY;
    }

    private static float resolveExpandedAxis(
            float previous,
            float candidate,
            float minimum,
            float maximum) {
        if (previous <= minimum) {
            return candidate <= minimum ? candidate : minimum;
        }
        if (previous >= maximum) {
            return candidate >= maximum ? candidate : maximum;
        }

        // Traversal root motion can legitimately finish within the radius-expanded AABB.
        // Never teleport it, but permit only movement that reduces that penetration. Motion
        // toward the obstacle centre remains blocked until the capsule has left the volume.
        if (candidate <= minimum || candidate >= maximum) return candidate;
        float center = (minimum + maximum) * 0.5f;
        if (previous <= center && candidate < previous) return candidate;
        if (previous >= center && candidate > previous) return candidate;
        return previous;
    }
}
