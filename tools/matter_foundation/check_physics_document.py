#!/usr/bin/env python3
"""Small real Android Filament/Jolt restore check; no APK install or full scene/video."""
from pathlib import Path
import os, subprocess, json, hashlib
root=Path(__file__).resolve().parents[2];sdk=Path('/data/data/com.termux/files/home/android-sdk')
out=root/'_work/matter_foundation_20261106/physical_document';out.mkdir(parents=True,exist_ok=True)
classes=out/'classes';classes.mkdir(exist_ok=True);libs=out/'libs';libs.mkdir(exist_ok=True)
src=root/'apps/engine/src/main/java/com/solum/engine'
sources=sorted((src/'matter').glob('*.java'))+[src/'physics'/name for name in (
    'SolumPhysicsSceneBridge.java','SolumPhysicsFixtureCodec.java','SolumPhysicsLabAuthoring.java',
    'SolumJoltPhysicsBackend.java','SolumFilamentPhysicsTransformSink.java','SolumP3PhysicsLabFixtureGroup.java')]
sources.append(Path(__file__).with_name('PhysicsAuthoringDeviceCheck.java'))
receipt={'owner':'MATTER_PHYSICS_DOCUMENT_DEVICE','stage':'STARTED','apk_ui':'NOT_RUN','pixels':'NOT_CAPTURED',
    'source_sha256':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}}
try:
    matter=root/'apps/engine/src/main/jniLibs/arm64-v8a/libsolum_matter.so'
    cpp=root/'_work/matter_foundation_20261106/cpp'
    build=json.loads((cpp/'receipt.json').read_text())
    if build.get('stage')!='PASS' or hashlib.sha256(matter.read_bytes()).hexdigest()!=build['library_sha256']:
        raise RuntimeError('MATTER_NATIVE_PACKAGE_MISMATCH')
    for path,digest in build['source_sha256'].items():
        if hashlib.sha256((root/path).read_bytes()).hexdigest()!=digest:raise RuntimeError('MATTER_NATIVE_SOURCE_STALE')
    receipt['matter_library_sha256']=build['library_sha256']
    receipt['jolt_library_sha256']=hashlib.sha256((root/'_work/jolt_p2_artifacts/libsolum_jolt_physics.so').read_bytes()).hexdigest()
    temperature=json.loads(subprocess.run(['termux-battery-status'],check=True,capture_output=True,text=True,timeout=10).stdout).get('temperature')
    receipt['battery_temperature_before_c']=temperature
    if temperature is None or temperature>=45:raise RuntimeError('THERMAL_GUARD_NOT_SATISFIED')
    apk=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
    for name in ('libfilament-jni.so','libfilament-utils-jni.so','libgltfio-jni.so'):
        subprocess.run(['unzip','-o','-q','-j',str(apk),'lib/arm64-v8a/'+name,'-d',str(libs)],check=True,timeout=20)
    android=sdk/'platforms/android-34/android.jar';filament=root/'_work/device_twin_java_prereq/filament/classes.jar'
    subprocess.run(['javac','-J-Xmx192m','-source','8','-target','8','-cp',str(android)+os.pathsep+str(filament),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
    subprocess.run(['jar','cf',str(out/'classes.jar'),'-C',str(classes),'.'],check=True,timeout=20)
    subprocess.run([str(sdk/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(android),'--output',str(out/'overlay.zip'),str(out/'classes.jar')],check=True,timeout=90)
    env=os.environ.copy();env['CLASSPATH']=str(out/'overlay.zip')+os.pathsep+str(apk)
    env['LD_LIBRARY_PATH']=os.pathsep.join((str(libs),str(root/'apps/engine/src/main/jniLibs/arm64-v8a'),str(root/'_work/jolt_p2_artifacts'),'/system/lib64','/vendor/lib64'))
    result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.physics.PhysicsAuthoringDeviceCheck',str(apk)],env=env,capture_output=True,text=True,timeout=60)
    (out/'device.log').write_text(result.stdout+result.stderr);print((result.stdout+result.stderr)[-3500:])
    if result.returncode:raise RuntimeError('DEVICE_CHECK_FAILED_'+str(result.returncode))
    receipt.update(stage='PASS',checks=sum(line.startswith('PASS ') for line in result.stdout.splitlines()),apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest())
except Exception as error:receipt.update(stage='FAILED',reason=str(error));raise
finally:(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
