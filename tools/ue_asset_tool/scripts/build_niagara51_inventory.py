#!/usr/bin/env python3
"""Read official UE5.1.1 Commit.gitdeps.xml on stdin; write bounded JSON audit."""
import argparse
import json
import sys
from pathlib import Path

from ueassettool.niagara51_inventory import (GITDEPS_BLOB, UE_COMMIT, UE_REF,
                                              build_coverage, read_official_content_manifest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--motion", required=True)
    parser.add_argument("--renderers", required=True)
    parser.add_argument("--source", required=True, help="decoded Niagara summary with verified active emitter handles")
    parser.add_argument("--output", required=True)
    parser.add_argument("--existing-inventory", help="reuse a previously verified inventory; avoids re-fetching 26 MB")
    args = parser.parse_args()
    if args.existing_inventory:
        existing = json.loads(Path(args.existing_inventory).read_text())
        if existing.get("source_version") != {"tag": UE_REF, "commit": UE_COMMIT,
                                               "gitdeps_manifest_blob": GITDEPS_BLOB}:
            raise ValueError("NIAGARA_EXISTING_INVENTORY_WRONG_VERSION")
        inventory = existing.get("content_inventory", [])
        manifest = {item["path"]: item["gitdeps_sha1"] for item in inventory}
        if len(manifest) != len(inventory) or not manifest:
            raise ValueError("NIAGARA_EXISTING_INVENTORY_INVALID")
    else:
        manifest = read_official_content_manifest(sys.stdin.buffer)
    result = build_coverage(manifest, args.motion, args.renderers, args.source)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(output), "counts": result["counts"],
                      "content_family_counts": result["content_family_counts"]}))


if __name__ == "__main__":
    main()
