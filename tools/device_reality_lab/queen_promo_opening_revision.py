"""Reference-directed offline revision of movie0..17.4s, not engine animation.

Preserves the rig/skin and all footage after the portal. Explicit contact and
gesture keys replace unreliable inferred depth; no claim of recovered mocap.
One existing Filament/Reel owner renders the authored data.
"""
import argparse
import subprocess
import os
import shutil
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose,stable_chain,export,calibrated_radii
from queen_motion_refine import load_skin_surface,skin_region,skin_floor_clearance,body_frame
from queen_motion_walk import slerp
from queen_motion_contact_keys import ease
from queen_motion_continuation import reachable_pelvis
from queen_motion_skeleton_video import glb_tracks
from queen_promo_film import T,CITY,OUT,clone_fixture,save

DEST=OUT/'REVIEW/OPENING_V2'
PERIOD=1.1
SPEED=.75
WALK_END=9.4666666667
FLASH=16.821769


def gaussian_filter1d(values,sigma,axis=0):
    """Small offline symmetric convolution; no new package or phase delay."""
    if axis!=0 or sigma<=0:raise ValueError('OFFLINE_SMOOTH_BOUND')
    values=np.asarray(values,float);radius=int(np.ceil(3*sigma))
    x=np.arange(-radius,radius+1);weights=np.exp(-.5*(x/sigma)**2);weights/=weights.sum()
    padded=np.pad(values,[(radius,radius)]+[(0,0)]*(values.ndim-1),mode='edge')
    return sum(weight*padded[i:i+len(values)] for i,weight in enumerate(weights))


def ry(angle):
    c,s=np.cos(angle),np.sin(angle)
    return np.array([[c,0,s],[0,1,0],[-s,0,c]])


def interp_keys(at,keys):
    keys=np.asarray(keys,float)
    j=int(np.clip(np.searchsorted(keys[:,0],at),1,len(keys)-1))
    u=float(ease((at-keys[j-1,0])/(keys[j,0]-keys[j-1,0])))
    return keys[j-1,1:]*(1-u)+keys[j,1:]*u


def gait_plan():
    """Narrow landing lanes, separated swing passes, zero-velocity contacts."""
    rows={s:[] for s in ('l','r')}
    for s,delay in [('r',.06),('l',.61)]:
        for start in np.arange(delay,6.2,PERIOD):
            end=float(start+.45)
            if end>6.25:continue
            rows[s].append([float(start),end,-.045 if s=='l' else .045,-SPEED*end-.08])
    return {'initial':{'l':[-.11,0.],'r':[.11,.12]},'swings':rows,
        'lateral_pass':.16,'swing_height':.065}


def foot_motion(at,side,plan):
    """World-owned sole origin, pitch and pivot role, never a planted slide."""
    from queen_motion_contact_keys import goal
    from queen_motion_foot_roll import phase
    if at<3:
        start,end=(.08,.43) if side=='r' else (.32,.73)
        u=float(ease((at-start)/(end-start)))
        final=np.array([-.11 if side=='l' else .11,0.,0. if side=='l' else .12])
        initial=ry(np.pi)@final
        position=initial*(1-u)+final*u
        turn_phase=np.clip((at-start)/(end-start),0,1)
        position[1]+=.035*np.sin(np.pi*turn_phase)**2
        position[2]+=(.08 if side=='l' else -.08)*np.sin(np.pi*turn_phase)**2
        # The first walking toe-off starts before the ownership boundary.
        # Truncating it at t=3 snapped the right ankle ~27mm upwards and
        # the calf13deg in one frame. Preserve the same support phase on
        # both sides of the turn/walk boundary, with the toe held in world.
        if at>=2.85:
            angle,pivot,contact=phase(at-3,plan['swings'][side],heel_degrees=12.,toe_degrees=-15.,blend=.15)
            return position,angle,np.pi*(1-u),True,'HEEL' if pivot>.5 else 'TOE'
        return position,0.,np.pi*(1-u),not(start<at<end),'FLAT'
    local=round(min(at-3,6.4666666667),9)
    g,on=goal(local,side,plan)
    angle,pivot,contact=phase(local,plan['swings'][side],heel_degrees=12.,toe_degrees=-15.,blend=.15)
    if at>=WALK_END:
        g,_=goal(6.4666666667,side,plan);angle=0.;on=True;pivot=1
        # A small anticipatory split stance, not a jump or approach to the door.
        u=float(ease((at-15.25)/.65));g+=np.array([-.04 if side=='l' else .04,0.,-.10 if side=='r' else .10])*u
        g[1]+=.018*np.sin(np.pi*np.clip((at-15.25)/.65,0,1))**2
        on=not(15.25<at<15.9)
    return g,angle,0.,on,'HEEL' if pivot>.5 else 'TOE'


def root_distance(at,plan):
    if at<3:return 0.
    local=min(at-3,6.4666666667)
    end=-np.mean([plan['swings'][s][-1][3] for s in ('l','r')])
    moving=SPEED*(local-.22*(1-np.exp(-local/.22)))
    if local>5.65:
        start=SPEED*(5.65-.22*(1-np.exp(-5.65/.22)))
        # Cubic Hermite deceleration: entry velocity matches, exit is still.
        span=6.4666666667-5.65;u=np.clip((local-5.65)/span,0,1)
        moving=(2*u**3-3*u*u+1)*start+(u**3-2*u*u+u)*span*SPEED+(-2*u**3+3*u*u)*end
    return float(moving)


def walk_arm_angles(at,side):
    """Reference-led pendulum: open passing arm, flex near swing extremes.

    This is offline authored depth, not a claim of measured mocap angles.
    The reference front sequence shows a low, open passing hand followed by
    a bent forward endpoint; left/right endpoints alternate rather than clap.
    """
    phase=2*np.pi*(at-3-.25)/PERIOD+(np.pi if side=='r' else 0)
    swing=float(np.cos(phase))
    shoulder=np.radians(46*max(0,swing)+30*min(0,swing))
    flex=np.radians(8+72*max(0,swing)**3+25*min(0,swing)**2)
    return shoulder,flex


def arm_target(at,side,world,n,basis):
    sign=-1 if side=='l' else 1
    sh=world[n['upperarm_'+side],:3,3];hip=world[n['pelvis'],:3,3]
    # Smooth sagittal swing linked to the opposite leg phase, not a harmonic
    # fit of noisy wrist-depth that made the old hands "knit" across the body.
    shoulder,flex=walk_arm_angles(at,side)
    upper=np.linalg.norm(world[n['lowerarm_'+side],:3,3]-sh)
    lower=np.linalg.norm(world[n['hand_'+side],:3,3]-world[n['lowerarm_'+side],:3,3])
    # Segment-length construction keeps the passing elbow genuinely open;
    # independently shortening a wrist target made every phase look bent.
    lateral=.22
    elbow=sh+basis@np.array([sign*upper*np.sin(lateral),-upper*np.cos(lateral)*np.cos(shoulder),-upper*np.cos(lateral)*np.sin(shoulder)])
    hand=elbow+basis@np.array([sign*lower*.08,-lower*np.sqrt(1-.08**2)*np.cos(shoulder+flex),-lower*np.sqrt(1-.08**2)*np.sin(shoulder+flex)])
    fingers=basis@np.array([0,-1,0])
    if 3<=at<WALK_END:
        moving=float(ease((at-3)/.4))*(1-float(ease((at-8.75)/(WALK_END-8.75))))
        hand=sh+basis@np.array([sign*.12,-.49,.025])*(1-moving)+(hand-sh)*moving
        elbow=sh+basis@np.array([sign*.09,-.25,.025])*(1-moving)+(elbow-sh)*moving
    if at<3:
        weight=float(ease((at-.65)/.5))*(1-float(ease((at-2.55)/.45)))
        relaxed=sh+basis@np.array([sign*.12,-.49,.025])
        relaxed_elbow=sh+basis@np.array([sign*.09,-.25,.025])
        breath=.006*np.sin(np.pi*np.clip((at-1.3)/1.1,0,1))**2
        chest=world[n['spine_03'],:3,3]
        folded=chest+basis@np.array([sign*.18,.095+breath,-.22+.025*float(ease((at-1.5)/.5))])
        folded_elbow=sh+basis@np.array([sign*.18,-.18,-.04])
        hand=relaxed*(1-weight)+folded*weight;elbow=relaxed_elbow*(1-weight)+folded_elbow*weight
        fingers=m.unit(basis@np.array([-sign*weight,-(1-weight),0.]))
    elif at>=WALK_END:
        sh=world[n['upperarm_'+side],:3,3]
        hand=sh+basis@np.array([sign*.12,-.48,.02]);elbow=sh+basis@np.array([sign*.10,-.24,.02])
        surprise=float(ease((at-10.3)/.65))*(1-float(ease((at-15.05)/.55)))
        if side=='r':
            # Full fingers extend well beyond middle_01: wrist must be below
            # the mouth, not at its height (which covered nose/forehead in QA).
            mouth=world[n['head'],:3,3]+basis@np.array([.035,-.12,-.16])
            hand=hand*(1-surprise)+mouth*surprise
            pole=sh+basis@np.array([.20,-.23,-.16]);elbow=elbow*(1-surprise)+pole*surprise
            fingers=basis@np.array([0,-np.cos(np.pi*surprise),-np.sin(np.pi*surprise)])
        ready=float(ease((at-15.45)/.65))
        desired=sh+basis@np.array([sign*.14,-.10 if side=='r' else -.20,-.32 if side=='r' else .20])
        ready_elbow=sh+basis@np.array([sign*.20,-.19,-.02 if side=='r' else .16])
        hand=hand*(1-ready)+desired*ready;elbow=elbow*(1-ready)+ready_elbow*ready
        if side=='r' and at>=15.05:
            direct=float(ease((at-15.05)/1.05))
            hand=mouth*(1-direct)+desired*direct
            elbow=pole*(1-direct)+ready_elbow*direct
    # Hand and lowerarm targets stay outside the actual calibrated pelvis.
    if 3<=at<WALK_END:
        hand[0]=min(hand[0],hip[0]-.255) if side=='l' else max(hand[0],hip[0]+.255)
        elbow[0]=min(elbow[0],hip[0]-.25) if side=='l' else max(elbow[0],hip[0]+.25)
    return hand,elbow,fingers


def set_world_rotation(rig,t,q,index,rotation):
    w,parent=m.fk(rig,t,q);p=rig['bones'][index]['parent_joint_index']
    q[index]=m.matrix_quat(np.linalg.solve(parent[:3,:3] if p is None else w[p,:3,:3],rotation))


def hand_orientation(at,side,basis,rest_basis,bind_rotation):
    """Full authored palm frame, including the180degree hand-to-mouth arc.

    A shortest-arc alignment of a single finger vector is ambiguous at180deg
    and can snap the wrist around a different axis. The gesture owns that axis.
    """
    local=np.eye(3)
    if at<3:
        weight=float(ease((at-.65)/.5))*(1-float(ease((at-2.55)/.45)))
        angle=(1 if side=='l' else -1)*np.pi*.5*weight
        c,s=np.cos(angle),np.sin(angle);local=np.array([[c,-s,0],[s,c,0],[0,0,1]])
    elif at>=WALK_END and side=='r':
        weight=float(ease((at-10.3)/.65))*(1-float(ease((at-15.05)/1.05)))
        from queen_motion_foot_roll import rotation
        local=rotation(np.pi*weight)
    return basis@local@rest_basis.T@bind_rotation


def skin_vertices(surface,world):
    p,j,weights,inv=surface;pal=world@inv
    return sum(np.einsum('nij,nj->ni',pal[j[:,slot],:3,:],p)*weights[:,slot,None] for slot in range(4))


def camera_pose(at,root_z,root_x=0.):
    """Screen composition interpreted from original video; not recovered camera."""
    if at<3:
        distance,look_y,eye_y,fov=interp_keys(at,[[0,4.6,1.48,1.70,38],[.35,3.8,1.45,1.65,40],
            [.8,2.9,1.25,1.45,40],[1.2,1.85,1.40,1.58,40],[1.6,1.55,1.43,1.58,40],[2.1,1.55,1.43,1.58,40],
            [2.65,2.0,1.35,1.55,40],[3,2.9,1.17,1.45,40]])
        return np.array([root_x,eye_y,root_z-distance,root_x,look_y,root_z,0,1,0,fov])
    if at<4.8333333:return np.array([root_x,1.45,root_z-2.9,root_x,1.17,root_z,0,1,0,40])
    if at<6.7:return np.array([root_x+.08,.65,root_z-1.65,root_x,.28,root_z-.15,0,1,0,44])
    if at<WALK_END:return np.array([root_x,1.50,root_z+3.2,root_x,1.10,root_z-.1,0,1,0,40])
    if at<11.7666667:
        distance,look_y=interp_keys(at,[[WALK_END,2.9,1.15],[10.35,2.6,1.22],[10.85,1.6,1.48],[11.25,1.3,1.5],[11.7666667,1.3,1.5]])
        return np.array([root_x,1.58,root_z-distance,root_x,look_y,root_z-.05,0,1,0,40])
    center=np.array([0,1.7,-33.57]);radius=3.8
    if at<12.4:
        # Hard editorial cut away from the face, then punch toward the sign.
        u=float(ease((at-11.7666667)/.6333333));r=9*(1-u)+radius*u;angle=-.72
    elif at<14.85:
        r=radius;angle=-.72+1.44*float(ease((at-12.4)/2.45))
    else:
        # Return cut to an intelligible three-quarter ready-to-run body shot.
        distance,look_y=interp_keys(at,[[14.85,3.4,1.06],[15.65,2.8,1.10],[16.35,3.0,1.08],[17.4,3.0,1.08]])
        return np.array([root_x+distance*.58,1.40,root_z-distance*.82,root_x,look_y,root_z-.04,0,1,0,40])
    eye=center+np.array([r*np.sin(angle),.25,r*np.cos(angle)])
    # The authored sign is2.6m wide. Portrait720/1280 at3.8m needs
    # >=64degrees vertical FOV;48degrees cropped the sign at mid-orbit.
    return np.r_[eye,center,0,1,0,70]


def build():
    out=DEST/'scene'
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];bones=rig['bones'];n={b['name']:i for i,b in enumerate(bones)}
    times=np.arange(1045)/60
    opening=T/'MOTION_PILOT_20261014/candidate_stable_support_v2/queen_pilot.glb'
    base_t,base_q=read_pose(rig,glb_tracks(opening),np.clip(times,0,2.9666667))
    for j in range(1,len(base_q)):
        flip=np.sum(base_q[j-1]*base_q[j],axis=1)<0;base_q[j,flip]*=-1
    base_q=gaussian_filter1d(base_q,2.,axis=0);base_q/=np.linalg.norm(base_q,axis=2,keepdims=True)
    base_t[:,n['pelvis']]=gaussian_filter1d(base_t[:,n['pelvis']],2.5,axis=0)
    walk=T/'READY_MOTION_20261015/V11_HAND_REST_BODY/queen_repaired.glb'
    wt,wq=read_pose(rig,glb_tracks(walk),np.clip(times-3,0,6.4666667))
    rest_t=np.array([b['local_bind_trs']['translation_m'] for b in bones]);rest_q=np.array([b['local_bind_trs']['rotation_xyzw'] for b in bones])
    rw,parent=m.fk(rig,rest_t,rest_q)
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    placement=np.array(json.loads((m.SOURCE/'queen_fixture.json').read_text())['transform']).reshape(4,4,order='F')
    feet={s:skin_region(surface,[n['foot_'+s],n['ball_'+s]]) for s in ('l','r')}
    ground=-placement[1,3]-.005
    neutral={};pivots={};ankles={};finger_axes={}
    for s in feet:
        vertices=skin_vertices(feet[s],rw);ankle=rw[n['foot_'+s],:3,3]
        # Source bind sole plane is preserved; the neutral skin determines exact
        # heel/toe contact offsets, not ankle Y mistaken for the shoe floor.
        low=vertices[vertices[:,1]<np.quantile(vertices[:,1],.12)]
        z0,z1=np.quantile(low[:,2],[.08,.92])
        toe=low[low[:,2]<=z0].mean(axis=0)-ankle;heel=low[low[:,2]>=z1].mean(axis=0)-ankle
        toe[1]=heel[1]=float(vertices[:,1].min()-ankle[1])
        pivots[s]={'TOE':toe,'HEEL':heel,'FLAT':np.array([0,toe[1],0])}
        neutral[s]=rw[n['foot_'+s],:3,:3];ankles[s]=ground-toe[1]
        finger_axes[s]=rw[n['middle_01_'+s],:3,3]-rw[n['hand_'+s],:3,3]
    plan=gait_plan();all_t=[];all_q=[];state={};residual=[];floor=[];contact=[];keys=[]
    # Small smooth hip sway is retained from donor; remove its unbounded root
    # and all limb noise. Contacts below are authoritative for support.
    hip=gaussian_filter1d(wt[:,n['pelvis']],2,axis=0)
    fixed_root_z=-root_distance(WALK_END,plan)
    for i,at in enumerate(times):
        t=rest_t.copy();q=rest_q.copy()
        if at<3:
            t=base_t[i].copy();q=base_q[i].copy()
            # Root/spine turn curve only: legs and arms are solved below.
            t[n['root']]=base_t[0,n['root']]
            for s in ('l','r'):
                for p in ('thigh','calf','foot','ball','upperarm','lowerarm','hand'):
                    q[n[p+'_'+s]]=rest_q[n[p+'_'+s]]
        else:
            # Donor torso motion without imported root sway/jumps or wrist
            # crossings. Anatomical local rest is retained in limbs/hands.
            t[n['root']]=base_t[0,n['root']]
            weight=.75*float(ease((at-3)/.4))*(1-float(ease((at-8.75)/(WALK_END-8.75))))
            for b in ('pelvis','spine_01','spine_02','spine_03','spine_04','spine_05'):
                q[n[b]]=slerp(rest_q[n[b]],wq[i,n[b]],weight)
            t[n['pelvis']]=rest_t[n['pelvis']]*(1-weight)+hip[i]*weight
        w,ancestor=m.fk(rig,t,q)
        root_z=-root_distance(at,plan)
        target=np.array([0,w[n['root'],1,3],root_z])
        t[n['root']]+=np.linalg.solve(ancestor[:3,:3],target-w[n['root'],:3,3])
        w,_=m.fk(rig,t,q)
        basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        lean=(.12*float(ease((at-10.3)/.65))*(1-float(ease((at-15.0)/.6)))+.20*float(ease((at-15.45)/.65))) if at>=WALK_END else 0.
        if lean:
            delta=m.arc(basis[:,1],m.unit(basis[:,1]-basis[:,2]*lean));idx=n['spine_01']
            set_world_rotation(rig,t,q,idx,delta@w[idx,:3,:3]);w,_=m.fk(rig,t,q)
        goals={};foot_rots={};bindings=[]
        for s in feet:
            g,pitch,yaw,on,role=foot_motion(at,s,plan)
            r=ry(yaw)
            from queen_motion_foot_roll import rotation
            turn=r@rotation(pitch)
            pivot=pivots[s][role]
            goals[s]=g+np.array([0,ankles[s],0])+r@pivot-turn@pivot
            foot_rots[s]=turn@neutral[s]
            bindings.append((s,on,role,(g+np.array([0,ankles[s],0])+r@pivot).tolist()))
        hips=[w[n['thigh_'+s],:3,3] for s in feet]
        lengths=[sum(np.linalg.norm(w[n[a+'_'+s],:3,3]-w[n[b+'_'+s],:3,3]) for a,b in [('thigh','calf'),('calf','foot')]) for s in feet]
        correction=reachable_pelvis(hips,[goals[s] for s in feet],lengths,maximum_drop=.25,reach_ratio=.99)
        p=bones[n['pelvis']]['parent_joint_index'];t[n['pelvis']]+=np.linalg.solve(w[p,:3,:3],correction)
        for s in feet:
            w,_=m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+basis@np.array([-.13 if s=='l' else .13,-.3,-.35])
            w,receipt=stable_chain(rig,t,q,[n[x+'_'+s] for x in ('thigh','calf','foot')],goals[s],pole,state)
            set_world_rotation(rig,t,q,n['foot_'+s],foot_rots[s]);residual.append(receipt['actual_endpoint_error_m'])
        for s in feet:
            w,_=m.fk(rig,t,q);hand,pole,finger=arm_target(at,s,w,n,basis)
            stable_chain(rig,t,q,[n[x+'_'+s] for x in ('upperarm','lowerarm','hand')],hand,pole,state)
            rotation=m.arc(finger_axes[s],finger)@rw[n['hand_'+s],:3,:3]
            set_world_rotation(rig,t,q,n['hand_'+s],rotation)
        w,_=m.fk(rig,t,q)
        floor.append([skin_floor_clearance(feet[s],w,placement,floor_y=-.005) for s in feet])
        contact.append({'time':float(at),'bindings':bindings})
        # Scripted flash exit is deliberately NOT represented as a normal step.
        if at>=FLASH:
            u=float(ease((at-FLASH)/.13));t[n['root']]+=np.linalg.solve(ancestor[:3,:3],[u*7,0,-u*25])
        all_t.append(t);all_q.append(q)
        # Camera does not chase the disappearing actor.
        pose=camera_pose(float(at),root_z if at<WALK_END else fixed_root_z)
        # Keep hard reference cuts hard: no tween through a character or wall.
        keys.append([float(at),*pose.tolist()])
        if i%180==0:print('OPENING_AUTHOR_FRAME=%d/1045'%i,flush=True)
    ts=np.asarray(all_t);qs=np.asarray(all_q)
    path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor=json.loads((out/'queen_fixture.json').read_text());actor.update(proof_retire_cold_source_buffers=True,visibility_keys=[[0,True],[16.951769,False]])
    save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    save(out/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys,'authority':'REFERENCE_DIRECTED_AUTHORED_NOT_RECOVERED_CAMERA'})
    save(out/'contact_bindings.json',{'samples':contact,'authority':'AUTHORED_WORLD_CONTACTS_NOT_CAPTURED'})
    save(out/'motion_recipe.json',{'schema':'solum.promo-opening-revision/v1','source_reference':str(T.parent/'SOLUM_CAMERA_PREVIS/REFERENCE_FULL_ORIGINAL.mp4'),
        'candidate_sha256':m.digest(path),'duration':17.4,'samples':1045,'period':PERIOD,'speed':SPEED,
        'portal_orbit_radius_m':3.8,'portal_camera_interval':[11.7666667,14.85],'surprise_interval':[10.3,11.7666667],
        'flash':FLASH,'heel_toe_pitch_degrees':[12,-15],'max_leg_endpoint_error_m':float(max(residual)),
        'foot_floor_ranges_m':np.array([np.min(floor,axis=0),np.max(floor,axis=0)]).tolist(),
        'authority':'Reference timing/framing + authored contacts/hidden depth/gestures; NOT recovered full motion',
        'status':'CANDIDATE_NOT_VISUAL_PASS','preserved_after_portal':'REEL_07..17'})
    print('OPENING_PREPARED='+str(out),flush=True)


def finish_arms():
    """Incremental arm correction; preserve every solved leg/root/camera sample.

    This pass avoids rebuilding already prepared contacts when the arm phase
    or standing/locomotion envelope changes during authoring.
    """
    source=DEST/'scene';out=DEST/'scene_final'
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True)
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60;ts,qs=read_pose(rig,glb_tracks(source/'queen_repaired.glb'),times)
    rest_t=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);rest_q=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=m.fk(rig,rest_t,rest_q);state={};before=qs.copy()
    arms=[n[p+'_'+s] for s in ('l','r') for p in ('upperarm','lowerarm','hand')]
    for i,at in enumerate(times):
        t=ts[i];q=qs[i];q[arms]=rest_q[arms]
        w,_=m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for s in ('l','r'):
            w,_=m.fk(rig,t,q);hand,pole,finger=arm_target(float(at),s,w,n,basis)
            stable_chain(rig,t,q,[n[x+'_'+s] for x in ('upperarm','lowerarm','hand')],hand,pole,state)
            axis=rest[n['middle_01_'+s],:3,3]-rest[n['hand_'+s],:3,3]
            set_world_rotation(rig,t,q,n['hand_'+s],m.arc(axis,finger)@rest[n['hand_'+s],:3,:3])
        if i%180==0:print('ARM_FINISH_FRAME=%d/1045'%i,flush=True)
    other=[i for i in range(len(n)) if i not in arms]
    if not np.array_equal(before[:,other],qs[:,other]):raise ValueError('ARM_FINISH_SCOPE_CHANGED_LEGS')
    path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=m.digest(path));save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    save(out/'camera_review.json',json.loads((source/'camera_review.json').read_text()))
    recipe=json.loads((source/'motion_recipe.json').read_text());recipe.update(candidate_sha256=m.digest(path),incremental='opposite-leg arm phase + C2 standing/walking arm envelopes',leg_root_camera_preserved=True)
    save(out/'motion_recipe.json',recipe)
    print('OPENING_FINAL_PREPARED='+str(out),flush=True)


def keypose_qa():
    source=DEST/'scene_final';out=DEST/'keypose_scene_corrected'
    if out.exists():raise FileExistsError(out)
    out.mkdir()
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    sample=[0.,.4,1.5,3.6,5.4,8.0,10.95,13.5,16.25]
    source_times=np.repeat(sample,4);times=np.arange(len(source_times))/60
    ts,qs=read_pose(rig,glb_tracks(source/'queen_repaired.glb'),source_times)
    path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor=json.loads((source/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=m.digest(path),visibility_keys=[[0,True]])
    save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    from queen_promo_film import camera_at
    original=json.loads((source/'camera_review.json').read_text())['keys']
    keys=[[float(t),*camera_at(original,at).tolist()] for t,at in zip(times,source_times)]
    save(out/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys})
    save(out/'sample_times.json',{'source_times':sample,'hold_frames':4,'frames':len(times),'purpose':'STATIC_POSE_AND_CAMERA_QA_NOT_TEMPORAL_ACCEPTANCE'})
    print('KEYPOSE_QA_READY='+str(out),flush=True)


def finish_seams():
    """Repair the observed3s ownership seam, then recouple only affected IK.

    Original solved sole world transforms remain the constraint, not a pose
    crossfade that pulls planted shoes off the ground.
    """
    out=DEST/'scene_final';rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(1045)/60
    ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times);old_t=ts.copy();old_q=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=m.fk(rig,bt,bq);rest_basis=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    body=[n[b] for b in ('root','pelvis','spine_01','spine_02','spine_03','spine_04','spine_05')]
    start,end=round(2.5*60),round(3.6*60)
    for i in range(start,end+1):
        u=float(ease((i-start)/(end-start)));ts[i,body]=old_t[start,body]*(1-u)+old_t[end,body]*u
        qs[i,body]=[slerp(a,b,u) for a,b in zip(old_q[start,body],old_q[end,body])]
    state={}
    for i in list(range(start,end+1))+list(range(900,979)):
        at=times[i];t=ts[i];q=qs[i];original,_=m.fk(rig,old_t[i],old_q[i])
        w,_=m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        if i<=end:
            targets=[original[n['foot_'+s],:3,3] for s in ('l','r')]
            hips=[w[n['thigh_'+s],:3,3] for s in ('l','r')]
            lengths=[sum(np.linalg.norm(w[n[a+'_'+s],:3,3]-w[n[b+'_'+s],:3,3]) for a,b in [('thigh','calf'),('calf','foot')]) for s in ('l','r')]
            correction=reachable_pelvis(hips,targets,lengths,maximum_drop=.25,reach_ratio=.99)
            p=rig['bones'][n['pelvis']]['parent_joint_index'];t[n['pelvis']]+=np.linalg.solve(w[p,:3,:3],correction)
            for s in ('l','r'):
                for b in ('thigh','calf','foot'):q[n[b+'_'+s]]=bq[n[b+'_'+s]]
                w,_=m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+basis@np.array([-.13 if s=='l' else .13,-.3,-.35])
                stable_chain(rig,t,q,[n[b+'_'+s] for b in ('thigh','calf','foot')],original[n['foot_'+s],:3,3],pole,state)
                set_world_rotation(rig,t,q,n['foot_'+s],original[n['foot_'+s],:3,:3])
        for s in ('l','r'):
            for b in ('upperarm','lowerarm','hand'):q[n[b+'_'+s]]=bq[n[b+'_'+s]]
            w,_=m.fk(rig,t,q);hand,pole,_=arm_target(float(at),s,w,n,basis)
            stable_chain(rig,t,q,[n[b+'_'+s] for b in ('upperarm','lowerarm','hand')],hand,pole,state)
            set_world_rotation(rig,t,q,n['hand_'+s],hand_orientation(float(at),s,basis,rest_basis,rest[n['hand_'+s],:3,:3]))
    actor=json.loads((out/'queen_fixture.json').read_text());path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor.update(glb=str(path),glb_sha256=m.digest(path));save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    recipe=json.loads((out/'motion_recipe.json').read_text());recipe.update(candidate_sha256=m.digest(path),seam='2.5..3.6s body transition with original solved sole constraints; mouth directly to ready-run15.05..16.1')
    save(out/'motion_recipe.json',recipe);print('CONTACT_PRESERVING_SEAMS_COMPLETE',flush=True)


def finish_wrists():
    """Incremental full-palm-frame pass; all contacts/upper limbs unchanged."""
    out=DEST/'scene_final';rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(1045)/60
    ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times)
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=m.fk(rig,bt,bq);rest_basis=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    actor=json.loads((out/'queen_fixture.json').read_text())
    for i,at in enumerate(times):
        w,_=m.fk(rig,ts[i],qs[i]);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for side in ('l','r'):
            idx=n['hand_'+side];parent=rig['bones'][idx]['parent_joint_index']
            desired=hand_orientation(float(at),side,basis,rest_basis,rest[idx,:3,:3])
            qs[i,idx]=m.matrix_quat(np.linalg.solve(w[parent,:3,:3],desired))
    path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor.update(glb=str(path),glb_sha256=m.digest(path));save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    recipe=json.loads((out/'motion_recipe.json').read_text());recipe.update(candidate_sha256=m.digest(path),wrist_policy='explicit continuous palm frame; no180deg single-axis ambiguity')
    save(out/'motion_recipe.json',recipe);print('PALM_FRAMES_COMPLETE',flush=True)


def refresh_camera():
    out=DEST/'scene_final';plan=gait_plan();times=np.arange(1045)/60
    keys=[[float(at),*camera_pose(float(at),-root_distance(min(at,WALK_END),plan)).tolist()] for at in times]
    save(out/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys,'authority':'REFERENCE_DIRECTED_AUTHORED_NOT_RECOVERED_CAMERA'})
    qa=DEST/'keypose_scene_corrected'
    if qa.exists():
        sample=json.loads((qa/'sample_times.json').read_text());source_times=np.repeat(sample['source_times'],sample['hold_frames'])
        values=[[float(i/60),*camera_pose(float(at),-root_distance(min(at,WALK_END),plan)).tolist()] for i,at in enumerate(source_times)]
        save(qa/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':values})
    print('CAMERA_REFRESH_COMPLETE',flush=True)


def refine_visual_bundle():
    """One QA-derived bundle: wider foot pass, expressive swing, mouth height."""
    out=DEST/'scene_final';recipe=json.loads((out/'motion_recipe.json').read_text())
    if recipe.get('visual_bundle'):raise ValueError('VISUAL_BUNDLE_ALREADY_APPLIED')
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60;ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times)
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=m.fk(rig,bt,bq);rest_basis=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0])
    old_plan=gait_plan();old_plan['lateral_pass']=.10;new_plan=gait_plan();state={};previous=None;residual=[]
    for i,at in enumerate(times):
        t=ts[i];q=qs[i];old,_=m.fk(rig,t,q);basis=body_frame(old[n['thigh_r'],:3,3]-old[n['thigh_l'],:3,3],[0,1,0])
        if previous is not None:
            delta=basis@previous.T
            state={key:delta@normal for key,normal in state.items()}
        previous=basis
        if 3<=at<WALK_END:
            for s in ('l','r'):
                delta=foot_motion(float(at),s,new_plan)[0]-foot_motion(float(at),s,old_plan)[0]
                for b in ('thigh','calf','foot'):q[n[b+'_'+s]]=bq[n[b+'_'+s]]
                w,_=m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+basis@np.array([-.13 if s=='l' else .13,-.3,-.35])
                target=old[n['foot_'+s],:3,3]+delta
                _,receipt=stable_chain(rig,t,q,[n[b+'_'+s] for b in ('thigh','calf','foot')],target,pole,state)
                residual.append(receipt['actual_endpoint_error_m'])
                set_world_rotation(rig,t,q,n['foot_'+s],old[n['foot_'+s],:3,:3])
        for s in ('l','r'):
            for b in ('upperarm','lowerarm','hand'):q[n[b+'_'+s]]=bq[n[b+'_'+s]]
            w,_=m.fk(rig,t,q);hand,pole,_=arm_target(float(at),s,w,n,basis)
            stable_chain(rig,t,q,[n[b+'_'+s] for b in ('upperarm','lowerarm','hand')],hand,pole,state)
            set_world_rotation(rig,t,q,n['hand_'+s],hand_orientation(float(at),s,basis,rest_basis,rest[n['hand_'+s],:3,:3]))
        if i%240==0:print('VISUAL_BUNDLE_FRAME=%d/1045'%i,flush=True)
    if not np.isfinite(ts).all() or not np.isfinite(qs).all():raise ValueError('VISUAL_BUNDLE_NONFINITE')
    actor=json.loads((out/'queen_fixture.json').read_text());path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor.update(glb=str(path),glb_sha256=m.digest(path));save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    recipe.update(candidate_sha256=m.digest(path),visual_bundle='QA finger reach mouth lowered65mm; coherent forward arm lift; swing-only lateral clearance+60mm, landing lanes unchanged',max_visual_bundle_leg_residual_m=float(max(residual)))
    save(out/'motion_recipe.json',recipe);print('VISUAL_BUNDLE_COMPLETE',flush=True)


def leg_clearance():
    """Adjust landing lanes to actual mesh width; preserve narrow crossed look.

    QA found upper-thigh intersections, not an ankle pass failure. Keep the
    existing larger swing clearance and solve only legs against updated anchors.
    """
    out=DEST/'scene_final';recipe=json.loads((out/'motion_recipe.json').read_text())
    if recipe.get('leg_clearance'):raise ValueError('LEG_CLEARANCE_ALREADY_APPLIED')
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60;ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times)
    bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);before=qs.copy();old_plan=gait_plan();new_plan=gait_plan()
    for side in ('l','r'):
        for row in old_plan['swings'][side]:row[2]=.014 if side=='l' else -.014
    state={};residual=[]
    for i in range(180,1010):
        at=times[i];t=ts[i];q=qs[i];old,_=m.fk(rig,t,q);basis=body_frame(old[n['thigh_r'],:3,3]-old[n['thigh_l'],:3,3],[0,1,0])
        for side in ('l','r'):
            chain=[n[b+'_'+side] for b in ('thigh','calf','foot')]
            normal=np.cross(old[chain[1],:3,3]-old[chain[0],:3,3],old[chain[2],:3,3]-old[chain[1],:3,3])
            if np.linalg.norm(normal)>1e-8:state.setdefault(tuple(chain),m.unit(normal))
            delta=foot_motion(float(at),side,new_plan)[0]-foot_motion(float(at),side,old_plan)[0]
            for b in ('thigh','calf','foot'):q[n[b+'_'+side]]=bq[n[b+'_'+side]]
            w,_=m.fk(rig,t,q);pole=w[n['thigh_'+side],:3,3]+basis@np.array([-.18 if side=='l' else .18,-.3,-.35])
            _,receipt=stable_chain(rig,t,q,chain,old[n['foot_'+side],:3,3]+delta,pole,state)
            set_world_rotation(rig,t,q,n['foot_'+side],old[n['foot_'+side],:3,:3]);residual.append(receipt['actual_endpoint_error_m'])
        if i%240==0:print('LEG_CLEARANCE_FRAME=%d/1045'%i,flush=True)
    allowed=[n[b+'_'+s] for s in ('l','r') for b in ('thigh','calf','foot')];other=[i for i in range(len(n)) if i not in allowed]
    if not np.array_equal(before[:,other],qs[:,other]):raise ValueError('LEG_CLEARANCE_SCOPE')
    actor=json.loads((out/'queen_fixture.json').read_text());path=export(m.SOURCE/'queen_trial.glb',out,rig,ts,qs,times)
    actor.update(glb=str(path),glb_sha256=m.digest(path));save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0]);save(out/'scene_fixture.json',json.loads(scene.read_text()))
    recipe.update(candidate_sha256=m.digest(path),leg_clearance='Actual thigh mesh requires9cm landing lane separation,16cm swing pass; torso/arms/root unchanged',leg_clearance_residual_m=float(max(residual)))
    save(out/'motion_recipe.json',recipe);print('LEG_CLEARANCE_COMPLETE',flush=True)


def finish_opening_only():
    """Reference review changed only0..3s; prove later windows reusable."""
    out=DEST/'scene_final';recipe=json.loads((out/'motion_recipe.json').read_text())
    if recipe.get('opening_final'):raise ValueError('OPENING_FINAL_ALREADY_APPLIED')
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(1045)/60
    ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times);original_t=ts.copy();original_q=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    rest,_=m.fk(rig,bt,bq);rest_basis=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0]);state={};previous=None
    for i in range(180):
        t=ts[i];q=qs[i];w,_=m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        if previous is not None:state={k:basis@previous.T@v for k,v in state.items()}
        previous=basis
        for side in ('l','r'):
            for b in ('upperarm','lowerarm','hand'):q[n[b+'_'+side]]=bq[n[b+'_'+side]]
            w,_=m.fk(rig,t,q);hand,pole,_=arm_target(float(times[i]),side,w,n,basis)
            stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],hand,pole,state)
            set_world_rotation(rig,t,q,n['hand_'+side],hand_orientation(float(times[i]),side,basis,rest_basis,rest[n['hand_'+side],:3,:3]))
    temp=DEST/'opening_final_export';temp.mkdir(exist_ok=False)
    path=export(m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times)
    et,eq=read_pose(rig,glb_tracks(path),times)
    td=float(np.abs(et[180:]-original_t[180:]).max());qd=float(np.max(1-np.abs((eq[180:]*original_q[180:]).sum(2))))
    if td>2e-6 or qd>2e-6:raise ValueError('OPENING_FINAL_CHANGED_LATER_ANIMATION')
    old_camera=json.loads((out/'camera_review.json').read_text());plan=gait_plan()
    keys=[[float(at),*camera_pose(float(at),-root_distance(min(at,WALK_END),plan)).tolist()] for at in times]
    if not np.array_equal(np.asarray(keys)[180:],np.asarray(old_camera['keys'])[180:]):raise ValueError('OPENING_FINAL_CHANGED_LATER_CAMERA')
    archive=DEST/'before_final_opening';archive.mkdir(exist_ok=False)
    shutil.copy2(out/'queen_repaired.glb',archive/'queen_repaired.glb');save(archive/'camera_review.json',old_camera)
    old_identity=json.loads((DEST/'motion_capture_identity.json').read_text())
    os.replace(path,out/'queen_repaired.glb')
    actor=json.loads((out/'queen_fixture.json').read_text());actor['glb_sha256']=m.digest(out/'queen_repaired.glb');save(out/'queen_fixture.json',actor)
    save(out/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys,'authority':'REFERENCE_DIRECTED_AUTHORED_NOT_RECOVERED_CAMERA'})
    scene=motion_scene()
    identity=dict(old_identity,actor=actor['glb_sha256'],camera=m.digest(out/'camera_review.json'))
    save(DEST/'motion_capture_identity.json',identity)
    os.replace(DEST/'MOTION_REEL_01',DEST/'MOTION_REEL_01_BEFORE_FINAL_OPENING')
    recipe.update(candidate_sha256=actor['glb_sha256'],opening_final='Wrist spacing from full finger reach; original-led delayed zoom. Only0..3s changed.')
    save(out/'motion_recipe.json',recipe)
    save(DEST/'opening_final_delta.json',{'before':old_identity,'after':identity,'later_pose_max_translation_error_m':td,
        'later_pose_max_quaternion_dot_error':qd,'later_camera_exactly_equal':True,'reusable':'MOTION_REEL_02; original oldGLB preserved inbefore_final_opening',
        'invalidate':'MOTION_REEL_01 only; prior physical clip preserved'})
    print('OPENING_ONLY_CHANGED_LATER_WINDOWS_VERIFIED_UNCHANGED',flush=True)


def revise_walk_arms():
    """Arm-only movie revision; exact unchanged lower-body audit before export."""
    out=DEST/'scene_final';recipe=json.loads((out/'motion_recipe.json').read_text())
    if recipe.get('walk_arm_endpoints'):raise ValueError('WALK_ARM_ENDPOINTS_ALREADY_APPLIED')
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60;ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times)
    original=qs.copy();bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);rest,_=m.fk(rig,bt,bq)
    rb=body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0]);state={}
    arms=[n[b+'_'+s] for s in ('l','r') for b in ('upperarm','lowerarm','hand')]
    for i in range(180,568):
        at=float(times[i]);t=ts[i];q=qs[i];q[arms]=bq[arms]
        w,_=m.fk(rig,t,q);basis=body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        for side in ('l','r'):
            w,_=m.fk(rig,t,q);hand,pole,_=arm_target(at,side,w,n,basis)
            stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],hand,pole,state)
            w,_=m.fk(rig,t,q)
            direction=m.unit(w[n['hand_'+side],:3,3]-w[n['lowerarm_'+side],:3,3])
            base=basis@rb.T@rest[n['hand_'+side],:3,:3]
            set_world_rotation(rig,t,q,n['hand_'+side],m.arc(basis@np.array([0,-1,0]),direction)@base)
        if i%120==0:print('WALK_ARM_FRAME='+str(i),flush=True)
    other=[j for j in range(len(n)) if j not in arms]
    if not np.array_equal(original[:,other],qs[:,other]):raise ValueError('ARM_REVISION_CHANGED_OTHER_BONES')
    if not np.array_equal(original[:180],qs[:180]) or not np.array_equal(original[568:],qs[568:]):raise ValueError('ARM_REVISION_CHANGED_OTHER_TIMES')
    archive=DEST/'before_walk_arm_endpoints';archive.mkdir(exist_ok=False)
    shutil.copy2(out/'queen_repaired.glb',archive/'queen_repaired.glb')
    temp=DEST/'walk_arm_export';temp.mkdir(exist_ok=False)
    path=export(m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times)
    os.replace(path,out/'queen_repaired.glb')
    actor=json.loads((out/'queen_fixture.json').read_text());actor['glb_sha256']=m.digest(out/'queen_repaired.glb');save(out/'queen_fixture.json',actor)
    recipe.update(candidate_sha256=actor['glb_sha256'],walk_arm_endpoints='Reference-led open passing elbow / late endpoint flex; legs/root/camera exactly unchanged. Finger pose tracked separately in walk_fists.')
    save(out/'motion_recipe.json',recipe)
    # No cache reuse across a changed actor identity: retain earlier evidence.
    for name in ('motion_capture_identity.json','MOTION_REEL_01','MOTION_REEL_02'):
        p=DEST/name
        if p.exists():os.replace(p,archive/name)
    save(DEST/'walk_arm_delta.json',{'other_bones_exactly_equal':True,'outside_walk_exactly_equal':True,'changed_frames':[180,567], 'actor_sha256':actor['glb_sha256'],'visual_status':'UNREVIEWED'})
    print('WALK_ARM_ENDPOINTS_COMPLETE',flush=True)


def motion_scene():
    scene=DEST/'scene_final'
    door=json.loads((m.SOURCE/'scene_fixture.json').read_text());door['child_fixture']=str(scene/'queen_fixture.json');door['proof_retire_cold_source_buffers']=True
    save(scene/'motion_door_fixture.json',door)
    root=json.loads((CITY/'scene_fixture.json').read_text());root['child_fixture']=str(scene/'motion_door_fixture.json')
    root['provenance']='MOTION/CAMERA DIAGNOSTIC: existing stage floor, sign and shells + original portal/Queen; heavy imported facade and car excluded. Not final city visual acceptance.'
    save(scene/'motion_scene_fixture.json',root)
    return scene/'motion_scene_fixture.json'


def walk_fists():
    """Soft walking fists using anatomical finger axes, not rig Euler guesses."""
    out=DEST/'scene_final';recipe=json.loads((out/'motion_recipe.json').read_text())
    if recipe.get('walk_fists'):raise ValueError('WALK_FISTS_ALREADY_APPLIED')
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60;ts,qs=read_pose(rig,glb_tracks(out/'queen_repaired.glb'),times);before=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=m.fk(rig,bt,bq)
    axes={}
    for side in ('l','r'):
        hand=rest[n['hand_'+side],:3,3]
        long=rest[n['middle_01_'+side],:3,3]-hand
        across=rest[n['index_01_'+side],:3,3]-rest[n['pinky_01_'+side],:3,3]
        palm=m.unit(np.cross(long,across))
        inward=np.array([1 if side=='l' else -1,0,0])
        if palm@inward<0:palm=-palm
        for finger in ('index','middle','ring','pinky','thumb'):
            for joint in (1,2,3):
                k=n[f'{finger}_{joint:02d}_{side}']
                nextk=n.get(f'{finger}_{min(joint+1,3):02d}_{side}')
                previous=n[f'{finger}_{max(1,joint-1):02d}_{side}']
                direction=rest[nextk,:3,3]-rest[k,:3,3] if joint<3 else rest[k,:3,3]-rest[previous,:3,3]
                axis=rest[k,:3,:3].T@m.unit(np.cross(m.unit(direction),palm))
                # Loose, not crushing: avoid closing fingertips through palm.
                degrees=([36,45,30] if finger!='thumb' else [10,16,12])[joint-1]
                axes[k]=(axis,np.radians(degrees))
    for i in range(180,568):
        at=times[i];weight=float(ease((at-3)/.35))*(1-float(ease((at-8.95)/(WALK_END-8.95))))
        for k,(axis,angle) in axes.items():
            x,y,z=axis;cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            a=angle*weight;rotation=np.eye(3)+np.sin(a)*cross+(1-np.cos(a))*(cross@cross)
            qs[i,k]=m.matrix_quat(m.quat_matrix(bq[k])@rotation)
    other=[i for i in range(len(n)) if i not in axes]
    if not np.array_equal(before[:,other],qs[:,other]):raise ValueError('FIST_CHANGED_NONFINGER_BONES')
    archive=DEST/'before_walk_fists';archive.mkdir(exist_ok=False);shutil.copy2(out/'queen_repaired.glb',archive/'queen_repaired.glb')
    temp=DEST/'walk_fist_export';temp.mkdir(exist_ok=False);path=export(m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);os.replace(path,out/'queen_repaired.glb')
    actor=json.loads((out/'queen_fixture.json').read_text());actor['glb_sha256']=m.digest(out/'queen_repaired.glb');save(out/'queen_fixture.json',actor)
    recipe.update(candidate_sha256=actor['glb_sha256'],walk_fists='Anatomical curl axes from finger direction and palm normal; soft fist; no other bones changed; visual review required')
    save(out/'motion_recipe.json',recipe)
    print('WALK_FISTS_COMPLETE',flush=True)


def walk_preview():
    """One continuous Queen comparison window before rendering all six reels."""
    from queen_motion_render import render
    recipe=json.loads((DEST/'scene_final/motion_recipe.json').read_text())
    folder='WALK_FISTS_REVIEW' if recipe.get('walk_fists') else 'WALK_ARM_ENDPOINTS_REVIEW'
    render(motion_scene(),DEST/'scene_final/camera_review.json',DEST/folder,180,3.,100,False,45,-.16,'city-day')


def capture(limit=6,profile='city'):
    from queen_motion_render import render,validate_receipts
    scene=DEST/'scene_final'
    fixture=scene/'scene_fixture.json' if profile=='city' else motion_scene()
    prefix='REEL_' if profile=='city' else 'MOTION_REEL_'
    identity={'actor':m.digest(scene/'queen_repaired.glb'),'camera':m.digest(scene/'camera_review.json'),'profile':profile,
        'scope':'REEL_01..06_ONLY','after_portal':'V1_REEL_07..17_PRESERVED'}
    ledger=DEST/('capture_identity.json' if profile=='city' else 'motion_capture_identity.json')
    if ledger.exists() and json.loads(ledger.read_text())!=identity:raise ValueError('OPENING_CAPTURE_IDENTITY_CHANGED')
    save(ledger,identity)
    if not 1<=limit<=6:raise ValueError('OPENING_WINDOW_LIMIT')
    for i,start in enumerate(range(0,1044,180)):
        if i>=limit:break
        count=min(180,1044-start);out=DEST/(prefix+'%02d'%(i+1))
        if out.exists():
            validate_receipts(json.loads((out/'process_exit_receipt.json').read_text()),json.loads((out/'recorded_render_receipt.json').read_text()),count)
        else:render(fixture,scene/'camera_review.json',out,count,start/60,100,False,45,-.16,'city-day')
        print('OPENING_WINDOW_COMPLETE=%d/6'%(i+1),flush=True)


def join():
    from queen_promo_film import REVIEW,Q,TELEGRAM,encode_moment
    from queen_motion_continuation_video import inspect
    from queen_motion_render import validate_receipts
    from queen_promo_film import MOMENTS
    clips=[];receipts=[];temp=DEST/'join_video';temp.mkdir(exist_ok=True)
    for i,(start,end,name) in enumerate(MOMENTS):
        path=REVIEW/(name+'_V2.mp4') if i<6 else REVIEW/(name+'.mp4')
        if i<6:
            folder=DEST/name;count=end-start
            validate_receipts(json.loads((folder/'process_exit_receipt.json').read_text()),json.loads((folder/'recorded_render_receipt.json').read_text()),count)
            if not path.exists():
                if i==5:
                    row={'start':15.,'end':17.4,'source':str(folder/'Reel.mp4'),'offset':0,'kind':'native','name':name}
                    encode_moment([row],start,end,path,TELEGRAM,[])
                else:
                    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-i',str(folder/'Reel.mp4'),
                        '-ss',format(start/60,'.6f'),'-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0',
                        '-c:v','copy','-c:a','aac','-b:a','192k','-t',format(count/60,'.6f'),'-movflags','+faststart',str(path)],check=True)
            receipts.append({'name':name,'video':str(path),'frames':count,'sha256':m.digest(path)})
        video=temp/(name+'.mp4')
        if not video.exists():
            # Removing AAC from concat inputs avoids its negative pre-roll
            # shifting the master video start by23ms, as happened inV1.
            subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',str(path),'-map','0:v:0','-an','-c:v','copy',str(video)],check=True)
        clips.append((video,(end-start)/60))
    listing=temp/'concat.txt';listing.write_text(''.join("file '%s'\nduration %.9f\n"%(p,d) for p,d in clips))
    output=REVIEW/'00_SOLUM_FULL_VIDEO_V2.mp4'
    if not output.exists():
        subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-f','concat','-safe','0','-i',str(listing),
            '-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
            '-t',format(2546/60,'.6f'),'-movflags','+faststart',str(output)],check=True)
    proof=inspect(output,2546)
    frames=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-read_intervals','%+#1',
        '-show_entries','packet=pts_time','-of','json',str(output)]))['packets']
    first=float(frames[0]['pts_time'])
    if abs(first)>2e-6:raise ValueError('MASTER_V2_NONZERO_START_PTS:'+str(first))
    proof.update(first_pts=first,video=str(output),revised=receipts,preserved='V1_REEL_07..17',
        status='USER_VISUAL_REVIEW_REQUIRED_NOT_FINAL_ANIMATION_ACCEPTANCE',flash='Editorial fade flash + authored actor exit, not new VFX runtime',
        source_recipe=json.loads((DEST/'scene_final/motion_recipe.json').read_text()))
    save(DEST/'result.json',proof);print('OPENING_V2_MASTER_READY='+str(output),flush=True)


def review_join():
    """Musical0..17.4s review; explicitly not the final imported-city movie."""
    from queen_promo_film import REVIEW,Q,TELEGRAM,encode_moment
    from queen_motion_continuation_video import inspect
    from queen_motion_render import validate_receipts
    records=[];clips=[];temp=DEST/'motion_join_video';temp.mkdir(exist_ok=True)
    for i,start in enumerate(range(0,1044,180)):
        name='REEL_%02d'%(i+1);folder=DEST/('MOTION_'+name);n=min(180,1044-start)
        validate_receipts(json.loads((folder/'process_exit_receipt.json').read_text()),json.loads((folder/'recorded_render_receipt.json').read_text()),n)
        path=REVIEW/(name+'_MOTION_V2.mp4')
        if not path.exists():
            if i==5:
                encode_moment([dict(start=15.,end=17.4,source=str(folder/'Reel.mp4'),offset=0,kind='native',name=name)],start,start+n,path,TELEGRAM,[])
            else:
                subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-i',str(folder/'Reel.mp4'),'-ss',format(start/60,'.6f'),
                    '-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
                    '-t',format(n/60,'.6f'),'-movflags','+faststart',str(path)],check=True)
        video=temp/(name+'.mp4')
        if not video.exists():subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',str(path),'-map','0:v:0','-an','-c:v','copy',str(video)],check=True)
        clips.append((video,n/60));records.append({'name':name,'video':str(path),'frames':n,'sha256':m.digest(path)})
    listing=temp/'concat.txt';listing.write_text(''.join("file '%s'\nduration %.9f\n"%(p,d) for p,d in clips))
    output=REVIEW/'01_OPENING_REEL_01_TO_06_MOTION_V2.mp4'
    if not output.exists():
        subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-f','concat','-safe','0','-i',str(listing),'-i',str(Q/'music.m4a'),
            '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-t','17.4','-movflags','+faststart',str(output)],check=True)
    proof=inspect(output,1044);proof.update(video=str(output),clips=records,
        status='MOTION_AND_CAMERA_REVIEW_NOT_FINAL_CITY_OR_USER_VISUAL_PASS',
        scene='Existing city floor/shell/sign+Portal+Queen; heavy imported facade/car excluded for bounded memory',
        full_city_blocker='Repeated600MiB memory guard; earlier session/native interruption cause not proven',
        preserved='Original V1 full movie andREEL_07..17 unchanged')
    save(DEST/'motion_review_result.json',proof);print('MOTION_REVIEW_READY='+str(output),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','arms','wrists','seams','keyposes','camera','refine','legs','opening-final','walk-arms','walk-fists','walk-preview','capture','join','review-join']);parser.add_argument('--limit',type=int,default=6);parser.add_argument('--scene-profile',choices=['city','motion'],default='city');args=parser.parse_args()
    {'prepare':build,'arms':finish_arms,'wrists':finish_wrists,'seams':finish_seams,'keyposes':keypose_qa,'camera':refresh_camera,'refine':refine_visual_bundle,'legs':leg_clearance,'opening-final':finish_opening_only,'walk-arms':revise_walk_arms,'walk-fists':walk_fists,'walk-preview':walk_preview,'capture':lambda:capture(args.limit,args.scene_profile),'join':join,'review-join':review_join}[args.action]()
