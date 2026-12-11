#!/usr/bin/env python3
"""SOLUM Device 40-60 Reality Lab V1 replay/oracle.

This is an evidence tool, not a renderer.  It consumes immutable Meadow cook
artifacts and accepted device brackets, runs a conservative terrain visibility
oracle, applies a first-removal ledger, and emits explicitly-labelled bounds.
It never treats a modelled frame rate as device-measured FPS.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import struct
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


SCHEMA = "solum.device_40_60_reality_lab/v1"
DEPTH_W = 96
DEPTH_H = 192
DEPTH_MARGIN_M = 0.08
CAMERA = {
    "position": [0.0, 6.5, 38.0],
    "forward": [0.0, -0.13135199, -0.9913358],
    "vertical_fov_degrees": 46.397182,
    "aspect": 0.45918366,
    "source": "SOLUM_PASS1B_VEGETATION_RUNTIME_RECEIPT (25).json",
}

# Same-device accepted evidence.  Each number retains its provenance and label.
EVIDENCE = {
    "source_gpu_ms": {
        "value": 151.102808,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt SOURCE average A0/A1",
    },
    "source_fps": {
        "value": 6.325434,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt SOURCE average A0/A1",
    },
    "stripped_floor_gpu_ms": {
        "value": 16.358461,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt C5 p50",
    },
    "stripped_floor_fps": {
        "value": 60.026884,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt C5; non-production short bound",
    },
    "vegetation_first_removal_ms": {
        "value": 66.582,
        "label": "DEVICE_DERIVED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt C0->C1 first-removal ladder",
    },
    "vegetation_subowner_total_ms": {
        "value": 60.079,
        "label": "DEVICE_DERIVED",
        "source": "SOLUM_VEGETATION_MAINPASS_SUBOWNER_ORACLE_V1 (1).txt",
    },
    "historical_field_ms": {
        "value": 32.841,
        "label": "DEVICE_DERIVED",
        "source": "SOLUM_UNIVERSAL_FIELD_SENSUS_TESSERA_INTEGRATION_PROOF_V1_RESULT (1).txt",
    },
    "tessera_static_core_upper_ms": {
        "value": 20.373539,
        "label": "THEORETICAL_UPPER_BOUND",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt C4->C5; aggregate core bound, not accepted Main Color reuse",
    },
    "structure_vegetation_bound_ms": {
        "value": 10.187,
        "label": "DEVICE_DERIVED",
        "source": "SOLUM_VEGETATION_MAINPASS_SUBOWNER_ORACLE_V1 (1).txt",
    },
    "cloud_first_removal_ms": {
        "value": 24.666077,
        "label": "DEVICE_DERIVED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt C1->C2",
    },
    "shadow_safe_reuse_ms": {
        "value": 5.633,
        "label": "DEVICE_MEASURED",
        "source": "Patch 4 R24 accepted static shadow-history bracket",
    },
    "main_color_source_ms": {
        "value": 65.935,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt raw pass timing",
    },
    "post_upscale_source_ms": {
        "value": 9.055,
        "label": "DEVICE_MEASURED",
        "source": "SOLUM_TARGET_GAP_OWNER_CLOSURE_V1.txt; scene-coupled",
    },
}


@dataclass(frozen=True)
class WorkUnit:
    stable_id: str
    domain: str
    center: tuple[float, float, float]
    extent: tuple[float, float, float]
    instances: int
    source_primitives: int


def vdot(a: Iterable[float], b: Iterable[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def vsub(a: Iterable[float], b: Iterable[float]) -> tuple[float, float, float]:
    x = tuple(a)
    y = tuple(b)
    return x[0] - y[0], x[1] - y[1], x[2] - y[2]


def vcross(a: Iterable[float], b: Iterable[float]) -> tuple[float, float, float]:
    x = tuple(a)
    y = tuple(b)
    return x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]


def vnorm(a: Iterable[float]) -> tuple[float, float, float]:
    x = tuple(a)
    n = math.sqrt(vdot(x, x))
    if n <= 1.0e-12:
        raise ValueError("zero vector")
    return x[0] / n, x[1] / n, x[2] / n


class CameraProjector:
    def __init__(self, camera: dict):
        self.position = tuple(camera["position"])
        self.forward = vnorm(camera["forward"])
        self.right = vnorm(vcross(self.forward, (0.0, 1.0, 0.0)))
        self.up = vnorm(vcross(self.right, self.forward))
        self.tan_y = math.tan(math.radians(camera["vertical_fov_degrees"]) * 0.5)
        self.tan_x = self.tan_y * camera["aspect"]

    def project(self, p: Iterable[float]) -> tuple[float, float, float] | None:
        rel = vsub(p, self.position)
        depth = vdot(rel, self.forward)
        if not math.isfinite(depth) or depth <= 0.05:
            return None
        return vdot(rel, self.right) / (depth * self.tan_x), vdot(rel, self.up) / (depth * self.tan_y), depth


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_sht1(path: Path) -> tuple[dict, list[tuple[float, float, float]]]:
    payload = path.read_bytes()
    if len(payload) < 48 or payload[:4] != b"SHT1":
        raise ValueError("SHT1 header invalid")
    version, header, width, height, count = struct.unpack_from("<5i", payload, 4)
    origin_x, origin_z, spacing_x, spacing_z, height_scale, height_bias = struct.unpack_from("<6f", payload, 24)
    if version != 1 or header != 48 or count != width * height or len(payload) != 48 + count * 2:
        raise ValueError("SHT1 contract invalid")
    samples = struct.unpack_from(f"<{count}H", payload, 48)
    vertices = []
    for gy in range(height):
        for gx in range(width):
            # Same axis mapping as SolumLandscapeHeightfield/SolumTerrainOcclusionDepthV1.
            vertices.append((origin_x + gy * spacing_x, samples[gy * width + gx] * height_scale + height_bias, origin_z + gx * spacing_z))
    return {
        "sha256": sha256(path), "width": width, "height": height,
        "origin_x": origin_x, "origin_z": origin_z,
        "spacing_x": spacing_x, "spacing_z": spacing_z,
    }, vertices


def load_work_units(grass_path: Path, flowers_path: Path) -> list[WorkUnit]:
    units: list[WorkUnit] = []
    for domain, path, collection, index_key, name_key in (
        ("GRASS", grass_path, "families", "geometryIndexCount", "family"),
        ("FLOWER", flowers_path, "species", "indexCount", "name"),
    ):
        data = json.loads(path.read_text(encoding="utf-8"))
        for record in data[collection]:
            per_instance = int(record[index_key]) // 3
            for number, group in enumerate(record["runtimeGroups"]):
                lo = group["boundsMin"]
                hi = group["boundsMax"]
                center = tuple((float(lo[i]) + float(hi[i])) * 0.5 for i in range(3))
                extent = tuple(max(0.0, (float(hi[i]) - float(lo[i])) * 0.5) for i in range(3))
                instances = int(group["instanceCount"])
                # Runtime creates one canonical WorkUnit per native instance-buffer
                # chunk (limit 64), retaining the manifest group's conservative box.
                # This reproduces the accepted 581 grass + 117 flower = 698 truth.
                remaining = instances
                chunk = 0
                while remaining > 0:
                    chunk_instances = min(64, remaining)
                    units.append(WorkUnit(
                        f"{domain}:{record[name_key]}:{number}:{chunk}", domain,
                        center, extent, chunk_instances,
                        chunk_instances * per_instance,
                    ))
                    remaining -= chunk_instances
                    chunk += 1
    return units


def edge(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def inside(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], positive: bool) -> bool:
    e0, e1, e2 = edge(a, b, p), edge(b, c, p), edge(c, a, p)
    return (e0 > 1.0e-9 and e1 > 1.0e-9 and e2 > 1.0e-9) if positive else (e0 < -1.0e-9 and e1 < -1.0e-9 and e2 < -1.0e-9)


def cell(value: float, size: int) -> int:
    return max(0, min(size - 1, int(math.floor((value * 0.5 + 0.5) * size))))


def build_certified_depth(projector: CameraProjector, meta: dict, vertices: list[tuple[float, float, float]]) -> tuple[list[float | None], dict]:
    projected = [projector.project(v) for v in vertices]
    depth: list[float | None] = [None] * (DEPTH_W * DEPTH_H)
    considered = certified = 0
    w, h = meta["width"], meta["height"]
    for gy in range(h - 1):
        for gx in range(w - 1):
            v00 = gy * w + gx
            for tri in ((v00, v00 + 1, v00 + w + 1), (v00, v00 + w + 1, v00 + w)):
                considered += 1
                points = [projected[i] for i in tri]
                if any(p is None for p in points):
                    continue
                p0, p1, p2 = points  # type: ignore[misc]
                a, b, c = (p0[0], p0[1]), (p1[0], p1[1]), (p2[0], p2[1])
                area = edge(a, b, c)
                if not math.isfinite(area) or abs(area) <= 1.0e-9:
                    continue
                min_x, max_x = max(-1.0, min(a[0], b[0], c[0])), min(1.0, max(a[0], b[0], c[0]))
                min_y, max_y = max(-1.0, min(a[1], b[1], c[1])), min(1.0, max(a[1], b[1], c[1]))
                if min_x >= max_x or min_y >= max_y:
                    continue
                writes = 0
                for y in range(cell(min_y, DEPTH_H), cell(max_y, DEPTH_H) + 1):
                    ya, yb = -1.0 + 2.0 * y / DEPTH_H, -1.0 + 2.0 * (y + 1) / DEPTH_H
                    for x in range(cell(min_x, DEPTH_W), cell(max_x, DEPTH_W) + 1):
                        xa, xb = -1.0 + 2.0 * x / DEPTH_W, -1.0 + 2.0 * (x + 1) / DEPTH_W
                        corners = ((xa, ya), (xb, ya), (xa, yb), (xb, yb))
                        if not all(inside(p, a, b, c, area > 0.0) for p in corners):
                            continue
                        index = y * DEPTH_W + x
                        far = max(p0[2], p1[2], p2[2])
                        if depth[index] is None or far < depth[index]:
                            depth[index] = far
                            writes += 1
                if writes:
                    certified += 1
    return depth, {
        "triangles_considered": considered,
        "triangles_certified": certified,
        "certified_cells": sum(value is not None for value in depth),
        "grid": f"{DEPTH_W}x{DEPTH_H}",
    }


def classify(unit: WorkUnit, projector: CameraProjector, depth: list[float | None]) -> tuple[str, int]:
    projected = []
    for corner in range(8):
        p = tuple(unit.center[i] + (-unit.extent[i] if (corner & (1 << i)) == 0 else unit.extent[i]) for i in range(3))
        q = projector.project(p)
        if q is None:
            return "UNCERTAIN_RENDER", 0
        projected.append(q)
    min_x, max_x = min(p[0] for p in projected), max(p[0] for p in projected)
    min_y, max_y = min(p[1] for p in projected), max(p[1] for p in projected)
    if max_x < -1.0 or min_x > 1.0 or max_y < -1.0 or min_y > 1.0:
        return "OUTSIDE_FRUSTUM", 0
    min_x, max_x = max(-1.0, min_x), min(1.0, max_x)
    min_y, max_y = max(-1.0, min_y), min(1.0, max_y)
    nearest = min(p[2] for p in projected)
    cells = 0
    for y in range(cell(min_y, DEPTH_H), cell(max_y, DEPTH_H) + 1):
        for x in range(cell(min_x, DEPTH_W), cell(max_x, DEPTH_W) + 1):
            cells += 1
            terrain = depth[y * DEPTH_W + x]
            if terrain is None or nearest <= terrain + DEPTH_MARGIN_M:
                return "UNCERTAIN_RENDER", cells
    return ("PROVEN_OCCLUDED" if cells else "UNCERTAIN_RENDER"), cells


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * q
    lo, hi = math.floor(rank), math.ceil(rank)
    return ordered[lo] if lo == hi else ordered[lo] * (hi - rank) + ordered[hi] * (rank - lo)


def ms_to_fps(ms: float) -> float:
    return 1000.0 / max(ms, 1.0e-6)


def tournament(sensus_ms: float) -> list[dict]:
    source = EVIDENCE["source_gpu_ms"]["value"]
    field = EVIDENCE["vegetation_first_removal_ms"]["value"]
    tessera = EVIDENCE["tessera_static_core_upper_ms"]["value"]
    # No quality-safe Cloud saving has passed device A/B.  The destructive C1->C2
    # bracket remains diagnostic only and therefore receives zero P6 credit.
    cloud = 0.0
    shadow = EVIDENCE["shadow_safe_reuse_ms"]["value"]
    rows = [
        ("P0_SOURCE", []),
        ("P1_PERFECT_FIELD", [("FIELD", field)]),
        ("P2_PERFECT_SENSUS", [("SENSUS", sensus_ms)]),
        ("P3_PERFECT_TESSERA", [("TESSERA", tessera)]),
        ("P4_FIELD_SENSUS", [("FIELD", field), ("SENSUS", sensus_ms)]),
        ("P5_FIELD_SENSUS_TESSERA", [("FIELD", field), ("SENSUS", sensus_ms), ("TESSERA", tessera)]),
        ("P6_ALL_SAFE_DOMAIN_BOUNDS", [("FIELD", field), ("SENSUS", sensus_ms), ("TESSERA", tessera), ("CLOUD", cloud), ("SHADOW", shadow)]),
    ]
    result = []
    for name, removals in rows:
        remaining = source
        ledger = []
        for owner, requested in removals:
            credited = max(0.0, min(requested, remaining))
            remaining -= credited
            ledger.append({"first_removal_owner": owner, "credited_ms": credited})
        result.append({
            "id": name, "evidence_label": "DEVICE_MEASURED" if not removals else "THEORETICAL_UPPER_BOUND",
            "source_gpu_ms": source, "remaining_gpu_ms": remaining,
            "device_measured_fps": EVIDENCE["source_fps"]["value"] if not removals else None,
            "model_fps_from_gpu_p50": ms_to_fps(remaining),
            "first_removal_ledger": ledger,
        })
    return result


def sweep(sensus_ms: float) -> tuple[list[dict], dict]:
    source = EVIDENCE["source_gpu_ms"]["value"]
    bounds = {
        "FIELD": EVIDENCE["vegetation_first_removal_ms"]["value"],
        "SENSUS": sensus_ms,
        "TESSERA": EVIDENCE["tessera_static_core_upper_ms"]["value"],
        "CLOUD": 0.0,
        "SHADOW": EVIDENCE["shadow_safe_reuse_ms"]["value"],
    }
    fractions = [i / 10.0 for i in range(11)]
    domain_fractions = [0.0, 0.25, 0.5, 0.75, 1.0]
    best: dict[tuple[int, int], dict] = {}
    count = 0
    for field in fractions:
        for tessera in fractions:
            for cloud in domain_fractions:
                for shadow in domain_fractions:
                    for sensus in (0.0, 1.0):
                        count += 1
                        remaining = source
                        for owner, fraction in (("FIELD", field), ("SENSUS", sensus), ("TESSERA", tessera), ("CLOUD", cloud), ("SHADOW", shadow)):
                            remaining -= min(remaining, bounds[owner] * fraction)
                        fps = ms_to_fps(remaining)
                        for target in (40, 45, 50, 55, 60):
                            for reserve in (0, 10, 15, 20):
                                key = (target, reserve)
                                required_ms = 1000.0 / (target * (1.0 + reserve / 100.0))
                                score = abs(remaining - required_ms)
                                row = {
                                    "target_fps": target, "reserve_percent": reserve,
                                    "required_gpu_ms": required_ms, "model_gpu_ms": remaining,
                                    "model_fps": fps, "field_fraction": field,
                                    "sensus_fraction": sensus, "tessera_fraction": tessera,
                                    "cloud_fraction": cloud, "shadow_fraction": shadow,
                                    "distance_to_required_ms": score,
                                }
                                if key not in best or score < best[key]["distance_to_required_ms"]:
                                    best[key] = row
    floor = EVIDENCE["stripped_floor_gpu_ms"]["value"]
    p6_ms = tournament(sensus_ms)[-1]["remaining_gpu_ms"]
    result = []
    for key in sorted(best):
        row = best[key]
        required = row["required_gpu_ms"]
        if required < floor:
            status = "IMPOSSIBLE_ON_MEASURED_FLOOR"
        elif p6_ms <= required:
            status = "CURRENTLY_UNPROVEN"
        else:
            status = "PLAUSIBLE_ONLY_WITH_DEEP_RENDERER_CHANGE"
        row.update({
            "status": status,
            "best_quality_locked_model": "NONE_PROVEN; row is counterfactual nearest point",
            "confidence": "MEDIUM" if status == "IMPOSSIBLE_ON_MEASURED_FLOOR" else "LOW",
            "evidence_label": "COUNTERFACTUAL_MODEL",
            "floor_evidence_label": "DEVICE_MEASURED_SHORT_NON_PRODUCTION",
        })
        result.append(row)
    return result, {"configurations_evaluated": count, "model": "COUNTERFACTUAL_MODEL", "unknown_savings_zero_in_conservative_model": True}


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    grass = repo / "apps/engine/src/main/assets/private_premium/grass/grass_variety_manifest.json"
    flowers = repo / "apps/engine/src/main/assets/private_premium/grass/meadow_flowers_manifest.json"
    sht = repo / "apps/engine/src/main/assets/private_premium/meadow/meadow_heightfield.sht"
    units = load_work_units(grass, flowers)
    meta, terrain = load_sht1(sht)
    projector = CameraProjector(CAMERA)
    started = time.perf_counter()
    depth, depth_stats = build_certified_depth(projector, meta, terrain)
    decisions = []
    counts = {"OUTSIDE_FRUSTUM": 0, "PROVEN_OCCLUDED": 0, "UNCERTAIN_RENDER": 0}
    primitives = {key: 0 for key in counts}
    instances = {key: 0 for key in counts}
    for unit in units:
        result, tested_cells = classify(unit, projector, depth)
        counts[result] += 1
        primitives[result] += unit.source_primitives
        instances[result] += unit.instances
        decisions.append({
            **asdict(unit), "classification": result,
            "projected_cells_tested": tested_cells,
            "first_removal_owner": "RENDERER_FRUSTUM" if result == "OUTSIDE_FRUSTUM" else ("SENSUS_OCCLUSION_ORACLE" if result == "PROVEN_OCCLUDED" else "NONE"),
            "executed_work": result == "UNCERTAIN_RENDER",
            "evidence_label": "REPLAY_EXACT" if result == "OUTSIDE_FRUSTUM" else "REPLAY_BOUNDED",
        })
    oracle_seconds = time.perf_counter() - started
    inside_primitives = primitives["PROVEN_OCCLUDED"] + primitives["UNCERTAIN_RENDER"]
    occluded_ratio = primitives["PROVEN_OCCLUDED"] / inside_primitives if inside_primitives else 0.0
    # Device ms is a bounded attribution: primitive share is not assumed to be a universal GPU slope.
    sensus_ms = min(EVIDENCE["vegetation_first_removal_ms"]["value"] * occluded_ratio, EVIDENCE["vegetation_first_removal_ms"]["value"])
    tournament_rows = tournament(sensus_ms)
    frontier, sweep_meta = sweep(sensus_ms)
    source_ms = EVIDENCE["source_gpu_ms"]["value"]
    shadow_safe_ms = EVIDENCE["shadow_safe_reuse_ms"]["value"]
    historical_field_ms = EVIDENCE["historical_field_ms"]["value"]
    field_perfect_ms = EVIDENCE["vegetation_first_removal_ms"]["value"]
    tessera_perfect_ms = EVIDENCE["tessera_static_core_upper_ms"]["value"]
    cloud_destructive_ms = EVIDENCE["cloud_first_removal_ms"]["value"]
    conservative_ms = source_ms - shadow_safe_ms
    central_ms = source_ms - historical_field_ms - shadow_safe_ms
    optimistic_physical_ms = source_ms - field_perfect_ms - sensus_ms - tessera_perfect_ms - shadow_safe_ms
    destructive_cloud_diagnostic_ms = optimistic_physical_ms - cloud_destructive_ms
    models = {
        "CONSERVATIVE_MODEL": {
            "remaining_gpu_ms": conservative_ms,
            "model_fps_from_gpu_p50": ms_to_fps(conservative_ms),
            "credits": {"SHADOW_STATIC_ACCEPTED": shadow_safe_ms},
            "unknown_savings": 0.0,
            "label": "REPLAY_BOUNDED",
        },
        "CENTRAL_MODEL": {
            "remaining_gpu_ms": central_ms,
            "model_fps_from_gpu_p50": ms_to_fps(central_ms),
            "credits": {"FIELD_HISTORICAL_DIFFERENT_BUILD": historical_field_ms, "SHADOW_STATIC_ACCEPTED": shadow_safe_ms},
            "warning": "Historical Field value calibrates a range; it is not current-build acceptance.",
            "label": "COUNTERFACTUAL_MODEL",
        },
        "OPTIMISTIC_BUT_PHYSICAL_MODEL": {
            "remaining_gpu_ms": optimistic_physical_ms,
            "model_fps_from_gpu_p50": ms_to_fps(optimistic_physical_ms),
            "credits": {"FIELD_PERFECT": field_perfect_ms, "SENSUS_PERFECT": sensus_ms, "TESSERA_PERFECT": tessera_perfect_ms, "SHADOW_SAFE": shadow_safe_ms, "CLOUD_SAFE": 0.0},
            "warning": "Theoretical upper bound, not a proven quality-locked implementation.",
            "label": "THEORETICAL_UPPER_BOUND",
        },
        "DESTRUCTIVE_CLOUD_DIAGNOSTIC_ONLY": {
            "remaining_gpu_ms": destructive_cloud_diagnostic_ms,
            "model_fps_from_gpu_p50": ms_to_fps(destructive_cloud_diagnostic_ms),
            "cloud_credit_ms": cloud_destructive_ms,
            "warning": "Not quality-safe and not P6 credit; shows that even the destructive Cloud bracket does not reach 40 FPS.",
            "label": "THEORETICAL_UPPER_BOUND",
        },
    }
    required_savings = []
    for target in (40, 45, 50, 55, 60):
        for reserve in (0, 10, 15, 20):
            budget = 1000.0 / (target * (1.0 + reserve / 100.0))
            required_savings.append({
                "target_fps": target, "reserve_percent": reserve,
                "gpu_budget_ms": budget,
                "required_saving_from_source_ms": source_ms - budget,
                "remaining_gap_after_p6_safe_ms": max(0.0, optimistic_physical_ms - budget),
                "remaining_gap_after_destructive_cloud_diagnostic_ms": max(0.0, destructive_cloud_diagnostic_ms - budget),
            })
    subsystems = [
        {"subsystem": "FIELD", "current_real_behavior": "CURRENT DEVICE Gate1 execution exists; profitability not yet accepted", "replayed_correct_ms": EVIDENCE["historical_field_ms"]["value"], "replayed_evidence_label": "COUNTERFACTUAL_MODEL_CALIBRATED_BY_HISTORICAL_DEVICE", "perfect_upper_ms": EVIDENCE["vegetation_first_removal_ms"]["value"], "perfect_evidence_label": "THEORETICAL_UPPER_BOUND", "overhead": "UNKNOWN current-build", "failure_mode": "geometry/command reduction may leave pixel owner"},
        {"subsystem": "SENSUS", "current_real_behavior": "outside-frustum duplicate gives zero incremental value", "replayed_correct_ms": sensus_ms, "replayed_evidence_label": "REPLAY_BOUNDED", "perfect_upper_ms": sensus_ms, "perfect_evidence_label": "REPLAY_BOUNDED_CANONICAL_POSE", "overhead": f"offline Python oracle {oracle_seconds:.6f}s; Android hot-path cost UNKNOWN", "failure_mode": "open Meadow has little certified inside-frustum occlusion"},
        {"subsystem": "TESSERA", "current_real_behavior": "Structure path exists; current Main Color device proof missing", "replayed_correct_ms": 0.0, "replayed_evidence_label": "UNKNOWN_SAVING_ZERO", "perfect_upper_ms": EVIDENCE["tessera_static_core_upper_ms"]["value"], "perfect_evidence_label": "THEORETICAL_UPPER_BOUND", "overhead": "UNKNOWN", "failure_mode": "camera/current-view invalidates unsafe reuse"},
        {"subsystem": "CONDUCTOR", "current_real_behavior": "semantic admission owner", "replayed_correct_ms": 0.0, "replayed_evidence_label": "NO_DIRECT_GPU_CREDIT", "perfect_upper_ms": 0.0, "perfect_evidence_label": "NO_DIRECT_GPU_CREDIT", "overhead": "historical p50~18us p95~37us p99~54us", "failure_mode": "churn or proof cost exceeds removed work"},
        {"subsystem": "CARDINAL", "current_real_behavior": "execution counters and 164->132 / 331338->184698 proof exist", "replayed_correct_ms": 0.0, "replayed_evidence_label": "UNKNOWN_SAVING_ZERO", "perfect_upper_ms": 0.0, "perfect_evidence_label": "UNKNOWN", "overhead": "publication cost UNKNOWN frame-correlated", "failure_mode": "logical removal does not attack dominant pixels"},
        {"subsystem": "SCENEXUS", "current_real_behavior": "699/164/535 stable prepared truth", "replayed_correct_ms": 0.0, "replayed_evidence_label": "NO_DIRECT_GPU_CREDIT", "perfect_upper_ms": 0.0, "perfect_evidence_label": "NO_DIRECT_GPU_CREDIT", "overhead": "UNKNOWN frame-correlated", "failure_mode": "hierarchy is enablement, not direct GPU saving"},
        {"subsystem": "GUARDIAN_GOVERNOR", "current_real_behavior": "control concepts exist", "replayed_correct_ms": 0.0, "replayed_evidence_label": "UNKNOWN_SAVING_ZERO", "perfect_upper_ms": 0.0, "perfect_evidence_label": "NO_DIRECT_GPU_CREDIT", "overhead": "UNKNOWN", "failure_mode": "cannot govern into a budget no safe configuration reaches"},
        {"subsystem": "CLOUD", "current_real_behavior": "no accepted quality-safe production A/B", "replayed_correct_ms": 0.0, "replayed_evidence_label": "UNKNOWN_SAVING_ZERO", "perfect_upper_ms": EVIDENCE["cloud_first_removal_ms"]["value"], "perfect_evidence_label": "THEORETICAL_DESTRUCTIVE_DIAGNOSTIC_ONLY", "overhead": "UNKNOWN cache bandwidth", "failure_mode": "stale camera/weather lighting"},
        {"subsystem": "SHADOW", "current_real_behavior": "static history saving accepted; dynamic safety open", "replayed_correct_ms": EVIDENCE["shadow_safe_reuse_ms"]["value"], "replayed_evidence_label": "DEVICE_MEASURED_STATIC", "perfect_upper_ms": EVIDENCE["shadow_safe_reuse_ms"]["value"], "perfect_evidence_label": "REPLAY_BOUNDED_STATIC_ONLY", "overhead": "included in device bracket", "failure_mode": "moving caster/light invalidation"},
        {"subsystem": "MAIN_COLOR_OTHER", "current_real_behavior": "dominant opaque/pixel owner", "replayed_correct_ms": 0.0, "replayed_evidence_label": "UNKNOWN_SAVING_ZERO", "perfect_upper_ms": 0.0, "perfect_evidence_label": "UNKNOWN", "overhead": "UNKNOWN", "failure_mode": "no accepted quality-safe owner after rejected Materion candidates"},
    ]
    payload = {
        "schema": SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "evidence_law": "Every numeric claim is labelled; modelled FPS is never device-measured FPS.",
        "inputs": {
            "camera": CAMERA, "terrain": meta,
            "grass_manifest_sha256": sha256(grass), "flowers_manifest_sha256": sha256(flowers),
            "accepted_device_evidence": EVIDENCE,
        },
        "visibility_oracle": {
            "algorithm": "conservative exact-SHT1 fully-covered 96x192 cells; UNCERTAIN->RENDER",
            "evidence_label": "REPLAY_BOUNDED", "runtime_seconds_python": oracle_seconds,
            "runtime_is_not_android_cost": True, "depth": depth_stats,
            "work_units": len(units), "counts": counts, "instances": instances,
            "source_primitives": primitives, "inside_frustum_occluded_primitive_ratio": occluded_ratio,
            "bounded_sensus_gpu_ms": sensus_ms,
        },
        "perfect_tournament": tournament_rows,
        "device_calibrated_models": models,
        "required_savings": required_savings,
        "configuration_sweep": sweep_meta,
        "target_feasibility": frontier,
        "subsystem_bounds": subsystems,
        "sustained_phone_profile": {
            "status": "UNKNOWN_PENDING_INSTRUMENTATION_DEVICE_RUN",
            "required_windows_minutes": ["0-1", "1-3", "3-5", "5-10", "10-15"],
            "do_not_substitute": "short C5/source captures are not sustained evidence",
        },
        "limitations": [
            "Static canonical Meadow pose only; full motion route requires instrumentation trace.",
            "Occlusion ms is bounded from primitive share and is not a universal GPU slope.",
            "Tessera Main Color reuse remains unproven; only an aggregate theoretical upper bound is shown.",
            "Cloud destructive bound is not an accepted quality-safe production saving.",
            "No sustained thermal or clock conclusion is made before the device run.",
        ],
    }
    (out / "device_40_60_reality_lab.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(out / "device_40_60_frontier.csv", frontier, [
        "target_fps", "reserve_percent", "required_gpu_ms", "model_gpu_ms", "model_fps",
        "status", "confidence", "evidence_label", "floor_evidence_label", "best_quality_locked_model", "field_fraction", "sensus_fraction",
        "tessera_fraction", "cloud_fraction", "shadow_fraction",
    ])
    write_csv(out / "device_40_60_subsystem_bounds.csv", subsystems, [
        "subsystem", "current_real_behavior", "replayed_correct_ms", "replayed_evidence_label",
        "perfect_upper_ms", "perfect_evidence_label",
        "overhead", "failure_mode",
    ])
    with (out / "device_40_60_canonical_trace.jsonl").open("w", encoding="utf-8") as stream:
        stream.write(json.dumps({"record": "CHECKPOINT", "camera": CAMERA, "terrain": meta, "evidence_label": "REPLAY_EXACT"}, sort_keys=True) + "\n")
        for row in decisions:
            stream.write(json.dumps({"record": "WORK_UNIT", **row}, sort_keys=True) + "\n")
    print(json.dumps({
        "status": "PASS", "work_units": len(units), "counts": counts,
        "inside_frustum_occluded_primitive_ratio": occluded_ratio,
        "sensus_bounded_ms": sensus_ms, "sweep_configurations": sweep_meta["configurations_evaluated"],
        "p6_gpu_ms": tournament_rows[-1]["remaining_gpu_ms"],
        "p6_model_fps": tournament_rows[-1]["model_fps_from_gpu_p50"],
        "output": str(out),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
