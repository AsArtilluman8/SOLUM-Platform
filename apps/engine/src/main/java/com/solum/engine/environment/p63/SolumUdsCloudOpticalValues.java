package com.solum.engine.environment.p63;

/**
 * Exact CPU owner for the UDS values consumed by Volumetric Cloud albedo and lighting.
 *
 * <p>The expression topology is the hash-gated Blueprint IR rooted at {@code Current
 * Volumetric Cloud Albedo}, {@code Directional Light Dimming}, {@code Directional
 * Inscattering Multiplier} and {@code Three Time Floats}. This class owns only source values;
 * the UE participating-media integration remains a renderer adapter in the Cloud V3 material.</p>
 */
public final class SolumUdsCloudOpticalValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CLOUD_ALBEDO_OPTICAL_VALUES_UE55_SRGB_FILAMENT_ADAPTER";
    public static final String SOURCE_CONTRACT_SHA256 =
        "03781719385187a76e9176f7a877862aa2c3f3d6f2a3d5ae4195270393827586";
    public static final String BLUEPRINT_IR_SHA256 =
        "2b055e2fa3d74c085a90c865613e765b78bdb2c1c84d70521b8c0cd5429bde4a";
    public static final String UE55_SOURCE_COMMIT =
        "ef1397773d160d39423feb90cb2196ddfaa1e2ae";

    public static final float DEFAULT_FOG = 1.0f;
    public static final float DEFAULT_DUST_AMOUNT = 0.0f;
    public static final float DEFAULT_FOG_SHADOWS = 0.8f;
    public static final float DEFAULT_DUST_SHADOWS = 1.0f;
    public static final float DEFAULT_DIMMING_RANGE_LOW = 1.399999976158142f;
    public static final float DEFAULT_DIMMING_RANGE_HIGH = 2.0f;
    public static final float DEFAULT_DIMMING_RANGE_EXPONENT = 2.0f;
    public static final float DEFAULT_DIRECTIONAL_BALANCE = 1.0f;
    public static final float DEFAULT_LIGHTING_BRIGHTNESS_DAY = 1.0f;
    public static final float DEFAULT_LIGHTING_BRIGHTNESS_DAWN_DUSK = 1.0f;
    public static final float DEFAULT_LIGHTING_BRIGHTNESS_NIGHT = 1.0f;
    public static final float DEFAULT_OVERALL_INTENSITY = 1.0f;
    public static final float DEFAULT_CONTRAST = 0.1f;
    public static final float DEFAULT_SATURATION = 1.0f;

    // UE 5.5 FColorSpace defaults to sRGB when no project working-space chromaticities are
    // serialized. Filament's linear material inputs use the same sRGB / D65 primaries.
    private static final float SRGB_LUMINANCE_R = 0.212639f;
    private static final float SRGB_LUMINANCE_G = 0.715169f;
    private static final float SRGB_LUMINANCE_B = 0.072192f;

    public static final class Input {
        /** Cached UE Sun vector Z. UDS noon is negative; all selected formulas use abs(Z). */
        public float cachedSunVectorZ;
        public float localCloudCoverage;
        public float localOvercast01;
        public float fog = DEFAULT_FOG;
        public float dustAmount = DEFAULT_DUST_AMOUNT;
        public float fogShadows = DEFAULT_FOG_SHADOWS;
        public float dustShadows = DEFAULT_DUST_SHADOWS;
        public float dimmingRangeLow = DEFAULT_DIMMING_RANGE_LOW;
        public float dimmingRangeHigh = DEFAULT_DIMMING_RANGE_HIGH;
        public float dimmingRangeExponent = DEFAULT_DIMMING_RANGE_EXPONENT;

        /** Exact source booleans after SOLUM's explicit renderer-mode mapping. */
        public boolean dimDirectionalLightsWithCloudCoverage;
        public boolean useCloudShadows;
        public boolean forwardShading = true;
        public boolean adjustForPathTracer;
        public boolean mobileFeatureLevel;
        public boolean usingVolumetricClouds = true;
        public boolean usingSkyAtmosphere = true;

        public float lightingBrightnessDay = DEFAULT_LIGHTING_BRIGHTNESS_DAY;
        public float lightingBrightnessDawnDusk = DEFAULT_LIGHTING_BRIGHTNESS_DAWN_DUSK;
        public float lightingBrightnessNight = DEFAULT_LIGHTING_BRIGHTNESS_NIGHT;
        public float eclipsePercent = 1.0f;
        public float directionalBalance = DEFAULT_DIRECTIONAL_BALANCE;
        public float overallIntensity = DEFAULT_OVERALL_INTENSITY;
        public float saturation = DEFAULT_SATURATION;
        public float contrast = DEFAULT_CONTRAST;
        public final float[] volumetricCloudColor = {1.0f, 1.0f, 1.0f, 1.0f};
    }

    public static final class Output {
        public boolean dimmingDirectionalLights;
        public float fogAndDustShadowValue;
        public float directionalLightDimming;
        public float directionalInscatteringMultiplier;
        public float currentSceneLightingBrightnessScale;
        public float scaledDirectionalBalance;
        public final float[] albedo = new float[4];
        public String formulaStatus = "NOT_EVALUATED";
        public String rendererModeStatus = "NOT_EVALUATED";
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("cloud_optical_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        float sunZ = finite(input.cachedSunVectorZ, 0.0f);
        float absSunZ = Math.abs(sunZ);
        float localCoverage = clamp(finite(input.localCloudCoverage, 0.0f), 0.0f, 3.0f);
        float localOvercast = clamp(finite(input.localOvercast01, 0.0f), 0.0f, 1.0f);
        float fog = clamp(finite(input.fog, DEFAULT_FOG), 0.0f, 10.0f);
        float dust = clamp(finite(input.dustAmount, DEFAULT_DUST_AMOUNT), 0.0f, 1.0f);

        // Dimming Directional Lights:
        // explicit OR from the verified Blueprint IR. Filament is a forward renderer and the
        // current Cloud V3 slice has no shared cloud-shadow map, so the mapped result is true
        // without pretending that UE's mobile fallback owns SOLUM's custom volume.
        output.dimmingDirectionalLights =
            input.dimDirectionalLightsWithCloudCoverage
                || !input.useCloudShadows
                || input.forwardShading
                || input.adjustForPathTracer
                || input.mobileFeatureLevel;

        float fogShadow = (float)Math.pow(
            mapRangeClamped(fog, 4.0f, 10.0f, 0.0f, 1.0f), 2.0f)
            * clamp(finite(input.fogShadows, DEFAULT_FOG_SHADOWS), 0.0f, 1.0f);
        float dustShadow = dust
            * clamp(finite(input.dustShadows, DEFAULT_DUST_SHADOWS), 0.0f, 1.0f);
        output.fogAndDustShadowValue = 1.0f - Math.max(fogShadow, dustShadow);

        if (output.dimmingDirectionalLights) {
            float low = finite(input.dimmingRangeLow, DEFAULT_DIMMING_RANGE_LOW);
            float high = finite(input.dimmingRangeHigh, DEFAULT_DIMMING_RANGE_HIGH);
            if (!(high > low)) {
                low = DEFAULT_DIMMING_RANGE_LOW;
                high = DEFAULT_DIMMING_RANGE_HIGH;
            }
            float coverageDimming = mapRangeClamped(
                localCoverage, low, high, 1.0f, 0.0f);
            float base = Math.min(coverageDimming, output.fogAndDustShadowValue);
            float exponent = Math.max(0.0f,
                finite(input.dimmingRangeExponent, DEFAULT_DIMMING_RANGE_EXPONENT));
            output.directionalLightDimming =
                (float)Math.pow(Math.max(0.0f, base), exponent);
        } else {
            output.directionalLightDimming = 1.0f;
        }

        // Directional Inscattering Multiplier.
        float directionalShape = mapRangeClamped(
            absSunZ, 0.1f, 0.7f, 0.25f, 0.35f)
            * (input.usingVolumetricClouds ? 1.0f : 0.5f);
        float overcastTerm = lerp(
            1.0f, directionalShape, localOvercast * localOvercast);
        float fogTerm = mapRangeClamped(
            fog, 5.0f, 10.0f, 1.0f, directionalShape * 0.5f);
        output.directionalInscatteringMultiplier = overcastTerm * fogTerm;

        output.currentSceneLightingBrightnessScale = threeTimeFloats(
            sunZ,
            finite(input.lightingBrightnessDay, DEFAULT_LIGHTING_BRIGHTNESS_DAY),
            finite(input.lightingBrightnessDawnDusk,
                DEFAULT_LIGHTING_BRIGHTNESS_DAWN_DUSK),
            finite(input.lightingBrightnessNight, DEFAULT_LIGHTING_BRIGHTNESS_NIGHT),
            clamp(finite(input.eclipsePercent, 1.0f), 0.0f, 1.0f));
        output.scaledDirectionalBalance =
            output.currentSceneLightingBrightnessScale
                * Math.max(0.01f,
                    finite(input.directionalBalance, DEFAULT_DIRECTIONAL_BALANCE));

        evaluateAlbedo(input, output, absSunZ, localCoverage, localOvercast);
        output.formulaStatus = CONTRACT_STATUS;
        output.rendererModeStatus = input.usingVolumetricClouds
            && input.usingSkyAtmosphere
            && input.forwardShading
            && !input.adjustForPathTracer
            ? "VERIFIED_UDS_VOLUMETRIC_SKY_ATMOSPHERE_TO_FILAMENT_FORWARD"
            : "EXPLICIT_NON_DEFAULT_UDS_RENDERER_MODE";
    }

    private static void evaluateAlbedo(
            Input input, Output output, float absSunZ,
            float localCoverage, float localOvercast) {
        float warmAlpha = mapRangeClamped(
            Math.abs(finite(input.cachedSunVectorZ, 0.0f) + 0.15f),
            0.0f, 0.2f, 1.0f, 0.0f);
        float coldAlpha = clamp(absSunZ * 40.0f, 0.0f, 1.0f);
        float[] warm = {1.2f, 1.08076f, 0.8748f};
        float[] cold = {0.239258f, 0.28877f, 0.510417f};

        float inscatteringScale = mapRangeClamped(
            output.directionalInscatteringMultiplier,
            0.3f, 1.0f, 1.0f, 0.3f);
        float safeDimming = output.directionalLightDimming;
        float intensityScale = safeDimming != 0.0f
            ? finite(input.overallIntensity, DEFAULT_OVERALL_INTENSITY) / safeDimming
            : 0.0f;
        float balanceScale = 0.75f / output.scaledDirectionalBalance;
        float lowSunA = input.usingSkyAtmosphere
            ? mapRangeClamped(localCoverage, 1.1f, 1.5f, 1.3f, 1.0f)
            : lerp(1.0f, 0.0f, localOvercast);
        float lowSunB = input.usingSkyAtmosphere ? 1.0f : 0.5f;
        float horizonScale = mapRangeClamped(
                absSunZ, 0.0f, 0.17f, lowSunA, 1.0f)
            * mapRangeClamped(absSunZ, 0.0f, 0.15f, lowSunB, 1.0f);
        float brightness =
            inscatteringScale * intensityScale * balanceScale * horizonScale;

        float contrast = finite(input.contrast, DEFAULT_CONTRAST);
        float saturation = finite(input.saturation, DEFAULT_SATURATION);
        float desaturation = 1.0f
            - (saturation + (contrast - DEFAULT_CONTRAST));
        float contrastScale = 1.0f + (contrast - DEFAULT_CONTRAST) * 1.3f;

        float[] rgb = new float[3];
        for (int i = 0; i < 3; i++) {
            float cloudColor = finite(input.volumetricCloudColor[i], 1.0f);
            float warmColor = lerp(1.0f, warm[i], warmAlpha);
            float coldColor = lerp(cold[i], 1.0f, coldAlpha);
            rgb[i] = cloudColor * warmColor * coldColor * brightness;
        }
        float luminance = rgb[0] * SRGB_LUMINANCE_R
            + rgb[1] * SRGB_LUMINANCE_G
            + rgb[2] * SRGB_LUMINANCE_B;
        for (int i = 0; i < 3; i++) {
            // FLinearColor::Desaturate uses unclamped FMath::Lerp; SampleAlbedo later saturates.
            rgb[i] = lerp(rgb[i], luminance, desaturation) * contrastScale;
            output.albedo[i] = clamp(rgb[i], 0.0f, 1.0f);
        }
        output.albedo[3] = clamp(
            finite(input.volumetricCloudColor[3], 1.0f)
                * (1.0f - desaturation) * contrastScale,
            0.0f, 1.0f);
    }

    /** Exact cached=True path of UDS Three Time Floats and Sun Height. */
    public static float threeTimeFloats(
            float cachedSunVectorZ, float day, float dawnDusk,
            float night, float eclipsePercent) {
        float sunHeight = finite(cachedSunVectorZ, 0.0f) * -0.5f + 0.5f;
        float dayDawnAlpha = mapRangeClamped(
            sunHeight, 0.505f, 0.635f, 1.0f, 0.0f);
        float nightAlpha = mapRangeClamped(
            sunHeight, 0.5f, 0.466f,
            1.0f - clamp(finite(eclipsePercent, 1.0f), 0.0f, 1.0f), 1.0f);
        return lerp(lerp(day, dawnDusk, dayDawnAlpha), night, nightAlpha);
    }

    private static float mapRangeClamped(
            float value, float inA, float inB, float outA, float outB) {
        if (inA == inB) return outA;
        float alpha = clamp((value - inA) / (inB - inA), 0.0f, 1.0f);
        return lerp(outA, outB, alpha);
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private SolumUdsCloudOpticalValues() { }
}
