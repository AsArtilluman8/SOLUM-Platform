package com.solum.engine.runtime;

import com.solum.engine.environment.p63.SolumEnvironmentIsolationMode;
import com.solum.engine.environment.p63.SolumFilamentEnvironmentAdapter;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * R27 same-image static Cloud cost-basis using the already accepted dirty/frequency owner.
 * SOURCE renders every Cloud view; candidate converges one complete CloudFrame and then reuses it
 * only while the camera and world scheduling key remain stable.
 */
public final class SolumDeviceTwinCloudFrequencyExperiment
        implements SolumDeviceTwinExperiment {
    private SolumFilamentEnvironmentAdapter environment;
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        requested = true;
        long started = System.nanoTime();
        try {
            environment = context.getCore().getEnvironmentAdapter();
            if (environment == null
                    || environment.getIsolationMode()
                        != SolumEnvironmentIsolationMode.ACCEPTED_COMBINED) {
                throw new IllegalStateException("accepted_combined_environment_required");
            }
            environment.resetCloudFreshnessTelemetry("WARMUP");
            environment.setSensusWorldOptimizationEnabled(true);
            actual = environment.isSensusWorldOptimizationEnabled();
            effective = actual;
            fallbackReason = effective ? "NONE" : "CLOUD_FREQUENCY_ENABLE_READBACK_FALSE";
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "CLOUD_FREQUENCY_PREPARE_"
                + error.getClass().getSimpleName();
            try {
                if (environment != null) {
                    environment.setSensusWorldOptimizationEnabled(false);
                }
            } catch (Throwable ignored) { }
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex) {
        if (environment == null) return;
        environment.setCloudFreshnessTelemetryPhase(phase.name());
        if (phase == Phase.MEASURED && frameIndex == 0) {
            environment.setPerformanceMarkersEnabled(true);
        }
    }

    @Override public boolean isEffective() { return effective; }

    @Override public JSONObject readback() throws Exception {
        JSONObject freshness = environment == null ? new JSONObject()
            : new JSONObject(environment.finishCloudFreshnessTelemetry());
        int measured = 0;
        int reused = 0;
        int updated = 0;
        int stale = 0;
        long maximumAgeFrames = 0L;
        JSONArray frames = freshness.optJSONArray("frames");
        if (frames != null) {
            for (int index = 0; index < frames.length(); index++) {
                JSONObject frame = frames.optJSONObject(index);
                if (frame == null
                        || !"MEASURED".equalsIgnoreCase(frame.optString("phase"))) {
                    continue;
                }
                measured++;
                if ("REUSE".equals(frame.optString("reuseDecision"))) reused++;
                else updated++;
                if (frame.optBoolean("staleCameraFrame", false)) stale++;
                maximumAgeFrames = Math.max(maximumAgeFrames,
                    frame.optLong("agePresentedFrames", 0L));
            }
        }
        boolean measuredEffective = effective && measured > 0 && reused > 0 && stale == 0;
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.r27_cloud_frequency_basis/v1");
        out.put("diagnosticOnly", true);
        out.put("productionCandidate", false);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", measuredEffective);
        out.put("healthy", measuredEffective);
        out.put("fallback", !measuredEffective);
        out.put("fallbackReason", measuredEffective ? "NONE"
            : "CLOUD_FREQUENCY_MEASURED_CONTRACT_" + fallbackReason);
        out.put("duplicateExecution", measuredEffective ? 0 : -1);
        out.put("isolationMode", environment == null ? "UNKNOWN"
            : environment.getIsolationActualId());
        out.put("measuredFrames", measured);
        out.put("reuseFrames", reused);
        out.put("currentFrames", updated);
        out.put("reuseRatio", measured == 0 ? 0.0 : (double) reused / measured);
        out.put("staleCameraFrames", stale);
        out.put("maximumSnapshotAgeFrames", maximumAgeFrames);
        out.put("densitySubmitCalls", environment == null ? -1L
            : environment.getCloudDensitySubmitCalls());
        out.put("lightingSubmitCalls", environment == null ? -1L
            : environment.getCloudLightingSubmitCalls());
        out.put("reconstructSubmitCalls", environment == null ? -1L
            : environment.getCloudReconstructSubmitCalls());
        out.put("prepareNanos", prepareNanos);
        out.put("freshness", freshness);
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (environment != null) {
                environment.setSensusWorldOptimizationEnabled(false);
            }
        } catch (Throwable ignored) { }
    }
}
