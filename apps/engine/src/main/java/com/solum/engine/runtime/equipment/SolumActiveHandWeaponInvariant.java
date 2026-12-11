package com.solum.engine.runtime.equipment;

/** Exactly-one active-hand weapon invariant; holstered source-proven meshes are separate. */
public final class SolumActiveHandWeaponInvariant {
    private SolumActiveHandWeaponInvariant() {}

    public static String validate(String selection,
            boolean swordActive, boolean axeActive, boolean rifleActive) {
        if (!("UNARMED".equals(selection) || "SWORD".equals(selection)
                || "AXE".equals(selection) || "RIFLE".equals(selection))) {
            throw new IllegalStateException("active_hand_weapon_selection_unknown");
        }
        int count = (swordActive ? 1 : 0) + (axeActive ? 1 : 0)
            + (rifleActive ? 1 : 0);
        int expectedCount = "UNARMED".equals(selection) ? 0 : 1;
        boolean expectedWeapon = "UNARMED".equals(selection)
            || "SWORD".equals(selection) && swordActive
            || "AXE".equals(selection) && axeActive
            || "RIFLE".equals(selection) && rifleActive;
        if (count != expectedCount || !expectedWeapon) {
            throw new IllegalStateException(
                "active_hand_weapon_invariant_failed_" + selection + "_count_" + count);
        }
        return selection + "_ACTIVE_HAND_COUNT_" + count;
    }
}
