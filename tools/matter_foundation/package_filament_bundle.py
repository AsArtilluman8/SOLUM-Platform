#!/usr/bin/env python3
"""Build an immutable local Maven candidate from verified matching native closure and Java wrappers."""
from pathlib import Path
import hashlib, json, os, subprocess, urllib.request, zipfile

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/matter_foundation_20261106/filament_bundle'
FORK=ROOT/'_work/filament_v1714_patchcheck'
OLD='1.71.4-ci-perf-r30f-tessera-working-copy-v1'
MAVEN=ROOT/'third_party/filament-solum/maven/com/solum/filament'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(command,**kw):return subprocess.run(list(map(str,command)),check=True,timeout=kw.pop('timeout',90),**kw)
def exports(p):
    output=subprocess.check_output(['readelf','--dyn-syms','--wide',str(p)],text=True)
    return {row.split()[7].split('@')[0] for row in output.splitlines()
            if len(row.split())>=8 and row.split()[6]!='UND'}
def signatures(jar,cls):
    text=subprocess.check_output(['javap','-public','-classpath',str(jar),cls],text=True)
    return {row.strip() for row in text.splitlines() if row.strip().endswith(';')}

def main():
    report={'owner':'FILAMENT_MATCHED_MAVEN_PACKAGE','stage':'STARTED','production_probe_objects':False,
            'source_profile_changed':False,'scope':'EXISTING_FORK_CAPABILITIES_PACKAGING'}
    OUT.mkdir(parents=True,exist_ok=True)
    try:
        link=json.loads((OUT/'receipt.json').read_text())
        native=OUT/'native/libfilament-jni.so'
        if link.get('stage')!='NATIVE_LINK_PASS' or sha(native)!=link.get('native_sha256'):
            raise RuntimeError('NATIVE_NOT_LINK_VERIFIED')
        java_root=FORK/'android/filament-android/src/main/java/com/google/android/filament'
        bundle_identity=sha(native)+sha(java_root/'View.java')+sha(java_root/'MaterialInstance.java')
        version='1.71.4-ci-source-runtime-'+hashlib.sha256(bundle_identity.encode()).hexdigest()[:12]
        report['version']=version;report['native_sha256']=sha(native)
        stage=OUT/'package';stage.mkdir(exist_ok=True)
        basejar=stage/'base_classes.jar';oldnative=stage/'base_libfilament-jni.so'
        oldaar=MAVEN/'filament-android'/OLD/('filament-android-'+OLD+'.aar')
        with zipfile.ZipFile(oldaar) as archive:
            basejar.write_bytes(archive.read('classes.jar'))
            oldnative.write_bytes(archive.read('jni/arm64-v8a/libfilament-jni.so'))
        native_exports=exports(native);old_exports=exports(oldnative)
        missing=sorted(s for s in old_exports-native_exports if s.startswith('Java_'))
        if missing:raise RuntimeError('PRIOR_JNI_API_REMOVED:'+','.join(missing[:12]))
        if 'Java_com_google_android_filament_MaterialInstance_nEnableSolumSourceDistortionRole' not in native_exports:
            raise RuntimeError('DISTORTION_JNI_NOT_EXPORTED')
        if any('DiagnosticPanic' in s or 'SolumVfxComputeProbe' in s for s in native_exports):
            raise RuntimeError('DIAGNOSTIC_PROBE_IN_PRODUCTION_PACKAGE')
        report['prior_jni_api_retained']=True
        # Companions must match those used to establish the explicit C++ symbol closure.
        closure=json.loads((ROOT/'_work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/manifest.json').read_text())
        expected={row['file']:row['sha256'] for row in closure['scene_companions']}
        for artifact,library in (('filament-utils-android','libfilament-utils-jni.so'),('gltfio-android','libgltfio-jni.so')):
            aar=MAVEN/artifact/OLD/(artifact+'-'+OLD+'.aar')
            with zipfile.ZipFile(aar) as archive:data=archive.read('jni/arm64-v8a/'+library)
            if hashlib.sha256(data).hexdigest()!=expected[library]:
                raise RuntimeError('SCENE_COMPANION_IDENTITY_MISMATCH:'+artifact)
        annotations=stage/'annotation-jvm-1.9.1.jar'
        if not annotations.exists():
            url='https://dl.google.com/dl/android/maven2/androidx/annotation/annotation-jvm/1.9.1/annotation-jvm-1.9.1.jar'
            with urllib.request.urlopen(url,timeout=30) as response:data=response.read(512*1024+1)
            if len(data)>512*1024:raise RuntimeError('ANNOTATION_DOWNLOAD_BUDGET')
            annotations.write_bytes(data)
        report['compile_only_annotation_sha256']=sha(annotations)
        classes=stage/'classes';classes.mkdir(exist_ok=True)
        android=Path('/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar')
        source=FORK/'android/filament-android/src/main/java/com/google/android/filament'
        sources=[source/'View.java',source/'MaterialInstance.java']
        report['java_source_sha256']={str(p.relative_to(ROOT)):sha(p) for p in sources}
        run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',os.pathsep.join(map(str,(android,basejar,annotations))),
             '-d',classes,*sources])
        targetjar=stage/'classes.jar'
        def replaced(name):
            return any(name=='com/google/android/filament/'+cls+'.class' or
                name.startswith('com/google/android/filament/'+cls+'$') for cls in ('View','MaterialInstance'))
        with zipfile.ZipFile(basejar) as old,zipfile.ZipFile(targetjar,'w',zipfile.ZIP_DEFLATED) as new:
            for info in old.infolist():
                if not replaced(info.filename):new.writestr(info,old.read(info.filename))
            for file in sorted(classes.rglob('*.class')):
                name=file.relative_to(classes).as_posix()
                if not replaced(name):raise RuntimeError('UNEXPECTED_JAVA_CLASS:'+name)
                new.writestr(zipfile.ZipInfo(name,(1980,1,1,0,0,0)),file.read_bytes())
        for cls in ('View','MaterialInstance'):
            name='com.google.android.filament.'+cls
            removed=signatures(basejar,name)-signatures(targetjar,name)
            if removed:raise RuntimeError('PRIOR_JAVA_API_REMOVED:'+str(removed))
        report['prior_java_public_api_retained']=True
        records=[]
        for artifact in ('filament-android','filament-utils-android','gltfio-android'):
            olddir=MAVEN/artifact/OLD
            generated=stage/(artifact+'-'+version+'.aar')
            with zipfile.ZipFile(olddir/(artifact+'-'+OLD+'.aar')) as old,zipfile.ZipFile(generated,'w',zipfile.ZIP_DEFLATED) as new:
                for info in old.infolist():
                    data=old.read(info.filename)
                    if artifact=='filament-android':
                        if info.filename=='classes.jar':data=targetjar.read_bytes()
                        elif info.filename=='jni/arm64-v8a/libfilament-jni.so':data=native.read_bytes()
                    new.writestr(info,data)
            directory=MAVEN/artifact/version;directory.mkdir(parents=True,exist_ok=True)
            destination=directory/generated.name
            if destination.exists() and sha(destination)!=sha(generated):raise RuntimeError('IMMUTABLE_MAVEN_COLLISION')
            destination.write_bytes(generated.read_bytes())
            pom=(olddir/(artifact+'-'+OLD+'.pom')).read_text().replace(OLD,version)
            targetpom=directory/(artifact+'-'+version+'.pom')
            if targetpom.exists() and targetpom.read_text()!=pom:raise RuntimeError('IMMUTABLE_POM_COLLISION')
            targetpom.write_text(pom)
            records.append({'artifact':artifact,'path':str(destination.relative_to(ROOT)),'sha256':sha(destination)})
        report.update(stage='CANDIDATE_PACKAGED_NOT_DEVICE_ACCEPTED',artifacts=records,
            classes_jar=str(targetjar),native=str(native),old_packages_unchanged=True)
        print(json.dumps({'stage':report['stage'],'version':version,'artifacts':len(records)}))
    except Exception as error:report.update(stage='FAILED',reason=str(error));raise
    finally:(OUT/'package_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
