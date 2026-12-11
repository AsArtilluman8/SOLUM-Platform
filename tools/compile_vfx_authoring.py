#!/usr/bin/env python3
"""Compile current VFX owners against existing Android/Filament APIs, without APK/native build."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile
import re

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, default=Path('/data/data/com.termux/files/home/android-sdk'))
    parser.add_argument('--base',type=Path,help='Explicit verified prior targeted jar; compile only changed Java owners (not a full release gate)')
    parser.add_argument('--java-heap-mib',type=int,choices=(64,96,128,192,256,384),default=384,
                        help='Bounded compiler heap; default unchanged, useful for incremental low-memory checks')
    args = parser.parse_args()
    if args.base and args.base.resolve()==args.output.resolve():
        parser.error('INCREMENTAL_BASE_MUST_NOT_BE_OUTPUT')
    args.output.mkdir(parents=True, exist_ok=True)
    receipt_path = args.output / 'compile_receipt.json'
    receipt = {'kind': 'SOLUM_VFX_AUTHORING_ANDROID_COMPILE_V1', 'status': 'STARTED',
               'runtime_visual_proof': 'NOT_RUN', 'native_build': False, 'apk_build': False,
               'build_tool_sha256':digest(Path(__file__))}

    def save():
        # Owned receipt, atomic publication. Never leave STARTED as a successful build.
        temporary = receipt_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(receipt, indent=2) + '\n')
        temporary.replace(receipt_path)

    save()
    try:
        android = args.sdk / 'platforms/android-34/android.jar'
        filament = ROOT / '_work/device_twin_java_prereq/filament/classes.jar'
        gltfio = ROOT / '_work/device_twin_java_prereq/gltfio/classes.jar'
        fork = ROOT / '_work/filament_v1714_patchcheck/android/filament-android/src/main/java/com/google/android/filament'
        sources = sorted((ROOT / 'apps/engine/src/main/java/com/solum/engine/vfx').glob('*.java'))
        sources += [ROOT / 'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
                    fork / 'View.java', fork / 'MaterialInstance.java']
        sources += sorted((ROOT / 'tools/device_reality_lab/probes/androidx_annotations').glob('*.java'))
        for path in [android, filament, gltfio, *sources]:
            if not path.is_file():
                raise ValueError('COMPILE_PREREQUISITE_MISSING:' + str(path))
        inputs = {str(path): digest(path) for path in [android, filament, gltfio, *sources]}
        receipt['inputs_sha256'] = inputs
        selected=sources;removed_owners=[];base_jar=None
        if args.base:
            base=json.loads((args.base/'compile_receipt.json').read_text());base_jar=args.base/'classes.jar'
            if base.get('status')!='TARGETED_JAVA_COMPILE_PASS' or digest(base_jar)!=base.get('artifact_sha256'):
                raise ValueError('INCREMENTAL_BASE_IDENTITY')
            old=base['inputs_sha256']
            if set(old)-set(inputs) or any(old.get(str(p))!=inputs[str(p)] for p in (android,filament,gltfio)):
                raise ValueError('INCREMENTAL_REMOVED_INPUT_OR_API_CHANGED_REQUIRE_FULL')
            selected=[p for p in sources if old.get(str(p))!=inputs[str(p)]]
            for source in selected:
                package=re.search(r'^package\s+([A-Za-z0-9_.]+)\s*;',source.read_text(),re.M)
                if not package:raise ValueError('INCREMENTAL_SOURCE_PACKAGE')
                removed_owners.append(package[1].replace('.','/')+'/'+source.stem)
            receipt.update(compile_mode='EXPLICIT_CHANGED_OWNERS_NOT_RELEASE_GATE',
                base_artifact_sha256=base['artifact_sha256'],compiled_source_paths=list(map(str,selected)),
                preserved_java_owners='UNCHANGED_SOURCE_HASHES_ONLY')
        with tempfile.TemporaryDirectory(prefix='solum-vfx-authoring-compile-') as temporary:
            workspace = Path(temporary)
            classes = workspace / 'classes'
            classes.mkdir()
            command = ['javac', '-J-Xmx'+str(args.java_heap_mib)+'m', '-source', '8', '-target', '8', '-proc:none',
                       '-sourcepath', '', '-cp', ':'.join(map(str, [android]+([base_jar] if base_jar else [])+[filament, gltfio])),
                       '-d', str(classes), *(str(path) for path in selected)]
            receipt['command'] = command
            result = subprocess.run(command, capture_output=True, text=True, timeout=180) if selected else subprocess.CompletedProcess(command,0,'','')
            log = result.stdout + result.stderr
            if len(log) > 16384:
                log = log[:12288] + '\n[BOUNDED]\n' + log[-4096:]
            (args.output / 'compile.log').write_text(log)
            receipt['exit_code'] = result.returncode
            if result.returncode:
                raise ValueError('TARGETED_JAVA_COMPILE_FAILED_SEE_COMPILE_LOG')
            if any(digest(Path(path)) != sha for path, sha in inputs.items()):
                raise ValueError('COMPILE_INPUT_CHANGED')
            artifact = workspace / 'classes.jar'
            compiled = sorted(classes.rglob('*.class'))
            if not compiled and base_jar is None:
                raise ValueError('COMPILED_CLASSES_MISSING')
            with zipfile.ZipFile(artifact, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                if base_jar:
                    with zipfile.ZipFile(base_jar) as baseline:
                        for name in baseline.namelist():
                            if any(name==owner+'.class' or name.startswith(owner+'$') for owner in removed_owners):continue
                            archive.writestr(name,baseline.read(name))
                for path in compiled:
                    archive.write(path, path.relative_to(classes).as_posix())
                total_classes=sum(name.endswith('.class') for name in archive.namelist())
            # Same-filesystem atomic replace, without retaining every intermediate class tree.
            staged = args.output / 'classes.jar.tmp'
            staged.write_bytes(artifact.read_bytes())
            staged.replace(args.output / 'classes.jar')
            receipt.update(status='TARGETED_JAVA_COMPILE_PASS', classes=total_classes,
                           artifact='classes.jar', artifact_sha256=digest(args.output / 'classes.jar'))
        save()
        print(json.dumps({'status': receipt['status'], 'classes': receipt['classes'],
                          'receipt': str(receipt_path), 'runtime_visual_proof': 'NOT_RUN'}))
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        receipt.update(status='FAIL', OWNER='compile_vfx_authoring', REASON_CODE=str(error)[:1024],
                       INPUT_STATE='CURRENT_VFX_AND_EXISTING_ANDROID_FILAMENT_API',
                       EXPECTED='TARGETED_JAVA_COMPILE_PASS', ACTUAL='NOT_COMPILED',
                       ACTION_TAKEN='NO_DEVICE_RUN_NO_NATIVE_OR_APK_BUILD')
        save()
        print(json.dumps({key: receipt[key] for key in ('status', 'OWNER', 'REASON_CODE', 'ACTION_TAKEN')}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
