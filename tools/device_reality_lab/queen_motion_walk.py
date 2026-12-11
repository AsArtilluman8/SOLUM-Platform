"""Offline contact-owned locomotion composition, not an ML or engine subsystem.

Original reference owns arm observations/tempo; accepted opening owns the seam.
Hidden leg motion and global trajectory are authored, explicitly NOT captured.
"""
import argparse
import json
import math
from pathlib import Path
import struct
import numpy as np
import queen_motion_pilot as m
from queen_motion_refine import body_frame, two_bone_targets, load_skin_surface, skin_region, skin_floor_clearance, support_height_drop


def ease(x):
    x=float(np.clip(x,0,1))
    return x*x*x*(10+x*(-15+6*x))


def slerp(a,b,u):
    a=m.unit(a);b=m.unit(b);dot=float(a@b)
    if dot<0:b=-b;dot=-dot
    if dot>.9995:return m.unit(a*(1-u)+b*u)
    angle=math.acos(np.clip(dot,-1,1))
    return m.unit((math.sin((1-u)*angle)*a+math.sin(u*angle)*b)/math.sin(angle))


def distance(t,speed,ramp=1.1):
    t=max(0.,float(t))
    if t<ramp:return speed*.5*(t-ramp/math.pi*math.sin(math.pi*t/ramp))
    return speed*(t-ramp*.5)


def foot_target(t,delay,anchor,forward,speed,period,swing,lift):
    """World anchor owns stance; root movement can never drag a planted foot."""
    anchor=np.asarray(anchor,dtype=float);forward=m.unit(forward)
    if t<=delay:return anchor.copy(),True
    local=t-delay;cycle=int(math.floor(local/period));phase=local-cycle*period
    first=.30+speed*delay
    start=0 if cycle==0 else first+(cycle-1)*speed*period
    finish=first+cycle*speed*period
    if phase>=swing:return anchor+forward*finish,True
    u=phase/swing
    result=anchor+forward*(start+(finish-start)*ease(u))
    result[1]+=lift*math.sin(math.pi*u)**2
    return result,False


def stance_epoch(t,delay,period,swing):
    if t<=delay:return 0
    local=t-delay;cycle=int(math.floor(local/period));phase=local-cycle*period
    return cycle+1 if phase>=swing else None


def observed_torso(hip_right,shoulder_right,spine_up):
    """Measured lean/roll in hip coordinates, independent of camera heading."""
    return body_frame(hip_right,[0,1,0]).T@body_frame(shoulder_right,spine_up)


def sample_layer(layer,name,at,fallback):
    values=layer['bone_local_rotation_xyzw'].get(name)
    if values is None:return np.asarray(fallback)
    times=np.asarray(layer['times']);j=int(np.clip(np.searchsorted(times,at),1,len(times)-1))
    u=float(np.clip((at-times[j-1])/(times[j]-times[j-1]),0,1))
    return slerp(values[j-1],values[j],u)


def compose_opening_pose(rig,clip,layer,at):
    tracks={v['bone']:v for v in clip['tracks']};times=np.asarray(clip['times'])
    j=int(np.clip(np.searchsorted(times,at),1,len(times)-1));u=float(np.clip((at-times[j-1])/(times[j]-times[j-1]),0,1))
    ts=[];qs=[];names={b['name']:i for i,b in enumerate(rig['bones'])}
    for b in rig['bones']:
        tr=tracks.get(b['name'])
        t=np.asarray(b['local_bind_trs']['translation_m']);q=b['local_bind_trs']['rotation_xyzw']
        if tr is not None:
            q=slerp(m.track_at(tr['rotation'],j-1),m.track_at(tr['rotation'],j),u)
            t=np.asarray(m.track_at(tr['translation'],j-1))*(1-u)+np.asarray(m.track_at(tr['translation'],j))*u
        qs.append(sample_layer(layer,b['name'],at,q));ts.append(t)
    for name,key in [('root','root_local_translation_m'),('pelvis','pelvis_local_translation_m')]:
        if name in names and layer.get(key) is not None:
            ts[names[name]]=[np.interp(at,layer['times'],np.array(layer[key])[:,c]) for c in range(3)]
    return np.array(ts),np.array(qs)


def chain_swing(rig,t,q,chain,target,pole):
    """Observable bone directions change; unobserved axial roll is transported.
    Unlike forcing an elbow plane onto a straight arm, no guessed 180deg roll.
    """
    w,parent=m.fk(rig,t,q);i,j,k=chain
    elbow,end,receipt=two_bone_targets(w[i,:3,3],w[j,:3,3],w[k,:3,3],target,pole)
    for bone,child,goal in ((i,j,elbow),(j,k,end)):
        rotation=m.arc(w[child,:3,3]-w[bone,:3,3],goal-w[bone,:3,3])@w[bone,:3,:3]
        p=rig['bones'][bone]['parent_joint_index']
        pr=parent[:3,:3] if p is None else w[p,:3,:3]
        q[bone]=m.matrix_quat(np.linalg.solve(pr,rotation));w,parent=m.fk(rig,t,q)
    receipt['actual_endpoint_error_m']=float(np.linalg.norm(w[k,:3,3]-target))
    return w,receipt


def build(opening_path,arms_path,out,duration=9.,period=1.1,speed=.4):
    if not 3.5<=duration<=12 or not .7<=period<=1.8 or not .1<=speed<=.7:raise ValueError('WALK_AUTHORING_BOUND')
    out.mkdir(parents=True,exist_ok=False)
    opening=json.loads(opening_path.read_text());arms=json.loads(arms_path.read_text())
    a=json.loads((m.SOURCE/'queen_animation.json').read_text());rig=a['rig'];bones=rig['bones']
    if opening['rig_sha256']!=a['rig_sha256'] or arms['source_sha256']!=opening['source_sha256']:raise ValueError('WALK_SOURCE_RIG_IDENTITY')
    names={b['name']:i for i,b in enumerate(bones)};tracks={v['bone']:v for v in a['clips'][0]['tracks']}
    times=np.asarray(a['clips'][0]['times']);selected=np.where(times<=duration+1e-6)[0]
    bind_t=np.array([b['local_bind_trs']['translation_m'] for b in bones]);bind_q=np.array([b['local_bind_trs']['rotation_xyzw'] for b in bones])
    def opening_pose(at):
        return compose_opening_pose(rig,a['clips'][0],opening,at)
    seam=3.;t0,q0=opening_pose(opening['times'][-1]);w0,parent=m.fk(rig,t0,q0)
    right=w0[names['thigh_r'],:3,3]-w0[names['thigh_l'],:3,3]
    actor=body_frame(right,[0,1,0]);forward=-actor[:,2]
    placement=np.eye(4);placement[:3,3]=a['preview_transform']['external_translation_m']
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    feet={s:skin_region(surface,[names['foot_'+s],names['ball_'+s]]) for s in ('l','r')}
    anchors={s:w0[names['foot_'+s],:3,3].copy() for s in ('l','r')}
    sole_rot={s:w0[names['foot_'+s],:3,:3].copy() for s in ('l','r')}
    ids={n:i for i,n in enumerate(arms['keypoint_names'])};rows=arms['rows'];obs_times=np.array([r['time'] for r in rows])
    world=m.camera_to_stage(np.array([r['world_landmarks_m'] for r in rows]))
    # Body-relative observations prevent camera heading from rotating the actor.
    arm_targets={s:[] for s in ('l','r')};arm_poles={s:[] for s in ('l','r')};torso=[]
    for row,wp in zip(rows,world):
        basis=body_frame(wp[ids['right_hip']]-wp[ids['left_hip']],[0,1,0])
        hip=(wp[ids['right_hip']]+wp[ids['left_hip']])*.5
        shoulder=(wp[ids['right_shoulder']]+wp[ids['left_shoulder']])*.5
        torso.append(m.matrix_quat(observed_torso(wp[ids['right_hip']]-wp[ids['left_hip']],
            wp[ids['right_shoulder']]-wp[ids['left_shoulder']],shoulder-hip)))
        for s,word in [('l','left'),('r','right')]:
            sh,el,wr=[ids[word+'_'+n] for n in ('shoulder','elbow','wrist')]
            model_length=np.linalg.norm(wp[el]-wp[sh])+np.linalg.norm(wp[wr]-wp[el])
            length=np.linalg.norm(bind_t[names['lowerarm_'+s]])+np.linalg.norm(bind_t[names['hand_'+s]])
            scale=length/model_length
            arm_targets[s].append(basis.T@(wp[wr]-wp[sh])*scale)
            arm_poles[s].append(basis.T@(wp[el]-wp[sh])*scale)
    qout={n:np.array([m.track_at(v['rotation'],k) for k in range(len(times))]) for n,v in tracks.items()}
    for b in bones:qout.setdefault(b['name'],np.tile(b['local_bind_trs']['rotation_xyzw'],(len(times),1)))
    rout=np.array([m.track_at(tracks['root']['translation'],k) for k in range(len(times))]);pout=np.array([m.track_at(tracks['pelvis']['translation'],k) for k in range(len(times))])
    diagnostics=[];last_stance={};max_contact=0.;minimum_floor=1.;camera=[]
    for frame in selected:
        at=float(times[frame])
        if at<=seam+1e-8:
            t,q=opening_pose(min(at,float(opening['times'][-1])));w,parent=m.fk(rig,t,q);offset=np.zeros(3)
        else:
            local=at-seam;t=t0.copy();q=q0.copy();offset=forward*distance(local,speed)
            t[names['root']]+=np.linalg.solve(parent[:3,:3],offset)
            w,parent=m.fk(rig,t,q)
            targets={};contacts={}
            for s,delay in [('r',0.),('l',period/2)]:
                targets[s],contacts[s]=foot_target(local,delay,anchors[s],forward,speed,period,.4*period,.045)
            drop=0.
            for s in ('l','r'):
                i,j,k=[names[n+'_'+s] for n in ('thigh','calf','foot')]
                reach=(np.linalg.norm(bind_t[j])+np.linalg.norm(bind_t[k]))*.995
                drop=max(drop,support_height_drop(w[i,:3,3],targets[s],reach))
            if drop>.14:raise ValueError('WALK_SUPPORT_REQUIRES_EXCESSIVE_CROUCH:'+str((at,drop)))
            t[names['pelvis']]+=np.linalg.solve(w[names['root'],:3,:3],[0,-drop,0])
            w,parent=m.fk(rig,t,q);errors={}
            for s in ('l','r'):
                i,j,k=[names[n+'_'+s] for n in ('thigh','calf','foot')]
                canonical=w[i,:3,3]+forward*.5+actor[:,0]*(.06 if s=='r' else -.06)
                weight=ease(local/.4)
                pole=(w0[j,:3,3]+offset)*(1-weight)+canonical*weight
                w,receipt=chain_swing(rig,t,q,(i,j,k),targets[s],pole)
                q[k]=m.matrix_quat(np.linalg.solve(w[j,:3,:3],sole_rot[s]));w,parent=m.fk(rig,t,q)
                errors[s]=float(np.linalg.norm(w[k,:3,3]-targets[s]))
                if errors[s]>.003:raise ValueError('WALK_ENDPOINT_UNREACHABLE:'+str((at,s,errors[s])))
                if contacts[s]:
                    tag=stance_epoch(local,0 if s=='r' else period/2,period,.4*period)
                    key=(s,tag)
                    if key in last_stance:max_contact=max(max_contact,float(np.linalg.norm(w[k,:3,3]-last_stance[key])))
                    else:last_stance[key]=w[k,:3,3].copy()
            # First source pass follows original motion; later periods reuse it,
            # blending around the loop seam rather than snapping the wrist.
            phase=local%period;source_at=obs_times[0]+phase
            blend=ease(local/.35)
            def torso_at(at):
                j=int(np.clip(np.searchsorted(obs_times,at),1,len(obs_times)-1))
                u=float(np.clip((at-obs_times[j-1])/(obs_times[j]-obs_times[j-1]),0,1))
                return slerp(torso[j-1],torso[j],u)
            tq=torso_at(source_at)
            if phase>period-.2:tq=slerp(tq,torso[0],ease((phase-period+.2)/.2))
            delta=m.quat_matrix(tq)@m.quat_matrix(torso[0]).T
            delta=m.quat_matrix(slerp([0,0,0,1],m.matrix_quat(actor@delta@actor.T),blend))
            spine=names['spine_01'];p=bones[spine]['parent_joint_index']
            q[spine]=m.matrix_quat(np.linalg.solve(w[p,:3,:3],delta@w[spine,:3,:3]))
            w,parent=m.fk(rig,t,q)
            for s in ('l','r'):
                i,j,k=[names[n+'_'+s] for n in ('upperarm','lowerarm','hand')]
                vec=np.array([np.interp(source_at,obs_times,np.array(arm_targets[s])[:,c]) for c in range(3)])
                pole_vec=np.array([np.interp(source_at,obs_times,np.array(arm_poles[s])[:,c]) for c in range(3)])
                if phase>period-.2:
                    mix=ease((phase-period+.2)/.2)
                    vec=vec*(1-mix)+np.array(arm_targets[s][0])*mix
                    pole_vec=pole_vec*(1-mix)+np.array(arm_poles[s][0])*mix
                target=w[k,:3,3]*(1-blend)+(w[i,:3,3]+actor@vec)*blend
                pole=w[j,:3,3]*(1-blend)+(w[i,:3,3]+actor@pole_vec)*blend
                w,receipt=chain_swing(rig,t,q,(i,j,k),target,pole)
            floor=min(skin_floor_clearance(feet[s],w,placement) for s in ('l','r'))
            minimum_floor=min(minimum_floor,floor)
            if floor<-.003:
                (out/'guard_failure.json').write_text(json.dumps(dict(OWNER='OfflineLocomotion',REASON_CODE='SKIN_FLOOR',
                    INPUT_STATE=dict(time=at,drop=drop),EXPECTED='skin floor>=-3mm, planted shoe stable',ACTUAL=dict(floor=floor,
                    original_floor={s:skin_floor_clearance(feet[s],w0,placement) for s in ('l','r')},
                    foot_rotation_error={s:float(np.linalg.norm(w[names['foot_'+s],:3,:3]-sole_rot[s])) for s in ('l','r')},
                    endpoint_errors=errors),ACTION_TAKEN='reject export, preserve source'),indent=2))
                raise ValueError('WALK_SKIN_FLOOR_PENETRATION:'+str((at,floor)))
            diagnostics.append(dict(time=at,contacts=contacts,endpoint_error_m=errors,pelvis_drop_m=drop,floor_clearance_m=floor))
        for b in bones:qout[b['name']][frame]=q[names[b['name']]]
        rout[frame]=t[names['root']];pout[frame]=t[names['pelvis']]
        camera.append([at,*(np.array([0,1.15,-4.5])+offset),*(np.array([0,.92,-.2])+offset),0,1,0,32])
    if max_contact>.001:raise ValueError('WALK_STANCE_DRIFT:'+str(max_contact))
    # Reuse accepted source binary and rig. Only append local animation channels.
    source=opening_path.parent/'queen_pilot.glb'
    with source.open('rb') as f:
        f.read(12);n,_=struct.unpack('<II',f.read(8));doc=json.loads(f.read(n));n,kind=struct.unpack('<II',f.read(8));binary=bytearray(f.read(n))
    original_hash=__import__('hashlib').sha256(binary).hexdigest();original_size=len(binary)
    timing=m.append_accessor(doc,binary,times,'SCALAR');anim={'name':'Queen_Turn_To_Walk','samplers':[],'channels':[]}
    for index,node in enumerate(doc['nodes']):
        name=node.get('name')
        if name not in names:continue
        m.animated_node_trs(node,bones[names[name]])
        for prop,values,kind_ in [('rotation',qout[name],'VEC4')]+([('translation',rout,'VEC3')] if name=='root' else [('translation',pout,'VEC3')] if name=='pelvis' else []):
            si=len(anim['samplers']);anim['samplers'].append({'input':timing,'output':m.append_accessor(doc,binary,values,kind_),'interpolation':'LINEAR'})
            anim['channels'].append({'sampler':si,'target':{'node':index,'path':prop}})
    doc['animations']=[anim];doc['buffers'][0]['byteLength']=len(binary)
    enc=json.dumps(doc,separators=(',',':')).encode();enc+=b' '*((-len(enc))%4)
    target=out/'queen_walk.glb';target.write_bytes(struct.pack('<III',0x46546c67,2,28+len(enc)+len(binary))+struct.pack('<II',len(enc),0x4e4f534a)+enc+struct.pack('<II',len(binary),0x004e4942)+binary)
    fixture=json.loads((m.SOURCE/'queen_fixture.json').read_text());fixture.update(glb=str(target),glb_sha256=m.digest(target))
    (out/'queen_fixture.json').write_text(json.dumps(fixture));scene=json.loads((m.SOURCE/'scene_fixture.json').read_text());scene['child_fixture']=str(out/'queen_fixture.json')
    (out/'scene_fixture.json').write_text(json.dumps(scene));(out/'camera.json').write_text(json.dumps({'schema':'solum.vfx-presentation-poses/v1','keys':camera}))
    report=dict(schema='solum.offline-walk-composition/v1',opening=str(opening_path),original_arm_observations=str(arms_path),
        opening_sha256=m.digest(opening_path),arm_observations_sha256=m.digest(arms_path),
        period_seconds=period,speed_m_s=speed,authority='ORIGINAL_REFERENCE_APPROX_TEMPO; AUTHORED_HIDDEN_LEGS_AND_GLOBAL_TRAJECTORY; NOT_EXACT_MOCAP',
        phase='right step first; source-body-relative arms+torso cycle; axial roll transported',
        seam_time=seam,duration=duration,stance_drift_m=max_contact,min_skin_floor_clearance_m=minimum_floor,
        source_binary_unchanged=__import__('hashlib').sha256(binary[:original_size]).hexdigest()==original_hash,
        glb_sha256=m.digest(target),diagnostics=diagnostics,status='MECHANICAL_ONLY_VISUAL_OPEN',
        remaining='No full clinical joint-limit projection, unobserved twists inferred, static fingers, authored root; not productionfullmovie')
    (out/'walk_receipt.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='diagnostics'}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('opening',type=Path);p.add_argument('arms',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--duration',type=float,default=9.);p.add_argument('--period',type=float,default=1.1);p.add_argument('--speed',type=float,default=.4)
    args=p.parse_args();build(args.opening,args.arms,args.output,args.duration,args.period,args.speed)
