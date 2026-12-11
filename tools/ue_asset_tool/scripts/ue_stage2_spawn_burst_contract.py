#!/usr/bin/env python3
"""Selected UE5.1.1 SpawnBurst source graph, not a completed spawn runtime."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
from ue_stage2_random_wrappers_contract import projection
from ue_stage2_status_ready import derive,publish_version_proof,version_rule_proven,write_atomic

VERSION=shared.VERSION
COMMIT="bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
KEY="GRAPH_FUNCTION_VERSION::/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous@2BF981484C8C7D22B0E909BBFE8AAC7D"
LEGACY=KEY.rsplit('@',1)[0]+'@D8B333154794FC8529C2719150426501'
SPECS={KEY:("9ca661da500ecab8d1e7a3d4af69aa97b1e4221c0b6173a0b9d65a385d1e21aa",37,1,False)}
SPECS[LEGACY]=("a48bf6620adb99b6deef72bf5eec80f931909a8dbe9ae2070639bec0348bb6b2",37,1,False)
PROJECTION="fc2e540f7dce424204ff316c65373c45ece3e162aeb01af8ea4abb660d57cfac"
LEGACY_PROJECTION="3aa999fbc7247ee1fb68691bd7c727600d86fb76e5119c4c2e1d1905be47458d"
MAP_SET=("Source/NiagaraEditor/Private/NiagaraNodeParameterMapSet.cpp","3783b03250147d885969d95bb60c363390f44890c8dbe2dd4586144bb39d36c3")
SOURCE_NAMES=("NiagaraEditorCommon.cpp","NiagaraHlslTranslator.cpp","NiagaraNodeStaticSwitch.cpp",
              "NiagaraNodeParameterMapGet.cpp","NiagaraTypes.h","NiagaraEditorUtilities.cpp")


def verify_source(root):
    shared.verify_source(root)
    for relative,digest in [shared.SOURCE[n] for n in SOURCE_NAMES]+[MAP_SET]:
        if shared.sha_file(root/relative)!=digest:raise ValueError("SPAWN_BURST_SOURCE_CHANGED:"+relative)
    ops=(root/shared.SOURCE['NiagaraEditorCommon.cpp'][0]).read_text()
    for text in ('TEXT("{0} * {1}")','TEXT("max({0},{1})")','TEXT("NiagaraAll({0} >= {1})")',
                 'TEXT("NiagaraAll({0} < {1})")','TEXT("NiagaraAll({0} != {1})")','TEXT("{0} && {1}")'):
        if text not in ops:raise ValueError("SPAWN_BURST_OPERATOR_SOURCE_CHANGED:"+text)


def verify_graph(graph,key=KEY):
    if graph['script_path']+'@'+graph['requested_version']!=key.split('::',1)[1]:
        raise ValueError('SPAWN_BURST_GRAPH_VERSION_CHANGED')
    if graph.get('engine_version')!='5.1.1-23901901+++UE5+Release-5.1' or graph.get('resolved_version')!=key.rsplit('@',1)[1]:
        raise ValueError('SPAWN_BURST_ENGINE_OR_RESOLVED_VERSION_CHANGED')
    digest=hashlib.sha256(json.dumps(projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if len(graph['nodes'])!=37 or digest!=(LEGACY_PROJECTION if key==LEGACY else PROJECTION):raise ValueError('SPAWN_BURST_GRAPH_SEMANTICS_CHANGED')


def legacy_contract(data,graph):
    expected={
        2:{'Module.Spawn Time':('0.000',[]),'Module.Age':('0.000',['12:1']),
           'Engine.DeltaTime':('0.000',[]),'Module.Spawn Group':('0',[]),'Module.Spawn Probability':('1.000000',[])},
        11:{'Module.Spawn Count':('0',[]),'Transient.ScalabilityEmitterSpawnCountScale':('1',[]),'Engine.Emitter.SpawnCountScale':('0.000000',[])},
        12:{'Emitter.LoopedAge':('0.000',[])},
        13:{'Transient.SpawningbCanEverSpawn':('false',[]),'Emitter.LoopedAge':('0.000000',[]),'Module.Spawn Time':('0.000000',[])},
    }
    defaults={}; hashes=set()
    for index,values in expected.items():
        joined,digest=shared.parameter_map_defaults(data,graph,(index,))
        if joined!=values:raise ValueError('SPAWN_BURST_LEGACY_DEFAULT_CHANGED')
        defaults[str(index)]=joined;hashes.add(digest)
    if len(hashes)!=1:raise ValueError('SPAWN_BURST_LEGACY_MAP_EPOCH_CHANGED')
    rule=shared.pure_contract(
        'InputMap: SpawnCount int32, scalability/engine scales float, SpawnTime/Age/DeltaTime/Probability float, SpawnGroup int32; static UseSpawnProbability; caller emitter history/context',
        'Exact PersistentGuid per-node maps retained: SpawnCount0 (NOT newer1); Module.Age fallback LINKED to BeginDefaults Emitter.LoopedAge0, not literal0; scalability1/engineScale0/SpawnTime0/dt0/probability1/group0. Duplicate names with different defaults preserved per node; current caller values override fallback',
        'window=(SpawnTime-(Age-dt)>=0)&&(SpawnTime-Age<0), lower inclusive upper strictly excluded. Optional probability is childRandom<=Probability. No LoopCountLimit switch in this D8B version',
        'scaled float=SpawnCount*scalability*engineScale; cfloat=(originalSpawnCount==0)?typedFloatZero:max(scaled,1.0); Count=selectedWindowProbability?int32(cfloat):typedIntZero (float->int occurs at If33 assignment, not prematurely at Mul18); SpawnInfo=(Count,InterpStartDt=SpawnTime-(Age-dt),IntervalDt=literal.0,SpawnGroup); HasSpawnedThisFrame=Count>typedIntZero; MapSet3 writes these two outputs',
        'Caller time/count units; truncation at concrete int32 assignment for finite representable fixtures, not ceil/floor; native overflow/nonfinite backend semantics not repaired',
        'OutputMap Emitter.Module.SpawnBurst and Output.Module.HasSpawnedThisFrame; particle creation/native scheduler separate')
    rule.update(time='Current caller age/dt; fallback BeginDefaults LoopedAge, not guessed global clock. No persistent AlreadySpawned flag. Upper time boundary strictly excluded',
                state='Output-connected map writes only. Serialized MapGet13/compare16/OR17/MapSet14 attempts CanEverSpawn update but Dest14 has NO output connection; retain as authored-only, not an executed output mutation',
                rng='One exact CalculateRandomRangeFloat child35 conditional on probability compile branch; Min0,Max1,Seed-1,EvaluationType EveryFrame NewEnumerator1,Fixedfalse,Overridefalse,ModeSimulationDefaults. No propagated switches, RNG stream/order external',
                space='NOT_APPLICABLE: no spatial transform',
                side_effects='Writes only SpawnBurst/HasSpawned outputs for connected chain; no local count/loop-limit state invented from newer graph. Does not itself allocate particles',
                resource_binding='Exact legacy D8B graph, pinned compiler/default/operator source, exact proven child; no renderer/resource sample',
                typed_external_inputs='Actual caller age/dt/count/scales/static selection/context and child RNG state; native spawn consumer not certified by this module. Backend-specific cast exceptional cases remain source backend authority',
                parameter_map_defaults=defaults)
    return rule,next(iter(hashes))


def contract(data,graph,key=KEY):
    if key==LEGACY:return legacy_contract(data,graph)
    defaults,digest=shared.parameter_map_defaults(data,graph,(9,14,15,35))
    expected={'Module.Spawn Count':('1',[]),'Transient.ScalabilityEmitterSpawnCountScale':('1',[]),
              'Engine.Emitter.SpawnCountScale':('0.000000',[]),'Local.Module.SpawnCount':('0',[]),
              'Local.Module.CountNotEqualZero':('false',[]),'Module.Spawn Time':('0.000',[]),
              'Module.Age':('0.000',[]),'Engine.DeltaTime':('0.000',[]),'Module.Spawn Probability':('1.000000',[]),
              'Emitter.LoopCount':('0',[]),'Module.Loop Count Limit':('1',[]),
              'Local.Module.SpawningIsValid':('false',[]),'Local.Module.SpawnStartDT':('0.000000',[]),
              'Module.Spawn Group':('0',[])}
    if defaults!=expected:raise ValueError('SPAWN_BURST_MAP_DEFAULT_CHANGED')
    rule=shared.pure_contract(
        'InputMap: SpawnCount int32, scalability/engine scales float, SpawnTime/Age/EngineDeltaTime floats, Probability float, LoopCount/Limit/Group int32; static UseSpawnProbability/UseLoopCountLimit',
        'PersistentGuid defaults retained exactly: SpawnCount1/scalability1/engineScale0/time0/probability1/LoopLimit1/group0. Actual upstream caller overrides remain inputs, NOT replaced by these defaults',
        'window=(SpawnTime-(Age-dt)>=0)&&(SpawnTime-Age<0), i.e. Age-dt<=SpawnTime<Age. Probability true adds childRandom<=Probability; false bypasses. LoopLimit true adds LoopCount<Limit; false bypasses',
        'c=max(int32(SpawnCount*scalability*engineScale),1) via concrete int32 Mul output then int32 Max. nonzero=(original SpawnCount!=0). valid=window&&selectedProbability&&selectedLoop; HasSpawnedThisFrame=nonzero&&valid; Count=HasSpawned?c:0. SpawnInfo=(Count,InterpStartDt=SpawnTime-(Age-dt),IntervalDt=typed float0,SpawnGroup=Group). Map writes local count/nonzero, then validity/startDt, then Emitter.Module.SpawnBurst and Output.Module.HasSpawnedThisFrame',
        'Times in caller same units, counts int32; no ceil, fractional accumulation, extra dt clamp or inferred global timestep',
        'SpawnInfo and HasSpawnedThisFrame in output parameter map; native consumption/spawn scheduling remains separate')
    rule.update(time='Current Module.Age/Engine.DeltaTime at invocation; upper time boundary strictly excluded; no own AlreadySpawned state or one-shot guard invented',
                state='Only declared local/output map writes; caller owns age/loop history and native SpawnInfo consumption',
                rng='One exact CalculateRandomRangeFloat child when probability branch compile-selected: Min0/Max1/Seed-1, EvaluationType NewEnumerator1(EveryFrame), Fixedfalse/Overridefalse/ModeSimulationDefaults; no propagation. Exact child context/backend counters remain external',
                space='NOT_APPLICABLE: no spatial transform',
                resource_binding='Versioned graph+fresh PersistentGuid defaults+proven random child; no mesh/material/DI resource',
                typed_external_inputs='Actual caller age/dt/count/scales/static selections, loop/group, compiler context and child RNG state; no native scheduling/backend-sequence or UE5.0 parity claim',
                side_effects='Declared map writes only. Does not call particle creation directly; native spawn consumer separate. Negative original count still nonzero and max1 if valid; HasSpawned is not simply Count>0 after a newly invented clamp')
    return rule,digest


def burst_reference(count,scale,engine_scale,time,age,dt,probability,use_probability,random_value,loop,limit,use_limit,group=0):
    """Finite nonoverflowing formula fixture, not source runtime trace."""
    if not all(math.isfinite(v) for v in (scale,engine_scale,time,age,dt,probability,random_value)):
        raise ValueError('SPAWN_BURST_NONFINITE_FIXTURE')
    scaled=int(count*scale*engine_scale)
    if not -2**31<=scaled<2**31:raise ValueError('SPAWN_BURST_OVERFLOW_FIXTURE')
    valid=(time>=age-dt and time<age) and (not use_probability or random_value<=probability) and (not use_limit or loop<limit)
    has=count!=0 and valid
    return {'Count':max(scaled,1) if has else 0,'InterpStartDt':time-(age-dt),'IntervalDt':0.0,'SpawnGroup':group,'HasSpawnedThisFrame':has}


def legacy_burst_reference(count,scale,engine_scale,time,age,dt,probability,use_probability,random_value,group=0):
    """Finite D8B formula only; cast AFTER float max/zero selection."""
    if type(use_probability) is not bool or not all(math.isfinite(v) for v in (scale,engine_scale,time,age,dt,probability,random_value)):
        raise ValueError('SPAWN_BURST_LEGACY_FIXTURE_INVALID')
    cfloat=0.0 if count==0 else max(count*scale*engine_scale,1.0)
    if not -2**31<=cfloat<2**31:raise ValueError('SPAWN_BURST_LEGACY_OVERFLOW_FIXTURE')
    valid=(time-(age-dt)>=0 and time-age<0) and (not use_probability or random_value<=probability)
    output=int(cfloat) if valid else 0
    return {'Count':output,'InterpStartDt':time-(age-dt),'IntervalDt':0.0,
            'SpawnGroup':group,'HasSpawnedThisFrame':output>0}


def build_proof(data,graphs,root):
    if data['stage2_native_source_batch']['ue_commit']!=COMMIT or set(graphs)!=set(SPECS):raise ValueError('SPAWN_BURST_SOURCE_IDENTITY_CHANGED')
    verify_source(root)
    items=data['stage2_active_dependency_worklist']['items'];child=items[shared.V2_RANDOM_FLOAT]
    child_proof=child['control']['version_proofs'].get(VERSION)
    if child_proof is None or child_proof.get('source_version')!=VERSION or not version_rule_proven(child_proof):raise ValueError('SPAWN_BURST_CHILD_NOT_PROVEN')
    for key in SPECS:
        if items[key]['control']['outgoing_graph_edges']!=[child['control']['id']]:raise ValueError('SPAWN_BURST_DEPENDENCY_CHANGED')
        verify_graph(graphs[key],key)
        rule,digest=contract(data,graphs[key],key)
        refs=['UE_EDITOR_GRAPH:'+SPECS[key][0],'CURRENT_PIN_MAP_SHA256:'+digest,'CHILD_VERSION_PROOF:'+child['control']['version_proofs'][VERSION]['id']]
        refs += ['UE5.1.1:'+n+':source_sha256='+shared.SOURCE[n][1] for n in SOURCE_NAMES]
        refs += ['UE5.1.1:NiagaraNodeParameterMapSet.cpp:source_sha256='+MAP_SET[1]]
        if not version_rule_proven(items[key]['control']['version_proofs'][VERSION]):
            publish_version_proof(data,key,VERSION,rule,refs,['tools/ue_asset_tool/tests/test_ue_stage2_spawn_burst_contract.py'],'ue_stage2_spawn_burst_contract_v1')
    return derive(data)


def main():
    p=argparse.ArgumentParser(__doc__)
    p.add_argument('--requirements',type=Path,required=True);p.add_argument('--editor-archive',type=Path,required=True);p.add_argument('--ue-source',type=Path,required=True);p.add_argument('--write',action='store_true');a=p.parse_args()
    raw=a.requirements.read_bytes();d=json.loads(raw);before=d['stage2_status_ready_v1']['proven_effect_links']
    d=build_proof(d,shared.load_graphs(d,a.editor_archive,SPECS),a.ue_source)
    if a.write:write_atomic(a.requirements,raw,d)
    print(json.dumps({'before':before,'after':d['stage2_status_ready_v1']['proven_effect_links'],'written':a.write,'runtime':'NOT_TESTED'}))


if __name__=='__main__':main()
