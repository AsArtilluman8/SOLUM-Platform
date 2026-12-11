#!/usr/bin/env python3
"""Read-only pinned renderer-owner audit; no ledger publication or runtime claim."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

import ue_stage2_renderer_policy_contract as policy
from ue_stage2_status_ready import version_rule_proven, publish_version_proof

VERSION, COMMIT, SOURCE_DIR = policy.VERSION, policy.COMMIT, policy.SOURCE_DIR
CLASSES = tuple(policy.SOURCES)
FILES = {
    "NiagaraRenderer.cpp": policy.CONFIG_SOURCES["NiagaraRenderer.cpp"],
    "NiagaraRendererMeshes.cpp": policy.SOURCES[CLASSES[0]][1],
    "NiagaraRendererSprites.cpp": policy.SOURCES[CLASSES[1]][1],
    "NiagaraMeshRendererProperties.cpp": policy.EXTRA_SOURCES["NiagaraMeshRendererProperties.cpp"],
    "NiagaraSpriteRendererProperties.cpp": policy.EXTRA_SOURCES["NiagaraSpriteRendererProperties.cpp"],
}
ROUTES = {
    "NiagaraRenderer.cpp": (
        "Data.CPUParticleData->AddReadRef();", "Data.CPUParticleData->ReleaseReadRef();",
        "Ret = Data.GPUExecContext->GetDataToRender(bIsLowLatencyTranslucent);",
        "delete DynamicDataRender;", "ReleaseRenderThreadResources();",
        "return bLocalSpace || Proxy->GetProxyDynamicData().bUseCullProxy;"),
    "NiagaraRendererMeshes.cpp": (
        "SourceMode = Properties->SourceMode;", "DataToRender->GetNumInstances() == 0",
        "DataInterfacesBound = ParameterData.GetDataInterfaces();",
        "ParameterDataBound = ParameterData.GetParameterDataArray();",
        "PrepareParticleMeshRenderData(ParticleMeshRenderData, ViewFamily, Collector, DynamicDataRender, SceneProxy, false);",
        "ParticleMeshRenderData.bNeedsCull = bEnableCulling && !ParticleMeshRenderData.bUseGPUScene;",
        "CanAcquireCulledEntry()", "GetCurrentFirstLODIdx(MeshData.MinimumLOD)",
        "ProcessMaterialParameterBindings(Properties->MaterialParameters, Emitter, MakeArrayView(BaseMaterials_GT));"),
    "NiagaraRendererSprites.cpp": (
        "SourceMode = Properties->SourceMode;", "DataToRender->GetNumInstances() > 0",
        "DataInterfacesBound = ParameterData.GetDataInterfaces();",
        "ParameterDataBound = ParameterData.GetParameterDataArray();",
        "PrepareParticleSpriteRenderData(ParticleSpriteRenderData, DynamicDataRender, SceneProxy);",
        "ParticleSpriteRenderData.bNeedsCull = bEnableCulling;",
        "CanAcquireCulledEntry()", "check(BaseMaterials_GT.Num() == 1);",
        "ProcessMaterialParameterBindings(Properties->MaterialParameters, Emitter, MakeArrayView(BaseMaterials_GT));"),
    "NiagaraMeshRendererProperties.cpp": (
        "FNiagaraRendererMeshes", "MeshProperties.ResolveStaticMesh(Emitter)", "return nullptr;"),
    "NiagaraSpriteRendererProperties.cpp": ("FNiagaraRendererSprites", "NewRenderer->Initialize(this, Emitter, InController);"),
}


def verify_sources(cache):
    for name, expected in FILES.items():
        raw = (cache / SOURCE_DIR / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("RENDERER_CLASS_SOURCE_HASH_CHANGED:" + name)
        text = raw.decode()
        for route in ROUTES[name]:
            if route not in text:
                raise ValueError("RENDERER_CLASS_SOURCE_ROUTE_CHANGED:" + name + ":" + route)


def select_consumers(data, cls):
    items = data["stage2_active_dependency_worklist"]["items"]
    key = "RENDERER_CLASS::/Script/Niagara." + cls
    row = items[key]
    expected = set(row["effect_refs"]) & {
        e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION}
    consumers, dependencies = [], set()
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if (not emitter["enabled"] or props.get("bIsEnabled") != "True"
                        or renderer["class"] != "/Script/Niagara." + cls):
                    continue
                if props.get("SourceMode") != "Particles":
                    raise ValueError("RENDERER_CLASS_UNASSESSED_SOURCE_MODE:" + renderer["path"])
                for prop in props:
                    dependency = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::" + prop
                    if dependency not in items:
                        raise ValueError("RENDERER_CLASS_PROPERTY_REQUIREMENT_MISSING:" + dependency)
                    proof = items[dependency]["control"]["version_proofs"].get(VERSION)
                    if proof is None or not version_rule_proven(proof):
                        raise ValueError("RENDERER_CLASS_PROPERTY_NOT_PROVEN:" + dependency)
                    dependencies.add(dependency)
                consumers.append({"effect": effect["asset_path"], "renderer": renderer["path"],
                                  "source_properties_sha256": hashlib.sha256(json.dumps(
                                      props, sort_keys=True, separators=(",", ":")).encode()).hexdigest()})
    if not consumers or {c["effect"] for c in consumers} != expected:
        raise ValueError("RENDERER_CLASS_ACTIVE_SCOPE_JOIN_CHANGED:" + key)
    paths = [c["renderer"] for c in consumers]
    if len(paths) != len(set(paths)):
        raise ValueError("RENDERER_CLASS_DUPLICATE_CONSUMER")
    return key, consumers, sorted(dependencies)


def load_raw_roots(data, archive, index_path):
    """One streamed read of the existing archive; no extraction or duplicated cache."""
    with archive.open("rb") as stream:
        archive_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if archive_sha != data["stage2_active_dependency_worklist"]["source_archive_sha256"]:
        raise ValueError("RENDERER_CLASS_RAW_ARCHIVE_CHANGED")
    index = json.loads(index_path.read_text())
    wanted = {r["file"]: r for r in index["roots"] if r["saved_engine"] == VERSION}
    expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION}
    if {r["asset_path"] for r in wanted.values()} != expected:
        raise ValueError("RENDERER_CLASS_RAW_INDEX_SCOPE_CHANGED")
    roots, refs = {}, []
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if name not in wanted or not member.isfile():
                continue
            raw = stream.extractfile(member).read()
            doc = json.loads(raw)
            root = wanted[name]
            if (doc["system"]["path"] != root["asset_path"] or
                    not re.fullmatch(r"5\.1\.1-23901901\s*\+{2,3}UE5\+Release-5\.1", doc["engine_version"])):
                raise ValueError("RENDERER_CLASS_RAW_ROOT_IDENTITY_CHANGED")
            roots[root["asset_path"]] = doc
            refs.append("RAW_EDITOR_ROOT:" + name + ":sha256=" + hashlib.sha256(raw).hexdigest())
    if set(roots) != expected:
        raise ValueError("RENDERER_CLASS_RAW_ROOT_MISSING")
    return roots, refs


def verify_raw_consumer(effect, emitter, renderer, actual_owner, actual):
    targets = [p["value_ue_text"] for p in actual_owner["selected_data"]["properties"] if p["name"] == "SimTarget"]
    if (actual_owner["enabled"] != emitter["enabled"] or
            actual_owner["instance"] != emitter["instance"] or
            actual_owner["selected_version"] != emitter["selected_version"] or
            targets != [emitter["sim_target"]] or actual["path"] != renderer["path"] or
            actual["class"] != renderer["class"]):
        raise ValueError("RENDERER_CLASS_RAW_OWNER_JOIN_CHANGED")
    # Current post-load typed reflected values, not serialized/deprecated guesses.
    raw_props = {}
    for prop in actual["properties"]:
        if prop["name"] in raw_props:
            raise ValueError("RENDERER_CLASS_RAW_PROPERTY_DUPLICATE")
        if not prop.get("type") or not prop.get("owner_type"):
            raise ValueError("RENDERER_CLASS_RAW_PROPERTY_TYPE_MISSING")
        raw_props[prop["name"]] = prop["value_ue_text"]
    for name, selected in renderer["source_properties"].items():
        if raw_props.get(name) != selected:
            raise ValueError("RENDERER_CLASS_RAW_CURRENT_PROPERTY_CHANGED:" + name)


def join_raw(data, roots):
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        raw = roots[effect["asset_path"]]
        entries = [(r["path"], (e, r)) for e in raw["emitters"] for r in e["renderers"]]
        lookup = dict(entries)
        if len(entries) != len(lookup):
            raise ValueError("RENDERER_CLASS_RAW_RENDERER_DUPLICATE")
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                if (emitter["enabled"] and renderer["source_properties"].get("bIsEnabled") == "True"
                        and renderer["class"].split(".")[-1] in CLASSES):
                    if renderer["path"] not in lookup:
                        raise ValueError("RENDERER_CLASS_RAW_RENDERER_MISSING")
                    verify_raw_consumer(effect, emitter, renderer, *lookup[renderer["path"]])


def audit(data, cache, roots=None, raw_refs=()):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("RENDERER_CLASS_COMMIT_CHANGED")
    verify_sources(cache)
    if roots is not None:
        join_raw(data, roots)
    bundles = {}
    for cls in CLASSES:
        key, consumers, dependencies = select_consumers(data, cls)
        bundles[key] = {
            "selected_consumers": consumers, "required_proven_properties": dependencies,
            "owner": "FNiagaraRendererMeshes" if cls == CLASSES[0] else "FNiagaraRendererSprites",
            "factory": ("First resolved Meshes entry constructs and Initializes native owner; none resolves => nullptr"
                        if cls == CLASSES[0] else "Construct native sprite owner then Initialize"),
            "dynamic_data": "EnabledBinding false suppresses; disallowed cull proxy suppresses. Particle mode requires nonempty data (Mesh GT bypasses empty-count check for GPU; Sprite GT permits GPU branch). Base Initialize obtains GetUsedMaterials; invalid material usage becomes default Surface material, valid materials may use controller override/MID. Copy renderer-bound DI/object/parameter arrays; material usage validated; material parameter bindings executed when present.",
            "buffer_lifetime": "CPU dynamic data retains current simulation buffer AddReadRef/ReleaseReadRef; GPU retains execution context and requests normal/low-latency rendering buffer. Replacing dynamic data deletes old; destructor releases renderer-thread resources and clears data.",
            "render_selection": "Prepare validates dynamic data and compute interface, nonempty particle buffer. Sprite low latency requires translucent blend, setting enabled, no volumetric-shadow cast. Mesh additionally requires materials, GPU translucent data availability, and all materials unable to render before FXPostOpaque; one early material disables low latency for the whole renderer. Parameter-store visibility tag can suppress. Per-view visibility routes batches. Saved property contracts select attributes, facing, sorting, UV and section/material bindings.",
            "sorting": "Custom sort chooses custom layout; missing GPU attribute offset disables sorting. CPU/GPU sorting and culling depend on platform support, counter acquisition phase and CPU-to-GPU thresholds. Mesh GPUScene bypasses Niagara sort-pass culling; no unconditional sorted draw assumption.",
            "mesh_resource_boundary": "Mesh Initialize binds native RenderData, minimum LOD, transforms and material remap. Draw uses GetCurrentFirstLODIdx(MinimumLOD), not hardcoded LOD0. Native section receipts are not source-MeshDescription GLB parity.",
            "unclosed_boundaries": ["Raw post-load selection join " + ("VERIFIED" if roots is not None else "NOT_VERIFIED"),
                                    "Required material/resource items remain independent; shader/RHI/cooked geometry and observed SOLUM execution are not proven by this audit",
                                    "GPU execution context buffer publication and renderer scheduling remain their own source/runtime inputs"],
        }
    return {"status": "SOURCE_OWNER_AUDIT_REVIEW_REQUIRED", "proof_credit": 0,
            "version": VERSION, "commit": COMMIT, "bundles": bundles,
            "source_refs": [str(SOURCE_DIR/name) + "@" + COMMIT + "#sha256=" + sha
                            for name, sha in FILES.items()] + list(raw_refs)}


def build_proof(data, cache, roots, raw_refs):
    """Parent-reviewed in-memory candidate only. This module never writes ledger."""
    if roots is None or len(raw_refs) != 28:
        raise ValueError("RENDERER_CLASS_RAW_PROOF_REQUIRED")
    report = audit(data, cache, roots, raw_refs)
    for key, bundle in report["bundles"].items():
        rule = {
            "inputs": "Exact enabled UE5.1.1 Mesh/Sprite renderer class and post-load properties, selected emitter version/SimTarget, current renderer-bound parameter store, dataset, scene proxy/compute interface, views and runtime platform settings",
            "defaults_overrides": "Exact raw Editor properties joined by root/emitter/renderer identity; no generic constructor defaults substituted. " + bundle["factory"],
            "branch": bundle["dynamic_data"] + " " + bundle["render_selection"],
            "ordering": "CreateEmitterRenderer→Initialize materials/mesh metadata→GenerateDynamicData→SetDynamicData_RenderThread→PrepareParticleRenderData→PrepareParticleRenderBuffers→per-view mesh batches. " + bundle["sorting"],
            "time": "Current CPU buffer or source-selected GPU rendering buffer at renderer submission; low-latency eligibility depends on blend/render phase/shadow context. Not particle lifetime, not guessed per-frame cadence. Simulation buffer publication is external input",
            "units": "Source UE positions/distances world units; counts/indices int; material/attribute scalar/vector/quaternion types retained by independent proven property contracts",
            "space": "UseLocalSpace is emitter bLocalSpace OR cull proxy; source property transform/facing contracts remain authoritative. Per-view camera/scene LWC state is external, not baked geometry motion",
            "rng": "Renderer owner route introduces no simulation random draws; MaterialRandomBinding and other attributes consume provided particle state under their independent property contracts",
            "state": bundle["buffer_lifetime"],
            "outputs": "Source native Mesh/Sprite owner route, enabled suppression, selected current particle buffer and per-view draw submissions. Not rendered pixel, cooked payload or SOLUM executor parity",
            "side_effects": "Renderer resource initialization/release, dynamic-data ownership/read references, material parameter updates and scene draw collection; no new particle spawn/integration or authoritative world mutation",
            "resource_binding": "43 Mesh or46 Sprite selected property proofs joined; exact typed raw-current values preserved. Material/resource requirements stay independent. " + bundle["mesh_resource_boundary"],
            "typed_external_inputs": "Current dataset layout/attributes and parameter bytes, GPU context selected buffer, feature/platform sorting+culling support, counters/threshold CVars, view visibility/stereo, material blend/render phase, native mesh current/minLOD and render buffers. Raw property identity alone supplies no observed frame state",
            "required_property_keys": bundle["required_proven_properties"],
            "selected_consumers": bundle["selected_consumers"],
        }
        publish_version_proof(data, key, VERSION, rule, report["source_refs"],
                              ["test_ue_stage2_mesh_sprite_class_audit.py:saved_sources_and_raw_join"],
                              "ue_stage2_mesh_sprite_class_owner_v1")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.ledger.read_text()), args.ue_source), indent=2))


if __name__ == "__main__":
    main()
