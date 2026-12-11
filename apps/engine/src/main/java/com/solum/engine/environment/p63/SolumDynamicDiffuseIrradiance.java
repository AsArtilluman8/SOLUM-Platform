package com.solum.engine.environment.p63;

/** Builds bounded revision-driven diffuse irradiance from the current resolved sky. */
public final class SolumDynamicDiffuseIrradiance {
    public static final int BANDS = 1;
    public static final int DREAM_BANDS = 2;
    public static final int DREAM_PARAMETER_COUNT = 17;
    public static final float MINIMUM_MEANINGFUL_PROFILE_DELTA = 0.08f;

    /** Bounded artistic adaptations; they never replace the current world light or final color. */
    public enum DreamProfile {
        DAY(1.16f, 0.38f, 1.14f, 0.84f, 1.18f,
            1.04f, 1.01f, 0.96f, 0.96f, 1.02f, 1.08f, 1.06f, 1.00f, 0.92f),
        CLOUDY(1.10f, 0.50f, 0.92f, 0.86f, 1.18f,
            1.01f, 1.00f, 0.98f, 0.98f, 1.01f, 1.04f, 1.03f, 1.00f, 0.96f),
        GOLDEN_HOUR(1.12f, 0.44f, 1.18f, 0.80f, 1.24f,
            1.15f, 0.95f, 0.78f, 0.90f, 0.98f, 1.12f, 1.14f, 0.96f, 0.78f);

        public final float skyResponse;
        public final float groundBounce;
        public final float sunResponse;
        public final float fogDensityScale;
        public final float fogDistanceScale;
        public final float sunTintR;
        public final float sunTintG;
        public final float sunTintB;
        public final float skyTintR;
        public final float skyTintG;
        public final float skyTintB;
        public final float groundTintR;
        public final float groundTintG;
        public final float groundTintB;

        DreamProfile(float skyResponse, float groundBounce, float sunResponse,
                float fogDensityScale, float fogDistanceScale,
                float sunTintR, float sunTintG, float sunTintB,
                float skyTintR, float skyTintG, float skyTintB,
                float groundTintR, float groundTintG, float groundTintB) {
            this.skyResponse = skyResponse;
            this.groundBounce = groundBounce;
            this.sunResponse = sunResponse;
            this.fogDensityScale = fogDensityScale;
            this.fogDistanceScale = fogDistanceScale;
            this.sunTintR = sunTintR;
            this.sunTintG = sunTintG;
            this.sunTintB = sunTintB;
            this.skyTintR = skyTintR;
            this.skyTintG = skyTintG;
            this.skyTintB = skyTintB;
            this.groundTintR = groundTintR;
            this.groundTintG = groundTintG;
            this.groundTintB = groundTintB;
        }
    }

    private SolumDynamicDiffuseIrradiance() { }

    public static float[] from(SolumEnvironmentState state) {
        float[] result = new float[BANDS * 3];
        writeFrom(state, result);
        return result;
    }

    /** Writes the shared diffuse color without allocating in the render-state update loop. */
    public static void writeFrom(SolumEnvironmentState state, float[] result) {
        if (state == null) throw new IllegalArgumentException("environment_state_missing");
        if (result == null || result.length < BANDS * 3) {
            throw new IllegalArgumentException("diffuse_irradiance_output_missing");
        }
        float[] sky = state.atmosphere.skyColor;
        float[] horizon = state.atmosphere.horizonColor;
        result[0] = finiteUnit((sky[0] + horizon[0]) * 0.5f);
        result[1] = finiteUnit((sky[1] + horizon[1]) * 0.5f);
        result[2] = finiteUnit((sky[2] + horizon[2]) * 0.5f);
    }

    /**
     * Dream Reality V1 presence adapter: a two-band sky / ground-bounce split.
     *
     * <p>UDS 9.4 selected fixture authority remains Capture Based + Real Time Capture. This is
     * explicitly a SOURCE_SEMANTIC_SOLUM_PRESENCE_ADAPTER, not extracted UDS coefficients. The
     * coefficient order is the exact public Filament 1.71.4 irradiance contract: average at index
     * 0 and world-up linear response at index 1 (the shader evaluates sh[1] * normal.y).</p>
     */
    public static void writeDreamRealityFrom(SolumEnvironmentState state, float[] result) {
        writeDreamRealityFrom(state, selectDreamProfile(state), result);
    }

    public static void writeDreamRealityFrom(SolumEnvironmentState state,
            DreamProfile profile, float[] result) {
        if (state == null) throw new IllegalArgumentException("environment_state_missing");
        if (result == null || result.length < DREAM_BANDS * DREAM_BANDS * 3) {
            throw new IllegalArgumentException("dream_diffuse_irradiance_output_missing");
        }
        float[] sky = state.atmosphere.skyColor;
        float[] horizon = state.atmosphere.horizonColor;
        DreamProfile safeProfile = profile == null ? DreamProfile.DAY : profile;
        for (int channel = 0; channel < 3; channel++) {
            float skyTint = channel == 0 ? safeProfile.skyTintR
                : channel == 1 ? safeProfile.skyTintG : safeProfile.skyTintB;
            float groundTint = channel == 0 ? safeProfile.groundTintR
                : channel == 1 ? safeProfile.groundTintG : safeProfile.groundTintB;
            float upper = finiteUnit(
                sky[channel] * safeProfile.skyResponse * skyTint);
            float lower = finiteUnit(
                horizon[channel] * safeProfile.groundBounce * groundTint);
            result[channel] = (upper + lower) * 0.5f;
            result[3 + channel] = (upper - lower) * 0.5f;
            result[6 + channel] = 0.0f;
            result[9 + channel] = 0.0f;
        }
    }

    public static DreamProfile selectDreamProfile(SolumEnvironmentState state) {
        if (state == null) return DreamProfile.DAY;
        if (state.clouds.coverage >= 0.62f || state.clouds.density >= 0.68f) {
            return DreamProfile.CLOUDY;
        }
        if (state.lighting.sunAboveHorizon
                && Math.abs(state.lighting.sunElevationDegrees) <= 16.0f) {
            return DreamProfile.GOLDEN_HOUR;
        }
        return DreamProfile.DAY;
    }

    /** Exact vector consumed by the adapter and exported as actual owner truth. */
    public static void writeAppliedParameterVector(
            SolumEnvironmentState state, boolean enabled,
            DreamProfile profile, float[] out) {
        if (state == null || out == null || out.length < DREAM_PARAMETER_COUNT) {
            throw new IllegalArgumentException("dream_parameter_vector_missing");
        }
        DreamProfile value = profile == null ? DreamProfile.DAY : profile;
        out[0] = enabled ? value.skyResponse : 1.0f;
        out[1] = enabled ? value.groundBounce : 0.0f;
        out[2] = enabled ? value.sunResponse : 1.0f;
        out[3] = enabled ? value.fogDensityScale : 1.0f;
        out[4] = enabled ? value.fogDistanceScale : 1.0f;
        out[5] = enabled ? value.sunTintR : 1.0f;
        out[6] = enabled ? value.sunTintG : 1.0f;
        out[7] = enabled ? value.sunTintB : 1.0f;
        out[8] = enabled ? value.skyTintR : 1.0f;
        out[9] = enabled ? value.skyTintG : 1.0f;
        out[10] = enabled ? value.skyTintB : 1.0f;
        out[11] = enabled ? value.groundTintR : 1.0f;
        out[12] = enabled ? value.groundTintG : 1.0f;
        out[13] = enabled ? value.groundTintB : 1.0f;
        out[14] = state.lighting.sunLux * out[2];
        out[15] = state.fog.density * out[3];
        out[16] = state.fog.distance * out[4];
    }

    public static void writeDreamSunColor(
            float[] source, DreamProfile profile, float[] out) {
        if (source == null || source.length < 3 || out == null || out.length < 3) {
            throw new IllegalArgumentException("dream_sun_color_missing");
        }
        DreamProfile value = profile == null ? DreamProfile.DAY : profile;
        out[0] = finiteUnit(source[0] * value.sunTintR);
        out[1] = finiteUnit(source[1] * value.sunTintG);
        out[2] = finiteUnit(source[2] * value.sunTintB);
    }

    public static long parameterFingerprint(float[] values) {
        if (values == null || values.length < DREAM_PARAMETER_COUNT) {
            throw new IllegalArgumentException("dream_parameter_fingerprint_shape_invalid");
        }
        long hash = 0xcbf29ce484222325L;
        for (int index = 0; index < DREAM_PARAMETER_COUNT; index++) {
            hash ^= Float.floatToIntBits(values[index]);
            hash *= 0x100000001b3L;
        }
        return hash;
    }

    public static int bandsFor(float[] irradiance) {
        if (irradiance == null) return 0;
        if (irradiance.length == BANDS * BANDS * 3) return BANDS;
        if (irradiance.length == DREAM_BANDS * DREAM_BANDS * 3) return DREAM_BANDS;
        return 0;
    }

    /**
     * Stable low-frequency fingerprint for revision-driven native uploads.
     *
     * <p>The controller's accepted one-band revision intentionally hashes the hemisphere
     * average. Dream Reality additionally depends on the sky/horizon differential, so two
     * different two-band outputs may share that average. Quantizing the exact outgoing public
     * Filament coefficients prevents both that missed update and meaningless float-noise
     * rebuilds. This is an invalidation key, never a visual-quality reduction.</p>
     */
    public static long quantizedFingerprint(float[] irradiance) {
        if (bandsFor(irradiance) == 0) {
            throw new IllegalArgumentException("diffuse_irradiance_fingerprint_shape_invalid");
        }
        long hash = 0xcbf29ce484222325L;
        for (float value : irradiance) {
            int quantized = Math.round((finiteSignedUnit(value) + 1.0f) * 4095.0f);
            hash ^= quantized;
            hash *= 0x100000001b3L;
        }
        return hash;
    }

    private static float finiteUnit(float value) {
        return Float.isFinite(value) ? clamp(value, 0.0f, 1.0f) : 0.0f;
    }

    private static float finiteSignedUnit(float value) {
        return Float.isFinite(value) ? clamp(value, -1.0f, 1.0f) : 0.0f;
    }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }
}
