#!/usr/bin/env python3
"""Certify the UE5.1.1 SystemSpawn/SystemUpdate scheduler as one P01 bundle."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
SOURCE = "Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraSystemSimulation.cpp"
SOURCE_SHA256 = "0462e38df817befe3e217ab94025d2ed7d2c98419a6a35ae1ad204176f9c5941"
USAGES = ("SystemSpawnScript", "SystemUpdateScript")


def fetch_source(source_cache=None):
    """Prefer a verified private cache; GitHub is acquisition, not every-run input."""
    if source_cache is not None and source_cache.exists():
        body = source_cache.read_bytes()
        if hashlib.sha256(body).hexdigest() != SOURCE_SHA256:
            raise ValueError("SYSTEM_STAGE_CACHED_SOURCE_HASH_CHANGED:" + str(source_cache))
        return body
    command = ["gh", "api",
               f"repos/EpicGames/UnrealEngine/contents/{SOURCE}?ref={COMMIT}",
               "--jq", ".content"]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        reason = result.stderr.strip().splitlines()[-1:] or ["NO_STDERR"]
        raise ValueError("SYSTEM_STAGE_GH_SOURCE_ACQUISITION_FAILED:exit="
                         + str(result.returncode) + ":" + reason[0][:240])
    try:
        body = base64.b64decode("".join(result.stdout.split()), validate=True)
    except ValueError as error:
        raise ValueError("SYSTEM_STAGE_GH_SOURCE_BASE64_INVALID") from error
    if hashlib.sha256(body).hexdigest() != SOURCE_SHA256:
        raise ValueError("SYSTEM_STAGE_GH_SOURCE_HASH_CHANGED")
    if source_cache is not None:
        source_cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("wb", dir=source_cache.parent,
                                         prefix=".ue-source-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
        os.replace(temporary, source_cache)
    return body


def ordered(text, *needles):
    cursor = 0
    for needle in needles:
        cursor = text.find(needle, cursor)
        if cursor < 0:
            raise ValueError("SYSTEM_STAGE_SOURCE_ORDER_CHANGED:" + needle)
        cursor += len(needle)


def section(text, start, end):
    if start not in text or end not in text.split(start, 1)[1]:
        raise ValueError("SYSTEM_STAGE_SOURCE_SECTION_MISSING:" + start)
    return text.split(start, 1)[1].split(end, 1)[0]


def verify_source(body):
    if hashlib.sha256(body).hexdigest() != SOURCE_SHA256:
        raise ValueError("SYSTEM_STAGE_SOURCE_HASH_CHANGED")
    text = body.decode("utf-8")
    for needle in (
        "static int32 GNiagaraSystemSimulationUpdateOnSpawn = 1;",
        "bCanExecute = System->GetSystemSpawnScript()->GetVMExecutableData().IsValid() && System->GetSystemUpdateScript()->GetVMExecutableData().IsValid();",
        "SpawnExecContext->Init(SpawnScript, ENiagaraSimTarget::CPUSim)",
        "UpdateExecContext->Init(UpdateScript, ENiagaraSimTarget::CPUSim)",
    ):
        if needle not in text:
            raise ValueError("SYSTEM_STAGE_SOURCE_RULE_CHANGED:" + needle)
    tick = section(text, "void FNiagaraSystemSimulation::Tick_Concurrent(",
                   "void FNiagaraSystemSimulation::")
    ordered(tick, "if (bCanExecute && Context.Instances.Num())",
            "PrepareForSystemSimulate(Context);", "if (Context.SpawnNum > 0)",
            "SpawnSystemInstances(Context);", "UpdateSystemInstances(Context);",
            "TransferSystemSimResults(Context);")
    spawn = section(text, "void FNiagaraSystemSimulation::SpawnSystemInstances(",
                    "void FNiagaraSystemSimulation::UpdateSystemInstances(")
    ordered(spawn, "if (SpawnExecContext->Tick(SoloSystemInstance, ENiagaraSimTarget::CPUSim) == false)",
            "SpawnExecContext->BindSystemInstances(Context.Instances);",
            "SpawnExecContext->BindData(0, Context.DataSet, OrigNum, false);",
            "SpawnExecContext->Execute(SpawnNum, SpawnConstantBufferTable);")
    update = section(text, "void FNiagaraSystemSimulation::UpdateSystemInstances(",
                     "void FNiagaraSystemSimulation::")
    ordered(update, "if (NumInstances > 0)",
            "if (UpdateExecContext->Tick(Context.Instances[0], ENiagaraSimTarget::CPUSim) == false)",
            "if (OrigNum > 0)", "UpdateExecContext->Execute(OrigNum, UpdateConstantBufferTable);",
            "if ( (SpawnNum > 0) && GNiagaraSystemSimulationUpdateOnSpawn)",
            "UpdateOnSpawnParameters.EngineDeltaTime = 0.0001f;",
            "UpdateOnSpawnParameters.EngineInvDeltaTime = 10000.0f;",
            "UpdateExecContext->Execute(SpawnNum, UpdateConstantBufferTable);")


def verify_saved_inputs(data):
    worklist = data["stage2_active_dependency_worklist"]["items"]
    affected = [effect for effect in data["effects"] if effect["saved_engine"] == VERSION]
    if len(affected) != 28 or data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("SYSTEM_STAGE_VERSION_OR_SCOPE_CHANGED")
    for usage in USAGES:
        key = "STAGE_USAGE::" + usage
        row = worklist[key]
        if row["kind"] != "STAGE_USAGE" or VERSION not in row["source_versions"]:
            raise ValueError("SYSTEM_STAGE_WORKLIST_IDENTITY_CHANGED:" + usage)
        if not {effect["asset_path"] for effect in affected} <= set(row["effect_refs"]):
            raise ValueError("SYSTEM_STAGE_EFFECT_LINK_CHANGED:" + usage)
        for effect in affected:
            stages = [stage for stage in effect["stages"] if stage["usage"] == usage]
            if len(stages) != 1:
                raise ValueError("SYSTEM_STAGE_SELECTED_COUNT_CHANGED:" + usage)
            compiled = stages[0]["current_compiled_source"]
            hlsl = compiled.get("code", {}).get("LastHlslTranslation", {}).get("sha256", "")
            if (stages[0]["selected_output_status"] != "GRAPH_REACHABLE" or
                    compiled.get("compilable") is not True or
                    compiled.get("compile_status") != "NCS_UpToDate" or
                    compiled.get("source_synchronized") is not True or
                    len(hlsl) != 64):
                raise ValueError("SYSTEM_STAGE_COMPILED_BINDING_CHANGED:" + usage)
    return len(affected)


def contract(usage):
    common = {
        "inputs": "Compiled system VM script; tick context with system instances, SpawnNum, current/destination datasets and global parameter buffers",
        "defaults_overrides": "28 saved UE5.1.1 effects each have one synchronized compilable SystemSpawn and SystemUpdate stage; UpdateOnSpawn CVar defaults to 1 but host may override it",
        "ordering": "Tick_Concurrent prepares simulation, conditionally runs SystemSpawn, then SystemUpdate, then transfers results and batches emitter ticks",
        "time": "Scheduler consumes current system tick delta; UpdateOnSpawn uses EngineDeltaTime=0.0001 and EngineInvDeltaTime=10000, not the ordinary frame delta",
        "units": "Time in seconds; instance and dataset counts are integers",
        "space": "No coordinate transform in this scheduler; owner/world position is supplied through typed global and instance parameters",
        "rng": "No random draw in the scheduler; graph/DI RNG is an independent required contract",
        "state": "System dataset BeginSimulate/EndSimulate around stage; a failing VM context Tick disables affected system instances",
        "side_effects": "Writes system dataset state; VM bind failure changes actual execution state to Disabled",
        "resource_binding": "UE system GetSystemSpawnScript/GetSystemUpdateScript VM executable data must be valid; saved 28/28 selected stages each have synchronized NCS_UpToDate compiled HLSL identity",
        "typed_external_inputs": "Runtime SpawnNum, instance list, global/instance parameter buffers, optional fixed tick/delta cap and fx.Niagara.SystemSimulation.UpdateOnSpawn CVar",
    }
    if usage == "SystemSpawnScript":
        common["branch"] = "Only when bCanExecute, instance count>0 and SpawnNum>0; failed SpawnExecContext Tick disables systems and skips its Execute"
        common["outputs"] = "Executes SystemSpawn VM for SpawnNum new instances at dataset offset OrigNum and writes spawn instance parameters"
    else:
        common["branch"] = "When bCanExecute and NumInstances>0: update OrigNum existing systems if nonzero; also update SpawnNum new systems iff runtime UpdateOnSpawn CVar is enabled"
        common["outputs"] = "Executes SystemUpdate VM for existing instances; optional second invocation for newly spawned instances uses 0.0001-second delta"
    return common


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--source-cache", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    verify_source(fetch_source(args.source_cache))
    count = verify_saved_inputs(data)
    for usage in USAGES:
        publish_version_proof(
            data, "STAGE_USAGE::" + usage, VERSION, contract(usage),
            ["UE5.1.1:" + SOURCE + ":67-71,655-697,1717-1745,1855-2000:sha256=" + SOURCE_SHA256,
             "UE_EDITOR_SAVED:effects[].stages[].current_compiled_source:usage=" + usage + ":effects=" + str(count)],
            ["ue_stage2_system_stage_contract.py:source_hash,stage_order,selected_compiled_binding,negative_cases"],
            "ue_stage2_system_stage_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print("SYSTEM_STAGE_AFFECTED_EFFECTS=" + str(count))
    print_status(data)


if __name__ == "__main__":
    main()
