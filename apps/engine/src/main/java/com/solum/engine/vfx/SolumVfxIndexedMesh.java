package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Hash-gated triangle mesh payload decoded before it can enter the Filament VFX executor. */
final class SolumVfxIndexedMesh {
    static final int VERSION = 2;
    static final int COMPONENTS = 8; // xyz, uv, normal xyz
    static final int HEADER_BYTES = 24;
    private static final byte[] MAGIC = {'S','V','X','M','E','S','H','2'};

    final int vertexCount;
    final int indexCount;
    final float[] vertices;
    final short[] indices;
    final float[] sourceColors; // Null means absent, never proof of authored white.
    final float[] sourceTangents; // Authored glTF tangent xyz + handedness; absent is not synthesized.
    final int uvConvention; // 0 legacy unknown; 1 glTF; 2 UE exported as (u,1-v).

    private SolumVfxIndexedMesh(
            int vertexCount, int indexCount, float[] vertices, short[] indices,
            float[] sourceColors, float[] sourceTangents, int uvConvention) {
        this.vertexCount = vertexCount;
        this.indexCount = indexCount;
        this.vertices = vertices;
        this.indices = indices;
        this.sourceColors = sourceColors;
        this.sourceTangents = sourceTangents;
        this.uvConvention = uvConvention;
    }

    static SolumVfxIndexedMesh decode(
            byte[] payload, int expectedVertices, int expectedIndices) {
        if (payload == null || payload.length < HEADER_BYTES) {
            throw new IllegalArgumentException("vfx_indexed_mesh_payload_truncated");
        }
        ByteBuffer input = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < 7; i++) {
            if (input.get() != MAGIC[i]) {
                throw new IllegalArgumentException("vfx_indexed_mesh_magic_mismatch");
            }
        }
        int magicVersion = input.get() - '0';
        int version = input.getInt();
        int vertexCount = input.getInt();
        int indexCount = input.getInt();
        int components = input.getInt();
        boolean v3 = version == 3 && magicVersion == 3;
        boolean v4 = version == 4 && magicVersion == 4;
        boolean v5 = version == 5 && magicVersion == 5;
        if ((!v3 && !v4 && !v5 && (version != VERSION || magicVersion != VERSION))
                || (v5 ? components!=16 : v4 ? components != 12 && components != 16 :
                    v3 ? components != 8 && components != 12 : components != COMPONENTS)
                || vertexCount != expectedVertices || indexCount != expectedIndices
                || vertexCount < 3 || vertexCount > 65535
                || indexCount < 3 || indexCount % 3 != 0) {
            throw new IllegalArgumentException("vfx_indexed_mesh_header_contract_mismatch");
        }
        if ((v3 || v4 || v5) && input.remaining() < 4) {
            throw new IllegalArgumentException("vfx_indexed_mesh_uv_header_truncated");
        }
        int uvConvention = (v3 || v4 || v5) ? input.getInt() : 0;
        if ((v3 || v4 || v5) && uvConvention != 1 && uvConvention != 2) {
            throw new IllegalArgumentException("vfx_indexed_mesh_uv_convention_unsupported");
        }
        long required = HEADER_BYTES + ((v3 || v4 || v5) ? 4 : 0)
            + (long)vertexCount * components * Float.BYTES
            + (long)indexCount * Short.BYTES;
        if (required != payload.length) {
            throw new IllegalArgumentException("vfx_indexed_mesh_payload_length_mismatch");
        }
        float[] vertices = new float[vertexCount * COMPONENTS];
        float[] sourceColors = (v5 || (v4 ? components == 16 : components == 12))
            ? new float[vertexCount * 4] : null;
        float[] sourceTangents = (v4 || v5) ? new float[vertexCount * 4] : null;
        for (int vertex = 0; vertex < vertexCount; vertex++) {
            int offset = vertex * COMPONENTS;
            for (int component = 0; component < COMPONENTS; component++) {
                float value = input.getFloat();
                if (!Float.isFinite(value) || Math.abs(value) > 65536.0f) {
                    throw new IllegalArgumentException("vfx_indexed_mesh_nonfinite_or_unbounded");
                }
                vertices[offset + component] = value;
            }
            if (sourceColors != null) {
                for (int c = 0; c < 4; c++) {
                    float value = input.getFloat();
                    if (!Float.isFinite(value) || value < 0 || value > 1) {
                        throw new IllegalArgumentException("vfx_indexed_mesh_source_color_invalid");
                    }
                    sourceColors[vertex * 4 + c] = value;
                }
            }
            if (sourceTangents != null) {
                int t = vertex * 4;
                for (int c = 0; c < 4; c++) {
                    float value = input.getFloat();
                    if (!Float.isFinite(value))
                        throw new IllegalArgumentException("vfx_indexed_mesh_tangent_invalid");
                    sourceTangents[t+c] = value;
                }
                float length = sourceTangents[t]*sourceTangents[t]
                    + sourceTangents[t+1]*sourceTangents[t+1]+sourceTangents[t+2]*sourceTangents[t+2];
                float dot = sourceTangents[t]*vertices[offset+5]
                    + sourceTangents[t+1]*vertices[offset+6]+sourceTangents[t+2]*vertices[offset+7];
                // V5 is the explicit UE built signed-byte frame codec, not a
                // relaxation of authored-float V4 or a synthesized normal.
                // Bound derives from orthonormal vectors rounded to1/127.
                float quantizationBound=(float)(Math.sqrt(3)/127+3.0/(4*127*127));
                if (Math.abs(length-1)>(v5?quantizationBound:0.01f) || Math.abs(dot)>(v5?quantizationBound:0.001f)
                        || Math.abs(Math.abs(sourceTangents[t+3])-1)>0.00001f)
                    throw new IllegalArgumentException("vfx_indexed_mesh_tangent_invalid");
                if(v5) {
                    for(int c=0;c<3;c++) {
                        float tangent=sourceTangents[t+c],normal=vertices[offset+5+c];
                        if(Math.abs(tangent*127-Math.round(tangent*127))>0.0001f
                                || Math.abs(normal*127-Math.round(normal*127))>0.0001f)
                            throw new IllegalArgumentException("vfx_indexed_mesh_quantized_frame_grid_invalid");
                    }
                }
            }
            float nx = vertices[offset + 5];
            float ny = vertices[offset + 6];
            float nz = vertices[offset + 7];
            float normalLengthSquared = nx * nx + ny * ny + nz * nz;
            if (normalLengthSquared < 0.90f || normalLengthSquared > 1.10f) {
                throw new IllegalArgumentException("vfx_indexed_mesh_normal_invalid");
            }
            if(v5 && Math.abs(normalLengthSquared-1)>(float)(Math.sqrt(3)/127+3.0/(4*127*127)))
                throw new IllegalArgumentException("vfx_indexed_mesh_quantized_normal_error_exceeded");
        }
        short[] indices = new short[indexCount];
        for (int index = 0; index < indexCount; index++) {
            short encoded = input.getShort();
            if ((encoded & 0xffff) >= vertexCount) {
                throw new IllegalArgumentException("vfx_indexed_mesh_index_out_of_range");
            }
            indices[index] = encoded;
        }
        if (input.hasRemaining()) {
            throw new IllegalArgumentException("vfx_indexed_mesh_trailing_data");
        }
        return new SolumVfxIndexedMesh(vertexCount, indexCount, vertices, indices,
            sourceColors, sourceTangents, uvConvention);
    }
}
