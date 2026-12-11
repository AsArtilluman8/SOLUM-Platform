package com.solum.engine.runtime;

import org.json.JSONObject;

/**
 * Narrow hot-overlay hook for a bounded Device Twin experiment.
 *
 * <p>The experiment calls the real shared runtime owners exposed by {@link
 * SolumDeviceTwinExperimentContext}; it must not copy Field, Sensus, Tessera or renderer policy
 * into the harness. A fresh process owns each SOURCE / candidate stage, so candidate teardown can
 * never become the only SOURCE restoration mechanism.</p>
 */
public interface SolumDeviceTwinExperiment {
    enum Phase {
        RESOURCE_LOAD,
        WARMUP,
        MEASURED,
        READBACK
    }

    /** Applies the declared candidate after SOURCE_CLEAN is fully initialized. */
    void prepare(SolumDeviceTwinExperimentContext context) throws Exception;

    default void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex)
            throws Exception { }

    default void afterFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex,
            SolumSceneRuntimeCore.FrameResult result) throws Exception { }

    /** True only when the real candidate owner confirms the requested state is effective. */
    boolean isEffective();

    /** Bounded requested/actual/effective/fallback truth exported with the GPU capture. */
    JSONObject readback() throws Exception;

    /** Best-effort resource release; SOURCE restoration is independently proven by A1. */
    default void release(SolumDeviceTwinExperimentContext context) throws Exception { }
}
