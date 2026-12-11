"""Offline editorial Queen interaction; same rig, native Reel and alpha UI.

Not an implementation of SOLUM Editor or a new animation/render runtime.
"""
import argparse,json,subprocess,shutil,time
from pathlib import Path
import numpy as np
import queen_promo_film as film
import queen_portal_finish as portal
import queen_promo_opening_revision as p
from queen_motion_body_repair import read_pose,stable_chain,export
from queen_motion_skeleton_video import glb_tracks
from queen_motion_walk import slerp
from queen_motion_render import render,validate_receipts
from queen_motion_continuation_video import inspect
import reel

OUT=film.REVIEW/'EDITOR_V3'
START=17.4
FRAMES=264


def project(point,cam):
    eye=np.array(cam[:3]);forward=p.m.unit(np.array(cam[3:6])-eye);right=p.m.unit(np.cross(forward,cam[6:9]));up=np.cross(right,forward);v=np.array(point)-eye;depth=v@forward
    if depth<=.01:raise ValueError('INTERACTION_BEHIND_CAMERA')
    scale=640/np.tan(np.radians(cam[9])/2)
    return np.array([360+scale*(v@right)/depth,640-scale*(v@up)/depth])


def build():
    OUT.mkdir(exist_ok=False)
    rig=json.loads((film.Q/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};times=np.arange(FRAMES+1)/60;global_times=times+START
    tracks=glb_tracks(film.Q/'queen_trial.glb');bt,bq=read_pose(rig,tracks,[18.1]);ts=np.repeat(bt,FRAMES+1,axis=0);qs=np.repeat(bq,FRAMES+1,axis=0)
    _,finger_pose=read_pose(rig,tracks,[20.85]);source_actor=json.loads((film.Q/'queen_fixture.json').read_text());placement=np.array(source_actor['transform']).reshape(4,4,order='F')
    state={};cameras=[];hands=[];tips=[]
    rest_t=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']]);rest_q=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]);rest,_=p.m.fk(rig,rest_t,rest_q)
    long=p.m.unit(rest[n['index_03_r'],:3,3]-rest[n['hand_r'],:3,3]);across=rest[n['index_01_r'],:3,3]-rest[n['pinky_01_r'],:3,3];across=p.m.unit(across-long*(long@across));hand_frame=np.column_stack([long,across,np.cross(long,across)])
    base_world,_=p.m.fk(rig,bt[0],bq[0]);feet={s:base_world[n['foot_'+s],:3,3].copy() for s in ('l','r')};foot_rotation={s:base_world[n['foot_'+s],:3,:3].copy() for s in feet}
    for i,at in enumerate(global_times):
        t,q=ts[i],qs[i];w,_=p.m.fk(rig,t,q);basis=p.body_frame(w[n['thigh_r'],:3,3]-w[n['thigh_l'],:3,3],[0,1,0])
        bow=(.35+.65*float(p.ease((at-START)/.45)))*(1-float(p.ease((at-19.15)/.60)))
        breath=.005*np.sin((at-START)*2*np.pi*.65)
        press=np.exp(-((at-film.BELL_TIME)/.085)**2)
        parent=rig['bones'][n['pelvis']]['parent_joint_index'];t[n['pelvis']]+=np.linalg.solve(w[parent,:3,:3],basis@np.array([.005*np.sin((at-START)*2.2),breath,-.025*press]))
        w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n['spine_01'],portal.rotate_about(basis[:,0],-np.radians(45)*bow-.035*press)@w[n['spine_01'],:3,:3])
        w,_=p.m.fk(rig,t,q);shake=np.radians(10)*np.sin((at-17.65)*2*np.pi*1.6)*float(p.ease((at-17.55)/.2))*(1-float(p.ease((at-18.95)/.28)))
        p.set_world_rotation(rig,t,q,n['head'],portal.rotate_about(basis[:,1],shake)@portal.rotate_about(basis[:,0],np.radians(22)*bow)@w[n['head'],:3,:3])
        for s in feet:
            w,_=p.m.fk(rig,t,q);pole=w[n['thigh_'+s],:3,3]+basis@np.array([-.16 if s=='l' else .16,-.3,-.4]);stable_chain(rig,t,q,[n[b+'_'+s] for b in ('thigh','calf','foot')],feet[s],pole,state);p.set_world_rotation(rig,t,q,n['foot_'+s],foot_rotation[s])
        w,_=p.m.fk(rig,t,q);sh=w[n['upperarm_r'],:3,3];base=w[n['hand_r'],:3,3].copy();prepare=float(p.ease((at-18.9)/.35));swipe=float(p.ease((at-19.38)/.22));create=float(p.ease((at-19.75)/.55))
        goal=base*(1-prepare)+(sh+basis@np.array([.04,-.18,-.33]))*prepare
        goal+=basis@np.array([.37*swipe,.04*swipe,.11*swipe])
        goal=goal*(1-create)+(sh+basis@np.array([.12,-.20,-.37-.035*press]))*create
        pole=sh+basis@np.array([.27,-.23,-.05]);rotation=w[n['hand_r'],:3,:3].copy();stable_chain(rig,t,q,[n[b+'_r'] for b in ('upperarm','lowerarm','hand')],goal,pole,state);p.set_world_rotation(rig,t,q,n['hand_r'],rotation)
        for name,k in n.items():
            if name.endswith('_r') and name.startswith(('thumb_','index_','middle_','ring_','pinky_')):q[k]=slerp(q[k],finger_pose[0,k],create)
        if create:
            old=q[n['hand_r']].copy();finger_axis=basis@p.m.unit([0,-.65,-.76]);normal=-basis[:,1];across_target=p.m.unit(np.cross(normal,finger_axis));desired=np.column_stack([finger_axis,across_target,np.cross(finger_axis,across_target)])@hand_frame.T@rest[n['hand_r'],:3,:3]
            p.set_world_rotation(rig,t,q,n['hand_r'],desired);q[n['hand_r']]=slerp(old,q[n['hand_r']],create)
        w,_=p.m.fk(rig,t,q)
        axis=p.m.unit(w[n['index_01_r'],:3,3]-w[n['pinky_01_r'],:3,3])
        for name in ('index_02_r','index_03_r'):
            w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n[name],portal.rotate_about(axis,np.radians(14)*press)@w[n[name],:3,:3])
        w,_=p.m.fk(rig,t,q);head=(placement@np.r_[w[n['head'],:3,3],1])[:3];hand=(placement@np.r_[w[n['hand_r'],:3,3],1])[:3];tip=(placement@np.r_[w[n['index_03_r'],:3,3],1])[:3]
        if at<19.6:
            center=head+[0,-.42,.04];cam=np.r_[head+[0,.14,-2.65],center,0,1,0,42]
        else:
            # Deliberate close insert for create; front/high three-quarter.
            center=head+[.32,-.40,-.10];cam=np.r_[center+[-.50,.70,-2.10],center,0,1,0,42]
        cameras.append([float(times[i]),*cam.tolist()]);hands.append(project(hand,cam));tips.append(project(tip,cam))
    path=export(film.Q/'queen_trial.glb',OUT,rig,ts,qs,times);actor=json.loads((OUT/'queen_fixture.json').read_text());actor.update(transform=source_actor['transform'],animation=True,visibility_keys=[[0,True]],proof_retire_cold_source_buffers=True);p.save(OUT/'queen_fixture.json',actor)
    p.save(OUT/'camera.json',dict(schema='solum.vfx-presentation-poses/v1',keys=cameras))
    def hand_at(at):return np.array([np.interp(at,global_times,np.array(hands)[:,k]) for k in (0,1)])
    begin=hand_at(19.38);release=hand_at(19.46)-begin;velocity=(hand_at(19.4766667)-hand_at(19.4433333))/.0333334
    tip_at_press=tips[round((film.BELL_TIME-START)*60)];center=np.clip(tip_at_press,[230,360],[490,920])
    if np.linalg.norm(center-tip_at_press)>15:raise ValueError('BUTTON_ANCHOR_CLAMP_MISSES_FINGERTIP:'+str(tip_at_press))
    interactions=[dict(time=float(at),docs_hand_delta=(hand_at(min(at,19.46))-begin).tolist(),docs_release_delta=release.tolist(),docs_release_velocity=velocity.tolist(),create_center=center.tolist()) for at in global_times]
    p.save(OUT/'interaction.json',dict(keys=interactions,create_tip_at_press=tip_at_press.tolist(),create_anchor_error_pixels=float(np.linalg.norm(center-tip_at_press)),authority='Actual world FK projected through same captured camera; editorial button anchors, not gameplay collision'))
    p.save(OUT/'recipe.json',dict(actor_sha256=p.m.digest(path),camera_sha256=p.m.digest(OUT/'camera.json'),start=START,frames=FRAMES,bell=film.BELL_TIME,bell_authority='Candidate high-frequency onset21.352 from original soundtrack; perceived diamond timbre/sync requires continuous review',swipe=[19.38,19.46,19.6],camera='FRONT docs/head above button; create high front-left insert',known='Authored rig-preserving gestures, not source-identical human motion capture; no user visual acceptance yet'))
    print('EDITOR_READY',flush=True)


def point_hand():
    rig=json.loads((film.Q/'queen_animation.json').read_text())['rig'];n={b['name']:i for i,b in enumerate(rig['bones'])};tracks=glb_tracks(OUT/'queen_repaired.glb');times=tracks[('root','rotation')][0].astype(float)
    ts,qs=read_pose(rig,tracks,times);_,fist=read_pose(rig,glb_tracks(film.REVIEW/'WALK_FINISH/PORTAL_V15/queen_repaired.glb'),[3.5]);rest=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    cams=json.loads((OUT/'camera.json').read_text())['keys'];actor=json.loads((OUT/'queen_fixture.json').read_text());placement=np.array(actor['transform']).reshape(4,4,order='F');tips=[]
    for i,local in enumerate(times):
        at=START+local;u=float(p.ease((at-19.75)/.55));press=np.exp(-((at-film.BELL_TIME)/.085)**2);t,q=ts[i],qs[i]
        for name,k in n.items():
            if name.endswith('_r') and name.startswith(('thumb_','index_','middle_','ring_','pinky_')):q[k]=slerp(q[k],rest[k] if name.startswith('index_') else fist[0,k],u)
        w,_=p.m.fk(rig,t,q);axis=p.m.unit(w[n['index_01_r'],:3,3]-w[n['pinky_01_r'],:3,3])
        for name in ('index_02_r','index_03_r'):
            w,_=p.m.fk(rig,t,q);p.set_world_rotation(rig,t,q,n[name],portal.rotate_about(axis,np.radians(14)*press)@w[n[name],:3,:3])
        w,_=p.m.fk(rig,t,q);point=(placement@np.r_[w[n['index_03_r'],:3,3],1])[:3];tips.append(project(point,cams[i][1:]))
    dest=OUT/'point_export';dest.mkdir(exist_ok=False);path=export(film.Q/'queen_trial.glb',dest,rig,ts,qs,times);shutil.copy2(path,OUT/'queen_repaired.glb');actor['glb_sha256']=p.m.digest(path);p.save(OUT/'queen_fixture.json',actor)
    tip=tips[round((film.BELL_TIME-START)*60)];center=np.clip(tip,[230,360],[490,920])
    if np.linalg.norm(tip-center)>15:raise ValueError('POINTING_FINGER_BUTTON_OUT_OF_FRAME')
    doc=json.loads((OUT/'interaction.json').read_text());doc.update(create_tip_at_press=tip.tolist(),create_anchor_error_pixels=float(np.linalg.norm(tip-center)))
    for row in doc['keys']:row['create_center']=center.tolist()
    p.save(OUT/'interaction.json',doc);recipe=json.loads((OUT/'recipe.json').read_text());recipe.update(actor_sha256=actor['glb_sha256'],hand='Accepted closed middle/ring/pinky/thumb fromV15; extended index + bounded14deg distal flex atpress');p.save(OUT/'recipe.json',recipe);print('POINT_HAND_READY',flush=True)


def capture(qa=False,point_only=False):
    if qa:
        rig=json.loads((film.Q/'queen_animation.json').read_text())['rig'];samples=np.repeat([3.85,3.95] if point_only else [.7,1.7,2.05,3.95],4);ts,qs=read_pose(rig,glb_tracks(OUT/'queen_repaired.glb'),samples);dest=OUT/('QA2_SCENE' if point_only else 'QA_SCENE');dest.mkdir(exist_ok=False);path=export(film.Q/'queen_trial.glb',dest,rig,ts,qs,np.arange(len(samples))/60)
        actor=json.loads((OUT/'queen_fixture.json').read_text());actor.update(glb=str(path),glb_sha256=p.m.digest(path));p.save(dest/'queen_fixture.json',actor)
        cam=json.loads((OUT/'camera.json').read_text());keys=np.array(cam['keys']);p.save(dest/'camera.json',dict(schema=cam['schema'],keys=[[i/60,*keys[round(at*60),1:]] for i,at in enumerate(samples)]))
        render(dest/'queen_fixture.json',dest/'camera.json',OUT/('QA2_CAPTURE' if point_only else 'QA_CAPTURE'),len(samples),0,100,False,45,-.16,'neutral',500);return
    gate=json.loads((OUT/'qa_review.json').read_text())
    if not gate.get('permit_render') or gate['actor_sha256']!=p.m.digest(OUT/'queen_repaired.glb') or gate['camera_sha256']!=p.m.digest(OUT/'camera.json'):raise ValueError('EDITOR_VISUAL_GATE_REQUIRED')
    for name in ('mesh_docs.json','mesh_create.json'):
        mesh=json.loads((OUT/name).read_text())
        if mesh['glb_sha256']!=gate['actor_sha256'] or any(mesh['intersecting_frame_counts'].values()):raise ValueError('EDITOR_MESH_GATE_FAILED:'+name)
    for start in range(0,FRAMES,90):
        dest=OUT/('WINDOW_%03d'%start);count=min(90,FRAMES-start)
        p.save(OUT/'job.json',dict(stage='RENDERING',window=start,output=str(film.D/'SOLUM_EDITOR_V3.mp4')))
        if dest.exists():validate_receipts(json.loads((dest/'process_exit_receipt.json').read_text()),json.loads((dest/'recorded_render_receipt.json').read_text()),count)
        else:
            # Wait only before admission; never weaken existing memory guards
            # or repeat a failed native execution. Bounded30s for transient RAM.
            for attempt in range(6):
                if reel.available_kib()>=1400*1024:break
                p.save(OUT/'job.json',dict(stage='WAITING_PREFLIGHT_RAM',window=start,attempt=attempt,minimum_kib=1400*1024));time.sleep(5)
            render(OUT/'queen_fixture.json',OUT/'camera.json',dest,count,start/60,100,False,45,-.16,'neutral',500)
    compose()


def compose():
    from PIL import Image
    windows=[OUT/('WINDOW_%03d'%s)/'Reel.mp4' for s in range(0,FRAMES,90)];out=film.D/'SOLUM_EDITOR_V3.mp4';partial=OUT/'editor.partial.mp4'
    interactions=json.loads((OUT/'interaction.json').read_text())['keys'];frame=0
    encoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-f','rawvideo','-pix_fmt','rgb24','-s','720x1280','-r','60','-i','pipe:0','-ss',str(START),'-i',str(film.Q/'music.m4a'),'-map','0:v','-map','1:a','-t',str(FRAMES/60),'-c:v','libx264','-threads','1','-preset','veryfast','-crf','18','-c:a','aac','-movflags','+faststart',str(partial)],stdin=subprocess.PIPE)
    try:
        for file in windows:
            decoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(file),'-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE)
            try:
                for _ in range(min(90,FRAMES-frame)):
                    image=Image.frombytes('RGB',(720,1280),film.frame_bytes(decoder.stdout,720*1280*3));image=film.ui(image,START+frame/60,[],film.TELEGRAM,interactions[frame]);encoder.stdin.write(image.tobytes());frame+=1
                decoder.stdout.close();decoder.wait(timeout=15)
                if decoder.returncode:raise ValueError('EDITOR_DECODE_FAILED')
            finally:film.stop_child(decoder)
        encoder.stdin.close();encoder.wait(timeout=30)
        if encoder.returncode:raise ValueError('EDITOR_ENCODE_FAILED')
    finally:
        if not encoder.stdin.closed:encoder.stdin.close()
        film.stop_child(encoder)
    proof=inspect(partial,FRAMES)
    if out.exists():raise FileExistsError(out)
    shutil.move(str(partial),out);p.save(OUT/'delivery.json',dict(video=str(out),proof=proof,status='USER_REVIEW_REQUIRED',scope='17.4..21.8 ONLY; not new42s master'))
    full_movie(out)


def full_movie(editor_video):
    """Reuse accepted prefix; re-edit later source shots to remove burnt UI arrows."""
    film.REVIEW=OUT
    p.save(OUT/'job.json',dict(stage='EDITING_LATER_WITHOUT_ARROWS',output=str(film.D/'SOLUM_FULL_VIDEO_V3.mp4')))
    later=OUT/'later_no_arrows.mp4'
    film.encode_moment(film.shots(),1308,2546,later,film.TELEGRAM,[])
    prefix=film.REVIEW.parent/'WALK_FINISH/PORTAL_V15/01_TO_PORTAL.mp4'
    output=film.D/'SOLUM_FULL_VIDEO_V3.mp4'
    graph='[0:v]setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[2:v]setpts=PTS-STARTPTS[c];[a][b][c]concat=n=3:v=1:a=0[v]'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-filter_complex_threads','1','-i',str(prefix),'-i',str(editor_video),'-i',str(later),'-i',str(film.Q/'music.m4a'),'-filter_complex',graph,'-map','[v]','-map','3:a','-t',str(2546/60),'-c:v','libx264','-threads','1','-preset','veryfast','-crf','18','-c:a','aac','-movflags','+faststart',str(output)],check=True)
    proof=inspect(output,2546)
    p.save(OUT/'full_delivery.json',dict(video=str(output),proof=proof,editor_scene=str(editor_video),status='USER_REVIEW_REQUIRED',known='Prefix V15 reused; last city gap/ready code-only changes intentionally not regenerated. Existing later dances/VFX unchanged except removal of editorial arrows. UI is film montage, not engine feature.'))
    removed=0
    for folder in [OUT/'QA_CAPTURE',OUT/'QA_SCENE',OUT/'QA2_CAPTURE',OUT/'QA2_SCENE',OUT/'point_export',*(OUT/('WINDOW_%03d'%s) for s in range(0,FRAMES,90))]:
        for file in folder.rglob('*'):
            if file.is_file() and (file.suffix.lower() in ('.png','.jpg','.mp4','.rgba','.raw') or (folder.name in ('QA_SCENE','QA2_SCENE','point_export') and file.suffix=='.glb')):
                removed+=file.stat().st_size;file.unlink()
    p.save(OUT/'job.json',dict(stage='COMPLETE_USER_REVIEW_REQUIRED',output=str(output),temporary_removed_bytes=removed))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['build','qa','movie','compose','point','qa-point']);args=parser.parse_args()
    try:dict(build=build,qa=lambda:capture(True),movie=capture,compose=compose,point=point_hand,**{'qa-point':lambda:capture(True,True)})[args.action]()
    except BaseException as error:
        if OUT.exists():p.save(OUT/'job.json',dict(stage='FAILED',OWNER='QueenEditorOffline',REASON_CODE=type(error).__name__,INPUT_STATE=args.action,EXPECTED='bounded valid action',ACTUAL=str(error),ACTION_TAKEN='PRESERVE_OUTPUTS_NO_BLIND_RETRY'))
        raise
