"""Bounded RTMW3D alternative-capture probe, NOT a Queen animation generator.

RTMLIB owns preprocessing/decoding. Raw model x/y are crop pixels; z uses
its trained depth range. They must NOT be mislabeled as metric world XYZ.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def validate_outputs(values):
    import numpy as np
    shapes=[(1,133,3),(1,133),(1,133,3),(1,133,2)]
    if len(values)!=4 or any(np.shape(v)!=s or not np.isfinite(v).all() for v,s in zip(values,shapes)):
        raise ValueError('RTMW_OUTPUT_NONFINITE_OR_SCHEMA')
    return 133


def save(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,separators=(',',':')));temp.replace(path)


def worker(a):
    import cv2
    import numpy as np
    import onnxruntime as ort
    import rtmlib
    from rtmlib import RTMPose3d
    import reel
    cv2.setNumThreads(1)
    # Same RTMLIB model and preprocessing, explicit bounded CPU session only.
    options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
    options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    options.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    options.enable_cpu_mem_arena=False
    model=RTMPose3d.__new__(RTMPose3d)
    model.model_input_size=(288,384);model.mean=(123.675,116.28,103.53);model.std=(58.395,57.12,57.375)
    model.backend='onnxruntime';model.device='cpu';model.to_openpose=False;model.z_range=2.1744869
    model.session=ort.InferenceSession(str(a.model),sess_options=options,providers=['CPUExecutionProvider'])
    rows=[];began=time.monotonic();decoder=None
    with a.model.open('rb') as stream:model_hash=hashlib.file_digest(stream,'sha256').hexdigest()
    with a.source.open('rb') as stream:source_hash=hashlib.file_digest(stream,'sha256').hexdigest()
    report=dict(schema='solum.rtmw3d-probe/v1',source=str(a.source),source_sha256=source_hash,model=str(a.model),
        model_sha256=model_hash,
        ort=ort.__version__,model_semantics='RTMLIB RTMPose3d: x/y=crop pixels; z=trained range; NOT world XYZ',
        root_motion='UNAVAILABLE',bone_rotations='UNAVAILABLE',retarget='NOT_STARTED',
        bbox_policy='explicit manual person crop, NOT manually edited joint poses',bbox=a.bbox,
        raster=[576,1024],sample_hz=30,rows=rows,status='MODEL_LOADED')
    save(a.output/'observations.json',report)
    decoder=subprocess.Popen(['ffmpeg','-v','error','-threads','1','-filter_threads','1','-i',str(a.source),
        '-vf','fps=30,scale=576:1024','-frames:v','90','-f','rawvideo','-pix_fmt','bgr24','pipe:1'],stdout=subprocess.PIPE)
    try:
        while len(rows)<90:
            raw=decoder.stdout.read(576*1024*3)
            if not raw:break
            if len(raw)!=576*1024*3:raise ValueError('RTMW_TRUNCATED_FRAME')
            image=np.frombuffer(raw,np.uint8).reshape(1024,576,3)
            started=time.monotonic();values=model(image,bboxes=[a.bbox]);validate_outputs(values)
            rows.append(dict(time=len(rows)/30,raw_keypoints=values[0][0].tolist(),scores=values[1][0].tolist(),
                simcc=values[2][0].tolist(),image_keypoints=values[3][0].tolist(),inference_seconds=time.monotonic()-started))
            report.update(status='CAPTURING',elapsed_seconds=time.monotonic()-began)
            if len(rows)%5==0:save(a.output/'observations.json',report)
            print('RTMW_FRAME='+str(len(rows)),flush=True)
            time.sleep(.15)
        if len(rows)<2:raise ValueError('RTMW_EMPTY_CLIP')
        if decoder.wait(timeout=15):raise ValueError('RTMW_DECODER_EXIT')
        report.update(status='RAW_CAPTURE_COMPLETE_NOT_ANIMATION_PASS',elapsed_seconds=time.monotonic()-began)
        save(a.output/'observations.json',report)
    finally:
        if decoder is not None:
            if decoder.stdout:decoder.stdout.close()
            if decoder.poll() is None:decoder.terminate()
            decoder.wait(timeout=10)


def monitor(a):
    import reel
    a.output.mkdir(parents=True,exist_ok=False)
    if reel.available_kib()<1600*1024:raise RuntimeError('RTMW_PREFLIGHT_AVAILABLE_MEMORY')
    battery=reel.battery()
    if battery and (battery['temperature_c']>=45 or battery['percentage']<20):raise RuntimeError('RTMW_PREFLIGHT_BATTERY')
    if not a.model.is_file() or a.model.stat().st_size!=369330857:raise ValueError('RTMW_MODEL_SIZE')
    command=[sys.executable,__file__,str(a.source),str(a.model),str(a.output),'--worker','--bbox',*[str(v) for v in a.bbox]]
    env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    began=time.monotonic();child=None;receipt=dict(peak_owned_rss_kib=0,minimum_available_kib=reel.available_kib(),failure=None)
    try:
        with (a.output/'worker.log').open('w') as log:
            child=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            next_battery=0
            while child.poll() is None:
                elapsed=time.monotonic()-began;available=reel.available_kib();rss=reel.own_rss_kib(child.pid)
                receipt['minimum_available_kib']=min(receipt['minimum_available_kib'],available)
                receipt['peak_owned_rss_kib']=max(receipt['peak_owned_rss_kib'],rss)
                if elapsed>420 or available<600*1024 or rss>1200*1024:raise RuntimeError('RTMW_RESOURCE_GUARD')
                if elapsed>=next_battery:
                    next_battery=elapsed+10;b=reel.battery()
                    if b:
                        receipt['max_battery_temperature_c']=max(receipt.get('max_battery_temperature_c',0),b['temperature_c'])
                        if b['temperature_c']>=45 or b['percentage']<20:raise RuntimeError('RTMW_BATTERY_GUARD')
                time.sleep(1)
            if child.returncode:raise RuntimeError('RTMW_WORKER_EXIT:'+str(child.returncode))
    except BaseException as e:receipt['failure']=str(e);raise
    finally:
        reel.stop_owned(child);receipt['wall_seconds']=time.monotonic()-began;save(a.output/'run_receipt.json',receipt)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('model',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--worker',action='store_true');p.add_argument('--bbox',type=float,nargs=4,required=True);a=p.parse_args()
    if not a.source.is_file() or not 0<=a.bbox[0]<a.bbox[2]<=576 or not 0<=a.bbox[1]<a.bbox[3]<=1024:raise ValueError('RTMW_INPUT_OR_BBOX')
    worker(a) if a.worker else monitor(a)
