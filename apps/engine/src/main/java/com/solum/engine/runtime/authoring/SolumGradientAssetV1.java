package com.solum.engine.runtime.authoring;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Generic immutable RGBA gradient truth; no VFX/material-specific semantics. */
public final class SolumGradientAssetV1 {
    public static final String SCHEMA = "solum.gradient/v1";
    public static final int MAX_STOPS = 1024;

    public enum Interpolation { CONSTANT, LINEAR }

    public static final class Color {
        public final float r, g, b, a;
        public Color(float r, float g, float b, float a) {
            requireUnit(r, "r"); requireUnit(g, "g");
            requireUnit(b, "b"); requireUnit(a, "a");
            this.r = r; this.g = g; this.b = b; this.a = a;
        }
    }

    public static final class Stop {
        public final double time;
        public final Color color;
        public final Interpolation interpolation;
        public Stop(double time, Color color, Interpolation interpolation) {
            if (!Double.isFinite(time) || color == null || interpolation == null) {
                throw new IllegalArgumentException("gradient_stop_invalid");
            }
            this.time = time; this.color = color; this.interpolation = interpolation;
        }
    }

    public final String assetId;
    public final long revision;
    public final List<Stop> stops;

    public SolumGradientAssetV1(String assetId, long revision, List<Stop> stops) {
        this.assetId = requireId(assetId);
        if (revision < 0L) throw new IllegalArgumentException("gradient_revision_invalid");
        this.revision = revision;
        if (stops == null || stops.isEmpty() || stops.size() > MAX_STOPS) {
            throw new IllegalArgumentException("gradient_stop_count_invalid");
        }
        ArrayList<Stop> copy = new ArrayList<>(stops.size());
        double previous = Double.NEGATIVE_INFINITY;
        for (Stop stop : stops) {
            if (stop == null || stop.time <= previous) {
                throw new IllegalArgumentException("gradient_stop_order_invalid");
            }
            copy.add(stop); previous = stop.time;
        }
        this.stops = Collections.unmodifiableList(copy);
    }

    public Color sample(double time) {
        double input = Double.isFinite(time) ? time : stops.get(0).time;
        Stop first = stops.get(0);
        if (input <= first.time) return first.color;
        Stop last = stops.get(stops.size() - 1);
        if (input >= last.time) return last.color;
        for (int index = 1; index < stops.size(); index++) {
            Stop next = stops.get(index);
            if (input >= next.time) continue;
            Stop previous = stops.get(index - 1);
            if (previous.interpolation == Interpolation.CONSTANT) return previous.color;
            float alpha = (float)((input - previous.time) / (next.time - previous.time));
            return new Color(mix(previous.color.r, next.color.r, alpha),
                mix(previous.color.g, next.color.g, alpha),
                mix(previous.color.b, next.color.b, alpha),
                mix(previous.color.a, next.color.a, alpha));
        }
        return last.color;
    }

    /** Platform-neutral exact wire format; hexadecimal floats preserve every source bit. */
    public String serialize() {
        StringBuilder out = new StringBuilder(64 + stops.size() * 96);
        out.append(SCHEMA).append('\t').append(assetId).append('\t')
            .append(revision).append('\t').append(stops.size()).append('\n');
        for (Stop stop : stops) {
            out.append("S\t").append(Double.toHexString(stop.time)).append('\t')
                .append(Float.toHexString(stop.color.r)).append('\t')
                .append(Float.toHexString(stop.color.g)).append('\t')
                .append(Float.toHexString(stop.color.b)).append('\t')
                .append(Float.toHexString(stop.color.a)).append('\t')
                .append(stop.interpolation.name()).append('\n');
        }
        return out.toString();
    }

    /** Parses completely before publishing the immutable asset. */
    public static SolumGradientAssetV1 fromSerialized(String encoded) {
        if (encoded == null) throw new IllegalArgumentException("gradient_payload_missing");
        String[] lines = encoded.split("\\n", -1);
        String[] header = lines[0].split("\\t", -1);
        if (header.length != 4 || !SCHEMA.equals(header[0])) {
            throw new IllegalArgumentException("gradient_schema_invalid");
        }
        int count;
        long revision;
        try {
            revision = Long.parseLong(header[2]);
            count = Integer.parseInt(header[3]);
        } catch (RuntimeException error) {
            throw new IllegalArgumentException("gradient_header_invalid", error);
        }
        if (count <= 0 || count > MAX_STOPS || lines.length != count + 2
                || !lines[lines.length - 1].isEmpty()) {
            throw new IllegalArgumentException("gradient_stop_count_invalid");
        }
        ArrayList<Stop> stops = new ArrayList<>(count);
        try {
            for (int index = 0; index < count; index++) {
                String[] row = lines[index + 1].split("\\t", -1);
                if (row.length != 7 || !"S".equals(row[0])) {
                    throw new IllegalArgumentException("gradient_stop_row_invalid_" + index);
                }
                stops.add(new Stop(Double.parseDouble(row[1]), new Color(
                    Float.parseFloat(row[2]), Float.parseFloat(row[3]),
                    Float.parseFloat(row[4]), Float.parseFloat(row[5])),
                    Interpolation.valueOf(row[6])));
            }
        } catch (IllegalArgumentException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new IllegalArgumentException("gradient_payload_invalid", error);
        }
        return new SolumGradientAssetV1(header[1], revision, stops);
    }

    private static float mix(float a, float b, float t) { return a + (b - a) * t; }
    private static void requireUnit(float value, String owner) {
        if (!Float.isFinite(value) || value < 0.0f || value > 1.0f) {
            throw new IllegalArgumentException("gradient_" + owner + "_invalid");
        }
    }
    private static String requireId(String value) {
        String out = value == null ? "" : value.trim();
        if (out.isEmpty() || out.length() > 160 || !out.matches("[A-Za-z0-9._:/-]+")) {
            throw new IllegalArgumentException("gradient_asset_id_invalid");
        }
        return out;
    }
}
