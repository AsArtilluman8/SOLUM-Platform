"""Bounded V12 chest contact / breath; accepted V11 locomotion unchanged.

Offline film authoring only. Existing renderer and actual skinned surfaces.
Foot close-up reuses existing decoded frames, never re-renders them.
"""
import argparse,json,shutil,subprocess,time
import numpy as np
import queen_walk_finish as f
from queen_motion_walk import slerp
from queen_motion_continuation_video import inspect

SOURCE=f.OUT
OUT=SOURCE.with_name('CANDIDATE_V13')


def hold(at):
    return float(f.p.ease((at-.70)/.48))*(1-float(f.p.ease((at-2.05)/.50)))


def inhale(at):
    return float(f.p.ease((at-1.15)/.40))*(1-float(f.p.ease((at-1.65)/.45)))


def chest_frame(side,basis):
    # Breast surface protrudes toward the centre: fingers must follow that
    # tangent, not enter the chest from a flat lateral palm plane.
    long=f.p.m.unit(np.array([1 if side=='l' else -1,.10,-.70]))
    normal=np.array([0,0,1 if side=='l' else -1.]);normal=f.p.m.unit(normal-long*(normal@long))
    return basis@np.column_stack([long,np.cross(normal,long),normal])


def front_walk_camera(at,pose):
    """Authoring-only front operator arc; accepted feet/rear remain exact.

    V13's small sin offset kept nearly the same subject-relative angle.
    Explicit angular keys now cross the front axis and change distance, with
    C1 interpolation. Reference-informed composition, not recovered tracking.
    """
    pose=np.asarray(pose,float).copy()
    if not 3.<=at<4.8333333:return pose
    angle,distance,eye_y=f.monotone_keys(float(at),[
        [3.,.18,2.44,1.60],[3.4,.34,2.37,1.62],
        [3.95,.52,2.30,1.65],[4.4,.12,2.40,1.61],
        [4.8333333,-.12,2.50,1.58]])
    cx,_,cz=pose[3:6]
    pose[:3]=[cx+distance*np.sin(angle),eye_y,cz-distance*np.cos(angle)]
    return pose


def refresh_camera():
    if (OUT/'SHORT_01').exists() or (OUT/'delivery_receipt.json').exists():
        raise ValueError('CAMERA_REVISION_REQUIRES_NEW_OUTPUT_VERSION_EXISTING_CAPTURE_IMMUTABLE')
    camera=json.loads((SOURCE/'camera_review.json').read_text());keys=np.array(camera['keys'],float);original=keys.copy()
    lo,hi=3.,4.8333333;mask=(keys[:,0]>=lo)&(keys[:,0]<hi)
    for i in np.flatnonzero(mask):keys[i,1:]=front_walk_camera(float(keys[i,0]),keys[i,1:])
    if not np.array_equal(keys[~mask],original[~mask]):raise ValueError('CAMERA_CHANGED_ACCEPTED_SHOTS')
    camera['keys']=keys.tolist();camera['authority']='Front explicit angular operator arc3..4.8333; other V11shots unchanged; not measured reference camera recovery'
    f.p.save(OUT/'camera_review.json',camera)


def key_capture():
    f.render(OUT/'scene_fixture.json',OUT/'camera_review.json',OUT/'SHORT_02',90,1.5,100,False,45,-.16,'city-day',560)


def light_key():
    # Explicit diagnostic composition only, never splice this into final city.
    root=json.loads((SOURCE/'CITY/scene_fixture.json').read_text())
    root['child_fixture']=str(OUT/'FIXTURES/door_fixture.json')
    root['provenance']='KEYPOSE_DIAGNOSTIC_ONLY: facade/car omitted to inspect chest pose below current memory limit; not delivery footage'
    f.p.save(OUT/'key_diagnostic_scene.json',root)
    f.render(OUT/'key_diagnostic_scene.json',OUT/'camera_review.json',OUT/'KEY_DIAGNOSTIC',12,1.5,100,False,45,-.16,'city-day',560)


def queued_finish():
    for name in ('SHORT_01','SHORT_02'):
        candidate=OUT/name
        if candidate.exists() and not (candidate/'process_exit_receipt.json').exists() and not (candidate/'Reel.mp4').exists():
            candidate.rename(OUT/('FAILED_PREFLIGHT_'+name))
    failed=OUT/'SHORT_02'
    if failed.exists():
        receipt=json.loads((failed/'preview_receipt.json').read_text())
        if receipt.get('failure')=='QUEEN_PREVIEW_MEMORY_GUARD':failed.rename(OUT/'FAILED_MEMORY_SHORT_02')
    for attempt in range(60):
        available=next(int(line.split()[1]) for line in __import__('pathlib').Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
        if available>=1800000:
            finish();return
        f.p.save(OUT/'render_job.json',dict(stage='WAITING_FOR_MEMORY_NO_GPU_RUNNING',available_kib=available,required_kib=1800000,wait_attempt=attempt,max_attempts=60,output=str(f.p.T.parent/'SOLUM_TURN_WALK_V13_AB.mp4')))
        time.sleep(10)
    raise RuntimeError('FULL_CITY_MEMORY_PREFLIGHT_TIMEOUT_NO_GPU_RETRY')


def thumb_close():
    rig=json.loads((f.p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    tracks=f.glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float)
    qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy()
    for i,at in enumerate(times):
        if at<2.8:continue
        weight=float(f.p.ease((at-2.8)/.25))
        for side in ('l','r'):
            w,_=f.p.m.fk(rig,ts[i],qs[i]);k=n['thumb_03_'+side];previous=n['thumb_02_'+side]
            direction=f.p.m.unit(w[k,:3,3]-w[previous,:3,3]);toward=f.p.m.unit(w[n['index_01_'+side],:3,3]-w[k,:3,3])
            axis=f.p.m.unit(np.cross(direction,toward));x,y,z=axis;cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            angle=np.radians(28)*weight;rot=np.eye(3)+np.sin(angle)*cross+(1-np.cos(angle))*(cross@cross)
            f.p.set_world_rotation(rig,ts[i],qs[i],k,rot@w[k,:3,:3])
    allowed=[n['thumb_03_l'],n['thumb_03_r']];other=[j for j in range(len(n)) if j not in allowed]
    if not np.array_equal(before[:,other],qs[:,other]):raise ValueError('THUMB_CHANGED_OTHER_BONES')
    temp=OUT/'thumb_export';temp.mkdir(exist_ok=False);path=f.export(f.p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=f.p.m.digest(OUT/'queen_repaired.glb');f.p.save(OUT/'queen_fixture.json',actor)
    audit=json.loads((OUT/'chest_audit.json').read_text());audit.update(actor_sha256=actor['glb_sha256'],walk_preservation='All accepted walk bones exact except user-requested distal thumb03 curl28deg toward index; no arm/wrist/leg/root change');f.p.save(OUT/'chest_audit.json',audit)
    print('DISTAL_THUMB_READY',flush=True)


def head_and_spacing():
    rig=json.loads((f.p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=f.glb_tracks(OUT/'queen_repaired.glb')
    times=tracks[('root','rotation')][0].astype(float);ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float);qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=f.p.m.fk(rig,bt,bq);rb=f.p.body_frame(rest[n['thigh_r'],:3,3]-rest[n['thigh_l'],:3,3],[0,1,0]);state={}
    for i,at in enumerate(times):
        if at>=4.8333333:continue
        t,q=ts[i],qs[i];w,_=f.p.m.fk(rig,t,q);basis=f.p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        if .7<at<2.55:
            weight=hold(at)
            for side in ('l','r'):
                w,_=f.p.m.fk(rig,t,q);hand=n['hand_'+side];rotation=w[hand,:3,:3].copy()
                goal=w[hand,:3,3]+basis@np.array([(-.03 if side=='l' else .03)*weight,0,0])
                f.stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],goal,w[n['lowerarm_'+side],:3,3],state);f.p.set_world_rotation(rig,t,q,hand,rotation)
        yaw,pitch=f.monotone_keys(float(at),[[0,-25,0],[.45,-35,-2],[1.2,-28,-2],[2.,-25,-1],[2.6,-12,0],[3.05,-6,0],[3.5,-14,0],[3.95,-25,0],[4.4,-20,0],[4.8333333,-12,0]])
        weight=1-float(f.p.ease((at-4.5)/.3333333))
        for bone,part in [('neck_01',.40),('neck_02',.70),('head',1.)]:
            k=n[bone];original=q[k].copy();angle=np.radians(pitch)*part;c,s=np.cos(angle),np.sin(angle);rx=np.array([[1,0,0],[0,c,-s],[0,s,c]])
            desired=basis@f.p.ry(np.radians(yaw)*part)@rx@rb.T@rest[k,:3,:3]
            f.p.set_world_rotation(rig,t,q,k,desired);q[k]=slerp(original,q[k],weight)
    if not np.array_equal(qs[times>=4.8333333],before[times>=4.8333333]):raise ValueError('HEAD_CHANGED_ACCEPTED_REAR')
    temp=OUT/'head_export';temp.mkdir(exist_ok=False);path=f.export(f.p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb')
    actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=f.p.m.digest(OUT/'queen_repaired.glb');f.p.save(OUT/'queen_fixture.json',actor)
    audit=json.loads((OUT/'chest_audit.json').read_text());audit.update(actor_sha256=actor['glb_sha256'],head='Reference-informed side-look keys across neck/head0..4.833; feet/rear unchanged, authored not mocap',palm_spacing='3cm outward per side after native keypose showed central clasp');f.p.save(OUT/'chest_audit.json',audit)
    print('HEAD_AND_SPACING_READY',flush=True)


def hand_safety():
    """Conservative whole-hand envelope, after local palm fitting.

    Palm-only depth cannot certify finger clearance on a curved chest.
    Preserve existing rotation/gesture; translate IK endpoint only outward.
    """
    rig=json.loads((f.p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    tracks=f.glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float)
    qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy()
    surface=f.load_skin_surface(f.p.m.SOURCE/'queen_trial.glb',rig);torso=f.skin_region(surface,[i for name,i in n.items() if name.startswith('spine_')])
    hands={s:f.skin_region(surface,[i for name,i in n.items() if name.endswith('_'+s) and name.startswith(('hand_','thumb_','index_','middle_','ring_','pinky_'))]) for s in ('l','r')};state={};shifts=[]
    for i,at in enumerate(times):
        if not .7<at<2.85:continue
        t,q=ts[i],qs[i];w,_=f.p.m.fk(rig,t,q);basis=f.p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);center=w[n['spine_03'],:3,3]
        for side in ('l','r'):
            total=0.;w,_=f.p.m.fk(rig,t,q);hand=n['hand_'+side];rotation=w[hand,:3,:3].copy();elbow=w[n['lowerarm_'+side],:3,3].copy()
            for _ in range(3):
                w,_=f.p.m.fk(rig,t,q);chest=(f.p.skin_vertices(torso,w)-center)@basis;hv=(f.p.skin_vertices(hands[side],w)-center)@basis
                patch=chest[(chest[:,0]>=hv[:,0].min()-.005)&(chest[:,0]<=hv[:,0].max()+.005)&(chest[:,1]>=hv[:,1].min()-.005)&(chest[:,1]<=hv[:,1].max()+.005)]
                if len(patch)<8:break
                shift=min(0.,float(patch[:,2].min()-.003-hv[:,2].max()))
                if shift>=-.0001:break
                total-=shift
                f.stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],w[hand,:3,3]+basis@np.array([0,0,shift]),elbow,state)
                f.p.set_world_rotation(rig,t,q,hand,rotation)
            shifts.append(total)
    if not np.array_equal(qs[180:],before[180:]):raise ValueError('SAFETY_CHANGED_WALK')
    temp=OUT/'safety_export';temp.mkdir(exist_ok=False);path=f.export(f.p.m.SOURCE/'queen_trial.glb',temp,rig,ts,qs,times)
    shutil.copy2(path,OUT/'queen_repaired.glb');actor=json.loads((OUT/'queen_fixture.json').read_text());actor['glb_sha256']=f.p.m.digest(OUT/'queen_repaired.glb');f.p.save(OUT/'queen_fixture.json',actor)
    audit=json.loads((OUT/'chest_audit.json').read_text());audit.update(actor_sha256=actor['glb_sha256'],whole_hand_safety_max_shift_m=max(shifts),palm_only_samples_historical_before_safety=True);f.p.save(OUT/'chest_audit.json',audit)
    print('WHOLE_HAND_SAFETY_READY',flush=True)


def finish():
    f.p.save(OUT/'render_job.json',dict(stage='RUNNING',output=str(f.p.T.parent/'SOLUM_TURN_WALK_V13_AB.mp4')))
    mesh=json.loads((OUT/'mesh_final.json').read_text())
    if mesh['glb_sha256']!=f.p.m.digest(OUT/'queen_repaired.glb'):raise ValueError('CHEST_MESH_ACTOR_IDENTITY_MISMATCH')
    if any(mesh['intersecting_frame_counts'].values()):raise ValueError('CHEST_MESH_GATE_FAILED')
    rows=[('SHORT_01',0,90),('SHORT_02',90,90),('SHORT_03',180,90),('SHORT_04',270,19),('SHORT_06',402,90),('SHORT_07',492,76)]
    for name,start,count in rows:
        dest=OUT/name
        if dest.exists():f.validate_receipts(json.loads((dest/'process_exit_receipt.json').read_text()),json.loads((dest/'recorded_render_receipt.json').read_text()),count)
        else:f.render(OUT/'scene_fixture.json',OUT/'camera_review.json',dest,count,start/60,100,False,45,-.16,'city-day',500)
        print('CHANGED_WINDOW_READY='+name,flush=True)
        f.p.save(OUT/'render_job.json',dict(stage='CAPTURING',last_completed=name,output=str(f.p.T.parent/'SOLUM_TURN_WALK_V13_AB.mp4')))
    # Reuse every accepted foot/rear frame fromV11; no new GPU execution.
    inputs=[v for name,_,_ in rows for v in ('-i',str(OUT/name/'Reel.mp4'))]
    inputs+=['-i',str(SOURCE/'01_TURN_WALK.mp4')]
    graph='[6:v]trim=start_frame=289:end_frame=402,setpts=PTS-STARTPTS[old];[0:v][1:v][2:v][3:v][old][4:v][5:v]concat=n=7:v=1:a=0[v]'
    video=OUT/'01_TURN_WALK.mp4'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-filter_complex_threads','1',*inputs,'-filter_complex',graph,'-map','[v]','-an','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-movflags','+faststart',str(video)],check=True)
    proof=inspect(video,568)
    f.OUT=OUT;f.compare()
    dest=f.p.T.parent/'SOLUM_TURN_WALK_V13_AB.mp4'
    if dest.exists():raise FileExistsError(dest)
    shutil.move(OUT/'02_REFERENCE_AB.mp4',dest)
    proof.update(output=str(dest),source=str(SOURCE),reused_original_frame_range=[289,401],new_frames=455,
        preserved='Accepted locomotion except distal thumb curl; foot native frames reused, rear camera exact but new thumb needs rerender',status='USER_VISUAL_REVIEW_REQUIRED')
    f.p.save(OUT/'delivery_receipt.json',proof)
    f.p.save(OUT/'render_job.json',dict(stage='COMPLETE_REQUIRES_USER_VISUAL_REVIEW',output=str(dest),frames=568,seconds=568/60))
    print('DELIVERED='+str(dest),flush=True)


def build():
    OUT.mkdir(exist_ok=False)
    rig=json.loads((f.p.m.SOURCE/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])}
    tracks=f.glb_tracks(SOURCE/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts=np.stack([tracks[(b['name'],'translation')][1] for b in rig['bones']],axis=1).astype(float)
    qs=np.stack([tracks[(b['name'],'rotation')][1] for b in rig['bones']],axis=1).astype(float);before=qs.copy()
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=f.p.m.fk(rig,bt,bq)
    surface=f.load_skin_surface(f.p.m.SOURCE/'queen_trial.glb',rig)
    torso=f.skin_region(surface,[i for name,i in n.items() if name.startswith('spine_')])
    palms={s:f.skin_region(surface,[n['hand_'+s]]) for s in ('l','r')}
    fullhands={s:f.skin_region(surface,[i for name,i in n.items() if name.endswith('_'+s) and name.startswith(('hand_','thumb_','index_','middle_','ring_','pinky_'))]) for s in ('l','r')}
    frames={}
    for side in ('l','r'):
        long=f.p.m.unit(rest[n['middle_01_'+side],:3,3]-rest[n['hand_'+side],:3,3]);across=rest[n['index_01_'+side],:3,3]-rest[n['pinky_01_'+side],:3,3]
        across=f.p.m.unit(across-long*(across@long));frames[side]=np.column_stack([long,across,np.cross(long,across)])
    state={};audit=[]
    for i,at in enumerate(times):
        if not .7<at<2.85:continue
        weight=hold(at);t=ts[i];q=qs[i];original=q.copy();w,_=f.p.m.fk(rig,t,q)
        basis=f.p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0]);center=w[n['spine_03'],:3,3]
        # Single breath: physically lift shoulder endpoints through clavicle
        # rotation, then solve palms back onto the moving chest.
        for side in ('l','r'):
            w,_=f.p.m.fk(rig,t,q);cl=n['clavicle_'+side];sh=n['upperarm_'+side]
            a=w[sh,:3,3]-w[cl,:3,3];raised=a+basis@np.array([0,.024*inhale(at),0])
            f.p.set_world_rotation(rig,t,q,cl,f.p.m.arc(a,raised)@w[cl,:3,:3])
        for side in ('l','r'):
            hand=n['hand_'+side];w,_=f.p.m.fk(rig,t,q)
            desired=chest_frame(side,basis)@frames[side].T@rest[hand,:3,:3]
            f.p.set_world_rotation(rig,t,q,hand,desired)
            for name,k in n.items():
                if name.endswith('_'+side) and name.startswith(('thumb_','index_','middle_','ring_','pinky_')):q[k]=bq[k]
            w,_=f.p.m.fk(rig,t,q);palm=(f.p.skin_vertices(palms[side],w)-center)@basis
            wrist=w[hand,:3,3].copy();palm_center=np.median(palm,axis=0)
            delta=np.array([(-.095 if side=='l' else .095)-palm_center[0],.075+.006*inhale(at)-palm_center[1],0])
            elbow=w[n['lowerarm_'+side],:3,3]+basis@np.array([.025 if side=='l' else -.025,-.015,.045])
            f.stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],wrist+basis@delta,elbow,state)
            # Match local front depth using actual palm vertices, not fingers.
            for iteration in range(3):
                f.p.set_world_rotation(rig,t,q,hand,desired);w,_=f.p.m.fk(rig,t,q)
                chest=(f.p.skin_vertices(torso,w)-center)@basis
                palm=(f.p.skin_vertices(palms[side],w)-center)@basis
                pc=np.median(palm,axis=0)
                patch=chest[(abs(chest[:,0]-pc[0])<.035)&(abs(chest[:,1]-pc[1])<.035)]
                if len(patch)<8:raise ValueError('PALM_CHEST_PATCH_MISSING:'+str((at,side)))
                depth=float(np.quantile(patch[:,2],.08));gap=.003-.0015*inhale(at)
                shift=float(np.clip(depth-gap-np.max(palm[:,2]),-.15,.15))
                f.stable_chain(rig,t,q,[n[b+'_'+side] for b in ('upperarm','lowerarm','hand')],w[hand,:3,3]+basis@np.array([0,0,shift]),elbow,state)
            f.p.set_world_rotation(rig,t,q,hand,desired)
            # Blend the whole authored pose, not a leftover world-space offset.
            changed=[k for name,k in n.items() if name.endswith('_'+side) and name.startswith(('upperarm_','lowerarm_','hand_','thumb_','index_','middle_','ring_','pinky_'))]
            for k in changed:q[k]=slerp(original[k],q[k],weight)
            if weight>.99 and i%6==0:
                w,_=f.p.m.fk(rig,t,q);pv=(f.p.skin_vertices(palms[side],w)-center)@basis
                audit.append(dict(time=float(at),side=side,palm_center=np.median(pv,axis=0).tolist(),depth_gap_m=float(depth-pv[:,2].max())))
        if i%60==0:print('CHEST_FRAME='+str(i),flush=True)
    allowed=[i for name,i in n.items() if name.startswith(('clavicle_','upperarm_','lowerarm_','hand_','thumb_','index_','middle_','ring_','pinky_'))]
    other=[i for i in range(len(n)) if i not in allowed]
    if not np.array_equal(before[:,other],qs[:,other]) or not np.array_equal(before[180:],qs[180:]):raise ValueError('V12_CHANGED_ACCEPTED_WALK')
    path=f.export(f.p.m.SOURCE/'queen_trial.glb',OUT,rig,ts,qs,times)
    actor=json.loads((SOURCE/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=f.p.m.digest(path));f.p.save(OUT/'queen_fixture.json',actor)
    # Reuse same city assets, replace actor fixture reference recursively.
    def clone(path):
        original=json.loads(path.read_text())
        if path==SOURCE/'queen_fixture.json':return OUT/'queen_fixture.json'
        dest=OUT/'FIXTURES'/path.name;dest.parent.mkdir(exist_ok=True)
        for key in ('child_fixture','fixture'):
            if key in original and isinstance(original[key],str) and original[key].endswith('.json'):
                original[key]=str(clone(__import__('pathlib').Path(original[key])))
        # Most fixture chains use child_fixture; arbitrary authored data unchanged.
        f.p.save(dest,original);return dest
    scene=clone(SOURCE/'CITY/scene_fixture.json')
    f.p.save(OUT/'scene_fixture.json',json.loads(scene.read_text()))
    refresh_camera()
    f.p.save(OUT/'chest_audit.json',dict(samples=audit,actor_sha256=f.p.m.digest(path),walk_exactly_preserved=True,
        camera='Front walking gentle arc only; rear and foot shots unchanged',
        limitations='Local chest/palm skin depth contact, not deformable soft tissue or whole-palm adhesion',status='REQUIRES_MESH_KEYPOSE_AND_USER_REVIEW'))
    print('CHEST_BUILD_READY',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','camera','safety','thumb','head','key','light-key','finish','queued-finish'],default='build',nargs='?');args=parser.parse_args()
    try:
        {'build':build,'camera':refresh_camera,'safety':hand_safety,'thumb':thumb_close,'head':head_and_spacing,'key':key_capture,'light-key':light_key,'finish':finish,'queued-finish':queued_finish}[args.action]()
    except BaseException as error:
        if OUT.exists():
            receipt=dict(OWNER='queen_chest_finish',REASON_CODE=type(error).__name__,INPUT_STATE=args.action,EXPECTED='bounded job complete',ACTUAL=str(error),ACTION_TAKEN='STOP_PRESERVE_EXISTING_OUTPUTS')
            f.p.save(OUT/'render_job_error.json',receipt)
            if args.action in ('finish','queued-finish'):f.p.save(OUT/'render_job.json',dict(stage='FAILED',receipt=receipt))
        raise
