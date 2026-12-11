#!/usr/bin/env python3
"""Batch compare all 50 source-selected function calls with compiled UE HLSL bodies.

Body presence is not invocation, timing, or semantic equivalence. Missing bodies
must not be silently called inactive: some stages are inlined/native/composite.
"""

from collections import Counter, defaultdict
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile

from ue_stage2_particle_hlsl_contract import canonicalize_body


def file_digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def has_direct_body(code: str, display_name: str) -> bool:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", display_name):
        return False
    pattern = (r"\b(?:void|float[234]?|int|bool)\s+" + re.escape(display_name)
               + r"(?:_Emitter|_Particle|_System)?_Func_\s*\([^;{}]*\)\s*\{")
    return re.search(pattern, code) is not None


def extract_direct_body(code: str, display_name: str) -> str | None:
    """Recover one generated module body for grouping, not execution proof."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", display_name):
        return None
    pattern = (r"\b(?:void|float[234]?|int|bool)\s+" + re.escape(display_name)
               + r"(?:_Emitter|_Particle|_System)?_Func_\s*\([^;{}]*\)\s*\{")
    match = re.search(pattern, code)
    if match is None:
        return None
    begin = code.index("{", match.start())
    depth = 0
    for position in range(begin, len(code)):
        if code[position] == "{":
            depth += 1
        elif code[position] == "}":
            depth -= 1
            if depth == 0:
                return code[begin:position + 1]
    raise ValueError("STAGE2_GENERATED_MODULE_BODY_UNBALANCED:" + display_name)


NUMBER_LITERAL = re.compile(
    r"(?<![A-Za-z_])(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?[fFuUlL]?(?![A-Za-z_])")


def numeric_shape(canonical_body: str) -> str:
    """Group formula structure while keeping exact body hashes separately."""
    return NUMBER_LITERAL.sub("<NUMBER>", canonical_body)


def generated_callsites(code: str) -> set[str]:
    """Find generated call expressions, excluding prototypes and definitions.

    This is source evidence of a callsite, not proof that its caller is reached
    or that the device executes the branch at a particular frame.
    """
    symbols = set()
    for line in code.splitlines():
        if line.lstrip().startswith(("//", "*")):
            continue
        for match in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*_Func_)\s*\(", line):
            before = line[:match.start()]
            # Generated HLSL declarations/definitions put a return type
            # immediately before the function symbol. Calls do not.
            if re.search(r"\b(?:void|float[234]?|int[234]?|bool|F[A-Za-z0-9_]+)\s+$",
                         before):
                continue
            symbols.add(match.group(1))
    return symbols


def has_generated_callsite(callsites: set[str], display_name: str) -> bool:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", display_name):
        return False
    return any(symbol in callsites for symbol in
               (display_name + "_Func_", display_name + "_Emitter_Func_",
                display_name + "_Particle_Func_", display_name + "_System_Func_"))


def classify_calls(calls: list[dict], code: str, usage: str) -> list[dict]:
    """Classify all independent calls in one selected stage; never fail-fast."""
    emitted = {(call["script_path"], call["selected_version"]): set()
               for call in calls}
    callsites = generated_callsites(code) if code else set()
    for call in calls:
        alias = call.get("function_display_name", "")
        if code and has_direct_body(code, alias):
            emitted[(call["script_path"], call["selected_version"])].add(alias)
    result = []
    for call in calls:
        alias = call.get("function_display_name", "")
        siblings = sorted(emitted[(call["script_path"], call["selected_version"])] - {alias})
        if not code:
            outcome = ("EMITTER_UPDATE_INLINED_NO_STANDALONE_HLSL"
                       if usage == "EmitterUpdateScript" else
                       "NO_DIRECT_STAGE_HLSL_VIEW_UNCLASSIFIED")
        elif has_direct_body(code, alias):
            outcome = ("DIRECT_BODY_WITH_GENERATED_CALLSITE"
                       if has_generated_callsite(callsites, alias) else
                       "DIRECT_BODY_CALLSITE_UNVERIFIED")
        elif not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", alias):
            outcome = "CALL_ALIAS_NOT_SIMPLE_HLSL_IDENTIFIER"
        elif siblings:
            outcome = "ALIAS_ABSENT_SAME_FAMILY_SIBLING_EMITTED"
        else:
            outcome = "ALIAS_ABSENT_NO_SIBLING_BODY_IN_STAGE"
        result.append({"outcome": outcome, "compiled_sibling_aliases": siblings})
    return result


def analyze(data: dict, archive_path: Path) -> dict:
    if file_digest(archive_path) != data["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("STAGE2_COMPILED_ARCHIVE_HASH_MISMATCH")
    effects = {effect["asset_path"]: effect for effect in data["effects"]}
    if len(effects) != 50:
        raise ValueError("STAGE2_EFFECT_ROOT_COUNT_CHANGED")
    counts, family_counts = Counter(), defaultdict(Counter)
    family_representatives, family_signatures = {}, defaultdict(dict)
    family_shapes, per_effect = defaultdict(dict), {}
    seen_roots = set()
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if not (member.isfile() and member.name.startswith("stage2/systems/")
                    and member.name.endswith(".json")):
                continue
            document = json.load(archive.extractfile(member))
            root = document["system_path"]
            if root not in effects or root in seen_roots:
                raise ValueError("STAGE2_COMPILED_SYSTEM_ROOT_MISMATCH:" + root)
            seen_roots.add(root)
            by_path = {row["path"]: row for row in document["after"]}
            if len(by_path) != len(document["after"]):
                raise ValueError("STAGE2_DUPLICATE_COMPILED_PATH:" + root)
            local = Counter()
            for stage in effects[root]["stages"]:
                calls = stage.get("module_calls", [])
                if not calls:
                    continue
                source = stage.get("current_compiled_source") or {}
                fields = source.get("code", {})
                row = by_path.get(stage["script_key"].split("@", 1)[0])
                if row is None:
                    raise ValueError("STAGE2_SELECTED_COMPILED_STAGE_JOIN_MISSING:" + stage["script_key"])
                if len(fields) == 0:
                    status, code = "NO_DIRECT_STAGE_HLSL_VIEW", ""
                elif len(fields) != 1 or not source.get("source_synchronized"):
                    raise ValueError("STAGE2_SELECTED_COMPILED_FIELD_AMBIGUOUS:" + stage["script_key"])
                else:
                    field = next(iter(fields))
                    code = row["vm_fields"].get(field, "")
                    if (hashlib.sha256(code.encode("utf-8")).hexdigest() != fields[field]["sha256"]
                            or len(code.encode("utf-8")) != fields[field]["bytes"]):
                        raise ValueError("STAGE2_SELECTED_HLSL_IDENTITY_MISMATCH:" + stage["script_key"])
                    status = None
                for call, finding in zip(calls, classify_calls(calls, code, stage["usage"])):
                    outcome = finding["outcome"]
                    counts[outcome] += 1
                    local[outcome] += 1
                    key = call["script_path"] + "@" + call["selected_version"]
                    family_counts[key][outcome] += 1
                    if outcome == "DIRECT_BODY_WITH_GENERATED_CALLSITE":
                        body = extract_direct_body(code, call["function_display_name"])
                        if body is None:
                            raise ValueError("STAGE2_DIRECT_BODY_EXTRACTION_DIVERGED:" + stage["script_key"])
                        canonical = canonicalize_body(body)
                        signature = hashlib.sha256(canonical.encode()).hexdigest()
                        shape = hashlib.sha256(numeric_shape(canonical).encode()).hexdigest()
                        group = family_signatures[key].setdefault(signature, {
                            "calls": 0, "representative_effect": root,
                            "representative_stage": stage["script_key"],
                            "representative_alias": call["function_display_name"],
                            "structural_shape": shape})
                        group["calls"] += 1
                        shape_group = family_shapes[key].setdefault(shape, {
                            "calls": 0, "exact_signatures": set()})
                        shape_group["calls"] += 1
                        shape_group["exact_signatures"].add(signature)
                    if outcome != "DIRECT_BODY_WITH_GENERATED_CALLSITE":
                        family_representatives.setdefault(key, []).append({
                            "effect": root, "stage": stage["script_key"],
                            "alias": call.get("function_display_name"), "reason": outcome,
                            "compiled_sibling_aliases": finding["compiled_sibling_aliases"]})
            per_effect[root] = dict(local)
    if seen_roots != set(effects) or sum(counts.values()) != 8105:
        raise ValueError("STAGE2_SELECTED_SOURCE_CALL_SCOPE_CHANGED")
    families = {key: {"counts": dict(value),
                      "compiled_body_signatures": family_signatures.get(key, {}),
                      "compiled_body_shapes": {
                          signature: {"calls": group["calls"],
                                      "exact_signatures": sorted(group["exact_signatures"])}
                          for signature, group in family_shapes.get(key, {}).items()},
                      "unmatched_examples": family_representatives.get(key, [])[:3]}
                for key, value in sorted(family_counts.items())}
    return {"status": "SOURCE_TO_COMPILED_HLSL_PREFLIGHT_ONLY",
            "source_archive_sha256": data["stage2_editor_supplement"]["archive_sha256"],
            "effects_total": 50, "source_call_candidates": sum(counts.values()),
            "outcome_counts": dict(counts),
            "family_versions_total": len(families),
            "family_versions_with_direct_body": sum(
                row["counts"].get("DIRECT_BODY_WITH_GENERATED_CALLSITE", 0)
                + row["counts"].get("DIRECT_BODY_CALLSITE_UNVERIFIED", 0) > 0
                for row in families.values()),
            "distinct_compiled_body_signatures": sum(len(row["compiled_body_signatures"])
                                                       for row in families.values()),
            "distinct_compiled_body_shapes": sum(len(row["compiled_body_shapes"])
                                                  for row in families.values()),
            "family_versions": families,
            "per_effect": per_effect,
            "limits": ["Emitter Update is an expected inlined stage without a standalone HLSL view; its graph rules still require source semantic proof",
                       "A graph-selected alias absent from HLSL is not automatically inactive; sibling bodies, pruning, native lowering and GPU composite remain distinct",
                       "A compiled function body or context callsite is not proof that the runtime entry point reaches it",
                       "Canonical body signatures group only the direct module body; nested helpers/native functions and temporal inputs still require source closure",
                       "Numeric structural shapes are a worklist aid only; exact numeric literals, static branches and parameter bindings remain distinct",
                       "Exact HLSL alias matching is a preflight; source semantics, host input, material shader and original UE5.0 parity remain separate"]}


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    result = analyze(data, Path(data["stage2_editor_supplement"]["archive_path"]))
    data["stage2_compiled_call_preflight"] = result
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2-compiled-call-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(temporary, args.requirements)
    print(json.dumps({key: result[key] for key in
                      ("status", "source_call_candidates", "outcome_counts",
                       "family_versions_total", "family_versions_with_direct_body")},
                     sort_keys=True))


if __name__ == "__main__":
    main()
