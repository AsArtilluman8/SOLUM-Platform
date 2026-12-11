package com.solum.engine.runtime.vehicle;

/** Immutable source truth plus a separately labelled SOLUM test-district gameplay profile. */
public final class SolumVehicleMovementProfile {
    public final String id;
    public final String sourceVehicle;
    public final String gameplayPolicy;
    public final float dragCoefficient;
    public final float airDensityKilogramsPerCubicMeter;
    public final float frontalAreaSquareMeters;
    public final float[] steeringCurveMph;
    public final float[] steeringCurveScale;
    public final float gearChangeSeconds;
    public final float maximumForwardSpeedMetersPerSecond;
    public final float maximumReverseSpeedMetersPerSecond;
    public final float maximumDriveAccelerationMetersPerSecondSquared;
    public final float brakingMetersPerSecondSquared;
    public final float rollingResistanceMetersPerSecondSquared;
    public final float inputResponsePerSecond;
    public final float steeringResponsePerSecond;
    public final float yawRateResponsePerSecond;

    public SolumVehicleMovementProfile(
            String id, String sourceVehicle, String gameplayPolicy,
            float dragCoefficient,
            float airDensityKilogramsPerCubicMeter, float frontalAreaSquareMeters,
            float[] steeringCurveMph, float[] steeringCurveScale, float gearChangeSeconds,
            float maximumForwardSpeedMetersPerSecond,
            float maximumReverseSpeedMetersPerSecond,
            float maximumDriveAccelerationMetersPerSecondSquared,
            float brakingMetersPerSecondSquared,
            float rollingResistanceMetersPerSecondSquared,
            float inputResponsePerSecond, float steeringResponsePerSecond,
            float yawRateResponsePerSecond) {
        if (id == null || id.trim().isEmpty() || sourceVehicle == null
                || sourceVehicle.trim().isEmpty() || gameplayPolicy == null
                || gameplayPolicy.trim().isEmpty()) {
            throw new IllegalArgumentException("vehicle_profile_id_missing");
        }
        if (steeringCurveMph == null || steeringCurveScale == null
                || steeringCurveMph.length != steeringCurveScale.length
                || steeringCurveMph.length < 2) {
            throw new IllegalArgumentException("vehicle_steering_curve_invalid");
        }
        float previous = -1.0f;
        for (int index = 0; index < steeringCurveMph.length; index++) {
            if (!Float.isFinite(steeringCurveMph[index])
                    || !Float.isFinite(steeringCurveScale[index])
                    || steeringCurveMph[index] <= previous
                    || steeringCurveScale[index] <= 0.0f
                    || steeringCurveScale[index] > 1.0f) {
                throw new IllegalArgumentException("vehicle_steering_curve_value_invalid");
            }
            previous = steeringCurveMph[index];
        }
        float[] positive = {
            dragCoefficient, airDensityKilogramsPerCubicMeter, frontalAreaSquareMeters,
            gearChangeSeconds,
            maximumForwardSpeedMetersPerSecond, maximumReverseSpeedMetersPerSecond,
            maximumDriveAccelerationMetersPerSecondSquared,
            brakingMetersPerSecondSquared,
            rollingResistanceMetersPerSecondSquared,
            inputResponsePerSecond, steeringResponsePerSecond, yawRateResponsePerSecond,
        };
        for (float value : positive) {
            if (!Float.isFinite(value) || value <= 0.0f) {
                throw new IllegalArgumentException("vehicle_profile_value_invalid");
            }
        }
        this.id = id;
        this.sourceVehicle = sourceVehicle;
        this.gameplayPolicy = gameplayPolicy;
        this.dragCoefficient = dragCoefficient;
        this.airDensityKilogramsPerCubicMeter = airDensityKilogramsPerCubicMeter;
        this.frontalAreaSquareMeters = frontalAreaSquareMeters;
        this.steeringCurveMph = steeringCurveMph.clone();
        this.steeringCurveScale = steeringCurveScale.clone();
        this.gearChangeSeconds = gearChangeSeconds;
        this.maximumForwardSpeedMetersPerSecond = maximumForwardSpeedMetersPerSecond;
        this.maximumReverseSpeedMetersPerSecond = maximumReverseSpeedMetersPerSecond;
        this.maximumDriveAccelerationMetersPerSecondSquared =
            maximumDriveAccelerationMetersPerSecondSquared;
        this.brakingMetersPerSecondSquared = brakingMetersPerSecondSquared;
        this.rollingResistanceMetersPerSecondSquared = rollingResistanceMetersPerSecondSquared;
        this.inputResponsePerSecond = inputResponsePerSecond;
        this.steeringResponsePerSecond = steeringResponsePerSecond;
        this.yawRateResponsePerSecond = yawRateResponsePerSecond;
    }

    public float steeringScale(float absoluteSpeedMetersPerSecond) {
        float mph = Math.abs(absoluteSpeedMetersPerSecond) * 2.2369363f;
        for (int index = 1; index < steeringCurveMph.length; index++) {
            if (mph <= steeringCurveMph[index]) {
                float alpha = (mph - steeringCurveMph[index - 1])
                    / (steeringCurveMph[index] - steeringCurveMph[index - 1]);
                alpha = Math.max(0.0f, Math.min(1.0f, alpha));
                return steeringCurveScale[index - 1]
                    + (steeringCurveScale[index] - steeringCurveScale[index - 1]) * alpha;
            }
        }
        return steeringCurveScale[steeringCurveScale.length - 1];
    }

    public static SolumVehicleMovementProfile fallback() {
        return new SolumVehicleMovementProfile(
            "uls_sportscar_source_plus_solum_district_v2",
            "BP_PAWN_Car", "SOLUM_DISTRICT_SAFE_MOBILE_GAMEPLAY_V1",
            0.31f, 1.225f, 2.0f,
            new float[] { 0.0f, 20.0f, 60.0f, 120.0f },
            new float[] { 1.0f, 0.8f, 0.4f, 0.3f },
            0.2f,
            18.0f, 6.0f, 5.5f, 9.0f, 0.45f, 5.0f, 5.0f, 7.0f);
    }
}
