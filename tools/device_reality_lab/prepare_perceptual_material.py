#!/usr/bin/env python3
"""Isolated import-time material representation; content-keyed, no asset-name decisions.

PNG RGB + separately declared linear R AO -> full-resolution SRGB/linear ASTC4x4.
Unsupported semantics fail closed. No normals/coverage compression in this V1.
Each mip is filtered from SOURCE (2x2 linear box), then compressed independently.
Error bounds SCREEN textures only; actual frame/motion gate is mandatory, not implied.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import numpy as np
from PIL import Image

SCHEMA = 'solum.perceptual_material_astc/probe-v1'
POLICY = {'rgb_rmse_u8': 4.0, 'rgb_p99_u8': 16.0,
          'ao_rmse_u8': 3.0, 'ao_p99_u8': 12.0, 'max_u8': 64.0}

def digest(b):
    return hashlib.sha256(b).hexdigest()

def linear(x):
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)

def srgb(x):
    return np.where(x <= .0031308, x*12.92, 1.055*np.maximum(x,0)**(1/2.4)-.055)

def downsample(src, color_srgb):
    a=src.astype(np.float32)/255
    if color_srgb: a[:,:,:3]=linear(a[:,:,:3])
    # Inputs are power-of-two; same 2x2 level-by-level filter as SOURCE blit.
    if a.shape[0]>1: a=(a[0::2]+a[1::2])*.5
    if a.shape[1]>1: a=(a[:,0::2]+a[:,1::2])*.5
    if color_srgb: a[:,:,:3]=srgb(a[:,:,:3])
    return np.clip(np.rint(a*255),0,255).astype(np.uint8)

def prepare(rgb_path, ao_path, out_root, codec, color_srgb=True,
            codec_kind='BASIS_UASTC'):
    if codec_kind not in ('BASIS_UASTC', 'ARM_ASTCENC'):
        raise ValueError('UNSUPPORTED_CODEC_SOURCE')
    started=time.monotonic()
    rgb_bytes=Path(rgb_path).read_bytes()
    ao_bytes=Path(ao_path).read_bytes() if ao_path else b'OPAQUE_UNUSED_ALPHA_255'
    compiler=digest(Path(codec).read_bytes())
    source={'rgbSha256':digest(rgb_bytes), 'alphaSha256':digest(ao_bytes),
            'rgbSemantic':'BASE_COLOR',
            'alphaSemantic':'AO_R_LINEAR' if ao_path else 'OPAQUE_UNUSED_ALPHA_255',
            'srgb':color_srgb, 'schema':SCHEMA, 'compilerSha256':compiler,
            'mipFilter':'SOURCE_RECURSIVE_LINEAR_BOX_UNORM8', 'errorPolicy':POLICY,
            'codecKind':codec_kind,
            'encodePolicy':'THOROUGH_4X4_NO_RDO' if codec_kind=='ARM_ASTCENC' else 'UASTC_SLOWER_ASTC_ERROR'}
    key=digest(json.dumps(source,sort_keys=True,separators=(',',':')).encode())
    dest=Path(out_root)/key; manifest=dest/'metadata.json'
    if manifest.exists():
        m=json.loads(manifest.read_text())
        if m['source']==source and all(digest((dest/l['file']).read_bytes())==l['sha256']
                                      for l in m['levels']):
            return {**m,'cacheHit':True,'lookupSeconds':time.monotonic()-started}
        raise ValueError('PREPARED_PAYLOAD_INTEGRITY_MISMATCH_SOURCE')
    rgb=np.asarray(Image.open(rgb_path).convert('RGB'))
    ao=(np.asarray(Image.open(ao_path).convert('RGB'))[:,:,0] if ao_path
        else np.full(rgb.shape[:2],255,np.uint8))
    if rgb.shape[:2]!=ao.shape or any(n<1 or n>2048 or n&(n-1) for n in ao.shape):
        raise ValueError('UNSUPPORTED_DIMENSIONS_SOURCE')
    pixels=np.dstack((rgb,ao)); dest.mkdir(parents=True,exist_ok=False)
    levels=[]; error_ok=True
    with tempfile.TemporaryDirectory(prefix='encode-',dir=dest) as tmp:
        tmp=Path(tmp)
        while True:
            index=len(levels); h,w=pixels.shape[:2]
            inp=tmp/'input.rgba'; decoded=tmp/'decoded.rgba'
            inp.write_bytes(pixels.tobytes())
            target=dest/f'mip{index}.astcblocks'
            executable=str(Path(codec).absolute())
            if codec_kind=='ARM_ASTCENC':
                png=tmp/'source.png'; compressed=tmp/'encoded.astc'; preview=tmp/'decoded.png'
                Image.fromarray(pixels).save(png)
                commands=[[executable,'-cs' if color_srgb else '-cl',str(png),str(compressed),
                           '4x4','-thorough','-j','3','-silent'],
                          [executable,'-ds' if color_srgb else '-dl',str(compressed),str(preview),'-silent']]
                for cmd in commands:
                    run=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=120)
                    if run.returncode:
                        raise RuntimeError(f'ASTC_CODEC_FAILED_SOURCE:{run.returncode}:{run.stdout[-1500:]}')
                payload=compressed.read_bytes()
                if (payload[:7]!=bytes.fromhex('13aba15c040401')
                        or int.from_bytes(payload[7:10],'little')!=w
                        or int.from_bytes(payload[10:13],'little')!=h
                        or payload[13:16]!=b'\x01\x00\x00'
                        or len(payload)!=16+((w+3)//4)*((h+3)//4)*16):
                    raise ValueError('ASTC_HEADER_INVALID_SOURCE')
                target.write_bytes(payload[16:])
                actual=np.asarray(Image.open(preview).convert('RGBA'))
            else:
                cmd=[executable,str(w),str(h),str(int(color_srgb)),str(inp),str(target),str(decoded)]
                run=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=120)
                if run.returncode: raise RuntimeError(f'ENCODE_FAILED_SOURCE:{run.returncode}:{run.stdout[-1500:]}')
                actual=np.frombuffer(decoded.read_bytes(),np.uint8).reshape(pixels.shape)
            diff=np.abs(actual.astype(np.float32)-pixels.astype(np.float32))
            rgbd=diff[:,:,:3]; ad=diff[:,:,3]
            err={'rgb_rmse_u8':float(np.sqrt(np.mean(rgbd**2))),
                 'rgb_p99_u8':float(np.percentile(rgbd,99)),
                 'ao_rmse_u8':float(np.sqrt(np.mean(ad**2))),
                 'ao_p99_u8':float(np.percentile(ad,99)), 'max_u8':float(diff.max())}
            ok=all(err[k]<=POLICY[k] for k in POLICY); error_ok &= ok
            levels.append({'level':index,'width':w,'height':h,'file':target.name,
                'bytes':target.stat().st_size,'sha256':digest(target.read_bytes()),
                'error':err,'textureScreenPass':ok})
            if index==0:
                Image.fromarray(pixels).save(dest/'source_preview.png')
                Image.fromarray(actual).save(dest/'decoded_preview.png')
            if w==1 and h==1: break
            pixels=downsample(pixels,color_srgb)
    m={'schema':SCHEMA,'contentKey':key,'source':source,'levels':levels,
       'width':levels[0]['width'],'height':levels[0]['height'],
       'sourceBytes':sum(l['width']*l['height']*4 for l in levels),
       'preparedBytes':sum(l['bytes'] for l in levels),
       'prepareSeconds':time.monotonic()-started,'textureScreenPass':bool(error_ok),
       'frameQuality':'NOT_YET_PROVEN','calibratedCost':'UNKNOWN',
       'automaticProductionAdmission':False,
       'dependencies':['MATERIAL_REV','RESOURCE_REV'],
       'cameraInvalidatesIntrinsic':False,'geometryChanged':False,
       'normalOpacitySpecularChanged':False,'cacheHit':False,
       'decodeEvidence':('ARM_ASTC_REFERENCE_DECODER_NOT_DEVICE_PROOF' if codec_kind=='ARM_ASTCENC'
                         else 'UASTC_REFERENCE_NOT_INDEPENDENT_ASTC_DECODER'),
       'fallback':'SOURCE','instanceOwnedCopies':0}
    # Atomic publication only after every level and bounded metadata are complete.
    pending=dest/'metadata.pending'; pending.write_text(json.dumps(m,indent=2)+'\n')
    pending.replace(manifest)
    return m

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--rgb',required=True)
    p.add_argument('--ao',help='Separate linear R AO; absent only for certified opaque unused alpha')
    p.add_argument('--output',required=True);p.add_argument('--codec',required=True)
    p.add_argument('--linear',action='store_true')
    p.add_argument('--codec-kind',choices=['BASIS_UASTC','ARM_ASTCENC'],default='BASIS_UASTC')
    a=p.parse_args(); m=prepare(a.rgb,a.ao,a.output,a.codec,not a.linear,a.codec_kind)
    print(json.dumps(m,indent=2))
