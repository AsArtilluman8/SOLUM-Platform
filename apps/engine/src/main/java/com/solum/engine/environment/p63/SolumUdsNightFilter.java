package com.solum.engine.environment.p63;

/**
 * Exact shared UDS {@code Night Filter} Blueprint scalar writer.
 *
 * <p>The verified graph reads the cached UDS Sun vector, maps its Z component from the authored
 * dawn/night thresholds into {@code 0..EclipsePercent}, then squares the one-minus result. Stars,
 * Aurora and Atmosphere must consume this one value rather than maintaining subsystem-specific
 * twilight approximations.</p>
 */
public final class SolumUdsNightFilter {
    public static final String SOURCE_GRAPH_TOPOLOGY_SHA256 =
        "d3a1e838d9bb0dd6c37e67fc881f5fd59fc0c4a312715fb64393968af650d8e4";
    public static final String RUNTIME_STATUS =
        "VERIFIED_UDS_SHARED_NIGHT_FILTER_CACHED_SUN_VECTOR";
    public static final float DAY_EDGE_SUN_Z = 0.03604f;
    public static final float NIGHT_EDGE_SUN_Z = -0.06319f;

    private SolumUdsNightFilter() { }

    public static float evaluate(float cachedSunVectorZ, float eclipsePercent) {
        float sunZ = finiteClamp(cachedSunVectorZ, -1.0f, 1.0f, 0.0f);
        float eclipse = finiteClamp(eclipsePercent, 0.0f, 1.0f, 1.0f);
        float nightMap = mapRangeClamped(
            sunZ, DAY_EDGE_SUN_Z, NIGHT_EDGE_SUN_Z, 0.0f, eclipse);
        float oneMinus = 1.0f - nightMap;
        return oneMinus * oneMinus;
    }

    private static float mapRangeClamped(
            float value, float inA, float inB, float outA, float outB) {
        float denominator = inB - inA;
        if (Math.abs(denominator) <= 1.0e-8f) return outA;
        float alpha = Math.max(0.0f, Math.min(1.0f, (value - inA) / denominator));
        return outA + (outB - outA) * alpha;
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return Float.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
    }
}
