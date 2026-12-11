package com.solum.engine.render;

import com.google.android.filament.View;

/**
 * Fail-closed session runtime bridge for the pinned SOLUM adaptive-TAA Filament ABI.
 * The exact legacy 0.08 route remains the rollback and no mode is persisted.
 */
public final class SolumFilamentAdaptiveTaaBridge {
    public enum Mode {
        LEGACY_008(0, 0.08f, false, false, false),
        ADAPTIVE_PREV_DEPTH(2, 0.08f, true, true, false),
        PREV_DEPTH_STABLE_ACCUM(4, 0.08f, true, true, true),
        CURRENT_ONLY_100(3, 1.00f, false, false, false);

        public final int nativeValue;
        public final float feedback;
        public final boolean adaptive;
        public final boolean previousDepth;
        public final boolean stableAccumulation;

        Mode(int nativeValue, float feedback, boolean adaptive, boolean previousDepth,
                boolean stableAccumulation) {
            this.nativeValue = nativeValue;
            this.feedback = feedback;
            this.adaptive = adaptive;
            this.previousDepth = previousDepth;
            this.stableAccumulation = stableAccumulation;
        }

        static Mode fromNative(int value) {
            for (Mode mode : values()) {
                if (mode.nativeValue == value) return mode;
            }
            return null;
        }
    }

    public static final class Result {
        public final boolean success;
        public final Mode requestedMode;
        public final Mode actualMode;
        public final float actualFeedback;
        public final String reason;

        private Result(boolean success, Mode requestedMode, Mode actualMode,
                float actualFeedback, String reason) {
            this.success = success;
            this.requestedMode = requestedMode;
            this.actualMode = actualMode;
            this.actualFeedback = actualFeedback;
            this.reason = reason == null || reason.trim().isEmpty()
                ? "unspecified" : reason.trim();
        }

        public static Result failed(Mode requestedMode, String reason) {
            return new Result(false, requestedMode, null, Float.NaN, reason);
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
        if (!LIBRARY_LOADED) return Result.failed(Mode.LEGACY_008, LIBRARY_STATUS);
        long handle = nativeHandle(view);
        if (handle == 0L) return Result.failed(Mode.LEGACY_008, "filament_view_missing");
        int abi = nativeAbiStatus(handle);
        if (abi != 3) {
            return Result.failed(Mode.LEGACY_008,
                "adaptive_taa_abi_unavailable_" + abi + "_" + nativeLastError());
        }
        int actualNative = nativeGetMode(handle);
        Mode actual = Mode.fromNative(actualNative);
        float feedback = nativeGetFeedback(handle);
        if (actual == null || !Float.isFinite(feedback)) {
            return Result.failed(Mode.LEGACY_008,
                "adaptive_taa_readback_failed_" + nativeLastError());
        }
        return new Result(true, actual, actual, feedback,
            "adaptive_taa_abi_v3_stable_accum_ready");
    }

    public Result apply(View view, Mode requestedMode) {
        Mode requested = requestedMode == null ? Mode.LEGACY_008 : requestedMode;
        if (!LIBRARY_LOADED) return Result.failed(requested, LIBRARY_STATUS);
        long handle = nativeHandle(view);
        if (handle == 0L) return Result.failed(requested, "filament_view_missing");
        int abi = nativeAbiStatus(handle);
        if (abi != 3) {
            return Result.failed(requested,
                "adaptive_taa_abi_unavailable_" + abi + "_" + nativeLastError());
        }
        int actualNative = nativeSetMode(handle, requested.nativeValue);
        Mode actual = Mode.fromNative(actualNative);
        float feedback = nativeGetFeedback(handle);
        if (actual != requested || !Float.isFinite(feedback)
                || Math.abs(feedback - requested.feedback) > 0.000001f) {
            return new Result(false, requested, actual, feedback,
                "adaptive_taa_apply_or_readback_failed_" + nativeLastError());
        }
        return new Result(true, requested, actual, feedback, nativeLastError());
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
    private static native int nativeGetMode(long nativeView);
    private static native float nativeGetFeedback(long nativeView);
    private static native int nativeSetMode(long nativeView, int mode);
    private static native String nativeLastError();
}
