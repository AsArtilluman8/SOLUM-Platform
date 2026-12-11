#!/usr/bin/env python3
"""UE5.1.1 color/speed scale source rules. No runtime or UE5.0 promotion."""
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
import ue_stage2_dynamic_material_contract as materials
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

VERSION = shared.VERSION
COMMIT = 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
COLOR = 'GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Color/ScaleColor.ScaleColor@00000000000000000000000000000000'
SPEED = 'GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Size/ScaleSpriteSizeBySpeed.ScaleSpriteSizeBySpeed@00000000000000000000000000000000'
SPECS = {
    COLOR: ('4859a21c1ccf435026d92c7e7436a43790a902485809e2af62aa9ffb7c410372', 40, 1, False),
    SPEED: ('84c35729e9d3262f1dc29ed778f247b466dc0fd389af5098d35ad08b9521b8c8', 27, 2, False),
}
RESOLVED = {COLOR: 'D09664B845FC310262B53890FC68F7E8', SPEED: '435BCD4F4C3DDED15753099DD4807A60'}
PROJECTION = {COLOR: 'd70e6d11bf6a8a65082025c168e11fcc4ee69a201b13d9bb0ebbac0db00fbf4d',
              SPEED: 'e07dfe85b709cda51dd2bf4b47e37f47e2e1ce607756f2dcdc30be402eadfe99'}
DEPENDENCIES = {
    COLOR: ['REACHABLE_SCRIPTLESS_SIGNATURE::' + COLOR.split('::',1)[1] + ':5A31601044D81812884FBC8AF64F5CBB:SampleColorCurve'],
    SPEED: ['NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/DirectionAndLengthSafe.DirectionAndLengthSafe@25933E6F43129927B4A40B91DF6E2B1E',
            'REACHABLE_SCRIPTLESS_SIGNATURE::' + SPEED.split('::',1)[1] + ':F69AFDD74DEDD2B9B61E6CA85668C6F9:SampleCurve'],
}
MAP_INDICES = {COLOR:(2,6,9,10,25,26,36,37,38), SPEED:(2,15,17,18,21)}
ENUM_PATH = '/Niagara/Enums/ENiagaraScaleColorMode.ENiagaraScaleColorMode'
ENUM_ANALYSIS_SHA = '136e3bfdc108e3fb931cffa82d50edaa13207945ac2e047236c268e5c36b6694'
ENUM_ROWS = [{'index':i,'name':'ENiagaraScaleColorMode::'+name,'value':i}
             for i,name in enumerate(('NewEnumerator0','NewEnumerator1','NewEnumerator2','ENiagaraScaleColorMode_MAX'))]
ENUM_LABELS = dict(zip(('NewEnumerator0','NewEnumerator1','NewEnumerator2'),
                       ('RGB and Alpha Separately','RGBA Together','RGBA Linear Color Curve')))
DEFAULTS = {
    COLOR: {
        'Module.Color Value To Scale': ('(R=1.000000,G=1.000000,B=1.000000,A=1.000000)', ['26:1']),
        'Transient.ParticleColorScaleFactor': ('(R=1.000000,G=1.000000,B=1.000000,A=1.000000)', []),
        'Module.Scale RGB': ('1.000000,1.000000,1.000000', []), 'Module.Scale Alpha': ('1', []),
        'Particles.Initial.Color': ('(R=1.000000,G=1.000000,B=1.000000,A=1.000000)', []),
        'Module.Scale RGBA': ('1.000000,1.000000,1.000000,1.000000', []),
        'Module.Linear Color Curve': ('', ['33:0']), 'Module.Curve Index': ('0.000000', ['35:3']),
        'Emitter.NormalizedLoopAge': ('0.000000', []), 'System.NormalizedLoopAge': ('0.000000', []),
        'Particles.NormalizedAge': ('0.000000', [])},
    SPEED: {'Module.Source Velocity': ('0.000,0.000,0.000', ['18:1']), 'Module.Velocity Threshold': ('1000', []),
        'Module.Min Scale Factor': ('(X=1.000000,Y=1.000000)', []), 'Module.Max Scale Factor': ('(X=2.000000,Y=2.000000)', []),
        'Transient.SpriteSizeScaleFactor': ('(X=1.000000,Y=1.000000)', []),
        'Module.Initial Sprite Size': ('X=0.000 Y=0.000', ['21:2']), 'Module.Sample Scale Factor By Curve': ('false', []),
        'Module.Scale Factor Curve': ('', ['24:0']), 'Local.Module.NormalizedVelocityRange': ('0.000000', []),
        'Particles.Velocity': ('0.000,0.000,0.000', []), 'Particles.Initial.SpriteSize': ('X=0.000 Y=0.000', [])},
}


def semantic_projection(graph):
    keys={'Input','Usage','OpName','Connections','InputParameterName','SwitchTypeData','NumOptionsPerVariable',
          'Signature','FunctionScript','SelectedScriptVersion','bIsNodeEnabled','EnabledState',
          'PinOutputToPinDefaultPersistentId','PropagatedStaticSwitchParameters','AutowireMakeType','AutowireBreakType'}
    return [{'class':n['class'], 'properties':{k:v for k,v in shared.properties(n).items() if k in keys},
             'pins':[{k:p[k] for k in ('key','guid','name','direction','default_value','linked_pin_keys','type')}
                     for p in n['pins']]} for n in graph['nodes']]


def verify_graph(data,item,graph):
    if (item not in SPECS or graph['script_path']+'@'+graph['requested_version'] != item.split('::',1)[1] or
        graph['resolved_version'] != RESOLVED[item] or graph['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1'):
        raise ValueError('SCALE_GRAPH_VERSION_CHANGED')
    digest=hashlib.sha256(json.dumps(semantic_projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=PROJECTION[item]:
        raise ValueError('SCALE_GRAPH_SEMANTICS_CHANGED')
    defaults,map_sha=shared.parameter_map_defaults(data,graph,MAP_INDICES[item])
    if defaults!=DEFAULTS[item]:
        raise ValueError('SCALE_PERSISTENT_GUID_DEFAULTS_CHANGED')
    # The duplicate base-color gets belong to independent mode branches. Verify
    # them independently instead of letting a later dictionary key hide a join.
    if item==COLOR:
        analysis=Path(data['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
        if shared.sha_file(analysis)!=ENUM_ANALYSIS_SHA:
            raise ValueError('SCALE_COLOR_ENUM_ANALYSIS_CHANGED')
        verify_enum_map(data,json.loads(analysis.read_text()))
        for index,source in ((2,'6:1'),(9,'10:1'),(25,'26:1')):
            local,_=shared.parameter_map_defaults(data,graph,(index,))
            if local['Module.Color Value To Scale'] != ('(R=1.000000,G=1.000000,B=1.000000,A=1.000000)',[source]):
                raise ValueError('SCALE_COLOR_MODE_BASE_JOIN_CHANGED')
    return map_sha


def verify_enum_map(data,analysis):
    if (analysis.get('enum_tables',{}).get(ENUM_PATH)!=ENUM_ROWS or
        data.get('stage2_selection_batch',{}).get('enum_display_maps',{}).get(ENUM_PATH)!=ENUM_LABELS):
        raise ValueError('SCALE_COLOR_ENUM_VALUES_OR_LABELS_CHANGED')


def verify_source(root):
    sources=materials.verify_sources(root)
    shared.verify_arithmetic_source(root)
    for name in ('NiagaraEditorCommon.cpp','EdGraphSchema_Niagara.cpp','NiagaraEditorUtilities.cpp','NiagaraTypes.h'):
        sources[name]=shared.SOURCE[name]
        relative,digest=sources[name]
        if shared.sha_file(root/relative)!=digest:
            raise ValueError('SCALE_NATIVE_SOURCE_CHANGED:'+name)
    switch=(root/sources['NiagaraNodeStaticSwitch.cpp'][0]).read_text()
    for literal in ('EnumIndex < Enum->NumEnums() - 1', 'OptionValues.Add(Enum->GetValueByIndex(EnumIndex))',
                    'AddOptionPin(Variable, OptionValues[i])'):
        if literal not in switch:raise ValueError('SCALE_NATIVE_ENUM_SELECTOR_CHANGED')
    arithmetic=(root/sources['NiagaraEditorCommon.cpp'][0]).read_text()
    if 'TEXT("lerp({0},{1},{2})")' not in arithmetic:
        raise ValueError('SCALE_NATIVE_LERP_CHANGED')
    return sources


def color_reference(mode,base,incoming,rgb=(1.,1.,1.),alpha=1.,rgba=(1.,1.,1.,1.),
                    rgb_enabled=True,alpha_enabled=True,rgba_enabled=True,curve_value=None):
    """Supplied curve result / labeled modes only; not sampling or enum binding."""
    if any(type(v) is not bool for v in (rgb_enabled,alpha_enabled,rgba_enabled)):
        raise ValueError('SCALE_COLOR_HOST_SELECTOR_UNSUPPORTED')
    if len(base)!=4 or len(incoming)!=4 or len(rgb)!=3 or len(rgba)!=4:
        raise ValueError('SCALE_COLOR_HOST_CHANNEL_COUNT_UNSUPPORTED')
    if mode=='separate':
        factor=tuple(rgb if rgb_enabled else (1.,)*3)+(alpha if alpha_enabled else 1.,)
        transient=tuple(a*b for a,b in zip(incoming,factor))
    elif mode=='together':
        if not rgba_enabled:return tuple(base),tuple(incoming)
        transient=tuple(a*b for a,b in zip(rgba,incoming))
    elif mode=='curve':
        if curve_value is None or len(curve_value)!=4:
            raise ValueError('SCALE_COLOR_HOST_CURVE_RESULT_REQUIRED')
        transient=tuple(a*b for a,b in zip(curve_value,incoming))
    else:
        raise ValueError('SCALE_COLOR_HOST_MODE_UNSUPPORTED')
    return tuple(a*b for a,b in zip(base,transient)),transient


def speed_reference(velocity,threshold,initial,incoming,min_scale=(1.,1.),max_scale=(2.,2.),
                    sample_curve=False,curve_value=None):
    """Finite source-algebra fixture; exact child/backend rounding separate."""
    if type(sample_curve) is not bool or len(velocity)!=3 or any(len(v)!=2 for v in (initial,incoming,min_scale,max_scale)):
        raise ValueError('SCALE_SPEED_HOST_TYPED_INPUT_UNSUPPORTED')
    if not all(math.isfinite(x) for x in (*velocity,threshold,*initial,*incoming,*min_scale,*max_scale)):
        raise ValueError('SCALE_SPEED_HOST_FINITE_DOMAIN_UNSUPPORTED')
    dot=sum(x*x for x in velocity)
    length=0. if dot < 0.000010**2 else math.sqrt(dot)
    top=max(threshold,.0001)
    normalized=max(.0001,min(length,top))/top
    if sample_curve and (curve_value is None or not math.isfinite(curve_value)):
        raise ValueError('SCALE_SPEED_HOST_CURVE_RESULT_REQUIRED')
    value=curve_value if sample_curve else normalized
    alpha=max(0.,min(value,1.))
    factor=tuple(a+(b-a)*alpha for a,b in zip(min_scale,max_scale))
    transient=tuple(a*b for a,b in zip(factor,incoming))
    size=tuple(a*b for a,b in zip(transient,initial))
    return {'normalized':normalized,'alpha':alpha,'transient':transient,'size':size}


def rule(item,map_sha):
    if item==COLOR:
        contract=shared.pure_contract(
            'InputMap, Begin Defaults, caller static Scale Mode/ScaleRGB/ScaleA/ScaleRGBA; base LinearColor, incoming transient LinearColor factor, vec3 RGB scale,float alpha,vec4 RGBA,ColorCurve DI,index float',
            'Per-mode PersistentGuid base fallback reads Particles.Initial.Color from Begin Defaults (colorones). Transient factor/color scaling ones. Curve DI fallback ColorCurve node33. CurveIndex fallback from Begin Defaults System.NormalizedLoopAge/Emitter.NormalizedLoopAge/Particles.NormalizedAge selected by Script.Context; clocks fallback0. Current map bindings override all fallbacks',
            'Exact Editor enum NewEnumerator0/1/2 values0/1/2 map to RGB and Alpha Separately / RGBA Together / RGBA Linear Color Curve. Native GetOptionValues excludes MAX and GetValueByIndex determines AddOptionPin order: node8 inputs0/1/2 select separate/together/curve maps. Separate static false flags substitute ones; Together ScaleRGBA false preserves base and transient without multiplying them; Curve samples exact receiver at supplied/current-context index',
            'Separate: node23 incomingTransient * MakeColor(rgbSelected,alphaSelected) -> newFactor; node24 baseColor * newFactor -> color; mapset3 writes both. Together true: node19 ScaleRGBA * incomingTransient -> factor; node14 baseColor*factor->color. Together false: node18 selects baseColor and incomingTransient unchanged; mapset12 writes them. Curve: node34 SampleColorCurve(DI,index); node32 sampledColor*incomingTransient -> factor; node30 baseColor*factor -> color; mapset28 writes both. node8 picks one map branch. No accumulation through prior current Particles.Color, no gamma conversion/clamp/premultiplication',
            'LinearColor channels remain raw source linear values; no pixel material/lighting semantics',
            'Selected OutputMap writes Particles.Color and Transient.ParticleColorScaleFactor; other fields preserved')
        contract.update(time='Curve-index fallback uses source Script.Context clock from Begin Defaults; caller override allowed. No independent renderer-frame clock',
                        rng='NOT_APPLICABLE: no RNG',state='Explicit transient factor composition and initial-color snapshot; reset/initial lifetime owned by upstream caller')
    else:
        contract=shared.pure_contract(
            'InputMap/Begin Defaults; source velocity float3,threshold float,initial SpriteSize float2,min/maxScale float2,transient factor float2; runtime SampleScaleFactorByCurve bool,Curve DI',
            'Fresh PersistentGuid defaults: velocity fallback BeginDefaults Particles.Velocity zero; threshold1000; minScale(1,1),maxScale(2,2),transient(1,1); initialSize fallback BeginDefaults Particles.Initial.SpriteSize zero; SampleScaleFactorByCurve false; ScaleCurve DI node24. Local.NormalizedVelocityRange fallback0 overridden by preceding mapset16',
            'Child DirectionAndLengthSafe checks dot(V,V)<(.000010)^2. node26 below-threshold true chooses typedfloat0, false childLength. Runtime If node8 chooses sampled curve result when booltrue else normalizedRange; this is NOT static absence and does not prove sampler evaluation is lazy',
            'node14 max(threshold,.0001)->top; node6 clamp(selectedLength,.0001,top); node3 divide bytop -> normalized; mapset16 Local.Module.NormalizedVelocityRange. node7 SampleCurve(DI,normalized); node8 runtime selects sample or normalized; node12 clamp(selected,0,1)->alpha; node5 Numeric::Lerp emits exact HLSL lerp({0},{1},{2}) with operands minScale,maxScale,alpha ->factor (host algebra is not float32 rounding parity); node23 factor*incomingTransient -> newFactor; node4 newFactor*initialSize -> SpriteSize. mapset9 writes transient and SpriteSize. Zero velocity normally yields .0001/top, NOT normalizedzero; negative/tiny threshold gives top=.0001. No arbitrary speed cutoff or current-size compounding',
            'Velocity and threshold caller speed units; float2 scale multiplicative; source literals .0001/.000010 preserved',
            'OutputMap after Local.NormalizedVelocityRange then Transient.SpriteSizeScaleFactor and Particles.SpriteSize writes')
        contract.update(time='No own dt/clock; current caller velocity and optional sampled curve at speed-normalized index',
                        state='Transient factor composes previous module contributions; initial SpriteSize from BeginDefaults, not repeatedly multiplying current size')
    contract.update(pin_map_sha256=map_sha,requested_version=item.split('@')[-1],resolved_version=RESOLVED[item],
                    resource_binding='Matching source-proven member signature/curve receiver rules are prerequisites; these parent wrappers do not independently certify per-node compiled DI binding, initialized resources or runtime curve output',
                    typed_external_inputs='Caller typed map/static settings, compile-context and initialized curve receiver/current resource; no asset-name overrides',
                    backend='Exact UE5.1.1 source graph and pinned translator/default source only; no UE5.0 or SOLUM/VM/GPU execution claim',
                    limits='Host fixtures use supplied curve output and real-algebra finite values; float32 rounding, HLSL lerp implementation, NaN/Inf, evaluation eagerness and physical sampler/runtime parity remain separate')
    return contract


def build(data,graphs,root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit')!=COMMIT or set(graphs)!=set(SPECS):
        raise ValueError('SCALE_SOURCE_SCOPE_CHANGED')
    items=data['stage2_active_dependency_worklist']['items']
    for item in SPECS:
        expected={items[child]['control']['id'] for child in DEPENDENCIES[item]}
        if set(items[item]['control']['outgoing_graph_edges'])!=expected:
            raise ValueError('SCALE_CHILD_JOIN_CHANGED')
        for child in DEPENDENCIES[item]:
            if not version_rule_proven(items[child]['control']['version_proofs'][VERSION]):
                raise ValueError('SCALE_MATCHING_CHILD_UNPROVEN:'+child)
    sources=verify_source(root)
    for item in SPECS:
        map_sha=verify_graph(data,item,graphs[item])
        refs=['UE_SOURCE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH_SHA256:'+SPECS[item][0],'CURRENT_PIN_MAP_SHA256:'+map_sha]
        refs += ['MATCHING_CHILD:'+child for child in DEPENDENCIES[item]]
        refs += [path+':sha256='+digest for path,digest in sources.values()]
        if item==COLOR:refs += ['SUPPLEMENT_ANALYSIS_SHA256:'+ENUM_ANALYSIS_SHA]
        publish_version_proof(data,item,VERSION,rule(item,map_sha),refs,
                              ['test_ue_stage2_color_speed_scale_contract.py'],'ue_stage2_color_speed_scale_contract_v1')
    return derive(data)
