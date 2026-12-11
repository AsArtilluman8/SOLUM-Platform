#!/usr/bin/env python3
"""Exact UE5.1.1 SystemChangeState child rule from the saved Editor graph.

This is one nested source rule, not SystemState or original UE5.0 parity.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_stage2_emitter_change_state_contract import sha_file, verify_enum_source
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


ITEM = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/System/"
        "SystemChangeState.SystemChangeState@00000000000000000000000000000000")
VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
GRAPH_HASH = "b8bb6180c74351ae403f50bf68dbfb34c3a31ae883e61bf61d6d085327b0a155"


def source_graph(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][ITEM]
    graph_info = row["source_graph"]
    if (graph_info["graph_sha256"] != GRAPH_HASH or
            graph_info["node_count"] != 10 or
            graph_info["function_dependency_count"] != 0 or
            sha_file(archive_path) != worklist["source_archive_sha256"]):
        raise ValueError("SYSTEM_CHANGE_STATE_GRAPH_IDENTITY_CHANGED")
    target = "export/" + row["source_graph_file"]
    body = None
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                if not member.isfile():
                    raise ValueError("SYSTEM_CHANGE_STATE_GRAPH_NOT_FILE")
                body = archive.extractfile(member).read()
                break
    if body is None or hashlib.sha256(body).hexdigest() != GRAPH_HASH:
        raise ValueError("SYSTEM_CHANGE_STATE_GRAPH_HASH_MISMATCH")
    graph = json.loads(body)
    if (graph.get("status") != "OK" or
            graph.get("script_path") + "@" + graph.get("requested_version") != row["key"]):
        raise ValueError("SYSTEM_CHANGE_STATE_GRAPH_VERSION_MISMATCH")
    return graph


def verify_graph_rule(graph):
    nodes = graph["nodes"]
    pins = {pin["key"]: (node, pin) for node in nodes
            for pin in node.get("pins", [])}
    if len(nodes) != 10 or len(pins) != sum(len(n.get("pins", [])) for n in nodes):
        raise ValueError("SYSTEM_CHANGE_STATE_GRAPH_TOPOLOGY_CHANGED")

    def pin(key, name, links=(), default=None):
        node, value = pins[key]
        if (value["name"] != name or
                sorted(value.get("linked_pin_keys", [])) != sorted(links) or
                (default is not None and value.get("default_value") != default)):
            raise ValueError("SYSTEM_CHANGE_STATE_PIN_CHANGED:" + key)
        return node

    for key, name, links, default in (
            ("2:1", "System.ExecutionState", ("3:3",), None),
            ("2:2", "None", (), "Active"),
            ("2:3", "System.ExecutionStateSource", ("3:4", "9:0"), None),
            ("2:5", "None", (), "Scalability"),
            ("8:0", "A", ("6:0",), None),
            ("8:1", "B", ("9:2",), "true"),
            ("9:0", "A", ("2:3",), None),
            ("9:1", "B", ("7:0",), None),
            ("3:0", "Condition", ("8:2",), None),
            ("3:1", "ENiagaraExecutionState if True", ("5:0",), None),
            ("3:2", "ENiagaraExecutionStateSource if True", ("7:0",), None),
            ("3:3", "ENiagaraExecutionState if False", ("2:1",), None),
            ("3:4", "ENiagaraExecutionStateSource if False", ("2:3",), None),
            ("1:2", "System.ExecutionState", ("3:5",), None),
            ("1:3", "System.ExecutionStateSource", ("3:6",), None),
            ("0:0", "OutputMap", ("1:1",), None)):
        pin(key, name, links, default)
    if (pin("3:0", "Condition", ("8:2",))["class"] != "NiagaraNodeIf" or
            pins["1:2"][0]["class"] != "NiagaraNodeParameterMapSet"):
        raise ValueError("SYSTEM_CHANGE_STATE_NODE_CLASS_CHANGED")
    for key, operator in (("8:2", "Boolean::LogicAnd"),
                          ("9:2", "Numeric::CmpLE")):
        node = pins[key][0]
        values = {p["name"]: p.get("value_ue_text") for p in
                  node.get("native_properties", {}).get("properties", [])}
        if node["class"] != "NiagaraNodeOp" or values.get("OpName") != operator:
            raise ValueError("SYSTEM_CHANGE_STATE_OP_CHANGED:" + key)
    for key, name in (("4:0", "InputMap"), ("5:0", "NewState"),
                      ("6:0", "Condition"), ("7:0", "NewStateSource")):
        node = pins[key][0]
        values = [p.get("value_ue_text", "") for p in
                  node.get("native_properties", {}).get("properties", [])
                  if p.get("name") == "Input"]
        if (node["class"] != "NiagaraNodeInput" or len(values) != 1 or
                not re.search(r'Name="' + name + r'"', values[0])):
            raise ValueError("SYSTEM_CHANGE_STATE_INPUT_CHANGED:" + name)


def evaluate(current_state, current_source, new_state, new_source, condition):
    return ((new_state, new_source) if condition and current_source <= new_source
            else (current_state, current_source))


def verify_vectors():
    cases = [
        (("Active", 0, "Inactive", 2, False), ("Active", 0)),
        (("Active", 0, "Inactive", 2, True), ("Inactive", 2)),
        (("Complete", 0, "Active", 3, True), ("Active", 3)),
        (("Disabled", 2, "Active", 3, True), ("Active", 3)),
        (("Inactive", 2, "Complete", 0, True), ("Inactive", 2)),
        (("Inactive", 1, "Complete", 1, True), ("Complete", 1)),
    ]
    for values, expected in cases:
        if evaluate(*values) != expected:
            raise ValueError("SYSTEM_CHANGE_STATE_VECTOR_MISMATCH")
    return len(cases)


def contract():
    return {
        "inputs": "System.ExecutionState and ExecutionStateSource from parameter map; caller NewState, NewStateSource, Condition",
        "defaults_overrides": "MapGet defaults Active and Scalability only when fields absent; required caller inputs override no implicit values",
        "branch": "Condition && CurrentSource<=NewStateSource; unlike EmitterChangeState, no Complete/Disabled guard",
        "ordering": "Read current map and caller values, compare source precedence, select entire state/source pair, write both System fields",
        "time": "Single invocation, no own timer; SystemState scheduling is separate",
        "units": "bool and UE enum ordinal, no metric units",
        "space": "NOT_APPLICABLE: no geometric coordinates",
        "rng": "NOT_APPLICABLE: no RNG node or dependency in exact 10-node graph",
        "state": "Current pair retained on false branch, else replaced by caller pair including Complete/Disabled",
        "outputs": "Updated or retained System.ExecutionState and ExecutionStateSource",
        "side_effects": "Writes only those two parameter-map fields; no direct particle spawn",
        "resource_binding": "NOT_APPLICABLE: no resource or DI dependency",
        "typed_external_inputs": "Required caller bool and ENiagaraExecutionState/ENiagaraExecutionStateSource enums; map pair with stated defaults",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--ue-types", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("SYSTEM_CHANGE_STATE_UE_SOURCE_COMMIT_MISMATCH")
    verify_graph_rule(source_graph(data, args.archive))
    verify_enum_source(args.ue_types)
    verify_vectors()
    publish_version_proof(
        data, ITEM, VERSION, contract(),
        ["saved_export_graph_sha256:" + GRAPH_HASH,
         "UE5.1.1_NiagaraTypes_h_sha256:ff3239b62bb61118d4f5efa3a1f1f7de94c7bf2265fc56ac29b9a7deee834373"],
        ["ue_stage2_system_change_state_contract.py:graph+vectors+negative_topology"],
        "ue_stage2_system_change_state_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)


if __name__ == "__main__":
    main()
