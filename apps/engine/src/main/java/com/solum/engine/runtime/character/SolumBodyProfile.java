package com.solum.engine.runtime.character;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Exact body/reference-pose measurements used by retarget and collision adapters. */
public final class SolumBodyProfile {
    public final String id;
    public final float[] rootOffsetMeters;
    public final float[] pelvisOffsetMeters;
    private final Map<String, Float> proportionsMeters;

    public SolumBodyProfile(
            String id,
            float[] rootOffsetMeters,
            float[] pelvisOffsetMeters,
            Map<String, Float> proportionsMeters) {
        this.id = text(id, "body_profile_id");
        this.rootOffsetMeters = vector(rootOffsetMeters, "root_offset");
        this.pelvisOffsetMeters = vector(pelvisOffsetMeters, "pelvis_offset");
        if (proportionsMeters == null || proportionsMeters.isEmpty()) {
            throw new IllegalArgumentException("body_proportions_missing");
        }
        LinkedHashMap<String, Float> copy = new LinkedHashMap<>();
        for (Map.Entry<String, Float> entry : proportionsMeters.entrySet()) {
            String key = text(entry.getKey(), "body_proportion_name");
            Float value = entry.getValue();
            if (value == null || !Float.isFinite(value) || value <= 0.0f) {
                throw new IllegalArgumentException("body_proportion_invalid_" + key);
            }
            copy.put(key, value);
        }
        this.proportionsMeters = Collections.unmodifiableMap(copy);
    }

    public float proportion(String name) {
        Float value = proportionsMeters.get(name);
        return value == null ? Float.NaN : value;
    }

    public Map<String, Float> proportionsMeters() { return proportionsMeters; }

    private static float[] vector(float[] value, String label) {
        if (value == null || value.length != 3) {
            throw new IllegalArgumentException("body_" + label + "_invalid");
        }
        float[] copy = value.clone();
        for (float component : copy) if (!Float.isFinite(component)) {
            throw new IllegalArgumentException("body_" + label + "_invalid");
        }
        return copy;
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }
}
