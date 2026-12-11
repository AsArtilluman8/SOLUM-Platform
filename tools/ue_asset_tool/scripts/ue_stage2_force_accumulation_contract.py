#!/usr/bin/env python3
"""Exact UE5.1.1 GravityForce/Drag source contracts; no runtime execution."""
import argparse
import json
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

VERSION = shared.VERSION
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
GRAVITY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Forces/GravityForce.GravityForce@00000000000000000000000000000000"
DRAG = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Forces/Drag.Drag@BF2366D140C8DB01D13487A0592564EE"
SPECS = {
    GRAVITY: ("68a2a59549a6c24b90efbeb2563f1ae2244787905f78a34000a0c8d22869a558", 13, 1, False),
    DRAG: ("346fde4684c1abbc88c6175b31cc9890fe859212b87e1358eedb90304cad1f95", 20, 0, False),
}
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp",
                "NiagaraNodeParameterMapGet.cpp", "NiagaraNodeStaticSwitch.cpp", "NiagaraTypes.h")


def verify_source(directory):
    for name in SOURCE_NAMES:
        relative, digest = shared.SOURCE[name]
        if shared.sha_file(directory / relative) != digest:
            raise ValueError("FORCE_SOURCE_CHANGED:" + name)
    ops = (directory / shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    if any(value not in ops for value in ('TEXT("{0} + {1}")', 'TEXT("{0} * {1}")')):
        raise ValueError("FORCE_ARITHMETIC_SOURCE_CHANGED")


def op(nodes, index, name):
    if nodes[index]["class"] != "NiagaraNodeOp" or shared.properties(nodes[index]).get("OpName") != name:
        raise ValueError("FORCE_OPERATOR_CHANGED:" + str(index))


def switch(nodes, index, name, type_data, count):
    props = shared.properties(nodes[index])
    if (nodes[index]["class"] != "NiagaraNodeStaticSwitch" or
            props.get("InputParameterName") != name or props.get("SwitchTypeData") != type_data or
            props.get("NumOptionsPerVariable") != str(count)):
        raise ValueError("FORCE_SWITCH_CHANGED:" + str(index))


def verify_graph(key, graph):
    nodes = graph["nodes"]
    if len(nodes) != SPECS[key][1]:
        raise ValueError("FORCE_GRAPH_SIZE_CHANGED")
    if key == GRAVITY:
        op(nodes, 4, "Numeric::Add")
        op(nodes, 7, "Numeric::Mul")
        enum = '(SwitchType=Enum,Enum=/Script/CoreUObject.Enum\'"/Script/Niagara.ENiagaraCoordinateSpace"\')'
        for i in (8, 11):
            switch(nodes, i, "Coordinate Space", enum, 3)
        for i in (10, 12):
            switch(nodes, i, "Coordinate Space", '(SwitchConstant="Emitter.LocalSpace")', 2)
        props = shared.properties(nodes[5])
        if (nodes[5]["class"] != "NiagaraNodeFunctionCall" or
                props.get("FunctionScript") != "/Script/Niagara.NiagaraScript'/Niagara/Functions/Localspace/TransformVector.TransformVector'" or
                props.get("SelectedScriptVersion") != "E2FA8534416015E3F1F21E9E9155CE60"):
            raise ValueError("FORCE_TRANSFORM_VERSION_CHANGED")
        links = [(0,"OutputMap",["3:1"]),(1,"Input",["2:0","6:0","9:0"]),
                 (2,"Source",["1:0"]),(2,"Module.Gravity",["7:0"]),(2,"Particles.Mass",["7:1"]),
                 (3,"Source",["6:1"]),(3,"Transient.PhysicsForce",["4:2"]),
                 (4,"A",["9:1"]),(4,"B",["8:3"]),(5,"InputMap",["6:1"]),
                 (5,"InVector",["7:2"]),(5,"Source Space",["11:3"]),
                 (6,"InputPin",["1:0"]),(7,"A",["2:2"]),(7,"B",["2:3"]),
                 (8,"Vector if Simulation",["5:5"]),(8,"Vector if World",["12:2"]),
                 (8,"Vector if Local",["10:2"]),(9,"Source",["1:0"]),
                 (9,"Transient.PhysicsForce",["4:0"]),
                 (10,"Vector if true",["7:2"]),(10,"Vector if false",["5:5"]),
                 (12,"Vector if true",["5:5"]),(12,"Vector if false",["7:2"])]
        defaults = [(5,"Destination Space","Simulation"),(5,"Apply Scale","false"),
                    (11,"ENiagaraCoordinateSpace if Simulation","Simulation"),
                    (11,"ENiagaraCoordinateSpace if World","World"),
                    (11,"ENiagaraCoordinateSpace if Local","Local")]
    elif key == DRAG:
        for i, name in ((4,"Numeric::Add"),(9,"Numeric::Add"),(14,"Numeric::Mul"),(15,"Numeric::Mul")):
            op(nodes, i, name)
        switch(nodes, 5, "Use Linear Drag", "()", 2)
        switch(nodes, 6, "Use Rotational Drag", "()", 2)
        links = [(0,"OutputMap",["17:1"]),(1,"Input",["13:0"]),(13,"InputPin",["1:0"]),
                 (2,"Source",["13:1"]),(2,"Module.Drag",["4:0"]),
                 (2,"Transient.PhysicsDrag",["4:1","5:1"]),
                 (3,"Source",["13:1"]),(3,"Transient.PhysicsDrag",["5:2"]),
                 (4,"A",["2:1"]),(4,"B",["2:3"]),
                 (5,"NiagaraFloat if true",["4:2"]),(5,"NiagaraFloat if false",["2:3"]),
                 (10,"InputPin",["3:1"]),(7,"Source",["10:1"]),
                 (7,"Module.Rotational Drag",["14:0"]),(7,"Transient.PhysicsRotationalDrag",["9:1","6:1"]),
                 (14,"A",["7:1"]),(9,"A",["14:2"]),(9,"B",["7:2"]),
                 (6,"NiagaraFloat if true",["9:2"]),(6,"NiagaraFloat if false",["7:2"]),
                 (15,"A",["6:2"]),(8,"Source",["10:1"]),
                 (8,"Transient.PhysicsRotationalDrag",["15:2"]),
                 (18,"InputPin",["8:1"]),(19,"Source",["18:1"]),
                 (19,"Module.Ignore Mass",["17:2"]),(17,"Source",["18:1"]),
                 (17,"Transient.DragIgnoreMass",["19:1"])]
        defaults = [(14,"B","100.000000"),(15,"B","0.010000")]
    else:
        raise ValueError("FORCE_ITEM_UNKNOWN")
    for index, name, sources in links:
        shared.pin(nodes, index, name, sources)
    for index, name, value in defaults:
        shared.pin(nodes, index, name, [], value)
    typed_outputs = ((2,"Module.Gravity","Vector3f"),(2,"Particles.Mass","NiagaraFloat"),
                     (9,"Transient.PhysicsForce","Vector3f"),(3,"Transient.PhysicsForce","Vector3f")) if key == GRAVITY else (
                     (2,"Module.Drag","NiagaraFloat"),(2,"Transient.PhysicsDrag","NiagaraFloat"),
                     (7,"Module.Rotational Drag","NiagaraFloat"),(7,"Transient.PhysicsRotationalDrag","NiagaraFloat"),
                     (19,"Module.Ignore Mass","NiagaraBool"),(17,"Transient.DragIgnoreMass","NiagaraBool"))
    for index,name,expected_type in typed_outputs:
        value = next(p for p in nodes[index]["pins"] if p["name"] == name)
        typed = {p["name"]:p["value_ue_text"] for p in value["type"].get("properties", [])}
        if expected_type not in typed.get("PinSubCategoryObject", ""):
            raise ValueError("FORCE_PIN_TYPE_CHANGED:" + name)
    # Source map values remain vectors/floats/bools, never NiagaraPosition.
    for node in nodes:
        for pin in node["pins"]:
            typed = {p["name"]:p["value_ue_text"] for p in pin["type"].get("properties", [])}
            if "NiagaraPosition" in typed.get("PinSubCategoryObject", ""):
                raise ValueError("FORCE_POSITION_TYPE_CHANGED")


def contract(data, key, graph):
    indices = (2,9) if key == GRAVITY else (2,7,19)
    mapped, digest = shared.parameter_map_defaults(data, graph, indices)
    expected = ({"Module.Gravity":("0.000,0.000,-980.000000",[]), "Particles.Mass":("1.000000",[]),
                 "Transient.PhysicsForce":("0.000,0.000,0.000",[])} if key == GRAVITY else
                {"Module.Drag":("1.000000",[]), "Transient.PhysicsDrag":("0.000000",[]),
                 "Module.Rotational Drag":("1.000000",[]), "Transient.PhysicsRotationalDrag":("0.000000",[]),
                 "Module.Ignore Mass":("true",[])})
    if mapped != expected:
        raise ValueError("FORCE_MAP_DEFAULT_CHANGED:" + repr(mapped))
    if key == GRAVITY:
        rule = shared.pure_contract(
            "InputMap; Module.Gravity float3, Particles.Mass float; Transient.PhysicsForce float3; caller Coordinate Space enum and compile Emitter.LocalSpace",
            "PersistentGuid joined Gravity=(0,0,-980), Mass=1, existingForce=0; caller overrides retained; child DestinationSimulation, ApplyScalefalse",
            "Coordinate Simulation selects transformed result (same-space child bypass); World chooses transformed only when LocalSpace=true; Local chooses raw only when LocalSpace=true",
            "g=Gravity*Mass; transformed=TransformVectorE2FA(g,selected Coordinate Space,Simulation,false); Fout=Fin+selected raw/transformed g. No dt, mass clamp or normalization",
            "Gravity acceleration times mass contributes force; caller coordinate units retained",
            "Transient.PhysicsForce float3 and OutputMap")
        rule["space"] = "Exact Simulation/World/Local branches; proven E2FA child uses supplied NoScale matrices with w=0, no translation"
    else:
        rule = shared.pure_contract(
            "InputMap; Module.Drag/Rotational Drag float; existing PhysicsDrag/PhysicsRotationalDrag float; IgnoreMass bool; caller two static use switches",
            "PersistentGuid joined Drag1,RotationalDrag1,existing linear/rotational0,IgnoreMasstrue; caller overrides retained; literals100 and0.01 retained",
            "UseLinear true adds Module.Drag, false preserves incoming linear; UseRotational true selects incoming+100*Module.RotationalDrag, false selects incoming; BOTH rotational branches then multiply0.01",
            "Lout=UseLinear?(L+Drag):L; Rout=(UseRotational?(R+100*RotationalDrag):R)*0.01; sequential map writes linear→rotational→IgnoreMass",
            "Linear drag caller units; rotational scale100 before addition then0.01 after selection, NOT R+RotationalDrag; no dt",
            "Transient.PhysicsDrag,Transient.PhysicsRotationalDrag,Transient.DragIgnoreMass and OutputMap")
    rule.update(time="At module invocation in caller stage; no own clock or integration", state="Incoming transient accumulator values read in declared map order; producer/reset/lifetime remain caller requirements", side_effects="Only declared transient parameter-map writes; no spawn,event,velocity/position integration", resource_binding="No DI or resource; exact graph/map defaults and existing child proof", typed_external_inputs="Actual caller values, module alias/override and static selectors remain required; source rule is not runtime execution or host binding proof")
    return rule, digest


def build_proof(data, graphs, source_dir):
    data = derive(data)
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != set(SPECS):
        raise ValueError("FORCE_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    child = items[shared.TRANSFORM_VECTOR]
    if not version_rule_proven(child["control"]["version_proofs"][VERSION]):
        raise ValueError("FORCE_CHILD_NOT_PROVEN")
    for key in SPECS:
        expected = [child["control"]["id"]] if key == GRAVITY else []
        if items[key]["control"]["outgoing_graph_edges"] != expected:
            raise ValueError("FORCE_DEPENDENCY_CHANGED")
        verify_graph(key, graphs[key])
        rule, digest = contract(data, key, graphs[key])
        refs = ["UE_EDITOR_GRAPH:" + SPECS[key][0], "CURRENT_PIN_MAP_SHA256:" + digest]
        refs += ["UE5.1.1:"+name+":source_sha256="+shared.SOURCE[name][1] for name in SOURCE_NAMES]
        if key == GRAVITY:
            refs.append("CHILD_VERSION_PROOF:"+child["control"]["version_proofs"][VERSION]["id"])
        publish_version_proof(data,key,VERSION,rule,refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_force_accumulation_contract.py"],
                              "ue_stage2_force_accumulation_contract_v1")
    return derive(data)


def drag_reference(linear, rotational, drag, rotational_drag, use_linear, use_rotational):
    """Formula fixture, not a UE runtime trace; retain false-branch scaling."""
    return (linear + drag if use_linear else linear,
            (rotational + 100 * rotational_drag if use_rotational else rotational) * 0.01)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True, help="Pinned Engine/Plugins/FX/Niagara directory")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.requirements.read_bytes()
    data = json.loads(raw)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, shared.load_graphs(data,args.editor_archive,SPECS),args.ue_source)
    after = updated["stage2_status_ready_v1"]["proven_effect_links"]
    if args.write:
        write_atomic(args.requirements,raw,updated)
    print(json.dumps({"status":"SOURCE_CONTRACT_CHECKED", "written":args.write,
                      "strict_before":before,"strict_after":after,"delta":after-before,
                      "runtime":"NOT_TESTED","visual":"NOT_TESTED"}))


if __name__ == "__main__":
    main()
