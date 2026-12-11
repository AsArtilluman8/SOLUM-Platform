#!/usr/bin/env python3
"""Source-check Niagara's shared cm/m conversion, without claiming caller space."""

import argparse
import hashlib
import json
from pathlib import Path
import tarfile

from ue_stage2_emitter_change_state_contract import sha_file
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


ITEM = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Math/"
        "CentimeterMeterConversion.CentimeterMeterConversion@00000000000000000000000000000000")
VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
GRAPH_HASH = "eeed123e8a8fb0a4e489b9540656058fe28741c8ff27a868d48c444ec5ae82e2"
OP_SOURCE_HASH = "eaabfe94ad32ff777205d065521c4a3ad3b9a505a6d2e703ffecff4d1d5ea974"


def source_graph(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][ITEM]
    if (row["source_graph"]["graph_sha256"] != GRAPH_HASH or
            row["source_graph"]["node_count"] != 4 or
            row["source_graph"]["function_dependency_count"] != 0 or
            sha_file(archive_path) != worklist["source_archive_sha256"]):
        raise ValueError("UNIT_CONVERSION_SOURCE_IDENTITY_CHANGED")
    target = "export/" + row["source_graph_file"]
    body = None
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                if not member.isfile():
                    raise ValueError("UNIT_CONVERSION_GRAPH_NOT_FILE")
                body = archive.extractfile(member).read()
                break
    if body is None or hashlib.sha256(body).hexdigest() != GRAPH_HASH:
        raise ValueError("UNIT_CONVERSION_GRAPH_HASH_MISMATCH")
    graph = json.loads(body)
    if (graph.get("status") != "OK" or
            graph.get("script_path") + "@" + graph.get("requested_version") != row["key"]):
        raise ValueError("UNIT_CONVERSION_GRAPH_VERSION_MISMATCH")
    return graph


def verify_graph_rule(graph, op_source_path):
    nodes = graph["nodes"]
    pins = {pin["key"]: (node, pin) for node in nodes
            for pin in node.get("pins", [])}
    if len(nodes) != 4 or len(pins) != sum(len(n.get("pins", [])) for n in nodes):
        raise ValueError("UNIT_CONVERSION_GRAPH_TOPOLOGY_CHANGED")

    def pin(key, name, links=(), default=None):
        node, value = pins[key]
        if (value["name"] != name or
                sorted(value.get("linked_pin_keys", [])) != sorted(links) or
                (default is not None and value.get("default_value") != default)):
            raise ValueError("UNIT_CONVERSION_PIN_CHANGED:" + key)
        return node

    pin("3:0", "Input", ("1:0", "2:0"))
    pin("1:0", "A", ("3:0",))
    pin("1:1", "B", (), "0.010000")
    pin("1:2", "Result", ("0:0",))
    pin("2:0", "A", ("3:0",))
    pin("2:1", "B", (), "100.000000")
    pin("2:2", "Result", ("0:1",))
    pin("0:0", "Centimeters to Meters", ("1:2",))
    pin("0:1", "Meters to Centimeters", ("2:2",))
    if (pins["3:0"][0]["class"] != "NiagaraNodeInput" or
            pins["0:0"][0]["class"] != "NiagaraNodeOutput"):
        raise ValueError("UNIT_CONVERSION_NODE_CLASS_CHANGED")
    for key in ("1:2", "2:2"):
        node = pins[key][0]
        values = {p["name"]: p.get("value_ue_text") for p in
                  node.get("native_properties", {}).get("properties", [])}
        if node["class"] != "NiagaraNodeOp" or values.get("OpName") != "Numeric::Mul":
            raise ValueError("UNIT_CONVERSION_OPERATOR_CHANGED:" + key)
    if sha_file(op_source_path) != OP_SOURCE_HASH:
        raise ValueError("UNIT_CONVERSION_PINNED_OPERATOR_SOURCE_CHANGED")
    source = op_source_path.read_text()
    if 'TEXT("{0} * {1}")' not in source or 'Op->BuildName(TEXT("Mul"), CategoryName)' not in source:
        raise ValueError("UNIT_CONVERSION_MULTIPLY_SEMANTICS_CHANGED")


def contract():
    return {
        "inputs": "One numeric Niagara Input; both outputs use the same input",
        "defaults_overrides": "The node's numeric input is caller-bound; Mul B defaults are exact 0.010000 and 100.000000",
        "branch": "NOT_APPLICABLE: both outputs are evaluated directly, no selector",
        "ordering": "Read input once logically; cm→m=input*0.01; m→cm=input*100; outputs independent",
        "time": "Pure invocation; no own timer or history",
        "units": "cm→m and m→cm as named; not an automatic world/simulation-space conversion",
        "space": "NOT_APPLICABLE: numeric unit conversion alone, caller owns coordinate space",
        "rng": "NOT_APPLICABLE: no RNG node/dependency in exact four-node graph",
        "state": "NOT_APPLICABLE: no persistent state",
        "outputs": "Two numeric outputs, Centimeters to Meters and Meters to Centimeters",
        "side_effects": "NOT_APPLICABLE: no parameter-map writes or events",
        "resource_binding": "NOT_APPLICABLE: no DI/resource dependency",
        "typed_external_inputs": "Caller supplies numeric value; source graph and Niagara Numeric::Mul define multiplication",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--op-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("UNIT_CONVERSION_UE_SOURCE_COMMIT_MISMATCH")
    verify_graph_rule(source_graph(data, args.archive), args.op_source)
    publish_version_proof(
        data, ITEM, VERSION, contract(),
        ["UE_EDITOR_GRAPH:" + GRAPH_HASH + ":" +
         data["stage2_active_dependency_worklist"]["items"][ITEM]["source_graph_file"],
         "UE5.1.1:NiagaraEditorCommon.cpp:250-275:sha256=" + OP_SOURCE_HASH],
        ["ue_stage2_unit_conversion_contract.py:exact_pins_and_negative_test"],
        "ue_stage2_unit_conversion_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)


if __name__ == "__main__":
    main()
