/*
 * Copyright (C) 2020 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package com.solum.engine.render;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.Looper;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.SurfaceView;

import com.google.android.filament.Box;
import com.google.android.filament.Camera;
import com.google.android.filament.Colors;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Fence;
import com.google.android.filament.LightManager;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.SwapChain;
import com.google.android.filament.SwapChainFlags;
import com.google.android.filament.Texture;
import com.google.android.filament.Texture.PixelBufferDescriptor;
import com.google.android.filament.TransformManager;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.google.android.filament.android.DisplayHelper;
import com.google.android.filament.android.UiHelper;
import com.google.android.filament.gltfio.Animator;
import com.google.android.filament.gltfio.AssetLoader;
import com.google.android.filament.gltfio.FilamentAsset;
import com.google.android.filament.gltfio.FilamentInstance;
import com.google.android.filament.gltfio.MaterialProvider;
import com.google.android.filament.gltfio.ResourceLoader;
import com.google.android.filament.gltfio.UbershaderProvider;
import com.google.android.filament.utils.Float3;
import com.google.android.filament.utils.GestureDetector;
import com.google.android.filament.utils.Manipulator;
import com.solum.engine.render.field.SolumFieldStructuralMappingV1;

import java.nio.Buffer;
import java.nio.ByteBuffer;

import kotlin.Unit;
import kotlin.jvm.functions.Function1;

/**
 * SOLUM-owned fork of Filament 1.71.4 {@code ModelViewer}'s frame and resource lifecycle.
 *
 * <p>The upstream viewer is intentionally a convenience class and hides its SwapChain and
 * ResourceLoader. That prevents SOLUM from placing its offscreen Cloud views between the same
 * accepted {@link Renderer#beginFrame} / {@link Renderer#endFrame} pair as the main scene. The
 * former workaround called {@code renderStandaloneView} before every main-frame attempt, so GPU
 * work continued even when beginFrame rejected 94% of the main frames.</p>
 *
 * <p>This class preserves the pinned upstream v1.71.4 lifecycle and exposes one narrow hook that
 * executes only after beginFrame succeeds and before the main View. It does not change quality,
 * resources, camera math, glTF loading or presentation semantics.</p>
 *
 * <p>Upstream source:
 * {@code android/filament-utils-android/.../ModelViewer.kt}, tag {@code v1.71.4}.</p>
 */
public final class SolumFilamentFrameViewer {
    private static final float NEAR_PLANE = 0.05f;
    private static final float FAR_PLANE = 1000.0f;
    private static final int READY_RENDERABLE_BATCH = 128;

    /** Work that must share the already accepted Filament frame with the main View. */
    public interface AcceptedFrameWork {
        void render(Renderer renderer);

        /** Optional output work that must run after the main View and before the shared endFrame. */
        default void renderAfterMain(Renderer renderer) { }
    }

    private final Engine engine;
    private final UiHelper uiHelper;
    private final Renderer renderer;
    private final SolumFilamentGpuProfilerBridge gpuProfilerBridge;
    private final Scene scene;
    private final Camera camera;
    private final View view;
    private final int light;
    private final int cameraEntity;
    private final MaterialProvider materialProvider;
    private final AssetLoader assetLoader;
    private final ResourceLoader resourceLoader;
    private final int[] readyRenderables = new int[READY_RENDERABLE_BATCH];
    private final float[] cameraEye = new float[3];
    private final float[] cameraTarget = new float[3];
    private final float[] cameraUp = new float[3];

    private final SurfaceView surfaceView;
    private final DisplayHelper displayHelper;
    private final boolean headless;
    private Manipulator cameraManipulator;
    private GestureDetector gestureDetector;
    private SwapChain swapChain;
    private FilamentAsset asset;
    /** Small independent gameplay-lab geometry; the character/vehicles stay in the source asset. */
    private FilamentAsset gameplayLabOverlayAsset;
    private int[] suppressedSourceEntities = new int[0];
    private String gameplayLabOverlayStatus = "NOT_LOADED";
    private Animator animator;
    /** Separately owned so Gate 0 can destroy all optimization instances without source asset. */
    private FilamentAsset unifiedFieldAsset;
    private FilamentInstance unifiedFieldInstance;
    private FilamentInstance unifiedFieldFallbackInstance;
    private long unifiedFieldCloneCreateCount;
    private long assetLifecycleCounter;
    private long sourceAssetGeneration;
    private long unifiedFieldAssetGeneration;
    private EntityOrdinalSignature[] sourceEntityOrdinalSignatures =
        new EntityOrdinalSignature[0];
    private SolumFieldStructuralMappingV1.Capture sourceFieldStructuralCapture;
    private SolumFieldStructuralMappingV1.Result unifiedFieldStructuralMapping;
    private SolumFieldStructuralMappingV1.Result lastUnifiedFieldStructuralMapping;
    private boolean unifiedFieldPositionalContractValid;
    private String unifiedFieldPositionalContractReason = "SOURCE_NOT_CAPTURED";
    private String unifiedFieldLifecycleStatus = "SOURCE_CLEAN_NOT_CREATED";
    private Texture indirectLightCubemap;
    private Texture skyboxCubemap;
    private Function1<? super Bitmap, Unit> debugFrameCallback;
    private boolean normalizeSkinningWeights = true;
    private float cameraFocalLength = 28.0f;
    private float cameraNear = NEAR_PLANE;
    private float cameraFar = FAR_PLANE;
    private boolean destroyed;
    private long beginFrameAcceptedCount;
    private long beginFrameRejectedCount;
    private long acceptedFrameWorkCount;

    /**
     * Stable glTF-node structure captured before SOURCE root / PLAY / animation mutations.
     * Float-bearing values are retained separately so the two freshly-created candidate
     * instances can prove mutual transform identity with the same bounded tolerance as the
     * production runtime contract. SOURCE local transforms are not immutable after load:
     * unit-cube placement, PLAY and animation may legitimately change them.
     */
    private static final class EntityOrdinalSignature {
        final boolean hasTransform;
        final boolean hasRenderable;
        final int parentOrdinal;
        final float[] localTransform;
        final int primitiveCount;
        final int instanceCount;
        final int morphTargetCount;
        final float[] boundsCenter;
        final float[] boundsHalfExtent;
        final long[] primitiveAttributes;

        EntityOrdinalSignature(boolean hasTransform, boolean hasRenderable,
                int parentOrdinal, float[] localTransform, int primitiveCount,
                int instanceCount, int morphTargetCount, float[] boundsCenter,
                float[] boundsHalfExtent, long[] primitiveAttributes) {
            this.hasTransform = hasTransform;
            this.hasRenderable = hasRenderable;
            this.parentOrdinal = parentOrdinal;
            this.localTransform = localTransform;
            this.primitiveCount = primitiveCount;
            this.instanceCount = instanceCount;
            this.morphTargetCount = morphTargetCount;
            this.boundsCenter = boundsCenter;
            this.boundsHalfExtent = boundsHalfExtent;
            this.primitiveAttributes = primitiveAttributes;
        }
    }
    private long renderedFrameCount;
    private long lastAsyncUpdateLoadNs;
    private long lastPopulateSceneNs;
    private long lastBeginFrameNs;
    private long lastAcceptedFrameWorkNs;
    private long lastMainRenderSubmitNs;
    private long lastPostMainWorkNs;
    private long lastEndFrameNs;
    // Disposable Probe Pack V1 oracle. Default stays exact SOURCE behavior.
    private boolean probeAssetGeometryVisible = true;
    private boolean sourceContactShadows = true;
    private int probeAssetGeometryEntityCount;
    private String probeAssetGeometryStatus = "SOURCE_VISIBLE";

    public SolumFilamentFrameViewer(
            SurfaceView surfaceView,
            Engine engine,
            UiHelper uiHelper,
            Manipulator manipulator) {
        this(surfaceView, engine, uiHelper, manipulator, 0, 0, false);
    }

    /**
     * Creates the same SOLUM-owned glTF/resource/frame runtime with a readable offscreen
     * swapchain. This is the only Device Twin platform boundary: scene loading, resource
     * finalization and accepted-frame ordering remain the exact production implementation.
     */
    public SolumFilamentFrameViewer(Engine engine, int width, int height) {
        this(null, engine, null, null, width, height, true);
    }

    /** Adopt an existing material-function provider before native gltfio loads
     * the original geometry. No cloned mesh, skin or additional renderer.
     * Provider/material destruction remains owned by this viewer after assets. */
    public SolumFilamentFrameViewer(Engine engine, int width, int height, MaterialProvider provider) {
        this(null, engine, null, null, width, height, true, provider);
    }

    private SolumFilamentFrameViewer(
            SurfaceView surfaceView,
            Engine engine,
            UiHelper uiHelper,
            Manipulator manipulator,
            int headlessWidth,
            int headlessHeight,
            boolean headless) {
        this(surfaceView, engine, uiHelper, manipulator, headlessWidth, headlessHeight, headless, null);
    }

    private SolumFilamentFrameViewer(
            SurfaceView surfaceView, Engine engine, UiHelper uiHelper, Manipulator manipulator,
            int headlessWidth, int headlessHeight, boolean headless, MaterialProvider provider) {
        if (engine == null || (!headless && (surfaceView == null || uiHelper == null))) {
            throw new IllegalArgumentException("solum_frame_viewer_dependencies_missing");
        }
        if (headless && (headlessWidth <= 0 || headlessHeight <= 0)) {
            throw new IllegalArgumentException("solum_frame_viewer_headless_extent_invalid");
        }
        this.surfaceView = surfaceView;
        this.engine = engine;
        this.uiHelper = uiHelper;
        this.headless = headless;
        renderer = engine.createRenderer();
        gpuProfilerBridge = new SolumFilamentGpuProfilerBridge(renderer);
        scene = engine.createScene();
        cameraEntity = EntityManager.get().create();
        camera = engine.createCamera(cameraEntity);
        camera.setExposure(16.0f, 1.0f / 125.0f, 100.0f);
        view = engine.createView();
        // Native Filament defaults a new View to OPAQUE, but its Android Java cache starts null
        // until the setter is called. Establish one explicit owner so capability probes observe
        // the same truth as the native renderer. This is output-identical to the native default.
        view.setBlendMode(View.BlendMode.OPAQUE);
        view.setName("SOLUM_MainScene");
        view.setScene(scene);
        view.setCamera(camera);

        materialProvider = provider == null ? new UbershaderProvider(engine) : provider;
        assetLoader = new AssetLoader(engine, materialProvider, EntityManager.get());
        resourceLoader = new ResourceLoader(engine, normalizeSkinningWeights);

        light = EntityManager.get().create();
        float[] daylight = Colors.cct(6500.0f);
        new LightManager.Builder(LightManager.Type.SUN)
            .color(daylight[0], daylight[1], daylight[2])
            .intensity(100_000.0f)
            .direction(0.0f, -1.0f, 0.0f)
            .castShadows(true)
            .build(engine, light);
        scene.addEntity(light);

        cameraManipulator = manipulator;
        gestureDetector = manipulator == null
            ? null : new GestureDetector(surfaceView, manipulator);
        if (headless) {
            displayHelper = null;
            swapChain = engine.createSwapChain(
                headlessWidth, headlessHeight, SwapChainFlags.CONFIG_READABLE);
            if (swapChain == null) {
                throw new IllegalStateException("solum_frame_viewer_headless_swapchain_failed");
            }
            view.setViewport(new Viewport(0, 0, headlessWidth, headlessHeight));
            updateCameraProjection();
        } else {
            displayHelper = new DisplayHelper(surfaceView.getContext());
            uiHelper.setRenderCallback(new SurfaceCallback());
            uiHelper.attachTo(surfaceView);
            surfaceView.addOnAttachStateChangeListener(
                new android.view.View.OnAttachStateChangeListener() {
                    @Override public void onViewAttachedToWindow(android.view.View view) { }
                    @Override public void onViewDetachedFromWindow(android.view.View view) {
                        destroy();
                    }
                });
        }
    }

    public Engine getEngine() { return engine; }
    public FilamentAsset getAsset() { return asset; }
    public Animator getAnimator() { return animator; }
    public FilamentInstance getUnifiedFieldInstance() { return unifiedFieldInstance; }
    public FilamentInstance getUnifiedFieldFallbackInstance() {
        return unifiedFieldFallbackInstance;
    }
    public long getUnifiedFieldCloneCreateCount() { return unifiedFieldCloneCreateCount; }
    public long getSourceAssetGeneration() { return sourceAssetGeneration; }
    public long getUnifiedFieldAssetGeneration() { return unifiedFieldAssetGeneration; }
    public boolean isUnifiedFieldPositionalContractValid() {
        return unifiedFieldPositionalContractValid;
    }
    public String getUnifiedFieldPositionalContractReason() {
        return unifiedFieldPositionalContractReason;
    }
    public int[] getUnifiedFieldPrimaryEntitiesBySourceOrdinal() {
        return unifiedFieldStructuralMapping == null ? new int[0]
            : unifiedFieldStructuralMapping.primaryEntitiesBySourceOrdinal();
    }
    public int[] getUnifiedFieldFallbackEntitiesBySourceOrdinal() {
        return unifiedFieldStructuralMapping == null ? new int[0]
            : unifiedFieldStructuralMapping.fallbackEntitiesBySourceOrdinal();
    }
    public String getUnifiedFieldStructuralMappingJson() {
        SolumFieldStructuralMappingV1.Result truth = unifiedFieldStructuralMapping == null
            ? lastUnifiedFieldStructuralMapping : unifiedFieldStructuralMapping;
        return truth == null ? "{\"schema\":\"solum.field.structural_mapping/v1\","
            + "\"reason\":\"NOT_ATTEMPTED\"}" : truth.toJson().toString();
    }
    public int getUnifiedFieldResidentCount() {
        return unifiedFieldAsset == null ? 0
            : (unifiedFieldInstance == null ? 0 : 1)
                + (unifiedFieldFallbackInstance == null ? 0 : 1);
    }
    public int getUnifiedFieldEntityCount() {
        return unifiedFieldAsset == null ? 0 : unifiedFieldAsset.getEntities().length;
    }
    public String getUnifiedFieldLifecycleStatus() { return unifiedFieldLifecycleStatus; }
    public float getProgress() { return resourceLoader.asyncGetLoadProgress(); }
    public Scene getScene() { return scene; }
    public View getView() { return view; }
    public Camera getCamera() { return camera; }
    public Renderer getRenderer() { return renderer; }
    public SwapChain getSwapChain() { return swapChain; }
    public boolean isHeadless() { return headless; }
    public String startFilamentGpuProfiler(int maxSampledFrames, int samplePeriod) {
        return gpuProfilerBridge.start(maxSampledFrames, samplePeriod);
    }
    public SolumFilamentGpuProfilerBridge.Snapshot stopFilamentGpuProfiler() {
        return gpuProfilerBridge.stopAndSnapshot();
    }
    public String getFilamentGpuProfilerStatus() {
        return gpuProfilerBridge.getStatus();
    }
    public int getLight() { return light; }
    public Texture getIndirectLightCubemap() { return indirectLightCubemap; }
    // Must be set before source asset population; default preserves existing editor behavior.
    public void setSourceContactShadows(boolean enabled) { sourceContactShadows = enabled; }
    public void setIndirectLightCubemap(Texture value) { indirectLightCubemap = value; }
    public Texture getSkyboxCubemap() { return skyboxCubemap; }
    public void setSkyboxCubemap(Texture value) { skyboxCubemap = value; }
    public boolean getNormalizeSkinningWeights() { return normalizeSkinningWeights; }
    public void setNormalizeSkinningWeights(boolean value) { normalizeSkinningWeights = value; }
    public long getBeginFrameAcceptedCount() { return beginFrameAcceptedCount; }
    public long getBeginFrameRejectedCount() { return beginFrameRejectedCount; }
    public long getAcceptedFrameWorkCount() { return acceptedFrameWorkCount; }
    public long getRenderedFrameCount() { return renderedFrameCount; }
    public long getLastAsyncUpdateLoadNs() { return lastAsyncUpdateLoadNs; }
    public long getLastPopulateSceneNs() { return lastPopulateSceneNs; }
    public long getLastBeginFrameNs() { return lastBeginFrameNs; }
    public long getLastAcceptedFrameWorkNs() { return lastAcceptedFrameWorkNs; }
    public long getLastMainRenderSubmitNs() { return lastMainRenderSubmitNs; }
    public long getLastPostMainWorkNs() { return lastPostMainWorkNs; }
    public long getLastEndFrameNs() { return lastEndFrameNs; }

    public void setCameraManipulatorOwner(Manipulator owner) {
        cameraManipulator = owner;
        gestureDetector = owner == null || surfaceView == null
            ? null : new GestureDetector(surfaceView, owner);
    }

    public void loadModelGlb(Buffer buffer) {
        destroyModel();
        asset = assetLoader.createAsset(buffer);
        if (asset == null) {
            throw new IllegalArgumentException("gltfio_binary_asset_create_failed");
        }
        resourceLoader.asyncBeginLoad(asset);
        animator = asset.getInstance().getAnimator();
        sourceAssetGeneration = ++assetLifecycleCounter;
        captureSourceEntityOrdinalSignatures();
        asset.releaseSourceData();
        unifiedFieldLifecycleStatus = "SOURCE_CLEAN_NOT_CREATED";
    }

    /** Loads one deterministic map overlay without cloning the 143 MiB character source GLB. */
    public void loadGameplayLabOverlayGlb(Buffer buffer) {
        destroyGameplayLabOverlay();
        if (asset == null || buffer == null || !buffer.hasRemaining()) {
            gameplayLabOverlayStatus = "LOAD_REJECTED_SOURCE_OR_BUFFER_MISSING";
            throw new IllegalStateException(gameplayLabOverlayStatus);
        }
        gameplayLabOverlayAsset = assetLoader.createAsset(buffer);
        if (gameplayLabOverlayAsset == null) {
            gameplayLabOverlayStatus = "LOAD_FAILED_GLTFIO_CREATE_ASSET";
            throw new IllegalArgumentException(gameplayLabOverlayStatus);
        }
        resourceLoader.asyncBeginLoad(gameplayLabOverlayAsset);
        gameplayLabOverlayAsset.releaseSourceData();
        gameplayLabOverlayStatus = "LOADING";
    }

    public void destroyGameplayLabOverlay() {
        if (gameplayLabOverlayAsset == null) {
            gameplayLabOverlayStatus = "NOT_LOADED";
            return;
        }
        if (resourceLoader.asyncGetLoadProgress() < 0.9999f) {
            resourceLoader.asyncCancelLoad();
        }
        scene.removeEntities(gameplayLabOverlayAsset.getEntities());
        assetLoader.destroyAsset(gameplayLabOverlayAsset);
        gameplayLabOverlayAsset = null;
        gameplayLabOverlayStatus = "NOT_LOADED";
    }

    /** Scene membership switch only; source entities and their animation state remain alive. */
    public int setSourceRenderablesVisibleByName(String[] names, boolean visible) {
        if (asset == null || names == null) return 0;
        int[] changed = new int[names.length];
        int count = 0;
        for (String name : names) {
            int entity = asset.getFirstEntityByName(name);
            if (entity == 0) continue;
            changed[count++] = entity;
            if (visible) scene.addEntity(entity);
            else scene.removeEntity(entity);
        }
        if (visible) {
            suppressedSourceEntities = new int[0];
        } else {
            suppressedSourceEntities = new int[count];
            System.arraycopy(changed, 0, suppressedSourceEntities, 0, count);
        }
        return count;
    }

    public String getGameplayLabOverlayStatus() { return gameplayLabOverlayStatus; }
    /** Stable narrow access for the canonical Coliseum authoring adapter. */
    public FilamentAsset getGameplayLabOverlayAsset() { return gameplayLabOverlayAsset; }
    public int getGameplayLabOverlayEntityCount() {
        return gameplayLabOverlayAsset == null ? 0
            : gameplayLabOverlayAsset.getEntities().length;
    }

    public void loadModelGltf(
            Buffer buffer,
            Function1<? super String, ? extends Buffer> callback) {
        destroyModel();
        asset = assetLoader.createAsset(buffer);
        if (asset == null) {
            throw new IllegalArgumentException("gltfio_json_asset_create_failed");
        }
        for (String uri : asset.getResourceUris()) {
            Buffer resource = callback == null ? null : callback.invoke(uri);
            if (resource == null) {
                assetLoader.destroyAsset(asset);
                asset = null;
                return;
            }
            resourceLoader.addResourceData(uri, resource);
        }
        resourceLoader.asyncBeginLoad(asset);
        animator = asset.getInstance().getAnimator();
        sourceAssetGeneration = ++assetLifecycleCounter;
        captureSourceEntityOrdinalSignatures();
        asset.releaseSourceData();
        unifiedFieldLifecycleStatus = "SOURCE_CLEAN_EXTERNAL_GLTF_NO_CANDIDATES";
    }

    /** Creates the two exact glTF optimization instances only after an explicit non-SOURCE request. */
    public boolean beginUnifiedFieldInstanceLoad(
            Buffer glb, String sourceSha256, String candidateSha256) {
        if (asset == null || glb == null) {
            unifiedFieldLifecycleStatus = "CREATE_REJECTED_SOURCE_OR_BUFFER_MISSING";
            return false;
        }
        if (unifiedFieldAsset != null) return true;
        FilamentAsset candidateAsset = null;
        try {
            candidateAsset = assetLoader.createAsset(glb);
            if (candidateAsset == null) {
                unifiedFieldLifecycleStatus = "CREATE_FAILED_SECONDARY_ASSET";
                return false;
            }
            FilamentInstance primary = candidateAsset.getInstance();
            FilamentInstance fallback = assetLoader.createInstance(candidateAsset);
            if (primary == null || fallback == null) {
                assetLoader.destroyAsset(candidateAsset);
                unifiedFieldLifecycleStatus = "CREATE_FAILED_INSTANCE";
                return false;
            }
            long candidateGeneration = assetLifecycleCounter + 1L;
            SolumFieldStructuralMappingV1.Result structuralMapping =
                SolumFieldStructuralMappingV1.map(
                    sourceFieldStructuralCapture, engine, primary, fallback,
                    candidateGeneration, candidateGeneration,
                    sourceSha256, candidateSha256);
            lastUnifiedFieldStructuralMapping = structuralMapping;
            if (!structuralMapping.createValid()) {
                assetLoader.destroyAsset(candidateAsset);
                unifiedFieldPositionalContractValid = false;
                unifiedFieldPositionalContractReason = structuralMapping.reason();
                unifiedFieldLifecycleStatus = "CREATE_REJECTED_"
                    + structuralMapping.reason();
                return false;
            }
            unifiedFieldAsset = candidateAsset;
            unifiedFieldInstance = primary;
            unifiedFieldFallbackInstance = fallback;
            unifiedFieldStructuralMapping = structuralMapping;
            unifiedFieldCloneCreateCount += 2L;
            unifiedFieldAssetGeneration = ++assetLifecycleCounter;
            unifiedFieldPositionalContractValid = true;
            unifiedFieldPositionalContractReason = structuralMapping.reason();
            resourceLoader.asyncBeginLoad(candidateAsset);
            candidateAsset.releaseSourceData();
            unifiedFieldLifecycleStatus = "LOADING_TWO_OPTIMIZATION_INSTANCES_"
                + structuralMapping.classification();
            return true;
        } catch (Throwable error) {
            if (candidateAsset != null && candidateAsset != unifiedFieldAsset) {
                try { assetLoader.destroyAsset(candidateAsset); } catch (Throwable ignored) { }
            }
            unifiedFieldAsset = null;
            unifiedFieldInstance = null;
            unifiedFieldFallbackInstance = null;
            unifiedFieldStructuralMapping = null;
            unifiedFieldAssetGeneration = 0L;
            unifiedFieldPositionalContractValid = false;
            unifiedFieldLifecycleStatus = "CREATE_FAILED_"
                + error.getClass().getSimpleName();
            return false;
        }
    }

    public boolean areUnifiedFieldInstancesReady() {
        if (unifiedFieldAsset == null || unifiedFieldInstance == null
                || unifiedFieldFallbackInstance == null) return false;
        boolean ready = resourceLoader.asyncGetLoadProgress() >= 0.9999f;
        if (ready) unifiedFieldLifecycleStatus = "RESIDENT_DORMANT_READY";
        return ready;
    }

    /** Captures ordinal identity before SOURCE root/PLAY/animation transforms can mutate it. */
    private void captureSourceEntityOrdinalSignatures() {
        if (asset == null || asset.getInstance() == null) {
            sourceEntityOrdinalSignatures = new EntityOrdinalSignature[0];
            unifiedFieldPositionalContractValid = false;
            unifiedFieldPositionalContractReason = "SOURCE_INSTANCE_MISSING";
            return;
        }
        int[] entities = asset.getInstance().getEntities();
        sourceEntityOrdinalSignatures = entityOrdinalSignatures(entities);
        sourceFieldStructuralCapture = SolumFieldStructuralMappingV1.capture(
            engine, asset.getInstance(), sourceAssetGeneration);
        unifiedFieldPositionalContractValid = false;
        unifiedFieldPositionalContractReason = sourceEntityOrdinalSignatures.length == 0
            ? "SOURCE_SIGNATURE_EMPTY" : "SOURCE_SIGNATURE_CAPTURED";
    }

    private String validateCandidateEntityOrdinalSignatures(
            FilamentInstance primary, FilamentInstance fallback) {
        if (primary == null || fallback == null) return "CANDIDATE_INSTANCE_MISSING";
        EntityOrdinalSignature[] primarySignatures =
            entityOrdinalSignatures(primary.getEntities());
        EntityOrdinalSignature[] fallbackSignatures =
            entityOrdinalSignatures(fallback.getEntities());
        if (sourceEntityOrdinalSignatures.length == 0) return "SOURCE_SIGNATURE_MISSING";
        if (primarySignatures.length != sourceEntityOrdinalSignatures.length
                || fallbackSignatures.length != sourceEntityOrdinalSignatures.length) {
            return "POSITIONAL_ENTITY_COUNT_MISMATCH";
        }
        for (int ordinal = 0; ordinal < sourceEntityOrdinalSignatures.length; ordinal++) {
            String primaryMismatch = entityOrdinalStructureMismatch(
                sourceEntityOrdinalSignatures[ordinal], primarySignatures[ordinal]);
            if (!"OK".equals(primaryMismatch)) return
                "PRIMARY_POSITIONAL_SIGNATURE_MISMATCH_AT_" + ordinal + "_"
                    + primaryMismatch;
            String fallbackMismatch = entityOrdinalStructureMismatch(
                sourceEntityOrdinalSignatures[ordinal], fallbackSignatures[ordinal]);
            if (!"OK".equals(fallbackMismatch)) return
                "FALLBACK_POSITIONAL_SIGNATURE_MISMATCH_AT_" + ordinal + "_"
                    + fallbackMismatch;
            // SOURCE may already own unit-cube / PLAY / animation transforms. The invariant
            // needed for positional joins is that both new candidate instances start from the
            // same local transform; current SOURCE world parity is checked after sync by
            // SolumUnifiedFieldRuntimeV1.
            if (primarySignatures[ordinal].hasTransform && !sameFloatVector(
                    primarySignatures[ordinal].localTransform,
                    fallbackSignatures[ordinal].localTransform, 1.0e-4f)) {
                return "CANDIDATE_LOCAL_TRANSFORM_MISMATCH_AT_" + ordinal;
            }
        }
        return "OK";
    }

    private EntityOrdinalSignature[] entityOrdinalSignatures(int[] entities) {
        if (entities == null) return new EntityOrdinalSignature[0];
        EntityOrdinalSignature[] signatures = new EntityOrdinalSignature[entities.length];
        TransformManager tm = engine.getTransformManager();
        RenderableManager rm = engine.getRenderableManager();
        for (int ordinal = 0; ordinal < entities.length; ordinal++) {
            int entity = entities[ordinal];
            boolean hasTransform = tm.hasComponent(entity);
            boolean hasRenderable = rm.hasComponent(entity);
            int parentOrdinal = -1;
            float[] localTransform = new float[0];
            if (hasTransform) {
                int transform = tm.getInstance(entity);
                parentOrdinal = entityOrdinal(tm.getParent(transform), entities);
                localTransform = new float[16];
                tm.getTransform(transform, localTransform);
            }
            int primitiveCount = 0;
            int instanceCount = 0;
            int morphTargetCount = 0;
            float[] boundsCenter = new float[0];
            float[] boundsHalfExtent = new float[0];
            long[] primitiveAttributes = new long[0];
            if (hasRenderable) {
                int renderable = rm.getInstance(entity);
                primitiveCount = rm.getPrimitiveCount(renderable);
                instanceCount = rm.getInstanceCount(renderable);
                morphTargetCount = rm.getMorphTargetCount(renderable);
                Box box = rm.getAxisAlignedBoundingBox(renderable, new Box());
                boundsCenter = box.getCenter().clone();
                boundsHalfExtent = box.getHalfExtent().clone();
                primitiveAttributes = new long[primitiveCount];
                for (int primitive = 0; primitive < primitiveCount; primitive++) {
                    long attributes = 0L;
                    for (Object attribute : rm.getEnabledAttributesAt(
                            renderable, primitive)) {
                        attributes += attribute == null ? 0L
                            : 0x9e3779b97f4a7c15L ^ attribute.toString().hashCode();
                    }
                    primitiveAttributes[primitive] = attributes;
                }
            }
            signatures[ordinal] = new EntityOrdinalSignature(
                hasTransform, hasRenderable, parentOrdinal, localTransform,
                primitiveCount, instanceCount, morphTargetCount, boundsCenter,
                boundsHalfExtent, primitiveAttributes);
        }
        return signatures;
    }

    private static String entityOrdinalStructureMismatch(
            EntityOrdinalSignature source, EntityOrdinalSignature candidate) {
        if (source == null || candidate == null) return "SIGNATURE_MISSING";
        if (source.hasTransform != candidate.hasTransform) return "TRANSFORM_COMPONENT";
        if (source.hasRenderable != candidate.hasRenderable) return "RENDERABLE_COMPONENT";
        if (source.parentOrdinal != candidate.parentOrdinal) return "PARENT_ORDINAL";
        if (source.primitiveCount != candidate.primitiveCount) return "PRIMITIVE_COUNT";
        if (source.instanceCount != candidate.instanceCount) return "INSTANCE_COUNT";
        if (source.morphTargetCount != candidate.morphTargetCount) {
            return "MORPH_TARGET_COUNT";
        }
        if (!sameFloatVector(source.boundsCenter, candidate.boundsCenter, 1.0e-4f)) {
            return "LOCAL_BOUNDS_CENTER";
        }
        if (!sameFloatVector(
                source.boundsHalfExtent, candidate.boundsHalfExtent, 1.0e-4f)) {
            return "LOCAL_BOUNDS_EXTENT";
        }
        if (source.primitiveAttributes.length != candidate.primitiveAttributes.length) {
            return "VERTEX_ATTRIBUTE_COUNT";
        }
        for (int primitive = 0; primitive < source.primitiveAttributes.length; primitive++) {
            if (source.primitiveAttributes[primitive]
                    != candidate.primitiveAttributes[primitive]) {
                return "VERTEX_ATTRIBUTES_" + primitive;
            }
        }
        return "OK";
    }

    private static boolean sameFloatVector(float[] left, float[] right, float tolerance) {
        if (left == null || right == null || left.length != right.length) return false;
        for (int index = 0; index < left.length; index++) {
            float scale = Math.max(1.0f,
                Math.max(Math.abs(left[index]), Math.abs(right[index])));
            if (!Float.isFinite(left[index]) || !Float.isFinite(right[index])
                    || Math.abs(left[index] - right[index]) > tolerance * scale) {
                return false;
            }
        }
        return true;
    }

    private static int entityOrdinal(int entity, int[] entities) {
        if (entity == 0) return -1;
        for (int ordinal = 0; ordinal < entities.length; ordinal++) {
            if (entities[ordinal] == entity) return ordinal;
        }
        return -2;
    }

    /** Destroys only the separately owned optimization asset; canonical SOURCE remains alive. */
    public void releaseUnifiedFieldInstances() {
        if (unifiedFieldAsset == null) {
            unifiedFieldInstance = null;
            unifiedFieldFallbackInstance = null;
            unifiedFieldStructuralMapping = null;
            unifiedFieldLifecycleStatus = "SOURCE_CLEAN_NOT_CREATED";
            unifiedFieldAssetGeneration = 0L;
            unifiedFieldPositionalContractValid = false;
            unifiedFieldPositionalContractReason = "SOURCE_CLEAN_NOT_CREATED";
            return;
        }
        if (resourceLoader.asyncGetLoadProgress() < 0.9999f) {
            resourceLoader.asyncCancelLoad();
        }
        try { scene.removeEntities(unifiedFieldAsset.getEntities()); }
        catch (Throwable ignored) { }
        assetLoader.destroyAsset(unifiedFieldAsset);
        unifiedFieldAsset = null;
        unifiedFieldInstance = null;
        unifiedFieldFallbackInstance = null;
        unifiedFieldStructuralMapping = null;
        unifiedFieldAssetGeneration = 0L;
        unifiedFieldPositionalContractValid = false;
        unifiedFieldPositionalContractReason = "SOURCE_RESTORED_ASSET_DESTROYED";
        unifiedFieldLifecycleStatus = "SOURCE_RESTORED_ASSET_DESTROYED";
    }

    public void transformToUnitCube(Float3 centerPoint) {
        if (asset == null) return;
        Float3 requestedCenter = centerPoint == null
            ? new Float3(0.0f, 0.0f, -4.0f) : centerPoint;
        Box bounds = asset.getBoundingBox();
        float[] center = bounds.getCenter();
        float[] halfExtent = bounds.getHalfExtent();
        float maxExtent = 2.0f * Math.max(
            halfExtent[0], Math.max(halfExtent[1], halfExtent[2]));
        if (!(maxExtent > 0.0f) || !Float.isFinite(maxExtent)) {
            throw new IllegalStateException("solum_frame_viewer_invalid_asset_bounds");
        }
        float scale = 2.0f / maxExtent;
        float[] transform = new float[] {
            scale, 0.0f, 0.0f, 0.0f,
            0.0f, scale, 0.0f, 0.0f,
            0.0f, 0.0f, scale, 0.0f,
            requestedCenter.getX() - scale * center[0],
            requestedCenter.getY() - scale * center[1],
            requestedCenter.getZ() - scale * center[2],
            1.0f
        };
        TransformManager transforms = engine.getTransformManager();
        int instance = transforms.getInstance(asset.getRoot());
        if (instance != 0) transforms.setTransform(instance, transform);
    }

    public void destroyModel() {
        resourceLoader.asyncCancelLoad();
        resourceLoader.evictResourceData();
        releaseUnifiedFieldInstances();
        destroyGameplayLabOverlay();
        suppressedSourceEntities = new int[0];
        if (asset == null) return;
        scene.removeEntities(asset.getEntities());
        assetLoader.destroyAsset(asset);
        asset = null;
        sourceAssetGeneration = 0L;
        sourceEntityOrdinalSignatures = new EntityOrdinalSignature[0];
        sourceFieldStructuralCapture = null;
        unifiedFieldPositionalContractValid = false;
        unifiedFieldPositionalContractReason = "SOURCE_DESTROYED";
        animator = null;
        unifiedFieldInstance = null;
        unifiedFieldFallbackInstance = null;
    }

    /** Preserves upstream behavior when no additional accepted-frame work is needed. */
    public boolean render(long frameTimeNanos) {
        return render(frameTimeNanos, null);
    }

    /**
     * Finalizes glTF resources on every callback, then executes all visible GPU work only inside
     * one accepted frame. The hook is never invoked when beginFrame rejects the frame.
     */
    public boolean render(long frameTimeNanos, AcceptedFrameWork acceptedFrameWork) {
        if (destroyed || (!headless && !uiHelper.isReadyToRender()) || swapChain == null) {
            return false;
        }

        lastAsyncUpdateLoadNs = 0L;
        lastPopulateSceneNs = 0L;
        lastBeginFrameNs = 0L;
        lastAcceptedFrameWorkNs = 0L;
        lastMainRenderSubmitNs = 0L;
        lastPostMainWorkNs = 0L;
        lastEndFrameNs = 0L;

        // Exact pinned ModelViewer ordering: these must run even when beginFrame later rejects.
        long operationStartNs = System.nanoTime();
        resourceLoader.asyncUpdateLoad();
        lastAsyncUpdateLoadNs = Math.max(0L, System.nanoTime() - operationStartNs);
        operationStartNs = System.nanoTime();
        populateScene();
        lastPopulateSceneNs = Math.max(0L, System.nanoTime() - operationStartNs);
        if (cameraManipulator != null) {
            cameraManipulator.getLookAt(cameraEye, cameraTarget, cameraUp);
            camera.lookAt(
                cameraEye[0], cameraEye[1], cameraEye[2],
                cameraTarget[0], cameraTarget[1], cameraTarget[2],
                cameraUp[0], cameraUp[1], cameraUp[2]);
        }

        operationStartNs = System.nanoTime();
        boolean accepted = renderer.beginFrame(swapChain, frameTimeNanos);
        lastBeginFrameNs = Math.max(0L, System.nanoTime() - operationStartNs);
        if (!accepted) {
            beginFrameRejectedCount++;
            return false;
        }
        beginFrameAcceptedCount++;
        try {
            if (acceptedFrameWork != null) {
                operationStartNs = System.nanoTime();
                acceptedFrameWork.render(renderer);
                lastAcceptedFrameWorkNs = Math.max(
                    0L, System.nanoTime() - operationStartNs);
                acceptedFrameWorkCount++;
            }
            operationStartNs = System.nanoTime();
            renderer.render(view);
            lastMainRenderSubmitNs = Math.max(0L, System.nanoTime() - operationStartNs);
            if (acceptedFrameWork != null) {
                operationStartNs = System.nanoTime();
                acceptedFrameWork.renderAfterMain(renderer);
                lastPostMainWorkNs = Math.max(0L, System.nanoTime() - operationStartNs);
            }
            renderedFrameCount++;
            captureDebugFrameIfRequested();
        } finally {
            // Filament requires exactly one endFrame after every successful beginFrame.
            operationStartNs = System.nanoTime();
            renderer.endFrame();
            lastEndFrameNs = Math.max(0L, System.nanoTime() - operationStartNs);
        }
        return true;
    }

    public void debugGetNextFrameCallback(
            Function1<? super Bitmap, Unit> callback) {
        debugFrameCallback = callback;
    }

    /**
     * Diagnostic-only geometry ceiling oracle. This never destroys or changes the glTF asset;
     * it only removes/re-adds its renderable entities from the current Scene.
     */
    public void setProbeAssetGeometryVisible(boolean visible) {
        probeAssetGeometryVisible = visible;
        if (asset == null) {
            probeAssetGeometryEntityCount = 0;
            probeAssetGeometryStatus = visible
                ? "SOURCE_VISIBLE_ASSET_PENDING" : "ORACLE_REQUESTED_ASSET_PENDING";
            return;
        }
        int[] entities = asset.getRenderableEntities();
        probeAssetGeometryEntityCount = entities == null ? 0 : entities.length;
        if (entities != null && entities.length > 0) {
            if (visible) scene.addEntities(entities);
            else scene.removeEntities(entities);
        }
        probeAssetGeometryStatus = visible
            ? "SOURCE_VISIBLE_ENTITIES_" + probeAssetGeometryEntityCount
            : "GEOMETRY_ORACLE_REMOVED_ENTITIES_" + probeAssetGeometryEntityCount;
    }

    public boolean isProbeAssetGeometryVisible() {
        return probeAssetGeometryVisible;
    }

    public int getProbeAssetGeometryEntityCount() {
        return probeAssetGeometryEntityCount;
    }

    public String getProbeAssetGeometryStatus() {
        return probeAssetGeometryStatus;
    }

    public void onTouchEvent(MotionEvent event) {
        if (gestureDetector != null) gestureDetector.onTouchEvent(event);
    }

    public void destroy() {
        if (destroyed) return;
        destroyed = true;
        if (uiHelper != null) uiHelper.detach();
        destroyModel();
        assetLoader.destroy();
        materialProvider.destroyMaterials();
        materialProvider.destroy();
        resourceLoader.destroy();
        if (indirectLightCubemap != null) {
            engine.destroyTexture(indirectLightCubemap);
            indirectLightCubemap = null;
        }
        if (skyboxCubemap != null) {
            engine.destroyTexture(skyboxCubemap);
            skyboxCubemap = null;
        }
        engine.destroyEntity(light);
        if (swapChain != null) {
            engine.destroySwapChain(swapChain);
            swapChain = null;
        }
        engine.destroyRenderer(renderer);
        engine.destroyView(view);
        engine.destroyScene(scene);
        engine.destroyCameraComponent(cameraEntity);
        EntityManager.get().destroy(cameraEntity);
        EntityManager.get().destroy(light);
        engine.destroy();
    }

    private void populateScene() {
        if (asset == null) return;
        populateAsset(asset, true);
        if (gameplayLabOverlayAsset != null) {
            populateAsset(gameplayLabOverlayAsset, false);
            gameplayLabOverlayStatus = "RESIDENT_VISIBLE";
        }
    }

    private void populateAsset(FilamentAsset target, boolean source) {
        RenderableManager renderables = engine.getRenderableManager();
        int count;
        while ((count = target.popRenderables(readyRenderables)) != 0) {
            int[] batch = new int[count];
            int accepted = 0;
            for (int index = 0; index < count; index++) {
                int entity = readyRenderables[index];
                if (source && isSuppressedSourceEntity(entity)) continue;
                batch[accepted++] = entity;
                int instance = renderables.getInstance(entity);
                if (instance != 0) {
                    renderables.setScreenSpaceContactShadows(instance, !source || sourceContactShadows);
                }
            }
            if (probeAssetGeometryVisible && accepted > 0) {
                if (accepted == batch.length) scene.addEntities(batch);
                else {
                    int[] compact = new int[accepted];
                    System.arraycopy(batch, 0, compact, 0, accepted);
                    scene.addEntities(compact);
                }
            }
        }
        scene.addEntities(target.getLightEntities());
    }

    private boolean isSuppressedSourceEntity(int entity) {
        for (int suppressed : suppressedSourceEntities) {
            if (suppressed == entity) return true;
        }
        return false;
    }

    private void captureDebugFrameIfRequested() {
        Function1<? super Bitmap, Unit> callback = debugFrameCallback;
        if (callback == null) return;
        Viewport viewport = view.getViewport();
        Bitmap bitmap = Bitmap.createBitmap(
            viewport.width, viewport.height, Bitmap.Config.ARGB_8888);
        ByteBuffer pixels = ByteBuffer.allocateDirect(
            viewport.width * viewport.height * 4);
        Handler handler = new Handler(Looper.getMainLooper());
        PixelBufferDescriptor descriptor = new PixelBufferDescriptor(
            pixels, Texture.Format.RGBA, Texture.Type.UBYTE,
            1, 0, 0, 0, handler, () -> {
                pixels.rewind();
                bitmap.copyPixelsFromBuffer(pixels);
                callback.invoke(bitmap);
            });
        renderer.readPixels(
            viewport.left, viewport.bottom, viewport.width, viewport.height,
            descriptor);
        debugFrameCallback = null;
    }

    private void updateCameraProjection() {
        Viewport viewport = view.getViewport();
        double aspect = viewport.height <= 0
            ? 1.0 : (double)viewport.width / (double)viewport.height;
        camera.setLensProjection(
            cameraFocalLength, aspect, cameraNear, cameraFar);
    }

    private void synchronizePendingFrames() {
        Fence fence = engine.createFence();
        if (fence == null) return;
        fence.wait(Fence.Mode.FLUSH, Fence.WAIT_FOR_EVER);
        engine.destroyFence(fence);
    }

    private final class SurfaceCallback implements UiHelper.RendererCallback {
        @Override
        public void onNativeWindowChanged(Surface surface) {
            if (swapChain != null) engine.destroySwapChain(swapChain);
            swapChain = engine.createSwapChain(surface);
            displayHelper.attach(renderer, surfaceView.getDisplay());
        }

        @Override
        public void onDetachedFromSurface() {
            displayHelper.detach();
            if (swapChain == null) return;
            engine.destroySwapChain(swapChain);
            engine.flushAndWait();
            swapChain = null;
        }

        @Override
        public void onResized(int width, int height) {
            view.setViewport(new Viewport(0, 0, width, height));
            if (cameraManipulator != null) {
                cameraManipulator.setViewport(width, height);
            }
            updateCameraProjection();
            synchronizePendingFrames();
        }
    }
}
