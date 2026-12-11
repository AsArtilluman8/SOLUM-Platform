#!/usr/bin/env python3
"""Static Gate 0 mechanics contract; device performance remains unproven."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def method(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise AssertionError(f"missing method: {signature}")
    opening = source.find("{", start)
    if opening < 0:
        raise AssertionError(f"missing body: {signature}")
    depth = 0
    for index in range(opening, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise AssertionError(f"unterminated body: {signature}")


def require(value: bool, reason: str) -> None:
    if not value:
        raise AssertionError(reason)


def main() -> int:
    activity = read(
        "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java")
    viewer = read(
        "apps/engine/src/main/java/com/solum/engine/render/SolumFilamentFrameViewer.java")
    grass = read(
        "apps/engine/src/main/java/com/solum/engine/render/vegetation/"
        "SolumPremiumGrassRenderer.java")
    runtime = read(
        "apps/engine/src/main/java/com/solum/engine/render/field/"
        "SolumUnifiedFieldRuntimeV1.java")
    capture = read(
        "apps/engine/src/main/java/com/solum/engine/environment/p63/"
        "SolumOneTapPerformanceCapture.java")

    load_glb = method(viewer, "public void loadModelGlb(")
    load_gltf = method(viewer, "public void loadModelGltf(")
    candidate_load = method(viewer, "public boolean beginUnifiedFieldInstanceLoad(")
    candidate_release = method(viewer, "public void releaseUnifiedFieldInstances(")
    require("createInstance(" not in load_glb, "eager clone remains in loadModelGlb")
    require("createInstance(" not in load_gltf, "eager clone remains in loadModelGltf")
    require(candidate_load.count("createInstance(candidateAsset)") == 1,
            "candidate instance lifecycle is not bounded to explicit request")
    require("destroyAsset(unifiedFieldAsset)" in candidate_release,
            "candidate asset is not independently destroyable")

    sync_grass = method(activity, "private void syncPremiumGrassForScene(")
    require(re.search(
        r"if \(optimizationCandidateRuntimeRequested\)\s*\{\s*"
        r"ensureScenexusProviderLoaded\(\);", sync_grass) is not None,
        "Scenexus still loads in SOURCE_CLEAN")
    source_contract = method(activity, "private boolean sourceCleanContractReady(")
    for token in (
            "!optimizationCandidateRuntimeRequested",
            "unifiedFieldRuntime == null",
            "scenexusProviderLoadResult == null",
            "getUnifiedFieldResidentCount() == 0",
            "!premiumGrassRenderer.areOptimizationCandidatesEnabled()",
            "getOptimizationCandidateResidentCount() == 0"):
        require(token in source_contract, f"SOURCE_CLEAN contract missing {token}")

    frame = method(activity, "private void doFrame(long frameTimeNanos)")
    require("gate0LayerIsolation" in frame,
            "dormant/runtime-sync selector isolation missing")
    require("(gate0SyncActive || optimizedModeActive)" in frame,
            "Field sync is not gated")
    require("optimizationCandidateRuntimeRequested && !gate0LayerIsolation" in frame,
            "Tessera observer is not isolated from Gate0 DORMANT/SYNC")
    require("if (optimizationCandidateRuntimeRequested)" in frame,
            "candidate runtime readiness is not lazy")

    release = method(activity, "private void releaseUnifiedFieldRuntime(")
    for token in (
            "unifiedFieldRuntime.release()",
            "modelViewer.releaseUnifiedFieldInstances()",
            "releaseScenexusProvider()"):
        require(token in release, f"full release missing {token}")

    require("this.optimizationCandidatesEnabled = optimizationCandidatesEnabled" in grass,
            "vegetation candidate gate missing")
    require("SOURCE_CLEAN_CANDIDATES_NOT_INITIALIZED" in grass,
            "vegetation SOURCE_CLEAN readback missing")
    require("getOptimizationCandidateResidentCount()" in grass,
            "vegetation candidate residency readback missing")

    require("selectorCalls++" in runtime, "Field selector calls not counted")
    require("workUnitsVisitedTotal++" in runtime,
            "Field work-unit traversal not counted")
    require("tesseraObserveCalls++" in runtime, "Tessera calls not counted")

    require("GATE0_SOURCE_FORENSIC_CAPTURE_MODE" in capture,
            "dedicated Gate0 capture mode missing")
    gate_min = re.search(
        r"GATE0_SOURCE_FORENSIC_CAPTURE_MODE\.equals\(captureMode\)\)\s*\{\s*"
        r"return\s+(\d+)\s*;", capture)
    require(gate_min is not None and int(gate_min.group(1)) >= 60,
            "Gate0 Presented sample target is below 60")

    print("GATE0_SOURCE_CLEAN_STATIC_CONTRACT=PASS")
    print("DEVICE_PERFORMANCE_VERDICT=NOT_RUN")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as error:
        print(f"GATE0_SOURCE_CLEAN_STATIC_CONTRACT=FAIL:{error}", file=sys.stderr)
        raise SystemExit(1)
