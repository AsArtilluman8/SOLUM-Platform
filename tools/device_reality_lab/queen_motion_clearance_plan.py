"""Derive constant arm clearance from a whole exported clip, not one screenshot.

YZ-grid envelope is conservative. Final triangle audit remains independent.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_refine import load_skin_surface,skin_region
from queen_motion_body_repair import read_pose
from queen_motion_skeleton_video import glb_tracks


def required_shift(arm,leg,left,cell=.04,margin=.008):
    origin=np.minimum(arm[:,1:].min(axis=0),leg[:,1:].min(axis=0))-cell*2
    a=np.floor((arm[:,1:]-origin)/cell).astype(int);b=np.floor((leg[:,1:]-origin)/cell).astype(int)
    shape=np.maximum(a.max(axis=0),b.max(axis=0))+3
    grid=np.full(tuple(shape),np.inf if left else -np.inf)
    if left:np.minimum.at(grid,(b[:,0],b[:,1]),leg[:,0])
    else:np.maximum.at(grid,(b[:,0],b[:,1]),leg[:,0])
    peak=0.
    for dy in (-1,0,1):
        for dz in (-1,0,1):
            index=a+[dy,dz];valid=(index>=0).all(axis=1)&(index<shape).all(axis=1)
            boundary=grid[index[valid,0],index[valid,1]]
            needed=arm[valid,0]-boundary+margin if left else boundary-arm[valid,0]+margin
            finite=needed[np.isfinite(needed)]
            if len(finite):peak=max(peak,float(finite.max()))
    return peak


def build(folder,plan_path,output):
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    regions={}
    for side in ('l','r'):
        for role,prefixes in [('arm',('lowerarm','hand','thumb_','index_','middle_','ring_','pinky_')),
                              ('leg',('thigh','calf','foot','ball'))]:
            ids=[i for i,b in enumerate(rig['bones']) if b['name'].endswith('_'+side) and b['name'].startswith(prefixes)]
            regions[side+'_'+role]=skin_region(surface,ids)
    path=folder/'queen_repaired.glb';times=np.arange(149)/60
    ts,qs=read_pose(rig,glb_tracks(path),times);peak={s:0. for s in ('l','r')};when={s:0. for s in peak}
    for at,t,q in zip(times,ts,qs):
        w,_=m.fk(rig,t,q)
        for s in peak:
            verts={}
            for role in ('arm','leg'):
                p,j,weights,inverse=regions[s+'_'+role];palette=w@inverse
                verts[role]=sum(np.einsum('nij,nj->ni',palette[j[:,slot],:3,:],p)*weights[:,slot,None] for slot in range(4))
            value=required_shift(verts['arm'],verts['leg'],s=='l')
            if value>peak[s]:peak[s]=value;when[s]=float(at)
    if max(peak.values())>.15:raise ValueError('ARM_CLEARANCE_REQUIRES_NEW_AUTHORING:'+str(peak))
    plan=json.loads(plan_path.read_text())
    previous=plan.get('arm_clearance_extra_m',{'l':0.,'r':0.})
    plan['arm_clearance_extra_m']={s:float(previous.get(s,0)+peak[s]) for s in peak}
    plan['clearance_provenance']={'source_glb_sha256':m.digest(path),'samples':149,'sample_hz':60,
        'authority':'CONSERVATIVE_ACTUAL_SKIN_YZ_ENVELOPE_NOT_TRIANGLE_PASS','required_shift_m':peak,'peak_times':when}
    if output.exists():raise FileExistsError(output)
    output.write_text(json.dumps(plan,indent=2));print(json.dumps(plan['clearance_provenance'],indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('plan',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();build(a.folder,a.plan,a.output)
