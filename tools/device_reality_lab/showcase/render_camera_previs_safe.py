#!/usr/bin/env python3
"""Low-resource camera-only preview. No browser/GPU/PNG/frame directories.

288x512 at24Hz, one single-threaded ffmpeg, <=24 new frames/wall second.
Tiny NumPy canvas projects only grid + five boxes; not a SOLUM renderer.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np

W,H,FPS=288,512,24
SHOTS=[(0,.633),(.633,2),(2,2.933),(2.933,3.733),(3.733,5.433),
       (5.433,6.1),(6.1,7.133),(7.133,8),(8,10.333),(10.333,11.233),
       (11.233,13.3),(13.3,13.8)]
P=np.array([[0,3.8,8],[0,3.4,6.8],[0,1.6,3.2],[0,1.35,2.1]],dtype=float)


def frame(t):
    index=next((i for i,(_,end) in enumerate(SHOTS) if t<end),len(SHOTS)-1)
    start,end=SHOTS[index];u=max(0,min(1,(t-start)/(end-start)))
    # Previous smoothstep spread the approach across the entire shot. A fast
    # initial push reaches 90% by 38% of its length, with a short gentle tail.
    u=(1-math.exp(-6*u))/(1-math.exp(-6));v=1-u
    pos=v**3*P[0]+3*v*v*u*P[1]+3*v*u*u*P[2]+u**3*P[3]
    target=np.array([0,.85+.1*u,0])
    if index in (2,4):pos=np.array([0,2.5,7.8]);target=np.array([0,.85,0])
    forward=target-pos;forward/=np.linalg.norm(forward)
    right=np.cross(forward,[0,1,0]);right/=np.linalg.norm(right);up=np.cross(right,forward)
    focal=H/(2*math.tan(math.radians(55)/2))
    image=np.empty((H,W,3),dtype=np.uint8);image[:]=[12,18,24]

    def project(point):
        d=np.asarray(point)-pos;z=float(d@forward)
        if z<=.12:return None
        return np.array([W/2+float(d@right)*focal/z,H/2-float(d@up)*focal/z,z])

    def line(a,b,color):
        if a is None or b is None:return
        n=min(2000,max(2,int(max(abs(a[0]-b[0]),abs(a[1]-b[1])))+1))
        x=np.linspace(a[0],b[0],n).astype(int);y=np.linspace(a[1],b[1],n).astype(int)
        good=(x>=0)&(x<W)&(y>=0)&(y<H);image[y[good],x[good]]=color

    for x in range(-10,11):line(project([x,0,-10]),project([x,0,12]),[40,52,63])
    for z in range(-10,13):line(project([-10,0,z]),project([10,0,z]),[40,52,63])
    faces=[]
    for x,y,z,w,h,d,color in [(0,0,0,1.6,1.8,1.2,[186,102,44]),
        (-3,0,-3,.7,3,.7,[66,104,119]),(3,0,-4,.7,3,.7,[66,104,119]),
        (-3,0,4,.4,1.6,.4,[57,84,97]),(3,0,4,.4,1.6,.4,[57,84,97])]:
        pts=[project([xx,yy,zz]) for yy in [y,y+h] for zz in [z-d/2,z+d/2] for xx in [x-w/2,x+w/2]]
        for ids in [[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]]:
            poly=[pts[i] for i in ids]
            if all(p is not None for p in poly):faces.append((sum(p[2] for p in poly)/4,poly,color))
    for _,poly,color in sorted(faces,key=lambda f:f[0],reverse=True):
        low=max(0,int(min(p[1] for p in poly)));high=min(H-1,int(max(p[1] for p in poly)))
        for y in range(low,high+1):
            scan=y+.5;xs=[]
            for a,b in zip(poly,poly[1:]+poly[:1]):
                if min(a[1],b[1])<=scan<max(a[1],b[1]):xs.append(a[0]+(scan-a[1])*(b[0]-a[0])/(b[1]-a[1]))
            xs.sort()
            for a,b in zip(xs[::2],xs[1::2]):image[y,max(0,int(math.ceil(a))):min(W,int(math.ceil(b)))]=color
        for a,b in zip(poly,poly[1:]+poly[:1]):line(a,b,[180,204,213])
    return image


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    parser.add_argument('--seconds',type=float,default=13.8)
    args=parser.parse_args()
    if not 0<args.seconds<=13.8:parser.error('DURATION_LIMIT')
    try:os.nice(10)
    except OSError:pass
    directory=Path(args.directory);reference=directory/'reference_camera.mp4'
    if not reference.is_file():raise ValueError('EXISTING_REFERENCE_REQUIRED_NO_DOWNLOAD')
    camera=directory/'CAMERA_MUSIC_SAFE.mp4';comparison=directory/'CAMERA_VS_REFERENCE_SAFE.mp4'
    frames=round(args.seconds*FPS);duration=frames/FPS
    filters="[0:v]split=2[camera][c];[1:v]fps=24,scale=288:512:flags=bilinear,setsar=1[r];[c][r]hstack=inputs=2[out]"
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-filter_complex_threads','1',
        '-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0',
        '-threads','1','-i',str(reference),'-filter_complex',filters,
        '-map','[camera]','-map','1:a:0','-c:v','libx264','-threads','1','-preset','ultrafast',
        '-crf','22','-pix_fmt','yuv420p','-c:a','copy','-frames:v',str(frames),'-t',str(duration),
        '-movflags','+faststart',str(camera),
        '-map','[out]','-map','1:a:0','-c:v','libx264','-threads','1','-preset','ultrafast',
        '-crf','22','-pix_fmt','yuv420p','-c:a','copy','-frames:v',str(frames),'-t',str(duration),
        '-movflags','+faststart',str(comparison)]
    child=subprocess.Popen(cmd,stdin=subprocess.PIPE);started=time.monotonic()
    try:
        for index in range(frames):
            child.stdin.write(frame(index/FPS).tobytes())
            # Low-priority paced offline rendering, not a CPU-saturating batch.
            time.sleep(max(.025,(index+1)/FPS-(time.monotonic()-started)))
        child.stdin.close()
        if child.wait(timeout=20)!=0:raise ValueError('SAFE_PREVIS_ENCODER_FAILED')
    finally:
        if child.poll() is None:child.terminate();child.wait(timeout=10)
    result=dict(schema='solum.camera-safe-preview/v1',raster=[W,H],fps=FPS,frames=frames,
        duration=duration,files=[str(camera),str(comparison)],camera='NO_LATERAL_OR_ORBIT; DESCENDING_BEZIER;STOP_OUTSIDE_OBJECT;WIDE_RESET_CUT;TWO_HOLDS',
        authority='CAMERA_ONLY_PROXY_NOT_SOLUM_VFX',memory_policy='288x512 RGB one-frame;single ffmpeg/threads1;noGPU/browser/framefiles',
        video_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [camera,comparison]})
    (directory/'camera_safe_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
