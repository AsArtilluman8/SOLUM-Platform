"""Offline standing-turn polish: fixed support, quiet knees, chest-level gesture.

User authorized revisiting the formerly accepted ending. Original stays intact.
Targets are authored corrections, not newly captured fingers/hidden foot truth.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose,stable_chain,export,audit
from queen_motion_skeleton_video import glb_tracks
from queen_motion_contact_keys import ease
from queen_motion_gait_frame_probe import temporal_fit
from queen_motion_walk import slerp
from queen_motion_continuation import reachable_pelvis
from queen_motion_refine import load_skin_surface,temporal_metrics
from queen_motion_joint_profile import project_pose


def gesture_weight(t):
    return float(ease((t-.75)/.4)*(1-ease((t-2.05)/.55)))


def settle_step(at,side):
    start,end,dx,lift=(.9,1.25,.055,.025) if side=='r' else (1.25,1.55,-.025,.018)
    u=float(np.clip((at-start)/(end-start),0,1))
    return np.array([dx*float(ease(u)),lift*16*u*u*(1-u)*(1-u),0.])


def build(source,out):
    if out.exists():raise FileExistsError(out)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    names={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(179)/60
    profile=json.loads(Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/MOTION_PILOT_20261014/body_joint_limits_v2.json').read_text())
    ts,qs=read_pose(rig,glb_tracks(source),times)
    original=np.array([m.fk(rig,t,q)[0] for t,q in zip(ts,qs)])
    mask=(times>=1.2)&(times<=2.8);planes={}
    for s in ('l','r'):
        a,b,c=[original[mask,names[p+'_'+s],:3,3] for p in ('thigh','calf','foot')]
        plane=np.cross(b-a,c-b).sum(axis=0)
        if np.linalg.norm(plane)<1e-8:raise ValueError('OPENING_KNEE_PLANE_UNDERCONSTRAINED')
        planes[s]=plane/np.linalg.norm(plane)
    # Symmetric offline fit is applied to pelvis only; feet remain world-owned.
    pt=temporal_fit(ts[:,names['pelvis']:names['pelvis']+1],120.)[:,0]
    pq=qs[:,names['pelvis']].copy()
    for i in range(1,len(pq)):
        if pq[i-1]@pq[i]<0:pq[i]*=-1
    pq=temporal_fit(pq[:,None],80.)[:,0];pq/=np.linalg.norm(pq,axis=1,keepdims=True)
    residuals=[];state={}
    for i,at in enumerate(times):
        strength=float(ease((at-1.0)/.3))
        ts[i,names['pelvis']]=ts[i,names['pelvis']]*(1-strength)+pt[i]*strength
        qs[i,names['pelvis']]=slerp(qs[i,names['pelvis']],pq[i],strength)
        bounded,_=project_pose(rig,qs[i],profile)
        for name,index in names.items():
            if name.startswith('spine_') and profile['bone_roles'][name]=='ANATOMICAL_JOINT':qs[i,index]=bounded[index]
        if strength>0 or any(np.linalg.norm(settle_step(at,s))>0 for s in ('l','r')):
            w,_=m.fk(rig,ts[i],qs[i]);hips=[];targets=[];lengths=[]
            for s in ('l','r'):
                a,b,c=[names[p+'_'+s] for p in ('thigh','calf','foot')]
                hips.append(w[a,:3,3]);targets.append(original[i,c,:3,3]+settle_step(at,s))
                lengths.append(np.linalg.norm(w[b,:3,3]-w[a,:3,3])+np.linalg.norm(w[c,:3,3]-w[b,:3,3]))
            correction=reachable_pelvis(hips,targets,lengths,reach_ratio=.9975)
            parent=rig['bones'][names['pelvis']]['parent_joint_index']
            ts[i,names['pelvis']]+=np.linalg.solve(w[parent,:3,:3],correction)
        for s in ('l','r'):
            chain=[names[p+'_'+s] for p in ('thigh','calf','foot')]
            old=original[i];raw=old[chain,:3,3]
            normal=np.cross(raw[1]-raw[0],raw[2]-raw[1])
            if np.linalg.norm(normal)>1e-8:normal/=np.linalg.norm(normal)
            normal=normal*(1-strength)+planes[s]*strength
            if strength>0 or np.linalg.norm(settle_step(at,s))>0:
                for prefix in ('thigh','calf'):
                    k=names[prefix+'_'+s]
                    qs[i,k]=slerp(qs[i,k],rig['bones'][k]['local_bind_trs']['rotation_xyzw'],strength)
                w,_=m.fk(rig,ts[i],qs[i]);hip=w[chain[0],:3,3];target=old[chain[-1],:3,3]+settle_step(at,s)
                pole=(hip+np.cross(target-hip,normal))*(1-strength)+(hip+[-.12 if s=='l' else .12,-.35,-.25])*strength
                state.setdefault(tuple(chain),normal)
                w,r=stable_chain(rig,ts[i],qs[i],chain,target,pole,state)
                qs[i,chain[-1]]=m.matrix_quat(np.linalg.solve(w[chain[1],:3,:3],old[chain[-1],:3,:3]))
                residuals.append(r['actual_endpoint_error_m'])
        weight=gesture_weight(at)
        release=float(ease((at-2.1)/.5))
        for s in ('l','r'):
            if weight<=0 and release<=0:continue
            w,_=m.fk(rig,ts[i],qs[i]);chain=[names[p+'_'+s] for p in ('upperarm','lowerarm','hand')]
            hand=original[i,chain[-1],:3,3]+[0,.14*weight,0]
            pole=original[i,chain[1],:3,3]+[(-.025 if s=='l' else .025)*weight,.07*weight,0]
            if weight>0:
                chest=w[names['spine_03'],:3,3]
                hand[2]=min(hand[2],chest[2]-.28*weight)
                mid=(w[names['thigh_l'],0,3]+w[names['thigh_r'],0,3])*.5
                hand[0]=min(hand[0],mid-.13*weight) if s=='l' else max(hand[0],mid+.13*weight)
                pole[0]=min(pole[0],mid-.30*weight) if s=='l' else max(pole[0],mid+.30*weight)
                pole[2]=min(pole[2],chest[2]-.08*weight)
            if release>0:
                sh=w[chain[0],:3,3];mid=(w[names['thigh_l'],0,3]+w[names['thigh_r'],0,3])*.5
                length=sum(np.linalg.norm(w[a,:3,3]-w[b,:3,3]) for a,b in zip(chain[:-1],chain[1:]))
                x=min(sh[0]-.04,mid-.31) if s=='l' else max(sh[0]+.04,mid+.31)
                dx=x-sh[0];relaxed=np.array([x,sh[1]-np.sqrt(max(.01,(.985*length)**2-dx*dx)),sh[2]])
                relaxed_pole=sh+[-.07 if s=='l' else .07,-.25,.06]
                hand=hand*(1-release)+relaxed*release;pole=pole*(1-release)+relaxed_pole*release
            stable_chain(rig,ts[i],qs[i],chain,hand,pole,state)
    out.mkdir(parents=True);path=export(source,out,rig,ts,qs,times)
    receipt={'source_sha256':m.digest(source),'candidate_sha256':m.digest(path),
        'authority':'AUTHORED_STANDING_KNEE_PLANE_AND_CHEST_GESTURE_POLISH',
        'max_foot_goal_error_m':max(residuals),'gesture_raise_m':.14,
        'settle_steps':'authored lift-and-place R .9..1.25s +55mm,L1.25..1.55s -25mm;not foot sliding/captured truth',
        'status':'CANDIDATE_REQUIRES_EXPORTED_AUDIT_AND_VISUAL_REVIEW'}
    (out/'opening_polish_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))


def audit_result(source,out):
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];names={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(72,179)/60;before_t,before_q=read_pose(rig,glb_tracks(source),times)
    ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times)
    def motion(t,q):
        worlds=np.array([m.fk(rig,a,b)[0] for a,b in zip(t,q)])
        rotations={name:np.array([m.matrix_quat(w[names[name],:3,:3]) for w in worlds]) for name in ('thigh_l','calf_l','thigh_r','calf_r')}
        return temporal_metrics(rotations,worlds[:,names['pelvis'],:3,3],times)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    result={'candidate_sha256':m.digest(out/'queen_repaired.glb'),'before_tail':motion(before_t,before_q),
        'after_tail':motion(ts,qs),'after_skin_profile':audit(rig,ts,qs,times,load_skin_surface(m.SOURCE/'queen_trial.glb',rig),placement)}
    (out/'opening_audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'before':result['before_tail']['joint_angular_velocity'],'after':result['after_tail']['joint_angular_velocity'],
        'floor':result['after_skin_profile']['floor_min_m'],'profile':result['after_skin_profile']['anatomical_profile_violation_counts']},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--audit-only',action='store_true')
    a=p.parse_args();(audit_result if a.audit_only else build)(a.source,a.output)
