#!/usr/bin/env python3
"""Low-storage packaging of actual Gradle DEX/linked resources,not hand-made bytecode.

Streams canonical asset/AAR bytes directly instead of retaining Gradle's full
merged+compressed asset copies. Uses Android zipalign/apksigner,one serial job.
No installed application or source file is replaced. Retains an input manifest.
"""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,subprocess,zipfile,io,time

ROOT=Path(__file__).resolve().parents[2]
SDK=Path('/data/data/com.termux/files/home/android-sdk')
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def run(args):
    p=subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=120)
    if p.returncode:raise RuntimeError('ANDROID_TOOL_FAILED:'+Path(str(args[0])).name+':'+(p.stderr or p.stdout)[-500:])
    return p.stdout
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--qt-editor',action='store_true')
    p.add_argument('--reserve-mib',type=int,default=1024,help='Explicit approved disk reserve; Qt minimum900MiB, default1GiB')
    p.add_argument('--temperature-limit-c',type=float,default=45,help='Explicit owner-approved build override; default45C, hard cap47C')
    a=p.parse_args()
    if not 40<=a.temperature_limit_c<=47:p.error('temperature limit must be between40 and47C')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    report=dict(OWNER='SOLUM_STREAMED_APK',stage='STARTED',installed=False,
        mode='REAL_GRADLE_DEX_AND_LINKED_RESOURCES_STREAMED_ASSETS_ANDROID_SIGNER',files={})
    report.update(alignment_owner='ANDROID_ZIPALIGN',packager_sha256=digest(Path(__file__)))
    report['temperature_limit_c']=a.temperature_limit_c
    build=ROOT/'apps/engine/build';inter=build/'intermediates';archives=[]
    def add_source(path):report['files'][str(path.relative_to(ROOT))]=digest(path)
    try:
        linked=list(inter.glob('linked_resources_binary_format/debug/processDebugResources/*.ap_'))
        if len(linked)!=1:raise RuntimeError('ONE_GRADLE_LINKED_RESOURCE_ARCHIVE_REQUIRED')
        dex=[]
        for owner in ['mergeProjectDexDebug','mergeLibDexDebug','mergeExtDexDebug']:
            dex+=sorted((inter/'dex/debug'/owner).rglob('*.dex'))
        if not dex or not list((inter/'dex/debug/mergeProjectDexDebug').rglob('*.dex')):
            raise RuntimeError('GRADLE_PROJECT_AND_DEPENDENCY_DEX_REQUIRED')
        resource_jars=list(inter.glob('merged_java_res/debug/mergeDebugJavaResource/*.jar'))
        if len(resource_jars)!=1:raise RuntimeError('ONE_GRADLE_MERGED_JAVA_RESOURCE_REQUIRED')
        package=json.loads((ROOT/'_work/matter_foundation_20261106/filament_bundle/package_receipt.json').read_text())
        aars=[]
        for row in package['artifacts']:
            path=ROOT/row['path']
            if digest(path)!=row['sha256']:raise RuntimeError('ACCEPTED_FILAMENT_AAR_CHANGED')
            add_source(path);aars.append(path)
        qt=None
        if a.qt_editor:
            payload=json.loads((ROOT/'_work/ui_engine_build/payload/receipt.json').read_text())
            if payload.get('status')!='PASS':raise RuntimeError('QT_GRADLE_PAYLOAD_NOT_PASS')
            qt=json.loads((ROOT/'_work/qt_editor_engine_package/receipt.json').read_text())
            if qt.get('status')!='PASS_STAGING_NOT_APK_RUNTIME':raise RuntimeError('QT_STAGE_NOT_PASS')
            for name,pin in qt['source_sha256'].items():
                if digest(ROOT/name)!=pin:raise RuntimeError('QT_SOURCE_STALE:'+name)
            for name,pin in qt['package_sha256'].items():
                if digest(ROOT/'_work/qt_editor_engine_package'/name)!=pin:raise RuntimeError('QT_PAYLOAD_STALE:'+name)
            staged=json.loads((ROOT/'_work/ui_engine_build/physics_stage/receipt.json').read_text())
            if staged.get('status')!='PASS':raise RuntimeError('CURRENT_PHYSICS_STAGE_NOT_PASS')
            for name in staged['packaged_targets']:
                if digest(ROOT/name)!=staged['native_sha256']:raise RuntimeError('CURRENT_PHYSICS_BINARY_CHANGED')
            for name,pin in staged['source_sha256'].items():
                if digest(ROOT/name)!=pin:raise RuntimeError('CURRENT_PHYSICS_SOURCE_CHANGED')
            report['qt_stage_sha256']=digest(ROOT/'_work/qt_editor_engine_package/receipt.json')
            report['gradle_payload_sha256']=digest(ROOT/'_work/ui_engine_build/payload/receipt.json')
        else:
            staged=json.loads((ROOT/'_work/physics_apk_20261112/native_stage_receipt.json').read_text())
            if staged['stage']!='PASS':raise RuntimeError('NATIVE_STAGE_NOT_VERIFIED')
            for row in staged['targets']:
                if digest(Path(row['path']))!=row['after']:raise RuntimeError('NATIVE_STAGE_CHANGED')
        raw=out/'unsigned.apk';aligned=out/'aligned.apk';last_health=0
        names={};entries={};asset_roots=[ROOT/'apps/engine/src/main/assets',ROOT/'generated_local/uds_visual_preview/assets',build/'generated/solumBuildIdentity/assets']
        if qt:asset_roots.append(ROOT/'_work/qt_editor_engine_package/stage/assets')
        if a.qt_editor and not 900<=a.reserve_mib<=4096:raise RuntimeError('QT_DISK_RESERVE_OUT_OF_RANGE')
        reserve=a.reserve_mib*1024**2 if qt else 192*1024**2
        report['disk_reserve_bytes']=reserve
        with zipfile.ZipFile(raw,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=False)as apk:
            def put(name,stream,size,stored=False):
                nonlocal last_health
                if name.startswith('/')or'..'in Path(name).parts:raise RuntimeError('ARCHIVE_PATH_REJECTED')
                h=hashlib.sha256()
                if name in names:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
                    if h.hexdigest()!=names[name]:raise RuntimeError('DUPLICATE_ENTRY_DIFFERS:'+name)
                    return
                info=zipfile.ZipInfo(name,date_time=(2026,11,12,0,0,0));info.compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
                with apk.open(info,'w')as target:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):
                        if shutil.disk_usage(out).free<reserve:raise RuntimeError('DISK_RESERVE')
                        if time.monotonic()-last_health>15:
                            state=json.loads(run(['termux-battery-status']))
                            report['temperature_latest_c']=state.get('temperature')
                            if state.get('temperature')is None or state['temperature']>=a.temperature_limit_c:raise RuntimeError('THERMAL_STOP')
                            available=next(int(x.split()[1])for x in Path('/proc/meminfo').read_text().splitlines()if x.startswith('MemAvailable:'))
                            if available<768*1024:raise RuntimeError('MEMORY_RESERVE_STOP')
                            report['last_temperature_c']=state['temperature'];last_health=time.monotonic()
                        h.update(chunk);target.write(chunk)
                names[name]=h.hexdigest();entries[name]=dict(sha256=h.hexdigest(),bytes=size,stored=stored)
            def file(path,name,stored=False):
                add_source(path)
                with path.open('rb')as stream:put(name,stream,path.stat().st_size,stored)
            for path in [linked[0],resource_jars[0]]:
                add_source(path)
                with zipfile.ZipFile(path)as source:
                    for entry in source.infolist():
                        if entry.is_dir():continue
                        if entry.filename.upper().endswith(('.SF','.RSA','.DSA','.EC'))or entry.filename.upper()=='META-INF/MANIFEST.MF':continue
                        with source.open(entry)as stream:put(entry.filename,stream,entry.file_size,entry.filename=='resources.arsc')
            if 'AndroidManifest.xml'not in names or'resources.arsc'not in names:raise RuntimeError('COMPILED_ANDROID_RESOURCES_MISSING')
            meta=b'appMetadataVersion=1.0\nandroidGradlePluginVersion=9.1.0\n'
            if "version '9.1.0'"not in(ROOT/'build.gradle').read_text():raise RuntimeError('AGP_IDENTITY_CHANGED')
            put('META-INF/com/android/build/gradle/app-metadata.properties',io.BytesIO(meta),len(meta))
            for i,path in enumerate(dex):file(path,'classes'+(str(i+1)if i else'')+'.dex')
            for root in asset_roots:
                if root.exists():
                    for path in sorted(root.rglob('*')):
                        if path.is_file():file(path,'assets/'+path.relative_to(root).as_posix(),path.suffix=='.slpk')
            native_roots=[ROOT/'apps/engine/src/main/jniLibs',ROOT/'_work/jolt_p2_artifacts/packaging']
            if qt:native_roots.append(ROOT/'_work/qt_editor_engine_package/native')
            for root in native_roots:
                for path in sorted(root.glob('*/*.so')):file(path,'lib/'+path.relative_to(root).as_posix(),True)
            for path in aars:
                with zipfile.ZipFile(path)as source:
                    for entry in source.infolist():
                        if entry.is_dir():continue
                        name=entry.filename
                        if name.startswith('jni/')and name.endswith('.so'):target='lib/'+name[4:]
                        elif name.startswith('assets/'):target=name
                        else:continue
                        with source.open(entry)as stream:put(target,stream,entry.file_size,target.startswith('lib/'))
        # Use Android's alignment metadata, not custom ZIP extras that signing may rewrite.
        if shutil.disk_usage(out).free<raw.stat().st_size+reserve:raise RuntimeError('ALIGNMENT_COPY_STORAGE_RESERVE')
        run(['zipalign','-P','16','4',raw,aligned]);run(['zipalign','-c','-P','16','4',aligned])
        raw.unlink() # own temporary archive only; retained inputs reproduce it.
        run([SDK/'build-tools/35.0.0/apksigner','-JXmx128M','sign','--ks','/data/data/com.termux/files/home/.android/debug.keystore',
            '--ks-key-alias','androiddebugkey','--ks-pass','pass:android','--key-pass','pass:android',aligned])
        signing=run([SDK/'build-tools/35.0.0/apksigner','-JXmx128M','verify','--print-certs',aligned])
        (out/'signature.log').write_text(signing)
        # Signature success and generic 4-byte alignment do not prove mmap-able native libs.
        run(['zipalign','-c','-v','-P','16','4',aligned])
        report['signed_native_page_alignment']='PASS_16K'
        with zipfile.ZipFile(aligned)as apk:
            if len(apk.namelist())!=len(set(apk.namelist()))or apk.testzip():raise RuntimeError('APK_ZIP_INVALID')
            for name,row in entries.items():
                h=hashlib.sha256()
                with apk.open(name)as stream:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
                if h.hexdigest()!=row['sha256']:raise RuntimeError('SIGNED_ENTRY_CHANGED:'+name)
        final=out/('SOLUM_ENGINE_UI.apk' if qt else 'SOLUM_PHYSICS_20261112.apk');aligned.rename(final)
        report.update(stage='SIGNED_ALIGNED_APK_NOT_RUNTIME_ACCEPTED',apk=str(final),sha256=digest(final),bytes=final.stat().st_size,entries=entries,dex_files=len(dex))
        print(json.dumps({k:report[k]for k in ['stage','apk','bytes','sha256','dex_files']}))
    except Exception as e:
        report.update(stage='FAILED',REASON_CODE=type(e).__name__,INPUT_STATE='Gradle compiled inputs',EXPECTED='signed exact archive',ACTUAL=str(e),ACTION_TAKEN='KEEP_INSTALLED_AND_OLD_APKS')
        raise
    finally:(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
