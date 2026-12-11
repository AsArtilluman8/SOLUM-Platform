#!/usr/bin/env python3
"""Cold seeded band-limited scalar wave field -> tileable normal DATA texture.
Mathematical resource,not painted water imagery or a live fluid/particle simulator.
"""
import argparse,hashlib,json,math,random
from pathlib import Path
from PIL import Image
OUT=Path(__file__).resolve().parents[2]/'_work/water_system_20261119'
def foam_cells():
    size=256;count=16;rng=random.Random(57318)
    centres=[[(rng.random(),rng.random(),rng.uniform(.24,.49)) for x in range(count)] for y in range(count)]
    pixels=[]
    for y in range(size):
        for x in range(size):
            px=x*count/size;py=y*count/size;ix=int(px);iy=int(py);nearest=10
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    a,b,r=centres[(iy+dy)%count][(ix+dx)%count]
                    nearest=min(nearest,math.hypot(px-(ix+dx+a),py-(iy+dy+b))/r)
            u=max(0,min(1,(nearest-.64)/.28));v=round(255*u*u*(3-2*u))
            pixels.append((v,v,v,255))
    image=Image.new('RGBA',(size,size));image.putdata(pixels);path=OUT/'foam_cells.png';image.save(path)
    (OUT/'foam_provenance.json').write_text(json.dumps(dict(source='SOLUM_OWN_SEEDED_CELLULAR_BUBBLE_MASK',seed=57318,
        width=size,height=size,color_space='LINEAR_DATA',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        role='APPEARANCE_ONLY_NOT_FOAM_GENERATION_OR_SIMULATION'),indent=2)+'\n')
    print('FOAM_MASK_PREPARED',path.stat().st_size)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--foam-only',action='store_true');args=parser.parse_args()
    if args.foam_only:foam_cells();return
    rng=random.Random(57317);waves=[]
    for _ in range(36):
        kx=rng.randint(-18,18);ky=rng.randint(-18,18)
        k=math.hypot(kx,ky)
        if k<3:continue
        # Smooth broadband capillary field with one preferred wind direction,
        # not two axis-aligned or crossed sine normals.
        weight=(.4+.6*abs(kx/k))*.018/(1+k/12)
        waves.append((kx,ky,weight,rng.uniform(0,math.tau)))
    size=256;pixels=[]
    for y in range(size):
        for x in range(size):
            dx=dy=0
            for kx,ky,a,phase in waves:
                w=math.cos(math.tau*(kx*x/size+ky*y/size)+phase)*a/math.hypot(kx,ky)
                dx+=kx*w;dy+=ky*w
            length=math.sqrt(1+dx*dx+dy*dy)
            pixels.append(tuple(round((v*.5+.5)*255) for v in (-dx/length,-dy/length,1/length))+(255,))
    image=Image.new('RGBA',(size,size));image.putdata(pixels);path=OUT/'capillary_normal.png';image.save(path)
    (OUT/'capillary_provenance.json').write_text(json.dumps(dict(source='OWN_MATHEMATICAL_BAND_LIMITED_NORMAL_DATA',seed=57317,width=size,height=size,
        waves=waves,color_space='LINEAR_DATA',tile_metres=1.7,normal_convention='TANGENT_XY_Z_UP',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),runtime_simulation=False),indent=2)+'\n')
    print('CAPILLARY_NORMAL_PREPARED',len(waves),path.stat().st_size)
    foam_cells()
if __name__=='__main__':main()
