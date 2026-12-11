package com.solum.engine.render;

import com.google.android.filament.View;

/**
 * Session-only discriminator for the pinned Filament 1.71.4-ci-perf-r6 native TAA upscaling path.
 *
 * <p>The R6 Java setter does not forward {@code TemporalAntiAliasingOptions.upscaling}. This
 * bridge changes only that native field and verifies the readback. It is deliberately fail-closed
 * and must not become a persisted/startup option before device visual and GPU acceptance.</p>
 */
public final class SolumFilamentTaaUpscalingBridge {
    public static final float FIXED_INPUT_SCALE = 0.95f;
    public static final float SINGLE_TAAU_FACTOR = 1.0f / FIXED_INPUT_SCALE;
    public static final float BASELINE_FACTOR = 1.0f;

    public static final class Result {
        public final boolean success;
        public final float requestedFactor;
        public final float actualFactor;
        public final String reason;

        private Result(
                boolean success,
                float requestedFactor,
                float actualFactor,
                String reason) {
            this.success = success;
            this.requestedFactor = requestedFactor;
            this.actualFactor = actualFactor;
            this.reason = reason == null || reason.trim().isEmpty()
                ? "unspecified" : reason.trim();
        }

        public static Result failed(float requestedFactor, String reason) {
            return new Result(false, requestedFactor, Float.NaN, reason);
        }
    }

    private static final boolean LIBRARY_LOADED;
    private static final String LIBRARY_STATUS;

    static {
        boolean loaded = false;
        String status = "not_loaded";
        try {
            System.loadLibrary("solum_engine");
            loaded = true;
            status = "solum_engine_loaded";
        } catch (Throwable error) {
            status = "solum_engine_load_failed_" + error.getClass().getSimpleName();
        }
        LIBRARY_LOADED = loaded;
        LIBRARY_STATUS = status;
    }

    public Result probe(View view) {
        if (!LIBRARY_LOADED) return Result.failed(BASELINE_FACTOR, LIBRARY_STATUS);
        long handle = nativeHandle(view);
        if (handle == 0L) return Result.failed(BASELINE_FACTOR, "filament_view_missing");
        int status = nativeAbiStatus(handle);
        if (status != 1) {
            return Result.failed(BASELINE_FACTOR,
                "pinned_r6_abi_unavailable_" + status + "_" + nativeLastError());
        }
        float actual = nativeGetTaaUpscaling(handle);
        if (!Float.isFinite(actual)) {
            return Result.failed(BASELINE_FACTOR,
                "native_readback_failed_" + nativeLastError());
        }
        return new Result(true, actual, actual, "pinned_r6_abi_ready");
    }

    public Result apply(View view, float requestedFactor) {
        if (!isAllowedFactor(requestedFactor)) {
            return Result.failed(requestedFactor, "factor_outside_bounded_discriminator");
        }
        Result capability = probe(view);
        if (!capability.success) return Result.failed(requestedFactor, capability.reason);
        long handle = nativeHandle(view);
        float actual = nativeSetTaaUpscaling(handle, requestedFactor);
        if (!Float.isFinite(actual)) {
            return Result.failed(requestedFactor,
                "native_apply_failed_" + nativeLastError());
        }
        if (Math.abs(actual - requestedFactor) > 0.0001f) {
            return new Result(false, requestedFactor, actual,
                "native_readback_mismatch");
        }
        return new Result(true, requestedFactor, actual,
            requestedFactor > BASELINE_FACTOR
                ? "single_taau_fixed_0_95_native_readback_pass"
                : "baseline_native_upscaling_restored");
    }

    private static boolean isAllowedFactor(float factor) {
        if (!Float.isFinite(factor)) return false;
        return Math.abs(factor - BASELINE_FACTOR) <= 0.0001f
            || Math.abs(factor - SINGLE_TAAU_FACTOR) <= 0.0001f;
    }

    private static long nativeHandle(View view) {
        if (view == null) return 0L;
        try {
            return view.getNativeObject();
        } catch (Throwable ignored) {
            return 0L;
        }
    }

    private static native int nativeAbiStatus(long nativeView);
    private static native float nativeGetTaaUpscaling(long nativeView);
    private static native float nativeSetTaaUpscaling(long nativeView, float factor);
    private static native String nativeLastError();
}
