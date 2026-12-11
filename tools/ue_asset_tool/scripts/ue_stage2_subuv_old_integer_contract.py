#!/usr/bin/env python3
"""Exact UE5.1.1 old integer RNG and SubUV6248; no newer/version/runtime credit."""
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_color_speed_scale_contract as scale
from ue_stage2_status_ready import derive,publish_version_proof,version_rule_proven

shared=scale.shared
VERSION=shared.VERSION
COMMIT=scale.COMMIT
RANDOM='NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/RandomRangeInteger.RandomRangeInteger@'+'0'*32
SUBUV='GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation@6248CE9B43640068B1BD0984D4598179'
CURVE='REACHABLE_SCRIPTLESS_SIGNATURE::'+SUBUV.split('::',1)[1]+':66DF1BEB43C097CC7B3FE4B67C0E2C54:SampleCurve'
SPECS={RANDOM:('89acb64031bb9c149705cc54c41ae3438b1cd7784a722f19927793253117a226',18,1,False),
 SUBUV:('4549e43574946fb209d2bc136938f8f6c8e30545ba89442ebce023055c24134e',43,2,False)}
RESOLVED={RANDOM:'AA4195F749071C4E1D3D0CAB950083C8',SUBUV:'6248CE9B43640068B1BD0984D4598179'}
PROJECTION={RANDOM:'333eb130f157e64d185462a3b566b0ba4e29886cfee20b71977533ff12e1a8eb',
 SUBUV:'5125127f7ac1c1db35fec32d932f4c652c6cb06a096f31a8847c9f73ab55f46e'}
DEPENDENCIES={RANDOM:(shared.RANDOM_INFO,),SUBUV:(RANDOM,CURVE)}
ENUM='/Niagara/Enums/ENiagara_SubUVLookupMode.ENiagara_SubUVLookupMode'
ENUM_ROWS=[{'index':i,'name':'ENiagara_SubUVLookupMode::'+n,'value':i} for i,n in enumerate(
 ('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3','ENiagara_MAX'))]
ENUM_LABELS=dict(zip(('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3'),('Linear','Curve','Random','Infinite')))
DEFAULTS={'Local.Module.StartFrame':('0.000000',[]),'Local.Module.EndFrame':('0.000000',[]),
 'Module.SubUV Lookup Index':('0.000000',['4:1']),'Module.SubUV Loop Count':('1.000000',[]),
 'Particles.NormalizedAge':('0.000000',[]),'Module.Start Frame':('0',[]),'Module.End Frame':('63',[]),
 'Module.SubUV Curve':('', ['14:0']),'Module.SubUV Curve Index':('0.000000',['15:1']),
 'Module.Sub UV Play Rate':('1.000000',[]),'Module.SubUV Play Rate Time':('0.000000',[]),
 'Module.SubUV Start Time Offset':('0.000000',[])}


def verify_source(root):
    sources=scale.verify_source(root)
    shared.verify_rng_source(root)
    cpp=(root/shared.SOURCE['NiagaraEditorCommon.cpp'][0]).read_text()
    shader=(root/shared.RNG_SOURCE['NiagaraEmitterInstanceShader.usf'][0]).read_text()
    vm=(root/shared.RNG_SOURCE['VectorVM.cpp'][0]).read_text()
    for body,needle in ((cpp,'TEXT("rand_int({0})")'),(cpp,'TEXT("rand_int({0}, {1}, {2}, {3})")'),
      (cpp,'TEXT("ModuloPrecise({0}, {1})")'),(shader,'return (int) rand_float(x.x);'),
      (shader,'return rand(x.x-1, Seed1, Seed2, Seed3);'),
      (vm,'*Dst = static_cast<int32>(Context.RandStream.GetFraction() * Src0);'),
      (vm,'case EVectorVMOp::randomi: FScalarIntKernelRandom::Exec(Context); break;'),
      (shader,'float ModuloPrecise(float x, float y){ return x - y * trunc(x/y); }')):
        if needle not in body:raise ValueError('SUBUV_NATIVE_OPERATION_CHANGED')
    return dict({p:sha for p,sha in sources.values()},**{p:sha for p,sha in shared.RNG_SOURCE.values()})


def verify_graph(data,key,graph):
    if (graph['engine_version']!='5.1.1-23901901+++UE5+Release-5.1' or
        graph['script_path']+'@'+graph['requested_version']!=key.split('::',1)[1] or graph['resolved_version']!=RESOLVED[key]):
        raise ValueError('SUBUV_RNG_GRAPH_VERSION_CHANGED')
    digest=hashlib.sha256(json.dumps(scale.semantic_projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=PROJECTION[key]:raise ValueError('SUBUV_RNG_GRAPH_SEMANTICS_CHANGED')
    if key==RANDOM:return None
    defaults,mapsha=shared.parameter_map_defaults(data,graph,(2,4,6,11,15,25,30))
    if defaults!=DEFAULTS:raise ValueError('SUBUV_DEFAULT_JOIN_CHANGED')
    path=Path(data['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
    if shared.sha_file(path)!=scale.ENUM_ANALYSIS_SHA:raise ValueError('SUBUV_ENUM_ANALYSIS_CHANGED')
    if (json.loads(path.read_text())['enum_tables'].get(ENUM)!=ENUM_ROWS or
        data['stage2_selection_batch']['enum_display_maps'].get(ENUM)!=ENUM_LABELS):
        raise ValueError('SUBUV_ENUM_MAPPING_CHANGED')
    return mapsha


def subuv_reference(mode,start,end,index=0.,loops=1.,curve_value=None,random_result=None,rate=1.,time=0.,offset=0.):
    """Finite real-algebra fixture; source shader ModuloPrecise, not Python %/fract."""
    if mode=='random':
        if random_result is None:raise ValueError('SUBUV_RANDOM_RESULT_REQUIRED')
        return float(random_result)
    if mode=='linear':phase=index*loops
    elif mode=='curve':
        if curve_value is None:raise ValueError('SUBUV_CURVE_RESULT_REQUIRED')
        phase=curve_value*loops
    elif mode=='infinite':phase=rate*(time+offset)
    else:raise ValueError('SUBUV_MODE_UNSUPPORTED')
    if not math.isfinite(phase):raise ValueError('SUBUV_HOST_FINITE_REQUIRED')
    alpha=phase-math.trunc(phase)
    return float(start)+(float(end)-float(start))*alpha


def random_rule():
    result=shared.random_range_contract()
    result.update(inputs='Exact caller Min/Max int32, Seed int32, runtime RandomnessMode enum/OverrideSeed/FixedOverrideSeed; proven GetRandomInfo selected context seed triple/use flag',
      defaults_overrides='Saved generic Min/Max VarData=(0) require caller numeric specialization; node Rand Integer constrains this graph to integer operands. Seed -1, mode SimulationDefaults, Override false, FixedOverrideSeed false sourceinput',
      branch='GetRandomInfo UseDeterministicRandoms runtime NodeIf selects SeededRandInteger or RandInteger. Source NodeIf compiles both producers first; selected output does NOT prove only selected RNG counter advances',
      ordering='extent=Max-Min then node17 Add1 -> exclusiveExtent. Native Numeric::Rand Integer -> rand_int(exclusiveExtent), SeededRand Integer -> rand_int(exclusiveExtent,Seed1,Seed2,Seed3); node13 NiagaraRandInfo converts exact Seed1/2/3 fields. node8 selects output, node5 adds Min. GPU seeded rand_int(x) calls generic rand(x-1,seeds); unseeded casts rand_float(x) toint; no extra inclusive x+1 substitution',
      units='For finite positive representable extent, intended int range Min..Max inclusive; zero/reversed/overflow arithmetic and float conversion boundaries are not sanitized or claimed equivalent across backends',
      resource_binding='Exact shared native RNG code and matching GetRandomInfo child; native rand_int rather than genericrand. Current stage/call seeds, counters, CPU stream/lane and actual invocation order remain external',
      rng='GPU selected seeded scalar rand_int delegates rand(x-1,seeds), increments deterministic counter then rand3. Unseeded scalar rand_int truncates rand_float(x), whose counter decrements and rand4 seeds retain thread/tick. Exact CPU randomi source route maps to FScalarIntKernelRandom, int32(GetFraction()*Src0). Source GetFraction stream rules are retained, but actual compiled opcode/seeded lowering/invocation/stream-lane history are separate from this GPU source formula; no CPU/GPU RNG sequence parity claimed',
      backend='UE5.1.1 source only; host/CPU/GPU sequence/float-bit/runtime parity NOT_TESTED')
    return result


def subuv_rule(mapsha):
    result=shared.pure_contract(
      'InputMap/BeginDefaults; StartFrame/EndFrame int32, source enum AnimationMode; caller normalizedlookup/curveindex/loops, currentCurve receiver, playRate/time/offset and RandomInteger inputs',
      'StartFrame0/EndFrame63 int32 convert to float and mapset33 writes Local start/end BEFORE mode branches. PersistentGuid lookup/index fallback BeginDefaults Particles.NormalizedAge0; loops1, Curve receiver DefaultCurve node14; rate1,time0,offset0. Current map bindings override selected defaults',
      'Exact enum0Linear/1Curve/2Random/3Infinite selects mapsets3/10/7/22 via node21. Random35 calls exact oldInteger with current StartFrame/EndFrame, Seed-1, ModeSimulationDefaults, OverrideSeedfalse, FixedOverrideSeed typed false from child when empty',
      'Linear: node19 lookup*loops -> node20 ModuloPrecise(value,1) -> node9 HLSLlerp(localStart,localEnd,phase). Curve: node17 SampleCurve(currentDI,index) -> node24 *loops -> node23 ModuloPrecise(value,1) -> node12lerp. Random: node35 integer -> node36 typedfloat -> SubImageIndex; NOT floor(newfloatrandom). Infinite: node34(time+offset) -> node28rate*sum -> node27 ModuloPrecise(value,1) -> node26lerp. No clamp/floor/ceil/framecount correction or endpoint hold. ModuloPrecise(x,1)=x-trunc(x), negative phase staysnegative, exact integerphase wraps0',
      'Continuous floating SubImageIndex sourceunits; interpolation/blending/final renderer sampling outside this wrapper; no rounding invented',
      'Selected OutputMap writes Particles.SubImageIndex, preserves otherfields; source Local.StartFrame/EndFrame writes precede branch')
    result.update(pin_map_sha256=mapsha,time='Linear/curve fallback uses BeginDefaults NormalizedAge; Infinite uses caller PlayRateTime default0 plus StartTimeOffset, not an invented accumulateddt/time or age',
      resource_binding='Matching SampleCurve member and oldRandomRangeInteger rules required; initialized currentDI/curve eval policy and actual RNG history/caller compile activation remain external. Graph alias does not prove compiled receiver object/default binding',
      typed_external_inputs='Current typed map, selected enum and supplied caller branch inputs including initialized sampler state. Newer4FEB renderer-driven/randomtimer behavior not inferred from6248',
      backend='Exact UE5.1.1 source only; no newer4FEB, UE5.0, physical/video or runtime proof',execution='NOT_TESTED',limits='Host finite real algebra/supplied curve/random outputs not float32 HLSLlerp/RNG parity')
    return result


def build(data,graphs,root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit')!=COMMIT or set(graphs)!=set(SPECS):
        raise ValueError('SUBUV_SOURCE_SCOPE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items']
    for key in SPECS:
        if set(items[key]['control']['outgoing_graph_edges'])!={items[k]['control']['id'] for k in DEPENDENCIES[key]}:
            raise ValueError('SUBUV_CHILD_JOIN_CHANGED')
    for key in (shared.RANDOM_INFO,CURVE):
        if not version_rule_proven(items[key]['control']['version_proofs'][VERSION]):
            raise ValueError('SUBUV_MATCHING_CHILD_UNPROVEN:'+key)
    sources=verify_source(root)
    refs=['UE_SOURCE_COMMIT:'+COMMIT]+[p+':sha256='+sha for p,sha in sources.items()]
    for key in (RANDOM,SUBUV):
        mapsha=verify_graph(data,key,graphs[key])
        rule=random_rule() if key==RANDOM else subuv_rule(mapsha)
        localrefs=refs+['UE_EDITOR_GRAPH_SHA256:'+SPECS[key][0]]+['MATCHING_CHILD:'+k for k in DEPENDENCIES[key]]
        if mapsha:localrefs+=['CURRENT_PIN_MAP_SHA256:'+mapsha,'SUPPLEMENT_ANALYSIS_SHA256:'+scale.ENUM_ANALYSIS_SHA]
        publish_version_proof(data,key,VERSION,rule,localrefs,['test_ue_stage2_subuv_old_integer_contract.py'],'ue_stage2_subuv_old_integer_contract_v1')
    return derive(data)
