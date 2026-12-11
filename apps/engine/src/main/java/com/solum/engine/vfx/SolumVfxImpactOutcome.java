package com.solum.engine.vfx;

/** Backend execution feedback for one real collision decision; it never mutates the world. */
public final class SolumVfxImpactOutcome {
    public enum Source { NONE, CALLER_AUTHORITATIVE, SCENE_QUERY }

    public static final SolumVfxImpactOutcome NONE = new SolumVfxImpactOutcome(
        Source.NONE, null, Float.POSITIVE_INFINITY, "NONE", "NO_COLLISION_EVENT", 0, 0);

    public final Source source;
    public final SolumVfxImpactEvent impact;
    public final float hitAgeSeconds;
    public final String queryCapabilityId;
    public final String collisionStatus;
    public final int childLayersStarted;
    public final int worldEffectBindingsFired;

    public SolumVfxImpactOutcome(
            Source source, SolumVfxImpactEvent impact, float hitAgeSeconds,
            String queryCapabilityId, String collisionStatus,
            int childLayersStarted, int worldEffectBindingsFired) {
        this.source = source == null ? Source.NONE : source;
        this.impact = impact;
        this.hitAgeSeconds = Float.isFinite(hitAgeSeconds) && hitAgeSeconds >= 0.0f
            ? hitAgeSeconds : Float.POSITIVE_INFINITY;
        this.queryCapabilityId = safe(queryCapabilityId, "NONE");
        this.collisionStatus = safe(collisionStatus, "UNKNOWN");
        this.childLayersStarted = Math.max(0, childLayersStarted);
        this.worldEffectBindingsFired = Math.max(0, worldEffectBindingsFired);
    }

    public boolean hasActualImpact() { return source != Source.NONE && impact != null; }

    private static String safe(String value, String fallback) {
        if (value == null || value.trim().isEmpty()) return fallback;
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
