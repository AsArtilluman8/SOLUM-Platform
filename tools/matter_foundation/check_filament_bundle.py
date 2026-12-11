#!/usr/bin/env python3
"""SOURCE A0 / candidate B / SOURCE A1 correctness and rendered parity, no FPS claims."""
from pathlib import Path
import json, hashlib, os, subprocess, zipfile, sys

ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/matter_foundation_20261106/filament_bundle'
SDK=Path('/data/data/com.termux/files/home/android-sdk');APK=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
MAVEN=ROOT/'third_party/filament-solum/maven/com/solum/filament';OLD='1.71.4-ci-perf-r30f-tessera-working-copy-v1'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(c,**kw):return subprocess.run(list(map(str,c)),check=True,timeout=kw.pop('timeout',90),**kw)
def main():
    package=json.loads((OUT/'package_receipt.json').read_text())
    if package['stage']!='CANDIDATE_PACKAGED_NOT_DEVICE_ACCEPTED':raise RuntimeError('PACKAGE_NOT_READY')
    for row in package['artifacts']:
        if sha(ROOT/row['path'])!=row['sha256']:raise RuntimeError('PACKAGE_IDENTITY_CHANGED')
    work=OUT/'device';work.mkdir(exist_ok=True)
    report={'owner':'FILAMENT_BUNDLE_DEVICE','stage':'STARTED','performance':'NOT_MEASURED',
        'candidate_version':package['version'],'apk_sha256':sha(APK),'runs':[],'parity':{},'renderer_identities':{}}
    report['harness_source_sha256']={p.name:sha(p) for p in (
        Path(__file__).with_name('RendererBundleDeviceCheck.java'),Path(__file__).with_name('PhysicsAuthoringDeviceCheck.java'))}
    report['fixture']='GLTFIO_AND_P3_FIXED_CAMERA_DIRECTIONAL_100KLUX_AMBIENT_30K'
    try:
        classes=work/'classes';classes.mkdir(exist_ok=True);src=ROOT/'apps/engine/src/main/java/com/solum/engine'
        sources=sorted((src/'matter').glob('*.java'))+[src/'physics'/name for name in (
            'SolumPhysicsSceneBridge.java','SolumPhysicsFixtureCodec.java','SolumPhysicsLabAuthoring.java','SolumJoltPhysicsBackend.java',
            'SolumFilamentPhysicsTransformSink.java','SolumP3PhysicsLabFixtureGroup.java')]
        sources += [Path(__file__).with_name('RendererBundleDeviceCheck.java'),Path(__file__).with_name('PhysicsAuthoringDeviceCheck.java')]
        android=SDK/'platforms/android-34/android.jar';basejar=OUT/'package/base_classes.jar'
        gltfio=work/'gltfio_classes.jar'
        with zipfile.ZipFile(MAVEN/'gltfio-android'/OLD/('gltfio-android-'+OLD+'.aar')) as archive:gltfio.write_bytes(archive.read('classes.jar'))
        run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',os.pathsep.join(map(str,(android,basejar,gltfio))),'-d',classes,*sources])
        run(['jar','cf',work/'harness.jar','-C',classes,'.'])
        for mode,version,jar in (('source',OLD,basejar),('candidate',package['version'],OUT/'package/classes.jar')):
            folder=work/mode;folder.mkdir(exist_ok=True);libs=folder/'libs';libs.mkdir(exist_ok=True)
            for artifact in ('filament-android','filament-utils-android','gltfio-android'):
                with zipfile.ZipFile(MAVEN/artifact/version/(artifact+'-'+version+'.aar')) as archive:
                    for name in archive.namelist():
                        if name.startswith('jni/arm64-v8a/') and name.endswith('.so'):(libs/Path(name).name).write_bytes(archive.read(name))
            report['renderer_identities'][mode]={'classes_sha256':sha(jar),
                'native_sha256':{p.name:sha(p) for p in libs.glob('*.so')}}
            if mode=='candidate' and sha(libs/'libfilament-jni.so')!=package['native_sha256']:
                raise RuntimeError('CANDIDATE_NATIVE_EXTRACT_MISMATCH')
            run([SDK/'build-tools/35.0.0/d8','-JXmx192m','--release','--min-api','26','--lib',android,'--output',folder/'overlay.zip',work/'harness.jar',jar])
        for backend in ('VULKAN','OPENGL'):
            for label,mode in (('A0','source'),('B','candidate'),('A1','source')):
                temperature=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10)).get('temperature')
                if temperature is None or temperature>=45:raise RuntimeError('DEVICE_THERMAL_GUARD')
                folder=work/mode;capture=work/(backend+'_'+label);capture.mkdir(exist_ok=True)
                env=os.environ.copy();env['CLASSPATH']=str(folder/'overlay.zip')+os.pathsep+str(APK)
                env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(folder/'libs',ROOT/'apps/engine/src/main/jniLibs/arm64-v8a',ROOT/'_work/jolt_p2_artifacts','/system/lib64','/vendor/lib64')))
                result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.physics.RendererBundleDeviceCheck',str(APK),backend,str(capture)],env=env,capture_output=True,text=True,timeout=60)
                (capture/'run.log').write_text(result.stdout+result.stderr)
                report['runs'].append(dict(backend=backend,label=label,exit=result.returncode,temperature_c=temperature))
                if result.returncode:raise RuntimeError('RENDER_RUN_FAILED_'+backend+'_'+label)
                print('PASS frame '+backend+' '+label,flush=True)
            a0=(work/(backend+'_A0')/'pixels.rgba').read_bytes();b=(work/(backend+'_B')/'pixels.rgba').read_bytes();a1=(work/(backend+'_A1')/'pixels.rgba').read_bytes()
            if len(a0)!=128*128*4 or len(b)!=len(a0) or len(a1)!=len(a0):raise RuntimeError('PIXEL_DIMENSION_MISMATCH')
            if a0!=a1:raise RuntimeError('SOURCE_DRIFT_'+backend)
            colors={a0[i:i+3] for i in range(0,len(a0),4)}
            lit=sum(max(a0[i:i+3])>32 for i in range(0,len(a0),4))
            if len(colors)<16 or lit<512:raise RuntimeError('SOURCE_EMPTY_OR_UNREPRESENTATIVE_'+backend)
            rgb=[abs(x-y) for i,(x,y) in enumerate(zip(a0,b)) if i%4!=3]
            mean=sum(rgb)/len(rgb);maximum=max(rgb);large=sum(v>2 for v in rgb)
            report['parity'][backend]=dict(source_drift=False,source_lit_pixels=lit,source_unique_colors=len(colors),max_channel_delta=maximum,mean_channel_delta=mean,channels_over_2=large,
                quality='A_IDENTICAL' if a0==b else 'B_PERCEPTUALLY_EQUIVALENT_CANDIDATE')
            if mean>.1 or large>len(rgb)*.01:raise RuntimeError('VISUAL_REGRESSION_'+backend)
        # Existing real-body roundtrip under candidate, not only an empty engine/JNI load.
        env=os.environ.copy();folder=work/'candidate'
        env['CLASSPATH']=str(folder/'overlay.zip')+os.pathsep+str(APK)
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(folder/'libs',ROOT/'apps/engine/src/main/jniLibs/arm64-v8a',ROOT/'_work/jolt_p2_artifacts','/system/lib64','/vendor/lib64')))
        result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.physics.PhysicsAuthoringDeviceCheck',str(APK)],env=env,capture_output=True,text=True,timeout=60)
        (work/'physics_candidate.log').write_text(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('CANDIDATE_PHYSICS_ROUNDTRIP_FAILED')
        report.update(stage='BOUNDED_DEVICE_PASS_USER_VERDICT_PENDING',physics_checks=sum(row.startswith('PASS ') for row in result.stdout.splitlines()),whole_engine_acceptance=False)
        print(json.dumps(report['parity']))
    except Exception as error:report.update(stage='FAILED',reason=str(error));raise
    finally:(work/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
