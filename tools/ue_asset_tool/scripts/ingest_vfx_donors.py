#!/usr/bin/env python3
"""Bounded archive ingest for private UE VFX donor packages.

The script never treats an archive filename as UE/version truth.  It records an
integrity checked inventory, extracts one archive into a temporary sibling,
verifies every regular member by relative path and size, writes SHA-256
provenance for the extracted files, and only then permits deletion of the exact
source archive.  Semantic package decoding is a separate stage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


SCHEMA = "solum.vfx-donor-ingest/v1"
BUFFER_SIZE = 4 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(BUFFER_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def slug(path: Path) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", path.stem.lower()).strip("_")
    return value[:80] or hashlib.sha256(path.name.encode()).hexdigest()[:16]


def safe_relative(name: str) -> Path:
    normalized = name.replace("\\", "/")
    value = PurePosixPath(normalized)
    if (
        not value.parts
        or value.is_absolute()
        or ".." in value.parts
        or any(part in ("", ".") for part in value.parts)
        or ":" in value.parts[0]
    ):
        raise ValueError(f"unsafe archive member: {name!r}")
    return Path(*value.parts)


def seven_zip() -> str:
    executable = shutil.which("7z")
    if not executable:
        raise RuntimeError("7z executable is unavailable")
    return executable


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def list_archive(path: Path) -> list[dict[str, Any]]:
    result = run([seven_zip(), "l", "-slt", "--", str(path)])
    if result.returncode != 0:
        raise RuntimeError(f"7z list failed ({result.returncode}): {result.stdout[-2000:]}")
    in_entries = False
    block: dict[str, str] = {}
    entries: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal block
        if not block or "Path" not in block:
            block = {}
            return
        relative = safe_relative(block["Path"])
        is_dir = block.get("Folder") == "+" or block["Path"].endswith(("/", "\\"))
        entries.append(
            {
                "path": relative.as_posix(),
                "size": int(block.get("Size", "0") or 0),
                "packed_size": int(block.get("Packed Size", "0") or 0),
                "is_dir": is_dir,
                "encrypted": block.get("Encrypted") == "+",
                "crc": block.get("CRC"),
                "modified": block.get("Modified"),
                "method": block.get("Method"),
            }
        )
        block = {}

    for line in result.stdout.splitlines():
        if line == "----------":
            in_entries = True
            continue
        if not in_entries:
            continue
        if not line:
            flush()
            continue
        if " = " in line:
            key, value = line.split(" = ", 1)
            block[key] = value
    flush()
    if not entries:
        raise RuntimeError("archive contains no listed entries")
    return entries


def hints(entries: list[dict[str, Any]]) -> dict[str, Any]:
    files = [item for item in entries if not item["is_dir"]]
    extensions = Counter(Path(item["path"]).suffix.lower() or "<none>" for item in files)
    top = Counter(Path(item["path"]).parts[0] for item in files)
    wanted_suffixes = (".uproject", ".uplugin", ".ini", ".md", ".txt", ".pdf")
    candidates = [
        item["path"] for item in files
        if Path(item["path"]).suffix.lower() in wanted_suffixes
        or "/config/" in f"/{item['path'].lower()}"
    ]
    return {
        "extensions": dict(extensions.most_common()),
        "top_level": dict(top.most_common()),
        "version_license_doc_candidates": candidates[:500],
    }


def inventory_archive(path: Path, test: bool) -> dict[str, Any]:
    entries = list_archive(path)
    test_result: dict[str, Any] = {"performed": False, "passed": None}
    if test:
        result = run([seven_zip(), "t", "-y", "--", str(path)])
        test_result = {
            "performed": True,
            "passed": result.returncode == 0,
            "exit_code": result.returncode,
            "tail": result.stdout[-2000:],
        }
        if result.returncode != 0:
            raise RuntimeError(f"archive integrity test failed: {path}\n{result.stdout[-2000:]}")
    files = [item for item in entries if not item["is_dir"]]
    return {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "archive": {
            "path": str(path),
            "name": path.name,
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        },
        "integrity_test": test_result,
        "file_count": len(files),
        "directory_count": len(entries) - len(files),
        "unpacked_bytes": sum(int(item["size"]) for item in files),
        "encrypted_entries": sum(bool(item["encrypted"]) for item in files),
        "hints": hints(entries),
        "entries": entries,
    }


def inventory(paths: list[Path], output_root: Path, test: bool) -> int:
    records = []
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
        record = inventory_archive(path, test=test)
        records.append(record)
        write_json(output_root / "inventory" / f"{slug(path)}.json", record)
        print(
            f"INVENTORY_PASS archive={path.name!r} files={record['file_count']} "
            f"unpacked={record['unpacked_bytes']} sha256={record['archive']['sha256']}"
        )
    summary = {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "archives": [
            {
                "name": item["archive"]["name"],
                "path": item["archive"]["path"],
                "size": item["archive"]["size"],
                "sha256": item["archive"]["sha256"],
                "file_count": item["file_count"],
                "unpacked_bytes": item["unpacked_bytes"],
                "integrity_passed": item["integrity_test"]["passed"],
            }
            for item in records
        ],
    }
    summary["total_archive_bytes"] = sum(item["archive"]["size"] for item in records)
    summary["total_unpacked_bytes"] = sum(item["unpacked_bytes"] for item in records)
    write_json(output_root / "INVENTORY.json", summary)
    return 0


def load_or_create_inventory(path: Path, output_root: Path) -> dict[str, Any]:
    target = output_root / "inventory" / f"{slug(path)}.json"
    if target.is_file():
        record = json.loads(target.read_text(encoding="utf-8"))
        if (
            record.get("archive", {}).get("size") == path.stat().st_size
            and record.get("archive", {}).get("sha256") == sha256_file(path)
            and record.get("integrity_test", {}).get("passed") is True
        ):
            return record
    record = inventory_archive(path, test=True)
    write_json(target, record)
    return record


def extract_one(path: Path, output_root: Path, delete_source: bool) -> int:
    record = load_or_create_inventory(path, output_root)
    name = slug(path)
    final_root = output_root / "packages" / name
    temporary_root = output_root / "packages" / f".{name}.extracting"
    if final_root.exists() or temporary_root.exists():
        raise RuntimeError(f"refusing to overwrite existing extraction target: {final_root}")
    free = shutil.disk_usage(output_root if output_root.exists() else output_root.parent).free
    required = int(record["unpacked_bytes"]) + 64 * 1024 * 1024
    if free < required:
        raise RuntimeError(f"insufficient free storage: free={free}, required={required}")
    payload_root = temporary_root / "payload"
    payload_root.mkdir(parents=True)
    result = run([seven_zip(), "x", "-y", "-bb0", f"-o{payload_root}", "--", str(path)])
    if result.returncode != 0:
        raise RuntimeError(f"7z extract failed ({result.returncode}): {result.stdout[-4000:]}")

    expected = {item["path"]: item for item in record["entries"] if not item["is_dir"]}
    actual_paths = sorted(item for item in payload_root.rglob("*") if item.is_file())
    actual_rel = {item.relative_to(payload_root).as_posix(): item for item in actual_paths}
    missing = sorted(set(expected) - set(actual_rel))
    extra = sorted(set(actual_rel) - set(expected))
    wrong_sizes = [
        {"path": rel, "expected": expected[rel]["size"], "actual": actual_rel[rel].stat().st_size}
        for rel in sorted(set(expected) & set(actual_rel))
        if int(expected[rel]["size"]) != actual_rel[rel].stat().st_size
    ]
    if missing or extra or wrong_sizes:
        raise RuntimeError(
            f"extraction verification failed: missing={missing[:5]} extra={extra[:5]} "
            f"wrong_sizes={wrong_sizes[:5]}"
        )
    files = []
    for rel, item in sorted(actual_rel.items()):
        files.append({"path": rel, "size": item.stat().st_size, "sha256": sha256_file(item)})
    manifest = {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_archive": record["archive"],
        "source_integrity_test": record["integrity_test"],
        "verification": {
            "status": "VERIFIED",
            "expected_files": len(expected),
            "actual_files": len(actual_rel),
            "expected_bytes": sum(int(item["size"]) for item in expected.values()),
            "actual_bytes": sum(item.stat().st_size for item in actual_paths),
            "missing": [],
            "extra": [],
            "wrong_sizes": [],
        },
        "files": files,
    }
    write_json(temporary_root / "EXTRACTION_MANIFEST.json", manifest)
    temporary_root.replace(final_root)
    deleted = False
    if delete_source:
        # Only the exact inventoried source is removed, after the verified tree
        # and its durable manifest have been atomically published.
        if path.stat().st_size != record["archive"]["size"] or sha256_file(path) != record["archive"]["sha256"]:
            raise RuntimeError("source archive changed after extraction; refusing deletion")
        path.unlink()
        deleted = True
    print(
        f"EXTRACTION_VERIFIED archive={record['archive']['name']!r} target={final_root} "
        f"files={len(files)} bytes={manifest['verification']['actual_bytes']} source_deleted={deleted}"
    )
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "--output-root",
        type=Path,
        default=Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS"),
    )
    commands = result.add_subparsers(dest="command", required=True)
    inv = commands.add_parser("inventory")
    inv.add_argument("archives", nargs="+", type=Path)
    inv.add_argument("--test", action="store_true", help="also run 7z integrity test")
    one = commands.add_parser("extract-one")
    one.add_argument("archive", type=Path)
    one.add_argument("--delete-source-after-verify", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "inventory":
            return inventory(args.archives, args.output_root, args.test)
        if args.command == "extract-one":
            return extract_one(args.archive, args.output_root, args.delete_source_after_verify)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"INGEST_FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
