package com.solum.engine.render;

import com.google.android.filament.Renderer;
import com.google.android.filament.View;

import java.lang.reflect.Method;

/**
 * Optional, fail-closed bridge to the narrow SOLUM Filament V1 shading-cache API.
 *
 * <p>The caller owns all scene validation. This class only forwards the exact target View,
 * validated state key and safe/unsafe decision before the Main Color pass.</p>
 */
public final class SolumFilamentV1ShadingReuseBridge {
    public static final String UNAVAILABLE =
        "UNAVAILABLE_FILAMENT_V1_SHADING_REUSE_API_NOT_PRESENT";

    private final Renderer renderer;
    private final Method configureMethod;
    private final Method configureRegionalMethod;
    private final Method configureRegionalR19Method;
    private final Method statsMethod;
    private long configureCalls;
    private long configureCpuNs;
    private String status = UNAVAILABLE;

    public SolumFilamentV1ShadingReuseBridge(Renderer renderer) {
        this.renderer = renderer;
        Method configure = null;
        Method configureRegional = null;
        Method configureRegionalR19 = null;
        Method stats = null;
        if (renderer != null) {
            try {
                configure = renderer.getClass().getMethod(
                    "setSolumV1ShadingReuse", View.class,
                    boolean.class, boolean.class, long.class);
                stats = renderer.getClass().getMethod(
                    "getSolumV1ShadingReuseStats");
                status = "AVAILABLE_FILAMENT_V1_SHADING_REUSE_API";
            } catch (ReflectiveOperationException | SecurityException ignored) {
                status = UNAVAILABLE;
            }
            try {
                configureRegional = renderer.getClass().getMethod(
                    "setSolumTesseraRegional", View.class,
                    boolean.class, boolean.class, long.class,
                    float.class, float.class, float.class, float.class);
            } catch (ReflectiveOperationException | SecurityException ignored) {
                configureRegional = null;
            }
            try {
                configureRegionalR19 = renderer.getClass().getMethod(
                    "setSolumTesseraRegionalR19", View.class,
                    boolean.class, boolean.class, long.class,
                    float.class, float.class, float.class, float.class,
                    boolean.class, boolean.class);
            } catch (ReflectiveOperationException | SecurityException ignored) {
                configureRegionalR19 = null;
            }
        }
        configureMethod = configure;
        configureRegionalMethod = configureRegional;
        configureRegionalR19Method = configureRegionalR19;
        statsMethod = stats;
    }

    public boolean isSupported() {
        return renderer != null && configureMethod != null && statsMethod != null;
    }

    public boolean isRegionalSupported() {
        return isSupported() && configureRegionalMethod != null;
    }

    public boolean isRegionalR19Supported() {
        return isSupported() && configureRegionalR19Method != null;
    }

    public boolean configure(View view, boolean enabled, boolean safeToReuse, long stateKey) {
        if (!isSupported() || (enabled && view == null)) {
            status = isSupported() ? "FAILED_V1_TARGET_VIEW_MISSING" : UNAVAILABLE;
            return false;
        }
        long startedNs = System.nanoTime();
        try {
            configureMethod.invoke(renderer, view, enabled, safeToReuse, stateKey);
            status = enabled
                ? (safeToReuse ? "V1_ARMED_SAFE" : "V1_ARMED_FAIL_CLOSED")
                : "V1_DISABLED_BASELINE";
            return true;
        } catch (ReflectiveOperationException | RuntimeException error) {
            status = "FAILED_V1_CONFIGURE_" + error.getClass().getSimpleName();
            return false;
        } finally {
            configureCalls++;
            configureCpuNs += Math.max(0L, System.nanoTime() - startedNs);
        }
    }

    public boolean configureRegional(View view, boolean enabled, boolean safeToReuse,
            long stateKey, float dirtyLeft, float dirtyBottom,
            float dirtyWidth, float dirtyHeight) {
        if (!isRegionalSupported() || (enabled && view == null)) {
            status = isRegionalSupported()
                ? "FAILED_TESSERA_REGIONAL_TARGET_VIEW_MISSING"
                : "UNAVAILABLE_FILAMENT_TESSERA_REGIONAL_API_NOT_PRESENT";
            return false;
        }
        long startedNs = System.nanoTime();
        try {
            configureRegionalMethod.invoke(renderer, view, enabled, safeToReuse,
                stateKey, dirtyLeft, dirtyBottom, dirtyWidth, dirtyHeight);
            status = enabled
                ? (safeToReuse ? "TESSERA_REGIONAL_ARMED_SAFE"
                    : "TESSERA_REGIONAL_ARMED_FAIL_CLOSED")
                : "TESSERA_REGIONAL_DISABLED_BASELINE";
            return true;
        } catch (ReflectiveOperationException | RuntimeException error) {
            status = "FAILED_TESSERA_REGIONAL_CONFIGURE_"
                + error.getClass().getSimpleName();
            return false;
        } finally {
            configureCalls++;
            configureCpuNs += Math.max(0L, System.nanoTime() - startedNs);
        }
    }

    public boolean configureRegionalR19(View view, boolean enabled, boolean safeToReuse,
            long stateKey, float dirtyLeft, float dirtyBottom,
            float dirtyWidth, float dirtyHeight, boolean opaqueEarlySkip,
            boolean requestExactCoverage) {
        if (!isRegionalR19Supported() || (enabled && view == null)) {
            status = isRegionalR19Supported()
                ? "FAILED_TESSERA_R19_TARGET_VIEW_MISSING"
                : "UNAVAILABLE_FILAMENT_TESSERA_R19_API_NOT_PRESENT";
            return false;
        }
        long startedNs = System.nanoTime();
        try {
            configureRegionalR19Method.invoke(renderer, view, enabled, safeToReuse,
                stateKey, dirtyLeft, dirtyBottom, dirtyWidth, dirtyHeight,
                opaqueEarlySkip, requestExactCoverage);
            status = enabled
                ? (safeToReuse ? "TESSERA_R19_OPAQUE_EARLY_SKIP_ARMED"
                    : "TESSERA_R19_ARMED_FAIL_CLOSED")
                : "TESSERA_R19_DISABLED_BASELINE";
            return true;
        } catch (ReflectiveOperationException | RuntimeException error) {
            status = "FAILED_TESSERA_R19_CONFIGURE_"
                + error.getClass().getSimpleName();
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
                if (value instanceof String && isJsonObject((String)value)) {
                    nativeJson = ((String)value).trim();
                } else {
                    status = "FAILED_V1_STATS_INVALID_JSON";
                }
            } catch (ReflectiveOperationException | RuntimeException error) {
                status = "FAILED_V1_STATS_" + error.getClass().getSimpleName();
            }
        }
        double averageUs = configureCalls > 0L
            ? configureCpuNs / 1000.0 / configureCalls : 0.0;
        return "{\"bridge_status\":\"" + escape(status)
            + "\",\"configure_calls\":" + configureCalls
            + ",\"validation_apply_cpu_total_ns\":" + configureCpuNs
            + ",\"validation_apply_cpu_avg_us\":" + averageUs
            + ",\"native\":" + nativeJson + "}";
    }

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
