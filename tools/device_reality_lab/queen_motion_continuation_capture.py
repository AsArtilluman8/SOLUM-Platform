"""Sequential bounded windows through the existing Reel renderer; resumable.

No second renderer, interpolation or model invocation. Guards stay in renderer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def windows(frames):
    if not 2<=frames<=900:raise ValueError('CONTINUATION_TOTAL_FRAME_BOUND')
    rows=[];start=0
    while start<frames:
        count=min(180,frames-start)
        if count==1:
            rows[-1]['frames']-=1;rows.append({'name':'REEL_%02d'%(len(rows)+1),'start':(start-1)/60,'frames':2});break
        rows.append({'name':'REEL_%02d'%(len(rows)+1),'start':start/60,'frames':count});start+=count
    return rows


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def capture(folder,rest_ms=400):
    if not 100<=rest_ms<=750:raise ValueError('CAPTURE_REST_BOUND')
    fixture=folder/'scene_fixture.json';camera=folder/'camera_review.json'
    receipt=json.loads((folder/('motion_recipe.json' if (folder/'motion_recipe.json').exists() else 'continuation_receipt.json')).read_text())
    plan={'fixture_sha256':digest(fixture),'camera_sha256':digest(camera),
        'glb_sha256':digest(folder/'queen_repaired.glb'),'windows':windows(receipt['samples']-1)}
    target=folder/'capture_plan.json'
    if target.exists() and json.loads(target.read_text())!=plan:raise ValueError('CAPTURE_PLAN_CHANGED')
    target.write_text(json.dumps(plan,indent=2))
    for row in plan['windows']:
        out=folder/row['name']
        if out.exists():
            # Never silently retry an incomplete window over its evidence.
            native=json.loads((out/'process_exit_receipt.json').read_text())
            render=json.loads((out/'recorded_render_receipt.json').read_text())
            if native.get('ACTUAL')!=0 or native.get('CAPTURE_COMPLETE')!=1 or render.get('restore_changed_pixels')!=0 or render.get('rendered_frames')!=row['frames']:
                raise ValueError('CAPTURE_EXISTING_WINDOW_INCOMPLETE:'+row['name'])
            print('CAPTURE_REUSE_COMPLETED='+row['name'],flush=True);continue
        print('CAPTURE_START='+json.dumps(row),flush=True)
        subprocess.run([sys.executable,str(Path(__file__).with_name('queen_motion_render.py')),
            str(fixture),str(camera),str(out),'--frames',str(row['frames']),'--start',str(row['start']),
            '--rest-ms',str(rest_ms),'--max-temp-c','45'],check=True)
        print('CAPTURE_COMPLETE='+row['name'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--rest-ms',type=int,default=400)
    a=p.parse_args();capture(a.folder,a.rest_ms)
