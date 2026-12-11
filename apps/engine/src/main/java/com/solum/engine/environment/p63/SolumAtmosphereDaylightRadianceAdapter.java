package com.solum.engine.environment.p63;

/**
 * Resolves the missing view-luminance scale between UDS optical coefficients and the mobile sky.
 *
 * <p>The checked-in Filament package already exposes the UDS overcast-luminance scalar. This
 * adapter evaluates the same zenith optical expression as the shader and derives that scalar
 * from the resolved daylight reference. It changes only the analytic sky component; Camera
 * exposure, scene lighting and the night branch remain independently owned.</p>
 */
public final class SolumAtmosphereDaylightRadianceAdapter {
    private static final double PI = Math.PI;
    private static final float MAX_TECHNICAL_SCALE = 4096.0f;

    private SolumAtmosphereDaylightRadianceAdapter() { }

    public static float scale(SolumAnalyticSkyState state) {
        if (state == null || !state.udsAtmosphereControlValues) return 1.0f;
        float daylightSupport = daylightSupport(state.sunDirection[1]);
        if (daylightSupport <= 0.0f) return 1.0f;

        float[] physical = evaluateZenith(state);
        float physicalLuminance = luminance(physical);
        float referenceLuminance = luminance(state.daylightZenithReference);
        float sourceBoost = finiteNonNegative(state.udsOvercastLuminanceBoost);
        float denominator = physicalLuminance * sourceBoost;
        if (!(referenceLuminance > 0.0f) || !(denominator > 1.0e-7f)) return 1.0f;
        float target = clamp(referenceLuminance / denominator, 0.0f, MAX_TECHNICAL_SCALE);
        return lerp(1.0f, target, daylightSupport);
    }

    /**
     * Keeps the missing UE view-luminance/LUT adapter active through civil twilight.
     *
     * <p>The former -0.07..0.18 gate was only about 22% active with the Sun on the horizon,
     * precisely where the optical expression has its longest path and needs the adapter most.
     * It also switched fully off before the exact UDS twilight/absorption branch ended. This
     * gate changes no optical coefficient and still returns the unscaled night path below civil
     * twilight.</p>
     */
    static float daylightSupport(float sunElevation) {
        return smoothstep(-0.16f, 0.035f, sunElevation);
    }

    static float[] evaluateZenith(SolumAnalyticSkyState state) {
        float viewPath = airMass(1.0f);
        float cosine = clamp(state.sunDirection[1], -1.0f, 1.0f);
        float rayleighPhase = (float)(0.1875 * (1.0 + cosine * cosine) / PI);
        float g = clamp(state.udsCurrentMieAnisotropy, -0.99f, 0.99f);
        float g2 = g * g;
        float mieDenominator = (float)Math.pow(
            Math.max(1.0e-6f, 1.0f + g2 - 2.0f * g * cosine), 1.5);
        float miePhase = (float)(0.25 * (1.0 - g2)
            / Math.max(mieDenominator, 1.0e-5f) / PI);
        float sunPath = airMass(Math.max(0.001f, state.sunDirection[1] + 0.018f));
        float sunGate = smoothstep(-0.075f, 0.012f, state.sunDirection[1]);
        float twilight = smoothstep(-0.20f, 0.070f, state.sunDirection[1]);
        float[] result = new float[3];
        for (int channel = 0; channel < 3; channel++) {
            float betaR = finiteNonNegative(state.udsAtmosphereRayleighCoefficients[channel]);
            float betaM = finiteNonNegative(state.udsAtmosphereMieCoefficients[channel]);
            float betaO = finiteNonNegative(state.udsAtmosphereAbsorptionColor[channel])
                * finiteNonNegative(state.udsAtmosphereAbsorptionIntensity);
            float rayleighViewDepth = 8.0f * viewPath;
            float mieViewDepth = 1.2f * viewPath;
            float absorptionViewDepth = 15.0f * viewPath;
            float viewOpticalDepth = betaR * rayleighViewDepth
                + betaM * mieViewDepth + betaO * absorptionViewDepth;
            float viewTransmittance = (float)Math.exp(-viewOpticalDepth);
            float sunOpticalDepth = betaR * (8.0f * sunPath)
                + betaM * (1.2f * sunPath) + betaO * (15.0f * sunPath);
            float sunTransmittance = (float)Math.exp(-sunOpticalDepth) * sunGate;
            float sourceIntegral = betaR * (rayleighPhase * rayleighViewDepth)
                + betaM * (miePhase * mieViewDepth);
            float segmentAttenuation = (1.0f - viewTransmittance)
                / Math.max(viewOpticalDepth, 1.0e-5f);
            float incident = Math.max(sunTransmittance, 0.003f * twilight);
            result[channel] = finiteNonNegative(
                sourceIntegral * segmentAttenuation * incident);
        }
        return result;
    }

    private static float airMass(float elevationSin) {
        double y = clamp(elevationSin, 0.001f, 1.0f);
        double zenithDegrees = Math.acos(y) * (180.0 / PI);
        double denominator = y + 0.15 * Math.pow(
            Math.max(93.885 - zenithDegrees, 1.0e-6), -1.253);
        return (float)Math.min(38.0, 1.0 / denominator);
    }

    private static float luminance(float[] color) {
        if (color == null || color.length < 3) return 0.0f;
        return finiteNonNegative(color[0]) * 0.2126f
            + finiteNonNegative(color[1]) * 0.7152f
            + finiteNonNegative(color[2]) * 0.0722f;
    }

    private static float finiteNonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private static float smoothstep(float low, float high, float value) {
        float t = clamp((value - low) / (high - low), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static float lerp(float a, float b, float t) {
        return a + (b - a) * t;
    }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }
}
