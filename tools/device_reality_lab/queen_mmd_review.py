"""Prepare fixed front/rear cameras for a retarget probe; not choreography."""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose
from queen_motion_refine import temporal_metrics
from queen_motion_skeleton_video import glb_tracks


def prepare(folder):
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    recipe=json.loads((folder/'motion_recipe.json').read_text())
    times=np.arange(recipe['samples'])/60
    t,q=read_pose(rig,glb_tracks(folder/'queen_repaired.glb'),times)
    names={b['name']:i for i,b in enumerate(rig['bones'])}
    worlds=np.array([m.fk(rig,ti,qi)[0] for ti,qi in zip(t,q)])
    center=worlds[:,names['pelvis'],:3,3].mean(axis=0)
    for view,side in [('front',-1),('rear',1)]:
        keys=[]
        for at in [0.,float(times[-1])+.1]:
            keys.append([at,float(center[0]),1.1,float(center[2]+side*3.8),
                         float(center[0]),.92,float(center[2]),0,1,0,34])
        (folder/f'camera_{view}.json').write_text(json.dumps(dict(
            schema='solum.vfx-presentation-poses/v1',keys=keys,
            authority='FIXED_DIAGNOSTIC_CAMERA_NOT_AUTHOR_CAMERA'),indent=2))
    selected=[p+'_'+s for s in ('l','r') for p in ['clavicle','upperarm','lowerarm','hand','thigh','calf','foot']]
    metrics=temporal_metrics({n:q[:,names[n]] for n in selected},worlds[:,names['pelvis'],:3,3],times)
    metrics['glb_sha256']=m.digest(folder/'queen_repaired.glb')
    (folder/'temporal_audit.json').write_text(json.dumps(metrics,indent=2))
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);prepare(p.parse_args().folder)
