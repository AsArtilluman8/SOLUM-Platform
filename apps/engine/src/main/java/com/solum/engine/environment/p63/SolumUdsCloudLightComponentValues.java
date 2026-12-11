package com.solum.engine.environment.p63;

/** Exact UDS v9.4 Cloud light-component values plus the labelled Filament SkyLight bridge. */
public final class SolumUdsCloudLightComponentValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_9_4_DIRECTIONAL_CLOUD_SCATTERED_LUMINANCE_SCALE"
            + "_SOLUM_ONE_BAND_SKYLIGHT_DIFFUSE_ADAPTER_DEVICE_PENDING";
    public static final String ULTRA_DYNAMIC_SKY_SOURCE_SHA256 =
        "9e4611e17c55387e892083e7e009ea613c75980582ef469462a9d973d4f9c760";
    public static final String SUN_COMPONENT_RAW_SHA256 =
        "9b286d5c99039fe258e3231418fb30596231538e80db63528468a14682dbdb29";
    public static final String MOON_COMPONENT_RAW_SHA256 =
        "a95ebe66ce66ef9a3cfbf011b583e78d9ad1bcda3ea08e14ed483e97ca1e0564";

    public static final float[] SUN_CLOUD_SCATTERED_LUMINANCE_SCALE = {
        2.694999933242798f, 2.963334083557129f, 3.5f
    };
    public static final float[] MOON_CLOUD_SCATTERED_LUMINANCE_SCALE = {
        2.1875009536743164f, 2.458332061767578f, 3.0f
    };

    public static final class Output {
        public final float[] sunScatteredLuminanceScale = new float[3];
        public final float[] moonScatteredLuminanceScale = new float[3];
        public final float[] distantSkyLight = new float[3];
        public String status = "NOT_EVALUATED";
    }

    /**
     * UE applies the directional scales to atmospheric-light illuminance inside
     * VolumetricCloud.usf. Filament has no UE real-time SkyLight capture for this custom pass, so
     * SOLUM reuses its single dynamic-diffuse owner as a separately labelled distant-light term.
     */
    public static void evaluate(float[] diffuseRgb, float diffuseIntensity, Output output) {
        if (diffuseRgb == null || diffuseRgb.length < 3 || output == null) {
            throw new IllegalArgumentException("cloud_light_component_arguments_missing");
        }
        float intensity = nonNegativeFinite(diffuseIntensity);
        for (int channel = 0; channel < 3; channel++) {
            output.sunScatteredLuminanceScale[channel] =
                SUN_CLOUD_SCATTERED_LUMINANCE_SCALE[channel];
            output.moonScatteredLuminanceScale[channel] =
                MOON_CLOUD_SCATTERED_LUMINANCE_SCALE[channel];
            output.distantSkyLight[channel] =
                nonNegativeFinite(diffuseRgb[channel]) * intensity;
        }
        output.status = CONTRACT_STATUS;
    }

    private static float nonNegativeFinite(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private SolumUdsCloudLightComponentValues() { }
}
