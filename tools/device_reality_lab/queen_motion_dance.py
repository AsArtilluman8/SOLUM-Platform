"""Source-guided hybrid dance, not exact mocap or a procedural walking cycle.

Observed paired-hand paths + image-relative support motion; fixed world feet.
Explicit authored extensions/lean are recorded, never called captured depth.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose,stable_chain,export,audit
from queen_motion_refine import body_frame,load_skin_surface
from queen_motion_skeleton_video import glb_tracks
from queen_motion_gait_frame_probe import temporal_fit
from queen_motion_contact_keys import ease
from queen_motion_continuation import reachable_pelvis
from queen_motion_continuation_audit import shot_times
from queen_motion_joint_profile import project_pose
import queen_motion_reference_arms as arms


def pingpong(at,half):
    if not np.isfinite(at) or not np.isfinite(half) or half<=0:raise ValueError('DANCE_PHASE')
    return float((1-np.cos(np.pi*at/half))*.5)


def interpolate(values,u):
    x=float(np.clip(u,0,1))*(len(values)-1);i=min(int(x),len(values)-2)
    return values[i]*(1-(x-i))+values[i+1]*(x-i)


def plane_frame(axis,normal):
    axis=m.unit(axis);normal=m.unit(normal-axis*np.dot(normal,axis))
    return np.column_stack((axis,np.cross(normal,axis),normal))


def resolve_arm_roll(rig,t,q,chain,reference,solved):
    """Two vectors determine roll; shortest-arc bone aiming alone does not.

    Use the rest elbow plane and solved elbow plane for both links. Positions
    are unchanged, but axial rotation no longer depends on an antipodal arc.
    """
    a,b,c=chain
    old=np.cross(reference[b,:3,3]-reference[a,:3,3],reference[c,:3,3]-reference[b,:3,3])
    new=np.cross(solved[b,:3,3]-solved[a,:3,3],solved[c,:3,3]-solved[b,:3,3])
    if min(np.linalg.norm(old),np.linalg.norm(new))<1e-8:raise ValueError('DANCE_ARM_PLANE_DEGENERATE')
    for bone,child in ((a,b),(b,c)):
        rotation=plane_frame(solved[child,:3,3]-solved[bone,:3,3],new)@plane_frame(reference[child,:3,3]-reference[bone,:3,3],old).T@reference[bone,:3,:3]
        worlds,_=m.fk(rig,t,q);parent=rig['bones'][bone]['parent_joint_index']
        q[bone]=m.matrix_quat(np.linalg.solve(worlds[parent,:3,:3],rotation))


def body_tracks(path,leg_length,hands=True):
    d=json.loads(path.read_text());rows=d['rows'];n={v:i for i,v in enumerate(d['keypoint_names'])}
    if any('keypoints' not in r for r in rows):raise ValueError('DANCE_SOURCE_MISSING_BODY_POSE')
    image=np.array([r['keypoints'] for r in rows])[:,:,:2]
    scores=np.array([r['keypoint_scores'] for r in rows])
    required=[n[s+'_'+p] for s in ('left','right') for p in ('hip','knee','ankle')]
    valid=scores[:,required].min(axis=1)>=.55
    if valid.sum()<len(rows)*.6:raise ValueError('DANCE_SUPPORT_UNDEROBSERVED')
    points=m.camera_to_stage([r['world_landmarks_m'] for r in rows])
    hip=(image[:,n['left_hip']]+image[:,n['right_hip']])*.5
    foot=(image[:,n['left_ankle']]+image[:,n['right_ankle']])*.5
    length=sum(np.linalg.norm(image[:,n[s+'_'+a]]-image[:,n[s+'_'+b]],axis=1) for s in ('left','right') for a,b in [('hip','knee'),('knee','ankle')])*.5
    if np.any(length<10):raise ValueError('DANCE_SOURCE_SCALE')
    offset=(hip-foot)*leg_length/length[:,None];offset[:,1]*=-1
    for axis in range(2):offset[:,axis]=np.interp(np.arange(len(rows)),np.flatnonzero(valid),offset[valid,axis])
    offset-=np.median(offset,axis=0);offset=temporal_fit(offset[:,None],8.)[:,0]
    coverage={'valid_support_rows':int(valid.sum()),'rows':len(rows),'authority':'relative2Dleg-normalized authoring prior,not recovered metric root'}
    if not hands:return offset,None,None,coverage
    centers=[];separations=[]
    for p in points:
        sh=(p[n['left_shoulder']]+p[n['right_shoulder']])*.5
        h=(p[n['left_hip']]+p[n['right_hip']])*.5
        frame=body_frame(p[n['right_hip']]-p[n['left_hip']],sh-h)
        scale=np.linalg.norm(sh-h)
        centers.append(frame.T@((p[n['left_wrist']]+p[n['right_wrist']])*.5-sh)/scale)
        separations.append(frame.T@(p[n['right_wrist']]-p[n['left_wrist']])/scale)
    return offset,temporal_fit(np.array(centers)[:,None],4.)[:,0],temporal_fit(np.array(separations)[:,None],4.)[:,0],coverage


def build(neutral,front,rear,out):
    if out.exists():raise FileExistsError(out)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    profile=json.loads(Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/MOTION_PILOT_20261014/body_joint_limits_v2.json').read_text())
    nt,nq=read_pose(rig,glb_tracks(neutral),[2.8]);nw,_=m.fk(rig,nt[0],nq[0])
    leg_length=np.mean([sum(np.linalg.norm(nw[n[a+'_'+s],:3,3]-nw[n[b+'_'+s],:3,3]) for a,b in [('thigh','calf'),('calf','foot')]) for s in ('l','r')])
    fhips,center,separation,front_support=body_tracks(front,leg_length);rhips,_,_,rear_support=body_tracks(rear,leg_length,hands=False)
    arm_times,arm_curves,coverage=arms.load(front)
    targets={s:nw[n['foot_'+s],:3,3].copy() for s in ('l','r')}
    feet_center=(targets['l']+targets['r'])*.5
    basehip=nw[n['pelvis'],:3,3];center_shift=np.array([feet_center[0]-basehip[0],-.012,feet_center[2]-basehip[2]])
    torso_length=np.linalg.norm((nw[n['upperarm_l'],:3,3]+nw[n['upperarm_r'],:3,3]-nw[n['thigh_l'],:3,3]-nw[n['thigh_r'],:3,3])*.5)
    times=np.arange(481)/60;ts=[];qs=[];state={};errors=[];arm_errors=[]
    for index,at in enumerate(times):
        if index%120==0:print('DANCE_POSE='+str(index)+'/481',flush=True)
        t=nt[0].copy();q=nq[0].copy();blend=float(ease((at-3.5)/1.0))
        u=pingpong(at,1.1);v=pingpong(max(0,at-3.5),1.4)
        fh=interpolate(fhips,u);rh=interpolate(rhips,v)
        x=float(np.clip(-fh[0]*(1-blend)+rh[0]*blend,-.10,.10))
        y=float(np.clip(fh[1]*(1-blend)+rh[1]*blend,-.055,.025))-.055*blend
        lean=np.radians(18+5*v)*blend
        w,_=m.fk(rig,t,q);parent=rig['bones'][n['pelvis']]['parent_joint_index']
        t[n['pelvis']]+=np.linalg.solve(w[parent,:3,:3],center_shift+[x,y,.12*blend])
        w,_=m.fk(rig,t,q)
        # Hip hinge shares the forward bend with spine, not the floor root.
        r=m.arc([0,1,0],[0,np.cos(lean*.4),-np.sin(lean*.4)])@w[n['pelvis'],:3,:3]
        q[n['pelvis']]=m.matrix_quat(np.linalg.solve(w[parent,:3,:3],r));w,_=m.fk(rig,t,q)
        p=rig['bones'][n['spine_01']]['parent_joint_index']
        r=m.arc([0,1,0],[0,np.cos(lean*.6),-np.sin(lean*.6)])@w[n['spine_01'],:3,:3]
        q[n['spine_01']]=m.matrix_quat(np.linalg.solve(w[p,:3,:3],r))
        projected,_=project_pose(rig,q,profile)
        for name,j in n.items():
            if name.startswith('spine_') and profile['bone_roles'][name]=='ANATOMICAL_JOINT':q[j]=projected[j]
        w,_=m.fk(rig,t,q)
        hips=[w[n['thigh_'+s],:3,3] for s in ('l','r')]
        correction=reachable_pelvis(hips,[targets[s] for s in ('l','r')],[leg_length]*2,reach_ratio=.985)
        t[n['pelvis']]+=np.linalg.solve(w[parent,:3,:3],correction)
        for s in ('l','r'):
            for prefix in ('thigh','calf'):q[n[prefix+'_'+s]]=rig['bones'][n[prefix+'_'+s]]['local_bind_trs']['rotation_xyzw']
            w,_=m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+[-.12 if s=='l' else .12,-.35,-.25]
            w,result=stable_chain(rig,t,q,[n[p+'_'+s] for p in ('thigh','calf','foot')],targets[s],pole,state)
            errors.append(result['actual_endpoint_error_m'])
            q[n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],nw[n['foot_'+s],:3,:3]))
        w,_=m.fk(rig,t,q);sh=(w[n['upperarm_l'],:3,3]+w[n['upperarm_r'],:3,3])*.5
        hp=(w[n['thigh_l'],:3,3]+w[n['thigh_r'],:3,3])*.5
        basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],sh-hp)
        c=interpolate(center,u)*torso_length
        # Small explicit artistic extension to make the shared-hand side sweep readable.
        sweep=.12*(2*u-1);c[0]+=sweep
        sep=interpolate(separation,u)*torso_length
        if np.linalg.norm(sep)<1e-8:sep=np.array([.18,0,0])
        elif np.linalg.norm(sep)<.18:sep=m.unit(sep)*.18
        hand_center=sh+basis@c
        for s,sign in [('l',-1),('r',1)]:
            # Solve from a consistent axial reference, not the settled opening's
            # folded forearms: shortest-arc alignment otherwise retains twist.
            for prefix in ('upperarm','lowerarm'):
                q[n[prefix+'_'+s]]=rig['bones'][n[prefix+'_'+s]]['local_bind_trs']['rotation_xyzw']
            w,_=m.fk(rig,t,q);chain=[n[p+'_'+s] for p in ('upperarm','lowerarm','hand')]
            length=sum(np.linalg.norm(w[a,:3,3]-w[b,:3,3]) for a,b in zip(chain[:-1],chain[1:]))
            sample=arms.sample(arm_times,arm_curves,u,1.,s)
            hand=hand_center+sign*.5*(basis@sep)
            hand[2]=min(hand[2],w[n['spine_03'],2,3]-.35)
            pole=w[chain[0],:3,3]+basis@(sample[0]*length)+[sweep*.5,0,0]
            pole[0]+=sign*.20
            pole[2]=min(pole[2],w[n['spine_03'],2,3]-.28)
            solved,result=stable_chain(rig,t,q,chain,hand,pole,state)
            resolve_arm_roll(rig,t,q,chain,w,solved)
            arm_errors.append(result['actual_endpoint_error_m'])
        ts.append(t);qs.append(q)
    out.mkdir(parents=True);target=export(neutral,out,rig,np.array(ts),np.array(qs),times)
    recipe={'schema':'solum.offline-source-guided-hybrid-dance/v1','duration':8.,'samples':481,
        'candidate_sha256':m.digest(target),'front_sha256':m.digest(front),'rear_sha256':m.digest(rear),
        'authority':'observed paired hand curves+relative image support;authored timing extension/ground anchors/rear lean/lateral hand sweep',
        'source_arm_coverage':coverage,'source_support_coverage':{'front':front_support,'rear':rear_support},
        'max_leg_goal_error_m':max(errors),'max_arm_goal_error_m':max(arm_errors),
        'authored':{'hand_sweep_m':.12,'rear_lean_degrees':[18,23],'rear_lowering_m':.055,'camera_back_cut':4.0},
        'limitations':['not exact 3D or force physics','hidden rear hands inherited from front,not observed','fingers not captured','phase reversal extends available source phrase']}
    (out/'motion_recipe.json').write_text(json.dumps(recipe,indent=2))
    keys=[]
    for start,end,side in [(0,4,-1),(4,8,1)]:
        for at in shot_times(start,end,end<8):keys.append([float(at),float(feet_center[0]),1.15,float(feet_center[2]+side*4.3),float(feet_center[0]),.95,float(feet_center[2]),0,1,0,34])
    (out/'camera_review.json').write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':keys},indent=2))
    et,eq=read_pose(rig,glb_tracks(target),times)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    result=audit(rig,et,eq,times,load_skin_surface(m.SOURCE/'queen_trial.glb',rig),placement)
    (out/'dance_audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(recipe,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('neutral','front','rear','output'):p.add_argument(name,type=Path)
    a=p.parse_args();build(a.neutral,a.front,a.rear,a.output)
