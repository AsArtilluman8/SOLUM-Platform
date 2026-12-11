"""User-authored arm endpoints -> existing Queen movie, offline only.

Only arm/finger rotations change. User root/neck/leg edits are intentionally
excluded. Endpoints derive from real local XYZW rig, never Euler guesses.
"""
import argparse
import json
import os
from pathlib import Path
import numpy as np
import queen_promo_opening_revision as p
from queen_motion_body_repair import read_pose,stable_chain,export
from queen_motion_skeleton_video import glb_tracks
from queen_motion_walk import slerp

INPUT=Path('/storage/emulated/0/Download/SOLUM_QUEEN_KEYFRAMES_2026-10-15.json')
OUT=p.DEST/'USER_MANUAL_ARMS_V3'
PASS_INPUT=INPUT.with_name('SOLUM_QUEEN_KEYFRAMES_2026-10-15 (1).json')
PLAYBACK_SPEED=1.


def manual_swing(at,side):
    if side not in ('l','r'):raise ValueError('ARM_SIDE_UNSUPPORTED')
    phase=2*np.pi*(at-3-.51)/p.PERIOD+(np.pi if side=='r' else 0)
    return float(np.cos(phase))


def preview_source_clock(at,speed):
    if not .5<=speed<=1.:raise ValueError('PREVIEW_SPEED_BOUND')
    return 3+(at-3)*speed if 3<=at<p.WALK_END else at


def build(use_passing=False):
    doc=json.loads(INPUT.read_text());rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig']
    if doc.get('schema')!='solum.manual-keyframe-animation/v1':raise ValueError('MANUAL_SCHEMA_UNSUPPORTED')
    if doc.get('rig_sha256')!=p.m.digest(INPUT.parent/'RIG_QUEEN.json'):raise ValueError('MANUAL_RIG_HASH_MISMATCH')
    if doc['coordinate_contract'].get('quaternion_order')!='xyzw':raise ValueError('MANUAL_QUATERNION_ORDER_UNSUPPORTED')
    OUT.mkdir(exist_ok=False)
    n={b['name']:i for i,b in enumerate(rig['bones'])}
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    uq=bq.copy()
    used=[]
    for track in doc['tracks']:
        name=track['bone']
        if not name.startswith(('upperarm_','lowerarm_','clavicle_')):continue
        if track['joint_index']!=n[name]:raise ValueError('MANUAL_JOINT_INDEX_MISMATCH:'+name)
        value=np.array(track['keys'][0]['rotation_xyzw']);uq[n[name]]=value/np.linalg.norm(value);used.append(name)
    w,_=p.m.fk(rig,bt,uq);basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
    endpoints={}
    for side in ('l','r'):
        sh=w[n['upperarm_'+side],:3,3];el=w[n['lowerarm_'+side],:3,3];ha=w[n['hand_'+side],:3,3]
        endpoints[side]=(basis.T@(el-sh),basis.T@(ha-el))
    passing=None
    if PLAYBACK_SPEED<1 or use_passing:
        passing_doc=json.loads(PASS_INPUT.read_text())
        if passing_doc['rig_sha256']!=doc['rig_sha256']:raise ValueError('PASSING_RIG_MISMATCH')
        pq=uq.copy()
        for track in passing_doc['tracks']:
            if track['bone'] in ('upperarm_l','lowerarm_l'):
                value=np.array(track['keys'][0]['rotation_xyzw']);pq[n[track['bone']]]=value/np.linalg.norm(value)
        pw,_=p.m.fk(rig,bt,pq)
        a=basis.T@(pw[n['lowerarm_l'],:3,3]-pw[n['upperarm_l'],:3,3])
        b=basis.T@(pw[n['hand_l'],:3,3]-pw[n['lowerarm_l'],:3,3])
        # User supplies an approximate opening pose, not a lateral arm raise.
        a[0]=max(a[0],-.10);a=p.m.unit(a)
        normal=p.m.unit(b-a*np.dot(a,b))
        passing=(a,p.m.unit(a*np.cos(np.radians(15))+normal*np.sin(np.radians(15))))
    # Left user arm is forward, right backward. Reflect anatomical positions,
    # not local quaternions (the two rig sides have different bind axes).
    mirror=np.diag([-1.,1.,1.])
    source=p.DEST/'scene_final';times=np.arange(1045)/60
    sample_times=times.copy()
    if PLAYBACK_SPEED<1:
        sample_times=np.array([preview_source_clock(at,PLAYBACK_SPEED) for at in times])
    ts,qs=read_pose(rig,glb_tracks(source/'queen_repaired.glb'),sample_times);before=qs.copy()
    arm_ids=[n[b+'_'+s] for s in ('l','r') for b in ('upperarm','lowerarm','hand')]
    finger_ids=[i for name,i in n.items() if name.startswith(('index_','middle_','ring_','pinky_','thumb_')) and name[-2:] in ('_l','_r') and name.split('_')[1] in ('01','02','03')]
    rest,_=p.m.fk(rig,bt,bq);state={};maxerr=0.
    for frame in range(180,568):
        at=sample_times[frame];t=ts[frame];q=qs[frame];original=q.copy();q[arm_ids]=bq[arm_ids]
        world,_=p.m.fk(rig,t,q);body=p.body_frame(world[n['thigh_r'],:3,3]-world[n['thigh_l'],:3,3],[0,1,0])
        envelope=float(p.ease((at-3)/.3))*(1-float(p.ease((at-9.1)/(p.WALK_END-9.1))))
        for side in ('l','r'):
            # Right heel landing at local .51s -> left arm forward endpoint;
            # left heel at1.06s -> right arm. Do not use mid-swing(.25s).
            swing=manual_swing(at,side);u=(swing+1)/2
            front=endpoints['l'] if side=='l' else tuple(mirror@v for v in endpoints['l'])
            back=endpoints['r'] if side=='r' else tuple(mirror@v for v in endpoints['r'])
            upper=p.m.unit(back[0]*(1-u)+front[0]*u)
            lower=p.m.unit(back[1]*(1-u)+front[1]*u)
            # Preserve the supplied bent extremes, open the passing elbow.
            lower=p.m.unit(upper*(1-abs(swing))+lower*abs(swing))
            if passing is not None:
                mid=passing if side=='l' else tuple(mirror@v for v in passing)
                weight=(1-abs(swing))**2
                upper=p.m.unit(upper*(1-weight)+mid[0]*weight)
                lower=p.m.unit(lower*(1-weight)+mid[1]*weight)
            # Slightly deeper shoulder-driven reach, not extra wrist pumping.
            angle=np.radians(8)*swing;c,s=np.cos(angle),np.sin(angle)
            arc=np.array([[1,0,0],[0,c,-s],[0,s,c]])
            upper=arc@upper;lower=arc@lower
            world,_=p.m.fk(rig,t,q);sh=world[n['upperarm_'+side],:3,3]
            l1=np.linalg.norm(world[n['lowerarm_'+side],:3,3]-sh)
            l2=np.linalg.norm(world[n['hand_'+side],:3,3]-world[n['lowerarm_'+side],:3,3])
            elbow=sh+body@upper*l1;hand=elbow+body@lower*l2
            hand+=body@np.array([0,0,-.045*max(0,swing)**4])
            _,receipt=stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],hand,elbow,state)
            maxerr=max(maxerr,receipt['actual_endpoint_error_m'])
            # Wrist follows its forearm with original local bind; no independent
            # world-fixed finger vector or ambiguous 180-degree arc.
            q[n['hand_'+side]]=bq[n['hand_'+side]]
        for k in arm_ids:q[k]=slerp(original[k],q[k],envelope)
        # Full finger curl. Anatomical flex axis = finger direction x palm normal.
        for side in ('l','r'):
            long=rest[n['middle_01_'+side],:3,3]-rest[n['hand_'+side],:3,3]
            across=rest[n['index_01_'+side],:3,3]-rest[n['pinky_01_'+side],:3,3]
            normal=p.m.unit(np.cross(long,across))
            if normal@np.array([1 if side=='l' else -1,0,0])<0:normal=-normal
            for finger in ('index','middle','ring','pinky','thumb'):
                for j in (1,2,3):
                    k=n[f'{finger}_{j:02d}_{side}'];a=n[f'{finger}_{max(1,j-1):02d}_{side}'];b=n[f'{finger}_{min(3,j+1):02d}_{side}']
                    direction=rest[b,:3,3]-rest[k,:3,3] if j<3 else rest[k,:3,3]-rest[a,:3,3]
                    axis=rest[k,:3,:3].T@p.m.unit(np.cross(p.m.unit(direction),normal))
                    x,y,z=axis;cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
                    angle=np.radians(([65,85,60] if finger!='thumb' else [20,30,25])[j-1])*envelope
                    rot=np.eye(3)+np.sin(angle)*cross+(1-np.cos(angle))*(cross@cross)
                    q[k]=p.m.matrix_quat(p.m.quat_matrix(bq[k])@rot)
        if frame%120==0:print('MANUAL_ARMS_FRAME='+str(frame),flush=True)
    other=[j for j in range(len(n)) if j not in arm_ids+finger_ids]
    if not np.array_equal(before[:,other],qs[:,other]):raise ValueError('MANUAL_ARMS_CHANGED_OTHER_BONES')
    if not np.array_equal(before[:180],qs[:180]) or not np.array_equal(before[568:],qs[568:]):raise ValueError('MANUAL_ARMS_CHANGED_OTHER_TIMES')
    path=export(p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path));p.save(OUT/'queen_fixture.json',actor)
    door=json.loads((p.m.SOURCE/'scene_fixture.json').read_text());door.update(child_fixture=str(OUT/'queen_fixture.json'),proof_retire_cold_source_buffers=True);p.save(OUT/'door.json',door)
    scene=json.loads((p.CITY/'scene_fixture.json').read_text());scene['child_fixture']=str(OUT/'door.json');p.save(OUT/'scene_fixture.json',scene)
    keys=[]
    for at,source_at in zip(times,sample_times):
        z=-p.root_distance(min(source_at,p.WALK_END),p.gait_plan())
        keys.append([float(at),.65,1.4,z-3.0,0,1.10,z,0,1,0,42])
    p.save(OUT/'camera.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys})
    p.save(OUT/'receipt.json',dict(input=str(INPUT),input_sha256=p.m.digest(INPUT),used_tracks=used,
        ignored_tracks=[v['bone'] for v in doc['tracks'] if v['bone'] not in used],
        endpoints={s:[v.tolist() for v in values] for s,values in endpoints.items()},
        actor_sha256=p.m.digest(path),nonarm_rotations_exactly_equal=True,translations_unchanged=True,
        camera='Diagnostic three-quarter camera follows existing root, hands visible throughout',
        max_ik_residual_m=maxerr,playback_speed=PLAYBACK_SPEED,
        passing_input=str(PASS_INPUT) if passing is not None else None,
        passing_input_sha256=p.m.digest(PASS_INPUT) if passing is not None else None,
        temporal_scope='Preview only: all body motion sampled at slower common clock; no leg repose. Not integrated into master; slowed-walk end needs later timeline integration.',
        phase_authority='Opposite heel landing .51/1.06s from existing foot plan on shared source clock; shoulder reach+8deg',status='UNREVIEWED_USER_ENDPOINT_INTERPRETATION'))
    print('MANUAL_ARMS_READY='+str(OUT),flush=True)


def capture():
    from queen_motion_render import render
    render(OUT/'scene_fixture.json',OUT/'camera.json',OUT/'CAPTURE',180,3.,100,False,45,-.16,'city-day')


def clearance():
    """Preserve manual shape; only a smooth forward chest clearance near peak."""
    source=OUT;dest=OUT.with_name('USER_MANUAL_ARMS_V2');dest.mkdir(exist_ok=False)
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(1045)/60
    ts,qs=read_pose(rig,glb_tracks(source/'queen_repaired.glb'),times);original=qs.copy();state={}
    for i in range(180,568):
        at=times[i];t=ts[i];q=qs[i];w,_=p.m.fk(rig,t,q)
        body=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for side in ('l','r'):
            phase=2*np.pi*(at-3-.25)/p.PERIOD+(np.pi if side=='r' else 0)
            amount=.045*max(0,float(np.cos(phase)))**4
            amount*=float(p.ease((at-3)/.3))*(1-float(p.ease((at-9.1)/(p.WALK_END-9.1))))
            if amount<1e-6:continue
            w,_=p.m.fk(rig,t,q);chain=[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')]
            hand=w[chain[2],:3,3]+body@np.array([0,0,-amount])
            stable_chain(rig,t,q,chain,hand,w[chain[1],:3,3],state)
    allowed=[n[b+'_'+s] for s in ('l','r') for b in ('upperarm','lowerarm')];other=[j for j in range(len(n)) if j not in allowed]
    if not np.array_equal(original[:,other],qs[:,other]):raise ValueError('CLEARANCE_SCOPE')
    path=export(p.m.SOURCE/'queen_trial.glb',dest,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path));p.save(dest/'queen_fixture.json',actor)
    door=json.loads((source/'door.json').read_text());door['child_fixture']=str(dest/'queen_fixture.json');p.save(dest/'door.json',door)
    scene=json.loads((source/'scene_fixture.json').read_text());scene['child_fixture']=str(dest/'door.json');p.save(dest/'scene_fixture.json',scene)
    p.save(dest/'camera.json',json.loads((source/'camera.json').read_text()))
    receipt=json.loads((source/'receipt.json').read_text());receipt.update(actor_sha256=p.m.digest(path),clearance='Smooth up to45mm forward near bent forward endpoint, actual chest crossing at4.4s; lower body/root/fingers/camera unchanged',status='CLEARANCE_UNREVIEWED');p.save(dest/'receipt.json',receipt)
    print('CLEARANCE_READY='+str(dest),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','capture','clearance','capture2','build4','capture4','build5']);args=parser.parse_args()
    if args.action=='build5':
        OUT=OUT.with_name('USER_MANUAL_ARMS_V5');build(use_passing=True);raise SystemExit(0)
    if args.action in ('build4','capture4'):
        OUT=OUT.with_name('USER_MANUAL_ARMS_V4');PLAYBACK_SPEED=.8
        (build if args.action=='build4' else capture)();raise SystemExit(0)
    if args.action=='capture2':OUT=OUT.with_name('USER_MANUAL_ARMS_V2');capture()
    else:{'build':build,'capture':capture,'clearance':clearance}[args.action]()
