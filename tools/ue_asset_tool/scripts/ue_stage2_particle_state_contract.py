#!/usr/bin/env python3
"""Exact UE5.1.1 ParticleState graph/selected-HLSL contract; no runtime claim."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from ue_stage2_easy_vector_contract import (
    SATURATE, SOURCE, VERSION, load_graphs, parameter_map_defaults, properties,
    pure_contract, sha_file)
from ue_stage2_particle_hlsl_contract import SCOPED_EQUATIONS
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


PREFIX = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState@"
CURRENT = PREFIX + "5257D106491301709E7D6B9213DEE327"
OLDER = PREFIX + "AE768863410258ABBB1ACA98A10435B9"
SPECS = {
    CURRENT: ("a88ec8d72d6bdc5fde25d94242bbcbf3df6ef7707ce8aedf8f4dd401a1e373c3", 61, 1, False),
    OLDER: ("92bd9963864b10f4acdda02db91f102bb33166a9de55a781fde4c6c988c3a724", 58, 0, False),
}
PROJECTIONS = {
    CURRENT: "72b52af5c395916324d099e7b1aa5a74dfae17cd1f74a89aff8a759bced6eeba",
    OLDER: "cc74c72802892e73850000bc0fe1675f46aba43444a0d83d51876aa2ac35dc96",
}
SHADER = ("Shaders/Private/NiagaraEmitterInstanceShader.usf",
          "b56f11f360d7b61543d4626d0d61db1812ab9b57fe7624e47c624a05e0814968")
HLSL_COUNTS = {
    "163922a55771e731a685ebe1254dc0c8208bedf07d2f0b573c85310d2a88bff3": (140, {CURRENT: 140}, {"true": 140}, {"CPU_UPDATE": 140}),
    "5cd7fa0253a35aca4d487e4da48b45ebb520456d8d29eaa910666cba39f5a926": (57, {CURRENT: 57}, {"true": 57}, {"GPU_COMPOSITE": 57}),
    "2c2c254c9532e07aa6dcb31dd57837bf69b8323ae7742454675bcc0be70e15d1": (119, {OLDER: 119}, {"true": 119}, {"CPU_UPDATE": 119}),
    "4d0b627046836ce28f04a369bf21bb88d509da48bf0e314bbe7b48098262f0ae": (31, {OLDER: 31}, {"true": 31}, {"CPU_UPDATE": 24, "GPU_COMPOSITE": 7}),
    "52bad0a33affc6703f66f91268b873eff11801d0d9cad0bf2d2960bb4c661470": (24, {CURRENT: 23, OLDER: 1}, {"false": 24}, {"CPU_UPDATE": 24}),
}


def semantic_projection(graph):
    """All non-comment wiring/defaults and operation/selector/child identities."""
    keys = ("OpName", "Input", "InputParameterName", "FunctionScript",
            "SelectedScriptVersion", "OutputVars", "PinOutputToPinDefaultPersistentId")
    return [{"class": node["class"],
             "properties": {key: properties(node)[key] for key in keys
                            if key in properties(node)},
             "pins": [{key: p[key] for key in ("key", "name", "direction",
                       "default_value", "linked_pin_keys")} for p in node["pins"]]}
            for node in graph["nodes"] if node["class"] != "EdGraphNode_Comment"]


def verify_graph(data, item, graph):
    projected = json.dumps(semantic_projection(graph), sort_keys=True,
                           separators=(",", ":")).encode()
    if (len(graph["nodes"]) != SPECS[item][1] or
            hashlib.sha256(projected).hexdigest() != PROJECTIONS[item]):
        raise ValueError("PARTICLE_STATE_GRAPH_SEMANTICS_CHANGED:" + item)
    indices = [i for i, node in enumerate(graph["nodes"])
               if node["class"] == "NiagaraNodeParameterMapGet"]
    defaults, map_sha = parameter_map_defaults(data, graph, indices)
    child_map = 27 if item == CURRENT else 28
    expected = {
        "DataInstance.Alive": ("true", []),
        "Module.Loop Particles Lifetime": ("false", []),
        "Particles.Age": ("0.000000", []),
        "Module.DeltaTime": ("0.000000", [f"{child_map}:1"]),
        "Module.Lifetime": ("5.000", [f"{child_map}:2"]),
        "Engine.DeltaTime": ("0.000000", []),
        "Particles.Lifetime": ("0.000000", []),
        "Module.Let Infinitely Lived Particles Die When Emitter Deactivates": ("false", []),
        "Emitter.ExecutionState": ("Active", []),
        "System.ExecutionState": ("Active", []),
    }
    if item == CURRENT:
        expected["Transient.FirstFrame"] = ("false", [])
    if defaults != expected:
        raise ValueError("PARTICLE_STATE_TYPED_DEFAULTS_CHANGED")
    return map_sha


def verify_sources(root):
    sources = {name: SOURCE[name] for name in (
        "NiagaraEditorCommon.cpp", "NiagaraNodeParameterMapGet.cpp",
        "NiagaraNodeStaticSwitch.cpp", "NiagaraNodeIf.cpp")}
    sources["NiagaraEmitterInstanceShader.usf"] = SHADER
    for name, (relative, expected) in sources.items():
        if sha_file(root / relative) != expected:
            raise ValueError("PARTICLE_STATE_SOURCE_CHANGED:" + name)
    shader = (root / SHADER[0]).read_text()
    ops = (root / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    if ("float ModuloPrecise(float x, float y){ return x - y * trunc(x/y); }" not in shader or
            "bool NiagaraAll(bool b) { return b; }" not in shader or
            'TEXT("ModuloPrecise({0}, {1})")' not in ops):
        raise ValueError("PARTICLE_STATE_MODULO_OR_SCALAR_COMPARISON_CHANGED")
    return sources


def verify_saved_hlsl(data):
    packet = data["stage2_particle_hlsl_contract"]
    if (packet["status"] != "SELECTED_UE511_PARTICLE_HLSL_JOIN_COMPLETE" or
            packet["source_archive_sha256"] != data["stage2_editor_supplement"]["archive_sha256"] or
            packet["selected_calls_joined"] != 371 or packet["unresolved"] or
            set(packet["signature_groups"]) != set(SCOPED_EQUATIONS)):
        raise ValueError("PARTICLE_STATE_SAVED_HLSL_CLOSURE_CHANGED")
    total = 0
    for signature, group in packet["signature_groups"].items():
        if hashlib.sha256(group["canonical_body_and_helpers"].encode()).hexdigest() != signature:
            raise ValueError("PARTICLE_STATE_SAVED_HLSL_BODY_CHANGED")
        count, versions, choices, modes = HLSL_COUNTS[signature]
        versions = {key.removeprefix(PREFIX): value for key, value in versions.items()}
        if (group["count"] != count or group["version_counts"] != versions or
                group["kill_choice_counts"] != choices or group["mode_counts"] != modes):
            raise ValueError("PARTICLE_STATE_SAVED_HLSL_COUNTS_CHANGED")
        total += group["count"]
    if total != 371:
        raise ValueError("PARTICLE_STATE_SAVED_HLSL_COUNTS_CHANGED")
    return packet


def state_reference(version, age, dt, engine_dt, lifetime, alive=True,
                    kill=True, loop=False, let_die=False, emitter_state=0,
                    system_state=0):
    """Finite host equation fixture, not VM/GPU float32 or scheduler parity."""
    if version not in (CURRENT, OLDER) or not all(math.isfinite(x) for x in
                                                  (age, dt, engine_dt, lifetime)):
        raise ValueError("PARTICLE_STATE_REFERENCE_INPUT_UNSUPPORTED")
    first = age <= engine_dt
    length = max(lifetime, 1e-5)
    updated = age + dt
    if kill:
        keep = ((first and lifetime > 1e-6) or updated < length) if version == CURRENT else updated < length - 1e-4
        new_alive = alive and keep
        normalized = updated / length
        if version == CURRENT:
            normalized = min(1.0, max(0.0, normalized))
    else:
        may_die = let_die and (emitter_state != 0 or system_state != 0)
        if loop and not may_die:
            updated = updated - length * math.trunc(updated / length)
        new_alive = alive and not (may_die and updated > length - 1e-4)
        normalized = updated / length
    return {"age": updated, "normalized_age": normalized,
            "alive": new_alive, "first_frame": first,
            "is_infinitely_lived": not kill,
            "can_die_when_emitter_deactivates": True if kill else let_die}


def build(data, graphs, root):
    sources = verify_sources(root)
    packet = verify_saved_hlsl(data)
    child = data["stage2_active_dependency_worklist"]["items"][SATURATE]["control"]["version_proofs"][VERSION]
    if child["ue_rule"] != "PROVEN":
        raise ValueError("PARTICLE_STATE_SATURATE_CHILD_NOT_PROVEN")
    for item in SPECS:
        map_sha = verify_graph(data, item, graphs[item])
        current = item == CURRENT
        equation = (
            "FirstFrame=(oldAge<=Engine.DeltaTime), published to Output.Module.FirstFrame and Transient.FirstFrame BEFORE branch. L=max(Module.Lifetime,1e-5); A=oldAge+Module.DeltaTime. "
            + ("Kill=true: Alive=oldAlive && ((FirstFrame && rawLifetime>1e-6) || A<L); Age=A; NormalizedAge=SaturateFloat(A/L). " if current else
               "Kill=true: Alive=oldAlive && A<L-1e-4; Age=A; NormalizedAge=A/L (not saturated). ")
            + "Kill=false: inactive=(Emitter.ExecutionState!=Active || System.ExecutionState!=Active); mayDie=LetInfinitelyLivedDieOnDeactivate && inactive; loop=LoopParticlesLifetime && !mayDie; Age=loop?(A-L*trunc(A/L)):A; Alive=oldAlive && !(mayDie && Age>L-1e-4); NormalizedAge=Age/L. Commit branch map after evaluating values; dead Alive never resurrected. Output tags: bIsInfinitelyLived=!Kill; bCanDieWhenEmitterDeactivates=Kill?true:LetInfinitelyLivedDieOnDeactivate (not mayDie).")
        rule = pure_contract(
            "Input parameter map; old Particles.Age/DataInstance.Alive, Module.Lifetime/DeltaTime, Engine.DeltaTime; emitter/system execution states; loop/deactivation bools; static Kill Particles When Lifetime Has Elapsed",
            "Current map overrides fallbacks. PersistentGuid defaults: Alive=true, Age=0, Loop=false, LetDie=false, states=Active. Module.Lifetime fallback links Begin Defaults Particles.Lifetime (its absent fallback0), not unlinked pin literal5; Module.DeltaTime fallback links Begin Defaults Engine.DeltaTime (absent fallback0). Engine.DeltaTime FirstFrame clock is separate from Module.DeltaTime override",
            "Static Kill selects one parameter-map branch; kill=true ignores loop/deactivation inputs. Both branches certified from exact graph, selected CPU/GPU equations joined separately",
            equation, "Age, lifetime and dt in time units; normalizedAge dimensionless, current kill=true only saturates", "Updated parameter map and compiler output tags")
        rule.update(time="One module invocation; no own clock or scheduler. FirstFrame compares incoming age before its increment",
                    state="Read existing Alive/Age; write Alive/Age/NormalizedAge, Output.Module.FirstFrame and Transient.FirstFrame in caller map",
                    side_effects="Parameter-map writes and compiler output tags only; no spawn/event/DI or forced execution-state change",
                    resource_binding="No DI; typed parameter-map receiver, static selector, saved selected HLSL identity and child graph dependencies",
                    backend="ModuloPrecise scalar definition outside GPU conditional; scalar NiagaraAll returns its bool. CPU current SaturateFloat clamp vs GPU saturate child; no numerical bit-parity/runtime claim",
                    pin_map_sha256=map_sha)
        refs = ["UE_EDITOR_GRAPH_SHA256:" + SPECS[item][0], "CURRENT_PIN_MAP_SHA256:" + map_sha]
        refs += [relative + ":sha256=" + sha for relative, sha in sources.values()]
        refs += ["SAVED_PARTICLE_HLSL_SIGNATURE:" + key for key, group in packet["signature_groups"].items()
                 if item.removeprefix(PREFIX) in group["version_counts"]]
        publish_version_proof(data, item, VERSION, rule, refs,
                              ["test_ue_stage2_particle_state_contract.py"], "ue_stage2_particle_state_contract_v1")
    data["stage2_particle_state_contract"] = {
        "status": "UE511_GRAPH_STATE_RULES_AND_MODULO_SCALAR_SOURCE_PROVEN",
        "selected_hlsl_calls": 371,
        "limits": ["Original UE5.0 source behavior not promoted", "Host inputs, scheduler/module ordering outside this invocation, GPU dispatch and VM float32 outcomes require runtime evidence", "Negative age modulo is truncating, not Python positive remainder; nonfinite/backend precision not covered by host fixtures"],
    }
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--ue-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    updated = build(data, load_graphs(data, args.archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, updated)
    print_status(updated)
    print("PARTICLE_STATE_RULE=UE511_BOTH_KILL_BRANCHES_SCALAR_MODULO; RUNTIME_NOT_CLAIMED")


if __name__ == "__main__":
    main()
