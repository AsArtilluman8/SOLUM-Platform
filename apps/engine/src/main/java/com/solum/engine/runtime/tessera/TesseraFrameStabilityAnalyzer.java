package com.solum.engine.runtime.tessera;

import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Dense final-output comparison performed only after the performance interval. */
public final class TesseraFrameStabilityAnalyzer {
    public static final int GRID_COLUMNS = 192;
    public static final int GRID_ROWS = 288;
    public static final int REQUIRED_FRAMES = 4;

    private final List<int[]> frames = new ArrayList<>();
    private final List<String> hashes = new ArrayList<>();
    private int changedSamples;
    private long absoluteRgbDelta;
    private int maximumChannelDelta;
    private int comparedSamples;
    private int[] fullTruthFrame;
    private String fullTruthHash = "NOT_CAPTURED";
    private int spatialChangedSamples;
    private long spatialAbsoluteRgbDelta;
    private int spatialMaximumChannelDelta;

    public void reset() {
        frames.clear();
        hashes.clear();
        changedSamples = 0;
        absoluteRgbDelta = 0L;
        maximumChannelDelta = 0;
        comparedSamples = 0;
        fullTruthFrame = null;
        fullTruthHash = "NOT_CAPTURED";
        spatialChangedSamples = 0;
        spatialAbsoluteRgbDelta = 0L;
        spatialMaximumChannelDelta = 0;
    }

    public void addFrame(int[] argbSamples) {
        if (argbSamples == null
                || argbSamples.length != GRID_COLUMNS * GRID_ROWS) {
            throw new IllegalArgumentException("tessera_stability_grid_size_mismatch");
        }
        int[] copy = argbSamples.clone();
        if (!frames.isEmpty()) compare(frames.get(frames.size() - 1), copy);
        frames.add(copy);
        hashes.add(hash(copy));
    }

    public int frameCount() { return frames.size(); }

    public boolean isComplete() { return frameCount() >= REQUIRED_FRAMES; }

    public List<String> frameHashes() {
        return Collections.unmodifiableList(new ArrayList<>(hashes));
    }

    public int comparedSamples() { return comparedSamples; }

    public int changedSamples() { return changedSamples; }

    public double meanAbsoluteRgbDelta() {
        return comparedSamples == 0
            ? Double.NaN : absoluteRgbDelta / (comparedSamples * 3.0);
    }

    public int maximumChannelDelta() { return maximumChannelDelta; }

    public void setFullTruthFrame(int[] argbSamples) {
        if (argbSamples == null
                || argbSamples.length != GRID_COLUMNS * GRID_ROWS) {
            throw new IllegalArgumentException("tessera_full_truth_grid_size_mismatch");
        }
        fullTruthFrame = argbSamples.clone();
        fullTruthHash = hash(fullTruthFrame);
        spatialChangedSamples = 0;
        spatialAbsoluteRgbDelta = 0L;
        spatialMaximumChannelDelta = 0;
        if (!frames.isEmpty()) {
            compareSpatial(frames.get(frames.size() - 1), fullTruthFrame);
        }
    }

    public boolean hasFullTruthFrame() { return fullTruthFrame != null; }

    public String fullTruthHash() { return fullTruthHash; }

    public int spatialChangedSamples() { return spatialChangedSamples; }

    public double spatialMeanAbsoluteRgbDelta() {
        int samples = GRID_COLUMNS * GRID_ROWS;
        return fullTruthFrame == null || samples <= 0
            ? Double.NaN : spatialAbsoluteRgbDelta / (samples * 3.0);
    }

    public int spatialMaximumChannelDelta() { return spatialMaximumChannelDelta; }

    public String status() {
        return !isComplete() || !hasFullTruthFrame()
            ? "INCOMPLETE"
            : changedSamples > 0
                ? "TEMPORAL_SHIMMER"
                : spatialChangedSamples > 0
                    ? "STABLE_SPATIAL_ALIASING"
                    : "INCONCLUSIVE";
    }

    private void compare(int[] previous, int[] current) {
        for (int index = 0; index < previous.length; index++) {
            int left = previous[index];
            int right = current[index];
            int red = Math.abs(((left >> 16) & 0xff) - ((right >> 16) & 0xff));
            int green = Math.abs(((left >> 8) & 0xff) - ((right >> 8) & 0xff));
            int blue = Math.abs((left & 0xff) - (right & 0xff));
            if (red != 0 || green != 0 || blue != 0) changedSamples++;
            absoluteRgbDelta += red + green + blue;
            maximumChannelDelta = Math.max(maximumChannelDelta,
                Math.max(red, Math.max(green, blue)));
            comparedSamples++;
        }
    }

    private void compareSpatial(int[] currentV2, int[] fullTruth) {
        for (int index = 0; index < currentV2.length; index++) {
            int left = currentV2[index];
            int right = fullTruth[index];
            int red = Math.abs(((left >> 16) & 0xff) - ((right >> 16) & 0xff));
            int green = Math.abs(((left >> 8) & 0xff) - ((right >> 8) & 0xff));
            int blue = Math.abs((left & 0xff) - (right & 0xff));
            if (red != 0 || green != 0 || blue != 0) spatialChangedSamples++;
            spatialAbsoluteRgbDelta += red + green + blue;
            spatialMaximumChannelDelta = Math.max(spatialMaximumChannelDelta,
                Math.max(red, Math.max(green, blue)));
        }
    }

    private static String hash(int[] values) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            for (int value : values) {
                digest.update((byte)(value >>> 24));
                digest.update((byte)(value >>> 16));
                digest.update((byte)(value >>> 8));
                digest.update((byte)value);
            }
            StringBuilder output = new StringBuilder(64);
            for (byte value : digest.digest()) {
                output.append(String.format(java.util.Locale.US, "%02x", value & 0xff));
            }
            return output.toString();
        } catch (Throwable error) {
            return "HASH_UNAVAILABLE_" + error.getClass().getSimpleName();
        }
    }
}
