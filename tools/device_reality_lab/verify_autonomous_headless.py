#!/usr/bin/env python3
"""Verify a fresh APK bootstrap and matched real-Mali Termux replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import subprocess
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
                 accepted_passes: tuple[str, ...] = ()) -> dict | None:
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


def percent(test: object, reference: object) -> float | None:
    a, b = finite(test), finite(reference)
    if a is None or b is None or b == 0:
        return None
    return (a - b) * 100.0 / b


def image_similarity(a: pathlib.Path, b: pathlib.Path) -> dict:
    a_sha, b_sha = sha256(a), sha256(b)
    result: dict[str, object] = {
        "status": "BIT_IDENTICAL" if a_sha == b_sha else "NUMERIC_PENDING",
        "aSha256": a_sha,
        "bSha256": b_sha,
        "bitIdentical": a_sha == b_sha,
    }
    if a_sha == b_sha:
        result.update({"psnrDb": math.inf, "ssim": 1.0})
        return result
    try:
        completed = subprocess.run([
            "ffmpeg", "-hide_banner", "-nostdin", "-i", str(a), "-i", str(b),
            "-lavfi", "[0:v][1:v]psnr;[0:v][1:v]ssim", "-f", "null", "-",
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=60, check=False)
        psnr = re.search(r"average:([0-9.]+|inf)", completed.stderr)
        ssim = re.search(r"All:([0-9.]+)", completed.stderr)
        if completed.returncode == 0 and psnr and ssim:
            result.update({
                "status": "NUMERIC_AVAILABLE",
                "psnrDb": math.inf if psnr.group(1) == "inf"
                    else float(psnr.group(1)),
                "ssim": float(ssim.group(1)),
            })
        else:
            result["status"] = f"UNAVAILABLE_FFMPEG_EXIT_{completed.returncode}"
    except (OSError, subprocess.TimeoutExpired) as error:
        result["status"] = f"UNAVAILABLE_{type(error).__name__}"
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True)
    parser.add_argument("--primer", required=True)
    parser.add_argument("--a", required=True)
    parser.add_argument("--b", required=True)
    parser.add_argument("--visual-reference", required=True)
    parser.add_argument("--fixture-receipt", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    args = parser.parse_args()

    apk_path = pathlib.Path(args.apk).resolve()
    primer_dir = pathlib.Path(args.primer)
    a_dir, b_dir = pathlib.Path(args.a), pathlib.Path(args.b)
    primer_metrics = load(primer_dir / "termux_full_scene_metrics.json")
    primer_context = load(primer_dir / "termux_frame_context_readback.json")
    a_metrics = load(a_dir / "termux_full_scene_metrics.json")
    b_metrics = load(b_dir / "termux_full_scene_metrics.json")
    a_context = load(a_dir / "termux_frame_context_readback.json")
    b_context = load(b_dir / "termux_frame_context_readback.json")
    fixture_receipt = load(pathlib.Path(args.fixture_receipt))
    with zipfile.ZipFile(apk_path, "r") as archive:
        build_id = str(json.loads(
            archive.read("assets/solum_build_identity.json")).get("buildId", "UNKNOWN"))
    apk_sha = sha256(apk_path)
    failures: list[str] = []
    warnings: list[str] = []

    for label, metrics in (("P0", primer_metrics), ("A0", a_metrics),
                           ("A1", b_metrics)):
        checks = {
            f"{label}_VULKAN_NOT_VERIFIED": metrics.get("backend") == "VULKAN",
            f"{label}_BUILD_ID_MISMATCH": metrics.get("codeId") == build_id,
            f"{label}_FULL_SCENE_INCOMPLETE": metrics.get("fullSceneTermux") is True
                and metrics.get("status") == "PASS_FULL_SOURCE_CLEAN_SHARED_RUNTIME",
            f"{label}_STAGE_INCOMPLETE": metrics.get("stageBound") is True
                and int(metrics.get("stageRenderables", 0)) >= 2,
            f"{label}_VEGETATION_INCOMPLETE": metrics.get("vegetationInstances") == 26719
                and metrics.get("vegetationGroups") == 698,
            f"{label}_CLOUD_GPU_VIEWS_MISSING": all(metrics.get(key) is True for key in (
                "cloudDensityGpuViewObserved", "cloudCompositeGpuViewObserved",
                "cloudReconstructGpuViewObserved")),
        }
        failures.extend(name for name, passed in checks.items() if not passed)
        if all(int(metrics.get(key, 0)) == 0 for key in (
                "cloudDensitySubmitCalls", "cloudLightingSubmitCalls",
                "cloudReconstructSubmitCalls")):
            warnings.append(
                f"{label}_CLOUD_JAVA_SUBMIT_MARKERS_DISABLED_GPU_VIEW_IS_AUTHORITY")

    celestial = primer_context.get("celestialControls")
    weather = primer_context.get("weatherState")
    lighting = primer_context.get("lightingStateReadback")
    if not isinstance(celestial, dict) or celestial.get("cloudsEnabled") is not True \
            or celestial.get("analyticSky") is not True \
            or not celestial.get("activeCloudPreset"):
        failures.append("BOOTSTRAP_UDS_CLOUD_STATE_MISSING")
    if not isinstance(weather, dict) or not weather.get("id"):
        failures.append("BOOTSTRAP_WEATHER_STATE_MISSING")
    if not isinstance(lighting, dict) \
            or lighting.get("sunAtmosphereMode") != "SKY_ATMOSPHERE" \
            or not str(lighting.get("sunTrajectoryStatus", "")).startswith("VERIFIED_UDS"):
        failures.append("BOOTSTRAP_UDS_LIGHTING_STATE_MISSING")
    context_hash = primer_context.get("contextHash")
    if not context_hash or a_context.get("contextHash") != context_hash \
            or b_context.get("contextHash") != context_hash \
            or a_metrics.get("requestedFrameContextHash") != context_hash \
            or b_metrics.get("requestedFrameContextHash") != context_hash \
            or a_metrics.get("frameContextMatch") is not True \
            or b_metrics.get("frameContextMatch") is not True \
            or a_metrics.get("lightingStateMatch") is not True \
            or b_metrics.get("lightingStateMatch") is not True \
            or a_metrics.get("sameCode") is not True \
            or b_metrics.get("sameCode") is not True \
            or a_metrics.get("sameAssets") is not True \
            or b_metrics.get("sameAssets") is not True:
        failures.append("MATCHED_REPLAY_CONTEXT_OR_ASSET_PARITY_FAILED")

    a_gpu = distribution(a_metrics, "frame", "FILAMENT_FRAME", "SOLUM_AcceptedFrame")
    b_gpu = distribution(b_metrics, "frame", "FILAMENT_FRAME", "SOLUM_AcceptedFrame")
    a_p50 = a_gpu.get("p50Ms") if isinstance(a_gpu, dict) else None
    b_p50 = b_gpu.get("p50Ms") if isinstance(b_gpu, dict) else None
    anchor_drift = percent(b_p50, a_p50)
    if anchor_drift is None or abs(anchor_drift) > 15.0:
        failures.append("PERFORMANCE_ANCHOR_UNSTABLE_OVER_15_PERCENT")
    visual = image_similarity(a_dir / "termux_full_scene_source.png",
                              b_dir / "termux_full_scene_source.png")
    reference_visual = image_similarity(
        pathlib.Path(args.visual_reference),
        a_dir / "termux_full_scene_source.png")
    reference_ssim = finite(reference_visual.get("ssim"))
    if reference_ssim is None or reference_ssim < 0.65:
        failures.append("ACCEPTED_UDS_VISUAL_REFERENCE_SSIM_BELOW_0_65")
    if fixture_receipt.get("status") != "PASS" \
            or fixture_receipt.get("boundBuildId") != build_id:
        failures.append("ACCEPTED_VISUAL_FIXTURE_BINDING_INVALID")
    result = {
        "schema": "solum.device_twin.autonomous_headless/v1",
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "warnings": warnings,
        "buildId": build_id,
        "apkSha256": apk_sha,
        "execution": "APK_BYTECODE_NATIVE_LIBS_APP_PROCESS_REAL_MALI_VULKAN",
        "manualUserAction": "NONE",
        "androidActivityControl": "UNAVAILABLE_BINDER_UID_10333_NO_ADB_NO_TERMUX_AM_SOCKET",
        "contextHash": context_hash,
        "udsAtmosphereCloud": "PASS" if not any(
            "UDS" in item or "CLOUD_GPU" in item for item in failures) else "FAIL",
        "p0Primer": {
            "headlessThroughputFps": primer_metrics.get("fpsEquivalent"),
            "performanceEvidence": False,
        },
        "a0": {"headlessThroughputFps": a_metrics.get("fpsEquivalent"), "gpuFrame": a_gpu},
        "a1": {"headlessThroughputFps": b_metrics.get("fpsEquivalent"), "gpuFrame": b_gpu},
        "gpuP50AnchorDriftPercent": anchor_drift,
        "visualSimilarity": visual,
        "acceptedVisualReferenceSimilarity": reference_visual,
        "visualFixtureBinding": fixture_receipt,
        "presentedFps": None,
        "presentedFpsReason": "ANDROID_ACTIVITY_COMPOSITOR_IS_SEPARATE_FINAL_DEVICE_GATE",
        "capability": {
            "agentBuildsCanonicalApk": True,
            "agentExecutesNewApkWithoutInstall": True,
            "agentMeasuresPhysicalGpu": True,
            "agentRunsMatchedCandidateAba": True,
            "agentInstallsOrLaunchesAndroidActivity": False,
        },
    }
    out_json = pathlib.Path(args.output_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2,
                                   sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "SOLUM TERMUX AUTONOMOUS DEVICE TWIN V1",
        f"STATUS={result['status']}",
        f"BUILD_ID={build_id}",
        f"APK_SHA256={apk_sha}",
        f"EXECUTION={result['execution']}",
        f"CONTEXT_HASH={context_hash}",
        f"UDS_ATMOSPHERE_CLOUD={result['udsAtmosphereCloud']}",
        f"P0_PRIMER_HEADLESS_THROUGHPUT_FPS={primer_metrics.get('fpsEquivalent')}",
        "P0_PRIMER_PERFORMANCE_EVIDENCE=NO",
        f"A0_HEADLESS_THROUGHPUT_FPS={a_metrics.get('fpsEquivalent')}",
        f"A1_HEADLESS_THROUGHPUT_FPS={b_metrics.get('fpsEquivalent')}",
        f"A0_GPU_FRAME={json.dumps(a_gpu, sort_keys=True)}",
        f"A1_GPU_FRAME={json.dumps(b_gpu, sort_keys=True)}",
        f"GPU_P50_ANCHOR_DRIFT_PERCENT={result['gpuP50AnchorDriftPercent']}",
        f"IMAGE_BIT_IDENTICAL={visual.get('bitIdentical')}",
        f"IMAGE_PSNR_DB={visual.get('psnrDb', 'UNAVAILABLE')}",
        f"IMAGE_SSIM={visual.get('ssim', 'UNAVAILABLE')}",
        f"ACCEPTED_VISUAL_REFERENCE_PSNR_DB={reference_visual.get('psnrDb', 'UNAVAILABLE')}",
        f"ACCEPTED_VISUAL_REFERENCE_SSIM={reference_visual.get('ssim', 'UNAVAILABLE')}",
        "MANUAL_BUILD_REQUIRED=NO",
        "MANUAL_APK_INSTALL_REQUIRED=NO_FOR_HEADLESS_CYCLE",
        "MANUAL_BUTTON_REQUIRED=NO",
        "PHYSICAL_GPU_MEASUREMENT=YES",
        "ANDROID_PRESENTED_FPS=UNAVAILABLE_SEPARATE_FINAL_DEVICE_GATE",
        f"ANDROID_ACTIVITY_CONTROL={result['androidActivityControl']}",
    ]
    if warnings:
        lines.append("WARNINGS=" + " | ".join(warnings))
    if failures:
        lines.append("FAILURES=" + " | ".join(failures))
    pathlib.Path(args.output_txt).write_text("\n".join(lines) + "\n",
                                             encoding="utf-8")
    print("\n".join(lines))
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
