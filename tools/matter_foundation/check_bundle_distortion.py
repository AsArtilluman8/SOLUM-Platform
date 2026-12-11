#!/usr/bin/env python3
"""Run the existing distortion SOURCE/ON/OFF pixel control with production JNI, no probe hooks."""
from pathlib import Path
import hashlib, json, os, subprocess
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_foundation_20261106/filament_bundle'
OUT=BASE/'distortion_device';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def run(c,**kw):return subprocess.run(list(map(str,c)),check=True,timeout=kw.pop('timeout',90),**kw)
def main():
    package=json.loads((BASE/'package_receipt.json').read_text())
    if package.get('stage')!='CANDIDATE_PACKAGED_NOT_DEVICE_ACCEPTED':raise RuntimeError('PACKAGE_NOT_READY')
    OUT.mkdir(parents=True,exist_ok=True);materials=OUT/'materials';materials.mkdir(exist_ok=True)
    classes=OUT/'classes';classes.mkdir(exist_ok=True)
    receipt={'owner':'FILAMENT_PRODUCTION_DISTORTION_CONTROL','stage':'STARTED','version':package['version'],
        'native_sha256':package['native_sha256'],'performance':'NOT_MEASURED','whole_effect_parity':False}
    try:
        temp=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10)).get('temperature')
        if temp is None or temp>=45:raise RuntimeError('THERMAL_GUARD')
        receipt['battery_temperature_before_c']=temp
        env=os.environ.copy();env['PYTHONPATH']=str(ROOT/'tools/ue_asset_tool/src')
        run(['python',ROOT/'tools/device_reality_lab/build_vfx_distortion_control.py',materials],env=env)
        matc=ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
        for name in ('background','accumulation','resolve'):
            run([matc,'-p','mobile','-a','vulkan','-o',materials/(name+'.filamat'),materials/(name+'.mat')])
        android=SDK/'platforms/android-34/android.jar';core=Path(package['classes_jar'])
        proof=ROOT/'tools/device_reality_lab/probes/SolumVfxDistortionPhysicalProof.java'
        panic=proof.with_name('SolumVfxDiagnosticPanic.java')
        receipt['proof_source_sha256']=hashlib.sha256(proof.read_bytes()).hexdigest()
        run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',str(android)+os.pathsep+str(core),'-d',classes,proof,panic])
        run(['jar','cf',OUT/'proof.jar','-C',classes,'.'])
        run([SDK/'build-tools/35.0.0/d8','-JXmx192m','--release','--min-api','26','--lib',android,'--output',OUT/'overlay.zip',OUT/'proof.jar',core])
        apk=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
        env=os.environ.copy();env['CLASSPATH']=str(OUT/'overlay.zip')+os.pathsep+str(apk)
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(BASE/'device/candidate/libs',ROOT/'apps/engine/src/main/jniLibs/arm64-v8a','/system/lib64','/vendor/lib64')))
        result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.vfx.SolumVfxDistortionPhysicalProof',
            str(materials/'background.filamat'),str(materials/'accumulation.filamat'),str(materials/'resolve.filamat'),str(OUT),'--production'],env=env,capture_output=True,text=True,timeout=90)
        (OUT/'run.log').write_text(result.stdout+result.stderr)
        truth=json.loads((OUT/'truth.json').read_text())
        if result.returncode or truth.get('status')!='PIPELINE_CONTROL_PASS' or truth.get('diagnostic_panic_installed') is not False:
            raise RuntimeError('DISTORTION_CONTROL_FAILED_EXIT_'+str(result.returncode))
        receipt.update(stage='PASS',truth=truth);print(json.dumps(truth))
    except Exception as error:receipt.update(stage='FAILED',reason=str(error));raise
    finally:(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
