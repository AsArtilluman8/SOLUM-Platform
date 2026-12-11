#!/usr/bin/env python3
"""ColorFromCurve graph wrapper only; native sampler/binding remain children."""
import argparse
import json
from pathlib import Path

from ue_stage2_easy_vector_contract import VERSION, load_graphs, parameter_map_defaults, pin, properties, pure_contract
from ue_stage2_status_ready import derive, publish_version_proof, write_atomic

KEY = "GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve@" + "0" * 32
SHA = "27a25a6d081d0e5dd4952f694946cb9ff264945b6e0f06b6992951e6537a2b78"
SPECS = {KEY: (SHA, 10, 1, False)}


def verify_graph(data, graph):
    nodes = graph["nodes"]
    if len(nodes) != 10 or nodes[5]["class"] != "NiagaraNodeUsageSelector":
        raise ValueError("COLOR_CURVE_STRUCTURE_CHANGED")
    signature = properties(nodes[3])
    if signature.get("FunctionScript") != "None" or 'Name="SampleColorCurve"' not in signature.get("Signature", ""):
        raise ValueError("COLOR_CURVE_NATIVE_SIGNATURE_CHANGED")
    if "/Script/Niagara.NiagaraDataInterfaceColorCurve'" not in properties(nodes[4]).get("DataInterface", ""):
        raise ValueError("COLOR_CURVE_DEFAULT_DI_TYPE_CHANGED")
    for index, name, links in (
        (0,"Value",["3:2"]), (1,"Input",["2:0"]),
        (2,"Module.ColorCurve",["3:0"]), (2,"Module.CurveIndex",["3:1"]),
        (3,"ColorCurve",["2:1"]), (3,"X",["2:2"]),
        (4,"Input",["2:3"]),
        (5,"float if Particle",["7:1"]), (5,"float if Emitter",["6:1"]),
        (5,"float if System",["8:1"]), (5,"float",["2:5"]),
        (6,"Emitter.NormalizedLoopAge",["5:1"]),
        (7,"Particles.NormalizedAge",["5:0"]), (8,"Engine.System.Age",["5:2"])):
        pin(nodes,index,name,links)
    if 'Name="Begin Defaults"' not in properties(nodes[9]).get("Input", ""):
        raise ValueError("COLOR_CURVE_DEFAULT_CONTEXT_CHANGED")
    defaults, map_sha = parameter_map_defaults(data,graph,(2,6,7,8))
    if defaults != {"Module.ColorCurve":("",["4:0"]), "Module.CurveIndex":("0.000",["5:3"]),
                    "Emitter.NormalizedLoopAge":("0.000000",[]), "Particles.NormalizedAge":("0.000000",[]),
                    "Engine.System.Age":("0.000000",[])}:
        raise ValueError("COLOR_CURVE_TYPED_DEFAULTS_CHANGED")
    return map_sha


def build(data, graph):
    map_sha = verify_graph(data,graph)
    rule = pure_contract("ParameterMap Module.ColorCurve typed DI and Module.CurveIndex float",
        "Current map values override defaults; typed DefaultCurve DI fallback; CurveIndex fallback from Begin Defaults usage selector, not universal normalized lifetime",
        "Particle -> Particles.NormalizedAge; Emitter -> Emitter.NormalizedLoopAge; System -> Engine.System.Age; explicit CurveIndex overrides selector",
        "SampleColorCurve(receiver, CurveIndex) returns RGBA directly; no scale multiplication, clamp, premultiply or color-space conversion in this wrapper",
        "Particle/emitter normalized ages versus system seconds; RGBA linear-color typed output",
        "Value FLinearColor")
    rule["resource_binding"] = "Exact graph DI default/type/pins; actual per-owner compiled DI receiver/native sampling remains an independent required child"
    rule["pin_map_sha256"] = map_sha
    publish_version_proof(data,KEY,VERSION,rule,["UE_EDITOR_GRAPH_SHA256:"+SHA,"CURRENT_PIN_MAP_SHA256:"+map_sha],
        ["tools/ue_asset_tool/tests/test_ue_stage2_color_curve_contract.py"],"ue_stage2_color_curve_contract_v1")
    return derive(data)


def main():
    p=argparse.ArgumentParser(__doc__)
    p.add_argument("--requirements",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--write",action="store_true")
    a=p.parse_args(); raw=a.requirements.read_bytes(); data=json.loads(raw)
    before=data["stage2_status_ready_v1"]["proven_effect_links"]
    result=build(data,load_graphs(data,a.archive,SPECS)[KEY])
    if a.write:write_atomic(a.requirements,raw,result)
    print(json.dumps({"before":before,"after":result["stage2_status_ready_v1"]["proven_effect_links"],"written":a.write}))


if __name__ == "__main__":main()
