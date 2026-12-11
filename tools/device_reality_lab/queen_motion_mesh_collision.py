"""Actual skinned triangle intersections for nonadjacent semantic body regions.

Does not infer hidden ground contacts. Coplanar contacts are not crossings.
Checks all requested samples, not only selected screenshots. Bounded receipts.
"""
import argparse
import json
from pathlib import Path
import struct
import numpy as np
import queen_motion_pilot as m
from queen_motion_refine import load_skin_surface
from queen_motion_skeleton_video import glb_tracks
from queen_motion_body_repair import read_pose


def triangles(path):
    with path.open('rb') as f:
        f.read(12);n,k=struct.unpack('<II',f.read(8));doc=json.loads(f.read(n))
        n,k=struct.unpack('<II',f.read(8));binary=f.read(n)
    skin_names=[b['name'] for b in json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']['bones']]
    nodes=[v for v in doc['nodes'] if 'mesh'in v and 'skin'in v and
           [doc['nodes'][j].get('name') for j in doc['skins'][v['skin']]['joints']]==skin_names]
    if len(nodes)!=1:raise ValueError('MESH_COLLISION_SKIN_NOT_UNIQUE')
    start=0;offsets={};result=[]
    for primitive in doc['meshes'][nodes[0]['mesh']]['primitives']:
        if primitive.get('mode',4)!=4:raise ValueError('NOT_TRIANGLES')
        attrs=primitive['attributes'];key=(attrs['POSITION'],attrs['JOINTS_0'],attrs['WEIGHTS_0'])
        if key not in offsets:
            offsets[key]=start;start+=doc['accessors'][attrs['POSITION']]['count']
        ac=doc['accessors'][primitive['indices']];view=doc['bufferViews'][ac['bufferView']]
        dtype={5123:'<u2',5125:'<u4',5121:'u1'}[ac['componentType']]
        indices=np.frombuffer(binary,dtype=dtype,count=ac['count'],offset=view.get('byteOffset',0)+ac.get('byteOffset',0))
        result.append(indices.astype(int).reshape(-1,3)+offsets[key])
    return np.concatenate(result)


def regions(surface,rig,faces):
    _,joints,weights,_=surface
    labels={}
    # Adjacent crotch/groin seam is not a nonadjacent-leg collision test.
    bt=np.array([b['local_bind_trs']['translation_m'] for b in rig['bones']])
    bq=np.array([b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']])
    bw,_=m.fk(rig,bt,bq);palette=bw@surface[3]
    bv=np.zeros((len(surface[0]),3))
    for slot in range(4):
        bv+=np.einsum('nij,nj->ni',palette[joints[:,slot],:3,:],surface[0])*weights[:,slot,None]
    names={b['name']:i for i,b in enumerate(rig['bones'])}
    for label,prefixes in [('left_leg',('thigh_l','calf_l','foot_l','ball_l')),
                           ('right_leg',('thigh_r','calf_r','foot_r','ball_r')),
                           ('left_arm',('lowerarm_l','hand_l','thumb_','index_','middle_','ring_','pinky_')),
                           ('right_arm',('lowerarm_r','hand_r','thumb_','index_','middle_','ring_','pinky_')),
                           ('torso',('pelvis','spine_'))]:
        ids=[]
        for i,b in enumerate(rig['bones']):
            name=b['name']
            if label.endswith('arm'):
                side='l' if label.startswith('left') else 'r'
                take=name.endswith('_'+side) and name.startswith(('lowerarm','hand','thumb_','index_','middle_','ring_','pinky_'))
            elif label.endswith('leg'):
                side='l' if label.startswith('left') else 'r'
                take=name.endswith('_'+side) and name.startswith(('thigh','calf','foot','ball'))
            else:take=name.startswith(prefixes)
            if take:ids.append(i)
        membership=(weights*np.isin(joints,ids)).sum(axis=1)>.6
        if label.endswith('leg'):
            side='l' if label.startswith('left') else 'r'
            hip=bw[names['thigh_'+side],:3,3];knee=bw[names['calf_'+side],:3,3]
            membership&=bv[:,1]<hip[1]-.25*np.linalg.norm(knee-hip)
        labels[label]=faces[np.all(membership[faces],axis=1)]
    return labels


def crossings(a,b):
    """Vectorized triangle pairs: strict interior segment hits on both sides."""
    hit=np.zeros(len(a),bool)
    for source,target in ((a,b),(b,a)):
        edge1=target[:,1]-target[:,0];edge2=target[:,2]-target[:,0]
        for j in range(3):
            origin=source[:,j];direction=source[:,(j+1)%3]-origin
            h=np.cross(direction,edge2);det=np.einsum('ij,ij->i',edge1,h)
            valid=np.abs(det)>1e-12
            inv=np.zeros_like(det);inv[valid]=1/det[valid]
            s=origin-target[:,0];u=inv*np.einsum('ij,ij->i',s,h)
            q=np.cross(s,edge1);v=inv*np.einsum('ij,ij->i',direction,q)
            at=inv*np.einsum('ij,ij->i',edge2,q)
            hit|=valid&(u>1e-6)&(v>1e-6)&(u+v<1-1e-6)&(at>1e-6)&(at<1-1e-6)
    return hit


def count_pairs(verts,left,right,max_examples=3):
    if not len(left) or not len(right):return 0,[]
    a=verts[left];b=verts[right]
    # Disjoint region/triangle bounds are eliminated before pair products.
    amin=a.min(axis=1);amax=a.max(axis=1);bmin=b.min(axis=1);bmax=b.max(axis=1)
    if np.any(amax.max(axis=0)<bmin.min(axis=0)) or np.any(bmax.max(axis=0)<amin.min(axis=0)):return 0,[]
    keepa=((amax>=bmin.min(axis=0))&(amin<=bmax.max(axis=0))).all(axis=1)
    keepb=((bmax>=amin.min(axis=0))&(bmin<=amax.max(axis=0))).all(axis=1)
    ai=np.flatnonzero(keepa);bi=np.flatnonzero(keepb)
    a=a[ai];b=b[bi]
    if not len(a) or not len(b):return 0,[]
    bmin=b.min(axis=1);bmax=b.max(axis=1)
    count=0;examples=[]
    for start in range(0,len(a),128):
        chunk=a[start:start+128]
        low=chunk.min(axis=1);high=chunk.max(axis=1)
        candidates=np.flatnonzero(((bmax>=low.min(axis=0))&(bmin<=high.max(axis=0))).all(axis=1))
        if not len(candidates):continue
        broad=((high[:,None,:]>=bmin[candidates][None,:,:])&(low[:,None,:]<=bmax[candidates][None,:,:])).all(axis=2)
        ia,ib=np.where(broad)
        if not len(ia):continue
        ib=candidates[ib]
        intersects=crossings(chunk[ia],b[ib])
        count+=int(intersects.sum())
        if len(examples)<max_examples:
            for x,y in zip(ia[intersects],ib[intersects]):
                examples.append([int(ai[start+x]),int(bi[y])])
                if len(examples)>=max_examples:break
    return count,examples


def inspect(glb,output,rate=30,start=0.,duration=2.4666666667,bind=False):
    rig=json.loads((m.SOURCE/'queen_animation.json').read_text())['rig']
    surface=load_skin_surface(m.SOURCE/'queen_trial.glb',rig)
    positions,joints,weights,inverse=surface;faces=triangles(m.SOURCE/'queen_trial.glb')
    if not 0<=start<=42 or not 0<=duration<=2.5:raise ValueError('MESH_AUDIT_TIME_BOUND')
    groups=regions(surface,rig,faces);times=start+np.arange(round(duration*rate)+1)/rate
    ts,qs=read_pose(rig,glb_tracks(glb),times)
    if bind:
        ts[:]=[b['local_bind_trs']['translation_m'] for b in rig['bones']]
        qs[:]=[b['local_bind_trs']['rotation_xyzw'] for b in rig['bones']]
    pairs=[('left_leg','right_leg'),('left_arm','torso'),('right_arm','torso'),
           ('left_arm','left_leg'),('right_arm','right_leg')]
    counts={a+'__'+b:0 for a,b in pairs};totals=counts.copy();first={};peak=counts.copy()
    for at,t,q in zip(times,ts,qs):
        w,_=m.fk(rig,t,q);palette=w@inverse
        verts=np.zeros((len(positions),3))
        for slot in range(4):
            verts+=np.einsum('nij,nj->ni',palette[joints[:,slot],:3,:],positions)*weights[:,slot,None]
        for a,b in pairs:
            key=a+'__'+b;count,example=count_pairs(verts,groups[a],groups[b])
            totals[key]+=count;peak[key]=max(peak[key],count)
            if count:
                counts[key]+=1
                first.setdefault(key,dict(time=float(at),triangle_pairs=example))
    result=dict(glb=str(glb),glb_sha256=m.digest(glb),sample_hz=rate,sample_count=len(times),
                triangle_counts={k:len(v) for k,v in groups.items()},
                intersecting_frame_counts=counts,intersection_pair_totals=totals,peak_triangle_pairs=peak,
                first_examples=first,authority='ACTUAL_LINEAR_BLEND_SKIN_TRIANGLE_SURFACE_CROSSINGS',
                limitations=['strict interior triangle intersections only; tangency/coplanarity excluded',
                             'proximal quarter-thigh/groin adjacency excluded in bind space',
                             'pure region triangles only; mixed-weight boundaries excluded',
                             'not full volumetric containment or all possible body-region pairs'])
    output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('glb',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--hz',type=int,choices=[10,30,60],default=30)
    p.add_argument('--start',type=float,default=0.);p.add_argument('--duration',type=float,default=2.4666666667)
    p.add_argument('--bind',action='store_true')
    a=p.parse_args();inspect(a.glb,a.output,a.hz,a.start,a.duration,a.bind)
