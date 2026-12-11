#!/usr/bin/env python3
"""Bounded UE5.1.1 built-in dependency closure from already selected assets.

The generic package exporter identifies imports. The official release manifest
supplies version-locked hashes and pack coordinates. This does not lower or run
the Niagara graph and does not redistribute Unreal Engine Content.
"""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path

from ueassettool.contracts import export_auto_contract
from ueassettool.niagara51_acquire import acquire_selected
from ueassettool.niagara51_inventory import (
    CONTENT_PREFIX, GITDEPS_RELEASE_ASSET_ID, GITDEPS_RELEASE_SHA256,
    UE_COMMIT, UE_REF, discover_builtin_dependencies,
    read_official_content_manifest, read_selected_dependency_metadata,
)

SOURCE_VERSION = {"tag": UE_REF, "commit": UE_COMMIT,
                  "gitdeps_release_asset_id": GITDEPS_RELEASE_ASSET_ID,
                  "gitdeps_release_sha256": GITDEPS_RELEASE_SHA256}


def run_closure(manifest_file, root, *, max_assets=128, max_bytes=128 * 1024 * 1024):
    manifest_file, root = Path(manifest_file), Path(root)
    if max_assets < 1 or max_bytes < 1:
        raise ValueError("NIAGARA_CLOSURE_BUDGET_INVALID")
    raw = manifest_file.read_bytes()
    if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != GITDEPS_RELEASE_SHA256:
        raise ValueError("NIAGARA_RELEASE_MANIFEST_SHA256_MISMATCH")
    manifest = read_official_content_manifest(io.BytesIO(raw))
    initial = sorted(root.rglob("*.uasset"))
    if not initial:
        raise ValueError("NIAGARA_CLOSURE_NO_SEED_ASSET")
    pending = list(initial)
    scanned = set()
    missing = set()
    unresolved = {}
    decoded = Counter()
    downloaded_packs = 0
    total_bytes = 0
    while pending or missing:
        while pending:
            asset = pending.pop()
            relative = asset.relative_to(root).as_posix()
            path = CONTENT_PREFIX + relative
            if path in scanned:
                continue
            expected = manifest.get(path)
            if expected is None:
                raise ValueError("NIAGARA_CLOSURE_ASSET_NOT_IN_RELEASE:" + path)
            body = asset.read_bytes()
            if hashlib.sha1(body).hexdigest() != expected:
                raise ValueError("NIAGARA_CLOSURE_EXISTING_ASSET_HASH_MISMATCH:" + path)
            total_bytes += len(body)
            if total_bytes > max_bytes or len(scanned) + 1 > max_assets:
                raise ValueError("NIAGARA_CLOSURE_BUDGET_EXCEEDED")
            contract = export_auto_contract(asset)
            decoded[contract["schema"]] += 1
            refs = discover_builtin_dependencies(contract, manifest, path)
            for row in refs["unresolved"]:
                unresolved[row["path"]] = row
            for required in refs["needed"]:
                if required not in scanned:
                    target = root / required[len(CONTENT_PREFIX):]
                    if target.is_file():
                        pending.append(target)
                    else:
                        missing.add(required)
            scanned.add(path)
            missing.discard(path)
        if not missing:
            break
        if len(scanned) + len(missing) > max_assets:
            raise ValueError("NIAGARA_CLOSURE_ASSET_BUDGET_EXCEEDED")
        batch = sorted(missing)[:32]
        metadata = read_selected_dependency_metadata(io.BytesIO(raw), batch, SOURCE_VERSION)
        size = sum(row["blob"]["size"] for row in metadata["selected"])
        if total_bytes + size > max_bytes:
            raise ValueError("NIAGARA_CLOSURE_BYTE_BUDGET_EXCEEDED")
        result = acquire_selected(metadata, root)
        downloaded_packs += result["downloaded_packs"]
        missing.difference_update(batch)
        pending.extend(root / path[len(CONTENT_PREFIX):] for path in batch)
    return {"schema": "solum.niagara51-builtin-closure/v1",
            "source_version": SOURCE_VERSION, "status": "BODIES_VERIFIED_SEMANTICS_UNVERIFIED",
            "asset_count": len(scanned), "total_asset_bytes": total_bytes,
            "downloaded_packs": downloaded_packs,
            "contract_schemas": dict(sorted(decoded.items())),
            "unresolved_builtin_references": list(sorted(unresolved.values(),
                                                          key=lambda row: row["path"])),
            "assets": sorted(scanned)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-manifest", required=True)
    parser.add_argument("--asset-root", required=True)
    parser.add_argument("--max-assets", type=int, default=128)
    parser.add_argument("--max-bytes", type=int, default=128 * 1024 * 1024)
    args = parser.parse_args()
    result = run_closure(args.release_manifest, args.asset_root,
                         max_assets=args.max_assets, max_bytes=args.max_bytes)
    receipt = Path(args.asset_root) / "CLOSURE_RECEIPT.json"
    receipt.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "assets": result["asset_count"],
                      "bytes": result["total_asset_bytes"],
                      "downloaded_packs": result["downloaded_packs"],
                      "unresolved": len(result["unresolved_builtin_references"]),
                      "receipt": str(receipt)}))


if __name__ == "__main__":
    main()
