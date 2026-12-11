package com.solum.engine.environment.p63;

/**
 * One typed linear-HDR input boundary for the UDS Cloud volume adapter.
 *
 * <p>UDS directional component colours/intensities, exact component scattered-luminance scales
 * and the selected SOLUM diffuse-SkyLight adapter remain distinct evidence owners. Combining them
 * here makes their effective shader inputs observable without claiming UE/Filament numerical
 * radiance equivalence. Density, phase, extinction, emissive and exposure remain separate.</p>
 */
public final class SolumUdsCloudRadianceValues {
    public static final String CONTRACT_STATUS =
        "SOURCE_SEMANTIC_LINEAR_HDR_CLOUD_RADIANCE_ADAPTER"
            + "_DIRECT_AMBIENT_EMISSIVE_SEPARATE_DEVICE_PENDING";

    public static final class Input {
        public final float[] sunColor = {1.0f, 1.0f, 1.0f};
        public final float[] moonColor = {1.0f, 1.0f, 1.0f};
        public final float[] sunScatteredScale = {1.0f, 1.0f, 1.0f};
        public final float[] moonScatteredScale = {1.0f, 1.0f, 1.0f};
        public final float[] ambientIrradiance = new float[3];
        public float sunIntensity;
        public float moonIntensity;
    }

    public static final class Output {
        public final float[] sunIncidentRadiance = new float[3];
        public final float[] moonIncidentRadiance = new float[3];
        public final float[] ambientIrradiance = new float[3];
        public String status = "NOT_EVALUATED";
    }

    public static void evaluate(Input input, Output output) {
        if (input == null || output == null) {
            throw new IllegalArgumentException("cloud_radiance_arguments_missing");
        }
        float sunIntensity = nonNegative(input.sunIntensity);
        float moonIntensity = nonNegative(input.moonIntensity);
        for (int channel = 0; channel < 3; channel++) {
            output.sunIncidentRadiance[channel] =
                nonNegative(input.sunColor[channel])
                    * nonNegative(input.sunScatteredScale[channel])
                    * sunIntensity;
            output.moonIncidentRadiance[channel] =
                nonNegative(input.moonColor[channel])
                    * nonNegative(input.moonScatteredScale[channel])
                    * moonIntensity;
            output.ambientIrradiance[channel] =
                nonNegative(input.ambientIrradiance[channel]);
        }
        output.status = CONTRACT_STATUS;
    }

    private static float nonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private SolumUdsCloudRadianceValues() { }
}
