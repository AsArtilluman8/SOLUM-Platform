package com.google.android.filament;

/**
 * Probe-only bridge to the bounded SOLUM cascade-local directional caster admission owner.
 * The methods live beside Filament types solely so View's package-private native handle remains
 * encapsulated; no Java rendering or second policy owner is introduced.
 */
public final class SolumCascadeLocalShadowAdmission {
    private SolumCascadeLocalShadowAdmission() { }

    public static void set(Renderer renderer, View view, boolean enabled) {
        if (renderer == null || view == null) {
            throw new IllegalArgumentException("cascade_local_shadow_owner_missing");
        }
        nSet(renderer.getNativeObject(), view.getNativeObject(), enabled);
    }

    public static String getStats(Renderer renderer) {
        if (renderer == null) {
            throw new IllegalArgumentException("cascade_local_shadow_renderer_missing");
        }
        return nGetStats(renderer.getNativeObject());
    }

    private static native void nSet(long nativeRenderer, long nativeView, boolean enabled);
    private static native String nGetStats(long nativeRenderer);
}
