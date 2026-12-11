#!/usr/bin/env python3
"""Join saved UE5.1.1 compiled DI owners to Editor-observed default DI objects.

This proves selected *default* object identity only. Host/user overrides, GPU binding,
execution order, and original UE5.0 behavior remain separate questions.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tarfile


ORIGINAL_SHA256 = "ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def unique_default(entries: list[dict], owner: str, allowed_namespaces: tuple[str, ...] = ()) -> list[dict]:
    exact = [entry for entry in entries if entry["name"] == owner]
    if exact or not owner.startswith("Emitter."):
        return exact
    # Compiled HLSL uses Emitter.*; cached defaults use the emitter's real
    # namespace. Permit only the Editor-selected emitter name or its exact
    # script-instance alias (which sometimes differs by capitalization).
    suffix = owner[len("Emitter"):]
    return [entry for entry in entries if entry["name"].endswith(suffix)
            and entry["name"][:-len(suffix)] in allowed_namespaces]


def run(requirements: dict, archive_path: Path, receipt: dict, index: dict,
        input_manifest: dict) -> dict:
    assert requirements["authority"]["editor_export_archive_sha256"] == ORIGINAL_SHA256
    assert index["schema"] == "SOLUM_UE51_STAGE2_DI_ONLY_V1"
    assert index["engine_version"] == "5.1.1-23901901+++UE5+Release-5.1"
    assert index["counts"]["systems"] == index["counts"]["targets"] == 50
    assert index["counts"]["materials"] == 0 and not index["errors"]
    assert receipt["editor_exit"] == 0 and receipt["input_files_unchanged"] is True
    assert index["input_archive_sha256"] == receipt["input_archive_sha256"] == input_manifest["archive_sha256"]

    rows = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.startswith("stage2/systems_di/"):
                continue
            if not member.name.endswith(".json"):
                raise ValueError("UNEXPECTED_DI_ARCHIVE_MEMBER:" + member.name)
            row = json.load(archive.extractfile(member))
            path = row["system"]
            if path in rows or row["status"] != "OBSERVED":
                raise ValueError("DUPLICATE_OR_INVALID_SYSTEM:" + path)
            rows[path] = row

    expected = {row["asset_path"] for row in input_manifest["roots"]}
    if len(expected) != 50 or set(rows) != expected:
        raise ValueError("DI_SYSTEM_ROOT_SET_MISMATCH")

    compiled = requirements["stage2_compiled_domain_inventory"]["per_effect"]
    effects = {row["asset_path"]: row for row in requirements["effects"]}
    if set(compiled) != expected:
        raise ValueError("COMPILED_SYSTEM_ROOT_SET_MISMATCH")
    totals = Counter()
    compiled_user_ptr_indices, external_user_ptr_indices = Counter(), Counter()
    external_classes = Counter()
    per_effect = {}
    for path in sorted(expected):
        stages = {(stage["script"], stage["version"]): stage for stage in rows[path]["stages"]}
        emitter_names = {emitter["instance"]: emitter["name"] for emitter in effects[path]["emitters"]}
        counts, classes, effect_external_classes = Counter(), Counter(), Counter()
        for program in compiled[path]["program_bindings"]:
            script, version = program["script"].rsplit("@", 1)
            stage = stages.get((script, version))
            if stage is None:
                raise ValueError("COMPILED_STAGE_NOT_IN_DI_EXPORT:" + program["script"])
            instance = script.rsplit(".", 1)[0]
            alias = re.sub(r"_[0-9]+$", "", instance.split(":", 1)[-1])
            namespaces = tuple(name for name in (emitter_names.get(instance), alias)
                               if name is not None)
            entries = stage["cached_default_data_interfaces"]
            for owner, klass in program["di_owners"]:
                found = [item for item in unique_default(entries, owner, namespaces) if item["class"] == klass]
                if len(found) != 1 or not found[0].get("object"):
                    raise ValueError("DI_DEFAULT_NOT_UNIQUE:" + program["script"] + ":" + owner)
                counts["compiled_di_default_bound"] += 1
                classes[klass] += 1
                compiled_user_ptr_indices[str(found[0]["user_ptr_index"])] += 1
            for function, owner in program["external_calls"]:
                if owner == "FastPathLibrary" and function == "FastMatrixToQuaternion":
                    counts["non_di_fastpath_calls"] += 1
                    continue
                found = unique_default(entries, owner, namespaces)
                if len(found) != 1:
                    raise ValueError("EXTERNAL_DEFAULT_NOT_UNIQUE:" + program["script"] + ":" + function + ":" + owner)
                counts["external_di_default_bound"] += 1
                klass = found[0]["class"]
                effect_external_classes[klass] += 1
                external_classes[klass] += 1
                external_user_ptr_indices[str(found[0]["user_ptr_index"])] += 1
        totals.update(counts)
        per_effect[path] = {"counts": dict(counts), "di_classes": dict(sorted(classes.items())),
                            "external_di_classes": dict(sorted(effect_external_classes.items())),
                            "status": "COMPILED_DEFAULT_DI_OBJECTS_BOUND_ONLY"}

    if totals["compiled_di_default_bound"] != 2155 or totals["non_di_fastpath_calls"] != 5:
        raise ValueError("DI_JOIN_COUNT_CHANGED:" + str(dict(totals)))
    return {
        "status": "COMPILED_DEFAULT_DI_OBJECTS_BOUND_ONLY",
        "source": "UE Editor 5.1.1 selected compiled scripts + cached default DI objects",
        "input_archive_sha256": index["input_archive_sha256"],
        "di_archive_sha256": sha(archive_path),
        "systems": len(rows),
        "counts": dict(totals),
        "compiled_di_user_ptr_indices": dict(sorted(compiled_user_ptr_indices.items())),
        "external_di_user_ptr_indices": dict(sorted(external_user_ptr_indices.items())),
        "external_di_classes": dict(sorted(external_classes.items())),
        "per_effect": per_effect,
        "limits": ["Default DI objects only; component/user parameter overrides are external inputs",
                   "Does not prove actual host activation, GPU/CPU execution, or original UE5.0 parity",
                   "Five FastMatrixToQuaternion calls belong to FastPathLibrary, not a DI object"],
    }


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--di-dir", type=Path, required=True)
    parser.add_argument("--input-manifest", type=Path, required=True)
    args = parser.parse_args()
    archive = args.di_dir / "stage2_final_acquisition.tar.gz"
    receipt = json.loads((args.di_dir / "stage2_final_acquisition_receipt.json").read_text())
    index = json.loads((args.di_dir / "stage2_final_acquisition_index.json").read_text())
    for name, info in receipt["output_files"].items():
        path = args.di_dir / name
        if not path.is_file() or path.stat().st_size != info["bytes"] or sha(path) != info["sha256"]:
            raise ValueError("DI_OUTPUT_HASH_MISMATCH:" + name)
    requirements = json.loads(args.requirements.read_text())
    result = run(requirements, archive, receipt, index,
                 json.loads(args.input_manifest.read_text()))
    requirements["stage2_di_default_binding_closure"] = result
    gate = requirements["stage2_completion_gate"]
    closed = gate["known_blocker_families"]["closed_source_analysis"]
    closed[:] = [item for item in closed if item.get("reason") != "COMPILED_DEFAULT_DI_OBJECT_IDENTITY"]
    closed.append({"reason": "COMPILED_DEFAULT_DI_OBJECT_IDENTITY", "bindings": 2155,
                   "scope_limit": "Selected compiled defaults, not host/user overrides or actual execution"})
    gate["independent_domain_counts"]["compiled_di_default_bound"] = 2155
    gate["independent_domain_counts"]["unique_external_di_default_bound"] = 1642
    pending = args.requirements.with_suffix(".json.di_pending")
    pending.write_text(json.dumps(requirements, ensure_ascii=False, indent=2) + "\n")
    pending.replace(args.requirements)
    print(json.dumps({"status": result["status"], "systems": result["systems"],
                      "counts": result["counts"]}))


if __name__ == "__main__":
    main()
