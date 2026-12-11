#!/usr/bin/env python3
"""Author and check a continuous native neutral body before posing/clothing."""
from copy import deepcopy
import argparse
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

from check_anvil_architecture import call, need, pack, save
from check_anvil_portrait_aperture import cooked
from check_anvil_portrait_blockout import WORK
from check_anvil_quality import portrait_bindings
from review_anvil_character import digest, glb_chunks, material_audit
from review_anvil_quality import topology


OUT=WORK/'portrait_brunette_anatomy_14'
STAGING=WORK/'portrait_brunette_anatomy_14_inputs'
MODEL='model:22a00000-25a0-4a00-a110-000000000014'
LOOK=(.62,.405,.331,0.,.63)
FIGURE=dict(bust=.62,glute=.52,arm_slender=.36,finger_slender=.46)


def tpose(base,arms,head,depth,*,figure=None,height_scale=1.):
    anatomy=dict(arms_out=arms,head_scale=head,head_depth=depth)
    if figure is not None:anatomy['figure']=figure
    return need(call('anvil.character.shape',character=base,expected_revision=base['revision'],
                     torso_width=.16,height_scale=height_scale,anatomy=anatomy,
                     dry_run=False))['character']


def load_geometry(model):
    profile=need(call('anvil.character.inspect',character=model,dry_run=False))['geometry']
    assert (profile['documentId'],profile['revision'])==(model['modelId'],model['revision'])
    assert len(profile['anatomyMarkers'])>=52
    return profile


def named(g,name):
    return next(x for x in g['objects'] if x['id']==name)


def links(markers,side):
    labels=[('shoulder','elbow'),('elbow','hand'),('upper-leg','knee'),('knee','ankle')]
    labels += [(f'finger-{n}-{i}',f'finger-{n}-{i+1}') for n in range(1,6) for i in range(1,4)]
    return {a+'/'+b:math.dist(markers[side+'-'+a],markers[side+'-'+b]) for a,b in labels}


def check_body(a,b,markers,after):
    assert a['triangles']==b['triangles'] and a['sourceVertices']==b['sourceVertices']
    assert len(set(b['sourceVertices']))==len(b['points'])
    p0,p1=(np.asarray(v['points']) for v in (a,b))
    tr=np.asarray(b['triangles'])[:,:3]
    es=np.unique(np.sort(np.concatenate([tr[:,[0,1]],tr[:,[1,2]],tr[:,[0,2]]]),axis=1),axis=0)
    e0=np.linalg.norm(p0[es[:,1]]-p0[es[:,0]],axis=1); e1=np.linalg.norm(p1[es[:,1]]-p1[es[:,0]],axis=1)
    assert (e0>1.e-8).all() and (e1>1.e-8).all()
    ratio=e1/e0
    original=topology(a)[0]; result=topology(b)[0]
    assert all(original[k]==result[k] for k in
               ('open_edges','nonmanifold_edges','bad_winding_edges','duplicates','degenerate')), (original,result)
    graph=np.arange(len(p1))
    def root(n):
        while graph[n]!=n:
            graph[n]=graph[graph[n]];n=graph[n]
        return n
    for i,j in es:
        ri,rj=root(i),root(j);graph[ri]=rj
    component_count=len({root(i) for i in range(len(p1))})
    assert component_count==1,component_count
    before={s:links(markers,s) for s in 'lr'}; new={s:links(after,s) for s in 'lr'}
    drift=max(abs(v-before[s][k]) for s,rows in new.items() for k,v in rows.items())
    symmetry=max(abs(v-new['r'][k]) for k,v in new['l'].items())
    assert drift<2.e-5 and symmetry<1.e-4,(drift,symmetry)
    horizontal={}
    for s in 'lr':
        shoulder,elbow,wrist=(np.asarray(after[s+'-'+part]) for part in ('shoulder','elbow','hand'))
        tol=np.max(np.abs(np.concatenate(((elbow-shoulder)[1:],(wrist-shoulder)[1:]))))
        assert tol<2.e-5
        horizontal[s]=tol
    lower=p0[:,1]<.85; untouched=float(np.abs(p0[lower]-p1[lower]).max())
    assert untouched<1.e-9
    # Same anatomical vertex slice, not a head bbox inflated by added hair.
    skull=p0[:,1]>.5*(markers['head'][1]+markers['neck'][1])+.035
    skull_depth0=float(np.ptp(p0[skull,2])); skull_depth1=float(np.ptp(p1[skull,2]))
    assert skull_depth1>1.10*skull_depth0
    return dict(native_vertices=len(p1),components=component_count,native_topology=result,lower_drift_m=untouched,
                joint_lengths_m=new,maximum_pose_length_drift_m=drift,maximum_left_right_delta_m=symmetry,
                t_plane_height_and_depth_residual_m=horizontal,skull_depth_m=[skull_depth0,skull_depth1],
                edge_scale_p01_p50_p99=np.quantile(ratio,[.01,.5,.99]).tolist(),
                edge_scale_range=[float(ratio.min()),float(ratio.max())],
                note='One continuous static body; no skin weights, animation, IK, or likeness claim.')


def check_figure(neutral,body):
    a,b=(np.asarray(g['points']) for g in (named(neutral,'body'),named(body,'body')))
    shoulder=np.array(neutral['anatomyMarkers']['l-shoulder'])
    hip=np.array(neutral['anatomyMarkers']['pelvis'])
    wrist=np.array(neutral['anatomyMarkers']['l-hand'])
    x,y,z=a.T
    chest=(np.abs(x)>.035)&(np.abs(x)<.11)&(abs(y-(shoulder[1]-.14))<.052)&(z>.09)
    glute=(np.abs(x)>.035)&(np.abs(x)<.125)&(abs(y-(hip[1]-.020))<.063)&(z<0.)
    hands=(abs(x)>wrist[0]+.025)&(y<shoulder[1]-.20)
    arms=(abs(x)>shoulder[0]+.045)&(abs(x)<wrist[0]-.029)&(y>hip[1]+.11)
    delta=b-a
    stat=dict(chest_front_max_m=float(delta[chest,2].max()),glute_rear_max_m=float(-delta[glute,2].min()),
              altered_arm_vertices=int((np.linalg.norm(delta[arms],axis=1)>1.e-4).sum()),
              altered_hand_vertices=int((np.linalg.norm(delta[hands],axis=1)>1.e-4).sum()))
    assert .005<stat['chest_front_max_m']<.020 and .005<stat['glute_rear_max_m']<.021,stat
    assert stat['altered_arm_vertices']>50 and stat['altered_hand_vertices']>60,stat
    return stat


def hair_overlay(head_world, target):
    source=WORK/'portrait_brunette_ink_13'; raw=(source/'brunette.anvil.scene.json').read_bytes()
    assert digest(raw)==json.loads((source/'receipt.json').read_text())['source_sha256']
    _,src=cooked(json.loads(raw)); ids=portrait_bindings()['display']
    skull=np.array(src[ids['head.surface']]['points']); center=np.array([(skull[:,0].min()+skull[:,0].max())*.5,
                                    float(skull[:,1].max()),(skull[:,2].min()+skull[:,2].max())*.5])
    head_center=np.array([(head_world[:,0].min()+head_world[:,0].max())*.5,
                         head_world[:,1].max()-.006,(head_world[:,2].min()+head_world[:,2].max())*.5])
    s=float(np.ptp(head_world[:,0])/np.ptp(skull[:,0]))*1.095
    assert .25<s<.65
    # Test overlay only. Stable geometry from the separately editable native
    # hair source is uniformly placed on a skull frame, never baked into skin.
    hair=[]; textures={}
    for name,ident in ids.items():
        if name.startswith('hair.') and not name.startswith('hair.guide.'):
            obj=deepcopy(src[ident]); p=(np.asarray(obj['points'])-center)*s+head_center
            obj['points']=p.tolist();obj['id']=name; hair.append(obj)
            textures[name]=(.022,.037,.069,0.,.41)
    assert len(hair)==6
    return hair,textures,dict(source_sha256=digest(raw),source_anchor_m=center.tolist(),
                             scalp_anchor_m=head_center.tolist(),uniform_scale=s,review_target_m=target,
                             scope='DERIVED_HAIR_VOLUME_CHECK_NOT_EDITABLE_BASE_OR_FINAL_HAIR_FIT')


def author():
    source=need(call('anvil.character.create',model_id=MODEL,dry_run=False))['character']
    assert source['version']==1 and 'armsOut' not in source
    neutral=tpose(source,0.,1.,1.); rest=tpose(neutral,0.,1.,1.,figure=FIGURE)
    posed=tpose(rest,1.,1.10,1.08)
    assert posed['version']==2 and posed['revision']==rest['revision']+1
    bad=call('anvil.character.shape',character=posed,expected_revision=posed['revision'],
             torso_width=.16,height_scale=1.,anatomy=dict(arms_out=1.1,head_scale=1.,head_depth=1.),dry_run=False)
    assert not bad['ok'] and bad['errors']==['ANVIL_CHARACTER_ARMS_OUT']
    stale=call('anvil.character.shape',character=posed,expected_revision=rest['revision'],
               torso_width=.17,height_scale=1.,dry_run=False)
    assert not stale['ok'] and stale['errors']==['SCENE_REVISION_STALE'],stale
    STAGING.mkdir(exist_ok=False)
    for key,value in [('neutral',neutral),('rest',rest),('unscaled',posed)]:
        save(STAGING/(key+'.anvil.character.json'),value)
    print('ANVIL_ANATOMY_AUTHOR_PASS',flush=True)


def inspect(key):
    data=(STAGING/(key+'.anvil.character.json')).read_bytes()
    path=STAGING/(key+'.native.json')
    if path.exists():raise ValueError('ANVIL_ANATOMY_INSPECTION_EXISTS')
    g=load_geometry(json.loads(data))
    save(path,dict(source_sha256=digest(data),geometry=g))
    print('ANVIL_ANATOMY_INSPECT_PASS '+key,flush=True)


def read(key):
    data=(STAGING/(key+'.anvil.character.json')).read_bytes()
    packet=json.loads((STAGING/(key+'.native.json')).read_bytes())
    assert digest(data)==packet['source_sha256']
    return packet['geometry']


def measure():
    baseline,old=read('neutral'),read('rest')
    figure_metrics=check_figure(baseline,old)
    del baseline
    raw_t=read('unscaled')
    body0,unscaled=(named(g,'body') for g in (old,raw_t))
    metrics=check_body(body0,unscaled,old['anatomyMarkers'],raw_t['anatomyMarkers'])
    abs_height=float(np.max(np.asarray(unscaled['points'])[:,1]))
    fit=1.67/abs_height
    posed=json.loads((STAGING/'unscaled.anvil.character.json').read_bytes())
    final=tpose(posed,1.,1.10,1.08,height_scale=fit)
    assert final['figure']==FIGURE
    metrics.update(figure=figure_metrics,target_height_m=1.67,height_scale=fit)
    save(STAGING/'final.anvil.character.json',final);save(STAGING/'measurement.json',metrics)
    print('ANVIL_ANATOMY_MEASURE_PASS',flush=True)


def preview():
    if OUT.exists(): raise ValueError('ANVIL_ANATOMY_OUTPUT_EXISTS')
    new=read('final'); body=named(new,'body')
    final=json.loads((STAGING/'final.anvil.character.json').read_bytes())
    rest=json.loads((STAGING/'rest.anvil.character.json').read_bytes())
    metrics=json.loads((STAGING/'measurement.json').read_text())
    points=np.array(body['points']); height=float(points[:,1].max()); neck=new['anatomyMarkers']['neck'][1]
    skull=points[points[:,1]>neck+.06]; target=[0.,float((height+neck)*.5),.036]
    assert abs(height-1.67)<1.e-8 and len(skull)>200
    metrics['actual_height_m']=height
    hair,hair_tints,hair_recipe=hair_overlay(skull,target)
    bare=dict(new,objects=[body,named(new,'eyes')])
    views=[
        ('neutral_front',bare,0.,[0.,height*.5,0.],3.03,0.),
        ('neutral_side',bare,math.pi/2,[0.,height*.5,0.],2.87,0.),
        ('neutral_back',bare,math.pi,[0.,height*.5,0.],3.03,0.),
    ]
    overlay=dict(bare,objects=[*bare['objects'],*hair])
    for name,angle in (('front',0.),('three_quarter',.78)):
        views += [(f'neut_head_{name}',bare,angle,target,.72,.035),
                  (f'hair_head_{name}',overlay,angle,target,.72,.035)]
    tints=dict(body=LOOK,eyes=(.71,.675,.634,0.,.45),**hair_tints)
    OUT.mkdir(exist_ok=False)
    src=OUT/'hero.anvil.character.json';save(src,final);save(OUT/'rest.anvil.character.json',rest)
    save(OUT/'anatomy_markers.json',new['anatomyMarkers']);save(OUT/'hair_placement_review.json',hair_recipe)
    info=dict(owner='ANVIL_NEUTRAL_ANATOMY',source_sha256=digest(src.read_bytes()),rest_sha256=digest((OUT/'rest.anvil.character.json').read_bytes()),
              solids=2,derived={},metrics=metrics,hair=hair_recipe,
              accepted='FORM_STUDY_NOT_FINISHED_PORTRAIT',rig=False)
    for key,g,yaw,center,distance,elev in views:
        glb,n=pack(g,yaw,center,distance,tints,smooth=True,elevation=elev)
        gl,_=glb_chunks(glb)
        assert len(gl['nodes'][0]['children'])==len(g['objects'])
        (OUT/(key+'.glb')).write_bytes(glb)
        info['derived'][key]=dict(sha256=digest(glb),triangles=n,renderables=len(g['objects']),
                                   camera=dict(yaw=yaw,target=center,distance=distance,elevation=elev))
    save(OUT/'receipt.json',info)
    print(json.dumps(info['metrics']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=('author','neutral','rest','unscaled','measure','final','preview')
    parser.add_argument('stage',choices=modes)
    stage=parser.parse_args().stage
    if stage=='author':author()
    elif stage=='measure':measure()
    elif stage=='preview':preview()
    else:inspect(stage)


if __name__=='__main__': main()
