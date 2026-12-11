package com.solum.engine.environment.p63;

import android.content.res.AssetManager;

import com.google.android.filament.Camera;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderTarget;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.VertexBuffer;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.util.Locale;

/**
 * Public-Filament depth-tested scene alpha-mask owner used by celestial post FX.
 *
 * <p>Layer 0 contains stage geometry. Its depth attachment resolves the visible surface while
 * RGBA alpha carries the linearly filterable blocker mask consumed by post FX. Analytic sky,
 * Cloud composite and celestial post FX use layer 1, so they cannot report themselves as opaque
 * Sun blockers. The main ModelViewer view keeps both layers visible.</p>
 */
public final class SolumCelestialVisibilityPass {
    private static final int DOWNSAMPLE = 8;
    private static final int MAX_LONG_EDGE = 256;
    private static final String CLEAR_MATERIAL_ASSET =
        "env/p63/celestial_visibility_clear_mobile.filamat";
    private static final String CLEAR_METHOD =
        "dedicated_scene_fullscreen_far_depth_rgba0_custom_render_target";
    private static final String DEPTH_READBACK_STATUS =
        "UNAVAILABLE_FILAMENT_PUBLIC_READPIXELS_COLOR0_ONLY";

    private final Engine engine;
    private final Scene blockerScene;
    private final View view;
    private final TextureSampler colorSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private final TextureSampler depthSampler = new TextureSampler(
        TextureSampler.MinFilter.NEAREST,
        TextureSampler.MagFilter.NEAREST,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private Texture colorTexture;
    private Texture depthTexture;
    private RenderTarget target;
    private Material clearMaterial;
    private MaterialInstance clearMaterialInstance;
    private VertexBuffer clearVertexBuffer;
    private IndexBuffer clearIndexBuffer;
    private int clearEntity;
    private boolean clearReady;
    private int width;
    private int height;
    private long version;
    private boolean ready;
    private boolean currentFrameValid;
    private boolean readbackPending;
    private String readbackStatus = "not_requested";
    private long readbackVersion;
    private float blockerAlphaMin;
    private float blockerAlphaMean;
    private float blockerAlphaMax;
    private float blockedFraction;
    private int[] blockerEntities = new int[0];
    private int blockerCount;
    private boolean staticBlockers;
    private boolean cameraSnapshotValid;
    private final float[] capturedViewMatrix = new float[16];
    private final double[] capturedProjectionMatrix = new double[16];
    private final float[] currentViewMatrix = new float[16];
    private final double[] currentProjectionMatrix = new double[16];
    private long renderedFrameCount;
    private long exactCameraReuseCount;
    private String status = "created_waiting_for_first_frame";

    public SolumCelestialVisibilityPass(AssetManager assets, Engine engine) {
        if (assets == null || engine == null) {
            throw new IllegalArgumentException("celestial_visibility_dependency_missing");
        }
        this.engine = engine;
        blockerScene = engine.createScene();
        view = engine.createView();
        view.setName("SOLUM_P63_10_CelestialSceneVisibility");
        view.setScene(blockerScene);
        view.setVisibleLayers(0xff, 0x01);
        // The target is a data mask, not a transparent presentation surface. A dedicated opaque
        // far-depth draw writes alpha zero deterministically before stage geometry.
        view.setBlendMode(View.BlendMode.OPAQUE);
        view.setPostProcessingEnabled(false);
        view.setShadowingEnabled(false);
        view.setFrustumCullingEnabled(true);
        view.setSampleCount(1);
        initializeClearRenderable(assets);
    }

    /**
     * Mirrors only stage renderables into the dedicated blocker Scene.
     *
     * <p>Filament Scenes are flat entity containers. An entity may be present once in each
     * independent Scene, so its shared Transform/Renderable components stay authoritative while
     * analytic sky, Clouds, flare and shafts remain absent from this pass.</p>
     */
    public void bindBlockerEntities(int[] entities, boolean staticBlockers) {
        try {
            if (blockerEntities.length > 0) {
                blockerScene.removeEntities(blockerEntities);
            }
        } catch (Throwable error) {
            status = "blocker_unbind_failed_" + safe(error);
        }
        blockerEntities = entities == null ? new int[0] : entities.clone();
        blockerCount = 0;
        this.staticBlockers = staticBlockers;
        cameraSnapshotValid = false;
        if (blockerEntities.length == 0) {
            ready = false;
            currentFrameValid = false;
            status = "blocker_scene_empty";
            return;
        }
        try {
            blockerScene.addEntities(blockerEntities);
            blockerCount = blockerEntities.length;
            ready = false;
            currentFrameValid = false;
            status = "blocker_scene_bound_entities=" + blockerCount;
        } catch (Throwable error) {
            blockerEntities = new int[0];
            blockerCount = 0;
            ready = false;
            currentFrameValid = false;
            status = "blocker_bind_failed_" + safe(error);
        }
    }

    public boolean render(
            Renderer renderer, Camera camera, int surfaceWidth, int surfaceHeight) {
        Texture retainedColorTexture = colorTexture;
        Texture retainedDepthTexture = depthTexture;
        boolean retainedSnapshot = ready && colorTexture != null && depthTexture != null;
        currentFrameValid = false;
        if (renderer == null || camera == null
                || surfaceWidth <= 0 || surfaceHeight <= 0) {
            ready = retainedSnapshot;
            status = retainedSnapshot
                ? "dependencies_or_surface_not_ready_last_presented_snapshot_retained_v"
                    + version
                : "dependencies_or_surface_not_ready";
            return false;
        }
        if (!clearReady) {
            ready = retainedSnapshot;
            status = retainedSnapshot
                ? "clear_draw_unavailable_last_presented_snapshot_retained_v" + version
                : "clear_draw_unavailable";
            return false;
        }
        try {
            ensureTarget(surfaceWidth, surfaceHeight);
            view.setCamera(camera);
            camera.getViewMatrix(currentViewMatrix);
            camera.getProjectionMatrix(currentProjectionMatrix);
            if (canReuseExactCameraSnapshot()) {
                exactCameraReuseCount++;
                ready = true;
                currentFrameValid = true;
                status = "ready_reused_exact_static_blocker_camera_snapshot_v"
                    + version;
                return true;
            }
            // Filament 1.71.4 explicitly excludes custom RenderTargets from swap-chain clear
            // options. The layer-0 fullscreen clear draw owns RGBA=0 at reverse-Z far depth;
            // mirrored stage geometry then writes the blocker mask over it.
            renderer.renderStandaloneView(view);
            version++;
            renderedFrameCount++;
            ready = true;
            currentFrameValid = true;
            captureCameraSnapshot();
            status = "ready_dedicated_scene_layer0_fullscreen_far_depth_rgba0"
                + "_color_rgba8_depth24_v" + version;
            return true;
        } catch (Throwable error) {
            boolean sameRetainedTarget = retainedSnapshot
                && colorTexture == retainedColorTexture
                && depthTexture == retainedDepthTexture;
            ready = sameRetainedTarget;
            status = (sameRetainedTarget
                ? "render_failed_last_presented_snapshot_retained_"
                : "render_failed_") + safe(error);
            return false;
        }
    }

    public boolean reuseForBackpressure() {
        currentFrameValid = false;
        status = ready && colorTexture != null && depthTexture != null
            ? "last_presented_atomic_snapshot_retained_without_new_work_v" + version
            : "backpressure_no_complete_visibility";
        return ready && colorTexture != null && depthTexture != null;
    }

    /**
     * Explicit QA-only readback of the mask sampled by Sun FX and Light Rays.
     *
     * <p>This is never called from the frame loop. A device sidecar can therefore distinguish an
     * actually clear Sun neighbourhood from a CPU status that merely says the pass ran.</p>
     */
    public boolean requestReadback(
            Renderer renderer, Object callbackHandler, Runnable completion) {
        if (renderer == null || readbackPending || !ready || target == null
                || width <= 0 || height <= 0) {
            return false;
        }
        final int readWidth = width;
        final int readHeight = height;
        final long sourceVersion = version;
        final ByteBuffer pixels = ByteBuffer.allocateDirect(
            readWidth * readHeight * 4).order(ByteOrder.nativeOrder());
        readbackPending = true;
        readbackStatus = "pending_explicit_qa";
        try {
            Texture.PixelBufferDescriptor descriptor =
                new Texture.PixelBufferDescriptor(
                    pixels, Texture.Format.RGBA, Texture.Type.UBYTE, 1);
            descriptor.setCallback(callbackHandler, () -> {
                try {
                    analyzeReadback(
                        pixels, readWidth, readHeight, sourceVersion);
                } catch (Throwable error) {
                    readbackStatus = "failed_analyze_" + safe(error);
                } finally {
                    readbackPending = false;
                    if (completion != null) completion.run();
                }
            });
            renderer.readPixels(
                target, 0, 0, readWidth, readHeight, descriptor);
            return true;
        } catch (Throwable error) {
            readbackPending = false;
            readbackStatus = "failed_request_" + safe(error);
            return false;
        }
    }

    public Texture getColorTexture() { return ready ? colorTexture : null; }
    public Texture getDepthTexture() { return ready ? depthTexture : null; }
    public TextureSampler getColorSampler() { return colorSampler; }
    public TextureSampler getDepthSampler() { return depthSampler; }
    public int getWidth() { return width; }
    public int getHeight() { return height; }
    public long getVersion() { return version; }
    public boolean isReady() { return ready; }
    public boolean isCurrentFrameReady() {
        return ready && currentFrameValid;
    }
    public boolean isPresentationSnapshotReady() {
        return ready && colorTexture != null && depthTexture != null;
    }
    public void invalidatePresentationSnapshot(String reason) {
        ready = false;
        currentFrameValid = false;
        cameraSnapshotValid = false;
        String safeReason = reason == null || reason.isEmpty()
            ? "unknown" : reason.replace(' ', '_').toLowerCase(Locale.US);
        status = "invalidated_" + safeReason;
    }
    public String getReadbackStatus() { return readbackStatus; }
    public long getReadbackVersion() { return readbackVersion; }
    public float getBlockerAlphaMin() { return blockerAlphaMin; }
    public float getBlockerAlphaMean() { return blockerAlphaMean; }
    public float getBlockerAlphaMax() { return blockerAlphaMax; }
    public float getBlockedFraction() { return blockedFraction; }
    public String getClearMethod() { return CLEAR_METHOD; }
    public String getDepthReadbackStatus() { return DEPTH_READBACK_STATUS; }
    public int getBlockerCount() { return blockerCount; }
    public long getRenderedFrameCount() { return renderedFrameCount; }
    public long getExactCameraReuseCount() { return exactCameraReuseCount; }
    public String getStatus() {
        return status + " size=" + width + "x" + height
            + " blockers=" + blockerCount + " clear=" + CLEAR_METHOD
            + " staticBlockers=" + staticBlockers
            + " rendered=" + renderedFrameCount
            + " exactCameraReuse=" + exactCameraReuseCount
            + " depthReadback=" + DEPTH_READBACK_STATUS;
    }

    public void release() {
        ready = false;
        currentFrameValid = false;
        try { view.setRenderTarget(null); } catch (Throwable ignored) { }
        try {
            if (blockerEntities.length > 0) {
                blockerScene.removeEntities(blockerEntities);
            }
        } catch (Throwable ignored) { }
        blockerEntities = new int[0];
        blockerCount = 0;
        staticBlockers = false;
        cameraSnapshotValid = false;
        destroyTarget();
        try {
            if (clearEntity != 0) blockerScene.removeEntity(clearEntity);
        } catch (Throwable ignored) { }
        if (clearEntity != 0) {
            try { engine.getRenderableManager().destroy(clearEntity); } catch (Throwable ignored) { }
        }
        if (clearMaterialInstance != null) {
            try { engine.destroyMaterialInstance(clearMaterialInstance); } catch (Throwable ignored) { }
            clearMaterialInstance = null;
        }
        if (clearMaterial != null) {
            try { engine.destroyMaterial(clearMaterial); } catch (Throwable ignored) { }
            clearMaterial = null;
        }
        if (clearVertexBuffer != null) {
            try { engine.destroyVertexBuffer(clearVertexBuffer); } catch (Throwable ignored) { }
            clearVertexBuffer = null;
        }
        if (clearIndexBuffer != null) {
            try { engine.destroyIndexBuffer(clearIndexBuffer); } catch (Throwable ignored) { }
            clearIndexBuffer = null;
        }
        if (clearEntity != 0) {
            try { EntityManager.get().destroy(clearEntity); } catch (Throwable ignored) { }
            clearEntity = 0;
        }
        clearReady = false;
        try { view.setScene(null); } catch (Throwable ignored) { }
        try { engine.destroyView(view); } catch (Throwable ignored) { }
        try { engine.destroyScene(blockerScene); } catch (Throwable ignored) { }
        status = "released";
    }

    private void initializeClearRenderable(AssetManager assets) {
        try {
            ByteBuffer packageBuffer = readAsset(
                assets, CLEAR_MATERIAL_ASSET, 1024 * 1024);
            clearMaterial = new Material.Builder()
                .payload(packageBuffer, packageBuffer.remaining()).build(engine);
            clearMaterialInstance = clearMaterial.createInstance();

            FloatBuffer vertices = ByteBuffer.allocateDirect(9 * Float.BYTES)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            vertices.put(-1.0f).put(-1.0f).put(1.0f)
                .put(3.0f).put(-1.0f).put(1.0f)
                .put(-1.0f).put(3.0f).put(1.0f).flip();
            ShortBuffer indices = ByteBuffer.allocateDirect(3 * Short.BYTES)
                .order(ByteOrder.nativeOrder()).asShortBuffer();
            indices.put((short)0).put((short)1).put((short)2).flip();
            clearVertexBuffer = new VertexBuffer.Builder()
                .vertexCount(3)
                .bufferCount(1)
                .attribute(
                    VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 12)
                .build(engine);
            clearVertexBuffer.setBufferAt(engine, 0, vertices);
            clearIndexBuffer = new IndexBuffer.Builder()
                .indexCount(3)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT)
                .build(engine);
            clearIndexBuffer.setBuffer(engine, indices);
            clearEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(
                    0, RenderableManager.PrimitiveType.TRIANGLES,
                    clearVertexBuffer, clearIndexBuffer)
                .material(0, clearMaterialInstance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(0)
                .build(engine, clearEntity);
            blockerScene.addEntity(clearEntity);
            clearReady = engine.getRenderableManager().getInstance(clearEntity) != 0;
            status = clearReady
                ? "clear_draw_ready_waiting_for_stage"
                : "clear_draw_renderable_instance_missing";
        } catch (Throwable error) {
            clearReady = false;
            status = "clear_draw_initialize_failed_" + safe(error);
        }
    }

    private void ensureTarget(int surfaceWidth, int surfaceHeight) {
        int requestedWidth = Math.max(16, (surfaceWidth + DOWNSAMPLE - 1) / DOWNSAMPLE);
        int requestedHeight = Math.max(16, (surfaceHeight + DOWNSAMPLE - 1) / DOWNSAMPLE);
        int longEdge = Math.max(requestedWidth, requestedHeight);
        if (longEdge > MAX_LONG_EDGE) {
            float scale = MAX_LONG_EDGE / (float)longEdge;
            requestedWidth = Math.max(16, Math.round(requestedWidth * scale));
            requestedHeight = Math.max(16, Math.round(requestedHeight * scale));
        }
        if (target != null && colorTexture != null && depthTexture != null
                && width == requestedWidth && height == requestedHeight) {
            return;
        }
        destroyTarget();
        colorTexture = new Texture.Builder()
            .width(requestedWidth)
            .height(requestedHeight)
            .levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA8)
            .usage(Texture.Usage.COLOR_ATTACHMENT | Texture.Usage.SAMPLEABLE)
            .build(engine);
        depthTexture = new Texture.Builder()
            .width(requestedWidth)
            .height(requestedHeight)
            .levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.DEPTH24)
            .usage(Texture.Usage.DEPTH_ATTACHMENT | Texture.Usage.SAMPLEABLE)
            .build(engine);
        target = new RenderTarget.Builder()
            .texture(RenderTarget.AttachmentPoint.COLOR, colorTexture)
            .texture(RenderTarget.AttachmentPoint.DEPTH, depthTexture)
            .build(engine);
        view.setRenderTarget(target);
        view.setViewport(new Viewport(0, 0, requestedWidth, requestedHeight));
        width = requestedWidth;
        height = requestedHeight;
        ready = false;
        currentFrameValid = false;
        cameraSnapshotValid = false;
    }

    private void destroyTarget() {
        try { view.setRenderTarget(null); } catch (Throwable ignored) { }
        if (target != null) {
            try { engine.destroyRenderTarget(target); } catch (Throwable ignored) { }
            target = null;
        }
        if (colorTexture != null) {
            try { engine.destroyTexture(colorTexture); } catch (Throwable ignored) { }
            colorTexture = null;
        }
        if (depthTexture != null) {
            try { engine.destroyTexture(depthTexture); } catch (Throwable ignored) { }
            depthTexture = null;
        }
        width = 0;
        height = 0;
        ready = false;
        currentFrameValid = false;
    }

    private void analyzeReadback(
            ByteBuffer pixels, int readWidth, int readHeight, long sourceVersion) {
        SolumCelestialVisibilityMetrics.Result result =
            SolumCelestialVisibilityMetrics.analyzeRgba8(
                pixels, readWidth, readHeight);
        blockerAlphaMin = result.alphaMin;
        blockerAlphaMean = result.alphaMean;
        blockerAlphaMax = result.alphaMax;
        blockedFraction = result.blockedFraction;
        readbackVersion = sourceVersion;
        readbackStatus = "complete_rgba8_dedicated_scene_blocker_alpha";
    }

    private static String safe(Throwable error) {
        String message = error == null ? "unknown" : String.valueOf(error.getMessage());
        return (error == null ? "Throwable" : error.getClass().getSimpleName()) + "_"
            + message.replace(' ', '_').toLowerCase(Locale.US);
    }

    private static ByteBuffer readAsset(
            AssetManager assets, String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
             ByteArrayOutputStream output = new ByteArrayOutputStream(64 * 1024)) {
            byte[] block = new byte[16 * 1024];
            int read;
            while ((read = input.read(block)) >= 0) {
                if (read > 0) output.write(block, 0, read);
                if (output.size() > maximumBytes) {
                    throw new IllegalArgumentException("material_too_large_" + path);
                }
            }
            byte[] bytes = output.toByteArray();
            if (bytes.length == 0) {
                throw new IllegalArgumentException("material_empty_" + path);
            }
            ByteBuffer buffer = ByteBuffer.allocateDirect(bytes.length)
                .order(ByteOrder.nativeOrder());
            buffer.put(bytes).flip();
            return buffer;
        }
    }

    private boolean canReuseExactCameraSnapshot() {
        if (!staticBlockers || !cameraSnapshotValid || !ready
                || colorTexture == null || depthTexture == null) {
            return false;
        }
        for (int index = 0; index < 16; index++) {
            if (Float.floatToIntBits(currentViewMatrix[index])
                    != Float.floatToIntBits(capturedViewMatrix[index])
                    || Double.doubleToLongBits(currentProjectionMatrix[index])
                    != Double.doubleToLongBits(capturedProjectionMatrix[index])) {
                return false;
            }
        }
        return true;
    }

    private void captureCameraSnapshot() {
        System.arraycopy(currentViewMatrix, 0, capturedViewMatrix, 0, 16);
        System.arraycopy(
            currentProjectionMatrix, 0, capturedProjectionMatrix, 0, 16);
        cameraSnapshotValid = true;
    }
}
