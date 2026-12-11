#!/usr/bin/env python3
"""Stage exact imported renderers for the existing VFX presenter proof.

This is an execution-boundary diagnostic, not a full Niagara motion translator.
It joins renderer -> source mesh by UE object identity, checks staged payloads,
and can carry a strictly bounded typed actor motion contract. No donor or asset
name is encoded in the selection algorithm.
"""
import argparse
import hashlib
import json
import math
import os
import re
from pathlib import Path
import struct

from ueassettool.semantic_adapter import lower_layer


def canonical_layer_capacity():
    """Read the existing runtime capacity, not a separate eight-layer proof cap."""
    source = Path(__file__).resolve().parents[2] / (
        "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSystem.java")
    matches = re.findall(r"public static final int MAX_LAYERS\s*=\s*(\d+)\s*;", source.read_text())
    if len(matches) != 1 or not 1 <= int(matches[0]) <= 64:
        raise ValueError("CANONICAL_VFX_LAYER_CAPACITY_UNPROVEN")
    return int(matches[0])


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


class StageBatchError(ValueError):
    """All independent preparation failures; no runnable partial bundle."""
    def __init__(self, diagnostics, prepared_owners):
        self.receipt={"schema":"solum.imported-layer-batch-errors/v1",
            "status":"REJECTED_BATCH","diagnostics":diagnostics,
            "prepared_owners":prepared_owners,"published_bundle":False,
            "ready_for_capture":False,"previous_bundle_not_revalidated":True}
        super().__init__("IMPORTED_LAYER_BATCH_REJECTED:"+str(len(diagnostics)))


def digest_file(path):
    state = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            state.update(block)
    return state.hexdigest()


def mesh_identity(metadata):
    source = metadata["source"]
    path = Path(source["path"])
    captured=source.get('captured_resource_identity')
    if captured is not None:
        collection=Path(source['collection']);execution=Path(captured['execution_receipt'])
        if (digest_file(path)!=source['sha256'] or digest_file(collection)!=source['collection_sha256']
                or digest_file(execution)!=captured['execution_receipt_sha256']):
            raise ValueError('MESH_CAPTURED_RESOURCE_IDENTITY_STALE')
        receipt=json.loads(collection.read_text());record=json.loads(path.read_text());authority=json.loads(execution.read_text())
        relative=path.resolve().relative_to(collection.parent.resolve()).as_posix()
        if (receipt.get('schema')!='solum.recorded-capture-resource-collection/v1'
                or receipt.get('particles_recaptured') is not True or receipt.get('old_capture_context_certified') is not False
                or receipt['files'].get(relative,{}).get('sha256')!=source['sha256']
                or receipt.get('engine_version')!=captured['engine_version']
                or authority.get('editor_exit')!=0 or authority.get('input_files_unchanged') is not True
                or authority.get('original_assets_resaved') is not False
                or not captured['object'].startswith('/Engine/') or record.get('object')!=captured['object']
                or record.get('status')!='BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED'
                or record.get('original_saved') is not False or record.get('lod')!=0
                or captured.get('runtime_package_bytes_sha256') is not None):
            raise ValueError('MESH_CAPTURED_RESOURCE_AUTHORITY_INVALID')
        return captured['object']
    mapping=source.get('input_mapping')
    if mapping is not None:
        manifest=Path(mapping['manifest'])
        if (not manifest.is_file() or manifest.stat().st_size>8*1024*1024
                or digest_file(manifest)!=mapping['manifest_sha256']
                or digest_file(path)!=source['sha256'] or source['sha256']!=mapping['input_sha256']):
            raise ValueError('MESH_MOUNTED_SOURCE_IDENTITY_STALE')
        document=json.loads(manifest.read_text())
        rows=[r for r in document['files'] if r['path']==mapping['input_path']]
        relative=mapping['input_path'];package='/Game/'+relative.removesuffix('.uasset')
        if (document.get('schema')!='SOLUM_UE_EDITOR_BATCH_INPUT_V1' or len(rows)!=1
                or rows[0]['sha256']!=source['sha256'] or rows[0]['bytes']!=path.stat().st_size
                or not relative.endswith('.uasset') or relative.startswith('/') or '\\' in relative
                or any(part in ('','.','..') for part in relative.split('/'))
                or package!=mapping['mounted_package'] or Path(relative).stem!=source['object_name']):
            raise ValueError('MESH_MOUNTED_PACKAGE_IDENTITY_INVALID')
        return package+'.'+source['object_name']
    parts = path.parts
    positions = [index for index, part in enumerate(parts) if part == "Content"]
    if len(positions) != 1 or path.suffix != ".uasset":
        raise ValueError("MESH_SOURCE_GAME_IDENTITY_UNKNOWN")
    game_path = "/".join(parts[positions[0] + 1:])
    game_path = game_path.removesuffix(".uasset")
    return f"/Game/{game_path}.{source['object_name']}"


def verify_mesh(payload, metadata):
    if len(payload) < 28:
        raise ValueError("MESH_PAYLOAD_TRUNCATED")
    magic, version, vertices, indices, components, uv = struct.unpack_from("<8sIIIII", payload)
    supported=((magic==b"SVXMESH3" and version==3 and components in (8,12))
               or (magic==b"SVXMESH4" and version==4 and components in (12,16))
               or (magic==b"SVXMESH5" and version==5 and components==16
                   and metadata['geometry'].get('source_frame_contract')=='SIGNED_BYTE127_QUANTIZATION_PRESERVED_V5'))
    if not supported or uv != 2:
        raise ValueError("MESH_ABI_UNSUPPORTED")
    if (vertices != metadata["geometry"]["vertex_count"]
            or indices != metadata["geometry"]["triangle_count"] * 3
            or len(payload) != 28 + vertices * components * 4 + indices * 2):
        raise ValueError("MESH_COUNTS_OR_BYTES_MISMATCH")
    return vertices, indices


def actor_motion_contract(actor_plan, owners):
    if actor_plan.get("schema") != "solum.vfx-blueprint-actor-plan/v1":
        raise ValueError("ACTOR_PLAN_SCHEMA_UNSUPPORTED")
    source = actor_plan.get("source")
    if not isinstance(source, dict) or not isinstance(source.get("path"), str) \
            or not isinstance(source.get("sha256"), str) \
            or not isinstance(source.get("package"), str):
        raise ValueError("ACTOR_SOURCE_IDENTITY_MISSING")
    path = Path(source["path"])
    if not path.is_file() or digest_file(path) != source["sha256"]:
        raise ValueError("ACTOR_SOURCE_HASH_MISMATCH")
    assets = actor_plan.get("niagara_assets")
    if not isinstance(assets, list) or len(assets) != 1 or not isinstance(assets[0], str) \
            or any(not owner.startswith(assets[0] + ".") for owner in owners):
        raise ValueError("ACTOR_NIAGARA_IDENTITY_MISMATCH")
    movement = actor_plan.get("projectile_movement")
    if not isinstance(movement, dict):
        raise ValueError("ACTOR_MOVEMENT_NOT_PROJECTILE")
    speed = movement.get("initial_speed_cm_s")
    gravity = movement.get("gravity_scale")
    follows = movement.get("rotation_follows_velocity")
    if (isinstance(speed, bool) or not isinstance(speed, (int, float))
            or not math.isfinite(speed) or not 0 < speed <= 10000
            or isinstance(gravity, bool) or not isinstance(gravity, (int, float))
            or not math.isfinite(gravity) or gravity != 0.0
            or follows is not True):
        raise ValueError("ACTOR_MOVEMENT_PROFILE_UNSUPPORTED")
    return {"schema": "solum.vfx-imported-actor-motion/v1",
            "status": "BOUNDED_ADAPTATION",
            "source_actor": source["package"],
            "source_sha256": source["sha256"],
            "source_niagara_asset": assets[0],
            "speed_meters_per_second": speed * .01,
            "gravity_scale": gravity,
            "rotation_follows_velocity": follows,
            "direction": "EXPLICIT_CURRENT_SPAWN_INPUT_REQUIRED",
            "unresolved": ["SPAWN_TRANSFORM_AND_DIRECTION", "BLUEPRINT_EVENT_ORDER",
                           "LIFETIME_AND_COLLISION"]}


def skill_spawn_contract(skill_blueprint, actor_plan):
    """Lower one verified, constant-rotation SpawnActor call; reject all other cases."""
    if (skill_blueprint.get("schema") != "ueassettool.blueprint-contract/v1"
            or skill_blueprint.get("status") != "RAW_VERIFIED"):
        raise ValueError("SKILL_BLUEPRINT_CONTRACT_UNVERIFIED")
    source = skill_blueprint.get("source", {})
    source_path = Path(source.get("path", ""))
    if (not source_path.is_file()
            or digest_file(source_path) != source.get("sha256")):
        raise ValueError("SKILL_SOURCE_HASH_MISMATCH")
    graph = skill_blueprint.get("graph", {})
    integrity = graph.get("integrity", {})
    if graph.get("status") != "VERIFIED" or any(
            integrity.get(key) != 0 for key in (
                "duplicate_pin_id_count", "pin_owner_mismatch_count",
                "dangling_link_count", "asymmetric_link_count", "self_link_count")):
        raise ValueError("SKILL_GRAPH_INTEGRITY_UNVERIFIED")
    actor_package = actor_plan["source"]["package"]
    actor_class = actor_package + "." + actor_package.rsplit("/", 1)[-1] + "_C"
    asset = actor_plan["niagara_assets"][0]
    nodes = [node for item in graph.get("graphs", []) for node in item.get("nodes", [])]

    def pin(node, name):
        found = [item for item in node.get("pins", []) if item.get("name") == name]
        if len(found) != 1:
            raise ValueError("SKILL_SPAWN_PIN_MISSING_OR_AMBIGUOUS:" + name)
        return found[0]

    spawns = [node for node in nodes
              if node.get("class") == "K2Node_SpawnActorFromClass"
              and any(item.get("name") == "Class"
                      and item.get("default_object") == actor_class
                      and not item.get("linked_to") for item in node.get("pins", []))]
    if len(spawns) != 1:
        raise ValueError("SKILL_PROJECTILE_SPAWN_AMBIGUOUS")
    spawn = spawns[0]
    if (pin(spawn, "Projectile").get("default_object") != asset
            or pin(spawn, "Projectile").get("linked_to")):
        raise ValueError("SKILL_SPAWN_EFFECT_IDENTITY_MISMATCH")
    rotation = pin(spawn, "SpawnTransform_Rotation")
    try:
        euler = [float(part.strip()) for part in rotation["default_value"].split(",")]
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("SKILL_SPAWN_ROTATION_UNSUPPORTED") from error
    if (len(euler) != 3 or not all(math.isfinite(value) and value == 0.0 for value in euler)
            or rotation.get("linked_to")):
        raise ValueError("SKILL_SPAWN_ROTATION_UNSUPPORTED")
    speed_pin = pin(spawn, "Speed")
    life_pin = pin(spawn, "LifeTime")
    try:
        speed = float(speed_pin["default_value"])
        lifetime = float(life_pin["default_value"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("SKILL_SPAWN_TIMING_UNSUPPORTED") from error
    if (speed_pin.get("linked_to") or life_pin.get("linked_to")
            or not math.isfinite(speed) or not math.isfinite(lifetime)
            or abs(speed - actor_plan["projectile_movement"]["initial_speed_cm_s"]) > 0.001
            or not 0 < lifetime <= 20):
        raise ValueError("SKILL_SPAWN_TIMING_UNSUPPORTED")
    location = pin(spawn, "SpawnTransform_Location")
    linked = location.get("linked_to", [])
    if len(linked) != 1:
        raise ValueError("SKILL_SPAWN_LOCATION_UNSUPPORTED")
    location_owner = linked[0].get("owning_node")
    callers = [node for node in nodes if location_owner and
               location_owner.endswith("." + node.get("name", ""))]
    if len(callers) != 1:
        raise ValueError("SKILL_SPAWN_LOCATION_UNSUPPORTED")
    function = callers[0].get("properties", {}).get("FunctionReference", {})
    members = [item.get("value") for item in function.get("properties", [])
               if item.get("name") == "MemberName"]
    if members != ["K2_GetActorLocation"]:
        raise ValueError("SKILL_SPAWN_LOCATION_UNSUPPORTED")
    return {"schema": "solum.vfx-imported-skill-spawn/v1",
            "source_skill": source.get("package"), "source_sha256": source["sha256"],
            "source_actor_class": actor_class, "source_niagara_asset": asset,
            "spawn_location": "SKILL_ACTOR_CURRENT_LOCATION",
            "rotation_degrees_ue": euler, "speed_cm_s": speed,
            "lifetime_seconds": lifetime,
            "direction": "UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z",
            "status": "BOUNDED_SERIALIZED_DEFAULT"}


def actor_lifecycle_contract(actor_blueprint, actor_plan, source_spawn):
    """Accept only the verified SetAsset -> delay -> deactivate -> delay -> destroy chain."""
    source = actor_blueprint.get("source", {})
    expected = actor_plan["source"]
    source_path = Path(source.get("path", ""))
    if (actor_blueprint.get("schema") != "ueassettool.blueprint-contract/v1"
            or actor_blueprint.get("status") != "RAW_VERIFIED"
            or source.get("package") != expected["package"]
            or source.get("sha256") != expected["sha256"]
            or not source_path.is_file()
            or digest_file(source_path) != source.get("sha256")):
        raise ValueError("ACTOR_LIFECYCLE_SOURCE_UNVERIFIED")
    graph = actor_blueprint.get("graph", {})
    integrity = graph.get("integrity", {})
    if graph.get("status") != "VERIFIED" or any(
            integrity.get(key) != 0 for key in (
                "duplicate_pin_id_count", "pin_owner_mismatch_count",
                "dangling_link_count", "asymmetric_link_count", "self_link_count")):
        raise ValueError("ACTOR_LIFECYCLE_GRAPH_UNVERIFIED")

    def member(node):
        fields = node.get("properties", {}).get("FunctionReference", {}).get("properties", [])
        names = [item.get("value") for item in fields if item.get("name") == "MemberName"]
        return names[0] if len(names) == 1 else None

    def is_begin_play(node):
        fields = node.get("properties", {}).get("EventReference", {}).get("properties", [])
        return (node.get("class") == "K2Node_Event"
                and [item.get("value") for item in fields
                     if item.get("name") == "MemberName"] == ["ReceiveBeginPlay"])

    for section in graph.get("graphs", []):
        nodes = section.get("nodes", [])
        by_member = {}
        for node in nodes:
            value = member(node)
            if value is not None:
                by_member.setdefault(value, []).append(node)
        if (len(by_member.get("SetAsset", [])) != 1
                or len(by_member.get("Delay", [])) != 2
                or len(by_member.get("Deactivate", [])) != 1
                or len(by_member.get("K2_DestroyActor", [])) != 1):
            continue
        setter = by_member["SetAsset"][0]
        deactivate = by_member["Deactivate"][0]
        destroy = by_member["K2_DestroyActor"][0]

        def pin(node, name):
            matches = [item for item in node.get("pins", []) if item.get("name") == name]
            if len(matches) != 1:
                raise ValueError("ACTOR_LIFECYCLE_PIN_AMBIGUOUS:" + name)
            return matches[0]

        def linked(left, left_pin, right):
            target = right.get("object")
            return any((ref.get("owning_node") == target if target else
                        ref.get("owning_node", "").endswith("." + right["name"]))
                       for ref in pin(left, left_pin).get("linked_to", []))

        start_events = [node for node in nodes if is_begin_play(node)
                        and linked(node, "then", setter)]
        if len(start_events) != 1:
            continue

        first = next((node for node in by_member["Delay"]
                      if linked(setter, "then", node)), None)
        second = next((node for node in by_member["Delay"]
                       if linked(deactivate, "then", node)), None)
        if (first is None or second is None or first is second
                or not linked(first, "then", deactivate)
                or not linked(second, "then", destroy)):
            continue
        duration = pin(first, "Duration")
        second_duration = pin(second, "Duration")
        if len(duration.get("linked_to", [])) != 1 or second_duration.get("linked_to"):
            continue
        life_owner = duration["linked_to"][0].get("owning_node", "")
        life_sources = [node for node in nodes if life_owner.endswith("." + node["name"])
                        and node.get("class") == "K2Node_VariableGet"]
        setter_targets = pin(setter, "self").get("linked_to", [])
        deactivate_targets = pin(deactivate, "self").get("linked_to", [])
        if (len(life_sources) != 1 or not linked(life_sources[0], "LifeTime", first)
                or len(setter_targets) != 1 or len(deactivate_targets) != 1):
            continue
        targets = []
        for reference in (setter_targets[0], deactivate_targets[0]):
            matches = [node for node in nodes
                       if reference.get("owning_node", "").endswith("." + node["name"])
                       and node.get("class") == "K2Node_VariableGet"]
            if len(matches) != 1:
                break
            targets.append(matches[0])
        if (len(targets) != 2 or not linked(targets[0], "Niagara", setter)
                or not linked(targets[1], "Niagara", deactivate)
                or pin(targets[0], "Niagara").get("default_object")
                != expected["package"]
                or pin(targets[1], "Niagara").get("default_object")
                != expected["package"]):
            continue
        asset_links = pin(setter, "InAsset").get("linked_to", [])
        if len(asset_links) != 1:
            continue
        asset_sources = [node for node in nodes
                         if asset_links[0].get("owning_node", "").endswith("." + node["name"])
                         and node.get("class") == "K2Node_VariableGet"]
        if (len(asset_sources) != 1
                or not linked(asset_sources[0], "Projectile", setter)
                or pin(asset_sources[0], "Projectile").get("default_object")
                != expected["package"]):
            continue
        try:
            tail = float(second_duration["default_value"])
            stop = float(source_spawn["lifetime_seconds"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("ACTOR_LIFECYCLE_TIMING_UNSUPPORTED") from error
        if not (math.isfinite(tail) and 0 < tail <= 20 and 0 < stop <= 20):
            raise ValueError("ACTOR_LIFECYCLE_TIMING_UNSUPPORTED")
        return {"schema": "solum.vfx-imported-actor-lifecycle/v1",
                "status": "BOUNDED_SERIALIZED_DEFAULT",
                "source_sha256": source["sha256"],
                "emission_stop_seconds": stop,
                "actor_destroy_seconds": stop + tail,
                "on_stop": "DEACTIVATE_NIAGARA_ALLOW_EXISTING_PARTICLES",
                "on_destroy": "REMOVE_ACTOR_AND_PARTICLES"}
    raise ValueError("ACTOR_LIFECYCLE_ORDER_OR_TARGET_UNVERIFIED")


_BASE_INPUTS = {"dynamic0", "meshColor", "particleColor", "sourceUv0", "validatedSamplers",
                "gameTime", "realTime"}
_DEPTH_SUBUV_INPUTS = {"linearFragmentDepthCm", "linearSceneDepthCm", "ueMobileDepthClamp",
                       "particleSubUv0", "particleSubUv1", "particleSubUvBlend"}


def stage(binding_plan, renderer_plan, motion_plan, mesh_directory, output, owner=None,
          asset_subdir="imported_layer", depth_subuv=False, linked_tube_diagnostic=False):
    if binding_plan.get("schema") != "solum.vfx-runtime-binding-plan/v1":
        raise ValueError("BINDING_SCHEMA_UNSUPPORTED")
    if renderer_plan.get("schema") != "solum.vfx-active-renderer-plan/v1":
        raise ValueError("RENDERER_SCHEMA_UNSUPPORTED")
    candidates = [row for row in binding_plan["bindings"]
                  if ((row["state"] == "HOST_BINDABLE_PHYSICAL_UNVERIFIED"
                       and row["consumer"] in ("MESH", "SPRITE"))
                      or (linked_tube_diagnostic and row["consumer"] == "RIBBON"
                          and row["reason_code"] == "RIBBON_TUBE_GEOMETRY_NOT_EXECUTED"))
                  and (owner is None or row["owner"] == owner)]
    if not candidates:
        raise ValueError("NO_BINDABLE_RENDERER")
    binding = candidates[0]
    source_material=binding.get('source_renderer_material')
    motion_adapters = lower_layer(motion_plan, binding["owner"], binding["consumer"])
    if not isinstance(motion_adapters.get("source_emitter_local_space"), bool):
        raise ValueError("SOURCE_EMITTER_SPACE_UNVERIFIED")
    if motion_adapters.get("particle_setup", {}).get("status") == "UNSUPPORTED":
        reason = motion_adapters["particle_setup"].get("reason", "UNKNOWN")
        raise ValueError("PARTICLE_SETUP_UNSUPPORTED:" + reason)
    if source_material is not None and motion_adapters.get('particle_setup',{}).get('birth_program') is None:
        raise ValueError('SOURCE_MATERIAL_CURRENT_PARTICLE_PROGRAM_REQUIRED')
    if (source_material is None and "dynamic0" in binding.get("runtime_input_obligations", [])
            and not any(row["operation"] == "DYNAMIC_MATERIAL_0_X"
                        for row in motion_adapters["operations"])):
        raise ValueError("DYNAMIC0_REQUIRED_BUT_MOTION_NOT_LOWERED")
    obligations = set(binding.get("runtime_input_obligations", []))
    unknown = obligations - _BASE_INPUTS - _DEPTH_SUBUV_INPUTS
    if source_material is not None:
        unknown -= {'dynamic1','dynamic2','dynamic3','materialRandom'}
    if unknown:
        raise ValueError("RUNTIME_INPUT_UNSUPPORTED:" + ",".join(sorted(unknown)))
    if obligations & _DEPTH_SUBUV_INPUTS and not depth_subuv:
        raise ValueError("DEPTH_SUBUV_RUNTIME_PROFILE_NOT_ENABLED")
    depth_need = {"linearFragmentDepthCm", "linearSceneDepthCm", "ueMobileDepthClamp"}
    if obligations & depth_need and not depth_need <= obligations:
        raise ValueError("DEPTH_RUNTIME_INPUTS_INCOMPLETE")
    subuv_need = {"particleSubUv0", "particleSubUv1", "particleSubUvBlend"}
    if obligations & subuv_need and not subuv_need <= obligations:
        raise ValueError("SUBUV_RUNTIME_INPUTS_INCOMPLETE")
    raw_grid = binding.get("sub_image_size")
    if obligations & subuv_need:
        if raw_grid is None:
            grid, grid_status = [1, 1], "UNSERIALIZED_DEFAULT_1X1_BOUNDED_ADAPTATION"
        elif (isinstance(raw_grid, dict) and all(
                isinstance(raw_grid.get(axis), (int, float))
                and float(raw_grid[axis]).is_integer()
                and 1 <= raw_grid[axis] <= 64 for axis in ("x", "y"))):
            grid = [int(raw_grid["x"]), int(raw_grid["y"])]
            grid_status = "SOURCE_SERIALIZED"
        else:
            raise ValueError("SUBUV_SOURCE_GRID_INVALID")
    else:
        grid, grid_status = None, "NOT_REQUIRED"
    if owner is not None and len(candidates) != 1:
        raise ValueError("RENDERER_OWNER_NOT_UNIQUE")
    renderers = [row for row in renderer_plan["renderers"]
                 if row["owner"] == binding["owner"]]
    if len(renderers) != 1 or renderers[0].get("kind") != binding["consumer"]:
        raise ValueError("SOURCE_RENDERER_CONSUMER_NOT_JOINED")
    source_material=binding.get('source_renderer_material')
    if source_material is not None:
        if (binding['consumer'] not in ('MESH','SPRITE')
                or source_material != renderers[0].get('source_renderer_material')
                or source_material.get('stream_contract') != 'SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1'):
            raise ValueError('SOURCE_MATERIAL_STAGING_CONTRACT_MISMATCH')
    source_mesh = renderers[0].get("mesh")
    metadata = mesh_payload = None
    vertices = indices = 0
    if binding["consumer"] == "MESH":
        if source_mesh is None:
            raise ValueError("SOURCE_RENDERER_MESH_NOT_JOINED")
        matches = []
        for metadata_path in mesh_directory.glob("*.mesh.json"):
            candidate = json.loads(metadata_path.read_text())
            if mesh_identity(candidate) == source_mesh:
                matches.append((metadata_path, candidate))
        if len(matches) != 1:
            raise ValueError("SOURCE_MESH_EXPORT_NOT_UNIQUE_OR_MISSING")
        metadata_path, metadata = matches[0]
        mesh_path = metadata_path.with_name(metadata_path.name.removesuffix(".mesh.json") + ".svxm3")
        mesh_payload = mesh_path.read_bytes()
        vertices, indices = verify_mesh(mesh_payload, metadata)
    elif binding["consumer"] == "RIBBON":
        setup = motion_adapters["particle_setup"]
        if (source_mesh is not None or renderers[0].get("ribbon_source_shape")
                != "ENiagaraRibbonShapeMode::Tube"
                or setup.get("status") not in ("BOUNDED_ADAPTATION", "SOURCE_BIRTH_PROGRAM_DIAGNOSTIC")
                or setup.get("tube_geometry_status") != "NOT_EXECUTED"):
            raise ValueError("RIBBON_SOURCE_TUBE_CONTRACT_UNVERIFIED")
    elif source_mesh is not None or not any(
            key in motion_adapters["particle_setup"]
            for key in ("sprite_size_meters", "sprite_size_xy_meters")):
        raise ValueError("SOURCE_SPRITE_SIZE_OR_MESH_CONTRACT_INVALID")
    program = binding["program"]
    if not program:
        raise ValueError("PROGRAM_NOT_JOINED")
    program_payload = Path(program["path"]).read_bytes()
    if digest(program_payload) != program["sha256"]:
        raise ValueError("PROGRAM_SHA_MISMATCH")
    layer_id = "imported_" + digest(binding["owner"].encode())[:16]
    asset_prefix = "env/p63/vfx/" + asset_subdir
    base = output / "assets" / asset_prefix
    base.mkdir(parents=True, exist_ok=True)
    (base / "program.filamat").write_bytes(program_payload)
    if mesh_payload is not None:
        (base / "mesh.svxm3").write_bytes(mesh_payload)
    textures = []
    for index, row in enumerate(binding["textures"]):
        payload = Path(row["path"]).read_bytes()
        if digest(payload) != row["sha256"]:
            raise ValueError("TEXTURE_SHA_MISMATCH")
        suffix = Path(row["path"]).suffix
        filename = f"texture_{index}{suffix}"
        (base / filename).write_bytes(payload)
        textures.append({**row, "id": f"imported.texture.{layer_id}.{index}",
                         "asset_path": f"{asset_prefix}/{filename}",
                         "byte_length": len(payload)})
    manifest = {
        "schema": "solum.vfx-imported-layer-execution-proof/v1",
        "diagnostic_only": True, "source_owner": binding["owner"],
        "source_renderer_material": source_material,
        "layer_id": layer_id, "consumer": binding["consumer"],
        "program": {"asset_path": f"{asset_prefix}/program.filamat",
                    "sha256": program["sha256"], "byte_length": len(program_payload)},
        "mesh": ({"source_object": source_mesh, "id": "imported.mesh." + layer_id,
                  "asset_path": f"{asset_prefix}/mesh.svxm3",
                  "sha256": digest(mesh_payload), "byte_length": len(mesh_payload),
                  "vertex_count": vertices, "index_count": indices,
                  "bounds_min": metadata["geometry"]["bounds_min"],
                  "bounds_max": metadata["geometry"]["bounds_max"],
                  "coordinate_basis": "SOLUM_Y_UP", "uv_convention": "UE_TO_GLTF_FLIP_V"}
                 if mesh_payload is not None else None),
        "textures": textures, "runtime_input_obligations": binding["runtime_input_obligations"],
        "requires_scene_depth": bool(obligations & depth_need),
        "sub_uv_grid": grid, "sub_uv_grid_status": grid_status,
        "quality_obligations": binding["quality_obligations"],
        "ribbon_geometry": ({"source_shape": "ENiagaraRibbonShapeMode::Tube",
                             "linked_particle_order": "BIRTH_AGE",
                             "tube_faces": 3,
                             "source_face_count": "UE51_UNSERIALIZED_CDO_DEFAULT_3",
                             "source_motion": "NOT_FULLY_LOWERED",
                             "status": "DIAGNOSTIC_ONLY"}
                            if binding["consumer"] == "RIBBON" else None),
        "motion_adapters": motion_adapters,
        "effect_motion_verified": False, "ready_for_capture": False,
    }
    live_program = motion_adapters.get("particle_setup", {}).get("birth_program")
    if live_program is not None or os.environ.get("SOLUM_VFX_SOURCE_BIRTH_BODY") == "1":
        from ueassettool.birth_program import compile_initialize_birth
        if binding["consumer"] not in ("MESH", "SPRITE", "RIBBON"):
            raise ValueError("BIRTH_PHYSICAL_CONSUMER_UNSUPPORTED")
        manifest["birth_program"] = live_program or compile_initialize_birth(
            motion_plan, binding["owner"].rsplit(".", 1)[0])
        manifest["birth_dispatch_authority"] = "SOLUM_EXPLICIT_DIAGNOSTIC_NOT_UE_SCHEDULER"
    (base / "binding.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def stage_many(binding_plan, renderer_plan, motion_plan, mesh_directory, output, owners,
               depth_subuv=False, actor_plan=None, omitted_active=None,
               skill_blueprint=None, actor_blueprint=None,
               linked_tube_diagnostic=False):
    if len(owners) < 1 or len(owners) > canonical_layer_capacity() or len(set(owners)) != len(owners):
        raise ValueError("BUNDLE_OWNER_COUNT_OR_IDENTITY_INVALID")
    layers = []; diagnostics=[]
    for owner in owners:
        layer_id = "imported_" + digest(owner.encode())[:16]
        try:
            layers.append(stage(binding_plan, renderer_plan, motion_plan, mesh_directory,
                                output, owner, "imported_layer/" + layer_id, depth_subuv,
                                linked_tube_diagnostic))
        except (ValueError, KeyError, TypeError, OSError) as failure:
            diagnostics.append({"OWNER":owner,"REASON_CODE":"IMPORTED_LAYER_PREPARATION_REJECTED",
                "INPUT_STATE":{"layer_id":layer_id,"exception_type":type(failure).__name__},
                "EXPECTED":"Source-identified complete material/resource/motion binding",
                "ACTUAL":str(failure)[:1024],
                "ACTION_TAKEN":"QUARANTINE_LAYER_CONTINUE_INDEPENDENT_SIBLINGS"})
    if diagnostics:
        # Successfully prepared cold files may be reused, but no combined
        # manifest is published. Any older manifest is not this run's result.
        raise StageBatchError(diagnostics,[row['source_owner'] for row in layers])
    bundle = {"schema": "solum.vfx-imported-layer-execution-bundle/v1",
              "diagnostic_only": True, "ready_for_capture": False, "layers": layers,
              "omitted_active_renderers": omitted_active or []}
    if actor_plan is not None:
        actor = actor_motion_contract(actor_plan, owners)
        if skill_blueprint is not None:
            actor["source_spawn"] = skill_spawn_contract(skill_blueprint, actor_plan)
            actor["direction"] = "SOURCE_BLUEPRINT_DEFAULT_UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z"
            actor["unresolved"].remove("SPAWN_TRANSFORM_AND_DIRECTION")
            if actor_blueprint is not None:
                actor["source_lifecycle"] = actor_lifecycle_contract(
                    actor_blueprint, actor_plan, actor["source_spawn"])
                actor["unresolved"].remove("LIFETIME_AND_COLLISION")
                actor["unresolved"].append("COLLISION")
        bundle["actor_motion"] = actor
    base = output / "assets" / "env" / "p63" / "vfx" / "imported_layer"
    base.mkdir(parents=True, exist_ok=True)
    (base / "binding.json").write_text(json.dumps(bundle, indent=2) + "\n")
    return bundle


def auto_bindable_owners(binding_plan, renderer_plan, linked_tube_diagnostic=False):
    active = renderer_plan.get("renderers", [])
    bindings = binding_plan.get("bindings", [])
    active_owners = [row.get("owner") for row in active]
    if len(active_owners) != len(set(active_owners)) or None in active_owners:
        raise ValueError("ACTIVE_RENDERER_OWNER_AMBIGUOUS")
    by_owner = {row.get("owner"): row for row in bindings}
    if len(by_owner) != len(bindings) or set(by_owner) != set(active_owners):
        raise ValueError("ACTIVE_RENDERER_BINDING_COVERAGE_MISMATCH")
    owners = [owner for owner in active_owners
              if by_owner[owner].get("state") == "HOST_BINDABLE_PHYSICAL_UNVERIFIED"
              and by_owner[owner].get("consumer") in ("MESH", "SPRITE")]
    if linked_tube_diagnostic:
        owners.extend(owner for owner in active_owners if owner not in owners
                      and by_owner[owner].get("consumer") == "RIBBON"
                      and by_owner[owner].get("reason_code")
                      == "RIBBON_TUBE_GEOMETRY_NOT_EXECUTED")
    omitted = [{"owner": owner, "reason_code": by_owner[owner].get("reason_code")}
               for owner in active_owners if owner not in owners]
    return owners, omitted


def replay_diagnostic(manifest_path, binding_plan, mesh_directory, output, layer_updates=None):
    """Replay an immutable OLD diagnostic recipe, never certify current lowering.

    Each resource must still have the exact archived bytes. No semantic operation
    is reinterpreted or promoted; ordinary stage() keeps all current guards.
    """
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if (manifest.get("schema") != "solum.vfx-imported-layer-execution-bundle/v1"
            or manifest.get("diagnostic_only") is not True
            or manifest.get("ready_for_capture") is not False):
        raise ValueError("REPLAY_REQUIRES_UNCERTIFIED_DIAGNOSTIC_BUNDLE")
    layers = manifest.get("layers", [])
    owners = [row["source_owner"] for row in layers]
    if not 2 <= len(layers) <= 8 or len(set(owners)) != len(owners):
        raise ValueError("REPLAY_LAYER_IDENTITY_INVALID")
    if layer_updates is not None:
        update_bytes = layer_updates.read_bytes()
        updates = json.loads(update_bytes)
        if (updates.get("schema") != manifest["schema"]
                or updates.get("diagnostic_only") is not True
                or updates.get("ready_for_capture") is not False):
            raise ValueError("REPLAY_UPDATES_NOT_DIAGNOSTIC")
        seen = set()
        for replacement in updates.get("layers", []):
            owner = replacement["source_owner"]
            if owner not in owners or owner in seen:
                raise ValueError("REPLAY_UPDATE_OWNER_INVALID")
            index = owners.index(owner)
            for key in ("layer_id", "consumer", "program", "mesh"):
                if replacement.get(key) != layers[index].get(key):
                    raise ValueError("REPLAY_UPDATE_RESOURCE_CHANGED:" + key)
            # New receipts spell out the two axes of the older shared wrap field.
            def sampler_axes(textures):
                return [{**row, "wrap_u": row.get("wrap_u", row.get("wrap")),
                         "wrap_v": row.get("wrap_v", row.get("wrap"))}
                        for row in textures]
            if sampler_axes(replacement["textures"]) != sampler_axes(layers[index]["textures"]):
                raise ValueError("REPLAY_UPDATE_RESOURCE_CHANGED:textures")
            layers[index] = replacement
            seen.add(owner)
        manifest["diagnostic_replay_inputs"] = [
            {"path": str(manifest_path), "sha256": digest(raw)},
            {"path": str(layer_updates), "sha256": digest(update_bytes)}]
        raw = (json.dumps(manifest, indent=2) + "\n").encode()
    bindings = binding_plan["bindings"]
    payloads = {}

    def collect(descriptor, source):
        asset = Path(descriptor["asset_path"])
        prefix = ("env", "p63", "vfx", "imported_layer")
        if asset.is_absolute() or ".." in asset.parts or asset.parts[:4] != prefix:
            raise ValueError("REPLAY_ASSET_PATH_INVALID")
        payload = source.read_bytes()
        if (len(payload) != descriptor["byte_length"]
                or digest(payload) != descriptor["sha256"]):
            raise ValueError("REPLAY_RESOURCE_BYTES_MISMATCH:" + str(source))
        if asset in payloads and payloads[asset] != payload:
            raise ValueError("REPLAY_ASSET_COLLISION")
        payloads[asset] = payload

    for layer in layers:
        if (layer.get("diagnostic_only") is not True
                or layer.get("ready_for_capture") is not False):
            raise ValueError("REPLAY_LAYER_NOT_DIAGNOSTIC")
        matches = [row for row in bindings if row["owner"] == layer["source_owner"]
                   and row["consumer"] == layer["consumer"]]
        if len(matches) != 1:
            raise ValueError("REPLAY_OWNER_NOT_UNIQUE")
        binding = matches[0]
        collect(layer["program"], Path(binding["program"]["path"]))
        for texture in layer["textures"]:
            matches = [row for row in binding["textures"]
                       if row["object"] == texture["object"]]
            if len(matches) != 1:
                raise ValueError("REPLAY_TEXTURE_IDENTITY_MISMATCH")
            collect(texture, Path(matches[0]["path"]))
        mesh = layer.get("mesh")
        if mesh is not None:
            matches = [path for path in mesh_directory.glob("*.mesh.json")
                       if mesh_identity(json.loads(path.read_text())) == mesh["source_object"]]
            if len(matches) != 1:
                raise ValueError("REPLAY_MESH_IDENTITY_MISMATCH")
            path = matches[0]
            collect(mesh, path.with_name(path.name.removesuffix(".mesh.json") + ".svxm3"))
    # All identity/hash checks precede output; retain exact archived manifest bytes.
    for asset, payload in payloads.items():
        target = output / "assets" / asset
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    root = output / "assets/env/p63/vfx/imported_layer"
    root.mkdir(parents=True, exist_ok=True)
    (root / "binding.json").write_bytes(raw)
    print("IMPORTED_REPLAY=OLD_DIAGNOSTIC_RECIPE CURRENT_TRANSLATION=NOT_TESTED"
          + " MANIFEST_SHA256=" + digest(raw) + " LAYERS=" + str(len(layers)))
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bindings", type=Path, required=True)
    parser.add_argument("--renderers", type=Path, required=True)
    parser.add_argument("--motion", type=Path, required=True)
    parser.add_argument("--mesh-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--owner")
    parser.add_argument("--owners", help="Comma-separated source owner identities for a bundle")
    parser.add_argument("--auto-bindable-diagnostic", action="store_true",
                        help="stage every bindable active renderer and report every omitted owner")
    parser.add_argument("--depth-subuv", action="store_true",
                        help="diagnostic native current-depth and bounded SubUV profile")
    parser.add_argument("--linked-tube-diagnostic", action="store_true",
                        help="opt-in source-linked Tube probe; never promotes full import")
    parser.add_argument("--actor-plan", type=Path,
                        help="typed Blueprint actor plan; requires explicit launch direction at runtime")
    parser.add_argument("--skill-blueprint", type=Path,
                        help="verified skill Blueprint graph for bounded source spawn direction")
    parser.add_argument("--actor-blueprint", type=Path,
                        help="verified actor Blueprint graph for typed lifecycle")
    parser.add_argument("--replay-diagnostic", type=Path,
                        help="replay exact archived diagnostic recipe, NOT current translation")
    parser.add_argument("--replay-layer-updates", type=Path,
                        help="replace whole matching layers with another archived diagnostic")
    args = parser.parse_args()
    if args.replay_layer_updates and not args.replay_diagnostic:
        raise ValueError("REPLAY_UPDATES_REQUIRE_ARCHIVED_BASE")
    if args.replay_diagnostic:
        if any((args.owner, args.owners, args.auto_bindable_diagnostic,
                args.actor_plan, args.skill_blueprint, args.actor_blueprint,
                args.linked_tube_diagnostic)):
            raise ValueError("REPLAY_CANNOT_REINTERPRET_ARCHIVED_RECIPE")
        replay_diagnostic(args.replay_diagnostic, json.loads(args.bindings.read_text()),
                          args.mesh_directory, args.output, args.replay_layer_updates)
        return
    if sum(bool(value) for value in
           (args.owner, args.owners, args.auto_bindable_diagnostic)) > 1:
        raise ValueError("OWNER_SELECTION_CONFLICT")
    if args.actor_plan and not (args.owners or args.auto_bindable_diagnostic):
        raise ValueError("ACTOR_PLAN_REQUIRES_BUNDLE")
    if args.skill_blueprint and not args.actor_plan:
        raise ValueError("SKILL_BLUEPRINT_REQUIRES_ACTOR_PLAN")
    if args.actor_blueprint and not args.skill_blueprint:
        raise ValueError("ACTOR_BLUEPRINT_REQUIRES_SKILL_SPAWN")
    inputs = (json.loads(args.bindings.read_text()),
              json.loads(args.renderers.read_text()), json.loads(args.motion.read_text()),
              args.mesh_directory, args.output)
    if args.owners or args.auto_bindable_diagnostic:
        omitted = []
        if args.auto_bindable_diagnostic:
            owners, omitted = auto_bindable_owners(
                inputs[0], inputs[1], args.linked_tube_diagnostic)
        else:
            owners = args.owners.split(",")
            selected = set(owners)
            by_owner = {row["owner"]: row for row in inputs[0]["bindings"]}
            omitted = [{"owner": row["owner"],
                        "reason_code": by_owner[row["owner"]].get("reason_code")
                            or "NOT_IN_SELECTED_DIAGNOSTIC_BATCH",
                        "physical_executed": False}
                       for row in inputs[1]["renderers"] if row["owner"] not in selected]
        manifest = stage_many(*inputs, owners, args.depth_subuv,
                              json.loads(args.actor_plan.read_text()) if args.actor_plan else None,
                              omitted,
                              json.loads(args.skill_blueprint.read_text())
                              if args.skill_blueprint else None,
                              json.loads(args.actor_blueprint.read_text())
                              if args.actor_blueprint else None,
                              args.linked_tube_diagnostic)
        print("IMPORTED_LAYER_BUNDLE_STAGE=PASS COUNT=" + str(len(manifest["layers"]))
              + " OMITTED_ACTIVE=" + str(len(omitted)))
    else:
        manifest = stage(*inputs, args.owner, depth_subuv=args.depth_subuv,
                         linked_tube_diagnostic=args.linked_tube_diagnostic)
        print("IMPORTED_LAYER_STAGE=PASS OWNER=" + manifest["source_owner"]
              + " CONSUMER=" + manifest["consumer"]
              + " VERTICES=" + str(manifest["mesh"]["vertex_count"]
                                   if manifest["mesh"] else 0))


if __name__ == "__main__":
    try:
        main()
    except StageBatchError as failure:
        print(json.dumps(failure.receipt,ensure_ascii=False))
        raise SystemExit(2)
