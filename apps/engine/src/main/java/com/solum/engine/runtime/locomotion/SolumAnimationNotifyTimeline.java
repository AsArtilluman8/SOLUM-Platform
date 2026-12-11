package com.solum.engine.runtime.locomotion;

/**
 * Counts exact UE animation notifies crossed by an absolute clip clock.
 * The owner supplies extracted notify times; this class adds no authored timing.
 */
public final class SolumAnimationNotifyTimeline {
    private String activeClip = "";
    private double previousSeconds;
    private boolean initialized;

    public int advance(
            String clip,
            double durationSeconds,
            double absoluteSeconds,
            boolean looping,
            float[] notifyTimesSeconds) {
        if (clip == null || clip.isEmpty()
                || !Double.isFinite(durationSeconds) || durationSeconds <= 0.0
                || !Double.isFinite(absoluteSeconds) || absoluteSeconds < 0.0
                || notifyTimesSeconds == null) {
            reset();
            return 0;
        }
        validateSchedule(durationSeconds, notifyTimesSeconds);
        if (!initialized || !clip.equals(activeClip)) {
            activeClip = clip;
            previousSeconds = -Math.ulp(1.0f);
            initialized = true;
        } else if (absoluteSeconds < previousSeconds) {
            // A restarted source clip owns a fresh UE notify interval.
            previousSeconds = -Math.ulp(1.0f);
        }
        double current = looping
            ? absoluteSeconds : Math.min(absoluteSeconds, durationSeconds);
        double previous = looping
            ? previousSeconds : Math.min(previousSeconds, durationSeconds);
        int count = looping
            ? countLooping(previous, current, durationSeconds, notifyTimesSeconds)
            : countSingle(previous, current, notifyTimesSeconds);
        previousSeconds = absoluteSeconds;
        return count;
    }

    public void reset() {
        activeClip = "";
        previousSeconds = 0.0;
        initialized = false;
    }

    public String activeClip() {
        return activeClip;
    }

    private static int countSingle(double previous, double current, float[] times) {
        if (current < previous) return 0;
        int count = 0;
        for (float time : times) {
            if (time > previous && time <= current) count++;
        }
        return count;
    }

    private static int countLooping(
            double previous, double current, double duration, float[] times) {
        if (current < previous) return 0;
        long count = 0L;
        for (float time : times) {
            long firstCycle = Math.max(
                0L, (long) Math.floor((previous - time) / duration) + 1L);
            long lastCycle = (long) Math.floor((current - time) / duration);
            if (lastCycle >= firstCycle) count += lastCycle - firstCycle + 1L;
        }
        return count > Integer.MAX_VALUE ? Integer.MAX_VALUE : (int) count;
    }

    private static void validateSchedule(double duration, float[] times) {
        float previous = -1.0f;
        for (float time : times) {
            if (!Float.isFinite(time) || time < 0.0f || time > duration + 1.0e-5
                    || time < previous) {
                throw new IllegalArgumentException("invalid_notify_schedule");
            }
            previous = time;
        }
    }
}
