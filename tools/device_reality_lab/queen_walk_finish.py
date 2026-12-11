"""Offline reviewed turn+walk slice; existing rig, authoring and Reel only.

Never writes the master movie or VFX mission. Reference camera is authored
from observed framing, not a claim of calibrated monocular reconstruction.
"""
import argparse,json,subprocess,sys
from pathlib import Path
import numpy as np
import queen_promo_opening_revision as p
from queen_motion_body_repair import read_pose,stable_chain,export
from queen_motion_skeleton_video import glb_tracks
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance
from queen_city_scene import build as build_city
from queen_motion_render import render,validate_receipts
from queen_motion_continuation_video import build as join_video
from queen_motion_walk import slerp
from queen_motion_gait_frame_probe import temporal_fit

OUT=p.OUT/'REVIEW/WALK_FINISH/CANDIDATE_V11'

def elbow_bend(swing):
    # One smooth front bend, almost straight trailing arm. No abs(swing)
    # cusp or extra passing-pose pulse at each half-cycle.
    return np.radians(15+78*max(0.,float(swing))**2)

def walk_directions(swing,side,front,back):
    u=(swing+1)/2
    a=np.arctan2(front[2],-front[1])-np.radians(8)
    b=np.arctan2(back[2],-back[1])
    angle=b*(1-u)+a*u
    # Preserve the supplied wide forward elbow so the forearm clears the
    # actual chest; the almost-straight passing/trailing arm is narrower.
    lateral=np.radians(14+10*max(0.,float(swing))**2)
    upper=np.array([(-1 if side=='l' else 1)*np.sin(lateral),-np.cos(lateral)*np.cos(angle),np.cos(lateral)*np.sin(angle)])
    # An inward/forward anatomical bend plane, never a stateful IK catch-up.
    cross_body=float(p.ease(max(0.,float(swing))))
    plane=np.array([(1 if side=='l' else -1)*cross_body,-.12*cross_body,-1+.48*cross_body])
    plane=p.m.unit(plane-upper*(plane@upper))
    bend=elbow_bend(swing)
    return upper,upper*np.cos(bend)+plane*np.sin(bend)

def symmetric_quaternions(values,strength=80.):
    values=np.asarray(values,float).copy()
    values/=np.linalg.norm(values,axis=1)[:,None]
    for i in range(1,len(values)):
        if values[i]@values[i-1]<0:values[i]*=-1
    result=temporal_fit(values,strength)
    return result/np.linalg.norm(result,axis=1)[:,None]

def reference_walk_clock(at):
    """Observed left-arm peaks ~3.05/4.7s; one shared 1.65s stride."""
    return 3.51+(at-3.05)*(1.1/1.65)

def fold_gap(at):
    press=float(p.ease((at-1.3)/.3))*(1-float(p.ease((at-2.)/.3)))
    return .004-.003*press

def passing_direction(direction):
    direction=p.m.unit(np.asarray(direction,float))
    x=float(np.clip(direction[0],-np.sin(np.radians(8)),np.sin(np.radians(8))))
    yz=p.m.unit(np.array([0,direction[1],direction[2]]))*np.sqrt(1-x*x)
    return np.array([x,yz[1],yz[2]])

def reference_walk(rig,times,ts,qs,tracks,n):
    """Retime existing authored locomotion, never swap a new ML/rig donor.

    Body/feet share the arm clock. Folded arms keep their original opening
    until release. Lower-body toe preparation starts under the held gesture,
    as opposed to jumping to a planted phase at the shot cut.
    """
    wt,wq=read_pose(rig,tracks,[reference_walk_clock(at) for at in times])
    arm={i for name,i in n.items() if name.startswith(('clavicle_','upperarm_','lowerarm_','hand_','thumb_','index_','middle_','ring_','pinky_'))}
    state={};maxerr=0.
    for i,at in enumerate(times):
        if at<2:continue
        body=float(p.ease((at-2)/.3));release=float(p.ease((at-2.55)/.45))
        ts[i]=ts[i]*(1-body)+wt[i]*body
        for k in range(len(n)):
            qs[i,k]=slerp(qs[i,k],wq[i,k],release if k in arm else body)
        if at<2.55:continue
        t,q=ts[i],qs[i]
        for side in ('l','r'):
            swing=np.cos(2*np.pi*(reference_walk_clock(at)-3-.51)/p.PERIOD+(np.pi if side=='r' else 0))
            weight=(1-abs(swing))**2*release
            if weight<1e-6:continue
            w,_=p.m.fk(rig,t,q);ids=[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')]
            basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
            upper=basis.T@(w[ids[1],:3,3]-w[ids[0],:3,3]);lower=basis.T@(w[ids[2],:3,3]-w[ids[1],:3,3])
            direction=p.m.unit(p.m.unit(upper)*(1-weight)+passing_direction(upper)*weight)
            turn=p.m.arc(upper,direction);new_elbow=w[ids[0],:3,3]+basis@direction*np.linalg.norm(upper)
            goal=new_elbow+basis@turn@lower
            _,receipt=stable_chain(rig,t,q,ids,goal,new_elbow,state)
            maxerr=max(maxerr,receipt['actual_endpoint_error_m'])
    return dict(shared_stride_seconds=1.65,left_forward_peak_seconds=3.05,max_passing_ik_error_m=maxerr,
                authority='MANUALLY_OBSERVED_ORIGINAL_FRAME_PHASES_NOT_AUTOMATIC_MOTION_RECOVERY')

def monotone_keys(at,keys):
    """Shape-preserving C1 camera keys; no artificial stop at every key."""
    keys=np.asarray(keys,float);x=keys[:,0];y=keys[:,1:];h=np.diff(x);d=np.diff(y,axis=0)/h[:,None]
    slopes=np.zeros_like(y);slopes[0]=d[0];slopes[-1]=d[-1]
    for i in range(1,len(x)-1):
        good=d[i-1]*d[i]>0
        w1=2*h[i]+h[i-1];w2=h[i]+2*h[i-1]
        slopes[i,good]=(w1+w2)/(w1/d[i-1,good]+w2/d[i,good])
    j=int(np.clip(np.searchsorted(x,at)-1,0,len(x)-2));u=float(np.clip((at-x[j])/h[j],0,1))
    return (2*u**3-3*u*u+1)*y[j]+(u**3-2*u*u+u)*h[j]*slopes[j]+(-2*u**3+3*u*u)*y[j+1]+(u**3-u*u)*h[j]*slopes[j+1]

def fold_frame(side,basis):
    # Raw index/pinky frame is mirrored anatomically. Both physical palms
    # face the torso (+Z), thumbs up, fingers inward; not a cupped-up hand.
    long=p.m.unit(np.array([1 if side=='l' else -1,.10,-.18]))
    normal=np.array([0,0,1 if side=='l' else -1.]);normal=p.m.unit(normal-long*(normal@long))
    return basis@np.column_stack([long,np.cross(normal,long),normal])

def review_camera(at,pos):
    pose=p.camera_pose(float(at),float(pos[2]),float(pos[0]))
    if at<3:
        distance,look_y,eye_y,fov=monotone_keys(float(at),[[0,4.6,1.48,1.70,38],[.35,3.8,1.45,1.65,40],[.8,2.9,1.25,1.45,40],[1.2,2.4,1.50,1.75,40],[1.6,2.,1.58,1.80,40],[2.1,2.,1.58,1.80,40],[2.65,2.3,1.40,1.65,40],[3,2.4,1.35,1.60,40]])
        pose=np.array([pos[0],eye_y,pos[2]-distance,pos[0],look_y,pos[2],0,1,0,fov])
    elif at<4.8333333:
        pose=np.array([pos[0],1.60,pos[2]-2.4,pos[0],1.35,pos[2],0,1,0,40])
    if 2.45<=at<4.8333333:pose[0]+=.45*float(p.ease((at-2.45)/.7))
    if 4.8333333<=at<6.7:
        phase=2*np.pi*(at-4.8333333)/1.65
        x=-.38*np.cos(phase);roll=.14*np.cos(phase)
        pose=np.array([pos[0]+x,1.20-.12*np.sin(phase),pos[2]-np.sqrt(1.5**2-x*x),pos[0],-.15,pos[2]-.1,np.sin(roll),np.cos(roll),0,55])
    elif 6.7<=at<9.4666667:
        phase=2*np.pi*(at-6.7)/1.65
        x=.4*np.cos(phase);roll=.055*np.cos(phase)
        pose=np.array([pos[0]+x,1.65-.045*np.sin(phase),pos[2]+np.sqrt(2.5**2-x*x),pos[0],1.45,pos[2]-.1,np.sin(roll),np.cos(roll),0,40])
    return pose

def contact_fold(rig,ts,qs,surface,n):
    """Fit actual palms against chest skin, not wrist markers in the air."""
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=p.m.fk(rig,bt,bq);torso=skin_region(surface,[i for name,i in n.items() if name.startswith('spine_')])
    palms={s:skin_region(surface,[i for name,i in n.items() if name.endswith('_'+s) and name.startswith(('hand_','thumb_','index_','middle_','ring_','pinky_'))]) for s in ('l','r')};frames={}
    for s in palms:
        long=p.m.unit(rest[n['middle_01_'+s],:3,3]-rest[n['hand_'+s],:3,3])
        across=rest[n['index_01_'+s],:3,3]-rest[n['pinky_01_'+s],:3,3]
        across=p.m.unit(across-long*(across@long));frames[s]=np.column_stack([long,across,np.cross(long,across)])
    state={};records=[]
    for i in range(39,180):
        at=i/60;weight=float(p.ease((at-.65)/.5))*(1-float(p.ease((at-2.55)/.45)))
        if weight<=.5:continue
        contact_weight=float(p.ease((weight-.5)*2))
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q)
        basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);center=w[n['spine_03'],:3,3]
        torso_points=(p.skin_vertices(torso,w)-center)@basis
        for s in ('l','r'):
            w,_=p.m.fk(rig,t,q);hand=n['hand_'+s]
            desired=fold_frame(s,basis)@frames[s].T@rest[hand,:3,:3]
            target=p.m.quat_matrix(slerp(p.m.matrix_quat(w[hand,:3,:3]),p.m.matrix_quat(desired),contact_weight))
            original_hand=w[hand,:3,3].copy()
            for name,k in n.items():
                if name.endswith('_'+s) and name.startswith(('thumb_','index_','middle_','ring_','pinky_')):
                    q[k]=slerp(q[k],bq[k],.85*contact_weight)
            # Existing wrist endpoints sat outside the actual chest width.
            # Place the actual palm under the corresponding chest half, not
            # at a fixed shoulder-width marker in empty air.
            p.set_world_rotation(rig,t,q,hand,target);w,_=p.m.fk(rig,t,q)
            palm=(p.skin_vertices(palms[s],w)-center)@basis
            lateral=((-.105 if s=='l' else .105)-float(np.median(palm[:,0])))*contact_weight
            # Latest user correction: raise hands from abdomen to breast
            # level and send elbows back, not wrists down in a cupping pose.
            elbow_pole=w[n['lowerarm_'+s],:3,3]+basis@np.array([0,-.01,.07])*contact_weight
            stable_chain(rig,t,q,[n[b+'_'+s] for b in ('upperarm','lowerarm','hand')],w[hand,:3,3]+basis@np.array([lateral,.08*contact_weight,0]),elbow_pole,state)
            for iteration in range(3):
                p.set_world_rotation(rig,t,q,hand,target);w,_=p.m.fk(rig,t,q)
                palm=(p.skin_vertices(palms[s],w)-center)@basis
                mask=(torso_points[:,0]>=palm[:,0].min()-.02)&(torso_points[:,0]<=palm[:,0].max()+.02)&(torso_points[:,1]>=palm[:,1].min()-.025)&(torso_points[:,1]<=palm[:,1].max()+.025)
                if mask.sum()<8:
                    if weight<.99:break
                    raise ValueError('FOLD_CHEST_SKIN_REGION_UNAVAILABLE:'+json.dumps(dict(time=at,side=s,palm_min=palm.min(0).tolist(),palm_max=palm.max(0).tolist(),torso_min=torso_points.min(0).tolist(),torso_max=torso_points.max(0).tolist())))
                front=float(torso_points[mask,2].min());back=float(palm[:,2].max())
                if iteration==0:
                    old_gap=front-back
                    desired_gap=old_gap*(1-contact_weight)+fold_gap(at)*contact_weight
                shift=front-desired_gap-back
                # Receding fold blends to the original trajectory; do not
                # leave a permanent chest correction after hands release.
                shift=float(np.clip(shift,-.12,.12))
                goal=w[hand,:3,3]+basis@np.array([0,0,shift])
                stable_chain(rig,t,q,[n[b+'_'+s] for b in ('upperarm','lowerarm','hand')],goal,elbow_pole,state)
            p.set_world_rotation(rig,t,q,hand,target)
            if weight>.99 and i%6==0:
                final_world,_=p.m.fk(rig,t,q);final_palm=(p.skin_vertices(palms[s],final_world)-center)@basis
                records.append(dict(time=at,side=s,old_gap_m=old_gap,desired_gap_m=fold_gap(at),achieved_gap_m=front-float(final_palm[:,2].max()),wrist_shift_m=float(np.linalg.norm(goal-original_hand))))
    return records

def build_fold_revision():
    OUT.mkdir(exist_ok=False)
    source=OUT.with_name('CANDIDATE_V6')
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(569)/60
    tracks=glb_tracks(source/'queen_repaired.glb');ts,qs=read_pose(rig,tracks,times)
    opening=source/'queen_repaired.glb'
    before_t=ts.copy();before_q=qs.copy()
    clock_receipt=json.loads((source/'motion_recipe.json').read_text())['source_clock']
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig)
    fold_receipt=contact_fold(rig,ts,qs,surface,n)
    feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    if not np.array_equal(ts,before_t) or not np.array_equal(qs[180:],before_q[180:]):
        raise ValueError('HAND_REVISION_CHANGED_WALK_OR_TRANSLATIONS')
    actor_path=export(p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(actor_path),glb_sha256=p.m.digest(actor_path))
    p.save(OUT/'queen_fixture.json',actor)
    build_city(OUT/'queen_fixture.json',OUT/'CITY',True,Path('_work/queen_promo_20261015/city/modern_facade_compact.glb'),True)
    placement=np.asarray(actor['transform']).reshape(4,4,order='F')
    keys=[];floor=[];root=[]
    for at,t,q in zip(times,ts,qs):
        w,_=p.m.fk(rig,t,q);pos=w[n['root'],:3,3];root.append(pos.tolist())
        pose=review_camera(float(at),pos)
        keys.append([float(at),*pose.tolist()])
        floor.append([skin_floor_clearance(feet[s],w,placement,-.005) for s in ('l','r')])
    p.save(OUT/'camera_review.json',dict(schema='solum.vfx-presentation-poses/v1',keys=keys,
        authority='OBSERVED_REFERENCE_SHOT_TIMES_AUTHORED_FRAMING_NOT_CALIBRATED_CAMERA'))
    angles=np.degrees(2*np.arccos(np.clip(np.abs((qs[1:]*qs[:-1]).sum(2)),0,1)))
    baseline=np.degrees(2*np.arccos(np.clip(np.abs((before_q[1:]*before_q[:-1]).sum(2)),0,1)))
    receipt=dict(source=str(source),opening=str(opening),actor_sha256=p.m.digest(actor_path),
        samples=len(times),duration=times[-1],period=1.65,previous_preview_period=clock_receipt['shared_stride_seconds'],
        source_clock=clock_receipt,
        seam_right_calf_old_degrees=float(baseline[179,n['calf_r']]),
        seam_right_calf_new_degrees=float(angles[179,n['calf_r']]),
        seam_max_right_calf_step_2_8_3_2=float(angles[168:192,n['calf_r']].max()),
        foot_floor_min_m=np.min(floor,axis=0).tolist(),
        locomotion_retimed_on_common_clock=True,opening_translations_before2_exactly_preserved=True,
        scene='Real source facade closure compacted without decimation; traffic signal/crosswalk removed; car parked beside curb in background',
        status='REQUIRES_CONTINUOUS_NATIVE_AB_AND_USER_VISUAL_VERDICT')
    p.save(OUT/'motion_recipe.json',receipt)
    p.save(OUT/'floor_audit.json',dict(times=times.tolist(),foot_min_clearance_m=floor,root_world=root))
    p.save(OUT/'fold_contact_audit.json',dict(samples=fold_receipt,authority='ACTUAL_WHOLE_HAND_AND_CHEST_SKIN_PLANES_NOT_WRIST_DISTANCE',visual='PENDING',limitations='Conservative whole-hand/chest depth planes, not full triangle collision proof or whole-palm surface adhesion'))
    print(json.dumps(receipt,indent=2),flush=True)

def build():
    """V8: one continuous arm cycle, no stacked passing/IK controllers."""
    OUT.mkdir(exist_ok=False);source=OUT.with_name('CANDIDATE_V7')
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(source/'queen_repaired.glb')
    times=tracks[('root','rotation')][0].astype(float)
    if any(not np.array_equal(track[0],times) for track in tracks.values()):raise ValueError('ARM_REVISION_SHARED_SAMPLE_CLOCK')
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float)
    qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float)
    before=qs.copy();bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    endpoints=json.loads((p.DEST/'USER_MANUAL_ARMS_V5/receipt.json').read_text())['endpoints']
    front=np.array(endpoints['l'][0]);back=np.array(endpoints['r'][0])
    arm_ids=[n[b+'_'+s] for s in ('l','r') for b in ('upperarm','lowerarm')]
    hand_ids=[i for name,i in n.items() if name.startswith(('upperarm_','lowerarm_','hand_','thumb_','index_','middle_','ring_','pinky_'))]
    # Hold the clavicle pose while hands are pressed, not an independent
    # repeated shrug. Torso breathing and all leg/root motion remain intact.
    for i,at in enumerate(times):
        weight=float(p.ease((at-1.)/.2))*(1-float(p.ease((at-2.3)/.25)))
        if weight:
            for side in ('l','r'):
                k=n['clavicle_'+side];qs[i,k]=slerp(qs[i,k],before[90,k],weight)
    for i in range(180,len(times)):
        t,q=ts[i],qs[i];at=float(times[i])
        for side in ('l','r'):
            upper=n['upperarm_'+side];lower=n['lowerarm_'+side];hand=n['hand_'+side]
            q[[upper,lower,hand]]=bq[[upper,lower,hand]]
            w,_=p.m.fk(rig,t,q);basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
            swing=float(np.cos(2*np.pi*(at-3.05)/1.65+(np.pi if side=='r' else 0)))
            a,b=walk_directions(swing,side,front,back)
            p.set_world_rotation(rig,t,q,upper,p.m.arc(w[lower,:3,3]-w[upper,:3,3],basis@a)@w[upper,:3,:3])
            w,_=p.m.fk(rig,t,q)
            p.set_world_rotation(rig,t,q,lower,p.m.arc(w[hand,:3,3]-w[lower,:3,3],basis@b)@w[lower,:3,:3])
    # One handoff: held chest pose -> first full swing. The old sequence
    # dropped the wrist ~38cm then raised it again around2.8s.
    start=153;end=183;held=qs[start].copy();walking=qs[end].copy()
    for i in range(start,end+1):
        u=float(p.ease((i-start)/(end-start)))
        for k in hand_ids:qs[i,k]=slerp(held[k],walking[k],u)
    # Mild whole-clip, symmetric fit removes residual rig-space noise, never
    # a causal low-pass that makes the hands chase a delayed target.
    for k in arm_ids:
        filtered=symmetric_quaternions(qs[:,k])
        for i in range(start,len(times)):
            weight=float(p.ease((float(times[i])-2.55)/.15))
            qs[i,k]=slerp(qs[i,k],filtered[i],weight)
    # Leave the chest outward before rotating into the first swing. Direct
    # quaternion blending otherwise briefly sweeps the glove through it.
    from queen_motion_walk import chain_swing
    for i in range(start+1,end):
        u=float(p.ease((i-start)/(end-start)));amount=.04*4*u*(1-u)
        t,q=ts[i],qs[i]
        for side in ('l','r'):
            ids=[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')]
            w,_=p.m.fk(rig,t,q);basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
            rotation=w[ids[2],:3,:3].copy()
            chain_swing(rig,t,q,ids,w[ids[2],:3,3]+basis@np.array([0,0,-amount]),w[ids[1],:3,3])
            p.set_world_rotation(rig,t,q,ids[2],rotation)
    # First tested 3deg outward whole-arm transport cleared all16 problem
    # samples on the actual skin. Rotate rigidly around the shoulder: keeps
    # elbow bend, sagittal phase and forward/back trajectory unchanged.
    for i in range(start+1,len(times)):
        t,q=ts[i],qs[i];weight=float(p.ease((float(times[i])-2.55)/.5))
        w,_=p.m.fk(rig,t,q);basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for side in ('l','r'):
            w,_=p.m.fk(rig,t,q);angle=np.radians(3)*(-1 if side=='l' else 1)*weight;c,s=np.cos(angle),np.sin(angle)
            turn=basis@np.array([[c,-s,0],[s,c,0],[0,0,1]])@basis.T
            k=n['upperarm_'+side];p.set_world_rotation(rig,t,q,k,turn@w[k,:3,:3])
    allowed=set(hand_ids+[n['clavicle_l'],n['clavicle_r']]);other=[i for i in range(len(n)) if i not in allowed]
    if not np.array_equal(qs[:,other],before[:,other]):raise ValueError('ARM_REVISION_CHANGED_NONARM_BONES')
    if not np.array_equal(qs[:60],before[:60]):raise ValueError('ARM_REVISION_CHANGED_INITIAL_TURN')
    path=export(p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path));p.save(OUT/'queen_fixture.json',actor)
    build_city(OUT/'queen_fixture.json',OUT/'CITY',True,Path('_work/queen_promo_20261015/city/modern_facade_compact.glb'),True)
    floor=json.loads((source/'floor_audit.json').read_text());p.save(OUT/'floor_audit.json',floor)
    p.save(OUT/'camera_review.json',dict(schema='solum.vfx-presentation-poses/v1',keys=[[at,*review_camera(at,pos).tolist()] for at,pos in zip(floor['times'],floor['root_world'])],authority='ORIGINAL_SHOTS_AUTHORED_HANDHELD_ARCS_FEET_AND_REAR_NOT_CALIBRATED_RECONSTRUCTION'))
    def stats(q):
        q=q/np.linalg.norm(q,axis=1)[:,None];step=np.degrees(2*np.arccos(np.clip(np.abs((q[1:]*q[:-1]).sum(1)),0,1)))
        return dict(max_step_deg=float(step.max()),max_delta_step_deg=float(np.abs(np.diff(step)).max()))
    result=dict(source=str(source),actor_sha256=p.m.digest(path),period=1.65,
        source_clock=json.loads((source/'motion_recipe.json').read_text())['source_clock'],
        changes='One analytic source-endpoint arm cycle; back elbow15deg; front93deg; direct2.55..3.05handoff; mildzero-phasefit; heldclaviclesstable; feet+reararc camera',
        nonarm_rotations_exactly_preserved=True,all_translations_exactly_preserved=True,
        angular_metrics={rig['bones'][k]['name']:dict(before=stats(before[198:558,k]),after=stats(qs[198:558,k])) for k in arm_ids},
        chest_gesture='ExistingV7shape retained; userhasNOTacceptedshape; onlyindependentshrugstabilized',
        body_clearance='3deg whole-arm outward rigid transport; actualskin16problem-sample probe0crossings; elbowbend/clockpreserved',
        status='REQUIRES_MESH_AND_NATIVE_AB_USER_REVIEW')
    p.save(OUT/'motion_recipe.json',result);print(json.dumps(result,indent=2),flush=True)

def capture():
    # Full city hit the unchanged600MiB guard around source frame150.
    # Keep exact per-frame poses/clock/content, but bound native lifetime to
    #90frames. This is capture partitioning, not dropped/interpolated frames.
    rows=[dict(name='SHORT_%02d'%(i+1),start=start/60,frames=min(90,568-start)) for i,start in enumerate(range(0,568,90))]
    p.save(OUT/'capture_plan.json',dict(windows=rows,environment='city-day',camera_sha256=p.m.digest(OUT/'camera_review.json')))
    # Inspect the newly corrected held palms first; join order stays temporal.
    for row in rows[1:2]+rows[:1]+rows[2:]:
        dest=OUT/row['name']
        if dest.exists():
            validate_receipts(json.loads((dest/'process_exit_receipt.json').read_text()),json.loads((dest/'recorded_render_receipt.json').read_text()),row['frames'])
        else:render(OUT/'CITY/scene_fixture.json',OUT/'camera_review.json',dest,row['frames'],row['start'],100,False,45,-.16,'city-day',560)
        print('WALK_WINDOW_COMPLETE='+row['name'],flush=True)
    join_video(OUT,'01_TURN_WALK.mp4')

def camera():
    if (OUT/'capture_plan.json').exists():raise ValueError('CAMERA_REFRESH_AFTER_CAPTURE_FORBIDDEN')
    floor=json.loads((OUT/'floor_audit.json').read_text())
    keys=[[at,*review_camera(at,pos).tolist()] for at,pos in zip(floor['times'],floor['root_world'])]
    p.save(OUT/'camera_review.json',dict(schema='solum.vfx-presentation-poses/v1',keys=keys,authority='REFERENCE_SHOT_TIMES_AUTHORED_CAMERA_C1_ZOOM_AND_CONTINUOUS_TURN_SEAM'))

def compare():
    source=p.T.parent/'SOLUM_CAMERA_PREVIS/REFERENCE_FULL_ORIGINAL.mp4'
    # Native recorded-source first sample is1/60, not0. Align A to that
    # physical sample clock instead of hiding a one-frame comparison offset.
    graph="[0:v]trim=start=0.016666667:duration=9.466666667,setpts=PTS-STARTPTS,fps=60,scale=576:1024,drawtext=text='REFERENCE':x=16:y=16:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.6[a];[1:v]setpts=PTS-STARTPTS,scale=576:1024,drawtext=text='SOLUM':x=16:y=16:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.6[b];[a][b]hstack=inputs=2,setpts=PTS+1/(60*TB),drawtext=text='t=%{pts\\:flt}s':x=(w-tw)/2:y=h-46:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.65,setpts=PTS-STARTPTS[v];[0:a]atrim=start=0.016666667:duration=9.466666667,asetpts=PTS-STARTPTS[audio]"
    subprocess.run(['ffmpeg','-v','error','-n','-threads','1','-filter_complex_threads','1','-i',str(source),'-i',str(OUT/'01_TURN_WALK.mp4'),'-filter_complex',graph,'-map','[v]','-map','[audio]','-t','9.466666667','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-c:a','aac','-movflags','+faststart',str(OUT/'02_REFERENCE_AB.mp4')],check=True)

def contacts():
    """Independently re-read the exported skin at actual heel landings."""
    rig=json.loads((p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    surface=load_skin_surface(p.m.SOURCE/'queen_trial.glb',rig)
    rest,_=p.m.fk(rig,np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]),np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]))
    placement=np.asarray(json.loads((OUT/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    tracks=glb_tracks(OUT/'queen_repaired.glb');rows=[]
    for s in ('l','r'):
        foot=skin_region(surface,[n['foot_'+s],n['ball_'+s]]);v=p.skin_vertices(foot,rest)
        low=v[:,1]<=np.quantile(v[:,1],.12)
        parts={}
        for name,mask in [('heel',low&(v[:,2]>=np.quantile(v[low,2],.75))),('toe',low&(v[:,2]<=np.quantile(v[low,2],.25)))]:
            parts[name]=(foot[0][mask],foot[1][mask],foot[2][mask],foot[3])
        for swing in p.gait_plan()['swings'][s][:3]:
            landing=3.05+(3+swing[1]-3.51)*1.5
            times=landing+np.array([0,.05,.10,.15,.20])*1.5
            ts,qs=read_pose(rig,tracks,times);heights=[]
            for t,q in zip(ts,qs):
                w,_=p.m.fk(rig,t,q)
                heights.append({name:skin_floor_clearance(part,w,placement,-.005) for name,part in parts.items()})
            diff=[h['toe']-h['heel'] for h in heights]
            rows.append(dict(side=s,landing=landing,heights_m=heights,toe_minus_heel_m=diff,
                toe_raised_then_lowered=bool(diff[0]>.015 and abs(diff[-1])<.012 and diff[0]>diff[-1]+.015)))
    result=dict(authority='EXPORTED_GLB_ACTUAL_SKIN_HEEL_AND_TOE_SUBREGIONS',rows=rows,
        tested_landings=len(rows),passed=sum(row['toe_raised_then_lowered'] for row in rows),
        limitation='Six sampled early landings; not a guarantee for every sole vertex/contact/time')
    p.save(OUT/'heel_toe_audit.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','capture','compare','contacts','camera']);args=parser.parse_args()
    {'build':build,'capture':capture,'compare':compare,'contacts':contacts,'camera':camera}[args.action]()
