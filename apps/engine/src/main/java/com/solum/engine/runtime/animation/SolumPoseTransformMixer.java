package com.solum.engine.runtime.animation;

/** Allocation-free TRS interpolation for Filament column-major local bone transforms. */
public final class SolumPoseTransformMixer {
    private static final float EPSILON = 1.0e-6f;
    private static final ThreadLocal<Scratch> SCRATCH = new ThreadLocal<Scratch>() {
        @Override protected Scratch initialValue() { return new Scratch(); }
    };

    private static final class Scratch {
        final float[] baseScale = new float[3];
        final float[] actionScale = new float[3];
        final float[] baseRotation = new float[4];
        final float[] actionRotation = new float[4];
        final float[] rotation = new float[4];
    }

    private SolumPoseTransformMixer() {}

    public static void mix(
            float[] base,
            float[] action,
            float requestedWeight,
            float maximumRotationDegrees,
            float[] output) {
        requireMatrix(base);
        requireMatrix(action);
        requireMatrix(output);
        if (!Float.isFinite(requestedWeight) || !Float.isFinite(maximumRotationDegrees)
                || maximumRotationDegrees < 0.0f)
            throw new IllegalArgumentException("pose_transform_blend_parameters_invalid");
        for (int index = 0; index < 16; index++) {
            if (!Float.isFinite(base[index]) || !Float.isFinite(action[index]))
                throw new IllegalArgumentException("pose_transform_input_non_finite");
        }
        float weight = clamp(requestedWeight, 0.0f, 1.0f);
        if (weight <= 0.0f) {
            System.arraycopy(base, 0, output, 0, 16);
            return;
        }
        if (weight >= 1.0f && maximumRotationDegrees >= 180.0f) {
            System.arraycopy(action, 0, output, 0, 16);
            return;
        }

        Scratch scratch = SCRATCH.get();
        float[] baseScale = scratch.baseScale;
        float[] actionScale = scratch.actionScale;
        float[] baseRotation = scratch.baseRotation;
        float[] actionRotation = scratch.actionRotation;
        decomposeRotationScale(base, baseScale, baseRotation);
        decomposeRotationScale(action, actionScale, actionRotation);

        float dot = quaternionDot(baseRotation, actionRotation);
        if (dot < 0.0f) {
            for (int i = 0; i < 4; i++) actionRotation[i] = -actionRotation[i];
            dot = -dot;
        }
        dot = clamp(dot, -1.0f, 1.0f);
        float rotationDeltaDegrees = (float)Math.toDegrees(2.0 * Math.acos(dot));
        if (rotationDeltaDegrees > EPSILON && maximumRotationDegrees < 180.0f) {
            weight = Math.min(weight, maximumRotationDegrees / rotationDeltaDegrees);
        }

        float[] rotation = scratch.rotation;
        slerp(baseRotation, actionRotation, weight, rotation);
        float sx = lerp(baseScale[0], actionScale[0], weight);
        float sy = lerp(baseScale[1], actionScale[1], weight);
        float sz = lerp(baseScale[2], actionScale[2], weight);
        compose(
            rotation, sx, sy, sz,
            lerp(base[12], action[12], weight),
            lerp(base[13], action[13], weight),
            lerp(base[14], action[14], weight),
            output);
    }

    private static void decomposeRotationScale(
            float[] matrix, float[] scale, float[] rotation) {
        float sx = length(matrix[0], matrix[1], matrix[2]);
        float sy = length(matrix[4], matrix[5], matrix[6]);
        float sz = length(matrix[8], matrix[9], matrix[10]);
        if (!Float.isFinite(sx) || !Float.isFinite(sy) || !Float.isFinite(sz)
                || sx <= EPSILON || sy <= EPSILON || sz <= EPSILON) {
            throw new IllegalArgumentException("pose_transform_singular");
        }
        float determinant =
            matrix[0] * (matrix[5] * matrix[10] - matrix[6] * matrix[9])
            - matrix[4] * (matrix[1] * matrix[10] - matrix[2] * matrix[9])
            + matrix[8] * (matrix[1] * matrix[6] - matrix[2] * matrix[5]);
        if (determinant < 0.0f) sx = -sx;
        scale[0] = sx;
        scale[1] = sy;
        scale[2] = sz;

        float r00 = matrix[0] / sx;
        float r01 = matrix[4] / sy;
        float r02 = matrix[8] / sz;
        float r10 = matrix[1] / sx;
        float r11 = matrix[5] / sy;
        float r12 = matrix[9] / sz;
        float r20 = matrix[2] / sx;
        float r21 = matrix[6] / sy;
        float r22 = matrix[10] / sz;
        float trace = r00 + r11 + r22;
        float x;
        float y;
        float z;
        float w;
        if (trace > 0.0f) {
            float s = (float)Math.sqrt(trace + 1.0f) * 2.0f;
            w = 0.25f * s;
            x = (r21 - r12) / s;
            y = (r02 - r20) / s;
            z = (r10 - r01) / s;
        } else if (r00 > r11 && r00 > r22) {
            float s = (float)Math.sqrt(1.0f + r00 - r11 - r22) * 2.0f;
            w = (r21 - r12) / s;
            x = 0.25f * s;
            y = (r01 + r10) / s;
            z = (r02 + r20) / s;
        } else if (r11 > r22) {
            float s = (float)Math.sqrt(1.0f + r11 - r00 - r22) * 2.0f;
            w = (r02 - r20) / s;
            x = (r01 + r10) / s;
            y = 0.25f * s;
            z = (r12 + r21) / s;
        } else {
            float s = (float)Math.sqrt(1.0f + r22 - r00 - r11) * 2.0f;
            w = (r10 - r01) / s;
            x = (r02 + r20) / s;
            y = (r12 + r21) / s;
            z = 0.25f * s;
        }
        float inverseLength = 1.0f / length(x, y, z, w);
        rotation[0] = x * inverseLength;
        rotation[1] = y * inverseLength;
        rotation[2] = z * inverseLength;
        rotation[3] = w * inverseLength;
    }

    private static void slerp(float[] a, float[] b, float weight, float[] output) {
        float dot = clamp(quaternionDot(a, b), -1.0f, 1.0f);
        if (dot > 0.9995f) {
            for (int i = 0; i < 4; i++) output[i] = lerp(a[i], b[i], weight);
            normalize(output);
            return;
        }
        float theta = (float)Math.acos(dot);
        float sinTheta = (float)Math.sin(theta);
        float aWeight = (float)Math.sin((1.0f - weight) * theta) / sinTheta;
        float bWeight = (float)Math.sin(weight * theta) / sinTheta;
        for (int i = 0; i < 4; i++) output[i] = a[i] * aWeight + b[i] * bWeight;
        normalize(output);
    }

    private static void compose(
            float[] q, float sx, float sy, float sz,
            float tx, float ty, float tz, float[] output) {
        float x = q[0];
        float y = q[1];
        float z = q[2];
        float w = q[3];
        float xx = x * x;
        float yy = y * y;
        float zz = z * z;
        float xy = x * y;
        float xz = x * z;
        float yz = y * z;
        float wx = w * x;
        float wy = w * y;
        float wz = w * z;
        output[0] = (1.0f - 2.0f * (yy + zz)) * sx;
        output[1] = (2.0f * (xy + wz)) * sx;
        output[2] = (2.0f * (xz - wy)) * sx;
        output[3] = 0.0f;
        output[4] = (2.0f * (xy - wz)) * sy;
        output[5] = (1.0f - 2.0f * (xx + zz)) * sy;
        output[6] = (2.0f * (yz + wx)) * sy;
        output[7] = 0.0f;
        output[8] = (2.0f * (xz + wy)) * sz;
        output[9] = (2.0f * (yz - wx)) * sz;
        output[10] = (1.0f - 2.0f * (xx + yy)) * sz;
        output[11] = 0.0f;
        output[12] = tx;
        output[13] = ty;
        output[14] = tz;
        output[15] = 1.0f;
    }

    private static float quaternionDot(float[] a, float[] b) {
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
    }

    private static void normalize(float[] value) {
        float inverseLength = 1.0f /
            length(value[0], value[1], value[2], value[3]);
        for (int i = 0; i < 4; i++) value[i] *= inverseLength;
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float length(float x, float y, float z, float w) {
        return (float)Math.sqrt(x * x + y * y + z * z + w * w);
    }

    private static float lerp(float a, float b, float weight) {
        return a + (b - a) * weight;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static void requireMatrix(float[] value) {
        if (value == null || value.length < 16) {
            throw new IllegalArgumentException("pose_transform_matrix_invalid");
        }
    }
}
