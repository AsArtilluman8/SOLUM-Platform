package com.solum.engine.runtime.authoring;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Generic immutable scalar curve truth shared by runtime and authoring consumers. */
public final class SolumCurveAssetV1 {
    public static final String SCHEMA = "solum.curve/v1";
    public static final int MAX_KEYS = 1024;

    public enum Interpolation { CONSTANT, LINEAR, CUBIC }

    /** Native Niagara Curve/VectorCurve/ColorCurve receiver data, not resampled RichCurve.
     * Source UE5.1.1 CurveBase NormalizeTime/SampleCurveInternal and GPU LUT
     * template. The caller supplies the actual receiver's domain and LUT.
     */
    public static final class NativeLookup {
        private final float[] values;
        private final float minimum, inverse;
        private final int intervals, channels;
        public final String sourceSha256;
        public NativeLookup(float[] values, int channels, float minimum,
                float inverse, int intervals, String sourceSha256) {
            if (values == null || channels < 1 || channels > 4
                    || intervals < 0 || intervals > 4096
                    || values.length != channels * (intervals + 1)
                    || !Float.isFinite(minimum) || !Float.isFinite(inverse)
                    || sourceSha256 == null || !sourceSha256.matches("[0-9a-f]{64}"))
                throw new IllegalArgumentException("curve_native_lookup_receiver_invalid");
            this.values=values.clone();
            for (float value : this.values) if (!Float.isFinite(value))
                throw new IllegalArgumentException("curve_native_lookup_value_nonfinite");
            this.channels=channels; this.minimum=minimum; this.inverse=inverse;
            this.intervals=intervals; this.sourceSha256=sourceSha256;
        }
        /** Allocation-free; index is the source current CurveIndex, NOT clamped age. */
        public boolean matchesLayout(int channels, float minimum, float inverse, int intervals) {
            return this.channels==channels && this.intervals==intervals
                && Float.floatToIntBits(this.minimum)==Float.floatToIntBits(minimum)
                && Float.floatToIntBits(this.inverse)==Float.floatToIntBits(inverse);
        }
        public float sample(float index, int channel, boolean gpu) {
            if (!Float.isFinite(index) || channel < 0 || channel >= channels)
                throw new IllegalArgumentException("curve_native_lookup_current_input_invalid");
            float normalized=(index-minimum)*inverse;
            if (!Float.isFinite(normalized))
                throw new IllegalArgumentException("curve_native_lookup_domain_overflow");
            float position=gpu ? Math.max(0,Math.min(1,normalized))*intervals
                : Math.max(0,Math.min(intervals,normalized*intervals));
            int a=(int)position, b=Math.min(a+1,intervals);
            float fraction=position-a;
            float first=values[a*channels+channel];
            return first+fraction*(values[b*channels+channel]-first);
        }
        public String canonicalJson() {
            StringBuilder out=new StringBuilder("{\"source\":\"").append(sourceSha256)
                .append("\",\"channels\":").append(channels).append(",\"intervals\":")
                .append(intervals).append(",\"minimum\":\"").append(Float.toHexString(minimum))
                .append("\",\"inverse\":\"").append(Float.toHexString(inverse)).append("\",\"values\":[");
            for(int i=0;i<values.length;i++) {
                if(i>0)out.append(','); out.append('"').append(Float.toHexString(values[i])).append('"');
            }
            return out.append("]}").toString();
        }
    }

    public static final class Key {
        public final double time;
        public final double value;
        public final double arriveTangent;
        public final double leaveTangent;
        public final Interpolation interpolation;

        public Key(double time, double value, double arriveTangent,
                double leaveTangent, Interpolation interpolation) {
            requireFinite(time, "key_time"); requireFinite(value, "key_value");
            requireFinite(arriveTangent, "key_arrive_tangent");
            requireFinite(leaveTangent, "key_leave_tangent");
            if (interpolation == null) throw new IllegalArgumentException("key_interpolation_missing");
            this.time = time; this.value = value;
            this.arriveTangent = arriveTangent; this.leaveTangent = leaveTangent;
            this.interpolation = interpolation;
        }
    }

    public final String assetId;
    public final long revision;
    public final List<Key> keys;

    public SolumCurveAssetV1(String assetId, long revision, List<Key> keys) {
        this.assetId = requireId(assetId);
        if (revision < 0L) throw new IllegalArgumentException("curve_revision_invalid");
        this.revision = revision;
        if (keys == null || keys.isEmpty() || keys.size() > MAX_KEYS) {
            throw new IllegalArgumentException("curve_key_count_invalid");
        }
        ArrayList<Key> copy = new ArrayList<>(keys.size());
        double previous = Double.NEGATIVE_INFINITY;
        for (Key key : keys) {
            if (key == null || key.time <= previous) {
                throw new IllegalArgumentException("curve_key_order_invalid");
            }
            copy.add(key); previous = key.time;
        }
        this.keys = Collections.unmodifiableList(copy);
    }

    public static SolumCurveAssetV1 of(String assetId, Key... keys) {
        ArrayList<Key> values = new ArrayList<>();
        if (keys != null) Collections.addAll(values, keys);
        return new SolumCurveAssetV1(assetId, 1L, values);
    }

    public static SolumCurveAssetV1 uniformLinear4(String assetId,
            double v0, double v1, double v2, double v3) {
        return of(assetId,
            new Key(0.0, v0, 0.0, 0.0, Interpolation.LINEAR),
            new Key(1.0 / 3.0, v1, 0.0, 0.0, Interpolation.LINEAR),
            new Key(2.0 / 3.0, v2, 0.0, 0.0, Interpolation.LINEAR),
            new Key(1.0, v3, 0.0, 0.0, Interpolation.LINEAR));
    }

    /** Endpoint clamp plus constant/linear/unweighted Hermite cubic segment evaluation. */
    public float sample(double time) {
        double input = Double.isFinite(time) ? time : keys.get(0).time;
        Key first = keys.get(0);
        if (input <= first.time) return (float)first.value;
        Key last = keys.get(keys.size() - 1);
        if (input >= last.time) return (float)last.value;
        for (int index = 1; index < keys.size(); index++) {
            Key next = keys.get(index);
            if (input >= next.time) continue;
            Key previous = keys.get(index - 1);
            double duration = next.time - previous.time;
            double alpha = (input - previous.time) / duration;
            if (previous.interpolation == Interpolation.CONSTANT) return (float)previous.value;
            if (previous.interpolation == Interpolation.LINEAR) {
                return (float)(previous.value + (next.value - previous.value) * alpha);
            }
            return (float)hermite(previous.value, previous.leaveTangent * duration,
                next.value, next.arriveTangent * duration, alpha);
        }
        return (float)last.value;
    }

    /** Platform-neutral exact wire format; hexadecimal floats preserve every source bit. */
    public String serialize() {
        StringBuilder out = new StringBuilder(64 + keys.size() * 96);
        out.append(SCHEMA).append('\t').append(assetId).append('\t')
            .append(revision).append('\t').append(keys.size()).append('\n');
        for (Key key : keys) {
            out.append("K\t").append(Double.toHexString(key.time)).append('\t')
                .append(Double.toHexString(key.value)).append('\t')
                .append(Double.toHexString(key.arriveTangent)).append('\t')
                .append(Double.toHexString(key.leaveTangent)).append('\t')
                .append(key.interpolation.name()).append('\n');
        }
        return out.toString();
    }

    /** Parses completely before publishing the immutable asset. */
    public static SolumCurveAssetV1 fromSerialized(String encoded) {
        if (encoded == null) throw new IllegalArgumentException("curve_payload_missing");
        String[] lines = encoded.split("\\n", -1);
        String[] header = lines[0].split("\\t", -1);
        if (header.length != 4 || !SCHEMA.equals(header[0])) {
            throw new IllegalArgumentException("curve_schema_invalid");
        }
        int count;
        long revision;
        try {
            revision = Long.parseLong(header[2]);
            count = Integer.parseInt(header[3]);
        } catch (RuntimeException error) {
            throw new IllegalArgumentException("curve_header_invalid", error);
        }
        if (count <= 0 || count > MAX_KEYS || lines.length != count + 2
                || !lines[lines.length - 1].isEmpty()) {
            throw new IllegalArgumentException("curve_key_count_invalid");
        }
        ArrayList<Key> keys = new ArrayList<>(count);
        try {
            for (int index = 0; index < count; index++) {
                String[] row = lines[index + 1].split("\\t", -1);
                if (row.length != 6 || !"K".equals(row[0])) {
                    throw new IllegalArgumentException("curve_key_row_invalid_" + index);
                }
                keys.add(new Key(Double.parseDouble(row[1]), Double.parseDouble(row[2]),
                    Double.parseDouble(row[3]), Double.parseDouble(row[4]),
                    Interpolation.valueOf(row[5])));
            }
        } catch (IllegalArgumentException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new IllegalArgumentException("curve_payload_invalid", error);
        }
        return new SolumCurveAssetV1(header[1], revision, keys);
    }

    private static double hermite(double p0, double t0, double p1, double t1, double alpha) {
        double alpha2 = alpha * alpha, alpha3 = alpha2 * alpha;
        return (2.0 * alpha3 - 3.0 * alpha2 + 1.0) * p0
            + (alpha3 - 2.0 * alpha2 + alpha) * t0
            + (-2.0 * alpha3 + 3.0 * alpha2) * p1
            + (alpha3 - alpha2) * t1;
    }

    private static String requireId(String value) {
        String out = value == null ? "" : value.trim();
        if (out.isEmpty() || out.length() > 160 || !out.matches("[A-Za-z0-9._:/-]+")) {
            throw new IllegalArgumentException("curve_asset_id_invalid");
        }
        return out;
    }

    private static void requireFinite(double value, String owner) {
        if (!Double.isFinite(value)) throw new IllegalArgumentException(owner + "_invalid");
    }
}
