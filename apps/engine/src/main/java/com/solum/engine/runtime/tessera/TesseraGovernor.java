package com.solum.engine.runtime.tessera;

/**
 * Small deterministic Tessera V1 governor. It changes only the proven Spatial scale and uses
 * sustained pressure/recovery windows plus a cooldown so scale cannot oscillate frame-to-frame.
 */
public final class TesseraGovernor {
    public enum State { DISABLED, OBSERVE, ACTIVE, COOLDOWN, FALLBACK }

    public static final float QUALITY_SCALE = 0.72f;
    public static final float BALANCED_SCALE = 0.58f;
    public static final float PERFORMANCE_SCALE = 0.50f;
    public static final float DEFAULT_BUDGET_MS = 33.3f;

    // Runtime inputs are distinct GPU captures or honest one-second Presented windows, not
    // Choreographer callbacks. These counts therefore represent sustained seconds/samples.
    private static final int OBSERVE_SAMPLES = 3;
    private static final int PRESSURE_SAMPLES = 3;
    private static final int SEVERE_PRESSURE_SAMPLES = 2;
    private static final int RECOVERY_SAMPLES = 5;
    private static final long COOLDOWN_NS = 2_000_000_000L;

    private State state = State.DISABLED;
    private float targetScale = QUALITY_SCALE;
    private float budgetMs = DEFAULT_BUDGET_MS;
    private int validSamples;
    private int pressureSamples;
    private int severePressureSamples;
    private int recoverySamples;
    private long cooldownUntilNs;
    private long transitionCount;
    private String lastTransitionReason = "not_started";

    public synchronized void start(float initialScale, long nowNs) {
        targetScale = supportedScale(initialScale);
        validSamples = pressureSamples = severePressureSamples = recoverySamples = 0;
        cooldownUntilNs = Math.max(0L, nowNs);
        transition(State.OBSERVE, "adaptive_observe_start");
    }

    public synchronized void disable(String reason) {
        validSamples = pressureSamples = severePressureSamples = recoverySamples = 0;
        transition(State.DISABLED, "disabled_" + safe(reason));
    }

    public synchronized void fallback(String reason) {
        transition(State.FALLBACK, "fallback_" + safe(reason));
    }

    /** Returns true only when the requested Spatial scale changed. */
    public synchronized boolean update(
            long nowNs,
            float frameBudgetSignalMs,
            boolean signalValid,
            int thermalStatus,
            boolean reuseSafe,
            float currentRatio) {
        if (state == State.DISABLED || state == State.FALLBACK) return false;
        if (!signalValid || !Float.isFinite(frameBudgetSignalMs)
                || frameBudgetSignalMs <= 0.0f) {
            return false;
        }
        validSamples++;
        if (state == State.OBSERVE) {
            if (validSamples < OBSERVE_SAMPLES) return false;
            transition(State.ACTIVE, "enough_valid_frame_samples");
        }
        if (state == State.COOLDOWN) {
            if (nowNs < cooldownUntilNs) return false;
            transition(State.ACTIVE, "cooldown_complete");
        }

        boolean severe = frameBudgetSignalMs > budgetMs * 1.50f
            || thermalStatus >= 4;
        boolean pressure = frameBudgetSignalMs > budgetMs * 1.10f;
        // A cheap highly-reused frame does not prove that current shading can afford a higher
        // spatial tier. Camera / reactive dirtiness makes reuseSafe=false, so recovery is then
        // based on the honest current-frame cost. Unknown ratio also fails closed.
        boolean currentCostObserved = !reuseSafe
            || (Float.isFinite(currentRatio) && currentRatio >= 80.0f);
        boolean recovered = frameBudgetSignalMs < budgetMs * 0.75f
            && thermalStatus < 3 && currentCostObserved;
        severePressureSamples = severe ? severePressureSamples + 1 : 0;
        pressureSamples = pressure ? pressureSamples + 1 : 0;
        recoverySamples = recovered ? recoverySamples + 1 : 0;

        float next = targetScale;
        String reason = "none";
        if (severePressureSamples >= SEVERE_PRESSURE_SAMPLES) {
            next = stepDown(targetScale);
            reason = thermalStatus >= 4
                ? "sustained_thermal_pressure" : "sustained_severe_gpu_pressure";
        } else if (pressureSamples >= PRESSURE_SAMPLES) {
            next = stepDown(targetScale);
            reason = "sustained_gpu_pressure";
        } else if (recoverySamples >= RECOVERY_SAMPLES) {
            next = stepUp(targetScale);
            reason = "sustained_budget_margin";
        }
        if (Float.floatToIntBits(next) == Float.floatToIntBits(targetScale)) {
            return false;
        }
        targetScale = next;
        pressureSamples = severePressureSamples = recoverySamples = 0;
        cooldownUntilNs = Math.max(0L, nowNs) + COOLDOWN_NS;
        transition(State.COOLDOWN, reason + "_scale_" + targetScale);
        return true;
    }

    public synchronized State state() { return state; }
    public synchronized float targetScale() { return targetScale; }
    public synchronized float budgetMs() { return budgetMs; }
    public synchronized long transitionCount() { return transitionCount; }
    public synchronized String lastTransitionReason() { return lastTransitionReason; }

    public synchronized void setBudgetMs(float value) {
        if (Float.isFinite(value) && value >= 16.7f && value <= 40.0f) {
            budgetMs = value;
        }
    }

    private static float stepDown(float scale) {
        if (scale > BALANCED_SCALE + 0.001f) return BALANCED_SCALE;
        return PERFORMANCE_SCALE;
    }

    private static float stepUp(float scale) {
        if (scale < BALANCED_SCALE - 0.001f) return BALANCED_SCALE;
        return QUALITY_SCALE;
    }

    private static float supportedScale(float scale) {
        if (Math.abs(scale - PERFORMANCE_SCALE) <= 0.001f) return PERFORMANCE_SCALE;
        if (Math.abs(scale - BALANCED_SCALE) <= 0.001f) return BALANCED_SCALE;
        return QUALITY_SCALE;
    }

    private void transition(State next, String reason) {
        if (state != next || !safe(reason).equals(lastTransitionReason)) transitionCount++;
        state = next;
        lastTransitionReason = safe(reason);
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unspecified" : value.trim();
    }
}
