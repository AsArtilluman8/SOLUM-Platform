package com.solum.engine.runtime.water;

/** Pure reducer for a frozen-state Water-visible/Water-hidden device A/B. */
public final class SolumWaterReadabilityProbe {
    public enum Cause {
        WATER_PRESENTATION,
        CHARACTER_POSE_OR_LIGHTING,
        READABLE_NO_BLACKOUT,
        INVALID_CAPTURE
    }

    public static final class Sample {
        public final boolean waterVisible;
        public final long frozenStateSignature;
        public final float quinnLuminance;
        public final float quinnDepth;

        public Sample(
                boolean waterVisible, long frozenStateSignature,
                float quinnLuminance, float quinnDepth) {
            this.waterVisible = waterVisible;
            this.frozenStateSignature = frozenStateSignature;
            this.quinnLuminance = quinnLuminance;
            this.quinnDepth = quinnDepth;
        }
    }

    private SolumWaterReadabilityProbe() {}

    public static Cause compare(Sample visible, Sample hidden) {
        if (!valid(visible) || !valid(hidden) || !visible.waterVisible
                || hidden.waterVisible
                || visible.frozenStateSignature != hidden.frozenStateSignature) {
            return Cause.INVALID_CAPTURE;
        }
        if (hidden.quinnLuminance >= 0.08f
                && hidden.quinnLuminance - visible.quinnLuminance >= 0.05f
                && hidden.quinnLuminance >= visible.quinnLuminance * 1.35f) {
            return Cause.WATER_PRESENTATION;
        }
        if (hidden.quinnLuminance < 0.08f) {
            return Cause.CHARACTER_POSE_OR_LIGHTING;
        }
        return Cause.READABLE_NO_BLACKOUT;
    }

    /** BLEND must retain at least 52% of the already-lit character signal. */
    public static float retainedCharacterSignal(float waterOpacity) {
        if (!Float.isFinite(waterOpacity) || waterOpacity < 0.0f || waterOpacity > 1.0f) {
            throw new IllegalArgumentException("water_opacity_invalid");
        }
        return 1.0f - waterOpacity;
    }

    private static boolean valid(Sample sample) {
        return sample != null && Float.isFinite(sample.quinnLuminance)
            && Float.isFinite(sample.quinnDepth)
            && sample.quinnLuminance >= 0.0f && sample.quinnLuminance <= 1.0f
            && sample.quinnDepth >= 0.0f;
    }
}
