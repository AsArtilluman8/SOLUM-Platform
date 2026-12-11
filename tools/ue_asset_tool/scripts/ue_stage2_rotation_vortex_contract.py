"""Exact UE5.1.1 angular and vortex source wrappers, not runtime integration."""
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_space_output_contract as space
import ue_stage2_color_speed_scale_contract as scale
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared, VERSION, COMMIT = scale.shared, scale.VERSION, scale.COMMIT
ROT = 'GRAPH_FUNCTION_VERSION::/Niagara/Modules/Collision/AddRotationalVelocity.AddRotationalVelocity@'+'0'*32
VORTEX = 'GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Velocity/VortexVelocity.VortexVelocity@8C169F89458D6344A9737F980FC739C5'
SPECS = {ROT: ('1ca9aaf7917fff9db978c152601d4a6af5e40714d8456ba36524a173e6f68b67',20,5,False),
         VORTEX: ('c1d6e06359dd98178c09ea94caadbd776ea511b089e6374d093649a18f60a733',25,3,False)}
PROJECTION = {ROT:'dfee5fa307e3b77c9fcf9b67b52264433fa01d48d068f8b396a31022879003de',
              VORTEX:'31a4913c70f0abaa2127aa9bb7732fd5c6f14a53d54b17b05536f64b5cd4dc9f'}
RESOLVED = {ROT:'484548A2451C71315743719F886CE004',VORTEX:VORTEX.rsplit('@',1)[1]}
ENUM_PATH='/Niagara/Enums/ENiagaraMeshTransforms.ENiagaraMeshTransforms'
ENUM_LABELS=dict(zip(('NewEnumerator0','NewEnumerator1','NewEnumerator2','NewEnumerator3'),('Simulation','World','Local','Mesh')))

def verify_enum(data):
    analysis=Path(data['stage2_editor_supplement']['archive_path']).parent/'analysis.json'
    if shared.sha_file(analysis)!=scale.ENUM_ANALYSIS_SHA:
        raise ValueError('ROTATION_ENUM_SOURCE_CHANGED')
    rows=[{'index':i,'name':'ENiagaraMeshTransforms::'+name,'value':i} for i,name in enumerate((*ENUM_LABELS,'ENiagaraMeshTransforms_MAX'))]
    if (json.loads(analysis.read_bytes()).get('enum_tables',{}).get(ENUM_PATH)!=rows or
        data.get('stage2_selection_batch',{}).get('enum_display_maps',{}).get(ENUM_PATH)!=ENUM_LABELS):
        raise ValueError('ROTATION_ENUM_JOIN_CHANGED')
DEFAULTS = {
 ROT:{'Module.Rotation Rate':('0.000,0.000,0.000',[]), 'Particles.MeshOrientation':('0.000,0.000,0.000,1.000',[]),
      'Particles.RotationalVelocity':('0.000,0.000,0.000',[])},
 VORTEX:{'Module.Vortex Origin':('0.000,0.000,0.000',['18:1']), 'Particles.Position':('0.000,0.000,0.000',['18:1']),
 'Module.Influence Falloff Radius':('500',[]),'Module.Vortex Axis':('0.000,0.000,1.000000',[]),
 'Module.Vortex Axis Coordinate Space':('Local',[]),'Module.Use Influence Falloff':('false',[]),
 'Module.Velocity Amount':('200.000',[]),'Module.Influence Falloff Exponent':('1',[]),
 'Module.Invert Influence Falloff':('true',[]),'Local.Module.Inverse Normalized Range':('0.000000',[]),
 'Local.Module.NormalizedRange':('0.000000',[]),'Particles.Initial.Velocity':('0.000,0.000,0.000',[]),
 'Local.Module.VortexVector':('0.000,0.000,0.000',[]),'Module.Delta Time':('0.000000',[])} }


def verify_graph(data,key,g):
    if (g['engine_version']!='5.1.1-23901901+++UE5+Release-5.1' or
        g['script_path']+'@'+g['requested_version']!=key.split('::',1)[1] or g['resolved_version']!=RESOLVED[key]):
        raise ValueError('ROT_VORTEX_VERSION_CHANGED')
    if hashlib.sha256(json.dumps(scale.semantic_projection(g),sort_keys=True,separators=(',',':')).encode()).hexdigest()!=PROJECTION[key]:
        raise ValueError('ROT_VORTEX_GRAPH_CHANGED')
    indices=[i for i,n in enumerate(g['nodes']) if n['class']=='NiagaraNodeParameterMapGet']
    defaults,sha=shared.parameter_map_defaults(data,g,indices)
    if defaults!=DEFAULTS[key]:raise ValueError('ROT_VORTEX_DEFAULT_JOIN_CHANGED')
    return sha


def vortex_reference(initial,origin_direction,axis,amount,use_falloff,invert,norm,inverse,exponent,spawn,dt):
    if any(type(v) is not bool for v in (use_falloff,invert,spawn)):
        raise ValueError('VORTEX_TYPED_SELECTOR_REQUIRED')
    x,y,z=origin_direction; a,b,c=axis
    cross=(y*c-z*b,z*a-x*c,x*b-y*a)
    f=amount*(max(0., inverse if invert else norm)**exponent) if use_falloff else amount
    return tuple(v+k*f*(1 if spawn else dt) for v,k in zip(initial,cross))


def rotation_reference(prior,selected_transformed_rate):
    return tuple(a+b*math.tau for a,b in zip(prior,selected_transformed_rate)), True


def rule(key,mapsha):
    angular=key==ROT
    r=shared.pure_contract(
        ('InputMap, float3 RotationRate, current RotationalVelocity, current MeshOrientation, static CoordinateSpace and source component transforms' if angular else
         'InputMap, current Position/Origin/Axis/source axis space, source distance normalization, initialVelocity, amount/falloff flags/exponent and current DeltaTime/ScriptUsage'),
        'Exact PersistentGuid defaults below; map inputs override independently. '+('RotationRate/current velocity0,orientationidentity' if angular else
        'Origin/Position defaults LINKED SimulationPosition, not origin0. Actual UseInfluenceFalloff=false and InvertInfluenceFalloff=true; adjacent pin order is NOT default association'),
        ('Static CoordinateSpace Simulation/World/Local use matching TransformVector no-scale→Simulation; Mesh uses inverse MeshOrientation→MultiplyVectorWithQuaternion. No guessed normalization or world transform' if angular else
         'UseFalloff selects amount*pow(max(0,selectedrange),exponent) or amount; Invert selects InverseNormalizedRange vs NormalizedRange. ScriptUsage Spawn uses full vector, allother usage routes multiply by callerDeltaTime'),
        ('Rate*TWO_PI first; selected source transform, then ADD prior RotationalVelocity; MapSet writes velocity then ALWAYS RotationalVelocityEnabled=true. No DeltaTime multiplication' if angular else
         'NormalizeDistanceRange(Origin,Position,Radius,FallbackZ) writes normalized/inverse ranges and unit OriginVector. Axis transformed no-scale toSimulation. VortexVector=cross(OriginVector,Axis), not reversed. Factor then ScriptUsage step; write Velocity=Particles.Initial.Velocity+vortexDelta, not accumulate current Velocity each frame'),
        ('Angular source rate in turns/sec converted radians/sec; no integration clock' if angular else 'Source velocity units; dt seconds outsideSpawn. Position/radius matching UE units; selected normalized ranges dimensionless'),
        'Read-only input map, exact selected source child transforms and output map writes; no independent simulation/manager',
    )
    r.update(pin_map_sha256=mapsha, exact_defaults=DEFAULTS[key],
      time='Caller scriptusage/time context required; no wallclock, arbitrary dt or guessed spawn/update route',
      state='Preserve other map fields. Source NodeIf compiles both producers; selected output not proof of lazy evaluation',
      rng='No RNG in wrappers',
      resource_binding='Matching exact-version nested child proofs required; current source matrices/quaternion/map/scriptusage are owner inputs, not fabricated from screenshot',
      typed_external_inputs='Typed current map, selected compile CoordinateSpace/ScriptUsage, current source transform and initial snapshots. Actual compiled-call activation remains independently required',
      execution='NOT_TESTED',backend='ExactUE5.1.1 only;no5.0/CPU-GPU numerical/visual claim')
    return r


def build(data,graphs,source):
    if data['stage2_native_source_batch']['ue_commit']!=COMMIT or set(graphs)!=set(SPECS):
        raise ValueError('ROT_VORTEX_SCOPE_CHANGED')
    verify_enum(data)
    sources=scale.verify_source(source);space.verify_source(source)
    ops=(source/shared.SOURCE['NiagaraEditorCommon.cpp'][0]).read_text()
    if any(t not in ops for t in ('TEXT("cross({0},{1})")','TEXT("pow(max(0, {0}),{1})")','TEXT("TWO_PI")')):
        raise ValueError('ROT_VORTEX_NATIVE_OPERATION_CHANGED')
    items=data['stage2_active_dependency_worklist']['items'];byid={r['control']['id']:r for r in items.values()}
    for key,g in graphs.items():
        edges=items[key]['control']['outgoing_graph_edges']
        if len(edges)!=3 or any(not version_rule_proven(byid[e]['control']['version_proofs'][VERSION]) for e in edges):
            raise ValueError('ROT_VORTEX_CHILD_SOURCE_UNPROVEN')
        sha=verify_graph(data,key,g)
        refs=['UE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH_SHA256:'+SPECS[key][0],'PIN_MAP_SHA256:'+sha]+['MATCHING_CHILD:'+e for e in edges]
        refs += [p+':sha256='+h for p,h in sources.values()]
        if key==ROT: refs += ['SUPPLEMENT_ANALYSIS_SHA256:'+scale.ENUM_ANALYSIS_SHA,'EXACT_ENUM:'+ENUM_PATH]
        publish_version_proof(data,key,VERSION,rule(key,sha),refs,['test_ue_stage2_rotation_vortex_contract.py'],'ue_stage2_rotation_vortex_contract_v1')
    return derive(data)
