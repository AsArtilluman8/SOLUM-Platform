#!/usr/bin/env python3
"""Check and publish a water candidate; real APK production classes, harness-only overlay."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_buoyancy_20261107';SDK=Path('/data/data/com.termux/files/home/android-sdk')
APK=ROOT/'apps/engine/build/outputs/apk/debug/engine-debug.apk'
DEST=Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_WATER_20261107.apk')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def check():
    report={'OWNER':'BUOYANCY_ACTUAL_APK','stage':'STARTED','installed':False,'activity_ui':'UNAVAILABLE','checks':{}}
    out=BASE/'apk_device';out.mkdir(exist_ok=True);libs=out/'libs';libs.mkdir(exist_ok=True)
    try:
        build=json.loads((BASE/'build_receipt.json').read_text());stage=json.loads((BASE/'stage_receipt.json').read_text())
        if build['stage']!='PASS' or stage['stage']!='PASS':raise RuntimeError('NATIVE_PROOF_NOT_READY')
        report['apk_sha256']=sha(APK)
        signatures=[]
        for path in (APK,Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_CPP_20261106.apk')):
            r=subprocess.run([str(SDK/'build-tools/35.0.0/apksigner'),'verify','--print-certs',str(path)],capture_output=True,text=True,timeout=60)
            if r.returncode:raise RuntimeError('APK_SIGNATURE_INVALID')
            signatures.append(next(row.split(': ',1)[1] for row in r.stdout.splitlines() if row.startswith('Signer #1 certificate SHA-256 digest:')))
        if signatures[0]!=signatures[1]:raise RuntimeError('UPDATE_SIGNER_MISMATCH')
        report['public_signer_sha256']=signatures[0]
        expected={'lib/arm64-v8a/'+name:digest for name,digest in build['libraries'].items()}
        for path in ('env/p63/solum_physics_water_v1.filamat','env/p63/solum_physics_lab_v1.filamat'):
            expected['assets/'+path]=sha(ROOT/'apps/engine/src/main/assets'/path)
        graphics=json.loads((ROOT/'_work/matter_foundation_20261106/filament_bundle/device/receipt.json').read_text())
        for name,digest in graphics['renderer_identities']['candidate']['native_sha256'].items():expected['lib/arm64-v8a/'+name]=digest
        with zipfile.ZipFile(APK) as z:
            if z.testzip() is not None:raise RuntimeError('APK_ZIP_CRC')
            for name,digest in expected.items():
                if hashlib.sha256(z.read(name)).hexdigest()!=digest:raise RuntimeError('APK_ENTRY_MISMATCH:'+name)
            for name in z.namelist():
                if name.startswith('lib/arm64-v8a/') and name.endswith('.so'):(libs/Path(name).name).write_bytes(z.read(name))
            identity=json.loads(z.read('assets/solum_build_identity.json'))
            if identity['commit']!=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip():raise RuntimeError('BUILD_HEAD_MISMATCH')
            report['build_id']=identity['buildId']
        report['entries_sha256']=expected
        harness_classes=out/'harness_classes';harness_classes.mkdir(exist_ok=True)
        subprocess.run(['javac','-J-Xmx128m','-source','8','-target','8','-proc:none',
            '-cp',str(SDK/'platforms/android-34/android.jar')+os.pathsep+str(BASE/'lab.jar'),'-d',str(harness_classes),
            str(ROOT/'tools/matter_buoyancy/BuoyancyDeviceCheck.java')],check=True,timeout=90)
        with zipfile.ZipFile(out/'harness.jar','w') as z:
            for folder,pattern in ((harness_classes,'com/solum/engine/physics/BuoyancyDeviceCheck*.class'),(BASE/'lab_classes','com/solum/engine/physics/PhysicsAuthoringDeviceCheck*.class')):
                for p in folder.glob(pattern):z.write(p,str(p.relative_to(folder)))
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'),'-JXmx192m','--release','--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),
            '--output',str(out/'overlay.zip'),str(out/'harness.jar')],check=True,timeout=90)
        env=os.environ.copy();env['CLASSPATH']=str(out/'overlay.zip')+os.pathsep+str(APK);env['LD_LIBRARY_PATH']=os.pathsep.join(map(str,(libs,'/system/lib64','/vendor/lib64')))
        for label,main,args in (('buoyancy','BuoyancyDeviceCheck',[str(out)]),('authoring','PhysicsAuthoringDeviceCheck',[str(APK)])):
            result=subprocess.run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.physics.'+main,*args],env=env,capture_output=True,text=True,timeout=90)
            (out/(label+'.log')).write_text(result.stdout+result.stderr)
            if result.returncode:raise RuntimeError('APK_'+label.upper()+'_EXIT_'+str(result.returncode))
            report['checks'][label]=sum(r.startswith('PASS ') for r in result.stdout.splitlines());print('PASS actual water APK '+label,flush=True)
        if report['checks']!={'buoyancy':23,'authoring':28}:raise RuntimeError('APK_CHECK_COVERAGE_MISMATCH')
        report.update(stage='PASS_USER_ACTIVITY_VERDICT_PENDING',bytes=APK.stat().st_size,apk=str(APK),production_classes_from='APK_ONLY')
    except Exception as e:report.update(stage='FAILED',REASON_CODE=type(e).__name__,INPUT_STATE='new_water_apk',EXPECTED='exact_artifacts_and_real_execution',ACTUAL=str(e),ACTION_TAKEN='KEEP_PREVIOUS_APK');raise
    finally:(BASE/'apk_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
def publish():
    report=json.loads((BASE/'apk_receipt.json').read_text())
    if report['stage']!='PASS_USER_ACTIVITY_VERDICT_PENDING':raise RuntimeError('APK_NOT_VERIFIED')
    if not DEST.exists():
        if sha(APK)!=report['apk_sha256']:raise RuntimeError('APK_CHANGED')
        if shutil.disk_usage(DEST.parent).free<APK.stat().st_size+384*1024**2:raise RuntimeError('COPY_STORAGE_RESERVE')
        partial=DEST.with_suffix('.apk.partial')
        with APK.open('rb') as src,partial.open('xb') as dst:
            shutil.copyfileobj(src,dst,1024*1024);dst.flush();os.fsync(dst.fileno())
        if sha(partial)!=report['apk_sha256']:raise RuntimeError('COPY_HASH_MISMATCH')
        partial.rename(DEST)
    elif sha(DEST)!=report['apk_sha256']:raise RuntimeError('IMMUTABLE_OUTPUT_COLLISION')
    if APK.exists() and sha(APK)==report['apk_sha256']:APK.unlink()
    report['apk']=str(DEST);report['generated_output_relocated']=True
    (BASE/'apk_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    shutil.copyfile(BASE/'apk_receipt.json',DEST.parent/'WATER_APK_CHECK.json')
    print(str(DEST))
if __name__=='__main__':publish() if len(sys.argv)>1 and sys.argv[1]=='publish' else check()
