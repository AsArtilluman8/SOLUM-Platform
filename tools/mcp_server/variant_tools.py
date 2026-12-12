"""Offline native variant candidates; no project path, transport or second model."""
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CREATOR = ROOT / 'apps/engine/src/main/cpp/creator'
HOST = ROOT / 'tools/creator_core/variant_host.cpp'
BYTE_BUDGET = 512 * 1024


@lru_cache(maxsize=1)
def helper():
    # Keep one executable per server process, with no shared writable binary cache.
    work = ROOT / '_work'
    work.mkdir(exist_ok=True)
    directory = tempfile.TemporaryDirectory(prefix='variant-host-', dir=work)
    target = Path(directory.name) / 'variant-host'
    try:
        build = subprocess.run(['c++', '-std=c++17', '-O0', '-Wall', '-Wextra', '-Werror',
                                '-I', str(CREATOR), str(HOST), '-o', str(target)],
                               capture_output=True, timeout=60)
        if build.returncode:
            raise ValueError('VARIANT_HOST_BUILD_FAILED (requires C++17 and RapidJSON headers)')
    except BaseException:
        directory.cleanup()
        raise
    return directory, target


def call(tool, args):
    dry = args['dry_run']
    def result(ok, payload=None, errors=()):
        return dict(ok=ok, tool=tool, dry_run=dry, result=payload, errors=list(errors))
    try:
        operation = tool.split('.')[1]
        native_args = {key: value for key, value in args.items() if key != 'dry_run'}
        if operation == 'create':
            keys = native_args.keys()
            if ('parent' in keys and {'graph', 'parameters'} & keys or
                    'parent' not in keys and not {'graph', 'parameters'} <= keys):
                raise ValueError('VARIANT_CREATE_SHAPE')
            native_args.setdefault('document', None)
        raw = json.dumps(dict(operation=operation, arguments=native_args),
                         ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        if len(raw) > BYTE_BUDGET:
            raise ValueError('VARIANT_REQUEST_BUDGET')
        if dry:
            return result(True, dict(executed=False, semantics_verified=False))
        _, target = helper()
        response = subprocess.run([str(target)], input=raw, capture_output=True, timeout=10)
        if response.returncode:
            reason = response.stderr.decode('ascii', errors='replace').strip()
            return result(False, errors=[reason if reason.isidentifier() and len(reason) <= 128 else 'VARIANT_NATIVE_FAILED'])
        return result(True, json.loads(response.stdout))
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        return result(False, errors=[str(exc) if str(exc).startswith('VARIANT_') else 'VARIANT_HOST_REQUEST_FAILED'])
