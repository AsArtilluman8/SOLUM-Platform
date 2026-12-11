package com.solum.engine.runtime.animation;

import com.google.android.filament.TransformManager;

import java.util.ArrayList;
import java.util.Map;

/**
 * Real Filament bone layer using animated node local transforms.
 *
 * <p>gltfio Animator applies clips to TransformManager entities before skinning. Capturing the
 * current base locomotion pose, applying the action clip, then mixing a data-owned pelvis/spine
 * transition preserves locomotion without a rigid waist seam, final-frame blending, or a
 * synthetic animation.</p>
 */
public final class SolumFilamentBonePoseLayer {
    private TransformManager manager;
    private int[] instances = new int[0];
    private SolumPoseLayerProfile.BoneRule[] rules =
        new SolumPoseLayerProfile.BoneRule[0];
    private float[][] baseTransforms = new float[0][];
    private float[][] actionTransforms = new float[0][];
    private float[][] mixedTransforms = new float[0][];
    private float movementDamping;
    private int lastSpeedBucket = -1;
    private boolean captured;
    private String status = "not_bound";

    public static String[] requestedBoneNames(SolumPoseLayerProfile profile) {
        if (profile == null) return new String[0];
        String[] result = new String[profile.rules().size()];
        for (int i = 0; i < result.length; i++) {
            result[i] = profile.rules().get(i).node;
        }
        return result;
    }

    public boolean bind(
            TransformManager transformManager,
            Map<String, Integer> boneEntities,
            SolumPoseLayerProfile profile) {
        reset();
        if (transformManager == null || boneEntities == null || profile == null) {
            status = "pose_layer_owner_missing";
            return false;
        }
        ArrayList<Integer> boundInstances = new ArrayList<>();
        ArrayList<SolumPoseLayerProfile.BoneRule> boundRules = new ArrayList<>();
        for (SolumPoseLayerProfile.BoneRule rule : profile.rules()) {
            Integer entity = boneEntities.get(rule.node);
            int instance = entity == null ? 0 : transformManager.getInstance(entity);
            if (instance == 0 && rule.required) {
                status = "pose_layer_required_bone_missing_" + rule.node;
                return false;
            }
            if (instance != 0) {
                boundInstances.add(instance);
                boundRules.add(rule);
            }
        }
        manager = transformManager;
        instances = new int[boundInstances.size()];
        rules = boundRules.toArray(new SolumPoseLayerProfile.BoneRule[0]);
        baseTransforms = new float[instances.length][16];
        actionTransforms = new float[instances.length][16];
        mixedTransforms = new float[instances.length][16];
        movementDamping = profile.movementDamping;
        for (int i = 0; i < boundInstances.size(); i++) {
            instances[i] = boundInstances.get(i);
        }
        status = "bound_" + instances.length + "_gradient_nodes_" + profile.id;
        return true;
    }

    public void reset() {
        manager = null;
        instances = new int[0];
        rules = new SolumPoseLayerProfile.BoneRule[0];
        baseTransforms = new float[0][];
        actionTransforms = new float[0][];
        mixedTransforms = new float[0][];
        movementDamping = 0.0f;
        lastSpeedBucket = -1;
        captured = false;
        status = "not_bound";
    }

    public boolean isBound() { return manager != null && instances.length > 0; }
    public String status() { return status; }
    public int maskedBoneCount() { return instances.length; }

    public boolean captureBase() {
        if (!isBound()) return false;
        try {
            for (int i = 0; i < instances.length; i++) {
                manager.getTransform(instances[i], baseTransforms[i]);
            }
            captured = true;
            status = "base_captured";
            return true;
        } catch (Throwable error) {
            captured = false;
            status = "capture_failed_" + error.getClass().getSimpleName();
            return false;
        }
    }

    public boolean applyLayer(float normalizedLocomotionSpeed) {
        if (!isBound() || !captured) return false;
        try {
            float speed = Math.max(0.0f, Math.min(1.0f, normalizedLocomotionSpeed));
            manager.openLocalTransformTransaction();
            try {
                for (int i = 0; i < instances.length; i++) {
                    manager.getTransform(instances[i], actionTransforms[i]);
                    SolumPoseLayerProfile.BoneRule rule = rules[i];
                    float weight = rule.actionWeight > 0.0f
                        ? rule.actionWeight * (1.0f - movementDamping * speed)
                        : 0.0f;
                    SolumPoseTransformMixer.mix(
                        baseTransforms[i], actionTransforms[i], weight,
                        rule.maximumRotationDegrees, mixedTransforms[i]);
                    manager.setTransform(instances[i], mixedTransforms[i]);
                }
            } finally {
                manager.commitLocalTransformTransaction();
            }
            captured = false;
            int speedBucket = Math.round(speed * 10.0f) * 10;
            if (speedBucket != lastSpeedBucket) {
                lastSpeedBucket = speedBucket;
                status = "gradient_layer_applied_speed_" + speedBucket;
            }
            return true;
        } catch (Throwable error) {
            captured = false;
            status = "gradient_apply_failed_" + error.getClass().getSimpleName();
            return false;
        }
    }
}
