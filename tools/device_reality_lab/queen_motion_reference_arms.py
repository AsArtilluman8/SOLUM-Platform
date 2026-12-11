"""Body-relative arm paths from saved human observations, not hidden-hand truth."""
import json
import numpy as np
import queen_motion_pilot as m
from queen_motion_refine import body_frame
from queen_motion_gait_frame_probe import temporal_fit


def load(path):
    document=json.loads(path.read_text());names={n:i for i,n in enumerate(document['keypoint_names'])}
    times=np.array([r['time'] for r in document['rows']]);curves={};coverage={}
    if len(times)<3 or not np.isfinite(times).all() or np.any(np.diff(times)<=0):raise ValueError('REFERENCE_ARM_TIME')
    points=m.camera_to_stage([r['world_landmarks_m'] for r in document['rows']])
    if not np.isfinite(points).all():raise ValueError('REFERENCE_ARM_NONFINITE')
    def v(i,name):return points[i,names[name]]
    frames=[]
    for i in range(len(times)):
        hip=(v(i,'left_hip')+v(i,'right_hip'))*.5
        shoulder=(v(i,'left_shoulder')+v(i,'right_shoulder'))*.5
        frames.append(body_frame(v(i,'right_hip')-v(i,'left_hip'),shoulder-hip))
    for s,name in [('l','left'),('r','right')]:
        keys=[name+'_'+part for part in ('shoulder','elbow','wrist')]
        confidence=np.array([min(r['keypoint_scores'][names[k]] for k in keys) for r in document['rows']])
        valid=confidence>=.55;coverage[s]=int(valid.sum())
        if valid.sum()<len(times)*.6:raise ValueError('REFERENCE_ARM_UNDEROBSERVED:'+s)
        values=[]
        for i in range(len(times)):
            a,b,c=[v(i,k) for k in keys];length=np.linalg.norm(b-a)+np.linalg.norm(c-b)
            if length<.1:raise ValueError('REFERENCE_ARM_LENGTH')
            values.append([frames[i].T@(b-a)/length,frames[i].T@(c-a)/length])
        values=np.array(values)
        for j in range(2):
            for axis in range(3):values[:,j,axis]=np.interp(times,times[valid],values[valid,j,axis])
        curves[s]=temporal_fit(values,6.)
    return times,curves,coverage


def sample(times,curves,at,duration,side):
    # Explicit authoring time fit: no claim of recovered metric camera or phase.
    if not np.isfinite(duration) or duration<=0 or not np.isfinite(at):raise ValueError('REFERENCE_ARM_SAMPLE_TIME')
    source_at=times[0]+np.clip(at/duration,0,1)*(times[-1]-times[0])
    return np.array([[np.interp(source_at,times,curves[side][:,j,k]) for k in range(3)] for j in range(2)])
