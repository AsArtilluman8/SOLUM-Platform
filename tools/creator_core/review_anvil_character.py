#!/usr/bin/env python3
"""Audit authored parts, material bindings and visible screen layers against a paired GLB."""
import hashlib
import io
import json
import os
from pathlib import Path
import struct

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np
from PIL import Image

from anvil_surface_witness import TriangleWitness,witnesses_for
from check_anvil_portrait_face import front_field
from review_anvil_layers import cast,read_meshes


GLB_LIMIT=8*2**20


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def glb_chunks(raw):
    if not 28<=len(raw)<GLB_LIMIT:
        raise ValueError('ANVIL_REVIEW_GLB_BUDGET')
    tag,version,n,jlen,jkind=struct.unpack_from('<4sIII4s',raw)
    if (tag,version,n,jkind)!=(b'glTF',2,len(raw),b'JSON') or not 0<jlen<len(raw)-28:
        raise ValueError('ANVIL_REVIEW_GLB_HEADER')
    blen,bkind=struct.unpack_from('<I4s',raw,20+jlen)
    if bkind!=b'BIN\0' or 28+jlen+blen!=len(raw):
        raise ValueError('ANVIL_REVIEW_GLB_CHUNKS')
    return json.loads(raw[20:20+jlen]),raw[28+jlen:]


def glb_access(g,data,index,kind,shape):
    a=g['accessors'][index];v=g['bufferViews'][a['bufferView']]
    if (a['componentType'],a['type'])!=(5126,kind) or 'byteStride' in v or 'sparse' in a:
        raise ValueError('ANVIL_REVIEW_EXPECTED_TIGHT_FLOAT_ACCESSOR')
    n=a['count'];offset=v.get('byteOffset',0)+a.get('byteOffset',0)
    span=n*shape*4
    if offset<0 or offset+span>len(data) or span+a.get('byteOffset',0)>v['byteLength']:
        raise ValueError('ANVIL_REVIEW_ACCESSOR_BOUNDS')
    return offset,span,np.frombuffer(data,dtype='<f4',count=n*shape,offset=offset).reshape(-1,shape)


def material_audit(g,data,display):
    image_roles={}; image_details={}; rows={}; uv_bad=[]
    for node in g['nodes']:
        if 'mesh' not in node:continue
        name=display.get(node['name'],node['name'])
        for p in g['meshes'][node['mesh']]['primitives']:
            m=g['materials'][p['material']];pbr=m.get('pbrMetallicRoughness',{})
            bind={};uv_problem=None
            slots={'base_color':pbr.get('baseColorTexture'),'metal_rough':pbr.get('metallicRoughnessTexture'),
                   'normal':m.get('normalTexture'),'ao':m.get('occlusionTexture')}
            for role,tx in slots.items():
                if tx is None:continue
                image_id=g['textures'][tx['index']]['source']; image_roles.setdefault(image_id,set()).add(role)
                uv_key=f'TEXCOORD_{tx.get("texCoord",0)}'
                if uv_key not in p['attributes']:
                    raise ValueError('ANVIL_REVIEW_TEXTURE_WITHOUT_UV')
                _,_,uv=glb_access(g,data,p['attributes'][uv_key],'VEC2',2)
                if len(uv)%3 or 'indices' in p or not np.isfinite(uv).all():
                    raise ValueError('ANVIL_REVIEW_TEXTURE_UV_UNSUPPORTED')
                u,v,w=uv.reshape(-1,3,2).transpose(1,0,2); b=v-u;c=w-u
                area=np.abs(b[:,0]*c[:,1]-b[:,1]*c[:,0]);collapsed=int((area<=1.e-10).sum())
                if collapsed:uv_problem=collapsed
                if image_id not in image_details:
                    i=g['images'][image_id];view=g['bufferViews'][i['bufferView']]
                    offset,size=view.get('byteOffset',0),view['byteLength']
                    if not 0<size<=2**20 or offset<0 or offset+size>len(data):
                        raise ValueError('ANVIL_REVIEW_TEXTURE_PAYLOAD_BOUNDS')
                    im=data[offset:offset+size]
                    with Image.open(io.BytesIO(im)) as f:
                        if f.width*f.height>1024**2:raise ValueError('ANVIL_REVIEW_TEXTURE_BUDGET')
                        image_details[image_id]=dict(extent=f.size,format=f.format,mode=f.mode,sha256=digest(im))
                        f.verify()
                bind[role]=image_id
            if uv_problem:uv_bad.append(dict(part=name,collapsed_uv_triangles=uv_problem))
            rows.setdefault(name,[]).append(dict(material=p['material'],alpha_mode=m.get('alphaMode','OPAQUE'),
                     maps=bind,vertex_colors='COLOR_0' in p['attributes']))
    mixed=[i for i,roles in image_roles.items() if 'base_color' in roles and roles&{'normal','metal_rough','ao'}]
    return dict(parts=rows,embedded_images=image_details,collapsed_uv=uv_bad,
                same_image_as_srgb_and_linear=mixed,
                note='WIRING_AND_UV_DIAGNOSTICS_ONLY_NOT_ARTISTIC_MATERIAL_ACCEPTANCE')


def unwrap_projected_walls(g,data,doc,target_ids):
    """Re-chart only degenerate sidewalls of XY-projected, untilted warp bodies."""
    source={e['id']:e for e in doc['entities']};dst=bytearray(data);report={}
    for node in g['nodes']:
        ident=node.get('name')
        if ident not in target_ids:continue
        e=source[ident];ring=e['ring'];m=g['meshes'][node['mesh']];p,=m['primitives']
        if e['yawDegrees']!=0 or e['finish']['mode']!='warp' or 'indices' in p:
            raise ValueError('ANVIL_REVIEW_WALL_UV_PROFILE')
        faces=np.asarray(m['extras']['triangleFaceIds'])
        _,_,points=glb_access(g,data,p['attributes']['POSITION'],'VEC3',3)
        off,size,uv=glb_access(g,data,p['attributes']['TEXCOORD_0'],'VEC2',2)
        if len(points)!=len(uv) or len(points)!=len(faces)*3:raise ValueError('ANVIL_REVIEW_WALL_UV_LAYOUT')
        result=uv.copy().reshape(-1,3,2);position=points.reshape(-1,3,3);n=0
        xy=np.asarray([q[1:] for q in ring],dtype=float)+np.array(e['origin'][:2])
        edge=np.roll(xy,-1,axis=0)-xy; lengths=np.linalg.norm(edge,axis=1)
        edge_start=np.r_[0.,np.cumsum(lengths)[:-1]];period=sum(lengths)
        for j,(fid,*_) in enumerate(ring):
            selection=faces==fid
            if not selection.any():raise ValueError('ANVIL_REVIEW_WALL_UV_FACE_MISSING')
            original=result[selection]; a=original[:,1]-original[:,0]; b=original[:,2]-original[:,0]
            if not (np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])<=1.e-10).any():continue
            xyz=position[selection].astype(float)
            # One continuous U around the wall; V measures real depth, not height.
            result[selection,:,0]=(edge_start[j]+(xyz[:,:,:2]-xy[j])@(edge[j]/lengths[j]))/period
            result[selection,:,1]=(xyz[:,:,2]-e['origin'][2])/period
            n+=int(selection.sum())
        assert np.array_equal(result[faces<=2],uv.reshape(-1,3,2)[faces<=2])
        report[ident]=n
        dst[off:off+size]=result.astype('<f4',copy=False).tobytes()
    if report.keys()!=target_ids:raise ValueError('ANVIL_REVIEW_WALL_UV_TARGET')
    return bytes(dst),report


def surface_clearance(obj,supports):
    """Signed separation to front-most supported surface at sampled object vertices."""
    pts=obj['points']; coords=[p[:2] for p in pts]
    rows=zip(*(front_field(o)(coords) for o in supports),strict=True)
    values=[]
    for v,row in zip(pts,rows,strict=True):
        z=[d for d in row if d is not None]
        if z:values.append(v[2]-max(z))
    if not values:raise ValueError('ANVIL_REVIEW_NO_SUPPORT_SAMPLES')
    return dict(samples=len(values),unsupported=len(pts)-len(values),
                min_m=min(values),max_m=max(values),median_m=float(np.median(values)),
                behind_by_more_than_1mm=sum(x<-.001 for x in values),
                kind='SIGNED_Z_TO_FRONT_SURFACE_NOT_SOLID_COLLISION_TEST')


def cuff_clearance(palm,sleeve,n):
    mesh=TriangleWitness(sleeve['points'],sleeve['triangles'])
    w=witnesses_for(np.array(palm['points'][:n]),{'outer_sleeve':mesh})
    return dict(samples=n,min_m=w[0]['distance_m'],max_m=w[-1]['distance_m'],nearest=w[0],
                kind='PALM_ROOT_RING_TO_SLEEVE_UNSIGNED_WITNESS')


def screen_zones(raw,display,regions):
    meshes=list(read_meshes(raw));out={}
    for name,(x0,y0,x1,y1,step) in regions.items():
        coords=[(x,y) for y in range(y0,y1+1,step) for x in range(x0,x1+1,step)]
        if len(coords)>100 or not coords:raise ValueError('ANVIL_REVIEW_SCREEN_ZONE_BUDGET')
        rows=[cast(meshes,x,y,display) for x,y in coords]
        first={}
        for row in rows:
            front=row['layers'][0]['part'] if row['layers'] else 'background'
            first[front]=first.get(front,0)+1
        out[name]=dict(front_hit_counts=first,samples=rows)
    return out
