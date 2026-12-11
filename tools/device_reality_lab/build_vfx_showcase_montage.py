#!/usr/bin/env python3
"""One bounded director: plan -> cached sequential native captures -> montage.

No frame folders created by editing, no Editor job, APK/native build or second
renderer. Capture failures preserve evidence; unchanged completed clips reuse
only a matching provenance receipt. Music listening is a separate release gate.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from package_recorded_vfx_overlay import resource_closure

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path('/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_owner_adaptation_v1')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def validate(plan):
    if plan.get('schema') != 'solum.vfx-showcase-director/v1': raise ValueError('DIRECTOR_SCHEMA')
    if plan['raster'] != [720,1280] or plan['fps'] != 60: raise ValueError('NATIVE_PORTRAIT_60_REQUIRED')
    shots = plan['shot_phrase']; count = sum(s['frames'] for s in shots)
    if count != plan['audio']['phrase_frames']: raise ValueError('AUDIO_EDIT_LENGTH_MISMATCH')
    if sorted(plan['second_phrase_order']) != list(range(len(shots))): raise ValueError('SHOT_PERMUTATION')
    if plan['audio']['repetitions'] != 2 or not 25 <= 2*count/60 <= 30: raise ValueError('DELIVERY_DURATION')
    for shot in shots:
        if shot['clip'] not in plan['clips']: raise ValueError('CLIP_MISSING')
        if not isinstance(shot['frames'],int) or shot['frames']<=0: raise ValueError('SHOT_FRAME_COUNT')
        if not math.isfinite(shot['source_start']) or shot['source_start']<0: raise ValueError('SOURCE_START')
    for name, clip in plan['clips'].items():
        if not name.isalnum() or Path(clip['binding']).name != clip['binding']: raise ValueError('UNSAFE_CLIP_PATH')
    return count


def camera(plan, clip):
    keys = [[t,0,clip['target_y'],0,clip['yaw'],clip['elevation'],clip[distance],clip['fov']]
            for t,distance in plan['camera_events']]
    return dict(schema='solum.vfx-presentation-camera/v1', keys=keys)


def probe(video):
    result = run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',video],capture_output=True,text=True)
    data = json.loads(result.stdout)
    return next(s for s in data['streams'] if s['codec_type']=='video')


def capture(plan, directory):
    for name, clip in plan['clips'].items():
        assets = RUNTIME / ('owner_render_assets' if clip.get('owner_assets') else 'catalog_render_assets')
        binding = assets / 'assets/env/p63/vfx/imported_layer' / clip['binding']
        shot = directory / 'cameras' / (name+'.json')
        shot.parent.mkdir(parents=True,exist_ok=True)
        shot.write_text(json.dumps(camera(plan,clip),indent=2)+'\n')
        output = directory / 'clips' / name
        members=resource_closure(assets,binding)
        closure={key:digest for key,(_,digest) in sorted(members.items())}
        code_files=sorted((ROOT/'tools/device_reality_lab/probes').glob('*.java'))
        code_files+=sorted((ROOT/'tools/device_reality_lab').glob('*vfx*.sh'))
        code_files.append(ROOT/'tools/device_reality_lab/package_recorded_vfx_overlay.py')
        identity = dict(binding_sha256=sha(binding), camera_sha256=sha(shot), resources=closure,
            presentation_code={str(p.relative_to(ROOT)):sha(p) for p in code_files},
            native_sha256=sha(ROOT/'_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so'),
            runner_sha256=sha(ROOT/'tools/device_reality_lab/run_vfx_visual_proof.sh'),
            core_sha256=sha(ROOT/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java'))
        marker = output / 'director_cache.json'; video=output/'projectile_proof.mp4'
        if marker.exists() and video.exists():
            saved=json.loads(marker.read_text())
            if saved.get('identity')==identity and saved.get('video_sha256')==sha(video):
                print('REUSE_COMPLETE_CAPTURE='+name,flush=True); continue
        # Never overwrite partial/old evidence while retrying a new identity.
        if output.exists(): raise ValueError('CAPTURE_DIRECTORY_EXISTS_WITHOUT_MATCHING_CACHE:'+str(output))
        env=os.environ.copy(); env['SOLUM_VFX_PRESENTATION_CLIP_SECONDS']='4.6'
        env.pop('SOLUM_VFX_RECORDED_SINGLE_FRAME',None)
        run(['bash',ROOT/'tools/device_reality_lab/run_vfx_showcase_capture.sh',clip['binding'],shot,output,assets],cwd=ROOT,env=env)
        receipt=json.loads((output/'process_exit_receipt.json').read_text())
        if receipt['ACTUAL']!=0 or receipt['CAPTURE_COMPLETE']!=1 or receipt['LAST_CLEANUP_STAGE']!='COMPLETE':
            raise ValueError('NATIVE_CAPTURE_NOT_COMPLETE:'+name)
        render=json.loads((output/'recorded_render_receipt.json').read_text())
        if not render.get('restore_matches_source') or render.get('source_selected_frames') is not None:
            raise ValueError('RESTORATION_OR_FULL_SOURCE_NOT_PROVEN:'+name)
        stream=probe(video)
        if (stream['width'],stream['height'])!=(720,1280) or stream['r_frame_rate']!='60/1':
            raise ValueError('NATIVE_RASTER_OR_SOURCE_CADENCE:'+name)
        marker.write_text(json.dumps(dict(identity=identity,video_sha256=sha(video),
            authority='REAL_CAPTURE_PRESENTATION_NOT_SOURCE_VISUAL_PARITY'),indent=2)+'\n')


def assemble(plan,directory):
    shots=plan['shot_phrase']; sequences=[list(range(len(shots))),plan['second_phrase_order']]
    edit=directory/'edit';edit.mkdir(parents=True,exist_ok=True)
    paths=[]; manifest=[]
    for passage, order in enumerate(sequences):
        for slot,index in enumerate(order):
            shot=shots[index]; frame_count=shots[slot]['frames']
            video=directory/'clips'/shot['clip']/'projectile_proof.mp4'
            marker=video.parent/'director_cache.json'
            if not marker.exists() or json.loads(marker.read_text())['video_sha256']!=sha(video):
                raise ValueError('UNCERTIFIED_CAPTURE:'+str(video))
            stream=probe(video); start=round(shot['source_start']*60); end=start+frame_count
            if int(stream.get('nb_frames',0))<end: raise ValueError('SOURCE_EXCERPT_OUT_OF_RANGE:'+shot['clip'])
            target=edit/('shot_%02d.mp4'%len(paths))
            run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-filter_threads','1',
                '-i',video,'-an','-vf',f'trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS',
                '-c:v','libx264','-threads','2','-preset','fast','-crf','18','-pix_fmt','yuv420p',target])
            paths.append(target)
            manifest.append(dict(passage=passage,clip=shot['clip'],source_frames=[start,end],
                output_frames=frame_count,intent=shot['intent'],source_video_sha256=sha(video)))
    concat=edit/'concat.txt'; concat.write_text(''.join("file '"+str(p.resolve()).replace("'","'\\''")+"'\n" for p in paths))
    phrase=edit/'music_phrase.wav'; audio=plan['audio']; duration=audio['phrase_frames']/60
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1',
        '-ss',audio['start'],'-i',plan['reference'],'-t',duration,'-vn','-ac','2','-ar','48000',phrase])
    final=directory/'SOLUM_VFX_SHOWCASE_PREVIEW.mp4'
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-filter_threads','1',
        '-f','concat','-safe','0','-i',concat,'-stream_loop','1','-i',phrase,
        '-map','0:v:0','-map','1:a:0','-c:v','copy','-af',f'afade=t=out:st={2*duration-.15}:d=0.15',
        '-c:a','aac','-b:a','192k','-t',2*duration,'-movflags','+faststart',final])
    result=dict(schema='solum.vfx-showcase-delivery/v1',video=str(final),video_sha256=sha(final),
        raster=plan['raster'],fps=60,frames=2*audio['phrase_frames'],shots=manifest,
        reference_sha256=sha(plan['reference']),audio_window=[audio['start'],audio['start']+duration],
        speech_verdict=audio['speech_verdict'],status='PREVIEW_REQUIRES_VISUAL_AND_AUDIO_REVIEW')
    (directory/'montage_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    if int(probe(final).get('nb_frames',0)) != result['frames']:
        raise ValueError('ASSEMBLED_FRAME_COUNT')
    for path in paths+[concat,phrase]: path.unlink()
    edit.rmdir()
    print(json.dumps(result),flush=True)


def edit_preview(plan,directory):
    """Cheap timing experiment from completed footage, NOT a 3D-camera proof."""
    edit=directory/'camera_edit_preview';edit.mkdir(parents=True,exist_ok=True)
    # Burst source gets quiet after ~0.5s: subdivide the longer reference slot
    # rather than stretching the burst, holding empty footage or retiming VFX.
    specs=[('fire',.40,'in',38),('explosion',.08,'out',28),('fire',.75,'in',54),
           ('fire',1.65,'in',56),('explosion',.08,'in',26),('fire',.8,'out',22),
           ('fire',1.35,'out',102),('explosion',.1,'in',30),('fire',1.1,'out',10)]
    cuts=[];manifest=[]
    for index,(name,start_seconds,direction,frames) in enumerate(specs):
        output=directory/'clips'/name; video=output/'projectile_proof.mp4'
        receipt=json.loads((output/'process_exit_receipt.json').read_text())
        render=json.loads((output/'recorded_render_receipt.json').read_text())
        if receipt['ACTUAL']!=0 or receipt['CAPTURE_COMPLETE']!=1 or not render.get('restore_matches_source'):
            raise ValueError('PREVIEW_REQUIRES_COMPLETED_CAPTURE:'+name)
        start=round(start_seconds*60)
        if int(probe(video)['nb_frames'])<start+frames: raise ValueError('PREVIEW_RANGE')
        # Short acceleration, a readable hold, then a hard cut; no slow orbit.
        phase='min(1,max(0,on/13))'
        smooth=f'(({phase})*({phase})*(3-2*({phase})))'
        base=1.2 if name=='explosion' else 1.0
        zoom=f'{base}+0.36*{smooth}' if direction=='in' else f'{base+.36}-0.36*{smooth}'
        filters=f"trim=start_frame={start}:end_frame={start+frames},setpts=PTS-STARTPTS,zoompan=z='{zoom}':x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.56':d=1:s=720x1280:fps=60"
        target=edit/('shot_%02d.mp4'%index)
        run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-filter_threads','1',
            '-i',video,'-an','-vf',filters,'-frames:v',frames,'-c:v','libx264','-threads','2',
            '-preset','fast','-crf','18','-pix_fmt','yuv420p',target])
        cuts.append(target);manifest.append(dict(clip=name,source_frames=[start,start+frames],
            frames=frames,direction=direction,source_video_sha256=sha(video)))
    concat=edit/'concat.txt';concat.write_text(''.join("file '"+str(p.resolve())+"'\n" for p in cuts))
    duration=sum(x['frames'] for x in manifest)/60
    final=directory/'CAMERA_EDIT_PREVIEW.mp4'
    run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2','-filter_threads','1',
        '-f','concat','-safe','0','-i',concat,'-ss',plan['audio']['start'],'-i',plan['reference'],
        '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
        '-t',duration,'-movflags','+faststart',final])
    result=dict(schema='solum.camera-edit-preview/v1',video=str(final),duration=duration,
        frames=sum(x['frames'] for x in manifest),shots=manifest,video_sha256=sha(final),
        authority='SCREEN_SPACE_CROP_TIMING_PREVIEW_NOT_NATIVE_CAMERA_OR_PERSPECTIVE',
        audio_gate='REQUIRES_LISTENING_REVIEW',next='Review rhythm and derive only selected native camera shots; do not blindly capture all four full effects again.')
    (directory/'camera_edit_preview_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    if int(probe(final).get('nb_frames',0)) != result['frames']:
        raise ValueError('PREVIEW_FRAME_COUNT')
    for path in cuts+[concat]: path.unlink()
    edit.rmdir()
    print(json.dumps(result),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--director',default=str(ROOT/'tools/device_reality_lab/showcase/director.json'))
    parser.add_argument('--output',required=True)
    parser.add_argument('--mode',choices=['plan','capture','assemble','all','preview'],default='plan')
    args=parser.parse_args();plan=json.loads(Path(args.director).read_text());count=validate(plan)
    directory=Path(args.output).resolve();directory.mkdir(parents=True,exist_ok=True)
    print(json.dumps(dict(duration=2*count/60,clips=list(plan['clips']),shots=2*len(plan['shot_phrase']),
        authority=plan['reference_authority'],audio_gate=plan['audio']['speech_verdict'])),flush=True)
    if args.mode in ('capture','all'): capture(plan,directory)
    if args.mode in ('assemble','all'): assemble(plan,directory)
    if args.mode=='preview': edit_preview(plan,directory)


if __name__=='__main__': main()
