#!/usr/bin/env python3
"""Creates one bounded index over independently compiled imported material programs."""
import argparse
import json
import pathlib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("manifests", nargs="+", type=pathlib.Path)
    args = parser.parse_args()
    layers = set()
    entries = []
    for path in args.manifests:
        document = json.loads(path.read_text())
        if document.get("schema") != "solum.imported.material.wip/v1":
            raise ValueError("WIP_BUNDLE_MEMBER_SCHEMA")
        member_layers = document.get("layers")
        if not isinstance(member_layers, list) or not member_layers:
            raise ValueError("WIP_BUNDLE_MEMBER_LAYERS")
        overlap = layers.intersection(member_layers)
        if overlap:
            raise ValueError("WIP_BUNDLE_LAYER_OVERLAP:" + ",".join(sorted(overlap)))
        layers.update(member_layers)
        program = document.get("programPath")
        if not isinstance(program, str) or not program.endswith("/program.filamat"):
            raise ValueError("WIP_BUNDLE_PROGRAM_PATH")
        prefix = program.removesuffix("/program.filamat")
        entries.append(prefix + "/manifest.json")
    args.output.write_text(json.dumps({
        "schema": "solum.imported.material.wip-bundle/v1",
        "diagnosticOnly": True,
        "bindings": entries,
        "layers": sorted(layers),
    }, indent=2) + "\n")
    print("WIP_MATERIAL_BUNDLE=READY BINDINGS=" + str(len(entries))
          + " LAYERS=" + str(len(layers)))


if __name__ == "__main__":
    main()
