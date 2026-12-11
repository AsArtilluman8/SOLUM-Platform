package com.solum.engine.runtime.tessera;

/**
 * Single production policy owner for Tessera V1. Rendering remains in the proven V1/V2 adapters;
 * this class owns mode, adaptive scale, fallback, benchmark suspension and bounded runtime truth.
 */
public final class TesseraRuntimeController {
    public interface Host {
        ApplyResult apply(float spatialScale, String reason);
        boolean restoreBaseline(String reason);
    }

    public static final class ApplyResult {
        public final boolean success;
        public final boolean spatialActive;
        public final boolean reuseActive;
        public final float actualScale;
        public final String reason;

        public ApplyResult(
                boolean success,
                boolean spatialActive,
                boolean reuseActive,
                float actualScale,
                String reason) {
            this.success = success;
            this.spatialActive = spatialActive;
            this.reuseActive = reuseActive;
            this.actualScale = actualScale;
            this.reason = safe(reason);
        }
    }

    public static final class Snapshot {
        public final TesseraMode mode;
        public final boolean enabled;
        public final boolean spatialEnabled;
        public final float spatialScale;
        public final boolean reuseEnabled;
        public final boolean reuseSafe;
        public final float reuseRatio;
        public final float currentRatio;
        public final long consideredFrames;
        public final long reusedFrames;
        public final long currentFrames;
        public final String lastReuseDecision;
        public final String lastInvalidationReason;
        public final TesseraGovernor.State governorState;
        public final float governorTargetScale;
        public final String governorLastTransitionReason;
        public final boolean fallbackActive;
        public final String fallbackReason;
        public final boolean externalTestOverride;
        public final String frameBudgetSignalSource;

        Snapshot(
                TesseraMode mode,
                boolean enabled,
                boolean spatialEnabled,
                float spatialScale,
                boolean reuseEnabled,
                boolean reuseSafe,
                long consideredFrames,
                long reusedFrames,
                long currentFrames,
                String lastReuseDecision,
                String lastInvalidationReason,
                TesseraGovernor.State governorState,
                float governorTargetScale,
                String governorLastTransitionReason,
                boolean fallbackActive,
                String fallbackReason,
                boolean externalTestOverride,
                String frameBudgetSignalSource) {
            this.mode = mode;
            this.enabled = enabled;
            this.spatialEnabled = spatialEnabled;
            this.spatialScale = spatialScale;
            this.reuseEnabled = reuseEnabled;
            this.reuseSafe = reuseSafe;
            this.consideredFrames = consideredFrames;
            this.reusedFrames = reusedFrames;
            this.currentFrames = currentFrames;
            long total = reusedFrames + currentFrames;
            this.reuseRatio = total > 0L ? reusedFrames * 100.0f / total : -1.0f;
            this.currentRatio = total > 0L ? currentFrames * 100.0f / total : -1.0f;
            this.lastReuseDecision = safe(lastReuseDecision);
            this.lastInvalidationReason = safe(lastInvalidationReason);
            this.governorState = governorState;
            this.governorTargetScale = governorTargetScale;
            this.governorLastTransitionReason = safe(governorLastTransitionReason);
            this.fallbackActive = fallbackActive;
            this.fallbackReason = safe(fallbackReason);
            this.externalTestOverride = externalTestOverride;
            this.frameBudgetSignalSource = safe(frameBudgetSignalSource);
        }
    }

    private final Host host;
    private final TesseraGovernor governor = new TesseraGovernor();
    private TesseraMode mode = TesseraMode.QUALITY;
    private boolean started;
    private boolean externalTestOverride;
    private boolean spatialEnabled;
    private boolean reuseEnabled;
    private boolean reuseSafe;
    private float actualScale = TesseraGovernor.QUALITY_SCALE;
    private boolean fallbackActive;
    private String fallbackReason = "none";
    private String pendingApplyReason = "startup";
    private long consideredFrames;
    private long reusedFrames;
    private long currentFrames;
    private String lastReuseDecision = "not_observed";
    private String lastInvalidationReason = "not_observed";
    private String frameBudgetSignalSource = "unavailable";

    public TesseraRuntimeController(Host host) {
        if (host == null) throw new IllegalArgumentException("tessera_host_missing");
        this.host = host;
    }

    public synchronized boolean start(TesseraMode requested, long nowNs) {
        started = true;
        mode = requested == null ? TesseraMode.QUALITY : requested;
        return applyMode(nowNs, "runtime_start");
    }

    public synchronized boolean setMode(TesseraMode requested, long nowNs, String reason) {
        started = true;
        mode = requested == null ? TesseraMode.OFF : requested;
        consideredFrames = reusedFrames = currentFrames = 0L;
        lastReuseDecision = "mode_changed";
        lastInvalidationReason = "configuration_changed";
        return applyMode(nowNs, "mode_" + safe(reason));
    }

    public synchronized void requestReapply(String reason) {
        if (!started || externalTestOverride || mode == TesseraMode.OFF) return;
        pendingApplyReason = safe(reason);
    }

    public synchronized boolean beginExternalTest(String reason) {
        if (externalTestOverride) return true;
        externalTestOverride = true;
        spatialEnabled = reuseEnabled = reuseSafe = false;
        boolean restored = host.restoreBaseline("tessera_test_override_" + safe(reason));
        if (!restored) {
            fallbackActive = true;
            fallbackReason = "test_override_baseline_restore_failed";
            governor.fallback(fallbackReason);
        }
        return restored;
    }

    public synchronized boolean endExternalTest(long nowNs, String reason) {
        if (!externalTestOverride) return true;
        externalTestOverride = false;
        return applyMode(nowNs, "test_override_end_" + safe(reason));
    }

    /** Runs after a presented/rejected frame; it never changes scale without sustained evidence. */
    public synchronized void onFrame(
            long nowNs,
            float frameBudgetSignalMs,
            boolean signalValid,
            String signalSource,
            int thermalStatus) {
        if (signalValid) frameBudgetSignalSource = safe(signalSource);
        if (!started || externalTestOverride || mode == TesseraMode.OFF) return;
        if (!"none".equals(pendingApplyReason)) {
            String reason = pendingApplyReason;
            pendingApplyReason = "none";
            applyMode(nowNs, "reapply_" + reason);
            return;
        }
        if (mode != TesseraMode.ADAPTIVE || fallbackActive) return;
        float currentRatio = snapshot().currentRatio;
        if (governor.update(nowNs, frameBudgetSignalMs, signalValid, thermalStatus,
                reuseSafe, currentRatio)) {
            applyEnabled(governor.targetScale(), "governor_scale_transition");
        }
    }

    /** Java validation truth. Native exact reuse/current counters are synchronized separately. */
    public synchronized void recordReuseDecision(boolean safeToReuse, String reason) {
        if (!started || externalTestOverride || mode == TesseraMode.OFF) return;
        reuseSafe = safeToReuse;
        lastReuseDecision = safeToReuse ? "reuse_safe" : "current_frame";
        if (!safeToReuse) lastInvalidationReason = safe(reason);
    }

    public synchronized void updateNativeReuseCounters(
            long considered,
            long reused,
            long current,
            String nativeDecision) {
        if (considered < 0L || reused < 0L || current < 0L) return;
        consideredFrames = considered;
        reusedFrames = reused;
        currentFrames = current;
        if (nativeDecision != null && !nativeDecision.trim().isEmpty()) {
            lastReuseDecision = nativeDecision.trim();
        }
    }

    public synchronized Snapshot snapshot() {
        return new Snapshot(
            mode, started && mode.enabled && !externalTestOverride,
            spatialEnabled, actualScale, reuseEnabled, reuseSafe,
            consideredFrames, reusedFrames, currentFrames,
            lastReuseDecision, lastInvalidationReason,
            governor.state(), governor.targetScale(), governor.lastTransitionReason(),
            fallbackActive, fallbackReason, externalTestOverride,
            frameBudgetSignalSource);
    }

    public synchronized TesseraMode mode() { return mode; }
    public synchronized boolean ownsRuntimeFeatures() {
        return started && mode.enabled && !externalTestOverride && !fallbackActive;
    }

    public synchronized void release() {
        externalTestOverride = false;
        host.restoreBaseline("tessera_release");
        spatialEnabled = reuseEnabled = reuseSafe = false;
        started = false;
        governor.disable("release");
    }

    private boolean applyMode(long nowNs, String reason) {
        pendingApplyReason = "none";
        fallbackActive = false;
        fallbackReason = "none";
        if (externalTestOverride) return true;
        if (mode == TesseraMode.OFF) {
            governor.disable("mode_off");
            boolean restored = host.restoreBaseline("tessera_off_" + safe(reason));
            spatialEnabled = reuseEnabled = reuseSafe = false;
            actualScale = 1.0f;
            if (!restored) {
                fallbackActive = true;
                fallbackReason = "off_baseline_restore_failed";
            }
            return restored;
        }
        float scale = mode.initialSpatialScale;
        if (mode == TesseraMode.ADAPTIVE) {
            governor.start(scale, nowNs);
            scale = governor.targetScale();
        } else {
            governor.disable("fixed_" + mode.name().toLowerCase());
        }
        return applyEnabled(scale, reason);
    }

    private boolean applyEnabled(float scale, String reason) {
        ApplyResult result;
        try {
            result = host.apply(scale, "tessera_" + safe(reason));
        } catch (Throwable error) {
            result = new ApplyResult(false, false, false, 1.0f,
                "host_exception_" + error.getClass().getSimpleName());
        }
        boolean active = result != null && result.success
            && result.spatialActive && result.reuseActive;
        if (!active) {
            host.restoreBaseline("tessera_fail_closed");
            spatialEnabled = reuseEnabled = reuseSafe = false;
            actualScale = 1.0f;
            fallbackActive = true;
            fallbackReason = result == null ? "null_apply_result" : result.reason;
            governor.fallback(fallbackReason);
            return false;
        }
        spatialEnabled = true;
        reuseEnabled = true;
        reuseSafe = false;
        actualScale = result.actualScale;
        fallbackActive = false;
        fallbackReason = "none";
        return true;
    }

    private static String safe(String value) {
        return value == null || value.trim().isEmpty() ? "unspecified" : value.trim();
    }
}
