#!/usr/bin/env python3
"""Certify shared UE5.1.1 emitter property/compile identity, not particle parity."""

import argparse
import hashlib
import json
from pathlib import Path

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
ROOT = Path("Engine/Plugins/FX/Niagara/Source")
SOURCES = {
    "Niagara/Private/NiagaraEmitterInstance.cpp": (
        "aafd2bd1ca4b20e651b0acf0275ae0c302f9ea935887c32f5ff4e670f34d95f8",
        ("RandomSeed = EmitterData->RandomSeed + ParentSystemInstance->GetRandomSeedOffset();",
         "EmitterParameters.EmitterRandomSeed = RandomSeed;",
         "static int32 GbNiagaraAllowEventSpawnCombine = 1;",
         "bCombineEventSpawn = GbNiagaraAllowEventSpawnCombine && (EmitterData->bCombineEventSpawn || (GbNiagaraAllowEventSpawnCombine == 2));",
         "if (bCombineEventSpawn)",
         'SpawnParticles(EventParticlesToSpawn, TEXT("Event Spawn"));',
         'SpawnParticles(EventNumToSpawn, TEXT("Event Spawn"));')),
    "Niagara/Private/NiagaraSystemInstance.cpp": (
        "0506140ed78a83fcf9371925d207d67e7811dbc687bc199257c15993e242547f",
        ("RandomSeed = GetSystem()->NeedsDeterminism() ? GetSystem()->GetRandomSeed() : FMath::Rand();",)),
    "Niagara/Private/NiagaraScript.cpp": (
        "18e9753076104ac818bec8ec87a5188863109ffd7a391fcba9c0bbc1b1fbd9dd",
        ("if (EmitterData->bDeterminism)",
         'Id.AdditionalDefines.Add(TEXT("Emitter.Determinism"));',
         "if (HandleData->bDeterminism)",
         "if (EmitterData->bInterpolatedSpawning == false && EmitterData->bGpuAlwaysRunParticleUpdateScript == true)",
         'Id.AdditionalDefines.Add(TEXT("GpuAlwaysRunParticleUpdateScript"));',
         "if (EmitterData->RequiresPersistentIDs())",
         'Id.AdditionalDefines.Add(TEXT("RequiresPersistentIDs"));')),
    "Niagara/Private/NiagaraCommon.cpp": (
        "b6a5fd51647cb5a90435c2904664c446edfd72a0aef57dd26802e5b7a470b56b",
        ('FNiagaraCompileOptions::CpuScriptDefine = TEXT("CPUSim");',
         'FNiagaraCompileOptions::GpuScriptDefine = TEXT("GPUComputeSim");')),
    "Niagara/Private/NiagaraEmitter.cpp": (
        "85ce9b755a550cc0f769672d10ddd73e49c82b8a4120030a531e4464648bbc21",
        ("bool FVersionedNiagaraEmitterData::RequiresPersistentIDs() const",
         "return bRequiresPersistentIDs;")),
    "Niagara/Private/NiagaraSystem.cpp": (
        "7c6ff80fd4cadc955416f481a0982f08d8eeeab95f70f7ef5709f17bd39ea88f",
        ("DataSetToInit.bRequiresPersistentIDs = AssociatedEmitterData->RequiresPersistentIDs() || DataSetToInit.Variables.Contains(SYS_PARAM_PARTICLES_ID);",)),
    "NiagaraEditor/Private/NiagaraHlslTranslator.cpp": (
        "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da",
        ('TEXT("Emitter.Determinism")',
         "CompileOptions.AdditionalDefines.Contains(ResolvedVar.GetName().ToString())",
         "OutVar.SetValue(bEmitterDeterminism ? FNiagaraBool(true) : FNiagaraBool(false));",
         'CompileOptions.AdditionalDefines.Contains(TEXT("GpuAlwaysRunParticleUpdateScript"))',
         'CompileOptions.AdditionalDefines.Contains(TEXT("RequiresPersistentIDs"))')),
}
ITEMS = ("EMITTER_SIM_PROPERTY::RandomSeed=0",
         "EMITTER_SIM_PROPERTY::bDeterminism=False",
         "EMITTER_SIM_PROPERTY::bGpuAlwaysRunParticleUpdateScript=False",
         "EMITTER_SIM_PROPERTY::bRequiresPersistentIDs=False")
PROPERTY_GROUPS = {
    "bLocalSpace": {"True": (72, 27), "False": (100, 18)},
    "bInterpolatedSpawning": {"True": (171, 28), "False": (1, 1)},
    "bCombineEventSpawn": {"False": (172, 28)},
    "SimTarget": {"CPUSim": (111, 27), "GPUComputeSim": (61, 17)},
}


def verify_property_source(cache_root):
    script = (cache_root / ROOT / "Niagara/Private/NiagaraScript.cpp").read_text()
    translator = (cache_root / ROOT / "NiagaraEditor/Private/NiagaraHlslTranslator.cpp").read_text()
    for needle in (
            'Id.AdditionalDefines.Add(TEXT("Emitter.Localspace"));',
            'EmitterHandle.GetUniqueInstanceName() + TEXT(".Localspace")',
            'Id.AdditionalDefines.Add(TEXT("InterpolatedSpawn"));',
            'Id.AdditionalDefines.Add(TEXT("Emitter.InterpolatedSpawn"));',
            'EmitterHandle.GetUniqueInstanceName() + TEXT(".InterpolatedSpawn")',
            "SimTargetToBuild = ENiagaraSimTarget::CPUSim;",
            "if (IsParticleScript(Usage) || IsParticleStageScript(Usage))",
            "SimTargetToBuild = EmitterData->SimTarget;",
            "Id.AdditionalDefines.AddUnique(FNiagaraCompileOptions::GpuScriptDefine);",
            "Usage == ENiagaraScriptUsage::ParticleSpawnScriptInterpolated"):
        if needle not in script:
            raise ValueError("EMITTER_PROPERTY_COMPILE_RULE_CHANGED:" + needle)
    for needle in (
            "OutVar.SetValue(bEmitterLocalSpace ? FNiagaraBool(true) : FNiagaraBool(false));",
            "OutVar.SetValue(bEmitterInterpolatedSpawn ? FNiagaraBool(true) : FNiagaraBool(false));",
            'EnumValue.Value = CompilationTarget == ENiagaraSimTarget::GPUComputeSim || CompileOptions.AdditionalDefines.Contains(TEXT("GPUComputeSim")) ? 1 : 0;'):
        if needle not in translator:
            raise ValueError("EMITTER_PROPERTY_TRANSLATOR_RULE_CHANGED:" + needle)


def verify_property_groups(data):
    affected = [e for e in data["effects"] if e["saved_engine"] == VERSION]
    effect_paths = {e["asset_path"] for e in affected}
    results = {}
    for prop, values in PROPERTY_GROUPS.items():
        for value, (expected_count, expected_effects) in values.items():
            owners = [(e["asset_path"], m) for e in affected for m in e["emitters"]
                      if m["enabled"] and m["simulation_properties"].get(prop) == value]
            refs = {e for e, _ in owners}
            item = "EMITTER_SIM_PROPERTY::" + prop + "=" + value
            row = data["stage2_active_dependency_worklist"]["items"][item]
            if (len(owners) != expected_count or len(refs) != expected_effects or
                    set(row["effect_refs"]) & effect_paths != refs or
                    VERSION not in row["source_versions"]):
                raise ValueError("EMITTER_PROPERTY_SAVED_BINDING_CHANGED:" + item)
            results[item] = len(owners)
    return results


def property_contract(item):
    prop, value = item.split("::", 1)[1].split("=", 1)
    common = {
        "inputs": "Saved versioned emitter " + prop + "=" + value,
        "defaults_overrides": "Exact enabled-emitter saved property; compiled usage/aliases and global console policy are independent inputs",
        "time": "Compilation for script defines; event-combine runtime flag captured during emitter initialization",
        "units": "Typed boolean or ENiagaraSimTarget enum",
        "space": "Flag propagation only; downstream coordinate conversions remain separate source contracts",
        "rng": "NOT_APPLICABLE: flag producer does not draw RNG",
        "state": "Compile identity/static parameter or cached event-combine flag",
        "side_effects": "Property propagation and selected scheduling policy; not full simulation/event/renderer parity",
        "resource_binding": "Saved versioned emitter→compile context or initialized emitter instance",
        "typed_external_inputs": "Script usage, emitter alias, CompilationTarget and fx.Niagara.AllowEventSpawnCombine console value; downstream particle/owner/event state is not invented",
    }
    if prop == "bLocalSpace":
        common.update(
            branch="Saved " + value + " controls whether Emitter.Localspace compile define is present; system scripts use enabled emitter's unique-name .Localspace define",
            ordering="Compile identity publishes bool define; HLSL translator resolves the aliased define to Emitter.Localspace bool; coordinate consumers select their own branch",
            outputs="Emitter.Localspace static bool=" + value + "; not automatic conversion of every position/vector")
    elif prop == "bInterpolatedSpawning":
        common.update(
            branch="bInterpolatedSpawn/InterpolatedSpawn enabled when saved flag true AND usage is ParticleGPUComputeScript or ParticleSpawnScript, OR usage independently is ParticleSpawnScriptInterpolated; Emitter.InterpolatedSpawn static bool follows saved flag",
            ordering="Compile script usage and flag determine InterpolatedSpawn; emit emitter/aliased .InterpolatedSpawn define for saved true; HLSL static parameter resolves from alias",
            outputs="Saved flag=" + value + "; compile interpolation depends on usage even for saved false; exact per-particle spawn timing remains separate")
    elif prop == "bCombineEventSpawn":
        common.update(
            branch="effective = console!=0 AND (saved_flag OR console==2); with saved false: console default1→false, console0→false, console2→true",
            ordering="Initialization caches effective flag. If event data exists, true sums bounded per-handler spawn counts then invokes one spawn batch; false processes handlers/events in source order and invokes per-event spawn batches, accounting actual counts",
            outputs="Effective event-combine policy; positive event spawns use interval0, interp start DeltaSeconds*0.5 and group0; no event payload/count invented")
    else:
        common.update(
            branch="Particle/stage scripts take saved emitter SimTarget; system/emitter scripts default CPUSim. Translator Emitter.SimulationTarget is1 if CompilationTarget GPU OR GPUComputeSim define present, otherwise0",
            ordering="Initialize compile target CPUSim; override for particle/stage usage; emit CPUSim/GPUComputeSim define; translator resolves target enum",
            outputs="Saved " + value + " routes particle compile target; system control stays CPU; GPU dispatch and CPU/GPU particle numerical parity remain separate")
    return common


def verify_sources(cache_root):
    for relative, (expected, needles) in SOURCES.items():
        path = cache_root / ROOT / relative
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("SEED_SOURCE_HASH_CHANGED:" + relative)
        text = body.decode("utf-8")
        for needle in needles:
            if needle not in text:
                raise ValueError("SEED_SOURCE_RULE_CHANGED:" + relative + ":" + needle)


def verify_saved(data):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("SEED_SOURCE_COMMIT_CHANGED")
    affected = [effect for effect in data["effects"] if effect["saved_engine"] == VERSION]
    if len(affected) != 28:
        raise ValueError("SEED_VERSION_EFFECT_COUNT_CHANGED")
    for key in ITEMS:
        row = data["stage2_active_dependency_worklist"]["items"][key]
        if row["kind"] != "EMITTER_SIM_PROPERTY" or VERSION not in row["source_versions"]:
            raise ValueError("SEED_WORKLIST_IDENTITY_CHANGED:" + key)
        if not {effect["asset_path"] for effect in affected} <= set(row["effect_refs"]):
            raise ValueError("SEED_WORKLIST_EFFECTS_CHANGED:" + key)
    count = 0
    for effect in affected:
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            props = emitter["simulation_properties"]
            if (props.get("RandomSeed") != "0" or props.get("bDeterminism") != "False" or
                    props.get("bGpuAlwaysRunParticleUpdateScript") != "False" or
                    props.get("bRequiresPersistentIDs") != "False"):
                raise ValueError("SEED_SAVED_VALUE_CHANGED:" + effect["asset_path"])
            count += 1
    if count != 172:
        raise ValueError("SEED_ENABLED_EMITTER_COUNT_CHANGED")
    return len(affected), count


def contract(key):
    common = {
        "inputs": "Saved enabled-emitter RandomSeed=0, bDeterminism=False, bGpuAlwaysRunParticleUpdateScript=False and bRequiresPersistentIDs=False; runtime and compiled context remain independent",
        "defaults_overrides": "172 enabled emitters / 28 saved UE5.1.1 effects have exact saved values; host values and compiled particle attributes are not fixed by these properties",
        "ordering": "Emitter init/reset derives seed; script compilation derives property-dependent defines; dataset compilation separately inspects particle attributes",
        "time": "Property-specific: seed on initialization/reset; remaining flags at compilation or dataset layout; runtime stage scheduling is a separate input",
        "units": "Integer seed; boolean compile property",
        "space": "NOT_APPLICABLE: no coordinate transform in this property propagation",
        "rng": "This rule proves seed identity/compile bool only; random draw algorithm, stream consumption/order and GPU RNG remain separate UNASSESSED dependencies",
        "state": "Emitter instance stores derived RandomSeed; compile options store static Emitter.Determinism flag",
        "side_effects": "Property-dependent emitter parameter/compile identity/dataset flag; does not by itself prove complete particle state or presentation",
        "resource_binding": "Saved versioned emitter properties bind to enabled emitter instance/script compile options/dataset; no texture or material resource in this rule",
        "typed_external_inputs": "Runtime parent-system seed offset, system determinism, GPU run flags and compiled particle attributes remain separate inputs",
    }
    if key.endswith("RandomSeed=0"):
        common["branch"] = "On init/reset, derived emitter seed = saved emitter RandomSeed + parent-system random seed offset; saved zero is not guaranteed final seed zero"
        common["outputs"] = "EmitterParameters.EmitterRandomSeed receives derived emitter-instance RandomSeed"
        common["time"] = "Emitter seed is established on initialization/reset and published in current emitter parameters; not a per-frame random draw"
    elif key.endswith("bDeterminism=False"):
        common["branch"] = "With saved bDeterminism=False, emitter compile identity omits Emitter.Determinism; HLSL translator resolves this static bool false when referenced"
        common["outputs"] = "Compiled Emitter.Determinism static boolean false; system-level NeedsDeterminism is separate"
    elif key.endswith("bGpuAlwaysRunParticleUpdateScript=False"):
        common["branch"] = "GpuAlwaysRunParticleUpdateScript compile define is added only when interpolated spawning is false AND this property true; saved false omits it, but interpolated spawning can still run update after spawn"
        common["outputs"] = "No GpuAlwaysRunParticleUpdateScript compile define from this property; GPU update/spawn scheduling still depends on InterpolatedSpawn, stage index and runtime run flags"
        common["rng"] = "NOT_APPLICABLE: this scheduling compile flag does not itself draw random values"
        common["time"] = "Compile-time branch; per-frame GPU update/spawn execution remains separately controlled by runtime flags"
        common["state"] = "Compile identity omits optional always-run-update define; not proof that update never runs"
    else:
        common["branch"] = "RequiresPersistentIDs() returns saved false, so this property does not add RequiresPersistentIDs compile define; dataset can still require IDs when compiled particle attributes contain SYS_PARAM_PARTICLES_ID"
        common["outputs"] = "No persistent-ID compile define from emitter property; dataset bRequiresPersistentIDs equals false OR presence of SYS_PARAM_PARTICLES_ID"
        common["rng"] = "NOT_APPLICABLE: no random draw in persistent-ID property propagation"
        common["state"] = "Emitter property false, while compiled dataset may independently carry persistent IDs via particle ID attribute"
    return common


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--source-cache-root", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    verify_sources(args.source_cache_root)
    verify_property_source(args.source_cache_root)
    effects, emitters = verify_saved(data)
    property_groups = verify_property_groups(data)
    refs = ["UE5.1.1:" + str(ROOT / path) + ":sha256=" + digest
            for path, (digest, _) in SOURCES.items()]
    refs.append("UE_EDITOR_SAVED:effects[].emitters[].simulation_properties:enabled=" + str(emitters))
    for key in ITEMS:
        publish_version_proof(data, key, VERSION, contract(key), refs,
                              ["ue_stage2_seed_identity_contract.py:hash,saved-values,negative-cases"],
                              "ue_stage2_seed_identity_contract_v1")
    for key in property_groups:
        publish_version_proof(data, key, VERSION, property_contract(key), refs,
                              ["ue_stage2_seed_identity_contract.py:property-source,saved-bindings,negative-cases"],
                              "ue_stage2_seed_identity_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print("SEED_AFFECTED_EFFECTS=" + str(effects))
    print("SEED_ENABLED_EMITTERS=" + str(emitters))
    print_status(data)


if __name__ == "__main__":
    main()
