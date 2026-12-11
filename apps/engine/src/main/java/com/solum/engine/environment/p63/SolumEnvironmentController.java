package com.solum.engine.environment.p63;

public final class SolumEnvironmentController {
    private final SolumEnvironmentPackage envPackage;
    private final SolumEnvironmentState state = new SolumEnvironmentState();
    private final SolumTimeSystem time = new SolumTimeSystem();
    private final SolumCelestialSystem celestial = new SolumCelestialSystem();
    private final SolumCelestialControlState celestialControls = new SolumCelestialControlState();
    private final SolumUdsSunTrajectory.Inputs udsSunTrajectoryInputs = new SolumUdsSunTrajectory.Inputs();
    private final SolumUdsSunTrajectory.Output udsSunTrajectoryOutput = new SolumUdsSunTrajectory.Output();
    private final SolumUdsSunValues.Inputs udsSunValueInputs = new SolumUdsSunValues.Inputs();
    private final SolumUdsSunValues.Output udsSunValueOutput = new SolumUdsSunValues.Output();
    private final SolumUdsMoonTrajectory.Inputs udsMoonTrajectoryInputs =
        new SolumUdsMoonTrajectory.Inputs();
    private final SolumUdsMoonTrajectory.Output udsMoonTrajectoryOutput =
        new SolumUdsMoonTrajectory.Output();
    private final SolumUdsMoonValues.Inputs udsMoonValueInputs =
        new SolumUdsMoonValues.Inputs();
    private final SolumUdsMoonValues.Output udsMoonValueOutput =
        new SolumUdsMoonValues.Output();
    private final SolumUdsCloudFogLightingValues.Inputs cloudFogLightingInput =
        new SolumUdsCloudFogLightingValues.Inputs();
    private final SolumUdsCloudFogLightingValues.Output cloudFogLightingOutput =
        new SolumUdsCloudFogLightingValues.Output();
    private final SolumUdsCloudEmissiveColors.Inputs cloudEmissiveInput =
        new SolumUdsCloudEmissiveColors.Inputs();
    private final SolumUdsCloudEmissiveColors.Output cloudEmissiveOutput =
        new SolumUdsCloudEmissiveColors.Output();
    private final SolumUdsCloudValues.Input udsCloudValueInput =
        new SolumUdsCloudValues.Input();
    private final SolumUdsCloudValues.Output udsCloudValueOutput =
        new SolumUdsCloudValues.Output();
    private final SolumUdsCloudLayerValues.Input udsCloudLayerInput =
        new SolumUdsCloudLayerValues.Input();
    private final SolumUdsCloudLayerValues.Output udsCloudLayerOutput =
        new SolumUdsCloudLayerValues.Output();
    private final SolumUdsCloudViewSamplingValues.Input udsCloudViewSamplingInput =
        new SolumUdsCloudViewSamplingValues.Input();
    private final SolumUdsCloudViewSamplingValues.Output udsCloudViewSamplingOutput =
        new SolumUdsCloudViewSamplingValues.Output();
    private final SolumUdsCloudCoverageValues.Input udsCloudCoverageInput =
        new SolumUdsCloudCoverageValues.Input();
    private final SolumUdsCloudCoverageValues.Output udsCloudCoverageOutput =
        new SolumUdsCloudCoverageValues.Output();
    private final SolumUdsCloudOpticalValues.Input udsCloudOpticalInput =
        new SolumUdsCloudOpticalValues.Input();
    private final SolumUdsCloudOpticalValues.Output udsCloudOpticalOutput =
        new SolumUdsCloudOpticalValues.Output();
    private final SolumUdsCloudTransportValues.Input udsCloudTransportInput =
        new SolumUdsCloudTransportValues.Input();
    private final SolumUdsCloudTransportValues.Output udsCloudTransportOutput =
        new SolumUdsCloudTransportValues.Output();
    private final SolumUdsCloudLightComponentValues.Output udsCloudLightComponentOutput =
        new SolumUdsCloudLightComponentValues.Output();
    private final SolumUdsCloudRadianceValues.Input udsCloudRadianceInput =
        new SolumUdsCloudRadianceValues.Input();
    private final SolumUdsCloudRadianceValues.Output udsCloudRadianceOutput =
        new SolumUdsCloudRadianceValues.Output();
    private final float[] dynamicDiffuseIrradianceScratch = new float[3];
    private final SolumUdsAtmosphereValues.Input udsAtmosphereValueInput =
        new SolumUdsAtmosphereValues.Input();
    private final SolumUdsAtmosphereValues.Output udsAtmosphereValueOutput =
        new SolumUdsAtmosphereValues.Output();
    private final SolumUdsStarValues.Input udsStarValueInput =
        new SolumUdsStarValues.Input();
    private final SolumUdsStarValues.Output udsStarValueOutput =
        new SolumUdsStarValues.Output();
    private final SolumUdsAuroraValues.Input udsAuroraValueInput =
        new SolumUdsAuroraValues.Input();
    private final SolumUdsAuroraValues.Output udsAuroraValueOutput =
        new SolumUdsAuroraValues.Output();
    private final SolumSeasonalWeatherPolicy seasonalWeather;
    private final SolumPrecipitationOcclusion occlusion;
    private SolumWeatherState weatherFrom;
    private SolumWeatherState weatherTarget;
    private float transitionElapsed;
    private int rngState;
    private float nextStrike;
    private float strikeElapsed;
    private float strikeDuration;
    private float cloudPhase;
    private float analyticElapsedSeconds;
    private float windPhase;
    private String lastIblSlot = "";
    private float cameraX;
    private float cameraY = 1.6f;
    private float cameraZ;
    private float sunScale = 1.0f, sunDiskScale = 1.0f, moonScale = 1.0f, moonDiskScale = 1.0f;
    private float starBrightness = 1.0f, starDensity = 1.0f, cloudSpeedScale = 1.0f, iblIntensityScale = 1.0f;
    private float manualPuddle = Float.NaN, manualSnowCover = Float.NaN, manualIce = Float.NaN, manualMoonPhase = Float.NaN;
    private long audioLightningEvent = -1L;
    private int sunTintMode, moonTintMode, cloudTintMode;
    private boolean celestialOnlyMode;
    private float smartWeatherRemaining;
    private int smartWeatherDecisionIndex;
    private long lastEnvironmentFingerprint = Long.MIN_VALUE;
    private long lastPostFingerprint = Long.MIN_VALUE;
    private long lastIndirectFingerprint = Long.MIN_VALUE;

    public SolumEnvironmentController(SolumEnvironmentPackage envPackage) {
        if (envPackage == null) throw new IllegalArgumentException("environment_package_missing");
        envPackage.validate();
        this.envPackage = envPackage;
        rngState = envPackage.deterministicSeed == 0 ? 1 : envPackage.deterministicSeed;
        seasonalWeather = new SolumSeasonalWeatherPolicy(rngState);
        time.configure(envPackage.initialTime, envPackage.previewDaySeconds);
        celestial.configure(envPackage.dawn, envPackage.dusk, envPackage.sunIntensity, envPackage.sunDiskIntensity,
            envPackage.moonIntensity, envPackage.moonPhase, envPackage.starsIntensity);
        SolumWeatherState initial = envPackage.findPreset("Partly_Cloudy");
        if (initial == null) throw new IllegalArgumentException("environment_presets_empty");
        weatherFrom = initial.copy(); weatherTarget = initial.copy(); state.weather.set(initial);
        state.packageStatus = "loaded_" + envPackage.packageId + "_presets=" + envPackage.getPresets().size();
        state.setFeatureStatus("world_space_rain", vfxFeatureStatus("Rain"));
        state.setFeatureStatus("world_space_snow", vfxFeatureStatus("Snow"));
        state.setFeatureStatus("sand_dust_world_space", vfxFeatureStatus("Dust"));
        state.timeOfDay = envPackage.initialTime;
        occlusion = new SolumPrecipitationOcclusion(16, 16, 1.0f, -8.0f, -8.0f);
        SolumInteriorExclusionVolume room = new SolumInteriorExclusionVolume("p63_test_room", 2.0f, 0.0f, -2.0f, 7.0f, 4.1f, 3.0f);
        occlusion.addExclusion(room);
        SolumInteriorExclusionVolume celestialRoom = new SolumInteriorExclusionVolume(
            "p63_celestial_stage_room", 2.0f, 0.0f, 3.3f, 7.2f, 3.8f, 7.7f);
        occlusion.addExclusion(celestialRoom);
        for (int z = 6; z <= 10; z++) for (int x = 10; x <= 15; x++) occlusion.setRoofHeight(x, z, 4.1f);
        for (int z = 11; z <= 15; z++) for (int x = 10; x <= 15; x++) occlusion.setRoofHeight(x, z, 3.8f);
        update(0.0f);
    }

    public SolumEnvironmentState getState() { return state; }
    public SolumCelestialControlState getCelestialControls() { return celestialControls; }
    public SolumEnvironmentPackage getPackage() { return envPackage; }
    public SolumTimeSystem getTimeSystem() { return time; }
    public SolumPrecipitationOcclusion getOcclusion() { return occlusion; }

    /** Applies only authored values closed by the owned UDS v9.4 fixture. */
    public void applyCanonicalComparisonFixtureV1() {
        state.effective.fixtureRequested = SolumEffectiveEnvironmentState.CANONICAL_FIXTURE;
        state.effective.requestOwner = "UDS94_AUTHORED_FIXTURE";
        celestialControls.smartWeatherEnabled = false;
        celestialControls.weatherDrivesSky = false;
        // The authored fixture explicitly selects Sky Atmosphere + one volumetric Cloud layer.
        // A saved debug toggle must not turn this reproducible comparison preset into clear sky.
        celestialControls.skyEnabled = true;
        celestialControls.analyticSky = true;
        celestialControls.sunEnabled = true;
        celestialControls.analyticSun = true;
        celestialControls.cloudsEnabled = true;
        celestialControls.analyticClouds = true;
        selectWeatherInternal("Partly_Cloudy", 0.0f);
        setTime(960.0f);
        setTimePaused(true);
        celestialControls.activeScenarioPreset =
            SolumEffectiveEnvironmentState.CANONICAL_FIXTURE;
        celestialControls.udsAtmosphereControlValues = true;
        celestialControls.udsExactCloudValues = true;
        celestialControls.udsCloudCoverage = 3.8f;
        celestialControls.udsUdwWindValue = SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE;
        celestialControls.udsCloudDirectionDegrees = 180.0f;
        celestialControls.cloudWindDirectionDegrees = 180.0f;
        celestialControls.udsCloudBottomAltitudeKm = 0.6f;
        celestialControls.udsCloudLayerHeightScale = 1.0f;
        celestialControls.udsVolumetricCloudsScale = 1.0f;
        celestialControls.udsCloudTwoLayers = false;
        celestialControls.cloudHeightKm = 0.6f;
        celestialControls.cloudThicknessKm = 0.7f;
        // Owned v9.4 fixture/default enables Volumetric Cloud Light Rays. The SOLUM V2 owner is
        // an explicitly labelled camera-local mobile adapter, not UE Niagara-card parity. Its
        // actual gate still fail-closes unless the shared CloudFrame, scene visibility, Sun and
        // a local clear-gap transition are all valid.
        celestialControls.lightShaftsEnabled = true;
        celestialControls.lightShaftStrength = SolumUdsLightRayValues.DEFAULT_INTENSITY;
        celestialControls.setLightShaftTint(
            SolumUdsLightRayValues.DEFAULT_TINT_R,
            SolumUdsLightRayValues.DEFAULT_TINT_G,
            SolumUdsLightRayValues.DEFAULT_TINT_B);
        // The authored UDS fixture does not prove Lens Flare enabled. This is the explicit
        // SOLUM comparison-fixture request authorized for deterministic Sun-FX QA; source reset
        // and ordinary saved projects still retain the exact UDS default OFF state.
        celestialControls.applyLensFlarePreset(
            SolumUdsSunLensFlare.PRESET_ZOOM_CHROMATIC);
        celestialControls.sanitize();
        resolveEffectiveEnvironmentState();
    }

    public void selectWeather(String id, float transitionSeconds) {
        markCustomEnvironmentRequest("WEATHER_PRESET_" + id);
        celestialControls.smartWeatherEnabled = false;
        selectWeatherInternal(id, transitionSeconds);
        state.smartWeatherDecision = "manual_preset";
        state.smartWeatherNextSeconds = 0.0f;
    }

    private void selectWeatherInternal(String id, float transitionSeconds) {
        SolumWeatherState target = envPackage.findPreset(id);
        if (target == null || !id.equals(target.id)) throw new IllegalArgumentException("unknown_weather_preset_" + id);
        // A visible precipitation preset must not remain silently blocked by an older saved
        // global switch. The exact UDS Rain writer owns its own Enable Rain Particles gate and
        // Local Weather State intensity; cloud coverage/density are not extra spawn multipliers.
        if (target.rain > 0.0f || target.snow > 0.0f || target.dust > 0.0f) {
            celestialControls.precipitationEnabled = true;
        }
        weatherFrom = state.weather.copy(); weatherTarget = target.copy(); transitionElapsed = 0.0f;
        state.requestedPreset = id; state.weatherTransitionDuration = Math.max(0.0f, transitionSeconds);
        state.weatherTransitionActive = state.weatherTransitionDuration > 0.0f;
        state.weatherTransitionAlpha = state.weatherTransitionActive ? 0.0f : 1.0f;
        if (!state.weatherTransitionActive) { state.weather.set(target); state.activePreset = id; }
    }

    public void nextWeather(float transitionSeconds) {
        int index = 0;
        for (int i = 0; i < envPackage.getPresets().size(); i++) if (state.requestedPreset.equals(envPackage.getPresets().get(i).id)) index = i;
        selectWeather(envPackage.getPresets().get((index + 1) % envPackage.getPresets().size()).id, transitionSeconds);
    }

    public void setQuality(String quality) { state.quality = envPackage.findQuality(quality).name; }
    public void setTime(float hundredths) { celestialControls.time = SolumCelestialControlState.finiteClamp(hundredths, 0.0f, 2400.0f, 960.0f); time.set(celestialControls.time); }
    public void transitionTime(float hundredths, float seconds) { celestialControls.time = SolumCelestialControlState.finiteClamp(hundredths, 0.0f, 2400.0f, 960.0f); time.transitionTo(celestialControls.time, seconds); }
    public void setTimePaused(boolean paused) { celestialControls.timePaused = paused; time.setPaused(paused); }
    public void setTimeSpeed(float speed) { celestialControls.timeSpeed = SolumCelestialControlState.finiteClamp(speed, 0.0f, 8.0f, 1.0f); time.setSpeed(celestialControls.timeSpeed); }
    public void setDayLengthMinutes(float minutes) {
        celestialControls.dayLengthMinutes = SolumCelestialControlState.finiteClamp(minutes, 1.0f, 1440.0f,
            SolumTimeSystem.DEFAULT_DAY_LENGTH_MINUTES);
        time.setDayLengthMinutes(celestialControls.dayLengthMinutes);
    }
    public void setAudioVolume(float value) { celestialControls.masterVolume = SolumCelestialControlState.finiteClamp(value, 0.0f, 1.0f, 0.45f); state.audio.masterVolume = celestialControls.masterVolume; }
    public void setAudioMuted(boolean muted) { celestialControls.muted = muted; state.audio.muted = muted; }
    public void setSmartWeatherEnabled(boolean enabled) {
        celestialControls.smartWeatherEnabled = enabled;
        // Enabling smart weather intentionally returns cloud ownership to weather. Disabling it
        // must not do that: a restored/manual cloud snapshot may explicitly own the sky controls.
        if (enabled) {
            markCustomEnvironmentRequest("SMART_WEATHER");
            celestialControls.weatherDrivesSky = true;
        }
        smartWeatherRemaining = 0.0f;
        if (!enabled) {
            state.smartWeatherDecision = "disabled";
            state.smartWeatherNextSeconds = 0.0f;
        }
    }

    /** Gives the analytic cloud panel stable ownership until weather drive is enabled again. */
    public void takeManualCloudControl() {
        markCustomEnvironmentRequest("MANUAL_CLOUD_CONTROL");
        celestialControls.weatherDrivesSky = false;
        celestialControls.smartWeatherEnabled = false;
        smartWeatherRemaining = 0.0f;
        state.smartWeatherDecision = "manual_cloud_override";
        state.smartWeatherNextSeconds = 0.0f;
    }
    public void setClimateProfile(String profile) {
        celestialControls.climateProfile = SolumSeasonalWeatherPolicy.sanitizeProfile(profile);
        state.smartWeatherProfile = celestialControls.climateProfile;
        smartWeatherRemaining = 0.0f;
    }
    public void setCameraPosition(float x, float y, float z) { cameraX=x; cameraY=y; cameraZ=z; }
    public void triggerLightning() {
        if (celestialControls.lightningEnabled && state.weather.lightningEnabled >= 0.5f
                && state.precipitation.rain >= 0.72f && state.precipitation.snow <= 0.001f
                && state.weather.cloudCoverage >= 0.72f && state.weather.cloudDensity >= 0.75f) {
            beginStrike();
        }
    }
    public void setSunScale(float value) { sunScale = clamp(value); }
    public void setSunDiskScale(float value) { sunDiskScale = Math.max(0.25f, Math.min(2.0f, value)); }
    public void setMoonScale(float value) { moonScale = clamp(value); }
    public void setMoonDiskScale(float value) { moonDiskScale = Math.max(0.25f, Math.min(2.0f, value)); }
    public void setStarBrightness(float value) { starBrightness = Math.max(0.0f, Math.min(2.0f, value)); }
    public void setStarDensity(float value) { starDensity = clamp(value); }
    public void setCloudSpeedScale(float value) { cloudSpeedScale = Math.max(0.0f, Math.min(2.0f, value)); }
    public void setIblIntensityScale(float value) { iblIntensityScale = Math.max(0.0f, Math.min(2.0f, value)); }
    public void setManualPuddle(float value) { manualPuddle = clamp(value); }
    public void setManualSnowCover(float value) { manualSnowCover = clamp(value); }
    public void setManualIce(float value) { manualIce = clamp(value); }
    public void setMoonPhase(float value) { manualMoonPhase = clamp(value); }
    public void setSunTintMode(int mode) { sunTintMode = Math.floorMod(mode, 3); }
    public void setMoonTintMode(int mode) { moonTintMode = Math.floorMod(mode, 3); }
    public void setCloudTintMode(int mode) { cloudTintMode = Math.floorMod(mode, 3); }
    public float getSunDiskScale() { return sunDiskScale; }
    public float getMoonDiskScale() { return moonDiskScale; }
    public float getStarDensity() { return starDensity; }
    // Read-only accessors for the editor World panel; values remain owned here.
    public float getStarBrightness() { return starBrightness; }
    public float getCloudSpeedScale() { return cloudSpeedScale; }
    public float getManualPuddle() { return manualPuddle; }
    public float getManualSnowCover() { return manualSnowCover; }
    public float getManualIce() { return manualIce; }
    public float getCameraX() { return cameraX; }
    public float getCameraY() { return cameraY; }
    public float getCameraZ() { return cameraZ; }

    public void setCelestialOnlyMode(boolean enabled) {
        celestialOnlyMode = enabled;
        if (!enabled) return;
        celestialControls.sanitize();
        time.set(celestialControls.time);
        time.setSpeed(celestialControls.timeSpeed);
        time.setDayLengthMinutes(celestialControls.dayLengthMinutes);
        time.setPaused(celestialControls.timePaused);
        state.weatherTransitionActive = false;
        state.setFeatureStatus("analytic_sky_single_draw", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("full_sphere_atmosphere", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("sun_disk", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("moon_phase_material", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("verified_audio_diagnostics", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("light_shafts", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("world_space_stars", EnvironmentFeatureStatus.PLACEHOLDER);
        state.setFeatureStatus("analytic_stars", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("clouds", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("world_space_rain", vfxFeatureStatus("Rain"));
        state.setFeatureStatus("world_space_snow", vfxFeatureStatus("Snow"));
        state.setFeatureStatus("sand_dust_world_space", vfxFeatureStatus("Dust"));
        state.setFeatureStatus("puddle_ripple_vfx", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("lightning_bolt_vfx", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("wind", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("lightning_transient_light", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("wetness", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("global_material_weather", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("material_dust_coverage", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("weather_mask_wov", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("screen_droplets", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("screen_frost", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("post_process_wind_fog", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("verified_weather_audio", EnvironmentFeatureStatus.PROTOTYPE);
        state.setFeatureStatus("prepared_ibl_reflections", EnvironmentFeatureStatus.FUNCTIONAL);
        state.setFeatureStatus("dynamic_ibl", EnvironmentFeatureStatus.UNSUPPORTED);
    }

    public boolean isCelestialOnlyMode() { return celestialOnlyMode; }

    private EnvironmentFeatureStatus vfxFeatureStatus(String systemId) {
        com.solum.engine.vfx.SolumVfxContract.SystemDefinition definition =
            envPackage.getVfxContract().findParticleSystem(systemId);
        return definition != null && definition.isDispatchable()
            ? EnvironmentFeatureStatus.PROTOTYPE
            : EnvironmentFeatureStatus.UNSUPPORTED;
    }

    public void resetManualOverrides() {
        sunScale=1;sunDiskScale=1;moonScale=1;moonDiskScale=1;starBrightness=1;starDensity=1;cloudSpeedScale=1;iblIntensityScale=1;
        manualPuddle=Float.NaN;manualSnowCover=Float.NaN;manualIce=Float.NaN;manualMoonPhase=Float.NaN;sunTintMode=0;moonTintMode=0;cloudTintMode=0;
        state.audio.masterVolume=0.45f;state.audio.muted=false;
        if (celestialOnlyMode) {
            celestialControls.reset();
            setCelestialOnlyMode(true);
        }
    }

    public void setWeatherValue(String field, float value) {
        markCustomEnvironmentRequest("WEATHER_FIELD_" + field);
        celestialControls.smartWeatherEnabled = false;
        state.smartWeatherDecision = "manual_controls";
        state.smartWeatherNextSeconds = 0.0f;
        state.weatherTransitionActive = false;
        if ("cloudCoverage".equals(field)) state.weather.cloudCoverage=finiteUnit(value, state.weather.cloudCoverage);
        else if ("cloudDensity".equals(field)) state.weather.cloudDensity=finiteUnit(value, state.weather.cloudDensity);
        else if ("fogDensity".equals(field)) state.weather.fogDensity=finiteUnit(value, state.weather.fogDensity/0.12f)*0.12f;
        else if ("rain".equals(field)) {
            state.weather.rain=finiteUnit(value, state.weather.rain);
            if (state.weather.rain > 0.0f) {
                celestialControls.precipitationEnabled = true;
            }
        }
        else if ("snow".equals(field)) {
            state.weather.snow=finiteUnit(value, state.weather.snow);
            if (state.weather.snow > 0.0f) {
                celestialControls.precipitationEnabled = true;
            }
        }
        else if ("dust".equals(field)) {
            state.weather.dust=finiteUnit(value, state.weather.dust);
            if (state.weather.dust > 0.0f) {
                celestialControls.precipitationEnabled = true;
            }
        }
        else if ("windSpeed".equals(field)) state.weather.windSpeed=
            SolumCelestialControlState.finiteClamp(value, 0.0f, 1.0f, state.weather.windSpeed);
        else if ("windGust".equals(field)) state.weather.windGust=finiteUnit(value, state.weather.windGust);
        else if ("windTurbulence".equals(field)) state.weather.windTurbulence=finiteUnit(value, state.weather.windTurbulence);
        else if ("windDirectionDeg".equals(field)) state.weather.windDirectionDeg=
            SolumCelestialControlState.finiteClamp(value, -3600.0f, 3600.0f, state.weather.windDirectionDeg);
        else if ("lightningPotential".equals(field)) {
            state.weather.lightningPotential=finiteUnit(value, state.weather.lightningPotential);
            state.weather.lightningEnabled=state.weather.lightningPotential>0.01f && state.weather.rain>=0.75f
                && state.weather.cloudCoverage>=0.72f && state.weather.cloudDensity>=0.75f ? 1.0f : 0.0f;
        }
        else if ("wetnessTarget".equals(field)) state.weather.wetnessTarget=finiteUnit(value, state.weather.wetnessTarget);
        else if ("snowTarget".equals(field)) state.weather.snowTarget=finiteUnit(value, state.weather.snowTarget);
        state.requestedPreset = "Manual"; state.activePreset = "Manual"; state.weather.id="Manual"; state.weather.name="Manual";
        weatherFrom=state.weather.copy(); weatherTarget=state.weather.copy();
    }

    /** Marks that current effective state is no longer the authored 09:36 comparison fixture. */
    public void markCustomEnvironmentRequest(String owner) {
        state.effective.fixtureRequested = SolumEffectiveEnvironmentState.CUSTOM_FIXTURE;
        state.effective.requestOwner = owner == null || owner.isEmpty()
            ? "CUSTOM_RUNTIME_CONTROL" : owner;
    }

    public SolumEnvironmentState update(float deltaSeconds) {
        float dt = Math.max(0.0f, Math.min(0.1f, deltaSeconds));
        updateSmartWeather(dt);
        updateWeather(dt);
        if (celestialOnlyMode && celestialControls.weatherDrivesSky) applyWeatherToCelestialControls();
        state.timeOfDay = time.update(dt);
        celestialControls.time = state.timeOfDay;
        SolumUdsCloudMovement.advance(celestialControls, dt);
        celestial.update(state.timeOfDay, state.weather, state.lighting);
        applyCelestialOverrides();
        state.cameraInside = occlusion.isInterior(cameraX, cameraY, cameraZ);
        state.cameraUnderRoof = occlusion.hasRoofAbove(cameraX, cameraY, cameraZ);
        if (celestialOnlyMode) {
            updateIntegratedWind(dt); updateCelestialClouds(dt); updateFog(); updateAtmosphere();
            updateIntegratedWeather(dt);
            updateAnalyticSkyState(dt);
            updateIbl();
            state.audio.masterVolume = celestialControls.masterVolume;
            state.audio.muted = celestialControls.muted;
        } else {
            updateWind(dt); updateClouds(dt); updateFog(); updatePrecipitation();
            updateLightning(dt); updateSurface(dt); applySurfaceOverrides(); updateAudio(dt); updateIbl();
        }
        resolveEffectiveEnvironmentState();
        state.frameRevision++;
        return state;
    }

    private void resolveEffectiveEnvironmentState() {
        SolumEffectiveEnvironmentState effective = state.effective;
        boolean canonical = SolumEffectiveEnvironmentState.CANONICAL_FIXTURE.equals(
            effective.fixtureRequested);
        effective.fixtureActual = canonical
            && "Partly_Cloudy".equals(state.activePreset)
            && Math.abs(state.timeOfDay - 960.0f) < 0.01f
            && !celestialControls.weatherDrivesSky
            && celestialControls.udsExactCloudValues
            && Math.abs(celestialControls.udsCloudCoverage - 3.8f) < 0.0001f
            && Math.abs(celestialControls.udsUdwWindValue
                - SolumUdsCloudValues.DEFAULT_UDW_WIND_VALUE) < 0.0001f
            ? SolumEffectiveEnvironmentState.CANONICAL_FIXTURE
            : SolumEffectiveEnvironmentState.CUSTOM_FIXTURE;

        boolean canonicalActual = SolumEffectiveEnvironmentState.CANONICAL_FIXTURE.equals(
            effective.fixtureActual);
        if (canonicalActual && celestialOnlyMode) {
            state.fog.density = effective.fogDensity;
            state.fog.distance = effective.fogStartDistanceMetres;
            state.fog.heightFalloff = effective.fogHeightFalloff;
        }
        effective.weatherPreset = state.activePreset;
        effective.time = state.timeOfDay;
        effective.weatherCloudRequested = celestialControls.weatherDrivesSky
            ? "UDW_SHARED_WEATHER_INPUTS" : "MANUAL_EXACT_CLOUD_CONTROL";
        effective.weatherCloudActual = celestialControls.udsExactCloudValues
            ? (celestialControls.weatherDrivesSky
                ? "UDS_EXACT_CLOUD_FORMULA_PLUS_UDW_SHARED_INPUTS"
                : "UDS_EXACT_CLOUD_FORMULA")
            : "LEGACY_APPROXIMATION_USER_SELECTED";
        effective.weatherFogActual = canonicalActual
            ? "UDS94_AUTHORED_HEIGHT_FOG"
            : "SOLUM_WEATHER_HEIGHT_FOG_MOBILE_ADAPTER";
        effective.effectiveUdwWindValue = celestialControls.udsUdwWindValue;

        long environmentFingerprint = 17L;
        environmentFingerprint = fingerprint(environmentFingerprint, effective.fixtureActual);
        environmentFingerprint = fingerprint(environmentFingerprint, state.activePreset);
        environmentFingerprint = fingerprint(environmentFingerprint, state.timeOfDay);
        environmentFingerprint = fingerprint(environmentFingerprint, state.atmosphere.skyColor);
        environmentFingerprint = fingerprint(environmentFingerprint, state.atmosphere.horizonColor);
        environmentFingerprint = fingerprint(environmentFingerprint, state.fog.density);
        environmentFingerprint = fingerprint(environmentFingerprint, state.fog.distance);
        environmentFingerprint = fingerprint(environmentFingerprint, state.fog.heightFalloff);
        if (environmentFingerprint != lastEnvironmentFingerprint) {
            lastEnvironmentFingerprint = environmentFingerprint;
            effective.environmentRevision++;
        }

        long postFingerprint = 23L;
        postFingerprint = fingerprint(postFingerprint, effective.postContrast);
        postFingerprint = fingerprint(postFingerprint, effective.postGamma);
        postFingerprint = fingerprint(postFingerprint, effective.postGain);
        postFingerprint = fingerprint(postFingerprint, effective.postBloom);
        postFingerprint = fingerprint(postFingerprint, effective.postBloomThreshold);
        postFingerprint = fingerprint(postFingerprint, effective.postBloomScale);
        postFingerprint = fingerprint(postFingerprint, effective.postVignette);
        postFingerprint = fingerprint(postFingerprint, effective.postAmbientOcclusion);
        if (postFingerprint != lastPostFingerprint) {
            lastPostFingerprint = postFingerprint;
            effective.postStateRevision++;
        }

        // UDS Game/Real-Time caches output properties and interpolates between bounded updates.
        // Revision the actual one-band payload, not every upstream Sun/Cloud/Fog input. The old
        // fingerprint could rebuild and destroy a native Filament IndirectLight every frame even
        // when those inputs did not change the emitted irradiance. 8-bit linear quantization is
        // the dirty threshold; it does not alter the float payload applied after a real change.
        SolumDynamicDiffuseIrradiance.writeFrom(state, dynamicDiffuseIrradianceScratch);
        long indirectFingerprint = 29L;
        indirectFingerprint = fingerprintQuantizedUnit(
            indirectFingerprint, dynamicDiffuseIrradianceScratch);
        indirectFingerprint = fingerprintQuantized(
            indirectFingerprint, state.lighting.ambientIntensity, 255.0f);
        if (indirectFingerprint != lastIndirectFingerprint) {
            lastIndirectFingerprint = indirectFingerprint;
            effective.indirectLightRevision++;
        }
    }

    private static long fingerprint(long seed, String value) {
        return seed * 31L + (value == null ? 0L : value.hashCode());
    }

    private static long fingerprint(long seed, float value) {
        return seed * 31L + Float.floatToIntBits(value);
    }

    private static long fingerprint(long seed, float[] values) {
        long result = seed;
        if (values != null) for (float value : values) result = fingerprint(result, value);
        return result;
    }

    private static long fingerprintQuantizedUnit(long seed, float[] values) {
        long result = seed;
        if (values != null) {
            for (float value : values) {
                result = fingerprintQuantized(result, clamp(value), 255.0f);
            }
        }
        return result;
    }

    private static long fingerprintQuantized(long seed, float value, float stepsPerUnit) {
        float finite = Float.isFinite(value) ? value : 0.0f;
        return seed * 31L + Math.round(finite * stepsPerUnit);
    }

    private void updateSmartWeather(float dt) {
        if (!celestialControls.smartWeatherEnabled) {
            state.smartWeatherNextSeconds = 0.0f;
            return;
        }
        smartWeatherRemaining -= dt;
        if (smartWeatherRemaining > 0.0f) {
            state.smartWeatherNextSeconds = smartWeatherRemaining;
            return;
        }
        SolumSeasonalWeatherPolicy.Decision decision = seasonalWeather.decide(
            celestialControls.climateProfile, smartWeatherDecisionIndex++);
        if (envPackage.findPreset(decision.presetId) == null) {
            celestialControls.smartWeatherEnabled = false;
            state.smartWeatherDecision = "disabled_missing_preset_" + decision.presetId;
            return;
        }
        selectWeatherInternal(decision.presetId, decision.transitionSeconds);
        smartWeatherRemaining = decision.holdSeconds;
        state.smartWeatherSeason = decision.season;
        state.smartWeatherProfile = decision.profile;
        state.smartWeatherDecision = decision.presetId + " · " + decision.evidence;
        state.smartWeatherNextSeconds = smartWeatherRemaining;
    }

    private void applyWeatherToCelestialControls() {
        SolumWeatherState weather = state.weather;
        // UDW owns shared weather inputs; it must not replace the selected UDS Cloud formula.
        // The normalized SOLUM package maps Coverage and Wind to the documented UDS/UDW 0..10
        // controls while exact profile, form, erosion and lighting scalars remain UDS-owned.
        celestialControls.udsExactCloudValues = true;
        celestialControls.cloudsEnabled = weather.cloudCoverage > 0.015f;
        celestialControls.cloudCoverage = clamp(weather.cloudCoverage);
        celestialControls.cloudDensity = clamp(weather.cloudDensity);
        celestialControls.udsCloudCoverage = clamp(weather.cloudCoverage) * 10.0f;
        celestialControls.udsUdwWindValue = clamp(weather.windSpeed) * 10.0f;
        celestialControls.activeCloudPreset = "UDS Exact · Weather · " + weather.name;
        celestialControls.cloudWindDirectionDegrees = weather.windDirectionDeg;
        celestialControls.udsCloudDirectionDegrees = normalizeDegrees(weather.windDirectionDeg);
    }

    private void updateIntegratedWeather(float dt) {
        if (celestialControls.precipitationEnabled) updatePrecipitation();
        else clearPrecipitation();
        if (celestialControls.lightningEnabled) updateLightning(dt);
        else clearLightning();
        if (celestialControls.surfaceWeatherEnabled) {
            updateSurface(dt);
            applySurfaceOverrides();
        } else {
            state.surface.wetness = state.surface.puddle = state.surface.snowCover = 0.0f;
            state.surface.ice = state.surface.dust = 0.0f;
        }
        updateAudio(dt);
    }

    private void clearPrecipitation() {
        SolumPrecipitationState precipitation = state.precipitation;
        precipitation.rain = precipitation.snow = precipitation.dust = 0.0f;
        precipitation.dustUdsAmount = precipitation.dustSpawnScale = 0.0f;
        precipitation.rainParticles = precipitation.snowParticles = precipitation.dustParticles = 0;
    }

    private void clearLightning() {
        state.lightning.active = false;
        state.lightning.enabled = false;
        state.lightning.flash = 0.0f;
        state.lighting.lightningLumens = 0.0f;
    }

    private void updateWeather(float dt) {
        if (!state.weatherTransitionActive) return;
        transitionElapsed += dt;
        float alpha = state.weatherTransitionDuration <= 0.0f ? 1.0f : clamp(transitionElapsed / state.weatherTransitionDuration);
        state.weather.interpolate(weatherFrom, weatherTarget, alpha);
        state.weatherTransitionAlpha = alpha;
        if (alpha >= 1.0f) { state.weatherTransitionActive=false; state.weather.set(weatherTarget); state.activePreset=weatherTarget.id; }
    }

    private void updateWind(float dt) {
        windPhase += dt * (0.5f + state.weather.windTurbulence * 2.4f);
        float wave = 0.55f + 0.28f * (float)Math.sin(windPhase) + 0.17f * (float)Math.sin(windPhase*2.37f+1.1f);
        SolumWindState w=state.wind; w.directionDeg=state.weather.windDirectionDeg; w.speed=state.weather.windSpeed;
        w.gust=clamp(state.weather.windGust*wave); w.turbulence=state.weather.windTurbulence; w.phase=windPhase;
        double radians=Math.toRadians(w.directionDeg); float magnitude=w.speed*(0.35f+w.gust*0.85f);
        w.x=(float)Math.sin(radians)*magnitude; w.z=(float)Math.cos(radians)*magnitude;
    }

    private void updateIntegratedWind(float dt) {
        float speed = clamp(state.weather.windSpeed);
        float turbulence = clamp(state.weather.windTurbulence);
        windPhase += dt * (0.45f + speed * 1.8f + turbulence * 0.65f);
        SolumWindState wind = state.wind;
        wind.directionDeg = state.weather.windDirectionDeg;
        wind.speed = speed;
        float gustWave = 0.55f + 0.28f * (float)Math.sin(windPhase)
            + 0.17f * (float)Math.sin(windPhase * 2.37f + 1.1f);
        wind.gust = clamp(state.weather.windGust * gustWave);
        wind.turbulence = turbulence;
        wind.phase = windPhase;
        double radians = Math.toRadians(wind.directionDeg);
        float magnitude = speed * (0.35f + wind.gust * 0.85f);
        wind.x = (float)Math.sin(radians) * magnitude;
        wind.z = (float)Math.cos(radians) * magnitude;
    }

    private void updateClouds(float dt) {
        SolumCloudState c=state.clouds; cloudPhase+=dt;
        c.coverage=state.weather.cloudCoverage; c.density=state.weather.cloudDensity; c.height=state.weather.cloudHeight; c.thickness=state.weather.cloudThickness;
        c.offsetX += state.wind.x*dt*0.35f*cloudSpeedScale; c.offsetZ += state.wind.z*dt*0.35f*cloudSpeedScale;
        c.lightAttenuation=1.0f-c.coverage*0.68f; c.lightningIllumination=state.lightning.flash;
        float base=0.86f-c.coverage*0.35f-state.weather.dust*0.18f;c.color[0]=base;c.color[1]=base*1.02f;c.color[2]=base*1.08f;
        if(cloudTintMode==1){c.color[0]*=1.08f;c.color[1]*=0.94f;c.color[2]*=0.82f;}else if(cloudTintMode==2){c.color[0]*=0.82f;c.color[1]*=0.94f;c.color[2]*=1.12f;}
        SolumEnvironmentQuality q=envPackage.findQuality(state.quality); c.visibleGroups=q.cloudGroups; c.quality=q.name;
    }

    private void updateCelestialClouds(float dt) {
        SolumCloudState c = state.clouds;
        boolean exact = celestialControls.udsExactCloudValues
            && SolumUdsCloudValues.CONTRACT_STATUS.equals(udsCloudValueOutput.formulaStatus);
        c.coverage = celestialControls.cloudsEnabled
            ? (exact ? udsCloudValueOutput.coverage * 0.1f : celestialControls.cloudCoverage)
            : 0.0f;
        c.density = exact ? udsCloudValueOutput.currentDensity : celestialControls.cloudDensity;
        c.softness = exact ? 0.0f : celestialControls.cloudSoftness;
        c.brightness = exact
            ? udsCloudValueOutput.multiscatteringLightIntensity
            : celestialControls.cloudBrightness;
        c.speed = exact ? udsCloudValueOutput.cloudSpeed : celestialControls.cloudSpeed;
        c.height = exact
            ? udsCloudValueOutput.bottomAltitudeKm : celestialControls.cloudHeightKm;
        c.thickness = exact
            ? udsCloudLayerOutput.totalLayerHeightKm : celestialControls.cloudThicknessKm;
        c.offsetX += dt * state.wind.x * (0.65f + c.speed * 0.50f);
        c.offsetZ += dt * state.wind.z * (0.65f + c.speed * 0.50f);
        if (c.offsetX > 44.0f) c.offsetX -= 44.0f;
        if (c.offsetZ > 36.0f) c.offsetZ -= 36.0f;
        c.lightAttenuation = 1.0f - c.coverage * 0.52f;
        c.lightningIllumination = 0.0f;
        c.visibleGroups = celestialControls.analyticClouds ? 0 : 12;
        c.quality = celestialControls.analyticClouds
            ? "P63_3_" + celestialControls.cloudQuality.toUpperCase().replace(' ', '_') + "_SPHERICAL_SHELL"
            : "P63_2B_LEGACY_GEOMETRY_FALLBACK";
        for (int index = 0; index < 3; index++) {
            c.color[index] = celestialControls.cloudTint[index] * c.brightness;
        }
    }

    private void updateAtmosphere() {
        SolumAtmosphereState a=state.atmosphere; float sunHeight=state.lighting.sunElevation;
        float day=clamp((sunHeight+0.08f)/0.24f); float twilight=clamp(1.0f-Math.abs(sunHeight)/0.24f);
        a.rayleigh=celestialOnlyMode ? celestialControls.rayleigh : 0.8f+state.weather.humidity*0.35f;
        a.mie=celestialOnlyMode ? celestialControls.mie : 0.025f+state.weather.humidity*0.12f+state.weather.dust*0.22f;
        a.mieAnisotropy = celestialOnlyMode ? celestialControls.mieG : a.mieAnisotropy;
        a.ozone = celestialOnlyMode ? celestialControls.ozone : a.ozone;
        a.horizonScattering=0.25f+a.mie*2.2f; a.twilight=twilight;
        // This color is the resolved mobile radiance/indirect reference, not an art-grade
        // replacement sky. The exact analytic material already owns Sun-angle-dependent
        // Rayleigh, Mie and absorption. Adding the old warm twilight vector here painted the
        // complete zenith, opposite sky and one-band diffuse with the same yellow tint.
        a.skyColor[0]=lerp(0.012f,0.20f,day);
        a.skyColor[1]=lerp(0.020f,0.43f,day);
        a.skyColor[2]=lerp(0.055f,0.82f,day);
        float dark=1.0f-state.weather.cloudCoverage*0.55f-state.weather.dust*0.30f;
        for(int i=0;i<3;i++)a.skyColor[i]=Math.max(0.005f,a.skyColor[i]*Math.max(0.18f,dark));
        a.horizonColor[0]=lerp(0.08f,0.68f,day);
        a.horizonColor[1]=lerp(0.10f,0.72f,day);
        a.horizonColor[2]=lerp(0.18f,0.82f,day);
    }

    private void updateFog() {
        SolumFogState f=state.fog; f.density=Math.min(0.12f,state.weather.fogDensity); f.distance=lerp(145.0f,18.0f,clamp(f.density/0.1055f));
        f.height=-0.5f; f.heightFalloff=state.weather.fogHeightFalloff; f.maximumOpacity=clamp(0.38f+f.density*5.0f);
        float night=1.0f-clamp((state.lighting.sunElevation+0.05f)/0.2f);
        f.color[0]=lerp(0.62f,0.08f,night); f.color[1]=lerp(0.68f,0.10f,night); f.color[2]=lerp(0.72f,0.18f,night);
        if(state.weather.dust>0){f.color[0]=0.48f;f.color[1]=0.31f;f.color[2]=0.16f;}
    }

    private void updatePrecipitation() {
        SolumEnvironmentQuality q=envPackage.findQuality(state.quality); SolumPrecipitationState p=state.precipitation;
        // Exact UDS Rain spawn ownership is Enable Rain Particles plus
        // pow(LocalWeatherState.Rain / 10, 1.7) * RainParticleSpawnCount. The former cloudGate
        // was an older SOLUM approximation that could turn a valid UI Rain request into zero.
        float rain = clamp(state.weather.rain);
        float snow = clamp(state.weather.snow);
        // SOLUM weather values are normalized. UDW owns Dust as 0..10 and the exact particle
        // writer maps only 3..10 to 0..1. Wind is a velocity input, not an enable multiplier.
        float dustUdsAmount = clamp(state.weather.dust) * 10.0f;
        float dust = clamp((dustUdsAmount - 3.0f) / 7.0f);
        p.rain=rain; p.snow=snow; p.dust=dust;
        p.dustUdsAmount=dustUdsAmount; p.dustSpawnScale=dust;
        p.particleLimit=q.particleLimit;
        float total=Math.max(0.0001f,p.rain+p.snow+p.dust); int active=(int)(q.particleLimit*clamp(total));
        p.rainParticles=(int)(active*p.rain/total);p.snowParticles=(int)(active*p.snow/total);p.dustParticles=Math.max(0,active-p.rainParticles-p.snowParticles);
        p.windTiltX=state.wind.x;p.windTiltZ=state.wind.z;p.blockedCells=0;p.exposedCells=0;
        for(int z=-3;z<=3;z++)for(int x=-3;x<=3;x++){float wx=cameraX+x*2.0f,wz=cameraZ+z*2.0f;if(occlusion.blocksPrecipitation(wx,1.5f,wz))p.blockedCells++;else p.exposedCells++;}
    }

    private void updateLightning(float dt) {
        SolumLightningState l=state.lightning;
        l.enabled=state.weather.lightningEnabled>=0.5f
            && state.weather.lightningPotential>0.01f
            && state.precipitation.rain>=0.72f
            && state.precipitation.snow<=0.001f
            && state.weather.cloudCoverage>=0.72f
            && state.weather.cloudDensity>=0.75f;
        if(!l.enabled){l.active=false;l.flash=0;nextStrike=0;state.lighting.lightningLumens=0.0f;return;}
        if(l.active){strikeElapsed+=dt;float alpha=clamp(strikeElapsed/Math.max(0.1f,strikeDuration));float pulse=(float)Math.pow(Math.max(0.0,Math.sin(alpha*Math.PI*7.0)),12.0);l.flash=state.weather.lightningPotential*Math.max((float)Math.exp(-alpha*8.0),pulse*(1.0f-alpha));if(alpha>=1){l.active=false;l.flash=0;}}
        else {if(nextStrike<=0)nextStrike=scheduleStrike();nextStrike-=dt;if(nextStrike<=0)beginStrike();}
        state.lighting.lightningLumens=l.flash*l.lightIntensity*4200.0f;
    }

    private void beginStrike(){SolumLightningState l=state.lightning;l.active=true;l.eventIndex++;strikeElapsed=0;rngState=xorshift(rngState);strikeDuration=lerp(envPackage.lightningDurationMin,envPackage.lightningDurationMax,random());rngState=xorshift(rngState);l.strikeX=(random()-0.5f)*18.0f;rngState=xorshift(rngState);l.strikeZ=-3.0f-random()*14.0f;l.distanceKm=0.25f+random()*2.75f;l.thunderDelaySeconds=l.distanceKm*envPackage.thunderDelayPerKm;nextStrike=scheduleStrike();}
    private float scheduleStrike(){rngState=xorshift(rngState);float average=60.0f/Math.max(0.1f,envPackage.lightningFrequency);return envPackage.lightningSpawnPeriod+average*(0.4f+random()*1.2f);}

    private void updateSurface(float dt){SolumSurfaceWeatherState s=state.surface;float exposure=state.cameraInside||state.cameraUnderRoof?0.0f:1.0f;float rain=state.precipitation.rain;float snow=state.precipitation.snow;float dust=state.precipitation.dust;float target=clamp(Math.max(state.weather.wetnessTarget*rain,rain*0.96f))*(1.0f-dust*0.82f);float wetRate=(0.35f+rain*1.65f)/Math.max(1,envPackage.wetCoverageSeconds);float dryRate=(0.3f+0.7f*clamp(state.lighting.sunElevation)+dust*1.4f)/Math.max(1,envPackage.drySeconds);s.wetness=approach(s.wetness,target,dt*(s.wetness<target?wetRate:dryRate));s.exposedWetness=s.wetness;s.coveredWetness=approach(s.coveredWetness,0,dt*dryRate*0.3f);float puddleTarget=clamp((s.wetness-0.45f)*1.8f)*envPackage.puddleCoverage*(0.35f+rain);s.puddle=approach(s.puddle,puddleTarget,dt*(rain>0?0.06f:0.012f));float snowTarget=clamp(Math.max(state.weather.snowTarget*snow,snow*0.9f));s.snowCover=approach(s.snowCover,snowTarget,dt*(snow>0?0.025f+snow*0.05f:0.008f));s.exposedSnow=s.snowCover;s.interiorSnow=0.0f;s.ice=clamp(Math.min(s.wetness*0.72f,s.snowCover*0.58f+snow*0.22f));s.dust=approach(s.dust,dust,dt*(dust>0?0.05f:0.008f));s.roughnessScale=lerp(1.0f,0.24f,s.wetness);s.reflectionBoost=s.wetness*0.75f+s.puddle*0.6f+s.ice*0.35f;if(exposure==0){s.interiorSnow=0;s.coveredWetness=Math.min(s.coveredWetness,0.08f);}}

    private void updateAudio(float dt){SolumEnvironmentAudioState a=state.audio;float rate=Math.min(1,dt*1.8f);float precipitationExposure=state.cameraInside||state.cameraUnderRoof?0.0f:1.0f;float windExposure=state.cameraInside||state.cameraUnderRoof?0.18f:1.0f;a.rainGain=lerp(a.rainGain,state.precipitation.rain*precipitationExposure,rate);a.windGain=lerp(a.windGain,clamp(state.weather.windSpeed+state.weather.windGust*0.3f)*windExposure,rate);a.snowGain=lerp(a.snowGain,state.precipitation.snow*precipitationExposure,rate);a.sandGain=lerp(a.sandGain,state.precipitation.dust*windExposure,rate);float interior=state.cameraInside||state.cameraUnderRoof?0.22f:1.0f;a.interiorAttenuation=lerp(a.interiorAttenuation,interior,Math.min(1,dt*2.5f));a.lowPassMix=1.0f-a.interiorAttenuation;a.activeProfile=a.rainGain>0.05f?"rain":(a.snowGain>0.05f?"snow":(a.sandGain>0.05f?"sand":(a.windGain>0.25f?"wind":"calm")));if(state.lightning.eventIndex>0&&state.lightning.eventIndex!=audioLightningEvent){audioLightningEvent=state.lightning.eventIndex;a.thunderPendingSeconds=state.lightning.thunderDelaySeconds;}else if(a.thunderPendingSeconds>=0)a.thunderPendingSeconds-=dt;}

    private void updateIbl(){String slot;if(state.weather.snow>0.12f)slot="snow";else if(state.weather.lightningEnabled>=0.5f)slot="storm";else if(state.weather.rain>0.1f||state.weather.cloudCoverage>0.64f)slot="overcast";else if(state.weather.dust>0.1f)slot="sand";else if(state.lighting.sunElevation<0.03f)slot="night";else if(state.lighting.sunElevation<0.26f)slot="sunset";else slot="day";if(!slot.equals(lastIblSlot)){lastIblSlot=slot;state.lighting.iblSlot=slot;state.lighting.iblRevision++;}state.lighting.iblBlend=(state.weatherTransitionActive?0.58f+Math.abs(state.weatherTransitionAlpha-0.5f)*0.84f:1.0f)*iblIntensityScale;}

    private void applyCelestialOverrides(){
        SolumEnvironmentLightingState l=state.lighting;
        if (celestialOnlyMode) {
            celestialControls.sanitize();
            SolumCelestialCoordinateSystem.update(state.timeOfDay,
                celestialControls.sunElevationOffsetDegrees, celestialControls.moonElevationOffsetDegrees, l);
            boolean sunTrajectoryValid = true;
            if (celestialControls.udsExactSunTrajectory) {
                populateUdsSunTrajectoryInputs();
                SolumUdsSunTrajectory.evaluate(udsSunTrajectoryInputs, udsSunTrajectoryOutput);
                copy3(udsSunTrajectoryOutput.filamentLightDirection, l.sunDirection);
                copy3(udsSunTrajectoryOutput.filamentVisualDirection, l.sunVisualDirection);
                l.sunTimeInRange = udsSunTrajectoryOutput.timeInRange;
                l.sunTimeCycleDegrees = udsSunTrajectoryOutput.timeCycleDegrees;
                l.sunExtendDawnDuskZ = udsSunTrajectoryOutput.extendDawnDuskZ;
                l.sunTrajectorySource = "UDS.Cache Sun and Moon Orientation/Set Time Cycle Degrees";
                l.sunTrajectoryStatus = udsSunTrajectoryOutput.status;
                updateSunDerivedState(l);
                sunTrajectoryValid = SolumUdsSunTrajectory.CONTRACT_STATUS.equals(udsSunTrajectoryOutput.status);
            } else {
                l.sunTimeInRange = state.timeOfDay;
                l.sunTimeCycleDegrees = 0.0f;
                l.sunExtendDawnDuskZ = 1.0f;
                l.sunTrajectorySource = "SOLUM_LEGACY_SOLAR_ORBIT";
                l.sunTrajectoryStatus = "APPROXIMATION_USER_SELECTED";
            }
            populateUdsCloudCoverageInputs();
            SolumUdsCloudCoverageValues.evaluate(
                udsCloudCoverageInput, udsCloudCoverageOutput);
            populateUdsCloudValueInputs();
            udsCloudValueInput.cachedSunVectorZ =
                celestialControls.udsExactSunTrajectory && sunTrajectoryValid
                    ? (float)udsSunTrajectoryOutput.ueCachedSunVector[2] : 0.0f;
            udsCloudValueInput.localCloudCoverage = exactCloudCoverageActive()
                ? udsCloudCoverageOutput.localCloudCoverage : 0.0f;
            SolumUdsCloudValues.evaluate(udsCloudValueInput, udsCloudValueOutput);
            populateUdsCloudLayerInputs();
            SolumUdsCloudLayerValues.evaluate(
                udsCloudLayerInput, udsCloudLayerOutput);
            populateUdsCloudViewSamplingInputs();
            SolumUdsCloudViewSamplingValues.evaluate(
                udsCloudViewSamplingInput, udsCloudViewSamplingOutput);
            populateUdsCloudOpticalInputs();
            SolumUdsCloudOpticalValues.evaluate(
                udsCloudOpticalInput, udsCloudOpticalOutput);

            boolean exactSunValues = celestialControls.udsExactSunTrajectory && sunTrajectoryValid;
            if (exactSunValues) {
                populateUdsSunValueInputs();
                SolumUdsSunValues.evaluate(udsSunValueInputs, udsSunValueOutput);
                l.sunLux = celestialControls.sunEnabled
                    ? udsSunValueOutput.currentSunLightIntensityLux : 0.0f;
                l.sunDiskBrightness = celestialControls.sunEnabled
                    && maxRgb(udsSunValueOutput.currentSunDiskColor) > 0.0001f
                    ? celestialControls.sunDiscVisibility : 0.0f;
                copy3(udsSunValueOutput.currentSunLightColor, l.sunColor);
                System.arraycopy(udsSunValueOutput.currentSunDiskColor, 0, l.sunDiskColor, 0, 4);
                l.sunRadiusRadians = udsSunValueOutput.currentSunRadiusRadians;
                l.sunSoftness = udsSunValueOutput.sunSoftness;
                l.sunHighlightIntensity = udsSunValueOutput.sunHighlightIntensity;
                l.sunHighlightRadius = udsSunValueOutput.sunHighlightRadius;
                l.shineIntensity = udsSunValueOutput.shineIntensity;
                l.sunHeight = udsSunValueOutput.sunHeight;
                l.sunDirectionalBalance = udsSunValueOutput.scaledDirectionalBalance;
                l.sunValuesSource = "UDS.Current Sun Radius/Light/Disk + extracted FRichCurves";
                l.sunValuesStatus = celestialControls.cloudsEnabled
                    ? SolumUdsSunValues.CLOUD_RUNTIME_STATUS : SolumUdsSunValues.CLEAR_RUNTIME_STATUS;
            } else {
                float day = smoothStep(-0.08f, 0.10f, l.sunElevation);
                l.sunLux = celestialControls.sunEnabled && sunTrajectoryValid
                    ? celestialControls.sunLightLux * day : 0.0f;
                l.sunDiskBrightness = celestialControls.sunEnabled && sunTrajectoryValid
                    ? celestialControls.sunVisualBrightness * smoothStep(-0.04f, 0.06f, l.sunElevation) : 0.0f;
                System.arraycopy(celestialControls.sunTint, 0, l.sunColor, 0, 3);
                l.sunDiskColor[0] = celestialControls.sunTint[0];
                l.sunDiskColor[1] = celestialControls.sunTint[1];
                l.sunDiskColor[2] = celestialControls.sunTint[2];
                l.sunDiskColor[3] = 1.0f;
                l.sunValuesSource = "SOLUM_LEGACY_SUN_VALUES";
                l.sunValuesStatus = "APPROXIMATION_USER_SELECTED";
            }
            boolean moonTrajectoryValid = false;
            if (celestialControls.udsExactMoonTrajectory && sunTrajectoryValid) {
                populateUdsMoonTrajectoryInputs();
                SolumUdsMoonTrajectory.evaluate(udsMoonTrajectoryInputs, udsMoonTrajectoryOutput);
                copy3(udsMoonTrajectoryOutput.filamentLightDirection, l.moonDirection);
                copy3(udsMoonTrajectoryOutput.filamentVisualDirection, l.moonVisualDirection);
                copy3(udsMoonTrajectoryOutput.ueMoonAlignment, l.moonAlignmentUe);
                ueVectorToFilament(
                    udsMoonTrajectoryOutput.ueMoonAlignment, l.moonXAxisFilament);
                l.moonTimeCycleDegrees = udsMoonTrajectoryOutput.cycleDegrees;
                l.moonTrajectorySource =
                    "UDS.Cache Sun and Moon Orientation/Moon Z Vector/Non Sim Moon Alignment";
                l.moonTrajectoryStatus = udsMoonTrajectoryOutput.status;
                updateMoonDerivedState(l);
                moonTrajectoryValid = SolumUdsMoonTrajectory.CONTRACT_STATUS.equals(
                    udsMoonTrajectoryOutput.status);
            } else {
                l.moonTrajectorySource = "SOLUM_LEGACY_LUNAR_ORBIT";
                l.moonTrajectoryStatus = celestialControls.udsExactMoonTrajectory
                    ? "PARTIAL_EXACT_MOON_REQUIRES_VERIFIED_TIME_CYCLE"
                    : "APPROXIMATION_USER_SELECTED";
            }
            if (moonTrajectoryValid) {
                populateUdsMoonValueInputs();
                SolumUdsMoonValues.evaluate(udsMoonValueInputs, udsMoonValueOutput);
                l.moonLitPercent = udsMoonValueOutput.moonLitPercent;
                l.moonPhaseLightMultiplier = udsMoonValueOutput.phaseLightMultiplier;
                l.moonScaleRadiansUds = udsMoonValueOutput.currentMoonScaleRadians;
                l.moonCombinedNightBrightness =
                    udsMoonValueOutput.combinedNightBrightness;
                l.moonUnfilteredLightIntensity =
                    udsMoonValueOutput.unfilteredMoonLightIntensity;
                l.moonMaterialIntensity =
                    udsMoonValueOutput.currentMoonMaterialIntensity;
                l.moonEffectiveIllumination =
                    udsMoonValueOutput.moonEffectiveIllumination;
                copy3(udsMoonValueOutput.currentMoonPhaseVectorUe,
                    l.moonPhaseVectorUe);
                l.moonLux = celestialControls.moonEnabled
                    ? udsMoonValueOutput.filteredMoonLightIntensity : 0.0f;
                l.moonDiskBrightness = celestialControls.moonEnabled
                    ? udsMoonValueOutput.currentMoonMaterialIntensity : 0.0f;
                l.moonPhase = udsMoonValueOutput.moonLitPercent;
                copy3(udsMoonValueOutput.currentMoonLightColor, l.moonColor);
                l.moonValuesSource =
                    "UDS.Current Moon Phase/Scale/Light/Material/Effective Illumination";
                l.moonValuesStatus = celestialControls.cloudsEnabled
                    ? SolumUdsMoonValues.CLOUD_RUNTIME_STATUS
                    : SolumUdsMoonValues.CLEAR_RUNTIME_STATUS;
            } else if (!celestialControls.udsExactMoonTrajectory) {
                float night = smoothStep(-0.08f, 0.10f, l.moonElevation);
                float phaseAngle = (float)Math.toRadians(
                    celestialControls.moonPhaseAngleDegrees);
                float phaseLight = ((float)Math.sin(phaseAngle)
                    + ((float)Math.PI - phaseAngle) * (float)Math.cos(phaseAngle))
                    / (float)Math.PI;
                phaseLight = clamp(phaseLight);
                l.moonLux = celestialControls.moonEnabled
                    ? celestialControls.moonLightLux * night * phaseLight : 0.0f;
                l.moonDiskBrightness = celestialControls.moonEnabled
                    ? celestialControls.moonVisualBrightness * night : 0.0f;
                l.moonPhase = celestialControls.moonPhase;
                l.moonLitPercent = celestialControls.moonPhase;
                l.moonPhaseLightMultiplier = phaseLight;
                l.moonScaleRadiansUds = 0.0f;
                l.moonCombinedNightBrightness = 1.0f;
                l.moonUnfilteredLightIntensity = l.moonLux;
                l.moonMaterialIntensity = l.moonDiskBrightness;
                l.moonEffectiveIllumination = l.moonDiskBrightness;
                l.moonValuesSource = "SOLUM_LEGACY_MOON_VALUES";
                l.moonValuesStatus = "APPROXIMATION_USER_SELECTED";
                System.arraycopy(celestialControls.moonLightTint, 0,
                    l.moonColor, 0, 3);
            } else {
                l.moonLitPercent = SolumUdsMoonValues.currentMoonLitPercent(
                    celestialControls.udsMoonPhaseDays, celestialControls.moonEnabled,
                    celestialControls.udsRenderMoonPhases);
                l.moonPhaseLightMultiplier = SolumUdsMoonValues.phaseLightMultiplier(
                    l.moonLitPercent, celestialControls.udsRenderMoonPhases,
                    SolumUdsMoonValues.NEW_MOON_LIGHT_BRIGHTNESS);
                l.moonScaleRadiansUds = 0.0f;
                l.moonCombinedNightBrightness = 1.0f;
                l.moonUnfilteredLightIntensity = 0.0f;
                l.moonMaterialIntensity = 0.0f;
                l.moonEffectiveIllumination = 0.0f;
                l.moonLux = 0.0f;
                l.moonDiskBrightness = 0.0f;
                l.moonPhase = l.moonLitPercent;
                l.moonValuesSource = "UDS_MOON_VALUES_FAIL_CLOSED";
                l.moonValuesStatus = SolumUdsMoonValues.MANUAL_ANGLE_RUNTIME_STATUS;
                System.arraycopy(celestialControls.moonLightTint, 0, l.moonColor, 0, 3);
            }
            l.moonCastsShadows =
                celestialControls.moonEnabled && celestialControls.udsMoonCastsShadows;
            l.moonLightingChannel0 = celestialControls.udsMoonLightingChannel0;
            l.moonLightingChannel1 = celestialControls.udsMoonLightingChannel1;
            l.moonLightingChannel2 = celestialControls.udsMoonLightingChannel2;
            populateUdsCloudTransportInputs(moonTrajectoryValid);
            SolumUdsCloudTransportValues.evaluate(
                udsCloudTransportInput, udsCloudTransportOutput);
            float starFade = 1.0f - smoothStep(-0.18f, 0.06f, l.sunElevation);
            l.starVisibility = celestialControls.starsEnabled
                ? clamp(celestialControls.starBrightness * starFade) : 0.0f;
            if (celestialControls.cloudsEnabled
                    && !celestialControls.udsExactCloudValues) {
                float opticalDepth = celestialControls.cloudCoverage * celestialControls.cloudDensity
                    * celestialControls.cloudShadowStrength * 3.4f;
                float cloudTransmission = (float)Math.exp(-Math.max(0.0f, opticalDepth));
                l.moonLux *= cloudTransmission;
            }
            populateUdsAtmosphereValueInputs(
                sunTrajectoryValid ? udsSunTrajectoryOutput.ueCachedSunVector[2] : 0.0f);
            SolumUdsAtmosphereValues.evaluate(
                udsAtmosphereValueInput, udsAtmosphereValueOutput);
            celestialControls.activeSkySource = celestialControls.analyticSky
                ? "FILAMENT_ADAPTED_ANALYTIC_" + skySource(l.sunElevation)
                : "LEGACY_" + skySource(l.sunElevation);
            return;
        }
        normalizeDirection(l.sunVisualDirection, -l.sunDirection[0], -l.sunDirection[1], -l.sunDirection[2]);
        normalizeDirection(l.moonVisualDirection, -l.moonDirection[0], -l.moonDirection[1], -l.moonDirection[2]);
        l.sunElevationDegrees = (float)Math.toDegrees(Math.asin(Math.max(-1.0f, Math.min(1.0f, l.sunVisualDirection[1]))));
        l.moonElevationDegrees = (float)Math.toDegrees(Math.asin(Math.max(-1.0f, Math.min(1.0f, l.moonVisualDirection[1]))));
        l.sunAboveHorizon = l.sunElevationDegrees > 0.0f;
        l.moonAboveHorizon = l.moonElevationDegrees > 0.0f;
        if(!Float.isNaN(manualMoonPhase))l.moonPhase=manualMoonPhase;l.sunLux*=sunScale;l.sunDiskBrightness*=sunScale;l.moonLux*=moonScale;l.moonDiskBrightness*=moonScale;l.starVisibility=clamp(l.starVisibility*starBrightness);if(sunTintMode==1){l.sunColor[0]=1;l.sunColor[1]*=0.84f;l.sunColor[2]*=0.62f;}else if(sunTintMode==2){l.sunColor[0]*=0.82f;l.sunColor[1]*=0.92f;l.sunColor[2]=1;}if(moonTintMode==1){l.moonColor[0]=0.68f;l.moonColor[1]=0.72f;l.moonColor[2]=0.78f;}else if(moonTintMode==2){l.moonColor[0]=0.35f;l.moonColor[1]=0.50f;l.moonColor[2]=1.0f;}
    }

    private void populateUdsSunTrajectoryInputs() {
        udsSunTrajectoryInputs.timeOfDay = state.timeOfDay;
        udsSunTrajectoryInputs.dawnTime = celestialControls.udsDawnTime;
        udsSunTrajectoryInputs.duskTime = celestialControls.udsDuskTime;
        udsSunTrajectoryInputs.daylightSavingsTime = celestialControls.udsDaylightSavingsTime;
        udsSunTrajectoryInputs.simulateRealSun = false;
        udsSunTrajectoryInputs.simulateRealMoon = false;
        udsSunTrajectoryInputs.manuallyPositionSunTarget = false;
        udsSunTrajectoryInputs.sunPitchDegrees = celestialControls.udsSunPitchDegrees;
        udsSunTrajectoryInputs.sunYawDegrees = celestialControls.udsSunYawDegrees;
        udsSunTrajectoryInputs.sunVerticalOffset = celestialControls.udsSunVerticalOffset;
        udsSunTrajectoryInputs.extendDawnAndDusk = celestialControls.udsExtendDawnAndDusk;
        // SOLUM's environment dome has no independently rotated sky actor; its source-equivalent
        // actor yaw is therefore the verified zero default.
        udsSunTrajectoryInputs.actorYawDegrees = 0.0;
    }

    private void populateUdsSunValueInputs() {
        udsSunValueInputs.cachedSunVectorZ = udsSunTrajectoryOutput.ueCachedSunVector[2];
        // The selected DemoMap fixture owns SkyAtmosphere. The previous hard-coded CDO branch
        // made Sun colour/intensity transitions disagree with the effective environment mode.
        udsSunValueInputs.usingSkyAtmosphere = selectedSkyAtmosphereActive();
        state.lighting.sunAtmosphereMode = udsSunValueInputs.usingSkyAtmosphere
            ? "SKY_ATMOSPHERE" : "LEGACY_SKY_MATERIAL";
        udsSunValueInputs.usingSpaceMode = false;
        udsSunValueInputs.sunLightIntensityLux = celestialControls.sunLightLux;
        udsSunValueInputs.sunDiskIntensity = celestialControls.sunVisualBrightness;
        udsSunValueInputs.sunScaleDegrees = celestialControls.sunAngularSizeDegrees;
        udsSunValueInputs.scaleSunRadiusNearHorizon = 1.0;
        udsSunValueInputs.sunSoftness = celestialControls.sunLimbDarkening;
        udsSunValueInputs.directionalBalance = 1.0;
        udsSunValueInputs.lightingBrightnessDay = 1.0;
        udsSunValueInputs.lightingBrightnessDawnDusk = 1.0;
        udsSunValueInputs.lightingBrightnessNight = 1.0;
        udsSunValueInputs.eclipsePercent = 1.0;
        udsSunValueInputs.saturation = celestialControls.udsSaturation;
        udsSunValueInputs.localCloudCoverage = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localCloudCoverage : 0.0;
        udsSunValueInputs.fog = 1.0;
        udsSunValueInputs.applyFlatCloudiness = false;
        udsSunValueInputs.cloudPaintCanSubtractCoverage = false;
        udsSunValueInputs.cachedDirectionalLightDimming = exactCloudOpticalActive()
            ? udsCloudOpticalOutput.directionalLightDimming : 1.0;
        udsSunValueInputs.cachedDirectionalInscatteringMultiplier =
            exactCloudOpticalActive()
                ? udsCloudOpticalOutput.directionalInscatteringMultiplier : 1.0;
        udsSunValueInputs.cachedInvertedGlobalOcclusion = 0.0;
        udsSunValueInputs.sunLightIntensityMultiplierInInteriors = 1.0;
        udsSunValueInputs.fadeDownHighSunLightIntensityBelowHorizon = true;
        setColor4(udsSunValueInputs.sunLightColor, celestialControls.sunLightTint);
        setColor4(udsSunValueInputs.sunDiskTint, celestialControls.sunTint);
        udsSunValueInputs.cachedSolarEclipseTint[0] = 1.0f;
        udsSunValueInputs.cachedSolarEclipseTint[1] = 1.0f;
        udsSunValueInputs.cachedSolarEclipseTint[2] = 1.0f;
        udsSunValueInputs.cachedSolarEclipseTint[3] = 1.0f;
    }

    private void populateUdsMoonTrajectoryInputs() {
        udsMoonTrajectoryInputs.timeCycleDegrees = udsSunTrajectoryOutput.timeCycleDegrees;
        udsMoonTrajectoryInputs.extendDawnDuskZ = udsSunTrajectoryOutput.extendDawnDuskZ;
        udsMoonTrajectoryInputs.simulateRealMoon = false;
        udsMoonTrajectoryInputs.manuallyPositionMoonTarget = false;
        udsMoonTrajectoryInputs.moonPitchDegrees = celestialControls.udsMoonPitchDegrees;
        udsMoonTrajectoryInputs.moonYawDegrees = celestialControls.udsMoonYawDegrees;
        udsMoonTrajectoryInputs.moonVerticalOffset = celestialControls.udsMoonVerticalOffset;
        udsMoonTrajectoryInputs.moonOrbitOffset = celestialControls.udsMoonOrbitOffset;
        udsMoonTrajectoryInputs.moonTextureRotationDegrees =
            celestialControls.udsMoonTextureRotationDegrees;
        // SOLUM's sky dome has no independently rotated actor; source-equivalent yaw is zero.
        udsMoonTrajectoryInputs.actorYawDegrees = 0.0;
    }

    private void populateUdsMoonValueInputs() {
        udsMoonValueInputs.cachedMoonVectorZ =
            udsMoonTrajectoryOutput.ueCachedMoonVector[2];
        udsMoonValueInputs.cachedSunVectorZ =
            udsSunTrajectoryOutput.ueCachedSunVector[2];
        udsMoonValueInputs.renderMoon = celestialControls.moonEnabled;
        udsMoonValueInputs.renderMoonPhases = celestialControls.udsRenderMoonPhases;
        udsMoonValueInputs.usingSkyAtmosphere = selectedSkyAtmosphereActive();
        state.lighting.moonAtmosphereMode = udsMoonValueInputs.usingSkyAtmosphere
            ? "SKY_ATMOSPHERE" : "LEGACY_SKY_MATERIAL";
        udsMoonValueInputs.usingSpaceMode = false;
        udsMoonValueInputs.moonPhaseDays = celestialControls.udsMoonPhaseDays;
        udsMoonValueInputs.moonScaleDegrees = celestialControls.moonAngularSizeDegrees;
        udsMoonValueInputs.scaleMoonRadiusNearHorizon =
            celestialControls.udsScaleMoonRadiusNearHorizon;
        udsMoonValueInputs.moonLightIntensity = celestialControls.moonLightLux;
        udsMoonValueInputs.moonTextureIntensityDay =
            celestialControls.udsMoonTextureIntensityDay;
        udsMoonValueInputs.moonTextureIntensityNight =
            celestialControls.udsMoonTextureIntensityNight;
        udsMoonValueInputs.newMoonLightBrightness =
            SolumUdsMoonValues.NEW_MOON_LIGHT_BRIGHTNESS;
        udsMoonValueInputs.eclipsePercent = 1.0;
        // The positional Moon cloud mask remains independently unresolved. Common Derivatives
        // only closes the shared local-overcast scalar and must not invent disk occlusion.
        udsMoonValueInputs.moonsCloudMask = 1.0;
        udsMoonValueInputs.localOvercast01 = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localOvercast01 : 0.0;
        udsMoonValueInputs.nightBrightness =
            celestialControls.udsNightBrightness;
        udsMoonValueInputs.extraNightBrightnessWhenCloudy = 0.0;
        udsMoonValueInputs.scaledDirectionalBalance =
            exactSunDirectionalBalance();
        udsMoonValueInputs.cachedDirectionalLightDimming = exactCloudOpticalActive()
            ? udsCloudOpticalOutput.directionalLightDimming : 1.0;
        udsMoonValueInputs.cachedDirectionalInscatteringMultiplier =
            exactCloudOpticalActive()
                ? udsCloudOpticalOutput.directionalInscatteringMultiplier : 1.0;
        udsMoonValueInputs.cachedInvertedGlobalOcclusion = 0.0;
        udsMoonValueInputs.moonLightIntensityMultiplierInInteriors = 1.0;
        udsMoonValueInputs.saturation = celestialControls.udsSaturation;
        setColor4(udsMoonValueInputs.moonLightColor,
            celestialControls.moonLightTint);
        setColor4(udsMoonValueInputs.moonMaterialColor,
            celestialControls.moonTint);
    }

    private void populateUdsCloudValueInputs() {
        udsCloudValueInput.coverage = celestialControls.udsCloudCoverage;
        udsCloudValueInput.bottomAltitudeKm =
            celestialControls.udsCloudBottomAltitudeKm;
        udsCloudValueInput.layerHeightScale =
            celestialControls.udsCloudLayerHeightScale;
        udsCloudValueInput.volumetricScale =
            celestialControls.udsVolumetricCloudsScale;
        udsCloudValueInput.formationTextureScale =
            celestialControls.udsCloudFormationTextureScale;
        udsCloudValueInput.formationZShift =
            celestialControls.udsCloudFormationZShift;
        udsCloudValueInput.erosionIntensity =
            celestialControls.udsCloudErosionIntensity;
        udsCloudValueInput.noiseScale = celestialControls.udsCloudNoiseScale;
        udsCloudValueInput.extinctionScale =
            celestialControls.udsCloudExtinctionScale;
        udsCloudValueInput.cloudSpeed = celestialControls.udsCloudSpeed;
        udsCloudValueInput.formationChangeSpeed =
            celestialControls.udsCloudFormationChangeSpeed;
        udsCloudValueInput.highFrequencyNoise =
            celestialControls.udsCloudHighFrequencyNoise;
        udsCloudValueInput.highFrequencyDistortion =
            celestialControls.udsCloudHighFrequencyDistortion;
        udsCloudValueInput.overcastTurbulence =
            celestialControls.udsCloudOvercastTurbulence;
        udsCloudValueInput.macroScale = celestialControls.udsCloudMacroScale;
        udsCloudValueInput.macroVariation =
            celestialControls.udsCloudMacroVariation;
        udsCloudValueInput.cloudFormationMipLevel =
            celestialControls.udsCloudFormationMipLevel;
        udsCloudValueInput.cloudDirectionDegrees =
            celestialControls.udsCloudDirectionDegrees;
        udsCloudValueInput.noiseVerticalMovement =
            celestialControls.udsCloudNoiseVerticalMovement;
        udsCloudValueInput.cloudsPositionXCm =
            celestialControls.udsCloudPositionXCm;
        udsCloudValueInput.cloudsPositionYCm =
            celestialControls.udsCloudPositionYCm;
        udsCloudValueInput.cloudsPositionZCm =
            celestialControls.udsCloudPositionZCm;
        udsCloudValueInput.cloudsBTime =
            celestialControls.udsCloudsBTime;
        udsCloudValueInput.multiscatteringPhase1 =
            celestialControls.udsCloudMultiscatteringPhase1;
        udsCloudValueInput.multiscatteringPhase2 =
            celestialControls.udsCloudMultiscatteringPhase2;
        udsCloudValueInput.multiscatteringLightIntensity =
            celestialControls.udsCloudMultiscatteringLightIntensity;
        udsCloudValueInput.multiscatteringLightOcclusion =
            celestialControls.udsCloudMultiscatteringLightOcclusion;
        udsCloudValueInput.multiscatteringEccentricity =
            celestialControls.udsCloudMultiscatteringEccentricity;
        udsCloudValueInput.contrast = SolumUdsCloudValues.DEFAULT_CONTRAST;
    }

    private void populateUdsCloudLayerInputs() {
        udsCloudLayerInput.twoLayers = celestialControls.udsCloudTwoLayers;
        udsCloudLayerInput.firstLayerHeightKm = udsCloudValueOutput.layerHeightKm;
        udsCloudLayerInput.globalCoverage03 = udsCloudCoverageOutput.globalCoverage03;
        udsCloudLayerInput.distanceBetweenLayersKm =
            celestialControls.udsCloudDistanceBetweenLayersKm;
        udsCloudLayerInput.layer2CloudScaleX =
            celestialControls.udsCloudLayer2ScaleX;
        udsCloudLayerInput.layer2CloudScaleY =
            celestialControls.udsCloudLayer2ScaleY;
        udsCloudLayerInput.layer2CoverageScale =
            celestialControls.udsCloudLayer2CoverageScale;
        udsCloudLayerInput.layer2MipOffset =
            celestialControls.udsCloudLayer2MipOffset;
        udsCloudLayerInput.layer2ExtinctionScale =
            celestialControls.udsCloudLayer2ExtinctionScale;
    }

    private void populateUdsCloudViewSamplingInputs() {
        udsCloudViewSamplingInput.cachedSunVectorZ =
            udsCloudValueInput.cachedSunVectorZ;
        udsCloudViewSamplingInput.localCloudCoverage =
            udsCloudCoverageOutput.localCloudCoverage;
        udsCloudViewSamplingInput.cameraCloudLayerNormalizedHeight =
            udsCloudCoverageOutput.cameraCloudLayerNormalizedHeight;
        udsCloudViewSamplingInput.twoLayers = udsCloudLayerOutput.twoLayers;
        udsCloudViewSamplingInput.firstLayerHeightKm =
            udsCloudLayerOutput.firstLayerHeightKm;
        udsCloudViewSamplingInput.distanceBetweenLayersKm =
            udsCloudLayerOutput.distanceBetweenLayersKm;
        udsCloudViewSamplingInput.volumetricCloudsScale =
            celestialControls.udsVolumetricCloudsScale;
        udsCloudViewSamplingInput.closeViewSampleRatio =
            celestialControls.udsCloudCloseViewSampleRatio;
        udsCloudViewSamplingInput.volumetricRenderingMode =
            celestialControls.udsVolumetricCloudRenderingMode;
        udsCloudViewSamplingInput.materialQuality = celestialControls.cloudQuality;
        // SOLUM's interactive Android runtime maps to the UDS Game/Realtime branch. The
        // Cinematic/Offline project mode remains a separate, intentionally disabled contract.
        udsCloudViewSamplingInput.cinematicProjectMode = false;
    }

    private void populateUdsCloudCoverageInputs() {
        udsCloudCoverageInput.cloudCoverage = celestialControls.udsCloudCoverage;
        udsCloudCoverageInput.cameraWorldYMetres = cameraY;
        udsCloudCoverageInput.cloudBottomAltitudeKm =
            celestialControls.udsCloudBottomAltitudeKm;
        udsCloudCoverageInput.cloudLayerHeightScale =
            celestialControls.udsCloudLayerHeightScale;
        udsCloudCoverageInput.volumetricCloudsScale =
            celestialControls.udsVolumetricCloudsScale;
        // The default source branch has no Cloud Paint target. Full 32x32 field ownership and
        // the UDW interface are separate C1 patches; never synthesize a sample here.
        udsCloudCoverageInput.cloudCoverageTargetInUse = false;
        udsCloudCoverageInput.verifiedPaintSampleAvailable = false;
        udsCloudCoverageInput.paintedCloudCoverageSample = 0.0f;
        udsCloudCoverageInput.paintedCoverageAffectsGlobalValues =
            SolumUdsCloudCoverageValues.DEFAULT_PAINTED_COVERAGE_AFFECTS_GLOBAL_VALUES;
    }

    private boolean exactCloudCoverageActive() {
        return celestialControls.cloudsEnabled
            && celestialControls.analyticClouds
            && celestialControls.udsExactCloudValues
            && SolumUdsCloudCoverageValues.CONTRACT_STATUS.equals(
                udsCloudCoverageOutput.formulaStatus);
    }

    private boolean selectedSkyAtmosphereActive() {
        return celestialOnlyMode
            && "SKY_ATMOSPHERE".equals(state.effective.atmosphereRequested);
    }

    private void populateUdsCloudOpticalInputs() {
        udsCloudOpticalInput.cachedSunVectorZ =
            (float)udsSunTrajectoryOutput.ueCachedSunVector[2];
        udsCloudOpticalInput.localCloudCoverage = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localCloudCoverage : 0.0f;
        udsCloudOpticalInput.localOvercast01 = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localOvercast01 : 0.0f;
        udsCloudOpticalInput.fog = SolumUdsCloudOpticalValues.DEFAULT_FOG;
        udsCloudOpticalInput.dustAmount =
            SolumUdsCloudOpticalValues.DEFAULT_DUST_AMOUNT;
        udsCloudOpticalInput.fogShadows =
            SolumUdsCloudOpticalValues.DEFAULT_FOG_SHADOWS;
        udsCloudOpticalInput.dustShadows =
            SolumUdsCloudOpticalValues.DEFAULT_DUST_SHADOWS;
        udsCloudOpticalInput.dimmingRangeLow =
            SolumUdsCloudOpticalValues.DEFAULT_DIMMING_RANGE_LOW;
        udsCloudOpticalInput.dimmingRangeHigh =
            SolumUdsCloudOpticalValues.DEFAULT_DIMMING_RANGE_HIGH;
        udsCloudOpticalInput.dimmingRangeExponent =
            SolumUdsCloudOpticalValues.DEFAULT_DIMMING_RANGE_EXPONENT;

        // Explicit renderer adapter: SOLUM keeps UDS's desktop Volumetric Clouds + Sky
        // Atmosphere semantics while Filament supplies a forward mobile renderer. The current
        // clean Cloud V3 path has no shared cloud-shadow map yet, so that source branch remains
        // false rather than pretending a projected shadow exists.
        udsCloudOpticalInput.dimDirectionalLightsWithCloudCoverage = false;
        udsCloudOpticalInput.useCloudShadows = false;
        udsCloudOpticalInput.forwardShading = true;
        udsCloudOpticalInput.adjustForPathTracer = false;
        udsCloudOpticalInput.mobileFeatureLevel = false;
        udsCloudOpticalInput.usingVolumetricClouds =
            celestialControls.cloudsEnabled && celestialControls.analyticClouds;
        udsCloudOpticalInput.usingSkyAtmosphere = selectedSkyAtmosphereActive();
        udsCloudOpticalInput.lightingBrightnessDay =
            SolumUdsCloudOpticalValues.DEFAULT_LIGHTING_BRIGHTNESS_DAY;
        udsCloudOpticalInput.lightingBrightnessDawnDusk =
            SolumUdsCloudOpticalValues.DEFAULT_LIGHTING_BRIGHTNESS_DAWN_DUSK;
        udsCloudOpticalInput.lightingBrightnessNight =
            SolumUdsCloudOpticalValues.DEFAULT_LIGHTING_BRIGHTNESS_NIGHT;
        udsCloudOpticalInput.eclipsePercent = 1.0f;
        udsCloudOpticalInput.directionalBalance =
            SolumUdsCloudOpticalValues.DEFAULT_DIRECTIONAL_BALANCE;
        udsCloudOpticalInput.overallIntensity =
            SolumUdsCloudOpticalValues.DEFAULT_OVERALL_INTENSITY;
        udsCloudOpticalInput.saturation = celestialControls.udsSaturation;
        udsCloudOpticalInput.contrast = SolumUdsCloudValues.DEFAULT_CONTRAST;
        for (int i = 0; i < udsCloudOpticalInput.volumetricCloudColor.length; i++) {
            udsCloudOpticalInput.volumetricCloudColor[i] = 1.0f;
        }
    }

    private boolean exactCloudOpticalActive() {
        return exactCloudCoverageActive()
            && SolumUdsCloudOpticalValues.CONTRACT_STATUS.equals(
                udsCloudOpticalOutput.formulaStatus);
    }

    private void populateUdsCloudTransportInputs(boolean moonTrajectoryValid) {
        udsCloudTransportInput.sourceExtinctionScale =
            celestialControls.udsCloudExtinctionScale;
        udsCloudTransportInput.volumetricCloudsScale =
            celestialControls.udsVolumetricCloudsScale;
        udsCloudTransportInput.cloudCoverageAfterPainting =
            udsCloudCoverageOutput.cloudCoverageAfterPainting;
        udsCloudTransportInput.cachedSunVectorZ =
            (float)udsSunTrajectoryOutput.ueCachedSunVector[2];
        udsCloudTransportInput.cachedMoonVectorZ = moonTrajectoryValid
            ? udsMoonTrajectoryOutput.ueCachedMoonVector[2] : 0.0f;
        udsCloudTransportInput.shadowSampleScale =
            SolumUdsCloudTransportValues.DEFAULT_SHADOW_SAMPLE_SCALE;
        udsCloudTransportInput.cinematicShadowSampleScale =
            SolumUdsCloudTransportValues.DEFAULT_CINEMATIC_SHADOW_SAMPLE_SCALE;
        udsCloudTransportInput.shadowTracingDistanceKm =
            SolumUdsCloudTransportValues.DEFAULT_SHADOW_TRACING_DISTANCE_KM;
        udsCloudTransportInput.materialQuality = celestialControls.cloudQuality;
        // SOLUM has no active UE cinematic scalability override in this runtime.
        udsCloudTransportInput.cinematicRuntime = false;
        udsCloudTransportInput.cinematicUseHigher = true;
    }

    private void populateUdsAtmosphereValueInputs(float cachedSunVectorZ) {
        udsAtmosphereValueInput.mieAnisotropyMultiplier =
            celestialControls.udsMieAnisotropyMultiplier;
        udsAtmosphereValueInput.mieScatteringScaleMultiplier =
            celestialControls.udsMieScatteringScaleMultiplier;
        udsAtmosphereValueInput.overcastLuminance =
            celestialControls.udsSkyAtmosphereOvercastLuminance;
        udsAtmosphereValueInput.sunsetAbsorptionIntensity =
            celestialControls.udsSunsetAbsorptionIntensity;
        udsAtmosphereValueInput.twilightAbsorptionIntensity =
            celestialControls.udsTwilightAbsorptionIntensity;
        udsAtmosphereValueInput.saturation = celestialControls.udsSaturation;
        udsAtmosphereValueInput.nightBrightness =
            celestialControls.udsNightBrightness;
        udsAtmosphereValueInput.skyLightIntensity =
            celestialControls.udsSkyLightIntensity;
        udsAtmosphereValueInput.localCloudCoverage =
            exactCloudCoverageActive() ? udsCloudCoverageOutput.localCloudCoverage : 0.0f;
        udsAtmosphereValueInput.localOvercast01 =
            exactCloudCoverageActive() ? udsCloudCoverageOutput.localOvercast01 : 0.0f;
        udsAtmosphereValueInput.eclipsePercent = 1.0f;
        udsAtmosphereValueInput.fog = SolumUdsAtmosphereValues.DEFAULT_FOG;
        udsAtmosphereValueInput.cachedSunVectorZ = cachedSunVectorZ;
        udsAtmosphereValueInput.usingVolumetricClouds =
            celestialControls.cloudsEnabled && celestialControls.analyticClouds;
    }

    private void populateUdsStarValueInputs() {
        udsStarValueInput.intensity = celestialControls.udsStarIntensity;
        udsStarValueInput.daytimeIntensity =
            celestialControls.udsStarDaytimeIntensity;
        udsStarValueInput.tiling = celestialControls.udsStarTiling;
        udsStarValueInput.speed = celestialControls.udsStarSpeed;
        udsStarValueInput.phase = celestialControls.udsStarPhase;
        udsStarValueInput.twinkleAmount =
            celestialControls.udsStarTwinkleAmount;
        udsStarValueInput.twinkleSpeed =
            celestialControls.udsStarTwinkleSpeed;
        copy3(celestialControls.udsStarColor, udsStarValueInput.color);
        udsStarValueInput.sunYawDegrees = celestialControls.udsSunYawDegrees;
        // SOLUM's device-domain sky has no separately rotated sky actor.
        udsStarValueInput.actorYawDegrees = 0.0f;
        udsStarValueInput.northYawDegrees = 0.0f;
        // The exact real-Sun and real-Stars astronomy branches remain unavailable.
        udsStarValueInput.simulateRealSun = false;
        udsStarValueInput.simulateRealStars =
            celestialControls.udsSimulateRealStars;
        udsStarValueInput.cachedNightFilter =
            udsAtmosphereValueOutput.nightFilter;
    }

    private void populateUdsAuroraValueInputs() {
        udsAuroraValueInput.enabled = celestialControls.udsAuroraEnabled;
        udsAuroraValueInput.intensity = celestialControls.udsAuroraIntensity;
        udsAuroraValueInput.daytimeIntensity =
            celestialControls.udsAuroraDaytimeIntensity;
        udsAuroraValueInput.textureScale =
            celestialControls.udsAuroraTextureScale;
        udsAuroraValueInput.speed = celestialControls.udsAuroraSpeed;
        udsAuroraValueInput.shapeChangeSpeed =
            celestialControls.udsAuroraShapeChangeSpeed;
        udsAuroraValueInput.phase = celestialControls.udsAuroraPhase;
        udsAuroraValueInput.lineExponent =
            celestialControls.udsAuroraLineExponent;
        udsAuroraValueInput.maskExponent =
            celestialControls.udsAuroraMaskExponent;
        udsAuroraValueInput.maxSamples = celestialControls.udsAuroraMaxSamples;
        udsAuroraValueInput.sampleStepSize =
            celestialControls.udsAuroraSampleStepSize;
        udsAuroraValueInput.reflectionBrightness =
            celestialControls.udsAuroraReflectionBrightness;
        copy3(celestialControls.udsAuroraColor1, udsAuroraValueInput.color1);
        copy3(celestialControls.udsAuroraColor2, udsAuroraValueInput.color2);
        copy3(celestialControls.udsAuroraColor3, udsAuroraValueInput.color3);
        // Combined Night Brightness remains open. Local overcast is the same current-frame Common
        // Derivatives output consumed by Sun, Moon, Atmosphere and Cloud emissive.
        udsAuroraValueInput.localOvercast01 = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localOvercast01 : 0.0f;
        udsAuroraValueInput.combinedNightBrightness =
            celestialControls.udsNightBrightness;
        udsAuroraValueInput.cachedNightFilter =
            udsAtmosphereValueOutput.nightFilter;
    }

    private float exactSunDirectionalBalance() {
        return SolumUdsSunValues.CONTRACT_STATUS.equals(
            udsSunValueOutput.formulaStatus)
            ? udsSunValueOutput.scaledDirectionalBalance : 1.0f;
    }

    private static void setColor4(float[] out, float[] rgb) {
        out[0] = rgb[0]; out[1] = rgb[1]; out[2] = rgb[2]; out[3] = 1.0f;
    }

    private static void ueVectorToFilament(float[] ue, float[] filament) {
        filament[0] = ue[1];
        filament[1] = ue[2];
        filament[2] = -ue[0];
    }

    private static float maxRgb(float[] color) {
        return Math.max(color[0], Math.max(color[1], color[2]));
    }

    private static void updateSunDerivedState(SolumEnvironmentLightingState lighting) {
        float elevation = Math.max(-1.0f, Math.min(1.0f, lighting.sunVisualDirection[1]));
        lighting.sunElevation = elevation;
        lighting.sunElevationDegrees = (float)Math.toDegrees(Math.asin(elevation));
        float azimuth = (float)Math.toDegrees(Math.atan2(
            lighting.sunVisualDirection[0], -lighting.sunVisualDirection[2]));
        lighting.sunAzimuthDegrees = azimuth < 0.0f ? azimuth + 360.0f : azimuth;
        lighting.sunAboveHorizon = lighting.sunElevationDegrees > 0.0f;
    }

    private static void updateMoonDerivedState(SolumEnvironmentLightingState lighting) {
        float elevation = Math.max(-1.0f, Math.min(1.0f,
            lighting.moonVisualDirection[1]));
        lighting.moonElevation = elevation;
        lighting.moonElevationDegrees = (float)Math.toDegrees(Math.asin(elevation));
        float azimuth = (float)Math.toDegrees(Math.atan2(
            lighting.moonVisualDirection[0], -lighting.moonVisualDirection[2]));
        lighting.moonAzimuthDegrees = azimuth < 0.0f ? azimuth + 360.0f : azimuth;
        lighting.moonAboveHorizon = lighting.moonElevationDegrees > 0.0f;
    }

    private static String skySource(float sunElevation) {
        if (sunElevation > 0.28f) return "SOLUM_NATIVE_RAYLEIGH_MIE_DAY";
        if (sunElevation > 0.02f) return "SOLUM_NATIVE_RAYLEIGH_MIE_DAWN";
        if (sunElevation > -0.10f) return "SOLUM_NATIVE_RAYLEIGH_MIE_SUNSET";
        if (sunElevation > -0.32f) return "SOLUM_NATIVE_RAYLEIGH_MIE_TWILIGHT";
        return "SOLUM_NATIVE_RAYLEIGH_MIE_NIGHT";
    }

    private void updateAnalyticSkyState(float dt) {
        SolumAnalyticSkyState sky = state.analyticSky;
        SolumCelestialControlState controls = celestialControls;
        populateUdsStarValueInputs();
        SolumUdsStarValues.evaluate(udsStarValueInput, udsStarValueOutput);
        populateUdsAuroraValueInputs();
        SolumUdsAuroraValues.evaluate(udsAuroraValueInput, udsAuroraValueOutput);
        analyticElapsedSeconds = wrap(analyticElapsedSeconds + Math.max(0.0f, dt), 16384.0f);
        sky.elapsedSeconds = analyticElapsedSeconds;
        sky.analyticSky = controls.skyEnabled && controls.analyticSky;
        sky.analyticSun = controls.sunEnabled && controls.analyticSun;
        sky.analyticMoon = controls.moonEnabled && controls.analyticMoon;
        sky.analyticStars = controls.starsEnabled && controls.analyticStars
            && (!controls.udsExactStarValues || !controls.udsSimulateRealStars)
            && (controls.udsExactStarValues
                ? udsStarValueOutput.intensity > 0.0f
                : controls.starDensity > 0.001f);
        sky.analyticClouds = controls.cloudsEnabled && controls.analyticClouds;
        // UDS owns 2D Dynamic Clouds and Volumetric Clouds as separate Sky Mode derivatives.
        // The SOLUM premium path is explicitly volumetric; until the typed Sky Mode writer is
        // mapped, fail the 2D derivative closed instead of compositing a flat mask over volume.
        sky.using2dDynamicClouds = false;
        sky.usingVolumetricClouds = sky.analyticClouds;
        sky.cloudSkyModeStatus =
            "VOLUMETRIC_SELECTED_2D_MODE_DERIVATIVE_UNMAPPED_FAIL_CLOSED";
        sky.legacyCelestialFallback = controls.legacyCelestialFallback;
        sky.oldIbl = true;
        sky.p63DynamicIbl = false;
        copy3(state.lighting.sunVisualDirection, sky.sunDirection);
        copy3(state.lighting.moonVisualDirection, sky.moonDirection);
        copy3(state.lighting.moonXAxisFilament, sky.moonXAxis);
        copy3(state.lighting.moonPhaseVectorUe, sky.moonPhaseVector);
        SolumAnalyticSkyMaterial.moonToSunDirection(sky.moonDirection, controls.moonPhaseAngleDegrees,
            sky.moonToSunDirection);
        copy3(state.lighting.sunDiskColor, sky.sunTint);
        copy3(controls.moonTint, sky.moonTint);
        copy3(state.lighting.sunColor, sky.sunLightTint);
        copy3(state.lighting.moonColor, sky.moonLightTint);
        copy3(controls.udsExactStarValues
            ? udsStarValueOutput.color : controls.starTint, sky.starTint);
        copy3(controls.cloudTint, sky.cloudArtTint);
        copy3(controls.skyArtTint, sky.skyArtTint);
        copy3(udsAuroraValueOutput.color1, sky.udsAuroraColor1);
        copy3(udsAuroraValueOutput.color2, sky.udsAuroraColor2);
        copy3(udsAuroraValueOutput.color3, sky.udsAuroraColor3);
        float weatherHumidity = celestialOnlyMode && controls.weatherDrivesSky
            ? clamp(state.weather.humidity) : 0.0f;
        float weatherDust = celestialOnlyMode && controls.weatherDrivesSky
            ? clamp(state.weather.dust) : 0.0f;
        sky.turbidity = controls.turbidity + weatherHumidity * 1.35f + weatherDust * 3.0f;
        sky.rayleigh = controls.rayleigh;
        sky.mie = controls.mie * (1.0f + weatherHumidity * 0.32f + weatherDust * 0.80f);
        sky.mieG = controls.mieG;
        sky.ozone = controls.ozone;
        sky.horizonHaze = controls.horizonHaze;
        sky.nightFloor = controls.nightFloor;
        sky.sunsetSaturation = controls.sunsetSaturation;
        sky.sunsetContrast = controls.sunsetContrast;
        sky.horizonWarmth = controls.horizonWarmth;
        sky.udsAtmosphereControlValues = controls.udsAtmosphereControlValues
            && SolumUdsAtmosphereValues.CONTROL_CONTRACT_STATUS.equals(
                udsAtmosphereValueOutput.controlStatus);
        sky.atmosphereControlStatus = udsAtmosphereValueOutput.controlStatus;
        sky.atmosphereRuntimeStatus = udsAtmosphereValueOutput.runtimeStatus;
        sky.udsCurrentMieAnisotropy =
            udsAtmosphereValueOutput.currentMieAnisotropy;
        sky.udsCurrentMieScatteringScale =
            udsAtmosphereValueOutput.currentMieScatteringScale;
        sky.udsNormalizedMieScatteringScale =
            udsAtmosphereValueOutput.normalizedMieScatteringScale;
        sky.udsOvercastLuminanceBoost =
            udsAtmosphereValueOutput.overcastLuminanceBoost;
        sky.udsAtmosphereTwilightAlpha =
            udsAtmosphereValueOutput.twilightAlpha;
        sky.udsAtmosphereSunHeight =
            udsAtmosphereValueOutput.sunHeight;
        sky.udsAtmosphereNightFilter =
            udsAtmosphereValueOutput.nightFilter;
        sky.udsNightBrightness =
            udsAtmosphereValueOutput.nightBrightness;
        sky.udsNightFilteredNightBrightness =
            udsAtmosphereValueOutput.nightFilteredNightBrightness;
        sky.udsSkyLightIntensity =
            udsAtmosphereValueOutput.skyLightIntensity;
        sky.udsSkyLightIntensityScale =
            udsAtmosphereValueOutput.skyLightIntensityScale;
        sky.udsAtmosphereRayleighDesaturation =
            udsAtmosphereValueOutput.rayleighDesaturation;
        sky.udsAtmosphereAbsorptionIntensity =
            udsAtmosphereValueOutput.currentAbsorptionIntensity;
        copy3(udsAtmosphereValueOutput.currentRayleighScatteringColor,
            sky.udsAtmosphereRayleighColor);
        copy3(udsAtmosphereValueOutput.rayleighScatteringCoefficients,
            sky.udsAtmosphereRayleighCoefficients);
        copy3(udsAtmosphereValueOutput.mieScatteringCoefficients,
            sky.udsAtmosphereMieCoefficients);
        copy3(udsAtmosphereValueOutput.currentAbsorptionColor,
            sky.udsAtmosphereAbsorptionColor);
        // The exact UDS vectors above are optical coefficients, not complete scene-linear
        // display radiance. Share the resolved mobile daylight reference with the sky renderer
        // so sky and revision-driven diffuse indirect use one environment-energy owner.
        copy3(state.atmosphere.skyColor, sky.daylightZenithReference);
        copy3(state.atmosphere.horizonColor, sky.daylightHorizonReference);
        sky.udsDaylightRadianceScale =
            SolumAtmosphereDaylightRadianceAdapter.scale(sky);
        if (sky.udsAtmosphereControlValues) {
            // Kept for legacy diagnostics only. The exact branch now receives decoded component
            // coefficient vectors directly; Filament integration remains an explicit
            // approximation because it has no UE SkyAtmosphere view-luminance/LUT path.
            sky.mie = sky.udsNormalizedMieScatteringScale;
            sky.mieG = sky.udsCurrentMieAnisotropy;
        }
        sky.udsExactSunValues = controls.udsExactSunTrajectory
            && SolumUdsSunTrajectory.CONTRACT_STATUS.equals(state.lighting.sunTrajectoryStatus)
            && SolumUdsSunValues.CONTRACT_STATUS.equals(udsSunValueOutput.formulaStatus);
        sky.sunValuesStatus = state.lighting.sunValuesStatus;
        sky.sunDiscLuminanceNits = controls.sunDiscLuminanceNits;
        sky.sunEmissiveGain = controls.sunEmissive;
        sky.sunAngularDiameterDegrees = controls.sunAngularSizeDegrees;
        sky.sunRadiusRadians = state.lighting.sunRadiusRadians;
        sky.sunHaloSize = controls.sunHaloSize;
        sky.sunHaloFalloff = controls.sunHaloFalloff;
        sky.sunBloomContribution = controls.sunBloomContribution;
        sky.sunExposureWeight = controls.sunExposureWeight;
        sky.sunLimbDarkening = state.lighting.sunSoftness;
        sky.sunHighlightIntensity = state.lighting.sunHighlightIntensity;
        sky.sunHighlightRadius = state.lighting.sunHighlightRadius;
        sky.shineIntensity = state.lighting.shineIntensity;
        sky.sunDiscVisibility = controls.sunDiscVisibility;
        sky.udsExactMoonValues = controls.udsExactMoonTrajectory
            && SolumUdsMoonTrajectory.CONTRACT_STATUS.equals(
                state.lighting.moonTrajectoryStatus)
            && SolumUdsMoonValues.CONTRACT_STATUS.equals(
                udsMoonValueOutput.formulaStatus);
        sky.moonValuesStatus = state.lighting.moonValuesStatus;
        sky.moonPhaseAngleDegrees = controls.moonPhaseAngleDegrees;
        sky.moonVisualLuminanceNits = controls.moonVisualLuminanceNits;
        sky.moonEarthshine = controls.moonEarthshine;
        sky.moonNormalStrength = controls.moonNormalStrength;
        sky.moonHalo = controls.moonGlowEnabled ? controls.moonGlow : 0.0f;
        sky.moonGlowScale = controls.udsMoonGlowScale;
        sky.moonAngularDiameterDegrees = controls.moonAngularSizeDegrees;
        sky.moonScaleRadiansUds = state.lighting.moonScaleRadiansUds;
        sky.moonMaterialIntensity = state.lighting.moonMaterialIntensity;
        sky.moonTerminatorSharpness = controls.udsMoonPhaseContrast;
        sky.moonDarkSideBrightness = controls.udsRenderMoonPhases
            ? controls.udsMoonDarkSideBrightness : 1.0f;
        sky.udsExactStarValues = controls.udsExactStarValues
            && SolumUdsStarValues.CONTROL_CONTRACT_STATUS.equals(
                udsStarValueOutput.controlStatus)
            && !controls.udsSimulateRealStars;
        sky.starControlStatus = udsStarValueOutput.controlStatus;
        sky.starRuntimeStatus = udsStarValueOutput.runtimeStatus;
        sky.udsStarIntensity = udsStarValueOutput.intensity;
        sky.udsStarDaytimeIntensity = udsStarValueOutput.daytimeIntensity;
        sky.udsStarTiling = udsStarValueOutput.tiling;
        sky.udsStarSpeed = udsStarValueOutput.speed;
        sky.udsStarPhase = udsStarValueOutput.phase;
        sky.udsStarTwinkleAmount = udsStarValueOutput.twinkleAmount;
        sky.udsStarTwinkleSpeed = udsStarValueOutput.twinkleSpeed;
        sky.udsStarSunAngleTurns = udsStarValueOutput.sunAngleTurns;
        sky.udsStarCachedNightFilter =
            udsStarValueOutput.cachedNightFilter;
        sky.starDensity = sky.udsExactStarValues ? 1.0f : controls.starDensity;
        sky.starBrightness = sky.udsExactStarValues
            ? udsStarValueOutput.defaultNightIntensity : controls.starBrightness;
        sky.starLimitingMagnitude = sky.udsExactStarValues
            ? 0.0f : controls.starLimitingMagnitude;
        sky.starSize = controls.starSize;
        sky.starTwinkle = sky.udsExactStarValues
            ? udsStarValueOutput.twinkleAmount : controls.starTwinkleAmount;
        sky.milkyWayIntensity = sky.udsExactStarValues
            ? 0.0f : controls.milkyWayIntensity;
        sky.milkyWaySaturation = controls.milkyWaySaturation;
        // The old TimeOfDay/2400*360 term was not present in the verified default UDS UV graph.
        sky.siderealRotationDegrees = sky.udsExactStarValues
            ? udsStarValueOutput.sunAngleTurns * 360.0f
            : controls.siderealRotationDegrees;
        sky.udsExactCloudValues = controls.udsExactCloudValues
            && SolumUdsCloudValues.CONTRACT_STATUS.equals(
                udsCloudValueOutput.formulaStatus);
        sky.cloudValuesStatus = udsCloudValueOutput.formulaStatus;
        sky.cloudCoverage = sky.udsExactCloudValues
            ? udsCloudValueOutput.coverage * 0.1f : controls.cloudCoverage;
        sky.cloudDensity = sky.udsExactCloudValues ? 1.0f : controls.cloudDensity;
        sky.orreryCloudDensity = controls.cloudDensity;
        sky.cloudSoftness = sky.udsExactCloudValues ? 0.0f : controls.cloudSoftness;
        sky.cloudHeightKm = sky.udsExactCloudValues
            ? udsCloudValueOutput.bottomAltitudeKm : controls.cloudHeightKm;
        sky.cloudThicknessKm = sky.udsExactCloudValues
            ? udsCloudLayerOutput.totalLayerHeightKm : controls.cloudThicknessKm;
        sky.cloudErosion = sky.udsExactCloudValues
            ? udsCloudValueOutput.erosionIntensity : controls.cloudErosion;
        sky.cloudWindSpeed = sky.udsExactCloudValues
            ? udsCloudValueOutput.cloudSpeed : controls.cloudSpeed;
        sky.cloudEvolution = sky.udsExactCloudValues
            ? udsCloudValueOutput.formationChangeSpeed : controls.cloudEvolution;
        sky.cloudSilverLining = sky.udsExactCloudValues
            ? udsCloudValueOutput.multiscatteringPhase1 : controls.cloudSilverLining;
        sky.cloudBrightness = sky.udsExactCloudValues
            ? 1.0f : controls.cloudBrightness;
        sky.cloudQuality = controls.cloudQuality;
        sky.cloudTypeIndex = sky.udsExactCloudValues ? 0.0f
            : ("Stratocumulus".equals(controls.cloudType) ? 1.0f
                : ("Cirrus".equals(controls.cloudType) ? 2.0f
                    : ("Storm".equals(controls.cloudType) ? 3.0f : 0.0f)));
        sky.cloudWindDirectionRadians = (float)Math.toRadians(
            sky.udsExactCloudValues ? udsCloudValueOutput.cloudDirectionDegrees
                : controls.cloudWindDirectionDegrees);
        sky.cloudShadowStrength = controls.cloudShadowStrength;
        sky.lightShaftStrength = controls.lightShaftsEnabled ? controls.lightShaftStrength : 0.0f;
        sky.udsCloudCoverage = udsCloudValueOutput.coverage;
        sky.udsCloudTwoLayers = controls.udsCloudTwoLayers;
        sky.udsCloudFirstLayerHeightKm = udsCloudLayerOutput.firstLayerHeightKm;
        sky.udsCloudTotalLayerHeightKm = udsCloudLayerOutput.totalLayerHeightKm;
        sky.udsCloudDistanceBetweenLayersKm =
            udsCloudLayerOutput.distanceBetweenLayersKm;
        sky.udsCloudLayerScale = udsCloudLayerOutput.layerScale;
        sky.udsCloudLayer2ScaleX = udsCloudLayerOutput.layer2CloudScaleX;
        sky.udsCloudLayer2ScaleY = udsCloudLayerOutput.layer2CloudScaleY;
        sky.udsCloudLayer2CoverageScale =
            udsCloudLayerOutput.layer2CoverageScale;
        sky.udsCloudLayer2Coverage03 = udsCloudLayerOutput.layer2Coverage03;
        sky.udsCloudLayer2Density = udsCloudLayerOutput.layer2Density;
        sky.udsCloudLayer2MipOffset = udsCloudLayerOutput.layer2MipOffset;
        sky.udsCloudLayer2ExtinctionScale =
            udsCloudLayerOutput.layer2ExtinctionScale;
        sky.udsCloudLayer2ViewSampleScaleMultiplier =
            udsCloudLayerOutput.viewSampleScaleMultiplier;
        sky.cloudLayer2FormulaStatus = udsCloudLayerOutput.formulaStatus;
        sky.cloudLayer2PaintStatus = udsCloudLayerOutput.paintStatus;
        sky.udsCloudInsideOutsideLayer =
            udsCloudViewSamplingOutput.insideOutsideCloudLayer;
        sky.udsCloudCurrentViewSampleScale =
            udsCloudViewSamplingOutput.currentViewSampleScale;
        sky.udsCloudRequestedViewSampleCountMax =
            udsCloudViewSamplingOutput.requestedViewSampleCountMax;
        sky.udsCloudCloseViewSampleRatio =
            celestialControls.udsCloudCloseViewSampleRatio;
        sky.udsCloudDistanceToSampleMaxCountKm =
            udsCloudViewSamplingOutput.distanceToSampleMaxCountKm;
        sky.udsVolumetricCloudRenderingMode =
            udsCloudViewSamplingOutput.volumetricRenderingMode;
        sky.udsVolumetricCloudRenderingModeLabel =
            udsCloudViewSamplingOutput.volumetricRenderingModeLabel;
        sky.cloudRenderingModeAdapterStatus =
            udsCloudViewSamplingOutput.renderingModeAdapterStatus;
        sky.udsCloudCurrentMaxTraceDistanceKm =
            udsCloudViewSamplingOutput.currentMaxTraceDistanceKm;
        sky.udsCloudMobileSampleCountCap =
            udsCloudViewSamplingOutput.mobileSampleCountCap;
        sky.cloudViewSamplingFormulaStatus =
            udsCloudViewSamplingOutput.formulaStatus;
        sky.udsCloudGlobalCoverage03 = udsCloudCoverageOutput.globalCoverage03;
        sky.udsCloudCoverageAfterPainting =
            udsCloudCoverageOutput.cloudCoverageAfterPainting;
        sky.udsCloudCameraNormalizedHeight =
            udsCloudCoverageOutput.cameraCloudLayerNormalizedHeight;
        sky.udsCloudCoverageHeightMultiplier = udsCloudCoverageOutput.heightMultiplier;
        sky.udsCloudLocalCoverage = udsCloudCoverageOutput.localCloudCoverage;
        sky.udsCloudGlobalOvercast01 = udsCloudCoverageOutput.globalOvercast01;
        sky.udsCloudLocalOvercast01 = udsCloudCoverageOutput.localOvercast01;
        sky.cloudCoverageWriterStatus = udsCloudCoverageOutput.formulaStatus;
        sky.cloudPaintWriterStatus = udsCloudCoverageOutput.paintStatus;
        sky.udsExactCloudOpticalValues = exactCloudOpticalActive();
        sky.cloudOpticalFormulaStatus = udsCloudOpticalOutput.formulaStatus;
        sky.cloudOpticalRendererModeStatus =
            udsCloudOpticalOutput.rendererModeStatus;
        sky.udsCloudFogAndDustShadow =
            udsCloudOpticalOutput.fogAndDustShadowValue;
        sky.udsCloudDirectionalLightDimming =
            udsCloudOpticalOutput.directionalLightDimming;
        sky.udsCloudDirectionalInscattering =
            udsCloudOpticalOutput.directionalInscatteringMultiplier;
        sky.udsCloudSceneLightingBrightness =
            udsCloudOpticalOutput.currentSceneLightingBrightnessScale;
        sky.udsCloudScaledDirectionalBalance =
            udsCloudOpticalOutput.scaledDirectionalBalance;
        System.arraycopy(udsCloudOpticalOutput.albedo, 0,
            sky.udsCloudAlbedo, 0, sky.udsCloudAlbedo.length);
        sky.udsCloudCurrentDensity = udsCloudValueOutput.currentDensity;
        sky.udsCloudBaseFormationScaleKm =
            udsCloudValueOutput.baseFormationScaleKm;
        sky.udsCloudHighSubnoiseScaleXKm =
            udsCloudValueOutput.highSubnoiseScaleKm[0];
        sky.udsCloudHighSubnoiseScaleYKm =
            udsCloudValueOutput.highSubnoiseScaleKm[1];
        sky.udsCloudHighSubnoiseScaleZKm =
            udsCloudValueOutput.highSubnoiseScaleKm[2];
        sky.udsCloudPositionXKm = udsCloudValueOutput.cloudsPositionXKm;
        sky.udsCloudPositionYKm = udsCloudValueOutput.cloudsPositionYKm;
        sky.udsCloudPositionZKm = udsCloudValueOutput.cloudsPositionZKm;
        sky.udsCloudsBTime = udsCloudValueOutput.cloudsBTime;
        sky.udsCloudNoiseVerticalMovement =
            udsCloudValueOutput.noiseVerticalMovement;
        sky.udsCloudFormationZShift = udsCloudValueOutput.formationZShift;
        sky.udsCloudErosionIntensity = udsCloudValueOutput.erosionIntensity;
        sky.udsCloudExtinctionScale = udsCloudValueOutput.extinctionScale;
        sky.udsCloudSourceExtinctionScale =
            udsCloudTransportOutput.sourceExtinctionScale;
        sky.udsCloudTransportExtinctionPerMeter =
            udsCloudTransportOutput.extinctionScalePerMeter;
        sky.udsCloudShadowSampleScale =
            udsCloudTransportOutput.shadowSampleScale;
        sky.udsCloudShadowSampleCount =
            udsCloudTransportOutput.shadowSampleCount;
        sky.udsCloudShadowTracingDistanceKm =
            udsCloudTransportOutput.shadowTracingDistanceKm;
        sky.udsCloudStopTracingTransmittance =
            udsCloudTransportOutput.stopTracingTransmittance;
        sky.cloudTransportFormulaStatus =
            udsCloudTransportOutput.formulaStatus;
        sky.udsCloudHighFrequencyNoise =
            udsCloudValueOutput.highFrequencyNoise;
        sky.udsCloudHighFrequencyDistortion =
            udsCloudValueOutput.highFrequencyDistortion;
        sky.udsCloudOvercastTurbulence =
            udsCloudValueOutput.overcastTurbulence;
        sky.udsCloudMacroScale = udsCloudValueOutput.macroScale;
        sky.udsCloudMacroVariation = udsCloudValueOutput.macroVariation;
        sky.udsCloudCurrentMacroVariation =
            udsCloudValueOutput.currentMacroVariation;
        sky.udsCloudMipLevel = udsCloudValueOutput.cloudsMipLevel;
        sky.udsCloudInnerEmitLimit = udsCloudValueOutput.innerEmitLimit;
        sky.udsCloudMultiscatteringPhase1 =
            udsCloudValueOutput.multiscatteringPhase1;
        sky.udsCloudMultiscatteringPhase2 =
            udsCloudValueOutput.multiscatteringPhase2;
        sky.udsCloudMultiscatteringLightIntensity =
            udsCloudValueOutput.multiscatteringLightIntensity;
        sky.udsCloudMultiscatteringLightOcclusion =
            udsCloudValueOutput.multiscatteringLightOcclusion;
        sky.udsCloudMultiscatteringEccentricity =
            udsCloudValueOutput.multiscatteringEccentricity;
        sky.udsCloudPhaseBlend = udsCloudValueOutput.phaseBlend;
        sky.sunLightLux = state.lighting.sunLux;
        sky.moonLightLux = state.lighting.moonLux;
        sky.weatherRain = state.precipitation.rain;
        sky.weatherSnow = state.precipitation.snow;
        sky.weatherDust = state.precipitation.dust;
        sky.lightningFlash = state.lightning.flash;
        sky.udsExactAuroraControls = controls.udsExactAuroraControls
            && SolumUdsAuroraValues.CONTROL_CONTRACT_STATUS.equals(
                udsAuroraValueOutput.controlStatus);
        sky.udsAuroraEnabled = udsAuroraValueOutput.enabled;
        sky.udsAuroraCurrentIntensity = udsAuroraValueOutput.currentIntensity;
        // Exact UDS day-cycle Volumetric Cloud Fog-base/absent-light writers.
        cloudFogLightingInput.sunVectorZ =
            (float)udsSunTrajectoryOutput.ueCachedSunVector[2];
        cloudFogLightingInput.moonVectorZ =
            (float)udsMoonTrajectoryOutput.ueCachedMoonVector[2];
        cloudFogLightingInput.sunLightIntensity =
            (float)udsSunValueInputs.sunLightIntensityLux;
        cloudFogLightingInput.moonLightIntensity =
            (float)udsMoonValueInputs.moonLightIntensity;
        cloudFogLightingInput.moonLitPercent = udsMoonValueOutput.moonLitPercent;
        cloudFogLightingInput.moonEffectiveIllumination01 =
            udsMoonValueOutput.moonEffectiveIllumination;
        cloudFogLightingInput.eclipsePercent = (float)udsSunValueInputs.eclipsePercent;
        cloudFogLightingInput.sunEnabled = celestialControls.sunEnabled
            && SolumUdsSunValues.CONTRACT_STATUS.equals(udsSunValueOutput.formulaStatus);
        cloudFogLightingInput.moonEnabled = celestialControls.moonEnabled
            && SolumUdsMoonValues.CONTRACT_STATUS.equals(udsMoonValueOutput.formulaStatus);
        cloudFogLightingInput.usingSpaceMode = false;
        cloudFogLightingInput.fadeDownHighSunLightIntensityBelowHorizon =
            udsSunValueInputs.fadeDownHighSunLightIntensityBelowHorizon;
        cloudFogLightingInput.directionalLightsAbsentBrightness =
            SolumUdsCloudFogLightingValues.DEFAULT_DIRECTIONAL_LIGHTS_ABSENT_BRIGHTNESS;
        copy3(udsSunValueInputs.sunLightColor, cloudFogLightingInput.sunLightColor);
        copy3(udsMoonValueInputs.moonLightColor, cloudFogLightingInput.moonLightColor);
        copy3(udsSunValueInputs.cachedSolarEclipseTint,
            cloudFogLightingInput.cachedSolarEclipseTint);
        SolumUdsCloudFogLightingValues.evaluate(
            cloudFogLightingInput, cloudFogLightingOutput);
        copy3(cloudFogLightingOutput.sunFogBaseColor,
            sky.cloudSunFogBaseColor);
        copy3(cloudFogLightingOutput.moonFogBaseColor,
            sky.cloudMoonFogBaseColor);
        sky.cloudSunTwilightBrightnessFalloff =
            cloudFogLightingOutput.sunTwilightBrightnessFalloff;
        sky.cloudMoonTwilightBrightnessFalloff =
            cloudFogLightingOutput.moonTwilightBrightnessFalloff;
        sky.cloudAbsentDirectionalLightsBrightness =
            cloudFogLightingOutput.cachedAbsentDirectionalLightsBrightness;
        sky.cloudFogLightingStatus = cloudFogLightingOutput.status;

        // Exact UDS day-cycle Volumetric Cloud Emissive colors.
        cloudEmissiveInput.sunVectorZ = udsCloudValueInput.cachedSunVectorZ;
        cloudEmissiveInput.sunHeight = state.lighting.sunHeight;
        cloudEmissiveInput.cachedNightFilter = sky.udsAtmosphereNightFilter;
        cloudEmissiveInput.nightFilteredNightBrightness =
            sky.udsNightFilteredNightBrightness;
        cloudEmissiveInput.saturation = celestialControls.udsSaturation;
        cloudEmissiveInput.contrast = udsCloudValueInput.contrast;
        cloudEmissiveInput.overcast01 = exactCloudCoverageActive()
            ? udsCloudCoverageOutput.localOvercast01 : 0.0f;
        copy3(cloudFogLightingOutput.sunFogBaseColor,
            cloudEmissiveInput.sunFogBaseColor);
        copy3(cloudFogLightingOutput.moonFogBaseColor,
            cloudEmissiveInput.moonFogBaseColor);
        cloudEmissiveInput.absentDirectionalLightsBrightness =
            cloudFogLightingOutput.cachedAbsentDirectionalLightsBrightness;
        cloudEmissiveInput.useAuroras = celestialControls.udsAuroraEnabled;
        cloudEmissiveInput.auroraIntensity = udsAuroraValueOutput.currentIntensity;
        cloudEmissiveInput.combinedNightBrightness = celestialControls.udsNightBrightness;
        System.arraycopy(sky.udsAuroraColor1, 0, cloudEmissiveInput.auroraColor1, 0, 3);
        System.arraycopy(sky.udsAuroraColor2, 0, cloudEmissiveInput.auroraColor2, 0, 3);
        System.arraycopy(sky.udsAuroraColor3, 0, cloudEmissiveInput.auroraColor3, 0, 3);
        SolumUdsCloudEmissiveColors.evaluate(cloudEmissiveInput, cloudEmissiveOutput);
        System.arraycopy(cloudEmissiveOutput.top, 0, sky.cloudEmissiveTop, 0, 3);
        System.arraycopy(cloudEmissiveOutput.bottom, 0, sky.cloudEmissiveBottom, 0, 3);
        sky.cloudEmissiveStatus = cloudEmissiveOutput.status;
        SolumDynamicDiffuseIrradiance.writeFrom(state, dynamicDiffuseIrradianceScratch);
        SolumUdsCloudLightComponentValues.evaluate(
            dynamicDiffuseIrradianceScratch, state.lighting.ambientIntensity,
            udsCloudLightComponentOutput);
        copy3(udsCloudLightComponentOutput.sunScatteredLuminanceScale,
            sky.cloudSunScatteredLuminanceScale);
        copy3(udsCloudLightComponentOutput.moonScatteredLuminanceScale,
            sky.cloudMoonScatteredLuminanceScale);
        copy3(udsCloudLightComponentOutput.distantSkyLight,
            sky.cloudDistantSkyLight);
        sky.cloudLightComponentStatus = udsCloudLightComponentOutput.status;
        copy3(sky.sunLightTint, udsCloudRadianceInput.sunColor);
        copy3(sky.moonLightTint, udsCloudRadianceInput.moonColor);
        copy3(sky.cloudSunScatteredLuminanceScale,
            udsCloudRadianceInput.sunScatteredScale);
        copy3(sky.cloudMoonScatteredLuminanceScale,
            udsCloudRadianceInput.moonScatteredScale);
        copy3(sky.cloudDistantSkyLight,
            udsCloudRadianceInput.ambientIrradiance);
        udsCloudRadianceInput.sunIntensity = sky.sunLightLux;
        udsCloudRadianceInput.moonIntensity = sky.moonLightLux;
        SolumUdsCloudRadianceValues.evaluate(
            udsCloudRadianceInput, udsCloudRadianceOutput);
        copy3(udsCloudRadianceOutput.sunIncidentRadiance,
            sky.cloudSunIncidentRadiance);
        copy3(udsCloudRadianceOutput.moonIncidentRadiance,
            sky.cloudMoonIncidentRadiance);
        copy3(udsCloudRadianceOutput.ambientIrradiance,
            sky.cloudAmbientIrradiance);
        sky.cloudRadianceContractStatus = udsCloudRadianceOutput.status;
        sky.udsAuroraCachedNightFilter =
            udsAuroraValueOutput.cachedNightFilter;
        sky.udsAuroraTextureScale = udsAuroraValueOutput.textureScale;
        sky.udsAuroraSpeed = udsAuroraValueOutput.speed;
        sky.udsAuroraShapeChangeSpeed =
            udsAuroraValueOutput.shapeChangeSpeed;
        sky.udsAuroraPhase = udsAuroraValueOutput.phase;
        sky.udsAuroraLineExponent = udsAuroraValueOutput.lineExponent;
        sky.udsAuroraMaskExponent = udsAuroraValueOutput.maskExponent;
        sky.udsAuroraMaxSamples = udsAuroraValueOutput.maxSamples;
        sky.udsAuroraSampleStepSize = udsAuroraValueOutput.sampleStepSize;
        sky.udsAuroraReflectionBrightness =
            udsAuroraValueOutput.reflectionBrightness;
        sky.auroraControlStatus = udsAuroraValueOutput.controlStatus;
        sky.auroraRuntimeStatus = udsAuroraValueOutput.runtimeStatus;
    }

    private static void copy3(float[] source, float[] target) {
        target[0] = source[0]; target[1] = source[1]; target[2] = source[2];
    }

    private static float wrap(float value, float range) {
        float result = value % range;
        return result < 0.0f ? result + range : result;
    }

    private static float normalizeDegrees(float value) {
        if (!Float.isFinite(value)) return SolumUdsCloudValues.DEFAULT_CLOUD_DIRECTION_DEGREES;
        return wrap(value, 360.0f);
    }

    private static float smoothstep(float edge0, float edge1, float value) {
        float alpha = Math.max(0.0f, Math.min(1.0f, (value - edge0) / (edge1 - edge0)));
        return alpha * alpha * (3.0f - 2.0f * alpha);
    }

    private static void normalizeDirection(float[] out, float x, float y, float z) {
        float length = (float)Math.sqrt(x*x+y*y+z*z); if (length < 0.0001f) length = 1.0f;
        out[0]=x/length;out[1]=y/length;out[2]=z/length;
    }

    private static float smoothStep(float a,float b,float value){float t=Math.max(0.0f,Math.min(1.0f,(value-a)/Math.max(0.0001f,b-a)));return t*t*(3.0f-2.0f*t);}
    private static float finiteUnit(float value, float fallback){return SolumCelestialControlState.finiteClamp(value,0.0f,1.0f,fallback);}
    private void applySurfaceOverrides(){if(!Float.isNaN(manualPuddle))state.surface.puddle=manualPuddle;if(!Float.isNaN(manualSnowCover)){state.surface.snowCover=manualSnowCover;state.surface.exposedSnow=manualSnowCover;}if(!Float.isNaN(manualIce))state.surface.ice=manualIce;state.surface.interiorSnow=0;}

    private float random(){return (rngState&0xffffffffL)/4294967296.0f;}private static int xorshift(int v){v^=v<<13;v^=v>>>17;v^=v<<5;return v;}private static float clamp(float v){return Math.max(0,Math.min(1,v));}private static float lerp(float a,float b,float t){return a+(b-a)*t;}private static float approach(float v,float target,float amount){return v<target?Math.min(target,v+amount):Math.max(target,v-amount);}
}
