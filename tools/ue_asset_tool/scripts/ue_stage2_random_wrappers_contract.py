#!/usr/bin/env python3
"""Exact UE5.1.1 random wrapper contracts; source proof, not runtime parity."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

VERSION = shared.VERSION
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
PREFIX = "GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/UniformRange/V2/"
FLOAT = PREFIX + "RandomRangeFloat.RandomRangeFloat@" + "0" * 32
VECTOR = PREFIX + "RandomRangeVector.RandomRangeVector@" + "0" * 32
VECTOR2 = PREFIX + "RandomRangeVector2D.RandomRangeVector2D@" + "0" * 32
QUATERNION = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/RandomQuaternion.RandomQuaternion@6C652C224E5E04349DDB7FACFF918779"
SPECS = {
    FLOAT: ("98b930aae19ec64c1a4052bdb5aee91ac4d34a72dab5069ca5d53115d06fe7f0",25,4,False),
    VECTOR: ("e89bc34a6290952158df99cd251ecb5db826cd1d3963842e208d2b9321619a2b",22,4,False),
    VECTOR2: ("7bea3fd4aac3415f9e845a9feb3e2748b9ea629435ef9dfb0ca746c667deeba4",23,4,False),
    QUATERNION: ("a81816c458ac94bcc60dd0ca4a33638d10b8c3a4510ad7447077cf0c12c0ec8c",16,1,False),
}
PROJECTIONS = {
    FLOAT: "140bddee43004eb3a10ca9334b374bb0b0fb40b0a0eba5bb1aa6e66fb1544f92",
    VECTOR: "f424d1fce2325f3449feab91c5e9bb9100de12bd0f8677abc59893d3f409569b",
    VECTOR2: "0eb33f02e87e100bb607140ef816b5bc97b900e2247a1887e980ecc8d552a920",
    QUATERNION: "b9ed3d78840c1b9b7e7652f4faea320fe712c738cdf1d5c1972af89b239f8827",
}
RESOLVED = {FLOAT:"D8958FE5449C5E84833EEE8D530AE7CE",VECTOR:"1470FB7A460CDB500AC0F8B69F71673E",
            VECTOR2:"D17CC18145860B2368613D89C032A0A8",
            QUATERNION:"6C652C224E5E04349DDB7FACFF918779"}
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraEditorUtilities.cpp",
                "NiagaraHlslTranslator.cpp", "NiagaraNodeStaticSwitch.cpp", "NiagaraTypes.h")
CALL_SOURCE = ("Source/NiagaraEditor/Private/NiagaraNodeFunctionCall.cpp",
               "b55b1e9bd56363aacbe0f67823b1f9b0bc273713dc4d5d7e71c582d4da48c586")
IGNORED = {"NodePosX","NodePosY","NodeWidth","NodeHeight","NodeComment","NodeGuid","ChangeId","CachedChangeId"}


def projection(graph):
    return [{"class":n["class"],"properties":{k:v for k,v in shared.properties(n).items() if k not in IGNORED},
             "pins":n["pins"]} for n in graph["nodes"]]


def verify_graph(key, graph):
    if graph["script_path"] + "@" + graph["requested_version"] != key.split("::",1)[1]:
        raise ValueError("RANDOM_WRAPPER_GRAPH_VERSION_CHANGED")
    if graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or graph.get("resolved_version") != RESOLVED[key]:
        raise ValueError("RANDOM_WRAPPER_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(projection(graph),sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if len(graph["nodes"]) != SPECS[key][1] or digest != PROJECTIONS[key]:
        raise ValueError("RANDOM_WRAPPER_GRAPH_SEMANTICS_CHANGED:" + key)


def verify_source(directory):
    for relative,digest in [shared.SOURCE[n] for n in SOURCE_NAMES] + [CALL_SOURCE]:
        if shared.sha_file(directory/relative) != digest:
            raise ValueError("RANDOM_WRAPPER_SOURCE_CHANGED:" + relative)
    shared.verify_rng_source(directory)
    utils = (directory/shared.SOURCE["NiagaraEditorUtilities.cpp"][0]).read_text()
    for text in ("ValuePin->DefaultValue = FString();", "ValuePin->DefaultValue = InputPin->DefaultValue;",
                 "InputPin->PinType == ValuePin->PinType"):
        if text not in utils:
            raise ValueError("RANDOM_WRAPPER_PROPAGATION_SOURCE_CHANGED")
    ops = (directory/shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    for text in ('TEXT("sin({0}*(TWO_PI/{1}))")','TEXT("cos({0}*(TWO_PI/{1}))")',
                 'TEXT("sqrt({0})")','TEXT("normalize({0})")','TEXT("1 - {0}")'):
        if text not in ops:
            raise ValueError("RANDOM_WRAPPER_OPERATOR_SOURCE_CHANGED:" + text)


def select_call(key, override, usage):
    if usage not in ("Spawn","Update","Event","Simulation Stage","Default"):
        raise ValueError("RANDOM_WRAPPER_UNKNOWN_USAGE")
    if key not in (FLOAT,VECTOR,VECTOR2) or type(override) is not bool:
        raise ValueError("RANDOM_WRAPPER_INVALID_SELECTOR")
    return ((13 if usage == "Spawn" else 4) if override else (12 if usage == "Spawn" else 5)) if key == FLOAT else (
        (5 if usage == "Spawn" else 4) if override else (8 if usage == "Spawn" else 7))


def seed_reference(mode, usage, evaluation, context, recalculate, module_seed, emitter_loop, system_loop):
    """Saved wrapper seed path only; does not generate samples or emulate CPU/GPU RNG."""
    if mode not in ("Simulation Defaults","Determinisitic","Non-Deterministic"):
        raise ValueError("RANDOM_WRAPPER_UNKNOWN_MODE")
    if usage not in ("Spawn","Update","Event","Simulation Stage","Default") or evaluation not in ("Spawn Only","Every Frame") or context not in ("Particle","Emitter","System") or type(recalculate) is not bool:
        raise ValueError("RANDOM_WRAPPER_INVALID_SELECTOR")
    base = 0 if mode == "Non-Deterministic" else module_seed
    if usage == "Spawn" or evaluation == "Every Frame" or context == "Particle" or not recalculate:
        return base
    return base + (emitter_loop if context == "Emitter" else system_loop)


def quaternion_reference(u):
    """Formula fixture from graph; no RNG distribution/backend sequence claim."""
    x,y,z = u
    a,b = math.sqrt(1-x), math.sqrt(x)
    q = (a*math.sin(2*math.pi*y),a*math.cos(2*math.pi*y),
         b*math.sin(2*math.pi*z),b*math.cos(2*math.pi*z))
    length = math.sqrt(sum(v*v for v in q))
    return tuple(v/length for v in q)


def contract(data, key, graph):
    if key == QUATERNION:
        rule = shared.pure_contract(
            "Seed int32 (stored -1), caller static Evaluation Type/Fixed Random Seed/Override Seed/Randomness Mode",
            "Child generic vector RangeMin empty typed float3 zero, RangeMax(1,1,1); Seed forwarded; child pin defaults are not authority for propagated controls",
            "Selected child CalculateRandomRange all-zero version, specialized float3, with four source-propagated controls",
            "u=selected child draw; q=normalize(float4(sqrt(1-u.x)*sin(TWO_PI*u.y),sqrt(1-u.x)*cos(TWO_PI*u.y),sqrt(u.x)*sin(TWO_PI*u.z),sqrt(u.x)*cos(TWO_PI*u.z))). Exact XYZW conversion and Period1 retained",
            "Dimensionless unit quaternion, not Euler angles or degrees", "Quaternion float4")
        digest = None
    else:
        indices = (2,7,23,24) if key == FLOAT else (3,12,20,21)
        defaults,digest = shared.parameter_map_defaults(data,graph,indices)
        minimum, maximum = (("0.000", "1") if key == FLOAT else
                            ("X=0.000 Y=0.000", "X=1.000 Y=1.000") if key == VECTOR2 else
                            ("0.000,0.000,0.000", "1.000,1.000,1.000"))
        expected = {"Module.Minimum":(minimum,[]),
                    "Module.Maximum":(maximum,[]),
                    "Module.Random Seed":("0",[]),"Emitter.LoopCount":("0",[]),"System.LoopCount":("0",[])}
        if defaults != expected:
            raise ValueError("RANDOM_WRAPPER_MAP_DEFAULT_CHANGED")
        rule = shared.pure_contract(
            "InputMap Minimum/Maximum " + ("float" if key == FLOAT else "float2" if key == VECTOR2 else "float3") + ", RandomSeed int32, emitter/system LoopCount int32; static mode/evaluation/override/recalculate/fixed; compiler usage/context",
            "PersistentGuid joined Minimum0/Maximum1/RandomSeed0/LoopCounts0; NonDeterministic unlinked int resets0. Only each selected child's propagated controls replace pin defaults; missing caller match clears value, never guesses selection",
            "One compile-selected child, NOT four draws. Float override true Spawn13/nonspawn4; false Spawn12/nonspawn5. Vector true Spawn5/nonspawn4; false Spawn8/nonspawn7",
            "baseSeed=NonDeterministic?0:Module.RandomSeed. Spawn uses base. Nonspawn EveryFrame uses base; SpawnOnly Particle uses base; Emitter/System add their LoopCount iff RecalculateRandomEachLoop. Forward Minimum/Maximum and selected seed to exact child",
            "Caller range units; int source arithmetic/overflow retained, no range sorting or additional clamps",
            "UniformRangedFloat float" if key == FLOAT else "NewOutput001 float2; child's IsDeterministic unused" if key == VECTOR2 else "NewOutput float3; child's IsDeterministic unused")
        calls = (4,5,12,13) if key == FLOAT else (4,5,7,8)
        rule["child_static_propagation"] = {str(i):shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in calls}
    rule.update(rng="Exact already PROVEN child rule and CPU/GPU overload remain authority; wrapper adds no extra draw. No backend-identical stream/sequence or full dispatch timeline inferred",
                state="Child explicit stream/counters/seeds/history retained; no newly cached sample or hidden lifecycle",
                resource_binding="Exact versioned child+saved topology+pin/conversion types; compiler static propagation from matching names AND pin types",
                typed_external_inputs="Actual caller overrides/static enum choices, compile usage/context and selected child RNG inputs still required; no UE5.0 or runtime parity promotion")
    return rule,digest


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != set(SPECS):
        raise ValueError("RANDOM_WRAPPER_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in SPECS:
        child_key = shared.V2_RANDOM_FLOAT if key == FLOAT else shared.V2_RANDOM_GENERIC
        child = items[child_key]
        if not version_rule_proven(child["control"]["version_proofs"][VERSION]):
            raise ValueError("RANDOM_WRAPPER_CHILD_NOT_PROVEN")
        if items[key]["control"]["outgoing_graph_edges"] != [child["control"]["id"]]:
            raise ValueError("RANDOM_WRAPPER_DEPENDENCY_CHANGED")
        verify_graph(key,graphs[key])
        rule,digest = contract(data,key,graphs[key])
        refs = ["UE_EDITOR_GRAPH:"+SPECS[key][0],"CHILD_VERSION_PROOF:"+child["control"]["version_proofs"][VERSION]["id"]]
        refs += ["UE5.1.1:"+n+":source_sha256="+shared.SOURCE[n][1] for n in SOURCE_NAMES]
        refs += ["UE5.1.1:NiagaraNodeFunctionCall.cpp:source_sha256="+CALL_SOURCE[1]]
        if digest: refs.append("CURRENT_PIN_MAP_SHA256:"+digest)
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            publish_version_proof(data,key,VERSION,rule,refs,
                                  ["tools/ue_asset_tool/tests/test_ue_stage2_random_wrappers_contract.py"],
                                  "ue_stage2_random_wrappers_contract_v1")
    return derive(data)


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements",type=Path,required=True)
    parser.add_argument("--editor-archive",type=Path,required=True)
    parser.add_argument("--ue-source",type=Path,required=True)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    raw=args.requirements.read_bytes();data=json.loads(raw)
    before=data["stage2_status_ready_v1"]["proven_effect_links"]
    updated=build_proof(data,shared.load_graphs(data,args.editor_archive,SPECS),args.ue_source)
    if args.write:write_atomic(args.requirements,raw,updated)
    print(json.dumps({"status":"SOURCE_CONTRACT_CHECKED","written":args.write,"before":before,
                      "after":updated["stage2_status_ready_v1"]["proven_effect_links"],"runtime":"NOT_TESTED"}))


if __name__ == "__main__":main()
