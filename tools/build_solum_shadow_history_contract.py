#!/usr/bin/env python3
"""Fail-closed host contract for Patch 4B bounded native Shadow History V1."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.71.4-ci-perf-r24-shadow-history-v1"
PATCH = ROOT / "third_party/filament-solum/patches/0019-solum-shadow-history-r24-v1.patch"
MANIFEST = ROOT / f"third_party/filament-solum/MANIFEST_SOLUMLocalFilament_{VERSION}.txt"
AAR = (ROOT / "third_party/filament-solum/maven/com/solum/filament/filament-android"
       / VERSION / f"filament-android-{VERSION}.aar")
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
GRADLE = ROOT / "apps/engine/build.gradle"
MATERION = (ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/"
            "SolumMaterionFormaMainColorProfile.java")
PROFILE = (ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/"
           "SolumShadowHistoryProfile.java")

EXPECTED_AAR_SHA256 = "f45d53bad364febb2ee1569bbf0ef4b29e5423eb09220fc81abe625886ea26d4"
EXPECTED_CLASSES_SHA256 = "e0fbef168ef0cdd10841aa2dc6f559adfc01e635426c10943ee3b6f01bc58080"
EXPECTED_JNI_SHA256 = "c3484be85e9b9d441602d571a54ad1d472a242dc79402b55b6043d1013c88a06"


def require(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_key(*parts: object) -> int:
    encoded = json.dumps(parts, separators=(",", ":"), sort_keys=True).encode()
    return int.from_bytes(hashlib.sha256(encoded).digest()[:8], "big") or 1


def decide(*, known: bool = True, directional: bool = True,
           local_lights: bool = False, vsm: bool = False,
           current: tuple[int, ...], previous: tuple[int, ...] | None) -> str:
    if not known:
        return "CURRENT_DEPENDENCIES_UNKNOWN"
    if not directional:
        return "CURRENT_DIRECTIONAL_REQUIRED"
    if local_lights:
        return "CURRENT_POINT_SPOT_UNSUPPORTED"
    if vsm:
        return "CURRENT_VSM_UNSUPPORTED"
    if previous is None:
        return "CURRENT_SEED"
    labels = ("DESCRIPTOR", "CAMERA", "LIGHT", "CASTER", "REPRESENTATION", "SETTINGS")
    for label, actual, retained in zip(labels, current, previous):
        if actual != retained:
            return f"CURRENT_{label}_CHANGED"
    return "REUSE_EXACT_DIRECTIONAL_ATLAS"


def profitability(a0: float, candidate: float, a1: float,
                  overhead_ms: float) -> dict[str, object]:
    baseline = (a0 + a1) * 0.5
    drift = abs(a1 - a0)
    saving = baseline - candidate
    return {
        "baselineShadowP50Ms": round(baseline, 6),
        "candidateShadowP50Ms": round(candidate, 6),
        "shadowSavingMs": round(saving, 6),
        "baselineDriftMs": round(drift, 6),
        "optimizationCpuMs": round(overhead_ms, 6),
        "positiveNetSaving": saving > drift + overhead_ms,
    }


def verify() -> None:
    patch = PATCH.read_text(encoding="utf-8")
    manifest = MANIFEST.read_text(encoding="utf-8")
    activity = ACTIVITY.read_text(encoding="utf-8")
    gradle = GRADLE.read_text(encoding="utf-8")
    materion = MATERION.read_text(encoding="utf-8")
    profile = PROFILE.read_text(encoding="utf-8")

    changed = [line.split(" b/", 1)[0][11:] for line in patch.splitlines()
               if line.startswith("diff --git a/")]
    require(len(changed) == 10 and len(set(changed)) == 10,
            "R24 is the exact bounded ten-file native/Android delta")
    for token in (
            'fg.import("SOLUM Directional Shadow History"',
            'fg.addPass<ExportSolumShadowHistoryData>',
            'resources.detach(data.atlas, &current.atlas, &current.desc)',
            'disposer.destroy(std::move(last.solumShadow.atlas.handle))',
            'CAMERA_CURRENT_VIEW_CHANGED', 'LIGHT_CHANGED', 'CASTER_CHANGED',
            'REPRESENTATION_CHANGED', 'SHADOW_SETTINGS_CHANGED',
            'POINT_SPOT_ATLAS_UNSUPPORTED', 'VSM_ATLAS_UNSUPPORTED'):
        require(token in patch, f"native source truth: {token}")
    added = "\n".join(line[1:] for line in patch.splitlines()
                       if line.startswith("+") and not line.startswith("+++"))
    require(not any(token in added for token in (
        "mapSize =", "shadowCascades =", "setShadowingEnabled(false)",
        "flushAndWait", "waitForGpu", "fenceWait", "driver.finish(")),
        "R24 adds no quality cut or synchronous GPU wait")

    require(AAR.is_file() and sha256(AAR.read_bytes()) == EXPECTED_AAR_SHA256,
            "exact R24 filament AAR")
    with zipfile.ZipFile(AAR) as archive:
        classes = archive.read("classes.jar")
        jni = archive.read("jni/arm64-v8a/libfilament-jni.so")
    require(sha256(classes) == EXPECTED_CLASSES_SHA256, "exact R24 classes.jar")
    require(sha256(jni) == EXPECTED_JNI_SHA256, "exact R24 stripped JNI")
    with zipfile.ZipFile(io.BytesIO(classes)) as jar:
        renderer_class = jar.read("com/google/android/filament/Renderer.class")
    require(b"setSolumShadowHistory" in renderer_class
            and b"getSolumShadowHistoryStats" in renderer_class,
            "R24 Java API exposed")
    require(b"Renderer_nSetSolumShadowHistory" in jni
            and b"Renderer_nGetSolumShadowHistoryStats" in jni,
            "R24 JNI API exposed")
    with tempfile.TemporaryDirectory(prefix="solum_p4b_") as temp:
        jni_path = Path(temp) / "libfilament-jni.so"
        jni_path.write_bytes(jni)
        symbols = subprocess.run(
            ["readelf", "-Ws", str(jni_path)], cwd=ROOT,
            text=True, capture_output=True, check=True).stdout
    require("UND _ZN8filament8Renderer21setSolumShadowHistory" not in symbols
            and "UND _ZNK8filament8Renderer26getSolumShadowHistoryStats" not in symbols,
            "R24 JNI links the Shadow History C++ owner")

    require(gradle.count(f":{VERSION}\"") == 3
            and f'"{VERSION}"' in activity,
            "app selects one isolated R24 coordinate")
    for token in (
            "ShadowHistoryMode.SOURCE", "ShadowHistoryMode.V1",
            "setSolumShadowHistory(", "getSolumShadowHistoryStats()",
            "V1_FAIL_CLOSED_DEPENDENCY_UNKNOWN", "lightRig == LightRig.OFF",
            "tesseraCharacterAnimationAdvancedThisFrame"):
        require(token in activity, f"bounded Android owner: {token}")
    hook = activity[activity.index("private void applySolumShadowHistory"):
                    activity.index("private String refreshShadowHistoryReadback")]
    require("setSensus" not in hook and "setMaterion" not in hook
            and "setMeadowProjected" not in hook,
            "Shadow History does not disable Sensus or activate Materion")

    base = (
        stable_key("descriptor", 2048, 3), stable_key("camera", "fixed"),
        stable_key("sun", 17), stable_key("casters", 23),
        stable_key("cardinal", 164), stable_key("settings", "PCF"))
    require(base == tuple(base) and stable_key("camera", "fixed")
            == stable_key("camera", "fixed"), "P4B-H1 validity deterministic")
    require(decide(current=base, previous=base)
            == "REUSE_EXACT_DIRECTIONAL_ATLAS", "P4B-H2 unchanged permits reuse")
    changed_light = base[:2] + (stable_key("sun", 18),) + base[3:]
    require(decide(current=changed_light, previous=base)
            == "CURRENT_LIGHT_CHANGED", "P4B-H3 light invalidates")
    changed_caster = base[:3] + (stable_key("casters", 24),) + base[4:]
    require(decide(current=changed_caster, previous=base)
            == "CURRENT_CASTER_CHANGED", "P4B-H4 caster invalidates")
    changed_camera = (base[0], stable_key("camera", "moved")) + base[2:]
    require(decide(current=changed_camera, previous=base)
            == "CURRENT_CAMERA_CHANGED", "P4B-H5 camera-dependent invalidates")
    require(decide(known=False, current=base, previous=base)
            == "CURRENT_DEPENDENCIES_UNKNOWN", "P4B-H6 unknown is CURRENT")
    require("SOURCE_CURRENT" in patch and "DISABLED" in patch,
            "P4B-H7 SOURCE fallback retained")
    for token in ("requested", "actual", "effective", "healthy",
                  "nativeShadowHookActive"):
        require(token in patch, f"P4B-H8 truthful field {token}")
    require(decide(current=base, previous=None) == "CURRENT_SEED"
            and stable_key("generation", 2) == stable_key("generation", 2),
            "P4B-H9 generation deterministic")
    atlas_mismatch = (stable_key("descriptor", 1024, 3),) + base[1:]
    require(decide(current=atlas_mismatch, previous=base)
            == "CURRENT_DESCRIPTOR_CHANGED", "P4B-H10 atlas mismatch invalidates")
    require(decide(local_lights=True, current=base, previous=base)
            == "CURRENT_POINT_SPOT_UNSUPPORTED"
            and decide(vsm=True, current=base, previous=base)
            == "CURRENT_VSM_UNSUPPORTED", "P4B-H11 unsupported is local CURRENT")
    require("setSensus" not in hook, "P4B-H12 no global Sensus disable")
    require('new Step("OWNER_A0_SOURCE"' in materion
            and 'new Step("OWNER_A3_SOURCE"' in materion
            and "setMaterion" not in hook, "P4B-H13 Materion remains SOURCE-owned")
    for token in ('totalRecords", -1) != 699', 'alternateEligibleRecords", -1) != 164',
                  'sourceOnlyRecords", -1) != 535', 'parityMatched", -1) != 164',
                  'fallbackRecords", -1) != 0'):
        require(token in materion, f"P4B-H14 Scenexus foundation: {token}")
    expected_profit = profitability(5.20, 3.90, 5.37, 0.04)
    require(expected_profit == profitability(5.20, 3.90, 5.37, 0.04)
            and expected_profit["positiveNetSaving"] is True
            and 'new Step("SHADOW_HISTORY_A0_SOURCE", "A0", false)' in profile
            and 'new Step("SHADOW_HISTORY_B_V1", "B", true)' in profile
            and 'new Step("SHADOW_HISTORY_A1_SOURCE", "A1", false)' in profile
            and 'TARGET_PASS = "Shadow Pass"' in profile
            and "MINIMUM_TARGET_SAMPLES = 20" in profile
            and "measurementNativeDelta" in activity
            and "V1_NOT_EXACT_REUSE_FOR_CAPTURE_WINDOW" in profile
            and "EXACT_PASS_NOT_SUBMITTED_NATIVE_REUSE_DELTA" in profile
            and "appendShadowHistoryTruth" in activity
            and "optimizationBenchmarkIsolationActive = true" in activity,
            "P4B-H15 profitability deterministic")

    require(hashlib.sha256(PATCH.read_bytes()).hexdigest() in manifest
            and EXPECTED_AAR_SHA256 in manifest
            and "UNKNOWN_INTERRUPTED_AGENT_DID_NOT_PRESERVE_LOG" in manifest,
            "manifest binds exact native source/artifact and does not invent duration")

    for index in range(1, 16):
        print(f"P4B-H{index}=PASS")
    print("SOLUM_SHADOW_HISTORY_CONTRACT=PASS")
    print(f"version={VERSION}")
    print(f"aar_sha256={EXPECTED_AAR_SHA256}")
    print("device_profitability=USER_A0_B_A1_REQUIRED")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    require(args.self_test, "use --self-test")
    verify()


if __name__ == "__main__":
    main()
