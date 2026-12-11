package com.solum.engine.coliseum;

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
import com.google.android.filament.gltfio.FilamentAsset;
import com.solum.engine.editor.SolumEditorGizmoHitTest;
import com.solum.engine.editor.SolumEditorGizmoGeometryV1;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;

/** Filament execution adapter for canonical Coliseum transforms and selected-only x-ray gizmo. */
public final class SolumColiseumFilamentPresenter
        implements SolumColiseumController.TransformSink, AutoCloseable {
    public static final String MATERIAL_ASSET =
        "env/p63/solum_coliseum_editor_overlay_v1.filamat";

    private final AssetManager assets;
    private final Engine engine;
    private final Scene scene;
    private final FilamentAsset coliseumAsset;
    private final SolumColiseumController controller;
    private final float[] matrix = new float[16];
    private final float[] localMatrix = new float[16];
    private Material material;
    private MaterialInstance outlineMaterial;
    private MaterialInstance xMaterial;
    private MaterialInstance yMaterial;
    private MaterialInstance zMaterial;
    private static final class Geometry {
        VertexBuffer vertices;
        IndexBuffer indices;
        int count;
    }
    private Geometry corners;
    private Geometry moveArrow;
    private Geometry scaleHandle;
    private Geometry rotationRing;
    private Geometry pivot;
    private SolumColiseumController.GizmoMode axisGeometryMode;
    private MaterialInstance pivotMaterial;
    private int pivotEntity;
    private int outlineEntity;
    private int xEntity;
    private int yEntity;
    private int zEntity;
    private int xRotationEntity;
    private int yRotationEntity;
    private int zRotationEntity;
    private boolean colliderDebug;
    private String status = "CREATED";

    public SolumColiseumFilamentPresenter(AssetManager assets, Engine engine, Scene scene,
            FilamentAsset coliseumAsset, SolumColiseumController controller) throws Exception {
        if (assets == null || engine == null || scene == null || coliseumAsset == null
                || controller == null) {
            throw new IllegalArgumentException("coliseum_presenter_dependencies_missing");
        }
        this.assets = assets;
        this.engine = engine;
        this.scene = scene;
        this.coliseumAsset = coliseumAsset;
        this.controller = controller;
        try {
            prepareOverlay();
        } catch (Exception | Error error) {
            close();
            throw error;
        }
    }

    /** Bind stable FixtureID to the corresponding glTF node exactly once per overlay generation. */
    public int bindAll() {
        int bound = 0;
        for (SolumColiseumController.Fixture fixture : controller.fixtures()) {
            int entity = coliseumAsset.getFirstEntityByName(fixture.nodeName);
            if (entity != 0 && controller.bindEntity(fixture.id, entity)) bound++;
        }
        status = bound == controller.fixtures().size()
            ? "BOUND_ALL_" + bound
            : "BOUND_PARTIAL_" + bound + "_OF_" + controller.fixtures().size();
        return bound;
    }

    @Override public boolean apply(String fixtureId, int entity,
            SolumColiseumController.Transform local,
            SolumColiseumController.Transform world) {
        if (entity == 0 || world == null) return false;
        SolumColiseumController.Fixture fixture = controller.fixture(fixtureId);
        if (fixture == null) return false;
        try {
            TransformManager manager = engine.getTransformManager();
            int instance = manager.getInstance(entity);
            if (instance == 0) return false;
            compose(matrix, world,
                fixture.module.halfX, fixture.module.halfY, fixture.module.halfZ);
            manager.setTransform(instance, matrix);
            return true;
        } catch (Throwable error) {
            status = "TRANSFORM_APPLY_FAILED_" + fixtureId + "_"
                + error.getClass().getSimpleName();
            return false;
        }
    }

    @Override public void selectionChanged(SolumColiseumController.Fixture fixture) {
        boolean visible = fixture != null && fixture.entity() != 0;
        setVisible(outlineEntity, visible);
        setVisible(pivotEntity, visible);
        boolean rotation = visible && controller.gizmoMode()
            == SolumColiseumController.GizmoMode.ROTATE;
        setVisible(xEntity, visible && !rotation);
        setVisible(yEntity, visible && !rotation);
        setVisible(zEntity, visible && !rotation);
        setVisible(xRotationEntity, rotation);
        setVisible(yRotationEntity, rotation);
        setVisible(zRotationEntity, rotation);
        if (!visible) return;
        SolumColiseumController.GizmoMode mode = controller.gizmoMode();
        if (!rotation && axisGeometryMode != mode) {
            Geometry geometry = mode == SolumColiseumController.GizmoMode.SCALE
                ? scaleHandle : moveArrow;
            updateGeometry(xEntity, geometry); updateGeometry(yEntity, geometry);
            updateGeometry(zEntity, geometry);
            axisGeometryMode = mode;
        }
        SolumColiseumController.Transform world = controller.worldTransform(fixture);
        compose(matrix, world,
            fixture.module.halfX * 1.035f,
            fixture.module.halfY * 1.035f,
            fixture.module.halfZ * 1.035f);
        setTransform(outlineEntity, matrix);
        float length = clamp(Math.max(fixture.module.halfX * world.scaleX,
            Math.max(fixture.module.halfY * world.scaleY,
                fixture.module.halfZ * world.scaleZ)) * 1.75f, 1.2f, 5.0f);
        setAxisTransform(xEntity, world, length, 0);
        setAxisTransform(yEntity, world, length, 1);
        setAxisTransform(zEntity, world, length, 2);
        Matrix.setIdentityM(localMatrix, 0);
        Matrix.translateM(localMatrix, 0, world.x, world.y, world.z);
        Matrix.scaleM(localMatrix, 0, length, length, length);
        setTransform(pivotEntity, localMatrix);
        float ringRadius = length * SolumEditorGizmoHitTest.ROTATION_RING_RADIUS_SCALE;
        setRotationTransform(xRotationEntity, world, ringRadius, 0);
        setRotationTransform(yRotationEntity, world, ringRadius, 1);
        setRotationTransform(zRotationEntity, world, ringRadius, 2);
        status = "SELECTION_OVERLAY_" + fixture.id
            + "_" + controller.transformSpace().name()
            + "_" + (rotation ? "ROTATION_RINGS" : mode
                == SolumColiseumController.GizmoMode.SCALE ? "SCALE_CUBES" : "AXIS_ARROWS")
            + "_" + SolumEditorGizmoGeometryV1.DESIGN_ID;
    }

    @Override public boolean visibilityChanged(
            SolumColiseumController.Fixture fixture, boolean visible) {
        if (fixture == null || fixture.entity() == 0) return false;
        try {
            setVisible(fixture.entity(), visible);
            status = "FIXTURE_VISIBILITY_" + fixture.id + "_"
                + (visible ? "VISIBLE" : "HIDDEN");
            return true;
        } catch (Throwable error) {
            status = "FIXTURE_VISIBILITY_FAILED_" + fixture.id + "_"
                + error.getClass().getSimpleName();
            return false;
        }
    }

    public boolean selectPickedEntity(int entity) {
        return controller.selectEntity(entity);
    }

    public void setColliderDebug(boolean enabled) {
        colliderDebug = enabled;
        if (outlineMaterial != null) {
            if (enabled) outlineMaterial.setParameter(
                "overlayColor", .18f, 1.0f, .48f, .82f);
            else outlineMaterial.setParameter(
                "overlayColor", 1.0f, .73f, .28f, .88f);
        }
        selectionChanged(controller.selectedFixture());
    }

    public boolean colliderDebug() { return colliderDebug; }
    public String status() { return status; }

    private void prepareOverlay() throws Exception {
        ByteBuffer payload = readAsset(MATERIAL_ASSET, 2 * 1024 * 1024);
        material = new Material.Builder().payload(payload, payload.remaining()).build(engine);
        outlineMaterial = material.createInstance();
        xMaterial = material.createInstance();
        yMaterial = material.createInstance();
        zMaterial = material.createInstance();
        pivotMaterial = material.createInstance();
        outlineMaterial.setParameter("overlayColor", 1.0f, .73f, .28f, .88f);
        xMaterial.setParameter("overlayColor", 1.0f, .12f, .10f, .96f);
        yMaterial.setParameter("overlayColor", .12f, .91f, .25f, .96f);
        zMaterial.setParameter("overlayColor", .10f, .39f, 1.0f, .96f);
        pivotMaterial.setParameter("overlayColor", .86f, .98f, 1.0f, .98f);
        corners = createGeometry(SolumEditorGizmoGeometryV1.selectionCorners());
        moveArrow = createGeometry(SolumEditorGizmoGeometryV1.moveArrow());
        scaleHandle = createGeometry(SolumEditorGizmoGeometryV1.scaleHandle());
        rotationRing = createGeometry(SolumEditorGizmoGeometryV1.rotationRing());
        pivot = createGeometry(SolumEditorGizmoGeometryV1.pivot());
        outlineEntity = createRenderable(outlineMaterial, corners);
        xEntity = createRenderable(xMaterial, moveArrow);
        yEntity = createRenderable(yMaterial, moveArrow);
        zEntity = createRenderable(zMaterial, moveArrow);
        axisGeometryMode = SolumColiseumController.GizmoMode.MOVE;
        xRotationEntity = createRenderable(xMaterial, rotationRing);
        yRotationEntity = createRenderable(yMaterial, rotationRing);
        zRotationEntity = createRenderable(zMaterial, rotationRing);
        pivotEntity = createRenderable(pivotMaterial, pivot);
        scene.addEntity(outlineEntity);
        scene.addEntity(xEntity);
        scene.addEntity(yEntity);
        scene.addEntity(zEntity);
        scene.addEntity(xRotationEntity);
        scene.addEntity(yRotationEntity);
        scene.addEntity(zRotationEntity);
        scene.addEntity(pivotEntity);
        setVisible(outlineEntity, false);
        setVisible(xEntity, false); setVisible(yEntity, false); setVisible(zEntity, false);
        setVisible(xRotationEntity, false); setVisible(yRotationEntity, false);
        setVisible(zRotationEntity, false);
        setVisible(pivotEntity, false);
        status = "OVERLAY_READY_DEPTH_INDEPENDENT_SELECTED_ONLY";
    }

    private Geometry createGeometry(SolumEditorGizmoGeometryV1.Mesh mesh) {
        Geometry geometry = new Geometry();
        try {
            FloatBuffer positions = ByteBuffer.allocateDirect(mesh.positions.length * 4)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            positions.put(mesh.positions).flip();
            geometry.vertices = new VertexBuffer.Builder()
                .vertexCount(mesh.vertexCount()).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 12).build(engine);
            geometry.vertices.setBufferAt(engine, 0, positions);
            geometry.indices = createIndex(mesh.indices);
            geometry.count = mesh.indices.length;
            return geometry;
        } catch (RuntimeException | Error error) {
            releaseGeometry(geometry);
            throw error;
        }
    }

    private IndexBuffer createIndex(short[] values) {
        ShortBuffer buffer = ByteBuffer.allocateDirect(values.length * 2)
            .order(ByteOrder.nativeOrder()).asShortBuffer();
        buffer.put(values).flip();
        IndexBuffer out = new IndexBuffer.Builder().indexCount(values.length)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        try {
            out.setBuffer(engine, buffer);
            return out;
        } catch (RuntimeException | Error error) {
            engine.destroyIndexBuffer(out);
            throw error;
        }
    }

    private int createRenderable(MaterialInstance instance, Geometry geometry) {
        int entity = EntityManager.get().create();
        try {
            engine.getTransformManager().create(entity);
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    geometry.vertices, geometry.indices, 0, geometry.count)
                .material(0, instance)
                .boundingBox(new Box(0, 0, 0, 100, 100, 100))
                .culling(false).castShadows(false).receiveShadows(false)
                .fog(false).priority(7).layerMask(0x00, 0x00)
                .build(engine, entity);
            return entity;
        } catch (RuntimeException | Error error) {
            destroyEntity(entity);
            throw error;
        }
    }

    private void updateGeometry(int entity, Geometry geometry) {
        int instance = engine.getRenderableManager().getInstance(entity);
        if (instance != 0) engine.getRenderableManager().setGeometryAt(instance, 0,
            RenderableManager.PrimitiveType.TRIANGLES, geometry.vertices, geometry.indices,
            0, geometry.count);
    }

    private void setAxisTransform(int entity, SolumColiseumController.Transform world,
            float length, int axis) {
        Matrix.setIdentityM(localMatrix, 0);
        Matrix.translateM(localMatrix, 0, world.x, world.y, world.z);
        if (controller.transformSpace() == SolumColiseumController.TransformSpace.LOCAL) {
            Matrix.rotateM(localMatrix, 0, world.rotationZ, 0, 0, 1);
            Matrix.rotateM(localMatrix, 0, world.rotationY, 0, 1, 0);
            Matrix.rotateM(localMatrix, 0, world.rotationX, 1, 0, 0);
        }
        if (axis == 1) Matrix.rotateM(localMatrix, 0, 90, 0, 0, 1);
        if (axis == 2) Matrix.rotateM(localMatrix, 0, -90, 0, 1, 0);
        Matrix.scaleM(localMatrix, 0, length, length, length);
        setTransform(entity, localMatrix);
    }

    private void setRotationTransform(int entity, SolumColiseumController.Transform world,
            float radius, int axis) {
        Matrix.setIdentityM(localMatrix, 0);
        Matrix.translateM(localMatrix, 0, world.x, world.y, world.z);
        if (controller.transformSpace() == SolumColiseumController.TransformSpace.LOCAL) {
            Matrix.rotateM(localMatrix, 0, world.rotationZ, 0, 0, 1);
            Matrix.rotateM(localMatrix, 0, world.rotationY, 0, 1, 0);
            Matrix.rotateM(localMatrix, 0, world.rotationX, 1, 0, 0);
        }
        // The shared ring mesh rotates around +X. Reorient its plane for Y and Z.
        if (axis == 1) Matrix.rotateM(localMatrix, 0, 90, 0, 0, 1);
        if (axis == 2) Matrix.rotateM(localMatrix, 0, -90, 0, 1, 0);
        Matrix.scaleM(localMatrix, 0, radius, radius, radius);
        setTransform(entity, localMatrix);
    }

    private void setTransform(int entity, float[] value) {
        int instance = engine.getTransformManager().getInstance(entity);
        if (instance != 0) engine.getTransformManager().setTransform(instance, value);
    }

    private void setVisible(int entity, boolean visible) {
        if (entity == 0) return;
        int instance = engine.getRenderableManager().getInstance(entity);
        if (instance != 0) engine.getRenderableManager().setLayerMask(
            instance, 0xff, visible ? 0x01 : 0x00);
    }

    private static void compose(float[] out, SolumColiseumController.Transform transform,
            float halfX, float halfY, float halfZ) {
        Matrix.setIdentityM(out, 0);
        Matrix.translateM(out, 0, transform.x, transform.y, transform.z);
        Matrix.rotateM(out, 0, transform.rotationZ, 0, 0, 1);
        Matrix.rotateM(out, 0, transform.rotationY, 0, 1, 0);
        Matrix.rotateM(out, 0, transform.rotationX, 1, 0, 0);
        Matrix.scaleM(out, 0, halfX * transform.scaleX,
            halfY * transform.scaleY, halfZ * transform.scaleZ);
    }

    @Override public void close() {
        destroyEntity(zRotationEntity); destroyEntity(yRotationEntity);
        destroyEntity(xRotationEntity);
        destroyEntity(zEntity); destroyEntity(yEntity); destroyEntity(xEntity);
        destroyEntity(outlineEntity);
        destroyEntity(pivotEntity);
        zRotationEntity = yRotationEntity = xRotationEntity = 0;
        zEntity = yEntity = xEntity = outlineEntity = 0;
        pivotEntity = 0;
        releaseGeometry(pivot); releaseGeometry(rotationRing); releaseGeometry(scaleHandle);
        releaseGeometry(moveArrow); releaseGeometry(corners);
        pivot = rotationRing = scaleHandle = moveArrow = corners = null;
        destroyInstance(zMaterial); destroyInstance(yMaterial);
        destroyInstance(xMaterial); destroyInstance(outlineMaterial);
        destroyInstance(pivotMaterial);
        zMaterial = yMaterial = xMaterial = outlineMaterial = null;
        pivotMaterial = null;
        if (material != null) engine.destroyMaterial(material);
        material = null;
        status = "RELEASED";
    }

    private void releaseGeometry(Geometry geometry) {
        if (geometry == null) return;
        if (geometry.indices != null) engine.destroyIndexBuffer(geometry.indices);
        if (geometry.vertices != null) engine.destroyVertexBuffer(geometry.vertices);
    }

    private void destroyEntity(int entity) {
        if (entity == 0) return;
        try { scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        try { engine.getTransformManager().destroy(entity); } catch (Throwable ignored) { }
        try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
    }

    private void destroyInstance(MaterialInstance instance) {
        if (instance != null) try { engine.destroyMaterialInstance(instance); }
        catch (Throwable ignored) { }
    }

    private ByteBuffer readAsset(String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
                ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16 * 1024]; int total = 0; int read;
            while ((read = input.read(buffer)) != -1) {
                total += read;
                if (total > maximumBytes) throw new IllegalArgumentException(
                    "coliseum_overlay_material_too_large");
                output.write(buffer, 0, read);
            }
            byte[] bytes = output.toByteArray();
            ByteBuffer direct = ByteBuffer.allocateDirect(bytes.length)
                .order(ByteOrder.nativeOrder());
            direct.put(bytes).flip();
            return direct;
        }
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
