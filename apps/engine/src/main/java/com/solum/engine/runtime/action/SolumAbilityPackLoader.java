package com.solum.engine.runtime.action;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Strict Android asset loader for Action/Ability Graph packs. */
public final class SolumAbilityPackLoader {
    private SolumAbilityPackLoader() {}

    public static SolumAbilityPack load(AssetManager assets, String path) throws Exception {
        if (assets == null) throw new IllegalArgumentException("ability_assets_missing");
        JSONObject root = new JSONObject(readUtf8(assets, path));
        String schema = root.getString("schema");
        if (!"solum.ability-pack.v1".equals(schema)) {
            throw new IllegalArgumentException("ability_pack_schema_invalid");
        }
        JSONArray values = root.getJSONArray("actions");
        ArrayList<SolumActionDefinition> actions = new ArrayList<>();
        for (int index = 0; index < values.length(); index++) {
            JSONObject value = values.getJSONObject(index);
            JSONObject windows = value.getJSONObject("windows");
            JSONObject policies = value.getJSONObject("policies");
            JSONObject notifies = value.getJSONObject("notifies");
            actions.add(new SolumActionDefinition(
                value.getString("id"), strings(value.getJSONArray("tags")),
                value.getString("inputAction"), value.getString("animation"),
                (float)value.getDouble("durationSeconds"),
                (float)windows.getDouble("startupEnd"),
                (float)windows.getDouble("activeEnd"),
                (float)windows.getDouble("bufferStart"),
                (float)windows.getDouble("bufferEnd"),
                (float)windows.getDouble("cancelStart"),
                value.getInt("priority"), value.getBoolean("upperBodyPreferred"),
                value.getBoolean("enabled"),
                strings(value.getJSONArray("requiredStates")),
                strings(value.getJSONArray("forbiddenStates")),
                value.getString("comboNextId"),
                policies.getString("rootMotion"), policies.getString("momentum"),
                policies.getString("movement"), policies.getString("orientation"),
                policies.getString("traversalRequirement"),
                policies.getString("motionWarpProfile"),
                policies.getString("ikContactProfile"),
                policies.getString("cameraProfile"),
                policies.getString("collision"),
                policies.getString("equipmentRequirement"),
                policies.getString("notifyProfile"),
                value.getString("fallbackAction"),
                strings(notifies.getJSONArray("vfx")),
                strings(notifies.getJSONArray("audio")),
                strings(notifies.getJSONArray("hit"))));
        }
        return new SolumAbilityPack(root.getString("id"), schema, actions);
    }

    private static Set<String> strings(JSONArray array) throws Exception {
        LinkedHashSet<String> result = new LinkedHashSet<>();
        for (int i = 0; i < array.length(); i++) result.add(array.getString(i));
        return result;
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
