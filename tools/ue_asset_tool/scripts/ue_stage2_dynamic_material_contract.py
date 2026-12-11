#!/usr/bin/env python3
"""Exact versioned DynamicMaterialParameters source; renderer bindings separate."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

from ue_stage2_easy_vector_contract import (
    SOURCE, VERSION, load_graphs, parameter_map_defaults, properties,
    pure_contract, sha_file)
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


FAMILY = "/Niagara/Modules/Update/Material/DynamicMaterialParameters.DynamicMaterialParameters"
PREFIX = "GRAPH_FUNCTION_VERSION::" + FAMILY + "@"
E99C = PREFIX + "E99C83F54F75D4DD7A7927BC29AFA84C"
F9DC = PREFIX + "F9DC1C144E4E846368B40E8704D82900"
SPECS = {
    E99C: ("6594ca914d3f3a0318f75a07cfa4ae23ce02933df35b31608f9e8df068801fa5", 50, 0, False),
    F9DC: ("50f86ed23ffc043d65d97788f92720268a5f8ab37895d31c112086d980717e90", 50, 0, False),
}
PROJECTIONS = {
    E99C: "f0d8d047a70d8810318d0280fce6510a33fc88cbc14ac7918ad9e3fe9fd3dcef",
    F9DC: "f86aac495864296e727bd9b787defe182e10b3b3a50a3f8fdd3ff50606227e2b",
}
ATTRIBUTES = tuple("Particles.DynamicMaterialParameter" + (str(i) if i else "")
                   for i in range(4))
CONVERTS = ((4, 5), (15, 16), (28, 29), (40, 41))
MAP_SET = ("Source/NiagaraEditor/Private/NiagaraNodeParameterMapSet.cpp",
           "3783b03250147d885969d95bb60c363390f44890c8dbe2dd4586144bb39d36c3")


def semantic_projection(graph):
    keys = ("Input", "Usage", "InputParameterName", "SwitchTypeData",
            "NumOptionsPerVariable", "OutputVars", "Connections",
            "AutowireMakeType", "AutowireBreakType", "PinOutputToPinDefaultPersistentId",
            "EnabledState", "bIsNodeEnabled")
    return [{"class": node["class"],
             "properties": {key: properties(node)[key] for key in keys
                            if key in properties(node)},
             "pins": [{key: p[key] for key in ("key", "guid", "name", "direction",
                       "default_value", "linked_pin_keys", "type_category")}
                      for p in node["pins"]]} for node in graph["nodes"]]


def verify_convert(node, make):
    """Connections use exported PinId; default associations use PersistentGuid."""
    mapping = {p["guid"].replace("-", "").upper(): p for p in node["pins"]}
    connections = re.findall(
        r'SourcePinId=([A-F0-9]{32}),SourcePath=\("([^"]+)"\),DestinationPinId=([A-F0-9]{32}),DestinationPath=\("([^"]+)"\)',
        properties(node)["Connections"])
    if len(connections) != 4:
        raise ValueError("DYNAMIC_MATERIAL_CONVERSION_LAYOUT_CHANGED")
    seen = set()
    for source, source_path, destination, destination_path in connections:
        src, dst = mapping.get(source), mapping.get(destination)
        if src is None or dst is None or src["direction"] != "INPUT" or dst["direction"] != "OUTPUT":
            raise ValueError("DYNAMIC_MATERIAL_CONVERSION_PIN_ID_CHANGED")
        channel = destination_path if make else source_path
        if (channel not in "XYZW" or len(channel) != 1 or
                (source_path != "Value" if make else destination_path != "Value") or
                (src["name"] != channel or dst["name"] != "Output 1" if make else
                 src["name"] != "Input 1" or dst["name"] != channel)):
            raise ValueError("DYNAMIC_MATERIAL_CONVERSION_CHANNEL_CHANGED")
        seen.add(channel)
    if seen != set("XYZW"):
        raise ValueError("DYNAMIC_MATERIAL_CONVERSION_LAYOUT_CHANGED")


def verify_graph(data, item, graph):
    body = json.dumps(semantic_projection(graph), sort_keys=True,
                      separators=(",", ":")).encode()
    if len(graph["nodes"]) != 50 or hashlib.sha256(body).hexdigest() != PROJECTIONS[item]:
        raise ValueError("DYNAMIC_MATERIAL_GRAPH_SEMANTICS_CHANGED:" + item)
    for split, make in CONVERTS:
        verify_convert(graph["nodes"][split], False)
        verify_convert(graph["nodes"][make], True)
    defaults, map_sha = parameter_map_defaults(data, graph, (2, 25, 26, 38))
    expected = {}
    for index in range(4):
        suffix = str(index) if index else ""
        if index != 1 or item == E99C:
            value = "1.000,1.000,1.000,1.000" if index == 1 else "0.000,0.000,0.000,0.000"
            expected[ATTRIBUTES[index]] = (value, [])
        for channel in range(4):
            expected[f"Module.Param{channel}WriteEnabled{suffix}"] = ("true", [])
            expected[f"Module.Index {index} Param {channel + 1}"] = ("0.000000", [])
    if defaults != expected:
        raise ValueError("DYNAMIC_MATERIAL_TYPED_DEFAULTS_CHANGED")
    return map_sha


def verify_sources(root):
    sources = {name: SOURCE[name] for name in (
        "NiagaraHlslTranslator.cpp", "NiagaraNodeParameterMapGet.cpp",
        "NiagaraNodeStaticSwitch.cpp", "NiagaraNodeIf.cpp")}
    sources["NiagaraNodeParameterMapSet.cpp"] = MAP_SET
    for name, (relative, expected) in sources.items():
        if sha_file(root / relative) != expected:
            raise ValueError("DYNAMIC_MATERIAL_SOURCE_CHANGED:" + name)
    translator = (root / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    setter = (root / MAP_SET[0]).read_text()
    for text in ("Pins[i]->PinId == PinId", "Convert->GetConnections()",
                 "ConditionPropertyPath(SrcPinType, Connection.SourcePath)",
                 'return DestinationDefinition + " = " + SourceDefinition;',
                 "Outputs[0] = Inputs[0].CompilationIndex;"):
        if text not in translator:
            raise ValueError("DYNAMIC_MATERIAL_NATIVE_ASSIGNMENT_RULE_CHANGED")
    if "Translator->ParameterMapSet(this, CompileInputs, Outputs);" not in setter:
        raise ValueError("DYNAMIC_MATERIAL_MAP_SET_ENTRY_CHANGED")
    return sources


def consumer_packet(data):
    """Existing selected-call records, not compiled consumer/execution evidence."""
    versions, usages, choices = Counter(), Counter(), Counter()
    roots = set()
    per_effect = {}
    for effect in data["effects"]:
        local = []
        for stage in effect["stages"]:
            for call in stage.get("module_calls", []):
                if call.get("script_path") != FAMILY:
                    continue
                item = PREFIX + call["selected_version"]
                if item not in SPECS or call["node_enabled"] != "True":
                    raise ValueError("DYNAMIC_MATERIAL_SELECTED_CALL_SCOPE_CHANGED")
                selectors = {}
                for row in call["source_selection"]["static_choices"].values():
                    name = row["parameter"]
                    if name not in {f"Write Parameter Index {i}" for i in range(4)} or name in selectors or row["choice"] not in ("true", "false"):
                        raise ValueError("DYNAMIC_MATERIAL_STATIC_SELECTION_UNRESOLVED")
                    selectors[name] = row["choice"]
                    choices[name + "=" + row["choice"]] += 1
                if len(selectors) != 4:
                    raise ValueError("DYNAMIC_MATERIAL_STATIC_SELECTION_UNRESOLVED")
                versions[call["selected_version"]] += 1
                usages[stage["usage"]] += 1
                roots.add(effect["asset_path"])
                local.append({"stage": stage["script_key"], "node_guid": call["node_guid"],
                              "version": call["selected_version"], "static_indices": selectors})
        if local:
            per_effect[effect["asset_path"]] = local
    if versions != {E99C.removeprefix(PREFIX): 123, F9DC.removeprefix(PREFIX): 10}:
        raise ValueError("DYNAMIC_MATERIAL_SAVED_CALL_COUNTS_CHANGED")
    return {"status": "SAVED_SELECTED_CALL_INVENTORY_NOT_RENDERER_OR_RUNTIME_PROOF",
            "calls": sum(versions.values()), "effects": len(roots),
            "version_counts": dict(versions), "usage_counts": dict(usages),
            "static_choice_counts": dict(choices), "per_effect": per_effect}


def dynamic_material_reference(version, incoming, index_enabled, channel_enabled, values):
    """Host selection fixture. No lazy evaluation, renderer or runtime claim."""
    if (version not in SPECS or len(index_enabled) != 4 or
            len(channel_enabled) != 4 or len(values) != 4 or
            any(type(x) is not bool for x in index_enabled) or
            any(len(row) != 4 or any(type(x) is not bool for x in row) for row in channel_enabled) or
            any(len(row) != 4 or not all(math.isfinite(x) for x in row) for row in values)):
        raise ValueError("DYNAMIC_MATERIAL_REFERENCE_INPUT_UNSUPPORTED")
    result = dict(incoming)
    for index in range(4):
        if not index_enabled[index]:
            continue
        source_index = 0 if index == 1 and version == F9DC else index
        fallback = (1.,) * 4 if source_index == 1 else (0.,) * 4
        previous = result.get(ATTRIBUTES[source_index], fallback)
        if len(previous) != 4 or not all(math.isfinite(x) for x in previous):
            raise ValueError("DYNAMIC_MATERIAL_REFERENCE_INPUT_UNSUPPORTED")
        result[ATTRIBUTES[index]] = tuple(values[index][channel] if channel_enabled[index][channel]
                                          else previous[channel] for channel in range(4))
    return result


def build(data, graphs, root):
    sources = verify_sources(root)
    consumers = consumer_packet(data)
    for item in SPECS:
        map_sha = verify_graph(data, item, graphs[item])
        preserve = ("Index1 disabled channels read old Parameter1 (absent fallback vec4ones)" if item == E99C else
                    "Index1 disabled channels read Parameter0 AFTER selected index0 stage (absent fallback vec4zeros), NOT old Parameter1")
        rule = pure_contract(
            "Input parameter map; four static Write Parameter Index0..3 selectors; sixteen runtime Module.Param0..3WriteEnabled[1/2/3] bools and sixteen Module.Index I Param1..4 floats; existing particle vec4 attributes",
            "Current map overrides PersistentGuid-joined fallback pins. Runtime channel enables all true; value inputs all float0. Parameter0/2/3 fallback vec4zero. " + preserve + ". Static selector values caller-owned; no inferred static module default",
            "Each static index false returns incoming stage map unchanged; true writes its destination vec4. Each XYZW channel selects caller scalar when runtime enable true, else exact version-specific prior attribute channel",
            "Sequential map chain index0→index1→index2→index3→OutputMap. For each selected index I, newDest[I].xyzw=channelEnable[I]?Module.Index I Param1..4:preserveSource[I].xyzw; unselected indices perform no attribute write. " + preserve + ". Split/make use actual Connections SourcePinId/paths and destination PinId/paths, not guessed pin order",
            "Four raw caller floats per vec4; no saturation, color-space conversion, material names, curve evaluation or coordinate transform", "OutputMap with selected Particles.DynamicMaterialParameter,Parameter1,Parameter2,Parameter3 writes; unrelated map attributes unchanged")
        rule.update(state="Existing caller map read/preserved, then selected vec4 attributes updated; no new persistent manager",
                    side_effects="Parameter-map writes only; static disabled index does not synthesize fallback attribute; runtime channel false may still write preserved vector value",
                    resource_binding="Renderer/material binding indices, channel masks, compiled buffer layouts and material consumers remain separate evidence; graph attribute names are not binding proof",
                    backend="Graph lowering source is common CPU/GPU; no compiled stage or actual VM/GPU/renderer output claim",
                    pin_map_sha256=map_sha)
        refs = ["UE_EDITOR_GRAPH_SHA256:" + SPECS[item][0], "CURRENT_PIN_MAP_SHA256:" + map_sha]
        refs += [relative + ":sha256=" + sha for relative, sha in sources.values()]
        publish_version_proof(data, item, VERSION, rule, refs,
                              ["test_ue_stage2_dynamic_material_contract.py"], "ue_stage2_dynamic_material_contract_v1")
    data["stage2_dynamic_material_contract"] = {
        "status": "UE511_BOTH_VERSION_SOURCE_RULES_PROVEN_RENDERER_SEPARATE",
        "consumer_inventory": consumers,
        "version_difference": "F9DC node25 reads Parameter0 but node14 writes Parameter1; E99C reads/writes Parameter1. Preserve literal source behavior, not desired intent",
        "limits": ["Original UE5.0 source not promoted", "Selected module-call inventory not compiled consumer, execution or renderer binding proof", "F9DC cross-index preservation is source-derived, not asserted to execute when all enabled channels overwrite it"],
    }
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--ue-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    updated = build(data, load_graphs(data, args.archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, updated)
    print_status(updated)
    print("DYNAMIC_MATERIAL_SOURCE_RULE=E99C_F9DC_SEPARATE_PRESERVE_SOURCES; RENDERER_BINDING_NOT_CLAIMED")


if __name__ == "__main__":
    main()
