package com.solum.engine.runtime.character;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Validated humanoid hierarchy and socket contract; it does not perform implicit retargeting. */
public final class SolumRigProfile {
    public final String id;
    public final String skeletonId;
    public final String referencePoseId;
    private final Map<String, String> humanoidBones;
    private final Map<String, String> sockets;

    public SolumRigProfile(
            String id,
            String skeletonId,
            String referencePoseId,
            Map<String, String> humanoidBones,
            Map<String, String> sockets) {
        this.id = requireText(id, "rig_id");
        this.skeletonId = requireText(skeletonId, "skeleton_id");
        this.referencePoseId = requireText(referencePoseId, "reference_pose_id");
        this.humanoidBones = immutableValidated(humanoidBones, "humanoid_bone");
        this.sockets = immutableValidated(sockets, "socket");
        requireBone("root");
        requireBone("pelvis");
        requireBone("spine");
        requireBone("head");
        requireBone("hand_l");
        requireBone("hand_r");
        requireBone("foot_l");
        requireBone("foot_r");
    }

    public String bone(String semantic) {
        return humanoidBones.get(semantic);
    }

    public String socket(String semantic) {
        return sockets.get(semantic);
    }

    public Map<String, String> humanoidBones() {
        return humanoidBones;
    }

    public Map<String, String> sockets() {
        return sockets;
    }

    private void requireBone(String semantic) {
        if (!humanoidBones.containsKey(semantic)) {
            throw new IllegalArgumentException("rig_required_bone_missing_" + semantic);
        }
    }

    private static Map<String, String> immutableValidated(
            Map<String, String> values, String label) {
        if (values == null || values.isEmpty()) {
            throw new IllegalArgumentException(label + "_map_missing");
        }
        LinkedHashMap<String, String> copy = new LinkedHashMap<>();
        for (Map.Entry<String, String> entry : values.entrySet()) {
            copy.put(requireText(entry.getKey(), label + "_semantic"),
                requireText(entry.getValue(), label + "_node"));
        }
        return Collections.unmodifiableMap(copy);
    }

    private static String requireText(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
