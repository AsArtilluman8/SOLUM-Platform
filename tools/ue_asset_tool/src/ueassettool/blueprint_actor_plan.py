"""Typed Blueprint component evidence for a VFX actor; not a Blueprint VM.

The UE package decoder owns source truth. This plan does not invent a launch
direction, an event order, or native defaults absent from serialized fields.
"""
from __future__ import annotations

import math
from typing import Any

from .map import quaternion_rotate, rotator_to_quaternion


UE51_COMPONENT_SOURCE_REVISION = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"


def _decal_volume(template: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """Source component size only, not scene pose or material readiness."""
    if template.get('class') != 'DecalComponent':
        return {'status':'NOT_APPLICABLE'}
    if (not str(source.get('engine','')).startswith('5.1.1-23901901')
            or source.get('file_version_ue4') != 522 or source.get('file_version_ue5') != 1008):
        return {'status':'UNASSESSED','reason':'DECAL_NATIVE_SIZE_VERSION_PROFILE_UNVERIFIED'}
    properties={p['name']:p for p in template.get('properties',[])}
    prop=properties.get('DecalSize')
    if prop is None:
        size=[128.,256.,256.];origin='UE51_NATIVE_CONSTRUCTOR'
    else:
        value=prop.get('value')
        if (prop.get('decode_status')!='decoded' or not isinstance(value,dict)
                or any(not _finite_number(value.get(k)) or value[k]<=0 for k in ('x','y','z'))):
            return {'status':'BLOCKED','reason':'SOURCE_DECAL_SIZE_UNVERIFIED_OR_DEGENERATE'}
        size=[float(value[k]) for k in ('x','y','z')];origin='SERIALIZED_COMPONENT'
    return {'status':'VERIFIED_SOURCE_VOLUME_ONLY','half_extent_cm':size,
            'renderer_local_half_extent_m':[size[1]*.01,size[2]*.01,size[0]*.01],
            'basis':'SOLUM_LOCAL_X_Y_Z_EQUALS_UE_Y_Z_MINUS_X',
            'size_origin':origin,'source_revision':UE51_COMPONENT_SOURCE_REVISION,
            'authority':'DecalComponent.cpp:UDecalComponent/Serialize;DecalComponent.h:GetTransformIncludingDecalSize',
            'native_header_sha256':'12feedfbcda73dcb5b9f9a218dc5598fca331db06e774fc1b281d6572e45e938',
            'current_scene_geometry_bound':False}


def _relative_pose(template: dict[str, Any], engine: str) -> dict[str, Any]:
    """Exact native-class relative TRS, never a guessed Actor spawn transform."""
    if (not engine.startswith("5.1.1-23901901") or template.get("class") not in
            ("SceneComponent", "NiagaraComponent", "DecalComponent")):
        return {"status": "UNASSESSED", "reason": "EXACT_NATIVE_CLASS_DEFAULT_PROFILE_UNAVAILABLE"}
    properties = {p["name"]: p for p in template.get("properties", [])}
    defaults = []

    def vector(name: str, keys: tuple[str, str, str], default: list[float]) -> list[float]:
        if name not in properties:
            defaults.append(name)
            return default
        prop = properties[name]
        value = prop.get("value")
        if (prop.get("decode_status") != "decoded" or not isinstance(value, dict)
                or any(not _finite_number(value.get(k)) for k in keys)):
            raise ValueError("SOURCE_RELATIVE_POSE_FIELD_UNVERIFIED:" + name)
        return [float(value[k]) for k in keys]

    try:
        position = vector("RelativeLocation", ("x", "y", "z"), [0., 0., 0.])
        rotation = vector("RelativeRotation", ("pitch", "yaw", "roll"), [0., 0., 0.])
        scale = vector("RelativeScale3D", ("x", "y", "z"), [1., 1., 1.])
        for flag in ("bAbsoluteLocation", "bAbsoluteRotation", "bAbsoluteScale"):
            if flag in properties and (properties[flag].get("decode_status") != "decoded"
                                       or properties[flag].get("value") is not False):
                raise ValueError("SOURCE_ABSOLUTE_COMPONENT_REQUIRES_SEPARATE_BINDING:" + flag)
        quaternion = rotator_to_quaternion(rotation)
        # Change BOTH bases, C*R*S*C^-1. Keeping UE quaternion while only
        # remapping translation would give the wrong projection/orientation.
        matrix = []
        for axis in ([0., scale[1], 0.], [0., 0., scale[2]], [-scale[0], 0., 0.]):
            x, y, z = quaternion_rotate(quaternion, axis)
            matrix.extend([y, z, -x, 0.])
        matrix.extend([position[1] * .01, position[2] * .01, -position[0] * .01, 1.])
    except ValueError as exc:
        return {"status": "BLOCKED", "reason": str(exc)}
    return {"status": "VERIFIED_SOURCE_RELATIVE_ONLY", "translation_cm": position,
            "rotation_degrees": rotation, "scale": scale,
            "renderer_column_major": matrix, "native_default_fields": defaults,
            "source_revision": UE51_COMPONENT_SOURCE_REVISION,
            "authority": "Components/SceneComponent.cpp:USceneComponent; UObject zero initialization",
            "world_pose_verified": False}


def _values(row: dict[str, Any]) -> dict[str, Any]:
    return {p["name"]: p.get("value") for p in row.get("properties", [])
            if p.get("decode_status") == "decoded"}


def _finite_number(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _construction(contract: dict[str, Any], components: list[dict[str, Any]]) -> dict[str, Any]:
    """Retain SCS order/identity, without granting pose or world registration proof.

    USCS_Node::ExecuteNodeOnActor visits ChildNodes in stored order, publishes
    InternalVariableName and passes the parent's scene component to its children.
    A flat template list cannot substitute for that contract.
    """
    exports = contract.get("exports", [])
    scripts = [row for row in exports if row.get("class") == "SimpleConstructionScript"]
    if not scripts:
        return {"status": "UNASSESSED", "reason": "SCS_SOURCE_NOT_EXPORTED",
                "roots": [], "registration_order": [], "blockers": []}
    errors: list[str] = []
    nodes = {row["object"]: row for row in exports if row.get("class") == "SCS_Node"}
    by_index = {row.get("export_index"): row for row in exports}
    templates = {row["node"]: row for row in components}
    if len(scripts) != 1:
        errors.append("SCS_SCRIPT_AMBIGUOUS")
    script = scripts[0]

    def refs(value: Any, reason: str) -> list[str]:
        if (not isinstance(value, dict) or not isinstance(value.get("items"), list)
                or value.get("count") != len(value["items"])):
            errors.append(reason)
            return []
        result = []
        for ref in value["items"]:
            row = by_index.get(ref.get("package_index")) if isinstance(ref, dict) else None
            if (row is None or row.get("class") != "SCS_Node"
                    or row.get("object") != ref.get("object")):
                errors.append(reason)
            else:
                result.append(row["object"])
        if len(set(result)) != len(result):
            errors.append("SCS_NODE_REFERENCE_DUPLICATE")
        return result

    fields = _values(script)
    roots = refs(fields.get("RootNodes"), "SCS_ROOT_REFERENCE_INVALID")
    declared = refs(fields.get("AllNodes"), "SCS_ALL_NODES_REFERENCE_INVALID")
    if script.get("truth_status") not in ("VERIFIED", "RAW_VERIFIED"):
        errors.append("SCS_SCRIPT_UNVERIFIED")
    children: dict[str, list[str]] = {}
    for path, node in nodes.items():
        values = _values(node)
        if node.get("truth_status") not in ("VERIFIED", "RAW_VERIFIED"):
            errors.append("SCS_NODE_UNVERIFIED")
        # Omitted TArray is empty; no component pose/native class defaults inferred.
        children[path] = refs(values["ChildNodes"], "SCS_CHILD_REFERENCE_INVALID") if "ChildNodes" in values else []
        if any(p.get("name") == "ChildNodes" and p.get("decode_status") != "decoded"
               for p in node.get("properties", [])):
            errors.append("SCS_CHILD_REFERENCE_UNDECODED")
        component = templates.get(path)
        if component is None:
            errors.append("SCS_NODE_COMPONENT_UNBOUND")
            continue
        component["member_name"] = values.get("InternalVariableName")
        component["member_guid"] = values.get("VariableGuid")
        component["native_class"] = (values.get("ComponentClass") or {}).get("object")
        component["child_nodes"] = children[path]
        component["parent_node"] = None
        if not component["member_name"] or not component["member_guid"]:
            errors.append("SCS_COMPONENT_MEMBER_IDENTITY_MISSING")
        if values.get("ParentComponentOrVariableName") not in (None, "None", ""):
            errors.append("SCS_EXTERNAL_PARENT_REQUIRES_CURRENT_BINDING")
        component["attach_socket"] = values.get("AttachToName")
        if component["attach_socket"] not in (None, "None", ""):
            errors.append("SCS_SOCKET_REQUIRES_CURRENT_BINDING")
    parents: dict[str, str] = {}
    for parent, members in children.items():
        for child in members:
            if child in parents:
                errors.append("SCS_MULTIPLE_PARENTS")
            parents[child] = parent
            if child in templates:
                templates[child]["parent_node"] = parent
    order: list[str] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(path: str) -> None:
        if path in visiting:
            errors.append("SCS_HIERARCHY_CYCLE")
            return
        if path in visited:
            return
        visiting.add(path)
        order.append(path)
        for child in children.get(path, []):
            visit(child)
        visiting.remove(path)
        visited.add(path)

    for root in roots:
        if root in parents:
            errors.append("SCS_ROOT_HAS_PARENT")
        visit(root)
    if set(declared) != set(nodes) or visited != set(declared):
        errors.append("SCS_UNREACHABLE_OR_UNDECLARED_NODE")
    return {"status": "BLOCKED" if errors else "VERIFIED_TOPOLOGY_ONLY",
            "roots": roots, "registration_order": order,
            "source_script": script.get("object"), "blockers": sorted(set(errors)),
            "runtime_registered": False, "world_poses_verified": False}


def plan_vfx_actor(contract: dict[str, Any]) -> dict[str, Any]:
    """Join actual SCS templates by export index and retain exact execution gaps."""
    if contract.get("schema") != "ueassettool.blueprint-contract/v1":
        raise ValueError("BLUEPRINT_ACTOR_CONTRACT_SCHEMA_UNSUPPORTED")
    by_index = {row.get("export_index"): row for row in contract.get("exports", [])}
    components: list[dict[str, Any]] = []
    blockers: list[str] = []
    for ref in contract.get("component_templates", []):
        if ref.get("status") != "VERIFIED":
            blockers.append(ref.get("reason") or "SCS_COMPONENT_TEMPLATE_UNVERIFIED")
            continue
        template = by_index.get(ref["template_export_index"])
        if template is None or template.get("object") != ref["template_object"]:
            blockers.append("SCS_COMPONENT_TEMPLATE_NOT_EXPORTED")
            continue
        if template.get("truth_status") not in ("VERIFIED", "RAW_VERIFIED"):
            blockers.append("SCS_COMPONENT_TEMPLATE_NOT_DECODED")
            continue
        components.append({"node": ref["node"], "template": template["object"],
                           "class": template["class"], "properties": _values(template),
                           "decal_volume": _decal_volume(template,contract.get('source') or {}),
                           "relative_pose": _relative_pose(template, str((contract.get("source") or {}).get("engine", ""))),
                           "source_export_index": template["export_index"],
                           "source_truth": template["truth_status"]})
    construction = _construction(contract, components)
    blockers.extend(construction["blockers"])
    niagara = [c for c in components if c["class"] == "NiagaraComponent"]
    movement = [c for c in components if c["class"] == "ProjectileMovementComponent"]
    if len(niagara) == 0 and not any(c["class"] == "DecalComponent" for c in components):
        blockers.append("VFX_OUTPUT_COMPONENT_ABSENT")
    elif any(not isinstance(c["properties"].get("Asset"), dict)
             or not c["properties"]["Asset"].get("object") for c in niagara):
        blockers.append("NIAGARA_COMPONENT_ASSET_UNVERIFIED")
    if len(movement) > 1:
        blockers.append("PROJECTILE_MOVEMENT_COMPONENT_AMBIGUOUS")
    movement_contract = None
    if len(movement) == 1:
        fields = movement[0]["properties"]
        required = ("InitialSpeed", "ProjectileGravityScale", "bRotationFollowsVelocity")
        missing = [name for name in required if name not in fields]
        if missing:
            blockers.append("PROJECTILE_MOVEMENT_NATIVE_DEFAULT_UNVERIFIED:" + ",".join(missing))
        elif (not _finite_number(fields["InitialSpeed"])
              or not _finite_number(fields["ProjectileGravityScale"])
              or not isinstance(fields["bRotationFollowsVelocity"], bool)):
            blockers.append("PROJECTILE_MOVEMENT_FIELDS_INVALID")
        else:
            movement_contract = {
                "component_template": movement[0]["template"],
                "initial_speed_cm_s": fields["InitialSpeed"],
                "gravity_scale": fields["ProjectileGravityScale"],
                "rotation_follows_velocity": fields["bRotationFollowsVelocity"],
                "semantic_status": "SERIALIZED_COMPONENT_FIELDS_ONLY",
            }
    return {
        "schema": "solum.vfx-blueprint-actor-plan/v1",
        "status": "BINDING_IR_ONLY" if not blockers else "BLOCKED",
        "source": contract.get("source"),
        "components": components,
        "construction": construction,
        "niagara_assets": [c["properties"]["Asset"]["object"] for c in niagara
                           if isinstance(c["properties"].get("Asset"), dict)
                           and c["properties"]["Asset"].get("object")],
        "projectile_movement": movement_contract,
        "execution_obligations": ["SPAWN_TRANSFORM_AND_DIRECTION", "BLUEPRINT_EVENT_ORDER",
                                  "CONSTRUCTION_OVERRIDES", "LIFETIME_AND_COLLISION"],
        "blockers": sorted(set(blockers)),
        "physical_executed": False,
        "visual_parity": "UNKNOWN",
    }
