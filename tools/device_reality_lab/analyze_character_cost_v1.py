#!/usr/bin/env python3
"""Reduce the accepted character/equipment Mali tournament to a causal verdict."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def distribution(profile: dict, kind: str, *, owner: str | None = None,
                 view: str | None = None) -> dict:
    for item in profile.get("distributions", []):
        if item.get("kind") != kind:
            continue
        if owner is not None and item.get("owner") != owner:
            continue
        if view is not None and item.get("view") != view:
            continue
        return item
    raise ValueError(f"missing_distribution:{kind}:{owner}:{view}")


def p50(proof: dict, segment: str, kind: str, *, owner: str | None = None,
        view: str | None = None) -> float:
    return float(distribution(
        proof[segment], kind, owner=owner, view=view)["p50Ms"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    metrics = json.loads(args.metrics.read_text(encoding="utf-8"))
    experiment = metrics["experimentReadback"]
    proof = experiment["sameProcessProof"]
    outer = metrics["gpuProfile"]

    source_a0 = p50(proof, "SOURCE_A0", "frame", owner="FILAMENT_FRAME")
    source_a4 = p50(proof, "SOURCE_A4", "frame", owner="FILAMENT_FRAME")
    source_gpu = (source_a0 + source_a4) / 2.0
    candidate_gpu = float(outer["filamentFrameP50Ms"])
    source_drift = abs(source_a4 - source_a0) / source_a0 * 100.0

    source_main_a0 = p50(proof, "SOURCE_A0", "view", view="SOLUM_MainScene")
    source_main_a4 = p50(proof, "SOURCE_A4", "view", view="SOLUM_MainScene")
    source_main = (source_main_a0 + source_main_a4) / 2.0
    candidate_main = float(distribution(
        outer, "view", view="SOLUM_MainScene")["p50Ms"])

    receipt_ok = (
        experiment.get("effective") is True
        and experiment.get("healthy") is True
        and experiment.get("duplicateExecution") == 0
        and experiment.get("finalMode") == "KEEP_SWORD"
        and experiment.get("finalChangedCount") == 3
        and metrics.get("termuxRealMali") is True
        and metrics.get("cloudsPresent") is True
        and outer.get("integrityStatus")
        == "AVAILABLE_NO_STRUCTURAL_VIOLATION_DETECTED"
    )
    drift_ok = source_drift <= 5.0
    saving = source_gpu - candidate_gpu
    main_saving = source_main - candidate_main
    verdict = (
        "PASS_STRONG_REAL_MALI_VALUE"
        if receipt_ok and drift_ok and saving >= 5.0
        else "FAIL_VALUE_GATE"
    )

    result = {
        "schema": "solum.character_equipment_cost_result/v1",
        "verdict": verdict,
        "measuredScope": "TERMUX_HEADLESS_SAME_PROCESS_REAL_MALI_NOT_PRESENTED_APK_FPS",
        "source": {
            "a0GpuP50Ms": source_a0,
            "a4GpuP50Ms": source_a4,
            "interpolatedGpuP50Ms": source_gpu,
            "anchorDriftPercent": source_drift,
            "interpolatedMainViewP50Ms": source_main,
        },
        "candidate": {
            "selection": "KEEP_SWORD",
            "gpuP50Ms": candidate_gpu,
            "mainViewP50Ms": candidate_main,
            "sourceRenderablesRemoved": 3,
            "duplicateExecution": experiment.get("duplicateExecution"),
        },
        "net": {
            "gpuP50Ms": saving,
            "mainViewP50Ms": main_saving,
            "modelFpsSource": 1000.0 / source_gpu,
            "modelFpsCandidate": 1000.0 / candidate_gpu,
        },
        "gates": {
            "causalReceipt": receipt_ok,
            "sourceDriftUnder5Percent": drift_ok,
            "valueAtLeast5Ms": saving >= 5.0,
            "qualityContract": "SELECTED_WEAPON_UNCHANGED; INACTIVE_WEAPONS_NOT_RENDERED",
        },
    }
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if verdict.startswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
