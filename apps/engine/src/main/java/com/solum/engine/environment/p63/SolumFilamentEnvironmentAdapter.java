package com.solum.engine.environment.p63;

import android.opengl.Matrix;
import android.content.res.AssetManager;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.LightManager;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Renderer;
import com.google.android.filament.Skybox;
import com.google.android.filament.Texture;
import com.google.android.filament.TransformManager;
import com.google.android.filament.View;
import com.google.android.filament.gltfio.FilamentAsset;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.vfx.SolumVfxRuntime;
import com.solum.engine.vfx.SolumVfxSceneQuery;
import com.solum.engine.vfx.SolumFilamentVfxBackend;
import com.solum.engine.vfx.SolumVfxCompiledRecipe;
import com.solum.engine.vfx.SolumVfxEventChannel;
import com.solum.engine.vfx.SolumVfxHeroRequest;
import com.solum.engine.vfx.SolumVfxImpactEvent;
import com.solum.engine.vfx.SolumVfxSpaceBindings;
import com.solum.engine.vfx.SolumVfxSystem;
import com.solum.engine.vfx.SolumVfxWorldEffectSink;

import java.nio.ByteBuffer;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

public final class SolumFilamentEnvironmentAdapter {
    private static final float[][] CLOUD_POSITIONS = {{-13,11,-12},{-8,14,-17},{-3,12,-13},{3,15,-19},{9,13,-14},{14,16,-21},{-11,18,-27},{-5,16,-24},{1,19,-29},{7,17,-25},{12,20,-31},{-1,13,-21}};
    private static final float[][] RIPPLE_POSITIONS = {{-7,-1},{-5,4},{-2,1},{0,5},{2,-3},{7.5f,-3},{-8,6},{1,7}};
    private static final String[] CLOUD_NAMES = indexedNames("P63_CLOUD_", 12);
    private static final String[] LEGACY_STAR_NAMES = indexedNames("P63_STAR_GROUP_", 3);
    private static final String[] RAIN_NAMES = cellNames("P63_RAIN_CELL_");
    private static final String[] SNOW_NAMES = cellNames("P63_SNOW_CELL_");
    private static final String[] DUST_NAMES = cellNames("P63_DUST_CELL_");
    private static final String[] RIPPLE_NAMES = indexedNames("P63_RIPPLE_", 8);
    private static final int MOON_PHASE_STEPS = 65;
    private static final int STAR_GROUP_COUNT = 8;
    private static final int STAR_SIZE_LEVELS = 5;
    private static final String[] MOON_PHASE_NAMES = phaseNames();
    private static final String[][] STAR_VARIANT_NAMES = starVariantNames();
    private static final String[] LEGACY_CELESTIAL_NAMES = {
        "P63_SUN_HALO", "P63_SUN_HALO_OUTER", "P63_SUN_GLOW_INNER",
        "P63_SUN_DISK", "P63_MOON_HALO", "P63_MOON_GLOW_INNER",
        "P63_MOON_DISK", "P63_MOON_SHADOW"
    };
    public interface Host {
        void applyPreparedIbl(String slot, long revision, float intensity, float blend);
        boolean applyDynamicDiffuseIrradiance(
            long revision, float[] irradiance, float intensity);
        void applyCelestialOldIblScale(float scale);
        void applyEnvironmentSkyColor(float red, float green, float blue, float lightningFlash);
        void onEnvironmentAdapterStatus(String status);
    }

    private final SolumFilamentFrameViewer viewer;
    private final SolumEnvironmentController controller;
    private final SolumEnvironmentAudioSystem audio;
    private final Host host;
    private final SolumAnalyticSkyRenderer analyticSkyRenderer;
    private final SolumUdsSunLensFlareRenderer sunLensFlareRenderer;
    private final SolumCelestialVisibilityPass celestialVisibilityPass;
    private final SolumUdsLightShaftRenderer lightShaftRenderer;
    /**
     * Orrery light layer (C++ via SolumOrreryNative): the atmospheric transmittance that Unreal's SkyAtmosphere
     * applies to the UDS directional lights and that Filament lacks. Off = exact P63 light values.
     */
    public static volatile boolean orreryAtmosphereLight = false;
    private final float[] orreryIn = new float[SolumOrreryNative.INPUT_COUNT];
    private final float[] orreryOut = new float[SolumOrreryNative.OUTPUT_COUNT];
    private final float[] orrerySunColor = new float[3];
    private final float[] orreryMoonColor = new float[3];
    private boolean orreryLightValid;
    private String orreryLightStatus = "not_evaluated";
    private final SolumVfxRuntime vfxRuntime;
    private final Map<String, Integer> stageEntities = new LinkedHashMap<>();
    private final float[] transformScratch = new float[16];
    private final float[] billboardRightScratch = new float[3];
    private final float[] vfxCameraPositionScratch = new float[3];
    private final float[] vfxCameraForwardScratch = new float[3];
    private final float[] vfxCameraUpScratch = new float[3];
    private final float[] lastSkySunDirection = {Float.NaN, Float.NaN, Float.NaN};
    private final float[] lastSunLightDirection = {Float.NaN, Float.NaN, Float.NaN};
    private final float[] lastSunLightColor = {Float.NaN, Float.NaN, Float.NaN};
    private final float[] lastMoonLightDirection = {Float.NaN, Float.NaN, Float.NaN};
    private final float[] lastMoonLightColor = {Float.NaN, Float.NaN, Float.NaN};
    private final float[] lastLightningPosition = {Float.NaN, Float.NaN, Float.NaN};
    private float lastSunLightIntensity = Float.NaN;
    private float lastMoonLightIntensity = Float.NaN;
    private float lastLightningIntensity = Float.NaN;
    private float lastLightningFalloff = Float.NaN;
    private int lastSunShadowCaster = -1;
    private int lastMoonShadowCaster = -1;
    private int lastMoonLightChannelMask = -1;
    private long lightApplyFrames;
    private long lightPropertyWrites;
    private long lightPropertySkips;
    private int moonLightEntity;
    private int lightningLightEntity;
    private boolean moonLightInScene;
    private boolean lightningLightInScene;
    private boolean fogStateInitialized;
    private boolean lastFogEnabled;
    private float lastFogDensity = Float.NaN;
    private float lastFogDistance = Float.NaN;
    private float lastFogCutOffDistance = Float.NaN;
    private float lastFogMaximumOpacity = Float.NaN;
    private float lastFogHeight = Float.NaN;
    private float lastFogHeightFalloff = Float.NaN;
    private final float[] lastFogColor = {Float.NaN, Float.NaN, Float.NaN};
    private Texture celestialSkyTexture;
    private Skybox celestialSkybox;
    private long lastIblRevision = -1L;
    private long lastDynamicDiffuseRevision = -1L;
    private long lastDreamDiffuseFingerprint = Long.MIN_VALUE;
    private long dreamDiffuseOutputRevision;
    private long dreamProfileRevision;
    private SolumDynamicDiffuseIrradiance.DreamProfile dreamProfile =
        SolumDynamicDiffuseIrradiance.DreamProfile.DAY;
    private final float[] dynamicDiffuseOneBandScratch =
        new float[SolumDynamicDiffuseIrradiance.BANDS
            * SolumDynamicDiffuseIrradiance.BANDS * 3];
    private final float[] dynamicDiffuseIrradianceScratch =
        new float[SolumDynamicDiffuseIrradiance.DREAM_BANDS
            * SolumDynamicDiffuseIrradiance.DREAM_BANDS * 3];
    private final float[] dreamSunColorScratch = new float[3];
    private final float[] dreamAppliedParameterScratch =
        new float[SolumDynamicDiffuseIrradiance.DREAM_PARAMETER_COUNT];
    private final float[] lastDreamAppliedParameters =
        new float[SolumDynamicDiffuseIrradiance.DREAM_PARAMETER_COUNT];
    private long lastDreamAppliedParameterFingerprint = Long.MIN_VALUE;
    private long dreamAppliedParameterRevision;
    private boolean dreamDirectOwnerApplied;
    private boolean dreamFogOwnerApplied;
    private boolean dreamDiffuseOwnerApplied;
    private boolean dreamRealityEnabled;
    private float rainPhase;
    private float snowPhase;
    private float dustPhase;
    private float ripplePhase;
    private float materialClock;
    private float celestialAnimationTime;
    private String status = "created_not_bound";
    private String materialStatus = "not_applied";
    private boolean runtimeActive;
    private boolean stageBound;
    private int stageRenderableCount;
    private int testStageGeometryCount;
    private boolean horizonLandscapeBound;
    private boolean leanStageBound;
    private boolean projectMeadowStageBound;
    private boolean legacyFixtureStageBound;
    private String stageKind = "unbound";
    private boolean celestialSkyVisible;
    private String celestialSkyStatus = "not_created";
    private int activeMoonPhaseIndex = -1;
    private int activeStarSizeLevel = -1;
    private int activeStarVisibleGroups = -1;
    private SolumVfxSceneQuery vfxSceneQuery;
    private float pendingVfxDeltaSeconds;
    private long vfxPresentedFrameUpdates;
    private SolumVfxCompiledRecipe heroRecipe;
    private final SolumVfxEventChannel heroSharedEvents = new SolumVfxEventChannel(32);
    private final SolumVfxEventChannel.Record heroSharedEventScratch =
        new SolumVfxEventChannel.Record();
    private long heroSharedPublishedRevision = Long.MIN_VALUE;
    private String heroSharedChannelId = "none";
    private boolean heroEnabled;
    private long heroEventRevision;
    private String heroAttachmentId = "UNBOUND";
    private float heroOriginX;
    private float heroOriginY;
    private float heroOriginZ;
    private float heroDirectionX;
    private float heroDirectionY;
    private float heroDirectionZ = -1.0f;
    private SolumVfxSpaceBindings heroSpaceBindings;
    private SolumVfxImpactEvent heroImpact;

    public SolumFilamentEnvironmentAdapter(AssetManager assets, SolumFilamentFrameViewer viewer, SolumEnvironmentController controller,
                                            SolumEnvironmentAudioSystem audio, Host host) {
        if (assets == null || viewer == null || controller == null) throw new IllegalArgumentException("filament_adapter_dependencies_missing");
        this.viewer = viewer; this.controller = controller; this.audio = audio; this.host = host;
        createLights();
        analyticSkyRenderer = new SolumAnalyticSkyRenderer(assets, viewer.getEngine(), viewer.getScene());
        sunLensFlareRenderer = new SolumUdsSunLensFlareRenderer(
            assets, viewer.getEngine(), viewer.getCamera());
        celestialVisibilityPass = new SolumCelestialVisibilityPass(
            assets, viewer.getEngine());
        lightShaftRenderer = new SolumUdsLightShaftRenderer(
            assets, viewer.getEngine(), viewer.getScene());
        vfxRuntime = new SolumVfxRuntime(
            controller.getPackage().getVfxContract(), controller.getState().vfx);
        vfxRuntime.setBackend(new SolumFilamentVfxBackend(
            assets, viewer.getEngine(), viewer.getScene()));
    }

    public void bindStage(FilamentAsset asset) {
        stageEntities.clear(); stageBound = false; stageRenderableCount = 0; testStageGeometryCount = 0;
        horizonLandscapeBound = false; leanStageBound = false;
        projectMeadowStageBound = false; legacyFixtureStageBound = false;
        stageKind = "unbound";
        if (asset == null) {
            celestialVisibilityPass.bindBlockerEntities(null, false);
            status = "stage_asset_missing_lights_fog_only";
            notifyStatus();
            return;
        }
        int[] renderableEntities = asset.getRenderableEntities();
        int p63Count = 0;
        for (int entity : renderableEntities) {
            stageRenderableCount++;
            String name = asset.getName(entity);
            if (name != null && !name.isEmpty()) {
                stageEntities.put(name, entity);
                if (name.startsWith("P63_")) p63Count++;
                if (isTestStageGeometry(name)) testStageGeometryCount++;
            }
        }
        boolean legacyCelestialStage = stageEntities.containsKey("P63_CELESTIAL_STAGE_ROOT")
            && stageEntities.containsKey("P63_SUN_DISK")
            && stageEntities.containsKey("P63_MOON_PHASE_00") && stageEntities.containsKey("P63_STAGE_GROUND");
        leanStageBound = stageRenderableCount == 17 && testStageGeometryCount == 17
            && stageEntities.containsKey("P63_HORIZON_LANDSCAPE")
            && stageEntities.containsKey("P63_STAGE_GROUND")
            && stageEntities.containsKey("P63_REFLECTION_PAD")
            && stageEntities.containsKey("P63_MATTE_SPHERE")
            && stageEntities.containsKey("P63_ROUGH_METAL")
            && stageEntities.containsKey("P63_POLISHED_METAL")
            && stageEntities.containsKey("P63_GLASS")
            && stageEntities.containsKey("P63_ROOF")
            && stageEntities.containsKey("P63_TREE_CROWN_TOP");
        // The original project GLB had exactly two renderable nodes. The canonical verified
        // Meadow asset now keeps those two required roots and adds accepted character/gameplay
        // renderables (weapons, obstacles, deer, vehicle and water). Exact asset identity is
        // already enforced by SolumSceneRuntimeCore before bindStage(), so an obsolete exact
        // renderable count must not reclassify the fully visible canonical stage as unbound.
        projectMeadowStageBound = stageRenderableCount >= 2
            && stageEntities.containsKey("SOLUM_Meadow_Landscape")
            && stageEntities.containsKey("SOLUM_QUINN_SKINNED");
        boolean celestialStage =
            legacyCelestialStage || leanStageBound || projectMeadowStageBound;
        legacyFixtureStageBound = legacyCelestialStage || p63Count >= 40;
        stageBound = celestialStage || p63Count >= 40;
        horizonLandscapeBound = stageEntities.containsKey("P63_HORIZON_LANDSCAPE")
            || projectMeadowStageBound;
        stageKind = projectMeadowStageBound ? "PROJECT_MEADOW_EXACT"
            : leanStageBound ? "R1_LEAN_17"
            : (legacyCelestialStage ? "LEGACY_FULL_CELESTIAL_FIXTURES"
                : (stageBound ? "LEGACY_P63_FIXTURES" : "UNRECOGNIZED"));
        celestialVisibilityPass.bindBlockerEntities(
            renderableEntities, leanStageBound || projectMeadowStageBound);
        activeMoonPhaseIndex = -1;
        activeStarSizeLevel = -1; activeStarVisibleGroups = -1;
        if (celestialStage) {
            for (String name : MOON_PHASE_NAMES) setLayerVisible(name, false);
            for (String[] sizeNames : STAR_VARIANT_NAMES) for (String name : sizeNames) setLayerVisible(name, false);
        }
        status = stageBound ? "bound_p63_filament_stage_entities=" + p63Count
            + " test_geometry=" + testStageGeometryCount + " horizon=" + horizonLandscapeBound
            + " renderables=" + stageRenderableCount + " stageKind=" + stageKind
            : "asset_bound_without_p63_stage_entities=" + p63Count;
        SolumEnvironmentState state = controller.getState();
        state.stageStatus = status; state.adapterStatus = "filament_adapter_live";
        state.setFeatureStatus("world_space_rain", runtimeVfxFeatureStatus("Rain"));
        state.setFeatureStatus("world_space_snow", runtimeVfxFeatureStatus("Snow"));
        state.setFeatureStatus("sand_dust_world_space", runtimeVfxFeatureStatus("Dust"));
        state.setFeatureStatus("puddle_ripple_vfx", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("lightning_bolt_vfx", EnvironmentFeatureStatus.UNSUPPORTED);
        notifyStatus();
    }

    private EnvironmentFeatureStatus runtimeVfxFeatureStatus(String systemId) {
        com.solum.engine.vfx.SolumVfxContract.SystemDefinition definition =
            controller.getPackage().getVfxContract().findParticleSystem(systemId);
        return definition != null && definition.isDispatchable()
            ? EnvironmentFeatureStatus.PROTOTYPE
            : EnvironmentFeatureStatus.UNSUPPORTED;
    }

    public SolumEnvironmentState update(float deltaSeconds) {
        if (!runtimeActive) {
            SolumEnvironmentState state = controller.getState();
            state.adapterStatus = status + " material=" + materialStatus;
            return state;
        }
        float dt = Math.max(0.0f, Math.min(0.1f, deltaSeconds));
        SolumEnvironmentState state = controller.update(dt);
        SolumDynamicDiffuseIrradiance.DreamProfile selectedDreamProfile =
            SolumDynamicDiffuseIrradiance.selectDreamProfile(state);
        if (selectedDreamProfile != dreamProfile) {
            dreamProfile = selectedDreamProfile;
            dreamProfileRevision++;
            lastDynamicDiffuseRevision = -1L;
            invalidateLightCache();
            fogStateInitialized = false;
            resetDreamOwnerProof();
        }
        pendingVfxDeltaSeconds = Math.min(0.1f, pendingVfxDeltaSeconds + dt);
        evaluateOrreryLight(state);
        applyLights(state);
        boolean canonicalFixtureRequested =
            SolumEffectiveEnvironmentState.CANONICAL_FIXTURE.equals(
                state.effective.fixtureRequested);
        // Color Mode=Sky Atmosphere and its UDS Height Fog remain the owners through the full
        // day cycle. `fixtureActual` becomes CUSTOM_OR_PARTIAL as soon as time leaves the saved
        // 09:36 comparison instant; using that receipt as an enable gate disabled otherwise
        // unchanged source-backed fog for the rest of the cycle.
        boolean udsHeightFogOwner = controller.isCelestialOnlyMode()
            && state.analyticSky.udsAtmosphereControlValues
            && "HEIGHT_FOG".equals(state.effective.fogRequested);
        if (!controller.isCelestialOnlyMode() || udsHeightFogOwner) applyFog(state);
        else disableFog();
        if (host != null) {
            SolumCelestialControlState controls = controller.getCelestialControls();
            if (!controller.isCelestialOnlyMode()) {
                lastIblRevision = state.lighting.iblRevision;
                host.applyPreparedIbl(state.lighting.iblSlot, lastIblRevision, state.lighting.ambientIntensity, state.lighting.iblBlend);
            } else {
                // Full Handoff runtime-elimination rule: exactly one IBL owner writes in a frame.
                // The prepared slot and the source-backed legacy multiplier previously ran in
                // sequence when p63IblEnabled was true, so the second write silently won.
                boolean dynamicDiffuseRequested =
                    state.analyticSky.udsAtmosphereControlValues
                    && (canonicalFixtureRequested || controls.p63IblEnabled);
                if (dynamicDiffuseRequested) {
                    lastIblRevision = state.lighting.iblRevision;
                    host.applyPreparedIbl(state.lighting.iblSlot, lastIblRevision,
                        state.lighting.ambientIntensity, state.lighting.iblBlend);
                    float[] irradiance;
                    long appliedRevision;
                    if (dreamRealityEnabled) {
                        SolumDynamicDiffuseIrradiance.writeDreamRealityFrom(
                            state, dreamProfile, dynamicDiffuseIrradianceScratch);
                        irradiance = dynamicDiffuseIrradianceScratch;
                        long fingerprint = SolumDynamicDiffuseIrradiance
                            .quantizedFingerprint(irradiance);
                        if (fingerprint != lastDreamDiffuseFingerprint) {
                            lastDreamDiffuseFingerprint = fingerprint;
                            dreamDiffuseOutputRevision++;
                        }
                        // OFF retains the accepted revision*2 identity. ON has a distinct mode
                        // bit plus a monotonic output revision so a changed sky/horizon split can
                        // never be hidden by an unchanged one-band average.
                        appliedRevision = state.effective.indirectLightRevision * 2L + 1L
                            + dreamDiffuseOutputRevision * 1_000_003L;
                    } else {
                        SolumDynamicDiffuseIrradiance.writeFrom(
                            state, dynamicDiffuseOneBandScratch);
                        irradiance = dynamicDiffuseOneBandScratch;
                        appliedRevision = state.effective.indirectLightRevision * 2L;
                    }
                    boolean applied = host.applyDynamicDiffuseIrradiance(
                        appliedRevision,
                        irradiance,
                        state.lighting.ambientIntensity);
                    dreamDiffuseOwnerApplied = applied;
                    state.effective.diffuseIndirectActual = applied
                        ? dreamRealityEnabled
                            ? "SOURCE_SEMANTIC_SOLUM_PRESENCE_ADAPTER_2_BAND_REVISION_DRIVEN"
                            : "SOURCE_SEMANTIC_MOBILE_ADAPTER_REVISION_DRIVEN"
                        : "PREPARED_STATIC_IBL_FALLBACK";
                    state.effective.fallbackReason = applied
                        ? "NONE" : "DYNAMIC_DIFFUSE_PUBLIC_API_APPLY_FAILED_OR_REFLECTIONS_MISSING";
                    state.analyticSky.oldIbl = !applied;
                    state.analyticSky.p63DynamicIbl = applied;
                    if (applied
                            && appliedRevision
                                != lastDynamicDiffuseRevision) {
                        lastDynamicDiffuseRevision = appliedRevision;
                        state.effective.indirectLightUpdateCount++;
                        state.setFeatureStatus("dynamic_diffuse_ibl",
                            EnvironmentFeatureStatus.FUNCTIONAL);
                        state.setFeatureStatus("dynamic_ibl",
                            EnvironmentFeatureStatus.PROTOTYPE);
                        state.setFeatureStatus("sky_weather_pbr_reflections",
                            EnvironmentFeatureStatus.PROTOTYPE);
                    }
                    state.analyticSky.iblConsistency = applied
                        ? "DYNAMIC_DIFFUSE_FULL_TIME_CYCLE_PLUS_PREPARED_"
                            + state.lighting.iblSlot.toUpperCase(Locale.US)
                            + "_SPECULAR_SINGLE_OWNER"
                        : "STATIC_PREPARED_IBL_FALLBACK";
                } else {
                    dreamDiffuseOwnerApplied = false;
                    float oldIblScale = controls.skyEnabled
                        ? safeRange(state.analyticSky.udsSkyLightIntensityScale, 0.0f, 10.0f)
                        : 1.0f;
                    state.analyticSky.oldIblIntensityScale = oldIblScale;
                    state.analyticSky.iblConsistency =
                        SolumAnalyticSkyState.DYNAMIC_IBL_STATUS;
                    // The UDS scalar is not the final SkyLightComponent intensity. The exact
                    // source graph also consumes current sky color/luminance, night filtering,
                    // scene-lighting brightness, cloud/fog/dust and the dynamic multiplier.
                    // The rejected candidate multiplied an arithmetic hemisphere tint by
                    // Filament's 30000-lux reference even at night. Keep the old no-capture
                    // owner fail-closed until the complete UDS output is mapped.
                    host.applyCelestialOldIblScale(oldIblScale);
                }
            }
            host.applyEnvironmentSkyColor(state.atmosphere.skyColor[0], state.atmosphere.skyColor[1], state.atmosphere.skyColor[2], state.lightning.flash);
        }
        if (controller.isCelestialOnlyMode()) {
            applyCelestialPipeline(state, dt);
            state.effective.atmosphereActual = state.analyticSky.analyticSky
                ? "SKY_ATMOSPHERE_SOURCE_SEMANTIC_MOBILE_DAYLIGHT_RADIANCE_ADAPTER"
                : "FALLBACK_ANALYTIC_SKY_DISABLED";
            if (legacyFixtureStageBound) applyIntegratedWeatherStage(state, dt);
        } else if (stageBound) {
            applyStage(state, dt);
        }
        if (audio != null) {
            audio.setAutomaticWeatherEnabled(controller.getCelestialControls().verifiedWeatherAudioEnabled);
            audio.update(state, dt);
        }
        updateDreamAppliedTruth(state);
        state.adapterStatus = status + " material=" + materialStatus;
        return state;
    }

    /**
     * Selects the single environment owner for the active model.
     * Ordinary models keep ModelViewer / Render Control ownership.
     */
    public void setRuntimeActive(boolean enabled, String reason) {
        String safeReason = reason == null || reason.isEmpty()
            ? "unspecified" : reason;
        if (runtimeActive == enabled) {
            status = (enabled ? "runtime_active_" : "runtime_suspended_")
                + safeReason;
            notifyStatus();
            return;
        }
        runtimeActive = enabled;
        if (!enabled) {
            pendingVfxDeltaSeconds = 0.0f;
            vfxRuntime.suspend("environment_adapter_" + safeReason);
            analyticSkyRenderer.hide("runtime_suspended_" + safeReason);
            sunLensFlareRenderer.hide("runtime_suspended_" + safeReason);
            lightShaftRenderer.hide("runtime_suspended_" + safeReason);
            disableAuxiliaryLights();
        } else {
            invalidateLightCache();
            fogStateInitialized = false;
        }
        status = (enabled ? "runtime_active_" : "runtime_suspended_")
            + safeReason;
        notifyStatus();
    }

    /** Isolated reversible visual experiment; OFF preserves the accepted one-band V5 path. */
    public void setDreamRealityEnabled(boolean enabled) {
        if (dreamRealityEnabled == enabled) return;
        dreamRealityEnabled = enabled;
        lastDynamicDiffuseRevision = -1L;
        lastDreamDiffuseFingerprint = Long.MIN_VALUE;
        invalidateLightCache();
        fogStateInitialized = false;
        resetDreamOwnerProof();
        status = enabled
            ? "dream_reality_v1_requested_source_semantic_presence_adapter"
            : "dream_reality_off_exact_reference_requested";
    }

    public boolean isDreamRealityEnabled() { return dreamRealityEnabled; }

    public String dreamRealityReadback() {
        return "requested=" + dreamRealityEnabled
            + ",actual=" + isDreamRealityActual()
            + ",profile=" + dreamProfile.name()
            + ",profileRevision=" + dreamProfileRevision
            + ",diffuseRevision=" + lastDynamicDiffuseRevision
            + ",dreamFingerprint=" + lastDreamDiffuseFingerprint
            + ",dreamOutputRevision=" + dreamDiffuseOutputRevision
            + ",appliedVectorRevision=" + dreamAppliedParameterRevision
            + ",appliedVectorFingerprint=" + lastDreamAppliedParameterFingerprint
            + ",directOwnerApplied=" + dreamDirectOwnerApplied
            + ",fogOwnerApplied=" + dreamFogOwnerApplied
            + ",diffuseOwnerApplied=" + dreamDiffuseOwnerApplied;
    }

    public boolean isDreamRealityActual() {
        return dreamRealityEnabled
            && lastDynamicDiffuseRevision >= 0L
            && lastDreamDiffuseFingerprint != Long.MIN_VALUE
            && lastDreamAppliedParameterFingerprint != Long.MIN_VALUE
            && dreamDirectOwnerApplied && dreamFogOwnerApplied
            && dreamDiffuseOwnerApplied;
    }

    public long getDreamDiffuseOutputRevision() {
        return dreamDiffuseOutputRevision;
    }

    public long getDreamDiffuseFingerprint() {
        return lastDreamDiffuseFingerprint;
    }

    public long getDynamicDiffuseAppliedRevision() {
        return lastDynamicDiffuseRevision;
    }

    public long getDreamAppliedParameterFingerprint() {
        return lastDreamAppliedParameterFingerprint;
    }

    public long getDreamAppliedParameterRevision() {
        return dreamAppliedParameterRevision;
    }

    public String dreamRealityAppliedVectorJson() {
        StringBuilder out = new StringBuilder(512).append('{')
            .append("\"profile\":\"").append(dreamProfile.name()).append("\",")
            .append("\"enabled\":").append(dreamRealityEnabled).append(',')
            .append("\"actual\":").append(isDreamRealityActual()).append(',')
            .append("\"fingerprint\":\"").append(String.format(
                Locale.US, "%016x", lastDreamAppliedParameterFingerprint))
                .append("\",\"revision\":").append(dreamAppliedParameterRevision)
            .append(",\"values\":[");
        for (int index = 0; index < lastDreamAppliedParameters.length; index++) {
            if (index > 0) out.append(',');
            out.append(lastDreamAppliedParameters[index]);
        }
        return out.append("]}").toString();
    }

    public void setCloudTemporalHistoryEnabled(boolean enabled) {
        analyticSkyRenderer.setCloudTemporalHistoryEnabled(enabled);
    }

    /** Execution hook for the single Sensus owner; no independent Cloud policy lives here. */
    public void setSensusWorldOptimizationEnabled(boolean enabled) {
        analyticSkyRenderer.setSensusWorldOptimizationEnabled(enabled);
    }

    public boolean isSensusWorldOptimizationEnabled() {
        return analyticSkyRenderer.isSensusWorldOptimizationEnabled();
    }

    /** Patch 6 has one execution owner: the accepted-frame analytic Cloud renderer. */
    public void setCaelionCloudWorldStateEnabled(boolean enabled) {
        analyticSkyRenderer.setCaelionCloudWorldStateEnabled(enabled);
    }

    public void setCloudDensityCertificateProbe(boolean enabled) {
        analyticSkyRenderer.setCloudDensityCertificateProbe(enabled);
    }

    public String getCloudDensityCertificateProbeJson() {
        return analyticSkyRenderer.getCloudDensityCertificateProbeJson();
    }

    public boolean isCaelionCloudWorldStateRequested() {
        return analyticSkyRenderer.isCaelionCloudWorldStateRequested();
    }

    public void resetCaelionCloudWorldStateTelemetry() {
        analyticSkyRenderer.resetCaelionCloudWorldStateTelemetry();
    }

    public String getCaelionCloudWorldStateReadbackJson() {
        return analyticSkyRenderer.getCaelionCloudWorldStateReadbackJson();
    }

    public boolean isCloudTemporalHistoryEnabled() {
        return analyticSkyRenderer.isCloudTemporalHistoryEnabled();
    }

    public String getCloudTemporalHistoryStatus() {
        return analyticSkyRenderer.getCloudTemporalHistoryStatus();
    }

    public void setCloudPresentedFrameIdentity(long frameId) {
        analyticSkyRenderer.setCloudPresentedFrameIdentity(frameId);
    }

    public void resetCloudFreshnessTelemetry(String phase) {
        analyticSkyRenderer.resetCloudFreshnessTelemetry(phase);
    }

    public void setCloudFreshnessTelemetryPhase(String phase) {
        analyticSkyRenderer.setCloudFreshnessTelemetryPhase(phase);
    }

    public String finishCloudFreshnessTelemetry() {
        return analyticSkyRenderer.finishCloudFreshnessTelemetry();
    }

    public boolean isRuntimeActive() { return runtimeActive; }

    public void release() {
        Engine engine = viewer.getEngine();
        vfxRuntime.release();
        if (host != null && controller.isCelestialOnlyMode()) host.applyCelestialOldIblScale(1.0f);
        sunLensFlareRenderer.release();
        lightShaftRenderer.release();
        celestialVisibilityPass.release();
        analyticSkyRenderer.release();
        destroyCelestialSky(engine);
        destroyLight(engine, moonLightEntity); moonLightEntity = 0; moonLightInScene = false;
        destroyLight(engine, lightningLightEntity); lightningLightEntity = 0; lightningLightInScene = false;
        stageEntities.clear(); stageBound = false; stageRenderableCount = 0; testStageGeometryCount = 0;
        vfxSceneQuery = null;
        horizonLandscapeBound = false; leanStageBound = false;
        projectMeadowStageBound = false; legacyFixtureStageBound = false;
        stageKind = "released"; status = "released";
    }

    private void updateVfxRuntime(SolumEnvironmentState state, float dt) {
        SolumPrecipitationState precipitation = state.precipitation;
        viewer.getCamera().getPosition(vfxCameraPositionScratch);
        viewer.getCamera().getForwardVector(vfxCameraForwardScratch);
        viewer.getCamera().getUpVector(vfxCameraUpScratch);
        vfxRuntime.beginFrame(
            state.frameRevision,
            dt,
            runtimeActive || heroEnabled,
            vfxSceneQuery,
            vfxCameraPositionScratch[0],
            vfxCameraPositionScratch[1],
            vfxCameraPositionScratch[2],
            vfxCameraForwardScratch[0],
            vfxCameraForwardScratch[1],
            vfxCameraForwardScratch[2],
            vfxCameraUpScratch[0],
            vfxCameraUpScratch[1],
            vfxCameraUpScratch[2],
            state.fog.color[0],
            state.fog.color[1],
            state.fog.color[2]);
        double windRadians = Math.toRadians(state.weather.windDirectionDeg);
        float exactWindDirectionX = (float)Math.sin(windRadians);
        float exactWindDirectionZ = -(float)Math.cos(windRadians);
        if (runtimeActive) {
            vfxRuntime.requestParticle(
                "Rain", precipitation.rain, precipitation.rainParticles, -1L,
                precipitation.windTiltX, precipitation.windTiltZ,
                state.weather.windSpeed, exactWindDirectionX, exactWindDirectionZ);
            vfxRuntime.requestParticle(
                "Snow", precipitation.snow, precipitation.snowParticles, -1L,
                precipitation.windTiltX, precipitation.windTiltZ,
                state.weather.windSpeed, exactWindDirectionX, exactWindDirectionZ);
            vfxRuntime.requestParticle(
                "Dust", precipitation.dust, precipitation.dustParticles, -1L,
                precipitation.windTiltX, precipitation.windTiltZ,
                state.weather.windSpeed, exactWindDirectionX, exactWindDirectionZ);
        }
        if (runtimeActive && state.lightning.active) {
            vfxRuntime.requestParticle(
                "Lightning_Strike",
                Math.max(0.0001f, state.lightning.flash),
                1,
                state.lightning.eventIndex,
                precipitation.windTiltX,
                precipitation.windTiltZ,
                state.weather.windSpeed,
                exactWindDirectionX,
                exactWindDirectionZ);
        }
        if (heroEnabled && heroRecipe != null) {
            String eventChannelId = heroRecipe.system == null
                ? "none" : heroRecipe.system.eventChannelId;
            // Shared events carry explicit gameplay events only. Never turn a projected travel
            // endpoint into an IMPACT just to make a cosmetic child appear.
            if (systemNeedsCollisionTruth(heroRecipe.system)) {
                vfxRuntime.requestHero(new SolumVfxHeroRequest(
                    heroRecipe, true, heroEventRevision, heroAttachmentId,
                    heroOriginX, heroOriginY, heroOriginZ,
                    heroDirectionX, heroDirectionY, heroDirectionZ,
                    heroImpact, System.nanoTime(), heroSpaceBindings));
            } else if (eventChannelId != null && !"none".equals(eventChannelId)) {
                if (!eventChannelId.equals(heroSharedChannelId)) {
                    heroSharedEvents.clear();
                    heroSharedPublishedRevision = Long.MIN_VALUE;
                    heroSharedChannelId = eventChannelId;
                }
                if (heroEventRevision != heroSharedPublishedRevision) {
                    heroSharedEventScratch.eventId = heroEventRevision;
                    heroSharedEventScratch.type = SolumVfxEventChannel.Type.CUSTOM;
                    heroSharedEventScratch.positionX = heroOriginX;
                    heroSharedEventScratch.positionY = heroOriginY;
                    heroSharedEventScratch.positionZ = heroOriginZ;
                    heroSharedEventScratch.normalX = 0.0f;
                    heroSharedEventScratch.normalY = 1.0f;
                    heroSharedEventScratch.normalZ = 0.0f;
                    heroSharedEventScratch.energy = heroRecipe.source.intensity;
                    heroSharedEventScratch.sourceEntity = 0L;
                    heroSharedEventScratch.surfaceSemanticId =
                        heroRecipe.source.previewSurface.name();
                    heroSharedEventScratch.matterId = heroAttachmentId;
                    heroSharedEventScratch.timeNanos = System.nanoTime();
                    heroSharedEventScratch.revision = heroEventRevision;
                    heroSharedEvents.publish(heroSharedEventScratch);
                    heroSharedPublishedRevision = heroEventRevision;
                }
                // Dispatch every accepted frame: existing records continue their bounded life
                // even when no new event was published. The same presenter emits one draw.
                vfxRuntime.requestSharedEvents(heroRecipe, heroSharedEvents);
            } else {
                vfxRuntime.requestHero(new SolumVfxHeroRequest(
                    heroRecipe, true, heroEventRevision, heroAttachmentId,
                    heroOriginX, heroOriginY, heroOriginZ,
                    heroDirectionX, heroDirectionY, heroDirectionZ,
                    heroImpact, System.nanoTime(), heroSpaceBindings));
            }
        }
        vfxRuntime.endFrame();
    }

    /**
     * Advances and uploads weather VFX only after ModelViewer accepted the main Filament frame.
     * Rejected beginFrame attempts accumulate at most one bounded simulation step instead of
     * consuming every upload-ring slot and freezing the last submitted particle geometry.
     */
    public void updateVfxAfterPresentedFrame(SolumEnvironmentState state) {
        updateVfxAfterPresentedFrame(state, 1.0f / 60.0f);
    }

    /** Hero continues in non-UDS scenes, driven by their accepted frame owner. */
    public void updateVfxAfterPresentedFrame(
            SolumEnvironmentState state, float standaloneDeltaSeconds) {
        if ((!runtimeActive && !heroEnabled) || state == null) return;
        float dt = pendingVfxDeltaSeconds;
        pendingVfxDeltaSeconds = 0.0f;
        if (heroEnabled && dt <= 0.0f) {
            dt = Float.isFinite(standaloneDeltaSeconds)
                ? Math.max(0.0f, Math.min(0.1f, standaloneDeltaSeconds)) : 0.0f;
        }
        updateVfxRuntime(state, dt);
        vfxPresentedFrameUpdates++;
    }

    public long getVfxPresentedFrameUpdates() { return vfxPresentedFrameUpdates; }
    public long getLightApplyFrames() { return lightApplyFrames; }
    public long getLightPropertyWrites() { return lightPropertyWrites; }
    public long getLightPropertySkips() { return lightPropertySkips; }
    public void setPerformanceMarkersEnabled(boolean enabled) {
        analyticSkyRenderer.setPerformanceMarkersEnabled(enabled);
    }
    public long getCloudDensitySubmitCalls() {
        return analyticSkyRenderer.getCloudDensitySubmitCalls();
    }
    public long getCloudDensitySubmitNanos() {
        return analyticSkyRenderer.getCloudDensitySubmitNanos();
    }
    public long getCloudLightingSubmitCalls() {
        return analyticSkyRenderer.getCloudLightingSubmitCalls();
    }
    public long getCloudLightingSubmitNanos() {
        return analyticSkyRenderer.getCloudLightingSubmitNanos();
    }
    public long getCloudReconstructSubmitCalls() {
        return analyticSkyRenderer.getCloudReconstructSubmitCalls();
    }
    public long getCloudReconstructSubmitNanos() {
        return analyticSkyRenderer.getCloudReconstructSubmitNanos();
    }

    public String getStatus() { return status + " material=" + materialStatus + " sky=" + celestialSkyStatus
        + " analytic=" + analyticSkyRenderer.getStatus()
        + " sunFlare=" + sunLensFlareRenderer.getStatus()
        + " lightShafts=" + lightShaftRenderer.getStatus()
        + " celestialVisibility=" + celestialVisibilityPass.getStatus()
        + " moonPhaseNode=" + getActiveMoonPhaseNode() + " stageBound=" + stageBound; }

    public void setVfxSceneQuery(SolumVfxSceneQuery sceneQuery) {
        vfxSceneQuery = sceneQuery;
    }

    /** Activity/world authority endpoint. Null is an explicit fail-closed unbind. */
    public void setVfxWorldEffectSink(SolumVfxWorldEffectSink sink) {
        vfxRuntime.setWorldEffectSink(sink);
    }

    /** Pause keeps authoring state but releases all live backend simulation state. */
    public void suspendVfx(String reason) {
        pendingVfxDeltaSeconds = 0.0f;
        vfxRuntime.suspend("activity_" + safeReason(reason));
    }

    /** Detach before entity/model lifetime ends; next valid state update may re-arm the effect. */
    public void detachHeroVfxOwners(String reason) {
        vfxRuntime.stopHero("OWNER_DETACH_" + safeReason(reason));
        heroEnabled = false;
        heroAttachmentId = "DETACHED_" + safeReason(reason);
        heroSpaceBindings = null;
        heroImpact = null;
        heroSharedEvents.clear();
        heroSharedPublishedRevision = Long.MIN_VALUE;
    }

    /** Live authoring state; the same compiled recipe is consumed by gameplay and preview. */
    public void setHeroVfxState(
            SolumVfxCompiledRecipe recipe, boolean enabled, long eventRevision,
            String attachmentId,
            float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ) {
        setHeroVfxState(recipe, enabled, eventRevision, attachmentId,
            originX, originY, originZ, directionX, directionY, directionZ, null, null);
    }

    /** Live authoring state with explicit attachment truth; absent bindings retain legacy behavior. */
    public void setHeroVfxState(
            SolumVfxCompiledRecipe recipe, boolean enabled, long eventRevision,
            String attachmentId,
            float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxSpaceBindings spaceBindings) {
        setHeroVfxState(recipe, enabled, eventRevision, attachmentId,
            originX, originY, originZ, directionX, directionY, directionZ,
            spaceBindings, null);
    }

    /** Explicit impact is used only when the caller owns authoritative or tagged preview truth. */
    public void setHeroVfxState(
            SolumVfxCompiledRecipe recipe, boolean enabled, long eventRevision,
            String attachmentId,
            float originX, float originY, float originZ,
            float directionX, float directionY, float directionZ,
            SolumVfxSpaceBindings spaceBindings, SolumVfxImpactEvent impact) {
        boolean wasEnabled = heroEnabled;
        String nextChannelId = recipe == null || recipe.system == null
            ? "none" : recipe.system.eventChannelId;
        if (!nextChannelId.equals(heroSharedChannelId)) {
            heroSharedEvents.clear();
            heroSharedPublishedRevision = Long.MIN_VALUE;
            heroSharedChannelId = nextChannelId;
        }
        heroRecipe = recipe;
        heroEnabled = enabled && recipe != null;
        if (wasEnabled && !heroEnabled) {
            vfxRuntime.stopHero("AUTHORING_DISABLED");
            heroSharedEvents.clear();
            heroSharedPublishedRevision = Long.MIN_VALUE;
        }
        heroEventRevision = Math.max(0L, eventRevision);
        heroAttachmentId = attachmentId == null ? "UNKNOWN" : attachmentId;
        heroOriginX = Float.isFinite(originX) ? originX : 0.0f;
        heroOriginY = Float.isFinite(originY) ? originY : 0.0f;
        heroOriginZ = Float.isFinite(originZ) ? originZ : 0.0f;
        float length = (float)Math.sqrt(
            directionX * directionX + directionY * directionY + directionZ * directionZ);
        if (Float.isFinite(length) && length > 1.0e-5f) {
            heroDirectionX = directionX / length;
            heroDirectionY = directionY / length;
            heroDirectionZ = directionZ / length;
        } else {
            heroDirectionX = 0.0f;
            heroDirectionY = 0.0f;
            heroDirectionZ = -1.0f;
        }
        heroSpaceBindings = spaceBindings == null
            ? SolumVfxSpaceBindings.legacy(heroAttachmentId, heroEventRevision,
                heroOriginX, heroOriginY, heroOriginZ)
            : spaceBindings;
        heroImpact = impact;
    }

    private static boolean systemNeedsCollisionTruth(SolumVfxSystem system) {
        if (system == null) return false;
        for (SolumVfxSystem.Layer layer : system.layers) {
            for (SolumVfxSystem.EventBinding binding : layer.events) {
                if (binding.trigger == SolumVfxSystem.EventTrigger.ON_COLLISION) return true;
            }
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.COLLISION
                        && module.collisionMode != SolumVfxSystem.CollisionMode.NONE) return true;
            }
        }
        return false;
    }

    public String getHeroVfxStatus() {
        com.solum.engine.vfx.SolumVfxRuntimeState truth = controller.getState().vfx;
        if (truth.backendFaultLatched) {
            return "BLOCKED " + truth.backendLastErrorClass + ": "
                + truth.backendLastErrorMessage;
        }
        return truth.backendDiagnosticStatus + " · VFX frames=" + vfxPresentedFrameUpdates;
    }

    private static String safeReason(String value) {
        if (value == null || value.trim().isEmpty()) return "unspecified";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    public boolean isStageBound() { return stageBound; }
    public int getStageRenderableCount() { return stageRenderableCount; }
    public int getTestStageGeometryCount() { return testStageGeometryCount; }
    public boolean isHorizonLandscapeBound() { return horizonLandscapeBound; }
    public boolean isLeanStageBound() { return leanStageBound; }
    public boolean isProjectMeadowStageBound() { return projectMeadowStageBound; }
    public String getStageKind() { return stageKind; }
    public int getAnalyticSkyEntity() { return analyticSkyRenderer.getEntity(); }
    public String getSunLensFlareStatus() { return sunLensFlareRenderer.getStatus(); }
    public boolean isSunLensFlareRendererReady() {
        return sunLensFlareRenderer.isAvailable();
    }
    public boolean isSunLensFlareActive() {
        return sunLensFlareRenderer.isActive();
    }
    public boolean wasSunLensFlareRequested() {
        return sunLensFlareRenderer.wasRequested();
    }
    public boolean hasSunLensFlareCloudTransmittanceSource() {
        return sunLensFlareRenderer.hasCloudTransmittanceSource();
    }
    public boolean hasSunLensFlareSceneVisibilitySource() {
        return sunLensFlareRenderer.hasSceneVisibilitySource();
    }
    public float getSunLensFlareCpuGateVisibility() {
        return sunLensFlareRenderer.getLastCpuGateVisibility();
    }
    public int getSunLensFlareElementCount() {
        return sunLensFlareRenderer.getLastElementCount();
    }
    public long getSunLensFlareUpdateCount() {
        return sunLensFlareRenderer.getUpdateCount();
    }
    public long getSunLensFlarePostTonemapRenderCount() {
        return sunLensFlareRenderer.getPostTonemapRenderCount();
    }
    public String getSunLensFlareBoundPreset() {
        return sunLensFlareRenderer.getBoundPreset();
    }
    public boolean hasSharedCloudTransmittance() {
        return analyticSkyRenderer.isOrreryDomeActive()
            || analyticSkyRenderer.hasPresentationCloudComposite();
    }
    public boolean isOrreryDomeRequested() { return analyticSkyRenderer.isOrreryDomeRequested(); }
    public boolean isOrreryDomeActive() { return analyticSkyRenderer.isOrreryDomeActive(); }
    public void setOrreryDomeRequested(boolean requested) { analyticSkyRenderer.setOrreryDomeRequested(requested); }
    public boolean hasCelestialSceneVisibility() {
        return celestialVisibilityPass.isPresentationSnapshotReady();
    }
    public long getCelestialSceneVisibilityVersion() {
        return celestialVisibilityPass.getVersion();
    }
    public String getLightShaftStatus() { return lightShaftRenderer.getStatus(); }
    public void hideLightShafts(String reason) {
        lightShaftRenderer.hide(reason);
    }
    public long getLightShaftVersion() { return lightShaftRenderer.getVersion(); }
    public long getLightShaftCloudVersion() {
        return lightShaftRenderer.getCloudVersion();
    }
    public long getLightShaftSceneVersion() {
        return lightShaftRenderer.getSceneVersion();
    }
    public String getCelestialSceneVisibilityStatus() {
        return celestialVisibilityPass.getStatus();
    }
    public String getCelestialSceneVisibilityReadbackStatus() {
        return celestialVisibilityPass.getReadbackStatus();
    }
    public long getCelestialSceneVisibilityReadbackVersion() {
        return celestialVisibilityPass.getReadbackVersion();
    }
    public float getCelestialSceneBlockerAlphaMin() {
        return celestialVisibilityPass.getBlockerAlphaMin();
    }
    public float getCelestialSceneBlockerAlphaMean() {
        return celestialVisibilityPass.getBlockerAlphaMean();
    }
    public float getCelestialSceneBlockerAlphaMax() {
        return celestialVisibilityPass.getBlockerAlphaMax();
    }
    public float getCelestialSceneBlockedFraction() {
        return celestialVisibilityPass.getBlockedFraction();
    }
    public String getCelestialSceneVisibilityClearMethod() {
        return celestialVisibilityPass.getClearMethod();
    }
    public String getCelestialSceneVisibilityDepthReadbackStatus() {
        return celestialVisibilityPass.getDepthReadbackStatus();
    }
    public int getCelestialSceneVisibilityBlockerCount() {
        return celestialVisibilityPass.getBlockerCount();
    }
    public long getCelestialSceneVisibilityRenderedFrameCount() {
        return celestialVisibilityPass.getRenderedFrameCount();
    }
    public long getCelestialSceneVisibilityExactCameraReuseCount() {
        return celestialVisibilityPass.getExactCameraReuseCount();
    }

    public boolean requestCloudCompositeReadback(
            Object callbackHandler, Runnable completion) {
        return analyticSkyRenderer.requestCloudCompositeReadback(
            viewer.getRenderer(), callbackHandler, completion);
    }

    public boolean requestCloudCompositeReadback(
            Object callbackHandler, Runnable completion,
            SolumAnalyticSkyRenderer.CloudReadbackSink sink) {
        return analyticSkyRenderer.requestCloudCompositeReadback(
            viewer.getRenderer(), callbackHandler, completion, sink);
    }

    public boolean requestCelestialSceneVisibilityReadback(
            Object callbackHandler, Runnable completion) {
        return celestialVisibilityPass.requestReadback(
            viewer.getRenderer(), callbackHandler, completion);
    }

    /**
     * Produces the current camera's CloudFrame inside the already accepted Filament frame and
     * before the opaque main View samples it. No Cloud work is submitted for a rejected frame.
     */
    public boolean renderEnvironmentInsideAcceptedFrame(
            int surfaceWidth, int surfaceHeight) {
        if (!analyticSkyRenderer.prepareAcceptedFrame()) return false;
        if (analyticSkyRenderer.isOrreryDomeActive()) {
            // Screen-space users must never sample this world-space texture as the old mask.
            sunLensFlareRenderer.setCloudTransmittanceSource(null, null, 0, 0);
            return true;
        }
        boolean cloudRequested = analyticSkyRenderer.isCloudCompositeRequested();
        if (!cloudRequested) {
            sunLensFlareRenderer.setCloudTransmittanceSource(null, null, 0, 0);
            return true;
        }
        boolean cloudRendered = analyticSkyRenderer.renderCloudInsideAcceptedFrame(
            viewer.getRenderer(), viewer.getCamera(), surfaceWidth, surfaceHeight);
        if (!cloudRendered) return false;
        sunLensFlareRenderer.setCloudTransmittanceSource(
            analyticSkyRenderer.getCloudCompositeTexture(),
            analyticSkyRenderer.getCloudCompositeSampler(),
            analyticSkyRenderer.getCloudCompositeWidth(),
            analyticSkyRenderer.getCloudCompositeHeight());
        return true;
    }

    /**
     * Captures scene-only celestial visibility after the accepted main frame. Cloud rendering is
     * not repeated here; the next visibility/shaft update consumes the already completed shared
     * CloudFrame.
     */
    public boolean renderEnvironmentPostPresent(
            int surfaceWidth, int surfaceHeight) {
        boolean visibilityRendered = celestialVisibilityPass.render(
            viewer.getRenderer(), viewer.getCamera(), surfaceWidth, surfaceHeight);
        if (!visibilityRendered) return false;
        sunLensFlareRenderer.setSceneVisibilitySource(
            celestialVisibilityPass.getColorTexture(),
            celestialVisibilityPass.getColorSampler(),
            celestialVisibilityPass.getWidth(),
            celestialVisibilityPass.getHeight(),
            celestialVisibilityPass.getVersion());
        return true;
    }

    public void skipEnvironmentPostPresentNoConsumer(String reason) {
        String safeReason = reason == null || reason.isEmpty()
            ? "no_visibility_consumer" : reason;
        celestialVisibilityPass.invalidatePresentationSnapshot(safeReason);
        sunLensFlareRenderer.setSceneVisibilitySource(null, null, 0, 0, 0L);
        sunLensFlareRenderer.hide("hidden_" + safeReason);
        lightShaftRenderer.hide("hidden_" + safeReason);
    }

    public boolean setIsolationMode(SolumEnvironmentIsolationMode requested) {
        boolean applied = analyticSkyRenderer.setIsolationMode(requested);
        if (!analyticSkyRenderer.getIsolationMode().flare) {
            sunLensFlareRenderer.hide(
                "r1_isolation_" + analyticSkyRenderer.getIsolationMode().id);
        }
        if (!analyticSkyRenderer.getIsolationMode().lightShafts) {
            lightShaftRenderer.hide(
                "r1_isolation_" + analyticSkyRenderer.getIsolationMode().id);
        }
        return applied;
    }

    public SolumEnvironmentIsolationMode getIsolationMode() {
        return analyticSkyRenderer.getIsolationMode();
    }

    public String getIsolationActualId() {
        return analyticSkyRenderer.isAvailable()
            ? analyticSkyRenderer.getIsolationMode().id : "renderer_unavailable";
    }

    public String getIsolationActualPassSet() {
        return analyticSkyRenderer.isAvailable()
            ? analyticSkyRenderer.getIsolationMode().actualPassSet()
            : "none_renderer_unavailable";
    }

    public String getIsolationStatus() {
        SolumEnvironmentIsolationMode mode = analyticSkyRenderer.getIsolationMode();
        return "requested=" + mode.id
            + " actual=" + (analyticSkyRenderer.isAvailable()
                ? mode.id : "renderer_unavailable")
            + " owner=" + mode.changedOwner
            + " singleOwnerEligible=" + mode.singleOwnerAttributionEligible
            + " passes=" + mode.actualPassSet();
    }

    public boolean updateSunLensFlare(
            SolumCelestialControlState controls,
            float sunU, float sunV, float aspect,
            float depthVisibility, float brightnessFactor, float facing,
            boolean lowQuality, boolean clearSkySourceAvailable,
            int surfaceWidth, int surfaceHeight) {
        SolumEnvironmentIsolationMode mode = analyticSkyRenderer.getIsolationMode();
        if (!mode.flare) {
            sunLensFlareRenderer.hide("r1_isolation_" + mode.id);
            return false;
        }
        return sunLensFlareRenderer.update(
            controls, sunU, sunV, aspect,
            depthVisibility, brightnessFactor * analyticSkyRenderer.orrerySunTransmittance(), facing,
            lowQuality, clearSkySourceAvailable
                && celestialVisibilityPass.isPresentationSnapshotReady(),
            surfaceWidth, surfaceHeight);
    }

    public boolean renderSunLensFlareAfterMain(Renderer renderer) {
        return sunLensFlareRenderer.renderAfterMain(renderer);
    }

    public void hideSunLensFlare(String reason) {
        sunLensFlareRenderer.hide(reason);
    }

    public boolean updateLightShafts(
            SolumCelestialControlState controls, SolumAnalyticSkyState sky,
            float sunU, float sunV, float horizonVisibility, float facing,
            int surfaceWidth, int surfaceHeight) {
        if (!SolumUdsLightRayValues.runtimeEnabled()) {
            lightShaftRenderer.hide("disabled_user_requested_causal_isolation");
            return false;
        }
        SolumEnvironmentIsolationMode mode = analyticSkyRenderer.getIsolationMode();
        boolean requested = controls != null && controls.lightShaftsEnabled
            && mode.sky && mode.lightShafts && mode.cloudPrepass
            && Float.isFinite(sunU) && Float.isFinite(sunV)
            && horizonVisibility > 0.0f && facing > 0.0f
            && SolumUdsSunLensFlare.edgeGate(sunU, sunV) > 0.0f;
        if (!requested) {
            lightShaftRenderer.hide("off_or_isolated");
            return false;
        }
        return lightShaftRenderer.render(
            viewer.getRenderer(), viewer.getCamera(), surfaceWidth, surfaceHeight,
            controls, sky, sunU, sunV, horizonVisibility, facing,
            analyticSkyRenderer.getCloudCompositeTexture(),
            analyticSkyRenderer.getCloudCompositeSampler(),
            analyticSkyRenderer.getCloudCompositeVersion(),
            celestialVisibilityPass.getColorTexture(),
            celestialVisibilityPass.getColorSampler(),
            celestialVisibilityPass.getVersion());
    }

    private static boolean isTestStageGeometry(String name) {
        return "P63_HORIZON_LANDSCAPE".equals(name) || "P63_STAGE_GROUND".equals(name)
            || "P63_INTERIOR_FLOOR".equals(name)
            || "P63_MATTE_SPHERE".equals(name) || "P63_ROUGH_METAL".equals(name)
            || "P63_POLISHED_METAL".equals(name) || "P63_GLASS".equals(name)
            || "P63_REFLECTION_PAD".equals(name) || name.startsWith("P63_TREE_")
            || "P63_VERTICAL_WALL".equals(name) || "P63_SHADOW_PILLAR".equals(name)
            || "P63_ROOF".equals(name);
    }

    public String getActiveMoonPhaseNode() {
        if (analyticSkyRenderer.isActive()) return "analytic_continuous_uniform";
        return activeMoonPhaseIndex < 0 ? "none" : MOON_PHASE_NAMES[activeMoonPhaseIndex];
    }

    private void createLights() {
        Engine engine = viewer.getEngine();
        moonLightEntity = EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).castShadows(false).direction(0.0f, 1.0f, 0.0f)
            .color(0.446f, 0.557f, 0.865f).intensity(0.0f).build(engine, moonLightEntity);
        lightningLightEntity = EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.POINT).castShadows(false).position(0.0f, 8.0f, -8.0f)
            .color(0.495f, 0.613f, 1.0f).intensity(0.0f).falloff(32.0f).build(engine, lightningLightEntity);
        moonLightInScene = false;
        lightningLightInScene = false;
    }

    private void disableAuxiliaryLights() {
        try {
            LightManager manager = viewer.getEngine().getLightManager();
            int moon = manager.getInstance(moonLightEntity);
            if (moon != 0) {
                manager.setIntensity(moon, 0.0f);
                manager.setShadowCaster(moon, false);
            }
            int lightning = manager.getInstance(lightningLightEntity);
            if (lightning != 0) manager.setIntensity(lightning, 0.0f);
            setMoonLightInScene(false);
            setLightningLightInScene(false);
        } catch (Throwable error) {
            status = "runtime_suspend_light_cleanup_failed_" + safe(error);
        } finally {
            invalidateLightCache();
        }
    }

    private void evaluateOrreryLight(SolumEnvironmentState state) {
        orreryLightValid = false;
        if (!orreryAtmosphereLight) { orreryLightStatus = "off_p63_light_values"; lightShaftRenderer.setOrreryShaft(false, 0, 0, 0, 0); return; }
        if (!SolumOrreryNative.isReady()) {
            orreryLightStatus = "native_unavailable_" + SolumOrreryNative.loadReason() + "_p63_light_values";
            lightShaftRenderer.setOrreryShaft(false, 0, 0, 0, 0);
            return;
        }
        try {
            SolumOrreryNative.packInputs(state, controller.getCelestialControls(), controller.getCameraY(), true, orreryIn);
            orreryLightValid = SolumOrreryNative.evaluate(orreryIn, orreryOut);
            for (int i = 0; orreryLightValid && i < 3; i++) {
                orrerySunColor[i] = orreryOut[1 + i];
                orreryMoonColor[i] = orreryOut[5 + i];
                orreryLightValid = Float.isFinite(orrerySunColor[i]) && Float.isFinite(orreryMoonColor[i]);
            }
            orreryLightValid = orreryLightValid && Float.isFinite(orreryOut[0]) && Float.isFinite(orreryOut[4]);
            orreryLightStatus = orreryLightValid ? "orrery_atmosphere_transmittance" : "orrery_invalid_output_p63_light_values";
        } catch (RuntimeException error) {
            orreryLightValid = false;
            orreryLightStatus = "orrery_failed_" + safe(error) + "_p63_light_values";
        }
        lightShaftRenderer.setOrreryShaft(orreryLightValid, orreryOut[11], orreryOut[8], orreryOut[9], orreryOut[10]);
    }

    public String getOrreryLightStatus() { return orreryLightStatus; }

    private void applyLights(SolumEnvironmentState state) {
        try {
            lightApplyFrames++;
            LightManager manager = viewer.getEngine().getLightManager();
            int sun = manager.getInstance(viewer.getLight());
            if (sun != 0) {
                dreamDirectOwnerApplied = true;
                applyLightDirection(manager, sun, lastSunLightDirection,
                    state.lighting.sunDirection);
                float[] baseSunColor = orreryLightValid ? orrerySunColor : state.lighting.sunColor;
                float baseSunLux = orreryLightValid ? orreryOut[0] : state.lighting.sunLux;
                float[] effectiveSunColor = baseSunColor;
                if (dreamRealityEnabled) {
                    SolumDynamicDiffuseIrradiance.writeDreamSunColor(
                        baseSunColor, dreamProfile, dreamSunColorScratch);
                    effectiveSunColor = dreamSunColorScratch;
                }
                applyLightColor(manager, sun, lastSunLightColor,
                    effectiveSunColor);
                float dreamSunResponse = dreamRealityEnabled
                    ? dreamProfile.sunResponse : 1.0f;
                float intensity = safeRange(baseSunLux * dreamSunResponse, 0.0f,
                    SolumAnalyticSkyMaterial.SUN_LUX_SAFETY_MAX);
                if (!sameFloat(lastSunLightIntensity, intensity)) {
                    manager.setIntensity(sun, intensity);
                    lastSunLightIntensity = intensity;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
                int shadowCaster = baseSunLux > 0.05f ? 1 : 0;
                if (lastSunShadowCaster != shadowCaster) {
                    manager.setShadowCaster(sun, shadowCaster != 0);
                    lastSunShadowCaster = shadowCaster;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
            }
            int moon = manager.getInstance(moonLightEntity);
            if (moon != 0) {
                applyLightDirection(manager, moon, lastMoonLightDirection,
                    state.lighting.moonDirection);
                applyLightColor(manager, moon, lastMoonLightColor,
                    orreryLightValid ? orreryMoonColor : state.lighting.moonColor);
                float intensity = safeRange(orreryLightValid ? orreryOut[4] : state.lighting.moonLux, 0.0f,
                    SolumAnalyticSkyMaterial.MOON_LUX_SAFETY_MAX);
                setMoonLightInScene(intensity > 0.0f);
                if (!sameFloat(lastMoonLightIntensity, intensity)) {
                    manager.setIntensity(moon, intensity);
                    lastMoonLightIntensity = intensity;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
                int shadowCaster = state.lighting.moonCastsShadows ? 1 : 0;
                if (lastMoonShadowCaster != shadowCaster) {
                    manager.setShadowCaster(moon, shadowCaster != 0);
                    lastMoonShadowCaster = shadowCaster;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
                int channelMask = (state.lighting.moonLightingChannel0 ? 1 : 0)
                    | (state.lighting.moonLightingChannel1 ? 2 : 0)
                    | (state.lighting.moonLightingChannel2 ? 4 : 0);
                if (lastMoonLightChannelMask != channelMask) {
                    manager.setLightChannel(moon, 0, (channelMask & 1) != 0);
                    manager.setLightChannel(moon, 1, (channelMask & 2) != 0);
                    manager.setLightChannel(moon, 2, (channelMask & 4) != 0);
                    lastMoonLightChannelMask = channelMask;
                    lightPropertyWrites += 3;
                } else {
                    lightPropertySkips += 3;
                }
            }
            int lightning = manager.getInstance(lightningLightEntity);
            if (lightning != 0) {
                float x = state.lightning.strikeX;
                float y = 7.5f;
                float z = state.lightning.strikeZ;
                if (!same3(lastLightningPosition, x, y, z)) {
                    manager.setPosition(lightning, x, y, z);
                    store3(lastLightningPosition, x, y, z);
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
                float intensity = Math.max(0.0f, state.lighting.lightningLumens);
                setLightningLightInScene(intensity > 0.0f);
                if (!sameFloat(lastLightningIntensity, intensity)) {
                    manager.setIntensity(lightning, intensity);
                    lastLightningIntensity = intensity;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
                float falloff = 30.0f + state.lightning.flash * 18.0f;
                if (!sameFloat(lastLightningFalloff, falloff)) {
                    manager.setFalloff(lightning, falloff);
                    lastLightningFalloff = falloff;
                    lightPropertyWrites++;
                } else {
                    lightPropertySkips++;
                }
            }
        } catch (Throwable error) {
            status = "light_apply_failed_" + safe(error);
        }
    }

    private void applyLightDirection(
            LightManager manager, int instance, float[] cached, float[] requested) {
        if (same3(cached, requested[0], requested[1], requested[2])) {
            lightPropertySkips++;
            return;
        }
        manager.setDirection(instance, requested[0], requested[1], requested[2]);
        store3(cached, requested[0], requested[1], requested[2]);
        lightPropertyWrites++;
    }

    private void applyLightColor(
            LightManager manager, int instance, float[] cached, float[] requested) {
        if (same3(cached, requested[0], requested[1], requested[2])) {
            lightPropertySkips++;
            return;
        }
        manager.setColor(instance, requested[0], requested[1], requested[2]);
        store3(cached, requested[0], requested[1], requested[2]);
        lightPropertyWrites++;
    }

    private void invalidateLightCache() {
        fillNaN(lastSunLightDirection);
        fillNaN(lastSunLightColor);
        fillNaN(lastMoonLightDirection);
        fillNaN(lastMoonLightColor);
        fillNaN(lastLightningPosition);
        lastSunLightIntensity = Float.NaN;
        lastMoonLightIntensity = Float.NaN;
        lastLightningIntensity = Float.NaN;
        lastLightningFalloff = Float.NaN;
        lastSunShadowCaster = -1;
        lastMoonShadowCaster = -1;
        lastMoonLightChannelMask = -1;
    }

    private void setMoonLightInScene(boolean enabled) {
        if (moonLightEntity == 0 || moonLightInScene == enabled) return;
        if (enabled) viewer.getScene().addEntity(moonLightEntity);
        else viewer.getScene().removeEntity(moonLightEntity);
        moonLightInScene = enabled;
    }

    private void setLightningLightInScene(boolean enabled) {
        if (lightningLightEntity == 0 || lightningLightInScene == enabled) return;
        if (enabled) viewer.getScene().addEntity(lightningLightEntity);
        else viewer.getScene().removeEntity(lightningLightEntity);
        lightningLightInScene = enabled;
    }

    private static boolean sameFloat(float left, float right) {
        return Float.floatToIntBits(left) == Float.floatToIntBits(right);
    }

    private static boolean same3(float[] values, float x, float y, float z) {
        return sameFloat(values[0], x)
            && sameFloat(values[1], y)
            && sameFloat(values[2], z);
    }

    private static void store3(float[] values, float x, float y, float z) {
        values[0] = x;
        values[1] = y;
        values[2] = z;
    }

    private static void fillNaN(float[] values) {
        for (int index = 0; index < values.length; index++) {
            values[index] = Float.NaN;
        }
    }

    private void applyFog(SolumEnvironmentState state) {
        try {
            float dreamFogDensity = dreamRealityEnabled
                ? dreamProfile.fogDensityScale : 1.0f;
            float dreamFogDistance = dreamRealityEnabled
                ? dreamProfile.fogDistanceScale : 1.0f;
            float effectiveDensity = state.fog.density * dreamFogDensity;
            float effectiveDistance = state.fog.distance * dreamFogDistance;
            boolean enabled = effectiveDensity > 0.0f;
            float cutOffDistance = Math.max(80.0f, effectiveDistance + 100.0f);
            dreamFogOwnerApplied = true;
            if (fogStateInitialized
                    && lastFogEnabled == enabled
                    && sameFloat(lastFogDensity, effectiveDensity)
                    && sameFloat(lastFogDistance, effectiveDistance)
                    && sameFloat(lastFogCutOffDistance, cutOffDistance)
                    && sameFloat(lastFogMaximumOpacity, state.fog.maximumOpacity)
                    && sameFloat(lastFogHeight, state.fog.height)
                    && sameFloat(lastFogHeightFalloff, state.fog.heightFalloff)
                    && same3(lastFogColor, state.fog.color[0],
                        state.fog.color[1], state.fog.color[2])) {
                return;
            }
            View view = viewer.getView();
            View.FogOptions fog = view.getFogOptions();
            fog.enabled = enabled;
            fog.density = effectiveDensity;
            fog.distance = effectiveDistance;
            fog.cutOffDistance = cutOffDistance;
            fog.maximumOpacity = state.fog.maximumOpacity;
            fog.height = state.fog.height;
            fog.heightFalloff = state.fog.heightFalloff;
            fog.color[0] = state.fog.color[0]; fog.color[1] = state.fog.color[1]; fog.color[2] = state.fog.color[2];
            fog.fogColorFromIbl = true;
            view.setFogOptions(fog);
            state.effective.fogActual = fog.enabled
                ? "HEIGHT_FOG_FILAMENT_SINGLE_OWNER_EXACT_DENSITY_START_FALLOFF_IBL_COLOR_ADAPTER"
                : "HEIGHT_FOG_DISABLED";
            fogStateInitialized = true;
            lastFogEnabled = enabled;
            lastFogDensity = effectiveDensity;
            lastFogDistance = effectiveDistance;
            lastFogCutOffDistance = cutOffDistance;
            lastFogMaximumOpacity = state.fog.maximumOpacity;
            lastFogHeight = state.fog.height;
            lastFogHeightFalloff = state.fog.heightFalloff;
            store3(lastFogColor, state.fog.color[0],
                state.fog.color[1], state.fog.color[2]);
        } catch (Throwable error) {
            status = "fog_apply_failed_" + safe(error);
            state.effective.fogActual = "FAILED_" + safe(error);
        }
    }

    private void disableFog() {
        try {
            dreamFogOwnerApplied = true;
            if (fogStateInitialized && !lastFogEnabled) return;
            View.FogOptions fog = viewer.getView().getFogOptions();
            if (fog.enabled) { fog.enabled = false; viewer.getView().setFogOptions(fog); }
            fogStateInitialized = true;
            lastFogEnabled = false;
        } catch (Throwable error) {
            status = "celestial_fog_disable_failed_" + safe(error);
        }
    }

    private void resetDreamOwnerProof() {
        dreamDirectOwnerApplied = false;
        dreamFogOwnerApplied = false;
        dreamDiffuseOwnerApplied = false;
        lastDreamAppliedParameterFingerprint = Long.MIN_VALUE;
    }

    private void updateDreamAppliedTruth(SolumEnvironmentState state) {
        if (state == null) return;
        SolumDynamicDiffuseIrradiance.writeAppliedParameterVector(
            state, dreamRealityEnabled, dreamProfile,
            dreamAppliedParameterScratch);
        if (Float.isFinite(lastSunLightIntensity)) {
            dreamAppliedParameterScratch[14] = lastSunLightIntensity;
        }
        if (Float.isFinite(lastFogDensity)) {
            dreamAppliedParameterScratch[15] = lastFogDensity;
        }
        if (Float.isFinite(lastFogDistance)) {
            dreamAppliedParameterScratch[16] = lastFogDistance;
        }
        boolean actualOwners = !dreamRealityEnabled
            || dreamDirectOwnerApplied && dreamFogOwnerApplied
                && dreamDiffuseOwnerApplied
                && lastDynamicDiffuseRevision >= 0L
                && lastDreamDiffuseFingerprint != Long.MIN_VALUE;
        if (!actualOwners) {
            lastDreamAppliedParameterFingerprint = Long.MIN_VALUE;
            return;
        }
        long fingerprint = SolumDynamicDiffuseIrradiance.parameterFingerprint(
            dreamAppliedParameterScratch);
        if (fingerprint != lastDreamAppliedParameterFingerprint) {
            System.arraycopy(dreamAppliedParameterScratch, 0,
                lastDreamAppliedParameters, 0,
                SolumDynamicDiffuseIrradiance.DREAM_PARAMETER_COUNT);
            lastDreamAppliedParameterFingerprint = fingerprint;
            dreamAppliedParameterRevision++;
        }
    }

    private void applyStage(SolumEnvironmentState state, float dt) {
        rainPhase = wrap(rainPhase + dt * (5.5f + state.wind.speed * 5.0f), 12.0f);
        snowPhase = wrap(snowPhase + dt * (0.75f + state.wind.speed * 1.25f), 12.0f);
        dustPhase = wrap(dustPhase + dt * (0.65f + state.wind.speed * 2.6f), 12.0f);
        ripplePhase = wrap(ripplePhase + dt * (1.2f + state.weather.rain * 2.2f), 1.0f);
        applyCelestialGeometry(state);
        applyStarGeometry(state);
        applyCloudGeometry(state);
        applyPrecipitationGeometry(state);
        applySurfaceGeometry(state);
        applyLightningGeometry(state);
        applyWindGeometry(state);
        materialClock += dt;
        if (materialClock >= 0.12f) { materialClock = 0.0f; applyMaterials(state); }
    }

    private void applyCelestialPipeline(SolumEnvironmentState state, float dt) {
        SolumCelestialControlState controls = controller.getCelestialControls();
        celestialAnimationTime = wrap(celestialAnimationTime + dt, 4096.0f);
        if (leanStageBound || legacyFixtureStageBound) {
            applyCelestialTreeWind(controls);
        }
        boolean analyticActive = analyticSkyRenderer.update(state.analyticSky);
        controls.activeMoonTexture = state.analyticSky.moonSource;
        boolean udsMoonPayload = state.analyticSky.moonSource.startsWith("UDS_VERIFIED")
            || state.analyticSky.moonSource.startsWith("UDS_EXACT_TEXTURESOURCE_");
        controls.moonProvenance = udsMoonPayload
            ? "UDS_VERIFIED_TEXTURE_PAYLOAD" : "SOLUM_NATIVE";
        controls.lastCelestialError = state.analyticSky.lastSkyError;
        if (analyticActive) {
            hideLegacyCelestialGeometry();
            materialStatus = "p63_3_single_pass_atmosphere_sun_moon_stars_cloud_shell";
            celestialSkyStatus = "SOLUM_ANALYTIC_SKY_SINGLE_DRAW";
            state.setFeatureStatus("sun_disk", EnvironmentFeatureStatus.FUNCTIONAL);
            state.setFeatureStatus("moon_phase_material", EnvironmentFeatureStatus.PROTOTYPE);
            state.setFeatureStatus("analytic_stars", EnvironmentFeatureStatus.PROTOTYPE);
            state.setFeatureStatus("clouds", analyticSkyRenderer.getIsolationMode().clouds
                ? EnvironmentFeatureStatus.PROTOTYPE : EnvironmentFeatureStatus.UNSUPPORTED);
            return;
        }
        if (!analyticSkyRenderer.getIsolationMode().sky) {
            hideLegacyCelestialGeometry();
            destroyCelestialSky(viewer.getEngine());
            celestialSkyStatus = "R1_ISOLATED_STAGE_BASELINE";
            materialStatus = "r1_isolation_stage_baseline";
            state.setFeatureStatus("sun_disk", EnvironmentFeatureStatus.UNSUPPORTED);
            state.setFeatureStatus("moon_phase_material", EnvironmentFeatureStatus.UNSUPPORTED);
            state.setFeatureStatus("analytic_stars", EnvironmentFeatureStatus.UNSUPPORTED);
            state.setFeatureStatus("clouds", EnvironmentFeatureStatus.UNSUPPORTED);
            return;
        }
        boolean fallbackActive = controls.skyEnabled && state.analyticSky.legacyCelestialFallback;
        if (!fallbackActive) {
            hideLegacyCelestialGeometry();
            materialStatus = controls.skyEnabled ? "analytic_unavailable_fallback_disabled" : "celestial_sky_disabled_user";
            return;
        }
        // P63.4 fallback is intentionally a safe color sky only. It must never silently restore
        // the rejected shell disks, star quads or transparent geometry-cloud clusters.
        hideLegacyCelestialGeometry();
        state.clouds.visibleGroups = 0;
        applyLegacyAnalyticCubemap(state);
        celestialSkyStatus = "SAFE_COLOR_SKY_FALLBACK_NO_CELESTIAL_GEOMETRY";
        materialStatus = "p63_4_safe_color_fallback_error=" + state.analyticSky.lastSkyError;
        state.setFeatureStatus("sun_disk", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("moon_phase_material", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("analytic_stars", EnvironmentFeatureStatus.UNSUPPORTED);
        state.setFeatureStatus("clouds", EnvironmentFeatureStatus.UNSUPPORTED);
    }

    private void applyIntegratedWeatherStage(SolumEnvironmentState state, float dt) {
        rainPhase = wrap(rainPhase + dt * (5.5f + state.wind.speed * 5.0f), 12.0f);
        snowPhase = wrap(snowPhase + dt * (0.75f + state.wind.speed * 1.25f), 12.0f);
        dustPhase = wrap(dustPhase + dt * (0.65f + state.wind.speed * 2.6f), 12.0f);
        ripplePhase = wrap(ripplePhase + dt * (1.2f + state.precipitation.rain * 2.2f), 1.0f);
        applyPrecipitationGeometry(state);
        applySurfaceGeometry(state);
        applyLightningGeometry(state);
        applyWindGeometry(state);
        materialClock += dt;
        if (materialClock >= 0.12f) {
            materialClock = 0.0f;
            applyIntegratedWeatherMaterials(state);
        }
    }

    private void applyCelestialTreeWind(SolumCelestialControlState controls) {
        float speed = Math.max(0.0f, controls.cloudSpeed);
        float direction = (float)Math.toRadians(controls.cloudWindDirectionDegrees);
        float wave = (float)Math.sin(celestialAnimationTime * (0.85f + speed * 1.7f));
        float gust = (float)Math.sin(celestialAnimationTime * (2.15f + speed * 0.6f) + 1.7f) * 0.35f;
        float bend = (wave + gust) * Math.min(9.0f, 1.2f + speed * 4.0f);
        float directionalBend = bend * (0.55f + 0.45f * (float)Math.cos(direction));
        setTransform("P63_TREE_BRANCH_LEFT", -9.55f, 3.20f, 0.8f, 0.15f, 1.05f, 0.15f,
            0.0f, 0.0f, -34.0f + directionalBend * 0.55f);
        setTransform("P63_TREE_BRANCH_RIGHT", -8.45f, 3.45f, 0.8f, 0.15f, 1.15f, 0.15f,
            0.0f, 0.0f, 31.0f + directionalBend * 0.65f);
        setTransform("P63_TREE_CROWN_LOW", -9.0f, 3.45f, 0.8f, 1.45f, 1.25f, 1.35f,
            0.0f, 0.0f, directionalBend * 0.22f);
        setTransform("P63_TREE_CROWN_MID", -9.0f, 4.65f, 0.8f, 1.20f, 1.35f, 1.15f,
            0.0f, 0.0f, directionalBend * 0.42f);
        setTransform("P63_TREE_CROWN_TOP", -9.0f, 5.75f, 0.8f, 0.88f, 1.18f, 0.84f,
            0.0f, 0.0f, directionalBend * 0.68f);
    }

    private void hideLegacyCelestialGeometry() {
        if (!legacyFixtureStageBound) return;
        for (String name : LEGACY_CELESTIAL_NAMES) setLayerVisible(name, false);
        for (String name : MOON_PHASE_NAMES) setLayerVisible(name, false);
        for (String[] sizeNames : STAR_VARIANT_NAMES) for (String name : sizeNames) setLayerVisible(name, false);
        for (String name : LEGACY_STAR_NAMES) setLayerVisible(name, false);
        for (String name : CLOUD_NAMES) setLayerVisible(name, false);
        activeMoonPhaseIndex = -1;
        activeStarSizeLevel = -1;
        activeStarVisibleGroups = -1;
    }

    private void applyCelestialGeometry(SolumEnvironmentState state) {
        float radius = controller.isCelestialOnlyMode() ? SolumCelestialCoordinateSystem.SKY_RADIUS : 27.0f;
        SolumCelestialCoordinateSystem.positionRelativeToCamera(state.lighting.sunVisualPosition,
            controller.getCameraX(), controller.getCameraY(), controller.getCameraZ(),
            state.lighting.sunVisualDirection, radius);
        SolumCelestialCoordinateSystem.positionRelativeToCamera(state.lighting.moonVisualPosition,
            controller.getCameraX(), controller.getCameraY(), controller.getCameraZ(),
            state.lighting.moonVisualDirection, radius);
        float sunX = state.lighting.sunVisualPosition[0];
        float sunY = state.lighting.sunVisualPosition[1];
        float sunZ = state.lighting.sunVisualPosition[2];
        float moonX = state.lighting.moonVisualPosition[0];
        float moonY = state.lighting.moonVisualPosition[1];
        float moonZ = state.lighting.moonVisualPosition[2];
        SolumCelestialControlState controls = controller.getCelestialControls();
        float sunAngular = controller.isCelestialOnlyMode() ? controls.sunAngularSizeDegrees : 4.66f * controller.getSunDiskScale();
        float moonAngular = controller.isCelestialOnlyMode() ? controls.moonAngularSizeDegrees : 4.24f * controller.getMoonDiskScale();
        boolean sunVisible = state.lighting.sunAboveHorizon && state.lighting.sunDiskBrightness > 0.01f;
        boolean moonVisible = state.lighting.moonAboveHorizon && state.lighting.moonDiskBrightness > 0.01f;
        float sunScale = sunVisible ? radius * (float)Math.tan(Math.toRadians(sunAngular * 0.5f)) : 0.001f;
        float moonScale = moonVisible ? radius * (float)Math.tan(Math.toRadians(moonAngular * 0.5f)) : 0.001f;
        setBillboardTransform("P63_SUN_HALO", sunX, sunY, sunZ, state.lighting.sunVisualDirection,
            sunScale * (2.0f + controls.sunGlow * 2.5f + controls.sunEdgeSoftness * 0.8f),
            sunScale * (2.0f + controls.sunGlow * 2.5f + controls.sunEdgeSoftness * 0.8f), -0.045f);
        setBillboardTransform("P63_SUN_HALO_OUTER", sunX, sunY, sunZ, state.lighting.sunVisualDirection,
            sunScale * (4.2f + controls.sunGlow * 5.2f + controls.sunEdgeSoftness * 1.4f),
            sunScale * (4.2f + controls.sunGlow * 5.2f + controls.sunEdgeSoftness * 1.4f), -0.070f);
        setBillboardTransform("P63_SUN_GLOW_INNER", sunX, sunY, sunZ, state.lighting.sunVisualDirection,
            sunScale * (1.25f + controls.sunGlow * 1.15f), sunScale * (1.25f + controls.sunGlow * 1.15f), -0.022f);
        setBillboardTransform("P63_SUN_DISK", sunX, sunY, sunZ, state.lighting.sunVisualDirection,
            sunScale, sunScale, 0.0f);
        setBillboardTransform("P63_MOON_HALO", moonX, moonY, moonZ, state.lighting.moonVisualDirection,
            moonScale * (1.8f + controls.moonGlow * 2.0f + controls.moonEdgeSoftness * 0.6f),
            moonScale * (1.8f + controls.moonGlow * 2.0f + controls.moonEdgeSoftness * 0.6f), -0.040f);
        setBillboardTransform("P63_MOON_GLOW_INNER", moonX, moonY, moonZ, state.lighting.moonVisualDirection,
            moonScale * (1.18f + controls.moonGlow * 0.9f), moonScale * (1.18f + controls.moonGlow * 0.9f), -0.020f);
        if (controller.isCelestialOnlyMode()) {
            int requestedPhase = Math.max(0, Math.min(MOON_PHASE_STEPS - 1,
                Math.round(state.lighting.moonPhase * (MOON_PHASE_STEPS - 1))));
            if (requestedPhase != activeMoonPhaseIndex) {
                if (activeMoonPhaseIndex >= 0) setLayerVisible(MOON_PHASE_NAMES[activeMoonPhaseIndex], false);
                activeMoonPhaseIndex = requestedPhase;
                setLayerVisible(MOON_PHASE_NAMES[activeMoonPhaseIndex], true);
            }
            setBillboardTransform(MOON_PHASE_NAMES[activeMoonPhaseIndex], moonX, moonY, moonZ,
                state.lighting.moonVisualDirection, moonScale, moonScale, 0.0f);
            return;
        }
        setBillboardTransform("P63_MOON_DISK", moonX, moonY, moonZ, state.lighting.moonVisualDirection,
            moonScale, moonScale, 0.0f);
        float phase = state.lighting.moonPhase;
        computeBillboardRight(state.lighting.moonVisualDirection, billboardRightScratch);
        float shadowOffset = phase * moonScale * 2.0f;
        float shadowScale = moonVisible && phase < 0.995f ? moonScale : 0.001f;
        setBillboardTransform("P63_MOON_SHADOW",
            moonX + billboardRightScratch[0] * shadowOffset,
            moonY + billboardRightScratch[1] * shadowOffset,
            moonZ + billboardRightScratch[2] * shadowOffset,
            state.lighting.moonVisualDirection, shadowScale, shadowScale, 0.035f);
    }

    private void applyStarGeometry(SolumEnvironmentState state) {
        if (controller.isCelestialOnlyMode()) {
            SolumCelestialControlState controls = controller.getCelestialControls();
            int sizeLevel = Math.max(0, Math.min(STAR_SIZE_LEVELS - 1,
                Math.round((controls.starSize - 0.50f) / 1.30f * (STAR_SIZE_LEVELS - 1))));
            int visibleGroups = controls.starsEnabled && controls.starDensity > 0.001f && state.lighting.starVisibility > 0.002f
                ? Math.max(1, Math.min(STAR_GROUP_COUNT, (int)Math.ceil(controls.starDensity * STAR_GROUP_COUNT))) : 0;
            if (sizeLevel != activeStarSizeLevel || visibleGroups != activeStarVisibleGroups) {
                for (int size = 0; size < STAR_SIZE_LEVELS; size++) {
                    for (int group = 0; group < STAR_GROUP_COUNT; group++) {
                        setLayerVisible(STAR_VARIANT_NAMES[size][group], size == sizeLevel && group < visibleGroups);
                    }
                }
                activeStarSizeLevel = sizeLevel;
                activeStarVisibleGroups = visibleGroups;
            }
            float rotation = state.timeOfDay / 2400.0f * 360.0f;
            for (int group = 0; group < visibleGroups; group++) {
                setTransform(STAR_VARIANT_NAMES[sizeLevel][group], controller.getCameraX(), controller.getCameraY(),
                    controller.getCameraZ(), 1, 1, 1,
                    rotation + group * 0.32f, 0, 0);
            }
            return;
        }
        float starScale = Math.max(0.001f, state.lighting.starVisibility);
        float rotation = state.timeOfDay / 2400.0f * 360.0f;
        int visibleGroups = Math.max(0, Math.min(3, (int) Math.ceil(controller.getStarDensity() * 3.0f)));
        for (int i = 0; i < 3; i++) {
            float groupScale = i < visibleGroups ? starScale : 0.001f;
            setTransform(LEGACY_STAR_NAMES[i], 0, 0, 0, groupScale, groupScale, groupScale, rotation, 0, 0);
        }
    }

    private void applyCloudGeometry(SolumEnvironmentState state) {
        int requested = Math.min(state.clouds.visibleGroups, Math.max(0, (int) Math.ceil(state.clouds.coverage * 12.0f)));
        for (int i = 0; i < CLOUD_POSITIONS.length; i++) {
            boolean visible = i < requested && state.clouds.coverage > 0.015f;
            float scale = visible ? 0.54f + state.clouds.density * 0.82f : 0.001f;
            float x = wrapSigned(CLOUD_POSITIONS[i][0] + state.clouds.offsetX, 34.0f);
            float z = CLOUD_POSITIONS[i][2] + wrapSigned(state.clouds.offsetZ, 24.0f);
            float vertical = visible ? 0.42f + state.clouds.density * 0.42f + (1.0f - state.clouds.softness) * 0.18f : 0.001f;
            setTransform(CLOUD_NAMES[i], x, CLOUD_POSITIONS[i][1], z, scale, vertical, scale * 0.92f,
                i * 17.0f, 0, 0);
        }
    }

    private void applyPrecipitationGeometry(SolumEnvironmentState state) {
        // UDS confirms Niagara systems and parameter contracts, but the exact mobile renderer,
        // alpha/SubUV and material chain is not executable yet. Fail closed instead of displaying
        // the old rods, diamonds and orange dust meshes as if they were production precipitation.
        for (int index = 0; index < RAIN_NAMES.length; index++) {
            setTransform(RAIN_NAMES[index], 0, 0, 0, 0.001f, 0.001f, 0.001f, 0, 0, 0);
            setTransform(SNOW_NAMES[index], 0, 0, 0, 0.001f, 0.001f, 0.001f, 0, 0, 0);
            setTransform(DUST_NAMES[index], 0, 0, 0, 0.001f, 0.001f, 0.001f, 0, 0, 0);
        }
    }

    private void applySurfaceGeometry(SolumEnvironmentState state) {
        for (int i = 0; i < RIPPLE_POSITIONS.length; i++) {
            setTransform(RIPPLE_NAMES[i], 0, 0, 0, 0.001f, 0.001f, 0.001f, 0, 0, 0);
        }
        float wetVisible = state.surface.wetness > 0.01f ? 1.0f : 0.001f;
        float puddleVisible = state.surface.puddle > 0.01f ? 1.0f : 0.001f;
        float snowVisible = state.surface.snowCover > 0.01f ? 1.0f : 0.001f;
        float iceVisible = state.surface.ice > 0.01f ? 1.0f : 0.001f;
        setTransform("P63_WET_SURFACE", -4.8f, 0.025f, 4.8f,
            2.2f * wetVisible, wetVisible, 1.5f * wetVisible, 0, 0, 0);
        setTransform("P63_PUDDLE", -0.2f, 0.045f, 5.0f,
            2.0f * puddleVisible, puddleVisible, 1.2f * puddleVisible, 0, 0, 0);
        setTransform("P63_SNOW_SURFACE", 3.2f, 0.035f, 5.0f,
            1.6f * snowVisible, snowVisible, 1.25f * snowVisible, 0, 0, 0);
        setTransform("P63_ICE_SURFACE", 6.5f, 0.045f, 5.0f,
            1.5f * iceVisible, iceVisible, 1.25f * iceVisible, 0, 0, 0);
    }

    private void applyLightningGeometry(SolumEnvironmentState state) {
        // Keep the verified strike timing, cloud flash, transient Filament light and delayed
        // thunder. The procedural mesh bolt remains hidden until the UDS Niagara renderer contract
        // is reproduced instead of approximated.
        setTransform("P63_LIGHTNING_BOLT", 0, 0, 0, 0.001f, 0.001f, 0.001f, 0, 0, 0);
    }

    private void applyWindGeometry(SolumEnvironmentState state) {
        float bend = state.wind.x * 16.0f + (float) Math.sin(state.wind.phase * 2.0f) * state.wind.gust * 11.0f;
        setTransform("P63_FLAG", -7.25f, 3.8f, 3.5f, 0.75f, 1.0f, 0.55f, 0, 90.0f, bend);
    }

    private void applyMaterials(SolumEnvironmentState state) {
        try {
            if (controller.isCelestialOnlyMode()) {
                SolumCelestialControlState controls = controller.getCelestialControls();
                float highlight = controls.highlightClampEnabled ? controls.highlightClamp : 1.0f;
                float sunVisual = Math.min(highlight, safeRange(state.lighting.sunDiskBrightness, 0.0f, 2.0f));
                float moonVisual = Math.min(highlight, safeRange(state.lighting.moonDiskBrightness, 0.0f, 2.0f));
                setMaterial4("P63_SUN_DISK", "baseColorFactor", controls.sunTint[0] * sunVisual,
                    controls.sunTint[1] * sunVisual, controls.sunTint[2] * sunVisual, Math.min(1.0f, sunVisual));
                String moonNode = getActiveMoonPhaseNode();
                setMaterial4(moonNode, "baseColorFactor", controls.moonTint[0] * moonVisual,
                    controls.moonTint[1] * moonVisual, controls.moonTint[2] * moonVisual, Math.min(1.0f, moonVisual));
                setMaterial3("P63_SUN_DISK", "emissiveFactor", controls.sunTint[0] * controls.sunEmissive,
                    controls.sunTint[1] * controls.sunEmissive, controls.sunTint[2] * controls.sunEmissive);
                setMaterial3(moonNode, "emissiveFactor", controls.moonTint[0] * controls.moonEmissive,
                    controls.moonTint[1] * controls.moonEmissive, controls.moonTint[2] * controls.moonEmissive);
                float sunHalo = controls.sunGlowEnabled && state.lighting.sunAboveHorizon ? controls.sunGlow : 0.0f;
                float moonHalo = controls.moonGlowEnabled && state.lighting.moonAboveHorizon ? controls.moonGlow : 0.0f;
                setMaterial4("P63_SUN_HALO", "baseColorFactor", controls.sunTint[0], controls.sunTint[1],
                    controls.sunTint[2], safeRange(sunHalo * 0.52f, 0.0f, 0.52f));
                setMaterial4("P63_SUN_GLOW_INNER", "baseColorFactor", controls.sunTint[0], controls.sunTint[1],
                    controls.sunTint[2], safeRange(sunHalo * 0.72f, 0.0f, 0.68f));
                setMaterial4("P63_SUN_HALO_OUTER", "baseColorFactor", controls.sunTint[0], controls.sunTint[1] * 0.92f,
                    controls.sunTint[2] * 0.82f, safeRange(sunHalo * 0.20f, 0.0f, 0.18f));
                setMaterial4("P63_MOON_HALO", "baseColorFactor", controls.moonTint[0], controls.moonTint[1],
                    controls.moonTint[2], safeRange(moonHalo * 0.38f, 0.0f, 0.38f));
                setMaterial4("P63_MOON_GLOW_INNER", "baseColorFactor", controls.moonTint[0], controls.moonTint[1],
                    controls.moonTint[2], safeRange(moonHalo * 0.52f, 0.0f, 0.46f));
                int starSizeLevel = activeStarSizeLevel < 0 ? 0 : activeStarSizeLevel;
                for (int group = 0; group < STAR_GROUP_COUNT; group++) {
                    String starNode = STAR_VARIANT_NAMES[starSizeLevel][group];
                    float wave = (float)Math.sin(celestialAnimationTime * (1.55f + group * 0.11f) + group * 2.17f);
                    float twinkle = 1.0f + wave * controls.starTwinkleAmount * 0.34f;
                    float brightness = safeRange(state.lighting.starVisibility * twinkle, 0.0f, 1.35f);
                    setMaterial4(starNode, "baseColorFactor", controls.starTint[0] * brightness,
                        controls.starTint[1] * brightness, controls.starTint[2] * brightness, Math.min(1.0f, brightness));
                    setMaterial3(starNode, "emissiveFactor", controls.starTint[0] * brightness * 1.4f,
                        controls.starTint[1] * brightness * 1.4f, controls.starTint[2] * brightness * 1.4f);
                }
                float cloudAlpha = controls.cloudsEnabled
                    ? safeRange((0.16f + controls.cloudDensity * 0.48f) * (0.68f + controls.cloudSoftness * 0.32f), 0.0f, 0.72f)
                    : 0.0f;
                for (String cloudNode : CLOUD_NAMES) {
                    setMaterial4(cloudNode, "baseColorFactor", controls.cloudTint[0] * controls.cloudBrightness,
                        controls.cloudTint[1] * controls.cloudBrightness, controls.cloudTint[2] * controls.cloudBrightness,
                        cloudAlpha);
                }
                materialStatus = "p63_2b_curved_moon_layered_sun_filament_bloom_world_stars_layered_clouds";
                return;
            }
            float wet = state.surface.wetness;
            setMaterial("P63_WET_SURFACE", "roughnessFactor", Math.max(0.04f, 0.78f - wet * 0.66f));
            setMaterial4("P63_WET_SURFACE", "baseColorFactor", 0.085f * (1.0f - wet * 0.38f), 0.09f * (1.0f - wet * 0.38f), 0.095f * (1.0f - wet * 0.38f), 1.0f);
            setMaterial("P63_PUDDLE", "roughnessFactor", Math.max(0.018f, 0.16f - state.surface.puddle * 0.13f));
            setMaterial4("P63_PUDDLE", "baseColorFactor", 0.035f, 0.09f, 0.13f, Math.max(0.02f, state.surface.puddle * 0.88f));
            float snow = state.surface.snowCover;
            setMaterial4("P63_SNOW_SURFACE", "baseColorFactor", 0.26f + snow * 0.62f, 0.28f + snow * 0.64f, 0.30f + snow * 0.67f, 1.0f);
            setMaterial("P63_SNOW_SURFACE", "roughnessFactor", 0.48f + snow * 0.36f);
            float ice = state.surface.ice;
            setMaterial4("P63_ICE_SURFACE", "baseColorFactor", 0.18f + ice * 0.24f, 0.25f + ice * 0.43f, 0.30f + ice * 0.48f, Math.max(0.08f, ice * 0.78f));
            setMaterial("P63_ICE_SURFACE", "roughnessFactor", Math.max(0.05f, 0.42f - ice * 0.33f));
            float flash = state.lightning.flash * 0.65f;
            setMaterial4("P63_CLOUD_0", "baseColorFactor", Math.min(1.0f,state.clouds.color[0]+flash), Math.min(1.0f,state.clouds.color[1]+flash), Math.min(1.0f,state.clouds.color[2]+flash), 0.38f + state.clouds.density * 0.46f);
            setMaterial4("P63_RAIN_CELL_0_0", "baseColorFactor", 0.42f, 0.62f, Math.min(1.0f, 0.82f + state.lightning.flash * 0.18f), 0.20f + state.weather.rain * 0.62f);
            setMaterial4("P63_SNOW_CELL_0_0", "baseColorFactor", 0.92f, 0.96f, 1.0f, 0.28f + state.weather.snow * 0.68f);
            setMaterial4("P63_DUST_CELL_0_0", "baseColorFactor", 0.62f, 0.38f, 0.18f, 0.12f + state.weather.dust * 0.48f);
            setMaterial4("P63_SUN_DISK", "baseColorFactor", 1.0f, 0.64f + state.lighting.sunElevation * 0.25f, 0.22f, Math.min(1.0f, state.lighting.sunDiskBrightness));
            setMaterial4("P63_MOON_DISK", "baseColorFactor", 0.72f, 0.78f, 0.90f, Math.min(1.0f, state.lighting.moonDiskBrightness));
            materialStatus = "live_pbr_parameters_wet_snow_ice_cloud_precipitation";
        } catch (Throwable error) {
            materialStatus = "material_parameter_apply_failed_" + safe(error);
        }
    }

    private void applyIntegratedWeatherMaterials(SolumEnvironmentState state) {
        try {
            float wet = state.surface.wetness;
            setMaterial("P63_WET_SURFACE", "roughnessFactor", Math.max(0.04f, 0.78f - wet * 0.66f));
            setMaterial4("P63_WET_SURFACE", "baseColorFactor",
                0.085f * (1.0f - wet * 0.38f), 0.09f * (1.0f - wet * 0.38f),
                0.095f * (1.0f - wet * 0.38f), 1.0f);
            setMaterial("P63_PUDDLE", "roughnessFactor", Math.max(0.018f,
                0.16f - state.surface.puddle * 0.13f));
            setMaterial4("P63_PUDDLE", "baseColorFactor", 0.035f, 0.09f, 0.13f,
                Math.max(0.02f, state.surface.puddle * 0.88f));
            float snow = state.surface.snowCover;
            setMaterial4("P63_SNOW_SURFACE", "baseColorFactor",
                0.26f + snow * 0.62f, 0.28f + snow * 0.64f, 0.30f + snow * 0.67f, 1.0f);
            setMaterial("P63_SNOW_SURFACE", "roughnessFactor", 0.48f + snow * 0.36f);
            float ice = state.surface.ice;
            setMaterial4("P63_ICE_SURFACE", "baseColorFactor",
                0.18f + ice * 0.24f, 0.25f + ice * 0.43f, 0.30f + ice * 0.48f,
                Math.max(0.08f, ice * 0.78f));
            setMaterial("P63_ICE_SURFACE", "roughnessFactor", Math.max(0.05f, 0.42f - ice * 0.33f));
            setMaterial4("P63_RAIN_CELL_0_0", "baseColorFactor",
                0.42f, 0.62f, Math.min(1.0f, 0.82f + state.lightning.flash * 0.18f),
                0.20f + state.precipitation.rain * 0.62f);
            setMaterial4("P63_SNOW_CELL_0_0", "baseColorFactor",
                0.92f, 0.96f, 1.0f, 0.28f + state.precipitation.snow * 0.68f);
            setMaterial4("P63_DUST_CELL_0_0", "baseColorFactor",
                0.62f, 0.38f, 0.18f, 0.12f + state.precipitation.dust * 0.48f);
            materialStatus = "analytic_sky_plus_weather_state_audio_and_surface_response_vfx_fail_closed";
        } catch (Throwable error) {
            materialStatus = "integrated_weather_material_failed_" + safe(error);
        }
    }

    private void setMaterial(String name, String parameter, float value) {
        MaterialInstance material = firstMaterial(name);
        if (material != null) material.setParameter(parameter, value);
    }

    private void setMaterial4(String name, String parameter, float x, float y, float z, float w) {
        MaterialInstance material = firstMaterial(name);
        if (material != null) material.setParameter(parameter, x, y, z, w);
    }

    private void setMaterial3(String name, String parameter, float x, float y, float z) {
        MaterialInstance material = firstMaterial(name);
        if (material != null) material.setParameter(parameter, x, y, z);
    }

    private void setLayerVisible(String name, boolean visible) {
        Integer entity = stageEntities.get(name);
        if (entity == null) return;
        RenderableManager manager = viewer.getEngine().getRenderableManager();
        int instance = manager.getInstance(entity);
        if (instance != 0) manager.setLayerMask(instance, 0xFF, visible ? 0x01 : 0x00);
    }

    private MaterialInstance firstMaterial(String name) {
        Integer entity = stageEntities.get(name);
        if (entity == null) return null;
        RenderableManager manager = viewer.getEngine().getRenderableManager();
        int instance = manager.getInstance(entity);
        return instance == 0 || manager.getPrimitiveCount(instance) == 0 ? null : manager.getMaterialInstanceAt(instance, 0);
    }

    private void setTransform(String name, float tx, float ty, float tz, float sx, float sy, float sz, float rotationY, float rotationX, float rotationZ) {
        Integer entity = stageEntities.get(name); if (entity == null) return;
        TransformManager manager = viewer.getEngine().getTransformManager();
        int instance = manager.getInstance(entity); if (instance == 0) return;
        Matrix.setIdentityM(transformScratch, 0); Matrix.translateM(transformScratch, 0, tx, ty, tz);
        if (rotationY != 0.0f) Matrix.rotateM(transformScratch, 0, rotationY, 0, 1, 0);
        if (rotationX != 0.0f) Matrix.rotateM(transformScratch, 0, rotationX, 1, 0, 0);
        if (rotationZ != 0.0f) Matrix.rotateM(transformScratch, 0, rotationZ, 0, 0, 1);
        Matrix.scaleM(transformScratch, 0, sx, sy, sz);
        manager.setTransform(instance, transformScratch);
    }

    private void setBillboardTransform(String name, float tx, float ty, float tz, float[] bodyDirection,
                                       float scaleX, float scaleY, float towardCameraOffset) {
        Integer entity = stageEntities.get(name); if (entity == null) return;
        TransformManager manager = viewer.getEngine().getTransformManager();
        int instance = manager.getInstance(entity); if (instance == 0) return;
        float forwardX = -bodyDirection[0];
        float forwardY = -bodyDirection[1];
        float forwardZ = -bodyDirection[2];
        computeBillboardRight(bodyDirection, billboardRightScratch);
        float rightX = billboardRightScratch[0];
        float rightY = billboardRightScratch[1];
        float rightZ = billboardRightScratch[2];
        float upX = forwardY * rightZ - forwardZ * rightY;
        float upY = forwardZ * rightX - forwardX * rightZ;
        float upZ = forwardX * rightY - forwardY * rightX;
        transformScratch[0] = rightX * scaleX; transformScratch[1] = rightY * scaleX; transformScratch[2] = rightZ * scaleX; transformScratch[3] = 0.0f;
        transformScratch[4] = upX * scaleY; transformScratch[5] = upY * scaleY; transformScratch[6] = upZ * scaleY; transformScratch[7] = 0.0f;
        transformScratch[8] = forwardX; transformScratch[9] = forwardY; transformScratch[10] = forwardZ; transformScratch[11] = 0.0f;
        transformScratch[12] = tx + forwardX * towardCameraOffset;
        transformScratch[13] = ty + forwardY * towardCameraOffset;
        transformScratch[14] = tz + forwardZ * towardCameraOffset;
        transformScratch[15] = 1.0f;
        manager.setTransform(instance, transformScratch);
    }

    private static void computeBillboardRight(float[] bodyDirection, float[] out) {
        float forwardX = -bodyDirection[0];
        float forwardY = -bodyDirection[1];
        float forwardZ = -bodyDirection[2];
        float rightX = forwardZ;
        float rightY = 0.0f;
        float rightZ = -forwardX;
        float length = (float)Math.sqrt(rightX * rightX + rightZ * rightZ);
        if (length < 0.001f) {
            rightX = -forwardY; rightY = forwardX; rightZ = 0.0f;
            length = (float)Math.sqrt(rightX * rightX + rightY * rightY);
        }
        if (length < 0.001f) { rightX = 1.0f; rightY = 0.0f; rightZ = 0.0f; length = 1.0f; }
        out[0] = rightX / length; out[1] = rightY / length; out[2] = rightZ / length;
    }

    private void applyLegacyAnalyticCubemap(SolumEnvironmentState state) {
        SolumCelestialControlState controls = controller.getCelestialControls();
        if (!controls.skyEnabled) {
            if (celestialSkyVisible) viewer.getScene().setSkybox(null);
            celestialSkyVisible = false;
            celestialSkyStatus = "disabled_user";
            return;
        }
        try {
            Engine engine = viewer.getEngine();
            if (celestialSkyTexture == null) {
                celestialSkyTexture = new Texture.Builder()
                    .width(SolumAnalyticSky.CUBEMAP_SIZE)
                    .height(SolumAnalyticSky.CUBEMAP_SIZE)
                    .levels(1)
                    .sampler(Texture.Sampler.SAMPLER_CUBEMAP)
                    .format(Texture.InternalFormat.SRGB8_A8)
                    .build(engine);
            }
            float dot = state.lighting.sunVisualDirection[0] * lastSkySunDirection[0]
                + state.lighting.sunVisualDirection[1] * lastSkySunDirection[1]
                + state.lighting.sunVisualDirection[2] * lastSkySunDirection[2];
            if (!Float.isFinite(dot) || dot < 0.99995f || celestialSkybox == null) {
                ByteBuffer pixels = SolumAnalyticSky.createSrgbCubemap(state.lighting.sunVisualDirection);
                Texture.PixelBufferDescriptor descriptor = new Texture.PixelBufferDescriptor(
                    pixels, Texture.Format.RGBA, Texture.Type.UBYTE, 1);
                celestialSkyTexture.setImage(engine, 0, descriptor, SolumAnalyticSky.faceOffsets());
                System.arraycopy(state.lighting.sunVisualDirection, 0, lastSkySunDirection, 0, 3);
            }
            if (celestialSkybox == null) {
                celestialSkybox = new Skybox.Builder().environment(celestialSkyTexture).showSun(false).build(engine);
            }
            // Re-assert the celestial sky because legacy Render Control Center actions can
            // legitimately replace the Scene skybox while this bounded stage is active.
            viewer.getScene().setSkybox(celestialSkybox);
            celestialSkyVisible = true;
            celestialSkyStatus = "SOLUM_NATIVE_ANALYTIC_CUBEMAP_64_SRGB_no_hemisphere_seam";
        } catch (Throwable error) {
            controls.lastCelestialError = "legacy_sky_fallback_disabled_" + safe(error);
            celestialSkyStatus = "disabled_after_error_" + safe(error);
            celestialSkyVisible = false;
            try { viewer.getScene().setSkybox(null); } catch (Throwable ignored) { }
        }
    }

    private void destroyCelestialSky(Engine engine) {
        try { viewer.getScene().setSkybox(null); } catch (Throwable ignored) { }
        if (celestialSkybox != null) {
            try { engine.destroySkybox(celestialSkybox); } catch (Throwable ignored) { }
            celestialSkybox = null;
        }
        if (celestialSkyTexture != null) {
            try { engine.destroyTexture(celestialSkyTexture); } catch (Throwable ignored) { }
            celestialSkyTexture = null;
        }
        celestialSkyVisible = false;
    }

    private void destroyLight(Engine engine, int entity) {
        if (entity == 0) return;
        try { viewer.getScene().removeEntity(entity); engine.getLightManager().destroy(entity); EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
    }

    private void notifyStatus() { if (host != null) host.onEnvironmentAdapterStatus(status); }
    private static String[] indexedNames(String prefix,int count){String[] out=new String[count];for(int i=0;i<count;i++)out[i]=prefix+i;return out;}
    private static String[] phaseNames(){String[] out=new String[MOON_PHASE_STEPS];for(int i=0;i<out.length;i++)out[i]=String.format(Locale.US,"P63_MOON_PHASE_%02d",i);return out;}
    private static String[][] starVariantNames(){String[][] out=new String[STAR_SIZE_LEVELS][STAR_GROUP_COUNT];for(int size=0;size<STAR_SIZE_LEVELS;size++)for(int group=0;group<STAR_GROUP_COUNT;group++)out[size][group]=String.format(Locale.US,"P63_STAR_S%d_G%d",size,group);return out;}
    private static String[] cellNames(String prefix){String[] out=new String[25];for(int z=0;z<5;z++)for(int x=0;x<5;x++)out[z*5+x]=prefix+x+"_"+z;return out;}
    private static float wrap(float value, float range) { float out=value%range;return out<0?out+range:out; }
    private static float wrapSigned(float value, float range) { float out=(value+range*0.5f)%range;if(out<0)out+=range;return out-range*0.5f; }
    private static float smoothStep(float edge0, float edge1, float value) {
        float t = safeRange((value - edge0) / Math.max(0.0001f, edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
    private static float safeRange(float value, float min, float max) { return Float.isNaN(value) || Float.isInfinite(value) ? min : Math.max(min, Math.min(max, value)); }
    private static String safe(Throwable error) { return error == null ? "unknown" : error.getClass().getSimpleName() + "_" + String.valueOf(error.getMessage()).replace(' ', '_').toLowerCase(Locale.US); }
}
