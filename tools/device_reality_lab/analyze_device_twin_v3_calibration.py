#!/usr/bin/env python3
"""Compare a same-APK SOLUM capture with the matched Termux Device Twin oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import zipfile


def load(path: pathlib.Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def distribution(metrics: dict, kind: str, owner: str, view: str,
                 accepted_passes: tuple[str, ...]) -> dict | None:
    profile = metrics.get("gpuProfile")
    if not isinstance(profile, dict):
        return None
    for item in profile.get("distributions", []):
        if not isinstance(item, dict):
            continue
        if item.get("kind") != kind or item.get("owner") != owner \
                or item.get("view") != view:
            continue
        if accepted_passes and item.get("pass", "") not in accepted_passes:
            continue
        return {key: item.get(key) for key in
                ("sampleCount", "p50Ms", "p95Ms", "p99Ms", "meanMs")}
    return None


def finite(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) \
        and math.isfinite(float(value)) else None


def delta_percent(test: object, reference: object) -> float | None:
    a, b = finite(test), finite(reference)
    if a is None or b is None or b == 0.0:
        return None
    return (a - b) * 100.0 / b


def p50(value: dict | None) -> float | None:
    return finite(value.get("p50Ms")) if isinstance(value, dict) else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True)
    parser.add_argument("--apk-metrics", required=True)
    parser.add_argument("--apk-context", required=True)
    parser.add_argument("--apk-png", required=True)
    parser.add_argument("--aba-result", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    parser.add_argument("--max-absolute-error-percent", type=float, default=15.0)
    args = parser.parse_args()

    apk = pathlib.Path(args.apk).resolve()
    apk_metrics = load(pathlib.Path(args.apk_metrics))
    apk_context = load(pathlib.Path(args.apk_context))
    aba = load(pathlib.Path(args.aba_result))
    with zipfile.ZipFile(apk, "r") as archive:
        identity = json.loads(archive.read("assets/solum_build_identity.json"))
    apk_sha = sha256(apk)
    build_id = str(identity.get("buildId", "UNKNOWN"))
    failures: list[str] = []
    if apk_metrics.get("buildId") != build_id:
        failures.append("APK_METRICS_BUILD_ID_MISMATCH")
    if apk_metrics.get("apkSha256") != apk_sha:
        failures.append("APK_METRICS_APK_SHA_MISMATCH")
    context_hash = apk_context.get("contextHash")
    if apk_metrics.get("frameContextHash") != context_hash:
        failures.append("APK_CONTEXT_HASH_MISMATCH")
    if apk_metrics.get("backendActual") != "VULKAN" \
            or apk_metrics.get("backendVerified") is not True:
        failures.append("APK_VULKAN_NOT_VERIFIED")
    if aba.get("mechanics") != "PASS":
        failures.append("TERMUX_ABA_MECHANICS_FAILED")
    if aba.get("performanceStatus") != "AVAILABLE":
        failures.append("TERMUX_ABA_PERFORMANCE_UNAVAILABLE")
    stages = aba.get("stages", {})
    a0, a1 = stages.get("A0_SOURCE", {}), stages.get("A1_SOURCE", {})
    for name, stage in (("A0", a0), ("A1", a1)):
        if stage.get("codeId") != build_id:
            failures.append(f"{name}_BUILD_ID_MISMATCH")
        if stage.get("frameContextHash") != context_hash:
            failures.append(f"{name}_CONTEXT_HASH_MISMATCH")

    apk_frame = distribution(apk_metrics, "frame", "FILAMENT_FRAME",
                             "SOLUM_AcceptedFrame", ("",))
    apk_scene = distribution(apk_metrics, "view", "VIEW_TOTAL",
                             "SOLUM_MainScene", ("",))
    apk_color = distribution(apk_metrics, "pass", "OPAQUE_COLOR",
                             "SOLUM_MainScene", ("Color Pass", "Color Pass (opaque)"))
    source_frame = finite(aba.get("baselineInterpolatedGpuFrameP50Ms"))
    source_scene_values = [p50(a0.get("mainScene")), p50(a1.get("mainScene"))]
    source_color_values = [p50(a0.get("mainColor")), p50(a1.get("mainColor"))]
    source_scene = sum(source_scene_values) / 2.0 \
        if all(value is not None for value in source_scene_values) else None
    source_color = sum(source_color_values) / 2.0 \
        if all(value is not None for value in source_color_values) else None
    errors = {
        "gpuFrameP50Percent": delta_percent(source_frame, p50(apk_frame)),
        "mainSceneP50Percent": delta_percent(source_scene, p50(apk_scene)),
        "mainColorP50Percent": delta_percent(source_color, p50(apk_color)),
    }
    available_errors = [abs(value) for value in errors.values() if value is not None]
    absolute_match = bool(available_errors) and \
        max(available_errors) <= args.max_absolute_error_percent
    mechanics = not failures
    # An absolute miss does not invalidate relative A/B/A. It means Termux is a calibrated
    # predictor of deltas/pass ownership, not a replacement for Android presented FPS.
    calibration = "ABSOLUTE_MATCH" if mechanics and absolute_match \
        else "RELATIVE_ONLY_ABSOLUTE_MISMATCH" if mechanics \
        else "INVALID_MECHANICS"
    apk_png = pathlib.Path(args.apk_png)
    termux_pngs = [
        pathlib.Path(args.aba_result).parent / "A0_SOURCE" / "termux_full_scene_source.png",
        pathlib.Path(args.aba_result).parent / "A1_SOURCE" / "termux_full_scene_source.png",
    ]
    apk_png_sha = sha256(apk_png)
    termux_png_sha = sha256(termux_pngs[0]) if termux_pngs[0].is_file() else "MISSING"
    visual = "A_IDENTICAL" if apk_png_sha == termux_png_sha \
        else "PENDING_USER_CROSS_RUNTIME"
    result = {
        "schema": "solum.device_twin.calibration/v1",
        "mechanics": "PASS" if mechanics else "FAIL",
        "failures": failures,
        "calibration": calibration,
        "buildId": build_id,
        "apkSha256": apk_sha,
        "contextHash": context_hash,
        "absoluteErrorLimitPercent": args.max_absolute_error_percent,
        "absoluteErrors": errors,
        "apk": {"gpuFrame": apk_frame, "mainScene": apk_scene,
                "mainColor": apk_color, "presentedFps": apk_metrics.get("presentedFps")},
        "termuxInterpolated": {"gpuFrameP50Ms": source_frame,
                               "mainSceneP50Ms": source_scene,
                               "mainColorP50Ms": source_color,
                               "presentedFps": None},
        "presentedFpsTruth": "APK_ONLY_TERMUX_HAS_NO_ANDROID_COMPOSITOR",
        "visualStatus": visual,
        "apkPngSha256": apk_png_sha,
        "termuxPngSha256": termux_png_sha,
        "thermalSignal": "BLOCKED_BY_API_ANCHOR_DRIFT_USED",
    }
    out_json = pathlib.Path(args.output_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    lines = [
        "SOLUM DEVICE TWIN V3 — APK/TERMUX CALIBRATION",
        f"MECHANICS={result['mechanics']}",
        f"CALIBRATION={calibration}",
        f"BUILD_ID={build_id}",
        f"APK_SHA256={apk_sha}",
        f"CONTEXT_HASH={context_hash}",
        f"GPU_FRAME_ABSOLUTE_ERROR_PERCENT={errors['gpuFrameP50Percent']}",
        f"MAIN_SCENE_ABSOLUTE_ERROR_PERCENT={errors['mainSceneP50Percent']}",
        f"MAIN_COLOR_ABSOLUTE_ERROR_PERCENT={errors['mainColorP50Percent']}",
        f"VISUAL={visual}",
        "PRESENTED_FPS=APK_ONLY_TERMUX_HAS_NO_ANDROID_COMPOSITOR",
    ]
    if failures:
        lines.append("FAILURES=" + " | ".join(failures))
    pathlib.Path(args.output_txt).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if mechanics else 2


if __name__ == "__main__":
    raise SystemExit(main())
