#!/usr/bin/env python3
"""Compile one public-API bridge and relink an ISOLATED accepted JNI candidate.
No CMake/full Filament rebuild; existing JNI/archives/objects remain read-only.
"""
import argparse,hashlib,json,shlex,shutil,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'_work/vfx_compute_native_v1/renderer_candidate'
OUT=BASE/'source_view_profile'
FORK=ROOT/'_work/filament_v1714_patchcheck'
SOURCE=ROOT/'tools/device_reality_lab/probes/SolumSourceViewColorGrading.cpp'
HEADER=SOURCE.with_name('SolumSourceFilmToneMapper.h')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--scene-companions',type=Path,
        help='Existing extracted APK utils/gltfio JNI directory; isolated ABI-export relink only')
    args=parser.parse_args()
    global OUT
    if args.scene_companions is not None:OUT=BASE/'source_view_meadow_profile'
    manifest=json.loads((BASE/'manifest.json').read_text())
    baseline=BASE/'libfilament-jni.so';original=sha(baseline)
    if original!=manifest['candidate_jni_sha256']:raise RuntimeError('ACCEPTED_NATIVE_IDENTITY_MISMATCH')
    if shutil.disk_usage(ROOT).free<100*1024*1024:raise RuntimeError('SOURCE_VIEW_STORAGE_BLOCKER')
    OUT.mkdir(parents=True,exist_ok=True)
    flags=list(manifest['flags'])
    flags+=['-I'+str(FORK/'android'),'-I'+str(SOURCE.parent)]
    obj=OUT/'source_view_color_grading.o'
    compiler='/data/data/com.termux/files/usr/bin/clang++'
    subprocess.run([compiler,*flags,'-c',str(SOURCE),'-o',str(obj)],check=True,timeout=180)
    command=list(manifest['link_command'])
    companion_receipts=[]
    required_exports=set()
    if args.scene_companions is not None:
        # Imported companions also use the accepted static Zstd decoder. C++
        # runtime imports remain supplied by APK libc++_shared, not this map.
        for name in ('libfilament-utils-jni.so','libgltfio-jni.so'):
            companion=args.scene_companions/name
            if not companion.is_file():raise RuntimeError('SCENE_COMPANION_MISSING:'+name)
            table=subprocess.check_output(['readelf','--dyn-syms','--wide',str(companion)],text=True)
            for row in table.splitlines():
                columns=row.split()
                if len(columns)<8 or columns[6]!='UND':continue
                symbol=columns[7].split('@')[0]
                # Version map previously hid these accepted C++ APIs. Do not
                # invent symbols, replace a companion or export all internals.
                if symbol.startswith(('_ZN5utils','_ZNK5utils','_ZNR5utils','ZSTD_')) or 'MorphTargetBuffer' in symbol:
                    required_exports.add(symbol)
            companion_receipts.append(dict(file=name,sha256=sha(companion)))
        original_map=FORK/'android/filament-android/libfilament-jni.map'
        exports_map=OUT/'scene-companion-exports.map'
        text=original_map.read_text()
        if text.count('  local:')!=1:raise RuntimeError('SOURCE_EXPORT_MAP_FORMAT_UNKNOWN')
        text=text.replace('  local:', ''.join('    '+s+';\n' for s in sorted(required_exports))+'\n  local:')
        exports_map.write_text(text)
        command=[('-Wl,--version-script='+str(exports_map)) if a.startswith('-Wl,--version-script=') else a for a in command]
        # An export rule alone does not pull an otherwise unused archive member
        # (Path is only used by the companion). Preserve the real implementation.
        command[1:1]=['-Wl,--undefined='+s for s in sorted(required_exports)]
    output=OUT/'libfilament-jni.so'
    command[command.index('-o')+1]=str(output)
    command.insert(command.index('-shared'),str(obj))
    command=[('-Wl,--dependency-file='+str(OUT/'jni-link.d')) if a.startswith('-Wl,--dependency-file=')
        else ('--dependency-file='+str(OUT/'jni-link.d')) if a.startswith('--dependency-file=') else a for a in command]
    subprocess.run(command,cwd=FORK/'out/cmake-filament-jni-arm64-v5',check=True,timeout=180)
    if sha(baseline)!=original:raise RuntimeError('ACCEPTED_NATIVE_CHANGED')
    symbols=subprocess.check_output(['readelf','--dyn-syms','--wide',str(output)],text=True)
    exported=set()
    for row in symbols.splitlines():
        columns=row.split()
        if len(columns)>=8 and columns[6]!='UND':exported.add(columns[7].split('@')[0])
    absent=required_exports-exported
    if absent:raise RuntimeError('SCENE_COMPANION_EXPORTS_UNAVAILABLE:'+','.join(sorted(absent)))
    symbol='Java_com_google_android_filament_SolumSourceViewColorGrading_nCreate'
    if symbol not in symbols:raise RuntimeError('SOURCE_VIEW_JNI_SYMBOL_MISSING')
    receipt=dict(schema='solum.source-view-color-grading-bridge/v1',status='LINK_PASS_NOT_DEVICE_PROOF',
        source_sha256=sha(SOURCE),header_sha256=sha(HEADER),baseline_sha256=original,
        candidate=str(output),candidate_sha256=sha(output),public_api='ColorGrading.Builder.toneMapper',
        extra_gpu_passes=0,author_exposure='UNAVAILABLE',scope='UE51_CONSTRUCTOR_PROFILE_DIAGNOSTIC')
    if companion_receipts:
        receipt.update(scene_companions=companion_receipts,scene_export_count=len(required_exports),
            scene_exports=sorted(required_exports),scene_abi_status='SYMBOL_CLOSURE_NOT_RUNTIME_PROOF')
    (OUT/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))
if __name__=='__main__':main()
