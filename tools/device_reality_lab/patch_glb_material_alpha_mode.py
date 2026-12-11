#!/usr/bin/env python3
"""Create a bounded GLB material-alpha probe without touching the source asset."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import struct


JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--material", action="append", required=True)
    parser.add_argument("--from-mode", default="MASK")
    parser.add_argument("--to-mode", default="OPAQUE")
    args = parser.parse_args()

    source = pathlib.Path(args.input).resolve()
    output = pathlib.Path(args.output).resolve()
    names = set(args.material)
    if source == output or not source.is_file():
        raise ValueError("glb_alpha_probe_input_output_invalid")

    with source.open("rb") as stream:
        magic, version, total = struct.unpack("<4sII", stream.read(12))
        if magic != b"glTF" or version != 2 or total != source.stat().st_size:
            raise ValueError("glb_header_invalid")
        chunks: list[tuple[int, int, int]] = []
        while stream.tell() < total:
            length, chunk_type = struct.unpack("<II", stream.read(8))
            offset = stream.tell()
            chunks.append((chunk_type, offset, length))
            stream.seek(length, 1)
        json_chunks = [item for item in chunks if item[0] == JSON_CHUNK]
        if len(json_chunks) != 1:
            raise ValueError("glb_json_chunk_count_invalid")
        _, json_offset, json_length = json_chunks[0]
        stream.seek(json_offset)
        document = json.loads(stream.read(json_length).rstrip(b" \x00"))

    changed: list[str] = []
    for material in document.get("materials", []):
        name = material.get("name", "")
        if name not in names:
            continue
        actual = material.get("alphaMode", "OPAQUE")
        if actual != args.from_mode:
            raise ValueError(f"material_alpha_mode_mismatch:{name}:{actual}")
        material["alphaMode"] = args.to_mode
        material.pop("alphaCutoff", None)
        changed.append(name)
    if set(changed) != names:
        raise ValueError(f"material_set_mismatch:expected={sorted(names)}:actual={sorted(changed)}")

    encoded = json.dumps(
        document, ensure_ascii=False, separators=(",", ":"), sort_keys=False
    ).encode("utf-8")
    encoded += b" " * ((-len(encoded)) % 4)
    output.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as source_stream, output.open("wb") as output_stream:
        # One rewritten JSON chunk followed by all non-JSON chunks byte-for-byte.
        new_total = 12 + 8 + len(encoded) + sum(8 + item[2] for item in chunks
                                                if item[0] != JSON_CHUNK)
        output_stream.write(struct.pack("<4sII", b"glTF", 2, new_total))
        output_stream.write(struct.pack("<II", len(encoded), JSON_CHUNK))
        output_stream.write(encoded)
        for chunk_type, offset, length in chunks:
            if chunk_type == JSON_CHUNK:
                continue
            output_stream.write(struct.pack("<II", length, chunk_type))
            source_stream.seek(offset)
            remaining = length
            while remaining:
                block = source_stream.read(min(1024 * 1024, remaining))
                if not block:
                    raise IOError("glb_chunk_copy_truncated")
                output_stream.write(block)
                remaining -= len(block)

    print("GLB_ALPHA_PROBE=PASS")
    print("CHANGED_MATERIALS=" + ",".join(changed))
    print("SOURCE_SHA256=" + sha256(source))
    print("OUTPUT_SHA256=" + sha256(output))
    print("OUTPUT_BYTES=" + str(output.stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
