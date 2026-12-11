package com.solum.engine.environment.p63;

/** Source-only compatibility for the historical moon bridge, with no imported preset data. */
public final class SolumUdsMoonValues {
    public static final String CONTRACT_STATUS = "SOLUM_PUBLIC_MOON_FALLBACK";
    public static final String CLEAR_RUNTIME_STATUS = CONTRACT_STATUS;
    public static final String CLOUD_RUNTIME_STATUS = CONTRACT_STATUS;
    public static final String MANUAL_ANGLE_RUNTIME_STATUS = CONTRACT_STATUS;
    public static final double LUNAR_CYCLE_DAYS = 29.53;
    public static final double DEFAULT_HORIZON_RADIUS_SCALE = 1;
    public static final double DEFAULT_MOON_LIGHT_INTENSITY = 0;
    public static final double DEFAULT_MOON_TEXTURE_INTENSITY_DAY = 0;
    public static final double DEFAULT_MOON_TEXTURE_INTENSITY_NIGHT = 0;
    public static final double DEFAULT_MOON_PHASE_CONTRAST = 1;
    public static final double DEFAULT_DARK_SIDE_BRIGHTNESS = 0;
    public static final double NEW_MOON_LIGHT_BRIGHTNESS = 0;

    public static final class Inputs {
        public double cachedMoonVectorZ, cachedSunVectorZ, moonPhaseDays, moonScaleDegrees;
        public double scaleMoonRadiusNearHorizon, moonLightIntensity, moonTextureIntensityDay;
        public double moonTextureIntensityNight, newMoonLightBrightness, eclipsePercent, moonsCloudMask;
        public double nightBrightness, extraNightBrightnessWhenCloudy, localOvercast01;
        public double scaledDirectionalBalance, cachedDirectionalLightDimming;
        public double cachedDirectionalInscatteringMultiplier, cachedInvertedGlobalOcclusion;
        public double moonLightIntensityMultiplierInInteriors, saturation;
        public boolean renderMoon, renderMoonPhases, usingSkyAtmosphere, usingSpaceMode;
        public final float[] moonLightColor = {1, 1, 1, 1};
        public final float[] moonMaterialColor = {1, 1, 1, 1};
    }

    public static final class Output {
        public float phaseAngleDegrees, moonLitPercent, phaseLightMultiplier, currentMoonScaleRadians;
        public float combinedNightBrightness, unfilteredMoonLightIntensity, filteredMoonLightIntensity;
        public float currentMoonMaterialIntensity, moonEffectiveIllumination;
        public final float[] currentMoonPhaseVectorUe = new float[3];
        public final float[] currentMoonLightColor = {1, 1, 1, 1};
        public final float[] currentMoonMaterialColor = {1, 1, 1, 1};
        public String formulaStatus = CONTRACT_STATUS;
    }

    private SolumUdsMoonValues() {}

    private static double turn(double degrees) {
        return Double.isFinite(degrees) ? ((degrees % 360) + 360) % 360 : 0;
    }

    public static float phaseAngleDegrees(double days) {
        return (float) turn(days * 360 / LUNAR_CYCLE_DAYS);
    }

    public static float phaseDaysFromManualAngle(float degrees) {
        return (float) (turn(degrees) * LUNAR_CYCLE_DAYS / 360);
    }

    public static float currentMoonLitPercent(double days, boolean visible, boolean phases) {
        if (!visible) return 0;
        return phases ? (float) ((1 - Math.cos(Math.toRadians(phaseAngleDegrees(days)))) / 2) : 1;
    }

    public static float phaseLightMultiplier(float lit, boolean phases, double floor) {
        return phases ? (float) Math.min(1, Math.max(0, Math.max(lit, floor))) : 1;
    }

    public static void evaluate(Inputs in, Output out) {
        out.phaseAngleDegrees = phaseAngleDegrees(in.moonPhaseDays);
        out.moonLitPercent = currentMoonLitPercent(in.moonPhaseDays, in.renderMoon, in.renderMoonPhases);
        out.phaseLightMultiplier = phaseLightMultiplier(out.moonLitPercent, in.renderMoonPhases, 0);
        out.currentMoonScaleRadians = (float) Math.toRadians(0.5);
        out.combinedNightBrightness = 0;
        out.unfilteredMoonLightIntensity = 0;
        out.filteredMoonLightIntensity = 0;
        out.currentMoonMaterialIntensity = 0;
        out.moonEffectiveIllumination = 0;
        // TODO: wire a SOLUM-authored moon lighting profile; do not activate private defaults.
        out.formulaStatus = CONTRACT_STATUS;
    }
}
