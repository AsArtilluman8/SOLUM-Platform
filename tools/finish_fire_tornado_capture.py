#!/usr/bin/env python3
"""Finish the bounded native still gate, then existing hardware Reel, no patching."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/fire_tornado_20261117'
STILLS=OUT/'stills_04'
VIDEO=OUT/'video_02'
DELIVERY=Path('/storage/emulated/0/Download/SOLUM_FIRE_TORNADO_20261117')

def save(value):
    tmp=OUT/'VIDEO_JOB.tmp'
    tmp.write_text(json.dumps(value,indent=2)+'\n')
    tmp.replace(OUT/'VIDEO_JOB.json')

def main():
    state=dict(status='WAITING_STILLS_GATE',owner='CINDER_VORTEX_DELIVERY',gpu_executed=False)
    save(state)
    try:
        deadline=time.monotonic()+420
        while True:
            proof=STILLS/'run_receipt.json'
            row=json.loads(proof.read_text()) if proof.exists() else {}
            if row.get('status')=='STUDIO_TEMPORAL_REVIEW_CAPTURED':break
            if row.get('status') in ('FAIL','FAILED','INCOMPLETE'):
                raise ValueError('STILL_GATE_FAILED:'+str(row.get('REASON_CODE',row.get('reason'))))
            if time.monotonic()>deadline:raise ValueError('STILL_GATE_WAIT_TIMEOUT_NO_AUTO_RETRY')
            time.sleep(2)
        state.update(status='NATIVE_STILLS_READY_STARTING_REEL',gpu_executed=True)
        save(state)
        cmd=[sys.executable,str(ROOT/'tools/run_vfx_authoring_gpu_proof.py'),
            '--compiled',str(OUT/'compile'),'--output',str(VIDEO),
            '--studio',str(OUT/'asset_02/studio_runtime'),
            '--native',str(ROOT/'_work/vfx_programme_native_b1_app_02/libfilament-jni.so'),
            '--facing-native','/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024/target_integration/construction_motion_jni_01/libsolum-vfx-facing.so',
            '--stage-native',str(ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so'),
            '--stage-support-dir',str(ROOT/'_work/vfx_b1_20261108/scene_08/lib'),
            '--studio-bloom','--studio-lit-receiver','--studio-ambient-lux','100',
            '--compiler-heap-mib','128','--dex-heap-mib','128',
            '--record','--studio-record-effects','slash','--studio-evidence',str(STILLS),str(STILLS),str(STILLS)]
        state.update(status='REEL_STARTING',command=cmd)
        save(state)
        with (OUT/'REEL_RUN.log').open('w') as log:
            p=subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            state.update(status='REEL_RUNNING',renderer_runner_pid=p.pid);save(state)
            code=p.wait(timeout=600)
        if code:raise ValueError('REEL_RUNNER_FAILED_SEE_REEL_RUN_LOG:'+str(code))
        result=json.loads((VIDEO/'run_receipt.json').read_text())
        if result.get('status')!='STUDIO_NATIVE_VIDEOS_CAPTURED' or not result.get('gpu_executed'):
            raise ValueError('REEL_NATIVE_PROOF_NOT_COMPLETE')
        movie=VIDEO/'native_recording/slash/reel.mp4'
        subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(movie),'-f','null','-'],check=True,timeout=45)
        DELIVERY.mkdir(exist_ok=True)
        target=DELIVERY/'CINDER_VORTEX_SOLUM_REEL.mp4'
        if target.exists():raise ValueError('DELIVERY_EXISTS_NO_OVERWRITE')
        shutil.copyfile(movie,target)
        for name in ('TORNADO_EARLY','TORNADO_PEAK','TORNADO_SIDE','TORNADO_BACK','TORNADO_EXIT'):
            shutil.copyfile(STILLS/(name+'.png'),DELIVERY/(name+'.png'))
        shutil.copyfile(OUT/'BRIEF.json',DELIVERY/'BRIEF.json')
        shutil.copyfile(VIDEO/'run_receipt.json',DELIVERY/'REEL_RECEIPT.json')
        state.update(status='VIDEO_READY_NOT_USER_ACCEPTED',video=str(target),
            sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
            dimensions='384x384',duration_frames=241,
            limits='Spatial ribbons and billboard particles,not fluid simulation;60Hz encoded cadence not measured FPS;independent review unavailable')
        save(state);shutil.copyfile(OUT/'VIDEO_JOB.json',DELIVERY/'VIDEO_JOB.json')
    except Exception as error:
        state.update(status='INCOMPLETE',reason=str(error),action='KEEP_EVIDENCE_NO_AUTOMATIC_PATCH_OR_RETRY')
        save(state);print(str(error),flush=True);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
