#!/usr/bin/env python3
"""Collect independent deformation and retained water controls in one bounded serial batch."""
from pathlib import Path
import json,os,subprocess,hashlib,sys
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_deformation_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    calibration='--calibrate' in sys.argv
    report={'OWNER':'DEFORMATION_DEVICE_BATCH','stage':'STARTED','runs':{},'performance':'NOT_MEASURED','visual_acceptance':'UNAVAILABLE'}
    try:
        build=json.loads((BASE/'build_receipt.json').read_text())
        if build['stage']!='PASS' or sha(BASE/'libsolum_jolt_physics.so')!=build['library_sha256']:raise RuntimeError('NATIVE_NOT_VERIFIED')
        for path,digest in build['source_sha256'].items():
            if sha(ROOT/path)!=digest:raise RuntimeError('NATIVE_SOURCE_CHANGED')
        temp=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature']
        if temp>=45:raise RuntimeError('THERMAL_GUARD')
        report['temperature_before_c']=temp
        src=ROOT/'apps/engine/src/main/java/com/solum/engine';classes=BASE/'classes';classes.mkdir(exist_ok=True)
        sources=list((src/'matter').glob('*.java'))+[src/'physics'/p for p in ('SolumPhysicsSceneBridge.java','SolumJoltPhysicsBackend.java',
            'SolumPhysicsFixtureCodec.java','SolumBuoyantBox.java','SolumFluidPlane.java','SolumPhysicsLabAuthoring.java','SolumDeformablePanelSpec.java','SolumFractureSlabSpec.java')]
        sources += [ROOT/'tools/matter_deformation/DeformationDeviceCheck.java',ROOT/'tools/matter_buoyancy/BuoyancyDeviceCheck.java',ROOT/'tools/matter_deformation/FractureDeviceCheck.java']
        subprocess.run(['javac','-J-Xmx160m','-source','8','-target','8','-proc:none','-cp',str(SDK/'platforms/android-34/android.jar'),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
        subprocess.run(['jar','cf',str(BASE/'check.jar'),'-C',str(classes),'.'],check=True,timeout=30)
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx160m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),
            '--output',str(BASE/'overlay.zip'),str(BASE/'check.jar')],check=True,timeout=90)
        env=os.environ.copy();env['CLASSPATH']=str(BASE/'overlay.zip');env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(BASE,ROOT/'apps/engine/src/main/jniLibs/arm64-v8a','/system/lib64','/vendor/lib64')))
        runs=(('deformation_calibration','DeformationDeviceCheck'),) if calibration else ((('fracture','FractureDeviceCheck'),) if '--fracture-only' in sys.argv else (
            ('fracture','FractureDeviceCheck'),('deformation','DeformationDeviceCheck'),('water_regression','BuoyancyDeviceCheck')))
        for label,main in runs:
            out=BASE/label;out.mkdir(exist_ok=True)
            result=subprocess.run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.physics.'+main,str(out),*(['--calibrate'] if calibration else [])],env=env,capture_output=True,text=True,timeout=90)
            (out/'run.log').write_text(result.stdout+result.stderr);print((result.stdout+result.stderr)[-6500:],flush=True)
            report['runs'][label]={'exit':result.returncode,'checks':sum(r.startswith('PASS ') for r in result.stdout.splitlines())}
        if any(r['exit']!=0 for r in report['runs'].values()):raise RuntimeError('INDEPENDENT_CONTROL_FAILURE')
        report.update(stage='CALIBRATION_NOT_ACCEPTANCE' if calibration else 'PASS',library_sha256=build['library_sha256'],source_sha256={str(p.relative_to(ROOT)):sha(p) for p in sources})
    except Exception as e:report.update(stage='FAILED',REASON_CODE=type(e).__name__,INPUT_STATE='fixed_physics_cases',EXPECTED='all_independent_controls',ACTUAL=str(e),ACTION_TAKEN='KEEP_WATER_APK');raise
    finally:(BASE/('calibration_receipt.json' if calibration else 'device_receipt.json')).write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
