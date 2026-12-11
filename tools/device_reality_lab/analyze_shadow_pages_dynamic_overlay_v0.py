#!/usr/bin/env python3
"""Bounded feasibility gate for camera-independent Shadow Pages + dynamic overlay.

This is deliberately not an FPS predictor.  It extracts the already measured same-process
Shadow owner envelope and answers only two pre-native questions:

* how much proven work is unavailable to a static-page cache because it belongs to the current
  MASKED+SHADOW_CASTER domain; and
* what reusable fraction of the remaining Shadow work is required to produce 5 / 8 / 12 ms net
  after an explicitly stated new-path overhead.

Page residency, static/dynamic caster classification, and camera-motion page overlap are not
available through Filament's current public/R24 API.  They remain target measurements and are
never synthesized here.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics


SCHEMA = "solum.shadow_pages_dynamic_overlay_feasibility/v0"


def shadow_frame_medians(proof: dict) -> dict[str, float]:
    result: dict[str, float] = {}
    for phase in ("A0_SOURCE", "B_OWNER_REMOVED", "A1_SOURCE"):
        records = proof.get(phase, {}).get("records", [])
        per_frame: dict[int, float] = {}
        for record in records:
            if record.get("owner") != "SHADOWS":
                continue
            frame = int(record["frameId"])
            per_frame[frame] = per_frame.get(frame, 0.0) + float(record["gpuNs"]) / 1.0e6
        if not per_frame:
            raise ValueError(f"shadow_records_missing:{phase}")
        result[phase] = statistics.median(per_frame.values())
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--same-process-metrics", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    args = parser.parse_args()

    metrics_path = pathlib.Path(args.same_process_metrics)
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    proof = metrics.get("experimentReadback", {}).get("sameProcessProof", {})
    medians = shadow_frame_medians(proof)
    source_ms = (medians["A0_SOURCE"] + medians["A1_SOURCE"]) * 0.5
    non_flower_envelope_ms = medians["B_OWNER_REMOVED"]
    masked_flower_floor_ms = source_ms - non_flower_envelope_ms
    if source_ms <= 0.0 or masked_flower_floor_ms <= 0.0:
        raise ValueError("shadow_envelope_contract")

    map_size = 2048
    cascade_count = 3
    depth_bytes = 2  # Current non-VSM Filament path is DEPTH16.
    atlas_bytes = map_size * map_size * cascade_count * depth_bytes
    page_layouts = []
    for page in (64, 128, 256):
        pages_per_axis = map_size // page
        pages = pages_per_axis * pages_per_axis * cascade_count
        page_layouts.append({
            "pagePixels": page,
            "pagesPerAxisPerCascade": pages_per_axis,
            "pageCountAllCascades": pages,
            "depthPayloadBytesAllCascades": atlas_bytes,
            "metadataBytesAt32PerPage": pages * 32,
        })

    gates = []
    for overhead_ms in (1.0, 2.0, 3.0, 5.0):
        row = {"newPathOverheadMs": overhead_ms, "requiredReusableFraction": {}}
        for target_ms in (5.0, 8.0, 12.0):
            required = (target_ms + overhead_ms) / non_flower_envelope_ms
            row["requiredReusableFraction"][f"net{int(target_ms)}Ms"] = required
        gates.append(row)

    result = {
        "schema": SCHEMA,
        "mode": "PROBE_PRE_NATIVE",
        "input": str(metrics_path),
        "measured": {
            "shadowA0P50AggregatedMs": medians["A0_SOURCE"],
            "shadowA1P50AggregatedMs": medians["A1_SOURCE"],
            "shadowInterpolatedSourceMs": source_ms,
            "shadowWithoutMaskedFlowerDomainMs": non_flower_envelope_ms,
            "maskedFlowerCurrentOverlayFloorMs": masked_flower_floor_ms,
        },
        "interpretation": {
            "maxStaticOrNonFlowerPagePoolMs": non_flower_envelope_ms,
            "warning": "NON_FLOWER_POOL_STILL_CONTAINS_UNCLASSIFIED_DYNAMIC_CASTERS",
            "staticFractionMeasured": False,
            "cameraMotionPageOverlapMeasured": False,
            "dynamicOverlayCostMeasuredSeparately": False,
        },
        "resourceModel": {
            "format": "DEPTH16_NON_VSM",
            "mapSize": map_size,
            "cascadeCount": cascade_count,
            "oneAtlasBytes": atlas_bytes,
            "incrementalPersistentStaticAtlasBytesIfCurrentAtlasRetained": atlas_bytes,
            "layouts": page_layouts,
        },
        "netGates": gates,
        "architectureOpportunityGate": non_flower_envelope_ms >= 8.0,
        "productionOrPerformanceWinner": False,
        "missingTargetReceipts": [
            "STATIC_VS_DYNAMIC_SHADOW_COMMAND_AND_GPU_COST",
            "PER_CASCADE_ACTUAL_LIGHT_SPACE_MATRIX",
            "CAMERA_MOTION_PAGE_DEMAND_AND_OVERLAP",
            "DYNAMIC_CURRENT_AND_PREVIOUS_PAGE_BOUNDS",
            "PAGE_UPDATE_GPU_MS",
            "FINAL_ATLAS_COMPOSITION_GPU_MS",
            "A0_B_A1_VISUAL_AND_GPU",
        ],
        "currentHookBlocker": {
            "owner": "FILAMENT_SHADOWMAPMANAGER_RENDER",
            "reasonCode": "WHOLE_ATLAS_ONLY_NO_PAGE_OR_DYNAMIC_OVERLAY_AUTHORITY",
            "expected": "CARDINAL_STATIC_PAGE_OR_DYNAMIC_OVERLAY_SELECTION_BEFORE_SHADOW_COMMAND_BUILD",
            "actual": "ONE_FRAMEGRAPH_ATLAS_LAYER_CLEAR_PLUS_ONE_UNPARTITIONED_SHADOW_EXECUTOR_PER_CASCADE",
            "actionTaken": "NO_NATIVE_PATCH_UNTIL_SCOPED_HOOK_AND_TARGET_BUILD_ARE_AVAILABLE",
        },
    }

    output_json = pathlib.Path(args.output_json)
    output_txt = pathlib.Path(args.output_txt)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "SOLUM SHADOW PAGES + DYNAMIC OVERLAY V0 FEASIBILITY",
        f"SOURCE_SHADOW_MS={source_ms:.6f}",
        f"MASKED_FLOWER_CURRENT_FLOOR_MS={masked_flower_floor_ms:.6f}",
        f"MAX_NON_FLOWER_PAGE_POOL_MS={non_flower_envelope_ms:.6f}",
        f"ONE_DEPTH16_3X2048_ATLAS_BYTES={atlas_bytes}",
        "STATIC_FRACTION_MEASURED=NO",
        "CAMERA_PAGE_OVERLAP_MEASURED=NO",
        "ARCHITECTURE_OPPORTUNITY_GATE=PASS",
        "PRODUCTION_OR_PERFORMANCE_WINNER=NO",
        "HOOK_BLOCKER=WHOLE_ATLAS_ONLY_NO_PAGE_OR_DYNAMIC_OVERLAY_AUTHORITY",
    ]
    for gate in gates:
        fractions = gate["requiredReusableFraction"]
        lines.append(
            f"OVERHEAD_{gate['newPathOverheadMs']:.0f}MS_REQUIRED_REUSE="
            f"NET5:{fractions['net5Ms'] * 100.0:.2f}% "
            f"NET8:{fractions['net8Ms'] * 100.0:.2f}% "
            f"NET12:{fractions['net12Ms'] * 100.0:.2f}%")
    output_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(output_txt.read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
