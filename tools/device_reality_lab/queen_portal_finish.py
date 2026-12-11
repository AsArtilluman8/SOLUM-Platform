"""Offline prefix-preserving Queen surprise -> Portal -> Flash movie assembly.

Existing rig/Reel/Filament only; one final A|B, temporary native windows.
"""
import argparse,json,shutil,subprocess
from pathlib import Path
import numpy as np
import queen_chest_finish as chest
import queen_promo_opening_revision as p
from queen_motion_body_repair import read_pose,stable_chain,export
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance,body_frame
from queen_motion_skeleton_video import glb_tracks
from queen_motion_walk import slerp
from queen_motion_render import render,validate_receipts
from queen_motion_continuation_video import inspect
from queen_motion_continuation import reachable_pelvis

SOURCE=chest.OUT
OUT=SOURCE.with_name('PORTAL_V14')
END=17.4
SURPRISE_END=12.1
ZOOM_END=12.7


def camera(at,root):
    if p.WALK_END<=at<SURPRISE_END:
        distance,look_y=p.interp_keys(at,[[p.WALK_END,2.9,1.15],[10.35,2.6,1.22],[10.85,1.65,1.45],[11.25,1.4,1.47],[SURPRISE_END,1.4,1.47]])
        return np.array([root[0]-distance*.48,1.60,root[2]-distance*.88,root[0],look_y,root[2]-.05,0,1,0,40])
    if SURPRISE_END<=at<ZOOM_END:
        at=11.7666667+(at-SURPRISE_END)/(ZOOM_END-SURPRISE_END)*(12.4-11.7666667)
    elif ZOOM_END<=at<14.85:
        at=12.4+(at-ZOOM_END)/(14.85-ZOOM_END)*(14.85-12.4)
    return p.camera_pose(at,root[2],root[0])


def build():
    OUT.mkdir(exist_ok=False)
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(1045)/60
    prefix=glb_tracks(SOURCE/'queen_repaired.glb');ts,qs=read_pose(rig,prefix,np.minimum(times,p.WALK_END));original_t=ts[:569].copy();original_q=qs[:569].copy()
    old=glb_tracks(p.DEST/'scene_final/queen_repaired.glb');tail_t,tail_q=read_pose(rig,old,times[569:])
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=p.m.fk(rig,bt,bq);rb=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    placement=np.array(json.loads((SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig);feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    w,ancestor=p.m.fk(rig,ts[568],qs[568]);root=w[n['root'],:3,3].copy();anchors={s:w[n['foot_'+s],:3,3].copy() for s in ('l','r')};neutral={s:rest[n['foot_'+s],:3,:3] for s in feet}
    drop={s:skin_floor_clearance(feet[s],w,placement,-.005) for s in feet};state={};floor=[];residual=[]
    for i in range(569,len(times)):
        at=float(times[i]);u=float(p.ease((at-p.WALK_END)/.5));t=tail_t[i-569].copy();q=tail_q[i-569].copy()
        t=ts[568]*(1-u)+t*u
        for k in range(len(n)):q[k]=slerp(qs[568,k],q[k],u)
        w,ancestor=p.m.fk(rig,t,q);t[n['root']]+=np.linalg.solve(ancestor[:3,:3],root-w[n['root'],:3,3])
        w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        bow=.12*float(p.ease((at-10.3)/.65))*(1-float(p.ease((at-14.95)/.65)))
        if bow:
            k=n['spine_01'];delta=p.m.arc(basis[:,1],p.m.unit(basis[:,1]-basis[:,2]*bow))
            p.set_world_rotation(rig,t,q,k,delta@w[k,:3,:3])
        # Torso bow and forward loaded ready stance, feet remain world-owned.
        for side in ('l','r'):
            goal=anchors[side].copy();goal[1]-=drop[side]*u
            ready=float(p.ease((at-15.15)/.8))
            goal+=basis@np.array([(-.025 if side=='l' else .025)*ready,0,(.08 if side=='l' else -.12)*ready])
            w,_=p.m.fk(rig,t,q);pole=w[n['thigh_'+side],:3,3]+basis@np.array([-.18 if side=='l' else .18,-.3,-.35])
            _,rec=stable_chain(rig,t,q,[n[b+'_'+side] for b in ('thigh','calf','foot')],goal,pole,state)
            residual.append(rec['actual_endpoint_error_m'])
            rotation=neutral[side]
            p.set_world_rotation(rig,t,q,n['foot_'+side],p.m.quat_matrix(slerp(p.m.matrix_quat(w[n['foot_'+side],:3,:3]),p.m.matrix_quat(rotation),u)))
        for side in ('l','r'):
            w,_=p.m.fk(rig,t,q);hand,pole,_=p.arm_target(at,side,w,n,basis)
            for finger,k in n.items():
                if finger.endswith('_'+side) and finger.startswith(('thumb_','index_','middle_','ring_','pinky_')):q[k]=slerp(qs[568,k],bq[k],u)
            stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],hand,pole,state)
            p.set_world_rotation(rig,t,q,n['hand_'+side],p.hand_orientation(at,side,basis,rb,rest[n['hand_'+side],:3,:3]))
        # Match the prefix at the cut, no last-walk -> arm target pop.
        if u<1:
            for k in range(len(n)):
                if rig['bones'][k]['name'].startswith(('upperarm_','lowerarm_','hand_')):q[k]=slerp(qs[568,k],q[k],u)
        w,_=p.m.fk(rig,t,q);floor.append([skin_floor_clearance(feet[s],w,placement,-.005) for s in feet])
        if at>=p.FLASH:
            jump=float(p.ease((at-p.FLASH)/.13));t[n['root']]+=np.linalg.solve(ancestor[:3,:3],[jump*7,0,-jump*25])
        ts[i]=t;qs[i]=q
        if i%120==0:print('PORTAL_FRAME='+str(i),flush=True)
    if not np.array_equal(ts[:569],original_t) or not np.array_equal(qs[:569],original_q):raise ValueError('CONTINUATION_CHANGED_ACCEPTED_PREFIX')
    path=export(p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    actor=json.loads((SOURCE/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path),visibility_keys=[[0,True],[16.951769,False]]);p.save(OUT/'queen_fixture.json',actor)
    # Existing cloned city asset ownership, only replace actor leaf.
    def clone(path):
        if path==SOURCE/'queen_fixture.json':return OUT/'queen_fixture.json'
        doc=json.loads(path.read_text());dest=OUT/'FIXTURES'/path.name;dest.parent.mkdir(exist_ok=True)
        if doc.get('child_fixture'):doc['child_fixture']=str(clone(Path(doc['child_fixture'])))
        p.save(dest,doc);return dest
    scene=clone(SOURCE/'scene_fixture.json');p.save(OUT/'scene_fixture.json',json.loads(scene.read_text()))
    previous=np.array(json.loads((SOURCE/'camera_review.json').read_text())['keys']);keys=[]
    for i,at in enumerate(times):
        pose=chest.front_walk_camera(float(at),previous[i,1:]) if i<569 else camera(float(at),root)
        keys.append([float(at),*pose.tolist()])
    p.save(OUT/'camera.json',dict(schema='solum.vfx-presentation-poses/v1',keys=keys,authority='Reference-informed authored camera; front-right surprise then portal and return; not calibrated recovery'))
    p.save(OUT/'recipe.json',dict(source=str(SOURCE),actor_sha256=p.m.digest(path),prefix_pose_exact=True,
        frozen_root=root.tolist(),prefix_frames=568,frames=1044,tail_start=568/60,max_foot_ik_error_m=float(max(residual)),
        foot_floor_range=np.array([np.min(floor,axis=0),np.max(floor,axis=0)]).tolist(),
        status='CANDIDATE_REQUIRES_KEYPOSE_TEMPORAL_AND_MESH_REVIEW',quality='Not source-identical motion capture; tail gestures adapted from existing authored data'))
    print('PORTAL_BUILD_READY',flush=True)


def ground():
    """Independent exported-skin support correction, not ankle-height guessing."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float)
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig);feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')};placement=np.array(json.loads((OUT/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F');state={};floors=[]
    for i in range(569,len(times)):
        if times[i]>=p.FLASH:break
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);weight=float(p.ease((times[i]-p.WALK_END)/.45))
        goals={s:w[n['foot_'+s],:3,3]-np.array([0,skin_floor_clearance(feet[s],w,placement,-.005)*weight,0]) for s in feet};rot={s:w[n['foot_'+s],:3,:3].copy() for s in feet}
        hips=[w[n['thigh_'+s],:3,3] for s in feet];lengths=[sum(np.linalg.norm(w[n[a+'_'+s],:3,3]-w[n[b+'_'+s],:3,3]) for a,b in [('thigh','calf'),('calf','foot')]) for s in feet]
        drop=reachable_pelvis(hips,[goals[s] for s in feet],lengths,maximum_drop=.08,reach_ratio=.99);parent=rig['bones'][n['pelvis']]['parent_joint_index'];t[n['pelvis']]+=np.linalg.solve(w[parent,:3,:3],drop)
        for side in feet:
            w,_=p.m.fk(rig,t,q);pole=w[n['thigh_'+side],:3,3]+basis@np.array([-.18 if side=='l' else .18,-.3,-.35])
            stable_chain(rig,t,q,[n[b+'_'+side] for b in ('thigh','calf','foot')],goals[side],pole,state);p.set_world_rotation(rig,t,q,n['foot_'+side],rot[side])
        w,_=p.m.fk(rig,t,q)
        if times[i]>10:floors.append([skin_floor_clearance(feet[s],w,placement,-.005) for s in feet])
    temp=OUT/'support_export';temp.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(OUT/'queen_repaired.glb');p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],settled_skin_floor_range=np.array([np.min(floors,axis=0),np.max(floors,axis=0)]).tolist(),support='Exported skin sole contact + reachable pelvis after settling; prefix unchanged');p.save(OUT/'recipe.json',receipt)
    print('TAIL_SUPPORT_READY',flush=True)


def gesture_route():
    """Rise beside chest before moving palm inward; avoid torso crossing."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy();state={}
    for i,at in enumerate(times):
        if not 10.3<at<10.95:continue
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);sh=w[n['upperarm_r'],:3,3]
        low=sh+basis@np.array([.12,-.48,.02]);high=sh+basis@np.array([.20,-.04,-.22]);mouth=w[n['head'],:3,3]+basis@np.array([.035,-.12,-.16])
        if at<10.65:
            u=float(p.ease((at-10.3)/.35));goal=low*(1-u)+high*u
        else:
            u=float(p.ease((at-10.65)/.30));goal=high*(1-u)+mouth*u
        rotation=w[n['hand_r'],:3,:3].copy();pole=sh+basis@np.array([.26,-.21,-.12])
        stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],rotation)
    unaffected=(times<=10.3)|(times>=10.95)
    if not np.array_equal(before[unaffected],qs[unaffected]):raise ValueError('GESTURE_ROUTE_SCOPE')
    temp=OUT/'gesture_export';temp.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(OUT/'queen_repaired.glb');p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],gesture_repair='Right hand rises outside chest10.3..10.95, other samples exactly unchanged; ready mesh evidence remains applicable');p.save(OUT/'recipe.json',receipt)
    print('GESTURE_ROUTE_READY',flush=True)


def face_contact():
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=p.m.fk(rig,bt,bq);rb=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig);palm=skin_region(surface,[n['hand_r']]);face=skin_region(surface,[n['head']]);long=p.m.unit(rest[n['middle_01_r'],:3,3]-rest[n['hand_r'],:3,3]);across=rest[n['index_01_r'],:3,3]-rest[n['pinky_01_r'],:3,3];across=p.m.unit(across-long*(across@long));frame=np.column_stack([long,across,np.cross(long,across)]);state={};audit=[]
    fingers=[k for name,k in n.items() if name.startswith(('thumb_','index_','middle_','ring_','pinky_'))]
    for i,at in enumerate(times):
        if at<10.3:continue
        t,q=ts[i],qs[i];weight=float(p.ease((at-10.3)/.65))*(1-float(p.ease((at-14.95)/.65)))
        if weight>0:
            w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);hf=w[n['head'],:3,:3]@rest[n['head'],:3,:3].T@rb;origin=w[n['head'],:3,3]
            fv=(p.skin_vertices(face,w)-origin)@hf;target=origin+hf@np.array([.045,fv[:,1].min()+.24*np.ptp(fv[:,1]),float(np.quantile(fv[:,2],.03))-.018])
            # Cover the mouth across the face, not fingers vertically over eyes.
            up=hf@p.m.unit(np.array([-.95,.30,0.]));normal=-hf[:,2];desired=np.column_stack([up,np.cross(normal,up),normal])@frame.T@rest[n['hand_r'],:3,:3]
            old=q.copy();p.set_world_rotation(rig,t,q,n['hand_r'],desired);w,_=p.m.fk(rig,t,q);center=np.median(p.skin_vertices(palm,w),axis=0);goal=w[n['hand_r'],:3,3]+target-center;pole=w[n['upperarm_r'],:3,3]+basis@np.array([.24,-.20,-.14])
            stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],desired)
            for bone in ('upperarm_r','lowerarm_r','hand_r'):q[n[bone]]=slerp(old[n[bone]],q[n[bone]],weight)
            if weight>.99 and i%12==0:
                w,_=p.m.fk(rig,t,q);audit.append(dict(time=float(at),palm_target_error_m=float(np.linalg.norm(np.median(p.skin_vertices(palm,w),axis=0)-target))))
        ready=float(p.ease((at-15.25)/.65))
        for k in fingers:q[k]=slerp(q[k],qs[568,k],ready)
    if not np.array_equal(before[:569],qs[:569]):raise ValueError('FACE_CHANGED_PREFIX')
    temp=OUT/('face_export_v2' if (OUT/'face_export').exists() else 'face_export');temp.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(OUT/'queen_repaired.glb');p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],face_contact=audit,hand_contact='Actual palm median in animated head frame; fingers-up lower-face patch; ready restores accepted fist');p.save(OUT/'recipe.json',receipt)
    print('FACE_CONTACT_READY',flush=True)


def bow():
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float)
    for i,at in enumerate(times):
        angle=np.radians(7)*float(p.ease((at-10.3)/.65))*(1-float(p.ease((at-14.95)/.65)))
        if not angle:continue
        w,_=p.m.fk(rig,ts[i],qs[i]);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);axis=basis[:,0];x,y,z=axis;cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]]);rotation=np.eye(3)+np.sin(-angle)*cross+(1-np.cos(angle))*(cross@cross)
        # Whole upper body moves together, preserving palm/head relationship.
        p.set_world_rotation(rig,ts[i],qs[i],n['spine_01'],rotation@w[n['spine_01'],:3,:3])
    temp=OUT/'bow_export';temp.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(OUT/'queen_repaired.glb');p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],bow_extra_degrees=7,body='Upper body inclhead/palm transported together; pelvis/feet/prefix unchanged');p.save(OUT/'recipe.json',receipt)
    print('SURPRISE_BOW_READY',flush=True)


def qa():
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];samples=np.repeat([9.5,10.85,11.3,12.8,14.3,15.9,16.75,17.1],4);times=np.arange(len(samples))/60
    revision=next((('QA' if i==1 else 'QA'+str(i)) for i in range(1,7) if not (OUT/(('QA' if i==1 else 'QA'+str(i))+'_SCENE')).exists()),None)
    if revision is None:raise ValueError('KEYPOSE_REVISION_BUDGET_EXHAUSTED')
    if revision in ('QA4','QA5','QA6'):samples=np.repeat([10.5,11.3,15.3,16.75],4);times=np.arange(len(samples))/60
    ts,qs=read_pose(rig,glb_tracks(OUT/'queen_repaired.glb'),samples);dest=OUT/(revision+'_SCENE');dest.mkdir(exist_ok=False)
    path=export(p.m.SOURCE/'queen_trial.glb',dest,rig,ts,qs,times);actor=json.loads((OUT/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path),visibility_keys=[[0,True],[28/60,False]]);p.save(dest/'queen_fixture.json',actor)
    door=json.loads((OUT/'FIXTURES/door_fixture.json').read_text());door['child_fixture']=str(dest/'queen_fixture.json');p.save(dest/'door.json',door)
    scene=json.loads((OUT/'scene_fixture.json').read_text());scene['child_fixture']=str(dest/'door.json');p.save(dest/'scene.json',scene)
    # Diagnostic-only root city/sign+door+Queen; final capture keeps full city.
    cam=json.loads((OUT/'camera.json').read_text());array=np.array(cam['keys']);keys=[[i/60,*array[round(at*60),1:].tolist()] for i,at in enumerate(samples)];p.save(dest/'camera.json',dict(schema=cam['schema'],keys=keys))
    render(dest/'scene.json',dest/'camera.json',OUT/(revision+'_CAPTURE'),len(times),0,100,False,45,-.16,'city-day',500)


def rotate_about(axis,angle):
    x,y,z=p.m.unit(axis);cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+np.sin(angle)*cross+(1-np.cos(angle))*(cross@cross)


def head_camera_center(head_position,placement):
    return (placement@np.r_[head_position,1])[:3]+[0,-.07,0]


def ready_motion(at):
    """Small load/breath settling, then a genuinely held anticipation pose."""
    enter=float(p.ease((at-15.25)/.45));settle=1-float(p.ease((at-16.25)/.40))
    return .009*np.sin(2*np.pi*.85*(at-15.25))*enter*settle


def support_audit():
    """Re-measure exported V15 skin, never inherit V14 floor evidence."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig);feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    placement=np.array(json.loads((OUT/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    samples=np.arange(10.,p.FLASH,1/30);ts,qs=read_pose(rig,glb_tracks(OUT/'queen_repaired.glb'),samples);floors=[]
    for t,q in zip(ts,qs):
        w,_=p.m.fk(rig,t,q);floors.append([skin_floor_clearance(feet[s],w,placement,-.005) for s in feet])
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(settled_skin_floor_range=np.array([np.min(floors,axis=0),np.max(floors,axis=0)]).tolist(),support_audit_samples=len(samples),support_audit_actor_sha256=p.m.digest(OUT/'queen_repaired.glb'))
    if receipt.get('revision_source'):
        old=glb_tracks(Path(receipt['revision_source'])/'queen_repaired.glb');new=glb_tracks(OUT/'queen_repaired.glb');prefix_error=0.
        for key,(clock,values) in new.items():
            mask=clock<=10.30001
            if key not in old or not np.array_equal(clock,old[key][0]):raise ValueError('REVISION_TRACK_CLOCK_CHANGED')
            prefix_error=max(prefix_error,float(np.max(np.abs(values[mask]-old[key][1][mask]))))
            if key[0]=='root' and not np.array_equal(values,old[key][1]):raise ValueError('FLASH_ROOT_TIMELINE_CHANGED')
        if prefix_error>1e-5:raise ValueError('REVISION_PREFIX_CHANGED')
        receipt.update(prefix_reexport_max_error=prefix_error,flash_root_all_keys_exact=True)
    p.save(OUT/'recipe.json',receipt);print(json.dumps(dict(skin_floor_range=receipt['settled_skin_floor_range'],samples=len(samples))),flush=True)


def clear_rise():
    """Bounded outward approach correction; exact endpoints and release."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);state={}
    for i,at in enumerate(times):
        if i<=618 or at>=10.95:continue
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);u=(at-10.3)/.65;weight=np.sin(np.pi*u)**2
        goal=w[n['hand_r'],:3,3]+basis@np.array([.16,0,-.12])*weight;rotation=w[n['hand_r'],:3,:3].copy();pole=w[n['upperarm_r'],:3,3]+basis@np.array([.34,-.24,-.12])
        stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],rotation)
    dest=OUT/'rise_export';dest.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',dest,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(path);p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],rise_clearance='Outward16cm/forward12cm sinusoidal correction10.3..10.95; exact endpoint/release');p.save(OUT/'recipe.json',receipt)
    print('RISE_CLEARANCE_READY',flush=True)


def reframe():
    """Compose the actual bowed head, not its obsolete upright location."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    doc=json.loads((OUT/'camera.json').read_text());rows=[r for r in doc['keys'] if 10.3<r[0]<SURPRISE_END]
    placement=np.array(json.loads((OUT/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    root=np.array(json.loads((OUT/'recipe.json').read_text())['frozen_root'])
    ts,qs=read_pose(rig,glb_tracks(OUT/'queen_repaired.glb'),np.array([r[0] for r in rows]))
    for row,t,q in zip(rows,ts,qs):
        w,_=p.m.fk(rig,t,q);center=head_camera_center(w[n['head'],:3,3],placement);at=row[0];u=float(p.ease((at-10.3)/.65));old=camera(at,root);distance=1.9
        pose=np.r_[center+[-distance*.48,.16,-distance*.88],center,0,1,0,44]
        row[1:]=(old*(1-u)+pose*u).tolist()
    p.save(OUT/'camera.json',doc);print('BOWED_HEAD_FRAMING_READY',flush=True)


def mouth_refine():
    """Vertical close fingers at mouth, not chin or forehead."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float)
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=p.m.fk(rig,bt,bq);rb=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig);face=skin_region(surface,[n['head']]);palm=skin_region(surface,[n['hand_r']]);ids=[k for name,k in n.items() if name=='hand_r' or (name.endswith('_r') and name.startswith(('thumb_','index_','middle_','ring_','pinky_')))];hand=skin_region(surface,ids);state={}
    for i,at in enumerate(times):
        weight=float(p.ease((at-10.65)/.30))*(1-float(p.ease((at-14.95)/.65)))
        if not weight:continue
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);hf=w[n['head'],:3,:3]@rest[n['head'],:3,:3].T@rb;origin=w[n['head'],:3,3];basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for finger in ('index','middle','ring','pinky'):
            k=n[finger+'_01_r'];end=n[finger+'_02_r'];w,_=p.m.fk(rig,t,q);old=q[k].copy();delta=p.m.arc(w[end,:3,3]-w[k,:3,3],hf[:,1]);p.set_world_rotation(rig,t,q,k,delta@w[k,:3,:3]);q[k]=slerp(old,q[k],weight)
        w,_=p.m.fk(rig,t,q);fv=(p.skin_vertices(face,w)-origin)@hf;hv=(p.skin_vertices(hand,w)-origin)@hf;pv=(np.median(p.skin_vertices(palm,w),axis=0)-origin)@hf
        target=np.array([0.,fv[:,1].min()+.60*np.ptp(fv[:,1])-(np.quantile(hv[:,1],.98)-pv[1]),np.quantile(fv[:,2],.03)-.025])
        rotation=w[n['hand_r'],:3,:3].copy();goal=w[n['hand_r'],:3,3]+hf@(target-pv)*weight;pole=w[n['upperarm_r'],:3,3]+basis@np.array([.28,-.27,-.12])
        stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],rotation)
    dest=OUT/'mouth_export';dest.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',dest,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(path);p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],hand_contact='Vertical close fingers, upper98percent at60percent headheight, centered palm beloweyes; fullstrength10.95..14.95, fades to existing release15.6',face_contact_previous=receipt.pop('face_contact',[]));p.save(OUT/'recipe.json',receipt);print('MOUTH_REFINED',flush=True)


def restore_boundary():
    """Restore the single float-rounded 10.3s boundary from immutable source."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];tracks=glb_tracks(OUT/'queen_repaired.glb');source=glb_tracks(OUT.with_name('PORTAL_V14')/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float)
    for k,b in enumerate(rig['bones']):ts[618,k]=source[(b['name'],'translation')][1][618];qs[618,k]=source[(b['name'],'rotation')][1][618]
    dest=OUT/'boundary_export';dest.mkdir(exist_ok=False);path=export(p.m.SOURCE/'queen_trial.glb',dest,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(path);p.save(OUT/'queen_fixture.json',actor)
    receipt=json.loads((OUT/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],boundary='frame618 exactV14; all other samples unchanged');p.save(OUT/'recipe.json',receipt);print('BOUNDARY_RESTORED',flush=True)


def revise():
    """Immutable V14 input; user-directed mouth/bow/sprint correction only."""
    source=OUT.with_name('PORTAL_V14')
    if OUT==source:raise ValueError('REVISION_REQUIRES_NEW_OUTPUT')
    if (OUT/'queen_repaired.glb').exists():raise ValueError('REVISION_ALREADY_EXPORTED')
    OUT.mkdir(exist_ok=True)
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    tracks=glb_tracks(source/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float)
    qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);original_t=ts.copy();original_q=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=p.m.fk(rig,bt,bq)
    rb=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig)
    palm=skin_region(surface,[n['hand_r']]);face=skin_region(surface,[n['head']])
    hand_bones=[k for name,k in n.items() if name=='hand_r' or (name.endswith('_r') and name.startswith(('thumb_','index_','middle_','ring_','pinky_')))]
    hand_surface=skin_region(surface,hand_bones)
    long=p.m.unit(rest[n['middle_01_r'],:3,3]-rest[n['hand_r'],:3,3]);across=rest[n['index_01_r'],:3,3]-rest[n['pinky_01_r'],:3,3];across=p.m.unit(across-long*(across@long));frame=np.column_stack([long,across,np.cross(long,across)])
    state={};audit=[]
    for i,at in enumerate(times):
        if i<=618:continue
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        surprise=float(p.ease((at-10.3)/.65))*(1-float(p.ease((at-14.95)/.65)))
        ready=float(p.ease((at-15.25)/.75))
        # Match hand rise and deep bow on one clock. Existing release remains
        # the blend destination; never replace the user's accepted lowering.
        if surprise:
            k=n['spine_01'];p.set_world_rotation(rig,t,q,k,rotate_about(basis[:,0],-np.radians(34)*surprise)@w[k,:3,:3])
            w,_=p.m.fk(rig,t,q);hf=w[n['head'],:3,:3]@rest[n['head'],:3,:3].T@rb;origin=w[n['head'],:3,3]
            fv=(p.skin_vertices(face,w)-origin)@hf;h=np.ptp(fv[:,1]);floor=fv[:,1].min()
            up=hf[:,1];normal=-hf[:,2];desired=np.column_stack([up,np.cross(normal,up),normal])@frame.T@rest[n['hand_r'],:3,:3]
            old=q.copy();p.set_world_rotation(rig,t,q,n['hand_r'],desired);w,_=p.m.fk(rig,t,q)
            hv=(p.skin_vertices(hand_surface,w)-origin)@hf;pv=(np.median(p.skin_vertices(palm,w),axis=0)-origin)@hf
            # Fingers vertical; actual fingertips capped below the eye line.
            # The upper fingers cover the mouth, palm extends down to chin.
            target=np.array([.025,floor+.46*h-(np.quantile(hv[:,1],.98)-pv[1]),np.quantile(fv[:,2],.03)-.014])
            goal=w[n['hand_r'],:3,3]+hf@(target-pv)
            pole=w[n['upperarm_r'],:3,3]+basis@np.array([.28,-.27,-.12])
            stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],desired)
            for bone in ('upperarm_r','lowerarm_r','hand_r'):q[n[bone]]=slerp(old[n[bone]],q[n[bone]],surprise)
            if surprise>.999 and i%30==0:
                w,_=p.m.fk(rig,t,q);hv=(p.skin_vertices(hand_surface,w)-origin)@hf
                audit.append(dict(time=float(at),fingertip_head_height_fraction=float((np.quantile(hv[:,1],.98)-floor)/h)))
        if ready:
            # A grounded staggered sprinter, not an upright frozen walk pose.
            w,_=p.m.fk(rig,t,q);goals={s:w[n['foot_'+s],:3,3].copy() for s in ('l','r')};rot={s:w[n['foot_'+s],:3,:3].copy() for s in goals}
            for s in goals:goals[s]+=basis@np.array([(-.035 if s=='l' else .035)*ready,0,(-.28 if s=='l' else .28)*ready])
            live=ready_motion(float(at))
            parent=rig['bones'][n['pelvis']]['parent_joint_index'];t[n['pelvis']]+=np.linalg.solve(w[parent,:3,:3],basis@np.array([live*.35,-.18*ready+live,-.06*ready]))
            w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n['pelvis'],rotate_about(basis[:,0],-np.radians(18)*ready)@w[n['pelvis'],:3,:3])
            w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n['spine_01'],rotate_about(basis[:,0],-np.radians(10)*ready+live)@w[n['spine_01'],:3,:3])
            w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n['head'],rotate_about(basis[:,0],np.radians(12)*ready)@w[n['head'],:3,:3])
            for s in goals:
                w,_=p.m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+basis@np.array([-.18 if s=='l' else .18,-.2,-.6])
                stable_chain(rig,t,q,[n[b+'_'+s] for b in ('thigh','calf','foot')],goals[s],pole,state);p.set_world_rotation(rig,t,q,n['foot_'+s],rot[s])
            for s in ('l','r'):
                w,_=p.m.fk(rig,t,q);sh=w[n['upperarm_'+s],:3,3];old=q.copy()
                goal=sh+basis@np.array([.15 if s=='r' else -.18,(-.06 if s=='r' else -.20)+live,-.28 if s=='r' else .18]);pole=sh+basis@np.array([.24 if s=='r' else -.27,-.24,.00 if s=='r' else .25])
                stable_chain(rig,t,q,[n[b+'_'+s] for b in ('upperarm','lowerarm','hand')],goal,pole,state)
                for bone in ('upperarm','lowerarm','hand'):q[n[bone+'_'+s]]=slerp(old[n[bone+'_'+s]],q[n[bone+'_'+s]],ready)
    if not np.array_equal(ts[:619],original_t[:619]) or not np.array_equal(qs[:619],original_q[:619]):raise ValueError('REVISION_CHANGED_ACCEPTED_PREFIX')
    path=export(p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    for src in [source/'queen_fixture.json',source/'scene_fixture.json',*(source/'FIXTURES').glob('*.json')]:
        dest=OUT/src.relative_to(source);dest.parent.mkdir(exist_ok=True);dest.write_text(src.read_text().replace(str(source),str(OUT)))
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=p.m.digest(path);p.save(OUT/'queen_fixture.json',actor)
    cam=json.loads((source/'camera.json').read_text());root=np.array(json.loads((source/'recipe.json').read_text())['frozen_root'])
    for row in cam['keys']:
        if p.WALK_END<=row[0]<14.85:row[1:]=camera(row[0],root).tolist()
    cam['authority']='V15 user-directed front-left surprise; all other camera keys exact V14';p.save(OUT/'camera.json',cam)
    receipt=json.loads((source/'recipe.json').read_text());receipt.update(actor_sha256=actor['glb_sha256'],revision_source=str(source),prefix_video=str(source/'01_TO_PORTAL.mp4'),face_contact=audit,review_output=str(p.T.parent/'SOLUM_TO_PORTAL_V15_AB.mp4'),status='REQUIRES_NEW_MESH_AND_VISUAL_GATE',flash='Existing actual 7m/-25m travel in .13s; bounded directional editorial blur to be applied only during exit')
    p.save(OUT/'recipe.json',receipt);print('REVISION_READY',flush=True)


def movie():
    """One durable review movie; explicit old-frame reuse and serial GPU owner."""
    if (OUT/'delivery.json').exists():
        done=json.loads((OUT/'delivery.json').read_text());inspect(Path(done['video']),1044)
        print('ALREADY_COMPLETE='+done['video'],flush=True);return
    review=json.loads((OUT/'qa_review.json').read_text())
    if not review.get('permit_full_render') or review.get('actor_sha256')!=p.m.digest(OUT/'queen_repaired.glb'):raise ValueError('KEYPOSE_REVIEW_GATE_REQUIRED')
    receipt=json.loads((OUT/'recipe.json').read_text())
    if np.max(np.abs(receipt['settled_skin_floor_range']))>.008:raise ValueError('TAIL_SUPPORT_GATE_FAILED')
    if receipt.get('revision_source'):
        if receipt.get('support_audit_actor_sha256')!=review['actor_sha256']:raise ValueError('SUPPORT_IDENTITY_MISMATCH')
        if review.get('camera_sha256')!=p.m.digest(OUT/'camera.json'):raise ValueError('CAMERA_REVIEW_IDENTITY_MISMATCH')
    mesh=json.loads((OUT/'mesh_tail.json').read_text())
    if any(mesh['intersecting_frame_counts'].values()):raise ValueError('TAIL_MESH_GATE_FAILED')
    if mesh['glb_sha256']!=p.m.digest(OUT/'queen_repaired.glb'):raise ValueError('TAIL_MESH_IDENTITY_MISMATCH')
    ready=json.loads((OUT/'mesh_ready.json').read_text())
    if any(ready['intersecting_frame_counts'].values()) or ready['glb_sha256']!=mesh['glb_sha256']:raise ValueError('READY_MESH_GATE_FAILED')
    revised=bool(receipt.get('prefix_video'))
    output=Path(receipt.get('review_output',str(p.T.parent/'SOLUM_TO_PORTAL_AB.mp4')))
    windows=([] if revised else [('FRONT_01',180,90),('FRONT_02',270,19)])+[('TAIL_%02d'%(i+1),start,min(90,1044-start)) for i,start in enumerate(range(568,1044,90))]
    for name,start,count in windows:
        p.save(OUT/'job.json',dict(stage='RENDERING',window=name,output=str(output)))
        dest=OUT/name
        if dest.exists():validate_receipts(json.loads((dest/'process_exit_receipt.json').read_text()),json.loads((dest/'recorded_render_receipt.json').read_text()),count)
        else:render(OUT/'scene_fixture.json',OUT/'camera.json',dest,count,start/60,100,False,45,-.16,'city-day',500)
        print('PORTAL_WINDOW_DONE='+name,flush=True)
    native=OUT/'01_TO_PORTAL.mp4';inputs=['-i',receipt.get('prefix_video',str(SOURCE/'01_TURN_WALK.mp4'))]+[v for name,_,_ in windows for v in ('-i',str(OUT/name/'Reel.mp4'))]
    graph='[0:v]split=2[oldA][oldB];[oldA]trim=start_frame=0:end_frame=180,setpts=PTS-STARTPTS[prefix];[oldB]trim=start_frame=289:end_frame=568,setpts=PTS-STARTPTS[walk];'
    graph+='[prefix][1:v][2:v][walk]'+''.join('[%d:v]'%i for i in range(3,3+len(windows)-2))+'concat=n=%d:v=1:a=0[v]'%(len(windows)+2)
    if revised:
        graph='[0:v]trim=start_frame=0:end_frame=568,setpts=PTS-STARTPTS[prefix];[prefix]'+''.join('[%d:v]'%i for i in range(1,len(windows)+1))+'concat=n=7:v=1:a=0[clean];[clean]gblur=sigma=12:sigmaV=0.3:enable=\'between(t,16.82,16.96)\'[v]'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-filter_complex_threads','1',*inputs,'-filter_complex',graph,'-map','[v]','-an','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-movflags','+faststart',str(native)],check=True)
    native_check=inspect(native,1044)
    ref=p.T.parent/'SOLUM_CAMERA_PREVIS/REFERENCE_FULL_ORIGINAL.mp4'
    graph="[0:v]trim=start=0.016666667:duration=17.4,setpts=PTS-STARTPTS,fps=60,scale=576:1024,drawtext=text='REFERENCE':x=16:y=16:fontsize=26:fontcolor=white[a];[1:v]setpts=PTS-STARTPTS,scale=576:1024,drawtext=text='SOLUM':x=16:y=16:fontsize=26:fontcolor=white[b];[a][b]hstack=inputs=2[v];[0:a]atrim=start=0.016666667:duration=17.4,asetpts=PTS-STARTPTS[audio]"
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-filter_complex_threads','1','-i',str(ref),'-i',str(native),'-filter_complex',graph,'-map','[v]','-map','[audio]','-t','17.4','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-c:a','aac','-movflags','+faststart',str(output)],check=True)
    final_check=inspect(output,1044)
    subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(output),'-f','null','-'],check=True)
    p.save(OUT/'delivery.json',dict(video=str(output),native_source=str(native),native_check=native_check,review_check=final_check,reused_ranges=[[0,567]] if revised else [[0,179],[289,567]],new_frames=476 if revised else 585,visual='USER_REVIEW_REQUIRED',temporary_cleanup='Only per-window media, keep JSON execution receipts and native assembly for later full film'))
    # Explicit own windows only, after full decode and durable assembled source.
    removed=0
    for name,_,_ in windows:
        for path in (OUT/name).rglob('*'):
            if path.is_file() and path.suffix.lower() in ('.mp4','.png','.jpg','.rgba','.raw'):
                removed+=path.stat().st_size;path.unlink()
    for name in ('support_export','gesture_export','face_export','face_export_v2','bow_export','rise_export','mouth_export','boundary_export','QA_SCENE','QA2_SCENE','QA3_SCENE','QA4_SCENE','QA5_SCENE','QA6_SCENE','QA_CAPTURE','QA2_CAPTURE','QA3_CAPTURE','QA4_CAPTURE','QA5_CAPTURE','QA6_CAPTURE'):
        for path in (OUT/name).rglob('*'):
            if path.is_file() and path.suffix.lower() in ('.glb','.mp4','.png','.jpg','.rgba','.raw'):
                removed+=path.stat().st_size;path.unlink()
    p.save(OUT/'job.json',dict(stage='COMPLETE_USER_REVIEW_REQUIRED',output=str(output),frames=1044,temporary_removed_bytes=removed))
    print('PORTAL_REVIEW_READY='+str(output),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','ground','gesture','face','bow','qa','movie','revise','support-audit','clear-rise','reframe','mouth-refine','restore-boundary']);parser.add_argument('--revision',choices=['14','15'],default='14');args=parser.parse_args()
    OUT=SOURCE.with_name('PORTAL_V'+args.revision)
    try:{'build':build,'ground':ground,'gesture':gesture_route,'face':face_contact,'bow':bow,'qa':qa,'movie':movie,'revise':revise,'support-audit':support_audit,'clear-rise':clear_rise,'reframe':reframe,'mouth-refine':mouth_refine,'restore-boundary':restore_boundary}[args.action]()
    except BaseException as error:
        if OUT.exists():p.save(OUT/'job.json',dict(stage='FAILED',OWNER='queen_portal_finish',REASON_CODE=type(error).__name__,INPUT_STATE=args.action,EXPECTED='bounded completed action',ACTUAL=str(error),ACTION_TAKEN='STOP_PRESERVE_EVIDENCE'))
        raise
