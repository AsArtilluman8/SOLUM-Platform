"""Resumable exact package-class catalog for an acquired UE VFX content pack.

File names are never treated as proof that an asset is a Niagara system.  This
catalog identifies every root from package export tables before deciding which
effects require a complete behavior/video proof.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from .errors import UEAssetError
from .package import UnrealPackage


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=".effect-catalog-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")
    temporary.replace(path)


def inspect_asset(path, pack, relative, source_hash):
    row = {"pack": pack, "relative_path": relative, "source_sha256": source_hash,
           "source_path": str(path), "state": "BLOCKED"}
    try:
        # Root class comes from the export table. Hashing every payload export
        # would turn a package-class inventory into a full semantic decode.
        with UnrealPackage(path, hash_export_payloads=False) as package:
            roots = [{"class": item.class_name, "object": package.object_path(index)}
                     for index, item in enumerate(package.exports, 1) if item.is_asset]
            if not roots:
                row.update({"state": "NO_ASSET_ROOT", "reason_code": "EXPORT_TABLE_HAS_NO_ASSET_ROOT",
                            "package_name": package.summary.package_name,
                            "engine": (package.summary.saved_by_engine_version.display
                                       if package.summary.saved_by_engine_version else None),
                            "roots": []})
                return row
            row.update({"state": "PACKAGE_CLASS_VERIFIED", "reason_code": None,
                        "package_name": package.summary.package_name,
                        "engine": (package.summary.saved_by_engine_version.display
                                   if package.summary.saved_by_engine_version else None),
                        "roots": roots})
    except (OSError, UEAssetError, ValueError) as exc:
        row["reason_code"] = "PACKAGE_CLASS_READ_FAILED:" + type(exc).__name__ + ":" + str(exc)
    return row


def build_catalog(packs, output, inspect_paths=(), checkpoint_interval=100,
                  inspect_all=False):
    """Enumerate every package, optionally class-verify the complete pack.

    A complete class pass is an explicit bounded batch operation; ordinary
    calls still defer unrelated assets. Pending rows are never counted as
    confirmed Niagara systems; verified roots remain SHA-verified.
    """
    if not isinstance(packs, dict) or len(packs) != 3 or not 1 <= checkpoint_interval <= 100:
        raise ValueError("EFFECT_CATALOG_INPUT_INVALID")
    output = Path(output)
    inspect_paths = {Path(path).resolve() for path in inspect_paths}
    try:
        previous = json.loads(output.read_text())
    except (OSError, ValueError):
        previous = {}
    old = {(row.get("pack"), row.get("relative_path")): row
           for row in previous.get("packages", [])} if previous.get("schema") == "solum.ue-vfx-effect-catalog/v1" else {}
    rows = []
    paths = []
    for name, root in sorted(packs.items()):
        root = Path(root).resolve()
        if not root.is_dir():
            raise ValueError("EFFECT_CATALOG_PACK_ROOT_MISSING:" + name)
        paths.extend((name, root, path) for path in root.rglob("*.uasset") if path.is_file())
    paths.sort(key=lambda item: (item[0], str(item[2])))
    if not paths:
        raise ValueError("EFFECT_CATALOG_NO_PACKAGES")
    if inspect_paths - {path for _, _, path in paths}:
        raise ValueError("EFFECT_CATALOG_INSPECT_PATH_OUTSIDE_PACKS")
    for index, (name, root, path) in enumerate(paths, 1):
        relative = path.relative_to(root).as_posix()
        cached = old.get((name, relative))
        if inspect_all or path in inspect_paths or (cached and cached.get("state") in
                                                   ("PACKAGE_CLASS_VERIFIED", "NO_ASSET_ROOT")):
            digest = _sha256(path)
            row = (cached if cached and cached.get("source_sha256") == digest
                   and "NO_ASSET_EXPORT" not in (cached.get("reason_code") or "")
                   and cached.get("source_path") == str(path) else
                   inspect_asset(path, name, relative, digest))
        else:
            row = {"pack": name, "relative_path": relative, "source_path": str(path),
                   "source_sha256": None, "state": "PENDING_CLASS_VERIFICATION",
                   "reason_code": "CLASS_PARSE_DEFERRED_NOT_EFFECT_CLAIM"}
        rows.append(row)
        if index % checkpoint_interval == 0 or index == len(paths):
            counts = Counter(row["state"] for row in rows)
            systems = [{"pack": row["pack"], "relative_path": row["relative_path"],
                        "source_path": row["source_path"], "source_sha256": row["source_sha256"],
                        "engine": row.get("engine"), "object": asset["object"]}
                       for row in rows if row["state"] == "PACKAGE_CLASS_VERIFIED"
                       for asset in row["roots"] if asset["class"] == "NiagaraSystem"]
            result = {"schema": "solum.ue-vfx-effect-catalog/v1",
                      "owner": "ueassettool.effect_catalog", "scanned": len(rows),
                      "total_packages": len(paths), "enumeration_complete": index == len(paths),
                      "class_verification_complete": (index == len(paths)
                          and counts["PENDING_CLASS_VERIFICATION"] == 0
                          and counts["BLOCKED"] == 0),
                      "class_verified_count": counts["PACKAGE_CLASS_VERIFIED"],
                      "no_asset_root_count": counts["NO_ASSET_ROOT"],
                      "blocked_count": counts["BLOCKED"],
                      "pending_class_count": counts["PENDING_CLASS_VERIFICATION"],
                      "niagara_system_count": len(systems), "niagara_systems": systems,
                      "packages": rows}
            _atomic_json(output, result)
    return result
