#!/usr/bin/env python3
"""Exact UE5.1.1 SubUV4FEB parent source contract, not runtime integration.

The nine matching children must already be proven in the caller's candidate.
No ledger I/O, invented timer, renderer properties, sampler result or RNG draw.
"""
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_subuv_renderer_info_contract as info
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = info.shared
VERSION, COMMIT, GRAPH, SPECS = info.VERSION, info.COMMIT, info.GRAPH, info.SPECS
DEFAULT_SHA = '63e83337279107e74c83c661c637641eaee63355972762c6779a3337a9db50e6'
MAP_INDICES = (3,5,8,13,15,30,31,38,43,48,49,53,55,67,68,87,94,96,97,137,180,210,220,221,248,272)
DEPENDENCIES = tuple(info.item_key(m) for m in info.MEMBERS) + (
    'NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Helpers/SetBoolByTimer.SetBoolByTimer@'+'0'*32,
    'NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/CalculateRandomRangeFloat.CalculateRandomRangeFloat@'+'0'*32,
    'NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/CalculateRandomRangeInteger.CalculateRandomRangeInteger@'+'0'*32,
    'REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':66DF1BEB43C097CC7B3FE4B67C0E2C54:SampleCurve',
    'REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':646E3F8E486F6FCDCE86668668A4C2C1:SampleCurve001')
ENUMS = {
    '/Niagara/Enums/ENiagara_SubUVLookupModeV2.ENiagara_SubUVLookupModeV2':
        ('ENiagara_SubUVLookupModeV2', ('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3','NewEnumerator5'),
         ('Linear','Curve','Random','Infinite Loop','Direct Index'),'ENiagara_MAX'),
    '/Niagara/Enums/ENiagaraMeshOrSprite.ENiagaraMeshOrSprite':
        ('ENiagaraMeshOrSprite', ('NewEnumerator0','NewEnumerator1'), ('Sprite','Mesh'),'ENiagaraMeshOrSprite_MAX'),
    '/Niagara/Enums/ENiagaraRandomnessEvaluation.ENiagaraRandomnessEvaluation':
        ('ENiagaraRandomnessEvaluation', ('NewEnumerator0','NewEnumerator1'), ('Spawn Only','Every Frame'),'ENiagaraRandomnessEvaluation_MAX'),
    '/Niagara/Enums/ENiagara_WrapClamp.ENiagara_WrapClamp':
        ('ENiagara_WrapClamp', ('NewEnumerator0','NewEnumerator1'), ('Clamp','Wrap'),'ENiagara_MAX'),
    '/Niagara/Enums/SpriteRenderer/ENiagara_AutomaticManual.ENiagara_AutomaticManual':
        ('ENiagara_AutomaticManual', ('NewEnumerator0','NewEnumerator1'), ('Automatic (From Renderer SubImage Size)','Manual'),'ENiagara_MAX'),
    '/Niagara/Enums/SpriteRenderer/ENiagara_FPSPlayrate.ENiagara_FPSPlayrate':
        ('ENiagara_FPSPlayrate', ('NewEnumerator0','NewEnumerator1'), ('Loops Per Second','Frames Per Second'),'ENiagara_MAX'),
}


def verify_enums(data, analysis):
    for path, (name, members, labels, maximum) in ENUMS.items():
        rows = [{'index':i,'name':name+'::'+m,'value':i} for i,m in enumerate((*members,maximum))]
        if (analysis['enum_tables'].get(path) != rows or
            data['stage2_selection_batch']['enum_display_maps'].get(path) != dict(zip(members,labels))):
            raise ValueError('SUBUV_NEW_ENUM_MAPPING_CHANGED:'+path)


def verify_graph(data, graph):
    # Reuse exact 288-node projection/signature guard, not old6248 semantics.
    mapsha = info.verify_graph(data,graph)
    defaults = {}
    for index in MAP_INDICES:
        row, current = shared.parameter_map_defaults(data,graph,(index,))
        if current != mapsha:raise ValueError('SUBUV_NEW_PIN_MAP_IDENTITY_CHANGED')
        defaults[str(index)] = row
    digest = hashlib.sha256(json.dumps(defaults,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest != DEFAULT_SHA:raise ValueError('SUBUV_NEW_PERSISTENT_DEFAULTS_CHANGED')
    analysis = Path(data['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
    if shared.sha_file(analysis) != info.scale.ENUM_ANALYSIS_SHA:
        raise ValueError('SUBUV_NEW_ENUM_ANALYSIS_CHANGED')
    verify_enums(data,json.loads(analysis.read_text()))
    return mapsha, defaults


def verify_source(root):
    sources = info.verify_source(root)
    shared.verify_arithmetic_source(root)
    for path, sha in shared.ARITHMETIC_SOURCE.values():sources[path] = sha
    # Shader defines Reciprocal and ModuloPrecise used by this graph. It is
    # independently hash-bound, even though matching RNG children also cite it.
    path,sha = shared.RNG_SOURCE['NiagaraEmitterInstanceShader.usf']
    if shared.sha_file(root/path) != sha:raise ValueError('SUBUV_NEW_SHADER_SOURCE_CHANGED')
    sources[path] = sha
    ops = (root/shared.SOURCE['NiagaraEditorCommon.cpp'][0]).read_text()
    shader = (root/path).read_text()
    translator = (root/shared.SOURCE['NiagaraHlslTranslator.cpp'][0]).read_text()
    utilities = (root/shared.SOURCE['NiagaraEditorUtilities.cpp'][0]).read_text()
    for needle in ('TEXT("ModuloPrecise({0}, {1})")','TEXT("Reciprocal({0})")',
                   'TEXT("floor({0})")','TEXT("ceil({0})")','TEXT("1 - {0}")'):
        if needle not in ops:raise ValueError('SUBUV_NEW_NATIVE_OPERATION_CHANGED')
    if ('float ModuloPrecise(float x, float y){ return x - y * trunc(x/y); }' not in shader or
        'float Reciprocal(float x){ return 1.0f/x; }' not in shader or
        'TEXT("if({0} == 0)\\n\\t{ ")' not in translator or
        'TEXT("if({0} != 0)\\n\\t{ ")' not in translator):
        raise ValueError('SUBUV_NEW_NATIVE_SELECTION_CHANGED')
    if any(needle not in utilities for needle in (
        'FunctionNode->PropagatedStaticSwitchParameters.Num() > 0',
        'ValuePin->DefaultValue = FString();',
        'InputPin->GetFName().IsEqual(PinName) && InputPin->PinType == ValuePin->PinType',
        'ValuePin->DefaultValue = InputPin->DefaultValue;')):
        raise ValueError('SUBUV_NEW_CALLER_PROPAGATION_CHANGED')
    return sources


def modulo(x,y):
    """Finite real-algebra shader ModuloPrecise, NOT Python modulo."""
    if not math.isfinite(x) or not math.isfinite(y) or y == 0:
        raise ValueError('SUBUV_NEW_HOST_MODULO_DOMAIN_UNSUPPORTED')
    return x-y*math.trunc(x/y)


def endpoint_phase(q):
    value = abs(q)
    remainder = modulo(value,1.)
    phase = 1. if remainder == 0. and value > 0. else remainder
    return 1.-phase if q < 0. else phase


def linear_reference(start,end,q,use_start=False,use_end=False):
    """Supplied composed phase q. No curve, clock, random start or map invented."""
    if use_start or use_end:return start+(end-start)*endpoint_phase(q)
    count=max(start,end)-min(start,end)
    # nodes200,204,205 retain the source compensation even outside [0,1].
    value=q*count+(1.-1./max(math.ceil(abs(q)),1.))*q
    return value-1. if q < 0. else value


def infinite_reference(start,end,q,use_start=False,use_end=False,clamp=False,
                       boundary=(0.,1.),blend=False):
    """Supplied accumulated phase; literal0.999990 and ordering retained."""
    count=max(start,end)-min(start,end)
    fractional=1./max(count,1.)
    lo,hi=boundary
    minimum=lo-fractional*abs(lo) if lo < 0. else lo
    b=hi-1.
    intermediate=fractional*b+(b+0.999990)
    maximum=(intermediate-fractional*b if use_end else intermediate) if blend else (
        hi+(0. if use_start or use_end else fractional*hi)-fractional)
    selected=min(max(q,minimum),maximum) if clamp else q
    return start+(end-start)*endpoint_phase(selected) if use_start or use_end else selected*count


def xy_reference(x,y,size,truncate_y=False):
    """Node249 multiplies row by Y-size, intentionally not usual X-width."""
    width,height=size
    xvalue=modulo(width-modulo(abs(x),width),width) if x < 0. else modulo(x,width)
    yvalue=modulo(math.floor(y) if truncate_y else y,height)
    return min(xvalue,width-1.)+min(yvalue,height-1.)*height


def loop_state_reference(accumulated,do_once,offset,playback_time,rate,
                         fractional,playback_mode,scale_value=1.):
    if playback_mode == 'loops':factor=rate
    elif playback_mode == 'frames':factor=fractional*rate
    else:raise ValueError('SUBUV_NEW_PLAYBACK_MODE_UNSUPPORTED')
    # node246 modulo16383 output is disconnected: do NOT wrap returned state.
    return (accumulated if do_once else accumulated+offset)+factor*scale_value*playback_time


def random_timer_reference(timer,interval,interval_time,old_index,draw):
    """Exact child invocation with Trigger=True, supplied already-made RNG draw."""
    remaining=max(timer-interval_time,0.)
    active=remaining > 0.
    return (remaining if active else interval, old_index if active else draw)


def rule(mapsha,defaults):
    result=shared.pure_contract(
        'Typed InputMap/BeginDefaults; actual caller static setup/renderer/mode/start/end/random/playback/boundary/XY/output switches; current parameter map and StackContext state; selected renderer info and two initialized Curve receivers; RNG context/history',
        'All26 MapGet rows are independently PersistentGuid-joined below; current map bindings override fallback, duplicate names remain node-local. Setup fallback does not manufacture caller static selection. Typed blank float/int mapset and comparison inputs reset0; source defaults are not operation catalogue defaults',
        'node270 enum0Automatic/1Manual; RendererType enum0Sprite/1Mesh; AnimationMode exact0Linear/1Curve/2Random/3InfiniteLoop/4DirectIndex(NewEnumerator5). nodes213/109/108/107 select same mode through setup/randomstart/phase/output. Playback0LoopsPerSecond/1FramesPerSecond; Boundary0Clamp/1Wrap; Evaluation0SpawnOnly/1EveryFrame. Caller/static Script.Usage and Script.Context decide branches; runtime bool Select true/false maps native1/0, no eager-producer absence claim',
        'InputMap -> node88 reads DoOnce into Local.Discard (no kill/discard action) -> selected setup270 -> metrics56 -> randomstart/mode109 -> phase/mode108 -> output/mode107 -> alternate binding81 -> DoOnce=true90 -> OutputMap. Detailed branch equations below; no old6248 substitution',
        'SubUVSize renderer/manual float2 atlas grid, not pixels/reciprocal. Continuous float frame/index values retained; no final floor, clamp or renderer blend guessed. PlaybackTime and RandomChangeIntervalTime remain supplied caller time increments, matching interval/rate units; source constants preserved',
        'Local fields and selected state writes preserved; node81 false writes StackContext.SubImageIndex, true writes StackContext.Module.SubImageIndex; BOTH then write StackContext.Module.DoOnce=true. StackContext resolution depends on actual compiler context, not unconditionally Particles')
    result.update(pin_map_sha256=mapsha,persistent_defaults_by_node=defaults,
      setup='Automatic nonDirect: selected node23/82 renderer details -> size/blend; start=UseStart?float/intOverrideStart:0; end=UseEnd?float/intOverrideEnd:XYproduct-1 with source float-to-int assignment retained; mapset18. Automatic Direct selects independent node218/222 details and mapset214 startfloat/int typed0,end=XYproduct-1,ignores start/end overrides. Manual272/279 uses supplied ManualSubImageSize fallback(8,8) and supplied IsSubUVBlendingEnabled fallbackfalse, same UseStart/UseEnd logic; no renderer DI read in selected manual branch. metrics56 count=max(start,end)-min(start,end) (NOT inclusive+1), fractional=Reciprocal(max(count,1)), and min/max fields; no sorting interpolation endpoints',
      random_start='Linear/Curve/Infinite only: node46 false writes RandomNormalizedStartFrame typed0; true node63 exact V2Integer Min0,Max=FrameCount,Seed-1,EvaluationSpawnOnly,Fixedfalse,Overridefalse,SimulationDefaults -> integer draw*fractional. Float FrameCount enters child integer pin via source conversion. Random/Direct mode109 bypasses randomstart writes; do not invent retained draw or force them to0',
      linear_curve='Linear node71 LocalIndex=LookupIndex*LookupIndexScale; Curve node74 LocalIndex=SampleCurve(SubUVCurve,SubUVCurveIndex), no LookupIndexScale multiply. Lookup and both curve indices fallback node52 Script.Context: System literal0,Emitter BeginDefaults.NormalizedLoopAge0,Particle BeginDefaults.NormalizedAge0. q=LocalIndex+RandomNormalizedStartFrame+StartFrameOffset*fractional. Signed endpoint phase: r=ModuloPrecise(abs(q),1); e=(r==0 AND abs(q)>0)?1:r; phase=q<0?1-e:e. If UseStart OR UseEnd, node116 lerp(start,end,phase); else nodes200/204/205 q*count+(1-Reciprocal(max(ceil(abs(q)),1)))*q, negativeq subtract1. node193 BlendEnabled selector has identical true/false values, so no blend-dependent change. Both mode outputs mapset115',
      infinite_loop='node103 rate = LoopsPerSecond?PlayRate:FractionalFrame*FramesPerSecond. node102 UsePlayRateScale?SampleCurve(PlaybackScaleCurve,PlaybackScaleCurveIndex):1. accumulatedNew=rate*scale*PlaybackTime+(DoOnce?AccumulatedLoopTime:AccumulatedLoopTime+StartTimeOffset); node72 writes LocalIndex AND StackContext.Module.AccumulatedLoopTime. Disconnected node246 ModuloPrecise(accumulatedNew,16383) is NOT returned/stored, no invented overflow wrap. q=LocalIndex+RandomNormalizedStartFrame+StartFrameOffset*fractional. Boundary.Wrap usesq. Clamp: lo=Boundary.X,hi=Boundary.Y; min=lo<0?lo-fractional*abs(lo):lo; b=hi-1; intermediate=fractional*b+(b+0.999990). Blend true max=UseEnd?intermediate-fractional*b:intermediate; Blendfalse max=hi+(UseStart OR UseEnd?0:fractional*hi)-fractional. Source clamp(q,min,max); no sorting/repair. UseStart OR UseEnd -> same signed endpoint phase->lerp; else selectedq*FrameCount; mapset2. Time remains accumulated past1 in Wrap mode, not normalized/fract state',
      random='node104 V2Float Min=min(start,end),Max=max(start,end)+(BlendEnabled?0:0.990000); Seed=Module.RandomSeed(default0,overrides child-1). EvaluationType/FixedRandomSeed/OverrideSeed/RandomnessMode are propagated from matching typed caller pins: SetStaticSwitchConstants clears each child DefaultValue then copies caller DefaultValue by same name/type. Saved EveryFrame/false/false/SimulationDefaults pins are NOT authoritative after propagation; absent matching caller is empty, not assumed saved value. Same caller EvaluationType governs node83. node6 writes draw as LocalIndex. node36 Spawn/Event/Default always use node6; Update/SimulationStage node83 SpawnOnly uses node6,EveryFrame uses mapset39. Timer37 Triggertrue receives actual StackContext.Module.RandomSubUVTimer,RandomChangeInterval(default.1),RandomChangeIntervalTime(default0). remaining=max(oldTimer-intervalTime,0),active=remaining>0 BEFORE restart; timer=active?remaining:interval; index=active?current StackContext.SubImageIndex:draw. mapset39 writes timer AND LocalIndex; it reads normal binding even when outputAlternate=true. Timer never receives synthetic Engine.DeltaTime or age',
      direct_xy='DirectIndex mode107 mapset106 uses node247 false DirectFrameIndex (fallback0); true X/Y mode. width=size.X,height=size.Y; x>=0 uses ModuloPrecise(x,width),x<0 uses ModuloPrecise(width-ModuloPrecise(abs(x),width),width); clamp only min(xWrapped,width-1). Y=TruncateY?floor(Y):Y; yWrapped=ModuloPrecise(Y,height); min(yWrapped,height-1); index=xSelected+ySelected*height (node249 height NOT width). NegativeY remains negative; no max0,reverse-row fix,coordinate normalization or round. Zero/invalid atlas size remains actual source invalid arithmetic, not repaired',
      time='Caller PlaybackTime and RandomChangeIntervalTime are current external inputs/default0; neither replaced with a synthetic timer. DoOnce,AccumulatedLoopTime,RandomSubUVTimer persist only via actual selected map writes; upstream reset/lifetime/invocation frequency remains external',
      state='Exact incoming StackContext and Local map values; DoOnce marks invocation end even outsideInfinite; accumulated and timer write only selected branches. Output alternate binding does not retarget timer old-index read. No hidden global state/reset invented',
      rng='Matching V2Integer/V2Float source contracts required; supplied actual compile context,seed,counters,backend and invocation order. Selecting timer hold does not prove random producer unevaluated or preserve RNG counters',
      side_effects='Selected parameter-map writes only; no spawn,kill,event or render dispatch certified',
      resource_binding='Four matching GetSubUVDetails + two SampleCurve + timer/V2RNG source children required. Typed saved alias/native member rules are parametric, compiled DI/default/override joins/initialized resource/current GPU snapshot remain NOT_CERTIFIED; actual curve bUseLUTTrue prerequisite retained, false direct evaluation not inferred',
      typed_external_inputs='Actual caller-selected modes/static compile settings and current map overrides, StackContext resolution/history, renderer/CDO values, initialized sampler output/domain/LUT, RNG and backend remain external; not asset-name constants or guessed static defaults',
      requested_version='4FEB79C0430C227C7F90B5ADF01C5F7A',resolved_version='4FEB79C0430C227C7F90B5ADF01C5F7A',
      execution='NOT_TESTED',per_node_default_binding='NOT_CERTIFIED',compiled_activation='NOT_CERTIFIED',
      backend='Pinned UE5.1.1 graph/native source only; no UE5.0/runtime/physical/visual credit',
      limits='Finite real-algebra fixtures do not establish float32/HLSLlerp/VM/GPU bit parity, NaN/Inf/zeroModulo behavior, actual RNG sequence or resource dispatch. Exact source-invalid domains are not silently repaired')
    return result


def build(data,graphs,root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit') != COMMIT or set(graphs) != {GRAPH}:
        raise ValueError('SUBUV_NEW_SOURCE_SCOPE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items']
    if set(items[GRAPH]['control']['outgoing_graph_edges']) != {items[k]['control']['id'] for k in DEPENDENCIES}:
        raise ValueError('SUBUV_NEW_CHILD_JOIN_CHANGED')
    for child in DEPENDENCIES:
        if not version_rule_proven(items[child]['control']['version_proofs'][VERSION]):
            raise ValueError('SUBUV_NEW_MATCHING_CHILD_UNPROVEN:'+child)
    sources=verify_source(root)
    mapsha,defaults=verify_graph(data,graphs[GRAPH])
    refs=['UE_SOURCE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH_SHA256:'+SPECS[GRAPH][0],
          'CURRENT_PIN_MAP_SHA256:'+mapsha,'PERSISTENT_DEFAULT_ROWS_SHA256:'+DEFAULT_SHA,
          'SUPPLEMENT_ANALYSIS_SHA256:'+info.scale.ENUM_ANALYSIS_SHA]
    refs += [p+':sha256='+sha for p,sha in sources.items()]
    refs += ['MATCHING_CHILD:'+k for k in DEPENDENCIES]
    publish_version_proof(data,GRAPH,VERSION,rule(mapsha,defaults),refs,
                         ['test_ue_stage2_subuv_new_completion_contract.py'],'ue_stage2_subuv_new_completion_contract_v1')
    return derive(data)
