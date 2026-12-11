"""Active Niagara renderer ownership: exact source resources to one SOLUM output path.

This is an importer checkpoint, not a new renderer or a capture certificate.
Unknown engine assets and bindings remain visible blockers rather than guessed colors.
"""
import json
import copy
from pathlib import Path
from collections import defaultdict

from .errors import UEAssetError
from .material_kernel import filament_source, filament_adaptation_blockers
from .material_plan import source_matches_mount_reference


RENDERERS = {
    "NiagaraMeshRendererProperties": "MESH",
    "NiagaraSpriteRendererProperties": "SPRITE",
    "NiagaraRibbonRendererProperties": "RIBBON",
    "NiagaraLightRendererProperties": "LIGHT",
    "NiagaraComponentRendererProperties": "COMPONENT",
}


def _material_identity(row, candidate_references, mount_roots=None):
    path = row.get("instance") or row.get("material")
    if not path:
        return None
    document = json.loads(Path(path).read_text())
    if row.get("instance"):
        records = document.get("material_instances", [])
        identity = records[0].get("object") if len(records) == 1 else None
        if isinstance(identity, str) and identity.startswith("/Game/"):
            return identity
        matches = [ref for ref in candidate_references
                   if source_matches_mount_reference(document, ref, mount_roots)]
        return matches[0] if len(matches) == 1 else None
    roots = [r for r in document.get("roots", []) if r.get("class") == "Material"]
    if len(roots) == 1:
        identity = roots[0].get("object")
        if isinstance(identity, str) and identity.startswith("/Game/"):
            return identity
        # Loaded Editor graphs have exact package/object authority even for
        # plugin mounts. Their source path is JSON, not a uasset mount path.
        source=document.get('source',{})
        if (source.get('authority')=='LOADED_EDITOR_GRAPH_NOT_ORIGINAL_PACKAGE_BYTES'
                and identity in candidate_references
                and source.get('package')==identity.rsplit('.',1)[0]):
            import hashlib
            if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest()!=source['sha256']:
                return None
            for field in ('collection','execution_receipt'):
                if hashlib.sha256(Path(source[field]).read_bytes()).hexdigest()!=source[field+'_sha256']:
                    return None
            return identity
        matches = [ref for ref in candidate_references
                   if source_matches_mount_reference(document, ref, mount_roots)]
        return matches[0] if len(matches) == 1 else None
    return None


def _host_adapter(kernel, scene_depth_contract=None, material_stream_contract=None, source_world_contract=None):
    blockers = filament_adaptation_blockers(kernel, scene_depth_contract=scene_depth_contract,
                                            material_stream_contract=material_stream_contract,
                                            source_world_contract=source_world_contract)
    if blockers:
        return blockers
    contract = kernel.get("material_contract") or {}
    try:
        filament_source(kernel, blend=contract["blend"],
                        mask_threshold=contract.get("mask_threshold") if contract["blend"] == "masked" else None,
                        two_sided=contract["two_sided"], shading=contract["shading"],
                        scene_depth_contract=scene_depth_contract,material_stream_contract=material_stream_contract,
                        source_world_contract=source_world_contract)
    except UEAssetError as exc:
        return [str(exc)]
    return []


def plan_renderers(source, kernels, scene_depth_contract=None, mount_roots=None,
                   source_material_bundle=None, source_world_contract=None):
    """Certify active topology, never infer renderer type or a missing material."""
    active = source.get("renderers", [])
    coverage = source.get("coverage", {})
    if not isinstance(active, list) or coverage.get("renderer_count") != len(active):
        raise UEAssetError("RENDERER_PLAN_ACTIVE_COUNT_MISMATCH")
    handles_verified = coverage.get("active_emitter_handle_status") == "VERIFIED"
    classes = {d.get("object"): d.get("class") for d in source.get("game_dependencies", [])}
    material_references = [ref for ref, kind in classes.items()
                           if kind in ("Material", "MaterialInstanceConstant")]
    material_references.extend(
        row["material"]["object"] for row in active
        if isinstance(row.get("material"), dict)
        and isinstance(row["material"].get("object"), str))
    material_references.extend(row["material"] for row in
                               source.get("mesh_material_slots", [])
                               if row.get("status") == "VERIFIED_SINGLE_SLOT")
    material_references = sorted(set(material_references))
    known = {}
    for item in kernels:
        identity = _material_identity(item, material_references, mount_roots)
        if identity:
            if identity in known:
                raise UEAssetError("RENDERER_PLAN_DUPLICATE_MATERIAL_IDENTITY:" + identity)
            known[identity] = item["kernel"]
    rows = []
    source_materials={}
    for row in (source_material_bundle or {}).get('rows',[]):
        record=row.get('source_renderer_material')
        if record is None:continue
        owner=record['source_renderer'].replace(':','.',1)
        if owner in source_materials:raise UEAssetError('SOURCE_MATERIAL_RENDERER_DUPLICATE')
        source_materials[owner]=record
    mesh_slots = {row["owner"]: row for row in source.get("mesh_material_slots", [])
                  if isinstance(row.get("owner"), str)}
    for renderer in active:
        identity = renderer.get("object")
        kind = RENDERERS.get(renderer.get("class"))
        source_material=source_materials.get(identity.replace(':','.',1)) if isinstance(identity,str) else None
        stream_contract=source_material.get('stream_contract') if source_material else None
        references = renderer.get("references", [])
        declared = renderer.get("material")
        declared = declared.get("object") if isinstance(declared, dict) else None
        candidates = [r for r in references if classes.get(r) in ("Material", "MaterialInstanceConstant")]
        errors = []
        if not handles_verified:
            errors.append("ACTIVE_EMITTER_HANDLES_UNVERIFIED")
        if not identity or kind is None or renderer.get("truth_status") != "VERIFIED":
            errors.append("RENDERER_TYPE_OR_DECODE_UNVERIFIED")
        if len(candidates) > 1:
            errors.append("MULTIPLE_SOURCE_MATERIALS")
        if declared and candidates and declared not in candidates:
            errors.append("SERIALIZED_MATERIAL_CONFLICT")
        material = declared or (candidates[0] if len(candidates) == 1 else None)
        mesh = [r for r in references if classes.get(r) == "StaticMesh"]
        if kind == "MESH" and len(mesh) != 1:
            errors.append("MESH_RESOURCE_NOT_UNIQUE")
        slot = mesh_slots.get(identity)
        if kind == "MESH" and material is None and slot is not None:
            if (slot.get("status") == "VERIFIED_SINGLE_SLOT"
                    and len(mesh) == 1 and slot.get("mesh") == mesh[0]):
                material = slot["material"]
            else:
                errors.append(slot.get("reason_code") or "MESH_SLOT_MATERIAL_UNVERIFIED")
        if kind not in ("LIGHT", "COMPONENT") and not material:
            errors.append("RENDERER_MATERIAL_UNKNOWN")
        kernel = known.get(material)
        if kind == "COMPONENT":
            # ComponentRenderer instantiates its selected component template,
            # which may be a camera source, light, mesh or another world owner.
            # It is not an ordinary raster material consumer. A material kernel
            # alone cannot certify that component or its particle-property writes.
            adapter_blockers = ["CURRENT_COMPONENT_RENDERER_EXECUTOR_REQUIRED"]
        elif material and kernel is None:
            adapter_blockers = (["ENGINE_MATERIAL_CONTRACT_REQUIRED"]
                                if material.startswith(("/Niagara/", "/Engine/"))
                                else ["MATERIAL_PLAN_MISSING"])
        elif kernel is not None:
            adapter_blockers = _host_adapter(kernel, scene_depth_contract=scene_depth_contract,
                                            material_stream_contract=stream_contract,
                                            source_world_contract=source_world_contract)
        else:
            adapter_blockers = [] if kind == "LIGHT" else ["MATERIAL_UNKNOWN"]
        if source_material and stream_contract == "SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1" and kind not in ("MESH","SPRITE"):
            adapter_blockers.append("SOURCE_MATERIAL_STREAM_RENDERER_KIND_MISMATCH")
        if source_material and kind == "SPRITE" and kernel and "meshColor" in kernel.get('required_inputs',[]):
            adapter_blockers.append("SOURCE_SPRITE_MESH_COLOR_CONSUMER_UNSUPPORTED")
        adapter = (adapter_blockers[0] if adapter_blockers else
                   "NOT_APPLICABLE" if kind == "LIGHT" else "HOST_ADAPTER_AVAILABLE_PHYSICAL_UNVERIFIED")
        errors.extend(adapter_blockers)
        ribbon_bindings = renderer.get("ribbon_serialized_bindings") or {}
        ribbon_shape = ribbon_bindings.get("Shape") if kind == "RIBBON" else None
        if ribbon_shape == "ENiagaraRibbonShapeMode::Tube":
            # Existing SOLUM start->current ribbon and multi-plane profile are not
            # source particle-linked UE Tube geometry. Keep that exact physical gap.
            errors.append("RIBBON_TUBE_GEOMETRY_NOT_EXECUTED")
        rows.append({"owner": identity, "kind": kind or "UNKNOWN",
                     "source_renderer_material": copy.deepcopy(source_material),
                     "material": material,
                     "material_origin": ("SERIALIZED_RENDERER" if declared or candidates
                                         else "VERIFIED_MESH_SINGLE_SLOT" if material and slot
                                         else "UNKNOWN"),
                     "material_kernel_status": kernel.get("status") if kernel else None,
                     "sub_image_size": renderer.get("sub_image_size"),
                     "sub_image_blend": renderer.get("sub_image_blend"),
                     "input_obligations": kernel.get("required_inputs", []) if kernel else [],
                     "host_adapter": adapter, "adapter_blockers": adapter_blockers,
                     "mesh": mesh[0] if len(mesh) == 1 else None,
                     "source_references": references,
                     "component_template_references": list(references) if kind == "COMPONENT" else [],
                     "component_serialized_bindings": copy.deepcopy(renderer.get("component_serialized_bindings"))
                         if kind == "COMPONENT" else None,
                     "ribbon_source_shape": ribbon_shape,
                     "mesh_serialized_bindings": copy.deepcopy(renderer.get("mesh_serialized_bindings"))
                         if kind == "MESH" else None,
                     "ribbon_serialized_bindings": ribbon_bindings if kind == "RIBBON" else None,
                     "physical_executor": "UNVERIFIED", "blockers": list(dict.fromkeys(errors))})
    groups = defaultdict(list)
    for row in rows:
        for reason in row["blockers"]:
            groups[reason].append(row["owner"])
    missing_capabilities = [
        {"reason_code": reason, "affected_renderer_count": len(owners),
         "affected_renderers": owners, "scope": "ACTIVE_RENDERERS"}
        for reason, owners in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    ]
    return {"schema": "solum.vfx-active-renderer-plan/v1", "status": "BLOCKED",
            "active_handle_status": coverage.get("active_emitter_handle_status"),
            "active_renderer_count": len(rows), "renderers": rows,
            "missing_capabilities": missing_capabilities,
            "ready_for_capture": False, "physical_executed": False,
            "first_blocker": next((item["blockers"][0] for item in rows if item["blockers"]),
                                  "PHYSICAL_EXECUTOR_UNVERIFIED")}
