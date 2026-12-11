#!/usr/bin/env python3
"""Check one exact silhouette case and review a real Anvil/Pins draft by region."""
import base64
import json
import math
import sys

from check_anvil_architecture import ROOT,call,need,save
from check_anvil_brunette import MARKS,OUT,SOURCE,author,xyz

sys.path.insert(0,str(ROOT/'tools/mcp_server'))
from anvil_review import compare,fit_frame,projection


def analytic():
    camera=dict(yaw=0,elevation=0,distance=2,target=[0,0,0],fov_y=45,aspect=1)
    points=[[-.54,-.45,0],[.54,-.45,0],[.03,.57,0]]
    triangles=[[0,1,2,9]]
    mesh={'objects':[dict(points=points,triangles=triangles)],'revision':3}
    ref=[list(projection(camera)(p)) for p in points]
    review=lambda polys,camera=camera: compare(mesh,camera,
        dict(include=[ref],exclude=polys,regions=[dict(id='center',box=[.4,.4,.6,.6])]))
    exact=review([]);assert exact['metrics']['iou']==1 and exact['metrics']['extra_model_pixels']==0
    hole=review([[[.48,.47],[.54,.47],[.54,.53],[.48,.53]]]);assert 0<hole['metrics']['iou']<1
    assert hole['regions']['center']['extra_model_pixels']>0 and hole['metrics']['missing_model_pixels']==0
    shifted=review([],dict(camera,target=[.14,0,0]));assert shifted['metrics']['missing_model_pixels']>0
    assert shifted['metrics']['extra_model_pixels']>0
    try:
        review([],dict(camera,distance=.05,target=[0,0,-.13]))
    except ValueError as result:
        assert str(result)=='ANVIL_REVIEW_NEAR_PLANE_UNSUPPORTED'
    else:
        raise AssertionError('near-plane should reject')
    a,b=.92,.11
    transform=lambda p:(a*p[0]-b*p[1]+25,b*p[0]+a*p[1]-8)
    source={'left':(116,180),'right':(208,185),'chin':(161,241),'brow':(146,169)}
    pairs={k:(v,transform(v)) for k,v in source.items()}
    align,proof=fit_frame(pairs,['left','right','chin'],['brow'],(512,512),.005)
    assert proof['status']=='WITHIN_DECLARED_RESIDUAL' and proof['holdout_max_height']<1.e-9
    assert math.dist(align((.2,.3)),[v/512 for v in transform((102.4,153.6))])<1.e-9
    pairs['brow']=(source['brow'],(177,200))
    _,proof=fit_frame(pairs,['left','right','chin'],['brow'],(512,512),.005)
    assert proof['status']=='HIGH_RESIDUAL_DIAGNOSTIC_ONLY' and proof['fit_rms_height']<1.e-9


def main():
    analytic()
    path=OUT.with_name('portrait_brunette_04')
    doc=json.loads((path/'brunette.anvil.scene.json').read_text())
    parts=json.loads((path/'brunette.recipe.json').read_text())['parts']
    # Hand-traced visible outer contour of the 736x736 original. Inferences and
    # uncertain flyaways aren't included. This is not photo segmentation truth.
    outline=[(34,736),(55,672),(78,626),(109,594),(131,570),(141,539),(139,518),
        (148,481),(160,465),(178,450),(195,428),(210,402),(230,391),(242,388),
        (242,223),(213,213),(195,194),(186,169),(186,126),(195,91),(216,60),
        (247,36),(273,23),(307,23),(337,33),(357,62),(435,59),(452,57),(468,36),
        (506,13),(544,8),(578,17),(604,46),(619,79),(626,118),(620,153),(596,193),
        (570,209),(539,220),(550,248),(552,280),(544,302),(546,338),(545,381),
        (536,443),(534,478),(570,486),(610,496),(634,522),(647,554),(658,587),
        (660,619),(679,615),(694,623),(704,652),(722,706),(733,736)]
    normalized=lambda values:[x/736 for x in values]
    regions=[dict(id=n,box=normalized(box)) for n,box in [
        ('hair_outer',[140,0,665,243]),('face_outer_only',[233,235,550,472]),('cup_hand_outer',[105,375,390,625]),
        ('right_shoulder_outline',[515,462,690,657]),('dress_bottom_crop',[24,604,735,736])]]
    inputs=dict(document=doc,camera=dict(yaw=math.degrees(.035),elevation=math.degrees(.035),
        distance=1.90,fov_y=40,aspect=1,target=list(xyz(384,358,.04))),
        reference=dict(include=[list(map(normalized,outline))],exclude=[],regions=regions),dry_run=False)
    data=[('eye_l','eye.l.iris','center',MARKS['eye_l']),('eye_r','eye.r.iris','center',MARKS['eye_r']),
          ('chin','head.surface','image_bottom',MARKS['chin']),
          ('mouth','mouth.seam','center',MARKS['mouth']),('bun_l','hair.bun.l','center',MARKS['bun_l']),
          ('bun_r','hair.bun.r','center',MARKS['bun_r']),('side_lock_r','hair.lock.r','image_bottom',MARKS['side_lock_r']),
          ('cup_opening','drink.lid','center',MARKS['cup_opening']),
          ('index_nail','hand.grip.nail.index','center',(263,395)),
          ('ring_nail','hand.grip.nail.ring','center',(236,436))]
    raw=need(call('anvil.review.silhouette',**inputs))
    inputs['reference']['calibration']=dict(landmarks=[dict(id=k,entity=parts[n],selector=s,pixel=normalized(px))
         for k,n,s,px in data],fit_ids=['eye_l','eye_r','chin'],
         check_ids=[x[0] for x in data[3:]],max_error_height=.03)
    response=need(call('anvil.review.silhouette',**inputs))
    png=base64.b64decode(response.pop('overlay_png_base64'),validate=True)
    assert png.startswith(b'\x89PNG\r\n\x1a\n') and response['triangles']==28024
    output=path/'quality_phase1_calibrated'; output.mkdir(exist_ok=True)
    response['reference_file']=SOURCE.name
    response['annotation']='MANUAL_BOUNDARY_APPROXIMATION'
    response['uncalibrated_iou']=raw['metrics']['iou']
    response['camera_alignment']='2D_LANDMARK_ALIGNED_NOT_3D_SOLVED'
    finger_names=('index','middle','ring','little','thumb')
    curves=need(call('anvil.review.spine',document=doc,dry_run=False,
        targets=[dict(id=n,entity=parts['hand.grip.'+n]) for n in finger_names]))
    assert all(len(curves['measurements'][p]['joint_turn_degrees'])==3 for p in finger_names)
    nominal=author(detail=True,continuity=True).grip_pose.finger_length
    for n,length in zip(finger_names[:4],nominal,strict=True):
        row=curves['measurements'][n]
        row.update(authored_nominal_path_m=length,
                   relative_deviation_from_nominal=row['cooked_arclength_m']/length-1)
    assert curves['measurements']['index']['relative_deviation_from_nominal']>.20
    assert curves['measurements']['middle']['relative_deviation_from_nominal']>.30
    bad=call('anvil.review.spine',document=doc,dry_run=False,targets=[dict(id='not_a_finger',entity=parts['head.surface'])])
    assert bad['errors']==['ANVIL_REVIEW_NON_SPINE_OR_PATTERN'],bad
    save(output/'hand_curves.json',curves)
    response['discrepancy_ledger']=[
        dict(id='D-SIL',target='overall silhouette',source='manual tracing and actual C++ projection',state='MEASURED'),
        dict(id='D-HAND',target='finger pose, flexion and surface contact',state='PARTIAL',
             proof='two held-out nail samples and actual finger path angles in hand_curves.json; no rig, contact gate or anatomy acceptance'),
        dict(id='D-FACE',target='expression, lip shape, upper/lower eyelids',state='PARTIAL',
             proof='mouth center against held-out source point, not expression'),
        dict(id='D-MAT',target='skin/hair/textile appearance under comparable light',state='UNASSESSED',
             proof='needs controlled real device frame and reference light calibration'),
        dict(id='D-TOPO',target='continuous editable organic mesh with suitable loops',state='OPEN',
             proof='current source remains overlapping parametric solids')]
    save(output/'inputs.json',dict(reference=inputs['reference'],camera=inputs['camera']))
    save(output/'review.json',response)
    (output/'silhouette_disagreement.png').write_bytes(png)
    print(json.dumps(dict(analytic='PASS',**response),ensure_ascii=False))


if __name__=='__main__':
    main()
