#!/usr/bin/env python3
"""Exact UE5.1.1 HueShift source contract; no runtime or UE5.0 parity claim."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile

from ue_stage2_easy_vector_contract import (
    SOURCE, properties, pin, sha_file, verify_arithmetic_source)
from ue_stage2_status_ready import (
    derive, print_status, publish_version_proof, version_rule_proven, write_atomic)

VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
KEY = "/Niagara/Functions/LinearColor/HueShiftLinearColor.HueShiftLinearColor@00000000000000000000000000000000"
HUE = "NESTED_GRAPH_FUNCTION_VERSION::" + KEY
INLINE = "INLINE_CUSTOM_HLSL::" + KEY + ":366B1AD040C99F8344C8A4925D588860"
DISCONNECTED = "INLINE_CUSTOM_HLSL::" + KEY + ":6BB997D8471FE9341A8F0F85675C5742"
GRAPH_SHA = "806915822b54c73c34a557d817f3a13863ed1aaa5047357ab72a793777c6c1df"
CODE_SHA = "6ca9553272b3be5b72ec45842b1bd7f9d214cca3f5eda44255cd9db2b8e9c4ae"
MATRIX_SHA = "395b06fc68bce19b174f723d99338ae01700e66c9927a013f470ebdfe38167d3"
COEFFICIENTS = (
    ((.299, .701, .168), (.587, -.587, .330), (.114, -.114, -.497)),
    ((.299, -.299, -.328), (.587, .413, .035), (.114, -.114, .292)),
    ((.299, -.300, 1.25), (.587, -.588, -1.05), (.114, .886, -.203)))


def admit_graph(raw):
    if hashlib.sha256(raw).hexdigest() != GRAPH_SHA:
        raise ValueError("HUE_GRAPH_CONTENT_CHANGED")
    graph = json.loads(raw)
    if (graph["status"] != "OK" or graph["script_path"] + "@" + graph["requested_version"] != KEY or
            graph["engine_version"] != "5.1.1-23901901+++UE5+Release-5.1" or
            graph["resolved_version"] != "BE05C76B4C182A505F8661B63795ED2D"):
        raise ValueError("HUE_GRAPH_VERSION_CHANGED")
    return graph


def load_graph(data, archive_path, cache_dir=None):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][HUE]
    if (row["source_graph"]["graph_sha256"] != GRAPH_SHA or
            row["source_graph"]["node_count"] != 16):
        raise ValueError("HUE_WORKLIST_CHANGED")
    if cache_dir:
        cached = Path(cache_dir) / (GRAPH_SHA + ".json")
        if cached.is_file():
            return admit_graph(cached.read_bytes())
    if sha_file(archive_path) != worklist["source_archive_sha256"]:
        raise ValueError("HUE_ARCHIVE_IDENTITY_CHANGED")
    target = "export/" + row["source_graph_file"]
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                return admit_graph(archive.extractfile(member).read())
    raise ValueError("HUE_GRAPH_MISSING")


def output_reachable(graph):
    """Follow input producers only, never downstream consumers or editor rows."""
    nodes = graph["nodes"]
    pending = [0]
    found = set()
    while pending:
        index = pending.pop()
        if index in found:
            continue
        found.add(index)
        for entry in nodes[index]["pins"]:
            if entry["direction"] == "INPUT":
                pending.extend(int(key.split(":")[0]) for key in entry["linked_pin_keys"])
    return found


def verify_graph(graph):
    nodes = graph["nodes"]
    expected_classes = ["NiagaraNodeOutput", "NiagaraNodeInput", "NiagaraNodeCustomHlsl",
                        "NiagaraNodeInput", "NiagaraNodeInput", "NiagaraNodeConvert",
                        "NiagaraNodeConvert", "NiagaraNodeCustomHlsl", "NiagaraNodeConvert",
                        "NiagaraNodeConvert", "NiagaraNodeOp", "NiagaraNodeOp", "NiagaraNodeOp",
                        "NiagaraNodeReroute", "NiagaraNodeReroute", "NiagaraNodeInput"]
    if [node["class"] for node in nodes] != expected_classes:
        raise ValueError("HUE_TOPOLOGY_CHANGED")
    for index, name, links, default in (
            (0, "NewOutput", ["2:4"], None), (1, "Input", ["13:0"], None),
            (2, "InputColor", ["13:1"], None), (2, "h", ["14:1"], None),
            (2, "s", ["10:2"], None), (2, "v", ["11:2"], None),
            (2, "OutputColor", ["0:0"], None), (3, "Input", ["10:0"], None),
            (4, "Input", ["11:0"], None), (10, "A", ["3:0"], None),
            (10, "B", [], ""), (10, "Result", ["2:2"], None),
            (11, "A", ["4:0"], None), (11, "B", [], ""),
            (11, "Result", ["2:3"], None), (12, "A", ["15:0"], None),
            (12, "B", [], "360.000000"), (12, "Result", ["14:0"], None),
            (13, "InputPin", ["1:0"], None), (13, "OutputPin", ["2:0"], None),
            (14, "InputPin", ["12:2"], None), (14, "OutputPin", ["2:1"], None),
            (15, "Input", ["12:0"], None), (7, "Matrix1", ["9:1"], None),
            (7, "Matrix2", ["8:1"], None), (7, "OutMatrix", [], None)):
        pin(nodes, index, name, links, default)
    for index, variable, data in ((1, "LinearColor", "0,0,128,63,"*3 + "0,0,128,63"),
                                  (3, "Saturation", "0,0,128,63"),
                                  (4, "Value", "0,0,128,63"), (15, "Hue", "0,0,0,0")):
        if f'VarData=({data}),Name="{variable}"' not in properties(nodes[index])["Input"]:
            raise ValueError("HUE_INPUT_DEFAULT_CHANGED:" + variable)
    for index, op in ((10, "Numeric::Max"), (11, "Numeric::Max"), (12, "Numeric::Mul")):
        if properties(nodes[index]).get("OpName") != op:
            raise ValueError("HUE_OPERATOR_CHANGED")
    for index, digest in ((2, CODE_SHA), (7, MATRIX_SHA)):
        props = properties(nodes[index])
        if hashlib.sha256(props["CustomHlsl"].encode()).hexdigest() != digest:
            raise ValueError("HUE_INLINE_CHANGED:" + str(index))
        if props["AbsoluteIncludeFilePaths"] or props["VirtualIncludeFilePaths"]:
            raise ValueError("HUE_INLINE_INCLUDE_CHANGED")
        if "bSupportsCPU=True,bSupportsGPU=True" not in props["Signature"]:
            raise ValueError("HUE_INLINE_SIGNATURE_CHANGED")
    if output_reachable(graph) != {0, 1, 2, 3, 4, 10, 11, 12, 13, 14, 15}:
        raise ValueError("HUE_OUTPUT_REACHABILITY_CHANGED")


def verify_source(source_dir):
    verify_arithmetic_source(source_dir)
    for name in ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp", "NiagaraTypes.h",
                 "EdGraphSchema_Niagara.cpp", "NiagaraEditorUtilities.cpp",
                 "INiagaraEditorTypeUtilities.h", "NiagaraEditorModule.cpp"):
        relative, expected = SOURCE[name]
        if sha_file(source_dir / relative) != expected:
            raise ValueError("HUE_SOURCE_CHANGED:" + name)
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    if "HandleCustomHlslNode(CustomFunctionHlsl" not in translator:
        raise ValueError("HUE_TRANSLATOR_PATH_CHANGED")


def contract(inline=False):
    return {
        "inputs": "Inline: LinearColor RGBA, h degrees, s/v floats" if inline else
                  "LinearColor RGBA, Hue normalized turns, Saturation and Value floats",
        "defaults_overrides": "Inline pins linked; caller supplied" if inline else
                  "Required caller parameters; stored RGBA=(1,1,1,1),Hue=0,Saturation=Value=1. Blank Max.B is typed float0 via schema reset, not autogenerated1",
        "branch": "No conditional branch; no HSV conversion or output clamp",
        "ordering": "c=v*s*cos(h*3.1415927/180),t=v*s*sin(h*3.1415927/180); RGB exact coefficient rows " + str(COEFFICIENTS) if inline else
                    "h=Hue*360;s=max(Saturation,0);v=max(Value,0);invoke inline366B; preserve alpha",
        "time": "Pure invocation; no clock/history",
        "units": "Inline h degrees; graph Hue normalized turns; no modulo/fract",
        "space": "LinearColor components; no gamma conversion or spatial transform",
        "rng": "NOT_APPLICABLE: no RNG", "state": "NOT_APPLICABLE: no persistent state",
        "outputs": "RGBA: RGB channel i=sum_j (a_ij*v+b_ij*c+d_ij*t)*input_j; alpha=input.a; exact rounded coefficients retained, not generic HSV algorithm",
        "side_effects": "NOT_APPLICABLE: no map writes or events; authored matrix inline6BB output is disconnected and contributes no output",
        "resource_binding": "NOT_APPLICABLE: no DI/resources/includes; matrix nodes5-9 not output reachable",
        "typed_external_inputs": "Caller-bound color/Hue/Saturation/Value; pure source rule only, caller stage/binding/execution and UE5.0 boundary not promoted",
    }


def apply(data, graph, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("HUE_COMMIT_CHANGED")
    verify_graph(graph)
    verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key, digest in ((INLINE, CODE_SHA), (DISCONNECTED, MATRIX_SHA)):
        if items[key]["code_sha256"] != digest or items[key]["source_graph_sha256"] != GRAPH_SHA:
            raise ValueError("HUE_INLINE_WORKLIST_CHANGED")
    refs = ["UE_EDITOR_GRAPH:" + GRAPH_SHA + ":" + items[HUE]["source_graph_file"]]
    refs += ["UE5.1.1:" + name + ":sha256=" + SOURCE[name][1] for name in
             ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp", "EdGraphSchema_Niagara.cpp",
              "NiagaraEditorUtilities.cpp", "NiagaraTypes.h")]
    for key, rule in ((INLINE, contract(True)), (HUE, contract())):
        if version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            continue
        publish_version_proof(data, key, VERSION, rule,
                              refs + ["UE_EDITOR_INLINE_HLSL:sha256=" + CODE_SHA],
                              ["test_ue_stage2_hue_contract.py:exact_source_negative_mutations"],
                              "ue_stage2_hue_contract_v1")
    # No classification mutation here. Inventory currently over-approximates6BB;
    # it must not earn required-link progress from an unexecuted matrix recipe.
    return data


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    graph = load_graph(data, args.archive, os.environ.get("SOLUM_STAGE2_RAW_GRAPH_CACHE"))
    data = derive(apply(data, graph, args.source_dir))
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)
    print("HUE: UE5.1.1 graph + active inline only; disconnected6BB verified but NOT promoted; UE5.0/runtime NOT_TESTED")


if __name__ == "__main__":
    main()
