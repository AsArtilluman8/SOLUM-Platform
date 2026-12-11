"""Offline deterministic density-field atlas cook for the EXISTING VFX resource path.

Not a runtime fluid solver: integrates an evolving procedural 3D field into RGBA
cards. Camera-relative baked scatter is an approximation; no world-volume claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image


def noise(x, y, z, seed):
    ix, iy, iz = (np.floor(v).astype(np.int32) for v in (x, y, z))
    fx, fy, fz = (v - np.floor(v) for v in (x, y, z))
    fx, fy, fz = (v*v*(3-2*v) for v in (fx, fy, fz))
    def corner(dx, dy, dz):
        h = ((ix+dx).astype(np.uint32)*np.uint32(374761393)
             ^ (iy+dy).astype(np.uint32)*np.uint32(668265263)
             ^ (iz+dz).astype(np.uint32)*np.uint32(2246822519)
             ^ np.uint32(seed))
        h = (h ^ (h >> 13))*np.uint32(1274126177)
        return ((h ^ (h >> 16)) & np.uint32(0xffffff)).astype(np.float32)/16777215
    lo = (corner(0,0,0)*(1-fx)+corner(1,0,0)*fx)*(1-fy)
    lo += (corner(0,1,0)*(1-fx)+corner(1,1,0)*fx)*fy
    hi = (corner(0,0,1)*(1-fx)+corner(1,0,1)*fx)*(1-fy)
    hi += (corner(0,1,1)*(1-fx)+corner(1,1,1)*fx)*fy
    return lo*(1-fz)+hi*fz


def density(x, y, z, t, seed):
    # Continuous domain motion, never independently randomize successive frames.
    scale = .24 + .64*(1-np.exp(-t*4))
    qx, qy, qz = x/scale, (y-t*.22)/scale, z/scale
    warp = noise(qx*1.3, qy*1.3-t*.7, qz*1.3, seed)*2-1
    n = noise(qx*3+warp*.7, qy*3-t*.9, qz*3+warp*.7, seed+1)
    n += .45*noise(qx*7+warp, qy*7-t*1.3, qz*7+warp, seed+2)
    n += .18*noise(qx*16, qy*16-t*2, qz*16, seed+3)
    n /= 1.63
    radius = np.sqrt(qx*qx+(qy*.94)**2+qz*qz)
    edge = np.clip((.91+(n-.5)*.7-radius)*7,0,1)
    breakup = np.clip((n-.21)*3.8,0,1)
    fade = 1-np.clip((t-.6)/.4,0,1)
    return edge*breakup*(.7+1.6*fade)*fade


def frame(side, t, seed, steps=28):
    if not 16 <= side <= 256 or not 8 <= steps <= 64:
        raise ValueError('BILLOW_COOK_BUDGET')
    if not np.isfinite(t) or not 0 <= t <= 1 or not 0 <= seed <= 2**31-5:
        raise ValueError('BILLOW_COOK_INPUT_RANGE')
    axis = (np.arange(side,dtype=np.float32)+.5)/side*2.8-1.4
    x, y = np.meshgrid(axis, -axis)
    trans = np.ones((side,side),np.float32)
    light = np.zeros_like(trans)
    for k in range(steps):
        z = np.full_like(x,-1.4+(k+.5)*2.8/steps)
        d = density(x,y,z,t,seed)
        # Two deterministic upstream probes approximate local self-shadow.
        shadow = density(x-.15,y+.22,z-.16,t,seed)*.8
        shadow += density(x-.32,y+.45,z-.34,t,seed)*.6
        scatter = .12+.88*np.exp(-shadow*2.2)
        absorb = 1-np.exp(-d*(2.8/steps)*3.8)
        light += trans*absorb*scatter
        trans *= 1-absorb
    alpha = 1-trans
    rgb = np.divide(light,alpha,out=np.zeros_like(light),where=alpha>1e-6)
    # RGB stores neutral sRGB scatter; A remains linear straight coverage.
    rgb = np.where(rgb<=.0031308,12.92*rgb,1.055*np.power(rgb,1/2.4)-.055)
    out = np.empty((side,side,4),np.uint8)
    out[:,:,:3] = np.round(np.clip(rgb,0,1)*255).astype(np.uint8)[:,:,None]
    out[:,:,3] = np.round(np.clip(alpha,0,1)*255).astype(np.uint8)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--side',type=int,default=192)
    p.add_argument('--seed',type=int,default=1701)
    args=p.parse_args()
    if args.output.exists():raise FileExistsError('BILLOW_OUTPUT_EXISTS')
    if not 16 <= args.side <= 256:raise ValueError('BILLOW_SIDE_BUDGET')
    args.output.mkdir(parents=True)
    atlas=Image.new('RGBA',(args.side*4,args.side*4))
    for i in range(16):
        atlas.paste(Image.fromarray(frame(args.side,i/15,args.seed)),
                    ((i%4)*args.side,(i//4)*args.side))
    target=args.output/'billow.png';atlas.save(target)
    receipt=dict(schema='solum.vfx.procedural-billow-cook/v1',seed=args.seed,
        columns=4,rows=4,frames=16,side=args.side,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        texture_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        semantics='SRGB_NEUTRAL_SCATTER_STRAIGHT_ALPHA',
        limits='Offline procedural density projection, approximate baked scatter, NOT fluid simulation/world volume',
        runtime='NOT_RUN',quality='NOT_ACCEPTED')
    (args.output/'cook.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))


if __name__=='__main__':main()
