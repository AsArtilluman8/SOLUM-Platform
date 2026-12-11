#!/usr/bin/env python3
"""Reproduce the zero-build SOLUM 40–45 FPS architecture tournament.

This is a counterfactual accounting tool. It never labels model FPS as device FPS.
UNKNOWN work receives zero accepted credit. The deliberately generous Full-Solum
partition is retained separately from proven-safe savings so it can falsify the
hypothesis without understating the existing architecture's theoretical reach.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path


SOURCE_GPU_MS = 151.102808
FIELD_NARROW_MS = 66.582
SURFACE_MS = 19.057231
CLOUD_MS = 24.666077
SAFE_SHADOW_MS = 5.633
BACKEND_FLOOR_MS = 16.358461
CURRENT_RESOLVE_MAX_MS = 18.806039
STARTING_R70_MS = 68.2560924
STARTING_R80_MS = 57.2255616


def fps(ms: float) -> float:
    return 1000.0 / ms


def target_budgets() -> dict[str, dict[str, float]]:
    budgets = {
        "40_fps": 25.0,
        "45_fps": 1000.0 / 45.0,
        "40_fps_10_percent_reserve": 25.0 / 1.10,
        "45_fps_10_percent_reserve": (1000.0 / 45.0) / 1.10,
    }
    return {
        name: {
            "budget_ms": budget,
            "required_from_starting_r70_ms": STARTING_R70_MS - budget,
            "required_from_starting_r80_ms": STARTING_R80_MS - budget,
        }
        for name, budget in budgets.items()
    }


def scenario(ratio: float, tessera_eligible: float, field_eligible: float) -> dict:
    sensus_saving = 0.0
    tessera_saving = ratio * tessera_eligible
    field_saving = ratio * field_eligible
    final_ms = SOURCE_GPU_MS - sensus_saving - tessera_saving - field_saving
    return {
        "ratio": ratio,
        "sensus_saving_ms": sensus_saving,
        "tessera_saving_ms": tessera_saving,
        "field_saving_ms": field_saving,
        "multirate_saving_ms": 0.0,
        "final_gpu_ms": final_ms,
        "model_fps": fps(final_ms),
        "reaches_40_fps": final_ms <= 25.0,
        "reaches_45_fps": final_ms <= 1000.0 / 45.0,
        "reaches_40_fps_10_percent_reserve": final_ms <= 25.0 / 1.10,
        "reaches_45_fps_10_percent_reserve": final_ms <= (1000.0 / 45.0) / 1.10,
    }


def candidate(
        name: str,
        attackable_r70: float,
        attackable_r80: float,
        owner: str,
        verdict: str,
        failure_mode: str) -> dict:
    r70_final = STARTING_R70_MS - 0.70 * attackable_r70
    r80_final = STARTING_R80_MS - 0.80 * attackable_r80
    ideal_final = BACKEND_FLOOR_MS
    return {
        "name": name,
        "owner": owner,
        "attackable_r70_ms": attackable_r70,
        "attackable_r80_ms": attackable_r80,
        "r70_saving_ms": 0.70 * attackable_r70,
        "r70_final_gpu_ms": r70_final,
        "r70_model_fps": fps(r70_final),
        "r80_saving_ms": 0.80 * attackable_r80,
        "r80_final_gpu_ms": r80_final,
        "r80_model_fps": fps(r80_final),
        "ideal_saving_from_perfect_existing_ms": CURRENT_RESOLVE_MAX_MS,
        "ideal_final_gpu_ms": ideal_final,
        "ideal_model_fps": fps(ideal_final),
        "r70_reaches_40": r70_final <= 25.0,
        "r80_reaches_40": r80_final <= 25.0,
        "r70_reaches_45": r70_final <= 1000.0 / 45.0,
        "r80_reaches_45": r80_final <= 1000.0 / 45.0,
        "verdict": verdict,
        "failure_mode": failure_mode,
    }


def build_model(checkpoint: dict) -> dict:
    observed_r70 = checkpoint["scenarios"][0]["remaining_before_resolve_ms"]
    observed_r80 = checkpoint["scenarios"][1]["remaining_before_resolve_ms"]
    if abs(observed_r70 - STARTING_R70_MS) > 1e-6:
        raise SystemExit(f"R70 checkpoint mismatch: {observed_r70}")
    if abs(observed_r80 - STARTING_R80_MS) > 1e-6:
        raise SystemExit(f"R80 checkpoint mismatch: {observed_r80}")

    tessera_eligible = SURFACE_MS + CLOUD_MS + SAFE_SHADOW_MS
    # This is deliberately generous: it assigns every still-unowned millisecond
    # above the destructive short floor to universal Field/Forma. The extra
    # current-resolve portion has no implemented representation and is not an
    # accepted saving. If this optimistic envelope fails at R70/R80, a narrower
    # evidence-only model cannot pass.
    field_eligible = FIELD_NARROW_MS + CURRENT_RESOLVE_MAX_MS
    total_eligible = tessera_eligible + field_eligible
    if abs(total_eligible - (SOURCE_GPU_MS - BACKEND_FLOOR_MS)) > 1e-6:
        raise SystemExit("Full-Solum envelope does not close exactly at the floor")

    full = {
        "r70": scenario(0.70, tessera_eligible, field_eligible),
        "r80": scenario(0.80, tessera_eligible, field_eligible),
        "r100_semantic_ideal": scenario(1.00, tessera_eligible, field_eligible),
    }
    full_multirate = json.loads(json.dumps(full))
    for state in full_multirate.values():
        state["multirate_device_proven_eligible_ms"] = 0.0
        state["multirate_reason"] = (
            "No exclusive device timer separates slow world updates from required "
            "current-view raster/trace/composite; UNKNOWN receives zero credit."
        )

    unsupported_multirate = {}
    for key, state in full.items():
        ratio = state["ratio"]
        residual_above_floor = max(0.0, state["final_gpu_ms"] - BACKEND_FLOOR_MS)
        final_ms = BACKEND_FLOOR_MS + (1.0 - ratio) * residual_above_floor
        unsupported_multirate[key] = {
            "assumption": "ALL_RESIDUAL_ABOVE_FLOOR_IS_RATE_ELIGIBLE",
            "why_invalid": "Includes current visibility, raster, shading, post and presentation-coupled work.",
            "scenario_eligible_ms": residual_above_floor,
            "final_gpu_ms": final_ms,
            "model_fps": fps(final_ms),
        }

    candidates = [
        candidate(
            "VISIBILITY_BUFFER_MATERIAL_TILE_RESOLVE",
            19.7805693 + 5.1101374,
            13.1870462 + 3.4267836,
            "current visibility/depth + Structure + opaque material shading",
            "KILL_ONLY_100_IDEAL_REACHES_40",
            "Extra visibility raster/ID bandwidth repeats T3 risk; R70/R80 miss 40 even before overhead."),
        candidate(
            "PERSISTENT_SURFACE_SPACE_DECOUPLED_SHADING",
            19.7805693,
            13.1870462,
            "current-view BRDF/material shading envelope",
            "KILL_ONLY_100_IDEAL_REACHES_40",
            "Current visibility, specular, SSR, shadows and post remain; invisible texel/cache bandwidth adds cost."),
        candidate(
            "TILE_RESIDENT_UNIFIED_CURRENT_FRAME",
            STARTING_R70_MS - BACKEND_FLOOR_MS,
            STARTING_R80_MS - BACKEND_FLOOR_MS,
            "all work above the short backend/presentation floor",
            "KILL_REALISM_GATE",
            "R80 arithmetic passes only by deleting 80 percent of every above-floor owner; exact eligible split is UNKNOWN, Vulkan subpass evidence is bandwidth-local, and local Filament records TAA subpass regression."),
    ]

    return {
        "schema": "solum.breakthrough_40_45_architecture/v1",
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "mode": "STRICT_ZERO_BUILD_COUNTERFACTUAL",
        "checkpoint_verification": {
            "source_file_schema": checkpoint.get("schema"),
            "starting_r70_ms": observed_r70,
            "starting_r80_ms": observed_r80,
            "required_40_r70_ms": observed_r70 - 25.0,
            "required_40_r80_ms": observed_r80 - 25.0,
            "surface_volume_hypothesis": "FALSIFIED_IN_PRIOR_PROBE",
            "prior_production_code_changed": checkpoint["production_code_changed"],
            "prior_apk_build": checkpoint["apk_build"],
            "prior_filament_build": checkpoint["filament_build"],
        },
        "targets": target_budgets(),
        "full_solum": {
            "first_removal_order": ["SENSUS", "TESSERA", "FIELD_FORMA", "CONDUCTOR_MULTIRATE", "CURRENT_RENDER"],
            "eligibility": {
                "sensus_eligible_ms": 0.0,
                "sensus_status": "PROVEN_INCREMENTAL_ONLY; broad renderer-wide potential UNKNOWN",
                "tessera_eligible_ms": tessera_eligible,
                "tessera_safe_proven_subset_ms": SAFE_SHADOW_MS,
                "tessera_status": "GENEROUS_UPPER_ENVELOPE; Surface and Cloud whole-pass validity not proven",
                "field_eligible_ms": field_eligible,
                "field_narrow_measured_bound_ms": FIELD_NARROW_MS,
                "field_universal_extra_upper_ms": CURRENT_RESOLVE_MAX_MS,
                "field_status": "GENEROUS_SEMANTIC_UPPER; universal extra representation not implemented",
                "multirate_device_proven_eligible_ms": 0.0,
                "multirate_status": "UNKNOWN exclusive GPU ms; zero accepted credit",
                "irreducible_current_ms_before_generous_field_assignment": CURRENT_RESOLVE_MAX_MS,
                "backend_presentation_floor_ms": BACKEND_FLOOR_MS,
            },
            "scenarios": full,
            "multirate_scenarios": full_multirate,
            "unsupported_all_residual_multirate_ceiling": unsupported_multirate,
            "verdict": "FULL_SOLUM_R70_R80_DO_NOT_REACH_40_WITH_EVIDENCE_VALID_MULTIRATE",
        },
        "multirate_rate_contract": [
            {"owner": "camera/current visibility", "minimum_rate": "EVERY_PRESENTED_FRAME", "adaptive": "no stale camera"},
            {"owner": "player/critical animation", "minimum_rate": "45-60 Hz", "adaptive": "motion/error raises to display rate"},
            {"owner": "other animation", "minimum_rate": "30 Hz candidate", "adaptive": "projected error/interaction raises to 60"},
            {"owner": "vegetation wind state", "minimum_rate": "30 Hz candidate", "adaptive": "near/high motion raises to 45-60; raster remains current"},
            {"owner": "Sensus visibility proof", "minimum_rate": "15-30 Hz candidate", "adaptive": "camera cut/fast motion forces current conservative render"},
            {"owner": "shadow world state", "minimum_rate": "0 until invalidation for static; 30-60 dynamic", "adaptive": "caster/light changes invalidate"},
            {"owner": "cloud density", "minimum_rate": "1-5 Hz candidate", "adaptive": "weather/motion error raises; current-view trace remains current"},
            {"owner": "cloud lighting", "minimum_rate": "2-10 Hz candidate", "adaptive": "sun/weather change raises"},
            {"owner": "weather", "minimum_rate": "1-5 Hz", "adaptive": "transition rate raises"},
            {"owner": "IBL/environment", "minimum_rate": "0 until invalidation", "adaptive": "environment revision rebuild"},
            {"owner": "material/light state", "minimum_rate": "0 until invalidation", "adaptive": "revision-driven"},
            {"owner": "prepared structures/static world", "minimum_rate": "0 until invalidation", "adaptive": "local generation invalidation"},
        ],
        "candidates": candidates,
        "winner": None,
        "winner_reason": "No candidate has a credible, evidence-bounded 70-80 percent path to 40 FPS.",
        "backend_truth": {
            "current_android_default": "OPENGL",
            "current_app_call": "Engine.create()",
            "packaged_r25_vulkan_symbols": True,
            "public_vulkan_switch_available": True,
            "vulkan_same_quality_saving_ms": None,
            "decision": "DO_NOT_BUILD: backend-exclusive eligible ms and 70-80 percent saving are unmeasured",
        },
        "prototype": {
            "built": False,
            "apk_build": "NOT_RUN",
            "filament_build": "NOT_RUN",
            "device_test": "NOT_RUN",
            "reason": "No model winner survived the realistic gate; implementing would violate the mission's hard magnitude law.",
        },
        "final_verdict": "DEEP_RENDERER_BACKEND_REPLACEMENT_REQUIRED",
        "next_exact_action": "One same-build OpenGL-versus-Vulkan backend oracle with exact backend readback and full visual/pass parity, only after user authorizes a separate probe; do not claim it as the breakthrough architecture.",
        "next_exact_action_executed": False,
    }


def write_csv(path: Path, model: dict) -> None:
    fields = [
        "name", "owner", "attackable_r70_ms", "attackable_r80_ms",
        "r70_saving_ms", "r70_final_gpu_ms", "r70_model_fps",
        "r80_saving_ms", "r80_final_gpu_ms", "r80_model_fps",
        "ideal_final_gpu_ms", "ideal_model_fps", "r70_reaches_40",
        "r80_reaches_40", "r70_reaches_45", "r80_reaches_45",
        "verdict", "failure_mode",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(model["candidates"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    checkpoint = json.loads(args.checkpoint.read_text(encoding="utf-8"))
    model = build_model(checkpoint)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(model, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(args.csv, model)
    print("BREAKTHROUGH_MODEL=PASS")
    print(f"FULL_SOLUM_R70_GPU_MS={model['full_solum']['scenarios']['r70']['final_gpu_ms']:.6f}")
    print(f"FULL_SOLUM_R80_GPU_MS={model['full_solum']['scenarios']['r80']['final_gpu_ms']:.6f}")
    print(f"CANDIDATES={len(model['candidates'])}")
    print(f"WINNER={model['winner'] or 'NONE'}")
    print(f"VERDICT={model['final_verdict']}")


if __name__ == "__main__":
    main()
