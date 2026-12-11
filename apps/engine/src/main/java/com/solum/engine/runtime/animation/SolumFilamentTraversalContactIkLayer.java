package com.solum.engine.runtime.animation;

import com.google.android.filament.TransformManager;
import com.solum.engine.runtime.locomotion.SolumTraversalActionProfile;
import com.solum.engine.runtime.locomotion.SolumTraversalObstacle;
import com.solum.engine.runtime.locomotion.SolumTraversalQuery;

import java.util.LinkedHashMap;
import java.util.Map;

/** Final Filament traversal-contact post-process: Animator/blend -> IK -> bone matrices. */
public final class SolumFilamentTraversalContactIkLayer {
    private static final String[] BONES = {
        "pelvis",
        "upperarm_l", "lowerarm_l", "hand_l",
        "upperarm_r", "lowerarm_r", "hand_r",
        "thigh_l", "calf_l", "foot_l",
        "thigh_r", "calf_r", "foot_r",
    };
    private static final float MAXIMUM_ARM_ROTATION_DEGREES = 55.0f;
    private static final float MAXIMUM_LEG_ROTATION_DEGREES = 45.0f;

    private TransformManager manager;
    private final LinkedHashMap<String, Integer> instances = new LinkedHashMap<>();
    private final SolumTraversalContactIk owner = new SolumTraversalContactIk();
    private String status = "not_bound";
    private int activeContacts;
    private String intendedBoneWrites = "none";

    public static String[] requiredBones() { return BONES.clone(); }

    public boolean bind(TransformManager transformManager, Map<String, Integer> boneEntities) {
        reset();
        if (transformManager == null || boneEntities == null) return false;
        for (String bone : BONES) {
            Integer entity = boneEntities.get(bone);
            int instance = entity == null ? 0 : transformManager.getInstance(entity);
            if (instance == 0) {
                status = "required_traversal_ik_bone_missing_" + bone;
                return false;
            }
            instances.put(bone, instance);
        }
        manager = transformManager;
        status = "bound_" + instances.size() + "_bones";
        return true;
    }

    public void reset() {
        manager = null;
        instances.clear();
        owner.reset();
        activeContacts = 0;
        intendedBoneWrites = "none";
        status = "not_bound";
    }

    public boolean apply(
            boolean traversalActive,
            SolumTraversalQuery.Action action,
            SolumTraversalActionProfile.LandingPolicy landingPolicy,
            SolumTraversalObstacle obstacle,
            float normalizedPhase,
            float landingX, float landingY, float landingZ,
            float deltaSeconds) {
        if (manager == null) return false;
        if (!traversalActive) {
            owner.reset();
            activeContacts = 0;
            intendedBoneWrites = "none";
            status = "idle_no_traversal";
            return true;
        }
        try {
            SolumTraversalContactIk.ChainPose leftLeg = chain(
                "left_foot", "thigh_l", "calf_l", "foot_l");
            SolumTraversalContactIk.ChainPose rightLeg = chain(
                "right_foot", "thigh_r", "calf_r", "foot_r");
            float pelvisOffset = owner.previewPelvisOffset(
                leftLeg, rightLeg, landingY, normalizedPhase);
            if (Math.abs(pelvisOffset) > 1.0e-6f) applyPelvisOffset(pelvisOffset);

            SolumTraversalContactIk.Frame frame = owner.update(
                action, landingPolicy, obstacle, normalizedPhase,
                landingX, landingY, landingZ,
                chain("left_hand", "upperarm_l", "lowerarm_l", "hand_l"),
                chain("right_hand", "upperarm_r", "lowerarm_r", "hand_r"),
                chain("left_foot", "thigh_l", "calf_l", "foot_l"),
                chain("right_foot", "thigh_r", "calf_r", "foot_r"),
                deltaSeconds);
            applyUpperStage(frame);
            applyLowerStage(frame);
            activeContacts = frame.activeLimbCount();
            intendedBoneWrites = frame.intendedBoneWrites().toString();
            status = SolumTraversalContactIk.ID + "_" + frame.status;
            return true;
        } catch (Throwable error) {
            owner.reset();
            activeContacts = 0;
            intendedBoneWrites = "none";
            status = "fail_closed_" + error.getClass().getSimpleName();
            return false;
        }
    }

    public String status() { return status; }
    public int activeContacts() { return activeContacts; }
    public String intendedBoneWrites() { return intendedBoneWrites; }

    private SolumTraversalContactIk.ChainPose chain(
            String id, String root, String joint, String end) {
        float[] rootWorld = world(root);
        float[] jointWorld = world(joint);
        float[] endWorld = world(end);
        return new SolumTraversalContactIk.ChainPose(
            id,
            rootWorld[12], rootWorld[13], rootWorld[14],
            jointWorld[12], jointWorld[13], jointWorld[14],
            endWorld[12], endWorld[13], endWorld[14]);
    }

    private void applyPelvisOffset(float offsetY) {
        int pelvis = instance("pelvis");
        float[] local = local(pelvis);
        local[13] += offsetY;
        manager.openLocalTransformTransaction();
        try { manager.setTransform(pelvis, local); }
        finally { manager.commitLocalTransformTransaction(); }
    }

    private void applyUpperStage(SolumTraversalContactIk.Frame frame) {
        manager.openLocalTransformTransaction();
        try {
            applyToward("upperarm_l", "lowerarm_l", frame.leftHand,
                true, MAXIMUM_ARM_ROTATION_DEGREES);
            applyToward("upperarm_r", "lowerarm_r", frame.rightHand,
                true, MAXIMUM_ARM_ROTATION_DEGREES);
            applyToward("thigh_l", "calf_l", frame.leftFoot,
                true, MAXIMUM_LEG_ROTATION_DEGREES);
            applyToward("thigh_r", "calf_r", frame.rightFoot,
                true, MAXIMUM_LEG_ROTATION_DEGREES);
        } finally {
            manager.commitLocalTransformTransaction();
        }
    }

    private void applyLowerStage(SolumTraversalContactIk.Frame frame) {
        manager.openLocalTransformTransaction();
        try {
            applyToward("lowerarm_l", "hand_l", frame.leftHand,
                false, MAXIMUM_ARM_ROTATION_DEGREES);
            applyToward("lowerarm_r", "hand_r", frame.rightHand,
                false, MAXIMUM_ARM_ROTATION_DEGREES);
            applyToward("calf_l", "foot_l", frame.leftFoot,
                false, MAXIMUM_LEG_ROTATION_DEGREES);
            applyToward("calf_r", "foot_r", frame.rightFoot,
                false, MAXIMUM_LEG_ROTATION_DEGREES);
        } finally {
            manager.commitLocalTransformTransaction();
        }
    }

    private void applyToward(String bone, String child,
            SolumTraversalContactIk.LimbResult limb, boolean upper,
            float maximumRotationDegrees) {
        if (limb == null || !limb.active()) return;
        SolumTwoBoneIkSolver.Result solve = limb.solve;
        float targetX = upper ? solve.jointX : solve.endX;
        float targetY = upper ? solve.jointY : solve.endY;
        float targetZ = upper ? solve.jointZ : solve.endZ;
        rotateBoneToward(
            instance(bone), instance(child),
            targetX, targetY, targetZ,
            limb.weight, maximumRotationDegrees);
    }

    private void rotateBoneToward(
            int bone, int child, float targetX, float targetY, float targetZ,
            float weight, float maximumRotationDegrees) {
        float[] boneWorld = world(bone);
        float[] childWorld = world(child);
        float[] local = local(bone);
        float[] inverseLocal = new float[16];
        float[] parentWorld = new float[16];
        float[] inverseParent = new float[16];
        float[] delta = fromToRotation(
            childWorld[12] - boneWorld[12],
            childWorld[13] - boneWorld[13],
            childWorld[14] - boneWorld[14],
            targetX - boneWorld[12], targetY - boneWorld[13], targetZ - boneWorld[14]);
        float[] desiredWorld = multiply(delta, boneWorld);
        desiredWorld[12] = boneWorld[12];
        desiredWorld[13] = boneWorld[13];
        desiredWorld[14] = boneWorld[14];
        desiredWorld[15] = 1.0f;
        invertAffine(local, inverseLocal);
        multiply(boneWorld, inverseLocal, parentWorld);
        invertAffine(parentWorld, inverseParent);
        float[] desiredLocal = multiply(inverseParent, desiredWorld);
        float[] bounded = new float[16];
        SolumPoseTransformMixer.mix(
            local, desiredLocal, weight, maximumRotationDegrees, bounded);
        manager.setTransform(bone, bounded);
    }

    private int instance(String bone) {
        Integer value = instances.get(bone);
        if (value == null || value == 0) throw new IllegalStateException(
            "traversal_ik_bone_unbound_" + bone);
        return value;
    }

    private float[] local(int instance) {
        float[] value = new float[16];
        manager.getTransform(instance, value);
        return value;
    }

    private float[] world(String bone) { return world(instance(bone)); }

    private float[] world(int instance) {
        float[] value = new float[16];
        manager.getWorldTransform(instance, value);
        return value;
    }

    private static float[] fromToRotation(
            float ax, float ay, float az, float bx, float by, float bz) {
        float al = length(ax, ay, az); float bl = length(bx, by, bz);
        if (!(al > 1.0e-6f) || !(bl > 1.0e-6f)) return identity();
        ax /= al; ay /= al; az /= al; bx /= bl; by /= bl; bz /= bl;
        float dot = clamp(ax * bx + ay * by + az * bz, -1.0f, 1.0f);
        float cx = ay * bz - az * by;
        float cy = az * bx - ax * bz;
        float cz = ax * by - ay * bx;
        float cross = length(cx, cy, cz);
        if (cross <= 1.0e-6f) {
            if (dot > 0.0f) return identity();
            if (Math.abs(ax) < 0.9f) { cx = 0.0f; cy = az; cz = -ay; }
            else { cx = -az; cy = 0.0f; cz = ax; }
            cross = length(cx, cy, cz);
        }
        cx /= cross; cy /= cross; cz /= cross;
        float angle = (float)Math.acos(dot);
        float c = (float)Math.cos(angle), s = (float)Math.sin(angle), t = 1.0f - c;
        return new float[] {
            t * cx * cx + c, t * cx * cy + s * cz, t * cx * cz - s * cy, 0,
            t * cx * cy - s * cz, t * cy * cy + c, t * cy * cz + s * cx, 0,
            t * cx * cz + s * cy, t * cy * cz - s * cx, t * cz * cz + c, 0,
            0, 0, 0, 1,
        };
    }

    private static float[] multiply(float[] left, float[] right) {
        float[] result = new float[16];
        multiply(left, right, result);
        return result;
    }

    private static void multiply(float[] left, float[] right, float[] output) {
        for (int column = 0; column < 4; column++) {
            for (int row = 0; row < 4; row++) {
                output[column * 4 + row] =
                    left[row] * right[column * 4]
                    + left[4 + row] * right[column * 4 + 1]
                    + left[8 + row] * right[column * 4 + 2]
                    + left[12 + row] * right[column * 4 + 3];
            }
        }
    }

    private static void invertAffine(float[] matrix, float[] output) {
        float a = matrix[0], b = matrix[4], c = matrix[8];
        float d = matrix[1], e = matrix[5], f = matrix[9];
        float g = matrix[2], h = matrix[6], i = matrix[10];
        float determinant = a * (e * i - f * h)
            - b * (d * i - f * g) + c * (d * h - e * g);
        if (Math.abs(determinant) <= 1.0e-8f) {
            throw new IllegalArgumentException("traversal_ik_singular_transform");
        }
        float inverse = 1.0f / determinant;
        output[0] = (e * i - f * h) * inverse;
        output[4] = (c * h - b * i) * inverse;
        output[8] = (b * f - c * e) * inverse;
        output[1] = (f * g - d * i) * inverse;
        output[5] = (a * i - c * g) * inverse;
        output[9] = (c * d - a * f) * inverse;
        output[2] = (d * h - e * g) * inverse;
        output[6] = (b * g - a * h) * inverse;
        output[10] = (a * e - b * d) * inverse;
        output[3] = output[7] = output[11] = 0.0f;
        output[15] = 1.0f;
        float tx = matrix[12], ty = matrix[13], tz = matrix[14];
        output[12] = -(output[0] * tx + output[4] * ty + output[8] * tz);
        output[13] = -(output[1] * tx + output[5] * ty + output[9] * tz);
        output[14] = -(output[2] * tx + output[6] * ty + output[10] * tz);
    }

    private static float[] identity() {
        return new float[] {
            1, 0, 0, 0, 0, 1, 0, 0,
            0, 0, 1, 0, 0, 0, 0, 1,
        };
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
