package com.solum.engine.runtime;

/**
 * Compile-time defaults for Full Handoff runtime work.
 *
 * <p>Experimental paths remain disabled until their device A/B gate passes. OBSERVE paths may
 * collect diagnostics, but may not change rendered output or persistent user controls.</p>
 */
public final class SolumRuntimeFeatureFlags {
    public enum State {
        DISABLED,
        OBSERVE,
        ACTIVE,
        COOLDOWN
    }

    public static final String QUALITY_STRICT_EXACT = "STRICT_EXACT";
    public static final String QUALITY_BOUNDED_PERCEPTUAL = "BOUNDED_PERCEPTUAL";

    public static final State TELEMETRY = State.OBSERVE;
    public static final State SLPK_V3_R1_STAGE = State.OBSERVE;
    public static final State PRISM_COOKED_VARIANTS = State.DISABLED;
    public static final State FLUX_UPLOAD_ARENA = State.DISABLED;
    public static final State FLUX_DEADLINE_SCHEDULER = State.DISABLED;
    public static final State FLUX_RESIDENCY = State.DISABLED;
    public static final State FLUX_POSE_SHARING = State.DISABLED;
    public static final State FLUX_HIDDEN_PARTICLES = State.DISABLED;
    public static final State FLUX_DIRTY_SHADOWS = State.DISABLED;
    public static final State ADAPTIVE_GOVERNOR = State.OBSERVE;
    public static final State GPU_MESHLET_HZB = State.DISABLED;
    public static final State GPU_INDIRECT_DRAW = State.DISABLED;
    public static final State GPU_GEOMETRY_PAGES = State.DISABLED;
    public static final State GPU_TEXTURE_PAGES = State.DISABLED;
    public static final State GPU_VISIBILITY_BUFFER = State.DISABLED;
    public static final State DRIVER_PIPELINE_CACHE = State.DISABLED;

    /**
     * OBSERVE validates/maps the exact package, while Filament still receives the pinned GLB
     * baseline. ACTIVE is intentionally unreachable until target-device A/B evidence promotes it.
     */
    public static boolean useSlpkV3R1StageAsRenderSource() {
        return SLPK_V3_R1_STAGE == State.ACTIVE;
    }

    public static boolean observeSlpkV3R1Stage() {
        return SLPK_V3_R1_STAGE == State.OBSERVE
            || SLPK_V3_R1_STAGE == State.ACTIVE;
    }

    private SolumRuntimeFeatureFlags() {
    }
}
