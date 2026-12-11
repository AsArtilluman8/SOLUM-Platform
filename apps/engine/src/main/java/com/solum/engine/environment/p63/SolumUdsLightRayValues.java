package com.solum.engine.environment.p63;

/** Exact extracted UDS controls consumed by the Filament Light Rays adapter. */
public final class SolumUdsLightRayValues {
    /**
     * V2 is enabled only after the device A/B proved the rejected V1 owner and that owner was
     * replaced. V2 never cross-binds HDR Sun-disc radiance and emits only through local clear gaps
     * in the shared Cloud/scene visibility tuple. Official UDS v9.4 defines this as a screen-space
     * effect that works while facing the light source, so the mobile adapter also requires the
     * existing canonical Sun viewport edge gate instead of tracing a far-offscreen source.
     */
    public static final boolean RUNTIME_ENABLED = true;
    public static final float DEFAULT_INTENSITY = 1.0f;
    public static final float UI_MIN_INTENSITY = 0.01f;
    public static final float UI_MAX_INTENSITY = 5.0f;
    public static final float DEFAULT_TINT_R = 1.0f;
    public static final float DEFAULT_TINT_G = 1.0f;
    public static final float DEFAULT_TINT_B = 1.0f;
    public static final String RUNTIME_STATUS =
        "SOURCE_SEMANTIC_MOBILE_ADAPTER_V2_LOCAL_GAP_MEDIA_TRACE"
            + "_NOT_UE_NIAGARA_CARD_PARITY_NOT_SCREEN_SPACE_LIGHT_SHAFTS"
            + "_SOURCE_VIEWPORT_EDGE_GATED_NO_HDR_SUN_DISC_CROSS_BIND_DEVICE_PENDING";

    private SolumUdsLightRayValues() { }

    public static boolean runtimeEnabled() {
        return RUNTIME_ENABLED;
    }
}
