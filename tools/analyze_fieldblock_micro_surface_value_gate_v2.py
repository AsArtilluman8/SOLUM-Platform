#!/usr/bin/env python3
"""Offline gate for a shared-template micro-surface FieldBlock execution path.

The candidate is deliberately structural rather than another geometry simplifier: it keeps the
exact source templates, transforms, UVs, normals and current material references, groups them by
world FieldBlock, and asks whether a camera-current visibility/attribute resolve could remove
enough duplicate fragment work to justify a native Filament experiment.

This tool does not predict device FPS.  UNKNOWN work receives zero credit.  In particular, a
correlated pass delta is not credited to an eligible subset when source construction proves that
the subset does not cast shadows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import struct
from collections import defaultdict


SCHEMA = "solum.fieldblock.micro_surface_value_gate/v2"
CANDIDATE = "SHARED_TEMPLATE_MICRO_SURFACE_VISIBILITY_FIELDBLOCK_V2"
TYPED_REVISIONS = [
    "WORLD_REV", "GEOMETRY_REV", "MATERIAL_REV", "TRANSFORM_REV",
    "DEFORMATION_REV", "LIGHT_REV", "SHADOW_REV", "ENVIRONMENT_REV",
    "WEATHER_REV", "CLOUD_DENSITY_REV", "CLOUD_LIGHT_REV", "CAMERA_REV",
    "RESOURCE_REV",
]


def load_json(path: pathlib.Path) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_sgb(path: pathlib.Path) -> dict:
    payload = path.read_bytes()
    if len(payload) < 24 or payload[:4] != b"SGB1":
        raise ValueError(f"sgb_header:{path}")
    version, vertices, indices, stride, vertex_bytes = struct.unpack_from(
        "<5I", payload, 4)
    if version != 1 or stride != 32 or indices % 3 != 0:
        raise ValueError(f"sgb_contract:{path}")
    if vertex_bytes != vertices * stride or len(payload) != 24 + vertex_bytes + indices * 2:
        raise ValueError(f"sgb_size:{path}")
    return {
        "path": path.name,
        "sha256": sha256(path),
        "bytes": len(payload),
        "vertexCount": vertices,
        "indexCount": indices,
        "triangleCount": indices // 3,
        "vertexStrideBytes": stride,
    }


def source_proves_no_shadow(java_source: str) -> bool:
    # The variety-grass native path passes flower=false, capability, castShadows=false.
    return re.search(
        r"false\s*,\s*opaqueCoverageSafe\s*,\s*false\s*,\s*projectedContract",
        java_source,
        flags=re.MULTILINE,
    ) is not None


def build_fieldblocks(manifest: dict, root: pathlib.Path) -> tuple[list[dict], dict]:
    by_tile: dict[tuple[int, int], list[dict]] = defaultdict(list)
    templates: dict[str, dict] = {}
    capable_instances = 0
    capable_groups = 0
    exact_triangles = 0

    for family_index, family in enumerate(manifest.get("families", [])):
        if not isinstance(family, dict):
            continue
        coverage = family.get("opaqueCoverage", {})
        if not isinstance(coverage, dict) or coverage.get("safe") is not True:
            continue
        geometry_name = family.get("geometry")
        geometry_sha = family.get("geometrySha256")
        if not isinstance(geometry_name, str) or not isinstance(geometry_sha, str):
            raise ValueError("capable_geometry_contract_missing")
        geometry_path = root / geometry_name
        template = parse_sgb(geometry_path)
        if template["sha256"] != geometry_sha:
            raise ValueError(f"geometry_sha_mismatch:{geometry_name}")
        templates[geometry_sha] = template
        family_instances = 0
        for group_index, group in enumerate(family.get("runtimeGroups", [])):
            tile = group.get("tile")
            base = int(group.get("baseInstance", -1))
            count = int(group.get("instanceCount", 0))
            if not isinstance(tile, list) or len(tile) != 2 or base < 0 or count <= 0:
                raise ValueError("capable_group_contract_invalid")
            capable_groups += 1
            capable_instances += count
            family_instances += count
            exact_triangles += count * template["triangleCount"]
            by_tile[(int(tile[0]), int(tile[1]))].append({
                # Labels are diagnostic only; admission was already made from opaqueCoverage.safe.
                "diagnosticFamilyLabel": family.get("family", f"family_{family_index}"),
                "familyOrdinal": family_index,
                "runtimeGroupOrdinal": group_index,
                "templateGeometrySha256": geometry_sha,
                "transformBase": base,
                "instanceCount": count,
                "coverageCapability": coverage.get("classification", "UNKNOWN"),
                "materialReference": "SOURCE_RUNTIME_MATERIAL_BINDING",
                "deformationRelation": "CURRENT_VERTEX_DEFORMATION_REQUIRED",
                "shadowCapability": "SOURCE_CAST_SHADOWS_FALSE_EQUIVALENT_NONE",
            })
        if family_instances != int(family.get("selectedCount", -1)):
            raise ValueError(f"family_instance_total:{family_index}")

    fieldblocks = []
    for ordinal, (tile, groups) in enumerate(sorted(by_tile.items())):
        stable_input = json.dumps(
            {"tile": tile, "groups": groups}, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        stable_id = hashlib.sha256(stable_input).hexdigest()[:16]
        fieldblocks.append({
            "stableWorkUnitId": stable_id,
            "parentSpatialCell": [tile[0], tile[1]],
            "hierarchyNode": f"WORLD/CELL/{tile[0]}/{tile[1]}",
            "representation": CANDIDATE,
            "viewIndependent": True,
            "lightIndependent": True,
            "exactSourceTemplates": True,
            "exactSourceTransforms": True,
            "exactSourcePbrReferences": True,
            "currentCameraCoverageRequired": True,
            "currentLightResolveRequired": True,
            "currentDeformationRequired": True,
            "localSourceFallback": True,
            "typedRevisionSlots": TYPED_REVISIONS,
            "groups": groups,
        })

    return fieldblocks, {
        "fieldBlockCount": len(fieldblocks),
        "capableGroupCount": capable_groups,
        "capableInstanceCount": capable_instances,
        "exactSourceTriangleCount": exact_triangles,
        "sharedTemplates": list(templates.values()),
        "sharedTemplateBytes": sum(row["bytes"] for row in templates.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--aggregate-result", required=True)
    parser.add_argument("--grass-java", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--baseline-gpu-ms", type=float, default=131.34)
    parser.add_argument("--observed-fastest-source-ms", type=float, default=96.918544)
    parser.add_argument("--main-owner-ms", type=float, default=17.13)
    parser.add_argument("--correlated-shadow-delta-ms", type=float, default=16.64)
    parser.add_argument("--value-gate-percent", type=float, default=20.0)
    args = parser.parse_args()

    manifest_path = pathlib.Path(args.manifest)
    aggregate_path = pathlib.Path(args.aggregate_result)
    grass_java_path = pathlib.Path(args.grass_java)
    output_dir = pathlib.Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = load_json(manifest_path)
    aggregate = load_json(aggregate_path)
    java_source = grass_java_path.read_text(encoding="utf-8")
    no_shadow = source_proves_no_shadow(java_source)
    if not no_shadow:
        raise ValueError("eligible_grass_shadow_contract_not_proven")

    fieldblocks, inventory = build_fieldblocks(manifest, manifest_path.parent)
    expected_blocks = int(aggregate.get("fieldBlockCount", -1))
    expected_groups = int(aggregate.get("capableGroupCount", -1))
    expected_instances = int(aggregate.get("capableInstanceCount", -1))
    if (inventory["fieldBlockCount"], inventory["capableGroupCount"],
            inventory["capableInstanceCount"]) != (
                expected_blocks, expected_groups, expected_instances):
        raise ValueError("aggregate_inventory_mismatch")

    half = aggregate.get("halfPixelConservativeRaster", {})
    one_layer = half.get("aggregateLayers", {}).get("1", {})
    overlap_saved_percent = float(one_layer.get("savedPercent", 0.0))
    baseline = args.baseline_gpu_ms
    gate_ms = baseline * args.value_gate_percent / 100.0
    main_overlap_bound_ms = args.main_owner_ms * overlap_saved_percent / 100.0
    main_full_deletion_bound_ms = args.main_owner_ms

    # The shadow delta is retained only as falsification context.  The selected source domain is
    # explicitly created with castShadows(false), therefore it is not a disjoint eligible owner.
    credible_shadow_credit_ms = 0.0
    credible_bound_ms = main_overlap_bound_ms + credible_shadow_credit_ms
    impossible_main_only_bound_ms = main_full_deletion_bound_ms
    unsupported_edge_bound_ms = main_overlap_bound_ms + args.correlated_shadow_delta_ms
    overhead_margin_if_unsupported_edge_ms = unsupported_edge_bound_ms - gate_ms
    value_pass = credible_bound_ms >= gate_ms
    fastest_gate_ms = args.observed_fastest_source_ms * args.value_gate_percent / 100.0
    fails_at_fastest_source = main_full_deletion_bound_ms < fastest_gate_ms

    runtime = manifest.get("runtime", {})
    transform = runtime.get("transformTexture", {}) if isinstance(runtime, dict) else {}
    transform_path = manifest_path.parent / str(transform.get("path", ""))
    if not transform_path.is_file():
        raise ValueError("transform_payload_missing")
    bytes_per_transform = 3 * 4 * 4
    capable_transform_bytes = inventory["capableInstanceCount"] * bytes_per_transform

    # Compact binary-layout estimates; no allocation or native implementation is claimed.
    header_bytes = inventory["fieldBlockCount"] * 96
    group_bytes = inventory["capableGroupCount"] * 48
    revision_bytes = inventory["fieldBlockCount"] * len(TYPED_REVISIONS) * 8
    proposed_additional_persistent_bytes = header_bytes + group_bytes + revision_bytes
    expanded_microtriangle_bytes = inventory["exactSourceTriangleCount"] * 48
    native_raster = aggregate.get("nativeSampleRaster", {})
    pixels = int(native_raster.get("width", 0)) * int(native_raster.get("height", 0))

    result = {
        "schema": SCHEMA,
        "candidate": CANDIDATE,
        "missionMode": "PROBE",
        "performanceClaim": "NONE_OFFLINE_BOUND_ONLY",
        "inputs": {
            "manifestSha256": sha256(manifest_path),
            "aggregateResultSha256": sha256(aggregate_path),
            "grassJavaSha256": sha256(grass_java_path),
            "baselineGpuP50MsDeviceMeasured": baseline,
            "observedFastestRecentSourceGpuP50Ms": args.observed_fastest_source_ms,
            "allGrassMainOwnerDeltaMsDeviceMeasured": args.main_owner_ms,
            "eligibleSubsetMainOwnerTreatment":
                "OPTIMISTICALLY_CREDIT_ALL_GRASS_MAIN_TO_ELIGIBLE_SUBSET_FOR_FALSIFICATION",
            "correlatedShadowDeltaMsNotCredited": args.correlated_shadow_delta_ms,
        },
        "contract": {
            "canonicalIdentityOwner": "SolumCanonicalWorkUnitV1",
            "parallelRegistryCreated": False,
            "fieldRole": "EXACT_SHARED_TEMPLATE_MICRO_SURFACE_INPUT",
            "sensusRole": "WORLD_CELL_TO_FIELDBLOCK_HIERARCHY",
            "conductorRole": "REPRESENTATION_AND_UPDATE_RATE_ONLY",
            "tesseraRole": "WORLD_STABLE_TEMPLATE_REFS_PLUS_DYNAMIC_DELTA_PLUS_CURRENT_VIEW",
            "cardinalRole": "EXECUTE_EXACTLY_ONE_SOURCE_OR_FIELD_PATH",
            "scenexusRole": "CANONICAL_SPATIAL_AND_CAPABILITY_TRUTH",
            "materionFormaRole": "EXACT_MATERIAL_AND_REPRESENTATION_CAPABILITY_PREPARATION",
            "typedRevisions": TYPED_REVISIONS,
            "cloudContract": "SEPARATE_CLOUD_DENSITY_WORLD_PLUS_LIGHTING_STATE_PLUS_CURRENT_VIEW;_UNCHANGED",
            "sourceFallback": "LOCAL_EXACT_SOURCE",
            "finalRgbReuse": False,
            "triangleSimplification": False,
        },
        "inventory": inventory,
        "quality": {
            "geometryErrorPixels": 0.0,
            "coverageErrorPixels": 0.0,
            "errorStatus": "EXACT_TEMPLATE_AND_TRANSFORM_REFERENCE_NO_SIMPLIFICATION",
            "silhouette": "EXACT_ONLY_IF_CURRENT_RASTER_AND_DEFORMATION_MATCH_SOURCE",
            "material": "EXACT_SOURCE_PBR_REFERENCES_CURRENT_LIGHT_REQUIRED",
            "shadow": "EXACT_NONE_FOR_SELECTED_SOURCE_DOMAIN_CAST_SHADOWS_FALSE",
            "unsupportedCases": "LOCAL_SOURCE_FALLBACK",
            "deviceVisualVerdict": "NOT_RUN_BELOW_VALUE_GATE",
        },
        "ownerProof": {
            "eligibleSourceCastShadows": False,
            "sourceProof": "SolumPremiumGrassRenderer variety path passes castShadows=false",
            "correlatedShadowDeltaDisjointForEligibleSubset": False,
            "halfPixelFragmentEvaluations": int(half.get("fragmentEvaluations", 0)),
            "halfPixelUniqueCoveredSamples": int(half.get("uniqueCoveredSamples", 0)),
            "halfPixelOverlapRatio": float(half.get("overlapRatio", 0.0)),
            "oneLayerOverlapRemovalPercent": overlap_saved_percent,
        },
        "value": {
            "gatePercent": args.value_gate_percent,
            "gateMs": gate_ms,
            "optimisticEligibleMainOverlapBoundMs": main_overlap_bound_ms,
            "credibleShadowCreditMs": credible_shadow_credit_ms,
            "optimisticCredibleWholeGpuBoundMs": credible_bound_ms,
            "optimisticCredibleWholeGpuBoundPercent": credible_bound_ms * 100.0 / baseline,
            "gapToGateMs": gate_ms - credible_bound_ms,
            "impossibleFullMainDeletionBoundMs": impossible_main_only_bound_ms,
            "impossibleFullMainDeletionPercent": impossible_main_only_bound_ms * 100.0 / baseline,
            "gapToGateEvenIfFullMainDeletedMs": gate_ms - impossible_main_only_bound_ms,
            "unsupportedCorrelatedShadowEdgeBoundMs": unsupported_edge_bound_ms,
            "unsupportedCorrelatedShadowEdgePercent": unsupported_edge_bound_ms * 100.0 / baseline,
            "unsupportedEdgeNativeOverheadMarginMs": overhead_margin_if_unsupported_edge_ms,
            "valueGatePass": value_pass,
            "fastestRecentSourceGateMs": fastest_gate_ms,
            "impossibleFullMainDeletionPercentAtFastestRecentSource":
                impossible_main_only_bound_ms * 100.0 / args.observed_fastest_source_ms,
            "optimisticOverlapPercentAtFastestRecentSource":
                credible_bound_ms * 100.0 / args.observed_fastest_source_ms,
            "failsEvenAtFastestRecentSource": fails_at_fastest_source,
        },
        "memory": {
            "sharedTemplateBytesExisting": inventory["sharedTemplateBytes"],
            "capableTransformBytesExistingReferenced": capable_transform_bytes,
            "fullTransformPayloadBytesExisting": transform_path.stat().st_size,
            "sourceBuffersDuplicated": False,
            "proposedFieldBlockHeaderBytesEstimate": header_bytes,
            "proposedGroupRangeBytesEstimate": group_bytes,
            "proposedTypedRevisionBytesEstimate": revision_bytes,
            "proposedAdditionalPersistentBytesEstimate": proposed_additional_persistent_bytes,
            "rejectedExpandedMicrotriangleBytesEstimate": expanded_microtriangle_bytes,
            "currentViewScratchLowerBoundDepthPlusIdBytes": pixels * 8,
            "currentViewScratchDepthIdBarycentricBytes": pixels * 12,
            "scratchExternalBandwidth": "UNKNOWN_UNTIL_TILE_LOCAL_NATIVE_PROOF",
        },
        "decision": {
            "status": "REJECTED" if not value_pass else "PROVEN_OFFLINE_VALUE",
            "reasonCode": "DISJOINT_ELIGIBLE_OWNER_BELOW_20_PERCENT_GATE"
                if not value_pass else "OFFLINE_VALUE_GATE_MET",
            "filamentPatchAuthorized": value_pass,
            "physicalBracketAuthorized": value_pass,
            "tesseraRuntimeImplementationAuthorized": value_pass,
            "exactBlocker": (
                "The capability-safe domain has no shadow-raster owner and its entire measured "
                "Main owner is only 13.04% of the whole GPU frame. The conservative overlap "
                "saving is 8.34%; UNKNOWN visibility/resolve cost is zero-credited. A wider "
                "capability-certified domain and a disjoint pass attribution are required."
            ),
            "reopenIf": (
                "At least 26.268 ms of disjoint, capability-certified Main/Structure/Shadow work "
                "is bound to the same FieldBlock population, or another world-surface class "
                "extends this exact contract while preserving current PBR/deformation/shadow."
            ),
        },
    }

    fieldblock_manifest = {
        "schema": "solum.fieldblock.shared_template_micro_surface/v2-probe",
        "candidate": CANDIDATE,
        "productionAsset": False,
        "viewIndependent": True,
        "lightIndependent": True,
        "selectionOwner": "MANIFEST_OPAQUE_COVERAGE_CAPABILITY",
        "assetNamesInfluenceDecision": False,
        "sourcePayloadsReferencedNotDuplicated": True,
        "records": fieldblocks,
    }
    (output_dir / "fieldblock_manifest.json").write_text(
        json.dumps(fieldblock_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (output_dir / "result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    lines = [
        "SOLUM SHARED-TEMPLATE MICRO-SURFACE FIELDBLOCK V2 — OFFLINE VALUE GATE",
        f"IDEA={CANDIDATE}",
        f"RESULT={result['decision']['status']}",
        f"WHY_FAILED={result['decision']['reasonCode']}",
        f"REOPEN_IF={result['decision']['reopenIf']}",
        f"FIELDBLOCKS={inventory['fieldBlockCount']}",
        f"CAPABLE_GROUPS={inventory['capableGroupCount']}",
        f"CAPABLE_INSTANCES={inventory['capableInstanceCount']}",
        f"EXACT_SOURCE_TRIANGLES={inventory['exactSourceTriangleCount']}",
        "PROJECTED_ERROR_PIXELS=0.0_EXACT_REFERENCE",
        "SOURCE_CAST_SHADOWS_FOR_ELIGIBLE_DOMAIN=NO",
        f"BASELINE_GPU_P50_MS={baseline:.6f}",
        f"VALUE_GATE_MS={gate_ms:.6f}",
        f"CREDIBLE_MAIN_OVERLAP_BOUND_MS={main_overlap_bound_ms:.6f}",
        f"CREDIBLE_WHOLE_GPU_BOUND_PERCENT={credible_bound_ms * 100.0 / baseline:.6f}",
        f"IMPOSSIBLE_FULL_MAIN_DELETION_PERCENT={impossible_main_only_bound_ms * 100.0 / baseline:.6f}",
        f"GAP_TO_GATE_EVEN_IF_FULL_MAIN_DELETED_MS={gate_ms - impossible_main_only_bound_ms:.6f}",
        f"FASTEST_RECENT_SOURCE_GPU_P50_MS={args.observed_fastest_source_ms:.6f}",
        f"FASTEST_RECENT_SOURCE_GATE_MS={fastest_gate_ms:.6f}",
        f"IMPOSSIBLE_FULL_MAIN_PERCENT_AT_FASTEST_SOURCE={main_full_deletion_bound_ms * 100.0 / args.observed_fastest_source_ms:.6f}",
        f"FAILS_EVEN_AT_FASTEST_RECENT_SOURCE={'YES' if fails_at_fastest_source else 'NO'}",
        f"UNSUPPORTED_SHADOW_EDGE_PERCENT={unsupported_edge_bound_ms * 100.0 / baseline:.6f}",
        f"UNSUPPORTED_EDGE_OVERHEAD_MARGIN_MS={overhead_margin_if_unsupported_edge_ms:.6f}",
        f"ADDITIONAL_PERSISTENT_BYTES_ESTIMATE={proposed_additional_persistent_bytes}",
        f"REJECTED_EXPANDED_MICROTRIANGLE_BYTES_ESTIMATE={expanded_microtriangle_bytes}",
        "FILAMENT_PATCH_AUTHORIZED=NO" if not value_pass else "FILAMENT_PATCH_AUTHORIZED=YES",
        "PHYSICAL_BRACKET_AUTHORIZED=NO" if not value_pass else "PHYSICAL_BRACKET_AUTHORIZED=YES",
        "PERFORMANCE_CLAIM=NONE_OFFLINE_BOUND_ONLY",
        f"EXACT_BLOCKER={result['decision']['exactBlocker']}",
    ]
    (output_dir / "result.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
