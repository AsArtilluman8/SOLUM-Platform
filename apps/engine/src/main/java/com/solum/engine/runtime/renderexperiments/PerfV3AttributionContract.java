package com.solum.engine.runtime.renderexperiments;

/**
 * G1 authority for what the pinned Filament profiler can and cannot attribute exactly.
 * This is deliberately a capability manifest: an aggregate Main Color timestamp is never
 * relabelled as foliage, character, lighting or material cost.
 */
public final class PerfV3AttributionContract {
    public static final String SCHEMA = "solum.perf_v3_attribution_contract/v1";

    public enum Availability {
        EXACT_FRAME,
        EXACT_VIEW,
        EXACT_PASS_GROUP,
        CPU_SUBMIT_ONLY,
        UNAVAILABLE_INSIDE_AGGREGATE,
        UNAVAILABLE_NO_OWNER
    }

    public enum Scope {
        FRAME_TOTAL,
        MAIN_COLOR_AGGREGATE,
        MAIN_COLOR_OPAQUE_CHARACTER,
        VEGETATION_GROUND,
        FLOWERS,
        MATERIAL_LIGHTING,
        STRUCTURE_DEPTH,
        SHADOWS,
        SSAO,
        ATMOSPHERE_SKY_CELESTIAL,
        CLOUD_DENSITY_TRACE_AGGREGATE,
        CLOUD_LIGHTING_INSIDE_DENSITY_TRACE,
        CLOUD_RECONSTRUCT_HISTORY,
        CLOUD_COMPOSITE,
        POST_UPSCALE,
        WEATHER_VFX,
        WATER,
        UI_DEBUG,
        CPU_GAME_UPDATE,
        CPU_ANIMATION_CHARACTER,
        CPU_VISIBILITY_CULLING,
        CPU_RENDER_SUBMIT,
        CPU_RESOURCE_STREAMING,
        CPU_DIAGNOSTICS,
        GC_ALLOCATION_SPIKES
    }

    private PerfV3AttributionContract() { }

    public static String toJson() {
        StringBuilder out = new StringBuilder(12288);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        field(out, "policy",
            "EXACT_FILAMENT_FRAME_VIEW_PASS_ONLY_NO_MAIN_COLOR_SUBSYSTEM_GUESS")
            .append(',').append("\"scopes\":[");
        int index = 0;
        index = row(out, index, Scope.FRAME_TOTAL, Availability.EXACT_FRAME,
            "SOLUM_AcceptedFrame", "GPU p50/p95/p99");
        index = row(out, index, Scope.MAIN_COLOR_AGGREGATE,
            Availability.EXACT_PASS_GROUP,
            "SOLUM_MainScene/Color Pass|Tessera Regional current color",
            "opaque+character+vegetation+material aggregate only");
        index = unavailable(out, index, Scope.MAIN_COLOR_OPAQUE_CHARACTER,
            "Filament Color Pass has no category timestamp boundary");
        index = unavailable(out, index, Scope.VEGETATION_GROUND,
            "vegetation shares SOLUM_MainScene Color Pass");
        index = unavailable(out, index, Scope.FLOWERS,
            "flowers share SOLUM_MainScene Color Pass");
        index = unavailable(out, index, Scope.MATERIAL_LIGHTING,
            "material lighting shares SOLUM_MainScene Color Pass");
        index = row(out, index, Scope.STRUCTURE_DEPTH,
            Availability.EXACT_PASS_GROUP,
            "SOLUM_MainScene/Structure Pass+StructureMipmap+regional current depth",
            "exact grouped records; independent percentile");
        index = row(out, index, Scope.SHADOWS, Availability.EXACT_PASS_GROUP,
            "SOLUM_MainScene/Prepare Shadow Pass+Shadow Pass",
            "exact grouped records; independent percentile");
        index = row(out, index, Scope.SSAO, Availability.EXACT_PASS_GROUP,
            "SOLUM_MainScene/SSAO Pass", "exact pass records");
        index = row(out, index, Scope.ATMOSPHERE_SKY_CELESTIAL,
            Availability.UNAVAILABLE_NO_OWNER,
            "no single exact accepted-frame scope",
            "separate views may appear in raw distributions; do not aggregate by name guess");
        index = row(out, index, Scope.CLOUD_DENSITY_TRACE_AGGREGATE,
            Availability.EXACT_VIEW, "SOLUM_P63_10_CloudDensityTrace",
            "density/form/lighting aggregate of this view");
        index = unavailable(out, index, Scope.CLOUD_LIGHTING_INSIDE_DENSITY_TRACE,
            "lighting is not separately timestamped inside CloudDensityTrace");
        index = row(out, index, Scope.CLOUD_RECONSTRUCT_HISTORY,
            Availability.EXACT_VIEW,
            "SOLUM_P63_10_CloudMotionDepthReconstruct", "exact view records");
        index = row(out, index, Scope.CLOUD_COMPOSITE, Availability.EXACT_VIEW,
            "SOLUM_P63_10_CloudComposite", "exact view records");
        index = row(out, index, Scope.POST_UPSCALE,
            Availability.EXACT_PASS_GROUP,
            "Bloom+Downsample+ColorGrading+FXAA+Present+upscaling",
            "exact records grouped per frame; subgroups remain available in raw records");
        index = unavailable(out, index, Scope.WEATHER_VFX,
            "no dedicated accepted-frame GPU scope contract");
        index = unavailable(out, index, Scope.WATER,
            "no dedicated accepted-frame GPU scope contract");
        index = unavailable(out, index, Scope.UI_DEBUG,
            "Android compositor/UI not exposed by Filament timestamps");
        index = row(out, index, Scope.CPU_GAME_UPDATE, Availability.CPU_SUBMIT_ONLY,
            "SolumOneTapPerformanceCapture clock/play/environmentUpdate",
            "CPU wall time, never GPU execution");
        index = row(out, index, Scope.CPU_ANIMATION_CHARACTER,
            Availability.CPU_SUBMIT_ONLY,
            "SolumOneTapPerformanceCapture character",
            "CPU wall time, never GPU skinning cost");
        index = unavailable(out, index, Scope.CPU_VISIBILITY_CULLING,
            "Filament internal culling timer not exposed");
        index = row(out, index, Scope.CPU_RENDER_SUBMIT,
            Availability.CPU_SUBMIT_ONLY,
            "modelViewerRender/cloudPreMain/postPresent",
            "submission wall time, never GPU completion");
        index = unavailable(out, index, Scope.CPU_RESOURCE_STREAMING,
            "no exact bounded streaming scope in current capture");
        index = row(out, index, Scope.CPU_DIAGNOSTICS,
            Availability.CPU_SUBMIT_ONLY,
            "G0 A0/B/A1 callback overhead", "must remain <=1 ms mean and p95");
        unavailable(out, index, Scope.GC_ALLOCATION_SPIKES,
            "no allocation/GC event ring in current capture");
        return out.append("],\"decision\":\"G1_REQUIRES_DEVICE_CAPTURE;"
            + "MAIN_COLOR_SUBSYSTEM_SPLIT_REMAINS_BLOCKED\"}").toString();
    }

    private static int unavailable(StringBuilder out, int index, Scope scope,
            String reason) {
        return row(out, index, scope, Availability.UNAVAILABLE_INSIDE_AGGREGATE,
            "UNAVAILABLE", reason);
    }

    private static int row(StringBuilder out, int index, Scope scope,
            Availability availability, String owner, String note) {
        if (index > 0) out.append(',');
        out.append('{');
        field(out, "scope", scope.name()).append(',');
        field(out, "availability", availability.name()).append(',');
        field(out, "exactOwner", owner).append(',');
        field(out, "note", note);
        out.append('}');
        return index + 1;
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        return out.append('"').append(escape(name)).append("\":\"")
            .append(escape(value)).append('"');
    }

    private static String escape(String value) {
        String safe = value == null ? "UNKNOWN" : value;
        return safe.replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }
}
