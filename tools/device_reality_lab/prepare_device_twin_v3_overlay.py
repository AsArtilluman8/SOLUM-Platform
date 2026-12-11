#!/usr/bin/env python3
"""Prepare one atomic Device Twin runtime overlay without repackaging the APK."""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import zipfile


SCHEMA = "solum.device_twin.hot_overlay/v1"
RUNTIME_SCHEMA = "solum.device_twin.runtime_config/v1"
HARNESS_CLASS_GLOBS = (
    "com/solum/engine/runtime/SolumDeviceTwinHeadlessRunner*.class",
    "com/solum/engine/runtime/SolumFrameContext*.class",
    "com/solum/engine/runtime/SolumDeviceTwinExperiment*.class",
    "com/solum/engine/runtime/SolumDeviceTwinNoopExperiment*.class",
)


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_hash(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_json(path: pathlib.Path) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def read_apk_build_id(apk: pathlib.Path) -> str:
    with zipfile.ZipFile(apk, "r") as archive:
        value = json.loads(archive.read("assets/solum_build_identity.json"))
    return str(value.get("buildId", "UNKNOWN"))


def safe_target(value: str, kind: str) -> str:
    normalized = value.replace("\\", "/").strip("/")
    parts = pathlib.PurePosixPath(normalized).parts
    if not normalized or ".." in parts or "." in parts:
        raise ValueError(f"{kind}_target_invalid:{value}")
    return normalized


def source_path(root: pathlib.Path, value: str) -> pathlib.Path:
    candidate = pathlib.Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    if not candidate.is_file():
        raise FileNotFoundError(f"overlay_source_missing:{candidate}")
    return candidate


def verify_declared_hash(entry: dict, path: pathlib.Path) -> str:
    actual = sha256_file(path)
    expected = str(entry.get("sha256", "")).lower()
    if expected and expected != actual:
        raise ValueError(
            f"overlay_source_hash_mismatch:{path}:expected={expected}:actual={actual}")
    return actual


def select_d8(sdk: pathlib.Path) -> pathlib.Path:
    preferred = sdk / "build-tools" / "35.0.0" / "d8"
    if preferred.is_file() and os.access(preferred, os.X_OK):
        return preferred
    candidates = sorted((sdk / "build-tools").glob("*/d8"), reverse=True)
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError("device_twin_d8_missing")


def collect_classes(class_root: pathlib.Path, patterns: list[str]) -> list[pathlib.Path]:
    classes: dict[str, pathlib.Path] = {}
    for pattern in patterns:
        if pathlib.PurePosixPath(pattern).is_absolute() or ".." in pathlib.PurePosixPath(pattern).parts:
            raise ValueError(f"java_class_glob_invalid:{pattern}")
        matched = sorted(glob.glob(str(class_root / pattern)))
        if not matched:
            raise FileNotFoundError(f"java_class_glob_empty:{pattern}")
        for item in matched:
            path = pathlib.Path(item).resolve()
            if not path.is_file() or class_root not in path.parents:
                raise ValueError(f"java_class_outside_root:{path}")
            classes[str(path.relative_to(class_root))] = path
    return [classes[key] for key in sorted(classes)]


def build_dex_overlay(
        d8: pathlib.Path, android_jar: pathlib.Path, apk: pathlib.Path,
        output: pathlib.Path, classes: list[pathlib.Path]) -> None:
    command = [
        str(d8), "--release", "--min-api", "26",
        "--lib", str(android_jar), "--classpath", str(apk),
        "--output", str(output),
    ] + [str(path) for path in classes]
    process = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, check=False)
    if process.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        bounded = process.stdout[-12000:]
        raise RuntimeError(
            f"device_twin_d8_failed:exit={process.returncode}\n{bounded}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--manifest", default="NONE")
    parser.add_argument("--stage", choices=("SOURCE", "CANDIDATE"), required=True)
    parser.add_argument("--stage-id", required=True)
    parser.add_argument("--temp-root", required=True)
    parser.add_argument("--lib-dir", required=True)
    parser.add_argument("--runtime-config", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    apk = pathlib.Path(args.apk).resolve()
    temp_root = pathlib.Path(args.temp_root).resolve()
    lib_dir = pathlib.Path(args.lib_dir).resolve()
    runtime_config_path = pathlib.Path(args.runtime_config).resolve()
    receipt_path = pathlib.Path(args.receipt).resolve()
    if not apk.is_file():
        raise FileNotFoundError(f"canonical_apk_missing:{apk}")
    temp_root.mkdir(parents=True, exist_ok=True)
    lib_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict = {
        "schema": SCHEMA,
        "candidateId": "SOURCE",
        "declaredVariable": "NONE",
        "javaClassGlobs": [],
        "assets": [],
        "nativeLibraries": [],
        "scenario": {"id": "STATIC", "deltaSeconds": 0.0},
    }
    manifest_path = None
    if args.manifest != "NONE":
        manifest_path = pathlib.Path(args.manifest).resolve()
        manifest = load_json(manifest_path)
        if manifest.get("schema") != SCHEMA:
            raise ValueError("device_twin_overlay_manifest_schema_invalid")

    apk_sha = sha256_file(apk)
    apk_build_id = read_apk_build_id(apk)
    expected_apk_sha = str(manifest.get("baseApkSha256", "")).lower()
    expected_build_id = str(manifest.get("baseBuildId", ""))
    if expected_apk_sha and expected_apk_sha != apk_sha:
        raise ValueError(
            f"base_apk_sha_mismatch:expected={expected_apk_sha}:actual={apk_sha}")
    if expected_build_id and expected_build_id != apk_build_id:
        raise ValueError(
            f"base_build_id_mismatch:expected={expected_build_id}:actual={apk_build_id}")

    candidate = args.stage == "CANDIDATE"
    candidate_id = str(manifest.get("candidateId", "UNNAMED_CANDIDATE")) if candidate else "SOURCE"
    declared_variable = str(manifest.get("declaredVariable", "UNDECLARED")) \
        if candidate else "NONE_SOURCE_CONTROL"
    scenario = manifest.get("scenario", {"id": "STATIC", "deltaSeconds": 0.0})
    if not isinstance(scenario, dict):
        raise ValueError("device_twin_scenario_object_required")

    sdk = pathlib.Path(os.environ.get(
        "ANDROID_SDK_ROOT", os.environ.get(
            "ANDROID_HOME", "/data/data/com.termux/files/home/android-sdk"))).resolve()
    d8 = select_d8(sdk)
    android_jar = sdk / "platforms" / "android-34" / "android.jar"
    class_root = root / "apps" / "engine" / "build" / "intermediates" / \
        "javac" / "debug" / "compileDebugJavaWithJavac" / "classes"
    if not android_jar.is_file() or not class_root.is_dir():
        raise FileNotFoundError("device_twin_java_overlay_prerequisite_missing")
    patterns = list(HARNESS_CLASS_GLOBS)
    parity_patterns = manifest.get("sourceParityJavaClassGlobs", [])
    if not isinstance(parity_patterns, list):
        raise ValueError("sourceParityJavaClassGlobs_array_required")
    # A destructive oracle may need a narrow owner method that is absent from the canonical APK.
    # Overlay that owner into SOURCE and candidate processes alike so class initialization and
    # resident diagnostic packages are not hidden A/B variables.
    patterns.extend(str(item) for item in parity_patterns)
    if candidate:
        candidate_patterns = manifest.get("javaClassGlobs", [])
        if not isinstance(candidate_patterns, list):
            raise ValueError("javaClassGlobs_array_required")
        patterns.extend(str(item) for item in candidate_patterns)
    classes = collect_classes(class_root, patterns)
    dex_overlay = temp_root / "device_twin_runtime_overlay.zip"
    build_dex_overlay(d8, android_jar, apk, dex_overlay, classes)

    asset_receipts: list[dict] = []
    asset_overlay_path = ""
    assets = manifest.get("assets", []) if candidate else []
    if not isinstance(assets, list):
        raise ValueError("assets_array_required")
    if assets:
        asset_overlay = temp_root / "device_twin_asset_overlay.zip"
        with zipfile.ZipFile(asset_overlay, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for raw in assets:
                if not isinstance(raw, dict):
                    raise ValueError("asset_entry_object_required")
                source = source_path(root, str(raw.get("source", "")))
                target = safe_target(str(raw.get("target", "")), "asset")
                actual_sha = verify_declared_hash(raw, source)
                archive.write(source, "assets/" + target)
                asset_receipts.append({
                    "path": target,
                    "sha256": actual_sha,
                    "source": str(source),
                })
        asset_overlay_path = str(asset_overlay)

    native_receipts: list[dict] = []
    native_entries = manifest.get("nativeLibraries", []) if candidate else []
    if not isinstance(native_entries, list):
        raise ValueError("nativeLibraries_array_required")
    for raw in native_entries:
        if not isinstance(raw, dict):
            raise ValueError("native_library_entry_object_required")
        source = source_path(root, str(raw.get("source", "")))
        target = safe_target(str(raw.get("target", "")), "native")
        if "/" in target or not target.startswith("lib") or not target.endswith(".so"):
            raise ValueError(f"native_target_invalid:{target}")
        destination = lib_dir / target
        if not destination.exists() and not bool(raw.get("allowNew", False)):
            raise ValueError(f"native_target_not_in_base_apk:{target}")
        actual_sha = verify_declared_hash(raw, source)
        shutil.copyfile(source, destination)
        if sha256_file(destination) != actual_sha:
            raise IOError(f"native_overlay_copy_verify_failed:{target}")
        native_receipts.append({
            "target": target,
            "sha256": actual_sha,
            "source": str(source),
        })

    experiment_class = str(manifest.get("experimentClass", "")) if candidate else ""
    experiment_config = manifest.get("experimentConfig", {}) if candidate else {}
    if not isinstance(experiment_config, dict):
        raise ValueError("experimentConfig_object_required")
    semantic_receipt = {
        "schema": RUNTIME_SCHEMA,
        "stageId": args.stage_id,
        "stageKind": args.stage,
        "candidateId": candidate_id,
        "declaredVariable": declared_variable,
        "baseApkSha256": apk_sha,
        "baseBuildId": apk_build_id,
        "manifestSha256": sha256_file(manifest_path) if manifest_path else "NONE",
        "javaClasses": [
            {"path": str(path.relative_to(class_root)), "sha256": sha256_file(path)}
            for path in classes
        ],
        "dexSha256": sha256_file(dex_overlay),
        "assets": asset_receipts,
        "nativeLibraries": native_receipts,
        "experimentClass": experiment_class or "NONE",
        "experimentConfig": experiment_config,
        "requireExperimentEffective": bool(
            manifest.get("requireExperimentEffective", bool(experiment_class))) if candidate else False,
        "scenario": scenario,
    }
    receipt_hash = canonical_hash(semantic_receipt)
    receipt = dict(semantic_receipt)
    receipt["overlayReceiptHash"] = receipt_hash
    receipt["dexPath"] = str(dex_overlay)
    receipt["assetOverlayPath"] = asset_overlay_path
    receipt["libDir"] = str(lib_dir)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with receipt_path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")

    runtime_config = {
        "schema": RUNTIME_SCHEMA,
        "stageId": args.stage_id,
        "candidateId": candidate_id,
        "declaredVariable": declared_variable,
        "baseApkSha256": apk_sha,
        "baseBuildId": apk_build_id,
        "overlayReceiptHash": receipt_hash,
        "javaOverlayActive": True,
        "sourceParityJavaOverlayActive": bool(parity_patterns),
        "candidateJavaOverlayActive": candidate and bool(manifest.get("javaClassGlobs", [])),
        "assetOverlayActive": bool(asset_receipts),
        "nativeOverlayActive": bool(native_receipts),
        "assetOverlayPath": asset_overlay_path,
        "assetProbes": [
            {"path": item["path"], "sha256": item["sha256"]}
            for item in asset_receipts
        ],
        "experimentClass": experiment_class,
        "experimentConfig": experiment_config,
        "requireExperimentEffective": semantic_receipt["requireExperimentEffective"],
        "scenario": scenario,
    }
    runtime_config_path.parent.mkdir(parents=True, exist_ok=True)
    with runtime_config_path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(runtime_config, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")

    print(f"DEVICE_TWIN_V3_STAGE={args.stage_id}")
    print(f"DEVICE_TWIN_V3_CANDIDATE={candidate_id}")
    print(f"DEVICE_TWIN_V3_OVERLAY_RECEIPT_SHA256={receipt_hash}")
    print(f"DEVICE_TWIN_V3_DEX={dex_overlay}")
    print(f"DEVICE_TWIN_V3_ASSET_OVERLAY={'ACTIVE' if asset_receipts else 'NONE'}")
    print(f"DEVICE_TWIN_V3_NATIVE_OVERLAY={'ACTIVE' if native_receipts else 'NONE'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"DEVICE_TWIN_V3_PREPARE=FAIL", file=sys.stderr)
        print(f"FAIL_CLASS={type(error).__name__}", file=sys.stderr)
        print(f"FAIL_MESSAGE={error}", file=sys.stderr)
        raise
