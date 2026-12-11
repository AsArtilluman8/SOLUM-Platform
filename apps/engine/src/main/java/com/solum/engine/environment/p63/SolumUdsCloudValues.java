package com.solum.engine.environment.p63;

/**
 * Exact scalar part of the verified UDS volumetric-cloud Blueprint contract.
 *
 * <p>The formulas and defaults are taken from the hash-gated P63.10 extraction of
 * Ultra_Dynamic_Sky. This class intentionally stops before UE's renderer-owned volumetric
 * integration, painting/weather writers, independent second layer, shadows and light rays.</p>
 */
public final class SolumUdsCloudValues {
    public static final String CONTRACT_STATUS =
        "VERIFIED_UDS_CLOUD_SCALAR_FORMULAS_FILAMENT_VOLUME_INTEGRATION_PARTIAL";
    public static final String LOCAL_COVERAGE_MISSING_STATUS =
        "PARTIAL_UDS_CLOUD_SCALARS_LOCAL_COVERAGE_MISSING_GLOBAL_FALLBACK";
    public static final String SOURCE_CONTRACT_SHA256 =
        "03781719385187a76e9176f7a877862aa2c3f3d6f2a3d5ae4195270393827586";

    public static final float DEFAULT_COVERAGE = 3.8f;
    public static final float DEFAULT_BOTTOM_ALTITUDE_KM = 0.6f;
    public static final float DEFAULT_LAYER_HEIGHT_SCALE = 1.0f;
    public static final float DEFAULT_VOLUMETRIC_SCALE = 1.0f;
    public static final float DEFAULT_FORMATION_TEXTURE_SCALE = 1.0f;
    /** Exact UDS zero-initialized CDO/MPC default; public UI range is 0..0.4. */
    public static final float DEFAULT_FORMATION_Z_SHIFT = 0.0f;
    public static final float DEFAULT_EROSION_INTENSITY = 1.2f;
    public static final float DEFAULT_NOISE_SCALE = 0.9f;
    public static final float DEFAULT_EXTINCTION_SCALE = 10.0f;
    public static final float DEFAULT_CLOUD_SPEED = 0.35f;
    public static final float DEFAULT_FORMATION_CHANGE_SPEED = 0.7f;
    public static final float DEFAULT_HIGH_FREQUENCY_NOISE = 0.24f;
    /** Exact Ultra_Dynamic_Sky CDO value written to the HF Distortion MPC parameter. */
    public static final float DEFAULT_HIGH_FREQUENCY_DISTORTION = 0.21f;
    /**
     * Exact Ultra_Dynamic_Sky CDO `2D Overcast Turbulence` (UI 0..3) written through
     * `AP - Overcast Turbulence Strength` to the MPC parameter of the same name. It scales
     * the CloudsTurbulence luminance modulation of the volume EmissiveColor.
     */
    public static final float DEFAULT_OVERCAST_TURBULENCE = 0.8f;
    public static final float DEFAULT_MACRO_SCALE = 1.3f;
    public static final float DEFAULT_MACRO_VARIATION = 0.16f;
    /** Exact UDS_VolumetricClouds_MPC serialized default. */
    public static final float DEFAULT_CLOUDS_MIP_LEVEL = 0.0f;
    public static final float DEFAULT_CLOUD_DIRECTION_DEGREES = 180.0f;
    /** Exact Ultra_Dynamic_Sky CDO value used by Cloud Texture Velocity. */
    public static final float DEFAULT_NOISE_VERTICAL_MOVEMENT = 0.25f;
    /** Exact Ultra_Dynamic_Sky CDO value consumed when no mapped UDW writer is present. */
    public static final float DEFAULT_UDW_WIND_VALUE = 2.0f;
    /** Exact Ultra_Dynamic_Sky CDO behavior in Game / Real-time project mode. */
    public static final boolean DEFAULT_RANDOMIZE_FORMATION_ON_RUN = true;
    public static final float DEFAULT_MULTISCATTERING_PHASE_1 = 0.85f;
    public static final float DEFAULT_MULTISCATTERING_PHASE_2 = 0.4f;
    public static final float DEFAULT_MULTISCATTERING_LIGHT_INTENSITY = 0.85f;
    public static final float DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION = 0.5f;
    public static final float DEFAULT_MULTISCATTERING_ECCENTRICITY = 0.4f;
    public static final float DEFAULT_CONTRAST = 0.1f;

    private static final float BASE_FORMATION_SCALE_KM = 12.0f;
    private static final float BASE_LAYER_HEIGHT_KM = 0.7f;
    private static final float BASE_SUBNOISE_SCALE_KM = 12.0f / 9.0f;

    private SolumUdsCloudValues() { }

    /**
     * Maps the saved UDS/UE Clouds Position into the packing consumed by the Filament shader.
     *
     * <p>Project canonical mapping is UE (X,Y,Z) → Filament (Y,Z,-X). The shader stores its
     * horizontal Filament X/Z in .xy and vertical Filament Y in .z, therefore the packed value
     * is (UE Y, -UE X, UE Z). Units remain kilometres.</p>
     */
    public static void packUePositionKmForFilamentShader(
            float ueXKm, float ueYKm, float ueZKm, float[] out) {
        if (out == null || out.length < 3) {
            throw new IllegalArgumentException("cloud_position_mapping_output_missing");
        }
        out[0] = finite(ueYKm, 0.0f);
        out[1] = -finite(ueXKm, 0.0f);
        out[2] = finite(ueZKm, 0.0f);
    }

    public static final class Input {
        public float coverage = DEFAULT_COVERAGE;
        public float bottomAltitudeKm = DEFAULT_BOTTOM_ALTITUDE_KM;
        public float layerHeightScale = DEFAULT_LAYER_HEIGHT_SCALE;
        public float volumetricScale = DEFAULT_VOLUMETRIC_SCALE;
        public float formationTextureScale = DEFAULT_FORMATION_TEXTURE_SCALE;
        public float formationZShift = DEFAULT_FORMATION_Z_SHIFT;
        public float erosionIntensity = DEFAULT_EROSION_INTENSITY;
        public float noiseScale = DEFAULT_NOISE_SCALE;
        public float extinctionScale = DEFAULT_EXTINCTION_SCALE;
        public float cloudSpeed = DEFAULT_CLOUD_SPEED;
        public float formationChangeSpeed = DEFAULT_FORMATION_CHANGE_SPEED;
        public float highFrequencyNoise = DEFAULT_HIGH_FREQUENCY_NOISE;
        public float highFrequencyDistortion = DEFAULT_HIGH_FREQUENCY_DISTORTION;
        public float overcastTurbulence = DEFAULT_OVERCAST_TURBULENCE;
        public float macroScale = DEFAULT_MACRO_SCALE;
        public float macroVariation = DEFAULT_MACRO_VARIATION;
        /** Exact UDS `Cloud Formation Mip Level` input; verified UI range is 0..4. */
        public float cloudFormationMipLevel = DEFAULT_CLOUDS_MIP_LEVEL;
        public float cloudDirectionDegrees = DEFAULT_CLOUD_DIRECTION_DEGREES;
        public float noiseVerticalMovement = DEFAULT_NOISE_VERTICAL_MOVEMENT;
        public float cloudsPositionXCm;
        public float cloudsPositionYCm;
        public float cloudsPositionZCm;
        public float cloudsBTime;
        public float multiscatteringPhase1 = DEFAULT_MULTISCATTERING_PHASE_1;
        public float multiscatteringPhase2 = DEFAULT_MULTISCATTERING_PHASE_2;
        public float multiscatteringLightIntensity =
            DEFAULT_MULTISCATTERING_LIGHT_INTENSITY;
        public float multiscatteringLightOcclusion =
            DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION;
        public float multiscatteringEccentricity =
            DEFAULT_MULTISCATTERING_ECCENTRICITY;
        /** Exact UDS Contrast CDO input used by the cloud-occlusion writer. */
        public float contrast = DEFAULT_CONTRAST;
        /** Cached UE Sun-vector Z supplied by the verified UDS trajectory. */
        public float cachedSunVectorZ;
        /** Exact camera/paint-aware UDS Local Cloud Coverage in the 0..3 domain. */
        public float localCloudCoverage = Float.NaN;
    }

    public static final class Output {
        public float coverage;
        public float coverage03;
        public float currentDensity;
        public float localCloudCoverage;
        public float bottomAltitudeKm;
        public float layerHeightKm;
        public float baseFormationScaleKm;
        public float formationZShift;
        public final float[] highSubnoiseScaleKm = new float[3];
        public final float[] lowSubnoiseScaleKm = new float[3];
        public float erosionIntensity;
        /** Saved/public UDS source value before the current-scale Blueprint expression. */
        public float sourceExtinctionScale;
        /** Evaluated UDS material extinction coefficient in inverse metres. */
        public float extinctionScale;
        public float cloudSpeed;
        public float formationChangeSpeed;
        public float highFrequencyNoise;
        public float highFrequencyDistortion;
        public float overcastTurbulence;
        public float macroScale;
        public float macroVariation;
        public float currentMacroVariation;
        public float cloudsMipLevel;
        public float innerEmitLimit;
        public float cloudDirectionDegrees;
        public float noiseVerticalMovement;
        public float cloudsPositionXKm;
        public float cloudsPositionYKm;
        public float cloudsPositionZKm;
        public float cloudsBTime;
        public float multiscatteringPhase1;
        public float multiscatteringPhase2;
        public float multiscatteringLightIntensity;
        public float multiscatteringLightOcclusion;
        public float multiscatteringEccentricity;
        public float phaseBlend;
        public String formulaStatus = "NOT_EVALUATED";
    }

    public static Output evaluate(Input rawInput) {
        Output out = new Output();
        evaluate(rawInput, out);
        return out;
    }

    public static void evaluate(Input rawInput, Output out) {
        if (out == null) throw new IllegalArgumentException("cloud_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;
        out.coverage = finiteClamp(input.coverage, 0.0f, 10.0f, DEFAULT_COVERAGE);
        // UDS Get Cloud Coverage 0-3, non-legacy branch: Coverage / (10 / 3).
        out.coverage03 = coverage03(out.coverage);
        // UDS Current Volumetric Clouds Density, Layer 1 branch.
        float lowCoverageCorrection = mapRangeClamped(
            out.coverage03, 0.0f, 0.2f, 0.2f, 0.0f);
        out.currentDensity = clamp(
            (out.coverage03 - lowCoverageCorrection) * 1.15f, -0.2f, 3.0f);

        out.bottomAltitudeKm = currentCloudBottomAltitudeKm(input.bottomAltitudeKm);
        float layerHeightScale = finiteClamp(input.layerHeightScale, 0.1f, 2.0f,
            DEFAULT_LAYER_HEIGHT_SCALE);
        float volumetricScale = finiteClamp(input.volumetricScale, 0.05f, 5.0f,
            DEFAULT_VOLUMETRIC_SCALE);
        float formationScale = finiteClamp(input.formationTextureScale, 0.2f, 3.0f,
            DEFAULT_FORMATION_TEXTURE_SCALE);
        float noiseScale = finiteClamp(input.noiseScale, 0.3f, 4.0f,
            DEFAULT_NOISE_SCALE);

        // Current Base Clouds Scale = Formation Texture Scale * 1,200,000 cm
        // * Volumetric Clouds Scale.
        out.baseFormationScaleKm =
            formationScale * BASE_FORMATION_SCALE_KM * volumetricScale;
        // Volumetric Cloud Base Cloud Height = .7 km * Layer Height Scale
        // * Volumetric Clouds Scale.
        out.layerHeightKm = currentCloudLayerHeightKm(
            layerHeightScale, volumetricScale);
        // Blueprint writer: Z Formation Shift = Cloud Formation Z Shift * Layer Height Scale.
        out.formationZShift = finiteClamp(input.formationZShift, 0.0f, 0.4f,
            DEFAULT_FORMATION_Z_SHIFT) * layerHeightScale;
        // Volumetric Clouds SubNoise Scales: (1,1,.58) * (12/9 km)
        // * 3D Noise Scale * Volumetric Clouds Scale; Low = High * .7.
        float subnoiseScale =
            BASE_SUBNOISE_SCALE_KM * noiseScale * volumetricScale;
        out.highSubnoiseScaleKm[0] = subnoiseScale;
        out.highSubnoiseScaleKm[1] = subnoiseScale;
        out.highSubnoiseScaleKm[2] = subnoiseScale * 0.58f;
        for (int i = 0; i < 3; i++) {
            out.lowSubnoiseScaleKm[i] = out.highSubnoiseScaleKm[i] * 0.7f;
        }

        out.erosionIntensity = finiteClamp(input.erosionIntensity, 0.0f, 2.0f,
            DEFAULT_EROSION_INTENSITY);
        out.sourceExtinctionScale = finiteClamp(
            input.extinctionScale, 0.1f, 25.0f, DEFAULT_EXTINCTION_SCALE);
        // `Get Current Volumetric Cloud Extinction Scale`:
        // Extinction Scale * (1 / Volumetric Clouds Scale). UE's VolumetricCloud renderer then
        // integrates the material Extinction output over dtMeters, so the evaluated coefficient
        // consumed by Filament remains in inverse metres. The previous direct copy was only
        // accidentally correct at the default volumetric scale of 1.
        out.extinctionScale = out.sourceExtinctionScale / volumetricScale;
        out.cloudSpeed = finiteClamp(input.cloudSpeed, 0.0f, 5.0f,
            DEFAULT_CLOUD_SPEED);
        out.formationChangeSpeed = finiteClamp(input.formationChangeSpeed, 0.0f, 1.5f,
            DEFAULT_FORMATION_CHANGE_SPEED);
        out.highFrequencyNoise = finiteClamp(input.highFrequencyNoise, -0.5f, 0.5f,
            DEFAULT_HIGH_FREQUENCY_NOISE);
        out.highFrequencyDistortion = finiteClamp(
            input.highFrequencyDistortion, 0.0f, 1.0f,
            DEFAULT_HIGH_FREQUENCY_DISTORTION);
        out.overcastTurbulence = finiteClamp(
            input.overcastTurbulence, 0.0f, 3.0f,
            DEFAULT_OVERCAST_TURBULENCE);
        out.macroScale = finiteClamp(input.macroScale, 0.5f, 5.0f,
            DEFAULT_MACRO_SCALE);
        out.macroVariation = finiteClamp(input.macroVariation, -1.0f, 1.0f,
            DEFAULT_MACRO_VARIATION);
        // Current Volumetric Cloud Macro Variation:
        // Macro Variation
        // * MapRangeClamped(Cloud Coverage 0-3, 0..0.3, 0..1)
        // * MapRangeClamped(Cloud Coverage 0-3, 1.75..1.95, 1..0).
        out.currentMacroVariation = out.macroVariation
            * mapRangeClamped(out.coverage03, 0.0f, 0.3f, 0.0f, 1.0f)
            * mapRangeClamped(out.coverage03, 1.75f, 1.95f, 1.0f, 0.0f);
        // Static Properties - Volumetric Clouds writes Cloud Formation Mip Level directly to
        // MPC Clouds Mip Level. Its empty Blueprint default plus absent CDO override is the
        // verified UE zero default; unlike the former constant, saved 0..4 values now survive.
        out.cloudsMipLevel = finiteClamp(
            input.cloudFormationMipLevel, 0.0f, 4.0f,
            DEFAULT_CLOUDS_MIP_LEVEL);
        boolean localCoverageAvailable = Float.isFinite(input.localCloudCoverage);
        out.localCloudCoverage = localCoverageAvailable
            ? clamp(input.localCloudCoverage, 0.0f, 3.0f)
            : out.coverage03;
        // Current Volumetric Cloud Inner Emit Limit:
        // MapRangeClamped(Local Cloud Coverage, 1.6..2.1, 0.2..0.08)
        // / clamp(Volumetric Clouds Scale, 0.05..1).
        out.innerEmitLimit = mapRangeClamped(
            out.localCloudCoverage, 1.6f, 2.1f, 0.2f, 0.08f)
            / clamp(volumetricScale, 0.05f, 1.0f);
        out.cloudDirectionDegrees = finiteClamp(input.cloudDirectionDegrees, 0.0f, 360.0f,
            DEFAULT_CLOUD_DIRECTION_DEGREES);
        out.noiseVerticalMovement = finiteClamp(
            input.noiseVerticalMovement, -1.0f, 1.0f,
            DEFAULT_NOISE_VERTICAL_MOVEMENT);
        // Clouds Position has no extracted public range. Preserve every finite saved source
        // value and only convert Unreal centimetres to SOLUM kilometres at the render boundary.
        out.cloudsPositionXKm = finite(input.cloudsPositionXCm, 0.0f) / 100_000.0f;
        out.cloudsPositionYKm = finite(input.cloudsPositionYCm, 0.0f) / 100_000.0f;
        out.cloudsPositionZKm = finite(input.cloudsPositionZCm, 0.0f) / 100_000.0f;
        out.cloudsBTime = finite(input.cloudsBTime, 0.0f);
        out.multiscatteringPhase1 = finiteClamp(input.multiscatteringPhase1, -1.0f, 1.0f,
            DEFAULT_MULTISCATTERING_PHASE_1);
        out.multiscatteringPhase2 = finiteClamp(input.multiscatteringPhase2, -1.0f, 1.0f,
            DEFAULT_MULTISCATTERING_PHASE_2);
        float sourceMultiscatteringIntensity = finiteClamp(
            input.multiscatteringLightIntensity, 0.0f, 1.0f,
            DEFAULT_MULTISCATTERING_LIGHT_INTENSITY);
        // Current Volumetric Cloud Multiscattering Intensity:
        // source intensity * MapRangeClamped(Local Coverage, 1.3..1.8, 1..0.85).
        out.multiscatteringLightIntensity = sourceMultiscatteringIntensity
            * mapRangeClamped(out.localCloudCoverage, 1.3f, 1.8f, 1.0f, 0.85f);

        float sourceMultiscatteringOcclusion = finiteClamp(
            input.multiscatteringLightOcclusion, 0.0f, 1.0f,
            DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION);
        // Current Volumetric Cloud Multiscattering Occlusion. The selected runtime slice uses
        // the exact UDS Contrast CDO value; exposing the general Contrast control belongs to the
        // independent sky-art contract.
        float coverageOcclusion = mapRangeClamped(
            out.localCloudCoverage, 1.3f, 1.85f, 1.0f, 0.75f);
        float sunOcclusion = mapRangeClamped(
            Math.abs(finite(input.cachedSunVectorZ, 0.0f)),
            0.1f, 0.3f, 0.8f, coverageOcclusion);
        float contrast = finiteClamp(
            input.contrast, -0.3f, 1.0f, DEFAULT_CONTRAST);
        out.multiscatteringLightOcclusion = sourceMultiscatteringOcclusion
            * sunOcclusion * (1.0f + (contrast - 0.1f) * 0.15f);
        out.multiscatteringEccentricity = finiteClamp(
            input.multiscatteringEccentricity, 0.0f, 1.0f,
            DEFAULT_MULTISCATTERING_ECCENTRICITY);
        // Volumetric Cloud Phase Blend:
        // MapRangeClamped(Get Cloud Coverage 0-3, 1.7..2.1, 0.65..0.9).
        out.phaseBlend = mapRangeClamped(
            out.coverage03, 1.7f, 2.1f, 0.65f, 0.9f);
        out.formulaStatus = localCoverageAvailable
            ? CONTRACT_STATUS : LOCAL_COVERAGE_MISSING_STATUS;
    }

    /** Current Base Clouds Scale, preserving the exact UDS centimetre-to-kilometre factors. */
    public static float currentBaseCloudScaleKm(
            float formationTextureScale, float volumetricCloudsScale) {
        return finiteClamp(
                formationTextureScale, 0.2f, 3.0f,
                DEFAULT_FORMATION_TEXTURE_SCALE)
            * BASE_FORMATION_SCALE_KM
            * finiteClamp(
                volumetricCloudsScale, 0.05f, 5.0f,
                DEFAULT_VOLUMETRIC_SCALE);
    }

    /** Exact non-legacy UDS Cloud Coverage conversion from public 0..10 to internal 0..3. */
    public static float coverage03(float coverage) {
        return finiteClamp(coverage, 0.0f, 10.0f, DEFAULT_COVERAGE) / (10.0f / 3.0f);
    }

    /** Sanitized UDS Cloud Bottom World Height in SOLUM kilometres. */
    public static float currentCloudBottomAltitudeKm(float bottomAltitudeKm) {
        return finiteClamp(bottomAltitudeKm, -2.0f, 2.0f, DEFAULT_BOTTOM_ALTITUDE_KM);
    }

    /** Exact UDS first-layer height: 0.7 km * Layer Height Scale * Volumetric Scale. */
    public static float currentCloudLayerHeightKm(
            float layerHeightScale, float volumetricCloudsScale) {
        return BASE_LAYER_HEIGHT_KM
            * finiteClamp(layerHeightScale, 0.1f, 2.0f, DEFAULT_LAYER_HEIGHT_SCALE)
            * finiteClamp(volumetricCloudsScale, 0.05f, 5.0f, DEFAULT_VOLUMETRIC_SCALE);
    }

    /** Exact UDS current extinction expression; output unit is inverse metres. */
    public static float currentExtinctionScalePerMeter(
            float extinctionScale, float volumetricCloudsScale) {
        float source = finiteClamp(
            extinctionScale, 0.1f, 25.0f, DEFAULT_EXTINCTION_SCALE);
        float scale = finiteClamp(
            volumetricCloudsScale, 0.05f, 5.0f, DEFAULT_VOLUMETRIC_SCALE);
        return source / scale;
    }

    /**
     * Exact UDS UDW-wind multiplier:
     * clamp(pow(UDW Wind Value / 10, 1.4) * 0.7, 0.05, 1).
     */
    public static float udwWindMultiplier(float udwWindValue) {
        float wind = finiteClamp(
            udwWindValue, 0.0f, 10.0f, DEFAULT_UDW_WIND_VALUE);
        return clamp(
            (float)Math.pow(wind / 10.0f, 1.4f) * 0.7f,
            0.05f, 1.0f);
    }

    private static float mapRangeClamped(float value, float inA, float inB,
                                         float outA, float outB) {
        float alpha = clamp((value - inA) / (inB - inA), 0.0f, 1.0f);
        return outA + (outB - outA) * alpha;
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
