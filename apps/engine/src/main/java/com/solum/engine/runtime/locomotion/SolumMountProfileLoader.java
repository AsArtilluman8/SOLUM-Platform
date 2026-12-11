package com.solum.engine.runtime.locomotion;

import android.content.res.AssetManager;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** Strict asset loader; invalid mount tuning fails closed to the known runtime fallback. */
public final class SolumMountProfileLoader {
    private SolumMountProfileLoader() {}

    public static SolumMountMovementProfile load(AssetManager assets, String path)
            throws Exception {
        if (assets == null) throw new IllegalArgumentException("mount_assets_missing");
        JSONObject root = new JSONObject(readUtf8(assets, path));
        if (!"solum.mount-movement.v2".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("mount_profile_schema_invalid");
        }
        JSONObject source = root.getJSONObject("sourceProfile");
        JSONObject gameplay = root.getJSONObject("solumGameplayProfile");
        return new SolumMountMovementProfile(
            root.getString("id"),
            gameplay.getString("policy"),
            number(source, "walkSpeed"), number(source, "jogSpeed"),
            number(source, "sprintSpeed"), number(source, "acceleration"),
            number(source, "braking"),
            number(gameplay, "walkSpeed"), number(gameplay, "jogSpeed"),
            number(gameplay, "sprintSpeed"), number(gameplay, "acceleration"),
            number(gameplay, "braking"), number(gameplay, "turnRateAtRest"),
            number(gameplay, "turnRateAtSprint"),
            number(gameplay, "steeringAcceleration"),
            number(gameplay, "steeringResponse"),
            number(gameplay, "maximumBodyLeanDegrees"),
            number(gameplay, "bodyLeanResponse"),
            number(gameplay, "turnInPlaceThresholdDegrees"),
            number(gameplay, "jumpVelocity"),
            number(gameplay, "maximumAutoJumpHeight"),
            number(gameplay, "maximumAutoJumpDepth"),
            number(gameplay, "minimumLandingDepth"));
    }

    private static float number(JSONObject root, String key) throws Exception {
        return (float)root.getDouble(key);
    }

    private static String readUtf8(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int count; (count = input.read(buffer)) >= 0;) {
                if (count > 0) output.write(buffer, 0, count);
            }
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
