#!/usr/bin/env python3
"""Pinned EmitterState composition; native curve implementation remains separate."""
import argparse
import json
import math
from pathlib import Path

import ue_stage2_system_state_contract as system
import ue_stage2_emitter_change_state_contract as change
import ue_stage2_static_absence_contract as absence
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

shared = system.shared
VERSION = system.VERSION
KEY = absence.PARENT
SPECS = absence.SPECS
MAP_SHA = "7256cdf92fcf18ce45af9a907c18bc268c50a2312dadf422108864f44cb26b18"
ENUMS = {
    "/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode": absence.MODE_MAP,
    absence.MODE_ENUM: absence.MODE_MAP,
    system.LOOP_ENUM: system.ENUMS[system.LOOP_ENUM],
    "/Niagara/Enums/ENiagara_InfiniteLoopDuration.ENiagara_InfiniteLoopDuration": {"NewEnumerator0": "Fixed", "NewEnumerator1": "Infinite"},
    "/Niagara/Enums/ENiagaraExecutionStateManagement.ENiagaraExecutionStateManagement": {
        "NewEnumerator0": "Awaken", "NewEnumerator1": "Sleep and Let Particles Finish",
        "NewEnumerator2": "Sleep and Clear Particles", "NewEnumerator3": "Kill Immediately",
        "NewEnumerator4": "Kill After Particles Finish"},
    "/Niagara/Enums/ENiagaraInactiveMode.ENiagaraInactiveMode": {
        "NewEnumerator0": "Complete (Let Particles Finish then Kill Emitter)",
        "NewEnumerator1": "Kill (Emitter and Particles Die Immediately)",
        "NewEnumerator2": "Continue (Emitter Deactivates But Doesn\\'t Die Until System Does)"},
}


def clock_reference(age, looped_age, current_duration, loop_count, dt, duration,
                    behavior, infinite_duration=False, use_delay=False, delay=0.,
                    current_delay=0., recalculate=False, delay_first_only=False):
    """Finite source fixtures, not a runtime or floating-point parity claim."""
    if behavior not in ("Infinite", "Once", "Multiple") or any(type(v) is not bool
            for v in (infinite_duration, use_delay, recalculate, delay_first_only)):
        raise ValueError("EMITTER_STATE_SELECTOR_INVALID")
    first_frame = age <= dt
    local_duration = 65500. if behavior == "Once" and infinite_duration else max(duration, .016667)
    if age == 0:
        current_duration = local_duration
        if use_delay:
            looped_age, current_delay = -delay, delay
    advanced = looped_age + dt
    if behavior == "Once" and not use_delay:
        increased, loop_count, remainder = advanced >= current_duration, 0, advanced
    else:
        if not math.isfinite(current_duration) or current_duration == 0:
            raise ValueError("EMITTER_STATE_FIXTURE_DURATION_DOMAIN")
        completed = max(int(advanced/current_duration), 0)
        increased, remainder = completed > 0, advanced-completed*current_duration
        loop_count += completed
    if behavior == "Once":
        if infinite_duration:
            increased, loop_count = False, 0
        elif increased:
            current_duration, remainder = local_duration, 0.
    elif increased:
        if recalculate:
            current_duration = local_duration
        if use_delay:
            current_delay = 0. if delay_first_only else delay
            remainder -= current_delay
    normalized = 0. if behavior == "Once" and infinite_duration else remainder/current_duration
    return {"age": age+dt, "looped_age": remainder, "duration": current_duration,
            "delay": current_delay, "loop_count": loop_count,
            "increased": increased, "first_frame": first_frame, "normalized": normalized}


def completion_reference(lifecycle, response, state, source, no_particles,
                         system_source, system_complete_on_inactive):
    non_active = state != "Active"
    non_scalability = source != 0
    if lifecycle == "System":
        return (no_particles and non_active and non_scalability
                if system_complete_on_inactive else non_active)
    if lifecycle != "Self" or response not in ("Complete", "Kill", "Continue"):
        raise ValueError("EMITTER_STATE_SELECTOR_INVALID")
    return {"Complete": no_particles and non_active and non_scalability,
            "Kill": non_active and non_scalability,
            "Continue": non_active and system_source == 2}[response]


def contract(data, graph):
    absence.verify_graph(graph)
    defaults, pin_hashes = {}, set()
    for node in graph["nodes"]:
        if node["class"] == "NiagaraNodeParameterMapGet":
            values, pin_hash = shared.parameter_map_defaults(data, graph, (node["index"],))
            defaults[str(node["index"])] = values
            pin_hashes.add(pin_hash)
    if system.solver.digest(defaults) != MAP_SHA or len(pin_hashes) != 1:
        raise ValueError("EMITTER_STATE_DEFAULT_JOIN_CHANGED")
    rule = shared.pure_contract(
        "InputMap with previous Emitter/System clock,state/source; Engine.DeltaTime,NumParticles,Owner distance/render-time/velocity; typed Module lifecycle/loop/delay/culling/inactive/reset controls; curve receiver only in selected branch",
        "33 per-node PersistentGuid MapGet default records retained. Bound input overrides fallback. Do NOT merge duplicate names: bUseMaxDistance is false at100 but true at130. Typed blank NiagaraInt32/Float/Bool are zero/false through pinned CompilePin/reset chain",
        "LifeCycle System copies System clock, Self advances emitter clock. Scalability System inherits System state/source and clamped owner distance fraction; Self applies distance/visibility controls. Exact loop, duration, inactive and management enum ordinals; nine EmitterChangeState calls plus conditional native SampleCurve. Native child remains UNKNOWN wherever selected",
        "288 FirstFrame=oldAge<=dt;229 PreviousEmitterState captured BEFORE requests. Self261 localDuration=max(ModuleDuration,.016667);Once InfiniteDuration269 overrides65500. Init age==0 setsCurrentDuration=localDuration;delay32 setsLoopedAge=-ModuleDelay andCurrentDelay=ModuleDelay;noDelay52 resetsModuleDelay typed0. General20: T=L+dt,n=max(int(T/OLDduration),0),Age+=dt,L=T-n*OLDduration,Count+=n,increased=n>0. Once/noDelay86:Age+=dt,L+=dt,increased=L>=duration,Count=typed0. OnceInfinite264 suppressesincreased,Count0 BEFOREpostOnce73, so no post-loop reset;274Normalized0. OnceFixed73 whenincreased:duration=localDuration,L0. Infinite/Multiple whenincreased:duration=Recalculate?localDuration:old;delay=FirstOnly?0:ModuleDelay,L-=newDelay. Normalize93 L/currentDuration. System146 copiesAge,LoopedAge,Normalized,Count,CurrentDelay/Duration;ownModuleloopsettings are not imported fromSystem. No execution-state clock freeze invented. Self100 distancefraction=(OwnerDistance-Min)/(Max-Min),Min=useMin?MinDistance:0,Max=useMax?MaxDistance:999999995904;no clamp/epsilon. System132fraction=clamp(OwnerFraction,0,1.000100),stateActive. Self min cull iff fraction<0&&useMin;max iff fraction>1&&useMax;management convertedmin(rawEnum,3) to executionstate. KillAfterFinish flag=(MinResponse==4)||(MaxResponse==4), not gated by actual culling comparison. Visibility162 iffTimeSinceRendered>Delay, not>=.217 noParticles=(EngineNumParticles==0). Self spawn scale only when static distanceCull&&ScaleSpawnCount:runtime bApplyScale?SampleCurve(receiver,fraction):1, then*ModuleSpawnScale. ScaleSpawnCountfalse writes1;distanceCullfalse preserves previous map. System bypasses this domain.193 first scalabilityrequest:System state/source iffSystemSourceScalability;Self true withScalabilitySource,Complete&&killAfter&&particlesAlive becomesInactive.175 internal:SystemInactive/Internal iffSystemNonActive&&SystemSource!=Scalability;Self Infinite no request,Once increased,Multiple Count>=ModuleCount.245 owner-deactivationInactive/Internal for BOTH lifecycles iffSystemNonActive&&SystemSourceOwner.174 completion:SelfComplete noParticles&&nonActive&&nonScalability;SelfKill nonActive&&nonScalability;SelfContinue linked278 nonActive&&SystemSourceOwner. System177 bCompleteOnInactive?noParticles&&nonActive&&nonScalability:nonActive. Every request uses EmitterChangeState terminal/priority guards.240 SelfScalability awakenReset iffResetAgeOnAwaken&&previousNonActive&&currentActive&&currentSourceScalability;Age,LoopedAge,Count,Normalized reset0,increasedfalse;duration/delay PRESERVED.283 DistanceTraveled=length(OwnerVelocity*dt)+Modulo(oldDistance,100000000);no .3333 factor",
        "Seconds/owner units supplied, no dt sanitization. Local duration clamp reused for recalculation (unlike SystemState). Min/Max/visibility comparisons strict; native SampleCurve semantics and receiver/cooked-domain still separate",
        "OutputMap containing clock/state/scalability/spawnScale/distance history, ordered writes and conditional requests")
    rule.update(time="Previous input history required; one invocation advances clock. Native emitter tick suspension is a separate scheduler obligation, not a clock guard added here",
        state="Nine ordered state requests through proven EmitterChangeState; Complete/Disabled terminal and source priority guards preserved. Awaken reset occurs after requests/completion",
        side_effects="Map state requests only; native particle buffer clearing, renderer dispatch and actual owner activation remain separately certified",
        resource_binding="Conditional SampleCurve reads Module.SpawnCountScaleByDistance, member DI curve input. No invented curve samples/LUT; static absence is caller-context evidence, not native implementation",
        typed_external_inputs="Actual caller static selectors, linked Module parameters, curve receiver, owner/scalability data and previous map history remain binding obligations",
        domain_limits="Finite source fixture only; division/int overflow/nonfinite backend behavior not replaced by Python extrapolation or sanitization",
        parameter_map_defaults=defaults)
    return rule, next(iter(pin_hashes))


def build_proof(data, graphs, source_dir):
    items = data["stage2_active_dependency_worklist"]["items"]
    if set(graphs) != {KEY} or data["stage2_native_source_batch"]["ue_commit"] != system.COMMIT:
        raise ValueError("EMITTER_STATE_SOURCE_IDENTITY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"], bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("EMITTER_STATE_GRAPH_IDENTITY_CHANGED")
    child = items[change.ITEM]["control"]["version_proofs"].get(VERSION)
    if not child or not version_rule_proven(child):
        raise ValueError("EMITTER_STATE_CHANGE_CHILD_NOT_PROVEN")
    expected = sorted(items[k]["control"]["id"] for k in (change.ITEM, absence.CHILD))
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != expected:
        raise ValueError("EMITTER_STATE_DEPENDENCY_CHANGED")
    maps = data["stage2_selection_batch"]["enum_display_maps"]
    if any(maps.get(name) != mapping for name, mapping in ENUMS.items()):
        raise ValueError("EMITTER_STATE_ENUM_CHANGED")
    shared.verify_source(source_dir)
    shared.verify_arithmetic_source(source_dir)
    rule, pin_hash = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:"+absence.GRAPH_SHA, "SEMANTIC_PROJECTION_SHA256:"+absence.PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:"+pin_hash, "MAP_DEFAULTS_SHA256:"+MAP_SHA,
            "UE_COMMIT:"+system.COMMIT, "CHILD_VERSION_PROOF:"+child["id"],
            "DEPENDENCY_STILL_REQUIRED:"+absence.CHILD]
    refs += ["UE5.1.1:"+name+":source_sha256="+entry[1] for name, entry in shared.SOURCE.items()]
    refs += ["UE5.1.1:"+name+":source_sha256="+entry[1] for name, entry in shared.ARITHMETIC_SOURCE.items()]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
            ["tools/ue_asset_tool/tests/test_ue_stage2_emitter_state_contract.py"], "ue_stage2_emitter_state_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    result = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, result)
    print(json.dumps({"written": args.write, "before": before,
        "after": result["stage2_status_ready_v1"]["proven_effect_links"], "runtime": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
