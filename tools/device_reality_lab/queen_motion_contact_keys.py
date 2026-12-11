"""Source-guided contact-key reconstruction; no sinusoidal gait or new runtime.

Footstep timing/positions are explicit authored input, never called ML capture.
Existing torso curves remain; legs are solved around fixed world support goals.
"""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose,stable_chain,export,audit
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance,support_height_drop
from queen_motion_skeleton_video import glb_tracks
from queen_motion_gait_frame_probe import temporal_fit
from queen_motion_foot_roll import phase as roll_phase,rotation as roll_rotation,ankle_offset,align_heading
import queen_motion_reference_arms as reference_arms


def ease(u):
    u=np.clip(u,0,1);return u*u*u*(10+u*(-15+6*u))


def validate_plan(plan):
    if plan.get('schema')!='solum.offline-source-guided-footsteps/v1':raise ValueError('CONTACT_PLAN_SCHEMA')
    if not .1<=plan['speed']<=.7 or not 0<plan['swing_height']<.15 or not .1<=plan['duration']<=6.5:
        raise ValueError('CONTACT_PLAN_BOUND')
    if plan.get('arm_mode') not in (None,'SOURCE_CENTERED_CONTACT_COUPLED'):
        raise ValueError('UNSUPPORTED_ARM_MODE')
    for value in plan.get('arm_clearance_extra_m',{}).values():
        if not np.isfinite(value) or not 0<=value<=.15:raise ValueError('ARM_CLEARANCE_BOUND')
    if not .3<=plan.get('arm_swing_gain',.55)<=1.2:raise ValueError('ARM_SWING_GAIN_BOUND')
    if not .2<=plan.get('arm_swing_limit',.32)<=.55:raise ValueError('ARM_SWING_LIMIT_BOUND')
    if plan.get('arm_reference') and not plan.get('body_cycle'):raise ValueError('ARM_REFERENCE_REQUIRES_CYCLE')
    for side in ('l','r'):
        if np.asarray(plan['initial'][side]).shape!=(2,):raise ValueError('INITIAL_FOOT_SHAPE')
        end=-1.
        for row in plan['swings'][side]:
            if len(row)!=4 or not np.isfinite(row).all() or row[0]<end or row[1]<=row[0]:
                raise ValueError('FOOT_PHASE_ORDER')
            end=row[1]


def goal(at,side,plan):
    anchor=np.array(plan['initial'][side],float)
    for start,end,x,z in plan['swings'][side]:
        finish=np.array([x,z])
        if at<start:return np.array([anchor[0],0.,anchor[1]]),True
        if at<end:
            u=(at-start)/(end-start);v=ease(u)
            value=anchor*(1-v)+finish*v
            # Two smooth half arcs, zero height/velocity at landing and liftoff.
            bump=16*u*u*(1-u)*(1-u)
            value[0]+=(1 if side=='r' else -1)*plan['lateral_pass']*bump
            return np.array([value[0],plan['swing_height']*bump,value[1]]),False
        anchor=finish
    return np.array([anchor[0],0.,anchor[1]]),True


def periodic_samples(values,strength=4.):
    """Closed, low-noise authoring cycle; not a new captured motion claim."""
    n=len(values);d=np.roll(np.eye(n),1,axis=0)-2*np.eye(n)+np.roll(np.eye(n),-1,axis=0)
    return np.linalg.solve(np.eye(n)+strength*d.T@d,np.asarray(values).reshape(n,-1)).reshape(np.shape(values))


def cyclic_body(rig,tracks,times,cycle):
    start,period=cycle
    if not np.isfinite(cycle).all() or not .5<=period<=2:raise ValueError('BODY_CYCLE_BOUND')
    count=round(period*60)
    bt,bq=read_pose(rig,tracks,start+np.arange(count)*period/count)
    for j in range(1,count):
        flip=np.sum(bq[j-1]*bq[j],axis=1)<0;bq[j,flip]*=-1
    bt=periodic_samples(bt);bq=periodic_samples(bq);bq/=np.linalg.norm(bq,axis=2,keepdims=True)
    phase=np.mod(times,period)*count/period;index=np.floor(phase).astype(int);u=(phase-index)[:,None,None]
    ts=bt[index]*(1-u)+bt[(index+1)%count]*u
    qs=bq[index]*(1-u)+bq[(index+1)%count]*u;qs/=np.linalg.norm(qs,axis=2,keepdims=True)
    return ts,qs


def build(source,neutral,plan_file,out):
    out.mkdir(parents=True,exist_ok=False)
    plan=json.loads(plan_file.read_text())
    validate_plan(plan)
    data=json.loads((m.SOURCE/'queen_animation.json').read_text());rig=data['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(round(plan['duration']*60)+1)/60
    ts,qs=(cyclic_body(rig,glb_tracks(source),times,plan['body_cycle']) if plan.get('body_cycle') else
           read_pose(rig,glb_tracks(source),times))
    main_arms=reference_arms.load(Path(plan['arm_reference'])) if plan.get('arm_reference') else None
    arm_cycle=None
    if main_arms:
        arm_cycle={s:periodic_samples(v) for s,v in main_arms[1].items()}
    nt,nq=read_pose(rig,glb_tracks(neutral),[1.5]);nw,_=m.fk(rig,nt[0],nq[0])
    for s,degrees in plan.get('foot_heading_degrees',{}).items():
        if s not in ('l','r') or abs(degrees)>30:raise ValueError('FOOT_HEADING_BOUND')
        direction=nw[n['ball_'+s],:3,3]-nw[n['foot_'+s],:3,3]
        frame=align_heading(nw[n['foot_'+s],:3,:3],direction,degrees)
        nq[0,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(nw[n['calf_'+s],:3,:3],frame))
        nw,_=m.fk(rig,nt[0],nq[0])
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    sole_rot={s:nw[n['foot_'+s],:3,:3] for s in feet}
    ankle_ground={s:float(nw[n['foot_'+s],1,3]-skin_floor_clearance(feet[s],nw,placement)+.001) for s in feet}
    baseworld=np.array([m.fk(rig,t,q)[0] for t,q in zip(ts,qs)])
    print('CONTACT_BUILD_BASE_POSES='+str(len(times)),file=sys.stderr,flush=True)
    arm_center={}
    for s in feet:
        arm_center[s]=np.median(baseworld[:,n['hand_'+s],:3,3]-baseworld[:,n['upperarm_'+s],:3,3],axis=0)
    root=np.zeros((len(times),3));root[:,2]=-plan['speed']*times
    goals={s:[] for s in feet};stance={s:[] for s in feet}
    for at in times:
        for s in feet:
            g,on=goal(at,s,plan);g[1]+=ankle_ground[s];goals[s].append(g);stance[s].append(on)
    goals={s:np.array(v) for s,v in goals.items()}
    rotations={s:[] for s in feet};bindings=[[] for _ in times]
    rolled=bool(plan.get('foot_roll',False))
    for s in feet:
        fp,fj,fw,inv=feet[s];pal=nw@inv
        vertices=sum(np.einsum('nij,nj->ni',pal[fj[:,slot],:3,:],fp)*fw[:,slot,None] for slot in range(4))
        low=vertices[vertices[:,1]<vertices[:,1].min()+.008]
        z0,z1=np.quantile(low[:,2],[.05,.95])
        ankle=nw[n['foot_'+s],:3,3]
        toe=np.array([np.median(low[low[:,2]<=z0,0])-ankle[0],low[:,1].min()-ankle[1],z0-ankle[2]])
        heel=np.array([np.median(low[low[:,2]>=z1,0])-ankle[0],low[:,1].min()-ankle[1],z1-ankle[2]])
        for i,at in enumerate(times):
            angle,blend,on=roll_phase(at,plan['swings'][s]) if rolled else (0.,1.,stance[s][i])
            pivot=toe*(1-blend)+heel*blend
            neutral_goal=goals[s][i].copy()
            goals[s][i]+=ankle_offset(angle,pivot)
            rotations[s].append(roll_rotation(angle)@sole_rot[s])
            if on:
                bindings[i].append(dict(side=s,role='HEEL' if blend>.5 else 'TOE',
                    local_point=np.linalg.solve(sole_rot[s],pivot).tolist(),
                    world_target=(neutral_goal+pivot).tolist()))
    # Weight shift toward the support foot, as a whole-track target.
    shift=[]
    for i in range(len(times)):
        support=[goals[s][i,0] for s in feet if stance[s][i]]
        shift.append(np.mean(support)*.65 if support else 0.)
    root[:,0]=temporal_fit(np.array(shift)[:,None,None],80.)[:,0,0]
    pelvis_drop=[]
    for i in range(len(times)):
        drop=0.
        for s in feet:
            hip=baseworld[i,n['thigh_'+s],:3,3]+root[i]
            length=np.linalg.norm(baseworld[i,n['calf_'+s],:3,3]-baseworld[i,n['thigh_'+s],:3,3])+np.linalg.norm(baseworld[i,n['foot_'+s],:3,3]-baseworld[i,n['calf_'+s],:3,3])
            drop=max(drop,support_height_drop(hip,goals[s][i],length*.985))
        pelvis_drop.append(min(drop,.12))
    pelvis_drop=temporal_fit(np.array(pelvis_drop)[:,None,None],20.)[:,0,0]
    state={};residuals=[];contacts=[]
    for i,at in enumerate(times):
        if i%120==0:print('CONTACT_SOLVE_FRAME='+str(i)+'/'+str(len(times)),file=sys.stderr,flush=True)
        w,parent=m.fk(rig,ts[i],qs[i]);ts[i,n['root']]+=np.linalg.solve(parent[:3,:3],root[i])
        w,parent=m.fk(rig,ts[i],qs[i])
        p=rig['bones'][n['pelvis']]['parent_joint_index']
        ts[i,n['pelvis']]+=np.linalg.solve(w[p,:3,:3],np.array([0,-pelvis_drop[i],0]))
        for s in feet:
            # Replace unreliable axial leg state with accepted neutral rig axes.
            for prefix in ('thigh','calf','foot','ball'):qs[i,n[prefix+'_'+s]]=nq[0,n[prefix+'_'+s]]
            w,_=m.fk(rig,ts[i],qs[i]);hip=w[n['thigh_'+s],:3,3]
            pole=hip+np.array([-.20 if s=='l' else .20,-.35,-.25])
            w,r=stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('thigh','calf','foot')],goals[s][i],pole,state)
            qs[i,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],rotations[s][i]))
            residuals.append(r['actual_endpoint_error_m'])
        for s in feet:
            # Keep observed arm swing, ensure elbow/hand clear the actual torso.
            old=baseworld[i];hand=old[n['hand_'+s],:3,3]+root[i]+[0,-pelvis_drop[i],0]
            pole=old[n['lowerarm_'+s],:3,3]+root[i]+[0,-pelvis_drop[i],0]
            mid=(old[n['thigh_l'],0,3]+old[n['thigh_r'],0,3])*.5+root[i,0]
            if plan.get('arm_mode')=='SOURCE_CENTERED_CONTACT_COUPLED':
                for prefix in ('upperarm','lowerarm','hand'):
                    qs[i,n[prefix+'_'+s]]=rig['bones'][n[prefix+'_'+s]]['local_bind_trs']['rotation_xyzw']
                current,_=m.fk(rig,ts[i],qs[i]);sh=current[n['upperarm_'+s],:3,3]
                length=np.linalg.norm(current[n['lowerarm_'+s],:3,3]-sh)+np.linalg.norm(current[n['hand_'+s],:3,3]-current[n['lowerarm_'+s],:3,3])
                observed=(old[n['hand_'+s],:3,3]-old[n['upperarm_'+s],:3,3])-arm_center[s]
                if arm_cycle:
                    values=arm_cycle[s];phase=(at%plan['body_cycle'][1])/plan['body_cycle'][1]*len(values)
                    j=int(phase);u=phase-j
                    local=values[j,1]*(1-u)+values[(j+1)%len(values),1]*u-values[:,1].mean(axis=0)
                    observed=local*length
                opposite='r' if s=='l' else 'l'
                hip=(current[n['thigh_l'],:3,3]+current[n['thigh_r'],:3,3])*.5
                limit=plan.get('arm_swing_limit',.32)*length
                dz=float(np.clip(.35*observed[2]+plan.get('arm_swing_gain',.55)*(goals[opposite][i,2]-hip[2]),-limit,limit))
                x=sh[0]+(-.04 if s=='l' else .04)+.25*observed[0]
                extra=plan.get('arm_clearance_extra_m',{}).get(s,0.)
                x=min(x,mid-.28-extra) if s=='l' else max(x,mid+.28+extra)
                dx=x-sh[0];dy=-np.sqrt(max(.01,(.985*length)**2-dx*dx-dz*dz))
                hand=np.array([x,sh[1]+dy,sh[2]+dz])
                pole=sh+[-.035-extra*.5 if s=='l' else .035+extra*.5,-.25,.06]
            if s=='l':
                hand[0]=min(hand[0],mid-.235);pole[0]=min(pole[0],mid-.255)
            else:
                hand[0]=max(hand[0],mid+.235);pole[0]=max(pole[0],mid+.255)
            stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('upperarm','lowerarm','hand')],hand,pole,state)
        for s in feet:
            for attempt in range(2):
                w,_=m.fk(rig,ts[i],qs[i]);clearance=skin_floor_clearance(feet[s],w,placement)
                if clearance>=-.00001:break
                target=w[n['foot_'+s],:3,3]+[0,-clearance+.001,0]
                pole=w[n['thigh_'+s],:3,3]+[-.20 if s=='l' else .20,-.35,-.25]
                w,_=stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('thigh','calf','foot')],target,pole,state)
                qs[i,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],rotations[s][i]))
    for s in feet:
        mask=np.array(stance[s]);starts=np.where(mask&~np.r_[False,mask[:-1]])[0];ends=np.where(mask&~np.r_[mask[1:],False])[0]
        contacts.extend(dict(side=s,start=float(times[a]),end=float(times[b]),authority=plan['authority']) for a,b in zip(starts,ends))
    target=export(source,out,rig,ts,qs,times)
    et,eq=read_pose(rig,glb_tracks(target),times)
    after=audit(rig,et,eq,times,surface,placement)
    (out/'audit_after.json').write_text(json.dumps(after,indent=2))
    receipt=dict(candidate_sha256=m.digest(target),tool_source_sha256=m.digest(Path(__file__)),
        source_sha256=m.digest(source),plan_sha256=m.digest(plan_file),authority=plan['authority'],
        contact_hypotheses=contacts,max_leg_goal_residual_m=max(residuals),
        support_bindings=bindings if rolled else None,foot_roll_enabled=rolled,
        arm_mode=plan.get('arm_mode','ORIGINAL_RETARGET'),
        arm_reference=plan.get('arm_reference'),body_cycle=plan.get('body_cycle'),
        status='SOURCE_GUIDED_AUTHORED_CANDIDATE_NOT_VISUAL_PASS',
        limitations=['heel/toe roll authored, not measured' if rolled else 'neutral sole baseline; heel/toe roll not authored',
                     'not exact source 3D recovery','capsule and mesh audits required'])
    (out/'repair_receipt.json').write_text(json.dumps(receipt,indent=2))
    indices=sorted(set(list(range(0,len(times),12))+[len(times)-1]))
    for view in ('front','side'):
        keys=[]
        for i in indices:
            x,y,z=(0,1.15,-4.5) if view=='front' else (3.,1.2,-1.2)
            keys.append([float(times[i]),x+float(root[i,0]),y,z+float(root[i,2]),
                         float(root[i,0]),.92,-.2+float(root[i,2]),0,1,0,32])
        (out/('camera_'+view+'.json')).write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':keys}))
    print(json.dumps({k:v for k,v in receipt.items() if k!='support_bindings'},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('neutral',type=Path)
    p.add_argument('plan',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    build(a.source,a.neutral,a.plan,a.output)
