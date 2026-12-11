"""Offline body-aware repair and whole-clip audit on actual Queen GLB.

Capsules are conservative diagnostic proxies, NOT triangle self-collision.
Locomotion is explicitly inferred/authored; no recovered metric camera claim.
Original files are immutable. Uses existing FK/IK and Filament fixture path.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import numpy as np
import queen_motion_pilot as m
from queen_motion_skeleton_video import glb_tracks, sample
from queen_motion_gait_frame_probe import temporal_fit
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance,temporal_metrics,two_bone_targets,support_height_drop


def stable_chain(rig,t,q,chain,target,pole,state):
    w,parent=m.fk(rig,t,q);i,j,k=chain;key=tuple(chain)
    elbow,end,receipt=two_bone_targets(w[i,:3,3],w[j,:3,3],w[k,:3,3],target,pole,
        minimum_bend_deg=8.,maximum_plane_step=np.radians(240)/60 if key in state else None,
        previous_plane_normal=state.get(key))
    for bone,child,goal in ((i,j,elbow),(j,k,end)):
        rotation=m.arc(w[child,:3,3]-w[bone,:3,3],goal-w[bone,:3,3])@w[bone,:3,:3]
        p=rig['bones'][bone]['parent_joint_index'];pr=parent[:3,:3] if p is None else w[p,:3,:3]
        q[bone]=m.matrix_quat(np.linalg.solve(pr,rotation));w,parent=m.fk(rig,t,q)
    normal=np.cross(w[j,:3,3]-w[i,:3,3],w[k,:3,3]-w[j,:3,3])
    if np.linalg.norm(normal)>1e-8:state[key]=normal/np.linalg.norm(normal)
    receipt['actual_endpoint_error_m']=float(np.linalg.norm(w[k,:3,3]-target))
    return w,receipt


def closest(a,b,c,d):
    """Closest points on closed segments, including parallel/point segments."""
    u=b-a;v=d-c;w=a-c
    aa=u@u;bb=u@v;cc=v@v;dd=u@w;ee=v@w
    if aa<1e-12 and cc<1e-12:return a,c
    if aa<1e-12:return a,c+np.clip(ee/cc,0,1)*v
    if cc<1e-12:return a+np.clip(-dd/aa,0,1)*u,c
    denom=aa*cc-bb*bb
    s=np.clip((bb*ee-cc*dd)/denom,0,1) if denom>1e-12 else 0.
    t=(bb*s+ee)/cc
    if t<0:t=0.;s=np.clip(-dd/aa,0,1)
    elif t>1:t=1.;s=np.clip((bb-dd)/aa,0,1)
    return a+s*u,c+t*v


def read_pose(rig,tracks,times):
    translations=[];rotations=[]
    for at in times:
        t=[];q=[]
        for b in rig['bones']:
            n=b['name'];bind=b['local_bind_trs']
            t.append(sample(tracks[(n,'translation')],at) if(n,'translation')in tracks else bind['translation_m'])
            q.append(sample(tracks[(n,'rotation')],at,True) if(n,'rotation')in tracks else bind['rotation_xyzw'])
        translations.append(t);rotations.append(q)
    return np.array(translations),np.array(rotations)


def calibrated_radii(surface,rig):
    t=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']])
    q=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);w,_=m.fk(rig,t,q)
    p,j,weights,inv=surface;pal=w@inv
    verts=sum(np.einsum('nij,nj->ni',pal[j[:,slot],:3,:],p)*weights[:,slot,None] for slot in range(4))
    names={b['name']:i for i,b in enumerate(rig['bones'])};radii={'torso':.15}
    for prefix,end in [('thigh','calf'),('calf','foot'),('lowerarm','hand')]:
        for side in ('l','r'):
            ids=[i for i,b in enumerate(rig['bones']) if b['name'].startswith(prefix) and b['name'].endswith('_'+side)]
            selected=(weights*np.isin(j,ids)).sum(axis=1)>.7;v=verts[selected]
            a=w[names[prefix+'_'+side],:3,3];b=w[names[end+'_'+side],:3,3];axis=b-a
            u=(v-a)@axis/(axis@axis);rad=np.linalg.norm(v-a-u[:,None]*axis,axis=1)
            radii[prefix+'_'+side]=float(np.quantile(rad[(u>.15)&(u<.85)],.90))
    return radii


def capsule_rows(w,n,radii=None):
    radii=radii or {}
    legs={}
    for s in ('l','r'):
        legs[s]=[(w[n['thigh_'+s],:3,3],w[n['calf_'+s],:3,3],radii.get('thigh_'+s,.067)),
                 (w[n['calf_'+s],:3,3],w[n['foot_'+s],:3,3],radii.get('calf_'+s,.047))]
    rows=[]
    for j,a in enumerate(legs['l']):
        for k,b in enumerate(legs['r']):
            pa,pb=closest(a[0],a[1],b[0],b[1])
            rows.append(('LEG_'+str(j)+'_'+str(k),float(np.linalg.norm(pa-pb)-a[2]-b[2]),pa,pb))
    a,b=[(w[n['foot_'+s],:3,3],w[n['ball_'+s],:3,3]) for s in ('l','r')]
    pa,pb=closest(a[0],a[1],b[0],b[1])
    rows.append(('FOOT_PAIR',float(np.linalg.norm(pa-pb)-.09),pa,pb))
    trunk=(w[n['pelvis'],:3,3]+[0,.05,0],w[n['spine_05'],:3,3],radii.get('torso',.13))
    for s in ('l','r'):
        for start,end,radius in [('lowerarm','hand',.045),('hand','middle_01',.045)]:
            a=w[n[start+'_'+s],:3,3];b=w[n[end+'_'+s],:3,3]
            pa,pb=closest(a,b,trunk[0],trunk[1])
            rows.append(('ARM_'+s+'_'+start,float(np.linalg.norm(pa-pb)-max(radius,radii.get('lowerarm_'+s,.045))-trunk[2]),pa,pb))
    return rows


def audit(rig,ts,qs,times,surface,placement):
    from queen_motion_joint_profile import project_pose
    profile_path=Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/MOTION_PILOT_20261014/body_joint_limits_v2.json')
    profile=json.loads(profile_path.read_text())
    radii=calibrated_radii(surface,rig)
    n={b['name']:i for i,b in enumerate(rig['bones'])};counts={};worst={};first={};floor=[]
    feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    ankles={s:[] for s in ('l','r')};soles={s:[] for s in ('l','r')}
    observed=['pelvis','spine_03']+[p+'_'+s for s in ('l','r') for p in ('upperarm','lowerarm','hand','thigh','calf','foot','ball')]
    world_rot={name:[] for name in observed};world_root=[]
    limits={}
    for f,(t,q) in enumerate(zip(ts,qs)):
        projected,receipts=project_pose(rig,q,profile)
        for row in receipts:
            qi=n[row['bone']]
            difference=np.degrees(2*np.arccos(np.clip(abs(q[qi]@projected[qi]),-1,1)))
            if difference>.1:
                limits[row['bone']]=limits.get(row['bone'],0)+1
        w,_=m.fk(rig,t,q)
        world_root.append(w[n['root'],:3,3])
        for name in observed:world_rot[name].append(m.matrix_quat(w[n[name],:3,:3]))
        for reason,gap,_,_ in capsule_rows(w,n,radii):
            worst[reason]=min(worst.get(reason,1.),gap)
            if gap<-.005:
                counts[reason]=counts.get(reason,0)+1;first.setdefault(reason,float(times[f]))
        floor.append(skin_floor_clearance(surface,w,placement))
        for s in feet:
            ankles[s].append(w[n['foot_'+s],:3,3]);soles[s].append(skin_floor_clearance(feet[s],w,placement))
    rots={b['name']:qs[:,i] for i,b in enumerate(rig['bones'])}
    motion=temporal_metrics(rots,ts[:,n['root']],times)
    peaks=sorted(motion['joint_angular_velocity'].items(),key=lambda x:x[1]['max_degrees_per_second'],reverse=True)[:12]
    world_motion=temporal_metrics(world_rot,world_root,times)
    world_peaks=sorted(world_motion['joint_angular_velocity'].items(),key=lambda x:x[1]['max_degrees_per_second'],reverse=True)[:12]
    return dict(sample_count=len(times),sample_hz=1/float(np.median(np.diff(times))),
        proxy_penetration_counts=counts,proxy_min_gap_m=worst,first_proxy_overlap_time=first,
        floor_min_m=float(min(floor)),floor_max_m=float(max(floor)),
        root_displacement_local_m=(ts[-1,n['root']]-ts[0,n['root']]).tolist(),
        max_rotation_peaks=world_peaks,local_rotation_peaks=peaks,
        foot_floor_ranges={s:[min(v),max(v)] for s,v in soles.items()},
        anatomical_profile_violation_counts=limits,
        capsule_radius_m=radii,
        authority='ACTUAL_GLB_FK_AND_SKIN_FLOOR; SELF_COLLISION_CAPSULE_PROXIES_NOT_TRIANGLES')


def export(source,out,rig,ts,qs,times):
    with source.open('rb') as f:
        f.read(12);size,kind=struct.unpack('<II',f.read(8));doc=json.loads(f.read(size))
        size,kind=struct.unpack('<II',f.read(8));binary=bytearray(f.read(size))
    original_hash=hashlib.sha256(binary).hexdigest();original_size=len(binary)
    animation=doc['animations'][0];animation['channels']=[];animation['samplers']=[]
    input_id=m.append_accessor(doc,binary,times,'SCALAR')
    nodemap={v['name']:i for i,v in enumerate(doc['nodes'])}
    for i,b in enumerate(rig['bones']):
        ni=nodemap[b['name']];m.animated_node_trs(doc['nodes'][ni],b)
        for path,values,kind in [('rotation',qs[:,i],'VEC4'),('translation',ts[:,i],'VEC3')]:
            if path=='rotation':
                values=values.copy()
                for j in range(1,len(values)):
                    if values[j-1]@values[j]<0:values[j]*=-1
            sid=len(animation['samplers']);aid=m.append_accessor(doc,binary,values,kind)
            animation['samplers'].append({'input':input_id,'output':aid,'interpolation':'LINEAR'})
            animation['channels'].append({'sampler':sid,'target':{'node':ni,'path':path}})
    doc['buffers'][0]['byteLength']=len(binary)
    encoded=json.dumps(doc,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
    target=out/'queen_repaired.glb'
    target.write_bytes(struct.pack('<III',0x46546c67,2,28+len(encoded)+len(binary))+
        struct.pack('<II',len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(binary),0x004e4942)+binary)
    assert hashlib.sha256(binary[:original_size]).hexdigest()==original_hash
    fixture=json.loads((m.SOURCE/'queen_fixture.json').read_text());fixture.update(glb=str(target),glb_sha256=m.digest(target))
    (out/'queen_fixture.json').write_text(json.dumps(fixture,indent=2))
    scene=json.loads((m.SOURCE/'scene_fixture.json').read_text());scene['child_fixture']=str(out/'queen_fixture.json')
    (out/'scene_fixture.json').write_text(json.dumps(scene,indent=2))
    return target


def repair(source,neutral,out):
    source_code_sha256=m.digest(Path(__file__))
    out.mkdir(parents=True,exist_ok=False)
    data=json.loads((m.SOURCE/'queen_animation.json').read_text());rig=data['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(149)/60
    ts,qs=read_pose(rig,glb_tracks(source),times)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    radii=calibrated_radii(surface,rig)
    before=audit(rig,ts,qs,times,surface,placement)
    (out/'audit_before.json').write_text(json.dumps(before,indent=2))
    # Accepted standing clip supplies a sole frame, not the old rejected gait.
    nt,nq=read_pose(rig,glb_tracks(neutral),[1.5]);nw,_=m.fk(rig,nt[0],nq[0])
    reference={s:nw[n['foot_'+s],:3,:3].copy() for s in ('l','r')}
    feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    baseworld=np.array([m.fk(rig,t,q)[0] for t,q in zip(ts,qs)])
    # Source-derived stance likelihood: lower ankle, not certified contact.
    ankle=np.stack([baseworld[:,n['foot_'+s],:3,3] for s in ('l','r')],axis=1)
    weight=np.exp(-((ankle[:,:,1]-ankle[:,:,1].min(axis=1)[:,None])/.035)**2)
    velocity=np.diff(ankle,axis=0)*60
    # Forward is negative Z in current Queen stage; camera remains unresolved.
    speeds=-np.sum(velocity[:,:,2]*weight[1:],axis=1)/np.sum(weight[1:],axis=1)
    plausible=speeds[(speeds<-.05)&(speeds>-.9)]
    speed=float(np.median(plausible)) if len(plausible) else -.25
    speed=float(np.clip(speed,-.55,-.15))
    root=np.zeros((len(times),3));root[:,2]=speed*times
    # Translate root in parent-local coordinates; keep real source body sway.
    for i in range(len(times)):
        w,parent=m.fk(rig,ts[i],qs[i]);ts[i,n['root']]+=np.linalg.solve(parent[:3,:3],root[i])
    # Targets are solved across the whole sequence before applying FK repairs.
    legtargets={s:ankle[:,j]+root for j,s in enumerate(('l','r'))}
    handtargets={s:baseworld[:,n['hand_'+s],:3,3]+root for s in ('l','r')}
    poles={s:baseworld[:,n['calf_'+s],:3,3]+root for s in ('l','r')}
    handpoles={s:baseworld[:,n['lowerarm_'+s],:3,3]+root for s in ('l','r')}
    # Keep source foot height variation but calibrate neutral soles to actual floor.
    for s in ('l','r'):
        for i in range(len(times)):
            w,parent=m.fk(rig,ts[i],qs[i]);k=n['foot_'+s];j=n['calf_'+s]
            qs[i,k]=m.matrix_quat(np.linalg.solve(w[j,:3,:3],reference[s]));w,_=m.fk(rig,ts[i],qs[i])
            clearance=skin_floor_clearance(feet[s],w,placement)
            legtargets[s][i,1]-=max(clearance-.001,0)*weight[i,0 if s=='l' else 1]
    # Smooth floor correction as a track, not discontinuous per-frame root lifting.
    legtargets={s:temporal_fit(v[:,None,:],8.)[:,0] for s,v in legtargets.items()}
    contact_runs=[]
    for side,s in enumerate(('l','r')):
        mask=(weight[:,side]>.90)&(ankle[:,side,1]<=np.quantile(ankle[:,side,1],.55))
        starts=np.where(mask&~np.r_[False,mask[:-1]])[0];ends=np.where(mask&~np.r_[mask[1:],False])[0]
        for a,b in zip(starts,ends):
            if b-a<7:continue
            # Smooth boundary blend over 4frames; do not snap to an anchor.
            anchor=np.median(legtargets[s][a:min(a+4,b+1)],axis=0)
            for i in range(a,b+1):
                u=np.clip(min((i-a)/4,(b-i)/4),0,1);u=u*u*(3-2*u)
                legtargets[s][i]=legtargets[s][i]*(1-u)+anchor*u
            contact_runs.append(dict(side=s,start=float(times[a]),end=float(times[b]),authority='HEURISTIC_NOT_CAPTURED'))
    # Keep support endpoints while the free leg goes around them. Real mesh
    # thickness is greater than the original skeleton-only proxy assumed.
    for i in range(len(times)):
        mid=(baseworld[i,n['thigh_l'],0,3]+baseworld[i,n['thigh_r'],0,3])*.5
        poles['l'][i,0]=min(poles['l'][i,0],mid-.065)
        poles['r'][i,0]=max(poles['r'][i,0],mid+.065)
    correction_peaks=[];unreachable=[]
    for iteration in range(3):
        state={}
        for i in range(len(times)):
            t,q=ts[i],qs[i]
            w,parent=m.fk(rig,t,q)
            drop=0.
            for s in ('l','r'):
                hip,knee,foot=[n[x+'_'+s] for x in ('thigh','calf','foot')]
                reach=(np.linalg.norm(w[knee,:3,3]-w[hip,:3,3])+np.linalg.norm(w[foot,:3,3]-w[knee,:3,3]))*.985
                drop=max(drop,support_height_drop(w[hip,:3,3],legtargets[s][i],reach))
            if drop>0:
                p=rig['bones'][n['pelvis']]['parent_joint_index']
                t[n['pelvis']]+=np.linalg.solve(w[p,:3,:3],np.array([0,-min(drop,.035),0]))
            for s in ('l','r'):
                chain=[n[x+'_'+s] for x in ('thigh','calf','foot')]
                w,receipt=stable_chain(rig,t,q,chain,legtargets[s][i],poles[s][i],state)
                if receipt['actual_endpoint_error_m']>.015:unreachable.append([iteration,i,s,receipt['actual_endpoint_error_m']])
                qs[i,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],reference[s]))
            for s in ('l','r'):
                chain=[n[x+'_'+s] for x in ('upperarm','lowerarm','hand')]
                stable_chain(rig,t,q,chain,handtargets[s][i],handpoles[s][i],state)
            w,_=m.fk(rig,t,q)
            # Capsule overlap generates targets, NOT direct UI/mesh translation.
            for reason,gap,pa,pb in capsule_rows(w,n,radii):
                if gap>=.008:continue
                delta=pa-pb
                if np.linalg.norm(delta)<1e-5:delta=np.array([0.,0.,1.])
                delta/=np.linalg.norm(delta);amount=min(.035,(.008-gap)*.65)
                if reason.startswith(('LEG','FOOT')):
                    # Preserve crossing X where depth separation can do the work.
                    depth=ankle[i,0,2]-ankle[i,1,2]
                    push=np.array([-.7*np.exp(-(depth/.12)**2),0.,np.tanh(depth/.12)])
                    push*=amount/max(np.linalg.norm(push),1e-8)
                    support=0 if weight[i,0]>weight[i,1] else 1
                    if support==0:legtargets['r'][i]-=push
                    else:legtargets['l'][i]+=push
                    poles['l'][i]+=push; poles['r'][i]-=push
                else:
                    s=reason.split('_')[1]
                    handtargets[s][i]+=delta*amount;handpoles[s][i]+=delta*amount
                correction_peaks.append(float(amount))
        legtargets={s:temporal_fit(v[:,None,:],4.)[:,0] for s,v in legtargets.items()}
        handtargets={s:temporal_fit(v[:,None,:],4.)[:,0] for s,v in handtargets.items()}
        ts[:,n['pelvis']]=temporal_fit(ts[:,n['pelvis'],None,:],12.)[:,0]
    # Final pass uses final smoothed targets, not penultimate iteration.
    state={}
    from queen_motion_joint_profile import project_pose
    profile=json.loads(Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/MOTION_PILOT_20261014/body_joint_limits_v2.json').read_text())
    for i in range(len(times)):
        for s in ('l','r'):
            w,_=stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('thigh','calf','foot')],legtargets[s][i],poles[s][i],state)
            qs[i,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],reference[s]))
            stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('upperarm','lowerarm','hand')],handtargets[s][i],handpoles[s][i],state)
        qs[i],_=project_pose(rig,qs[i],profile)
        # Sole nonpenetration, preserving foot world frame and axial pose.
        for s in ('l','r'):
            for attempt in range(3):
                w,_=m.fk(rig,ts[i],qs[i]);clearance=skin_floor_clearance(feet[s],w,placement)
                if clearance>=-.00001:break
                goal=w[n['foot_'+s],:3,3]+[0,-clearance+.001,0]
                w,_=stable_chain(rig,ts[i],qs[i],[n[x+'_'+s] for x in ('thigh','calf','foot')],goal,poles[s][i],state)
                qs[i,n['foot_'+s]]=m.matrix_quat(np.linalg.solve(w[n['calf_'+s],:3,:3],reference[s]))
    target=export(source,out,rig,ts,qs,times)
    # Independent reread: audit actual exported channels at all 60Hz samples.
    et,eq=read_pose(rig,glb_tracks(target),times);after=audit(rig,et,eq,times,surface,placement)
    (out/'audit_after.json').write_text(json.dumps(after,indent=2))
    report=dict(source=str(source),source_sha256=m.digest(source),candidate_sha256=m.digest(target),
        tool_source_sha256=source_code_sha256,
        inferred_forward_speed_m_s=speed,root_authority='AUTHORED_FROM_SUPPORT_RELATIVE_VELOCITY_NOT_CAMERA_RECOVERY',
        contact_hypotheses=contact_runs,correction_max_m=max(correction_peaks,default=0),
        unreachable_target_count=len(unreachable),unreachable_examples=unreachable[:10],
        before=before,after=after,status='CANDIDATE_NOT_VISUAL_PASS',
        limits='capsules not full mesh collision; neutral soles lack final heel/toe roll; anatomical limits must be revalidated')
    (out/'repair_receipt.json').write_text(json.dumps(report,indent=2))
    # Camera follows inferred root at a fixed offset; no film camera edit.
    camera_indices=sorted(set(list(range(0,len(times),12))+[len(times)-1]))
    camera={'schema':'solum.vfx-presentation-poses/v1','keys':[
        [float(at),0,1.15,-4.5+float(offset[2]),0,.92,-.2+float(offset[2]),0,1,0,32]
        for at,offset in zip(times[camera_indices],root[camera_indices])]}
    (out/'camera_front.json').write_text(json.dumps(camera))
    camera['keys']=[[float(at),3.,1.2,-1.2+float(offset[2]),0,.92,-.2+float(offset[2]),0,1,0,32]
                    for at,offset in zip(times[camera_indices],root[camera_indices])]
    (out/'camera_side.json').write_text(json.dumps(camera))
    print(json.dumps({k:v for k,v in report.items() if k not in ('before','after')},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('neutral',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();repair(a.source,a.neutral,a.output)
