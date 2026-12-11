#!/usr/bin/env python3
"""Cheap deterministic gate for the P63 gameplay-lab map integration."""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "apps/engine/src/main/assets"
MANIFEST = ASSET_ROOT / "env/p63/P63_GAMEPLAY_LAB_MANIFEST.json"
COLISEUM = ASSET_ROOT / "env/p63/SOLUM_COLISEUM_MANIFEST_V1.json"
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
VIEWER = ROOT / "apps/engine/src/main/java/com/solum/engine/render/SolumFilamentFrameViewer.java"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise AssertionError(reason)


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())
    coliseum = json.loads(COLISEUM.read_text())
    require(manifest["schema"] == "solum.p63.gameplay_lab/v2-coliseum",
            "compatibility_manifest_schema_mismatch")
    require(coliseum["schema"] == "solum.coliseum/v1",
            "coliseum_manifest_schema_mismatch")
    stage = ASSET_ROOT / manifest["stageAsset"]
    collision = ASSET_ROOT / manifest["collisionAsset"]
    require(stage.is_file() and collision.is_file(), "generated_asset_missing")
    require(sha256(stage) == manifest["stageSha256"], "stage_hash_mismatch")
    require(sha256(collision) == manifest["collisionSha256"], "collision_hash_mismatch")
    require(stage.stat().st_size < 256 * 1024, "overlay_unexpectedly_large")
    require(manifest["stageSha256"] in ACTIVITY.read_text(),
            "activity_stage_sha_not_updated")
    require(manifest["collisionSha256"] in ACTIVITY.read_text(),
            "activity_heightfield_sha_not_updated")

    header = collision.read_bytes()
    require(len(header) == 56, "flat_sht_size_mismatch")
    magic, version, header_size, width, height, samples = struct.unpack_from(
        "<4siiiii", header, 0)
    require((magic, version, header_size, width, height, samples)
            == (b"SHT1", 1, 48, 2, 2, 4), "flat_sht_header_mismatch")
    min_x, min_z, spacing_x, spacing_z, height_scale, height_offset = struct.unpack_from(
        "<6f", header, 24)
    bounds = manifest["bounds"]
    expected_bounds = (float(bounds["minX"]), float(bounds["maxZ"]),
                       float(bounds["maxX"] - bounds["minX"]),
                       float(bounds["minZ"] - bounds["maxZ"]))
    require((min_x, min_z, spacing_x, spacing_z) == expected_bounds,
            "flat_sht_bounds_mismatch")
    require(abs(height_scale - 0.001) < 1.0e-6, "flat_sht_scale_mismatch")
    require(abs(height_offset - manifest["groundY"]) < 1.0e-6,
            "flat_sht_ground_mismatch")
    require(header[48:] == b"\x00" * 8, "flat_sht_not_flat")

    activity = ACTIVITY.read_text()
    viewer = VIEWER.read_text()
    startup = activity.split("private void pollGameplayLabStartup(",1)[1].split("private void setupColiseumRuntime(",1)[0]
    require("p63PlayCharacterEntity != 0" not in startup,
            "lab_map_must_not_wait_for_optional_character")
    startup_ui=activity.split('setStartupMilestone("onCreate_done");',1)[1].split("protected void onResume()",1)[0]
    require("openQtEditor();" in startup_ui and "post(" not in startup_ui,
            "qt_editor_must_register_lifecycle_before_resume_not_post_after")
    require('"MAP_ACTIVATION_FAILED"' in activity and 'recordRuntimeCausalEvent("GAMEPLAY_LAB_ACTIVATION_FAILED"' in activity,
            "map_failure_durable_causal_receipt_missing")
    activity_needles = (
        "toggleGameplayLabMap()",
        "activateGameplayLabMap()",
        "restoreMeadowMap()",
        "setRuntimeActive(false, \"gameplay_lab_no_uds\")",
        "setSourceRenderablesVisibleByName(",
        "premiumGrassStatus = \"off_gameplay_lab_map\"",
        "P63_GAMEPLAY_LAB_HEIGHTFIELD_SHA256",
        "P63_GAMEPLAY_LAB_COLLISION_OBSTACLES",
        "p63PhysicalCollisionObstacles()",
        "SolumColiseumController",
        "setupColiseumRuntime()",
        "handleColiseumGizmoTouch(event)",
        "SolumAuthoringAdaptersV1.DOCUMENT_SAVE",
        "COLISEUM_SOLID",
        "gameplayLabStartupRequested = true",
        "REQUESTED=GAMEPLAY_LAB",
        "primarySunUsesColiseumShadowOptions == coliseumProfile",
        "builder.shadowOptions(SolumSceneRuntimeCore.createGameplayLabShadowOptions())",
        "COLISEUM_SHADOW_PROFILE_APPLY_FAILED",
    )
    viewer_needles = (
        "loadGameplayLabOverlayGlb(Buffer buffer)",
        "destroyGameplayLabOverlay()",
        "private FilamentAsset gameplayLabOverlayAsset",
        "populateAsset(gameplayLabOverlayAsset, false)",
        "getGameplayLabOverlayAsset()",
    )
    for needle in activity_needles:
        require(needle in activity, f"activity_contract_missing:{needle}")
    for needle in viewer_needles:
        require(needle in viewer, f"viewer_contract_missing:{needle}")
    adapters=(ROOT/"apps/engine/src/main/java/com/solum/engine/editor/SolumAuthoringAdaptersV1.java").read_text()
    require("coliseumAuthoringDispatcher, controller, coliseumLayoutFile()" in activity
            and "controller.save(file)" in adapters,
            "existing_authoring_save_owner_not_connected")

    suppressed = manifest["sourceRenderablesSuppressed"]
    require(suppressed == ["SOLUM_Meadow_Landscape", "SOLUM_CharacterWater_Surface"],
            "source_suppression_scope_changed")
    retained = set(manifest["sourceContentRetained"])
    require({"Quinn", "animations", "weapons", "deer", "sports car"}
            .issubset(retained), "source_gameplay_owner_missing")
    require(manifest["uds"] == "OFF" and manifest["premiumVegetation"] == "OFF",
            "expensive_environment_owner_not_disabled")

    modules = coliseum["modules"]
    rooms = coliseum["rooms"]
    fixtures = coliseum["fixtures"]
    module_ids = {row["id"] for row in modules}
    room_ids = {row["id"] for row in rooms}
    fixture_ids = {row["id"] for row in fixtures}
    require(len(module_ids) == len(modules) >= 10, "module_catalog_not_stable")
    require({"ARCHITECTURE", "STAND", "SIGNAGE"}.issubset(
        {row["family"] for row in modules}), "architecture_fixture_family_not_separated")
    require(len(room_ids) == len(rooms) == 13, "stable_room_ids_invalid")
    require({"LAB_HUB", "LAB_VFX", "LAB_PHYSICS", "LAB_IMPACT", "LAB_PARKOUR",
             "LAB_WATER"}.issubset(room_ids), "implemented_room_missing")
    require(all(row["implemented"] for row in rooms), "physical_room_not_implemented")
    require(len(fixture_ids) == len(fixtures) >= 80, "stable_fixture_ids_invalid")
    require(all(row["moduleId"] in module_ids and row["roomId"] in room_ids
                for row in fixtures), "fixture_catalog_reference_invalid")
    default = coliseum["defaultMaterial"]
    require(default["metallic"] == 0.0 and default["roughness"] >= 0.85
            and "light" in default["base"], "default_material_not_light_rough")
    require(coliseum["showcaseTruth"]["water"] == "DRY_BASIN_FRAME_NO_WATER_RENDERER",
            "water_visual_faked")
    by_id = {row["id"]: row for row in fixtures}
    # Current canonical six-effect room replaced the old inactive DUST/PROJECTILE
    # placeholders. Check the manifest against actual Activity consumers, not old labels.
    for name, action in {"FIRE":"VFX_FIRE", "SMOKE":"VFX_SMOKE", "SPARKS":"VFX_SPARKS",
                         "LIGHTNING":"VFX_LIGHTNING", "MAGIC":"VFX_SUMMON", "IMPACT":"VFX_IMPACT"}.items():
        require(f"VFX_STAND_{name}" in by_id and by_id[f"VFX_STAND_{name}"]["triggerAction"]==action
                and f'"{action}".equals(action)' in activity,
                f"current_vfx_stand_consumer_missing:{name}")
    require(by_id["VFX_STAND_IMPACT"]["triggerAction"] == "VFX_IMPACT"
            and by_id["IMPACT_TARGET"]["triggerAction"] == "VFX_IMPACT",
            "surface_reaction_stand_not_wired")
    require(by_id["PHYSICS_RESET_CONSOLE"]["triggerAction"] == "PHYSICS_RESET",
            "physics_reset_missing")
    require(all(by_id[f"PHYSICS_DOMINO_GUIDE_{i}"]["collisionRole"] ==
                "QUERY_ONLY" for i in range(5)), "prepared_domino_fake_collision")
    require(by_id["PHYSICS_SLOPE_STAND"]["triggerAction"] == "PHYSICS_SLOPE"
            and by_id["PHYSICS_DOMINO_STAND"]["triggerAction"] == "PHYSICS_DOMINO",
            "jolt_box_scenarios_not_wired")
    require("WATER_DRY_BASIN_FLOOR" in by_id and
            all(f"WATER_DRY_RIM_{side}" in by_id for side in "NSE"),
            "dry_basin_not_constructed")
    future_rooms = ("LAB_MATERIAL", "LAB_ENVIRONMENT", "LAB_ANIMATION",
                    "LAB_NPC", "LAB_AUDIO", "LAB_WORLDGEN", "LAB_EDITOR")
    require(all(f"{room}_PREPARED_STAND" in by_id for room in future_rooms),
            "future_rooms_metadata_only")
    corridors = [row for row in fixtures if row["id"].startswith("CORRIDOR_")]
    require({row["id"] for row in corridors} == {
        "CORRIDOR_STREET_N", "CORRIDOR_STREET_S",
        "CORRIDOR_STREET_W", "CORRIDOR_STREET_E"},
        "square_cross_street_contract_mismatch")
    require(coliseum["layoutTruth"] ==
            "SQUARE_HUB_FOUR_CARDINAL_STREETS_ROOMS_ALONG_SIDES",
            "layout_truth_mismatch")
    require(coliseum["travelClearance"]["streetWidthMeters"] == 14.0
            and coliseum["travelClearance"]["roomPortalWidthMeters"] == 8.0,
            "vehicle_mount_clearance_contract_mismatch")
    require(all(min(row["transform"]["scale"][0],row["transform"]["scale"][2]) == 7
                for row in corridors), "street_geometry_width_mismatch")
    require(all(f"HUB_DOME_T{tier}_{i}" in by_id for tier in (1,2) for i in range(8)),
            "two_tier_hub_pavilion_missing")
    require(all(f"HUB_DOME_{tier}_SHELL" in by_id for tier in ("LOWER","UPPER")),
            "rounded_reusable_hub_roof_missing")
    for row in fixtures:
        if row["id"].startswith("HUB_DOME_SUPPORT_"):
            loc = row["transform"]["location"]
            require(abs(loc[0]) > 9 and abs(loc[2]) > 9,
                    "dome_support_blocks_cardinal_vehicle_route")
    require(all(f"{room}_LIGHT_{i}" in by_id for room in
                ("LAB_PHYSICS","LAB_VFX","LAB_PARKOUR","LAB_WATER") for i in range(4)),
            "laboratory_luminaire_module_missing")
    room_signs = [row for row in fixtures if "_SIGN_" in row["id"]]
    require(len(room_signs) == 12 and all(row["moduleId"].startswith("SIGN_")
            for row in room_signs), "world_space_room_wayfinding_missing")
    floor_rectangles = []
    for row in fixtures:
        if row["id"] == "HUB_FLOOR" or row["id"].endswith("_FLOOR"):
            module = next(m for m in modules if m["id"] == row["moduleId"])
            loc = row["transform"]["location"]
            scale = row["transform"]["scale"]
            floor_rectangles.append((row["id"], loc[0]-module["halfExtents"][0]*scale[0],
                                     loc[0]+module["halfExtents"][0]*scale[0],
                                     loc[2]-module["halfExtents"][2]*scale[2],
                                     loc[2]+module["halfExtents"][2]*scale[2]))
    require(len(floor_rectangles) == 14, "floor_cardinality_mismatch")
    # Main room floors are disjoint; adjacent corridor floor edges meet without coplanar overlap.
    room_floors = [r for r in floor_rectangles if r[0] == "HUB_FLOOR" or
                   r[0].startswith("LAB_") and r[0] != "WATER_DRY_BASIN_FLOOR"]
    for i, a in enumerate(room_floors):
        for b in room_floors[i+1:]:
            overlap_x = min(a[2], b[2]) - max(a[1], b[1])
            overlap_z = min(a[4], b[4]) - max(a[3], b[3])
            require(overlap_x <= 0.001 or overlap_z <= 0.001,
                    f"coplanar_room_floor_overlap:{a[0]}:{b[0]}")
    glb = stage.read_bytes()
    require(glb[:4] == b"glTF" and struct.unpack_from("<I", glb, 8)[0] == len(glb),
            "stage_glb_header_invalid")
    json_bytes, chunk_type = struct.unpack_from("<I4s", glb, 12)
    require(chunk_type == b"JSON", "stage_glb_json_chunk_missing")
    gltf = json.loads(glb[20:20+json_bytes])
    node_names = {node.get("name") for node in gltf["nodes"]}
    require({row["nodeName"] for row in fixtures} == node_names,
            "fixture_node_binding_mismatch")
    parkour_modules = {row["moduleId"] for row in fixtures
                       if row["roomId"] == "LAB_PARKOUR"}
    require({"ARCH_STEP", "ARCH_RAMP", "ARCH_BEAM", "ARCH_BLOCK"}
        .issubset(parkour_modules), "parkour_module_vocabulary_incomplete")
    print("P63_GAMEPLAY_LAB_GATE=PASS")
    print(f"STAGE_BYTES={stage.stat().st_size}")
    print(f"STAGE_SHA256={sha256(stage)}")
    print(f"COLLISION_SHA256={sha256(collision)}")
    print(f"ROOMS={len(rooms)}")
    print(f"FIXTURES={len(fixtures)}")
    print(f"REUSABLE_MODULES={len(modules)}")
    print(f"CORRIDORS={len(corridors)}")
    print(f"FUTURE_PHYSICAL_ROOMS={len(future_rooms)}")
    print("MODULE_FAMILIES=ARCHITECTURE+STAND+SIGNAGE")
    print("SOURCE_GAMEPLAY_OWNERS=REUSED")
    print("UDS=OFF")
    print("PREMIUM_GRASS=OFF")


if __name__ == "__main__":
    main()
