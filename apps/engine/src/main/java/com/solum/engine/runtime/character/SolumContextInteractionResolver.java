package com.solum.engine.runtime.character;

/** Deterministic nearest-target owner for the single contextual interaction button. */
public final class SolumContextInteractionResolver {
    public enum Target { NONE, CAR, DEER }
    public enum RejectReason {
        READY, CONTENT_NOT_READY, RUNTIME_NOT_BOUND, OUTSIDE_RADIUS,
        HEIGHT_MISMATCH, SOCKET_TRANSFORM_FAILED, STATE_CONFLICT, INVALID_TARGET
    }

    public static final class Result {
        public final Target target;
        public final RejectReason reason;
        public final float distanceSquared;

        private Result(Target target, RejectReason reason, float distanceSquared) {
            this.target = target;
            this.reason = reason;
            this.distanceSquared = distanceSquared;
        }

        public boolean actionable() {
            return target != Target.NONE && reason == RejectReason.READY;
        }
    }
    private SolumContextInteractionResolver() {}

    public static Result candidate(
            Target target, RejectReason reason, float distanceSquared) {
        if (target == null || target == Target.NONE || reason == null
                || !Float.isFinite(distanceSquared) || distanceSquared < 0.0f) {
            throw new IllegalArgumentException("context_candidate_invalid");
        }
        return new Result(target, reason, distanceSquared);
    }

    public static Result none(RejectReason reason) {
        if (reason == null || reason == RejectReason.READY) {
            throw new IllegalArgumentException("context_none_reason_invalid");
        }
        return new Result(Target.NONE, reason, Float.POSITIVE_INFINITY);
    }

    public static Result resolve(Result car, Result deer) {
        Result safeCar = car == null ? none(RejectReason.INVALID_TARGET) : car;
        Result safeDeer = deer == null ? none(RejectReason.INVALID_TARGET) : deer;
        if (safeCar.actionable() && safeDeer.actionable()) {
            return safeCar.distanceSquared <= safeDeer.distanceSquared ? safeCar : safeDeer;
        }
        if (safeCar.actionable()) return safeCar;
        if (safeDeer.actionable()) return safeDeer;
        if (safeCar.target == Target.NONE) return safeDeer;
        if (safeDeer.target == Target.NONE) return safeCar;
        return safeCar.distanceSquared <= safeDeer.distanceSquared ? safeCar : safeDeer;
    }

    public static Target resolve(boolean carEligible, float carDistanceSquared,
            boolean deerEligible, float deerDistanceSquared) {
        if (carEligible && (!Float.isFinite(carDistanceSquared)
                || carDistanceSquared < 0.0f)) throw new IllegalArgumentException("car_distance_invalid");
        if (deerEligible && (!Float.isFinite(deerDistanceSquared)
                || deerDistanceSquared < 0.0f)) throw new IllegalArgumentException("deer_distance_invalid");
        if (!carEligible) return deerEligible ? Target.DEER : Target.NONE;
        if (!deerEligible) return Target.CAR;
        // Exact tie is stable: the vehicle has the smaller interaction footprint.
        return carDistanceSquared <= deerDistanceSquared ? Target.CAR : Target.DEER;
    }
}
