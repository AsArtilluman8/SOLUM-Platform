package com.solum.engine.runtime.tessera;

import java.util.Locale;

/** Data-only truth contract shared by the Cardinal lab scheduler and host tests. */
public final class TesseraCardinalLabContract {
    public static final int MAX_SETTLE_PRESENTED_FRAMES = 4;

    public enum Severity {
        REAL_FATAL,
        STAGE_NOT_MEASURED,
        PERFORMANCE_UNSTABLE,
        NOT_APPLICABLE,
        HARNESS_INTERNAL_ERROR,
        USER_CANCELLED
    }

    public static final class RuntimeState {
        public String representationRequested = "UNKNOWN";
        public String representationActual = "UNKNOWN";
        public boolean forceMidRequested;
        public boolean forceMidActual;
        public boolean externalTestRequested;
        public boolean externalTestActual;
        public boolean v1Requested;
        public boolean v1Actual;
        public boolean v2Requested;
        public boolean v2Actual;
        public float renderScaleRequested = Float.NaN;
        public float renderScaleActual = Float.NaN;
        public boolean dynamicOptionsPresent;
        public boolean rendererReady;
        public boolean premiumGrassRendererReady;
        public boolean maskAwareCoverageRequested;
        public boolean maskAwareCoverageActual;
        public boolean dreamRequested;
        public boolean dreamActual;
        public boolean selectorFrozenRequested;
        public boolean selectorFrozenActual;
        public String renderOptimizationModeRequested = "UNKNOWN";
        public String renderOptimizationModeActual = "UNKNOWN";

        public String toJson() {
            return "{\"representationRequested\":" + quote(representationRequested)
                + ",\"representationActual\":" + quote(representationActual)
                + ",\"forceMidRequested\":" + forceMidRequested
                + ",\"forceMidActual\":" + forceMidActual
                + ",\"externalTestRequested\":" + externalTestRequested
                + ",\"externalTestActual\":" + externalTestActual
                + ",\"v1Requested\":" + v1Requested
                + ",\"v1Actual\":" + v1Actual
                + ",\"v2Requested\":" + v2Requested
                + ",\"v2Actual\":" + v2Actual
                + ",\"renderScaleRequested\":" + finite(renderScaleRequested)
                + ",\"renderScaleActual\":" + finite(renderScaleActual)
                + ",\"dynamicOptionsPresent\":" + dynamicOptionsPresent
                + ",\"rendererReady\":" + rendererReady
                + ",\"premiumGrassRendererReady\":" + premiumGrassRendererReady
                + ",\"maskAwareCoverageRequested\":" + maskAwareCoverageRequested
                + ",\"maskAwareCoverageActual\":" + maskAwareCoverageActual
                + ",\"dreamRequested\":" + dreamRequested
                + ",\"dreamActual\":" + dreamActual
                + ",\"selectorFrozenRequested\":" + selectorFrozenRequested
                + ",\"selectorFrozenActual\":" + selectorFrozenActual
                + ",\"renderOptimizationModeRequested\":"
                    + quote(renderOptimizationModeRequested)
                + ",\"renderOptimizationModeActual\":"
                    + quote(renderOptimizationModeActual) + "}";
        }
    }

    public static final class StepApplyResult {
        public final boolean success;
        public final Severity severity;
        public final String predicateId;
        public final String stageId;
        public final RuntimeState requestedState;
        public final RuntimeState actualState;
        public final boolean transientObservation;
        public final boolean retryable;
        public final String detail;
        public final int settleAttempt;
        public final int presentedFramesObserved;

        private StepApplyResult(boolean success, Severity severity, String predicateId,
                String stageId, RuntimeState requestedState, RuntimeState actualState,
                boolean transientObservation, boolean retryable, String detail,
                int settleAttempt, int presentedFramesObserved) {
            this.success = success;
            this.severity = severity;
            this.predicateId = safe(predicateId);
            this.stageId = safe(stageId);
            this.requestedState = requestedState == null ? new RuntimeState() : requestedState;
            this.actualState = actualState == null ? new RuntimeState() : actualState;
            this.transientObservation = transientObservation;
            this.retryable = retryable;
            this.detail = safe(detail);
            this.settleAttempt = Math.max(0, settleAttempt);
            this.presentedFramesObserved = Math.max(0, presentedFramesObserved);
        }

        public static StepApplyResult pass(String stageId, RuntimeState requested,
                RuntimeState actual, int attempt, int frames) {
            return new StepApplyResult(true, null,
                "PASS", stageId, requested, actual, false, false,
                "required_state_observed", attempt, frames);
        }

        public static StepApplyResult failure(Severity severity, String predicateId,
                String stageId, RuntimeState requested, RuntimeState actual,
                boolean transientObservation, boolean retryable, String detail) {
            return new StepApplyResult(false, severity, predicateId, stageId,
                requested, actual, transientObservation, retryable, detail, 0, 0);
        }

        public StepApplyResult observed(RuntimeState actual, int attempt, int frames) {
            return new StepApplyResult(success, severity, predicateId, stageId,
                requestedState, actual, transientObservation, retryable, detail,
                attempt, frames);
        }

        public StepApplyResult persistent(String extraDetail, int attempt, int frames) {
            return new StepApplyResult(false, Severity.REAL_FATAL, predicateId, stageId,
                requestedState, actualState, false, false,
                detail + ";settle_expired=" + safe(extraDetail), attempt, frames);
        }

        public String toJson() {
            return "{\"success\":" + success
                + ",\"severity\":" + (severity == null
                    ? "null" : quote(severity.name()))
                + ",\"predicateId\":" + quote(predicateId)
                + ",\"stageId\":" + quote(stageId)
                + ",\"requestedState\":" + requestedState.toJson()
                + ",\"actualState\":" + actualState.toJson()
                + ",\"transient\":" + transientObservation
                + ",\"retryable\":" + retryable
                + ",\"detail\":" + quote(detail)
                + ",\"settleAttempt\":" + settleAttempt
                + ",\"presentedFramesObserved\":" + presentedFramesObserved
                + ",\"settlePresentedFrameBudget\":"
                    + MAX_SETTLE_PRESENTED_FRAMES + "}";
        }
    }

    /** One authoritative mapping. Callers may not reinterpret these categories. */
    public static Severity classify(String code) {
        String value = safe(code).toUpperCase(Locale.US);
        if ("PASS".equals(value)) return Severity.HARNESS_INTERNAL_ERROR;
        if (value.startsWith("USER_CANCEL")) return Severity.USER_CANCELLED;
        if (value.startsWith("NOT_APPLICABLE")) return Severity.NOT_APPLICABLE;
        if (value.startsWith("NOT_MEASURED")
                || value.startsWith("STAGE_NOT_MEASURED")) {
            return Severity.STAGE_NOT_MEASURED;
        }
        if (value.startsWith("PERFORMANCE_UNSTABLE")) {
            return Severity.PERFORMANCE_UNSTABLE;
        }
        if (value.startsWith("CARDINAL_FALLBACK_CONTAMINATED")
                || value.startsWith("DREAM_RUNTIME_PROOF_FAIL")) {
            return Severity.PERFORMANCE_UNSTABLE;
        }
        if (value.startsWith("HARNESS_INTERNAL")) {
            return Severity.HARNESS_INTERNAL_ERROR;
        }
        return Severity.REAL_FATAL;
    }

    public static boolean terminatesMatrix(Severity severity) {
        return severity == Severity.REAL_FATAL;
    }

    public static boolean continuesMatrix(Severity severity) {
        return !terminatesMatrix(severity) && severity != Severity.USER_CANCELLED;
    }

    private static String finite(float value) {
        return Float.isFinite(value) ? Float.toString(value) : "null";
    }

    private static String quote(String value) {
        String clean = safe(value).replace("\\", "\\\\")
            .replace("\"", "\\\"").replace("\n", "\\n")
            .replace("\r", "\\r");
        return "\"" + clean + "\"";
    }

    private static String safe(String value) {
        return value == null ? "" : value.trim();
    }

    private TesseraCardinalLabContract() { }
}
