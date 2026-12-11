#!/usr/bin/env python3
"""Isolated host CHECK_FAST of real Creator C++ contract, not an engine/native-library build."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'


def main():
    checks = 0
    with tempfile.TemporaryDirectory(prefix='solum-creator-contract-') as temporary:
        binary = Path(temporary) / 'contract-host'
        subprocess.run([shutil.which('clang++') or 'clang++', '-std=c++17', '-O0',
                        '-Wall', '-Wextra', '-Werror', '-Wno-deprecated-declarations',
                        '-isystem', str(INCLUDE), '-I' + str(ROOT / 'apps/engine/src/main/cpp/creator'),
                        str(ROOT / 'tools/creator_core/contract_host.cpp'), '-o', str(binary)],
                       check=True, timeout=60)

        def run(raw, reason=None):
            nonlocal checks
            if not isinstance(raw, bytes):
                raw = raw.encode() if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False).encode()
            result = subprocess.run([str(binary)], input=raw, capture_output=True, timeout=5)
            if reason is None:
                assert result.returncode == 0, result.stderr
                value = json.loads(result.stdout)
            else:
                assert result.returncode == 2 and reason.encode() in result.stderr, (reason, result)
                assert not result.stdout, 'rejected input must not produce a manifest'
                value = None
            checks += 1
            return value

        manifest = dict(schema='solum.project', schemaVersion=1, projectId='project:test-1',
                        displayName='Тестовый проект', createdAt='2026-11-13T00:00:00Z',
                        createdBy='author', assetRoots=['asset:root'], validationState='pending')
        assert run(manifest) == manifest
        assert run(run(manifest)) == manifest
        schema = json.loads((ROOT / 'schemas/project_manifest.schema.json').read_text())
        assert set(manifest) == set(schema['required']) == set(schema['properties'])
        checks += 1
        for state in schema['properties']['validationState']['enum']:
            candidate = dict(manifest, validationState=state)
            assert run(candidate) == candidate
        for key in manifest:
            candidate = copy.deepcopy(manifest)
            del candidate[key]
            run(candidate, 'FIELD_MISSING')
        run(dict(manifest, extra=True), 'FIELD_UNKNOWN')
        run(json.dumps(manifest)[:-1] + ',"schema":"solum.project"}', 'FIELD_DUPLICATE')
        for version in [0, 3, -1, True, 1.0, '1', None]:
            run(dict(manifest, schemaVersion=version), 'PROJECT_VERSION_UNSUPPORTED')
        run(dict(manifest, schemaVersion=2), 'FIELD_MISSING')
        scene = dict(id='scene:lab', role='scene', name='Laboratory', sha256='a' * 64, bytes=1024)
        source = dict(id='graph:one', role='blueprint.authoring', name='Первый.json', sha256='b' * 64, bytes=512)
        layout = dict(id='layout:one', role='blueprint.layout', name='Первый.json', sha256='c' * 64, bytes=128)
        v2 = dict(manifest, schemaVersion=2, checkpoint=dict(commitId='commit:one', revision=1,
                  resources=[scene, source, layout]))
        schema2 = json.loads((ROOT / 'schemas/project_manifest_v2.schema.json').read_text())
        assert set(v2) == set(schema2['required']) == set(schema2['properties'])
        checkpoint_schema = schema2['properties']['checkpoint']
        assert set(v2['checkpoint']) == set(checkpoint_schema['required']) == set(checkpoint_schema['properties'])
        item_schema = checkpoint_schema['properties']['resources']['items']
        assert set(scene) == set(item_schema['required']) == set(item_schema['properties'])
        checks += 3
        assert run(run(v2)) == v2
        for revision in [0, -1, 1.0, True, '1', 9007199254740992]:
            candidate = copy.deepcopy(v2); candidate['checkpoint']['revision'] = revision
            run(candidate, 'PROJECT_REVISION_RANGE')
        for resources, reason in [([], 'PROJECT_RESOURCE_COUNT_BUDGET'),
                ([source], 'PROJECT_SCENE_COUNT'), ([scene, scene], 'PROJECT_RESOURCE_ID_DUPLICATE'),
                ([dict(scene, id='other'), scene], 'PROJECT_RESOURCE_NAME_DUPLICATE'),
                ([scene, dict(scene, id='other', name='Other')], 'PROJECT_SCENE_COUNT'),
                ([scene, layout], 'PROJECT_LAYOUT_SOURCE_MISSING'),
                ([scene] * 129, 'PROJECT_RESOURCE_COUNT_BUDGET')]:
            candidate = copy.deepcopy(v2); candidate['checkpoint']['resources'] = resources
            run(candidate, reason)
        for key, value, reason in [('name', '../escape', 'PROJECT_RESOURCE_NAME_INVALID'),
                ('name', 'a\\b', 'PROJECT_RESOURCE_NAME_INVALID'), ('name', '.', 'PROJECT_RESOURCE_NAME_INVALID'),
                ('name', 'a\nb', 'PROJECT_RESOURCE_NAME_INVALID'), ('role', 'mesh', 'PROJECT_RESOURCE_ROLE_UNSUPPORTED'),
                ('sha256', 'A' * 64, 'PROJECT_RESOURCE_DIGEST_INVALID'), ('sha256', '../path', 'PROJECT_RESOURCE_DIGEST_INVALID'),
                ('bytes', 0, 'PROJECT_RESOURCE_BYTE_BUDGET'), ('bytes', 1048577, 'PROJECT_RESOURCE_BYTE_BUDGET'),
                ('bytes', True, 'PROJECT_RESOURCE_BYTE_BUDGET')]:
            candidate = copy.deepcopy(v2); candidate['checkpoint']['resources'][0][key] = value
            run(candidate, reason)
        candidate = copy.deepcopy(v2); candidate['checkpoint']['extra'] = True
        run(candidate, 'FIELD_UNKNOWN')
        candidate = copy.deepcopy(v2); candidate['checkpoint']['resources'][0]['extra'] = True
        run(candidate, 'FIELD_UNKNOWN')
        run(dict(manifest, schema='other'), 'PROJECT_SCHEMA')
        run(dict(manifest, projectId='я' * 7), 'TEXT_BUDGET_OR_NUL')
        run(dict(manifest, projectId='я' * 8))
        for key in ['projectId', 'displayName', 'createdAt', 'createdBy', 'validationState']:
            for value in [None, 12, True, [], {}]:
                run(dict(manifest, **{key: value}), 'STRING_TYPE_REQUIRED')
        for key in ['projectId', 'displayName', 'createdAt', 'createdBy']:
            run(dict(manifest, **{key: ''}), 'TEXT_BUDGET_OR_NUL')
            run(dict(manifest, **{key: 'a\0b'}), 'TEXT_BUDGET_OR_NUL')
            run(dict(manifest, **{key: 'a' * 513}), 'TEXT_BUDGET_OR_NUL')
        run(dict(manifest, validationState='ready'), 'PROJECT_VALIDATION_STATE')
        run(dict(manifest, assetRoots=[]))
        run(dict(manifest, assetRoots=['x'] * 65), 'PROJECT_ROOT_COUNT_BUDGET')
        run(dict(manifest, assetRoots='x'), 'PROJECT_ROOT_COUNT_BUDGET')
        run(dict(manifest, assetRoots=[True]), 'STRING_TYPE_REQUIRED')
        run(dict(manifest, assetRoots=['']), 'TEXT_BUDGET_OR_NUL')
        run(b'\xff', 'JSON_SYNTAX_OR_ENCODING')
        run(b'{}\0{}', 'JSON_SYNTAX_OR_ENCODING')
        run(b'{} trailing', 'JSON_SYNTAX_OR_ENCODING')
        run(b'[' * 17 + b']' * 17, 'DOCUMENT_DEPTH_BUDGET')
        run(b'}', 'JSON_SYNTAX')
        run(b' ' * 65537, 'DOCUMENT_BYTE_BUDGET')
        run(b'[]', 'OBJECT_REQUIRED')
        run(b'', 'DOCUMENT_BYTE_BUDGET')
    receipt = dict(owner='CreatorContract', checks=checks, status='PASS',
                   proof='HOST_PRODUCTION_HEADER_EXECUTION',
                   app_build=False, project_open=False, native_packaging=False,
                   source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in [Path(__file__).resolve(), ROOT / 'tools/creator_core/contract_host.cpp',
                                 ROOT / 'apps/engine/src/main/cpp/creator/SolumCreatorContract.h',
                                 ROOT / 'apps/engine/src/main/cpp/creator/SolumProjectManifest.h',
                                 ROOT / 'schemas/project_manifest.schema.json', ROOT / 'schemas/project_manifest_v2.schema.json']})
    output = ROOT / '_work/creator_core_checks/manifest'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
