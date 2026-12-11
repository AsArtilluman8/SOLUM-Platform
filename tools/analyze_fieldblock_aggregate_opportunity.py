#!/usr/bin/env python3
"""Bounded offline value gate for a structural FieldBlock aggregate-attribute path.

This is not an FPS model.  It measures source triangle sample overlap for every family whose
manifest capability proves opaque coverage.  The resulting bound is deliberately optimistic:
it assumes all measured overlap inside the already measured Grass owner can be removed for free.
If even that bound misses the mission gate, a raster-then-aggregate implementation must not be
sent to an expensive physical bracket.
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import pathlib
import struct
import time


SCHEMA = "solum.fieldblock.aggregate_attribute_opportunity/v1"


def load_json(path: pathlib.Path) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def multiply(matrix: list[float], value: tuple[float, float, float, float]):
    x, y, z, w = value
    return (
        matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12] * w,
        matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13] * w,
        matrix[2] * x + matrix[6] * y + matrix[10] * z + matrix[14] * w,
        matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15] * w,
    )


def parse_geometry(path: pathlib.Path):
    payload = path.read_bytes()
    if len(payload) < 24 or payload[:4] != b"SGB1":
        raise ValueError(f"sgb_header:{path}")
    version, vertex_count, index_count, stride, vertex_bytes = struct.unpack_from(
        "<5I", payload, 4)
    if version != 1 or stride != 32 or index_count % 3 != 0:
        raise ValueError(f"sgb_contract:{path}")
    if vertex_bytes != vertex_count * stride:
        raise ValueError(f"sgb_vertex_bytes:{path}")
    offset = 24
    vertices = [
        struct.unpack_from("<3f", payload, offset + index * stride)
        for index in range(vertex_count)
    ]
    offset += vertex_bytes
    expected = offset + index_count * 2
    if len(payload) != expected:
        raise ValueError(f"sgb_size:{path}:{len(payload)}:{expected}")
    indices = struct.unpack_from("<" + "H" * index_count, payload, offset)
    triangles = [indices[index:index + 3] for index in range(0, index_count, 3)]
    return vertices, triangles


def percentile(sorted_values: list[int], q: float) -> int | None:
    if not sorted_values:
        return None
    return sorted_values[min(len(sorted_values) - 1, int(len(sorted_values) * q))]


def measure(
        manifest: dict,
        manifest_root: pathlib.Path,
        transforms: bytes,
        view: list[float],
        projection: list[float],
        width: int,
        height: int) -> dict:
    counts = array.array("H", [0]) * (width * height)
    source_triangles = 0
    sampled_triangles = 0
    fragment_evaluations = 0
    started = time.monotonic()

    def project(point):
        camera = multiply(view, (point[0], point[1], point[2], 1.0))
        clip = multiply(projection, camera)
        if clip[3] <= 0.0:
            return None
        return (
            (clip[0] / clip[3] * 0.5 + 0.5) * width,
            (clip[1] / clip[3] * 0.5 + 0.5) * height,
        )

    for family in manifest.get("families", []):
        if not isinstance(family, dict):
            continue
        capability = family.get("opaqueCoverage", {})
        if not isinstance(capability, dict) or capability.get("safe") is not True:
            continue
        geometry_name = family.get("geometry")
        if not isinstance(geometry_name, str) or not geometry_name:
            raise ValueError("capability_geometry_missing")
        vertices, triangles = parse_geometry(manifest_root / geometry_name)
        for group in family.get("runtimeGroups", []):
            base = int(group.get("baseInstance", -1))
            count = int(group.get("instanceCount", 0))
            if base < 0 or count <= 0:
                raise ValueError("runtime_group_range_invalid")
            for instance_index in range(base, base + count):
                offset = instance_index * 48
                if offset + 48 > len(transforms):
                    raise ValueError("transform_payload_overflow")
                affine = struct.unpack_from("<12f", transforms, offset)
                projected = []
                for x, y, z in vertices:
                    world = (
                        affine[0] * x + affine[1] * y + affine[2] * z + affine[3],
                        affine[4] * x + affine[5] * y + affine[6] * z + affine[7],
                        affine[8] * x + affine[9] * y + affine[10] * z + affine[11],
                    )
                    projected.append(project(world))
                for triangle in triangles:
                    source_triangles += 1
                    p0, p1, p2 = (projected[triangle[0]], projected[triangle[1]],
                                  projected[triangle[2]])
                    if p0 is None or p1 is None or p2 is None:
                        continue
                    x0, y0 = p0
                    x1, y1 = p1
                    x2, y2 = p2
                    lo_x = max(0, math.floor(min(x0, x1, x2)))
                    hi_x = min(width - 1, math.floor(max(x0, x1, x2)))
                    lo_y = max(0, math.floor(min(y0, y1, y2)))
                    hi_y = min(height - 1, math.floor(max(y0, y1, y2)))
                    if hi_x < lo_x or hi_y < lo_y:
                        continue
                    denominator = ((y1 - y2) * (x0 - x2)
                                   + (x2 - x1) * (y0 - y2))
                    if abs(denominator) < 1.0e-12:
                        continue
                    triangle_hit = False
                    for pixel_y in range(lo_y, hi_y + 1):
                        sample_y = pixel_y + 0.5
                        row = pixel_y * width
                        for pixel_x in range(lo_x, hi_x + 1):
                            sample_x = pixel_x + 0.5
                            u = ((y1 - y2) * (sample_x - x2)
                                 + (x2 - x1) * (sample_y - y2)) / denominator
                            v = ((y2 - y0) * (sample_x - x2)
                                 + (x0 - x2) * (sample_y - y2)) / denominator
                            if u >= -1.0e-9 and v >= -1.0e-9 \
                                    and u + v <= 1.000000001:
                                index = row + pixel_x
                                if counts[index] < 65535:
                                    counts[index] += 1
                                fragment_evaluations += 1
                                triangle_hit = True
                    if triangle_hit:
                        sampled_triangles += 1

    occupied = sorted(value for value in counts if value)
    aggregate_layers = {}
    for layers in (1, 2, 3, 4, 8):
        evaluations = sum(min(value, layers) for value in occupied)
        saved = fragment_evaluations - evaluations
        aggregate_layers[str(layers)] = {
            "aggregateEvaluations": evaluations,
            "savedEvaluations": saved,
            "savedPercent": 0.0 if fragment_evaluations == 0
                else saved * 100.0 / fragment_evaluations,
            "samplesOverLayerBudget": sum(value > layers for value in occupied),
        }
    return {
        "width": width,
        "height": height,
        "sourceTriangles": source_triangles,
        "trianglesHittingSamples": sampled_triangles,
        "fragmentEvaluations": fragment_evaluations,
        "uniqueCoveredSamples": len(occupied),
        "overlapRatio": None if not occupied
            else fragment_evaluations / len(occupied),
        "coverageCountP50": percentile(occupied, 0.50),
        "coverageCountP75": percentile(occupied, 0.75),
        "coverageCountP90": percentile(occupied, 0.90),
        "coverageCountP95": percentile(occupied, 0.95),
        "coverageCountP99": percentile(occupied, 0.99),
        "coverageCountMax": occupied[-1] if occupied else None,
        "aggregateLayers": aggregate_layers,
        "elapsedSeconds": time.monotonic() - started,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--frame-context", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    parser.add_argument("--grass-owner-percent", type=float, default=28.25)
    parser.add_argument("--value-gate-percent", type=float, default=20.0)
    args = parser.parse_args()

    manifest_path = pathlib.Path(args.manifest)
    context_path = pathlib.Path(args.frame_context)
    manifest = load_json(manifest_path)
    context = load_json(context_path)
    view = context.get("viewMatrix")
    projection = context.get("projectionMatrix")
    internal = context.get("internalResolution", {})
    if not isinstance(view, list) or len(view) != 16 \
            or not isinstance(projection, list) or len(projection) != 16:
        raise ValueError("camera_matrix_contract_missing")
    width = int(internal.get("width", 0))
    height = int(internal.get("height", 0))
    if width <= 0 or height <= 0:
        raise ValueError("internal_resolution_invalid")

    runtime = manifest.get("runtime", {})
    transform_contract = runtime.get("transformTexture", {}) \
        if isinstance(runtime, dict) else {}
    transform_name = transform_contract.get("path") \
        if isinstance(transform_contract, dict) else None
    if not isinstance(transform_name, str) or not transform_name:
        raise ValueError("transform_path_missing")
    transforms = (manifest_path.parent / transform_name).read_bytes()

    tiles = set()
    capable_groups = 0
    capable_instances = 0
    for family in manifest.get("families", []):
        capability = family.get("opaqueCoverage", {}) if isinstance(family, dict) else {}
        if not isinstance(capability, dict) or capability.get("safe") is not True:
            continue
        for group in family.get("runtimeGroups", []):
            tile = group.get("tile")
            if isinstance(tile, list) and len(tile) == 2:
                tiles.add((int(tile[0]), int(tile[1])))
            capable_groups += 1
            capable_instances += int(group.get("instanceCount", 0))

    native = measure(manifest, manifest_path.parent, transforms, view, projection,
                     width, height)
    half_pixel = measure(manifest, manifest_path.parent, transforms, view, projection,
                         width * 2, height * 2)
    one_layer_saved = half_pixel["aggregateLayers"]["1"]["savedPercent"]
    two_layer_saved = half_pixel["aggregateLayers"]["2"]["savedPercent"]
    optimistic_one_layer_whole = args.grass_owner_percent * one_layer_saved / 100.0
    optimistic_two_layer_whole = args.grass_owner_percent * two_layer_saved / 100.0
    value_pass = optimistic_one_layer_whole >= args.value_gate_percent

    result = {
        "schema": SCHEMA,
        "manifestSha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "frameContextSha256": hashlib.sha256(context_path.read_bytes()).hexdigest(),
        "selectionOwner": "MANIFEST_OPAQUE_COVERAGE_CAPABILITY",
        "assetNamesInfluenceDecision": False,
        "fieldBlockOwner": "WORLD_TILE",
        "fieldBlockCount": len(tiles),
        "capableGroupCount": capable_groups,
        "capableInstanceCount": capable_instances,
        "nativeSampleRaster": native,
        "halfPixelConservativeRaster": half_pixel,
        "measuredGrassWholeGpuOwnerPercent": args.grass_owner_percent,
        "valueGatePercent": args.value_gate_percent,
        "optimisticOneLayerWholeGpuOpportunityPercent": optimistic_one_layer_whole,
        "optimisticTwoLayerWholeGpuOpportunityPercent": optimistic_two_layer_whole,
        "rasterThenAggregateValueGatePass": value_pass,
        "performanceClaim": "NONE_OFFLINE_UPPER_BOUND_ONLY",
        "verdict": "PASS_VALUE_GATE" if value_pass
            else "REJECT_RASTER_THEN_AGGREGATE_BELOW_VALUE_GATE",
        "exactBlocker": "SOURCE_GEOMETRY_RASTER_AND_SHADOW_WORK_REMAIN;_A_NEW_TYPED_"
            "REPRESENTATION_MUST_AVOID_SOURCE_RASTER_OR_REUSE_VALID_WORLD_INTERMEDIATES",
    }
    output_json = pathlib.Path(args.output_json)
    output_txt = pathlib.Path(args.output_txt)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_txt.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    lines = [
        "SOLUM FIELDBLOCK AGGREGATE ATTRIBUTE OFFLINE VALUE GATE",
        f"VERDICT={result['verdict']}",
        f"FIELDBLOCKS={len(tiles)}",
        f"CAPABLE_GROUPS={capable_groups}",
        f"CAPABLE_INSTANCES={capable_instances}",
        f"HALF_PIXEL_FRAGMENT_EVALUATIONS={half_pixel['fragmentEvaluations']}",
        f"HALF_PIXEL_UNIQUE_SAMPLES={half_pixel['uniqueCoveredSamples']}",
        f"HALF_PIXEL_OVERLAP={half_pixel['overlapRatio']:.6f}",
        f"ONE_LAYER_SAVED_PERCENT={one_layer_saved:.6f}",
        f"TWO_LAYER_SAVED_PERCENT={two_layer_saved:.6f}",
        f"OPTIMISTIC_ONE_LAYER_WHOLE_GPU_PERCENT={optimistic_one_layer_whole:.6f}",
        f"OPTIMISTIC_TWO_LAYER_WHOLE_GPU_PERCENT={optimistic_two_layer_whole:.6f}",
        f"VALUE_GATE_PERCENT={args.value_gate_percent:.6f}",
        "PERFORMANCE_CLAIM=NONE_OFFLINE_UPPER_BOUND_ONLY",
        f"EXACT_BLOCKER={result['exactBlocker']}",
    ]
    output_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
