"""Decode/time audit of completed motion previews; never a naturalness score."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def inspect(folder):
    results={}
    for view in ('FRONT','SIDE'):
        root=folder/('REEL_'+view);video=root/'Reel.mp4'
        data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-show_entries','frame=best_effort_timestamp_time','-of','json',str(video)]))
        times=[float(f['best_effort_timestamp_time']) for f in data['frames']]
        raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(video),'-map','0:v:0',
            '-f','framemd5','-'],text=True)
        hashes=[line.split(',')[-1].strip() for line in raw.splitlines() if line and not line.startswith('#')]
        render=json.loads((root/'recorded_render_receipt.json').read_text())
        process=json.loads((root/'process_exit_receipt.json').read_text())
        results[view]=dict(frames=len(times),duration_to_last_pts=times[-1]-times[0],
            timestamps_60fps=len(times)==148 and all(abs(b-a-1/60)<2e-6 for a,b in zip(times,times[1:])),
            decoded_frames=len(hashes),consecutive_identical_frames=sum(a==b for a,b in zip(hashes,hashes[1:])),
            restore_changed_pixels=render.get('restore_changed_pixels'),
            native_exit=process['ACTUAL'],capture_complete=process.get('CAPTURE_COMPLETE'),
            sha256=hashlib.sha256(video.read_bytes()).hexdigest())
        if not results[view]['timestamps_60fps'] or len(hashes)!=148 or process['ACTUAL']!=0 or render.get('restore_changed_pixels')!=0:
            raise ValueError('MOTION_VIDEO_DELIVERY_INVALID:'+view)
    code=Path(__file__).parent
    sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in code.glob('queen_motion_*.py')}
    result={'videos':results,'tool_hashes':sources,'interpretation':'Valid decode/timing/restore do NOT prove natural animation; duplicate frame may be a real hold.'}
    (folder/'video_audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args();inspect(a.folder)
