package com.solum.engine.vfx;

/**
 * Bounded Activity-owned endpoint for semantic VFX events.
 *
 * <p>This is not a physics owner: V1 accepts only the non-mutating surface-reaction event and
 * retains one immutable request for an authoritative consumer/diagnostic. Gameplay mutations
 * remain unsupported until the corresponding world subsystem is bound.</p>
 */
public final class SolumVfxWorldEffectInbox implements SolumVfxWorldEffectSink {
    private enum Lifecycle { DETACHED, ATTACHED, RELEASED }

    private Lifecycle lifecycle = Lifecycle.DETACHED;
    private long ownerGeneration;
    private long requests;
    private long accepted;
    private long rejected;
    private long unsupported;
    private SolumVfxWorldEffectRequest latest;
    private String status = "DETACHED_NOT_BOUND";

    public void attach(long generation) {
        if (lifecycle == Lifecycle.RELEASED) {
            throw new IllegalStateException("vfx_world_inbox_released");
        }
        if (generation <= ownerGeneration) {
            throw new IllegalArgumentException("vfx_world_inbox_generation_not_advanced");
        }
        ownerGeneration = generation;
        lifecycle = Lifecycle.ATTACHED;
        status = "ATTACHED_GENERATION_" + generation;
    }

    public void detach(String reason) {
        if (lifecycle == Lifecycle.RELEASED) return;
        lifecycle = Lifecycle.DETACHED;
        latest = null;
        status = "DETACHED_" + safe(reason);
    }

    public void release() {
        if (lifecycle == Lifecycle.RELEASED) return;
        lifecycle = Lifecycle.RELEASED;
        latest = null;
        status = "RELEASED";
    }

    @Override
    public Result request(SolumVfxWorldEffectRequest request) {
        requests++;
        if (lifecycle != Lifecycle.ATTACHED || request == null
                || request.type == SolumVfxWorldEffectRequest.Type.NONE) {
            rejected++;
            status = lifecycle == Lifecycle.ATTACHED
                ? "REJECTED_INVALID_REQUEST" : "REJECTED_" + lifecycle.name();
            return Result.REJECTED;
        }
        if (request.type != SolumVfxWorldEffectRequest.Type.SURFACE_REACTION) {
            unsupported++;
            status = "UNSUPPORTED_NO_WORLD_MUTATION_OWNER_" + request.type.name();
            return Result.UNSUPPORTED;
        }
        latest = request;
        accepted++;
        status = "ACCEPTED_SURFACE_REACTION_GENERATION_" + ownerGeneration
            + "_REVISION_" + request.sourceRevision;
        return Result.ACCEPTED;
    }

    public long ownerGeneration() { return ownerGeneration; }
    public long requests() { return requests; }
    public long accepted() { return accepted; }
    public long rejected() { return rejected; }
    public long unsupported() { return unsupported; }
    public boolean attached() { return lifecycle == Lifecycle.ATTACHED; }
    public SolumVfxWorldEffectRequest latest() { return latest; }
    public String status() { return status; }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "unspecified";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
