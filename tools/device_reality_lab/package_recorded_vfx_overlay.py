#!/usr/bin/env python3
"""Package one hash-bound recorded binding, not the whole catalogue.

This changes capture transport only. It neither admits renderer capabilities
nor changes resources. Source /Game object identities are not Android assets.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import zipfile


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def resource_closure(root, binding):
    root = Path(root).resolve()
    binding = Path(binding).resolve()
    if not binding.is_relative_to(root / 'assets'):
        raise ValueError('RECORDED_OVERLAY_BINDING_OUTSIDE_ASSETS')
    if binding.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('RECORDED_OVERLAY_BINDING_SIZE_LIMIT')
    document = json.loads(binding.read_text())
    members = {binding.relative_to(root).as_posix(): (binding, digest(binding))}
    identities = {}
    binding_stack = {binding}
    binding_seen = {binding}

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            child_asset = value.get('binding_asset')
            if child_asset is not None:
                if (not isinstance(child_asset, str) or not child_asset.startswith('env/p63/vfx/imported_layer/')
                        or not child_asset.endswith('.binding.json') or '..' in PurePosixPath(child_asset).parts
                        or '\\' in child_asset):
                    raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_PATH_INVALID')
                child = (root / 'assets' / child_asset).resolve()
                if not child.is_relative_to(root / 'assets'):
                    raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_ESCAPE')
                if child in binding_stack:
                    raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_CYCLE')
                if child not in binding_seen:
                    if not child.is_file() or not 0 < child.stat().st_size <= 4 * 1024 * 1024:
                        raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_SIZE_OR_MISSING')
                    if len(binding_seen) >= 33:
                        raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_COUNT_LIMIT')
                    child_sha = digest(child)
                    if value.get('binding_sha256', child_sha) != child_sha:
                        raise ValueError('RECORDED_OVERLAY_CHILD_BINDING_SHA_MISMATCH')
                    # Old owner manifests name their children but do not attest
                    # their hashes. Capture current staged bytes, not pretend
                    # they are a newly acquired UE/visual parity certificate.
                    members['assets/' + child_asset] = (child, child_sha)
                    binding_seen.add(child); binding_stack.add(child)
                    visit(json.loads(child.read_text()))
                    binding_stack.remove(child)
            asset = value.get('asset_path')
            if isinstance(asset, str) and not asset.startswith('/Game/'):
                parts = PurePosixPath(asset)
                if (not asset.startswith('env/') or parts.is_absolute()
                        or '..' in parts.parts or '\\' in asset
                        or parts.as_posix() != asset):
                    raise ValueError('RECORDED_OVERLAY_ASSET_PATH_INVALID:' + asset)
                sha = value.get('sha256')
                size = value.get('byte_length')
                if (not isinstance(sha, str) or len(sha) != 64
                        or any(c not in '0123456789abcdef' for c in sha)
                        or type(size) is not int or size < 1):
                    raise ValueError('RECORDED_OVERLAY_RESOURCE_IDENTITY_REQUIRED:' + asset)
                identity = (sha, size)
                if asset in identities and identities[asset] != identity:
                    raise ValueError('RECORDED_OVERLAY_RESOURCE_IDENTITY_CONFLICT:' + asset)
                if asset not in identities:
                    path = (root / 'assets' / asset).resolve()
                    if not path.is_relative_to(root / 'assets'):
                        raise ValueError('RECORDED_OVERLAY_SYMLINK_ESCAPE:' + asset)
                    if not path.is_file() or path.stat().st_size != size:
                        raise ValueError('RECORDED_OVERLAY_RESOURCE_SIZE_OR_MISSING:' + asset)
                    if digest(path) != sha:
                        raise ValueError('RECORDED_OVERLAY_RESOURCE_SHA_MISMATCH:' + asset)
                    identities[asset] = identity
                    members['assets/' + asset] = (path, sha)
                    if len(members) > 2048:
                        raise ValueError('RECORDED_OVERLAY_RESOURCE_COUNT_LIMIT')
            for child in value.values():
                visit(child)

    visit(document)
    return members


def package(root, binding, destination, receipt=None):
    members = resource_closure(root, binding)
    destination = Path(destination)
    total = sum(path.stat().st_size for path, _ in members.values())
    # Reserve space before writing. Compression is not assumed to rescue an
    # oversized closure; leave headroom for readbacks and the final movie.
    if total > 384 * 1024 * 1024:
        raise ValueError('RECORDED_OVERLAY_TOTAL_RESOURCE_LIMIT')
    if shutil.disk_usage(destination.parent).free < total + 64 * 1024 * 1024:
        raise ValueError('RECORDED_OVERLAY_STORAGE_RESERVE_REQUIRED')
    if destination.exists():
        with zipfile.ZipFile(destination) as archive:
            if set(members).intersection(archive.namelist()):
                raise ValueError('RECORDED_OVERLAY_DUPLICATE_ZIP_MEMBER')
    # All dependencies validated BEFORE appending. No best-effort omission of
    # a packet, component track, distortion program or typed texture.
    with zipfile.ZipFile(destination, 'a', zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, (path, _) in sorted(members.items()):
            archive.write(path, name)
    result = dict(schema='solum.recorded-capture-overlay/v1',
                  status='HASH_VERIFIED_SELECTED_CLOSURE_NOT_VISUAL_PROOF',
                  binding_sha256=digest(Path(binding)), member_count=len(members),
                  uncompressed_bytes=total,
                  members=[dict(asset=name, sha256=sha, byte_length=path.stat().st_size)
                           for name, (path, sha) in sorted(members.items())])
    if receipt:
        Path(receipt).write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True)
    parser.add_argument('--binding', required=True)
    parser.add_argument('--zip', required=True)
    parser.add_argument('--receipt', required=True)
    args = parser.parse_args()
    try:
        result = package(args.root, args.binding, args.zip, args.receipt)
    except (ValueError, OSError, json.JSONDecodeError, zipfile.BadZipFile) as failure:
        parser.exit(2, 'OWNER=RecordedCaptureOverlay REASON_CODE=DEPENDENCY_CLOSURE_REJECTED '
                    'INPUT_STATE=SELECTED_BINDING EXPECTED=HASH_VERIFIED_COMPLETE_CLOSURE '
                    'ACTUAL=' + str(failure) + ' ACTION_TAKEN=STOP_BEFORE_NATIVE\n')
    print('RECORDED_OVERLAY_MEMBERS=%s RESOURCE_BYTES=%s' %
          (result['member_count'], result['uncompressed_bytes']))


if __name__ == '__main__':
    main()
