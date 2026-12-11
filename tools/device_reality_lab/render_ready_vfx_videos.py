#!/usr/bin/env python3
"""Sequential, source-clock recorded previews. Not autonomous-simulation parity.

Only whole staged bindings enter; no layer filtering or asset-name patches.
Retain one peak image and durable receipts, not hundreds of intermediate PNGs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


def packet_clock(path):
    with path.open('rb') as f:
        if f.read(8) != b'SVRP0001':
            raise ValueError('RECORDED_V1_REQUIRED')
        def string():
            n=struct.unpack('>I',f.read(4))[0]
            if not 0<n<=8192: raise ValueError('STRING_BOUND')
            return f.read(n)
        string();string();tracks=struct.unpack('>I',f.read(4))[0]
        if not 0<tracks<=256: raise ValueError('TRACK_BOUND')
        times=None;population=None
        for _ in range(tracks):
            string();n=struct.unpack('>I',f.read(4))[0]
            if not 0<n<=10000: raise ValueError('FRAME_BOUND')
            clock=[];counts=[]
            for _ in range(n):
                t,step,count,fields=struct.unpack('>dqII',f.read(24))
                if not 0<=fields<=256 or not 0<=count<=4096: raise ValueError('DATASET_BOUND')
                clock.append(t);counts.append(count)
                for _ in range(fields):string()
                size=struct.unpack('>I',f.read(4))[0]
                if size!=count*fields*16:raise ValueError('DATASET_SIZE')
                f.seek(size,1)
            if times is None: times=clock;population=counts
            elif times!=clock: raise ValueError('TRACK_CLOCK_MISMATCH')
            else: population=[a+b for a,b in zip(population,counts)]
    intervals=[b-a for a,b in zip(times,times[1:])]
    if not intervals or min(intervals)<=0:raise ValueError('CLOCK_INVALID')
    step=sum(intervals)/len(intervals)
    if max(abs(v-step) for v in intervals)>1e-4:raise ValueError('NONUNIFORM_CLOCK_REQUIRES_TIMESTAMP_ENCODER')
    if max(population)==0:raise ValueError('SOURCE_POPULATION_EMPTY')
    return len(times),1/step,max(range(len(population)),key=population.__getitem__)


def main():
    p=argparse.ArgumentParser();p.add_argument('--staged',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--native',required=True)
    p.add_argument('--apk',required=True);p.add_argument('--binding',action='append')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    staged=json.loads((a.staged/'catalog_staging_receipt.json').read_text())
    rows=[r for r in staged['rows'] if r['status']=='STAGED_NOT_EXECUTED'
          and (not a.binding or r['binding_file'] in a.binding)]
    ledger_path=a.output/'video_batch.json'
    ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else {
        'kind':'SOURCE_RECORDED_SOLUM_MALI_PREVIEW','rows':[],
        'visual_verdict':'USER_GATE_OPEN','autonomous_source_simulation_parity':'NOT_PROVEN'}
    if ledger['kind']!='SOURCE_RECORDED_SOLUM_MALI_PREVIEW':raise ValueError('LEDGER_KIND_MISMATCH')
    known={r['asset'] for r in ledger['rows']}
    ledger['total']=len(known|{r['asset'] for r in rows})
    ledger['current_queue']=[r['asset'] for r in rows]
    def save():ledger_path.write_text(json.dumps(ledger,indent=2)+'\n')
    save()
    for source in rows:
        old=next((r for r in ledger['rows'] if r['asset']==source['asset']),None)
        if old and old['status']=='VIDEO_CREATED_USER_GATE_OPEN':
            print(json.dumps(dict(asset=source['asset'],status='EXISTING_VIDEO_PRESERVED_NOT_RERENDERED')),flush=True)
            continue
        row={'asset':source['asset'],'binding':source['binding_file'],'status':'STARTED'}
        if old:ledger['rows'].remove(old)
        ledger['rows'].append(row);save()
        try:
            path=a.staged/'assets/env/p63/vfx/imported_layer'/source['binding_file']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=source['binding_sha256']:
                raise ValueError('STAGING_HASH_CHANGED')
            binding=json.loads(path.read_text());packet=binding['recorded_source']['packet']
            packet_path=a.staged/'assets'/packet['asset_path']
            if hashlib.sha256(packet_path.read_bytes()).hexdigest()!=packet['sha256']:
                raise ValueError('SOURCE_PACKET_HASH_CHANGED')
            count,fps,peak=packet_clock(packet_path)
            row.update(frames=count,fps=fps,peak_source_frame=peak+1,source_layers=len(binding['layers']));save()
            if shutil.disk_usage(a.output).free<count*512*512*4+512*1024*1024:
                raise ValueError('STORAGE_FLOOR')
            # Owned temporary captures are removed only after their compact
            # receipts/peak proof and validated movie have been preserved.
            with tempfile.TemporaryDirectory(prefix='solum-ready-video-',dir='_work') as tmp:
                capture=Path(tmp)/'capture'
                env=os.environ.copy()
                env.pop('SOLUM_VFX_RECORDED_SINGLE_FRAME',None)
                env.update(SOLUM_VFX_PROOF_PHASE='imported_layer',SOLUM_VFX_IMPORTED_LAYER='1',
                    SOLUM_VFX_IMPORTED_DEPTH_SUBUV='1',SOLUM_VFX_DIAGNOSTIC_PANIC='1',
                    SOLUM_VFX_RECORDED_ASSETS=str(a.staged.resolve()),SOLUM_VFX_RECORDED_BINDING=source['binding_file'],
                    SOLUM_VFX_NATIVE_LIBRARY=a.native,SOLUM_VFX_RECORDED_EXPOSURE='NEUTRAL_DIAGNOSTIC',
                    SOLUM_VFX_RECORDED_VIEW_PROFILE='UE51_CONSTRUCTOR',SOLUM_VFX_RECORDED_CAPTURE_SIZE='512',
                    SOLUM_VFX_CAPTURE_REST_MS='100',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
                result=subprocess.run(['bash','tools/device_reality_lab/run_vfx_visual_proof.sh',a.apk,str(capture)],env=env)
                proof=a.output/source['folder'];proof.mkdir(exist_ok=True)
                for pattern in ('*.json','*.txt','*.sha256','device.log'):
                    for item in capture.glob(pattern):shutil.copy2(item,proof/item.name)
                if result.returncode:raise ValueError('RUNTIME_EXIT_'+str(result.returncode))
                # The existing finalizer already encodes source-time video,
                # retains representatives and removes owned raw frames.
                # Do not encode twice or demand deleted PNGs afterwards.
                rendered=json.loads((capture/'recorded_render_receipt.json').read_text())
                if rendered['rendered_frames']!=count:raise ValueError('SOURCE_FRAME_COUNT_MISMATCH')
                source_movie=capture/'projectile_proof.mp4'
                if not source_movie.is_file():raise ValueError('FINALIZED_VIDEO_MISSING')
                movie=a.output/(source['asset'].rsplit('.',1)[-1]+'.mp4')
                if movie.exists():raise ValueError('EXISTING_VIDEO_PRESERVED')
                shutil.copy2(source_movie,movie)
                check=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames',
                    '-select_streams','v:0','-show_entries','stream=nb_read_frames','-of','json',str(movie)]))
                encoded=int(check['streams'][0]['nb_read_frames'])
                if not 0<encoded<=count:raise ValueError('ENCODED_FRAME_COUNT_MISMATCH')
                subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-ss',str(min(peak,encoded-1)/fps),
                    '-i',str(movie),'-frames:v','1',str(proof/'peak.png')],check=True)
                row['encoded_frames']=encoded
                row.update(status='VIDEO_CREATED_USER_GATE_OPEN',video=str(movie),video_sha256=hashlib.sha256(movie.read_bytes()).hexdigest())
        except (ValueError,OSError,KeyError,subprocess.SubprocessError) as error:
            row.update(status='REJECTED_NO_VIDEO_CLAIM',owner='ReadyRecordedPreview',reason=str(error))
        save();print(json.dumps(row),flush=True)


if __name__=='__main__':main()
