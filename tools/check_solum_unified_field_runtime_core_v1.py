#!/usr/bin/env python3
"""Bounded host contract for SOLUM Unified Field Runtime Core V1."""

from pathlib import Path
import json
import re
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
WORK_UNIT = JAVA / "render/field/SolumCanonicalWorkUnitV1.java"
POLICY = JAVA / "render/field/SolumFieldRepresentationPolicyV1.java"
RUNTIME = JAVA / "render/field/SolumUnifiedFieldRuntimeV1.java"
OCCLUSION = JAVA / "render/field/SolumTerrainOcclusionDepthV1.java"
HEIGHTFIELD = JAVA / "environment/p63/SolumLandscapeHeightfield.java"
VIEWER = JAVA / "render/SolumFilamentFrameViewer.java"
ACTIVITY = JAVA / "FilamentGlbPreviewActivity.java"
SCENARIO = JAVA / "runtime/testing/SolumTestScenarioV1.java"
RUNNER = JAVA / "runtime/testing/SolumTestScenarioRunnerV1.java"
PACK = JAVA / "environment/p63/SolumPerformanceProbePackV1.java"
STAGE = ROOT / "apps/engine/src/main/assets/private_premium/meadow/meadow_quinn_stage.glb"
SHT1 = ROOT / "apps/engine/src/main/assets/private_premium/meadow/meadow_heightfield.sht"
SHT1_SHA256 = "c0bc4e6319f0722378913e5cc683d0ba12dae347441051d9794f9db837d3e574"


def require(value: bool, reason: str) -> None:
    if not value:
        raise AssertionError(reason)


def load_glb() -> dict:
    data = STAGE.read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    require(magic == 0x46546C67 and version == 2 and length == len(data),
            "PROJECT_STAGE_GLB_INVALID")
    json_length, json_type = struct.unpack_from("<II", data, 12)
    require(json_type == 0x4E4F534A, "PROJECT_STAGE_JSON_CHUNK_INVALID")
    return json.loads(data[20:20 + json_length].rstrip(b" \0\r\n\t"))


def capability_fixture(root: dict) -> tuple[int, int, int, int]:
    field = source = static = skinned = 0
    labels: dict[str, tuple[int, int]] = {}
    materials = root.get("materials", [])
    for node in root.get("nodes", []):
        if "mesh" not in node:
            continue
        mesh = root["meshes"][node["mesh"]]
        node_field = node_source = 0
        for primitive in mesh.get("primitives", []):
            attributes = primitive.get("attributes", {})
            material_index = primitive.get("material", -1)
            material = (materials[material_index]
                        if 0 <= material_index < len(materials) else {})
            coverage = material.get("alphaMode", "OPAQUE")
            morph = bool(primitive.get("targets"))
            eligible = (primitive.get("mode", 4) == 4
                        and all(key in attributes
                                for key in ("POSITION", "NORMAL", "TEXCOORD_0"))
                        and coverage in ("OPAQUE", "MASK") and not morph)
            if eligible:
                field += 1
                node_field += 1
            else:
                source += 1
                node_source += 1
        jointed = ("skin" in node or any(
            key in primitive.get("attributes", {})
            for primitive in mesh.get("primitives", [])
            for key in ("JOINTS_0", "WEIGHTS_0", "JOINTS_1", "WEIGHTS_1")))
        if node_field:
            if jointed:
                skinned += 1
            else:
                static += 1
        labels[node.get("name", "")] = (node_field, node_source)
    require(labels.get("SOLUM_QUINN_SKINNED", (0, 0))[0] > 0,
            "GENERIC_MANNEQUIN_FIELD_FIXTURE_MISSING")
    require(labels.get("SOLUM_DEER_SKINNED", (0, 0))[0] > 0,
            "GENERIC_DEER_FIELD_FIXTURE_MISSING")
    car = labels.get("SOLUM_SPORTSCAR_SKINNED", (0, 0))
    require(car[0] > 0 and car[1] > 0,
            "GENERIC_CAR_PRIMITIVE_PARTITION_FIXTURE_MISSING")
    return field, source, static, skinned


def main() -> int:
    work_unit = WORK_UNIT.read_text(encoding="utf-8")
    policy = POLICY.read_text(encoding="utf-8")
    runtime = RUNTIME.read_text(encoding="utf-8")
    occlusion = OCCLUSION.read_text(encoding="utf-8")
    heightfield = HEIGHTFIELD.read_text(encoding="utf-8")
    viewer = VIEWER.read_text(encoding="utf-8")
    activity = ACTIVITY.read_text(encoding="utf-8")
    scenario = SCENARIO.read_text(encoding="utf-8")
    runner = RUNNER.read_text(encoding="utf-8")
    pack = PACK.read_text(encoding="utf-8")

    require("stableId" in work_unit and "SOURCE, FIELD, NONE" in work_unit,
            "CANONICAL_WORK_UNIT_IDENTITY_OR_XOR_MISSING")
    require(all(value in work_unit for value in
                ("worldBounds", "transformRevision", "poseRevision",
                 "materialRevision", "resourceRevision")),
            "CANONICAL_WORK_UNIT_VALIDITY_DOMAINS_MISSING")

    require('row.put("renderableOrdinal"' in policy,
            "CAPABILITY_RENDERABLE_ORDINAL_MISSING")
    require("assetNamesInfluenceDecision" in policy
            and "exactSharedInstanceConverter" in policy,
            "GENERIC_CAPABILITY_POLICY_MISSING")
    require("renderablesByName" not in runtime and "asset.getName" not in runtime,
            "RUNTIME_ENTITY_JOIN_STILL_NAME_BASED")
    require("CAPABILITY_POSITIONAL_JOIN_MISSING" in runtime
            and "renderableOrdinal++" in runtime,
            "POSITIONAL_JOIN_FAIL_CLOSED_MISSING")
    for forbidden in ("if car", "if deer", "if mannequin", "if quinn",
                      "if grass", "if flower"):
        require(forbidden not in (policy + runtime).lower(),
                "ASSET_NAME_PRODUCTION_BRANCH_" + forbidden.replace(" ", "_"))

    require("publishResidents" in runtime and "publishDecisions" in runtime,
            "COMMON_CARDINAL_EXECUTION_MISSING")
    require("MODE_BASELINE_SOURCE" in runtime and "MODE_CARDINAL_NATIVE" in runtime,
            "ATOMIC_SOURCE_CARDINAL_BOUNDARY_MISSING")
    restore_region = runtime[runtime.index("private void restoreSourceVisibility()"):
                             runtime.index("private void exposeValidatedRepresentations()")]
    require("unit.domain != SolumCanonicalWorkUnitV1.Domain.VEGETATION" in restore_region
            and "setRenderableVisible(unit.sourceEntity, true)" in restore_region
            and "setRenderableVisible(unit.fieldEntity, false)" in restore_region,
            "VEGETATION_SOURCE_RESTORE_MISSING")
    expose_region = runtime[runtime.index("private void exposeValidatedRepresentations()"):
                            runtime.index("private void setRenderableVisible")]
    require("for (int entity : fieldRenderables) setRenderableVisible(entity, false)"
            in expose_region
            and "for (int entity : fallbackRenderables) setRenderableVisible(entity, false)"
            in expose_region,
            "UNMANAGED_CANDIDATE_FAIL_CLOSED_MISSING")
    require("duplicateRepresentationExecutions" in runtime
            and "cardinalDecisionExecutionParity" in runtime,
            "DECISION_EXECUTION_PARITY_MISSING")
    require("PROVEN_OUTSIDE_CURRENT_FRUSTUM" in runtime
            and "UNCERTAIN_FAIL_CLOSED_RENDER" in runtime,
            "SENSUS_NECESSITY_SAFETY_MISSING")
    require("PROVEN_OCCLUDED_INSIDE_FRUSTUM_CERTIFIED_SHT1" in runtime
            and "unit.domain == SolumCanonicalWorkUnitV1.Domain.VEGETATION" in runtime
            and "terrainOcclusion.classify" in runtime,
            "SENSUS_REAL_OCCLUSION_OWNER_MISSING")
    require("CURRENT_CAMERA_CONSERVATIVE_CPU_DEPTH_EXACT_OPAQUE_SHT1" in runtime
            and "occludedInsideFrustum" in runtime
            and "occludedInsideFrustumTotal" in runtime
            and "occludedCommands" in runtime
            and "occludedPrimitives" in runtime
            and "occlusionCpuNanosLast" in runtime
            and "occlusionCpuNanosTotal" in runtime,
            "SENSUS_OCCLUSION_EXECUTION_OR_COST_TRUTH_MISSING")
    require("DEPTH_WIDTH = 96" in occlusion and "DEPTH_HEIGHT = 192" in occlusion
            and "TARGET_DEPTH_MARGIN_METERS" in occlusion,
            "SENSUS_OCCLUSION_BOUND_OR_MARGIN_MISSING")
    require("every cell" in occlusion
            and "!Float.isFinite(farDepth)" in occlusion
            and "nearestW <= farDepth + TARGET_DEPTH_MARGIN_METERS" in occlusion
            and "UNCERTAIN_RENDER" in occlusion,
            "SENSUS_OCCLUSION_CONSERVATIVE_CELL_PROOF_MISSING")
    require("cz >= -cw && cz <= cw" in occlusion
            and "cw > MIN_POSITIVE_W" in occlusion,
            "SENSUS_OCCLUDER_CLIP_SAFETY_MISSING")
    prepare_region = occlusion[occlusion.index("public boolean prepare"):
                               occlusion.index("public Result classify")]
    classify_region = occlusion[occlusion.index("public Result classify"):
                                occlusion.index("private void rasterizeCertifiedTriangle")]
    require("new " not in prepare_region and "new " not in classify_region
            and "double..." not in occlusion,
            "SENSUS_OCCLUSION_PER_FRAME_ALLOCATION_FOUND")
    require("rendererXAtGridY" in heightfield and "rendererZAtGridX" in heightfield
            and "heightAtGrid" in heightfield,
            "SHT1_EXACT_RENDERER_VERTEX_ACCESS_MISSING")
    import hashlib
    sht1 = SHT1.read_bytes()
    require(hashlib.sha256(sht1).hexdigest() == SHT1_SHA256,
            "SHT1_AUTHORITY_SHA_MISMATCH")
    magic, version, header_size, width, height, count = struct.unpack_from(
        "<4sIIIII", sht1, 0)
    require(magic == b"SHT1" and version == 1 and header_size == 48
            and width == 76 and height == 76 and count == width * height
            and len(sht1) == header_size + count * 2,
            "SHT1_AUTHORITY_LAYOUT_MISMATCH")
    require("tesseraReasonHistogram" in runtime
            and "MODE_CARDINAL_FULL_V1" in runtime
            and "tesseraWorldStableReuse" in runtime
            and '"tesseraMainColorActual", false' in runtime
            and "BLOCKED_FORWARD_SURFACE_RESOLVE_NOT_EXPOSED" in runtime
            and "tesseraFinalScreenHistoryUsed\", false" in activity,
            "TESSERA_ACTUAL_EFFECTIVE_TRUTH_MISSING")

    load_glb_region = viewer[viewer.index("public void loadModelGlb("):
                      viewer.index("public void loadModelGltf(")]
    load_gltf_region = viewer[viewer.index("public void loadModelGltf("):
                       viewer.index("public boolean beginUnifiedFieldInstanceLoad(")]
    candidate = viewer[viewer.index("public boolean beginUnifiedFieldInstanceLoad("):
                       viewer.index("public boolean areUnifiedFieldInstancesReady(")]
    release = viewer[viewer.index("public void releaseUnifiedFieldInstances("):
                     viewer.index("public void transformToUnitCube(")]
    require("createInstance(" not in load_glb_region
            and "createInstance(" not in load_gltf_region,
            "SOURCE_CLEAN_EAGER_SHARED_INSTANCE_SURVIVED")
    require(candidate.count("createInstance(candidateAsset)") == 1
            and "unifiedFieldFallbackInstance" in candidate,
            "LAZY_SHARED_INSTANCE_CREATION_MISSING")
    require("destroyAsset(unifiedFieldAsset)" in release,
            "SEPARATE_CANDIDATE_ASSET_RELEASE_MISSING")

    for label in ("SOURCE", "FIELD", "FIELD + SENSUS",
                  "FIELD + SENSUS + TESSERA", "START DIAGNOSTIC",
                  "STOP", "RESTORE SOURCE", "EXPORT LATEST"):
        require(f'button("{label}"' in activity,
                "TEST_UI_CONTROL_MISSING_" + label.replace(" ", "_"))
    require('tabButton("TEST", WorkspaceTab.TEST)' in activity,
            "TOP_LEVEL_TEST_TAB_MISSING")

    for phase in ("STATIC", "WALK", "RUN", "CAMERA_SLOW_ROTATE",
                  "CAMERA_FAST_ROTATE", "CAMERA_CUT", "SETTLE"):
        require(phase in scenario, "TEST_SCENARIO_PHASE_MISSING_" + phase)
    for prepared in ("QUICK_STACK", "MOTION_STRESS", "TESSERA_VALIDITY",
                     "SENSUS_ADMISSION", "VISUAL_DAY_NIGHT"):
        require(prepared in scenario, "PREPARED_SCENARIO_MISSING_" + prepared)
    require("phaseProgress" in runner and "QUICK_STACK" in activity
            and "diagnostic_capture_complete" in activity,
            "MATCHED_MOTION_SCENARIO_NOT_USED_BY_DIAGNOSTIC")
    require("+ 45.0f * state.phaseProgress" in activity
            and "+ 180.0f * state.phaseProgress" in activity,
            "CAMERA_ROUTE_FRAME_RATE_DEPENDENT")

    expected_plan = ["SOURCE_A0", "FIELD", "FIELD_OCCLUSION_SENSUS",
                     "FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA", "SOURCE_A1"]
    plan_region = pack[pack.index("private static final Stage[] PLAN"):
                       pack.index("private static final class Capture")]
    actual_plan = re.findall(r'new Stage\("([^"]+)"', plan_region)
    require(actual_plan == expected_plan, "DIAGNOSTIC_PLAN_MISMATCH")
    require("MEASUREMENT_NANOS = 42_000_000_000L" in pack,
            "MATCHED_EXACT_SAMPLE_WINDOW_MISSING")
    require("INSUFFICIENT_EVIDENCE_FIELD_EXECUTION_BRIDGE_ABSENT" not in pack
            and "INSUFFICIENT_EVIDENCE_WORLD_VALID_FIELD_ADAPTER_ABSENT" not in pack,
            "STALE_FAIL_CLOSED_VERDICT_REMAINS")
    require("SENSUS_REAL_INCREMENTAL_EARLY_REMOVAL" in pack
            and "SENSUS_DUPLICATES_BASE_FRUSTUM" in pack
            and "TESSERA_ACTUAL_EFFECTIVE_REUSE" in pack,
            "DEVICE_DERIVED_SUBSYSTEM_VERDICTS_MISSING")

    field, source, static, skinned = capability_fixture(load_glb())
    require(field > 0 and source > 0 and static > 0 and skinned >= 2,
            "CURRENT_SCENE_CAPABILITY_COVERAGE_INSUFFICIENT")

    print("UNIFIED_FIELD_RUNTIME_CORE_V1_CONTRACT=PASS")
    print(f"CURRENT_SCENE_FIELD_PRIMITIVES={field}")
    print(f"CURRENT_SCENE_LOCAL_SOURCE_PRIMITIVES={source}")
    print(f"CURRENT_SCENE_STATIC_FIELD_NODES={static}")
    print(f"CURRENT_SCENE_SKINNED_FIELD_NODES={skinned}")
    print("MANNEQUIN_DEER_GENERIC_PATH=PASS")
    print("CAR_PRIMITIVE_LOCAL_FALLBACK=PASS")
    print("SENSUS_OCCLUSION_SHT1_AUTHORITY=PASS")
    print(f"SENSUS_OCCLUSION_TERRAIN_TRIANGLES={(width - 1) * (height - 1) * 2}")
    print("SENSUS_OCCLUSION_UNCERTAIN_RENDER=PASS")
    print("FILAMENT_BUILD_REQUIRED=NO")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("UNIFIED_FIELD_RUNTIME_CORE_V1_CONTRACT=FAIL:" + str(error),
              file=sys.stderr)
        raise
