package com.solum.engine.runtime.action;

import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

/** Immutable Action Graph node. Time values are normalized to the authored clip duration. */
public final class SolumActionDefinition {
    public final String id;
    public final Set<String> tags;
    public final String inputAction;
    public final String animation;
    public final float durationSeconds;
    public final float startupEnd;
    public final float activeEnd;
    public final float bufferStart;
    public final float bufferEnd;
    public final float cancelStart;
    public final int priority;
    public final boolean upperBodyPreferred;
    public final boolean enabled;
    public final Set<String> requiredTags;
    public final Set<String> forbiddenTags;
    public final String comboNextId;
    public final String rootMotionPolicy;
    public final String momentumPolicy;
    public final String movementPolicy;
    public final String orientationPolicy;
    public final String traversalRequirement;
    public final String motionWarpProfile;
    public final String ikContactProfile;
    public final String cameraProfile;
    public final String collisionPolicy;
    public final String equipmentRequirement;
    public final String notifyProfile;
    public final String fallbackAction;
    public final Set<String> vfxNotifies;
    public final Set<String> audioNotifies;
    public final Set<String> hitNotifies;

    public SolumActionDefinition(
            String id,
            String animation,
            float durationSeconds,
            float startupEnd,
            float activeEnd,
            float bufferStart,
            float bufferEnd,
            float cancelStart,
            int priority,
            boolean upperBodyPreferred,
            boolean enabled,
            Set<String> requiredTags,
            Set<String> forbiddenTags) {
        this(id, Collections.<String>emptySet(), "unspecified", animation,
            durationSeconds, startupEnd, activeEnd, bufferStart, bufferEnd,
            cancelStart, priority, upperBodyPreferred, enabled,
            requiredTags, forbiddenTags, "none",
            "unspecified", "unspecified", "unspecified", "unspecified",
            "none", "none", "none", "none", "unspecified", "none",
            "none", "recover_to_locomotion", Collections.<String>emptySet(),
            Collections.<String>emptySet(), Collections.<String>emptySet());
    }

    public SolumActionDefinition(
            String id,
            Set<String> tags,
            String inputAction,
            String animation,
            float durationSeconds,
            float startupEnd,
            float activeEnd,
            float bufferStart,
            float bufferEnd,
            float cancelStart,
            int priority,
            boolean upperBodyPreferred,
            boolean enabled,
            Set<String> requiredTags,
            Set<String> forbiddenTags,
            String comboNextId,
            String rootMotionPolicy,
            String momentumPolicy,
            String movementPolicy,
            String orientationPolicy,
            String traversalRequirement,
            String motionWarpProfile,
            String ikContactProfile,
            String cameraProfile,
            String collisionPolicy,
            String equipmentRequirement,
            String notifyProfile,
            String fallbackAction,
            Set<String> vfxNotifies,
            Set<String> audioNotifies,
            Set<String> hitNotifies) {
        this.id = text(id, "action_id");
        this.tags = immutable(tags);
        this.inputAction = text(inputAction, "action_input");
        this.animation = text(animation, "action_animation");
        if (!Float.isFinite(durationSeconds) || durationSeconds <= 0.0f) {
            throw new IllegalArgumentException("action_duration_invalid");
        }
        range(startupEnd, "startup_end");
        range(activeEnd, "active_end");
        range(bufferStart, "buffer_start");
        range(bufferEnd, "buffer_end");
        range(cancelStart, "cancel_start");
        if (startupEnd > activeEnd || bufferStart > bufferEnd) {
            throw new IllegalArgumentException("action_window_order_invalid");
        }
        this.durationSeconds = durationSeconds;
        this.startupEnd = startupEnd;
        this.activeEnd = activeEnd;
        this.bufferStart = bufferStart;
        this.bufferEnd = bufferEnd;
        this.cancelStart = cancelStart;
        this.priority = priority;
        this.upperBodyPreferred = upperBodyPreferred;
        this.enabled = enabled;
        this.requiredTags = immutable(requiredTags);
        this.forbiddenTags = immutable(forbiddenTags);
        this.comboNextId = text(comboNextId, "action_combo_next");
        this.rootMotionPolicy = text(rootMotionPolicy, "action_root_motion_policy");
        this.momentumPolicy = text(momentumPolicy, "action_momentum_policy");
        this.movementPolicy = text(movementPolicy, "action_movement_policy");
        this.orientationPolicy = text(orientationPolicy, "action_orientation_policy");
        this.traversalRequirement = text(
            traversalRequirement, "action_traversal_requirement");
        this.motionWarpProfile = text(motionWarpProfile, "action_motion_warp_profile");
        this.ikContactProfile = text(ikContactProfile, "action_ik_contact_profile");
        this.cameraProfile = text(cameraProfile, "action_camera_profile");
        this.collisionPolicy = text(collisionPolicy, "action_collision_policy");
        this.equipmentRequirement = text(
            equipmentRequirement, "action_equipment_requirement");
        this.notifyProfile = text(notifyProfile, "action_notify_profile");
        this.fallbackAction = text(fallbackAction, "action_fallback");
        this.vfxNotifies = immutable(vfxNotifies);
        this.audioNotifies = immutable(audioNotifies);
        this.hitNotifies = immutable(hitNotifies);
    }

    public boolean admits(Set<String> tags) {
        Set<String> safe = tags == null ? Collections.<String>emptySet() : tags;
        return enabled && safe.containsAll(requiredTags)
            && Collections.disjoint(safe, forbiddenTags);
    }

    private static Set<String> immutable(Set<String> values) {
        return Collections.unmodifiableSet(new LinkedHashSet<>(values == null
            ? Collections.<String>emptySet() : values));
    }

    private static void range(float value, String label) {
        if (!Float.isFinite(value) || value < 0.0f || value > 1.0f) {
            throw new IllegalArgumentException("action_" + label + "_invalid");
        }
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
