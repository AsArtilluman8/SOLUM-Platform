#!/usr/bin/env python3
"""Finite three-way input isolation; same existing runner/native/scene/camera."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/water_system_20261119'
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--prefix',default='grid');parser.add_argument('--ocean',action='store_true');parser.add_argument('--reuse-compiled',type=Path,default=OUT/'capture_ssr09');parser.add_argument('--cloud-resolve',type=Path);parser.add_argument('--frames',type=int,default=30)
    args=parser.parse_args()
    if not args.prefix.isalnum() or not 1<=args.frames<=120:raise ValueError('BOUNDED_GRID_ARGUMENTS')
    rows=[]
    try:
        for label,end,defines in [('NO_DETAIL','nodetail',['WATER_DIAG_NO_DETAIL=1']),('FLAT_SURFACE','flat',['WATER_DIAG_FLAT_SURFACE=1']),('FLAT_NO_DETAIL','flatnodetail',['WATER_DIAG_FLAT_SURFACE=1','WATER_DIAG_NO_DETAIL=1'])]:
            suffix=args.prefix+end
            cmd=[str(ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'),'-p','mobile','-a','vulkan','-o',str(OUT/'water.filamat')]
            for d in defines:cmd+=['-D',d]
            cmd+=[str(ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat')]
            subprocess.run(cmd,check=True,timeout=60)
            run=[sys.executable,str(ROOT/'tools/matter_buoyancy/run_surface.py'),'--frames',str(args.frames),'--suffix',suffix,'--temperature-limit-c','46','--material-variant',label,'--reuse-compiled',str(args.reuse_compiled)]
            if args.ocean:run+=['--ocean']
            if args.cloud_resolve:run+=['--cloud-resolve',str(args.cloud_resolve)]
            subprocess.run(run,check=True,timeout=180)
            rows.append(dict(variant=label,defines=defines,receipt=str(OUT/('capture_'+suffix)/'receipt.json')))
            (OUT/(args.prefix+'_GRID_DIAGNOSIS.json')).write_text(json.dumps(dict(status='CAPTURED_NOT_REVIEWED',runs=rows),indent=2)+'\n')
    finally:
        # Even a guarded/failed diagnostic must not leave its defines as default.
        subprocess.run([str(ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'),'-p','mobile','-a','vulkan','-o',str(OUT/'water.filamat'),str(ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat')],check=True,timeout=60)
if __name__=='__main__':main()
