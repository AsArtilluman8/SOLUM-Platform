#!/usr/bin/env python3
"""Actual C++ manifest/Qt atomic IO; scene participant fault-injected, not world open."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'tools/ui_qt_probe'
OUT = ROOT / '_work/ui_project_store'
OUT.mkdir(parents=True, exist_ok=True)
sources = [Path(__file__).resolve(), UI / 'tests/project_store.cpp', UI / 'UiProjectStore.h']
sources += list((ROOT / 'apps/engine/src/main/cpp/creator').glob('*.h'))
def hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
before = hashes()
env = dict(os.environ, PKG_CONFIG_LIBDIR='/data/data/com.termux/files/usr/lib/pkgconfig')
flags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', '--libs', 'Qt6Core'], env=env, text=True))
with tempfile.TemporaryDirectory(prefix='solum-project-store-') as temporary:
    binary = Path(temporary) / 'project-store'
    build = subprocess.run(['clang++', '-std=c++17', '-O0', '-Wall', '-Wextra', '-Werror',
        '-Wno-deprecated-declarations', '-isystem', str(ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'),
        str(UI / 'tests/project_store.cpp'), '-o', str(binary), *flags], env=env, capture_output=True, text=True, timeout=90)
    (OUT / 'compile.txt').write_text(build.stdout + build.stderr)
    if build.returncode:
        raise RuntimeError('PROJECT_STORE_BUILD_FAILED_SEE_COMPILE')
    run = subprocess.run([str(binary)], env=env, capture_output=True, text=True, timeout=20)
    (OUT / 'trace.txt').write_text(run.stdout + run.stderr)
matched = re.search(r'PROJECT_STORE_CHECKS=(\d+) PASS', run.stdout)
receipt = dict(owner='UiProjectStore', status='PASS' if run.returncode == 0 and matched and before == hashes() else 'FAIL',
    checks=int(matched[1]) if matched else 0, source_sha256=before, source_unchanged=before == hashes(),
    evidence='ACTUAL_CPP_QT_ATOMIC_FILE_IO_AND_NATIVE_BLUEPRINT_CODEC',
    scene_participant='FAULT_INJECTION_ONLY_NOT_REAL_SCENE_OWNER', project_ui='NOT_CONNECTED',
    android_bridge='NOT_CONNECTED', apk_build=False)
(OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({k: receipt[k] for k in ('status', 'checks', 'evidence')}))
if receipt['status'] != 'PASS':
    raise RuntimeError('PROJECT_STORE_FAILED_SEE_TRACE')
