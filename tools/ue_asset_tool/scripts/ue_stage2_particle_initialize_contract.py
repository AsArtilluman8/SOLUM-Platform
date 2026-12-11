#!/usr/bin/env python3
"""Batch selected ParticleState/Initialize requirements from saved UE evidence.

This is source-branch inventory, not a particle simulator or runtime parity test.
"""

from collections import Counter, defaultdict
import argparse
import json
import os
from pathlib import Path
import tempfile


PARTICLE = "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"
INIT = "/Niagara/Modules/Spawn/Initialization/InitializeParticle.InitializeParticle"
INIT_V2 = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
ZERO_VERSION = "00000000000000000000000000000000"
PARTICLE_VERSIONS = {"5257D106491301709E7D6B9213DEE327",
                     "AE768863410258ABBB1ACA98A10435B9"}
SELECTED_STATUS = "STATIC_PRUNED_POSSIBLE_REQUIREMENTS_NOT_COMPILED_CULLING"


def selected_choices(call: dict) -> dict[str, str]:
    selection = call.get("source_selection", {})
    if selection.get("status") != SELECTED_STATUS or selection.get("missing"):
        raise ValueError("SELECTED_SOURCE_BRANCH_UNVERIFIED:" + call["script_path"])
    choices = {}
    for value in selection.get("static_choices", {}).values():
        parameter, choice = value.get("parameter"), value.get("choice")
        if not parameter or choice in (None, "UNKNOWN"):
            raise ValueError("STATIC_CHOICE_UNKNOWN:" + call["script_path"])
        if parameter in choices and choices[parameter] != choice:
            raise ValueError("STATIC_CHOICE_CONFLICT:" + call["script_path"] + ":" + parameter)
        choices[parameter] = choice
    return choices


def summarize_calls(effects: list[dict]) -> dict:
    if len({effect["asset_path"] for effect in effects}) != len(effects):
        raise ValueError("DUPLICATE_EFFECT_ROOT")
    counts = Counter()
    particle_versions, kill_choices = Counter(), Counter()
    init_choice_counts = defaultdict(Counter)
    per_effect = {}
    for effect in effects:
        local = Counter()
        for stage in effect["stages"]:
            for call in stage.get("module_calls", []):
                path = call.get("script_path")
                if path not in (PARTICLE, INIT, INIT_V2):
                    continue
                choices = selected_choices(call)
                version = call.get("selected_version")
                if path == PARTICLE:
                    if version not in PARTICLE_VERSIONS:
                        raise ValueError("UNASSESSED_PARTICLE_STATE_VERSION:" + str(version))
                    choice = choices.get("Kill Particles When Lifetime Has Elapsed")
                    if choice not in ("true", "false"):
                        raise ValueError("PARTICLE_STATE_KILL_BRANCH_UNRESOLVED")
                    counts["particle_state_calls"] += 1
                    local["particle_state"] += 1
                    particle_versions[version] += 1
                    kill_choices[choice] += 1
                elif path == INIT:
                    if version != ZERO_VERSION or choices:
                        raise ValueError("UNASSESSED_LEGACY_INITIALIZE_BRANCH")
                    counts["initialize_legacy_calls"] += 1
                    local["initialize_legacy"] += 1
                else:
                    if version != ZERO_VERSION or not choices:
                        raise ValueError("UNASSESSED_INITIALIZE_V2_BRANCH")
                    for required in ("Lifetime Mode", "Color Mode", "Position Mode"):
                        if required not in choices:
                            raise ValueError("INITIALIZE_V2_REQUIRED_BRANCH_UNRESOLVED:" + required)
                    counts["initialize_v2_calls"] += 1
                    local["initialize_v2"] += 1
                    for parameter, choice in choices.items():
                        init_choice_counts[parameter][choice] += 1
        per_effect[effect["asset_path"]] = {key: local.get(key, 0) for key in
                                             ("particle_state", "initialize_legacy", "initialize_v2")}
    return {
        "status": "SOURCE_SELECTED_BRANCH_REQUIREMENTS_ONLY",
        "effects_total": len(effects),
        "counts": dict(counts),
        "particle_state_version_counts": dict(sorted(particle_versions.items())),
        "particle_state_kill_choice_counts": dict(sorted(kill_choices.items())),
        "initialize_v2_choice_counts": {key: dict(sorted(value.items()))
                                        for key, value in sorted(init_choice_counts.items())},
        "per_effect": per_effect,
        "source_graphs": {
            "particle_state_5257": "export/graphs/891d9c2ee9c304cf299081e7d47e472f.json",
            "particle_state_AE76": "export/graphs/568863a182ce03996585343570cdf007.json",
        },
        "selected_rule_scope": [
            "ParticleState true selects lifetime-expiration branch; false selects infinitely-lived branch; do not erase owner-deactivation handling",
            "Initialize V2 branch counts are call-specific static selections, not final dynamic values or generated particle samples",
            "Legacy Initialize is a separate source family, not aliased to V2",
        ],
        "limits": [
            "Exact Alive formula, module overrides, RNG and call order are not certified by branch counts",
            "The graph archive was loaded by UE5.1.1; original UE5.0 behavior is not proven",
            "No SOLUM runtime execution, selected material shader, or visual parity is claimed",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_text())
    if data.get("schema") != "solum.ue_source_behavior_requirements.v1":
        raise ValueError("STAGE2_LEDGER_SCHEMA_INVALID")
    result = summarize_calls(data["effects"])
    result["source_export_archive_sha256"] = data["authority"]["editor_export_archive_sha256"]
    result["selected_engine"] = "UE5.1.1_EDITOR_LOAD"
    if result["effects_total"] != 50 or result["counts"] != {
            "particle_state_calls": 371, "initialize_legacy_calls": 75,
            "initialize_v2_calls": 350}:
        raise ValueError("SELECTED_PARTICLE_INITIALIZE_COUNTS_CHANGED")
    old = data["stage2_selected_lifecycle_ribbon_contract"]["per_effect"]
    if set(old) != set(result["per_effect"]):
        raise ValueError("SELECTED_PARTICLE_EFFECT_ROOT_JOIN_MISMATCH")
    data["stage2_particle_initialize_contract"] = result
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2-particle-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    os.replace(temporary, args.requirements)
    print(json.dumps({"status": result["status"], "effects": result["effects_total"],
                      "counts": result["counts"],
                      "particle_state_kill": result["particle_state_kill_choice_counts"]},
                     sort_keys=True))


if __name__ == "__main__":
    main()
