package com.solum.engine.runtime.animation;

import com.google.android.filament.TransformManager;
import com.solum.engine.runtime.locomotion.SolumSwimLocomotion;

import java.util.LinkedHashMap;
import java.util.Map;

/** Filament owner for exact Surface motion proof and bounded procedural Swim deltas. */
public final class SolumFilamentSwimPoseLayer {
    private static final float PROOF_SEPARATION_SECONDS = 0.18f;
    private static final float MATRIX_DELTA_EPSILON = 1.0e-4f;

    private TransformManager manager;
    private final LinkedHashMap<String, Integer> instances = new LinkedHashMap<>();
    private final float[] transform = new float[16];
    private final float[] rotated = new float[16];
    private final LinkedHashMap<String, float[]> proofFirst = new LinkedHashMap<>();
    private String proofAnimation = "none";
    private int proofAnimationIndex = -1;
    private float proofFirstTime = -1.0f;
    private int proofChangedBones;
    private String proofStatus = "not_bound";
    private String layerStatus = "not_bound";

    public boolean bind(
            TransformManager transformManager, Map<String, Integer> boneEntities) {
        reset();
        if (transformManager == null || boneEntities == null) return false;
        for (String bone : SolumProceduralSwimFallback.requiredBones()) {
            Integer entity = boneEntities.get(bone);
            int instance = entity == null ? 0 : transformManager.getInstance(entity);
            if (instance == 0) {
                layerStatus = "required_swim_bone_missing_" + bone;
                return false;
            }
            instances.put(bone, instance);
        }
        manager = transformManager;
        layerStatus = "bound_" + instances.size() + "_bones";
        proofStatus = "waiting_exact_surface_selection";
        return true;
    }

    public void reset() {
        manager = null;
        instances.clear();
        proofFirst.clear();
        proofAnimation = "none";
        proofAnimationIndex = -1;
        proofFirstTime = -1.0f;
        proofChangedBones = 0;
        proofStatus = "not_bound";
        layerStatus = "not_bound";
    }

    /** Call after Animator.applyAnimation and before the procedural layer. */
    public void observeExactSurfacePose(
            String selectedAnimation, int selectedIndex, float animationTimeSeconds) {
        if (manager == null || selectedAnimation == null || selectedIndex < 0
                || !Float.isFinite(animationTimeSeconds)) return;
        if (!"MM_Swim_E_idle".equals(selectedAnimation)) {
            proofStatus = "waiting_exact_surface_selection";
            return;
        }
        if (!selectedAnimation.equals(proofAnimation)
                || selectedIndex != proofAnimationIndex
                || (proofFirstTime >= 0.0f && animationTimeSeconds < proofFirstTime)) {
            proofFirst.clear();
            proofAnimation = selectedAnimation;
            proofAnimationIndex = selectedIndex;
            proofFirstTime = -1.0f;
            proofChangedBones = 0;
        }
        if (proofFirstTime < 0.0f) {
            for (Map.Entry<String, Integer> entry : instances.entrySet()) {
                float[] first = new float[16];
                manager.getTransform(entry.getValue(), first);
                proofFirst.put(entry.getKey(), first);
            }
            proofFirstTime = animationTimeSeconds;
            proofStatus = "sample_a_" + selectedAnimation + "_index_" + selectedIndex;
            return;
        }
        if (animationTimeSeconds - proofFirstTime < PROOF_SEPARATION_SECONDS) return;
        int changed = 0;
        for (Map.Entry<String, Integer> entry : instances.entrySet()) {
            manager.getTransform(entry.getValue(), transform);
            float[] first = proofFirst.get(entry.getKey());
            float delta = 0.0f;
            for (int i = 0; i < 16; i++) delta += Math.abs(transform[i] - first[i]);
            if (delta >= MATRIX_DELTA_EPSILON) changed++;
        }
        proofChangedBones = changed;
        proofStatus = changed >= 4
            ? "PASS_exact_surface_runtime_matrices_changed_" + changed
            : "FAIL_exact_surface_runtime_matrices_static_" + changed;
    }

    public boolean applyProcedural(
            SolumSwimLocomotion.Mode mode,
            SolumSwimLocomotion.VerticalIntent verticalIntent,
            float normalizedHorizontalIntent,
            float timeSeconds) {
        if (manager == null || mode == SolumSwimLocomotion.Mode.WALKING) return false;
        SolumProceduralSwimFallback.BoneDelta[] deltas =
            SolumProceduralSwimFallback.sample(
                mode, verticalIntent, normalizedHorizontalIntent, timeSeconds);
        manager.openLocalTransformTransaction();
        try {
            for (SolumProceduralSwimFallback.BoneDelta delta : deltas) {
                Integer instance = instances.get(delta.bone);
                if (instance == null) throw new IllegalStateException(
                    "procedural_swim_bone_unbound_" + delta.bone);
                manager.getTransform(instance, transform);
                rotateLocal(transform, delta.pitchDegrees, delta.rollDegrees, rotated);
                manager.setTransform(instance, rotated);
            }
        } finally {
            manager.commitLocalTransformTransaction();
        }
        layerStatus = SolumProceduralSwimFallback.ID + "_" + mode.name()
            + "_" + verticalIntent.name();
        return true;
    }

    public String proofStatus() { return proofStatus; }
    public String selectedAnimation() { return proofAnimation; }
    public int selectedAnimationIndex() { return proofAnimationIndex; }
    public int proofChangedBones() { return proofChangedBones; }
    public String layerStatus() { return layerStatus; }

    private static void rotateLocal(
            float[] source, float pitchDegrees, float rollDegrees, float[] output) {
        double pitch = Math.toRadians(pitchDegrees);
        double roll = Math.toRadians(rollDegrees);
        float cp = (float)Math.cos(pitch); float sp = (float)Math.sin(pitch);
        float cr = (float)Math.cos(roll); float sr = (float)Math.sin(roll);
        // Rz(roll) * Rx(pitch), column-major; preserve source translation and scale.
        float[] rotation = {
            cr, sr, 0, 0,
            -sr * cp, cr * cp, sp, 0,
            sr * sp, -cr * sp, cp, 0,
            0, 0, 0, 1,
        };
        for (int column = 0; column < 4; column++) {
            for (int row = 0; row < 4; row++) {
                output[column * 4 + row] =
                    source[row] * rotation[column * 4]
                    + source[4 + row] * rotation[column * 4 + 1]
                    + source[8 + row] * rotation[column * 4 + 2]
                    + source[12 + row] * rotation[column * 4 + 3];
            }
        }
    }
}
