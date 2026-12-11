package com.solum.engine.runtime.locomotion;

/** Atomic traversal query → action-owned reservation → active transaction. */
public final class SolumTraversalOrientation {
    public enum State { FREE, CANDIDATE_RESERVED, ACTIVE, EXIT }
    public enum RejectReason {
        NONE, ACTION_NOT_REQUESTED, NO_CANDIDATE, RESERVATION_EXPIRED, GEOMETRY_INVALIDATED,
        LEFT_RESERVATION_ENVELOPE, STATE_CONFLICT,
        ACTION_RESOURCE_MISSING, WARP_OUTSIDE_ENVELOPE, EXPLICIT_RESET
    }

    public static final class Reservation {
        public final SolumTraversalQuery.Result query;
        public final float preCollisionIntentX;
        public final float preCollisionIntentZ;
        public final float[] crossingTarget;
        public final String animationName;
        public final long createdNanos;
        public final long expiresNanos;
        public final float originX;
        public final float originZ;
        public final float pathYawDegrees;
        public final float maximumDepartureMeters;

        private Reservation(SolumTraversalQuery.Result query,
                float preCollisionIntentX, float preCollisionIntentZ,
                float[] crossingTarget, String animationName,
                long createdNanos, float originX, float originZ,
                float pathYawDegrees) {
            this.query = query;
            this.preCollisionIntentX = preCollisionIntentX;
            this.preCollisionIntentZ = preCollisionIntentZ;
            this.crossingTarget = crossingTarget.clone();
            this.animationName = animationName;
            this.createdNanos = createdNanos;
            this.expiresNanos = createdNanos + SolumJumpGraceState.INPUT_BUFFER_NANOS;
            this.originX = originX;
            this.originZ = originZ;
            this.pathYawDegrees = pathYawDegrees;
            // Entire allowance is derived from the measured path and exact obstacle extents.
            this.maximumDepartureMeters = crossingTarget[0]
                + query.depthMeters + query.widthMeters;
        }
    }

    private State state = State.FREE;
    private RejectReason lastReject = RejectReason.NONE;
    private float pathYawDegrees;
    private Reservation reservation;

    public State state() { return state; }
    public RejectReason lastReject() { return lastReject; }
    public String ownerLabel() { return state.name().toLowerCase(java.util.Locale.US); }
    public boolean hasReservedCandidate() {
        return state == State.CANDIDATE_RESERVED;
    }
    public Reservation reservation() { return reservation; }
    /** Geometric path direction for diagnostics/warp only; it never owns Character body yaw. */
    public float pathYawDegrees() { return pathYawDegrees; }

    public boolean reserveFromAction(boolean explicitActionRequested,
            float freeYawDegrees, SolumTraversalQuery.Result candidate,
            float intentX, float intentZ, float[] crossingTarget,
            String animationName, long nowNanos, float originX, float originZ) {
        requireFinite(freeYawDegrees, intentX, intentZ, originX, originZ);
        if (nowNanos < 0L) throw new IllegalArgumentException("traversal_time_invalid");
        if (state != State.FREE) {
            lastReject = RejectReason.STATE_CONFLICT;
            return false;
        }
        if (!explicitActionRequested) {
            lastReject = RejectReason.ACTION_NOT_REQUESTED;
            return false;
        }
        if (!ownsFacing(candidate) || crossingTarget == null
                || crossingTarget.length != 5 || animationName == null
                || animationName.trim().isEmpty()) {
            reject(RejectReason.NO_CANDIDATE);
            return false;
        }
        for (float value : crossingTarget) requireFinite(value);
        float length = (float)Math.sqrt(intentX * intentX + intentZ * intentZ);
        if (!(length > 0.0001f)) {
            reject(RejectReason.NO_CANDIDATE);
            return false;
        }
        float pathYaw = desiredYawDegrees(freeYawDegrees, candidate);
        reservation = new Reservation(candidate, intentX / length, intentZ / length,
            crossingTarget, animationName, nowNanos, originX, originZ, pathYaw);
        pathYawDegrees = pathYaw;
        state = State.CANDIDATE_RESERVED;
        lastReject = RejectReason.NONE;
        return true;
    }

    /**
     * A missing query after collision is not invalidation. Only explicit geometry/state/time or
     * leaving the measured envelope can drop the reservation.
     */
    public boolean maintain(long nowNanos, float characterX, float characterZ,
            boolean obstacleStillPresent, boolean stateConflict) {
        if (!hasReservedCandidate() || reservation == null) return false;
        if (stateConflict) return reject(RejectReason.STATE_CONFLICT);
        if (!obstacleStillPresent) return reject(RejectReason.GEOMETRY_INVALIDATED);
        if (nowNanos < reservation.createdNanos || nowNanos > reservation.expiresNanos) {
            return reject(RejectReason.RESERVATION_EXPIRED);
        }
        requireFinite(characterX, characterZ);
        float dx = characterX - reservation.originX;
        float dz = characterZ - reservation.originZ;
        if ((float)Math.sqrt(dx * dx + dz * dz) > reservation.maximumDepartureMeters) {
            return reject(RejectReason.LEFT_RESERVATION_ENVELOPE);
        }
        return true;
    }

    public void beginActive() {
        if (state != State.CANDIDATE_RESERVED || reservation == null) {
            throw new IllegalStateException("traversal_active_without_action_reservation");
        }
        state = State.ACTIVE;
        lastReject = RejectReason.NONE;
    }

    public void complete() { state = State.EXIT; }

    public void releaseExit() {
        if (state != State.EXIT) {
            throw new IllegalStateException("traversal_release_without_exit");
        }
        state = State.FREE;
        reservation = null;
        lastReject = RejectReason.NONE;
    }

    public void reset() { reject(RejectReason.EXPLICIT_RESET); }

    public boolean reject(RejectReason reason) {
        if (reason == null || reason == RejectReason.NONE) {
            throw new IllegalArgumentException("traversal_reject_reason_missing");
        }
        state = State.FREE;
        reservation = null;
        lastReject = reason;
        return false;
    }

    public static boolean ownsFacing(SolumTraversalQuery.Result candidate) {
        return candidate != null && candidate.isUsable() && candidate.hit != null;
    }

    /** Face into the measured entry face. Post-collision velocity is deliberately irrelevant. */
    public static float desiredYawDegrees(float freeLocomotionYawDegrees,
            SolumTraversalQuery.Result candidate) {
        requireFinite(freeLocomotionYawDegrees);
        if (!ownsFacing(candidate)) return freeLocomotionYawDegrees;
        return (float)Math.toDegrees(Math.atan2(
            -candidate.hit.normalX, candidate.hit.normalZ));
    }

    private static float wrapDegrees(float value) {
        float wrapped = value % 360.0f;
        if (wrapped > 180.0f) wrapped -= 360.0f;
        if (wrapped < -180.0f) wrapped += 360.0f;
        return wrapped;
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("traversal_transaction_non_finite");
        }
    }
}
