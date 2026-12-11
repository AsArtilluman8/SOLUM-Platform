package com.solum.engine.runtime.renderexperiments;

/** Independently reversible V123 modules and their exact baseline route. */
public enum RenderOptimizationFeature {
    VISIBILITY_PREPASS("filament_main_color_no_solum_visibility_prepass", true),
    STRUCTURE_BYPASS("filament_structure_ssao_current", true),
    SINGLE_TAAU("filament_taa_then_dynamic_upscale_current", true),
    V1_TEMPORAL_CACHE("full_current_frame_shading", true),
    V2_SPATIAL_RATE("full_rate_main_color", true),
    V3_MATERIAL_RESPONSE("current_verified_material_family", false),
    VEGETATION_FRONT_TO_BACK("filament_native_opaque_z_bucket_order", false),
    CLOUD_MRT("cloud_a_then_cloud_b_separate", true),
    CLOUD_DIRTY_CADENCE("cloud_a_b_c_each_presented_frame", true),
    COMPACT_INSTANCE_PATH("rgba32f_transform_texture", true),
    MESHLET_HZB("filament_standard_renderables", true),
    INDIRECT_DRAW("filament_standard_draw_submission", true);

    public final String baselinePath;
    public final boolean requiresNarrowFilamentExtension;

    RenderOptimizationFeature(
            String baselinePath,
            boolean requiresNarrowFilamentExtension) {
        this.baselinePath = baselinePath;
        this.requiresNarrowFilamentExtension = requiresNarrowFilamentExtension;
    }
}
