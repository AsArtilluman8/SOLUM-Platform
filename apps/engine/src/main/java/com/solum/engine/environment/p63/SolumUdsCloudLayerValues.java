package com.solum.engine.environment.p63;

/** Exact default/no-painted-target UDS second volumetric Cloud layer writer. */
public final class SolumUdsCloudLayerValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CLOUD_LAYER2_NO_TARGET_WRITERS";
    public static final String PAINT_STATUS =
        "FAIL_CLOSED_EXTERNAL_LAYER2_PAINT_TARGET_UNAVAILABLE";
    public static final String SOURCE_CONTRACT_SHA256 =
        "03781719385187a76e9176f7a877862aa2c3f3d6f2a3d5ae4195270393827586";

    public static final boolean DEFAULT_TWO_LAYERS = false;
    public static final float DEFAULT_DISTANCE_BETWEEN_LAYERS_KM = 0.0f;
    public static final float DEFAULT_LAYER2_CLOUD_SCALE_X = 0.6000000238418579f;
    public static final float DEFAULT_LAYER2_CLOUD_SCALE_Y = 1.399999976158142f;
    public static final float DEFAULT_LAYER2_COVERAGE_SCALE = 1.0f;
    public static final float DEFAULT_LAYER2_MIP_OFFSET = 1.0f;
    public static final float DEFAULT_LAYER2_EXTINCTION_SCALE =
        0.05000000074505806f;
    private static final float DEFAULT_FIRST_LAYER_HEIGHT_KM = 0.7f;

    private SolumUdsCloudLayerValues() { }

    public static final class Input {
        public boolean twoLayers = DEFAULT_TWO_LAYERS;
        public float firstLayerHeightKm = DEFAULT_FIRST_LAYER_HEIGHT_KM;
        public float globalCoverage03;
        public float distanceBetweenLayersKm = DEFAULT_DISTANCE_BETWEEN_LAYERS_KM;
        public float layer2CloudScaleX = DEFAULT_LAYER2_CLOUD_SCALE_X;
        public float layer2CloudScaleY = DEFAULT_LAYER2_CLOUD_SCALE_Y;
        public float layer2CoverageScale = DEFAULT_LAYER2_COVERAGE_SCALE;
        public float layer2MipOffset = DEFAULT_LAYER2_MIP_OFFSET;
        public float layer2ExtinctionScale = DEFAULT_LAYER2_EXTINCTION_SCALE;
    }

    public static final class Output {
        public boolean twoLayers;
        public float firstLayerHeightKm;
        public float totalLayerHeightKm;
        public float distanceBetweenLayersKm;
        public float layerScale;
        public float layer2CloudScaleX;
        public float layer2CloudScaleY;
        public float layer2CoverageScale;
        public float layer2Coverage03;
        public float layer2Density;
        public float layer2MipOffset;
        public float layer2ExtinctionScale;
        public float viewSampleScaleMultiplier;
        public String formulaStatus = "NOT_EVALUATED";
        public String paintStatus = PAINT_STATUS;
    }

    public static Output evaluate(Input input) {
        Output out = new Output();
        evaluate(input, out);
        return out;
    }

    public static void evaluate(Input rawInput, Output out) {
        if (out == null) throw new IllegalArgumentException("cloud_layer2_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;
        out.twoLayers = input.twoLayers;
        out.firstLayerHeightKm = finiteClamp(input.firstLayerHeightKm,
            0.0035f, 7.0f, DEFAULT_FIRST_LAYER_HEIGHT_KM);
        out.distanceBetweenLayersKm = finiteClamp(input.distanceBetweenLayersKm,
            0.0f, 2.0f, DEFAULT_DISTANCE_BETWEEN_LAYERS_KM);
        out.totalLayerHeightKm = out.twoLayers
            ? out.firstLayerHeightKm * 2.0f + out.distanceBetweenLayersKm
            : out.firstLayerHeightKm;

        // UDS `Volumetric Cloud Layer Scale`. The one-layer value is not consumed by the
        // material's disabled TwoLayers static branch, but keeping it exact makes diagnostics
        // and transitions deterministic.
        float numerator = out.firstLayerHeightKm * (out.twoLayers ? 2.0f : 1.0f)
            + (out.twoLayers ? out.distanceBetweenLayersKm : 0.0f);
        out.layerScale = numerator / Math.max(out.firstLayerHeightKm * 2.0f, 1.0e-6f);

        out.layer2CloudScaleX = finiteClamp(input.layer2CloudScaleX,
            0.001f, 2.0f, DEFAULT_LAYER2_CLOUD_SCALE_X);
        out.layer2CloudScaleY = finiteClamp(input.layer2CloudScaleY,
            0.001f, 2.0f, DEFAULT_LAYER2_CLOUD_SCALE_Y);
        out.layer2CoverageScale = finiteClamp(input.layer2CoverageScale,
            -3.0f, 3.0f, DEFAULT_LAYER2_COVERAGE_SCALE);
        float globalCoverage03 = finiteClamp(input.globalCoverage03,
            0.0f, 3.0f, 0.0f);
        out.layer2Coverage03 = out.layer2CoverageScale > 0.0f
            ? globalCoverage03 * out.layer2CoverageScale
            : -out.layer2CoverageScale;
        float lowCoverageCorrection = mapRangeClamped(out.layer2Coverage03,
            0.0f, 0.2f, 0.2f, 0.0f);
        out.layer2Density = clamp(
            (out.layer2Coverage03 - lowCoverageCorrection) * 1.15f,
            -0.2f, 3.0f);
        out.layer2MipOffset = finiteClamp(input.layer2MipOffset,
            0.0f, 5.0f, DEFAULT_LAYER2_MIP_OFFSET);
        out.layer2ExtinctionScale = finiteClamp(input.layer2ExtinctionScale,
            0.0f, 2.0f, DEFAULT_LAYER2_EXTINCTION_SCALE);
        // Exact `Current View Sample Scale` second-layer factor. SOLUM retains its bounded
        // mobile loop cap and reports this request separately; it does not allocate another pass.
        out.viewSampleScaleMultiplier = out.twoLayers ? 1.5f : 1.0f;
        out.formulaStatus = CONTRACT_STATUS;
        out.paintStatus = PAINT_STATUS;
    }

    private static float mapRangeClamped(
            float value, float inA, float inB, float outA, float outB) {
        float alpha = clamp((value - inA) / (inB - inA), 0.0f, 1.0f);
        return outA + (outB - outA) * alpha;
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return clamp(Float.isFinite(value) ? value : fallback, min, max);
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
