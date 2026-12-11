package com.solum.engine.vfx;

/** Reusable collision output owned by the caller; tracing performs no heap allocation. */
public final class SolumVfxSceneHit {
    public boolean hit;
    public float fraction;
    public float positionX;
    public float positionY;
    public float positionZ;
    public float normalX;
    public float normalY;
    public float normalZ;
    public String surfaceSemanticId = "UNKNOWN";
    public String matterId = "UNKNOWN";
    public SolumVfxSurfaceInteractionProfile interaction = SolumVfxSurfaceInteractionProfile.UNKNOWN;

    public void clear() {
        interaction = SolumVfxSurfaceInteractionProfile.UNKNOWN;
        hit = false;
        fraction = 1.0f;
        positionX = 0.0f;
        positionY = 0.0f;
        positionZ = 0.0f;
        normalX = 0.0f;
        normalY = 1.0f;
        normalZ = 0.0f;
        surfaceSemanticId = "UNKNOWN";
        matterId = "UNKNOWN";
    }

    public void set(
            float nextFraction,
            float nextPositionX,
            float nextPositionY,
            float nextPositionZ,
            float nextNormalX,
            float nextNormalY,
            float nextNormalZ) {
        hit = true;
        fraction = nextFraction;
        positionX = nextPositionX;
        positionY = nextPositionY;
        positionZ = nextPositionZ;
        normalX = nextNormalX;
        normalY = nextNormalY;
        normalZ = nextNormalZ;
    }

    public void setSemanticIds(String surfaceSemanticId, String matterId) {
        this.surfaceSemanticId = safe(surfaceSemanticId);
        this.matterId = safe(matterId);
    }

    public void setInteractionProfile(SolumVfxSurfaceInteractionProfile profile) {
        interaction = profile == null ? SolumVfxSurfaceInteractionProfile.UNKNOWN : profile;
        setSemanticIds(interaction.surfaceSemanticId, interaction.matterId);
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "UNKNOWN";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
