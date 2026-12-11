#!/usr/bin/env python3
"""Fail-closed all-50 Stage2 source-behavior gate over the saved ledger.

This consumes existing Editor/compiled evidence. It neither decodes assets nor
claims that a selected graph or a source-rule excerpt is full UE behavior.
"""

from collections import Counter, defaultdict
import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_material_cook_recovery(requirements: dict, output_dir: Path) -> dict:
    """Join the already completed cook output; never imply selected shader parity."""
    receipt = json.loads((output_dir / "stage2_material_cook_execution_receipt.json").read_text())
    index = json.loads((output_dir / "stage2_material_cook_index.json").read_text())
    if (receipt.get("editor_exit") != 0 or receipt.get("input_files_unchanged") is not True
            or receipt.get("original_assets_resaved") is not False):
        raise ValueError("STAGE2_MATERIAL_COOK_EXECUTION_RECEIPT_INVALID")
    input_hash = requirements["stage2_di_default_binding_closure"]["input_archive_sha256"]
    if receipt.get("input_archive_sha256") != input_hash or index.get("input_archive_sha256") != input_hash:
        raise ValueError("STAGE2_MATERIAL_COOK_INPUT_ARCHIVE_MISMATCH")
    names = ("stage2_material_cook_index.json", "stage2_material_cook_supplement.tar.gz")
    for name in names:
        path = output_dir / name
        expected = receipt["output_files"].get(name) or {}
        if (path.stat().st_size != expected.get("bytes")
                or _sha256(path) != expected.get("sha256")):
            raise ValueError("STAGE2_MATERIAL_COOK_OUTPUT_HASH_MISMATCH:" + name)
    targets = index.get("targets", {}).get("materials", [])
    if len(targets) != 126 or len(set(targets)) != 126:
        raise ValueError("STAGE2_MATERIAL_COOK_TARGET_SCOPE_CHANGED")
    observed = {}
    with tarfile.open(output_dir / names[1], "r|gz") as archive:
        for member in archive:
            if not (member.isfile() and member.name.startswith("stage2/materials/")
                    and member.name.endswith(".json")):
                if len(observed) == len(targets):
                    break
                continue
            row = json.load(archive.extractfile(member))
            path = row.get("path")
            if path in observed or path not in targets:
                raise ValueError("STAGE2_MATERIAL_COOK_OBSERVATION_SCOPE_INVALID")
            observed[path] = row.get("status")
    if set(observed) != set(targets):
        raise ValueError("STAGE2_MATERIAL_COOK_OBSERVATIONS_INCOMPLETE")
    counts = Counter(observed.values())
    if (index.get("counts", {}).get("materials") != len(targets)
            or index["counts"].get("cooked") != counts["COOK_FINISHED_OWNER_CLEARED"]
            or len(index.get("errors", [])) != len(targets) - counts["COOK_FINISHED_OWNER_CLEARED"]):
        raise ValueError("STAGE2_MATERIAL_COOK_INDEX_OBSERVATIONS_DIVERGE")
    per_effect = {}
    for effect in requirements["effects"]:
        selected = {renderer["path"] for emitter in effect.get("emitters", [])
                    if emitter.get("enabled") is True
                    for renderer in emitter.get("renderers", [])
                    if renderer.get("source_properties", {}).get("bIsEnabled") == "True"}
        resources = {resource for row in effect.get("renderer_resource_requirements", [])
                     if row.get("renderer") in selected
                     for resource in row.get("resources", [])}
        materials = sorted(resources & set(observed))
        unmatched = sorted(resources - set(observed))
        cooked = [path for path in materials if observed[path] == "COOK_FINISHED_OWNER_CLEARED"]
        per_effect[effect["asset_path"]] = {
            "material_count": len(materials), "cooked_count": len(cooked),
            "uncooked_count": len(materials) - len(cooked),
            "non_material_renderer_resource_count": len(unmatched),
            "selected_shader_binding": ("UNPROVEN" if materials else
                                        "NO_DIRECT_MATERIAL_TARGET_MESH_BINDING_UNASSESSED")}
    return {"status": "PARTIAL_COOK_SELECTED_SHADER_UNBOUND",
            "source_archive_sha256": requirements["stage2_editor_supplement"]["archive_sha256"],
            "cook_input_archive_sha256": input_hash,
            "output_archive_sha256": receipt["output_files"][names[1]]["sha256"],
            "editor_exit": 0, "target_materials": len(targets),
            "observation_status_counts": dict(counts),
            "shader_debug_files_unbound": index["counts"].get("debug_files"),
            "per_effect": per_effect,
            "limit": "Global shader debug files are not selected per-renderer material HLSL"}


def _source_contract_proven(requirements: dict, name: str, effect: str) -> bool:
    """A future domain receipt may close a gap only with source-bound evidence."""
    contract = requirements.get(name) or {}
    row = (contract.get("per_effect") or {}).get(effect) or {}
    return (contract.get("source_archive_sha256") ==
            requirements["stage2_editor_supplement"]["archive_sha256"]
            and row.get("status") == "SOURCE_SEMANTICS_PROVEN_FULL"
            and bool(row.get("evidence_refs")))


def _effect_family_gaps(effect: dict, families: dict) -> list[dict]:
    """List every selected graph-call candidate; an absent compiled alias is not pruned."""
    gaps = {}
    for stage in effect.get("stages", []):
        for call in stage.get("module_calls", []):
            source, version = call["script_path"], call["selected_version"]
            record = (families.get(source) or {}).get("versions", {}).get(version) or {}
            if record.get("semantic_status") != "SOURCE_SEMANTICS_PROVEN_FULL":
                gaps[(source, version)] = {"source": source, "version": version,
                                           "status": record.get("semantic_status", "UNASSESSED")}
    return [gaps[key] for key in sorted(gaps)]


def classify(requirements: dict, triage: dict) -> dict:
    if requirements.get("schema") != "solum.ue_source_behavior_requirements.v1":
        raise ValueError("STAGE2_LEDGER_SCHEMA_INVALID")
    if requirements.get("authority", {}).get("editor_export_archive_sha256") != \
            triage.get("archive_sha256"):
        raise ValueError("STAGE2_TRIAGE_ARCHIVE_IDENTITY_MISMATCH")
    effects = requirements.get("effects", [])
    if len(effects) != 50 or len({e.get("asset_path") for e in effects}) != 50:
        raise ValueError("STAGE2_EFFECT_ROOTS_NOT_EXACTLY_50")
    compiled = requirements["stage2_compiled_domain_inventory"]["per_effect"]
    lifecycle = requirements["stage2_selected_lifecycle_ribbon_contract"]["per_effect"]
    di = requirements["stage2_di_default_binding_closure"]["per_effect"]
    if any(set(domain) != {e["asset_path"] for e in effects}
           for domain in (compiled, lifecycle, di)):
        raise ValueError("STAGE2_INDEPENDENT_DOMAIN_EFFECT_JOIN_MISMATCH")
    if requirements["stage2_editor_supplement"]["archive_sha256"] != \
            requirements["stage2_compiled_domain_inventory"]["archive_sha256"]:
        raise ValueError("STAGE2_COMPILED_SUPPLEMENT_IDENTITY_MISMATCH")
    preflight = requirements.get("stage2_compiled_call_preflight") or {}
    if (preflight.get("source_archive_sha256") !=
            requirements["stage2_editor_supplement"]["archive_sha256"]
            or set(preflight.get("per_effect", {})) != {e["asset_path"] for e in effects}):
        raise ValueError("STAGE2_COMPILED_CALL_PREFLIGHT_STALE_OR_MISSING")
    material_cook = requirements.get("stage2_material_cook_recovery") or {}
    if material_cook and (material_cook.get("source_archive_sha256") !=
                          requirements["stage2_editor_supplement"]["archive_sha256"]
                          or set(material_cook.get("per_effect", {})) !=
                          {e["asset_path"] for e in effects}):
        raise ValueError("STAGE2_MATERIAL_COOK_RECOVERY_STALE_OR_INCOMPLETE")

    families = requirements["families"]
    version_status = Counter(version.get("semantic_status", "UNASSESSED")
                             for family in families.values()
                             for version in family.get("versions", {}).values())
    unclosed_families = sorted((
        {"family": name, "affected_effects": len(family.get("effects", [])),
         "selected_stage_calls": family.get("stage_calls", 0),
         "versions_without_full_semantic_proof": sum(
             version.get("semantic_status") != "SOURCE_SEMANTICS_PROVEN_FULL"
             for version in family.get("versions", {}).values())}
        for name, family in families.items()
        if any(version.get("semantic_status") != "SOURCE_SEMANTICS_PROVEN_FULL"
               for version in family.get("versions", {}).values())
    ), key=lambda row: (-row["affected_effects"], -row["selected_stage_calls"],
                        row["family"]))
    missing = triage.get("missing_package_referencers", {})
    if not isinstance(missing, dict):
        raise ValueError("STAGE2_MISSING_REFERENCE_TRIAGE_INVALID")
    missing_rows = {path: {"referencers": refs, "active_renderer_effects": []}
                    for path, refs in missing.items()}
    rows = []
    reason_effects = defaultdict(list)
    for effect in effects:
        path = effect["asset_path"]
        domain = compiled[path]
        selected_renderers = {
            renderer["path"]
            for emitter in effect.get("emitters", []) if emitter.get("enabled") is True
            for renderer in emitter.get("renderers", [])
            if renderer.get("source_properties", {}).get("bIsEnabled") == "True"
        }
        material_rows = [r for r in effect.get("renderer_resource_requirements", [])
                         if r.get("renderer") in selected_renderers]
        if not selected_renderers or not material_rows:
            raise ValueError("STAGE2_ACTIVE_RENDERER_RESOURCE_JOIN_MISSING:" + path)
        family_gaps = _effect_family_gaps(effect, families)
        compiled_calls = preflight["per_effect"][path]
        reasons = []
        if not _source_contract_proven(requirements, "stage2_active_dependency_closure_contract", path):
            reasons.append("ACTIVE_DEPENDENCY_CLOSURE_NOT_CERTIFIED")
        if family_gaps:
            reasons.append("SELECTED_FAMILY_SOURCE_SEMANTICS_UNASSESSED")
        if (compiled_calls.get("ALIAS_ABSENT_NO_SIBLING_BODY_IN_STAGE", 0)
                or compiled_calls.get("ALIAS_ABSENT_SAME_FAMILY_SIBLING_EMITTED", 0)
                or compiled_calls.get("NO_DIRECT_STAGE_HLSL_VIEW_UNCLASSIFIED", 0)):
            reasons.append("GRAPH_TO_COMPILED_ALIAS_SELECTION_UNRESOLVED")
        if not _source_contract_proven(requirements, "stage2_selected_material_shader_contract", path):
            reasons.append("SELECTED_MATERIAL_SHADER_NOT_BOUND" if material_cook else
                           "SELECTED_MATERIAL_SHADER_NOT_SAVED")
        if material_cook and material_cook["per_effect"][path]["uncooked_count"]:
            reasons.append("MATERIAL_COOK_NOT_FINISHED")
        if (material_cook and material_cook["per_effect"][path]
                ["non_material_renderer_resource_count"]):
            reasons.append("RENDERER_NON_MATERIAL_RESOURCE_BINDING_UNASSESSED")
        if not _source_contract_proven(requirements, "stage2_owner_activation_contract", path):
            reasons.append("OWNER_ACTIVATION_SOURCE_CONTRACT_UNPROVEN")
        if (effect["saved_engine"].startswith("5.0.")
                and not _source_contract_proven(
                    requirements, "stage2_original_version_behavior_contract", path)):
            reasons.append("ORIGINAL_UE50_BEHAVIOR_VS_UE511_CONVERSION_UNPROVEN")
        if (domain.get("programs_with_external", 0)
                and not _source_contract_proven(requirements, "stage2_external_di_contract", path)):
            reasons.append("EXTERNAL_DI_CALL_VALUES_AND_CONTEXT_NOT_TRACED")
        if ((domain.get("compiled_event_reads") or domain.get("compiled_event_writes"))
                and not _source_contract_proven(requirements, "stage2_event_timing_contract", path)):
            reasons.append("EVENT_ROWS_AND_ORDER_NOT_TRACED")
        if (lifecycle[path].get("active_ribbons", 0)
                and not _source_contract_proven(requirements, "stage2_ribbon_timing_contract", path)):
            reasons.append("RIBBON_TIMED_GEOMETRY_NOT_TRACED")
        if (any("GPUCompute" in str(stage.get("usage", ""))
                for stage in effect.get("stages", []))
                and not _source_contract_proven(requirements, "stage2_gpu_dispatch_contract", path)):
            reasons.append("GPU_DISPATCH_AND_RNG_NOT_TRACED")
        external_inputs = []
        if effect.get("source_exposed_parameters"):
            external_inputs.append("HOST_USER_PARAMETER_OVERRIDE_VALUE_REQUIRED_AT_EXECUTION")
        external_inputs.append("OWNER_ACTIVATION_EVENT_REQUIRED_AT_EXECUTION")
        for missing_path, result in missing_rows.items():
            if any(missing_path in json.dumps(material, ensure_ascii=False)
                   for material in material_rows):
                result["active_renderer_effects"].append(path)
                reasons.append("MISSING_REFERENCE_ON_ACTIVE_MATERIAL_CHAIN")
        for reason in reasons:
            reason_effects[reason].append(path)
        rows.append({"effect": path, "pack": effect["pack"],
                     "selected_renderer_count": len(selected_renderers),
                     "selected_material_resource_rows": len(material_rows),
                     "fresh_compiled_programs": domain.get("fresh_compiled_programs", 0),
                     "compiled_default_di_status": di[path].get("status"),
                     "material_cook": material_cook.get("per_effect", {}).get(path),
                     "compiled_call_candidate_counts": compiled_calls,
                     "unclosed_versioned_families": family_gaps,
                     "external_input_requirements": external_inputs,
                     "source_behavior_status": ("PARTIAL" if reasons else
                                                "SOURCE_SEMANTICS_PROVEN_FULL"),
                     "unclosed_reason_codes": sorted(set(reasons))})
    for result in missing_rows.values():
        result["active_renderer_effects"].sort()
        result["status"] = ("ACTIVE_MATERIAL_CHAIN_REFERENCE_SHADER_IMPACT_UNASSESSED"
                            if result["active_renderer_effects"] else
                            "NO_DIRECT_SELECTED_RENDERER_MATERIAL_CHAIN_JOIN")
    if sum(row["selected_renderer_count"] for row in rows) != 385:
        raise ValueError("STAGE2_SELECTED_RENDERER_COUNT_CHANGED")
    fully_explained = sum(row["source_behavior_status"] == "SOURCE_SEMANTICS_PROVEN_FULL"
                          for row in rows)
    return {"status": "SOURCE_BEHAVIOR_CLOSED" if fully_explained == len(rows) else "NOT_CLOSED",
            "scope": "ALL50_SOURCE_BEHAVIOR_ONLY",
            "source_engine_scope": "UE50_ORIGINALS_LOADED_IN_UE511_EDITOR",
            "runtime_parity": "NOT_TESTED", "effects_total": len(rows),
            "fully_explained_effects": fully_explained,
            "family_version_status_counts": dict(sorted(version_status.items())),
            "shared_unclosed_family_priority": unclosed_families[:20],
            "reason_effect_counts": {key: len(value)
                                     for key, value in sorted(reason_effects.items())},
            "reason_affected_effects": {key: sorted(value)
                                        for key, value in sorted(reason_effects.items())},
            "missing_source_references": missing_rows,
            "per_effect": rows,
            "next_shared_bundle": {
                "name": "COMMON_LIFECYCLE_BIRTH_SOURCE_RULES",
                "affected_effects": 50,
                "selected_emitter_state_calls": 371,
                "selected_particle_state_calls": 371,
                "selected_initialize_calls": 350,
                "input": "saved selected UE5.1.1 graph branches + compiled HLSL + pinned native source",
                "exit": "conditional birth/update/death and owner-state rules with exact inputs, ordering, provenance and negative tests; no host values invented",
                "independent_blocker": "126 active material leaves still lack selected compiled shader evidence",
            },
            "limits": [
                "A selected graph/compiled program is not an exact timed UE execution trace",
                "Later scoped semantic notes do not close an entire function family",
                "External host input is an explicit variable, not an invented constant",
                "Material-cook result was not available in saved local evidence",
            ]}


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--triage", required=True, type=Path)
    parser.add_argument("--material-cook-dir", type=Path)
    args = parser.parse_args()
    requirements = json.loads(args.requirements.read_text())
    triage = json.loads(args.triage.read_text())
    if args.material_cook_dir:
        requirements["stage2_material_cook_recovery"] = load_material_cook_recovery(
            requirements, args.material_cook_dir)
    result = classify(requirements, triage)
    requirements["stage2_batch_exit_gate"] = result
    temporary = args.requirements.with_suffix(".json.stage2_pending")
    with temporary.open("w") as stream:
        json.dump(requirements, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(temporary, args.requirements)
    print(json.dumps({key: result[key] for key in (
        "status", "effects_total", "fully_explained_effects",
        "family_version_status_counts", "reason_effect_counts")}, sort_keys=True))


if __name__ == "__main__":
    main()
