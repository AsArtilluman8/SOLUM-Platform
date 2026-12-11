#!/usr/bin/env python3
"""Explain background gaps and transparent layers in an Anvil Vulkan still.

Geometry comes from the exact review GLB; this does not simulate shader alpha,
depth sorting, antialiasing or optical transmission.
"""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct

import numpy as np


W,H=1280,720
EYE=np.array([52.,43.,84.]); TARGET=np.array([-1.,1.,2.])


def ray(px,py):
    forward=TARGET-EYE; forward/=np.linalg.norm(forward)
    right=np.cross(forward,np.array([0.,1.,0.])); right/=np.linalg.norm(right)
    up=np.cross(right,forward)
    f=H*.5/math.tan(math.radians(20.))
    return forward+right*(px+.5-W*.5)/f+up*(H*.5-py-.5)/f


def read_meshes(raw):
    magic,version,size,js,kind=struct.unpack_from('<4sIII4s',raw,0)
    if (magic,version,size,kind)!=(b'glTF',2,len(raw),b'JSON'):
        raise ValueError('ANVIL_LAYERS_GLB_FORMAT')
    geom=json.loads(raw[20:20+js]); data=memoryview(raw)[28+js:]
    root=geom['nodes'][0]; matrix=np.reshape(root['matrix'],(4,4),order='F')
    for child in root['children']:
        node=geom['nodes'][child]
        if set(node)!={'name','mesh'}:
            raise ValueError('ANVIL_LAYERS_EXPECTED_SINGLE_ROOT_MATRIX')
        for prim in geom['meshes'][node['mesh']]['primitives']:
            access=geom['accessors'][prim['attributes']['POSITION']]
            view=geom['bufferViews'][access['bufferView']]
            if (access['componentType'],access['type'],access['count']%3,prim.get('mode',4))!=(5126,'VEC3',0,4) or 'indices' in prim:
                raise ValueError('ANVIL_LAYERS_EXPECTED_PACKED_TRIANGLES')
            pts=np.frombuffer(data,dtype='<f4',count=access['count']*3,offset=view['byteOffset']).reshape(-1,3)
            pts=pts@matrix[:3,:3].T+matrix[:3,3]
            a,b,c=pts.reshape(-1,3,3).transpose(1,0,2)
            mode=geom['materials'][prim['material']].get('alphaMode','OPAQUE')
            if mode not in ('OPAQUE','BLEND'):
                mode='UNKNOWN_ALPHA'
            yield node['name'],mode,a,b-a,c-a


def cast(meshes,px,py,parts):
    direction=ray(px,py); hits={}
    for entity,mode,base,u,v in meshes:
        p=np.cross(direction,v); determinant=np.einsum('ij,ij->i',u,p)
        valid=np.abs(determinant)>1.e-12
        reciprocal=np.zeros_like(determinant);reciprocal[valid]=1./determinant[valid]
        off=EYE-base
        coord1=np.einsum('ij,ij->i',off,p)*reciprocal
        q=np.cross(off,u)
        coord2=(q@direction)*reciprocal
        where=np.einsum('ij,ij->i',v,q)*reciprocal
        distances=where[valid&(coord1>=0.)&(coord2>=0.)&(coord1+coord2<=1.)&(where>=.5)&(where<=340.)]
        if len(distances):
            key=(parts.get(entity,entity),mode)
            hits[key]=min(hits.get(key,float('inf')),float(distances.min()))
    layers=[dict(part=n,alpha=m,depth=d) for (n,m),d in sorted(hits.items(),key=lambda p:p[1])]
    back=next((h['part'] for h in layers if h['alpha']=='OPAQUE'),None)
    return dict(pixel=[px,py],layers=layers,opaque_backing=back,
                kind=('UNVERIFIED_ALPHA' if any(h['alpha']=='UNKNOWN_ALPHA' for h in layers) else
                      'EMPTY_VIEW_RAY' if not layers else 'BLEND_WITHOUT_OPAQUE_BACKING' if back is None else
                      'OPAQUE_BACKING_PRESENT'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--glb',type=Path,required=True)
    p.add_argument('--recipe',type=Path,required=True)
    p.add_argument('--roi',type=int,nargs=4,required=True)
    p.add_argument('--step',type=int,default=7)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    x0,y0,x1,y1=args.roi
    if not 0<=x0<=x1<W or not 0<=y0<=y1<H or not 3<=args.step<=32:
        p.error('Invalid ROI or step')
    pixels=[(x,y) for y in range(y0,y1+1,args.step) for x in range(x0,x1+1,args.step)]
    if len(pixels)>300 or not 0<args.glb.stat().st_size<8*2**20:
        p.error('Review budget exceeded')
    raw=args.glb.read_bytes(); parts={v:k for k,v in json.loads(args.recipe.read_text())['parts'].items()}
    meshes=list(read_meshes(raw));samples=[cast(meshes,x,y,parts) for x,y in pixels]
    counts=dict(Counter(s['kind'] for s in samples))
    with args.output.open('x') as f:
        json.dump(dict(OWNER='ANVIL_REVIEW_SCREEN_LAYERS',EXPECTED='NAMED_TRIANGLE_DEPTH_WITNESSES',
                       ACTUAL='OFFSCREEN_GEOMETRY_ALPHA_MODE_ONLY',REASON_CODE='ROI_TRIANGLES_TRACED',
                       INPUT_STATE=dict(glb_sha256=hashlib.sha256(raw).hexdigest(),extent=[W,H],roi=args.roi,step=args.step),
                       ACTION_TAKEN='NEVER_INFER_PHYSICAL_OPTICS_OR_INPAINT_GAPS',counts=counts,samples=samples),f,indent=2)
        f.write('\n')
    print(json.dumps(counts))


if __name__=='__main__':
    main()
