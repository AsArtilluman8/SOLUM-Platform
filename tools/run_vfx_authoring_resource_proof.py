#!/usr/bin/env python3
"""Bounded real Android resource/document proof, no renderer or APK/native build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiled', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, default=Path('/data/data/com.termux/files/home/android-sdk'))
    parser.add_argument('--apk', type=Path, default=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    receipt = {'kind': 'SOLUM_AUTHORING_ANDROID_RESOURCE_RUN_V1', 'status': 'STARTED',
               'gpu_executed': False, 'apk_build': False, 'native_build': False}
    receipt_path = args.output / 'run_receipt.json'

    def save():
        temporary = receipt_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(receipt, indent=2) + '\n')
        temporary.replace(receipt_path)

    save()
    try:
        build = json.loads((args.compiled / 'compile_receipt.json').read_text())
        jar = args.compiled / 'classes.jar'
        if build.get('status') != 'TARGETED_JAVA_COMPILE_PASS' or digest(jar) != build['artifact_sha256']:
            raise ValueError('CURRENT_COMPILED_VFX_REQUIRED')
        if any(digest(Path(path)) != sha for path, sha in build['inputs_sha256'].items()):
            raise ValueError('COMPILED_INPUT_CHANGED')
        android = args.sdk / 'platforms/android-34/android.jar'
        probe = ROOT / 'tools/device_reality_lab/probes/SolumVfxAuthoringResourceProof.java'
        receipt['probe_sha256'] = digest(probe)
        receipt['compiled_artifact_sha256'] = digest(jar)
        # Owned tiny fixtures, no borrowed donor file or hundreds of raw frames.
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        pixels = (b'\0' + bytes([255, 128, 64, 200]) * 32) * 16
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 32, 16, 8, 6, 0, 0, 0))
        png += chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')
        (args.output / 'fixture.png').write_bytes(png)
        vertices = (0,0,0, 0,0, 0,1,0, 1,0,0, .9,0, 0,1,0, 0,0,1, 0,.9, 0,1,0)
        mesh = b'SVXMESH2' + struct.pack('<4I', 2,3,3,8) + struct.pack('<24f', *vertices) + struct.pack('<3H', 0,1,2)
        (args.output / 'fixture.svxm').write_bytes(mesh)
        with tempfile.TemporaryDirectory(prefix='solum-vfx-android-resource-') as temporary:
            work = Path(temporary)
            classes = work / 'classes'
            classes.mkdir()
            subprocess.run(['javac', '-J-Xmx256m', '-source', '8', '-target', '8', '-proc:none',
                            '-sourcepath', '', '-cp', str(android) + ':' + str(jar),
                            '-d', str(classes), str(probe)], check=True, timeout=90)
            probe_jar = work / 'probe.jar'
            with zipfile.ZipFile(probe_jar, 'w') as archive:
                for path in sorted(classes.rglob('*.class')):
                    archive.write(path, path.relative_to(classes).as_posix())
            overlay = work / 'dex'
            overlay.mkdir()
            subprocess.run([str(args.sdk / 'build-tools/35.0.0/d8'), '-JXmx384M', '--release', '--min-api', '26',
                            '--lib', str(android), '--output', str(overlay), str(jar), str(probe_jar)],
                           check=True, timeout=120)
            dex_zip = work / 'overlay.zip'
            with zipfile.ZipFile(dex_zip, 'w') as archive:
                for path in sorted(overlay.glob('*.dex')):
                    archive.write(path, path.name)
            env = dict(os.environ, CLASSPATH=str(dex_zip) + ':' + str(args.apk))
            command = ['/system/bin/app_process', '/system/bin',
                       'com.solum.engine.vfx.SolumVfxAuthoringResourceProof', str(args.output.resolve())]
            receipt['command'] = command
            with (args.output / 'android_resource.log').open('w') as log:
                result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=45)
            receipt['process_exit'] = result.returncode
            if result.returncode:
                raise ValueError('ANDROID_RESOURCE_PROCESS_FAILED_SEE_LOG')
            proof = json.loads((args.output / 'android_resource_receipt.json').read_text())
            if proof.get('status') != 'ANDROID_RESOURCE_AND_DOCUMENT_MECHANICS_PASS':
                raise ValueError('ANDROID_RESOURCE_RECEIPT_NOT_ACCEPTED')
            receipt.update(status=proof['status'], proof_receipt_sha256=digest(args.output / 'android_resource_receipt.json'))
        save()
        print(json.dumps({'status': receipt['status'], 'gpu_executed': False, 'output': str(args.output)}))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        receipt.update(status='FAIL', OWNER='run_vfx_authoring_resource_proof', REASON_CODE=str(error)[:1024],
                       INPUT_STATE='CURRENT_COMPILE_AND_PNG8_MESH2', EXPECTED='ANDROID_RESOURCE_MECHANICS_PASS',
                       ACTUAL='NOT_PROVEN', ACTION_TAKEN='STOP_NO_RENDER_OR_APK_BUILD')
        save()
        print(json.dumps({'status': 'FAIL', 'reason': receipt['REASON_CODE'], 'output': str(args.output)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
