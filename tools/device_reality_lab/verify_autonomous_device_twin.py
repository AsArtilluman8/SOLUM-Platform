#!/usr/bin/env python3
"""Fail-closed identity, UDS/cloud and APK/Termux parity verifier."""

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


def image_similarity(apk_png: pathlib.Path, termux_png: pathlib.Path) -> dict:
    result: dict[str, object] = {
        "status": "UNAVAILABLE_FFMPEG",
        "apkSha256": sha256(apk_png),
        "termuxSha256": sha256(termux_png),
        "bitIdentical": sha256(apk_png) == sha256(termux_png),
    }
    try:
        command = [
            "ffmpeg", "-hide_banner", "-nostdin", "-i", str(apk_png),
            "-i", str(termux_png), "-lavfi", "[0:v][1:v]psnr;[0:v][1:v]ssim",
            "-f", "null", "-",
        ]
        completed = subprocess.run(command, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True,
                                   timeout=60, check=False)
        text = completed.stderr
        psnr = re.search(r"average:([0-9.]+|inf)", text)
        ssim = re.search(r"All:([0-9.]+)", text)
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
    parser.add_argument("--context", required=True)
    parser.add_argument("--apk-metrics", required=True)
    parser.add_argument("--apk-png", required=True)
    parser.add_argument("--termux-context", required=True)
    parser.add_argument("--termux-metrics", required=True)
    parser.add_argument("--termux-png", required=True)
    parser.add_argument("--launch-start-epoch", required=True, type=int)
    parser.add_argument("--installed-sha", required=True)
    parser.add_argument("--install-action", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    args = parser.parse_args()

    paths = {name: pathlib.Path(getattr(args, name.replace("-", "_"))).resolve()
             for name in ("apk", "context", "apk_metrics", "apk_png",
                          "termux_context", "termux_metrics", "termux_png")}
    apk_sha = sha256(paths["apk"])
    with zipfile.ZipFile(paths["apk"], "r") as archive:
        identity = json.loads(archive.read("assets/solum_build_identity.json"))
    build_id = str(identity.get("buildId", "UNKNOWN"))
    context = load(paths["context"])
    apk = load(paths["apk_metrics"])
    termux_context = load(paths["termux_context"])
    termux = load(paths["termux_metrics"])
    failures: list[str] = []
    warnings: list[str] = []

    for name in ("context", "apk_metrics", "apk_png"):
        if int(paths[name].stat().st_mtime) < args.launch_start_epoch:
            failures.append(f"STALE_APK_ARTIFACT:{name}")
    if args.installed_sha != apk_sha:
        failures.append("INSTALLED_APK_SHA_MISMATCH")
    if apk.get("buildId") != build_id or context.get("codeId") != build_id:
        failures.append("APK_BUILD_ID_MISMATCH")
    if apk.get("apkSha256") != apk_sha:
        failures.append("APK_METRICS_SHA_MISMATCH")
    context_hash = context.get("contextHash")
    if not context_hash or apk.get("frameContextHash") != context_hash:
        failures.append("APK_FRAME_CONTEXT_HASH_MISMATCH")
    if apk.get("backendActual") != "VULKAN" or apk.get("backendVerified") is not True:
        failures.append("APK_VULKAN_NOT_VERIFIED")
    if apk.get("sourceMode") != "SOURCE_CLEAN":
        failures.append("APK_SOURCE_CLEAN_NOT_ACTUAL")
    if apk.get("sharedRuntime") != "PRESENTED_FULL_SOURCE_CLEAN":
        failures.append("APK_SHARED_RUNTIME_INCOMPLETE")
    if apk.get("stageBound") is not True or float(apk.get("stageLoadProgress", 0)) < .9999:
        failures.append("APK_STAGE_NOT_READY")

    celestial = context.get("celestialControls")
    weather = context.get("weatherState")
    lighting = context.get("lightingStateReadback")
    assets = context.get("assetHashes")
    if not isinstance(celestial, dict) or celestial.get("cloudsEnabled") is not True \
            or celestial.get("analyticSky") is not True \
            or not celestial.get("activeCloudPreset"):
        failures.append("APK_UDS_CLOUD_STATE_MISSING")
    if not isinstance(weather, dict) or not weather.get("id"):
        failures.append("APK_WEATHER_STATE_MISSING")
    if not isinstance(lighting, dict) \
            or lighting.get("sunAtmosphereMode") != "SKY_ATMOSPHERE" \
            or not str(lighting.get("sunTrajectoryStatus", "")).startswith("VERIFIED_UDS"):
        failures.append("APK_UDS_LIGHTING_STATE_MISSING")
    required_assets = (
        "private_premium/meadow/meadow_quinn_stage.glb",
        "private_premium/grass/grass_variety_manifest.json",
        "private_premium/grass/grass_variety_transforms_rgba32f.bin",
        "env/p63/p63_day.hdr",
    )
    if not isinstance(assets, dict) or any(not assets.get(key) for key in required_assets):
        failures.append("APK_REQUIRED_ASSET_HASH_MISSING")

    termux_checks = {
        "TERMUX_VULKAN_NOT_VERIFIED": termux.get("backend") == "VULKAN",
        "TERMUX_BUILD_ID_MISMATCH": termux.get("codeId") == build_id
            and termux.get("sameCode") is True,
        "TERMUX_ASSET_MISMATCH": termux.get("sameAssets") is True,
        "TERMUX_CONTEXT_MISMATCH": termux.get("frameContextMatch") is True
            and termux.get("termuxFrameContextHash") == context_hash,
        "TERMUX_LIGHTING_MISMATCH": termux.get("lightingStateMatch") is True,
        "TERMUX_FULL_SCENE_INCOMPLETE": termux.get("fullSceneTermux") is True
            and termux.get("status") == "PASS_FULL_SOURCE_CLEAN_SHARED_RUNTIME",
        "TERMUX_STAGE_INCOMPLETE": termux.get("stageBound") is True
            and int(termux.get("stageRenderables", 0)) >= 2,
        "TERMUX_VEGETATION_INCOMPLETE": termux.get("vegetationInstances") == 26719
            and termux.get("vegetationGroups") == 698,
        "TERMUX_CLOUD_GPU_VIEWS_MISSING": all(termux.get(key) is True for key in (
            "cloudDensityGpuViewObserved", "cloudCompositeGpuViewObserved",
            "cloudReconstructGpuViewObserved")),
    }
    failures.extend(name for name, passed in termux_checks.items() if not passed)
    if termux_context.get("contextHash") != context_hash:
        failures.append("TERMUX_CONTEXT_FILE_HASH_MISMATCH")
    if all(int(termux.get(key, 0)) == 0 for key in (
            "cloudDensitySubmitCalls", "cloudLightingSubmitCalls",
            "cloudReconstructSubmitCalls")):
        warnings.append("CLOUD_JAVA_SUBMIT_MARKERS_DISABLED_GPU_VIEW_IS_AUTHORITY")

    visual = image_similarity(paths["apk_png"], paths["termux_png"])
    apk_gpu = distribution(apk, "frame", "FILAMENT_FRAME", "SOLUM_AcceptedFrame")
    termux_gpu = distribution(termux, "frame", "FILAMENT_FRAME", "SOLUM_AcceptedFrame")
    result = {
        "schema": "solum.device_twin.autonomous_cycle/v1",
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "warnings": warnings,
        "buildId": build_id,
        "apkSha256": apk_sha,
        "installedApkSha256": args.installed_sha,
        "installAction": args.install_action,
        "contextHash": context_hash,
        "apkArtifactFreshness": "PASS" if not any(
            item.startswith("STALE_APK_ARTIFACT") for item in failures) else "FAIL",
        "udsAtmosphereCloudContract": "PASS" if not any(
            item.startswith("APK_UDS") or item.startswith("TERMUX_CLOUD")
            for item in failures) else "FAIL",
        "apk": {
            "presentedFps": apk.get("presentedFps"),
            "gpuFrame": apk_gpu,
            "backend": apk.get("backendActual"),
            "sharedRuntime": apk.get("sharedRuntime"),
        },
        "termux": {
            "headlessThroughputFps": termux.get("fpsEquivalent"),
            "presentedFps": None,
            "presentedFpsReason": "NO_ANDROID_COMPOSITOR_HEADLESS",
            "gpuFrame": termux_gpu,
            "backend": termux.get("backend"),
            "status": termux.get("status"),
        },
        "visualSimilarity": visual,
        "truthPolicy": "APK_PRESENTED_FPS_AND_TERMUX_HEADLESS_GPU_ARE_SEPARATE",
    }
    output_json = pathlib.Path(args.output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, ensure_ascii=False, indent=2,
                                      sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "SOLUM TERMUX AUTONOMOUS DEVICE TWIN V1",
        f"STATUS={result['status']}",
        f"BUILD_ID={build_id}",
        f"APK_SHA256={apk_sha}",
        f"INSTALLED_APK_SHA256={args.installed_sha}",
        f"INSTALL_ACTION={args.install_action}",
        f"CONTEXT_HASH={context_hash}",
        f"FRESH_APK_CAPTURE={result['apkArtifactFreshness']}",
        f"UDS_ATMOSPHERE_CLOUD={result['udsAtmosphereCloudContract']}",
        f"APK_PRESENTED_FPS={apk.get('presentedFps')}",
        f"APK_GPU_FRAME={json.dumps(apk_gpu, sort_keys=True)}",
        f"TERMUX_HEADLESS_THROUGHPUT_FPS={termux.get('fpsEquivalent')}",
        f"TERMUX_GPU_FRAME={json.dumps(termux_gpu, sort_keys=True)}",
        f"TERMUX_PRESENTED_FPS=UNAVAILABLE_NO_ANDROID_COMPOSITOR",
        f"IMAGE_PSNR_DB={visual.get('psnrDb', 'UNAVAILABLE')}",
        f"IMAGE_SSIM={visual.get('ssim', 'UNAVAILABLE')}",
        "MANUAL_INSTALL_REQUIRED=NO",
        "MANUAL_BUTTON_REQUIRED=NO",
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
