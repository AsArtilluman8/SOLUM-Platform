#!/usr/bin/env python3
"""Batch source-selection diagnostics, deliberately NOT a Niagara interpreter.

Read saved native Editor objects, annotate the existing ALL50 requirements. Known
static choices are separated from unresolved defaults and runtime conditions.
No translator/runtime fallback, guessed branch, or generated parity claim.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

from ue_source_behavior_cache import read_cached, props, UE_COMMIT
from ue_source_behavior_inventory import decode_parameter_store
from ue_source_pin_bridge import match_pin
from ue_stage2_current_pin_map import hash_file, load_graph_pin_map

OBJECT_REF = re.compile(r"(?:/[A-Za-z0-9_]+)+(?:\.[A-Za-z0-9_:./]+)?")
GUID_PAIR = re.compile(r"\(([A-F0-9]{32}),\s*([A-F0-9]{32})\)")
ENUM_LABEL = re.compile(r'\("([^"\\]+)",\s*NSLOCTEXT\("[^"\\]*",\s*"[^"\\]*",\s*"((?:[^"\\]|\\.)*)"\)\)')
NATIVE_ENUMS = {'/Script/Niagara.ENiagaraCoordinateSpace': {
    'Simulation': 'Simulation', 'World': 'World', 'Local': 'Local'}}
SOLVER_SCRIPT = '/Niagara/Modules/Solvers/SolveForcesAndVelocity.SolveForcesAndVelocity'
SOLVER_OR_READS = {'Particles.RotationalVelocityEnabled', 'Module.Manually Enable Rotational Solver'}
SOLVER_DRAG_READ = 'Particles.DragLocalOffsetEnabled'


def selected_renderer_pairs(effect):
    """Yield only renderer layers UE actually enables in selected emitters."""
    for emitter in effect["emitters"]:
        if not emitter["enabled"]:
            continue
        for renderer in emitter["renderers"]:
            enabled = renderer["source_properties"].get("bIsEnabled")
            if enabled not in ("True", "False"):
                raise ValueError("RENDERER_ENABLED_SOURCE_MISSING:" + renderer["path"])
            if enabled == "True":
                yield emitter, renderer


def pin_type(pin):
    return pin.get("type", {}).get("PinSubCategoryObject", "")


def param_map(pin):
    return pin_type(pin).endswith(".NiagaraParameterMap'")


def switch_choice(node, caller, enum_maps, context):
    data = node.get("properties", {}).get("SwitchTypeData", "")
    name = node.get("properties", {}).get("InputParameterName")
    constant = re.search(r'SwitchConstant="?([^,)" ]+)', data)
    if constant:
        name = constant[1]
        if name == "Function.DebugState":
            # NiagaraNodeFunctionCall passes its stored DebugState into
            # FCompileConstantResolver; the enum is NoDebug=0, Basic=1.
            raw_state = caller.get("properties", {}).get("DebugState")
            if raw_state in ("NoDebug", "Basic"):
                return {"parameter": name, "choice": "No Debug" if raw_state == "NoDebug" else "Basic",
                        "numeric_value": 0 if raw_state == "NoDebug" else 1,
                        "authority": "UE_FUNCTION_CALL_DEBUG_STATE", "raw": raw_state,
                        "source": "NiagaraNodeFunctionCall.cpp / NiagaraParameterMapHistory.cpp / NiagaraCommon.h"}
        value = context.get(name)
        return {"parameter": name, "choice": value, "authority": "UE_COMPILE_CONTEXT" if value is not None else
                "COMPILER_CONSTANT_UNRESOLVED", "raw": data}
    if "bExposeAsPin=True" in data:
        compiled = context.get('_compiled_static_overrides', {}).get(node['guid'])
        if compiled is not None:
            return {"parameter": name, "choice": 'true' if compiled else 'false',
                    "authority": "EXACT_STAGE_FRESH_UE_COMPILER_HLSL",
                    "compiled_bool": compiled,
                    "source": "hash-gated SetConstantByStaticVariable receipt"}
        selector = node.get("properties", {}).get("SelectorGuid")
        found = [p for p in node.get("pins", []) if p.get("persistent_guid") == selector]
        return {"parameter": name, "choice": None,
                "authority": "STATIC_SELECTOR_REQUIRES_PARAMETER_HISTORY" if len(found) == 1 else
                             "STATIC_SELECTOR_PIN_REQUIRES_PERSISTENT_GUID",
                "selector_pin": found[0]["key"] if len(found) == 1 else None}
    matches = [p for p in caller.get("pins", []) if p.get("direction") == "INPUT" and
               p.get("name") == name and not p.get("orphaned")]
    if len(matches) != 1:
        return {"parameter": name, "choice": None, "authority": "CALLER_STATIC_PIN_MISSING_OR_AMBIGUOUS"}
    pin = matches[0]
    raw = pin.get("default_value", "")
    if pin.get("linked_pin_keys"):
        return {"parameter": name, "choice": None, "authority": "LINKED_STATIC_PIN_NOT_LITERAL", "raw": raw}
    if "SwitchType=Enum" in data:
        refs = OBJECT_REF.findall(data)
        enum_path = next((p for p in refs if p.startswith(("/Niagara/", "/Script/Niagara."))), None)
        label = (NATIVE_ENUMS.get(enum_path) or enum_maps.get(enum_path, {})).get(raw)
        result = {"parameter": name, "choice": label, "raw": raw, "enum": enum_path,
                "authority": ("UE_NATIVE_ENUM_DECLARATION" if enum_path in NATIVE_ENUMS else
                              "EDITOR_ENUM_DISPLAY_LABEL") if label is not None else "ENUM_MAPPING_UNRESOLVED",
                "source": "NiagaraTypes.h:532-541" if enum_path in NATIVE_ENUMS else "Editor DisplayNameMap",
                "limit": "BRANCH_PIN_NAME_CHECK_NOT_COMPILED_EXECUTION" if enum_path in NATIVE_ENUMS else
                         "ENUM_INDEX_TABLE_AND_OUTDATED_PIN_CHECK_NOT_EXPORTED"}
        entries = context.get("_enum_tables", {}).get(enum_path, ())
        valid = [e for e in entries if not e["name"].endswith("_MAX")]
        matches = [e for e in valid if e["name"].rsplit("::", 1)[-1] == raw]
        if (len(matches) == 1 and len(valid) == int(node.get("properties", {}).get("NumOptionsPerVariable", "0"))
                and [e["value"] for e in valid] == list(range(len(valid)))
                and [e["index"] for e in valid] == list(range(len(valid)))):
            result["numeric_value"] = matches[0]["value"]
            result["numeric_authority"] = "UE_ENUM_TABLE_INDEX_VALUE_AND_GET_VAR_INDEX"
        return result
    if "SwitchType=Integer" in data:
        try:
            count = int(node["properties"]["NumOptionsPerVariable"])
            value = str(max(0, min(count - 1, int(raw)))) if count > 0 else None
        except (ValueError, KeyError):
            value = None
    else:
        # Do not reproduce UE's permissive empty-string=false as a missing-data shortcut.
        value = raw if raw in ("true", "false") and pin_type(pin).endswith(".NiagaraBool'") else None
    return {"parameter": name, "choice": value, "raw": raw,
            "authority": "CALLER_TYPED_LITERAL" if value is not None else "STATIC_LITERAL_UNRESOLVED"}


def source_enum_branch(node, output_pin, choice):
    """Mirror UE5.1 StaticSwitch GetVarIndex and ordered input/output pins.

    The serialized display pin label can be stale while the UE positional
    choice remains functional. A malformed pin shape is never guessed.
    """
    value = choice.get("numeric_value")
    if not isinstance(value, int):
        return None
    inputs = [p for p in node["pins"] if p["direction"] == "INPUT" and
              p["name"] != "Add" and not p.get("orphaned")]
    outputs = [p for p in node["pins"] if p["direction"] == "OUTPUT" and
               p["name"] != "Add" and not p.get("orphaned")]
    try:
        options = int(node["properties"]["NumOptionsPerVariable"])
    except (KeyError, ValueError):
        return None
    if (options <= 0 or not outputs or len(inputs) != options * len(outputs)
            or not 0 <= value < options):
        return None
    output_index = next((i for i, p in enumerate(outputs) if p["key"] == output_pin["key"]), None)
    return inputs[value * len(outputs) + output_index] if output_index is not None else None


def selector_expression(pins, key, visited=None):
    """Inventory a linked static selector's authored inputs, not its value.

    A ParameterMapGet is intentionally a read, never its fallback literal:
    the active value needs UE's parameter-map history and write order.
    """
    visited = set() if visited is None else visited
    if key in visited or key not in pins:
        return {"kind": "CYCLE_OR_MISSING_LINK", "pin": key}
    visited = visited | {key}
    node, pin = pins[key]
    if pin["direction"] == "INPUT":
        links = pin.get("linked_pin_keys", [])
        if len(links) != 1:
            return {"kind": "UNLINKED_OR_AMBIGUOUS_INPUT", "pin": key,
                    "default": pin.get("default_value"), "links": len(links)}
        return selector_expression(pins, links[0], visited)
    kind = node["class"]
    if kind == "NiagaraNodeParameterMapGet":
        return {"kind": "PARAMETER_MAP_READ", "pin": key, "variable": pin["name"]}
    if kind == "NiagaraNodeReroute":
        inputs = [p for p in node["pins"] if p["direction"] == "INPUT"]
        return selector_expression(pins, inputs[0]["key"], visited) if len(inputs) == 1 else {
            "kind": "REROUTE_INPUT_SHAPE_UNKNOWN", "pin": key}
    if kind == "NiagaraNodeOp":
        inputs = [p for p in node["pins"] if p["direction"] == "INPUT" and p["name"] != "Add"]
        return {"kind": "AUTHORED_OP", "op": node.get("properties", {}).get("OpName"),
                "inputs": [selector_expression(pins, p["key"], visited) for p in inputs]}
    return {"kind": "UNASSESSED_SOURCE_NODE", "class": kind, "pin": key}


def solver_compiled_overrides(graph, receipt):
    """Bind a fresh compiler receipt only to the two exact authored selectors.

    The receipt is stage-specific. The caller verifies stage and HLSL identity;
    this function verifies graph identity instead of trusting node display names.
    """
    pins = {p['key']: (node, p) for node in graph['nodes'] for p in node.get('pins', [])}
    found = {}
    for node in graph['nodes']:
        if node['class'] != 'NiagaraNodeStaticSwitch' or 'bExposeAsPin=True' not in node['properties'].get('SwitchTypeData', ''):
            continue
        selector = node['properties'].get('SelectorGuid')
        matches = [p for p in node['pins'] if p.get('persistent_guid') == selector]
        if len(matches) != 1:
            continue
        expr = selector_expression(pins, matches[0]['key'])
        if (expr.get('kind') == 'AUTHORED_OP' and expr.get('op') == 'Boolean::LogicOr' and
                {v.get('variable') for v in expr.get('inputs', [])} == SOLVER_OR_READS and
                len(expr['inputs']) == 2 and all(v.get('kind') == 'PARAMETER_MAP_READ' for v in expr['inputs'])):
            kind = 'rotational'
        elif expr.get('kind') == 'PARAMETER_MAP_READ' and expr.get('variable') == SOLVER_DRAG_READ:
            kind = 'drag'
        else:
            continue
        if kind in found:
            raise ValueError('SOLVER_COMPILED_SELECTOR_GRAPH_NOT_UNIQUE:' + kind)
        found[kind] = node['guid']
    if set(found) != {'rotational', 'drag'}:
        raise ValueError('SOLVER_COMPILED_SELECTOR_GRAPH_IDENTITY_MISMATCH')
    first = receipt['rotational_or_static_value']
    drag = receipt['drag_static_value']
    status = receipt['drag_selector_status']
    if (first not in (0, 1) or
            (first == 0 and (status != 'PRUNED_BY_ROTATIONAL_FALSE' or drag is not None)) or
            (first == 1 and (status != 'COMPILED_FALSE' or drag != 0))):
        raise ValueError('SOLVER_COMPILED_SELECTOR_RECEIPT_INCONSISTENT')
    result = {found['rotational']: first}
    if first == 1:
        result[found['drag']] = drag
    return result


def selected_graph(graph, caller, enum_maps, context, output_usage=None, output_id=None):
    nodes = graph.get("nodes", [])
    pins = {p["key"]: (n, p) for n in nodes for p in n.get("pins", [])}
    outputs = [n for n in nodes if n["class"] == "NiagaraNodeOutput" and
               (output_usage is None or n["properties"].get("ScriptType") == output_usage) and
               (output_id is None or n["properties"].get("ScriptTypeId") == output_id)]
    choices, visited, active_nodes, missing = {}, set(), set(), set()
    reads, writes, conditional_default_reads = set(), set(), set()

    def visit(key):
        if key in visited:
            return
        visited.add(key)
        if key not in pins:
            missing.add("PIN_LINK_NOT_EXPORTED:" + key)
            return
        node, pin = pins[key]
        active_nodes.add(node["index"])
        kind = node["class"]
        inputs = [p for p in node.get("pins", []) if p["direction"] == "INPUT" and
                  p["name"] != "Add" and not p.get("orphaned")]
        if pin["direction"] == "INPUT":
            for source in pin.get("linked_pin_keys", []):
                visit(source)
            return
        if kind in ("NiagaraNodeStaticSwitch", "NiagaraNodeUsageSelector"):
            choice = (switch_choice(node, caller, enum_maps, context) if kind == "NiagaraNodeStaticSwitch" else
                      {"parameter": "Script.Context", "choice": context.get("Script.Context"),
                       "authority": "UE_USAGE_GROUP"})
            choices[node["guid"]] = choice
            if choice["authority"] == "STATIC_SELECTOR_REQUIRES_PARAMETER_HISTORY":
                choice["authored_selector_expression"] = selector_expression(pins, choice["selector_pin"])
            if choice["choice"] is not None:
                positional = source_enum_branch(node, pin, choice)
                selected = ([positional] if positional else
                            [] if "numeric_value" in choice else
                            [p for p in inputs if p["name"] == pin["name"] + " if " + choice["choice"]])
                if len(selected) == 1:
                    if positional:
                        choice["branch_authority"] = "UE_STATIC_SWITCH_ORDERED_PIN_INDEX"
                        choice["selected_pin"] = positional["key"]
                        choice["stale_display_label"] = (positional["name"] != pin["name"] + " if " + choice["choice"])
                    visit(selected[0]["key"])
                    return
                choice["authority"] = "SELECTED_BRANCH_PIN_MISSING_OR_AMBIGUOUS"
                choice["choice"] = None
            missing.add(choice["authority"])
        if node["properties"].get("bIsNodeEnabled") == "False":
            inputs = [p for p in inputs if param_map(p)]
        if kind == "NiagaraNodeParameterMapGet":
            reads.add(pin["name"])
            # Native GetDefaultPin requires PersistentGuid, not exported PinId.
            # Keep independent upstream chains; default edges remain conditional.
            if "persistent_guid" not in pin:
                missing.add("DEFAULT_PIN_PERSISTENT_GUID_NOT_EXPORTED")
                conditional_default_reads.add(pin["name"])
            else:
                pairs = dict(GUID_PAIR.findall(node["properties"].get("PinOutputToPinDefaultPersistentId", "")))
                target = pairs.get(pin["persistent_guid"])
                defaults = [p for p in inputs if target and p.get("persistent_guid") == target]
                if len(defaults) == 1:
                    inputs = [p for p in inputs if param_map(p)] + defaults
                    conditional_default_reads.add(pin["name"])
                else:
                    missing.add("DEFAULT_PIN_ASSOCIATION_UNRESOLVED_AFTER_BRIDGE")
        if kind == "NiagaraNodeParameterMapSet":
            writes.update(p["name"] for p in inputs if not param_map(p))
        for p in inputs:
            visit(p["key"])

    for out in outputs:
        for pin in out.get("pins", []):
            if pin["direction"] == "INPUT":
                for source in pin.get("linked_pin_keys", []):
                    visit(source)
    if len(outputs) != 1:
        missing.add("NESTED_OUTPUT_SELECTION_NOT_UNIQUE")
    deps = {d["node_guid"]: d for d in graph.get("function_dependencies", [])}
    calls = []
    for n in nodes:
        if n["index"] in active_nodes and n["class"] == "NiagaraNodeFunctionCall" and n["properties"].get("bIsNodeEnabled") != "False":
            calls.append({"guid": n["guid"], "dependency": deps.get(n["guid"]),
                          "signature": n["properties"].get("Signature") if not deps.get(n["guid"], {}).get("script_path") else None})
    return {"static_choices": choices, "reads": sorted(reads), "writes": sorted(writes),
            "conditional_default_reads": sorted(conditional_default_reads), "calls": calls,
            "reachable_nodes": len(active_nodes), "missing": sorted(missing),
            "status": "STATIC_PRUNED_POSSIBLE_REQUIREMENTS_NOT_COMPILED_CULLING"}


def build(export_dir, cache, requirements, raw_bridge=None, current_pin_map=None):
    index = json.loads((export_dir / "index.json").read_text())
    manifest = json.loads((cache / "manifest.json").read_text())
    if manifest["source_sha256"] != requirements["authority"]["editor_export_archive_sha256"]:
        raise ValueError("CACHE_SOURCE_IDENTITY_MISMATCH")
    enum_maps, objects, class_counts = {}, {}, Counter()
    bridge_index = json.loads((raw_bridge / "index.json").read_text()) if raw_bridge else {}
    bridge_totals = Counter()
    current_index = json.loads((current_pin_map / 'current_pin_map_index.json').read_text()) if current_pin_map else None
    enum_tables = json.loads((current_pin_map / 'analysis.json').read_text())['enum_tables'] if current_pin_map else {}
    compiled = requirements.get('stage2_compiled_selector_preflight', {})
    receipts = {}
    if compiled:
        if (compiled.get('archive_sha256') != requirements['stage2_editor_supplement']['archive_sha256'] or
                compiled.get('status') != 'FRESH_COMPILED_STATIC_BRANCH_RECEIPT_NOT_FULL_RUNTIME_PARITY'):
            raise ValueError('SOLVER_COMPILED_RECEIPT_SOURCE_MISMATCH')
        for row in compiled['receipts']:
            key = (row['effect'], row['script'], row['usage'])
            if key in receipts:
                raise ValueError('SOLVER_COMPILED_RECEIPT_DUPLICATE_STAGE')
            receipts[key] = row
        if len(receipts) != 327:
            raise ValueError('SOLVER_COMPILED_RECEIPT_COUNT_CHANGED')
    unused_receipts = set(receipts)
    current_source = None
    if current_index:
        current_file = current_pin_map / 'current_pin_map.jsonl'
        if (hash_file(current_file) != current_index['map_sha256'] or
                current_index['source_archive_sha256'] != requirements['stage2_editor_supplement']['archive_sha256']):
            raise ValueError('CURRENT_PIN_MAP_PROVENANCE_MISMATCH')
        current_source = current_file.open('rb')
    @lru_cache(maxsize=8)
    def bridge_for(package):
        entry = bridge_index.get("packages", {}).get(package, {})
        return read_cached(raw_bridge / entry["file"]) if entry.get("file") else {}
    for filename in sorted({v["file"] for v in index["packages"].values() if v.get("file")}):
        package = read_cached(cache / filename)
        for o in package.get("objects", []):
            cls = o["class"]
            class_counts[cls] += 1
            if cls.endswith("UserDefinedEnum"):
                values = ENUM_LABEL.findall(props(o).get("DisplayNameMap", ""))
                enum_maps[o["path"]] = {k: v.replace('\\"', '"') for k, v in values}
            if "Material" in cls or "DataInterface" in cls or "NiagaraComponent" in cls:
                objects[o["path"]] = {"class": cls, "outer": o.get("outer"), "props": props(o), "file": filename}

    @lru_cache(maxsize=24)
    def graph_for(key):
        filename = index["graphs"].get(key, {}).get("file")
        if not filename:
            return None
        graph = read_cached(cache / filename)
        if current_source is not None:
            current_pins = load_graph_pin_map(current_index, current_source, key, graph)
            for node in graph['nodes']:
                for pin in node['pins']:
                    current_guid = current_pins.get(pin['key'])
                    if current_guid:
                        pin['persistent_guid'] = current_guid
                        bridge_totals['current_pins_matched'] += 1
                    else:
                        pin.pop('persistent_guid', None)
                        bridge_totals['current_pins_zero'] += 1
            return graph
        raw = bridge_for(key.split(".", 1)[0])
        if raw:
            by_key = {p["key"]: p["guid"] for n in graph["nodes"] for p in n["pins"]}
            for node in graph["nodes"]:
                for pin in node["pins"]:
                    ids = [by_key.get(k) for k in pin.get("linked_pin_keys", [])]
                    value = match_pin(node, pin, raw, ids) if all(ids) else None
                    if value:
                        pin["persistent_guid"] = value
                        bridge_totals["matched_pin_visits"] += 1
                    else:
                        bridge_totals["unmatched_pin_visits"] += 1
        return graph

    totals, gaps = Counter(), defaultdict(set)
    root_map = {x["asset_path"]: x for x in index["roots"]}
    previous_preflight = requirements.get("stage2_selection_batch", {}).get("mapget_preflight")
    requirements["stage2_selection_batch"] = {"source_commit": UE_COMMIT,
        "interpretation": "Authoritative stored inputs + static branches; 327 exact solver selectors use fresh compiled HLSL, NOT full behavior parity",
        "enum_display_maps": enum_maps, "export_object_classes": dict(sorted(class_counts.items()))}
    if previous_preflight:
        requirements["stage2_selection_batch"]["mapget_preflight"] = previous_preflight
    for effect in requirements["effects"]:
        source = read_cached(cache / root_map[effect["asset_path"]]["file"])
        emitters = {e["instance"]: e for e in source["emitters"]}
        stage_sources = {(owner, s["path"], s["usage"]): s for owner, scripts in
                         [("SYSTEM", source["system_scripts"])] + [(e["instance"], e["scripts"]) for e in source["emitters"]]
                         for s in scripts}
        effect["source_exposed_parameters"] = decode_parameter_store(source["exposed_parameters"])
        summaries = []
        for stage in effect["stages"]:
            script = stage_sources[(stage["owner"], stage["script_key"].rsplit("@", 1)[0], stage["usage"])]
            stage["source_stored_parameters"] = decode_parameter_store(script["rapid_iteration"])
            totals["typed_stored_parameters"] += len(stage["source_stored_parameters"])
            if stage["usage"] == "ParticleGPUComputeScript":
                continue
            graph = graph_for(stage["script_key"])
            if not graph:
                continue
            by_guid = {n["guid"]: n for n in graph["nodes"]}
            emitter = emitters.get(stage["owner"], {})
            ep = props(emitter.get("selected_data", {}))
            usage = stage["usage"]
            context = {"Script.Context": "System" if usage.startswith("System") else
                       "Emitter" if usage.startswith("Emitter") else "Particle",
                       "Script.Usage": "Event" if usage == "ParticleEventScript" else
                       "Simulation Stage" if usage == "ParticleSimulationStageScript" else
                       "Spawn" if "Spawn" in usage else "Update",
                       "Emitter.LocalSpace": ep.get("bLocalSpace", "").lower() or None,
                       "Emitter.Determinism": ep.get("bDeterminism", "").lower() or None,
                       "Emitter.SimulationTarget": {"CPUSim": "CPUSim", "GPUComputeSim": "GPUCompute Sim"}.get(ep.get("SimTarget"))}
            receipt_key = (effect['asset_path'], stage['script_key'], usage)
            receipt = receipts.get(receipt_key)
            if receipt is not None:
                code = stage.get('current_compiled_source', {}).get('code', {}).get(receipt['code_variant'])
                if (not code or len(stage['current_compiled_source']['code']) != 1 or
                        code['sha256'] != receipt['code_sha256'] or
                        not stage['current_compiled_source'].get('source_synchronized') or
                        stage['current_compiled_source'].get('compile_status') != 'NCS_UpToDate'):
                    raise ValueError('SOLVER_COMPILED_RECEIPT_STAGE_HASH_OR_FRESHNESS_MISMATCH')
                unused_receipts.remove(receipt_key)
            for call in stage["module_calls"]:
                if call.get("node_enabled") == "False":
                    call["source_selection"] = {"status": "DISABLED_CALL_NOT_EXECUTED"}
                    totals["disabled_calls"] += 1
                    continue
                caller = by_guid.get(call["node_guid"])
                child_key = f"{call['script_path']}@{call.get('selected_version') or '0' * 32}"
                child = graph_for(child_key)
                if not caller or not child:
                    call["source_selection"] = {"status": "EXACT_CALL_OR_GRAPH_MISSING"}
                    gaps["EXACT_CALL_OR_GRAPH_MISSING"].add(effect["asset_path"])
                    continue
                call_context = {**context, "_enum_tables": enum_tables}
                compiler_overrides = None
                if call['script_path'] == SOLVER_SCRIPT and receipt is not None:
                    compiler_overrides = solver_compiled_overrides(child, receipt)
                    call_context['_compiled_static_overrides'] = compiler_overrides
                    totals['compiled_solver_receipts_applied'] += 1
                selection = selected_graph(child, caller, enum_maps, call_context)
                if compiler_overrides is not None:
                    used = {guid for guid, choice in selection['static_choices'].items()
                            if choice['authority'] == 'EXACT_STAGE_FRESH_UE_COMPILER_HLSL'}
                    if used != set(compiler_overrides):
                        raise ValueError('SOLVER_COMPILED_SELECTOR_ACTIVE_BRANCH_MISMATCH')
                call["source_selection"] = selection
                for reason in selection["missing"]:
                    gaps[reason].add(effect["asset_path"])
                totals["direct_call_contexts"] += 1
                totals["static_choice_rows"] += len(selection["static_choices"])
                totals["unresolved_static_choices"] += sum(c["choice"] is None for c in selection["static_choices"].values())
                if call["script_path"].endswith(("EmitterState.EmitterState", "SpawnBurst_Instantaneous.SpawnBurst_Instantaneous")):
                    summaries.append({"owner": stage["owner"], "stage": usage, "call_guid": call["node_guid"],
                        "script": child_key, "static_inputs": {v["parameter"]: v for v in selection["static_choices"].values()},
                        "status": "STORED_INPUTS_AND_BRANCHES_PARTIAL_NOT_FINAL_EXECUTION"})
        effect["lifecycle_source_selection"] = summaries
        # Separate the exact rendering resources from graph execution evidence.
        contracts = []
        for emitter, renderer in selected_renderer_pairs(effect):
            refs = sorted(set(r for value in renderer["source_properties"].values()
                              for r in OBJECT_REF.findall(value or "") if r.startswith(("/Game/", "/Engine/"))))
            materials = [r for r in refs if "Material" in objects.get(r, {}).get("class", "")]
            chains = []
            for path in materials:
                chain, visited = [], set()
                while path and path not in visited:
                    visited.add(path)
                    obj = objects.get(path)
                    if not obj:
                        chain.append({"path": path, "status": "RESOURCE_OBJECT_NOT_EXPORTED"})
                        break
                    p = obj["props"]
                    chain.append({"path": path, "class": obj["class"], "file": obj["file"],
                                  "parameters": {k: v for k, v in p.items() if k in (
                                      "Parent", "ScalarParameterValues", "VectorParameterValues", "TextureParameterValues",
                                      "BasePropertyOverrides", "StaticParameters", "BlendMode", "ShadingModel", "ShadingModels",
                                      "TwoSided", "bDisableDepthTest", "OpacityMaskClipValue", "MaterialDomain")}})
                    parent = OBJECT_REF.findall(p.get("Parent", ""))
                    path = next((r for r in parent if r.startswith(("/Game/", "/Engine/"))), None)
                chains.append(chain)
            contracts.append({"emitter": emitter["instance"], "renderer": renderer["path"],
                              "resources": refs, "material_parent_chains": chains,
                              "status": "AUTHORED_RENDERER_REFERENCES_NOT_FINAL_RUNTIME_BINDING"})
        effect["renderer_resource_requirements"] = contracts
    requirements["stage2_selection_batch"]["counts"] = dict(sorted(totals.items()))
    if unused_receipts or (receipts and totals['compiled_solver_receipts_applied'] != len(receipts)):
        raise ValueError('SOLVER_COMPILED_RECEIPT_NOT_APPLIED_TO_EXACT_CALL')
    requirements["stage2_selection_batch"]["persistent_pin_bridge"] = {
        "cache": str(current_pin_map or raw_bridge) if (current_pin_map or raw_bridge) else None,
        "counts": dict(bridge_totals),
        "limit": ("Current Editor GUIDs joined only after GUID-agnostic graph shape hash; cache-load visits, not unique pins or behavior parity"
                  if current_pin_map else
                  "Counts are cache-load visits, not unique pins; exact raw node/pin/type/default/links join, never whole-effect parity")}
    requirements["stage2_selection_batch"]["shared_selection_gaps"] = {k: sorted(v) for k, v in sorted(gaps.items())}
    gate = requirements.get('stage2_completion_gate')
    if gate is not None:
        gate['selection_counts'] = requirements['stage2_selection_batch']['counts']
        gate['status'] = 'NOT_CLOSED'
        gate['selection_limit'] = ('0 unresolved selected static choices in saved UE5.1.1 stage graphs; '
                                   'native DI/RNG/material/renderer/event/owner source behavior remains partial')
    if current_source is not None:
        current_source.close()
    return requirements


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--export-dir", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--raw-bridge", type=Path)
    parser.add_argument("--current-pin-map", type=Path)
    args = parser.parse_args()
    result = build(args.export_dir, args.cache, json.loads(args.requirements.read_text()),
                   args.raw_bridge, args.current_pin_map)
    temporary = args.requirements.with_suffix(args.requirements.suffix + ".pending")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(args.requirements)
    print(json.dumps(result["stage2_selection_batch"]["counts"], sort_keys=True))
    print(json.dumps({k: len(v) for k, v in result["stage2_selection_batch"]["shared_selection_gaps"].items()}, sort_keys=True))


if __name__ == "__main__":
    main()
