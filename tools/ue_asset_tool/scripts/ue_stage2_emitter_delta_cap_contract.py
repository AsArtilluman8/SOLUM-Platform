#!/usr/bin/env python3
"""Certify the UE5.1.1 emitter-derived system delta cap, not UE5.0 parity."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
SYSTEM_CPP_SHA256 = "7c6ff80fd4cadc955416f481a0982f08d8eeeab95f70f7ef5709f17bd39ea88f"
SIMULATION_CPP_SHA256 = "0462e38df817befe3e217ab94025d2ed7d2c98419a6a35ae1ad204176f9c5941"
SYSTEM_CPP = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraSystem.cpp"
SIMULATION_CPP = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraSystemSimulation.cpp"
ITEMS = (
    "EMITTER_SIM_PROPERTY::bLimitDeltaTime=True",
    "EMITTER_SIM_PROPERTY::MaxDeltaTimePerTick=0.125000",
)


def sha256(body):
    return hashlib.sha256(body).hexdigest()


def fetch_source(path):
    url = f"repos/EpicGames/UnrealEngine/contents/{path}?ref={COMMIT}"
    result = subprocess.run(["gh", "api", url, "--jq", ".content"],
                            check=True, capture_output=True, text=True)
    return base64.b64decode("".join(result.stdout.split()))


def verify_source(system_cpp, simulation_cpp):
    if sha256(system_cpp) != SYSTEM_CPP_SHA256 or sha256(simulation_cpp) != SIMULATION_CPP_SHA256:
        raise ValueError("DELTA_CAP_SOURCE_HASH_CHANGED")
    system = system_cpp.decode("utf-8")
    simulation = simulation_cpp.decode("utf-8")
    required_system = (
        "MaxDeltaTime.Reset();",
        "if (Handle.GetIsEnabled() && EmitterData)",
        "if (EmitterCompiledData.IsValidIndex(i))",
        "if (EmitterData->bLimitDeltaTime)",
        "FMath::Min(MaxDeltaTime.GetValue(), EmitterData->MaxDeltaTimePerTick)",
    )
    for fragment in required_system:
        if fragment not in system:
            raise ValueError("DELTA_CAP_SYSTEM_RULE_CHANGED:" + fragment)
    required_simulation = (
        "MaxDeltaTime = System->GetMaxDeltaTime();",
        "if (System->HasFixedTickDelta())",
        "Tick_GameThread_Internal(FixedDelta, nullptr);",
        "if (MaxDeltaTime.IsSet() && !System->HasFixedTickDelta())",
        "DeltaSeconds = FMath::Clamp(DeltaSeconds, 0.0f, MaxDeltaTime.GetValue());",
        "if (MaxDeltaTime.IsSet())",
        "DeltaSeconds = System->GetFixedTickDeltaTime();",
    )
    for fragment in required_simulation:
        if fragment not in simulation:
            raise ValueError("DELTA_CAP_SIMULATION_RULE_CHANGED:" + fragment)
    tick = simulation.split("void FNiagaraSystemSimulation::Tick_GameThread_Internal(", 1)[1].split(
        "void FNiagaraSystemSimulation::Spawn_GameThread(", 1)[0]
    spawn = simulation.split("void FNiagaraSystemSimulation::Spawn_GameThread(", 1)[1].split(
        "void FNiagaraSystemSimulation::", 1)[0]
    if (tick.index("if (MaxDeltaTime.IsSet() && !System->HasFixedTickDelta())") >
            tick.index("UNiagaraScript* SystemSpawnScript") or
            spawn.index("if (MaxDeltaTime.IsSet())") >
            spawn.index("if (System->HasFixedTickDelta())")):
        raise ValueError("DELTA_CAP_APPLY_ORDER_CHANGED")


def verify_saved_inputs(data):
    worklist = data["stage2_active_dependency_worklist"]
    for key in ITEMS:
        row = worklist["items"][key]
        if VERSION not in row["source_versions"] or row["kind"] != "EMITTER_SIM_PROPERTY":
            raise ValueError("DELTA_CAP_WORKLIST_IDENTITY_CHANGED:" + key)
    affected = {effect["asset_path"] for effect in data["effects"]
                if effect["saved_engine"] == VERSION}
    if len(affected) != 28 or any(set(worklist["items"][key]["effect_refs"]) & affected != affected
                               for key in ITEMS):
        raise ValueError("DELTA_CAP_EFFECT_COVERAGE_CHANGED")
    enabled = 0
    for effect in data["effects"]:
        if effect["asset_path"] not in affected:
            continue
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            props = emitter["simulation_properties"]
            if (props.get("bLimitDeltaTime") != "True" or
                    props.get("MaxDeltaTimePerTick") != "0.125000"):
                raise ValueError("DELTA_CAP_ENABLED_EMITTER_VALUE_CHANGED:" + effect["asset_path"])
            enabled += 1
    if enabled != 172:
        raise ValueError("DELTA_CAP_ENABLED_EMITTER_COUNT_CHANGED")
    return sorted(affected), enabled


def reference_delta(raw_delta, cap, fixed_delta=None):
    """Small source-derived vector, not an independent UE runtime simulation."""
    if fixed_delta is not None:
        return fixed_delta
    if cap is None:
        return raw_delta
    return max(0.0, min(raw_delta, cap))


def contract():
    return {
        "inputs": "Per-enabled-emitter bLimitDeltaTime bool and MaxDeltaTimePerTick float; system raw DeltaSeconds float; optional fixed tick interval",
        "defaults_overrides": "Saved 172 enabled UE5.1.1 emitters in 28 effects: bLimitDeltaTime=True and MaxDeltaTimePerTick=0.125000s; disabled/uncompiled emitter is excluded from system cap",
        "branch": "System cap is minimum enabled+compiled limiting-emitter max; no such emitter leaves cap unset; ordinary tick clamps only without fixed tick; spawn phase clamps if set then fixed tick overrides it",
        "ordering": "UNiagaraSystem caches cap from enabled emitters with valid compiled data; FNiagaraSystemSimulation reads it at initialization; ordinary tick clamps before system scripts; spawn phase clamps before fixed-step override and system spawn scripts",
        "time": "Normal tick: clamp(rawDelta,0,systemCap) when cap set and no fixed tick; fixed tick uses fixed interval/substep budget; initial spawn uses cap then fixed interval override",
        "units": "Seconds; saved cap=0.125000 seconds",
        "space": "NOT_APPLICABLE: temporal system parameter, no spatial transform",
        "rng": "NOT_APPLICABLE: no random sampling in this cap rule",
        "state": "Cached optional MaxDeltaTime belongs to system simulation; fixed-step budget/age is separately maintained by UE",
        "outputs": "DeltaSeconds sent to system tick/spawn and downstream parameter setup under the selected phase",
        "side_effects": "Changes simulation time progression when raw frame delta exceeds cap; does not itself spawn particles",
        "resource_binding": "NOT_APPLICABLE: no material/texture/DI binding; requires enabled emitter compiled data",
        "typed_external_inputs": "Game-thread frame DeltaSeconds float and optional system fixed tick float are runtime inputs; emitter cap flags/values are saved emitter properties",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--system-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("DELTA_CAP_UE_SOURCE_COMMIT_CHANGED")
    system_cpp = args.system_source.read_bytes()
    simulation_cpp = fetch_source(SIMULATION_CPP)
    verify_source(system_cpp, simulation_cpp)
    affected, enabled = verify_saved_inputs(data)
    for key in ITEMS:
        publish_version_proof(
            data, key, VERSION, contract(),
            ["UE5.1.1:" + SYSTEM_CPP + ":1750-1785:sha256=" + SYSTEM_CPP_SHA256,
             "UE5.1.1:" + SIMULATION_CPP + ":650-658,1136-1155,1203-1206,1444-1452:sha256=" + SIMULATION_CPP_SHA256,
             "UE_EDITOR_SAVED:effects[].emitters[].simulation_properties:enabled=" + str(enabled)],
            ["ue_stage2_emitter_delta_cap_contract.py:source_hash,values,ordering,negative_vectors"],
            "ue_stage2_emitter_delta_cap_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print("DELTA_CAP_AFFECTED_EFFECTS=" + str(len(affected)))
    print("DELTA_CAP_ENABLED_EMITTERS=" + str(enabled))
    print_status(data)


if __name__ == "__main__":
    main()
