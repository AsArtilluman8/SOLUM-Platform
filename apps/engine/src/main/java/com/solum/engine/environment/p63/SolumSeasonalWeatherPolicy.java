package com.solum.engine.environment.p63;

import java.util.Calendar;
import java.util.TimeZone;

/**
 * Source-only deterministic climate metadata with a neutral weather fallback.
 *
 * <p>No device location or account data is read. The explicit climate profile is the terrain /
 * climate proxy, while the UTC calendar supplies only month and day-of-year.</p>
 */
public final class SolumSeasonalWeatherPolicy {
    public static final String TEMPERATE_NORTH = "Temperate North";
    public static final String TEMPERATE_SOUTH = "Temperate South";
    public static final String ARID = "Arid";
    public static final String COLD = "Cold";
    public static final String TROPICAL = "Tropical";

    public static final class Decision {
        public final String presetId;
        public final String season;
        public final String profile;
        public final float transitionSeconds;
        public final float holdSeconds;
        public final String evidence;

        Decision(String presetId, String season, String profile, float transitionSeconds,
                 float holdSeconds, String evidence) {
            this.presetId = presetId;
            this.season = season;
            this.profile = profile;
            this.transitionSeconds = transitionSeconds;
            this.holdSeconds = holdSeconds;
            this.evidence = evidence;
        }
    }

    private final int packageSeed;

    public SolumSeasonalWeatherPolicy(int packageSeed) {
        this.packageSeed = packageSeed == 0 ? 1 : packageSeed;
    }

    public Decision decide(String requestedProfile, int decisionIndex) {
        return decide(requestedProfile, decisionIndex,
            Calendar.getInstance(TimeZone.getTimeZone("UTC")));
    }

    Decision decide(String requestedProfile, int decisionIndex, Calendar calendar) {
        String profile = sanitizeProfile(requestedProfile);
        String season = season(calendar.get(Calendar.MONTH), TEMPERATE_SOUTH.equals(profile));
        String[] candidates = candidates(profile, season);
        int state = mix(packageSeed, calendar.get(Calendar.YEAR),
            calendar.get(Calendar.DAY_OF_YEAR), decisionIndex);
        int selected = positive(xorshift(state)) % candidates.length;
        float transition = 10.0f + unit(xorshift(state ^ 0x51f2a57d)) * 14.0f;
        float hold = 120.0f + unit(xorshift(state ^ 0x3c6ef372)) * 180.0f;
        return new Decision(candidates[selected], season, profile, transition, hold,
            "SOLUM_PUBLIC_CLEAR_WEATHER");
    }

    public static String sanitizeProfile(String value) {
        if (TEMPERATE_SOUTH.equals(value) || ARID.equals(value)
                || COLD.equals(value) || TROPICAL.equals(value)) return value;
        return TEMPERATE_NORTH;
    }

    private static String season(int zeroBasedMonth, boolean southernHemisphere) {
        int month = Math.max(0, Math.min(11, zeroBasedMonth));
        if (southernHemisphere) month = (month + 6) % 12;
        if (month == Calendar.DECEMBER || month <= Calendar.FEBRUARY) return "Winter";
        if (month <= Calendar.MAY) return "Spring";
        if (month <= Calendar.AUGUST) return "Summer";
        return "Autumn";
    }

    private static String[] candidates(String profile, String season) {
        // TODO: choose from an authored SOLUM weather catalog when one is registered.
        return new String[] {"Clear_Skies"};
    }

    private static int mix(int seed, int year, int day, int decisionIndex) {
        int value = seed ^ year * 0x45d9f3b ^ day * 0x119de1f3 ^ decisionIndex * 0x27d4eb2d;
        return xorshift(value == 0 ? 1 : value);
    }

    private static int xorshift(int value) {
        value ^= value << 13;
        value ^= value >>> 17;
        value ^= value << 5;
        return value;
    }

    private static int positive(int value) {
        return value == Integer.MIN_VALUE ? 0 : Math.abs(value);
    }

    private static float unit(int value) {
        return (positive(value) & 0x00ffffff) / 16777216.0f;
    }
}
