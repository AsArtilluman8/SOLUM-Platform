#!/usr/bin/env python3
"""Bounded actual Qt presentation check. No engine/APK/native build or data-owner claim."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SOURCES = [Path(__file__).resolve(), ROOT / 'tools/ui_qt_probe/DataDocumentList.qml',
           ROOT / 'tools/ui_qt_probe/tests/data_documents.qml']
before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
out = ROOT / '_work/ui_data_document_scaffold'
out.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
result = subprocess.run(['/data/data/com.termux/files/usr/lib/qt6/bin/qml', str(SOURCES[-1])],
                        env=env, capture_output=True, text=True, timeout=20)
trace = result.stdout + result.stderr
(out / 'trace.txt').write_text(trace[-20000:])
match = re.search(r'DATA_DOCUMENT_CHECKS=(\d+) PASS', trace)
after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
passed = result.returncode == 0 and match and before == after and not any(
    word in trace for word in ('ReferenceError', 'TypeError', 'DATA_DOCUMENT_FAIL='))
receipt = dict(owner='UI_DATA_DOCUMENT_PRESENTATION', status='PASS' if passed else 'FAIL',
    checks=int(match[1]) if match else 0, source_sha256=before, source_unchanged=before == after,
    evidence='ACTUAL_QML_OFFSCREEN_SOFTWARE', apk_build=False, native_library_build=False,
    android_runtime='UNAVAILABLE', visual_acceptance='NOT_REQUESTED_SCAFFOLD_ONLY',
    persistence='NOT_IMPLEMENTED', backend_editing='NOT_CONNECTED',
    performance='NO_TARGET_RAM_OR_FPS_CLAIM')
(out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(receipt['status'], receipt['checks'])
if not passed:
    raise RuntimeError('DATA_DOCUMENT_CHECK_FAILED_SEE_TRACE')
