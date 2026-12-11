#!/usr/bin/env python3
"""Verify one versioned Niagara simulation-origin rule, not caller motion."""

import argparse
import hashlib
import json
from pathlib import Path
import tarfile

from ue_stage2_emitter_change_state_contract import sha_file
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


ITEM = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/"
        "SimulationPosition.SimulationPosition@5E5C52F54019F23C552181AA77342473")
VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
GRAPH_HASH = "82bd4d883f7450dc1425076bdbf0ab0d383a56bc51e99119e9225215031ad5de"
SWITCH_SOURCE_HASH = "cb8bd6a53b040e4db0a619714044a63db83f4f423c37aaf14af89115110601eb"


def source_graph(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][ITEM]
    if (row["source_graph"]["graph_sha256"] != GRAPH_HASH or
            row["source_graph"]["node_count"] != 3 or
            row["source_graph"]["function_dependency_count"] != 0 or
            sha_file(archive_path) != worklist["source_archive_sha256"]):
        raise ValueError("SIMULATION_POSITION_SOURCE_IDENTITY_CHANGED")
    target = "export/" + row["source_graph_file"]
    body = None
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                if not member.isfile():
                    raise ValueError("SIMULATION_POSITION_GRAPH_NOT_FILE")
                body = archive.extractfile(member).read()
                break
    if body is None or hashlib.sha256(body).hexdigest() != GRAPH_HASH:
        raise ValueError("SIMULATION_POSITION_GRAPH_HASH_MISMATCH")
    graph = json.loads(body)
    if (graph.get("status") != "OK" or
            graph.get("script_path") + "@" + graph.get("requested_version") != row["key"]):
        raise ValueError("SIMULATION_POSITION_GRAPH_VERSION_MISMATCH")
    return graph


def verify_graph_rule(graph, switch_source_path):
    nodes = graph["nodes"]
    pins = {pin["key"]: (node, pin) for node in nodes
            for pin in node.get("pins", [])}
    if len(nodes) != 3 or len(pins) != sum(len(n.get("pins", [])) for n in nodes):
        raise ValueError("SIMULATION_POSITION_GRAPH_TOPOLOGY_CHANGED")

    def pin(key, name, links=(), default=None):
        node, value = pins[key]
        if (value["name"] != name or
                sorted(value.get("linked_pin_keys", [])) != sorted(links) or
                (default is not None and value.get("default_value") != default)):
            raise ValueError("SIMULATION_POSITION_PIN_CHANGED:" + key)
        return node

    pin("0:0", "SimulationPosition", ("1:2",))
    pin("1:0", "NiagaraPosition if true", (), "0.000,0.000,0.000")
    pin("1:1", "NiagaraPosition if false", ("2:0",))
    pin("1:2", "NiagaraPosition", ("0:0",))
    pin("2:0", "Input", ("1:1",))
    if (pins["0:0"][0]["class"] != "NiagaraNodeOutput" or
            pins["1:0"][0]["class"] != "NiagaraNodeStaticSwitch" or
            pins["2:0"][0]["class"] != "NiagaraNodeInput"):
        raise ValueError("SIMULATION_POSITION_NODE_CLASS_CHANGED")
    input_properties = {p["name"]: p.get("value_ue_text", "") for p in
                        pins["2:0"][0].get("native_properties", {}).get("properties", [])}
    switch_properties = {p["name"]: p.get("value_ue_text", "") for p in
                         pins["1:0"][0].get("native_properties", {}).get("properties", [])}
    if ('Name="Engine.Owner.Position"' not in input_properties.get("Input", "") or
            'SwitchConstant="Emitter.LocalSpace"' not in switch_properties.get("SwitchTypeData", "") or
            switch_properties.get("NumOptionsPerVariable") != "2"):
        raise ValueError("SIMULATION_POSITION_OWNER_BINDING_CHANGED")
    if sha_file(switch_source_path) != SWITCH_SOURCE_HASH:
        raise ValueError("SIMULATION_POSITION_PINNED_SWITCH_SOURCE_CHANGED")
    source = switch_source_path.read_text()
    if ('OptionValues = { 1, 0 };' not in source or
            'Suffix =  TEXT("true");' not in source or
            'UEdGraphPin* InputPin = InputPins[VarIdx + i];' not in source):
        raise ValueError("SIMULATION_POSITION_STATIC_SWITCH_SEMANTICS_CHANGED")


def contract():
    return {
        "inputs": "Compiler static bool Emitter.LocalSpace plus Engine.Owner.Position NiagaraPosition",
        "defaults_overrides": "True branch authored 0,0,0; false branch reads Engine.Owner.Position; caller/emitter owns bool and owner position",
        "branch": "UE bool static-switch true→local origin; false→Engine.Owner.Position",
        "ordering": "Resolve Emitter.LocalSpace at compile/static-selection, compile only selected input pin, output SimulationPosition",
        "time": "Static mode per compiled emitter; Engine.Owner.Position is current owner-position input at evaluation time",
        "units": "NiagaraPosition UE units; no implicit cm/m conversion in this function",
        "space": "Local emitter→simulation origin zero; world emitter→current owner position, not world-space particle transform by itself",
        "rng": "NOT_APPLICABLE: no RNG node or dependency",
        "state": "NOT_APPLICABLE: no own persistent state; branch comes from emitter local-space property",
        "outputs": "One NiagaraPosition SimulationPosition",
        "side_effects": "NOT_APPLICABLE: pure output, no parameter-map write",
        "resource_binding": "NOT_APPLICABLE: no DI/resource dependency",
        "typed_external_inputs": "Emitter.LocalSpace is per-emitter static bool from saved simulation_properties.bLocalSpace; Engine.Owner.Position is owner NiagaraPosition supplied by runtime; exact host position remains dynamic",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--switch-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("SIMULATION_POSITION_UE_SOURCE_COMMIT_MISMATCH")
    verify_graph_rule(source_graph(data, args.archive), args.switch_source)
    publish_version_proof(
        data, ITEM, VERSION, contract(),
        ["UE_EDITOR_GRAPH:" + GRAPH_HASH + ":" +
         data["stage2_active_dependency_worklist"]["items"][ITEM]["source_graph_file"],
         "UE5.1.1:NiagaraNodeStaticSwitch.cpp:96-150,542-580:sha256=" + SWITCH_SOURCE_HASH,
         "effects[].emitters[].simulation_properties.bLocalSpace:editor_saved"],
        ["ue_stage2_simulation_position_contract.py:exact_pins_and_negative_test"],
        "ue_stage2_simulation_position_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)


if __name__ == "__main__":
    main()
