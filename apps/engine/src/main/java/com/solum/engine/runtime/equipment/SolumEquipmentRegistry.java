package com.solum.engine.runtime.equipment;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Immutable-profile registry; content is added as descriptors instead of controller branches. */
public final class SolumEquipmentRegistry {
    private final Map<String, SolumWeaponDescriptor> weapons = new LinkedHashMap<>();

    public void register(SolumWeaponDescriptor descriptor) {
        if (descriptor == null) throw new IllegalArgumentException("weapon_descriptor_missing");
        if (weapons.put(descriptor.id, descriptor) != null) {
            throw new IllegalArgumentException("weapon_descriptor_duplicate_" + descriptor.id);
        }
    }

    public SolumWeaponDescriptor require(String id) {
        SolumWeaponDescriptor descriptor = weapons.get(id);
        if (descriptor == null) throw new IllegalArgumentException("weapon_unknown_" + id);
        return descriptor;
    }

    public Map<String, SolumWeaponDescriptor> weapons() {
        return Collections.unmodifiableMap(weapons);
    }

    public static SolumEquipmentRegistry current() {
        SolumEquipmentRegistry registry = new SolumEquipmentRegistry();
        registry.register(SolumWeaponDescriptor.currentSword());
        return registry;
    }
}
