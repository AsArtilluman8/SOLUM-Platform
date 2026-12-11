#!/usr/bin/env python3
"""User-authorized narrow cleanup; fixed targets, protected inputs, no phone-wide scan."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,zipfile

ROOT=Path(__file__).resolve().parents[2]
MERGED=ROOT/'apps/engine/build/intermediates/assets/debug/mergeDebugAssets'
COMPRESSED=ROOT/'apps/engine/build/intermediates/compressed_assets/debug/compressDebugAssets'
PHYSICS=ROOT/'_work/matter_deformation_20261107'
OBSOLETE=(
    'capture_60_smoke','capture_60_metal_smoke','capture_60_metal_lit',
    'capture_720_full','capture_720_metal','capture_720_metal_final',
    'capture_720_metal_matte','capture_720_metal_transform',
    'capture_480_elastic_short','capture_480_brittle_short','capture_240_fracture_radial',
)
APK=Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_WATER_20261107.apk')
def digest(stream):
    h=hashlib.sha256()
    while True:
        block=stream.read(1024*1024)
        if not block:return h.digest()
        h.update(block)
def files(root):
    if not root.exists():return []
    result=[]
    for p in root.rglob('*'):
        if p.is_symlink():raise RuntimeError('SYMLINK_IN_CLEANUP_TARGET_'+str(p))
        if p.is_file():result.append(p)
    return result
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    # A busy builder/capture must not lose its outputs while writing.
    busy={'java','javac','ffmpeg','app_process','app_process64','clang','clang++','ld.lld','ninja','qmake','solum-ui-probe'}
    active=set(subprocess.check_output(['ps','-eo','comm='],text=True).split())&busy
    if active:raise RuntimeError('ACTIVE_WRITER_'+','.join(sorted(active)))
    public=APK.parent
    for name in ('SOLUM_MATTER_RUNTIME_FRACTURE_20261107.mp4','SOLUM_MATTER_METAL_20261107.mp4','SOLUM_MATTER_THREE_IMPACTS_20261107.mp4'):
        if not (public/name).is_file():raise RuntimeError('LATEST_VIDEO_NOT_PRESERVED_'+name)
    for folder in ('capture_240_fracture_radial_wide','capture_240_fracture_granular_wide','capture_240_fracture_fibrous_wide','capture_720_metal_raking'):
        if not (PHYSICS/folder/'reel.mp4').is_file():raise RuntimeError('CURRENT_PROOF_MISSING_'+folder)
    verified_source=verified_apk=0
    source_roots=(ROOT/'apps/engine/src/main/assets',ROOT/'generated_local/uds_visual_preview/assets',
        ROOT/'apps/generated_local/uds_visual_preview/assets',ROOT/'apps/engine/build/generated/solumBuildIdentity/assets')
    merged_files=files(MERGED)
    with zipfile.ZipFile(APK) as archive:
        names=set(archive.namelist())
        for p in merged_files:
            relative=p.relative_to(MERGED)
            with p.open('rb') as stream:sha=digest(stream)
            matched=False
            for source_root in source_roots:
                source=source_root/relative
                if source.is_file() and source.stat().st_size==p.stat().st_size:
                    with source.open('rb') as stream:matched=digest(stream)==sha
                    if matched:verified_source+=1;break
            if not matched:
                member='assets/'+relative.as_posix()
                if member in names:
                    with archive.open(member) as stream:matched=digest(stream)==sha
                    if matched:verified_apk+=1
            if not matched:raise RuntimeError('UNIQUE_BUILD_ASSET_KEEP_'+str(relative))
    targets=[]
    for path in (MERGED,COMPRESSED):
        content=files(path)
        if content:targets.append((path,True,content,'REPRODUCIBLE_GRADLE_ASSET_OUTPUT'))
    # Only obsolete unlabelled recordings; retain all trace/log/receipt/recipe/control PNGs.
    for folder in OBSOLETE:
        path=PHYSICS/folder/'reel.mp4'
        if path.is_file() and not path.is_symlink():targets.append((path,False,[path],'OBSOLETE_PHYSICS_INTERMEDIATE_VIDEO'))
    path=ROOT/'_work/matter_buoyancy_20261107/capture_600_bounded/reel.mp4'
    if path.is_file() and (ROOT/'_work/matter_buoyancy_20261107/capture_600_apk/reel.mp4').is_file():
        targets.append((path,False,[path],'SUPERSEDED_BY_MATCHED_APK_WATER_CAPTURE'))
    qt=ROOT/'_work/ui_qt_probe/build'
    for p in sorted(qt.glob('*.o')):
        if p.is_file() and not p.is_symlink():targets.append((p,False,[p],'REBUILDABLE_QT_OBJECT_BINARY_PRESERVED'))
    total=sum(p.stat().st_size for _,_,content,_ in targets for p in content)
    before=shutil.disk_usage(ROOT).free
    result={'OWNER':'USER_REQUESTED_GENERATED_CLEANUP','mode':'APPLY' if args.apply else 'DRY_RUN',
        'bytes_selected':total,'verified_merged_assets':{'source':verified_source,'preserved_apk':verified_apk},
        'targets':[{'path':str(p.relative_to(ROOT)),'bytes':sum(f.stat().st_size for f in content),'reason':reason} for p,_,content,reason in targets],
        'preserved':'Sources/current proof/final videos/receipts/PNGs/APKs/UE donors/current VFX chains/UI user files/auth'}
    if args.apply:
        for path,directory,_,_ in targets:
            # Fixed resolved leaf targets only. Never a workspace/source/donor root.
            resolved=path.resolve(strict=True)
            if resolved!=path or not resolved.is_relative_to(ROOT) or resolved in (ROOT,ROOT/'_work'):
                raise RuntimeError('TARGET_BOUNDARY_REJECTED_'+str(path))
            if directory:shutil.rmtree(resolved)
            else:resolved.unlink()
        result['free_before_bytes']=before;result['free_after_bytes']=shutil.disk_usage(ROOT).free
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
