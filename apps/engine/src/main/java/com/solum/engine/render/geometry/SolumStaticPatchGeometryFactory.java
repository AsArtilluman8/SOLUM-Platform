package com.solum.engine.render.geometry;

import com.google.android.filament.Engine;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.SurfaceOrientation;
import com.google.android.filament.VertexBuffer;
import com.solum.engine.runtime.geometry.SolumStaticPatchAsset;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Filament buffer adapter for any validated Prism STATIC_PATCH_V1 asset.
 *
 * <p>Base UV/tangent/topology data remain hash-bound dependencies. Only transformed positions are
 * stored per patch. The factory never selects a material, quality tier, asset name or visibility
 * policy; those stay with the importing renderer and the generic capability metadata.</p>
 */
public final class SolumStaticPatchGeometryFactory {
    public static final int POSITION_UV_STRIDE = 20;
    public static final int TANGENT_STRIDE = 16;

    public static final class BaseMesh {
        public final int vertexCount;
        public final int indexCount;
        private final float[] uvs;
        private final float[] normals;
        private final short[] indices;
        private final String vertexPayloadSha256;
        private final String indexPayloadSha256;

        public BaseMesh(
                int vertexCount,
                int indexCount,
                float[] uvs,
                float[] normals,
                short[] indices,
                String vertexPayloadSha256,
                String indexPayloadSha256) {
            require(vertexCount > 0 && vertexCount <= 65_535, "base_vertices");
            require(indexCount > 0 && indexCount % 3 == 0, "base_indices");
            require(uvs != null && uvs.length == vertexCount * 2, "base_uvs");
            require(normals != null && normals.length == vertexCount * 3,
                "base_normals");
            require(indices != null && indices.length == indexCount, "base_index_payload");
            require(vertexPayloadSha256 != null
                    && vertexPayloadSha256.matches("[0-9a-f]{64}"),
                "base_vertex_hash");
            require(indexPayloadSha256 != null
                    && indexPayloadSha256.matches("[0-9a-f]{64}"),
                "base_index_hash");
            for (short index : indices) {
                require((index & 0xffff) < vertexCount, "base_index_range");
            }
            this.vertexCount = vertexCount;
            this.indexCount = indexCount;
            this.uvs = uvs.clone();
            this.normals = normals.clone();
            this.indices = indices.clone();
            this.vertexPayloadSha256 = vertexPayloadSha256;
            this.indexPayloadSha256 = indexPayloadSha256;
        }
    }

    public static final class PatchGeometry {
        public final SolumStaticPatchAsset.Patch contract;
        public final VertexBuffer vertices;
        public final IndexBuffer indices;
        public final long logicalBytes;

        private PatchGeometry(
                SolumStaticPatchAsset.Patch contract,
                VertexBuffer vertices,
                IndexBuffer indices,
                long logicalBytes) {
            this.contract = contract;
            this.vertices = vertices;
            this.indices = indices;
            this.logicalBytes = logicalBytes;
        }
    }

    private SolumStaticPatchGeometryFactory() { }

    public static List<PatchGeometry> create(
            Engine engine,
            SolumStaticPatchAsset asset,
            byte[] positionPayload,
            byte[] instanceTransforms,
            BaseMesh baseMesh) throws Exception {
        require(engine != null && asset != null && baseMesh != null, "factory_dependencies");
        asset.verifyPayload(positionPayload);
        asset.verifyBasePayloadIdentity(
            baseMesh.vertexPayloadSha256, baseMesh.indexPayloadSha256);
        asset.verifyInstanceTransforms(instanceTransforms);
        require(instanceTransforms != null
                && instanceTransforms.length >= Math.multiplyExact(
                    asset.getInstanceCount(), 48),
            "instance_transform_payload");
        require(asset.getBaseVertexCount() == baseMesh.vertexCount, "base_vertex_contract");
        require(asset.getBaseIndexCount() == baseMesh.indexCount, "base_index_contract");
        ByteBuffer positions = ByteBuffer.wrap(positionPayload).order(ByteOrder.LITTLE_ENDIAN);
        ByteBuffer transforms = ByteBuffer.wrap(instanceTransforms)
            .order(ByteOrder.LITTLE_ENDIAN);
        List<PatchGeometry> created = new ArrayList<>(asset.getPatches().size());
        try {
            for (SolumStaticPatchAsset.Patch patch : asset.getPatches()) {
                ByteBuffer positionUv = ByteBuffer.allocateDirect(
                    Math.multiplyExact(patch.vertexCount, POSITION_UV_STRIDE))
                    .order(ByteOrder.nativeOrder());
                FloatBuffer orientationPositions = directFloat(
                    Math.multiplyExact(patch.vertexCount, 3));
                FloatBuffer orientationNormals = directFloat(
                    Math.multiplyExact(patch.vertexCount, 3));
                FloatBuffer orientationUvs = directFloat(
                    Math.multiplyExact(patch.vertexCount, 2));
                ShortBuffer expandedIndices = directShort(patch.indexCount);
                int positionOffset = patch.positionByteOffset;
                for (int vertex = 0; vertex < patch.vertexCount; vertex++) {
                    int baseVertex = vertex % baseMesh.vertexCount;
                    int source = positionOffset + vertex * 12;
                    positionUv.putFloat(positions.getFloat(source));
                    positionUv.putFloat(positions.getFloat(source + 4));
                    positionUv.putFloat(positions.getFloat(source + 8));
                    orientationPositions.put(positions.getFloat(source));
                    orientationPositions.put(positions.getFloat(source + 4));
                    orientationPositions.put(positions.getFloat(source + 8));
                    positionUv.putFloat(baseMesh.uvs[baseVertex * 2]);
                    positionUv.putFloat(baseMesh.uvs[baseVertex * 2 + 1]);
                    orientationUvs.put(baseMesh.uvs[baseVertex * 2]);
                    orientationUvs.put(baseMesh.uvs[baseVertex * 2 + 1]);
                    int globalInstance = patch.baseInstance
                        + vertex / baseMesh.vertexCount;
                    putTransformedNormal(
                        orientationNormals,
                        transforms,
                        globalInstance,
                        baseMesh.normals,
                        baseVertex);
                }
                int instances = patch.instanceCount;
                for (int instance = 0; instance < instances; instance++) {
                    int baseVertex = Math.multiplyExact(instance, baseMesh.vertexCount);
                    for (short sourceIndex : baseMesh.indices) {
                        int expanded = baseVertex + (sourceIndex & 0xffff);
                        require(expanded <= 65_535, "expanded_index_range_" + patch.index);
                        expandedIndices.put((short)expanded);
                    }
                }
                positionUv.flip();
                orientationPositions.flip();
                orientationNormals.flip();
                orientationUvs.flip();
                expandedIndices.flip();
                FloatBuffer tangents = directFloat(
                    Math.multiplyExact(patch.vertexCount, 4));
                SurfaceOrientation orientation = new SurfaceOrientation.Builder()
                    .vertexCount(patch.vertexCount)
                    .positions(orientationPositions)
                    .normals(orientationNormals)
                    .uvs(orientationUvs)
                    .triangleCount(patch.indexCount / 3)
                    .triangles_uint16(expandedIndices.duplicate())
                    .build();
                try {
                    orientation.getQuatsAsFloat(tangents);
                    tangents.position(0);
                } finally {
                    orientation.destroy();
                }
                VertexBuffer vertices = null;
                IndexBuffer indices = null;
                try {
                    vertices = new VertexBuffer.Builder()
                        .vertexCount(patch.vertexCount)
                        .bufferCount(2)
                        .attribute(
                            VertexBuffer.VertexAttribute.POSITION, 0,
                            VertexBuffer.AttributeType.FLOAT3, 0, POSITION_UV_STRIDE)
                        .attribute(
                            VertexBuffer.VertexAttribute.UV0, 0,
                            VertexBuffer.AttributeType.FLOAT2, 12, POSITION_UV_STRIDE)
                        .attribute(
                            VertexBuffer.VertexAttribute.TANGENTS, 1,
                            VertexBuffer.AttributeType.FLOAT4, 0, TANGENT_STRIDE)
                        .build(engine);
                    vertices.setBufferAt(engine, 0, positionUv);
                    vertices.setBufferAt(engine, 1, tangents);
                    indices = new IndexBuffer.Builder()
                        .indexCount(patch.indexCount)
                        .bufferType(IndexBuffer.Builder.IndexType.USHORT)
                        .build(engine);
                    indices.setBuffer(engine, expandedIndices);
                    long logicalBytes = (long)patch.vertexCount
                        * (POSITION_UV_STRIDE + TANGENT_STRIDE)
                        + (long)patch.indexCount * 2L;
                    created.add(new PatchGeometry(
                        patch, vertices, indices, logicalBytes));
                    vertices = null;
                    indices = null;
                } finally {
                    if (indices != null) {
                        try { engine.destroyIndexBuffer(indices); } catch (Throwable ignored) { }
                    }
                    if (vertices != null) {
                        try { engine.destroyVertexBuffer(vertices); } catch (Throwable ignored) { }
                    }
                }
            }
            return Collections.unmodifiableList(created);
        } catch (Throwable error) {
            destroy(engine, created);
            if (error instanceof Exception) throw (Exception)error;
            throw new IllegalStateException("static_patch_geometry_create_failed", error);
        }
    }

    public static void destroy(Engine engine, List<PatchGeometry> geometries) {
        if (engine == null || geometries == null) return;
        for (PatchGeometry geometry : geometries) {
            if (geometry == null) continue;
            try { engine.destroyVertexBuffer(geometry.vertices); } catch (Throwable ignored) { }
            try { engine.destroyIndexBuffer(geometry.indices); } catch (Throwable ignored) { }
        }
    }

    private static FloatBuffer directFloat(int count) {
        return ByteBuffer.allocateDirect(Math.multiplyExact(count, 4))
            .order(ByteOrder.nativeOrder()).asFloatBuffer();
    }

    private static ShortBuffer directShort(int count) {
        return ByteBuffer.allocateDirect(Math.multiplyExact(count, 2))
            .order(ByteOrder.nativeOrder()).asShortBuffer();
    }

    private static void putTransformedNormal(
            FloatBuffer output,
            ByteBuffer transforms,
            int instance,
            float[] baseNormals,
            int baseVertex) {
        int offset = Math.multiplyExact(instance, 48);
        float a = transforms.getFloat(offset);
        float b = transforms.getFloat(offset + 4);
        float c = transforms.getFloat(offset + 8);
        float d = transforms.getFloat(offset + 16);
        float e = transforms.getFloat(offset + 20);
        float f = transforms.getFloat(offset + 24);
        float g = transforms.getFloat(offset + 32);
        float h = transforms.getFloat(offset + 36);
        float i = transforms.getFloat(offset + 40);
        float determinant = a * (e * i - f * h)
            - b * (d * i - f * g)
            + c * (d * h - e * g);
        require(Float.isFinite(determinant) && Math.abs(determinant) > 1.0e-12f,
            "instance_normal_matrix_" + instance);
        float nx = baseNormals[baseVertex * 3];
        float ny = baseNormals[baseVertex * 3 + 1];
        float nz = baseNormals[baseVertex * 3 + 2];
        // inverse(linear)^T * normal, with the common determinant omitted because the result is
        // normalized below. This remains correct for rotation, uniform/non-uniform scale and
        // shear; singular transforms fail closed before any renderable is published.
        float tx = (e * i - f * h) * nx
            + (f * g - d * i) * ny
            + (d * h - e * g) * nz;
        float ty = (c * h - b * i) * nx
            + (a * i - c * g) * ny
            + (b * g - a * h) * nz;
        float tz = (b * f - c * e) * nx
            + (c * d - a * f) * ny
            + (a * e - b * d) * nz;
        float length = (float)Math.sqrt(tx * tx + ty * ty + tz * tz);
        require(Float.isFinite(length) && length > 1.0e-12f,
            "instance_normal_length_" + instance);
        output.put(tx / length);
        output.put(ty / length);
        output.put(tz / length);
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalArgumentException(reason);
    }
}
