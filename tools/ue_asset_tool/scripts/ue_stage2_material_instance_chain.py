#!/usr/bin/env python3
"""Bounded MI chain audit. Never certifies shader/renderer/pixel equivalence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_source_behavior_cache import UE_COMMIT, props, read_cached, write_json
from ue_stage2_curve_default_store import array_entries
from ue_stage2_renderer_policy_contract import struct_fields
from ue_stage2_status_ready import publish_version_proof, digest

ARCHIVE = "ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613"
SOURCES = {
    "Private/Materials/MaterialInstance.cpp": "f736113ea08c3c1c293377869d4ca2628d80a95b2d09a4d59e6b68883ac30662",
    "Private/Materials/MaterialShared.cpp": "7caae791c5657cf539cc3651aece4b3ee77028097cd48d381ea682dd918d2fc1",
    "Classes/Materials/MaterialInstance.h": "72a48e14f2e8154deab7de7f40043ce6004b2a7fe91b85be5b51b753224f44a2",
    "Public/MaterialTypes.h": "9f2bee8b92f04cc6377f6658e32ac2ca833fe5026b8ec62a6452d3ef778f4ce4",
    "Public/StaticParameterSet.h": "e19bd51d9d260d59f8c7ffa6a236d2e575159f7d5f4293d5f9cf0d44e94921ad",
    "Private/Materials/MaterialInstanceSupport.h": "2ad7dbae1744a1e1ea5d7e274e1f35d3d2934984563cd16cac8fa29ee085f1b7",
}
MI = "/Script/Engine.MaterialInstanceConstant"
BASE = "/Script/Engine.Material"
EDITOR = "/Script/Engine.MaterialInstanceEditorOnlyData"
ARRAYS = ("ScalarParameterValues", "VectorParameterValues", "DoubleVectorParameterValues",
          "TextureParameterValues", "RuntimeVirtualTextureParameterValues", "FontParameterValues")


def reference(value):
    match = re.fullmatch(r"/Script/Engine\.(?:Material|MaterialInstanceConstant)'\"?(/[^'\"]+)\"?'", value or "")
    if not match:
        raise ValueError("MI_PARENT_REFERENCE_UNRESOLVED")
    return match[1]


def parameter_info(raw):
    info = struct_fields(raw)
    if not info.get("Name") or info.get("Association", "GlobalParameter") != "GlobalParameter" or info.get("Index", "-1") != "-1":
        raise ValueError("MI_PARAMETER_SCOPE_UNSUPPORTED")
    return {"name": info["Name"], "association": "GlobalParameter", "index": -1}


def validate_instance(properties):
    if properties.get("bHasStaticPermutationResource") not in ("True", "False"):
        raise ValueError("MI_STATIC_OWNER_UNKNOWN")
    values = {}
    for kind in ARRAYS:
        if not isinstance(properties.get(kind), str):
            raise ValueError("MI_TYPED_ARRAY_MISSING:" + kind)
        entries = []
        names = set()
        for raw in array_entries(properties[kind]):
            entry = struct_fields(raw)
            info = parameter_info(entry.get("ParameterInfo", ""))
            if info["name"] in names:
                raise ValueError("MI_DUPLICATE_PARAMETER_IDENTITY:" + kind)
            names.add(info["name"])
            entries.append({"identity": info, "serialized_fields": entry,
                            "value_status": "SOURCE_CONSTRUCTOR_OR_SERIALIZED_NOT_SHADER_EVALUATION"})
        values[kind] = entries
    runtime = struct_fields(properties.get("StaticParametersRuntime", ""))
    if runtime.get("MaterialLayers", "()") != "()":
        raise ValueError("MI_LAYER_REMAP_UNASSESSED")
    override = struct_fields(properties.get("BasePropertyOverrides", ""))
    flags = {}
    for name in ("OpacityMaskClipValue", "BlendMode", "ShadingModel", "DitheredLODTransition",
                 "CastDynamicShadowAsMasked", "TwoSided", "OutputTranslucentVelocity"):
        flag = override.get("bOverride_" + name, "False")
        if flag not in ("True", "False"):
            raise ValueError("MI_BASE_OVERRIDE_FLAG_UNKNOWN")
        flags[name] = flag == "True"
    return {"parent": reference(properties.get("Parent")), "typed_parameters": values,
            "has_static_resource": properties["bHasStaticPermutationResource"] == "True",
            "base_override_flags": flags, "base_serialized_fields": override}


def editor_static_parameters(properties, objects):
    """Saved editor owner, not legacy/runtime arrays or shader evaluation."""
    match = re.fullmatch(r"/Script/Engine\.MaterialInstanceEditorOnlyData'([^']+)'",
                         properties.get("EditorOnlyData", ""))
    if not match or match[1] not in objects or objects[match[1]]["class"] != EDITOR:
        raise ValueError("MI_EDITOR_STATIC_OWNER_UNBOUND")
    fields = struct_fields(props(objects[match[1]]).get("StaticParameters", ""))
    if fields.get("MaterialLayers", "()") != "()":
        raise ValueError("MI_EDITOR_LAYER_REMAP_UNASSESSED")
    if array_entries(fields.get("TerrainLayerWeightParameters", "")):
        raise ValueError("MI_EDITOR_TERRAIN_PARAMETERS_UNASSESSED")
    result = {}
    for kind, channels in (("StaticSwitchParameters", ("Value",)),
                           ("StaticComponentMaskParameters", ("R", "G", "B", "A"))):
        entries, names = [], set()
        for raw in array_entries(fields.get(kind, "")):
            entry = struct_fields(raw)
            info = parameter_info(entry.get("ParameterInfo", ""))
            if info["name"] in names:
                raise ValueError("MI_EDITOR_DUPLICATE_PARAMETER_IDENTITY")
            names.add(info["name"])
            values = {c: entry.get(c, "False") for c in (*channels, "bOverride")}
            if any(v not in ("True", "False") for v in values.values()):
                raise ValueError("MI_EDITOR_STATIC_BOOL_UNKNOWN")
            entries.append({"identity": info, "values": {k: v == "True" for k,v in values.items()},
                            "serialized_fields": entry})
        result[kind] = entries
    return {"owner": match[1], "parameters": result,
            "status": "EDITOR_STATIC_INPUTS_NOT_COMPILED_SELECTION"}


def verify_original_packages(archive, export_cache, package_inputs):
    """One bounded archive pass ties each compact input to original bytes."""
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("MI_ORIGINAL_ARCHIVE_IDENTITY_CHANGED")
    pending, verified = set(package_inputs), {}
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if name not in pending or not member.isfile():
                continue
            raw = stream.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest() != package_inputs[name]["source_sha256"]:
                raise ValueError("MI_ORIGINAL_MEMBER_IDENTITY_CHANGED:" + name)
            doc = json.loads(raw)
            doc["objects"] = [o for o in doc["objects"] if not (
                o.get("class", "").startswith("/Script/NiagaraEditor.NiagaraNode") or
                o.get("class", "") in ("/Script/NiagaraEditor.NiagaraGraph",
                    "/Script/Engine.EdGraphNode_Comment", "/Script/Niagara.NiagaraScript"))]
            if doc != read_cached(export_cache / name):
                raise ValueError("MI_COMPACT_PACKAGE_CONTENT_CHANGED:" + name)
            verified[name] = package_inputs[name]
            pending.remove(name)
            if not pending:
                break
    if pending:
        raise ValueError("MI_ORIGINAL_PACKAGE_MISSING")
    return verified


def compare_native_chains(packet, variant_cache, acquisition):
    manifest = json.loads((variant_cache / "manifest.json").read_bytes())
    if manifest["archive_sha256"] != acquisition["archive_sha256"]:
        raise ValueError("MI_NATIVE_ARCHIVE_IDENTITY_CHANGED")
    files = {entry["file"]: entry for entry in manifest["files"]}
    rows = {}
    for key, chain in packet["instances"].items():
        path = key.split("::", 1)[1]
        file = "materials/" + hashlib.sha256(path.encode()).hexdigest()[:32] + ".json"
        if file not in files:
            rows[key] = {"status": "NATIVE_CHAIN_RECEIPT_MISSING", "path": path,
                         "action": "keep source chain separate; do not infer shader or resource absence"}
            continue
        raw = (variant_cache / file).read_bytes()
        if len(raw) != files[file]["bytes"] or hashlib.sha256(raw).hexdigest() != files[file]["sha256"]:
            raise ValueError("MI_NATIVE_RECEIPT_BYTES_CHANGED")
        receipt = json.loads(raw)
        expected = (path, chain["base"], chain["static_owner"])
        actual = tuple(receipt.get(k) for k in ("path", "base_material", "static_owner"))
        if actual != expected:
            raise ValueError("MI_NATIVE_CHAIN_DISAGREEMENT:" + path)
        rows[key] = {"status": "NATIVE_CHAIN_IDENTITY_MATCH", "file": file,
                     "sha256": files[file]["sha256"], "base": chain["base"],
                     "static_owner": chain["static_owner"], "shader_parity": "NOT_CERTIFIED"}
    return rows


def local_override_reference(kind, entries, name):
    """Lookup only; missing/null override delegates, it does not erase parent."""
    for entry in entries:
        if entry["identity"]["name"] != name:
            continue
        if kind in ("StaticSwitchParameters", "StaticComponentMaskParameters"):
            if not entry["values"]["bOverride"]:
                continue
            return entry["values"]
        fields = entry["serialized_fields"]
        if kind == "FontParameterValues":
            raise ValueError("MI_HOST_FONT_RESOURCE_STATE_REQUIRED")
        if kind in ("TextureParameterValues", "RuntimeVirtualTextureParameterValues"):
            value = fields.get("ParameterValue", "None")
            if value in ("None", "nullptr", ""):
                continue
        return fields
    return None


def source_chain_rules(data, packet, source_root, audit_sha):
    """MI-chain subdomain; independent base-shader/resource requirements stay open."""
    version = "5.1.1-23901901 ++UE5+Release-5.1"
    if (packet["ue_commit"] != UE_COMMIT or packet["archive_sha256"] != ARCHIVE or
            packet["proof_credit"] != 0 or data["stage2_native_source_batch"]["ue_commit"] != UE_COMMIT):
        raise ValueError("MI_CHAIN_SOURCE_SCOPE_CHANGED")
    authority = data.get("stage2_material_instance_chain_audit", {})
    if audit_sha != authority.get("audit_sha256") or authority.get("scope") != "Warrior28_only":
        raise ValueError("MI_CHAIN_AUDIT_AUTHORITY_CHANGED")
    root = source_root / UE_COMMIT / "Engine/Source/Runtime/Engine"
    for path, expected in SOURCES.items():
        if hashlib.sha256((root/path).read_bytes()).hexdigest() != expected:
            raise ValueError("MI_CHAIN_SOURCE_HASH_CHANGED")
    if set(packet.get("original_package_verification", {})) != set(packet["package_inputs"]):
        raise ValueError("MI_CHAIN_ORIGINAL_PACKAGES_UNVERIFIED")
    items = data["stage2_active_dependency_worklist"]["items"]
    for key, row in packet["instances"].items():
        if key not in items or items[key]["kind"] != "MATERIAL_CHAIN_OBJECT":
            raise ValueError("MI_CHAIN_REQUIREMENT_CHANGED")
        required_effects = [e for e,s in items[key]["control"]["inventory_by_effect"].items()
                            if s not in ("CANDIDATE", "INACTIVE")]
        base_key = "MATERIAL_CHAIN_OBJECT::" + row["base"]
        if (not required_effects or any(not e.startswith('/Game/Barbar/') for e in required_effects)
                or base_key not in items or any(items[base_key]["control"]["inventory_by_effect"].get(e)
                in (None, "CANDIDATE", "INACTIVE") for e in required_effects)):
            raise ValueError("MI_CHAIN_INDEPENDENT_BASE_REQUIREMENT_MISSING")
        native = packet.get("native_chain_comparison", {}).get(key)
        if not native or native["status"] not in ("NATIVE_CHAIN_IDENTITY_MATCH", "NATIVE_CHAIN_RECEIPT_MISSING"):
            raise ValueError("MI_CHAIN_NATIVE_COMPARISON_UNASSESSED")
        if native["status"] == "NATIVE_CHAIN_RECEIPT_MISSING" and row["static_owner"] != row["base"]:
            raise ValueError("MI_CHAIN_MISSING_STATIC_VARIANT_RECEIPT")
        rule = {
            "inputs": "Exact MI Constant owner, parent graph, typed global parameter identities, serialized scalar/vector/doublevector/texture/RVT/font arrays, EditorOnlyData static switch/mask set, base override flags, query flags and feature/quality levels",
            "defaults_overrides": "FMaterialParameterInfo GlobalParameter/INDEX_NONE; static Value/bOverride false; scalar0, vectorForceInit, texture nullptr. Exact serialized fields retained below, not fabricated decoded shader values. Scalar AtlasData remains typed metadata for the independent parent shader consumer",
            "branch": "GameThread_GetParameterValue requires IsOverride AND IsValid AND exact ParameterInfo. Numeric parameters always valid; texture/RVT require nonnull; static overrides require bOverride. Null texture does NOT override inherited parent. Global-only saved inputs require no layer index remap; future non-global/layer inputs reject",
            "ordering": "GetMaterialInheritanceChain retains child-to-parent instances and first available CachedExpressionData. CheckNonOverrides reads cached defaults; local index0 overrides only with CheckInstanceOverrides; parent indices still checked. First valid override wins. Base properties updated parent-first; only individual enabled flags override, disabled serialized values do not. GetMaterialResource uses local static permutation only bHasStaticPermutationResource, else delegates parent",
            "time": "Saved post-load MI baseline; parent property cache established by PostLoad/material update context. Game/render-thread parameter updates and query flags are typed external state, not assumed asset-static forever",
            "units": "Scalar/vector/LinearColor/raw parameter identity types; no gamma conversion or normalized material-value assumption",
            "space": "No hidden world/local transform in instance chain; parent shader owns spatial interpretation",
            "rng": "No RNG",
            "state": "Parent/base/static-owner chain and parameter records below. Cycles/missing parent would use source default Surface; this bounded importer rejects unbound/cyclic saved chains instead of falsely assigning a donor material",
            "outputs": "Source-derived MI override/delegation and static resource-owner contract; NOT compiled base shader, texture sampling, draw output or target-RHI parity",
            "side_effects": "Source base-property cache/resource update ownership; no particle spawn or authoritative world mutation",
            "resource_binding": "Exact original package bytes verified against compact contents. Native base/static-owner identity corroborates27/28. Non-static missing own receipt is source parent delegation, not proof of missing texture/shader. Independent required base material/shader and renderer-resource rows remain OPEN until their own full proofs",
            "typed_external_inputs": "Actual query flags, current override arrays/parent cache, feature/quality and thread publication; texture/font resource validity and parent shader evaluation are independent requirements. Saved fields do not prove future dynamic state",
            "parent_base_requirement": base_key, "chain": row, "native_chain": native,
        }
        refs = ["UE_COMMIT:"+UE_COMMIT, "ORIGINAL_ARCHIVE_SHA256:"+ARCHIVE,
                "MI_VERIFIED_AUDIT_SHA256:"+audit_sha, "INDEPENDENT_REQUIRED_BASE:"+base_key]
        refs += [p+":sha256="+h for p,h in SOURCES.items()]
        publish_version_proof(data, key, version, rule, refs,
                              ["test_ue_stage2_material_instance_chain.py"], "ue_stage2_mi_chain_source_v1")
    return data


def resolve_chain(path, objects):
    chain, seen, static_owner = [], set(), None
    while True:
        if path in seen:
            raise ValueError("MI_PARENT_CYCLE_SOURCE_USES_DEFAULT_SURFACE")
        seen.add(path)
        if path not in objects:
            raise ValueError("MI_PARENT_PACKAGE_MISSING:" + path)
        obj = objects[path]
        if obj["class"] == BASE:
            return {"instances": chain, "base": path, "static_owner": static_owner or path}
        if obj["class"] != MI:
            raise ValueError("MI_PARENT_CLASS_UNSUPPORTED")
        values = validate_instance(props(obj))
        if values["has_static_resource"] and static_owner is None:
            static_owner = path
        chain.append({"path": path, **values})
        path = values["parent"]


def build(data, source_root, export_cache, index, effect_prefix=None):
    if data["stage2_native_source_batch"]["ue_commit"] != UE_COMMIT:
        raise ValueError("MI_SOURCE_COMMIT_CHANGED")
    root = source_root / UE_COMMIT / "Engine/Source/Runtime/Engine"
    for name, expected in SOURCES.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError("MI_SOURCE_IDENTITY_CHANGED:" + name)
    manifest = json.loads((export_cache / "manifest.json").read_bytes())
    if manifest["source_sha256"] != ARCHIVE:
        raise ValueError("MI_EXPORT_ARCHIVE_CHANGED")
    objects, files = {}, {}

    def load(path):
        package = path.split(".", 1)[0]
        item = index["packages"].get(package)
        if not item or item.get("status") != "EXPORTED":
            raise ValueError("MI_PACKAGE_NOT_EXPORTED:" + package)
        member = item["file"]
        if not member.startswith("packages/") or ".." in Path(member).parts or member not in manifest["files"]:
            raise ValueError("MI_PACKAGE_IDENTITY_UNRESOLVED")
        if member in files:
            return
        raw = (export_cache / member).read_bytes()
        doc = read_cached(export_cache / member)
        if doc.get("package") != package:
            raise ValueError("MI_PACKAGE_OWNER_CHANGED")
        files[member] = {"cache_sha256": hashlib.sha256(raw).hexdigest(), **manifest["files"][member]}
        for obj in doc["objects"]:
            if obj.get("class") in (MI, BASE, EDITOR):
                if obj["path"] in objects:
                    raise ValueError("MI_DUPLICATE_OBJECT_PATH")
                objects[obj["path"]] = obj

    selected = []
    for key, row in data["stage2_active_dependency_worklist"]["items"].items():
        if row["kind"] != "MATERIAL_CHAIN_OBJECT":
            continue
        if effect_prefix and not any(e.startswith(effect_prefix) for e in row["effect_refs"]):
            continue
        load(row["key"])
        if objects.get(row["key"], {}).get("class") == MI:
            selected.append((key, row))
    for _, row in selected:
        cursor, seen = row["key"], set()
        while cursor not in seen:
            seen.add(cursor)
            load(cursor)
            obj = objects[cursor]
            if obj["class"] == BASE:
                break
            cursor = reference(props(obj).get("Parent"))
    result = {key: {"effect_refs": row["effect_refs"], **resolve_chain(row["key"], objects)}
              for key, row in selected}
    for resolved in result.values():
        for instance in resolved["instances"]:
            instance["editor_static"] = editor_static_parameters(props(objects[instance["path"]]), objects)
    return {"status": "CHAIN_RESOLUTION_AUDIT_NOT_MATERIAL_SHADER_PARITY", "proof_credit": 0,
            "ue_commit": UE_COMMIT, "source_hashes": SOURCES, "archive_sha256": ARCHIVE,
            "package_inputs": files, "instances": result, "instance_count": len(result),
            "remaining_required": ["PARENT_SHADER_SEMANTICS", "TEXTURE_SAMPLING",
                                   "RENDERER_PARAMETER_BINDING", "TARGET_RUNTIME_VISUAL_PROOF"],
            "defaults": {"parameter_info": "GlobalParameter/INDEX_NONE",
                         "static_switch": "Value=false,bOverride=false (not dynamic scalar override policy)",
                         "base_properties": "individual override flags=false; inherited when disabled",
                         "scalar": "constructor 0; AtlasData retained, NOT resolved curve sampling",
                         "vector": "ForceInit; no invented alpha=1",
                         "texture": "nullptr; not invented replacement texture"},
            "ordering": "local then parent override; current local only with CheckInstanceOverrides; cached defaults only with CheckNonOverrides; no missing parameter synthesized"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("ledger", "source-root", "export-cache", "index", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--effect-prefix")
    parser.add_argument("--original-archive", type=Path)
    parser.add_argument("--variant-cache", type=Path)
    args = parser.parse_args()
    packet = build(json.loads(args.ledger.read_bytes()), args.source_root, args.export_cache,
                   json.loads(args.index.read_bytes()), args.effect_prefix)
    if args.original_archive:
        packet["original_package_verification"] = verify_original_packages(
            args.original_archive, args.export_cache, packet["package_inputs"])
    if args.variant_cache:
        packet["native_chain_comparison"] = compare_native_chains(packet, args.variant_cache,
            json.loads(args.ledger.read_bytes())["stage2_material_variant_acquisition"])
    write_json(args.out, packet)
    print(json.dumps({"status": packet["status"], "instances": packet["instance_count"],
                      "proof_credit": 0, "out": str(args.out)}))


if __name__ == "__main__":
    main()
