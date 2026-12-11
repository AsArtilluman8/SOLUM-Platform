package com.solum.engine.runtime;

import org.json.JSONObject;

import java.util.Arrays;

/**
 * Output-neutral telemetry ledger for SLPK / Prism / Flux / Governor work.
 *
 * <p>Unavailable counters are explicit instead of being guessed. This class does not make
 * quality decisions and never modifies renderer state.</p>
 */
public final class SolumRuntimeTelemetry {
    private static final int SAMPLE_CAPACITY = 128;

    private final long[] packageOpenNs = new long[SAMPLE_CAPACITY];
    private final long[] stageActivationNs = new long[SAMPLE_CAPACITY];
    private int packageOpenCount;
    private int stageActivationCount;

    private long bytesRead;
    private long bytesMapped;
    private long bytesDecompressed;
    private long bytesUploadedKnown;
    private long packageOpenFailures;
    private long packageFallbacks;
    private String packageRoute = "baseline_glb";
    private String packageValidation = "not_observed";
    private String packageBuildId = "none";
    private String packageRootSha256 = "none";

    public synchronized void recordPackageOpen(
            long elapsedNs,
            long mappedBytes,
            String buildId,
            String rootSha256) {
        append(packageOpenNs, packageOpenCount++, Math.max(0L, elapsedNs));
        bytesMapped += Math.max(0L, mappedBytes);
        packageRoute = "slpk_v3_mmap_observe";
        packageValidation = "strict_exact_verified";
        packageBuildId = safe(buildId, "unknown");
        packageRootSha256 = safe(rootSha256, "unknown");
    }

    public synchronized void recordPackageFailure(String reason) {
        packageOpenFailures++;
        packageValidation = "failed_" + safe(reason, "unknown");
    }

    public synchronized void recordBaselineRead(long elapsedNs, long readBytes) {
        append(packageOpenNs, packageOpenCount++, Math.max(0L, elapsedNs));
        bytesRead += Math.max(0L, readBytes);
        packageRoute = "baseline_glb_stream_read";
    }

    public synchronized void recordPackageFallback(String reason) {
        packageFallbacks++;
        packageRoute = "baseline_glb_fallback_" + safe(reason, "unknown");
    }

    public synchronized void recordStageActivation(long elapsedNs) {
        append(stageActivationNs, stageActivationCount++, Math.max(0L, elapsedNs));
    }

    public synchronized void recordKnownUploadBytes(long uploadedBytes) {
        bytesUploadedKnown += Math.max(0L, uploadedBytes);
    }

    public synchronized long getBytesRead() {
        return bytesRead;
    }

    public synchronized long getBytesMapped() {
        return bytesMapped;
    }

    public synchronized long getBytesUploadedKnown() {
        return bytesUploadedKnown;
    }

    public synchronized JSONObject toJson() {
        JSONObject json = new JSONObject();
        try {
            json.put("schema", "solum.runtime_telemetry/v1");
            json.put("mode", SolumRuntimeFeatureFlags.TELEMETRY.name());
            json.put("outputChanged", false);
            json.put("packageRoute", packageRoute);
            json.put("packageValidation", packageValidation);
            json.put("packageBuildId", packageBuildId);
            json.put("packageRootSha256", packageRootSha256);
            json.put("packageOpenCount", packageOpenCount);
            json.put("packageOpenFailures", packageOpenFailures);
            json.put("packageFallbacks", packageFallbacks);
            json.put("bytesRead", bytesRead);
            json.put("bytesMapped", bytesMapped);
            json.put("bytesDecompressed", bytesDecompressed);
            json.put("bytesUploadedKnown", bytesUploadedKnown);
            json.put("packageOpenP50Ms", percentileMs(
                packageOpenNs, packageOpenCount, 0.50f));
            json.put("packageOpenP95Ms", percentileMs(
                packageOpenNs, packageOpenCount, 0.95f));
            json.put("packageOpenP99Ms", percentileMs(
                packageOpenNs, packageOpenCount, 0.99f));
            json.put("stageActivationP50Ms", percentileMs(
                stageActivationNs, stageActivationCount, 0.50f));
            json.put("stageActivationP95Ms", percentileMs(
                stageActivationNs, stageActivationCount, 0.95f));
            json.put("stageActivationP99Ms", percentileMs(
                stageActivationNs, stageActivationCount, 0.99f));
            json.put("pageMisses", unavailable("no_slpk_page_runtime_yet"));
            json.put("pageStalls", unavailable("no_slpk_page_runtime_yet"));
            json.put("overfetchBytes", unavailable("no_slpk_page_runtime_yet"));
            json.put("vulkanHeapBudget", unavailable(
                "not_exposed_by_current_filament_java_route"));
            json.put("vulkanHeapUsage", unavailable(
                "not_exposed_by_current_filament_java_route"));
            json.put("shaderPipelineStalls", unavailable(
                "not_exposed_by_current_filament_java_route"));
            json.put("shadowDirtyRatio", unavailable(
                "flux_dirty_shadow_observe_not_integrated"));
            json.put("poseDuplicateRatio", unavailable(
                "animation_runtime_not_integrated"));
            json.put("particleCounts", unavailable(
                "weather_vfx_runtime_not_integrated"));
            json.put("thermalHeadroom", unavailable(
                "android_thermal_observer_not_integrated"));
        } catch (Throwable ignored) {
        }
        return json;
    }

    private static JSONObject unavailable(String reason) {
        JSONObject json = new JSONObject();
        try {
            json.put("status", "UNAVAILABLE");
            json.put("reason", reason);
        } catch (Throwable ignored) {
        }
        return json;
    }

    private static void append(long[] samples, int sequence, long value) {
        samples[sequence % samples.length] = value;
    }

    private static float percentileMs(long[] samples, int totalCount, float p) {
        int count = Math.min(totalCount, samples.length);
        if (count <= 0) return -1.0f;
        long[] sorted = Arrays.copyOf(samples, count);
        Arrays.sort(sorted);
        int index = Math.min(count - 1, Math.max(
            0, (int) Math.ceil(p * count) - 1));
        return sorted[index] / 1_000_000.0f;
    }

    private static String safe(String value, String fallback) {
        return value == null || value.trim().isEmpty()
            ? fallback : value.trim();
    }
}
