#!/usr/bin/env python3
"""Compile ONLY the matched existing UDS density/light/resolve material trio."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
from run_surface import ROOT,OUT,temp,mem
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--suffix',required=True);args=parser.parse_args()
    if not args.suffix.isalnum():raise ValueError('BOUNDED_BUNDLE_SUFFIX')
    folder=OUT/('cloud_'+args.suffix);folder.mkdir(exist_ok=False)
    matc=ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    base=ROOT/'apps/engine/src/main/materials'
    trace=base/'p63_10_cloud_volume_trace.mat';resolve=base/'p63_10_cloud_temporal_resolve.mat'
    report=dict(owner='EXISTING_UDS_MATERIAL_BUNDLE',status='STARTED',runtime_proof=False,
        source_sha256={str(p):sha(p) for p in (trace,resolve)},compiler_sha256=sha(matc),commands=[],artifacts={})
    def save():(folder/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    try:
        for source,name,define in ((trace,'cloud_density_trace_mobile.filamat','SOLUM_CLOUD_DENSITY_ONLY'),
            (trace,'cloud_composite_mobile.filamat','SOLUM_CLOUD_LIGHTING_ONLY'),(resolve,'cloud_temporal_resolve_mobile.filamat',None)):
            if shutil.disk_usage(OUT).free<1024**3 or mem()<768*1024**2 or temp()>=46:raise RuntimeError('BUNDLE_RESOURCE_OR_THERMAL_PREFLIGHT')
            cmd=[str(matc),'-p','mobile','-a','vulkan','-o',str(folder/name)]
            if define:cmd+=['-D'+define+'=1']
            cmd.append(str(source));report['commands'].append(cmd);save()
            result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
            (folder/(name+'.log')).write_bytes(result.stdout)
            if result.returncode:raise RuntimeError('MATERIAL_COMPILE_FAILED:'+name)
            report['artifacts'][name]=sha(folder/name);save()
        if any(sha(Path(p))!=pin for p,pin in report['source_sha256'].items()):raise RuntimeError('BUNDLE_SOURCE_DRIFT')
        report['status']='MATCHED_3_OF_3_COMPILED_NOT_RUNTIME_PROVEN';save();print(folder)
    except Exception as error:
        report.update(status='INCOMPLETE',OWNER='UDS_MATERIAL_BUNDLE',REASON_CODE=str(error),INPUT_STATE=report['commands'][-1] if report['commands'] else 'preflight',EXPECTED='matched3source/binaryidentities',ACTUAL='not_complete',ACTION_TAKEN='KEEP_OLD_BUNDLES_DO_NOT_DEPLOY_PARTIAL');save();raise
if __name__=='__main__':main()
