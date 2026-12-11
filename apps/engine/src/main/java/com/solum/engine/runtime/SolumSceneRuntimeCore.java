package com.solum.engine.runtime;

import android.content.res.AssetManager;

import com.google.android.filament.Camera;
import com.google.android.filament.ColorGrading;
import com.google.android.filament.Engine;
import com.google.android.filament.IndirectLight;
import com.google.android.filament.LightManager;
import com.google.android.filament.Renderer;
import com.google.android.filament.Skybox;
import com.google.android.filament.Texture;
import com.google.android.filament.View;
import com.google.android.filament.utils.HDRLoader;
import com.google.android.filament.utils.IBLPrefilterContext;
import com.solum.engine.environment.p63.SolumCelestialControlState;
import com.solum.engine.environment.p63.SolumEnvironmentAudioSystem;
import com.solum.engine.environment.p63.SolumEnvironmentController;
import com.solum.engine.environment.p63.SolumEnvironmentState;
import com.solum.engine.environment.p63.SolumFilamentEnvironmentAdapter;
import com.solum.engine.environment.p63.SolumProjectScenePolicy;
import com.solum.engine.physics.SolumP2PhysicsFixtureGroup;
import com.solum.engine.physics.SolumP3PhysicsLabFixtureGroup;
import com.solum.engine.physics.SolumPhysicsDocumentOwner;
import com.solum.engine.physics.SolumPhysicsLabAuthoring;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;
import com.solum.engine.runtime.io.SolumDirectAssetBuffer;

import org.json.JSONObject;

import java.io.InputStream;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Shared SOURCE_CLEAN scene boundary used by Android presentation and the Termux Device Twin.
 * UI, SurfaceView, touch and Manipulator remain outside. Field/Sensus/Tessera are deliberately
 * absent: this owner is the exact reference scene and frame ordering used for calibration.
 */
public final class SolumSceneRuntimeCore {
    public static final String RUNTIME_ID = "SOLUM_SCENE_RUNTIME_CORE_V2";
    public static final int SOURCE_TEXTURE_TIER = 1024;

    /** Coliseum spans 128m; its broad architectural receivers need a dedicated bias contract.
     * Shared by the ordinary Activity light owner and bounded Vulkan visual QA. This factory
     * does not create another light or change the accepted Meadow/UDS shadow owner. */
    public static LightManager.ShadowOptions createGameplayLabShadowOptions() {
        LightManager.ShadowOptions options = new LightManager.ShadowOptions();
        options.mapSize = 2048;
        options.shadowCascades = 3;
        options.cascadeSplitPositions = new float[] {0.10f, 0.30f, 0.58f};
        // Broad light-space cascades on this 128m architecture need receiver clearance
        // for curved, grazing roof facets as well as flat floors. Source stage is unchanged.
        options.constantBias = 0.12f;
        options.normalBias = 2.5f;
        options.shadowNearHint = 0.25f;
        options.shadowFarHint = 160.0f;
        options.stable = true;
        options.screenSpaceContactShadows = false;
        return options;
    }

    public interface FrameHooks {
        default void beforeMain(Renderer renderer, SolumEnvironmentState state) { }
        default void afterMain(Renderer renderer, SolumEnvironmentState state) { }
        default void afterPresented(SolumEnvironmentState state) { }
    }

    public static final class FrameResult {
        public final boolean presented;
        public final boolean cloudComplete;
        public final long frameIndex;
        public final SolumEnvironmentState environmentState;

        FrameResult(boolean presented, boolean cloudComplete, long frameIndex,
                SolumEnvironmentState environmentState) {
            this.presented = presented;
            this.cloudComplete = cloudComplete;
            this.frameIndex = frameIndex;
            this.environmentState = environmentState;
        }
    }

    private final AssetManager assets;
    private final SolumFilamentFrameViewer viewer;
    private final SolumEnvironmentController controller;
    private final SolumFilamentEnvironmentAdapter adapter;
    private final SolumFilamentEnvironmentAdapter.Host environmentHost;
    private final boolean ownsEnvironmentHost;
    private SolumPremiumGrassRenderer vegetation;
    private long vegetationGeneration;
    private final JSONObject assetHashes = new JSONObject();
    private long sceneRevision;
    private long frameIndex;
    private long presentedFrames;
    private boolean initialized;
    private boolean cloudComplete = true;
    private SolumEnvironmentState pendingEnvironmentState;
    private String status = "CREATED";
    private String lightingStatus = "NOT_CONFIGURED";
    private String calibrationPoseStatus = "NOT_APPLIED";
    // Explicit proof-only fixture; never activated by normal SOURCE_CLEAN rendering.
    private SolumP2PhysicsFixtureGroup p2PhysicsFixtureGroup;
    // Explicit visible Physics Lab. It reuses the P2 bridge/backend and owns only its fixtures.
    private SolumP3PhysicsLabFixtureGroup p3PhysicsLabFixtureGroup;
    private SolumP3PhysicsLabFixtureGroup.Scenario p3PhysicsLabScenario =
        SolumP3PhysicsLabFixtureGroup.Scenario.DROP;
    private float p3PhysicsLabX;
    private float p3PhysicsLabGroundY = 1.25f;
    private float p3PhysicsLabZ = 6.0f;
    private Runnable physicsAuthoringChanged;
    private void notifyPhysicsAuthoringChanged() {
        if (physicsAuthoringChanged != null) physicsAuthoringChanged.run();
    }
    private final SolumPhysicsDocumentOwner physicsDocumentOwner = new SolumPhysicsDocumentOwner() {
        @Override public void setAuthoringChangedListener(Runnable listener) { physicsAuthoringChanged = listener; }
        @Override public byte[] captureAuthoring() throws Exception {
            return p3PhysicsLabFixtureGroup == null ? new byte[0] : p3PhysicsLabFixtureGroup.captureAuthoring().encode();
        }
        @Override public PreparedRestore prepareRestore(byte[] payload) throws Exception {
            if (p3PhysicsLabFixtureGroup != null && p3PhysicsLabFixtureGroup.readback().running)
                throw new IllegalStateException("PHYSICS_RESTORE_REQUIRES_PAUSE");
            final SolumPhysicsLabAuthoring record = payload.length == 0 ? null : SolumPhysicsLabAuthoring.decode(payload);
            final SolumP3PhysicsLabFixtureGroup candidate = record == null ? null :
                SolumP3PhysicsLabFixtureGroup.prepareAuthoring(assets, viewer.getEngine(), viewer.getScene(), record, System.nanoTime());
            final SolumP3PhysicsLabFixtureGroup previous = p3PhysicsLabFixtureGroup;
            final SolumP3PhysicsLabFixtureGroup.Scenario oldScenario = p3PhysicsLabScenario;
            final float oldX=p3PhysicsLabX,oldY=p3PhysicsLabGroundY,oldZ=p3PhysicsLabZ;
            return new PreparedRestore() {
                boolean committed, finished;
                @Override public void commit() {
                    if (finished) throw new IllegalStateException("PHYSICS_RESTORE_ALREADY_FINISHED");
                    p3PhysicsLabFixtureGroup=candidate;
                    if(record!=null){p3PhysicsLabScenario=SolumP3PhysicsLabFixtureGroup.Scenario.valueOf(record.scenario);
                        p3PhysicsLabX=record.x;p3PhysicsLabGroundY=record.groundY;p3PhysicsLabZ=record.z;}
                    committed=true;
                }
                @Override public void rollback() {
                    if(finished)return;
                    if(committed){p3PhysicsLabFixtureGroup=previous;p3PhysicsLabScenario=oldScenario;
                        p3PhysicsLabX=oldX;p3PhysicsLabGroundY=oldY;p3PhysicsLabZ=oldZ;}
                    if(candidate!=null)candidate.close();finished=true;
                }
                @Override public void finish() {
                    if(finished)return;
                    if(previous!=null)previous.close();finished=true;
                }
            };
        }
    };
    public SolumPhysicsDocumentOwner physicsDocumentOwner() { return physicsDocumentOwner; }

    public SolumSceneRuntimeCore(
            AssetManager assets,
            SolumFilamentFrameViewer viewer,
            SolumEnvironmentController controller,
            SolumEnvironmentAudioSystem audio,
            SolumFilamentEnvironmentAdapter.Host environmentHost) {
        if (assets == null || viewer == null || controller == null) {
            throw new IllegalArgumentException("scene_runtime_core_dependencies_missing");
        }
        this.assets = assets;
        this.viewer = viewer;
        this.controller = controller;
        if (environmentHost == null) {
            this.environmentHost = new FilamentEnvironmentOutput(
                assets, viewer.getEngine(), viewer.getScene(), viewer.getRenderer(),
                viewer.getView());
            ownsEnvironmentHost = true;
        } else {
            this.environmentHost = environmentHost;
            ownsEnvironmentHost = false;
        }
        adapter = new SolumFilamentEnvironmentAdapter(
            assets, viewer, controller, audio, this.environmentHost);
    }

    /** Load a verified ordinary stage without constructing the Meadow environment.
     * Cold scene binding only; existing viewer, frame owner and physics are reused.
     * No MCP command/Blueprint binding is inferred from this entry point. */
    public void initializeSceneStage(ByteBuffer stageData,String assetPath,String expectedStageHash) throws Exception {
        if(stageData==null || !stageData.hasRemaining() || assetPath==null || assetPath.isEmpty()
                || expectedStageHash==null || !expectedStageHash.equals(sha256(stageData)))
            throw new IllegalArgumentException("scene_runtime_stage_identity_rejected");
        deactivateSourceScene();
        viewer.destroyModel();
        controller.setCelestialOnlyMode(false);
        adapter.setRuntimeActive(false,"verified_scene_stage_without_meadow");
        viewer.loadModelGlb(stageData.duplicate());
        assetHashes.put(assetPath,expectedStageHash);
        pendingEnvironmentState=null;
        sceneRevision++;
        initialized=true;
        status="SCENE_STAGE_READY_NO_MEADOW_ENVIRONMENT";
    }

    /** Immutable package proof prepared without touching the Activity's Filament owner. */
    public static final class PreparedMeadow {
        private final ByteBuffer stage;
        public final String stageHash;
        private final String grassManifestHash, grassTransformsHash, skyHash;
        private PreparedMeadow(ByteBuffer stage, String hash, String manifest, String transforms,
                String sky) {
            this.stage = stage.asReadOnlyBuffer();
            stageHash = hash;
            grassManifestHash = manifest;
            grassTransformsHash = transforms;
            skyHash = sky;
        }
    }

    private static final String MEADOW_GRASS_MANIFEST = "private_premium/grass/grass_variety_manifest.json";
    private static final String MEADOW_GRASS_TRANSFORMS = "private_premium/grass/grass_variety_transforms_rgba32f.bin";
    private static final String MEADOW_SKY = "env/p63/p63_day.hdr";
    private boolean meadowVegetationPending;

    public static PreparedMeadow prepareMeadow(AssetManager assets) throws Exception {
        ByteBuffer stage = readAsset(assets, SolumProjectScenePolicy.PROJECT_STAGE_ASSET);
        String hash = sha256(stage);
        if (!SolumProjectScenePolicy.PROJECT_STAGE_SHA256.equals(hash))
            throw new IllegalStateException("MEADOW_STAGE_HASH_MISMATCH");
        return new PreparedMeadow(stage, hash,
            sha256(readAsset(assets, MEADOW_GRASS_MANIFEST)),
            sha256(readAsset(assets, MEADOW_GRASS_TRANSFORMS)),
            sha256(readAsset(assets, MEADOW_SKY)));
    }

    public void initializeSourceClean(
            ByteBuffer stageData,
            String expectedStageHash,
            SolumFrameContext context) throws Exception {
        if (stageData == null || !stageData.hasRemaining())
            throw new IllegalArgumentException("scene_runtime_core_stage_missing");
        final String stageHash = sha256(stageData);
        if (expectedStageHash != null && !expectedStageHash.isEmpty()
                && !expectedStageHash.equals(stageHash)) {
            throw new IllegalStateException("scene_runtime_core_stage_hash_mismatch_" + stageHash);
        }
        addAssetHash(MEADOW_GRASS_MANIFEST);
        addAssetHash(MEADOW_GRASS_TRANSFORMS);
        addAssetHash(MEADOW_SKY);
        bindSourceClean(stageData, stageHash);
        finishMeadowVegetation();
        if (context != null) {
            context.apply(viewer.getCamera(), viewer.getView(), controller);
            if (environmentHost instanceof FilamentEnvironmentOutput) {
                ((FilamentEnvironmentOutput)environmentHost)
                    .configureReferenceContext(context);
            }
        }
    }

    public void bindPreparedMeadow(PreparedMeadow prepared) throws Exception {
        if (prepared == null || !SolumProjectScenePolicy.PROJECT_STAGE_SHA256.equals(prepared.stageHash))
            throw new IllegalStateException("MEADOW_PREFETCH_PROOF_REJECTED");
        assetHashes.put(MEADOW_GRASS_MANIFEST, prepared.grassManifestHash);
        assetHashes.put(MEADOW_GRASS_TRANSFORMS, prepared.grassTransformsHash);
        assetHashes.put(MEADOW_SKY, prepared.skyHash);
        bindSourceClean(prepared.stage.duplicate(), prepared.stageHash);
    }

    private void bindSourceClean(ByteBuffer stageData, String stageHash) throws Exception {
        if (initialized) {
            releaseP3PhysicsLab();
            releaseP2PhysicsFixtureProof();
            releaseVegetation();
            viewer.destroyModel();
            initialized = false;
        }
        assetHashes.put(SolumProjectScenePolicy.PROJECT_STAGE_ASSET, stageHash);

        controller.setCelestialOnlyMode(true);
        viewer.loadModelGlb(stageData.duplicate());
        configureSourceCleanLighting();
        adapter.bindStage(viewer.getAsset());
        adapter.setRuntimeActive(true, "device_twin_shared_source_clean_stage");
        sceneRevision++;
        initialized = true;
        meadowVegetationPending = true;
        status = "SOURCE_CLEAN_STAGE_BOUND_VEGETATION_PENDING";
    }

    public void finishMeadowVegetation() {
        if (!initialized || !meadowVegetationPending)
            throw new IllegalStateException("MEADOW_VEGETATION_STAGE_NOT_PREPARED");
        replaceVegetationInternal(
            SOURCE_TEXTURE_TIER,
            SolumPremiumGrassRenderer.RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1,
            SolumPremiumGrassRenderer.GeometryMode
                .SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1,
            SolumPremiumGrassRenderer.CandidateResidencyProfile.NONE);
        if (!vegetation.isReady()
                || vegetation.getInstanceCount() != 21_207
                || vegetation.getFlowerInstanceCount() != 5_512) {
            String reason = vegetation.getStatus();
            releaseVegetation();
            meadowVegetationPending = false;
            status = "SOURCE_CLEAN_STAGE_READY_VEGETATION_REJECTED";
            throw new IllegalStateException("scene_runtime_core_vegetation_not_ready_" + reason);
        }
        meadowVegetationPending = false;
        status = "SOURCE_CLEAN_READY_STAGE_ENVIRONMENT_CLOUD_VEGETATION";
    }

    public FrameResult renderFrame(
            long frameTimeNanos,
            float deltaSeconds,
            int surfaceWidth,
            int surfaceHeight,
            FrameHooks hooks) {
        updateEnvironment(deltaSeconds);
        return renderPreparedFrame(
            frameTimeNanos, surfaceWidth, surfaceHeight, hooks);
    }

    public SolumEnvironmentState updateEnvironment(float deltaSeconds) {
        if (!initialized) throw new IllegalStateException("scene_runtime_core_not_initialized");
        final Camera camera = viewer.getCamera();
        float[] cameraPosition = camera.getPosition(new float[3]);
        controller.setCameraPosition(
            cameraPosition[0], cameraPosition[1], cameraPosition[2]);
        pendingEnvironmentState = adapter.update(deltaSeconds);
        if (environmentHost instanceof FilamentEnvironmentOutput) {
            ((FilamentEnvironmentOutput)environmentHost).applyPost(pendingEnvironmentState);
        }
        return pendingEnvironmentState;
    }

    public FrameResult renderPreparedFrame(
            long frameTimeNanos,
            int surfaceWidth,
            int surfaceHeight,
            FrameHooks hooks) {
        if (!initialized) throw new IllegalStateException("scene_runtime_core_not_initialized");
        final FrameHooks safeHooks = hooks == null ? new FrameHooks() { } : hooks;
        final SolumEnvironmentState state = pendingEnvironmentState == null
            ? updateEnvironment(0.0f) : pendingEnvironmentState;
        final long nextPresentedIdentity = presentedFrames + 1L;
        cloudComplete = true;
        boolean presented = viewer.render(
            frameTimeNanos,
            new SolumFilamentFrameViewer.AcceptedFrameWork() {
                @Override public void render(Renderer renderer) {
                    adapter.setCloudPresentedFrameIdentity(nextPresentedIdentity);
                    if (p2PhysicsFixtureGroup != null) {
                        p2PhysicsFixtureGroup.advanceInsideAcceptedFrame(frameTimeNanos);
                    }
                    if (p3PhysicsLabFixtureGroup != null) {
                        p3PhysicsLabFixtureGroup.advanceInsideAcceptedFrame(frameTimeNanos);
                    }
                    cloudComplete = adapter.renderEnvironmentInsideAcceptedFrame(
                        surfaceWidth, surfaceHeight);
                    safeHooks.beforeMain(renderer, state);
                }

                @Override public void renderAfterMain(Renderer renderer) {
                    adapter.renderSunLensFlareAfterMain(renderer);
                    safeHooks.afterMain(renderer, state);
                }
            });
        frameIndex++;
        pendingEnvironmentState = null;
        if (presented) {
            presentedFrames++;
            adapter.updateVfxAfterPresentedFrame(state);
            safeHooks.afterPresented(state);
        }
        status = presented
            ? cloudComplete ? "PRESENTED_FULL_SOURCE_CLEAN" : "PRESENTED_CLOUD_PARTIAL"
            : "FRAME_NOT_ADMITTED";
        return new FrameResult(presented, cloudComplete, frameIndex, state);
    }

    public SolumFrameContext captureFrameContext(
            String codeId, String fixtureId, float requestedRenderScale,
            long frameTimeNanos) throws Exception {
        SolumFrameContext context = SolumFrameContext.capture(
            viewer.getCamera(), viewer.getView(), controller,
            codeId, fixtureId, requestedRenderScale, frameTimeNanos,
            frameIndex, sceneRevision, assetHashes);
        if (environmentHost instanceof FilamentEnvironmentOutput) {
            ((FilamentEnvironmentOutput)environmentHost)
                .appendReferenceInputs(context);
        }
        context.renderOutputState.put("calibrationPose", calibrationPoseStatus);
        return context;
    }

    public JSONObject getAssetHashes() {
        return assetHashes;
    }

    public SolumFilamentEnvironmentAdapter getEnvironmentAdapter() { return adapter; }
    /**
     * Explicit P2 proof switch, intentionally not a gameplay control. The fixture owns no
     * renderable or Scene membership; an unavailable JNI backend leaves SOURCE untouched.
     */
    public SolumP2PhysicsFixtureGroup.Readback activateP2PhysicsFixtureProof(long frameTimeNanos) {
        if (!initialized) throw new IllegalStateException("p2_fixture_requires_initialized_runtime");
        if (p2PhysicsFixtureGroup == null) {
            p2PhysicsFixtureGroup = new SolumP2PhysicsFixtureGroup(viewer.getEngine());
        }
        return p2PhysicsFixtureGroup.activate(frameTimeNanos);
    }
    public SolumP2PhysicsFixtureGroup.Readback getP2PhysicsFixtureReadback() {
        return p2PhysicsFixtureGroup == null ? null : p2PhysicsFixtureGroup.readback();
    }
    public void releaseP2PhysicsFixtureProof() {
        if (p2PhysicsFixtureGroup == null) return;
        p2PhysicsFixtureGroup.close();
        p2PhysicsFixtureGroup = null;
    }

    /** Visible P3 lab controls. No imported scene or gameplay entity is registered with Jolt. */
    public SolumP3PhysicsLabFixtureGroup.Readback spawnP3PhysicsLab(long frameTimeNanos) {
        // P2 and P3 are two presentations of the same bounded fixture proof, never simultaneous.
        releaseP2PhysicsFixtureProof();
        if (p3PhysicsLabFixtureGroup == null) {
            p3PhysicsLabFixtureGroup = new SolumP3PhysicsLabFixtureGroup(
                assets, viewer.getEngine(), viewer.getScene(),
                p3PhysicsLabX, p3PhysicsLabGroundY, p3PhysicsLabZ, p3PhysicsLabScenario);
        }
        SolumP3PhysicsLabFixtureGroup.Readback result=p3PhysicsLabFixtureGroup.spawn(frameTimeNanos);
        if(result.spawned)notifyPhysicsAuthoringChanged();return result;
    }
    public SolumP3PhysicsLabFixtureGroup.Readback toggleP3PhysicsLabRun(long frameTimeNanos) {
        if (p3PhysicsLabFixtureGroup == null) return spawnP3PhysicsLab(frameTimeNanos);
        return p3PhysicsLabFixtureGroup.toggleRun(frameTimeNanos);
    }
    public SolumP3PhysicsLabFixtureGroup.Readback resetP3PhysicsLab(long frameTimeNanos) {
        if (p3PhysicsLabFixtureGroup == null) return spawnP3PhysicsLab(frameTimeNanos);
        SolumP3PhysicsLabFixtureGroup.Readback result=p3PhysicsLabFixtureGroup.reset(frameTimeNanos);
        notifyPhysicsAuthoringChanged();return result;
    }
    public SolumP3PhysicsLabFixtureGroup.Readback cycleP3PhysicsLabMatter(long frameTimeNanos) {
        if (p3PhysicsLabFixtureGroup == null) {
            p3PhysicsLabFixtureGroup = new SolumP3PhysicsLabFixtureGroup(
                assets, viewer.getEngine(), viewer.getScene(),
                p3PhysicsLabX, p3PhysicsLabGroundY, p3PhysicsLabZ, p3PhysicsLabScenario);
        }
        SolumP3PhysicsLabFixtureGroup.Readback result=p3PhysicsLabFixtureGroup.cycleProfile(frameTimeNanos);
        if(!result.running)notifyPhysicsAuthoringChanged();return result;
    }
    public SolumP3PhysicsLabFixtureGroup.Readback toggleP3PhysicsLabDebug() {
        if(p3PhysicsLabFixtureGroup==null)return null;
        SolumP3PhysicsLabFixtureGroup.Readback result=p3PhysicsLabFixtureGroup.toggleDebug();
        notifyPhysicsAuthoringChanged();return result;
    }
    public SolumP3PhysicsLabFixtureGroup.Readback getP3PhysicsLabReadback() {
        return p3PhysicsLabFixtureGroup == null ? null : p3PhysicsLabFixtureGroup.readback();
    }
    /** A different authored scenario is a release/recreate boundary, never a live Jolt mutation. */
    public SolumP3PhysicsLabFixtureGroup.Readback spawnP3PhysicsLabScenario(
            SolumP3PhysicsLabFixtureGroup.Scenario scenario,long now){
        if(scenario==null)throw new IllegalArgumentException("p3_scenario_missing");
        if(p3PhysicsLabFixtureGroup!=null&&p3PhysicsLabFixtureGroup.readback().running)
            throw new IllegalStateException("PHYSICS_SCENARIO_CHANGE_REQUIRES_PAUSE");
        SolumP3PhysicsLabFixtureGroup candidate=new SolumP3PhysicsLabFixtureGroup(
            assets,viewer.getEngine(),viewer.getScene(),p3PhysicsLabX,p3PhysicsLabGroundY,p3PhysicsLabZ,scenario);
        SolumP3PhysicsLabFixtureGroup.Readback result=candidate.spawn(now);
        if(!result.spawned){candidate.close();return result;}
        SolumP3PhysicsLabFixtureGroup previous=p3PhysicsLabFixtureGroup;
        releaseP2PhysicsFixtureProof();p3PhysicsLabFixtureGroup=candidate;p3PhysicsLabScenario=scenario;
        if(previous!=null)previous.close();notifyPhysicsAuthoringChanged();return result;
    }
    public void setP3PhysicsLabScenario(SolumP3PhysicsLabFixtureGroup.Scenario scenario) {
        if (scenario == null) throw new IllegalArgumentException("p3_scenario_missing");
        if (scenario == p3PhysicsLabScenario) return;
        releaseP3PhysicsLab();
        p3PhysicsLabScenario = scenario;
        notifyPhysicsAuthoringChanged();
    }
    public void setP3PhysicsLabAnchor(float x, float groundY, float z) {
        if (!Float.isFinite(x) || !Float.isFinite(groundY) || !Float.isFinite(z)) {
            throw new IllegalArgumentException("p3_physics_lab_anchor_invalid");
        }
        if (Float.floatToIntBits(x) == Float.floatToIntBits(p3PhysicsLabX)
                && Float.floatToIntBits(groundY) == Float.floatToIntBits(p3PhysicsLabGroundY)
                && Float.floatToIntBits(z) == Float.floatToIntBits(p3PhysicsLabZ)) return;
        releaseP3PhysicsLab();
        p3PhysicsLabX = x;
        p3PhysicsLabGroundY = groundY;
        p3PhysicsLabZ = z;
        notifyPhysicsAuthoringChanged();
    }
    /** Legacy Activity rendering calls this from its accepted-frame callback; never before it. */
    public void advanceP3PhysicsLabInsideAcceptedFrame(long frameTimeNanos) {
        if (p3PhysicsLabFixtureGroup != null) {
            p3PhysicsLabFixtureGroup.advanceInsideAcceptedFrame(frameTimeNanos);
        }
    }
    public void releaseP3PhysicsLab() {
        if (p3PhysicsLabFixtureGroup == null) return;
        p3PhysicsLabFixtureGroup.close();
        p3PhysicsLabFixtureGroup = null;
        notifyPhysicsAuthoringChanged();
    }
    public SolumPremiumGrassRenderer getVegetation() { return vegetation; }
    public boolean ownsVegetation(SolumPremiumGrassRenderer candidate) {
        return candidate != null && candidate == vegetation;
    }
    public long getVegetationGeneration() { return vegetationGeneration; }

    /**
     * Rebuilds the single shared vegetation owner without transferring Scene lifetime back to
     * Activity. Candidate policy remains owned by the existing renderer; this method only makes
     * create/release transactional for both SOURCE and diagnostic residency.
     */
    public SolumPremiumGrassRenderer replaceVegetation(
            int textureTier,
            SolumPremiumGrassRenderer.RuntimeMaterialTier materialTier,
            SolumPremiumGrassRenderer.GeometryMode geometryMode,
            boolean candidateResidencyRequested) {
        return replaceVegetation(
            textureTier, materialTier, geometryMode,
            candidateResidencyRequested
                ? SolumPremiumGrassRenderer.CandidateResidencyProfile.ALL
                : SolumPremiumGrassRenderer.CandidateResidencyProfile.NONE);
    }

    public SolumPremiumGrassRenderer replaceVegetation(
            int textureTier,
            SolumPremiumGrassRenderer.RuntimeMaterialTier materialTier,
            SolumPremiumGrassRenderer.GeometryMode geometryMode,
            SolumPremiumGrassRenderer.CandidateResidencyProfile residencyProfile) {
        if (!initialized) {
            throw new IllegalStateException("scene_runtime_core_not_initialized");
        }
        replaceVegetationInternal(
            textureTier, materialTier, geometryMode, residencyProfile);
        return vegetation;
    }

    public void releaseVegetation() {
        if (vegetation == null) return;
        try {
            vegetation.release();
        } finally {
            vegetation = null;
            vegetationGeneration++;
        }
    }
    public SolumEnvironmentController getController() { return controller; }
    public SolumFilamentFrameViewer getViewer() { return viewer; }
    public String getStatus() { return status; }
    public String getLightingStatus() { return lightingStatus; }
    public String getCalibrationPoseStatus() { return calibrationPoseStatus; }
    public boolean isInitialized() { return initialized; }
    public long getSceneRevision() { return sceneRevision; }
    public long getPresentedFrames() { return presentedFrames; }
    public String getEnvironmentOutputStatus() {
        return environmentHost instanceof FilamentEnvironmentOutput
            ? ((FilamentEnvironmentOutput)environmentHost).getStatus()
            : "PLATFORM_OUTPUT_FACADE";
    }
    public boolean ownsSharedFilamentOutput() { return ownsEnvironmentHost; }
    public JSONObject ownershipReadback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("runtimeId", RUNTIME_ID);
        out.put("stageOwner", "SolumSceneRuntimeCore");
        out.put("vegetationOwner", "SolumSceneRuntimeCore");
        out.put("environmentStateOwner", "SolumEnvironmentController");
        out.put("environmentApplyOwner", "SolumFilamentEnvironmentAdapter");
        out.put("environmentOutputOwner", ownsEnvironmentHost
            ? "SolumSceneRuntimeCore.FilamentEnvironmentOutput"
            : "PLATFORM_FILAMENT_OUTPUT_FACADE");
        out.put("cloudSchedulingOwner", "SolumSceneRuntimeCore");
        out.put("lightingOwner", "SolumSceneRuntimeCore+SolumFilamentEnvironmentAdapter");
        out.put("frameOrderOwner", "SolumSceneRuntimeCore");
        out.put("cameraContractOwner", "SolumFrameContext");
        out.put("p2PhysicsFixture", p2PhysicsFixtureGroup == null
            ? "OFF_SOURCE_UNCHANGED" : p2PhysicsFixtureGroup.readback().status);
        out.put("p3PhysicsLab", p3PhysicsLabFixtureGroup == null
            ? "OFF_SOURCE_UNCHANGED" : p3PhysicsLabFixtureGroup.readback().status);
        out.put("vegetationGeneration", vegetationGeneration);
        out.put("initialized", initialized);
        out.put("sceneRevision", sceneRevision);
        out.put("lightingStatus", lightingStatus);
        out.put("calibrationPoseStatus", calibrationPoseStatus);
        return out;
    }

    /** Deterministic full-stage pose used only by the bounded Device Twin calibration. */
    public boolean applyDeterministicCalibrationPose() {
        if (!initialized || viewer.getAnimator() == null) {
            calibrationPoseStatus = "UNAVAILABLE_STAGE_OR_ANIMATOR";
            return false;
        }
        int count = viewer.getAnimator().getAnimationCount();
        if (count <= 0) {
            calibrationPoseStatus = "NO_ANIMATION_STATIC_STAGE";
            return true;
        }
        try {
            viewer.getAnimator().applyAnimation(0, 0.0f);
            viewer.getAnimator().updateBoneMatrices();
            calibrationPoseStatus = "ANIMATION_0_TIME_0_APPLIED";
            return true;
        } catch (Throwable error) {
            calibrationPoseStatus = "FAILED_" + error.getClass().getSimpleName();
            return false;
        }
    }

    public void release() {
        deactivateSourceScene();
        adapter.release();
        if (ownsEnvironmentHost && environmentHost instanceof FilamentEnvironmentOutput) {
            ((FilamentEnvironmentOutput)environmentHost).release();
        }
        status = "RELEASED";
    }

    public void deactivateSourceScene() {
        releaseP3PhysicsLab();
        releaseP2PhysicsFixtureProof();
        releaseVegetation();
        pendingEnvironmentState = null;
        meadowVegetationPending = false;
        initialized = false;
        status = "SOURCE_SCENE_INACTIVE";
    }

    public static ByteBuffer readAsset(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING)) {
            return SolumDirectAssetBuffer.read(input, input.available());
        }
    }

    private void addAssetHash(String path) throws Exception {
        assetHashes.put(path, sha256(readAsset(assets, path)));
    }

    private void replaceVegetationInternal(
            int textureTier,
            SolumPremiumGrassRenderer.RuntimeMaterialTier materialTier,
            SolumPremiumGrassRenderer.GeometryMode geometryMode,
            SolumPremiumGrassRenderer.CandidateResidencyProfile residencyProfile) {
        releaseVegetation();
        SolumPremiumGrassRenderer replacement = new SolumPremiumGrassRenderer(
            assets, viewer.getEngine(), viewer.getScene(), viewer.getView(),
            textureTier, materialTier, geometryMode, residencyProfile);
        vegetation = replacement;
        vegetationGeneration++;
        try {
            replacement.initialize();
        } catch (RuntimeException | Error error) {
            releaseVegetation();
            throw error;
        }
    }

    /** Exact accepted UDS source-light/shadow owner shared by Activity and headless replay. */
    private void configureSourceCleanLighting() {
        Engine engine = viewer.getEngine();
        int lightEntity = viewer.getLight();
        LightManager manager = engine.getLightManager();
        try {
            manager.destroy(lightEntity);
            LightManager.ShadowOptions options = new LightManager.ShadowOptions();
            options.mapSize = 2048;
            options.shadowCascades = 3;
            options.cascadeSplitPositions = new float[] {0.10f, 0.30f, 0.58f};
            options.constantBias = 0.0006f;
            options.normalBias = 0.80f;
            options.shadowNearHint = 0.25f;
            options.shadowFarHint = 45.0f;
            options.stable = true;
            options.screenSpaceContactShadows = false;
            new LightManager.Builder(LightManager.Type.SUN)
                .castShadows(true)
                .shadowOptions(options)
                .color(0.98f, 0.92f, 0.82f)
                .intensity(25.0f)
                .direction(0.0f, -1.0f, 0.0f)
                .build(engine, lightEntity);
            lightingStatus = "SOURCE_CLEAN_UDS_SUN_2048_CASCADES_3_STABLE";
        } catch (Throwable error) {
            lightingStatus = "FAILED_SOURCE_CLEAN_LIGHT_"
                + error.getClass().getSimpleName();
            if (!manager.hasComponent(lightEntity)) {
                new LightManager.Builder(LightManager.Type.SUN)
                    .castShadows(true)
                    .intensity(25.0f)
                    .direction(0.0f, -1.0f, 0.0f)
                    .build(engine, lightEntity);
            }
            throw new IllegalStateException(lightingStatus, error);
        }
    }

    private static String sha256(ByteBuffer source) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        ByteBuffer input = source.asReadOnlyBuffer();
        byte[] chunk = new byte[Math.min(64 * 1024, Math.max(1, input.remaining()))];
        while (input.hasRemaining()) {
            int count = Math.min(chunk.length, input.remaining());
            input.get(chunk, 0, count);
            digest.update(chunk, 0, count);
        }
        StringBuilder out = new StringBuilder(64);
        for (byte value : digest.digest()) {
            out.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return out.toString();
    }

    /** Shared public-Filament IBL/post output used by the headless runtime. */
    public static final class FilamentEnvironmentOutput
            implements SolumFilamentEnvironmentAdapter.Host {
        private static final String IBL_ROOT = "env/p63/p63_";
        private final AssetManager assets;
        private final Engine engine;
        private final com.google.android.filament.Scene scene;
        private final Renderer renderer;
        private final View view;
        private final List<Texture> textures = new ArrayList<>();
        private IndirectLight indirectLight;
        private Skybox skybox;
        private Texture reflections;
        private ColorGrading colorGrading;
        private String slot = "none";
        private long preparedRevision = Long.MIN_VALUE;
        private long diffuseRevision = Long.MIN_VALUE;
        private long postRevision = Long.MIN_VALUE;
        private float ambientFallbackIntensity = 1.0f;
        private String colorGradingQuality = "LOW";
        private String toneMapping = "ACES";
        private float colorExposure;
        private float colorSaturation = 1.0f;
        private float colorTemperature;
        private float colorTint;
        private float configuredPostContrast = Float.NaN;
        private float configuredPostGain = Float.NaN;
        private float configuredPostGamma = Float.NaN;
        private long configuredPostRevision = Long.MIN_VALUE;
        private JSONObject configuredOutputState = new JSONObject();
        private String status = "CREATED";

        public FilamentEnvironmentOutput(
                AssetManager assets, Engine engine,
                com.google.android.filament.Scene scene,
                Renderer renderer, View view) {
            this.assets = assets;
            this.engine = engine;
            this.scene = scene;
            this.renderer = renderer;
            this.view = view;
            createFallback();
        }

        @Override public void applyPreparedIbl(
                String requestedSlot, long revision, float intensity, float blend) {
            String next = requestedSlot == null || requestedSlot.isEmpty()
                ? "day" : requestedSlot;
            try {
                if (!next.equals(slot) || revision != preparedRevision) {
                    loadHdr(next);
                    slot = next;
                    preparedRevision = revision;
                    diffuseRevision = Long.MIN_VALUE;
                }
                if (indirectLight != null && diffuseRevision == Long.MIN_VALUE) {
                    indirectLight.setIntensity(clamp(intensity * blend, 0.0f, 2.0f));
                }
                status = "PREPARED_IBL_" + next;
            } catch (Throwable error) {
                status = "PREPARED_IBL_FAILED_" + error.getClass().getSimpleName();
                if (indirectLight == null || skybox == null) createFallback();
            }
        }

        @Override public boolean applyDynamicDiffuseIrradiance(
                long revision, float[] irradiance, float intensity) {
            int bands = com.solum.engine.environment.p63.SolumDynamicDiffuseIrradiance
                .bandsFor(irradiance);
            if (bands == 0 || reflections == null) return false;
            if (revision == diffuseRevision && indirectLight != null) return true;
            try {
                IndirectLight replacement = new IndirectLight.Builder()
                    .reflections(reflections)
                    .irradiance(bands, irradiance)
                    .intensity(clamp(intensity, 0.0f, 2.0f))
                    .build(engine);
                scene.setIndirectLight(replacement);
                if (indirectLight != null) engine.destroyIndirectLight(indirectLight);
                indirectLight = replacement;
                diffuseRevision = revision;
                status = "DYNAMIC_DIFFUSE_BANDS_" + bands;
                return true;
            } catch (Throwable error) {
                status = "DYNAMIC_DIFFUSE_FAILED_" + error.getClass().getSimpleName();
                return false;
            }
        }

        @Override public void applyCelestialOldIblScale(float scale) {
            if (indirectLight != null) {
                indirectLight.setIntensity(clamp(
                    ambientFallbackIntensity * scale, 0.0f, 1000.0f));
            }
        }

        @Override public void applyEnvironmentSkyColor(
                float red, float green, float blue, float lightningFlash) {
            float flash = clamp(lightningFlash * 0.12f, 0.0f, 0.12f);
            float[] color = {
                clamp(red + flash, 0.0f, 1.0f),
                clamp(green + flash, 0.0f, 1.0f),
                clamp(blue + flash, 0.0f, 1.0f), 1.0f};
            if (skybox != null && reflections == null) skybox.setColor(color);
            Renderer.ClearOptions clear = renderer.getClearOptions();
            clear.clear = true;
            clear.discard = true;
            clear.clearColor = color;
            renderer.setClearOptions(clear);
        }

        @Override public void onEnvironmentAdapterStatus(String adapterStatus) {
            status = adapterStatus == null ? "UNKNOWN" : adapterStatus;
        }

        public void applyPost(SolumEnvironmentState state) {
            if (state == null || state.effective == null
                    || state.effective.postStateRevision == postRevision) return;
            if (colorGrading != null) {
                view.setColorGrading(null);
                engine.destroyColorGrading(colorGrading);
            }
            float postContrast = Float.isFinite(configuredPostContrast)
                ? configuredPostContrast : state.effective.postContrast;
            float postGain = Float.isFinite(configuredPostGain)
                ? configuredPostGain : state.effective.postGain;
            float postGamma = Float.isFinite(configuredPostGamma)
                ? configuredPostGamma : state.effective.postGamma;
            float[] gain = {postGain, postGain, postGain};
            float[] offset = {0.0f, 0.0f, 0.0f};
            float[] gamma = {postGamma, postGamma, postGamma};
            ColorGrading.QualityLevel quality;
            ColorGrading.ToneMapping mapping;
            try { quality = ColorGrading.QualityLevel.valueOf(colorGradingQuality); }
            catch (Throwable ignored) { quality = ColorGrading.QualityLevel.LOW; }
            try { mapping = ColorGrading.ToneMapping.valueOf(toneMapping); }
            catch (Throwable ignored) { mapping = ColorGrading.ToneMapping.ACES; }
            colorGrading = new ColorGrading.Builder()
                .quality(quality)
                .toneMapping(mapping)
                .exposure(colorExposure)
                .whiteBalance(colorTemperature, colorTint)
                .contrast(postContrast)
                .saturation(colorSaturation)
                .slopeOffsetPower(gain, offset, gamma)
                .build(engine);
            view.setColorGrading(colorGrading);
            JSONObject bloomJson = configuredOutputState.optJSONObject("bloom");
            if (bloomJson == null) {
                View.BloomOptions bloom = view.getBloomOptions();
                bloom.enabled = state.effective.postBloom > 0.0f;
                bloom.threshold = true;
                bloom.strength = clamp(
                    state.effective.postBloom / 30.0f, 0.0f, 1.0f);
                bloom.highlight = SolumCelestialControlState
                    .FILAMENT_UDS_BLOOM_HIGHLIGHT_LIMIT;
                bloom.levels = 6;
                bloom.resolution = 384;
                view.setBloomOptions(bloom);
            } else {
                applyBloomOptions(bloomJson);
            }
            postRevision = state.effective.postStateRevision;
        }

        /** Applies the exact non-state View inputs captured from the APK presentation owner. */
        public void configureReferenceContext(SolumFrameContext context) {
            if (context == null || context.renderOutputState == null) return;
            try {
                configuredOutputState = new JSONObject(
                    context.renderOutputState.toString());
                ambientFallbackIntensity = finite(
                    configuredOutputState.optDouble(
                        "ambientFallbackIntensity", ambientFallbackIntensity),
                    ambientFallbackIntensity);
                colorGradingQuality = configuredOutputState.optString(
                    "colorGradingQuality", colorGradingQuality);
                toneMapping = configuredOutputState.optString(
                    "toneMapping", toneMapping);
                colorExposure = finite(configuredOutputState.optDouble(
                    "colorExposure", colorExposure), colorExposure);
                colorSaturation = finite(configuredOutputState.optDouble(
                    "colorSaturation", colorSaturation), colorSaturation);
                colorTemperature = finite(configuredOutputState.optDouble(
                    "colorTemperature", colorTemperature), colorTemperature);
                colorTint = finite(configuredOutputState.optDouble(
                    "colorTint", colorTint), colorTint);
                configuredPostContrast = optionalFloat(
                    configuredOutputState, "postContrast");
                configuredPostGain = optionalFloat(
                    configuredOutputState, "postGain");
                configuredPostGamma = optionalFloat(
                    configuredOutputState, "postGamma");
                configuredPostRevision = configuredOutputState.optLong(
                    "postStateRevisionInput", Long.MIN_VALUE);
                applyViewOutputOptions(configuredOutputState);
                postRevision = Long.MIN_VALUE;
                status = "APK_REFERENCE_OUTPUT_CONFIGURED";
            } catch (Throwable error) {
                throw new IllegalStateException(
                    "device_twin_output_context_invalid", error);
            }
        }

        public void appendReferenceInputs(SolumFrameContext context) throws Exception {
            if (context == null) return;
            JSONObject output = context.renderOutputState;
            output.put("outputContract", configuredOutputState.optString(
                "outputContract", "APK_ACCEPTED_FILAMENT_PRESENTATION_V1"));
            output.put("ambientFallbackIntensity", ambientFallbackIntensity);
            output.put("colorGradingQuality", colorGradingQuality);
            output.put("toneMapping", toneMapping);
            output.put("colorExposure", colorExposure);
            output.put("colorSaturation", colorSaturation);
            output.put("colorTemperature", colorTemperature);
            output.put("colorTint", colorTint);
            copyConfiguredKey(output, "shadowingEnabled");
            copyConfiguredKey(output, "shadowType");
            copyConfiguredKey(output, "screenSpaceRefractionEnabled");
            copyConfiguredKey(output, "shadowHistoryMode");
            if (Float.isFinite(configuredPostContrast)) {
                output.put("postContrast", configuredPostContrast);
                output.put("postGain", configuredPostGain);
                output.put("postGamma", configuredPostGamma);
                output.put("postStateRevisionInput", configuredPostRevision);
            }
        }

        public String getStatus() { return status; }

        public void release() {
            scene.setIndirectLight(null);
            scene.setSkybox(null);
            if (colorGrading != null) engine.destroyColorGrading(colorGrading);
            if (indirectLight != null) engine.destroyIndirectLight(indirectLight);
            if (skybox != null) engine.destroySkybox(skybox);
            for (Texture texture : textures) {
                try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
            }
            textures.clear();
            colorGrading = null;
            indirectLight = null;
            skybox = null;
            reflections = null;
        }

        private void createFallback() {
            if (indirectLight == null) {
                indirectLight = new IndirectLight.Builder()
                    .intensity(ambientFallbackIntensity).build(engine);
                scene.setIndirectLight(indirectLight);
            }
            if (skybox == null) {
                skybox = new Skybox.Builder()
                    .color(0.12f, 0.28f, 0.58f, 1.0f).showSun(true).build(engine);
                scene.setSkybox(skybox);
            }
            status = "PROCEDURAL_FAIL_CLOSED";
        }

        private void loadHdr(String requestedSlot) throws Exception {
            ByteBuffer data = readAsset(assets, IBL_ROOT + requestedSlot + ".hdr");
            Texture hdr = HDRLoader.INSTANCE.createTexture(engine, data, new HDRLoader.Options());
            if (hdr == null) throw new IllegalStateException("hdr_texture_missing");
            IBLPrefilterContext context = new IBLPrefilterContext(engine);
            IBLPrefilterContext.EquirectangularToCubemap equirect =
                new IBLPrefilterContext.EquirectangularToCubemap(context);
            IBLPrefilterContext.SpecularFilter specular =
                new IBLPrefilterContext.SpecularFilter(context);
            try {
                Texture cubemap = equirect.run(hdr);
                Texture filtered = cubemap == null ? null : specular.run(cubemap);
                if (cubemap == null || filtered == null) {
                    throw new IllegalStateException("hdr_prefilter_failed");
                }
                IndirectLight replacement = new IndirectLight.Builder()
                    .reflections(filtered).intensity(ambientFallbackIntensity).build(engine);
                Skybox replacementSky = new Skybox.Builder()
                    .environment(cubemap).showSun(true).intensity(1000.0f).build(engine);
                scene.setIndirectLight(replacement);
                scene.setSkybox(replacementSky);
                if (indirectLight != null) engine.destroyIndirectLight(indirectLight);
                if (skybox != null) engine.destroySkybox(skybox);
                indirectLight = replacement;
                skybox = replacementSky;
                reflections = filtered;
                textures.add(hdr);
                textures.add(cubemap);
                textures.add(filtered);
            } finally {
                specular.destroy();
                equirect.destroy();
                context.destroy();
            }
        }

        private static float clamp(float value, float min, float max) {
            if (!Float.isFinite(value)) return min;
            return Math.max(min, Math.min(max, value));
        }

        private void applyViewOutputOptions(JSONObject output) throws Exception {
            String hdr = output.optString("hdrColorBufferQuality", "");
            if (!hdr.isEmpty()) {
                View.RenderQuality quality = view.getRenderQuality();
                quality.hdrColorBuffer = View.QualityLevel.valueOf(hdr);
                view.setRenderQuality(quality);
            }
            JSONObject aoJson = output.optJSONObject("ambientOcclusionOptions");
            if (aoJson != null) applyAmbientOcclusionOptions(aoJson);
            JSONObject vignetteJson = output.optJSONObject("vignette");
            if (vignetteJson != null) applyVignetteOptions(vignetteJson);
            JSONObject bloomJson = output.optJSONObject("bloom");
            if (bloomJson != null) applyBloomOptions(bloomJson);
            if (output.has("shadowingEnabled")) {
                view.setShadowingEnabled(output.optBoolean("shadowingEnabled", true));
            }
            try {
                String shadowType = output.optString("shadowType", "");
                if (!shadowType.isEmpty()) {
                    view.setShadowType(View.ShadowType.valueOf(shadowType));
                }
            } catch (Throwable ignored) { }
            if (output.has("screenSpaceRefractionEnabled")) {
                view.setScreenSpaceRefractionEnabled(output.optBoolean(
                    "screenSpaceRefractionEnabled", false));
            }
            String history = output.optString("shadowHistoryMode", "SOURCE");
            if (!"SOURCE".equals(history)) {
                throw new IllegalStateException(
                    "device_twin_shadow_history_not_source_" + history);
            }
        }

        private void copyConfiguredKey(JSONObject output, String key) throws Exception {
            if (configuredOutputState.has(key)) {
                output.put(key, configuredOutputState.opt(key));
            }
        }

        private void applyBloomOptions(JSONObject json) {
            View.BloomOptions bloom = view.getBloomOptions();
            bloom.enabled = json.optBoolean("enabled", bloom.enabled);
            bloom.strength = finite(json.optDouble("strength", bloom.strength), bloom.strength);
            bloom.resolution = json.optInt("resolution", bloom.resolution);
            bloom.levels = json.optInt("levels", bloom.levels);
            try {
                bloom.blendMode = View.BloomOptions.BlendMode.valueOf(
                    json.optString("blendMode", bloom.blendMode.name()));
            } catch (Throwable ignored) { }
            bloom.threshold = json.optBoolean("threshold", bloom.threshold);
            bloom.highlight = finite(json.optDouble("highlight", bloom.highlight), bloom.highlight);
            try {
                bloom.quality = View.QualityLevel.valueOf(
                    json.optString("quality", bloom.quality.name()));
            } catch (Throwable ignored) { }
            bloom.lensFlare = json.optBoolean("lensFlare", bloom.lensFlare);
            bloom.starburst = json.optBoolean("starburst", bloom.starburst);
            bloom.chromaticAberration = finite(json.optDouble(
                "chromaticAberration", bloom.chromaticAberration),
                bloom.chromaticAberration);
            bloom.ghostCount = json.optInt("ghostCount", bloom.ghostCount);
            bloom.ghostSpacing = finite(json.optDouble(
                "ghostSpacing", bloom.ghostSpacing), bloom.ghostSpacing);
            bloom.ghostThreshold = finite(json.optDouble(
                "ghostThreshold", bloom.ghostThreshold), bloom.ghostThreshold);
            bloom.haloThickness = finite(json.optDouble(
                "haloThickness", bloom.haloThickness), bloom.haloThickness);
            bloom.haloRadius = finite(json.optDouble(
                "haloRadius", bloom.haloRadius), bloom.haloRadius);
            bloom.haloThreshold = finite(json.optDouble(
                "haloThreshold", bloom.haloThreshold), bloom.haloThreshold);
            view.setBloomOptions(bloom);
        }

        private void applyVignetteOptions(JSONObject json) throws Exception {
            View.VignetteOptions vignette = view.getVignetteOptions();
            vignette.enabled = json.optBoolean("enabled", vignette.enabled);
            vignette.midPoint = finite(json.optDouble(
                "midPoint", vignette.midPoint), vignette.midPoint);
            vignette.roundness = finite(json.optDouble(
                "roundness", vignette.roundness), vignette.roundness);
            vignette.feather = finite(json.optDouble(
                "feather", vignette.feather), vignette.feather);
            org.json.JSONArray color = json.optJSONArray("color");
            if (color != null && color.length() == vignette.color.length) {
                for (int index = 0; index < vignette.color.length; index++) {
                    vignette.color[index] = (float)color.getDouble(index);
                }
            }
            view.setVignetteOptions(vignette);
        }

        private void applyAmbientOcclusionOptions(JSONObject json) throws Exception {
            View.AmbientOcclusionOptions ao = view.getAmbientOcclusionOptions();
            ao.enabled = json.optBoolean("enabled", ao.enabled);
            try {
                ao.aoType = View.AmbientOcclusionOptions.AmbientOcclusionType.valueOf(
                    json.optString("aoType", ao.aoType.name()));
            } catch (Throwable ignored) { }
            ao.radius = finite(json.optDouble("radius", ao.radius), ao.radius);
            ao.power = finite(json.optDouble("power", ao.power), ao.power);
            ao.bias = finite(json.optDouble("bias", ao.bias), ao.bias);
            ao.resolution = finite(json.optDouble("resolution", ao.resolution), ao.resolution);
            ao.intensity = finite(json.optDouble("intensity", ao.intensity), ao.intensity);
            ao.bilateralThreshold = finite(json.optDouble(
                "bilateralThreshold", ao.bilateralThreshold), ao.bilateralThreshold);
            try { ao.quality = View.QualityLevel.valueOf(
                json.optString("quality", ao.quality.name())); }
            catch (Throwable ignored) { }
            try { ao.lowPassFilter = View.QualityLevel.valueOf(
                json.optString("lowPassFilter", ao.lowPassFilter.name())); }
            catch (Throwable ignored) { }
            try { ao.upsampling = View.QualityLevel.valueOf(
                json.optString("upsampling", ao.upsampling.name())); }
            catch (Throwable ignored) { }
            ao.bentNormals = json.optBoolean("bentNormals", ao.bentNormals);
            ao.minHorizonAngleRad = finite(json.optDouble(
                "minHorizonAngleRad", ao.minHorizonAngleRad), ao.minHorizonAngleRad);
            ao.ssctEnabled = json.optBoolean("ssctEnabled", ao.ssctEnabled);
            ao.ssctLightConeRad = finite(json.optDouble(
                "ssctLightConeRad", ao.ssctLightConeRad), ao.ssctLightConeRad);
            ao.ssctShadowDistance = finite(json.optDouble(
                "ssctShadowDistance", ao.ssctShadowDistance), ao.ssctShadowDistance);
            ao.ssctContactDistanceMax = finite(json.optDouble(
                "ssctContactDistanceMax", ao.ssctContactDistanceMax),
                ao.ssctContactDistanceMax);
            ao.ssctIntensity = finite(json.optDouble(
                "ssctIntensity", ao.ssctIntensity), ao.ssctIntensity);
            org.json.JSONArray direction = json.optJSONArray("ssctLightDirection");
            if (direction != null && direction.length() == ao.ssctLightDirection.length) {
                for (int index = 0; index < ao.ssctLightDirection.length; index++) {
                    ao.ssctLightDirection[index] = (float)direction.getDouble(index);
                }
            }
            ao.ssctDepthBias = finite(json.optDouble(
                "ssctDepthBias", ao.ssctDepthBias), ao.ssctDepthBias);
            ao.ssctDepthSlopeBias = finite(json.optDouble(
                "ssctDepthSlopeBias", ao.ssctDepthSlopeBias), ao.ssctDepthSlopeBias);
            ao.ssctSampleCount = json.optInt("ssctSampleCount", ao.ssctSampleCount);
            ao.ssctRayCount = json.optInt("ssctRayCount", ao.ssctRayCount);
            ao.gtaoSampleSliceCount = json.optInt(
                "gtaoSampleSliceCount", ao.gtaoSampleSliceCount);
            ao.gtaoSampleStepsPerSlice = json.optInt(
                "gtaoSampleStepsPerSlice", ao.gtaoSampleStepsPerSlice);
            ao.gtaoThicknessHeuristic = finite(json.optDouble(
                "gtaoThicknessHeuristic", ao.gtaoThicknessHeuristic),
                ao.gtaoThicknessHeuristic);
            ao.gtaoUseVisibilityBitmasks = json.optBoolean(
                "gtaoUseVisibilityBitmasks", ao.gtaoUseVisibilityBitmasks);
            ao.gtaoConstThickness = finite(json.optDouble(
                "gtaoConstThickness", ao.gtaoConstThickness), ao.gtaoConstThickness);
            ao.gtaoLinearThickness = json.optBoolean(
                "gtaoLinearThickness", ao.gtaoLinearThickness);
            view.setAmbientOcclusionOptions(ao);
        }

        private static float optionalFloat(JSONObject json, String key) {
            return json.has(key) ? finite(json.optDouble(key, Double.NaN), Float.NaN)
                : Float.NaN;
        }

        private static float finite(double value, float fallback) {
            return Double.isFinite(value) ? (float)value : fallback;
        }
    }
}
