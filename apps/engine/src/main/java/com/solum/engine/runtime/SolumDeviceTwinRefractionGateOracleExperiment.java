package com.solum.engine.runtime;

import org.json.JSONObject;

/** Diagnostic-only cost/parity oracle for the global screen-space-refraction feature flag. */
public final class SolumDeviceTwinRefractionGateOracleExperiment
        implements SolumDeviceTwinExperiment {
    private SolumDeviceTwinExperimentContext context;
    private boolean requested;
    private boolean original;
    private boolean actual;

    @Override public void prepare(SolumDeviceTwinExperimentContext nextContext) {
        requested = true;
        context = nextContext;
        try {
            original = readScreenSpaceRefraction();
            context.getViewer().getView().setScreenSpaceRefractionEnabled(false);
            actual = !readScreenSpaceRefraction();
        } catch (Throwable error) {
            actual = false;
        }
    }

    @Override public boolean isEffective() { return actual; }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.r30_refraction_gate_oracle/v1");
        out.put("diagnosticOnly", true);
        out.put("productionCandidate", false);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", actual);
        out.put("healthy", actual);
        out.put("fallback", !actual);
        out.put("fallbackReason", actual ? "NONE" : "REFRACTION_FLAG_READBACK_TRUE");
        out.put("duplicateExecution", 0);
        out.put("originalScreenSpaceRefraction", original);
        out.put("currentScreenSpaceRefraction", context == null
            || readScreenSpaceRefraction());
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext ignored) {
        if (context != null) {
            context.getViewer().getView().setScreenSpaceRefractionEnabled(original);
        }
    }

    private boolean readScreenSpaceRefraction() throws Exception {
        java.lang.reflect.Method method = context.getViewer().getView().getClass()
            .getDeclaredMethod("isScreenSpaceRefractionEnabled");
        method.setAccessible(true);
        Object value = method.invoke(context.getViewer().getView());
        if (!(value instanceof Boolean)) {
            throw new IllegalStateException("refraction_readback_not_boolean");
        }
        return (Boolean) value;
    }
}
