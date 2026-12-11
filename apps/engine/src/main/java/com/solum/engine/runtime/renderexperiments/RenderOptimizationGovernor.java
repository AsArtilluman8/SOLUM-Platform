package com.solum.engine.runtime.renderexperiments;

/**
 * Safety/governance state machine. It controls modules but does not contain renderer algorithms.
 */
public final class RenderOptimizationGovernor {
    public enum State {
        DISABLED,
        OBSERVE,
        ACTIVE,
        COOLDOWN,
        FALLBACK,
        FAULTED
    }

    private final RenderOptimizationController controller;
    private State state = State.DISABLED;
    private String reason = "not_started";
    private long transitionCount;
    private long cooldownUntilNs;

    public RenderOptimizationGovernor(RenderOptimizationController controller) {
        if (controller == null) {
            throw new IllegalArgumentException("optimization_controller_missing");
        }
        this.controller = controller;
    }

    public synchronized void observe() {
        transition(State.OBSERVE, "observe_output_neutral");
        controller.setMode(RenderOptimizationMode.OBSERVE_ONLY);
    }

    public synchronized boolean activate(RenderOptimizationMode requested) {
        if (requested == null || requested.isOutputNeutralByContract()) {
            fallback("invalid_active_mode");
            return false;
        }
        RenderOptimizationController.Snapshot snapshot = controller.setMode(requested);
        if (!snapshot.outputChanged) {
            // The controller already fail-closed every requested module to its exact baseline.
            // Keep the requested mode and per-feature FALLBACK evidence visible instead of
            // erasing it with a second full rollback.
            transition(State.FALLBACK,
                "no_supported_active_modules_" + snapshot.fallbackReason);
            return false;
        }
        transition(State.ACTIVE, "active_" + requested.name());
        return true;
    }

    /** Fast per-frame safety predicate. */
    public synchronized void evaluateFast(
            boolean resourcesReady,
            boolean fencesHealthy,
            boolean historyValid,
            boolean deadlineMet,
            float dynamicity) {
        if (state != State.ACTIVE) return;
        if (!resourcesReady || !fencesHealthy || !deadlineMet) {
            fallback("fast_safety_resources_fences_deadline");
            return;
        }
        if (!historyValid || !Float.isFinite(dynamicity) || dynamicity > 0.85f) {
            controller.cooldown(RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                "high_dynamicity_or_invalid_history");
            transition(State.COOLDOWN, "v1_dynamicity_bypass");
        }
    }

    /** Medium-loop guard, intended for 5–10 Hz. */
    public synchronized void evaluateMedium(
            float invalidationPercent,
            float savedCostMs,
            float overheadMs,
            boolean repeatedP95Regression) {
        if (state != State.ACTIVE && state != State.COOLDOWN) return;
        if (repeatedP95Regression || (Float.isFinite(savedCostMs)
                && Float.isFinite(overheadMs) && overheadMs >= savedCostMs)) {
            fallback("medium_p95_or_overhead_regression");
            return;
        }
        if (Float.isFinite(invalidationPercent) && invalidationPercent > 80.0f) {
            controller.cooldown(RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                "high_invalidation_rate");
            transition(State.COOLDOWN, "v1_high_invalidation");
        }
    }

    /** Slow-loop guard, intended for 0.1–1 Hz. */
    public synchronized void evaluateSlow(
            boolean memoryCritical,
            int thermalStatus,
            boolean capabilityInvariantHealthy) {
        if (state != State.ACTIVE && state != State.COOLDOWN) return;
        if (!capabilityInvariantHealthy) {
            controller.rollbackToBaseline("capability_invariant_failed");
            transition(State.FAULTED, "capability_invariant_failed");
            return;
        }
        evaluateSlowResourcePressure(memoryCritical, thermalStatus);
    }

    /** Exact slow signal that does not claim capability validation was sampled. */
    public synchronized void evaluateSlowResourcePressure(
            boolean memoryCritical,
            int thermalStatus) {
        if (state != State.ACTIVE && state != State.COOLDOWN) return;
        if (memoryCritical || thermalStatus >= 4) {
            fallback(memoryCritical ? "memory_critical" : "thermal_critical");
        }
    }

    public synchronized void cooldownUntil(long deadlineNs, String why) {
        cooldownUntilNs = Math.max(0L, deadlineNs);
        controller.rollbackToBaseline("cooldown_" + safe(why));
        transition(State.COOLDOWN, "cooldown_" + safe(why));
    }

    public synchronized boolean resumeAfterCooldown(
            long nowNs,
            RenderOptimizationMode requested) {
        if (state != State.COOLDOWN || nowNs < cooldownUntilNs) return false;
        return activate(requested);
    }

    public synchronized void disable(String why) {
        controller.rollbackToBaseline("governor_disabled_" + safe(why));
        transition(State.DISABLED, "disabled_" + safe(why));
    }

    public synchronized State getState() { return state; }
    public synchronized String getReason() { return reason; }
    public synchronized long getTransitionCount() { return transitionCount; }

    private void fallback(String why) {
        controller.rollbackToBaseline(why);
        transition(State.FALLBACK, why);
    }

    private void transition(State next, String why) {
        state = next;
        reason = safe(why);
        transitionCount++;
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty()
            ? "unspecified" : value.trim();
    }
}
