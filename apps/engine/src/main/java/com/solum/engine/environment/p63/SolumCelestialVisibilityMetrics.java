package com.solum.engine.environment.p63;

import java.nio.ByteBuffer;

/**
 * Pure CPU analysis for the explicit QA readback of the GPU celestial blocker mask.
 *
 * <p>The runtime pass remains GPU-owned. Keeping the small readback reducer independent from
 * Android and Filament makes the empty, full and partial blocker semantics deterministic and
 * testable without claiming that a CPU fixture proves target-device rendering.</p>
 */
public final class SolumCelestialVisibilityMetrics {
    private SolumCelestialVisibilityMetrics() { }

    public static final class Result {
        public final float alphaMin;
        public final float alphaMean;
        public final float alphaMax;
        public final float blockedFraction;

        Result(
                float alphaMin,
                float alphaMean,
                float alphaMax,
                float blockedFraction) {
            this.alphaMin = alphaMin;
            this.alphaMean = alphaMean;
            this.alphaMax = alphaMax;
            this.blockedFraction = blockedFraction;
        }
    }

    public static Result analyzeRgba8(
            ByteBuffer pixels, int width, int height) {
        int pixelCount = width * height;
        if (width <= 0 || height <= 0 || pixels == null
                || pixels.capacity() < pixelCount * 4) {
            throw new IllegalArgumentException("visibility_readback_bounds");
        }
        long alphaSum = 0L;
        int alphaMin = 255;
        int alphaMax = 0;
        int blocked = 0;
        for (int index = 0; index < pixelCount; index++) {
            int alpha = pixels.get(index * 4 + 3) & 0xff;
            alphaMin = Math.min(alphaMin, alpha);
            alphaMax = Math.max(alphaMax, alpha);
            alphaSum += alpha;
            if (alpha > 1) blocked++;
        }
        return new Result(
            alphaMin / 255.0f,
            alphaSum / (255.0f * pixelCount),
            alphaMax / 255.0f,
            blocked / (float)pixelCount);
    }
}
