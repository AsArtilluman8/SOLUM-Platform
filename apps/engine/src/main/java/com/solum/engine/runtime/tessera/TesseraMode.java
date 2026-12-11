package com.solum.engine.runtime.tessera;

import java.util.Locale;

/** Public production modes for Tessera V1. Only Tessera-owned controls differ. */
public enum TesseraMode {
    OFF("Off", 1.0f, false),
    QUALITY("Quality", 0.72f, true),
    BALANCED("Balanced", 0.58f, true),
    PERFORMANCE("Performance", 0.50f, true),
    ADAPTIVE("Adaptive", 0.72f, true);

    public final String label;
    public final float initialSpatialScale;
    public final boolean enabled;

    TesseraMode(String label, float initialSpatialScale, boolean enabled) {
        this.label = label;
        this.initialSpatialScale = initialSpatialScale;
        this.enabled = enabled;
    }

    public TesseraMode next() {
        TesseraMode[] modes = values();
        return modes[(ordinal() + 1) % modes.length];
    }

    public static TesseraMode fromName(String value, TesseraMode fallback) {
        if (value == null) return fallback;
        try {
            return valueOf(value.trim().toUpperCase(Locale.US));
        } catch (IllegalArgumentException ignored) {
            return fallback;
        }
    }
}
