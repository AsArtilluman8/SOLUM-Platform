package com.solum.engine.environment.p63;

/**
 * Render-thread input for the P63.3 single-pass analytic sky.
 *
 * <p>This deliberately contains only finite, sanitized values. The renderer owns the Filament
 * objects; this state owns no GPU resources and may be rebuilt without rebuilding the material.</p>
 */
public final class SolumAnalyticSkyState {
    public static final String DYNAMIC_IBL_STATUS =
        "NOT_IMPLEMENTED_DEVICE_REJECTED_STATIC_LOWER_TINT_AS_DYNAMIC_CAPTURE"
            + "_FULL_UDS_GET_CURRENT_SKY_LIGHT_COLOR_AND_INTENSITY_UNMAPPED"
            + "_FAIL_CLOSED_NO_DYNAMIC_DIFFUSE_OR_SPECULAR_CAPTURE";
    public static final String CLOUD_DIRECTIONAL_SHADOW_STATUS =
        "NOT_IMPLEMENTED_NO_PUBLIC_FILAMENT_DIRECTIONAL_CLOUD_TRANSMITTANCE_OWNER"
            + "_NO_PROJECTED_FAKE";

    public boolean analyticSky = true;
    public boolean analyticSun = true;
    public boolean analyticMoon = true;
    public boolean analyticStars = true;
    public boolean analyticClouds = true;
    public boolean legacyCelestialFallback = true;
    public boolean oldIbl = true;
    public boolean p63DynamicIbl = false;
    public boolean udsExactSunValues;
    public boolean udsExactMoonValues;
    public boolean udsExactCloudValues;
    public boolean udsAtmosphereControlValues;

    public final float[] sunDirection = {0.0f, 1.0f, 0.0f};
    public final float[] moonDirection = {0.0f, 1.0f, 0.0f};
    public final float[] moonToSunDirection = {0.0f, 0.0f, -1.0f};
    public final float[] moonXAxis = {1.0f, 0.0f, 0.0f};
    public final float[] moonPhaseVector = {0.0f, -1.0f, 0.0f};
    public final float[] sunTint = {1.0f, 1.0f, 1.0f};
    public final float[] moonTint = {0.486328f, 0.574971f, 0.864583f};
    public final float[] starTint = {0.86f, 0.92f, 1.0f};
    public final float[] cloudArtTint = {1.0f, 1.0f, 1.0f};
    public final float[] skyArtTint = {1.0f, 1.0f, 1.0f};
    public final float[] udsAuroraColor1 =
        SolumUdsAuroraValues.DEFAULT_COLOR_1.clone();
    public final float[] udsAuroraColor2 =
        SolumUdsAuroraValues.DEFAULT_COLOR_2.clone();
    public final float[] udsAuroraColor3 =
        SolumUdsAuroraValues.DEFAULT_COLOR_3.clone();

    public float turbidity = 2.4f;
    public float rayleigh = 1.0f;
    public float mie = 1.0f;
    public float mieG = 0.76f;
    public float ozone = 1.0f;
    public float horizonHaze = 0.32f;
    public float nightFloor = 0.012f;
    public float sunsetSaturation = 1.08f;
    public float sunsetContrast = 1.05f;
    public float horizonWarmth = 0.18f;
    public float udsCurrentMieAnisotropy =
        SolumUdsAtmosphereValues.DEFAULT_MIE_ANISOTROPY_MULTIPLIER * 0.75f;
    public float udsCurrentMieScatteringScale =
        SolumUdsAtmosphereValues.DEFAULT_CURRENT_MIE_SCATTERING_SCALE;
    public float udsNormalizedMieScatteringScale = 1.0f;
    public float udsOvercastLuminanceBoost = 1.0f;
    public float udsAtmosphereTwilightAlpha;
    public float udsAtmosphereSunHeight = 0.5f;
    public float udsAtmosphereNightFilter;
    public float udsNightBrightness = SolumUdsAtmosphereValues.DEFAULT_NIGHT_BRIGHTNESS;
    public float udsNightFilteredNightBrightness =
        SolumUdsAtmosphereValues.DEFAULT_NIGHT_BRIGHTNESS;
    public float udsSkyLightIntensity =
        SolumUdsAtmosphereValues.DEFAULT_SKY_LIGHT_INTENSITY;
    public float udsSkyLightIntensityScale =
        SolumUdsAtmosphereValues.DEFAULT_SKY_LIGHT_INTENSITY;
    public float udsAtmosphereRayleighDesaturation;
    public float udsAtmosphereAbsorptionIntensity =
        SolumUdsAtmosphereValues.DEFAULT_SUNSET_ABSORPTION_INTENSITY;
    public final float[] udsAtmosphereRayleighColor =
        SolumUdsAtmosphereValues.RAYLEIGH_DAWN_DUSK.clone();
    public final float[] udsAtmosphereRayleighCoefficients = new float[3];
    public final float[] udsAtmosphereMieCoefficients = new float[3];
    public final float[] udsAtmosphereAbsorptionColor = new float[3];
    /**
     * Resolved mobile daylight references shared with diffuse indirect.
     *
     * <p>UDS coefficient vectors describe optical terms; they are not a complete display-radiance
     * scale. These references keep the rendered sky on the same resolved environment-energy
     * contract as the revision-driven indirect path without changing the night branch.</p>
     */
    public final float[] daylightZenithReference = {0.20f, 0.43f, 0.82f};
    public final float[] daylightHorizonReference = {0.68f, 0.72f, 0.82f};
    public float udsDaylightRadianceScale = 1.0f;
    public String atmosphereAerialLutStatus = "not_initialized";
    public long atmosphereAerialLutRevision;
    public long atmosphereAerialLutUpdateCount;
    public long atmosphereAerialLutBytes;
    public String atmosphereControlStatus = "NOT_EVALUATED";
    public String atmosphereRuntimeStatus = "NOT_EVALUATED";

    public float sunDiscLuminanceNits = 35000.0f;
    public float sunEmissiveGain = 2.20f;
    public float sunAngularDiameterDegrees = SolumCelestialControlState.DEFAULT_SUN_ANGULAR_SIZE;
    public float sunHaloSize = 2.8f;
    public float sunHaloFalloff = 5.5f;
    public float sunBloomContribution = 0.35f;
    public float sunExposureWeight = 1.0f;
    public float sunLimbDarkening = SolumCelestialControlState.UDS_DEFAULT_SUN_SOFTNESS;
    public float sunDiscVisibility = 1.0f;
    public float sunRadiusRadians = (float)Math.toRadians(SolumCelestialControlState.DEFAULT_SUN_ANGULAR_SIZE);
    public String sunValuesStatus = "NOT_EVALUATED";

    public float moonPhaseAngleDegrees = 0.0f;
    public float moonVisualLuminanceNits = 2200.0f;
    public float moonEarthshine = 0.018f;
    public float moonNormalStrength = 0.32f;
    public float moonHalo = 0.05f;
    public float moonGlowScale = SolumCelestialControlState.UDS_DEFAULT_MOON_GLOW_SCALE;
    public float moonAngularDiameterDegrees = SolumCelestialControlState.DEFAULT_MOON_ANGULAR_SIZE;
    public float moonScaleRadiansUds;
    public float moonMaterialIntensity;
    public float moonTerminatorSharpness =
        (float)SolumUdsMoonValues.DEFAULT_MOON_PHASE_CONTRAST;
    public float moonDarkSideBrightness =
        (float)SolumUdsMoonValues.DEFAULT_DARK_SIDE_BRIGHTNESS;
    public String moonValuesStatus = "NOT_EVALUATED";

    public float starDensity = 0.62f;
    public float starBrightness = 1.35f;
    public float starLimitingMagnitude = 6.0f;
    public float starSize = 1.05f;
    public float starTwinkle = 0.22f;
    public float milkyWayIntensity = 0.0f;
    public float milkyWaySaturation = 1.0f;
    public float siderealRotationDegrees;
    public boolean udsExactStarValues;
    public float udsStarIntensity = SolumUdsStarValues.DEFAULT_INTENSITY;
    public float udsStarDaytimeIntensity =
        SolumUdsStarValues.DEFAULT_DAYTIME_INTENSITY;
    public float udsStarTiling = SolumUdsStarValues.DEFAULT_TILING;
    public float udsStarSpeed = SolumUdsStarValues.DEFAULT_SPEED;
    public float udsStarPhase = SolumUdsStarValues.DEFAULT_PHASE;
    public float udsStarTwinkleAmount =
        SolumUdsStarValues.DEFAULT_TWINKLE_AMOUNT;
    public float udsStarTwinkleSpeed =
        SolumUdsStarValues.DEFAULT_TWINKLE_SPEED;
    public float udsStarSunAngleTurns;
    public float udsStarCachedNightFilter;
    public String starControlStatus = "NOT_EVALUATED";
    public String starRuntimeStatus = "NOT_EVALUATED";

    public float cloudCoverage = 0.28f;
    public float cloudDensity = 0.58f;
    // Same authored density, available separately so the legacy exact UDS contract can still use 1.
    public float orreryCloudDensity = 0.58f;
    public float cloudSoftness = 0.72f;
    public float cloudHeightKm = SolumCelestialControlState.UDS_CLOUD_BOTTOM_ALTITUDE_KM;
    public float cloudThicknessKm = SolumCelestialControlState.UDS_CLOUD_LAYER_HEIGHT_KM;
    public float cloudErosion = 0.42f;
    public float cloudWindSpeed = 0.35f;
    public float cloudEvolution = 0.70f;
    public float cloudSilverLining = 0.48f;
    public float cloudBrightness = 0.86f;
    public float cloudTypeIndex;
    public float cloudWindDirectionRadians = (float)Math.toRadians(-125.0);
    public float cloudShadowStrength = 0.72f;
    public float lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;
    public float udsCloudCoverage = SolumUdsCloudValues.DEFAULT_COVERAGE;
    public float udsCloudGlobalCoverage03 =
        SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f);
    public float udsCloudCoverageAfterPainting =
        SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f);
    public float udsCloudCameraNormalizedHeight;
    public float udsCloudCoverageHeightMultiplier = 1.0f;
    public float udsCloudLocalCoverage =
        SolumUdsCloudValues.DEFAULT_COVERAGE / (10.0f / 3.0f);
    public float udsCloudGlobalOvercast01;
    public float udsCloudLocalOvercast01;
    public String cloudCoverageWriterStatus = "NOT_EVALUATED";
    public String cloudPaintWriterStatus = "NOT_EVALUATED";
    public boolean udsExactCloudOpticalValues;
    public final float[] udsCloudAlbedo = {0.225f, 0.225f, 0.225f, 1.0f};
    public float udsCloudFogAndDustShadow = 1.0f;
    public float udsCloudDirectionalLightDimming = 1.0f;
    public float udsCloudDirectionalInscattering = 1.0f;
    public float udsCloudSceneLightingBrightness = 1.0f;
    public float udsCloudScaledDirectionalBalance = 1.0f;
    public String cloudOpticalFormulaStatus = "NOT_EVALUATED";
    public String cloudOpticalRendererModeStatus = "NOT_EVALUATED";
    public final float[] sunLightTint = {1.0f, 1.0f, 1.0f};
    public final float[] moonLightTint = {1.0f, 1.0f, 1.0f};
    public final float[] cloudSunScatteredLuminanceScale =
        SolumUdsCloudLightComponentValues.SUN_CLOUD_SCATTERED_LUMINANCE_SCALE.clone();
    public final float[] cloudMoonScatteredLuminanceScale =
        SolumUdsCloudLightComponentValues.MOON_CLOUD_SCATTERED_LUMINANCE_SCALE.clone();
    public final float[] cloudDistantSkyLight = new float[3];
    public String cloudLightComponentStatus = "NOT_EVALUATED";
    public final float[] cloudSunIncidentRadiance = new float[3];
    public final float[] cloudMoonIncidentRadiance = new float[3];
    public final float[] cloudAmbientIrradiance = new float[3];
    public String cloudRadianceContractStatus = "NOT_EVALUATED";
    public float udsCloudBaseFormationScaleKm = 12.0f;
    public float udsCloudHighSubnoiseScaleXKm = 1.2f;
    public float udsCloudHighSubnoiseScaleYKm = 1.2f;
    public float udsCloudHighSubnoiseScaleZKm = 0.696f;
    public float udsCloudPositionXKm;
    public float udsCloudPositionYKm;
    public float udsCloudPositionZKm;
    public float udsCloudPositionFilamentXKm;
    public float udsCloudPositionFilamentZKm;
    public float udsCloudPositionFilamentYKm;
    public String udsCloudPositionMappingStatus =
        "UE_XYZ_TO_FILAMENT_Y_Z_NEGATIVE_X_NOT_EVALUATED";
    public float udsCloudsBTime;
    public float udsCloudNoiseVerticalMovement =
        SolumUdsCloudValues.DEFAULT_NOISE_VERTICAL_MOVEMENT;
    public float udsCloudFormationZShift =
        SolumUdsCloudValues.DEFAULT_FORMATION_Z_SHIFT;
    public float udsCloudErosionIntensity =
        SolumUdsCloudValues.DEFAULT_EROSION_INTENSITY;
    public float udsCloudExtinctionScale =
        SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
    public float udsCloudSourceExtinctionScale =
        SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
    public float udsCloudTransportExtinctionPerMeter =
        SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
    public float udsCloudShadowSampleScale =
        SolumUdsCloudTransportValues.DEFAULT_SHADOW_SAMPLE_SCALE;
    public int udsCloudShadowSampleCount = 4;
    public float udsCloudShadowTracingDistanceKm =
        SolumUdsCloudTransportValues.DEFAULT_SHADOW_TRACING_DISTANCE_KM;
    public float udsCloudStopTracingTransmittance =
        SolumUdsCloudTransportValues.DEFAULT_STOP_TRACING_TRANSMITTANCE;
    public String cloudTransportFormulaStatus = "NOT_EVALUATED";
    public float udsCloudHighFrequencyNoise =
        SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_NOISE;
    public float udsCloudHighFrequencyDistortion =
        SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_DISTORTION;
    public float sunHighlightIntensity = 50.0f;
    public float sunHighlightRadius = 0.3f;
    public float shineIntensity = 1.0f;
    public boolean udsCloudTwoLayers;
    public float udsCloudFirstLayerHeightKm;
    public float udsCloudTotalLayerHeightKm;
    public float udsCloudDistanceBetweenLayersKm;
    public float udsCloudLayerScale = 0.5f;
    public float udsCloudLayer2ScaleX =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_X;
    public float udsCloudLayer2ScaleY =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_Y;
    public float udsCloudLayer2CoverageScale =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_COVERAGE_SCALE;
    public float udsCloudLayer2Coverage03;
    public float udsCloudLayer2Density;
    public float udsCloudLayer2MipOffset =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_MIP_OFFSET;
    public float udsCloudLayer2ExtinctionScale =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_EXTINCTION_SCALE;
    public float udsCloudLayer2ViewSampleScaleMultiplier = 1.0f;
    public String cloudLayer2FormulaStatus = "NOT_EVALUATED";
    public String cloudLayer2PaintStatus = "NOT_EVALUATED";
    public float udsCloudInsideOutsideLayer = 1.0f;
    public float udsCloudCurrentViewSampleScale =
        SolumUdsCloudViewSamplingValues.DEFAULT_VIEW_SAMPLE_SCALE_DAY * 0.85f;
    public float udsCloudRequestedViewSampleCountMax =
        SolumUdsCloudViewSamplingValues.UE_BASE_VIEW_RAY_SAMPLE_COUNT
            * udsCloudCurrentViewSampleScale;
    public float udsCloudCloseViewSampleRatio =
        SolumUdsCloudViewSamplingValues.DEFAULT_CLOSE_VIEW_SAMPLE_RATIO;
    public float udsCloudDistanceToSampleMaxCountKm =
        SolumUdsCloudViewSamplingValues.DEFAULT_CLOSE_VIEW_SAMPLE_RATIO;
    public int udsVolumetricCloudRenderingMode =
        SolumUdsCloudViewSamplingValues.DEFAULT_VOLUMETRIC_RENDERING_MODE;
    public String udsVolumetricCloudRenderingModeLabel =
        SolumUdsCloudViewSamplingValues.renderingModeLabel(
            SolumUdsCloudViewSamplingValues.DEFAULT_VOLUMETRIC_RENDERING_MODE);
    public String cloudRenderingModeAdapterStatus = "NOT_EVALUATED";
    public float udsCloudCurrentMaxTraceDistanceKm =
        SolumUdsCloudViewSamplingValues.DEFAULT_OUTSIDE_MAX_TRACE_DISTANCE_KM;
    public float udsCloudMobileSampleCountCap =
        SolumUdsCloudViewSamplingValues.SOLUM_MOBILE_SAMPLE_COUNT_CAP;
    public String cloudViewSamplingFormulaStatus = "NOT_EVALUATED";
    public final float[] cloudEmissiveTop = {0.12f, 0.13f, 0.13f};
    public final float[] cloudEmissiveBottom = {0.10f, 0.11f, 0.11f};
    public String cloudEmissiveStatus = "NOT_EVALUATED";
    public final float[] cloudSunFogBaseColor = new float[3];
    public final float[] cloudMoonFogBaseColor = new float[3];
    public float cloudSunTwilightBrightnessFalloff;
    public float cloudMoonTwilightBrightnessFalloff;
    public float cloudAbsentDirectionalLightsBrightness = 1.0f;
    public String cloudFogLightingStatus = "NOT_EVALUATED";
    public float udsCloudOvercastTurbulence =
        SolumUdsCloudValues.DEFAULT_OVERCAST_TURBULENCE;
    public float udsCloudMacroScale = SolumUdsCloudValues.DEFAULT_MACRO_SCALE;
    public float udsCloudMacroVariation =
        SolumUdsCloudValues.DEFAULT_MACRO_VARIATION;
    public float udsCloudCurrentMacroVariation =
        SolumUdsCloudValues.DEFAULT_MACRO_VARIATION;
    public float udsCloudMipLevel =
        SolumUdsCloudValues.DEFAULT_CLOUDS_MIP_LEVEL;
    public float udsCloudInnerEmitLimit = 0.15f;
    public float udsCloudMultiscatteringPhase1 =
        SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_1;
    public float udsCloudMultiscatteringPhase2 =
        SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_2;
    public float udsCloudMultiscatteringLightIntensity =
        SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_INTENSITY;
    public float udsCloudMultiscatteringLightOcclusion =
        SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION;
    public float udsCloudMultiscatteringEccentricity =
        SolumUdsCloudValues.DEFAULT_MULTISCATTERING_ECCENTRICITY;
    public float udsCloudPhaseBlend = 0.65f;
    public float udsCloudCurrentDensity;
    public String cloudValuesStatus = "NOT_EVALUATED";
    public float sunLightLux = SolumCelestialControlState.UDS_DEFAULT_SUN_LIGHT_INTENSITY_LUX;
    public float moonLightLux = 0.15f;
    public float weatherRain;
    public float weatherSnow;
    public float weatherDust;
    public float lightningFlash;
    public boolean udsExactAuroraControls;
    public boolean udsAuroraEnabled;
    public float udsAuroraCurrentIntensity;
    public float udsAuroraCachedNightFilter;
    public float udsAuroraTextureScale = SolumUdsAuroraValues.DEFAULT_TEXTURE_SCALE;
    public float udsAuroraSpeed = SolumUdsAuroraValues.DEFAULT_SPEED;
    public float udsAuroraShapeChangeSpeed =
        SolumUdsAuroraValues.DEFAULT_SHAPE_CHANGE_SPEED;
    public float udsAuroraPhase = SolumUdsAuroraValues.DEFAULT_PHASE;
    public float udsAuroraLineExponent =
        SolumUdsAuroraValues.DEFAULT_LINE_EXPONENT;
    public float udsAuroraMaskExponent =
        SolumUdsAuroraValues.DEFAULT_MASK_EXPONENT;
    public float udsAuroraMaxSamples =
        SolumUdsAuroraValues.DEFAULT_MAX_SAMPLES;
    public float udsAuroraSampleStepSize =
        SolumUdsAuroraValues.DEFAULT_SAMPLE_STEP_SIZE;
    public float udsAuroraReflectionBrightness =
        SolumUdsAuroraValues.DEFAULT_REFLECTION_BRIGHTNESS;
    public String auroraControlStatus = "NOT_EVALUATED";
    public String auroraRuntimeStatus = "NOT_EVALUATED";
    public float elapsedSeconds;
    public String cloudQuality = "Low";
    public boolean using2dDynamicClouds;
    public boolean usingVolumetricClouds = true;
    public String cloudSkyModeStatus =
        "VOLUMETRIC_SELECTED_2D_MODE_DERIVATIVE_UNMAPPED_FAIL_CLOSED";

    public String activeRenderer = "analytic_initializing";
    public String materialVariant = "analytic_sky_mobile_low";
    public String moonSource = "UNAVAILABLE";
    public String starSource = "UNAVAILABLE";
    public String cloudSource = "DISABLED_MISSING_EXACT_UDS_CLOUD_PAYLOAD";
    public String auroraSource = "UNAVAILABLE";
    public String resourceProvenance = "FILAMENT_ADAPTED+SOLUM_NATIVE";
    public String iblConsistency = DYNAMIC_IBL_STATUS;
    public String cloudDirectionalShadowStatus =
        CLOUD_DIRECTIONAL_SHADOW_STATUS;
    public String lastSkyError = "none";
    public String cloudCompositeStatus =
        "NOT_IMPLEMENTED_SHARED_CLOUD_TRANSMITTANCE";
    public String cloudTraceMaterialVariant =
        "cloud_trace_branch_free_compile_time_variant";
    public String cloudDensityPassStatus =
        "CLOUD_V3_WAITING";
    public String cloudDensityPassFormat = "RGBA16F";
    public String cloudDensityPassChannels =
        "RGBA_FRONT_DEPTH_MEAN_DEPTH_OPACITY_LAST_OCCUPIED_DEPTH";
    public int cloudDensityPassWidth;
    public int cloudDensityPassHeight;
    public long cloudDensityPassVersion;
    public String cloudLightingPassStatus =
        "CLOUD_V3_WAITING";
    public String cloudLightingPassInput =
        "DENSITY_RGBA16F";
    public int cloudLightingProbeBudget;
    public long cloudLightingPassVersion;
    public String cloudProductionPath =
        "CLOUD_VOLUME_V3_WAITING";
    public int cloudCompositeWidth;
    public int cloudCompositeHeight;
    public long cloudCompositeVersion;
    public int cloudTemporalValidFrames;
    public boolean cloudTemporalHistoryUsed;
    public boolean cloudTemporalHistoryRequested = true;
    public boolean cloudTemporalHistoryActual = true;
    public float cloudTemporalSamplePhase;
    public String cloudTemporalHistoryStatus = "not_started";
    public long cloudTemporalHistoryBytes;
    public int cloudTraceSampleBudget;
    public int cloudResolvedSampleBudget;
    public String cloudCompositeReadbackStatus = "not_requested";
    public long cloudCompositeReadbackVersion;
    public String cloudPassReadbackVerdict =
        "BLOCKED_MISSING_PASS_LEVEL_FLOAT_TRUTH";
    public String cloudDensityReadbackMetrics = "not_captured";
    public String cloudLightingReadbackMetrics = "not_captured";
    public String cloudTemporalReadbackMetrics = "not_captured";
    public float cloudCompositeAlphaMin;
    public float cloudCompositeAlphaMean;
    public float cloudCompositeAlphaMax;
    public float cloudCompositeOccupiedFraction;
    public float cloudCompositeRgbMean;
    public float cloudCompositeRgbMax;
    public long cloudTemporalResetCount;
    public long cloudPrepassReuseCount;
    public int cloudPrepassConsecutiveReuseFrames;
    public String cloudPrepassReuseStatus = "not_started";
    public long cloudCurrentCameraRevision;
    public long cloudFrameCameraRevision = -1L;
    public long cloudCurrentFrameId;
    public long cloudFrameGenerationFrameId = -1L;
    public long cloudFrameGenerationNanos;
    public long cloudFrameAgePresentedFrames = -1L;
    public long cloudFrameAgeMs = -1L;
    public boolean cloudStaleCameraFrame;
    public long cloudStaleCameraFrameCount;
    public float cloudHistoryWeightActual;
    public boolean cloudReprojectionActual;
    public float cloudHistoryRejectedFraction = Float.NaN;
    public String cloudHistoryRejectedFractionStatus =
        "UNAVAILABLE_NO_SHADER_REJECTION_COUNTER_READBACK";
    public int cloudCurrentResolvedTextureId;
    public int cloudPreviousResolvedTextureId;
    public int cloudCurrentMetadataTextureId;
    public int cloudPreviousMetadataTextureId;
    public String cloudReuseDecision = "NOT_EVALUATED";
    public String cloudReuseReason = "none";
    public boolean cloudUpdateSuccess;
    public long cloudSchedulingKey;
    public boolean cloudCameraStableGate;
    public String cloudCameraStableFailureReason = "NOT_EVALUATED";
    public long cloudFrequencyUpdateCount;
    public long cloudFrequencyReuseCount;
    public long cloudFrequencyForcedUpdateCount;
    public long cloudFrequencyFailedUpdateCount;
    public String cloudFrequencyStatus = "not_started";
    public boolean sharedCloudTransmittance;
    public float oldIblIntensityScale = 1.0f;
    public int skyDrawCalls;
    public int materialBuildCount;
    public int materialRebuildCount;
    public long uniformUpdateCount;
    /** Cloud material-instance uniform uploads actually performed by the selected pass set. */
    public long cloudUniformInstanceUpdateCount;
    /** Inactive Cloud material-instance uploads eliminated before touching Filament. */
    public long cloudUniformInstanceSkipCount;
    public String isolationRequested =
        SolumEnvironmentIsolationMode.ACCEPTED_COMBINED.id;
    public String isolationActual =
        SolumEnvironmentIsolationMode.ACCEPTED_COMBINED.id;
    public String activePassSet =
        SolumEnvironmentIsolationMode.ACCEPTED_COMBINED.actualPassSet();
}
