"""Offline BODY source adapter. Human video only; source data remains independent of rig.

Use authorized isolated environment, CPU, explicit timestamps, no GPU renderer overlap.
"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import time
import os
import signal
import numpy as np
import mediapipe as mp
from queen_motion_pilot import proc_kib

NAMES = ['nose', 'left_eye_inner', 'left_eye', 'left_eye_outer', 'right_eye_inner', 'right_eye',
    'right_eye_outer', 'left_ear', 'right_ear', 'left_mouth', 'right_mouth', 'left_shoulder',
    'right_shoulder', 'left_elbow', 'right_elbow', 'left_wrist', 'right_wrist', 'left_pinky',
    'right_pinky', 'left_index', 'right_index', 'left_thumb', 'right_thumb', 'left_hip',
    'right_hip', 'left_knee', 'right_knee', 'left_ankle', 'right_ankle', 'left_heel',
    'right_heel', 'left_foot_index', 'right_foot_index']


def main():
    p = argparse.ArgumentParser(); p.add_argument('reference', type=Path); p.add_argument('model', type=Path); p.add_argument('output', type=Path)
    p.add_argument('--start',type=float,default=0.)
    p.add_argument('--seconds',type=float,default=1.4)
    p.add_argument('--variant',choices=['full','heavy'],default='full')
    p.add_argument('--roi-x',type=float,nargs=2,help='Explicit subject horizontal ROI; mask others without changing image coordinates')
    a = p.parse_args(); started = time.monotonic()
    if a.roi_x is not None and not 0<=a.roi_x[0]<a.roi_x[1]<=1:raise ValueError('BODY_CAPTURE_ROI_INVALID')
    if not np.isfinite(a.start) or a.start<0 or not np.isfinite(a.seconds) or not 0<a.seconds<=6:
        raise ValueError('BODY_CAPTURE_INTERVAL_BUDGET')
    expected_frames=round(a.seconds*30)
    if abs(a.seconds*30-expected_frames)>1e-6:raise ValueError('BODY_CAPTURE_CFR_INTERVAL_NOT_ALIGNED')
    base = mp.tasks.BaseOptions(model_asset_path=str(a.model), delegate=mp.tasks.BaseOptions.Delegate.CPU)
    options = mp.tasks.vision.PoseLandmarkerOptions(base_options=base, running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1, output_segmentation_masks=False)
    landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)
    decoder = subprocess.Popen(['ffmpeg', '-v', 'error', '-threads', '1', '-filter_threads', '1',
        '-ss',str(a.start),'-i', str(a.reference), '-t', str(a.seconds), '-vf', 'scale=288:512', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'], stdout=subprocess.PIPE, start_new_session=True)
    rows = []; peak_rss = 0; minimum_available = 2**63-1
    try:
        with landmarker as model:
            while True:
                raw = decoder.stdout.read(288*512*3)
                if not raw:
                    break
                if len(raw) != 288*512*3:
                    raise ValueError('PARTIAL_VIDEO_FRAME')
                frame = len(rows)
                raster=np.frombuffer(raw,np.uint8).reshape(512,288,3).copy()
                if a.roi_x is not None:
                    lo,hi=[round(x*288) for x in a.roi_x];raster[:,:lo]=127;raster[:,hi:]=127
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=raster)
                at=a.start+frame/30
                result = model.detect_for_video(image, round(at*1000))
                row = {'time': at, 'source_frame': round(at*30), 'timestamp_ms': round(at*1000), 'status': 'UNAVAILABLE'}
                if result.pose_landmarks:
                    lm, world = result.pose_landmarks[0], result.pose_world_landmarks[0]
                    row.update(status='MODEL_ESTIMATE',
                        keypoints=[[l.x*288, l.y*512, l.visibility] for l in lm],
                        keypoint_scores=[l.visibility for l in lm],
                        presence=[l.presence for l in lm],
                        world_landmarks_m=[[l.x, l.y, l.z] for l in world])
                rows.append(row)
                status = Path('/proc/self/status').read_text()
                rss = proc_kib(status, 'VmRSS')
                peak_rss = max(peak_rss, proc_kib(status, 'VmHWM'))
                available = proc_kib(Path('/proc/meminfo').read_text(), 'MemAvailable')
                minimum_available = min(minimum_available, available)
                if len(rows) > expected_frames or rss > 1200*1024 or available < 600*1024:
                    raise RuntimeError('BODY_CAPTURE_BUDGET:rows='+str(len(rows))+':rss_kib='+str(rss)+':available_kib='+str(available))
    except BaseException as error:
        a.output.with_suffix('.failure.json').write_text(json.dumps({'OWNER': 'MediaPipeBodyAdapter',
            'REASON_CODE': 'CAPTURE_ABORTED', 'INPUT_STATE': {'source': str(a.reference), 'model': str(a.model), 'frames_decoded': len(rows)},
            'EXPECTED': str(expected_frames)+' bounded frames and model-estimated landmarks', 'ACTUAL': str(error),
            'ACTION_TAKEN': 'stop owned decoder, preserve original and partial observations, no retarget acceptance',
            'peak_rss_kib': peak_rss, 'minimum_available_kib': minimum_available, 'rows': rows}, indent=2))
        raise
    finally:
        decoder.stdout.close()
        if decoder.poll() is None:
            try:
                decoder.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(decoder.pid, signal.SIGTERM)
                try:
                    decoder.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(decoder.pid, signal.SIGKILL)
                    decoder.wait(timeout=3)
    if decoder.returncode or len(rows) != expected_frames:
        raise ValueError('REFERENCE_DECODER_COUNT_OR_EXIT')
    d = {'schema': 'solum.offline-motion-observations/v1', 'source': str(a.reference),
        'source_sha256': hashlib.sha256(a.reference.read_bytes()).hexdigest(), 'region': 'BODY',
        'model': 'MediaPipe Pose Landmarker '+a.variant.title(), 'mediapipe': mp.__version__,
        'subject_roi_x':a.roi_x,'roi_policy':'BACKGROUND_MASK_WITH_COORDINATES_PRESERVED' if a.roi_x else 'FULL_FRAME',
        'model_sha256': hashlib.sha256(a.model.read_bytes()).hexdigest(),
        'model_url': 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_'+a.variant+'/float16/1/pose_landmarker_'+a.variant+'.task',
        'keypoint_names': NAMES, 'sample_hz': 30, 'raster': [288, 512],
        'interval':{'start_seconds':a.start,'duration_seconds':a.seconds,'expected_frames':expected_frames},
        'coordinates': 'image_px + estimated hip-relative model world metres; x image-right,y down,z depth-away',
        'confidence_semantics': 'visibility and presence model estimates, not calibrated 3D accuracy',
        'depth': 'MODEL_ESTIMATE_NOT_MEASURED', 'root_motion': 'UNAVAILABLE_GLOBAL_CAMERA_UNKNOWN',
        'elapsed_seconds': time.monotonic()-started, 'peak_rss_kib': peak_rss, 'minimum_available_kib': minimum_available,
        'rusage_peak': 'INVALID_STALE_IN_THIS_ENVIRONMENT_USE_PROC_SELF_VMHWM',
        'rows': rows}
    a.output.write_text(json.dumps(d, indent=2))
    print(json.dumps({k: d[k] for k in ['model', 'mediapipe', 'elapsed_seconds', 'peak_rss_kib']}))
    print('DETECTED='+str(sum(r['status'] != 'UNAVAILABLE' for r in rows))+'/'+str(len(rows)))


if __name__ == '__main__':
    main()
