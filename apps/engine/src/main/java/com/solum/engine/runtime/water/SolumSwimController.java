package com.solum.engine.runtime.water;

import com.solum.engine.runtime.locomotion.SolumSwimLocomotion;

/** Binds locomotion admission/exit to the registered world WaterBody query. */
public final class SolumSwimController {
    private final SolumWaterRuntime water;
    private final SolumSwimLocomotion locomotion;
    private final float minimumSurfaceDepthMeters;
    private final float minimumDiveDepthMeters;
    private String activeWaterBodyId;
    private String lastDecision = "walking";
    private SolumWaterBody.Sample lastSample;

    public SolumSwimController(
            SolumWaterRuntime water, SolumSwimLocomotion locomotion,
            float minimumSurfaceDepthMeters,
            float minimumDiveDepthMeters) {
        if (water == null || locomotion == null) {
            throw new IllegalArgumentException("swim_runtime_owner_missing");
        }
        if (!(minimumSurfaceDepthMeters > 0.0f)
                || !(minimumDiveDepthMeters > minimumSurfaceDepthMeters)) {
            throw new IllegalArgumentException("swim_depth_contract_invalid");
        }
        this.water = water;
        this.locomotion = locomotion;
        this.minimumSurfaceDepthMeters = minimumSurfaceDepthMeters;
        this.minimumDiveDepthMeters = minimumDiveDepthMeters;
    }

    public String lastDecision() { return lastDecision; }
    public String activeWaterBodyId() { return activeWaterBodyId; }
    public SolumWaterBody.Sample lastSample() { return lastSample; }

    public boolean requestEnterSurface(
            float x, float y, float z, float timeSeconds, boolean flying) {
        SolumWaterRuntime.Query query = water.query(x, y, z, timeSeconds);
        lastSample = query.sample;
        boolean supported = query.hasBody()
            && query.sample.supportsSurfaceSwim(minimumSurfaceDepthMeters);
        if (!locomotion.enterSurface(true, water.bodyCount() > 0, supported, flying)) {
            lastDecision = query.hasBody() ? query.sample.reason : query.reason;
            return false;
        }
        activeWaterBodyId = query.body.id();
        lastDecision = "surface_entered_" + activeWaterBodyId;
        return true;
    }

    public boolean requestDive(float x, float y, float z, float timeSeconds) {
        SolumWaterRuntime.Query query = water.query(x, y, z, timeSeconds);
        lastSample = query.sample;
        boolean sameBody = query.hasBody() && query.body.id().equals(activeWaterBodyId);
        boolean depthSafe = sameBody && query.sample.depth >= minimumDiveDepthMeters;
        boolean entered = locomotion.enterDive(
            true, water.bodyCount() > 0, sameBody, depthSafe);
        lastDecision = entered ? "dive_entered" : depthSafe
            ? "dive_state_rejected" : "dive_depth_or_body_invalid";
        return entered;
    }

    public boolean requestSurface(float x, float y, float z, float timeSeconds) {
        SolumWaterRuntime.Query query = water.query(x, y, z, timeSeconds);
        lastSample = query.sample;
        boolean sameBody = query.hasBody() && query.body.id().equals(activeWaterBodyId);
        boolean surfaced = locomotion.requestAscend(true, sameBody);
        lastDecision = surfaced ? "surface_ascent_requested"
            : "surface_body_or_state_invalid";
        return surfaced;
    }

    public boolean completeSurface(boolean reachedSurface) {
        boolean completed = locomotion.completeSurface(
            reachedSurface, activeWaterBodyId != null);
        if (completed) lastDecision = "surface_restored";
        return completed;
    }

    /** Continuous world ownership: leaving/unregistering the body restores Walking. */
    public SolumWaterBody.Sample update(
            float x, float y, float z, float timeSeconds) {
        SolumWaterRuntime.Query query = water.query(x, y, z, timeSeconds);
        lastSample = query.sample;
        if (!locomotion.isSwimming()) return query.sample;
        boolean stillInside = query.hasBody()
            && query.body.id().equals(activeWaterBodyId)
            && query.sample.visibleSurfaceOwner
            && query.sample.depth >= minimumSurfaceDepthMeters;
        if (!stillInside) {
            locomotion.exit(true, true);
            activeWaterBodyId = null;
            lastDecision = "water_body_exited";
            return null;
        }
        if (locomotion.mode() == SolumSwimLocomotion.Mode.DIVING
                && query.sample.depth < minimumDiveDepthMeters) {
            locomotion.requestAscend(true, true);
            lastDecision = "dive_depth_lost_surface_ascent_requested";
            return query.sample;
        }
        lastDecision = "swim_inside_" + activeWaterBodyId;
        return query.sample;
    }

    public boolean requestExit() {
        boolean exited = locomotion.exit(true, water.bodyCount() > 0);
        if (exited) {
            activeWaterBodyId = null;
            lastDecision = "swim_exit_requested";
        }
        return exited;
    }

    /** Possession has strict priority over Character water admission. */
    public void clearForPossession(String owner) {
        if (!"VEHICLE".equals(owner) && !"MOUNT".equals(owner)) {
            throw new IllegalArgumentException("swim_possession_owner_invalid");
        }
        locomotion.reset();
        activeWaterBodyId = null;
        lastSample = null;
        lastDecision = "swim_cleared_for_" + owner.toLowerCase();
    }
}
