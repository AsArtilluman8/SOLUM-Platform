#!/usr/bin/env python3
"""Serial scoped C++/JNI/ART query proof; reuses pinned Jolt archive, never installs APK."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '_work/physics_spatial_20261112'
SDK = Path('/data/data/com.termux/files/home/android-sdk')
PIN = '0373ec0dd762e4bc2f6acdb08371ee84fa23c6db'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = dict(OWNER='JoltSpatialQueries', stage='STARTED', runs={},
                  installed_apk='NOT_TOUCHED', visual='NOT_APPLICABLE', performance='NOT_MEASURED')

    def run(label, command, timeout=90, env=None):
        result = subprocess.run(list(map(str, command)), env=env, capture_output=True,
                                text=True, timeout=timeout)
        log = result.stdout + result.stderr
        (OUT / (label + '.log')).write_text(log)
        report['runs'][label] = dict(exit=result.returncode)
        print(log[-5000:], end='', flush=True)
        if result.returncode:
            raise RuntimeError(label + '_FAILED')
        return log

    try:
        if shutil.disk_usage(OUT).free < 128 * 1024 * 1024:
            raise RuntimeError('DISK_RESERVE')
        temperature = json.loads(subprocess.check_output(
            ['termux-battery-status'], text=True, timeout=10))['temperature']
        report['temperature_before_c'] = temperature
        if temperature >= 45:
            raise RuntimeError('THERMAL_GUARD')
        jolt = ROOT / '_work/jolt_p1_source'
        actual = subprocess.check_output(['git', '-C', str(jolt), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != PIN or subprocess.check_output(
                ['git', '-C', str(jolt), 'status', '--porcelain'], text=True).strip():
            raise RuntimeError('JOLT_PIN_OR_DIRTY_MISMATCH')
        archive = ROOT / '_work/jolt_p2_android_arm64_termux/jolt/libJolt.a'
        sources = [ROOT / 'tools/physics_p2/solum_jolt_physics_jni.cpp',
                   ROOT / 'apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h',
                   ROOT / 'tools/physics_p2/SpatialQueriesCheck.cpp']
        report['jolt_pin'] = PIN
        report['jolt_archive_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
        flags = ['clang++', '-std=c++17', '-O2', '-DNDEBUG', '-DJPH_OBJECT_STREAM',
                 '-pthread', '-I' + str(jolt)]
        run('cpp_build', flags + [sources[2], archive, '-llog', '-landroid', '-o', OUT / 'cpp_check'])
        run('cpp_check', [OUT / 'cpp_check'], 15)
        run('jni_build', flags + ['-fPIC', '-shared', '-Wl,--no-undefined',
            '-Wl,-soname,libsolum_jolt_physics.so', sources[0], archive, '-llog', '-landroid',
            '-o', OUT / 'libsolum_jolt_physics.so'])
        java = ROOT / 'apps/engine/src/main/java/com/solum/engine'
        java_sources = list((java / 'matter').glob('*.java')) + [java / 'physics' / name for name in (
            'SolumPhysicsSceneBridge.java', 'SolumJoltPhysicsBackend.java', 'SolumBuoyantBox.java',
            'SolumFluidPlane.java', 'SolumDeformablePanelSpec.java', 'SolumFractureSlabSpec.java')]
        java_sources += [ROOT / 'tools/physics_p2/SpatialQueriesDeviceCheck.java',
                         ROOT / 'tools/matter_deformation/FractureDeviceCheck.java']
        classes = OUT / 'classes'
        classes.mkdir(exist_ok=True)
        android = SDK / 'platforms/android-34/android.jar'
        run('java_build', ['javac', '-J-Xmx160m', '-source', '8', '-target', '8', '-proc:none',
            '-cp', android, '-d', classes, *java_sources])
        run('jar', ['jar', 'cf', OUT / 'check.jar', '-C', classes, '.'])
        run('dex', [SDK / 'build-tools/35.0.0/d8', '-JXmx160m', '--release', '--min-api', '26',
            '--lib', android, '--output', OUT / 'overlay.zip', OUT / 'check.jar'])
        env = os.environ.copy()
        env['CLASSPATH'] = str(OUT / 'overlay.zip')
        env['LD_LIBRARY_PATH'] = os.pathsep.join(map(str, (
            OUT, ROOT / 'apps/engine/src/main/jniLibs/arm64-v8a', '/system/lib64', '/vendor/lib64')))
        run('art_queries', ['/system/bin/app_process', '-Xmx128m', '/system/bin',
            'com.solum.engine.physics.SpatialQueriesDeviceCheck'], 30, env)
        regression = OUT / 'fracture_regression'
        regression.mkdir(exist_ok=True)
        run('art_fracture_regression', ['/system/bin/app_process', '-Xmx128m', '/system/bin',
            'com.solum.engine.physics.FractureDeviceCheck', regression], 60, env)
        sources += java_sources + [ROOT / 'apps/engine/src/main/cpp' / name for name in (
            'physics/SolumJoltFractureSlab.h', 'physics/SolumJoltDeformablePanel.h',
            'matter/SolumMatterCore.h', 'matter/SolumMatterFluid.h',
            'matter/SolumMatterFracture.h', 'matter/SolumMatterDeformation.h')]
        report.update(stage='PASS', source_sha256={str(p.relative_to(ROOT)):
            hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
            native_sha256=hashlib.sha256((OUT / 'libsolum_jolt_physics.so').read_bytes()).hexdigest())
    except Exception as error:
        report.update(stage='FAIL', REASON_CODE=type(error).__name__, INPUT_STATE='scoped_query_batch',
            EXPECTED='production_cpp_and_art_pass', ACTUAL=str(error),
            ACTION_TAKEN='KEEP_INSTALLED_APK_AND_PREVIOUS_PHYSICS_ARTIFACTS')
        raise
    finally:
        (OUT / 'receipt.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
