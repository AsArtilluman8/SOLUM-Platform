package com.solum.engine.runtime.renderexperiments;

import com.google.android.filament.Engine;
import com.google.android.filament.View;

/**
 * Session-only first V2 discriminator using Filament's existing Main Color DSR + native SGSR.
 *
 * <p>A homogeneous 0.5 scale is a uniform 2x2 spatial shading grid. This deliberately does not
 * claim the final selective-rate atlas: full-rate edge/reactive repair needs a later narrow
 * Filament extension. The bridge owns exact option readback and bit-for-bit rollback.</p>
 */
public final class V2SpatialReconstructionBridge {
    public static final float UNIFORM_2X2_SCALE = 0.5f;
    public static final float SWEEP_SCALE_058 = 0.58f;
    public static final float SWEEP_SCALE_072 = 0.72f;

    public static final class Result {
        public final boolean success;
        public final boolean active;
        public final boolean baselineRestored;
        public final float actualMinScale;
        public final float actualMaxScale;
        public final String actualQuality;
        public final String reason;

        private Result(
                boolean success,
                boolean active,
                boolean baselineRestored,
                float actualMinScale,
                float actualMaxScale,
                String actualQuality,
                String reason) {
            this.success = success;
            this.active = active;
            this.baselineRestored = baselineRestored;
            this.actualMinScale = actualMinScale;
            this.actualMaxScale = actualMaxScale;
            this.actualQuality = actualQuality == null ? "UNKNOWN" : actualQuality;
            this.reason = safe(reason);
        }
    }

    private View.DynamicResolutionOptions baseline;
    private boolean active;
    private Result lastResult = result(
        false, false, true, null, "not_probed");

    public synchronized boolean isSupported(View view, Engine engine) {
        if (view == null || engine == null) {
            lastResult = result(false, active, !active, null,
                view == null ? "filament_view_missing" : "filament_engine_missing");
            return false;
        }
        View.DynamicResolutionOptions current;
        try {
            current = view.getDynamicResolutionOptions();
        } catch (Throwable error) {
            lastResult = result(false, active, !active, null,
                "dynamic_resolution_readback_failed_" + error.getClass().getSimpleName());
            return false;
        }
        if (current == null || current.quality == null) {
            lastResult = result(false, active, !active, current,
                "dynamic_resolution_options_incomplete");
            return false;
        }
        if (view.getBlendMode() != View.BlendMode.OPAQUE) {
            lastResult = result(false, active, !active, current,
                "v2_native_sgsr_requires_opaque_main_view");
            return false;
        }
        lastResult = result(true, active, !active, current,
            active ? "uniform_2x2_native_sgsr_active" : "v2_native_sgsr_capability_ready");
        return true;
    }

    public synchronized Result activate(View view, Engine engine) {
        return activate(view, engine, UNIFORM_2X2_SCALE);
    }

    /** Session-only comparable SGSR scale sweep; production V2 remains exactly 0.50. */
    public synchronized Result activate(View view, Engine engine, float requestedScale) {
        if (!supportedSweepScale(requestedScale)) {
            lastResult = result(false, active, !active, safeReadback(view),
                "unsupported_v2_sweep_scale_" + requestedScale);
            return lastResult;
        }
        if (!isSupported(view, engine)) return lastResult;
        if (active) {
            View.DynamicResolutionOptions actual = view.getDynamicResolutionOptions();
            boolean matches = matchesScale(actual, requestedScale);
            if (!matches) {
                boolean restored = restoreOptions(view, engine);
                if (!restored) {
                    lastResult = result(false, true, false, safeReadback(view),
                        "v2_sweep_previous_scale_restore_failed");
                    return lastResult;
                }
                return activate(view, engine, requestedScale);
            }
            lastResult = result(matches, matches, false, actual,
                matches ? "uniform_scale_native_sgsr_active_" + requestedScale
                    : "v2_active_readback_mismatch");
            return lastResult;
        }

        baseline = copy(view.getDynamicResolutionOptions());
        View.DynamicResolutionOptions requested = copy(baseline);
        requested.enabled = true;
        requested.minScale = requestedScale;
        requested.maxScale = requestedScale;
        requested.homogeneousScaling = true;
        requested.quality = View.QualityLevel.MEDIUM;
        try {
            view.setDynamicResolutionOptions(requested);
            View.DynamicResolutionOptions actual = view.getDynamicResolutionOptions();
            if (!matchesScale(actual, requestedScale)) {
                boolean restored = restoreOptions(view, engine);
                lastResult = result(false, false, restored, actual,
                    "v2_native_sgsr_apply_readback_mismatch");
                return lastResult;
            }
            view.clearFrameHistory(engine);
            active = true;
            lastResult = result(true, true, false, actual,
                "uniform_scale_native_sgsr_discriminator_" + requestedScale
                    + "_no_selective_edge_masks");
            return lastResult;
        } catch (Throwable error) {
            boolean restored = restoreOptions(view, engine);
            lastResult = result(false, false, restored,
                safeReadback(view),
                "v2_native_sgsr_activation_failed_"
                    + error.getClass().getSimpleName());
            return lastResult;
        }
    }

    public synchronized Result deactivate(View view, Engine engine, String trigger) {
        if (!active && baseline == null) {
            lastResult = result(true, false, true, safeReadback(view),
                "v2_baseline_untouched_" + safe(trigger));
            return lastResult;
        }
        boolean restored = restoreOptions(view, engine);
        View.DynamicResolutionOptions actual = safeReadback(view);
        lastResult = result(restored, false, restored, actual,
            restored ? "v2_exact_baseline_restored_" + safe(trigger)
                : "v2_baseline_restore_failed_" + safe(trigger));
        return lastResult;
    }

    public synchronized Result getLastResult() {
        return lastResult;
    }

    private boolean restoreOptions(View view, Engine engine) {
        if (baseline == null) {
            active = false;
            return true;
        }
        View.DynamicResolutionOptions expected = copy(baseline);
        boolean restored = false;
        try {
            if (view == null || engine == null) return false;
            view.setDynamicResolutionOptions(copy(expected));
            restored = equal(expected, view.getDynamicResolutionOptions());
            if (restored) view.clearFrameHistory(engine);
        } catch (Throwable ignored) {
            restored = false;
        }
        if (restored) {
            active = false;
            baseline = null;
        }
        return restored;
    }

    private static boolean matchesV2(View.DynamicResolutionOptions actual) {
        return matchesScale(actual, UNIFORM_2X2_SCALE);
    }

    private static boolean matchesScale(
            View.DynamicResolutionOptions actual, float expectedScale) {
        return actual != null
            && actual.enabled
            && bitsEqual(actual.minScale, expectedScale)
            && bitsEqual(actual.maxScale, expectedScale)
            && actual.homogeneousScaling
            && actual.quality == View.QualityLevel.MEDIUM;
    }

    private static boolean supportedSweepScale(float value) {
        return bitsEqual(value, UNIFORM_2X2_SCALE)
            || bitsEqual(value, SWEEP_SCALE_058)
            || bitsEqual(value, SWEEP_SCALE_072);
    }

    private static boolean equal(
            View.DynamicResolutionOptions expected,
            View.DynamicResolutionOptions actual) {
        return expected != null && actual != null
            && expected.enabled == actual.enabled
            && bitsEqual(expected.minScale, actual.minScale)
            && bitsEqual(expected.maxScale, actual.maxScale)
            && bitsEqual(expected.sharpness, actual.sharpness)
            && expected.homogeneousScaling == actual.homogeneousScaling
            && expected.quality == actual.quality;
    }

    private static View.DynamicResolutionOptions copy(
            View.DynamicResolutionOptions source) {
        View.DynamicResolutionOptions copy = new View.DynamicResolutionOptions();
        if (source == null) return copy;
        copy.minScale = source.minScale;
        copy.maxScale = source.maxScale;
        copy.sharpness = source.sharpness;
        copy.enabled = source.enabled;
        copy.homogeneousScaling = source.homogeneousScaling;
        copy.quality = source.quality;
        return copy;
    }

    private static View.DynamicResolutionOptions safeReadback(View view) {
        try {
            return view == null ? null : view.getDynamicResolutionOptions();
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static Result result(
            boolean success,
            boolean active,
            boolean restored,
            View.DynamicResolutionOptions actual,
            String reason) {
        return new Result(
            success,
            active,
            restored,
            actual == null ? Float.NaN : actual.minScale,
            actual == null ? Float.NaN : actual.maxScale,
            actual == null || actual.quality == null
                ? "UNKNOWN" : actual.quality.name(),
            reason);
    }

    private static boolean bitsEqual(float left, float right) {
        return Float.floatToIntBits(left) == Float.floatToIntBits(right);
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty()
            ? "unspecified" : value.trim();
    }
}
