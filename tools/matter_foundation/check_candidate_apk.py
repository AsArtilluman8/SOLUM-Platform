#!/usr/bin/env python3
"""ART execution from the actual candidate APK; overlay contains test harnesses ONLY."""
from pathlib import Path
import hashlib, json, os, subprocess, zipfile, sys
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_foundation_20261106'
OUT=BASE/'candidate_device';SDK=Path('/data/data/com.termux/files/home/android-sdk')
arguments=[arg for arg in sys.argv[1:] if not arg.startswith('--')]
APK=Path(arguments[0]) if arguments else ROOT/'apps/engine/build/outputs/apk/debug/engine-debug.apk'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def finish_matched_assets(report):
    baseline=json.loads((BASE/'filament_bundle/device/receipt.json').read_text())
    assets=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk')
    if sha(assets)!=baseline['apk_sha256']:raise RuntimeError('REFERENCE_ASSET_APK_CHANGED')
    capture=OUT/'matched_assets';capture.mkdir(exist_ok=True)
    env=os.environ.copy();env['CLASSPATH']=str(OUT/'overlay.zip')+os.pathsep+str(APK)
    env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(OUT/'libs','/system/lib64','/vendor/lib64')))
    result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.physics.RendererBundleDeviceCheck',
        str(assets),'VULKAN',str(capture)],env=env,capture_output=True,text=True,timeout=90)
    (capture/'run.log').write_text(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('MATCHED_RESOURCE_APK_RUN_FAILED')
    if (capture/'pixels.rgba').read_bytes()!=(BASE/'filament_bundle/device/VULKAN_B/pixels.rgba').read_bytes():
        raise RuntimeError('MATCHED_RESOURCE_APK_RENDER_DIVERGED')
    name='assets/env/p63/p63_gameplay_lab_stage.glb'
    with zipfile.ZipFile(assets) as a,zipfile.ZipFile(APK) as b:
        report['scene_resource_sha256']={'reference':hashlib.sha256(a.read(name)).hexdigest(),'candidate':hashlib.sha256(b.read(name)).hexdigest()}
    report.pop('reason',None)
    report.update(stage='PASS_ACTIVITY_UI_NOT_TESTED',render_matches_accepted_bundle_with_same_assets=True,
        candidate_scene_visual_acceptance='UNAVAILABLE',reference_assets_apk_sha256=baseline['apk_sha256'])
    print('PASS actual APK / matched resources',flush=True)
def main():
    verified=json.loads((BASE/'apk_receipt.json').read_text())
    if verified.get('stage')!='VERIFIED_APK_NOT_USER_ACCEPTED' or sha(APK)!=verified['sha256']:
        raise RuntimeError('CANDIDATE_NOT_VERIFIED')
    OUT.mkdir(exist_ok=True);libs=OUT/'libs';libs.mkdir(exist_ok=True)
    if '--finish-matched-assets' in sys.argv:
        report=json.loads((OUT/'receipt.json').read_text())
        if report.get('apk_sha256')!=sha(APK) or report.get('checks')!={'render':0,'physics':21,'document':15}:
            raise RuntimeError('PREVIOUS_APK_CHECKS_NOT_REUSABLE')
        try:finish_matched_assets(report)
        except Exception as error:report.update(stage='FAILED',reason=str(error));raise
        finally:(OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        return
    report={'owner':'MATTER_ACTUAL_APK_DEVICE','stage':'STARTED','apk_sha256':sha(APK),
        'production_classes_from':'CANDIDATE_APK_ONLY','installed':False,'activity_ui':'UNAVAILABLE','checks':{}}
    try:
        temperature=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature']
        if temperature>=45:raise RuntimeError('THERMAL_GUARD')
        report['temperature_before_c']=temperature
        harness=OUT/'harness_only.jar';included=[]
        with zipfile.ZipFile(harness,'w',zipfile.ZIP_DEFLATED) as archive:
            for base,pattern in ((BASE/'filament_bundle/device/classes','com/solum/engine/physics/RendererBundleDeviceCheck*.class'),
                (BASE/'filament_bundle/device/classes','com/solum/engine/physics/PhysicsAuthoringDeviceCheck*.class'),
                (BASE/'document/classes','com/solum/engine/coliseum/DocumentDeviceCheck*.class')):
                matches=sorted(base.glob(pattern))
                if not matches:raise RuntimeError('COMPILED_HARNESS_MISSING:'+pattern)
                for path in matches:
                    name=str(path.relative_to(base));archive.write(path,name);included.append(name)
        report['harness_classes']=included
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),
            '--output',str(OUT/'overlay.zip'),str(harness)],check=True,timeout=90)
        with zipfile.ZipFile(APK) as archive:
            for name in archive.namelist():
                if name.startswith('lib/arm64-v8a/') and name.endswith('.so'):
                    (libs/Path(name).name).write_bytes(archive.read(name))
        env=os.environ.copy();env['CLASSPATH']=str(OUT/'overlay.zip')+os.pathsep+str(APK)
        env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(libs,'/system/lib64','/vendor/lib64')))
        for label,main,args in (
            ('render','com.solum.engine.physics.RendererBundleDeviceCheck',[str(APK),'VULKAN',str(OUT/'render')]),
            ('physics','com.solum.engine.physics.PhysicsAuthoringDeviceCheck',[str(APK)]),
            ('document','com.solum.engine.coliseum.DocumentDeviceCheck',[str(APK),str(OUT/'document')])):
            (OUT/label).mkdir(exist_ok=True)
            result=subprocess.run(['/system/bin/app_process','/system/bin',main,*args],env=env,capture_output=True,text=True,timeout=90)
            (OUT/(label+'.log')).write_text(result.stdout+result.stderr)
            if result.returncode:raise RuntimeError('ACTUAL_APK_'+label.upper()+'_FAILED_EXIT_'+str(result.returncode))
            report['checks'][label]=sum(row.startswith('PASS ') for row in result.stdout.splitlines())
            print('PASS actual APK '+label,flush=True)
        finish_matched_assets(report)
    except Exception as error:report.update(stage='FAILED',reason=str(error));raise
    finally:(OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
