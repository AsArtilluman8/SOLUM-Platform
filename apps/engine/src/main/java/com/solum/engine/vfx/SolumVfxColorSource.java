package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import java.util.Locale;

/** Immutable color source; sampling writes into caller-owned storage. */
public final class SolumVfxColorSource {
    public enum Kind {
        CONSTANT,
        GRADIENT_OVER_LIFETIME,
        CHANNEL_CURVES_OVER_LIFETIME,
        EVENT_VALUE,
        WORLD_VALUE
    }

    public final Kind kind;
    private final float[] start;
    private final float[] end;
    public final String inputId;
    private final SolumCurveAssetV1[] channels;

    private SolumVfxColorSource(Kind kind, float[] start, float[] end, String inputId) {
        this(kind, start, end, inputId, null);
    }

    SolumVfxColorSource(Kind kind, float[] start, float[] end,
            String inputId, SolumCurveAssetV1[] channels) {
        this.kind = kind == null ? Kind.CONSTANT : kind;
        this.start = sanitize(start);
        this.end = sanitize(end == null ? start : end);
        this.inputId = safeId(inputId);
        this.channels = channels == null ? null : channels.clone();
    }

    // Copies on cold authoring path; never expose mutable color containers.
    float[] documentStart() { return start.clone(); }
    float[] documentEnd() { return end.clone(); }
    SolumCurveAssetV1[] documentChannels() { return channels == null ? null : channels.clone(); }

    public static SolumVfxColorSource constant(float r, float g, float b, float a) {
        float[] value = {r, g, b, a};
        return new SolumVfxColorSource(Kind.CONSTANT, value, value, "constant");
    }

    public static SolumVfxColorSource gradient(
            float r0, float g0, float b0, float a0,
            float r1, float g1, float b1, float a1) {
        return new SolumVfxColorSource(Kind.GRADIENT_OVER_LIFETIME,
            new float[] {r0, g0, b0, a0}, new float[] {r1, g1, b1, a1}, "age");
    }

    /** Generic per-particle RGB/alpha curves; fifth curve scales alpha. */
    public static SolumVfxColorSource channelCurves(SolumCurveAssetV1 red,
            SolumCurveAssetV1 green, SolumCurveAssetV1 blue,
            SolumCurveAssetV1 alpha, SolumCurveAssetV1 alphaScale) {
        SolumCurveAssetV1[] curves = {red, green, blue, alpha, alphaScale};
        for (SolumCurveAssetV1 curve : curves)
            if (curve == null) throw new IllegalArgumentException("vfx_color_curve_missing");
        return new SolumVfxColorSource(Kind.CHANNEL_CURVES_OVER_LIFETIME,
            null, null, "particle.age", curves);
    }

    public static SolumVfxColorSource eventValue(String inputId, float r, float g, float b) {
        return new SolumVfxColorSource(Kind.EVENT_VALUE,
            new float[] {r, g, b, 1.0f}, new float[] {r, g, b, 1.0f}, inputId);
    }

    public static SolumVfxColorSource worldValue(String inputId, float r, float g, float b) {
        return new SolumVfxColorSource(Kind.WORLD_VALUE,
            new float[] {r, g, b, 1.0f}, new float[] {r, g, b, 1.0f}, inputId);
    }

    public void sample(float ageNormalized, float inputValue, float[] outRgba) {
        if (outRgba == null || outRgba.length < 4) {
            throw new IllegalArgumentException("vfx_color_output_missing");
        }
        if (kind == Kind.CHANNEL_CURVES_OVER_LIFETIME) {
            float t = clamp01(ageNormalized);
            for (int index = 0; index < 3; index++)
                outRgba[index] = Math.max(0.0f, channels[index].sample(t));
            outRgba[3] = clamp01(channels[3].sample(t) * channels[4].sample(t));
            return;
        }
        float t = kind == Kind.GRADIENT_OVER_LIFETIME
            ? clamp01(ageNormalized) : 0.0f;
        float scale = (kind == Kind.EVENT_VALUE || kind == Kind.WORLD_VALUE)
            ? Math.max(0.0f, inputValue) : 1.0f;
        for (int index = 0; index < 4; index++) {
            float value = start[index] + (end[index] - start[index]) * t;
            outRgba[index] = index == 3 ? clamp01(value) : Math.max(0.0f, value * scale);
        }
    }

    public boolean isFiniteAndBounded() {
        if (kind == Kind.CHANNEL_CURVES_OVER_LIFETIME) {
            if (channels == null || channels.length != 5) return false;
            for (SolumCurveAssetV1 curve : channels)
                if (curve == null || curve.keys.isEmpty()) return false;
        }
        for (float value : start) if (!Float.isFinite(value)) return false;
        for (float value : end) if (!Float.isFinite(value)) return false;
        return inputId.length() <= 96;
    }

    public String toCanonicalJson() {
        if (kind == Kind.CHANNEL_CURVES_OVER_LIFETIME) {
            StringBuilder json = new StringBuilder("{\"kind\":\"CHANNEL_CURVES_OVER_LIFETIME\",\"curves\":[");
            for (int index = 0; index < channels.length; index++) {
                if (index > 0) json.append(',');
                json.append('"').append(channels[index].serialize()
                    .replace("\\", "\\\\").replace("\"", "\\\"")
                    .replace("\t", "\\t").replace("\n", "\\n"))
                    .append('"');
            }
            return json.append("]}").toString();
        }
        return String.format(Locale.US,
            "{\"kind\":\"%s\",\"start\":[%.4f,%.4f,%.4f,%.4f],"
                + "\"end\":[%.4f,%.4f,%.4f,%.4f],\"input\":\"%s\"}",
            kind.name(), start[0], start[1], start[2], start[3],
            end[0], end[1], end[2], end[3], inputId);
    }

    private static float[] sanitize(float[] source) {
        float[] result = {1.0f, 1.0f, 1.0f, 1.0f};
        if (source == null) return result;
        for (int index = 0; index < Math.min(4, source.length); index++) {
            float value = Float.isFinite(source[index]) ? source[index] : result[index];
            result[index] = index == 3 ? clamp01(value) : Math.max(0.0f, value);
        }
        return result;
    }

    private static float clamp01(float value) { return Math.max(0.0f, Math.min(1.0f, value)); }
    private static String safeId(String value) {
        if (value == null || value.trim().isEmpty()) return "none";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
