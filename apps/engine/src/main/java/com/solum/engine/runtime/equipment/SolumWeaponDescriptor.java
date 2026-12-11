package com.solum.engine.runtime.equipment;

import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

/** Data-owned equipment contract used by Action Graph and contact systems. */
public final class SolumWeaponDescriptor {
    public enum Type { ONE_HANDED_SWORD, TWO_HANDED, POLEARM, RANGED }
    public enum ContactResponse { RECOIL, DEFLECT, SLIDE, IGNORE_MINOR }

    public final String id;
    public final Type type;
    public final String modelNode;
    public final String activeSocket;
    public final String inactiveSocket;
    public final float hitRadiusMeters;
    public final float hitLengthMeters;
    public final float[] hitAxisLocal;
    public final float[] hitCenterLocal;
    public final boolean offHandRequired;
    public final float[] gripTransform;
    public final String ikProfile;
    public final String animationProfile;
    public final String vfxProfile;
    public final String audioProfile;
    public final String cameraProfile;
    public final String movementProfile;
    public final ContactResponse contactResponse;
    private final Set<String> abilitySet;

    public SolumWeaponDescriptor(
            String id, Type type, String modelNode,
            String activeSocket, String inactiveSocket,
            float hitRadiusMeters, float hitLengthMeters,
            boolean offHandRequired, Set<String> abilitySet) {
        this(id, type, modelNode, activeSocket, inactiveSocket,
            identity(), new float[] { 1.0f, 0.0f, 0.0f }, new float[3],
            hitRadiusMeters, hitLengthMeters, offHandRequired, abilitySet,
            "default_hand_ik", "default_weapon_animation", "none", "none",
            "locomotion", "light_weapon", ContactResponse.RECOIL);
    }

    public SolumWeaponDescriptor(
            String id, Type type, String modelNode,
            String activeSocket, String inactiveSocket, float[] gripTransform,
            float[] hitAxisLocal, float[] hitCenterLocal,
            float hitRadiusMeters, float hitLengthMeters,
            boolean offHandRequired, Set<String> abilitySet,
            String ikProfile, String animationProfile,
            String vfxProfile, String audioProfile,
            String cameraProfile, String movementProfile,
            ContactResponse contactResponse) {
        this.id = text(id, "weapon_id");
        if (type == null) throw new IllegalArgumentException("weapon_type_missing");
        this.type = type;
        this.modelNode = text(modelNode, "weapon_model");
        this.activeSocket = text(activeSocket, "weapon_active_socket");
        this.inactiveSocket = text(inactiveSocket, "weapon_inactive_socket");
        if (gripTransform == null || gripTransform.length != 16) {
            throw new IllegalArgumentException("weapon_grip_transform_invalid");
        }
        this.gripTransform = gripTransform.clone();
        for (float value : this.gripTransform) {
            if (!Float.isFinite(value)) {
                throw new IllegalArgumentException("weapon_grip_transform_non_finite");
            }
        }
        if (hitAxisLocal == null || hitAxisLocal.length != 3
                || hitCenterLocal == null || hitCenterLocal.length != 3) {
            throw new IllegalArgumentException("weapon_hit_axis_invalid");
        }
        float axisLength = (float)Math.sqrt(
            hitAxisLocal[0] * hitAxisLocal[0]
                + hitAxisLocal[1] * hitAxisLocal[1]
                + hitAxisLocal[2] * hitAxisLocal[2]);
        if (!Float.isFinite(axisLength) || axisLength <= 1.0e-6f) {
            throw new IllegalArgumentException("weapon_hit_axis_degenerate");
        }
        hitAxisLocal = hitAxisLocal.clone();
        hitCenterLocal = hitCenterLocal.clone();
        for (int i = 0; i < 3; i++) {
            if (!Float.isFinite(hitAxisLocal[i]) || !Float.isFinite(hitCenterLocal[i])) {
                throw new IllegalArgumentException("weapon_hit_axis_non_finite");
            }
            hitAxisLocal[i] /= axisLength;
        }
        this.hitAxisLocal = hitAxisLocal;
        this.hitCenterLocal = hitCenterLocal;
        if (!Float.isFinite(hitRadiusMeters) || !Float.isFinite(hitLengthMeters)
                || hitRadiusMeters <= 0.0f || hitLengthMeters <= hitRadiusMeters) {
            throw new IllegalArgumentException("weapon_hit_volume_invalid");
        }
        this.hitRadiusMeters = hitRadiusMeters;
        this.hitLengthMeters = hitLengthMeters;
        this.offHandRequired = offHandRequired;
        this.abilitySet = Collections.unmodifiableSet(new LinkedHashSet<>(
            abilitySet == null ? Collections.<String>emptySet() : abilitySet));
        this.ikProfile = text(ikProfile, "weapon_ik_profile");
        this.animationProfile = text(animationProfile, "weapon_animation_profile");
        this.vfxProfile = text(vfxProfile, "weapon_vfx_profile");
        this.audioProfile = text(audioProfile, "weapon_audio_profile");
        this.cameraProfile = text(cameraProfile, "weapon_camera_profile");
        this.movementProfile = text(movementProfile, "weapon_movement_profile");
        if (contactResponse == null) {
            throw new IllegalArgumentException("weapon_contact_response_missing");
        }
        this.contactResponse = contactResponse;
    }

    public Set<String> abilitySet() { return abilitySet; }

    public static SolumWeaponDescriptor currentSword() {
        LinkedHashSet<String> abilities = new LinkedHashSet<>();
        Collections.addAll(abilities, "sword_b", "sword_c");
        return new SolumWeaponDescriptor(
            "uls_sword", Type.ONE_HANDED_SWORD,
            "SOLUM_SWORD_ROOT", "weapon_hand", "weapon_sheath", identity(),
            // Verified GLB mesh bounds are X-major: [-0.597695, 0.570220] m.
            new float[] { 1.0f, 0.0f, 0.0f },
            new float[] { -0.0137375f, 0.0042640f, 0.0598840f },
            0.045f, 0.90f, false, abilities,
            "quinn_one_hand_sword", "uls_sword_bc_device_accepted_v1",
            "sword_contact_default", "sword_swing_default",
            "centered_locomotion", "light_attack_mobile",
            ContactResponse.RECOIL);
    }

    private static float[] identity() {
        return new float[] {
            1, 0, 0, 0,
            0, 1, 0, 0,
            0, 0, 1, 0,
            0, 0, 0, 1,
        };
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
