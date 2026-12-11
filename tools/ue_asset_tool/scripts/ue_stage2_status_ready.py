#!/usr/bin/env python3
"""Derive Stage-2 STATUS/READY from the existing all-50 requirements ledger.

This is an inventory and acquisition router, never a UE behavior/parity claim.
No Editor process, network request, asset re-export, or SOLUM runtime is used.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile


ROUTES = {
    "COMPILED_DI_CLASS": "GH+EDITOR",
    "COMPILED_EXTERNAL_FUNCTION": "GH+EDITOR",
    "COMPILED_EXTERNAL_OWNER": "GH+EDITOR",
    "EMITTER_SIM_PROPERTY": "GH+EDITOR",
    "EVENT_DATASET_COMPILED_EVENT_READS": "GH+EDITOR",
    "EVENT_DATASET_COMPILED_EVENT_WRITES": "GH+EDITOR",
    "GRAPH_FUNCTION_VERSION": "GH+SAVED_GRAPH+COMPILED",
    "NESTED_GRAPH_FUNCTION_VERSION": "GH+SAVED_GRAPH+COMPILED",
    "INLINE_CUSTOM_HLSL": "SAVED_GRAPH+GH_CONTEXT",
    "INACTIVE_RENDERER": "NOT_REQUIRED_AUTHORED_DISABLED",
    "MATERIAL_CHAIN_OBJECT": "EDITOR+HOST",
    "MATERIAL_COOK_EFFECT": "EDITOR+HOST",
    "MATERIAL_SERIALIZED_REFERENCE_CANDIDATE": "EDITOR_IF_SELECTED",
    "REACHABLE_SCRIPTLESS_SIGNATURE": "GH+EDITOR",
    "RENDERER_CLASS": "GH+EDITOR",
    "RENDERER_PROPERTY": "GH+EDITOR",
    "RENDERER_RESOURCE": "EDITOR+HOST",
    "SERIALIZED_DI_OBJECT_CANDIDATE": "EDITOR_IF_SELECTED",
    "SIM_TARGET": "GH+EDITOR",
    "SOURCE_COMPONENT_INSTANCE": "EDITOR+HOST",
    "SOURCE_VERSION_BOUNDARY": "GH_ORIGINAL_VERSION",
    "STAGE_USAGE": "GH+SAVED_GRAPH+COMPILED",
    "SYSTEM_OWNER_ACTIVATION": "GH+EDITOR",
    "USER_PARAMETER": "EDITOR+HOST",
}
CANDIDATES = {"SERIALIZED_DI_OBJECT_CANDIDATE",
              "MATERIAL_SERIALIZED_REFERENCE_CANDIDATE"}
CONDITIONAL = {"NESTED_GRAPH_FUNCTION_VERSION", "INLINE_CUSTOM_HLSL",
               "REACHABLE_SCRIPTLESS_SIGNATURE", "MATERIAL_CHAIN_OBJECT",
               "RENDERER_RESOURCE", "SOURCE_COMPONENT_INSTANCE", "USER_PARAMETER"}
FINAL_CHECK = "SOURCE_CONTRACT_PASS"
HASH = re.compile(r"^[0-9a-f]{64}$")
RULE_FIELDS = ("inputs", "defaults_overrides", "branch", "ordering", "time",
               "units", "space", "rng", "state", "outputs", "side_effects",
               "resource_binding", "typed_external_inputs")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def acquisition_status(data):
    """Read acquisition metadata, never turn a job into source proof."""
    active = [data.get(name, {}) for name in ('stage2_material_variant_acquisition',
              'stage2_selected_shader_debug_acquisition')
              if data.get(name, {}).get('status') in {'SUBMITTED', 'QUEUED', 'RUNNING'}]
    if not active:
        return "NONE", "NOT_APPLICABLE"
    identities = []
    for job in active:
        ref, version = job.get("remote_ref"), job.get("version")
        if not isinstance(ref, str) or not ref.startswith("/code/") or type(version) is not int or version < 1:
            raise ValueError("ACQUISITION_REMOTE_IDENTITY_MISSING")
        identities.append(ref + '@' + str(version))
    return ';'.join(sorted(set(identities))), 'UNKNOWN'


def add_inline_hlsl(worklist):
    """Turn each captured custom-HLSL boundary into an item in the same list."""
    items = worklist["items"]
    for parent_key, parent in list(sorted(items.items())):
        if parent["kind"] not in {"GRAPH_FUNCTION_VERSION",
                                  "NESTED_GRAPH_FUNCTION_VERSION"}:
            continue
        graph = parent.get("source_graph", {})
        for node in graph.get("custom_hlsl_nodes", []):
            key = "INLINE_CUSTOM_HLSL::" + parent["key"] + ":" + node["node_guid"]
            row = {
                "kind": "INLINE_CUSTOM_HLSL", "key": key.split("::", 1)[1],
                "effect_refs": parent["effect_refs"],
                "source_versions": parent["source_versions"],
                "evidence": ["stage2_active_dependency_worklist.items[" + parent_key +
                             "].source_graph.custom_hlsl_nodes"],
                "states": ["EXACT_BODY_CAPTURED_EXECUTION_SEMANTICS_UNASSESSED"],
                "details": ["code_sha256=" + node["code_sha256"]],
                "source_graph_sha256": graph["graph_sha256"],
                "code_sha256": node["code_sha256"],
            }
            existing = items.get(key)
            if existing is not None:
                for field, value in row.items():
                    if existing.get(field) != value:
                        raise ValueError("INLINE_HLSL_IDENTITY_CHANGED:" + key)
            else:
                items[key] = row
                for effect in row["effect_refs"]:
                    worklist["per_effect_item_ids"][effect].append(key)
    for effect in worklist["per_effect_item_ids"]:
        worklist["per_effect_item_ids"][effect] = sorted(set(
            worklist["per_effect_item_ids"][effect]))
    worklist["items"] = dict(sorted(items.items()))
    worklist["items_total"] = len(items)
    worklist["item_counts_by_kind"] = dict(sorted(Counter(
        row["kind"] for row in items.values()).items()))


def add_inactive_renderers(data, worklist):
    """Record disabled renderers explicitly without making them required work."""
    items = worklist["items"]
    for effect in data["effects"]:
        root = effect["asset_path"]
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                if emitter["enabled"] and renderer["source_properties"].get(
                        "bIsEnabled") == "True":
                    continue
                key = "INACTIVE_RENDERER::" + renderer["path"]
                reason = ("PARENT_EMITTER_DISABLED" if not emitter["enabled"]
                          else "RENDERER_BISENABLED_FALSE")
                row = {"kind": "INACTIVE_RENDERER", "key": renderer["path"],
                       "effect_refs": [root],
                       "source_versions": [effect["saved_engine"]],
                       "evidence": ["effects[].emitters[].enabled;"
                                    "effects[].emitters[].renderers[].source_properties.bIsEnabled"],
                       "states": ["AUTHORED_INACTIVE"], "details": [reason]}
                existing = items.get(key)
                if existing is not None:
                    for field, value in row.items():
                        if existing.get(field) != value:
                            raise ValueError("INACTIVE_RENDERER_IDENTITY_CHANGED:" + key)
                else:
                    items[key] = row
                    worklist["per_effect_item_ids"][root].append(key)
    for root in worklist["per_effect_item_ids"]:
        worklist["per_effect_item_ids"][root] = sorted(set(
            worklist["per_effect_item_ids"][root]))
    worklist["items"] = dict(sorted(items.items()))
    worklist["items_total"] = len(items)
    worklist["item_counts_by_kind"] = dict(sorted(Counter(
        row["kind"] for row in items.values()).items()))


def identity(worklist, row):
    return "S2-" + digest({
        "kind": row["kind"], "owner": row["key"],
        "source_versions": row["source_versions"],
        "source_archive_sha256": worklist["source_archive_sha256"],
        "graph_sha256": row.get("source_graph", {}).get("graph_sha256"),
        "code_sha256": row.get("code_sha256"),
    })[:24]


def version_identity(worklist, row, version):
    return "S2V-" + digest({
        "kind": row["kind"], "owner": row["key"],
        "source_version": version,
        "source_archive_sha256": worklist["source_archive_sha256"],
        "graph_sha256": row.get("source_graph", {}).get("graph_sha256"),
        "code_sha256": row.get("code_sha256"),
    })[:24]


def direct_graph_by_effect(data):
    return {effect["asset_path"]: {
        call["script_path"] + "@" + call["selected_version"]
        for stage in effect["stages"] for call in stage.get("module_calls", [])}
        for effect in data["effects"]}


def inventory(row, effect, direct):
    kind = row["kind"]
    if kind == "INACTIVE_RENDERER":
        return "INACTIVE"
    if kind in CANDIDATES:
        return "CANDIDATE"
    if kind == "GRAPH_FUNCTION_VERSION" and row["key"] not in direct[effect]:
        return "CONDITIONAL"
    return "CONDITIONAL" if kind in CONDITIONAL else "SELECTED"


def default_state(worklist, row, stable_id, effect_inventory):
    boundary = row["kind"] == "SOURCE_VERSION_BOUNDARY"
    return {
        "id": stable_id,
        "inventory_by_effect": effect_inventory,
        "inventory_reason": ("AUTHORED_RENDERER_OR_PARENT_EMITTER_DISABLED"
                             if row["kind"] == "INACTIVE_RENDERER" else
                             "SERIALIZED_REFERENCE_NOT_ACTIVE_PROOF"
                             if row["kind"] in CANDIDATES else
                             "SAVED_GRAPH_REACHABLE_NOT_COMPILED_BRANCH_PROOF"
                             if "CONDITIONAL" in effect_inventory.values() else
                             "SELECTED_COMPILED_OR_ENABLED_OWNER"),
        "acquisition_route": ROUTES[row["kind"]],
        "ue_rule": "VERSION_BOUNDARY" if boundary else "UNASSESSED",
        "solum_map": "UNASSESSED", "check": "NOT_RUN",
        "blocker": "NONE",
        "evidence_refs": [], "writer": "stage2_status_ready_v1",
        "generation": 1,
        "incoming_graph_edges": [], "outgoing_graph_edges": [],
        "version_proofs": {version: {
            "id": version_identity(worklist, row, version),
            "source_version": version,
            "ue_rule": "VERSION_BOUNDARY" if boundary else "UNASSESSED",
            "check": "NOT_RUN", "evidence_refs": [], "test_refs": [],
            "rule": {}, "blocker": "NONE", "writer": "stage2_status_ready_v1",
            "generation": 1,
        } for version in row["source_versions"]},
    }


def version_rule_proven(proof):
    return (proof["ue_rule"] == "PROVEN" and
            proof["check"] == FINAL_CHECK and
            bool(proof["evidence_refs"]) and bool(proof["test_refs"]) and
            proof["blocker"] == "NONE" and
            all(proof["rule"].get(field) not in (None, "", [], {})
                for field in RULE_FIELDS))


def publish_version_proof(data, item_key, source_version, rule, evidence_refs,
                          test_refs, writer):
    """Publish one exact-version source contract, never a whole merged item."""
    row = data["stage2_active_dependency_worklist"]["items"][item_key]
    proof = row["control"]["version_proofs"][source_version]
    candidate = dict(proof, ue_rule="PROVEN", check=FINAL_CHECK,
                     rule=rule, evidence_refs=sorted(set(evidence_refs)),
                     test_refs=sorted(set(test_refs)), blocker="NONE",
                     writer=writer)
    if not version_rule_proven(candidate):
        raise ValueError("STAGE22_INCOMPLETE_SOURCE_CONTRACT:" + proof["id"])
    if proof != candidate:
        candidate["generation"] = proof["generation"] + 1
        row["control"]["version_proofs"][source_version] = candidate
    return candidate["id"]


def write_atomic(path, original_bytes, data):
    if path.read_bytes() != original_bytes:
        raise ValueError("STAGE2_LEDGER_CONCURRENT_WRITER_CHANGED")
    with tempfile.NamedTemporaryFile("wb", dir=path.parent,
                                     prefix=".stage2_status_", suffix=".json",
                                     delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(canonical(data) + b"\n")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


def mechanism_specs(row, worklist):
    """Research owners, not assertions that two authored recipes are equivalent."""
    kind, key = row["kind"], row["key"]
    if kind in CANDIDATES or kind == "INACTIVE_RENDERER":
        return []
    if kind in {"GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION"}:
        graph = row["source_graph"]
        specs = [("GRAPH", "COMPOSITION_CALL")]
        specs += [("OP", op) for op in sorted(
            graph["output_connected_operation_counts_unpruned"])]
        # Input/output/reroute/comment nodes are graph wiring, not new effects.
        specs += [("NODE", node) for node in sorted(graph["node_classes"])
                  if node not in {"NiagaraNodeInput", "NiagaraNodeOutput",
                                  "NiagaraNodeReroute", "EdGraphNode_Comment",
                                  "NiagaraNodeOp"}]
        return specs
    if kind == "RENDERER_PROPERTY":
        owner, prop = key.split("::", 1)
        name = owner.rsplit(".", 1)[-1]
        if prop.endswith("Binding") or prop in {"PropertyBindings", "MaterialParameterBindings"}:
            role = "ATTRIBUTE_BINDING"
        elif prop in {"Material", "OverrideMaterials", "MaterialParameters", "ParticleMesh", "Meshes"}:
            role = "RESOURCE_SELECTION"
        elif "Sort" in prop:
            role = "SORTING"
        elif "Distance" in prop or "Culling" in prop:
            role = "DISTANCE_CULLING"
        elif "SubImage" in prop or "Flipbook" in prop:
            role = "SUBIMAGE"
        elif "UV" in prop or "U0" in prop or "U1" in prop or "V0" in prop or "V1" in prop:
            role = "UV_MAPPING"
        elif "MotionVector" in prop:
            role = "MOTION_VECTOR"
        elif prop in {"bIsEnabled", "RendererVisibility", "SourceMode", "RendererVisibilityTagBinding"}:
            role = "VISIBILITY_OR_SOURCE"
        else:
            role = "PROPERTY_" + prop  # no guessed equivalence
        return [("RENDERER", name + ":" + role)]
    if kind == "EMITTER_SIM_PROPERTY":
        return [("EMITTER", key.split("=", 1)[0])]
    if kind in {"COMPILED_EXTERNAL_FUNCTION", "COMPILED_EXTERNAL_OWNER"}:
        return [("EXTERNAL", key)]
    if kind == "COMPILED_DI_CLASS":
        return [("DATA_INTERFACE", key.rsplit(".", 1)[-1])]
    if kind == "REACHABLE_SCRIPTLESS_SIGNATURE":
        # Node suffixes and aliases can select different overloads.
        return [("SCRIPTLESS", key.rsplit(":", 1)[-1])]
    if kind == "INLINE_CUSTOM_HLSL":
        return [("HLSL", row["code_sha256"])]
    if kind == "RENDERER_RESOURCE":
        role = ("MATERIAL" if "/Materials/" in key or key.rsplit("/", 1)[-1].startswith(("M_", "MI_"))
                else "MESH" if "/Meshes/" in key or "/BasicShapes/" in key or "/EngineMeshes/" in key
                else "TEXTURE" if "/Textures/" in key
                else "UNCLASSIFIED")
        return [("RESOURCE", role)]
    if kind == "MATERIAL_CHAIN_OBJECT":
        return [("MATERIAL", "CHAIN_RESOLUTION")]
    if kind == "MATERIAL_COOK_EFFECT":
        return [("MATERIAL", "SELECTED_COOK_OUTPUT")]
    if kind == "USER_PARAMETER":
        return [("OWNER_INPUT", key.rsplit("::", 1)[-1])]
    if kind == "SOURCE_COMPONENT_INSTANCE":
        return [("OWNER_INPUT", "COMPONENT_INSTANCE")]
    if kind == "SYSTEM_OWNER_ACTIVATION":
        return [("OWNER_INPUT", "SYSTEM_ACTIVATION")]
    if kind in {"STAGE_USAGE", "SIM_TARGET", "RENDERER_CLASS",
                "EVENT_DATASET_COMPILED_EVENT_READS",
                "EVENT_DATASET_COMPILED_EVENT_WRITES",
                "SOURCE_VERSION_BOUNDARY"}:
        return [(kind, key)]
    raise ValueError("GATE21R_UNROUTED_KIND:" + kind)


def mechanism_source(domain, name, version, worklist, data):
    """Only point at already located UE sources; UNKNOWN is intentional."""
    if domain == "OP":
        source = worklist["operation_source_registry"].get(name)
        if source and version.startswith("5.1.1"):
            return "NiagaraEditor/Private/NiagaraEditorCommon.cpp:" + str(source["line"]) + ":registered " + name
    if domain in {"GRAPH", "NODE"} and version.startswith("5.1.1"):
        node = "NiagaraNodeFunctionCall" if domain == "GRAPH" else name
        if node in {"NiagaraNodeFunctionCall", "NiagaraNodeParameterMapGet",
                    "NiagaraNodeParameterMapSet", "NiagaraNodeStaticSwitch"}:
            return "NiagaraEditor/Private/" + node + ".cpp::Compile"
    if domain in {"STAGE_USAGE", "EMITTER", "SIM_TARGET", "EVENT_DATASET_COMPILED_EVENT_READS",
                  "EVENT_DATASET_COMPILED_EVENT_WRITES"} and version.startswith("5.1.1"):
        return "Niagara/Private/NiagaraEmitterInstance.cpp::Tick"
    if domain == "EXTERNAL" and version.startswith("5.1.1"):
        rule = data["stage2_compiled_domain_inventory"]["external_function_source_rules"].get(name)
        if rule:
            return rule["ue_source"]
    if (domain == "DATA_INTERFACE" and version.startswith("5.1.1") and
            name in {"NiagaraDataInterfaceCurve", "NiagaraDataInterfaceColorCurve",
                     "NiagaraDataInterfaceVectorCurve"}):
        return "Niagara/Private/" + name + ".cpp::UNKNOWN"
    if domain == "RENDERER_CLASS" and version.startswith("5.1.1"):
        suffix = name.rsplit(".", 1)[-1]
        source = {"NiagaraSpriteRendererProperties": "NiagaraRendererSprites.cpp",
                  "NiagaraMeshRendererProperties": "NiagaraRendererMeshes.cpp",
                  "NiagaraRibbonRendererProperties": "NiagaraRendererRibbons.cpp"}.get(suffix)
        if source:
            return "Niagara/Private/" + source + "::UNKNOWN"
    return "UNKNOWN"


def graph_research_theme(key):
    """Routing only: a path label never certifies graph semantics."""
    if any(x in key for x in ("/Modules/Emitter/", "/Modules/System/", "/Update/Lifetime/")):
        return "LIFETIME"
    if any(x in key for x in ("/Modules/Spawn/", "/Modules/Beams/SpawnBeam", "/DynamicInputs/Execution/")):
        return "SPAWN_LOCATION"
    if any(x in key for x in ("/Random", "/UniformRange/", "GetRandomInfo")):
        return "RANDOM"
    if any(x in key for x in ("/Events/", "GenerateLocationEvent", "ReceiveLocationEvent")):
        return "EVENT"
    if any(x in key for x in ("/Forces/", "/Solvers/", "/Velocity/", "/Orientation/",
                                "/Localspace/", "/Transforms/", "/Beams/")):
        return "MOTION_SPACE"
    if any(x in key for x in ("/ValueFromCurve/", "/Update/Color/", "/Update/Size/")):
        return "CURVE_COLOR_SIZE"
    if any(x in key for x in ("/Material/", "/SubUV/", "/Renderers/", "/Audio/")):
        return "PRESENTATION"
    return "GRAPH_COMPOSITION_OTHER"


def derive_mechanism_queue(data, stage21, effect_versions):
    """Compress required links while retaining every versioned, selected recipe."""
    worklist = data["stage2_active_dependency_worklist"]
    groups = {}
    item_group_ids = defaultdict(set)
    excluded = defaultdict(list)
    recipe_index = []
    for key, row in sorted(worklist["items"].items()):
        control = row["control"]
        for effect, status in control["inventory_by_effect"].items():
            if status in {"CANDIDATE", "INACTIVE"}:
                excluded[status].append((control["id"], effect))
        for version in sorted(row["source_versions"]):
            effects = sorted(effect for effect in row["effect_refs"]
                             if effect_versions[effect] == version and
                             control["inventory_by_effect"][effect] in {"SELECTED", "CONDITIONAL"})
            if not effects:
                continue
            specs = mechanism_specs(row, worklist)
            if not specs:
                raise ValueError("GATE21R_REQUIRED_ITEM_UNASSIGNED:" + key)
            ids = []
            for domain, name in specs:
                gid = "M21R-" + digest([domain, name, version])[:20]
                group = groups.setdefault(gid, {
                    "id": gid, "domain": domain, "mechanism": name,
                    "source_version": version, "semantic_status": "UNASSESSED",
                    "behavior": ("Source-versioned " + domain + " mechanism " + name +
                                 "; members are consumers/variants, not proven-equivalent recipes."),
                    "ue_source_file_function": mechanism_source(domain, name, version, worklist, data),
                    "ue_code_question": ("For exact " + version + ", how does " + name +
                                         " read inputs, choose branches, order/time execution and produce outputs/side effects?"),
                    "prerequisite_group_ids": [], "consumer_item_ids": [],
                    "effect_refs": [], "required_effect_links": 0,
                    "selected_effect_links": 0, "conditional_effect_links": 0,
                    "related_materials_shaders_inputs": []})
                group["consumer_item_ids"].append(control["id"])
                group["effect_refs"].extend(effects)
                group["required_effect_links"] += len(effects)
                group["selected_effect_links"] += sum(control["inventory_by_effect"][e] == "SELECTED" for e in effects)
                group["conditional_effect_links"] += sum(control["inventory_by_effect"][e] == "CONDITIONAL" for e in effects)
                if row["kind"] in {"MATERIAL_CHAIN_OBJECT", "MATERIAL_COOK_EFFECT", "RENDERER_RESOURCE",
                                   "USER_PARAMETER", "SOURCE_COMPONENT_INSTANCE"}:
                    group["related_materials_shaders_inputs"].append(row["key"])
                ids.append(gid)
                for effect in effects:
                    item_group_ids[(control["id"], effect)].add(gid)
            if row["kind"] in {"GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION"}:
                recipe_index.append({"item_id": control["id"], "graph_key": key,
                                     "graph_sha256": row["source_graph"]["graph_sha256"],
                                     "source_version": version, "effect_refs": effects,
                                     "research_theme_not_semantic_proof": graph_research_theme(key),
                                     "mechanism_group_ids": sorted(ids),
                                     "outgoing_graph_item_ids": control["outgoing_graph_edges"],
                                     "branch_status": "UNASSESSED"})
    for group in groups.values():
        for field in ("consumer_item_ids", "effect_refs", "related_materials_shaders_inputs"):
            group[field] = sorted(set(group[field]))
    item_by_id = {row["control"]["id"]: row for row in worklist["items"].values()}
    scoped_by_item = defaultdict(set)
    native = data.get("stage2_native_source_batch", {})
    if native.get("ue_commit") == "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        for rule_name, rule in native.get("rules", {}).items():
            for item_key in rule.get("worklist_item_refs", []):
                row = worklist["items"].get(item_key)
                if row is not None:
                    scoped_by_item[(row["control"]["id"],
                                    "5.1.1-23901901 ++UE5+Release-5.1")].add(
                                        "stage2_native_source_batch.rules." + rule_name)
    ue51 = "5.1.1-23901901 ++UE5+Release-5.1"
    particle = data.get("stage2_particle_hlsl_contract", {})
    if (particle.get("status") == "SELECTED_UE511_PARTICLE_HLSL_JOIN_COMPLETE" and
            particle.get("selected_calls_joined") == 371):
        for key, row in worklist["items"].items():
            if (key.startswith("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Lifetime/"
                               "ParticleState.ParticleState@") and ue51 in row["source_versions"]):
                scoped_by_item[(row["control"]["id"], ue51)].add(
                    "stage2_particle_hlsl_contract.source_equations_by_signature")
    curve = data.get("stage2_emitter_sample_curve_packet", {})
    if (curve.get("status") == "UE511_LOADED_UE50_87_DEFAULTS_77_VM_BINDINGS_10_NOT_BOUND" and
            curve.get("ue_version") == ue51):
        if curve.get("item_id") in item_by_id:
            scoped_by_item[(curve["item_id"], ue51)].add(
                "stage2_emitter_sample_curve_packet")
        for row in worklist["items"].values():
            if (row.get("source_graph", {}).get("graph_sha256") ==
                    curve.get("source_graph_sha256") and ue51 in row["source_versions"]):
                scoped_by_item[(row["control"]["id"], ue51)].add(
                    "stage2_emitter_sample_curve_packet.graph_rule")
    for group in groups.values():
        version = group["source_version"]
        proven = [item_id for item_id in group["consumer_item_ids"]
                  if version_rule_proven(item_by_id[item_id]["control"]
                                         ["version_proofs"][version])]
        remaining = sorted(set(group["consumer_item_ids"]) - set(proven))
        scoped = sorted({ref for item_id in remaining
                         for ref in scoped_by_item[(item_id, version)]})
        group["proven_consumer_item_ids"] = sorted(proven)
        group["remaining_consumer_item_ids"] = remaining
        group["prior_scoped_evidence_refs"] = scoped
        if not remaining:
            group["semantic_status"] = "PROVEN_SOURCE_RULES"
        elif proven:
            group["semantic_status"] = "PARTIAL_PROVEN"
        elif scoped:
            group["semantic_status"] = "SCOPED_EVIDENCE_ONLY"
    required = {(r["control"]["id"], effect)
                for r in worklist["items"].values()
                for effect, status in r["control"]["inventory_by_effect"].items()
                if status in {"SELECTED", "CONDITIONAL"}}
    if set(item_group_ids) != required or len(required) != stage21["required_effect_links"]:
        raise ValueError("GATE21R_REQUIRED_LINK_COVERAGE_MISMATCH")
    if len(excluded["CANDIDATE"]) != stage21["candidate_links_excluded"] or len(excluded["INACTIVE"]) != stage21["inactive_links_excluded"]:
        raise ValueError("GATE21R_EXCLUDED_LINK_COVERAGE_MISMATCH")
    for group in groups.values():
        if group["domain"] == "GRAPH":
            group["ue_code_question"] += " Which saved graph version and output-connected branch is compiled per stage?"
        elif group["domain"] == "RENDERER":
            group["ue_code_question"] += " Which bound attribute/resource is actually consumed by this renderer?"
        elif group["domain"] in {"MATERIAL", "RESOURCE"}:
            group["ue_code_question"] += " Which material/shader/resource variant is selected and cooked?"
    graph_ids = {(g["domain"], g["mechanism"], g["source_version"]): gid
                 for gid, g in groups.items()}
    for group in groups.values():
        version = group["source_version"]
        deps = []
        if group["domain"] in {"OP", "NODE", "SCRIPTLESS", "HLSL"}:
            deps.append(graph_ids.get(("GRAPH", "COMPOSITION_CALL", version)))
        if group["domain"] == "RENDERER":
            cls = group["mechanism"].split(":", 1)[0]
            deps.append(graph_ids.get(("RENDERER_CLASS", "/Script/Niagara." + cls, version)))
        if group["domain"] == "RESOURCE" and group["mechanism"] == "MATERIAL":
            deps.append(graph_ids.get(("MATERIAL", "CHAIN_RESOLUTION", version)))
        if group["domain"] == "EXTERNAL":
            di_name = {"SampleCurve": "NiagaraDataInterfaceCurve",
                       "SampleColorCurve": "NiagaraDataInterfaceColorCurve",
                       "SampleVectorCurve": "NiagaraDataInterfaceVectorCurve",
                       "SampleField": "NiagaraDataInterfaceVectorField"}.get(group["mechanism"])
            if di_name:
                deps.append(graph_ids.get(("DATA_INTERFACE", di_name, version)))
        group["prerequisite_group_ids"] = sorted(d for d in deps if d is not None and d != group["id"])
    effect_context = {}
    for effect in sorted(effect_versions):
        context = defaultdict(list)
        for row in worklist["items"].values():
            if (effect in row["control"]["inventory_by_effect"] and
                    row["control"]["inventory_by_effect"][effect] in {"SELECTED", "CONDITIONAL"} and
                    row["kind"] in {"MATERIAL_CHAIN_OBJECT", "MATERIAL_COOK_EFFECT", "RENDERER_RESOURCE",
                                    "USER_PARAMETER", "SOURCE_COMPONENT_INSTANCE"}):
                context[row["kind"]].append(row["control"]["id"])
        effect_context[effect] = {kind: sorted(ids) for kind, ids in sorted(context.items())}
    for group in groups.values():
        # Exact material/input provenance is joined via effect_context. A
        # cross-effect union here would falsely imply one shared shader.
        group["related_context_join"] = "effect_refs -> effect_context (same-effect only)"
    package_specs = [
        ("P01_STAGE_LIFETIME_SPAWN", {"STAGE_USAGE", "EMITTER", "SIM_TARGET", "SOURCE_VERSION_BOUNDARY"},
         "NiagaraEmitterInstance.cpp::Tick; NiagaraSystemInstance.cpp::Tick", "Which emitter/system state, age, loop, burst, rate, delta-time and spawn-stage order actually execute?"),
        ("P02_GRAPH_DATAFLOW_BRANCH", {"GRAPH", "NODE"},
         "NiagaraNodeFunctionCall.cpp::Compile; NiagaraNodeParameterMapGet.cpp::Compile; NiagaraNodeParameterMapSet.cpp::Compile; NiagaraNodeStaticSwitch.cpp::Compile",
         "Which selected graph version/parameter-map default/static branch reaches outputs in each stage?"),
        ("P03_NUMERIC_OPERATION", {"OP", "HLSL"},
         "NiagaraEditorCommon.cpp::operation registration; NiagaraNodeOp.cpp::Compile",
         "Which typed operation/body, units, precision and branch are compiled for each source version?"),
        ("P04_SCRIPTLESS_EXTERNAL_BINDING", {"SCRIPTLESS"},
         "NiagaraDataInterface* or generated HLSL:UNKNOWN",
         "Which exact signature/overload binds each scriptless call; for random calls, which seed/stream/distribution?"),
        ("P05_OWNER_SCENE_INPUT", {"OWNER_INPUT"},
         "NiagaraEmitterInstance.cpp::Tick; NiagaraComponent.cpp:UNKNOWN",
         "Where are owner/camera/user inputs sampled, and in which coordinate space and tick?"),
        ("P06_EVENT_DATASET", {"EVENT_DATASET_COMPILED_EVENT_READS", "EVENT_DATASET_COMPILED_EVENT_WRITES"},
         "NiagaraEmitterInstance.cpp::Tick",
         "When are event rows written/read, how are source emitter IDs matched, and what spawns from them?"),
        ("P07_DATA_INTERFACE_EXTERNAL", {"DATA_INTERFACE", "EXTERNAL"},
         "NiagaraDataInterfaceCurve.cpp; NiagaraDataInterfaceColorCurve.cpp; NiagaraDataInterfaceVectorCurve.cpp; NiagaraDataInterfaceAudioPlayer.cpp",
         "Which DI instance, CPU/GPU function binding, curve/field/audio resource and time domain are selected?"),
        ("P08_RENDERER_SELECTION_BINDINGS", {"RENDERER_CLASS", "RENDERER"},
         "NiagaraRendererSprites.cpp; NiagaraRendererMeshes.cpp; NiagaraRendererRibbons.cpp",
         "Which enabled renderer consumes which particle attributes, facing, sort, UV/subimage, light/component binding?"),
        ("P09_MATERIAL_SHADER_RESOURCES", {"MATERIAL", "RESOURCE"},
         "Material compiler and selected cooked shader:UNKNOWN",
         "Which material instance, parent, texture, parameter, blend/depth shader variant and renderer resource are actually selected?"),
    ]
    packages = []
    for package_id, domains, sources, question in package_specs:
        members = sorted(g["id"] for g in groups.values() if g["domain"] in domains)
        if members:
            themes = {
                "P01_STAGE_LIFETIME_SPAWN": {"LIFETIME", "SPAWN_LOCATION"},
                "P03_NUMERIC_OPERATION": {"GRAPH_COMPOSITION_OTHER"},
                "P04_SCRIPTLESS_EXTERNAL_BINDING": {"RANDOM"},
                "P05_OWNER_SCENE_INPUT": {"MOTION_SPACE"},
                "P06_EVENT_DATASET": {"EVENT"},
                "P07_DATA_INTERFACE_EXTERNAL": {"CURVE_COLOR_SIZE"},
                "P09_MATERIAL_SHADER_RESOURCES": {"PRESENTATION"},
            }.get(package_id, set())
            recipe_ids = sorted({r["item_id"] for r in recipe_index
                                 if r["research_theme_not_semantic_proof"] in themes})
            packages.append({"id": package_id, "group_ids": members,
                             "group_count": len(members), "first_ue_source_package": sources,
                             "source_question": question, "related_graph_recipe_item_ids": recipe_ids,
                             "status": ("PROVEN_SOURCE_RULES" if all(
                                 groups[gid]["semantic_status"] == "PROVEN_SOURCE_RULES"
                                 for gid in members) else "PARTIAL" if any(
                                     groups[gid]["semantic_status"] != "UNASSESSED"
                                     for gid in members) else "UNASSESSED"),
                             "remaining_group_ids": [gid for gid in members if
                                 groups[gid]["semantic_status"] != "PROVEN_SOURCE_RULES"]})
    if set().union(*(set(p["group_ids"]) for p in packages)) != set(groups):
        raise ValueError("GATE21R_PACKAGE_COVERAGE_MISMATCH")
    by_theme = Counter(g["domain"] for g in groups.values())
    sorted_groups = sorted(groups.values(), key=lambda g: (-len(g["effect_refs"]),
                                                           -g["required_effect_links"], g["domain"], g["mechanism"], g["source_version"]))
    return {
        "status": "PASS_GROUPING_NOT_UE_SEMANTIC_PROOF", "source_archive_sha256": worklist["source_archive_sha256"],
        "source_worklist_fingerprint": data["stage2_status_ready_v1"]["source_worklist_fingerprint"],
        "unique_mechanism_groups": len(groups), "groups_by_domain": dict(sorted(by_theme.items())),
        "required_unique_links": len(required), "required_links_assigned": len(item_group_ids),
        "required_links_unassigned": 0, "assignment_memberships": sum(len(v) for v in item_group_ids.values()),
        "unassessed_required_links": stage21["required_effect_links"] - stage21["proven_effect_links"],
        "unassessed_groups": sum(g["semantic_status"] == "UNASSESSED" for g in groups.values()),
        "scoped_evidence_groups": sum(g["semantic_status"] == "SCOPED_EVIDENCE_ONLY" for g in groups.values()),
        "partial_proven_groups": sum(g["semantic_status"] == "PARTIAL_PROVEN" for g in groups.values()),
        "proven_source_rule_groups": sum(g["semantic_status"] == "PROVEN_SOURCE_RULES" for g in groups.values()),
        "strict_proven_links_unchanged": stage21["proven_effect_links"],
        "inactive_authored_only": {"links": len(excluded["INACTIVE"]), "item_ids": sorted({x[0] for x in excluded["INACTIVE"]})},
        "serialized_candidates": {"links": len(excluded["CANDIDATE"]), "item_ids": sorted({x[0] for x in excluded["CANDIDATE"]})},
        "groups": sorted_groups, "graph_recipe_index": sorted(recipe_index, key=lambda r: (r["graph_key"], r["source_version"])),
        "effect_context": effect_context, "research_queue": packages,
        "graph_recipe_theme_counts": dict(sorted(Counter(
            r["research_theme_not_semantic_proof"] for r in recipe_index).items())),
        "limits": ["Groups are a versioned research queue, not equivalence claims between graph recipes or materials.",
                   "Selected/conditional inventory does not prove compiled runtime branch.",
                   "UE5.1.1 source locations do not certify UE5.0 behavior."]}


def derive(data):
    worklist = data["stage2_active_dependency_worklist"]
    if (len(data["effects"]) != 50 or worklist["effects_total"] != 50
            or len(worklist["effect_roots"]) != 50
            or worklist["graph_function_versions_total"] != 215
            or worklist["graph_function_versions_exported"] != 215
            or worklist["graph_function_versions_source_read"] != 215
            or worklist["source_archive_sha256"] !=
            data["authority"]["editor_export_archive_sha256"]):
        raise ValueError("GATE21_SOURCE_SNAPSHOT_INCOMPLETE")
    if not HASH.fullmatch(worklist["source_archive_sha256"]):
        raise ValueError("GATE21_SOURCE_ARCHIVE_HASH_MISSING")
    roots = set(worklist["effect_roots"])
    if roots != {effect["asset_path"] for effect in data["effects"]}:
        raise ValueError("GATE21_ROOTS_MISMATCH")
    add_inline_hlsl(worklist)
    add_inactive_renderers(data, worklist)
    items = worklist["items"]
    if worklist["items_total"] != len(items):
        raise ValueError("GATE21_ITEM_COUNT_MISMATCH")
    direct = direct_graph_by_effect(data)
    effect_versions = {effect["asset_path"]: effect["saved_engine"]
                       for effect in data["effects"]}
    reverse = defaultdict(set)
    for effect, keys in worklist["per_effect_item_ids"].items():
        if effect not in roots or len(keys) != len(set(keys)):
            raise ValueError("GATE21_EFFECT_LINK_INVALID:" + effect)
        for key in keys:
            if key not in items:
                raise ValueError("GATE21_EFFECT_ITEM_MISSING:" + key)
            reverse[key].add(effect)
    if set(reverse) != set(items):
        raise ValueError("GATE21_ORPHAN_ITEM")

    seen_ids = {}
    for key, row in items.items():
        if row["kind"] not in ROUTES:
            raise ValueError("GATE21_ROUTE_UNKNOWN:" + row["kind"])
        if sorted(row["effect_refs"]) != sorted(reverse[key]):
            raise ValueError("GATE21_EFFECT_LINK_MISMATCH:" + key)
        stable_id = identity(worklist, row)
        if stable_id in seen_ids and seen_ids[stable_id] != key:
            raise ValueError("GATE21_STABLE_ID_COLLISION")
        seen_ids[stable_id] = key
        by_effect = {effect: inventory(row, effect, direct)
                     for effect in row["effect_refs"]}
        proposed = default_state(worklist, row, stable_id, by_effect)
        old = row.get("control")
        if old is not None:
            if (old.get("id") != stable_id or
                    old.get("inventory_by_effect") != by_effect or
                    old.get("acquisition_route") != proposed["acquisition_route"]):
                raise ValueError("GATE21_CONTROL_SOURCE_MISMATCH:" + key)
            proposed.update(old)
        prior_versions = proposed.get("version_proofs", {})
        expected_versions = default_state(worklist, row, stable_id,
                                          by_effect)["version_proofs"]
        if set(prior_versions) != set(expected_versions):
            raise ValueError("GATE21_VERSION_PROOFS_MISMATCH:" + key)
        for version, prior in prior_versions.items():
            if prior.get("id") != expected_versions[version]["id"]:
                raise ValueError("GATE21_VERSION_IDENTITY_CHANGED:" + key)
            expected_versions[version].update(prior)
        proposed["version_proofs"] = expected_versions
        if set(row["source_versions"]) != {
                effect_versions[effect] for effect in row["effect_refs"]}:
            raise ValueError("GATE21_EFFECT_SOURCE_VERSION_MISMATCH:" + key)
        row["control"] = proposed

    counts = Counter()
    edge_records = []
    graph_items = [(key, row) for key, row in items.items()
                   if row["kind"] in {"GRAPH_FUNCTION_VERSION",
                                       "NESTED_GRAPH_FUNCTION_VERSION"}]
    if len(graph_items) != 215:
        raise ValueError("GATE21_GRAPH_ITEM_COUNT_MISMATCH")
    for parent_key, parent in graph_items:
        graph = parent.get("source_graph", {})
        if (not parent.get("source_graph_file") or not
                HASH.fullmatch(graph.get("graph_sha256", "")) or
                graph.get("semantic_status") !=
                "EXACT_SELECTED_GRAPH_EXPORTED_NOT_EXECUTION_PARITY"):
            raise ValueError("GATE21_GRAPH_HASH_JOIN_MISSING:" + parent_key)
        if graph.get("function_dependency_count") != len(graph.get("dependency_calls", [])):
            raise ValueError("GATE21_GRAPH_EDGE_COUNT_MISMATCH:" + parent_key)
        for dep in graph["dependency_calls"]:
            if dep["script_path"]:
                target = dep["script_path"] + "@" + dep["selected_version"]
                options = ["GRAPH_FUNCTION_VERSION::" + target,
                           "NESTED_GRAPH_FUNCTION_VERSION::" + target]
                matches = [option for option in options if option in items]
                if len(matches) != 1:
                    raise ValueError("GATE21_GRAPH_TARGET_UNRESOLVED:" + parent_key +
                                     ":" + dep["node_guid"])
                child_key, classification = matches[0], "GRAPH_VERSION"
            else:
                alias = dep["function_alias"]
                signature_key = ("REACHABLE_SCRIPTLESS_SIGNATURE::" + parent["key"] +
                                 ":" + dep["node_guid"] + ":" + alias)
                hlsl_key = ("INLINE_CUSTOM_HLSL::" + parent["key"] +
                            ":" + dep["node_guid"])
                matches = [key for key in (signature_key, hlsl_key) if key in items]
                if len(matches) != 1:
                    raise ValueError("GATE21_EXTERNAL_EDGE_UNCLASSIFIED:" + parent_key +
                                     ":" + dep["node_guid"])
                child_key = matches[0]
                classification = ("SCRIPTLESS_SIGNATURE" if child_key == signature_key
                                  else "INLINE_CUSTOM_HLSL")
            child = items[child_key]
            # A source-authored graph edge can be pruned or not chosen in a
            # particular effect. The saved per-effect closure is the stronger
            # selection evidence; do not manufacture a child effect link.
            linked = sorted(set(parent["effect_refs"]) & set(child["effect_refs"]))
            not_selected = sorted(set(parent["effect_refs"]) - set(linked))
            edge = {"parent_id": parent["control"]["id"],
                    "child_id": child["control"]["id"],
                    "node_guid": dep["node_guid"], "classification": classification,
                    "effect_links_in_saved_closure": linked,
                    "parent_effects_without_child_selection": not_selected,
                    "compiled_reachability": "UNASSESSED"}
            edge_records.append(edge)
            counts[classification] += 1
    for row in items.values():
        row["control"]["incoming_graph_edges"] = []
        row["control"]["outgoing_graph_edges"] = []
    for edge in edge_records:
        parent = items[seen_ids[edge["parent_id"]]]["control"]
        child = items[seen_ids[edge["child_id"]]]["control"]
        parent["outgoing_graph_edges"].append(edge["child_id"])
        child["incoming_graph_edges"].append(edge["parent_id"])
    for row in items.values():
        for direction in ("incoming_graph_edges", "outgoing_graph_edges"):
            row["control"][direction] = sorted(set(row["control"][direction]))

    kinds = Counter(row["kind"] for row in items.values())
    if kinds != Counter(worklist["item_counts_by_kind"]):
        raise ValueError("GATE21_KIND_COUNTS_MISMATCH")
    edge_by_parent = defaultdict(list)
    for edge in edge_records:
        edge_by_parent[seen_ids[edge["parent_id"]]].append(edge)

    # A selected-scope absence proof is not a native source-rule proof. Keep
    # the native function UNKNOWN, but do not demand it for a statically pruned
    # source invocation. Caller/source changes invalidate these receipts.
    from ue_stage2_static_absence_contract import validated_absences
    static_absences = validated_absences(data)
    from ue_stage2_initialize_mesh_absence_contract import validated_absences as mesh_absences
    static_absences |= mesh_absences(data)
    from ue_stage2_hue_absence_contract import validated_absences as hue_absences
    static_absences |= hue_absences(data)
    absence_packets = ("stage2_static_source_absence_v1", "stage2_initialize_mesh_static_absence_v1",
                       "stage2_hue_static_absence_v1")
    if any(data.get(name) for name in absence_packets):
        expected_absences = sum(len(data.get(name, {}).get("records", [])) for name in absence_packets)
        data["stage2_static_absence_validation"] = {
            "OWNER": "Stage2SourceStaticSelection",
            "REASON_CODE": "SOURCE_ABSENCE_CONTEXTS_VALID" if len(static_absences) == expected_absences else "SOURCE_ABSENCE_CONTEXT_OR_IDENTITY_CHANGED",
            "INPUT_STATE": "current source identity, enum map and exact per-caller context",
            "EXPECTED": expected_absences, "ACTUAL": len(static_absences),
            "ACTION_TAKEN": "credit validated source absence only; stale contexts remain open; native semantics unproven"}

    def link_proven(key, effect, visiting):
        if (key, effect) in visiting:
            return False  # unknown recursive dependency is never auto-certified
        row = items[key]
        version = effect_versions[effect]
        if (key, effect, version) in static_absences:
            return True
        proof = row["control"]["version_proofs"].get(version)
        if proof is None or not version_rule_proven(proof):
            return False
        branch = visiting | {(key, effect)}
        return all(link_proven(seen_ids[edge["child_id"]], effect, branch)
                   for edge in edge_by_parent[key]
                   if effect in edge["effect_links_in_saved_closure"])

    link_counts = Counter()
    required, proven = 0, 0
    open_links = defaultdict(list)
    per_effect = {effect: {"required": 0, "proven": 0}
                  for effect in sorted(roots)}
    for key, row in items.items():
        control = row["control"]
        for effect, status in control["inventory_by_effect"].items():
            link_counts[status] += 1
            if status not in {"CANDIDATE", "INACTIVE"}:
                required += 1
                per_effect[effect]["required"] += 1
                if link_proven(key, effect, set()):
                    proven += 1
                    per_effect[effect]["proven"] += 1
                else:
                    open_links[row["kind"]].append((key, effect))
    if sum(counts.values()) != 594 or counts != Counter({
            "GRAPH_VERSION": 536, "SCRIPTLESS_SIGNATURE": 44,
            "INLINE_CUSTOM_HLSL": 14}):
        raise ValueError("GATE21_GRAPH_EDGE_DISTRIBUTION_CHANGED")
    if len(edge_records) - sum(counts.values()):
        raise ValueError("GATE21_UNCLASSIFIED_GRAPH_EDGE")
    stage21 = {
        "status": "PASS_INVENTORY_NOT_SEMANTIC_PARITY",
        "root_coverage": "50/50", "graph_hash_joined": "215/215",
        "graph_edge_counts": dict(sorted(counts.items())),
        "unclassified_graph_edges": 0, "items_total": len(items),
        "item_counts_by_kind": dict(sorted(kinds.items())),
        "inventory_effect_links": dict(sorted(link_counts.items())),
        "required_effect_links": required, "proven_effect_links": proven,
        "static_source_absence_links": len(static_absences),
        "per_effect_source_coverage": per_effect,
        "versioned_work_items": sum(len(row["control"]["version_proofs"])
                                    for row in items.values()),
        "candidate_links_excluded": link_counts["CANDIDATE"],
        "inactive_links_excluded": link_counts["INACTIVE"],
        "source_archive_sha256": worklist["source_archive_sha256"],
        "notes": ["Graph hash joins were verified by the saved worklist's archive scan; "
                  "this generator validates the recorded identities, not a new Editor export.",
                  "Graph edges are source-authored dependencies; compiled reachability is not claimed."]}
    ready_groups = defaultdict(list)
    for row in items.values():
        kind = row["kind"]
        control = row["control"]
        if kind in CANDIDATES or kind == "INACTIVE_RENDERER":
            continue
        owner = (row["key"].split("@", 1)[0] if kind in {
            "GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION"}
            else kind + "::" + row["key"] if kind in {
                "REACHABLE_SCRIPTLESS_SIGNATURE", "INLINE_CUSTOM_HLSL"}
            else kind)
        for version, proof in control["version_proofs"].items():
            if (version_rule_proven(proof) or proof["blocker"] != "NONE"):
                continue
            ready_groups[(kind, owner)].append((row, version, proof))
    ready = []
    for (kind, owner), rows in ready_groups.items():
        affected = {effect for row, version, _ in rows
                    for effect in row["effect_refs"]
                    if effect_versions[effect] == version and
                    row["control"]["inventory_by_effect"][effect] in {"SELECTED", "CONDITIONAL"}}
        open_count = sum(effect_versions[effect] == version and state in {"SELECTED", "CONDITIONAL"}
                         for row, version, _ in rows
                         for effect, state in row["control"]["inventory_by_effect"].items())
        ready.append({"owner_kind": kind, "source_owner": owner,
                      "items": len(rows), "affected_effects": len(affected),
                      "open_unique_effect_links": open_count,
                      "acquisition_route": ROUTES[kind],
                      "item_ids": sorted(proof["id"] for _, _, proof in rows),
                      "source_versions": sorted({version for _, version, _ in rows})})
    priority = {row["family"]: row.get("selected_stage_calls", 0)
                for row in data["stage2_batch_exit_gate"]
                ["shared_unclosed_family_priority"]}
    ready.sort(key=lambda row: (-row["open_unique_effect_links"],
                                -row["affected_effects"],
                                -priority.get(row["source_owner"], 0),
                                row["source_owner"]))
    status = {
        "active_gate": "2.2", "stage21": stage21["status"],
        "behavior_coverage_percent": round(100 * proven / required, 3) if required else 0,
        "fully_explained_effects": sum(row["required"] > 0 and
                                       row["required"] == row["proven"]
                                       for row in per_effect.values()),
        "required_effect_links": required, "proven_effect_links": proven,
        "static_source_absence_links": len(static_absences),
        "remaining_required_links": required - proven,
        "remaining_required_versioned_items": sum(
            not version_rule_proven(proof) and any(
                effect_versions[effect] == version and state in ("SELECTED", "CONDITIONAL")
                for effect, state in row["control"]["inventory_by_effect"].items())
            for row in items.values()
            for version, proof in row["control"]["version_proofs"].items()),
        "ready_bundles": ready,
        "batch_coverage_plan": batch_coverage_plan(items, effect_versions, open_links,
                                                   required, proven),
        "active_job": acquisition_status(data)[0], "eta_msk": acquisition_status(data)[1],
        "source_worklist_fingerprint": digest({
            key: {field: value for field, value in row.items() if field != "control"}
            for key, row in sorted(items.items())}),
        "top3_unclosed": data["stage2_batch_exit_gate"]
            ["shared_unclosed_family_priority"][:3],
        "limits": ["Inventory PASS does not prove UE semantics, selected branches, "
                   "SOLUM execution, image parity, or visual quality."]}
    data["stage2_gate21"] = stage21
    data["stage2_status_ready_v1"] = status
    data["stage2_gate21r_mechanism_queue"] = derive_mechanism_queue(
        data, stage21, effect_versions)
    return data


def batch_coverage_plan(items, effect_versions, open_links, required, proven):
    """Disjoint source-work ceilings, never credits for unverified shared rules.

    Unlike mechanism memberships, each open effect link is counted exactly once.
    A graph with a proved local rule but an unresolved child remains open.
    Source versions and the per-consumer checklist are retained for later checks.
    """
    bundles = []
    for kind, links in sorted(open_links.items()):
        consumers = defaultdict(set)
        versions = Counter()
        locally_proven = 0
        for key, effect in links:
            row = items[key]
            version = effect_versions[effect]
            consumers[(key, version)].add(effect)
            versions[version] += 1
            locally_proven += version_rule_proven(row["control"]["version_proofs"][version])
        checklist = [{"item_key": key, "source_version": version,
                      "effect_refs": sorted(effects),
                      "local_rule_proven": version_rule_proven(
                          items[key]["control"]["version_proofs"][version]),
                      "blocker": items[key]["control"]["version_proofs"][version]["blocker"]}
                     for (key, version), effects in sorted(consumers.items())]
        bundles.append({"owner_kind": kind, "open_unique_links": len(links),
                        "shared_versioned_items": len(consumers),
                        "affected_effects": len({e for _, e in links}),
                        "links_by_source_version": dict(sorted(versions.items())),
                        "local_rule_proven_dependency_pending_links": locally_proven,
                        "acquisition_route": ROUTES[kind], "consumer_checklist": checklist})
    bundles.sort(key=lambda b: (-b["open_unique_links"], b["owner_kind"]))
    cumulative = proven
    for bundle in bundles:
        cumulative += bundle["open_unique_links"]
        bundle["cumulative_ceiling_percent_if_fully_certified"] = round(
            100 * cumulative / required, 3) if required else 0
    if sum(b["open_unique_links"] for b in bundles) != required - proven:
        raise ValueError("BATCH_PLAN_OPEN_LINK_PARTITION_MISMATCH")
    return {"status": "PRIORITY_CEILINGS_NOT_PROVEN_PROGRESS",
            "open_unique_links": required - proven, "bundles": bundles,
            "limits": ["Ceilings require every consumer and dependent source rule to pass.",
                       "Matching a property/node name is not semantic certification.",
                       "Source versions are separate; no UE5.0 equivalence inferred."]}


def print_status(data):
    status = data["stage2_status_ready_v1"]
    gate = data["stage2_gate21"]
    queue = data["stage2_gate21r_mechanism_queue"]
    print("ACTIVE_GATE=" + status["active_gate"])
    print("GATE2.1=" + gate["status"] + "; ROOTS=" + gate["root_coverage"] +
          "; GRAPH=" + gate["graph_hash_joined"] +
          "; UNCLASSIFIED_GRAPH_EDGE=" + str(gate["unclassified_graph_edges"]))
    print("ОБЩАЯ_ГОТОВНОСТЬ_UE=" + str(status["behavior_coverage_percent"]) + "% " +
          "(" + str(status["proven_effect_links"]) + "/" +
          str(status["required_effect_links"]) + " required links)")
    print("ПОЛНОСТЬЮ_ОБЪЯСНЕНЫ_ЭФФЕКТЫ=" + str(status["fully_explained_effects"]) + "/50")
    print("ДОКАЗАНО_SOURCE_НЕ_ВЫБРАНО=" + str(status["static_source_absence_links"]) +
          " links; не доказательство native implementation или physical skip")
    p01 = next(p for p in queue["research_queue"] if p["id"] == "P01_STAGE_LIFETIME_SPAWN")
    done = p01["group_count"] - len(p01["remaining_group_ids"])
    scoped = sum(g["id"] in p01["remaining_group_ids"] and
                 g["semantic_status"] == "SCOPED_EVIDENCE_ONLY"
                 for g in queue["groups"])
    print("P01_ИССЛЕДОВАНО=" + str(done) + "/" + str(p01["group_count"]) +
          " full-rule groups; prior-scoped=" + str(scoped) +
          "; status=" + p01["status"])
    print("ОСТАЛОСЬ=" + str(status["remaining_required_links"]) + " required links; " +
          str(status["remaining_required_versioned_items"]) + " shared versioned items; " +
          str(gate["candidate_links_excluded"]) + " candidate links; " +
          str(gate["inactive_links_excluded"]) + " inactive links outside denominator")
    print("ТОП_3=" + "; ".join(row["family"].rsplit("/", 1)[-1] + ":" +
                                 str(row["affected_effects"]) + "/50"
                                 for row in status["top3_unclosed"]))
    print("ACTIVE_JOB=" + status["active_job"] + "; ETA_MSK=" + status["eta_msk"])
    print("ПАКЕТНЫЙ_ПОТЕНЦИАЛ_НЕ_ПРОГРЕСС=" + "; ".join(
        b["owner_kind"] + ":" + str(b["open_unique_links"]) + " links"
        for b in status["batch_coverage_plan"]["bundles"][:3]))
    first = status["ready_bundles"][0] if status["ready_bundles"] else None
    print("NEXT_READY=" + (first["source_owner"] + " " + first["item_ids"][0]
                           if first else "NONE"))
    print("НЕ_ДОКАЗАНО=UE semantic parity; SOLUM execution; visual result")


def runtime_progress(data):
    """Summarize saved prerequisite receipts, never infer runtime from host PASS.

    Subchecks are one declared scope revision, not effort or an ETA. A new
    prerequisite must remain visible and changes the denominator explicitly.
    """
    checklist = data['pre_video_checklist']
    gates = checklist['gates']
    if not gates or len({g['id'] for g in gates}) != len(gates):
        raise ValueError('RUNTIME_GATE_IDS_INVALID')
    passed = sum(g['status'].startswith('PASS_') for g in gates)
    if checklist['total'] != len(gates) or checklist['passed'] != passed:
        raise ValueError('RUNTIME_GATE_SAVED_COUNT_MISMATCH')
    details = checklist.get('current_gate_subchecks')
    result = {'passed': passed, 'total': len(gates),
              'percent': round(100 * passed / len(gates), 2),
              'current_gate': None, 'current_percent': None,
              'remaining_percent': None,
              'meaning': 'CHECK_COVERAGE_NOT_EFFORT_TIME_OR_VISUAL_PARITY'}
    if details is None:
        return result
    target = next((g for g in gates if g['id'] == details['gate_id']), None)
    checks = details['checks']
    if target is None or not details.get('scope_revision') or not checks \
            or len({c['id'] for c in checks}) != len(checks):
        raise ValueError('RUNTIME_SUBCHECK_SCOPE_INVALID')
    done = 0
    for check in checks:
        if check['status'] not in {'PASS', 'PARTIAL', 'OPEN', 'BLOCKED', 'NOT_RUN', 'STALE'}:
            raise ValueError('RUNTIME_SUBCHECK_STATUS_INVALID')
        if check['status'] == 'PASS':
            if not check.get('evidence') or not check.get('proves'):
                raise ValueError('RUNTIME_SUBCHECK_PASS_WITHOUT_RECEIPT')
            done += 1
    if target['status'].startswith('PASS_') and done != len(checks):
        raise ValueError('RUNTIME_PARENT_PASS_WITH_OPEN_SUBCHECKS')
    percent = round(100 * done / len(checks), 2)
    result.update(current_gate=target['id'], current_passed=done,
                  current_total=len(checks), current_percent=percent,
                  remaining_percent=round(100 - percent, 2),
                  next_exact_action=details['next_exact_action'])
    return result


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path)
    parser.add_argument("--runtime-coverage", type=Path,
                        help="Read-only Stage3 prerequisite/subcheck progress")
    parser.add_argument('--runtime-emitter-batch', type=Path,
                        help='Saved motion JSON; independent body diagnostics, never runtime PASS')
    parser.add_argument('--source-root-sha256')
    parser.add_argument('--graph-bundle', type=Path, action='append', default=[])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.runtime_emitter_batch:
        if args.write or args.requirements or args.runtime_coverage:
            parser.error('--runtime-emitter-batch is read-only and exclusive')
        if args.runtime_emitter_batch.is_dir():
            if args.source_root_sha256 or args.graph_bundle:
                parser.error('directory batch derives hashes and bundles from saved fixture metadata')
            from ueassettool.birth_program import inspect_saved_emitter_batch
            print(json.dumps(inspect_saved_emitter_batch(args.runtime_emitter_batch),
                             ensure_ascii=False, indent=2))
            return
        if not HASH.fullmatch(args.source_root_sha256 or ''):
            parser.error('--source-root-sha256 requires the saved exact source hash')
        from ueassettool.birth_program import inspect_source_emitter_batch
        from ueassettool.module_graph import reuse_source_policy_graphs
        motion = json.loads(args.runtime_emitter_batch.read_bytes())
        candidates = [{'source_engine': motion.get('source_engine'),
                       'source_module_graphs': json.loads(path.read_bytes()).get('graphs', {})}
                      for path in args.graph_bundle]
        # Newly joined parents can expose another exact nested dependency.
        # Compute the bounded closure before diagnosing bodies, not one module
        # per agent iteration. Every reuse still checks version and source bytes.
        for _ in range(1 + sum(len(c['source_module_graphs']) for c in candidates)):
            if not reuse_source_policy_graphs(motion, candidates)['joined']:
                break
        else:
            raise ValueError('SOURCE_BODY_BATCH_CACHE_CLOSURE_DID_NOT_CONVERGE')
        print(json.dumps(inspect_source_emitter_batch(motion, args.source_root_sha256),
                         ensure_ascii=False, indent=2))
        return
    if args.source_root_sha256 or args.graph_bundle:
        parser.error('source hash and graph bundles require --runtime-emitter-batch')
    if args.runtime_coverage:
        if args.requirements or args.write:
            parser.error('--runtime-coverage is read-only and cannot use --requirements/--write')
        print(json.dumps(runtime_progress(json.loads(args.runtime_coverage.read_bytes())),
                         ensure_ascii=False, indent=2))
        return
    if not args.requirements:
        parser.error('--requirements or --runtime-coverage is required')
    source = args.requirements.read_bytes()
    data = derive(json.loads(source))
    if args.write:
        write_atomic(args.requirements, source, data)
    print_status(data)


if __name__ == "__main__":
    main()
