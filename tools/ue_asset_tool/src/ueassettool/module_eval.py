"""Fail-closed host evaluator for the first generic Niagara graph subset.

This is a semantic unit-test tool, not a SOLUM runtime or a GPU translator.
Only parameter-map reads/writes and typed arithmetic are supported; any
unrecognized active node rejects execution instead of guessing by asset name.
"""

import math
import copy
import struct
import hashlib
from dataclasses import dataclass
from pathlib import Path
from .contracts import _decoded_values
from .curve import (NIAGARA_NATIVE_CURVE_SIGNATURES, NIAGARA_NATIVE_CURVE_CHANNELS,
                    NIAGARA_NATIVE_CURVE_FUNCTION_NAMES)


_EXECUTION_STATES = frozenset(("Active", "Inactive", "InactiveClear",
                               "Complete", "Disabled"))


@dataclass(frozen=True)
class UnresolvedCallInput:
    """Host-only binding barrier; never a default or a runtime value."""
    target: str
    reason_code: str
    source_kind: str
    source_parameter: str = None
    source_function: str = None
    source_function_version: str = None


def _resolved_input(value):
    if isinstance(value, UnresolvedCallInput):
        raise ValueError(value.reason_code + ":" + value.target)
    return value


def _validate_numeric_position_contract(op, input_types, output_type):
    """Pinned nominal Position policy; a float3 is not implicitly a Position."""
    position='/Script/Niagara.NiagaraPosition'
    positions=[value==position for value in input_types]
    count=sum(positions)
    expected=None
    if op=='Numeric::Add':
        if count>1:raise ValueError('MODULE_EVAL_ADD_POSITION_CONTRACT_INVALID')
        expected=position if count else None
    elif op=='Numeric::Subtract':
        if count>2:raise ValueError('MODULE_EVAL_SUBTRACT_POSITION_CONTRACT_INVALID')
        expected=position if count==1 else '/Script/CoreUObject.Vector3f' if count==2 else None
    elif op=='Numeric::Mul':
        if count:raise ValueError('MODULE_EVAL_MUL_POSITION_CONTRACT_INVALID')
    elif op in ('Numeric::Sine(Degrees)','Numeric::Cosine(Degrees)',
                'Numeric::Sine(Radians)','Numeric::Cosine(Radians)'):
        if count:raise ValueError('MODULE_EVAL_TRIG_POSITION_CONTRACT_INVALID')
    elif op=='Numeric::Pow':
        if count:raise ValueError('MODULE_EVAL_POW_POSITION_CONTRACT_INVALID')
    elif op=='Numeric::Lerp':
        if count and positions!=[True,True,False]:
            raise ValueError('MODULE_EVAL_LERP_POSITION_CONTRACT_INVALID')
        expected=position if count else None
    elif op in ('Numeric::Min','Numeric::Max'):
        if count not in (0,2):raise ValueError('MODULE_EVAL_MINMAX_POSITION_CONTRACT_INVALID')
        expected=position if count else None
    if expected and output_type!=expected:
        raise ValueError('MODULE_EVAL_NUMERIC_POSITION_OUTPUT_INVALID')
    if not expected and output_type==position:
        raise ValueError('MODULE_EVAL_NUMERIC_POSITION_OUTPUT_INVALID')


def source_system_parameters(motion, emitter):
    """Source SYSTEM defaults only; instance/Blueprint/live overrides stay current obligations."""
    owners = motion.get("emitter_systems", {}).get(emitter, [])
    if not owners:
        return {}  # No source context: linked reads remain unresolved, not invented.
    if len(owners) != 1:
        raise ValueError("MODULE_EVAL_SYSTEM_PARAMETER_OWNER_AMBIGUOUS")
    source = motion.get("system_parameter_sources", {}).get(owners[0])
    if not isinstance(source, dict) or source.get("object") != owners[0]:
        raise ValueError("MODULE_EVAL_SYSTEM_PARAMETER_SOURCE_MISSING")
    rows = source.get("exposed_parameters")
    if not isinstance(rows, list) or source.get("exposed_parameter_count") != len(rows):
        raise ValueError("MODULE_EVAL_SYSTEM_PARAMETER_STORE_UNVERIFIED")
    values, names = {}, set()
    for row in rows:
        name, value = row.get("name"), row.get("value")
        if not isinstance(name, str) or not name.startswith("User.") or name.casefold() in names:
            raise ValueError("MODULE_EVAL_SYSTEM_PARAMETER_NAME_UNVERIFIED")
        names.add(name.casefold())
        if isinstance(value, dict) and value.get("status") == "VERIFIED" and "value" in value:
            literal = value["value"]
            values[name] = tuple(literal) if isinstance(literal, list) else literal
        else:
            values[name] = UnresolvedCallInput(name, "MODULE_EVAL_SYSTEM_PARAMETER_VALUE_UNVERIFIED",
                "SOURCE_SYSTEM_DEFAULT", source_parameter=name)
    return {"InputMap": values}


def _source_input_map(node, parameters):
    source_input = (node.get("source_properties") or {}).get("Input")
    name = source_input.get("name") if isinstance(source_input, dict) else None
    bound = parameters.get(name)
    result = dict(bound) if isinstance(bound, dict) else dict(parameters)
    if (name == "Begin Defaults" and (node.get("source_properties") or {}).get("Usage") ==
            "ENiagaraInputNodeUsage::TranslatorConstant"):
        # UE5.1 GetParameter(TRANSLATOR_PARAM_BEGIN_DEFAULTS) returns
        # ActiveStageIdx (HlslTranslator.cpp4511..4520). ParameterMapGet reads
        # that stage's LastSetChunkIdx (6317..6319), not an old caller snapshot.
        # Preserve current upstream global writes, including normalized age
        # produced earlier in this same stage. Local Module aliases are not
        # injected into their own defaults; missing engine inputs stay missing.
        caller = parameters.get("InputMap", {})
        if isinstance(caller, dict):
            result.update({field: value for field, value in caller.items()
                           if field.startswith(('Engine.','Particles.','DataInstance.',
                               'Transient.','Emitter.','System.','User.'))})
    return result


def _stage_parameter_read(stage, row, parameters, assignment_graphs, stack,
                          compiler_context=None, intrinsics=None):
    """Read the MapGet's actual upstream snapshot, never a later write's map."""
    nodes = [n for n in stage.get("nodes", []) if n.get("export_index") == row.get("source_node")]
    if len(nodes) != 1 or nodes[0].get("class") != "NiagaraNodeParameterMapGet":
        raise ValueError("MODULE_EVAL_CALL_READ_SNAPSHOT_UNVERIFIED")
    node = nodes[0]
    outputs = [pin for pin in node.get("pins", []) if pin.get("pin_id") == row.get("source_pin")
               and pin.get("direction") == "output" and pin.get("name") == row.get("source_parameter")]
    if len(outputs) != 1:
        raise ValueError("MODULE_EVAL_CALL_READ_PIN_UNVERIFIED")
    owner = node.get("object")
    if owner in stack or len(stack) >= 64:
        raise ValueError("MODULE_EVAL_CALL_READ_CYCLE_OR_DEPTH")
    snapshot = bind_callsite_parameters(stage, {"node": owner, "display_name": "__SnapshotRead"},
        parameters, defer_unresolved=True, assignment_graphs=assignment_graphs,
        _assignment_stack=(*stack, owner), compiler_context=compiler_context,
        intrinsics=intrinsics)
    current = snapshot.get("InputMap", snapshot)
    parameter = row.get("source_parameter")
    if parameter not in current:
        reason = "MODULE_EVAL_ENGINE_CONTEXT_MISSING" if isinstance(parameter, str) and parameter.startswith(
            "Engine.") else "MODULE_EVAL_CALL_DYNAMIC_INPUT_UNLOWERED"
        return UnresolvedCallInput(row["target_name"], reason,
                                   "LINKED_PARAMETER_READ", parameter)
    return current[parameter]


def _stage_function_read(stage, row, parameters, function_graphs, stack,
                         compiler_context=None, intrinsics=None):
    """Execute the exact linked producer with its own input-map snapshot.

    This shares the graph evaluator with nested calls; it is not an effect
    executor or a replacement for module ordering in the particle runtime.
    """
    nodes = [n for n in stage.get("nodes", []) if n.get("export_index") == row.get("source_node")]
    if len(nodes) != 1 or nodes[0].get("class") != "NiagaraNodeFunctionCall":
        raise ValueError("MODULE_EVAL_LINKED_FUNCTION_OWNER_UNVERIFIED")
    node = nodes[0]
    calls = [c for c in stage.get("function_calls", []) if c.get("node") == node.get("object")]
    if len(calls) != 1:
        raise ValueError("MODULE_EVAL_LINKED_FUNCTION_CALL_UNVERIFIED")
    call = calls[0]
    identity, version = call.get("function_script"), call.get("selected_script_version")
    if identity != row.get("source_function") or version != row.get("source_function_version"):
        raise ValueError("MODULE_EVAL_LINKED_FUNCTION_IDENTITY_MISMATCH")
    outputs = [p for p in node.get("pins", []) if p.get("pin_id") == row.get("source_pin")
               and p.get("direction") == "output"]
    source_type = outputs[0].get("type", {}) if len(outputs) == 1 else {}
    target_type = row.get("target_type") or {}
    # ParameterPin is editor metadata on the sink, not a different value type.
    if len(outputs) != 1 or source_type.get("object") is None or any(
            source_type.get(key) != target_type.get(key) for key in ("object", "container")):
        raise ValueError("MODULE_EVAL_LINKED_FUNCTION_OUTPUT_UNVERIFIED")
    owner = node.get("object")
    if owner in stack or len(stack) >= 64:
        raise ValueError("MODULE_EVAL_LINKED_FUNCTION_CYCLE_OR_DEPTH")
    binding = (function_graphs or {}).get(str(identity) + "|" + str(version))
    if not isinstance(binding, dict):
        raise ValueError("MODULE_EVAL_FUNCTION_SOURCE_MISSING:" + str(identity))
    graph = binding if binding.get("schema") == \
        "solum.niagara-versioned-graph-ir/v1" else binding.get("graph")
    if not isinstance(graph, dict):
        raise ValueError("MODULE_EVAL_FUNCTION_SOURCE_MISSING:" + str(identity))
    if graph.get("source_identity") != identity:
        raise ValueError("MODULE_EVAL_FUNCTION_IDENTITY_MISMATCH")
    if ((version is not None and graph.get("selected_version") != version) or
            (version is None and graph.get("version_mode") !=
             "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION")):
        raise ValueError("MODULE_EVAL_FUNCTION_VERSION_MISMATCH")
    caller = {k: v for k, v in (parameters or {}).items() if not k.startswith("Module.")}
    if isinstance(caller.get("InputMap"), dict):
        caller["InputMap"] = {k: v for k, v in caller["InputMap"].items() if not k.startswith("Module.")}
    bound = bind_callsite_parameters(stage, call, caller, defer_unresolved=True,
        assignment_graphs=function_graphs, _assignment_stack=(*stack, owner),
        compiler_context=compiler_context, intrinsics=intrinsics, source_graph=graph)
    # Scalar-only calls need explicit positional bindings; these are not
    # silently replaced with pin defaults by the map-binding path.
    direct_inputs = [p for p in node.get("pins", []) if p.get("direction") == "input"
                     and p.get("name") != "Add" and (p.get("type") or {}).get("object") !=
                     "/Script/Niagara.NiagaraParameterMap"]
    for pin in direct_inputs:
        incoming = [e for e in stage.get("edges", []) if e.get("target_node") == node["export_index"]
                    and e.get("target_pin") == pin.get("pin_id")]
        if len(incoming) > 1:
            raise ValueError("MODULE_EVAL_MULTIPLE_PIN_SOURCES")
        if not incoming:
            try:
                bound[pin["name"]] = _literal(pin)
            except ValueError as error:
                if str(error) != 'MODULE_EVAL_INPUT_VALUE_MISSING:' + pin['name']:
                    raise
                # A source map override can make a formal DI/default dead.
                # Retain the missing input as a barrier; only an actual read
                # after source branch/map selection is allowed to reject it.
                bound[pin['name']] = UnresolvedCallInput(pin['name'],
                    'MODULE_EVAL_INPUT_VALUE_MISSING', 'UNLINKED_FORMAL_DEFAULT')
            continue
        edge = incoming[0]
        producers = [n for n in stage.get("nodes", []) if n.get("export_index") == edge["source_node"]]
        if len(producers) != 1:
            raise ValueError("MODULE_EVAL_LINKED_FUNCTION_DIRECT_INPUT_OWNER_UNVERIFIED")
        producer = producers[0]
        pins = [p for p in producer.get("pins", []) if p.get("pin_id") == edge["source_pin"]
                and p.get("direction") == "output"]
        if len(pins) != 1:
            raise ValueError("MODULE_EVAL_LINKED_FUNCTION_DIRECT_INPUT_PIN_UNVERIFIED")
        value_row = {"target_name": pin["name"], "target_type": pin.get("type"),
                     "source_node": edge["source_node"], "source_pin": edge["source_pin"]}
        if producer.get("class") == "NiagaraNodeParameterMapGet":
            if any(pins[0].get("type", {}).get(k) != pin.get("type", {}).get(k) for k in ("object", "container")):
                raise ValueError("MODULE_EVAL_LINKED_FUNCTION_DIRECT_INPUT_TYPE_MISMATCH")
            value_row["source_parameter"] = pins[0]["name"]
            value = _stage_parameter_read(stage, value_row, caller, function_graphs,
                                          (*stack, owner), compiler_context, intrinsics)
        elif producer.get("class") == "NiagaraNodeFunctionCall":
            producers_calls = [c for c in stage.get("function_calls", []) if c.get("node") == producer.get("object")]
            if len(producers_calls) != 1:
                raise ValueError("MODULE_EVAL_LINKED_FUNCTION_CALL_UNVERIFIED")
            value_row.update(source_function=producers_calls[0].get("function_script"),
                             source_function_version=producers_calls[0].get("selected_script_version"))
            value = _stage_function_read(stage, value_row, caller, function_graphs,
                                         (*stack, owner), compiler_context, intrinsics)
        else:
            raise ValueError("MODULE_EVAL_LINKED_FUNCTION_DIRECT_INPUT_UNLOWERED:" + str(producer.get("class")))
        bound[pin["name"]] = _resolved_input(value)
    switches = resolve_callsite_static_switches(graph, call, graph.get("source_enum_root"))
    context = {**(compiler_context or {}), "usage": stage.get("usage")}
    switches.update(resolve_compiler_static_switches(graph, **context))
    result = evaluate_graph(graph, bound, switches=switches, intrinsics=intrinsics,
                            function_graphs=function_graphs, compiler_context=context)
    name = outputs[0].get("name")
    if name not in result:
        raise ValueError("MODULE_EVAL_FUNCTION_OUTPUT_MISSING:" + str(name))
    receipts = (intrinsics or {}).get('Solum.SourceGraphReceipts')
    if receipts is not None:
        if not isinstance(receipts,list) or len(receipts)>=64:
            raise ValueError('MODULE_EVAL_SOURCE_GRAPH_RECEIPT_BUDGET')
        receipts.append({'source_call':owner,'source_module_identity':identity,
                         'selected_version':graph.get('selected_version'),
                         'source_sha256':graph.get('source_sha256')})
    return result[name]


def _callsite_assignments(stage, call, parameters=None, *, assignment_graphs=None,
                          _assignment_stack=(), compiler_context=None, intrinsics=None):
    """Nearest upstream MapSet wins; unrelated serialized writes never bind a call."""
    nodes = stage.get("nodes") or []
    if not nodes:  # Explicit host fixtures without a stage graph, not an admission path.
        return stage.get("typed_assignments", [])
    owners = [node for node in nodes if node.get("object") == call.get("node")]
    if len(owners) != 1:
        raise ValueError("MODULE_EVAL_CALL_NODE_OWNER_UNVERIFIED")
    by_id = {node["export_index"]: node for node in nodes}
    if len(by_id) != len(nodes):
        raise ValueError("MODULE_EVAL_CALL_STAGE_NODE_AMBIGUOUS")
    incoming = {}
    for edge in stage.get("edges", []):
        key = (edge["target_node"], edge["target_pin"])
        if key in incoming:
            raise ValueError("MODULE_EVAL_MULTIPLE_PIN_SOURCES")
        incoming[key] = edge["source_node"]
    assignments = {}
    for row in stage.get("typed_assignments", []):
        assignments.setdefault(row.get("target_node"), []).append(row)
    current, visited, fields = owners[0], set(), {}
    while True:
        ident = current["export_index"]
        if ident in visited:
            raise ValueError("MODULE_EVAL_CALL_MAP_CYCLE")
        visited.add(ident)
        kind = current.get("class")
        if kind == "NiagaraNodeInput":
            break
        if kind == "NiagaraNodeAssignment" and ident != owners[0]["export_index"]:
            payload = current.get("source_properties") or {}
            if not all(name in payload for name in ("AssignmentTargets", "AssignmentDefaultValues")):
                raise ValueError("MODULE_EVAL_CALL_ASSIGNMENT_PAYLOAD_UNAVAILABLE:" +
                                 str(current.get("object")))
            calls = [c for c in stage.get("function_calls", []) if c.get("node") == current.get("object")]
            if len(calls) != 1:
                raise ValueError("MODULE_EVAL_ASSIGNMENT_CALL_OWNER_UNVERIFIED")
            writes = evaluate_assignment_call(stage, calls[0], parameters,
                assignment_graphs=assignment_graphs, _assignment_stack=_assignment_stack,
                compiler_context=compiler_context, intrinsics=intrinsics)
            for name, value in writes.items():
                fields.setdefault(name, {"target_name": name, "source_kind": "SOURCE_GRAPH_VALUE",
                                         "value": value})
        if kind not in ("NiagaraNodeFunctionCall", "NiagaraNodeAssignment",
                        "NiagaraNodeParameterMapSet", "NiagaraNodeReroute") and not (
                            kind == "NiagaraNodeParameterMapGet" and ident == owners[0]["export_index"]):
            raise ValueError("MODULE_EVAL_CALL_MAP_PATH_UNLOWERED:" + str(kind))
        if kind == "NiagaraNodeParameterMapSet" and ident != owners[0]["export_index"]:
            local_fields = set()
            for row in assignments.get(ident, []):
                name = row.get("target_name")
                if name in local_fields:
                    raise ValueError("MODULE_EVAL_CALL_MAP_WRITE_AMBIGUOUS:" + str(name))
                local_fields.add(name)
                if name in fields:
                    continue  # An overwritten input must not demand its dead producer.
                if row.get("source_kind") == "LINKED_PARAMETER_READ" and row.get("source_node") is not None:
                    row = {**row, "source_kind": "SOURCE_GRAPH_VALUE", "value": _stage_parameter_read(
                        stage, row, parameters, assignment_graphs, _assignment_stack,
                        compiler_context, intrinsics)}
                elif row.get("source_kind") in ("LINKED_FUNCTION_UNEXECUTED", "LINKED_CURVE_FUNCTION"):
                    try:
                        value = _stage_function_read(stage, row, parameters, assignment_graphs, _assignment_stack,
                                                     compiler_context, intrinsics)
                    except ValueError as exc:
                        value = UnresolvedCallInput(name, str(exc).split(":", 1)[0],
                            row["source_kind"], source_function=row.get("source_function"),
                            source_function_version=row.get("source_function_version"))
                    row = {**row, "source_kind": "SOURCE_GRAPH_VALUE", "value": value}
                elif row.get("source_kind") == "LINKED_PARAMETER_READ" and row.get("source_parameter") in fields:
                    # This read happened before a newer write. The current map
                    # is not that earlier snapshot; never bind the newer value.
                    row = {**row, "source_kind": "LINKED_PARAMETER_MAP_SNAPSHOT_UNLOWERED"}
                fields.setdefault(name, row)
        maps = [pin for pin in current.get("pins", []) if pin.get("direction") == "input"
                and (pin.get("type") or {}).get("object") == "/Script/Niagara.NiagaraParameterMap"]
        if not maps and ident == owners[0]["export_index"] and kind == "NiagaraNodeFunctionCall":
            break  # Pure typed-value function: its direct inputs own the context.
        if len(maps) != 1:
            raise ValueError("MODULE_EVAL_CALL_MAP_INPUT_UNVERIFIED")
        parent = incoming.get((ident, maps[0].get("pin_id")))
        if parent not in by_id:
            raise ValueError("MODULE_EVAL_CALL_MAP_SOURCE_UNVERIFIED")
        current = by_id[parent]
    return list(fields.values())


def bind_callsite_parameters(stage, call, parameters=None, *, defer_unresolved=False,
                             assignment_graphs=None, _assignment_stack=(), compiler_context=None,
                             intrinsics=None, source_graph=None):
    """Bind an exact module instance, never another similarly named call.

    Handles constants, verified parameter reads and source Assignment writes.
    This is call-input analysis, NOT execution of intervening ordinary modules.
    By default unresolved inputs reject
    immediately, preserving existing admission checks. Host graph analysis may
    defer that barrier until a selected branch actually reads the input. A linked
    input still overrides a rapid value and never becomes a source default.
    The selected source graph owns all other defaults. Deferred bindings are not
    executable runtime data and must not be serialized into a recipe.
    """
    name = call.get("display_name")
    if not isinstance(name, str) or not name or "." in name:
        raise ValueError("MODULE_EVAL_CALL_INSTANCE_INVALID")
    result = dict(parameters or {})
    marker = "." + name + "."
    bound = {}
    binding_defaults = set()
    if source_graph is not None:
        for node in source_graph.get('nodes', []):
            if node.get('kind') != 'NiagaraNodeParameterMapGet':
                continue
            for pin in node.get('pins', []):
                if pin.get('direction') == 'output':
                    # Pinned HlslTranslator.cpp6249-6260 excludes default
                    # Binding inputs from rapid iteration. Serialized leftovers
                    # are not an authored parameter-map write.
                    metadata = [r for r in source_graph.get('script_variable_defaults', [])
                        if (_decoded_values({'properties':r.get('properties',[])})
                            .get('Variable') or {}).get('name') == pin.get('name')]
                    if metadata and _decoded_values({'properties':metadata[0].get('properties',[])}) \
                            .get('DefaultMode') == 'ENiagaraDefaultMode::Binding':
                        if _source_default_binding(source_graph, pin) is not None:
                            binding_defaults.add(pin['name'])
    source_map = result.get("InputMap", result)
    if not isinstance(source_map, dict):
        raise ValueError("MODULE_EVAL_CALL_INPUT_MAP_INVALID")
    source_map = dict(source_map)
    rows = _callsite_assignments(stage, call, parameters,
        assignment_graphs=assignment_graphs, _assignment_stack=_assignment_stack,
        compiler_context=compiler_context, intrinsics=intrinsics)
    # Carry regular writes as well as module aliases. A later linked read must
    # observe an earlier Assignment, not the old caller value or a pin default.
    for row in reversed(rows):
        target = row.get("target_name", "")
        if not isinstance(target, str) or target.startswith(name + "."):
            continue
        kind = row.get("source_kind")
        if kind == "SOURCE_GRAPH_VALUE":
            source_map[target] = row["value"]
        elif kind in ("LITERAL_OVERRIDE", "AUTOGENERATED_DEFAULT", "NO_VALUE"):
            try:
                source_map[target] = _literal({"name": target, "literal": row.get("literal"),
                    "type": row.get("target_type", {}), "value_source": kind})
            except ValueError as exc:
                # Unrelated unsupported writes are not zeros and must not hide
                # other independently inspectable call inputs.
                source_map[target] = UnresolvedCallInput(target, str(exc).split(":", 1)[0], kind)
        elif kind == "LINKED_PARAMETER_READ" and row.get("source_parameter") in source_map:
            source_map[target] = source_map[row["source_parameter"]]
        else:
            source_map[target] = UnresolvedCallInput(target, "MODULE_EVAL_CALL_DYNAMIC_INPUT_UNLOWERED",
                kind, row.get("source_parameter"), row.get("source_function"),
                row.get("source_function_version"))
    for row in stage.get("rapid_iteration_parameters", []):
        raw = row.get("name", "")
        if marker not in raw:
            continue
        target = "Module." + raw.split(marker, 1)[1]
        if target in binding_defaults:
            continue
        if target in bound:
            raise ValueError("MODULE_EVAL_RAPID_INSTANCE_AMBIGUOUS:" + target)
        value = row.get("value")
        if isinstance(value, list):
            value = tuple(value)
        bound[target] = value
    for row in rows:
        target = row.get("target_name", "")
        if not isinstance(target, str) or not target.startswith(name + "."):
            continue
        if row.get("source_kind") == "SOURCE_GRAPH_VALUE":
            bound["Module." + target[len(name) + 1:]] = row["value"] if defer_unresolved else _resolved_input(row["value"])
            continue
        if row.get('source_kind') == 'CURVE_DATA_INTERFACE':
            receiver = source_map.get(target)
            classes = NIAGARA_NATIVE_CURVE_CHANNELS
            if not isinstance(receiver, dict) or receiver.get('schema') != 'solum.native-curve-current-receiver/v1' \
                    or receiver.get('channels') != classes.get((row.get('target_type') or {}).get('object')):
                reason = 'MODULE_EVAL_CURRENT_CURVE_RECEIVER_MISSING'
                if not defer_unresolved:
                    raise ValueError(reason + ':' + target)
                bound['Module.' + target[len(name) + 1:]] = UnresolvedCallInput(target, reason, row['source_kind'])
            else:
                bound['Module.' + target[len(name) + 1:]] = receiver
            continue
        if row.get("source_kind") == "LINKED_PARAMETER_READ":
            parameter = row.get("source_parameter")
            if not isinstance(parameter, str) or not parameter:
                raise ValueError("MODULE_EVAL_CALL_PARAMETER_IDENTITY_INVALID:" + target)
            if parameter in source_map:
                value = source_map[parameter]
                bound["Module." + target[len(name) + 1:]] = value if defer_unresolved else _resolved_input(value)
                continue
        if row.get("source_kind") not in ("LITERAL_OVERRIDE", "AUTOGENERATED_DEFAULT", "NO_VALUE"):
            reason = "MODULE_EVAL_CALL_DYNAMIC_INPUT_UNLOWERED"
            if not defer_unresolved:
                raise ValueError(reason + ":" + target)
            module_target = "Module." + target[len(name) + 1:]
            bound[module_target] = UnresolvedCallInput(target, reason, row.get("source_kind"),
                row.get("source_parameter"), row.get("source_function"),
                row.get("source_function_version"))
            continue
        value = _literal({"name": target, "literal": row.get("literal"),
                          "type": row.get("target_type", {}),
                          "value_source": row.get("source_kind")})
        module_target = "Module." + target[len(name) + 1:]
        if module_target in bound and bound[module_target] != value:
            raise ValueError("MODULE_EVAL_CALL_CONSTANT_PRECEDENCE_UNVERIFIED:" + target)
        bound[module_target] = value
    result.update(bound)
    if "InputMap" in result or any(not row.get("target_name", "").startswith(name + ".") for row in rows):
        result["InputMap"] = {**source_map, **bound}
    return result


def evaluate_assignment_call(stage, call, parameters=None, *, assignment_graphs=None,
                             _assignment_stack=(), compiler_context=None, intrinsics=None):
    """Execute a serialized generated UE Assignment body in the SAME host evaluator.

    No reconstruction from its title/default strings: the exact local graph owns
    typed writes and linked Engine defaults. This proves this operator only;
    scheduling and other upstream modules remain outside call-binding analysis.
    """
    owner = call.get("node")
    if owner in _assignment_stack or len(_assignment_stack) >= 64:
        raise ValueError("MODULE_EVAL_ASSIGNMENT_CYCLE_OR_DEPTH")
    nodes = [n for n in stage.get("nodes", []) if n.get("object") == owner]
    if len(nodes) != 1 or nodes[0].get("class") != "NiagaraNodeAssignment":
        raise ValueError("MODULE_EVAL_ASSIGNMENT_CALL_OWNER_UNVERIFIED")
    payload = nodes[0].get("source_properties") or {}
    targets, defaults = payload.get("AssignmentTargets"), payload.get("AssignmentDefaultValues")
    if (not isinstance(targets, dict) or not isinstance(defaults, dict)
            or targets.get("count") != len(targets.get("items", []))
            or defaults.get("count") != len(defaults.get("items", []))
            or targets.get("count") != defaults.get("count")):
        raise ValueError("MODULE_EVAL_ASSIGNMENT_PAYLOAD_UNVERIFIED")
    names = [item.get("name") for item in targets["items"] if item.get("name") != "None"]
    if not names or any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
        raise ValueError("MODULE_EVAL_ASSIGNMENT_TARGETS_UNVERIFIED")
    identity = call.get("function_script")
    source_ref = payload.get("FunctionScript")
    if not isinstance(source_ref, dict) or source_ref.get("object") != identity:
        raise ValueError("MODULE_EVAL_ASSIGNMENT_FUNCTION_IDENTITY_MISMATCH")
    graph = (assignment_graphs or {}).get(identity + "|" + str(call.get("selected_script_version")))
    if graph is None:
        raise ValueError("MODULE_EVAL_CALL_ASSIGNMENT_WRITES_UNLOWERED:" + str(owner))
    if graph.get("source_identity") != identity:
        raise ValueError("MODULE_EVAL_ASSIGNMENT_GRAPH_IDENTITY_MISMATCH")
    version = call.get("selected_script_version")
    if ((version is not None and version != graph.get("selected_version")) or
            (version is None and graph.get("version_mode") !=
             "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION")):
        raise ValueError("MODULE_EVAL_ASSIGNMENT_GRAPH_VERSION_MISMATCH")
    write_pins = [p for n in graph.get("nodes", []) if n["kind"] == "NiagaraNodeParameterMapSet"
                  for p in n["pins"] if p["direction"] == "input" and p["name"] not in ("Source", "Add", "None")]
    writes = [pin["name"] for pin in write_pins]
    if sorted(writes) != sorted(names):
        raise ValueError("MODULE_EVAL_ASSIGNMENT_GRAPH_TARGETS_MISMATCH")
    # A Module alias from the *outer* function cannot become an override of this
    # call. Only this exact instance's rapid/MapSet inputs may override its body.
    caller = {k: v for k, v in (parameters or {}).items() if not k.startswith("Module.")}
    if isinstance(caller.get("InputMap"), dict):
        caller["InputMap"] = {k: v for k, v in caller["InputMap"].items() if not k.startswith("Module.")}
    bound = bind_callsite_parameters(stage, call, caller, assignment_graphs=assignment_graphs,
                                     _assignment_stack=(*_assignment_stack, owner),
                                     compiler_context=compiler_context, intrinsics=intrinsics)
    result = evaluate_graph(graph, bound, intrinsics=intrinsics,
                            function_graphs=assignment_graphs, compiler_context=compiler_context)
    if any(name not in result for name in names):
        raise ValueError("MODULE_EVAL_ASSIGNMENT_OUTPUT_MISSING")
    for pin in write_pins:
        typ, value = pin.get("type", {}).get("object"), result[pin["name"]]
        if typ == "/Script/Niagara.NiagaraBool":
            valid = type(value) is bool
        else:
            widths = {"/Script/Niagara.NiagaraFloat": 1, "/Script/Niagara.NiagaraInt32": 1,
                "/Script/CoreUObject.Vector2D": 2, "/Script/CoreUObject.Vector": 3,
                "/Script/CoreUObject.Vector2f": 2, "/Script/CoreUObject.Vector3f": 3,
                "/Script/Niagara.NiagaraPosition": 3, "/Script/CoreUObject.Vector4": 4,
                "/Script/CoreUObject.Vector4f": 4, "/Script/CoreUObject.Quat4f": 4,
                "/Script/CoreUObject.Quat": 4, "/Script/CoreUObject.LinearColor": 4}
            if typ not in widths:
                raise ValueError("MODULE_EVAL_ASSIGNMENT_VALUE_TYPE_UNLOWERED:" + str(typ))
            numeric = _number(value)
            valid = len(numeric) == widths[typ] and (typ != "/Script/Niagara.NiagaraInt32" or
                numeric[0].is_integer() and -(2 ** 31) <= numeric[0] < 2 ** 31)
        if not valid:
            raise ValueError("MODULE_EVAL_ASSIGNMENT_VALUE_TYPE_MISMATCH:" + pin["name"])
    return {name: result[name] for name in names}


def module_constant_input(graph, parameters, name):
    """Read a caller constant, or its exact GUID-bound source default."""
    if name in parameters:
        return _resolved_input(parameters[name])
    defaults = []
    for node in graph.get("nodes", []):
        if node.get("kind") != "NiagaraNodeParameterMapGet":
            continue
        for pin in node.get("pins", []):
            if pin.get("direction") != "output" or pin.get("name") != name:
                continue
            default_id = node.get("default_pin_bindings", {}).get(pin["id"])
            default = next((p for p in node["pins"] if p["id"] == default_id), None)
            if default is None or any(e["target_node"] == node["id"]
                                      and e["target_pin"] == default_id
                                      for e in graph.get("edges", [])):
                raise ValueError("MODULE_EVAL_CONSTANT_INPUT_UNRESOLVED:" + name)
            defaults.append(_literal(default))
    if not defaults or any(value != defaults[0] for value in defaults[1:]):
        raise ValueError("MODULE_EVAL_CONSTANT_INPUT_UNRESOLVED:" + name)
    return defaults[0]


def _compiler_constant(node):
    values = [row.get("value") for row in node.get("source_properties", {}).get(
        "SwitchTypeData", {}).get("properties", []) if row.get("name") == "SwitchConstant"
        and row.get("value") not in (None, "None")]
    if not values:
        return None
    if len(values) != 1 or not isinstance(values[0], str) or not values[0]:
        raise ValueError("MODULE_EVAL_COMPILER_SWITCH_SOURCE_UNVERIFIED")
    return values[0]


def _pin_set_switch(node):
    # UE5.1 IsSetByPin: bExposeAsPin && !IsSetByCompiler && !IsDebugSwitch.
    data=_decoded_values(node.get('source_properties',{}).get('SwitchTypeData',{}))
    # Debug switches carry Function.DebugState in SwitchConstant, so the
    # compiler-constant exclusion also excludes IsDebugSwitch here.
    return data.get('bExposeAsPin') is True and _compiler_constant(node) is None


def resolve_callsite_static_switches(graph, call, enum_root):
    """Map serialized Niagara call literals through pinned enum assets.

    Graph input pin order is NOT enum ordinal order. This is a host diagnostic
    resolver; it does not certify an unselected module version or execute VFX.
    """
    # Both identities are UE FName-backed object references. Preserve strict
    # object/path spelling apart from case;never infer a different package or
    # substitute a version. NameTypes.h515/1368 defines IgnoreCase equality.
    caller_identity=call.get('function_script');graph_identity=graph.get('source_identity')
    if (not isinstance(caller_identity,str)or not isinstance(graph_identity,str)or
            caller_identity.casefold()!=graph_identity.casefold()):
        raise ValueError("MODULE_EVAL_CALL_GRAPH_IDENTITY_MISMATCH")
    selected = call.get("selected_script_version")
    if selected is not None and selected != graph.get("selected_version"):
        raise ValueError("MODULE_EVAL_CALL_GRAPH_VERSION_MISMATCH")
    pins = {}
    for pin in call.get("input_pins", []):
        if pin.get("literal") is None:
            continue
        name = pin.get("name")
        if name in pins and pins[name] != pin["literal"]:
            raise ValueError("MODULE_EVAL_SWITCH_CALLSITE_CONFLICT:" + str(name))
        pins[name] = pin["literal"]
    enum_cache = {}
    switches = {}
    for node in graph.get("nodes", []):
        if node.get("kind") != "NiagaraNodeStaticSwitch":
            continue
        if _compiler_constant(node) is not None:
            # UE IsSetByCompiler tests SwitchConstant, even if a serialized
            # InputParameterName also exists (e.g. Determi). Never use a caller
            # literal to override Emitter.Determinism/LocalSpace/Script context.
            continue
        if _pin_set_switch(node):
            # Local SelectorGuid drives this switch, not a similarly named
            # caller pin. Resolve only if its output is actually requested.
            continue
        name = node.get("switch_parameter")
        if name is None:
            # Script.Context/Usage are compiler constants, not call pins.
            # resolve_compiler_static_switches validates those separately.
            continue
        raw = pins.get(name)
        if not isinstance(name, str) or not isinstance(raw, str):
            raise ValueError("MODULE_EVAL_SWITCH_CALLSITE_MISSING:" + str(name))
        if raw in ("true", "false"):
            value = raw == "true"
        else:
            switch_type = node.get("source_properties", {}).get("SwitchTypeData", {})
            references = [row.get("value", {}).get("object")
                          for row in switch_type.get("properties", [])
                          if row.get("name") == "Enum"
                          and isinstance(row.get("value"), dict)]
            if references == ["/Script/Niagara.ENiagaraCoordinateSpace"]:
                if raw not in ("Simulation", "World", "Local"):
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_VALUE_UNKNOWN:" + name)
                switches[name] = raw
                continue
            if len(references) != 1 or not isinstance(references[0], str) \
                    or not references[0].startswith("/Niagara/Enums/"):
                raise ValueError("MODULE_EVAL_SWITCH_ENUM_SOURCE_UNVERIFIED:" + name)
            relative = references[0].split(".", 1)[0][len("/Niagara/Enums/"):]
            if not relative or ".." in Path(relative).parts:
                raise ValueError("MODULE_EVAL_SWITCH_ENUM_PATH_INVALID:" + name)
            if relative not in enum_cache:
                from .contracts import export_niagara_enum_contract
                if enum_root is None:
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_ROOT_MISSING:" + relative)
                path = Path(enum_root) / (relative + ".uasset")
                if not path.is_file():
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_ASSET_MISSING:" + relative)
                contract = export_niagara_enum_contract(path)
                if contract.get("status") != "RAW_VERIFIED" or len(contract.get("exports", [])) != 1:
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_DECODE_UNVERIFIED:" + relative)
                maps = [row.get("value", {}).get("entries")
                        for row in contract["exports"][0].get("properties", [])
                        if row.get("name") == "DisplayNameMap"]
                if len(maps) != 1 or not isinstance(maps[0], list):
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_MAP_MISSING:" + relative)
                enum_cache[relative] = {row["key"]: row["value"]["source"]
                                        for row in maps[0]}
                if len(enum_cache[relative]) != len(maps[0]):
                    raise ValueError("MODULE_EVAL_SWITCH_ENUM_DUPLICATE:" + relative)
            value = enum_cache[relative].get(raw)
            if value is None and raw in enum_cache[relative].values():
                value = raw
            if not isinstance(value, str):
                raise ValueError("MODULE_EVAL_SWITCH_ENUM_VALUE_UNKNOWN:" + name)
        suffix = " if " + ("true" if value is True else
                           "false" if value is False else value)
        outputs = [pin["name"] for pin in node.get("pins", [])
                   if pin.get("direction") == "output" and pin.get("name") != "Add"]
        inputs = {pin["name"] for pin in node.get("pins", [])
                  if pin.get("direction") == "input"}
        if not outputs or any(output + suffix not in inputs for output in outputs):
            raise ValueError("MODULE_EVAL_SWITCH_BRANCH_UNSUPPORTED:" + name)
        if name in switches and switches[name] != value:
            raise ValueError("MODULE_EVAL_SWITCH_CALLSITE_CONFLICT:" + name)
        switches[name] = value
    return switches


def resolve_compiler_static_switches(graph, usage, sim_target=None, *, local_space=None,
                                    determinism=None):
    """Resolve UE5.0 Script.Context/Usage from the actual calling stage.

    This follows FNiagaraUtilities::ConvertScriptUsageToStaticSwitch{Context,
    Usage}; unknown script usages remain unresolved, never a guessed default.
    """
    known = {"SystemSpawnScript", "SystemUpdateScript", "EmitterSpawnScript",
             "EmitterUpdateScript", "ParticleSpawnScript",
             "ParticleSpawnScriptInterpolated", "ParticleUpdateScript",
             "ParticleEventScript", "ParticleSimulationStageScript"}
    prefix = "ENiagaraScriptUsage::"
    if not isinstance(usage, str) or not usage.startswith(prefix) \
            or usage[len(prefix):] not in known:
        raise ValueError("MODULE_EVAL_COMPILER_SCRIPT_USAGE_UNVERIFIED")
    kind = usage[len(prefix):]
    if kind == "ParticleEventScript":
        usage_value = "Event"
    elif kind == "ParticleSimulationStageScript":
        usage_value = "Simulation Stage"
    elif kind.endswith("SpawnScript") or kind == "ParticleSpawnScriptInterpolated":
        usage_value = "Spawn"
    else:
        usage_value = "Update"
    context_value = ("System" if kind.startswith("System") else
                     "Emitter" if kind.startswith("Emitter") else "Particle")
    expected_types = {"Script.Usage": "/Script/Niagara.ENiagaraCompileUsageStaticSwitch",
                      "Script.Context": "/Script/Niagara.ENiagaraScriptContextStaticSwitch",
                      "Emitter.SimulationTarget": "/Script/Niagara.ENiagaraSimTarget"}
    result = {}
    for node in graph.get("nodes", []):
        if node.get('kind')=='NiagaraNodeSimTargetSelector':
            result[node['id']]=source_sim_target_suffix(dict(usage=usage,sim_target=sim_target))[4:]
            continue
        if node.get("kind") == "NiagaraNodeUsageSelector":
            # UNiagaraNodeUsageSelector::Compile uses ConvertUsageToGroup,
            # not the declaration order of serialized branch pins.
            outputs = [pin["name"] for pin in node.get("pins", [])
                       if pin.get("direction") == "output" and pin.get("name") != "Add"]
            inputs = {pin["name"] for pin in node.get("pins", [])
                      if pin.get("direction") == "input"}
            if not outputs or any(output + " if " + context_value not in inputs
                                  for output in outputs):
                raise ValueError("MODULE_EVAL_USAGE_SELECTOR_BRANCH_UNSUPPORTED")
            result[node["id"]] = context_value
            continue
        if node.get("kind") != "NiagaraNodeStaticSwitch":
            continue
        constant = _compiler_constant(node)
        if _pin_set_switch(node):
            continue
        if constant is None and node.get("switch_parameter") is not None:
            continue
        properties = node.get("source_properties", {}).get("SwitchTypeData", {}).get(
            "properties", [])
        constants = [row.get("value") for row in properties
                     if row.get("name") == "SwitchConstant"]
        enums = [row.get("value", {}).get("object") for row in properties
                 if row.get("name") == "Enum" and isinstance(row.get("value"), dict)]
        if constant in ("Emitter.LocalSpace", "Emitter.Determinism"):
            value = local_space if constant == "Emitter.LocalSpace" else determinism
            if enums or type(value) is not bool:
                raise ValueError("MODULE_EVAL_COMPILER_" +
                    ("LOCAL_SPACE" if constant == "Emitter.LocalSpace" else "DETERMINISM") +
                    "_UNVERIFIED")
            outputs = [pin["name"] for pin in node.get("pins", [])
                       if pin.get("direction") == "output" and pin.get("name") != "Add"]
            inputs = {pin["name"] for pin in node.get("pins", [])
                      if pin.get("direction") == "input"}
            suffix = " if true" if value else " if false"
            if not outputs or any(output + suffix not in inputs for output in outputs):
                raise ValueError("MODULE_EVAL_COMPILER_SWITCH_BRANCH_UNSUPPORTED")
            result[node["id"]] = value
            continue
        if len(constants) != 1 or len(enums) != 1 or \
                enums[0] != expected_types.get(constants[0]):
            raise ValueError("MODULE_EVAL_COMPILER_SWITCH_SOURCE_UNVERIFIED")
        if constants[0] == "Emitter.SimulationTarget":
            # Exact reflected enum labels in pinned NiagaraCommon.h. An unknown target
            # must not accidentally execute CPU-specific simulation in a GPU graph.
            targets = {"ENiagaraSimTarget::CPUSim": "CPUSim",
                       "ENiagaraSimTarget::GPUComputeSim": "GPUCompute Sim"}
            if sim_target not in targets:
                raise ValueError("MODULE_EVAL_COMPILER_SIM_TARGET_UNVERIFIED")
            value = targets[sim_target]
        else:
            value = usage_value if constants[0] == "Script.Usage" else context_value
        outputs = [pin["name"] for pin in node.get("pins", [])
                   if pin.get("direction") == "output" and pin.get("name") != "Add"]
        inputs = {pin["name"] for pin in node.get("pins", [])
                  if pin.get("direction") == "input"}
        if not outputs or any(output + " if " + value not in inputs for output in outputs):
            raise ValueError("MODULE_EVAL_COMPILER_SWITCH_BRANCH_UNSUPPORTED")
        result[node["id"]] = value
    return result


def _source_static_int_arithmetic(node,args):
    """UE5.1 cold StaticVariableResolveFunction,not dynamic HLSL math.

    Return None only when this node does not declare this static callback.
    C++ signed overflow/INT_MIN/-1 is not portable source behavior:reject it,
    never fabricate a Python unlimited integer or a target-dependent result.
    """
    op=node.get('op');binary=('Numeric::Add','Numeric::Subtract','Numeric::Mul','Numeric::Div')
    unary=('Numeric::OneMinus','Numeric::Negate')
    if op not in binary+unary:return None
    pins=[p for p in node.get('pins',[])if p.get('type',{}).get('subcategory')!='DynamicAddPin'
          and p.get('name')!='Add']
    if not pins or not all(p.get('type',{}).get('category')=='StaticType'for p in pins):return None
    if any(p.get('type',{}).get('object')!='/Script/Niagara.NiagaraInt32'for p in pins):
        raise ValueError('MODULE_EVAL_STATIC_INTEGER_PIN_TYPE_REQUIRED')
    if op in unary:
        if list(args)!=['A']:raise ValueError('MODULE_EVAL_STATIC_INTEGER_UNARY_ARITY')
    elif (list(args)[:2]!=['A','B']or len(args)<2 or(op=='Numeric::Div'and len(args)!=2)):
        raise ValueError('MODULE_EVAL_STATIC_INTEGER_BINARY_ARITY')
    values=list(args.values())
    if any(type(v)is not int or not -(1<<31)<=v<(1<<31)for v in values):
        raise ValueError('MODULE_EVAL_STATIC_INTEGER_VALUES_REQUIRED')
    def checked(value):
        if not -(1<<31)<=value<(1<<31):raise ValueError('MODULE_EVAL_STATIC_INTEGER_OVERFLOW_UNDEFINED')
        return value
    if op=='Numeric::OneMinus':return checked(1-values[0])
    if op=='Numeric::Negate':return checked(-values[0])
    result=values[0]
    for value in values[1:]:
        if op=='Numeric::Add':result=checked(result+value)
        elif op=='Numeric::Subtract':result=checked(result-value)
        elif op=='Numeric::Mul':result=checked(result*value)
        elif value==0:result=0 # Exact source staticcallback,not GPU divide.
        else:
            quotient=abs(result)//abs(value)
            result=checked(-quotient if(result<0)!=(value<0)else quotient)
    return result


def resolve_source_map_binding(nodes, sources, node_id, pin_id, name, switches):
    """Cold source routing only:nearest write on the ACTUAL map snapshot.

    Returns (input|write,node,pin),never a value/default or evaluation of sibling
    writes. Shared by constant-selector folding and the native SSA bridge.
    A function/unknown carrier is a boundary,not transparent passthrough.
    """
    visited=set()
    while True:
        key=(node_id,pin_id)
        if key in visited or len(visited)>=512:raise ValueError('MODULE_EVAL_MAP_BINDING_CYCLE_OR_BUDGET')
        visited.add(key);node=nodes[node_id]
        output=next((p for p in node['pins']if p['id']==pin_id and p['direction']=='output'),None)
        if output is None or output.get('type',{}).get('object')!='/Script/Niagara.NiagaraParameterMap':
            raise ValueError('MODULE_EVAL_MAP_BINDING_SOURCE_PIN')
        kind=node['kind']
        if kind=='NiagaraNodeInput':return 'input',node,output
        inputs=[p for p in node['pins']if p['direction']=='input'and p.get('type',{}).get('subcategory')!='DynamicAddPin']
        disabled=_disabled_map_input(node)
        if disabled is not None:carriers=[disabled]
        elif kind=='NiagaraNodeParameterMapSet':
            writes=[p for p in inputs if p['name'].casefold()==name.casefold()
                    and p.get('type',{}).get('object')!='/Script/Niagara.NiagaraParameterMap']
            if len(writes)>1:raise ValueError('MODULE_EVAL_MAP_FIELD_AMBIGUOUS:'+name)
            if writes:return 'write',node,writes[0]
            carriers=[p for p in inputs if p['name']=='Source']
        elif kind in('NiagaraNodeStaticSwitch','NiagaraNodeUsageSelector','NiagaraNodeSimTargetSelector'):
            branch=output['name']+_switch_suffix(node,switches)
            carriers=[p for p in inputs if p['name']==branch]
        elif kind=='NiagaraNodeReroute':carriers=inputs
        else:raise ValueError('MODULE_EVAL_MAP_PRODUCER_UNSUPPORTED:'+kind)
        if len(carriers)!=1:raise ValueError('MODULE_EVAL_MAP_CARRIER_AMBIGUOUS')
        target=(node_id,carriers[0]['id'])
        if target not in sources:raise ValueError('MODULE_EVAL_MAP_SOURCE_MISSING')
        node_id,pin_id=sources[target]


def _constant_selector_value(graph, node_id, pin_id, parameters, switches):
    """Fold only the selector's value slice, not unrelated map writes.

    A static selector cannot require a particle/DI/RNG runtime evaluation.
    Map carriers are followed per requested field, preserving last-write wins.
    Unsupported constant producers reject, rather than acquiring runtime truth.
    """
    nodes={n['id']:n for n in graph['nodes']};sources={}
    for edge in graph['edges']:
        key=(edge['target_node'],edge['target_pin'])
        if key in sources:raise ValueError('MODULE_EVAL_PIN_SWITCH_MULTIPLE_SOURCES')
        sources[key]=(edge['source_node'],edge['source_pin'])
    pending=set()
    def guarded(key, function):
        if key in pending:raise ValueError('MODULE_EVAL_PIN_SWITCH_SELECTOR_CYCLE')
        pending.add(key)
        try:return function()
        finally:pending.remove(key)
    def input_value(node,pin):
        source=sources.get((node['id'],pin['id']))
        return output_value(*source) if source is not None else _literal(pin)
    def map_field(node_id,pin_id,name):
        def read():
            route,node,pin=resolve_source_map_binding(nodes,sources,node_id,pin_id,name,switches)
            if route=='input':
                current=_source_input_map(node,parameters)
                if name not in current:raise ValueError('MODULE_EVAL_PIN_SWITCH_FIELD_MISSING:'+name)
                return _resolved_input(current[name])
            return input_value(node,pin)
        return guarded(('map',node_id,pin_id,name),read)
    def output_value(node_id,pin_id):
        def read():
            node=nodes[node_id];kind=node['kind']
            out=next(p for p in node['pins'] if p['id']==pin_id)
            inputs=[p for p in node['pins'] if p['direction']=='input' and p['name']!='Add']
            if kind=='NiagaraNodeInput':
                name=node.get('source_properties',{}).get('Input',{}).get('name')
                if name not in parameters:raise ValueError('MODULE_EVAL_FUNCTION_INPUT_MISSING:'+str(name))
                return _resolved_input(parameters[name])
            if kind=='NiagaraNodeParameterMapGet':
                carrier=next(p for p in inputs if p['name']=='Source')
                source=sources.get((node_id,carrier['id']))
                if source is None:raise ValueError('MODULE_EVAL_PIN_SWITCH_MAP_SOURCE_MISSING')
                try:return map_field(*source,out['name'])
                except ValueError as error:
                    if str(error)!='MODULE_EVAL_PIN_SWITCH_FIELD_MISSING:'+out['name']:raise
                    default=node.get('default_pin_bindings',{}).get(pin_id)
                    matches=[p for p in inputs if p['id']==default]
                    if len(matches)!=1:raise
                    return input_value(node,matches[0])
            if kind=='NiagaraNodeOp':
                if 'Rand' in str(node.get('op')):raise ValueError('MODULE_EVAL_PIN_SWITCH_RANDOM_NOT_CONSTANT')
                args={p['name']:input_value(node,p)for p in inputs}
                static=_source_static_int_arithmetic(node,args)
                return static if static is not None else _operator(node.get('op'),args)
            if kind in ('NiagaraNodeStaticSwitch','NiagaraNodeUsageSelector','NiagaraNodeSimTargetSelector'):
                branch=[p for p in inputs if p['name']==out['name']+_switch_suffix(node,switches)]
                if len(branch)!=1:raise ValueError('MODULE_EVAL_PIN_SWITCH_BRANCH_UNSUPPORTED')
                return input_value(node,branch[0])
            if kind=='NiagaraNodeReroute' and len(inputs)==1:return input_value(node,inputs[0])
            raise ValueError('MODULE_EVAL_PIN_SWITCH_CONSTANT_PRODUCER_UNSUPPORTED:'+kind)
        return guarded(('value',node_id,pin_id),read)
    return output_value(node_id,pin_id)


def _source_boolean_switch_default(graph,name):
    """Pinned Graph.cpp3801-3813/NodeFunctionCall.cpp235-249:the saved
    StaticSwitchDefaultValue,NOT Variable.data or DefaultValueVariant bytes.
    Only Boolean defaults are admitted here;enum/index modes stay explicit.
    """
    rows=[]
    for row in graph.get('script_variable_defaults',[]):
        value=_decoded_values(row)
        variable=value.get('Variable');variable_name=variable.get('name')if isinstance(variable,dict)else None
        if isinstance(variable_name,str)and variable_name.casefold()==name.casefold()and value.get('bIsStaticSwitch')is True:
            rows.append((row,value))
    if not rows:return None
    if len(rows)!=1:raise ValueError('MODULE_EVAL_SWITCH_DEFAULT_VARIABLE_AMBIGUOUS:'+name)
    row,value=rows[0]
    if row.get('truth_status')!='VERIFIED':raise ValueError('MODULE_EVAL_SWITCH_DEFAULT_SOURCE_UNVERIFIED:'+name)
    definition=_decoded_values(value['Variable'].get('type_definition',{}))
    if(definition.get('ClassStructOrEnum')or{}).get('object')!='/Script/Niagara.NiagaraBool':return None
    default=value.get('StaticSwitchDefaultValue')
    if type(default)is not int or not -(2**31)<=default<2**31:
        raise ValueError('MODULE_EVAL_SWITCH_DEFAULT_VALUE_UNVERIFIED:'+name)
    return default!=0


class _PinSetSwitches(dict):
    """Lazy source compile-time selector reads; never guess a missing call pin."""
    def __init__(self, graph, parameters, values, function_graphs=None, intrinsics=None, compiler_context=None):
        super().__init__(values)
        self.graph=graph;self.parameters=parameters;self.pending=set()
        self.nodes={n['id']:n for n in graph.get('nodes',[]) if n['kind']=='NiagaraNodeStaticSwitch' and _pin_set_switch(n)}
        self.default_names={n['switch_parameter']for n in graph.get('nodes',[])if n['kind']=='NiagaraNodeStaticSwitch'
            and isinstance(n.get('switch_parameter'),str)and _compiler_constant(n)is None and not _pin_set_switch(n)}
        self.function_graphs=function_graphs;self.intrinsics=intrinsics;self.compiler_context=compiler_context

    def __contains__(self, key):
        if dict.__contains__(self,key):return True
        if key in self.default_names:
            default=_source_boolean_switch_default(self.graph,key)
            if default is not None:
                dict.__setitem__(self,key,default);return True
        if key not in self.nodes:return False
        self._resolve(key)
        return True

    def _resolve(self, key):
        if key in self.pending:raise ValueError('MODULE_EVAL_PIN_SWITCH_SELECTOR_CYCLE')
        node=self.nodes[key];guid=node.get('source_properties',{}).get('SelectorGuid')
        pins=[p for p in node['pins'] if p.get('direction')=='input' and p.get('persistent_guid')==guid]
        if not guid or len(pins)!=1 or pins[0].get('type',{}).get('object')!='/Script/Niagara.NiagaraBool':
            raise ValueError('MODULE_EVAL_PIN_SWITCH_SELECTOR_UNSUPPORTED:'+str(key))
        pin=pins[0];edges=[e for e in self.graph['edges'] if e['target_node']==key and e['target_pin']==pin['id']]
        if len(edges)>1:raise ValueError('MODULE_EVAL_PIN_SWITCH_MULTIPLE_SOURCES')
        self.pending.add(key)
        try:
            if not edges:
                value=_literal(pin)
            else:
                source=edges[0]
                value=_constant_selector_value(self.graph,source['source_node'],source['source_pin'],self.parameters,self)
            if type(value) is not bool:
                raise ValueError('MODULE_EVAL_PIN_SWITCH_SELECTOR_NOT_COMPILE_TIME_BOOL:'+str(key))
            dict.__setitem__(self,key,value)
        finally:self.pending.remove(key)


def source_sim_target_suffix(context):
    """UE5.1.1 NiagaraNodeSimTargetSelector.cpp Compile: caller target wins,
    except standalone Function/Module/DynamicInput compile defaults to CPU.
    This is a cold branch selection, not a runtime backend override.
    """
    context=context or {}
    usage=context.get('usage')
    if usage in ('ENiagaraScriptUsage::Function','ENiagaraScriptUsage::Module',
                 'ENiagaraScriptUsage::DynamicInput'):
        return ' if CPU VM'
    targets={'ENiagaraSimTarget::CPUSim':' if CPU VM',
             'ENiagaraSimTarget::GPUComputeSim':' if GPU Shader'}
    if context.get('sim_target')not in targets:
        raise ValueError('SOURCE_SIM_TARGET_CONTEXT_REQUIRED')
    return targets[context['sim_target']]


def _switch_suffix(node, switches):
    selector = node.get("switch_parameter")
    key = selector if selector is not None and _compiler_constant(node) is None and not _pin_set_switch(node) else node["id"]
    if key not in switches:
        raise ValueError("MODULE_EVAL_SWITCH_VALUE_MISSING:" + str(key))
    value = switches[key]
    if type(value) is bool:
        return " if true" if value else " if false"
    if isinstance(value, str) and value and " if " not in value:
        return " if " + value
    raise ValueError("MODULE_EVAL_SWITCH_VALUE_INVALID:" + str(key))


def analyze_callsite_bindings(graph, stage, call, enum_root, *, local_space=None,
                             determinism=None, sim_target=None, assignment_graphs=None, parameters=None):
    """One selected source body: collect binding barriers, not only the first one.

    This is dependency evidence for shared lowering. It never admits an emitter
    or certifies nested function/operator execution. No caller value is guessed.
    """
    context = {"usage": stage.get("usage"), "sim_target": sim_target,
               "local_space": local_space, "determinism": determinism}
    parameters = bind_callsite_parameters(stage, call, parameters, defer_unresolved=True,
                                          assignment_graphs=assignment_graphs, compiler_context=context)
    switches = resolve_callsite_static_switches(graph, call, enum_root)
    switches.update(resolve_compiler_static_switches(graph, stage.get("usage"),
        sim_target, local_space=local_space, determinism=determinism))
    selected = _selected_graph(graph, switches, parameters)
    reads = {pin["name"] for node in selected["nodes"]
             if node["kind"] == "NiagaraNodeParameterMapGet"
             for pin in node["pins"] if pin["direction"] == "output"}
    selected_writes = sorted({pin["name"] for node in selected["nodes"]
        if node["kind"] == "NiagaraNodeParameterMapSet"
        for pin in node["pins"] if pin["direction"] == "input" and
        pin["name"] not in ("Source", "Add", "None")})
    effective_map = parameters.get("InputMap", parameters)
    pending = {name: value for name, value in effective_map.items()
               if isinstance(value, UnresolvedCallInput)}
    active = sorted(set(pending) & reads)
    return {"status": "SOURCE_SELECTED_BINDINGS_ONLY", "executable": False,
            "source_identity": graph["source_identity"],
            "source_version": graph["selected_version"],
            "source_sha256": graph.get("source_sha256"),
            "source_stage": stage.get("script"), "call_instance": call["display_name"],
            "active_unresolved_inputs": [{"parameter": name, "target": pending[name].target,
                "reason_code": pending[name].reason_code,
                "source_kind": pending[name].source_kind,
                "source_parameter": pending[name].source_parameter,
                "source_function": pending[name].source_function,
                "source_function_version": pending[name].source_function_version} for name in active],
            "inactive_unresolved_inputs": sorted(set(pending) - reads),
            "selected_output_writes": selected_writes,
            "active_nested_functions": [{"identity": node.get("function_script"),
                "selected_version": node.get("selected_script_version"),
                "signature": node.get("signature")} for node in selected["nodes"]
                if node["kind"] == "NiagaraNodeFunctionCall"],
            "active_operators": sorted({node.get("op") for node in selected["nodes"]
                                        if node["kind"] == "NiagaraNodeOp"}),
            "scope": "ROOT_SELECTED_BODY_NESTED_INPUT_CLOSURE_NOT_CERTIFIED"}


def _disabled_map_input(node):
    """Pinned translator5191/7002: disabled map writers/calls only bypass.

    Non-map outputs are invalid, not defaults. This is not a blanket rule for
    every disabled node kind; unsupported source semantics remain explicit.
    """
    if node.get('source_properties',{}).get('EnabledState')!='ENodeEnabledState::Disabled' \
            or node['kind'] not in ('NiagaraNodeParameterMapSet','NiagaraNodeFunctionCall'):
        return None
    pins=[p for p in node['pins'] if p['direction']=='input' and
          p.get('type',{}).get('object')=='/Script/Niagara.NiagaraParameterMap']
    if len(pins)!=1:raise ValueError('MODULE_EVAL_DISABLED_MAP_INPUT_UNPROVEN')
    return pins[0]


def _selected_graph(graph, switches, parameters=None):
    """Discard only nodes provably outside the selected static-switch dataflow.

    Niagara stores both arms in its editor graph. Executing an inactive arm can
    consume RNG or reject a supported active path, neither of which matches the
    selected compiled version. Unknown selectors remain fail-closed.
    """
    if not isinstance(switches,_PinSetSwitches):
        switches=_PinSetSwitches(graph,parameters or {},switches)
    nodes = {node["id"]: node for node in graph.get("nodes", [])}
    sources = {}
    for edge in graph.get("edges", []):
        target = (edge["target_node"], edge["target_pin"])
        if target in sources:
            raise ValueError("MODULE_EVAL_MULTIPLE_PIN_SOURCES")
        sources[target] = (edge["source_node"], edge["source_pin"])
    selected_nodes = set()
    selected_outputs = set()
    selected_inputs = set()
    known_parameters = set(parameters or {})
    field_cache = {}

    def map_fields(node_id, pin_id, visiting=frozenset()):
        """Guaranteed upstream map writes, not defaults from editor pin order."""
        key = (node_id, pin_id)
        if key in field_cache:
            return field_cache[key]
        if key in visiting:
            raise ValueError("MODULE_EVAL_MAP_FIELD_CYCLE")
        node = nodes[node_id]
        kind = node["kind"]
        if kind == "NiagaraNodeInput":
            result = set(_source_input_map(node, parameters or {}))
        else:
            maps = [pin for pin in node["pins"] if pin["direction"] == "input"
                    and pin.get("type", {}).get("object") ==
                    "/Script/Niagara.NiagaraParameterMap"]
            if kind in ("NiagaraNodeStaticSwitch", "NiagaraNodeUsageSelector", "NiagaraNodeSimTargetSelector"):
                output = next(pin for pin in node["pins"] if pin["id"] == pin_id)
                maps = [pin for pin in maps if pin["name"] ==
                        output["name"] + _switch_suffix(node, switches)]
            result = set()
            for pin in maps:
                source = sources.get((node_id, pin["id"]))
                if source is not None:
                    result.update(map_fields(*source, visiting | {key}))
            if kind == "NiagaraNodeParameterMapSet" and _disabled_map_input(node) is None:
                result.update(pin["name"] for pin in node["pins"]
                              if pin["direction"] == "input"
                              and pin["name"] not in ("Source", "Add", "None"))
        field_cache[key] = result
        return result

    def require_input(node, pin):
        key = (node["id"], pin["id"])
        selected_inputs.add(key)
        source = sources.get(key)
        if source is not None:
            require_output(*source)

    def require_output(node_id, pin_id):
        key = (node_id, pin_id)
        if key in selected_outputs:
            return
        node = nodes.get(node_id)
        output_pin = next((pin for pin in node["pins"]
                           if pin["id"] == pin_id and pin["direction"] == "output"), None) \
            if node is not None else None
        if output_pin is None:
            raise ValueError("MODULE_EVAL_GRAPH_EDGE_INVALID")
        selected_outputs.add(key)
        selected_nodes.add(node_id)
        inputs = [pin for pin in node["pins"] if pin["direction"] == "input"
                  and pin.get("name") != "Add"]
        disabled_input=_disabled_map_input(node)
        if disabled_input is not None:
            if output_pin.get('type',{}).get('object')!='/Script/Niagara.NiagaraParameterMap':
                raise ValueError('MODULE_EVAL_DISABLED_NON_MAP_OUTPUT_INVALID')
            inputs=[disabled_input]
        elif node["kind"] in ("NiagaraNodeStaticSwitch", "NiagaraNodeUsageSelector", "NiagaraNodeSimTargetSelector"):
            suffix = _switch_suffix(node, switches)
            inputs = [pin for pin in inputs
                      if pin.get("name") == output_pin["name"] + suffix]
            if len(inputs) != 1:
                raise ValueError("MODULE_EVAL_SWITCH_BRANCH_UNSUPPORTED")
        elif node["kind"] == "NiagaraNodeParameterMapGet":
            maps = [pin for pin in inputs if pin["name"] == "Source"]
            if len(maps) != 1:
                raise ValueError("MODULE_EVAL_MAP_GET_SOURCE_MISSING")
            source = sources.get((node_id, maps[0]["id"]))
            available = map_fields(*source) if source is not None else set()
            inputs = maps
            if output_pin["name"] not in available:
                default_id = node.get("default_pin_bindings", {}).get(pin_id)
                if default_id is not None:
                    defaults = [pin for pin in node["pins"] if pin["direction"] == "input"
                                and pin["id"] == default_id]
                    if len(defaults) != 1:
                        raise ValueError("MODULE_EVAL_DEFAULT_PIN_BINDING_INVALID")
                    inputs = maps + defaults
        for pin in inputs:
            require_input(node, pin)

    roots = [node for node in graph.get("nodes", []) if node["kind"] == "NiagaraNodeOutput"]
    if len(roots) != 1:
        # Preserve the existing fail-closed diagnostic for malformed fixtures.
        # Branch slicing only applies to a single, structurally valid output.
        return graph
    root = roots[0]
    selected_nodes.add(root["id"])
    for pin in root["pins"]:
        if pin["direction"] == "input" and pin.get("name") != "Add":
            require_input(root, pin)
    trimmed = copy.copy(graph)
    trimmed["nodes"] = []
    for node in graph.get("nodes", []):
        if node["id"] not in selected_nodes:
            continue
        if node["kind"] in ("NiagaraNodeParameterMapGet", "NiagaraNodeStaticSwitch",
                            "NiagaraNodeUsageSelector", "NiagaraNodeSimTargetSelector") or _disabled_map_input(node) is not None:
            # A switch can expose several outputs, of which only one reaches
            # the selected body. Keep its corresponding output only: evaluating
            # a pruned sibling would read a removed edge or consume unused RNG.
            item = copy.copy(node)
            item["pins"] = [pin for pin in node["pins"] if pin["direction"] != "output"
                            or (node["id"], pin["id"]) in selected_outputs]
            trimmed["nodes"].append(item)
        else:
            trimmed["nodes"].append(node)
    trimmed["edges"] = [edge for edge in graph.get("edges", [])
                        if (edge["target_node"], edge["target_pin"]) in selected_inputs
                        and (edge["source_node"], edge["source_pin"]) in selected_outputs]
    return trimmed


def _literal(pin):
    raw = pin.get("literal")
    if raw is None and pin.get("value_source") == "NO_VALUE":
        # UE5.0 NiagaraHlslTranslator::CompilePin passes an unlinked input to
        # PinToNiagaraVariable(..., true); an empty DefaultValue resets the
        # *typed* variable default. AutogeneratedDefaultValue is editor UI
        # metadata, not the value used by that compile path. Keep this narrow:
        # the real SpawnBurst graphs have absent numeric comparison and
        # SpawnInfo.IntervalDt operands. Other types still fail closed.
        if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraInt32":
            return 0
        if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraFloat":
            return 0.0
        if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraBool":
            return False
        if pin.get("type", {}).get("object") == "/Script/CoreUObject.Vector3f":
            # UE5.1 CompilePin -> PinToNiagaraVariable(true) -> default struct;
            # Vector3 utilities provide no custom default; AllocateData zeroes it.
            # Do not extend this to quaternions (their explicit default is identity).
            return (0.0, 0.0, 0.0)
        if pin.get('type',{}).get('object')=='/Script/Niagara.NiagaraMatrix':
            # Pinned UE5.1.1 ResetVariableToDefaultValue uses the registered
            # Matrix editor utilities;UpdateVariableWithDefaultValue explicitly
            # copies FMatrix44f::Identity. This is NOT a zeroed generic struct.
            return tuple(tuple(1.0 if row==column else 0.0 for column in range(4))for row in range(4))
    if not isinstance(raw, str):
        raise ValueError("MODULE_EVAL_INPUT_VALUE_MISSING:" + str(pin.get("name")))
    if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraInt32":
        # UE5.1.1 bd14f12b:IntegerTypeEditorUtilities::
        # SetValueFromPinDefaultString -> LexTryParseString -> LexFromString
        # int32 -> FCString::Atoi(UnrealString.h2021,2084-2118). This reads
        # a decimal INTEGER PREFIX,not a floating value or Python integer
        # grammar. A missing prefix gives0;the unallocated pin/default reset
        # also uses FNiagaraInt32.Value=0(NiagaraTypes.h38-44). Keep unknown
        # non-ASCII locale behavior and out-of-range conversion failclosed.
        import re
        if not raw.isascii():raise ValueError("MODULE_EVAL_INT_LITERAL_UNSUPPORTED:" + raw)
        prefix=re.match(r'[ \t\r\n\f\v]*([+-]?[0-9]+)',raw)
        value=int(prefix.group(1))if prefix else 0
        if not -(2 ** 31) <= value < 2 ** 31:
            raise ValueError("MODULE_EVAL_INT_LITERAL_RANGE_INVALID")
        return value
    if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraBool":
        if raw.casefold() in ("true", "1"):
            return True
        if raw.casefold() in ("false", "0"):
            return False
        raise ValueError("MODULE_EVAL_BOOL_LITERAL_UNSUPPORTED:" + raw)
    if pin.get("type", {}).get("object") == "/Script/Niagara.ENiagaraExecutionState":
        # UE5.0 NiagaraTypes.h: use named execution states, never inferred ordinals.
        if raw in _EXECUTION_STATES:
            return raw
        raise ValueError("MODULE_EVAL_EXECUTION_STATE_LITERAL_UNSUPPORTED:" + raw)
    if pin.get("type", {}).get("object") == "/Script/Niagara.ENiagaraExecutionStateSource":
        # Pinned UE5.1 NiagaraTypes.h505-511: priority, unlike state names.
        priorities={'Scalability':0,'Internal':1,'Owner':2,'InternalCompletion':3}
        if raw not in priorities:
            raise ValueError('MODULE_EVAL_EXECUTION_STATE_SOURCE_LITERAL_UNSUPPORTED:'+raw)
        return priorities[raw]
    if pin.get("type", {}).get("object") == "/Script/Niagara.ENiagaraCoordinateSpace":
        # NiagaraTypes.h at UE5.1.1 bd14f12b: Simulation=0, World=1, Local=2.
        # Numeric equality in TransformBase compares these exact native values.
        names = {"Simulation": 0, "World": 1, "Local": 2}
        if raw not in names:
            raise ValueError("MODULE_EVAL_COORDINATE_SPACE_LITERAL_UNSUPPORTED:" + raw)
        return names[raw]
    if pin.get("type", {}).get("category") == "Enum":
        if raw.startswith("NewEnumerator") and raw[13:].isdigit():
            # Keep serialized enum identity; a consumer must resolve it using
            # its exact pinned UEnum before interpreting a branch or value.
            return raw
        raise ValueError("MODULE_EVAL_ENUM_LITERAL_UNSUPPORTED:" + raw)
    if pin.get('type',{}).get('object') in ('/Script/CoreUObject.Vector2D','/Script/CoreUObject.Vector2f') \
            and raw.startswith('X='):
        # FVector2f's source serialization also uses the unparenthesized
        # X=... Y=... form (e.g. standard Round_Vector2D defaults).
        import re
        match=re.fullmatch(r'X=([^\s,]+)\s+Y=([^\s,]+)',raw)
        if match is None:raise ValueError('MODULE_EVAL_VECTOR2_LITERAL_INVALID:'+raw)
        try:values=tuple(float(value)for value in match.groups())
        except ValueError as exc:raise ValueError('MODULE_EVAL_VECTOR2_LITERAL_INVALID:'+raw)from exc
        if not all(math.isfinite(value)for value in values):raise ValueError('MODULE_EVAL_VECTOR2_LITERAL_INVALID:'+raw)
        return values
    if pin.get('type',{}).get('object') in ('/Script/CoreUObject.Vector2D','/Script/CoreUObject.Vector2f') \
            and raw.startswith('(') and raw.endswith(')'):
        # Preserve the typed source pin's named components. Do not reinterpret
        # this syntax as a position, color, quaternion, or an untyped CSV.
        channels={}
        try:
            for part in raw[1:-1].split(','):
                key,value=part.strip().split('=')
                if key not in ('X','Y') or key in channels:raise ValueError('component identity')
                channels[key]=float(value)
        except ValueError as exc:
            raise ValueError('MODULE_EVAL_VECTOR2_LITERAL_INVALID:'+raw) from exc
        if set(channels)!={'X','Y'} or not all(math.isfinite(v) for v in channels.values()):
            raise ValueError('MODULE_EVAL_VECTOR2_LITERAL_INVALID:'+raw)
        return (channels['X'],channels['Y'])
    if pin.get('type',{}).get('object')=='/Script/CoreUObject.LinearColor' and raw.startswith('(') and raw.endswith(')'):
        channels={}
        try:
            for part in raw[1:-1].split(','):
                key,value=part.strip().split('=')
                if key not in 'RGBA' or len(key)!=1 or key in channels:
                    raise ValueError('channel identity')
                channels[key]=float(value)
        except ValueError as exc:
            raise ValueError('MODULE_EVAL_COLOR_LITERAL_INVALID:'+raw) from exc
        if set(channels)!=set('RGBA') or not all(math.isfinite(v) for v in channels.values()):
            raise ValueError('MODULE_EVAL_COLOR_LITERAL_INVALID:'+raw)
        return tuple(channels[k] for k in 'RGBA')
    try:
        values = tuple(float(part.strip()) for part in raw.split(","))
    except ValueError as exc:
        raise ValueError("MODULE_EVAL_LITERAL_UNSUPPORTED:" + raw) from exc
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError("MODULE_EVAL_LITERAL_NONFINITE_OR_EMPTY")
    return values[0] if len(values) == 1 else values


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numbers = (float(value),)
    elif isinstance(value, (tuple, list)) and 2 <= len(value) <= 4:
        if any(type(number) not in (int, float) for number in value):
            raise ValueError("MODULE_EVAL_NUMERIC_TYPE_UNSUPPORTED")
        numbers = tuple(float(number) for number in value)
    else:
        raise ValueError("MODULE_EVAL_NUMERIC_TYPE_UNSUPPORTED")
    if not all(math.isfinite(number) for number in numbers):
        raise ValueError("MODULE_EVAL_NUMERIC_NONFINITE")
    return numbers


def _gpu_random(op, args, intrinsics):
    """UE5.0/5.1 shader RNG operator for EXPLICIT caller-owned GPU context.

    NiagaraEmitterInstanceShader.usf at 05ce24e3038cb1994a7c71d4d0058dbdb112f52b:
    rand3/rand4 wrapping integer arithmetic, separate deterministic and non-
    deterministic counters. This does not establish compiled call ordering or
    translate CPU VectorVM's FRandomStream into this GPU algorithm. Also verified
    at UE5.1.1 bd14f12b6ec2153ef168a4ae958be8f68d3cd68b, lines218-451.
    Generic rand(floatN) consumes ONE vector draw; rand_float(floatN) consumes N
    scalar draws. These two source operations are not interchangeable.
    """
    lowering = intrinsics.get("Solum.BirthLowering")
    if lowering is not None:
        return lowering.random(op, args)
    if op not in ("Numeric::Rand Float", "Numeric::SeededRand Float",
                  "Numeric::Rand", "Numeric::SeededRand"):
        raise ValueError("MODULE_EVAL_RNG_OPERATOR_UNSUPPORTED")
    seeded = op in ("Numeric::SeededRand Float", "Numeric::SeededRand")
    vector_draw = op in ("Numeric::Rand", "Numeric::SeededRand")
    if set(args) != ({"Max", "Seed 1", "Seed 2", "Seed 3"} if seeded else {"Max"}):
        raise ValueError("MODULE_EVAL_RNG_ARITY_UNSUPPORTED")
    maxima = _number(args["Max"])
    if vector_draw and isinstance(args["Max"], int):
        # rand(int) is inclusive, unlike its float overload. The generic
        # unresolved numeric type cannot silently select a float overload.
        raise ValueError("MODULE_EVAL_RNG_GENERIC_INTEGER_UNLOWERED")
    state = intrinsics.get("Niagara.GpuRandom")
    if not isinstance(state, dict) or state.get("source_release") not in ("UE5.0.0", "UE5.1.1"):
        raise ValueError("MODULE_EVAL_RNG_CONTEXT_MISSING")
    if state.get("sim_target") != "ENiagaraSimTarget::GPUComputeSim":
        raise ValueError("MODULE_EVAL_RNG_BACKEND_UNLOWERED")
    counter_key = "deterministic_counter" if seeded else "nondeterministic_counter"
    counter = state.get(counter_key)
    if type(counter) is not int or not -(2 ** 31) <= counter < 2 ** 31:
        raise ValueError("MODULE_EVAL_RNG_COUNTER_UNVERIFIED")
    if seeded:
        seeds = [args[name] for name in ("Seed 1", "Seed 2", "Seed 3")]
        if any(type(s) is not int or not -(2 ** 31) <= s < 2 ** 31 for s in seeds):
            raise ValueError("MODULE_EVAL_RNG_SEED_UNVERIFIED")
    else:
        thread, tick = state.get("linear_thread_id"), state.get("emitter_tick_counter")
        if any(type(s) is not int or not 0 <= s < 2 ** 32 for s in (thread, tick)):
            raise ValueError("MODULE_EVAL_RNG_GPU_DISPATCH_UNVERIFIED")
        seeds = [thread, tick, thread]
    # Round the range multiply as HLSL float, not as Python double precision.
    def scaled(unit, maximum):
        try:
            maximum = struct.unpack("<f", struct.pack("<f", maximum))[0]
            value = struct.unpack("<f", struct.pack("<f", unit * maximum))[0]
        except OverflowError as exc:
            raise ValueError("MODULE_EVAL_RNG_RANGE_NONFINITE") from exc
        if not math.isfinite(value):
            raise ValueError("MODULE_EVAL_RNG_RANGE_NONFINITE")
        return value
    def sequence(count, width):
        if seeded and width < 4:
            v = [seeds[0], seeds[1], count | (seeds[2] << 16)]
        else:
            v = [count, *seeds]
        v = [(s * 1664525 + 1013904223) & 0xffffffff for s in v]
        for _ in range(2):
            if len(v) == 3:
                for i, a, b in ((0,1,2), (1,2,0), (2,0,1)):
                    v[i] = (v[i] + v[a] * v[b]) & 0xffffffff
            else:
                for i, a, b in ((0,1,3), (1,2,0), (2,0,1), (3,1,2)):
                    v[i] = (v[i] + v[a] * v[b]) & 0xffffffff
        return tuple(((v[i] >> 8) & 0xffffff) / 16777216.0 for i in range(width))
    if seeded:
        next_counter = (counter + 1 + 2 ** 31) % 2 ** 32 - 2 ** 31
        units = sequence(next_counter, len(maxima))
        result = tuple(scaled(u, m) for u, m in zip(units, maxima))
    elif vector_draw:
        next_counter = (counter - 1 + 2 ** 31) % 2 ** 32 - 2 ** 31
        result = tuple(scaled(u, m) for u, m in zip(sequence(next_counter, len(maxima)), maxima))
    else:
        # rand_float(vector) calls scalar rand_float once PER COMPONENT in UE;
        # seeded rand_float(vector) instead consumes one vector rand call.
        result = []
        next_counter = counter
        for maximum in maxima:
            next_counter = (next_counter - 1 + 2 ** 31) % 2 ** 32 - 2 ** 31
            result.append(scaled(sequence(next_counter, 1)[0], maximum))
        result = tuple(result)
    state[counter_key] = next_counter  # Only commit a valid, complete operator.
    return result[0] if len(result) == 1 else result


def _gpu_integer_random(op, args, intrinsics):
    """UE5.1 rand_int: exclusive upper bound, including one RNG draw at Max=0.

    Keep this proven scalar range exactly representable by the shader float
    multiply. Larger/signed ranges and the generic inclusive rand(int) reject.
    """
    lowering = intrinsics.get("Solum.BirthLowering")
    if lowering is not None:
        return lowering.random(op, args)
    if op not in ("Numeric::Rand Integer", "Numeric::SeededRand Integer"):
        raise ValueError("MODULE_EVAL_RNG_OPERATOR_UNSUPPORTED")
    seeded = op == "Numeric::SeededRand Integer"
    if set(args) != ({"Max", "Seed 1", "Seed 2", "Seed 3"} if seeded else {"Max"}):
        raise ValueError("MODULE_EVAL_RNG_ARITY_UNSUPPORTED")
    maximum = args["Max"]
    if type(maximum) is not int or not 0 <= maximum <= 2 ** 24:
        raise ValueError("MODULE_EVAL_RNG_INTEGER_RANGE_UNVERIFIED")
    # Source seeded rand_int(x) calls rand(x-1,seeds), whose int overload
    # multiplies by (x-1)+1 then truncates. Float conversion is exact here.
    result = _gpu_random("Numeric::SeededRand Float" if seeded else "Numeric::Rand Float",
                         {**args, "Max": float(maximum)}, intrinsics)
    return int(result)


def _cpu_vector_vm_random(op, args, intrinsics):
    """One explicit CPUSim VectorVM random register, not an emitter schedule.

    UE5.0/5.1 VectorVM.cpp FVectorKernelRandom draws four successive
    FRandomStream fractions for one VectorRegister4Float. RandomStream.h uses
    the same LCG and IEEE mantissa construction in both releases. The caller
    must supply the *current* VM stream seed and lane; we never infer either
    from particle index, deterministic flag, or a saved asset default.
    """
    if op != "Numeric::Rand Float":
        raise ValueError("MODULE_EVAL_CPU_SEEDED_RNG_UNLOWERED")
    if set(args) != {"Max"} or len(_number(args["Max"])) != 1:
        raise ValueError("MODULE_EVAL_CPU_RNG_SCALAR_ONLY")
    state = intrinsics.get("Niagara.CpuVectorVmRandom")
    if not isinstance(state, dict) or state.get("source_release") not in (
            "UE5.0.0", "UE5.1.1"):
        raise ValueError("MODULE_EVAL_RNG_CONTEXT_MISSING")
    if state.get("sim_target") != "ENiagaraSimTarget::CPUSim":
        raise ValueError("MODULE_EVAL_RNG_BACKEND_UNLOWERED")
    seed, lane = state.get("current_seed"), state.get("lane_index")
    if type(seed) is not int or not -(2 ** 31) <= seed < 2 ** 32:
        raise ValueError("MODULE_EVAL_CPU_RNG_SEED_UNVERIFIED")
    if type(lane) is not int or not 0 <= lane < 4:
        raise ValueError("MODULE_EVAL_CPU_RNG_LANE_UNVERIFIED")
    fractions = []
    current = seed & 0xffffffff
    for _ in range(4):
        current = (current * 196314165 + 907633515) & 0xffffffff
        fraction_bits = 0x3f800000 | (current >> 9)
        fraction = struct.unpack("<f", struct.pack("<I", fraction_bits))[0] - 1.0
        fractions.append(fraction)
    try:
        maximum = struct.unpack("<f", struct.pack("<f", _number(args["Max"])[0]))[0]
    except OverflowError as exc:
        raise ValueError("MODULE_EVAL_RNG_RANGE_NONFINITE") from exc
    try:
        result = struct.unpack("<f", struct.pack("<f", fractions[lane] * maximum))[0]
    except OverflowError as exc:
        raise ValueError("MODULE_EVAL_RNG_RANGE_NONFINITE") from exc
    if not math.isfinite(result):
        raise ValueError("MODULE_EVAL_RNG_RANGE_NONFINITE")
    state["current_seed"] = current  # Commit only a complete valid VM register.
    return result


def _source_hlsl(node, inputs, outputs, input_value):
    """Exact source-certified kernels, never effect/display-name matching.

    Niagara's shipped color rotation is YIQ, not HSV. Preserve its actual
    coefficients (including the non-identity blue row) and alpha passthrough.
    Unknown HLSL remains an explicit compiler gap, never Python eval.
    """
    source = (node.get("source_properties") or {}).get("CustomHlsl")
    if not isinstance(source, str):
        raise ValueError("MODULE_EVAL_HLSL_SOURCE_MISSING")
    sha = hashlib.sha256("".join(source.split()).encode()).hexdigest()
    if sha=='6b7024c8c3eab3654fef626a40c9a18506c87f67acc6222ce412fdc912241637':
        if (len(inputs)!=1 or len(outputs)!=1 or inputs[0]['name']!='InFloat'
                or outputs[0]['name']!='OutFloat' or any(p.get('type',{}).get('object')
                    !='/Script/Niagara.NiagaraFloat' for p in (*inputs,*outputs))):
            raise ValueError('MODULE_EVAL_SATURATE_SIGNATURE_INVALID')
        value=input_value(node,inputs[0])
        from .birth_program import Ref
        if isinstance(value,Ref):
            return value.builder.operator('Numeric::Clamp',{'A':value,'Min':0.,'Max':1.})
        values=_number(value)
        if len(values)!=1:raise ValueError('MODULE_EVAL_SATURATE_SHAPE_INVALID')
        return min(1.,max(0.,values[0]))
    if sha == '07bcc75d4641ab8710edca8641992ab98976e623b117556a18ef9673d222464e':
        if [p['name'] for p in inputs]!=['From','To'] or len(outputs)!=1 or outputs[0]['name']!='Result' \
                or outputs[0].get('type',{}).get('object')!='/Script/CoreUObject.Quat4f' \
                or any(p.get('type',{}).get('object')!='/Script/CoreUObject.Vector3f' for p in inputs):
            raise ValueError('MODULE_EVAL_FIND_QUAT_SIGNATURE_INVALID')
        a,b=(input_value(node,p) for p in inputs)
        from .birth_program import Ref
        symbolic=next((v for v in (a,b) if isinstance(v,Ref)),None)
        if symbolic is not None:
            builder=symbolic.builder;refs=[builder.ref(v) for v in (a,b)]
            if any(r.width!=3 or r.kind!='float' for r in refs):
                raise ValueError('MODULE_EVAL_FIND_QUAT_SHAPE_INVALID')
            return builder.emit('FIND_QUAT_BETWEEN',refs,width=4)
        a,b=_number(a),_number(b)
        if len(a)!=3 or len(b)!=3:raise ValueError('MODULE_EVAL_FIND_QUAT_SHAPE_INVALID')
        norm=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
        if norm<1e-6:return (0.,0.,0.,1.)
        w=norm+sum(x*y for x,y in zip(a,b))
        if w>=1e-6*norm:
            q=(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0],w)
        else:q=(-a[2],0.,a[0],0.) if abs(a[0])>abs(a[1]) else (0.,-a[2],a[1],0.)
        length=math.sqrt(sum(v*v for v in q))
        if not length>0:raise ValueError('MODULE_EVAL_FIND_QUAT_DOMAIN_INVALID')
        return tuple(v/length for v in q)
    if sha == '36035eb94ac648d4f20091f948dfbe88fa7d68dd6ab426c519fb173f8f481410':
        # Exact shipped quaternion multiplication kernel; Hamilton product.
        if [p['name'] for p in inputs]!=['Quat1','Quat2'] or len(outputs)!=1 \
                or outputs[0]['name']!='Result' or any(p.get('type',{}).get('object') \
                !='/Script/CoreUObject.Quat4f' for p in (*inputs,*outputs)):
            raise ValueError('MODULE_EVAL_QUAT_SIGNATURE_INVALID')
        a,b=(input_value(node,p) for p in inputs)
        from .birth_program import Ref
        symbolic=next((v for v in (a,b) if isinstance(v,Ref)),None)
        terms=(((3,0,1),(0,3,1),(1,2,1),(2,1,-1)),
               ((3,1,1),(0,2,-1),(1,3,1),(2,0,1)),
               ((3,2,1),(0,1,1),(1,0,-1),(2,3,1)),
               ((3,3,1),(0,0,-1),(1,1,-1),(2,2,-1)))
        if symbolic is None:
            a,b=_number(a),_number(b)
            if len(a)!=4 or len(b)!=4: raise ValueError('MODULE_EVAL_QUAT_SHAPE_INVALID')
            return tuple(sum(a[i]*b[j]*sign for i,j,sign in row) for row in terms)
        builder=symbolic.builder;a,b=builder.ref(a),builder.ref(b)
        if a.width!=4 or b.width!=4 or a.kind!='float' or b.kind!='float':
            raise ValueError('MODULE_EVAL_QUAT_SHAPE_INVALID')
        components=[]
        for row in terms:
            value=None
            for i,j,sign in row:
                x=builder.emit('COMPONENT',(a,),component=i)
                y=builder.emit('COMPONENT',(b,),component=j)
                product=builder.emit('Numeric::Mul',(x,y))
                if value is None: value=product
                else: value=builder.emit('Numeric::Add' if sign==1 else 'Numeric::Subtract',(value,product))
            components.append(value)
        return builder.emit('PACK',components,width=4)
    color_type = "/Script/CoreUObject.LinearColor"
    scalar_type = "/Script/Niagara.NiagaraFloat"
    signature = {p["name"]: p.get("type", {}).get("object") for p in inputs}
    if (sha != "bee9526174e392adf521d207d578992e4bdb5215968d08e7d5fef2c84967cfa9"
            or signature != {"InputColor": color_type, "h": scalar_type,
                             "s": scalar_type, "v": scalar_type}
            or len(inputs) != 4 or len(outputs) != 1
            or outputs[0]["name"] != "OutputColor"
            or outputs[0].get("type", {}).get("object") != color_type):
        raise ValueError("MODULE_EVAL_HLSL_KERNEL_UNLOWERED:" + sha)
    args = {pin["name"]: input_value(node, pin) for pin in inputs}
    color = _number(args["InputColor"])
    if len(color) != 4 or any(len(_number(args[n])) != 1 for n in ("h", "s", "v")):
        raise ValueError("MODULE_EVAL_HLSL_INPUT_ARITY_INVALID")
    h, s, v = (float(args[n]) for n in ("h", "s", "v"))
    c, a = v*s*math.cos(h*3.1415927/180), v*s*math.sin(h*3.1415927/180)
    matrix = ((.299*v+.701*c+.168*a, .587*v-.587*c+.330*a, .114*v-.114*c-.497*a),
              (.299*v-.299*c-.328*a, .587*v+.413*c+.035*a, .114*v-.114*c+.292*a),
              (.299*v-.300*c+1.25*a, .587*v-.588*c-1.05*a, .114*v+.886*c-.203*a))
    result = tuple(sum(x*y for x,y in zip(row, color[:3])) for row in matrix) + (color[3],)
    if not all(math.isfinite(value) for value in result):
        raise ValueError("MODULE_EVAL_HLSL_OUTPUT_NONFINITE")
    return result


def _binary(op, left, right):
    if type(left) is int and type(right) is int:
        # Generic numeric pins retain the concrete scalar type through nested
        # functions. Turning int Sub/Add into float breaks Random Integer seeds.
        if op == "Numeric::Mul":
            result = left * right
        elif op == "Numeric::Add":
            result = left + right
        elif op == "Numeric::Subtract":
            result = left - right
        elif op == "Numeric::Div" and right != 0:
            result = (abs(left) // abs(right)) * (-1 if (left < 0) != (right < 0) else 1)
        else:
            raise ValueError("MODULE_EVAL_OP_UNSUPPORTED:" + str(op))
        if not -(2 ** 31) <= result < 2 ** 31:
            raise ValueError("MODULE_EVAL_INTEGER_OVERFLOW_UNVERIFIED")
        return result
    a, b = _number(left), _number(right)
    if len(a) == 1 and len(b) > 1:
        a *= len(b)
    if len(b) == 1 and len(a) > 1:
        b *= len(a)
    if len(a) != len(b):
        raise ValueError("MODULE_EVAL_NUMERIC_SHAPE_MISMATCH")
    result = []
    for x, y in zip(a, b):
        if op == "Numeric::Mul":
            result.append(x * y)
        elif op == "Numeric::Add":
            result.append(x + y)
        elif op == "Numeric::Subtract":
            result.append(x - y)
        elif op == "Numeric::Div" and y != 0:
            result.append(x / y)
        else:
            raise ValueError("MODULE_EVAL_OP_UNSUPPORTED:" + str(op))
    if not all(math.isfinite(value) for value in result):
        raise ValueError("MODULE_EVAL_RESULT_NONFINITE")
    return result[0] if len(result) == 1 else tuple(result)


def _operator(op, args):
    """Execute only the typed Niagara scalar/vector operators seen in source graphs."""
    from .birth_program import Ref
    if op=='Numeric::RadiansToDegrees':
        if list(args)!=['A']:raise ValueError('MODULE_EVAL_RADIANS_ARITY_INVALID')
        value=args['A']
        if isinstance(value,Ref):return value.builder.operator(op,args)
        if not isinstance(value,float) or not math.isfinite(value):
            raise ValueError('MODULE_EVAL_RADIANS_SCALAR_FLOAT_REQUIRED')
        return (180.0/math.pi)*value
    if op in ('Numeric::Sine(Degrees)','Numeric::Cosine(Degrees)'):
        if list(args)!=['A']:raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
        if isinstance(args['A'],Ref):return args['A'].builder.operator(op,args)
        seq=args['A'] if isinstance(args['A'],(list,tuple)) else (args['A'],)
        if not seq or len(seq)>4 or any(type(v) is not float or not math.isfinite(v) for v in seq):
            raise ValueError('MODULE_EVAL_DEGREE_TRIG_FLOAT_REQUIRED')
        fn=math.sin if op=='Numeric::Sine(Degrees)' else math.cos
        result=tuple(fn((math.pi/180.0)*v) for v in seq)
        return result[0] if len(result)==1 else result
    if op=='Numeric::Negate' and not any(isinstance(v,Ref) for v in args.values()):
        # Pinned5.1 NiagaraEditorCommon.cpp449-465: Result=-(A), NOT0-A
        # (signed zero differs). Int32 overflow remains explicitly unverified.
        if set(args)!={'A'}:raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
        value=args['A']
        if type(value) is int:
            if not -(2**31)<value<2**31:raise ValueError('MODULE_EVAL_INTEGER_OVERFLOW_UNVERIFIED')
            return -value
        values=_number(value);result=tuple(-v for v in values)
        return result[0] if len(result)==1 else result
    if op in ('Numeric::PI','Numeric::TWO_PI'):
        if args: raise ValueError('MODULE_EVAL_CONSTANT_ARITY_INVALID')
        return math.pi if op=='Numeric::PI' else math.pi*2
    if op in ('Numeric::Sine','Numeric::Cosine') and not any(isinstance(v,Ref) for v in args.values()):
        if set(args)!={'Angle','Period'}:
            raise ValueError('MODULE_EVAL_PERIODIC_ARITY_INVALID')
        angle,period=(_number(args[k]) for k in ('Angle','Period'))
        if len(angle)!=1 or len(period)!=1 or period[0]==0:
            raise ValueError('MODULE_EVAL_PERIODIC_DOMAIN_INVALID')
        return (math.sin if op=='Numeric::Sine' else math.cos)(angle[0]*(2*math.pi/period[0]))
    if op=='Numeric::Sqrt' and not any(isinstance(v,Ref) for v in args.values()):
        if set(args)!={'A'}: raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
        values=_number(args['A'])
        if any(v<0 for v in values): raise ValueError('MODULE_EVAL_SQRT_DOMAIN_INVALID')
        result=tuple(math.sqrt(v) for v in values)
        return result[0] if len(result)==1 else result
    if op=='Numeric::Dot' and not any(isinstance(v,Ref) for v in args.values()):
        if set(args)!={'A','B'}: raise ValueError('MODULE_EVAL_DOT_ARITY_INVALID')
        a,b=(_number(args[k]) for k in ('A','B'))
        if len(a)!=len(b): raise ValueError('MODULE_EVAL_DOT_SHAPE_INVALID')
        return sum(x*y for x,y in zip(a,b))
    if op in ('Numeric::Length','Numeric::Abs','Numeric::RSqrt') \
            and not any(isinstance(v,Ref) for v in args.values()):
        if set(args)!={'A'}: raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
        values=_number(args['A'])
        if op=='Numeric::Length': return math.sqrt(sum(v*v for v in values))
        if op=='Numeric::RSqrt' and any(v<=0 for v in values):
            raise ValueError('MODULE_EVAL_RSQRT_DOMAIN_INVALID')
        result=tuple(abs(v) if op=='Numeric::Abs' else 1/math.sqrt(v) for v in values)
        return result[0] if len(result)==1 else result
    if op in ("Matrix::TransformVector", "Matrix::TransformPosition"):
        # Pinned UE5.1 NiagaraEditorCommon.cpp: mul(float4(V,w),M).xyz,
        # w=0 for vectors, w=1 for positions. Niagara stores four matrix rows.
        if set(args) != {"M", "V"}:
            raise ValueError("MODULE_EVAL_MATRIX_ARITY_INVALID")
        matrix = args["M"]
        if not isinstance(matrix, (list, tuple)) or len(matrix) != 4:
            raise ValueError("MODULE_EVAL_MATRIX_ROWS_INVALID")
        if any(isinstance(row, Ref) for row in matrix) or isinstance(args["V"], Ref):
            symbolic = next((v for v in (*matrix, args['V']) if isinstance(v, Ref)))
            return symbolic.builder.matrix_transform(op,matrix,args['V'])
        rows = [_number(row) for row in matrix]
        vector = _number(args["V"])
        if any(len(row) != 4 for row in rows) or len(vector) != 3:
            raise ValueError("MODULE_EVAL_MATRIX_SHAPE_INVALID")
        values = (*vector, 1.0 if op == "Matrix::TransformPosition" else 0.0)
        result = tuple(sum(values[i] * rows[i][j] for i in range(4)) for j in range(3))
        if not all(math.isfinite(v) for v in result):
            raise ValueError("MODULE_EVAL_MATRIX_RESULT_NONFINITE")
        return result
    symbolic = next((v for v in args.values() if isinstance(v, Ref)), None)
    if symbolic is not None:
        return symbolic.builder.operator(op, args)
    if op == 'Vector3::Cross':
        # Pinned UE5.1 NiagaraEditorCommon: two Vec3 inputs, cross(A,B).
        if set(args)!={'A','B'}:raise ValueError('MODULE_EVAL_CROSS_ARITY_INVALID')
        a,b=(_number(args[k]) for k in ('A','B'))
        if len(a)!=3 or len(b)!=3:raise ValueError('MODULE_EVAL_CROSS_SHAPE_INVALID')
        return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
    # UE5.0 NiagaraEditorCommon.cpp FNiagaraOpInfo HLSL definitions:
    # (PI/180)*A, sin(A), cos(A), normalize(A). Not SafeNormalize.
    if op in ("Numeric::DegreesToRadians", "Numeric::Sine(Radians)",
              "Numeric::Cosine(Radians)", "Numeric::ArcCosine(Radians)", "Numeric::Normalize"):
        if set(args) != {"A"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        values = _number(args["A"])
        if op == "Numeric::Normalize":
            length = math.sqrt(sum(v * v for v in values))
            if length == 0 or not math.isfinite(length):
                # normalize(0) is not a portable direction. Do not substitute
                # a guessed identity axis or UE SafeNormalize semantics.
                raise ValueError("MODULE_EVAL_NORMALIZE_DOMAIN_UNDEFINED")
            result = tuple(v / length for v in values)
        else:
            fn = {"Numeric::DegreesToRadians": lambda v: v * (math.pi / 180.0),
                  "Numeric::Sine(Radians)": math.sin, "Numeric::Cosine(Radians)": math.cos,
                  "Numeric::ArcCosine(Radians)": math.acos}[op]
            if op == "Numeric::DegreesToRadians" and len(values) != 1:
                raise ValueError("MODULE_EVAL_DEGREES_SCALAR_ONLY")
            result = tuple(fn(v) for v in values)
        return result[0] if len(result) == 1 else result
    if op in ("Numeric::OneMinus", "Numeric::Floor", "Numeric::Rcp"):
        if set(args) != {"A"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        values = _number(args["A"])
        if op == "Numeric::Rcp" and any(value == 0.0 for value in values):
            raise ValueError("MODULE_EVAL_RECIPROCAL_ZERO")
        result = tuple(1.0 - value if op == "Numeric::OneMinus" else
                       math.floor(value) if op == "Numeric::Floor" else
                       1.0 / value for value in values)
        return result[0] if len(result) == 1 else result
    if op == "Numeric::Madd":
        if set(args) != {"A", "B", "C"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        return _binary("Numeric::Add", _binary("Numeric::Mul", args["A"], args["B"]),
                       args["C"])
    if op == 'Numeric::Lerp':
        if list(args) != ['A','B','C']:
            raise ValueError('MODULE_EVAL_LERP_ARITY_INVALID')
        # Float subset of the pinned standard op; integer resolution and
        # compiler fusion are not inferred from its HLSL declaration.
        if any(not all(type(v) is float for v in (value if isinstance(value,(list,tuple)) else (value,)))
               for value in args.values()):
            raise ValueError('MODULE_EVAL_LERP_FLOAT_CONTRACT_REQUIRED')
        return _binary('Numeric::Add',
            _binary('Numeric::Mul',args['A'],_binary('Numeric::Subtract',1.,args['C'])),
            _binary('Numeric::Mul',args['B'],args['C']))
    if op == 'Numeric::FModFast':
        if list(args)!=['A','B']:raise ValueError('MODULE_EVAL_FMOD_FAST_ARITY_INVALID')
        left,right=_number(args['A']),_number(args['B'])
        width=max(len(left),len(right))
        if len(left) not in (1,width) or len(right) not in (1,width):
            raise ValueError('MODULE_EVAL_FMOD_FAST_SHAPE_INVALID')
        values=[]
        for i in range(width):
            a,b=left[0 if len(left)==1 else i],right[0 if len(right)==1 else i]
            if b==0:raise ValueError('MODULE_EVAL_FMOD_FAST_ZERO')
            values.append(math.fmod(a,b))
        return values[0] if width==1 else tuple(values)
    if op in ("Numeric::Add", "Numeric::Subtract", "Numeric::Div", "Numeric::FMod"):
        if op in ('Numeric::Add','Numeric::Subtract') and len(args)>2:
            if list(args)[:2]!=['A','B']:
                raise ValueError('MODULE_EVAL_ADDED_INPUT_ORDER_INVALID')
            if any(not all(type(v) is float for v in (value if isinstance(value,(list,tuple)) else (value,)))
                   for value in args.values()):
                raise ValueError('MODULE_EVAL_ADDED_INPUT_FLOAT_CONTRACT_REQUIRED')
            result=args['A']
            for value in list(args.values())[1:]: result=_binary(op,result,value)
            return result
        if set(args) != {"A", "B"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        if op == "Numeric::FMod":
            left, right = _number(args["A"]), _number(args["B"])
            if len(left) != 1 or len(right) != 1 or left[0] < 0 or right[0] <= 0:
                raise ValueError("MODULE_EVAL_FMOD_POSITIVE_SCALAR_ONLY")
            return math.fmod(left[0], right[0])
        return _binary(op, args["A"], args["B"])
    if op == "Numeric::Clamp":
        if set(args) != {"A", "Min", "Max"}:
            raise ValueError("MODULE_EVAL_CLAMP_ARITY_UNSUPPORTED")
        value, minimum, maximum = (_number(args[name]) for name in ("A", "Min", "Max"))
        if (len(value), len(minimum), len(maximum)) != (1, 1, 1) \
                or minimum[0] > maximum[0]:
            raise ValueError("MODULE_EVAL_CLAMP_SCALAR_RANGE_INVALID")
        return min(max(value[0], minimum[0]), maximum[0])
    if op in ('Numeric::Min','Numeric::Max'):
        if len(args)<2 or list(args)[:2]!=['A','B']:
            raise ValueError('MODULE_EVAL_MINMAX_ARITY_INVALID')
        inputs=[_number(value) for value in args.values()]
        width=max(map(len,inputs))
        if any(len(value) not in (1,width) for value in inputs):
            raise ValueError('MODULE_EVAL_MINMAX_SHAPE_INVALID')
        integer=width==1 and all(type(value) is int for value in args.values())
        if width>1 and any(not all(type(v) is float for v in (value if isinstance(value,(tuple,list)) else (value,))) for value in args.values()):
            raise ValueError('MODULE_EVAL_MINMAX_FLOAT_VECTOR_CONTRACT_REQUIRED')
        choose=min if op=='Numeric::Min' else max
        result=[choose(value[0 if len(value)==1 else axis] for value in inputs) for axis in range(width)]
        return int(result[0]) if integer else result[0] if width==1 else tuple(result)
    if op == "Numeric::Mul":
        if op=='Numeric::Mul' and len(args)>3:
            if list(args)[:2]!=['A','B']:
                raise ValueError('MODULE_EVAL_ADDED_INPUT_ORDER_INVALID')
            if any(not all(type(v) is float for v in (value if isinstance(value,(list,tuple)) else (value,)))
                   for value in args.values()):
                raise ValueError('MODULE_EVAL_ADDED_INPUT_FLOAT_CONTRACT_REQUIRED')
            result=args['A']
            for value in list(args.values())[1:]: result=_binary(op,result,value)
            return result
        if not {"A", "B"} <= set(args) or set(args) - {"A", "B", "C"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        result = args["A"]
        for key in ("B", "C"):
            if key not in args:
                continue
            result = _binary(op, result, args[key])
        return result
    if op in ("Numeric::CmpEQ", "Numeric::CmpNEQ", "Numeric::CmpLE",
              "Numeric::CmpLT", "Numeric::CmpGE", "Numeric::CmpGT"):
        if set(args) != {"A", "B"}:
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        if isinstance(args["A"], str) or isinstance(args["B"], str):
            if (op not in ("Numeric::CmpEQ", "Numeric::CmpNEQ")
                    or args["A"] not in _EXECUTION_STATES
                    or args["B"] not in _EXECUTION_STATES):
                raise ValueError("MODULE_EVAL_ENUM_COMPARE_UNSUPPORTED")
            return (args["A"] == args["B"]) if op == "Numeric::CmpEQ" \
                else (args["A"] != args["B"])
        left, right = _number(args["A"]), _number(args["B"])
        if len(left) != 1 or len(right) != 1:
            raise ValueError("MODULE_EVAL_COMPARE_SCALAR_ONLY")
        a, b = left[0], right[0]
        return {"Numeric::CmpEQ": a == b, "Numeric::CmpNEQ": a != b,
                "Numeric::CmpLE": a <= b, "Numeric::CmpLT": a < b,
                "Numeric::CmpGE": a >= b, "Numeric::CmpGT": a > b}[op]
    if op in ('Boolean::LogicEq','Boolean::LogicNEq'):
        # Pinned UE5.1.1 NiagaraEditorCommon.cpp1564-1614 static Bool
        # callbacks;used only by this existing cold selector evaluator.
        if set(args)!={'A','B'}or any(type(v)is not bool for v in args.values()):
            raise ValueError('MODULE_EVAL_BOOLEAN_TYPE_UNSUPPORTED')
        return (args['A']==args['B'])if op=='Boolean::LogicEq'else(args['A']!=args['B'])
    if op in ("Boolean::LogicAnd", "Boolean::LogicOr"):
        # UE5.1 NiagaraEditorCommon allows added inputs restricted to BoolType.
        if not {"A", "B"} <= set(args):
            raise ValueError("MODULE_EVAL_OP_ARITY_UNSUPPORTED")
        if any(type(value) is not bool for value in args.values()):
            raise ValueError("MODULE_EVAL_BOOLEAN_TYPE_UNSUPPORTED")
        return (all(args.values()) if op == "Boolean::LogicAnd" else any(args.values()))
    if op == "Boolean::LogicNot":
        if set(args) != {"A"} or type(args["A"]) is not bool:
            raise ValueError("MODULE_EVAL_BOOLEAN_TYPE_UNSUPPORTED")
        return not args["A"]
    raise ValueError("MODULE_EVAL_OP_UNSUPPORTED:" + str(op))


def _guid_fields(item):
    if not isinstance(item, dict):
        raise ValueError("MODULE_EVAL_GUID_PATH_INVALID")
    if "properties" not in item:
        return item
    fields = item["properties"]
    if not isinstance(fields, list) or any(row.get("decode_status") != "decoded"
                                            for row in fields):
        raise ValueError("MODULE_EVAL_GUID_PATH_NOT_DECODED")
    result = {row.get("name"): row.get("value") for row in fields}
    if len(result) != len(fields):
        raise ValueError("MODULE_EVAL_GUID_PATH_DUPLICATE")
    return result


def _if_paths(node, inputs, outputs):
    props = node.get("source_properties") or {}
    paths = props.get("PathAssociatedPinGuids")
    items = paths.get("items") if isinstance(paths, dict) else None
    if not isinstance(items, list) or paths.get("count") != len(items) or len(items) != len(outputs):
        raise ValueError("MODULE_EVAL_IF_PATH_COUNT_INVALID")
    pins = {pin.get("persistent_guid"): pin for pin in inputs + outputs
            if isinstance(pin.get("persistent_guid"), str)}
    if len(pins) != sum(isinstance(pin.get("persistent_guid"), str)
                        for pin in inputs + outputs):
        raise ValueError("MODULE_EVAL_IF_PIN_GUID_AMBIGUOUS")
    condition = pins.get(props.get("ConditionPinGuid"))
    if condition not in inputs or condition.get("type", {}).get("object") != "/Script/Niagara.NiagaraBool":
        raise ValueError("MODULE_EVAL_IF_CONDITION_GUID_INVALID")
    resolved = []
    for item in items:
        fields = _guid_fields(item)
        true_pin = pins.get(fields.get("InputTruePinGuid"))
        false_pin = pins.get(fields.get("InputFalsePinGuid"))
        output_pin = pins.get(fields.get("OutputPinGuid"))
        if (true_pin not in inputs or false_pin not in inputs or output_pin not in outputs
                or any(pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraParameterMap"
                       for pin in (true_pin, false_pin, output_pin))):
            raise ValueError("MODULE_EVAL_IF_PATH_GUID_INVALID")
        resolved.append((true_pin, false_pin, output_pin))
    return condition, resolved


def _convert(node, inputs, outputs, input_value):
    results = _convert_outputs(node, inputs, outputs, input_value)
    if len(results) != 1:
        raise ValueError("MODULE_EVAL_CONVERT_OUTPUT_UNSUPPORTED")
    return results[0]


def _convert_outputs(node, inputs, outputs, input_value):
    """Lower explicit UE Convert pin/member connections, not node-name guesses."""
    from .birth_program import Ref
    symbolic = next((v for v in (input_value(node, p) for p in inputs)
                     if isinstance(v, Ref)), None)
    if symbolic is not None:
        return symbolic.builder.convert(node, inputs, outputs, input_value)
    props = node.get("source_properties") or {}
    connections = props.get("Connections")
    items = connections.get("items") if isinstance(connections, dict) else None
    if not isinstance(items, list) or connections.get("count") != len(items) or not items:
        raise ValueError("MODULE_EVAL_CONVERT_CONNECTIONS_UNSUPPORTED")
    if len(outputs) == 1 and outputs[0].get("type", {}).get("object") == "/Script/Niagara.NiagaraMatrix":
        # FNiagaraMatrix is four Vector4 rows. The source Convert serializes
        # an empty source path for a whole row, NOT a missing scalar member.
        rows = {}
        for item in items:
            fields = _guid_fields(item)
            source = next((p for p in inputs if p["id"] == fields.get("SourcePinId")), None)
            dst = fields.get("DestinationPath")
            if (source is None or fields.get("DestinationPinId") != outputs[0]["id"]
                    or source.get("type", {}).get("object") != "/Script/CoreUObject.Vector4f"
                    or fields.get("SourcePath") != {"count": 0, "items": []}
                    or not isinstance(dst, dict) or dst.get("count") != 1
                    or len(dst.get("items", [])) != 1):
                raise ValueError("MODULE_EVAL_CONVERT_MATRIX_PATH_UNSUPPORTED")
            name = dst["items"][0]
            value = _number(input_value(node, source))
            if name not in ("Row0", "Row1", "Row2", "Row3") or name in rows or len(value) != 4:
                raise ValueError("MODULE_EVAL_CONVERT_MATRIX_ROWS_INVALID")
            rows[name] = value
        if set(rows) != {"Row0", "Row1", "Row2", "Row3"}:
            raise ValueError("MODULE_EVAL_CONVERT_MATRIX_ROWS_INCOMPLETE")
        return [(outputs[0], tuple(rows["Row" + str(i)] for i in range(4)))]
    assignments = []
    for item in items:
        fields = _guid_fields(item)
        source = next((pin for pin in inputs if pin["id"] == fields.get("SourcePinId")), None)
        target = next((pin for pin in outputs if pin["id"] == fields.get("DestinationPinId")), None)
        if source is None or target is None:
            raise ValueError("MODULE_EVAL_CONVERT_PIN_ID_MISMATCH")
        src_path = fields.get("SourcePath")
        dst_path = fields.get("DestinationPath")
        if not all(isinstance(path, dict) and path.get("count") == 1
                   and isinstance(path.get("items"), list) and len(path["items"]) == 1
                   for path in (src_path, dst_path)):
            raise ValueError("MODULE_EVAL_CONVERT_PROPERTY_PATH_UNSUPPORTED")
        assignments.append((source, target, src_path["items"][0], dst_path["items"][0]))
    widths = {"/Script/CoreUObject." + typ: width for typ, width in (
        ("Vector2D", 2), ("Vector2f", 2), ("Vector", 3), ("Vector3f", 3),
        ("Vector4", 4), ("Vector4f", 4), ("Quat", 4), ("Quat4f", 4), ("LinearColor", 4))}
    scalar_types = {"/Script/Niagara.NiagaraFloat", "/Script/Niagara.NiagaraInt32"}
    # Assemble/disassemble exactly the serialized member connections. Supports
    # multiple outputs without treating the node's first pin as authoritative.
    if any(source.get("type", {}).get("object") in widths or
           target.get("type", {}).get("object") in widths for source, target, _, _ in assignments):
        results = []
        for target in outputs:
            dst_type = target.get("type", {}).get("object")
            axes = ("R", "G", "B", "A") if dst_type == "/Script/CoreUObject.LinearColor" else ("X", "Y", "Z", "W")
            expected = set(axes[:widths[dst_type]]) if dst_type in widths else {"Value"}
            if dst_type not in widths and dst_type not in scalar_types:
                raise ValueError("MODULE_EVAL_CONVERT_TYPE_UNSUPPORTED")
            components = {}
            for source, sink, src_member, dst_member in assignments:
                if sink is not target:
                    continue
                if dst_member not in expected or dst_member in components:
                    raise ValueError("MODULE_EVAL_CONVERT_MEMBER_AMBIGUOUS")
                src_type = source.get("type", {}).get("object")
                value = input_value(node, source)
                if src_type in widths:
                    source_axes = ("R", "G", "B", "A") if src_type == "/Script/CoreUObject.LinearColor" else ("X", "Y", "Z", "W")
                    if src_member not in source_axes[:widths[src_type]] or len(_number(value)) != widths[src_type]:
                        raise ValueError("MODULE_EVAL_CONVERT_SOURCE_PATH_UNSUPPORTED")
                    value = _number(value)[source_axes.index(src_member)]
                elif src_type not in scalar_types or src_member != "Value":
                    raise ValueError("MODULE_EVAL_CONVERT_SOURCE_PATH_UNSUPPORTED")
                if len(_number(value)) != 1:
                    raise ValueError("MODULE_EVAL_CONVERT_VALUE_UNSUPPORTED")
                components[dst_member] = _number(value)[0]
            if set(components) != expected:
                raise ValueError("MODULE_EVAL_CONVERT_MEMBERS_INCOMPLETE")
            result = tuple(components[a] for a in axes[:widths[dst_type]]) if dst_type in widths else components["Value"]
            if dst_type == "/Script/Niagara.NiagaraInt32":
                if int(result) != result or not -(2 ** 31) <= result < 2 ** 31:
                    raise ValueError("MODULE_EVAL_CONVERT_INT32_INVALID")
                result = int(result)
            results.append((target, result))
        return results
    if any(src != "Value" for _, _, src, _ in assignments):
        raise ValueError("MODULE_EVAL_CONVERT_SOURCE_PATH_UNSUPPORTED")
    assignments = [(source, target, dst) for source, target, _, dst in assignments]
    if len(outputs) != 1 or any(target is not outputs[0] for _, target, _ in assignments):
        raise ValueError("MODULE_EVAL_CONVERT_OUTPUT_UNSUPPORTED")
    target = outputs[0]
    dst_type = target.get("type", {}).get("object")
    if dst_type == "/Script/Niagara.NiagaraSpawnInfo":
        expected = {"Count", "InterpStartDt", "IntervalDt", "SpawnGroup"}
        if {path for _, _, path in assignments} != expected or len(assignments) != 4:
            raise ValueError("MODULE_EVAL_SPAWN_INFO_FIELDS_INVALID")
        result = {path: input_value(node, source) for source, _, path in assignments}
        if any(type(result[key]) not in (float, int) or not math.isfinite(result[key])
               for key in expected):
            raise ValueError("MODULE_EVAL_SPAWN_INFO_VALUE_INVALID")
        return [(target, result)]
    if dst_type == "/Script/CoreUObject.Vector3f":
        if len(assignments) != 3 or {path for _, _, path in assignments} != {"X", "Y", "Z"} \
                or any(source.get("type", {}).get("object") != "/Script/Niagara.NiagaraFloat"
                       for source, _, _ in assignments):
            raise ValueError("MODULE_EVAL_CONVERT_VECTOR3F_FIELDS_INVALID")
        components = {path: input_value(node, source)
                      for source, _, path in assignments}
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) for value in components.values()):
            raise ValueError("MODULE_EVAL_CONVERT_VECTOR3F_VALUE_INVALID")
        return [(target, tuple(float(components[axis]) for axis in ("X", "Y", "Z")))]
    if len(assignments) != 1 or assignments[0][2] != "Value":
        raise ValueError("MODULE_EVAL_CONVERT_SCALAR_FIELDS_INVALID")
    source = assignments[0][0]
    src_type = source.get("type", {}).get("object")
    value = input_value(node, source)
    if src_type == "/Script/Niagara.NiagaraBool" and dst_type == "/Script/Niagara.NiagaraInt32":
        if type(value) is not bool:
            raise ValueError("MODULE_EVAL_CONVERT_BOOL_INVALID")
        return [(target, int(value))]
    if src_type == "/Script/Niagara.NiagaraInt32" and dst_type == "/Script/Niagara.NiagaraBool":
        # UE5.1 FHlslNiagaraTranslator::GenerateAssignment emits a typed HLSL
        # assignment; int -> bool is zero/nonzero, not the VM's bool bit mask.
        if type(value) is not int or not -(2 ** 31) <= value < 2 ** 31:
            raise ValueError("MODULE_EVAL_CONVERT_INT32_INVALID")
        return [(target, value != 0)]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("MODULE_EVAL_CONVERT_VALUE_UNSUPPORTED")
    if src_type == "/Script/Niagara.NiagaraInt32" and dst_type == "/Script/Niagara.NiagaraFloat":
        if int(value) != value or not -(2 ** 31) <= value < 2 ** 31:
            raise ValueError("MODULE_EVAL_CONVERT_INT32_INVALID")
        return [(target, float(value))]
    if src_type == "/Script/Niagara.NiagaraFloat" and dst_type == "/Script/Niagara.NiagaraInt32":
        # UE5.1 GenerateAssignment8781 emits a typed assignment; float->int
        # truncates towards zero (not floor). Undefined overflow rejects.
        truncated=math.trunc(value)
        if not -(2 ** 31) <= truncated < 2 ** 31:
            raise ValueError("MODULE_EVAL_CONVERT_INT32_INVALID")
        return [(target,truncated)]
    if src_type == dst_type and src_type in ("/Script/Niagara.NiagaraInt32",
                                              "/Script/Niagara.NiagaraFloat"):
        return [(target, value)]
    raise ValueError("MODULE_EVAL_CONVERT_TYPE_UNSUPPORTED")


def _omit_independent_map_writes(graph, omitted_fields):
    """Project a host proof only when discarded writes have no graph readers.

    This does not certify the omitted outputs or the complete Niagara module.
    The conservative map-get check prevents an old parameter value from
    silently substituting for a discarded write downstream.
    """
    omitted = frozenset(omitted_fields)
    if not omitted or any(not isinstance(name, str) or not name for name in omitted):
        raise ValueError("MODULE_EVAL_PROJECTION_FIELDS_INVALID")
    for node in graph.get("nodes", []):
        if node["kind"] == "NiagaraNodeParameterMapGet" and any(
                pin["direction"] == "output" and pin["name"] in omitted
                for pin in node["pins"]):
            raise ValueError("MODULE_EVAL_PROJECTION_FIELD_READ")
    projected = copy.deepcopy(graph)
    dropped = set()
    for node in projected.get("nodes", []):
        if node["kind"] != "NiagaraNodeParameterMapSet":
            continue
        node_dropped = set()
        for pin in node["pins"]:
            if pin["direction"] == "input" and pin["name"] in omitted:
                node_dropped.add(pin["id"])
        dropped.update(node_dropped)
        node["pins"] = [pin for pin in node["pins"] if pin["id"] not in node_dropped]
    if not dropped:
        raise ValueError("MODULE_EVAL_PROJECTION_NO_MATCH")
    projected["edges"] = [edge for edge in projected.get("edges", [])
                          if edge["target_pin"] not in dropped]
    return projected


def _source_default_binding(graph, pin):
    """Selected-graph metadata only; absence is not an invented binding.

    UE5.1 HlslTranslator HandleParameterRead uses a binding only when no
    previous write exists. Its target must already be defined with that type.
    """
    matches = []
    for row in graph.get('script_variable_defaults', []):
        metadata = _decoded_values({'properties': row.get('properties', [])})
        variable = metadata.get('Variable') or {}
        if variable.get('name') == pin.get('name'):
            matches.append(metadata)
    if len(matches) > 1:
        raise ValueError('MODULE_EVAL_DEFAULT_VARIABLE_AMBIGUOUS:' + str(pin.get('name')))
    if not matches:
        return None
    metadata = matches[0]
    mode = metadata.get('DefaultMode')
    if mode == 'ENiagaraDefaultMode::FailIfPreviouslyNotSet':
        raise ValueError('MODULE_EVAL_PARAMETER_REQUIRED_PREVIOUS_WRITE:' + str(pin.get('name')))
    if mode != 'ENiagaraDefaultMode::Binding':
        return None
    type_definition = _decoded_values(metadata['Variable'].get('type_definition', {}))
    source_type = (type_definition.get('ClassStructOrEnum') or {}).get('object')
    if source_type != pin.get('type', {}).get('object'):
        raise ValueError('MODULE_EVAL_DEFAULT_BINDING_TYPE_UNVERIFIED:' + str(pin.get('name')))
    target = _decoded_values(metadata.get('DefaultBinding', {})).get('Name')
    if not isinstance(target, str) or not target or target == pin.get('name'):
        raise ValueError('MODULE_EVAL_DEFAULT_BINDING_TARGET_INVALID:' + str(pin.get('name')))
    return target


def _integer_select_outputs(node, inputs, outputs, input_value, *, enum_values=None):
    """UE5.1.1 NodeSelect case-major pins and HlslTranslator typed defaults.

    Arbitrary enum visibility/underlying values and user structs do not use
    this route. Only pinned native ENiagaraCoordinateSpace has the identical
    integer cases0,1,2(all visible);never infer custom-enum pin ordinals.
    Existing Builder CMP_EQ/SELECT implements the expression; no new executor.
    """
    from .birth_program import Ref
    count = (node.get('source_properties') or {}).get('NumOptionsPerVariable')
    native_space=bool(inputs)and inputs[-1].get('type',{}).get('object')=='/Script/Niagara.ENiagaraCoordinateSpace'
    if native_space:
        # NiagaraTypes.h532-545 has exactly Simulation0/World1/Local2.
        # NodeSelect.cpp683-720 uses UEnum values and ignores serialized
        # NumOptionsPerVariable for enums;all three native entries are visible.
        count=3
    if enum_values is not None:
        if (not inputs or not inputs[-1].get('type',{}).get('object','').startswith('/Niagara/Enums/')
                or not isinstance(enum_values,list)or len(set(enum_values))!=len(enum_values)
                or any(type(v)is not int or not -(1<<31)<=v<(1<<31)for v in enum_values)):
            raise ValueError('MODULE_EVAL_SELECT_EXPLICIT_ENUM_VALUES_INVALID')
        count=len(enum_values)
    if type(count) is not int or count < 2 or not outputs or len(inputs) != count * len(outputs) + 1:
        raise ValueError('MODULE_EVAL_SELECT_INTEGER_CASE_COUNT_INVALID')
    selector = inputs[-1]
    if selector.get('name') != 'Selector' or selector.get('type', {}).get('object') not in (
            '/Script/Niagara.NiagaraInt32','/Script/Niagara.ENiagaraCoordinateSpace')and enum_values is None:
        raise ValueError('MODULE_EVAL_SELECT_INTEGER_PIN_ORDER_INVALID')
    defaults = {
        '/Script/Niagara.NiagaraFloat': 0.0,
        '/Script/Niagara.NiagaraInt32': 0,
        '/Script/Niagara.NiagaraBool': False,
        '/Script/CoreUObject.Vector2f': (0.0, 0.0),
        '/Script/CoreUObject.Vector3f': (0.0, 0.0, 0.0),
        '/Script/Niagara.NiagaraPosition': (0.0, 0.0, 0.0),
        '/Script/CoreUObject.Vector4f': (0.0, 0.0, 0.0, 0.0),
        '/Script/CoreUObject.Quat4f': (0.0, 0.0, 0.0, 1.0),
        '/Script/CoreUObject.LinearColor': (1.0, 1.0, 1.0, 1.0),
    }
    # Validate all branches before reading any value; an unchosen malformed
    # branch is a compile error too. Pin labels are not case identities.
    for index, pin in enumerate(inputs[:-1]):
        output = outputs[index % len(outputs)]
        if pin.get('type') != output.get('type'):
            raise ValueError('MODULE_EVAL_SELECT_BRANCH_UNSUPPORTED')
    for output in outputs:
        if output.get('type', {}).get('object') not in defaults:
            raise ValueError('MODULE_EVAL_SELECT_DEFAULT_TYPE_UNSUPPORTED')
        # GetConstant first resolves these compile-option literals by name.
        # Without the selected AdditionalDefines/alias context false is not a
        # valid assumed default, even when the selector happens to match.
        if output.get('type', {}).get('object') == '/Script/Niagara.NiagaraBool' and output.get('name') in (
                'Emitter.Localspace', 'Emitter.Determinism', 'Emitter.InterpolatedSpawn',
                'Emitter.OverrideGlobalSpawnCountScale'):
            raise ValueError('MODULE_EVAL_SELECT_DEFAULT_COMPILE_CONTEXT_REQUIRED')
    condition = input_value(node, selector)
    if isinstance(condition, Ref):
        if condition.kind != 'int' or condition.width != 1:
            raise ValueError('MODULE_EVAL_SELECT_CONDITION_NOT_INT32')
    elif type(condition) is not int or not -(1 << 31) <= condition < (1 << 31):
        raise ValueError('MODULE_EVAL_SELECT_CONDITION_NOT_INT32')
    # Source Compile visits case-major, then output-major. Preserve producer
    # compile order rather than requesting branches by output or display name.
    branches = [input_value(node, pin) for pin in inputs[:-1]]
    result = []
    for index, output in enumerate(outputs):
        value = defaults[output['type']['object']]
        if isinstance(condition, Ref):
            builder = condition.builder
            for case in range(count):
                match = builder.operator('Numeric::CmpEQ', {'A': condition, 'B': enum_values[case]if enum_values is not None else case})
                value = builder.select(match, branches[case * len(outputs) + index], value)
        elif condition in(enum_values if enum_values is not None else range(count)):
            selected=enum_values.index(condition)if enum_values is not None else condition
            value = branches[selected * len(outputs) + index]
        result.append((output, value))
    return result


def evaluate_graph(graph, parameters, switches=None, intrinsics=None,
                   omit_independent_fields=None, function_graphs=None, _call_stack=(), compiler_context=None):
    """Evaluate a *supported* graph against caller-provided parameter truth.

    A successful return proves only the host graph subset for this input, not
    selected-version parity, emitter scheduling, or native physical execution.
    """
    if graph.get("schema") != "solum.niagara-versioned-graph-ir/v1":
        raise ValueError("MODULE_EVAL_GRAPH_SCHEMA_INVALID")
    if graph.get("status") != "STRUCTURAL_IR_ONLY" or graph.get("executable") is not False:
        raise ValueError("MODULE_EVAL_GRAPH_TRUTH_INVALID")
    if not isinstance(parameters, dict):
        raise ValueError("MODULE_EVAL_PARAMETERS_INVALID")
    # Pinned UE5.1.1 NiagaraHlslTranslator1169-1174 rejects this
    # combination before translating any body. A static Event label or the
    # older GPU dataset-read helper does not make event GPU execution valid.
    if isinstance(compiler_context, dict) and \
            compiler_context.get("usage") == "ENiagaraScriptUsage::ParticleEventScript" and \
            compiler_context.get("sim_target") == "ENiagaraSimTarget::GPUComputeSim":
        raise ValueError("MODULE_EVAL_PARTICLE_EVENT_GPU_SOURCE_UNSUPPORTED")
    if switches is None:
        switches = {}
    if not isinstance(switches, dict):
        raise ValueError("MODULE_EVAL_SWITCHES_INVALID")
    if intrinsics is None:
        intrinsics = {}
    if not isinstance(intrinsics, dict):
        raise ValueError("MODULE_EVAL_INTRINSICS_INVALID")
    if function_graphs is None:
        function_graphs = {}
    if not isinstance(function_graphs, dict):
        raise ValueError("MODULE_EVAL_FUNCTION_GRAPHS_INVALID")
    if omit_independent_fields is not None:
        omit_independent_fields = frozenset(omit_independent_fields)
        graph = _omit_independent_map_writes(graph, omit_independent_fields)
    if not isinstance(switches,_PinSetSwitches):
        switches=_PinSetSwitches(graph,parameters,switches,function_graphs,intrinsics,compiler_context)
    graph = _selected_graph(graph, switches, parameters)
    sources = {}
    for edge in graph.get("edges", []):
        target = (edge["target_node"], edge["target_pin"])
        if target in sources:
            raise ValueError("MODULE_EVAL_MULTIPLE_PIN_SOURCES")
        sources[target] = (edge["source_node"], edge["source_pin"])
    values = {}
    output = None

    def input_value(node, pin):
        target = (node["id"], pin["id"])
        source = sources.get(target)
        if source is not None:
            if source not in values:
                raise ValueError("MODULE_EVAL_SOURCE_NOT_READY")
            return values[source]
        value=_literal(pin)
        if (pin.get('type',{}).get('object')=='/Script/Niagara.ENiagaraExecutionState'
                and intrinsics.get('Solum.BirthLowering') is not None):
            # Pinned NiagaraTypes.h514-530, typed source enum operand.
            # Numeric host evaluation retains names; typed executor uses int.
            return {'Active':0,'Inactive':1,'InactiveClear':2,'Complete':3,'Disabled':4,'Num':5}[value]
        return value

    for node in graph.get("nodes", []):
        kind = node["kind"]
        inputs = [pin for pin in node["pins"] if pin["direction"] == "input"
                  and pin.get("name") != "Add"]
        outputs = [pin for pin in node["pins"] if pin["direction"] == "output"
                   and pin.get("name") != "Add"]
        disabled_input=_disabled_map_input(node)
        if disabled_input is not None:
            current=input_value(node,disabled_input)
            if not isinstance(current,dict):raise ValueError('MODULE_EVAL_MAP_INPUT_INVALID')
            for pin in outputs:
                if pin.get('type',{}).get('object')!='/Script/Niagara.NiagaraParameterMap':
                    raise ValueError('MODULE_EVAL_DISABLED_NON_MAP_OUTPUT_INVALID')
                values[node['id'],pin['id']]=dict(current)
        elif kind == "NiagaraNodeInput":
            source_input = (node.get("source_properties") or {}).get("Input")
            for pin in outputs:
                if pin.get("type", {}).get("object") == "/Script/Niagara.NiagaraParameterMap":
                    values[node["id"], pin["id"]] = _source_input_map(node, parameters)
                elif (isinstance(source_input,dict) and source_input.get('name')=='Translator.CallID'
                      and (node.get('source_properties') or {}).get('Usage')=='ENiagaraInputNodeUsage::TranslatorConstant'
                      and callable((intrinsics or {}).get('Solum.SourceCallerID'))):
                    value=intrinsics['Solum.SourceCallerID']()
                    if type(value) is not int or not -(1<<31)<=value<(1<<31):
                        raise ValueError('MODULE_EVAL_SOURCE_CALLER_ID_INT32_REQUIRED')
                    values[node['id'],pin['id']]=value
                elif (len(outputs) == 1 and isinstance(source_input, dict)
                      and isinstance(source_input.get("name"), str)
                      and source_input["name"] in parameters):
                    values[node["id"], pin["id"]] = _resolved_input(
                        parameters[source_input["name"]])
                else:
                    raise ValueError("MODULE_EVAL_FUNCTION_INPUT_MISSING:" +
                                     str(source_input.get("name") if isinstance(source_input, dict)
                                         else pin.get("name")))
        elif kind == "NiagaraNodeParameterMapGet":
            source_pin = next((pin for pin in inputs if pin["name"] == "Source"), None)
            if source_pin is None:
                raise ValueError("MODULE_EVAL_MAP_GET_SOURCE_MISSING")
            current = input_value(node, source_pin)
            if not isinstance(current, dict):
                raise ValueError("MODULE_EVAL_MAP_INPUT_INVALID")
            for pin in outputs:
                name = pin["name"]
                if name not in current:
                    # Current Engine namespace is supplied by the instance,
                    # before module default reads (UE HandleParameterRead's
                    # external-constant branch). Never replace it with a pin.
                    if isinstance(name, str) and name.startswith("Engine."):
                        raise ValueError("MODULE_EVAL_ENGINE_CONTEXT_MISSING:" + name)
                    binding = _source_default_binding(graph, pin)
                    if binding is not None:
                        if binding not in current:
                            raise ValueError('MODULE_EVAL_DEFAULT_BINDING_TARGET_MISSING:' + binding)
                        values[node['id'], pin['id']] = _resolved_input(current[binding])
                        continue
                    default_id = node.get("default_pin_bindings", {}).get(pin["id"])
                    defaults = [item for item in inputs if item["id"] == default_id]
                    if len(defaults) != 1:
                        raise ValueError("MODULE_EVAL_PARAMETER_MISSING:" + str(name))
                    value=input_value(node, defaults[0])
                    values[node["id"], pin["id"]] = value
                    # Optional compiler receipt: source-read defaults omitted
                    # from the output map must still seed next-frame history.
                    # Never substitutes a default for a current Engine input.
                    history=(intrinsics or {}).get('Solum.SourceInitialHistory')
                    if isinstance(history,dict) and name in history:
                        previous=history[name]
                        if previous is not None and previous!=value:
                            raise ValueError('MODULE_EVAL_INITIAL_HISTORY_DEFAULT_AMBIGUOUS:'+name)
                        history[name]=value
                else:
                    values[node["id"], pin["id"]] = _resolved_input(current[name])
        elif kind == "NiagaraNodeCustomHlsl":
            values[node["id"], outputs[0]["id"]] = _source_hlsl(node, inputs, outputs, input_value)
        elif kind == "NiagaraNodeOp":
            random_op = node.get("op") in ("Numeric::Rand Float", "Numeric::SeededRand Float",
                                           "Numeric::Rand", "Numeric::SeededRand",
                                           "Numeric::Rand Integer", "Numeric::SeededRand Integer")
            # Source NiagaraNodeOp::Compile164-225 uses OpInfo output order,
            # not the saved pin's display name (EmitterState Max says Count).
            if len(outputs) != 1:
                raise ValueError("MODULE_EVAL_OP_OUTPUT_UNSUPPORTED")
            if node.get("op") == "Util::ExecIndex" and not inputs:
                index = intrinsics.get("Util::ExecIndex")
                if type(index) is not int or not 0 <= index < 2 ** 31:
                    raise ValueError("MODULE_EVAL_EXEC_INDEX_CONTEXT_MISSING")
                values[node["id"], outputs[0]["id"]] = index
                continue
            # UE5.1 NiagaraNodeOp::Compile164-207 feeds ordered Pins to
            # OpInfo, not their editable display labels. Build operand keys
            # BEFORE evaluating inputs: duplicate labels must not collapse
            # two operands or cause a second evaluation of a random producer.
            positional_unary={'Numeric::Sine(Radians)','Numeric::Cosine(Radians)',
                              'Numeric::Sine(Degrees)','Numeric::Cosine(Degrees)',
                              'Numeric::RadiansToDegrees',
                              'Numeric::Sqrt','Numeric::OneMinus'}
            if node.get('op') in positional_unary:
                if len(inputs)!=1:raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
                args={'A':input_value(node,inputs[0])}
            elif node.get('op')=='Numeric::Pow':
                if len(inputs)!=2:raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
                args={name:input_value(node,pin) for name,pin in zip(('A','B'),inputs)}
            elif node.get('op')=='Numeric::Mul':
                if len(inputs)<2:raise ValueError('MODULE_EVAL_OP_ARITY_UNSUPPORTED')
                args={('ABC'[i] if i<3 else 'Added'+str(i)):input_value(node,pin)
                      for i,pin in enumerate(inputs)}
            else:
                args = {pin["name"]: input_value(node, pin) for pin in inputs}
            if random_op:
                # UE5.1 NiagaraNodeOp::Compile feeds pins in serialized order
                # to FNiagaraOpInfo. Older saved graphs say Range/Random while
                # the current schema says A/Result: labels are not execution.
                seeded = node["op"] in ("Numeric::SeededRand", "Numeric::SeededRand Float",
                                       "Numeric::SeededRand Integer")
                integer_op = node["op"] in ("Numeric::Rand Integer", "Numeric::SeededRand Integer")
                if len(inputs) != (4 if seeded else 1):
                    raise ValueError("MODULE_EVAL_RNG_ARITY_UNSUPPORTED")
                if seeded and any(pin.get("type", {}).get("object") !=
                        "/Script/Niagara.NiagaraInt32" for pin in inputs[1:]):
                    raise ValueError("MODULE_EVAL_RNG_SEED_TYPE_UNVERIFIED")
                if not integer_op and (inputs[0].get("type", {}).get("object") == "/Script/Niagara.NiagaraInt32" \
                        or outputs[0].get("type", {}).get("object") == "/Script/Niagara.NiagaraInt32"):
                    raise ValueError("MODULE_EVAL_RNG_GENERIC_INTEGER_UNLOWERED")
                args = dict(zip(("Max", "Seed 1", "Seed 2", "Seed 3"),
                                (input_value(node, pin) for pin in inputs)))
                if "Niagara.CpuVectorVmRandom" in intrinsics:
                    if "Niagara.GpuRandom" in intrinsics:
                        raise ValueError("MODULE_EVAL_RNG_BACKEND_AMBIGUOUS")
                    if node["op"] in ("Numeric::Rand", "Numeric::SeededRand") or integer_op:
                        raise ValueError("MODULE_EVAL_CPU_GENERIC_RNG_UNLOWERED")
                    result = _cpu_vector_vm_random(node["op"], args, intrinsics)
                else:
                    result = (_gpu_integer_random if integer_op else _gpu_random)(node["op"], args, intrinsics)
            else:
                if node.get('op')=='Numeric::Lerp':
                    _validate_numeric_position_contract(node['op'],
                        [pin.get('type',{}).get('object') for pin in inputs],outputs[0].get('type',{}).get('object'))
                    if outputs[0].get('type',{}).get('object')=='/Script/Niagara.NiagaraInt32':
                        raise ValueError('MODULE_EVAL_LERP_INTEGER_RESOLUTION_UNVERIFIED')
                if node.get('op') in ('Numeric::Add','Numeric::Subtract','Numeric::Mul') and len(inputs)>(3 if node['op']=='Numeric::Mul' else 2):
                    _validate_numeric_position_contract(node['op'],
                        [pin.get('type',{}).get('object') for pin in inputs],outputs[0].get('type',{}).get('object'))
                    if outputs[0].get('type',{}).get('object')=='/Script/Niagara.NiagaraInt32':
                        raise ValueError('MODULE_EVAL_ADDED_INPUT_INTEGER_RESOLUTION_UNVERIFIED')
                if node.get('op') in ('Numeric::Min','Numeric::Max'):
                    _validate_numeric_position_contract(node['op'],
                        [pin.get('type',{}).get('object') for pin in inputs],outputs[0].get('type',{}).get('object'))
                from .birth_program import Ref
                if node.get('op') in ('Numeric::Pow','Numeric::RcpFast'):
                    _validate_numeric_position_contract(node['op'],
                        [pin.get('type',{}).get('object') for pin in inputs],outputs[0].get('type',{}).get('object'))
                    builder=intrinsics.get('Solum.BirthLowering')
                    if builder is None:
                        raise ValueError('MODULE_EVAL_POW_BACKEND_REQUIRED' if node['op']=='Numeric::Pow'
                                         else 'MODULE_EVAL_RCP_FAST_BACKEND_REQUIRED')
                    result=builder.operator(node['op'],args)
                elif node.get('op')=='Numeric::RSqrt' and intrinsics.get('Solum.BirthLowering') is not None \
                        and not any(isinstance(v, Ref) for v in args.values()) \
                        and any(x<=0 for x in _number(args.get('A',()))):
                    # Pinned NiagaraEditorCommon.cpp412 emits rsqrt(A).
                    # Preserve its IEEE intermediate for the existing target
                    # executor and downstream source selection, not a host
                    # domain error or invented finite zero. Final outputs
                    # remain subject to the canonical nonfinite guard.
                    _validate_numeric_position_contract(node['op'],
                        [pin.get('type',{}).get('object') for pin in inputs],outputs[0].get('type',{}).get('object'))
                    result=intrinsics['Solum.BirthLowering'].operator(node['op'],args)
                elif node.get('op')=='Numeric::Div' and intrinsics.get('Solum.BirthLowering') is not None \
                        and not any(isinstance(v, Ref) for v in args.values()) \
                        and any(x==0 for x in _number(args.get('B',()))):
                    # A source float divide-by-zero is a target arithmetic
                    # expression, not a missing operator. Preserve it for the
                    # existing executor; do not invent a finite host default.
                    if any(pin.get('type',{}).get('object')!='/Script/Niagara.NiagaraFloat' for pin in inputs) \
                            or outputs[0].get('type',{}).get('object')!='/Script/Niagara.NiagaraFloat':
                        raise ValueError('MODULE_EVAL_ZERO_DIVIDE_FLOAT_CONTRACT_REQUIRED')
                    result=intrinsics['Solum.BirthLowering'].operator(node['op'],args)
                else:
                    result = _operator(node.get("op"), args)
            # A saved concrete int output is an assignment boundary, even
            # when its arithmetic inputs promote the expression to float.
            # Preserve truncation before downstream integer Min/Max/SpawnInfo.
            if outputs[0].get('type', {}).get('object') == '/Script/Niagara.NiagaraInt32' \
                    and node.get('op') in ('Numeric::Mul', 'Numeric::Add',
                                         'Numeric::Subtract', 'Numeric::Div'):
                from .birth_program import Ref
                if isinstance(result, Ref):
                    if result.width != 1 or result.kind not in ('int', 'float'):
                        raise ValueError('MODULE_EVAL_INT_OUTPUT_SHAPE_INVALID')
                    if result.kind == 'float':
                        result = result.builder.emit('CAST', (result,), kind='int')
                elif type(result) is float:
                    if not math.isfinite(result) or not -(2**31) <= math.trunc(result) < 2**31:
                        raise ValueError('MODULE_EVAL_INT_OUTPUT_RANGE_INVALID')
                    result = math.trunc(result)
            values[node["id"], outputs[0]["id"]] = result
        elif kind in ("NiagaraNodeFunctionCall", "NiagaraNodeAssignment"):
            identity = node.get("function_script")
            signature=_decoded_values((node.get('source_properties') or {}).get('Signature',{}))
            if identity is None and signature.get('Name') in NIAGARA_NATIVE_CURVE_FUNCTION_NAMES:
                receiver_class=inputs[0].get('type',{}).get('object') if inputs else None
                contract=NIAGARA_NATIVE_CURVE_SIGNATURES.get((signature['Name'],receiver_class))
                if contract is None:
                    raise ValueError('MODULE_EVAL_NATIVE_CURVE_SIGNATURE_OR_ENGINE_INVALID')
                receiver_name,channels,output_type=contract
                if (signature.get('bMemberFunction') is not True or len(inputs)!=2 or len(outputs)!=1
                        or [p['name'] for p in inputs]!=[receiver_name,'X'] or outputs[0]['name']!='Value'
                        or inputs[0].get('type',{}).get('object')!=receiver_class
                        or inputs[1].get('type',{}).get('object')!='/Script/Niagara.NiagaraFloat'
                        or outputs[0].get('type',{}).get('object')!=output_type
                        or intrinsics.get('Solum.SourceEngine')!='5.1.1-23901901 ++UE5+Release-5.1'):
                    raise ValueError('MODULE_EVAL_NATIVE_CURVE_SIGNATURE_OR_ENGINE_INVALID')
                builder=intrinsics.get('Solum.BirthLowering')
                if builder is None:raise ValueError('MODULE_EVAL_NATIVE_CURVE_CURRENT_EXECUTOR_REQUIRED')
                values[node['id'],outputs[0]['id']]=builder.native_curve(
                    input_value(node,inputs[0]),input_value(node,inputs[1]),channels)
                continue
            if identity is None and signature.get('Name')=='FastMatrixToQuaternion':
                # UE5.1 NiagaraFunctionLibrary FastPathLibrary exact native signature.
                if signature.get('OwnerName')!='FastPathLibrary' \
                        or signature.get('bMemberFunction',False) is not False \
                        or signature.get('bRequiresContext',False) is not False \
                        or len(inputs)!=1 or len(outputs)!=1 \
                        or inputs[0]['name']!='Mat' or outputs[0]['name']!='Quat' \
                        or inputs[0].get('type',{}).get('object')!='/Script/Niagara.NiagaraMatrix' \
                        or outputs[0].get('type',{}).get('object')!='/Script/CoreUObject.Quat4f' \
                        or intrinsics.get('Solum.SourceEngine')!='5.1.1-23901901 ++UE5+Release-5.1':
                    raise ValueError('MODULE_EVAL_FAST_MATRIX_QUAT_SIGNATURE_OR_ENGINE_INVALID')
                matrix=input_value(node,inputs[0])
                from .birth_program import Ref
                if not isinstance(matrix,(list,tuple)) or len(matrix)!=4:
                    raise ValueError('MODULE_EVAL_FAST_MATRIX_QUAT_SHAPE_INVALID')
                symbolic=next((row for row in matrix if isinstance(row,Ref)),None)
                builder = symbolic.builder if symbolic is not None else intrinsics.get('Solum.BirthLowering')
                if builder is None:
                    raise ValueError('MODULE_EVAL_FAST_MATRIX_QUAT_CONSTANT_PATH_UNLOWERED')
                rows=[builder.ref(row) for row in matrix]
                if any(r.width!=4 or r.kind!='float' for r in rows):
                    raise ValueError('MODULE_EVAL_FAST_MATRIX_QUAT_SHAPE_INVALID')
                values[node['id'],outputs[0]['id']]=builder.emit('MATRIX_TO_QUAT',rows,width=4)
                continue
            selected = node.get("selected_script_version")
            binding = function_graphs.get(str(identity) + "|" + str(selected),
                                          function_graphs.get(identity))
            if not isinstance(binding, dict):
                raise ValueError("MODULE_EVAL_FUNCTION_SOURCE_MISSING:" + str(identity))
            child = binding if binding.get("schema") == "solum.niagara-versioned-graph-ir/v1" else binding.get("graph")
            if not isinstance(child, dict) or child.get("source_identity") != identity:
                raise ValueError("MODULE_EVAL_FUNCTION_IDENTITY_MISMATCH")
            if selected is not None and child.get("selected_version") != selected:
                raise ValueError("MODULE_EVAL_FUNCTION_VERSION_MISMATCH")
            if selected is None and child.get("version_mode") != \
                    "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION":
                raise ValueError("MODULE_EVAL_FUNCTION_VERSION_UNRESOLVED")
            if identity in _call_stack or len(_call_stack) >= 16:
                raise ValueError("MODULE_EVAL_FUNCTION_CYCLE_OR_DEPTH")
            child_parameters = dict(parameters)
            formal_names = {(n.get("source_properties") or {}).get("Input", {}).get("name")
                            for n in child["nodes"] if n["kind"] == "NiagaraNodeInput"}
            for pin in inputs:
                if pin["name"] in formal_names:
                    try:
                        child_parameters[pin["name"]] = input_value(node, pin)
                    except ValueError as exc:
                        # Source child map overrides can make a formal default
                        # unreachable. Defer only an unlinked missing literal;
                        # actual linked errors and any active read still reject.
                        if ((node['id'],pin['id']) in sources
                                or str(exc)!='MODULE_EVAL_INPUT_VALUE_MISSING:'+pin['name']):
                            raise
                        child_parameters[pin['name']]=UnresolvedCallInput(pin['name'],
                            'MODULE_EVAL_INPUT_VALUE_MISSING','UNLINKED_FORMAL_INPUT')
            # Module is a per-function alias, not a globally shared namespace.
            # Exact call instance fields enter the generated Assignment body.
            name = node.get("function_display_name")
            current = child_parameters.get("InputMap")
            if isinstance(name, str) and isinstance(current, dict):
                current = {field: value for field, value in current.items()
                           if not field.startswith("Module.")}
                for field, value in list(current.items()):
                    if field.startswith(name + "."):
                        current["Module." + field[len(name) + 1:]] = value
                child_parameters["InputMap"] = current
                child_parameters = {key: value for key, value in child_parameters.items()
                                    if not key.startswith("Module.")}
            child_switches = binding.get("switches")
            if child_switches is None:
                child_switches = resolve_callsite_static_switches(child,
                    {"function_script": identity, "selected_script_version": selected, "input_pins": inputs},
                    child.get("source_enum_root"))
                if compiler_context is not None:
                    child_switches.update(resolve_compiler_static_switches(child, **compiler_context))
            try:
                result = evaluate_graph(child, child_parameters,
                                        switches=child_switches,
                                        intrinsics=intrinsics, function_graphs=function_graphs,
                                        _call_stack=(*_call_stack, identity), compiler_context=compiler_context)
            except ValueError as exc:
                exc.add_note('SOURCE_FUNCTION_BOUNDARY=' + str(identity) + '|' + str(selected))
                raise
            child_outputs = [p for n in child["nodes"] if n["kind"] == "NiagaraNodeOutput"
                             for p in n["pins"] if p["direction"] == "input"]
            for pin in outputs:
                if (len(child_outputs) == 1 and child_outputs[0]["name"] == "OutputMap"
                        and pin["name"] == "OutputMap"):
                    if isinstance(name, str) and isinstance(current, dict):
                        result = {(name + "." + field[len("Module."):]
                                   if field.startswith("Module.") else field): value
                                  for field, value in result.items()}
                        parent_map = input_value(node, next(p for p in inputs if p["name"] == "InputMap"))
                        result.update({field: value for field, value in parent_map.items()
                                       if field.startswith("Module.")})
                    values[node["id"], pin["id"]] = result
                    continue
                if pin["name"] not in result:
                    raise ValueError("MODULE_EVAL_FUNCTION_OUTPUT_MISSING:" + pin["name"])
                values[node["id"], pin["id"]] = result[pin["name"]]
        elif kind == "NiagaraNodeParameterMapSet":
            source_pin = next((pin for pin in inputs if pin["name"] == "Source"), None)
            if source_pin is None or len(outputs) != 1 or outputs[0]["name"] != "Dest":
                raise ValueError("MODULE_EVAL_MAP_SET_SIGNATURE_UNSUPPORTED")
            current = input_value(node, source_pin)
            if not isinstance(current, dict):
                raise ValueError("MODULE_EVAL_MAP_INPUT_INVALID")
            result = dict(current)
            for pin in inputs:
                if pin is not source_pin and pin["name"] != "None":
                    result[pin["name"]] = input_value(node, pin)
            values[node["id"], outputs[0]["id"]] = result
        elif kind == "NiagaraNodeReroute":
            if len(inputs) != 1 or len(outputs) != 1:
                raise ValueError("MODULE_EVAL_REROUTE_SIGNATURE_UNSUPPORTED")
            values[node["id"], outputs[0]["id"]] = input_value(node, inputs[0])
        elif kind == "NiagaraNodeConvert":
            for target, converted in _convert_outputs(node, inputs, outputs, input_value):
                values[node["id"], target["id"]] = converted
        elif kind == "NiagaraNodeSelect":
            if any(pin.get('name') == 'Selector' and pin.get('type', {}).get('object') == '/Script/Niagara.NiagaraInt32'
                   for pin in inputs):
                for output_pin, selected in _integer_select_outputs(node, inputs, outputs, input_value):
                    values[node['id'], output_pin['id']] = selected
                continue
            if not outputs or len(inputs) != 2 * len(outputs) + 1:
                raise ValueError("MODULE_EVAL_SELECT_SIGNATURE_UNSUPPORTED")
            selector = next((pin for pin in inputs if pin["name"] == "Selector"), None)
            if selector is None or selector.get("type", {}).get("object") != "/Script/Niagara.NiagaraBool":
                raise ValueError("MODULE_EVAL_SELECT_SELECTOR_UNSUPPORTED")
            condition = input_value(node, selector)
            from .birth_program import Ref
            if isinstance(condition, Ref):
                for output_pin in outputs:
                    branches = []
                    for suffix in (" if True", " if False"):
                        branch = [pin for pin in inputs if pin["name"] == output_pin["name"] + suffix]
                        if len(branch) != 1 or branch[0].get("type") != output_pin.get("type"):
                            raise ValueError("MODULE_EVAL_SELECT_BRANCH_UNSUPPORTED")
                        branches.append(input_value(node, branch[0]))
                    values[node["id"], output_pin["id"]] = condition.builder.select(condition, *branches)
                continue
            if type(condition) is not bool:
                raise ValueError("MODULE_EVAL_SELECT_CONDITION_NOT_BOOL")
            suffix = " if True" if condition else " if False"
            for output_pin in outputs:
                branch = [pin for pin in inputs
                          if pin["name"] == output_pin["name"] + suffix]
                if len(branch) != 1 or branch[0].get("type") != output_pin.get("type"):
                    raise ValueError("MODULE_EVAL_SELECT_BRANCH_UNSUPPORTED")
                values[node["id"], output_pin["id"]] = input_value(node, branch[0])
        elif kind == "NiagaraNodeOutputTag":
            # UE5.0 UNiagaraNodeOutputTag::Compile writes compiler tags for
            # non-map inputs and passes its single parameter-map input through.
            # Tags are not physical particle fields in this host evaluator.
            map_type = "/Script/Niagara.NiagaraParameterMap"
            map_inputs = [pin for pin in inputs if pin.get("type", {}).get("object") == map_type]
            if len(map_inputs) != 1 or len(outputs) != 1 \
                    or outputs[0].get("type", {}).get("object") != map_type:
                raise ValueError("MODULE_EVAL_OUTPUT_TAG_SIGNATURE_UNSUPPORTED")
            for pin in inputs:
                if pin is not map_inputs[0]:
                    input_value(node, pin)
            values[node["id"], outputs[0]["id"]] = input_value(node, map_inputs[0])
        elif kind in ("NiagaraNodeStaticSwitch", "NiagaraNodeUsageSelector", "NiagaraNodeSimTargetSelector"):
            suffix = _switch_suffix(node, switches)
            if not outputs:
                raise ValueError("MODULE_EVAL_SWITCH_OUTPUT_UNSUPPORTED")
            for output_pin in outputs:
                branch = [pin for pin in inputs
                          if pin["name"] == output_pin["name"] + suffix]
                if len(branch) != 1:
                    raise ValueError("MODULE_EVAL_SWITCH_BRANCH_UNSUPPORTED")
                values[node["id"], output_pin["id"]] = input_value(node, branch[0])
        elif kind == "NiagaraNodeIf":
            condition_pin, paths = _if_paths(node, inputs, outputs)
            condition = input_value(node, condition_pin)
            from .birth_program import Ref
            if isinstance(condition, Ref):
                for true_pin, false_pin, output_pin in paths:
                    values[node["id"], output_pin["id"]] = condition.builder.select(
                        condition, input_value(node, true_pin), input_value(node, false_pin))
                continue
            if type(condition) is not bool:
                raise ValueError("MODULE_EVAL_IF_CONDITION_NOT_BOOL")
            for true_pin, false_pin, output_pin in paths:
                values[node["id"], output_pin["id"]] = input_value(
                    node, true_pin if condition else false_pin)
        elif kind == "NiagaraNodeOutput":
            if not inputs or output is not None:
                raise ValueError("MODULE_EVAL_OUTPUT_SIGNATURE_UNSUPPORTED")
            if len(inputs) == 1 and (inputs[0]["name"] == "OutputMap" or
                    inputs[0].get('type',{}).get('object')=='/Script/Niagara.NiagaraParameterMap'):
                output = input_value(node, inputs[0])
            else:
                output = {pin["name"]: input_value(node, pin) for pin in inputs}
        elif kind == "EdGraphNode_Comment":
            continue
        else:
            raise ValueError("MODULE_EVAL_NODE_UNSUPPORTED:" + str(kind) + ":" +
                             str(graph.get("source_identity")) + ":" + str(node.get("id")))
    if not isinstance(output, dict):
        raise ValueError("MODULE_EVAL_OUTPUT_MISSING")
    if omit_independent_fields is not None:
        for field in omit_independent_fields:
            output.pop(field, None)
    return output
