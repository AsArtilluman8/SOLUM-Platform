#!/usr/bin/env python3
from pathlib import Path
import hashlib,json,subprocess,os
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/matter_buoyancy_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    report={'OWNER':'MATTER_BUOYANCY_DEVICE','stage':'STARTED','visual_acceptance':'UNAVAILABLE','performance':'NOT_MEASURED'}
    try:
        build=json.loads((OUT/'build_receipt.json').read_text())
        if build['stage']!='PASS':raise RuntimeError('NATIVE_NOT_READY')
        for path,digest in build['source_sha256'].items():
            if sha(ROOT/path)!=digest:raise RuntimeError('SOURCE_CHANGED_SINCE_BUILD:'+path)
        for name,digest in build['libraries'].items():
            if sha(OUT/name)!=digest:raise RuntimeError('NATIVE_ARTIFACT_CHANGED:'+name)
        temp=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature']
        if temp>=45:raise RuntimeError('THERMAL_GUARD')
        report['temperature_before_c']=temp
        classes=OUT/'classes';classes.mkdir(exist_ok=True);src=ROOT/'apps/engine/src/main/java/com/solum/engine'
        sources=list((src/'matter').glob('*.java'))+[src/'physics'/p for p in (
            'SolumPhysicsSceneBridge.java','SolumJoltPhysicsBackend.java','SolumPhysicsFixtureCodec.java','SolumBuoyantBox.java','SolumFluidPlane.java','SolumPhysicsLabAuthoring.java')]
        sources.append(Path(__file__).with_name('BuoyancyDeviceCheck.java'))
        subprocess.run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',str(SDK/'platforms/android-34/android.jar'),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
        subprocess.run(['jar','cf',str(OUT/'check.jar'),'-C',str(classes),'.'],check=True,timeout=30)
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),'--output',str(OUT/'overlay.zip'),str(OUT/'check.jar')],check=True,timeout=90)
        env=os.environ.copy();env['CLASSPATH']=str(OUT/'overlay.zip');env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(OUT,ROOT/'apps/engine/src/main/jniLibs/arm64-v8a','/system/lib64','/vendor/lib64')))
        result=subprocess.run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.physics.BuoyancyDeviceCheck',str(OUT)],env=env,capture_output=True,text=True,timeout=60)
        (OUT/'device.log').write_text(result.stdout+result.stderr)
        print((result.stdout+result.stderr)[-4500:])
        if result.returncode:raise RuntimeError('ANDROID_CHECK_EXIT_'+str(result.returncode))
        report.update(stage='PASS',checks=sum(r.startswith('PASS ') for r in result.stdout.splitlines()),libraries=build['libraries'])
    except Exception as error:report.update(stage='FAILED',REASON_CODE=type(error).__name__,INPUT_STATE='native_buoyancy_cases',EXPECTED='physical_contracts',ACTUAL=str(error),ACTION_TAKEN='KEEP_PREVIOUS_APK');raise
    finally:(OUT/'device_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
