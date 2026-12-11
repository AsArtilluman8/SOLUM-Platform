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

/** Shared-cloud/depth-tested-scene-mask UDS Light Rays V2 adapter with a bounded trace. */
public final class SolumUdsLightShaftRenderer {
    public static final String TRACE_MATERIAL_ASSET =
        "env/p63/uds_light_shafts_mobile.filamat";
    public static final String COMPOSITE_MATERIAL_ASSET =
        "env/p63/uds_light_shafts_composite_mobile.filamat";
    private static final int DOWNSAMPLE = 4;
    private static final int MAX_LONG_EDGE = 384;

    private final Engine engine;
    // Orrery light layer: shafts are in-scattered sunlight, so they take the atmosphere-transmitted sun colour and
    // strength (SolumOrreryNative). When not supplied, the user tint/strength is used as before (P63).
    private boolean orreryShaftValid;
    private float orreryShaftIntensity;
    private final float[] orreryShaftColor = new float[3];
    private final Scene mainScene;
    private final TextureSampler linearSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private final Scene traceScene;
    private final View traceView;
    private Material traceMaterial;
    private MaterialInstance traceInstance;
    private Material compositeMaterial;
    private MaterialInstance compositeInstance;
    private VertexBuffer vertexBuffer;
    private IndexBuffer indexBuffer;
    private int traceEntity;
    private int compositeEntity;
    private int compositeRenderableInstance;
    private Texture traceTexture;
    private RenderTarget traceTarget;
    private int width;
    private int height;
    private long version;
    private long cloudVersion;
    private long sceneVersion;
    private boolean available;
    private boolean active;
    private boolean ready;
    private String status = "not_initialized";

    public SolumUdsLightShaftRenderer(
            AssetManager assets, Engine engine, Scene mainScene) {
        if (assets == null || engine == null || mainScene == null) {
            throw new IllegalArgumentException("uds_light_shaft_dependencies_missing");
        }
        this.engine = engine;
        this.mainScene = mainScene;
        if (!SolumUdsLightRayValues.runtimeEnabled()) {
            traceScene = null;
            traceView = null;
            available = false;
            active = false;
            ready = false;
            status = "disabled_user_requested_causal_isolation"
                + "_no_material_no_target_no_trace_no_composite";
            return;
        }
        traceScene = engine.createScene();
        traceView = engine.createView();
        traceView.setName("SOLUM_P63_10_UdsLightShaftTrace");
        traceView.setScene(traceScene);
        traceView.setPostProcessingEnabled(false);
        traceView.setShadowingEnabled(false);
        traceView.setFrustumCullingEnabled(false);
        initialize(assets);
    }

    public boolean render(
            Renderer renderer, Camera camera, int surfaceWidth, int surfaceHeight,
            SolumCelestialControlState controls, SolumAnalyticSkyState sky,
            float sunU, float sunV, float horizonVisibility, float facing,
            Texture cloudTexture, TextureSampler cloudSampler, long currentCloudVersion,
            Texture sceneColor, TextureSampler sceneColorSampler,
            long currentSceneVersion) {
        if (!SolumUdsLightRayValues.runtimeEnabled()) {
            hide("disabled_user_requested_causal_isolation");
            return false;
        }
        float sourceScreenVisibility = SolumUdsSunLensFlare.edgeGate(sunU, sunV);
        boolean requested = controls != null && controls.lightShaftsEnabled
            && controls.sunEnabled && controls.cloudsEnabled
            && controls.lightShaftStrength >= 0.01f
            && horizonVisibility > 0.0f && facing > 0.0f
            && sourceScreenVisibility > 0.0f;
        if (!requested) {
            hide("off_or_not_requested");
            return false;
        }
        if (!available || renderer == null || camera == null || sky == null
                || surfaceWidth <= 0 || surfaceHeight <= 0
                || cloudTexture == null || cloudSampler == null
                || sceneColor == null || sceneColorSampler == null
                || currentCloudVersion <= 0L || currentSceneVersion <= 0L) {
            hide("fail_closed_shared_cloud_or_scene_visibility_unavailable");
            return false;
        }
        try {
            ensureTarget(surfaceWidth, surfaceHeight);
            traceView.setCamera(camera);
            traceInstance.setParameter("sunUv", sunU, sunV);
            traceInstance.setParameter("sourceVisibility",
                clamp01(horizonVisibility) * clamp01(facing)
                    * sourceScreenVisibility);
            traceInstance.setParameter("lightRayIntensity",
                orreryShaftValid ? orreryShaftIntensity : controls.lightShaftStrength);
            if (orreryShaftValid) {
                traceInstance.setParameter("lightRayColor",
                    orreryShaftColor[0], orreryShaftColor[1], orreryShaftColor[2]);
            } else {
                traceInstance.setParameter("lightRayColor",
                    controls.lightShaftTint[0],
                    controls.lightShaftTint[1],
                    controls.lightShaftTint[2]);
            }
            traceInstance.setParameter("cloudComposite", cloudTexture, cloudSampler);
            traceInstance.setParameter("sceneVisibility", sceneColor, sceneColorSampler);

            Renderer.ClearOptions previous = renderer.getClearOptions();
            boolean previousClear = previous.clear;
            boolean previousDiscard = previous.discard;
            float[] previousColor = previous.clearColor == null
                ? new float[] {0.0f, 0.0f, 0.0f, 1.0f}
                : previous.clearColor.clone();
            try {
                Renderer.ClearOptions clear = new Renderer.ClearOptions();
                clear.clear = true;
                clear.discard = true;
                clear.clearColor = new float[] {0.0f, 0.0f, 0.0f, 0.0f};
                renderer.setClearOptions(clear);
                renderer.renderStandaloneView(traceView);
            } finally {
                Renderer.ClearOptions restored = new Renderer.ClearOptions();
                restored.clear = previousClear;
                restored.discard = previousDiscard;
                restored.clearColor = previousColor;
                renderer.setClearOptions(restored);
            }
            version++;
            cloudVersion = currentCloudVersion;
            sceneVersion = currentSceneVersion;
            ready = true;
            setActive(true);
            status = "active_v2_local_gap_no_hdr_disc_cross_bind_cloud_v" + cloudVersion
                + "_scene_v" + sceneVersion + "_trace_v" + version;
            return true;
        } catch (Throwable error) {
            hide("render_failed_" + safe(error));
            return false;
        }
    }

    public boolean reuseForBackpressure(boolean requested) {
        if (!SolumUdsLightRayValues.runtimeEnabled()) {
            hide("disabled_user_requested_causal_isolation");
            return false;
        }
        if (!requested) {
            hide("off_or_not_requested");
            return false;
        }
        if (!ready || traceTexture == null || cloudVersion <= 0L || sceneVersion <= 0L) {
            hide("backpressure_no_complete_light_shaft_snapshot");
            return false;
        }
        setActive(true);
        status = "last_presented_atomic_snapshot_retained_without_new_work"
            + "_cloud_v" + cloudVersion + "_scene_v" + sceneVersion
            + "_trace_v" + version;
        return active;
    }

    public void hide(String reason) {
        setActive(false);
        status = reason == null || reason.isEmpty() ? "hidden" : reason;
    }

    /** Orrery shaft colour/strength for the following render() calls; valid=false restores the P63 tint/strength. */
    public void setOrreryShaft(boolean valid, float intensity, float red, float green, float blue) {
        orreryShaftValid = valid && Float.isFinite(intensity) && Float.isFinite(red)
            && Float.isFinite(green) && Float.isFinite(blue);
        orreryShaftIntensity = Math.max(0.0f, intensity);
        orreryShaftColor[0] = Math.max(0.0f, red);
        orreryShaftColor[1] = Math.max(0.0f, green);
        orreryShaftColor[2] = Math.max(0.0f, blue);
    }

    public boolean isActive() { return active; }
    public boolean isReady() { return ready; }
    public long getVersion() { return version; }
    public long getCloudVersion() { return cloudVersion; }
    public long getSceneVersion() { return sceneVersion; }
    public String getStatus() {
        return (available ? (active ? "active " : "ready_hidden ") : "unavailable ")
            + status + " size=" + width + "x" + height
            + (orreryShaftValid ? " colour=orrery_transmitted_sun" : " colour=user_tint");
    }

    public void release() {
        hide("released");
        destroyTarget();
        try { if (traceEntity != 0) traceScene.removeEntity(traceEntity); }
        catch (Throwable ignored) { }
        try { if (compositeEntity != 0) mainScene.removeEntity(compositeEntity); }
        catch (Throwable ignored) { }
        destroyRenderable(traceEntity);
        destroyRenderable(compositeEntity);
        traceEntity = 0;
        compositeEntity = 0;
        compositeRenderableInstance = 0;
        if (traceInstance != null) {
            try { engine.destroyMaterialInstance(traceInstance); } catch (Throwable ignored) { }
            traceInstance = null;
        }
        if (compositeInstance != null) {
            try { engine.destroyMaterialInstance(compositeInstance); } catch (Throwable ignored) { }
            compositeInstance = null;
        }
        if (traceMaterial != null) {
            try { engine.destroyMaterial(traceMaterial); } catch (Throwable ignored) { }
            traceMaterial = null;
        }
        if (compositeMaterial != null) {
            try { engine.destroyMaterial(compositeMaterial); } catch (Throwable ignored) { }
            compositeMaterial = null;
        }
        if (vertexBuffer != null) {
            try { engine.destroyVertexBuffer(vertexBuffer); } catch (Throwable ignored) { }
            vertexBuffer = null;
        }
        if (indexBuffer != null) {
            try { engine.destroyIndexBuffer(indexBuffer); } catch (Throwable ignored) { }
            indexBuffer = null;
        }
        if (traceView != null) {
            try { engine.destroyView(traceView); } catch (Throwable ignored) { }
        }
        if (traceScene != null) {
            try { engine.destroyScene(traceScene); } catch (Throwable ignored) { }
        }
        available = false;
        ready = false;
        status = "released";
    }

    private void initialize(AssetManager assets) {
        try {
            ByteBuffer tracePackage = readAsset(
                assets, TRACE_MATERIAL_ASSET, 4 * 1024 * 1024);
            traceMaterial = new Material.Builder()
                .payload(tracePackage, tracePackage.remaining()).build(engine);
            traceInstance = traceMaterial.createInstance();
            ByteBuffer compositePackage = readAsset(
                assets, COMPOSITE_MATERIAL_ASSET, 4 * 1024 * 1024);
            compositeMaterial = new Material.Builder()
                .payload(compositePackage, compositePackage.remaining()).build(engine);
            compositeInstance = compositeMaterial.createInstance();

            FloatBuffer vertices = ByteBuffer.allocateDirect(9 * 4)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            vertices.put(-1.0f).put(-1.0f).put(0.0f)
                .put(3.0f).put(-1.0f).put(0.0f)
                .put(-1.0f).put(3.0f).put(0.0f).flip();
            ShortBuffer indices = ByteBuffer.allocateDirect(3 * 2)
                .order(ByteOrder.nativeOrder()).asShortBuffer();
            indices.put((short)0).put((short)1).put((short)2).flip();
            vertexBuffer = new VertexBuffer.Builder().vertexCount(3).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 12)
                .build(engine);
            vertexBuffer.setBufferAt(engine, 0, vertices);
            indexBuffer = new IndexBuffer.Builder().indexCount(3)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            indexBuffer.setBuffer(engine, indices);

            traceEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer, indexBuffer)
                .material(0, traceInstance)
                .culling(false).castShadows(false).receiveShadows(false)
                .priority(7).build(engine, traceEntity);
            traceScene.addEntity(traceEntity);

            compositeEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer, indexBuffer)
                .material(0, compositeInstance)
                .culling(false).castShadows(false).receiveShadows(false)
                .priority(7).blendOrder(0, 5).build(engine, compositeEntity);
            mainScene.addEntity(compositeEntity);
            compositeRenderableInstance =
                engine.getRenderableManager().getInstance(compositeEntity);
            available = compositeRenderableInstance != 0;
            setActive(false);
            status = available
                ? "ready_shared_cloud_scene_visibility_adapter"
                : "renderable_instance_missing";
        } catch (Throwable error) {
            status = "initialize_failed_" + safe(error);
            available = false;
        }
    }

    private void ensureTarget(int surfaceWidth, int surfaceHeight) {
        int requestedWidth = Math.max(16,
            (surfaceWidth + DOWNSAMPLE - 1) / DOWNSAMPLE);
        int requestedHeight = Math.max(16,
            (surfaceHeight + DOWNSAMPLE - 1) / DOWNSAMPLE);
        int longEdge = Math.max(requestedWidth, requestedHeight);
        if (longEdge > MAX_LONG_EDGE) {
            float scale = MAX_LONG_EDGE / (float)longEdge;
            requestedWidth = Math.max(16, Math.round(requestedWidth * scale));
            requestedHeight = Math.max(16, Math.round(requestedHeight * scale));
        }
        if (traceTarget != null && traceTexture != null
                && width == requestedWidth && height == requestedHeight) {
            return;
        }
        destroyTarget();
        traceTexture = new Texture.Builder()
            .width(requestedWidth).height(requestedHeight).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA16F)
            .usage(Texture.Usage.COLOR_ATTACHMENT | Texture.Usage.SAMPLEABLE)
            .build(engine);
        traceTarget = new RenderTarget.Builder()
            .texture(RenderTarget.AttachmentPoint.COLOR, traceTexture)
            .build(engine);
        traceView.setRenderTarget(traceTarget);
        traceView.setViewport(new Viewport(0, 0, requestedWidth, requestedHeight));
        compositeInstance.setParameter("lightShaftTrace", traceTexture, linearSampler);
        width = requestedWidth;
        height = requestedHeight;
        ready = false;
    }

    private void destroyTarget() {
        ready = false;
        try { traceView.setRenderTarget(null); } catch (Throwable ignored) { }
        if (traceTarget != null) {
            try { engine.destroyRenderTarget(traceTarget); } catch (Throwable ignored) { }
            traceTarget = null;
        }
        if (traceTexture != null) {
            try { engine.destroyTexture(traceTexture); } catch (Throwable ignored) { }
            traceTexture = null;
        }
        width = 0;
        height = 0;
    }

    private void setActive(boolean enabled) {
        active = enabled && available && ready;
        if (compositeRenderableInstance == 0) return;
        try {
            engine.getRenderableManager().setLayerMask(
                compositeRenderableInstance, 0xff, active ? 0x02 : 0x00);
        } catch (Throwable ignored) {
            active = false;
        }
    }

    private void destroyRenderable(int entity) {
        if (entity == 0) return;
        try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
    }

    private static ByteBuffer readAsset(
            AssetManager assets, String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
             ByteArrayOutputStream output = new ByteArrayOutputStream(128 * 1024)) {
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

    private static float clamp01(float value) {
        return Math.max(0.0f, Math.min(1.0f, value));
    }

    private static String safe(Throwable error) {
        String message = error == null ? "unknown" : String.valueOf(error.getMessage());
        return (error == null ? "Throwable" : error.getClass().getSimpleName()) + "_"
            + message.replace(' ', '_').toLowerCase(Locale.US);
    }
}
