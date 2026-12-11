#!/usr/bin/env python3
"""Derive one bounded, versioned Stage-2 worklist from the saved all-50 ledger.

This is an index of source-behavior requirements, not a parity or execution
claim. It never launches Editor or invents behavior for an absent HLSL alias.
"""

import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile


def add_item(items, kind, key, effect, version, evidence, state="UNASSESSED", detail=None):
    item_key = kind + "::" + key
    row = items.setdefault(item_key, {
        "kind": kind, "key": key, "effects": set(), "source_versions": set(),
        "evidence": set(), "states": set(), "details": set()})
    row["effects"].add(effect)
    row["source_versions"].add(version)
    row["evidence"].add(evidence)
    row["states"].add(state)
    if detail:
        row["details"].add(detail)
    return item_key


def scan_source_graphs(archive_path, graph_index, required_versions, expected_sha256):
    digest = hashlib.sha256()
    with archive_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected_sha256:
        raise ValueError("STAGE2_EDITOR_GRAPH_ARCHIVE_HASH_MISMATCH")
    members = {"export/" + graph_index[key]["file"]: key
               for key in required_versions}
    if len(members) != len(required_versions):
        raise ValueError("STAGE2_EDITOR_GRAPH_FILE_ALIAS_COLLISION")
    observed = {}
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            key = members.get(member.name)
            if key is None:
                continue
            if not member.isfile() or key in observed:
                raise ValueError("STAGE2_EDITOR_GRAPH_MEMBER_INVALID:" + member.name)
            body = archive.extractfile(member).read()
            graph = json.loads(body)
            if (graph.get("status") != "OK"
                    or graph.get("script_path") + "@" + graph.get("requested_version") != key):
                raise ValueError("STAGE2_EDITOR_GRAPH_SOURCE_IDENTITY_MISMATCH:" + key)
            nodes = graph.get("nodes", [])
            nodes_by_guid = {node.get("guid"): node for node in nodes}
            if len(nodes_by_guid) != len(nodes):
                raise ValueError("STAGE2_GRAPH_NODE_GUID_DUPLICATE:" + key)
            pins_by_key = {pin.get("key"): (node, pin)
                           for node in nodes for pin in node.get("pins", [])}
            if len(pins_by_key) != sum(len(node.get("pins", [])) for node in nodes):
                raise ValueError("STAGE2_GRAPH_PIN_KEY_DUPLICATE:" + key)
            connected = set()
            pending = [node for node in nodes if node.get("class") == "NiagaraNodeOutput"]
            if not pending:
                raise ValueError("STAGE2_GRAPH_OUTPUT_NODE_MISSING:" + key)
            while pending:
                node = pending.pop()
                if node["guid"] in connected:
                    continue
                connected.add(node["guid"])
                for pin in node.get("pins", []):
                    if pin.get("direction") != "INPUT":
                        continue
                    for linked in pin.get("linked_pin_keys", []):
                        owner = pins_by_key.get(linked)
                        if owner is None:
                            raise ValueError("STAGE2_GRAPH_UPSTREAM_PIN_MISSING:" + key)
                        pending.append(owner[0])
            classes = Counter(node.get("class", "UNKNOWN") for node in nodes)
            operations = Counter()
            connected_operations = Counter()
            custom_hlsl_nodes = []
            for node in nodes:
                properties = node.get("native_properties", {}).get("properties", [])
                if node.get("class") == "NiagaraNodeOp":
                    names = [prop.get("value_ue_text") for prop in properties
                             if prop.get("name") == "OpName"]
                    if len(names) != 1 or not names[0]:
                        raise ValueError("STAGE2_GRAPH_OPERATION_NAME_MISSING:" + key)
                    operations[names[0]] += 1
                    if node["guid"] in connected:
                        connected_operations[names[0]] += 1
                elif node.get("class") == "NiagaraNodeCustomHlsl":
                    values = {prop.get("name"): prop.get("value_ue_text", "")
                              for prop in properties}
                    code = values.get("CustomHlsl")
                    if code is None:
                        raise ValueError("STAGE2_GRAPH_CUSTOM_HLSL_MISSING:" + key)
                    custom_hlsl_nodes.append({
                        "node_guid": node["guid"],
                        "code_text": code,
                        "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
                        "code_bytes": len(code.encode()),
                        "absolute_includes": values.get("AbsoluteIncludeFilePaths", ""),
                        "virtual_includes": values.get("VirtualIncludeFilePaths", ""),
                        "status": "EXACT_CUSTOM_HLSL_BODY_CAPTURED_LOWERING_UNASSESSED"})
            dependency_calls = []
            for dependency in graph.get("function_dependencies", []):
                node = nodes_by_guid.get(dependency.get("node_guid"))
                if node is None:
                    raise ValueError("STAGE2_GRAPH_DEPENDENCY_NODE_MISSING:" + key)
                properties = {prop.get("name"): prop.get("value_ue_text", "")
                              for prop in node.get("native_properties", {}).get("properties", [])}
                dependency_calls.append({
                    "node_guid": dependency["node_guid"],
                    "node_class": node.get("class"),
                    "script_path": dependency.get("script_path") or "",
                    "selected_version": dependency.get("selected_version") or "",
                    "function_alias": properties.get("FunctionDisplayName") or "",
                    "signature": properties.get("Signature") or "",
                    "output_connected_unpruned": node["guid"] in connected,
                    "status": "GRAPH_DEPENDENCY_ALIAS_NOT_COMPILED_REACHABILITY_PROOF"})
            observed[key] = {
                "graph_sha256": hashlib.sha256(body).hexdigest(),
                "resolved_version": graph.get("resolved_version"),
                "graph_change_id": graph.get("graph_change_id"),
                "node_count": len(nodes),
                "output_connected_node_count_unpruned": len(connected),
                "node_classes": dict(sorted(classes.items())),
                "operation_counts": dict(sorted(operations.items())),
                "output_connected_operation_counts_unpruned": dict(sorted(connected_operations.items())),
                "custom_hlsl_nodes": custom_hlsl_nodes,
                "function_dependency_count": len(graph.get("function_dependencies", [])),
                "authored_function_dependencies": graph.get("function_dependencies", []),
                "dependency_calls": dependency_calls,
                "semantic_status": "EXACT_SELECTED_GRAPH_EXPORTED_NOT_EXECUTION_PARITY"}
            if len(observed) == len(required_versions):
                break
    if set(observed) != set(required_versions):
        raise ValueError("STAGE2_EDITOR_GRAPH_SOURCE_COVERAGE_INCOMPLETE")
    return observed


def load_ue_op_registry(source_path):
    source = source_path.read_text()
    digest = hashlib.sha256(source.encode()).hexdigest()
    categories = list(re.finditer(
        r'FString\s+(\w+)\s*\(\s*TEXT\("([^"]+)"\)\s*\)', source))
    registrations = {}
    for match in re.finditer(
            r'Op->BuildName\(TEXT\("([^"]+)"\),\s*(\w+)\)', source):
        name, variable = match.groups()
        preceding = [category for category in categories
                     if category.start() < match.start() and category.group(1) == variable]
        if not preceding:
            raise ValueError("STAGE2_UE_OP_CATEGORY_UNRESOLVED:" + name)
        qualified = preceding[-1].group(2) + "::" + name
        if qualified in registrations:
            raise ValueError("STAGE2_UE_OP_DUPLICATE_REGISTRATION:" + qualified)
        registrations[qualified] = {
            "source_file": str(source_path),
            "source_sha256": digest,
            "line": source.count("\n", 0, match.start()) + 1,
            "status": "EXACT_UE51_OP_REGISTRATION_MATCHED_NOT_FULL_GRAPH_PARITY"}
    return registrations


def load_solum_direct_operator_branches(source_path):
    tree = ast.parse(source_path.read_text())
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name == "_operator"]
    if len(functions) != 1:
        raise ValueError("STAGE2_SOLUM_OPERATOR_EVALUATOR_OWNER_CHANGED")
    branches = set()
    for node in ast.walk(functions[0]):
        if not isinstance(node, ast.Compare):
            continue
        values = [node.left, *node.comparators]
        if not any(isinstance(value, ast.Name) and value.id == "op" for value in values):
            continue
        for value in values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                branches.add(value.value)
            elif isinstance(value, (ast.Tuple, ast.List)):
                branches.update(entry.value for entry in value.elts
                                if isinstance(entry, ast.Constant)
                                and isinstance(entry.value, str))
    if not branches:
        raise ValueError("STAGE2_SOLUM_OPERATOR_EVALUATOR_EMPTY")
    return branches


def derive(data, editor_index=None, editor_receipt=None, graph_summaries=None,
           ue_op_registry=None, solum_direct_ops=None):
    effects = data["effects"]
    roots = {effect["asset_path"] for effect in effects}
    if len(effects) != 50 or len(roots) != 50 or data["coverage"]["roots"] != 50:
        raise ValueError("STAGE2_ROOT_SCOPE_CHANGED")
    preflight = data["stage2_compiled_call_preflight"]
    if preflight["effects_total"] != 50 or preflight["source_call_candidates"] != 8105:
        raise ValueError("STAGE2_COMPILED_PREFLIGHT_SCOPE_CHANGED")
    if preflight["source_archive_sha256"] != data["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("STAGE2_COMPILED_PREFLIGHT_ARCHIVE_CHANGED")
    graph_index = {}
    if editor_index is not None or editor_receipt is not None:
        if editor_index is None or editor_receipt is None:
            raise ValueError("STAGE2_EDITOR_GRAPH_INDEX_RECEIPT_PAIR_REQUIRED")
        output = editor_receipt.get("output_files", {}).get("ue_editor_all50_export.tar.gz", {})
        if (editor_receipt.get("editor_exit") != 0
                or editor_index.get("root_exported_count") != 50
                or output.get("sha256") != data["authority"]["editor_export_archive_sha256"]):
            raise ValueError("STAGE2_EDITOR_GRAPH_INDEX_IDENTITY_MISMATCH")
        graph_index = editor_index["graphs"]
    domains = data["stage2_compiled_domain_inventory"]["per_effect"]
    di = data["stage2_di_default_binding_closure"]["per_effect"]
    events = data["stage2_event_payload_closure"]["per_effect"]
    materials = data["stage2_material_cook_recovery"]["per_effect"]
    for name, mapping in (("DOMAIN", domains), ("DI", di), ("EVENT", events),
                          ("MATERIAL", materials), ("PREFLIGHT", preflight["per_effect"])):
        if set(mapping) != roots:
            raise ValueError("STAGE2_" + name + "_ROOT_SCOPE_CHANGED")

    global_direct_function_versions = {
        call["script_path"] + "@" + call["selected_version"]
        for effect in effects for stage in effect["stages"]
        for call in stage.get("module_calls", [])}
    items, effect_items = {}, defaultdict(set)
    counts = Counter()
    for effect in effects:
        root, version = effect["asset_path"], effect["saved_engine"]
        enabled_renderer_paths = set()
        direct_function_versions = {
            call["script_path"] + "@" + call["selected_version"]
            for stage in effect["stages"] for call in stage.get("module_calls", [])}
        def put(kind, key, evidence, state="UNASSESSED", detail=None):
            effect_items[root].add(add_item(items, kind, key, root, version,
                                            evidence, state, detail))

        for stage in effect["stages"]:
            for call in stage.get("module_calls", []):
                family_key = call["script_path"] + "@" + call["selected_version"]
                family = data["families"].get(call["script_path"], {}).get("versions", {}).get(
                    call["selected_version"])
                if family is None:
                    raise ValueError("STAGE2_SELECTED_FAMILY_VERSION_MISSING:" + family_key)
                pf = preflight["family_versions"].get(family_key)
                if pf is None:
                    raise ValueError("STAGE2_COMPILED_FAMILY_VERSION_MISSING:" + family_key)
                put("GRAPH_FUNCTION_VERSION", family_key,
                    "effects[].stages[].module_calls; families[].versions; "
                    "stage2_compiled_call_preflight.family_versions",
                    family.get("semantic_status", "UNASSESSED"),
                    "HLSL=" + ",".join(sorted(pf["counts"])))
                counts["selected_module_calls"] += 1
            put("STAGE_USAGE", stage["usage"], "effects[].stages[].usage",
                "SCHEDULER_SEMANTICS_UNASSESSED")
            counts["selected_stages"] += 1

        # The prior direct-call index missed nested graph functions. This
        # closure is already in the saved Editor ledger; do not re-export it.
        for dependency in effect["graph_reachable_dependency_closure"]:
            if "@" not in dependency:
                raise ValueError("STAGE2_NESTED_GRAPH_VERSION_MISSING:" + dependency)
            if dependency not in direct_function_versions:
                if dependency in global_direct_function_versions:
                    put("GRAPH_FUNCTION_VERSION", dependency,
                        "effects[].graph_reachable_dependency_closure",
                        "NESTED_IN_THIS_EFFECT_RUNTIME_BRANCH_UNPROVEN",
                        "NESTED_GRAPH_ONLY_IN_THIS_EFFECT")
                else:
                    put("NESTED_GRAPH_FUNCTION_VERSION", dependency,
                        "effects[].graph_reachable_dependency_closure; "
                        "effects[].stages[].module_calls[].source_selection.calls",
                        "GRAPH_REACHABLE_CONDITIONAL_NOT_RUNTIME_PROVEN")
                counts["nested_graph_effect_links"] += 1

        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            counts["enabled_emitters"] += 1
            put("SIM_TARGET", emitter["sim_target"], "effects[].emitters[].sim_target",
                "EXECUTION_SEMANTICS_UNASSESSED")
            for name, value in emitter["simulation_properties"].items():
                put("EMITTER_SIM_PROPERTY", name + "=" + str(value),
                    "effects[].emitters[].simulation_properties",
                    "UE_VERSION_SEMANTICS_UNASSESSED")
            for renderer in emitter["renderers"]:
                if renderer["source_properties"].get("bIsEnabled") != "True":
                    continue
                counts["enabled_renderers"] += 1
                enabled_renderer_paths.add(renderer["path"])
                put("RENDERER_CLASS", renderer["class"],
                    "effects[].emitters[].renderers[].source_properties",
                    "RENDER_BINDING_SEMANTICS_UNASSESSED")
                for prop in renderer["source_properties"]:
                    put("RENDERER_PROPERTY", renderer["class"] + "::" + prop,
                        "effects[].emitters[].renderers[].source_properties",
                        "RENDER_BINDING_SEMANTICS_UNASSESSED")

        for cls, uses in domains[root]["compiled_di_classes"].items():
            put("COMPILED_DI_CLASS", cls, "stage2_compiled_domain_inventory.per_effect",
                "DEFAULT_OBJECT_BOUND_HOST_SEMANTICS_UNASSESSED",
                "compiled_uses=" + str(uses))
        for function, uses in domains[root]["compiled_external_functions"].items():
            put("COMPILED_EXTERNAL_FUNCTION", function,
                "stage2_compiled_domain_inventory.per_effect",
                "GH_FUNCTION_SEMANTICS_UNASSESSED", "compiled_uses=" + str(uses))
        for direction in ("compiled_event_reads", "compiled_event_writes"):
            for dataset, uses in domains[root][direction].items():
                put("EVENT_DATASET_" + direction.upper(), dataset,
                    "stage2_compiled_domain_inventory.per_effect; "
                    "stage2_event_payload_closure.per_effect",
                    "SCHEMA_PROVEN_ROWS_AND_ORDER_UNASSESSED", "compiled_uses=" + str(uses))
        for owner in domains[root]["external_owners_not_in_compiled_di_table"]:
            put("COMPILED_EXTERNAL_OWNER", owner,
                "stage2_compiled_domain_inventory.per_effect",
                "BINDING_AND_EXECUTION_UNASSESSED")

        for param in effect["source_exposed_parameters"]:
            put("USER_PARAMETER", param["name"] + "::" + param["type"],
                "effects[].source_exposed_parameters; "
                "effects[].independent_resource_requirements.component_instances",
                "STORED_DEFAULT_ONLY_HOST_OVERRIDE_UNASSESSED")
        for req in effect["renderer_resource_requirements"]:
            if req["renderer"] not in enabled_renderer_paths:
                continue
            for path in req["resources"]:
                put("RENDERER_RESOURCE", path,
                    "effects[].renderer_resource_requirements",
                    "AUTHORED_REFERENCE_FINAL_BINDING_UNASSESSED")
            for chain in req["material_parent_chains"]:
                for material in chain:
                    put("MATERIAL_CHAIN_OBJECT", material["path"],
                        "effects[].renderer_resource_requirements.material_parent_chains; "
                        "stage2_material_cook_recovery",
                        "MATERIAL_SHADER_TO_RENDERER_UNBOUND")
                    for value in material.get("parameters", {}).values():
                        for reference in re.findall(r"/Game/[A-Za-z0-9_./-]+", str(value)):
                            if reference not in {entry["path"] for entry in chain}:
                                put("MATERIAL_SERIALIZED_REFERENCE_CANDIDATE", reference,
                                    "effects[].renderer_resource_requirements."
                                    "material_parent_chains[].parameters",
                                    "SERIALIZED_REFERENCE_SELECTED_SHADER_USE_UNASSESSED")
        for resource in effect["independent_resource_requirements"]["data_interfaces"]:
            put("SERIALIZED_DI_OBJECT_CANDIDATE", resource["class"] + "::" + resource["path"],
                "effects[].independent_resource_requirements.data_interfaces; "
                "stage2_di_default_binding_closure.per_effect",
                "SERIALIZED_OBJECT_NOT_INDEPENDENT_ACTIVE_EXECUTION_PROOF")
        for component in effect["independent_resource_requirements"]["component_instances"]:
            put("SOURCE_COMPONENT_INSTANCE", component["path"],
                "effects[].independent_resource_requirements.component_instances",
                "SCENE_ACTIVATION_AND_OVERRIDES_UNASSESSED")
        put("SYSTEM_OWNER_ACTIVATION", root, "effects[].independent_resource_requirements; "
            "effects[].lifecycle_source_selection", "SOURCE_INSTANCE_ACTIVATION_UNASSESSED")
        put("MATERIAL_COOK_EFFECT", root, "stage2_material_cook_recovery.per_effect",
            "COOK_PARTIAL_SHADER_BINDING_UNPROVEN",
            "cooked=" + str(materials[root]["cooked_count"]) + "/" +
            str(materials[root]["material_count"]))
        if version.startswith("5.0."):
            put("SOURCE_VERSION_BOUNDARY", "UE5.0_ASSET_ON_UE5.1.1_EXPORT",
                "effects[].saved_engine; effects[].source_engine_conversion",
                "ORIGINAL_UE5.0_BEHAVIOR_UNPROVEN")

    if counts["selected_module_calls"] != 8105 or counts["selected_stages"] != 1679:
        raise ValueError("STAGE2_SELECTED_GRAPH_SCOPE_CHANGED")
    if len([key for key, item in items.items()
            if item["kind"] == "NESTED_GRAPH_FUNCTION_VERSION"]) != 84:
        raise ValueError("STAGE2_NESTED_GRAPH_SCOPE_CHANGED")
    all_function_versions = global_direct_function_versions | {
        item["key"] for item in items.values()
        if item["kind"] == "NESTED_GRAPH_FUNCTION_VERSION"}
    if len(all_function_versions) != 215:
        raise ValueError("STAGE2_ALL_GRAPH_FUNCTION_VERSION_SCOPE_CHANGED")
    scriptless = data["coverage"]["nested_unresolved"]
    if len(scriptless) != 44 or len(set(scriptless)) != 44:
        raise ValueError("STAGE2_REACHABLE_SCRIPTLESS_CALL_SCOPE_CHANGED")
    for encoded in scriptless:
        reason, remainder = encoded.split(":", 1)
        parent, node_guid, signature = remainder.rsplit(":", 2)
        parent_item = (items.get("GRAPH_FUNCTION_VERSION::" + parent)
                       or items.get("NESTED_GRAPH_FUNCTION_VERSION::" + parent))
        if parent_item is None:
            raise ValueError("STAGE2_SCRIPTLESS_PARENT_GRAPH_MISSING:" + parent)
        for effect in parent_item["effects"]:
            item_id = add_item(
                items, "REACHABLE_SCRIPTLESS_SIGNATURE", parent + ":" + node_guid +
                ":" + signature, effect, next(row["saved_engine"] for row in effects
                                               if row["asset_path"] == effect),
                "coverage.nested_unresolved; effects[].graph_reachable_dependency_closure",
                "REACHABLE_NATIVE_OR_DI_SIGNATURE_SEMANTICS_UNPROVEN", reason)
            effect_items[effect].add(item_id)
    if graph_index and any(graph_index.get(key, {}).get("status") != "EXPORTED"
                           for key in all_function_versions):
        raise ValueError("STAGE2_SELECTED_GRAPH_EXPORT_MISSING")
    if graph_summaries is not None and set(graph_summaries) != all_function_versions:
        raise ValueError("STAGE2_SELECTED_GRAPH_SOURCE_SUMMARY_SCOPE_CHANGED")
    used_operations = ({op for summary in graph_summaries.values()
                        for op in summary["operation_counts"]}
                       if graph_summaries is not None else set())
    if ue_op_registry is not None and not used_operations <= set(ue_op_registry):
        raise ValueError("STAGE2_UE_OP_SOURCE_REGISTRATION_MISSING:" +
                         ",".join(sorted(used_operations - set(ue_op_registry))))
    if counts["enabled_emitters"] != data["coverage"]["enabled_emitters"]:
        raise ValueError("STAGE2_ENABLED_EMITTER_SCOPE_CHANGED")
    if counts["enabled_renderers"] != 385:
        raise ValueError("STAGE2_ENABLED_RENDERER_SCOPE_CHANGED")
    output_items = {}
    for key, row in sorted(items.items()):
        output_items[key] = {
            "kind": row["kind"], "key": row["key"],
            "effect_refs": sorted(row["effects"]),
            "source_versions": sorted(row["source_versions"]),
            "evidence": sorted(row["evidence"]), "states": sorted(row["states"]),
            "details": sorted(row["details"])}
        if row["kind"] in ("GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION") \
                and graph_index:
            output_items[key]["source_graph_file"] = graph_index[row["key"]]["file"]
            if graph_summaries is not None:
                output_items[key]["source_graph"] = graph_summaries[row["key"]]
    kinds = Counter(row["kind"] for row in output_items.values())
    if kinds["REACHABLE_SCRIPTLESS_SIGNATURE"] != 44:
        raise ValueError("STAGE2_REACHABLE_SCRIPTLESS_WORKLIST_SCOPE_CHANGED")
    operation_effects = defaultdict(set)
    for row in output_items.values():
        graph = row.get("source_graph")
        if graph is None:
            continue
        for operation in graph["operation_counts"]:
            operation_effects[operation].update(row["effect_refs"])
    operator_compare = {}
    if solum_direct_ops is not None:
        for operation in sorted(used_operations):
            operator_compare[operation] = {
                "effect_refs": sorted(operation_effects[operation]),
                "ue_source": ue_op_registry[operation],
                "solum_direct_evaluator_branch": operation in solum_direct_ops,
                "status": ("DIRECT_BRANCH_PRESENT_DOMAIN_AND_EXECUTION_UNASSESSED"
                           if operation in solum_direct_ops else
                           "NO_DIRECT_MODULE_EVAL_BRANCH_COMPILED_USE_UNASSESSED")}
    return {
        "status": "ACTIVE_DEPENDENCY_WORKLIST_NOT_SEMANTIC_PARITY",
        "source_archive_sha256": data["authority"]["editor_export_archive_sha256"],
        "compiled_archive_sha256": preflight["source_archive_sha256"],
        "effects_total": 50, "effect_roots": sorted(roots),
        "graph_function_versions_total": len(all_function_versions),
        "graph_function_versions_exported": (len(all_function_versions) if graph_index else 0),
        "graph_function_versions_source_read": (len(graph_summaries)
                                                if graph_summaries is not None else 0),
        "used_operation_kinds": len(used_operations),
        "used_operation_source_registered": (len(used_operations)
                                             if ue_op_registry is not None else 0),
        "operation_source_registry": ({op: ue_op_registry[op] for op in sorted(used_operations)}
                                      if ue_op_registry is not None else {}),
        "operator_source_vs_solum": operator_compare,
        "operator_direct_branch_count": sum(row["solum_direct_evaluator_branch"]
                                            for row in operator_compare.values()),
        "scope_counts": dict(counts), "item_counts_by_kind": dict(sorted(kinds.items())),
        "items_total": len(output_items), "items": output_items,
        "per_effect_item_ids": {root: sorted(effect_items[root]) for root in sorted(roots)},
        "source_boundaries": ["UE5.1.1 source commit bd14f12b6ec2153ef168a4ae958be8f68d3cd68b",
                              "UE5.0.0 saved assets require original-version behavior check"],
        "limits": ["Direct graph calls (131 function versions) plus nested reachable graph versions (84 additional) are separate scopes; neither proves reached runtime branches",
                   "This worklist groups selected/compiled requirements and separately marked serialized candidates; graph selection does not prove reached runtime branches",
                   "Compiled body/callsite does not close nested helpers, temporal state, RNG, bindings, or original UE5.0 behavior",
                   "Renderer references and cooked material observations do not bind a selected shader to an active renderer",
                   "Default DI object joins do not prove host overrides or scene activation"]}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--editor-index", required=True, type=Path)
    parser.add_argument("--editor-receipt", required=True, type=Path)
    parser.add_argument("--editor-archive", required=True, type=Path)
    parser.add_argument("--ue-op-source", required=True, type=Path)
    parser.add_argument("--solum-module-eval-source", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    index_bytes = args.editor_index.read_bytes()
    receipt = json.loads(args.editor_receipt.read_text())
    expected_index = receipt.get("output_files", {}).get("index.json", {})
    if (len(index_bytes) != expected_index.get("bytes")
            or hashlib.sha256(index_bytes).hexdigest() != expected_index.get("sha256")):
        raise ValueError("STAGE2_EDITOR_GRAPH_INDEX_HASH_MISMATCH")
    index = json.loads(index_bytes)
    required = {dependency for effect in data["effects"]
                for dependency in effect["graph_reachable_dependency_closure"]}
    graph_summaries = scan_source_graphs(
        args.editor_archive, index["graphs"], required,
        data["authority"]["editor_export_archive_sha256"])
    ue_op_registry = load_ue_op_registry(args.ue_op_source)
    solum_direct_ops = load_solum_direct_operator_branches(args.solum_module_eval_source)
    # Keep independently verified status/evidence when a source re-scan is
    # byte-for-byte the same item. A changed source item is re-assessed, while
    # its old receipt remains available for explicit delta review.
    from ue_stage2_status_ready import (add_inactive_renderers, add_inline_hlsl,
                                        derive as derive_status)
    previous = data.get("stage2_active_dependency_worklist", {}).get("items", {})
    current = derive(data, index, receipt, graph_summaries,
                     ue_op_registry, solum_direct_ops)
    add_inline_hlsl(current)
    add_inactive_renderers(data, current)
    retired = data.setdefault("stage2_retired_work_item_controls", {})
    for key, row in current["items"].items():
        prior = previous.get(key, {})
        control = prior.get("control")
        if control is None:
            continue
        if {field: value for field, value in prior.items() if field != "control"} == row:
            row["control"] = control
        else:
            retired[control["id"]] = {"item_key": key,
                                      "previous_control": control,
                                      "reason": "SOURCE_ITEM_IDENTITY_CHANGED_REASSESS"}
    data["stage2_active_dependency_worklist"] = current
    derive_status(data)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2_worklist_", suffix=".json",
                                     delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, args.requirements)
    result = data["stage2_active_dependency_worklist"]
    print(json.dumps({"status": result["status"], "items_total": result["items_total"],
                      "graph_function_versions_exported": result["graph_function_versions_exported"],
                      "graph_function_versions_source_read": result["graph_function_versions_source_read"],
                      "used_operation_source_registered": result["used_operation_source_registered"],
                      "operator_direct_branch_count": result["operator_direct_branch_count"],
                      "item_counts_by_kind": result["item_counts_by_kind"]},
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
