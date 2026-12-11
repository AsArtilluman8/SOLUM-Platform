#!/usr/bin/env python3
"""Actual C++ owner + live QML style inheritance; no Android or engine build."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/'tools/ui_qt_probe'
OUT=ROOT/'_work/ui_style_scopes'
OUT.mkdir(parents=True,exist_ok=True)
sources=[UI/p for p in ['UiPreferences.h','Theme.qml','ScopedTheme.qml','SolumButton.qml',
    'ValueField.qml','SolumSlider.qml','tests/styles.cpp','tests/styles.qml','check_style_scopes.py']]
before={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
env=dict(os.environ,PKG_CONFIG_LIBDIR='/data/data/com.termux/files/usr/lib/pkgconfig',
    QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic')
with tempfile.TemporaryDirectory(prefix='solum-ui-styles-') as temp:
    temp=Path(temp)
    subprocess.run(['/data/data/com.termux/files/usr/lib/qt6/moc',str(UI/'UiPreferences.h'),
        '-o',str(temp/'moc.cpp')],check=True,env=env,timeout=15)
    flags=shlex.split(subprocess.check_output(['pkg-config','--cflags','--libs','Qt6Quick','Qt6Qml'],env=env,text=True))
    compiled=subprocess.run(['clang++','-std=c++17','-O0','-fPIC','-I'+str(UI),str(UI/'tests/styles.cpp'),
        str(temp/'moc.cpp'),'-o',str(temp/'styles')]+flags,capture_output=True,text=True,timeout=60)
    (OUT/'compile.txt').write_text(compiled.stdout+compiled.stderr)
    if compiled.returncode:raise RuntimeError('STYLE_COMPILE_FAILED_SEE_COMPILE_TXT')
    run=subprocess.run([str(temp/'styles'),str(UI/'tests/styles.qml')],env=env,capture_output=True,text=True,timeout=15)
trace=run.stdout+run.stderr
(OUT/'trace.txt').write_text(trace[-20000:])
counts=[re.search(r'STYLE_'+kind+r'_CHECKS=(\d+) PASS',trace) for kind in ['CPP','QML']]
after={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
passed=run.returncode==0 and all(counts) and before==after and not any(x in trace for x in
    ['ReferenceError','TypeError','STYLE_QML_FAIL=','is not defined','Unable to assign'])
receipt=dict(owner='UiPreferences',status='PASS' if passed else 'FAIL',
    cpp_checks=int(counts[0][1]) if counts[0] else 0,qml_checks=int(counts[1][1]) if counts[1] else 0,
    source_sha256=before,source_unchanged=before==after,apk_build=False,
    evidence='ACTUAL_CPP_OWNER_LIVE_QML_BINDINGS',android_runtime='UNAVAILABLE')
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({k:receipt[k] for k in ['status','cpp_checks','qml_checks']}))
if not passed:raise RuntimeError('STYLE_CHECK_FAILED_SEE_TRACE')
