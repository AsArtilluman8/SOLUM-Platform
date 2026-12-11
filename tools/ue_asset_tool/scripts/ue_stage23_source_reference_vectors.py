"""Portable finite UE-source fixtures, NOT a renderer or a Niagara scheduler.

Expected values come from the already source-reviewed Stage2 equation helpers,
not from SOLUM outputs. Current fixture inputs are explicitly supplied, never
presented as an observed donor gameplay/particle trace or float32 GPU parity.
"""
import hashlib
import json
from pathlib import Path

import ue_stage2_owner_activation_completion_contract as owner
import ue_stage2_particle_state_contract as state
import ue_stage2_spawn_rate_contract as spawn
import ue_stage2_curl_member_contract as curl
import ue_stage2_curve_contract as curve
import ue_stage2_vector_field_contract as field
import ue_stage2_renderer_policy_contract as renderer
import ue_stage2_particle_material_kernel_contract as material


def color_lut_reference(values, minimum, inverse, n, time, gpu=False):
    """ColorCurve.cpp uses the same LUT indices/fraction, four interleaved lanes.
    Controlled inputs only; no source binary float-bit or GPU execution claim.
    """
    if len(values)!=4*(n+1):raise ValueError('COLOR_LUT_REFERENCE_LAYOUT_INVALID')
    return tuple(curve.lut_reference(values[c::4],1,minimum,inverse,n,time,gpu)[0]
                 for c in range(4))


def build(data, repo):
    repo=Path(repo);items=data['stage2_active_dependency_worklist']['items']
    packets=[];sources={};authorities={}

    def emit(family, method, args, kwargs, item_keys):
        if not item_keys:
            raise ValueError('REFERENCE_SOURCE_BINDING_MISSING:'+method.__name__)
        proofs=[]
        for key in item_keys:
            p=items[key]['control']['version_proofs'][owner.VERSION]
            if p['ue_rule']!='PROVEN' or p['check']!='SOURCE_CONTRACT_PASS':
                raise ValueError('REFERENCE_SOURCE_RULE_NOT_PROVEN:'+key)
            authorities[p['id']]=dict(item_key=key,id=p['id'],generation=p['generation'],
                rule_sha256=hashlib.sha256(json.dumps(p['rule'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                authority_refs=p['evidence_refs'])
            proofs.append(p['id'])
        module=method.__module__;path='tools/ue_asset_tool/scripts/'+module+'.py'
        raw=(repo/path).read_bytes();sources[path]=hashlib.sha256(raw).hexdigest()
        packets.append(dict(family=family,reference=module+'.'+method.__name__,
            source_proofs=proofs,inputs=dict(args=args,kwargs=kwargs),expected=method(*args,**kwargs),
            numeric_scope='FINITE_HOST_EQUATION; FLOAT32_BACKEND_TOLERANCE_AND_EXECUTION_NOT_CERTIFIED'))

    def keys(writer, *, suffix=None):
        return [k for k,r in items.items()
                if r['control']['version_proofs'].get(owner.VERSION,{}).get('writer')==writer
                and (suffix is None or k.endswith(suffix))]

    # Saved source rules, controlled caller values; no asset-name tuning.
    for args in [(5,1,1,.1,.75,0),(2,1,1,.125,.75,0),
                 (5,1,1,1,.25,0),(20,1,1,1,1.25,-.01),(5,.5,2,1,0,0)]:
        emit('LIFECYCLE_SCHEDULER',spawn.reference,args,{},[spawn.ITEM])
    emit('LIFECYCLE_SCHEDULER',spawn.reference,(5,1,1,1,.25,0),
         dict(use_probability=True,probability=.5,random_value=.6),[spawn.ITEM])
    for version in (state.CURRENT,state.OLDER):
        for args,kw in [((version,.1,2,.1,1),{}),((version,.99995,0,0,1),{}),
                        ((version,3.25,0,0,1),dict(kill=False,loop=True)),
                        ((version,1.1,0,0,1),dict(kill=False,loop=True,let_die=True,emitter_state=1)),
                        ((version,0,.1,.1,1),dict(alive=False))]:
            emit('LIFECYCLE_SCHEDULER',state.state_reference,args,kw,[version])
    programs=data['stage2_warrior_owner_semantic_program_v1']['programs']
    owner_keys=[k for k,r in items.items() if r['kind']=='SYSTEM_OWNER_ACTIVATION'
                and r['control']['version_proofs'].get(owner.VERSION,{}).get('writer')=='ue_stage2_bound_blueprint_activation_v1'
                and any(programs[p]['timelines'] for p in r['control']['version_proofs'][owner.VERSION]['rule']['defaults_overrides']['source_programs'])]
    if not owner_keys:raise ValueError('REFERENCE_BOUND_BLUEPRINT_RULE_MISSING')
    for args in [(.2,1,.8,1,False,True),(1,1,.01,1,False,True),
                 (.1,1,.2,1,True,True),(.5,1,.1,1,False,False)]:
        emit('OWNER_WORLD',owner.timeline_step_reference,args,{},owner_keys)
    for operation in ('Play','PlayFromStart','Reverse','ReverseFromEnd','Stop'):
        emit('OWNER_WORLD',owner.timeline_control_reference,(operation,.4,1,True,False),{},owner_keys)
    curl_keys=[k for k,r in items.items() if r['control']['version_proofs'].get(owner.VERSION,{}).get('writer')=='ue_stage2_curl_parent_v1']
    # Keep unavailable proof discovery explicit; don't attach fixtures to an
    # adjacent source module merely because the reference helper is usable.
    if curl_keys:
        for args in [((1.,2.,3.),(4.,5.,6.),2.,(.1,.2,.3),.5,True,True),
                     ((1.,2.,3.),(4.,5.,6.),2.,(.1,.2,.3),.5,False,False)]:
            emit('PARTICLE_PROGRAM',curl.coordinate_reference,args,{},curl_keys)
    # Native receivers are data interfaces, not event handlers. In particular,
    # a curve must sample the extracted LUT, not a replacement generic curve.
    curve_keys=keys('ue_stage2_curve_lut_source_contract_v1',suffix='::SampleCurve')
    vector_keys=keys('ue_stage2_curve_lut_source_contract_v1',suffix='::SampleVectorCurve')
    for gpu in (False,True):
        for t in (-1.,0.,.25,.5,1.,2.):
            emit('NATIVE_DATA',curve.lut_reference,([0.,4.,2.],1,0.,1.,2,t),{'gpu':gpu},curve_keys)
        emit('NATIVE_DATA',curve.lut_reference,([0.,1.,2.,4.,3.,2.],3,0.,1.,1,.25),{'gpu':gpu},vector_keys)
        emit('NATIVE_DATA',color_lut_reference,([0.,1.,2.,1.,4.,3.,2.,0.],0.,1.,1,.25),
             {'gpu':gpu},keys('ue_stage2_curve_lut_source_contract_v1',suffix='::SampleColorCurve'))
    field_keys=keys('ue_stage2_vector_field_contract_v1',suffix='::SampleField')
    for point in ((0.,0.,0.),(.5,.5,.5),(1.,1.,1.),(-.25,1.25,.5)):
        for tile in ((False,False,False),(True,True,True)):
            emit('NATIVE_DATA',field.sample_stencil,(point,(0.,0.,0.),(1.,1.,1.),(4,4,4),tile),{},field_keys)
    for sprite,renderer_class in ((True,'NiagaraSpriteRendererProperties'),(False,'NiagaraMeshRendererProperties')):
        atlas_keys=[k for k in keys('stage2_renderer_presentation_bundle_v1')
                    if renderer_class in k and k.endswith('::SubImageSize')]
        for index in (0.,3.5,4.25):
            for blend in (False,True):
                emit('RENDERER_RESOURCES',renderer.atlas_reference,(index,4,4,(.2,.8),blend,sprite),{},atlas_keys)
    slash_keys=keys('ue_stage2_slash_material_source_v1')
    for compiled,valid in ((1,1),(0,1),(1,0)):
        emit('MATERIAL_PROGRAM',material.dynamic_parameter,
             ('NIAGARA',0,compiled,valid,{0:(.4,.2,.8,1.)},(1.,1.,1.,1.)),{},slash_keys)
    for a,b in ((.2,.3),(.3,.3),(.4,.3)):
        emit('MATERIAL_PROGRAM',material.material_if,(a,b,0.,0.,1.,0.),{},slash_keys)
    result=dict(schema='solum.ue-source-reference-vectors/v1',source_version=owner.VERSION,
        fixture_kind='CONTROLLED_SOURCE_INPUTS_NOT_OBSERVED_GAMEPLAY_TRACE',vectors=packets,
        helper_sha256=sources,source_proof_records=authorities,covered_families=sorted({v['family'] for v in packets}),
        unrepresented_families=[],
        coverage_scope='BOUNDARY_FIXTURES_NOT_EVERY_SELECTED_OPERATION',
        runtime_test='NOT_RUN',visual='NOT_TESTED',complete_transfer_vectors=False)
    # Tuple-valued native vector fixtures are serialized as typed JSON arrays;
    # keep the in-memory packet identical to the persisted contract.
    return json.loads(json.dumps(result,allow_nan=False))
