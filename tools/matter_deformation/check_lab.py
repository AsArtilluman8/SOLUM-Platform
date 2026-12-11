#!/usr/bin/env python3
"""Compile connected scene owners once; actual Filament/Jolt recipe/restore across all scenarios."""
from pathlib import Path
import json,os,zipfile,subprocess,hashlib,argparse
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_deformation_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def main():
    global BASE
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);p.add_argument('--native-dir',type=Path);p.add_argument('--apk',type=Path);p.add_argument('--apk-classes-only',action='store_true');a=p.parse_args()
    if a.output:BASE=a.output.resolve();BASE.mkdir(parents=True,exist_ok=False)
    report={'OWNER':'DEFORMATION_LAB_ROUNDTRIP','stage':'STARTED','visual_acceptance':'UNAVAILABLE'}
    try:
        native=a.native_dir.resolve()if a.native_dir else BASE
        required=['libsolum_jolt_physics.so']+(['libsolum_matter.so','libfilament-jni.so','libfilament-utils-jni.so','libgltfio-jni.so']if a.apk_classes_only else[])
        if a.apk_classes_only and not a.apk:raise RuntimeError('ACTUAL_APK_REQUIRED')
        if any(not(native/name).is_file()for name in required):raise RuntimeError('NATIVE_INPUTS_PREPARE_BEFORE_COMPILE')
        classes=BASE/'lab_classes';classes.mkdir(exist_ok=True);src=ROOT/'apps/engine/src/main/java/com/solum/engine'
        sources=list((src/'matter').glob('*.java'))+[src/'physics'/p for p in ('SolumPhysicsSceneBridge.java','SolumJoltPhysicsBackend.java',
            'SolumPhysicsFixtureCodec.java','SolumBuoyantBox.java','SolumFluidPlane.java','SolumPhysicsLabAuthoring.java',
            'SolumDeformablePanelSpec.java','SolumFractureSlabSpec.java','SolumFractureLabFixtureGroup.java','SolumFilamentDeformablePanel.java','SolumP3PhysicsLabFixtureGroup.java','SolumFilamentPhysicsTransformSink.java')]
        sources.append(ROOT/'tools/matter_foundation/PhysicsAuthoringDeviceCheck.java')
        core=ROOT/'_work/matter_foundation_20261106/filament_bundle/package/classes.jar'
        subprocess.run(['javac','-J-Xmx160m','-source','8','-target','8','-proc:none','-cp',str(SDK/'platforms/android-34/android.jar')+os.pathsep+str(core),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
        with zipfile.ZipFile(BASE/'lab.jar','w')as jar:
            for file in classes.rglob('*.class'):
                if not a.apk_classes_only or file.name.startswith('PhysicsAuthoringDeviceCheck'):
                    jar.write(file,str(file.relative_to(classes)))
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx160m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),
            '--output',str(BASE/'lab_overlay.zip'),str(BASE/'lab.jar')],check=True,timeout=90)
        with zipfile.ZipFile(BASE/'water_assets.zip','w') as z:
            for name in ('solum_physics_water_v1.filamat','solum_deformation_panel_v1.filamat'):
                z.write(ROOT/'apps/engine/src/main/assets/env/p63'/name,'assets/env/p63/'+name)
        apk=str(a.apk or '/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_WATER_20261107.apk');env=os.environ.copy()
        env['CLASSPATH']=str(BASE/'lab_overlay.zip')+os.pathsep+apk
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(native,ROOT/'apps/engine/src/main/jniLibs/arm64-v8a',ROOT/'_work/matter_foundation_20261106/candidate_device/libs','/system/lib64','/vendor/lib64')))
        report.update(production_classes='APK_ONLY'if a.apk_classes_only else'CURRENT_SOURCE_OVERLAY',apk=apk,
            native_library_sha256=hashlib.sha256((native/'libsolum_jolt_physics.so').read_bytes()).hexdigest())
        result=subprocess.run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.physics.PhysicsAuthoringDeviceCheck',apk,*([]if a.apk_classes_only else[str(BASE/'water_assets.zip')])],env=env,capture_output=True,text=True,timeout=90)
        (BASE/'lab.log').write_text(result.stdout+result.stderr);print((result.stdout+result.stderr)[-5500:])
        if result.returncode:raise RuntimeError('LAB_EXIT_'+str(result.returncode))
        report.update(stage='PASS',checks=sum(r.startswith('PASS ') for r in result.stdout.splitlines()),source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    except Exception as e:report.update(stage='FAILED',REASON_CODE=type(e).__name__,INPUT_STATE='all_lab_scenarios',EXPECTED='recipe_and_actual_bodies',ACTUAL=str(e),ACTION_TAKEN='KEEP_WATER_APK');raise
    finally:(BASE/'lab_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
