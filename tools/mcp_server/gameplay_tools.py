"""Offline gameplay authoring checks through the sole portable C++ runtime; not an APK bridge."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'
CACHE = ROOT / '_work/creator_core_checks/native_preview'


def run_receipt(reason, input_state, actual, action):
    # One bounded overwrite-only receipt; diagnostics must never break the checked operation.
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        receipt = dict(OWNER='GAMEPLAY_AUTHORING_HOST', REASON_CODE=reason,
            INPUT_STATE=input_state, EXPECTED='BOUNDED_CPP_AUTHORING_CHECK', ACTUAL=actual,
            ACTION_TAKEN=action, backend='OFFLINE_CPP_NO_WORLD', utc_unix_seconds=int(time.time()))
        with tempfile.NamedTemporaryFile(mode='w', dir=CACHE, prefix='receipt-', delete=False) as temporary:
            json.dump(receipt, temporary, sort_keys=True)
            name = temporary.name
        os.replace(name, CACHE / 'last_run.json')
    except OSError:
        pass


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def helper():
    """One bounded CHECK_FAST helper build, source/compiler/header-hash cache; no engine library."""
    compiler = shutil.which('clang++')
    if not compiler:
        raise ValueError('GAMEPLAY_HOST_COMPILER_UNAVAILABLE')
    sources = sorted((ROOT / 'apps/engine/src/main/cpp/creator').glob('*.h'))
    sources += [ROOT / 'tools/creator_core/gameplay_preview.cpp', Path(__file__).resolve()]
    sources += [ROOT / 'apps/engine/src/main/cpp/matter/SolumMatterCore.h']
    sources += sorted((INCLUDE / 'rapidjson').rglob('*.h'))
    if not (INCLUDE / 'rapidjson/document.h').is_file():
        raise ValueError('GAMEPLAY_EXISTING_RAPIDJSON_HEADERS_UNAVAILABLE')
    identity = dict(compiler=subprocess.check_output([compiler, '--version'], text=True, timeout=5),
                    flags='c++17 O0 Wall Wextra Werror isystem-rapidjson',
                    sources={str(p.relative_to(ROOT)): digest(p) for p in sources})
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / 'build.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        target, stamp = CACHE / ('host-' + key), CACHE / ('host-' + key + '.json')
        if target.is_file() and stamp.is_file() and stamp.stat().st_size < 128 * 1024:
            record = json.loads(stamp.read_text())
            if record.get('sha256') == digest(target) and record.get('inputs') == identity:
                return target
        battery = shutil.which('termux-battery-status')
        if battery:
            state = json.loads(subprocess.check_output([battery], text=True, timeout=10))
            if state.get('temperature', 100) >= 45:
                raise ValueError('GAMEPLAY_HELPER_BUILD_THERMAL_GUARD_45C')
        with tempfile.TemporaryDirectory(prefix='build-', dir=CACHE) as temporary:
            built = Path(temporary) / 'preview'
            result = subprocess.run([compiler, '-std=c++17', '-O0', '-Wall', '-Wextra', '-Werror',
                '-Wno-deprecated-declarations', '-isystem', str(INCLUDE),
                '-I' + str(ROOT / 'apps/engine/src/main/cpp/creator'),
                str(ROOT / 'tools/creator_core/gameplay_preview.cpp'), '-o', str(built)],
                capture_output=True, text=True, timeout=60)
            if result.returncode:
                (CACHE / 'last_build_error.txt').write_text(result.stderr[-12000:])
                raise ValueError('GAMEPLAY_HOST_HELPER_COMPILE_FAILED_SEE_LOCAL_RECEIPT')
            os.replace(built, target)
        record = dict(inputs=identity, sha256=digest(target), engine_build=False,
                      native_library_build=False, transient_authoring_helper=True)
        stamp.write_text(json.dumps(record, sort_keys=True))
        return target


def call(tool, arguments):
    dry = arguments.get('dry_run', True)
    input_state = 'REQUEST_NOT_ADMITTED'
    try:
        allowed = {'document', 'dry_run'}
        if tool == 'gameplay.preview':
            allowed |= {'instances', 'actions', 'observe'}
        elif tool != 'gameplay.validate':
            raise ValueError('GAMEPLAY_TOOL_UNKNOWN')
        if set(arguments) - allowed:
            raise ValueError('GAMEPLAY_UNKNOWN_ARGUMENTS')
        if not isinstance(dry, bool) or not isinstance(arguments.get('document'), dict):
            raise ValueError('GAMEPLAY_ARGUMENT_TYPES')
        payload = dict(operation=tool.split('.')[1], document=arguments['document'])
        if tool == 'gameplay.preview':
            for name, limit in [('instances', 8), ('actions', 64), ('observe', 8)]:
                value = arguments.get(name)
                if not isinstance(value, list) or len(value) > limit or any(not isinstance(v, dict) for v in value):
                    raise ValueError('GAMEPLAY_BATCH_ARGUMENT_' + name.upper())
                payload[name] = value
        encoded = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(',', ':')).encode()
        if len(encoded) > 1024 * 1024:
            raise ValueError('GAMEPLAY_REQUEST_BYTE_BUDGET')
        if dry:
            return dict(tool=tool, ok=True, dry_run=True, errors=[], result=dict(executed=False,
                semantics_verified=False, action='dry_run=false runs isolated C++ authoring helper; not APK'))
        input_state = 'tool=' + tool + ';request_sha256=' + hashlib.sha256(encoded).hexdigest()
        run_receipt('HOST_CHECK_STARTED_NOT_PASS', input_state, 'HELPER_PENDING',
                    'NEXT_RUN_MUST_NOT_TREAT_INCOMPLETE_RECEIPT_AS_PASS')
        executable = helper()
        input_state += ';helper_sha256=' + digest(executable)
        completed = subprocess.run([str(executable)], input=encoded, capture_output=True, timeout=15)
        if len(completed.stdout) > 256 * 1024 or len(completed.stderr) > 16384:
            raise ValueError('GAMEPLAY_RESPONSE_BYTE_BUDGET')
        if completed.returncode not in (0, 2):
            raise ValueError('GAMEPLAY_HOST_PROCESS_EXIT_' + str(completed.returncode))
        result = json.loads(completed.stdout)
        if not isinstance(result, dict) or type(result.get('accepted')) is not bool:
            raise ValueError('GAMEPLAY_RESPONSE_PROTOCOL')
        run_receipt('HOST_CHECK_ACCEPTED' if result['accepted'] else 'HOST_CHECK_REJECTED',
                    input_state, 'exit=' + str(completed.returncode) + ';accepted=' + str(result['accepted']),
                    'KEEP_DOCUMENT_NO_ENGINE_MUTATION')
        return dict(tool=tool, ok=completed.returncode == 0 and result['accepted'],
                    dry_run=False, result=result, errors=[] if result['accepted'] else ['GAMEPLAY_CHECK_REJECTED'])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if dry is False:
            run_receipt(str(error)[:180], input_state, type(error).__name__,
                        'KEEP_DOCUMENT_NO_AUTOMATIC_RETRY_INSPECT_LOCAL_RECEIPT')
        return dict(tool=tool, ok=False, dry_run=dry, errors=[type(error).__name__], result=dict(
            OWNER='GAMEPLAY_AUTHORING_HOST', REASON_CODE=str(error)[:180],
            INPUT_STATE='BOUNDED_SOURCE_DOCUMENT', EXPECTED='EXISTING_NATIVE_CORE_HELPER',
            ACTUAL='NOT_CONFIRMED', ACTION_TAKEN='KEEP_DOCUMENT_NO_ENGINE_MUTATION'))
