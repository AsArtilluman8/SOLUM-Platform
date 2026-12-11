"""Exact selected V2 ConeMask source composition; no runtime/visual claim."""
import hashlib
import json
import math
import ue_stage2_color_speed_scale_contract as scale
from ue_stage2_status_ready import derive,publish_version_proof,version_rule_proven

shared,VERSION,COMMIT=scale.shared,scale.VERSION,scale.COMMIT
KEY='NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/ConeMask.ConeMask@'+'0'*32
SPECS={KEY:('7010b3550ed3bb33ab58e6a85a9522a08e042a1721676b6e12f857cd7ed1d5b7',33,5,False)}
PROJECTION='c0f1388f30532f074f7b0ac42ad2220e0e0e2a10df089850b8a3d73bcb258943'


def verify_graph(g):
    if (g['script_path']+'@'+g['requested_version']!=KEY.split('::',1)[1] or
        g['resolved_version']!='A0C00E9E498005874F2A05959CDCFE79' or
        g['engine_version']!='5.1.1-23901901+++UE5+Release-5.1'):
        raise ValueError('CONE_SOURCE_VERSION_CHANGED')
    projection=hashlib.sha256(json.dumps(scale.semantic_projection(g),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if projection!=PROJECTION:raise ValueError('CONE_GRAPH_CHANGED')


def cone_reference(axis,point,apex,angle,falloff,radius,radial_falloff,use_radial):
    """Finite, regular domain fixture; no epsilon/acos clamp beyond source graph."""
    if type(use_radial) is not bool:raise ValueError('CONE_STATIC_BOOL_REQUIRED')
    delta=tuple(a-b for a,b in zip(point,apex))
    axis2=sum(x*x for x in axis);delta2=sum(x*x for x in delta)
    lo=max(angle,0.);hi=lo+max(falloff,.000001)
    if axis2<.00001**2 or delta2<.00001**2 or hi<.000002:
        angular=0.
    else:
        dot=sum(a*b for a,b in zip(axis,delta))/math.sqrt(axis2*delta2)
        degrees=math.degrees(math.acos(dot))
        angular=1-max(0.,min(1.,(degrees-lo)/(hi-lo)))
    if not use_radial:return angular
    radial=1-max(0.,min(1.,(math.sqrt(delta2)-radius)/max(radial_falloff,.000001)))
    return angular*radial


def build(data,graphs,root):
    if set(graphs)!=set(SPECS) or data['stage2_native_source_batch']['ue_commit']!=COMMIT:
        raise ValueError('CONE_SOURCE_SCOPE_CHANGED')
    sources=scale.verify_source(root);shared.verify_arithmetic_source(root)
    verify_graph(graphs[KEY])
    items=data['stage2_active_dependency_worklist']['items'];byid={v['control']['id']:v for v in items.values()}
    edges=items[KEY]['control']['outgoing_graph_edges']
    if len(edges)!=3 or any(not version_rule_proven(byid[e]['control']['version_proofs'].get(VERSION,{})) for e in edges):
        raise ValueError('CONE_CHILD_RULE_UNPROVEN')
    r=shared.pure_contract('Typed float3 ConeAxis/SamplePosition/ConeApex; float ConeAngle/FalloffAngle/Radius/RadialFalloff; compile-time UseRadialFalloff',
        'Saved VarData: axis/point/apex zero, ConeAngle45/FalloffAngle45, Radius0/RadialFalloff0. Empty true If float pin resets FNiagaraFloat default0 via schema/type utilities, not guessed catalogue default. Caller overrides retained',
        'BelowThreshold(axis) OR BelowThreshold(point-apex) OR upperAngle<.000002 selects0; otherwise angular remap. UseRadialFalloff false→angular; true→angular*radial',
        'delta=point-apex. DirectionAndLengthSafe applied independently to axis/delta, threshold.00001/fallback0. FindAngle outputs degrees acos(dot) without extra clamp. lowerAngle=max(ConeAngle,0); upper=lower+max(FalloffAngle,.000001). RemapRange angle lower..upper→1..0 clamped. Radial Length(delta) remap Radius..Radius+max(RadialFalloff,.000001)→1..0 clamped. No dividing angle by2',
        'Cone/falloff angles degrees; point/radius same UE distance units, resulting mask dimensionless',
        'Mask float only, no particle mutation/world action')
    r.update(time='Pure query at caller current time; no timer',rng='None',state='Native If compiles producer inputs; branch output does not imply lazy evaluation. Singular floating-point/acos behavior not artistically repaired',
        space='Caller axis/point/apex must be in same source space; wrapper does not silently transform',
        resource_binding='Exact saved pin/type/edge/default projection and matching-version three child proofs',
        typed_external_inputs='Caller supplies current axis/position/apex and angles/radii; compile context supplies UseRadialFalloff',
        execution='NOT_TESTED',visual='NOT_TESTED')
    refs=['UE_COMMIT:'+COMMIT,'EDITOR_GRAPH_SHA256:'+SPECS[KEY][0]]+['MATCHING_CHILD:'+e for e in edges]
    refs += [p+':sha256='+h for p,h in list(sources.values())+list(shared.ARITHMETIC_SOURCE.values())]
    publish_version_proof(data,KEY,VERSION,r,refs,['test_ue_stage2_cone_mask_completion_contract.py'],'ue_stage2_cone_mask_v2_source_v1')
    return derive(data)
