package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

import java.util.Locale;

/**
 * Immutable bounded scalar source used by VFX authoring, compilation and runtime.
 * SIMPLE_FORMULA is a closed opcode set; recipes can never execute arbitrary scripts.
 */
public final class SolumVfxParameterSource {
    /** Bounded lookup owned by the canonical recipe; never an arbitrary scripting callback. */
    public interface Resolver {
        float resolve(String parameterId, float fallback);
        /** Exact typed provider values. Missing is not0/false;the float API
         * cannot represent every Int32 and must not silently round IDs. */
        default int resolveInteger(String parameterId) {
            throw new IllegalStateException("VFX_TYPED_INTEGER_PROVIDER_UNAVAILABLE:"+parameterId);
        }
        default boolean resolveBoolean(String parameterId) {
            throw new IllegalStateException("VFX_TYPED_BOOLEAN_PROVIDER_UNAVAILABLE:"+parameterId);
        }
        /** Absolute UE-centimetre component;the admitted programme subtracts
         * its simulation origin in double before converting to a GPU float. */
        default double resolvePositionComponent(String parameterId) {
            throw new IllegalStateException("VFX_TYPED_POSITION_PROVIDER_UNAVAILABLE:"+parameterId);
        }
    }

    public enum Kind {
        CONSTANT,
        RANDOM_RANGE,
        CURVE_OVER_LIFETIME,
        NATIVE_CURVE_LOOKUP,
        NOISE,
        EVENT_VALUE,
        WORLD_VALUE,
        PARAMETER_REFERENCE,
        SIMPLE_FORMULA
    }

    public enum Formula {
        IDENTITY,
        ONE_MINUS,
        SMOOTHSTEP,
        PULSE,
        EVENT_ENVELOPE,
        ABS_SINE,
        /** Normalized time/path envelope, distinct from ABS_SINE's seconds clock. */
        HALF_SINE
    }

    public final Kind kind;
    public final Formula formula;
    public final float a;
    public final float b;
    public final float c;
    public final float d;
    public final String inputId;
    private final SolumCurveAssetV1 curveAsset;
    private final SolumCurveAssetV1.NativeLookup nativeLookup;
    private final int nativeChannel;
    private final boolean nativeGpu;

    private SolumVfxParameterSource(
            Kind kind, Formula formula, float a, float b, float c, float d,
            String inputId) {
        this(kind, formula, a, b, c, d, inputId, null);
    }

    SolumVfxParameterSource(Kind kind, Formula formula,
            float a, float b, float c, float d, String inputId, SolumCurveAssetV1 authoredCurve) {
        this(kind,formula,a,b,c,d,inputId,authoredCurve,null,0,false);
    }
    private SolumVfxParameterSource(Kind kind, Formula formula,
            float a, float b, float c, float d, String inputId, SolumCurveAssetV1 authoredCurve,
            SolumCurveAssetV1.NativeLookup lookup, int channel, boolean gpu) {
        this.kind = kind == null ? Kind.CONSTANT : kind;
        this.formula = formula == null ? Formula.IDENTITY : formula;
        this.a = finite(a);
        this.b = finite(b);
        this.c = finite(c);
        this.d = finite(d);
        this.inputId = safeId(inputId);
        nativeLookup=lookup; nativeChannel=channel; nativeGpu=gpu;
        curveAsset = authoredCurve != null ? authoredCurve : this.kind == Kind.CURVE_OVER_LIFETIME
            ? SolumCurveAssetV1.uniformLinear4(
                "vfx.embedded.curve_over_lifetime", this.a, this.b, this.c, this.d)
            : null;
    }

    public static SolumVfxParameterSource constant(float value) {
        return new SolumVfxParameterSource(
            Kind.CONSTANT, Formula.IDENTITY, value, value, value, value, "constant");
    }

    /** Cold-path persistence access; curve assets are immutable. */
    SolumCurveAssetV1 documentCurve() { return curveAsset; }

    public static SolumVfxParameterSource randomRange(float minimum, float maximum) {
        float lo = Math.min(finite(minimum), finite(maximum));
        float hi = Math.max(finite(minimum), finite(maximum));
        return new SolumVfxParameterSource(
            Kind.RANDOM_RANGE, Formula.IDENTITY, lo, hi, 0.0f, 0.0f, "random");
    }

    /** Four uniformly spaced curve samples at t=0, 1/3, 2/3 and 1. */
    public static SolumVfxParameterSource curve(float v0, float v1, float v2, float v3) {
        return new SolumVfxParameterSource(
            Kind.CURVE_OVER_LIFETIME, Formula.IDENTITY, v0, v1, v2, v3, "age");
    }

    /** Keys retain their exact normalized lifetime times and interpolation/tangents. */
    public static SolumVfxParameterSource curve(SolumCurveAssetV1 asset) {
        if (asset == null) throw new IllegalArgumentException("VFX_CURVE_ASSET_MISSING");
        return new SolumVfxParameterSource(Kind.CURVE_OVER_LIFETIME, Formula.IDENTITY,
            asset.sample(0), asset.sample(1f/3), asset.sample(2f/3), asset.sample(1),
            asset.assetId, asset);
    }

    /** Explicit source CurveIndex binding; no substitute clock or authored four-key curve. */
    public static SolumVfxParameterSource nativeCurve(
            SolumCurveAssetV1.NativeLookup receiver, int channel, boolean gpu,
            String indexParameterId) {
        if (receiver == null || indexParameterId == null || indexParameterId.trim().isEmpty())
            throw new IllegalArgumentException("vfx_native_curve_receiver_or_index_missing");
        receiver.sample(0,channel,gpu); // validate channel before publishing immutable source
        return new SolumVfxParameterSource(Kind.NATIVE_CURVE_LOOKUP,Formula.IDENTITY,
            0,0,0,0,indexParameterId,null,receiver,channel,gpu);
    }

    public static SolumVfxParameterSource noise(float minimum, float maximum, float frequency) {
        float lo = Math.min(finite(minimum), finite(maximum));
        float hi = Math.max(finite(minimum), finite(maximum));
        return new SolumVfxParameterSource(
            Kind.NOISE, Formula.IDENTITY, lo, hi, Math.max(0.0f, finite(frequency)), 0.0f,
            "time_position");
    }

    public static SolumVfxParameterSource eventValue(
            String inputId, float scale, float bias) {
        return new SolumVfxParameterSource(
            Kind.EVENT_VALUE, Formula.IDENTITY, scale, bias, 0.0f, 0.0f, inputId);
    }

    public static SolumVfxParameterSource worldValue(
            String inputId, float scale, float bias) {
        return new SolumVfxParameterSource(
            Kind.WORLD_VALUE, Formula.IDENTITY, scale, bias, 0.0f, 0.0f, inputId);
    }

    public static SolumVfxParameterSource parameterReference(
            String inputId, float fallback) {
        return new SolumVfxParameterSource(
            Kind.PARAMETER_REFERENCE, Formula.IDENTITY,
            fallback, 0.0f, 0.0f, 0.0f, inputId);
    }

    /** Constant/fallback value used by cheap compile-time and coverage estimates. */
    public float a() { return a; }

    public static SolumVfxParameterSource formula(
            Formula formula, float scale, float bias, float frequency) {
        return new SolumVfxParameterSource(
            Kind.SIMPLE_FORMULA, formula, scale, bias, frequency, 0.0f, "bounded_formula");
    }

    public float sample(
            float ageNormalized, float eventValue, float worldValue,
            float timeSeconds, int seed) {
        return sample(ageNormalized, eventValue, worldValue, timeSeconds, seed, null);
    }

    public float sample(
            float ageNormalized, float eventValue, float worldValue,
            float timeSeconds, int seed, Resolver resolver) {
        float t = clamp01(ageNormalized);
        switch (kind) {
            case RANDOM_RANGE:
                return mix(a, b, hash01(seed));
            case CURVE_OVER_LIFETIME:
                return curveAsset.sample(t);
            case NATIVE_CURVE_LOOKUP:
                if(resolver == null)
                    throw new IllegalArgumentException("vfx_native_curve_current_index_binding_missing");
                return nativeLookup.sample(resolver.resolve(inputId,Float.NaN),nativeChannel,nativeGpu);
            case NOISE:
                // Lattice value noise: stable seed, smooth interpolation in time.
                // Hashing IEEE time bits made every frame an unrelated random jump.
                float position = finite(timeSeconds) * c;
                int cell = (int)Math.floor(position);
                float fraction = position - cell;
                float smooth = fraction * fraction * fraction
                    * (fraction * (fraction * 6.0f - 15.0f) + 10.0f);
                return mix(a, b, mix(hash01(seed ^ cell * 0x9e3779b9),
                    hash01(seed ^ (cell + 1) * 0x9e3779b9), smooth));
            case EVENT_VALUE:
                return eventValue * a + b;
            case WORLD_VALUE:
                return worldValue * a + b;
            case PARAMETER_REFERENCE:
                return resolver == null ? a : finite(resolver.resolve(inputId, a));
            case SIMPLE_FORMULA:
                return evaluateFormula(t, eventValue, timeSeconds);
            case CONSTANT:
            default:
                return a;
        }
    }

    public boolean isFiniteAndBounded() {
        return Float.isFinite(a) && Float.isFinite(b) && Float.isFinite(c)
            && Float.isFinite(d) && inputId.length() <= 96;
    }

    public String toCanonicalJson() {
        if(kind == Kind.NATIVE_CURVE_LOOKUP)
            return "{\"kind\":\"NATIVE_CURVE_LOOKUP\",\"input\":\""+inputId
                +"\",\"channel\":"+nativeChannel+",\"gpu\":"+nativeGpu
                +",\"receiver\":"+nativeLookup.canonicalJson()+"}";
        String curve = curveAsset == null ? "null" : "\"" + curveAsset.serialize()
            .replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r") + "\"";
        return String.format(Locale.US,
            "{\"kind\":\"%s\",\"formula\":\"%s\",\"v\":[%.5f,%.5f,%.5f,%.5f],"
                + "\"input\":\"%s\",\"curveAsset\":%s}",
            kind.name(), formula.name(), a, b, c, d, inputId, curve);
    }

    private float evaluateFormula(float t, float eventValue, float timeSeconds) {
        float x;
        switch (formula) {
            case ONE_MINUS: x = 1.0f - t; break;
            case SMOOTHSTEP: x = t * t * (3.0f - 2.0f * t); break;
            case PULSE: x = 1.0f - Math.abs(t * 2.0f - 1.0f); break;
            case EVENT_ENVELOPE: x = eventValue * (1.0f - t); break;
            case ABS_SINE:
                x = Math.abs((float)Math.sin(timeSeconds * Math.max(0.0f, c)));
                break;
            case HALF_SINE:
                x = (float)Math.sin(Math.PI * t);
                break;
            case IDENTITY:
            default: x = t; break;
        }
        return x * a + b;
    }

    private static float hash01(int seed) {
        int value = seed;
        value ^= value >>> 16;
        value *= 0x7feb352d;
        value ^= value >>> 15;
        value *= 0x846ca68b;
        value ^= value >>> 16;
        return (value & 0x00ffffff) / 16777215.0f;
    }

    private static float mix(float x, float y, float t) { return x + (y - x) * t; }
    private static float clamp01(float value) { return Math.max(0.0f, Math.min(1.0f, value)); }
    private static float finite(float value) { return Float.isFinite(value) ? value : 0.0f; }
    private static String safeId(String value) {
        if (value == null || value.trim().isEmpty()) return "none";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
