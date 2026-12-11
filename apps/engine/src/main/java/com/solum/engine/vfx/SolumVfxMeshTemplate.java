package com.solum.engine.vfx;

import android.content.res.AssetManager;

/**
 * Hash-gated authored mesh template. V1 preserves the original four-vertex ABI; V2 carries a
 * bounded indexed triangle mesh. This is resource data, not a procedural stand-in.
 */
final class SolumVfxMeshTemplate {
    static final String SCHEMA_V1 = "SOLUM_VFX_MESH_TEMPLATE_V1";
    static final int COMPONENTS = 8; // xyz, uv, normal xyz
    // Same uint16 source-index domain as IndexedMesh.decode. Upload ring
    // capacity is checked separately; a legal source mesh is not a tiny fixture.
    static final int MAX_VERTICES = 65535;
    static final int MAX_INDICES = 49152;

    final String resourceId;
    final long revision;
    final int vertexCount;
    final int indexCount;
    final boolean indexed;
    final SolumVfxResourceCatalog.MeshCoordinateBasis coordinateBasis;
    final float[] vertices;
    final short[] indices;
    final float[] sourceColors;
    final float[] sourceTangents;
    // Cold derived fallback for ordinary lit surfaces; never source authority.
    final float[] surfaceTangents;
    final SolumVfxSurfaceNative.Resource surfaceResource;
    final String unresolvedSurfaceReceipt;
    final String singularSurfaceReceipt;
    final int uvConvention;

    private SolumVfxMeshTemplate(
            String resourceId, long revision, int vertexCount, int indexCount,
            boolean indexed, SolumVfxResourceCatalog.MeshCoordinateBasis coordinateBasis,
            float[] vertices, short[] indices, float[] sourceColors, float[] sourceTangents, int uvConvention) {
        this.resourceId = resourceId;
        this.revision = revision;
        this.vertexCount = vertexCount;
        this.indexCount = indexCount;
        this.indexed = indexed;
        this.coordinateBasis = coordinateBasis == null
            ? SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP : coordinateBasis;
        this.vertices = vertices;
        this.indices = indices;
        this.sourceColors = sourceColors;
        this.sourceTangents = sourceTangents;
        float[] frames=null;
        String surfaceReason="UV_FRAME_UNRESOLVED";
        if(indexed)try {
            SolumVfxSurfaceNative.requireKernel();
            frames=sourceTangents!=null?sourceTangents:SolumVfxSurfaceNative.deriveUv(vertices,indices);
        } catch(LinkageError unavailable) {surfaceReason="CPP_SURFACE_KERNEL_UNAVAILABLE";}
        this.surfaceTangents=frames;
        this.surfaceResource=frames==null?null:new SolumVfxSurfaceNative.Resource(vertices,frames,sourceColors,indices);
        // Prebuilt cold, appended at most once to the current bounded status.
        String receipt=" OWNER=VFX_INDEXED_LIT_SURFACE INPUT_STATE=mesh:"+resourceId;
        this.unresolvedSurfaceReceipt=receipt+" REASON_CODE="+surfaceReason
            +" EXPECTED=usable_CPP_UV_tangent_frame ACTUAL="+surfaceReason+" ACTION_TAKEN=SOURCE_legacy_frame";
        this.singularSurfaceReceipt=receipt+" REASON_CODE=SURFACE_TRANSFORM_SINGULAR"
            +" EXPECTED=invertible_TRS ACTUAL=zero_or_nearsingular_basis ACTION_TAKEN=SOURCE_legacy_frame";
        this.uvConvention = uvConvention;
    }

    static SolumVfxMeshTemplate load(
            AssetManager assets, SolumVfxResourceCatalog.Resource descriptor) throws Exception {
        if (descriptor == null || descriptor.type != SolumVfxResourceCatalog.Type.MESH
                || descriptor.vertexCount < 3 || descriptor.vertexCount > MAX_VERTICES
                || descriptor.indexCount < 3 || descriptor.indexCount > MAX_INDICES
                || descriptor.indexCount % 3 != 0
                || descriptor.packagedPath.startsWith("procedural:")) {
            throw new IllegalArgumentException("vfx_mesh_template_contract_unsupported");
        }
        byte[] payload = SolumVfxHeroResources.readVerified(assets, descriptor);
        if (payload.length >= 8
                && payload[0] == 'S' && payload[1] == 'V' && payload[2] == 'X'
                && payload[3] == 'M' && payload[4] == 'E' && payload[5] == 'S'
                && payload[6] == 'H' && (payload[7] == '2' || payload[7] == '3' || payload[7] == '4' || payload[7] == '5')) {
            SolumVfxIndexedMesh mesh = SolumVfxIndexedMesh.decode(
                payload, descriptor.vertexCount, descriptor.indexCount);
            return new SolumVfxMeshTemplate(descriptor.id, descriptor.revision,
                mesh.vertexCount, mesh.indexCount, true, descriptor.meshCoordinateBasis,
                mesh.vertices, mesh.indices, mesh.sourceColors, mesh.sourceTangents, mesh.uvConvention);
        }
        if (descriptor.vertexCount != 4 || descriptor.indexCount != 6) {
            throw new IllegalArgumentException("vfx_mesh_template_v2_payload_required");
        }
        String[] raw = new String(payload, "UTF-8").split("\\r?\\n");
        int line = 0;
        while (line < raw.length && raw[line].trim().isEmpty()) line++;
        if (line >= raw.length || !SCHEMA_V1.equals(raw[line++].trim())) {
            throw new IllegalArgumentException("vfx_mesh_template_schema_mismatch");
        }
        float[] vertices = new float[descriptor.vertexCount * COMPONENTS];
        int vertex = 0;
        String indexLine = null;
        while (line < raw.length) {
            String value = raw[line++].trim();
            if (value.isEmpty() || value.startsWith("#")) continue;
            if (vertex < descriptor.vertexCount) {
                String[] components = value.split(",");
                if (components.length != COMPONENTS) {
                    throw new IllegalArgumentException("vfx_mesh_template_vertex_width");
                }
                for (int component = 0; component < COMPONENTS; component++) {
                    float parsed = Float.parseFloat(components[component].trim());
                    if (!Float.isFinite(parsed)) {
                        throw new IllegalArgumentException("vfx_mesh_template_nonfinite");
                    }
                    vertices[vertex * COMPONENTS + component] = parsed;
                }
                float nx = vertices[vertex * COMPONENTS + 5];
                float u = vertices[vertex * COMPONENTS + 3];
                float v = vertices[vertex * COMPONENTS + 4];
                if (u < 0 || u >= 1 || v < 0 || v >= 1) {
                    // This ABI uses frame-local UV; wrap outside the selected atlas
                    // cell is unsupported, never silently sample another frame.
                    throw new IllegalArgumentException("vfx_mesh_template_uv_outside_frame");
                }
                float ny = vertices[vertex * COMPONENTS + 6];
                float nz = vertices[vertex * COMPONENTS + 7];
                float normalLength = nx * nx + ny * ny + nz * nz;
                if (normalLength < 0.98f || normalLength > 1.02f) {
                    throw new IllegalArgumentException("vfx_mesh_template_normal_invalid");
                }
                vertex++;
            } else if (indexLine == null) {
                indexLine = value;
            } else {
                throw new IllegalArgumentException("vfx_mesh_template_trailing_data");
            }
        }
        if (vertex != descriptor.vertexCount || indexLine == null) {
            throw new IllegalArgumentException("vfx_mesh_template_incomplete");
        }
        String[] encodedIndices = indexLine.split(",");
        if (encodedIndices.length != descriptor.indexCount) {
            throw new IllegalArgumentException("vfx_mesh_template_index_count");
        }
        short[] indices = new short[descriptor.indexCount];
        short[] required = {0, 1, 2, 2, 3, 0};
        for (int index = 0; index < indices.length; index++) {
            int parsed = Integer.parseInt(encodedIndices[index].trim());
            if (parsed < 0 || parsed >= descriptor.vertexCount || parsed != required[index]) {
                throw new IllegalArgumentException("vfx_mesh_template_topology_unsupported");
            }
            indices[index] = (short)parsed;
        }
        return new SolumVfxMeshTemplate(descriptor.id, descriptor.revision,
            descriptor.vertexCount, descriptor.indexCount, false,
            descriptor.meshCoordinateBasis, vertices, indices, null, null, 0);
    }
}
