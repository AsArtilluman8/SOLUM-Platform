#!/usr/bin/env python3
"""Verify the candidate archive, public signature and exact accepted native/resources."""
from pathlib import Path
import hashlib, json, subprocess, zipfile, sys, argparse

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/matter_foundation_20261106'
parser=argparse.ArgumentParser();parser.add_argument('apk',nargs='?',type=Path,default=ROOT/'apps/engine/build/outputs/apk/debug/engine-debug.apk');parser.add_argument('--output',type=Path)
args=parser.parse_args();APK=args.apk;REPORT=args.output or OUT/'apk_receipt.json'
SDK=Path('/data/data/com.termux/files/home/android-sdk')
def digest(data):return hashlib.sha256(data).hexdigest()
def main():
    report={'owner':'MATTER_CANDIDATE_APK','stage':'STARTED','installed':False,
        'user_visual_acceptance':'UNAVAILABLE','apk':str(APK)}
    try:
        package=json.loads((OUT/'filament_bundle/package_receipt.json').read_text())
        device=json.loads((OUT/'filament_bundle/device/receipt.json').read_text())
        distortion=json.loads((OUT/'filament_bundle/distortion_device/receipt.json').read_text())
        if device.get('stage')!='BOUNDED_DEVICE_PASS_USER_VERDICT_PENDING' or distortion.get('stage')!='PASS':
            raise RuntimeError('MATCHED_BUNDLE_DEVICE_PROOF_MISSING')
        if device.get('candidate_version')!=package['version'] or distortion.get('version')!=package['version']:
            raise RuntimeError('DEVICE_BUNDLE_IDENTITY_MISMATCH')
        expected={}
        for row in package['artifacts']:
            path=ROOT/row['path']
            if digest(path.read_bytes())!=row['sha256']:raise RuntimeError('AAR_IDENTITY_CHANGED')
            with zipfile.ZipFile(path) as aar:
                for name in aar.namelist():
                    if name.startswith('jni/arm64-v8a/') and name.endswith('.so'):
                        expected['lib/arm64-v8a/'+Path(name).name]=digest(aar.read(name))
        expected['lib/arm64-v8a/libsolum_matter.so']=digest((ROOT/'apps/engine/src/main/jniLibs/arm64-v8a/libsolum_matter.so').read_bytes())
        expected['lib/arm64-v8a/libsolum_jolt_physics.so']=digest((ROOT/'_work/jolt_p2_artifacts/libsolum_jolt_physics.so').read_bytes())
        for path in ('env/p63/solum_physics_lab_v1.filamat','env/p63/p63_gameplay_lab_stage.glb'):
            expected['assets/'+path]=digest((ROOT/'apps/engine/src/main/assets'/path).read_bytes())
        signature=subprocess.run([str(SDK/'build-tools/35.0.0/apksigner'),'verify','--verbose','--print-certs',str(APK)],
            capture_output=True,text=True,timeout=90)
        REPORT.parent.mkdir(parents=True,exist_ok=True)
        REPORT.with_name('apk_signature.log').write_text(signature.stdout+signature.stderr)
        if signature.returncode:raise RuntimeError('APK_SIGNATURE_VERIFICATION_FAILED')
        with zipfile.ZipFile(APK) as archive:
            if len(archive.namelist())!=len(set(archive.namelist())):raise RuntimeError('DUPLICATE_ZIP_ENTRY')
            bad=archive.testzip()
            if bad:raise RuntimeError('ZIP_CRC_FAILED:'+bad)
            for name,sha in expected.items():
                if digest(archive.read(name))!=sha:raise RuntimeError('APK_ENTRY_IDENTITY_MISMATCH:'+name)
            identity=json.loads(archive.read('assets/solum_build_identity.json'))
            if identity.get('commit')!=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip():
                raise RuntimeError('APK_HEAD_IDENTITY_MISMATCH')
            metadata=archive.read('META-INF/com/android/build/gradle/app-metadata.properties').decode()
            if 'androidGradlePluginVersion=9.1.0' not in metadata:raise RuntimeError('APK_AGP_UNEXPECTED')
        report.update(stage='VERIFIED_APK_NOT_USER_ACCEPTED',filament_version=package['version'],
            bytes=APK.stat().st_size,sha256=digest(APK.read_bytes()),entries_sha256=expected,
            signature_verified=True,zip_crc_verified=True,build_identity=identity)
        print(json.dumps({key:report[key] for key in ('stage','bytes','sha256','filament_version')}))
    except Exception as error:report.update(stage='FAILED',reason=str(error));raise
    finally:REPORT.parent.mkdir(parents=True,exist_ok=True);REPORT.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
