package com.solum.engine.runtime.testing;

/** Monotonic, allocation-free runner for prepared {@link SolumTestScenarioV1} data. */
public final class SolumTestScenarioRunnerV1 {
    public static final class State {
        public final boolean active;
        public final boolean complete;
        public final int stepIndex;
        public final SolumTestScenarioV1.Step step;
        public final float phaseProgress;

        State(boolean active, boolean complete, int stepIndex,
                SolumTestScenarioV1.Step step, float phaseProgress) {
            this.active = active;
            this.complete = complete;
            this.stepIndex = stepIndex;
            this.step = step;
            this.phaseProgress = phaseProgress;
        }
    }

    private SolumTestScenarioV1 scenario;
    private long startedNs;
    private boolean active;

    public void start(SolumTestScenarioV1 value, long nowNs) {
        if (value == null || value.steps.isEmpty()) {
            throw new IllegalArgumentException("test_scenario_missing");
        }
        scenario = value;
        startedNs = nowNs;
        active = true;
    }

    public State state(long nowNs) {
        if (!active || scenario == null) return new State(false, false, -1, null, 0.0f);
        long elapsedMs = Math.max(0L, (nowNs - startedNs) / 1_000_000L);
        long cursor = 0L;
        for (int index = 0; index < scenario.steps.size(); index++) {
            SolumTestScenarioV1.Step step = scenario.steps.get(index);
            long end = cursor + step.durationMs;
            if (elapsedMs < end) {
                float progress = (elapsedMs - cursor) / (float)step.durationMs;
                return new State(true, false, index, step,
                    Math.max(0.0f, Math.min(1.0f, progress)));
            }
            cursor = end;
        }
        active = false;
        return new State(false, true, scenario.steps.size(), null, 1.0f);
    }

    public void stop() { active = false; }
    public boolean isActive() { return active; }
    public SolumTestScenarioV1 scenario() { return scenario; }
}
