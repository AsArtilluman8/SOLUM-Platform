#!/usr/bin/env python3
"""Source contract for UE5.1.1 interpolated spawn and particle update boundaries.

This proves scheduling semantics, not module/material execution or SOLUM parity.
No network, Editor, renderer or production code is involved.
"""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

from ue_stage2_status_ready import derive, publish_version_proof, write_atomic, print_status
from ue_stage2_system_stage_contract import VERSION, COMMIT, ordered, section

USAGES = ("ParticleSpawnScriptInterpolated", "ParticleUpdateScript")
SOURCES = {
    "Source/Niagara/Private/NiagaraEmitterInstance.cpp": "aafd2bd1ca4b20e651b0acf0275ae0c302f9ea935887c32f5ff4e670f34d95f8",
    "Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp": "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da",
    "Shaders/Private/NiagaraEmitterInstanceShader.usf": "b56f11f360d7b61543d4626d0d61db1812ab9b57fe7624e47c624a05e0814968",
}


def verify_source(root):
    texts = {}
    for path, expected in SOURCES.items():
        body = (root / path).read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("PARTICLE_STAGE_SOURCE_HASH_CHANGED:" + path)
        texts[path] = body.decode("utf-8")
    verify_semantics(texts)


def verify_semantics(texts):
    emitter, translator, shader = [texts[path] for path in SOURCES]
    pre = section(emitter, "void FNiagaraEmitterInstance::PreTick()", "bool FNiagaraEmitterInstance::WaitForDebugInfo()")
    ordered(pre, "if (!bOk)", "ResetSimulation();", "ENiagaraExecutionState::Disabled", "if (TickCount == 0)", "SpawnExecContext.PostTick();", "UpdateExecContext.PostTick();", "GPUExecContext->PostTick();")
    tick = section(emitter, "void FNiagaraEmitterInstance::Tick(float DeltaSeconds)", "void FNiagaraEmitterInstance::")
    ordered(tick, "if (OrigNumParticles > 0)", "UpdateExecContext.Execute(OrigNumParticles, UpdateConstantBufferTable);", "auto SpawnParticles =", "SpawnExecContext.Execute(Num, SpawnConstantBufferTable);", "for (const FNiagaraSpawnInfo& Info : SpawnInfos)")
    stages = section(translator, "case ENiagaraScriptUsage::ParticleSpawnScriptInterpolated:", "case ENiagaraScriptUsage::ParticleGPUComputeScript:")
    ordered(stages, "ENiagaraScriptUsage::ParticleUpdateScript", 'PassNamespace = TEXT("MapSpawn")', 'PassNamespace = TEXT("MapUpdate")', "FindEquivalentOutputNode(ENiagaraScriptUsage::ParticleSpawnScript", "bInterpolatePreviousParams = true")
    interp = section(translator, "void FHlslNiagaraTranslator::DefineInterpolatedParametersFunction", "void FHlslNiagaraTranslator::DefineDataSetReadFunction")
    ordered(interp, "InterpSpawn_SpawnTime = ", "InterpSpawn_UpdateTime = Engine_DeltaTime - InterpSpawn_SpawnTime", "SpawnInterp = InterpSpawn_SpawnTime * Engine_InverseDeltaTime", "ShouldInterpolateParameter", " = lerp(", ".Engine.DeltaTime = InterpSpawn_UpdateTime")
    policy = section(translator, "bool FHlslNiagaraTranslator::ShouldInterpolateParameter", "void FHlslNiagaraTranslator::UpdateStaticSwitchConstants")
    ordered(policy, "GetMatrix4Def()", "IsFloatPrimitive()", "IsRapidIterationParameter", "SYS_PARAM_ENGINE_DELTA_TIME", "SYS_PARAM_ENGINE_SYSTEM_RANDOM_SEED", "return true;")
    gpu = section(translator, "// Add Update Logic", "// Store Data")
    ordered(gpu, "if (bRunUpdateLogic)", "else if (bRunSpawnLogic)", "ConditionalInterpolateParameters(Context)", "SimulateMapSpawn(Context)", "TransferAttributes(Context)", "if (bInterpolatedSpawning == true || bAlwaysRunUpdateScript == true)", "if (bRunUpdateLogic || bRunSpawnLogic)")
    ordered(shader, "void SetupExecIndexAndSpawnInfoForGPU()", "GGPUExecIndex = GLinearThreadId - GSpawnStartInstance", "GGPUExecIndex >= EmitterSpawnInfoOffsets[i]", "EmitterSpawnInfoParams[SpawnInfoIndex].x", "GroupSpawnStartIndex", "GGPUExecIndex - GroupSpawnStartIndex")


def compiled_valid(stage):
    c = stage.get("current_compiled_source", {})
    return (c.get("compilable") is True and c.get("source_synchronized") is True
            and c.get("compile_status") == "NCS_UpToDate")


def hlsl_identity(stage, gpu=False):
    name = "LastHlslTranslationGPU" if gpu else "LastHlslTranslation"
    saved = stage.get("current_compiled_source", {}).get("code", {}).get(name, {})
    return re.fullmatch(r"[0-9a-f]{64}", saved.get("sha256", "")) is not None and saved.get("bytes", 0) > 0


GPU_METADATA = '((SimulationStageName="ParticleSpawnUpdate",bWritesParticles=True,GpuDispatchNumThreads=(X=64,Y=1,Z=1)))'
PROGRAM_ARCHIVE_SHA = "dd3b9b08479400787e55873872b0663b4910a8e7e368c2da858b71e130888c4a"


def verify_gpu_stage_shape(metadata, code):
    if metadata != GPU_METADATA:
        raise ValueError("GPU_COMPOSITE_METADATA_CHANGED")
    start = code.find("void SimulateMainComputeCS(")
    if start < 0:
        raise ValueError("GPU_COMPOSITE_WRAPPER_MISSING")
    if re.findall(r"SimulationStageIndex\s*==\s*(\d+)", code[start:]) != ["0"]:
        raise ValueError("GPU_COMPOSITE_STAGE_BRANCH_CHANGED")


def verify_gpu_composites(data, cache):
    manifest = json.loads((cache / "manifest.json").read_text())
    if manifest.get("source_archive_sha256") != PROGRAM_ARCHIVE_SHA:
        raise ValueError("GPU_COMPOSITE_CACHE_AUTHORITY_CHANGED")
    rows = manifest["files"]
    by_system = {r["system_path"]: r for r in rows}
    if len(by_system) != 50 or len(rows) != 50:
        raise ValueError("GPU_COMPOSITE_SYSTEM_SCOPE_CHANGED")
    selected = affected = 0
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        owners = {e["instance"]: e for e in effect["emitters"]
                  if e["enabled"] is True and e["sim_target"] == "GPUComputeSim"}
        composites = [s for s in effect["stages"] if s["usage"] == "ParticleGPUComputeScript"]
        if not owners:
            if composites:
                raise ValueError("GPU_COMPOSITE_OWNER_JOIN_NO_GPU_OWNER")
            continue
        for owner in owners:
            if sum(s["owner"] == owner for s in composites) != 1:
                raise ValueError("GPU_COMPOSITE_OWNER_JOIN_NOT_UNIQUE")
        if len(composites) != len(owners):
            raise ValueError("GPU_COMPOSITE_OWNER_JOIN_EXTRA_STAGE")
        row = by_system[effect["asset_path"]]
        filename = row["file"]
        if Path(filename).name != filename:
            raise ValueError("GPU_COMPOSITE_UNSAFE_CACHE_PATH")
        packed = (cache / filename).read_bytes()
        if hashlib.sha256(packed).hexdigest() != row["gzip_sha256"]:
            raise ValueError("GPU_COMPOSITE_CACHE_HASH_CHANGED")
        raw = gzip.decompress(packed)
        if hashlib.sha256(raw).hexdigest() != row["raw_sha256"]:
            raise ValueError("GPU_COMPOSITE_MEMBER_HASH_CHANGED")
        document = json.loads(raw)
        if document["system_path"] != effect["asset_path"]:
            raise ValueError("GPU_COMPOSITE_SYSTEM_JOIN_CHANGED")
        for stage in composites:
            path = stage["script_key"].split("@", 1)[0]
            if not path.startswith(stage["owner"] + "."):
                raise ValueError("GPU_COMPOSITE_OWNER_JOIN_PATH_CHANGED")
            actual = [s for s in document["after"] if s["path"] == path
                      and s["usage"] == "ParticleGPUComputeScript"
                      and s["version"] == stage["script_key"].split("@", 1)[-1]]
            if len(actual) != 1 or not compiled_valid(stage):
                raise ValueError("GPU_COMPOSITE_COMPILED_OWNER_CHANGED")
            program = actual[0]
            if (program["compilable"] is not True or program["source_synchronized"] is not True
                    or program["compile_status"] != "NCS_UpToDate"):
                raise ValueError("GPU_COMPOSITE_FRESHNESS_CHANGED")
            code = program["vm_fields"].get("LastHlslTranslationGPU", "")
            saved = stage["current_compiled_source"]["code"].get("LastHlslTranslationGPU", {})
            if (hashlib.sha256(code.encode()).hexdigest() != saved.get("sha256")
                    or len(code.encode()) != saved.get("bytes")):
                raise ValueError("GPU_COMPOSITE_HLSL_IDENTITY_CHANGED")
            verify_gpu_stage_shape(program["vm_fields"].get("SimulationStageMetaData"), code)
            selected += 1
        affected += 1
    if (selected, affected) != (61, 17):
        raise ValueError("GPU_COMPOSITE_SELECTED_SCOPE_CHANGED")
    return {"selected_composites": selected, "affected_effects": affected}


def verify_saved_inputs(data):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("PARTICLE_STAGE_SOURCE_COMMIT_CHANGED")
    effects = [e for e in data["effects"] if e["saved_engine"] == VERSION]
    if len(effects) != 28:
        raise ValueError("PARTICLE_STAGE_SAVED_VERSION_SCOPE_CHANGED")
    counts = dict.fromkeys(USAGES, 0)
    for usage in USAGES:
        row = data["stage2_active_dependency_worklist"]["items"]["STAGE_USAGE::" + usage]
        if row["kind"] != "STAGE_USAGE" or VERSION not in row["source_versions"]:
            raise ValueError("PARTICLE_STAGE_WORKLIST_IDENTITY_CHANGED:" + usage)
        linked = set(row["effect_refs"])
        for effect in effects:
            owners = {e["instance"]: e for e in effect["emitters"]}
            for stage in [s for s in effect["stages"] if s["usage"] == usage]:
                emitter = owners.get(stage["owner"])
                if (effect["asset_path"] not in linked or emitter is None or
                        stage["selected_output_status"] != "GRAPH_REACHABLE" or not compiled_valid(stage)):
                    raise ValueError("PARTICLE_STAGE_SELECTED_BINDING_CHANGED:" + usage)
                if usage == USAGES[0] and emitter["simulation_properties"].get("bInterpolatedSpawning") != "True":
                    raise ValueError("PARTICLE_STAGE_INTERPOLATION_FLAG_MISMATCH")
                if emitter["sim_target"] == "CPUSim":
                    if not hlsl_identity(stage):
                        raise ValueError("PARTICLE_STAGE_CPU_COMPILED_IDENTITY_MISSING")
                elif emitter["sim_target"] == "GPUComputeSim":
                    combined = [s for s in effect["stages"] if s["owner"] == stage["owner"] and s["usage"] == "ParticleGPUComputeScript"]
                    if len(combined) != 1 or not compiled_valid(combined[0]) or not hlsl_identity(combined[0], gpu=True):
                        raise ValueError("PARTICLE_STAGE_GPU_COMPOSITE_IDENTITY_MISSING")
                else:
                    raise ValueError("PARTICLE_STAGE_UNKNOWN_SIM_TARGET")
                counts[usage] += 1
    if any(n == 0 for n in counts.values()):
        raise ValueError("PARTICLE_STAGE_EMPTY_SELECTED_SCOPE")
    return counts


def interpolation_times(delta, start, interval, index):
    """Regular finite-time reference; singular IEEE inverses are not clamped."""
    spawn = start + interval * index
    return {"spawn_time": spawn, "update_time": delta - spawn,
            "spawn_interp": spawn / delta}


def apply_ordinary_spawn(data, root, cache):
    """Non-interpolated selected GPU spawn, independently of interpolated rule."""
    verify_source(root)
    verify_gpu_composites(data, cache)
    selected=[]
    for effect in data['effects']:
        if effect['saved_engine']!=VERSION:continue
        owners={e['instance']:e for e in effect['emitters']}
        for stage in effect['stages']:
            if stage['usage']!='ParticleSpawnScript':continue
            emitter=owners[stage['owner']]
            if (stage['selected_output_status']!='GRAPH_REACHABLE' or not compiled_valid(stage) or
                    emitter['sim_target']!='GPUComputeSim' or
                    emitter['simulation_properties'].get('bInterpolatedSpawning')!='False' or
                    emitter['simulation_properties'].get('bGpuAlwaysRunParticleUpdateScript')!='False'):
                raise ValueError('ORDINARY_SPAWN_SELECTED_POLICY_CHANGED')
            combined=[s for s in effect['stages'] if s['owner']==stage['owner'] and s['usage']=='ParticleGPUComputeScript']
            if len(combined)!=1 or not compiled_valid(combined[0]) or not hlsl_identity(combined[0],True):
                raise ValueError('ORDINARY_SPAWN_COMPOSITE_CHANGED')
            selected.append({'effect':effect['asset_path'],'owner':stage['owner'],'source':stage['current_compiled_source']})
    if len(selected)!=1:raise ValueError('ORDINARY_SPAWN_SELECTED_SCOPE_CHANGED')
    r=contract('ParticleSpawnScript')
    r.update(defaults_overrides='Saved exact one GPU owner has bInterpolatedSpawning=False and bGpuAlwaysRunParticleUpdateScript=False; synchronized matching-owner composite is required',
        ordering='GPU current existing indices execute update, newborn indices initialize constants/spawn variables, UniqueID and spawn graph, transfer attributes then write datasets. With BOTH compiled flags false newborns do not execute MapUpdate in the birth dispatch. Dataset storage follows compiler Alive validity and dispatch bounds; no invented partial-time newborn update',
        time='Ordinary spawn does not run interpolated previous/current parameter lerp or the interpolated newborn MapUpdate. Current engine delta and SpawnInfo remain typed inputs to demanded module logic, not replaced by zero',
        resource_binding={'selected':selected,'current_program_archive_sha256':PROGRAM_ARCHIVE_SHA},
        outputs='Source newborn attributes and datasets, plus current existing-particle update output; no interpolated newborn update',
        execution='NOT_TESTED',visual='NOT_TESTED')
    authority=['UE_COMMIT:'+COMMIT]+[p+':sha256='+h for p,h in SOURCES.items()]
    publish_version_proof(data,'STAGE_USAGE::ParticleSpawnScript',VERSION,r,authority,
        ['test_ue_stage2_particle_stage_contract.py:OrdinarySpawnTests'],'ue_stage2_ordinary_gpu_spawn_v1')
    return derive(data)


def contract(usage):
    return {
        "inputs": "Current and previous uniform/owner/emitter params, compiled spawn/update graphs, particle buffers, runtime delta, FNiagaraSpawnInfo IntervalDt/InterpStartDt/SpawnGroup and group-relative ExecIndex",
        "defaults_overrides": "Saved bInterpolatedSpawning=True binds interpolated spawn; CPU VM source identity or same-owner GPU composite HLSL identity is mandatory; shader variables are not arbitrary per-effect defaults",
        "branch": "Completed/InactiveClear emitters do no ordinary simulation; failed PreTick binding resets and disables. Existing CPU particles run Update; new CPU particles run compiled Spawn. GPU combined first stage partitions existing/new indices, spawns new particles and runs Update for existing plus newborn iff interpolated spawning or GPUAlwaysRunUpdateScript",
        "ordering": "CPU runtime updates existing particles before spawn batches; interpolated spawn compiler stages are MapSpawn then MapUpdate with attribute transfer. GPU spawn initializes constants and UniqueID, interpolates params, executes MapSpawn, transfers attrs, then MapUpdate where enabled; existing particles never execute MapSpawn",
        "time": "spawnTime=InterpStartDt+IntervalDt*groupExecIndex; updateTime=EngineDeltaTime-spawnTime; SpawnInterp=spawnTime*EngineInverseDeltaTime. Newborn MapUpdate receives updateTime and its inverse, not whole-frame delta; inverse time has no epsilon clamp here",
        "units": "Delta/start/interval in seconds, particle/group indices and counts integers; position/angle units are separate module contracts",
        "space": "Owner floating parameters may be interpolated previous→current; local/world transforms are separate source dependencies, not overwritten by this scheduler",
        "rng": "Stage scheduler does not supply arbitrary RNG; GPU initializes per-thread noise with index, update-vs-spawn and emitter tick; module RNG remains independent proof",
        "state": "First PreTick primes previous params through PostTick for spawn/update/GPU contexts. CPU dataset Begin/EndSimulate and allocation bounds constrain counts; GPU group index subtracts GroupSpawnStartIndex after locating spawn info",
        "outputs": "Source stage " + usage + " writes final compiled particle attributes/datasets; interpolated spawn includes newborn partial-time update, standalone update uses current existing particle inputs",
        "side_effects": "Particle count may fall during update; allocation limits restrict spawn; context failure disables emitter. This contract does not certify particle death/module side effects or GPU dispatch backend independently",
        "resource_binding": "Saved script owner maps to saved emitter identity; 28 UE5.1.1 effects checked; CPU has synchronized up-to-date HLSL, GPU selected authored spawn/update linked to synchronized same-owner composite HLSL. No UE5.0 promotion",
        "typed_external_inputs": "ShouldInterpolateParameter excludes matrices, nonfloat, rapid-iteration and engine timing/count/spawn/random-seed constants; other eligible float uniforms use lerp(previous,current,SpawnInterp), no quaternion slerp. Runtime previous/current buffers, CPU allocation and GPU dispatch bounds are host inputs",
    }


def apply_contracts(data, root):
    verify_source(root)
    counts = verify_saved_inputs(data)
    authority = ["UE5.1.1:Engine/Plugins/FX/Niagara/" + p + ":sha256=" + h for p, h in SOURCES.items()]
    for usage in USAGES:
        publish_version_proof(data, "STAGE_USAGE::" + usage, VERSION, contract(usage), authority + ["SAVED_EDITOR:selected_stage_compiled_owner_join:count=" + str(counts[usage])], ["ue_stage2_particle_stage_contract.py:source_order,stage_binding,interpolation,negative_controls"], "ue_stage2_particle_stage_contract_v1")
    return derive(data)


def apply_gpu_contract(data, root, cache):
    verify_source(root)
    verify_saved_inputs(data)
    counts = verify_gpu_composites(data, cache)
    translator = (root / list(SOURCES)[1]).read_text()
    base = section(translator, "case ENiagaraScriptUsage::ParticleGPUComputeScript:",
                   "int32 SourceSimStageIndex = 0;")
    ordered(base, "ENiagaraScriptUsage::ParticleUpdateScript", 'PassNamespace = TEXT("MapSpawn")',
            'PassNamespace = TEXT("MapUpdate")', "SimulationStageIndex = 0;",
            "NumIterations = 1;", "bWritesParticles = true;",
            "SimulationStageMetaData.SimulationStageName = UNiagaraSimulationStageBase::ParticleSpawnUpdateName;",
            "SimulationStageMetaData.NumIterations = 1;", "SimulationStageMetaData.bWritesParticles = true;",
            "SimulationStageMetaData.bPartialParticleUpdate = false;",
            "SimulationStageMetaData.GpuDispatchType = ENiagaraGpuDispatchType::OneD;")
    rule = contract("ParticleGPUComputeScript")
    rule.update({
        "defaults_overrides": "Pinned GPU compiler constructs base MapSpawn+MapUpdate, index0, NumIterations1, writesParticles, full rather than partial update, OneD. Actual compiled metadata explicitly reports ParticleSpawnUpdate and 64x1x1 threads. Omitted serialized defaults are established by construction source, not guessed from UE text",
        "resource_binding": "Exact saved UE5.1.1 enabled GPU emitter→unique script path/version→actual synchronized compiled program→actual UTF8 HLSL SHA+bytes. Archive-bound member/gzip hashes checked for61 composites in17 effects; selected generated wrappers have only SimulationStageIndex0, matching actual single-stage metadata. Disabled/authored-but-uncompiled stages are not declared absent",
        "outputs": "Source-selected compiled base particle spawn/update attributes and count/death write branches. This scheduling contract does not certify any individual module/material/resource dependency",
        "side_effects": "Existing/new/out-of-range indices use native compiler partition; spawn transfers attributes to update, newborn update depends on InterpolatedSpawn/GpuAlwaysRunParticleUpdateScript. Backend dispatch invocation/count, buffers/barriers, platform shader execution and visible output are NOT certified",
        "typed_external_inputs": "ReadInstanceCountOffset, RWInstanceCounts, NumSpawnedInstances, emitter tick, previous/current parameters and stage defines supplied by native host. Source scheduler certification is separate from target backend/RHI binding and SOLUM transfer",
    })
    refs = ["UE5.1.1:Engine/Plugins/FX/Niagara/" + p + ":sha256=" + h for p,h in SOURCES.items()]
    refs += ["SAVED_EDITOR:stage2_supplement.tar.gz:sha256=" + PROGRAM_ARCHIVE_SHA,
             "CURRENT_PROGRAM_CACHE:verified_metadata_and_HLSL:61composites:17effects"]
    publish_version_proof(data, "STAGE_USAGE::ParticleGPUComputeScript", VERSION, rule, refs,
                          ["ue_stage2_particle_stage_contract.py:actual_hash,owner,metadata,wrapper,negative_controls"],
                          "ue_stage2_gpu_composite_contract_v1")
    data["stage2_gpu_composite_scheduling_contract_v1"] = dict(
        status="SELECTED_UE511_BASE_STAGE_SOURCE_CERTIFIED", **counts,
        cache_manifest=str(cache / "manifest.json"), archive_sha256=PROGRAM_ARCHIVE_SHA,
        limit="Source/composite scheduling only; backend dispatch, runtime, SOLUM and visual parity NOT_TESTED")
    return derive(data)


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("--requirements", type=Path, required=True)
    p.add_argument("--ue-source-root", type=Path, required=True)
    p.add_argument("--program-cache", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    raw = args.requirements.read_bytes()
    data = (apply_gpu_contract(json.loads(raw), args.ue_source_root, args.program_cache)
            if args.program_cache else apply_contracts(json.loads(raw), args.ue_source_root))
    if args.write:
        write_atomic(args.requirements, raw, data)
    print_status(data)


if __name__ == "__main__":
    main()
