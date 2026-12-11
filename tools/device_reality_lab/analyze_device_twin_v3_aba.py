#!/usr/bin/env python3
"""Validate one matched Device Twin SOURCE A0 / candidate B / SOURCE A1 run."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import subprocess
import sys


RESULT_SCHEMA = "solum.device_twin.aba_result/v1"


def load(path: pathlib.Path) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def sha(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def distribution(metrics: dict, kind: str, owner: str, view: str, pass_name: str) -> dict | None:
    profile = metrics.get("gpuProfile")
    if not isinstance(profile, dict):
        return None
    for item in profile.get("distributions", []):
        if not isinstance(item, dict):
            continue
        if (item.get("kind"), item.get("owner"), item.get("view"), item.get("pass", "")) == \
                (kind, owner, view, pass_name):
            return {
                "n": item.get("sampleCount"),
                "p50Ms": item.get("p50Ms"),
                "p95Ms": item.get("p95Ms"),
                "p99Ms": item.get("p99Ms"),
                "meanMs": item.get("meanMs"),
            }
    return None


def stage_card(root: pathlib.Path) -> dict:
    metrics = load(root / "termux_full_scene_metrics.json")
    context = load(root / "termux_frame_context_readback.json")
    png = root / "termux_full_scene_source.png"
    experiment = metrics.get("experimentReadback", {})
    return {
        "id": metrics.get("stageId", root.name),
        "candidateId": metrics.get("candidateId", "UNKNOWN"),
        "status": metrics.get("status", "UNKNOWN"),
        "backend": metrics.get("backend", "UNKNOWN"),
        "codeId": metrics.get("codeId", "UNKNOWN"),
        "sameCode": metrics.get("sameCode"),
        "sameAssets": metrics.get("sameAssets"),
        "fullScene": metrics.get("fullSceneTermux"),
        "frameContextHash": metrics.get("termuxFrameContextHash", "UNKNOWN"),
        "context": {
            "viewport": context.get("viewport"),
            "internalResolution": context.get("internalResolution"),
            "renderScaleX": context.get("renderScaleX"),
            "renderScaleY": context.get("renderScaleY"),
            "sampleCount": context.get("sampleCount"),
            "antiAliasing": context.get("antiAliasing"),
            "ambientOcclusion": context.get("ambientOcclusion"),
            "postProcessingEnabled": context.get("postProcessingEnabled"),
            "frustumCullingEnabled": context.get("frustumCullingEnabled"),
            "dithering": context.get("dithering"),
        },
        "scenario": metrics.get("scenario"),
        "sceneEntities": metrics.get("sceneEntities"),
        "sceneRenderables": metrics.get("sceneRenderables"),
        "vegetationInstances": metrics.get("vegetationInstances"),
        "vegetationGroups": metrics.get("vegetationGroups"),
        "measuredPresentedFrames": metrics.get("measuredPresentedFrames"),
        "headlessThroughputFps": metrics.get("fpsEquivalent"),
        "presentedFps": None,
        "presentedFpsStatus": "NOT_MEASURED_HEADLESS_NO_ANDROID_COMPOSITOR",
        "thermalSignal": "BLOCKED_BY_API",
        "thermalControl": "SOURCE_ANCHOR_DRIFT_PLUS_INTER_STAGE_COOLDOWN",
        "gpuFrame": distribution(metrics, "frame", "FILAMENT_FRAME",
                                 "SOLUM_AcceptedFrame", ""),
        "mainScene": distribution(metrics, "view", "VIEW_TOTAL", "SOLUM_MainScene", ""),
        "mainColor": distribution(metrics, "pass", "OPAQUE_COLOR",
                                  "SOLUM_MainScene", "Color Pass (opaque)"),
        "shadow": distribution(metrics, "pass", "SHADOWS",
                               "SOLUM_MainScene", "Shadow Pass"),
        "experiment": experiment,
        "experimentEffective": metrics.get("experimentEffective"),
        "overlayReceiptHash": metrics.get("overlayReceiptHash", "UNKNOWN"),
        "pngSha256": sha(png),
        "pngBytes": png.stat().st_size,
        "pssKb": metrics.get("pssKb"),
        "javaHeapUsedBytes": metrics.get("javaHeapUsedBytes"),
        "nativeHeapBytes": metrics.get("nativeHeapBytes"),
    }


def number(value: object) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def percent(candidate: float | None, baseline: float | None) -> float | None:
    if candidate is None or baseline is None or baseline == 0.0:
        return None
    return (candidate - baseline) * 100.0 / baseline


def p50(stage: dict, owner: str) -> float | None:
    item = stage.get(owner)
    return number(item.get("p50Ms")) if isinstance(item, dict) else None


def image_similarity(reference: pathlib.Path, candidate: pathlib.Path) -> dict:
    if sha(reference) == sha(candidate):
        return {"status": "AVAILABLE", "psnrDb": "inf", "ssim": 1.0}
    process = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(reference),
         "-i", str(candidate), "-lavfi", "[0:v][1:v]psnr;[0:v][1:v]ssim",
         "-f", "null", "-"],
        text=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    psnr = re.search(r"average:([0-9.]+|inf)", process.stderr)
    ssim = re.search(r"All:([0-9.]+)", process.stderr)
    if process.returncode != 0 or not psnr or not ssim:
        return {"status": "UNAVAILABLE", "reason": "FFMPEG_COMPARE_FAILED"}
    return {
        "status": "AVAILABLE",
        "psnrDb": psnr.group(1) if psnr.group(1) == "inf"
            else float(psnr.group(1)),
        "ssim": float(ssim.group(1)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a0", required=True)
    parser.add_argument("--b", required=True)
    parser.add_argument("--a1", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    parser.add_argument("--max-anchor-drift-percent", type=float, default=15.0)
    args = parser.parse_args()

    manifest = load(pathlib.Path(args.manifest))
    a0 = stage_card(pathlib.Path(args.a0))
    b = stage_card(pathlib.Path(args.b))
    a1 = stage_card(pathlib.Path(args.a1))
    stages = (a0, b, a1)
    exact_failures: list[str] = []
    for stage in stages:
        if stage["status"] != "PASS_FULL_SOURCE_CLEAN_SHARED_RUNTIME":
            exact_failures.append(f"{stage['id']}:status={stage['status']}")
        if stage["backend"] != "VULKAN":
            exact_failures.append(f"{stage['id']}:backend={stage['backend']}")
        if stage["fullScene"] is not True:
            exact_failures.append(f"{stage['id']}:fullScene={stage['fullScene']}")
        if stage["sameCode"] is not True or stage["sameAssets"] is not True:
            exact_failures.append(
                f"{stage['id']}:sameCode={stage['sameCode']}:sameAssets={stage['sameAssets']}")

    parity_keys = (
        "backend", "codeId", "context", "scenario", "vegetationInstances",
        "vegetationGroups", "measuredPresentedFrames",
    )
    for key in parity_keys:
        if a0.get(key) != b.get(key) or a0.get(key) != a1.get(key):
            exact_failures.append(
                f"parity:{key}:A0={a0.get(key)}:B={b.get(key)}:A1={a1.get(key)}")
    candidate_contract = manifest.get("candidateContract", {})
    if not isinstance(candidate_contract, dict):
        exact_failures.append("candidate_contract_not_object")
        candidate_contract = {}
    for key in ("sceneEntities", "sceneRenderables"):
        if a0.get(key) != a1.get(key):
            exact_failures.append(
                f"source_anchor_parity:{key}:A0={a0.get(key)}:A1={a1.get(key)}")
    expected_entity_delta = candidate_contract.get("sceneEntityDelta", 0)
    expected_renderable_delta = candidate_contract.get("sceneRenderableDelta", 0)
    if number(b.get("sceneEntities")) != number(a0.get("sceneEntities")) + \
            number(expected_entity_delta):
        exact_failures.append(
            f"candidate_scene_entity_delta:expected={expected_entity_delta}:"
            f"A0={a0.get('sceneEntities')}:B={b.get('sceneEntities')}")
    if number(b.get("sceneRenderables")) != number(a0.get("sceneRenderables")) + \
            number(expected_renderable_delta):
        exact_failures.append(
            f"candidate_scene_renderable_delta:expected={expected_renderable_delta}:"
            f"A0={a0.get('sceneRenderables')}:B={b.get('sceneRenderables')}")
    if a0["candidateId"] != "SOURCE" or a1["candidateId"] != "SOURCE":
        exact_failures.append("source_anchor_candidate_identity_invalid")
    expected_candidate = str(manifest.get("candidateId", ""))
    if b["candidateId"] != expected_candidate:
        exact_failures.append(
            f"candidate_identity_mismatch:expected={expected_candidate}:actual={b['candidateId']}")
    if b.get("experimentEffective") is not True:
        exact_failures.append("candidate_experiment_not_effective")
    experiment = b.get("experiment", {})
    if isinstance(experiment, dict) and experiment.get("fallback") is True:
        exact_failures.append(
            f"candidate_fallback:{experiment.get('fallbackReason', 'UNKNOWN')}")
    for key in ("fieldActualPopulation", "fieldActualPrimitives",
                "fieldRenderGroupCount", "fieldAppearanceActual",
                "candidateResidencyProfile", "optimizationCandidateResidentCount"):
        expected = candidate_contract.get(key)
        if expected is not None and experiment.get(key) != expected:
            exact_failures.append(
                f"candidate_contract:{key}:expected={expected}:actual={experiment.get(key)}")
    experiment_exact = candidate_contract.get("experimentExact", {})
    if not isinstance(experiment_exact, dict):
        exact_failures.append("candidate_contract:experimentExact_not_object")
    else:
        for key, expected in experiment_exact.items():
            if experiment.get(key) != expected:
                exact_failures.append(
                    f"candidate_contract:{key}:expected={expected}:"
                    f"actual={experiment.get(key)}")
    if isinstance(experiment, dict) and experiment.get("duplicateExecution") != 0:
        exact_failures.append(
            f"candidate_duplicate_execution={experiment.get('duplicateExecution')}")

    a0_frame = p50(a0, "gpuFrame")
    a1_frame = p50(a1, "gpuFrame")
    b_frame = p50(b, "gpuFrame")
    anchor_average = None if a0_frame is None or a1_frame is None \
        else (a0_frame + a1_frame) * 0.5
    anchor_drift = percent(a1_frame, a0_frame)
    candidate_delta = percent(b_frame, anchor_average)
    drift_valid = anchor_drift is not None and \
        abs(anchor_drift) <= args.max_anchor_drift_percent
    mechanics_pass = not exact_failures
    performance_status = "AVAILABLE" if mechanics_pass and drift_valid \
        else "PERFORMANCE_UNSTABLE" if mechanics_pass else "INVALID_MECHANICS"
    static_capture_identical = mechanics_pass and \
        a0.get("pngSha256") == b.get("pngSha256") == a1.get("pngSha256")
    a0_png = pathlib.Path(args.a0) / "termux_full_scene_source.png"
    b_png = pathlib.Path(args.b) / "termux_full_scene_source.png"
    a1_png = pathlib.Path(args.a1) / "termux_full_scene_source.png"
    image_a0_b = image_similarity(a0_png, b_png)
    image_a1_b = image_similarity(a1_png, b_png)
    image_a0_a1 = image_similarity(a0_png, a1_png)
    visual_status = "A_IDENTICAL_STATIC_CAPTURE" if static_capture_identical \
        else "PENDING_USER" if mechanics_pass else "INVALID_MECHANICS"
    result = {
        "schema": RESULT_SCHEMA,
        "candidateId": expected_candidate,
        "declaredVariable": manifest.get("declaredVariable", "UNDECLARED"),
        "mechanics": "PASS" if mechanics_pass else "FAIL",
        "failures": exact_failures,
        "performanceStatus": performance_status,
        "visualStatus": visual_status,
        "staticCaptureBitIdentical": static_capture_identical,
        "imageSimilarity": {
            "A0_vs_B": image_a0_b,
            "A1_vs_B": image_a1_b,
            "A0_vs_A1": image_a0_a1,
        },
        "sourceAnchorDriftPercent": anchor_drift,
        "sourceAnchorDriftLimitPercent": args.max_anchor_drift_percent,
        "candidateGpuFrameDeltaPercent": candidate_delta,
        "baselineInterpolatedGpuFrameP50Ms": anchor_average,
        "presentedFps": None,
        "presentedFpsStatus": "NOT_MEASURED_HEADLESS_NO_ANDROID_COMPOSITOR",
        "stages": {"A0_SOURCE": a0, "B_CANDIDATE": b, "A1_SOURCE": a1},
        "verdict": "MECHANICS_PASS_HEADLESS_PERFORMANCE_AVAILABLE_A_IDENTICAL"
            if mechanics_pass and drift_valid and static_capture_identical
            else "MECHANICS_PASS_HEADLESS_PERFORMANCE_AVAILABLE_VISUAL_PENDING"
            if mechanics_pass and drift_valid
            else "MECHANICS_PASS_PERFORMANCE_UNSTABLE_A_IDENTICAL"
            if mechanics_pass and static_capture_identical
            else "MECHANICS_PASS_PERFORMANCE_UNSTABLE_VISUAL_PENDING"
            if mechanics_pass else "FAIL_INVALID_CAPTURE",
    }
    output_json = pathlib.Path(args.output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    with output_json.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    lines = [
        "SOLUM DEVICE TWIN V3 — A0/B/A1",
        f"CANDIDATE={expected_candidate}",
        f"MECHANICS={result['mechanics']}",
        f"PERFORMANCE={performance_status}",
        f"VISUAL={visual_status}",
        f"A0_GPU_P50_MS={a0_frame}",
        f"B_GPU_P50_MS={b_frame}",
        f"A1_GPU_P50_MS={a1_frame}",
        f"SOURCE_ANCHOR_DRIFT_PERCENT={anchor_drift}",
        f"B_DELTA_VS_INTERPOLATED_SOURCE_PERCENT={candidate_delta}",
        f"A0_B_SSIM={image_a0_b.get('ssim', 'UNAVAILABLE')}",
        f"A1_B_SSIM={image_a1_b.get('ssim', 'UNAVAILABLE')}",
        f"A0_A1_SSIM={image_a0_a1.get('ssim', 'UNAVAILABLE')}",
        "PRESENTED_FPS=NOT_MEASURED_HEADLESS_NO_ANDROID_COMPOSITOR",
        "THERMAL_SIGNAL=BLOCKED_BY_API",
        f"VERDICT={result['verdict']}",
    ]
    if exact_failures:
        lines.append("FAILURES=" + " | ".join(exact_failures))
    pathlib.Path(args.output_txt).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if mechanics_pass else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("DEVICE_TWIN_V3_ANALYZE=FAIL", file=sys.stderr)
        print(f"FAIL_CLASS={type(error).__name__}", file=sys.stderr)
        print(f"FAIL_MESSAGE={error}", file=sys.stderr)
        raise
