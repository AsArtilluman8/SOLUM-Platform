package com.solum.engine.runtime.renderexperiments;

/** Immutable observable state for one independently reversible optimization module. */
public final class RenderOptimizationState {
    public enum Lifecycle {
        DISABLED,
        OBSERVE,
        ACTIVE,
        COOLDOWN,
        FALLBACK,
        FAULTED
    }

    public final RenderOptimizationFeature feature;
    public final Lifecycle lifecycle;
    public final boolean requested;
    public final boolean outputChanged;
    public final String reason;
    public final String baselinePath;
    public final long revision;

    RenderOptimizationState(
            RenderOptimizationFeature feature,
            Lifecycle lifecycle,
            boolean requested,
            boolean outputChanged,
            String reason,
            long revision) {
        this.feature = feature;
        this.lifecycle = lifecycle;
        this.requested = requested;
        this.outputChanged = outputChanged;
        this.reason = safe(reason);
        this.baselinePath = feature.baselinePath;
        this.revision = revision;
    }

    public boolean isActive() {
        return lifecycle == Lifecycle.ACTIVE && outputChanged;
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty()
            ? "unspecified" : value.trim();
    }
}
