#!/usr/bin/env python3
"""One bounded real-runtime SOURCE/UNIFIED launch, no native or APK build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[2]
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def select_frame_context(build_id):
    canonical=Path('/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_twin_frame_context.json')
    candidates=[canonical] if canonical.is_file() else []
    cache=ROOT/'_work/research_cache'
    candidates += sorted(cache.glob('*/termux_frame_context_readback.json'),
        key=lambda path:path.stat().st_mtime,reverse=True)
    for candidate in candidates:
        try:
            value=json.loads(candidate.read_text())
            if (value.get('schema')=='solum.device_twin.frame_context/v2'
                    and value.get('codeId')==build_id):
                return candidate.resolve(),('CANONICAL_LATEST' if candidate==canonical
                    else 'MATCHED_RETAINED_EVIDENCE')
        except (OSError,ValueError):
            continue
    raise SystemExit('MATCHED_DEVICE_TWIN_FRAME_CONTEXT_MISSING')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['SOURCE','UNIFIED','RESTORE','CANARY','CANARY_CONTROL',
        'POOL_BRACKET','SURFACE_COST_CEILING','IDEAL_CEILING'])
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--receipt-loop',action='store_true')
    p.add_argument('--ceiling-pairs',action='store_true')
    p.add_argument('--ceiling-frame-pairs',action='store_true')
    p.add_argument('--field-pool-max-units',type=int,default=64)
    p.add_argument('--ceiling-frame-variant',choices=['UNLIT_BASE','COMPACT_CURRENT'],default='UNLIT_BASE')
    p.add_argument('--native-sha256',default='66e60ce8ea58e1f8d313573237808bfcf6336c29f07509a9b159dee93b3c4d2e')
    args=p.parse_args()
    if not 1<=args.field_pool_max_units<=512:
        raise SystemExit('BOUNDED_POOL_RANGE_REQUIRED_1_512')
    if args.ceiling_pairs and args.ceiling_frame_pairs:
        raise SystemExit('MUTUALLY_EXCLUSIVE_CEILING_SCHEDULES')
    output=args.output.resolve()
    if output.exists(): raise SystemExit('REFUSE_OVERWRITE_RUN')
    output.mkdir(parents=True)
    apk=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
    native=ROOT/'_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.so'
    if digest(native)!=args.native_sha256:
        raise SystemExit('UNEXPECTED_NATIVE_STOP')
    manifest=json.loads((ROOT/'tools/device_reality_lab/device_twin_consumer_necessity_manifest.json').read_text())
    manifest.update(candidateId='UNIFIED_CONDUCTOR_LIVE_BC_V1',
        declaredVariable='LIVE_CONDUCTOR_MAIN_SHADOW_SOURCE_COST_UNKNOWN_NO_NEW_REPRESENTATION',
        experimentClass='com.solum.engine.runtime.SolumDeviceTwinUnifiedConductorExperiment',
        experimentConfig={'mode':args.mode,'receiptLoop':args.receipt_loop,'ceilingPairs':args.ceiling_pairs,
            'ceilingFramePairs':args.ceiling_frame_pairs},scenario={'id':'STATIC','deltaSeconds':0.0})
    manifest['experimentConfig']['fieldPoolMaximumUnits']=args.field_pool_max_units
    manifest['experimentConfig']['ceilingFrameVariant']=args.ceiling_frame_variant
    manifest['javaClassGlobs']=[x for x in manifest['javaClassGlobs'] if 'ConsumerNecessityExperiment' not in x]
    manifest['javaClassGlobs'] += [
        'com/solum/engine/runtime/SolumDeviceTwinUnifiedConductorExperiment*.class',
        'com/solum/engine/runtime/renderexperiments/SolumSensusConductor*.class',
        'com/solum/engine/render/vegetation/SolumPremiumGrassRenderer*.class',
        'com/solum/engine/render/vegetation/SolumAffineInstanceTransformCodec*.class',
        'com/solum/engine/render/field/SolumUnifiedTypedWorkV1*.class',
        'com/solum/engine/render/field/SolumCanonicalWorkUnitV1*.class',
        'com/solum/engine/render/field/SolumUnifiedFieldRuntimeV1*.class',
        'com/solum/engine/render/SolumFilamentFrameViewer*.class']
    manifest['baseApkSha256']=digest(apk)
    with zipfile.ZipFile(apk) as z:
        manifest['baseBuildId']=json.loads(z.read('assets/solum_build_identity.json'))['buildId']
    frame_context,context_source=select_frame_context(manifest['baseBuildId'])
    manifest['frameContextPath']=str(frame_context)
    manifest['frameContextSelection']=context_source
    manifest['nativeLibraries'][0]['sha256']=digest(native)
    path=output/'bound_manifest.json'; path.write_text(json.dumps(manifest,indent=2)+'\n')
    env=os.environ.copy()
    for key in ['SOLUM_MAIN_TRACE_CAPTURE','SOLUM_MAIN_TRACE_DIR','SOLUM_LATE_LIGHTING',
                'SOLUM_PROGRAM_PROBE_DIR','SOLUM_PROGRAM_PROBE_RECEIPT']:
        env.pop(key,None)
    canary_mode=args.mode in ('CANARY','CANARY_CONTROL','POOL_BRACKET','SURFACE_COST_CEILING')
    env.update(SOLUM_DEVICE_TWIN_USE_COMPILED_OVERLAY='1',
        SOLUM_DEVICE_TWIN_WARMUP_FRAMES='208' if args.mode=='IDEAL_CEILING'
            else '76' if args.receipt_loop
            else '232' if args.ceiling_frame_pairs else '212' if args.ceiling_pairs else '240' if args.mode=='SURFACE_COST_CEILING'
            else '160' if args.mode=='POOL_BRACKET' else '24' if canary_mode else '80',
        SOLUM_DEVICE_TWIN_MEASURED_FRAMES='40' if canary_mode or args.mode=='IDEAL_CEILING' else '60')
    command=['bash',str(ROOT/'tools/device_reality_lab/run_device_twin_v2_full_scene.sh'),str(apk),
        str(frame_context),
        str(output),str(path),'CANDIDATE','UNIFIED_LIVE_'+args.mode]
    with (output/'launch.log').open('w') as log:
        done=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    print('LIVE_PROOF_EXIT='+str(done.returncode),flush=True)
    print('OUTPUT='+str(output),flush=True)
    raise SystemExit(done.returncode)
if __name__=='__main__': main()
