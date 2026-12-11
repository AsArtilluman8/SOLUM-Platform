#!/usr/bin/env python3
"""Bounded two-view gray review; camera fit never consumes hand/prop holdouts."""
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

from check_anvil_architecture import ROOT,call,need,pack,save
from check_anvil_brunette import xyz
from review_anvil_character import digest,glb_chunks
from review_anvil_layers import EYE,TARGET


WORK=ROOT/'_work/anvil_3d_20261121'
SOURCE=WORK/'portrait_brunette_finish_08'
OUT=WORK/'portrait_brunette_blockout_09'
REFERENCE='/storage/emulated/0/Pictures/100PINT/Pins/d93cdb94051e79b8d944fceb27d2bfe9.jpg'
FOV=40.; FRAME=736.; FOCAL=FRAME/(2*math.tan(math.radians(FOV)/2))
# Manual point-center proxies. Occluded joints and depths are not inferred.
FIT=(('eye_l','eye.l.sclera','center',(315,288)),('eye_r','eye.r.sclera','center',(449,281)),
     ('chin','head.surface','y_min',(393,454)),('nose','nose.tip','center',(376,349)),
     ('bridge_strip','face.nose_tape','center',(377,322)))
CHECK=(('mouth','mouth.inner_seam','center',(377,398)),('nail_index','hand.grip.nail.index','center',(263,395)),
       ('nail_ring','hand.grip.nail.ring','center',(236,436)),('shoulder','body.shoulder.r','x_max',(661,586)),
       ('cup_lid','drink.lid','center',(307,449)),('bun_l','hair.bun.l','center',(272,123)),
       ('bun_r','hair.bun.r','center',(538,112)))


def select(points,selector):
    p=np.asarray(points,dtype=float)
    if selector=='center':return (p.min(0)+p.max(0))/2
    axis={'x':0,'y':1}[selector[0]]
    extreme=p[:,axis].min() if selector.endswith('min') else p[:,axis].max()
    return p[np.abs(p[:,axis]-extreme)<=1.e-7].mean(0)


def basis(yaw,elevation):
    s,c=math.sin(yaw),math.cos(yaw); se,ce=math.sin(elevation),math.cos(elevation)
    return np.array(((c,0.,-s),(-s*se,ce,-c*se),(s*ce,se,c*ce)))


def project(world,cam):
    q=(world-np.asarray(cam['target']))@basis(cam['yaw'],cam['elevation']).T
    d=cam['distance']-q[:,2]
    if np.any(d<=.025):raise ValueError('ANVIL_BLOCKOUT_CAMERA_DEPTH')
    return FRAME/2+FOCAL*q[:,:2]*np.array([1.,-1.])/d[:,None]


def solve(world,xy,anchor):
    """Only head fit inputs. Focal and target depth are not independently solved."""
    best=None
    for yaw in range(-16,17,2):
        for elev in range(-10,13,2):
            frame=basis(math.radians(yaw),math.radians(elev));q=(world-anchor)@frame.T
            for distance in np.linspace(1.54,2.30,20):
                depth=distance-q[:,2]
                coeff=FOCAL/depth[:,None]*np.array([1.,-1.]); want=xy-FRAME/2
                drift=(coeff*(coeff*q[:,:2]-want)).sum(0)/(coeff**2).sum(0)
                if np.any(np.abs(drift)>.19):continue
                delta=coeff*(q[:,:2]-drift)-want
                loss=float(np.mean(np.sum(delta**2,axis=1)))
                prior=(yaw/18.)**2+(elev/16.)**2
                row=(loss+6.*prior,dict(yaw=math.radians(yaw),elevation=math.radians(elev),
                    distance=float(distance),target=(anchor+drift@frame[:2]).tolist()))
                if best is None or row[0]<best[0]:best=row
    if best is None:raise ValueError('ANVIL_BLOCKOUT_NO_BOUNDED_CAMERA')
    return best[1]


def verify_pack_camera(glb,world,cam):
    # Check the actual packaged root transform against the pinned device view,
    # not two invocations of the camera fit. Center uses the square 720 crop.
    g,_=glb_chunks(glb);matrix=np.asarray(g['nodes'][0]['matrix']).reshape(4,4,order='F')
    world=(world@matrix[:3,:3].T+matrix[:3,3])-EYE
    forward=TARGET-EYE;forward/=np.linalg.norm(forward)
    right=np.cross(forward,(0.,1.,0.)); right/=np.linalg.norm(right)
    up=np.cross(right,forward)
    xy=FRAME/2+FOCAL*np.column_stack([world@right,-world@up])/(world@forward)[:,None]
    return xy


def main():
    raw=(SOURCE/'brunette.anvil.scene.json').read_bytes();doc=json.loads(raw)
    r=json.loads((SOURCE/'receipt.json').read_text());assert digest(raw)==r['source_sha256']
    recipe=json.loads((WORK/'portrait_brunette_04/brunette.recipe.json').read_text())
    prior=json.loads((WORK/'portrait_brunette_face_06/receipt.json').read_text())
    names=dict(recipe['parts'],**prior['face_parts']);by_id={v:k for k,v in names.items()}
    geom=need(call('anvil.inspect',document=doc,dry_run=False))['geometry']
    mesh={o['id']:o for o in geom['objects']}
    rows=FIT+CHECK;world=np.array([select(mesh[names[n]]['points'],s) for _,n,s,_ in rows]);xy=np.array([p for *_,p in rows])
    base=dict(yaw=.035,elevation=.035,distance=1.90,target=list(xyz(384,358,.04)))
    cam=solve(world[:len(FIT)],xy[:len(FIT)],np.asarray(base['target']))
    variants={'brunette_front':cam,'brunette_three_quarter':dict(cam,yaw=cam['yaw']-.57)}
    tint={}
    for ident in mesh:
        name=by_id.get(ident,''); tone=.49
        if name.startswith('hair.'):tone=.26
        elif name.startswith(('garment.','jewelry.')):tone=.37
        elif name.startswith('drink.'):tone=.55 if name!='drink.straw' else .31
        elif name.startswith(('face.','nose.','eye.','mouth.')):tone=.43
        tint[ident]=(tone,tone,tone,0.,.8)
    derived={}; blobs={}; tests={}; fit_n=len(FIT)
    for key,v in [('baseline',base),('fit',cam)]:
        residual=project(world,v)-xy;d=np.linalg.norm(residual,axis=1)
        tests[key]=dict(fit_rms_px=float(np.sqrt(np.mean(d[:fit_n]**2))),
            holdout_rms_px=float(np.sqrt(np.mean(d[fit_n:]**2))),
            points={label:dict(reference=px,delta_px=vec.tolist(),error_px=float(err),role='FIT_HEAD' if k<fit_n else 'HOLDOUT')
              for k,((label,_,_,px),vec,err) in enumerate(zip(rows,residual,d,strict=True))})
    assert tests['fit']['fit_rms_px']<tests['baseline']['fit_rms_px']
    for name,v in variants.items():
        glb,n=pack(geom,v['yaw'],v['target'],v['distance'],tint,smooth=True,elevation=v['elevation'])
        error=float(np.max(np.abs(verify_pack_camera(glb,world,v)-project(world,v))))
        assert error<.001,(name,error)
        blobs[name]=glb
        derived[name]=dict(sha256=digest(glb),triangles=n,renderables=len(mesh),camera=v,projection_crosscheck_max_px=error)
    OUT.mkdir(exist_ok=False)
    for name,blob in blobs.items():(OUT/(name+'.glb')).write_bytes(blob)
    save(OUT/'blockout_review.json',dict(owner='ANVIL_PORTRAIT_BLOCKOUT',revision=doc['revision'],model_sha256=digest(raw),
         reference=REFERENCE,projection_extent=[736,736],actual_device_center_crop=[720,720],
         result=tests,camera_notes=['Stated fixed 40 degree fov, image-plane registration not used',
         'Eye and nose centers and hidden chin are manually annotated proxies',
         '3/4 is support view of current geometry, not a second reference',
         'No part, pose or material in source document changed']))
    save(OUT/'receipt.json',dict(owner='ANVIL_PORTRAIT_BLOCKOUT',status='REVIEW_GLBS_NOT_ART_ACCEPTANCE',
         source_sha256=digest(raw),solids=len(mesh),linked_placements=1,derived=derived))
    print(json.dumps({k:{m:round(d,3) for m,d in v.items() if m!='points'} for k,v in tests.items()}))


if __name__=='__main__': main()
