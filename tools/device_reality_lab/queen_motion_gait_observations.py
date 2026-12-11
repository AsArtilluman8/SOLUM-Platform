"""Adapt saved corrected skeleton to existing offline Queen retarget input.

No new capture. Extra face/hand/foot landmarks follow their corrected anchors;
they remain model estimates, not new hand/foot capture or ground contacts.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import numpy as np
from queen_motion_pilot import camera_to_stage
from queen_motion_keyframe_probe import hermite
from queen_motion_gait_frame_probe import rotate_x, temporal_fit
from queen_motion_skeleton_video import JOINTS


def prepare(source, gait, keys_file, output):
    obs=json.loads(source.read_text());result=copy.deepcopy(obs)
    tracks=np.load(gait/'tracks.npz');keys=np.load(keys_file)['keys']
    times=np.array([r['time'] for r in obs['rows']]);ids={n:i for i,n in enumerate(obs['keypoint_names'])}
    old=camera_to_stage([r['world_landmarks_m'] for r in obs['rows']])
    hip=(old[:,ids['left_hip']]+old[:,ids['right_hip']])*.5
    old-=hip[:,None,:]
    bias=np.radians(json.loads((gait/'metrics.json').read_text())['orientation_bias_degrees'])
    full=temporal_fit(rotate_x(hermite(times[keys],old[keys],times),bias))
    before=full.copy()
    corrected=tracks['temporal']
    if corrected.shape!=(len(times),12,3):raise ValueError('CORRECTED_TRACK_SHAPE')
    for side in ('left','right'):
        for anchor,followers in [('ankle',['heel','foot_index']),('wrist',['pinky','index','thumb'])]:
            name=side+'_'+anchor
            change=corrected[:,JOINTS.index(name)]-before[:,ids[name]]
            for suffix in followers:
                if side+'_'+suffix in ids:full[:,ids[side+'_'+suffix]]+=change
    shoulder_delta=((corrected[:,0]+corrected[:,3])-(before[:,ids['left_shoulder']]+before[:,ids['right_shoulder']]))*.5
    for name in obs['keypoint_names']:
        if name.startswith(('left_eye','right_eye','left_ear','right_ear','mouth')) or name=='nose':
            full[:,ids[name]]+=shoulder_delta
    for j,name in enumerate(JOINTS):full[:,ids[name]]=corrected[:,j]
    for row,p in zip(result['rows'],camera_to_stage(full)):
        row['world_landmarks_m']=p.tolist()
    result['depth']='DERIVED_KEYFRAME_FIT_MODEL_DEPTH_NOT_MEASURED'
    result['derived_track']={'source_observations':str(source),'source_observations_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'track':str(gait/'tracks.npz'),'track_sha256':hashlib.sha256((gait/'tracks.npz').read_bytes()).hexdigest(),
        'variant':'03_BODY_FRAME_TEMPORAL','basis_prior_degrees':float(np.degrees(bias)),
        'extra_landmarks':'MODEL_ESTIMATES_FOLLOW_CORRECTED_ANCHORS','root':'IN_PLACE_NOT_WORLD_RECOVERED'}
    if not np.isfinite(full).all():raise ValueError('NONFINITE_DERIVED_TRACK')
    output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():raise FileExistsError(output)
    output.write_text(json.dumps(result))
    print(json.dumps(result['derived_track']))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('gait',type=Path)
    p.add_argument('keys',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();prepare(a.source,a.gait,a.keys,a.output)
