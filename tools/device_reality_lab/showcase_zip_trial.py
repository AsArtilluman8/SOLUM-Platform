#!/usr/bin/env python3
"""Bounded real-Filament trial using the user's camera CSV; no image zoompan."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[2]
ASSETS=Path('/root/.local/state/solum-codex/644af050bc09e8fe/ue_runtime_owner_adaptation_v1/catalog_render_assets')
ZIP=Path('/storage/emulated/0/Download/SOLUM_CAMERA_PREVIZ_FULL.zip')
REFERENCE=Path('/storage/emulated/0/Download/SOLUM_CAMERA_PREVIS/REFERENCE_FULL_ORIGINAL.mp4')
SPECS=[
    dict(name='drop_sword',capture_folder='drop_fire',shot='S09',binding='fe01491270df7a17b3f1ae6a3e5d2e95.binding.json',scale=3.,source_start=.35),
    dict(name='punch_lava',shot='S12',binding='f9192fb592296881a32f65a466ae9125.binding.json',scale=3.,source_start=.5),
    dict(name='pull_fire',shot='S13',binding='4ce59c4c4fa7fb96827e66e285356999.binding.json',scale=3.,source_start=.35),
    dict(name='punch_crack',shot='S25',binding='4238d327ae80b781bfc6b39d7dac85df.binding.json',scale=3.,source_start=.2),
]
# Shorten quiet tails; cuts land at reference ~25.06 / 25.52 / 26.02s.
# Camera/particles are not retimed; these are explicit editorial excerpts.
EDIT_FRAMES={'drop_sword':62,'punch_lava':27,'pull_fire':30,'punch_crack':34}

def run(args,**kwargs):
    return subprocess.run(list(map(str,args)),check=True,**kwargs)

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def prepare(output):
    with zipfile.ZipFile(ZIP) as z:
        rows=list(csv.DictReader(io.StringIO(z.read('SOLUM_CAMERA_PREVIZ/solum_camera_samples.csv').decode())))
    shots=[]
    for spec in SPECS:
        selected=[r for r in rows if r['shot_id']==spec['shot']]
        if len(selected)<2:raise ValueError('CSV_SHOT_MISSING')
        origin=float(selected[0]['time_s']);lead=spec['source_start'];scale=spec['scale']
        # Retarget product-sized composition to a larger floor VFX. Explicit
        # constant scale/anchor only; keep source path, FOV, roll and time.
        base=[float(selected[0][f'look_{axis}_m']) for axis in 'xyz']
        anchor=[0.,.2,0.];keys=[]
        for row in selected:
            qx,qy,qz,qw=[float(row[k]) for k in ('qx','qy','qz','qw')]
            up=[2*(qx*qy-qz*qw),1-2*(qx*qx+qz*qz),2*(qy*qz+qx*qw)]
            p=[anchor[i]+scale*(float(row[f'{axis}_m'])-base[i]) for i,axis in enumerate('xyz')]
            target=[anchor[i]+scale*(float(row[f'look_{axis}_m'])-base[i]) for i,axis in enumerate('xyz')]
            keys.append([lead+float(row['time_s'])-origin,*p,*target,*up,float(row['fov_y_deg'])])
        duration=len(selected)/30.
        keys.append([lead+duration,*keys[-1][1:]])
        if lead>0:keys.insert(0,[0.,*keys[0][1:]])
        path=output/(spec['name']+'.camera.json')
        path.write_text(json.dumps(dict(schema='solum.vfx-presentation-poses/v1',keys=keys,
            source_zip_sha256=sha(ZIP),source_shot=spec['shot'],source_window=[origin,origin+duration],
            retarget=dict(scale=scale,source_anchor=base,vfx_anchor=anchor),
            interpolation='CSV exact30Hz;linear intermediate60Hz;not fullBezier evaluation'),indent=2)+'\n')
        binding=ASSETS/'assets/env/p63/vfx/imported_layer'/spec['binding']
        actual=json.loads(binding.read_text())['recorded_source']['source']['asset_path']
        shots.append(dict(spec,source_asset=actual,binding_sha256=sha(binding),duration=duration,camera=str(path),camera_sha256=sha(path)))
    plan=dict(schema='solum.zip-camera-trial/v1',shots=shots,source_zip_sha256=sha(ZIP),
        audio_start=24.033333333,audio_authority='User reference excerpt;listening/user gate pending',
        native_camera=True,queen=False,particle_retiming=False,ui=False)
    (output/'trial_plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    return plan

def capture(plan,output,only=None):
    for shot in plan['shots']:
        if only and shot['name']!=only:continue
        target=output/shot.get('capture_folder',shot['name'])
        if target.exists():raise ValueError('DO_NOT_OVERWRITE_PRIOR_CAPTURE:'+str(target))
        env=os.environ.copy()
        env['SOLUM_VFX_PRESENTATION_CAPTURE_SECONDS']=str(shot['source_start']+shot['duration'])
        env['SOLUM_VFX_CAPTURE_REST_MS']='150'
        run(['bash',ROOT/'tools/device_reality_lab/run_vfx_showcase_capture.sh',shot['binding'],shot['camera'],target,ASSETS],cwd=ROOT,env=env)
        receipt=json.loads((target/'process_exit_receipt.json').read_text())
        state=json.loads((target/'recorded_render_receipt.json').read_text())
        if receipt['ACTUAL']!=0 or receipt['CAPTURE_COMPLETE']!=1 or not state['restore_matches_source']:
            raise ValueError('CAPTURE_OR_RESTORE_FAILED:'+shot['name'])

def assemble(plan,output):
    edits=[];edit_receipts=[]
    for shot in plan['shots']:
        directory=output/shot.get('capture_folder',shot['name']);receipt=json.loads((directory/'process_exit_receipt.json').read_text())
        state=json.loads((directory/'recorded_render_receipt.json').read_text())
        if receipt['ACTUAL']!=0 or not state['restore_matches_source']:raise ValueError('UNCERTIFIED_CLIP')
        frames=min(EDIT_FRAMES[shot['name']],round(shot['duration']*60))
        first_time=float(state['frames'][0]['time'])
        start=max(0,round((shot['source_start']-first_time)*60))
        stream=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',
            directory/'projectile_proof.mp4'],capture_output=True,text=True).stdout)['streams'][0]
        if stream['r_frame_rate']!='60/1' or int(stream['nb_frames'])<start+frames:
            raise ValueError('SOURCE_EXCERPT_OR_CADENCE_INVALID:'+shot['name'])
        target=output/(shot['name']+'.edit.mp4')
        run(['ffmpeg','-v','error','-threads','2','-filter_threads','1','-i',directory/'projectile_proof.mp4',
            '-an','-vf',f'trim=start_frame={start}:end_frame={start+frames},setpts=PTS-STARTPTS',
            '-c:v','libx264','-threads','2','-preset','fast','-crf','18','-pix_fmt','yuv420p',target])
        edits.append(target)
        edit_receipts.append(dict(name=shot['name'],source_asset=shot['source_asset'],
            source_frames=[start,start+frames],output_frames=frames,retiming=1.0))
    concat=output/'edit_concat.txt';concat.write_text(''.join("file '"+str(p.resolve())+"'\n" for p in edits))
    duration=sum(s['output_frames'] for s in edit_receipts)/60.
    final=output/'SOLUM_VFX_PUNCH_ZOOM_TRIAL.mp4'
    run(['ffmpeg','-v','error','-threads','2','-f','concat','-safe','0','-i',concat,
        '-ss',str(plan['audio_start']),'-i',REFERENCE,'-map','0:v:0','-map','1:a:0','-c:v','copy',
        '-c:a','aac','-b:a','192k','-t',str(duration),'-movflags','+faststart',final])
    (output/'delivery_receipt.json').write_text(json.dumps(dict(video=str(final),sha256=sha(final),
        duration=duration,plan=plan,edits=edit_receipts,status='USER_VISUAL_AND_AUDIO_GATE_PENDING',
        source_clips={s['name']:sha(output/s.get('capture_folder',s['name'])/'projectile_proof.mp4') for s in plan['shots']}),indent=2)+'\n')
    for path in edits+[concat]:path.unlink()
    print(final,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True)
    p.add_argument('--mode',choices=['prepare','capture','assemble'],required=True);p.add_argument('--only')
    args=p.parse_args();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    plan=prepare(out) if args.mode=='prepare' else json.loads((out/'trial_plan.json').read_text())
    if args.mode=='capture':capture(plan,out,args.only)
    if args.mode=='assemble':assemble(plan,out)
