#!/usr/bin/env python3
"""Verify actual APK mechanics/closure, never installation or UI/physics runtime acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/ui_engine_build/verification'
APK=ROOT/'_work/ui_engine_build/stream_package/SOLUM_ENGINE_UI.apk'

def digest(stream):
    h=hashlib.sha256()
    for block in iter(lambda:stream.read(65536),b''):h.update(block)
    return h.hexdigest()

def file_hash(path):
    with path.open('rb') as stream:return digest(stream)

def certificate_fingerprints(output):
    # Platform apksigner and SDK35 use different signer headings. Missing or
    # malformed fingerprints still fail; compare full verified certificate sets.
    return sorted(set(re.findall(r'(?im)^(?:Signer #\d+|V\d+(?:\.\d+)? Signer:?) certificate SHA-256 digest: ([0-9a-f]{64})\s*$',output)))

def main():
    global APK
    parser=argparse.ArgumentParser();parser.add_argument('--apk',type=Path)
    parser.add_argument('--package-receipt',type=Path,default=ROOT/'_work/ui_engine_build/stream_package/receipt.json')
    parser.add_argument('--previous-apk',type=Path,help='Existing saved APK whose verified signing certificate must match')
    args=parser.parse_args()
    if args.apk is not None:APK=args.apk.resolve()
    OUT.mkdir(parents=True,exist_ok=True);checks=[]
    receipt=dict(owner='QT_ENGINE_APK_VERIFIER',status='STARTED',installed=False,
        runtime='UNAVAILABLE',visual_acceptance='UNAVAILABLE',checks=checks)
    def record(name,ok,**detail):
        checks.append(dict(check=name,status='PASS' if ok else 'FAIL',**detail))
        (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        if not ok:raise RuntimeError(name)
    def tool(name,command):
        result=subprocess.run(command,capture_output=True,text=True,timeout=60)
        (OUT/(name+'.txt')).write_text((result.stdout+result.stderr)[-100000:])
        record(name,result.returncode==0,exit_code=result.returncode)
        return result.stdout
    try:
        build=json.loads((ROOT/'_work/ui_engine_build/payload/receipt.json').read_text())
        packed=json.loads(args.package_receipt.read_text())
        record('SCOPED_BUILD_PASS',build.get('status')=='PASS' and APK.is_file()
            and packed.get('stage')=='SIGNED_ALIGNED_APK_NOT_RUNTIME_ACCEPTED'
            and packed.get('sha256')==file_hash(APK))
        receipt.update(apk=str(APK),apk_sha256=file_hash(APK),bytes=APK.stat().st_size)
        tool('APK_SIGNATURE',['apksigner','verify','--verbose',str(APK)])
        previous=args.previous_apk or Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
        if args.previous_apk is not None:
            record('REQUESTED_PREVIOUS_APK_AVAILABLE',previous.is_file() and previous.resolve()!=APK.resolve())
        if previous.is_file() and previous.resolve()!=APK.resolve():
            current_cert=tool('APK_CERTIFICATE',['apksigner','verify','--print-certs',str(APK)])
            previous_cert=tool('PREVIOUS_APK_CERTIFICATE',['apksigner','verify','--print-certs',str(previous)])
            record('UPDATE_CERTIFICATE_MATCHES_SAVED_APK',bool(certificate_fingerprints(current_cert)) and certificate_fingerprints(current_cert)==certificate_fingerprints(previous_cert),
                note='Same signer as saved previous APK; installed-device identity and installation still require phone confirmation')
        tool('APK_ALIGNMENT',['zipalign','-c','-v','-P','16','4',str(APK)])
        badging=tool('APK_BADGING',['aapt2','dump','badging',str(APK)])
        record('EXISTING_ENGINE_IDENTITY',"package: name='com.solum.engine'" in badging
            and bool(re.search(r"^(?:minSdkVersion|sdkVersion):'26'$",badging,re.M)) and "targetSdkVersion:'34'" in badging
            and "com.solum.engine.FilamentGlbPreviewActivity" in badging)
        configs=list((ROOT/'apps/engine/build/generated').rglob('BuildConfig.java'))
        record('QT_OPT_IN_COMPILED',any('SOLUM_QT_EDITOR = true' in p.read_text() for p in configs))
        stage=json.loads((ROOT/'_work/qt_editor_engine_package/receipt.json').read_text())
        record('CURRENT_PACKAGE_INPUTS',stage.get('status')=='PASS_STAGING_NOT_APK_RUNTIME' and all(
            (ROOT/path).is_file() and file_hash(ROOT/path)==hash for path,hash in stage['source_sha256'].items()))
        with zipfile.ZipFile(APK) as archive:
            names=archive.namelist();record('UNIQUE_ZIP_ENTRIES',len(names)==len(set(names)))
            native={Path(name).name:name for name in names if name.startswith('lib/arm64-v8a/') and name.endswith('.so')}
            needed_native={Path(p).name for p in stage['package_sha256'] if p.startswith('native/')}
            record('QT_FILAMENT_PHYSICS_PRESENT',needed_native.issubset(native)
                and 'libsolum_jolt_physics.so' in native and 'libfilament-jni.so' in native,
                qt_libraries=len(needed_native),arm64_libraries=len(native))
            with archive.open(native['libc++_shared.so']) as stream:stl=digest(stream)
            record('SINGLE_EXISTING_STL',sum(name=='lib/arm64-v8a/libc++_shared.so' for name in names)==1
                and stl==stage['stl_sha256'])
            packaged_physics=ROOT/'apps/engine/build/intermediates/stripped_native_libs/debug/stripDebugDebugSymbols/out/lib/arm64-v8a/libsolum_jolt_physics.so'
            if not packaged_physics.is_file():
                packaged_physics=ROOT/'_work/jolt_p2_artifacts/packaging/arm64-v8a/libsolum_jolt_physics.so'
            with archive.open(native['libsolum_jolt_physics.so']) as stream:physics=digest(stream)
            record('PHYSICS_PACKAGED_BINARY_MATCH',packaged_physics.is_file() and physics==file_hash(packaged_physics))
            expected_classes={b'Lcom/solum/engine/uiprobe/SolumQtEditorOverlay;',
                b'Lcom/solum/engine/editor/SolumEditorSnapshotV1;'}
            found=set()
            for name in names:
                if re.fullmatch(r'classes\d*\.dex',name):
                    dex=archive.read(name);found.update(label for label in expected_classes if label in dex)
            record('EDITOR_ADAPTER_DEX_PRESENT',found==expected_classes)
            for name in ['assets/android_rcc_bundle.rcc','assets/solum_build_identity.json']:
                record('PAYLOAD_'+Path(name).stem,name in names and archive.getinfo(name).file_size>0)
            movie='assets/solum/ui/loading-loop.mp4'
            source_movie=ROOT/'apps/engine/src/main/assets/solum/ui/loading-loop.mp4'
            with archive.open(movie) as stream:movie_hash=digest(stream)
            record('ACCEPTED_LOADING_MOVIE_MATCH',source_movie.is_file() and movie_hash==file_hash(source_movie),
                bytes=archive.getinfo(movie).file_size,note='Actual accepted local movie in APK; playback/lifecycle need phone test')
            identity=json.loads(archive.read('assets/solum_build_identity.json'))
            source_identity=ROOT/'apps/engine/build/generated/solumBuildIdentity/assets/solum_build_identity.json'
            record('BUILD_IDENTITY_MATCH',json.loads(source_identity.read_text())==identity)
            current_diff=hashlib.sha256(subprocess.check_output(['git','diff','--binary','--no-ext-diff'],cwd=ROOT)).hexdigest()
            record('CURRENT_TRACKED_SOURCE_IDENTITY',current_diff==identity['trackedDiffSha256'])
            system=Path('/data/data/com.termux/files/home/android-sdk/ndk/25.1.8937393/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/28')
            system_names={p.name for p in system.glob('*.so')}
            accepted_aars=json.loads((ROOT/'_work/matter_foundation_20261106/filament_bundle/package_receipt.json').read_text())
            legacy_aar_hashes={}
            for row in accepted_aars['artifacts']:
                aar=ROOT/row['path']
                if file_hash(aar)!=row['sha256']:raise RuntimeError('ACCEPTED_FILAMENT_AAR_CHANGED')
                with zipfile.ZipFile(aar) as old:
                    for entry in old.namelist():
                        if entry.startswith('jni/arm64-v8a/') and entry.endswith('.so'):
                            with old.open(entry) as stream:legacy_aar_hashes[Path(entry).name]=digest(stream)
            unknown=[];wrong_arch=[];rpath=[];legacy_rpath=[]
            with tempfile.TemporaryDirectory(prefix='solum-apk-elf-') as temp:
                for name,path in native.items():
                    candidate=Path(temp)/'library.so'
                    with archive.open(path) as src,candidate.open('wb') as dest:shutil.copyfileobj(src,dest,65536)
                    elf=subprocess.run(['llvm-readelf','--file-header','--dynamic-table',str(candidate)],capture_output=True,text=True,timeout=10)
                    if elf.returncode or 'AArch64' not in elf.stdout:wrong_arch.append(name)
                    for dep in re.findall(r'\(NEEDED\).*?\[(.*?)\]',elf.stdout):
                        if dep not in native and dep not in system_names:unknown.append([name,dep])
                    if 'RPATH' in elf.stdout or 'RUNPATH' in elf.stdout:
                        # UI integration owns its new Qt libraries and the admitted physics bridge.
                        # Preserve/report accepted legacy engine/Matter artifacts, don't refactor them here.
                        if name in needed_native or name=='libsolum_jolt_physics.so':rpath.append(name)
                        else:
                            baseline=ROOT/'apps/engine/src/main/jniLibs/arm64-v8a'/name
                            with archive.open(path) as source:actual=digest(source)
                            expected=file_hash(baseline) if baseline.is_file() else legacy_aar_hashes.get(name)
                            if actual!=expected:rpath.append(name)
                            else:legacy_rpath.append(name)
            record('ARM64_ELF_CLOSURE',not unknown and not wrong_arch and not rpath,
                missing=unknown,wrong_arch=wrong_arch,new_integration_rpath=rpath,
                existing_legacy_rpath=legacy_rpath,
                note='Packaged dependency closure; existing legacy RUNPATH reported, not fixed or runtime-proven')
        receipt['status']='PASS_PACKAGE_NOT_RUNTIME'
    except Exception as error:
        receipt.update(status='FAIL',reason_code=str(error)[:300],action_taken='DO_NOT_PUBLISH_UNVERIFIED_APK')
        raise
    finally:(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ['status','apk_sha256','bytes']}))

if __name__=='__main__':main()
