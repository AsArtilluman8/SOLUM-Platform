"""Source-identity inventory for versioned Niagara functions used by one effect.

Presence and SHA are acquisition facts, not executable Niagara semantics. This
stage supplies the later generic graph compiler without asset-name branches.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path


def _sha256(path):
    state = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            state.update(block)
    return state.hexdigest()


def _game_content_root(source):
    parts = Path(source).resolve().parts
    indexes = [index for index, part in enumerate(parts) if part == "Content"]
    return Path(*parts[:indexes[0] + 1]) if len(indexes) == 1 else None


def _package_path(identity, game_content, mount_roots):
    if not isinstance(identity, str) or not identity.startswith("/"):
        return None, "MODULE_IDENTITY_INVALID"
    package, dot, object_name = identity.rpartition(".")
    parts = package.strip("/").split("/")
    if (not dot or len(parts) < 2 or object_name.casefold() != parts[-1].casefold()
            or any(part in ("", ".", "..") or "\\" in part for part in parts)):
        return None, "MODULE_IDENTITY_INVALID"
    mount = parts[0]
    # Different Marketplace packs may share /Game while living in different
    # physical roots. Use the longest explicit namespace, not an asset name.
    matches = [(len(key.split("/")), value) for key, value in (mount_roots or {}).items()
               if isinstance(key, str) and key.split("/") == parts[:len(key.split("/"))]]
    prefix_length, root = max(matches, default=(1, None), key=lambda row: row[0])
    if root is None and mount == "Game":
        root = game_content
        prefix_length = 1
    if root is None:
        return None, "MODULE_SOURCE_MOUNT_UNAVAILABLE"
    root = Path(root).resolve()
    candidate = root.joinpath(*parts[prefix_length:]).with_suffix(".uasset").resolve()
    if root not in candidate.parents:
        return None, "MODULE_SOURCE_OUTSIDE_MOUNT"
    if not candidate.is_file():
        return None, "MODULE_SOURCE_PACKAGE_NOT_FOUND"
    return candidate, None


def inventory_module_sources(motion, source, mount_roots=None):
    if motion.get("schema") != "solum.niagara-motion-bindings/v2":
        raise ValueError("MODULE_INVENTORY_MOTION_SCHEMA_INVALID")
    game_content = _game_content_root(source)
    occurrences = Counter()
    missing_identity = 0
    for stage in motion.get("stages", []):
        for call in stage.get("function_calls", []):
            identity = call.get("function_script")
            if not identity:
                missing_identity += 1
                continue
            occurrences[(identity, call.get("selected_script_version"))] += 1
    rows = []
    reasons = Counter()
    local_sources = set(motion.get("local_function_sources", []))
    local_sha = None
    for (identity, version), count in sorted(occurrences.items(), key=lambda item: (item[0][0], str(item[0][1]))):
        if identity in local_sources:
            path, reason = Path(source), None
            if not path.is_file():
                path, reason = None, "MODULE_LOCAL_SOURCE_PACKAGE_UNAVAILABLE"
            elif local_sha is None:
                local_sha = _sha256(path)
        else:
            path, reason = _package_path(identity, game_content, mount_roots)
        if reason:
            reasons[reason] += 1
        rows.append({"identity": identity, "selected_script_version": version,
                     "call_count": count, "source_path": str(path) if path else None,
                     "source_sha256": (local_sha if identity in local_sources else _sha256(path))
                         if path else None,
                     "source_scope": "SAME_PACKAGE" if identity in local_sources else "MOUNT_PACKAGE",
                     "state": "PRESENT_HASHED_GRAPH_UNVERIFIED" if path else "BLOCKED",
                     "reason_code": reason or "MODULE_GRAPH_NOT_LOWERED"})
    if missing_identity:
        reasons["MODULE_CALL_SOURCE_IDENTITY_MISSING"] += missing_identity
    return {"schema": "solum.niagara-module-sources/v1",
            "owner": "ueassettool.module_sources",
            "function_count": len(rows),
            "present_hashed_count": sum(row["source_path"] is not None for row in rows),
            "missing_identity_call_count": missing_identity,
            "blocker_counts": dict(sorted(reasons.items())),
            "transitive_graph_closure": "NOT_YET_COMPILED",
            "executable": False,
            "functions": rows}


def inventory_nested_module_sources(progress, source, mount_roots=None):
    """Inventory direct callees of already verified module IR, without guessing semantics.

    The result can feed the same versioned graph compiler on a later bounded
    cycle.  This does not certify call-site bindings or an executable effect.
    """
    if progress.get("schema") != "solum.niagara-module-graph-progress/v1":
        raise ValueError("NESTED_INVENTORY_PROGRESS_SCHEMA_INVALID")
    game_content = _game_content_root(source)
    occurrences = Counter()
    signature_occurrences = Counter()
    missing_identity = 0
    for row in progress.get("functions", []):
        if row["state"] != "STRUCTURAL_IR_READY":
            continue
        artifact = json.loads(Path(row["artifact"]).read_text())
        if (artifact.get("state") != "STRUCTURAL_IR_READY"
                or artifact.get("source_sha256") != row["source_sha256"]
                or artifact.get("identity") != row["identity"]
                or artifact.get("selected_script_version") != row["selected_script_version"]):
            raise ValueError("NESTED_INVENTORY_GRAPH_RECEIPT_MISMATCH")
        for node in artifact["graph"]["nodes"]:
            if node["kind"] != "NiagaraNodeFunctionCall":
                continue
            identity = node.get("function_script")
            if identity:
                occurrences[identity, node.get("selected_script_version")] += 1
            elif isinstance(node.get("signature", {}).get("name"), str):
                signature = node["signature"]
                signature_occurrences[signature["name"], signature.get("member_function")] += 1
            else:
                missing_identity += 1
    rows = []
    reasons = Counter()
    for (identity, version), count in sorted(occurrences.items(), key=lambda item: (item[0][0], str(item[0][1]))):
        path, reason = _package_path(identity, game_content, mount_roots)
        if reason:
            reasons[reason] += 1
        rows.append({"identity": identity, "selected_script_version": version,
                     "call_count": count, "source_path": str(path) if path else None,
                     "source_sha256": _sha256(path) if path else None,
                     "state": "PRESENT_HASHED_GRAPH_UNVERIFIED" if path else "BLOCKED",
                     "reason_code": reason or "MODULE_GRAPH_NOT_LOWERED"})
    if missing_identity:
        reasons["MODULE_CALL_SOURCE_IDENTITY_MISSING"] += missing_identity
    if signature_occurrences:
        reasons["MODULE_SIGNATURE_SEMANTICS_UNVERIFIED"] += sum(signature_occurrences.values())
    return {"schema": "solum.niagara-module-sources/v1",
            "owner": "ueassettool.module_sources.nested",
            "function_count": len(rows),
            "present_hashed_count": sum(row["source_path"] is not None for row in rows),
            "missing_identity_call_count": missing_identity,
            "signature_call_count": sum(signature_occurrences.values()),
            "signature_calls": [
                {"name": name, "member_function": member, "call_count": count,
                 "state": "SIGNATURE_SEMANTICS_UNVERIFIED"}
                for (name, member), count in sorted(signature_occurrences.items(),
                                                    key=lambda row: (row[0][0], str(row[0][1])))],
            "blocker_counts": dict(sorted(reasons.items())),
            "transitive_graph_closure": "ONE_LEVEL_INVENTORIED_NOT_EXECUTABLE",
            "executable": False, "functions": rows}


def merge_module_inventories(inventories):
    """Share one exact-version graph compile across effects, rejecting collisions."""
    merged = {}
    missing_identity_calls = 0
    for inventory in inventories:
        if inventory.get("schema") != "solum.niagara-module-sources/v1":
            raise ValueError("MODULE_MERGE_SCHEMA_INVALID")
        missing_identity_calls += inventory.get("missing_identity_call_count", 0)
        for row in inventory["functions"]:
            key = (row["identity"], row["selected_script_version"])
            prior = merged.get(key)
            if prior is None:
                merged[key] = dict(row)
                continue
            for field in ("source_path", "source_sha256", "state", "reason_code"):
                if prior[field] != row[field]:
                    raise ValueError("MODULE_MERGE_SOURCE_COLLISION:" + row["identity"])
            prior["call_count"] += row["call_count"]
    rows = [merged[key] for key in sorted(merged, key=lambda item: (item[0], str(item[1])))]
    reasons = Counter(row["reason_code"] for row in rows if row["state"] == "BLOCKED")
    if missing_identity_calls:
        reasons["MODULE_CALL_SOURCE_IDENTITY_MISSING"] += missing_identity_calls
    return {"schema": "solum.niagara-module-sources/v1", "owner": "ueassettool.module_sources.merge",
            "function_count": len(rows),
            "present_hashed_count": sum(row["source_path"] is not None for row in rows),
            "missing_identity_call_count": missing_identity_calls,
            "blocker_counts": dict(sorted(reasons.items())),
            "transitive_graph_closure": "NOT_YET_COMPILED", "executable": False,
            "functions": rows}
