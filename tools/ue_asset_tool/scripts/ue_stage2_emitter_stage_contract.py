#!/usr/bin/env python3
"""Emitter source calls inside system VM; not standalone emitter shader parity."""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_system_stage_contract as system
import ue_stage2_particle_stage_contract as particle
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

VERSION = system.VERSION
COMMIT = system.COMMIT
USAGES = ("EmitterSpawnScript", "EmitterUpdateScript")
SOURCES = {
    "Source/Niagara/Private/NiagaraSystemSimulation.cpp": system.SOURCE_SHA256,
    "Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp": particle.SOURCES["Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp"],
    "Source/Niagara/Private/NiagaraEmitterInstance.cpp": particle.SOURCES["Source/Niagara/Private/NiagaraEmitterInstance.cpp"],
}
TARGETS = ("CPUSim", "GPUComputeSim")


def verify_semantics(texts):
    translator = texts[list(SOURCES)[1]]
    call = system.section(translator, "void FHlslNiagaraTranslator::Emitter(",
                          "void FHlslNiagaraTranslator::ParameterMapGet(")
    system.ordered(call, "if (!EmitterNode->IsNodeEnabled())", "Outputs[0] = Inputs[0];",
        "UNiagaraScriptSource* Source = EmitterNode->GetScriptSource();", "if (Source == nullptr)",
        "ENiagaraScriptUsage ScriptUsage = EmitterNode->GetUsage();", "EmitterMissingParamMap",
        "EmitterMissingParamMapIndex", "ActiveHistoryForFunctionCalls.EnterEmitter(",
        "FNiagaraParameterMapHistory::IsAliasedModuleParameter(Var)",
        "ParamMapSetVariablesToChunks[ParamMapHistoryIdx][i] = INDEX_NONE;",
        "RegisterFunctionCall(ScriptUsage,", "GenerateFunctionCall(ScriptUsage, Signature, Inputs, Outputs);",
        "ActiveHistoryForFunctionCalls.IsInEncounteredFunctionNamespace(Var)",
        "PARAM_MAP_TRANSIENT_STR", "ActiveHistoryForFunctionCalls.ExitEmitter(")
    simulation = texts[list(SOURCES)[0]]
    transfer = system.section(simulation, "void FNiagaraSystemSimulation::TransferSystemSimResults(",
                              "void FNiagaraSystemSimulation::")
    system.ordered(transfer, "SystemInst->SetActualExecutionState(ExecutionState);",
        "if (!SystemInst->IsDisabled())", "if (EmitterInst.IsComplete())", "continue;",
        "EmitterInst.SetExecutionState(State);", "EmitterInstSpawnInfos[SpawnInfoIdx] =",
        "DataSetToEmitterSpawnParameters[EmitterIdx].DataSetToParameterStore(",
        "DataSetToEmitterUpdateParameters[EmitterIdx].DataSetToParameterStore(",
        "if (GPUContext)", "DataSetToEmitterGPUParameters[EmitterIdx].DataSetToParameterStore(")
    if transfer.count("GetSafe(SystemIndex, ENiagaraExecutionState::Disabled)") != 2:
        raise ValueError("EMITTER_STAGE_STATE_READER_FALLBACK_CHANGED")
    if "if (SpawnInfoIdx < EmitterInstSpawnInfos.Num())" not in transfer:
        raise ValueError("EMITTER_STAGE_SPAWN_INFO_BOUNDS_CHANGED")
    emitter = texts[list(SOURCES)[2]]
    init = system.section(emitter, "void FNiagaraEmitterInstance::Init(", "void FNiagaraEmitterInstance::")
    system.ordered(init, "SpawnExecContext.Init(", "UpdateExecContext.Init(",
        "if (EmitterData->SimTarget == ENiagaraSimTarget::GPUComputeSim)",
        "GPUExecContext = new FNiagaraComputeExecutionContext();", "GPUExecContext->InitParams(")
    errors = system.section(emitter, "void FNiagaraEmitterInstance::CheckForErrors()", "void FNiagaraEmitterInstance::DirtyDataInterfaces()")
    system.ordered(errors, "IsReadyToRun(ENiagaraSimTarget::CPUSim)", "DataUsage.bReadsAttributeData",
        "Attributes.Num() == 0", "if (EmitterData->SimTarget == ENiagaraSimTarget::CPUSim)",
        "DidScriptCompilationSucceed(false)", "if (EmitterData->SimTarget == ENiagaraSimTarget::GPUComputeSim)",
        "IsScriptCompilationPending(true)", "DidScriptCompilationSucceed(true)")
    tick = system.section(emitter, "void FNiagaraEmitterInstance::Tick(float DeltaSeconds)", "void FNiagaraEmitterInstance::")
    system.ordered(tick, "if (HandleCompletion())", "EmitterAge += DeltaSeconds;",
        "ExecutionState == ENiagaraExecutionState::InactiveClear", "Data.ResetBuffers();",
        "ExecutionState = ENiagaraExecutionState::Inactive;",
        "EmitterData->SimTarget == ENiagaraSimTarget::CPUSim && Data.GetCurrentDataChecked().GetNumInstances() == 0",
        "if (EmitterData->SimTarget == ENiagaraSimTarget::GPUComputeSim && GPUExecContext != nullptr)",
        "GpuSpawnInfo.SpawnRateInstances = 0;", "if (ExecutionState == ENiagaraExecutionState::Active)",
        "if (Info.Count > 0 && (NumSpawnInfos < NIAGARA_MAX_GPU_SPAWN_INFOS))",
        "if (NumSpawnedOnGPUThisFrame > MaxParticlesSpawnedPerFrame)", "break;",
        "GpuSpawnInfo.SpawnRateInstances += Info.Count;", "GpuSpawnInfo.SpawnInfoStartOffsets[NumSpawnInfos] = INT32_MAX;",
        "SpawnExecContext.PostTick();", "UpdateExecContext.PostTick();", "return;",
        "AllocationSize > GMaxNiagaraCPUParticlesPerEmitter", "SpawnTotal = 0;",
        "UpdateExecContext.Execute(OrigNumParticles, UpdateConstantBufferTable);",
        "SpawnExecContext.Execute(Num, SpawnConstantBufferTable);")


def verify_source(root):
    texts = {}
    for name, expected in SOURCES.items():
        body = (root / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("EMITTER_STAGE_SOURCE_HASH_CHANGED:" + name)
        texts[name] = body.decode()
    system.verify_source(texts[list(SOURCES)[0]].encode())
    verify_semantics(texts)


def consumers(data):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("EMITTER_STAGE_COMMIT_CHANGED")
    effects = [e for e in data["effects"] if e["saved_engine"] == VERSION]
    if len(effects) != 28:
        raise ValueError("EMITTER_STAGE_VERSION_SCOPE_CHANGED")
    selected = {usage: [] for usage in USAGES}
    items = data["stage2_active_dependency_worklist"]["items"]
    for effect in effects:
        enabled = [m for m in effect["emitters"] if m["enabled"]]
        for usage, system_usage in zip(USAGES, system.USAGES):
            parent = items["STAGE_USAGE::"+system_usage]["control"]["version_proofs"].get(VERSION)
            if not parent or not version_rule_proven(parent):
                raise ValueError("EMITTER_STAGE_SYSTEM_SCHEDULER_NOT_PROVEN")
            parent_stages = [s for s in effect["stages"] if s["usage"] == system_usage]
            if len(parent_stages) != 1 or not particle.compiled_valid(parent_stages[0]) or not particle.hlsl_identity(parent_stages[0]):
                raise ValueError("EMITTER_STAGE_SYSTEM_COMPILED_IDENTITY_MISSING")
            stages = [s for s in effect["stages"] if s["usage"] == usage]
            owners = [s["owner"] for s in stages]
            if sorted(owners) != sorted(m["instance"] for m in enabled) or len(owners) != len(set(owners)):
                raise ValueError("EMITTER_STAGE_OWNER_JOIN_CHANGED")
            row = items["STAGE_USAGE::"+usage]
            if row["kind"] != "STAGE_USAGE" or effect["asset_path"] not in row["effect_refs"]:
                raise ValueError("EMITTER_STAGE_WORKLIST_SCOPE_CHANGED")
            for stage in stages:
                if stage["selected_output_status"] != "GRAPH_REACHABLE" or usage not in stage["source_graph_outputs"]:
                    raise ValueError("EMITTER_STAGE_OUTPUT_SELECTION_CHANGED")
                # Emitter scripts are function-call source, not separate VM executables.
                # Do not treat their NCS_Unknown/code={} as a failed particle shader.
                selected[usage].append({"effect": effect["asset_path"], "owner": stage["owner"],
                    "script_key": stage["script_key"], "graph_file": stage["graph_file"],
                    "system_script": parent_stages[0]["script_key"],
                    "system_hlsl_sha256": parent_stages[0]["current_compiled_source"]["code"]["LastHlslTranslation"]["sha256"]})
    if any(not rows for rows in selected.values()):
        raise ValueError("EMITTER_STAGE_EMPTY_SCOPE")
    return selected


def contract(usage, selected):
    return {
        "inputs": "Selected emitter source graph, typed ParameterMap input, emitter handle/unique alias; enclosing system VM dataset and current system tick inputs",
        "defaults_overrides": "Enabled node source call; disabled node passes input map through and initializes other outputs INDEX_NONE. Missing source/ParameterMap/index is compiler error, not SOURCE default",
        "branch": "EmitterNode GetUsage drives RegisterFunctionCall and GenerateFunctionCall in enclosing system program. EmitterSpawn and EmitterUpdate are source-call stages, NOT standalone particle VM/shaders",
        "ordering": "EnterEmitter namespace; invalidate aliased module chunks BEFORE call; register/generate source function; invalidate encountered function namespace/module/transient chunks AFTER; ExitEmitter. Runtime executes SystemSpawn then SystemUpdate then TransferSystemSimResults under separately proven system scheduler",
        "time": "Uses enclosing system invocation clock, including optional SystemUpdateOnSpawn special delta. No additional emitter scheduler tick or per-particle DeltaTime invented here",
        "units": "System instance and spawn-info indices integers; typed graph data retains declared units",
        "space": "Per-emitter alias namespace isolated; coordinate transforms remain graph/owner contracts",
        "rng": "No RNG in this source-call/transfer wrapper; graph functions/native DIs have separate contracts",
        "state": "Transfer reads SystemExecutionState with missing-reader Disabled fallback, writes actual state; disabled system skips emitters. Already complete emitter skipped before SetExecutionState, cannot self-reactivate. Emitter state reader also defaults Disabled",
        "outputs": usage+" contributes source parameter-map outputs to system program; ordered runtime transfer writes state, existing spawn-info slots, particle Spawn/Update parameter stores, optional GPU CombinedParamStore and event stores",
        "side_effects": "SpawnInfo write is bounded by current destination array, mismatch ensure rather than resize. No direct particle birth/render/host-component activation certified by this wrapper",
        "resource_binding": "Saved enabled emitter identity→one source stage per usage→same effect up-to-date compiled System stage; exact graph-to-generated alias/function mapping remains independent obligation, not certified by matching names",
        "typed_external_inputs": "Actual compiled alias/codegen selection, module/DIs, runtime datasets/readers, system tick instance ordering and GPU/event parameter stores. Standalone emitter code={} does NOT replace those proofs",
        "saved_consumers": selected,
    }


def build_proof(data, root):
    verify_source(root)
    selected = consumers(data)
    refs = ["UE5.1.1:Engine/Plugins/FX/Niagara/"+p+":sha256="+h for p,h in SOURCES.items()]
    for usage in USAGES:
        publish_version_proof(data, "STAGE_USAGE::"+usage, VERSION, contract(usage, selected[usage]),
            refs, ["tools/ue_asset_tool/tests/test_ue_stage2_emitter_stage_contract.py"], "ue_stage2_emitter_stage_contract_v1")
    # Same pinned scheduler bundle, independent from shader/math implementation.
    # Reuse the previously accepted CPU/GPU stage-owner identity checker.
    particle.verify_saved_inputs(data)
    for target in TARGETS:
        key = "SIM_TARGET::"+target
        row = data["stage2_active_dependency_worklist"]["items"][key]
        selected_targets = [{"effect":e["asset_path"],"owner":m["instance"],"target":m["sim_target"]}
            for e in data["effects"] if e["saved_engine"]==VERSION
            for m in e["emitters"] if m["enabled"] and m["sim_target"]==target]
        expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"]==VERSION and e["asset_path"] in row["effect_refs"]}
        if row["kind"] != "SIM_TARGET" or not selected_targets or {c["effect"] for c in selected_targets} != expected:
            raise ValueError("EMITTER_SIM_TARGET_CONSUMER_JOIN_CHANGED")
        rule = contract(target, selected_targets)
        rule.update(
            inputs="Saved versioned emitter SimTarget, current execution state/dataset, compiled spawn/update or combined GPU script and runtime spawn requests",
            defaults_overrides="Exact selected CPUSim/GPUComputeSim enum; no unknown target mapped to CPU. Same-owner compiled stage identities validated; per-device RHI/DI execution not implied",
            branch="CheckForErrors requires both particle spawn/update CPU-ready representations, spawn cannot read attribute data, both have attributes. CPU requires successful CPU compile/event scripts; GPU requires not-pending and successful GPU compile. Init always initializes spawn/update parameter contexts; GPU additionally allocates combined compute context",
            ordering="HandleCompletion before native age advance; InactiveClear resets GPU context/buffers, changes stateInactive, returns. CPU empty+nonActive clears/returns. GPU branch prepares request/parameter context then PostTick spawn/update/event contexts and RETURNS before CPU VM Execute. CPU updates existing particles before spawn batches",
            time="Native EmitterAge advances by supplied DeltaSeconds after completion gate; emitter graph age is a separate system-map clock. Previous spawn/update params copied by PostTick; interpolated newborn partial-time rules already separately proven",
            state="GPU request is NOT immediate GPU execution. Active state gates GPU spawn-info emission; existing particle update/DI dispatch remains backend-owned. CPU particle budget overflow clears allocation estimate and cancels NEW spawn, not existing updates",
            outputs="Selected CPU execution route or GPU context preparation. GPU request fields IntervalDt/InterpStartDt/SpawnGroup/group-relative indices transferred; pending empty slots use INT32_MAX offsets. Actual GPU resource upload/dispatch/DI values remain separate requirements",
            side_effects="GPU per-frame overflow rejects current request group by break BEFORE commit, not trim-to-fit; too many spawn infos also break. Total capacity clamping deferred to render thread because game-thread count lags. CPU over-budget SpawnTotal=0. No unconditional birth count or accepted GPU request equals visible particles",
            resource_binding="Exact enabled emitter SimTarget and source-version joined to CPU synchronized HLSL or same-owner synchronized LastHlslTranslationGPU composite. Native dispatch/RHI and actual receiver bindings remain uncertified",
            typed_external_inputs="Platform compute support, current script compile status, runtime allocation and global/emitter particle caps, GPU context/dispatch, per-owner bound DI and current buffers. No CPU/GPU numerical equivalence claim")
        publish_version_proof(data,key,VERSION,rule,refs,
            ["tools/ue_asset_tool/tests/test_ue_stage2_emitter_stage_contract.py"],"ue_stage2_emitter_stage_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--ue-source-root", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.requirements.read_bytes()
    data = json.loads(raw)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, args.ue_source_root)
    if args.write:
        write_atomic(args.requirements, raw, updated)
    print(json.dumps({"written":args.write,"before":before,
        "after":updated["stage2_status_ready_v1"]["proven_effect_links"],"runtime":"NOT_TESTED"}))


if __name__ == "__main__":
    main()
