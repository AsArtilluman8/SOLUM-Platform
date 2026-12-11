package com.solum.engine.runtime;

import org.json.JSONObject;

/** Mechanical A/B/A self-test: exercises the experiment contract without changing rendering. */
public final class SolumDeviceTwinNoopExperiment implements SolumDeviceTwinExperiment {
    private boolean prepared;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        prepared = context != null && context.getCore().isInitialized();
    }

    @Override public boolean isEffective() { return prepared; }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("owner", "SolumDeviceTwinNoopExperiment");
        out.put("requested", true);
        out.put("actual", prepared);
        out.put("effective", prepared);
        out.put("fallback", !prepared);
        out.put("fallbackReason", prepared ? "NONE" : "CORE_NOT_INITIALIZED");
        out.put("actionTaken", prepared ? "NO_RENDER_CHANGE" : "SOURCE_FAIL_CLOSED");
        return out;
    }
}
