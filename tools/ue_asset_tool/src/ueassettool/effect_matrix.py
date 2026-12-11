"""Resumable active Niagara dependency matrix over verified effect roots.

This is an inventory, not a runtime parity certificate. Only serialized active
emitter handles and their exact stage pointers contribute module credit.
"""

from collections import Counter, defaultdict
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


STAGES = ("emitter_spawn_script", "emitter_update_script",
          "spawn_script", "update_script")


def _atomic(path, value, *, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=".effect-matrix-", delete=False) as stream:
        temporary = Path(stream.name)
        # Large canonical ledgers are already compact. Preserve that storage
        # envelope when publishing a small evidence delta, rather than expanding
        # a 100MB ledger into several hundred MB of whitespace on the device.
        options = {"separators": (",", ":")} if compact else {"indent": 2}
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, **options)
        stream.write("\n")
    temporary.replace(path)


def _existing_summaries(root, fingerprint):
    """Index identities, not full decoded graphs; prefer this decoder's cached truth."""
    result = {}
    for path in root.rglob("*.niagara.summary.json"):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if value.get("schema") != "solum.niagara-translation-summary/v2":
            continue
        source = value.get("source") or {}
        if source.get("sha256") and source.get("path"):
            key = (source["sha256"], source["path"])
            priority = (value.get("matrix_decoder_fingerprint") == fingerprint,
                        "_matrix_cache" in path.parts)
            if key not in result or priority > result[key][0]:
                result[key] = (priority, path)
    return {key: row[1] for key, row in result.items()}


def _decode_one(source_path, source_sha256, cache_path, fingerprint):
    from .vfx_pipeline import _decode_raw_niagara
    summary = _decode_raw_niagara(source_path)
    source = summary.get("source") or {}
    if (source.get("sha256"), source.get("path")) != (source_sha256, source_path):
        raise ValueError("EFFECT_MATRIX_DECODE_SOURCE_MISMATCH")
    summary["matrix_decoder_fingerprint"] = fingerprint
    _atomic(Path(cache_path), summary)


def _failure(path, key, fingerprint):
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (value.get("source_sha256"), value.get("source_path"),
            value.get("matrix_decoder_fingerprint")) != (*key, fingerprint):
        return None
    return value.get("reason_code")


def _active_row(effect, summary):
    scripts = {script.get("object"): script for script in summary.get("scripts", [])}
    emitters = {item.get("object"): item for item in summary.get("emitters", [])}
    renderers = summary.get("renderers", [])
    systems = summary.get("systems", [])
    reasons, owners, calls, stage_failures = [], [], [], []
    renderer_classes = Counter()
    if len(systems) != 1:
        reasons.append("SYSTEM_ROOT_COUNT_NOT_ONE")
    for system in systems:
        for handle in system.get("emitters", []):
            if not handle.get("enabled"):
                continue
            path = (handle.get("emitter") or {}).get("object")
            emitter = emitters.get(path)
            if not path or emitter is None:
                reasons.append("ACTIVE_EMITTER_POINTER_UNRESOLVED")
                continue
            active_renderers = [item for item in renderers
                                if item.get("object", "").startswith(path + ".")]
            renderer_classes.update(item.get("class") or "UNRESOLVED_RENDERER_CLASS"
                                    for item in active_renderers)
            owner = {"emitter": path, "renderer_count": len(active_renderers),
                "stages": {}}
            for stage in STAGES:
                script_path = emitter.get(stage)
                script = scripts.get(script_path)
                owner["stages"][stage] = script_path
                if not script_path or script is None:
                    reasons.append("ACTIVE_STAGE_POINTER_UNRESOLVED")
                    stage_failures.append({"owner": path, "stage": stage,
                                           "reason_code": "ACTIVE_STAGE_POINTER_UNRESOLVED",
                                           "expected": "serialized active ScriptProps.Script resolves",
                                           "actual": script_path,
                                           "action_taken": "NO_EXECUTION_CREDIT"})
                    continue
                if script.get("status") not in ("VERIFIED", "RAW_VERIFIED"):
                    reasons.append("ACTIVE_STAGE_NOT_VERIFIED")
                    stage_failures.append({"owner": path, "stage": stage,
                                           "reason_code": "ACTIVE_STAGE_NOT_VERIFIED",
                                           "expected": "verified script source",
                                           "actual": script.get("status"),
                                           "action_taken": "NO_EXECUTION_CREDIT"})
                for call in script.get("function_calls", []):
                    calls.append({"emitter": path, "stage": stage,
                                  "function": call.get("function_script"),
                                  "version": call.get("selected_script_version"),
                                  "display": call.get("display_name")})
            owners.append(owner)
    if not owners:
        reasons.append("NO_ACTIVE_EMITTER_OWNER")
    return {"pack": effect["pack"], "effect": effect["object"],
            "source_sha256": effect["source_sha256"],
            "state": "ACTIVE_DEPENDENCIES_EXTRACTED" if not reasons else "ACTIVE_DEPENDENCIES_PARTIAL",
            "reason_codes": sorted(set(reasons)), "active_emitters": len(owners),
            "active_renderers": sum(x["renderer_count"] for x in owners),
            "renderer_classes": dict(sorted(renderer_classes.items())),
            "active_calls": len(calls), "stage_failures": stage_failures,
            "owners": owners, "calls": calls}


def _snapshot(rows, total):
    groups = defaultdict(lambda: {"effects": set(), "calls": 0})
    renderer_groups = defaultdict(lambda: {"effects": set(), "renderers": 0})
    for row in rows:
        for renderer_class, count in row.get("renderer_classes", {}).items():
            renderer_groups[renderer_class]["effects"].add(row["pack"] + ":" + row["effect"])
            renderer_groups[renderer_class]["renderers"] += count
        for call in row.get("calls", []):
            key = (call["function"] or "UNRESOLVED_SOURCE",
                   call["version"] or "NO_SELECTED_VERSION")
            groups[key]["effects"].add(row["pack"] + ":" + row["effect"])
            groups[key]["calls"] += 1
    shared = [{"function": key[0], "version": key[1],
               "effect_count": len(value["effects"]), "call_count": value["calls"],
               "effects": sorted(value["effects"])} for key, value in groups.items()]
    shared.sort(key=lambda x: (-x["effect_count"], -x["call_count"], x["function"]))
    shared_renderers = [{"class": key, "effect_count": len(value["effects"]),
                         "renderer_count": value["renderers"]}
                        for key, value in renderer_groups.items()]
    shared_renderers.sort(key=lambda x: (-x["effect_count"], -x["renderer_count"], x["class"]))
    pending = total - len(rows) + sum(x["state"] == "PENDING_SUMMARY" for x in rows)
    return {"schema": "solum.ue-vfx-active-dependency-matrix/v1",
            "owner": "ueassettool.effect_matrix", "confirmed_effects": total,
            "processed_effects": total - pending,
            "active_dependency_effects": sum(x["state"] == "ACTIVE_DEPENDENCIES_EXTRACTED"
                                             for x in rows),
            "pending_effects": pending,
            "rows": rows, "shared_module_sources": shared,
            "shared_renderer_classes": shared_renderers}


def build_matrix(catalog_path, summary_root, output, *, max_new=0):
    """Use cached source-hash summaries; optionally decode at most max_new roots.

    max_new=-1 means all. Each uncached source uses an isolated child. Atomic
    checkpoints and source/tool-keyed failures make a long batch resumable.
    """
    if max_new < -1:
        raise ValueError("EFFECT_MATRIX_MAX_NEW_INVALID")
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    if (catalog.get("schema") != "solum.ue-vfx-effect-catalog/v1"
            or not catalog.get("enumeration_complete")
            or catalog.get("pending_class_count") or catalog.get("blocked_count")):
        raise ValueError("EFFECT_MATRIX_CATALOG_NOT_CLASS_CLOSED")
    effects = catalog["niagara_systems"]
    root, output = Path(summary_root), Path(output)
    from .vfx_pipeline import _decoder_fingerprint
    fingerprint = _decoder_fingerprint()
    known = _existing_summaries(root, fingerprint)
    rows, new_count = [], 0
    for effect in effects:
        key = (effect["source_sha256"], effect["source_path"])
        summary_path = known.get(key)
        summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path else None
        # A source summary produced by a different decoder is not current
        # semantic truth even when its old stage pointers still resolve.
        stale = summary is not None and summary.get("matrix_decoder_fingerprint") != fingerprint
        cache = root / "_matrix_cache" / effect["pack"] / (
            effect["source_sha256"] + ".niagara.summary.json")
        failure_path = cache.with_suffix(".failure.json")
        prior_failure = _failure(failure_path, key, fingerprint)
        if (summary is None or stale) and prior_failure:
            rows.append({"pack": effect["pack"], "effect": effect["object"],
                         "source_sha256": key[0], "state": "SUMMARY_DECODE_BLOCKED",
                         "reason_codes": [prior_failure]})
            _atomic(output, _snapshot(rows, len(effects)))
            continue
        if (summary is None or stale) and (max_new == -1 or new_count < max_new):
            try:
                completed = subprocess.run(
                    [sys.executable, "-m", "ueassettool.effect_matrix", "--decode-one",
                     key[1], key[0], str(cache), fingerprint],
                    capture_output=True, text=True, timeout=900, check=False)
                if completed.returncode:
                    raise RuntimeError("ISOLATED_DECODE_EXIT_" + str(completed.returncode)
                                       + ":" + completed.stderr[-1000:].strip())
                summary = json.loads(cache.read_text(encoding="utf-8"))
                known[key] = cache
                stale = False
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                reason = type(exc).__name__ + ":" + str(exc)
                _atomic(failure_path, {"schema": "solum.ue-vfx-summary-decode-failure/v1",
                                       "source_sha256": key[0], "source_path": key[1],
                                       "matrix_decoder_fingerprint": fingerprint,
                                       "reason_code": reason,
                                       "action_taken": "SKIP_UNTIL_SOURCE_OR_DECODER_CHANGES"})
                rows.append({"pack": effect["pack"], "effect": effect["object"],
                             "source_sha256": key[0], "state": "SUMMARY_DECODE_BLOCKED",
                             "reason_codes": [reason]})
                _atomic(output, _snapshot(rows, len(effects)))
                new_count += 1
                continue
            new_count += 1
        if summary and not stale:
            row = _active_row(effect, summary)
            row["source_summary"] = str(known[key])
            # Same raw asset can have newly decoded semantics. The auditor's
            # cache must follow summary contents, not just the raw asset hash.
            row["source_summary_sha256"] = hashlib.sha256(known[key].read_bytes()).hexdigest()
            row["matrix_decoder_fingerprint"] = fingerprint
        else:
            row = {"pack": effect["pack"], "effect": effect["object"],
                   "source_sha256": key[0], "state": "PENDING_SUMMARY",
                   "reason_codes": ["SUMMARY_DECODER_FINGERPRINT_STALE" if stale
                                    else "SOURCE_HASH_SUMMARY_NOT_DECODED"]}
        rows.append(row)
        if new_count or len(rows) == len(effects):
            _atomic(output, _snapshot(rows, len(effects)))
    return _snapshot(rows, len(effects))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--decode-one", nargs=4,
                        metavar=("SOURCE", "SHA256", "CACHE", "FINGERPRINT"), required=True)
    arguments = parser.parse_args()
    _decode_one(*arguments.decode_one)
