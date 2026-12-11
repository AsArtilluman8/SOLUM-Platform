"""Visualize two model estimates on the SAME source frame, not ground truth.

For inspection only. No pose correction, confidence mixing or rig generation.
"""
import argparse
import json
from pathlib import Path


BODY=['nose','left_eye','right_eye','left_ear','right_ear','left_shoulder','right_shoulder',
      'left_elbow','right_elbow','left_wrist','right_wrist','left_hip','right_hip',
      'left_knee','right_knee','left_ankle','right_ankle']
EDGES=[(5,6),(5,7),(7,9),(6,8),(8,10),(5,11),(6,12),(11,12),(11,13),(13,15),(12,14),(14,16)]


def review(image,mp_path,rt_path,at,rt_at,output):
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    mp=json.loads(mp_path.read_text());rt=json.loads(rt_path.read_text())
    left=min(mp['rows'],key=lambda r:abs(r['time']-at));right=min(rt['rows'],key=lambda r:abs(r['time']-rt_at))
    if abs(left['time']-at)>.02 or abs(right['time']-rt_at)>.02:raise ValueError('MODEL_REVIEW_FRAME_UNAVAILABLE')
    im=cv2.imread(str(image))
    if im is None:raise ValueError('MODEL_REVIEW_IMAGE')
    h,w=im.shape[:2];ids={n:i for i,n in enumerate(mp['keypoint_names'])}
    points=np.array([left['keypoints'][ids[n]][:2] for n in BODY])*[w/mp['raster'][0],h/mp['raster'][1]]
    newer=np.array(right['image_keypoints'])[:17]*[w/rt['raster'][0],h/rt['raster'][1]]
    panels=[];outside={}
    for name,values,color in [('MediaPipe estimate',points,(255,200,0)),('RTMW3D estimate',newer,(255,0,255))]:
        pane=im.copy();valid=np.isfinite(values).all(axis=1)&(values[:,0]>=0)&(values[:,0]<w)&(values[:,1]>=0)&(values[:,1]<h)
        outside[name]=[BODY[k] for k in np.where(~valid)[0]]
        for a,b in EDGES:
            if valid[a] and valid[b]:cv2.line(pane,tuple(values[a].astype(int)),tuple(values[b].astype(int)),color,3)
        for k,p in enumerate(values):
            if valid[k]:cv2.circle(pane,tuple(p.astype(int)),5,color,-1)
        cv2.rectangle(pane,(0,0),(w,55),(0,0,0),-1)
        cv2.putText(pane,name,(12,35),cv2.FONT_HERSHEY_SIMPLEX,.8,color,2)
        panels.append(pane)
    if not cv2.imwrite(str(output),np.concatenate(panels,axis=1)):raise ValueError('MODEL_REVIEW_WRITE')
    print(json.dumps(dict(output=str(output),mp_time=left['time'],rt_time=right['time'],offscreen_estimates=outside,
        authority='TWO_ESTIMATES_NOT_ANNOTATED_GROUND_TRUTH; confidence scales not compared')))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('image',type=Path);p.add_argument('mp',type=Path);p.add_argument('rt',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--mp-time',type=float,required=True);p.add_argument('--rt-time',type=float,required=True)
    a=p.parse_args();review(a.image,a.mp,a.rt,a.mp_time,a.rt_time,a.output)
