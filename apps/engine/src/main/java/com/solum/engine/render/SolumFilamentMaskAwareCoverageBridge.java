package com.solum.engine.render;

import com.google.android.filament.Renderer;
import com.google.android.filament.View;

import java.lang.reflect.Method;

/**
 * Optional fail-closed bridge for PERF V3 T3 masked coverage.
 *
 * <p>The current R19 AAR does not expose this API. Reflection keeps the accepted baseline
 * buildable until the exact R20 Filament artifact is compiled, verified and promoted.</p>
 */
public final class SolumFilamentMaskAwareCoverageBridge {
    public static final String UNAVAILABLE =
        "UNAVAILABLE_FILAMENT_T3_MASK_AWARE_COVERAGE_API_NOT_PRESENT";

    private final Renderer renderer;
    private final Method configureMethod;
    private final Method statsMethod;
    private long configureCalls;
    private long configureCpuNs;
    private boolean requested;
    private String status = UNAVAILABLE;

    public SolumFilamentMaskAwareCoverageBridge(Renderer renderer) {
        this.renderer = renderer;
        Method configure = null;
        Method stats = null;
        if (renderer != null) {
            try {
                configure = renderer.getClass().getMethod(
                    "setSolumMaskAwareCoverage", View.class, boolean.class);
                stats = renderer.getClass().getMethod(
                    "getSolumMaskAwareCoverageStats");
                status = "AVAILABLE_FILAMENT_T3_MASK_AWARE_COVERAGE_API";
            } catch (ReflectiveOperationException | SecurityException ignored) {
                status = UNAVAILABLE;
            }
        }
        configureMethod = configure;
        statsMethod = stats;
    }

    public boolean isSupported() {
        return renderer != null && configureMethod != null && statsMethod != null;
    }

    public boolean configure(View view, boolean enabled) {
        requested = enabled;
        if (!isSupported() || (enabled && view == null)) {
            status = isSupported()
                ? "FAILED_T3_TARGET_VIEW_MISSING" : UNAVAILABLE;
            return false;
        }
        long startedNs = System.nanoTime();
        try {
            configureMethod.invoke(renderer, view, enabled);
            status = enabled
                ? "T3_MASK_AWARE_COVERAGE_ARMED"
                : "T3_MASK_AWARE_COVERAGE_DISABLED_BASELINE";
            return true;
        } catch (ReflectiveOperationException | RuntimeException error) {
            status = "FAILED_T3_CONFIGURE_" + error.getClass().getSimpleName();
            return false;
        } finally {
            configureCalls++;
            configureCpuNs += Math.max(0L, System.nanoTime() - startedNs);
        }
    }

    public String statsJson() {
        String nativeJson = "{}";
        if (isSupported()) {
            try {
                Object value = statsMethod.invoke(renderer);
                if (value instanceof String && isJsonObject((String) value)) {
                    nativeJson = ((String) value).trim();
                } else {
                    status = "FAILED_T3_STATS_INVALID_JSON";
                }
            } catch (ReflectiveOperationException | RuntimeException error) {
                status = "FAILED_T3_STATS_" + error.getClass().getSimpleName();
            }
        }
        double averageUs = configureCalls > 0L
            ? configureCpuNs / 1000.0 / configureCalls : 0.0;
        return "{\"bridge_status\":\"" + escape(status)
            + "\",\"requested\":" + requested
            + ",\"supported\":" + isSupported()
            + ",\"configure_calls\":" + configureCalls
            + ",\"configure_cpu_total_ns\":" + configureCpuNs
            + ",\"configure_cpu_avg_us\":" + averageUs
            + ",\"native\":" + nativeJson + "}";
    }

    public boolean isRequested() { return requested; }

    public String getStatus() { return status; }

    public void resetMeasurements() {
        configureCalls = 0L;
        configureCpuNs = 0L;
    }

    private static boolean isJsonObject(String value) {
        if (value == null) return false;
        String text = value.trim();
        return text.length() >= 2 && text.charAt(0) == '{'
            && text.charAt(text.length() - 1) == '}';
    }

    private static String escape(String value) {
        if (value == null) return "";
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
