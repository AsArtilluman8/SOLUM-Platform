"""Selected UE5.1.1 Initialize graph contract; source proof, not a simulator."""
import json
import re
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
import ue_stage2_initialize_mesh_absence_contract as absence
from ue_stage2_status_ready import version_rule_proven

PARENT = absence.PARENT
VERSION = absence.VERSION
PACKET = "stage2_initialize_parent_source_contract_v1"
# Parameter-map dependency order, not serialized node order.
ORDER = (37, 77, 97, 121, 50, 31, 70, 56, 120, 141, 137, 163, 165, 160)
MODES = {37: {"true"}, 77: {"Direct Set", "Random"}, 97: {"Direct Set"},
         121: {"Unset / (Mass of 1)", "Random"},
         50: {"Unset", "Uniform", "Random Uniform", "Non-Uniform", "Random Non-Uniform"},
         31: {"Unset", "Custom", "Random X", "Random X / Y"},
         70: {"Unset", "Random", "Direct Angle (Degrees)"},
         56: {"Unset", "Uniform", "Random Uniform", "Non-Uniform"},
         120: {"Simulation Position"}, 141: {"Unset"},
         163: {"Unset", "Direct Set"}, 165: {"Unset"}, 160: {"Unset"}}
RULE = {
    "inputs": "Caller-bound Module inputs and parameter-map history; linked/previous writes precede graph fallback defaults",
    "outputs": "OutputMap after selected writes; no fabricated writes on pass-through branches",
    "ordering": "MaterialRandom,Lifetime,Color,Mass,SpriteSize,UV,Rotation,MeshScale,Position,MeshIndex,LocalRibbonDistance,Width,Twist,Facing",
    "defaults_overrides": "PersistentGuid-associated MapGet fallback pins, including linked RNG38 for MaterialRandom; not adjacent None pins",
    "branch": "Caller-selected static enum pins and typed boolean literals; unlisted modes fail closed",
    "side_effects": "Selected parameter-map writes only; Mass Unset writes1, UV/scale/rotation/mesh/ribbon Unset preserve map",
    "state": "Reads prior parameter-map state; Local.Module.InitRIbbonDistance copies prior Particles.RibbonUVDistance with fallback0",
    "time": "Caller invocation in selected stage, no independent clock",
    "rng": "Selected child contracts preserve their seeds/modes/evaluation; MaterialRandom graph default calls38 only when required by input history",
    "space": "Position expression is SimulationPosition177 + Module.Position Offset130 * typedFloatZero131:B; do NOT algebraically erase IEEE zero multiply/add",
    "units": "Rotation degrees; scale dimensionless; position in caller simulation frame; other values keep graph types",
    "resource_binding": "Mesh DI calls excluded only by verified static absence; no native GetNumMeshes semantics claimed",
    "typed_external_inputs": "Exact caller bindings, rapid iteration, history, Engine.Owner.Position and Emitter.LocalSpace remain external; no fabricated realized values",
    "selected_writes": "Lifetime direct72/random75; Color99; Mass literal122/random134; Sprite uniform48/randomUniform44/nonuniform49/randomNonuniform47; UV22 except Unset; Rotation degrees6/random36; Mesh uniform59/randomUniform8/nonuniform60; Position68; LocalRibbonDistance137; Width156 only Direct",
    "conversions": "46/52 replicate Float.Value to Vector2f.X/Y;62/67 replicate Float.Value to Vector3f.X/Y/Z;27/29 construct UV vectors from saved Connections, not guessed casts",
}


def choice_map(call, graph):
    result = {}
    rows = (call.get("source_selection") or {}).get("static_choices", {})
    for index in MODES:
        node = graph["nodes"][index]
        name = shared.properties(node)["InputParameterName"]
        choices = [(key, row) for key, row in rows.items() if row.get("parameter") == name]
        # A parameter may dominate both a value switch and a map switch (UV).
        if not choices or any(row.get("choice") not in MODES[index] for _, row in choices):
            raise ValueError("INITIALIZE_PARENT_MODE_UNPROVEN:" + name)
        if index == 37:
            if any(row.get("authority") != "CALLER_TYPED_LITERAL" or row.get("raw") != "true" for _, row in choices):
                raise ValueError("INITIALIZE_PARENT_BOOL_AUTHORITY_UNPROVEN:" + name)
            selected = "37:0"
        else:
            selected_rows = [row for _, row in choices if str(row.get("selected_pin", "")).startswith(str(index) + ":")]
            if len(selected_rows) != 1:
                raise ValueError("INITIALIZE_PARENT_SELECTED_PIN_MISSING:" + name)
            row = selected_rows[0]
            if (row.get("numeric_authority") != "UE_ENUM_TABLE_INDEX_VALUE_AND_GET_VAR_INDEX"
                    or row.get("authority") != "EDITOR_ENUM_DISPLAY_LABEL" or row.get("stale_display_label") is not False):
                raise ValueError("INITIALIZE_PARENT_ENUM_AUTHORITY_UNPROVEN:" + name)
            selected = row["selected_pin"]
            if (row.get("numeric_value") != int(selected.split(":")[1])
                    or not row.get("enum") or row["enum"] not in shared.properties(node)["SwitchTypeData"]
                    or row.get("branch_authority") != "UE_STATIC_SWITCH_ORDERED_PIN_INDEX"):
                raise ValueError("INITIALIZE_PARENT_ENUM_NUMERIC_OR_IDENTITY_CHANGED:" + name)
            pin = next((pin for pin in node["pins"] if pin["key"] == selected), None)
            if pin is None or pin["direction"] != "INPUT" or pin["name"] != "NiagaraParameterMap if " + row["choice"]:
                raise ValueError("INITIALIZE_PARENT_ENUM_BRANCH_PIN_CHANGED:" + name)
        literals = [pin for pin in call.get("pin_inputs", []) if pin.get("name") == name]
        if len(literals) != 1 or literals[0].get("links") != [] or any(row.get("raw") != literals[0].get("default") for _, row in choices):
            raise ValueError("INITIALIZE_PARENT_CALLER_SELECTOR_NOT_LITERAL:" + name)
        result[str(index)] = selected
    offset = [row for row in rows.values() if row.get("parameter") == "UsePositionOffset"]
    pins = [pin for pin in call.get("pin_inputs", []) if pin.get("name") == "UsePositionOffset"]
    if (not offset or any(row.get("authority") != "CALLER_TYPED_LITERAL" or row.get("raw") != "false" for row in offset)
            or len(pins) != 1 or pins[0].get("links") != [] or pins[0].get("default") != "false"):
        raise ValueError("INITIALIZE_PARENT_OFFSET_FALSE_UNPROVEN")
    return result


def child_proofs(data, call):
    result = []
    items = data["stage2_active_dependency_worklist"]["items"]
    for row in call["source_selection"]["calls"]:
        dep = row.get("dependency") or {}
        suffix = dep.get("script_path", "") + "@" + dep.get("selected_version", "")
        matches = [(key, item) for key, item in items.items()
                   if key.startswith(("GRAPH_FUNCTION_VERSION::", "NESTED_GRAPH_FUNCTION_VERSION::")) and key.split("::", 1)[1] == suffix]
        if len(matches) != 1:
            raise ValueError("INITIALIZE_PARENT_CHILD_IDENTITY_UNRESOLVED:" + suffix)
        key, item = matches[0]
        proof = item.get("control", {}).get("version_proofs", {}).get(VERSION, {})
        if not version_rule_proven(proof):
            raise ValueError("INITIALIZE_PARENT_SELECTED_CHILD_NOT_PROVEN:" + key)
        result.append({"item_key": key, "proof_sha256": absence.digest(proof), "node_guid": row["guid"]})
    return result


def verify_source(root):
    root = Path(root)
    shared.verify_source(root)
    shared.verify_arithmetic_source(root)
    translator = (root / shared.SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    needles = ("void FHlslNiagaraTranslator::ParameterMapSet(", "void FHlslNiagaraTranslator::ParameterMapGet(",
               "GetNode->GetDefaultPin(OutputPins[i])", "LastSetChunkIdx == INDEX_NONE && !bIgnoreDefaultValue",
               "for (FNiagaraConvertConnection& Connection : Convert->GetConnections())",
               "GetPinIndexById(InputPins, Connection.SourcePinId)", "GetPinIndexById(OutputPins, Connection.DestinationPinId)",
               "if (Pins[i]->PinId == PinId)")
    if any(needle not in translator for needle in needles):
        raise ValueError("INITIALIZE_PARENT_MAP_OR_CONVERSION_SOURCE_CHANGED")


def verify_conversions(graph):
    """Translator resolves Convert Connections against PinId, not PersistentGuid."""
    for index in (27, 29, 46, 52, 62, 67):
        node = graph["nodes"][index]
        pins = {pin["guid"]: pin for pin in node["pins"]}
        connections = shared.properties(node)["Connections"]
        edges = re.findall(r"SourcePinId=([A-F0-9]{32}),SourcePath=\((.*?)\),DestinationPinId=([A-F0-9]{32}),DestinationPath=\((.*?)\)", connections)
        if len(edges) != (3 if index in (62, 67) else 2):
            raise ValueError("INITIALIZE_PARENT_CONVERT_CONNECTION_COUNT_CHANGED")
        for source, source_path, dest, dest_path in edges:
            if (source not in pins or dest not in pins or pins[source]["direction"] != "INPUT"
                    or pins[dest]["direction"] != "OUTPUT" or source_path != '"Value"'
                    or dest_path not in ('"X"', '"Y"', '"Z"')):
                raise ValueError("INITIALIZE_PARENT_CONVERT_PIN_ID_OR_PATH_UNPROVEN")


def build(data, graph, source_root):
    """Return fail-closed packet; caller chooses publication, input is unchanged."""
    identity = absence.identity(data)
    if absence.digest(graph) != absence.GRAPH_CONTENT_SHA:
        raise ValueError("INITIALIZE_PARENT_GRAPH_CHANGED")
    verify_source(source_root)
    verify_conversions(graph)
    absence.build(data, graph, source_root)  # source identity/topology; no publication
    indices = [node["index"] for node in graph["nodes"] if node["class"] == "NiagaraNodeParameterMapGet"]
    defaults, pin_map_sha = shared.parameter_map_defaults(data, graph, indices)
    records, rejected = [], []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        current = absence.context(effect)
        contexts = []
        for call in current["calls"]:
            try:
                reason = absence.exclusion_reason(call)
                if reason: raise ValueError(reason)
                contexts.append({"node_guid": call["node_guid"], "selected_map_pins": choice_map(call, graph),
                                 "child_proofs": child_proofs(data, call)})
            except ValueError as error:
                rejected.append({"effect": effect["asset_path"], "node_guid": call["node_guid"], "reason_code": str(error)})
        if contexts and len(contexts) == len(current["calls"]):
            records.append({"item_key": PARENT, "effect": effect["asset_path"], "source_version": VERSION,
                            "context_sha256": absence.digest(current), "call_count": len(contexts), "contexts": contexts})
    return {"status": "SOURCE_CONTRACT_PASS" if not rejected else "WIP_UNCREDITED",
            **identity, "rule": RULE, "records": records, "rejected_contexts": rejected,
            "pin_map_sha256": pin_map_sha, "default_associations": defaults,
            "evidence_refs": ["UE_EDITOR_GRAPH:" + absence.GRAPH_SHA, "CURRENT_PIN_MAP:" + pin_map_sha,
                              "UE_COMMIT:" + absence.COMMIT] +
                             ["UE5.1.1:" + name + ":source_sha256=" + spec[1]
                              for name, spec in sorted({**shared.SOURCE, **shared.ARITHMETIC_SOURCE}.items())],
            "test_refs": ["tools/ue_asset_tool/tests/test_ue_stage2_initialize_parent_contract.py"],
            "scope": "SELECTED_UE5_1_1_CALLER_MODES_ONLY_NOT_RUNTIME_OR_VISUAL_PARITY"}
