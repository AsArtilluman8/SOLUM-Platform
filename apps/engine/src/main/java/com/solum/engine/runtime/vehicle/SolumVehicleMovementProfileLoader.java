package com.solum.engine.runtime.vehicle;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** Strict loader for the source-labelled SportsCar mobile adapter profile. */
public final class SolumVehicleMovementProfileLoader {
    private SolumVehicleMovementProfileLoader() {}

    public static SolumVehicleMovementProfile load(AssetManager assets, String path)
            throws Exception {
        JSONObject root = new JSONObject(readUtf8(assets, path));
        if (!"solum.vehicle-movement.v2".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("vehicle_profile_schema_invalid");
        }
        JSONObject source = root.getJSONObject("sourceProfile");
        JSONObject adaptation = root.getJSONObject("solumGameplayProfile");
        return new SolumVehicleMovementProfile(
            root.getString("id"),
            source.getString("vehicle"), adaptation.getString("policy"),
            (float)source.getDouble("dragCoefficient"),
            (float)source.getDouble("airDensityKilogramsPerCubicMeter"),
            (float)source.getDouble("frontalAreaSquareMeters"),
            floats(source.getJSONArray("steeringCurveMph")),
            floats(source.getJSONArray("steeringCurveScale")),
            (float)source.getDouble("gearChangeSeconds"),
            (float)adaptation.getDouble("maximumForwardSpeedMetersPerSecond"),
            (float)adaptation.getDouble("maximumReverseSpeedMetersPerSecond"),
            (float)adaptation.getDouble("maximumDriveAccelerationMetersPerSecondSquared"),
            (float)adaptation.getDouble("brakingMetersPerSecondSquared"),
            (float)adaptation.getDouble("rollingResistanceMetersPerSecondSquared"),
            (float)adaptation.getDouble("inputResponsePerSecond"),
            (float)adaptation.getDouble("steeringResponsePerSecond"),
            (float)adaptation.getDouble("yawRateResponsePerSecond"));
    }

    private static float[] floats(JSONArray values) throws Exception {
        float[] result = new float[values.length()];
        for (int index = 0; index < result.length; index++) {
            result[index] = (float)values.getDouble(index);
        }
        return result;
    }

    private static String readUtf8(AssetManager assets, String path) throws Exception {
        try (InputStream stream = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int read; (read = stream.read(buffer)) >= 0;) output.write(buffer, 0, read);
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
