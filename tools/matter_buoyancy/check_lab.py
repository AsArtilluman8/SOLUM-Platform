#!/usr/bin/env python3
"""Use existing real-body roundtrip harness, adding water assets, never rewriting older evidence."""
from pathlib import Path
import json,subprocess,os,zipfile,hashlib
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/matter_buoyancy_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def main():
    receipt={'OWNER':'BUOYANCY_LAB_ROUNDTRIP','stage':'STARTED','visual_acceptance':'UNAVAILABLE'}
    try:
        classes=OUT/'lab_classes';classes.mkdir(exist_ok=True);src=ROOT/'apps/engine/src/main/java/com/solum/engine'
        sources=list((src/'matter').glob('*.java'))+[src/'physics'/p for p in (
            'SolumPhysicsSceneBridge.java','SolumJoltPhysicsBackend.java','SolumPhysicsFixtureCodec.java','SolumBuoyantBox.java','SolumFluidPlane.java',
            'SolumPhysicsLabAuthoring.java','SolumP3PhysicsLabFixtureGroup.java','SolumFilamentPhysicsTransformSink.java')]
        sources.append(ROOT/'tools/matter_foundation/PhysicsAuthoringDeviceCheck.java')
        core=ROOT/'_work/matter_foundation_20261106/filament_bundle/package/classes.jar'
        subprocess.run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',str(SDK/'platforms/android-34/android.jar')+os.pathsep+str(core),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
        subprocess.run(['jar','cf',str(OUT/'lab.jar'),'-C',str(classes),'.'],check=True,timeout=30)
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),'--output',str(OUT/'lab_overlay.zip'),str(OUT/'lab.jar')],check=True,timeout=90)
        with zipfile.ZipFile(OUT/'water_assets.zip','w') as z:
            p='env/p63/solum_physics_water_v1.filamat';z.write(ROOT/'apps/engine/src/main/assets'/p,'assets/'+p)
        env=os.environ.copy();apk='/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_CPP_20261106.apk'
        env['CLASSPATH']=str(OUT/'lab_overlay.zip')+os.pathsep+apk
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(OUT,ROOT/'_work/matter_foundation_20261106/candidate_device/libs','/system/lib64','/vendor/lib64')))
        result=subprocess.run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.physics.PhysicsAuthoringDeviceCheck',apk,str(OUT/'water_assets.zip')],env=env,capture_output=True,text=True,timeout=90)
        (OUT/'lab.log').write_text(result.stdout+result.stderr);print((result.stdout+result.stderr)[-4500:])
        if result.returncode:raise RuntimeError('LAB_EXIT_'+str(result.returncode))
        receipt.update(stage='PASS',checks=sum(r.startswith('PASS ') for r in result.stdout.splitlines()),
            source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    except Exception as error:receipt.update(stage='FAILED',REASON_CODE=type(error).__name__,INPUT_STATE='water_lab_restore',EXPECTED='real_body_roundtrip',ACTUAL=str(error),ACTION_TAKEN='KEEP_PREVIOUS_APK');raise
    finally:(OUT/'lab_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
