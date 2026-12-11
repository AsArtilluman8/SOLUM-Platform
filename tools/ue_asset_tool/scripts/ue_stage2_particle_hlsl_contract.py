#!/usr/bin/env python3
"""Hash-join selected ParticleState calls to UE5.1.1 compiled CPU/GPU HLSL.

No SOLUM runtime or frame outcome is inferred. GPU composite code is checked
separately from the selected update-stage view.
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


PARTICLE = "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"
HELPER = re.compile(r"\b((?:NiagaraScript_\d+_Particle|CustomHlsl[0-9A-Fa-f]+)_Func_)\s*\(")
NUMBERED = re.compile(r"\bNiagaraScript_\d+_Particle_Func_Output_[A-Za-z_][A-Za-z0-9_]*"
                      r"|\bCustomHlsl[0-9A-Fa-f]+_Func_Output_[A-Za-z_][A-Za-z0-9_]*"
                      r"|\b(?:Result\d*|Constant\d*|NiagaraScript_\d+|CustomHlsl[0-9A-Fa-f]+)")
SCOPED_EQUATIONS = {
    "163922a55771e731a685ebe1254dc0c8208bedf07d2f0b573c85310d2a88bff3":
        "age'=age+dt; L=max(lifetime,1e-5); alive'=alive && ((age<=engineDt && lifetime>1e-6) || age'<L); normalizedAge'=clamp(age'/L,0,1)",
    "5cd7fa0253a35aca4d487e4da48b45ebb520456d8d29eaa910666cba39f5a926":
        "age'=age+dt; L=max(lifetime,1e-5); alive'=alive && ((age<=engineDt && lifetime>1e-6) || age'<L); normalizedAge'=saturate(age'/L) via compiled GPU CustomHlsl",
    "2c2c254c9532e07aa6dcb31dd57837bf69b8323ae7742454675bcc0be70e15d1":
        "UpdateAge alias: age'=age+dt; L=max(lifetime,1e-5); alive'=alive && age'<L-1e-4; normalizedAge'=age'/L",
    "4d0b627046836ce28f04a369bf21bb88d509da48bf0e314bbe7b48098262f0ae":
        "ParticleState alias: age'=age+dt; L=max(lifetime,1e-5); alive'=alive && age'<L-1e-4; normalizedAge'=age'/L",
    "52bad0a33affc6703f66f91268b873eff11801d0d9cad0bf2d2960bb4c661470":
        "inactive=(emitterExecutionState!=0 || systemExecutionState!=0); mayDie=letInfinitelyLivedDieOnDeactivate && inactive; loop=loopParticlesLifetime && !mayDie; age'=loop?ModuloPrecise(age+dt,max(lifetime,1e-5)):age+dt; alive'=alive && !(mayDie && age'>max(lifetime,1e-5)-1e-4); normalizedAge'=age'/max(lifetime,1e-5)",
}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def file_digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def extract_function_body(code: str, name: str) -> str | None:
    match = re.search(r"\bvoid\s+" + re.escape(name) + r"\s*\([^;{}]*\)\s*\{", code)
    if not match:
        return None
    start = code.index("{", match.start())
    depth = 0
    for position in range(start, len(code)):
        if code[position] == "{":
            depth += 1
        elif code[position] == "}":
            depth -= 1
            if depth == 0:
                return code[start:position + 1]
    raise ValueError("HLSL_FUNCTION_UNBALANCED:" + name)


def canonicalize_body(body: str) -> str:
    body = body.replace("Context.MapUpdate", "Context.Map")
    body = body.replace("Context.MapSpawn", "Context.Map")
    aliases, counts = {}, Counter()

    def alias(match: re.Match) -> str:
        token = match.group(0)
        if "_Particle_Func_Output_" in token:
            kind = "HelperOutput"
        elif "_Func_Output_" in token:
            kind = "CustomOutput"
        elif token.startswith("CustomHlsl"):
            kind = "CustomHlsl"
        else:
            kind = "NiagaraScript" if token.startswith("NiagaraScript_") else re.match(r"[A-Za-z]+", token).group(0)
        if token not in aliases:
            counts[kind] += 1
            aliases[token] = kind + str(counts[kind])
        return aliases[token]

    return " ".join(NUMBERED.sub(alias, body).split())


def function_signature(code: str, display_name: str) -> tuple[str, str] | None:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", display_name):
        raise ValueError("UNASSESSED_PARTICLE_CALL_ALIAS:" + display_name)
    body = extract_function_body(code, display_name + "_Emitter_Func_")
    if body is None:
        return None
    helpers, seen = [], set()
    frontier = sorted(set(HELPER.findall(body)))
    while frontier:
        name = frontier.pop(0)
        if name in seen:
            continue
        seen.add(name)
        if len(seen) > 16:
            raise ValueError("HLSL_PARTICLE_HELPER_CLOSURE_UNBOUNDED")
        helper_body = extract_function_body(code, name)
        if helper_body is None:
            raise ValueError("HLSL_PARTICLE_HELPER_DEFINITION_MISSING:" + name)
        helpers.append(canonicalize_body(helper_body))
        frontier.extend(sorted(set(HELPER.findall(helper_body)) - seen))
    canonical = canonicalize_body(body) + "\nHELPERS\n" + "\n".join(sorted(helpers))
    return digest(canonical), canonical


def analyze(requirements: dict, archive_path: Path) -> dict:
    if file_digest(archive_path) != requirements["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("STAGE2_COMPILED_ARCHIVE_HASH_MISMATCH")
    effect_by_path = {row["asset_path"]: row for row in requirements["effects"]}
    if len(effect_by_path) != 50:
        raise ValueError("STAGE2_EFFECT_ROOT_COUNT_CHANGED")
    groups = {}
    counts = Counter()
    per_effect = {}
    unresolved = []
    seen_roots = set()
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if not (member.isfile() and member.name.startswith("stage2/systems/")
                    and member.name.endswith(".json")):
                continue
            document = json.load(archive.extractfile(member))
            root = document["system_path"]
            if root not in effect_by_path or root in seen_roots:
                raise ValueError("STAGE2_COMPILED_SYSTEM_ROOT_MISMATCH:" + root)
            seen_roots.add(root)
            after = {row["path"]: row for row in document["after"]}
            if len(after) != len(document["after"]):
                raise ValueError("STAGE2_DUPLICATE_COMPILED_PATH:" + root)
            local = []
            for stage in effect_by_path[root]["stages"]:
                calls = [call for call in stage.get("module_calls", [])
                         if call.get("script_path") == PARTICLE]
                if not calls:
                    continue
                if len(calls) != 1 or stage["usage"] != "ParticleUpdateScript":
                    unresolved.append({"effect": root, "stage": stage["script_key"],
                                       "reason": "PARTICLE_CALL_CARDINALITY_OR_STAGE_UNKNOWN"})
                    continue
                key = stage["script_key"].split("@", 1)[0]
                compiled = after.get(key)
                source = stage["current_compiled_source"]
                code_fields = source.get("code", {})
                if compiled is None or len(code_fields) != 1 or not source.get("source_synchronized"):
                    unresolved.append({"effect": root, "stage": key,
                                       "reason": "SELECTED_COMPILED_STAGE_UNAVAILABLE"})
                    continue
                field = next(iter(code_fields))
                if field not in ("LastHlslTranslation", "LastHlslTranslationGPU"):
                    unresolved.append({"effect": root, "stage": key,
                                       "reason": "SELECTED_HLSL_FIELD_UNASSESSED"})
                    continue
                code = compiled["vm_fields"].get(field, "")
                if digest(code) != code_fields[field]["sha256"] or len(code.encode("utf-8")) != code_fields[field]["bytes"]:
                    raise ValueError("SELECTED_HLSL_IDENTITY_MISMATCH:" + key)
                display_name = calls[0]["function_display_name"]
                signature = function_signature(code, display_name)
                if signature is None:
                    unresolved.append({"effect": root, "stage": key,
                                       "reason": "PARTICLE_FUNCTION_BODY_NOT_FOUND"})
                    continue
                signature_hash, canonical = signature
                mode = "GPU_COMPOSITE" if field == "LastHlslTranslationGPU" else "CPU_UPDATE"
                if mode == "GPU_COMPOSITE":
                    composite_rows = [row for row in document["after"]
                                      if row["usage"] == "ParticleGPUComputeScript"
                                      and row["path"].startswith(stage["owner"] + ".")]
                    if len(composite_rows) != 1:
                        unresolved.append({"effect": root, "stage": key,
                                           "reason": "GPU_COMPOSITE_OWNER_JOIN_NOT_UNIQUE"})
                        continue
                    composite_code = composite_rows[0]["vm_fields"].get(field, "")
                    composite_signature = function_signature(composite_code, display_name)
                    if composite_signature is None or composite_signature[0] != signature_hash:
                        unresolved.append({"effect": root, "stage": key,
                                           "reason": "GPU_COMPOSITE_PARTICLE_BODY_DIVERGED"})
                        continue
                choice_values = [row["choice"] for row in calls[0]["source_selection"]["static_choices"].values()
                                 if row["parameter"] == "Kill Particles When Lifetime Has Elapsed"]
                if len(choice_values) != 1 or choice_values[0] not in ("true", "false"):
                    raise ValueError("PARTICLE_STATIC_BRANCH_IDENTITY_MISMATCH:" + key)
                choice = choice_values[0]
                group = groups.setdefault(signature_hash, {
                    "canonical_body_and_helpers": canonical, "count": 0,
                    "version_counts": Counter(), "kill_choice_counts": Counter(),
                    "mode_counts": Counter(), "representative_stage": key,
                    "representative_selected_program_sha256": code_fields[field]["sha256"]})
                if group["canonical_body_and_helpers"] != canonical:
                    raise ValueError("PARTICLE_SIGNATURE_HASH_COLLISION")
                group["count"] += 1
                group["version_counts"][calls[0]["selected_version"]] += 1
                group["kill_choice_counts"][choice] += 1
                group["mode_counts"][mode] += 1
                counts[mode] += 1
                local.append({"stage": key, "signature": signature_hash,
                              "version": calls[0]["selected_version"],
                              "kill_lifetime": choice, "mode": mode})
            per_effect[root] = local
    if seen_roots != set(effect_by_path):
        raise ValueError("STAGE2_COMPILED_ROOT_SET_INCOMPLETE")
    return {"status": ("SELECTED_UE511_PARTICLE_HLSL_JOIN_COMPLETE"
                       if not unresolved and sum(counts.values()) == 371 else "PARTIAL"),
            "source_archive_sha256": requirements["stage2_editor_supplement"]["archive_sha256"],
            "selected_calls_joined": sum(counts.values()),
            "mode_counts": dict(counts),
            "distinct_source_bodies": len(groups),
            "source_equations_status": ("FIVE_EXACT_SIGNATURES_REVIEWED_SCOPED"
                                        if set(groups) == set(SCOPED_EQUATIONS) else "UNASSESSED_SIGNATURES_REMAIN"),
            "source_equations_by_signature": {key: SCOPED_EQUATIONS[key] for key in groups
                                              if key in SCOPED_EQUATIONS},
            "signature_groups": {key: {name: dict(value) if isinstance(value, Counter) else value
                                       for name, value in group.items()}
                                 for key, group in groups.items()},
            "per_effect": per_effect,
            "unresolved": unresolved,
            "limits": ["Only selected generated module HLSL bodies are joined, not host values or full timed UE execution",
                       "Symbolic ModuloPrecise and NiagaraAll/native math semantics remain separate source dependencies",
                       "GPU composite body equality does not establish dispatch count, RNG state, or visual parity",
                       "Material shader, other module families, original UE5.0 behavior and SOLUM runtime remain separate"]}


def mark_scoped_family_evidence(data: dict, result: dict) -> bool:
    if (result["status"] != "SELECTED_UE511_PARTICLE_HLSL_JOIN_COMPLETE"
            or result["source_equations_status"] != "FIVE_EXACT_SIGNATURES_REVIEWED_SCOPED"):
        return False
    versions = data["families"][PARTICLE]["versions"]
    if set(versions) != {"5257D106491301709E7D6B9213DEE327",
                         "AE768863410258ABBB1ACA98A10435B9"}:
        raise ValueError("PARTICLE_FAMILY_VERSION_SET_CHANGED")
    for version in versions.values():
        if version["semantic_status"] not in ("SOURCE_SEMANTICS_UNKNOWN",
                                               "SELECTED_HLSL_EQUATIONS_PROVEN_MODULO_DEPENDENCY_OPEN"):
            raise ValueError("PARTICLE_FAMILY_STATUS_REQUIRES_REVIEW")
        version["semantic_status"] = "SELECTED_HLSL_EQUATIONS_PROVEN_MODULO_DEPENDENCY_OPEN"
        version["semantic_evidence_field"] = "stage2_particle_hlsl_contract"
        version["semantic_limit"] = "selected UE5.1.1 compiled module body only; native ModuloPrecise, scheduler, host inputs and original UE5.0 parity not certified"
    return True


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    path = Path(data["stage2_editor_supplement"]["archive_path"])
    result = analyze(data, path)
    mark_scoped_family_evidence(data, result)
    data["stage2_particle_hlsl_contract"] = result
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2-particle-hlsl-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(temporary, args.requirements)
    print(json.dumps({key: result[key] for key in ("status", "selected_calls_joined",
                                                 "mode_counts", "distinct_source_bodies")},
                     sort_keys=True))
    if result["unresolved"]:
        print(json.dumps({"unresolved_count": len(result["unresolved"]),
                          "first": result["unresolved"][:5]}, sort_keys=True))


if __name__ == "__main__":
    main()
