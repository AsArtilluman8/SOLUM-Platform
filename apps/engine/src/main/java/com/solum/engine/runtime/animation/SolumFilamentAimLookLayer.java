package com.solum.engine.runtime.animation;

import com.google.android.filament.TransformManager;

import java.util.Map;

/** Bounded head/upper-spine SOLUM look layer; never owns Character root yaw. */
public final class SolumFilamentAimLookLayer {
    private static final String[] BONES = {"spine_03", "neck_01", "head"};
    private static final float[] WEIGHTS = {0.25f, 0.30f, 0.45f};
    private TransformManager manager;
    private final int[] instances = new int[BONES.length];
    private final float[] source = new float[16];
    private final float[] output = new float[16];
    private String status = "not_bound";

    public static String[] requiredBones() { return BONES.clone(); }

    public boolean bind(TransformManager transformManager, Map<String, Integer> entities) {
        reset();
        if (transformManager == null || entities == null) return false;
        for (int i = 0; i < BONES.length; i++) {
            Integer entity = entities.get(BONES[i]);
            instances[i] = entity == null ? 0 : transformManager.getInstance(entity);
            if (instances[i] == 0) {
                status = "aim_look_bone_missing_" + BONES[i];
                return false;
            }
        }
        manager = transformManager;
        status = "bound_bounded_head_spine_3";
        return true;
    }

    public void reset() {
        manager = null;
        for (int i = 0; i < instances.length; i++) instances[i] = 0;
        status = "not_bound";
    }

    public boolean apply(float yawDegrees, float pitchDegrees) {
        if (manager == null || !Float.isFinite(yawDegrees) || !Float.isFinite(pitchDegrees)) {
            return false;
        }
        manager.openLocalTransformTransaction();
        try {
            for (int i = 0; i < instances.length; i++) {
                manager.getTransform(instances[i], source);
                rotateLocal(source, yawDegrees * WEIGHTS[i], pitchDegrees * WEIGHTS[i], output);
                manager.setTransform(instances[i], output);
            }
        } finally {
            manager.commitLocalTransformTransaction();
        }
        status = "applied_bounded_aim_look";
        return true;
    }

    public String status() { return status; }

    private static void rotateLocal(float[] value, float yawDegrees,
            float pitchDegrees, float[] out) {
        double yaw = Math.toRadians(yawDegrees);
        double pitch = Math.toRadians(pitchDegrees);
        float cy = (float)Math.cos(yaw), sy = (float)Math.sin(yaw);
        float cp = (float)Math.cos(pitch), sp = (float)Math.sin(pitch);
        float[] rotation = {
            cy, sy * sp, -sy * cp, 0,
            0, cp, sp, 0,
            sy, -cy * sp, cy * cp, 0,
            0, 0, 0, 1,
        };
        for (int column = 0; column < 4; column++) {
            for (int row = 0; row < 4; row++) {
                out[column * 4 + row] = value[row] * rotation[column * 4]
                    + value[4 + row] * rotation[column * 4 + 1]
                    + value[8 + row] * rotation[column * 4 + 2]
                    + value[12 + row] * rotation[column * 4 + 3];
            }
        }
    }
}
