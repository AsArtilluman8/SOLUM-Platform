package com.solum.engine.environment.p63;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

import java.util.ArrayList;

/** UE FRichCurve evaluator for extracted, unweighted UDS curve keys. */
public final class SolumUdsRichCurve {
    public static final int LINEAR = 0;
    public static final int CONSTANT = 1;
    public static final int CUBIC = 2;

    public static final class Key {
        public final double time;
        public final double value;
        public final double arriveTangent;
        public final double leaveTangent;
        public final int interpolation;

        public Key(double time, double value, double arriveTangent, double leaveTangent,
                   int interpolation) {
            this.time = time;
            this.value = value;
            this.arriveTangent = arriveTangent;
            this.leaveTangent = leaveTangent;
            this.interpolation = interpolation;
        }
    }

    private final SolumCurveAssetV1 curve;

    public SolumUdsRichCurve(Key... keys) {
        if (keys == null || keys.length == 0) throw new IllegalArgumentException("uds_curve_keys_missing");
        ArrayList<SolumCurveAssetV1.Key> shared = new ArrayList<>(keys.length);
        for (int index = 0; index < keys.length; index++) {
            Key key = keys[index];
            if (key == null || !Double.isFinite(key.time) || !Double.isFinite(key.value)
                    || !Double.isFinite(key.arriveTangent) || !Double.isFinite(key.leaveTangent)) {
                throw new IllegalArgumentException("uds_curve_key_invalid_" + index);
            }
            if (index > 0 && keys[index - 1].time >= key.time) {
                throw new IllegalArgumentException("uds_curve_key_order_invalid_" + index);
            }
            shared.add(new SolumCurveAssetV1.Key(key.time, key.value,
                key.arriveTangent, key.leaveTangent, interpolation(key.interpolation)));
        }
        curve = new SolumCurveAssetV1("uds.embedded.rich_curve", 1L, shared);
    }

    /**
     * Mirrors UE FRichCurve::Eval for the extracted constant/linear/unweighted-cubic subset.
     * Null/default pre/post-infinity modes use the endpoint value, matching the source assets.
     */
    public float evaluate(double time) {
        return curve.sample(time);
    }

    private static SolumCurveAssetV1.Interpolation interpolation(int value) {
        if (value == CONSTANT) return SolumCurveAssetV1.Interpolation.CONSTANT;
        if (value == LINEAR) return SolumCurveAssetV1.Interpolation.LINEAR;
        if (value == CUBIC) return SolumCurveAssetV1.Interpolation.CUBIC;
        throw new IllegalArgumentException("uds_curve_interpolation_unsupported_" + value);
    }
}
