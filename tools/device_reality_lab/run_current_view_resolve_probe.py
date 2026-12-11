#!/usr/bin/env python3
"""Zero-build Current-View / Resolve owner probe.

This script consumes only existing device-derived Reality Lab artifacts.  It
keeps pass occupancies separate from causal frame savings and never turns an
UNKNOWN bucket into a saving.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path


RESOLVE_SWEEP_MS = (10.0, 15.0, 20.0, 25.0, 30.0, 35.0)
TARGETS = (40, 50, 60)

# Exact values reparsed from the accepted device owner-closure reports.
SOURCE_MAIN_COLOR_MS = 65.935231
VEGETATION_MAIN_COLOR_MS = 46.878001
VEGETATION_STRUCTURE_BOUND_MS = 16.833538
NO_VEGETATION_STRUCTURE_MS = 0.060076
POST_UPSCALE_SOURCE_MS = 9.055231
POST_UPSCALE_SOURCE_TO_C5_DELTA_MS = 7.513769
CORE_14_DESTRUCTIVE_AGGREGATE_MS = 20.373539


def fps(ms: float) -> float:
    return 1000.0 / ms


def close(actual: float, expected: float, name: str) -> None:
    if not math.isclose(actual, expected, rel_tol=0.0, abs_tol=1.0e-6):
        raise SystemExit(f"{name}_mismatch actual={actual} expected={expected}")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def f3(value: float) -> str:
    return f"{value:.3f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reality", type=Path, required=True)
    parser.add_argument("--surface-volume", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()

    reality = json.loads(args.reality.read_text(encoding="utf-8"))
    surface = json.loads(args.surface_volume.read_text(encoding="utf-8"))
    if reality.get("schema") != "solum.device_40_60_reality_lab/v1":
        raise SystemExit("reality_schema_mismatch")
    if surface.get("schema") != "solum.surface_volume_tessera_path_probe/v1":
        raise SystemExit("surface_volume_schema_mismatch")

    evidence = reality["inputs"]["accepted_device_evidence"]
    source_ms = float(evidence["source_gpu_ms"]["value"])
    floor_ms = float(evidence["stripped_floor_gpu_ms"]["value"])
    field_ms = float(evidence["vegetation_first_removal_ms"]["value"])
    surface_ms = float(surface["main_color_decomposition"]["non_vegetation_residual_ms"]["value"])
    cloud_ms = float(surface["cloud_decomposition"]["causal_total_bound_ms"]["value"])
    shadow_ms = float(surface["named_models"]["ABSOLUTE_100_100"]["shadow_ms"])
    close(source_ms, 151.102808, "source")
    close(field_ms, 66.582, "field")
    close(surface_ms, 19.057231, "surface")
    close(cloud_ms, 24.666077, "cloud")
    close(shadow_ms, 5.633, "shadow")
    close(floor_ms, 16.358461, "floor")
    close(SOURCE_MAIN_COLOR_MS - VEGETATION_MAIN_COLOR_MS, surface_ms, "main_color_partition")

    scenarios: list[dict] = []
    sweep_rows: list[dict] = []
    for ratio, name, support in (
        (0.70, "REALISTIC_70", "PLAUSIBILITY_ONLY_STATIC; not device-proven safe"),
        (0.80, "REALISTIC_80", "UNSUPPORTED by current validity evidence"),
    ):
        remaining = source_ms - ratio * field_ms - ratio * surface_ms - ratio * cloud_ms - shadow_ms
        row = {
            "id": name,
            "ratio": ratio,
            "classification": support,
            "remaining_before_resolve_ms": remaining,
            "model_fps_before_resolve": fps(remaining),
            "resolve_required_for_40_ms": remaining - 25.0,
            "resolve_required_for_50_ms": remaining - 20.0,
            "resolve_required_for_60_ms": remaining - 1000.0 / 60.0,
            "above_short_floor_ms": remaining - floor_ms,
            # These are occupancy/envelope observations, not additive frame savings.
            "remaining_bucket_occupancy": {
                "POST_UPSCALE": {
                    "ms": POST_UPSCALE_SOURCE_MS,
                    "label": "DEVICE_MEASURED_PASS_OCCUPANCY",
                    "causal_same_visual_saving_ms": None,
                },
                "STRUCTURE": {
                    "ms": (1.0 - ratio) * VEGETATION_STRUCTURE_BOUND_MS + NO_VEGETATION_STRUCTURE_MS,
                    "label": "REPLAY_BOUNDED_LINEAR_PASS_ENVELOPE",
                    "causal_same_visual_saving_ms": None,
                },
                "CURRENT_VIEW_SHADING_BRDF_SPECULAR": {
                    "ms": (1.0 - ratio) * SOURCE_MAIN_COLOR_MS,
                    "label": "REPLAY_BOUNDED_LINEAR_MAIN_COLOR_ENVELOPE",
                    "causal_same_visual_saving_ms": None,
                },
                "CURRENT_VISIBILITY_DEPTH": {
                    "ms": None,
                    "label": "UNKNOWN_EXCLUSIVE_SPLIT",
                    "causal_same_visual_saving_ms": None,
                },
                "TRANSPARENT_SSAO_OTHER": {
                    "ms": None,
                    "known_cloud_residual_envelope_ms": (1.0 - ratio) * cloud_ms,
                    "label": "UNKNOWN_EXCLUSIVE_SPLIT",
                    "causal_same_visual_saving_ms": None,
                },
                "BACKEND_PRESENTATION_FLOOR": {
                    "ms": floor_ms,
                    "label": "DEVICE_MEASURED_SHORT_NON_PRODUCTION_FLOOR",
                    "causal_same_visual_saving_ms": 0.0,
                },
            },
        }
        for saving in RESOLVE_SWEEP_MS:
            final = max(floor_ms, remaining - saving)
            sweep = {
                "scenario": name,
                "hypothetical_resolve_saving_ms": saving,
                "final_gpu_ms": final,
                "model_fps": fps(final),
                "reaches_40": final <= 25.0,
                "reaches_50": final <= 20.0,
                "evidence": "HYPOTHETICAL_COUNTERFACTUAL_NOT_AN_IDENTIFIED_OWNER",
            }
            sweep_rows.append(sweep)
        row["sweep"] = [item for item in sweep_rows if item["scenario"] == name]
        scenarios.append(row)

    ideal_before = source_ms - field_ms - surface_ms - cloud_ms - shadow_ms
    physical_resolve_ceiling = ideal_before - floor_ms
    # After perfect first-removal, only the non-vegetation Structure residue and
    # the scene-coupled upscaler delta have numeric occupancy evidence.  The
    # latter is not a proven same-visual causal optimization.
    evidence_bounded_candidate = POST_UPSCALE_SOURCE_TO_C5_DELTA_MS + NO_VEGETATION_STRUCTURE_MS
    ideal = {
        "remaining_before_resolve_ms": ideal_before,
        "maximum_disjoint_resolve_bound_ms": physical_resolve_ceiling,
        "evidence_bounded_candidate_envelope_ms": evidence_bounded_candidate,
        "accepted_quality_safe_resolve_saving_ms": 0.0,
        "final_gpu_ms": floor_ms,
        "model_fps": fps(floor_ms),
        "40_possible": floor_ms <= 25.0,
        "50_possible": floor_ms <= 20.0,
        "60_possible": floor_ms <= 1000.0 / 60.0,
        "classification": "ABSOLUTE_PHYSICAL_FLOOR_ORACLE_ONLY",
        "warning": "Requires perfect Field/Surface/Cloud plus elimination of every remaining ms above a short stripped non-production floor; not a quality-safe architecture proof.",
    }

    # The requested 20-30 ms mechanism is larger than the entire final
    # above-floor envelope (18.806 ms).  R70/R80 need still more because their
    # unfinished Field/Surface/Cloud work belongs to those earlier owners.
    verdict = "RESOLVE_THEORY_INSUFFICIENT"
    ideal_classification = "40_REQUIRES_UNREALISTIC_EFFICIENCY"
    payload = {
        "schema": "solum.current_view_resolve_owner_probe/v1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": "STRICT_ZERO_BUILD_REPLAY",
        "inputs": {
            "source_gpu_ms": source_ms,
            "field_perfect_bound_ms": field_ms,
            "surface_disjoint_envelope_ms": surface_ms,
            "cloud_destructive_bound_ms": cloud_ms,
            "shadow_safe_ms": shadow_ms,
            "short_stripped_floor_ms": floor_ms,
        },
        "first_removal_order": ["FIELD", "SURFACE_TESSERA", "VOLUME_TESSERA_CLOUD", "SAFE_SHADOW", "CURRENT_VIEW_RESOLVE", "BACKEND_FLOOR"],
        "scenarios": scenarios,
        "ideal": ideal,
        "resolve_attackable_buckets": {
            "POST_UPSCALE": {
                "device_pass_occupancy_ms": POST_UPSCALE_SOURCE_MS,
                "scene_coupled_source_to_c5_delta_ms": POST_UPSCALE_SOURCE_TO_C5_DELTA_MS,
                "same_visual_causal_saving_ms": None,
                "status": "UNKNOWN",
            },
            "STRUCTURE_AFTER_PERFECT_FIELD": {
                "device_pass_residual_ms": NO_VEGETATION_STRUCTURE_MS,
                "same_visual_causal_saving_ms": None,
                "status": "UNKNOWN; existing reuse profitability not isolated",
            },
            "CURRENT_VISIBILITY_DEPTH": {"exclusive_ms": None, "status": "UNKNOWN"},
            "CURRENT_VIEW_SHADING_BRDF_SPECULAR": {"exclusive_ms": None, "status": "UNKNOWN; Surface envelope already owns Main Color in this ledger"},
            "TRANSPARENT_SSAO_OTHER": {"exclusive_ms": None, "status": "UNKNOWN"},
            "CORE_14_C4_TO_C5": {
                "aggregate_ms": CORE_14_DESTRUCTIVE_AGGREGATE_MS,
                "status": "NOT_DISJOINT_RESOLVE; destructive visible geometry removal and includes scene-coupled pass effects",
            },
            "BACKEND_PRESENTATION_FLOOR": {"ms": floor_ms, "status": "NOT_ATTACKABLE"},
        },
        "verdict": verdict,
        "ideal_classification": ideal_classification,
        "realistic_path_to_40_found": False,
        "quality_safe_resolve_bound_ms": None,
        "conservative_unknown_saving_ms": 0.0,
        "apk_build": "NOT_RUN",
        "filament_build": "NOT_RUN",
        "production_code_changed": False,
    }

    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "current_view_resolve_probe.json"
    sweep_path = out / "current_view_resolve_sweep.csv"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(sweep_path, sweep_rows, [
        "scenario", "hypothetical_resolve_saving_ms", "final_gpu_ms", "model_fps",
        "reaches_40", "reaches_50", "evidence",
    ])

    lines = [
        "SOLUM — CURRENT-VIEW / RESOLVE OWNER — ZERO-BUILD PROBE",
        "",
        f"VERDICT={verdict}",
        f"IDEAL_CLASSIFICATION={ideal_classification}",
        "REALISTIC_PATH_TO_40_FOUND=NO",
        "APK_BUILD=NOT_RUN",
        "FILAMENT_BUILD=NOT_RUN",
        "PRODUCTION_CODE_CHANGED=NO",
        "",
        "FIRST-REMOVAL LEDGER",
        f"SOURCE={f3(source_ms)} ms [DEVICE_MEASURED]",
        f"FIELD_MAX={f3(field_ms)} ms [DEVICE_DERIVED_DESTRUCTIVE]",
        f"SURFACE_ENVELOPE={f3(surface_ms)} ms [DEVICE_MEASURED; positive reuse unproven]",
        f"CLOUD_BOUND={f3(cloud_ms)} ms [DEVICE_DERIVED_DESTRUCTIVE; safe accepted=0]",
        f"SHADOW={f3(shadow_ms)} ms [DEVICE_MEASURED static-only]",
        f"BACKEND_FLOOR={f3(floor_ms)} ms [DEVICE_MEASURED short non-production]",
        "",
    ]
    for scenario in scenarios:
        lines.extend([
            scenario["id"],
            f"classification={scenario['classification']}",
            f"remaining_ms={f3(scenario['remaining_before_resolve_ms'])}",
            f"model_fps_before_resolve={f3(scenario['model_fps_before_resolve'])}",
            f"resolve_required_for_40={f3(scenario['resolve_required_for_40_ms'])} ms",
            f"resolve_required_for_50={f3(scenario['resolve_required_for_50_ms'])} ms",
        ])
        for saving in (20.0, 25.0, 30.0):
            item = next(x for x in scenario["sweep"] if x["hypothetical_resolve_saving_ms"] == saving)
            lines.append(f"model_fps_if_resolve_{int(saving)}ms={f3(item['model_fps'])} (GPU {f3(item['final_gpu_ms'])} ms)")
        lines.append("sweep_10_15_20_25_30_35=" + ", ".join(
            f"{int(x['hypothetical_resolve_saving_ms'])}:{f3(x['final_gpu_ms'])}ms/{f3(x['model_fps'])}fps"
            for x in scenario["sweep"]
        ))
        lines.append("")

    lines.extend([
        "IDEAL",
        f"remaining_before_resolve={f3(ideal_before)} ms",
        f"maximum_disjoint_resolve_bound={f3(physical_resolve_ceiling)} ms [THEORETICAL_UPPER_BOUND to short C5 floor]",
        f"evidence_bounded_candidate_envelope={f3(evidence_bounded_candidate)} ms [UNSUPPORTED; Post scene-coupled + Structure residual]",
        "accepted_quality_safe_resolve_saving=0.000 ms [UNKNOWN saving = 0]",
        f"final_gpu_ms={f3(floor_ms)} ms [SHORT NON-PRODUCTION FLOOR]",
        f"model_fps={f3(fps(floor_ms))}",
        f"40_possible={'YES' if ideal['40_possible'] else 'NO'} [ABSOLUTE IDEAL ONLY]",
        f"50_possible={'YES' if ideal['50_possible'] else 'NO'} [ABSOLUTE IDEAL ONLY]",
        f"60_possible={'YES' if ideal['60_possible'] else 'NO'} [ABSOLUTE IDEAL ONLY; no reserve, not sustained]",
        "",
        "RESOLVE_ATTACKABLE_BUCKETS",
        f"POST_UPSCALE=9.055 ms measured occupancy; 7.514 ms scene-coupled delta; exact same-visual saving UNKNOWN.",
        f"STRUCTURE=R70 {f3((1-.70)*VEGETATION_STRUCTURE_BOUND_MS+NO_VEGETATION_STRUCTURE_MS)} ms / R80 {f3((1-.80)*VEGETATION_STRUCTURE_BOUND_MS+NO_VEGETATION_STRUCTURE_MS)} ms proportional occupancy; after perfect Field only 0.060 ms. Exact profitable reuse saving UNKNOWN.",
        f"CURRENT_VIEW_SHADING_BRDF_SPECULAR=R70 {f3((1-.70)*SOURCE_MAIN_COLOR_MS)} ms / R80 {f3((1-.80)*SOURCE_MAIN_COLOR_MS)} ms unresolved Main Color envelope; not independently removable and overlaps prior Field/Surface ownership.",
        "CURRENT_VISIBILITY_DEPTH=UNKNOWN exclusive ms; must remain current unless a same-frame cheaper path is proven.",
        f"TRANSPARENT_SSAO_OTHER=UNKNOWN exclusive ms; contains residual Cloud envelope R70 {f3((1-.70)*cloud_ms)} ms / R80 {f3((1-.80)*cloud_ms)} ms but Cloud is the earlier owner.",
        f"CORE_14_C4_TO_C5={f3(CORE_14_DESTRUCTIVE_AGGREGATE_MS)} ms is NOT a Resolve bound: it removes visible world geometry and already contains the Post collapse.",
        f"BACKEND_PRESENTATION_FLOOR={f3(floor_ms)} ms; never removed.",
        "LAW=Pass occupancies above are not added: medians/contexts overlap and do not form an exclusive GPU partition.",
        "",
        "DECISION",
        f"R70 needs {f3(scenarios[0]['resolve_required_for_40_ms'])} ms Resolve for 40 FPS; even hypothetical 35 ms reaches only {f3(scenarios[0]['sweep'][-1]['model_fps'])} model FPS.",
        f"R80 needs {f3(scenarios[1]['resolve_required_for_40_ms'])} ms; 30 ms reaches {f3(scenarios[1]['sweep'][4]['model_fps'])} FPS, while 35 ms would cross 40 only by exceeding the final disjoint Resolve ceiling.",
        f"After perfect earlier owners the entire work above the short backend floor is only {f3(physical_resolve_ceiling)} ms, below the requested 20–30 ms owner.",
        "No exact quality-safe combined Post+Structure+visibility+shading mechanism >=20 ms is present in current evidence.",
        "Therefore the realistic 70–80% path is not closed; only the absolute perfect-all-owners floor oracle reaches 40/50/60.",
        "",
        f"JSON={json_path}",
        f"SWEEP={sweep_path}",
        "NEXT_EXACT_ACTION=Do not implement a generic Resolve patch. First close one same-visual causal owner with an exclusive timer; Post/upscale is the smallest direct attribution probe, but its current removable saving is UNKNOWN.",
    ])
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "status": "PASS",
        "r70_remaining_ms": scenarios[0]["remaining_before_resolve_ms"],
        "r80_remaining_ms": scenarios[1]["remaining_before_resolve_ms"],
        "ideal_fps": ideal["model_fps"],
        "verdict": verdict,
        "result": str(args.result),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
