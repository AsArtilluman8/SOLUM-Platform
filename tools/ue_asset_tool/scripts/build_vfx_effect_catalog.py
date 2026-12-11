"""Read-only source package inventory; writes only its generated JSON receipt."""

import argparse
import json
from pathlib import Path

from ueassettool.effect_catalog import build_catalog
from ueassettool.effect_matrix import build_matrix


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", action="append", required=True, help="NAME=CONTENT_ROOT")
    parser.add_argument("--inspect-path", action="append", default=[],
                        help="exact .uasset path whose exported class must be verified")
    parser.add_argument("--inspect-all", action="store_true",
                        help="class-verify every package in all three packs; resumable batch")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--active-matrix", type=Path,
                        help="write source-hash active dependency matrix beside the catalog")
    parser.add_argument("--summary-root", type=Path,
                        help="existing summaries and resumable new summary cache")
    parser.add_argument("--decode-new", type=int, default=0,
                        help="maximum new Niagara roots to decode this pass (-1 for all)")
    args = parser.parse_args()
    packs = {}
    for argument in args.pack:
        name, sep, root = argument.partition("=")
        if not sep or not name or not root or name in packs:
            parser.error("--pack requires a unique NAME=CONTENT_ROOT")
        packs[name] = root
    result = build_catalog(packs, args.output, inspect_paths=args.inspect_path,
                           inspect_all=args.inspect_all)
    print(json.dumps({key: result[key] for key in (
        "scanned", "total_packages", "enumeration_complete",
        "class_verification_complete", "class_verified_count", "no_asset_root_count",
        "pending_class_count",
        "blocked_count", "niagara_system_count")}, sort_keys=True))
    if args.active_matrix:
        if not args.summary_root:
            parser.error("--active-matrix requires --summary-root")
        matrix = build_matrix(args.output, args.summary_root, args.active_matrix,
                              max_new=args.decode_new)
        print(json.dumps({key: matrix[key] for key in
                          ("confirmed_effects", "processed_effects",
                           "active_dependency_effects", "pending_effects")}, sort_keys=True))


if __name__ == "__main__":
    main()
