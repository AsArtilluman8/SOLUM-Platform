#!/usr/bin/env python3
"""Build ONE upstream Qt host utility, not Android/engine libraries or APK; no SDK install."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '_work/toolchains/qt_android_6.11.1/host_tools'
UPSTREAM = 'https://raw.githubusercontent.com/qt/qtbase/v6.11.1/'
SOURCES = {'src/tools/androiddeployqt/main.cpp': 'src/main.cpp',
           'src/tools/shared/depfile_shared.h': 'src/depfile_shared.h',
           'src/tools/shared/shellquote_shared.h': 'src/shellquote_shared.h',
           'src/tools/androiddeployqt/CMakeLists.txt': 'upstream_CMakeLists.txt',
           'LICENSES/GPL-3.0-only.txt': 'licenses/GPL-3.0-only.txt',
           'LICENSES/Qt-GPL-exception-1.0.txt': 'licenses/Qt-GPL-exception-1.0.txt'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    record = dict(owner='QT_ANDROIDDEPLOYQT_HOST_TOOL', status='STARTED_NOT_READY',
        version='6.11.1', sources=[], apk_build=False, android_library_build=False,
        existing_qt_modified=False, vendor_semantics_modified=False)
    receipt = BASE / 'receipt.json'
    try:
        previous = json.loads(receipt.read_text()) if receipt.is_file() else {}
        cached = {item['path']: item for item in previous.get('sources', [])}
        battery = shutil.which('termux-battery-status')
        if battery:
            state = json.loads(subprocess.check_output([battery], text=True, timeout=10))
            record['temperature_before_c'] = state['temperature']
            if state['temperature'] >= 45:
                raise RuntimeError('HOST_TOOL_THERMAL_GUARD_45C')
        if shutil.disk_usage(BASE).free < 1024 * 1024 * 1024 + 32 * 1024 * 1024:
            raise RuntimeError('HOST_TOOL_DISK_RESERVE')
        for remote, local in SOURCES.items():
            path = BASE / local
            old = cached.get(local)
            if old and old['url'] == UPSTREAM + remote and path.is_file() and sha(path) == old['sha256']:
                record['sources'].append(old)
                continue
            with urllib.request.urlopen(UPSTREAM + remote, timeout=25) as response:
                if not response.url.startswith('https://'):
                    raise RuntimeError('HOST_TOOL_INSECURE_REDIRECT')
                data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise RuntimeError('HOST_TOOL_SOURCE_BUDGET')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            record['sources'].append(dict(url=UPSTREAM + remote, path=local,
                bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        pkg_env = dict(os.environ, PKG_CONFIG_LIBDIR='/data/data/com.termux/files/usr/lib/pkgconfig')
        qt_version = subprocess.check_output(['pkg-config', '--modversion', 'Qt6Core'],
                                            env=pkg_env, text=True).strip()
        if qt_version != '6.11.1':
            raise RuntimeError('HOST_TOOL_QT_VERSION_MISMATCH')
        binary = BASE / 'androiddeployqt'
        flags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', '--libs', 'Qt6Core'],
                                                  env=pkg_env, text=True))
        compiler = shutil.which('clang++')
        command = [compiler, '-std=c++17', '-O1', '-fPIC', '-I' + str(BASE / 'src'),
            '-DQT_NO_CAST_FROM_ASCII', '-DQT_NO_CAST_TO_ASCII', '-DQT_NO_FOREACH',
            '-DQT_NO_QPAIR', '-DQT_NO_URL_CAST_FROM_STRING', str(BASE / 'src/main.cpp'),
            '-o', str(binary)] + flags
        record['compiler'] = subprocess.check_output([compiler, '--version'], text=True).splitlines()[0]
        result = subprocess.run(command, capture_output=True, text=True, timeout=90)
        (BASE / 'build.txt').write_text((result.stdout + result.stderr)[-20000:])
        if result.returncode:
            raise RuntimeError('HOST_TOOL_COMPILE_REJECTED_SEE_BUILD_TXT')
        with tempfile.TemporaryDirectory(prefix='help-', dir=BASE) as help_directory:
            result = subprocess.run([str(binary), '--output', help_directory, '--help'],
                                    capture_output=True, text=True, timeout=15)
        trace = result.stdout + result.stderr
        (BASE / 'help.txt').write_text(trace[:20000])
        # Upstream main() deliberately returns SyntaxErrorOrHelpRequested=1 for help.
        # A nonexistent output path would be a different error: don't accept that as a clean check.
        if result.returncode != 1 or 'Syntax: androiddeployqt' not in trace or '--input' not in trace \
                or 'Invalid output directory' in trace:
            raise RuntimeError('HOST_TOOL_HELP_PROTOCOL')
        record.update(status='PASS_HOST_TOOL_ONLY', binary_sha256=sha(binary),
            binary_bytes=binary.stat().st_size, help_exit=result.returncode,
            command=command, packaging='NOT_EXECUTED', runtime='UNAVAILABLE_NOT_PACKAGED')
    except Exception as error:
        record.update(status='FAIL', OWNER='QtHostTools', REASON_CODE=str(error)[:200],
            INPUT_STATE='SAME_VERSION_UPSTREAM_SOURCE_EXISTING_TERMUX_QT',
            EXPECTED='SMALL_VERIFIED_HOST_DEPLOYMENT_TOOL', ACTUAL='UNAVAILABLE',
            ACTION_TAKEN='KEEP_APP_QT_NDK_UNCHANGED_NO_AUTOMATIC_RETRY')
        raise
    finally:
        receipt.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({k: record[k] for k in ('status', 'binary_bytes', 'packaging')}))


if __name__ == '__main__':
    main()
