#!/usr/bin/env python3
"""CHECK_FAST: execute the actual portable gameplay core in one isolated host harness."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'
HEADERS = list((ROOT / 'apps/engine/src/main/cpp/creator').glob('*.h'))
SOURCES = HEADERS + [Path(__file__).resolve(), ROOT / 'tools/creator_core/gameplay_host_test.cpp',
                     ROOT / 'apps/engine/src/main/cpp/matter/SolumMatterCore.h']
before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
output = ROOT / '_work/creator_core_checks/gameplay'
output.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='solum-gameplay-check-') as temporary:
    binary = Path(temporary) / 'gameplay-test'
    subprocess.run([shutil.which('clang++') or 'clang++', '-std=c++17', '-O0', '-Wall', '-Wextra',
                    '-Werror', '-Wno-deprecated-declarations', '-isystem', str(INCLUDE),
                    '-I' + str(ROOT / 'apps/engine/src/main/cpp/creator'),
                    str(ROOT / 'tools/creator_core/gameplay_host_test.cpp'), '-o', str(binary)],
                   check=True, timeout=60)
    result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=15)
    (output / 'stdout.txt').write_text(result.stdout)
    (output / 'stderr.txt').write_text(result.stderr)
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
    matched = re.search(r'GAMEPLAY_CORE_CHECKS=(\d+) PASS', result.stdout)
    receipt = dict(owner='GameplayRuntime', status='PASS' if result.returncode == 0 and matched
                   and before == after else 'FAIL', checks=int(matched[1]) if matched else 0,
                   source_sha256=before, source_unchanged=before == after,
                   evidence='ACTUAL_CPP_HEADERS_HOST_EXECUTION',
                   app_build=False, native_library_build=False, android_linkage='UNAVAILABLE_NOT_BUILT',
                   world_binding='NOT_IMPLEMENTED', transient_host_harness=True,
                   third_party_header_profile=str(INCLUDE.relative_to(ROOT)))
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(result.stdout, end='')
    if receipt['status'] != 'PASS':
        raise RuntimeError('GAMEPLAY_HOST_FAILED: ' + result.stderr[-1000:])
