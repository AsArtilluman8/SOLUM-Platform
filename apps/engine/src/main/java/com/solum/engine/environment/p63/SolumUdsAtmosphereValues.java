package com.solum.engine.environment.p63;

/**
 * Exact color, component-coefficient and scalar formulas from the verified UDS Sky Atmosphere
 * Blueprint slice.
 *
 * <p>The control defaults, ranges and formulas are exact. The current SOLUM caller supplies the
 * verified active-volumetric Common Derivatives local coverage/overcast branch. Full Cloud Paint
 * and UDW ownership remain separate, and Filament has no Unreal SkyAtmosphere component; the
 * runtime status therefore keeps the renderer adaptation explicit.</p>
 */
public final class SolumUdsAtmosphereValues {
    public static final String CONTROL_CONTRACT_STATUS =
        "VERIFIED_UDS_ATMOSPHERE_CONTROL_DEFAULTS_RANGES_AND_SCALAR_FORMULAS";
    public static final String RUNTIME_STATUS =
        "VERIFIED_UDS_ATMOSPHERE_FORMULAS_LOCAL_COMMON_DERIVATIVES"
            + "_FILAMENT_UE_DEFAULT_ALTITUDE_DISTRIBUTION_SINGLE_SCATTER"
            + "_COMPONENT_COEFFICIENTS";
    public static final String SOURCE_CONTRACT_SHA256 =
        "963c6f76e3de2b65c1d50a639637c05edcaff8857c97d05d2371659a37dba401";

    public static final float DEFAULT_MIE_ANISOTROPY_MULTIPLIER = 1.0f;
    public static final float DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER = 1.0f;
    public static final float DEFAULT_OVERCAST_LUMINANCE = 1.0f;
    public static final float DEFAULT_SUNSET_ABSORPTION_INTENSITY = 0.002f;
    public static final float DEFAULT_TWILIGHT_ABSORPTION_INTENSITY = 0.004f;
    public static final float DEFAULT_SATURATION = 1.0f;
    /** Exact Ultra_Dynamic_Sky CDO value and UI range: 0..2. */
    public static final float DEFAULT_NIGHT_BRIGHTNESS = 1.0f;
    /** Exact Ultra_Dynamic_Sky CDO value and UI range: 0..5. */
    public static final float DEFAULT_SKY_LIGHT_INTENSITY = 1.0f;
    public static final float DEFAULT_DESATURATE_RAYLEIGH_WHEN_CLOUDY = 0.4f;
    public static final float DEFAULT_FOG = 1.0f;
    public static final float DEFAULT_CURRENT_MIE_SCATTERING_SCALE = 0.013996f;
    public static final float COMPONENT_RAYLEIGH_SCATTERING_SCALE =
        0.03999999910593033f;

    public static final float[] RAYLEIGH_DAY = {
        0.1686269939f, 0.4078429937f, 1.0f
    };
    public static final float[] RAYLEIGH_DAWN_DUSK = {
        0.1700000018f, 0.4092339873f, 1.0f
    };
    public static final float[] RAYLEIGH_NIGHT = {
        0.2412109971f, 0.3473280072f, 0.609375f
    };
    public static final float[] SUNSET_ABSORPTION_COLOR = {
        0.1980690062f, 0.09530699998f, 1.0f
    };
    public static final float[] TWILIGHT_ABSORPTION_COLOR = {
        0.03035400063f, 0.1811780035f, 1.0f
    };
    public static final float[] COMPONENT_MIE_SCATTERING_COLOR = {
        0.8020830154f, 0.8799819946f, 1.0f
    };

    private SolumUdsAtmosphereValues() { }

    public static final class Input {
        public float mieAnisotropyMultiplier = DEFAULT_MIE_ANISOTROPY_MULTIPLIER;
        public float mieScatteringScaleMultiplier =
            DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER;
        public float overcastLuminance = DEFAULT_OVERCAST_LUMINANCE;
        public float sunsetAbsorptionIntensity =
            DEFAULT_SUNSET_ABSORPTION_INTENSITY;
        public float twilightAbsorptionIntensity =
            DEFAULT_TWILIGHT_ABSORPTION_INTENSITY;
        public float saturation = DEFAULT_SATURATION;
        public float nightBrightness = DEFAULT_NIGHT_BRIGHTNESS;
        public float skyLightIntensity = DEFAULT_SKY_LIGHT_INTENSITY;
        public float localCloudCoverage = SolumUdsCloudValues.DEFAULT_COVERAGE
            / (10.0f / 3.0f);
        public float localOvercast01;
        public float eclipsePercent = 1.0f;
        public float fog = DEFAULT_FOG;
        public float cachedSunVectorZ;
        public boolean usingVolumetricClouds = true;
    }

    public static final class Output {
        public float mieAnisotropyMultiplier;
        public float mieScatteringScaleMultiplier;
        public float overcastLuminance;
        public float sunsetAbsorptionIntensity;
        public float twilightAbsorptionIntensity;
        public float saturation;
        public float currentMieAnisotropy;
        public float currentMieScatteringScale;
        public float normalizedMieScatteringScale;
        public float overcastLuminanceBoost;
        public float sunHeight;
        public float nightFilter;
        public float nightBrightness;
        public float nightFilteredNightBrightness;
        public float skyLightIntensity;
        public float skyLightIntensityScale;
        public float rayleighDesaturation;
        public final float[] currentRayleighScatteringColor = new float[3];
        public final float[] rayleighScatteringCoefficients = new float[3];
        public final float[] mieScatteringCoefficients = new float[3];
        public float twilightAlpha;
        public float currentAbsorptionIntensity;
        public final float[] currentAbsorptionColor = new float[3];
        public String controlStatus = "NOT_EVALUATED";
        public String runtimeStatus = "NOT_EVALUATED";
    }

    public static Output evaluate(Input rawInput) {
        Output output = new Output();
        evaluate(rawInput, output);
        return output;
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("atmosphere_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;
        output.mieAnisotropyMultiplier = finiteClamp(
            input.mieAnisotropyMultiplier, 0.0f, 1.0f,
            DEFAULT_MIE_ANISOTROPY_MULTIPLIER);
        output.mieScatteringScaleMultiplier = finiteClamp(
            input.mieScatteringScaleMultiplier, 0.0f, 3.0f,
            DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER);
        output.overcastLuminance = finiteClamp(
            input.overcastLuminance, 0.2f, 10.0f, DEFAULT_OVERCAST_LUMINANCE);
        output.sunsetAbsorptionIntensity = finiteClamp(
            input.sunsetAbsorptionIntensity, 0.0f, 0.018f,
            DEFAULT_SUNSET_ABSORPTION_INTENSITY);
        output.twilightAbsorptionIntensity = finiteClamp(
            input.twilightAbsorptionIntensity, 0.0f, 0.018f,
            DEFAULT_TWILIGHT_ABSORPTION_INTENSITY);
        output.saturation = finiteClamp(
            input.saturation, 0.0f, 1.5f, DEFAULT_SATURATION);
        output.nightBrightness = finiteClamp(
            input.nightBrightness, 0.0f, 2.0f, DEFAULT_NIGHT_BRIGHTNESS);
        output.skyLightIntensity = finiteClamp(
            input.skyLightIntensity, 0.0f, 5.0f, DEFAULT_SKY_LIGHT_INTENSITY);

        float localCoverage = Float.isFinite(input.localCloudCoverage)
            ? input.localCloudCoverage
            : SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f);
        float eclipse = finiteClamp(input.eclipsePercent, 0.0f, 1.0f, 1.0f);
        float fog = finiteClamp(input.fog, 0.0f, 10.0f, DEFAULT_FOG);
        float localOvercast = finiteClamp(input.localOvercast01, 0.0f, 1.0f, 0.0f);
        float sunZ = finiteClamp(input.cachedSunVectorZ, -1.0f, 1.0f, 0.0f);

        // UDS Current Rayleigh Scattering Color:
        // 3 Color Time Blend followed by the exact cloudy/basic-saturation desaturation path.
        output.sunHeight = sunZ * -0.5f + 0.5f;
        float dawnDuskAlpha = mapRangeClamped(
            output.sunHeight, 0.5f, 0.65f, 1.0f, 0.0f);
        output.nightFilter = SolumUdsNightFilter.evaluate(sunZ, eclipse);
        // UDS Night Filtered Night Brightness:
        // Lerp(1, Combined Night Brightness, Cached Night Filter). The local-overcast writer is
        // still unresolved, so this is the exact source clear-sky/default boundary.
        output.nightFilteredNightBrightness = lerp(
            1.0f, output.nightBrightness, output.nightFilter);
        // Sky Light Intensity is a source scalar multiplier. Filament environment capture/color
        // remains a separate partial adapter; no synthetic capture or color is invented here.
        output.skyLightIntensityScale =
            output.nightFilteredNightBrightness * output.skyLightIntensity;
        for (int channel = 0; channel < 3; channel++) {
            float dayDawn = lerp(
                RAYLEIGH_DAY[channel], RAYLEIGH_DAWN_DUSK[channel],
                dawnDuskAlpha);
            output.currentRayleighScatteringColor[channel] = lerp(
                dayDawn, RAYLEIGH_NIGHT[channel], output.nightFilter);
        }
        output.rayleighDesaturation = 0.0f;
        if (localOvercast > 0.0f || output.saturation < 1.0f) {
            float cloudyDesaturation = lerp(
                DEFAULT_DESATURATE_RAYLEIGH_WHEN_CLOUDY, 0.7f,
                mapRangeClamped(Math.abs(sunZ), 0.03f, 0.2f, 1.0f, 0.0f));
            output.rayleighDesaturation = clamp(
                localOvercast * cloudyDesaturation + (1.0f - output.saturation),
                0.0f, 1.0f);
            desaturate(
                output.currentRayleighScatteringColor,
                output.rayleighDesaturation);
        }
        for (int channel = 0; channel < 3; channel++) {
            // UE exposes the decoded RGB coefficient and its scalar independently. This direct
            // product is source-semantic; the single-pass Filament integration remains labelled
            // as an approximation because it is not UE SkyAtmosphere view luminance/LUTs.
            output.rayleighScatteringCoefficients[channel] =
                output.currentRayleighScatteringColor[channel]
                    * COMPONENT_RAYLEIGH_SCATTERING_SCALE;
        }

        // UDS Current Mie Anisotropy.
        output.currentMieAnisotropy = mapRangeClamped(
            localCoverage, 1.3f, 2.3f, 0.75f, 0.05f)
            * eclipse * output.mieAnisotropyMultiplier;

        // UDS Current Mie Scattering Scale. The source-local defaults are
        // Max Cloud Coverage Level=2.2 and Final Scale=1.0.
        float cloudAlpha = mapRangeClamped(
            localCoverage, 1.35f, 2.2f, 0.0f, 1.0f);
        cloudAlpha *= cloudAlpha;
        float maxUnscaled = input.usingVolumetricClouds ? 0.02f : 0.05f;
        output.currentMieScatteringScale = (
            lerp(0.003996f, maxUnscaled, cloudAlpha) + fog * 0.01f)
            * output.mieScatteringScaleMultiplier;
        // Filament adaptation only: preserve the exact UDS source-default response at 1.0 while
        // retaining the exact UDS formula and multiplier ratios.
        output.normalizedMieScatteringScale =
            output.currentMieScatteringScale / DEFAULT_CURRENT_MIE_SCATTERING_SCALE;
        for (int channel = 0; channel < 3; channel++) {
            output.mieScatteringCoefficients[channel] =
                COMPONENT_MIE_SCATTERING_COLOR[channel]
                    * output.currentMieScatteringScale;
        }

        // UDS Overcast Luminance Boost. The current caller keeps localOvercast01 fail-closed at
        // zero until Update Common Derivatives is mapped.
        output.overcastLuminanceBoost = lerp(
            1.0f, 1.65f * output.overcastLuminance * 1.25f, localOvercast);

        // UDS Current Sky Atmosphere Absorption Color scalar path.
        output.twilightAlpha = mapRangeClamped(
            sunZ, -0.025f, 0.025f, 0.0f, 1.0f);
        float cloudAbsorptionScale = mapRangeClamped(
            localCoverage, 1.3f, 2.5f, 1.0f, 0.4f);
        output.currentAbsorptionIntensity = lerp(
            output.sunsetAbsorptionIntensity,
            output.twilightAbsorptionIntensity,
            output.twilightAlpha) * cloudAbsorptionScale;
        float red = lerp(
            SUNSET_ABSORPTION_COLOR[0], TWILIGHT_ABSORPTION_COLOR[0],
            output.twilightAlpha);
        float green = lerp(
            SUNSET_ABSORPTION_COLOR[1], TWILIGHT_ABSORPTION_COLOR[1],
            output.twilightAlpha);
        float blue = lerp(
            SUNSET_ABSORPTION_COLOR[2], TWILIGHT_ABSORPTION_COLOR[2],
            output.twilightAlpha);
        rotateHue180(red, green, blue, output.currentAbsorptionColor);
        // Current Sky Atmosphere Absorption Color always calls UE LinearColor_Desaturated with
        // 1 - the exact global Saturation control; negative values intentionally increase
        // saturation when the public 0..1.5 input is above one.
        desaturate(output.currentAbsorptionColor, 1.0f - output.saturation);

        output.controlStatus = CONTROL_CONTRACT_STATUS;
        output.runtimeStatus = RUNTIME_STATUS;
    }

    private static void rotateHue180(float red, float green, float blue, float[] out) {
        float max = Math.max(red, Math.max(green, blue));
        float min = Math.min(red, Math.min(green, blue));
        float delta = max - min;
        float hue;
        if (delta <= 1.0e-8f) {
            hue = 0.0f;
        } else if (max == red) {
            hue = 60.0f * (((green - blue) / delta) % 6.0f);
        } else if (max == green) {
            hue = 60.0f * (((blue - red) / delta) + 2.0f);
        } else {
            hue = 60.0f * (((red - green) / delta) + 4.0f);
        }
        if (hue < 0.0f) hue += 360.0f;
        hue = (hue + 180.0f) % 360.0f;
        float saturation = max <= 1.0e-8f ? 0.0f : delta / max;
        hsvToRgb(hue, saturation, max, out);
    }

    private static void desaturate(float[] color, float amount) {
        // UE FLinearColor::GetLuminance / Desaturate weights.
        float luminance = color[0] * 0.3f + color[1] * 0.59f + color[2] * 0.11f;
        for (int channel = 0; channel < 3; channel++) {
            color[channel] = lerp(color[channel], luminance, amount);
        }
    }

    private static void hsvToRgb(float hue, float saturation, float value, float[] out) {
        float chroma = value * saturation;
        float sector = hue / 60.0f;
        float x = chroma * (1.0f - Math.abs(sector % 2.0f - 1.0f));
        float red;
        float green;
        float blue;
        if (sector < 1.0f) {
            red = chroma; green = x; blue = 0.0f;
        } else if (sector < 2.0f) {
            red = x; green = chroma; blue = 0.0f;
        } else if (sector < 3.0f) {
            red = 0.0f; green = chroma; blue = x;
        } else if (sector < 4.0f) {
            red = 0.0f; green = x; blue = chroma;
        } else if (sector < 5.0f) {
            red = x; green = 0.0f; blue = chroma;
        } else {
            red = chroma; green = 0.0f; blue = x;
        }
        float match = value - chroma;
        out[0] = red + match;
        out[1] = green + match;
        out[2] = blue + match;
    }

    private static float mapRangeClamped(float value, float inA, float inB,
                                         float outA, float outB) {
        float alpha = clamp((value - inA) / (inB - inA), 0.0f, 1.0f);
        return lerp(outA, outB, alpha);
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return Float.isFinite(value) ? clamp(value, min, max) : fallback;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float square(float value) {
        return value * value;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
