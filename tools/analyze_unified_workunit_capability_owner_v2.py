#!/usr/bin/env python3
"""Build a capability-only full-scene WorkUnit inventory and disjoint value ledger.

This is an offline PROBE.  It does not select assets by name, predict device FPS, or authorize
native implementation.  Names from source files are retained only as diagnostic provenance.
UNKNOWN or nested/correlated work receives zero conservative credit.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import pathlib
import re
import struct
from collections import Counter


SCHEMA = "solum.unified_workunit_capability_owner/v2"
TYPED_REVISIONS = [
    "WORLD_REV", "GEOMETRY_REV", "MATERIAL_REV", "TRANSFORM_REV",
    "DEFORMATION_REV", "LIGHT_REV", "SHADOW_REV", "ENVIRONMENT_REV",
    "WEATHER_REV", "CLOUD_DENSITY_REV", "CLOUD_LIGHT_REV", "CAMERA_REV",
    "RESOURCE_REV",
]


def load_json(path: pathlib.Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value: bool, reason: str) -> None:
    if not value:
        raise AssertionError(reason)


def report_int(text: str, key: str) -> int:
    match = re.search(rf"(?:^|[; ]){re.escape(key)}=(\d+)", text, re.MULTILINE)
    if match is None:
        raise ValueError(f"report_key_missing:{key}")
    return int(match.group(1))


def parse_glb(path: pathlib.Path) -> dict:
    payload = path.read_bytes()
    require(len(payload) >= 20, "glb_too_small")
    magic, version, length = struct.unpack_from("<III", payload, 0)
    require(magic == 0x46546C67 and version == 2 and length == len(payload),
            "glb_header_invalid")
    json_length, json_type = struct.unpack_from("<II", payload, 12)
    require(json_type == 0x4E4F534A, "glb_json_chunk_missing")
    return json.loads(payload[20:20 + json_length].rstrip(b" \0\r\n\t"))


def accessor_count(root: dict, index: int | None) -> int:
    accessors = root.get("accessors", [])
    if not isinstance(index, int) or not (0 <= index < len(accessors)):
        return 0
    return int(accessors[index].get("count", 0))


def primitive_span(root: dict, primitive: dict) -> tuple[float, float, float]:
    pos = primitive.get("attributes", {}).get("POSITION")
    accessors = root.get("accessors", [])
    if not isinstance(pos, int) or not (0 <= pos < len(accessors)):
        return (0.0, 0.0, 0.0)
    row = accessors[pos]
    lo, hi = row.get("min"), row.get("max")
    if not (isinstance(lo, list) and isinstance(hi, list)
            and len(lo) >= 3 and len(hi) >= 3):
        return (0.0, 0.0, 0.0)
    return tuple(max(0.0, float(hi[i]) - float(lo[i])) for i in range(3))


def material_requirements(material: dict) -> list[str]:
    result = ["CURRENT_DIRECT_LIGHT", "CURRENT_IBL", "CURRENT_SHADOW_SAMPLE"]
    pbr = material.get("pbrMetallicRoughness", {})
    if pbr.get("baseColorTexture") is not None:
        result.append("BASE_COLOR_TEXTURE")
    if pbr.get("metallicRoughnessTexture") is not None:
        result.append("METALLIC_ROUGHNESS_TEXTURE")
    if material.get("normalTexture") is not None:
        result.append("NORMAL_TEXTURE")
    if material.get("occlusionTexture") is not None:
        result.append("OCCLUSION_TEXTURE")
    if material.get("emissiveTexture") is not None:
        result.append("EMISSIVE_TEXTURE")
    return sorted(set(result))


def classify_stage(root: dict) -> tuple[list[dict], dict]:
    materials = root.get("materials", [])
    rows: list[dict] = []
    for ordinal, node in enumerate(root.get("nodes", [])):
        mesh_index = node.get("mesh")
        if not isinstance(mesh_index, int):
            continue
        mesh = root.get("meshes", [])[mesh_index]
        primitive_rows = []
        node_skinned = "skin" in node
        max_span = [0.0, 0.0, 0.0]
        for primitive_index, primitive in enumerate(mesh.get("primitives", [])):
            attributes = primitive.get("attributes", {})
            material_index = primitive.get("material", -1)
            material = (materials[material_index]
                        if isinstance(material_index, int)
                        and 0 <= material_index < len(materials) else {})
            coverage = material.get("alphaMode", "OPAQUE")
            morph = bool(primitive.get("targets"))
            jointed = any(key in attributes for key in
                          ("JOINTS_0", "WEIGHTS_0", "JOINTS_1", "WEIGHTS_1"))
            node_skinned = node_skinned or jointed
            triangle_topology = int(primitive.get("mode", 4)) == 4
            basic_attributes = all(key in attributes for key in
                                   ("POSITION", "NORMAL", "TEXCOORD_0"))
            supported = (triangle_topology and basic_attributes
                         and coverage in ("OPAQUE", "MASK") and not morph)
            indices = accessor_count(root, primitive.get("indices"))
            span = primitive_span(root, primitive)
            max_span = [max(max_span[i], span[i]) for i in range(3)]
            primitive_rows.append({
                "primitiveOrdinal": primitive_index,
                "coverage": coverage,
                "transparent": coverage == "BLEND",
                "refractive": coverage == "BLEND",
                "morphTargets": morph,
                "skinnedOrJointWeighted": jointed or "skin" in node,
                "fieldCapabilitySupported": supported,
                "triangleCount": indices // 3,
                "vertexCount": accessor_count(root, attributes.get("POSITION")),
                "doubleSided": bool(material.get("doubleSided", False)),
                "materialRequirements": material_requirements(material),
                "diagnosticMaterialLabel": material.get("name", str(material_index)),
            })
        coverage = sorted({row["coverage"] for row in primitive_rows})
        supported_count = sum(1 for row in primitive_rows
                              if row["fieldCapabilitySupported"])
        unsupported_count = len(primitive_rows) - supported_count
        large_footprint = max_span[0] >= 32.0 and max_span[2] >= 32.0
        if node_skinned and supported_count and unsupported_count:
            capability_class = "DYNAMIC_SKINNED_MIXED_COVERAGE"
        elif node_skinned and coverage == ["MASK"]:
            capability_class = "DYNAMIC_SKINNED_MASKED"
        elif node_skinned:
            capability_class = "DYNAMIC_SKINNED_OPAQUE"
        elif unsupported_count and not supported_count:
            capability_class = "CURRENT_VIEW_TRANSPARENT_OR_MORPH_SOURCE_ONLY"
        elif large_footprint:
            capability_class = "STATIC_OPAQUE_LARGE_FOOTPRINT_SURFACE"
        else:
            capability_class = "STATIC_OPAQUE_LOCAL_SURFACE_OR_PROP"
        canonical_units = 1 + (1 if supported_count and unsupported_count else 0)
        rows.append({
            "class": capability_class,
            "diagnosticNodeLabel": node.get("name", f"node_{ordinal}"),
            "selectionUsesDiagnosticLabel": False,
            "canonicalWorkUnitsEstimated": canonical_units,
            "instanceCount": 1,
            "primitiveCount": len(primitive_rows),
            "triangleCount": sum(row["triangleCount"] for row in primitive_rows),
            "coverage": coverage,
            "static": not node_skinned and not any(row["morphTargets"]
                                                    for row in primitive_rows),
            "dynamic": node_skinned or any(row["morphTargets"]
                                            for row in primitive_rows),
            "castShadows": "RUNTIME_EXACT_READBACK_UNAVAILABLE",
            "receiveShadows": "RUNTIME_EXACT_READBACK_UNAVAILABLE",
            "deformation": "SKIN_OR_MORPH_CURRENT" if node_skinned
                or any(row["morphTargets"] for row in primitive_rows) else "NONE",
            "currentLightDependency": True,
            "currentCameraDependency": True,
            "silhouetteSensitivity": "HIGH" if node_skinned or "MASK" in coverage
                else "NORMAL",
            "sourceFallback": unsupported_count > 0,
            "fieldCapablePrimitiveCount": supported_count,
            "sourceOnlyPrimitiveCount": unsupported_count,
            "localBoundsSpan": max_span,
            "primitiveCapabilities": primitive_rows,
        })
    return rows, {
        "renderableNodes": len(rows),
        "canonicalWorkUnitsEstimated": sum(row["canonicalWorkUnitsEstimated"]
                                            for row in rows),
        "primitives": sum(row["primitiveCount"] for row in rows),
        "fieldCapablePrimitives": sum(row["fieldCapablePrimitiveCount"] for row in rows),
        "sourceOnlyPrimitives": sum(row["sourceOnlyPrimitiveCount"] for row in rows),
        "triangles": sum(row["triangleCount"] for row in rows),
        "classHistogram": dict(Counter(row["class"] for row in rows)),
    }


def runtime_chunks(records: list[dict], limit: int) -> int:
    return sum(math.ceil(int(group["instanceCount"]) / limit)
               for row in records for group in row.get("runtimeGroups", []))


def weighted_triangles(records: list[dict], index_key: str, count_key: str) -> int:
    return sum(int(row[count_key]) * (int(row[index_key]) // 3) for row in records)


def vegetation_class(name: str, records: list[dict], work_units: int,
                     instances: int, triangles: int, coverage: str,
                     opaque_certified: bool, casts: bool) -> dict:
    return {
        "class": name,
        "canonicalWorkUnits": work_units,
        "sourceManifestGroups": sum(int(row.get("runtimeGroupCount", 0))
                                    for row in records),
        "instanceCount": instances,
        "sourceTriangleCount": triangles,
        "coverage": coverage,
        "opaqueCoverageCertified": opaque_certified,
        "static": "STATIC_TRANSFORMS",
        "dynamic": "CURRENT_INTERACTION_VERTEX_DEFORMATION",
        "castShadows": casts,
        "receiveShadows": True,
        "deformation": "CURRENT_PLAYER_INTERACTION_REQUIRED",
        "materialPbrRequirements": [
            "BASE_COLOR", "NORMAL", "AO", "SPECULAR", "SUBSURFACE",
            "CURRENT_DIRECT_LIGHT", "CURRENT_IBL", "CURRENT_FOG",
        ],
        "textureRequirements": "SOURCE_1024_TIER_CURRENT_BINDINGS",
        "silhouetteSensitivity": "HIGH",
        "currentLightDependency": True,
        "currentCameraDependency": True,
        "sourceFallback": True,
        "selectionOwner": "COVERAGE_AND_RUNTIME_RENDERABLE_CAPABILITIES",
        "diagnosticFamilyLabels": [row.get("family", row.get("name", ""))
                                   for row in records],
        "assetNamesInfluenceSelection": False,
    }


def write_csv(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            value = dict(row)
            for key in fields:
                if isinstance(value.get(key), (list, dict)):
                    value[key] = json.dumps(value[key], sort_keys=True,
                                            separators=(",", ":"))
            writer.writerow(value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage-glb", required=True)
    parser.add_argument("--grass-manifest", required=True)
    parser.add_argument("--flowers-manifest", required=True)
    parser.add_argument("--grass-java", required=True)
    parser.add_argument("--micro-result", required=True)
    parser.add_argument("--reality-result", required=True)
    parser.add_argument("--universal-result", required=True)
    parser.add_argument("--current-milestone", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--baseline-gpu-ms", type=float, default=131.34)
    parser.add_argument("--value-gate-percent", type=float, default=20.0)
    args = parser.parse_args()

    stage_path = pathlib.Path(args.stage_glb)
    grass_path = pathlib.Path(args.grass_manifest)
    flowers_path = pathlib.Path(args.flowers_manifest)
    java_path = pathlib.Path(args.grass_java)
    micro_path = pathlib.Path(args.micro_result)
    reality_path = pathlib.Path(args.reality_result)
    universal_path = pathlib.Path(args.universal_result)
    current_milestone_path = pathlib.Path(args.current_milestone)
    output = pathlib.Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    root = parse_glb(stage_path)
    grass = load_json(grass_path)
    flowers = load_json(flowers_path)
    micro = load_json(micro_path)
    reality = load_json(reality_path)
    universal_report = universal_path.read_text(encoding="utf-8")
    java = java_path.read_text(encoding="utf-8")
    current_milestone = current_milestone_path.read_text(encoding="utf-8")

    chunk_match = re.search(r"NATIVE_INSTANCE_BUFFER_GROUP_LIMIT\s*=\s*(\d+)", java)
    require(chunk_match is not None, "native_chunk_limit_missing")
    chunk_limit = int(chunk_match.group(1))
    ground_no_shadow = re.search(
        r"false\s*,\s*opaqueCoverageSafe\s*,\s*false\s*,\s*projectedContract",
        java, flags=re.MULTILINE) is not None
    flower_shadow = re.search(
        r"true\s*,\s*false\s*,\s*true\s*,\s*projectedContract",
        java, flags=re.MULTILINE) is not None
    require(ground_no_shadow and flower_shadow, "vegetation_shadow_contract_unproven")

    grass_rows = grass.get("families", [])
    flower_rows = flowers.get("species", [])
    opaque = [row for row in grass_rows
              if row.get("opaqueCoverage", {}).get("safe") is True]
    masked = [row for row in grass_rows
              if row.get("opaqueCoverage", {}).get("safe") is not True]
    opaque_instances = sum(int(row["selectedCount"]) for row in opaque)
    masked_instances = sum(int(row["selectedCount"]) for row in masked)
    flower_instances = sum(int(row["instanceCount"]) for row in flower_rows)
    opaque_triangles = weighted_triangles(opaque, "geometryIndexCount", "selectedCount")
    masked_triangles = weighted_triangles(masked, "geometryIndexCount", "selectedCount")
    flower_triangles = weighted_triangles(flower_rows, "indexCount", "instanceCount")

    vegetation = [
        vegetation_class("VEGETATION_OPAQUE_CERTIFIED_NON_SHADOW",
                         opaque, runtime_chunks(opaque, chunk_limit),
                         opaque_instances, opaque_triangles, "OPAQUE", True, False),
        vegetation_class("VEGETATION_MASKED_NON_SHADOW",
                         masked, runtime_chunks(masked, chunk_limit),
                         masked_instances, masked_triangles, "MASKED", False, False),
        vegetation_class("VEGETATION_MASKED_SHADOW_CASTER",
                         flower_rows, runtime_chunks(flower_rows, chunk_limit),
                         flower_instances, flower_triangles, "MASKED", False, True),
    ]
    stage_rows, stage_summary = classify_stage(root)
    vegetation_units = sum(row["canonicalWorkUnits"] for row in vegetation)
    reconstructed_units = vegetation_units + stage_summary["canonicalWorkUnitsEstimated"]
    runtime_readback_units = report_int(universal_report, "workUnitsTotal")
    runtime_field_eligible = report_int(universal_report, "fieldEligible")
    runtime_static_opaque = report_int(
        universal_report, "STATIC_OPAQUE_FIELD_WORKUNITS")
    runtime_skinned = report_int(
        universal_report, "SKINNED_DEFORMED_FIELD_WORKUNITS")
    runtime_partitioned = report_int(
        universal_report, "PRIMITIVE_PARTITIONED_FIELD_WORKUNITS")
    runtime_source_fallback = report_int(
        universal_report, "LOCAL_SOURCE_FALLBACK_WORKUNITS")
    unresolved_units = runtime_readback_units - reconstructed_units
    require(unresolved_units >= 0, "classified_units_exceed_runtime_readback")
    unknown_row = {
        "class": "RUNTIME_SOURCE_ONLY_UNRESOLVED_WITHOUT_WORKUNIT_TRACE",
        "canonicalWorkUnits": unresolved_units,
        "instanceCount": "UNKNOWN",
        "primitiveCount": "UNKNOWN",
        "coverage": "UNKNOWN",
        "static": "UNKNOWN",
        "dynamic": "UNKNOWN",
        "castShadows": "UNKNOWN",
        "receiveShadows": "UNKNOWN",
        "deformation": "UNKNOWN",
        "currentLightDependency": True,
        "currentCameraDependency": True,
        "sourceFallback": True,
        "conservativeCreditMs": 0.0,
        "reason": "DEVICE_WORKUNIT_TRACE_NOT_RETAINED;_UNCERTAIN_SOURCE",
    }

    baseline = args.baseline_gpu_ms
    gate_ms = baseline * args.value_gate_percent / 100.0
    micro_bound = float(micro["value"]["optimisticCredibleWholeGpuBoundMs"])
    reality_inputs = reality["inputs"]["accepted_device_evidence"]
    perfect_vegetation = float(reality_inputs["vegetation_first_removal_ms"]["value"])
    historical_field = float(reality_inputs["historical_field_ms"]["value"])
    sensus_bound = float(reality["visibility_oracle"]["bounded_sensus_gpu_ms"])
    shadow_history_killed = ("Shadow History V1: KILL" in current_milestone
                             and "1.95% slower" in current_milestone)
    require(shadow_history_killed, "latest_shadow_disposition_missing")

    owner_rows = [
        {
            "domain": "OPAQUE_CERTIFIED_GROUND_FIELDBLOCKS",
            "workUnitCount": vegetation[0]["canonicalWorkUnits"],
            "instanceCount": opaque_instances,
            "mainOwnerMs": "OPTIMISTIC_ALL_GRASS_MAIN_17.130",
            "structureOwnerMs": "UNKNOWN",
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "OPTIMISTIC_ALL_GRASS_MAIN_17.130",
            "gateOpportunityUpperBoundMs": micro_bound,
            "evidence": "DEVICE_MAIN_DELTA_PLUS_OFFLINE_OVERLAP_UPPER_BOUND",
            "creditReason": "EXACT_SOURCE_TEMPLATES;_SHADOW_FALSE;_UNKNOWN_COST_ZERO",
        },
        {
            "domain": "MASKED_GROUND_FIELDBLOCKS",
            "workUnitCount": vegetation[1]["canonicalWorkUnits"],
            "instanceCount": masked_instances,
            "mainOwnerMs": "UNKNOWN_NOT_ISOLATED_FROM_ALL_GRASS",
            "structureOwnerMs": "UNKNOWN",
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "UNKNOWN",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "CAPABILITY_INVENTORY_EXACT;_OWNER_ATTRIBUTION_MISSING",
            "creditReason": "MASKED_CURRENT_COVERAGE_AND_VALUE_NOT_PROVEN",
        },
        {
            "domain": "MASKED_FLOWER_SHADOW_FIELDBLOCKS",
            "workUnitCount": vegetation[2]["canonicalWorkUnits"],
            "instanceCount": flower_instances,
            "mainOwnerMs": "UNSTABLE_BOUND_4.235",
            "structureOwnerMs": "UNKNOWN",
            "shadowOwnerMs": "UNSTABLE_BOUND_4.430",
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "UNSTABLE_WHOLE_7.224",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "DEVICE_DESTRUCTIVE_A0_A1_DRIFT_5.91_PERCENT_INVALID",
            "creditReason": "SOURCE_STABILITY_GATE_EXCEEDED",
        },
        {
            "domain": "STATIC_OPAQUE_STAGE_SURFACES_AND_PROPS",
            "workUnitCount": sum(row["canonicalWorkUnitsEstimated"] for row in stage_rows
                                 if row["static"] and row["fieldCapablePrimitiveCount"]),
            "instanceCount": sum(row["instanceCount"] for row in stage_rows
                                 if row["static"] and row["fieldCapablePrimitiveCount"]),
            "mainOwnerMs": "UNKNOWN",
            "structureOwnerMs": "UNKNOWN",
            "shadowOwnerMs": "UNKNOWN",
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "UNKNOWN",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "CAPABILITY_INVENTORY_ONLY",
            "creditReason": "NO_CLASS_ISOLATED_DEVICE_DELTA",
        },
        {
            "domain": "DYNAMIC_SKINNED_OR_MORPH_STAGE",
            "workUnitCount": sum(row["canonicalWorkUnitsEstimated"] for row in stage_rows
                                 if row["dynamic"]),
            "instanceCount": sum(row["instanceCount"] for row in stage_rows
                                 if row["dynamic"]),
            "mainOwnerMs": "UNKNOWN",
            "structureOwnerMs": "CURRENT_NOT_REUSABLE_WITHOUT_POSE_KEY",
            "shadowOwnerMs": "UNKNOWN",
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "UNKNOWN",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "CAPABILITY_INVENTORY_ONLY",
            "creditReason": "CURRENT_POSE_AND_VIEW_REQUIRED",
        },
        {
            "domain": "SENSUS_INSIDE_FRUSTUM_OCCLUSION",
            "workUnitCount": 698,
            "instanceCount": 26719,
            "mainOwnerMs": sensus_bound,
            "structureOwnerMs": 0.0,
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": sensus_bound,
            "gateOpportunityUpperBoundMs": sensus_bound,
            "evidence": "REPLAY_BOUNDED_CONSERVATIVE_OCCLUSION_ORACLE",
            "creditReason": "PROVEN_OCCLUDED_ZERO;_FRUSTUM_DUPLICATE_ZERO",
        },
        {
            "domain": "TESSERA_STRUCTURE_WORLD_STABLE",
            "workUnitCount": 715,
            "instanceCount": "MIXED",
            "mainOwnerMs": 0.0,
            "structureOwnerMs": "RAW_NESTED_BOUND_10.187",
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "RAW_NESTED_BOUND_10.187",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "MECHANICS_COUNTERS_EXIST;_NO_POSITIVE_DISJOINT_WHOLE_GPU_AB",
            "creditReason": "R30F_INVALID_CAPTURE;_OLD_INCREMENTAL_RESULT_NOISE",
        },
        {
            "domain": "TESSERA_SHADOW_WORLD_STABLE_HISTORY",
            "workUnitCount": "MIXED_CASTERS",
            "instanceCount": "MIXED",
            "mainOwnerMs": 0.0,
            "structureOwnerMs": 0.0,
            "shadowOwnerMs": "RAW_PASS_ENVELOPE_28.320",
            "otherDisjointOwnerMs": 0.0,
            "totalDisjointOwnerEnvelopeMs": "RAW_PASS_ENVELOPE_28.320",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "DEVICE_AB_REJECTED",
            "creditReason": "140_OF_141_REUSED_BUT_WHOLE_GPU_1.95_PERCENT_SLOWER",
        },
        {
            "domain": "CLOUD_TYPED_WORLD_DENSITY_LIGHTING",
            "workUnitCount": "CANONICAL_GEOMETRY_WORKUNIT_NOT_YET_PROJECTED",
            "instanceCount": 1,
            "mainOwnerMs": 0.0,
            "structureOwnerMs": 0.0,
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": "RAW_CLOUD_ENVELOPE_34.840",
            "totalDisjointOwnerEnvelopeMs": "RAW_CLOUD_ENVELOPE_34.840",
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "FULL_CLOUDS_PRESENT;_NO_ACCEPTED_TYPED_REUSE_AB",
            "creditReason": "CURRENT_VIEW_MUST_REMAIN_CURRENT;_REUSABLE_FRACTION_UNKNOWN",
        },
        {
            "domain": "CONDUCTOR_REVISION_DRIVEN_UPDATES",
            "workUnitCount": runtime_readback_units,
            "instanceCount": "MIXED",
            "mainOwnerMs": 0.0,
            "structureOwnerMs": 0.0,
            "shadowOwnerMs": 0.0,
            "otherDisjointOwnerMs": "CPU_ONLY_UNATTRIBUTED",
            "totalDisjointOwnerEnvelopeMs": 0.0,
            "gateOpportunityUpperBoundMs": 0.0,
            "evidence": "NO_DIRECT_GPU_CREDIT",
            "creditReason": "GPU_UPDATE_FREQUENCY_SAVING_NOT_ISOLATED",
        },
    ]

    field_bound = micro_bound
    tessera_incremental = 0.0
    sensus_incremental = sensus_bound
    conductor_incremental = 0.0
    combined = field_bound + tessera_incremental + sensus_incremental + conductor_incremental
    model_rows = []
    remaining = baseline
    for owner, saving, evidence in (
        ("SENSUS", sensus_incremental, "REPLAY_BOUNDED"),
        ("TESSERA", tessera_incremental, "UNKNOWN_SAVING_ZERO"),
        ("FIELD", field_bound, "OFFLINE_OPTIMISTIC_BOUND"),
        ("CONDUCTOR", conductor_incremental, "NO_DIRECT_GPU_CREDIT"),
        ("CARDINAL", 0.0, "EXECUTION_OWNER_NO_SEPARATE_CREDIT"),
    ):
        before = remaining
        remaining = max(0.0, remaining - saving)
        model_rows.append({
            "owner": owner,
            "beforeMs": before,
            "creditedSavingMs": saving,
            "afterMs": remaining,
            "evidence": evidence,
            "appliedOnlyToRemainingWork": True,
        })

    pass_gate = combined >= gate_ms
    result = {
        "schema": SCHEMA,
        "mode": "PROBE",
        "selectionLaw": "CAPABILITY_ONLY_ASSET_NAMES_DIAGNOSTIC_ONLY",
        "performanceClaim": "NONE_OFFLINE_BOUNDS_ONLY",
        "inputs": {
            "stageGlb": str(stage_path),
            "stageGlbSha256": sha256(stage_path),
            "grassManifestSha256": sha256(grass_path),
            "flowersManifestSha256": sha256(flowers_path),
            "grassJavaSha256": sha256(java_path),
            "microResultSha256": sha256(micro_path),
            "realityResultSha256": sha256(reality_path),
            "universalResultSha256": sha256(universal_path),
            "currentMilestoneSha256": sha256(current_milestone_path),
            "baselineGpuP50Ms": baseline,
            "baselineEvidence": "CORRECTED_TERMUX_REAL_MALI_FULL_SCENE",
        },
        "inventory": {
            "canonicalIdentity": "SolumCanonicalWorkUnitV1",
            "runtimeReadbackWorkUnits": runtime_readback_units,
            "runtimeReadbackFieldEligible": runtime_field_eligible,
            "runtimeReadbackCounters": {
                "staticOpaqueField": runtime_static_opaque,
                "skinnedDeformedField": runtime_skinned,
                "primitivePartitionedFieldOverlappingCategory": runtime_partitioned,
                "localSourceFallback": runtime_source_fallback,
                "counterSemantics": "PARTITIONED_OVERLAPS_STATIC_OR_SKINNED_DOMAIN",
            },
            "classifiedWorkUnits": reconstructed_units,
            "unresolvedRuntimeWorkUnits": unresolved_units,
            "vegetationWorkUnits": vegetation_units,
            "vegetationInstances": opaque_instances + masked_instances + flower_instances,
            "vegetationSourceTriangles": opaque_triangles + masked_triangles + flower_triangles,
            "stage": stage_summary,
            "vegetationClasses": vegetation,
            "stageRecords": stage_rows,
            "unresolvedClass": unknown_row,
            "typedRevisionSlotsRequired": TYPED_REVISIONS,
            "currentRuntimeRevisionSlots": [
                "TRANSFORM_REV", "POSE_REV", "MATERIAL_REV", "RESOURCE_REV"],
            "runtimeRevisionSchemaGap": [
                row for row in TYPED_REVISIONS
                if row not in ("TRANSFORM_REV", "MATERIAL_REV", "RESOURCE_REV")],
            "cloudCanonicalProjection": "MISSING_IN_CURRENT_GEOMETRY_WORKUNIT_DOMAIN",
        },
        "ownerLedger": owner_rows,
        "model": {
            "sourceWholeGpuMs": baseline,
            "valueGatePercent": args.value_gate_percent,
            "valueGateMs": gate_ms,
            "FIELD_ONLY_BOUND_MS": field_bound,
            "FIELD_BOUND_CLASS": "OPTIMISTIC_UPPER_BOUND_NOT_DEVICE_ACCEPTED",
            "TESSERA_INCREMENTAL_BOUND_MS": tessera_incremental,
            "SENSUS_INCREMENTAL_BOUND_MS": sensus_incremental,
            "CONDUCTOR_INCREMENTAL_BOUND_MS": conductor_incremental,
            "COMBINED_DISJOINT_BOUND_MS": combined,
            "COMBINED_BOUND_CLASS": "OPTIMISTIC_UPPER_BOUND",
            "CONSERVATIVE_VALUE_GATE_PASS": False,
            "COMBINED_WHOLE_GPU_PERCENT": combined * 100.0 / baseline,
            "GAP_TO_GATE_MS": gate_ms - combined,
            "remainingGpuMs": remaining,
            "sequentialFirstRemoval": model_rows,
            "valueGatePass": pass_gate,
        },
        "boundedContextNotCredited": {
            "perfectVegetationFirstRemovalMs": perfect_vegetation,
            "perfectVegetationBasisGpuMs": float(
                reality_inputs["source_gpu_ms"]["value"]),
            "historicalFieldSavingMs": historical_field,
            "historicalFieldQuality": "NOT_ACCEPTED",
            "allVegetationOwnerMagnitude": "BREAKTHROUGH_CLASS_THEORETICAL_ONLY",
            "shadowRawPassMs": 28.32,
            "shadowHistoryDisposition": "KILL_WHOLE_GPU_1.95_PERCENT_SLOWER",
            "cloudRawPassMs": 34.84,
            "cloudTypedReusableFraction": "UNKNOWN",
            "structureRawNestedBoundMs": 10.187,
            "structureDisjointWholeGpuValue": "UNKNOWN_ZERO_CREDIT",
        },
        "architecture": {
            "field": "CHEAPEST_EQUIVALENT_REPRESENTATION_BEFORE_SOURCE_RASTER",
            "sensus": "DO_NOT_ADMIT_PROVEN_IRRELEVANT_WORK;_FRUSTUM_NOT_NEW_CREDIT",
            "tessera": "WORLD_STABLE_BASE_PLUS_DYNAMIC_DELTA_PLUS_CURRENT_VIEW",
            "conductor": "REVISION_EVENT_DEADLINE_DRIVEN;_CURRENT_VIEW_CURRENT",
            "cardinal": "EXECUTE_EXACTLY_ONE_SELECTED_PATH",
            "cloud": "CLOUD_DENSITY_WORLD_PLUS_CLOUD_LIGHTING_STATE_PLUS_CLOUD_CURRENT_VIEW",
            "source": "UNSUPPORTED_OR_UNCERTAIN_LOCAL_SOURCE",
            "finalRgbReuse": False,
            "parallelRegistryCreated": False,
        },
        "decision": {
            "status": "VALUE_GATE_PASS" if pass_gate else "VALUE_GATE_FAIL",
            "reasonCode": "COMBINED_CONSERVATIVE_OPPORTUNITY_AT_LEAST_20_PERCENT"
                if pass_gate else "BROAD_CAPABILITY_INVENTORY_OWNER_ATTRIBUTION_INSUFFICIENT",
            "filamentPatchAuthorized": pass_gate,
            "nativeImplementationAuthorized": pass_gate,
            "deviceBracketAuthorized": pass_gate,
            "exactBlocker": (
                "The complete capability inventory exists, but only the opaque non-shadow "
                "FieldBlock overlap has a bounded exact-representation opportunity. Masked "
                "ground, flower shadow, static stage, typed Structure/Cloud and update-rate "
                "owners lack stable disjoint positive value; later physical Shadow history was "
                "negative. UNKNOWN receives zero credit, leaving the combined model below 20%."
            ) if not pass_gate else "NONE",
            "nextProof": (
                "Obtain one stable capability-class first-removal bracket for masked ground + "
                "shadow-casting flowers + static surfaces, with exact pass attribution and "
                "A0/A1 drift <=5%, or prove a typed world-stable intermediate's positive "
                "whole-GPU delta. Do not patch Filament before that bound exceeds 26.268 ms."
            ),
        },
    }

    (output / "capability_inventory.json").write_text(
        json.dumps(result["inventory"], indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    (output / "disjoint_owner_ledger.json").write_text(
        json.dumps(owner_rows, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    (output / "unified_value_model.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    inventory_csv = []
    for row in vegetation:
        inventory_csv.append({
            "class": row["class"], "workUnits": row["canonicalWorkUnits"],
            "instances": row["instanceCount"], "primitives": row["sourceTriangleCount"],
            "coverage": row["coverage"], "static": row["static"],
            "dynamic": row["dynamic"], "castShadows": row["castShadows"],
            "receiveShadows": row["receiveShadows"], "sourceFallback": True,
        })
    for cls, count in stage_summary["classHistogram"].items():
        matched = [row for row in stage_rows if row["class"] == cls]
        inventory_csv.append({
            "class": cls,
            "workUnits": sum(row["canonicalWorkUnitsEstimated"] for row in matched),
            "instances": count,
            "primitives": sum(row["triangleCount"] for row in matched),
            "coverage": sorted({value for row in matched for value in row["coverage"]}),
            "static": all(row["static"] for row in matched),
            "dynamic": any(row["dynamic"] for row in matched),
            "castShadows": "UNKNOWN", "receiveShadows": "UNKNOWN",
            "sourceFallback": any(row["sourceFallback"] for row in matched),
        })
    inventory_csv.append({
        "class": unknown_row["class"], "workUnits": unresolved_units,
        "instances": "UNKNOWN", "primitives": "UNKNOWN", "coverage": "UNKNOWN",
        "static": "UNKNOWN", "dynamic": "UNKNOWN", "castShadows": "UNKNOWN",
        "receiveShadows": "UNKNOWN", "sourceFallback": True,
    })
    write_csv(output / "capability_inventory.csv", inventory_csv,
              ["class", "workUnits", "instances", "primitives", "coverage", "static",
               "dynamic", "castShadows", "receiveShadows", "sourceFallback"])
    write_csv(output / "disjoint_owner_ledger.csv", owner_rows,
              ["domain", "workUnitCount", "instanceCount", "mainOwnerMs",
               "structureOwnerMs", "shadowOwnerMs", "otherDisjointOwnerMs",
               "totalDisjointOwnerEnvelopeMs", "gateOpportunityUpperBoundMs",
               "evidence", "creditReason"])

    text = [
        "SOLUM UNIFIED WORKUNIT / FIELDBLOCK V2 — BROAD CAPABILITY VALUE PROOF",
        f"RESULT={result['decision']['status']}",
        f"WHY={result['decision']['reasonCode']}",
        f"CANONICAL_RUNTIME_WORKUNITS={runtime_readback_units}",
        f"CLASSIFIED_WORKUNITS={reconstructed_units}",
        f"UNRESOLVED_SOURCE_WORKUNITS={unresolved_units}",
        f"VEGETATION_WORKUNITS={vegetation_units}",
        f"VEGETATION_INSTANCES={result['inventory']['vegetationInstances']}",
        f"VEGETATION_SOURCE_TRIANGLES={result['inventory']['vegetationSourceTriangles']}",
        f"STAGE_RENDERABLE_NODES={stage_summary['renderableNodes']}",
        f"STAGE_PRIMITIVES={stage_summary['primitives']}",
        f"FIELD_ONLY_BOUND_MS={field_bound:.6f}",
        f"TESSERA_INCREMENTAL_BOUND_MS={tessera_incremental:.6f}",
        f"SENSUS_INCREMENTAL_BOUND_MS={sensus_incremental:.6f}",
        f"CONDUCTOR_INCREMENTAL_BOUND_MS={conductor_incremental:.6f}",
        f"COMBINED_DISJOINT_BOUND_MS={combined:.6f}",
        "COMBINED_BOUND_CLASS=OPTIMISTIC_UPPER_BOUND",
        "CONSERVATIVE_VALUE_GATE_PASS=NO",
        f"COMBINED_WHOLE_GPU_PERCENT={combined * 100.0 / baseline:.6f}",
        f"VALUE_GATE_MS={gate_ms:.6f}",
        f"GAP_TO_GATE_MS={gate_ms - combined:.6f}",
        f"PERFECT_VEGETATION_FIRST_REMOVAL_MS_NOT_CREDITED={perfect_vegetation:.6f}",
        f"HISTORICAL_FIELD_MS_NOT_CREDITED={historical_field:.6f}",
        "SHADOW_HISTORY_CONSERVATIVE_CREDIT_MS=0.000000",
        "CLOUD_TYPED_REUSE_CONSERVATIVE_CREDIT_MS=0.000000",
        "STRUCTURE_REUSE_CONSERVATIVE_CREDIT_MS=0.000000",
        f"FILAMENT_PATCH_AUTHORIZED={'YES' if pass_gate else 'NO'}",
        f"DEVICE_BRACKET_AUTHORIZED={'YES' if pass_gate else 'NO'}",
        "CLOUDS_PRESENT=YES",
        "UDS_CLOUD_PATH_ACTIVE=YES",
        "PERFORMANCE_CLAIM=NONE_OFFLINE_BOUNDS_ONLY",
        f"EXACT_BLOCKER={result['decision']['exactBlocker']}",
        f"NEXT_EXACT_ACTION={result['decision']['nextProof']}",
    ]
    (output / "result.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
