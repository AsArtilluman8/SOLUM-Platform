package com.solum.engine.runtime.locomotion;

/**
 * Continuous correction between a phase-matched traversal root and fixed world endpoints.
 *
 * <p>Starting an authored clip after time zero can mean its root is already above the floor.
 * Applying that absolute source height teleports the capsule on the first runtime frame. This
 * owner preserves the source trajectory while making both the current start and the exact
 * ground/platform completion continuous.</p>
 */
public final class SolumTraversalEndpointWarp {
    private final float sourceStartSeconds;
    private final float sourceEndSeconds;
    private final float startCorrection;
    private final float endCorrection;
    private final float maximumCorrection;

    public SolumTraversalEndpointWarp(
            float sourceStartSeconds,
            float sourceEndSeconds,
            float rawStartCoordinate,
            float desiredStartCoordinate,
            float rawEndCoordinate,
            float desiredEndCoordinate) {
        this(sourceStartSeconds, sourceEndSeconds,
            rawStartCoordinate, desiredStartCoordinate,
            rawEndCoordinate, desiredEndCoordinate, Float.POSITIVE_INFINITY);
    }

    public SolumTraversalEndpointWarp(
            float sourceStartSeconds,
            float sourceEndSeconds,
            float rawStartCoordinate,
            float desiredStartCoordinate,
            float rawEndCoordinate,
            float desiredEndCoordinate,
            float maximumCorrection) {
        if (!Float.isFinite(sourceStartSeconds) || !Float.isFinite(sourceEndSeconds)
                || !(sourceEndSeconds > sourceStartSeconds)
                || !Float.isFinite(rawStartCoordinate)
                || !Float.isFinite(desiredStartCoordinate)
                || !Float.isFinite(rawEndCoordinate)
                || !Float.isFinite(desiredEndCoordinate)
                || !(maximumCorrection > 0.0f)) {
            throw new IllegalArgumentException("traversal_endpoint_warp_invalid");
        }
        this.sourceStartSeconds = sourceStartSeconds;
        this.sourceEndSeconds = sourceEndSeconds;
        this.startCorrection = desiredStartCoordinate - rawStartCoordinate;
        this.endCorrection = desiredEndCoordinate - rawEndCoordinate;
        this.maximumCorrection = maximumCorrection;
    }

    public float correct(float rawCoordinate, float sourceTimeSeconds) {
        if (!Float.isFinite(rawCoordinate) || !Float.isFinite(sourceTimeSeconds)) {
            throw new IllegalArgumentException("traversal_endpoint_sample_invalid");
        }
        float alpha = Math.max(0.0f, Math.min(
            1.0f,
            (sourceTimeSeconds - sourceStartSeconds)
                / (sourceEndSeconds - sourceStartSeconds)));
        float correction = startCorrection
            + (endCorrection - startCorrection) * alpha;
        return rawCoordinate + correction;
    }

    public float getStartCorrection() { return startCorrection; }
    public float getEndCorrection() { return endCorrection; }
    public boolean isWithinEnvelope() {
        return Math.abs(startCorrection) <= maximumCorrection
            && Math.abs(endCorrection) <= maximumCorrection;
    }
    public float getMaximumCorrection() { return maximumCorrection; }
}
