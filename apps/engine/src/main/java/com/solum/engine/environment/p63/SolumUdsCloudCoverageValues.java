package com.solum.engine.environment.p63;

/**
 * One CPU owner for the verified UDS {@code Update Common Derivatives} Cloud coverage slice.
 *
 * <p>The active volumetric, no-paint-target branch is exact. A caller may also provide an
 * externally evaluated, verified Cloud Paint sample; this class deliberately does not invent the
 * missing 32x32 cell storage or UDW weather owner. Filament world Y metres are converted to the UE
 * camera-Z kilometre domain before evaluating the source formulas.</p>
 */
public final class SolumUdsCloudCoverageValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_COMMON_DERIVATIVES_ACTIVE_VOLUMETRIC";
    public static final String DEFAULT_UNPAINTED_STATUS =
        "VERIFIED_NO_TARGET_BRANCH_SOLUM_STAGE_TARGET_ABSENT";
    public static final String VERIFIED_PAINT_SAMPLE_STATUS =
        "VERIFIED_CALLER_PROVIDED_CLOUD_PAINT_SAMPLE";
    public static final String PAINT_SAMPLE_MISSING_STATUS =
        "PARTIAL_PAINT_TARGET_ACTIVE_SAMPLE_MISSING_FAIL_CLOSED_TO_GLOBAL";
    public static final String SOURCE_CONTRACT_SHA256 =
        "03781719385187a76e9176f7a877862aa2c3f3d6f2a3d5ae4195270393827586";
    public static final String COVERAGE_03_GRAPH_SHA256 =
        "71161f9450f23e11c1de535dc64da2ca7c6ebe1bc65ca5e0b42432e15a33d4f7";
    public static final String LOCAL_COVERAGE_GRAPH_SHA256 =
        "29b3d20b0f446347fd2ac6e9404172a150fdc66180bbcacf6cbc8edb621c0de0";
    public static final String COMMON_DERIVATIVES_GRAPH_SHA256 =
        "3eae6e97aee8b90689a6a677f00dda73be2506c50eb1f55b18ca326858383f60";
    public static final String CAMERA_DERIVATIVES_GRAPH_SHA256 =
        "a4089309d420adac688313c63274dbad5d8e0d9570a05c4484552005727b0540";

    /** Exact UDS CDO value and public UI range 0..1. */
    public static final float DEFAULT_PAINTED_COVERAGE_AFFECTS_GLOBAL_VALUES = 0.85f;

    private SolumUdsCloudCoverageValues() { }

    public static final class Input {
        public float cloudCoverage = SolumUdsCloudValues.DEFAULT_COVERAGE;
        /** SOLUM/Filament world-up position in metres. */
        public float cameraWorldYMetres = 1.6f;
        public float cloudBottomAltitudeKm =
            SolumUdsCloudValues.DEFAULT_BOTTOM_ALTITUDE_KM;
        public float cloudLayerHeightScale =
            SolumUdsCloudValues.DEFAULT_LAYER_HEIGHT_SCALE;
        public float volumetricCloudsScale =
            SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE;
        public boolean cloudCoverageTargetInUse;
        public boolean verifiedPaintSampleAvailable;
        /** Source-equivalent result of Apply Effect to Cloud Coverage Value, in UDS 0..3 units. */
        public float paintedCloudCoverageSample;
        public float paintedCoverageAffectsGlobalValues =
            DEFAULT_PAINTED_COVERAGE_AFFECTS_GLOBAL_VALUES;
    }

    public static final class Output {
        public float globalCoverage03;
        public float cloudCoverageAfterPainting;
        public float cameraCloudLayerNormalizedHeight;
        public float heightMultiplier;
        public float localCloudCoverage;
        public float globalOvercast01;
        public float localOvercast01;
        public boolean paintBranchResolved;
        public String formulaStatus = "NOT_EVALUATED";
        public String paintStatus = "NOT_EVALUATED";
    }

    public static Output evaluate(Input rawInput) {
        Output output = new Output();
        evaluate(rawInput, output);
        return output;
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("cloud_coverage_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        output.globalCoverage03 = SolumUdsCloudValues.coverage03(input.cloudCoverage);
        float bottomKm = SolumUdsCloudValues.currentCloudBottomAltitudeKm(
            input.cloudBottomAltitudeKm);
        float topKm = bottomKm + SolumUdsCloudValues.currentCloudLayerHeightKm(
            input.cloudLayerHeightScale, input.volumetricCloudsScale);
        float cameraHeightKm = finite(input.cameraWorldYMetres, 1.6f) * 0.001f;
        output.cameraCloudLayerNormalizedHeight = mapRangeClamped(
            cameraHeightKm, bottomKm, topKm, 0.0f, 1.0f);
        output.heightMultiplier = mapRangeClamped(
            output.cameraCloudLayerNormalizedHeight, 0.2f, 1.0f, 1.0f, 0.0f);

        float localCoverageBase = output.globalCoverage03;
        if (!input.cloudCoverageTargetInUse) {
            output.cloudCoverageAfterPainting = output.globalCoverage03;
            output.paintBranchResolved = true;
            output.paintStatus = DEFAULT_UNPAINTED_STATUS;
        } else if (input.verifiedPaintSampleAvailable
                && Float.isFinite(input.paintedCloudCoverageSample)) {
            output.cloudCoverageAfterPainting = clamp(
                input.paintedCloudCoverageSample, 0.0f, 3.0f);
            float paintInfluence = finiteClamp(
                input.paintedCoverageAffectsGlobalValues, 0.0f, 1.0f,
                DEFAULT_PAINTED_COVERAGE_AFFECTS_GLOBAL_VALUES);
            localCoverageBase = lerp(
                output.globalCoverage03, output.cloudCoverageAfterPainting, paintInfluence);
            output.paintBranchResolved = true;
            output.paintStatus = VERIFIED_PAINT_SAMPLE_STATUS;
        } else {
            // The source's external Cloud Paint field is not available. Preserve the exact
            // unpainted value and expose the unresolved branch instead of sampling stale/fake data.
            output.cloudCoverageAfterPainting = output.globalCoverage03;
            output.paintBranchResolved = false;
            output.paintStatus = PAINT_SAMPLE_MISSING_STATUS;
        }

        output.localCloudCoverage = localCoverageBase * output.heightMultiplier;
        output.globalOvercast01 = mapRangeClamped(
            output.globalCoverage03, 1.2f, 2.1f, 0.0f, 1.0f);
        output.localOvercast01 = mapRangeClamped(
            output.localCloudCoverage, 1.2f, 2.1f, 0.0f, 1.0f);
        output.formulaStatus = CONTRACT_STATUS;
    }

    private static float mapRangeClamped(float value, float inA, float inB,
                                         float outA, float outB) {
        float alpha = clamp((value - inA) / (inB - inA), 0.0f, 1.0f);
        return outA + (outB - outA) * alpha;
    }

    private static float lerp(float a, float b, float alpha) {
        return a + (b - a) * alpha;
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return Float.isFinite(value) ? clamp(value, min, max) : fallback;
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
