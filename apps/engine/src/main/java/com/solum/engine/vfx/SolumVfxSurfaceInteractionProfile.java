package com.solum.engine.vfx;

/** Read-only response hints supplied by authoritative surface owners, never physics truth. */
public final class SolumVfxSurfaceInteractionProfile {
    public enum Phase { UNKNOWN, SOLID, LIQUID, GAS }
    public static final SolumVfxSurfaceInteractionProfile UNKNOWN =
        new SolumVfxSurfaceInteractionProfile("UNKNOWN", "UNKNOWN", 0, Phase.UNKNOWN,
            0.12f, 0.55f, 0, 0, 0, 0);
    public final String surfaceSemanticId, matterId;
    public final long revision;
    public final Phase phase;
    public final float frictionHint, restitutionHint, wetnessHint, hardnessHint;
    public final float thermalHint, flammabilityHint;

    public SolumVfxSurfaceInteractionProfile(String surface, String matter, long revision,
            Phase phase, float friction, float restitution, float wetness, float hardness,
            float thermal, float flammability) {
        this.surfaceSemanticId = id(surface); this.matterId = id(matter);
        this.revision = Math.max(0, revision);
        this.phase = phase == null ? Phase.UNKNOWN : phase;
        frictionHint = unit(friction); restitutionHint = unit(restitution);
        wetnessHint = unit(wetness); hardnessHint = unit(hardness);
        thermalHint = Float.isFinite(thermal) ? thermal : 0;
        flammabilityHint = unit(flammability);
    }
    private static float unit(float value) {
        return Float.isFinite(value) ? Math.max(0, Math.min(1, value)) : 0;
    }
    private static String id(String value) {
        return value == null ? "UNKNOWN" : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
