"""Bounded real-human 2D capture using already-installed torchvision, no package installs.

Alternative pilot, not MediaPipe and not a 3D mocap claim. Official model weights
are data; single CPU thread, small raster, streaming decoder, no renderer overlap.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument('reference', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--seconds', type=float, default=1.4)
    a = p.parse_args()
    if not 0 < a.seconds <= 2:
        raise ValueError('PILOT_BOUND_EXCEEDED')
    os.environ['OMP_NUM_THREADS'] = '1'
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    # Bionic Python may not share the proot HOME view with ffmpeg. Every path
    # passed across the boundary below is Android shared storage.
    import numpy as np
    import torch
    import torchvision
    from torchvision.models.detection import keypointrcnn_resnet50_fpn, KeypointRCNN_ResNet50_FPN_Weights
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    w = KeypointRCNN_ResNet50_FPN_Weights.DEFAULT
    started = time.monotonic()
    model = keypointrcnn_resnet50_fpn(weights=w, min_size=256, max_size=512).eval()
    decoder = subprocess.Popen(['ffmpeg', '-v', 'error', '-threads', '1', '-filter_threads', '1',
        '-i', str(a.reference), '-t', str(a.seconds), '-vf', 'fps=10,scale=288:512',
        '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'], stdout=subprocess.PIPE)
    rows = []
    try:
        with torch.inference_mode():
            while True:
                raw = decoder.stdout.read(288*512*3)
                if not raw:
                    break
                if len(raw) != 288*512*3:
                    raise ValueError('TRUNCATED_REFERENCE_FRAME')
                image = np.frombuffer(raw, np.uint8).reshape(512, 288, 3).copy()
                t = torch.from_numpy(image).permute(2, 0, 1).float() / 255
                v = model([t])[0]
                scores = v['scores'].numpy()
                if len(scores) == 0 or scores[0] < .7:
                    rows.append({'time': len(rows)/10, 'status': 'UNAVAILABLE'})
                else:
                    j = int(np.argmax(scores))
                    rows.append({'time': len(rows)/10, 'status': 'OBSERVED_2D_MODEL_ESTIMATE',
                        'box_score': float(scores[j]), 'box': v['boxes'][j].numpy().tolist(),
                        'keypoints': v['keypoints'][j].numpy().tolist(),
                        'keypoint_scores': v['keypoints_scores'][j].numpy().tolist()})
                print('HUMAN_CAPTURE_FRAME='+str(len(rows)), flush=True)
                if len(rows) > 20 or resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 1350*1024:
                    raise RuntimeError('CAPTURE_MEMORY_OR_FRAME_BUDGET')
    finally:
        decoder.stdout.close()
        if decoder.poll() is None:
            decoder.terminate()
        decoder.wait(timeout=10)
    if len(rows) < 2:
        raise ValueError('NO_USABLE_HUMAN_FRAMES')
    a.output.write_text(json.dumps({'schema': 'solum.offline-motion-observations/v1',
        'source': str(a.reference), 'source_sha256': hashlib.sha256(a.reference.read_bytes()).hexdigest(),
        'region': 'BODY', 'model': 'torchvision KeypointRCNN COCO_V1',
        'torch': torch.__version__, 'torchvision': torchvision.__version__, 'weights_url': w.url,
        'keypoint_names': w.meta['keypoint_names'], 'raster': [288, 512],
        'sample_hz': 10, 'coordinates': 'image_px; NOT world positions or bone rotations',
        'confidence_semantics': 'detector score and raw keypoint logits; NOT calibrated 3D confidence',
        'depth': 'UNAVAILABLE', 'elapsed_seconds': time.monotonic()-started,
        'peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, 'rows': rows}, indent=2))


if __name__ == '__main__':
    main()
