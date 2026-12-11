"""Bounded cold linear-coverage mask stack; never called in a renderer tick.

Composition adapted from EffectCraft masks.rs, pinned source below.
Copyright (c) 2026 ArtCraft Team and the EffectCraft contributors, MIT.
See third_party/notices/effectcraft_masks_MIT.txt. No donor renderer dependency.
Raster Gaussian feather uses Pillow, not parity with donor path rasterization.
"""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageMath

DONOR='effectcraft/8f02f52a44a4b1ea807d8824b92301b96f896a06/crates/render/src/masks.rs'
MAX_PIXELS=1024*1024
MAX_LAYERS=16
MAX_INPUT_BYTES=16*1024*1024
MODES=('ADD','SUBTRACT','INTERSECT','LIGHTEN','DARKEN','DIFFERENCE','NONE')
MAX_PATH_POINTS=128
PATH_SUPERSAMPLE=4


def reject(reason):
    raise ValueError('IMAGE_MASK_'+reason)


def finite(value, low, high):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high


def rasterize_path(size, path):
    """Own cold rasterizer for a simple normalized polygon, NOT kurbo parity.

    EffectCraft admits closed masks only; an unfinished path does not hide the
    layer. Curves, holes, self-intersection and source variable feather are not
    represented here. Rejected ambiguity must not become guessed geometry.
    Pixel space: normalized UV origin top-left, +U right, +V down; clipped canvas.
    No stochastic sampling/seed or world-space interpretation.
    """
    if len(size)!=2 or any(type(v)is not int or v<=0 for v in size) or size[0]*size[1]>MAX_PIXELS:
        reject('PIXEL_BUDGET')
    if not isinstance(path,dict) or set(path)!={'points','closed'} or type(path['closed'])is not bool:
        reject('PATH_SCHEMA')
    points=path['points']
    if not isinstance(points,list) or not 2<=len(points)<=MAX_PATH_POINTS:
        reject('PATH_POINT_BUDGET')
    if any(not isinstance(p,list) or len(p)!=2 or not all(finite(v,-2,3) for v in p) for p in points):
        reject('PATH_NORMALIZED_POINTS')
    if not path['closed']:return None
    if len(points)<3:reject('PATH_CLOSED_POINT_COUNT')
    # Closure is explicit, not a repeated final point. This also bounds the
    # simple-polygon test and rejects degenerate edges before allocation.
    if len({tuple(p) for p in points})!=len(points):reject('PATH_REPEATED_POINT')
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def touches(a,b,p):
        return abs(cross(a,b,p))<=1e-12 and all(min(a[k],b[k])-1e-12<=p[k]<=max(a[k],b[k])+1e-12 for k in (0,1))
    edges=list(zip(points,points[1:]+points[:1]))
    for i,(a,b) in enumerate(edges):
        for j in range(i+1,len(edges)):
            c,d=edges[j]
            if j==i+1 or (i==0 and j==len(edges)-1):continue
            if (cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
                    or touches(a,b,c) or touches(a,b,d) or touches(c,d,a) or touches(c,d,b)):
                reject('PATH_SELF_INTERSECTION')
    area=sum(a[0]*b[1]-b[0]*a[1] for a,b in edges)
    if abs(area)<1e-12:reject('PATH_ZERO_AREA')
    for i in range(len(points)):
        a,b,c=points[i-1],points[i],points[(i+1)%len(points)]
        if abs(cross(a,b,c))<=1e-12 and (b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1])<0:
            reject('PATH_OVERLAPPING_EDGE')
    scale=PATH_SUPERSAMPLE
    image=Image.new('L',(size[0]*scale,size[1]*scale))
    ImageDraw.Draw(image).polygon([(p[0]*size[0]*scale,p[1]*size[1]*scale) for p in points],fill=255)
    return image.resize(tuple(size),Image.Resampling.BOX)


def compose(size, layers):
    """Each row: L image, mode, opacity0..1, invert bool, raster feather radius0..32.

    Linear float coverage until ONE final floor-to-u8 conversion. Input untouched.
    No active masks returns full coverage, equivalent to donor apply(False).
    """
    if len(size)!=2 or any(type(v)is not int or v<=0 for v in size) or size[0]*size[1]>MAX_PIXELS:
        reject('PIXEL_BUDGET')
    if not isinstance(layers,(list,tuple)) or not 0<=len(layers)<=MAX_LAYERS:reject('LAYER_BUDGET')
    acc=None
    for row in layers:
        if not isinstance(row,dict) or set(row)-{'image','mode','opacity','invert','feather'}:reject('ROW_SCHEMA')
        image=row.get('image');mode=row.get('mode','ADD');opacity=row.get('opacity',1)
        invert=row.get('invert',False);feather=row.get('feather',0)
        if not isinstance(image,Image.Image) or image.mode!='L' or image.size!=tuple(size):reject('LINEAR_L_SIZE_REQUIRED')
        if mode not in MODES or type(invert)is not bool or not finite(opacity,0,1) or not finite(feather,0,32):reject('CONTROLS')
        if mode=='NONE':continue
        if feather:image=image.filter(ImageFilter.GaussianBlur(feather))
        c=image.convert('F')
        c=ImageMath.lambda_eval(lambda v:(1-v['c']/255)*opacity if invert else v['c']/255*opacity,c=c)
        if acc is None:
            acc=Image.new('F',size,1 if mode=='SUBTRACT' else 0)
            if mode in ('INTERSECT','DARKEN'):mode='ADD'
        if mode=='ADD':acc=ImageMath.lambda_eval(lambda v:v['a']+v['c']-v['a']*v['c'],a=acc,c=c)
        elif mode=='SUBTRACT':acc=ImageMath.lambda_eval(lambda v:v['a']*(1-v['c']),a=acc,c=c)
        elif mode=='INTERSECT':acc=ImageMath.lambda_eval(lambda v:v['a']*v['c'],a=acc,c=c)
        elif mode=='LIGHTEN':acc=ImageMath.lambda_eval(lambda v:v['max'](v['a'],v['c']),a=acc,c=c)
        elif mode=='DARKEN':acc=ImageMath.lambda_eval(lambda v:v['min'](v['a'],v['c']),a=acc,c=c)
        elif mode=='DIFFERENCE':acc=ImageMath.lambda_eval(lambda v:abs(v['a']-v['c']),a=acc,c=c)
    if acc is None:return Image.new('L',size,255)
    return ImageMath.lambda_eval(lambda v:v['min'](v['max'](v['a'],0),1)*255,a=acc).convert('L')


def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:reject('DUPLICATE_JSON_KEY')
        out[key]=value
    return out


def _hash(path):
    with path.open('rb') as stream:raw=stream.read(MAX_INPUT_BYTES+1)
    if len(raw)>MAX_INPUT_BYTES:reject('INPUT_BYTE_BUDGET')
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class PreparedStack:
    coverage: Image.Image
    provenance: dict
    inputs: tuple

    def verify(self):
        for path,sha in self.inputs:
            if not path.is_file() or path.stat().st_size>MAX_INPUT_BYTES or _hash(path)!=sha:
                reject('SOURCE_CHANGED')


def load_stack(manifest, size):
    """v1 PNG8 gray or v2 PNG/simple path; strict scope and no color guessing."""
    manifest=Path(manifest).resolve()
    if not manifest.is_file() or manifest.stat().st_size>65536:reject('MANIFEST_BUDGET')
    with manifest.open('rb') as stream:raw=stream.read(65537)
    if len(raw)>65536:reject('MANIFEST_BUDGET')
    sha=hashlib.sha256(raw).hexdigest()
    document=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
    if not isinstance(document,dict) or set(document)!={'schema','layers'} or document['schema'] not in ('solum.vfx.mask-stack/v1','solum.vfx.mask-stack/v2'):reject('SCHEMA')
    layers=document['layers']
    if not isinstance(layers,list) or not 1<=len(layers)<=MAX_LAYERS:reject('LAYER_BUDGET')
    root=manifest.parent;inputs=[(manifest,sha)];rows=[];metadata=[];total=0
    for layer in layers:
        if not isinstance(layer,dict) or set(layer)-{'file','path','mode','opacity','invert','feather'}:reject('ROW_SCHEMA')
        if ('file'in layer)==('path'in layer):reject('ROW_ONE_SOURCE_REQUIRED')
        if 'path'in layer:
            if document['schema']!='solum.vfx.mask-stack/v2':reject('PATH_REQUIRES_V2')
            coverage=rasterize_path(size,layer['path'])
            # Controls validated even for unfinished/disabled paths, so invalid
            # metadata cannot be silently persisted as an apparently valid job.
            mode=layer.get('mode','ADD');opacity=layer.get('opacity',1)
            if mode not in MODES or not finite(opacity,0,1) or type(layer.get('invert',False))is not bool or not finite(layer.get('feather',0),0,32):reject('CONTROLS')
            metadata.append(dict(**layer,rasterizer='SOLUM_PILLOW_SIMPLE_POLYGON_SS4_BOX_NOT_DONOR_PIXEL_PARITY',
                coordinate_space='NORMALIZED_TOP_LEFT_U_RIGHT_V_DOWN',stochastic=False,seed=None,
                applied=coverage is not None and mode!='NONE'))
            if coverage is not None:
                row={k:v for k,v in layer.items() if k!='path'};row['image']=coverage;rows.append(row)
            continue
        if not isinstance(layer.get('file'),str):reject('ROW_SCHEMA')
        name=layer['file']
        if not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:reject('PATH_ESCAPE')
        path=(root/name).resolve()
        if root not in path.parents or not path.is_file():reject('PATH_ESCAPE')
        with path.open('rb') as stream:raw=stream.read(MAX_INPUT_BYTES-total+1)
        total+=len(raw)
        if total>MAX_INPUT_BYTES:reject('INPUT_BYTE_BUDGET')
        source_sha=hashlib.sha256(raw).hexdigest()
        import io
        with Image.open(io.BytesIO(raw)) as image:
            if image.format!='PNG' or image.mode!='L' or image.size!=tuple(size) or image.width*image.height>MAX_PIXELS:
                reject('PNG_LINEAR_L_SIZE_REQUIRED')
            if image.info.get('icc_profile') or ('gamma' in image.info and image.info['gamma']!=1):reject('COLOR_PROFILE')
            image.load();coverage=image.copy()
        row={k:v for k,v in layer.items() if k!='file'};row['image']=coverage;rows.append(row)
        metadata.append(dict(**layer,sha256=source_sha,bytes=len(raw)))
        inputs.append((path,source_sha))
    result=PreparedStack(compose(size,rows),dict(schema=document['schema'],manifest_sha256=sha,tool_sha256=_hash(Path(__file__)),
        donor=DONOR,coverage_space='LINEAR_0_1',quantization='FLOAT_THEN_FLOOR_U8',
        feather='PILLOW_RASTER_GAUSSIAN_RADIUS_NOT_DONOR_PATH_FEATHER',layers=metadata),tuple(inputs))
    result.verify()
    return result
