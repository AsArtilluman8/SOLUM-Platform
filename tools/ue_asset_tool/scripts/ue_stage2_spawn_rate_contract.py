#!/usr/bin/env python3
"""Pinned UE5.1.1 SpawnRate source rule; in-memory publication only."""
import hashlib
import json
import math

import ue_stage2_easy_vector_contract as shared
import ue_stage2_dynamic_material_contract as material
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

VERSION = shared.VERSION
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
ITEM = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Emitter/SpawnRate.SpawnRate@00000000000000000000000000000000"
CHILD = shared.RANDOM_RANGE
SPECS = {ITEM: ("67a0f66866285fa742ceafaf140be9f8120fc84f60dd3fcddda78ed45586794d", 29, 1, False)}
PROJECTION = "93e898b98c994a5e3ccc9238e04459d418c910844912130d9e2e8451674d3f53"
RESOLVED = "649C92BD4730379C14EC1A88C14A4C1C"
DEFAULTS = {'Module.SpawnRate': ('0.000000', []), 'Transient.ScalabilityEmitterSpawnCountScale': ('1.000000', []),
            'Engine.Emitter.SpawnCountScale': ('0.000000', []), 'Emitter.Module.SpawnRemainder': ('0.000000', []),
            'Engine.DeltaTime': ('0.000', []), 'Local.Module.SpawnRate': ('0.000000', []),
            'Emitter.LoopedAge': ('0.000000', []), 'Local.Module.SpawnCount': ('0.000000', []),
            'Local.Module.InterpStartDT': ('0.000000', []), 'Local.Module.IntervalDT': ('0.000000', []),
            'Module.SpawnGroup': ('0', []), 'Module.Spawn Probability': ('1.000000', [])}


def projection(graph):
    keys = {'Input', 'Usage', 'OpName', 'Connections', 'InputParameterName', 'SwitchTypeData',
            'NumOptionsPerVariable', 'Signature', 'FunctionScript', 'SelectedScriptVersion',
            'bIsNodeEnabled', 'EnabledState', 'PinOutputToPinDefaultPersistentId'}
    return [{'class': n['class'], 'properties': {k:v for k,v in shared.properties(n).items() if k in keys},
             'pins': [{k:p[k] for k in ('key', 'guid', 'name', 'direction', 'default_value', 'linked_pin_keys', 'type')}
                      for p in n['pins']]} for n in graph['nodes']]


def verify_graph(data, graph):
    if (graph['script_path']+'@'+graph['requested_version'] != ITEM.split('::',1)[1] or
            graph['resolved_version'] != RESOLVED or graph['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1'):
        raise ValueError('SPAWN_RATE_GRAPH_VERSION_CHANGED')
    if hashlib.sha256(json.dumps(projection(graph), sort_keys=True, separators=(',', ':')).encode()).hexdigest() != PROJECTION:
        raise ValueError('SPAWN_RATE_GRAPH_SEMANTICS_CHANGED')
    defaults, pin_sha = shared.parameter_map_defaults(data, graph, (2,13,15))
    if defaults != DEFAULTS:
        raise ValueError('SPAWN_RATE_PERSISTENT_GUID_DEFAULTS_CHANGED')
    return pin_sha


def verify_source(root):
    sources = material.verify_sources(root)
    shared.verify_arithmetic_source(root)
    relative, digest = shared.SOURCE['NiagaraEditorCommon.cpp']
    if shared.sha_file(root/relative) != digest:
        raise ValueError('SPAWN_RATE_OPERATOR_SOURCE_CHANGED')
    text = (root/relative).read_text()
    for needle in ('TEXT("floor({0})")', 'TEXT("NiagaraAll({0} <= {1})")',
                   'TEXT("NiagaraAll({0} >= {1})")', 'TEXT("NiagaraAll({0} > {1})")',
                   'TEXT("{0} * {1} + {2}")', 'Op->BuildName(TEXT("Madd"), CategoryName);',
                   'TEXT("rcp({0})")'):
        if needle not in text:
            raise ValueError('SPAWN_RATE_OPERATOR_RULE_CHANGED:'+needle)
    return sources


def reference(rate, scalability, engine_scale, dt, remainder, looped_age, use_probability=False,
              probability=1., random_value=None, group=0):
    """Finite real-algebra host fixture; not float32 MAD/rcp/compiler/VM parity."""
    if type(use_probability) is not bool or type(group) is not int:
        raise ValueError('SPAWN_RATE_HOST_TYPED_INPUT_UNSUPPORTED')
    values=(rate, scalability, engine_scale, dt, remainder, looped_age, probability)
    if not all(math.isfinite(x) for x in values) or dt < 0:
        raise ValueError('SPAWN_RATE_HOST_INPUT_UNSUPPORTED')
    effective = rate*scalability*engine_scale
    if effective <= 0:
        raise ValueError('SPAWN_RATE_HOST_RECIPROCAL_DOMAIN_UNSUPPORTED_NO_SOURCE_CLAMP')
    accumulated = effective*(1. if looped_age >= 0 else 0.)*dt+remainder
    floor_count=math.floor(accumulated)
    if not -(2**31) <= floor_count < 2**31:
        raise ValueError('SPAWN_RATE_HOST_INT_RANGE_UNSUPPORTED')
    if use_probability and (random_value is None or not math.isfinite(random_value)):
        raise ValueError('SPAWN_RATE_HOST_REQUIRED_RNG_INPUT_MISSING')
    selected = floor_count if not use_probability or random_value <= probability else 0
    return {'count':selected, 'remainder':accumulated-floor_count, 'interval_dt':1/effective,
            'interp_start_dt':(1-remainder)/effective, 'group':group,
            'has_spawned':selected > 0, 'can_ever_spawn':True, 'local_spawn_count':floor_count}


def contract(pin_sha):
    rule = shared.pure_contract(
        'InputMap; Module.SpawnRate, Transient.ScalabilityEmitterSpawnCountScale, Engine.Emitter.SpawnCountScale, Engine.DeltaTime, Emitter.Module.SpawnRemainder, Emitter.LoopedAge floats; Module.SpawnGroup int32; Use Spawn Probability static bool and Module.Spawn Probability float',
        'Fresh PersistentGuid joined map defaults: SpawnRate0, transient scalability1, ENGINE emitter count scale0 (not1), old remainder0, Engine.DeltaTime0, LoopedAge0, Group0, probability1. Map values override. RandomRangeFloat Min blank typed0, Max1, Seed-1, RandomnessMode NewEnumerator0, OverrideSeed false, FixedOverrideSeed blank typedfalse',
        'Static Use Spawn Probability false takes int Local.SpawnCount unchanged; true uses RandomRangeFloat.Result<=probability to pass WHOLE count or0; equality passes. No per-particle Bernoulli. LoopedAge>=typed0 gates dt accumulation only',
        'node22 Numeric::Mul three operands in saved A/B/C order: Module.SpawnRate,Transient.ScalabilityEmitterSpawnCountScale,Engine.Emitter.SpawnCountScale -> r; node9 Numeric::Rcp emits rcp(r)->interval; node7 OneMinus(oldRemainder); node8 Mul(interval,OneMinus(oldRemainder))->interp. Local map writes r,interval,interp. node11 If(LoopedAge>=0,1,typed0); node12 Mul(r,node11result)->effective; node6 Numeric::Madd(A=effective,B=Engine.DeltaTime,C=oldRemainder) emits literal A * B + C in pinned source, NOT an asserted mad intrinsic -> accumulated. F=floor(accumulated); nextRemainder=accumulated-F; Local.SpawnCount typed int32 receives F; selectedCount=UseProbability?(random<=probability?Local.SpawnCount:0):Local.SpawnCount. Compose SpawnInfo Count,InterpStartDt,IntervalDt,SpawnGroup; write CanEverSpawn=true and HasSpawnedThisFrame=selectedCount>0. Remainder is consumed BEFORE probability reject and is not restored',
        'Caller dt in seconds and rate particles/second; aliases Module/Emitter.Module/Local.Module are caller compile-context scoped, not one global accumulator',
        'OutputMap with Emitter.Module.SpawnOutputInfo SpawnInfo, new Emitter.Module.SpawnRemainder, local rate/count/timing, Transient.SpawningbCanEverSpawn and Output.Module.HasSpawnedThisFrame')
    rule.update(time='Engine.DeltaTime current caller step; negative LoopedAge suppresses rate*dt but does not clear incoming remainder. No independent clock, ceil, extra catchup loop or fixed dt',
                state='Caller persists Emitter.Module.SpawnRemainder across ordered invocations; initial/preserve/reset ownership stays upstream',
                rng='Exactly selected old RandomRangeFloat child rule of matching UE5.1.1; caller RNG state and branch evaluation order remain required, not new RNG algorithm',
                ordering=rule['ordering']+'; map chain14→16→3; converter21 Connections maps explicit Count/InterpStartDt/IntervalDt/SpawnGroup fields. Converter25 has unconnected output and is NOT count execution owner',
                backend='Source graph/native contracts only; implicit typed float floor→int32 assignment is not proof of VM lowering or native emitter spawning',
                limits='Zero/negative effective rate reciprocal, NaN, float32 rounding, int overflow and backend eager/lazy evaluation remain source backend behavior; host fixtures reject unsupported domains, never invent epsilon/clamp/fallback. Host real-algebra 1/r and multiply+add do NOT prove rcp approximation, operand reassociation, compiler contraction/fusion or floor-count parity near floating boundaries',
                pin_map_sha256=pin_sha, requested_version='00000000000000000000000000000000', resolved_version=RESOLVED)
    return rule


def build(data, graphs, root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit') != COMMIT or set(graphs) != {ITEM}:
        raise ValueError('SPAWN_RATE_SOURCE_SCOPE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items']
    if (items[ITEM]['control']['outgoing_graph_edges'] != [items[CHILD]['control']['id']] or
            not version_rule_proven(items[CHILD]['control']['version_proofs'][VERSION])):
        raise ValueError('SPAWN_RATE_CHILD_SOURCE_RULE_NOT_PROVEN')
    sources=verify_source(root)
    pin_sha=verify_graph(data,graphs[ITEM])
    refs=['UE_SOURCE_COMMIT:'+COMMIT, 'UE_EDITOR_GRAPH_SHA256:'+SPECS[ITEM][0],
          'CURRENT_PIN_MAP_SHA256:'+pin_sha, 'MATCHING_CHILD:'+CHILD]
    refs += [path+':sha256='+sha for path,sha in sources.values()]
    refs += [shared.SOURCE['NiagaraEditorCommon.cpp'][0]+':sha256='+shared.SOURCE['NiagaraEditorCommon.cpp'][1]]
    publish_version_proof(data,ITEM,VERSION,contract(pin_sha),refs,
                          ['test_ue_stage2_spawn_rate_contract.py'],'ue_stage2_spawn_rate_contract_v1')
    return derive(data)
