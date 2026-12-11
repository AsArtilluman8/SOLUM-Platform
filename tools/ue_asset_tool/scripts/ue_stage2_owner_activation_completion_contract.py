#!/usr/bin/env python3
"""Dry-only owner activation evidence, explicitly not complete actor certification.

Resolve supplement-cache provenance, join authored component properties and typed
Blueprint topology to ORIGINAL exports, and retain every independently unresolved
owner dependency. No ledger mutation, graph execution or invented owner values.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

import ue_source_behavior_cache as cache_tool

COMMIT = cache_tool.UE_COMMIT
VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
SUPPLEMENT_SHA = "dd3b9b08479400787e55873872b0663b4910a8e7e368c2da858b71e130888c4a"
EXPORT_SHA = "ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613"
SOURCES = {
    "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraComponent.cpp": "30f0e4b362e17faac57325405bd5478b7a5c4b78fae1085338b982a248156767",
    "Engine/Source/Runtime/Engine/Private/KismetSystemLibrary.cpp": "521508d855ddf72f29a365bfd6d79b8d080a16f140faf8e1be3335bb8130200c",
    "Engine/Source/Runtime/Engine/Public/DelayAction.h": "5d0a0163a6b8f294254332302e87bf8df8c44b9592fb39f93866592a2fdabe21",
    "Engine/Source/Runtime/Engine/Private/Timeline.cpp": "9b0d5f75d6de486548a869919d971e41ab8ce7d92aa706efa12f701bdd5e2a7d",
    "Engine/Source/Runtime/Engine/Private/SCS_Node.cpp": "008e458a134512cbbcd2a4df66de6492f50f7a735ef42df4679ad61788c283df",
    "Engine/Source/Runtime/Engine/Private/SimpleConstructionScript.cpp": "ef0c550f9408847b1f96172e88b233b2580c3cf8f956c81d12ee1ac2804c3139",
}
COMPILER_SOURCES = {
    'Engine/Source/Editor/KismetCompiler/Private/KismetCompiler.cpp':
        'c6c3f669772a921a3f278821de976400136c441343e3aaff1cda5428f1edb97a',
    'Engine/Source/Editor/BlueprintGraph/Private/K2Node_CallFunction.cpp':
        'b814317391fc93dc361e301a41979e40142f88d46bfbb250db9c6268a9e70eae',
    'Engine/Source/Editor/BlueprintGraph/Private/K2Node_FunctionEntry.cpp':
        'ae10600bdfc511b98b97604e301b3dc8d4241dbf1a32125c55ee6fc647ecbe69',
    'Engine/Source/Editor/BlueprintGraph/Private/K2Node_CallMaterialParameterCollectionFunction.cpp':
        '3448aed404cf5c8141a4c93a626d1ed38d634c007c560dd69b507145117bb79a',
    'Engine/Source/Editor/BlueprintGraph/Classes/K2Node_CallMaterialParameterCollectionFunction.h':
        '7e555e8f40a530ace0dbbd516af1a1b8381a4e27a9e82b712745a51681167fd8',
    'Engine/Source/Editor/BlueprintGraph/Private/CallFunctionHandler.cpp':
        '5912f7395922e8a2bad2983131e4e0bf179a8ec2ca8e6343d1a2cd542dc1c4b8',
    'Engine/Source/Editor/BlueprintGraph/Public/CallFunctionHandler.h':
        'd145a32ab7334fac3ecff084921dc137d7c1931d55130e20918d4bb9b2b6829a',
    'Engine/Source/Editor/BlueprintGraph/Private/K2Node_ExecutionSequence.cpp':
        'a4f67890756222f3a4cd25ac3101713230a15bcdb8e295f9e2094d63a2a4774e',
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def archive_members(archive, expected_sha, wanted):
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected_sha:
            raise ValueError("OWNER_SOURCE_ARCHIVE_CHANGED")
    found = {}
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if name not in wanted:
                continue
            if name in found or not member.isfile() or member.size > 32 * 1024 * 1024:
                raise ValueError("OWNER_ARCHIVE_DUPLICATE_OR_UNBOUNDED_MEMBER")
            found[name] = stream.extractfile(member).read()
    if set(found) != set(wanted):
        raise ValueError("OWNER_ARCHIVE_MEMBER_MISSING")
    return found


def verify_supplement(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if manifest["source_archive_sha256"] != SUPPLEMENT_SHA:
        raise ValueError("OWNER_SUPPLEMENT_IDENTITY_CHANGED")
    entries = {row["member"]: row for row in manifest["files"]}
    if len(entries) != len(manifest["files"]) or len(entries) != 19:
        raise ValueError("OWNER_SUPPLEMENT_SCOPE_CHANGED")
    raw_members = archive_members(Path(manifest["source_archive"]), SUPPLEMENT_SHA, entries)
    docs, receipts = {}, []
    for name, raw in raw_members.items():
        if not re.fullmatch(r"stage2/blueprint_pins/[0-9a-f]{32}\.json", name):
            raise ValueError("OWNER_SUPPLEMENT_UNSAFE_PATH")
        entry = entries[name]
        if len(raw) != entry["bytes"] or sha(raw) != entry["raw_sha256"]:
            raise ValueError("OWNER_SUPPLEMENT_RAW_CHANGED")
        cached = (directory / Path(name).name).read_bytes()
        # Actual acquisition transformation is raw bytes + newline, NOT projection.
        if cached != raw + b"\n":
            raise ValueError("OWNER_SUPPLEMENT_CACHE_TRANSFORM_CHANGED")
        doc = json.loads(raw)
        if doc["package"] in docs:
            raise ValueError("OWNER_SUPPLEMENT_DUPLICATE_PACKAGE")
        docs[doc["package"]] = doc
        receipts.append({"member": name, "source_sha256": sha(raw),
                         "cache_sha256": sha(cached), "transform": "RAW_PLUS_ONE_NEWLINE"})
    return docs, receipts


def original_packages(archive, export_cache, wanted):
    manifest = json.loads((export_cache / "manifest.json").read_bytes())
    if manifest["schema"] != 2 or manifest["source_sha256"] != EXPORT_SHA:
        raise ValueError("OWNER_PACKAGE_CACHE_IDENTITY_CHANGED")
    members = archive_members(archive, EXPORT_SHA, wanted)
    result = {}
    for name, raw in members.items():
        if not re.fullmatch(r"packages/[0-9a-f]{32}\.json", name):
            raise ValueError("OWNER_PACKAGE_UNSAFE_PATH")
        if sha(raw) != manifest["files"][name]["source_sha256"]:
            raise ValueError("OWNER_PACKAGE_RAW_CHANGED")
        doc = json.loads(raw)
        projection = dict(doc)
        projection["objects"] = [obj for obj in doc.get("objects", []) if not (
            obj.get("class", "").startswith("/Script/NiagaraEditor.NiagaraNode") or
            obj.get("class", "") in ("/Script/NiagaraEditor.NiagaraGraph",
                                     "/Script/Engine.EdGraphNode_Comment", "/Script/Niagara.NiagaraScript"))]
        if cache_tool.read_cached(export_cache / name) != projection:
            raise ValueError("OWNER_PACKAGE_PROJECTION_CHANGED")
        result[name] = doc
    return result


def typed_properties(obj):
    rows = obj.get("properties", [])
    result = {p["name"]: {k: p[k] for k in ("type", "owner_type", "value_ue_text")} for p in rows}
    if len(result) != len(rows):
        raise ValueError("OWNER_DUPLICATE_TYPED_PROPERTY")
    return result


def object_references(value):
    return re.findall(r"/Script/[^'\s]+\\?'[\\\"]?([^'\"]+)", value)


def blueprint_topology(supplement, package):
    """All saved nodes are conditional inventory, never asserted active roots."""
    objects = {obj["path"]: obj for obj in package["objects"]}
    nodes, pin_ids = [], set()
    for node in supplement["nodes"]:
        obj = objects.get(node["path"])
        if obj is None or obj["class"] != node["class_name"]:
            raise ValueError("OWNER_BLUEPRINT_NODE_JOIN_CHANGED")
        originals = {pin["guid"]: pin for pin in obj.get("pins", [])}
        pins = []
        for pin in node["pins"]:
            full = originals.get(pin["guid"])
            if full is not None and any(full.get(k) != pin[k] for k in
                                   ("name", "direction", "default_value", "default_object_path", "linked_owner_pin_guids")):
                fields = [k for k in ("name", "direction", "default_value", "default_object_path", "linked_owner_pin_guids")
                          if full.get(k) != pin[k]]
                raise ValueError("OWNER_BLUEPRINT_PIN_JOIN_CHANGED:" + node["path"] + ":" + pin["guid"] + ":" + ",".join(fields))
            identity = node["path"] + ":" + pin["guid"]
            if identity in pin_ids:
                raise ValueError("OWNER_BLUEPRINT_DUPLICATE_PIN")
            pin_ids.add(identity)
            pin_type = typed_properties(full["type"]) if full is not None else {}
            pins.append(dict(pin, type=pin_type,
                             typed_join="EXACT_GUID_JOIN" if full is not None else "UNASSESSED_GENERATED_PIN_NOT_PRESENT_IN_ORIGINAL_EXPORT",
                             binding="LINKED_SOURCE_REQUIRED" if pin["linked_owner_pin_guids"] else "SAVED_DEFAULT_OR_OWNER_CONTEXT"))
        props = typed_properties(obj)
        nodes.append({"path": obj["path"], "class": obj["class"], "pins": pins,
                      "semantic_properties": {k: v for k, v in props.items() if k in (
                          "FunctionReference", "VariableReference", "TimelineName", "EventReference", "CustomFunctionName")},
                      "inventory_state": "CONDITIONAL_NOT_COMPILED_ACTIVE_PROOF"})
    for node in nodes:
        for pin in node["pins"]:
            if any(link not in pin_ids for link in pin["linked_owner_pin_guids"]):
                raise ValueError("OWNER_BLUEPRINT_DANGLING_LINK")
    return nodes


def original_blueprint_topology(package):
    """Use one export epoch for declarations, pin types and links.

    This is an authored topology receipt, not a Blueprint interpreter. Generated
    graphs stay separate; neither their presence nor an event root proves that
    an actor was spawned or that a conditional side effect executed.
    """
    objects = {obj["path"]: obj for obj in package["objects"]}
    if len(objects) != len(package["objects"]):
        raise ValueError("OWNER_ORIGINAL_DUPLICATE_OBJECT")
    owners = [o for o in objects.values() if o["class"] == "/Script/Engine.Blueprint"]
    if len(owners) != 1:
        raise ValueError("OWNER_ORIGINAL_BLUEPRINT_COUNT")
    owner = owners[0]
    declarations = typed_properties(owner)

    selected = []
    for name in ("UbergraphPages", "FunctionGraphs", "DelegateSignatureGraphs", "MacroGraphs"):
        for path in object_references(declarations.get(name, {}).get("value_ue_text", "")):
            if path in selected:
                raise ValueError("OWNER_ORIGINAL_DUPLICATE_GRAPH_DECLARATION")
            selected.append(path)
    graphs, pins, gaps = [], {}, []
    for path in selected:
        graph = objects.get(path)
        if graph is None or graph["class"] != "/Script/Engine.EdGraph":
            raise ValueError("OWNER_ORIGINAL_DECLARED_GRAPH_MISSING:" + path)
        node_paths = object_references(typed_properties(graph)["Nodes"]["value_ue_text"])
        if len(node_paths) != len(set(node_paths)):
            raise ValueError("OWNER_ORIGINAL_DUPLICATE_GRAPH_NODE")
        nodes = []
        for node_path in node_paths:
            obj = objects.get(node_path)
            if obj is None:
                gaps.append({"node": node_path, "reason": "DECLARED_NODE_NOT_EXPORTED"})
                continue
            if obj["class"].endswith(".EdGraphNode_Comment"):
                continue
            node_pins = []
            for pin in obj.get("pins", []):
                identity = node_path + ":" + pin["guid"]
                if identity in pins:
                    raise ValueError("OWNER_ORIGINAL_DUPLICATE_PIN")
                pin_type = typed_properties(pin["type"])
                if not pin_type.get("PinCategory", {}).get("value_ue_text"):
                    raise ValueError("OWNER_ORIGINAL_PIN_TYPE_MISSING:" + identity)
                if pin["direction"] not in ("INPUT", "OUTPUT"):
                    raise ValueError("OWNER_ORIGINAL_PIN_DIRECTION_UNKNOWN:" + identity)
                row = dict(pin, identity=identity, type=pin_type, graph=path)
                pins[identity] = row
                node_pins.append(row)
            nodes.append({"path": node_path, "class": obj["class"],
                          "properties": typed_properties(obj), "pins": node_pins})
        graphs.append({"path": path, "nodes": nodes})
    edges = []
    for identity, pin in pins.items():
        links = pin["linked_owner_pin_guids"]
        if len(links) != len(set(links)):
            raise ValueError("OWNER_ORIGINAL_DUPLICATE_LINK:" + identity)
        for target in links:
            other = pins.get(target)
            if other is None:
                raise ValueError("OWNER_ORIGINAL_LINK_OUTSIDE_DECLARED_GRAPHS:" + target)
            if other["graph"] != pin["graph"]:
                raise ValueError("OWNER_ORIGINAL_CROSS_GRAPH_LINK")
            if other["direction"] == pin["direction"] or identity not in other["linked_owner_pin_guids"]:
                raise ValueError("OWNER_ORIGINAL_NONRECIPROCAL_OR_DIRECTION_LINK")
            if pin["direction"] == "OUTPUT":
                edges.append({"producer": identity, "consumer": target,
                              "category": pin["type"]["PinCategory"]["value_ue_text"]})
    generated = sorted(o["path"] for o in objects.values()
                       if o["class"] == "/Script/Engine.EdGraph" and o["path"] not in selected)
    return {"package": package["package"], "owner": owner["path"],
            "authored_graphs": graphs, "edges": edges,
            "generated_or_undeclared_graphs": generated, "gaps": gaps,
            "typed_pin_count": len(pins), "source_epoch": "ORIGINAL_EXPORT_ONLY",
            "proof_credit": 0, "execution": "NOT_TESTED"}


def source_execution_bindings(topology):
    """Keep original exec ordering and data bindings separate from certification.

    Sequence compilation uses saved Node->Pins order, not sorted then_N names.
    Latent callbacks/timeline events cannot be flattened into synchronous calls.
    This packet does not interpret unknown functions or award semantic credit.
    """
    if topology.get('source_epoch') != 'ORIGINAL_EXPORT_ONLY' or topology.get('gaps'):
        raise ValueError('OWNER_EXECUTION_SOURCE_EPOCH_OR_GAPS')
    outputs = {}
    for edge in topology['edges']:
        if edge['category'] == 'exec':
            outputs.setdefault(edge['producer'], []).append(edge['consumer'])
    rows = []
    for graph in topology['authored_graphs']:
        for node in graph['nodes']:
            exec_outputs, data_inputs = [], []
            for pin in node['pins']:
                category = pin['type']['PinCategory']['value_ue_text']
                if category == 'exec' and pin['direction'] == 'OUTPUT':
                    linked = pin['linked_owner_pin_guids']
                    if outputs.get(pin['identity'], []) != linked:
                        raise ValueError('OWNER_EXECUTION_EDGE_CHANGED:' + pin['identity'])
                    exec_outputs.append(dict(name=pin['name'], identity=pin['identity'],
                                             consumers=list(linked)))
                elif category != 'exec' and pin['direction'] == 'INPUT':
                    data_inputs.append(dict(name=pin['name'], type=pin['type'],
                        producers=list(pin['linked_owner_pin_guids']),
                        default_value=pin.get('default_value', ''),
                        default_object_path=pin.get('default_object_path', 'None')))
            props = node['properties']
            rows.append(dict(path=node['path'], node_class=node['class'],
                member_reference=props.get('FunctionReference', props.get('EventReference')),
                timeline=props.get('TimelineName'), exec_outputs=exec_outputs,
                data_inputs=data_inputs))
    return dict(package=topology['package'], nodes=rows, proof_credit=0,
        state='ORIGINAL_EXEC_AND_DATA_BINDINGS_NOT_COMPLETE_ACTIVATION',
        required_semantics=['latent UUID/callback identity from compiler',
            'timeline tick/event ordering', 'impure multi-self call expansion',
            'external world/actor/current component guards'])


def source_owner_reachable_requirements(topology):
    """Derive conditional exec/data closure; never run a Blueprint or flatten time.

    Timeline Update/Finished and latent continuations remain conditional edges.
    This distinguishes disconnected authored nodes from required dependencies
    without claiming all callback outputs happen at the same instant.
    """
    if topology.get('source_epoch') != 'ORIGINAL_EXPORT_ONLY' or topology.get('gaps'):
        raise ValueError('OWNER_REACHABILITY_SOURCE_EPOCH_OR_GAPS')
    nodes = {n['path']: n for g in topology['authored_graphs'] for n in g['nodes']}
    pin_owners = {p['identity']: n['path'] for n in nodes.values() for p in n['pins']}
    roots = [n['path'] for n in nodes.values() if n['class'] in (
        '/Script/BlueprintGraph.K2Node_Event', '/Script/BlueprintGraph.K2Node_CustomEvent',
        '/Script/BlueprintGraph.K2Node_FunctionEntry')]
    control, data, pending, conditional_edges = set(), set(), list(roots), []
    disconnected_disabled = set()
    while pending:
        path = pending.pop()
        if path in control:
            continue
        node = nodes[path]
        enabled = node['properties'].get('EnabledState', {}).get('value_ue_text', 'Enabled')
        if enabled != 'Enabled':
            if any(p['linked_owner_pin_guids'] for p in node['pins']):
                raise ValueError('OWNER_REACHABILITY_ENABLED_STATE_REQUIRES_COMPILER_RULE:' + path)
            disconnected_disabled.add(path)
            continue
        control.add(path)
        for pin in node['pins']:
            if pin['direction'] == 'OUTPUT' and pin['type']['PinCategory']['value_ue_text'] == 'exec':
                for target in pin['linked_owner_pin_guids']:
                    if target not in pin_owners:
                        raise ValueError('OWNER_REACHABILITY_TARGET_MISSING')
                    conditional_edges.append(dict(producer=pin['identity'], output=pin['name'], consumer=target,
                        scheduling='SOURCE_CALLBACK_OR_CONTROL_EDGE_NOT_SYNCHRONOUS_TIMING'))
                    pending.append(pin_owners[target])
    pending = list(control)
    while pending:
        path = pending.pop()
        if path in data:
            continue
        data.add(path)
        for pin in nodes[path]['pins']:
            if pin['direction'] == 'INPUT' and pin['type']['PinCategory']['value_ue_text'] != 'exec':
                for source in pin['linked_owner_pin_guids']:
                    if source not in pin_owners:
                        raise ValueError('OWNER_REACHABILITY_DATA_SOURCE_MISSING')
                    pending.append(pin_owners[source])
    selected = [n for n in nodes.values() if n['path'] in data]
    members, classes = {}, {}
    for node in selected:
        classes.setdefault(node['class'], []).append(node['path'])
        reference = node['properties'].get('FunctionReference', node['properties'].get('EventReference'))
        if reference:
            # Retain full class+GUID identity, not just a potentially ambiguous name.
            members.setdefault(reference['value_ue_text'], []).append(node['path'])
    return dict(package=topology['package'], roots=roots, control_nodes=sorted(control),
        data_closure_nodes=sorted(data), conditional_edges=conditional_edges,
        member_requirements=members, node_class_requirements=classes,
        authored_only_nodes=sorted(set(nodes)-data), disconnected_disabled_nodes=sorted(disconnected_disabled), proof_credit=0,
        state='CONDITIONAL_SOURCE_DEPENDENCY_CLOSURE_NOT_NATIVE_SEMANTIC_CERTIFICATION')


def source_timed_destroy_owner(topology, package):
    """Certify the narrow BeginPlay → Delay → self Destroy source pattern.

    Also used for dependent actor lifetimes; no asset-name selection. Anything
    else requires another contract, never a guessed lifetime or dropped action.
    """
    if topology['package']!=package['package']:
        raise ValueError('TIMED_DESTROY_PACKAGE_JOIN_CHANGED')
    blueprints=[o for o in package['objects'] if o['class']=='/Script/Engine.Blueprint']
    if len(blueprints)!=1 or typed_properties(blueprints[0])['ParentClass']['value_ue_text']!="/Script/CoreUObject.Class'/Script/Engine.Actor'":
        raise ValueError('TIMED_DESTROY_ACTOR_PARENT_REQUIRED')
    if source_timeline_bindings(package):
        raise ValueError('TIMED_DESTROY_TIMELINE_NOT_SUPPORTED')
    closure=source_owner_reachable_requirements(topology)
    nodes={n['path']:n for g in topology['authored_graphs'] for n in g['nodes']}
    selected=[nodes[p] for p in closure['data_closure_nodes']]
    allowed={'K2Node_Event','K2Node_FunctionEntry','K2Node_CallFunction','K2Node_Self','K2Node_VariableGet'}
    if any(n['class'].removeprefix('/Script/BlueprintGraph.') not in allowed for n in selected):
        raise ValueError('TIMED_DESTROY_OTHER_OPERATION')
    def member(n, field):
        text=n['properties'].get(field,{}).get('value_ue_text','')
        match=re.search(r'MemberName="([^\"]+)"',text)
        return match.group(1) if match else None
    calls=[n for n in selected if n['class'].endswith('.K2Node_CallFunction')]
    if len(calls)!=2 or sorted(member(n,'FunctionReference') for n in calls)!=['Delay','K2_DestroyActor']:
        raise ValueError('TIMED_DESTROY_EXACT_TWO_CALLS_REQUIRED')
    delay=next(n for n in calls if member(n,'FunctionReference')=='Delay')
    destroy=next(n for n in calls if member(n,'FunctionReference')=='K2_DestroyActor')
    if '/Script/Engine.KismetSystemLibrary' not in delay['properties']['FunctionReference']['value_ue_text']:
        raise ValueError('TIMED_DESTROY_DELAY_CLASS_CHANGED')
    events=[n for n in selected if n['class'].endswith('.K2Node_Event')]
    if len(events)!=1 or member(events[0],'EventReference')!='ReceiveBeginPlay':
        raise ValueError('TIMED_DESTROY_BEGINPLAY_REQUIRED')
    for n in selected:
        if n['class'].endswith('.K2Node_FunctionEntry') and any(p['linked_owner_pin_guids'] for p in n['pins']):
            raise ValueError('TIMED_DESTROY_CONSTRUCTION_SIDE_EFFECT')
    def pin(n,name):
        matches=[p for p in n['pins'] if p['name']==name]
        if len(matches)!=1:raise ValueError('TIMED_DESTROY_PIN_MISSING:'+name)
        return matches[0]
    if pin(events[0],'then')['linked_owner_pin_guids']!=[pin(delay,'execute')['identity']] or pin(delay,'then')['linked_owner_pin_guids']!=[pin(destroy,'execute')['identity']] or pin(destroy,'then')['linked_owner_pin_guids']:
        raise ValueError('TIMED_DESTROY_CONTROL_CHAIN_CHANGED')
    selfs=[n for n in selected if n['class'].endswith('.K2Node_Self')]
    if len(selfs)!=1:
        raise ValueError('TIMED_DESTROY_SELF_TARGET_REQUIRED')
    target=pin(destroy,'self')['linked_owner_pin_guids']
    if len(target)!=1 or target[0].rsplit(':',1)[0]!=selfs[0]['path']:
        raise ValueError('TIMED_DESTROY_TARGET_NOT_SELF')
    duration=pin(delay,'Duration')
    producers=duration['linked_owner_pin_guids']
    if not producers:
        import math
        seconds=float(duration['default_value'])
        if not math.isfinite(seconds):raise ValueError('TIMED_DESTROY_NONFINITE_DURATION')
        binding=dict(mode='SOURCE_DEFAULT_SECONDS',value=seconds)
    else:
        if len(producers)!=1:raise ValueError('TIMED_DESTROY_DURATION_MULTIPLE_PRODUCERS')
        getter=nodes[producers[0].rsplit(':',1)[0]]
        if not getter['class'].endswith('.K2Node_VariableGet') or pin(getter,'self')['linked_owner_pin_guids']:
            raise ValueError('TIMED_DESTROY_DURATION_NOT_SELF_MEMBER')
        reference=getter['properties']['VariableReference']
        if 'bSelfContext=True' not in reference['value_ue_text']:
            raise ValueError('TIMED_DESTROY_DURATION_SCOPE_CHANGED')
        binding=dict(mode='CURRENT_ACTOR_MEMBER',variable_reference=reference,
                     type=duration['type'], producer=producers[0],
                     unused_pin_default=duration['default_value'])
    return dict(package=topology['package'], closure=closure, duration=binding,
        source_order='Guarded native component construction/activation; BeginPlay schedules Delay. Compiler callback resumes self Destroy only after latent action elapsed; construction entry has no side effect',
        delay_rule='KismetSystemLibrary.cpp:2315 world required; existing same callback-target+compiler UUID Delay ignored, not retriggered. DelayAction.h:29 remaining-=actual ElapsedTime; <=0 schedules exact continuation, not synchronous even if duration<=0',
        destroy_rule='Actor.cpp:4586-4608 K2_DestroyActor calls Destroy; already pending destruction is idempotent, otherwise delegates to current world DestroyActor. Missing world does not destroy; return/current native authority decide pending kill. No synthetic immediate kill-all',
        execution='NOT_TESTED')


def verified_execution_compiler_rules(source_root):
    """Pinned compiler rules; not a claim that the caller graph is closed."""
    if source_root.name != COMMIT:
        raise ValueError('OWNER_EXECUTION_COMPILER_VERSION_CHANGED')
    for path, expected in COMPILER_SOURCES.items():
        if sha((source_root/path).read_bytes()) != expected:
            raise ValueError('OWNER_EXECUTION_COMPILER_SOURCE_CHANGED:' + path)
    return dict(commit=COMMIT, sources=COMPILER_SOURCES, proof_credit=0, rules={
        'sequence': 'K2Node_ExecutionSequence.cpp:50-135 walks saved Node->Pins order; queued sibling branches remain independent of a latent branch; do not sort then_N names',
        'latent_identity': 'CallFunctionHandler.cpp:105-132 compiler computes stable action UUID from source node and ExecuteUbergraph function; serialized UUID=-1 is not final runtime identity',
        'multiple_self': 'CallFunctionHandler.cpp:391-478 resolves SelfPin->LinkedTo in saved order, emits one call statement per resolved context; never silently discard the second target',
        'latent_resume': 'CallFunctionHandler.cpp:491-543 patches latent continuation on last context then ends only this execution thread; Delay continuation is not synchronous',
        'implicit_context': 'CallFunctionHandler.cpp:606-665 linked input or explicit DefaultObject wins; compatible DefaultToSelf uses SELF; WorldContext uses SELF only for non-static graph implementing GetWorld; otherwise required unbound context is a compiler error unless CallableWithoutWorldContext',
        'static_context_expansion': 'K2Node_CallFunction.cpp:2339-2374 precedes RegisterNets: static graph with exactly one entry and AutoWorldContext connects unlinked DefaultToSelf and required WorldContext pins through TryCreateConnection; this happens even with a saved default object; connection failure warns and does not fabricate a connection',
        'static_entry_context': 'K2Node_FunctionEntry.cpp:403-417 adds hidden __WorldContext UObject output for static function graphs; KismetCompiler sets generated function WorldContext metadata to this pin; caller context flows through nested Blueprint function instead of library object origin',
        'material_call_wrapper': 'K2Node_CallMaterialParameterCollectionFunction header inherits K2Node_CallFunction without execution override; cpp only preload, editor UI refresh and parameter-name compilation validation. Actual FunctionReference controls execution, not node class label; do not turn MID scalar setter into global collection write',
        'missing_inputs': 'Function lookup/type/const/context/latent graph guards apply before calls; authored pins alone do not prove current world/target validity'})


def source_call_context_binding(*, linked, default_object, default_to_self,
                                world_context, static_graph, implements_get_world,
                                self_compatible, callable_without_world_context,
                                auto_world_context=False, entry_count=1,
                                auto_connection_succeeded=False):
    """ExpandNode then RegisterNets; not a live-world validity certificate."""
    if linked:
        return 'LINKED_INPUT'
    if (static_graph and entry_count == 1 and auto_world_context
            and (default_to_self or (world_context and not callable_without_world_context))
            and auto_connection_succeeded):
        return 'STATIC_ENTRY_AUTO_WORLD_CONTEXT'
    if default_object is not None:
        return 'EXPLICIT_DEFAULT_OBJECT'
    implicit_self = default_to_self or (
        world_context and not static_graph and implements_get_world)
    if implicit_self and self_compatible:
        return 'CURRENT_SELF'
    required = (world_context and (static_graph or not implements_get_world)
                and not callable_without_world_context)
    if required:
        return 'COMPILE_ERROR_REQUIRED_CONTEXT_UNBOUND'
    return 'ORDINARY_UNBOUND_LITERAL'


def verified_owner_side_effect_rules(source_root):
    """Source operation contracts; never promote an unresolved caller graph."""
    verified_execution_compiler_rules(source_root)
    required = {
        'Engine/Source/Runtime/Engine/Private/Timeline.cpp': SOURCES['Engine/Source/Runtime/Engine/Private/Timeline.cpp'],
        'Engine/Source/Runtime/Engine/Private/GameplayStatics.cpp': '6276d69dfecb2ae2c15ca5d7e07910d18790469f77f595547d39137b4d3c4977',
        'Engine/Source/Runtime/Engine/Private/PlayerCameraManager.cpp': 'c564f76f2c5bae310f26d3c66fae13d91ccc3aa9a7ef2499997a24ea94ae8b62',
        'Engine/Source/Runtime/Engine/Private/Components/DecalComponent.cpp': '212e5b0e22bc594143d33648bdf4f187d1a3e63ac24ed8c42630805fe901690e',
        'Engine/Source/Runtime/Engine/Private/Components/PrimitiveComponent.cpp': '2fc0ad7130de44abcfefe461c32f932206623a51041e2952bf3fefb973a9e351',
        'Engine/Source/Runtime/Engine/Private/KismetMaterialLibrary.cpp': '76940613c630ee96766e5db1ae62eb839df41c7d2ed82bb4dbce7192952a4d0b',
        'Engine/Source/Runtime/Engine/Private/Materials/MaterialInstanceDynamic.cpp': 'd2aeb2a91d13cdaf28b9e752f5e4bc81ab2ee48da499f33626c070467eef34b1',
        'Engine/Source/Runtime/Engine/Private/Materials/MaterialInstance.cpp': 'f736113ea08c3c1c293377869d4ca2628d80a95b2d09a4d59e6b68883ac30662',
    }
    for path, expected in required.items():
        if sha((source_root/path).read_bytes()) != expected:
            raise ValueError('OWNER_SIDE_EFFECT_SOURCE_CHANGED:' + path)
    return dict(commit=COMMIT, sources=required, proof_credit=0,
        state='NATIVE_OPERATION_RULES_NOT_COMPLETE_CALLER_CERTIFICATION', rules={
        'timeline': 'Timeline.cpp:455-538 ticks only while playing; forward completion is NewPosition>length, reverse NewPosition<0, not equality; nonloop snaps/stops; SetPlaybackPosition with events precedes Finished callbacks; looping preserves boundary visits',
        'decal_spawn': 'GameplayStatics.cpp:2172-2210 requires material/current world; dedicated server has no visual component; current world settings own registered component, absolute scale, lifespan only when positive; current location/rotation supplied at spawn',
        'decal_fade': 'DecalComponent.cpp:198-249 FadeOut scales delay/duration by current console scale and updates lifespan/proxy; FadeIn does not use that scale; SetDecalMaterial dirties render state',
        'shadow_flag': 'PrimitiveComponent.cpp:1639 SetCastShadow writes and marks render state dirty only if changed; consumer shadow cannot be silently omitted',
        'camera_shake': 'GameplayStatics.cpp:1173-1180 resolves world then PlayerCameraManager.cpp:1283-1326 visits current player camera managers; radial distance/power attenuation and optional valid-pawn orientation; no world means no action',
        'deferred_spawn': 'GameplayStatics.cpp:816-858 BeginDeferredActorSpawnFromClass resolves world/class/instigator and defers construction; FinishSpawningActor requires nonnull actor; Blueprint exposed assignments must precede FinishSpawning, then actual lifecycle callbacks',
        'material_instance': 'KismetMaterialLibrary.cpp:124-144 requires Parent; runtime/transient instance uses transient package, editor non-game persistent context uses context outer. MaterialInstanceDynamic.cpp:67-129 creates a NEW MID, not reuse of the found named object; name collision moves construction-script prior instance or makes a unique name; InitializeMID sets parent and cached dynamic data',
        'scalar_parameter': 'MaterialInstanceDynamic.cpp:161 wrapper passes named scalar to MaterialInstance.cpp:3332-3371; missing parameter is created with invalidated expression GUID; exact equal existing value avoids render-thread enqueue, otherwise write/update; no invented clamp; editor atlas mode is separately guarded',
        })


def source_timeline_bindings(package):
    """Join saved timeline tracks to their exported curve data, without guessing.

    Track/property names and sparse UE text remain authoritative. Defaults and
    evaluation come from pinned UE sources, not from a fitted visual curve.
    """
    objects = {o['path']: o for o in package['objects']}
    if len(objects) != len(package['objects']):
        raise ValueError('OWNER_TIMELINE_DUPLICATE_OBJECT')
    rows = []
    for obj in package['objects']:
        if obj['class'] != '/Script/Engine.TimelineTemplate':
            continue
        props = typed_properties(obj)
        tracks = []
        for field, kind in [('FloatTracks', 'CurveFloat'), ('VectorTracks', 'CurveVector'),
                            ('LinearColorTracks', 'CurveLinearColor')]:
            text = props.get(field, {}).get('value_ue_text', '')
            for ref in object_references(text):
                curve = objects.get(ref)
                if curve is None:
                    raise ValueError('OWNER_TIMELINE_CURVE_MISSING:' + ref)
                if curve['class'] != '/Script/Engine.' + kind:
                    raise ValueError('OWNER_TIMELINE_CURVE_CLASS_CHANGED:' + ref)
                tracks.append(dict(track_field=field, saved_track_text=text, curve=ref,
                                   curve_properties=typed_properties(curve)))
        rows.append(dict(template=obj['path'], properties=props, tracks=tracks,
                         proof_credit=0, state='SAVED_TRACK_RESOURCE_JOIN_NOT_RUNTIME_EVALUATION'))
    return rows


def source_timeline_program(topology, package):
    """Bind every reachable authored timeline to its exact template and tracks.

    The compiler resolves TimelineName, not a guessed node GUID. This describes
    scheduling/bindings only: native timeline/curve rules are required separately.
    It never promotes a source owner on the strength of matching names alone.
    """
    from ue_stage2_material_instance_chain import array_entries, struct_fields
    closure=source_owner_reachable_requirements(topology)
    bindings=source_timeline_bindings(package)
    objects={o['path']:o for o in package['objects']}
    programs=[]
    for graph in topology['authored_graphs']:
        for node in graph['nodes']:
            if node['path'] not in closure['data_closure_nodes'] or not node['class'].endswith('.K2Node_Timeline'):
                continue
            name=node['properties']['TimelineName']['value_ue_text']
            candidates=[r for r in bindings if r['template'].endswith(':'+name+'_Template')]
            if len(candidates)!=1:raise ValueError('OWNER_TIMELINE_TEMPLATE_BINDING_AMBIGUOUS')
            binding=candidates[0];values={k:v['value_ue_text'] for k,v in binding['properties'].items()}
            if values.get('EventTracks','') not in ('','()'):
                raise ValueError('OWNER_TIMELINE_EVENT_TRACK_RULE_REQUIRED')
            tracks=[]
            for field,curve_field in (('FloatTracks','CurveFloat'),('VectorTracks','CurveVector'),('LinearColorTracks','CurveLinearColor')):
                for text in array_entries(values.get(field,'')):
                    entry=struct_fields(text)
                    refs=object_references(entry.get(curve_field,''))
                    if len(refs)!=1 or refs[0] not in objects:
                        raise ValueError('OWNER_TIMELINE_TRACK_CURVE_UNBOUND')
                    track_name=entry.get('TrackName','').strip('"')
                    output=[p for p in node['pins'] if p['name']==track_name and p['direction']=='OUTPUT']
                    if len(output)!=1:raise ValueError('OWNER_TIMELINE_TRACK_OUTPUT_UNBOUND')
                    tracks.append(dict(track=track_name,curve=refs[0],kind=curve_field,
                        property_name=entry.get('PropertyName'),source_track=text,
                        output_pin=output[0],curve_properties=typed_properties(objects[refs[0]])))
            controls=[];callbacks=[]
            for pin in node['pins']:
                if pin['type']['PinCategory']['value_ue_text']!='exec':continue
                if pin['direction']=='INPUT':
                    if pin['name'] not in ('Play','PlayFromStart','Stop','Reverse','ReverseFromEnd','SetNewTime'):
                        raise ValueError('OWNER_TIMELINE_CONTROL_OPERATION_UNKNOWN')
                    controls.append(pin)
                else:
                    if pin['name'] not in ('Update','Finished'):
                        raise ValueError('OWNER_TIMELINE_CALLBACK_OPERATION_UNKNOWN')
                    callbacks.append(pin)
            programs.append(dict(node=node['path'],template=binding['template'],
                controls=controls,callbacks=callbacks,tracks=tracks,template_properties=binding['properties'],
                source_order='ExpandTimelineNodes connects authored controls to UTimelineComponent functions; separate Update/Finished events resume their own linked chains. Track values/property writes precede Update, and Finished follows terminal Update. Not one synchronous exec chain.',
                execution='NOT_TESTED',proof_credit=0))
    return programs


def timeline_step_reference(position, length, delta_time, play_rate, reverse, playing):
    """Finite nonloop reference of TickTimeline, not a runtime timeline engine.

    Source stops strictly beyond a boundary, not on equality. This returns
    abstract callback ordering; no particle/world effect is simulated.
    """
    import math
    if (type(reverse) is not bool or type(playing) is not bool or
        not all(math.isfinite(x) for x in (position,length,delta_time,play_rate))):
        raise ValueError('OWNER_TIMELINE_FINITE_REFERENCE_INPUT_REQUIRED')
    if not playing:return dict(position=position,playing=False,callbacks=[])
    effective=delta_time*(-play_rate if reverse else play_rate)
    new_position=position+effective
    finished=False
    if effective>0.:
        if new_position>length:new_position=length;finished=True
    elif new_position<0.:new_position=0.;finished=True
    return dict(position=new_position,playing=not finished,
        callbacks=['TRACK_VALUES_AND_PROPERTY_WRITES','UPDATE']+(['FINISHED'] if finished else []))


def timeline_control_reference(operation, position, length, reverse, playing):
    """Source Play/Stop/Reverse controls; no invented reset on ordinary Play.

    SetNewTime is deliberately separate: its property/event flags differ from
    these five controls and require the supplied new position.
    """
    if operation == 'Play':
        return dict(position=position, reverse=False, playing=True)
    if operation == 'PlayFromStart':
        return dict(position=0., reverse=False, playing=True)
    if operation == 'Reverse':
        return dict(position=position, reverse=True, playing=True)
    if operation == 'ReverseFromEnd':
        return dict(position=length, reverse=True, playing=True)
    if operation == 'Stop':
        return dict(position=position, reverse=reverse, playing=False)
    raise ValueError('OWNER_TIMELINE_CONTROL_REFERENCE_UNSUPPORTED:' + operation)


def verify_owner_value_sources(source_root):
    """Exact current-context/member/value rules shared by saved Blueprint owners.

    Native side-effect rules and caller binding remain separate requirements.
    A supported node class alone is never a complete owner proof.
    """
    sources = {
        'Engine/Source/Editor/BlueprintGraph/Private/K2Node_VariableGet.cpp': '5484b25db82f64f3f57e91781c1ff5700fd4be2ad90e1408493b66e50a40ee36',
        'Engine/Source/Editor/BlueprintGraph/Private/K2Node_Self.cpp': '105caaa5215bd4078994d8ad34705cbdf17b5ea12376ccdc262dcfe5d3d78493',
        'Engine/Source/Editor/KismetCompiler/Private/KismetCompilerMisc.cpp': 'cf9acba64ba74888d0cc2cd847640151e0c2975b99ab9b53d992830425ed3352',
        'Engine/Source/Editor/BlueprintGraph/Private/VariableSetHandler.cpp': 'beb285ccb0a17259bdc59dbe46b26c9e1aeca2624604be89bd57ed15ea1626ab',
        'Engine/Source/Editor/BlueprintGraph/Private/K2Node_PromotableOperator.cpp': 'af49da585e69f2959344354e7c20d8841ed86988ee94a4ea1724bb1f816e433a',
        'Engine/Source/Editor/BlueprintGraph/Private/K2Node_Timeline.cpp': 'bba4e649415427a674449c9b2aee4a8c7014fc2296fbea31e3dd7c1dc3b37a5b',
        'Engine/Source/Editor/BlueprintGraph/Private/K2Node_SpawnActorFromClass.cpp': '7ec04e4e8d35b4af0d732c715069d1ee85db07352c81e8cbe6ff882e956d909f',
        'Engine/Source/Runtime/Engine/Classes/Kismet/KismetMathLibrary.inl': '5c43081ec0dea40cdf8e2721eaa8585abcfee7695ca019f531f14b74aad1981f',
        'Engine/Source/Runtime/Engine/Classes/GameFramework/Actor.h': 'e6298aaa554ce55e35338d7650e8484a6547cf481b069511664eb893e7320a86',
        'Engine/Source/Runtime/Engine/Private/Curves/CurveFloat.cpp': 'c37fb2ec1a42755a73747065a8f6106ad40ed45560115657d6056c5687c40363',
        'Engine/Source/Runtime/Engine/Classes/Components/TimelineComponent.h': '693328d0830a9b45044b41263640369d343f4d90a2d26c68023025713b270232',
        'Engine/Source/Runtime/Engine/Classes/GameFramework/ProjectileMovementComponent.h': 'f5d9f6d527cec73e83d61b7eb478d8f5da5a1c137732f87e730a43bbd4422ba8',
        'Engine/Source/Runtime/Engine/Classes/Components/ActorComponent.h': '74a4c23b56b1876f2bb03a1c621d2fd0f8521179700e0adc64f94f7fc8c58170',
    }
    for path, expected in sources.items():
        if sha((source_root / path).read_bytes()) != expected:
            raise ValueError('OWNER_VALUE_SOURCE_CHANGED:' + path)
    from ue_stage2_curve_contract import verify_direct_sources
    curve_sources = verify_direct_sources(source_root / 'Engine/Plugins/FX/Niagara')
    return dict(sources=sources, curve_sources=curve_sources, proof_credit=0, rules={
        'current_self': 'K2Node_Self emits the current calling object, not the asset CDO or a world origin.',
        'member_read': 'VariableGet registers a ScopedTerm using current resolved property/context; it is a read of that current instance. A member name is not a literal cached value. Compiler scope/type/const and missing-property guards precede emission.',
        'member_write': 'VariableSetHandler binds writable property in resolved context and emits assignment before its continuation. Native member writes are not setter function calls unless the node expands to one; source RepNotify/dormancy/push-model paths must be joined when applicable.',
        'native_values': 'KismetMathLibrary.inl Add_DoubleDouble returns A+B in source double type; MakeVector constructs(X,Y,Z) with source double components. Actor.h K2_GetActorLocation returns current RootComponent location or ZeroVector if null, not authored relative position.',
        'native_member_type': 'ProjectileMovementComponent.h InitialSpeed is a writable float, not double; source Blueprint Speed is double and its connected conversion cannot be dropped. ActorComponent Activate is virtual with Reset defaultFalse, Deactivate virtual with no argument; actual NiagaraComponent override owns execution for Niagara targets.',
        'timeline_value': 'CurveFloat.cpp GetFloatValue calls FloatCurve.Eval(InTime) with incoming default0. RichCurveKey native defaults Linear/time0/value0/tangents0/weightNone; sparse saved fields override them. Exact RichCurve extrapolation/key search/left-key interpolation rules from the existing verified direct-curve contract apply; do not reinterpret missing time as evenly spaced keys.',
        'timeline_control': 'Play changes direction forward and playing only; PlayFromStart calls SetPlaybackPosition(0,false) then Play; Reverse changes direction/playing only; ReverseFromEnd sets position to actual timeline length with eventsFalse then Reverse; Stop clears playing without resetting position. SetPlaybackPosition evaluates tracks; bFireUpdate defaultTrue is independent of bFireEvents. ExplicitFalse suppresses Update, not track evaluation. SetNewTime clamps to0..stored Length then calls SetPlaybackPosition(time,false), not GetTimelineLength for its clamp.',
        'timeline_length': 'TL_TimelineLength uses saved Length; TL_LastKeyFrame uses latest time across actual tracks; invalid mode returns0 with diagnostic. Source bIgnoreTimeDilation/loop/replication policies remain bound template fields; current delta is supplied by component/world tick.',
        'spawn': 'K2Node_SpawnActorFromClass expands source split transform pins and world/collision/owner/instigator inputs into deferred spawn; exposed variable assignments precede FinishSpawningActor. Saved class, member types and bindings must be resolved independently; no guessed instant initialized actor.',
        'asset_change': 'NiagaraComponent.cpp SetAsset returns early for identical asset; otherwise unregisters scalability/destroys old instance, preserves prior requested Active, assigns Asset, editor synchronizes or runtime copies/rebinds parameters, applies source system overrides. Registered nonnull asset activates only if bAutoActivate or priorActive. Source custom-depth override boolean cross-selection is preserved, not silently corrected.',
    })


def source_owner_operation_inventory(topology, package):
    """Join the whole independent caller packet before investigating rejects.

    This inventory deliberately grants no source credit. Each native operation
    carries its full class/reference; a renamed or unsupported callee is a gap,
    not silently reinterpreted by its convenient node class.
    """
    from ue_stage2_material_instance_chain import struct_fields, array_entries
    if topology['package'] != package['package']:
        raise ValueError('OWNER_OPERATION_PACKAGE_JOIN_CHANGED')
    original = original_blueprint_topology(package)
    if any(original[k] != topology[k] for k in original):
        raise ValueError('OWNER_OPERATION_ORIGINAL_TOPOLOGY_CHANGED')
    closure = source_owner_reachable_requirements(topology)
    nodes = {n['path']: n for g in topology['authored_graphs'] for n in g['nodes']}
    bp = next(o for o in package['objects'] if o['class'] == '/Script/Engine.Blueprint')
    declarations = typed_properties(bp)
    variables = [struct_fields(v) for v in array_entries(declarations.get('NewVariables', {}).get('value_ue_text', ''))]
    # Member values are current instance reads, not substituted CDO constants.
    component_vars = {r['variable']: r for r in source_scs_hierarchy(package)['nodes']}
    native_calls = {
        'SpawnDecalAtLocation': '/Script/Engine.GameplayStatics',
        'SetFadeIn': '/Script/Engine.DecalComponent',
        'SetFadeOut': '/Script/Engine.DecalComponent',
        'CreateDynamicMaterialInstance': '/Script/Engine.KismetMaterialLibrary',
        'SetDecalMaterial': '/Script/Engine.DecalComponent',
        'SetScalarParameterValue': '/Script/Engine.MaterialInstanceDynamic',
        'Activate': '/Script/Engine.ActorComponent',
        'Deactivate': '/Script/Engine.ActorComponent',
        'SetCastShadow': '/Script/Engine.PrimitiveComponent',
        'SetAsset': '/Script/Niagara.NiagaraComponent',
        'PlayWorldCameraShake': '/Script/Engine.GameplayStatics',
        'MakeVector': '/Script/Engine.KismetMathLibrary',
        'Add_DoubleDouble': '/Script/Engine.KismetMathLibrary',
        'Delay': '/Script/Engine.KismetSystemLibrary',
        'K2_GetActorLocation': '/Script/Engine.Actor',
        'K2_DestroyActor': '/Script/Engine.Actor',
    }
    operations, gaps = [], []
    allowed_classes = {'K2Node_Event', 'K2Node_FunctionEntry', 'K2Node_CallFunction',
        'K2Node_Self', 'K2Node_CallMaterialParameterCollectionFunction', 'K2Node_VariableGet',
        'K2Node_VariableSet', 'K2Node_Timeline', 'K2Node_ExecutionSequence',
        'K2Node_SpawnActorFromClass', 'K2Node_PromotableOperator'}
    for path in closure['data_closure_nodes']:
        node = nodes[path]
        klass = node['class'].removeprefix('/Script/BlueprintGraph.')
        props = node['properties']
        op = dict(node=path, node_class=node['class'], source_properties=props,
                  pins=node['pins'], state='SOURCE_BINDING_ONLY')
        if klass not in allowed_classes:
            gaps.append(dict(node=path, reason='OWNER_NODE_OPERATION_UNASSESSED', actual=node['class']))
        elif klass in ('K2Node_CallFunction', 'K2Node_CallMaterialParameterCollectionFunction', 'K2Node_PromotableOperator'):
            reference = props['FunctionReference']['value_ue_text']
            fields = struct_fields(reference)
            name = fields.get('MemberName', '').strip('"')
            parent = fields.get('MemberParent', '')
            if fields.get('MemberGuid') == '0' * 32 and name in native_calls and (native_calls[name] in parent or
                    (name in ('K2_GetActorLocation', 'K2_DestroyActor') and fields.get('bSelfContext') == 'True')):
                op['native_operation'] = name
                op['semantic_requirement'] = 'NATIVE_RULE_PLUS_EXACT_CALL_CONTEXT_AND_SIGNATURE'
            elif name == 'SpawnDecal' and '/Game/Barbar/Blueprints/BPFL_Helper.BPFL_Helper_C' in parent:
                op['blueprint_call'] = dict(package='/Game/Barbar/Blueprints/BPFL_Helper',
                    function=name, guid=fields.get('MemberGuid'))
                op['semantic_requirement'] = 'JOIN_CALLEE_ENTRY_ARGUMENTS_AND_RETURN_TO_SOURCE_GRAPH'
            else:
                gaps.append(dict(node=path, reason='OWNER_FUNCTION_REFERENCE_UNASSESSED', actual=reference))
        elif klass in ('K2Node_VariableGet', 'K2Node_VariableSet'):
            fields = struct_fields(props['VariableReference']['value_ue_text'])
            name = fields.get('MemberName', '').strip('"')
            guid = fields.get('MemberGuid')
            if fields.get('bSelfContext') == 'True':
                matches = [v for v in variables if v.get('VarName', '').strip('"') == name
                           and v.get('VarGuid') == guid]
                if guid == '0' * 32 and name in component_vars:
                    op['member_binding'] = dict(kind='CURRENT_SCS_COMPONENT', declaration=component_vars[name])
                elif len(matches) == 1:
                    op['member_binding'] = dict(kind='CURRENT_AUTHORED_MEMBER', declaration=matches[0])
                else:
                    gaps.append(dict(node=path, reason='OWNER_MEMBER_DECLARATION_JOIN_UNASSESSED', actual=fields))
            elif ('/Script/Engine.ProjectileMovementComponent' in fields.get('MemberParent', '')
                  and name == 'InitialSpeed' and klass == 'K2Node_VariableSet'):
                op['member_binding'] = dict(kind='CURRENT_NATIVE_MEMBER', declaration=fields)
                op['semantic_requirement'] = 'NATIVE_WRITABLE_PROPERTY_EXACT_TYPE_AND_TARGET_BINDING'
            else:
                gaps.append(dict(node=path, reason='OWNER_MEMBER_SCOPE_UNASSESSED', actual=fields))
        elif klass == 'K2Node_SpawnActorFromClass':
            class_inputs = [p for p in node['pins'] if p['name'] == 'Class' and p['direction'] == 'INPUT']
            if len(class_inputs) != 1 or class_inputs[0]['linked_owner_pin_guids']:
                gaps.append(dict(node=path, reason='OWNER_DYNAMIC_SPAWN_CLASS_UNASSESSED'))
            else:
                value = class_inputs[0]['default_object_path']
                if not value.startswith('/Game/') or not value.endswith('_C'):
                    gaps.append(dict(node=path, reason='OWNER_SPAWN_CLASS_IDENTITY_UNASSESSED', actual=value))
                op['spawned_package'] = value.split('.')[0]
                op['semantic_requirement'] = 'DEFERRED_SPAWN_EXPOSED_WRITES_FINISH_CALLEE_COMPONENT_LIFECYCLE'
        else:
            op['semantic_requirement'] = {
                'K2Node_Self': 'CURRENT_CALL_CONTEXT',
                'K2Node_ExecutionSequence': 'SAVED_PIN_ORDER_INDEPENDENT_LATENT_BRANCHES',
                'K2Node_Timeline': 'EXACT_TEMPLATE_CONTROL_TRACK_CALLBACK_CURRENT_TICK_RULES',
                'K2Node_FunctionEntry': 'SOURCE_CALLER_ARGUMENT_FRAME_AND_WORLD_CONTEXT',
                'K2Node_Event': 'SOURCE_NATIVE_EVENT_DISPATCH_NOT_WORLD_T0',
            }[klass]
        operations.append(op)
    return dict(package=package['package'], reachability=closure,
                execution_bindings=source_execution_bindings(topology),
                operations=operations, timelines=source_timeline_program(topology, package),
                gaps=gaps, proof_credit=0, execution='NOT_TESTED',
                remaining='JOIN_REQUIRED_NATIVE_RULES_CONTEXTS_CALLEES_AND_CURRENT_STATE_BEFORE_OWNER_CREDIT')


def source_owner_callee_bindings(programs, packages):
    """Bind every saved helper/spawn boundary in one packet, no owner credit.

    Names alone are insufficient: helper GraphGuid and entry pins must agree,
    and exposed spawn fields must belong to the selected source class. Unknown
    boundaries accumulate as gaps without hiding independent source joins.
    """
    from ue_stage2_material_instance_chain import struct_fields, array_entries
    calls, spawns, gaps = [], [], []
    for program in programs.values():
        for op in program['operations']:
            if 'blueprint_call' in op:
                call = op['blueprint_call']
                package = packages.get(call['package'])
                callee = programs.get(call['package'])
                if not package or not callee:
                    gaps.append(dict(node=op['node'],reason='OWNER_HELPER_SOURCE_PACKAGE_UNASSESSED'))
                    continue
                objects = {o['path']:o for o in package['objects']}
                graphs = [g for g in callee['reachability']['roots']
                          if g.rsplit(':',1)[-1].split('.')[0] == call['function']]
                if len(graphs) != 1:
                    gaps.append(dict(node=op['node'],reason='OWNER_HELPER_ENTRY_UNASSESSED'))
                    continue
                entry = graphs[0]
                graph_path = entry.rsplit('.',1)[0]
                graph = objects.get(graph_path)
                if not graph or typed_properties(graph)['GraphGuid']['value_ue_text'] != call['guid']:
                    gaps.append(dict(node=op['node'],reason='OWNER_HELPER_GRAPH_GUID_CHANGED'))
                    continue
                source_entry = next(n for g in original_blueprint_topology(package)['authored_graphs']
                                    for n in g['nodes'] if n['path'] == entry)
                params = [p for p in source_entry['pins'] if p['direction']=='OUTPUT'
                          and p['type']['PinCategory']['value_ue_text']!='exec']
                inputs = {p['name']:p for p in op['pins'] if p['direction']=='INPUT'
                          and p['type']['PinCategory']['value_ue_text']!='exec' and p['name']!='self'}
                if set(inputs) != {p['name'] for p in params}:
                    gaps.append(dict(node=op['node'],reason='OWNER_HELPER_ARGUMENT_INTERFACE_CHANGED'))
                    continue
                calls.append(dict(node=op['node'],callee=call,entry=entry,
                    arguments=[dict(caller=inputs[p['name']],callee=p) for p in params],
                    world_context='Current caller __WorldContext port; not the BlueprintFunctionLibrary CDO'))
            if 'spawned_package' in op:
                target=op['spawned_package'];package=packages.get(target)
                if not package or target not in programs:
                    gaps.append(dict(node=op['node'],reason='OWNER_SPAWNED_BLUEPRINT_UNASSESSED'))
                    continue
                bp=next(o for o in package['objects'] if o['class']=='/Script/Engine.Blueprint')
                values=typed_properties(bp)
                declared={v.get('VarName','').strip('"'):v for v in
                    (struct_fields(t) for t in array_entries(values.get('NewVariables',{}).get('value_ue_text','')))}
                exposed={name:v for name,v in declared.items() if
                    any(struct_fields(t).get('DataKey','').strip('"')=='ExposeOnSpawn' and
                        struct_fields(t).get('DataValue','').strip('"')=='true' for t in
                        array_entries(v.get('MetaDataArray','')))}
                provided={p['name']:p for p in op['pins'] if p['direction']=='INPUT' and p['name'] in exposed}
                if set(provided)!=set(exposed):
                    gaps.append(dict(node=op['node'],reason='OWNER_EXPOSED_SPAWN_INPUT_MISSING'))
                    continue
                spawns.append(dict(node=op['node'],source_class=target,
                    exposed_assignments=[dict(name=name,pin=provided[name],declaration=exposed[name]) for name in provided],
                    order='BeginDeferredActorSpawnFromClass -> current exposed property assignments -> FinishSpawningActor -> callee construction/component registration/BeginPlay'))
    return dict(helper_calls=calls,spawns=spawns,gaps=gaps,proof_credit=0,
        remaining='Source interfaces joined; native compiler/operation/current-state certification still required')


def source_linear_timeline_curve(track):
    """Decode the actual saved unweighted linear curves of this caller bundle.

    Defaults are native FRichCurveKey defaults, not equally spaced inferred
    keys. Unsupported interpolation is a diagnostic, never a visual fallback.
    """
    import math
    from ue_stage2_material_instance_chain import struct_fields, array_entries
    if track['kind'] != 'CurveFloat':
        raise ValueError('OWNER_TIMELINE_CURVE_KIND_RULE_REQUIRED')
    props=track['curve_properties']['FloatCurve']
    fields=struct_fields(props['value_ue_text'])
    keys=[]
    for entry in array_entries(fields.get('Keys','')):
        row=struct_fields(entry)
        if (row.get('InterpMode','RCIM_Linear')!='RCIM_Linear' or
                row.get('TangentWeightMode','RCTWM_WeightedNone')!='RCTWM_WeightedNone'):
            raise ValueError('OWNER_TIMELINE_NONLINEAR_CURVE_RULE_REQUIRED')
        key=dict(time=float(row.get('Time','0')),value=float(row.get('Value','0')),mode='Linear')
        if not all(math.isfinite(v) for v in (key['time'],key['value'])):
            raise ValueError('OWNER_TIMELINE_CURVE_NONFINITE')
        keys.append(key)
    if not keys or any(a['time']>b['time'] for a,b in zip(keys,keys[1:])):
        raise ValueError('OWNER_TIMELINE_CURVE_KEYS_MISSING_OR_UNSORTED')
    if (fields.get('PreInfinityExtrap')!='RCCE_Constant' or
            fields.get('PostInfinityExtrap')!='RCCE_Constant'):
        raise ValueError('OWNER_TIMELINE_EXTRAPOLATION_RULE_REQUIRED')
    return dict(keys=keys,pre='Constant',post='Constant',source=props,
                scope='Nonempty linear keys; saved DefaultValue does not replace key evaluation')


def source_owner_semantic_packet(audit, packages, source_root):
    """Whole saved caller bundle joined to the separately verified native rules.

    A callable program is a source contract over current ports, not an observed
    execution. This validates every independent boundary before any publisher
    can use it. Unknown operations/replication/curve modes remain explicit gaps.
    """
    from ue_stage2_status_ready import digest
    export_cache=source_root.parent.parent/'stage2_export_cache'
    for package,topology in audit['original_epoch_blueprints'].items():
        authority=topology['provenance'];member=authority['member']
        if (authority['source_archive_sha256']!=EXPORT_SHA or
                not re.fullmatch(r'packages/[0-9a-f]{32}\.json',member)):
            raise ValueError('OWNER_SEMANTIC_ORIGINAL_AUTHORITY_CHANGED')
        path=export_cache/member
        if (sha(path.read_bytes())!=authority['current_projected_cache_sha256'] or
                cache_tool.read_cached(path)!=packages.get(package)):
            raise ValueError('OWNER_SEMANTIC_SOURCE_DOCUMENT_CHANGED:'+package)
    native=native_activation_contract(source_root)
    compiler=verified_execution_compiler_rules(source_root)
    effects=verified_owner_side_effect_rules(source_root)
    values=verify_owner_value_sources(source_root)
    programs={p:source_owner_operation_inventory(t,packages[p])
              for p,t in audit['original_epoch_blueprints'].items()}
    boundaries=source_owner_callee_bindings(programs,packages)
    gaps=[r for p in programs.values() for r in p['gaps']]+boundaries['gaps']
    operation_rules={
        'SpawnDecalAtLocation':effects['rules']['decal_spawn'],
        'SetFadeIn':effects['rules']['decal_fade'],
        'SetFadeOut':effects['rules']['decal_fade'],
        'CreateDynamicMaterialInstance':effects['rules']['material_instance'],
        'SetDecalMaterial':effects['rules']['decal_fade'],
        'SetScalarParameterValue':effects['rules']['scalar_parameter'],
        'Activate':native['activation_guards']+'; '+native['activation_order']+'; '+native['controller'],
        'Deactivate':native['deactivation'],
        'SetAsset':values['rules']['asset_change'],
        'SetCastShadow':effects['rules']['shadow_flag'],
        'PlayWorldCameraShake':effects['rules']['camera_shake'],
        'Delay':'World/duplicate callback-target+compiler UUID guards from KismetSystemLibrary; source DelayAction remaining-=actual elapsed, <=0 resumes compiled continuation. Sequence sibling threads remain independent.',
        'K2_GetActorLocation':values['rules']['native_values'],
        'K2_DestroyActor':'Actor.cpp K2_DestroyActor calls current actor Destroy; already-pending is idempotent, otherwise current world owns DestroyActor acceptance. No unconditional immediate kill-all.',
        'MakeVector':values['rules']['native_values'],
        'Add_DoubleDouble':values['rules']['native_values'],
    }
    caller_rules={
        'CURRENT_CALL_CONTEXT':values['rules']['current_self'],
        'SAVED_PIN_ORDER_INDEPENDENT_LATENT_BRANCHES':compiler['rules']['sequence'],
        'SOURCE_NATIVE_EVENT_DISPATCH_NOT_WORLD_T0':'Actor.cpp guarded DispatchBeginPlay calls registered components BeginPlay before ReceiveBeginPlay; the saved event closure starts only when source native dispatch occurs, not at fabricated world time0.',
        'SOURCE_CALLER_ARGUMENT_FRAME_AND_WORLD_CONTEXT':compiler['rules']['static_entry_context']+'; '+compiler['rules']['implicit_context'],
        'EXACT_TEMPLATE_CONTROL_TRACK_CALLBACK_CURRENT_TICK_RULES':effects['rules']['timeline']+'; '+values['rules']['timeline_control']+'; '+values['rules']['timeline_length'],
        'JOIN_CALLEE_ENTRY_ARGUMENTS_AND_RETURN_TO_SOURCE_GRAPH':compiler['rules']['static_context_expansion']+'; '+compiler['rules']['static_entry_context'],
        'DEFERRED_SPAWN_EXPOSED_WRITES_FINISH_CALLEE_COMPONENT_LIFECYCLE':effects['rules']['deferred_spawn']+'; '+values['rules']['spawn'],
        'NATIVE_WRITABLE_PROPERTY_EXACT_TYPE_AND_TARGET_BINDING':values['rules']['member_write']+'; '+values['rules']['native_member_type'],
    }
    for p,program in programs.items():
        for op in program['operations']:
            if 'native_operation' in op:
                op['source_rule']=operation_rules[op['native_operation']]
            elif 'member_binding' in op and 'semantic_requirement' not in op:
                setter=op['node_class'].endswith('.K2Node_VariableSet')
                declaration=op['member_binding']['declaration']
                if 'PropertyFlags' in declaration and int(declaration['PropertyFlags'])&0x20:
                    gaps.append(dict(node=op['node'],reason='OWNER_REPLICATED_MEMBER_RULE_REQUIRED'))
                op['source_rule']=values['rules']['member_write' if setter else 'member_read']
            elif op.get('semantic_requirement') in caller_rules:
                op['source_rule']=caller_rules[op['semantic_requirement']]
            else:
                gaps.append(dict(node=op['node'],reason='OWNER_CALLER_RULE_UNASSESSED'))
        for timeline in program['timelines']:
            props={k:v['value_ue_text'] for k,v in timeline['template_properties'].items()}
            if (props['LengthMode']!='TL_TimelineLength' or props['bLoop']!='False' or
                    props['bReplicated']!='False' or props['bIgnoreTimeDilation']!='False'):
                gaps.append(dict(node=timeline['node'],reason='OWNER_TIMELINE_POLICY_RULE_REQUIRED'))
            for track in timeline['tracks']:
                try:track['curve_source_rule']=source_linear_timeline_curve(track)
                except ValueError as error:gaps.append(dict(node=timeline['node'],reason=str(error)))
        program['source_program_sha256']=digest(program)
    actor='Engine/Source/Runtime/Engine/Private/Actor.cpp'
    actor_hash='0d9910af79244d32529ebcc082bcb387f5824ed01da6a3fc713bb352bea6421d'
    if sha((source_root/actor).read_bytes())!=actor_hash:
        raise ValueError('OWNER_SEMANTIC_ACTOR_SOURCE_CHANGED')
    sources={**SOURCES,**ACTIVATION_SOURCES,**COMPILER_SOURCES,**effects['sources'],**values['sources'],actor:actor_hash}
    return dict(schema='SOLUM_UE511_OWNER_SOURCE_PROGRAM_V1',commit=COMMIT,
        archive_sha256=EXPORT_SHA,programs=programs,boundaries=boundaries,gaps=gaps,
        native=native,compiler=compiler,source_hashes=sources,curve_sources=values['curve_sources'],
        source_contract='CONDITIONAL_SOURCE_PROGRAM_JOINED' if not gaps else 'INCOMPLETE_NATIVE_CALLER_CLOSURE',
        execution='NOT_TESTED',visual='NOT_TESTED',proof_credit=0)


def publish_bound_blueprint_activation(data, audit, packet, source_root):
    """Publish conditional authored activation semantics, not live execution.

    This publisher requires the native/caller composition, not only an enum or
    an inventory of known node classes. Effects without a saved component/owner
    stay separate: no invented placed actor for an otherwise unowned asset.
    """
    from ue_stage2_status_ready import digest, publish_version_proof, version_rule_proven
    if data['stage2_native_source_batch']['ue_commit']!=COMMIT:
        raise ValueError('OWNER_BOUND_SOURCE_VERSION_CHANGED')
    if (packet['schema']!='SOLUM_UE511_OWNER_SOURCE_PROGRAM_V1' or
            packet['commit']!=COMMIT or packet['archive_sha256']!=EXPORT_SHA or
            packet['gaps'] or packet['source_contract']!='CONDITIONAL_SOURCE_PROGRAM_JOINED'):
        raise ValueError('OWNER_BOUND_SOURCE_PACKET_INCOMPLETE')
    # Rebuild the parametric source packet from the already verified compact
    # source, not from a mutable caller claim. Never rescan the raw archive.
    cache=source_root.parent.parent/'stage2_export_cache'
    packages={p:cache_tool.read_cached(cache/t['provenance']['member'])
              for p,t in audit['original_epoch_blueprints'].items()}
    if digest(source_owner_semantic_packet(audit,packages,source_root)) != digest(packet):
        raise ValueError('OWNER_BOUND_SOURCE_PACKET_CHANGED')
    items=data['stage2_active_dependency_worklist']['items'];prepared=[];deferred=[]
    native=packet['native'];programs=packet['programs']
    for requirement in audit['owner_requirements']:
        effect=requirement['effect'];key='SYSTEM_OWNER_ACTIVATION::'+effect
        if version_rule_proven(items[key]['control']['version_proofs'].get(VERSION,{})):continue
        owners=requirement['owner_packages']
        components=[c for c in audit['components'] if c['effect']==effect]
        if not owners or not components:
            deferred.append(dict(key=key,reason='NO_AUTHORED_COMPONENT_OWNER_REQUIRES_DYNAMIC_CALLER_OR_EXTERNAL_API_RULE'))
            continue
        selected=[p for p in owners if p!='/Game/Barbar/Maps/Showcase']
        if any(p not in programs for p in selected):
            raise ValueError('OWNER_BOUND_SOURCE_PROGRAM_MISSING')
        proofs=[]
        for component in components:
            proof=items['SOURCE_COMPONENT_INSTANCE::'+component['path']]['control']['version_proofs'].get(VERSION,{})
            if not version_rule_proven(proof):
                raise ValueError('OWNER_BOUND_COMPONENT_SOURCE_UNPROVEN')
            proofs.append(dict(component=component['path'],proof=proof['id'],generation=proof['generation']))
        rule=dict(
            inputs='Exact original saved owner graphs, typed current caller frames/components/world and native activation state; complete conditional control/data source programs with joined helper and deferred-spawn boundaries',
            defaults_overrides={'saved_components':[c['typed_properties'] for c in components],
                'owner_packages':owners,'source_programs':{p:programs[p]['source_program_sha256'] for p in selected}},
            branch=native['activation_guards']+'; current resolved Asset, component targets, Reset values and owner dispatch are mandatory ports. A SetAsset override changes selected system; static component default is not forced back. Unknown/unbound runtime ports do not authorize guessed execution',
            ordering='Exact saved producer/consumer edges and native opcode rules in shared source program. Sequence preserves saved pin order and independent latent siblings. Helper arguments join source entry GUID; exposed deferred-spawn writes precede construction. Track values/property writes precede Update; terminal Update precedes Finished. '+native['activation_order'],
            time='Source Actor component registration/guarded BeginPlay/construction and current world latent dispatch, not t0. Delay uses actual elapsed seconds and compiler UUID/callback identity. Six saved nonloop timelines use native controls/actual length, sparse-key defaults and independent curve/Finished timing; no resampling into uniform life phases',
            units='Native current world/system seconds; UE centimeter/rotator-degree transforms. Source doubles retained through member/math flow; native InitialSpeed float conversion preserved, no implicit fixed-speed assumption',
            space='Current self/actor root/component transforms and supplied helper world-context; original SCS bindings already independently proven. World-space decal spawn and camera-query origins follow actual connected source values',
            rng='No additional Blueprint RNG; native component seed/offset passed before controller initialization. Camera shake consumes current typed class/controller ports, not an invented particle RNG',
            state=native['controller']+'; '+native['deactivation']+'; Source assignment/MID/material/decal/native SetAsset mutation follows each exact bound opcode. No cache of current self/member values',
            outputs='Conditional native system activation/deactivation/reset and saved owner-side requests, given declared current source inputs. Not measured SOLUM calls or an unconditional actor-start schedule',
            side_effects='All reachable owner actions retained: MID scalar/material writes, decal create/fade, dynamic asset swap, shadow flag, deferred spawn, camera request and actor destroy where authored; unknown caller operations reject instead of disappearing',
            resource_binding={'effect':effect,'component_proofs':proofs,
                'source_programs':{p:programs[p]['source_program_sha256'] for p in selected},
                'shared_packet_sha256':digest(packet),'boundary_sha256':digest(packet['boundaries']),
                'shared_packet_field':'stage2_warrior_owner_semantic_program_v1'},
            typed_external_inputs=native['dynamic_ports']+[
                dict(name='current_source_caller_frame',type='typed owner members/self, linked/native context and valid resources, source actor life/world/camera managers plus latent UUID/callback/elapsed-time and component tick delta',owner='source actor/world and Blueprint compiler',update='construction/event/latent/component/world tick',consumer='bound conditional source programs'),
                dict(name='current_non_activation_consumers',type='current native root transform, collision/spawn policy and camera/postprocess class execution state',owner='native world/movement/camera consumers',update='native current world tick',consumer='owner value/side-effect API ports; not particle-renderer parity')],
            proof_scope='SOURCE_OWNER_ACTIVATION_CONTROL_AND_API_SIDE_EFFECTS_NOT_FULL_WORLD_SIMULATION_OR_TARGET_EXECUTION',
            execution='NOT_TESTED',visual='NOT_TESTED')
        prepared.append((key,rule,proofs))
    data['stage2_warrior_owner_semantic_program_v1']=packet
    refs=['UE_COMMIT:'+COMMIT,'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,
          'SHARED_OWNER_SOURCE_PROGRAM_SHA256:'+digest(packet)]
    refs += [path+':sha256='+value for path,value in packet['source_hashes'].items()]
    published=[]
    for key,rule,proofs in prepared:
        publish_version_proof(data,key,VERSION,rule,refs+['COMPONENT_PROOF:'+p['proof'] for p in proofs],
            ['test_ue_stage2_owner_activation_completion_contract.py:SavedOwnerSourcePackets'],
            'ue_stage2_bound_blueprint_activation_v1')
        published.append(key)
    return dict(published=published,deferred=deferred)


def dynamic_asset_caller_bindings(packet):
    """Join exposed resource writes to the callee's actual SetAsset read.

    A component's serialized Asset is not its post-BeginPlay Asset. This is
    source dataflow only: it neither creates a world actor nor skips its guards.
    Unknown or linked resource expressions need their own producer contract.
    """
    from ue_source_resource_inventory import references
    bindings = []
    for spawn in packet['boundaries']['spawns']:
        program = packet['programs'][spawn['source_class']]
        outputs = {p['identity']: op for op in program['operations']
                   for p in op['pins'] if p['direction'] == 'OUTPUT'}
        for assignment in spawn['exposed_assignments']:
            pin, declaration = assignment['pin'], assignment['declaration']
            if (pin['linked_owner_pin_guids'] or
                    not pin['default_object_path'].startswith('/Game/') or
                    'NiagaraSystem' not in declaration['VarType']):
                continue
            for op in program['operations']:
                if op.get('native_operation') != 'SetAsset':
                    continue
                inputs = {p['name']: p for p in op['pins'] if p['direction'] == 'INPUT'}
                asset, target = inputs.get('InAsset'), inputs.get('self')
                if not asset or not target:
                    raise ValueError('DYNAMIC_ASSET_CALL_INPUT_MISSING')
                if len(asset['linked_owner_pin_guids']) != 1 or len(target['linked_owner_pin_guids']) != 1:
                    raise ValueError('DYNAMIC_ASSET_PRODUCER_AMBIGUOUS')
                read = outputs.get(asset['linked_owner_pin_guids'][0])
                component = outputs.get(target['linked_owner_pin_guids'][0])
                if not read or not component:
                    raise ValueError('DYNAMIC_ASSET_PRODUCER_MISSING')
                member = read.get('member_binding', {})
                if member.get('kind') != 'CURRENT_AUTHORED_MEMBER' or member['declaration'] != declaration:
                    continue
                bound = component.get('member_binding', {})
                if bound.get('kind') != 'CURRENT_SCS_COMPONENT':
                    raise ValueError('DYNAMIC_ASSET_COMPONENT_BINDING_REQUIRED')
                bindings.append(dict(effect=pin['default_object_path'], caller=spawn['node'],
                    callee=spawn['source_class'], assignment=assignment,
                    resource_read=read['node'], set_asset=op['node'],
                    component=references(bound['declaration']['template'])[0],
                    component_declaration=bound['declaration'],
                    callee_program_sha256=program['source_program_sha256']))
    return bindings


def publish_dynamic_asset_activation(data, audit, packet, source_root):
    """Promote only exact authored dynamic callers, never unowned systems."""
    from ue_stage2_status_ready import digest, publish_version_proof, version_rule_proven
    cache = source_root.parent.parent / 'stage2_export_cache'
    packages = {p: cache_tool.read_cached(cache/t['provenance']['member'])
                for p, t in audit['original_epoch_blueprints'].items()}
    if digest(source_owner_semantic_packet(audit, packages, source_root)) != digest(packet) or packet['gaps']:
        raise ValueError('DYNAMIC_ASSET_SOURCE_PACKET_CHANGED')
    items = data['stage2_active_dependency_worklist']['items']
    prepared = []
    for binding in dynamic_asset_caller_bindings(packet):
        key = 'SYSTEM_OWNER_ACTIVATION::' + binding['effect']
        if key not in items or version_rule_proven(items[key]['control']['version_proofs'].get(VERSION, {})):
            continue
        cp = items['SOURCE_COMPONENT_INSTANCE::'+binding['component']]['control']['version_proofs'].get(VERSION, {})
        if not version_rule_proven(cp):
            raise ValueError('DYNAMIC_ASSET_COMPONENT_UNPROVEN')
        owner = binding['caller'].split('.', 1)[0]
        if owner not in packet['programs']:
            raise ValueError('DYNAMIC_ASSET_CALLER_PROGRAM_UNPROVEN')
        rule = dict(
            inputs='Exact original saved exposed NiagaraSystem assignment, deferred spawn arguments and native current actor/component/world ports',
            defaults_overrides=binding,
            branch='Authored caller control/data program must reach deferred spawn. Assign exposed resource before FinishSpawningActor. BeginPlay SetAsset reads the current member; static Niagara template Asset is not the selected post-swap system',
            ordering='Bound source caller -> deferred allocation -> exposed property writes -> construction/component registration/BeginPlay -> exact SetAsset target and Reset flag -> native activation/deactivation/latent-destroy guards',
            time='Actual guarded world BeginPlay and current source latent elapsed-time; not a fabricated t0 spawn. Component may have its default resource before the authored SetAsset event',
            units='Source UE centimeters/seconds, doubles retained until exact native casts',
            space='Existing proven SCS component and supplied deferred-spawn transform/current world origin',
            rng='Current native seed/offset, no additional caller RNG',
            state=packet['native']['controller']+'; '+packet['native']['deactivation'],
            outputs='Conditional source dynamic resource activation for the authored caller; no live actor or rendered parity claim',
            side_effects='Exact SetAsset mutation plus already bound caller delay/deactivation/destroy/native side effects',
            resource_binding=dict(binding=binding, shared_packet_sha256=digest(packet), component_proof=cp['id']),
            typed_external_inputs=packet['native']['dynamic_ports'],
            proof_scope='SOURCE_DYNAMIC_CALLER_ACTIVATION_NOT_FULL_WORLD_SIMULATION_OR_TARGET_EXECUTION',
            execution='NOT_TESTED', visual='NOT_TESTED')
        prepared.append((key, rule, cp['id']))
    for key, rule, proof in prepared:
        publish_version_proof(data, key, VERSION, rule,
            ['UE_COMMIT:'+COMMIT, 'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,
             'SHARED_OWNER_SOURCE_PROGRAM_SHA256:'+digest(packet), 'COMPONENT_PROOF:'+proof],
            ['test_ue_stage2_owner_activation_completion_contract.py:DynamicAssetCallerTests'],
            'ue_stage2_dynamic_asset_source_activation_v1')
    return [key for key, _, _ in prepared]


STANDALONE_LIBRARY = ('Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraFunctionLibrary.cpp',
                      '23f73951b592a72b7ff59c4be3f5e911bc0418b3cee53b52e6b78bfea082bd7d')


def standalone_source_activation_boundary(data, audit, packet, source_root):
    """An unowned NiagaraSystem is a callable asset, not an invented actor.

    Source completeness here means a known conditional native API over a
    mandatory caller frame. It does not establish that a game called it or
    authorize guessing that frame in a SOLUM implementation.
    """
    from ue_stage2_status_ready import digest
    if data['stage2_native_source_batch']['ue_commit'] != COMMIT:
        raise ValueError('STANDALONE_OWNER_SOURCE_VERSION_CHANGED')
    cache = source_root.parent.parent/'stage2_export_cache'
    packages = {p:cache_tool.read_cached(cache/t['provenance']['member'])
                for p,t in audit['original_epoch_blueprints'].items()}
    if digest(source_owner_semantic_packet(audit,packages,source_root)) != digest(packet) or packet['gaps']:
        raise ValueError('STANDALONE_OWNER_CALLER_PACKET_CHANGED')
    relative, expected = STANDALONE_LIBRARY
    if sha((source_root/relative).read_bytes()) != expected:
        raise ValueError('STANDALONE_OWNER_NATIVE_LIBRARY_CHANGED')
    body = (source_root/relative).read_text()
    if any(s not in body for s in (
            'UNiagaraFunctionLibrary::SpawnSystemAtLocationWithParams',
            'Cast<UNiagaraSystem>(SpawnParams.SystemTemplate)',
            'EGetWorldErrorMode::LogAndReturnNull',
            'NiagaraSystem->AllowCullingForLocalPlayers() || bIsPlayerEffect == false',
            'WorldManager->ShouldPreCull(NiagaraSystem, SpawnParams.Location)',
            'NiagaraComponent->bAutoActivate = false;',
            'NiagaraComponent->SetAutoDestroy(bAutoDestroy);',
            'PSC->SetAbsolute(true, true, true);',
            'PSC->SetWorldLocationAndRotation(SpawnParams.Location, SpawnParams.Rotation);',
            'PSC->SetRelativeScale3D(SpawnParams.Scale);',
            'PSC->Activate(true);')):
        raise ValueError('STANDALONE_OWNER_NATIVE_API_RULE_CHANGED')
    dynamic = {r['effect'] for r in dynamic_asset_caller_bindings(packet)}
    current_refs = {}
    for package, program in packet['programs'].items():
        for op in program['operations']:
            for pin in op['pins']:
                path = pin['default_object_path']
                if path.startswith('/Game/'):
                    current_refs.setdefault(path,[]).append(dict(package=package,node=op['node'],pin=pin['identity']))
    known = {e['asset_path'] for e in data['effects']}
    boundaries = []
    for requirement in audit['owner_requirements']:
        effect = requirement['effect']
        if requirement['owner_packages'] or requirement['component_paths'] or effect in dynamic:
            continue
        if (effect not in known or effect in current_refs or
                any(c['effect']==effect for c in audit['components'])):
            raise ValueError('STANDALONE_OWNER_AUTHORED_CALLER_OR_COMPONENT_UNASSESSED')
        boundaries.append(dict(effect=effect,owner_kind='EXTERNAL_CALLER_BOUNDARY',
            source_entry='UNiagaraFunctionLibrary::SpawnSystemAtLocationWithParams',
            authored_owner_scope='No authored component/caller in the selected original export and reachable owner source packet; not an assertion about every game/project outside the export',
            mandatory_frame='Fully initialized actual FFXSystemSpawnParameters/current world frame, including SystemTemplate,WorldContextObject,Location,Rotation,Scale,AutoDestroy,AutoActivate,PoolingMethod,PreCullCheck,IsPlayerEffect; no inferred constructor defaults or t0',
            state='CALLABLE_SOURCE_INTERFACE_KNOWN_BUT_CURRENT_INVOCATION_NOT_OBSERVED',
            observed_spawn=False))
    native = native_activation_contract(source_root)
    return dict(schema='SOLUM_UE511_STANDALONE_SOURCE_ACTIVATION_V1',commit=COMMIT,
        original_archive_sha256=EXPORT_SHA, library=dict(path=relative,sha256=expected),
        caller_source_packet_sha256=digest(packet),boundaries=boundaries,native=native,
        api_rules={
            'guards':'Cast supplied template to NiagaraSystem; null returns null. Resolve current WorldContext with LogAndReturnNull; null world returns null. PreCull only when requested and AllowCullingForLocalPlayers OR !IsPlayerEffect; actual native world-manager result owns decision',
            'allocation':'CreateNiagaraSystem guards CanEverRender/world/not dedicated server. Pooling None still checks ShouldForceAutoPooling: native world pool may allocate AutoRelease; otherwise NewObject uses actor/world outer then SetAsset,AutoActivate=false,AutoDestroy,AllowAnyoneDestroy=true,VisibleInRayTracing=false. Explicit pooling delegates to native world pool with actual method; no guessed pooled state',
            'setup':'Given successful native factory result, set local-player force if requested; editor wait-for-compilation follows GIsAutomationTesting. Register with current world if not registered; absolute location/rotation/scale true; apply current world location/rotation and relative scale; only explicit AutoActivate invokes Activate(true)',
            'return':'Actual current allocated/pooled component or null. A native API return is not proof of current emitted/rendered particles; native readiness/controller/completion guards still apply',
            'current_ports':'Native world-manager pre-cull and pool factory,settings policy,component constructor/history,registration and world lifecycle remain named typed external owner APIs. Their current results/state are required,not invented. Invalid/unavailable ports block implementation admission; this boundary does not implement Unreal world/pooling or create a second SOLUM manager'},
        execution='NOT_TESTED',visual='NOT_TESTED',proof_credit=0)


def publish_standalone_activation_boundary(data,audit,packet,source_root,boundary):
    from ue_stage2_status_ready import digest,publish_version_proof,version_rule_proven
    if digest(standalone_source_activation_boundary(data,audit,packet,source_root)) != digest(boundary):
        raise ValueError('STANDALONE_OWNER_SOURCE_BOUNDARY_CHANGED')
    items=data['stage2_active_dependency_worklist']['items'];prepared=[]
    for entry in boundary['boundaries']:
        key='SYSTEM_OWNER_ACTIVATION::'+entry['effect']
        if version_rule_proven(items[key]['control']['version_proofs'].get(VERSION,{})):
            continue
        rule=dict(
            inputs='Standalone canonical NiagaraSystem asset and mandatory actual source caller/native world/component frame; no saved owner invented',
            defaults_overrides=entry,
            branch=boundary['api_rules']['guards'],ordering=boundary['api_rules']['allocation']+'; '+boundary['api_rules']['setup']+'; '+boundary['native']['activation_order'],
            time='Source caller invocation/world registration/readiness clocks; no authored delay or automatic t0 start exists in this exported asset boundary',
            units='Supplied source world transform in UE centimeters/degrees and scale; current source world/system seconds',
            space='Native absolute location/rotation/scale setup with caller-supplied current world pose; no phantom owner attachment',
            rng='Actual factory component seed/override/controller history passed into proven native activation; no new guessed asset seed',
            state=boundary['native']['controller']+'; '+boundary['native']['deactivation'],
            outputs=boundary['api_rules']['return'],
            side_effects='Conditional native component allocation/pooling/registration/transform and reset activation; no authored Blueprint side effects claimed',
            resource_binding=dict(effect=entry['effect'],source_boundary_sha256=digest(boundary),shared_packet_field='stage2_warrior_standalone_source_activation_v1'),
            typed_external_inputs=boundary['native']['dynamic_ports']+[
                dict(name='source_spawn_frame',type=entry['mandatory_frame'],owner='external source caller',update='explicit call',consumer=entry['source_entry']),
                dict(name='source_native_factory_and_world_policy',type=boundary['api_rules']['current_ports'],owner='source native world/pool/component factory',update='current call/world policy/history',consumer='CreateNiagaraSystem and ActivateInternal')],
            proof_scope='STANDALONE_CONDITIONAL_SOURCE_API_NOT_OBSERVED_GAMEPLAY_SPAWN_OR_SOLUM_WORLD_INTEGRATION',
            execution='NOT_TESTED',visual='NOT_TESTED')
        prepared.append((key,rule))
    data['stage2_warrior_standalone_source_activation_v1']=boundary
    for key,rule in prepared:
        publish_version_proof(data,key,VERSION,rule,
            ['UE_COMMIT:'+COMMIT,'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,
             boundary['library']['path']+':sha256='+boundary['library']['sha256'],
             'STANDALONE_BOUNDARY_SHA256:'+digest(boundary)],
            ['test_ue_stage2_owner_activation_completion_contract.py:StandaloneBoundaryTests'],
            'ue_stage2_standalone_conditional_source_activation_v1')
    return [key for key,_ in prepared]


def source_scs_hierarchy(package):
    """Resolve saved construction parents in source order, not world transforms."""
    objects = {o['path']: o for o in package['objects']}
    blueprints = [o for o in objects.values() if o['class'] == '/Script/Engine.Blueprint']
    if len(blueprints) != 1:
        raise ValueError('OWNER_SCS_BLUEPRINT_COUNT')
    bp = typed_properties(blueprints[0])
    refs = object_references(bp.get('SimpleConstructionScript', {}).get('value_ue_text', ''))
    if not refs:
        return dict(state='NO_DECLARED_SCS', nodes=[], proof_credit=0)
    if len(refs) != 1 or refs[0] not in objects:
        raise ValueError('OWNER_SCS_DECLARATION_MISSING')
    scs = objects[refs[0]]
    if scs['class'] != '/Script/Engine.SimpleConstructionScript':
        raise ValueError('OWNER_SCS_CLASS_CHANGED')
    props = typed_properties(scs)
    roots = object_references(props['RootNodes']['value_ue_text'])
    all_nodes = object_references(props['AllNodes']['value_ue_text'])
    rows, seen, ancestors, names = [], set(), set(), set()

    def visit(path, parent):
        if path in ancestors:
            raise ValueError('OWNER_SCS_CYCLE')
        if path in seen:
            raise ValueError('OWNER_SCS_MULTIPLE_PARENTS')
        node = objects.get(path)
        if node is None or node['class'] != '/Script/Engine.SCS_Node':
            raise ValueError('OWNER_SCS_NODE_MISSING:' + path)
        seen.add(path)
        ancestors.add(path)
        values = typed_properties(node)
        template = object_references(values['ComponentTemplate']['value_ue_text'])
        if len(template) != 1 or template[0] not in objects:
            raise ValueError('OWNER_SCS_TEMPLATE_MISSING:' + path)
        name = values['InternalVariableName']['value_ue_text']
        if name != 'None' and name in names:
            raise ValueError('OWNER_SCS_DUPLICATE_VARIABLE')
        names.add(name)
        rows.append(dict(node=path, parent_node=parent, variable=name,
                         template=template[0], node_properties=values,
                         template_properties=typed_properties(objects[template[0]])))
        for child in object_references(values['ChildNodes']['value_ue_text']):
            visit(child, path)
        ancestors.remove(path)

    for root in roots:
        visit(root, None)
    if len(all_nodes) != len(set(all_nodes)) or seen != set(all_nodes):
        raise ValueError('OWNER_SCS_ALL_NODES_CLOSURE_CHANGED')
    return dict(state='AUTHORED_PARENT_ORDER_RESOLVED_NOT_WORLD_INSTANCE',
                scs=scs['path'], parent_class=bp['ParentClass'], nodes=rows,
                root_nodes=roots, scs_properties=props,
                external_inputs=['actual actor class/inherited overrides', 'spawn RootTransform and bIsDefaultTransform',
                    'existing native/actor root', 'world initialization/registration', 'construction script side effects'],
                proof_credit=0)


def component_source_binding(component, hierarchy):
    matches = [n for n in hierarchy['nodes'] if n['template'] == component['path']]
    if len(matches) != 1:
        raise ValueError('COMPONENT_TEMPLATE_NOT_IN_SCS:' + component['path'])
    selected = matches[0]
    if selected['template_properties'] != component['typed_properties']:
        raise ValueError('COMPONENT_TYPED_TEMPLATE_CHANGED:' + component['path'])
    return selected


def publish_component_source_contract(data, audit, export_cache, source_root):
    """Certify authored component-to-SCS/current-instance input contract only.

    Current owner/world values remain explicit required ports. This does not
    certify the separate Blueprint activation or renderer/shader requirement.
    """
    from ue_stage2_status_ready import digest, publish_version_proof, version_rule_proven
    verify_source(source_root)
    extra = {
        'Engine/Source/Runtime/Engine/Private/Components/SceneComponent.cpp':
            '3edbe9d3cf4bc790323e2c4b979390701e59e1d973d466e047794d74536deaac',
        'Engine/Source/Runtime/Engine/Private/Components/ActorComponent.cpp':
            'd9467a963697318bbfc2cd95b99f01e44bc2b2f48b91ec1427e982deceea7d13',
    }
    for path, expected in extra.items():
        if sha((source_root/path).read_bytes()) != expected:
            raise ValueError('COMPONENT_OWNER_NATIVE_SOURCE_CHANGED:' + path)
    manifest = json.loads((export_cache/'manifest.json').read_bytes())
    if manifest.get('source_sha256') != EXPORT_SHA:
        raise ValueError('COMPONENT_OWNER_ARCHIVE_CHANGED')
    items = data['stage2_active_dependency_worklist']['items']
    packets, blocked, packages = [], [], {}
    for component in audit['components']:
        key = 'SOURCE_COMPONENT_INSTANCE::' + component['path']
        row = items[key]
        if VERSION not in row['source_versions'] or component['effect'] not in row['effect_refs']:
            raise ValueError('COMPONENT_OWNER_WORKLIST_CHANGED')
        if version_rule_proven(row['control']['version_proofs'][VERSION]):
            continue
        member = component['source_file']
        prior = audit['original_epoch_blueprints'].get(component['package'])
        if prior is None:
            blocked.append(dict(key=key, reason='ORIGINAL_OWNER_PACKAGE_UNASSESSED'))
            continue
        provenance = prior['provenance']
        raw = (export_cache/member).read_bytes()
        if (provenance['member'] != member or sha(raw) != provenance['current_projected_cache_sha256']
                or provenance['raw_member_sha256'] != manifest['files'][member]['source_sha256']):
            raise ValueError('COMPONENT_OWNER_ORIGINAL_CACHE_CHANGED')
        if member not in packages:
            document = cache_tool.read_cached(export_cache/member)
            if document['package'] != component['package']:
                raise ValueError('COMPONENT_OWNER_PACKAGE_CHANGED')
            packages[member] = source_scs_hierarchy(document)
        try:
            binding = component_source_binding(component, packages[member])
        except ValueError as error:
            blocked.append(dict(key=key, reason=str(error)))
            continue
        rule = dict(
            inputs='Exact authored NiagaraComponent template, typed properties and SCS node/parent order; actual actor class/root transform, instance overrides, world/controller and current execution state',
            defaults_overrides='SCS resolves actual class inheritable override before saved template; cooked fast path only with valid data and class, otherwise template creation. Authored properties are initial inputs, not current live instance. Source default/reset user-store copy then template/instance overrides uses independent typed store contract',
            branch='Actor/component creation success required. Scene component registers only in initialized world; root may use existing actor root/default root skip. AutoActivate only when registered and source world/actor initialization guards admit Activate(true). bAutoActivate=false never becomes implicit spawn',
            ordering='Create component, set creation/net addressability, OnComponentCreated, root/attachment, registration, guarded actor variable assignment, then ordered child construction. Niagara activation independent required owner-event contract; InitializeSystem creates controller with same component store/tick/seed/solo inputs',
            time='Use current world/controller tick/prerequisite history, not template age or host wallclock. Initialization marks parameter store dirty for current LWC tile. Activation/readiness may defer; exact activation/child scheduling remains separate',
            units='Relative translation stored in UE centimeters; rotation rotator degrees and scale dimensionless. Unit conversion at SOLUM boundary only, not repeatedly within parent composition',
            space='SCS child SetupAttachment(parent,AttachToName); root uses supplied RootTransform, bIsDefaultTransform copies template scale. Scene CalcNewComponentToWorld uses relative*parent socket world, then each absolute flag restores corresponding relative component. No parent returns relative. Current socket/world transform supplied by actor owner, not assumed origin',
            rng='Component RandomSeedOffset is supplied unchanged to initialized controller; this contract does not invent RNG seed or replace module RNG',
            state='Template is not a running component. Actual instance has component-owned store/controller, registration/activity/readiness/scalability/rendering state; asset change completes old instance before initialization. Lifetime/destruction and owner event inputs are not inferred from template',
            outputs='Typed source component initial state, exact SCS parent/template binding and required current-instance ports; NOT runtime activation, selected shader or device/visual proof',
            side_effects='Source component creation/registration/property assignment/controller initialization and render-state dirty marking are guarded; OnComponentCreated/registered/activation delegates follow source owners, not fabricated successful execution',
            resource_binding=dict(component=component, scs_binding=binding, scs_parent_class=packages[member]['parent_class'], provenance=provenance),
            typed_external_inputs=[
                dict(name='actual_actor_instance', type='actor class/root transform/world registration and inheritance state', owner='SCS/actor creation', update='construction or class/instance revision', consumer='SCS template resolution and component attachment'),
                dict(name='current_component_transform', type='FTransform plus socket/absolute flags/LWC tile', owner='SceneComponent parent hierarchy', update='transform/parent/socket revision', consumer='Niagara system instance and particle space conversion'),
                dict(name='current_component_activation', type='reset/activity/readiness/scalability/controller state', owner='NiagaraComponent and Blueprint caller', update='registration/caller/readiness tick', consumer='InitializeSystem/ActivateInternal'),
                dict(name='current_parameters', type='typed component OverrideParameters/template/instance/runtime setters', owner='Niagara user parameter store', update='copy/reset/setter/dirty propagation', consumer='controller bound simulation contexts')],
            separate_required=['SYSTEM_OWNER_ACTIVATION', 'MATERIAL_COOK_EFFECT'], execution='NOT_TESTED', visual='NOT_TESTED')
        refs = ['UE_COMMIT:'+COMMIT, 'ORIGINAL_COMPONENT_BINDING_SHA256:'+digest(binding)]
        refs.extend(path+':sha256='+value for path,value in {**SOURCES, **extra}.items())
        refs.append('ORIGINAL_OWNER_PROVENANCE_SHA256:'+digest(provenance))
        publish_version_proof(data, key, VERSION, rule, refs,
            ['tools/ue_asset_tool/tests/test_ue_stage2_owner_activation_completion_contract.py'],
            'ue_stage2_authored_component_source_v1')
        packets.append(key)
    return dict(keys=packets, blocked=blocked, status='AUTHORED_COMPONENT_CURRENT_PORTS_NOT_ACTIVATION', execution='NOT_TESTED')


def publish_map_component_contract(data, audit, documents, source_root):
    """Placed native NiagaraActor roots, not SCS templates or observed live actors.

    documents must come from original_packages; raw provenance is checked by the
    caller before this pure source publication. Current world values stay ports.
    """
    from ue_stage2_status_ready import digest, publish_version_proof
    verify_source(source_root)
    extra = {
        'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraActor.cpp':
        '2a9118b877206a5bfcc31dbce451542b45bb1b3e092e55309fb1c7cab0f7493a',
        'Engine/Source/Runtime/Engine/Private/Components/SceneComponent.cpp':
        '3edbe9d3cf4bc790323e2c4b979390701e59e1d973d466e047794d74536deaac',
        'Engine/Source/Runtime/Engine/Private/Components/ActorComponent.cpp':
        'd9467a963697318bbfc2cd95b99f01e44bc2b2f48b91ec1427e982deceea7d13',
    }
    for path, expected in extra.items():
        if sha((source_root/path).read_bytes()) != expected:
            raise ValueError('MAP_COMPONENT_NATIVE_SOURCE_CHANGED')
    selected = []
    for c in audit['components']:
        if c['source_file'] not in documents:
            continue
        doc = documents[c['source_file']]
        objects = {o['path']: o for o in doc['objects']}
        actor_path = c['path'].rsplit('.', 1)[0]
        actor = objects.get(actor_path)
        if not actor or actor['class'] != '/Script/Niagara.NiagaraActor':
            continue  # Blueprint actors retain their separate SCS contract.
        obj = objects.get(c['path'])
        if not obj or obj['class'] != '/Script/Niagara.NiagaraComponent':
            raise ValueError('MAP_COMPONENT_OWNER_CLASS_CHANGED')
        p, ap = typed_properties(obj), typed_properties(actor)
        if p != c['typed_properties'] or doc['package'] != c['package']:
            raise ValueError('MAP_COMPONENT_TYPED_INPUT_CHANGED')
        if ap['RootComponent']['value_ue_text'] != c['path'].rsplit('.', 1)[1]:
            raise ValueError('MAP_COMPONENT_NOT_ACTOR_ROOT')
        if p['AttachParent']['value_ue_text'] != 'None':
            raise ValueError('MAP_COMPONENT_PARENT_BRANCH_UNASSESSED')
        key = 'SOURCE_COMPONENT_INSTANCE::'+c['path']
        item = data['stage2_active_dependency_worklist']['items'][key]
        if (VERSION not in item['source_versions'] or c['effect'] not in item['effect_refs']
                or c['effect'] not in p['Asset']['value_ue_text']):
            raise ValueError('MAP_COMPONENT_EFFECT_JOIN_CHANGED')
        rule = dict(
            inputs='Exact placed native NiagaraActor and root NiagaraComponent authored typed properties; current world registration/actor initialization/controller and instance overrides are required inputs',
            defaults_overrides='ANiagaraActor constructor creates NiagaraComponent0 and sets RootComponent to it; saved component fields override class defaults. This root is not an SCS node/template. Current parameter revisions use independent typed override-store contract',
            branch='Current world/registration/actor initialization gate guarded AutoActivate(true). Saved bAutoActivate remains source bool, not unconditional successful activation. AttachParent None current authored branch; external reattachment changes current transform input',
            ordering='Native default-subobject/root creation then serialization/instance overrides; component registration and source AutoActivate guards; NiagaraActor PostRegisterAllComponents subscribes OnSystemFinished; InitializeSystem/ActivateInternal are separate owner activation requirements',
            time='Actor/component construction and registration before allowed activation; current world/controller tick supplied. No fabricated t0 or static-template lifetime',
            units='Relative translation UE centimeters, rotator degrees, scale dimensionless; seconds for owner timers',
            space='No authored parent: SceneComponent CalcNewComponentToWorld returns relative transform. Current world/parent/socket/LWC changes remain owner inputs; no assumed origin',
            rng='Saved RandomSeedOffset supplied to controller unchanged; module seed/history independent',
            state='Placed authored object is not evidence of live loaded instance. Current registration/activity/readiness/controller and parameter revision state supplied by world owner; shader/resource/activation rules independent',
            outputs='Source-derived native actor/root binding, exact authored component fields and typed dynamic ports; NOT live world/render/visual proof',
            side_effects='Guarded registration/activation and finish delegate subscription; bDestroyOnSystemFinish true schedules actor lifespan .0001s, not synchronous destruction',
            resource_binding=dict(component=c, actor_path=actor_path, actor_properties=ap,
                                  source_document_sha256=digest(doc)),
            typed_external_inputs=[
                dict(name='world_instance', type='UWorld/actor/component registration and initialization flags', owner='actor loader and ActorComponent', update='load/construction/registration', consumer='AutoActivate/InitializeSystem'),
                dict(name='current_transform', type='FTransform parent/socket/absolute flags/LWC tile', owner='SceneComponent hierarchy', update='transform/attachment revision', consumer='Niagara system spaces'),
                dict(name='current_parameters', type='typed override store and controller state', owner='NiagaraComponent caller', update='initialize/setter/dirty revision', consumer='system execution contexts')],
            separate_required=['SYSTEM_OWNER_ACTIVATION', 'MATERIAL_COOK_EFFECT'],
            execution='NOT_TESTED', visual='NOT_TESTED')
        refs = ['UE_COMMIT:'+COMMIT, 'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,
                'ORIGINAL_MAP_DOCUMENT_SHA256:'+digest(doc)]
        refs += [path+':sha256='+value for path,value in {**SOURCES, **extra}.items()]
        publish_version_proof(data,key,VERSION,rule,refs,
            ['test_ue_stage2_owner_activation_completion_contract.py'],
            'ue_stage2_placed_native_component_source_v1')
        selected.append(key)
    if not selected:
        raise ValueError('MAP_COMPONENT_SELECTED_SCOPE_EMPTY')
    return selected


ACTIVATION_SOURCES = {
    'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraSystemInstanceController.cpp':
    'ad312ab9fac85dbcd65eb5052ae64a19fabeda9bb031fd61a5d0052a1fae1387',
    'Engine/Plugins/FX/Niagara/Source/Niagara/Public/NiagaraSystemInstanceController.h':
    'c9c4059d875ac45b71c54f7cf4fdf57f8db7f1153f77618e454ffe3127d18c80',
    'Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraSystemInstance.cpp':
    '0506140ed78a83fcf9371925d207d67e7811dbc687bc199257c15993e242547f',
}


def native_activation_contract(source_root):
    verify_source(source_root)
    for path, expected in ACTIVATION_SOURCES.items():
        if sha((source_root/path).read_bytes())!=expected:
            raise ValueError('OWNER_ACTIVATION_SOURCE_CHANGED:'+path)
    return dict(
        activation_guards='Activate resets pending-ready flag/bounds, then suppression/null Asset/world CanEverRender/dedicated-server/tearing-down/registration/settings guards; changed controller Asset completes old instance. Editor compilation wait/poll before Asset and World readiness. NotReady saves bReset and enables retry tick; non-reset scalability-cull and pre-cull may reject. Already-active actual+requested Active with !Reset returns without restarting',
        activation_order='Active flag/broadcast guarded by Reset||ShouldActivate; auto-attachment rules then editor non-game-world parameter overrides. InitializeSystem dirties positions, allocates controller, passes current world/Asset/override store/attachment/TickBehavior/pool/seed/Solo. Controller allocates instance, sets seed, Init(ReInit) and material bindings. New controller uses ResetModeNone; existing controller ResetSystem. Last render time/scalability/render state before controller Activate',
        controller='Exact header SHIM calls SystemInstance directly. Instance Activate only valid ready System; deferred-reset flag+instance index+pending finalize defer reset, otherwise wait concurrent tick/finalize then Reset. Invalid/not-ready instance requests Disabled. None reset returns; missing simulation/Disabled escalate ReInit; ResetSystem resets system clock without emitter-simulation reset, ResetAll resets simulations, ReInit rebuilds. Source tick/module contracts remain independent',
        deactivation='Ordinary Deactivate requests Inactive rather than immediately deleting living particles; solo component remains ticking until complete. Immediate path waits finalize and Complete(true). Component active flag follows controller completion; controller callback may invalidate pointer. No made-up kill-all on ordinary deactivate',
        dynamic_ports=[
            dict(name='world_policy',type='current UWorld/time/registration/renderability/readiness/scalability/cvars',owner='world and NiagaraComponent',update='world tick/registration/policy changes',consumer='ActivateInternal guard sequence'),
            dict(name='parameters',type='typed OverrideParameters,RandomSeedOffset,TickBehavior,pool and attachment',owner='NiagaraComponent caller',update='init/setter/attachment revision',consumer='controller Initialize and system parameters'),
            dict(name='controller_history',type='requested/actual state,instance index,finalize pending,async tick,reset mode',owner='Niagara system instance/controller',update='activation/reset/deactivation/finalize',consumer='activation/deferred reset/completion'),
        ])


def publish_map_only_activation(data,audit,source_root):
    """Native placed-actor owners only. Never certify a Blueprint by this rule."""
    from ue_stage2_status_ready import publish_version_proof,version_rule_proven
    native=native_activation_contract(source_root)
    items=data['stage2_active_dependency_worklist']['items'];published=[]
    for requirement in audit['owner_requirements']:
        # Multiple or Blueprint owners require their independent execution chain.
        if requirement['owner_packages']!=['/Game/Barbar/Maps/Showcase']:
            continue
        effect=requirement['effect'];components=[c for c in audit['components'] if c['effect']==effect]
        if len(components)!=1:raise ValueError('MAP_ONLY_ACTIVATION_OWNER_AMBIGUOUS')
        c=components[0];key='SOURCE_COMPONENT_INSTANCE::'+c['path']
        proof=items[key]['control']['version_proofs'].get(VERSION,{})
        if not version_rule_proven(proof) or proof['writer']!='ue_stage2_placed_native_component_source_v1':
            raise ValueError('MAP_ONLY_COMPONENT_SOURCE_UNPROVEN')
        if c['typed_properties'].get('bAutoActivate',{}).get('value_ue_text')!='True':
            raise ValueError('MAP_ONLY_AUTOACTIVATE_BRANCH_CHANGED')
        r=dict(inputs='Saved unique placed NiagaraActor owner and proven native root component, plus typed current world/controller/parameter ports below',
            defaults_overrides='Exact authored component fields retained, not assumed world instance. No Blueprint/event owner exists in this selected owner set; current world and instance overrides are authoritative',
            branch=native['activation_guards'],ordering=native['activation_order'],
            time='Guarded component registration/actor initialization requests activation; not every effect starts at world t0. System clock/reset and current world seconds follow native controller rule below; owner finish lifespan .0001s is timer-scheduled',
            units='World/system time seconds; owner translation centimeters and rotator degrees; seed/index integer',
            space='Native root world/LWC/override positions follow proven component binding; current parent transform remains dynamic port',
            rng='Saved RandomSeedOffset passed to instance before Init; no replacement seed or per-frame randomization',
            state=native['controller']+'; '+native['deactivation'],
            outputs='Conditionally activated source system/controller with exact owner input producers, not observed Solum execution',
            side_effects='Source component/world render-state and completion transitions only; native NiagaraActor finish delegate follows saved destruction flag',
            resource_binding=dict(effect=effect,component=c['path'],component_proof_id=proof['id'],component_rule_generation=proof['generation']),
            typed_external_inputs=native['dynamic_ports'],execution='NOT_TESTED',visual='NOT_TESTED')
        refs=['UE_COMMIT:'+COMMIT,'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,'COMPONENT_PROOF:'+proof['id']]
        refs += [p+':sha256='+h for p,h in {**SOURCES,**ACTIVATION_SOURCES}.items()]
        outkey='SYSTEM_OWNER_ACTIVATION::'+effect
        publish_version_proof(data,outkey,VERSION,r,refs,['test_ue_stage2_owner_activation_completion_contract.py'],'ue_stage2_map_only_activation_v1')
        published.append(outkey)
    if len(published)!=10:raise ValueError('MAP_ONLY_ACTIVATION_SELECTED_SCOPE_CHANGED')
    return published


def publish_inert_blueprint_activation(data,audit,packet,source_root):
    """No executable Blueprint branch: only proven authored/native activation.

    An inert event node is not an instruction to invent a tick/overlap behavior.
    Connected Delay/Timeline/Activate owners are deliberately left independent.
    """
    from ue_stage2_status_ready import publish_version_proof,version_rule_proven
    if sha(json.dumps(packet,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())!='9650a571f747084dae60ae78f949e268c3bf077a2f1a329a791a22f4391d4134':
        raise ValueError('INERT_OWNER_EXECUTION_PACKET_CHANGED')
    native=native_activation_contract(source_root)
    verified_execution_compiler_rules(source_root)
    actor='Engine/Source/Runtime/Engine/Private/Actor.cpp'
    if sha((source_root/actor).read_bytes())!='0d9910af79244d32529ebcc082bcb387f5824ed01da6a3fc713bb352bea6421d':
        raise ValueError('INERT_OWNER_ACTOR_SOURCE_CHANGED')
    owners={o['package']:o for o in packet['owners']}
    items=data['stage2_active_dependency_worklist']['items'];published=[]
    for requirement in audit['owner_requirements']:
        packages=requirement['owner_packages']
        if len(packages)!=1 or packages[0] not in owners:continue
        owner=owners[packages[0]]
        if owner['timelines'] or any(p['consumers'] for n in owner['nodes'] for p in n['exec_outputs']):continue
        # Pure inactive event declarations only; do not certify connected pure
        # data graphs or an unknown instruction just because its exec is absent.
        if any(n['node_class'] not in ('/Script/BlueprintGraph.K2Node_Event','/Script/BlueprintGraph.K2Node_FunctionEntry')
               or n['data_inputs'] for n in owner['nodes']):continue
        components=[c for c in audit['components'] if c['effect']==requirement['effect']]
        if len(components)!=1:raise ValueError('INERT_OWNER_COMPONENT_JOIN_CHANGED')
        c=components[0];key='SOURCE_COMPONENT_INSTANCE::'+c['path']
        proof=items[key]['control']['version_proofs'][VERSION]
        if not version_rule_proven(proof):raise ValueError('INERT_OWNER_COMPONENT_UNPROVEN')
        if c['typed_properties'].get('bAutoActivate',{}).get('value_ue_text')!='True':
            raise ValueError('INERT_OWNER_AUTOACTIVATE_CHANGED')
        r=dict(inputs='Proven authored SCS/template component, original Blueprint event/entry graph and current native actor/world/controller state',
            defaults_overrides='Saved bAutoActivate=True; current authored component/world overrides retained. No connected executable event/construction output or Timeline in this Blueprint',
            branch=native['activation_guards'],ordering='Native authored construction/registration initializes components. Actor DispatchBeginPlay requires valid not-yet-begun actor and world; registered not-begun components BeginPlay before ReceiveBeginPlay. Inert Blueprint ReceiveBeginPlay/Tick/Overlap entries invoke no connected action. '+native['activation_order'],
            time='Component source clock/reset follows native activation, not fabricated start at world0. Native Actor InitialLifeSpan/tick/auto-destroy policies remain current actor/world inputs; no Blueprint delay or event timer exists',
            units='Native current world/system time seconds, source transforms UE units; no extra integration',space='Proven authored component attachment/local/world policy and current instance transforms',rng='Native source seed/offset passed before controller Init; no extra per-tick draws',
            state=native['controller']+'; '+native['deactivation'],outputs='Conditionally activated native Niagara system; inert Blueprint event entries do not change effect state',side_effects='Source native component render/controller transitions only; no invented tick/overlap reaction',
            resource_binding={'effect':requirement['effect'],'component':c['path'],'component_proof':proof['id'],'original_execution_owner':owner},typed_external_inputs=native['dynamic_ports']+[dict(name='actor_lifetime',type='InitialLifeSpan/registered component set/native auto-destroy policy',owner='source actor/world',update='construction/registration/lifecycle',consumer='Actor BeginPlay and current world lifecycle')],execution='NOT_TESTED',visual='NOT_TESTED')
        refs=['UE_COMMIT:'+COMMIT,'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,'COMPONENT_PROOF:'+proof['id'],actor+':sha256=0d9910af79244d32529ebcc082bcb387f5824ed01da6a3fc713bb352bea6421d']
        refs += [p+':sha256='+h for p,h in {**SOURCES,**ACTIVATION_SOURCES,**COMPILER_SOURCES}.items()]
        out='SYSTEM_OWNER_ACTIVATION::'+requirement['effect']
        publish_version_proof(data,out,VERSION,r,refs,['test_ue_stage2_owner_activation_completion_contract.py:InertBlueprintActivationTests'],'ue_stage2_inert_blueprint_activation_v1')
        published.append(out)
    if len(published)!=3:raise ValueError('INERT_OWNER_SELECTED_SCOPE_CHANGED')
    return published


def publish_timed_destroy_blueprint_activation(data,audit,export_cache,source_root):
    """Publish only the proven narrow lifecycle, preserving all other owners."""
    from ue_stage2_status_ready import publish_version_proof,version_rule_proven,digest
    native=native_activation_contract(source_root)
    compiler=verified_execution_compiler_rules(source_root)
    actor='Engine/Source/Runtime/Engine/Private/Actor.cpp'
    actor_sha='0d9910af79244d32529ebcc082bcb387f5824ed01da6a3fc713bb352bea6421d'
    if sha((source_root/actor).read_bytes())!=actor_sha:
        raise ValueError('TIMED_DESTROY_ACTOR_SOURCE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items'];published=[];unsupported=[]
    for requirement in audit['owner_requirements']:
        packages=requirement['owner_packages']
        if len(packages)!=1 or packages[0] not in audit['original_epoch_blueprints']:continue
        effect=requirement['effect'];key='SYSTEM_OWNER_ACTIVATION::'+effect
        if version_rule_proven(items[key]['control']['version_proofs'].get(VERSION,{})):continue
        components=[c for c in audit['components'] if c['effect']==effect]
        if len(components)!=1:continue
        c=components[0];path=export_cache/c['source_file'];package=cache_tool.read_cached(path)
        topology=audit['original_epoch_blueprints'][packages[0]]
        original=original_blueprint_topology(package)
        if any(original[k]!=topology[k] for k in original):
            raise ValueError('TIMED_DESTROY_ORIGINAL_TOPOLOGY_CHANGED')
        try:program=source_timed_destroy_owner(topology,package)
        except ValueError as error:
            unsupported.append(dict(effect=effect,reason=str(error),action='KEEP_OWNER_RULE_UNPROVEN_OTHER_BUNDLE_REQUIRED'))
            continue
        cp=items['SOURCE_COMPONENT_INSTANCE::'+c['path']]['control']['version_proofs'][VERSION]
        if not version_rule_proven(cp):raise ValueError('TIMED_DESTROY_COMPONENT_UNPROVEN')
        if c['typed_properties']['bAutoActivate']['value_ue_text']!='True':
            raise ValueError('TIMED_DESTROY_AUTOACTIVATE_BRANCH_UNPROVEN')
        rule=dict(inputs='Exact original authored actor Blueprint/typed pins and proven component binding; source BeginPlay→Delay→self Destroy closure below, plus actual world/actor/controller state',
            defaults_overrides={'component':c['typed_properties'],'delay_duration':program['duration'],'source_program':program},
            branch=native['activation_guards']+'; Delay requires current world and absent same callback+UUID action; Destroy depends on current actor pending-kill/world authority, not an unconditional deletion',
            ordering=program['source_order']+'; '+native['activation_order']+'; '+compiler['rules']['latent_resume'],
            time=program['delay_rule']+'; source component system clock/reset follows actual activation. BeginPlay is guarded by Actor lifecycle, not world t0; no authored tick/retrigger/Timeline exists in this program',
            units='Delay/ElapsedTime seconds; current UE source transforms centimeters/rotator degrees and typed seed/index integers; no invented frame or clock values',
            space='Current source actor/component attachment and world transform follow independent proven component rule; no camera origin substitution',
            rng='Saved Niagara seed/offset passed before native instance initialization; this owner graph adds no RNG',
            state=native['controller']+'; '+native['deactivation']+'; '+program['destroy_rule'],
            outputs='Conditional source activation and timer-driven owner destruction request. Native current world destruction policy determines acceptance; not a Solum execution observation',
            side_effects='Native source registration/render/controller lifetime plus exact self-actor destruction request; no synthesized kill-all or skipped sibling action',
            resource_binding={'effect':effect,'component':c['path'],'component_proof':cp['id'],'original_package':c['source_file'],'original_projected_cache_sha256':sha(path.read_bytes()),'source_program_sha256':digest(program)},
            typed_external_inputs=native['dynamic_ports']+[dict(name='actor_world_lifecycle',type='current owner BeginPlay/pending-kill/world-authority and compiled latent callback target/UUID/linkage/actual elapsed time',owner='Actor/world and source Blueprint compiler',update='construction/BeginPlay/world latent dispatch/destruction',consumer='source owner Delay/Destroy chain')],
            execution='NOT_TESTED',visual='NOT_TESTED')
        refs=['UE_COMMIT:'+COMMIT,'ORIGINAL_EXPORT_SHA256:'+EXPORT_SHA,'SOURCE_PROGRAM_SHA256:'+digest(program),actor+':sha256='+actor_sha]
        refs += [p+':sha256='+h for p,h in {**SOURCES,**ACTIVATION_SOURCES,**COMPILER_SOURCES}.items()]
        publish_version_proof(data,key,VERSION,rule,refs,['test_ue_stage2_owner_activation_completion_contract.py:TimedDestroyOwnerTests'],'ue_stage2_timed_destroy_owner_v1')
        published.append(key)
    return dict(published=published,unsupported=unsupported)


def extend_original_topology_audit(audit, supplement_cache, export_cache):
    """Reuse the previously archive-verified cache, without scanning the archive.

    Supplement contributes only the package/file routing identity, never pins.
    Record current cache hashes independently; this does not renew raw-archive
    verification or grant complete owner semantics credit.
    """
    manifest = json.loads((export_cache / "manifest.json").read_bytes())
    route_manifest = json.loads((supplement_cache / "manifest.json").read_bytes())
    if (manifest.get("schema") != 2 or manifest.get("source_sha256") != EXPORT_SHA or
            route_manifest.get("source_archive_sha256") != SUPPLEMENT_SHA):
        raise ValueError("OWNER_ORIGINAL_CACHE_IDENTITY_CHANGED")
    routes = {}
    for entry in route_manifest['files']:
        name = Path(entry['member']).name
        if not re.fullmatch(r"[0-9a-f]{32}\.json", name):
            raise ValueError("OWNER_ORIGINAL_ROUTE_UNSAFE")
        raw = (supplement_cache / name).read_bytes()
        if not raw.endswith(b'\n') or sha(raw[:-1]) != entry['raw_sha256']:
            raise ValueError("OWNER_ORIGINAL_ROUTE_CHANGED")
        package = json.loads(raw)['package']
        if not package.startswith('/Game/Barbar/'):
            continue
        if package in routes:
            raise ValueError("OWNER_ORIGINAL_DUPLICATE_ROUTE")
        routes[package] = 'packages/' + name
    rows, gaps = {}, {}
    for package, name in sorted(routes.items()):
        if name not in manifest['files']:
            raise ValueError("OWNER_ORIGINAL_ROUTE_NOT_IN_CACHE_MANIFEST")
        raw = (export_cache / name).read_bytes()
        doc = cache_tool.read_cached(export_cache / name)
        if doc['package'] != package:
            raise ValueError("OWNER_ORIGINAL_PACKAGE_ROUTE_CHANGED")
        for component in audit['components']:
            if component['package'] != package:
                continue
            matches = [o for o in doc['objects'] if o['path'] == component['path']]
            if len(matches) != 1 or typed_properties(matches[0]) != component['typed_properties']:
                raise ValueError("OWNER_ORIGINAL_COMPONENT_AUDIT_CHANGED")
        try:
            row = original_blueprint_topology(doc)
            row['scs_hierarchy'] = source_scs_hierarchy(doc)
            row['provenance'] = dict(source_archive_sha256=EXPORT_SHA, member=name,
                raw_member_sha256=manifest['files'][name]['source_sha256'],
                current_projected_cache_sha256=sha(raw),
                raw_archive_verification='REUSED_PRIOR_OWNER_AUDIT_NOT_RERUN')
            rows[package] = row
        except ValueError as error:
            gaps[package] = dict(OWNER='UE_ORIGINAL_BLUEPRINT_TOPOLOGY',
                REASON_CODE=str(error).split(':', 1)[0], INPUT_STATE=package,
                EXPECTED='declared same-epoch typed reciprocal authored topology',
                ACTUAL=str(error), ACTION_TAKEN='QUARANTINE_OWNER_CONTINUE_BATCH')
    result = dict(audit)
    result['original_epoch_blueprints'] = rows
    result['original_epoch_topology_gaps'] = gaps
    result['original_epoch_summary'] = dict(packages=len(rows), gaps=len(gaps),
        authored_nodes=sum(len(g['nodes']) for r in rows.values() for g in r['authored_graphs']),
        typed_pins=sum(r['typed_pin_count'] for r in rows.values()),
        edges=sum(len(r['edges']) for r in rows.values()), proof_credit=0)
    result['next_action'] = ('Use original_epoch_blueprints for source-selected event/data/attachment semantics; '
        'keep generated supplement joins quarantined. Topology is not world-instance/execution proof.')
    return result


def verify_source(root):
    if root.name != COMMIT:
        raise ValueError("OWNER_SOURCE_COMMIT_CHANGED")
    for path, expected in SOURCES.items():
        if sha((root / path).read_bytes()) != expected:
            raise ValueError("OWNER_NATIVE_SOURCE_CHANGED:" + path)
    return {"commit": COMMIT, "sha256_by_path": SOURCES,
            "rules": {
                "Activate": "NiagaraComponent.cpp:992-1242 Activate→ActivateInternal(reset,false); reset clears bounds; suppress/null/world/render/registered/settings/readiness/scalability/preCull guards precede controller activation. Not every call activates",
                "reset_mode": "ResetSystem:848→Activate(true); ActivateInternal starts ResetSystem mode, InitializeSystem success changes mode None. Active controller early return only when !reset AND requested/actual Active; not false→never-reset",
                "attachment": "OnRegister:1607 preserves conditional auto-attachment then Super; ActivateInternal:1159 saves relative transform and attaches using saved rules if bAutoManageAttachment. Template is NOT current world transform",
                "Delay": "KismetSystemLibrary.cpp:2315 lookup by CallbackTarget+UUID; existing Delay ignored. RetriggerableDelay:2340 resets existing TimeRemaining=Duration. Missing world schedules nothing",
                "DelayAction": "DelayAction.h:29 subtract supplied Response.ElapsedTime then FinishAndTriggerIf remaining<=0 with exact callback/output link; owner tick values required externally",
                "Timeline": "Timeline.cpp:455 signed DeltaTime*PlayRate; forward finishes only >length, reverse <0. Loop wraps conditionally, track/event updates precede Finished delegate; length mode and owner supplied DeltaTime remain required",
                "SCS_template": "SCS_Node.cpp:31-103 actual class/inheritable override lookup, then cooked-data fast path only if valid data and class, else actual template slow path. Serialized template is not the new component instance",
                "SCS_parent_order": "SCS_Node.cpp:86-213 create first; only successful creation traverses children in saved order. Scene child attaches to passed scene parent+AttachToName; non-scene child passes through its scene parent. Variable assignment is guarded by property existence/type",
                "SCS_world": "SCS_Node.cpp:125-174 root takes supplied RootTransform; default-transform branch overrides scale from template, dynamic cooked spawn does not. Scene registration requires world initialized. SimpleConstructionScript.cpp:639-703 default scene root may be skipped when actor has root; parent resolved native-name or actor-property before root fallback; no roots/no existing actor-root creates scene root",
            }, "execution": "NOT_TESTED"}


def build_packet(data, supplement_cache, export_cache, archive, source_root):
    items = data["stage2_active_dependency_worklist"]["items"]
    effects = [e for e in data["effects"] if "/Game/Barbar/" in e["asset_path"]]
    if len(effects) != 28 or any(e["saved_engine"] != VERSION for e in effects):
        raise ValueError("OWNER_WARRIOR_SCOPE_CHANGED")
    supplement, transform = verify_supplement(supplement_cache)
    wanted = {c["file"] for e in effects for c in e["independent_resource_requirements"]["component_instances"]}
    # Include dependency-only helper/projectile Blueprints, not Portal/Heal graphs.
    wanted.update("packages/" + Path(r["member"]).name for r in transform
                  if json.loads((supplement_cache / Path(r["member"]).name).read_bytes())["package"].startswith("/Game/Barbar/"))
    packages = original_packages(archive, export_cache, wanted)
    components, by_effect = [], {}
    for effect in effects:
        selected = []
        for component in effect["independent_resource_requirements"]["component_instances"]:
            doc = packages[component["file"]]
            objs = [o for o in doc["objects"] if o["path"] == component["path"]]
            if len(objs) != 1 or objs[0]["class"] != "/Script/Niagara.NiagaraComponent":
                raise ValueError("OWNER_COMPONENT_JOIN_CHANGED")
            obj = objs[0]
            if cache_tool.props(obj) != component["properties"]:
                raise ValueError("OWNER_COMPONENT_PROPERTY_CHANGED")
            properties = typed_properties(obj)
            if effect["asset_path"] not in properties["Asset"]["value_ue_text"]:
                raise ValueError("OWNER_COMPONENT_SYSTEM_BINDING_CHANGED")
            row = items.get("SOURCE_COMPONENT_INSTANCE::" + component["path"])
            if row is None or effect["asset_path"] not in row["effect_refs"]:
                raise ValueError("OWNER_COMPONENT_WORKLIST_JOIN_CHANGED")
            receipt = {"effect": effect["asset_path"], "path": component["path"],
                       "package": doc["package"], "source_file": component["file"],
                       "typed_properties": properties, "state": "AUTHORED_TEMPLATE_NOT_RUNTIME_INSTANCE"}
            components.append(receipt)
            selected.append(component["path"])
        by_effect[effect["asset_path"]] = selected
    blueprints, blueprint_gaps = {}, {}
    for doc in packages.values():
        if doc["package"] in supplement and doc["package"].startswith("/Game/Barbar/"):
            try:
                blueprints[doc["package"]] = blueprint_topology(supplement[doc["package"]], doc)
            except ValueError as error:
                # Source epochs may reconstruct generated pins. Never cross-join
                # different topology, but retain independent component/owner data.
                blueprint_gaps[doc["package"]] = {
                    "OWNER": "UE_SOURCE_BLUEPRINT_BINDING",
                    "REASON_CODE": str(error).split(":", 1)[0],
                    "INPUT_STATE": doc["package"],
                    "EXPECTED": "same-epoch typed producer/consumer/order joins",
                    "ACTUAL": str(error),
                    "ACTION_TAKEN": "QUARANTINE_BLUEPRINT_JOIN_CONTINUE_INDEPENDENT_PACKAGES",
                    "state": "UNASSESSED", "proof_credit": 0}
    unresolved = []
    for effect, selected in by_effect.items():
        owner_packages = sorted({c["package"] for c in components if c["effect"] == effect})
        unresolved.append({"effect": effect, "component_paths": selected, "owner_packages": owner_packages,
            "state": "UNASSESSED" if not selected else "BLOCKED_BY_DEPENDENCY",
            "dependencies": ["Select actual owner entry/caller or direct standalone spawn; serialized components are candidate owners, not world instances",
                             "Derive source-selected construction/event execution and typed dynamic input producers/consumers for each conditional owner; saved topology is not full side-effect semantics",
                             "Resolve matching native function/TimelineTemplate/curve/helper dependencies for reachable owner chain; do not guess owner values",
                             "Verify SCS attachment/inheritance/current transform/override order and Niagara InitializeSystem/controller readiness dependencies"]})
    missing_types = [{"node": node["path"], "pin": pin["guid"], "name": pin["name"]}
                     for nodes in blueprints.values() for node in nodes for pin in node["pins"] if not pin["type"]]
    return {"schema": "SOLUM_UE511_OWNER_ACTIVATION_PARTIAL_V1", "scope": "Warrior28 includingUltimate",
            "proof_credit": 0, "complete_owner_certification": False, "source_semantics": verify_source(source_root),
            "cache_provenance": transform, "components": components, "blueprints": blueprints,
            "blueprint_unassessed": blueprint_gaps,
            "missing_typed_pin_joins": missing_types,
            "owner_requirements": unresolved, "component_links": len(components), "owner_links": len(effects),
            "runtime_execution": "NOT_TESTED", "render_execution": "NOT_TESTED", "visual": "NOT_TESTED",
            "next_action": "Reuse verified joins; select each source owner entry and group exact native/typed dynamic producers across all Warrior owners before awarding complete rules"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "supplement-cache", "export-cache", "archive", "source-root"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    packet = build_packet(json.loads(args.ledger.read_bytes()), args.supplement_cache,
                          args.export_cache, args.archive, args.source_root)
    if args.output:
        cache_tool.write_json(args.output, packet)
        print(json.dumps({'component_links': packet['component_links'],
                          'owner_links': packet['owner_links'],
                          'blueprint_unassessed': len(packet['blueprint_unassessed']),
                          'proof_credit': 0, 'complete_owner_certification': False}))
    else:
        print(json.dumps(packet, ensure_ascii=False))


if __name__ == "__main__":
    main()
