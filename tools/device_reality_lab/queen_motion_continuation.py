"""Offline continuation of two same-rig clips; inputs remain immutable.

Opening is sampled unchanged. Initial stance offsets disappear only during each
foot's first swing, never by dragging a planted foot through a crossfade.
This is an authoring candidate, not a production physics or mocap claim.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose, stable_chain, export
from queen_motion_skeleton_video import glb_tracks
from queen_motion_walk import slerp
from queen_motion_contact_keys import ease
from queen_motion_refine import body_frame
import queen_motion_reference_arms as reference_arms


def reachable_pelvis(hips, targets, lengths, maximum_drop=.22, reach_ratio=.995):
    """Smallest vertical drop admitting a shared sagittal pelvis translation.

    Both chains constrain one pelvis, rather than separately pulling feet away
    from their ground anchors. Returns an explicit failure for incompatible goals.
    """
    def interval(drop):
        low,high=-np.inf,np.inf
        for hip,target,length in zip(hips,targets,lengths):
            delta=target-hip
            remaining=(length*reach_ratio)**2-delta[0]**2-(delta[1]+drop)**2
            if remaining<0:return None
            reach=np.sqrt(remaining)
            low=max(low,delta[2]-reach);high=min(high,delta[2]+reach)
        return (low,high) if low<=high else None
    bounds=interval(0)
    drop=0.
    if bounds is None:
        if interval(maximum_drop) is None:raise ValueError('ENTRY_SUPPORT_GOALS_INCOMPATIBLE')
        low,high=0.,maximum_drop
        for _ in range(32):
            middle=(low+high)/2
            if interval(middle) is None:low=middle
            else:high=middle
        drop=high;bounds=interval(drop)
    return np.array([0.,-drop,np.clip(0.,*bounds)])


def phase_offset(at, interval):
    start, end = interval
    if end <= start:
        raise ValueError('SWING_INTERVAL')
    return 1-float(ease((at-start)/(end-start)))


def clock(at, ramp=.45):
    """C1 start from rest, matching the input clock after a finite ramp."""
    if at < 0 or ramp <= 0:
        raise ValueError('CLOCK_BOUND')
    if at < ramp:
        return at*at/(2*ramp)
    return at-ramp/2


def build(opening, walk, plan_path, out, opening_end=178/60, arm_observations=None):
    if out.exists():
        raise ValueError('OUTPUT_EXISTS')
    plan=json.loads(plan_path.read_text())
    arm_source=reference_arms.load(arm_observations) if arm_observations else None
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    ids={b['name']:i for i,b in enumerate(rig['bones'])}
    ot,wt=glb_tracks(opening),glb_tracks(walk)
    end_t,end_q=read_pose(rig,ot,[opening_end])
    end_w,_=m.fk(rig,end_t[0],end_q[0])
    t0,q0=read_pose(rig,wt,[0]);w0,_=m.fk(rig,t0[0],q0[0])
    offset=end_w[ids['root'],:3,3]-w0[ids['root'],:3,3]
    foot_delta={s:end_w[ids['foot_'+s],:3,3]-(w0[ids['foot_'+s],:3,3]+offset) for s in ('l','r')}
    duration=opening_end+plan['duration']+.45/2
    times=np.arange(int(np.floor(duration*60))+1)/60
    opening_times=times[times<=opening_end+1e-8]
    ts,qs=read_pose(rig,ot,opening_times)
    all_t=list(ts);all_q=list(qs);state={};support=[];pelvis_corrections=[];residuals=[]
    for s in ('l','r'):
        for prefixes in [('thigh','calf','foot'),('upperarm','lowerarm','hand')]:
            chain=tuple(ids[p+'_'+s] for p in prefixes)
            a,b,c=end_w[list(chain),:3,3]
            normal=np.cross(b-a,c-b)
            if np.linalg.norm(normal)>1e-8:state[chain]=normal/np.linalg.norm(normal)
    for absolute in times[len(opening_times):]:
        elapsed=absolute-opening_end;at=clock(elapsed)
        t,q=read_pose(rig,wt,[at]);t=t[0];q=q[0]
        w,parent=m.fk(rig,t,q)
        t[ids['root']]+=np.linalg.solve(parent[:3,:3],offset)
        target_w,_=m.fk(rig,t,q)
        blend=float(ease(elapsed/.55))
        # Pose transition is not allowed to own the foot support targets.
        t=end_t[0]*(1-blend)+t*blend
        q=np.array([slerp(a,b,blend) for a,b in zip(end_q[0],q)])
        goals={s:target_w[ids['foot_'+s],:3,3]+foot_delta[s]*phase_offset(at,plan['swings'][s][0][:2]) for s in ('l','r')}
        current,_=m.fk(rig,t,q)
        hips=[current[ids['thigh_'+s],:3,3] for s in ('l','r')]
        lengths=[sum(np.linalg.norm(current[ids[a+'_'+s],:3,3]-current[ids[b+'_'+s],:3,3]) for a,b in [('thigh','calf'),('calf','foot')]) for s in ('l','r')]
        correction=reachable_pelvis(hips,[goals[s] for s in ('l','r')],lengths,
                                    reach_ratio=.995-.015*float(ease(elapsed/.4)))
        parent_id=rig['bones'][ids['pelvis']]['parent_joint_index']
        t[ids['pelvis']]+=np.linalg.solve(current[parent_id,:3,:3],correction)
        pelvis_corrections.append(correction.tolist())
        frame_support={}
        for s in ('l','r'):
            first=plan['swings'][s][0][:2]
            weight=phase_offset(at,first)
            target=goals[s]
            current,_=m.fk(rig,t,q)
            # Carry the source bend plane rather than inventing a new knee axis.
            intended=target_w[ids['calf_'+s],:3,3]+foot_delta[s]*weight
            pole=end_w[ids['calf_'+s],:3,3]*(1-blend)+intended*blend
            w,ik=stable_chain(rig,t,q,[ids[p+'_'+s] for p in ('thigh','calf','foot')],target,pole,state)
            residuals.append(ik['actual_endpoint_error_m'])
            orientation=slerp(m.matrix_quat(end_w[ids['foot_'+s],:3,:3]),
                              m.matrix_quat(target_w[ids['foot_'+s],:3,:3]),1-weight)
            q[ids['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[ids['calf_'+s],:3,:3],m.quat_matrix(orientation)))
            frame_support[s]={'first_swing_remaining':weight,'target':target.tolist()}
        if arm_source:
            w,_=m.fk(rig,t,q)
            hips=(w[ids['thigh_l'],:3,3]+w[ids['thigh_r'],:3,3])*.5
            shoulders=(w[ids['upperarm_l'],:3,3]+w[ids['upperarm_r'],:3,3])*.5
            basis=body_frame(w[ids['thigh_r'],:3,3]-w[ids['thigh_l'],:3,3],shoulders-hips)
            for s in ('l','r'):
                w,_=m.fk(rig,t,q);sh=w[ids['upperarm_'+s],:3,3]
                chain=[ids[p+'_'+s] for p in ('upperarm','lowerarm','hand')]
                length=sum(np.linalg.norm(w[a,:3,3]-w[b,:3,3]) for a,b in zip(chain[:-1],chain[1:]))
                elbow,hand=reference_arms.sample(arm_source[0],arm_source[1],at,plan['duration'],s)
                target=sh+basis@(hand*length)
                pole=sh+basis@(elbow*length)
                # Reusable costume/body clearance, inherited from accepted walk.
                minimum=.28+plan.get('arm_clearance_extra_m',{}).get(s,0.)
                target[0]=min(target[0],hips[0]-minimum) if s=='l' else max(target[0],hips[0]+minimum)
                pole[0]=min(pole[0],hips[0]-.34) if s=='l' else max(pole[0],hips[0]+.34)
                delta=target-sh
                if np.linalg.norm(delta)>.985*length:target=sh+delta/np.linalg.norm(delta)*.985*length
                target=w[ids['hand_'+s],:3,3]*(1-blend)+target*blend
                pole=w[ids['lowerarm_'+s],:3,3]*(1-blend)+pole*blend
                stable_chain(rig,t,q,chain,target,pole,state)
        all_t.append(t);all_q.append(q);support.append(frame_support)
    out.mkdir(parents=True)
    result=export(opening,out,rig,np.array(all_t),np.array(all_q),times)
    receipt={'status':'DRAFT_REQUIRES_WHOLE_CLIP_AUDIT_AND_DEVICE_REVIEW',
        'opening_sha256':m.digest(opening),'walk_sha256':m.digest(walk),
        'plan_sha256':m.digest(plan_path),'candidate_sha256':m.digest(result),
        'arm_reference':str(arm_observations) if arm_observations else None,
        'arm_reference_sha256':m.digest(arm_observations) if arm_observations else None,
        'arm_reference_valid_rows':arm_source[2] if arm_source else None,
        'arm_timing':'source interval fitted to walk duration; NOT exact human phase' if arm_source else 'arms inherited from walk input; see its recipe receipt',
        'opening_end':opening_end,'duration':float(times[-1]),'samples':len(times),
        'camera_cuts':plan.get('camera_cuts',[3.65,4.45]),
        'opening_samples_preserved':len(opening_times),'first_stance_offsets_m':{s:d.tolist() for s,d in foot_delta.items()},
        'pelvis_corrections':pelvis_corrections,'max_goal_residual_m':max(residuals),
        'limitations':['same rig only','source arm paths use observed depth plus clearance and authored time fit' if arm_source else 'arm preparation owned by walk input',
                       'no collision/contact/visual acceptance yet','not exact recovered human motion'],
        'support_targets':support}
    (out/'continuation_receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps({k:v for k,v in receipt.items() if k not in ('support_targets','pelvis_corrections')},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('opening','walk','plan','output'):p.add_argument(name,type=Path)
    p.add_argument('--arm-observations',type=Path)
    a=p.parse_args();build(a.opening,a.walk,a.plan,a.output,arm_observations=a.arm_observations)
