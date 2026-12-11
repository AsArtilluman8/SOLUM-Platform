#!/usr/bin/env python3
"""First editable face + textured look on the already checked T-pose body."""
import argparse
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

from anvil_character_look import eyes, fibers, skin
from check_anvil_architecture import call, need, pack, save
from check_anvil_neutral_body import OUT as ANATOMY, hair_overlay, load_geometry, named, read
from check_anvil_portrait_face import front_field
from review_anvil_character import digest, glb_chunks, material_audit
from review_anvil_quality import topology


OUT=ANATOMY.with_name('portrait_brunette_body_look_16')
STAGE=ANATOMY.with_name('portrait_brunette_body_look_16_inputs')


def prepare():
    raw=(ANATOMY/'hero.anvil.character.json').read_bytes()
    assert digest(raw)==json.loads((ANATOMY/'receipt.json').read_text())['source_sha256']
    body=json.loads(raw)
    args=dict(character=body,expected_revision=body['revision'],torso_width=body['torsoWidth'],
              height_scale=body['heightScale'],dry_run=False)
    bad=call('anvil.character.shape',finish=dict(face=0.,contour=1.2),**args)
    assert not bad['ok'] and bad['errors']==['ANVIL_CHARACTER_FINISH_RANGE'],bad
    figure=dict(body['figure'],bust=.96,glute=.94)
    anatomy=dict(arms_out=1.,head_scale=body['headScale'],head_depth=1.12,figure=figure)
    done=need(call('anvil.character.shape',anatomy=anatomy,finish=dict(face=.98,contour=.93),**args))['character']
    assert done['version']==3 and done['figure']==figure and done['armsOut']==1.
    STAGE.mkdir(exist_ok=False);save(STAGE/'hero.anvil.character.json',done)
    print('ANVIL_CONNECTED_FACE_RECIPE_PASS',flush=True)


def inspect():
    raw=(STAGE/'hero.anvil.character.json').read_bytes()
    native=load_geometry(json.loads(raw))
    if (STAGE/'native.json').exists():raise ValueError('ANVIL_LOOK_INSPECTION_EXISTS')
    save(STAGE/'native.json',dict(source_sha256=digest(raw),geometry=native))
    print('ANVIL_CONNECTED_FACE_SCULPT_PASS',flush=True)


def validation(g):
    source=read('final'); a,b=(named(q,'body') for q in (source,g))
    assert a['triangles']==b['triangles'] and a['sourceVertices']==b['sourceVertices']
    assert topology(b)[0]['status']=='PASS'
    x,y=(np.asarray(q['points']) for q in (a,b)); move=np.linalg.norm(y-x,axis=1)
    head=x[:,1]>1.386; torso=(x[:,1]>.71)&(~head)
    assert abs(float(y[:,1].max())-1.67)<1.e-8 and not np.any(move[x[:,1]<.71])
    assert (move[head]>.0003).sum()>100 and .001<move[torso].max()<.032
    pelvis=g['anatomyMarkers']['pelvis'][1]
    xs=np.abs(x[:,0]);dy=x[:,1]-pelvis
    crest=(abs(dy-.036)<.025)&(xs>.156)
    waist=(abs(dy-.15)<.032)&(xs>.09)
    shoulder=g['anatomyMarkers']['l-shoulder'][1]
    chest=(xs>.035)&(xs<.113)&(abs(x[:,1]-(shoulder-.14))<.054)&(x[:,2]>.09)
    glute=(xs>.035)&(xs<.125)&(abs(dy+.020)<.058)&(x[:,2]<0.)
    pelvis_peak0=float(np.max(xs[crest]));pelvis_peak1=float(np.max(np.abs(y[crest,0])))
    delta_bust=float((y[chest,2]-x[chest,2]).max());delta_glute=float((x[glute,2]-y[glute,2]).max())
    assert .007<pelvis_peak0-pelvis_peak1<.030 and (move[waist]<.011).all()
    assert delta_bust>.006 and delta_glute>.008,(delta_bust,delta_glute)
    edges=np.unique(np.sort(np.asarray(b['triangles'])[:,[0,1]],axis=1),axis=0)
    edge_eye_a=np.linalg.norm(x[edges[:,0]]-x[edges[:,1]],axis=1)
    edge_eye_b=np.linalg.norm(y[edges[:,0]]-y[edges[:,1]],axis=1)
    assert np.min(edge_eye_b)>1.e-6
    metrics=dict(input='ANATOMY14_T_POSE',topology='SAME_13380_VERTEX_IDS_CLOSED_BODY',
                 actual_height_m=float(y[:,1].max()),max_face_edit_mm=float(move[head].max()*1000),
                 max_contour_edit_mm=float(move[torso].max()*1000),
                 pelvis_peak_half_width_before_after_mm=[1000*pelvis_peak0,1000*pelvis_peak1],
                 extra_chest_front_mm=1000*delta_bust,extra_glute_rear_mm=1000*delta_glute,
                 visibly_changed_head_vertices=int(np.sum(move[head]>.0003)),
                 near_identity_edge_ratio_p01_p99=np.quantile(edge_eye_b/edge_eye_a,[.01,.99]).tolist())
    return metrics


def fit_review_hair(item,head,markers,*,soft_fit=False):
    skin_depth=front_field(head); brow=markers['l-eye'][1]+.033; top=max(p[1] for p in head['points'])
    applied={}
    for mesh in item:
        ident=mesh['id']; a=np.asarray(mesh['points'],dtype=float); p=a.copy()
        if ident=='hair.fringe':
            shift=float(np.clip(brow-np.quantile(p[:,1],.045),-.054,.025))
            p[:,1]+=shift
            sag=skin_depth(p[:,:2]); coat=.003+(p[:,2]-p[:,2].min())/np.ptp(p[:,2])*.011
            samples=0
            if soft_fit:
                # A single scalp offset avoids the creased cap produced by
                # fitting front and back vertices independently.
                valid=[z+coat[i]-p[i,2] for i,z in enumerate(sag) if z is not None]
                p[:,2]+=float(np.clip(np.quantile(valid,.51),-.033,.038))
                samples=len(valid)
            else:
                for i,z in enumerate(sag):
                    if z is not None:
                        p[i,2]+=.93*np.clip(z+coat[i]-p[i,2],-.042,.045);samples+=1
            applied[ident]=dict(scalp_samples=samples,y_shift_m=shift)
        elif ident=='hair.cap':
            above=np.maximum(0.,p[:,1]-top)
            p[:,1]-=.53*above
            p[:,2]+=.008
        elif '.bun.' in ident:
            mean=(p.min(0)+p.max(0))*.5; side=math.copysign(1.,mean[0])
            p=(p-mean)*[.88,.80,.88]+mean+[-side*.009,-.016,.003]
        elif '.lock.' in ident:
            p[:,2]+=.008
        assert np.max(np.linalg.norm(p-a,axis=1))<.094
        mesh['points']=p.tolist()
    return applied


def preview(*,fix=False):
    out=OUT.with_name('portrait_brunette_body_look_17') if fix else OUT
    raw=(STAGE/'hero.anvil.character.json').read_bytes(); packet=json.loads((STAGE/'native.json').read_bytes())
    assert packet['source_sha256']==digest(raw)
    g=packet['geometry']; stats=validation(g); body=named(g,'body'); eyeballs=named(g,'eyes')
    points=np.asarray(body['points']); mark=g['anatomyMarkers']; neck=mark['neck'][1]; actual_height=stats['actual_height_m']
    target=[0.,float((actual_height+neck)*.5)+.015,.030]
    scalp=points[points[:,1]>neck+.060]
    hair,_,placement=hair_overlay(scalp,target)
    placement['fit_review']=fit_review_hair(hair,body,mark,soft_fit=fix)
    uv={}; materials={}
    uv['body'],s,skin_anchors=skin(body,mark); materials['body']=('Anvil skin + color-only cheek design',s)
    uv['eyes'],e=eyes(eyeballs);materials['eyes']=('Anvil eye sclera/iris',e)
    formula=dict(schema='solum.anvil.material',version=1,pattern='fibers',cells=16,seed=831,size=128,
                 roughness=.62 if fix else .43,relief=.16 if fix else .40,
                 dark=[.017,.022,.040],light=[.12,.137,.189],metallic=0.)
    h=need(call('anvil.material.bake',recipe=formula,dry_run=False))['maps']
    for mesh in hair:
        uv[mesh['id']]=fibers(mesh);materials[mesh['id']]=('Anvil cooked hair fibers',h)
    bare=dict(g,objects=[body,eyeballs]); hair_scene=dict(g,objects=[body,eyeballs,*hair])
    views=[
        ('look_body_front',hair_scene,0.,[0.,actual_height*.51,0.],3.15),
        ('look_body_back',hair_scene,math.pi,[0.,actual_height*.51,0.],3.15),
        ('look_bare_front',bare,0.,target,.77),
        ('look_head_front',hair_scene,0.,target,.77),
        ('look_head_three_quarter',hair_scene,.74,target,.77),
    ]
    if fix:views=[v for v in views if v[0] in ('look_body_front','look_head_front','look_head_three_quarter')]
    blobs={}; derived={}; materials_info=None
    for name,obj,yaw,pivot,distance in views:
        data,n=pack(obj,yaw,pivot,distance,smooth=True,elevation=.025,
                    preview_maps=materials,authored_corner_uv=uv)
        j,buf=glb_chunks(data); report=material_audit(j,buf,{})
        assert not report['collapsed_uv'], report['collapsed_uv']
        if name=='look_head_front':materials_info=report
        blobs[name]=data; derived[name]=dict(sha256=digest(data),triangles=n,renderables=len(obj['objects']),
                                            camera=dict(yaw=yaw,target=pivot,distance=distance,elevation=.025))
    out.mkdir(exist_ok=False)
    save(out/'hero.anvil.character.json',json.loads(raw)); save(out/'hair_material.anvil.json',formula)
    assert digest((out/'hero.anvil.character.json').read_bytes())==digest(raw)
    save(out/'material_review.json',materials_info)
    for key,value in blobs.items():(out/(key+'.glb')).write_bytes(value)
    save(out/'receipt.json',dict(owner='ANVIL_CONNECTED_BODY_LOOK',solids=8,source_sha256=digest(raw),derived=derived,
         metrics=stats,hair_placement=placement,skin_anchors=skin_anchors,
         scope='TEXTURED_STATIC_TPOSE_NOT_FINAL_LOOK_OR_CUP_POSE'))
    print(json.dumps(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('step',choices=('prepare','inspect','preview','head-fix')); a=p.parse_args()
    if a.step=='prepare':prepare()
    elif a.step=='inspect':inspect()
    else:preview(fix=a.step=='head-fix')
