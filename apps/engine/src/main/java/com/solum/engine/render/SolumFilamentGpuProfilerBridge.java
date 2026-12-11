package com.solum.engine.render;

import com.google.android.filament.Renderer;

import java.lang.reflect.Method;

/**
 * Optional bridge to the SOLUM profiling API in the separately rebuilt Filament fork.
 *
 * <p>The active SOLUM fork exposes this API publicly. Reflection preserves an explicit fail-closed
 * path for an older baseline AAR without touching a native object or private ABI.</p>
 */
public final class SolumFilamentGpuProfilerBridge {
    public static final String UNAVAILABLE_STATUS =
        "UNAVAILABLE_FILAMENT_FORK_GPU_PROFILER_API_NOT_PRESENT";
    private static final String START_METHOD = "startSolumGpuProfiler";
    private static final String STOP_METHOD = "stopSolumGpuProfiler";

    public static final class Snapshot {
        public final String status;
        public final String json;

        Snapshot(String status, String json) {
            this.status = status;
            this.json = json == null ? "" : json;
        }
    }

    private final Renderer renderer;
    private final Method startMethod;
    private final Method stopMethod;
    private String status = UNAVAILABLE_STATUS;
    private boolean active;

    public SolumFilamentGpuProfilerBridge(Renderer renderer) {
        this.renderer = renderer;
        Method start = null;
        Method stop = null;
        if (renderer != null) {
            try {
                start = renderer.getClass().getMethod(
                    START_METHOD, int.class, int.class);
                stop = renderer.getClass().getMethod(STOP_METHOD);
                status = "AVAILABLE_FILAMENT_FORK_GPU_PROFILER_API";
            } catch (ReflectiveOperationException | SecurityException ignored) {
                status = UNAVAILABLE_STATUS;
            }
        }
        startMethod = start;
        stopMethod = stop;
    }

    public boolean isSupported() {
        return renderer != null && startMethod != null && stopMethod != null;
    }

    public String start(int maxSampledFrames, int samplePeriod) {
        if (!isSupported()) {
            active = false;
            status = UNAVAILABLE_STATUS;
            return status;
        }
        try {
            Object result = startMethod.invoke(
                renderer,
                Math.max(1, maxSampledFrames),
                Math.max(1, samplePeriod));
            active = Boolean.TRUE.equals(result);
            status = active
                ? "CAPTURING_ASYNC_FILAMENT_GPU_FRAME_VIEW_PASS"
                : "UNAVAILABLE_FILAMENT_GPU_TIMESTAMP_CAPABILITY";
        } catch (ReflectiveOperationException | RuntimeException error) {
            active = false;
            status = "ERROR_FILAMENT_GPU_PROFILER_START_"
                + error.getClass().getSimpleName();
        }
        return status;
    }

    public Snapshot stopAndSnapshot() {
        if (!isSupported()) {
            active = false;
            status = UNAVAILABLE_STATUS;
            return new Snapshot(status, "");
        }
        try {
            Object result = stopMethod.invoke(renderer);
            String json = result instanceof String ? (String)result : "";
            active = false;
            if (!isJsonObject(json)) {
                status = "ERROR_FILAMENT_GPU_PROFILER_INVALID_SNAPSHOT";
                return new Snapshot(status, "");
            }
            SolumFilamentGpuProfileIntegrity.Result integrity =
                SolumFilamentGpuProfileIntegrity.sanitize(json);
            json = integrity.json;
            status = !integrity.filterSucceeded
                ? "PARTIAL_FILAMENT_GPU_INTEGRITY_FILTER_FAILED"
                : integrity.rejectedFrames > 0
                    ? "PARTIAL_ASYNC_FILAMENT_GPU_INVALID_FRAMES_REMOVED"
                    : json.contains("\"status\":\"AVAILABLE\"")
                        ? "AVAILABLE_ASYNC_FILAMENT_GPU_FRAME_VIEW_PASS"
                : "PARTIAL_FILAMENT_GPU_PROFILER_SNAPSHOT";
            return new Snapshot(status, json);
        } catch (ReflectiveOperationException | RuntimeException error) {
            active = false;
            status = "ERROR_FILAMENT_GPU_PROFILER_STOP_"
                + error.getClass().getSimpleName();
            return new Snapshot(status, "");
        }
    }

    public boolean isActive() { return active; }
    public String getStatus() { return status; }

    private static boolean isJsonObject(String value) {
        if (value == null) return false;
        String trimmed = value.trim();
        return trimmed.length() >= 2
            && trimmed.charAt(0) == '{'
            && trimmed.charAt(trimmed.length() - 1) == '}';
    }
}
