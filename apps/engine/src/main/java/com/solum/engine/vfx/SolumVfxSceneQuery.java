package com.solum.engine.vfx;

/**
 * Engine-owned collision boundary for decoded VFX systems.
 *
 * <p>A capability ID is part of runtime truth: a heightfield-only implementation must never claim
 * general static-mesh or skeletal-mesh collision.</p>
 */
public interface SolumVfxSceneQuery {
    String getCapabilityId();

    /** Receiver owner must prove a continuous static plane over this enclosing radius.
     * Ray hits alone do not prove absence of holes or another receiver. Unknown rejects. */
    default boolean supportsDecalPlane(float x, float y, float z,
            float nx, float ny, float nz, float radius) { return false; }

    boolean traceSegment(
        float startX,
        float startY,
        float startZ,
        float endX,
        float endY,
        float endZ,
        SolumVfxSceneHit outHit);
}
