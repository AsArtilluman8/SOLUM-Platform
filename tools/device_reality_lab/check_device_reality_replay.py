#!/usr/bin/env python3
"""Deterministic contract checks for Device Reality Lab replay output."""

import argparse
import csv
import json
from pathlib import Path


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise AssertionError(reason)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.output
    data = json.loads((root / "device_40_60_reality_lab.json").read_text(encoding="utf-8"))
    oracle = data["visibility_oracle"]
    require(data["schema"] == "solum.device_40_60_reality_lab/v1", "schema")
    require(oracle["work_units"] == 698, "canonical_vegetation_work_units")
    require(oracle["counts"]["OUTSIDE_FRUSTUM"] == 107, "device_frustum_receipt_parity")
    require(oracle["counts"]["PROVEN_OCCLUDED"] == 0, "meadow_inside_frustum_occlusion_truth")
    require(sum(oracle["counts"].values()) == 698, "oracle_count_balance")
    tournament = data["perfect_tournament"]
    require([row["id"] for row in tournament] == [
        "P0_SOURCE", "P1_PERFECT_FIELD", "P2_PERFECT_SENSUS",
        "P3_PERFECT_TESSERA", "P4_FIELD_SENSUS",
        "P5_FIELD_SENSUS_TESSERA", "P6_ALL_SAFE_DOMAIN_BOUNDS",
    ], "tournament_order")
    p6 = tournament[-1]
    cloud = [x for x in p6["first_removal_ledger"] if x["first_removal_owner"] == "CLOUD"]
    require(len(cloud) == 1 and cloud[0]["credited_ms"] == 0.0, "unproven_cloud_not_credited")
    require(p6["remaining_gpu_ms"] > 25.0, "p6_does_not_fabricate_40fps")
    require(p6["device_measured_fps"] is None, "model_not_device_measured")
    require(tournament[0]["device_measured_fps"] == 6.325434, "p0_device_fps")
    with (root / "device_40_60_frontier.csv").open(encoding="utf-8", newline="") as stream:
        frontier = list(csv.DictReader(stream))
    require(len(frontier) == 20, "frontier_20_cells")
    require(len({(row["target_fps"], row["reserve_percent"]) for row in frontier}) == 20, "frontier_unique")
    trace_lines = (root / "device_40_60_canonical_trace.jsonl").read_text(encoding="utf-8").splitlines()
    require(len(trace_lines) == 699, "trace_checkpoint_plus_698")
    require(json.loads(trace_lines[0])["record"] == "CHECKPOINT", "trace_checkpoint")
    print("DEVICE_REALITY_REPLAY_CONTRACT=PASS")
    print("WORK_UNITS=698")
    print("FRUSTUM_PARITY=107")
    print("OCCLUDED_INSIDE_FRUSTUM=0")
    print("P6_SAFE_GPU_MS=%.6f" % p6["remaining_gpu_ms"])
    print("P6_SAFE_MODEL_FPS=%.6f" % p6["model_fps_from_gpu_p50"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
