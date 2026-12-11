package com.solum.engine.environment.p63;

public final class SolumEnvironmentLightingState {
    public final float[] sunDirection = {0.0f, -1.0f, 0.0f};
    public final float[] moonDirection = {0.0f, 1.0f, 0.0f};
    public final float[] sunVisualDirection = {0.0f, 1.0f, 0.0f};
    public final float[] moonVisualDirection = {0.0f, -1.0f, 0.0f};
    public final float[] sunVisualPosition = {0.0f, 0.0f, 0.0f};
    public final float[] moonVisualPosition = {0.0f, 0.0f, 0.0f};
    public final float[] sunColor = {1.0f, 0.96f, 0.9f};
    public final float[] sunDiskColor = {1.0f, 1.0f, 1.0f, 1.0f};
    public final float[] moonColor = {0.446f, 0.557f, 0.865f};
    public float sunElevation;
    public float moonElevation;
    public float sunElevationDegrees;
    public float sunAzimuthDegrees;
    public float sunTimeInRange;
    public float sunTimeCycleDegrees;
    public float sunExtendDawnDuskZ = 1.0f;
    public float moonElevationDegrees;
    public float moonAzimuthDegrees;
    public float moonTimeCycleDegrees;
    public boolean sunAboveHorizon;
    public boolean moonAboveHorizon;
    public float sunLux;
    public float moonLux;
    public float sunDiskBrightness;
    public float sunRadiusRadians;
    public float sunSoftness = SolumCelestialControlState.UDS_DEFAULT_SUN_SOFTNESS;
    /** Exact UDS Sun_Highlight_Intensity curve value at the current sun height. */
    public float sunHighlightIntensity = 50.0f;
    /** Exact UDS Sun_Highlight_Radius curve value at the current sun height. */
    public float sunHighlightRadius = 0.3f;
    /** Exact UDS Shine_Intensity curve value at the current sun height. */
    public float shineIntensity = 1.0f;
    public float sunHeight;
    public float sunDirectionalBalance = 1.0f;
    public float moonDiskBrightness;
    public float moonPhase = 1.0f;
    public float moonLitPercent = 1.0f;
    public float moonPhaseLightMultiplier = 1.0f;
    public float moonScaleRadiansUds;
    public float moonCombinedNightBrightness = 1.0f;
    public float moonUnfilteredLightIntensity;
    public float moonMaterialIntensity;
    public float moonEffectiveIllumination;
    public final float[] moonAlignmentUe = {0.0f, 0.0f, 0.0f};
    public final float[] moonXAxisFilament = {1.0f, 0.0f, 0.0f};
    public final float[] moonPhaseVectorUe = {0.0f, -1.0f, 0.0f};
    public String moonTrajectorySource = "SOLUM_LEGACY_LUNAR_ORBIT";
    public String moonTrajectoryStatus = "APPROXIMATION";
    public String moonValuesSource = "SOLUM_LEGACY_MOON_VALUES";
    public String moonValuesStatus = "NOT_EVALUATED";
    public boolean moonCastsShadows = true;
    public boolean moonLightingChannel0 = true;
    public boolean moonLightingChannel1;
    public boolean moonLightingChannel2;
    public float starVisibility;
    public float ambientIntensity;
    public float exposure = 1.0f;
    public float lightningLumens;
    public String iblSlot = "day";
    public float iblBlend = 1.0f;
    public long iblRevision;
    public String sunTrajectorySource = "SOLUM_LEGACY_SOLAR_ORBIT";
    public String sunTrajectoryStatus = "APPROXIMATION";
    public String sunValuesSource = "SOLUM_LEGACY_SUN_VALUES";
    public String sunValuesStatus = "APPROXIMATION";
    /** Selected atmosphere branch consumed by the exact UDS Sun evaluator. */
    public String sunAtmosphereMode = "PENDING";
    /** Selected atmosphere branch consumed by the exact UDS Moon evaluator. */
    public String moonAtmosphereMode = "PENDING";
}
