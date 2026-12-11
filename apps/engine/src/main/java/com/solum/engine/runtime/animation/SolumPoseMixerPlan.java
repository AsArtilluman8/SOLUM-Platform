package com.solum.engine.runtime.animation;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Honest pose-layer ownership plan.
 *
 * <p>The plan is renderer-independent. Runtime capability becomes effective only after the
 * concrete lower-body bone mask has been bound and validated.</p>
 */
public final class SolumPoseMixerPlan {
    public enum Capability {
        WHOLE_CLIP_CROSSFADE,
        PER_BONE_LAYERING
    }

    public enum LayerType { BASE, UPPER_BODY, ADDITIVE, LANDING, IK_POST_PROCESS }
    public enum RootOwner { MOVEMENT, ACTION_WARP, TRAVERSAL, MOUNT, WATER }
    public enum BodyYawOwner { LOCOMOTION, ACTION, MOUNT, VEHICLE, WATER }

    public static final class Layer {
        public final String id;
        public final LayerType type;
        public final String animation;
        public final String mask;
        public final int priority;
        public final float weight;

        private Layer(
                String id, LayerType type, String animation, String mask,
                int priority, float weight) {
            this.id = id;
            this.type = type;
            this.animation = animation;
            this.mask = mask;
            this.priority = priority;
            this.weight = weight;
        }
    }

    public static final String BLOCKER = "filament_bone_pose_layer_not_bound";

    private String baseAnimation = "none";
    private String actionAnimation = "none";
    private String actionMask = "none";
    private boolean actionRequested;
    private boolean perBoneLayeringAvailable;
    private String capabilityReason = BLOCKER;
    private final Map<String, Layer> optionalLayers = new LinkedHashMap<>();
    private RootOwner rootOwner = RootOwner.MOVEMENT;
    private String gaitPhaseOwner = "base_locomotion";
    private long bodyYawFrame = Long.MIN_VALUE;
    private BodyYawOwner bodyYawOwner;
    private int bodyYawWrites;

    public void setBase(String animation) {
        baseAnimation = textOrNone(animation);
    }

    public void requestUpperBody(String animation, String mask) {
        actionAnimation = textOrNone(animation);
        actionMask = textOrNone(mask);
        actionRequested = !"none".equals(actionAnimation);
    }

    public void clearAction() {
        actionAnimation = "none";
        actionMask = "none";
        actionRequested = false;
    }

    public void requestAdditive(
            String id, String animation, String mask, int priority, float weight) {
        putLayer(id, LayerType.ADDITIVE, animation, mask, priority, weight);
    }

    public void requestLanding(
            String id, String animation, String mask, int priority, float weight) {
        putLayer(id, LayerType.LANDING, animation, mask, priority, weight);
    }

    public void requestIkPostProcess(String id, String mask, int priority, float weight) {
        putLayer(id, LayerType.IK_POST_PROCESS, "procedural_contact", mask,
            priority, weight);
    }

    public void clearLayer(String id) {
        optionalLayers.remove(textRequired(id, "pose_layer_id"));
    }

    public List<Layer> orderedLayers() {
        ArrayList<Layer> result = new ArrayList<>();
        result.add(new Layer(
            "base", LayerType.BASE, baseAnimation, "full_body", 0, 1.0f));
        if (actionRequested) result.add(new Layer(
            "upper_body_action", LayerType.UPPER_BODY,
            actionAnimation, actionMask, 100, 1.0f));
        result.addAll(optionalLayers.values());
        result.sort(Comparator.comparingInt((Layer layer) -> layer.priority)
            .thenComparing(layer -> layer.id));
        return Collections.unmodifiableList(result);
    }

    public void setRootOwner(RootOwner owner) {
        if (owner == null) throw new IllegalArgumentException("pose_root_owner_missing");
        rootOwner = owner;
    }

    public RootOwner rootOwner() { return rootOwner; }

    /**
     * Claims the only body-yaw write allowed for a rendered frame.
     *
     * <p>This is deliberately stricter than root ownership: even two writes from the same
     * subsystem are rejected, because the later write would make frame order observable.</p>
     */
    public void claimBodyYaw(long frame, BodyYawOwner owner) {
        if (owner == null) throw new IllegalArgumentException("body_yaw_owner_missing");
        if (frame != bodyYawFrame) {
            bodyYawFrame = frame;
            bodyYawOwner = null;
            bodyYawWrites = 0;
        }
        if (bodyYawWrites != 0) {
            throw new IllegalStateException("duplicate_body_yaw_owner_frame:"
                + bodyYawOwner + ":" + owner + ":" + frame);
        }
        bodyYawOwner = owner;
        bodyYawWrites = 1;
    }

    public BodyYawOwner bodyYawOwner(long frame) {
        return frame == bodyYawFrame ? bodyYawOwner : null;
    }

    /** Fail closed before a gameplay state reaches animation/root owners. */
    public static void validateExclusiveMovementState(
            boolean vehicle, boolean mounted, boolean swimming) {
        int active = (vehicle ? 1 : 0) + (mounted ? 1 : 0) + (swimming ? 1 : 0);
        if (active > 1) {
            throw new IllegalStateException("conflicting_character_movement_owners");
        }
    }

    public void setGaitPhaseOwner(String owner) {
        gaitPhaseOwner = textRequired(owner, "pose_gait_phase_owner");
    }

    public String gaitPhaseOwner() { return gaitPhaseOwner; }

    public Capability effectiveCapability() {
        return perBoneLayeringAvailable
            ? Capability.PER_BONE_LAYERING : Capability.WHOLE_CLIP_CROSSFADE;
    }

    public boolean perBoneLayeringEffective() {
        return perBoneLayeringAvailable;
    }

    public void setPerBoneLayeringAvailable(boolean available, String reason) {
        perBoneLayeringAvailable = available;
        capabilityReason = available ? "bound_natural_gradient_transform_mask"
            : textOrNone(reason);
        if (!available && "none".equals(capabilityReason)) capabilityReason = BLOCKER;
    }

    public boolean actionRequested() { return actionRequested; }
    public String baseAnimation() { return baseAnimation; }
    public String actionAnimation() { return actionAnimation; }
    public String actionMask() { return actionMask; }
    public String fallbackReason() {
        return actionRequested && !perBoneLayeringAvailable ? capabilityReason : "none";
    }

    private void putLayer(
            String id, LayerType type, String animation, String mask,
            int priority, float weight) {
        String safeId = textRequired(id, "pose_layer_id");
        if (type == null) throw new IllegalArgumentException("pose_layer_type_missing");
        if (!Float.isFinite(weight) || weight < 0.0f || weight > 1.0f) {
            throw new IllegalArgumentException("pose_layer_weight_invalid");
        }
        optionalLayers.put(safeId, new Layer(
            safeId, type, textRequired(animation, "pose_layer_animation"),
            textRequired(mask, "pose_layer_mask"), priority, weight));
    }

    private static String textRequired(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }

    private static String textOrNone(String value) {
        return value == null || value.trim().isEmpty() ? "none" : value;
    }
}
