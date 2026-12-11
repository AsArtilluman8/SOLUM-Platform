package com.solum.engine.runtime.renderexperiments;

import java.util.Locale;

/** Session-only V1/V2/V3 runtime modes. No mode silently changes the saved quality profile. */
public enum RenderOptimizationMode {
    BASELINE_CURRENT(0, "Baseline Current"),
    OBSERVE_ONLY(1, "Observe Only"),
    V1_CACHE_ONLY(2, "V1"),
    V2_RECON_ONLY(3, "V2"),
    V3_SURFACE_ONLY(4, "V3"),
    V1_V2_RAW(9, "V1 + V2"),
    V1_V3_RAW(10, "V1 + V3"),
    V2_V3_RAW(11, "V2 + V3"),
    V1_V2_V3_RAW(12, "V1 + V2 + V3"),
    HYBRID_BALANCED(5, "Hybrid Balanced"),
    HYBRID_STRETCH(6, "Hybrid Stretch"),
    SINGLE_TAAU_ONLY(8, "Single TAAU · fixed 0.95"),
    FULL_TRUTH_ROLLBACK(7, "Full Truth / Rollback");

    public final int id;
    public final String label;

    RenderOptimizationMode(int id, String label) {
        this.id = id;
        this.label = label;
    }

    public RenderOptimizationMode next() {
        RenderOptimizationMode[] modes = values();
        return modes[(ordinal() + 1) % modes.length];
    }

    public boolean isOutputNeutralByContract() {
        return this == BASELINE_CURRENT
            || this == OBSERVE_ONLY
            || this == FULL_TRUTH_ROLLBACK;
    }

    /** The eight explicit manual/matrix states. These are raw combinations, not a Governor. */
    public boolean isRenderTestMode() {
        return this == BASELINE_CURRENT
            || this == V1_CACHE_ONLY
            || this == V2_RECON_ONLY
            || this == V3_SURFACE_ONLY
            || this == V1_V2_RAW
            || this == V1_V3_RAW
            || this == V2_V3_RAW
            || this == V1_V2_V3_RAW;
    }

    public boolean usesV1() {
        return this == V1_CACHE_ONLY || this == V1_V2_RAW
            || this == V1_V3_RAW || this == V1_V2_V3_RAW;
    }

    public boolean usesV2() {
        return this == V2_RECON_ONLY || this == V1_V2_RAW
            || this == V2_V3_RAW || this == V1_V2_V3_RAW;
    }

    public boolean usesV3() {
        return this == V3_SURFACE_ONLY || this == V1_V3_RAW
            || this == V2_V3_RAW || this == V1_V2_V3_RAW;
    }

    public RenderOptimizationMode nextRenderTestMode() {
        switch (this) {
            case BASELINE_CURRENT: return V1_CACHE_ONLY;
            case V1_CACHE_ONLY: return V2_RECON_ONLY;
            case V2_RECON_ONLY: return V3_SURFACE_ONLY;
            case V3_SURFACE_ONLY: return V1_V2_RAW;
            case V1_V2_RAW: return V1_V3_RAW;
            case V1_V3_RAW: return V2_V3_RAW;
            case V2_V3_RAW: return V1_V2_V3_RAW;
            default: return BASELINE_CURRENT;
        }
    }

    public static RenderOptimizationMode fromId(int id) {
        for (RenderOptimizationMode mode : values()) {
            if (mode.id == id) return mode;
        }
        return BASELINE_CURRENT;
    }

    public static RenderOptimizationMode fromName(String value) {
        if (value == null) return BASELINE_CURRENT;
        try {
            return valueOf(value.trim().toUpperCase(Locale.US));
        } catch (IllegalArgumentException ignored) {
            return BASELINE_CURRENT;
        }
    }
}
