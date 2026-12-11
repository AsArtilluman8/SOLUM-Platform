#!/usr/bin/env python3
"""Compile the actual controller and execute its AtomicFile path on Android ART, no APK install."""
from pathlib import Path
import os, subprocess, json, hashlib, argparse, shutil
root=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,default=root/'_work/matter_foundation_20261106/document')
parser.add_argument('--reference-apk',type=Path,default=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk'))
options=parser.parse_args()
out=options.output.resolve()
if not out.is_relative_to(root/'_work'):raise RuntimeError('OUTPUT_MUST_BE_WITHIN_REPO_WORK')
out.mkdir(parents=True,exist_ok=True)
classes=out/'classes';classes.mkdir(exist_ok=True)
sdk=Path('/data/data/com.termux/files/home/android-sdk')
android=sdk/'platforms/android-34/android.jar'
src=root/'apps/engine/src/main/java/com/solum/engine'
sources=[src/'coliseum/SolumColiseumController.java',src/'physics/SolumPhysicsDocumentOwner.java',src/'runtime/locomotion/SolumTraversalObstacle.java',src/'editor/SolumProjectSceneBridge.java',Path(__file__).with_name('DocumentDeviceCheck.java'),Path(__file__).with_name('ProjectSceneBridgeDeviceCheck.java')]
native_sources=[root/'apps/engine/src/main/cpp/creator/SolumProjectManifest.h',root/'apps/engine/src/main/cpp/creator/SolumCreatorContract.h',root/'tools/creator_core/contract_host.cpp']
def sha_file(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''):digest.update(block)
    return digest.hexdigest()
receipt={'owner':'MATTER_DOCUMENT_ANDROID','stage':'STARTED','source_sha256':{
    str(p.relative_to(root)):sha_file(p) for p in sources+native_sources+[Path(__file__).resolve()]}}
try:
    if shutil.disk_usage(out).free<1024**3:raise RuntimeError('DISK_RESERVE_1GIB')
    temperature=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature']
    receipt['temperature_before_c']=temperature
    if temperature>=45:raise RuntimeError('THERMAL_GUARD_45C')
    subprocess.run(['javac','-J-Xmx192m','-source','8','-target','8','-proc:none','-cp',str(android),'-d',str(classes),*map(str,sources)],check=True,timeout=90)
    # Do not package stale classes from other compile targets: only the tested controller,
    # its nested classes, the boundary interface and this harness enter the overlay.
    files=[]
    for pattern in ('com/solum/engine/coliseum/SolumColiseumController*.class','com/solum/engine/coliseum/DocumentDeviceCheck*.class','com/solum/engine/coliseum/ProjectSceneBridgeDeviceCheck*.class','com/solum/engine/editor/SolumProjectSceneBridge*.class','com/solum/engine/physics/SolumPhysicsDocumentOwner*.class','com/solum/engine/runtime/locomotion/SolumTraversalObstacle*.class'):
        files.extend(str(p.relative_to(classes)) for p in classes.glob(pattern))
    subprocess.run(['jar','cf',str(out/'document_classes.jar'),*files],cwd=classes,check=True,timeout=30)
    subprocess.run([str(sdk/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(android),'--output',str(out/'document_overlay.zip'),str(out/'document_classes.jar')],check=True,timeout=90)
    apk=options.reference_apk.resolve()
    apk_sha_before=sha_file(apk)
    env=os.environ.copy();env['CLASSPATH']=str(out/'document_overlay.zip')+os.pathsep+str(apk)
    result=subprocess.run(['/system/bin/app_process','/system/bin','com.solum.engine.coliseum.DocumentDeviceCheck',str(apk),str(out)],env=env,capture_output=True,text=True,timeout=45)
    (out/'device.log').write_text(result.stdout+result.stderr);print((result.stdout+result.stderr)[-3500:])
    if result.returncode:raise RuntimeError('ART_CHECK_FAILED_'+str(result.returncode))
    # The publisher in this ART test is NOT the Qt coordinator. At least prove
    # its actual wire fixture admits through the real native metadata owner.
    native=out/'manifest_check'
    subprocess.run(['clang++','-std=c++17','-O0','-Wno-deprecated-declarations','-isystem',str(root/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'),'-I'+str(native_sources[0].parent),str(native_sources[2]),'-o',str(native)],check=True,timeout=60)
    fixtures=list((out/'project_bridge/projects').glob('*/project.json'))
    if not fixtures:raise RuntimeError('PROJECT_MANIFEST_FIXTURE_MISSING')
    for fixture in fixtures:
        decoded=subprocess.run([str(native)],input=fixture.read_bytes(),capture_output=True,timeout=5)
        if decoded.returncode or json.loads(decoded.stdout)!=json.loads(fixture.read_bytes()):raise RuntimeError('NATIVE_MANIFEST_FIXTURE_REJECTED')
    unchanged=all(sha_file(root/path)==sha for path,sha in receipt['source_sha256'].items()) and sha_file(apk)==apk_sha_before
    if not unchanged:raise RuntimeError('SOURCE_CHANGED_DURING_CHECK')
    receipt.update(stage='PASS',source_unchanged=unchanged,checks=sum(line.startswith('PASS ') for line in result.stdout.splitlines()),native_manifest_fixture_checks=len(fixtures),project_publisher='NATIVE_SHAPE_TEST_FIXTURE_NOT_CPP_COORDINATOR',apk_sha256=apk_sha_before,apk_installed=False,io_runtime='ANDROID_ART_FRAMEWORK',installed_activity='NOT_TESTED',renderer='NOT_RUN',physics='FAULT_INJECTION_ONLY',performance='NOT_MEASURED')
except Exception as error:
    receipt.update(stage='FAILED',REASON_CODE=type(error).__name__,INPUT_STATE='SOURCE_OVERLAY_NO_INSTALL',EXPECTED='EXACT_ANDROID_DOCUMENT_TRANSACTION',ACTUAL=str(error)[:512],ACTION_TAKEN='KEEP_INSTALLED_APP_AND_LAST_GOOD_SOURCE');raise
finally:(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
