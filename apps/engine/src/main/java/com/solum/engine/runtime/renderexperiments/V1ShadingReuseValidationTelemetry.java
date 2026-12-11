package com.solum.engine.runtime.renderexperiments;

import java.util.EnumMap;
import java.util.List;
import java.util.Locale;

/** Exact Java-side reasons that can keep the conservative V1 owner fail-closed. */
public final class V1ShadingReuseValidationTelemetry {
    public enum Reason {
        TEST_ISOLATION_INVALID("test_isolation_invalid"),
        PLAY_ACTIVE("play_active"),
        TIME_NOT_STOPPED("time_not_stopped"),
        LOADING_NOT_COMPLETE("loading_not_complete"),
        CLOUD_NOT_READY("cloud_not_ready"),
        WEATHER_TRANSITION_ACTIVE("weather_transition_active"),
        RAIN_ACTIVE("rain_active"),
        SNOW_ACTIVE("snow_active"),
        DUST_ACTIVE("dust_active"),
        LIGHTNING_ACTIVE("lightning_active"),
        ANIMATION_MOVER_ACTIVE("animation_mover_active"),
        REGIONAL_GPU_COVERAGE_UNAVAILABLE("regional_gpu_coverage_unavailable"),
        DEVICE_PROOF_FORCE_CURRENT("device_proof_force_current"),
        CONFIGURATION_CHANGED("configuration_changed"),
        FINGERPRINT_NOT_STABLE("fingerprint_not_stable"),
        CAMERA_FINGERPRINT_CHANGED("camera_fingerprint_changed"),
        ENVIRONMENT_FINGERPRINT_CHANGED("environment_fingerprint_changed"),
        LIGHT_FINGERPRINT_CHANGED("light_fingerprint_changed"),
        OTHER_UNKNOWN("other_unknown");

        public final String key;

        Reason(String key) { this.key = key; }
    }

    private final EnumMap<Reason, Long> counters = new EnumMap<>(Reason.class);
    private long validationFrames;
    private long acceptedFrames;
    private long rejectedFrames;
    private String primaryReason = "not_observed";

    public V1ShadingReuseValidationTelemetry() { reset(); }

    public synchronized void reset() {
        counters.clear();
        for (Reason reason : Reason.values()) counters.put(reason, 0L);
        validationFrames = 0L;
        acceptedFrames = 0L;
        rejectedFrames = 0L;
        primaryReason = "not_observed";
    }

    public synchronized void recordAccepted() {
        validationFrames++;
        acceptedFrames++;
        primaryReason = "accepted";
    }

    public synchronized void recordRejected(List<Reason> reasons) {
        validationFrames++;
        rejectedFrames++;
        Reason primary = reasons == null || reasons.isEmpty()
            ? Reason.OTHER_UNKNOWN : reasons.get(0);
        primaryReason = primary.key;
        if (reasons == null || reasons.isEmpty()) {
            increment(Reason.OTHER_UNKNOWN);
            return;
        }
        for (Reason reason : reasons) {
            if (reason != null) increment(reason);
        }
    }

    private void increment(Reason reason) {
        counters.put(reason, counters.get(reason) + 1L);
    }

    public synchronized long count(Reason reason) {
        Long count = counters.get(reason);
        return count == null ? 0L : count;
    }

    public synchronized String primaryReason() { return primaryReason; }

    public synchronized String toJson() {
        StringBuilder out = new StringBuilder(2048);
        out.append('{')
            .append("\"schema\":\"solum.v1_rejection_reasons/v1\",")
            .append("\"validationFrames\":").append(validationFrames).append(',')
            .append("\"acceptedFrames\":").append(acceptedFrames).append(',')
            .append("\"rejectedFrames\":").append(rejectedFrames).append(',')
            .append("\"acceptancePercent\":")
            .append(number(validationFrames == 0L ? Double.NaN
                : acceptedFrames * 100.0 / validationFrames)).append(',')
            .append("\"primaryRejectionReason\":\"")
            .append(escape(primaryReason)).append("\",")
            .append("\"reasons\":{");
        int index = 0;
        for (Reason reason : Reason.values()) {
            if (index++ > 0) out.append(',');
            out.append('"').append(reason.key).append("\":")
                .append(count(reason));
        }
        return out.append("}}").toString();
    }

    private static String number(double value) {
        return Double.isFinite(value)
            ? String.format(Locale.US, "%.6f", value) : "null";
    }

    private static String escape(String value) {
        return (value == null ? "unknown" : value)
            .replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "\\n").replace("\r", "\\r");
    }
}
