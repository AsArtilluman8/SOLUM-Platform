package com.solum.engine.render.field;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;

/**
 * Generic Stage-1 admission policy for a SOLUM Field representation.
 *
 * <p>The policy never branches on an asset or material name.  It admits only source-derived,
 * triangle surface data whose coverage and current deformation can be preserved by the supplied
 * converter.  Everything else remains visible through exact SOURCE.</p>
 */
public final class SolumFieldRepresentationPolicyV1 {
    public static final String SCHEMA = "solum.field.representation_policy/v1";
    private static final int GLB_MAGIC = 0x46546c67;
    private static final int GLB_JSON_CHUNK = 0x4e4f534a;

    public enum Coverage {
        OPAQUE,
        MASKED,
        BLENDED,
        UNKNOWN
    }

    public static final class SurfaceContract {
        public final boolean triangleSurface;
        public final boolean hasPosition;
        public final boolean hasNormal;
        public final boolean hasUv0;
        public final boolean currentDeformation;
        public final boolean deformationPreserved;
        public final boolean morphTargets;
        public final Coverage coverage;
        public final boolean materialResponsePreserved;
        public final boolean converterAvailable;

        public SurfaceContract(
                boolean triangleSurface,
                boolean hasPosition,
                boolean hasNormal,
                boolean hasUv0,
                boolean currentDeformation,
                boolean deformationPreserved,
                boolean morphTargets,
                Coverage coverage,
                boolean materialResponsePreserved,
                boolean converterAvailable) {
            this.triangleSurface = triangleSurface;
            this.hasPosition = hasPosition;
            this.hasNormal = hasNormal;
            this.hasUv0 = hasUv0;
            this.currentDeformation = currentDeformation;
            this.deformationPreserved = deformationPreserved;
            this.morphTargets = morphTargets;
            this.coverage = coverage == null ? Coverage.UNKNOWN : coverage;
            this.materialResponsePreserved = materialResponsePreserved;
            this.converterAvailable = converterAvailable;
        }
    }

    public static final class Decision {
        public final boolean fieldEligible;
        public final String actual;
        public final String reason;

        Decision(boolean fieldEligible, String reason) {
            this.fieldEligible = fieldEligible;
            this.actual = fieldEligible ? "FIELD" : "SOURCE";
            this.reason = reason;
        }

        public JSONObject toJson() {
            JSONObject out = new JSONObject();
            try {
                out.put("requested", "FIELD_IF_SAFE");
                out.put("actual", actual);
                out.put("effective", fieldEligible);
                out.put("healthy", true);
                out.put("reason", reason);
            } catch (Throwable ignored) { }
            return out;
        }
    }

    private SolumFieldRepresentationPolicyV1() { }

    public static Decision decide(SurfaceContract contract) {
        if (contract == null) return source("INVALID_METADATA");
        if (!contract.triangleSurface) return source("NON_TRIANGLE_SURFACE");
        if (!contract.hasPosition || !contract.hasNormal || !contract.hasUv0) {
            return source("REQUIRED_SURFACE_ATTRIBUTES_MISSING");
        }
        if (contract.morphTargets) return source("CURRENT_MORPH_DEFORMATION_UNSUPPORTED");
        if (contract.currentDeformation && !contract.deformationPreserved) {
            return source("CURRENT_SKIN_OR_DEFORMATION_UNSUPPORTED");
        }
        if (contract.coverage == Coverage.BLENDED
                || contract.coverage == Coverage.UNKNOWN) {
            return source("COVERAGE_SEMANTICS_UNSUPPORTED_" + contract.coverage.name());
        }
        if (!contract.materialResponsePreserved) {
            return source("MATERIAL_RESPONSE_NOT_PRESERVED");
        }
        if (!contract.converterAvailable) return source("FIELD_CONVERTER_UNAVAILABLE");
        return new Decision(true, "SOURCE_DERIVED_CURRENT_LIGHTING_SURFACE_SUPPORTED");
    }

    /**
     * Read-only GLB property inspection used by the project-stage owner view.  Names are retained
     * only as presentation labels after the property-only decision has already been made.
     */
    public static JSONObject inspectGlb(ByteBuffer source) {
        return inspectGlb(source, false);
    }

    /**
     * Inspects primitive capabilities for the exact shared-instance Field converter.
     *
     * <p>The converter is capability-driven: because gltfio shares the original immutable
     * geometry/material resources and supplies an independent Animator, arbitrary supported
     * skinning and material response are preserved without asset-specific code. Optical BLEND
     * and morph targets remain local SOURCE until their ordering/deformation contracts exist.</p>
     */
    public static JSONObject inspectGlb(
            ByteBuffer source, boolean exactSharedInstanceConverter) {
        JSONObject result = new JSONObject();
        try {
            JSONObject root = glbJson(source);
            JSONArray nodes = root.optJSONArray("nodes");
            JSONArray meshes = root.optJSONArray("meshes");
            JSONArray materials = root.optJSONArray("materials");
            if (nodes == null) nodes = new JSONArray();
            if (meshes == null) meshes = new JSONArray();
            if (materials == null) materials = new JSONArray();
            JSONArray inspected = new JSONArray();
            int field = 0;
            int sourceCount = 0;
            int renderableOrdinal = 0;
            for (int nodeIndex = 0; nodeIndex < nodes.length(); nodeIndex++) {
                JSONObject node = nodes.optJSONObject(nodeIndex);
                if (node == null || !node.has("mesh")) continue;
                int meshIndex = node.optInt("mesh", -1);
                JSONObject mesh = meshIndex >= 0 && meshIndex < meshes.length()
                    ? meshes.optJSONObject(meshIndex) : null;
                JSONArray primitives = mesh == null ? null : mesh.optJSONArray("primitives");
                if (primitives == null || primitives.length() == 0) continue;
                int currentRenderableOrdinal = renderableOrdinal++;
                boolean nodeSkinned = node.has("skin");
                for (int primitiveIndex = 0; primitiveIndex < primitives.length();
                        primitiveIndex++) {
                    JSONObject primitive = primitives.optJSONObject(primitiveIndex);
                    if (primitive == null) continue;
                    JSONObject attributes = primitive.optJSONObject("attributes");
                    if (attributes == null) attributes = new JSONObject();
                    boolean skinned = nodeSkinned || attributes.has("JOINTS_0")
                        || attributes.has("WEIGHTS_0") || attributes.has("JOINTS_1")
                        || attributes.has("WEIGHTS_1");
                    boolean morph = primitive.optJSONArray("targets") != null
                        && primitive.optJSONArray("targets").length() > 0;
                    int materialIndex = primitive.optInt("material", -1);
                    JSONObject material = materialIndex >= 0 && materialIndex < materials.length()
                        ? materials.optJSONObject(materialIndex) : null;
                    Coverage coverage = coverage(material);
                    // Stage 1 has no arbitrary glTF converter.  This is deliberate fail-closed
                    // truth, not an asset-name allow/deny list.
                    SurfaceContract contract = new SurfaceContract(
                        primitive.optInt("mode", 4) == 4,
                        attributes.has("POSITION"), attributes.has("NORMAL"),
                        attributes.has("TEXCOORD_0"), skinned,
                        exactSharedInstanceConverter && skinned,
                        morph, coverage,
                        exactSharedInstanceConverter
                            || genericMaterialPreservable(material),
                        exactSharedInstanceConverter);
                    Decision decision = decide(contract);
                    if (decision.fieldEligible) field++; else sourceCount++;
                    JSONObject row = decision.toJson();
                    row.put("label", node.optString("name", "node_" + nodeIndex));
                    row.put("nodeIndex", nodeIndex);
                    row.put("renderableOrdinal", currentRenderableOrdinal);
                    row.put("meshIndex", meshIndex);
                    row.put("primitiveIndex", primitiveIndex);
                    row.put("coverage", coverage.name());
                    row.put("skinnedOrJointWeighted", skinned);
                    row.put("morphTargets", morph);
                    row.put("hasPosition", attributes.has("POSITION"));
                    row.put("hasNormal", attributes.has("NORMAL"));
                    row.put("hasUv0", attributes.has("TEXCOORD_0"));
                    row.put("converter", exactSharedInstanceConverter
                        ? "EXACT_SHARED_GLTF_INSTANCE_V1" : "NONE");
                    row.put("deformationPreserved",
                        exactSharedInstanceConverter && skinned);
                    row.put("materialResponsePreserved",
                        exactSharedInstanceConverter
                            || genericMaterialPreservable(material));
                    inspected.put(row);
                }
            }
            result.put("schema", SCHEMA);
            result.put("owner", SolumFieldRepresentationPolicyV1.class.getSimpleName());
            result.put("assetNamesInfluenceDecision", false);
            result.put("converter", exactSharedInstanceConverter
                ? "EXACT_SHARED_GLTF_INSTANCE_V1" : "NONE");
            result.put("unseenAssetCodeChangeRequired", false);
            result.put("inspectedPrimitiveCount", inspected.length());
            result.put("fieldCount", field);
            result.put("sourceFallbackCount", sourceCount);
            result.put("entries", inspected);
            result.put("status", exactSharedInstanceConverter
                ? "CAPABILITY_CLASSIFIED_EXACT_SHARED_INSTANCE"
                : "INSPECTED_PROPERTY_ONLY_FAIL_CLOSED");
        } catch (Throwable error) {
            try {
                result.put("schema", SCHEMA);
                result.put("fieldCount", 0);
                result.put("sourceFallbackCount", 0);
                result.put("status", "SOURCE_FALLBACK_INSPECTION_FAILED");
                result.put("reason", safe(error));
            } catch (Throwable ignored) { }
        }
        return result;
    }

    private static Decision source(String reason) {
        return new Decision(false, reason);
    }

    private static Coverage coverage(JSONObject material) {
        if (material == null) return Coverage.OPAQUE;
        String alpha = material.optString("alphaMode", "OPAQUE");
        if ("OPAQUE".equals(alpha)) return Coverage.OPAQUE;
        if ("MASK".equals(alpha)) return Coverage.MASKED;
        if ("BLEND".equals(alpha)) return Coverage.BLENDED;
        return Coverage.UNKNOWN;
    }

    private static boolean genericMaterialPreservable(JSONObject material) {
        if (material == null) return true;
        JSONObject pbr = material.optJSONObject("pbrMetallicRoughness");
        boolean metallic = pbr != null && (pbr.has("metallicRoughnessTexture")
            || pbr.optDouble("metallicFactor", 1.0) > 0.05);
        JSONArray emissive = material.optJSONArray("emissiveFactor");
        boolean emissiveActive = material.has("emissiveTexture");
        if (emissive != null) {
            for (int index = 0; index < emissive.length(); index++) {
                emissiveActive |= Math.abs(emissive.optDouble(index, 0.0)) > 1.0e-5;
            }
        }
        return !metallic && !emissiveActive
            && (material.optJSONObject("extensions") == null
                || material.optJSONObject("extensions").length() == 0);
    }

    private static JSONObject glbJson(ByteBuffer source) throws Exception {
        if (source == null) throw new IllegalArgumentException("glb_buffer_missing");
        ByteBuffer data = source.duplicate().order(ByteOrder.LITTLE_ENDIAN);
        data.position(0);
        if (data.remaining() < 20 || data.getInt() != GLB_MAGIC
                || data.getInt() != 2) {
            throw new IllegalArgumentException("glb_header_invalid");
        }
        int declaredLength = data.getInt();
        if (declaredLength > data.limit() || declaredLength < 20) {
            throw new IllegalArgumentException("glb_length_invalid");
        }
        int jsonLength = data.getInt();
        int jsonType = data.getInt();
        if (jsonType != GLB_JSON_CHUNK || jsonLength < 2
                || jsonLength > data.remaining()) {
            throw new IllegalArgumentException("glb_json_chunk_invalid");
        }
        byte[] bytes = new byte[jsonLength];
        data.get(bytes);
        int end = bytes.length;
        while (end > 0 && (bytes[end - 1] == 0 || bytes[end - 1] == 0x20
                || bytes[end - 1] == '\n' || bytes[end - 1] == '\r'
                || bytes[end - 1] == '\t')) end--;
        return new JSONObject(new String(bytes, 0, end, StandardCharsets.UTF_8));
    }

    private static String safe(Throwable error) {
        String message = error == null ? "UNKNOWN" : error.getMessage();
        if (message == null || message.isEmpty()) {
            message = error == null ? "UNKNOWN" : error.getClass().getSimpleName();
        }
        return message.replace('\n', '_').replace('\r', '_');
    }
}
