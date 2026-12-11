"""Cold trusted PNG resource snapshots; never called by a renderer tick.

Catalog selection and its expected hash belong to the application, not model
output. Rights are explicit caller declarations, not inferred legal approval.
No downloads, search, shader generation, mutable global registry or new VFX IR.
"""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from types import MappingProxyType
from PIL import Image
from vfx_visual_observation import unique

MAX_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 1024 * 1024
MAX_ENTRIES = 128


class CatalogError(ValueError):
    def __init__(self, reason):
        self.receipt = dict(OWNER='VFX_TRUSTED_RESOURCE_CATALOG', REASON_CODE=reason,
            INPUT_STATE='caller-selected catalog and declared hash',
            EXPECTED='bounded immutable RGBA PNGs with explicit metadata and use rights',
            ACTUAL='catalog unavailable for construction',
            ACTION_TAKEN='reject job; preserve prior document; no substitute or network lookup')
        super().__init__(reason)


def need(ok, reason):
    if not ok:
        raise CatalogError(reason)


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,63}', value) is not None


def valid_hash(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _read(root_fd, name, budget, *, allow_empty=False):
    need(isinstance(name, str) and 0 < len(name) <= 512 and '\\' not in name, 'CATALOG_PATH')
    parts = PurePosixPath(name).parts
    need(parts and not name.startswith('/') and all(p not in ('.', '..') for p in parts)
         and '/'.join(parts) == name, 'CATALOG_PATH_ESCAPE')
    current = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
            os.close(current)
            current = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=current)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            minimum=0 if allow_empty else 1
            need(stat.S_ISREG(info.st_mode) and minimum <= info.st_size <= budget, 'CATALOG_FILE_BUDGET_OR_TYPE')
            raw = stream.read(budget + 1)
            need(minimum <= len(raw) <= budget, 'CATALOG_FILE_BUDGET_OR_TYPE')
            return raw
    finally:
        os.close(current)


@dataclass(frozen=True)
class CatalogImage:
    raw: bytes
    sha256: str
    width: int
    height: int
    license: str
    source: str
    usage: str
    color_space: str = 'srgb'


@dataclass(frozen=True)
class CatalogSnapshot:
    sha256: str
    images: object

    def resolve(self, ident, expected_hash):
        need(valid_id(ident) and valid_hash(expected_hash), 'CATALOG_REFERENCE')
        need(ident in self.images, 'CATALOG_RESOURCE_UNAVAILABLE')
        image = self.images[ident]
        need(image.sha256 == expected_hash, 'CATALOG_RESOURCE_HASH_MISMATCH')
        return image


def load_catalog(manifest, expected_hash):
    """Snapshot once per cold job; directory-fd traversal forbids symlink races.

    All accepted bytes are retained within total byte/pixel caps. Later source
    edits cannot change what is cooked or silently rebind a selected resource.
    v1 is RGBA8 PNG/sRGB/straight alpha. v2 additionally declares untagged
    numeric linear PNGs;it never reinterprets a v1 color entry. No atlas/HDR.
    """
    need(valid_hash(expected_hash), 'CATALOG_EXPECTED_HASH')
    manifest = Path(manifest).absolute()
    try:
        root_fd = os.open(manifest.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            raw = _read(root_fd, manifest.name, 128 * 1024)
            need(hashlib.sha256(raw).hexdigest() == expected_hash, 'CATALOG_MANIFEST_HASH_MISMATCH')
            document = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
            need(isinstance(document, dict) and set(document) == {'schema', 'images'}
                 and document['schema'] in ('solum.vfx.resource-catalog/v1','solum.vfx.resource-catalog/v2'), 'CATALOG_SCHEMA')
            data_roles=document['schema']=='solum.vfx.resource-catalog/v2'
            rows = document['images']
            need(isinstance(rows, list) and 1 <= len(rows) <= MAX_ENTRIES, 'CATALOG_ENTRY_BUDGET')
            images = {}; total = pixels = 0
            for row in rows:
                need(isinstance(row, dict) and set(row) == {'id', 'file', 'sha256', 'color_space',
                     'alpha_mode', 'license', 'source', 'usage'}, 'CATALOG_IMAGE_SCHEMA')
                ident = row['id']
                need(valid_id(ident) and ident not in images and valid_hash(row['sha256']), 'CATALOG_IMAGE_ID_HASH')
                need(row['color_space'] in (('srgb','linear') if data_roles else ('srgb',))
                     and row['alpha_mode'] == 'straight', 'CATALOG_COLOR_ALPHA_PROFILE')
                need(row['usage'] in ('LOCAL_ONLY', 'EXPORT_ALLOWED') and all(
                    isinstance(row[k], str) and 0 < len(row[k].strip()) <= 1024 for k in ('license', 'source')),
                    'CATALOG_RIGHTS_DECLARATION')
                need(row['license'].strip().upper() not in ('UNKNOWN', 'UNASSESSED', 'REFERENCE_ONLY'),
                     'CATALOG_RIGHTS_UNASSESSED')
                data = _read(root_fd, row['file'], min(4 * 1024 * 1024, MAX_BYTES - total))
                total += len(data)
                need(hashlib.sha256(data).hexdigest() == row['sha256'], 'CATALOG_IMAGE_HASH_MISMATCH')
                need(data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR'
                     and data[24:26] == bytes((8, 6)), 'CATALOG_RGBA8_REQUIRED')
                with Image.open(io.BytesIO(data)) as image:
                    pixels += image.width * image.height
                    need(image.format == 'PNG' and image.mode == 'RGBA' and pixels <= MAX_PIXELS
                         and getattr(image, 'n_frames', 1) == 1, 'CATALOG_PNG_PROFILE_OR_PIXEL_BUDGET')
                    need(not image.info.get('icc_profile') and ('gamma' not in image.info
                         or abs(image.info['gamma'] - .45455) < .00001), 'CATALOG_COLOR_PROFILE')
                    if row['color_space']=='linear':
                        need('gamma' not in image.info and 'srgb' not in image.info,'CATALOG_DATA_COLOR_PROFILE_CONFLICT')
                    image.load()
                    images[ident] = CatalogImage(data, row['sha256'], image.width, image.height,
                                               row['license'], row['source'], row['usage'],row['color_space'])
            return CatalogSnapshot(expected_hash, MappingProxyType(images))
        finally:
            os.close(root_fd)
    except CatalogError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, Image.DecompressionBombError) as cause:
        raise CatalogError('CATALOG_INPUT_UNREADABLE_OR_INVALID') from cause
