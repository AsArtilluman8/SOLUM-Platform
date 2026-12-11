package com.solum.engine.vfx;

/** Typed surface impact truth passed to VFX; final RGB is never used as semantic input. */
public final class SolumVfxImpactEvent {
    public enum Authority { GAMEPLAY, EDITOR_PREVIEW }

    public final float positionX;
    public final float positionY;
    public final float positionZ;
    public final float normalX;
    public final float normalY;
    public final float normalZ;
    public final float directionX;
    public final float directionY;
    public final float directionZ;
    public final float relativeVelocityX;
    public final float relativeVelocityY;
    public final float relativeVelocityZ;
    public final float energy;
    public final String sourceId;
    public final String targetId;
    public final SolumVfxRecipe.SurfaceSemantic surface;
    public final String surfaceSemanticId;
    public final String matterId;
    public final long timestampNanos;
    public final long revision;
    public final Authority authority;

    public SolumVfxImpactEvent(
            float px, float py, float pz,
            float nx, float ny, float nz,
            float dx, float dy, float dz,
            float energy, String sourceId,
            SolumVfxRecipe.SurfaceSemantic surface,
            long timestampNanos, long revision) {
        this(px, py, pz, nx, ny, nz, dx, dy, dz,
            dx, dy, dz, energy, sourceId, "UNKNOWN", surface,
            surface == null ? "UNKNOWN" : surface.name(), "UNKNOWN",
            timestampNanos, revision, Authority.GAMEPLAY);
    }

    public SolumVfxImpactEvent(
            float px, float py, float pz,
            float nx, float ny, float nz,
            float dx, float dy, float dz,
            float relativeVelocityX, float relativeVelocityY, float relativeVelocityZ,
            float energy, String sourceId, String targetId,
            SolumVfxRecipe.SurfaceSemantic surface, String surfaceSemanticId,
            String matterId, long timestampNanos, long revision) {
        this(px, py, pz, nx, ny, nz, dx, dy, dz,
            relativeVelocityX, relativeVelocityY, relativeVelocityZ,
            energy, sourceId, targetId, surface, surfaceSemanticId, matterId,
            timestampNanos, revision, Authority.GAMEPLAY);
    }

    public SolumVfxImpactEvent(
            float px, float py, float pz,
            float nx, float ny, float nz,
            float dx, float dy, float dz,
            float relativeVelocityX, float relativeVelocityY, float relativeVelocityZ,
            float energy, String sourceId, String targetId,
            SolumVfxRecipe.SurfaceSemantic surface, String surfaceSemanticId,
            String matterId, long timestampNanos, long revision, Authority authority) {
        positionX = finite(px); positionY = finite(py); positionZ = finite(pz);
        float normalLength = length(nx, ny, nz);
        normalX = normalLength > 1.0e-5f ? nx / normalLength : 0.0f;
        normalY = normalLength > 1.0e-5f ? ny / normalLength : 1.0f;
        normalZ = normalLength > 1.0e-5f ? nz / normalLength : 0.0f;
        float directionLength = length(dx, dy, dz);
        directionX = directionLength > 1.0e-5f ? dx / directionLength : 0.0f;
        directionY = directionLength > 1.0e-5f ? dy / directionLength : 0.0f;
        directionZ = directionLength > 1.0e-5f ? dz / directionLength : -1.0f;
        this.relativeVelocityX = finite(relativeVelocityX);
        this.relativeVelocityY = finite(relativeVelocityY);
        this.relativeVelocityZ = finite(relativeVelocityZ);
        this.energy = Float.isFinite(energy) ? Math.max(0.0f, energy) : 0.0f;
        this.sourceId = sourceId == null ? "UNKNOWN" : sourceId;
        this.targetId = targetId == null ? "UNKNOWN" : targetId;
        this.surface = surface == null ? SolumVfxRecipe.SurfaceSemantic.UNKNOWN : surface;
        this.surfaceSemanticId = surfaceSemanticId == null
            ? this.surface.name() : surfaceSemanticId;
        this.matterId = matterId == null ? "UNKNOWN" : matterId;
        this.timestampNanos = Math.max(0L, timestampNanos);
        this.revision = Math.max(0L, revision);
        this.authority = authority == null ? Authority.GAMEPLAY : authority;
    }

    private static float finite(float value) { return Float.isFinite(value) ? value : 0.0f; }
    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }
}
