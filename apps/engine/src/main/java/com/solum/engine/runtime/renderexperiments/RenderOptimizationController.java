package com.solum.engine.runtime.renderexperiments;

import java.util.Collections;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.Map;

/**
 * Session-only owner for V123 modes, feature activation and full baseline rollback.
 *
 * <p>The controller contains no rendering algorithm. A feature can affect output only through a
 * registered adapter that owns an exact deactivate/release path. Missing or unsupported adapters
 * fail closed to the documented baseline route.</p>
 */
public final class RenderOptimizationController {
    public interface FeatureAdapter {
        /** Capability/API/artifact check. It must not mutate renderer state. */
        boolean isSupported();

        /** Exact fail-closed reason surfaced when the current runtime cannot activate the module. */
        default String unsupportedReason() {
            return "capability_unsupported_baseline_retained";
        }

        /** Activates one bounded candidate and reports whether output actually changed. */
        Activation activate(RenderOptimizationMode mode);

        /** Restores the exact baseline route captured by this adapter. */
        boolean deactivate(String reason);

        /** Releases only resources owned by this feature. */
        void release();
    }

    public static final class Activation {
        public final boolean success;
        public final boolean outputChanged;
        public final String reason;

        private Activation(boolean success, boolean outputChanged, String reason) {
            this.success = success;
            this.outputChanged = outputChanged;
            this.reason = safe(reason);
        }

        public static Activation active(String reason) {
            return new Activation(true, true, reason);
        }

        public static Activation observe(String reason) {
            return new Activation(true, false, reason);
        }

        public static Activation failed(String reason) {
            return new Activation(false, false, reason);
        }
    }

    public static final class Snapshot {
        public final RenderOptimizationMode mode;
        public final Map<RenderOptimizationFeature, RenderOptimizationState> features;
        public final boolean outputChanged;
        public final boolean baselineRestored;
        public final String fallbackReason;
        public final long revision;

        Snapshot(
                RenderOptimizationMode mode,
                Map<RenderOptimizationFeature, RenderOptimizationState> features,
                boolean outputChanged,
                boolean baselineRestored,
                String fallbackReason,
                long revision) {
            this.mode = mode;
            this.features = Collections.unmodifiableMap(features);
            this.outputChanged = outputChanged;
            this.baselineRestored = baselineRestored;
            this.fallbackReason = fallbackReason;
            this.revision = revision;
        }
    }

    private final EnumMap<RenderOptimizationFeature, FeatureAdapter> adapters =
        new EnumMap<>(RenderOptimizationFeature.class);
    private final EnumMap<RenderOptimizationFeature, RenderOptimizationState> states =
        new EnumMap<>(RenderOptimizationFeature.class);
    private final EnumMap<RenderOptimizationFeature, Boolean> manualOverrides =
        new EnumMap<>(RenderOptimizationFeature.class);
    private RenderOptimizationMode mode = RenderOptimizationMode.BASELINE_CURRENT;
    private long revision;
    private String fallbackReason = "none";
    private boolean released;

    public RenderOptimizationController() {
        for (RenderOptimizationFeature feature : RenderOptimizationFeature.values()) {
            states.put(feature, state(feature,
                RenderOptimizationState.Lifecycle.DISABLED,
                false, false, "baseline_current"));
        }
    }

    public synchronized void register(
            RenderOptimizationFeature feature,
            FeatureAdapter adapter) {
        requireOpen();
        if (feature == null || adapter == null) {
            throw new IllegalArgumentException("optimization_adapter_missing");
        }
        FeatureAdapter previous = adapters.put(feature, adapter);
        if (previous != null && previous != adapter) {
            try { previous.deactivate("adapter_replaced"); } catch (Throwable ignored) { }
            try { previous.release(); } catch (Throwable ignored) { }
        }
        applyMode(mode, "adapter_registered_" + feature.name());
    }

    public synchronized void unregister(RenderOptimizationFeature feature) {
        requireOpen();
        if (feature == null) return;
        FeatureAdapter adapter = adapters.remove(feature);
        boolean restored = true;
        if (adapter != null) {
            try { restored = adapter.deactivate("adapter_unregistered"); }
            catch (Throwable error) { restored = false; }
            try { adapter.release(); } catch (Throwable ignored) { }
        }
        revision++;
        states.put(feature, state(feature,
            restored ? RenderOptimizationState.Lifecycle.DISABLED
                : RenderOptimizationState.Lifecycle.FAULTED,
            false, false,
            restored ? "adapter_unregistered_baseline_restored"
                : "adapter_unregistered_restore_failed"));
        refreshFallbackReason();
    }

    public synchronized Snapshot setMode(RenderOptimizationMode requested) {
        requireOpen();
        return applyMode(requested == null
            ? RenderOptimizationMode.FULL_TRUTH_ROLLBACK : requested,
            "mode_requested");
    }

    public synchronized Snapshot cycleMode() {
        return setMode(mode.next());
    }

    /** Session-only manual override; null clears it. Baseline/rollback always wins. */
    public synchronized Snapshot setFeatureOverride(
            RenderOptimizationFeature feature,
            Boolean enabled) {
        requireOpen();
        if (feature == null) throw new IllegalArgumentException("optimization_feature_missing");
        if (enabled == null) manualOverrides.remove(feature);
        else manualOverrides.put(feature, enabled);
        return applyMode(mode, "manual_override_" + feature.name());
    }

    public synchronized Snapshot fault(
            RenderOptimizationFeature feature,
            String reason) {
        requireOpen();
        if (feature == null) throw new IllegalArgumentException("optimization_feature_missing");
        FeatureAdapter adapter = adapters.get(feature);
        boolean restored = deactivate(adapter, "fault_" + safe(reason));
        revision++;
        states.put(feature, state(feature,
            restored ? RenderOptimizationState.Lifecycle.FAULTED
                : RenderOptimizationState.Lifecycle.FAULTED,
            false, false,
            (restored ? "fault_baseline_restored_" : "fault_restore_failed_")
                + safe(reason)));
        manualOverrides.put(feature, false);
        refreshFallbackReason();
        return snapshot();
    }

    public synchronized Snapshot cooldown(
            RenderOptimizationFeature feature,
            String reason) {
        requireOpen();
        if (feature == null) throw new IllegalArgumentException("optimization_feature_missing");
        FeatureAdapter adapter = adapters.get(feature);
        boolean restored = deactivate(adapter, "cooldown_" + safe(reason));
        revision++;
        states.put(feature, state(feature,
            restored ? RenderOptimizationState.Lifecycle.COOLDOWN
                : RenderOptimizationState.Lifecycle.FAULTED,
            false, false,
            (restored ? "cooldown_" : "cooldown_restore_failed_") + safe(reason)));
        refreshFallbackReason();
        return snapshot();
    }

    public synchronized Snapshot rollbackToBaseline(String reason) {
        requireOpen();
        manualOverrides.clear();
        return applyMode(RenderOptimizationMode.FULL_TRUTH_ROLLBACK,
            "rollback_" + safe(reason));
    }

    public synchronized Snapshot snapshot() {
        boolean changed = false;
        boolean restored = true;
        EnumMap<RenderOptimizationFeature, RenderOptimizationState> copy =
            new EnumMap<>(RenderOptimizationFeature.class);
        for (RenderOptimizationFeature feature : RenderOptimizationFeature.values()) {
            RenderOptimizationState current = states.get(feature);
            copy.put(feature, current);
            changed |= current != null && current.outputChanged;
            restored &= current == null || !current.outputChanged;
            restored &= current == null
                || current.lifecycle != RenderOptimizationState.Lifecycle.FAULTED
                || current.reason.contains("baseline_restored");
        }
        return new Snapshot(mode, copy, changed, restored,
            fallbackReason, revision);
    }

    public synchronized void release() {
        if (released) return;
        applyMode(RenderOptimizationMode.FULL_TRUTH_ROLLBACK, "controller_release");
        for (FeatureAdapter adapter : adapters.values()) {
            try { adapter.release(); } catch (Throwable ignored) { }
        }
        adapters.clear();
        released = true;
    }

    private Snapshot applyMode(RenderOptimizationMode requested, String reason) {
        requireOpen();
        mode = requested;
        revision++;
        EnumSet<RenderOptimizationFeature> desired = desiredFeatures(requested);
        boolean forceBaseline = requested == RenderOptimizationMode.BASELINE_CURRENT
            || requested == RenderOptimizationMode.FULL_TRUTH_ROLLBACK;
        boolean observeOnly = requested == RenderOptimizationMode.OBSERVE_ONLY;

        for (RenderOptimizationFeature feature : RenderOptimizationFeature.values()) {
            FeatureAdapter adapter = adapters.get(feature);
            boolean wantsFeature = desired.contains(feature);
            Boolean manual = manualOverrides.get(feature);
            if (!forceBaseline && !observeOnly && manual != null) {
                wantsFeature = manual;
            }

            if (forceBaseline) {
                boolean restored = deactivate(adapter, reason);
                states.put(feature, state(feature,
                    restored ? RenderOptimizationState.Lifecycle.DISABLED
                        : RenderOptimizationState.Lifecycle.FAULTED,
                    false, false,
                    restored ? requested.name().toLowerCase()
                        : "rollback_restore_failed_" + requested.name().toLowerCase()));
                continue;
            }

            if (observeOnly) {
                boolean restored = deactivate(adapter, "observe_only_output_neutral");
                states.put(feature, state(feature,
                    restored ? RenderOptimizationState.Lifecycle.OBSERVE
                        : RenderOptimizationState.Lifecycle.FAULTED,
                    false, false,
                    restored ? "observe_only_output_identical"
                        : "observe_only_restore_failed"));
                continue;
            }

            if (!wantsFeature) {
                boolean restored = deactivate(adapter, "not_requested_by_mode");
                states.put(feature, state(feature,
                    restored ? RenderOptimizationState.Lifecycle.DISABLED
                        : RenderOptimizationState.Lifecycle.FAULTED,
                    false, false,
                    restored ? "not_requested_by_mode"
                        : "not_requested_restore_failed"));
                continue;
            }

            if (adapter == null) {
                states.put(feature, state(feature,
                    RenderOptimizationState.Lifecycle.FALLBACK,
                    true, false,
                    feature.requiresNarrowFilamentExtension
                        ? "narrow_filament_extension_not_registered"
                        : "app_module_not_registered"));
                continue;
            }
            boolean supported;
            String probeFailureReason = null;
            try { supported = adapter.isSupported(); }
            catch (Throwable error) {
                supported = false;
                probeFailureReason = "capability_probe_exception_"
                    + error.getClass().getSimpleName();
            }
            if (!supported) {
                String unsupportedReason;
                if (probeFailureReason != null) {
                    unsupportedReason = probeFailureReason;
                } else {
                    try { unsupportedReason = safe(adapter.unsupportedReason()); }
                    catch (Throwable error) {
                        unsupportedReason = "capability_unsupported_reason_unavailable";
                    }
                }
                // Snapshot the probe reason before rollback: an adapter may publish rollback
                // status from deactivate(), which must not erase the first failed capability.
                boolean restored = deactivate(adapter, "unsupported_capability");
                states.put(feature, state(feature,
                    restored ? RenderOptimizationState.Lifecycle.FALLBACK
                        : RenderOptimizationState.Lifecycle.FAULTED,
                    true, false, restored ? unsupportedReason
                        : unsupportedReason + "_baseline_restore_failed"));
                continue;
            }
            Activation activation;
            try { activation = adapter.activate(requested); }
            catch (Throwable error) {
                activation = Activation.failed(
                    "activation_exception_" + error.getClass().getSimpleName());
            }
            if (activation == null || !activation.success) {
                boolean restored = deactivate(adapter, "activation_failed");
                states.put(feature, state(feature,
                    restored ? RenderOptimizationState.Lifecycle.FALLBACK
                        : RenderOptimizationState.Lifecycle.FAULTED,
                    true, false,
                    (restored ? "activation_failed_baseline_retained_"
                        : "activation_failed_restore_failed_")
                        + (activation == null ? "null_result" : activation.reason)));
            } else {
                states.put(feature, state(feature,
                    activation.outputChanged
                        ? RenderOptimizationState.Lifecycle.ACTIVE
                        : RenderOptimizationState.Lifecycle.OBSERVE,
                    true, activation.outputChanged, activation.reason));
            }
        }
        refreshFallbackReason();
        return snapshot();
    }

    private void refreshFallbackReason() {
        fallbackReason = "none";
        for (RenderOptimizationFeature feature : RenderOptimizationFeature.values()) {
            RenderOptimizationState current = states.get(feature);
            if (current == null) continue;
            if (current.lifecycle == RenderOptimizationState.Lifecycle.FAULTED
                    || current.lifecycle == RenderOptimizationState.Lifecycle.FALLBACK) {
                fallbackReason = feature.name() + ":" + current.reason;
                return;
            }
        }
    }

    private RenderOptimizationState state(
            RenderOptimizationFeature feature,
            RenderOptimizationState.Lifecycle lifecycle,
            boolean requested,
            boolean changed,
            String reason) {
        return new RenderOptimizationState(
            feature, lifecycle, requested, changed, reason, revision);
    }

    private static boolean deactivate(FeatureAdapter adapter, String reason) {
        if (adapter == null) return true;
        try { return adapter.deactivate(reason); }
        catch (Throwable ignored) { return false; }
    }

    private static EnumSet<RenderOptimizationFeature> desiredFeatures(
            RenderOptimizationMode requested) {
        switch (requested) {
            case SINGLE_TAAU_ONLY:
                return EnumSet.of(RenderOptimizationFeature.SINGLE_TAAU);
            case V1_CACHE_ONLY:
                return EnumSet.of(RenderOptimizationFeature.V1_TEMPORAL_CACHE);
            case V2_RECON_ONLY:
                return EnumSet.of(RenderOptimizationFeature.V2_SPATIAL_RATE);
            case V3_SURFACE_ONLY:
                return EnumSet.of(RenderOptimizationFeature.V3_MATERIAL_RESPONSE);
            case V1_V2_RAW:
                return EnumSet.of(
                    RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                    RenderOptimizationFeature.V2_SPATIAL_RATE);
            case V1_V3_RAW:
                return EnumSet.of(
                    RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                    RenderOptimizationFeature.V3_MATERIAL_RESPONSE);
            case V2_V3_RAW:
                return EnumSet.of(
                    RenderOptimizationFeature.V2_SPATIAL_RATE,
                    RenderOptimizationFeature.V3_MATERIAL_RESPONSE);
            case V1_V2_V3_RAW:
                return EnumSet.of(
                    RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                    RenderOptimizationFeature.V2_SPATIAL_RATE,
                    RenderOptimizationFeature.V3_MATERIAL_RESPONSE);
            case HYBRID_BALANCED:
                return EnumSet.of(
                    RenderOptimizationFeature.VISIBILITY_PREPASS,
                    RenderOptimizationFeature.STRUCTURE_BYPASS,
                    RenderOptimizationFeature.V1_TEMPORAL_CACHE,
                    RenderOptimizationFeature.V2_SPATIAL_RATE,
                    RenderOptimizationFeature.V3_MATERIAL_RESPONSE,
                    RenderOptimizationFeature.VEGETATION_FRONT_TO_BACK,
                    RenderOptimizationFeature.CLOUD_MRT,
                    RenderOptimizationFeature.CLOUD_DIRTY_CADENCE);
            case HYBRID_STRETCH:
                // Unaccepted P3 stays independently attributable until device A/B approval.
                EnumSet<RenderOptimizationFeature> stretch =
                    EnumSet.allOf(RenderOptimizationFeature.class);
                stretch.remove(RenderOptimizationFeature.SINGLE_TAAU);
                return stretch;
            default:
                return EnumSet.noneOf(RenderOptimizationFeature.class);
        }
    }

    private void requireOpen() {
        if (released) throw new IllegalStateException("optimization_controller_released");
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty()
            ? "unspecified" : value.trim();
    }
}
