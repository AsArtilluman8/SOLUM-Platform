package com.solum.engine.environment.p63;

/** Exact UDS and pinned UE 5.5 transport inputs for the Cloud V3 renderer boundary. */
public final class SolumUdsCloudTransportValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CLOUD_TRANSPORT_UE55_METRE_X2_SHADOW_ADAPTER";
    public static final String SOURCE_CONTRACT_SHA256 =
        SolumUdsCloudValues.SOURCE_CONTRACT_SHA256;
    public static final String UE55_SOURCE_COMMIT =
        SolumUdsCloudOpticalValues.UE55_SOURCE_COMMIT;

    public static final float DEFAULT_SHADOW_SAMPLE_SCALE = 0.4f;
    public static final float DEFAULT_CINEMATIC_SHADOW_SAMPLE_SCALE = 0.6f;
    public static final float DEFAULT_SHADOW_TRACING_DISTANCE_KM = 0.5f;
    public static final float DEFAULT_STOP_TRACING_TRANSMITTANCE = 0.005f;
    public static final float LOW_MATERIAL_QUALITY_SCALE = 0.8f;
    public static final float MEDIUM_MATERIAL_QUALITY_SCALE = 0.9f;
    public static final float HIGH_MATERIAL_QUALITY_SCALE = 1.0f;
    public static final float EPIC_MATERIAL_QUALITY_SCALE = 1.15f;
    public static final int UE_BASE_SHADOW_RAY_SAMPLE_COUNT = 10;

    public static final class Input {
        public float sourceExtinctionScale = SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
        public float volumetricCloudsScale = SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE;
        public float cloudCoverageAfterPainting =
            SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f);
        public float cachedSunVectorZ = -1.0f;
        public float cachedMoonVectorZ;
        public float shadowSampleScale = DEFAULT_SHADOW_SAMPLE_SCALE;
        public float cinematicShadowSampleScale = DEFAULT_CINEMATIC_SHADOW_SAMPLE_SCALE;
        public float shadowTracingDistanceKm = DEFAULT_SHADOW_TRACING_DISTANCE_KM;
        public String materialQuality = "Medium";
        public boolean cinematicRuntime;
        public boolean cinematicUseHigher = true;
    }

    public static final class Output {
        public float sourceExtinctionScale;
        public float extinctionScalePerMeter;
        public float materialQualityScale;
        public float shadowSampleScale;
        public int shadowSampleCount;
        public float shadowTracingDistanceKm;
        public float stopTracingTransmittance = DEFAULT_STOP_TRACING_TRANSMITTANCE;
        public String formulaStatus = "NOT_EVALUATED";
    }

    public static void evaluate(Input rawInput, Output out) {
        if (out == null) throw new IllegalArgumentException("cloud_transport_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        float volumetricScale = finiteClamp(
            input.volumetricCloudsScale, 0.05f, 5.0f,
            SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE);
        out.sourceExtinctionScale = finiteClamp(
            input.sourceExtinctionScale, 0.1f, 25.0f,
            SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE);
        out.extinctionScalePerMeter =
            out.sourceExtinctionScale / volumetricScale;

        out.materialQualityScale = materialQualityScale(input.materialQuality);
        float normalShadowScale = finiteClamp(
            input.shadowSampleScale, 0.05f, 8.0f,
            DEFAULT_SHADOW_SAMPLE_SCALE) * out.materialQualityScale;
        float cinematicShadowScale = finiteClamp(
            input.cinematicShadowSampleScale, 0.05f, 8.0f,
            DEFAULT_CINEMATIC_SHADOW_SAMPLE_SCALE);
        out.shadowSampleScale = input.cinematicRuntime
            ? (input.cinematicUseHigher
                ? Math.max(normalShadowScale, cinematicShadowScale)
                : cinematicShadowScale)
            : normalShadowScale;
        // UE stores ShadowSampleCountMax as int32 after calculating the float expression.
        out.shadowSampleCount = Math.max(2,
            (int)(UE_BASE_SHADOW_RAY_SAMPLE_COUNT * out.shadowSampleScale));

        float coverage = finiteClamp(
            input.cloudCoverageAfterPainting, 0.0f, 3.0f,
            SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f));
        float coverageAlpha = mapRangeClamped(
            coverage, 1.3f, 2.0f, 0.0f, 1.0f);
        coverageAlpha *= coverageAlpha;

        float sunZ = finite(input.cachedSunVectorZ, 0.0f);
        float moonZ = finite(input.cachedMoonVectorZ, 0.0f);
        float activeHeight = lerp(Math.abs(sunZ), Math.abs(moonZ),
            mapRangeClamped(sunZ, 0.0f, 0.1f, 0.0f, 1.0f));
        float elevation = mapRangeClamped(
            clamp(activeHeight, 0.15f, 1.0f),
            0.15f, 0.75f, 0.0f, 1.0f);
        float lowCoverageFactor = lerp(1.0f, 0.25f, elevation);
        float highCoverageFactor = lerp(3.0f, 0.35f, elevation);
        float distanceFactor = lerp(
            lowCoverageFactor, highCoverageFactor, coverageAlpha);
        float sourceDistanceKm = finiteClamp(
            input.shadowTracingDistanceKm, 0.0f, 3.0f,
            DEFAULT_SHADOW_TRACING_DISTANCE_KM);
        // UDS current-distance graph, followed by UE renderer's FMath::Max(0.1 km) boundary.
        out.shadowTracingDistanceKm = Math.max(
            0.1f, sourceDistanceKm * volumetricScale * distanceFactor);
        out.stopTracingTransmittance = DEFAULT_STOP_TRACING_TRANSMITTANCE;
        out.formulaStatus = CONTRACT_STATUS;
    }

    public static float materialQualityScale(String quality) {
        if ("Low".equals(quality)) return LOW_MATERIAL_QUALITY_SCALE;
        if ("Medium".equals(quality)) return MEDIUM_MATERIAL_QUALITY_SCALE;
        if ("Epic".equals(quality)) return EPIC_MATERIAL_QUALITY_SCALE;
        return HIGH_MATERIAL_QUALITY_SCALE;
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

    private static float finiteClamp(
            float value, float min, float max, float fallback) {
        return clamp(finite(value, fallback), min, max);
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private SolumUdsCloudTransportValues() { }
}
