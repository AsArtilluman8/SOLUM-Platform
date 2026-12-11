#!/usr/bin/env python3
"""Join saved all-50 nested Niagara graph calls to selected compiled stage HLSL.

An authored graph dependency and an HLSL body/callsite are different evidence.
Even both together do not prove entry-point reachability or runtime execution.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile

from ue_stage2_compiled_call_preflight import file_digest, generated_callsites


BODY_PATTERN = re.compile(
    r"\b(?:void|float[234]?|int[234]?|bool|F[A-Za-z0-9_]+)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*_Func_)\s*\([^;{}]*\)\s*\{")
FUNCTION_PATTERN = re.compile(
    r"\b(?:void|float[234]?|int[234]?|bool|F[A-Za-z0-9_]+)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)\s*\([^;{}]*\)\s*\{")
CALL_PATTERN = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")


def generated_function_bodies(code: str) -> dict[str, str]:
    """Brace-delimited generated HLSL definitions, excluding prototypes."""
    result = {}
    for match in FUNCTION_PATTERN.finditer(code):
        begin = code.index("{", match.start())
        depth = 0
        end = None
        for position in range(begin, len(code)):
            if code[position] == "{":
                depth += 1
            elif code[position] == "}":
                depth -= 1
                if depth == 0:
                    end = position + 1
                    break
        if end is None:
            raise ValueError("STAGE2_HLSL_FUNCTION_BODY_UNBALANCED:" + match.group(1))
        name = match.group(1)
        if name in result:
            raise ValueError("STAGE2_HLSL_FUNCTION_DUPLICATE:" + name)
        result[name] = code[begin:end]
    return result


def static_entry_callgraph(bodies: dict[str, str]) -> tuple[set[str], str]:
    """Conservative callgraph; does not evaluate branches or GPU scheduling."""
    entry = "SimulateMain" if "SimulateMain" in bodies else "Simulate" if "Simulate" in bodies else ""
    if not entry:
        return set(), "NO_RECOGNIZED_STAGE_ENTRY"
    reached = set()
    pending = [entry]
    while pending:
        name = pending.pop()
        if name in reached:
            continue
        reached.add(name)
        pending.extend(set(CALL_PATTERN.findall(bodies[name])) & set(bodies) - reached)
    return reached, "STATIC_ENTRY_CALLGRAPH_NOT_RUNTIME_BRANCH_PROOF"


def graph_items(data: dict) -> dict:
    items = data["stage2_active_dependency_worklist"]["items"]
    graphs = {}
    for item in items.values():
        if item["kind"] not in ("GRAPH_FUNCTION_VERSION", "NESTED_GRAPH_FUNCTION_VERSION"):
            continue
        key = item["key"]
        if key in graphs:
            raise ValueError("STAGE2_GRAPH_FUNCTION_DUPLICATE:" + key)
        graphs[key] = item["source_graph"]
    if len(graphs) != 215:
        raise ValueError("STAGE2_GRAPH_FUNCTION_SCOPE_CHANGED")
    return graphs


def dependencies(graphs: dict, key: str) -> list[dict]:
    """Return independent authored child edges, including opaque native calls."""
    if key not in graphs:
        raise ValueError("STAGE2_SELECTED_ROOT_GRAPH_MISSING:" + key)
    rows = []
    visited = set()

    def walk(parent: str) -> None:
        if parent in visited:
            return
        visited.add(parent)
        for call in graphs[parent]["dependency_calls"]:
            if not call["output_connected_unpruned"]:
                continue
            row = {"parent": parent, "node_guid": call["node_guid"],
                   "script_path": call["script_path"],
                   "selected_version": call["selected_version"],
                   "alias": call["function_alias"],
                   "signature": call["signature"]}
            rows.append(row)
            if call["script_path"]:
                child = call["script_path"] + "@" + call["selected_version"]
                if child not in graphs:
                    raise ValueError("STAGE2_NESTED_GRAPH_EXPORT_MISSING:" + child)
                walk(child)

    walk(key)
    return rows


def matching_generated_symbols(symbols: set[str], alias: str) -> set[str]:
    """UE may place node alias before or after a generated emitter suffix."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", alias):
        return set()
    token = re.compile(r"(?:^|_)" + re.escape(alias) + r"(?:_|$)")
    return {symbol for symbol in symbols
            if symbol.endswith("_Func_") and token.search(symbol[:-6])}


def classify_dependency(row: dict, code: str, usage: str,
                        bodies: set[str], callsites: set[str],
                        entry_reached: set[str] | None = None) -> tuple[str, list[str]]:
    if not row["script_path"]:
        return "SCRIPTLESS_FUNCTION_OR_CUSTOM_HLSL_REQUIRES_SOURCE_CONTRACT", []
    if not code:
        return ("EMITTER_UPDATE_INLINED_NO_STANDALONE_HLSL"
                if usage == "EmitterUpdateScript" else
                "NO_STANDALONE_STAGE_HLSL"), []
    matches = matching_generated_symbols(bodies, row["alias"])
    invoked = sorted(matches & callsites)
    if entry_reached is not None and invoked and not (set(invoked) & entry_reached):
        return "NESTED_STAGE_CALLSITE_NOT_STATIC_ENTRY_REACHED", invoked[:4]
    if len(invoked) == 1:
        return "NESTED_BODY_AND_STAGE_CALLSITE_SUFFIX_MATCH", invoked
    if len(invoked) > 1:
        return "NESTED_MULTIPLE_SUFFIX_MATCHES_AMBIGUOUS_PARENT", invoked[:4]
    if matches:
        return "NESTED_BODY_WITHOUT_STAGE_CALLSITE", sorted(matches)[:4]
    return "NESTED_ALIAS_ABSENT_FROM_STAGE_HLSL", []


def selected_stage_code(stage: dict, compiled: dict) -> str:
    source = stage.get("current_compiled_source") or {}
    fields = source.get("code", {})
    if not fields:
        return ""
    if len(fields) != 1 or not source.get("source_synchronized"):
        raise ValueError("STAGE2_SELECTED_COMPILED_FIELD_AMBIGUOUS:" + stage["script_key"])
    field, expected = next(iter(fields.items()))
    code = compiled["vm_fields"].get(field)
    if not isinstance(code, str):
        raise ValueError("STAGE2_SELECTED_HLSL_FIELD_MISSING:" + stage["script_key"])
    encoded = code.encode("utf-8")
    if len(encoded) != expected["bytes"] or hashlib.sha256(encoded).hexdigest() != expected["sha256"]:
        raise ValueError("STAGE2_SELECTED_HLSL_IDENTITY_MISMATCH:" + stage["script_key"])
    return code


def analyze(data: dict, archive_path: Path) -> dict:
    if file_digest(archive_path) != data["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("STAGE2_COMPILED_ARCHIVE_HASH_MISMATCH")
    graphs = graph_items(data)
    effects = {effect["asset_path"]: effect for effect in data["effects"]}
    if len(effects) != 50:
        raise ValueError("STAGE2_EFFECT_ROOT_COUNT_CHANGED")
    closure_cache = {}
    global_counts = Counter()
    per_effect = {}
    per_family = defaultdict(Counter)
    family_effects = defaultdict(lambda: defaultdict(set))
    examples = defaultdict(list)
    seen = set()
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if not (member.isfile() and member.name.startswith("stage2/systems/")
                    and member.name.endswith(".json")):
                continue
            document = json.load(archive.extractfile(member))
            root = document["system_path"]
            if root not in effects or root in seen:
                raise ValueError("STAGE2_COMPILED_SYSTEM_ROOT_MISMATCH:" + root)
            seen.add(root)
            by_path = {row["path"]: row for row in document["after"]}
            if len(by_path) != len(document["after"]):
                raise ValueError("STAGE2_DUPLICATE_COMPILED_PATH:" + root)
            local = Counter()
            for stage in effects[root]["stages"]:
                calls = stage.get("module_calls", [])
                if not calls:
                    continue
                stage_path = stage["script_key"].split("@", 1)[0]
                compiled = by_path.get(stage_path)
                if compiled is None:
                    raise ValueError("STAGE2_SELECTED_COMPILED_STAGE_JOIN_MISSING:" + stage_path)
                code = selected_stage_code(stage, compiled)
                function_bodies = generated_function_bodies(code) if code else {}
                bodies = {name for name in function_bodies if name.endswith("_Func_")}
                callsites = generated_callsites(code) if code else set()
                entry_reached, entry_status = static_entry_callgraph(function_bodies)
                # One authored graph node can be instantiated repeatedly in a
                # stage. Count a stage/parent/edge once, never claim per-particle cost.
                stage_edges = {}
                for call in calls:
                    key = call["script_path"] + "@" + call["selected_version"]
                    if key not in closure_cache:
                        closure_cache[key] = dependencies(graphs, key)
                    for row in closure_cache[key]:
                        edge = (row["parent"], row["node_guid"], row["script_path"],
                                row["selected_version"], row["alias"])
                        stage_edges[edge] = row
                for row in stage_edges.values():
                    outcome, symbols = classify_dependency(row, code, stage["usage"],
                                                           bodies, callsites,
                                                           entry_reached if entry_status != "NO_RECOGNIZED_STAGE_ENTRY" else None)
                    global_counts[outcome] += 1
                    local[outcome] += 1
                    family = (row["script_path"] + "@" + row["selected_version"]
                              if row["script_path"] else "NATIVE_SIGNATURE::" + row["alias"])
                    per_family[family][outcome] += 1
                    family_effects[family][outcome].add(root)
                    if len(examples[family]) < 2:
                        examples[family].append({"effect": root, "stage": stage["script_key"],
                                                 "parent": row["parent"], "alias": row["alias"],
                                                 "outcome": outcome, "symbols": symbols})
            per_effect[root] = dict(local)
    if seen != set(effects):
        raise ValueError("STAGE2_COMPILED_EFFECT_SCOPE_CHANGED")
    return {
        "status": "NESTED_GRAPH_TO_COMPILED_HLSL_PREFLIGHT_NOT_RUNTIME_PARITY",
        "source_archive_sha256": data["stage2_editor_supplement"]["archive_sha256"],
        "effects_total": 50, "graph_function_versions": len(graphs),
        "output_connected_unpruned_stage_dependency_edges": sum(global_counts.values()),
        "outcome_counts": dict(global_counts),
        "families": {key: {"counts": dict(per_family[key]),
                           "effect_refs_by_outcome": {outcome: sorted(roots)
                                                      for outcome, roots in family_effects[key].items()},
                           "examples": examples[key]}
                     for key in sorted(per_family)},
        "per_effect": per_effect,
        "limits": ["Backward connectivity starts at exported output nodes, but includes both sides of unresolved static switches",
                   "The connected graph dependency is authored and may still be statically pruned",
                   "Suffix-matched HLSL body/callsite is a stage-level correlation, not parent-chain or entry-point reachability proof",
                   "Static SimulateMain callgraph proves only syntactic entry connectivity; it does not evaluate branches or shader/runtime execution",
                   "Scriptless rows include native/DI, conversion and Custom HLSL; each needs its own exact source/binding contract",
                   "Emitter Update can be inlined without standalone compiled HLSL",
                   "Missing aliases are not automatically inactive; renaming, inlining and alternate lowering remain possible"]}


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    result = analyze(data, Path(data["stage2_editor_supplement"]["archive_path"]))
    data["stage2_nested_compiled_preflight"] = result
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2-nested-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")
    os.replace(temporary, args.requirements)
    print(json.dumps({key: result[key] for key in
                      ("status", "graph_function_versions", "output_connected_unpruned_stage_dependency_edges",
                       "outcome_counts")}, sort_keys=True))


if __name__ == "__main__":
    main()
