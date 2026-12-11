package com.solum.engine.runtime.locomotion;

/**
 * Monotonic-time jump admission window.
 *
 * <p>The state does not move the character. It only retains a short explicit input request and
 * remembers recent verified floor contact, allowing the runtime owner to perform either current
 * grounded traversal or a normal coyote jump without teleporting the capsule.</p>
 */
public final class SolumJumpGraceState {
    public static final long COYOTE_TIME_NANOS = 130_000_000L;
    public static final long INPUT_BUFFER_NANOS = 160_000_000L;

    private long lastGroundedNanos;
    private long bufferedUntilNanos;

    public void reset() {
        lastGroundedNanos = 0L;
        bufferedUntilNanos = 0L;
    }

    public void observePhysicalGround(long nowNanos) {
        requireTime(nowNanos);
        lastGroundedNanos = nowNanos;
    }

    public void bufferRequest(long nowNanos) {
        requireTime(nowNanos);
        bufferedUntilNanos = nowNanos + INPUT_BUFFER_NANOS;
    }

    public boolean hasBufferedRequest(long nowNanos) {
        requireTime(nowNanos);
        if (bufferedUntilNanos == 0L) return false;
        if (nowNanos > bufferedUntilNanos) {
            bufferedUntilNanos = 0L;
            return false;
        }
        return true;
    }

    public boolean hasGroundAdmission(long nowNanos, boolean physicalGroundContact) {
        requireTime(nowNanos);
        return physicalGroundContact
            || lastGroundedNanos != 0L
                && nowNanos >= lastGroundedNanos
                && nowNanos - lastGroundedNanos <= COYOTE_TIME_NANOS;
    }

    public void consume() { bufferedUntilNanos = 0L; }

    private static void requireTime(long value) {
        if (value < 0L) throw new IllegalArgumentException("jump_grace_time_invalid");
    }
}
