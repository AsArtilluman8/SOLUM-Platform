package com.solum.engine.runtime.equipment;

import java.util.List;

/** Bounded swept-blade broad/narrow query over world collision proxies. */
public final class SolumWeaponContactQuery {
    public static final class Box {
        public final String id;
        public final float minX, minY, minZ, maxX, maxY, maxZ;

        public Box(
                String id, float minX, float minY, float minZ,
                float maxX, float maxY, float maxZ) {
            if (id == null || id.isEmpty() || !(maxX > minX)
                    || !(maxY > minY) || !(maxZ > minZ)) {
                throw new IllegalArgumentException("weapon_contact_box_invalid");
            }
            this.id = id;
            this.minX = minX; this.minY = minY; this.minZ = minZ;
            this.maxX = maxX; this.maxY = maxY; this.maxZ = maxZ;
        }
    }

    public static final class Hit {
        public final boolean hit;
        public final String colliderId;
        public final float fraction;
        public final float x, y, z;
        public final SolumWeaponDescriptor.ContactResponse response;

        private Hit(
                boolean hit, String colliderId, float fraction,
                float x, float y, float z,
                SolumWeaponDescriptor.ContactResponse response) {
            this.hit = hit; this.colliderId = colliderId; this.fraction = fraction;
            this.x = x; this.y = y; this.z = z; this.response = response;
        }
    }

    public Hit sweep(
            float[] previousBase, float[] previousTip,
            float[] currentBase, float[] currentTip,
            SolumWeaponDescriptor weapon, List<Box> boxes) {
        point(previousBase); point(previousTip); point(currentBase); point(currentTip);
        if (weapon == null || boxes == null) {
            throw new IllegalArgumentException("weapon_contact_input_missing");
        }
        float best = Float.POSITIVE_INFINITY;
        Box bestBox = null;
        float[] bestStart = null;
        float[] bestEnd = null;
        for (Box box : boxes) {
            for (int segment = 0; segment < 4; segment++) {
                float[] start = segment == 0 ? previousBase
                    : segment == 1 ? previousTip
                    : segment == 2 ? previousBase : currentBase;
                float[] end = segment == 0 ? currentBase
                    : segment == 1 ? currentTip
                    : segment == 2 ? previousTip : currentTip;
                float fraction = segmentBox(
                    start, end, box, weapon.hitRadiusMeters);
                if (fraction < best) {
                    best = fraction; bestBox = box;
                    bestStart = start; bestEnd = end;
                }
            }
        }
        if (bestBox == null) {
            return new Hit(false, "none", Float.NaN, 0, 0, 0, weapon.contactResponse);
        }
        return new Hit(true, bestBox.id, best,
            lerp(bestStart[0], bestEnd[0], best),
            lerp(bestStart[1], bestEnd[1], best),
            lerp(bestStart[2], bestEnd[2], best), weapon.contactResponse);
    }

    private static float segmentBox(float[] a, float[] b, Box box, float radius) {
        float enter = 0.0f;
        float exit = 1.0f;
        for (int axis = 0; axis < 3; axis++) {
            float minimum = (axis == 0 ? box.minX : axis == 1 ? box.minY : box.minZ)
                - radius;
            float maximum = (axis == 0 ? box.maxX : axis == 1 ? box.maxY : box.maxZ)
                + radius;
            float delta = b[axis] - a[axis];
            if (Math.abs(delta) < 1.0e-7f) {
                if (a[axis] < minimum || a[axis] > maximum) {
                    return Float.POSITIVE_INFINITY;
                }
                continue;
            }
            float first = (minimum - a[axis]) / delta;
            float second = (maximum - a[axis]) / delta;
            if (first > second) { float swap = first; first = second; second = swap; }
            enter = Math.max(enter, first);
            exit = Math.min(exit, second);
            if (enter > exit) return Float.POSITIVE_INFINITY;
        }
        return enter >= 0.0f && enter <= 1.0f ? enter : Float.POSITIVE_INFINITY;
    }

    private static void point(float[] value) {
        if (value == null || value.length != 3) {
            throw new IllegalArgumentException("weapon_contact_point_invalid");
        }
        for (float component : value) {
            if (!Float.isFinite(component)) {
                throw new IllegalArgumentException("weapon_contact_point_non_finite");
            }
        }
    }

    private static float lerp(float a, float b, float t) { return a + (b - a) * t; }
}
