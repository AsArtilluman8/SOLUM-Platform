#!/usr/bin/env python3
"""Native StaticMesh identity/slot/section source binding; no payload/RHI parity."""
import hashlib
import json
from pathlib import Path
import re

import ue_stage2_mesh_sprite_class_audit as owner
from ue_stage2_status_ready import publish_version_proof, version_rule_proven

VERSION, COMMIT = owner.VERSION, owner.COMMIT
CLS = "/Script/Niagara.NiagaraMeshRendererProperties"


def native_meshes(data, cache):
    acquisition = data["stage2_material_variant_acquisition"]
    manifest = json.loads((cache / "manifest.json").read_text())
    if (manifest["archive_sha256"] != acquisition["archive_sha256"] or
            manifest["plugin_preflight_identity"] != "VERIFIED" or manifest["targets_identity"] != "VERIFIED" or
            acquisition["plugin_preflight_identity"] != "VERIFIED" or acquisition["targets_preflight_identity"] != "VERIFIED" or
            acquisition["status"] != "COMPLETE_VALIDATED_NATIVE_ACQUISITION" or acquisition["editor_exit"] != 0 or
            type(acquisition["source_reference_hashes_verified"]) is not int or acquisition["source_reference_hashes_verified"] <= 0):
        raise ValueError("MESH_RESOURCE_NATIVE_ACQUISITION_IDENTITY_CHANGED")
    result = {}
    for entry in manifest["files"]:
        name = entry["file"]
        if not name.startswith("mesh_sections/"):
            continue
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("MESH_RESOURCE_UNSAFE_NATIVE_PATH")
        raw = (cache / path).read_bytes()
        if len(raw) != entry["bytes"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError("MESH_RESOURCE_NATIVE_SNAPSHOT_HASH_CHANGED")
        doc = json.loads(raw)
        if (doc["schema"] != "SOLUM_NATIVE_MESH_SECTIONS_V1" or doc["status"] != "NATIVE_MESH_SECTIONS_CAPTURED"
                or doc["path"] in result or not doc["lods"]):
            raise ValueError("MESH_RESOURCE_NATIVE_SNAPSHOT_SCHEMA_CHANGED")
        for lod in doc["lods"]:
            for section in lod["sections"]:
                index = section["material_index"]
                if (type(index) is not int or not section["material_index_valid"] or
                        not 0 <= index < len(doc["static_material_slots"]) or
                        any(type(section[x]) is not int or section[x] < 0 for x in
                            ("first_index", "triangles", "min_vertex", "max_vertex"))):
                    raise ValueError("MESH_RESOURCE_NATIVE_SECTION_INVALID")
        result[doc["path"]] = {"snapshot": doc, "member": entry["member"], "sha256": entry["sha256"]}
    if len(result) != acquisition["mesh_section_count"]:
        raise ValueError("MESH_RESOURCE_NATIVE_SCOPE_CHANGED")
    return result


def selected_meshes(data, roots):
    result = {}
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        raw_entries = [(r["path"], (e, r)) for e in roots[effect["asset_path"]]["emitters"] for r in e["renderers"]]
        raw_lookup = dict(raw_entries)
        if len(raw_lookup) != len(raw_entries):
            raise ValueError("MESH_RESOURCE_RAW_DUPLICATE_RENDERER")
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                properties = renderer["source_properties"]
                if not emitter["enabled"] or properties.get("bIsEnabled") != "True" or renderer["class"] != CLS:
                    continue
                if renderer["path"] not in raw_lookup:
                    raise ValueError("MESH_RESOURCE_RAW_RENDERER_MISSING")
                owner.verify_raw_consumer(effect, emitter, renderer, *raw_lookup[renderer["path"]])
                typed = owner.policy.validate_single_static_mesh(properties["Meshes"], renderer["path"])
                path = re.fullmatch(r"/Script/Engine.StaticMesh'\"(/[^\"]+)\"'", typed).group(1)
                declared = [r for r in effect["renderer_resource_requirements"] if
                            r["renderer"] == renderer["path"] and r["emitter"] == emitter["instance"]]
                if len(declared) != 1 or path not in declared[0]["resources"]:
                    raise ValueError("MESH_RESOURCE_DECLARED_CURRENT_SLOT_MISMATCH")
                result.setdefault(path, []).append({"effect": effect["asset_path"], "renderer": renderer["path"],
                    "emitter": emitter["instance"], "source_mesh_index": 0, "mesh_entry": properties["Meshes"],
                    "b_override_materials": properties["bOverrideMaterials"], "overrides": properties["OverrideMaterials"]})
    return result


def build_proof(data, cache, native_cache, roots, raw_refs):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or not raw_refs:
        raise ValueError("MESH_RESOURCE_SOURCE_IDENTITY_REQUIRED")
    owner.verify_sources(cache)
    properties_source = (cache / owner.SOURCE_DIR / "NiagaraMeshRendererProperties.cpp").read_text()
    for text in ("if (UserParamBinding.Parameter.IsValid() && Emitter)", "if (TestMesh && TestMesh->GetRenderData())",
                 "if (!FoundMesh && Mesh && Mesh->GetRenderData())", "FMath::Min(OverrideMaterials.Num(), OutMaterials.Num())"):
        if text not in properties_source:
            raise ValueError("MESH_RESOURCE_RESOLVE_SOURCE_CHANGED")
    meshes = native_meshes(data, native_cache)
    selected = selected_meshes(data, roots)
    items = data["stage2_active_dependency_worklist"]["items"]
    mesh_property = "RENDERER_PROPERTY::" + CLS + "::Meshes"
    if not version_rule_proven(items[mesh_property]["control"]["version_proofs"][VERSION]):
        raise ValueError("MESH_RESOURCE_CURRENT_ENTRY_DEFAULTS_NOT_PROVEN")
    refs = [str(owner.SOURCE_DIR/n)+"@"+COMMIT+"#sha256="+s for n,s in owner.FILES.items()] + list(raw_refs)
    required, missing = [], []
    effect_scope = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION}
    for path, consumers in sorted(selected.items()):
        key = "RENDERER_RESOURCE::" + path
        if key not in items or VERSION not in items[key]["source_versions"]:
            raise ValueError("MESH_RESOURCE_REQUIREMENT_MISSING:" + path)
        expected = set(items[key]["effect_refs"]) & effect_scope
        if {r["effect"] for r in consumers} != expected:
            # Component/non-Mesh consumer source ownership must be closed separately.
            missing.append({"key": key, "reason": "NON_MESH_CONSUMER_REQUIRES_OWN_SOURCE_OWNER"})
            continue
        if path not in meshes:
            missing.append({"key": key, "reason": "EXACT_NATIVE_RENDERDATA_SNAPSHOT_MISSING"})
            continue
        receipt = meshes[path]
        rule = {
            "inputs": "Exact UStaticMesh explicit object path in one selected Meshes entry, bound emitter/current parameter store and mesh RenderData; native material slots and perLODsections",
            "defaults_overrides": "Current Meshes single-entry default UserParamBinding has NAME_None (independently proven Meshes property), so selected explicit path used only when object and GetRenderData nonnull. No proxy replacement. Native captured slots/sections retained",
            "branch": "Generic ResolveStaticMesh accepts valid User bound UStaticMesh with RenderData first, else explicit Mesh with RenderData, else null. Selected unnamed user binding bypasses first path. Missing resource suppresses resolved mesh rather than substitutes source geometry",
            "ordering": "Resolve object/RenderData→Initialize mesh metadata/materials→store SourceMeshIndex and minLOD→frame GetCurrentFirstLODIdx(minLOD)→validLOD or INDEX_NONE→section material remap→nonzero section draw. Runtime LOD not assumed0",
            "time": "Resource metadata prepared at renderer initialization; current/minLOD/streaming and live resource lifetime are external at draw. Native receipt is Editor snapshot only, not every future frame/cooked target",
            "units": "Slot/LOD/section/vertex/index counts integer; source first_index and triangles retain exact indexed section ranges. MeshEntry scale/rotation/pivot and particle transforms have independent units/space contracts",
            "space": "Source mesh-local indexed geometry; native resource binding does not bake actor/particle/current view transforms. World/local current and previous transforms remain renderer owners",
            "rng": "Resource resolution and section selection introduce no random calls",
            "state": "Native RenderData pointer/minLOD/material-remap table held by renderer; captured object slots/sections fixed evidence, not full cooked buffers/RHI lifetime. SOURCE remains original resource",
            "outputs": "Source resource path/type/current mesh-slot selection and native perLODmaterial-section binding. NOT vertex payload equality, cooked RHI readiness, rendered pixels or SOLUM mesh executor parity",
            "side_effects": "Prepare renderer-owned metadata/material remap; native base material usage fallback and per-view section draws under separate contracts. No mesh mutation or world state changes",
            "resource_binding": "Actual explicit UObject path " + path + "; native snapshot SHA " + receipt["sha256"] + ". Section materialIndex→GetMaterial/fallback/override(user then ExplicitMat then source)→BaseMaterial remap; direct match or MID parent match. Section0triangle/nullmaterial skipped; remap bounds fallbackDefaultSurface",
            "typed_external_inputs": "Actual UStaticMesh UObject/RenderData readiness/currentFirstLOD/minLOD, native index/position/tangent/color buffers, platform/cooked build settings, material resources/overrides and actual particle/view state. Available SourceMeshDescription GLB does not certify native RenderData equality",
            "selected_consumers": consumers, "native_snapshot": receipt["snapshot"],
            "payload_limit": "SOURCE_GLBS_NOT_COOKED_NATIVE_PAYLOAD_PARITY",
        }
        publish_version_proof(data, key, VERSION, rule,
                              refs+["NATIVE_MESH_SNAPSHOT:"+receipt["member"]+":sha256="+receipt["sha256"]],
                              ["test_ue_stage2_mesh_resource_contract.py:source_current_native_join_and_negatives"],
                              "ue_stage2_mesh_resource_binding_v1")
        required.append(key)
    return {"status": "SOURCE_BINDING_CANDIDATE_NOT_PAYLOAD_EXECUTION", "keys": required,
            "required_links": sum(len(set(items[k]["effect_refs"]) & effect_scope) for k in required), "missing": missing}
