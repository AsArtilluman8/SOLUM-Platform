package com.solum.engine.runtime.character;

import java.util.Collections;
import java.util.ArrayList;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;

/** Explicit source-to-target humanoid adaptation; no body compatibility is inferred. */
public final class SolumRetargetProfile {
    public final String id;
    public final String sourceRig;
    public final String targetRig;
    public final float rootScale;
    public final float pelvisHeightRatio;
    public final String hierarchyFingerprint;
    public final String referencePoseFingerprint;
    private final Map<String, String> boneMap;
    private final Map<String, Float> limbLengthRatios;
    private final Map<String, String> orientationPolicies;
    private final List<String> twistBones;
    private final Map<String, String> animationOverrides;

    public SolumRetargetProfile(
            String id, String sourceRig, String targetRig,
            float rootScale, float pelvisHeightRatio,
            Map<String, String> boneMap) {
        this(id, sourceRig, targetRig, rootScale, pelvisHeightRatio,
            "legacy_unbound", "legacy_unbound", boneMap,
            Collections.<String, Float>emptyMap(),
            Collections.<String, String>emptyMap(),
            Collections.<String>emptyList(),
            Collections.<String, String>emptyMap());
    }

    public SolumRetargetProfile(
            String id, String sourceRig, String targetRig,
            float rootScale, float pelvisHeightRatio,
            String hierarchyFingerprint, String referencePoseFingerprint,
            Map<String, String> boneMap,
            Map<String, Float> limbLengthRatios,
            Map<String, String> orientationPolicies,
            List<String> twistBones,
            Map<String, String> animationOverrides) {
        this.id = text(id, "retarget_id");
        this.sourceRig = text(sourceRig, "retarget_source");
        this.targetRig = text(targetRig, "retarget_target");
        if (!Float.isFinite(rootScale) || !Float.isFinite(pelvisHeightRatio)
                || rootScale <= 0.0f || pelvisHeightRatio <= 0.0f) {
            throw new IllegalArgumentException("retarget_scale_invalid");
        }
        this.rootScale = rootScale;
        this.pelvisHeightRatio = pelvisHeightRatio;
        this.hierarchyFingerprint = text(
            hierarchyFingerprint, "retarget_hierarchy_fingerprint");
        this.referencePoseFingerprint = text(
            referencePoseFingerprint, "retarget_reference_pose_fingerprint");
        if (boneMap == null || boneMap.size() < 8) {
            throw new IllegalArgumentException("retarget_bone_map_incomplete");
        }
        this.boneMap = immutableTextMap(boneMap);
        this.limbLengthRatios = immutablePositive(limbLengthRatios);
        this.orientationPolicies = immutableTextMap(orientationPolicies);
        this.twistBones = immutableTextList(twistBones);
        this.animationOverrides = immutableTextMap(animationOverrides);
    }

    public String targetBone(String sourceBone) { return boneMap.get(sourceBone); }
    public Map<String, String> boneMap() { return boneMap; }
    public Map<String, Float> limbLengthRatios() { return limbLengthRatios; }
    public Map<String, String> orientationPolicies() { return orientationPolicies; }
    public List<String> twistBones() { return twistBones; }
    public Map<String, String> animationOverrides() { return animationOverrides; }

    private static Map<String, Float> immutablePositive(Map<String, Float> values) {
        LinkedHashMap<String, Float> copy = new LinkedHashMap<>();
        if (values != null) for (Map.Entry<String, Float> entry : values.entrySet()) {
            String key = text(entry.getKey(), "retarget_limb");
            Float value = entry.getValue();
            if (value == null || !Float.isFinite(value) || value <= 0.0f) {
                throw new IllegalArgumentException("retarget_limb_ratio_invalid_" + key);
            }
            copy.put(key, value);
        }
        return Collections.unmodifiableMap(copy);
    }

    private static Map<String, String> immutableTextMap(Map<String, String> values) {
        LinkedHashMap<String, String> copy = new LinkedHashMap<>();
        if (values != null) for (Map.Entry<String, String> entry : values.entrySet()) {
            copy.put(text(entry.getKey(), "retarget_map_key"),
                text(entry.getValue(), "retarget_map_value"));
        }
        return Collections.unmodifiableMap(copy);
    }

    private static List<String> immutableTextList(List<String> values) {
        ArrayList<String> copy = new ArrayList<>();
        if (values != null) for (String value : values) {
            copy.add(text(value, "retarget_twist_bone"));
        }
        return Collections.unmodifiableList(copy);
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
