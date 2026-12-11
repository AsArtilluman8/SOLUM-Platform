package com.solum.engine.vfx;

/** Niagara-derived particle time math; no simulation owner or per-frame allocation. */
public final class SolumVfxParticleClock {
    public static final int KILL = 1;
    public static final int LOOP = 2;
    public static final int DIE_ON_DEACTIVATE = 4;
    public static final int CLAMP_WHEN_KILL = 8;
    private SolumVfxParticleClock() {}

    /**
     * UE 5.1.1 SpawnRate (unversioned module) finite, positive-rate subset.
     * Source rule: ue_stage2_spawn_rate_contract.py, selected graph projection
     * 93e898b98c994a5e3ccc9238e04459d418c910844912130d9e2e8451674d3f53.
     * Caller supplies authoritative emitter scalars, looped age and RNG result.
     * output[0..2] = next remainder, IntervalDt, InterpStartDt. Caller owns storage;
     * no allocation and no implicit RNG/clock. Probability rejection consumes the
     * fractional accumulator exactly as the selected source graph does.
     *
     * Zero/negative reciprocal and integer overflow are deliberately uncertified;
     * reject before writing outputs. This primitive alone is NOT a scheduler or
     * proof that the presenter currently executes source-derived emission.
     */
    public static int spawnRateStep(float rate, float scalability, float engineScale,
            float delta, float remainder, float loopedAge, boolean useProbability,
            float probability, float randomValue, float[] output) {
        if (output == null || output.length < 3 || !Float.isFinite(rate)
                || !Float.isFinite(scalability) || !Float.isFinite(engineScale)
                || !Float.isFinite(delta) || delta < 0 || !Float.isFinite(remainder)
                || !Float.isFinite(loopedAge) || !Float.isFinite(probability)
                || (useProbability && !Float.isFinite(randomValue)))
            throw new IllegalArgumentException("vfx_spawn_rate_current_inputs_unverified");
        float effective = (rate * scalability) * engineScale;
        if (!Float.isFinite(effective) || effective <= 0)
            throw new IllegalArgumentException("vfx_spawn_rate_reciprocal_domain_unverified");
        float accumulated = (effective * (loopedAge >= 0 ? 1.0f : 0.0f)) * delta + remainder;
        double integral = Math.floor(accumulated);
        if (!Double.isFinite(integral) || integral < 0 || integral > Integer.MAX_VALUE)
            throw new IllegalArgumentException("vfx_spawn_rate_count_domain_unverified");
        float interval = 1.0f / effective;
        float interpolation = interval * (1.0f - remainder);
        if (!Float.isFinite(interval) || !Float.isFinite(interpolation))
            throw new IllegalArgumentException("vfx_spawn_rate_interval_domain_unverified");
        output[0] = accumulated - (float) integral;
        output[1] = interval;
        output[2] = interpolation;
        return !useProbability || randomValue <= probability ? (int) integral : 0;
    }

    public static boolean validPolicy(int policy) { return policy >= 0 && policy <= 15; }

    /** Exact source clock update; physical position must never use the wrapped clock. */
    public static float advanceAge(float age, float delta, float lifetime,
            int policy, boolean deactivated) {
        float next = age + delta;
        if ((policy & KILL) == 0 && (policy & LOOP) != 0
                && !((policy & DIE_ON_DEACTIVATE) != 0 && deactivated))
            next %= Math.max(lifetime, 0.00001f);
        return next;
    }

    public static boolean alive(float age, float lifetime, int policy,
            boolean deactivated, boolean previousAlive) {
        return alive(age, lifetime, policy, deactivated, previousAlive, false);
    }

    /** The newer selected module overwrites Transient.FirstFrame from these inputs. */
    public static boolean firstUpdate(float previousAge, float engineDelta) {
        return previousAge <= engineDelta;
    }

    public static boolean alive(float age, float lifetime, int policy,
            boolean deactivated, boolean previousAlive, boolean firstFrame) {
        if (!previousAlive) return false;
        float safeLife = Math.max(lifetime, 0.00001f);
        float threshold = safeLife - 0.0001f;
        if ((policy & KILL) != 0) {
            if ((policy & CLAMP_WHEN_KILL) != 0)
                return (firstFrame && lifetime > 0.000001f) || age < safeLife;
            return age < threshold;
        }
        return !((policy & DIE_ON_DEACTIVATE) != 0 && deactivated && age > threshold);
    }

    public static float normalizedAge(float age, float lifetime, int policy) {
        float value = age / Math.max(lifetime, 0.00001f);
        return (policy & (KILL | CLAMP_WHEN_KILL)) == (KILL | CLAMP_WHEN_KILL)
            ? Math.max(0.0f, Math.min(1.0f, value)) : value;
    }

    /**
     * Bounded stateless subset used by the existing presenter. Infinite deactivation requires
     * a frame-stepped clock, not an invented modulo of the actor's stop timestamp.
     */
    public static boolean analyticPolicy(int policy) {
        return validPolicy(policy)
            && ((policy & KILL) != 0 || (policy & DIE_ON_DEACTIVATE) == 0);
    }

    public static float fromBirth(float motionAge, float lifetime, int policy) {
        return fromBirth(motionAge, lifetime, policy, false);
    }

    public static float fromBirth(float motionAge, float lifetime, int policy,
            boolean firstFrame) {
        if (!analyticPolicy(policy) || !Float.isFinite(motionAge) || motionAge < 0.0f)
            return Float.NaN;
        float clockAge = advanceAge(0.0f, motionAge, lifetime, policy, false);
        return alive(clockAge, lifetime, policy, false, true, firstFrame)
            ? normalizedAge(clockAge, lifetime, policy) : Float.NaN;
    }
}
