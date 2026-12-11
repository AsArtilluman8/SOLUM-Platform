"""Bounded resource-only retrieval; never downloads UE or re-records particles.

The submitted exporter and original input/version receipts authorize the
allowlist. Completed siblings survive item failures. A reflected header is
source metadata, not a certificate of an earlier particle capture context.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import tarfile
import urllib.request

import collect_ue_runtime_capture as capture

ARCHIVE_LIMIT = 96 * 1024 * 1024
EXPANDED_LIMIT = 192 * 1024 * 1024
MEMBER_LIMIT = 24 * 1024 * 1024
CHUNK = 256 * 1024


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(CHUNK), b''):
            result.update(chunk)
    return result.hexdigest()


def save(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def relative(name):
    if (not isinstance(name, str) or not name or name.startswith('/') or '\\' in name
            or any(part in ('', '.', '..') for part in name.split('/'))):
        raise ValueError('CATALOG_RESOURCE_PATH_UNSAFE')
    return Path(name)


def download_archive(url, expected, target):
    """Resume by range, or validate the prefix if the server ignores range.

    No full archive in memory. Partial bytes belong to an immutable expected
    hash/size, retained on network failure, and never count as acquired data.
    """
    target = Path(target)
    size, sha = expected['bytes'], expected['sha256']
    if (type(size) is not int or not 0 < size <= ARCHIVE_LIMIT
            or not re.fullmatch('[0-9a-f]{64}', sha)):
        raise ValueError('CATALOG_RESOURCE_ARCHIVE_BUDGET_OR_IDENTITY')
    if target.exists():
        if target.stat().st_size != size or digest(target) != sha:
            raise ValueError('CATALOG_RESOURCE_EXISTING_ARCHIVE_DIFFERS')
        return dict(reused=True, resumed_bytes=size, downloaded_bytes=0)
    partial = target.with_suffix(target.suffix + '.part')
    identity_path = target.with_suffix(target.suffix + '.download.json')
    if identity_path.exists():
        if json.loads(identity_path.read_text()) != expected:
            raise ValueError('CATALOG_RESOURCE_PARTIAL_IDENTITY_DIFFERS')
    elif partial.exists():
        raise ValueError('CATALOG_RESOURCE_UNOWNED_PARTIAL')
    else:
        save(identity_path, expected)
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > size:
        raise ValueError('CATALOG_RESOURCE_PARTIAL_SIZE_INVALID')
    received = 0
    if offset < size:
        request = urllib.request.Request(url, headers={'Range': 'bytes=' + str(offset) + '-'} if offset else {})
        with urllib.request.urlopen(request, timeout=45) as response:
            status = getattr(response, 'status', 200)
            if status == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                if not match or tuple(map(int, match.groups())) != (offset, size - 1, size):
                    raise ValueError('CATALOG_RESOURCE_CONTENT_RANGE_MISMATCH')
            elif status == 200:
                # Preserve partial data; do not restart or blindly append a
                # complete 200 response to a partial archive.
                if offset:
                    with partial.open('rb') as prefix:
                        remaining = offset
                        while remaining:
                            chunk = response.read(min(CHUNK, remaining))
                            if not chunk or prefix.read(len(chunk)) != chunk:
                                raise ValueError('CATALOG_RESOURCE_RESUME_PREFIX_MISMATCH')
                            remaining -= len(chunk)
            else:
                raise ValueError('CATALOG_RESOURCE_HTTP_STATUS_UNEXPECTED')
            with partial.open('ab') as output:
                while offset + received < size:
                    chunk = response.read(min(CHUNK, size - offset - received))
                    if not chunk:
                        raise ValueError('CATALOG_RESOURCE_DOWNLOAD_INTERRUPTED_PARTIAL_RETAINED')
                    output.write(chunk)
                    received += len(chunk)
                if response.read(1):
                    raise ValueError('CATALOG_RESOURCE_DOWNLOAD_EXCEEDS_RECEIPT')
    if partial.stat().st_size != size or digest(partial) != sha:
        raise ValueError('CATALOG_RESOURCE_DOWNLOADED_ARCHIVE_HASH_MISMATCH')
    partial.replace(target)
    return dict(reused=False, resumed_bytes=offset, downloaded_bytes=received)


def source_authority(submission_path, request_path, authority_path):
    submission_path, request_path, authority_path = map(Path, (submission_path, request_path, authority_path))
    submission = json.loads(submission_path.read_text())
    request = json.loads(request_path.read_text())
    authority = json.loads(authority_path.read_text())
    if submission['phase'] != 'SUBMITTED' or not submission['remote'].get('versionNumber'):
        raise ValueError('CATALOG_RESOURCE_ACCEPTED_SUBMISSION_REQUIRED')
    if digest(request_path) != submission['request_sha256']:
        raise ValueError('CATALOG_RESOURCE_REQUEST_CHANGED')
    source = submission_path.with_name('ue_catalog_resource_job.py')
    if digest(source) != submission['source_sha256']:
        raise ValueError('CATALOG_RESOURCE_SUBMITTED_SOURCE_CHANGED')
    plugin = None
    for node in ast.parse(source.read_text()).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'SOLUM_PLUGIN_FILES'):
            plugin = ast.literal_eval(node.value)
    if plugin is None:
        raise ValueError('CATALOG_RESOURCE_SUBMITTED_PLUGIN_UNAVAILABLE')
    if not authority.get('input_files_unchanged') or authority.get('original_assets_resaved'):
        raise ValueError('CATALOG_RESOURCE_PRIOR_SOURCE_MUTATION')
    ref = submission['remote']['ref'].strip('/').split('/')
    if len(ref) != 3 or ref[:2] != ['code', 'illuman8'] or not ref[2].startswith('solum-'):
        raise ValueError('CATALOG_RESOURCE_REMOTE_JOB_IDENTITY_INVALID')
    return submission, request, authority, {k: hashlib.sha256(v.encode()).hexdigest() for k, v in plugin.items()}, ref[2]


def allowed_resources(index, submission, request):
    """Validate successful item identities, without erasing failed siblings."""
    if (index.get('schema') != 'SOLUM_UE51_CATALOG_RESOURCE_SUPPLEMENT_V1'
            or index.get('particles_recaptured') is not False
            or index.get('old_capture_context_certified') is not False
            or index.get('original_assets_resaved') is not False):
        raise ValueError('CATALOG_RESOURCE_INDEX_SCOPE_INVALID')
    roots = {r['asset']: r['folder'] for r in request['native_header_roots']}
    allowed = {'catalog_resource_index.json': {}, 'stage2_index.json': {}}
    seen = set()
    def add(name, proof):
        relative(name)
        if name in allowed:
            raise ValueError('CATALOG_RESOURCE_DUPLICATE_DECLARATION')
        allowed[name] = proof
    for row in index['headers']:
        if row['asset'] not in roots or row['asset'] in seen or row['file'] != 'headers/' + roots[row['asset']] + '.json':
            raise ValueError('CATALOG_RESOURCE_HEADER_REQUEST_IDENTITY_MISMATCH')
        seen.add(row['asset']); add(row['file'], row)
    seen = set()
    for row in index['meshes']:
        if row['object'] not in submission['mesh_ids'] or row['object'] in seen:
            raise ValueError('CATALOG_RESOURCE_MESH_REQUEST_IDENTITY_MISMATCH')
        seen.add(row['object'])
        if row['file'] != 'meshes/' + hashlib.sha256(row['object'].encode()).hexdigest()[:32] + '.json':
            raise ValueError('CATALOG_RESOURCE_MESH_PATH_MISMATCH')
        add(row['file'], row)
    seen = set()
    if len(index['functions']) > 32:
        raise ValueError('CATALOG_RESOURCE_FUNCTION_CLOSURE_BUDGET')
    for row in index['functions']:
        package = row['package']
        if not package.startswith('/Engine/Functions/') or package in seen:
            raise ValueError('CATALOG_RESOURCE_ENGINE_FUNCTION_IDENTITY_INVALID')
        seen.add(package); relative(package.removeprefix('/Engine/'))
        if row['metadata'] != 'functions/' + package.rsplit('/', 1)[-1] + '.editor.json':
            raise ValueError('CATALOG_RESOURCE_ENGINE_FUNCTION_METADATA_PATH')
        add(row['metadata'], {})
        if not row['files']:
            raise ValueError('CATALOG_RESOURCE_ENGINE_FUNCTION_BINARY_MISSING')
        for file in row['files']:
            stem = 'EngineContent/' + package.removeprefix('/Engine/')
            if file['path'] not in [stem + ext for ext in ('.uasset', '.uexp', '.ubulk')]:
                raise ValueError('CATALOG_RESOURCE_ENGINE_FUNCTION_BINARY_PATH')
            add(file['path'], file)
    return allowed


def extract_resources(archive_path, destination, submission, request, execution, stage_index):
    destination = Path(destination)
    receipt = dict(schema='solum.recorded-catalog-resource-collection/v1', files={}, errors=[],
        source_item_errors=stage_index.get('errors', []), old_capture_context_certified=False,
        particles_recaptured=False, status='COLLECTING')
    path = destination / 'catalog_resource_collection_receipt.json'
    def failure(reason, owner):
        receipt['errors'].append(dict(OWNER='RecordedCatalogResourceCollector', REASON_CODE=reason,
            INPUT_STATE=owner, EXPECTED='Declared immutable source resource', ACTUAL='Item quarantined',
            ACTION_TAKEN='Retain independent successes; never certify old capture context'))
        save(path, receipt)
    with tarfile.open(archive_path, mode='r:gz') as archive:
        member = archive.getmember('stage2/catalog_resource_index.json')
        if not member.isfile() or member.size > 8 * 1024 * 1024:
            raise ValueError('CATALOG_RESOURCE_INDEX_MEMBER_INVALID')
        raw = archive.extractfile(member).read(member.size + 1)
        index = json.loads(raw)
    if (index['engine_version'] != execution['editor_version']
            or index['input_archive_sha256'] != execution['input_archive_sha256']):
        raise ValueError('CATALOG_RESOURCE_INDEX_SOURCE_IDENTITY_MISMATCH')
    if any(stage_index['counts'][key] != len(index[field]) for key, field in
           [('headers_exported', 'headers'), ('meshes_exported', 'meshes'), ('functions_exported', 'functions')]):
        raise ValueError('CATALOG_RESOURCE_SUCCESS_COUNTS_MISMATCH')
    allowed = allowed_resources(index, submission, request)
    seen = set(); expanded = 0
    with tarfile.open(archive_path, mode='r|gz') as archive:
        for member in archive:
            name = member.name.removeprefix('stage2/')
            if member.isdir():
                continue
            try:
                relative(name)
                if not member.isfile() or name not in allowed:
                    raise ValueError('CATALOG_RESOURCE_UNDECLARED_ARCHIVE_MEMBER')
                if name in seen:
                    raise ValueError('CATALOG_RESOURCE_DUPLICATE_ARCHIVE_MEMBER')
                seen.add(name); expanded += member.size
                if member.size > MEMBER_LIMIT or expanded > EXPANDED_LIMIT:
                    raise ValueError('CATALOG_RESOURCE_EXPANDED_BUDGET')
                data = archive.extractfile(member).read(member.size + 1)
                proof = allowed[name]
                sha = hashlib.sha256(data).hexdigest()
                if (len(data) != member.size or ('sha256' in proof and sha != proof['sha256'])
                        or ('bytes' in proof and len(data) != proof['bytes'])):
                    raise ValueError('CATALOG_RESOURCE_ITEM_SOURCE_HASH_MISMATCH')
                if name.endswith('.json'):
                    value = json.loads(data)
                    if name == 'stage2_index.json' and value != stage_index:
                        raise ValueError('CATALOG_RESOURCE_STAGE_INDEX_DIFFERS')
                    if name.startswith('headers/') and (value.get('system') != proof['asset']
                            or value.get('particles_simulated') is not False
                            or value.get('engine_version') != execution['editor_version']
                            or value.get('status') != 'SOURCE_RENDERER_HEADER_EXPORTED_NOT_OLD_CAPTURE_CERTIFICATE'):
                        raise ValueError('CATALOG_RESOURCE_HEADER_AUTHORITY_SCOPE_INVALID')
                target = destination / relative(name)
                if not target.resolve().is_relative_to(destination.resolve()):
                    raise ValueError('CATALOG_RESOURCE_DESTINATION_ESCAPE')
                if target.exists() and digest(target) != sha:
                    raise ValueError('CATALOG_RESOURCE_EXISTING_EVIDENCE_DIFFERS')
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    temporary = target.with_suffix(target.suffix + '.tmp')
                    temporary.write_bytes(data); temporary.replace(target)
                receipt['files'][name] = dict(bytes=len(data), sha256=sha)
                save(path, receipt)
            except (ValueError, KeyError, TypeError, OSError) as error:
                reason = str(error) if isinstance(error, ValueError) and str(error).isupper() else type(error).__name__
                failure(reason, name)
    for name in allowed.keys() - receipt['files'].keys() - seen:
        failure('CATALOG_RESOURCE_DECLARED_MEMBER_MISSING', name)
    receipt['status'] = 'PARTIAL_ITEM_ERRORS' if receipt['errors'] or receipt['source_item_errors'] else 'COLLECTED_SOURCE_RESOURCES_NOT_SOLUM_PARITY'
    receipt['requested'] = dict(headers=submission['headers'], meshes=len(submission['mesh_ids']), functions=len(submission['function_paths']))
    receipt['exported'] = {k: len(index[k]) for k in ('headers', 'meshes', 'functions')}
    save(path, receipt)
    return receipt


def collect(submission_path, request_path, authority_path, destination):
    destination = Path(destination)
    submission, request, authority, plugin, slug = source_authority(submission_path, request_path, authority_path)
    destination.mkdir(parents=True, exist_ok=True)
    capture.collect(slug, ['stage2_index.json', 'stage2_execution_receipt.json'], destination)
    stage = json.loads((destination / 'stage2_index.json').read_text())
    execution = json.loads((destination / 'stage2_execution_receipt.json').read_text())
    if (stage.get('schema') != 'SOLUM_UE51_STAGE2_SUPPLEMENT_V1' or stage['counts']['roots'] != submission['headers']
            or execution['editor_exit'] != 0 or not execution['input_files_unchanged']
            or execution['original_assets_resaved'] or execution['plugin_source_sha256'] != plugin
            or execution['editor_version'] != authority['editor_version']
            or stage['engine_version'] != authority['editor_version']
            or execution['input_archive_sha256'] != authority['input_archive_sha256']
            or stage['input_archive_sha256'] != authority['input_archive_sha256']):
        raise ValueError('CATALOG_RESOURCE_EXECUTION_AUTHORITY_MISMATCH')
    files = capture.list_outputs(slug, {'Authorization': 'Bearer ' + capture.prior.TOKEN.read_text().strip()})['files']
    remote = [r for r in files if r['fileName'] == 'stage2_supplement.tar.gz']
    if len(remote) != 1:
        raise ValueError('CATALOG_RESOURCE_NAMED_ARCHIVE_UNAVAILABLE')
    archive = destination / 'stage2_supplement.tar.gz'
    transport = download_archive(remote[0]['url'], execution['output_files'][archive.name], archive)
    result = extract_resources(archive, destination, submission, request, execution, stage)
    result.update(job=slug, version=submission['remote']['versionNumber'], transport=transport,
        archive=execution['output_files'][archive.name], submitted_source_sha256=submission['source_sha256'],
        request_sha256=submission['request_sha256'], authority_sha256=digest(authority_path))
    save(destination / 'catalog_resource_collection_receipt.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--submission', type=Path, required=True)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--authority-receipt', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = collect(args.submission, args.request, args.authority_receipt, args.destination)
        print(json.dumps({k: result[k] for k in ('job', 'status', 'requested', 'exported', 'errors', 'source_item_errors', 'transport')}))
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        reason = str(error) if isinstance(error, ValueError) and str(error).isupper() else type(error).__name__
        diagnostic = dict(OWNER='RecordedCatalogResourceCollector', REASON_CODE=reason,
            INPUT_STATE=str(args.submission), EXPECTED='Immutable bounded resource acquisition',
            ACTUAL='Acquisition rejected; no source parity certificate', ACTION_TAKEN='Preserve partial bytes/sibling proofs; inspect exact cause')
        args.destination.mkdir(parents=True, exist_ok=True)
        save(args.destination / 'catalog_resource_collection_failure.json', diagnostic)
        print(json.dumps(diagnostic)); raise SystemExit(2)
