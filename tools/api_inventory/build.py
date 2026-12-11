#!/usr/bin/env python3
"""Serial source declaration inventory. Does not build/install/execute the engine."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import resource
import sys

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '_work/engine_api_inventory'
sys.path.insert(0, str(ROOT / 'tools/mcp_server'))
from engine_source_inventory import (JAVA_ROOT, CPP_ROOT, EXPLICIT_NATIVE, EXPLICIT_AUTHORING, LANGUAGE,
                                     EXTRACTORS, sha, source_paths, domain, role, content_digest)


def atomic_json(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n')
    os.replace(temp, path)


def cpp_reuse_candidates(previous, manifest, profile, file_profiles, compiler_unchanged, scanner_sha):
    """Reuse only with the SAME complete owned C++ source set/hashes and global parse profile.

    A failed file or changed per-file profile should not invalidate unrelated successful files.
    Any owned C++ source/header change invalidates all until real include-dependency tracking exists.
    External SDK/header freshness retains the explicitly documented existing limitation.
    """
    current = {p: e for p, e in manifest.items() if e['language'] == 'CPP'}
    old = {p: e for p, e in previous.get('manifest', {}).items() if e['language'] == 'CPP'}
    config = previous.get('config', {})
    if not (compiler_unchanged and set(current) == set(old) and config.get('cpp') == profile
            and previous.get('extractor_sha256', {}).get('CppApiScan.cpp') == scanner_sha
            and all(old[p].get('sha256') == e['sha256'] for p, e in current.items())):
        return set()
    return {p for p in current if old[p].get('status') == 'AST_PARSED'
            and config.get('cpp_per_file', {}).get(p) == file_profiles.get(p)}


def markdown(out, inventory):
    pages = out / 'by_subsystem'
    pages.mkdir(exist_ok=True)
    lookup = {row['id']: row for row in inventory['functions']}
    header = ('# Объявления API SOLUM\n\nGeneration: `' + inventory['generation'] + '`\n\n'
        'Это объявления исходников, не доказательство готовности или доступности MCP/Blueprint. '
        'Сначала читать tools/mcp_server/ENGINE_API_INDEX.md. После изменения исходников '
        'использовать hash-checked engine.api_search или обновить каталог.\n\n')
    overview = header
    for subsystem in sorted(inventory['counts']['by_subsystem']):
        rows = [row for row in inventory['functions'] if row['subsystem'] == subsystem]
        overview += f'- [{subsystem}](by_subsystem/{subsystem}.md): {len(rows)} объявлений\n'
        text = header + '## ' + subsystem + '\n\n'
        previous_owner = None
        for row in rows:
            identity = (row['path'], row['owner'])
            if identity != previous_owner:
                text += '\n### ' + row['owner'] + '\n\n`' + row['path'] + '`\n\n'
                if row.get('owner_doc'):
                    text += '> ' + ' '.join(row['owner_doc'].split())[:400] + '\n\n'
                previous_owner = identity
            signature = row['signature'].replace('`', "'")[:1400]
            text += f"- [{row['line']}]({ROOT / row['path']}:{row['line']}) `{signature}` " \
                f"— {row['visibility']}; {row['language']}; {row['source_role']}; {row['parse_status']}\n"
            if row.get('doc'):
                text += '  > ' + ' '.join(row['doc'].split())[:400] + '\n'
        (pages / (subsystem + '.md')).write_text(text)
    (out / 'README.md').write_text(overview)
    review = header + '## Совпавшие Java AST тела — кандидаты на ручной разбор\n\n'
    review += 'Не доказательство лишнего кода: контекст, overrides и boilerplate могут различаться. Ничего автоматически не удаляется.\n\n'
    for number, ids in enumerate(inventory['identical_java_body_candidates'],1):
        review += f'### Группа {number}\n\n'
        for identity in ids:
            row = lookup[identity]
            review += f"- [{row['owner']}#{row['name']}]({ROOT / row['path']}:{row['line']})\n"
    (out / 'REVIEW_CANDIDATES.md').write_text(review)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', action='store_true', help='Only one real Java and C++ façade')
    args = parser.parse_args()
    out = BASE / ('probe' if args.probe else 'current')
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    receipt = dict(OWNER='ENGINE_API_INVENTORY', stage='STARTED', mode='DECLARATIONS_ONLY',
                   engine_build=False, runtime_proof=False, source_mutation=False)

    def run(command, timeout=90, stdout=None):
        result = subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=timeout)
        if stdout is not None:
            stdout.write_text(result.stdout)
        if result.returncode:
            raise RuntimeError('EXTRACTOR_EXIT_' + str(result.returncode) + ':' + result.stderr[-1500:])
        return result.stdout

    try:
        # Parsing is CPU/memory bounded, serial; no Jolt/Filament/Gradle rebuild.
        temperature = json.loads(subprocess.check_output(['termux-battery-status'], text=True, timeout=10))['temperature']
        receipt['temperature_before_c'] = temperature
        if temperature >= 45:
            raise RuntimeError('THERMAL_GUARD')
        helpers = BASE / 'tools'
        helpers.mkdir(exist_ok=True)
        tool_identity = {name: run([name, flag]).splitlines()[0] for name,flag in
                         (('javac', '-version'), ('clang++', '--version'))}
        expected_stamp = dict(source={name: sha(ROOT / 'tools/api_inventory' / name)
            for name in ('JavaApiScan.java', 'CppApiScan.cpp')}, compilers=tool_identity)
        stamp_file = helpers / 'build_stamp.json'
        cached = json.loads(stamp_file.read_text()) if stamp_file.is_file() else {}
        artifacts = [helpers / 'cpp_scan', helpers / 'JavaApiScan.class', helpers / 'JavaApiScan$1.class']
        reuse = cached.get('inputs') == expected_stamp and all(path.is_file() and
            cached.get('artifacts', {}).get(path.name) == sha(path) for path in artifacts)
        if not reuse:
            run(['javac', '-J-Xmx128m', '-d', helpers, ROOT / 'tools/api_inventory/JavaApiScan.java'])
            run(['clang++', '-std=c++17', '-O1', '-Wall', '-Wextra', '-Werror',
                 ROOT / 'tools/api_inventory/CppApiScan.cpp', '-lclang', '-o', helpers / 'cpp_scan'])
            atomic_json(stamp_file, dict(inputs=expected_stamp,
                artifacts={path.name: sha(path) for path in artifacts}))
        receipt['extractor_build_reused'] = reuse
        files = source_paths(ROOT)
        for required in EXPLICIT_NATIVE + EXPLICIT_AUTHORING:
            if not (ROOT / required).is_file():
                raise RuntimeError('EXPLICIT_ADAPTER_SOURCE_MISSING:' + required)
        if args.probe:
            files = [JAVA_ROOT + '/render/RenderControlApi.java',
                     CPP_ROOT + '/physics/SolumJoltSpatialQueries.h']
        manifest = {}
        for relative in files:
            path = ROOT / relative
            if path.stat().st_size > 8 * 1024 * 1024:
                raise RuntimeError('SOURCE_SIZE_BUDGET:' + relative)
            manifest[relative] = dict(sha256=sha(path), language=LANGUAGE[path.suffix])
        java = [path for path in files if manifest[path]['language'] == 'JAVA']
        (out / 'java_files.txt').write_text('\n'.join(java) + '\n')
        rows = []
        previous_path = out / 'inventory.json'
        previous = json.loads(previous_path.read_text()) if previous_path.is_file() else {}
        if previous and previous.get('inventory_sha256') != content_digest(previous):
            previous = {}
            receipt['cache_rejected'] = 'INVENTORY_HASH_MISMATCH'
        same_compiler = previous.get('config', {}).get('compiler_identity', tool_identity) == tool_identity
        reuse_java = bool(java) and same_compiler and previous.get('extractor_sha256', {}).get('JavaApiScan.java') == sha(
            ROOT / 'tools/api_inventory/JavaApiScan.java') and all(
                previous.get('manifest', {}).get(path, {}).get('sha256') == manifest[path]['sha256']
                and previous['manifest'][path]['status'] == 'AST_PARSED' for path in java)
        receipt['java_parse_reused'] = reuse_java
        if java:
            java_started = time.monotonic()
            if reuse_java:
                rows += [dict(row, kind='function') for row in previous['functions'] if row['path'] in java]
                rows += [dict(kind='file', path=path, status='AST_PARSED', errors='') for path in java]
            else:
                run(['java', '-Xmx192m', '-cp', helpers, 'JavaApiScan', ROOT,
                     out / 'java_files.txt', out / 'java.jsonl'], timeout=180)
                rows += [json.loads(line) for line in (out / 'java.jsonl').read_text().splitlines()]
            receipt['java_seconds'] = round(time.monotonic() - java_started, 3)
        clang_resource = run(['clang++', '-print-resource-dir']).strip()
        filament = ROOT / '_work/filament_v1714_patchcheck'
        cpp_args = ['-x', 'c++', '-std=c++17', '-DNDEBUG', '-DJPH_OBJECT_STREAM', '-fparse-all-comments',
                    '-I' + str(ROOT / '_work/jolt_p1_source'), '-resource-dir', clang_resource]
        cpp_args += ['-I' + str(filament / folder) for folder in (
            'filament/include', 'filament/src', 'filament/backend/include', 'filament/backend/src',
            'libs/math/include', 'libs/utils/include', 'libs/filabridge/include', 'libs/filaflat/include',
            'libs/ibl/include', 'libs/geometry/include', 'libs/bluevk/include', 'libs/filagui/include',
            'third_party/robin-map/include', 'third_party/libassimp/contrib/rapidjson/include', 'third_party/imgui')
            if (filament / folder).is_dir()]
        per_file_args = {path: (['-include', 'Jolt/Jolt.h'] if '/physics/SolumJolt' in path else [])
            + (['-std=c++20'] if path.endswith('SolumVfxStudioUi.cpp') else [])
            + (['-I' + str(ROOT / 'apps/engine/src/main/cpp/creator')]
               if path == 'tools/creator_core/gameplay_preview.cpp' else [])
            for path in files if manifest[path]['language'] == 'CPP'}
        cpp_files = list(per_file_args)
        reused_cpp = cpp_reuse_candidates(previous, manifest, cpp_args, per_file_args, same_compiler,
            sha(ROOT / 'tools/api_inventory/CppApiScan.cpp'))
        receipt['cpp_parse_reused'] = bool(cpp_files) and len(reused_cpp) == len(cpp_files)
        receipt['cpp_reused_files'] = len(reused_cpp)
        receipt['cpp_reparsed_files'] = len(cpp_files) - len(reused_cpp)
        cpp_started = time.monotonic()
        with (out / 'cpp.jsonl').open('w') as log:
            for relative in files:
                if manifest[relative]['language'] != 'CPP':
                    continue
                if relative in reused_cpp:
                    rows += [dict(row, kind='function') for row in previous['functions'] if row['path'] == relative]
                    rows.append(dict(kind='file', path=relative, status='AST_PARSED', errors=''))
                    continue
                try:
                    extra = per_file_args[relative]
                    output = run([helpers / 'cpp_scan', ROOT / relative, relative, *cpp_args, *extra], timeout=30)
                    parsed = [json.loads(line) for line in output.splitlines()]
                    rows += parsed
                    log.write(output)
                    log.flush()
                except (RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
                    # One bad chain never hides other independent files. Explicit failure remains.
                    row = dict(kind='file', path=relative, status='EXTRACTION_FAILED', errors=str(error)[:1000])
                    rows.append(row)
                    log.write(json.dumps(row) + '\n')
        receipt['cpp_seconds'] = round(time.monotonic() - cpp_started, 3)
        status = {}
        functions = []
        for row in rows:
            if row['kind'] == 'file':
                if row['path'] in status:
                    raise RuntimeError('DUPLICATE_FILE_STATUS:' + row['path'])
                status[row['path']] = {key: row[key] for key in ('status', 'errors')}
            else:
                row.pop('kind')
                row['signature'] = ' '.join(row['signature'].split())
                row.update(language=manifest[row['path']]['language'], subsystem=domain(row['path']),
                    source_role=role(row['path']), review_status='UNREVIEWED_DECLARATION',
                    binding_status='NOT_INFERRED_FROM_SOURCE_DECLARATION')
                row['id'] = hashlib.sha256((row['path'] + ':' + str(row['line']) + ':'
                    + row['symbol_key']).encode()).hexdigest()[:24]
                functions.append(row)
        if set(status) != set(files):
            raise RuntimeError('SOURCE_FILE_COVERAGE_MISMATCH')
        for relative in files:
            if sha(ROOT / relative) != manifest[relative]['sha256']:
                raise RuntimeError('SOURCE_CHANGED_DURING_SCAN:' + relative)
            manifest[relative].update(status[relative], subsystem=domain(relative), source_role=role(relative))
        functions.sort(key=lambda row: (row['path'], row['line'], row['symbol_key']))
        ids = [row['id'] for row in functions]
        if len(set(ids)) != len(ids):
            raise RuntimeError('DECLARATION_ID_COLLISION')
        for row in functions:
            row['parse_status'] = manifest[row['path']]['status']
        config = dict(java='JavacTask.parse -proc:none; no type resolution',
            compiler_identity=tool_identity,
            cpp=cpp_args, cpp_per_file=per_file_args, cpp_bodies='SKIPPED',
            cpp_profile='CURRENT_TOOLCHAIN_SINGLE_PREPROCESSOR_PROFILE',
            excluded=['third_party implementation', 'generated/default/implicit methods', 'Kotlin/HTML/scripts',
                      'GLSL/material shader assets (including SolumVfxVertexProjection.comp)',
                      'inactive C++ preprocessor branches', 'C++ named local classes in skipped bodies'],
            source_roots=[JAVA_ROOT, CPP_ROOT], explicit_native=list(EXPLICIT_NATIVE),
            explicit_authoring=list(EXPLICIT_AUTHORING))
        source_hash = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        extractor_hash = {name: sha(ROOT / relative) for name, relative in EXTRACTORS.items()}
        declarations_hash = hashlib.sha256(json.dumps(functions, sort_keys=True,
            ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        generation = hashlib.sha256(json.dumps([source_hash, extractor_hash, config, declarations_hash], sort_keys=True).encode()).hexdigest()
        collisions = defaultdict(list)
        for row in functions:
            if row.get('body_sha256'):
                collisions[row['body_sha256']].append(row['id'])
        duplicates = [value for value in collisions.values() if len(value) > 1]
        counts = dict(files=len(files), parsed_files=sum(row['status'] == 'AST_PARSED' for row in manifest.values()),
            declarations=len(functions), by_language=dict(Counter(row['language'] for row in functions)),
            by_subsystem=dict(Counter(row['subsystem'] for row in functions)),
            by_visibility=dict(Counter(row['visibility'] for row in functions)),
            with_method_comment=sum(bool(row.get('doc')) for row in functions),
            public_owner_declarations=sum(row['owner_public'] for row in functions),
            unreviewed=len(functions), identical_java_body_candidates=len(duplicates))
        inventory = dict(schema='solum.engine.source-inventory/v1', generation=generation,
            manifest=manifest, config=config, extractor_sha256=extractor_hash, counts=counts,
            functions=functions, identical_java_body_candidates=duplicates,
            limitations=['AST parsed != compiled/connected/tested/runtime-ready.',
                         'Same function body can be legitimate boilerplate; no automatic deletion.',
                         'Source status and runtime implementation status are separate.'])
        inventory['inventory_sha256'] = content_digest(inventory)
        atomic_json(out / 'inventory.json', inventory)
        markdown(out, inventory)
        receipt.update(stage='PASS' if counts['parsed_files'] == len(files) else 'PARTIAL',
            counts=counts, generation=generation,
            elapsed_seconds=round(time.monotonic() - started, 3),
            bytes=(out / 'inventory.json').stat().st_size,
            max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            remaining=[path for path,row in manifest.items() if row['status'] != 'AST_PARSED'])
        print(json.dumps(receipt, ensure_ascii=False), flush=True)
    except Exception as error:
        receipt.update(stage='FAIL', REASON_CODE=type(error).__name__, INPUT_STATE='declared_source_scope',
            EXPECTED='bounded_traceable_declarations', ACTUAL=str(error),
            ACTION_TAKEN='KEEP_PRIOR_INDEX_NO_ENGINE_MUTATION')
        raise
    finally:
        atomic_json(out / 'receipt.json', receipt)


if __name__ == '__main__':
    main()
