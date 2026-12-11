package com.solum.engine.environment.p63;

/** Revision-cached mobile aerial-transmittance LUT for the current UDS atmosphere coefficients. */
public final class SolumUdsAerialTransmittanceLut {
    public static final String STATUS =
        "SOURCE_SEMANTIC_MOBILE_ADAPTER_64X32_24_SAMPLE_SPHERICAL_AERIAL_LUT";
    public static final int WIDTH = 64;
    public static final int HEIGHT = 32;
    public static final int SAMPLE_COUNT = 24;
    public static final float MAX_DEPTH_KM = 160.0f;
    public static final float MIN_ELEVATION_SIN = -0.10f;
    public static final float MAX_ELEVATION_SIN = 1.0f;
    private static final double PLANET_RADIUS_KM = 6371.0;

    private SolumUdsAerialTransmittanceLut() { }

    /** Writes RGBA float texels without allocating; RGB is transmittance and A is one. */
    public static void fill(SolumAnalyticSkyState state, float[] rgba) {
        if (state == null || rgba == null || rgba.length < WIDTH * HEIGHT * 4) {
            throw new IllegalArgumentException("aerial_lut_arguments_missing");
        }
        float[] betaR = state.udsAtmosphereRayleighCoefficients;
        float[] betaM = state.udsAtmosphereMieCoefficients;
        float[] absorptionColor = state.udsAtmosphereAbsorptionColor;
        float absorptionIntensity = nonNegative(
            state.udsAtmosphereAbsorptionIntensity);
        int offset = 0;
        for (int y = 0; y < HEIGHT; y++) {
            float elevationSin = lerp(MIN_ELEVATION_SIN, MAX_ELEVATION_SIN,
                (y + 0.5f) / HEIGHT);
            double horizontal = Math.sqrt(Math.max(
                0.0, 1.0 - elevationSin * elevationSin));
            for (int x = 0; x < WIDTH; x++) {
                float normalizedDepth = (x + 0.5f) / WIDTH;
                float depthKm = depthKm(normalizedDepth);
                double stepKm = depthKm / SAMPLE_COUNT;
                double rayleighColumnKm = 0.0;
                double mieColumnKm = 0.0;
                double absorptionColumnKm = 0.0;
                for (int sample = 0; sample < SAMPLE_COUNT; sample++) {
                    double distanceKm = (sample + 0.5) * stepKm;
                    double px = horizontal * distanceKm;
                    double py = PLANET_RADIUS_KM + elevationSin * distanceKm;
                    double altitudeKm = Math.max(
                        Math.sqrt(px * px + py * py) - PLANET_RADIUS_KM, 0.0);
                    rayleighColumnKm += Math.exp(-altitudeKm / 8.0) * stepKm;
                    mieColumnKm += Math.exp(-altitudeKm / 1.2) * stepKm;
                    absorptionColumnKm += Math.max(
                        0.0, 1.0 - Math.abs(altitudeKm - 25.0) / 15.0) * stepKm;
                }
                for (int channel = 0; channel < 3; channel++) {
                    double opticalDepth = nonNegative(betaR[channel])
                        * rayleighColumnKm
                        + nonNegative(betaM[channel]) * mieColumnKm
                        + nonNegative(absorptionColor[channel])
                            * absorptionIntensity * absorptionColumnKm;
                    rgba[offset++] = finiteUnit((float)Math.exp(
                        -Math.max(0.0, opticalDepth)));
                }
                rgba[offset++] = 1.0f;
            }
        }
    }

    /** Log depth gives near-Cloud precision while retaining the verified 100+ km horizon span. */
    public static float depthKm(float normalized) {
        float u = clamp(normalized, 0.0f, 1.0f);
        return (float)(Math.exp(Math.log1p(MAX_DEPTH_KM) * u) - 1.0);
    }

    public static float depthUv(float depthKm) {
        float depth = clamp(depthKm, 0.0f, MAX_DEPTH_KM);
        return (float)(Math.log1p(depth) / Math.log1p(MAX_DEPTH_KM));
    }

    private static float nonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private static float finiteUnit(float value) {
        return Float.isFinite(value) ? clamp(value, 0.0f, 1.0f) : 0.0f;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }
}
