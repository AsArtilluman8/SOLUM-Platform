#!/usr/bin/env python3
"""Pinned UE5.1.1 CalculateRandomUnitVector source contract; dry-only."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
KEY = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/CalculateRandomUnitVector.CalculateRandomUnitVector@" + "0"*32
SPECS = {KEY:("c56346bffe587629baf3631667d660a45f695818e5a73dac31c7f48e0e697edd",38,8,False)}
PROJECTION_SHA = "8144cd975653d18a93564eb45fb7097c56cbf80e285ee12604a8d3a303af7377"
RESOLVED = "106D516447821F4D49A7BDAB2D3FADEB"
CHILDREN = (shared.V2_RANDOM_GENERIC,shared.V2_RANDOM_FLOAT)
CALLS = (20,21,23,24,30,31,33,34)


def verify_graph(graph):
    if graph["script_path"]+"@"+graph["requested_version"] != KEY.split("::",1)[1]:
        raise ValueError("UNIT_VECTOR_GRAPH_VERSION_CHANGED")
    if (graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or
            graph.get("resolved_version") != RESOLVED):
        raise ValueError("UNIT_VECTOR_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph),sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if len(graph["nodes"]) != 38 or digest != PROJECTION_SHA:
        raise ValueError("UNIT_VECTOR_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    wrapper.verify_source(directory)
    ops = (directory/shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    for text in ('TEXT("sin({0})")','TEXT("cos({0})")','TEXT("sqrt({0})")','TEXT("1 - {0}")'):
        if text not in ops:
            raise ValueError("UNIT_VECTOR_OPERATOR_SOURCE_CHANGED:"+text)


def select_call(dimension,override,usage):
    """Choose the one source alternative for requested output, not eight draws."""
    if dimension not in (2,3) or type(dimension) is not int or type(override) is not bool:
        raise ValueError("UNIT_VECTOR_INVALID_SELECTOR")
    if usage not in ("Spawn","Update","Event","Simulation Stage","Default"):
        raise ValueError("UNIT_VECTOR_UNKNOWN_USAGE")
    if dimension == 3:
        return (21 if usage=="Spawn" else 20) if override else (24 if usage=="Spawn" else 23)
    return (34 if usage=="Spawn" else 30) if override else (33 if usage=="Spawn" else 31)


def circle_reference(phi):
    """Formula fixture only; argument is already selected child's angle in radians."""
    return math.cos(phi),math.sin(phi)


def sphere_reference(phi,z):
    """Exact graph formula: no added clamp/normalize. Invalid input is not repaired."""
    r = math.sqrt(1-z*z)
    return math.cos(phi)*r,math.sin(phi)*r,z


def contract(graph):
    rule = shared.pure_contract(
        "Seed int32 stored-1; caller OverrideSeed,EvaluationType,FixedRandomSeed,RandomnessMode; compile Script.Usage; selected output2D/3D",
        "Literal sphere RangeMin=(0,-1),RangeMax=(6.283185,1); circleMin0,Max6.283185 radians; Seedforwarded. Per-child propagation controls replace matching caller pin types, not guessed enum defaults",
        "Per requested output ONE compile-selected random child.3D override true Spawn21/nonspawn20,false Spawn24/nonspawn23;2D true Spawn34/nonspawn30,false Spawn33/nonspawn31. Both outputs can be requested; compiled reachability remains caller evidence",
        "3D child generic specializesfloat2(phi,z); r=sqrt(1-z*z); result=(cos(phi)*r,sin(phi)*r,z).2D child float suppliesphi; result=(cos(phi),sin(phi)). Exact converter X/Y/Z paths and literal6.283185 retained, no normalize or clamp inserted",
        "Dimensionless unit sphere/circle; phi radians; z sampled[-1,1], not uniformly sampled polar angle or normalized cube vector",
        "Unit Vector3D float3 and Unit Vector2D float2; unused child IsDeterministic does not become an output")
    rule.update(
        rng="Already PROVEN V2Generic/V2Float child source RNG rules apply. Eight source nodes are alternatives across two outputs, not eight draws. Per-output specialization/compiler scheduling and global RNG invocation order remain external; no CPU/GPU identical sequence inferred",
        time="Invocation in caller compiled stage; Script.Usage chooses Spawn versus other compile branches, no own lifetime/clock",
        space="Generated dimensionless vectors have no attached world/local transform; downstream caller owns coordinate conversion",
        state="Child explicit seed/counter/stream inputs retained; no hidden cached direction or extra normalization",
        side_effects="Selected child RNG state effects only; no parameter-map, event, spawn or render writes",
        resource_binding="Two exact proven children and source converter/pin types; generic child specializes float2 from connected ranges, no DI binding introduced",
        typed_external_inputs="Caller output reachability, static switches, enum values, compile usage/context, seed and actual RNG backend stream/history required; source contract is not runtime/visual parity",
        child_static_propagation={str(i):shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in CALLS})
    return rule


def build_proof(data,graphs,source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != {KEY}:
        raise ValueError("UNIT_VECTOR_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in CHILDREN:
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            raise ValueError("UNIT_VECTOR_CHILD_NOT_PROVEN:"+key)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("UNIT_VECTOR_DEPENDENCY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"],source["node_count"],source["function_dependency_count"],bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("UNIT_VECTOR_GRAPH_IDENTITY_CHANGED")
    verify_graph(graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:"+SPECS[KEY][0],"SEMANTIC_PROJECTION_SHA256:"+PROJECTION_SHA]
    refs += ["CHILD_VERSION_PROOF:"+items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["UE5.1.1:"+n+":source_sha256="+shared.SOURCE[n][1] for n in wrapper.SOURCE_NAMES]
    refs += ["UE5.1.1:NiagaraNodeFunctionCall.cpp:source_sha256="+wrapper.CALL_SOURCE[1]]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data,KEY,VERSION,contract(graphs[KEY]),refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_random_unit_vector_contract.py"],
                              "ue_stage2_random_unit_vector_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements",type=Path,required=True)
    parser.add_argument("--editor-archive",type=Path,required=True)
    parser.add_argument("--ue-source",type=Path,required=True)
    args = parser.parse_args()
    data=json.loads(args.requirements.read_bytes());before=data["stage2_status_ready_v1"]["proven_effect_links"]
    updated=build_proof(data,shared.load_graphs(data,args.editor_archive,SPECS),args.ue_source)
    after=updated["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status":"DRY_SOURCE_CONTRACT_CHECKED","written":False,"strict_before":before,
                      "strict_after":after,"delta":after-before,"runtime":"NOT_TESTED","visual":"NOT_TESTED"}))


if __name__=="__main__":main()
