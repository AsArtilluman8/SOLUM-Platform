#!/usr/bin/env python3
"""Zero-build counterfactual probe for Surface/Volume Tessera sufficiency.

All savings are disjoint first-removal bounds.  The probe deliberately keeps
UNKNOWN stable fractions at zero in the conservative model and never labels a
counterfactual FPS as device measured.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path


SOURCE_MS = 151.102808
FIELD_PERFECT_MS = 66.582
FIELD_HISTORICAL_MS = 32.841
MAIN_COLOR_MS = 65.935231
VEGETATION_MAIN_COLOR_MS = 46.878001
NON_VEGETATION_MAIN_COLOR_MS = 19.057231
CLOUD_BOUND_MS = 24.666077
SHADOW_SAFE_MS = 5.633
STRIPPED_FLOOR_MS = 16.358461

SURFACE_REUSE = (0, 30, 40, 50, 60, 70, 80, 90, 100)
CLOUD_REUSE = (0, 25, 50, 70, 80, 90, 100)
SCENARIOS = ("STATIC", "CAMERA_ROTATE", "CAMERA_TRANSLATE", "ACTOR_MOVE", "LIGHT_CHANGE")

# No positive reuse percentage is device-proven safe.  PLAUSIBLE means the
# semantics can be designed fail-closed within the known world-stable envelope;
# UNSUPPORTED means it would require unmeasured current-view/dynamic terms.
SURFACE_PLAUSIBLE_MAX = {
    "STATIC": 70,
    "CAMERA_ROTATE": 50,
    "CAMERA_TRANSLATE": 40,
    "ACTOR_MOVE": 50,
    "LIGHT_CHANGE": 30,
}
CLOUD_PLAUSIBLE_MAX = {
    "STATIC": 70,
    "CAMERA_ROTATE": 50,
    "CAMERA_TRANSLATE": 50,
    "ACTOR_MOVE": 70,
    "LIGHT_CHANGE": 25,
}


def classify(percent: int, plausible_max: int) -> str:
    if percent == 0:
        return "PHYSICALLY_SAFE"
    if percent <= plausible_max:
        return "PLAUSIBLE"
    return "UNSUPPORTED"


def fps(ms: float) -> float:
    return 1000.0 / ms


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reality", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Ensure this probe is chained to the completed canonical Reality Lab.
    reality = json.loads(args.reality.read_text(encoding="utf-8"))
    if reality.get("schema") != "solum.device_40_60_reality_lab/v1":
        raise SystemExit("reality_schema_mismatch")
    measured_source = reality["inputs"]["accepted_device_evidence"]["source_gpu_ms"]["value"]
    if not math.isclose(measured_source, SOURCE_MS, rel_tol=0.0, abs_tol=1.0e-6):
        raise SystemExit("source_baseline_mismatch")

    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    field_modes = {
        "CONSERVATIVE_CURRENT_UNKNOWN_ZERO": 0.0,
        "REALISTIC_HISTORICAL_CALIBRATION": FIELD_HISTORICAL_MS,
        "THEORETICAL_PERFECT": FIELD_PERFECT_MS,
    }
    for field_mode, field_max in field_modes.items():
        for field_coverage in range(0, 101, 5):
            field_ms = field_max * field_coverage / 100.0
            for surface_percent in SURFACE_REUSE:
                surface_ms = NON_VEGETATION_MAIN_COLOR_MS * surface_percent / 100.0
                for cloud_percent in CLOUD_REUSE:
                    cloud_ms = CLOUD_BOUND_MS * cloud_percent / 100.0
                    for shadow_enabled in (False, True):
                        shadow_ms = SHADOW_SAFE_MS if shadow_enabled else 0.0
                        remaining = SOURCE_MS - field_ms - surface_ms - cloud_ms - shadow_ms
                        if remaining < STRIPPED_FLOOR_MS:
                            remaining = STRIPPED_FLOOR_MS
                        for scenario in SCENARIOS:
                            surface_status = classify(surface_percent, SURFACE_PLAUSIBLE_MAX[scenario])
                            cloud_status = classify(cloud_percent, CLOUD_PLAUSIBLE_MAX[scenario])
                            combined_status = "UNSUPPORTED" if "UNSUPPORTED" in (surface_status, cloud_status) else (
                                "PLAUSIBLE" if "PLAUSIBLE" in (surface_status, cloud_status) else "PHYSICALLY_SAFE"
                            )
                            rows.append({
                                "field_mode": field_mode,
                                "field_coverage_percent": field_coverage,
                                "field_first_removal_ms": field_ms,
                                "surface_reuse_percent": surface_percent,
                                "surface_status": surface_status,
                                "surface_first_removal_ms": surface_ms,
                                "cloud_reuse_percent": cloud_percent,
                                "cloud_status": cloud_status,
                                "cloud_first_removal_ms": cloud_ms,
                                "shadow_enabled": shadow_enabled,
                                "shadow_first_removal_ms": shadow_ms,
                                "scenario": scenario,
                                "combined_status": combined_status,
                                "final_gpu_ms": remaining,
                                "model_fps": fps(remaining),
                                "evidence_label": "COUNTERFACTUAL_MODEL",
                            })

    targets = ((40, 0), (40, 10), (40, 20), (50, 0), (60, 0))
    target_rows = []
    base_after_field_shadow = SOURCE_MS - FIELD_PERFECT_MS - SHADOW_SAFE_MS
    combined_max = NON_VEGETATION_MAIN_COLOR_MS + CLOUD_BOUND_MS
    for target, reserve in targets:
        budget = 1000.0 / (target * (1.0 + reserve / 100.0))
        required_surface_cloud = base_after_field_shadow - budget
        equal_reuse = 100.0 * required_surface_cloud / combined_max
        surface_if_cloud_100 = 100.0 * (required_surface_cloud - CLOUD_BOUND_MS) / NON_VEGETATION_MAIN_COLOR_MS
        cloud_if_surface_100 = 100.0 * (required_surface_cloud - NON_VEGETATION_MAIN_COLOR_MS) / CLOUD_BOUND_MS
        possible = required_surface_cloud <= combined_max
        target_rows.append({
            "target_fps": target,
            "reserve_percent": reserve,
            "gpu_budget_ms": budget,
            "perfect_field_ms": FIELD_PERFECT_MS,
            "safe_shadow_ms": SHADOW_SAFE_MS,
            "surface_cloud_required_ms": required_surface_cloud,
            "surface_cloud_max_disjoint_ms": combined_max,
            "equal_reuse_required_percent": equal_reuse,
            "surface_required_if_cloud_100_percent": surface_if_cloud_100,
            "cloud_required_if_surface_100_percent": cloud_if_surface_100,
            "shortfall_even_at_100_100_ms": max(0.0, required_surface_cloud - combined_max),
            "possible_with_bounds": possible,
            "evidence_label": "THEORETICAL_UPPER_BOUND",
        })

    reuse_matrix = []
    for scenario in SCENARIOS:
        for value in SURFACE_REUSE:
            reuse_matrix.append({
                "domain": "SURFACE", "scenario": scenario, "reuse_percent": value,
                "classification": classify(value, SURFACE_PLAUSIBLE_MAX[scenario]),
                "device_proven": value == 0,
            })
        for value in CLOUD_REUSE:
            reuse_matrix.append({
                "domain": "VOLUME_CLOUD", "scenario": scenario, "reuse_percent": value,
                "classification": classify(value, CLOUD_PLAUSIBLE_MAX[scenario]),
                "device_proven": value == 0,
            })

    def exact_case(field_ms: float, surface: int, cloud: int, shadow: float, label: str) -> dict:
        final = SOURCE_MS - field_ms - NON_VEGETATION_MAIN_COLOR_MS * surface / 100.0 - CLOUD_BOUND_MS * cloud / 100.0 - shadow
        return {
            "label": label, "field_ms": field_ms, "surface_reuse_percent": surface,
            "surface_ms": NON_VEGETATION_MAIN_COLOR_MS * surface / 100.0,
            "cloud_reuse_percent": cloud, "cloud_ms": CLOUD_BOUND_MS * cloud / 100.0,
            "shadow_ms": shadow, "final_gpu_ms": final, "model_fps": fps(final),
        }

    cases = {
        "CONSERVATIVE": exact_case(0.0, 0, 0, SHADOW_SAFE_MS, "REPLAY_BOUNDED_UNKNOWN_ZERO"),
        "REALISTIC_CURRENT_EVIDENCE": exact_case(FIELD_HISTORICAL_MS, 0, 0, SHADOW_SAFE_MS, "COUNTERFACTUAL_HISTORICAL_FIELD"),
        "PLAUSIBLE_STATIC_70_70": exact_case(FIELD_PERFECT_MS, 70, 70, SHADOW_SAFE_MS, "THEORETICAL_PLAUSIBLE_REUSE"),
        "THEORETICAL_90_90": exact_case(FIELD_PERFECT_MS, 90, 90, SHADOW_SAFE_MS, "THEORETICAL_UNSUPPORTED_REUSE"),
        "ABSOLUTE_100_100": exact_case(FIELD_PERFECT_MS, 100, 100, SHADOW_SAFE_MS, "THEORETICAL_UPPER_BOUND"),
    }
    payload = {
        "schema": "solum.surface_volume_tessera_path_probe/v1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_reality_schema": reality["schema"],
        "evidence_labels": ["DEVICE_MEASURED", "REPLAY_EXACT", "REPLAY_BOUNDED", "COUNTERFACTUAL_MODEL", "THEORETICAL_UPPER_BOUND", "UNKNOWN"],
        "main_color_decomposition": {
            "source_main_color_ms": {"value": MAIN_COLOR_MS, "label": "DEVICE_MEASURED"},
            "dynamic_vegetation_first_owner_ms": {"value": VEGETATION_MAIN_COLOR_MS, "label": "DEVICE_DERIVED", "owner": "FIELD_FIRST_REMOVAL"},
            "non_vegetation_residual_ms": {"value": NON_VEGETATION_MAIN_COLOR_MS, "label": "DEVICE_MEASURED"},
            "stable_surface_material_ms": {"value": None, "label": "UNKNOWN", "bounded_by_ms": NON_VEGETATION_MAIN_COLOR_MS},
            "stable_diffuse_ibl_ms": {"value": None, "label": "UNKNOWN", "bounded_by_ms": NON_VEGETATION_MAIN_COLOR_MS, "invalidated_by": "LIGHT_CHANGE"},
            "current_view_specular_ms": {"value": None, "label": "UNKNOWN", "must_remain_current": True},
            "current_visibility_depth_disocclusion_ms": {"value": None, "label": "UNKNOWN", "must_remain_current": True},
            "dynamic_actors_ms": {"value": None, "label": "UNKNOWN", "must_remain_current": True},
            "light_shadow_delta_ms": {"value": None, "label": "UNKNOWN_MAIN_COLOR_COMPONENT", "shadow_pass_safe_separate_ms": SHADOW_SAFE_MS},
            "ssr_refraction_other_ms": {"value": None, "label": "UNKNOWN", "must_remain_current": True},
            "law": "Subcomponents are not additive because no exclusive device timer split exists.",
        },
        "cloud_decomposition": {
            "causal_total_bound_ms": {"value": CLOUD_BOUND_MS, "label": "DEVICE_DERIVED_DESTRUCTIVE"},
            "world_stable_volume_ms": {"value": None, "label": "UNKNOWN", "bounded_by_ms": CLOUD_BOUND_MS},
            "weather_delta_ms": {"value": None, "label": "UNKNOWN", "invalidates_world_volume": True},
            "current_view_ms": {"value": None, "label": "UNKNOWN", "must_remain_current": True},
            "safe_accepted_reuse_ms": {"value": 0.0, "label": "UNKNOWN_SAVING_ZERO"},
        },
        "first_removal_order": ["FIELD_VEGETATION", "SURFACE_TESSERA_NON_VEGETATION_MAIN", "VOLUME_TESSERA_CLOUD", "SAFE_SHADOW", "REMAINING_CURRENT_VIEW_POST_STRUCTURE_BACKEND"],
        "configurations_evaluated": len(rows),
        "reuse_classification": reuse_matrix,
        "target_requirements": target_rows,
        "named_models": cases,
        "absolute_result": {
            "minimum_gpu_ms_with_100_100": cases["ABSOLUTE_100_100"]["final_gpu_ms"],
            "maximum_model_fps_with_100_100": cases["ABSOLUTE_100_100"]["model_fps"],
            "minimum_gpu_ms_with_requested_90_90": cases["THEORETICAL_90_90"]["final_gpu_ms"],
            "maximum_model_fps_with_requested_90_90": cases["THEORETICAL_90_90"]["model_fps"],
            "remaining_owner_at_100_100": "POST_UPSCALE + STRUCTURE/CURRENT_VIEW + OTHER/BACKEND",
            "known_post_upscale_ms": 9.055,
            "verdict": "SURFACE_VOLUME_TESSERA_THEORY_INSUFFICIENT",
        },
        "quality": "No stale final-screen RGB; current view/depth/disocclusion/dynamic terms remain current by contract.",
    }
    (out / "surface_volume_tessera_probe.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(out / "surface_volume_tessera_grid.csv", rows, [
        "field_mode", "field_coverage_percent", "field_first_removal_ms",
        "surface_reuse_percent", "surface_status", "surface_first_removal_ms",
        "cloud_reuse_percent", "cloud_status", "cloud_first_removal_ms",
        "shadow_enabled", "shadow_first_removal_ms", "scenario", "combined_status",
        "final_gpu_ms", "model_fps", "evidence_label",
    ])
    write_csv(out / "surface_volume_tessera_requirements.csv", target_rows, [
        "target_fps", "reserve_percent", "gpu_budget_ms", "perfect_field_ms", "safe_shadow_ms",
        "surface_cloud_required_ms", "surface_cloud_max_disjoint_ms", "equal_reuse_required_percent",
        "surface_required_if_cloud_100_percent", "cloud_required_if_surface_100_percent",
        "shortfall_even_at_100_100_ms", "possible_with_bounds", "evidence_label",
    ])
    write_csv(out / "surface_volume_tessera_reuse_safety.csv", reuse_matrix, [
        "domain", "scenario", "reuse_percent", "classification", "device_proven",
    ])
    print(json.dumps({
        "status": "PASS", "configurations_evaluated": len(rows),
        "theoretical_90_90_gpu_ms": cases["THEORETICAL_90_90"]["final_gpu_ms"],
        "theoretical_90_90_model_fps": cases["THEORETICAL_90_90"]["model_fps"],
        "absolute_100_100_gpu_ms": cases["ABSOLUTE_100_100"]["final_gpu_ms"],
        "absolute_100_100_model_fps": cases["ABSOLUTE_100_100"]["model_fps"],
        "verdict": payload["absolute_result"]["verdict"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
