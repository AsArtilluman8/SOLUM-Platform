#!/usr/bin/env python3
"""Consume safe {path,sha,size} official GitHub API entries on stdin."""
import argparse
import json
import sys
from pathlib import Path

from ueassettool.niagara51_inventory import build_cpp_owner_inventory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = build_cpp_owner_inventory(json.load(sys.stdin))
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": args.output, "family_counts": result["family_counts"]}))


if __name__ == "__main__":
    main()
