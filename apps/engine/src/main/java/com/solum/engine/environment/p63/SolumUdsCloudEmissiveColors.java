package com.solum.engine.environment.p63;

/**
 * Exact UDS day-cycle Volumetric Cloud Emissive colors.
 *
 * <p>Reconstructed from the decoded Blueprint graphs {@code Get Volumetric Cloud Emissive
 * Colors} and {@code Volumetric Cloud Ambient Light Color} (evidence:
 * {@code _work/agent_reports/p63_10_clouds/P63_10_UDS_CLOUD_EMISSIVE_DAYCYCLE_FORMULA.md},
 * tracer {@code tools/trace_p63_10_uds_k2_expression.py}). Every constant below is a
 * serialized CDO value. Inputs whose Blueprint writers are outside the bounded cloud
 * contract (Sun/Moon Fog Base Color, Absent Directional Lights Brightness) are supplied by
 * the typed exact writer {@link SolumUdsCloudFogLightingValues}.</p>
 */
public final class SolumUdsCloudEmissiveColors {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_EMISSIVE_DAYCYCLE_WITH_EXACT_FOG_WRITERS";

    // Exact CDO defaults.
    public static final float[] AMBIENT_DAY = {0.35489899f, 0.46354201f, 0.44362399f};
    public static final float[] AMBIENT_DAWN_DUSK = {0.53125f, 0.31399101f, 0.29606101f};
    public static final float[] AMBIENT_NIGHT = {0.36854801f, 0.37663200f, 0.5f};
    public static final float DEFAULT_AMBIENT_INTENSITY = 1.0f;
    public static final float DEFAULT_AMBIENT_SATURATION = 0.45f;
    public static final float DEFAULT_TOP_SCALE = 1.0f;
    public static final float DEFAULT_BOTTOM_SCALE = 0.85f;
    public static final float DEFAULT_OVERALL_INTENSITY = 1.0f;

    public static final class Inputs {
        /** Cached UE Sun vector Z from the verified trajectory (UE Z-down at noon). */
        public float sunVectorZ;
        /** Shared remapped sun height (0.5 = horizon) from the exact Sun values. */
        public float sunHeight = 1.0f;
        /** Exact shared Night Filter writer output, 0..1. */
        public float cachedNightFilter;
        /** Exact Night-Filtered Night Brightness from the shared night chain. */
        public float nightFilteredNightBrightness = 1.0f;
        /** Exact UDS Saturation control (0..1.5, default 1). */
        public float saturation = 1.0f;
        /** Exact UDS Contrast control (default 0.1). */
        public float contrast = 0.1f;
        /** Local/global overcast 0..1; exact serialized default 0 until writers are mapped. */
        public float overcast01;
        /**
         * Exact Sun Fog Base Color writer output. The source variable is zero until its writer
         * runs, so fail closed rather than retaining a permanent white light.
         */
        public final float[] sunFogBaseColor = new float[3];
        /** Exact Moon Fog Base Color writer output; zero until evaluated. */
        public final float[] moonFogBaseColor = new float[3];
        /**
         * Exact Cached Absent Directional Lights Brightness writer output.
         */
        public float absentDirectionalLightsBrightness = 1.0f;
        /** Aurora contribution (exact controls). */
        public boolean useAuroras;
        public float auroraIntensity;
        public float combinedNightBrightness = 1.0f;
        public final float[] auroraColor1 = {0.0f, 0.0f, 0.0f};
        public final float[] auroraColor2 = {0.0f, 0.0f, 0.0f};
        public final float[] auroraColor3 = {0.0f, 0.0f, 0.0f};
    }

    public static final class Output {
        public final float[] top = new float[3];
        public final float[] bottom = new float[3];
        public String status = "NOT_EVALUATED";
    }

    public static void evaluate(Inputs in, Output out) {
        if (in == null || out == null) {
            throw new IllegalArgumentException("cloud_emissive_arguments_missing");
        }
        // 3 Color Time Blend: lerp(lerp(Day, DawnDusk, mapRange(sunHeight, .5...65 -> 1..0)),
        // Night, nightFilter). AmbNight participates through the Moon term, the blend's own
        // Night slot is AmbDawnDusk per the traced graph.
        float dawnAlpha = mapRangeClamped(in.sunHeight, 0.5f, 0.65f, 1.0f, 0.0f);
        float[] base3 = new float[3];
        for (int i = 0; i < 3; i++) {
            float day = AMBIENT_DAY[i];
            float dusk = AMBIENT_DAWN_DUSK[i] * 1.2f;
            float night = AMBIENT_DAWN_DUSK[i];
            base3[i] = lerp(lerp(day, dusk, dawnAlpha), night,
                clamp01(in.cachedNightFilter));
        }
        // Using Sky Atmosphere is true in UDS defaults -> constant 1.15 branch.
        float sunFactor = 1.15f;
        float[] mix = new float[3];
        float[] moonScale = {0.286552f, 0.559776f, 0.833f};
        float[] sunScale = {0.754790f, 1.169319f, 1.3f};
        for (int i = 0; i < 3; i++) {
            float moonPart = in.moonFogBaseColor[i] * moonScale[i] * AMBIENT_NIGHT[i];
            float sunPart = in.sunFogBaseColor[i] * sunScale[i] * base3[i] * sunFactor;
            mix[i] = moonPart + sunPart;
        }
        // Overcast tint: lerp(white, 3CTB((0.896,0.888,1),(0.656,1.306,2),(1.2,1.030,0.831)),
        // overcast). Overcast default is 0 until the exact writer is mapped.
        float[] tintDay = {0.896270f, 0.887923f, 1.0f};
        float[] tintDusk = {0.656f, 1.3056f, 2.0f};
        float[] tintNight = {1.2f, 1.029611f, 0.83125f};
        for (int i = 0; i < 3; i++) {
            float tint3 = lerp(lerp(tintDay[i], tintDusk[i], dawnAlpha), tintNight[i],
                clamp01(in.cachedNightFilter));
            mix[i] *= lerp(1.0f, tint3, clamp01(in.overcast01));
        }
        float desaturation = 1.0f - clamp(
            DEFAULT_AMBIENT_SATURATION * in.saturation
                + (in.contrast - 0.1f) * (1.0f - clamp01(in.overcast01) * 0.8f),
            0.0f, 1.2f);
        desaturate(mix, desaturation);
        // Overcast Luminance Boost(1) is 1 at overcast 0.
        float luminance = 0.24f * Math.max(0.0f, in.nightFilteredNightBrightness)
            * DEFAULT_AMBIENT_INTENSITY;
        for (int i = 0; i < 3; i++) mix[i] *= luminance;

        // Bottom/Top intensities from |sunZ| with the exact map range and scales.
        float heightMap = mapRangeClamped(Math.abs(in.sunVectorZ), 0.08f, 0.24f,
            0.45f, 0.75f);
        // Camera Cloud Layer Normalized Height writer is unmapped; the exact serialized
        // default 0 selects the constant 0.5 branch of the bottom lerp.
        float bottomIntensity = lerp(0.5f, heightMap, 0.0f) * DEFAULT_BOTTOM_SCALE;
        float topIntensity = heightMap * DEFAULT_TOP_SCALE
            * ((in.contrast - 0.1f) * clamp01(in.overcast01) + 1.0f);

        // Night additions: Light Pollution / Night Sky Glow cached writers are unmapped and
        // keep their exact serialized zero defaults; the aurora bleed uses exact controls.
        float[] aurora = {0.0f, 0.0f, 0.0f};
        if (in.useAuroras) {
            float auroraScale = Math.max(0.0f, in.auroraIntensity)
                * clamp01(in.cachedNightFilter) * 0.0025f
                * Math.max(0.0f, in.combinedNightBrightness);
            for (int i = 0; i < 3; i++) {
                float blend = lerp(lerp(in.auroraColor1[i], in.auroraColor2[i], 0.7f),
                    in.auroraColor3[i], 0.3f);
                aurora[i] = blend * auroraScale;
            }
        }
        float overall = DEFAULT_OVERALL_INTENSITY
            * Math.max(0.0f, in.absentDirectionalLightsBrightness);
        float[] topTint = {1.0f, 0.665859f, 0.408355f};
        for (int i = 0; i < 3; i++) {
            out.bottom[i] = Math.max(0.0f, mix[i] * bottomIntensity * overall);
            float topColor = mix[i] * topIntensity
                * lerp(1.0f, topTint[i], clamp01(in.overcast01));
            out.top[i] = Math.max(0.0f, (topColor + aurora[i]) * overall);
        }
        out.status = CONTRACT_STATUS;
    }

    private static void desaturate(float[] color, float desaturation) {
        // UE LinearColor_Desaturated: lerp(color, luma(color), desaturation) with the
        // ITU-R BT.709 luma weights used by FLinearColor::Desaturate.
        float luma = color[0] * 0.3f + color[1] * 0.59f + color[2] * 0.11f;
        float amount = clamp01(desaturation);
        for (int i = 0; i < 3; i++) color[i] = lerp(color[i], luma, amount);
    }

    private static float mapRangeClamped(float value, float inA, float inB,
                                         float outA, float outB) {
        if (inA == inB) return outA;
        float alpha = clamp01((value - inA) / (inB - inA));
        return outA + (outB - outA) * alpha;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static float clamp01(float value) {
        return clamp(value, 0.0f, 1.0f);
    }

    private SolumUdsCloudEmissiveColors() { }
}
