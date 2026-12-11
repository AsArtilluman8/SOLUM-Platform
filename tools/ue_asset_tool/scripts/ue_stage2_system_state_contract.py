#!/usr/bin/env python3
"""Exact UE5.1.1 SystemState module: loop timing and ordered state requests."""
import argparse
import json
import math
from pathlib import Path

import ue_stage2_solve_forces_contract as solver
import ue_stage2_system_change_state_contract as change
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

shared = solver.shared
VERSION = solver.VERSION
COMMIT = solver.COMMIT
KEY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/System/SystemState.SystemState@00000000000000000000000000000000"
SPECS = {KEY: ("8311fe0aa38330117754a9cdc5d3753819594dc22668a01f91ad6575028656f7", 126, 5, False)}
PROJECTION_SHA = "a25481978dbf95277b407b5bebb07b2ab90f70c2f649b2b37ffbccfa3036d0ff"
MAP_SHA = "546974425645a6136e3d7858e0b4ecb4db22d293e11e7b41f4a633c02fb13907"
LOOP_ENUM = "/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions"
RESPONSE_ENUM = "/Niagara/Enums/ENiagaraSystemInactiveMode.ENiagaraSystemInactiveMode"
ENUMS = {LOOP_ENUM: {"NewEnumerator0": "Infinite", "NewEnumerator1": "Once", "NewEnumerator2": "Multiple"},
         RESPONSE_ENUM: {"NewEnumerator0": "Complete (Let Emitters Finish then Kill The System)",
                         "NewEnumerator1": "Kill (System and Emitters Die Immediately)"}}


def verify_graph(graph):
    if solver.digest(solver.wrapper.projection(graph)) != PROJECTION_SHA:
        raise ValueError("SYSTEM_STATE_TOPOLOGY_CHANGED")
    # Disconnected node109 is not the completion condition. Node85 resets
    # LoopCount using its typed unlinked default, not an increment.
    for node, pin, links, default in ((109, 2, [], ""), (111, 0, [], "false"),
                                     (85, 5, [], ""), (9, 0, ["14:1"], "")):
        actual = graph["nodes"][node]["pins"][pin]
        if actual["linked_pin_keys"] != links or actual["default_value"] != default:
            raise ValueError("SYSTEM_STATE_CAUSAL_EDGE_CHANGED")
    pin_type = {p["name"]: p["value_ue_text"] for p in graph["nodes"][85]["pins"][5]["type"]["properties"]}
    if not pin_type.get("PinSubCategoryObject", "").endswith("/Script/Niagara.NiagaraInt32'"):
        raise ValueError("SYSTEM_STATE_LOOP_COUNT_TYPE_CHANGED")


def clock_reference(age, looped_age, current_duration, loop_count, dt, duration,
                    behavior, use_delay=False, delay=0., current_delay=0.,
                    recalculate=False, delay_first_only=False):
    """Finite/int32-range source fixture, not native floating-point parity."""
    if behavior not in ("Infinite", "Once", "Multiple") or any(type(v) is not bool for v in (use_delay, recalculate, delay_first_only)):
        raise ValueError("SYSTEM_STATE_SELECTOR_INVALID")
    first_frame = age <= dt
    if age == 0:
        current_duration = max(duration, .016667)
        if use_delay:
            looped_age, current_delay = -delay, delay
    advanced = looped_age + dt
    if behavior == "Once" and not use_delay:
        increased = advanced >= current_duration
        loop_count = 0
        remainder = advanced
    else:
        if not math.isfinite(current_duration) or current_duration == 0:
            raise ValueError("SYSTEM_STATE_FIXTURE_DURATION_DOMAIN")
        completed = max(int(advanced/current_duration), 0)
        increased = completed > 0
        loop_count += completed
        remainder = advanced-completed*current_duration
    if behavior == "Once":
        if increased:
            current_duration, remainder = duration, 0.
    elif increased:
        if recalculate:
            current_duration = duration
        if use_delay:
            current_delay = 0. if delay_first_only else delay
            remainder -= current_delay
    return {"age": age+dt, "looped_age": remainder, "duration": current_duration,
            "delay": current_delay, "loop_count": loop_count,
            "increased": increased, "first_frame": first_frame,
            "normalized": remainder/current_duration}


def requests_reference(state, source, scalability_state, internal_condition,
                       kill_response, owner_state):
    """Native source priorities: Scalability0, Internal1, Owner2, Completion3."""
    if type(internal_condition) is not bool or type(kill_response) is not bool:
        raise ValueError("SYSTEM_STATE_SELECTOR_INVALID")
    state, source = change.evaluate(state, source, scalability_state, 0, True)
    state, source = change.evaluate(state, source, "Inactive", 1, internal_condition)
    state, source = change.evaluate(state, source, "Complete", 3,
                                    kill_response and state != "Active" and source != 0)
    return change.evaluate(state, source, owner_state, 2, owner_state != "Active")


def contract(data, graph):
    defaults, hashes = {}, set()
    for node in graph["nodes"]:
        if node["class"] == "NiagaraNodeParameterMapGet":
            values, pin_hash = shared.parameter_map_defaults(data, graph, (node["index"],))
            defaults[str(node["index"])] = values
            hashes.add(pin_hash)
    if solver.digest(defaults) != MAP_SHA or len(hashes) != 1:
        raise ValueError("SYSTEM_STATE_DEFAULT_JOIN_CHANGED")
    rule = shared.pure_contract(
        "InputMap with previous System.Age,LoopedAge,CurrentLoopDuration,CurrentLoopDelay,LoopCount and ExecutionState/Source; Engine.DeltaTime/Owner.ExecutionState; Transient.ScalabilityExecutionState. Module duration/count/delay/recalculate/delay-first flags; static LoopBehavior,UseLoopDelay,InactiveResponse",
        "16 independent PersistentGuid MapGet defaults: ages/delay/duration0,loopCount0; Module.LoopDuration5,LoopCount1,delay0,recalculatefalse,delayFirstOnlyfalse; engine/scalability stateActive,sourceScalability,NumEmittersAlive0. Bound values override fallbacks. Node85 LoopCount unlinked blank NiagaraInt32 resets typed0 via pinned CompilePin/schema/registeredinteger utility/FNiagaraInt32.Value0; NOT increment/keepold. Blank typed float pins reset0",
        "Loop Infinite/Multiple choose general update20, Once selects20 withdelay or85 withoutdelay. Post-loop Infinite/Multiple choose delay/no-delay55/29; Once always72. InactiveResponse Complete boolcondition=false/bCompleteOnInactive=true; Kill usesnonActive&&nonScalability and flagfalse. Three Enum selectors share exact raw display maps; do not guess unresolved caller choices",
        "123 FirstFrame=(oldAge<=dt), not Age==0.50 initialization if oldAge==0 sets duration=max(ModuleDuration,.016667); delay branch alsoLoopedAge=-ModuleDelay,CurrentDelay=ModuleDelay; no-delay writesModuleDelay typed0 evenwhenAge!=0. General update: advanced=LoopedAge+dt; n=max(int(advanced/currentDuration),typedint0); Age+=dt;LoopCount+=n;LoopedAge=advanced-n*OLDduration;increased=n>0. Convert24 assigns float Value to int Value via exact stored GUID connection and translator GenerateAssignment, finite/int32-range truncation (not ceil/round). Once/no-delay85:Age+=dt;LoopedAge+=dt;increased=LoopedAge>=duration;LoopCount=typed0. Infinite/Multiple post-loop whenincreased: duration=Recalculate?ModuleDuration:oldDuration; ifdelay newDelay=DelayFirstOnly?typed0:ModuleDelay,LoopedAge-=newDelay; elseLoopedAge unchanged. Once whenincreased setsduration=ModuleDuration andLoopedAge=typed0 regardlessRecalculate/delay.92 normalized=LoopedAge/currentDuration AFTERwrites.11 Scalability request alwaysconditiontrue, sourceScalability.105 Infinite no internalrequest;Once104(Inactive,Internal,increased);Multiple103(Inactive,Internal,LoopCount>=ModuleCount).8 Complete/InternalCompletion condition111:Completefalse;Kill=(currentState!=Active&&currentSource!=Scalability).110 storesbCompleteOnInactive.9 LAST requestsEngine.Owner.ExecutionState/Owner iff ownerState!=Active. Every request applies exact SystemChangeState precedence, not unconditional overwrite; no system terminalguard added",
        "Time units supplied by engine/module. Initial duration floor .016667 only; new post-loop duration is NOT clamped again. No abs(dt),epsilon division,ceil count or delay-duration addition",
        "OutputMap with FirstFrame, age/loop history/normalizedage, optional ModuleDelay reset, ExecutionState/Source and bCompleteOnInactive")
    rule.update(time="Persistent system history is INPUT, advanced once per invocation with supplied Engine.DeltaTime. External scheduler/reset/native owner reactivation remain separate obligations",
        state="Ordered map writes and five requests through one proven child. System permits child state writes without terminalguard unlike EmitterChangeState. Current execution-state/source read AFTER scalability/internal requests",
        side_effects="Parameter-map writes only. NumEmittersAlive comparison109 unconnected: DO NOT complete system directly when all emitters empty. bCompleteOnInactive is consumed by EmitterState; this module does not kill particles/renderers",
        resource_binding="Five calls to one exact SystemChangeState child; no texture/DI/renderer",
        typed_external_inputs="Actual enum/static caller selection, Module values, owner/scalability state producers and previous system history required. This source-module proof does not certify those bindings or dispatch",
        domain_limits="Finite reference cases demonstrate connected equations, not bit parity. Negative/nonfinite dt and zero post-loop duration remain source backend behavior, not sanitized. int conversion overflow/nonfinite backend-specific, no arbitrary Python integer extrapolation",
        parameter_map_defaults=defaults)
    return rule, next(iter(hashes))


def build_proof(data, graphs, source_dir):
    items = data["stage2_active_dependency_worklist"]["items"]
    if set(graphs) != {KEY} or data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("SYSTEM_STATE_SOURCE_IDENTITY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"], bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("SYSTEM_STATE_GRAPH_IDENTITY_CHANGED")
    child = items[change.ITEM]["control"]["version_proofs"].get(VERSION)
    if not child or child.get("source_version") != VERSION or not version_rule_proven(child):
        raise ValueError("SYSTEM_STATE_CHILD_NOT_PROVEN")
    if items[KEY]["control"]["outgoing_graph_edges"] != [items[change.ITEM]["control"]["id"]]:
        raise ValueError("SYSTEM_STATE_DEPENDENCY_CHANGED")
    maps = data["stage2_selection_batch"]["enum_display_maps"]
    if any(maps.get(name) != mapping for name, mapping in ENUMS.items()):
        raise ValueError("SYSTEM_STATE_ENUM_CHANGED")
    shared.verify_source(source_dir)
    shared.verify_arithmetic_source(source_dir)
    translator = (source_dir / shared.SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    if 'return DestinationDefinition + " = " + SourceDefinition;' not in translator or 'int32 Value = 0;' not in (source_dir / shared.SOURCE["NiagaraTypes.h"][0]).read_text():
        raise ValueError("SYSTEM_STATE_TYPED_ASSIGNMENT_CHANGED")
    verify_graph(graphs[KEY])
    rule, pin_hash = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:"+SPECS[KEY][0], "SEMANTIC_PROJECTION_SHA256:"+PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:"+pin_hash, "MAP_DEFAULTS_SHA256:"+MAP_SHA,
            "UE_COMMIT:"+COMMIT, "CHILD_VERSION_PROOF:"+child["id"]]
    refs += ["UE5.1.1:"+name+":source_sha256="+entry[1] for name, entry in shared.SOURCE.items()]
    refs += ["UE5.1.1:"+name+":source_sha256="+entry[1] for name, entry in shared.ARITHMETIC_SOURCE.items()]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_system_state_contract.py"], "ue_stage2_system_state_contract_v1")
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
                      "after": result["stage2_status_ready_v1"]["proven_effect_links"],
                      "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
