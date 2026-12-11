#!/usr/bin/env python3
"""Stage upstream Qt deployment for the ONE existing engine APK. No APK install/SDK edits."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '_work/qt_editor_engine_package'
BUILD = ROOT / '_work/ui_android_cmake_preflight/v3'
TOOLS = ROOT / '_work/toolchains/qt_android_6.11.1/host_tools'
NDK = Path('/data/data/com.termux/files/home/android-sdk/ndk/25.1.8937393')
STL = ROOT / 'apps/engine/src/main/jniLibs/arm64-v8a/libc++_shared.so'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def link(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() and dest.resolve() == source.resolve():
        return
    if dest.exists() or dest.is_symlink():
        raise RuntimeError('QT_STAGE_TARGET_EXISTS:' + str(dest.relative_to(BASE)))
    dest.symlink_to(source.resolve())


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    receipt = dict(owner='QT_ENGINE_PACKAGE', status='STARTED_NOT_READY',
        apk_package='com.solum.engine', separate_test_apk=False, apk_install=False,
        source_sdk_modified=False, stl_owner='APP_JNILIBS_EXISTING_NDK28', checks=[])
    try:
        if shutil.disk_usage(BASE).free < 1024 * 1024 * 1024 + 64 * 1024 * 1024:
            raise RuntimeError('QT_STAGE_KEEP_1GIB_RESERVE')
        preflight=json.loads((ROOT / '_work/ui_android_host_preflight/receipt.json').read_text())
        if preflight.get('status')!='PASS':
            raise RuntimeError('QT_NATIVE_PREFLIGHT_NOT_PASS_REBUILD_FIRST')
        for path,digest in preflight['source_sha256'].items():
            source=ROOT/path
            if not source.resolve().is_relative_to(ROOT.resolve()) or sha(source)!=digest:
                raise RuntimeError('QT_PREFLIGHT_SOURCE_STALE:'+path)
        receipt['source_sha256']=preflight['source_sha256']
        input_path = BUILD / 'android-solum_editor_probe-deployment-settings.json'
        profile = json.loads(input_path.read_text())
        # Deployment-only view; CMake must keep using the real NDK, not this view.
        ndk_view = BASE / 'deployment_ndk'
        link(NDK / 'source.properties', ndk_view / 'source.properties')
        for name in ('llvm-readobj', 'llvm-strip'):
            actual = shutil.which(name)
            if not actual:
                raise RuntimeError('QT_STAGE_HOST_TOOL_UNAVAILABLE:' + name)
            link(Path(actual), ndk_view / 'toolchains/llvm/prebuilt/termux/bin' / name)
        link(STL, BASE / 'stl/aarch64-linux-android/libc++_shared.so')
        stage = BASE / 'stage'
        binary = BUILD / 'libsolum_editor_probe_arm64-v8a.so'
        link(binary, stage / 'libs/arm64-v8a' / binary.name)
        profile['ndk'] = str(ndk_view)
        profile['ndk-host'] = 'termux'
        profile['stdcpp-path'] = str(BASE / 'stl')
        profile['android-create-symlinks-only'] = True
        # No remote networking or QML debugging in this local UI; retain platform/image plugins.
        plugins = profile.get('android-deploy-plugins', '').split(';')
        profile['android-deploy-plugins'] = ';'.join(p for p in plugins if any(
            '/plugins/' + category + '/' in p for category in ('platforms', 'imageformats', 'iconengines')))
        generated = BASE / 'deployment.json'
        generated.write_text(json.dumps(profile, indent=2) + '\n')
        receipt.update(source_profile_sha256=sha(input_path), deployed_profile_sha256=sha(generated),
                       binary_sha256=sha(binary), stl_sha256=sha(STL))
        command = [str(TOOLS / 'androiddeployqt'), '--input', str(generated), '--output', str(stage),
                   '--aux-mode', '--android-platform', 'android-36', '--verbose']
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True, timeout=90)
        (BASE / 'deploy.txt').write_text((result.stdout + result.stderr)[-100000:])
        receipt.update(exit=result.returncode, seconds=round(time.monotonic() - started, 2), command=command)
        if result.returncode:
            raise RuntimeError('QT_DEPLOY_REJECTED_SEE_DEPLOY_TXT')
        packaged_stl = stage / 'libs/arm64-v8a/libc++_shared.so'
        if not packaged_stl.is_file() or sha(packaged_stl) != sha(STL):
            raise RuntimeError('QT_STAGE_STL_OWNER_MISMATCH')
        for name in ('Qt6Android.jar', 'Qt6AndroidQuick.jar'):
            if not (stage / 'libs' / name).is_file():
                raise RuntimeError('QT_STAGE_JAR_MISSING:' + name)
        for library in (stage / 'libs/arm64-v8a').glob('*.so'):
            if library.name != 'libc++_shared.so':
                link(library.resolve(),BASE / 'native/arm64-v8a' / library.name)
        receipt['package_sha256']={str(path.relative_to(BASE)):sha(path)
            for directory in [BASE/'native',stage/'libs',stage/'assets',stage/'res']
            for path in directory.rglob('*') if path.is_file()}
        receipt.update(status='PASS_STAGING_NOT_APK_RUNTIME',
            native_libraries=len(list((stage / 'libs/arm64-v8a').glob('*.so'))),
            libs_xml=(stage / 'res/values/libs.xml').is_file(), free_bytes_after=shutil.disk_usage(BASE).free)
    except Exception as error:
        receipt.update(status='FAIL', reason=str(error)[:300],
            action='KEEP_ENGINE_APK_SDK_STL_UNCHANGED_NO_BLIND_RETRY')
        raise
    finally:
        (BASE / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({k: receipt[k] for k in ('status', 'native_libraries', 'libs_xml', 'free_bytes_after')}))


if __name__ == '__main__':
    main()
