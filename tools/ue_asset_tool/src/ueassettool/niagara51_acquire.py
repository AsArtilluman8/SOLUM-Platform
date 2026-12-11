"""Bounded, hash-verified extraction of selected pinned UE GitDependencies assets.

Use only in an authorized local UE source environment; extracted Engine Content
must not be redistributed. No pack contents beyond exact selected blobs are kept.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from .niagara51_inventory import (CONTENT_PREFIX, GITDEPS_BLOB,
                                  GITDEPS_RELEASE_ASSET_ID, GITDEPS_RELEASE_SHA256,
                                  UE_COMMIT, UE_REF)


MAX_COMPRESSED_PACK = 32 * 1024 * 1024
MAX_RAW_PACK = 64 * 1024 * 1024
MAX_TOTAL_COMPRESSED = 64 * 1024 * 1024

# Portal/Heal packages are saved by UE 5.0.0, not UE 5.1. Their stock Niagara
# graphs must come from this exact official release instead of the UE 5.1 cache.
UE50_SOURCE_VERSION = {
    "tag": "5.0.0-release",
    "commit": "05ce24e3038cb1994a7c71d4d0058dbdb112f52b",
    "gitdeps_release_asset_id": 107274309,
    "gitdeps_release_sha256": "d19da0954281f84e6494d983302534ac5d8f96f422cfec528f50010dcc4bc031",
}


def acquire_selected(metadata_path, output_root, fetch=urlopen, *, content_prefix=CONTENT_PREFIX):
    if content_prefix not in (CONTENT_PREFIX, "Engine/Content/Functions/"):
        raise ValueError("NIAGARA_ACQUIRE_CONTENT_SCOPE_INVALID")
    metadata = (metadata_path if isinstance(metadata_path, dict)
                else json.loads(Path(metadata_path).read_text()))
    approved_sources = ({"tag": UE_REF, "commit": UE_COMMIT,
                         "gitdeps_manifest_blob": GITDEPS_BLOB},
                        {"tag": UE_REF, "commit": UE_COMMIT,
                         "gitdeps_release_asset_id": GITDEPS_RELEASE_ASSET_ID,
                         "gitdeps_release_sha256": GITDEPS_RELEASE_SHA256},
                        UE50_SOURCE_VERSION)
    if metadata.get("source_version") not in approved_sources:
        raise ValueError("NIAGARA_ACQUIRE_WRONG_SOURCE_VERSION")
    selected = metadata.get("selected", [])
    if not 1 <= len(selected) <= 32:
        raise ValueError("NIAGARA_ACQUIRE_SELECTION_BUDGET")
    packs = {}
    for row in selected:
        path, pack, blob = row.get("path", ""), row.get("pack", {}), row.get("blob", {})
        if not path.startswith(content_prefix) or ".." in Path(path).parts:
            raise ValueError("NIAGARA_ACQUIRE_PATH_OUT_OF_SCOPE")
        if not all(pack.get(key) for key in ("hash", "remote_path", "size", "compressed_size")):
            raise ValueError("NIAGARA_ACQUIRE_PACK_METADATA_MISSING")
        if not (0 < pack["compressed_size"] <= MAX_COMPRESSED_PACK and
                0 < pack["size"] <= MAX_RAW_PACK and
                0 <= blob.get("pack_offset", -1) < pack["size"] and
                0 < blob.get("size", 0) <= pack["size"] - blob["pack_offset"]):
            raise ValueError("NIAGARA_ACQUIRE_SIZE_OR_OFFSET_INVALID")
        packs[pack["hash"]] = pack
    if sum(pack["compressed_size"] for pack in packs.values()) > MAX_TOTAL_COMPRESSED:
        raise ValueError("NIAGARA_ACQUIRE_TOTAL_BUDGET")

    output = Path(output_root)
    cached = {}
    for row in selected:
        target = output / row["path"][len(content_prefix):]
        if target.is_file() and target.stat().st_size == row["blob"]["size"]:
            body = target.read_bytes()
            if hashlib.sha1(body).hexdigest() == row["file_sha1"]:
                cached[row["path"]] = body
    needed_packs = {row["blob"]["pack_hash"] for row in selected
                    if row["path"] not in cached}
    decoded = {}
    for digest, pack in packs.items():
        if digest not in needed_packs:
            continue
        # Official manifest uses http; require transport upgrade and exact hashes.
        base = metadata.get("base_url", "")
        if base != "http://cdn.unrealengine.com/dependencies":
            raise ValueError("NIAGARA_ACQUIRE_UNEXPECTED_BASE_URL")
        remote = pack["remote_path"]
        if "/" in remote or ".." in remote:
            raise ValueError("NIAGARA_ACQUIRE_REMOTE_PATH_INVALID")
        url = f"https://cdn.unrealengine.com/dependencies/{remote}/{digest}"
        try:
            with fetch(url, timeout=30) as response:
                compressed = response.read(pack["compressed_size"] + 1)
        except HTTPError as exc:
            exc.close()
            raise ValueError("NIAGARA_ACQUIRE_CDN_HTTP_" + str(exc.code)
                             + ":" + digest) from exc
        except URLError as exc:
            raise ValueError("NIAGARA_ACQUIRE_CDN_NETWORK_ERROR:" + digest) from exc
        if len(compressed) != pack["compressed_size"]:
            raise ValueError("NIAGARA_ACQUIRE_PACK_LENGTH_MISMATCH:" + digest)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as decoder:
            raw = decoder.read(pack["size"] + 1)
        if len(raw) != pack["size"] or hashlib.sha1(raw).hexdigest() != digest:
            raise ValueError("NIAGARA_ACQUIRE_PACK_HASH_MISMATCH:" + digest)
        decoded[digest] = raw

    receipts = []
    verified_bodies = []
    for row in selected:
        blob = row["blob"]
        size = blob["size"]
        if row["path"] in cached:
            body = cached[row["path"]]
        else:
            start = blob["pack_offset"]
            body = decoded[blob["pack_hash"]][start:start + size]
        digest = hashlib.sha1(body).hexdigest()
        if digest != row["file_sha1"] or digest != blob["hash"]:
            raise ValueError("NIAGARA_ACQUIRE_FILE_HASH_MISMATCH:" + row["path"])
        target = output / row["path"][len(content_prefix):]
        if row["path"] not in cached:
            verified_bodies.append((target, body))
        receipts.append({"path": row["path"], "local_path": str(target), "size": size,
                         "sha1": digest, "sha256": hashlib.sha256(body).hexdigest(),
                         "source": "VERIFIED_LOCAL" if row["path"] in cached else "VERIFIED_CDN"})
    for target, body in verified_bodies:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    return {"source_version": metadata["source_version"], "assets": receipts,
            "verified": True, "runtime_semantics_verified": False,
            "downloaded_packs": len(needed_packs),
            "redistribution": "DO_NOT_REDISTRIBUTE_UNREAL_ENGINE_CONTENT"}
