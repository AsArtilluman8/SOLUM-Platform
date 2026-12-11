#!/usr/bin/env python3
"""Read official UE5.1.1 GitDependencies XML on stdin, without downloading packs."""
import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

from ueassettool.niagara51_inventory import (GITDEPS_RELEASE_ASSET_ID,
                                               GITDEPS_RELEASE_SHA256, UE_COMMIT,
                                               UE_REF, read_selected_dependency_metadata)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True, action="append")
    parser.add_argument("--output", required=True)
    parser.add_argument("--release-manifest", action="store_true")
    args = parser.parse_args()
    stream = sys.stdin.buffer
    source_version = None
    if args.release_manifest:
        raw = stream.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != GITDEPS_RELEASE_SHA256:
            raise ValueError("NIAGARA_RELEASE_MANIFEST_SHA256_MISMATCH")
        stream = io.BytesIO(raw)
        source_version = {"tag": UE_REF, "commit": UE_COMMIT,
                          "gitdeps_release_asset_id": GITDEPS_RELEASE_ASSET_ID,
                          "gitdeps_release_sha256": GITDEPS_RELEASE_SHA256}
    result = read_selected_dependency_metadata(stream, args.path, source_version)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"selected": len(result["selected"]),
                      "unique_packs": len(result["unique_packs"]),
                      "compressed_pack_bytes": sum({x["pack"]["hash"]: x["pack"]["compressed_size"]
                                                    for x in result["selected"]}.values())}))


if __name__ == "__main__":
    main()
