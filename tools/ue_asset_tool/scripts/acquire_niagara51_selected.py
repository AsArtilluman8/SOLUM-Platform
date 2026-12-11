#!/usr/bin/env python3
"""Download only selected pinned UE Niagara packs and verify extracted blobs."""
import argparse
import json
from pathlib import Path

from ueassettool.niagara51_acquire import acquire_selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--receipt", type=Path,
                        help="explicit receipt path when multiple bounded batches share a root")
    args = parser.parse_args()
    result = acquire_selected(args.metadata, args.output_root)
    receipt = args.receipt or Path(args.output_root) / "ACQUISITION_RECEIPT.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"verified": result["verified"], "assets": len(result["assets"]),
                      "bytes": sum(a["size"] for a in result["assets"]), "receipt": str(receipt)}))


if __name__ == "__main__":
    main()
