package com.solum.engine.vfx;

/**
 * Non-authoritative semantic request emitted by VFX to an owning world/gameplay system.
 * Creating a request never mutates gameplay, physics, health, wetness or Matter state.
 */
public final class SolumVfxWorldEffectRequest {
    public enum Type {
        NONE, FORCE_FIELD, HEAT, IGNITION_REQUEST, WETNESS_REQUEST,
        IMPULSE_FIELD, DAMAGE_VOLUME_REQUEST, SURFACE_REACTION
    }

    public final Type type;
    public final String sourceSystemId;
    public final long sourceRevision;
    public final float positionX;
    public final float positionY;
    public final float positionZ;
    public final float normalX;
    public final float normalY;
    public final float normalZ;
    public final float strength;
    public final String surfaceSemanticId;
    public final String matterId;

    public SolumVfxWorldEffectRequest(
            Type type, String sourceSystemId, long sourceRevision,
            float positionX, float positionY, float positionZ,
            float normalX, float normalY, float normalZ, float strength,
            String surfaceSemanticId, String matterId) {
        this.type = type == null ? Type.NONE : type;
        this.sourceSystemId = safe(sourceSystemId, "unknown");
        this.sourceRevision = Math.max(0L, sourceRevision);
        this.positionX = finite(positionX);
        this.positionY = finite(positionY);
        this.positionZ = finite(positionZ);
        this.normalX = finite(normalX);
        this.normalY = finite(normalY);
        this.normalZ = finite(normalZ);
        this.strength = Math.max(0.0f, finite(strength));
        this.surfaceSemanticId = safe(surfaceSemanticId, "UNKNOWN");
        this.matterId = safe(matterId, "UNKNOWN");
    }

    private static float finite(float value) { return Float.isFinite(value) ? value : 0.0f; }
    private static String safe(String value, String fallback) {
        if (value == null || value.trim().isEmpty()) return fallback;
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
