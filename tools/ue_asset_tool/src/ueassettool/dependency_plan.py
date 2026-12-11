"""Import exact /Game material-family contracts into an importer-owned cache.

This is structural source acquisition only. A decoded graph does not grant a
shader/runtime execution certificate. Textures and meshes have separate stages.
"""
from collections import Counter, deque
from pathlib import Path
import hashlib
import json
import tempfile

from .material import export_material_contract
from .material_plan import source_matches_mount_reference
from .resource_plan import _game_parts, _mounted_parts, source_content_root
from .package import UnrealPackage
from .properties import PropertyParser


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_mesh_slot_materials(root_document):
    """Read an active mesh renderer's sole StaticMesh material slot, if exact.

    Niagara may leave OverrideMaterials empty.  In that case UE renders the
    StaticMesh's own material, not an invented white/default VFX material.
    Multiple slots require section-to-slot lowering and remain blocked.
    """
    content = source_content_root(root_document)
    classes = {row.get("object"): row.get("class")
               for row in root_document.get("game_dependencies", [])}
    rows = []
    for renderer in root_document.get("renderers", []):
        if renderer.get("class") != "NiagaraMeshRendererProperties":
            continue
        owner = renderer.get("object")
        references = renderer.get("references", [])
        meshes = [ref for ref in references if classes.get(ref) == "StaticMesh"]
        if len(meshes) != 1 or not isinstance(owner, str):
            continue
        mesh = meshes[0]
        parts = _game_parts(mesh)
        row = {"owner": owner, "mesh": mesh, "status": "BLOCKED",
               "material": None, "source_path": None, "source_sha256": None,
               "reason_code": None}
        if content is None or parts is None:
            row["reason_code"] = "MESH_SLOT_SOURCE_ROOT_UNVERIFIED"
        else:
            source = content.joinpath(*parts).with_suffix(".uasset")
            row["source_path"] = str(source)
            if not source.is_file():
                row["reason_code"] = "MESH_SLOT_PACKAGE_MISSING"
            else:
                row["source_sha256"] = _sha256(source)
                try:
                    with UnrealPackage(source) as package:
                        indices = [i for i, item in enumerate(package.exports, 1)
                                   if item.class_name == "StaticMesh" and item.is_asset]
                        if len(indices) != 1:
                            raise ValueError("MESH_SLOT_ROOT_NOT_UNIQUE")
                        decoded = PropertyParser(package).parse_export(indices[0])
                    slots = [item for item in decoded.get("properties", [])
                             if item.get("name") == "StaticMaterials"
                             and item.get("decode_status") == "decoded"]
                    if decoded.get("parse_status") != "decoded_properties" or len(slots) != 1:
                        raise ValueError("MESH_SLOT_PROPERTY_UNVERIFIED")
                    value = slots[0].get("value") or {}
                    items = value.get("items")
                    if not isinstance(items, list) or value.get("count") != len(items):
                        raise ValueError("MESH_SLOT_COUNT_INVALID")
                    if len(items) != 1:
                        raise ValueError("MESH_MULTI_SLOT_SECTION_MAPPING_REQUIRED")
                    materials = [property_ for property_ in items[0].get("properties", [])
                                 if property_.get("name") == "MaterialInterface"
                                 and property_.get("decode_status") == "decoded"]
                    material = (materials[0].get("value") or {}).get("object") \
                        if len(materials) == 1 else None
                    if _game_parts(material) is None:
                        raise ValueError("MESH_SLOT_MATERIAL_IDENTITY_UNVERIFIED")
                    row.update(status="VERIFIED_SINGLE_SLOT", material=material,
                               reason_code=None, source_export=decoded.get("object"),
                               source_property_sha256=(slots[0].get("raw") or {}).get("sha256"))
                except Exception as exc:
                    row["reason_code"] = (str(exc) if isinstance(exc, ValueError)
                                          else "MESH_SLOT_DECODE_FAILED:" + type(exc).__name__)
        rows.append(row)
    return rows


def mesh_slot_materials_cache_fresh(root_document):
    rows = root_document.get("mesh_material_slots")
    if not isinstance(rows, list):
        return False
    return all((not row.get("source_path") or
                (Path(row["source_path"]).is_file() and
                 _sha256(Path(row["source_path"])) == row.get("source_sha256")))
               for row in rows)


def _references(document):
    for instance in document.get("material_instances", []):
        parent = (instance.get("parent") or {}).get("object")
        if isinstance(parent, str):
            yield parent, "PARENT_MATERIAL"
    for node in (document.get("graph") or {}).get("nodes", []):
        if node.get("class") == "MaterialExpressionMaterialFunctionCall":
            function = (node.get("attributes") or {}).get("MaterialFunction")
            identity = function.get("object") if isinstance(function, dict) else None
            if isinstance(identity, str):
                yield identity, "MATERIAL_FUNCTION"


def _cached(old, source, source_hash, target):
    row = old.get("source_object")
    if (old.get("state") != "VERIFIED_CONTRACT" or old.get("source_path") != str(source)
            or old.get("source_sha256") != source_hash or old.get("contract_path") != str(target)
            or not target.is_file() or _sha256(target) != old.get("contract_sha256")):
        return None
    return {**old, "cache_hit": True}


def prepare_material_dependencies(root_document, output, previous=None, mount_roots=None):
    output = Path(output)
    content = source_content_root(root_document)
    old = {row.get("source_object"): row for row in (previous or {}).get("contracts", [])}
    queue = deque(sorted({(row.get("object"), row.get("class"))
                          for row in root_document.get("game_dependencies", [])
                          if row.get("class") in ("Material", "MaterialInstanceConstant",
                                                  "MaterialInstance", "MaterialFunction")
                          and isinstance(row.get("object"), str)} |
                         {(row["material"]["object"], "RENDERER_MATERIAL")
                          for row in root_document.get("renderers", [])
                          if isinstance(row.get("material"), dict)
                          and isinstance(row["material"].get("object"), str)
                          and (_game_parts(row["material"]["object"])
                               or _mounted_parts(row["material"]["object"], mount_roots))} |
                         {(row["material"], "RENDERER_MATERIAL")
                          for row in root_document.get("mesh_material_slots", [])
                          if row.get("status") == "VERIFIED_SINGLE_SLOT"}))
    rows, seen = [], set()
    while queue:
        identity, role = queue.popleft()
        if identity in seen:
            continue
        seen.add(identity)
        if len(seen) > 64:
            rows.append({"source_object": identity, "state": "BLOCKED",
                         "reason_code": "MATERIAL_DEPENDENCY_BUDGET_EXCEEDED"})
            break
        parts = _game_parts(identity)
        mounted = _mounted_parts(identity, mount_roots)
        row = {"source_object": identity, "role": role, "state": "BLOCKED",
               "reason_code": None, "source_path": None, "source_sha256": None,
               "contract_path": None, "contract_sha256": None, "cache_hit": False,
               "references": []}
        if not parts and not mounted:
            row["reason_code"] = ("ENGINE_MATERIAL_FUNCTION_SOURCE_MOUNT_UNAVAILABLE"
                                  if role == "MATERIAL_FUNCTION" and identity.startswith("/Engine/")
                                  else "MATERIAL_SOURCE_MOUNT_REQUIRED" if identity.startswith("/")
                                  and not identity.startswith("/Game/")
                                  else "MATERIAL_DEPENDENCY_IDENTITY_UNSUPPORTED")
        elif parts and content is None:
            row["reason_code"] = "MATERIAL_SOURCE_CONTENT_ROOT_UNAVAILABLE"
        else:
            mount, relative = ("Game", parts) if parts else mounted
            source_root = content if parts else Path(mount_roots[mount]).resolve()
            source = source_root.joinpath(*relative).with_suffix(".uasset")
            target_parts = relative if mount == "Game" else [mount, *relative]
            target = output.joinpath("contracts", *target_parts).with_suffix(".material.json")
            row.update(source_path=str(source), contract_path=str(target))
            if not source.is_file():
                row["reason_code"] = "MATERIAL_DEPENDENCY_PACKAGE_MISSING"
            else:
                source_hash = _sha256(source)
                row["source_sha256"] = source_hash
                cached = _cached(old.get(identity, {}), source, source_hash, target)
                if cached:
                    row = cached
                else:
                    try:
                        document = export_material_contract(source)
                        declared = {item.get("object") for item in document.get("roots", [])}
                        declared.update(item.get("object") for item in document.get("material_instances", []))
                        expected_kind = ({"Material", "MaterialInstanceConstant", "MaterialInstance"}
                                         if role == "RENDERER_MATERIAL" else
                                         {"MaterialFunction"} if role == "MATERIAL_FUNCTION" else
                                         {"Material"} if role == "PARENT_MATERIAL" else {role})
                        # Material instances also appear in roots. Count unique
                        # source objects, not two views of the same declaration.
                        root_declarations = {(item.get("object"), item.get("class"))
                                             for item in [*document.get("roots", []),
                                                          *document.get("material_instances", [])]}
                        root_kinds = [kind for _object, kind in root_declarations]
                        identity_matches = (identity in declared or
                                            (document.get("source", {}).get("package") == "None"
                                             and source_matches_mount_reference(document, identity, mount_roots)
                                             and len(root_kinds) == 1
                                             and root_kinds[0] in expected_kind))
                        if (document.get("source", {}).get("sha256") != source_hash
                                or document.get("source", {}).get("path") != str(source)
                                or not identity_matches):
                            row["reason_code"] = "MATERIAL_DEPENDENCY_SOURCE_IDENTITY_MISMATCH"
                        else:
                            references = sorted(set(_references(document)))
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                                             prefix=".material-pending-",
                                                             dir=target.parent, delete=False) as stream:
                                pending = Path(stream.name)
                                try:
                                    json.dump(document, stream, ensure_ascii=False, sort_keys=True)
                                    stream.write("\n")
                                except BaseException:
                                    pending.unlink(missing_ok=True)
                                    raise
                            try:
                                contract_hash = _sha256(pending)
                                pending.replace(target)
                            finally:
                                pending.unlink(missing_ok=True)
                            row.update(state="VERIFIED_CONTRACT", reason_code=None,
                                       contract_sha256=contract_hash, references=references,
                                       identity_provenance=("SERIALIZED_ROOT" if identity in declared
                                                            else "UNIQUE_MOUNT_EXACT_PATH_AND_ROOT_CLASS"))
                    except Exception as exc:
                        row.update(reason_code="MATERIAL_DEPENDENCY_DECODE_FAILED",
                                   error_type=type(exc).__name__)
        if row["state"] == "BLOCKED":
            row.update(owner="ueassettool.dependency_plan", input_state=identity,
                       expected="exact source package and verified material-family contract",
                       actual=row["reason_code"], action_taken="BLOCK_DEPENDENCY_PUBLICATION")
        else:
            queue.extend((ref, kind) for ref, kind in row.get("references", []))
        rows.append(row)
    blockers = Counter(row["reason_code"] for row in rows if row["state"] == "BLOCKED")
    return {"schema": "solum.vfx-material-dependency-plan/v1",
            "status": "BLOCKED" if blockers else "VERIFIED_CONTRACTS",
            "source_content_root": str(content) if content else None,
            "contract_count": len(rows),
            "verified_count": sum(row["state"] == "VERIFIED_CONTRACT" for row in rows),
            "contracts": rows, "blocker_counts": dict(sorted(blockers.items())),
            "runtime_bound": False, "ready_for_capture": False}


def material_dependencies_cache_fresh(root_document, receipt, mount_roots=None):
    if receipt.get("schema") != "solum.vfx-material-dependency-plan/v1":
        return False
    content = source_content_root(root_document)
    if receipt.get("source_content_root") != (str(content) if content else None):
        return False
    for row in receipt.get("contracts", []):
        source = Path(row["source_path"]) if row.get("source_path") else None
        mounted = _mounted_parts(row.get("source_object"), mount_roots)
        if (row.get("state") == "VERIFIED_CONTRACT"
                and str(row.get("source_object", "")).startswith("/")
                and not str(row.get("source_object", "")).startswith("/Game/")
                and mounted is None):
            return False
        if mounted and source != Path(mount_roots[mounted[0]]).resolve().joinpath(
                *mounted[1]).with_suffix(".uasset"):
            return False
        if row.get("state") == "VERIFIED_CONTRACT":
            target = Path(row["contract_path"])
            if (not source or not source.is_file() or not target.is_file()
                    or _sha256(source) != row.get("source_sha256")
                    or _sha256(target) != row.get("contract_sha256")):
                return False
        elif source and source.is_file():
            return False
    return True
