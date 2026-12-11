#!/usr/bin/env python3
"""Bounded host contract for the Universal FIELD / Sensus / Tessera ladder."""

from pathlib import Path
import hashlib
import json
import re
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "apps/engine/src/main/java/com/solum/engine/render/vegetation/SolumPremiumGrassRenderer.java"
PACK = ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/SolumPerformanceProbePackV1.java"
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
POLICY = ROOT / "apps/engine/src/main/java/com/solum/engine/render/field/SolumFieldRepresentationPolicyV1.java"
MATERIAL_DIR = ROOT / "apps/engine/src/main/materials"
ASSET_DIR = ROOT / "apps/engine/src/main/assets/private_premium/grass"
PROJECT_STAGE = ROOT / "apps/engine/src/main/assets/private_premium/meadow/meadow_quinn_stage.glb"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    renderer = RENDERER.read_text(encoding="utf-8")
    pack = PACK.read_text(encoding="utf-8")
    activity = ACTIVITY.read_text(encoding="utf-8")
    policy = POLICY.read_text(encoding="utf-8")
    manifest = json.loads((ASSET_DIR / "grass_manifest.json").read_text(encoding="utf-8"))
    outputs = manifest["outputs"]

    stage_bytes = PROJECT_STAGE.read_bytes()
    magic, version, declared = struct.unpack_from("<III", stage_bytes, 0)
    require(magic == 0x46546C67 and version == 2 and declared == len(stage_bytes),
            "FIELD_PROJECT_STAGE_GLB_INVALID")
    json_length, json_type = struct.unpack_from("<II", stage_bytes, 12)
    require(json_type == 0x4E4F534A, "FIELD_PROJECT_STAGE_JSON_CHUNK_INVALID")
    stage = json.loads(stage_bytes[20:20 + json_length].rstrip(b" \0\r\n\t"))
    skinned_nodes = []
    for index, node in enumerate(stage.get("nodes", [])):
        if "mesh" not in node:
            continue
        mesh = stage["meshes"][node["mesh"]]
        joint_weighted = any(
            "JOINTS_0" in primitive.get("attributes", {})
            or "WEIGHTS_0" in primitive.get("attributes", {})
            for primitive in mesh.get("primitives", []))
        if "skin" in node or joint_weighted:
            skinned_nodes.append(node.get("name", f"node_{index}"))
    require(len(skinned_nodes) >= 3,
            "FIELD_UNIVERSAL_SKINNED_FALLBACK_FIXTURE_MISSING")

    expected_plan = [
        "SOURCE_A0", "FIELD", "FIELD_OCCLUSION_SENSUS",
        "FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA", "SOURCE_A1",
    ]
    plan_region = pack[pack.index("private static final Stage[] PLAN") : pack.index("private static final class Capture")]
    actual_plan = re.findall(r'new Stage\("([^"]+)"', plan_region)
    require(actual_plan == expected_plan, f"FIELD_PLAN_MISMATCH:{actual_plan}")
    require("MAX_SOURCE_DRIFT_PERCENT = 10.0" in pack,
            "FIELD_STACK_DRIFT_GATE_MISSING")
    require("FIELD_REPRESENTATION_SCREEN_HISTORY=NONE" in activity,
            "AETHER_SCREEN_HISTORY_CONTRACT_MISSING")
    require("CURRENT_CAMERA_RASTER=YES" in pack,
            "AETHER_CURRENT_VIEW_CONTRACT_MISSING")

    require("applyUnifiedFieldMode(unifiedMode" in activity,
            "UNIFIED_FIELD_STAGE_OWNER_NOT_APPLIED")
    require('unified.optString("actualMode"' in activity,
            "UNIFIED_FIELD_REQUEST_ACTUAL_GATE_MISSING")
    require("setOnLongClickListener" in activity and "toggleAetherValueProofPreview" in activity,
            "AETHER_MANUAL_MOTION_PREVIEW_MISSING")
    require("SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS_TESSERA" in activity
            and "SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS" in activity,
            "UNIFIED_FIELD_MODE_LADDER_MISSING")
    require("forceAetherValueProofSourceOwners(\"manual_preview\")" in activity
            and "forceAetherValueProofSourceOwners(\"automatic_stage\")" in activity,
            "AETHER_INTERNAL_SOURCE_TRANSACTION_MISSING")
    require("BLOCKED_SOURCE_BASELINE_NOT_ACTIVE" not in activity
            and "BLOCKED_TRUE_SOURCE_REQUIRES_CLOUD_AND_SHADOW_ACTIVE" not in activity
            and "BLOCKED_TIME_TRANSITION_ACTIVE" not in activity,
            "AETHER_STILL_REQUIRES_USER_PRECONDITION")
    require(all(stage in activity for stage in expected_plan),
            "FIELD_COMPACT_EXPORT_STAGES_MISSING")

    require("WORLD_SPACE_Z_BUFFERED_TEXTURED_MICRO_SURFACE_FIELD_V1" in renderer,
            "AETHER_WORLD_SPACE_REPRESENTATION_MISSING")
    require('json.put("currentView", true)' in renderer,
            "AETHER_CURRENT_VIEW_READBACK_MISSING")
    require('json.put("screenHistoryUsed", false)' in renderer,
            "AETHER_SCREEN_HISTORY_READBACK_MISSING")
    require('json.put("uploadPerFrameBytes", 0L)' in renderer,
            "AETHER_PER_FRAME_UPLOAD_NOT_BOUNDED")
    require("sharedSourceInstanceBuffers" in renderer and "sharedSourceTextures" in renderer,
            "AETHER_RESIDENCY_SHARING_READBACK_MISSING")
    require("AETHER_GRASS_TRIANGLES_PER_INSTANCE = 8" in renderer,
            "AETHER_GRASS_BUDGET_CHANGED")
    require("AETHER_FLOWER_TRIANGLES_PER_INSTANCE = 10" in renderer,
            "AETHER_FLOWER_BUDGET_CHANGED")
    require("aetherPrimitiveCount == expectedAetherPrimitives" in renderer,
            "AETHER_PRIMITIVE_BALANCE_GATE_MISSING")
    require('json.put("fieldExpectedPopulation"' in renderer
            and "EXPECTED_INSTANCES + EXPECTED_FLOWER_INSTANCES" in renderer
            and 'json.put("fieldExpectedPrimitives", 224_776L)' in renderer
            and 'json.put("fieldActualPrimitives", aetherPrimitiveCount)' in renderer,
            "FIELD_FIXED_GEOMETRY_READBACK_MISSING")
    require("fieldGeometryFingerprint" in renderer
            and "fieldMembershipFingerprint" in renderer
            and "fieldParity" in pack,
            "FIELD_STACK_HASH_PARITY_GATE_MISSING")
    require("SOURCE_FALLBACK_AETHER_NOT_PREPARED" in renderer
            and "SOURCE_FALLBACK_LAYER_APPLY_FAILED" in renderer,
            "AETHER_FAIL_CLOSED_SOURCE_MISSING")
    require("AETHER_APPEARANCE_SCALE = 1.0" in renderer,
            "FIELD_AUTHORED_ALBEDO_IDENTITY_SCALE_MISSING")
    require("FIELD_MAX_COVERAGE_SCALE = 1.18" in renderer
            and "sourceTriangleArea" in renderer,
            "FIELD_BOUNDED_COVERAGE_COMPENSATION_MISSING")
    require("receiveShadows(true)" in renderer,
            "FIELD_SHADOW_RESPONSE_MISSING")
    require("setMaterialInstanceAt" in renderer
            and "fieldAppearanceBindings" in renderer,
            "FIELD_APPEARANCE_ONLY_SWITCH_MISSING")
    require('json.put("fieldPerFramePayloadUploadBytes", 0L)' in renderer
            and 'json.put("fieldFinalColorCache", false)' in renderer
            and 'json.put("fieldGeometryMutableByAppearanceSwitch", false)' in renderer,
            "FIELD_COMPACT_CACHE_OR_GEOMETRY_CONTRACT_MISSING")
    require("sensusRequested" in pack and "tesseraRequested" in pack
            and "SolumUnifiedFieldRuntimeV1" in activity
            and "sensusEffective" in activity
            and "tesseraEffective" in activity,
            "FIELD_STACK_REQUESTED_ACTUAL_EFFECTIVE_TRUTH_MISSING")
    require("duplicateRepresentationExecutions" in activity
            and "ONE_NATIVE_CARDINAL_RESIDENT_UNIVERSE" in activity
            and "setCardinalStructureReuseEnabled(false)" in activity,
            "FIELD_STACK_SINGLE_EXECUTOR_GUARD_MISSING")
    require("CARDINAL_STRUCTURE_HISTORY_NOT_ACTIVE" in activity
            and "tesseraFinalScreenHistoryUsed\", false" in activity
            and "MODE_CARDINAL_FULL_V1" in activity,
            "FIELD_STACK_TESSERA_CURRENT_REUSE_TRUTH_MISSING")
    require("SolumFieldRepresentationPolicyV1" in renderer
            and "fieldAssetEligibilityJson" in activity
            and "05_FIELD_OWNER_VIEW.txt" in activity,
            "FIELD_GENERIC_OWNER_VIEW_MISSING")
    require("CURRENT_SKIN_OR_DEFORMATION_UNSUPPORTED" in policy
            and "CURRENT_MORPH_DEFORMATION_UNSUPPORTED" in policy
            and "assetNamesInfluenceDecision" in policy,
            "FIELD_GENERIC_FAIL_CLOSED_POLICY_MISSING")
    for forbidden in ("if grass", "if flower", "if deer", "if car", "if mannequin"):
        require(forbidden not in policy.lower(),
                f"FIELD_ASSET_SPECIFIC_POLICY_BRANCH:{forbidden}")

    for name, max_samples in (
        ("solum_aether_opaque_visual_field_v1", 1),
        ("solum_aether_masked_visual_field_v1", 2),
        ("solum_field_foliage_compact_opaque_v1", 1),
        ("solum_field_foliage_compact_masked_v1", 2),
    ):
        source_path = MATERIAL_DIR / f"{name}.mat"
        binary_path = ASSET_DIR / f"{name}.filamat"
        material = source_path.read_text(encoding="utf-8")
        require(material.count("texture(") <= max_samples,
                f"{name}:TEXTURE_SAMPLE_BUDGET_EXCEEDED")
        require("screen" not in material.lower() or "screen history" in material.lower(),
                f"{name}:UNEXPECTED_SCREEN_SPACE_DEPENDENCY")
        require("shadingModel : lit" in material,
                f"{name}:CURRENT_LIGHTING_NOT_ENABLED")
        require("ambientOcclusion" in material and "roughness" in material,
                f"{name}:SOURCE_SURFACE_RESPONSE_NOT_PRESERVED")
        if "compact" in name:
            require("customSurfaceShading : true" in material
                    and "lightData.visibility" in material
                    and "lightData.attenuation" in material,
                    f"{name}:CURRENT_LIGHT_VISIBILITY_RESOLVE_MISSING")
            require("profileReflectance" in material
                    and "profileNormalVariance" in material
                    and "profileThickness" in material
                    and "profileSubsurfacePower" in material
                    and "compactSpecular" in material,
                    f"{name}:FOLIAGE_PROFILE_INCOMPLETE")
            require("screen history" not in material.lower(),
                    f"{name}:FINAL_COLOR_HISTORY_FORBIDDEN")
        binary = binary_path.read_bytes()
        record = outputs[f"{name}.filamat"]
        require(len(binary) == record["size"], f"{name}:SIZE_MISMATCH")
        require(hashlib.sha256(binary).hexdigest() == record["sha256"],
                f"{name}:SHA256_MISMATCH")

    print("UNIVERSAL_FIELD_SENSUS_TESSERA_V1_CONTRACT=PASS")
    print("PLAN=" + ">".join(expected_plan))
    print("FIELD_EXPECTED_POPULATION=26719")
    print("FIELD_EXPECTED_PRIMITIVES=224776")
    print("GENERIC_SKINNED_SOURCE_FALLBACK_COUNT=" + str(len(skinned_nodes)))
    print("FILAMENT_BUILD_REQUIRED=NO")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"UNIVERSAL_FIELD_SENSUS_TESSERA_V1_CONTRACT=FAIL:{error}", file=sys.stderr)
        raise
