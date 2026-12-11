package com.solum.engine.environment.p63;

/**
 * Exact default tiling-stars controls and scalar formulas from the verified UDS Stars slice.
 *
 * <p>The UV time domain, runtime Blueprint overrides and public control ranges are exact. SOLUM
 * does not yet reproduce UDS real-star astronomy, Combined Night Brightness, local overcast,
 * camera atmosphere density or UE material-quality switches. The exact shared cached Night Filter
 * writer is consumed independently of those remaining boundaries.</p>
 */
public final class SolumUdsStarValues {
    public static final String CONTROL_CONTRACT_STATUS =
        "VERIFIED_UDS_STAR_DEFAULT_CONTROLS_RANGES_AND_TILING_UV_TIME_DOMAIN";
    public static final String RUNTIME_STATUS =
        "PARTIAL_UDS_STARS_EXACT_NIGHT_FILTER_FILAMENT_CLOUD_QUALITY_ADAPTATION";
    public static final String SOURCE_CONTRACT_SHA256 =
        "edba6f681ebffba4c29521827b51032d62c061ed7a1cb1fed52bcd114fc4f2fd";

    public static final float DEFAULT_INTENSITY = 0.75f;
    public static final float DEFAULT_DAYTIME_INTENSITY = 0.0f;
    public static final float DEFAULT_TILING = 2.5f;
    public static final float DEFAULT_SPEED = 0.03f;
    public static final float DEFAULT_PHASE = 0.0f;
    public static final float DEFAULT_TWINKLE_AMOUNT = 0.3f;
    public static final float DEFAULT_TWINKLE_SPEED = 1.0f;
    public static final float DEFAULT_COLOR_R = 0.484375f;
    public static final float DEFAULT_COLOR_G = 0.6390619874f;
    public static final float DEFAULT_COLOR_B = 1.0f;
    public static final float NIGHT_INTENSITY_SCALE = 0.62f;

    private SolumUdsStarValues() { }

    public static final class Input {
        public float intensity = DEFAULT_INTENSITY;
        public float daytimeIntensity = DEFAULT_DAYTIME_INTENSITY;
        public float tiling = DEFAULT_TILING;
        public float speed = DEFAULT_SPEED;
        public float phase = DEFAULT_PHASE;
        public float twinkleAmount = DEFAULT_TWINKLE_AMOUNT;
        public float twinkleSpeed = DEFAULT_TWINKLE_SPEED;
        public final float[] color = {
            DEFAULT_COLOR_R, DEFAULT_COLOR_G, DEFAULT_COLOR_B
        };
        public float sunYawDegrees;
        public float actorYawDegrees;
        public float northYawDegrees;
        public boolean simulateRealSun;
        public boolean simulateRealStars;
        public float cachedNightFilter;
    }

    public static final class Output {
        public float intensity;
        public float daytimeIntensity;
        public float tiling;
        public float speed;
        public float phase;
        public float twinkleAmount;
        public float twinkleSpeed;
        public float twinkleFloor;
        public float twinkleStrength;
        public float twinklePannerSpeed;
        public float sunAngleTurns;
        public float cachedNightFilter;
        public float defaultNightIntensity;
        public final float[] color = new float[3];
        public String controlStatus = "NOT_EVALUATED";
        public String runtimeStatus = "NOT_EVALUATED";
    }

    public static Output evaluate(Input rawInput) {
        Output output = new Output();
        evaluate(rawInput, output);
        return output;
    }

    public static void evaluate(Input rawInput, Output output) {
        if (output == null) throw new IllegalArgumentException("star_output_missing");
        Input input = rawInput == null ? new Input() : rawInput;

        output.intensity = finiteClamp(
            input.intensity, 0.0f, 8.0f, DEFAULT_INTENSITY);
        output.daytimeIntensity = finiteClamp(
            input.daytimeIntensity, 0.0f, 5.0f, DEFAULT_DAYTIME_INTENSITY);
        output.tiling = finiteClamp(input.tiling, 1.0f, 10.0f, DEFAULT_TILING);
        // UDS serializes no UI/clamp range for Speed or Phase. Preserve every finite value and
        // reject only non-finite state instead of inventing a range.
        output.speed = finite(input.speed, DEFAULT_SPEED);
        output.phase = finite(input.phase, DEFAULT_PHASE);
        output.twinkleAmount = finiteClamp(
            input.twinkleAmount, 0.0f, 1.0f, DEFAULT_TWINKLE_AMOUNT);
        output.twinkleSpeed = finiteClamp(
            input.twinkleSpeed, 0.0f, 2.0f, DEFAULT_TWINKLE_SPEED);
        output.twinkleFloor = Math.max(1.0f - output.twinkleAmount, 0.0f);
        output.twinkleStrength = output.twinkleAmount * 5.0f;
        output.twinklePannerSpeed = output.twinkleSpeed / 40.0f;

        float orientationYaw = input.simulateRealSun
            ? finite(input.northYawDegrees, 0.0f)
            : finite(input.sunYawDegrees, 0.0f);
        output.sunAngleTurns =
            (orientationYaw + finite(input.actorYawDegrees, 0.0f)) / 360.0f;
        output.cachedNightFilter = finiteClamp(
            input.cachedNightFilter, 0.0f, 1.0f, 0.0f);

        output.color[0] = finite(input.color[0], DEFAULT_COLOR_R);
        output.color[1] = finite(input.color[1], DEFAULT_COLOR_G);
        output.color[2] = finite(input.color[2], DEFAULT_COLOR_B);
        // At source-default sea-level night with no local overcast/light pollution the exact
        // Current Stars Color graph reduces to StarsIntensity * .62.
        output.defaultNightIntensity = output.intensity * NIGHT_INTENSITY_SCALE;

        output.controlStatus = CONTROL_CONTRACT_STATUS;
        output.runtimeStatus = input.simulateRealStars
            ? "NOT_IMPLEMENTED_UDS_REAL_STAR_ASTRONOMY_FAIL_CLOSED"
            : RUNTIME_STATUS;
    }

    private static float finiteClamp(float value, float min, float max, float fallback) {
        return Float.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }
}
