package com.solum.engine.matter;

/** Per-body construction policy; a shared profile is never mutated by an instance override. */
public final class SolumBodyMatterBinding {
    public enum MassPolicy { EXPLICIT_KG, SOLID_COLLIDER_VOLUME }
    public final SolumMatterProfile profile;
    public final MassPolicy massPolicy;
    public final double massKg;
    public final boolean instanceMassOverride;

    private SolumBodyMatterBinding(SolumMatterProfile profile, MassPolicy policy,
            double massKg, boolean override) {
        this.profile = profile; this.massPolicy = policy;
        this.massKg = massKg; this.instanceMassOverride = override;
    }

    public static SolumBodyMatterBinding explicit(SolumMatterProfile profile, double kg) {
        return new SolumBodyMatterBinding(profile, MassPolicy.EXPLICIT_KG,
            SolumMatterNative.mass(profile, kg, false, false), true);
    }

    /** Call only with collider-authoritative solid volume, never a renderable AABB. */
    public static SolumBodyMatterBinding solid(SolumMatterProfile profile,
            double volumeM3, boolean certifiedSolid) {
        return new SolumBodyMatterBinding(profile, MassPolicy.SOLID_COLLIDER_VOLUME,
            SolumMatterNative.mass(profile, volumeM3, true, certifiedSolid), false);
    }

    /** V1 requires paused/recreate boundary. No implicit momentum/energy promise. */
    public void requireEditable(boolean simulationRunning) {
        SolumMatterNative.requireReady();
        SolumMatterNative.requireEditable(simulationRunning);
    }
}
