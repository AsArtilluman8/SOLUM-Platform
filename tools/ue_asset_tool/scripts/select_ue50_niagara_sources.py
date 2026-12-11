"""Prepare hash-verified, bounded UE5.0.0 stock Niagara acquisitions."""

import argparse
import json
from pathlib import Path

from ueassettool.versioned_niagara_selection import make_ue50_selections


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source", action="append", type=Path, required=True)
    parser.add_argument("--motion", action="append", type=Path, required=True)
    parser.add_argument("--graph-index", action="append", type=Path, default=[],
                        help="verified direct graph index; include its nested /Niagara calls")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if len(args.source) != len(args.motion):
        parser.error("each --source requires one --motion")
    selections = make_ue50_selections(args.manifest, zip(args.source, args.motion), args.graph_index)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for index, selection in enumerate(selections):
        path = args.output_dir / f"ue50_selection_{index:02d}.json"
        path.write_text(json.dumps(selection, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"selected_files": sum(len(row["selected"]) for row in selections),
                      "batches": len(selections),
                      "compressed_pack_bytes": [sum({item["pack"]["hash"]: item["pack"]["compressed_size"]
                                                  for item in row["selected"]}.values())
                                                for row in selections]}, sort_keys=True))


if __name__ == "__main__":
    main()
