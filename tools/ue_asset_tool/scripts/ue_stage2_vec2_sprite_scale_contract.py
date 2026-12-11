#!/usr/bin/env python3
"""Exact UE5.1.1 Vec2 curve member and sprite scale; no runtime/default DI claim."""
import hashlib
import json
from pathlib import Path

import ue_stage2_color_speed_scale_contract as scale
import ue_stage2_curve_contract as curves
import ue_stage2_curve_lut_source_contract as lut
import ue_stage2_curve_member_contract as members
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared=scale.shared
VERSION=shared.VERSION
COMMIT=scale.COMMIT
GRAPH='GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Size/ScaleSpriteSize.ScaleSpriteSize@04AB280248747B9A305ECF85D283445F'
MEMBER='REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':59F8075F49BD2B67E2D7CE992C75DA61:SampleVector2DCurve'
FLOAT='REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':42D962F444DDFBCB5B7C67A95160ECBC:SampleCurve'
SPECS={GRAPH:('d7362405e6d40e3303d0837b46e155eb5b9efe00bdd7d7f29a1915da5cb1db7e',32,2,False)}
PROJECTION='b4895b61224a16f7a0b59daa7e72db660988e32c0b7216d304e5c2f2068d926c'
NATIVE={
 'Source/Niagara/Private/NiagaraDataInterfaceVector2DCurve.cpp':'d506972dce149c934c09cdfdf2e6d3f8e1059a09919c7ac2cec2dc8779473557',
 'Source/Niagara/Classes/NiagaraDataInterfaceVector2DCurve.h':'a4d54efeaa994f7ee877b020ce8550edfaa7cc9e070ae518e8c2eeee3d386e31'}
ENUM='/Niagara/Enums/SpriteRenderer/ENiagara_ScaleSpriteSize.ENiagara_ScaleSpriteSize'
ENUM_ROWS=[{'index':i,'name':'ENiagara_ScaleSpriteSize::'+n,'value':i} for i,n in enumerate(
 ('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3','ENiagara_MAX'))]
ENUM_LABELS=dict(zip(('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3'),
                    ('Uniform','Uniform Curve','Non-Uniform','Non-Uniform Curve')))
DEFAULTS={'Local.Module.Initial Sprite Size':('X=0.000 Y=0.000',[]),
 'Module.Scale Factor':('(X=1.000000,Y=1.000000)',[]),
 'Transient.SpriteSizeScaleFactor':('(X=1.000000,Y=1.000000)',[]),
 'Module.Initial Sprite Size':('X=0.000 Y=0.000',[]),
 'Module.Uniform Curve Sprite Scale':('', ['17:0']), 'Module.Uniform Curve Index':('0.000000',[]),
 'Module.Uniform Curve Scale':('1.000000',[]), 'Module.Uniform Scale Factor':('1.000000',[]),
 'Module.Non-Uniform Curve Scale':('X=1.000 Y=1.000',[]),
 'Module.Non-Uniform Curve Sprite Scale':('', ['31:0']), 'Module.Non-Uniform Curve Index':('0.000000',[])}
SIGNATURE='(Name="SampleVector2DCurve",Inputs=((Name="Vector2DCurve",TypeDefHandle=(RegisteredTypeIndex=60)),(Name="X",TypeDefHandle=(RegisteredTypeIndex=73))),Outputs=((Name="Value",TypeDefHandle=(RegisteredTypeIndex=77))),bMemberFunction=True,bSupportsCPU=True,bSupportsGPU=True,ContextStageIndex=-1)'


def verify_source(root):
    shared_sources=scale.verify_source(root)
    members.verify_sources(root)
    curves.verify_direct_sources(root)
    bodies={}
    for path,sha in NATIVE.items():
        if shared.sha_file(root/path)!=sha:raise ValueError('VEC2_NATIVE_HASH_CHANGED:'+path)
        bodies[path]=(root/path).read_text()
    cpp,header=bodies.values()
    needles=('SampleCurveName("SampleVector2DCurve")','FNiagaraTypeDefinition(GetClass()), TEXT("Vector2DCurve")',
      'FNiagaraTypeDefinition::GetVec2Def(), TEXT("Value")','BindingInfo.GetNumInputs() == 1 && BindingInfo.GetNumOutputs() == 2',
      'TCurveUseLUTBinder<NDI_FUNC_BINDER(UNiagaraDataInterfaceVector2DCurve, SampleCurve)>::Bind',
      'FMath::Clamp(NormalizeTime(X) * LUTNumSamplesMinusOne',
      'FVector2D A = FVector2D(ShaderLUT[AIndex], ShaderLUT[AIndex + 1])',
      'FVector2D B = FVector2D(ShaderLUT[BIndex], ShaderLUT[BIndex + 1])',
      'return FVector2D(XCurve.Eval(X), YCurve.Eval(X));',
      '*OutSampleX.GetDestAndAdvance() = V.X;', '*OutSampleY.GetDestAndAdvance() = V.Y;',
      'OutputLUT.Add(C.X);','OutputLUT.Add(C.Y);','FunctionInfo.DefinitionName == SampleCurveName')
    if any(n not in cpp for n in needles) or any(n not in header for n in (
      'CurveLUTNumElems = 2','GetCurveNumElems() const override { return CurveLUTNumElems; }',
      'GetCurveSampleFunctionName() const override { return SampleCurveName; }')):
        raise ValueError('VEC2_NATIVE_CHANNEL_DISPATCH_CHANGED')
    return dict(NATIVE,**{p:sha for p,sha in shared_sources.values()})


def verify_graph(data,graph):
    if (graph['engine_version']!='5.1.1-23901901+++UE5+Release-5.1' or
        graph['script_path']+'@'+graph['requested_version']!=GRAPH.split('::',1)[1] or
        graph['resolved_version']!='04AB280248747B9A305ECF85D283445F'):
        raise ValueError('SPRITE_SCALE_VERSION_CHANGED')
    digest=hashlib.sha256(json.dumps(scale.semantic_projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=PROJECTION:raise ValueError('SPRITE_SCALE_GRAPH_SEMANTICS_CHANGED')
    defaults,mapsha=shared.parameter_map_defaults(data,graph,(2,8,11,19,24))
    if defaults!=DEFAULTS:raise ValueError('SPRITE_SCALE_DEFAULT_JOIN_CHANGED')
    path=Path(data['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
    if shared.sha_file(path)!=scale.ENUM_ANALYSIS_SHA:raise ValueError('SPRITE_SCALE_ENUM_ANALYSIS_CHANGED')
    analysis=json.loads(path.read_text())
    if (analysis['enum_tables'].get(ENUM)!=ENUM_ROWS or
        data['stage2_selection_batch']['enum_display_maps'].get(ENUM)!=ENUM_LABELS):
        raise ValueError('SPRITE_SCALE_ENUM_MAPPING_CHANGED')
    props=shared.properties(graph['nodes'][29])
    if (props['Signature']!=SIGNATURE or props['FunctionScript']!='None' or
        props['FunctionSpecifiers']!='()' or graph['nodes'][29]['guid']!='59F8075F49BD2B67E2D7CE992C75DA61'):
        raise ValueError('VEC2_GRAPH_MEMBER_SIGNATURE_CHANGED')
    return mapsha


def sprite_reference(mode,initial,incoming,scale_factor=(1.,1.),curve_value=None,curve_scale=(1.,1.)):
    """Finite algebra fixture with supplied sampling result; not DI invocation."""
    if len(initial)!=2 or len(incoming)!=2:raise ValueError('SPRITE_HOST_FLOAT2_REQUIRED')
    if mode in ('uniform','nonuniform'):factor=scale_factor
    elif mode in ('uniform_curve','nonuniform_curve'):
        if curve_value is None:raise ValueError('SPRITE_HOST_CURVE_RESULT_REQUIRED')
        factor=tuple(a*b for a,b in zip(curve_value,curve_scale))
    else:raise ValueError('SPRITE_HOST_MODE_UNSUPPORTED')
    if len(factor)!=2 or (mode in ('uniform','uniform_curve') and factor[0]!=factor[1]):
        raise ValueError('SPRITE_HOST_MODE_CHANNELS_REQUIRED')
    transient=tuple(a*b for a,b in zip(incoming,factor))
    return tuple(a*b for a,b in zip(initial,transient)),transient


def member_rule():
    result=shared.pure_contract(
      'Exact typed NiagaraDataInterfaceVector2DCurve receiver, float X; native outputs float2 Value(X,Y)',
      'Source graph receiver Module.Non-Uniform Curve Sprite Scale current binding; PersistentGuid fallback source input NonUniformCurve node31. This is a graph receiver expression, not compiled node/default object proof',
      'Native GetFunctions typed member signature and CPU arity1->2. Actual receiver bUseLUT selects TCurveUseLUTBinder, not guessed from other-channel DIs. GPU GetFunctionHLSL accepts exact sample name, inherited template uses class accessor2',
      'LUT=true CPU: r=clamp(NormalizeTime(X)*N,0,N),A=trunc(r),B=(A<N?A+1:A),t=r-A; stride2 read AX/AY and BX/BY, FMath::Lerp. LUT=false CPU: XCurve.Eval(X),YCurve.Eval(X) through exact source RichCurve rules. VM writes X thenY for each instance. GPU source template remaps/saturates/floors, stride2 and storage macro selected by inherited source; no CPU/GPU bit equivalence',
      'Curve time caller units; XY independently sampled raw channels, no scalar replication/color gamma/opacity clamp',
      'Read-only initialized receiver sampling produces Value float2; no spawn/map/event/RNG side effect')
    result.update(resource_binding='Actual compiled owner/index/override, initialized curve receiver, bUseLUT policy, LUT/domain or RichCurve keys, GPU storage/dispatch remain typed external prerequisites. Source-contract proof does not assert retained invocation or that one of the default exports binds node29',
      state='BuildLUT samples XCurve/YCurve at common domain times, stores X thenY. UpdateTimeRanges uses both keyed ranges, no keys domain0..1. Init/copy/cooked/proxy ownership retained by inherited exact curve source; no physical initialization claim',
      proof_scope='PARAMETRIC_REACHABLE_VEC2_MEMBER_SOURCE_NOT_COMPILED_BINDING',execution='NOT_TESTED',per_node_default_binding='NOT_CERTIFIED',
      precision_limit='Exported decimal/host real algebra does not prove float32 or VM/GPU parity')
    return result


def wrapper_rule(mapsha):
    result=shared.pure_contract(
      'InputMap; Module.InitialSpriteSize float2, transient float2, source enum ScaleSpriteSizeMode; uniform scalar/nonuniformfloat2 factor; scalar/Vec2 current curve receiver,index and scale',
      'Fresh PersistentGuid initial size fallback typedfloat2zero, NOT a hidden BeginDefaults read. At entry mapset10 caches Module.InitialSpriteSize to Local.Module.InitialSpriteSize before any mode. Factors/transient ones; curveindices0; uniformcurve scalar multiplier1, nonuniformcurve multiplier(1,1). Caller current overrides replace defaults',
      'Exact enum values0/1/2/3 correspond Uniform/UniformCurve/NonUniform/NonUniformCurve; source native selector excludes MAX. node6 chooses mapsets20/12/3/25 respectively, not all four updates',
      'Uniform factor scalar*incomingfloat2 ->transient then cachedinitial*transient->size. NonUniform factor float2*incoming->transient then initial*transient. UniformCurve node16 sampleScalar*Module.UniformCurveScale node18 -> incomingTransient*scaledSample node13 -> initial*transient node14. NonUniformCurve node29 sampleVec2*Module.NonUniformCurveScale node30 -> incomingTransient*scaledSample node26 -> initial*transient node27. Selected map writes Particles.SpriteSize and Transient.SpriteSizeScaleFactor; no repeated multiplication of current Particles.SpriteSize',
      'Float2 SpriteSize callerunits; signed/raw multiplicative values no clamp, abs, distanceLOD or inferred lifetimecurve',
      'Selected OutputMap after initial Local cache and source branch writes; other map fields preserved')
    result.update(pin_map_sha256=mapsha,time='Caller indices default0, no own clock/dt or automatic NormalizedAge fallback',
      resource_binding='Float and Vec2 member source rules required. Actual initialized receiver/bUseLUT/keys/LUT/current overrides and compiled activation remain external; does not certify binding from visually similar footage',
      backend='Exact UE5.1.1 only; no UE5.0 or runtime/physical/visual claim',execution='NOT_TESTED',limits='Finite supplied curve host fixture, not implementation-rounding or interpolation bit parity')
    return result


def build(data,graphs,root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit')!=COMMIT or set(graphs)!=set(SPECS):
        raise ValueError('SPRITE_SCALE_SOURCE_SCOPE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items']
    if not version_rule_proven(items[FLOAT]['control']['version_proofs'][VERSION]):
        raise ValueError('SPRITE_SCALE_FLOAT_MEMBER_UNPROVEN')
    if set(items[GRAPH]['control']['outgoing_graph_edges'])!={items[k]['control']['id'] for k in (FLOAT,MEMBER)}:
        raise ValueError('SPRITE_SCALE_CHILD_JOIN_CHANGED')
    sources=verify_source(root);mapsha=verify_graph(data,graphs[GRAPH])
    refs=['UE_SOURCE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH_SHA256:'+SPECS[GRAPH][0],
          'CURRENT_PIN_MAP_SHA256:'+mapsha,'SUPPLEMENT_ANALYSIS_SHA256:'+scale.ENUM_ANALYSIS_SHA]
    refs += [p+':sha256='+sha for p,sha in sources.items()]
    refs += [p+':sha256='+sha for p,sha in curves.DIRECT.values()]
    refs += [p+':sha256='+sha for p,sha in curves.NATIVE.values()]
    refs += [p+':sha256='+sha for p,sha in members.BRIDGE.items()]
    refs += ['MATCHING_FLOAT_CHILD:'+FLOAT]
    tests=['test_ue_stage2_vec2_sprite_scale_contract.py']
    publish_version_proof(data,MEMBER,VERSION,member_rule(),refs,tests,'ue_stage2_vec2_sprite_scale_contract_v1')
    publish_version_proof(data,GRAPH,VERSION,wrapper_rule(mapsha),refs,tests,'ue_stage2_vec2_sprite_scale_contract_v1')
    return derive(data)
