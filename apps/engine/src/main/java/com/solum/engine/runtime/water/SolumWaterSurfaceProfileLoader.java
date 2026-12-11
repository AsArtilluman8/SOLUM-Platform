package com.solum.engine.runtime.water;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Strict hash-gated loader for the generated Character Water profile. */
public final class SolumWaterSurfaceProfileLoader {
    private SolumWaterSurfaceProfileLoader() {}

    public static SolumWaterSurfaceProfile load(
            AssetManager assets, String path, String expectedSha256) throws Exception {
        if (assets == null) throw new IllegalArgumentException("water_assets_missing");
        byte[] payload = read(assets, path);
        String actual = sha256(payload);
        if (expectedSha256 == null || !actual.equals(expectedSha256)) {
            throw new IllegalArgumentException("water_profile_sha256_mismatch_" + actual);
        }
        JSONObject root = new JSONObject(new String(payload, StandardCharsets.UTF_8));
        if (!"solum.character.water_surface/v1".equals(root.optString("schema"))
                || !"VERIFIED_VISIBLE_BOUNDED_WATERBODY_GLTF_PBR_MORPH_READY".equals(
                    root.optString("status"))) {
            throw new IllegalArgumentException("water_profile_identity_invalid");
        }
        JSONObject bounds = root.getJSONObject("bounds");
        JSONObject wave = root.getJSONObject("wave");
        JSONObject presentation = root.getJSONObject("presentation");
        JSONObject runtime = root.getJSONObject("runtime");
        return new SolumWaterSurfaceProfile(
            root.getString("id"),
            number(bounds, "minX"), number(bounds, "maxX"),
            number(bounds, "minZ"), number(bounds, "maxZ"),
            number(root, "baseSurfaceY"),
            number(wave, "amplitudeMeters"),
            number(wave, "cyclesX"), number(wave, "cyclesZ"),
            number(wave, "speedA"), number(wave, "speedB"),
            presentation.getInt("gridSegments"),
            vector3(presentation.getJSONArray("shallowLinearRgb")),
            vector3(presentation.getJSONArray("deepLinearRgb")),
            number(presentation, "shallowOpacity"),
            number(presentation, "deepOpacity"),
            presentation.getString("alphaMode"),
            presentation.getBoolean("doubleSided"),
            presentation.getBoolean("depthWrite"),
            presentation.getBoolean("depthTest"),
            presentation.getString("transparentSortPolicy"),
            presentation.getInt("morphTargetCount"),
            number(runtime, "surfaceAdmissionMinimumDepthMeters"),
            number(runtime, "diveAdmissionMinimumDepthMeters"));
    }

    private static float number(JSONObject value, String key) throws Exception {
        return (float)value.getDouble(key);
    }

    private static float[] vector3(JSONArray value) throws Exception {
        if (value.length() != 3) throw new IllegalArgumentException("water_vector3_invalid");
        return new float[] {
            (float)value.getDouble(0),
            (float)value.getDouble(1),
            (float)value.getDouble(2),
        };
    }

    private static byte[] read(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int count; (count = input.read(buffer)) >= 0;) {
                if (count > 0) output.write(buffer, 0, count);
            }
            return output.toByteArray();
        }
    }

    private static String sha256(byte[] payload) throws Exception {
        StringBuilder output = new StringBuilder(64);
        for (byte value : MessageDigest.getInstance("SHA-256").digest(payload)) {
            output.append(String.format("%02x", value & 0xff));
        }
        return output.toString();
    }
}
