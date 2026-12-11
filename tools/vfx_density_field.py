"""Bounded cold procedural RGBA fields; no renderer, file inputs or ML claim.

Resource parameters are persisted by the existing semantic job owner. Integer
hash/value noise is local and seeded, not a donor-parity or fluid simulation.
"""
import hashlib
import math
import numpy as np
from PIL import Image

VERSION = 'solum.vfx.density-field/v1'

def validate(spec):
    def need(ok, reason):
        if not ok: raise ValueError('DENSITY_FIELD_' + reason)
    need(isinstance(spec, dict) and set(spec) == {
        'schema','size','seed','rgb','frequency','octaves','roughness',
        'envelope','radius','feather','threshold','contrast'}, 'FIELDS')
    need(spec['schema'] == VERSION, 'VERSION')
    size=spec['size']
    need(isinstance(size,list) and len(size)==2 and all(type(v)is int and 8<=v<=512 for v in size), 'SIZE')
    need(type(spec['seed'])is int and 0<=spec['seed']<=2147483647, 'SEED')
    need(isinstance(spec['rgb'],list) and len(spec['rgb'])==3 and all(type(v)is int and 0<=v<=255 for v in spec['rgb']), 'RGB')
    need(type(spec['octaves'])is int and 1<=spec['octaves']<=6, 'OCTAVES')
    for key,low,high in [('frequency',1,16),('roughness',0,1),('radius',.05,1),
                         ('feather',.001,.5),('threshold',0,.95),('contrast',.1,8)]:
        v=spec[key];need(type(v)in (int,float) and math.isfinite(v) and low<=v<=high, key.upper())
    need(spec['envelope'] in ('radial','ring','none'), 'ENVELOPE')
    return spec

def _hash(x,y,seed):
    # uint64 products explicitly mask to32bits. No platform-dependent signed
    # overflow, global RNG or NumPy random implementation in the asset contract.
    h=(x.astype(np.uint64)*374761393+y.astype(np.uint64)*668265263+seed*1442695041)&0xffffffff
    h=((h^(h>>13))*1274126177)&0xffffffff
    return ((h^(h>>16))&0xffffffff).astype(np.float64)/4294967295

def _noise(u,v,frequency,seed):
    x=u*frequency;y=v*frequency;ix=np.floor(x).astype(np.uint64);iy=np.floor(y).astype(np.uint64)
    fx=x-ix;fy=y-iy;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy)
    lo=_hash(ix,iy,seed)*(1-fx)+_hash(ix+1,iy,seed)*fx
    hi=_hash(ix,iy+1,seed)*(1-fx)+_hash(ix+1,iy+1,seed)*fx
    return lo*(1-fy)+hi*fy

def generate(spec):
    spec=validate(spec);w,h=spec['size']
    u,v=np.meshgrid((np.arange(w,dtype=np.float64)+.5)/w,(np.arange(h,dtype=np.float64)+.5)/h)
    field=np.zeros((h,w),dtype=np.float64);weight=1.;normalizer=0.
    for octave in range(spec['octaves']):
        field+=weight*_noise(u,v,spec['frequency']*(2**octave),spec['seed']+octave*7919)
        normalizer+=weight;weight*=spec['roughness']
    density=np.clip((field/normalizer-spec['threshold'])/(1-spec['threshold']),0,1)**spec['contrast']
    radius=np.sqrt((2*u-1)**2+(2*v-1)**2)
    distance=np.abs(radius-spec['radius']) if spec['envelope']=='ring' else radius
    edge=spec['feather'] if spec['envelope']=='ring' else spec['radius']
    if spec['envelope']!='none':
        coverage=np.clip((edge-distance)/spec['feather'],0,1)
        coverage=coverage*coverage*(3-2*coverage);density*=coverage
    rgba=np.empty((h,w,4),dtype=np.uint8);rgba[:,:,:3]=spec['rgb']
    rgba[:,:,3]=np.floor(np.clip(density,0,1)*255+.5).astype(np.uint8)
    # Straight alpha, RGB remains unassociated even in transparent texels.
    return Image.fromarray(rgba,'RGBA')

def prepare(spec,path):
    image=generate(spec)
    if image.getextrema()[3][1]==0:
        raise ValueError('DENSITY_FIELD_EMPTY_ALPHA')
    image.save(path,format='PNG',compress_level=6)
    return dict(owner=VERSION,parameters=spec,width=image.width,height=image.height,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                color_space='srgb',alpha_mode='straight',
                temporal='STATIC_FIELD_NOT_ANIMATED_FLIPBOOK',source='SOLUM_PROCEDURAL_NO_EXTERNAL_ART')
