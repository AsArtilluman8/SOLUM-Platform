#!/usr/bin/env python3
"""Certify the shared UE5.1.1 EmitterChangeState graph rule for Stage 2.2.

This proves one exact source-version function contract used by the EmitterState
bundle. It does not prove EmitterState callsite selection, UE5.0 behavior, or
SOLUM runtime parity. The saved original Editor graph is read, never re-exported.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_stage2_status_ready import (derive, print_status, publish_version_proof,
                                    write_atomic)


ITEM = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Emitter/"
        "EmitterChangeState.EmitterChangeState@00000000000000000000000000000000")
VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
UE_TYPES_HASH = "ff3239b62bb61118d4f5efa3a1f1f7de94c7bf2265fc56ac29b9a7deee834373"
GRAPH_HASH = "5fdcb690faaf84d81d82b7d984afe0061608f1121379fcabd9cf662ead91da66"


def sha_file(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def source_graph(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][ITEM]
    if (row["source_graph"]["graph_sha256"] != GRAPH_HASH or
            row["source_graph"]["function_dependency_count"] != 0 or
            row["source_graph"]["node_count"] != 14 or
            sha_file(archive_path) != worklist["source_archive_sha256"]):
        raise ValueError("EMITTER_CHANGE_STATE_SOURCE_IDENTITY_MISMATCH")
    target = "export/" + row["source_graph_file"]
    body = None
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                if not member.isfile():
                    raise ValueError("EMITTER_CHANGE_STATE_GRAPH_NOT_FILE")
                body = archive.extractfile(member).read()
                break
    if body is None or hashlib.sha256(body).hexdigest() != GRAPH_HASH:
        raise ValueError("EMITTER_CHANGE_STATE_GRAPH_HASH_MISMATCH")
    graph = json.loads(body)
    if (graph.get("status") != "OK" or
            graph.get("script_path") + "@" + graph.get("requested_version") !=
            row["key"]):
        raise ValueError("EMITTER_CHANGE_STATE_GRAPH_VERSION_MISMATCH")
    return graph


def verify_graph_rule(graph):
    nodes = graph["nodes"]
    pins = {pin["key"]: (node, pin) for node in nodes
            for pin in node.get("pins", [])}
    if len(nodes) != 14 or len(pins) != sum(len(n.get("pins", [])) for n in nodes):
        raise ValueError("EMITTER_CHANGE_STATE_GRAPH_TOPOLOGY_CHANGED")

    def pin(key, name, links=(), default=None):
        node, value = pins[key]
        if (value["name"] != name or
                sorted(value.get("linked_pin_keys", [])) != sorted(links) or
                (default is not None and value.get("default_value") != default)):
            raise ValueError("EMITTER_CHANGE_STATE_PIN_CHANGED:" + key)
        return node

    def op(key, expected):
        node = pins[key][0]
        values = {p["name"]: p.get("value_ue_text")
                  for p in node.get("native_properties", {}).get("properties", [])}
        if node["class"] != "NiagaraNodeOp" or values.get("OpName") != expected:
            raise ValueError("EMITTER_CHANGE_STATE_OPERATOR_CHANGED:" + key)

    pin("2:1", "Emitter.ExecutionState", ("6:3", "3:0", "5:0"))
    pin("2:2", "None", default="Active")
    pin("2:3", "Emitter.ExecutionStateSource", ("6:4", "13:0"))
    pin("2:5", "None", default="Scalability")
    pin("3:0", "A", ("2:1",)); pin("3:1", "B", default="Complete")
    pin("5:0", "A", ("2:1",)); pin("5:1", "B", default="Disabled")
    op("3:2", "Numeric::CmpNEQ"); op("5:2", "Numeric::CmpNEQ")
    pin("4:0", "A", ("3:2",)); pin("4:1", "B", ("5:2",))
    op("4:2", "Boolean::LogicAnd")
    pin("10:0", "A", ("9:0",)); pin("10:1", "B", ("4:2",))
    op("10:2", "Boolean::LogicAnd")
    pin("13:0", "A", ("2:3",)); pin("13:1", "B", ("11:0",))
    op("13:2", "Numeric::CmpLE")
    pin("12:0", "A", ("10:2",)); pin("12:1", "B", ("13:2",))
    op("12:2", "Boolean::LogicAnd")
    node_if = pin("6:0", "Condition", ("12:2",))
    if node_if["class"] != "NiagaraNodeIf":
        raise ValueError("EMITTER_CHANGE_STATE_IF_OWNER_CHANGED")
    for key, name, source in (("6:1", "ENiagaraExecutionState if True", "8:0"),
                              ("6:2", "ENiagaraExecutionStateSource if True", "11:0"),
                              ("6:3", "ENiagaraExecutionState if False", "2:1"),
                              ("6:4", "ENiagaraExecutionStateSource if False", "2:3"),
                              ("1:2", "Emitter.ExecutionState", "6:5"),
                              ("1:3", "Emitter.ExecutionStateSource", "6:6")):
        pin(key, name, (source,))
    if pins["1:2"][0]["class"] != "NiagaraNodeParameterMapSet":
        raise ValueError("EMITTER_CHANGE_STATE_MAP_WRITE_CHANGED")
    for key, name in (("8:0", "NewState"), ("9:0", "Condition"),
                      ("11:0", "NewStateSource")):
        node = pins[key][0]
        input_names = [p.get("value_ue_text", "") for p in
                       node.get("native_properties", {}).get("properties", [])
                       if p.get("name") == "Input"]
        if (node["class"] != "NiagaraNodeInput" or len(input_names) != 1 or
                not re.search(r'Name="' + name + r'"', input_names[0])):
            raise ValueError("EMITTER_CHANGE_STATE_INPUT_CHANGED:" + name)


def verify_enum_source(path):
    if sha_file(path) != UE_TYPES_HASH:
        raise ValueError("EMITTER_CHANGE_STATE_UE_TYPES_HASH_CHANGED")
    source = path.read_text()
    expected = {
        "ENiagaraExecutionStateSource": ["Scalability", "Internal", "Owner",
                                         "InternalCompletion"],
        "ENiagaraExecutionState": ["Active", "Inactive", "InactiveClear",
                                   "Complete", "Disabled"],
    }
    for enum, names in expected.items():
        match = re.search(r"enum class " + enum + r"\s*:\s*uint32\s*\{([^}]+)\}",
                          source, re.S)
        if match is None:
            raise ValueError("EMITTER_CHANGE_STATE_UE_ENUM_MISSING:" + enum)
        body = re.sub(r"//[^\n]*|/\*.*?\*/", "", match.group(1), flags=re.S)
        actual = [part.split()[0] for part in body.split(",") if part.strip()]
        if actual[:len(names)] != names:
            raise ValueError("EMITTER_CHANGE_STATE_UE_ENUM_ORDER_CHANGED:" + enum)


def evaluate(current_state, current_source, new_state, new_source, condition):
    if (condition and current_state not in {"Complete", "Disabled"}
            and current_source <= new_source):
        return new_state, new_source
    return current_state, current_source


def verify_vectors():
    states = {"Active": 0, "Inactive": 1, "InactiveClear": 2,
              "Complete": 3, "Disabled": 4}
    source = {"Scalability": 0, "Internal": 1, "Owner": 2,
              "InternalCompletion": 3}
    cases = [
        ("Active", "Scalability", "Inactive", "Owner", False,
         ("Active", "Scalability")),
        ("Active", "Scalability", "Inactive", "Owner", True,
         ("Inactive", "Owner")),
        ("Complete", "Scalability", "Active", "InternalCompletion", True,
         ("Complete", "Scalability")),
        ("Disabled", "Owner", "Active", "InternalCompletion", True,
         ("Disabled", "Owner")),
        ("Inactive", "Owner", "Complete", "Scalability", True,
         ("Inactive", "Owner")),
        ("Inactive", "Internal", "Complete", "Internal", True,
         ("Complete", "Internal")),
    ]
    for old_state, old_source, new_state, new_source, cond, expected in cases:
        actual = evaluate(old_state, source[old_source], new_state,
                          source[new_source], cond)
        result = (actual[0], next(name for name, value in source.items()
                                  if value == actual[1]))
        if result != expected or old_state not in states or new_state not in states:
            raise ValueError("EMITTER_CHANGE_STATE_SOURCE_VECTOR_MISMATCH")
    return len(cases)


def contract():
    return {
        "inputs": {"current_state": "ENiagaraExecutionState from parameter map",
                   "current_source": "ENiagaraExecutionStateSource from parameter map",
                   "new_state": "required NiagaraNodeInput enum",
                   "new_source": "required NiagaraNodeInput enum",
                   "condition": "required NiagaraNodeInput bool"},
        "defaults_overrides": "MapGet defaults Active and Scalability only when absent; "
                              "NewState/NewStateSource/Condition are caller inputs; "
                              "outer EmitterState callsite values are separate requirements",
        "branch": "Condition && CurrentState!=Complete && CurrentState!=Disabled "
                  "&& CurrentSource<=NewStateSource",
        "ordering": "Read current map; evaluate comparisons/AND; select new or old pair "
                    "together; then write Emitter.ExecutionState and ExecutionStateSource",
        "time": "Single invocation, no own timer; parent EmitterState scheduling unresolved",
        "units": "bool and UE enum ordinal, no metric units",
        "space": "NOT_APPLICABLE: no geometric coordinates",
        "rng": "NOT_APPLICABLE: no RNG node or dependency in exact 14-node graph",
        "state": "Current pair is retained if branch false, else replaced by new pair",
        "outputs": "Updated or retained Emitter.ExecutionState and ExecutionStateSource",
        "side_effects": "Writes only those two parameter-map fields; no direct particle spawn",
        "resource_binding": "NOT_APPLICABLE: no resource/DI dependency in exact graph",
        "typed_external_inputs": "Caller must supply new enum pair and bool; current enum pair "
                                 "comes from map with stated defaults",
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
        raise ValueError("EMITTER_CHANGE_STATE_UE_SOURCE_COMMIT_MISMATCH")
    graph = source_graph(data, args.archive)
    verify_graph_rule(graph)
    verify_enum_source(args.ue_types)
    vectors = verify_vectors()
    proof_id = publish_version_proof(
        data, ITEM, VERSION, contract(),
        ["UE_EDITOR_GRAPH:" + GRAPH_HASH + ":" +
         data["stage2_active_dependency_worklist"]["items"][ITEM]["source_graph_file"],
         "UE5.1.1:NiagaraTypes.h:505-528:sha256=" + UE_TYPES_HASH],
        ["ue_stage2_emitter_change_state_contract.py:pin_topology_and_" +
         str(vectors) + "_reference_vectors"],
        "ue_stage2_emitter_change_state_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print("SOURCE_RULE_ID=" + proof_id)
    print("SOURCE_VERSION=" + VERSION)
    print("REFERENCE_VECTORS=" + str(vectors))
    print_status(data)


if __name__ == "__main__":
    main()
