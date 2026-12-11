package com.solum.engine.environment.p63;

/**
 * Exact public controls and scalar formulas from the verified UDS Aurora slice.
 *
 * <p>The Blueprint-default Aurora_Clouds payload is verified but is not yet bound to its exact
 * SOLUM material owner, and SOLUM has no UDS sky-sphere vertex-color horizon channel. The
 * evaluator therefore preserves exact controls and current-intensity math while exposing the
 * remaining Filament boundary in {@link #RUNTIME_STATUS}.</p>
 */
public final class SolumUdsAuroraValues {
    public static final String CONTROL_CONTRACT_STATUS =
        "VERIFIED_UDS_AURORA_CONTROLS_RANGES_CURRENT_INTENSITY_AND_MOBILE_DAG";
    public static final String RUNTIME_STATUS =
        "PARTIAL_UDS_AURORA_CURRENT_SOURCE_PREVIEW_TEXTURE"
        + "_EXACT_NIGHT_FILTER_APPROXIMATE_SKY_DIRECTION_HORIZON";
    public static final String SOURCE_CONTRACT_SHA256 =
        "f35458a3c751e9f43082b0f2c26cea51ecaa957891e69ebd338067e98ce7c928";

    public static final float DEFAULT_INTENSITY = 0.1199999973f;
    public static final float DEFAULT_DAYTIME_INTENSITY = 0.0f;
    public static final float DEFAULT_TEXTURE_SCALE = 1.0f;
    public static final float DEFAULT_SPEED = 0.15f;
    public static final float DEFAULT_SHAPE_CHANGE_SPEED = 2.0f;
    public static final float DEFAULT_PHASE = 1.0f;
    public static final float DEFAULT_LINE_EXPONENT = 15.0f;
    public static final float DEFAULT_MASK_EXPONENT = 3.5f;
    public static final float DEFAULT_MAX_SAMPLES = 14.0f;
    public static final float DEFAULT_SAMPLE_STEP_SIZE = 0.025f;
    public static final float DEFAULT_REFLECTION_BRIGHTNESS = 1.0f;

    public static final float[] DEFAULT_COLOR_1 = {
        0.6197919846f, 0.09113500267f, 0.3417440057f
    };
    public static final float[] DEFAULT_COLOR_2 = {
        0.1892170012f, 1.0f, 0.05019599944f
    };
    public static final float[] DEFAULT_COLOR_3 = {
        0.07003100216f, 0.3470070064f, 0.65625f
    };

    /** Exact default branch of the material Quality Switch; UE quality mapping remains open. */
    public static final float MATERIAL_DEFAULT_QUALITY_SCALE = 0.01700000092f;
    public static final float MOBILE_PAN_1_X = -0.01300000027f;
    public static final float MOBILE_PAN_1_Y = -0.009999999776f;
    public static final float MOBILE_PAN_2_X = -0.01999999955f;
    public static final float MOBILE_PAN_2_Y = 0.009999999776f;
    public static final float MASK_UV_SCALE = 0.02999999933f;
    public static final float MASK_PAN_X = -0.05699999866f;
    public static final float MASK_PAN_Y = 0.02999999933f;

    private SolumUdsAuroraValues() { }

    public static final class Input {
        public boolean enabled;
        public float intensity = DEFAULT_INTENSITY;
        public float daytimeIntensity = DEFAULT_DAYTIME_INTENSITY;
        public float textureScale = DEFAULT_TEXTURE_SCALE;
        public float speed = DEFAULT_SPEED;
        public float shapeChangeSpeed = DEFAULT_SHAPE_CHANGE_SPEED;
        public float phase = DEFAULT_PHASE;
        public float lineExponent = DEFAULT_LINE_EXPONENT;
        public float maskExponent = DEFAULT_MASK_EXPONENT;
        public float maxSamples = DEFAULT_MAX_SAMPLES;
        public float sampleStepSize = DEFAULT_SAMPLE_STEP_SIZE;
        public float reflectionBrightness = DEFAULT_REFLECTION_BRIGHTNESS;
        public final float[] color1 = DEFAULT_COLOR_1.clone();
        public final float[] color2 = DEFAULT_COLOR_2.clone();
        public final float[] color3 = DEFAULT_COLOR_3.clone();
        public float localOvercast01;
        public float combinedNightBrightness = 1.0f;
        public float cachedNightFilter;
    }

    public static final class Output {
        public boolean enabled;
        public float intensity;
        public float daytimeIntensity;
        public float cachedNightFilter;
        public float currentIntensity;
        public float textureScale;
        public float speed;
        public float shapeChangeSpeed;
        public float phase;
        public float lineExponent;
        public float maskExponent;
        public float maxSamples;
        public float sampleStepSize;
        public float reflectionBrightness;
        public final float[] color1 = new float[3];
        public final float[] color2 = new float[3];
        public final float[] color3 = new float[3];
        public String controlStatus = "NOT_EVALUATED";
        public String runtimeStatus = "NOT_EVALUATED";
    }

    public static Output evaluate(Input rawInput) {
        Output output = new Output();
        evaluate(rawInput, output);
        return output;
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("aurora_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        output.enabled = input.enabled;
        output.intensity = finiteClamp(input.intensity, 0.0f, 0.3f, DEFAULT_INTENSITY);
        output.daytimeIntensity = finiteClamp(
            input.daytimeIntensity, 0.0f, 5.0f, DEFAULT_DAYTIME_INTENSITY);
        output.textureScale = finiteClamp(
            input.textureScale, 0.1f, 3.0f, DEFAULT_TEXTURE_SCALE);
        output.speed = finiteClamp(input.speed, 0.0f, 1.0f, DEFAULT_SPEED);
        output.shapeChangeSpeed = finiteClamp(
            input.shapeChangeSpeed, 0.0f, 10.0f, DEFAULT_SHAPE_CHANGE_SPEED);
        // Source serializes no UI/clamp range for Aurora Phase.
        output.phase = finite(input.phase, DEFAULT_PHASE);
        output.lineExponent = finiteClamp(
            input.lineExponent, 3.0f, 25.0f, DEFAULT_LINE_EXPONENT);
        output.maskExponent = finiteClamp(
            input.maskExponent, 1.0f, 5.0f, DEFAULT_MASK_EXPONENT);
        output.maxSamples = finiteClamp(
            input.maxSamples, 4.0f, 30.0f, DEFAULT_MAX_SAMPLES);
        output.sampleStepSize = finiteClamp(
            input.sampleStepSize, 0.005f, 0.07f, DEFAULT_SAMPLE_STEP_SIZE);
        output.reflectionBrightness = finiteClamp(
            input.reflectionBrightness, 0.0f, 20.0f, DEFAULT_REFLECTION_BRIGHTNESS);
        copyFinite3(input.color1, DEFAULT_COLOR_1, output.color1);
        copyFinite3(input.color2, DEFAULT_COLOR_2, output.color2);
        copyFinite3(input.color3, DEFAULT_COLOR_3, output.color3);

        float localOvercast = finiteClamp(input.localOvercast01, 0.0f, 1.0f, 0.0f);
        float nightBrightness = Math.max(0.0f, finite(input.combinedNightBrightness, 1.0f));
        output.cachedNightFilter =
            finiteClamp(input.cachedNightFilter, 0.0f, 1.0f, 0.0f);
        float nightIntensity = output.intensity * nightBrightness;
        output.currentIntensity = output.enabled
            ? (1.0f - localOvercast)
                * lerp(output.daytimeIntensity, nightIntensity, output.cachedNightFilter)
            : 0.0f;

        output.controlStatus = CONTROL_CONTRACT_STATUS;
        output.runtimeStatus = RUNTIME_STATUS;
    }

    private static void copyFinite3(float[] source, float[] fallback, float[] output) {
        for (int i = 0; i < 3; i++) {
            float value = source != null && source.length > i ? source[i] : fallback[i];
            output[i] = finite(value, fallback[i]);
        }
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return Float.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }
}
