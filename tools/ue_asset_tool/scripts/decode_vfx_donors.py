#!/usr/bin/env python3
"""Manifest-driven, storage-bounded contract decoder for private UE VFX donors.

This is deliberately not an asset converter.  It indexes every package and
emits compressed semantic contracts only for VFX-relevant Niagara, Material,
Blueprint and Curve families.  Textures, meshes and audio stay in the verified
extraction tree, avoiding a second bulk copy on storage-constrained devices.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "ue_asset_tool" / "src"))

from ueassettool.contracts import (  # noqa: E402
    export_blueprint_contract,
    export_curve_contract,
    export_material_contract,
    export_niagara_contract,
)
from ueassettool.curve import CURVE_CLASSES  # noqa: E402
from ueassettool.material import MATERIAL_ROOT_CLASSES  # noqa: E402
from ueassettool.package import UnrealPackage  # noqa: E402


SCHEMA = "solum.vfx-donor-contracts/v1"
PACKAGE_SUFFIXES = {".uasset", ".umap"}


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def write_json_gzip(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=6) as target:
        json.dump(value, target, ensure_ascii=False, separators=(",", ":"))
        target.write("\n")
    temporary.replace(path)


def read_json_gzip(path: Path) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)


def contract_families(classes: set[str]) -> list[str]:
    result: list[str] = []
    if any("Niagara" in value for value in classes):
        result.append("niagara")
    if any(value in MATERIAL_ROOT_CLASSES or value.startswith("MaterialExpression") for value in classes):
        result.append("material")
    if any(
        value in ("Blueprint", "BlueprintGeneratedClass")
        or value.endswith("Blueprint")
        or value.endswith("BlueprintGeneratedClass")
        for value in classes
    ):
        result.append("blueprint")
    if any(value in CURVE_CLASSES for value in classes):
        result.append("curve")
    return result or ["foundation"]


def extraction_roots(root: Path) -> list[tuple[Path, dict[str, Any]]]:
    values = []
    for manifest_path in sorted((root / "packages").glob("*/EXTRACTION_MANIFEST.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("verification", {}).get("status") != "VERIFIED":
            raise RuntimeError(f"unverified extraction manifest: {manifest_path}")
        values.append((manifest_path.parent, manifest))
    if not values:
        raise RuntimeError("no verified extraction manifests found")
    return values


def index_packages(root: Path, donors: set[str] | None = None) -> int:
    records: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    class_counts: Counter[str] = Counter()
    engine_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    package_number = 0
    for extraction_root, manifest in extraction_roots(root):
        donor = extraction_root.name
        if donors and donor not in donors:
            continue
        files = manifest["files"]
        available = {item["path"]: item for item in files}
        for item in files:
            relative = Path(item["path"])
            if relative.suffix.lower() not in PACKAGE_SUFFIXES:
                continue
            package_number += 1
            source = extraction_root / "payload" / relative
            sidecars = {}
            for suffix in (".uexp", ".ubulk", ".uptnl", ".usmap"):
                sidecar_rel = relative.with_suffix(suffix).as_posix()
                sidecar = available.get(sidecar_rel)
                if sidecar:
                    sidecars[suffix] = {
                        "path": sidecar_rel,
                        "size": sidecar["size"],
                        "sha256": sidecar["sha256"],
                    }
            try:
                with UnrealPackage(source) as package:
                    classes = {value.class_name or "<unknown>" for value in package.exports}
                    top = [
                        {
                            "index": index,
                            "class": value.class_name,
                            "object": package.object_path(index),
                            "serial_size": value.serial_size,
                            "payload_availability": value.payload_availability,
                        }
                        for index, value in enumerate(package.exports, 1)
                        if value.is_asset
                    ]
                    saved = package.summary.saved_by_engine_version
                    compatible = package.summary.compatible_engine_version
                    package_families = contract_families(classes)
                    record = {
                        "donor": donor,
                        "relative_path": relative.as_posix(),
                        "absolute_path": str(source),
                        "size": item["size"],
                        "sha256": item["sha256"],
                        "suffix": relative.suffix.lower(),
                        "package_name": package.summary.package_name,
                        "package_version": {
                            "legacy": package.summary.legacy_file_version,
                            "ue4": package.summary.file_version_ue4,
                            "ue5": package.summary.file_version_ue5,
                            "licensee": package.summary.file_version_licensee,
                            "saved_by": saved.display if saved else None,
                            "compatible": compatible.display if compatible else None,
                            "unversioned": package.summary.unversioned,
                        },
                        "classes": sorted(classes),
                        "family": package_families[0],
                        "families": package_families,
                        "top_assets": top,
                        "export_count": len(package.exports),
                        "import_count": len(package.imports),
                        "sidecars": sidecars,
                        "index_status": "VERIFIED",
                    }
                records.append(record)
                family_counts.update(record["families"])
                engine_counts[str(record["package_version"]["saved_by"])] += 1
                class_counts.update(record["classes"])
            except Exception as exc:
                error = {
                    "donor": donor,
                    "relative_path": relative.as_posix(),
                    "absolute_path": str(source),
                    "size": item["size"],
                    "sha256": item["sha256"],
                    "index_status": "UNSUPPORTED_OR_INVALID",
                    "reason": f"{type(exc).__name__}: {exc}",
                }
                records.append(error)
                errors.append(error)
            if package_number % 100 == 0:
                print(f"INDEX_PROGRESS packages={package_number} errors={len(errors)}", flush=True)
    result = {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "totals": {
            "packages": len(records),
            "verified": sum(item.get("index_status") == "VERIFIED" for item in records),
            "errors": len(errors),
        },
        "counts": {
            "selected_donors": sorted(donors) if donors else ["ALL"],
            "families": dict(family_counts.most_common()),
            "saved_by_engine": dict(engine_counts.most_common()),
            "classes": dict(class_counts.most_common()),
        },
        "packages": records,
    }
    write_json(root / "PACKAGE_INDEX.json", result)
    write_json(root / "PACKAGE_INDEX_ERRORS.json", {"schema": SCHEMA, "errors": errors})
    print(
        f"PACKAGE_INDEX_DONE packages={len(records)} verified={result['totals']['verified']} "
        f"errors={len(errors)}"
    )
    return 0 if not errors else 3


def summarize_contract(contract: dict[str, Any]) -> dict[str, Any]:
    graph = contract.get("graph") if isinstance(contract.get("graph"), dict) else {}
    return {
        "schema": contract.get("schema"),
        "status": contract.get("status"),
        "system_count": len(contract.get("systems", [])),
        "script_count": len(contract.get("scripts", [])),
        "parameter_collection_count": len(contract.get("parameter_collections", [])),
        "material_root_count": len(contract.get("roots", [])),
        "material_parameter_count": len(contract.get("parameters", [])),
        "curve_key_count": contract.get("total_key_count", 0),
        "graph_node_count": graph.get("node_count", 0),
        "graph_edge_count": graph.get("edge_count", graph.get("link_count", 0)),
        "dependency_count": len(contract.get("dependencies", [])),
    }


def decode_contracts(
    root: Path,
    selected_family_names: set[str],
    max_packages: int | None,
    path_pattern: str | None,
) -> int:
    index_path = root / "PACKAGE_INDEX.json"
    if not index_path.is_file():
        raise RuntimeError("PACKAGE_INDEX.json missing; run index first")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    candidates = [
        item for item in index["packages"]
        if item.get("index_status") == "VERIFIED"
        and set(item.get("families") or contract_families(set(item.get("classes", [])))) & selected_family_names
    ]
    if path_pattern:
        matcher = re.compile(path_pattern, re.IGNORECASE)
        candidates = [item for item in candidates if matcher.search(item["relative_path"])]
    if max_packages is not None:
        candidates = candidates[:max_packages]
    records: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    schemas: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    for ordinal, item in enumerate(candidates, 1):
        digest = item["sha256"]
        package_families = item.get("families") or contract_families(set(item.get("classes", [])))
        selected_families = [value for value in package_families if value in selected_family_names]
        output = root / "contracts" / selected_families[0] / f"{digest[:24]}.json.gz"
        try:
            if output.is_file():
                wrapper = read_json_gzip(output)
                reused = True
            else:
                exporters = {
                    "niagara": export_niagara_contract,
                    "material": export_material_contract,
                    "blueprint": export_blueprint_contract,
                    "curve": export_curve_contract,
                }
                contracts = {
                    value: exporters[value](item["absolute_path"])
                    for value in selected_families
                }
                wrapper = {
                    "schema": SCHEMA,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "source": {
                        "donor": item["donor"],
                        "relative_path": item["relative_path"],
                        "size": item["size"],
                        "sha256": digest,
                    },
                    "families": selected_families,
                    "contracts": contracts,
                }
                write_json_gzip(output, wrapper)
                reused = False
            if "contracts" in wrapper:
                semantic_contracts = wrapper["contracts"]
            else:
                # Backward-compatible read of an early single-contract output.
                semantic = wrapper.get("contract", wrapper)
                semantic_contracts = {selected_families[0]: semantic}
            summaries = {name: summarize_contract(value) for name, value in semantic_contracts.items()}
            record = {
                "donor": item["donor"],
                "relative_path": item["relative_path"],
                "source_sha256": digest,
                "families": selected_families,
                "contract_path": str(output.relative_to(root)),
                "compressed_bytes": output.stat().st_size,
                "reused": reused,
                "contract_summaries": summaries,
            }
            records.append(record)
            for summary in summaries.values():
                schemas[str(summary["schema"])] += 1
                statuses[str(summary["status"])] += 1
        except Exception as exc:
            error = {
                "donor": item["donor"],
                "relative_path": item["relative_path"],
                "source_sha256": digest,
                "family": item["family"],
                "reason": f"{type(exc).__name__}: {exc}",
            }
            errors.append(error)
        if ordinal % 25 == 0:
            print(f"DECODE_PROGRESS done={ordinal}/{len(candidates)} errors={len(errors)}", flush=True)
    result = {
        "schema": SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "requested_families": sorted(selected_family_names),
        "candidate_count": len(candidates),
        "decoded_count": len(records),
        "error_count": len(errors),
        "schemas": dict(schemas.most_common()),
        "statuses": dict(statuses.most_common()),
        "contracts": records,
        "errors": errors,
    }
    write_json(root / "CONTRACT_INDEX.json", result)
    print(f"CONTRACT_DECODE_DONE decoded={len(records)} errors={len(errors)}")
    return 0 if not errors else 3


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "--root", type=Path,
        default=Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS"),
    )
    commands = result.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument(
        "--donors",
        help="comma-separated verified extraction directory names; omitted means all",
    )
    decode = commands.add_parser("decode")
    decode.add_argument(
        "--families", default="niagara,material,curve,blueprint",
        help="comma-separated semantic families",
    )
    decode.add_argument("--max-packages", type=int)
    decode.add_argument("--path-pattern", help="decode only matching package paths (regular expression)")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "index":
            donors = {item.strip() for item in args.donors.split(",") if item.strip()} if args.donors else None
            return index_packages(args.root, donors)
        if args.command == "decode":
            families = {item.strip() for item in args.families.split(",") if item.strip()}
            unknown = families - {"niagara", "material", "curve", "blueprint", "foundation"}
            if unknown:
                raise ValueError(f"unknown families: {sorted(unknown)}")
            return decode_contracts(args.root, families, args.max_packages, args.path_pattern)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"DONOR_DECODE_FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
