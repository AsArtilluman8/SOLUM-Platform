package com.solum.engine.runtime.locomotion;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;

/** Hash-gated exact UE root trajectory for one traversal animation. */
public final class SolumExactTraversalMotion {
    public static final int COMPLETION_GROUND_RECOVERY = 1;
    public static final int COMPLETION_PLATFORM_TOP = 2;
    private static final int HEADER_SIZE = 72;
    private static final int VERSION = 1;

    public static final class Sample {
        public final float timeSeconds;
        public final float forwardMeters;
        public final float verticalMeters;

        private Sample(float timeSeconds, float forwardMeters, float verticalMeters) {
            this.timeSeconds = timeSeconds;
            this.forwardMeters = forwardMeters;
            this.verticalMeters = verticalMeters;
        }
    }

    private final float[] forwardMeters;
    private final float[] verticalMeters;
    private final int fpsNumerator;
    private final int fpsDenominator;
    private final float durationSeconds;
    private final int obstacleCrossingUpperIndex;
    private final int completionMode;
    private final float completionSeconds;
    private final String payloadSha256;
    private final String sourceAnimationSha256;

    private SolumExactTraversalMotion(
            float[] forwardMeters,
            float[] verticalMeters,
            int fpsNumerator,
            int fpsDenominator,
            float durationSeconds,
            int obstacleCrossingUpperIndex,
            int completionMode,
            float completionSeconds,
            String payloadSha256,
            String sourceAnimationSha256) {
        this.forwardMeters = forwardMeters;
        this.verticalMeters = verticalMeters;
        this.fpsNumerator = fpsNumerator;
        this.fpsDenominator = fpsDenominator;
        this.durationSeconds = durationSeconds;
        this.obstacleCrossingUpperIndex = obstacleCrossingUpperIndex;
        this.completionMode = completionMode;
        this.completionSeconds = completionSeconds;
        this.payloadSha256 = payloadSha256;
        this.sourceAnimationSha256 = sourceAnimationSha256;
    }

    public static SolumExactTraversalMotion decode(
            ByteBuffer source,
            String expectedPayloadSha256,
            String expectedSourceAnimationSha256) throws Exception {
        if (source == null) throw new IllegalArgumentException("traversal_source_missing");
        ByteBuffer input = source.duplicate();
        input.position(0);
        byte[] payload = new byte[input.remaining()];
        input.get(payload);
        String payloadHash = sha256(payload);
        if (expectedPayloadSha256 == null
                || !payloadHash.equals(expectedPayloadSha256.toLowerCase())) {
            throw new IllegalArgumentException("traversal_sha256_mismatch_" + payloadHash);
        }
        if (payload.length < HEADER_SIZE) {
            throw new IllegalArgumentException("traversal_payload_truncated");
        }
        ByteBuffer buffer = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        if (buffer.get() != 'S' || buffer.get() != 'T'
                || buffer.get() != 'M' || buffer.get() != '1') {
            throw new IllegalArgumentException("traversal_magic_invalid");
        }
        int version = buffer.getInt();
        int headerSize = buffer.getInt();
        int sampleCount = buffer.getInt();
        int fpsNumerator = buffer.getInt();
        int fpsDenominator = buffer.getInt();
        float durationSeconds = buffer.getFloat();
        float crossingForwardCm = buffer.getFloat();
        int completionMode = buffer.getInt();
        float storedCompletionSeconds = buffer.getFloat();
        byte[] sourceHashBytes = new byte[32];
        buffer.get(sourceHashBytes);
        String sourceHash = hex(sourceHashBytes);
        if (version != VERSION || headerSize != HEADER_SIZE
                || sampleCount < 2 || sampleCount > 4096
                || payload.length != HEADER_SIZE + sampleCount * 8
                || fpsNumerator <= 0 || fpsDenominator <= 0
                || !Float.isFinite(durationSeconds) || durationSeconds <= 0.0f
                || Float.floatToIntBits(crossingForwardCm) != Float.floatToIntBits(0.0f)
                || (completionMode != COMPLETION_GROUND_RECOVERY
                    && completionMode != COMPLETION_PLATFORM_TOP)
                || !Float.isFinite(storedCompletionSeconds)
                || expectedSourceAnimationSha256 == null
                || !sourceHash.equals(expectedSourceAnimationSha256.toLowerCase())) {
            throw new IllegalArgumentException("traversal_header_invalid");
        }
        float expectedDuration = (sampleCount - 1)
            * (float)fpsDenominator / fpsNumerator;
        if (Math.abs(durationSeconds - expectedDuration) > 1.0e-5f) {
            throw new IllegalArgumentException("traversal_duration_invalid");
        }
        float[] forward = new float[sampleCount];
        float[] vertical = new float[sampleCount];
        int crossingIndex = -1;
        for (int index = 0; index < sampleCount; index++) {
            forward[index] = buffer.getFloat() * 0.01f;
            vertical[index] = buffer.getFloat() * 0.01f;
            if (!Float.isFinite(forward[index]) || !Float.isFinite(vertical[index])
                    || (index > 0 && forward[index] < forward[index - 1] - 0.001f)) {
                throw new IllegalArgumentException("traversal_sample_invalid");
            }
            if (index > 0 && crossingIndex < 0
                    && forward[index - 1] < 0.0f && forward[index] >= 0.0f) {
                crossingIndex = index;
            }
        }
        if (crossingIndex < 1 || forward[0] >= 0.0f) {
            throw new IllegalArgumentException("traversal_crossing_invalid");
        }
        float crossingAlpha = -forward[crossingIndex - 1]
            / (forward[crossingIndex] - forward[crossingIndex - 1]);
        float crossingHeight = lerp(
            vertical[crossingIndex - 1], vertical[crossingIndex], crossingAlpha);
        if (!(crossingHeight > 0.0f)) {
            throw new IllegalArgumentException("traversal_crossing_height_invalid");
        }
        float derivedCompletionSeconds = Float.NaN;
        for (int index = crossingIndex + 1; index < sampleCount; index++) {
            if (vertical[index - 1] > 0.0f && vertical[index] <= 0.0f) {
                float alpha = vertical[index - 1]
                    / (vertical[index - 1] - vertical[index]);
                derivedCompletionSeconds = (index - 1 + alpha)
                    * fpsDenominator / fpsNumerator;
                break;
            }
        }
        if (completionMode == COMPLETION_GROUND_RECOVERY) {
            if (!Float.isFinite(derivedCompletionSeconds)
                    || Math.abs(derivedCompletionSeconds - storedCompletionSeconds) > 1.0e-4f) {
                throw new IllegalArgumentException("traversal_ground_completion_invalid");
            }
        } else {
            int platformCompletionIndex = crossingIndex;
            float platformHeight = vertical[crossingIndex];
            for (int index = crossingIndex + 1; index < sampleCount; index++) {
                if (vertical[index] > platformHeight) {
                    platformHeight = vertical[index];
                    platformCompletionIndex = index;
                }
            }
            float platformCompletionSeconds = platformCompletionIndex
                * (float)fpsDenominator / fpsNumerator;
            if (Float.isFinite(derivedCompletionSeconds)
                    || !(platformHeight > 0.0f)
                    || Math.abs(platformCompletionSeconds - storedCompletionSeconds) > 1.0e-5f) {
                throw new IllegalArgumentException("traversal_platform_completion_invalid");
            }
        }
        return new SolumExactTraversalMotion(
            forward, vertical, fpsNumerator, fpsDenominator,
            durationSeconds, crossingIndex, completionMode,
            storedCompletionSeconds, payloadHash, sourceHash);
    }

    public Sample sample(float timeSeconds) {
        float clamped = Math.max(0.0f, Math.min(durationSeconds, timeSeconds));
        float frame = clamped * fpsNumerator / fpsDenominator;
        int first = Math.min(forwardMeters.length - 1, Math.max(0, (int)Math.floor(frame)));
        int second = Math.min(forwardMeters.length - 1, first + 1);
        float alpha = first == second ? 0.0f : frame - first;
        return new Sample(
            clamped,
            lerp(forwardMeters[first], forwardMeters[second], alpha),
            lerp(verticalMeters[first], verticalMeters[second], alpha));
    }

    /** Phase-match only within the authored approach segment before the obstacle plane. */
    public float phaseForSignedForwardMeters(float signedForwardMeters) {
        if (!Float.isFinite(signedForwardMeters)) {
            throw new IllegalArgumentException("traversal_phase_invalid");
        }
        if (signedForwardMeters <= forwardMeters[0]) return 0.0f;
        if (signedForwardMeters >= 0.0f) {
            float alpha = -forwardMeters[obstacleCrossingUpperIndex - 1]
                / (forwardMeters[obstacleCrossingUpperIndex]
                    - forwardMeters[obstacleCrossingUpperIndex - 1]);
            return (obstacleCrossingUpperIndex - 1 + alpha)
                * fpsDenominator / fpsNumerator;
        }
        for (int index = 1; index <= obstacleCrossingUpperIndex; index++) {
            float first = forwardMeters[index - 1];
            float second = forwardMeters[index];
            if (second > first && signedForwardMeters >= first
                    && signedForwardMeters <= second) {
                float alpha = (signedForwardMeters - first) / (second - first);
                return (index - 1 + alpha) * fpsDenominator / fpsNumerator;
            }
        }
        throw new IllegalArgumentException("traversal_phase_not_bracketed");
    }

    public float getApproachDistanceMeters() { return -forwardMeters[0]; }
    public float getDurationSeconds() { return durationSeconds; }
    public float getCompletionSeconds() { return completionSeconds; }
    public int getCompletionMode() { return completionMode; }
    public boolean completesOnPlatform() {
        return completionMode == COMPLETION_PLATFORM_TOP;
    }
    public float getCompletionVerticalMeters() {
        return sample(completionSeconds).verticalMeters;
    }
    /** Exact terminal forward speed derived from the two source samples around completion. */
    public float getCompletionForwardSpeedMetersPerSecond() {
        float frame = completionSeconds * fpsNumerator / fpsDenominator;
        int upper = Math.min(
            forwardMeters.length - 1, Math.max(1, (int)Math.ceil(frame)));
        int lower = upper - 1;
        float secondsPerFrame = (float)fpsDenominator / fpsNumerator;
        return Math.max(0.0f,
            (forwardMeters[upper] - forwardMeters[lower]) / secondsPerFrame);
    }
    public String getPayloadSha256() { return payloadSha256; }
    public String getSourceAnimationSha256() { return sourceAnimationSha256; }

    private static float lerp(float first, float second, float alpha) {
        return first + (second - first) * alpha;
    }

    private static String sha256(byte[] payload) throws Exception {
        return hex(MessageDigest.getInstance("SHA-256").digest(payload));
    }

    private static String hex(byte[] payload) {
        StringBuilder result = new StringBuilder(payload.length * 2);
        for (byte value : payload) {
            int unsigned = value & 0xff;
            if (unsigned < 16) result.append('0');
            result.append(Integer.toHexString(unsigned));
        }
        return result.toString();
    }
}
