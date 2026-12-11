"""Join two bounded captures of ONE continuous GLB/camera, verify decoded PTS.

This is not an animation crossfade or generated/interpolated video frame path.
"""
import argparse
import json
from pathlib import Path
import subprocess
import numpy as np
from queen_motion_pilot import digest


def inspect(path,expected):
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)]))
    times=np.array([float(f['best_effort_timestamp_time']) for f in data['frames']])
    if len(times)!=expected or not np.allclose(np.diff(times),1/60,atol=2e-6):
        raise ValueError('CONTINUATION_VIDEO_PTS_OR_COUNT')
    subprocess.run(['ffmpeg','-v','error','-i',str(path),'-f','null','-'],check=True)
    return {'frames':len(times),'last_pts':float(times[-1]),'sha256':digest(path)}


def build(folder,name='01_QUEEN_TURN_WALK_CAMERA.mp4'):
    if Path(name).name!=name or not name.endswith('.mp4'):raise ValueError('VIDEO_OUTPUT_NAME')
    rows=[];segments=[]
    plan=json.loads((folder/'capture_plan.json').read_text()) if (folder/'capture_plan.json').exists() else None
    windows=[(r['name'],r['frames']) for r in plan['windows']] if plan else [('REEL_01',180),('REEL_02',159)]
    for segment_name,count in windows:
        segment=folder/segment_name
        native=json.loads((segment/'process_exit_receipt.json').read_text())
        render=json.loads((segment/'recorded_render_receipt.json').read_text())
        preview=json.loads((segment/'preview_receipt.json').read_text())
        if native.get('ACTUAL')!=0 or native.get('CAPTURE_COMPLETE')!=1 or render.get('restore_changed_pixels')!=0 or preview.get('failure'):
            raise ValueError('CONTINUATION_SEGMENT_EXECUTION_OR_RESTORE')
        rows.append({'segment':segment_name,'video':inspect(segment/'Reel.mp4',count),'preview':preview})
        segments.append(segment/'Reel.mp4')
    # No silently mixing a different pose/camera fixture between windows.
    if any(row['preview']['fixture']!=rows[0]['preview']['fixture'] or row['preview']['camera']!=rows[0]['preview']['camera'] for row in rows[1:]):
        raise ValueError('CONTINUATION_CAPTURE_PARITY')
    output=folder/name
    inputs=[value for segment in segments for value in ('-i',str(segment))]
    graph=''.join('[%d:v]'%i for i in range(len(segments)))+'concat=n=%d:v=1:a=0[v]'%len(segments)
    subprocess.run(['ffmpeg','-v','error','-n','-threads','1','-filter_complex_threads','1',
        *inputs,'-filter_complex',graph,'-map','[v]','-an','-c:v','libx264',
        '-threads','1','-preset','fast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True)
    result={'segments':rows,'combined':inspect(output,sum(count for name,count in windows)),'status':'DECODE_TIMESTAMPS_RESTORE_VERIFIED_NOT_VISUAL_PASS',
        'fixture_sha256':digest(Path(rows[0]['preview']['fixture'])),
        'camera_sha256':digest(Path(rows[0]['preview']['camera']))}
    (folder/'video_audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result['combined'],indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--name',default='01_QUEEN_TURN_WALK_CAMERA.mp4')
    a=p.parse_args();build(a.folder,a.name)
