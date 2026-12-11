#!/usr/bin/env python3
"""Fail-closed retention for SOLUM-generated run directories.

Only immediate children of explicitly allowed roots that contain a valid
.solum-artifact.json manifest are eligible. Unknown directories are never
deleted.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ".solum-artifact.json"
SCHEMA = "solum.generated-artifact/v1"
DEFAULT_KEEP_LAST = 2
DEFAULT_MAX_BYTES = 1024 * 1024 * 1024
FAMILY_RE = re.compile(r"^[a-z][a-z0-9_-]{2,63}$")
ALLOWED_ROOTS = {
    "research_cache": ROOT / "_work" / "research_cache",
    "diagnostics_latest": Path(
        "/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest"
    ),
}


class RetentionError(RuntimeError):
    pass


def _size(path: Path) -> int:
    total = 0
    for base, directories, files in os.walk(path, followlinks=False):
        directories[:] = [
            name for name in directories if not (Path(base) / name).is_symlink()
        ]
        for name in files:
            item = Path(base) / name
            if not item.is_symlink():
                total += item.stat().st_size
    return total


def _validate_root(root: Path) -> Path:
    resolved = root.resolve()
    if not resolved.is_dir() or root.is_symlink():
        raise RetentionError("ROOT_NOT_SAFE")
    return resolved


def _validate_candidate(root: Path, candidate: Path) -> Path:
    root = _validate_root(root)
    if candidate.is_symlink():
        raise RetentionError("CANDIDATE_SYMLINK")
    resolved = candidate.resolve()
    if resolved.parent != root or not resolved.is_dir():
        raise RetentionError("CANDIDATE_NOT_IMMEDIATE_CHILD")
    return resolved


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    temporary.replace(path)


def register_artifact(
    output: Path,
    family: str,
    status: str,
    evidence: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    *,
    allowed_root: Path | None = None,
) -> dict[str, Any]:
    if not FAMILY_RE.fullmatch(family):
        raise RetentionError("FAMILY_INVALID")
    if status not in {"PASS", "FAIL", "INCOMPLETE"}:
        raise RetentionError("STATUS_INVALID")
    root = allowed_root or ALLOWED_ROOTS["research_cache"]
    output = _validate_candidate(root, output)
    relative_evidence = []
    for item in evidence or []:
        relative = Path(item)
        if relative.is_absolute() or ".." in relative.parts:
            raise RetentionError("EVIDENCE_PATH_INVALID")
        relative_evidence.append(relative.as_posix())
    payload = {
        "schema": SCHEMA,
        "family": family,
        "status": status,
        "createdAtNs": time.time_ns(),
        "pinned": (output / ".keep").exists(),
        "evidence": relative_evidence[:16],
        "metadata": metadata or {},
    }
    _atomic_json(output / MANIFEST, payload)
    return payload


def _entry(root: Path, candidate: Path, expected_family: str) -> dict[str, Any] | None:
    try:
        candidate = _validate_candidate(root, candidate)
        manifest_path = candidate / MANIFEST
        if not manifest_path.is_file() or manifest_path.is_symlink():
            return None
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("schema") != SCHEMA or manifest.get("family") != expected_family:
            return None
        created = int(manifest.get("createdAtNs", 0))
        if created <= 0:
            return None
        return {
            "path": candidate,
            "createdAtNs": created,
            "status": manifest.get("status", "UNKNOWN"),
            "pinned": bool(manifest.get("pinned")) or (candidate / ".keep").exists(),
            "bytes": _size(candidate),
        }
    except (OSError, ValueError, json.JSONDecodeError, RetentionError):
        return None


def retention_plan(
    root: Path,
    family: str,
    *,
    current: Path | None = None,
    keep_last: int = DEFAULT_KEEP_LAST,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> dict[str, Any]:
    root = _validate_root(root)
    if not FAMILY_RE.fullmatch(family):
        raise RetentionError("FAMILY_INVALID")
    if keep_last < 1 or keep_last > 20:
        raise RetentionError("KEEP_LAST_INVALID")
    if max_bytes < 1024:
        raise RetentionError("MAX_BYTES_INVALID")
    current_resolved = current.resolve() if current else None
    entries = []
    unregistered = 0
    for candidate in root.iterdir():
        if not candidate.is_dir() or candidate.is_symlink():
            continue
        item = _entry(root, candidate, family)
        if item is None:
            unregistered += 1
        else:
            item["current"] = item["path"] == current_resolved
            entries.append(item)
    entries.sort(key=lambda item: item["createdAtNs"], reverse=True)
    keep_paths = {item["path"] for item in entries[:keep_last]}
    keep_paths.update(
        item["path"] for item in entries if item["pinned"] or item["current"]
    )
    delete = [item for item in entries if item["path"] not in keep_paths]
    retained = [item for item in entries if item["path"] in keep_paths]
    retained_bytes = sum(item["bytes"] for item in retained)
    for item in sorted(retained, key=lambda row: row["createdAtNs"]):
        if retained_bytes <= max_bytes:
            break
        if item["pinned"] or item["current"]:
            continue
        survivors = [row for row in retained if row not in delete and row != item]
        if not survivors:
            continue
        delete.append(item)
        retained_bytes -= item["bytes"]
    delete_paths = {item["path"] for item in delete}
    rows = []
    for item in entries:
        rows.append({
            "path": str(item["path"]),
            "bytes": item["bytes"],
            "status": item["status"],
            "pinned": item["pinned"],
            "current": item["current"],
            "action": "DELETE" if item["path"] in delete_paths else "KEEP",
        })
    return {
        "schema": "solum.artifact-retention-plan/v1",
        "root": str(root),
        "family": family,
        "keepLast": keep_last,
        "maxBytes": max_bytes,
        "registeredCount": len(entries),
        "unregisteredDirectoryCount": unregistered,
        "registeredBytes": sum(item["bytes"] for item in entries),
        "deleteBytes": sum(item["bytes"] for item in delete),
        "rows": rows,
    }


def apply_plan(plan: dict[str, Any], *, confirmed: bool) -> dict[str, Any]:
    if not confirmed:
        return {**plan, "mode": "DRY_RUN", "deleted": []}
    root = _validate_root(Path(plan["root"]))
    family = str(plan["family"])
    deleted = []
    for row in plan["rows"]:
        if row["action"] != "DELETE":
            continue
        candidate = _validate_candidate(root, Path(row["path"]))
        entry = _entry(root, candidate, family)
        if entry is None or entry["pinned"] or row.get("current"):
            raise RetentionError("DELETE_REVALIDATION_FAILED")
        shutil.rmtree(candidate)
        deleted.append(str(candidate))
    return {**plan, "mode": "APPLIED", "deleted": deleted}


def cli(arguments: dict[str, Any]) -> dict[str, Any]:
    root_key = str(arguments.get("root", "research_cache"))
    if root_key not in ALLOWED_ROOTS:
        raise RetentionError("ROOT_KEY_INVALID")
    family = str(arguments.get("family", "field_closed_loop"))
    plan = retention_plan(
        ALLOWED_ROOTS[root_key],
        family,
        keep_last=int(arguments.get("keepLast", DEFAULT_KEEP_LAST)),
        max_bytes=int(arguments.get("maxBytes", DEFAULT_MAX_BYTES)),
    )
    return apply_plan(plan, confirmed=arguments.get("confirmed") is True)


def main() -> int:
    arguments = (
        json.loads(sys.argv[2])
        if len(sys.argv) == 3 and sys.argv[1] == "--json"
        else {}
    )
    try:
        print(json.dumps(cli(arguments), ensure_ascii=False, indent=2))
        return 0
    except (RetentionError, OSError, ValueError) as error:
        print(json.dumps({
            "status": "ERROR",
            "owner": "SolumArtifactRetention",
            "reasonCode": str(error),
            "inputState": {"arguments": arguments},
            "expected": "registered immediate-child generated artefact",
            "actual": "retention rejected",
            "actionTaken": "NONE",
        }, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
