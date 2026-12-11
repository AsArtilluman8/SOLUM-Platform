#!/usr/bin/env python3
"""Small source-only Android channel check, no APK install/build or Filament dependency."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SDK = Path('/data/data/com.termux/files/home/android-sdk')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    classes = output / 'classes'
    classes.mkdir()
    source = ROOT / 'apps/engine/src/main/java/com/solum/engine'
    sources = [source / name for name in (
        'runtime/assets/SolumAssetRegistryV1.java', 'runtime/locomotion/SolumTraversalObstacle.java',
        'physics/SolumPhysicsDocumentOwner.java', 'coliseum/SolumColiseumController.java',
        'editor/SolumContentBrowserV1.java', 'editor/SolumAuthoringOperationV1.java',
        'editor/SolumAuthoringAdaptersV1.java', 'editor/SolumAuthoringWireV1.java',
        'editor/SolumAuthoringLocalBridgeV1.java')]
    sources.append(ROOT / 'tools/EngineAuthoringDeviceCheck.java')
    receipt = dict(OWNER='ANDROID_AUTHORING_CHANNEL_CHECK', status='STARTED',
                   apk_installed=False, installed_activity='NOT_TESTED',
                   performance='NOT_MEASURED', renderer='NOT_APPLICABLE',
                   source_sha256={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                  for path in sources})
    try:
        android = SDK / 'platforms/android-34/android.jar'
        subprocess.run(['javac', '-J-Xmx128m', '-source', '8', '-target', '8', '-proc:none',
                        '-cp', str(android), '-d', str(classes), *map(str, sources)],
                       check=True, timeout=60)
        with zipfile.ZipFile(output/'classes.jar', 'w') as jar:
            for path in classes.rglob('*.class'):
                jar.write(path, str(path.relative_to(classes)))
        subprocess.run([str(SDK/'build-tools/35.0.0/d8'), '-JXmx128m', '--release',
                        '--min-api', '26', '--lib', str(android), '--output', str(output/'overlay.zip'),
                        str(output/'classes.jar')], check=True, timeout=60)
        environment = dict(os.environ, CLASSPATH=str(output/'overlay.zip'))
        result = subprocess.run(['/system/bin/app_process', '-Xmx64m', '/system/bin',
                                 'com.solum.engine.editor.EngineAuthoringDeviceCheck', str(output)],
                                env=environment, capture_output=True, text=True, timeout=25)
        (output/'device.log').write_text(result.stdout+result.stderr)
        print((result.stdout+result.stderr)[-4000:])
        if result.returncode:
            raise RuntimeError('ANDROID_CHANNEL_EXIT_'+str(result.returncode))
        receipt.update(status='PASS', checks=sum(line.startswith('PASS ') for line in result.stdout.splitlines()))
    except Exception as error:
        receipt.update(status='FAILED', REASON_CODE=type(error).__name__, INPUT_STATE='source_overlay',
                       EXPECTED='ANDROID_SOCKET_HANDLER_ATOMICFILE', ACTUAL=str(error),
                       ACTION_TAKEN='KEEP_INSTALLED_APK_UNCHANGED')
        raise
    finally:
        (output/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')


if __name__ == '__main__':
    main()
