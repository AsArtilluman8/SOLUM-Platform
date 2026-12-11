package com.solum.engine.vfx;

/** Allocation-bounded runtime request created from one canonical compiled recipe. */
public final class SolumVfxHeroRequest {
    public final SolumVfxCompiledRecipe recipe;
    public final boolean active;
    public final long eventRevision;
    public final String attachmentId;
    public final float originX;
    public final float originY;
    public final float originZ;
    public final float directionX;
    public final float directionY;
    public final float directionZ;
    public final SolumVfxImpactEvent impact;
    /** Authoritative event time when available; zero means only the cosmetic age is known. */
    public final long eventTimestampNanos;
    /** Current owner transforms for attachment-relative spaces. Never inferred by the presenter. */
    public final SolumVfxSpaceBindings spaceBindings;
    /** Optional source-typed constant-speed actor transport; zero preserves the normal path. */
    public final float actorSpeedMetersPerSecond;
    /** Optional actor lifecycle: stop new births, then remove the actor and residual particles. */
    public final float actorEmissionStopSeconds;
    public final float actorDestroySeconds;

    public SolumVfxHeroRequest(
            SolumVfxCompiledRecipe recipe, boolean active, long eventRevision,
            String attachmentId, float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxImpactEvent impact) {
        this(recipe, active, eventRevision, attachmentId, originX, originY, originZ,
            directionX, directionY, directionZ, impact,
            impact == null ? 0L : impact.timestampNanos, null);
    }

    public SolumVfxHeroRequest(
            SolumVfxCompiledRecipe recipe, boolean active, long eventRevision,
            String attachmentId, float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxImpactEvent impact, long eventTimestampNanos,
            SolumVfxSpaceBindings spaceBindings) {
        this(recipe, active, eventRevision, attachmentId, originX, originY, originZ,
            directionX, directionY, directionZ, impact, eventTimestampNanos,
            spaceBindings, 0.0f);
    }

    public SolumVfxHeroRequest(
            SolumVfxCompiledRecipe recipe, boolean active, long eventRevision,
            String attachmentId, float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxImpactEvent impact, long eventTimestampNanos,
            SolumVfxSpaceBindings spaceBindings, float actorSpeedMetersPerSecond) {
        this(recipe, active, eventRevision, attachmentId, originX, originY, originZ,
            directionX, directionY, directionZ, impact, eventTimestampNanos,
            spaceBindings, actorSpeedMetersPerSecond,
            Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY);
    }

    public SolumVfxHeroRequest(
            SolumVfxCompiledRecipe recipe, boolean active, long eventRevision,
            String attachmentId, float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxImpactEvent impact, long eventTimestampNanos,
            SolumVfxSpaceBindings spaceBindings, float actorSpeedMetersPerSecond,
            float actorEmissionStopSeconds, float actorDestroySeconds) {
        if (!Float.isFinite(actorSpeedMetersPerSecond)
                || actorSpeedMetersPerSecond < 0.0f
                || actorSpeedMetersPerSecond > 100.0f) {
            throw new IllegalArgumentException("vfx_actor_speed_out_of_range");
        }
        if (!(Float.isInfinite(actorEmissionStopSeconds)
                && actorEmissionStopSeconds > 0.0f
                && Float.isInfinite(actorDestroySeconds) && actorDestroySeconds > 0.0f)
                && (!Float.isFinite(actorEmissionStopSeconds)
                    || !Float.isFinite(actorDestroySeconds)
                    || actorEmissionStopSeconds <= 0.0f
                    || actorDestroySeconds <= actorEmissionStopSeconds
                    || actorDestroySeconds > 60.0f)) {
            throw new IllegalArgumentException("vfx_actor_lifecycle_out_of_range");
        }
        this.recipe = recipe;
        this.active = active;
        this.eventRevision = Math.max(0L, eventRevision);
        this.attachmentId = attachmentId == null ? "UNKNOWN" : attachmentId;
        this.originX = finite(originX); this.originY = finite(originY); this.originZ = finite(originZ);
        float length = (float)Math.sqrt(
            directionX * directionX + directionY * directionY + directionZ * directionZ);
        this.directionX = length > 1.0e-5f ? directionX / length : 0.0f;
        this.directionY = length > 1.0e-5f ? directionY / length : 0.0f;
        this.directionZ = length > 1.0e-5f ? directionZ / length : -1.0f;
        this.impact = impact;
        this.eventTimestampNanos = Math.max(0L, eventTimestampNanos);
        this.spaceBindings = spaceBindings == null
            ? SolumVfxSpaceBindings.legacy(this.attachmentId, this.eventRevision,
                this.originX, this.originY, this.originZ)
            : spaceBindings;
        this.actorSpeedMetersPerSecond = actorSpeedMetersPerSecond;
        this.actorEmissionStopSeconds = actorEmissionStopSeconds;
        this.actorDestroySeconds = actorDestroySeconds;
    }

    public boolean isOff() { return !active || recipe == null; }

    /** WORLD is the immutable event-birth origin, never an alias of an attachment pose. */
    public SolumVfxSpacePose worldStartPose() {
        return SolumVfxSpacePose.identity(
            "world_event_" + attachmentId, eventRevision, originX, originY, originZ);
    }

    private static float finite(float value) { return Float.isFinite(value) ? value : 0.0f; }
}
