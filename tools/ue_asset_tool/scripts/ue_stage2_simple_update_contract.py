#!/usr/bin/env python3
"""Certify two small shared UE5.1.1 Niagara particle-update graph rules.

This is a source-behavior contract, not SOLUM execution or visual parity.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COLOR = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Color/Color.Color@00000000000000000000000000000000"
SCALE = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Size/ScaleMeshSize.ScaleMeshSize@00000000000000000000000000000000"
GRAPHS = {COLOR: ("ebe7cbb204126f8a69872ea28aafb84e2faaf80f3ea68ed81424150e6293efbb", 14),
          SCALE: ("d78dc3c570def27debad80859fea29057449ca21fef4a254126f1b068b8a675c", 8)}
OP_HASH = "eaabfe94ad32ff777205d065521c4a3ad3b9a505a6d2e703ffecff4d1d5ea974"
GET_HASH = "57e8931ca932caaffcddee8721ea28cf6db88fa94174f420b514a72163661cd9"
TRANSLATOR_HASH = "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da"


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_source_graphs(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    if sha_file(archive_path) != worklist["source_archive_sha256"]:
        raise ValueError("UPDATE_GRAPH_ARCHIVE_IDENTITY_CHANGED")
    targets = {}
    for item, (expected_hash, nodes) in GRAPHS.items():
        row = worklist["items"][item]
        if (row["source_graph"]["graph_sha256"] != expected_hash or
                row["source_graph"]["node_count"] != nodes or
                row["source_graph"]["function_dependency_count"] != 0):
            raise ValueError("UPDATE_GRAPH_WORKLIST_CHANGED:" + item)
        targets["export/" + row["source_graph_file"]] = (item, expected_hash, row["key"])
    found = {}
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name not in targets:
                continue
            item, digest, key = targets[member.name]
            raw = archive.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("UPDATE_GRAPH_SHA_CHANGED:" + item)
            graph = json.loads(raw)
            if graph["script_path"] + "@" + graph["requested_version"] != key:
                raise ValueError("UPDATE_GRAPH_VERSION_CHANGED:" + item)
            found[item] = graph
    if set(found) != set(GRAPHS):
        raise ValueError("UPDATE_GRAPH_MISSING")
    return found


def read_compiled_pin_ids(data, archive_path):
    if sha_file(archive_path) != data["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("UPDATE_PIN_ARCHIVE_IDENTITY_CHANGED")
    wanted = {data["stage2_active_dependency_worklist"]["items"][item]["key"]: item
              for item in GRAPHS}
    found = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        with gzip.GzipFile(fileobj=archive.extractfile("stage2/selected_graph_pins.jsonl.gz")) as stream:
            for line in stream:
                row = json.loads(line)
                if row["graph_key"] in wanted:
                    found[wanted[row["graph_key"]]] = row
    if set(found) != set(GRAPHS):
        raise ValueError("UPDATE_SELECTED_PIN_GRAPH_MISSING")
    return found


def props(node):
    return {row["name"]: row["value_ue_text"]
            for row in node["native_properties"]["properties"]}


def pin(nodes, key, name, links, default=None):
    node_index = int(key.split(":", 1)[0])
    value = next((row for row in nodes[node_index]["pins"] if row["key"] == key), None)
    if (value is None or value["name"] != name or
            sorted(value["linked_pin_keys"]) != sorted(links) or
            (default is not None and value["default_value"] != default)):
        raise ValueError("UPDATE_PIN_CHANGED:" + key)
    return value


def verify_defaults(graph, compiled_pins, expected):
    original = graph["nodes"][2]
    current = compiled_pins["nodes"][2]
    if original["guid"] != current["guid"]:
        raise ValueError("UPDATE_MAP_GET_NODE_ID_CHANGED")
    original_guids = {row["guid"] for row in original["pins"]}
    selected_guids = {row["guid"] for row in current["pins"]}
    if original_guids != selected_guids:
        raise ValueError("UPDATE_SOURCE_TO_SELECTED_PINS_CHANGED")
    selected = {row["persistent_guid"]: row for row in current["pins"]}
    serialized = props(original).get("PinOutputToPinDefaultPersistentId", "")
    mapping = dict(re.findall(r"\(([A-F0-9]{32}), ([A-F0-9]{32})\)", serialized))
    for output, (default, linked) in expected.items():
        source = next((row for row in current["pins"] if row["name"] == output), None)
        if source is None or mapping.get(source["persistent_guid"]) not in selected:
            raise ValueError("UPDATE_DEFAULT_ASSOCIATION_MISSING:" + output)
        fallback = selected[mapping[source["persistent_guid"]]]
        if fallback["default_value"] != default or fallback["linked_pin_keys"] != linked:
            raise ValueError("UPDATE_DEFAULT_ASSOCIATION_CHANGED:" + output)


def verify_scale(graph, selected, op_source, get_source):
    nodes = graph["nodes"]
    if len(nodes) != 8 or [nodes[i]["class"] for i in (0, 2, 3, 4, 5, 7)] != [
            "NiagaraNodeOutput", "NiagaraNodeParameterMapGet", "NiagaraNodeParameterMapSet",
            "NiagaraNodeOp", "NiagaraNodeParameterMapGet", "NiagaraNodeOp"]:
        raise ValueError("SCALE_MESH_TOPOLOGY_CHANGED")
    verify_defaults(graph, selected, {
        "Module.Initial Mesh Scale": ("0.000,0.000,0.000", ["5:1"]),
        "Module.Scale Factor": ("1.000000,1.000000,1.000000", []),
        "Transient.MeshScaleFactor": ("1.000000,1.000000,1.000000", []),
    })
    for index in (4, 7):
        if props(nodes[index]).get("OpName") != "Numeric::Mul":
            raise ValueError("SCALE_MESH_MULTIPLY_CHANGED")
    for key, name, links in (
            ("2:1", "Module.Initial Mesh Scale", ["4:0"]),
            ("2:3", "Module.Scale Factor", ["7:0"]),
            ("2:4", "Transient.MeshScaleFactor", ["7:1"]),
            ("7:2", "Result", ["4:1", "3:3"]),
            ("4:2", "Result", ["3:2"]),
            ("3:2", "Particles.Scale", ["4:2"]),
            ("3:3", "Transient.MeshScaleFactor", ["7:2"]),
            ("0:0", "OutputMap", ["3:1"])):
        pin(nodes, key, name, links)
    if sha_file(op_source) != OP_HASH or sha_file(get_source) != GET_HASH:
        raise ValueError("SCALE_MESH_UE_SOURCE_CHANGED")
    if "GetDefaultPin(UEdGraphPin* OutputPin)" not in get_source.read_text():
        raise ValueError("SCALE_MESH_UE_DEFAULT_RULE_CHANGED")


def verify_color(graph, selected, op_source, get_source, translator_source):
    nodes = graph["nodes"]
    if len(nodes) != 14 or nodes[6]["class"] != "NiagaraNodeConvert" or \
            nodes[7]["class"] != "NiagaraNodeConvert":
        raise ValueError("COLOR_UPDATE_TOPOLOGY_CHANGED")
    verify_defaults(graph, selected, {
        "Module.Color": ("(R=1.000000,G=1.000000,B=1.000000,A=1.000000)", []),
        "Module.Scale Color": ("1.000000,1.000000,1.000000", []),
        "Module.Scale Alpha": ("1", []),
        "Emitter.AlphaScale": ("1.000000", []),
    })
    for index in (4, 5, 11):
        if props(nodes[index]).get("OpName") != "Numeric::Mul":
            raise ValueError("COLOR_UPDATE_MULTIPLY_CHANGED")
    for key, name, links in (
            ("2:1", "Module.Color", ["7:1"]),
            ("2:3", "Module.Scale Color", ["9:0"]),
            ("2:4", "Module.Scale Alpha", ["8:0"]),
            ("2:6", "Emitter.AlphaScale", ["12:0"]),
            ("4:2", "Result", ["6:0"]),
            ("5:2", "Result", ["11:0"]),
            ("11:2", "Result", ["6:2"]),
            ("6:1", "Output0", ["3:2"]),
            ("3:2", "Particles.Color", ["6:1"]),
            ("0:0", "OutputMap", ["3:1"])):
        pin(nodes, key, name, links)
    split = props(nodes[7]).get("Connections", "")
    join = props(nodes[6]).get("Connections", "")
    if (any('SourcePath=("' + channel + '")' not in split for channel in "RGBA") or
            any('DestinationPath=("' + channel + '")' not in join for channel in "RGBA")):
        raise ValueError("COLOR_UPDATE_RGBA_MAPPING_CHANGED")
    if (sha_file(op_source) != OP_HASH or sha_file(get_source) != GET_HASH or
            sha_file(translator_source) != TRANSLATOR_HASH):
        raise ValueError("COLOR_UPDATE_UE_SOURCE_CHANGED")
    if "void FHlslNiagaraTranslator::Convert(" not in translator_source.read_text():
        raise ValueError("COLOR_UPDATE_UE_CONVERT_RULE_CHANGED")


def scale_contract():
    return {
        "inputs": "Parameter map: Module.Initial Mesh Scale, Module.Scale Factor, Transient.MeshScaleFactor, Particles.Initial.Scale fallback",
        "defaults_overrides": "Initial Mesh Scale falls back to Particles.Initial.Scale (that get defaults zero); Scale Factor and transient factor default (1,1,1)",
        "branch": "MapGet uses prior map value when present, otherwise linked/default value; no explicit branch node",
        "ordering": "factor=Module.Scale Factor*prior Transient.MeshScaleFactor; write transient=factor, Particles.Scale=Initial Mesh Scale*factor",
        "time": "Invoked at caller's particle-update stage; no own clock or across-frame cache",
        "units": "Dimensionless per-component scale factors",
        "space": "Particle scale, caller owns mesh/local/world transform",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "Writes transient factor for later modules in same parameter map; no independent persistent state",
        "outputs": "Particles.Scale and Transient.MeshScaleFactor",
        "side_effects": "Only two parameter-map writes, no event or spawn",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Caller supplies map values and invocation; selected pin/default association is exact",
    }


def color_contract():
    return {
        "inputs": "Parameter map: Module.Color RGBA, Module.Scale Color RGB, Module.Scale Alpha, Emitter.AlphaScale",
        "defaults_overrides": "Color defaults white; Scale Color=(1,1,1); Scale Alpha=1; Emitter.AlphaScale=1 unless overridden",
        "branch": "MapGet value-or-default only; no explicit static or runtime branch",
        "ordering": "RGB=Module.Color.rgb*ScaleColor.rgb; A=Module.Color.a*ScaleAlpha*Emitter.AlphaScale; write Particles.Color",
        "time": "Invoked in caller particle stage; no own clock/history",
        "units": "Linear color components and dimensionless multipliers; downstream material interpretation separate",
        "space": "NOT_APPLICABLE: color has no geometric space",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "Overwrites Particles.Color in current parameter map, not a multiply of prior particle color",
        "outputs": "Particles.Color RGBA",
        "side_effects": "One parameter-map color write, no event or spawn",
        "resource_binding": "NOT_APPLICABLE: no DI/texture inside this module; renderer/material remain separate",
        "typed_external_inputs": "Caller map supplies four values; exact source/default pins and RGBA swizzle checked",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--supplement", required=True, type=Path)
    parser.add_argument("--op-source", required=True, type=Path)
    parser.add_argument("--get-source", required=True, type=Path)
    parser.add_argument("--translator-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("UPDATE_UE_COMMIT_CHANGED")
    graphs = read_source_graphs(data, args.archive)
    selected = read_compiled_pin_ids(data, args.supplement)
    verify_scale(graphs[SCALE], selected[SCALE], args.op_source, args.get_source)
    verify_color(graphs[COLOR], selected[COLOR], args.op_source,
                 args.get_source, args.translator_source)
    for item, rule in ((SCALE, scale_contract()), (COLOR, color_contract())):
        publish_version_proof(
            data, item, VERSION, rule,
            ["UE_EDITOR_GRAPH:" + GRAPHS[item][0] + ":" +
             data["stage2_active_dependency_worklist"]["items"][item]["source_graph_file"],
             "UE5.1.1:NiagaraEditorCommon.cpp:250-275:sha256=" + OP_HASH,
             "UE5.1.1:NiagaraNodeParameterMapGet.cpp:269-319:sha256=" + GET_HASH,
             "UE5.1.1:NiagaraHlslTranslator.cpp:8789-8889:sha256=" + TRANSLATOR_HASH],
            ["ue_stage2_simple_update_contract.py:source_pins_defaults_and_negative_mutations"],
            "ue_stage2_simple_update_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)


if __name__ == "__main__":
    main()
