package com.solum.engine.environment.p63;

import java.nio.ByteBuffer;
import java.util.Locale;

/** Pure reducer for QA-only RGBA FLOAT readback from Cloud RGBA16F targets. */
public final class SolumCloudPassMetrics {
    private static final float OCCUPIED_EPSILON = 1.0e-5f;

    private SolumCloudPassMetrics() { }

    public static final class Result {
        public final int width;
        public final int height;
        public final float[] minimum;
        public final float[] mean;
        public final float[] maximum;
        public final float occupiedFraction;
        public final int nanCount;
        public final int infiniteCount;
        public final float[] center;

        Result(
                int width,
                int height,
                float[] minimum,
                float[] mean,
                float[] maximum,
                float occupiedFraction,
                int nanCount,
                int infiniteCount,
                float[] center) {
            this.width = width;
            this.height = height;
            this.minimum = minimum;
            this.mean = mean;
            this.maximum = maximum;
            this.occupiedFraction = occupiedFraction;
            this.nanCount = nanCount;
            this.infiniteCount = infiniteCount;
            this.center = center;
        }

        public boolean hasNonFinite() {
            return nanCount > 0 || infiniteCount > 0;
        }

        public String compact() {
            return String.format(Locale.US,
                "size=%dx%d format=RGBA16F_read_as_RGBA_FLOAT"
                    + " min=%.7g/%.7g/%.7g/%.7g"
                    + " mean=%.7g/%.7g/%.7g/%.7g"
                    + " max=%.7g/%.7g/%.7g/%.7g"
                    + " center=%.7g/%.7g/%.7g/%.7g"
                    + " occupied=%.7g nan=%d inf=%d",
                width, height,
                minimum[0], minimum[1], minimum[2], minimum[3],
                mean[0], mean[1], mean[2], mean[3],
                maximum[0], maximum[1], maximum[2], maximum[3],
                center[0], center[1], center[2], center[3],
                occupiedFraction, nanCount, infiniteCount);
        }
    }

    public static Result analyzeRgbaFloat(
            ByteBuffer pixels, int width, int height) {
        int pixelCount = width * height;
        int byteCount = pixelCount * 4 * Float.BYTES;
        if (width <= 0 || height <= 0 || pixels == null
                || pixels.capacity() < byteCount) {
            throw new IllegalArgumentException("cloud_float_readback_bounds");
        }
        float[] minimum = {
            Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY,
            Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY
        };
        float[] maximum = {
            Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY,
            Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY
        };
        double[] sum = new double[4];
        int[] finiteCount = new int[4];
        int occupied = 0;
        int nanCount = 0;
        int infiniteCount = 0;
        for (int pixel = 0; pixel < pixelCount; pixel++) {
            int base = pixel * 4 * Float.BYTES;
            float alpha = pixels.getFloat(base + 3 * Float.BYTES);
            if (Float.isFinite(alpha) && alpha > OCCUPIED_EPSILON) {
                occupied++;
            }
            for (int channel = 0; channel < 4; channel++) {
                float value = pixels.getFloat(base + channel * Float.BYTES);
                if (Float.isNaN(value)) {
                    nanCount++;
                    continue;
                }
                if (Float.isInfinite(value)) {
                    infiniteCount++;
                    continue;
                }
                minimum[channel] = Math.min(minimum[channel], value);
                maximum[channel] = Math.max(maximum[channel], value);
                sum[channel] += value;
                finiteCount[channel]++;
            }
        }
        float[] mean = new float[4];
        for (int channel = 0; channel < 4; channel++) {
            if (finiteCount[channel] == 0) {
                minimum[channel] = Float.NaN;
                maximum[channel] = Float.NaN;
                mean[channel] = Float.NaN;
            } else {
                mean[channel] = (float)(sum[channel] / finiteCount[channel]);
            }
        }
        int centerPixel = (height / 2 * width) + width / 2;
        int centerBase = centerPixel * 4 * Float.BYTES;
        float[] center = {
            pixels.getFloat(centerBase),
            pixels.getFloat(centerBase + Float.BYTES),
            pixels.getFloat(centerBase + 2 * Float.BYTES),
            pixels.getFloat(centerBase + 3 * Float.BYTES)
        };
        return new Result(
            width, height, minimum, mean, maximum,
            occupied / (float)pixelCount, nanCount, infiniteCount, center);
    }
}
