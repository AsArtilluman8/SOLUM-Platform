package com.solum.engine.vfx;

/** Requested-versus-actual result returned by a SOLUM-owned VFX backend. */
public final class SolumVfxDispatchResult {
    public final String status;
    public final boolean simulationActive;
    public final int sourceAttemptedParticles;
    public final int acceptedParticles;
    public final int spawnedParticles;
    public final int aliveParticles;
    public final int visibleParticles;
    public final int culledParticles;
    public final int droppedParticles;
    public final long uploadBytes;
    public final int drawCalls;
    public final long backendCpuNanos;
    /** Independent backend feedback; absent means no actual collision was executed this dispatch. */
    public final SolumVfxImpactOutcome impactOutcome;

    public SolumVfxDispatchResult(
            String status,
            int acceptedParticles,
            int spawnedParticles,
            int aliveParticles,
            int visibleParticles,
            int culledParticles,
            int droppedParticles,
            long uploadBytes,
            int drawCalls,
            long backendCpuNanos,
            boolean simulationActive) {
        this(
            status,
            acceptedParticles,
            acceptedParticles,
            spawnedParticles,
            aliveParticles,
            visibleParticles,
            culledParticles,
            droppedParticles,
            uploadBytes,
            drawCalls,
            backendCpuNanos,
            simulationActive,
            SolumVfxImpactOutcome.NONE);
    }

    public SolumVfxDispatchResult(
            String status,
            int sourceAttemptedParticles,
            int acceptedParticles,
            int spawnedParticles,
            int aliveParticles,
            int visibleParticles,
            int culledParticles,
            int droppedParticles,
            long uploadBytes,
            int drawCalls,
            long backendCpuNanos,
            boolean simulationActive) {
        this(status, sourceAttemptedParticles, acceptedParticles, spawnedParticles,
            aliveParticles, visibleParticles, culledParticles, droppedParticles,
            uploadBytes, drawCalls, backendCpuNanos, simulationActive,
            SolumVfxImpactOutcome.NONE);
    }

    public SolumVfxDispatchResult(
            String status,
            int sourceAttemptedParticles,
            int acceptedParticles,
            int spawnedParticles,
            int aliveParticles,
            int visibleParticles,
            int culledParticles,
            int droppedParticles,
            long uploadBytes,
            int drawCalls,
            long backendCpuNanos,
            boolean simulationActive,
            SolumVfxImpactOutcome impactOutcome) {
        this.status = status == null || status.trim().isEmpty()
            ? "UNKNOWN" : status.trim();
        this.simulationActive = simulationActive;
        this.sourceAttemptedParticles = nonNegative(sourceAttemptedParticles);
        this.acceptedParticles = nonNegative(acceptedParticles);
        this.spawnedParticles = nonNegative(spawnedParticles);
        this.aliveParticles = nonNegative(aliveParticles);
        this.visibleParticles = nonNegative(visibleParticles);
        this.culledParticles = nonNegative(culledParticles);
        this.droppedParticles = nonNegative(droppedParticles);
        this.uploadBytes = Math.max(0L, uploadBytes);
        this.drawCalls = nonNegative(drawCalls);
        this.backendCpuNanos = Math.max(0L, backendCpuNanos);
        this.impactOutcome = impactOutcome == null
            ? SolumVfxImpactOutcome.NONE : impactOutcome;
        validate();
    }

    public static SolumVfxDispatchResult noVisibleOutput(String status) {
        return new SolumVfxDispatchResult(
            status, 0, 0, 0, 0, 0, 0, 0L, 0, 0L, false);
    }

    /**
     * No draw was produced this frame, but the accepted effect still owns live simulation state.
     * The Runtime must not deactivate its backend while a delayed layer, trajectory, or queued
     * upload is waiting to become visible.
     */
    public static SolumVfxDispatchResult simulatingNoVisibleOutput(String status) {
        return new SolumVfxDispatchResult(
            status, 0, 0, 0, 0, 0, 0, 0L, 0, 0L, true);
    }

    public boolean hasVisibleDraw() {
        return visibleParticles > 0 && drawCalls > 0;
    }

    public SolumVfxDispatchResult withImpactOutcome(SolumVfxImpactOutcome impactOutcome) {
        return new SolumVfxDispatchResult(
            status, sourceAttemptedParticles, acceptedParticles, spawnedParticles,
            aliveParticles, visibleParticles, culledParticles, droppedParticles,
            uploadBytes, drawCalls, backendCpuNanos, simulationActive, impactOutcome);
    }

    private void validate() {
        if (visibleParticles > aliveParticles) {
            throw new IllegalArgumentException("vfx_result_visible_exceeds_alive");
        }
        if (culledParticles > aliveParticles
                || (long)visibleParticles + culledParticles > aliveParticles) {
            throw new IllegalArgumentException("vfx_result_culling_exceeds_alive");
        }
        if ((visibleParticles > 0) != (drawCalls > 0)) {
            throw new IllegalArgumentException("vfx_result_visible_draw_mismatch");
        }
        if (aliveParticles > 0 && !simulationActive) {
            throw new IllegalArgumentException("vfx_result_alive_without_simulation");
        }
    }

    private static int nonNegative(int value) {
        return Math.max(0, value);
    }
}
