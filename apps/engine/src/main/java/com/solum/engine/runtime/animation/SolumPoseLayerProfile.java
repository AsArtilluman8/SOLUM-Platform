package com.solum.engine.runtime.animation;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Data-owned per-bone transition profile for a layered character action. */
public final class SolumPoseLayerProfile {
    public static final class BoneRule {
        public final String node;
        public final float actionWeight;
        public final float maximumRotationDegrees;
        public final boolean required;

        public BoneRule(
                String node,
                float actionWeight,
                float maximumRotationDegrees,
                boolean required) {
            if (node == null || node.trim().isEmpty()) {
                throw new IllegalArgumentException("pose_layer_bone_missing");
            }
            if (!Float.isFinite(actionWeight)
                    || actionWeight < 0.0f || actionWeight > 1.0f) {
                throw new IllegalArgumentException("pose_layer_weight_invalid_" + node);
            }
            if (!Float.isFinite(maximumRotationDegrees)
                    || maximumRotationDegrees < 0.0f
                    || maximumRotationDegrees > 180.0f) {
                throw new IllegalArgumentException("pose_layer_rotation_invalid_" + node);
            }
            this.node = node;
            this.actionWeight = actionWeight;
            this.maximumRotationDegrees = maximumRotationDegrees;
            this.required = required;
        }
    }

    public final String id;
    public final float movementDamping;
    private final List<BoneRule> rules;

    public SolumPoseLayerProfile(
            String id, float movementDamping, List<BoneRule> rules) {
        if (id == null || id.trim().isEmpty()) {
            throw new IllegalArgumentException("pose_layer_id_missing");
        }
        if (!Float.isFinite(movementDamping)
                || movementDamping < 0.0f || movementDamping > 0.8f) {
            throw new IllegalArgumentException("pose_layer_movement_damping_invalid");
        }
        if (rules == null || rules.isEmpty()) {
            throw new IllegalArgumentException("pose_layer_rules_missing");
        }
        this.id = id;
        this.movementDamping = movementDamping;
        this.rules = Collections.unmodifiableList(new ArrayList<>(rules));
    }

    public List<BoneRule> rules() { return rules; }

    /**
     * Default Quinn mask has a gradual pelvis-to-chest transition. It intentionally keeps root
     * and legs on locomotion while allowing a bounded amount of authored attack twist through
     * the pelvis and lower spine. This avoids a rigid waist seam.
     */
    public static SolumPoseLayerProfile quinnNaturalUpperBody() {
        ArrayList<BoneRule> rules = new ArrayList<>();
        rules.add(new BoneRule("root", 0.00f, 0.0f, true));
        rules.add(new BoneRule("pelvis", 0.18f, 16.0f, true));
        rules.add(new BoneRule("thigh_l", 0.00f, 0.0f, true));
        rules.add(new BoneRule("calf_l", 0.00f, 0.0f, true));
        rules.add(new BoneRule("foot_l", 0.00f, 0.0f, true));
        rules.add(new BoneRule("thigh_r", 0.00f, 0.0f, true));
        rules.add(new BoneRule("calf_r", 0.00f, 0.0f, true));
        rules.add(new BoneRule("foot_r", 0.00f, 0.0f, true));
        rules.add(new BoneRule("spine_01", 0.42f, 30.0f, true));
        rules.add(new BoneRule("spine_02", 0.70f, 48.0f, true));
        rules.add(new BoneRule("spine_03", 0.90f, 65.0f, true));
        rules.add(new BoneRule("ball_l", 0.00f, 0.0f, false));
        rules.add(new BoneRule("ball_r", 0.00f, 0.0f, false));
        rules.add(new BoneRule("ik_foot_root", 0.00f, 0.0f, false));
        rules.add(new BoneRule("ik_foot_l", 0.00f, 0.0f, false));
        rules.add(new BoneRule("ik_foot_r", 0.00f, 0.0f, false));
        return new SolumPoseLayerProfile("quinn_sword_natural_v1", 0.24f, rules);
    }
}
