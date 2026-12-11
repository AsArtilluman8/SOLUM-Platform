package com.solum.engine.runtime.character;

import com.solum.engine.runtime.animation.SolumPoseLayerProfile;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

/** Runtime character selection is represented by this data contract, not Activity constants. */
public final class SolumCharacterDescriptor {
    public final String id;
    public final String displayName;
    public final SolumBodyProfile body;
    public final String stageAsset;
    public final String animationSet;
    public final float capsuleRadiusMeters;
    public final float capsuleHalfHeightMeters;
    public final SolumRigProfile rig;
    public final SolumLocomotionProfile locomotion;
    public final SolumRetargetProfile retarget;
    public final SolumPoseLayerProfile upperBodyActionLayer;
    private final Map<String, SolumCameraProfile> cameras;
    private final Set<String> abilityPacks;
    private final Map<String, Float> ikLimits;
    private final Map<String, String> equipmentSlots;

    public SolumCharacterDescriptor(
            String id,
            String displayName,
            SolumBodyProfile body,
            String stageAsset,
            String animationSet,
            float capsuleRadiusMeters,
            float capsuleHalfHeightMeters,
            SolumRigProfile rig,
            SolumLocomotionProfile locomotion,
            SolumRetargetProfile retarget,
            SolumPoseLayerProfile upperBodyActionLayer,
            Map<String, SolumCameraProfile> cameras,
            Set<String> abilityPacks,
            Map<String, Float> ikLimits,
            Map<String, String> equipmentSlots) {
        this.id = requireText(id, "character_id");
        this.displayName = requireText(displayName, "character_name");
        if (body == null) throw new IllegalArgumentException("character_body_missing");
        this.body = body;
        this.stageAsset = requireText(stageAsset, "stage_asset");
        this.animationSet = requireText(animationSet, "animation_set");
        if (!Float.isFinite(capsuleRadiusMeters)
                || !Float.isFinite(capsuleHalfHeightMeters)
                || capsuleRadiusMeters <= 0.0f
                || capsuleHalfHeightMeters <= capsuleRadiusMeters) {
            throw new IllegalArgumentException("character_capsule_invalid");
        }
        this.capsuleRadiusMeters = capsuleRadiusMeters;
        this.capsuleHalfHeightMeters = capsuleHalfHeightMeters;
        if (rig == null) throw new IllegalArgumentException("character_rig_missing");
        this.rig = rig;
        if (locomotion == null) {
            throw new IllegalArgumentException("character_locomotion_profile_missing");
        }
        this.locomotion = locomotion;
        if (retarget == null) {
            throw new IllegalArgumentException("character_retarget_profile_missing");
        }
        this.retarget = retarget;
        if (upperBodyActionLayer == null) {
            throw new IllegalArgumentException("character_pose_layer_missing");
        }
        this.upperBodyActionLayer = upperBodyActionLayer;
        if (cameras == null || !cameras.containsKey("locomotion")) {
            throw new IllegalArgumentException("character_locomotion_camera_missing");
        }
        this.cameras = Collections.unmodifiableMap(new LinkedHashMap<>(cameras));
        this.abilityPacks = Collections.unmodifiableSet(
            new LinkedHashSet<>(abilityPacks == null
                ? Collections.<String>emptySet() : abilityPacks));
        this.ikLimits = immutableFloatMap(ikLimits, "character_ik_limit");
        this.equipmentSlots = immutableTextMap(
            equipmentSlots, "character_equipment_slot");
    }

    public SolumCameraProfile camera(String use) {
        SolumCameraProfile profile = cameras.get(use);
        return profile != null ? profile : cameras.get("locomotion");
    }

    public boolean hasAbilityPack(String id) {
        return abilityPacks.contains(id);
    }

    public Set<String> abilityPacks() {
        return abilityPacks;
    }

    public float ikLimit(String id) {
        Float value = ikLimits.get(id);
        return value == null ? Float.NaN : value;
    }

    public Map<String, Float> ikLimits() { return ikLimits; }
    public String equipmentSlot(String id) { return equipmentSlots.get(id); }
    public Map<String, String> equipmentSlots() { return equipmentSlots; }

    public static SolumCharacterDescriptor quinnFallback() {
        LinkedHashMap<String, String> bones = new LinkedHashMap<>();
        bones.put("root", "root");
        bones.put("pelvis", "pelvis");
        bones.put("spine", "spine_05");
        bones.put("head", "head");
        bones.put("hand_l", "hand_l");
        bones.put("hand_r", "hand_r");
        bones.put("foot_l", "foot_l");
        bones.put("foot_r", "foot_r");
        LinkedHashMap<String, String> sockets = new LinkedHashMap<>();
        sockets.put("weapon_hand", "hand_r");
        sockets.put("weapon_sheath", "spine_05");
        SolumRigProfile rig = new SolumRigProfile(
            "quinn_ue5_humanoid", "SKM_Quinn", "quinn_reference", bones, sockets);
        LinkedHashMap<String, Float> proportions = new LinkedHashMap<>();
        proportions.put("upper_arm_l", 0.2777114f);
        proportions.put("forearm_l", 0.27251074f);
        proportions.put("upper_arm_r", 0.27770695f);
        proportions.put("forearm_r", 0.2725101f);
        proportions.put("thigh_l", 0.4334131f);
        proportions.put("calf_l", 0.42217916f);
        proportions.put("thigh_r", 0.43341264f);
        proportions.put("calf_r", 0.4221795f);
        SolumBodyProfile body = new SolumBodyProfile(
            "female_medium_quinn_reference",
            new float[] { 0.0f, -0.9367172f, 0.0f },
            new float[] { 0.022808662f, 0.9589678f, 0.0f }, proportions);
        LinkedHashMap<String, Float> ratios = new LinkedHashMap<>();
        for (String name : proportions.keySet()) ratios.put(name, 1.0f);
        LinkedHashMap<String, String> orientations = new LinkedHashMap<>();
        orientations.put("hand_l", "identity_same_reference_skeleton");
        orientations.put("hand_r", "identity_same_reference_skeleton");
        orientations.put("foot_l", "identity_same_reference_skeleton");
        orientations.put("foot_r", "identity_same_reference_skeleton");
        SolumRetargetProfile retarget = new SolumRetargetProfile(
            "quinn_self_exact", "quinn_ue5_humanoid", "quinn_ue5_humanoid",
            1.0f, 1.0f,
            "163d7abb53b304de6fd91b6847fa1606850807548192c9383a14315beb2d8b34",
            "299d65629b1541d2de608b3c50894e9ac2615140f4c5fa5e77ac9af964bdae1e",
            bones, ratios, orientations, Collections.<String>emptyList(),
            Collections.<String, String>emptyMap());
        LinkedHashMap<String, SolumCameraProfile> cameras = new LinkedHashMap<>();
        cameras.put("locomotion", SolumCameraProfile.centeredLocomotion());
        cameras.put("mount", new SolumCameraProfile(
            "mount_centered", 4.20f, 0.0f, 0.55f, 0.65f, 2.40f, 8.0f));
        LinkedHashSet<String> packs = new LinkedHashSet<>();
        Collections.addAll(packs, "basic_locomotion", "grounded_parkour", "sword");
        LinkedHashMap<String, Float> ikLimits = new LinkedHashMap<>();
        ikLimits.put("maximum_reach_ratio", 1.03f);
        LinkedHashMap<String, String> equipment = new LinkedHashMap<>();
        equipment.put("weapon_active", "weapon_hand");
        equipment.put("weapon_inactive", "weapon_sheath");
        return new SolumCharacterDescriptor(
            "quinn_default", "Quinn", body, "meadow_quinn_stage.glb",
            "quinn_uls_l12_directional", 0.42f, 0.96f, rig,
            SolumLocomotionProfile.quinnUls(), retarget,
            SolumPoseLayerProfile.quinnNaturalUpperBody(), cameras, packs,
            ikLimits, equipment);
    }

    private static Map<String, Float> immutableFloatMap(
            Map<String, Float> values, String label) {
        LinkedHashMap<String, Float> copy = new LinkedHashMap<>();
        if (values != null) for (Map.Entry<String, Float> entry : values.entrySet()) {
            String key = requireText(entry.getKey(), label + "_name");
            Float value = entry.getValue();
            if (value == null || !Float.isFinite(value) || value <= 0.0f) {
                throw new IllegalArgumentException(label + "_invalid_" + key);
            }
            copy.put(key, value);
        }
        return Collections.unmodifiableMap(copy);
    }

    private static Map<String, String> immutableTextMap(
            Map<String, String> values, String label) {
        LinkedHashMap<String, String> copy = new LinkedHashMap<>();
        if (values != null) for (Map.Entry<String, String> entry : values.entrySet()) {
            copy.put(requireText(entry.getKey(), label + "_name"),
                requireText(entry.getValue(), label + "_value"));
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
