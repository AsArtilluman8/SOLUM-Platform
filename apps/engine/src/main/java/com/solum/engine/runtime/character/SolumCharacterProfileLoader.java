package com.solum.engine.runtime.character;

import com.solum.engine.runtime.animation.SolumPoseLayerProfile;

import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Iterator;
import java.util.ArrayList;
import java.util.List;

/** Strict Android asset loader. Invalid profiles fail closed to the caller's known fallback. */
public final class SolumCharacterProfileLoader {
    private SolumCharacterProfileLoader() {}

    public static SolumCharacterDescriptor load(AssetManager assets, String path)
            throws Exception {
        if (assets == null) throw new IllegalArgumentException("character_assets_missing");
        JSONObject root = new JSONObject(readUtf8(assets, path));
        if (!"solum.character.v2".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("character_profile_schema_invalid");
        }
        JSONObject rigJson = root.getJSONObject("rig");
        SolumRigProfile rig = new SolumRigProfile(
            rigJson.getString("id"),
            rigJson.getString("skeleton"),
            rigJson.getString("referencePose"),
            stringMap(rigJson.getJSONObject("bones")),
            stringMap(rigJson.getJSONObject("sockets")));
        LinkedHashMap<String, SolumCameraProfile> cameras = new LinkedHashMap<>();
        JSONObject cameraJson = root.getJSONObject("cameras");
        for (Iterator<String> keys = cameraJson.keys(); keys.hasNext();) {
            String key = keys.next();
            JSONObject value = cameraJson.getJSONObject(key);
            cameras.put(key, new SolumCameraProfile(
                value.getString("id"),
                (float)value.getDouble("distanceMeters"),
                (float)value.getDouble("rightOffsetMeters"),
                (float)value.getDouble("upOffsetMeters"),
                (float)value.getDouble("targetHeightMeters"),
                (float)value.getDouble("minimumDistanceMeters"),
                (float)value.getDouble("maximumDistanceMeters")));
        }
        LinkedHashSet<String> packs = new LinkedHashSet<>();
        JSONArray packJson = root.getJSONArray("abilityPacks");
        for (int i = 0; i < packJson.length(); i++) packs.add(packJson.getString(i));
        JSONObject capsule = root.getJSONObject("capsule");
        JSONObject bodyJson = root.getJSONObject("body");
        SolumBodyProfile body = new SolumBodyProfile(
            bodyJson.getString("id"),
            floatVector3(bodyJson.getJSONArray("rootOffsetMeters")),
            floatVector3(bodyJson.getJSONArray("pelvisOffsetMeters")),
            floatMap(bodyJson.getJSONObject("proportionsMeters")));
        JSONObject locomotionJson = root.getJSONObject("locomotion");
        SolumLocomotionProfile locomotion = new SolumLocomotionProfile(
            locomotionJson.getString("id"),
            (float)locomotionJson.getDouble("walkSampleSpeed"),
            (float)locomotionJson.getDouble("jogSampleSpeed"),
            (float)locomotionJson.getDouble("sprintSpeed"),
            (float)locomotionJson.getDouble("maximumAcceleration"),
            (float)locomotionJson.getDouble("brakingDeceleration"),
            (float)locomotionJson.getDouble("jumpVelocity"),
            (float)locomotionJson.getDouble("airControl"),
            (float)locomotionJson.getDouble("gravity"),
            (float)locomotionJson.getDouble("rotationRateDegreesPerSecond"),
            (float)locomotionJson.getDouble("poseBlendSpeedPerSecond"));
        JSONObject retargetJson = root.getJSONObject("retarget");
        SolumRetargetProfile retarget = new SolumRetargetProfile(
            retargetJson.getString("id"),
            retargetJson.getString("sourceRig"),
            retargetJson.getString("targetRig"),
            (float)retargetJson.getDouble("rootScale"),
            (float)retargetJson.getDouble("pelvisHeightRatio"),
            retargetJson.getString("hierarchyFingerprint"),
            retargetJson.getString("referencePoseFingerprint"),
            stringMap(retargetJson.getJSONObject("boneMap")),
            floatMap(retargetJson.getJSONObject("limbLengthRatios")),
            stringMap(retargetJson.getJSONObject("orientationPolicies")),
            stringList(retargetJson.getJSONArray("twistBones")),
            stringMap(retargetJson.getJSONObject("animationOverrides")));
        SolumPoseLayerProfile upperBodyActionLayer = poseLayer(
            root.getJSONObject("poseLayers").getJSONObject("upperBodyAction"));
        return new SolumCharacterDescriptor(
            root.getString("id"), root.getString("displayName"),
            body, root.getString("stageAsset"),
            root.getString("animationSet"),
            (float)capsule.getDouble("radiusMeters"),
            (float)capsule.getDouble("halfHeightMeters"),
            rig, locomotion, retarget, upperBodyActionLayer, cameras, packs,
            floatMap(root.getJSONObject("ikLimits")),
            stringMap(root.getJSONObject("equipmentSlots")));
    }

    private static SolumPoseLayerProfile poseLayer(JSONObject object) throws Exception {
        JSONArray rulesJson = object.getJSONArray("bones");
        ArrayList<SolumPoseLayerProfile.BoneRule> rules = new ArrayList<>();
        for (int i = 0; i < rulesJson.length(); i++) {
            JSONObject rule = rulesJson.getJSONObject(i);
            rules.add(new SolumPoseLayerProfile.BoneRule(
                rule.getString("node"),
                (float)rule.getDouble("actionWeight"),
                (float)rule.getDouble("maximumRotationDegrees"),
                rule.optBoolean("required", true)));
        }
        return new SolumPoseLayerProfile(
            object.getString("id"),
            (float)object.getDouble("movementDamping"), rules);
    }

    private static LinkedHashMap<String, String> stringMap(JSONObject object)
            throws Exception {
        LinkedHashMap<String, String> result = new LinkedHashMap<>();
        for (Iterator<String> keys = object.keys(); keys.hasNext();) {
            String key = keys.next();
            result.put(key, object.getString(key));
        }
        return result;
    }

    private static LinkedHashMap<String, Float> floatMap(JSONObject object)
            throws Exception {
        LinkedHashMap<String, Float> result = new LinkedHashMap<>();
        for (Iterator<String> keys = object.keys(); keys.hasNext();) {
            String key = keys.next();
            result.put(key, (float)object.getDouble(key));
        }
        return result;
    }

    private static float[] floatVector3(JSONArray array) throws Exception {
        if (array.length() != 3) {
            throw new IllegalArgumentException("character_vector3_invalid");
        }
        return new float[] {
            (float)array.getDouble(0),
            (float)array.getDouble(1),
            (float)array.getDouble(2),
        };
    }

    private static List<String> stringList(JSONArray array) throws Exception {
        ArrayList<String> result = new ArrayList<>();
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
