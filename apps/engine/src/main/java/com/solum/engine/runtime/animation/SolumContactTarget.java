package com.solum.engine.runtime.animation;

/** Surface-query result consumed by IK, weapon and traversal contact owners. */
public final class SolumContactTarget {
    public final String id;
    public final float x;
    public final float y;
    public final float z;
    public final float normalX;
    public final float normalY;
    public final float normalZ;
    public final float confidence;

    public SolumContactTarget(
            String id, float x, float y, float z,
            float normalX, float normalY, float normalZ,
            float confidence) {
        if (id == null || id.isEmpty()) throw new IllegalArgumentException("contact_id_missing");
        requireFinite(x, y, z, normalX, normalY, normalZ, confidence);
        float normalLength = (float)Math.sqrt(
            normalX * normalX + normalY * normalY + normalZ * normalZ);
        if (!(normalLength > 0.0001f) || confidence < 0.0f || confidence > 1.0f) {
            throw new IllegalArgumentException("contact_target_invalid");
        }
        this.id = id;
        this.x = x; this.y = y; this.z = z;
        this.normalX = normalX / normalLength;
        this.normalY = normalY / normalLength;
        this.normalZ = normalZ / normalLength;
        this.confidence = confidence;
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("contact_target_non_finite");
        }
    }
}
