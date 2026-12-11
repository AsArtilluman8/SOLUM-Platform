package com.solum.engine.editor;

import android.content.res.AssetManager;
import android.opengl.Matrix;

import com.google.android.filament.Box;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.TransformManager;
import com.google.android.filament.VertexBuffer;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Shared editor-only world markers for non-mesh components such as VFX, lights and audio.
 * This is presentation only: it never owns component state, transforms or runtime execution.
 */
public final class SolumEditorWorldMarkerPresenter implements AutoCloseable {
    public static final String MATERIAL_ASSET =
        "env/p63/solum_coliseum_editor_overlay_v1.filamat";
    private static final int MAX_MARKERS = 32;

    public enum Kind { VFX_SOURCE, LIGHT_SOURCE, CAMERA, AUDIO, PHYSICS }

    private static final class Marker {
        final int entity;
        final MaterialInstance material;
        Kind kind;
        float x = Float.NaN, y = Float.NaN, z = Float.NaN;
        boolean visible;

        Marker(int entity, MaterialInstance material, Kind kind) {
            this.entity = entity;
            this.material = material;
            this.kind = kind;
        }
    }

    private final Engine engine;
    private final Scene scene;
    private final Map<String, Marker> markers = new LinkedHashMap<>();
    private final float[] matrix = new float[16];
    private Material material;
    private VertexBuffer vertices;
    private IndexBuffer indices;
    private String status = "CREATED";

    public SolumEditorWorldMarkerPresenter(AssetManager assets, Engine engine, Scene scene)
            throws Exception {
        if (assets == null || engine == null || scene == null) {
            throw new IllegalArgumentException("editor_marker_dependencies_missing");
        }
        this.engine = engine;
        this.scene = scene;
        ByteBuffer payload = readAsset(assets, MATERIAL_ASSET, 2 * 1024 * 1024);
        material = new Material.Builder().payload(payload, payload.remaining()).build(engine);
        createSharedIconGeometry();
        status = "READY";
    }

    /** Publish or update one bounded marker. Identical state causes no TransformManager write. */
    public boolean update(String ownerId, Kind kind, float x, float y, float z,
            boolean visible) {
        if (ownerId == null || ownerId.isEmpty() || kind == null
                || !Float.isFinite(x) || !Float.isFinite(y) || !Float.isFinite(z)) {
            status = "REJECTED_INVALID_MARKER_INPUT";
            return false;
        }
        Marker marker = markers.get(ownerId);
        if (marker == null) {
            if (markers.size() >= MAX_MARKERS) {
                status = "REJECTED_MARKER_LIMIT";
                return false;
            }
            MaterialInstance instance = material.createInstance();
            setColor(instance, kind);
            int entity = createRenderable(instance);
            marker = new Marker(entity, instance, kind);
            markers.put(ownerId, marker);
            scene.addEntity(entity);
            setVisible(entity, false);
        } else if (marker.kind != kind) {
            marker.kind = kind;
            setColor(marker.material, kind);
        }
        if (Float.floatToIntBits(marker.x) != Float.floatToIntBits(x)
                || Float.floatToIntBits(marker.y) != Float.floatToIntBits(y)
                || Float.floatToIntBits(marker.z) != Float.floatToIntBits(z)) {
            Matrix.setIdentityM(matrix, 0);
            Matrix.translateM(matrix, 0, x, y, z);
            Matrix.scaleM(matrix, 0, 0.52f, 0.52f, 0.52f);
            int transform = engine.getTransformManager().getInstance(marker.entity);
            if (transform == 0) {
                status = "FAILED_TRANSFORM_INSTANCE_MISSING_" + ownerId;
                return false;
            }
            engine.getTransformManager().setTransform(transform, matrix);
            marker.x = x; marker.y = y; marker.z = z;
        }
        if (marker.visible != visible) {
            setVisible(marker.entity, visible);
            marker.visible = visible;
        }
        status = "MARKER_" + ownerId + "_" + kind.name()
            + (visible ? "_VISIBLE" : "_HIDDEN");
        return true;
    }

    public int entity(String ownerId) {
        Marker marker = markers.get(ownerId);
        return marker == null ? 0 : marker.entity;
    }

    public String ownerForEntity(int entity) {
        for (Map.Entry<String, Marker> entry : markers.entrySet()) {
            if (entry.getValue().entity == entity) return entry.getKey();
        }
        return "NONE";
    }

    public String status() { return status; }
    public int markerCount() { return markers.size(); }

    private void createSharedIconGeometry() {
        // A compact 3D diamond plus source rays. It remains recognizable from front and side and
        // does not pretend to be runtime VFX geometry.
        float[] points = {
            0,.75f,0, .48f,0,0, 0,-.75f,0, -.48f,0,0,
            0,0,.48f, 0,0,-.48f,
            0,.98f,0, 0,-.98f,0, .72f,0,0, -.72f,0,0, 0,0,.72f, 0,0,-.72f
        };
        short[] lines = {
            0,1, 1,2, 2,3, 3,0,
            0,4, 4,2, 2,5, 5,0,
            6,0, 7,2, 8,1, 9,3, 10,4, 11,5
        };
        FloatBuffer positions = ByteBuffer.allocateDirect(points.length * 4)
            .order(ByteOrder.nativeOrder()).asFloatBuffer();
        positions.put(points).flip();
        vertices = new VertexBuffer.Builder().vertexCount(points.length / 3).bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, 12).build(engine);
        vertices.setBufferAt(engine, 0, positions);
        ShortBuffer indexData = ByteBuffer.allocateDirect(lines.length * 2)
            .order(ByteOrder.nativeOrder()).asShortBuffer();
        indexData.put(lines).flip();
        indices = new IndexBuffer.Builder().indexCount(lines.length)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        indices.setBuffer(engine, indexData);
    }

    private int createRenderable(MaterialInstance instance) {
        int entity = EntityManager.get().create();
        engine.getTransformManager().create(entity);
        new RenderableManager.Builder(1)
            .geometry(0, RenderableManager.PrimitiveType.LINES,
                vertices, indices, 0, 28)
            .material(0, instance)
            .boundingBox(new Box(0, 0, 0, 2, 2, 2))
            .culling(false).castShadows(false).receiveShadows(false).fog(false)
            .priority(7).layerMask(0x00, 0x00).build(engine, entity);
        return entity;
    }

    private void setColor(MaterialInstance instance, Kind kind) {
        if (kind == Kind.VFX_SOURCE) instance.setParameter(
            "overlayColor", .28f, .92f, 1.0f, .96f);
        else if (kind == Kind.LIGHT_SOURCE) instance.setParameter(
            "overlayColor", 1.0f, .90f, .28f, .96f);
        else if (kind == Kind.CAMERA) instance.setParameter(
            "overlayColor", .42f, .72f, 1.0f, .96f);
        else if (kind == Kind.AUDIO) instance.setParameter(
            "overlayColor", .78f, .42f, 1.0f, .96f);
        else instance.setParameter("overlayColor", .32f, 1.0f, .48f, .96f);
    }

    private void setVisible(int entity, boolean visible) {
        int instance = engine.getRenderableManager().getInstance(entity);
        if (instance != 0) engine.getRenderableManager().setLayerMask(
            instance, 0xff, visible ? 0x01 : 0x00);
    }

    @Override public void close() {
        for (Marker marker : markers.values()) {
            try { scene.removeEntity(marker.entity); } catch (Throwable ignored) { }
            try { engine.getRenderableManager().destroy(marker.entity); } catch (Throwable ignored) { }
            try { engine.getTransformManager().destroy(marker.entity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(marker.entity); } catch (Throwable ignored) { }
            try { engine.destroyMaterialInstance(marker.material); } catch (Throwable ignored) { }
        }
        markers.clear();
        if (indices != null) engine.destroyIndexBuffer(indices);
        if (vertices != null) engine.destroyVertexBuffer(vertices);
        if (material != null) engine.destroyMaterial(material);
        indices = null; vertices = null; material = null;
        status = "RELEASED";
    }

    private static ByteBuffer readAsset(AssetManager assets, String path, int maximumBytes)
            throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
                ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16 * 1024]; int total = 0; int read;
            while ((read = input.read(buffer)) != -1) {
                total += read;
                if (total > maximumBytes) throw new IllegalArgumentException(
                    "editor_marker_material_too_large");
                output.write(buffer, 0, read);
            }
            byte[] bytes = output.toByteArray();
            ByteBuffer direct = ByteBuffer.allocateDirect(bytes.length)
                .order(ByteOrder.nativeOrder());
            direct.put(bytes).flip();
            return direct;
        }
    }
}
