"""UE 5.1.1 Niagara content inventory and conservative donor coverage.

The official GitDependencies manifest certifies *identity*, not module behavior.
No row is promoted to an executable adaptation from a matching asset name.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import xml.etree.ElementTree as ET


UE_REF = "5.1.1-release"
UE_COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
GITDEPS_BLOB = "3b57b7c46e7289dc22eca9a3fb49ebce7e54f8b3"
GITDEPS_RELEASE_ASSET_ID = 107273900
GITDEPS_RELEASE_SHA256 = "4608125e7355b4242b710434b6b444e7131d6fa5efa1dc4668ad93f95ca538b5"
CONTENT_PREFIX = "Engine/Plugins/FX/Niagara/Content/"
CPP_SOURCE_OWNERS = [
    {"path": "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraRibbonRendererProperties.cpp",
     "git_blob_sha1": "eaef31cc11f816aa3c0e2f4acdb5ffa43195c6c9", "size": 26578,
     "role": "ribbon defaults, attribute bindings, link-order fallback"},
    {"path": "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraRendererRibbons.cpp",
     "git_blob_sha1": "21a9123df4238d676989acbd774644da5a0f37a1", "size": 126181,
     "role": "ribbon grouping, sorting, geometry generation"},
    {"path": "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraEmitterInstance.cpp",
     "git_blob_sha1": "5f843a6277fe6c1b80102725b9348d52d328f184", "size": 85574,
     "role": "emitter execution and lifecycle; semantics not yet audited"},
    {"path": "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceColorCurve.cpp",
     "git_blob_sha1": "b1e667b76e50d27c2b2946a31933be782dc553e7", "size": 13910,
     "role": "color-curve data interface; semantics not yet audited"},
]


def read_official_content_manifest(stream):
    """Stream the 26 MB official XML without retaining unrelated dependencies."""
    content = {}
    root_seen = False
    for _, node in ET.iterparse(stream, events=("start",)):
        if not root_seen:
            if node.tag != "DependencyManifest":
                raise ValueError("NIAGARA_MANIFEST_WRONG_ROOT")
            root_seen = True
        if node.tag != "File":
            continue
        path, digest = node.attrib.get("Name", ""), node.attrib.get("Hash", "")
        if path.startswith(CONTENT_PREFIX) and path.lower().endswith(".uasset"):
            if len(digest) != 40 or any(c not in "0123456789abcdefABCDEF" for c in digest):
                raise ValueError("NIAGARA_MANIFEST_BAD_HASH:" + path)
            if path in content:
                raise ValueError("NIAGARA_MANIFEST_DUPLICATE:" + path)
            content[path] = digest.lower()
        node.clear()
    if not root_seen or not content:
        raise ValueError("NIAGARA_MANIFEST_EMPTY")
    return content


def read_selected_dependency_metadata(stream, paths, source_version=None, *, content_prefix=CONTENT_PREFIX):
    """Locate exact UE pack metadata for a small set of official content files.

    GitDependencies File.Hash maps to Blob.Hash; Blob.PackHash maps to Pack.Hash.
    This does not download a pack or claim to decode a Niagara module.
    """
    wanted = set(paths)
    if content_prefix not in (CONTENT_PREFIX, "Engine/Content/Functions/"):
        raise ValueError("NIAGARA_DEPENDENCY_CONTENT_SCOPE_INVALID")
    if not wanted or len(wanted) > 32 or any(not p.startswith(content_prefix) for p in wanted):
        raise ValueError("NIAGARA_DEPENDENCY_SELECTION_INVALID")
    files, blobs, packs = {}, {}, {}
    base_url = None
    for _, node in ET.iterparse(stream, events=("start",)):
        if node.tag == "DependencyManifest":
            base_url = node.attrib.get("BaseUrl")
        elif node.tag == "File" and node.attrib.get("Name") in wanted:
            files[node.attrib["Name"]] = node.attrib.get("Hash")
        elif node.tag == "Blob":
            digest = node.attrib.get("Hash")
            # Retain all blob locations until selected file hashes are known;
            # manifests normally list Files before Blobs, but do not rely on it.
            blobs[digest] = {"hash": digest, "size": int(node.attrib.get("Size", "0")),
                             "pack_hash": node.attrib.get("PackHash"),
                             "pack_offset": int(node.attrib.get("PackOffset", "-1"))}
        elif node.tag == "Pack":
            digest = node.attrib.get("Hash")
            packs[digest] = {"hash": digest, "size": int(node.attrib.get("Size", "0")),
                             "compressed_size": int(node.attrib.get("CompressedSize", "0")),
                             "remote_path": node.attrib.get("RemotePath")}
        node.clear()
    if not base_url or set(files) != wanted:
        raise ValueError("NIAGARA_DEPENDENCY_FILE_NOT_FOUND:" + ",".join(sorted(wanted - set(files))))
    selected = []
    for path in sorted(wanted):
        digest = files[path]
        blob = blobs.get(digest)
        pack = packs.get(blob["pack_hash"]) if blob else None
        if not blob or not pack or blob["size"] <= 0 or blob["pack_offset"] < 0:
            raise ValueError("NIAGARA_DEPENDENCY_BLOB_OR_PACK_MISSING:" + path)
        selected.append({"path": path, "file_sha1": digest, "blob": blob, "pack": pack})
    if source_version is None:
        source_version = {"tag": UE_REF, "commit": UE_COMMIT,
                          "gitdeps_manifest_blob": GITDEPS_BLOB}
    return {"source_version": source_version,
            "base_url": base_url, "selected": selected,
            "unique_packs": sorted({row["pack"]["hash"] for row in selected}),
            "download_performed": False}


def _asset_path(package_path):
    if not isinstance(package_path, str) or not package_path.startswith("/Niagara/"):
        return None
    package = package_path.split(".", 1)[0]
    return CONTENT_PREFIX + package[len("/Niagara/"):] + ".uasset"


def discover_builtin_dependencies(document, manifest, current_path=None):
    """Resolve direct /Niagara imports by package identity, never effect name.

    This is discovery only: neither an imported body nor a matching file hash
    certifies that its graph has executable SOLUM semantics.
    """
    dependencies = document.get("dependencies")
    if not isinstance(dependencies, list):
        raise ValueError("NIAGARA_DEPENDENCIES_NOT_DECODED")
    needed, unresolved = set(), []
    for row in dependencies:
        owner = row.get("object") if isinstance(row, dict) else None
        path = _asset_path(owner)
        if path is None or path == current_path:
            continue
        identity = _manifest_identity(owner, manifest)
        if identity["availability"] == "HASH_LISTED_BODY_NOT_ACQUIRED":
            needed.add(path)
        else:
            unresolved.append({"owner": owner, "path": path,
                               "reason_code": identity["availability"]})
    return {"needed": sorted(needed),
            "unresolved": sorted(unresolved, key=lambda row: (row["path"], row["owner"]))}


def _manifest_identity(package_path, manifest):
    path = _asset_path(package_path)
    if path is None:
        return {"availability": "NOT_BUILTIN_NIAGARA_PATH", "asset_path": None, "gitdeps_sha1": None}
    if path in manifest:
        return {"availability": "HASH_LISTED_BODY_NOT_ACQUIRED", "asset_path": path,
                "gitdeps_sha1": manifest[path]}
    case_matches = [key for key in manifest if key.casefold() == path.casefold()]
    if case_matches:
        return {"availability": "PATH_CASE_MISMATCH", "asset_path": path,
                "case_match": case_matches[0], "gitdeps_sha1": manifest[case_matches[0]]}
    return {"availability": "NOT_LISTED_IN_UE_5_1_1", "asset_path": path,
            "gitdeps_sha1": None}


def _require_document(path, schema):
    raw = Path(path).read_bytes()
    doc = json.loads(raw)
    if doc.get("schema") != schema:
        raise ValueError("NIAGARA_WRONG_SCHEMA:" + str(path))
    return doc, hashlib.sha256(raw).hexdigest()


def build_cpp_owner_inventory(entries):
    """Classify official UE5.1.1 Niagara runtime source identities, not behavior."""
    prefix = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/"
    rows = []
    seen = set()
    for entry in entries:
        path, digest = entry.get("path"), entry.get("sha")
        if not isinstance(path, str) or not path.startswith(prefix) or not path.endswith(".cpp"):
            continue
        if not isinstance(digest, str) or len(digest) != 40 or path in seen:
            raise ValueError("NIAGARA_CPP_INDEX_INVALID_OR_DUPLICATE:" + str(path))
        seen.add(path)
        name = path.rsplit("/", 1)[-1]
        family = ("DATA_INTERFACE" if name.startswith("NiagaraDataInterface")
                  else "RENDERER" if "Renderer" in name
                  else "EMITTER" if "Emitter" in name
                  else "OTHER_RUNTIME")
        rows.append({"path": path, "git_blob_sha1": digest, "size": entry.get("size"),
                     "family": family, "semantic_audit": "PENDING"})
    if not rows:
        raise ValueError("NIAGARA_CPP_INDEX_EMPTY")
    return {"schema": "solum.niagara51-cpp-owner-index/v1",
            "source_version": {"tag": UE_REF, "commit": UE_COMMIT},
            "scope": "NIAGARA_PRIVATE_CPP_IDENTITIES_ONLY_NOT_COMPLETE_RUNTIME_OR_SEMANTICS",
            "family_counts": dict(Counter(row["family"] for row in rows)),
            "rows": sorted(rows, key=lambda row: row["path"])}


def resolve_ue51_ribbon_contract(source, renderer):
    """Resolve only version-locked C++ class defaults and explicit serialized overrides.

    Compiled attribute presence, particle simulation, material body and GPU renderer
    remain unverified. The caller must not treat this as a renderable recipe.
    """
    engine = (source.get("source") or {}).get("engine", "")
    if not engine.startswith("5.1.1-"):
        raise ValueError("NIAGARA_RIBBON_SOURCE_NOT_UE_5_1_1")
    if renderer.get("class") != "NiagaraRibbonRendererProperties" or renderer.get("truth_status") != "VERIFIED":
        raise ValueError("NIAGARA_RIBBON_RENDERER_NOT_VERIFIED")
    bindings = renderer.get("ribbon_serialized_bindings")
    if not isinstance(bindings, dict):
        raise ValueError("NIAGARA_RIBBON_SERIALIZED_BINDINGS_NOT_PRESERVED")
    shape = bindings.get("Shape", "ENiagaraRibbonShapeMode::Plane")
    if shape not in ("ENiagaraRibbonShapeMode::Plane", "ENiagaraRibbonShapeMode::Tube",
                     "ENiagaraRibbonShapeMode::MultiPlane", "ENiagaraRibbonShapeMode::Custom"):
        raise ValueError("NIAGARA_RIBBON_SHAPE_UNRECOGNIZED")
    subdivisions = bindings.get("TubeSubdivisions", 3)
    if shape == "ENiagaraRibbonShapeMode::Tube" and (not isinstance(subdivisions, int)
            or isinstance(subdivisions, bool) or not 3 <= subdivisions <= 16):
        raise ValueError("NIAGARA_RIBBON_TUBE_SUBDIVISIONS_INVALID")
    material = renderer.get("material") or {}
    if not isinstance(material.get("object"), str):
        raise ValueError("NIAGARA_RIBBON_MATERIAL_UNRESOLVED")
    return {"renderer": renderer.get("object"), "source_engine": engine,
            "class_defaults_provenance": CPP_SOURCE_OWNERS[0],
            "shape": shape, "shape_origin": "SERIALIZED" if "Shape" in bindings else "UE51_CPP_DEFAULT",
            "tube_subdivisions": subdivisions,
            "tube_subdivisions_origin": ("SERIALIZED" if "TubeSubdivisions" in bindings
                                         else "UE51_CPP_DEFAULT"),
            "facing_mode": bindings.get("FacingMode", "ENiagaraRibbonFacingMode::Screen"),
            "link_order_binding": (bindings.get("RibbonLinkOrderBinding")
                                   if "RibbonLinkOrderBinding" in bindings
                                   else "Particles.RibbonLinkOrder (UE51_CPP_DEFAULT)"),
            "link_order_fallback_if_attribute_absent": "Particles.NormalizedAge",
            "link_order_attribute_presence": "UNVERIFIED_COMPILED_DATA",
            "ribbon_id_attribute_presence": "UNVERIFIED_COMPILED_DATA",
            "material": material["object"],
            "status": "BLOCKED_PARTICLE_STREAM_MATERIAL_AND_RENDERER_EXECUTION"}


def extract_ribbon_source_inputs(motion, emitter_path):
    """Extract generic *serialized* rapid inputs, without interpreting UE module enum math."""
    stages = motion.get("stages", [])
    if not isinstance(emitter_path, str) or not emitter_path:
        raise ValueError("NIAGARA_RIBBON_EMITTER_IDENTITY_MISSING")

    def stage(usage):
        matches = [row for row in stages if str(row.get("script", "")).startswith(emitter_path + ".")
                   and row.get("usage") == "ENiagaraScriptUsage::" + usage]
        if len(matches) != 1:
            raise ValueError("NIAGARA_RIBBON_STAGE_MISSING_OR_AMBIGUOUS:" + usage)
        return matches[0]

    emitter_update = stage("EmitterUpdateScript")
    particle_spawn = stage("ParticleSpawnScriptInterpolated")
    expected = ((emitter_update, "/Niagara/Modules/Emitter/SpawnRate.SpawnRate", "SpawnRate.SpawnRate"),
                (particle_spawn, "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle",
                 "InitializeParticle.Lifetime"),
                (particle_spawn, "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle",
                 "InitializeParticle.Ribbon Width"))
    values = []
    for owner, module, suffix in expected:
        if not any(call.get("function_script") == module for call in owner.get("function_calls", [])):
            raise ValueError("NIAGARA_RIBBON_EXPECTED_MODULE_NOT_IN_STAGE:" + module)
        matches = [parameter.get("value") for parameter in owner.get("rapid_iteration_parameters", [])
                   if str(parameter.get("name", "")).endswith("." + suffix)]
        if (len(matches) != 1 or not isinstance(matches[0], (int, float))
                or isinstance(matches[0], bool) or not math.isfinite(matches[0])
                or matches[0] <= 0):
            raise ValueError("NIAGARA_RIBBON_RAPID_INPUT_NOT_UNIQUE_FINITE:" + suffix)
        values.append(float(matches[0]))
    initialize = [call for call in particle_spawn.get("function_calls", []) if
                  call.get("function_script") == expected[1][1]]
    modes = [pin.get("literal") for call in initialize for pin in call.get("input_pins", [])
             if pin.get("name") == "Ribbon Width Mode"]
    if len(set(modes)) != 1 or not modes[0]:
        raise ValueError("NIAGARA_RIBBON_WIDTH_MODE_UNVERIFIED")
    return {"emitter": emitter_path, "spawn_rate_per_sec_serialized": values[0],
            "lifetime_sec_serialized": values[1], "ribbon_width_cm_serialized": values[2],
            "ribbon_width_mode_serialized": modes[0],
            "source_stages": [emitter_update.get("script"), particle_spawn.get("script")],
            "status": "SERIALIZED_INPUTS_ONLY_MODULE_SEMANTICS_AND_SIMULATION_NOT_CERTIFIED"}


def build_coverage(manifest, motion_path, renderers_path, source_path):
    motion, motion_sha = _require_document(motion_path, "solum.niagara-motion-bindings/v2")
    renderers, renderers_sha = _require_document(renderers_path, "solum.vfx-active-renderer-plan/v1")
    source, source_sha = _require_document(source_path, "solum.niagara-translation-summary/v2")
    stages = motion.get("stages")
    active_renderers = renderers.get("renderers")
    if not isinstance(stages, list) or motion.get("stage_count") != len(stages):
        raise ValueError("NIAGARA_STAGE_COUNT_MISMATCH")
    if not isinstance(active_renderers, list) or not active_renderers:
        raise ValueError("NIAGARA_RENDERER_LIST_EMPTY")
    donor_engine = (source.get("source") or {}).get("engine", "")
    if not donor_engine.startswith("5.1.1-"):
        raise ValueError("NIAGARA_DONOR_NOT_UE_5_1_1:" + str(donor_engine))
    if (source.get("coverage") or {}).get("active_emitter_handle_status") != "VERIFIED":
        raise ValueError("NIAGARA_ACTIVE_EMITTER_HANDLES_UNVERIFIED")
    enabled = {}
    for system in source.get("systems", []):
        for handle in system.get("emitters", []):
            emitter = (handle.get("emitter") or {}).get("object")
            if not isinstance(emitter, str) or handle.get("enabled") not in (True, False):
                raise ValueError("NIAGARA_EMITTER_HANDLE_IDENTITY_INVALID")
            if emitter in enabled and enabled[emitter] != handle["enabled"]:
                raise ValueError("NIAGARA_EMITTER_HANDLE_CONFLICT:" + emitter)
            enabled[emitter] = handle["enabled"]
    if not enabled:
        raise ValueError("NIAGARA_ACTIVE_EMITTER_SET_EMPTY")
    emitters = {row.get("object"): row for row in source.get("emitters", [])}
    if any(emitter not in emitters for emitter in enabled):
        raise ValueError("NIAGARA_EMITTER_CONTRACT_MISSING")

    def owner_of(path):
        candidates = [emitter for emitter in enabled if isinstance(path, str)
                      and (path == emitter or path.startswith(emitter + "."))]
        return max(candidates, key=len) if candidates else None

    def stage_route(stage):
        usage = stage.get("usage", "")
        owner = owner_of(stage.get("script"))
        if owner is None:
            if "System" in usage:
                return None, True, True, "ACTIVE_SYSTEM_STAGE"
            raise ValueError("NIAGARA_STAGE_OWNER_UNRESOLVED:" + str(stage.get("script")))
        emitter = emitters[owner]
        if not enabled[owner]:
            return owner, False, False, "INACTIVE_DISABLED_EMITTER"
        target = emitter.get("sim_target")
        if target not in ("ENiagaraSimTarget::CPUSim", "ENiagaraSimTarget::GPUComputeSim"):
            raise ValueError("NIAGARA_SIM_TARGET_UNVERIFIED:" + owner)
        if "GPUComputeScript" in usage and target == "ENiagaraSimTarget::CPUSim":
            return owner, False, False, "INACTIVE_ALTERNATE_GPU_SCRIPT_FOR_CPU_EMITTER"
        if "ParticleSpawnScriptInterpolated" in usage and emitter.get("interpolated_spawning") is False:
            return owner, False, False, "INACTIVE_INTERPOLATED_SPAWN"
        if "GPUComputeScript" in usage:
            return owner, True, False, "ACTIVE_GPU_COMPILED_STAGE_NOT_SECOND_AUTHORED_MODULE"
        return owner, True, True, ("ACTIVE_GPU_AUTHORING_STAGE" if target
                                   == "ENiagaraSimTarget::GPUComputeSim" else "ACTIVE_CPU_STAGE")

    rows = []
    stage_records = []
    for stage_index, stage in enumerate(stages):
        emitter_owner, active, primary, route = stage_route(stage)
        stage_base = {"stage_index": stage_index, "stage": stage.get("script"),
                      "usage": stage.get("usage"), "stage_state": stage.get("state"),
                      "stage_executable": stage.get("executable"),
                      "stage_sha256": stage.get("sha256"), "emitter_owner": emitter_owner,
                      "source_active": active, "semantic_primary": primary,
                      "execution_route": route}
        stage_records.append({**stage_base, "function_call_count": len(stage.get("function_calls", [])),
                              "typed_assignment_count": len(stage.get("typed_assignments", [])),
                              "rapid_iteration_parameters": stage.get("rapid_iteration_parameters", []),
                              "rapid_iteration_status": stage.get("rapid_iteration_status"),
                              "input_bindings": stage.get("input_bindings", []),
                              "pending": stage.get("pending", []),
                              "blockers": stage.get("blockers", [])})
        for call_index, call in enumerate(stage.get("function_calls", [])):
            path = call.get("function_script")
            identity = _manifest_identity(path, manifest)
            builtin = isinstance(path, str) and path.startswith("/Niagara/")
            rows.append({**stage_base, "kind": "MODULE_CALL", "index": call_index,
                         "display_name": call.get("display_name"), "function_script": path,
                         "selected_script_version": call.get("selected_script_version"),
                         "version_status": "SERIALIZED_GUID" if call.get("selected_script_version")
                         else "UNSPECIFIED_IN_DONOR",
                         "node": call.get("node"), "input_pins": call.get("input_pins", []),
                         "output_pins": call.get("output_pins", []),
                         "function_specifiers": call.get("function_specifiers"),
                         "source_identity": identity,
                         "classification": "SOURCE_UNAVAILABLE" if builtin else "EXTERNAL_CUSTOM",
                         "runtime_status": "MISSING_SEMANTIC_EXECUTION_RECEIPT",
                         "reason_code": "BUILTIN_BODY_AND_VERSIONED_DEFAULTS_NOT_CERTIFIED" if builtin
                         else "EXTERNAL_MODULE_REQUIRES_DEPENDENCY_IMPORT"})
        for assignment_index, assignment in enumerate(stage.get("typed_assignments", [])):
            rows.append({**stage_base, "kind": "TYPED_ASSIGNMENT", "index": assignment_index,
                         "assignment": assignment, "classification": "SOURCE_UNAVAILABLE",
                         "runtime_status": "MISSING_SEMANTIC_EXECUTION_RECEIPT",
                         "reason_code": "PARAMETER_MAP_ORDER_AND_EXPRESSION_NOT_CERTIFIED"})
    for index, renderer in enumerate(active_renderers):
        material = renderer.get("material")
        owner = owner_of(renderer.get("owner"))
        if owner is None or not enabled[owner]:
            raise ValueError("NIAGARA_RENDERER_NOT_OWNED_BY_ACTIVE_EMITTER")
        rows.append({"kind": "RENDERER", "index": index, "owner": renderer.get("owner"),
                     "emitter_owner": owner, "source_active": True, "semantic_primary": True,
                     "renderer_kind": renderer.get("kind"), "material": material,
                     "mesh": renderer.get("mesh"),
                     "material_source_identity": _manifest_identity(material, manifest),
                     "classification": "MISSING", "runtime_status": "MISSING_COMPLETE_SOURCE_PARITY_RECEIPT",
                     "reason_code": "RENDERER_BINDINGS_MATERIAL_AND_EXECUTION_NOT_CERTIFIED"})
    expected = sum(len(stage.get("function_calls", [])) + len(stage.get("typed_assignments", []))
                   for stage in stages) + len(active_renderers)
    if len(rows) != expected:
        raise ValueError("NIAGARA_SOURCE_ACTIVE_ROW_COUNT_MISMATCH")

    families = Counter()
    for path in manifest:
        relative = path[len(CONTENT_PREFIX):]
        families[relative.split("/", 1)[0]] += 1
    return {"schema": "solum.niagara51-source-coverage/v1",
            "source_version": {"tag": UE_REF, "commit": UE_COMMIT,
                               "gitdeps_manifest_blob": GITDEPS_BLOB},
            "donor_engine": donor_engine,
            "scope": "GITDEPS_IDENTITIES_PLUS_ALL_SERIALIZED_DONOR_STAGES_WITH_ACTIVE_ROUTE_NOT_FULL_SEMANTICS",
            "automatic_parity_ready": False,
            "content_inventory": [{"path": path, "gitdeps_sha1": digest}
                                  for path, digest in sorted(manifest.items())],
            "content_family_counts": dict(sorted(families.items())),
            "cpp_source_owners": CPP_SOURCE_OWNERS,
            "stage_records": stage_records,
            "inputs": {"motion_bindings_sha256": motion_sha,
                       "active_renderers_sha256": renderers_sha, "decoded_source_sha256": source_sha},
            "counts": {"stages": len(stages), "module_calls": sum(r["kind"] == "MODULE_CALL" for r in rows),
                       "typed_assignments": sum(r["kind"] == "TYPED_ASSIGNMENT" for r in rows),
                       "renderers": len(active_renderers), "coverage_rows": len(rows),
                       "active_stages": sum(r["source_active"] for r in stage_records),
                       "inactive_stages": sum(not r["source_active"] for r in stage_records),
                       "active_module_calls": sum(r["kind"] == "MODULE_CALL" and r["source_active"] for r in rows),
                       "primary_authored_module_calls": sum(r["kind"] == "MODULE_CALL" and
                           r["source_active"] and r["semantic_primary"] for r in rows),
                       "primary_authored_assignments": sum(r["kind"] == "TYPED_ASSIGNMENT" and
                           r["source_active"] and r["semantic_primary"] for r in rows),
                       "primary_authored_unspecified_versions": sum(r["kind"] == "MODULE_CALL" and
                           r["source_active"] and r["semantic_primary"] and
                           r["version_status"] == "UNSPECIFIED_IN_DONOR" for r in rows),
                       "execution_routes": dict(Counter(r["execution_route"] for r in stage_records)),
                       "unspecified_module_versions": sum(r["kind"] == "MODULE_CALL" and
                           r["version_status"] == "UNSPECIFIED_IN_DONOR" for r in rows),
                       "classifications": dict(Counter(r["classification"] for r in rows))},
            "rows": rows,
            "next_acquisition": "Acquire exact GitDependencies .uasset bodies and UE5.1.1 C++ renderer/DI sources; decode module graph, versioned defaults, ordering and linked functions before promoting any row."}
