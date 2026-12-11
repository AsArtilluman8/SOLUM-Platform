package com.solum.engine.environment.p63;

/** Exact UDS v9.4 view-sampling and max-trace writers plus one explicit mobile cap. */
public final class SolumUdsCloudViewSamplingValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CURRENT_VIEW_SAMPLE_SCALE_AND_MAX_TRACE_DISTANCE"
            + "_CLOSE_VIEW_RATIO_AND_VOLRT_MODE"
            + "_UE_5_5_DISTANCE_PROPORTIONAL_SAMPLES"
            + "_SOLUM_PRIMARY_SEARCH_CAP_192_LIGHT_INTEGRATION_25_DEVICE_PENDING";
    public static final String SOURCE_CONTRACT_SHA256 =
        "03781719385187a76e9176f7a877862aa2c3f3d6f2a3d5ae4195270393827586";
    public static final String CURRENT_VIEW_SAMPLE_SCALE_GRAPH_SHA256 =
        "b950d68458568edac5aa839f0973da1b5ca5867a0c54ef03499e404febb05b8e";
    public static final String CURRENT_MAX_TRACE_DISTANCE_GRAPH_SHA256 =
        "51da81c5d71b381bd1379e8657568f21ef34e478cc84219239f2081ef7deb863";

    public static final float DEFAULT_VIEW_SAMPLE_SCALE_DAY = 2.2f;
    public static final float DEFAULT_VIEW_SAMPLE_SCALE_NIGHT = 1.7f;
    public static final float DEFAULT_INSIDE_SAMPLE_SCALE = 2.0f;
    public static final float DEFAULT_OVERCAST_SAMPLE_SCALE = 0.7f;
    public static final float DEFAULT_INSIDE_MAX_TRACE_DISTANCE_KM = 6.0f;
    public static final float DEFAULT_OUTSIDE_MAX_TRACE_DISTANCE_KM = 20.0f;
    public static final float DEFAULT_CINEMATIC_SAMPLE_SCALE = 25.0f;
    public static final float DEFAULT_CINEMATIC_MAX_TRACE_DISTANCE_KM = 20.0f;
    public static final float UE_BASE_VIEW_RAY_SAMPLE_COUNT = 96.0f;
    /** Exact UDS CDO/default and UI range for `Close View Sample Ratio`. */
    public static final float DEFAULT_CLOSE_VIEW_SAMPLE_RATIO = 2.0f;
    public static final float MIN_CLOSE_VIEW_SAMPLE_RATIO = 0.0f;
    public static final float MAX_CLOSE_VIEW_SAMPLE_RATIO = 6.0f;
    /** Exact UDS zero-value/default enum: Fidelity + Performance. */
    public static final int DEFAULT_VOLUMETRIC_RENDERING_MODE = 0;
    public static final float UE_MIN_SAMPLE_COUNT = 2.0f;
    /**
     * Two UE base sample budgets cover the current non-cinematic one-layer UDS request while
     * remaining an explicit mobile ceiling. The expensive occupied-sample light integration has
     * its own 25-sample cap; this value only removes coarse empty-space search at grazing angles.
     */
    public static final float SOLUM_MOBILE_SAMPLE_COUNT_CAP =
        UE_BASE_VIEW_RAY_SAMPLE_COUNT * 2.0f;

    private SolumUdsCloudViewSamplingValues() { }

    /** Version-bound labels from owned UDS 9.4 `UDS_VolRT_Mode.uasset`. */
    public static String renderingModeLabel(int rawMode) {
        switch (clampRenderingMode(rawMode)) {
            case 1: return "Mesh Intersections + Fast Movement + Performance";
            case 2: return "Mesh Intersections + Fast Movement + Fidelity";
            case 3: return "Full Cinematic Quality";
            default: return "Fidelity + Performance";
        }
    }

    public static int clampRenderingMode(int rawMode) {
        return Math.max(0, Math.min(3, rawMode));
    }

    public static final class Input {
        public float cachedSunVectorZ;
        public float localCloudCoverage;
        public float cameraCloudLayerNormalizedHeight;
        public boolean twoLayers;
        public float firstLayerHeightKm = 0.7f;
        public float distanceBetweenLayersKm;
        public float volumetricCloudsScale = 1.0f;
        public float closeViewSampleRatio = DEFAULT_CLOSE_VIEW_SAMPLE_RATIO;
        public int volumetricRenderingMode = DEFAULT_VOLUMETRIC_RENDERING_MODE;
        public String materialQuality = "High Experimental";
        public boolean cinematicProjectMode;
    }

    public static final class Output {
        public float insideOutsideCloudLayer;
        public float currentViewSampleScale;
        public float requestedViewSampleCountMax;
        public float distanceToSampleMaxCountKm;
        public float currentMaxTraceDistanceKm;
        public float mobileSampleCountCap;
        public int volumetricRenderingMode;
        public String volumetricRenderingModeLabel = renderingModeLabel(
            DEFAULT_VOLUMETRIC_RENDERING_MODE);
        public String renderingModeAdapterStatus = "NOT_EVALUATED";
        public String formulaStatus = "NOT_EVALUATED";
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("cloud_sampling_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        output.insideOutsideCloudLayer = insideOutsideCloudLayer(
            input.cameraCloudLayerNormalizedHeight, input.twoLayers,
            input.firstLayerHeightKm, input.distanceBetweenLayersKm);

        float dayNightAlpha = mapRangeClamped(
            finite(input.cachedSunVectorZ, 0.0f), 0.05f, 0.10f, 0.0f, 1.0f);
        float dayNightScale = lerp(
            DEFAULT_VIEW_SAMPLE_SCALE_DAY, DEFAULT_VIEW_SAMPLE_SCALE_NIGHT,
            dayNightAlpha) * 0.85f;
        float overcastScale = mapRangeClamped(
            finite(input.localCloudCoverage, 0.0f), 1.9f, 2.2f,
            1.0f, DEFAULT_OVERCAST_SAMPLE_SCALE);
        float insideScale = lerp(
            DEFAULT_INSIDE_SAMPLE_SCALE, 1.0f, output.insideOutsideCloudLayer);
        float qualityScale = materialQualityScale(input.materialQuality);
        float twoLayerScale = input.twoLayers ? 1.5f : 1.0f;
        float realtimeScale = dayNightScale * overcastScale * insideScale
            * qualityScale * twoLayerScale;
        output.currentViewSampleScale = input.cinematicProjectMode
            ? Math.max(realtimeScale, DEFAULT_CINEMATIC_SAMPLE_SCALE)
            : realtimeScale;
        output.requestedViewSampleCountMax =
            UE_BASE_VIEW_RAY_SAMPLE_COUNT * output.currentViewSampleScale;
        // Exact UDS Static Properties - Volumetric Clouds graph writes
        // r.VolumetricCloud.DistanceToSampleMaxCount = Close View Sample Ratio
        // * Volumetric Clouds Scale. SOLUM consumes the same distance in kilometres.
        output.distanceToSampleMaxCountKm = Math.max(0.0f,
            finiteClamp(input.closeViewSampleRatio,
                MIN_CLOSE_VIEW_SAMPLE_RATIO, MAX_CLOSE_VIEW_SAMPLE_RATIO,
                DEFAULT_CLOSE_VIEW_SAMPLE_RATIO)
                * finiteClamp(input.volumetricCloudsScale,
                    0.001f, 100.0f, 1.0f));
        output.volumetricRenderingMode = clampRenderingMode(
            input.volumetricRenderingMode);
        output.volumetricRenderingModeLabel = renderingModeLabel(
            output.volumetricRenderingMode);
        // UDS chooses UE's Volumetric Render Target mode. SOLUM currently has a distinct
        // quarter-trace/half-res mobile adapter, so requested source mode is reported but is
        // never falsely labelled as the actual UE renderer.
        output.renderingModeAdapterStatus =
            "SOURCE_REQUEST_" + output.volumetricRenderingMode
                + "_SOLUM_QUARTER_TRACE_HALF_RESOLVE_ADAPTER";

        float realtimeMaxTraceKm = lerp(
            DEFAULT_INSIDE_MAX_TRACE_DISTANCE_KM,
            DEFAULT_OUTSIDE_MAX_TRACE_DISTANCE_KM,
            output.insideOutsideCloudLayer);
        float selectedMaxTraceKm = input.cinematicProjectMode
            ? DEFAULT_CINEMATIC_MAX_TRACE_DISTANCE_KM : realtimeMaxTraceKm;
        output.currentMaxTraceDistanceKm = selectedMaxTraceKm
            * finiteClamp(input.volumetricCloudsScale, 0.001f, 100.0f, 1.0f);
        output.mobileSampleCountCap = SOLUM_MOBILE_SAMPLE_COUNT_CAP;
        output.formulaStatus = CONTRACT_STATUS;
    }

    /** Exact one-layer branch and exact shared-layer normalization from UDS. */
    static float insideOutsideCloudLayer(float normalizedHeight, boolean twoLayers,
                                         float firstLayerHeightKm,
                                         float distanceBetweenLayersKm) {
        float localHeight = clamp(finite(normalizedHeight, 0.0f), 0.0f, 1.0f);
        if (twoLayers) {
            float baseHeight = finiteClamp(firstLayerHeightKm,
                0.0035f, 7.0f, 0.7f);
            float distance = finiteClamp(distanceBetweenLayersKm,
                0.0f, 2.0f, 0.0f);
            float layerRatio = (distance + baseHeight * 2.0f)
                / Math.max(baseHeight * 2.0f, 1.0e-6f);
            localHeight = clamp(fraction(localHeight * 2.0f) * layerRatio,
                0.0f, 1.0f);
        }
        float distanceFromLayerMiddle = Math.abs(
            (float)Math.pow(localHeight, 0.3f) - 0.5f);
        return mapRangeClamped(distanceFromLayerMiddle,
            0.3f, 0.5f, 0.0f, 1.0f);
    }

    static float requestedSampleCountForRay(
            float requestedMax, float shellDepthKm, float distanceToSampleMaxCountKm) {
        float count = requestedMax * clamp(shellDepthKm
            / Math.max(distanceToSampleMaxCountKm, 0.0001f), 0.0f, 1.0f);
        return Math.min(SOLUM_MOBILE_SAMPLE_COUNT_CAP,
            Math.max(UE_MIN_SAMPLE_COUNT, count));
    }

    private static float materialQualityScale(String quality) {
        if ("Low".equals(quality)) return 0.8f;
        if ("Medium".equals(quality)) return 0.9f;
        if ("Epic".equals(quality)) return 1.15f;
        return 1.0f;
    }

    private static float fraction(float value) {
        return value - (float)Math.floor(value);
    }

    private static float mapRangeClamped(
            float value, float inA, float inB, float outA, float outB) {
        return lerp(outA, outB, clamp((value - inA) / (inB - inA), 0.0f, 1.0f));
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return clamp(finite(value, fallback), min, max);
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
