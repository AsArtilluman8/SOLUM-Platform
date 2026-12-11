#!/usr/bin/env python3
"""Pinned UE5.1.1 legacy Drag and MeshRotationForce rules; no runtime or ledger writes."""
import argparse
import json
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
import ue_stage2_force_accumulation_contract as force
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

VERSION = shared.VERSION
COMMIT = force.COMMIT
DRAG = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Forces/Drag.Drag@3EF414394BE86DF7248FD08FBE3F0BE3"
ROTATION = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Orientation/V2/MeshRotationForce.MeshRotationForce@00000000000000000000000000000000"
QUAT = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/MultiplyVectorWithQuaternion.MultiplyVectorWithQuaternion@00000000000000000000000000000000"
SPECS = {
    DRAG: ("ef93e5d84ce28c0ef80ccf42b91b91df5e3cd25e9b21f560c4aaefb82a00443a", 15, 0, False),
    ROTATION: ("9c198dbbf99e9eef8d499776abfd995fc94d5e8f38fd914b9e26856b599332fc", 22, 4, False),
}
CHILDREN = (QUAT, shared.TRANSFORM_VECTOR)


def typed_pin(nodes, index, name, typename):
    pin = next(p for p in nodes[index]["pins"] if p["name"] == name)
    props = {p["name"]: p["value_ue_text"] for p in pin["type"]["properties"]}
    if not props.get("PinSubCategoryObject", "").endswith("." + typename + "'"):
        raise ValueError("FORCE_SIBLING_PIN_TYPE_CHANGED:" + name)


def verify_graph(key, graph):
    if key not in SPECS or graph["script_path"] + "@" + graph["requested_version"] != key.split("::", 1)[1]:
        raise ValueError("FORCE_SIBLING_GRAPH_VERSION_CHANGED")
    nodes = graph["nodes"]
    if len(nodes) != SPECS[key][1]:
        raise ValueError("FORCE_SIBLING_GRAPH_SIZE_CHANGED")
    if key == DRAG:
        for index, name in ((4, "Numeric::Add"), (9, "Numeric::Add"), (14, "Numeric::Mul")):
            force.op(nodes, index, name)
        force.switch(nodes, 5, "Use Linear Drag", "()", 2)
        force.switch(nodes, 6, "Use Rotational Drag", "()", 2)
        links = [(0,"OutputMap",["8:1"]),(1,"Input",["13:0"]),
                 (13,"InputPin",["1:0"]),(2,"Source",["13:1"]),
                 (2,"Module.Drag",["4:0"]),(2,"Transient.PhysicsDrag",["4:1","5:1"]),
                 (4,"A",["2:1"]),(4,"B",["2:3"]),
                 (5,"NiagaraFloat if true",["4:2"]),(5,"NiagaraFloat if false",["2:3"]),
                 (3,"Source",["13:1"]),(3,"Transient.PhysicsDrag",["5:2"]),
                 (10,"InputPin",["3:1"]),(7,"Source",["10:1"]),
                 (7,"Module.Rotational Drag",["14:0"]),(7,"Transient.PhysicsRotationalDrag",["9:1","6:1"]),
                 (14,"A",["7:1"]),(9,"A",["14:2"]),(9,"B",["7:2"]),
                 (6,"NiagaraFloat if true",["9:2"]),(6,"NiagaraFloat if false",["7:2"]),
                 (8,"Source",["10:1"]),(8,"Transient.PhysicsRotationalDrag",["6:2"])]
        defaults = [(14,"B","100.000000")]
        types = [(2,"Module.Drag","NiagaraFloat"),(2,"Transient.PhysicsDrag","NiagaraFloat"),
                 (7,"Module.Rotational Drag","NiagaraFloat"),(7,"Transient.PhysicsRotationalDrag","NiagaraFloat")]
    else:
        for index, name in ((8,"Numeric::Mul"),(9,"Numeric::Add"),(10,"Numeric::Mul"),(18,"Numeric::Mul")):
            force.op(nodes, index, name)
        enum = '(SwitchType=Enum,Enum=/Script/Engine.UserDefinedEnum\'"/Niagara/Enums/ENiagaraMeshTransforms.ENiagaraMeshTransforms"\')'
        force.switch(nodes,14,"Coordinate Space",enum,4)
        for index, path, version in ((11,QUAT,"00000000000000000000000000000000"),
                                     (12,shared.TRANSFORM_VECTOR,"E2FA8534416015E3F1F21E9E9155CE60"),
                                     (15,shared.TRANSFORM_VECTOR,"E2FA8534416015E3F1F21E9E9155CE60"),
                                     (17,shared.TRANSFORM_VECTOR,"E2FA8534416015E3F1F21E9E9155CE60")):
            props = shared.properties(nodes[index])
            script = path.split("::",1)[1].split("@",1)[0]
            if (nodes[index]["class"] != "NiagaraNodeFunctionCall" or
                    props.get("FunctionScript") != "/Script/Niagara.NiagaraScript'" + script + "'" or
                    props.get("SelectedScriptVersion") != version):
                raise ValueError("FORCE_SIBLING_CHILD_VERSION_CHANGED")
        links = [(0,"OutputMap",["21:1"]),(1,"Input",["5:0"]),(5,"InputPin",["1:0"]),
                 (2,"Source",["5:1"]),(2,"Module.Lever Radius (cm)",["10:0"]),
                 (2,"Module.Rotation",["18:1"]),(2,"Particles.MeshOrientation",["20:0"]),
                 (13,"InputPin",["5:1"]),(7,"InputPin",["13:1"]),
                 (6,"Source",["7:1"]),(6,"Transient.PhysicsRotationalForce",["9:0"]),
                 (4,"Source",["7:1"]),(4,"Transient.PhysicsRotationalForce",["9:2"]),
                 (10,"A",["2:1"]),(8,"A",["10:2"]),(8,"B",["10:2"]),
                 (18,"A",["8:2"]),(18,"B",["2:3"]),(16,"InputPin",["18:2"]),
                 (19,"InputPin",["13:1"]),(20,"InputPin",["2:5"]),
                 (11,"Vector",["12:5"]),(11,"Quaternion",["20:1"]),
                 (14,"Vector if Simulation",["12:5"]),(14,"Vector if World",["15:5"]),
                 (14,"Vector if Local",["17:5"]),(14,"Vector if Mesh",["11:2"]),
                 (9,"A",["6:1"]),(9,"B",["14:4"]),(21,"Source",["4:0"])]
        # Quaternion child has two pins named Vector. shared.pin intentionally
        # resolves the first/input; its output is checked by the switch edge.
        defaults = [(10,"B","0.010000"),(21,"Particles.RotationalVelocityEnabled","true")]
        for index, space in ((12,"Simulation"),(15,"World"),(17,"Local")):
            links += [(index,"InputMap",["19:1"]),(index,"InVector",["16:1"])]
            defaults += [(index,"Source Space",space),(index,"Destination Space","Simulation"),
                         (index,"Apply Scale","false")]
        types = [(2,"Module.Lever Radius (cm)","NiagaraFloat"),(2,"Module.Rotation","Vector3f"),
                 (2,"Particles.MeshOrientation","Quat4f"),(6,"Transient.PhysicsRotationalForce","Vector3f"),
                 (21,"Particles.RotationalVelocityEnabled","NiagaraBool")]
    for index,name,sources in links:
        shared.pin(nodes,index,name,sources)
    for index,name,value in defaults:
        shared.pin(nodes,index,name,[],value)
    for index,name,typename in types:
        typed_pin(nodes,index,name,typename)


def contract(data, key, graph):
    mapped, digest = shared.parameter_map_defaults(data,graph,(2,7) if key == DRAG else (2,6))
    expected = ({"Module.Drag":("1.000000",[]),"Transient.PhysicsDrag":("0.000000",[]),
                 "Module.Rotational Drag":("1.000000",[]),"Transient.PhysicsRotationalDrag":("0.000000",[])}
                if key == DRAG else
                {"Module.Lever Radius (cm)":("100.000000",[]),"Module.Rotation":("0.000,0.000,0.000",[]),
                 "Particles.MeshOrientation":("0.000,0.000,0.000,1.000",[]),
                 "Transient.PhysicsRotationalForce":("0.000,0.000,0.000",[])})
    if mapped != expected:
        raise ValueError("FORCE_SIBLING_MAP_DEFAULT_CHANGED:" + repr(mapped))
    if key == DRAG:
        rule = shared.pure_contract(
            "InputMap; Module.Drag/Rotational Drag and incoming transient accumulators float; caller Use Linear Drag/Use Rotational Drag static bool selectors",
            "PersistentGuid joined module drags1 and incoming accumulators0; caller overrides retained; rotational literal100",
            "Each true selector adds contribution, false preserves its incoming accumulator. No BF2366 final0.01 or IgnoreMass write exists in this15-node version",
            "Lout=UseLinear?(L+Drag):L; Rout=UseRotational?(R+100*RotationalDrag):R; map writes linear then rotational",
            "Source rotational scale100, no timestep, normalization or clamp",
            "Transient.PhysicsDrag,Transient.PhysicsRotationalDrag and OutputMap")
    else:
        rule = shared.pure_contract(
            "InputMap; LeverRadius_cm float; Rotation float3; MeshOrientation quat4f; incoming PhysicsRotationalForce float3; Coordinate Space static enum",
            "PersistentGuid joined Lever100cm,Rotation0,MeshOrientation(0,0,0,1),Force0; caller overrides retained; cm factor0.01; bool outputtrue",
            "Simulation/World/Local choose their corresponding proven TransformVectorE2FA toSimulation ApplyScalefalse; Mesh rotates the Simulation transform result by MeshOrientation via proven quaternion child",
            "r=LeverRadius_cm*0.01; torque=r*r*Rotation; add selected transformed/mesh-rotated torque to incomingForce; write RotationalVelocityEnabled=true AFTER force map write",
            "Radius converts cm→m then SQUARED. Rotation input is float3 force-like coefficient, not orientation quaternion; no dt, normalization or position integration",
            "Transient.PhysicsRotationalForce float3,Particles.RotationalVelocityEnabled staticbooltrue and OutputMap")
        rule["space"] = "Explicit source enum PIN LABEL branches; no inferred ordinal. Child TransformVector uses source no-scale matrices/w0 without translation; Mesh branch uses supplied orientation quaternion, not actor transform"
    rule.update(time="At caller module invocation; no own clock or integration",state="Incoming transient map accumulator is read before writes; resets/lifetime owned by caller",
                side_effects="Declared parameter-map writes only; no particle birth/death or runtime rendering proof",
                resource_binding="Exact source graph and PersistentGuid defaults plus typed source operators; no DI/resource lookup",
                typed_external_inputs="Caller module aliases/overrides/static selectors, current accumulator, quaternion and source matrices remain required; defaults do not replace valid caller values")
    return rule,digest


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != set(SPECS):
        raise ValueError("FORCE_SIBLING_SOURCE_IDENTITY_CHANGED")
    force.verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in CHILDREN:
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            raise ValueError("FORCE_SIBLING_CHILD_NOT_PROVEN:" + key)
    for key in SPECS:
        expected = sorted(items[c]["control"]["id"] for c in CHILDREN) if key == ROTATION else []
        if sorted(items[key]["control"]["outgoing_graph_edges"]) != expected:
            raise ValueError("FORCE_SIBLING_DEPENDENCY_CHANGED")
        summary = items[key]["source_graph"]
        if (summary["graph_sha256"],summary["node_count"],summary["function_dependency_count"],bool(summary["custom_hlsl_nodes"])) != SPECS[key]:
            raise ValueError("FORCE_SIBLING_GRAPH_IDENTITY_CHANGED")
        verify_graph(key,graphs[key])
        rule,digest = contract(data,key,graphs[key])
        refs = ["UE_EDITOR_GRAPH:"+SPECS[key][0],"CURRENT_PIN_MAP_SHA256:"+digest]
        refs += ["UE5.1.1:"+name+":source_sha256="+shared.SOURCE[name][1] for name in force.SOURCE_NAMES]
        if key == ROTATION:
            refs += ["CHILD_VERSION_PROOF:"+items[c]["control"]["version_proofs"][VERSION]["id"] for c in CHILDREN]
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            publish_version_proof(data,key,VERSION,rule,refs,
                                  ["tools/ue_asset_tool/tests/test_ue_stage2_force_siblings_contract.py"],
                                  "ue_stage2_force_siblings_contract_v1")
    return derive(data)


def drag_reference(linear, rotational, drag, rotational_drag, use_linear, use_rotational):
    return (linear + drag if use_linear else linear,
            rotational + 100*rotational_drag if use_rotational else rotational)


def rotation_scale_reference(radius_cm, rotation):
    return tuple((radius_cm*0.01)**2 * x for x in rotation)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements",type=Path,required=True)
    parser.add_argument("--editor-archive",type=Path,required=True)
    parser.add_argument("--ue-source",type=Path,required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data,shared.load_graphs(data,args.editor_archive,SPECS),args.ue_source)
    after = updated["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status":"DRY_SOURCE_CONTRACT_CHECKED","written":False,"strict_before":before,
                      "strict_after":after,"delta":after-before,"runtime":"NOT_TESTED","visual":"NOT_TESTED"}))


if __name__ == "__main__":
    main()
