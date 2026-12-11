package com.solum.engine.environment.p63;

import java.util.concurrent.ThreadLocalRandom;
import java.util.Random;

/**
 * Single source of truth for the bounded P63.3 analytic celestial experiment.
 * Values are sanitized at the boundary so renderer code never receives NaN or Infinity.
 */
public final class SolumCelestialControlState {
    public static final float DEFAULT_TIME = 960.0f;
    /** Exact UDS CDO Sun Scale. Current Sun Radius converts this degree value directly to radians. */
    public static final float DEFAULT_SUN_ANGULAR_SIZE = 1.20f;
    public static final float UDS_DEFAULT_SUN_LIGHT_INTENSITY_LUX = 5.0f;
    public static final float UDS_DEFAULT_SUN_DISK_INTENSITY = 4.0f;
    public static final float UDS_DEFAULT_SUN_SOFTNESS = 3.8f;
    /** Exact UDS CDO Moon Scale in degrees (the UDS graph converts it to radius as radians * 2). */
    public static final float DEFAULT_MOON_ANGULAR_SIZE = 0.95f;
    public static final float UDS_DEFAULT_MOON_PITCH_DEGREES = 35.0f;
    public static final float UDS_DEFAULT_MOON_YAW_DEGREES = 15.0f;
    public static final float UDS_DEFAULT_MOON_VERTICAL_OFFSET = 0.04f;
    public static final float UDS_DEFAULT_MOON_ORBIT_OFFSET = 0.0f;
    public static final float UDS_DEFAULT_MOON_TEXTURE_ROTATION_DEGREES = 0.0f;
    public static final float UDS_DEFAULT_MOON_PHASE_DAYS = 0.0f;
    public static final float UDS_DEFAULT_MOON_PHASE_CONTRAST = 1.6f;
    public static final float UDS_DEFAULT_MOON_DARK_SIDE_BRIGHTNESS = 0.005f;
    /** Exact Ultra_Dynamic_Sky CDO Moon Glow Scale. */
    public static final float UDS_DEFAULT_MOON_GLOW_SCALE = 1.0f;
    public static final float UDS_DEFAULT_MOON_TEXTURE_INTENSITY_DAY =
        (float)SolumUdsMoonValues.DEFAULT_MOON_TEXTURE_INTENSITY_DAY;
    public static final float UDS_DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT =
        (float)SolumUdsMoonValues.DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT;
    public static final float PHYSICAL_SUN_ANGULAR_DIAMETER_REFERENCE = 0.533f;
    public static final float PHYSICAL_MOON_ANGULAR_DIAMETER_REFERENCE = 0.518f;
    /** Exact Ultra_Dynamic_Sky CDO Bottom Altitude. */
    public static final float UDS_CLOUD_BOTTOM_ALTITUDE_KM =
        SolumUdsCloudValues.DEFAULT_BOTTOM_ALTITUDE_KM;
    /** Exact UDS Volumetric Cloud Layer Height at Layer Height Scale=1 and cloud scale=1. */
    public static final float UDS_CLOUD_LAYER_HEIGHT_KM = 0.70f;
    /** Numeric input ceiling. The shader applies a finite HDR shoulder before framebuffer output. */
    public static final float SUN_EMISSIVE_GAIN_SAFETY_MAX = 10_000.0f;
    public static final float DEFAULT_CAMERA_ORBIT_SENSITIVITY = 0.002f;
    public static final float DEFAULT_CAMERA_ZOOM_SENSITIVITY = 0.021f;
    /** Filament View.BloomOptions documented default strength. */
    public static final float FILAMENT_DEFAULT_BLOOM_STRENGTH = 0.10f;
    /**
     * Filament v1.71.4 BloomOptions documented lower bound for highlight compression.
     * Exact UDS Sun disk colors reach hundreds in scene-linear space; UE and Filament do not
     * share an exposure/bloom transfer function, so the UDS adapter must bound only the bloom
     * source without changing the exact disk color that reaches tone mapping.
     */
    public static final float FILAMENT_UDS_BLOOM_HIGHLIGHT_LIMIT = 10.0f;

    public boolean skyEnabled = true;
    public boolean sunEnabled = true;
    public boolean moonEnabled = true;
    public boolean timePaused = true;
    public boolean oldIblActive = true;
    public boolean p63IblEnabled = false;
    public boolean cloudsEnabled = true;
    public boolean starsEnabled = true;
    public boolean precipitationEnabled = true;
    public boolean surfaceWeatherEnabled = true;
    public boolean lightningEnabled = true;
    public boolean verifiedWeatherAudioEnabled = true;
    public boolean weatherDrivesSky = false;
    public boolean smartWeatherEnabled = false;
    public String climateProfile = SolumSeasonalWeatherPolicy.TEMPERATE_NORTH;
    public boolean proceduralAudioEnabled = false;
    public boolean analyticSky = true;
    public boolean analyticSun = true;
    public boolean analyticMoon = true;
    public boolean analyticStars = true;
    public boolean analyticClouds = true;
    public boolean legacyCelestialFallback = true;

    public float time = DEFAULT_TIME;
    public float timeSpeed = 1.0f;
    public float dayLengthMinutes = SolumTimeSystem.DEFAULT_DAY_LENGTH_MINUTES;

    public float sunLightLux = UDS_DEFAULT_SUN_LIGHT_INTENSITY_LUX;
    /** Exact UDS Sun Disk Intensity input; the historic field name is retained for state compatibility. */
    public float sunVisualBrightness = UDS_DEFAULT_SUN_DISK_INTENSITY;
    public float sunEmissive = 2.20f;
    public float sunEdgeSoftness = 0.72f;
    public float sunAngularSizeDegrees = DEFAULT_SUN_ANGULAR_SIZE;
    public float sunElevationOffsetDegrees = 0.0f;
    public final float[] sunTint = {1.0f, 1.0f, 1.0f};
    public final float[] sunLightTint = {1.0f, 1.0f, 1.0f};
    public float sunDiscLuminanceNits = 35_000.0f;
    public float sunHaloSize = 2.8f;
    public float sunHaloFalloff = 5.5f;
    public float sunBloomContribution = 0.35f;
    public float sunExposureWeight = 1.0f;
    /** Exact UDS Sun Softness input; the historic field name is retained for state compatibility. */
    public float sunLimbDarkening = UDS_DEFAULT_SUN_SOFTNESS;
    public float sunDiscVisibility = 1.0f;
    /** Exact UDS default/manual Sun trajectory controls; separate from legacy art offsets. */
    public boolean udsExactSunTrajectory = true;
    public boolean udsDaylightSavingsTime = false;
    public float udsDawnTime = 600.0f;
    public float udsDuskTime = 1800.0f;
    public float udsSunPitchDegrees = 30.0f;
    public float udsSunYawDegrees = 0.0f;
    public float udsSunVerticalOffset = 0.0f;
    public float udsExtendDawnAndDusk = 0.0f;

    public boolean udsExactMoonTrajectory = true;
    public boolean udsRenderMoonPhases = true;
    public float udsMoonPhaseDays = UDS_DEFAULT_MOON_PHASE_DAYS;
    public float udsMoonPitchDegrees = UDS_DEFAULT_MOON_PITCH_DEGREES;
    public float udsMoonYawDegrees = UDS_DEFAULT_MOON_YAW_DEGREES;
    public float udsMoonVerticalOffset = UDS_DEFAULT_MOON_VERTICAL_OFFSET;
    public float udsMoonOrbitOffset = UDS_DEFAULT_MOON_ORBIT_OFFSET;
    public float udsMoonTextureRotationDegrees =
        UDS_DEFAULT_MOON_TEXTURE_ROTATION_DEGREES;
    public float udsScaleMoonRadiusNearHorizon =
        (float)SolumUdsMoonValues.DEFAULT_HORIZON_RADIUS_SCALE;
    public float udsMoonTextureIntensityDay = UDS_DEFAULT_MOON_TEXTURE_INTENSITY_DAY;
    public float udsMoonTextureIntensityNight = UDS_DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT;
    public float udsMoonPhaseContrast = UDS_DEFAULT_MOON_PHASE_CONTRAST;
    public float udsMoonDarkSideBrightness = UDS_DEFAULT_MOON_DARK_SIDE_BRIGHTNESS;
    public boolean udsMoonCastsShadows = true;
    public boolean udsMoonLightingChannel0 = true;
    public boolean udsMoonLightingChannel1 = false;
    public boolean udsMoonLightingChannel2 = false;
    public float moonPhase = 1.0f;
    public float moonAngularSizeDegrees = DEFAULT_MOON_ANGULAR_SIZE;
    public float moonVisualBrightness = 0.82f;
    public float moonEmissive = 0.36f;
    public float moonEdgeSoftness = 0.68f;
    public float moonLightLux = 0.15f;
    public float moonElevationOffsetDegrees = 0.0f;
    /** Exact Ultra_Dynamic_Sky CDO Moon Material Color (linear). */
    public final float[] moonTint = {0.486328f, 0.574971f, 0.864583f};
    /** Exact Ultra_Dynamic_Sky CDO Moon Light Color (linear). */
    public final float[] moonLightTint = {0.445801f, 0.557475f, 0.864583f};
    public float moonPhaseAngleDegrees = 0.0f;
    public float moonVisualLuminanceNits = 2_200.0f;
    public float moonEarthshine = 0.018f;
    public float moonNormalStrength = 0.32f;

    public boolean sunGlowEnabled = true;
    public boolean moonGlowEnabled = true;
    public boolean exposureCompensationEnabled = false;
    public boolean highlightClampEnabled = true;
    public boolean bloomLikeEnabled = true;
    public boolean lightShaftsEnabled = false;
    /** Exact UDS Light Ray Tint Color default (linear). */
    public final float[] lightShaftTint = {
        SolumUdsLightRayValues.DEFAULT_TINT_R,
        SolumUdsLightRayValues.DEFAULT_TINT_G,
        SolumUdsLightRayValues.DEFAULT_TINT_B
    };
    /** Exact Ultra_Dynamic_Sky CDO default: Enable Sun Lens Flare is zero-initialized false. */
    public boolean lensFlareEnabled = false;
    /** Filament scene-color cloud/opaque-occlusion adapter controls; not exact UDS values. */
    public boolean lensFlareStarburst = false;
    public float sunGlow = 0.48f;
    /** Exact Ultra_Dynamic_Sky CDO Moon Glow Intensity. */
    public float moonGlow = 0.05f;
    /** Exact Ultra_Dynamic_Sky CDO Moon Glow Scale. */
    public float udsMoonGlowScale = UDS_DEFAULT_MOON_GLOW_SCALE;
    public float exposureCompensation = 0.0f;
    public float highlightClamp = 1.0f;
    public float bloomLikeResponse = FILAMENT_DEFAULT_BLOOM_STRENGTH;
    /** Exact Ultra_Dynamic_Sky CDO lens-flare inputs. */
    public float lensFlareIntensity = SolumUdsSunLensFlare.DEFAULT_STRENGTH;
    public float lensFlareBrightnessThreshold =
        SolumUdsSunLensFlare.DEFAULT_BRIGHTNESS_THRESHOLD;
    public float lensFlareScaleElements =
        SolumUdsSunLensFlare.DEFAULT_SCALE_FLARE_ELEMENTS;
    public final float[] lensFlareTint = {
        SolumUdsSunLensFlare.DEFAULT_TINT_R,
        SolumUdsSunLensFlare.DEFAULT_TINT_G,
        SolumUdsSunLensFlare.DEFAULT_TINT_B
    };
    /** Filament scene-color cloud/opaque-occlusion adapter controls; not exact UDS values. */
    public float lensFlareChromaticAberration = 0.004f;
    public float lensFlareGhostCount = 0.0f;
    public float lensFlareGhostSpacing = 0.58f;
    public float lensFlareHaloThickness = 0.0f;
    public float lensFlareHaloRadius = 0.34f;
    public String lensFlarePreset = SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC;

    public float starDensity = 0.62f;
    public float starBrightness = 1.35f;
    public float starSize = 1.05f;
    public float starTwinkleAmount = 0.28f;
    public float starLimitingMagnitude = 6.0f;
    public float milkyWayIntensity = 0.0f;
    public float milkyWaySaturation = 1.0f;
    public float siderealRotationDegrees = 0.0f;
    public final float[] starTint = {0.82f, 0.90f, 1.0f};
    /** Exact UDS default tiling-stars control ownership. */
    public boolean udsExactStarValues = true;
    public boolean udsSimulateRealStars = false;
    public float udsStarIntensity = SolumUdsStarValues.DEFAULT_INTENSITY;
    public float udsStarDaytimeIntensity =
        SolumUdsStarValues.DEFAULT_DAYTIME_INTENSITY;
    public float udsStarTiling = SolumUdsStarValues.DEFAULT_TILING;
    /** Source has no serialized UI range; retained at the exact CDO default in visible UI. */
    public float udsStarSpeed = SolumUdsStarValues.DEFAULT_SPEED;
    /** Source has no serialized UI range; retained at the exact zero CDO default in visible UI. */
    public float udsStarPhase = SolumUdsStarValues.DEFAULT_PHASE;
    public float udsStarTwinkleAmount =
        SolumUdsStarValues.DEFAULT_TWINKLE_AMOUNT;
    public float udsStarTwinkleSpeed =
        SolumUdsStarValues.DEFAULT_TWINKLE_SPEED;
    public final float[] udsStarColor = {
        SolumUdsStarValues.DEFAULT_COLOR_R,
        SolumUdsStarValues.DEFAULT_COLOR_G,
        SolumUdsStarValues.DEFAULT_COLOR_B
    };

    public float cloudCoverage = 0.28f;
    public float cloudDensity = 0.58f;
    public float cloudSoftness = 0.72f;
    /** Exact UDS Ultra_Dynamic_Sky CDO default: Cloud Speed=0.35. */
    public float cloudSpeed = 0.35f;
    public float cloudBrightness = 0.86f;
    public float cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
    public float cloudThicknessKm = UDS_CLOUD_LAYER_HEIGHT_KM;
    public float cloudErosion = 0.42f;
    /** Exact UDS Ultra_Dynamic_Sky CDO default: Formation Change Speed=0.7. */
    public float cloudEvolution = 0.70f;
    public float cloudSilverLining = 0.48f;
    public float cloudWindDirectionDegrees = -125.0f;
    public float cloudShadowStrength = 0.72f;
    public String cloudType = "Cumulus";
    public String cloudQuality = "Low";
    /** Neutral multiplier: Sun/Moon/sky lighting supplies cloud chroma. */
    public final float[] cloudTint = {1.0f, 1.0f, 1.0f};
    public String activeCloudPreset = "UDS Source Default";
    /** Exact UDS Light Ray Intensity CDO default and 0.01..5 UI contract. */
    public float lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;

    /** Hash-gated UDS volumetric-cloud scalar contract; legacy cloud fields remain for state ABI. */
    public boolean udsExactCloudValues = true;
    public float udsCloudCoverage = SolumUdsCloudValues.DEFAULT_COVERAGE;
    public float udsCloudBottomAltitudeKm =
        SolumUdsCloudValues.DEFAULT_BOTTOM_ALTITUDE_KM;
    public float udsCloudLayerHeightScale =
        SolumUdsCloudValues.DEFAULT_LAYER_HEIGHT_SCALE;
    public float udsVolumetricCloudsScale =
        SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE;
    public float udsCloudFormationTextureScale =
        SolumUdsCloudValues.DEFAULT_FORMATION_TEXTURE_SCALE;
    public float udsCloudFormationZShift =
        SolumUdsCloudValues.DEFAULT_FORMATION_Z_SHIFT;
    public float udsCloudErosionIntensity =
        SolumUdsCloudValues.DEFAULT_EROSION_INTENSITY;
    public float udsCloudNoiseScale = SolumUdsCloudValues.DEFAULT_NOISE_SCALE;
    public float udsCloudExtinctionScale =
        SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
    public float udsCloudSpeed = SolumUdsCloudValues.DEFAULT_CLOUD_SPEED;
    /** Effective UDW Wind value (source range 0..10), consumed by exact Cloud movement. */
    public float udsUdwWindValue = SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE;
    /** Exact UDS C4 gate; source zero-init/default is false. */
    public boolean udsCloudsMoveWithTimeOfDay = false;
    /** Exact UDS CDO default and 0..3 UI contract. */
    public float udsCloudTimeOfDayMovementMultiplier = 1.0f;
    public float udsCloudCloseViewSampleRatio =
        SolumUdsCloudViewSamplingValues.DEFAULT_CLOSE_VIEW_SAMPLE_RATIO;
    public int udsVolumetricCloudRenderingMode =
        SolumUdsCloudViewSamplingValues.DEFAULT_VOLUMETRIC_RENDERING_MODE;
    public float udsCloudFormationChangeSpeed =
        SolumUdsCloudValues.DEFAULT_FORMATION_CHANGE_SPEED;
    public float udsCloudHighFrequencyNoise =
        SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_NOISE;
    public float udsCloudHighFrequencyDistortion =
        SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_DISTORTION;
    /** Exact UDS 'Two Layers' switch; CDO default false (unserialized bool). */
    public boolean udsCloudTwoLayers = SolumUdsCloudLayerValues.DEFAULT_TWO_LAYERS;
    public float udsCloudDistanceBetweenLayersKm =
        SolumUdsCloudLayerValues.DEFAULT_DISTANCE_BETWEEN_LAYERS_KM;
    public float udsCloudLayer2ScaleX =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_X;
    public float udsCloudLayer2ScaleY =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_Y;
    public float udsCloudLayer2CoverageScale =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_COVERAGE_SCALE;
    public float udsCloudLayer2MipOffset =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_MIP_OFFSET;
    public float udsCloudLayer2ExtinctionScale =
        SolumUdsCloudLayerValues.DEFAULT_LAYER2_EXTINCTION_SCALE;
    public float udsCloudOvercastTurbulence =
        SolumUdsCloudValues.DEFAULT_OVERCAST_TURBULENCE;
    public float udsCloudMacroScale = SolumUdsCloudValues.DEFAULT_MACRO_SCALE;
    public float udsCloudMacroVariation =
        SolumUdsCloudValues.DEFAULT_MACRO_VARIATION;
    public float udsCloudFormationMipLevel =
        SolumUdsCloudValues.DEFAULT_CLOUDS_MIP_LEVEL;
    public float udsCloudDirectionDegrees =
        SolumUdsCloudValues.DEFAULT_CLOUD_DIRECTION_DEGREES;
    public float udsCloudNoiseVerticalMovement =
        SolumUdsCloudValues.DEFAULT_NOISE_VERTICAL_MOVEMENT;
    /** Exact UDS Game / Real-time starting-cloud behavior; position itself has no public range. */
    public boolean udsRandomizeCloudFormationOnRun =
        SolumUdsCloudValues.DEFAULT_RANDOMIZE_FORMATION_ON_RUN;
    /** Saved Ultra_Dynamic_Sky Clouds Position, kept in the source centimetre coordinate space. */
    public float udsCloudPositionXCm;
    public float udsCloudPositionYCm;
    public float udsCloudPositionZCm;
    /** Saved Ultra_Dynamic_Sky Clouds B Time cache. */
    public float udsCloudsBTime;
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
    /** Exact public UDS Aurora controls; the remaining render boundary is explicit at runtime. */
    public boolean udsExactAuroraControls = true;
    public boolean udsAuroraEnabled = false;
    public float udsAuroraIntensity = SolumUdsAuroraValues.DEFAULT_INTENSITY;
    public float udsAuroraDaytimeIntensity =
        SolumUdsAuroraValues.DEFAULT_DAYTIME_INTENSITY;
    public float udsAuroraTextureScale =
        SolumUdsAuroraValues.DEFAULT_TEXTURE_SCALE;
    public float udsAuroraSpeed = SolumUdsAuroraValues.DEFAULT_SPEED;
    public float udsAuroraShapeChangeSpeed =
        SolumUdsAuroraValues.DEFAULT_SHAPE_CHANGE_SPEED;
    /** Source has no serialized UI range; persisted but intentionally not shown as a slider. */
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
    public final float[] udsAuroraColor1 =
        SolumUdsAuroraValues.DEFAULT_COLOR_1.clone();
    public final float[] udsAuroraColor2 =
        SolumUdsAuroraValues.DEFAULT_COLOR_2.clone();
    public final float[] udsAuroraColor3 =
        SolumUdsAuroraValues.DEFAULT_COLOR_3.clone();

    public float masterVolume = 0.45f;
    public boolean muted = false;
    public float cameraOrbitSensitivity = DEFAULT_CAMERA_ORBIT_SENSITIVITY;
    public float cameraZoomSensitivity = DEFAULT_CAMERA_ZOOM_SENSITIVITY;

    public String activeSkySource = "SOLUM_NATIVE_RAYLEIGH_MIE_DAY";
    public String activeMoonTexture = "UNAVAILABLE";
    public String moonProvenance = "UNAVAILABLE";
    public String postProcessStatus = "baseline_tone_mapping_highlight_clamp_state";
    public String lastCelestialError = "none";
    public boolean udsAtmosphereControlValues = true;
    public float udsSaturation = SolumUdsAtmosphereValues.DEFAULT_SATURATION;
    public float udsNightBrightness =
        SolumUdsAtmosphereValues.DEFAULT_NIGHT_BRIGHTNESS;
    public float udsSkyLightIntensity =
        SolumUdsAtmosphereValues.DEFAULT_SKY_LIGHT_INTENSITY;
    public float udsMieAnisotropyMultiplier =
        SolumUdsAtmosphereValues.DEFAULT_MIE_ANISOTROPY_MULTIPLIER;
    public float udsMieScatteringScaleMultiplier =
        SolumUdsAtmosphereValues.DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER;
    public float udsSkyAtmosphereOvercastLuminance =
        SolumUdsAtmosphereValues.DEFAULT_OVERCAST_LUMINANCE;
    public float udsSunsetAbsorptionIntensity =
        SolumUdsAtmosphereValues.DEFAULT_SUNSET_ABSORPTION_INTENSITY;
    public float udsTwilightAbsorptionIntensity =
        SolumUdsAtmosphereValues.DEFAULT_TWILIGHT_ABSORPTION_INTENSITY;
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
    public final float[] skyArtTint = {1.0f, 1.0f, 1.0f};
    public String activeScenarioPreset = "Clear Noon";

    /**
     * Exact non-persistent QA baseline for the internal R1 diagnostic stage.
     *
     * <p>This retained developer preset helper replaces controls with source-backed exact
     * defaults, executes and persists the UDS random starting-formation writer, enables the
     * exact UDS Sun flare controls, and runs the existing day/night clock so the exact Night
     * Filter can drive stars and Aurora. Only the automatic profiler invokes this helper and
     * restores the saved project snapshot afterward. Normal startup and Load Saved preserve
     * controls after schema migration. Cloud-aware Sun FX and Light Rays remain separate
     * incomplete gates.</p>
     */
    public void applyExactQaStageDefaults() {
        reset();
        applyScenarioPreset("Clear Noon");
        applyCloudPreset("UDS Source Default");
        if (udsRandomizeCloudFormationOnRun) {
            randomizeUdsCloudFormationOnRun();
        }
        cloudQuality = "High Experimental";
        timePaused = false;
        weatherDrivesSky = false;
        smartWeatherEnabled = false;
        udsAuroraEnabled = true;
        // Exact upper endpoint of the verified UDS Aurora Intensity 0..0.3 control. This makes
        // the still-partial Filament Aurora branch observable during the premium QA cycle.
        udsAuroraIntensity = 0.30f;
        // User-selected exact upper endpoint of the verified UDS 0..0.5 source range.
        moonLightLux = 0.50f;
        // The latest device QA sidecars record the user's accepted UDS Sun Scale input 0.47.
        // Keep Reset Sun at the exact 1.2 CDO; only the explicit Premium Stage uses this
        // evidence-backed source-range observation value.
        sunAngularSizeDegrees = 0.47f;
        // Keep the exact UDS Cloud CDO values installed by UDS Source Default. The former
        // device-feedback override forced Volumetric Clouds Scale from 1.0 to 0.55 and enabled
        // the normally-off second layer, creating a thinner repeated shell that contradicted
        // the newer current-APK QA. Weather/layer writers may change these later only after
        // their exact ownership is mapped.
        lightShaftsEnabled = true;
        lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;
        setLightShaftTint(
            SolumUdsLightRayValues.DEFAULT_TINT_R,
            SolumUdsLightRayValues.DEFAULT_TINT_G,
            SolumUdsLightRayValues.DEFAULT_TINT_B);
        applyLensFlarePreset(SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC);
        // Filament v1.71.4 BloomOptions defaults. They are used only for the documented
        // scene-color occlusion adapter while analytic clouds are active.
        lensFlareStarburst = true;
        lensFlareChromaticAberration = 0.005f;
        lensFlareGhostCount = 4.0f;
        lensFlareGhostSpacing = 0.60f;
        lensFlareHaloThickness = 0.10f;
        lensFlareHaloRadius = 0.40f;
        // Accepted P63.4 device-reference value. This is explicitly a Filament
        // project exposure adapter, not an invented UDS atmosphere coefficient.
        exposureCompensationEnabled = true;
        exposureCompensation = 0.20f;
        activeScenarioPreset = "Premium UDS Source Cycle";
        postProcessStatus =
            "user_requested_premium_uds_source_cycle_exact_inputs_partial_adapters";
        sanitize();
    }

    /**
     * Source-backed normal-project state used only when no saved Environment state exists.
     *
     * <p>This is deliberately separate from the internal R1 diagnostic fixture. It enables the
     * complete Premium Environment owner on first launch, while later launches restore the user's
     * saved controls without replaying this method.</p>
     */
    public void applyPremiumProjectFirstRunDefaults() {
        reset();
        applyScenarioPreset("Clear Noon");
        applyCloudPreset("UDS Source Default");
        if (udsRandomizeCloudFormationOnRun) {
            randomizeUdsCloudFormationOnRun();
        }
        // Medium preserves volumetric identity without making the measured High-Experimental
        // path the normal mobile startup policy.
        cloudQuality = "Medium";
        timePaused = false;
        // Exact UDS Dawn/Dusk controls with the user's accepted project day window. This changes
        // only the inputs to the verified UDS Sun trajectory; no replacement curve is authored.
        udsDawnTime = 500.0f;
        udsDuskTime = 2100.0f;
        udsAuroraEnabled = true;
        // The current density-only Cloud owner has no shared transmittance buffer for shafts.
        // Keep the request off instead of presenting a non-executing default as active.
        lightShaftsEnabled = false;
        lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;
        setLightShaftTint(
            SolumUdsLightRayValues.DEFAULT_TINT_R,
            SolumUdsLightRayValues.DEFAULT_TINT_G,
            SolumUdsLightRayValues.DEFAULT_TINT_B);
        applyLensFlarePreset(SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC);
        // P63_4_partly_cloudy_20260724_023944 sidecar: the accepted brighter
        // Filament project baseline used +0.20 EV. Keep it separate from the
        // exact UDS atmosphere control contract.
        exposureCompensationEnabled = true;
        exposureCompensation = 0.20f;
        // Current device QA accepted this physical Sun input for the bundled project scene.
        // Reset Sun remains the exact 1.2 UDS CDO value.
        sunAngularSizeDegrees = 0.47f;
        activeScenarioPreset = "Premium UDS Project Cycle";
        postProcessStatus =
            "normal_project_first_run_exact_inputs_partial_adapters";
        sanitize();
    }

    public void reset() {
        skyEnabled = true; sunEnabled = true; moonEnabled = true; timePaused = true;
        oldIblActive = true; p63IblEnabled = false; cloudsEnabled = true; starsEnabled = true;
        analyticSky = true; analyticSun = true; analyticMoon = true; analyticStars = true;
        analyticClouds = true; legacyCelestialFallback = true;
        precipitationEnabled = true; surfaceWeatherEnabled = true; lightningEnabled = true;
        verifiedWeatherAudioEnabled = true; weatherDrivesSky = false;
        smartWeatherEnabled = false;
        climateProfile = SolumSeasonalWeatherPolicy.TEMPERATE_NORTH;
        proceduralAudioEnabled = false; time = DEFAULT_TIME; timeSpeed = 1.0f;
        dayLengthMinutes = SolumTimeSystem.DEFAULT_DAY_LENGTH_MINUTES;
        resetSun(); resetMoon(); resetStars(); resetClouds(); resetPostProcess(); masterVolume = 0.45f; muted = false;
        cameraOrbitSensitivity = DEFAULT_CAMERA_ORBIT_SENSITIVITY;
        cameraZoomSensitivity = DEFAULT_CAMERA_ZOOM_SENSITIVITY;
        udsAtmosphereControlValues = true;
        udsSaturation = SolumUdsAtmosphereValues.DEFAULT_SATURATION;
        udsNightBrightness = SolumUdsAtmosphereValues.DEFAULT_NIGHT_BRIGHTNESS;
        udsSkyLightIntensity =
            SolumUdsAtmosphereValues.DEFAULT_SKY_LIGHT_INTENSITY;
        udsMieAnisotropyMultiplier =
            SolumUdsAtmosphereValues.DEFAULT_MIE_ANISOTROPY_MULTIPLIER;
        udsMieScatteringScaleMultiplier =
            SolumUdsAtmosphereValues.DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER;
        udsSkyAtmosphereOvercastLuminance =
            SolumUdsAtmosphereValues.DEFAULT_OVERCAST_LUMINANCE;
        udsSunsetAbsorptionIntensity =
            SolumUdsAtmosphereValues.DEFAULT_SUNSET_ABSORPTION_INTENSITY;
        udsTwilightAbsorptionIntensity =
            SolumUdsAtmosphereValues.DEFAULT_TWILIGHT_ABSORPTION_INTENSITY;
        turbidity = 2.4f; rayleigh = 1.0f; mie = 1.0f; mieG = 0.76f; ozone = 1.0f;
        horizonHaze = 0.32f; nightFloor = 0.012f; sunsetSaturation = 1.08f;
        sunsetContrast = 1.05f; horizonWarmth = 0.18f; setSkyArtTint(1.0f, 1.0f, 1.0f);
        activeScenarioPreset = "Clear Noon";
        udsExactAuroraControls = true;
        udsAuroraEnabled = false;
        udsAuroraIntensity = SolumUdsAuroraValues.DEFAULT_INTENSITY;
        udsAuroraDaytimeIntensity = SolumUdsAuroraValues.DEFAULT_DAYTIME_INTENSITY;
        udsAuroraTextureScale = SolumUdsAuroraValues.DEFAULT_TEXTURE_SCALE;
        udsAuroraSpeed = SolumUdsAuroraValues.DEFAULT_SPEED;
        udsAuroraShapeChangeSpeed = SolumUdsAuroraValues.DEFAULT_SHAPE_CHANGE_SPEED;
        udsAuroraPhase = SolumUdsAuroraValues.DEFAULT_PHASE;
        udsAuroraLineExponent = SolumUdsAuroraValues.DEFAULT_LINE_EXPONENT;
        udsAuroraMaskExponent = SolumUdsAuroraValues.DEFAULT_MASK_EXPONENT;
        udsAuroraMaxSamples = SolumUdsAuroraValues.DEFAULT_MAX_SAMPLES;
        udsAuroraSampleStepSize = SolumUdsAuroraValues.DEFAULT_SAMPLE_STEP_SIZE;
        udsAuroraReflectionBrightness =
            SolumUdsAuroraValues.DEFAULT_REFLECTION_BRIGHTNESS;
        setUdsAuroraColor1(
            SolumUdsAuroraValues.DEFAULT_COLOR_1[0],
            SolumUdsAuroraValues.DEFAULT_COLOR_1[1],
            SolumUdsAuroraValues.DEFAULT_COLOR_1[2]);
        setUdsAuroraColor2(
            SolumUdsAuroraValues.DEFAULT_COLOR_2[0],
            SolumUdsAuroraValues.DEFAULT_COLOR_2[1],
            SolumUdsAuroraValues.DEFAULT_COLOR_2[2]);
        setUdsAuroraColor3(
            SolumUdsAuroraValues.DEFAULT_COLOR_3[0],
            SolumUdsAuroraValues.DEFAULT_COLOR_3[1],
            SolumUdsAuroraValues.DEFAULT_COLOR_3[2]);
        activeSkySource = "FILAMENT_ADAPTED_ANALYTIC_SKY";
        lastCelestialError = "none";
    }

    public void resetSun() {
        sunEnabled = true; sunLightLux = UDS_DEFAULT_SUN_LIGHT_INTENSITY_LUX;
        sunVisualBrightness = UDS_DEFAULT_SUN_DISK_INTENSITY;
        sunEmissive = 2.20f; sunEdgeSoftness = 0.72f;
        sunDiscLuminanceNits = 35_000.0f; sunHaloSize = 2.8f; sunHaloFalloff = 5.5f;
        sunBloomContribution = 0.35f; sunExposureWeight = 1.0f;
        sunLimbDarkening = UDS_DEFAULT_SUN_SOFTNESS;
        sunDiscVisibility = 1.0f;
        udsExactSunTrajectory = true; udsDaylightSavingsTime = false;
        udsDawnTime = 600.0f; udsDuskTime = 1800.0f;
        udsSunPitchDegrees = 30.0f; udsSunYawDegrees = 0.0f;
        udsSunVerticalOffset = 0.0f; udsExtendDawnAndDusk = 0.0f;
        sunAngularSizeDegrees = DEFAULT_SUN_ANGULAR_SIZE; sunElevationOffsetDegrees = 0.0f;
        sunGlowEnabled = true; sunGlow = 0.48f; bloomLikeEnabled = true;
        bloomLikeResponse = FILAMENT_DEFAULT_BLOOM_STRENGTH;
        setSunTint(1.0f, 1.0f, 1.0f);
        setSunLightTint(1.0f, 1.0f, 1.0f);
    }

    public void applySunPreset(String preset) {
        if ("Custom".equals(preset)) {
            sanitize(); return;
        }
        float preservedTime = time;
        resetSun();
        time = preservedTime;
        if ("UDS Dawn".equals(preset)) time = udsDawnTime;
        else if ("UDS Noon".equals(preset) || "Physical Noon".equals(preset)) time = 1200.0f;
        else if ("UDS Dusk".equals(preset)) time = udsDuskTime;
        // Legacy names remain load-compatible, but no longer inject invented HDR/size/tint values.
        sanitize();
    }

    public void resetMoon() {
        moonEnabled = true;
        udsExactMoonTrajectory = true;
        udsRenderMoonPhases = true;
        udsMoonPhaseDays = UDS_DEFAULT_MOON_PHASE_DAYS;
        udsMoonPitchDegrees = UDS_DEFAULT_MOON_PITCH_DEGREES;
        udsMoonYawDegrees = UDS_DEFAULT_MOON_YAW_DEGREES;
        udsMoonVerticalOffset = UDS_DEFAULT_MOON_VERTICAL_OFFSET;
        udsMoonOrbitOffset = UDS_DEFAULT_MOON_ORBIT_OFFSET;
        udsMoonTextureRotationDegrees = UDS_DEFAULT_MOON_TEXTURE_ROTATION_DEGREES;
        udsScaleMoonRadiusNearHorizon =
            (float)SolumUdsMoonValues.DEFAULT_HORIZON_RADIUS_SCALE;
        udsMoonTextureIntensityDay = UDS_DEFAULT_MOON_TEXTURE_INTENSITY_DAY;
        udsMoonTextureIntensityNight = UDS_DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT;
        udsMoonPhaseContrast = UDS_DEFAULT_MOON_PHASE_CONTRAST;
        udsMoonDarkSideBrightness = UDS_DEFAULT_MOON_DARK_SIDE_BRIGHTNESS;
        udsMoonCastsShadows = true;
        udsMoonLightingChannel0 = true;
        udsMoonLightingChannel1 = false;
        udsMoonLightingChannel2 = false;
        moonPhase = 1.0f;
        moonPhaseAngleDegrees = 0.0f;
        moonAngularSizeDegrees = DEFAULT_MOON_ANGULAR_SIZE;
        moonVisualBrightness = 0.82f; moonEmissive = 0.36f; moonEdgeSoftness = 0.68f;
        moonVisualLuminanceNits = 2_200.0f; moonEarthshine = 0.018f; moonNormalStrength = 0.32f;
        moonLightLux = 0.15f; moonElevationOffsetDegrees = 0.0f;
        moonGlowEnabled = true; moonGlow = 0.05f;
        udsMoonGlowScale = UDS_DEFAULT_MOON_GLOW_SCALE;
        setMoonTint(0.486328f, 0.574971f, 0.864583f);
        setMoonLightTint(0.445801f, 0.557475f, 0.864583f);
    }

    public void resetStars() {
        starsEnabled = true; starDensity = 0.62f; starBrightness = 1.35f;
        starSize = 1.05f; starTwinkleAmount = 0.28f; starLimitingMagnitude = 6.0f;
        milkyWayIntensity = 0.0f; milkyWaySaturation = 1.0f; siderealRotationDegrees = 0.0f;
        setStarTint(0.82f, 0.90f, 1.0f);
        udsExactStarValues = true;
        udsSimulateRealStars = false;
        udsStarIntensity = SolumUdsStarValues.DEFAULT_INTENSITY;
        udsStarDaytimeIntensity = SolumUdsStarValues.DEFAULT_DAYTIME_INTENSITY;
        udsStarTiling = SolumUdsStarValues.DEFAULT_TILING;
        udsStarSpeed = SolumUdsStarValues.DEFAULT_SPEED;
        udsStarPhase = SolumUdsStarValues.DEFAULT_PHASE;
        udsStarTwinkleAmount = SolumUdsStarValues.DEFAULT_TWINKLE_AMOUNT;
        udsStarTwinkleSpeed = SolumUdsStarValues.DEFAULT_TWINKLE_SPEED;
        setUdsStarColor(
            SolumUdsStarValues.DEFAULT_COLOR_R,
            SolumUdsStarValues.DEFAULT_COLOR_G,
            SolumUdsStarValues.DEFAULT_COLOR_B);
    }

    public void resetClouds() {
        cloudsEnabled = true; cloudCoverage = 0.28f; cloudDensity = 0.58f;
        cloudSoftness = 0.72f; cloudSpeed = 0.35f; cloudBrightness = 0.86f;
        cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
        cloudThicknessKm = UDS_CLOUD_LAYER_HEIGHT_KM; cloudErosion = 0.42f;
        cloudEvolution = 0.70f; cloudSilverLining = 0.48f; cloudQuality = "Low";
        cloudWindDirectionDegrees = -125.0f; cloudShadowStrength = 0.72f; cloudType = "Cumulus";
        activeCloudPreset = "UDS Source Default";
        setCloudTint(1.0f, 1.0f, 1.0f);
        udsExactCloudValues = true;
        udsCloudCoverage = SolumUdsCloudValues.DEFAULT_COVERAGE;
        udsCloudBottomAltitudeKm = SolumUdsCloudValues.DEFAULT_BOTTOM_ALTITUDE_KM;
        udsCloudLayerHeightScale = SolumUdsCloudValues.DEFAULT_LAYER_HEIGHT_SCALE;
        udsVolumetricCloudsScale = SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE;
        udsCloudFormationTextureScale =
            SolumUdsCloudValues.DEFAULT_FORMATION_TEXTURE_SCALE;
        udsCloudFormationZShift = SolumUdsCloudValues.DEFAULT_FORMATION_Z_SHIFT;
        udsCloudErosionIntensity = SolumUdsCloudValues.DEFAULT_EROSION_INTENSITY;
        udsCloudNoiseScale = SolumUdsCloudValues.DEFAULT_NOISE_SCALE;
        udsCloudExtinctionScale = SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE;
        udsCloudSpeed = SolumUdsCloudValues.DEFAULT_CLOUD_SPEED;
        udsUdwWindValue = SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE;
        udsCloudsMoveWithTimeOfDay = false;
        udsCloudTimeOfDayMovementMultiplier = 1.0f;
        udsCloudCloseViewSampleRatio =
            SolumUdsCloudViewSamplingValues.DEFAULT_CLOSE_VIEW_SAMPLE_RATIO;
        udsVolumetricCloudRenderingMode =
            SolumUdsCloudViewSamplingValues.DEFAULT_VOLUMETRIC_RENDERING_MODE;
        udsCloudFormationChangeSpeed =
            SolumUdsCloudValues.DEFAULT_FORMATION_CHANGE_SPEED;
        udsCloudHighFrequencyNoise =
            SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_NOISE;
        udsCloudHighFrequencyDistortion =
            SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_DISTORTION;
        udsCloudOvercastTurbulence =
            SolumUdsCloudValues.DEFAULT_OVERCAST_TURBULENCE;
        udsCloudTwoLayers = SolumUdsCloudLayerValues.DEFAULT_TWO_LAYERS;
        udsCloudDistanceBetweenLayersKm =
            SolumUdsCloudLayerValues.DEFAULT_DISTANCE_BETWEEN_LAYERS_KM;
        udsCloudLayer2ScaleX =
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_X;
        udsCloudLayer2ScaleY =
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_Y;
        udsCloudLayer2CoverageScale =
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_COVERAGE_SCALE;
        udsCloudLayer2MipOffset =
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_MIP_OFFSET;
        udsCloudLayer2ExtinctionScale =
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_EXTINCTION_SCALE;
        udsCloudMacroScale = SolumUdsCloudValues.DEFAULT_MACRO_SCALE;
        udsCloudMacroVariation = SolumUdsCloudValues.DEFAULT_MACRO_VARIATION;
        udsCloudFormationMipLevel = SolumUdsCloudValues.DEFAULT_CLOUDS_MIP_LEVEL;
        udsCloudDirectionDegrees =
            SolumUdsCloudValues.DEFAULT_CLOUD_DIRECTION_DEGREES;
        udsCloudNoiseVerticalMovement =
            SolumUdsCloudValues.DEFAULT_NOISE_VERTICAL_MOVEMENT;
        udsRandomizeCloudFormationOnRun =
            SolumUdsCloudValues.DEFAULT_RANDOMIZE_FORMATION_ON_RUN;
        udsCloudPositionXCm = 0.0f;
        udsCloudPositionYCm = 0.0f;
        udsCloudPositionZCm = 0.0f;
        udsCloudsBTime = 0.0f;
        udsCloudMultiscatteringPhase1 =
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_1;
        udsCloudMultiscatteringPhase2 =
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_2;
        udsCloudMultiscatteringLightIntensity =
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_INTENSITY;
        udsCloudMultiscatteringLightOcclusion =
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION;
        udsCloudMultiscatteringEccentricity =
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_ECCENTRICITY;
    }

    /**
     * Ultra_Dynamic_Sky `Starting Cloud Formation`:
     * Clouds Position = RandomUnitVector * Cloud Texture Pan Scale.
     *
     * <p>The generated source-space vector is persisted, so ordinary renderer rebuilds and
     * saved-state loads do not silently choose a different FormationVolume slice.</p>
     */
    public void randomizeUdsCloudFormationOnRun() {
        ThreadLocalRandom random = ThreadLocalRandom.current();
        double z = random.nextDouble(-1.0, 1.0);
        double azimuth = random.nextDouble(0.0, Math.PI * 2.0);
        double horizontal = Math.sqrt(Math.max(0.0, 1.0 - z * z));
        float panScaleCm = SolumUdsCloudValues.currentBaseCloudScaleKm(
            udsCloudFormationTextureScale, udsVolumetricCloudsScale) * 100_000.0f;
        udsCloudPositionXCm =
            (float)(horizontal * Math.cos(azimuth) * panScaleCm);
        udsCloudPositionYCm =
            (float)(horizontal * Math.sin(azimuth) * panScaleCm);
        udsCloudPositionZCm = (float)(z * panScaleCm);
        udsCloudsBTime = 0.0f;
    }

    /**
     * Replays the exact UDS random-unit-vector formation topology from a stable QA-only seed.
     *
     * <p>This does not change the extracted production Randomize Formation on Run control.
     * It exists only so two attributed captures can use the same Cloud coordinates.</p>
     */
    public void applyDeterministicQaCloudFormation(long diagnosticSeed) {
        Random random = new Random(diagnosticSeed);
        double z = random.nextDouble() * 2.0 - 1.0;
        double azimuth = random.nextDouble() * Math.PI * 2.0;
        double horizontal = Math.sqrt(Math.max(0.0, 1.0 - z * z));
        float panScaleCm = SolumUdsCloudValues.currentBaseCloudScaleKm(
            udsCloudFormationTextureScale, udsVolumetricCloudsScale) * 100_000.0f;
        udsCloudPositionXCm =
            (float)(horizontal * Math.cos(azimuth) * panScaleCm);
        udsCloudPositionYCm =
            (float)(horizontal * Math.sin(azimuth) * panScaleCm);
        udsCloudPositionZCm = (float)(z * panScaleCm);
        udsCloudsBTime = 0.0f;
    }

    public void applyCloudPreset(String preset) {
        if ("Clear".equals(preset)) {
            udsExactCloudValues = true;
            cloudsEnabled = false; cloudCoverage = 0.0f; cloudDensity = 0.35f; cloudSoftness = 0.80f;
            cloudSpeed = 0.16f; cloudEvolution = 0.20f; cloudBrightness = 1.0f;
            cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
            cloudThicknessKm = UDS_CLOUD_LAYER_HEIGHT_KM; setCloudTint(1.0f, 1.0f, 1.0f);
            cloudType = "Cumulus";
        } else if ("Light Clouds".equals(preset)
                || "UDS Source Default".equals(preset)) {
            resetClouds();
            preset = "UDS Source Default";
        } else if ("Partly Cloudy".equals(preset)) {
            udsExactCloudValues = false;
            cloudsEnabled = true; cloudCoverage = 0.48f; cloudDensity = 0.62f; cloudSoftness = 0.70f;
            cloudSpeed = 0.28f; cloudEvolution = 0.36f; cloudBrightness = 0.88f;
            cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
            cloudThicknessKm = 0.80f; setCloudTint(1.0f, 1.0f, 1.0f);
            cloudType = "Cumulus";
        } else if ("Cloudy".equals(preset)) {
            udsExactCloudValues = false;
            cloudsEnabled = true; cloudCoverage = 0.82f; cloudDensity = 0.78f; cloudSoftness = 0.62f;
            cloudSpeed = 0.20f; cloudEvolution = 0.24f; cloudBrightness = 0.76f;
            cloudHeightKm = 0.55f; cloudThicknessKm = 0.95f; setCloudTint(0.86f, 0.90f, 0.98f);
            cloudType = "Stratocumulus";
        } else if ("Sunset Clouds".equals(preset)) {
            udsExactCloudValues = false;
            cloudsEnabled = true; cloudCoverage = 0.55f; cloudDensity = 0.66f; cloudSoftness = 0.72f;
            cloudSpeed = 0.24f; cloudEvolution = 0.30f; cloudBrightness = 0.92f; time = 1800.0f;
            cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
            cloudThicknessKm = 0.78f; setCloudTint(1.0f, 1.0f, 1.0f);
            cloudType = "Cumulus";
        } else if ("Night Clouds".equals(preset)) {
            udsExactCloudValues = false;
            cloudsEnabled = true; cloudCoverage = 0.42f; cloudDensity = 0.70f; cloudSoftness = 0.68f;
            cloudSpeed = 0.18f; cloudEvolution = 0.22f; cloudBrightness = 0.44f; time = 0.0f;
            cloudHeightKm = UDS_CLOUD_BOTTOM_ALTITUDE_KM;
            cloudThicknessKm = 0.82f; setCloudTint(0.84f, 0.90f, 1.0f);
            cloudType = "Stratocumulus";
        } else {
            resetClouds();
            preset = "UDS Source Default";
        }
        activeCloudPreset = udsExactCloudValues || "Clear".equals(preset)
            ? preset : "Approx · " + preset;
        sanitize();
    }

    public void applyScenarioPreset(String preset) {
        timePaused = true;
        if (!"Aurora Night".equals(preset)) udsAuroraEnabled = false;
        if ("Clear Noon".equals(preset)) { time = 1200.0f; applyCloudPreset("Clear"); applySunPreset("Physical Noon"); }
        else if ("Golden Hour".equals(preset)) { time = 1700.0f; applyCloudPreset("Light Clouds"); applySunPreset("Golden Hour"); }
        else if ("Sunset".equals(preset)) { time = 1800.0f; applyCloudPreset("Light Clouds"); applySunPreset("Golden Hour"); }
        else if ("Civil Twilight".equals(preset)) { time = 1900.0f; applyCloudPreset("Clear"); }
        else if ("Clear Midnight".equals(preset)) { time = 0.0f; applyCloudPreset("Clear"); }
        else if ("Quarter Moon".equals(preset)) {
            time = 0.0f;
            udsMoonPhaseDays = SolumUdsMoonValues.phaseDaysFromManualAngle(90.0f);
            applyCloudPreset("Clear");
        } else if ("Crescent Moon".equals(preset)) {
            time = 0.0f;
            udsMoonPhaseDays = SolumUdsMoonValues.phaseDaysFromManualAngle(150.0f);
            applyCloudPreset("Clear");
        } else if ("Full Moon".equals(preset)) {
            time = 0.0f;
            udsMoonPhaseDays = UDS_DEFAULT_MOON_PHASE_DAYS;
            applyCloudPreset("Clear");
        }
        else if ("Milky Way Night".equals(preset)) { time = 0.0f; milkyWayIntensity = 0.75f; starsEnabled = true; applyCloudPreset("Clear"); }
        else if ("Aurora Night".equals(preset)) {
            time = 0.0f;
            udsAuroraEnabled = true;
            // Exact upper endpoint of the verified UDS Aurora Intensity 0..0.3 control.
            udsAuroraIntensity = 0.30f;
            udsAuroraDaytimeIntensity = SolumUdsAuroraValues.DEFAULT_DAYTIME_INTENSITY;
            starsEnabled = true;
            // Keep the QA scenario on an exact writer. The former legacy cloud override silently
            // disabled udsExactCloudValues and could hide the already-partial Aurora material.
            applyCloudPreset("Clear");
        }
        else if ("Light Clouds".equals(preset) || "Partly Cloudy".equals(preset)
                || "Sunset Clouds".equals(preset) || "Night Clouds".equals(preset)) { applyCloudPreset(preset); }
        else if ("Overcast".equals(preset)) { applyCloudPreset("Cloudy"); applySunPreset("Overcast"); }
        activeScenarioPreset = preset;
        sanitize();
    }

    public void resetPostProcess() {
        sunGlowEnabled = true; moonGlowEnabled = true; exposureCompensationEnabled = false;
        highlightClampEnabled = true; bloomLikeEnabled = true; lightShaftsEnabled = false;
        lensFlareEnabled = false; lensFlareStarburst = false;
        sunGlow = 0.48f; moonGlow = 0.05f; exposureCompensation = 0.0f;
        highlightClamp = 1.0f; bloomLikeResponse = FILAMENT_DEFAULT_BLOOM_STRENGTH;
        lensFlareIntensity = SolumUdsSunLensFlare.DEFAULT_STRENGTH;
        lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;
        setLightShaftTint(
            SolumUdsLightRayValues.DEFAULT_TINT_R,
            SolumUdsLightRayValues.DEFAULT_TINT_G,
            SolumUdsLightRayValues.DEFAULT_TINT_B);
        lensFlareBrightnessThreshold = SolumUdsSunLensFlare.DEFAULT_BRIGHTNESS_THRESHOLD;
        lensFlareScaleElements = SolumUdsSunLensFlare.DEFAULT_SCALE_FLARE_ELEMENTS;
        setLensFlareTint(SolumUdsSunLensFlare.DEFAULT_TINT_R,
            SolumUdsSunLensFlare.DEFAULT_TINT_G, SolumUdsSunLensFlare.DEFAULT_TINT_B);
        lensFlareChromaticAberration = 0.004f;
        lensFlareGhostCount = 0.0f; lensFlareGhostSpacing = 0.58f;
        lensFlareHaloThickness = 0.0f; lensFlareHaloRadius = 0.34f;
        lensFlarePreset = SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC;
        postProcessStatus = "baseline_tone_mapping_exact_uds_sun_flare_default_off";
    }

    public void applyLensFlarePreset(String preset) {
        if ("Off".equals(preset)) {
            lensFlareEnabled = false;
            lensFlarePreset = SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC;
        } else if (SolumUdsSunLensFlare.PRESET_ANAMORPHIC.equals(preset)
                || SolumUdsSunLensFlare.PRESET_35MM_PRIME.equals(preset)
                || SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC.equals(preset)) {
            lensFlareEnabled = true;
            lensFlarePreset = preset;
        } else {
            lensFlareEnabled = true;
            lensFlarePreset = SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC;
        }
        sanitize();
    }

    public void setLensFlareTint(float red, float green, float blue) {
        lensFlareTint[0] = finiteClamp(red, 0.0f, 16.0f,
            SolumUdsSunLensFlare.DEFAULT_TINT_R);
        lensFlareTint[1] = finiteClamp(green, 0.0f, 16.0f,
            SolumUdsSunLensFlare.DEFAULT_TINT_G);
        lensFlareTint[2] = finiteClamp(blue, 0.0f, 16.0f,
            SolumUdsSunLensFlare.DEFAULT_TINT_B);
    }

    public void setLightShaftTint(float red, float green, float blue) {
        lightShaftTint[0] = finiteClamp(red, 0.0f, 16.0f,
            SolumUdsLightRayValues.DEFAULT_TINT_R);
        lightShaftTint[1] = finiteClamp(green, 0.0f, 16.0f,
            SolumUdsLightRayValues.DEFAULT_TINT_G);
        lightShaftTint[2] = finiteClamp(blue, 0.0f, 16.0f,
            SolumUdsLightRayValues.DEFAULT_TINT_B);
    }

    public void setSunTint(float red, float green, float blue) {
        sunTint[0] = finiteClamp(red, 0.0f, 1.0f, 1.0f);
        sunTint[1] = finiteClamp(green, 0.0f, 1.0f, 1.0f);
        sunTint[2] = finiteClamp(blue, 0.0f, 1.0f, 1.0f);
    }

    public void setSunLightTint(float red, float green, float blue) {
        sunLightTint[0] = finiteClamp(red, 0.0f, 1.0f, 1.0f);
        sunLightTint[1] = finiteClamp(green, 0.0f, 1.0f, 1.0f);
        sunLightTint[2] = finiteClamp(blue, 0.0f, 1.0f, 1.0f);
    }

    public void setMoonTint(float red, float green, float blue) {
        moonTint[0] = finiteClamp(red, 0.0f, 1.0f, 0.486328f);
        moonTint[1] = finiteClamp(green, 0.0f, 1.0f, 0.574971f);
        moonTint[2] = finiteClamp(blue, 0.0f, 1.0f, 0.864583f);
    }

    public void setMoonLightTint(float red, float green, float blue) {
        moonLightTint[0] = finiteClamp(red, 0.0f, 1.0f, 0.445801f);
        moonLightTint[1] = finiteClamp(green, 0.0f, 1.0f, 0.557475f);
        moonLightTint[2] = finiteClamp(blue, 0.0f, 1.0f, 0.864583f);
    }

    public void setStarTint(float red, float green, float blue) {
        starTint[0] = finiteClamp(red, 0.0f, 1.0f, 0.82f);
        starTint[1] = finiteClamp(green, 0.0f, 1.0f, 0.90f);
        starTint[2] = finiteClamp(blue, 0.0f, 1.0f, 1.0f);
    }

    public void setUdsStarColor(float red, float green, float blue) {
        udsStarColor[0] = finiteClamp(
            red, 0.0f, 1.0f, SolumUdsStarValues.DEFAULT_COLOR_R);
        udsStarColor[1] = finiteClamp(
            green, 0.0f, 1.0f, SolumUdsStarValues.DEFAULT_COLOR_G);
        udsStarColor[2] = finiteClamp(
            blue, 0.0f, 1.0f, SolumUdsStarValues.DEFAULT_COLOR_B);
    }

    public void setCloudTint(float red, float green, float blue) {
        cloudTint[0] = finiteClamp(red, 0.0f, 1.0f, 0.92f);
        cloudTint[1] = finiteClamp(green, 0.0f, 1.0f, 0.95f);
        cloudTint[2] = finiteClamp(blue, 0.0f, 1.0f, 1.0f);
    }

    public void setSkyArtTint(float red, float green, float blue) {
        skyArtTint[0] = finiteClamp(red, 0.0f, 2.0f, 1.0f);
        skyArtTint[1] = finiteClamp(green, 0.0f, 2.0f, 1.0f);
        skyArtTint[2] = finiteClamp(blue, 0.0f, 2.0f, 1.0f);
    }

    public void setUdsAuroraColor1(float red, float green, float blue) {
        setAuroraColor(
            udsAuroraColor1, SolumUdsAuroraValues.DEFAULT_COLOR_1, red, green, blue);
    }

    public void setUdsAuroraColor2(float red, float green, float blue) {
        setAuroraColor(
            udsAuroraColor2, SolumUdsAuroraValues.DEFAULT_COLOR_2, red, green, blue);
    }

    public void setUdsAuroraColor3(float red, float green, float blue) {
        setAuroraColor(
            udsAuroraColor3, SolumUdsAuroraValues.DEFAULT_COLOR_3, red, green, blue);
    }

    private static void setAuroraColor(
            float[] target, float[] fallback, float red, float green, float blue) {
        target[0] = finiteClamp(red, 0.0f, 1.0f, fallback[0]);
        target[1] = finiteClamp(green, 0.0f, 1.0f, fallback[1]);
        target[2] = finiteClamp(blue, 0.0f, 1.0f, fallback[2]);
    }

    public void sanitize() {
        time = finiteClamp(time, 0.0f, 2400.0f, DEFAULT_TIME);
        timeSpeed = finiteClamp(timeSpeed, 0.0f, 8.0f, 1.0f);
        dayLengthMinutes = finiteClamp(dayLengthMinutes, 1.0f, 1440.0f, SolumTimeSystem.DEFAULT_DAY_LENGTH_MINUTES);
        sunLightLux = finiteClamp(sunLightLux, 0.0f, SolumAnalyticSkyMaterial.SUN_LUX_SAFETY_MAX,
            UDS_DEFAULT_SUN_LIGHT_INTENSITY_LUX);
        sunVisualBrightness = finiteClamp(sunVisualBrightness, 0.0f, 20.0f,
            UDS_DEFAULT_SUN_DISK_INTENSITY);
        sunEmissive = finiteClamp(sunEmissive, 0.0f, SUN_EMISSIVE_GAIN_SAFETY_MAX, 2.20f);
        sunDiscLuminanceNits = finiteClamp(sunDiscLuminanceNits, 0.0f,
            SolumAnalyticSkyMaterial.SUN_LUMINANCE_SAFETY_MAX_NITS, 35_000.0f);
        sunHaloSize = finiteClamp(sunHaloSize, 0.1f, 64.0f, 2.8f);
        sunHaloFalloff = finiteClamp(sunHaloFalloff, 0.1f, 100.0f, 5.5f);
        sunBloomContribution = finiteClamp(sunBloomContribution, 0.0f, 32.0f, 0.35f);
        sunExposureWeight = finiteClamp(sunExposureWeight, 0.001f, 32.0f, 1.0f);
        sunLimbDarkening = finiteClamp(sunLimbDarkening, 0.5f, 8.0f, UDS_DEFAULT_SUN_SOFTNESS);
        sunDiscVisibility = finiteClamp(sunDiscVisibility, 0.0f, 1.0f, 1.0f);
        sunEdgeSoftness = finiteClamp(sunEdgeSoftness, 0.0f, 1.0f, 0.72f);
        sunAngularSizeDegrees = finiteClamp(sunAngularSizeDegrees, 0.02f, 10.0f, DEFAULT_SUN_ANGULAR_SIZE);
        sunElevationOffsetDegrees = finiteClamp(sunElevationOffsetDegrees, -90.0f, 90.0f, 0.0f);
        udsDawnTime = finiteClamp(udsDawnTime, 50.0f, 2350.0f, 600.0f);
        udsDuskTime = finiteClamp(udsDuskTime, 50.0f, 2350.0f, 1800.0f);
        if (udsDawnTime >= udsDuskTime) { udsDawnTime = 600.0f; udsDuskTime = 1800.0f; }
        udsSunPitchDegrees = finiteClamp(udsSunPitchDegrees, -85.0f, 85.0f, 30.0f);
        udsSunYawDegrees = finiteClamp(udsSunYawDegrees, 0.0f, 360.0f, 0.0f);
        udsSunVerticalOffset = finiteClamp(udsSunVerticalOffset, -1.0f, 1.0f, 0.0f);
        udsExtendDawnAndDusk = finiteClamp(udsExtendDawnAndDusk, 0.0f, 4.0f, 0.0f);
        udsMoonPhaseDays = finiteClamp(udsMoonPhaseDays, 0.0f,
            (float)SolumUdsMoonValues.LUNAR_CYCLE_DAYS, UDS_DEFAULT_MOON_PHASE_DAYS);
        moonPhaseAngleDegrees = SolumUdsMoonValues.phaseAngleDegrees(udsMoonPhaseDays);
        moonPhase = SolumUdsMoonValues.currentMoonLitPercent(
            udsMoonPhaseDays, moonEnabled, udsRenderMoonPhases);
        udsMoonPitchDegrees = finiteClamp(udsMoonPitchDegrees, -180.0f, 180.0f,
            UDS_DEFAULT_MOON_PITCH_DEGREES);
        udsMoonYawDegrees = finiteClamp(udsMoonYawDegrees, -360.0f, 360.0f,
            UDS_DEFAULT_MOON_YAW_DEGREES);
        udsMoonVerticalOffset = finiteClamp(udsMoonVerticalOffset, -1.0f, 1.0f,
            UDS_DEFAULT_MOON_VERTICAL_OFFSET);
        udsMoonOrbitOffset = finiteClamp(udsMoonOrbitOffset, 0.0f, 1.0f,
            UDS_DEFAULT_MOON_ORBIT_OFFSET);
        udsMoonTextureRotationDegrees = finiteClamp(udsMoonTextureRotationDegrees,
            0.0f, 360.0f, UDS_DEFAULT_MOON_TEXTURE_ROTATION_DEGREES);
        udsScaleMoonRadiusNearHorizon = finiteClamp(udsScaleMoonRadiusNearHorizon,
            0.1f, 10.0f, (float)SolumUdsMoonValues.DEFAULT_HORIZON_RADIUS_SCALE);
        udsMoonTextureIntensityDay = finiteClamp(udsMoonTextureIntensityDay,
            0.0f, 1.0f, UDS_DEFAULT_MOON_TEXTURE_INTENSITY_DAY);
        udsMoonTextureIntensityNight = finiteClamp(udsMoonTextureIntensityNight,
            0.0f, 1.0f, UDS_DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT);
        udsMoonPhaseContrast = finiteClamp(udsMoonPhaseContrast, 1.0f, 4.0f,
            UDS_DEFAULT_MOON_PHASE_CONTRAST);
        udsMoonDarkSideBrightness = finiteClamp(udsMoonDarkSideBrightness, 0.0f, 1.0f,
            UDS_DEFAULT_MOON_DARK_SIDE_BRIGHTNESS);
        moonAngularSizeDegrees = finiteClamp(moonAngularSizeDegrees, 0.02f, 10.0f, DEFAULT_MOON_ANGULAR_SIZE);
        moonVisualBrightness = finiteClamp(moonVisualBrightness, 0.0f, 2.0f, 0.82f);
        moonVisualLuminanceNits = finiteClamp(moonVisualLuminanceNits, 0.0f,
            SolumAnalyticSkyMaterial.MOON_LUMINANCE_SAFETY_MAX_NITS, 2_200.0f);
        moonEarthshine = finiteClamp(moonEarthshine, 0.0f, 1.0f, 0.018f);
        moonNormalStrength = finiteClamp(moonNormalStrength, 0.0f, 8.0f, 0.32f);
        moonEmissive = finiteClamp(moonEmissive, 0.0f, 1.5f, 0.36f);
        moonEdgeSoftness = finiteClamp(moonEdgeSoftness, 0.0f, 1.0f, 0.68f);
        moonLightLux = finiteClamp(moonLightLux, 0.0f, SolumAnalyticSkyMaterial.MOON_LUX_SAFETY_MAX, 0.15f);
        moonElevationOffsetDegrees = finiteClamp(moonElevationOffsetDegrees, -90.0f, 90.0f, 0.0f);
        sunGlow = finiteClamp(sunGlow, 0.0f, 1.0f, 0.48f);
        moonGlow = finiteClamp(moonGlow, 0.0f, 0.2f, 0.05f);
        udsMoonGlowScale = finiteClamp(
            udsMoonGlowScale, 0.0f, 2.0f, UDS_DEFAULT_MOON_GLOW_SCALE);
        exposureCompensation = finiteClamp(exposureCompensation, -1.0f, 1.0f, 0.0f);
        highlightClamp = finiteClamp(highlightClamp, 0.50f, 1.0f, 1.0f);
        bloomLikeResponse = finiteClamp(
            bloomLikeResponse, 0.0f, 1.0f, FILAMENT_DEFAULT_BLOOM_STRENGTH);
        lensFlareIntensity = finiteClamp(lensFlareIntensity, 0.0f, 16.0f,
            SolumUdsSunLensFlare.DEFAULT_STRENGTH);
        lensFlareBrightnessThreshold = finiteClamp(lensFlareBrightnessThreshold,
            0.0f, 1.0f, SolumUdsSunLensFlare.DEFAULT_BRIGHTNESS_THRESHOLD);
        lensFlareScaleElements = finiteClamp(lensFlareScaleElements,
            0.0001f, 100.0f, SolumUdsSunLensFlare.DEFAULT_SCALE_FLARE_ELEMENTS);
        setLensFlareTint(lensFlareTint[0], lensFlareTint[1], lensFlareTint[2]);
        if (!SolumUdsSunLensFlare.PRESET_ANAMORPHIC.equals(lensFlarePreset)
                && !SolumUdsSunLensFlare.PRESET_35MM_PRIME.equals(lensFlarePreset)
                && !SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC.equals(lensFlarePreset)) {
            lensFlarePreset = SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC;
        }
        lensFlareChromaticAberration = finiteClamp(lensFlareChromaticAberration, 0.0f, 0.05f, 0.004f);
        lensFlareGhostCount = finiteClamp(lensFlareGhostCount, 0.0f, 8.0f, 0.0f);
        lensFlareGhostSpacing = finiteClamp(lensFlareGhostSpacing, 0.0f, 0.95f, 0.58f);
        lensFlareHaloThickness = finiteClamp(lensFlareHaloThickness, 0.0f, 0.25f, 0.0f);
        lensFlareHaloRadius = finiteClamp(lensFlareHaloRadius, 0.0f, 0.5f, 0.34f);
        starDensity = finiteClamp(starDensity, 0.0f, 1.0f, 0.62f);
        starBrightness = finiteClamp(starBrightness, 0.0f, 32.0f, 1.35f);
        starSize = finiteClamp(starSize, 0.10f, 8.0f, 1.05f);
        starTwinkleAmount = finiteClamp(starTwinkleAmount, 0.0f, 4.0f, 0.28f);
        starLimitingMagnitude = finiteClamp(starLimitingMagnitude, 0.0f, 32.0f, 6.0f);
        milkyWayIntensity = finiteClamp(milkyWayIntensity, 0.0f, 16.0f, 0.0f);
        milkyWaySaturation = finiteClamp(milkyWaySaturation, 0.0f, 8.0f, 1.0f);
        siderealRotationDegrees = finiteClamp(siderealRotationDegrees, -3600.0f, 3600.0f, 0.0f);
        udsStarIntensity = finiteClamp(
            udsStarIntensity, 0.0f, 8.0f, SolumUdsStarValues.DEFAULT_INTENSITY);
        udsStarDaytimeIntensity = finiteClamp(
            udsStarDaytimeIntensity, 0.0f, 5.0f,
            SolumUdsStarValues.DEFAULT_DAYTIME_INTENSITY);
        udsStarTiling = finiteClamp(
            udsStarTiling, 1.0f, 10.0f, SolumUdsStarValues.DEFAULT_TILING);
        if (!Float.isFinite(udsStarSpeed)) udsStarSpeed = SolumUdsStarValues.DEFAULT_SPEED;
        if (!Float.isFinite(udsStarPhase)) udsStarPhase = SolumUdsStarValues.DEFAULT_PHASE;
        udsStarTwinkleAmount = finiteClamp(
            udsStarTwinkleAmount, 0.0f, 1.0f,
            SolumUdsStarValues.DEFAULT_TWINKLE_AMOUNT);
        udsStarTwinkleSpeed = finiteClamp(
            udsStarTwinkleSpeed, 0.0f, 2.0f,
            SolumUdsStarValues.DEFAULT_TWINKLE_SPEED);
        cloudCoverage = finiteClamp(cloudCoverage, 0.0f, 1.0f, 0.28f);
        cloudDensity = finiteClamp(cloudDensity, 0.0f, 1.0f, 0.58f);
        cloudSoftness = finiteClamp(cloudSoftness, 0.0f, 1.0f, 0.72f);
        cloudSpeed = finiteClamp(cloudSpeed, 0.0f, 20.0f, 0.35f);
        cloudBrightness = finiteClamp(cloudBrightness, 0.0f, 8.0f, 0.86f);
        cloudHeightKm = finiteClamp(cloudHeightKm, 0.1f, 100.0f, UDS_CLOUD_BOTTOM_ALTITUDE_KM);
        cloudThicknessKm = finiteClamp(cloudThicknessKm, 0.01f, 50.0f, UDS_CLOUD_LAYER_HEIGHT_KM);
        cloudErosion = finiteClamp(cloudErosion, 0.0f, 1.0f, 0.42f);
        cloudEvolution = finiteClamp(cloudEvolution, 0.0f, 20.0f, 0.70f);
        cloudSilverLining = finiteClamp(cloudSilverLining, 0.0f, 10.0f, 0.48f);
        cloudWindDirectionDegrees = finiteClamp(cloudWindDirectionDegrees, -3600.0f, 3600.0f, -125.0f);
        cloudShadowStrength = finiteClamp(cloudShadowStrength, 0.0f, 1.0f, 0.72f);
        lightShaftStrength = finiteClamp(
            lightShaftStrength,
            SolumUdsLightRayValues.UI_MIN_INTENSITY,
            SolumUdsLightRayValues.UI_MAX_INTENSITY,
            SolumUdsLightRayValues.DEFAULT_INTENSITY);
        setLightShaftTint(
            lightShaftTint[0], lightShaftTint[1], lightShaftTint[2]);
        udsCloudCoverage = finiteClamp(udsCloudCoverage, 0.0f, 10.0f,
            SolumUdsCloudValues.DEFAULT_COVERAGE);
        udsCloudBottomAltitudeKm = finiteClamp(udsCloudBottomAltitudeKm, -2.0f, 2.0f,
            SolumUdsCloudValues.DEFAULT_BOTTOM_ALTITUDE_KM);
        udsCloudLayerHeightScale = finiteClamp(udsCloudLayerHeightScale, 0.1f, 2.0f,
            SolumUdsCloudValues.DEFAULT_LAYER_HEIGHT_SCALE);
        udsVolumetricCloudsScale = finiteClamp(udsVolumetricCloudsScale, 0.05f, 5.0f,
            SolumUdsCloudValues.DEFAULT_VOLUMETRIC_SCALE);
        udsCloudFormationTextureScale = finiteClamp(
            udsCloudFormationTextureScale, 0.2f, 3.0f,
            SolumUdsCloudValues.DEFAULT_FORMATION_TEXTURE_SCALE);
        udsCloudFormationZShift = finiteClamp(
            udsCloudFormationZShift, 0.0f, 0.4f,
            SolumUdsCloudValues.DEFAULT_FORMATION_Z_SHIFT);
        udsCloudErosionIntensity = finiteClamp(udsCloudErosionIntensity, 0.0f, 2.0f,
            SolumUdsCloudValues.DEFAULT_EROSION_INTENSITY);
        udsCloudNoiseScale = finiteClamp(udsCloudNoiseScale, 0.3f, 4.0f,
            SolumUdsCloudValues.DEFAULT_NOISE_SCALE);
        udsCloudExtinctionScale = finiteClamp(udsCloudExtinctionScale, 0.1f, 25.0f,
            SolumUdsCloudValues.DEFAULT_EXTINCTION_SCALE);
        udsCloudSpeed = finiteClamp(udsCloudSpeed, 0.0f, 5.0f,
            SolumUdsCloudValues.DEFAULT_CLOUD_SPEED);
        udsCloudTimeOfDayMovementMultiplier = finiteClamp(
            udsCloudTimeOfDayMovementMultiplier, 0.0f, 3.0f, 1.0f);
        udsCloudCloseViewSampleRatio = finiteClamp(
            udsCloudCloseViewSampleRatio,
            SolumUdsCloudViewSamplingValues.MIN_CLOSE_VIEW_SAMPLE_RATIO,
            SolumUdsCloudViewSamplingValues.MAX_CLOSE_VIEW_SAMPLE_RATIO,
            SolumUdsCloudViewSamplingValues.DEFAULT_CLOSE_VIEW_SAMPLE_RATIO);
        udsVolumetricCloudRenderingMode =
            SolumUdsCloudViewSamplingValues.clampRenderingMode(
                udsVolumetricCloudRenderingMode);
        udsCloudFormationChangeSpeed = finiteClamp(
            udsCloudFormationChangeSpeed, 0.0f, 1.5f,
            SolumUdsCloudValues.DEFAULT_FORMATION_CHANGE_SPEED);
        udsUdwWindValue = finiteClamp(udsUdwWindValue, 0.0f, 10.0f,
            SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE);
        udsCloudHighFrequencyNoise = finiteClamp(
            udsCloudHighFrequencyNoise, -0.5f, 0.5f,
            SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_NOISE);
        udsCloudHighFrequencyDistortion = finiteClamp(
            udsCloudHighFrequencyDistortion, 0.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_HIGH_FREQUENCY_DISTORTION);
        udsCloudOvercastTurbulence = finiteClamp(
            udsCloudOvercastTurbulence, 0.0f, 3.0f,
            SolumUdsCloudValues.DEFAULT_OVERCAST_TURBULENCE);
        udsCloudDistanceBetweenLayersKm = finiteClamp(
            udsCloudDistanceBetweenLayersKm, 0.0f, 2.0f,
            SolumUdsCloudLayerValues.DEFAULT_DISTANCE_BETWEEN_LAYERS_KM);
        udsCloudLayer2ScaleX = finiteClamp(
            udsCloudLayer2ScaleX, 0.1f, 2.0f,
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_X);
        udsCloudLayer2ScaleY = finiteClamp(
            udsCloudLayer2ScaleY, 0.1f, 2.0f,
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_CLOUD_SCALE_Y);
        udsCloudLayer2CoverageScale = finiteClamp(
            udsCloudLayer2CoverageScale, -3.0f, 3.0f,
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_COVERAGE_SCALE);
        udsCloudLayer2MipOffset = finiteClamp(
            udsCloudLayer2MipOffset, 0.0f, 5.0f,
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_MIP_OFFSET);
        udsCloudLayer2ExtinctionScale = finiteClamp(
            udsCloudLayer2ExtinctionScale, 0.0f, 2.0f,
            SolumUdsCloudLayerValues.DEFAULT_LAYER2_EXTINCTION_SCALE);
        udsCloudMacroScale = finiteClamp(udsCloudMacroScale, 0.5f, 5.0f,
            SolumUdsCloudValues.DEFAULT_MACRO_SCALE);
        udsCloudMacroVariation = finiteClamp(udsCloudMacroVariation, -1.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MACRO_VARIATION);
        udsCloudFormationMipLevel = finiteClamp(
            udsCloudFormationMipLevel, 0.0f, 4.0f,
            SolumUdsCloudValues.DEFAULT_CLOUDS_MIP_LEVEL);
        udsCloudDirectionDegrees = finiteClamp(udsCloudDirectionDegrees, 0.0f, 360.0f,
            SolumUdsCloudValues.DEFAULT_CLOUD_DIRECTION_DEGREES);
        udsCloudNoiseVerticalMovement = finiteClamp(
            udsCloudNoiseVerticalMovement, -1.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_NOISE_VERTICAL_MOVEMENT);
        if (!Float.isFinite(udsCloudPositionXCm)) udsCloudPositionXCm = 0.0f;
        if (!Float.isFinite(udsCloudPositionYCm)) udsCloudPositionYCm = 0.0f;
        if (!Float.isFinite(udsCloudPositionZCm)) udsCloudPositionZCm = 0.0f;
        if (!Float.isFinite(udsCloudsBTime)) udsCloudsBTime = 0.0f;
        udsCloudMultiscatteringPhase1 = finiteClamp(
            udsCloudMultiscatteringPhase1, -1.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_1);
        udsCloudMultiscatteringPhase2 = finiteClamp(
            udsCloudMultiscatteringPhase2, -1.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_PHASE_2);
        udsCloudMultiscatteringLightIntensity = finiteClamp(
            udsCloudMultiscatteringLightIntensity, 0.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_INTENSITY);
        udsCloudMultiscatteringLightOcclusion = finiteClamp(
            udsCloudMultiscatteringLightOcclusion, 0.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_LIGHT_OCCLUSION);
        udsCloudMultiscatteringEccentricity = finiteClamp(
            udsCloudMultiscatteringEccentricity, 0.0f, 1.0f,
            SolumUdsCloudValues.DEFAULT_MULTISCATTERING_ECCENTRICITY);
        udsAuroraIntensity = finiteClamp(
            udsAuroraIntensity, 0.0f, 0.3f, SolumUdsAuroraValues.DEFAULT_INTENSITY);
        udsAuroraDaytimeIntensity = finiteClamp(
            udsAuroraDaytimeIntensity, 0.0f, 5.0f,
            SolumUdsAuroraValues.DEFAULT_DAYTIME_INTENSITY);
        udsAuroraTextureScale = finiteClamp(
            udsAuroraTextureScale, 0.1f, 3.0f,
            SolumUdsAuroraValues.DEFAULT_TEXTURE_SCALE);
        udsAuroraSpeed = finiteClamp(
            udsAuroraSpeed, 0.0f, 1.0f, SolumUdsAuroraValues.DEFAULT_SPEED);
        udsAuroraShapeChangeSpeed = finiteClamp(
            udsAuroraShapeChangeSpeed, 0.0f, 10.0f,
            SolumUdsAuroraValues.DEFAULT_SHAPE_CHANGE_SPEED);
        if (!Float.isFinite(udsAuroraPhase)) {
            udsAuroraPhase = SolumUdsAuroraValues.DEFAULT_PHASE;
        }
        udsAuroraLineExponent = finiteClamp(
            udsAuroraLineExponent, 3.0f, 25.0f,
            SolumUdsAuroraValues.DEFAULT_LINE_EXPONENT);
        udsAuroraMaskExponent = finiteClamp(
            udsAuroraMaskExponent, 1.0f, 5.0f,
            SolumUdsAuroraValues.DEFAULT_MASK_EXPONENT);
        udsAuroraMaxSamples = finiteClamp(
            udsAuroraMaxSamples, 4.0f, 30.0f,
            SolumUdsAuroraValues.DEFAULT_MAX_SAMPLES);
        udsAuroraSampleStepSize = finiteClamp(
            udsAuroraSampleStepSize, 0.005f, 0.07f,
            SolumUdsAuroraValues.DEFAULT_SAMPLE_STEP_SIZE);
        udsAuroraReflectionBrightness = finiteClamp(
            udsAuroraReflectionBrightness, 0.0f, 20.0f,
            SolumUdsAuroraValues.DEFAULT_REFLECTION_BRIGHTNESS);
        if (!"Cumulus".equals(cloudType) && !"Stratocumulus".equals(cloudType)
                && !"Cirrus".equals(cloudType) && !"Storm".equals(cloudType)) cloudType = "Cumulus";
        if (!"Low".equals(cloudQuality) && !"Medium".equals(cloudQuality)
                && !"High Experimental".equals(cloudQuality)) cloudQuality = "Low";
        climateProfile = SolumSeasonalWeatherPolicy.sanitizeProfile(climateProfile);
        udsSaturation = finiteClamp(
            udsSaturation, 0.0f, 1.5f,
            SolumUdsAtmosphereValues.DEFAULT_SATURATION);
        udsNightBrightness = finiteClamp(
            udsNightBrightness, 0.0f, 2.0f,
            SolumUdsAtmosphereValues.DEFAULT_NIGHT_BRIGHTNESS);
        udsSkyLightIntensity = finiteClamp(
            udsSkyLightIntensity, 0.0f, 5.0f,
            SolumUdsAtmosphereValues.DEFAULT_SKY_LIGHT_INTENSITY);
        udsMieAnisotropyMultiplier = finiteClamp(
            udsMieAnisotropyMultiplier, 0.0f, 1.0f,
            SolumUdsAtmosphereValues.DEFAULT_MIE_ANISOTROPY_MULTIPLIER);
        udsMieScatteringScaleMultiplier = finiteClamp(
            udsMieScatteringScaleMultiplier, 0.0f, 3.0f,
            SolumUdsAtmosphereValues.DEFAULT_MIE_SCATTERING_SCALE_MULTIPLIER);
        udsSkyAtmosphereOvercastLuminance = finiteClamp(
            udsSkyAtmosphereOvercastLuminance, 0.2f, 10.0f,
            SolumUdsAtmosphereValues.DEFAULT_OVERCAST_LUMINANCE);
        udsSunsetAbsorptionIntensity = finiteClamp(
            udsSunsetAbsorptionIntensity, 0.0f, 0.018f,
            SolumUdsAtmosphereValues.DEFAULT_SUNSET_ABSORPTION_INTENSITY);
        udsTwilightAbsorptionIntensity = finiteClamp(
            udsTwilightAbsorptionIntensity, 0.0f, 0.018f,
            SolumUdsAtmosphereValues.DEFAULT_TWILIGHT_ABSORPTION_INTENSITY);
        turbidity = finiteClamp(turbidity, 0.1f, 50.0f, 2.4f);
        rayleigh = finiteClamp(rayleigh, 0.0f, 32.0f, 1.0f);
        mie = finiteClamp(mie, 0.0f, 32.0f, 1.0f);
        mieG = finiteClamp(mieG, -0.99f, 0.99f, 0.76f);
        ozone = finiteClamp(ozone, 0.0f, 32.0f, 1.0f);
        horizonHaze = finiteClamp(horizonHaze, 0.0f, 10.0f, 0.32f);
        nightFloor = finiteClamp(nightFloor, 0.0f, 2.0f, 0.012f);
        sunsetSaturation = finiteClamp(sunsetSaturation, 0.0f, 8.0f, 1.08f);
        sunsetContrast = finiteClamp(sunsetContrast, 0.05f, 8.0f, 1.05f);
        horizonWarmth = finiteClamp(horizonWarmth, 0.0f, 8.0f, 0.18f);
        masterVolume = finiteClamp(masterVolume, 0.0f, 1.0f, 0.45f);
        cameraOrbitSensitivity = finiteClamp(cameraOrbitSensitivity, 0.0002f, 0.050f, DEFAULT_CAMERA_ORBIT_SENSITIVITY);
        cameraZoomSensitivity = finiteClamp(cameraZoomSensitivity, 0.007f, 0.040f, DEFAULT_CAMERA_ZOOM_SENSITIVITY);
        setSunTint(sunTint[0], sunTint[1], sunTint[2]);
        setSunLightTint(sunLightTint[0], sunLightTint[1], sunLightTint[2]);
        setMoonTint(moonTint[0], moonTint[1], moonTint[2]);
        setMoonLightTint(moonLightTint[0], moonLightTint[1], moonLightTint[2]);
        setStarTint(starTint[0], starTint[1], starTint[2]);
        setUdsStarColor(udsStarColor[0], udsStarColor[1], udsStarColor[2]);
        setCloudTint(cloudTint[0], cloudTint[1], cloudTint[2]);
        setSkyArtTint(skyArtTint[0], skyArtTint[1], skyArtTint[2]);
        setUdsAuroraColor1(
            udsAuroraColor1[0], udsAuroraColor1[1], udsAuroraColor1[2]);
        setUdsAuroraColor2(
            udsAuroraColor2[0], udsAuroraColor2[1], udsAuroraColor2[2]);
        setUdsAuroraColor3(
            udsAuroraColor3[0], udsAuroraColor3[1], udsAuroraColor3[2]);
    }

    public static float finiteClamp(float value, float min, float max, float fallback) {
        if (Float.isNaN(value) || Float.isInfinite(value)) return fallback;
        return Math.max(min, Math.min(max, value));
    }
}
