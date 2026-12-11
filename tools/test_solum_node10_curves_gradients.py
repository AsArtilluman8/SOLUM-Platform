#!/usr/bin/env python3
"""Focused pure-Java contracts for the canonical Curve/Gradient asset truth."""

from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
CURVE = ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java"
GRADIENT = ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumGradientAssetV1.java"
UDS = ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/SolumUdsRichCurve.java"
VFX = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParameterSource.java"


HARNESS = r'''
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import com.solum.engine.runtime.authoring.SolumGradientAssetV1;
import com.solum.engine.environment.p63.SolumUdsRichCurve;
import com.solum.engine.vfx.SolumVfxParameterSource;
import java.util.Arrays;

public final class SolumNode10Harness {
    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }
    private static void near(float actual, float expected, String reason) {
        require(Math.abs(actual - expected) <= 1.0e-6f,
            reason + " actual=" + actual + " expected=" + expected);
    }
    private static float oldUds(SolumUdsRichCurve.Key[] keys, double time) {
        double input = Double.isFinite(time) ? time : keys[0].time;
        if (input <= keys[0].time) return (float)keys[0].value;
        SolumUdsRichCurve.Key last = keys[keys.length - 1];
        if (input >= last.time) return (float)last.value;
        for (int i = 1; i < keys.length; i++) {
            SolumUdsRichCurve.Key next = keys[i];
            if (input >= next.time) continue;
            SolumUdsRichCurve.Key previous = keys[i - 1];
            double duration = next.time - previous.time;
            double alpha = (input - previous.time) / duration;
            if (previous.interpolation == SolumUdsRichCurve.CONSTANT) return (float)previous.value;
            if (previous.interpolation == SolumUdsRichCurve.LINEAR) {
                return (float)(previous.value + (next.value - previous.value) * alpha);
            }
            double a2 = alpha * alpha, a3 = a2 * alpha;
            return (float)((2.0*a3 - 3.0*a2 + 1.0) * previous.value
                + (a3 - 2.0*a2 + alpha) * previous.leaveTangent * duration
                + (-2.0*a3 + 3.0*a2) * next.value
                + (a3 - a2) * next.arriveTangent * duration);
        }
        return (float)last.value;
    }
    private static float oldVfx(float a, float b, float c, float d, float t) {
        float clamped = Math.max(0.0f, Math.min(1.0f, t));
        float segment = clamped * 3.0f;
        if (segment < 1.0f) return a + (b - a) * segment;
        if (segment < 2.0f) return b + (c - b) * (segment - 1.0f);
        return c + (d - c) * (segment - 2.0f);
    }
    private static void expectReject(Runnable action, String reason) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        throw new IllegalStateException(reason);
    }
    public static void main(String[] args) {
        SolumCurveAssetV1 curve = new SolumCurveAssetV1("curve.test", 7L, Arrays.asList(
            new SolumCurveAssetV1.Key(0.0, 1.0, 0.0, 2.0,
                SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(2.0, 5.0, -1.0, 0.0,
                SolumCurveAssetV1.Interpolation.LINEAR)));
        near(curve.sample(-2.0), 1.0f, "curve_pre_clamp");
        near(curve.sample(3.0), 5.0f, "curve_post_clamp");
        SolumCurveAssetV1 reopened = SolumCurveAssetV1.fromSerialized(curve.serialize());
        require(reopened.revision == 7L && reopened.serialize().equals(curve.serialize()),
            "curve_roundtrip_not_exact");
        expectReject(() -> SolumCurveAssetV1.fromSerialized("bad"), "curve_bad_schema_accepted");
        expectReject(() -> new SolumCurveAssetV1("curve.bad", -1L, curve.keys),
            "curve_negative_revision_accepted");
        expectReject(() -> SolumCurveAssetV1.of("curve.bad",
            new SolumCurveAssetV1.Key(1, 0, 0, 0, SolumCurveAssetV1.Interpolation.LINEAR),
            new SolumCurveAssetV1.Key(1, 1, 0, 0, SolumCurveAssetV1.Interpolation.LINEAR)),
            "curve_duplicate_time_accepted");

        SolumGradientAssetV1 gradient = new SolumGradientAssetV1("gradient.test", 4L, Arrays.asList(
            new SolumGradientAssetV1.Stop(0.0,
                new SolumGradientAssetV1.Color(0, 0.25f, 0.5f, 1),
                SolumGradientAssetV1.Interpolation.LINEAR),
            new SolumGradientAssetV1.Stop(1.0,
                new SolumGradientAssetV1.Color(1, 0.75f, 0, 0.5f),
                SolumGradientAssetV1.Interpolation.LINEAR)));
        SolumGradientAssetV1.Color middle = gradient.sample(0.5);
        near(middle.r, 0.5f, "gradient_r"); near(middle.g, 0.5f, "gradient_g");
        near(middle.b, 0.25f, "gradient_b"); near(middle.a, 0.75f, "gradient_a");
        SolumGradientAssetV1 gradientReopened =
            SolumGradientAssetV1.fromSerialized(gradient.serialize());
        require(gradientReopened.serialize().equals(gradient.serialize()),
            "gradient_roundtrip_not_exact");
        expectReject(() -> new SolumGradientAssetV1.Color(2, 0, 0, 1),
            "gradient_out_of_range_accepted");

        SolumUdsRichCurve.Key[] udsKeys = new SolumUdsRichCurve.Key[] {
            new SolumUdsRichCurve.Key(0.0, 0.2, 0.0, 1.3, SolumUdsRichCurve.CUBIC),
            new SolumUdsRichCurve.Key(0.7, 0.9, -0.2, 0.0, SolumUdsRichCurve.LINEAR),
            new SolumUdsRichCurve.Key(2.0, 0.1, 0.0, 0.0, SolumUdsRichCurve.CONSTANT)
        };
        SolumUdsRichCurve uds = new SolumUdsRichCurve(udsKeys);
        for (int i = -10; i <= 30; i++) {
            double time = i * 0.1;
            near(uds.evaluate(time), oldUds(udsKeys, time), "uds_parity_" + i);
        }

        float a = 0.1f, b = 0.9f, c = -0.2f, d = 1.4f;
        SolumVfxParameterSource vfx = SolumVfxParameterSource.curve(a, b, c, d);
        for (int i = -10; i <= 110; i++) {
            float time = i / 100.0f;
            near(vfx.sample(time, 0, 0, 0, 1), oldVfx(a, b, c, d, time),
                "vfx_parity_" + i);
        }
        System.out.println("NODE10_CURVE_GRADIENT_CORE=PASS");
        System.out.println("VERSIONED_SERIALIZATION=PASS");
        System.out.println("UDS_CURVE_PARITY=PASS");
        System.out.println("VFX_CURVE_PARITY=PASS");
        System.out.println("INVALID_INPUT_FAIL_CLOSED=PASS");
    }
}
'''


def main() -> int:
    for path in (CURVE, GRADIENT, UDS, VFX):
        if not path.is_file():
            raise SystemExit(f"missing source: {path}")
    with tempfile.TemporaryDirectory(prefix="solum_node10_") as temp:
        root = Path(temp)
        harness = root / "SolumNode10Harness.java"
        harness.write_text(HARNESS, encoding="utf-8")
        subprocess.run([
            "javac", "-encoding", "UTF-8", "-d", str(root),
            str(CURVE), str(GRADIENT), str(UDS), str(VFX), str(harness),
        ], check=True)
        subprocess.run(["java", "-cp", str(root), "SolumNode10Harness"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
