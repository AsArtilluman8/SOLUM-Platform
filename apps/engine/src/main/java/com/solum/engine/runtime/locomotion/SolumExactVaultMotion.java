package com.solum.engine.runtime.locomotion;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;

/**
 * Hash-gated runtime view of the exact UE Vault root trajectory.
 *
 * <p>The cooker keeps only the authored root forward/vertical samples. World placement and
 * obstacle alignment remain runtime responsibilities, matching UE Motion Warping ownership
 * without embedding a second pose or collision owner.</p>
 */
public final class SolumExactVaultMotion {
    public static final int HEADER_SIZE = 64;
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
    private final float landingSeconds;
    private final String payloadSha256;
    private final String sourceAnimationSha256;

    private SolumExactVaultMotion(
            float[] forwardMeters,
            float[] verticalMeters,
            int fpsNumerator,
            int fpsDenominator,
            float durationSeconds,
            float landingSeconds,
            String payloadSha256,
            String sourceAnimationSha256) {
        this.forwardMeters = forwardMeters;
        this.verticalMeters = verticalMeters;
        this.fpsNumerator = fpsNumerator;
        this.fpsDenominator = fpsDenominator;
        this.durationSeconds = durationSeconds;
        this.landingSeconds = landingSeconds;
        this.payloadSha256 = payloadSha256;
        this.sourceAnimationSha256 = sourceAnimationSha256;
    }

    public static SolumExactVaultMotion decode(
            ByteBuffer source,
            String expectedPayloadSha256,
            String expectedSourceAnimationSha256) throws Exception {
        if (source == null) throw new IllegalArgumentException("vault_motion_source_missing");
        ByteBuffer bytes = source.duplicate();
        bytes.position(0);
        byte[] payload = new byte[bytes.remaining()];
        bytes.get(payload);
        String payloadSha256 = sha256(payload);
        if (expectedPayloadSha256 == null
                || !payloadSha256.equals(expectedPayloadSha256.toLowerCase())) {
            throw new IllegalArgumentException(
                "vault_motion_sha256_mismatch_" + payloadSha256);
        }
        if (payload.length < HEADER_SIZE) {
            throw new IllegalArgumentException("vault_motion_payload_truncated");
        }
        ByteBuffer buffer = ByteBuffer.wrap(payload).order(ByteOrder.LITTLE_ENDIAN);
        if (buffer.get() != 'S' || buffer.get() != 'V'
                || buffer.get() != 'M' || buffer.get() != '1') {
            throw new IllegalArgumentException("vault_motion_magic_invalid");
        }
        int version = buffer.getInt();
        int headerSize = buffer.getInt();
        int sampleCount = buffer.getInt();
        int fpsNumerator = buffer.getInt();
        int fpsDenominator = buffer.getInt();
        float durationSeconds = buffer.getFloat();
        float crossingForwardCm = buffer.getFloat();
        byte[] sourceHashBytes = new byte[32];
        buffer.get(sourceHashBytes);
        String sourceAnimationSha256 = hex(sourceHashBytes);
        if (version != VERSION || headerSize != HEADER_SIZE
                || sampleCount < 2 || sampleCount > 4096
                || payload.length != HEADER_SIZE + sampleCount * 8
                || fpsNumerator <= 0 || fpsDenominator <= 0
                || !Float.isFinite(durationSeconds) || durationSeconds <= 0.0f
                || Float.floatToIntBits(crossingForwardCm)
                    != Float.floatToIntBits(0.0f)
                || expectedSourceAnimationSha256 == null
                || !sourceAnimationSha256.equals(
                    expectedSourceAnimationSha256.toLowerCase())) {
            throw new IllegalArgumentException("vault_motion_header_invalid");
        }
        float expectedDuration = (sampleCount - 1)
            * (float)fpsDenominator / (float)fpsNumerator;
        if (Math.abs(durationSeconds - expectedDuration) > 1.0e-5f) {
            throw new IllegalArgumentException("vault_motion_duration_invalid");
        }
        float[] forwardMeters = new float[sampleCount];
        float[] verticalMeters = new float[sampleCount];
        boolean crossesObstacle = false;
        float crossingHeightMeters = Float.NEGATIVE_INFINITY;
        float landingSeconds = Float.NaN;
        for (int index = 0; index < sampleCount; index++) {
            float forward = buffer.getFloat() * 0.01f;
            float vertical = buffer.getFloat() * 0.01f;
            if (!Float.isFinite(forward) || !Float.isFinite(vertical)
                    || (index > 0 && forward <= forwardMeters[index - 1])) {
                throw new IllegalArgumentException("vault_motion_sample_invalid");
            }
            forwardMeters[index] = forward;
            verticalMeters[index] = vertical;
            if (index > 0 && forwardMeters[index - 1] < 0.0f && forward > 0.0f) {
                float alpha = -forwardMeters[index - 1]
                    / (forward - forwardMeters[index - 1]);
                crossingHeightMeters = verticalMeters[index - 1]
                    + (vertical - verticalMeters[index - 1]) * alpha;
                crossesObstacle = true;
            }
            if (crossesObstacle && index > 0 && Float.isNaN(landingSeconds)
                    && verticalMeters[index - 1] > 0.0f && vertical <= 0.0f) {
                float alpha = verticalMeters[index - 1]
                    / (verticalMeters[index - 1] - vertical);
                landingSeconds = (index - 1 + alpha)
                    * fpsDenominator / fpsNumerator;
            }
        }
        if (!crossesObstacle || forwardMeters[0] >= 0.0f
                || forwardMeters[sampleCount - 1] <= 0.0f
                || crossingHeightMeters <= 0.0f
                || !Float.isFinite(landingSeconds)
                || landingSeconds <= 0.0f
                || landingSeconds >= durationSeconds) {
            throw new IllegalArgumentException("vault_motion_crossing_invalid");
        }
        return new SolumExactVaultMotion(
            forwardMeters, verticalMeters,
            fpsNumerator, fpsDenominator, durationSeconds, landingSeconds,
            payloadSha256, sourceAnimationSha256);
    }

    public Sample sample(float timeSeconds) {
        float clamped = Math.max(0.0f, Math.min(durationSeconds, timeSeconds));
        float frame = clamped * fpsNumerator / fpsDenominator;
        int first = Math.min(
            forwardMeters.length - 1, Math.max(0, (int)Math.floor(frame)));
        int second = Math.min(forwardMeters.length - 1, first + 1);
        float alpha = second == first ? 0.0f : frame - first;
        return new Sample(
            clamped,
            lerp(forwardMeters[first], forwardMeters[second], alpha),
            lerp(verticalMeters[first], verticalMeters[second], alpha));
    }

    public float phaseForSignedForwardMeters(float signedForwardMeters) {
        if (!Float.isFinite(signedForwardMeters)) {
            throw new IllegalArgumentException("vault_phase_forward_invalid");
        }
        if (signedForwardMeters <= forwardMeters[0]) return 0.0f;
        if (signedForwardMeters >= forwardMeters[forwardMeters.length - 1]) {
            return durationSeconds;
        }
        int low = 0;
        int high = forwardMeters.length - 1;
        while (high - low > 1) {
            int middle = (low + high) >>> 1;
            if (forwardMeters[middle] <= signedForwardMeters) low = middle;
            else high = middle;
        }
        float alpha = (signedForwardMeters - forwardMeters[low])
            / (forwardMeters[high] - forwardMeters[low]);
        return (low + alpha) * fpsDenominator / fpsNumerator;
    }

    public float getApproachDistanceMeters() {
        return -forwardMeters[0];
    }

    public float getDurationSeconds() {
        return durationSeconds;
    }

    /** First authored descending root-Z crossing after the obstacle plane. */
    public float getLandingSeconds() {
        return landingSeconds;
    }

    public float getObstacleCrossingHeightMeters() {
        float phase = phaseForSignedForwardMeters(0.0f);
        return sample(phase).verticalMeters;
    }

    public String getPayloadSha256() {
        return payloadSha256;
    }

    public String getSourceAnimationSha256() {
        return sourceAnimationSha256;
    }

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
