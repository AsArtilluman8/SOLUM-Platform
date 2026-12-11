"""Versioned, source-derived Niagara graph IR for later generic operator lowering.

This stage does not execute Niagara math. It certifies exact version/graph,
normalizes data dependencies, and makes missing operators measurable without
turning a module display name into a guessed SOLUM behavior.
"""

from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import tempfile

from .contracts import _decoded_values, _niagara_pin_contract, export_niagara_contract
from .module_sources import _sha256, _package_path


def _source_position_vector_pair(left,right):
    """Legacy UE5.1 parameter-map compatibility,not an editor connection rule.
    HlslTranslator.cpp6422-6433 permits this pair (optionally warning);both
    are simulation float3. No world/local or centimetre/metre transform.
    """
    position='/Script/Niagara.NiagaraPosition'
    vectors={'/Script/CoreUObject.Vector','/Script/CoreUObject.Vector3f','/Script/CoreUObject.Vector3d'}
    return left==position and right in vectors or right==position and left in vectors


def _source_instruction_has_effect(op):
    """Shared conservative boundary for slicing and multi-result duplication."""
    return(op in('Util::ExecIndex','FRAME_INPUT')or op.startswith(('Numeric::Rand','Numeric::SeededRand','RANDOM_','RAND_','Resource::'))or'Random'in op)


def reuse_source_policy_graphs(motion, candidates):
    """Join missing direct builtin graphs from existing, same-version caches.

    No decoding, source export, name-only version merge or runtime credit.
    Original builtin bytes must still match. Nested/execution completeness is
    deliberately left to the existing lowerer and its own causal diagnostics.
    """
    engine = motion.get("source_engine")
    if engine != "5.1.1-23901901 ++UE5+Release-5.1":
        raise ValueError("SOURCE_POLICY_REUSE_ENGINE_UNVERIFIED")
    graphs = motion.get("source_module_graphs", {})
    required = {str(call["function_script"]) + "|" + str(call.get("selected_script_version"))
                for stage in motion.get("stages", [])
                for call in stage.get("function_calls", [])
                if str(call.get("function_script", "")).startswith("/Niagara/")}
    direct_required = set(required)
    # Source-selected parent graphs can require another builtin absent from the
    # stage's direct call list. Reuse only their exact serialized identity/version.
    for graph in graphs.values():
        for node in graph.get("nodes", []):
            if isinstance(node, dict) and node.get("kind") in (
                    "NiagaraNodeFunctionCall", "NiagaraNodeAssignment") \
                    and str(node.get("function_script", "")).startswith("/Niagara/"):
                required.add(node["function_script"] + "|" + str(node.get("selected_script_version")))
    joined = {}
    candidates = [candidate for candidate in candidates
                  if candidate.get("source_engine") == engine]
    # A newly reused parent can introduce another exact-version builtin.
    # Keep the complete closure private until validation succeeds, including
    # failures discovered several levels down. Each key is examined once;
    # recursive/cyclic source references cannot spin this importer forever.
    examined = set()
    while required - examined:
        pending = required - examined
        examined.update(pending)
        for candidate in candidates:
            for key, graph in candidate.get("source_module_graphs", {}).items():
                if key not in pending or key in graphs:
                    continue
                identity, version = key.rsplit("|", 1)
                if (graph.get("schema") != "solum.niagara-versioned-graph-ir/v1"
                        or graph.get("status") != "STRUCTURAL_IR_ONLY"
                        or graph.get("source_identity") != identity
                        or (version != "None" and str(graph.get("selected_version")) != version)
                        or (version == "None" and graph.get("version_mode") !=
                            "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION")):
                    raise ValueError("SOURCE_POLICY_REUSE_GRAPH_IDENTITY_MISMATCH:" + key)
                enum_root = graph.get("source_enum_root")
                if not enum_root:
                    continue
                path = Path(enum_root).parent / (identity.split(".", 1)[0][len("/Niagara/"):] + ".uasset")
                if not path.is_file() or _sha256(path) != graph.get("source_sha256"):
                    raise ValueError("SOURCE_POLICY_REUSE_SOURCE_BYTES_MISMATCH:" + key)
                if key in joined and joined[key] != graph:
                    raise ValueError("SOURCE_POLICY_REUSE_GRAPH_COLLISION:" + key)
                joined[key] = graph
                for node in graph.get("nodes", []):
                    if isinstance(node, dict) and node.get("kind") in (
                            "NiagaraNodeFunctionCall", "NiagaraNodeAssignment") \
                            and str(node.get("function_script", "")).startswith("/Niagara/"):
                        required.add(node["function_script"] + "|" + str(node.get("selected_script_version")))
    # Validate the complete candidate batch before mutating the destination.
    for key, graph in joined.items():
        graphs[key] = copy.deepcopy(graph)
    if joined:
        motion["source_module_graphs"] = graphs
    return {"joined": sorted(joined), "remaining_direct_keys": sorted(direct_required-set(graphs)),
            "remaining_nested_keys": sorted((required-direct_required)-set(graphs)),
            "scope": "SOURCE_POLICY_REUSE_NOT_FULL_DEPENDENCY_CLOSURE",
            "runtime_admitted": False}


def compile_graph_contract(contract, identity, version):
    if contract.get("status") not in ("RAW_VERIFIED", "VERIFIED") \
            or contract.get("graph", {}).get("status") != "VERIFIED":
        raise ValueError("MODULE_SOURCE_GRAPH_NOT_VERIFIED")
    scripts = [row for row in contract.get("scripts", []) if row.get("object") == identity]
    if not scripts:
        # Cooked UE packages may serialize their own package FName as None.
        # The caller must have already verified the exact package path + SHA.
        asset_name = identity.rpartition(".")[2]
        scripts = [row for row in contract.get("scripts", [])
                   if isinstance(row.get("object"), str)
                   and row["object"].casefold() == ("None." + asset_name).casefold()]
    if len(scripts) != 1:
        raise ValueError("MODULE_SCRIPT_IDENTITY_NOT_UNIQUE")
    version_mode = "SERIALIZED_SELECTED"
    legacy=not version and not scripts[0].get('versions')
    if legacy:
        # UE5.1 UNiagaraScript::GetSource2303-2310 explicitly uses
        # Source_DEPRECATED before PostLoad when VersionData is empty.
        # Keep None/legacy provenance;do not invent a synthetic version GUID.
        link=scripts[0].get('source',{})
        owners=[r for r in contract.get('exports',[])if r.get('export_index')==link.get('export_index')
                and r.get('class')=='NiagaraScriptSource']
        if link.get('status')!='VERIFIED'or len(owners)!=1 or not isinstance(owners[0].get('object'),str):
            raise ValueError('MODULE_LEGACY_SOURCE_OWNER_UNVERIFIED')
        source=owners[0]['object'];version_mode='LEGACY_UNVERSIONED_NATIVE_SOURCE'
    elif not version:
        # UE5.0 FixupFunctionScriptVersion chooses the first available version
        # for an invalid selection on a versioned script, NOT necessarily the
        # exposed version. Without the source's versioning state/order, only a
        # single available graph is unambiguous for structural inspection.
        available = scripts[0].get("versions", [])
        if len(available) != 1:
            raise ValueError("MODULE_SELECTED_VERSION_MISSING_MULTIPLE_AVAILABLE")
        version = available[0].get("version", {}).get("guid")
        version_mode = "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION"
    if not version and not legacy:
        raise ValueError("MODULE_SELECTED_AND_EXPOSED_VERSION_MISSING")
    if not legacy:
        versions = [row for row in scripts[0].get("versions", [])
                    if row.get("version", {}).get("guid") == version]
        if len(versions) != 1:
            raise ValueError("MODULE_SELECTED_VERSION_NOT_FOUND")
        source = versions[0].get("source", {}).get("object")
    if not isinstance(source, str):
        raise ValueError("MODULE_VERSION_SOURCE_MISSING")
    # System scripts use SystemScriptGraph, not NiagaraGraph_N. Where the
    # exact source owner already resolves a unique graph, use that reference
    # rather than guessing its object name. It must still belong to this
    # selected version's source; another version's direct reference is invalid.
    direct=scripts[0].get('source',{})
    node_graph=direct.get('node_graph')
    if node_graph is not None and not isinstance(node_graph,dict):
        raise ValueError('MODULE_SOURCE_GRAPH_REFERENCE_INVALID')
    direct_graph=(node_graph or {}).get('object')
    if direct.get('status')=='VERIFIED' and direct.get('candidate_count')==1 \
            and isinstance(direct_graph,str) and direct_graph.startswith(source+'.'):
        graphs=[row for row in contract['graph'].get('graphs',[]) if row.get('graph')==direct_graph]
    else:
        graphs = [row for row in contract["graph"].get("graphs", [])
                  if isinstance(row.get("graph"), str) and row["graph"].startswith(source + ".NiagaraGraph_")]
    if len(graphs) != 1:
        raise ValueError("MODULE_VERSION_GRAPH_NOT_UNIQUE")
    graph = graphs[0]
    raw_nodes = graph.get("nodes", [])
    if not raw_nodes or len(raw_nodes) > 10000:
        raise ValueError("MODULE_GRAPH_NODE_BUDGET_OR_EMPTY")
    by_id = {}
    pins = {}
    for node in raw_nodes:
        index = node.get("export_index")
        if not isinstance(index, int) or index in by_id:
            raise ValueError("MODULE_GRAPH_NODE_ID_INVALID")
        by_id[index] = node
        for pin in node.get("pins", []):
            pin_id = pin.get("reference", {}).get("pin_id")
            key = (index, pin_id)
            if not pin_id or key in pins:
                raise ValueError("MODULE_GRAPH_PIN_ID_INVALID")
            pins[key] = pin
    edges = set()
    for row in graph.get("edges", []):
        left = (row.get("from_node"), row.get("from_pin_id"))
        right = (row.get("to_node"), row.get("to_pin_id"))
        a, b = pins.get(left), pins.get(right)
        if a is None or b is None or row.get("target_resolved") is not True:
            raise ValueError("MODULE_GRAPH_EDGE_UNRESOLVED")
        if a.get("direction") == "output" and b.get("direction") == "input":
            source_pin, target_pin = left, right
        elif a.get("direction") == "input" and b.get("direction") == "output":
            source_pin, target_pin = right, left
        else:
            raise ValueError("MODULE_GRAPH_EDGE_DIRECTION_INVALID")
        edges.add((*source_pin, *target_pin))
    parents = {index: set() for index in by_id}
    for source_node, _, target_node, _ in edges:
        parents[target_node].add(source_node)
    remaining, order = set(by_id), []
    while remaining:
        ready = sorted(index for index in remaining if not parents[index] & remaining)
        if not ready:
            raise ValueError("MODULE_GRAPH_CYCLE")
        order.extend(ready)
        remaining.difference_update(ready)
    kinds = Counter(node.get("class") for node in raw_nodes)
    math_ops = Counter(node.get("properties", {}).get("OpName") for node in raw_nodes
                       if node.get("class") == "NiagaraNodeOp")
    nodes = []
    for index in order:
        node = by_id[index]
        kind = node.get("class")
        properties = node.get("properties", {})
        pins_ir = []
        for pin in node.get("pins", []):
            contract_pin = _niagara_pin_contract(pin)
            pins_ir.append({"id": pin["reference"]["pin_id"],
                            "persistent_guid": contract_pin["persistent_guid"],
                            "name": contract_pin["name"],
                            "direction": contract_pin["direction"],
                            "type": contract_pin["type"],
                            "value_source": contract_pin["value_source"],
                            "literal": contract_pin["literal"],
                            "serialized_default": contract_pin["serialized_default"],
                            "autogenerated_default": contract_pin["autogenerated_default"],
                            "default_object": contract_pin["default_object"],
                            "parent_pin": contract_pin["parent_pin"]})
        # Preserve the source-authored semantic payload even when this compiler
        # cannot execute the node yet.  Convert's member connections, If/Select
        # pin GUID routing and CustomHlsl source are not recoverable from pins
        # alone.  Dropping them made a later Niagara-source implementation rely
        # on an effect's appearance instead of its exact serialized behavior.
        node_ir = {"id": index, "kind": kind, "pins": pins_ir,
                   "source_properties": properties}
        if kind == "NiagaraNodeParameterMapGet":
            mapping = properties.get("PinOutputToPinDefaultPersistentId")
            if mapping is not None:
                if (not isinstance(mapping, dict) or mapping.get("removed_count") != 0
                        or mapping.get("count") != len(mapping.get("entries", []))):
                    raise ValueError("MODULE_GRAPH_DEFAULT_PIN_MAP_INVALID")
                defaults = {}
                by_guid = {}
                for pin in pins_ir:
                    guid = pin.get("persistent_guid")
                    if guid and guid != "00000000-00000000-00000000-00000000":
                        if guid in by_guid:
                            raise ValueError("MODULE_GRAPH_DEFAULT_PIN_GUID_AMBIGUOUS")
                        by_guid[guid] = pin
                for entry in mapping["entries"]:
                    output_pin = by_guid.get(entry.get("key"))
                    default_pin = by_guid.get(entry.get("value"))
                    # UE GetDefaultPin searches by a *current output* GUID.
                    # Editor maps can retain obsolete entries from old pins;
                    # they are not reads and must not invent a default binding.
                    if output_pin is None:
                        continue
                    if (default_pin is None
                            or output_pin["direction"] != "output"
                            or default_pin["direction"] != "input"
                            or output_pin["type"] != default_pin["type"]
                            or output_pin["id"] in defaults
                            or default_pin["id"] in defaults.values()):
                        raise ValueError("MODULE_GRAPH_DEFAULT_PIN_MAP_UNRESOLVED")
                    defaults[output_pin["id"]] = default_pin["id"]
                node_ir["default_pin_bindings"] = defaults
        if kind == "NiagaraNodeOp":
            node_ir["op"] = properties.get("OpName")
        elif kind in ("NiagaraNodeFunctionCall", "NiagaraNodeAssignment"):
            function = properties.get("FunctionScript")
            node_ir["function_script"] = function.get("object") if isinstance(function, dict) else None
            node_ir["selected_script_version"] = properties.get("SelectedScriptVersion")
            node_ir["function_display_name"] = properties.get("FunctionDisplayName")
            signature = properties.get("Signature")
            signature_values = _decoded_values(signature) if isinstance(signature, dict) else {}
            node_ir["signature"] = {
                "name": signature_values.get("Name"),
                "member_function": signature_values.get("bMemberFunction")}
        elif kind == "NiagaraNodeStaticSwitch":
            node_ir["switch_parameter"] = properties.get("InputParameterName")
            node_ir["switch_properties"] = {
                key: properties[key] for key in (
                    "SwitchType", "StaticSwitchType", "SwitchConstant", "bSetByCompiler")
                if key in properties and isinstance(properties[key], (str, int, bool, type(None)))}
        nodes.append(node_ir)
    # Default bindings belong to the selected graph's script variables, not
    # to literal pin defaults. Retain their exact payload for source-authority
    # resolution; another version's variables must never enter this graph.
    variable_defaults = []
    for export in contract.get('exports', []):
        owner = export.get('object')
        if export.get('class') != 'NiagaraScriptVariable' or not isinstance(owner, str) \
                or owner.rpartition('.')[0] != graph['graph']:
            continue
        if export.get('truth_status') not in ('VERIFIED', 'RAW_VERIFIED'):
            raise ValueError('MODULE_SCRIPT_VARIABLE_SOURCE_UNVERIFIED')
        variable_defaults.append({
            'object': owner, 'export_index': export.get('export_index'),
            'truth_status': export['truth_status'],
            'properties': copy.deepcopy(export.get('properties', [])),
            'semantics': 'SOURCE_METADATA_ONLY_NOT_RESOLVED_DEFAULT_BINDING'})
    return {"schema": "solum.niagara-versioned-graph-ir/v1",
            "source_identity": identity, "selected_version": version,
            "version_mode": version_mode,
            "source_graph": graph["graph"],
            "script_variable_defaults": variable_defaults,
            "status": "STRUCTURAL_IR_ONLY", "executable": False,
            "node_count": len(nodes), "edge_count": len(edges),
            "node_kind_counts": dict(sorted(kinds.items())),
            "math_op_counts": dict(sorted(math_ops.items())),
            "nodes": nodes,
            "edges": [{"source_node": a, "source_pin": b, "target_node": c, "target_pin": d}
                      for a, b, c, d in sorted(edges)]}


def compile_pure_stage_function(graph, *, switches=None, enum_root=None, static_parameters=None,
                                formal_types=None, numeric_type=None, function_graphs=None,
                                compiler_context=None, output_name=None, external_bindings=None, _call_stack=()):
    """Lower a selected pure source graph to existing authored SSA functions.

    Cold graph routing only. Math is NOT evaluated here;the existing trusted
    C++ compiler owns operation/type admission and the GPU owns execution.
    No asset-name rules or default substitutions for unsupported source nodes.
    """
    from .module_eval import (_literal, _source_default_binding, _if_paths, _switch_suffix,
                             _PinSetSwitches, UnresolvedCallInput,
                             resolve_callsite_static_switches, resolve_compiler_static_switches,
                             _source_hlsl, _integer_select_outputs, _convert_outputs,
                             _constant_selector_value, resolve_source_map_binding,source_sim_target_suffix)
    if graph.get('schema')!='solum.niagara-versioned-graph-ir/v1' or graph.get('status')!='STRUCTURAL_IR_ONLY':
        raise ValueError('PURE_STAGE_SOURCE_GRAPH_REQUIRED')
    graph_key=(graph.get('source_identity'),graph.get('selected_version'))
    if graph_key in _call_stack or len(_call_stack)>=16:raise ValueError('PURE_STAGE_FUNCTION_CYCLE_OR_DEPTH')
    function_graphs=function_graphs or {}
    external_bindings=dict(external_bindings or {})
    if len(external_bindings)>64 or len({k.casefold()for k in external_bindings})!=len(external_bindings):
        raise ValueError('PURE_STAGE_EXTERNAL_BINDING_COUNT_OR_COLLISION')
    if len(function_graphs)>512:raise ValueError('PURE_STAGE_FUNCTION_LIBRARY_BUDGET')
    folded_keys=set()
    for key in function_graphs:
        folded=key.casefold()
        if folded in folded_keys:raise ValueError('PURE_STAGE_FUNCTION_CASE_COLLISION')
        folded_keys.add(folded)
    nodes={n['id']:n for n in graph['nodes']}
    if len(nodes)!=len(graph['nodes'])or not 0<len(nodes)<=512:raise ValueError('PURE_STAGE_NODE_BUDGET')
    pins={(n['id'],p['id']):p for n in graph['nodes']for p in n['pins']}
    formal_types=dict(formal_types or {})
    formal_pins={}
    for node in graph['nodes']:
        if node['kind']!='NiagaraNodeInput':continue
        props=node.get('source_properties',{});name=props.get('Input',{}).get('name')
        for pin in node['pins']:
            if pin['direction']=='output'and pin['type'].get('object')not in(None,'None','/Script/Niagara.NiagaraParameterMap'):
                # Pinned NiagaraNodeInput.cpp24-29:omitted Usage defaults to
                # Parameter. Never reclassify engine/attribute inputs as formals.
                if props.get('Usage','ENiagaraInputNodeUsage::Parameter')!='ENiagaraInputNodeUsage::Parameter':
                    continue # Only an ACTIVE read rejects the external input.
                if not isinstance(name,str)or not name:raise ValueError('PURE_STAGE_FORMAL_INPUT_NAME')
                formal_pins[id(pin)]=name
    if not set(formal_types)<=set(formal_pins.values()):raise ValueError('PURE_STAGE_UNKNOWN_FORMAL_SPECIALIZATION')
    static_parameters=dict(static_parameters or {})
    constant_map={p['name']:UnresolvedCallInput(p['name'],'PURE_STAGE_DYNAMIC_INPUT_IS_NOT_STATIC','DYNAMIC_MODULE_INPUT')
        for n in graph['nodes']if n['kind']=='NiagaraNodeParameterMapGet'
        for p in n['pins']if p['direction']=='output'and p['name'].startswith('Module.')}
    if not set(static_parameters)<=set(constant_map):raise ValueError('PURE_STAGE_UNKNOWN_STATIC_PARAMETER')
    constant_map.update(static_parameters)
    selected_switches=dict(switches or {})
    if compiler_context is not None and compiler_context.get('usage')not in(
            'ENiagaraScriptUsage::Function','ENiagaraScriptUsage::Module','ENiagaraScriptUsage::DynamicInput'):
        compiled_switches=resolve_compiler_static_switches(graph,**compiler_context)
        if any(k in selected_switches and selected_switches[k]!=v for k,v in compiled_switches.items()):
            raise ValueError('PURE_STAGE_COMPILER_SWITCH_CONFLICT')
        selected_switches.update(compiled_switches)
    resolved_switches=_PinSetSwitches(graph,{'InputMap':constant_map},selected_switches)
    incoming={}
    for edge in graph['edges']:
        key=(edge['target_node'],edge['target_pin']);value=(edge['source_node'],edge['source_pin'])
        if key not in pins or value not in pins or key in incoming:raise ValueError('PURE_STAGE_EDGE_UNRESOLVED')
        incoming[key]=value
    types={'/Script/Niagara.NiagaraFloat':('float',1),'/Script/Niagara.NiagaraInt32':('int',1),
        '/Script/Niagara.NiagaraBool':('bool',1),'/Script/CoreUObject.Vector2f':('float',2),
        '/Script/CoreUObject.Vector3f':('float',3),'/Script/CoreUObject.Vector4f':('float',4),
        '/Script/CoreUObject.LinearColor':('float',4),'/Script/CoreUObject.Quat4f':('float',4),
        '/Script/Niagara.NiagaraPosition':('position',3),'/Script/Niagara.NiagaraMatrix':('matrix',4)}
    # Pinned NiagaraTypes.h532-545:Simulation0,World1,Local2. _literal
    # already resolves the exact named values;do not infer enum pin ordinals
    # or apply this rule to arbitrary external/custom enums.
    types['/Script/Niagara.ENiagaraCoordinateSpace']=('int',1)
    # Pinned NiagaraTypes.h308-327: ordered int32 Index + AcquireTag.
    # This is an identity payload, NOT a generic numeric float2 and never an
    # array index claimed to remain stable across particle compaction.
    types['/Script/Niagara.NiagaraID']=('int',2)
    # UE5.1 NiagaraTypes.cpp FindNiagaraFriendlyTopLevelStruct588-620
    # explicitly maps these core LWC vector/quaternion structs to Niagara
    # float variants. Position stays nominal and is NOT in this conversion.
    for old,new in (('Vector2D','Vector2f'),('Vector2d','Vector2f'),
                    ('Vector','Vector3f'),('Vector3d','Vector3f'),
                    ('Vector4','Vector4f'),('Vector4d','Vector4f'),
                    ('Quat','Quat4f'),('Quat4d','Quat4f')):
        types['/Script/CoreUObject.'+old]=types['/Script/CoreUObject.'+new]
    def value_pin(pin):
        # Dynamic add widgets may carry a package object rather than None.
        # Source UNiagaraNode::IsAddPin identifies the schema subcategory;
        # it is never an arithmetic operand, even when object != None.
        return pin['type'].get('subcategory')!='DynamicAddPin'and pin['type'].get('object')not in(None,'None','/Script/Niagara.NiagaraParameterMap')
    enums={}
    def enum_type(pin):
        identity=pin['type'].get('object')
        if identity in enums:return enums[identity]
        if not isinstance(identity,str)or not identity.startswith('/Niagara/Enums/'):return None
        if enum_root is None:raise ValueError('PURE_STAGE_ENUM_ROOT_REQUIRED:'+identity)
        relative=identity[15:].split('.',1)[0]
        if not relative or '..'in Path(relative).parts:raise ValueError('PURE_STAGE_ENUM_PATH_INVALID')
        from .package import UnrealPackage
        from .properties import PropertyParser
        source=Path(enum_root)/(relative+'.uasset')
        with UnrealPackage(source)as package:
            candidates=[i for i,e in enumerate(package.exports,1)if e.object_name.display==source.stem and e.class_name in('Enum','UserDefinedEnum')]
            if len(candidates)!=1:raise ValueError('PURE_STAGE_ENUM_IDENTITY_UNVERIFIED')
            parser=PropertyParser(package);parsed=parser.parse_export(candidates[0]);decoded=parser.parse_enum_native(parsed)
        values={row['name'].rsplit('::',1)[-1]:row['value']for row in decoded['names']}
        if len(values)!=len(decoded['names'])or any(not -(2**31)<=v<2**31 for v in values.values()):raise ValueError('PURE_STAGE_ENUM_VALUE_UNSUPPORTED')
        enums[identity]=dict(values=values,source_file=str(source),source_sha256=_sha256(source),native_names_sha256=decoded['sha256'])
        maps=[r['value']for r in parsed.get('properties',[])if r.get('name')=='DisplayNameMap']
        if len(maps)==1 and not maps[0].get('removed_count'):
            rows=maps[0].get('entries',[])
            displays={r['key']:r['value'].get('source')for r in rows}
            if len(displays)==len(rows)and all(isinstance(v,str)and v for v in displays.values()):
                enums[identity]['visible_case_candidates']=[dict(name=r['name'].rsplit('::',1)[-1],value=r['value'],
                    label=displays.get(r['name'].rsplit('::',1)[-1]))for r in decoded['names'][:-1]]
        return enums[identity]
    def shape(pin):
        if pin['type'].get('object')=='/Script/Niagara.NiagaraNumeric':
            selected=formal_types.get(formal_pins.get(id(pin)))or numeric_type
            if not isinstance(selected,dict)or set(selected)!={'kind','width'}:raise ValueError('PURE_STAGE_GENERIC_FORMAL_TYPE_REQUIRED')
            kind,width=selected['kind'],selected['width']
            if not((kind=='float'and type(width)is int and 1<=width<=4)or(kind=='int'and width==1)or(kind=='position'and width==3)):
                raise ValueError('PURE_STAGE_GENERIC_FORMAL_TYPE_UNSUPPORTED')
            return kind,width
        result=types.get(pin['type'].get('object'))
        if result is None and enum_type(pin)is not None:result=('int',1)
        if result is None:raise ValueError('PURE_STAGE_PIN_TYPE_UNSUPPORTED:'+str(pin['type']))
        return result
    code=[];parameters=[];bindings=[];memo={};active=set();by_parameter={};dependencies=[]
    def external_argument(name,pin=None,required_shape=None):
        if name.casefold()=='engine.emitter.simulationposition':
            # Pinned HlslTranslator5484-5512:local constant zero;otherwise
            # the SAME external owner position. Never invent a default flag.
            local=(compiler_context or{}).get('local_space')
            if type(local)is not bool:raise ValueError('PURE_STAGE_SIMULATION_POSITION_SPACE_REQUIRED')
            actual=required_shape or shape(pin)
            if actual!=('position',3):raise ValueError('PURE_STAGE_SIMULATION_POSITION_TYPE')
            if local:
                if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
                code.append(dict(op='CONST',kind='position',width=3,args=[],values=[0.,0.,0.]))
                return len(code)-1
            return external_argument('Engine.Owner.Position',pin,required_shape=actual)
        matches=[(key,spec)for key,spec in external_bindings.items()if key.casefold()==name.casefold()]
        if len(matches)!=1:raise ValueError('PURE_STAGE_EXTERNAL_PROVIDER_REQUIRED:'+name)
        key,spec=matches[0];actual=required_shape or shape(pin)
        if not isinstance(spec,dict)or spec.get('kind')!=actual[0]or spec.get('width')!=actual[1]:
            raise ValueError('PURE_STAGE_EXTERNAL_PROVIDER_TYPE:'+name)
        state=set(spec)=={'kind','width','field'}
        intrinsic=set(spec)=={'kind','width','intrinsic'}
        if intrinsic and(spec['intrinsic']!='CURRENT_STEP_DELTA'or actual!=('float',1)):
            raise ValueError('PURE_STAGE_CONTEXT_INTRINSIC_CONTRACT:'+name)
        if state and(not isinstance(spec['field'],str)or not spec['field']):raise ValueError('PURE_STAGE_STATE_FIELD_CONTRACT:'+name)
        if not state and not intrinsic and(set(spec)!={'kind','width','keys','units'}or not isinstance(spec['keys'],list)or not spec['units']):
            raise ValueError('PURE_STAGE_EXTERNAL_PROVIDER_CONTRACT:'+name)
        expected=16 if actual[0]=='matrix'else actual[1]
        if not state and not intrinsic and(len(spec['keys'])!=expected or any(not isinstance(k,str)or not k for k in spec['keys'])):
            raise ValueError('PURE_STAGE_EXTERNAL_PROVIDER_KEYS:'+name)
        if key in by_parameter:
            index=by_parameter[key]
            if bindings[index].get('state'if state else'intrinsic'if intrinsic else'external')!=spec:raise ValueError('PURE_STAGE_EXTERNAL_PROVIDER_CONFLICT')
            return next(i for i,c in enumerate(code)if c['op']=='ARG'and c['parameter']==index)
        index=len(parameters);parameters.append(dict(kind=actual[0],width=actual[1]));by_parameter[key]=index
        binding=dict(name=key,parameter=index,kind=actual[0],width=actual[1],required=True)
        binding['state'if state else'intrinsic'if intrinsic else'external']=spec;bindings.append(binding)
        if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
        code.append(dict(op='ARG',kind=actual[0],width=actual[1],args=[],parameter=index));return len(code)-1
    def emit(op,pin,args=(),**extra):
        if pin['type'].get('object')=='/Script/Niagara.NiagaraNumeric'and op not in('ARG','CONST'):
            # Resolve generic source op output from connected typed SSA values,
            # UE Largest policy. Never treat Numeric as float by default.
            values=[code[a]for a in args]
            if not values or any(v['kind']not in('float','int','position')or(v['kind']=='int'and v['width']!=1)for v in values):
                raise ValueError('PURE_STAGE_GENERIC_NUMERIC_INPUT_UNRESOLVED')
            kind='position'if any(v['kind']=='position'for v in values)else'float'if any(v['kind']=='float'for v in values)else'int'
            width=max(v['width']for v in values)
            if any(v['width']not in(1,width)for v in values):raise ValueError('PURE_STAGE_GENERIC_NUMERIC_WIDTH')
            # Pinned UE5.1 NiagaraEditorCommon.cpp1047/1060/1083:
            # these operations use Scalar,not the default Largest policy.
            # GetNumericOutputType(Scalar) preserves float/int scalar kind.
            if op in('Numeric::Noise','Numeric::Dot','Numeric::Length'):width=1
            positions=sum(v['kind']=='position'for v in values)
            if op=='Numeric::Add'and positions>1:raise ValueError('PURE_STAGE_SOURCE_ADD_TWO_POSITIONS')
            if op=='Numeric::Subtract'and positions>1:
                if positions!=2:raise ValueError('PURE_STAGE_SOURCE_SUBTRACT_POSITION_COUNT')
                kind,width='float',3
        else:kind,width=shape(pin)
        index=len(code)
        if index>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
        code.append(dict(op=op,kind=kind,width=width,args=list(args),**extra));return index
    def literal_value(pin):
        enum=enum_type(pin)
        if enum is None:
            value=_literal(pin)
            # Host source semantics carry matrix rows;the canonical native
            # authored literal uses16row-major scalars. Preserve row order.
            if pin['type'].get('object')=='/Script/Niagara.NiagaraMatrix'and isinstance(value,(tuple,list))and len(value)==4:
                if not all(isinstance(row,(tuple,list))and len(row)==4 for row in value):raise ValueError('PURE_STAGE_MATRIX_LITERAL_ROWS')
                return tuple(component for row in value for component in row)
            return value
        value=enum['values'].get(pin.get('literal'))
        if value is None:raise ValueError('PURE_STAGE_ENUM_LITERAL_UNKNOWN')
        return value
    def literal(pin):
        value=literal_value(pin);kind,width=shape(pin)
        values=list(value)if isinstance(value,(tuple,list))else[value]
        if len(values)!=(16 if kind=='matrix'else width):raise ValueError('PURE_STAGE_LITERAL_SHAPE')
        return emit('CONST',pin,values=values)
    def input_value(key):
        if key in incoming:return output_value(incoming[key])
        try:return literal(pins[key])
        except ValueError as error:
            pin=pins[key]
            if str(error)!='MODULE_EVAL_INPUT_VALUE_MISSING:'+pin['name']:raise
            # A missing serialized literal is not zero. Retain a cold poison
            # until exact lane-demand analysis can prove it unreachable.
            # This never enters native/runtime SSA;live poison still rejects.
            kind,width=shape(pin)
            if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
            code.append(dict(op='UNAVAILABLE_SOURCE_INPUT',kind=kind,width=width,args=[],reason=str(error)))
            return len(code)-1
    def assign_value(register,destination,reason,*,numeric_return=False):
        # Same source HLSL float assignment rule at function returns,Map
        # writes and linked defaults. Never use a global nominal Position alias,
        # matrix reinterpretation or vector widening. Source function returns
        # additionally permit HLSL Int32 scalar -> float scalar/vector. This
        # is NOT permission to reinterpret conflicting ParameterMap metadata.
        actual=(code[register]['kind'],code[register]['width'])
        if actual==destination:return register
        if reason in('PURE_STAGE_LINKED_DEFAULT_TYPE_CONFLICT','PURE_STAGE_MAP_FIELD_TYPE_CONFLICT')and(
                actual,destination)in((('position',3),('float',3)),(('float',3),('position',3))):
            # UE5.1.1 HlslTranslator6576-6610 compiles the linked default and
            # assigns its chunk directly to the declared map variable. Both
            # types use simulation float3 (GetHlslDefaultForType9537). This
            # retained legacy edge is NOT a new editor connection or world
            # coordinate conversion (NiagaraSettings128 is strict for new
            # stack connections). Retain an explicit nominal boundary in SSA.
            if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
            code.append(dict(op='Position::ToSimulationVector'if destination[0]=='float'else'Position::FromSimulationVector',
                kind=destination[0],width=3,args=[register]))
            return len(code)-1
        if numeric_return and actual==('int',1)and destination[0]=='float':
            if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
            converted=len(code);code.append(dict(op='CAST',kind='float',width=1,args=[register]))
            register=converted;actual=('float',1)
            if actual==destination:return register
        if actual[0]!=destination[0]or destination[0]!='float':raise ValueError(reason)
        source_width,target_width=actual[1],destination[1]
        def append(op,width,args,**extra):
            if len(code)>=512:raise ValueError('PURE_STAGE_INSTRUCTION_BUDGET')
            r=len(code);code.append(dict(op=op,kind='float',width=width,args=list(args),**extra));return r
        if source_width==1 and target_width in(2,3,4):return append('PACK',target_width,[register]*target_width)
        if 1<=target_width<source_width<=4:
            parts=[append('COMPONENT',1,[register],component=i)for i in range(target_width)]
            return parts[0]if target_width==1 else append('PACK',target_width,parts)
        raise ValueError(reason)
    def import_symbolic_helper(node,inputs,outputs,selected):
        # Reuse the source-certified HLSL/Select recognizers and their bounded
        # SYMBOLIC builder. Only emitted SSA is imported;no particles/math are
        # evaluated on the host and no new runtime VM is introduced.
        if node['kind']in('NiagaraNodeCustomHlsl','NiagaraNodeConvert','NiagaraNodeFunctionCall'):
            from .source_math_kernels import lower_math_hlsl,lower_matrix_convert,lower_math_native
            def typed_emit(op,kind,width,args,**extra):
                if len(code)>=512:raise ValueError('PURE_STAGE_HELPER_INSTRUCTION_BUDGET')
                code.append(dict(op=op,kind=kind,width=width,args=list(args),**extra));return len(code)-1
            helper={'NiagaraNodeCustomHlsl':lower_math_hlsl,'NiagaraNodeConvert':lower_matrix_convert,
                'NiagaraNodeFunctionCall':lower_math_native}[node['kind']]
            extra={'sim_target':(compiler_context or{}).get('sim_target')}if node['kind']in('NiagaraNodeFunctionCall','NiagaraNodeCustomHlsl')else{}
            result=helper(node,inputs,outputs,selected,shape,
                lambda p:input_value((node['id'],p['id'])),typed_emit,**extra)
            if result is not None:return result
            if node['kind']=='NiagaraNodeFunctionCall':raise ValueError('PURE_STAGE_NATIVE_SIGNATURE_UNSUPPORTED')
        from .birth_program import Builder,Ref
        target=(compiler_context or {}).get('sim_target')
        if target is None:raise ValueError('PURE_STAGE_SYMBOLIC_HELPER_BACKEND_REQUIRED')
        builder=Builder(target,reuse_constants=True,reuse_expressions=True);arguments={};refs={}
        def symbolic_input(owner,p):
            key=p['id']
            if key not in refs:
                r=input_value((owner['id'],key));value=code[r]
                ref=builder.emit('ARG',width=value['width'],kind=value['kind'],parameter=len(arguments))
                arguments[ref.register]=r;refs[key]=ref
            return refs[key]
        if node['kind']=='NiagaraNodeCustomHlsl':
            if len(outputs)!=1 or outputs[0]['id']!=selected['id']:raise ValueError('PURE_STAGE_HLSL_OUTPUT_SIGNATURE')
            value=_source_hlsl(node,inputs,outputs,symbolic_input)
        else:
            helper=_convert_outputs if node['kind']=='NiagaraNodeConvert'else _integer_select_outputs
            enum_values=None
            if node['kind']=='NiagaraNodeSelect':
                selectors=[p for p in inputs if p['name']=='Selector']
                if len(selectors)==1 and selectors[0]['type'].get('object','').startswith('/Niagara/Enums/'):
                    data=enum_type(selectors[0]);cases=data.get('visible_case_candidates',[])
                    if not cases or any(not c['label']for c in cases)or len({c['label']for c in cases})!=len(cases):
                        raise ValueError('PURE_STAGE_ENUM_SELECT_VISIBILITY_UNVERIFIED')
                    # UE NodeSelect683-720 excludes terminal MAX and hidden
                    # values. Require the complete actual pin sequence to
                    # match every source display label;otherwise reject the
                    # visibility profile instead of inventing enum ordinals.
                    expected=[o['name']+' if '+c['label']for c in cases for o in outputs]+['Selector']
                    if[p['name']for p in inputs]!=expected:raise ValueError('PURE_STAGE_ENUM_SELECT_CASE_PINS_UNVERIFIED')
                    enum_values=[c['value']for c in cases]
            values=helper(node,inputs,outputs,symbolic_input,**({'enum_values':enum_values}if enum_values is not None else{}))
            matches=[value for output,value in values if output['id']==selected['id']]
            if len(matches)!=1:raise ValueError('PURE_STAGE_SELECT_OUTPUT_SIGNATURE')
            value=matches[0]
        if not isinstance(value,Ref):raise ValueError('PURE_STAGE_HELPER_MUST_RETAIN_SYMBOLIC_VALUE')
        remap={}
        for ordinal,item in enumerate(builder.instructions):
            if item['op']=='ARG':remap[ordinal]=arguments[ordinal];continue
            if len(code)>=512:raise ValueError('PURE_STAGE_HELPER_INSTRUCTION_BUDGET')
            linked=copy.deepcopy(item);linked['args']=[remap[a]for a in item['args']]
            remap[ordinal]=len(code);code.append(linked)
        r=remap[value.register]
        if (code[r]['kind'],code[r]['width'])!=shape(selected):raise ValueError('PURE_STAGE_HELPER_OUTPUT_TYPE')
        return r
    def output_value(key):
        if key in memo:return memo[key]
        if key in active:raise ValueError('PURE_STAGE_ACTIVE_CYCLE')
        active.add(key);node=nodes[key[0]];pin=pins[key];kind=node['kind']
        inputs=[p for p in node['pins']if p['direction']=='input'and value_pin(p)]
        if kind=='NiagaraNodeInput':
            name=formal_pins.get(id(pin))
            if name is None:raise ValueError('PURE_STAGE_FORMAL_INPUT_NOT_VALUE')
            type_kind,width=shape(pin)
            if name in by_parameter:
                parameter=by_parameter[name]
                if parameters[parameter]!=dict(kind=type_kind,width=width)or not bindings[parameter].get('required'):
                    raise ValueError('PURE_STAGE_FORMAL_PARAMETER_CONFLICT')
                result=next(i for i,c in enumerate(code)if c['op']=='ARG'and c['parameter']==parameter)
            else:
                parameter=len(parameters);parameters.append(dict(kind=type_kind,width=width));by_parameter[name]=parameter
                # Function callers supply formal values/defaults from their
                # own selected call pins. The untyped Variable bytes are NOT
                # guessed as zero/Float defaults here.
                bindings.append(dict(name=name,parameter=parameter,kind=type_kind,width=width,required=True))
                result=emit('ARG',pin,parameter=parameter)
        elif kind=='NiagaraNodeParameterMapGet':
            compiler_boolean={'emitter.localspace':'local_space','emitter.determinism':'determinism'}.get(pin['name'].casefold())
            if compiler_boolean is not None:
                # UE HlslTranslator.cpp5430-5447 resolves these named bools
                # from selected emitter compile defines,not live Map values.
                # Caller MUST provide the flag;absence is not impliedfalse.
                value=(compiler_context or{}).get(compiler_boolean)
                if type(value)is not bool:raise ValueError('PURE_STAGE_COMPILER_BOOLEAN_REQUIRED:'+compiler_boolean)
                if shape(pin)!=('bool',1):raise ValueError('PURE_STAGE_COMPILER_BOOLEAN_TYPE_REQUIRED')
                result=emit('CONST',pin,values=[value]);active.remove(key);memo[key]=result;return result
            map_inputs=[p for p in node['pins']if p['direction']=='input'and p.get('type',{}).get('object')=='/Script/Niagara.NiagaraParameterMap']
            if len(map_inputs)>1:raise ValueError('PURE_STAGE_MAP_INPUT_AMBIGUOUS')
            map_source=incoming.get((node['id'],map_inputs[0]['id']))if map_inputs else None
            if map_source is not None:
                route,producer,write=resolve_source_map_binding(nodes,incoming,*map_source,pin['name'],resolved_switches)
                if route=='write':
                    result=input_value((producer['id'],write['id']))
                    result=assign_value(result,shape(pin),'PURE_STAGE_MAP_FIELD_TYPE_CONFLICT')
                    active.remove(key);memo[key]=result;return result
            if not pin['name'].startswith('Module.'):
                if pin['name'].casefold()!='engine.emitter.simulationposition'and not any(k.casefold()==pin['name'].casefold()for k in external_bindings):
                    raise ValueError('PURE_STAGE_NONMODULE_CURRENT_INPUT:'+pin['name'])
                result=external_argument(pin['name'],pin);active.remove(key);memo[key]=result;return result
            if pin['name']in static_parameters:
                value=static_parameters[pin['name']];type_kind,width=shape(pin)
                values=list(value)if isinstance(value,(tuple,list))else[value]
                valid={'bool':lambda v:type(v)is bool,'int':lambda v:type(v)is int and -(2**31)<=v<2**31,
                       'float':lambda v:type(v)is float}
                if len(values)!=width or type_kind not in valid or not all(valid[type_kind](v)for v in values):raise ValueError('PURE_STAGE_STATIC_PARAMETER_TYPE')
                result=emit('CONST',pin,values=values);active.remove(key);memo[key]=result;return result
            binding=_source_default_binding(graph,pin)
            if binding:
                if binding.casefold()!='engine.emitter.simulationposition'and not any(k.casefold()==binding.casefold()for k in external_bindings):raise ValueError('PURE_STAGE_EXTERNAL_DEFAULT_BINDING:'+binding)
                result=external_argument(binding,pin);active.remove(key);memo[key]=result;return result
            default_id=node.get('default_pin_bindings',{}).get(pin['id'])
            if default_id is None:raise ValueError('PURE_STAGE_SOURCE_DEFAULT_PIN_MISSING')
            default=pins[(node['id'],default_id)]
            if (node['id'],default_id)in incoming:
                # An active source default graph is an expression,not a
                # missing literal or permission to read serialized UI text.
                result=input_value((node['id'],default_id))
                result=assign_value(result,shape(pin),'PURE_STAGE_LINKED_DEFAULT_TYPE_CONFLICT')
                active.remove(key);memo[key]=result;return result
            default_value=literal_value(default)
            type_kind,width=shape(pin)
            if pin['name']in by_parameter:
                prior=by_parameter[pin['name']]
                if parameters[prior]!=dict(kind=type_kind,width=width):raise ValueError('PURE_STAGE_PARAMETER_TYPE_CONFLICT')
                if bindings[prior]['default']!=default_value:raise ValueError('PURE_STAGE_PARAMETER_DEFAULT_CONFLICT')
                result=next(i for i,c in enumerate(code)if c['op']=='ARG'and c['parameter']==prior)
            else:
                parameter=len(parameters);parameters.append(dict(kind=type_kind,width=width))
                bindings.append(dict(name=pin['name'],parameter=parameter,default=default_value,kind=type_kind,width=width))
                by_parameter[pin['name']]=parameter;result=emit('ARG',pin,parameter=parameter)
        elif kind=='NiagaraNodeOp':
            outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
            if len(outputs)!=1 or outputs[0]['id']!=pin['id']:raise ValueError('PURE_STAGE_MULTI_OUTPUT_OP')
            static_int=node['op']in('Numeric::Add','Numeric::Subtract','Numeric::Mul','Numeric::Div','Numeric::OneMinus','Numeric::Negate')
            if static_int and all(p['type'].get('category')=='StaticType'for p in inputs+outputs):
                value=_constant_selector_value(graph,node['id'],pin['id'],{'InputMap':constant_map},resolved_switches)
                if type(value)is not int or shape(pin)!=('int',1):raise ValueError('PURE_STAGE_STATIC_INTEGER_RESULT_REQUIRED')
                result=emit('CONST',pin,values=[value])
            else:result=emit(node['op'],pin,[input_value((node['id'],p['id']))for p in inputs])
        elif kind=='NiagaraNodeFunctionCall':
            identity=node.get('function_script');version=node.get('selected_script_version')
            if identity is None and node.get('signature',{}).get('name')=='FastMatrixToQuaternion':
                outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
                result=import_symbolic_helper(node,inputs,outputs,pin)
                active.remove(key);memo[key]=result;return result
            binding=function_graphs.get(str(identity)+'|'+str(version))
            if binding is None and isinstance(identity,str):
                # Source FName equality is case-insensitive (NameTypes.h515,
                # IsEqual1368);never use fuzzy spelling or arbitrary versions.
                matches=[value for name,value in function_graphs.items()
                         if name.casefold()==(identity+'|'+str(version)).casefold()]
                if len(matches)>1:raise ValueError('PURE_STAGE_FUNCTION_CASE_COLLISION')
                if len(matches)==1:binding=matches[0]
            if binding is None:
                if version is None and any(k.startswith(str(identity)+'|')for k in function_graphs):
                    raise ValueError('PURE_STAGE_FUNCTION_VERSION_UNRESOLVED:'+str(identity))
                raise ValueError('PURE_STAGE_FUNCTION_SOURCE_MISSING:'+str(identity)+'|'+str(version))
            child=binding if binding.get('schema')=='solum.niagara-versioned-graph-ir/v1'else binding.get('graph')
            if not isinstance(child,dict)or str(child.get('source_identity')).casefold()!=str(identity).casefold():
                raise ValueError('PURE_STAGE_FUNCTION_IDENTITY_MISMATCH')
            if version is not None and child.get('selected_version')!=version:
                raise ValueError('PURE_STAGE_FUNCTION_VERSION_MISMATCH')
            if version is None and child.get('version_mode')not in(
                    'SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION','LEGACY_UNVERSIONED_NATIVE_SOURCE'):
                raise ValueError('PURE_STAGE_FUNCTION_VERSION_UNRESOLVED')
            # Match declared formal VARIABLE names,never node/pin order. A
            # generic source formal gets the actual caller register type.
            formal_names={n.get('source_properties',{}).get('Input',{}).get('name')for n in child['nodes']if n['kind']=='NiagaraNodeInput'}
            supplied={};child_types={}
            for parent_pin in inputs:
                if parent_pin['name']not in formal_names:continue
                if parent_pin['name']in supplied:raise ValueError('PURE_STAGE_FUNCTION_FORMAL_AMBIGUOUS')
                # Concrete formal VALUES are needed only if the selected
                # child output reads them. Eager reads demand missing values
                # from inactive branches/other outputs and can add otherwise
                # unused faulting instructions. Generic type inference still
                # resolves its actual caller register exactly as before.
                supplied[parent_pin['name']]=lambda p=parent_pin:input_value((node['id'],p['id']))
                if any(n['kind']=='NiagaraNodeInput'and n.get('source_properties',{}).get('Input',{}).get('name')==parent_pin['name']
                       and any(p['type'].get('object')=='/Script/Niagara.NiagaraNumeric'for p in n['pins'])for n in child['nodes']):
                    register=supplied[parent_pin['name']]();supplied[parent_pin['name']]=register
                    child_types[parent_pin['name']]={k:code[register][k]for k in('kind','width')}
            child_switches=dict(binding.get('switches')or resolve_callsite_static_switches(child,
                dict(function_script=identity,selected_script_version=version,input_pins=inputs),child.get('source_enum_root')or enum_root))
            # Source ordinary call defaults can be unreachable in a selected
            # branch;only parameters actually returned by the child are bound.
            child_numeric=numeric_type
            if child_types:
                values=list(child_types.values());width=max(v['width']for v in values)
                child_numeric=dict(kind='position'if any(v['kind']=='position'for v in values)else
                    'float'if any(v['kind']=='float'for v in values)else'int',width=width)
            lowered=compile_pure_stage_function(child,switches=child_switches,enum_root=child.get('source_enum_root')or enum_root,
                formal_types=child_types,numeric_type=child_numeric,function_graphs=function_graphs,
                compiler_context=compiler_context,output_name=pin['name'],external_bindings=external_bindings,_call_stack=(*_call_stack,graph_key))
            registers={};child_arguments={}
            for argument in lowered['bindings']:
                if 'external'in argument or'state'in argument or'intrinsic'in argument:
                    child_arguments[argument['parameter']]=external_argument(argument['name'],required_shape=(argument['kind'],argument['width']))
                    continue
                if argument['name']not in supplied:raise ValueError('PURE_STAGE_FUNCTION_FORMAL_BINDING_MISSING:'+argument['name'])
                r=supplied[argument['name']]
                if callable(r):r=r();supplied[argument['name']]=r
                if (code[r]['kind'],code[r]['width'])!=(argument['kind'],argument['width']):
                    raise ValueError('PURE_STAGE_FUNCTION_ARGUMENT_IMPLICIT_CAST_UNVERIFIED')
                child_arguments[argument['parameter']]=r
            # Cold static link into the SAME SSA. No runtime call stack,VM or
            # evaluator. All nested instructions retain their original order.
            for ordinal,item in enumerate(lowered['function']['instructions']):
                if item['op']=='ARG':registers[ordinal]=child_arguments[item['parameter']];continue
                if len(code)>=512:raise ValueError('PURE_STAGE_NESTED_INSTRUCTION_BUDGET')
                linked=copy.deepcopy(item);linked['args']=[registers[a]for a in item['args']]
                registers[ordinal]=len(code);code.append(linked)
            result=registers[lowered['function']['result']]
            if pin['type'].get('object')!='/Script/Niagara.NiagaraNumeric':
                result=assign_value(result,shape(pin),'PURE_STAGE_FUNCTION_OUTPUT_IMPLICIT_CAST_UNVERIFIED',numeric_return=True)
            dependencies.append(dict(source_identity=identity,selected_version=child['selected_version'],output=pin['name'],source_sha256=child.get('source_sha256')))
            dependencies.extend(lowered.get('source_function_dependencies',[]))
            for dependency_key,value in lowered.get('source_enum_dependencies',{}).items():
                if dependency_key in enums and enums[dependency_key]!=value:raise ValueError('PURE_STAGE_NESTED_ENUM_CONFLICT')
                enums[dependency_key]=value
        elif kind=='NiagaraNodeReroute'and len(inputs)==1:result=input_value((node['id'],inputs[0]['id']))
        elif kind in('NiagaraNodeCustomHlsl','NiagaraNodeConvert'):
            outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
            result=import_symbolic_helper(node,inputs,outputs,pin)
        elif kind=='NiagaraNodeSelect':
            outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
            selector=[p for p in inputs if p['name']=='Selector']
            if len(selector)!=1:raise ValueError('PURE_STAGE_SELECT_SELECTOR_SIGNATURE')
            if selector[0]['type'].get('object')in('/Script/Niagara.NiagaraInt32','/Script/Niagara.ENiagaraCoordinateSpace')or selector[0]['type'].get('object','').startswith('/Niagara/Enums/'):
                result=import_symbolic_helper(node,inputs,outputs,pin)
            else:
                if selector[0]['type'].get('object')!='/Script/Niagara.NiagaraBool'or len(inputs)!=2*len(outputs)+1:
                    raise ValueError('PURE_STAGE_SELECT_BOOL_SIGNATURE')
                branches=[]
                for suffix in (' if True',' if False'):
                    matching=[p for p in inputs if p['name']==pin['name']+suffix]
                    if len(matching)!=1 or shape(matching[0])!=shape(pin):raise ValueError('PURE_STAGE_SELECT_BRANCH_SIGNATURE')
                    branches.append(input_value((node['id'],matching[0]['id'])))
                result=emit('SELECT',pin,[input_value((node['id'],selector[0]['id'])),*branches])
        elif kind=='NiagaraNodeIf':
            outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
            condition,paths=_if_paths(node,inputs,outputs)
            matching=[(true,false)for true,false,output in paths if output['id']==pin['id']]
            if len(matching)!=1:raise ValueError('PURE_STAGE_IF_OUTPUT_UNRESOLVED')
            true,false=matching[0]
            if shape(true)!=shape(pin)or shape(false)!=shape(pin):raise ValueError('PURE_STAGE_IF_BRANCH_TYPE')
            result=emit('SELECT',pin,[input_value((node['id'],p['id']))for p in(condition,true,false)])
        elif kind=='NiagaraNodeSimTargetSelector':
            suffix=source_sim_target_suffix(compiler_context)
            outputs=[p for p in node['pins']if p['direction']=='output'and value_pin(p)]
            if len(inputs)!=2*len(outputs):raise ValueError('PURE_STAGE_SIM_TARGET_PIN_SIGNATURE')
            # Validate both alternatives, but traverse ONLY the selected one:
            # an unavailable CPU-only DI must not poison a GPU compilation.
            for output in outputs:
                for alternative in (' if CPU VM',' if GPU Shader'):
                    branch=[p for p in inputs if p['name']==output['name']+alternative]
                    if len(branch)!=1 or shape(branch[0])!=shape(output):
                        raise ValueError('PURE_STAGE_SIM_TARGET_BRANCH_SIGNATURE')
            branch=next(p for p in inputs if p['name']==pin['name']+suffix)
            result=input_value((node['id'],branch['id']))
        elif kind in('NiagaraNodeStaticSwitch','NiagaraNodeUsageSelector'):
            # Existing resolver supplies exact source case labels,not enum
            # array indices. Only selected cold branch enters native SSA.
            suffix=_switch_suffix(node,resolved_switches)
            branches=[p for p in inputs if p['name']==pin['name']+suffix]
            if len(branches)!=1 or shape(branches[0])!=shape(pin):raise ValueError('PURE_STAGE_STATIC_BRANCH_UNRESOLVED')
            result=input_value((node['id'],branches[0]['id']))
        else:raise ValueError('PURE_STAGE_NODE_NOT_LOWERED:'+kind)
        active.remove(key);memo[key]=result;return result
    outputs=[n for n in graph['nodes']if n['kind']=='NiagaraNodeOutput']
    if len(outputs)!=1:raise ValueError('PURE_STAGE_OUTPUT_NODE_COUNT')
    output_pins=[p for p in outputs[0]['pins']if p['direction']=='input'and value_pin(p)]
    if output_name is not None:output_pins=[p for p in output_pins if p['name']==output_name]
    if len(output_pins)!=1:raise ValueError('PURE_STAGE_OUTPUT_PIN_COUNT_OR_NAME')
    selected_output=output_pins[0];result=input_value((outputs[0]['id'],selected_output['id']))
    result_shape=(code[result]['kind'],code[result]['width'])
    if selected_output['type'].get('object')=='/Script/Niagara.NiagaraNumeric':
        # The function output inherits resolved numeric producer type. The
        # caller specialization applies to generic FORMALS/literals,not a
        # second cast of an already resolved vector result to that width.
        if result_shape[0]not in('float','int','position'):raise ValueError('PURE_STAGE_GENERIC_OUTPUT_NOT_NUMERIC')
    elif result_shape!=shape(selected_output):
        destination=shape(selected_output)
        result=assign_value(result,destination,'PURE_STAGE_OUTPUT_IMPLICIT_CAST_UNVERIFIED',numeric_return=True)
        result_shape=destination
    if any(n['op']=='UNAVAILABLE_SOURCE_INPUT'for n in code):
        # E.g. native FastMatrixToQuaternion only reads the upper3x3. A
        # serialized unconnected Row3 must not be guessed just to construct
        # then immediately project a matrix. Fold exact PACK/COMPONENT edges,
        # retain output dependencies,and reject every still-live unknown.
        aliases={};resolved=[]
        for index,node in enumerate(code):
            item=copy.deepcopy(node);item['args']=[aliases[a]for a in item['args']]
            if item['op']=='COMPONENT':
                parent=resolved[item['args'][0]];lane=item['component']
                if parent['op']=='PACK'and 0<=lane<len(parent['args']):
                    aliases[index]=parent['args'][lane];resolved.append(item);continue
            aliases[index]=index;resolved.append(item)
        result=aliases[result];live=set();pending=[result]
        while pending:
            index=pending.pop()
            if index in live:continue
            live.add(index);pending.extend(resolved[index]['args'])
        missing=[resolved[i]for i in sorted(live)if resolved[i]['op']=='UNAVAILABLE_SOURCE_INPUT']
        if missing:raise ValueError(missing[0]['reason'])
        if any(_source_instruction_has_effect(n['op'])for n in resolved):
            raise ValueError('PURE_STAGE_INACTIVE_INPUT_EFFECT_PROFILE_UNVERIFIED')
        remap={i:n for n,i in enumerate(sorted(live))}
        code=[dict(resolved[i],args=[remap[a]for a in resolved[i]['args']])for i in sorted(live)]
        result=remap[result]
    inactive_bindings=[]
    if not any(_source_instruction_has_effect(n['op'])for n in code):
        # A selected pure output must not retain dead native-frame providers
        # or default/caller obligations. This is source liveness,not a larger
        # uniform budget or guessed provider values. Keep effects untouched.
        aliases={};folded=[]
        for index,node in enumerate(code):
            item=dict(node,args=[aliases[a]for a in node['args']])
            if item['op']=='COMPONENT':
                parent=folded[item['args'][0]];lane=item['component']
                if parent['op']=='PACK'and 0<=lane<len(parent['args']):
                    aliases[index]=parent['args'][lane];folded.append(item);continue
            aliases[index]=index;folded.append(item)
        code=folded;result=aliases[result]
        live=set();pending=[result]
        while pending:
            index=pending.pop()
            if index in live:continue
            live.add(index);pending.extend(code[index]['args'])
        ordered=sorted(live);remap={old:new for new,old in enumerate(ordered)}
        used=sorted({code[i]['parameter']for i in ordered if code[i]['op']=='ARG'})
        parameter_map={old:new for new,old in enumerate(used)}
        compact=[]
        for i in ordered:
            item=dict(code[i],args=[remap[a]for a in code[i]['args']])
            if item['op']=='ARG':item['parameter']=parameter_map[item['parameter']]
            compact.append(item)
        code=compact;result=remap[result]
        parameters=[parameters[i]for i in used]
        inactive_bindings=[dict(b)for b in bindings if b['parameter']not in parameter_map]
        bindings=[dict(b,parameter=parameter_map[b['parameter']])for b in bindings if b['parameter']in parameter_map]
    lowered=dict(function=dict(parameters=parameters,instructions=code,result=result),bindings=bindings,
        result_type=dict(zip(('kind','width'),result_shape)),
        source_identity=graph['source_identity'],selected_version=graph['selected_version'],source_sha256=graph.get('source_sha256'),
        scope='PURE_SOURCE_TO_EXISTING_STAGE_SSA_NOT_EXECUTED')
    if enums:lowered['source_enum_dependencies']=enums
    if inactive_bindings:lowered['inactive_bindings']=inactive_bindings
    if dependencies:lowered['source_function_dependencies']=dependencies
    if any(node['kind']=='position'for node in code)or any(p['kind']=='position'for p in parameters):
        lowered['required_position_frame']='EXPLICIT_PROGRAMME_FRAME_NO_VECTOR_ALIAS'
    return lowered


def source_owner_frame_bindings():
    """Explicit existing owner adapter contract,not inferred values/defaults."""
    result={}
    for name in('SystemLocalToWorld','SystemWorldToLocal','SystemLocalToWorldNoScale','SystemWorldToLocalNoScale'):
        key='Engine.Owner.'+name
        result[key]=dict(kind='matrix',width=4,units='UE_ROW_VECTOR_CM_Z_UP',keys=[key+'.M'+str(r)+str(c)for r in range(4)for c in range(4)])
    result['Engine.Owner.Position']=dict(kind='position',width=3,units='UE_SIMULATION_CM_Z_UP',keys=['Engine.Owner.Position.'+axis for axis in'XYZ'])
    for axis in'XYZ':
        key='Engine.Owner.System'+axis+'Axis'
        result[key]=dict(kind='float',width=3,units='SCALAR',keys=[key+'.'+component for component in'XYZ'])
    result['Engine.DeltaTime']=dict(kind='float',width=1,intrinsic='CURRENT_STEP_DELTA')
    return result


def attach_native_curve_snapshots(document, native_curves):
    """Bind only actually referenced current native LUT receivers,atomically.

    Reuses the same imported lookup/binding contract. No curve resampling,
    runtime Python,receiver-name fallback,or replacement by a convenience
    four-key curve. Immutable values travel in the canonical source and are
    re-admitted by C++ on load;changing an override requires a new publication.
    """
    import math
    required={}
    bodies=list(document.get('functions',{}).values())+list(document.get('stages',{}).values())
    for body in bodies:
        for node in body.get('instructions',[]):
            if node.get('op')!='NATIVE_CURVE':continue
            receiver=node['curve_receiver'];sha=node['curve_source_sha256']
            if receiver in required and required[receiver]!=sha:raise ValueError('SOURCE_STAGE_CURVE_IDENTITY_CONFLICT')
            required[receiver]=sha
    if not required:return []
    resources=native_curves['lookup_resources'];selected={}
    for binding in native_curves['bindings']:
        receiver=binding['receiver']
        if receiver not in required:continue
        lookup=resources[binding['lookup_ref']]
        if receiver in selected and selected[receiver]!=lookup:raise ValueError('SOURCE_STAGE_CURVE_RECEIVER_CONFLICT')
        selected[receiver]=lookup
    if set(selected)!=set(required):raise ValueError('SOURCE_STAGE_CURRENT_CURVE_RECEIVER_UNAVAILABLE')
    tables=copy.deepcopy(document.get('native_curves',{}))
    for receiver,lookup in selected.items():
        if lookup['source_sha256']!=required[receiver]:raise ValueError('SOURCE_STAGE_CURVE_SOURCE_HASH_MISMATCH')
        intervals=lookup['intervals']
        if type(intervals)not in(int,float)or not math.isfinite(intervals)or intervals!=int(intervals):
            raise ValueError('SOURCE_STAGE_CURVE_INTERVAL_COUNT')
        spec={k:copy.deepcopy(lookup[k])for k in('channels','source_sha256','minimum','inverse','values')}
        spec['intervals']=int(intervals)
        if receiver in tables and tables[receiver]!=spec:raise ValueError('SOURCE_STAGE_CURVE_SNAPSHOT_CONFLICT')
        tables[receiver]=spec
    candidate=copy.deepcopy(document);candidate['native_curves']=tables
    document.clear();document.update(candidate)
    return sorted(selected)


def attach_source_stage_function(document, lowered, output_field, caller_fields=None, phases=('INITIALIZE','UPDATE'),
                                 _incoming_fields=None):
    """Cold source function -> SAME native authored document,atomically.

    Explicit providers become FRAME_INPUT reads,ordinary caller attributes
    become current-field reads. Missing required inputs never become defaults.
    No particle evaluation,asset-name switch or runtime Python dependency.
    """
    import copy,hashlib,json
    if lowered.get('scope')!='PURE_SOURCE_TO_EXISTING_STAGE_SSA_NOT_EXECUTED':raise ValueError('SOURCE_STAGE_LOWERED_CONTRACT_REQUIRED')
    if not phases or len(set(phases))!=len(phases)or any(p not in('INITIALIZE','UPDATE')for p in phases):raise ValueError('SOURCE_STAGE_PHASE_CONTRACT')
    candidate=copy.deepcopy(document);caller_fields=dict(caller_fields or {})
    body=lowered['function'];result=lowered['result_type']
    if lowered.get('required_position_frame')and'position_frame'not in candidate:raise ValueError('SOURCE_STAGE_POSITION_FRAME_REQUIRED')
    if output_field not in candidate['attributes']or any(candidate['attributes'][output_field].get(k)!=result[k]for k in('kind','width')):
        raise ValueError('SOURCE_STAGE_OUTPUT_ATTRIBUTE_TYPE')
    inactive=lowered.get('inactive_bindings',[])
    known={b['name']for b in [*lowered['bindings'],*inactive]}
    if not set(caller_fields)<=known:raise ValueError('SOURCE_STAGE_UNKNOWN_CALLER_FIELD')
    for binding in inactive:
        if binding['name']not in caller_fields:continue
        if any(k in binding for k in('external','intrinsic','state')):raise ValueError('SOURCE_STAGE_INACTIVE_PROVIDER_CALLER_OVERRIDE')
        attribute=candidate['attributes'].get(caller_fields[binding['name']],{})
        if attribute.get('kind')!=binding['kind']or attribute.get('width')!=binding['width']:
            raise ValueError('SOURCE_STAGE_INACTIVE_CALLER_ATTRIBUTE_TYPE')
    identity=lowered['source_identity']+'|'+str(lowered['selected_version'])+'|'+output_field+'|'+json.dumps(body,sort_keys=True,separators=(',',':'))
    function='Source_'+hashlib.sha256(identity.encode()).hexdigest()[:20]
    functions=candidate.setdefault('functions',{})
    if function in functions and functions[function]!=body:raise ValueError('SOURCE_STAGE_FUNCTION_IDENTITY_COLLISION')
    functions[function]=copy.deepcopy(body)
    for phase in phases:
        stage=candidate['stages'][phase];code=stage['instructions'];args=[]
        if output_field in stage['fields']and _incoming_fields is None:raise ValueError('SOURCE_STAGE_OUTPUT_ALREADY_WRITTEN')
        for binding in lowered['bindings']:
            kind,width=binding['kind'],binding['width'];node=dict(kind=kind,width=width,args=[])
            if 'intrinsic'in binding:
                if binding['name']in caller_fields:raise ValueError('SOURCE_STAGE_CONTEXT_CALLER_OVERRIDE')
                node.update(op=binding['intrinsic']['intrinsic'])
            elif 'state'in binding:
                field=binding['state']['field'];attribute=candidate['attributes'].get(field,{})
                if attribute.get('kind')!=kind or attribute.get('width')!=width:raise ValueError('SOURCE_STAGE_STATE_ATTRIBUTE_TYPE')
                if binding['name']in caller_fields:raise ValueError('SOURCE_STAGE_STATE_CALLER_OVERRIDE')
                node.update(op='CURRENT_PARTICLE_FIELD',source_field=field)
            elif 'external'in binding:
                if binding['name']in caller_fields:raise ValueError('SOURCE_STAGE_EXTERNAL_CALLER_OVERRIDE')
                key='External_'+hashlib.sha256(binding['name'].casefold().encode()).hexdigest()[:20]
                frames=candidate.setdefault('frame_inputs',{});spec=binding['external']
                if key in frames and frames[key]!=spec:raise ValueError('SOURCE_STAGE_EXTERNAL_BINDING_COLLISION')
                frames[key]=copy.deepcopy(spec);node.update(op='FRAME_INPUT',source_field=key)
            elif binding['name']in caller_fields:
                field=caller_fields[binding['name']];attribute=candidate['attributes'].get(field,{})
                if attribute.get('kind')!=kind or attribute.get('width')!=width:raise ValueError('SOURCE_STAGE_CALLER_ATTRIBUTE_TYPE')
                node.update(op='CURRENT_PARTICLE_FIELD',source_field=field)
            elif binding.get('required'):raise ValueError('SOURCE_STAGE_REQUIRED_CALLER_VALUE:'+binding['name'])
            else:
                value=binding['default'];values=list(value)if isinstance(value,(tuple,list))else[value]
                if len(values)!=(16 if kind=='matrix'else width):raise ValueError('SOURCE_STAGE_DEFAULT_WIDTH')
                node.update(op='CONST',values=values)
            if _incoming_fields is not None and node['op']=='CURRENT_PARTICLE_FIELD'and node['source_field']in _incoming_fields[phase]:
                register=_incoming_fields[phase][node['source_field']]
                if code[register]['kind']!=kind or code[register]['width']!=width:raise ValueError('SOURCE_STAGE_INCOMING_SSA_TYPE')
                args.append(register)
            else:args.append(len(code));code.append(node)
        stage['fields'][output_field]=len(code)
        code.append(dict(op='CALL',kind=result['kind'],width=result['width'],args=args,function=function))
    document.clear();document.update(candidate)
    return function


def attach_source_module_outputs(document, module, output_fields, caller_fields=None, phases=('INITIALIZE','UPDATE')):
    """Atomic ordered module composition through the existing stage SSA.

    All outputs read the same incoming map. A subsequent module sees the
    preceding module's complete values,not stale SSBO values or a partially
    committed sibling. Pure expressions only;effectful modules reject upstream.
    """
    import copy
    if module.get('status')!='SOURCE_MODULE_PURE_OUTPUTS_LOWERED_NOT_EXECUTED'or module.get('boundaries'):
        raise ValueError('SOURCE_MODULE_ALL_REQUESTED_OUTPUTS_REQUIRED')
    if set(output_fields)!=set(module['outputs'])or len(set(output_fields.values()))!=len(output_fields):
        raise ValueError('SOURCE_MODULE_OUTPUT_BINDINGS')
    candidate=copy.deepcopy(document)
    incoming={p:dict(candidate['stages'][p]['fields'])for p in phases}
    functions=[]
    for name,lower in module['outputs'].items():
        supplied={k:v for k,v in (caller_fields or {}).items()if k in{b['name']for b in lower['bindings']}}
        functions.append(attach_source_stage_function(candidate,lower,output_fields[name],supplied,phases,_incoming_fields=incoming))
    document.clear();document.update(candidate);return functions


def compile_source_module_outputs(graph, output_names, **context):
    """Lower requested terminal ParameterMap values,not serialized node order.

    One normalized value-output view reuses actual carrier snapshots/defaults/
    selected branches. Each result is pure SSA;published stage writes occur
    together in the existing C++ shader. Effectful/unknown chains must reject,
    never execute repeated random/event operations separately per output.
    """
    if not output_names or len(set(output_names))!=len(output_names)or len(output_names)>32:
        raise ValueError('SOURCE_MODULE_OUTPUT_NAMES')
    outputs=[n for n in graph['nodes']if n['kind']=='NiagaraNodeOutput']
    if len(outputs)!=1:raise ValueError('SOURCE_MODULE_OUTPUT_NODE')
    maps=[p for p in outputs[0]['pins']if p['direction']=='input'and p['type'].get('object')=='/Script/Niagara.NiagaraParameterMap']
    if len(maps)!=1:raise ValueError('SOURCE_MODULE_OUTPUT_MAP')
    incoming=[e for e in graph['edges']if e['target_node']==outputs[0]['id']and e['target_pin']==maps[0]['id']]
    if len(incoming)!=1:raise ValueError('SOURCE_MODULE_OUTPUT_MAP_EDGE')
    declared={}
    for node in graph['nodes']:
        if node['kind']not in('NiagaraNodeParameterMapSet','NiagaraNodeParameterMapGet'):continue
        for pin in node['pins']:
            if pin['name']not in output_names or pin['type'].get('object')in(None,'None','/Script/Niagara.NiagaraParameterMap'):continue
            if pin['name']in declared and declared[pin['name']]['type']!=pin['type']:
                previous=declared[pin['name']]['type'].get('object');current=pin['type'].get('object')
                if not _source_position_vector_pair(previous,current):raise ValueError('SOURCE_MODULE_FIELD_DECLARATION_CONFLICT')
                if previous=='/Script/Niagara.NiagaraPosition':continue
            declared[pin['name']]=pin
    if set(output_names)-set(declared):raise ValueError('SOURCE_MODULE_OUTPUT_FIELD_NOT_DECLARED')
    # All source nodes are immutable during lowering. Only the terminal output
    # and the new read view are owned here;copying every source property for
    # every requested field needlessly multiplies memory/time on the phone.
    out=dict(outputs[0],pins=[])
    normalized=dict(graph,nodes=[out if n['id']==out['id']else n for n in graph['nodes']])
    reader=max(n['id']for n in normalized['nodes'])+1
    carrier=dict(maps[0],id='Source',name='Source',direction='input')
    read_pins=[carrier];out['pins']=[]
    normalized['edges']=[e for e in normalized['edges']if e['target_node']!=out['id']]
    normalized['edges'].append(dict(source_node=incoming[0]['source_node'],source_pin=incoming[0]['source_pin'],target_node=reader,target_pin='Source'))
    for i,name in enumerate(output_names):
        pin=dict(declared[name],id='Read'+str(i),direction='output');read_pins.append(pin)
        destination=dict(pin,id='Result'+str(i),direction='input');out['pins'].append(destination)
        normalized['edges'].append(dict(source_node=reader,source_pin=pin['id'],target_node=out['id'],target_pin=destination['id']))
    normalized['nodes'].append(dict(id=reader,kind='NiagaraNodeParameterMapGet',pins=read_pins))
    results={};errors={}
    for name in output_names:
        try:
            lower=compile_pure_stage_function(normalized,output_name=name,**context)
            if any(_source_instruction_has_effect(i['op'])for i in lower['function']['instructions']):raise ValueError('SOURCE_MODULE_EFFECTFUL_MULTIRESULT_UNSUPPORTED')
            lower['source_module_output']=name;results[name]=lower
        except ValueError as error:errors[name]=str(error)
    return dict(status='SOURCE_MODULE_PURE_OUTPUTS_LOWERED_NOT_EXECUTED'if not errors else'SOURCE_MODULE_HAS_BOUNDARIES',
        outputs=results,boundaries=errors,source_identity=graph['source_identity'],selected_version=graph['selected_version'],
        scope='Explicit requested terminal values only;unrequested fields/side effects are not silently certified.')


def selected_system_stage_chain(graph, source_document, usage):
    """Exact original System map order and emitter-handle join, not execution.

    The shared System graph can hold both Spawn and Update. Follow the chosen
    Output backwards; never select by node number, DisplayName or file order.
    Disabled handles remain explicit evidence, not silently missing layers.
    """
    import re
    stage_types={'ENiagaraScriptUsage::SystemSpawnScript':'ENiagaraScriptUsage::EmitterSpawnScript',
                 'ENiagaraScriptUsage::SystemUpdateScript':'ENiagaraScriptUsage::EmitterUpdateScript'}
    source=source_document.get('source',{}); roots=source_document.get('systems',[])
    if usage not in stage_types or len(roots)!=1 or source.get('engine')!='5.1.1-23901901 ++UE5+Release-5.1' \
            or graph.get('schema')!='solum.niagara-versioned-graph-ir/v1' \
            or graph.get('source_sha256')!=source.get('sha256') \
            or not re.fullmatch('[0-9a-f]{64}',str(source.get('sha256'))):
        raise ValueError('SYSTEM_CHAIN_SOURCE_UNVERIFIED')
    root=roots[0];owner=root.get('object');suffix=usage.rsplit('::',1)[1]
    if not isinstance(owner,str) or not owner.startswith(source.get('package','')+'.') \
            or graph.get('source_identity')!=owner+'.'+suffix:
        raise ValueError('SYSTEM_CHAIN_STAGE_OWNER_MISMATCH')
    handles={}
    for handle in root.get('emitters',[]):
        key=str(handle.get('id','')).replace('-','').lower()
        if not re.fullmatch('[0-9a-f]{32}',key) or key in handles or type(handle.get('enabled')) is not bool:
            raise ValueError('SYSTEM_CHAIN_HANDLE_ID_OR_STATE_UNVERIFIED')
        emitter=(handle.get('emitter') or {}).get('object')
        if not isinstance(emitter,str) or not emitter.startswith(owner+'.'):
            raise ValueError('SYSTEM_CHAIN_HANDLE_OWNER_MISMATCH')
        handles[key]=handle
    if root.get('emitter_count')!=len(handles):
        raise ValueError('SYSTEM_CHAIN_HANDLE_COUNT_MISMATCH')
    nodes={n['id']:n for n in graph['nodes']}
    if len(nodes)!=len(graph['nodes']):raise ValueError('SYSTEM_CHAIN_DUPLICATE_NODE')
    outputs=[n for n in nodes.values() if n['kind']=='NiagaraNodeOutput'
             and n.get('source_properties',{}).get('ScriptType')==usage]
    if len(outputs)!=1:raise ValueError('SYSTEM_CHAIN_OUTPUT_NOT_UNIQUE')
    incoming={}
    for edge in graph['edges']:
        key=(edge['target_node'],edge['target_pin'])
        if key in incoming:raise ValueError('SYSTEM_CHAIN_AMBIGUOUS_EDGE')
        incoming[key]=(edge['source_node'],edge['source_pin'])
    current=outputs[0];seen=set();calls=[];called_handles=set()
    while current['kind']!='NiagaraNodeInput':
        if current['id'] in seen:raise ValueError('SYSTEM_CHAIN_CYCLE')
        seen.add(current['id']);kind=current['kind'];props=current.get('source_properties',{})
        if kind=='NiagaraNodeEmitter':
            key=str(props.get('EmitterHandleId','')).replace('-','').lower()
            if key not in handles or key in called_handles or props.get('ScriptType')!=stage_types[usage] \
                    or props.get('OwnerSystem',{}).get('object')!=owner:
                raise ValueError('SYSTEM_CHAIN_EMITTER_CALL_MISMATCH')
            called_handles.add(key);handle=handles[key]
            calls.append({'kind':'EMITTER','node_id':current['id'],'handle_id':key,
                'emitter':handle['emitter']['object'],'enabled':handle['enabled'],
                'version':handle.get('version'),'usage':stage_types[usage],
                'namespace_boundary':'REQUIRES_SOURCE_EMITTER_LOCAL_MODULE_TRANSIENT_ISOLATION'})
        elif kind=='NiagaraNodeFunctionCall':
            if not current.get('function_script'):raise ValueError('SYSTEM_CHAIN_FUNCTION_IDENTITY_MISSING')
            calls.append({'kind':'MODULE','node_id':current['id'],
                'function_script':current['function_script'],'selected_version':current.get('selected_script_version')})
        elif kind!='NiagaraNodeOutput':raise ValueError('SYSTEM_CHAIN_OPERATOR_UNASSESSED:'+kind)
        pins=[p for p in current['pins'] if p['direction']=='input'
              and (kind=='NiagaraNodeOutput' or p['name']=='InputMap')]
        if len(pins)!=1:raise ValueError('SYSTEM_CHAIN_INPUT_NOT_UNIQUE')
        origin=incoming.get((current['id'],pins[0]['id']))
        if not origin or origin[0] not in nodes:raise ValueError('SYSTEM_CHAIN_INPUT_UNBOUND')
        current=nodes[origin[0]]
        matches=[p for p in current['pins'] if p['id']==origin[1] and p['direction']=='output']
        if len(matches)!=1 or matches[0]['type'].get('object')!='/Script/Niagara.NiagaraParameterMap':
            raise ValueError('SYSTEM_CHAIN_PRODUCER_NOT_PARAMETER_MAP')
    if called_handles!=set(handles):raise ValueError('SYSTEM_CHAIN_HANDLE_COVERAGE_INCOMPLETE')
    return {'source_identity':graph['source_identity'],'source_sha256':source['sha256'],
            'usage':usage,'calls':list(reversed(calls)),
            'scope':'SOURCE_SELECTED_CHAIN_ONLY_NOT_RUNTIME_ADMISSION'}


def compile_module_source(path, identity, version, expected_sha256):
    if _sha256(path) != expected_sha256:
        raise ValueError("MODULE_SOURCE_HASH_CHANGED")
    contract = export_niagara_contract(path)
    if contract.get("source", {}).get("path") != str(path):
        raise ValueError("MODULE_SOURCE_PATH_MISMATCH")
    result = compile_graph_contract(contract, identity, version)
    result["source_sha256"] = expected_sha256
    return result


def _atomic_json(path, value):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=".module-graph-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, sort_keys=True, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(path)


def advance_module_graphs(inventory, output, decoder_fingerprint, max_new=2, *, source_contracts=None):
    """Compile at most N new exact graphs; cache successes AND causal failures.

    This remains structural IR only. It cannot turn HOST_ONLY material programs
    into a physical VFX effect or silently select a default Niagara version.
    """
    if inventory.get("schema") != "solum.niagara-module-sources/v1":
        raise ValueError("MODULE_GRAPH_INVENTORY_SCHEMA_INVALID")
    if not isinstance(max_new, int) or isinstance(max_new, bool) or not 0 <= max_new <= 64:
        raise ValueError("MODULE_GRAPH_BUDGET_INVALID")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    compiler_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows = sorted(inventory["functions"],
                  key=lambda row: (-row["call_count"], row["identity"],
                                   str(row["selected_script_version"])))
    states = []
    new_count = 0
    # Generated Assignment scripts share their owning package. Decode it once
    # per bounded batch, not once per function (often dozens in one effect).
    local_contracts = {}
    for row in rows:
        identity, version, source_sha = (row["identity"], row["selected_script_version"],
                                         row["source_sha256"])
        key = hashlib.sha256((identity + "|" + str(version)).encode()).hexdigest()[:24]
        artifact = output / (key + ".json")
        base = {"identity": identity, "selected_script_version": version,
                "source_sha256": source_sha, "decoder_fingerprint": decoder_fingerprint,
                "compiler_sha256": compiler_sha}
        if row["state"] != "PRESENT_HASHED_GRAPH_UNVERIFIED":
            states.append({**base, "state": "BLOCKED", "reason_code": row["reason_code"]})
            continue
        try:
            previous = json.loads(artifact.read_text())
        except (OSError, ValueError):
            previous = {}
        if (all(previous.get(name) == value for name, value in base.items())
                and previous.get("state") in ("STRUCTURAL_IR_READY", "BLOCKED")):
            states.append({**base, "state": previous["state"],
                           "reason_code": previous.get("reason_code"),
                           "artifact": str(artifact)})
            continue
        if new_count >= max_new:
            states.append({**base, "state": "PENDING", "reason_code": "MODULE_GRAPH_BUDGET_DEFERRED"})
            continue
        new_count += 1
        try:
            if row.get("source_scope") == "SAME_PACKAGE":
                source_path = Path(row["source_path"])
                local_key = (str(source_path), source_sha)
                if local_key not in local_contracts:
                    if _sha256(source_path) != source_sha:
                        raise ValueError("MODULE_SOURCE_HASH_CHANGED")
                    prepared = (source_contracts or {}).get(str(source_path))
                    if prepared is not None:
                        if (prepared.get("source", {}).get("path") != str(source_path) or
                                prepared.get("source", {}).get("sha256") != source_sha):
                            raise ValueError("MODULE_SOURCE_PREPARED_CONTRACT_MISMATCH")
                        local_contracts[local_key] = prepared
                    else:
                        local_contracts[local_key] = export_niagara_contract(source_path)
                graph = compile_graph_contract(local_contracts[local_key], identity, version)
                graph["source_sha256"] = source_sha
            else:
                graph = compile_module_source(Path(row["source_path"]), identity, version, source_sha)
            body = {**base, "state": "STRUCTURAL_IR_READY", "reason_code": None,
                    "graph": graph}
        except (OSError, KeyError, TypeError, ValueError) as exc:
            body = {**base, "state": "BLOCKED",
                    "reason_code": "MODULE_GRAPH_COMPILE_FAILED:" + str(exc)}
        _atomic_json(artifact, body)
        states.append({**base, "state": body["state"],
                       "reason_code": body["reason_code"], "artifact": str(artifact)})
    counts = Counter(row["state"] for row in states)
    result = {"schema": "solum.niagara-module-graph-progress/v1",
              "direct_function_count": len(states),
              "structural_ir_ready_count": counts["STRUCTURAL_IR_READY"],
              "blocked_count": counts["BLOCKED"], "pending_count": counts["PENDING"],
              "new_compile_attempts": new_count, "executable": False,
              "functions": states}
    _atomic_json(output / "index.json", result)
    return result


def attach_source_policy_graphs(motion, inventory, output, decoder_fingerprint, *, source_contracts=None):
    """Feed verified source bodies to existing adapters through the existing graph cache.

    Shared ParticleState/InitializeV2 roots and exact local Assignment bodies are compiled;
    this does not scan a catalogue or certify nested/physical module execution.
    """
    identities = {"/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState",
                  "/Niagara/Modules/Update/Color/Color.Color",
                  "/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve",
                  "/Niagara/Modules/Update/Material/DynamicMaterialParameters.DynamicMaterialParameters",
                  "/Niagara/Modules/Spawn/Location/SystemLocation.SystemLocation",
                  "/Niagara/Modules/Spawn/Orientation/V3/InitialMeshOrientation.InitialMeshOrientation",
                  "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"}
    assignment_identities = {call.get("function_script") for stage in motion.get("stages", [])
                            for call in stage.get("function_calls", [])
                            if call.get("node_class") == "NiagaraNodeAssignment"}
    linked_keys = {(row.get("source_function"), row.get("source_function_version"))
                   for stage in motion.get("stages", []) for row in stage.get("typed_assignments", [])
                   if row.get("source_kind") == "LINKED_FUNCTION_UNEXECUTED"}
    subset = {**inventory, "functions": [row for row in inventory["functions"]
                                        if row["identity"] in identities or
                                        (row["identity"], row["selected_script_version"]) in linked_keys or (
                                            row.get("source_scope") == "SAME_PACKAGE" and
                                            row["identity"] in assignment_identities)]}
    # Reuse the existing cache for a bounded transitive linked-input closure.
    # Initialize's scheduling/RNG closure is deliberately not certified here.
    by_key = {(r["identity"], r["selected_script_version"]): r for r in inventory["functions"]}
    mounts = {}
    for row in inventory["functions"]:
        if row.get("source_scope") != "SAME_PACKAGE" and row.get("source_path") and row["identity"].startswith("/Niagara/"):
            relative = Path(row["identity"].split(".", 1)[0][len("/Niagara/"):]).with_suffix(".uasset")
            path = Path(row["source_path"])
            if tuple(path.parts[-len(relative.parts):]) == relative.parts:
                root = path.parents[len(relative.parts) - 1]
                if "Niagara" in mounts and mounts["Niagara"] != root:
                    raise ValueError("SOURCE_POLICY_GRAPH_MOUNT_COLLISION")
                mounts["Niagara"] = root
    seen = set()
    states, total_attempts, graphs = [], 0, {}
    frontier = subset["functions"]
    for depth in range(16):
        progress = advance_module_graphs({**inventory, "functions": frontier}, output,
            decoder_fingerprint, max_new=max(0, 64 - total_attempts), source_contracts=source_contracts)
        total_attempts += progress["new_compile_attempts"]
        states.extend(progress["functions"])
        seen.update((r["identity"], r["selected_script_version"]) for r in frontier)
        children = set()
        for row in progress["functions"]:
            if row["state"] != "STRUCTURAL_IR_READY":
                continue
            # The selected Initialize root is a real producer, not merely a
            # binding root. Inventory its structural children, including
            # conditional branches; source presence is NOT proof that every
            # child is active or executable. Keep the existing depth/work
            # bounds and exact source/version checks below.
            body = json.loads(Path(row["artifact"]).read_text())["graph"]
            children.update((n.get("function_script"), n.get("selected_script_version"))
                            for n in body["nodes"] if n["kind"] in
                            ("NiagaraNodeFunctionCall", "NiagaraNodeAssignment") and n.get("function_script"))
        frontier = []
        for identity, version in sorted(children - seen, key=lambda x: (x[0], str(x[1]))):
            key = (identity, version)
            linked_keys.add(key)
            if key in by_key:
                child = by_key[key]
            else:
                path, reason = _package_path(identity, None, mounts)
                child = {"identity": identity, "selected_script_version": version, "call_count": 1,
                    "source_path": str(path) if path else None, "source_sha256": _sha256(path) if path else None,
                    "source_scope": "MOUNT_PACKAGE", "state": "PRESENT_HASHED_GRAPH_UNVERIFIED" if path else "BLOCKED",
                    "reason_code": reason or "MODULE_GRAPH_NOT_LOWERED"}
                by_key[key] = child
            frontier.append(child)
            subset["functions"].append(child)
        if not frontier:
            break
    if frontier:
        states.extend({"identity": r["identity"], "selected_script_version": r["selected_script_version"],
                       "state": "PENDING", "reason_code": "MODULE_GRAPH_CLOSURE_DEPTH_DEFERRED"} for r in frontier)
    counts = Counter(row["state"] for row in states)
    progress = {"schema": "solum.niagara-module-graph-progress/v1", "direct_function_count": len(states),
                "structural_ir_ready_count": counts["STRUCTURAL_IR_READY"], "blocked_count": counts["BLOCKED"],
                "pending_count": counts["PENDING"], "new_compile_attempts": total_attempts,
                "executable": False, "functions": states}
    _atomic_json(Path(output) / "index.json", progress)
    for row in progress["functions"]:
        if row["state"] != "STRUCTURAL_IR_READY":
            continue
        artifact = json.loads(Path(row["artifact"]).read_text())
        for field in ("identity", "selected_script_version", "source_sha256",
                      "decoder_fingerprint", "compiler_sha256", "state"):
            if artifact.get(field) != row.get(field):
                raise ValueError("SOURCE_POLICY_GRAPH_RECEIPT_MISMATCH:" + field)
        graph = artifact["graph"]
        version_matches = graph.get("selected_version") == row["selected_script_version"] \
            if row["selected_script_version"] is not None else graph.get("version_mode") == \
            "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION"
        if (graph.get("source_identity") != row["identity"]
                or not version_matches
                or graph.get("source_sha256") != row["source_sha256"]):
            raise ValueError("SOURCE_POLICY_GRAPH_IDENTITY_MISMATCH")
        source = next(item for item in subset["functions"] if
                      (item["identity"], item["selected_script_version"]) ==
                      (row["identity"], row["selected_script_version"]))
        if source.get("source_scope") != "SAME_PACKAGE" and row["identity"].startswith("/Niagara/"):
            relative = Path(row["identity"].split(".", 1)[0][len("/Niagara/"):]).with_suffix(".uasset")
            path = Path(source["source_path"])
            if tuple(path.parts[-len(relative.parts):]) != relative.parts:
                raise ValueError("SOURCE_POLICY_GRAPH_MOUNT_PATH_MISMATCH")
            graph["source_enum_root"] = str(path.parents[len(relative.parts) - 1] / "Enums")
        graphs[row["identity"] + "|" + str(row["selected_script_version"])] = graph
    motion["source_module_graphs"] = graphs
    return progress
