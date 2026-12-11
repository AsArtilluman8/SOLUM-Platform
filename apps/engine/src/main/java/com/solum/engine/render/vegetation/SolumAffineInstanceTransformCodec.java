package com.solum.engine.render.vegetation;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;

/** Exact affine-row cooker payload to Filament column-major mat4 adapter. */
public final class SolumAffineInstanceTransformCodec {
    private static final int FLOAT_BYTES = Float.BYTES;
    private static final int SOURCE_FLOATS_PER_INSTANCE = 12;
    private static final int TARGET_FLOATS_PER_INSTANCE = 16;

    private SolumAffineInstanceTransformCodec() { }

    public static FloatBuffer toFilamentColumnMajor(
            byte[] transforms, int baseInstance, int count) {
        if (transforms == null) {
            throw new IllegalArgumentException("native_instance_transform_payload_missing");
        }
        if (baseInstance < 0 || count <= 0) {
            throw new IllegalArgumentException("native_instance_transform_range_invalid");
        }
        long endInstance = (long)baseInstance + count;
        long end = endInstance * SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES;
        if (end > transforms.length) {
            throw new IllegalArgumentException("native_instance_transform_payload_overflow");
        }
        ByteBuffer source = ByteBuffer.wrap(transforms).order(ByteOrder.LITTLE_ENDIAN);
        int outputBytes = Math.multiplyExact(
            Math.multiplyExact(count, TARGET_FLOATS_PER_INSTANCE), FLOAT_BYTES);
        FloatBuffer result = ByteBuffer.allocateDirect(outputBytes)
            .order(ByteOrder.nativeOrder())
            .asFloatBuffer();
        for (int index = 0; index < count; index++) {
            int offset = Math.multiplyExact(
                Math.addExact(baseInstance, index),
                SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES);
            float m00 = source.getFloat(offset);
            float m01 = source.getFloat(offset + 4);
            float m02 = source.getFloat(offset + 8);
            float tx = source.getFloat(offset + 12);
            float m10 = source.getFloat(offset + 16);
            float m11 = source.getFloat(offset + 20);
            float m12 = source.getFloat(offset + 24);
            float ty = source.getFloat(offset + 28);
            float m20 = source.getFloat(offset + 32);
            float m21 = source.getFloat(offset + 36);
            float m22 = source.getFloat(offset + 40);
            float tz = source.getFloat(offset + 44);
            if (!Float.isFinite(m00) || !Float.isFinite(m01) || !Float.isFinite(m02)
                    || !Float.isFinite(tx) || !Float.isFinite(m10)
                    || !Float.isFinite(m11) || !Float.isFinite(m12)
                    || !Float.isFinite(ty) || !Float.isFinite(m20)
                    || !Float.isFinite(m21) || !Float.isFinite(m22)
                    || !Float.isFinite(tz)) {
                throw new IllegalArgumentException("native_instance_transform_nonfinite");
            }
            result.put(m00).put(m10).put(m20).put(0.0f);
            result.put(m01).put(m11).put(m21).put(0.0f);
            result.put(m02).put(m12).put(m22).put(0.0f);
            result.put(tx).put(ty).put(tz).put(1.0f);
        }
        result.flip();
        return result;
    }

    /**
     * Exact conservative world AABB for one contiguous native-instance chunk.
     * The result layout is minX/minY/minZ/maxX/maxY/maxZ.
     */
    public static float[] computeWorldBounds(
            byte[] transforms, int baseInstance, int count,
            float[] localMinimum, float[] localMaximum) {
        double[] bounds = computeWorldBoundsDouble(
            transforms, baseInstance, count, localMinimum, localMaximum);
        return new float[] {
            (float)bounds[0], (float)bounds[1], (float)bounds[2],
            (float)bounds[3], (float)bounds[4], (float)bounds[5],
        };
    }

    /**
     * Canonical WORLD_BOUNDS_CONTRACT_V1 center/extents for one native-instance chunk.
     *
     * Source geometry and affine rows are f32.  Their affine endpoint products and chunk
     * aggregation are evaluated in double, exactly like the Scenexus cooker, and rounded once
     * to f32 at the final center/extents boundary.  This avoids a second semantic truth caused
     * by staged f32 multiply/add and min/max-to-center rounding in the runtime selector path.
     * The result layout is centerX/centerY/centerZ/extentX/extentY/extentZ in renderer metres.
     */
    public static float[] computeWorldCenterExtents(
            byte[] transforms, int baseInstance, int count,
            float[] localMinimum, float[] localMaximum) {
        double[] bounds = computeWorldBoundsDouble(
            transforms, baseInstance, count, localMinimum, localMaximum);
        return new float[] {
            (float)((bounds[0] + bounds[3]) * 0.5),
            (float)((bounds[1] + bounds[4]) * 0.5),
            (float)((bounds[2] + bounds[5]) * 0.5),
            (float)((bounds[3] - bounds[0]) * 0.5),
            (float)((bounds[4] - bounds[1]) * 0.5),
            (float)((bounds[5] - bounds[2]) * 0.5),
        };
    }

    /**
     * Conservative maximum linear scale for a contiguous affine instance range.
     *
     * <p>The sqrt(||A||1 * ||A||inf) bound is valid for arbitrary 3x3 affine linear parts,
     * including non-uniform scale and shear.  Hybrid Field uses it only to turn a local
     * approximation error into a fail-closed world-space error; it never changes transforms.</p>
     */
    public static float maximumLinearScale(
            byte[] transforms, int baseInstance, int count) {
        if (transforms == null || baseInstance < 0 || count <= 0) {
            throw new IllegalArgumentException("native_instance_transform_range_invalid");
        }
        long endInstance = (long)baseInstance + count;
        long end = endInstance * SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES;
        if (end > transforms.length) {
            throw new IllegalArgumentException("native_instance_transform_payload_overflow");
        }
        ByteBuffer source = ByteBuffer.wrap(transforms).order(ByteOrder.LITTLE_ENDIAN);
        double maximum = 0.0;
        for (int index = 0; index < count; index++) {
            int offset = Math.multiplyExact(
                Math.addExact(baseInstance, index),
                SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES);
            double[][] a = {
                { source.getFloat(offset), source.getFloat(offset + 4),
                    source.getFloat(offset + 8) },
                { source.getFloat(offset + 16), source.getFloat(offset + 20),
                    source.getFloat(offset + 24) },
                { source.getFloat(offset + 32), source.getFloat(offset + 36),
                    source.getFloat(offset + 40) },
            };
            double normInfinity = 0.0;
            double normOne = 0.0;
            for (int row = 0; row < 3; row++) {
                double rowSum = 0.0;
                for (int column = 0; column < 3; column++) {
                    if (!Double.isFinite(a[row][column])) {
                        throw new IllegalArgumentException(
                            "native_instance_transform_nonfinite");
                    }
                    rowSum += Math.abs(a[row][column]);
                }
                normInfinity = Math.max(normInfinity, rowSum);
            }
            for (int column = 0; column < 3; column++) {
                double columnSum = 0.0;
                for (int row = 0; row < 3; row++) {
                    columnSum += Math.abs(a[row][column]);
                }
                normOne = Math.max(normOne, columnSum);
            }
            maximum = Math.max(maximum, Math.sqrt(normOne * normInfinity));
        }
        if (!(maximum > 0.0) || !Double.isFinite(maximum)
                || maximum > Float.MAX_VALUE) {
            throw new IllegalArgumentException("native_instance_transform_scale_invalid");
        }
        return (float)maximum;
    }

    private static double[] computeWorldBoundsDouble(
            byte[] transforms, int baseInstance, int count,
            float[] localMinimum, float[] localMaximum) {
        if (transforms == null) {
            throw new IllegalArgumentException("native_instance_transform_payload_missing");
        }
        if (baseInstance < 0 || count <= 0) {
            throw new IllegalArgumentException("native_instance_transform_range_invalid");
        }
        if (localMinimum == null || localMaximum == null
                || localMinimum.length != 3 || localMaximum.length != 3) {
            throw new IllegalArgumentException("native_instance_local_bounds_missing");
        }
        for (int axis = 0; axis < 3; axis++) {
            if (!Float.isFinite(localMinimum[axis])
                    || !Float.isFinite(localMaximum[axis])
                    || localMaximum[axis] < localMinimum[axis]) {
                throw new IllegalArgumentException("native_instance_local_bounds_invalid");
            }
        }
        long endInstance = (long)baseInstance + count;
        long end = endInstance * SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES;
        if (end > transforms.length) {
            throw new IllegalArgumentException("native_instance_transform_payload_overflow");
        }
        ByteBuffer source = ByteBuffer.wrap(transforms).order(ByteOrder.LITTLE_ENDIAN);
        double[] minimum = {
            Double.POSITIVE_INFINITY, Double.POSITIVE_INFINITY, Double.POSITIVE_INFINITY,
        };
        double[] maximum = {
            Double.NEGATIVE_INFINITY, Double.NEGATIVE_INFINITY, Double.NEGATIVE_INFINITY,
        };
        for (int index = 0; index < count; index++) {
            int offset = Math.multiplyExact(
                Math.addExact(baseInstance, index),
                SOURCE_FLOATS_PER_INSTANCE * FLOAT_BYTES);
            double[][] rows = {
                { source.getFloat(offset), source.getFloat(offset + 4),
                    source.getFloat(offset + 8), source.getFloat(offset + 12) },
                { source.getFloat(offset + 16), source.getFloat(offset + 20),
                    source.getFloat(offset + 24), source.getFloat(offset + 28) },
                { source.getFloat(offset + 32), source.getFloat(offset + 36),
                    source.getFloat(offset + 40), source.getFloat(offset + 44) },
            };
            for (int axis = 0; axis < 3; axis++) {
                double low = rows[axis][3];
                double high = rows[axis][3];
                if (!Double.isFinite(low)) {
                    throw new IllegalArgumentException("native_instance_transform_nonfinite");
                }
                for (int component = 0; component < 3; component++) {
                    double coefficient = rows[axis][component];
                    if (!Double.isFinite(coefficient)) {
                        throw new IllegalArgumentException("native_instance_transform_nonfinite");
                    }
                    double first = coefficient * localMinimum[component];
                    double second = coefficient * localMaximum[component];
                    low += Math.min(first, second);
                    high += Math.max(first, second);
                }
                if (!Double.isFinite(low) || !Double.isFinite(high)) {
                    throw new IllegalArgumentException("native_instance_world_bounds_nonfinite");
                }
                minimum[axis] = Math.min(minimum[axis], low);
                maximum[axis] = Math.max(maximum[axis], high);
            }
        }
        return new double[] {
            minimum[0], minimum[1], minimum[2],
            maximum[0], maximum[1], maximum[2],
        };
    }
}
