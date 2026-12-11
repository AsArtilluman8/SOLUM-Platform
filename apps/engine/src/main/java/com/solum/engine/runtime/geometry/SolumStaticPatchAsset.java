package com.solum.engine.runtime.geometry;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Asset-neutral parser and validator for Prism STATIC_PATCH_V1 packages.
 *
 * <p>The class owns no Meadow, UE or Filament policy. Import adapters produce one canonical
 * manifest; render adapters consume the same immutable patch list. Any incomplete/corrupt package
 * fails before a renderable is created, so the caller can restore the legacy representation for
 * the whole asset rather than drawing a partial population.</p>
 */
public final class SolumStaticPatchAsset {
    public static final String SCHEMA = "solum.prism.static_patch_asset/v1";
    public static final String REPRESENTATION = "STATIC_PATCH_V1";

    public static final class Patch {
        public final int index;
        public final int baseInstance;
        public final int instanceCount;
        public final int positionByteOffset;
        public final int positionByteSize;
        public final int vertexCount;
        public final int indexCount;
        public final float[] restBoundsMin;
        public final float[] restBoundsMax;
        public final float[] interactionBoundsMin;
        public final float[] interactionBoundsMax;
        public final float[] activationBoundsMin;
        public final float[] activationBoundsMax;

        private Patch(JSONObject row, int expectedIndex) throws JSONException {
            index = row.getInt("index");
            require(index == expectedIndex, "patch_index_" + expectedIndex);
            baseInstance = positiveOrZero(row.getInt("baseInstance"), "patch_base");
            instanceCount = positive(row.getInt("instanceCount"), "patch_instances");
            positionByteOffset = positiveOrZero(
                row.getInt("positionByteOffset"), "patch_position_offset");
            positionByteSize = positive(
                row.getInt("positionByteSize"), "patch_position_size");
            vertexCount = positive(row.getInt("vertexCount"), "patch_vertices");
            indexCount = positive(row.getInt("indexCount"), "patch_indices");
            require(vertexCount <= 65_535, "patch_vertex_limit_" + index);
            require(indexCount % 3 == 0, "patch_index_alignment_" + index);
            require(positionByteSize == Math.multiplyExact(vertexCount, 12),
                "patch_position_stride_" + index);
            restBoundsMin = vec3(row.getJSONArray("restBoundsMin"), "rest_min");
            restBoundsMax = vec3(row.getJSONArray("restBoundsMax"), "rest_max");
            interactionBoundsMin = vec3(
                row.getJSONArray("interactionBoundsMin"), "interaction_min");
            interactionBoundsMax = vec3(
                row.getJSONArray("interactionBoundsMax"), "interaction_max");
            activationBoundsMin = vec3(
                row.getJSONArray("activationBoundsMin"), "activation_min");
            activationBoundsMax = vec3(
                row.getJSONArray("activationBoundsMax"), "activation_max");
            for (int axis = 0; axis < 3; axis++) {
                require(restBoundsMin[axis] <= restBoundsMax[axis],
                    "rest_bounds_" + index + "_" + axis);
                require(interactionBoundsMin[axis] <= restBoundsMin[axis]
                        && interactionBoundsMax[axis] >= restBoundsMax[axis],
                    "interaction_contains_rest_" + index + "_" + axis);
                require(activationBoundsMin[axis] <= restBoundsMin[axis]
                        && activationBoundsMax[axis] >= restBoundsMax[axis],
                    "activation_contains_rest_" + index + "_" + axis);
            }
        }
    }

    private final String assetId;
    private final String capabilityStatus;
    private final String visibilityDepthPolicy;
    private final String payloadPath;
    private final int payloadSize;
    private final String payloadSha256;
    private final int instanceCount;
    private final int expandedVertexCount;
    private final int expandedIndexCount;
    private final int triangleCount;
    private final int baseVertexCount;
    private final int baseIndexCount;
    private final String instanceTransformSource;
    private final boolean doubleSided;
    private final String baseVertexPayloadSha256;
    private final String baseIndexPayloadSha256;
    private final String instanceTransformSha256;
    private final String deformationProgramId;
    private final String deformationRuntimeAdapterId;
    private final List<Patch> patches;

    public SolumStaticPatchAsset(byte[] manifestPayload) throws JSONException {
        require(manifestPayload != null && manifestPayload.length > 0, "manifest_empty");
        JSONObject manifest = new JSONObject(new String(
            manifestPayload, StandardCharsets.UTF_8));
        require(SCHEMA.equals(manifest.getString("schema")), "manifest_schema");
        require(REPRESENTATION.equals(manifest.getString("representation")),
            "manifest_representation");
        assetId = nonEmpty(manifest.getString("assetId"), "asset_id");
        JSONObject capability = manifest.getJSONObject("capability");
        capabilityStatus = nonEmpty(capability.getString("status"), "capability_status");
        require(!"LEGACY_ONLY".equals(capabilityStatus), "capability_legacy_only");
        require(capability.getJSONArray("reasons").length() == 0,
            "capability_rejection_reasons");
        visibilityDepthPolicy = nonEmpty(
            capability.getString("visibilityDepthPolicy"), "visibility_policy");
        deformationProgramId = nonEmpty(
            capability.getString("deformationProgramId"), "deformation_program");
        deformationRuntimeAdapterId = nonEmpty(
            capability.getString("deformationRuntimeAdapterId"),
            "deformation_runtime_adapter");

        JSONObject contract = manifest.getJSONObject("contract");
        instanceCount = positive(contract.getInt("instanceCount"), "instance_count");
        int patchCount = positive(contract.getInt("patchCount"), "patch_count");
        baseVertexCount = positive(contract.getInt("baseVertexCount"), "base_vertices");
        baseIndexCount = positive(contract.getInt("baseIndexCount"), "base_indices");
        expandedVertexCount = positive(
            contract.getInt("expandedVertexCount"), "expanded_vertices");
        expandedIndexCount = positive(
            contract.getInt("expandedIndexCount"), "expanded_indices");
        triangleCount = positive(contract.getInt("triangleCount"), "triangles");
        require("FLOAT3_LITTLE_ENDIAN_WORLD_METERS".equals(
                contract.getString("positionFormat")), "position_format");
        require(contract.getInt("positionStrideBytes") == 12, "position_stride");
        instanceTransformSource = nonEmpty(
            contract.getString("instanceTransformSource"), "instance_transform_source");
        require(!instanceTransformSource.contains("/")
                && !instanceTransformSource.contains(".."),
            "instance_transform_source_scope");
        require("ROW_MAJOR_FLOAT3X4_LITTLE_ENDIAN".equals(
                contract.getString("instanceTransformFormat")),
            "instance_transform_format");
        require(contract.getInt("instanceTransformStrideBytes") == 48,
            "instance_transform_stride");
        doubleSided = contract.getBoolean("doubleSided");
        require(expandedVertexCount == Math.multiplyExact(instanceCount, baseVertexCount),
            "expanded_vertex_total");
        require(expandedIndexCount == Math.multiplyExact(instanceCount, baseIndexCount),
            "expanded_index_total");
        require(triangleCount == expandedIndexCount / 3, "triangle_total");

        JSONObject payload = manifest.getJSONObject("payload");
        payloadPath = nonEmpty(payload.getString("path"), "payload_path");
        require(!payloadPath.contains("/") && !payloadPath.contains(".."),
            "payload_path_scope");
        payloadSize = positive(payload.getInt("size"), "payload_size");
        payloadSha256 = payload.getString("sha256");
        require(payloadSha256.matches("[0-9a-f]{64}"), "payload_hash");
        require(payloadSize == Math.multiplyExact(expandedVertexCount, 12),
            "payload_contract_size");

        JSONObject source = manifest.getJSONObject("source");
        baseVertexPayloadSha256 = hash(
            source.getString("baseVertexPayloadSha256"), "base_vertex_hash");
        baseIndexPayloadSha256 = hash(
            source.getString("baseIndexPayloadSha256"), "base_index_hash");
        instanceTransformSha256 = hash(
            source.getJSONObject(instanceTransformSource).getString("sha256"),
            "instance_transform_hash");

        JSONArray rows = manifest.getJSONArray("patches");
        require(rows.length() == patchCount, "patch_rows");
        List<Patch> parsed = new ArrayList<>(patchCount);
        int accumulatedInstances = 0;
        int accumulatedBytes = 0;
        int accumulatedVertices = 0;
        int accumulatedIndices = 0;
        for (int index = 0; index < rows.length(); index++) {
            Patch patch = new Patch(rows.getJSONObject(index), index);
            require(patch.baseInstance == accumulatedInstances,
                "patch_instance_partition_" + index);
            require(patch.positionByteOffset == accumulatedBytes,
                "patch_payload_partition_" + index);
            require(patch.vertexCount == Math.multiplyExact(
                    patch.instanceCount, baseVertexCount),
                "patch_vertex_count_" + index);
            require(patch.indexCount == Math.multiplyExact(
                    patch.instanceCount, baseIndexCount),
                "patch_index_count_" + index);
            accumulatedInstances += patch.instanceCount;
            accumulatedBytes += patch.positionByteSize;
            accumulatedVertices += patch.vertexCount;
            accumulatedIndices += patch.indexCount;
            parsed.add(patch);
        }
        require(accumulatedInstances == instanceCount, "instance_partition_total");
        require(accumulatedBytes == payloadSize, "payload_partition_total");
        require(accumulatedVertices == expandedVertexCount, "vertex_partition_total");
        require(accumulatedIndices == expandedIndexCount, "index_partition_total");
        patches = Collections.unmodifiableList(parsed);
    }

    public void verifyPayload(byte[] payload) throws Exception {
        require(payload != null && payload.length == payloadSize, "payload_size_readback");
        require(payloadSha256.equals(sha256(payload)), "payload_hash_readback");
    }

    public String getAssetId() { return assetId; }
    public String getCapabilityStatus() { return capabilityStatus; }
    public String getVisibilityDepthPolicy() { return visibilityDepthPolicy; }
    public String getPayloadPath() { return payloadPath; }
    public int getPayloadSize() { return payloadSize; }
    public int getInstanceCount() { return instanceCount; }
    public int getExpandedVertexCount() { return expandedVertexCount; }
    public int getExpandedIndexCount() { return expandedIndexCount; }
    public int getTriangleCount() { return triangleCount; }
    public int getBaseVertexCount() { return baseVertexCount; }
    public int getBaseIndexCount() { return baseIndexCount; }
    public String getInstanceTransformSource() { return instanceTransformSource; }
    public boolean isDoubleSided() { return doubleSided; }
    public String getDeformationProgramId() { return deformationProgramId; }
    public String getDeformationRuntimeAdapterId() { return deformationRuntimeAdapterId; }
    public List<Patch> getPatches() { return patches; }

    public void verifyBasePayloadIdentity(
            String vertexPayloadSha256,
            String indexPayloadSha256) {
        require(baseVertexPayloadSha256.equals(vertexPayloadSha256),
            "base_vertex_hash_readback");
        require(baseIndexPayloadSha256.equals(indexPayloadSha256),
            "base_index_hash_readback");
    }

    public void verifyInstanceTransforms(byte[] payload) throws Exception {
        require(payload != null
                && payload.length >= Math.multiplyExact(instanceCount, 48),
            "instance_transform_size_readback");
        require(instanceTransformSha256.equals(sha256(payload)),
            "instance_transform_hash_readback");
    }

    private static float[] vec3(JSONArray values, String name) throws JSONException {
        require(values.length() == 3, name + "_components");
        return new float[] {
            finite((float)values.getDouble(0), name),
            finite((float)values.getDouble(1), name),
            finite((float)values.getDouble(2), name),
        };
    }

    private static float finite(float value, String name) {
        require(Float.isFinite(value), name + "_finite");
        return value;
    }

    private static int positive(int value, String name) {
        require(value > 0, name);
        return value;
    }

    private static int positiveOrZero(int value, String name) {
        require(value >= 0, name);
        return value;
    }

    private static String nonEmpty(String value, String name) {
        require(value != null && !value.trim().isEmpty(), name);
        return value;
    }

    private static String hash(String value, String name) {
        require(value != null && value.matches("[0-9a-f]{64}"), name);
        return value;
    }

    private static String sha256(byte[] payload) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(payload);
        StringBuilder result = new StringBuilder(64);
        for (byte value : digest) {
            result.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return result.toString();
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalArgumentException(reason);
    }
}
