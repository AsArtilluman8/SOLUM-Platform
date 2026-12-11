package com.solum.engine.editor;

/**
 * Screen-space hit truth for a projected three-axis editor gizmo.
 *
 * <p>The renderer owns world projection; this class only chooses the closest visible axis and
 * returns its normalized screen direction. It has no Android or renderer dependency, so the same
 * behavior can be proved on host and reused by future selectable entity owners.</p>
 */
public final class SolumEditorGizmoHitTest {
    public static final int ROTATION_RING_SEGMENTS = 64;
    public static final int ROTATION_RING_POINTS = ROTATION_RING_SEGMENTS + 1;
    public static final float ROTATION_RING_RADIUS_SCALE = 0.82f;

    public static final class Hit {
        public final int axisIndex;
        public final float directionX;
        public final float directionY;
        public final float distancePixels;

        Hit(int axisIndex, float directionX, float directionY, float distancePixels) {
            this.axisIndex = axisIndex;
            this.directionX = directionX;
            this.directionY = directionY;
            this.distancePixels = distancePixels;
        }
    }

    private SolumEditorGizmoHitTest() { }

    /** Endpoints are x0,y0,x1,y1,x2,y2 for X/Y/Z; null means no axis was hit. */
    public static Hit closest(float touchX, float touchY, float originX, float originY,
            float[] endpoints, float thresholdPixels) {
        if (!finite(touchX, touchY, originX, originY, thresholdPixels)
                || thresholdPixels <= 0.0f || endpoints == null || endpoints.length != 6) {
            return null;
        }
        Hit best = null;
        for (int axis = 0; axis < 3; axis++) {
            float endX = endpoints[axis * 2];
            float endY = endpoints[axis * 2 + 1];
            if (!finite(endX, endY)) continue;
            float vx = endX - originX;
            float vy = endY - originY;
            float length = (float)Math.sqrt(vx * vx + vy * vy);
            if (!(length >= 8.0f) || !Float.isFinite(length)) continue;
            float ux = vx / length;
            float uy = vy / length;
            float along = (touchX - originX) * ux + (touchY - originY) * uy;
            // Do not let the common origin turn every axis into the default X axis. A small
            // overshoot beyond the arrowhead remains touchable on mobile.
            float clamped = Math.max(length * 0.12f, Math.min(length * 1.12f, along));
            float nearestX = originX + ux * clamped;
            float nearestY = originY + uy * clamped;
            float dx = touchX - nearestX;
            float dy = touchY - nearestY;
            float distance = (float)Math.sqrt(dx * dx + dy * dy);
            if (distance <= thresholdPixels
                    && (best == null || distance < best.distancePixels)) {
                best = new Hit(axis, ux, uy, distance);
            }
        }
        return best;
    }

    /**
     * Chooses the closest segment from three projected rotation rings.
     *
     * <p>Each ring is a closed polyline stored as consecutive screen-space x/y pairs. The
     * returned direction is the signed tangent of the winning segment, not the projected axis.
     * This matters when a rotation axis points toward the camera: the axis projection collapses,
     * while the plane perpendicular to it (the actual rotation ring) remains fully usable.</p>
     */
    public static Hit closestRotationRing(float touchX, float touchY,
            float[] projectedRings, int pointsPerRing, float thresholdPixels) {
        if (!finite(touchX, touchY, thresholdPixels) || thresholdPixels <= 0.0f
                || pointsPerRing < 3 || pointsPerRing > 129 || projectedRings == null
                || projectedRings.length != 3 * pointsPerRing * 2) {
            return null;
        }
        Hit best = null;
        for (int axis = 0; axis < 3; axis++) {
            int base = axis * pointsPerRing * 2;
            for (int point = 0; point < pointsPerRing - 1; point++) {
                int offset = base + point * 2;
                float startX = projectedRings[offset];
                float startY = projectedRings[offset + 1];
                float endX = projectedRings[offset + 2];
                float endY = projectedRings[offset + 3];
                if (!finite(startX, startY, endX, endY)) continue;
                float vx = endX - startX;
                float vy = endY - startY;
                float lengthSquared = vx * vx + vy * vy;
                if (!(lengthSquared >= 1.0f) || !Float.isFinite(lengthSquared)) continue;
                float along = ((touchX - startX) * vx + (touchY - startY) * vy)
                    / lengthSquared;
                float clamped = Math.max(0.0f, Math.min(1.0f, along));
                float nearestX = startX + vx * clamped;
                float nearestY = startY + vy * clamped;
                float dx = touchX - nearestX;
                float dy = touchY - nearestY;
                float distance = (float)Math.sqrt(dx * dx + dy * dy);
                if (distance <= thresholdPixels
                        && (best == null || distance < best.distancePixels)) {
                    float length = (float)Math.sqrt(lengthSquared);
                    best = new Hit(axis, vx / length, vy / length, distance);
                }
            }
        }
        return best;
    }

    private static boolean finite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) return false;
        return true;
    }
}
