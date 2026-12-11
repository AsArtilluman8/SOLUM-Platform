package com.solum.engine.environment.p63;

/**
 * Exact UDS writers consumed by {@link SolumUdsCloudEmissiveColors}.
 *
 * <p>The formulas are recovered from the verified {@code Ultra_Dynamic_Sky} Blueprint graphs
 * {@code Set Current Fog Base Colors}, {@code Twilight Brightness Falloff},
 * {@code Adjust Base Sun Light Intensity} and {@code Absent Directional Lights Brightness}.
 * The RGB lookup is the decoded, hash-gated {@code Fog_Scattering_Color} linear curve. This
 * evaluator owns values only; Filament exposure, IBL and direct-light transport remain separate
 * renderer owners.</p>
 */
public final class SolumUdsCloudFogLightingValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CLOUD_FOG_BASE_AND_ABSENT_LIGHT_WRITERS";
    public static final String FOG_WRITER_TOPOLOGY_SHA256 =
        "1c678e9170dc02a8e382949420ecd0481cd9fcc2e36c6b7789660bb4eee0e347";
    public static final String TWILIGHT_TOPOLOGY_SHA256 =
        "6186595dad05e4bc09679b434d2ac6945d48e3e62fcea937a87be0465d5b7dd9";
    public static final String FOG_SCATTERING_SOURCE_SHA256 =
        "107021dd18bd2411cecbd0cfc4a334717e411582f6bbc4e6fd964492a26ab10f";
    public static final float DEFAULT_DIRECTIONAL_LIGHTS_ABSENT_BRIGHTNESS = 2.0f;

    private static final float[] CURVE_TIME = {
        81.0f, 82.5f, 84.0f, 86.25f, 87.75f, 88.5f, 89.25f,
        90.0f, 90.75f, 92.25f, 93.75f, 97.5f, 101.25f, 105.0f,
        112.5f, 120.0f, 127.5f, 135.0f, 150.0f, 165.0f, 180.0f
    };
    private static final float[][] CURVE_RGB = {
        {
            0.0f, 0.0011960000f, 0.0023880000f, 0.0059730001f, 0.0119420001f,
            0.0172770005f, 0.0295059998f, 0.0510840006f, 0.0834890008f,
            0.1664790064f, 0.2409819961f, 0.4116280079f, 0.5120400190f,
            0.5670940280f, 0.6620799899f, 0.7390109897f, 0.7930529714f,
            0.8493379951f, 0.9380130172f, 0.9842849970f, 1.0f
        },
        {
            0.0f, 0.0006829998f, 0.0013630003f, 0.0040900004f, 0.0068169991f,
            0.0098630013f, 0.0157120060f, 0.0275970027f, 0.0455729961f,
            0.0982370079f, 0.1623359919f, 0.3237369657f, 0.4371459782f,
            0.5098060369f, 0.6264449954f, 0.7052749991f, 0.7787579894f,
            0.8451510072f, 0.9386429787f, 0.9875469804f, 1.0f
        },
        {
            0.0f, 0.0003660000f, 0.0010970000f, 0.0036530003f, 0.0062380000f,
            0.0084200000f, 0.0124340011f, 0.0202309974f, 0.0303180013f,
            0.0617129952f, 0.1041200012f, 0.2384159863f, 0.3512049913f,
            0.4290000200f, 0.5630729795f, 0.6644570231f, 0.7348560095f,
            0.8179659843f, 0.9338589907f, 1.0096650124f, 1.0f
        }
    };

    public static final class Inputs {
        public float sunVectorZ;
        public float moonVectorZ;
        public float sunLightIntensity = 5.0f;
        public float moonLightIntensity = 0.15f;
        public float moonLitPercent = 1.0f;
        public float moonEffectiveIllumination01;
        public float eclipsePercent = 1.0f;
        public float directionalLightsAbsentBrightness =
            DEFAULT_DIRECTIONAL_LIGHTS_ABSENT_BRIGHTNESS;
        public boolean sunEnabled = true;
        public boolean moonEnabled = true;
        public boolean usingSpaceMode;
        public boolean fadeDownHighSunLightIntensityBelowHorizon = true;
        public final float[] sunLightColor = {1.0f, 1.0f, 1.0f};
        public final float[] moonLightColor = {1.0f, 1.0f, 1.0f};
        public final float[] cachedSolarEclipseTint = {1.0f, 1.0f, 1.0f};
    }

    public static final class Output {
        public final float[] sunFogBaseColor = new float[3];
        public final float[] moonFogBaseColor = new float[3];
        public float sunTwilightBrightnessFalloff;
        public float moonTwilightBrightnessFalloff;
        public float cachedAbsentDirectionalLightsBrightness = 1.0f;
        public String status = "NOT_EVALUATED";
    }

    public static void evaluate(Inputs in, Output out) {
        if (in == null || out == null) {
            throw new IllegalArgumentException("cloud_fog_lighting_arguments_missing");
        }
        float sunZ = finite(in.sunVectorZ, 0.0f);
        float moonZ = finite(in.moonVectorZ, 0.0f);
        out.sunTwilightBrightnessFalloff = in.sunEnabled ? twilight(sunZ) : 0.0f;
        out.moonTwilightBrightnessFalloff = in.moonEnabled ? twilight(moonZ) : 0.0f;

        clear(out.sunFogBaseColor);
        clear(out.moonFogBaseColor);
        if (out.sunTwilightBrightnessFalloff > 0.0f) {
            float factor = adjustedBaseSunLightIntensity(in) / 33.0f
                * out.sunTwilightBrightnessFalloff
                * clamp01(finite(in.eclipsePercent, 1.0f)) * 12.0f;
            fogScatteringColor(angleDegrees(sunZ), out.sunFogBaseColor);
            for (int channel = 0; channel < 3; channel++) {
                out.sunFogBaseColor[channel] = nonNegativeFinite(
                    out.sunFogBaseColor[channel] * factor
                        * nonNegativeFinite(in.sunLightColor[channel])
                        * nonNegativeFinite(in.cachedSolarEclipseTint[channel]));
            }
        }
        if (out.moonTwilightBrightnessFalloff > 0.0f) {
            float factor = nonNegativeFinite(in.moonLightIntensity) / 23.25f
                * clamp01(finite(in.moonLitPercent, 0.0f))
                * out.moonTwilightBrightnessFalloff * 12.0f;
            fogScatteringColor(angleDegrees(moonZ), out.moonFogBaseColor);
            for (int channel = 0; channel < 3; channel++) {
                out.moonFogBaseColor[channel] = nonNegativeFinite(
                    out.moonFogBaseColor[channel] * factor
                        * nonNegativeFinite(in.moonLightColor[channel]));
            }
        }

        float absentControl = nonNegativeFinite(in.directionalLightsAbsentBrightness);
        float strongestDirectional = Math.max(out.sunTwilightBrightnessFalloff,
            in.moonEnabled ? clamp01(finite(in.moonEffectiveIllumination01, 0.0f)) : 0.0f);
        out.cachedAbsentDirectionalLightsBrightness = in.usingSpaceMode ? 1.0f
            : (1.0f - strongestDirectional) * absentControl + 1.0f;
        out.status = CONTRACT_STATUS;
    }

    public static float twilight(float vectorZ) {
        return (float)Math.pow(mapRangeClamped(finite(vectorZ, 0.0f),
            -0.01f, 0.25f, 1.0f, 0.0f), 11.0f);
    }

    public static void fogScatteringColor(float angleDegrees, float[] out) {
        if (out == null || out.length < 3) {
            throw new IllegalArgumentException("fog_scattering_output_missing");
        }
        float time = finite(angleDegrees, CURVE_TIME[0]);
        if (time <= CURVE_TIME[0]) {
            for (int channel = 0; channel < 3; channel++) out[channel] = CURVE_RGB[channel][0];
            return;
        }
        int last = CURVE_TIME.length - 1;
        if (time >= CURVE_TIME[last]) {
            for (int channel = 0; channel < 3; channel++) out[channel] = CURVE_RGB[channel][last];
            return;
        }
        int upper = 1;
        while (upper < CURVE_TIME.length && time > CURVE_TIME[upper]) upper++;
        int lower = upper - 1;
        float alpha = (time - CURVE_TIME[lower])
            / (CURVE_TIME[upper] - CURVE_TIME[lower]);
        for (int channel = 0; channel < 3; channel++) {
            out[channel] = lerp(CURVE_RGB[channel][lower], CURVE_RGB[channel][upper], alpha);
        }
    }

    private static float adjustedBaseSunLightIntensity(Inputs in) {
        float intensity = nonNegativeFinite(in.sunLightIntensity);
        if (!in.fadeDownHighSunLightIntensityBelowHorizon) return intensity;
        float cap = intensity > 0.0f ? Math.min(5.0f / intensity, 1.0f) : 1.0f;
        float alpha = (float)Math.pow(mapRangeClamped(
            finite(in.sunVectorZ, 0.0f), 0.0f, 0.11f, 1.0f, 0.0f), 8.0f);
        return intensity * lerp(cap, 1.0f, alpha);
    }

    private static float angleDegrees(float z) {
        return (float)Math.toDegrees(Math.acos(Math.max(-1.0f, Math.min(1.0f, z))));
    }

    private static float mapRangeClamped(float value, float inA, float inB,
                                         float outA, float outB) {
        float alpha = clamp01((value - inA) / (inB - inA));
        return lerp(outA, outB, alpha);
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float clamp01(float value) {
        return Math.max(0.0f, Math.min(1.0f, value));
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float nonNegativeFinite(float value) {
        return Math.max(0.0f, finite(value, 0.0f));
    }

    private static void clear(float[] color) {
        color[0] = 0.0f;
        color[1] = 0.0f;
        color[2] = 0.0f;
    }

    private SolumUdsCloudFogLightingValues() { }
}
