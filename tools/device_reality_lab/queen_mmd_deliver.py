"""Deliver a bounded diagnostic, never promote contact failures to PASS."""
import argparse
import json
from pathlib import Path
import subprocess
from queen_motion_continuation_video import inspect
from queen_motion_pilot import digest


def build(root,output):
    views=[]
    for name in ('FRONT','REAR'):
        folder=root/name
        process=json.loads((folder/'process_exit_receipt.json').read_text())
        render=json.loads((folder/'recorded_render_receipt.json').read_text())
        preview=json.loads((folder/'preview_receipt.json').read_text())
        if process.get('ACTUAL')!=0 or process.get('CAPTURE_COMPLETE')!=1 or render.get('rendered_frames')!=180 or render.get('restore_changed_pixels')!=0 or preview.get('failure'):
            raise ValueError('MMD_REVIEW_NATIVE_PROOF_INCOMPLETE:'+name)
        views.append(dict(name=name,file=str(folder/'Reel.mp4'),sha256=digest(folder/'Reel.mp4'),
            fixture=preview['fixture'],camera=preview['camera'],frames=inspect(folder/'Reel.mp4',180)['frames']))
    if views[0]['fixture']!=views[1]['fixture']:raise ValueError('REVIEW_FIXTURE_MISMATCH')
    font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    common=f"drawtext=fontfile={font}:text='Wiggle Wiggle - Motion GentleWhiteCat':fontcolor=white:fontsize=22:box=1:boxcolor=black@0.7:x=18:y=20,drawtext=fontfile={font}:text='DIAGNOSTIC - contact issues under review':fontcolor=yellow:fontsize=20:box=1:boxcolor=black@0.7:x=18:y=h-42"
    graph=';'.join(f"[{i}:v]trim=end_frame=179,setpts=PTS-STARTPTS,{common},drawtext=fontfile={font}:text='{v['name']} CAMERA - source 30 to 33 sec':fontcolor=white:fontsize=22:box=1:boxcolor=black@0.7:x=18:y=55[v{i}]" for i,v in enumerate(views))+';[v0][v1]concat=n=2:v=1:a=0[out]'
    subprocess.run(['ffmpeg','-v','error','-n','-threads','1','-filter_complex_threads','1',
        '-i',views[0]['file'],'-i',views[1]['file'],'-filter_complex',graph,'-map','[out]',
        '-an','-c:v','libx264','-threads','1','-preset','fast','-crf','18','-pix_fmt','yuv420p',
        '-movflags','+faststart',str(output)],check=True)
    receipt=dict(schema='solum.mmd-retarget-review/v1',status='REVIEW_REQUIRED_CONTACT_COLLISIONS_FOUND',
        output=str(output),video=inspect(output,358),views=views,
        source='GentleWhiteCat WiggleWiggle VMD; source window30..33s',
        native_sample_interval_seconds=[1/60,179/60],
        excluded_frames='Final frame180 at t3.0 repeats old clip start; excluded from EACH view, not interpolated/replaced',
        future_endpoint_guard='queen_probe_v2 adds opt-in hold; original181poses proven bit-identical; ENDPOINT_CONTROL is separate proof, not used as movie source',
        mesh_evidence=str(root/'queen_probe/mesh_aggregate.json'),
        source_evaluator=str(root/'bake/source.json'),
        limitations=['Not final visual approval','Mesh contacts need inspection/adaptation',
            'No original-MMD-solver parity claimed','No facial morph or author camera applied',
            'Only3seconds of202.67s motion checked; full clip not certified'],
        original_movie_modified=False,telegram='NOT_SENT')
    (root/'delivery_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();build(a.root,a.output)
