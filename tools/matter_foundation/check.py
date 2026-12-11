#!/usr/bin/env python3
"""Bounded CHECK_FAST and optional current-device JNI proof; no APK/renderer build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('--native', action='store_true')
parser.add_argument('--compile-lab', action='store_true')
parser.add_argument('--compile-runtime', action='store_true')
args = parser.parse_args()
if args.compile_runtime: args.compile_lab=True
out = root / '_work/matter_foundation_20261106' / ('native' if args.native else 'host')
out.mkdir(parents=True, exist_ok=True)
classes = out / 'classes'
classes.mkdir(exist_ok=True)
src = root / 'apps/engine/src/main/java/com/solum/engine'
sources = sorted((src / 'matter').glob('*.java')) + [src / 'physics' / name for name in (
    'SolumPhysicsSceneBridge.java', 'SolumPhysicsFixtureCodec.java', 'SolumJoltPhysicsBackend.java',
    'SolumPhysicsLabAuthoring.java', 'SolumPhysicsDocumentOwner.java')]
sources.append(Path(__file__).with_name('MatterFoundationCheck.java'))
classpath = []
if args.compile_lab:
    sources += [src/'physics'/'SolumFilamentPhysicsTransformSink.java', src/'physics'/'SolumP3PhysicsLabFixtureGroup.java']
    # Same pre-existing dependencies used by the P3 regression, no SDK/Gradle install.
    classpath = ['-cp', os.pathsep.join((
        '/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar',
        str(root/'_work/device_twin_java_prereq/filament/classes.jar')))]
if args.compile_runtime:
    sources += [src/'runtime/SolumSceneRuntimeCore.java', src/'coliseum/SolumColiseumController.java']
    classpath[1] += os.pathsep + os.pathsep.join((
        str(root/'apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes'),
        str(root/'_work/device_twin_java_prereq/utils/classes.jar'),
        str(root/'_work/device_twin_java_prereq/gltfio/classes.jar')))
identity = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
receipt = dict(owner='MATTER_FOUNDATION', mode='ENGINEERING', stage='STARTED', native_requested=args.native,
               source_sha256=identity, lab_compile=args.compile_lab, runtime_compile=args.compile_runtime,
               runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), apk_ui='NOT_RUN', renderer='NOT_RUN')
library = root / '_work/jolt_p2_artifacts/libsolum_jolt_physics.so'
matter_library=root/'_work/matter_foundation_20261106/cpp/libsolum_matter.so'
env = os.environ.copy()
try:
    native_build=json.loads((matter_library.parent/'receipt.json').read_text())
    if native_build.get('stage')!='PASS' or native_build.get('library_sha256')!=hashlib.sha256(matter_library.read_bytes()).hexdigest():
        raise RuntimeError('MATTER_CPP_ARTIFACT_NOT_VERIFIED')
    for path,digest in native_build['source_sha256'].items():
        if hashlib.sha256((root/path).read_bytes()).hexdigest()!=digest:
            raise RuntimeError('MATTER_CPP_SOURCE_STALE')
    receipt['matter_library_sha256']=hashlib.sha256(matter_library.read_bytes()).hexdigest()
    env['LD_LIBRARY_PATH']=':'.join((str(root/'apps/engine/src/main/jniLibs/arm64-v8a'),str(matter_library.parent),env.get('LD_LIBRARY_PATH','')))
    if args.native:
        manifest = root / '_work/jolt_p2_artifacts/provenance.sha256'
        # Check native artifact AND JNI source identity before reusing it. No blind rebuild.
        expected = dict((line.split('  ', 1)[1], line.split('  ', 1)[0]) for line in manifest.read_text().splitlines())
        for p in (library, root / 'tools/physics_p2/solum_jolt_physics_jni.cpp'):
            # Root harness and Termux use different bind-mount prefixes. Require
            # actual same-file identity, never accept basename-only provenance.
            recorded = next((digest for name, digest in expected.items()
                             if Path(name).exists() and Path(name).samefile(p)), None)
            if recorded != hashlib.sha256(p.read_bytes()).hexdigest():
                raise RuntimeError('NATIVE_PROVENANCE_MISMATCH')
        receipt['native_library_sha256'] = hashlib.sha256(library.read_bytes()).hexdigest()
        env['LD_LIBRARY_PATH'] = ':'.join((str(library.parent), env.get('LD_LIBRARY_PATH','')))
    subprocess.run(['javac', '-J-Xmx192m', '-source', '8', '-target', '8', *classpath, '-d', str(classes), *map(str, sources)], cwd=root, check=True, timeout=90)
    command = ['java', '-Xmx128m', '-XX:ActiveProcessorCount=1']
    command += ['-Djava.library.path='+str(matter_library.parent)+(os.pathsep+str(library.parent) if args.native else '')]
    command += ['-cp', str(classes), 'com.solum.engine.physics.MatterFoundationCheck', str(out)]
    if args.native: command += ['--native']
    run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=60)
    (out/'run.log').write_text(run.stdout+run.stderr)
    print(run.stdout[-3000:], end='')
    if run.returncode: raise RuntimeError('JAVA_CHECK_FAILED_EXIT_'+str(run.returncode))
    receipt.update(stage='PASS', checks=sum(line.startswith('PASS ') for line in run.stdout.splitlines()))
except Exception as error:
    receipt.update(stage='FAILED', OWNER='MATTER_FOUNDATION', REASON_CODE=str(error) if isinstance(error, RuntimeError) else type(error).__name__,
        INPUT_STATE={'native':args.native}, EXPECTED='BOUNDED_CURRENT_SOURCE_CHECK_PASS', ACTUAL='CHECK_INTERRUPTED_OR_REJECTED', ACTION_TAKEN='KEEP_SOURCE_NO_APK_CLAIM')
    raise
finally:
    (out/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
