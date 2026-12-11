package com.solum.engine.environment.p63;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Camera;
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
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/** Native Filament post-tonemap pass for the verified UDS Lens_Flare_Element topology. */
public final class SolumUdsSunLensFlareRenderer {
    public static final String MATERIAL_ASSET =
        "env/p63/uds_sun_lens_flare_mobile.filamat";
    private static final String TEXTURE_ROOT =
        "private_premium/p63_10/sun_fx/";
    private static final String TEXTURE_DOMAIN_ADAPTER =
        "ZERO_RGBA_BORDER_LINEAR_NO_MIPS_CLAMP_TO_EDGE";
    private static final TextureSpec[] TEXTURE_SPECS = {
        new TextureSpec("Star_Flare", 512, 512),
        new TextureSpec("Rough_Abberated_Bokeh", 128, 128),
        new TextureSpec("Soft_Abberation", 256, 256),
        new TextureSpec("Rainbow_Ring", 256, 256),
        new TextureSpec("Anamorphic_Flare", 512, 256),
        new TextureSpec("Anamorphic_Streak", 512, 32),
        new TextureSpec("Prime_Flare", 256, 256),
        new TextureSpec("Circle_Bokeh", 128, 128)
    };

    private final AssetManager assets;
    private final Engine engine;
    private final Camera camera;
    private Scene scene;
    private View view;
    private final Map<String, Texture> textures = new LinkedHashMap<>();
    private final TextureSampler sampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private Material material;
    private MaterialInstance instance;
    private VertexBuffer vertexBuffer;
    private IndexBuffer indexBuffer;
    private int entity;
    private int renderableInstance;
    private boolean available;
    private boolean active;
    private boolean lastRequested;
    private float lastCpuGateVisibility;
    private int lastElementCount;
    private boolean cloudTransmittanceAvailable;
    private boolean sceneVisibilityAvailable;
    private int cloudCompositeWidth;
    private int cloudCompositeHeight;
    private int sceneVisibilityWidth;
    private int sceneVisibilityHeight;
    private long sceneVisibilityVersion;
    private String boundPreset = "";
    private String status = "not_initialized";
    private long updateCount;
    private long postTonemapRenderCount;
    private int viewportWidth;
    private int viewportHeight;

    public SolumUdsSunLensFlareRenderer(AssetManager assets, Engine engine, Camera camera) {
        if (assets == null || engine == null || camera == null) {
            throw new IllegalArgumentException("uds_sun_lens_flare_renderer_dependency_missing");
        }
        this.assets = assets;
        this.engine = engine;
        this.camera = camera;
        initialize();
    }

    public boolean update(
            SolumCelestialControlState controls,
            float sunU, float sunV, float aspect,
            float depthVisibility, float brightnessFactor, float facing,
            boolean lowQuality, boolean clearSkySourceAvailable,
            int surfaceWidth, int surfaceHeight) {
        if (controls == null || !available) {
            setActive(false);
            return false;
        }
        SolumUdsSunLensFlare.Preset preset = SolumUdsSunLensFlare.preset(
            controls.lensFlarePreset);
        float edge = SolumUdsSunLensFlare.edgeGate(sunU, sunV);
        boolean requested = controls.lensFlareEnabled && controls.sunEnabled
            && controls.sunDiscVisibility > 0.0f && controls.lensFlareIntensity > 0.0f;
        lastRequested = requested;
        boolean enabled = requested && clearSkySourceAvailable
            && sceneVisibilityAvailable
            && depthVisibility > 0.0f && brightnessFactor > 0.0f
            && facing > 0.0f && edge > 0.0f;
        if (!enabled) {
            lastCpuGateVisibility = 0.0f;
            lastElementCount = 0;
            setActive(false);
            status = !requested ? "off_or_not_requested"
                : (!clearSkySourceAvailable
                    ? "fail_closed_cloud_or_scene_visibility_unavailable"
                    : "waiting_or_occluded depth=" + three(depthVisibility)
                        + " brightness=" + three(brightnessFactor)
                        + " facing=" + three(facing) + " edge=" + three(edge));
            return false;
        }

        try {
            if (surfaceWidth <= 0 || surfaceHeight <= 0) {
                setActive(false);
                status = "invalid_post_tonemap_viewport";
                return false;
            }
            if (surfaceWidth != viewportWidth || surfaceHeight != viewportHeight) {
                view.setViewport(new Viewport(0, 0, surfaceWidth, surfaceHeight));
                viewportWidth = surfaceWidth;
                viewportHeight = surfaceHeight;
            }
            lastCpuGateVisibility = clamp01(depthVisibility)
                * clamp01(brightnessFactor) * clamp01(facing);
            lastElementCount = lowQuality ? 1 : 5;
            bindPreset(preset);
            instance.setParameter("sunUv", sunU, sunV);
            instance.setParameter("aspectScale", aspect);
            instance.setParameter("flareFactor",
                lastCpuGateVisibility);
            instance.setParameter("flareColor",
                controls.lensFlareTint[0] * controls.lensFlareIntensity,
                controls.lensFlareTint[1] * controls.lensFlareIntensity,
                controls.lensFlareTint[2] * controls.lensFlareIntensity);
            instance.setParameter("scaleElements",
                SolumUdsSunLensFlare.viewportScaleElements(
                    aspect, controls.lensFlareScaleElements));
            instance.setParameter("lensDistortion", preset.lensDistortion);
            instance.setParameter("lowQuality", lowQuality ? 1.0f : 0.0f);
            instance.setParameter("cloudTransmittanceAvailable",
                cloudTransmittanceAvailable ? 1.0f : 0.0f);
            instance.setParameter("sceneVisibilityAvailable",
                sceneVisibilityAvailable ? 1.0f : 0.0f);
            for (int index = 0; index < 5; index++) {
                int number = index + 1;
                float[] scalePosition = preset.scalePosition[index];
                float[] color = preset.color[index];
                instance.setParameter("element" + number + "ScalePosition",
                    scalePosition[0], scalePosition[1], scalePosition[2], scalePosition[3]);
                instance.setParameter("element" + number + "Color",
                    color[0], color[1], color[2]);
                instance.setParameter("element" + number + "Distortion",
                    preset.useDistortion[index] ? 1.0f : 0.0f);
            }
            updateCount++;
            setActive(true);
            status = SolumUdsSunLensFlare.status(
                depthVisibility, brightnessFactor, preset.name)
                + " quality=" + (lowQuality ? "UDS_PRIMARY_ONLY" : "UDS_FIVE_ELEMENTS")
                + " textureDomain=" + TEXTURE_DOMAIN_ADAPTER
                + " cloudMask=" + (cloudTransmittanceAvailable
                    ? cloudCompositeWidth + "x" + cloudCompositeHeight : "clear_only")
                + " sceneVisibility=" + sceneVisibilityWidth + "x"
                    + sceneVisibilityHeight + "_v" + sceneVisibilityVersion
                + " composite=UDS_AFTER_TONEMAP_TRANSLUCENT_VIEW"
                + " updates=" + updateCount;
            return active;
        } catch (Throwable error) {
            lastCpuGateVisibility = 0.0f;
            lastElementCount = 0;
            status = "runtime_update_failed_" + safe(error);
            setActive(false);
            return false;
        }
    }

    public void hide(String reason) {
        setActive(false);
        status = reason == null || reason.isEmpty() ? "hidden" : reason;
    }

    public void setCloudTransmittanceSource(
            Texture texture, TextureSampler sourceSampler, int width, int height) {
        if (instance == null || texture == null || sourceSampler == null
                || width <= 0 || height <= 0) {
            cloudTransmittanceAvailable = false;
            return;
        }
        try {
            instance.setParameter("cloudComposite", texture, sourceSampler);
            instance.setParameter("cloudTransmittanceAvailable", 1.0f);
            cloudCompositeWidth = width;
            cloudCompositeHeight = height;
            cloudTransmittanceAvailable = true;
        } catch (Throwable error) {
            cloudTransmittanceAvailable = false;
            status = "cloud_transmittance_bind_failed_" + safe(error);
        }
    }

    public void setSceneVisibilitySource(
            Texture colorTexture, TextureSampler colorSampler,
            int width, int height, long version) {
        if (instance == null || colorTexture == null || colorSampler == null
                || width <= 0 || height <= 0 || version <= 0L) {
            sceneVisibilityAvailable = false;
            return;
        }
        try {
            instance.setParameter("sceneVisibility", colorTexture, colorSampler);
            instance.setParameter("sceneVisibilityAvailable", 1.0f);
            sceneVisibilityWidth = width;
            sceneVisibilityHeight = height;
            sceneVisibilityVersion = version;
            sceneVisibilityAvailable = true;
        } catch (Throwable error) {
            sceneVisibilityAvailable = false;
            status = "scene_visibility_bind_failed_" + safe(error);
        }
    }

    public boolean isAvailable() { return available; }
    public boolean isActive() { return active; }
    public boolean wasRequested() { return lastRequested; }
    public boolean hasCloudTransmittanceSource() { return cloudTransmittanceAvailable; }
    public boolean hasSceneVisibilitySource() { return sceneVisibilityAvailable; }
    public float getLastCpuGateVisibility() { return lastCpuGateVisibility; }
    public int getLastElementCount() { return active ? lastElementCount : 0; }
    public long getUpdateCount() { return updateCount; }
    public long getPostTonemapRenderCount() { return postTonemapRenderCount; }
    public String getBoundPreset() { return boundPreset; }
    public int getEntity() { return entity; }
    public String getStatus() {
        return (available ? (active ? "active " : "ready_hidden ") : "unavailable ")
            + status;
    }

    /** Runs only after the main View inside the same accepted beginFrame/endFrame pair. */
    public boolean renderAfterMain(Renderer renderer) {
        if (!active || !available || renderer == null || view == null
                || viewportWidth <= 0 || viewportHeight <= 0) {
            return false;
        }
        try {
            renderer.render(view);
            postTonemapRenderCount++;
            return true;
        } catch (Throwable error) {
            status = "post_tonemap_render_failed_" + safe(error);
            setActive(false);
            return false;
        }
    }

    public void release() {
        setActive(false);
        try { if (entity != 0) scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { if (entity != 0) engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        if (instance != null) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            instance = null;
        }
        if (material != null) {
            try { engine.destroyMaterial(material); } catch (Throwable ignored) { }
            material = null;
        }
        if (vertexBuffer != null) {
            try { engine.destroyVertexBuffer(vertexBuffer); } catch (Throwable ignored) { }
            vertexBuffer = null;
        }
        if (indexBuffer != null) {
            try { engine.destroyIndexBuffer(indexBuffer); } catch (Throwable ignored) { }
            indexBuffer = null;
        }
        for (Texture texture : textures.values()) {
            try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
        }
        textures.clear();
        if (entity != 0) {
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
            entity = 0;
        }
        renderableInstance = 0;
        if (view != null) {
            try { engine.destroyView(view); } catch (Throwable ignored) { }
            view = null;
        }
        if (scene != null) {
            try { engine.destroyScene(scene); } catch (Throwable ignored) { }
            scene = null;
        }
        available = false;
        status = "released";
    }

    private void initialize() {
        try {
            scene = engine.createScene();
            view = engine.createView();
            view.setName("SOLUM_UDS_SunLensFlare_AfterTonemap");
            view.setScene(scene);
            view.setCamera(camera);
            view.setPostProcessingEnabled(false);
            view.setShadowingEnabled(false);
            view.setFrustumCullingEnabled(false);
            view.setBlendMode(View.BlendMode.TRANSLUCENT);
            view.setVisibleLayers(0xff, 0x01);
            ByteBuffer packageBuffer = readAsset(MATERIAL_ASSET, 4 * 1024 * 1024);
            material = new Material.Builder()
                .payload(packageBuffer, packageBuffer.remaining()).build(engine);
            instance = material.createInstance();
            for (TextureSpec spec : TEXTURE_SPECS) {
                textures.put(spec.name, loadExactTexture(spec));
            }
            bindPreset(SolumUdsSunLensFlare.ZOOM_CHROMATIC);
            Texture fallback = textures.get("Star_Flare");
            instance.setParameter("cloudComposite", fallback, sampler);
            instance.setParameter("cloudTransmittanceAvailable", 0.0f);
            instance.setParameter("sceneVisibility", fallback, sampler);
            instance.setParameter("sceneVisibilityAvailable", 0.0f);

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
            entity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertexBuffer, indexBuffer)
                .material(0, instance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(7)
                .blendOrder(0, 7)
                .build(engine, entity);
            scene.addEntity(entity);
            renderableInstance = engine.getRenderableManager().getInstance(entity);
            available = renderableInstance != 0;
            setActive(false);
            status = available
                ? "ready_verified_uds_five_elements_after_tonemap_flare_line_explicitly_blocked"
                : "renderable_instance_missing";
        } catch (Throwable error) {
            status = "initialize_failed_" + safe(error);
            available = false;
            releasePartial();
        }
    }

    private void bindPreset(SolumUdsSunLensFlare.Preset preset) {
        if (preset.name.equals(boundPreset)) return;
        for (int index = 0; index < 5; index++) {
            Texture texture = textures.get(preset.texture[index]);
            if (texture == null) {
                throw new IllegalStateException("missing_exact_uds_flare_texture_"
                    + preset.texture[index]);
            }
            instance.setParameter("element" + (index + 1) + "Texture", texture, sampler);
        }
        boundPreset = preset.name;
    }

    private Texture loadExactTexture(TextureSpec spec) throws Exception {
        try (InputStream stream = assets.open(
                TEXTURE_ROOT + spec.name + ".png", AssetManager.ACCESS_STREAMING)) {
            Bitmap bitmap = BitmapFactory.decodeStream(stream);
            if (bitmap == null) {
                throw new IllegalArgumentException("decode_failed_" + spec.name);
            }
            try {
                if (bitmap.getWidth() != spec.width || bitmap.getHeight() != spec.height) {
                    throw new IllegalArgumentException("dimension_mismatch_" + spec.name + "_"
                        + bitmap.getWidth() + "x" + bitmap.getHeight());
                }
                return uploadSrgb(bitmap);
            } finally {
                bitmap.recycle();
            }
        }
    }

    private Texture uploadSrgb(Bitmap bitmap) {
        int width = bitmap.getWidth();
        int height = bitmap.getHeight();
        int[] pixels = new int[width * height];
        bitmap.getPixels(pixels, 0, width, 0, 0, width, height);
        ByteBuffer rgba = ByteBuffer.allocateDirect(width * height * 4)
            .order(ByteOrder.nativeOrder());
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int argb = pixels[y * width + x];
                boolean zeroBorder = x == 0 || y == 0
                    || x == width - 1 || y == height - 1;
                rgba.put(zeroBorder ? (byte)0 : (byte)((argb >> 16) & 0xff));
                rgba.put(zeroBorder ? (byte)0 : (byte)((argb >> 8) & 0xff));
                rgba.put(zeroBorder ? (byte)0 : (byte)(argb & 0xff));
                rgba.put(zeroBorder ? (byte)0 : (byte)((argb >>> 24) & 0xff));
            }
        }
        rgba.flip();
        Texture.InternalFormat format = Texture.InternalFormat.SRGB8_A8;
        Texture texture = null;
        try {
            Texture.Builder builder = new Texture.Builder()
                .width(width).height(height).levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D).format(format);
            texture = builder.build(engine);
            texture.setImage(engine, 0,
                new Texture.PixelBufferDescriptor(
                    rgba, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
            return texture;
        } catch (Throwable error) {
            if (texture != null) {
                try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
            }
            throw new IllegalStateException("uds_flare_texture_upload_failed", error);
        }
    }

    private ByteBuffer readAsset(String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
             ByteArrayOutputStream output = new ByteArrayOutputStream(128 * 1024)) {
            byte[] block = new byte[16 * 1024];
            int read;
            while ((read = input.read(block)) >= 0) {
                if (read > 0) output.write(block, 0, read);
                if (output.size() > maximumBytes) {
                    throw new IllegalArgumentException("uds_sun_flare_asset_too_large_" + path);
                }
            }
            byte[] bytes = output.toByteArray();
            if (bytes.length == 0) {
                throw new IllegalArgumentException("uds_sun_flare_asset_empty_" + path);
            }
            ByteBuffer result = ByteBuffer.allocateDirect(bytes.length)
                .order(ByteOrder.nativeOrder());
            result.put(bytes).flip();
            return result;
        }
    }

    private void setActive(boolean enabled) {
        active = enabled && available;
        if (!active) {
            lastCpuGateVisibility = 0.0f;
            lastElementCount = 0;
        }
        if (renderableInstance == 0) return;
        try {
            engine.getRenderableManager().setLayerMask(
                renderableInstance, 0xff, active ? 0x01 : 0x00);
        } catch (Throwable ignored) {
            active = false;
        }
    }

    private void releasePartial() {
        try { if (entity != 0) scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { if (entity != 0) engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        for (Texture texture : textures.values()) {
            try { engine.destroyTexture(texture); } catch (Throwable ignored) { }
        }
        textures.clear();
        if (instance != null) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            instance = null;
        }
        if (material != null) {
            try { engine.destroyMaterial(material); } catch (Throwable ignored) { }
            material = null;
        }
        if (vertexBuffer != null) {
            try { engine.destroyVertexBuffer(vertexBuffer); } catch (Throwable ignored) { }
            vertexBuffer = null;
        }
        if (indexBuffer != null) {
            try { engine.destroyIndexBuffer(indexBuffer); } catch (Throwable ignored) { }
            indexBuffer = null;
        }
        if (entity != 0) {
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
            entity = 0;
        }
        renderableInstance = 0;
        if (view != null) {
            try { engine.destroyView(view); } catch (Throwable ignored) { }
            view = null;
        }
        if (scene != null) {
            try { engine.destroyScene(scene); } catch (Throwable ignored) { }
            scene = null;
        }
    }

    private static float clamp01(float value) {
        return Math.max(0.0f, Math.min(1.0f, value));
    }

    private static String three(float value) {
        return String.format(Locale.US, "%.3f", value);
    }

    private static String safe(Throwable error) {
        String message = error == null ? "unknown" : String.valueOf(error.getMessage());
        return (error == null ? "Throwable" : error.getClass().getSimpleName()) + "_"
            + message.replace(' ', '_').toLowerCase(Locale.US);
    }

    private static final class TextureSpec {
        final String name;
        final int width;
        final int height;

        TextureSpec(String name, int width, int height) {
            this.name = name;
            this.width = width;
            this.height = height;
        }
    }
}
