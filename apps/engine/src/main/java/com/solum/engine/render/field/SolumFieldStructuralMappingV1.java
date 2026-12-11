package com.solum.engine.render.field;

import com.google.android.filament.Box;
import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.TransformManager;
import com.google.android.filament.gltfio.FilamentAsset;
import com.google.android.filament.gltfio.FilamentInstance;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Stable, asset-name-independent mapping between separately-created gltfio instances.
 *
 * <p>{@link FilamentInstance#getEntities()} exposes an instance-local list, not a documented
 * cross-asset identity.  This owner captures the immutable node structure before SOURCE is
 * animated, then performs a one-to-one structural join.  Names and Filament entity ids are
 * emitted only as diagnostics.  Missing or ambiguous rows remain local SOURCE.</p>
 */
public final class SolumFieldStructuralMappingV1 {
    public static final String SCHEMA = "solum.field.structural_mapping/v1";
    private static final float FLOAT_QUANTUM = 1.0e-4f;

    public static final class Capture {
        final long generation;
        final int[] entities;
        final Node[] nodes;

        Capture(long generation, int[] entities, Node[] nodes) {
            this.generation = generation;
            this.entities = entities;
            this.nodes = nodes;
        }

        public int size() { return entities.length; }
    }

    public static final class Result {
        private final Capture source;
        private final Capture primary;
        private final Capture fallback;
        private final int[] primaryBySourceOrdinal;
        private final int[] fallbackBySourceOrdinal;
        private final int[] primaryOrdinalBySourceOrdinal;
        private final int[] fallbackOrdinalBySourceOrdinal;
        private final boolean createValid;
        private final String reason;
        private final String classification;
        private final String sourceSha256;
        private final String candidateSha256;
        private final int mappedNodes;
        private final int mappedRenderables;
        private final int ambiguousNodes;
        private final int sourceOnlyNodes;
        private final int candidateOnlyNodes;
        private final int firstPositionalMismatch;

        Result(Capture source, Capture primary, Capture fallback,
                Match primaryMatch, Match fallbackMatch,
                String sourceSha256, String candidateSha256) {
            this.source = source;
            this.primary = primary;
            this.fallback = fallback;
            this.sourceSha256 = safe(sourceSha256, "UNKNOWN");
            this.candidateSha256 = safe(candidateSha256, "UNKNOWN");
            primaryBySourceOrdinal = new int[source.size()];
            fallbackBySourceOrdinal = new int[source.size()];
            primaryOrdinalBySourceOrdinal = new int[source.size()];
            fallbackOrdinalBySourceOrdinal = new int[source.size()];
            Arrays.fill(primaryOrdinalBySourceOrdinal, -1);
            Arrays.fill(fallbackOrdinalBySourceOrdinal, -1);
            int nodes = 0;
            int renderables = 0;
            for (int ordinal = 0; ordinal < source.size(); ordinal++) {
                int p = primaryMatch.targetOrdinal[ordinal];
                int f = fallbackMatch.targetOrdinal[ordinal];
                if (p < 0 || f < 0) continue;
                primaryBySourceOrdinal[ordinal] = primary.entities[p];
                fallbackBySourceOrdinal[ordinal] = fallback.entities[f];
                primaryOrdinalBySourceOrdinal[ordinal] = p;
                fallbackOrdinalBySourceOrdinal[ordinal] = f;
                nodes++;
                if (source.nodes[ordinal].hasRenderable) renderables++;
            }
            mappedNodes = nodes;
            mappedRenderables = renderables;
            ambiguousNodes = Math.max(primaryMatch.ambiguous, fallbackMatch.ambiguous);
            sourceOnlyNodes = Math.max(primaryMatch.sourceOnly, fallbackMatch.sourceOnly);
            candidateOnlyNodes = Math.max(primaryMatch.candidateOnly, fallbackMatch.candidateOnly);
            firstPositionalMismatch = firstPositionalMismatch(source, primary);
            boolean knownHashMismatch = known(this.sourceSha256)
                && known(this.candidateSha256)
                && !this.sourceSha256.equalsIgnoreCase(this.candidateSha256);
            createValid = !knownHashMismatch && mappedRenderables > 0;
            classification = classify(source, primary, primaryMatch, knownHashMismatch,
                firstPositionalMismatch);
            reason = knownHashMismatch
                ? "STALE_GENERATION_SOURCE_PAYLOAD_SHA_MISMATCH"
                : mappedRenderables == 0
                    ? "NO_UNAMBIGUOUS_RENDERABLE_STRUCTURAL_MAPPING"
                    : mappedNodes == source.size()
                        ? "VALIDATED_STABLE_STRUCTURAL_MAPPING_FULL"
                        : "VALIDATED_STABLE_STRUCTURAL_MAPPING_PARTIAL_LOCAL_SOURCE";
        }

        public boolean createValid() { return createValid; }
        public String reason() { return reason; }
        public String classification() { return classification; }
        public int mappedNodeCount() { return mappedNodes; }
        public int mappedRenderableCount() { return mappedRenderables; }
        public int[] primaryEntitiesBySourceOrdinal() {
            return primaryBySourceOrdinal.clone();
        }
        public int[] fallbackEntitiesBySourceOrdinal() {
            return fallbackBySourceOrdinal.clone();
        }

        public JSONObject toJson() {
            JSONObject out = new JSONObject();
            try {
                out.put("schema", SCHEMA);
                out.put("mappingOwner", SolumFieldStructuralMappingV1.class.getSimpleName());
                out.put("identityContract", "STRUCTURE_AND_EXACT_PAYLOAD_PROVENANCE");
                out.put("entityIdUsedAsCrossCloneIdentity", false);
                out.put("assetNameUsedAsDecisionIdentity", false);
                out.put("sourceGeneration", source.generation);
                out.put("primaryGeneration", primary.generation);
                out.put("fallbackGeneration", fallback.generation);
                out.put("sourcePayloadSha256", sourceSha256);
                out.put("candidatePayloadSha256", candidateSha256);
                out.put("payloadIdentity", known(sourceSha256) && known(candidateSha256)
                    ? sourceSha256.equalsIgnoreCase(candidateSha256) : JSONObject.NULL);
                out.put("sourceCount", source.size());
                out.put("primaryCount", primary.size());
                out.put("fallbackCount", fallback.size());
                out.put("firstPositionalMismatchIndex", firstPositionalMismatch);
                out.put("classification", classification);
                out.put("createValid", createValid);
                out.put("reason", reason);
                out.put("mappedNodes", mappedNodes);
                out.put("mappedRenderables", mappedRenderables);
                out.put("ambiguousNodes", ambiguousNodes);
                out.put("sourceOnlyNodes", sourceOnlyNodes);
                out.put("candidateOnlyNodes", candidateOnlyNodes);
                out.put("topologyReadback", "UNAVAILABLE_R25_PUBLIC_API");
                out.put("geometryHandleReadback", "UNAVAILABLE_R25_PUBLIC_API");
                out.put("geometryIdentity", known(sourceSha256) && sourceSha256.equalsIgnoreCase(
                    candidateSha256) ? "EXACT_GLB_PAYLOAD_SHA256" : "STRUCTURAL_ONLY");
                out.put("boundedDiff", boundedDiff());
            } catch (Throwable ignored) { }
            return out;
        }

        private JSONArray boundedDiff() {
            JSONArray rows = new JSONArray();
            int center = firstPositionalMismatch < 0 ? 0 : firstPositionalMismatch;
            int start = Math.max(0, center - 4);
            int end = Math.min(source.size(), center + 6);
            for (int sourceOrdinal = start; sourceOrdinal < end; sourceOrdinal++) {
                JSONObject row = new JSONObject();
                try {
                    row.put("sourceOrdinal", sourceOrdinal);
                    row.put("source", source.nodes[sourceOrdinal].toJson());
                    int p = primaryOrdinalBySourceOrdinal[sourceOrdinal];
                    int f = fallbackOrdinalBySourceOrdinal[sourceOrdinal];
                    row.put("mappedPrimaryOrdinal", p);
                    row.put("mappedFallbackOrdinal", f);
                    row.put("primary", p < 0 ? JSONObject.NULL : primary.nodes[p].toJson());
                    row.put("fallback", f < 0 ? JSONObject.NULL : fallback.nodes[f].toJson());
                    row.put("localFallback", p < 0 || f < 0);
                    row.put("positionalPrimary", sourceOrdinal < primary.size()
                        ? primary.nodes[sourceOrdinal].toJson() : JSONObject.NULL);
                } catch (Throwable ignored) { }
                rows.put(row);
            }
            return rows;
        }
    }

    private static final class Match {
        final int[] targetOrdinal;
        int ambiguous;
        int sourceOnly;
        int candidateOnly;

        Match(int count) {
            targetOrdinal = new int[count];
            Arrays.fill(targetOrdinal, -1);
        }
    }

    private static final class Node {
        int ordinal;
        int entity;
        int parentOrdinal;
        int childCount;
        boolean hasTransform;
        boolean hasRenderable;
        float[] localTransform = new float[0];
        int primitiveCount;
        int instanceCount;
        int morphTargetCount;
        int jointMembershipCount;
        float[] center = new float[0];
        float[] extent = new float[0];
        String primitiveFingerprint = "NONE";
        String materialFingerprint = "NONE";
        String diagnosticName = "UNNAMED";
        String ownKey;
        String subtreeKey;
        String structuralKey;

        JSONObject toJson() {
            JSONObject out = new JSONObject();
            try {
                out.put("ordinal", ordinal);
                out.put("entityIdDiagnosticOnly", entity);
                out.put("nameDiagnosticOnly", diagnosticName);
                out.put("renderableComponent", hasRenderable);
                out.put("transformComponent", hasTransform);
                out.put("parentOrdinalDiagnosticOnly", parentOrdinal);
                out.put("parentStructuralKey", structuralKey == null
                    ? "UNAVAILABLE" : parentPrefix(structuralKey));
                out.put("childCount", childCount);
                out.put("primitiveCount", primitiveCount);
                out.put("primitiveOrdinals", ordinalArray(primitiveCount));
                out.put("topology", "UNAVAILABLE_R25_PUBLIC_API");
                out.put("instanceCount", instanceCount);
                out.put("morphTargetCount", morphTargetCount);
                out.put("jointMembershipCount", jointMembershipCount);
                out.put("boundsCenter", floatArray(center));
                out.put("boundsHalfExtent", floatArray(extent));
                out.put("localTransform", floatArray(localTransform));
                out.put("primitiveAttributeFingerprint", primitiveFingerprint);
                out.put("materialSlotFingerprint", materialFingerprint);
                out.put("materialSlotCount", primitiveCount);
                out.put("geometryFingerprint", sha(ownKey == null ? "" : ownKey));
                out.put("structuralKey", structuralKey);
            } catch (Throwable ignored) { }
            return out;
        }
    }

    private SolumFieldStructuralMappingV1() { }

    public static Capture capture(Engine engine, FilamentInstance instance, long generation) {
        if (engine == null || instance == null) {
            return new Capture(generation, new int[0], new Node[0]);
        }
        int[] entities = instance.getEntities();
        if (entities == null) entities = new int[0];
        entities = entities.clone();
        Node[] nodes = new Node[entities.length];
        Map<Integer, Integer> ordinals = new HashMap<>();
        for (int i = 0; i < entities.length; i++) ordinals.put(entities[i], i);
        TransformManager tm = engine.getTransformManager();
        RenderableManager rm = engine.getRenderableManager();
        FilamentAsset asset = instance.getAsset();
        for (int ordinal = 0; ordinal < entities.length; ordinal++) {
            Node node = new Node();
            nodes[ordinal] = node;
            node.ordinal = ordinal;
            node.entity = entities[ordinal];
            node.diagnosticName = asset == null ? "UNAVAILABLE"
                : safe(asset.getName(node.entity), "UNNAMED");
            node.hasTransform = tm.hasComponent(node.entity);
            node.parentOrdinal = -1;
            if (node.hasTransform) {
                int ti = tm.getInstance(node.entity);
                Integer parent = ordinals.get(tm.getParent(ti));
                node.parentOrdinal = tm.getParent(ti) == 0 ? -1
                    : parent == null ? -2 : parent;
                node.localTransform = new float[16];
                tm.getTransform(ti, node.localTransform);
            }
            node.hasRenderable = rm.hasComponent(node.entity);
            if (node.hasRenderable) captureRenderable(rm, node);
        }
        for (Node node : nodes) {
            if (node.parentOrdinal >= 0 && node.parentOrdinal < nodes.length) {
                nodes[node.parentOrdinal].childCount++;
            }
        }
        captureJointMembership(instance, nodes, ordinals);
        for (Node node : nodes) node.ownKey = ownKey(node);
        boolean[] visiting = new boolean[nodes.length];
        for (int i = 0; i < nodes.length; i++) subtreeKey(nodes, i, visiting);
        for (int i = 0; i < nodes.length; i++) {
            nodes[i].structuralKey = lineageKey(nodes, i, new boolean[nodes.length]);
        }
        return new Capture(generation, entities, nodes);
    }

    public static Result map(Capture source, Engine engine,
            FilamentInstance primary, FilamentInstance fallback,
            long primaryGeneration, long fallbackGeneration,
            String sourceSha256, String candidateSha256) {
        Capture safeSource = source == null
            ? new Capture(0L, new int[0], new Node[0]) : source;
        Capture p = capture(engine, primary, primaryGeneration);
        Capture f = capture(engine, fallback, fallbackGeneration);
        return new Result(safeSource, p, f, match(safeSource, p), match(safeSource, f),
            sourceSha256, candidateSha256);
    }

    private static Match match(Capture source, Capture target) {
        Match result = new Match(source.size());
        Map<String, List<Integer>> sourceGroups = groups(source.nodes);
        Map<String, List<Integer>> targetGroups = groups(target.nodes);
        boolean[] targetUsed = new boolean[target.size()];
        for (Map.Entry<String, List<Integer>> entry : sourceGroups.entrySet()) {
            List<Integer> from = entry.getValue();
            List<Integer> to = targetGroups.get(entry.getKey());
            if (to == null || to.isEmpty()) {
                result.sourceOnly += from.size();
                continue;
            }
            if (from.size() != 1 || to.size() != 1) {
                result.ambiguous += from.size();
                continue;
            }
            result.targetOrdinal[from.get(0)] = to.get(0);
            targetUsed[to.get(0)] = true;
        }
        for (int i = 0; i < targetUsed.length; i++) {
            if (!targetUsed[i]) result.candidateOnly++;
        }
        // A mapped child is usable only if its entire parent chain is mapped consistently.
        boolean changed;
        do {
            changed = false;
            for (int s = 0; s < result.targetOrdinal.length; s++) {
                int t = result.targetOrdinal[s];
                if (t < 0) continue;
                int sp = source.nodes[s].parentOrdinal;
                int tp = target.nodes[t].parentOrdinal;
                if ((sp < 0) != (tp < 0)
                        || (sp >= 0 && (sp >= result.targetOrdinal.length
                            || result.targetOrdinal[sp] != tp))) {
                    result.targetOrdinal[s] = -1;
                    result.sourceOnly++;
                    changed = true;
                }
            }
        } while (changed);
        return result;
    }

    private static Map<String, List<Integer>> groups(Node[] nodes) {
        Map<String, List<Integer>> out = new LinkedHashMap<>();
        for (Node node : nodes) {
            List<Integer> group = out.get(node.structuralKey);
            if (group == null) {
                group = new ArrayList<>();
                out.put(node.structuralKey, group);
            }
            group.add(node.ordinal);
        }
        return out;
    }

    private static void captureRenderable(RenderableManager rm, Node node) {
        int ri = rm.getInstance(node.entity);
        node.primitiveCount = rm.getPrimitiveCount(ri);
        node.instanceCount = rm.getInstanceCount(ri);
        node.morphTargetCount = rm.getMorphTargetCount(ri);
        Box box = rm.getAxisAlignedBoundingBox(ri, new Box());
        node.center = box.getCenter().clone();
        node.extent = box.getHalfExtent().clone();
        StringBuilder primitives = new StringBuilder();
        StringBuilder materials = new StringBuilder();
        for (int primitive = 0; primitive < node.primitiveCount; primitive++) {
            List<String> attributes = new ArrayList<>();
            for (Object attribute : rm.getEnabledAttributesAt(ri, primitive)) {
                attributes.add(String.valueOf(attribute));
            }
            Collections.sort(attributes);
            primitives.append(primitive).append(':').append(attributes).append(';');
            MaterialInstance mi = rm.getMaterialInstanceAt(ri, primitive);
            materials.append(primitive).append(':').append(materialKey(mi)).append(';');
        }
        node.primitiveFingerprint = sha(primitives.toString());
        node.materialFingerprint = sha(materials.toString());
    }

    private static String materialKey(MaterialInstance instance) {
        if (instance == null || instance.getMaterial() == null) return "NULL";
        Material material = instance.getMaterial();
        List<String> requiredAttributes = new ArrayList<>();
        for (Object attribute : material.getRequiredAttributes()) {
            requiredAttributes.add(String.valueOf(attribute));
        }
        Collections.sort(requiredAttributes);
        return material.getShading() + "|" + material.getBlendingMode() + "|"
            + material.getTransparencyMode() + "|" + material.getVertexDomain() + "|"
            + material.getCullingMode() + "|" + material.isDoubleSided() + "|"
            + material.isAlphaToCoverageEnabled() + "|" + q(material.getMaskThreshold()) + "|"
            + material.isColorWriteEnabled() + "|" + material.isDepthWriteEnabled() + "|"
            + material.isDepthCullingEnabled() + "|" + requiredAttributes;
    }

    private static void captureJointMembership(FilamentInstance instance, Node[] nodes,
            Map<Integer, Integer> ordinals) {
        try {
            for (int skin = 0; skin < instance.getSkinCount(); skin++) {
                int[] joints = instance.getJointsAt(skin);
                if (joints == null) continue;
                for (int joint : joints) {
                    Integer ordinal = ordinals.get(joint);
                    if (ordinal != null) nodes[ordinal].jointMembershipCount++;
                }
            }
        } catch (Throwable ignored) { }
    }

    private static String ownKey(Node n) {
        StringBuilder out = new StringBuilder();
        out.append(n.hasTransform).append('|').append(n.hasRenderable).append('|')
            .append(n.childCount).append('|').append(n.primitiveCount).append('|')
            .append(n.instanceCount).append('|').append(n.morphTargetCount).append('|')
            .append(n.jointMembershipCount).append('|');
        append(out, n.localTransform);
        append(out, n.center);
        append(out, n.extent);
        out.append(n.primitiveFingerprint).append('|').append(n.materialFingerprint);
        return out.toString();
    }

    private static String subtreeKey(Node[] nodes, int ordinal, boolean[] visiting) {
        Node node = nodes[ordinal];
        if (node.subtreeKey != null) return node.subtreeKey;
        if (visiting[ordinal]) return "CYCLE";
        visiting[ordinal] = true;
        List<String> children = new ArrayList<>();
        for (Node child : nodes) {
            if (child.parentOrdinal == ordinal) {
                children.add(subtreeKey(nodes, child.ordinal, visiting));
            }
        }
        Collections.sort(children);
        visiting[ordinal] = false;
        node.subtreeKey = sha(node.ownKey + children.toString());
        return node.subtreeKey;
    }

    private static String lineageKey(Node[] nodes, int ordinal, boolean[] visiting) {
        if (visiting[ordinal]) return "CYCLE";
        visiting[ordinal] = true;
        Node node = nodes[ordinal];
        String parent = node.parentOrdinal < 0 ? "ROOT"
            : node.parentOrdinal >= nodes.length ? "INVALID_PARENT"
                : lineageKey(nodes, node.parentOrdinal, visiting);
        visiting[ordinal] = false;
        return sha(parent + '|' + node.ownKey + '|' + node.subtreeKey);
    }

    private static int firstPositionalMismatch(Capture source, Capture target) {
        int common = Math.min(source.size(), target.size());
        for (int i = 0; i < common; i++) {
            if (!source.nodes[i].structuralKey.equals(target.nodes[i].structuralKey)) return i;
        }
        return source.size() == target.size() ? -1 : common;
    }

    private static String classify(Capture source, Capture target, Match match,
            boolean stale, int mismatch) {
        if (stale) return "STALE_GENERATION";
        if (mismatch < 0 && source.size() == target.size()) return "EXACT_POSITIONAL_MATCH";
        int offset = constantOffset(source, target);
        if (offset != Integer.MIN_VALUE) return "CONSTANT_OFFSET_" + offset;
        if (match.ambiguous > 0) return "DUPLICATE_AMBIGUITY";
        if (match.sourceOnly > 0 && match.candidateOnly == 0) return "SOURCE_ONLY_ELEMENT";
        if (match.candidateOnly > 0 && match.sourceOnly == 0) return "CANDIDATE_ONLY_ELEMENT";
        if (match.sourceOnly == 0 && match.candidateOnly == 0) return "PERMUTATION";
        return "REAL_STRUCTURAL_DIFFERENCE";
    }

    private static int constantOffset(Capture source, Capture target) {
        if (source.size() != target.size() || source.size() < 2) return Integer.MIN_VALUE;
        for (int offset = 1; offset < source.size(); offset++) {
            boolean forward = true;
            for (int i = 0; i < source.size(); i++) {
                if (!source.nodes[i].structuralKey.equals(
                        target.nodes[(i + offset) % target.size()].structuralKey)) {
                    forward = false;
                    break;
                }
            }
            if (forward) return offset;
        }
        return Integer.MIN_VALUE;
    }

    private static void append(StringBuilder out, float[] values) {
        if (values == null) { out.append("NULL|"); return; }
        for (float value : values) out.append(q(value)).append(',');
        out.append('|');
    }

    private static long q(float value) {
        if (!Float.isFinite(value)) return Long.MIN_VALUE;
        return Math.round(value / FLOAT_QUANTUM);
    }

    private static JSONArray floatArray(float[] values) {
        JSONArray out = new JSONArray();
        if (values != null) {
            for (float value : values) {
                try { out.put(value); } catch (Throwable ignored) { }
            }
        }
        return out;
    }

    private static JSONArray ordinalArray(int count) {
        JSONArray out = new JSONArray();
        for (int i = 0; i < count; i++) out.put(i);
        return out;
    }

    private static String parentPrefix(String key) {
        return key == null || key.length() < 16 ? safe(key, "UNAVAILABLE")
            : key.substring(0, 16);
    }

    private static boolean known(String value) {
        return value != null && !value.isEmpty() && !"UNKNOWN".equals(value);
    }

    private static String safe(String value, String fallback) {
        return value == null || value.isEmpty() ? fallback : value;
    }

    private static String sha(String text) {
        try {
            byte[] bytes = MessageDigest.getInstance("SHA-256").digest(
                text.getBytes(StandardCharsets.UTF_8));
            StringBuilder out = new StringBuilder(64);
            for (byte value : bytes) out.append(String.format("%02x", value & 0xff));
            return out.toString();
        } catch (Throwable error) {
            return Integer.toHexString(text.hashCode());
        }
    }
}
