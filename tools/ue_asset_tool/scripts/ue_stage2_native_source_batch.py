#!/usr/bin/env python3
"""Attach scoped, version-pinned UE Niagara native rules to the all-50 worklist.

This verifies exact cached source text at one commit. It closes only native
scheduler rules; graph module bodies, host values, material shaders and UE5.0
behavior are deliberately left open.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile


UE_COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
NIAGARA_PRIVATE = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/"
SYSTEM = NIAGARA_PRIVATE + "NiagaraSystemInstance.cpp"
EMITTER = NIAGARA_PRIVATE + "NiagaraEmitterInstance.cpp"

RULES = {
    "SYSTEM_PARAMETER_AND_DI_BEFORE_EMITTER": (
        (SYSTEM, "TickInstanceParameters_GameThread(DeltaSeconds);"),
        (SYSTEM, "TickDataInterfaces(DeltaSeconds, false);"),
        (SYSTEM, "Age += DeltaSeconds;")),
    "ORDERED_PRETICK_THEN_TICK": (
        (SYSTEM, "GetEmitterExecutionOrder();"),
        (SYSTEM, "Inst.PreTick();"),
        (SYSTEM, "Inst.Tick(CachedDeltaSeconds);")),
    "FIRST_FRAME_PREV_PARAMETERS_PRIMED": (
        (EMITTER, "if (TickCount == 0)"),
        (EMITTER, "SpawnExecContext.PostTick();"),
        (EMITTER, "UpdateExecContext.PostTick();")),
    "EMITTER_AGE_AND_EXECUTION_STATE_GATE": (
        (EMITTER, "EmitterAge += DeltaSeconds;"),
        (EMITTER, "if (ExecutionState == ENiagaraExecutionState::InactiveClear)"),
        (EMITTER, "if (ExecutionState == ENiagaraExecutionState::Active)")),
    "CPU_EXISTING_UPDATE_BEFORE_REGULAR_AND_EVENT_SPAWN": (
        (EMITTER, "UpdateExecContext.Execute(OrigNumParticles, UpdateConstantBufferTable);"),
        (EMITTER, "for (const FNiagaraSpawnInfo& Info : SpawnInfos)"),
        (EMITTER, "if (EventInstanceData.IsValid())")),
    "CPU_TOTAL_SPAWNED_PRE_INCREMENT_VISIBLE_TO_SPAWN": (
        (EMITTER, "EmitterTotalSpawnedParticles = TotalSpawnedParticles;"),
        (EMITTER, "TotalSpawnedParticles += Num;"),
        (EMITTER, "SpawnExecContext.Execute(Num, SpawnConstantBufferTable);")),
    "EVENT_DATA_CURRENT_AND_HANDLERS_AFTER_SPAWN": (
        (EMITTER, "GetEventDataSet(Info.SourceEmitterName, EventHandlerProps.SourceEventName)"),
        (EMITTER, "Info.SetEventData(&EventSet->GetCurrentDataChecked());"),
        (EMITTER, "EventExecContexts[EventScriptIdx].Execute(EventNumToSpawn, EventConstantBufferTable);")),
    "GPU_COMPUTE_SEPARATE_DISPATCH": (
        (EMITTER, "if (EmitterData->SimTarget == ENiagaraSimTarget::GPUComputeSim && GPUExecContext != nullptr)"),
        (EMITTER, "GpuSpawnInfo.SpawnInfoParams[NumSpawnInfos].IntervalDt = Info.IntervalDt;"),
        (SYSTEM, "GenerateAndSubmitGPUTick();")),
}


def verify_cached_source(source_root: Path):
    if source_root.name != UE_COMMIT:
        raise ValueError("STAGE2_UE_SOURCE_COMMIT_PATH_MISMATCH")
    files = {}
    for relative in (SYSTEM, EMITTER):
        path = source_root / relative
        body = path.read_bytes()
        files[relative] = {"text": body.decode("utf-8"),
                           "sha256": hashlib.sha256(body).hexdigest()}
    verified = {}
    for rule, anchors in RULES.items():
        refs = []
        next_offset = {}
        for relative, needle in anchors:
            text = files[relative]["text"]
            offset = text.find(needle, next_offset.get(relative, 0))
            if offset < 0:
                raise ValueError("STAGE2_NATIVE_SOURCE_ANCHOR_MISSING:" + rule + ":" + needle)
            next_offset[relative] = offset + len(needle)
            refs.append({"file": relative, "line": text.count("\n", 0, offset) + 1,
                         "anchor": needle, "file_sha256": files[relative]["sha256"]})
        verified[rule] = refs
    return verified


def enrich(data, verified):
    worklist = data["stage2_active_dependency_worklist"]
    roots = set(worklist["effect_roots"])
    if len(roots) != 50 or worklist["status"] != "ACTIVE_DEPENDENCY_WORKLIST_NOT_SEMANTIC_PARITY":
        raise ValueError("STAGE2_WORKLIST_SCOPE_CHANGED")
    effects = {effect["asset_path"]: effect for effect in data["effects"]}
    if set(effects) != roots:
        raise ValueError("STAGE2_EFFECT_SCOPE_CHANGED")
    rule_effects = {}
    rule_worklist_items = {}
    for rule in RULES:
        if rule == "EVENT_DATA_CURRENT_AND_HANDLERS_AFTER_SPAWN":
            selected = {root for root in roots if effects[root]["event_source_requirements"]}
        elif rule == "GPU_COMPUTE_SEPARATE_DISPATCH":
            selected = {root for root in roots if any(emitter["enabled"] and
                        emitter["sim_target"] == "GPUComputeSim"
                        for emitter in effects[root]["emitters"])}
        elif rule.startswith("CPU_"):
            selected = {root for root in roots if any(emitter["enabled"] and
                        emitter["sim_target"] == "CPUSim"
                        for emitter in effects[root]["emitters"])}
        else:
            selected = roots
        rule_effects[rule] = sorted(selected)
        if rule == "GPU_COMPUTE_SEPARATE_DISPATCH":
            linked = ["SIM_TARGET::GPUComputeSim"]
        elif rule.startswith("CPU_"):
            linked = ["SIM_TARGET::CPUSim"]
        elif rule == "EVENT_DATA_CURRENT_AND_HANDLERS_AFTER_SPAWN":
            linked = [key for key, item in worklist["items"].items()
                      if item["kind"].startswith("EVENT_DATASET_")]
        else:
            linked = [key for key, item in worklist["items"].items()
                      if item["kind"] == "STAGE_USAGE"]
        if not linked or any(key not in worklist["items"] for key in linked):
            raise ValueError("STAGE2_NATIVE_RULE_WORKLIST_JOIN_MISSING:" + rule)
        rule_worklist_items[rule] = sorted(linked)
    result = {
        "status": "SCOPED_UE51_NATIVE_SCHEDULER_RULES_VERIFIED_NOT_FULL_EFFECT_PARITY",
        "ue_commit": UE_COMMIT, "effects_total": 50,
        "rules": {rule: {"effect_refs": rule_effects[rule],
                         "worklist_item_refs": rule_worklist_items[rule],
                         "source_refs": verified[rule],
                         "proof_scope": "NATIVE_SOURCE_ORDER_OR_GATE_ONLY"}
                  for rule in RULES},
        "limits": ["Cached UE5.1.1 source rules do not certify original UE5.0 saved-asset behavior",
                   "Rules do not prove selected graph module formulas or nested generated HLSL calls",
                   "Rules do not prove final host User bindings, GPU dispatch results, event rows, or renderer/material output"]}
    data["stage2_native_source_batch"] = result
    return result


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--source-root", required=True, type=Path)
    args = parser.parse_args()
    verified = verify_cached_source(args.source_root)
    data = json.loads(args.requirements.read_text())
    result = enrich(data, verified)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.requirements.parent,
                                     prefix=".stage2_native_", suffix=".json", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, args.requirements)
    print(json.dumps({"status": result["status"], "rules": len(result["rules"]),
                      "effect_counts": {key: len(row["effect_refs"])
                                        for key, row in result["rules"].items()}},
                     sort_keys=True))


if __name__ == "__main__":
    main()
