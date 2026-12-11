"""Diagnostic branch filtering, not UE runtime parity tests."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_source_behavior_selection import switch_choice, selected_graph, selector_expression, solver_compiled_overrides, selected_renderer_pairs
from ue_source_pin_bridge import match_pin


def pin(key, name, direction, links=(), default="", type_name="NiagaraBool"):
    return {"key": key, "name": name, "direction": direction, "linked_pin_keys": list(links),
            "default_value": default, "type": {"PinSubCategoryObject":
                "/Script/CoreUObject.ScriptStruct'/Script/Niagara." + type_name + "'"}}


def fixture(raw):
    caller = {"pins": [pin("c:0", "Enabled", "INPUT", default=raw)]}
    switch = {"index": 1, "guid": "switch", "class": "NiagaraNodeStaticSwitch",
              "properties": {"InputParameterName": "Enabled", "SwitchTypeData": "()"},
              "pins": [pin("1:0", "Value if true", "INPUT", ("2:0",)),
                       pin("1:1", "Value if false", "INPUT", ("3:0",)),
                       pin("1:2", "Value", "OUTPUT")]}
    graph = {"nodes": [switch,
        {"index": 0, "class": "NiagaraNodeOutput", "properties": {}, "pins": [pin("0:0", "Value", "INPUT", ("1:2",))]},
        {"index": 2, "class": "NiagaraNodeInput", "properties": {}, "pins": [pin("2:0", "A", "OUTPUT")]},
        {"index": 3, "class": "NiagaraNodeInput", "properties": {}, "pins": [pin("3:0", "B", "OUTPUT")]}]}
    return graph, caller, switch


def test_renderer_selection_requires_emitter_and_renderer_enabled():
    def renderer(path, enabled):
        return {"path": path, "source_properties": {"bIsEnabled": enabled}}
    effect = {"emitters": [
        {"enabled": True, "renderers": [renderer("active", "True"), renderer("disabled", "False")]},
        {"enabled": False, "renderers": [renderer("inactive_emitter", "True")]},
    ]}
    assert [r["path"] for _, r in selected_renderer_pairs(effect)] == ["active"]
    effect["emitters"][0]["renderers"].append({"path": "unknown", "source_properties": {}})
    try:
        list(selected_renderer_pairs(effect))
    except ValueError as error:
        assert "RENDERER_ENABLED_SOURCE_MISSING" in str(error)
    else:
        raise AssertionError("unknown renderer status must fail closed")


def test_false_is_known_not_missing():
    graph, caller, node = fixture("false")
    result = selected_graph(graph, caller, {}, {})
    assert result["static_choices"]["switch"]["choice"] == "false"
    assert result["reachable_nodes"] == 2
    assert result["missing"] == []


def test_unknown_retains_both_independent_siblings():
    graph, caller, node = fixture("")
    result = selected_graph(graph, caller, {}, {})
    assert result["static_choices"]["switch"]["choice"] is None
    assert result["reachable_nodes"] == 3
    assert result["missing"] == ["STATIC_LITERAL_UNRESOLVED"]


def test_compiler_context_precedes_caller_same_name():
    graph, caller, node = fixture("false")
    node["properties"]["SwitchTypeData"] = '(SwitchConstant="Emitter.LocalSpace")'
    assert switch_choice(node, caller, {}, {"Emitter.LocalSpace": "true"})["choice"] == "true"


def test_linked_pin_not_decoded_as_literal():
    graph, caller, node = fixture("true")
    caller["pins"][0]["linked_pin_keys"] = ["other:0"]
    assert switch_choice(node, caller, {}, {})["choice"] is None


def test_enum_is_not_guessed_from_ordinal_suffix():
    graph, caller, node = fixture("NewEnumerator1")
    node["properties"]["SwitchTypeData"] = "(SwitchType=Enum,Enum=/Script/Engine.UserDefinedEnum'\"/Niagara/Enums/E.E\"')"
    assert switch_choice(node, caller, {}, {})["choice"] is None
    chosen = switch_choice(node, caller, {"/Niagara/Enums/E.E": {"NewEnumerator1": "Actual label"}}, {})
    assert chosen["choice"] == "Actual label"
    assert chosen["authority"] == "EDITOR_ENUM_DISPLAY_LABEL"
    assert "NOT_EXPORTED" in chosen["limit"]


def test_raw_bridge_requires_identity_type_default_and_links():
    n = {"guid": "AAAA", "class": "NiagaraNodeParameterMapGet"}
    p = pin("0:0", "Module.Value", "OUTPUT", type_name="NiagaraFloat")
    p.update(guid="BBBB")
    p["type"]["PinCategory"] = "Type"
    raw = {"pins": {"AAAA:BBBB": {"persistent_guid": "CCCC", "class": n["class"],
         "name": p["name"], "direction": "OUTPUT", "type_category": "Type",
         "type_object": "/Script/Niagara.NiagaraFloat", "default": "", "links": ["DDDD"]}}}
    assert match_pin(n, p, raw, ["DDDD"]) == "CCCC"
    assert match_pin(n, p, raw, ["OTHER"]) is None
    p["default_value"] = "1.0"
    assert match_pin(n, p, raw, ["DDDD"]) is None


def test_native_coordinate_enum_uses_source_not_ordinal_guess():
    graph, caller, node = fixture("World")
    node['properties']['SwitchTypeData'] = "(SwitchType=Enum,Enum=/Script/CoreUObject.Enum'/Script/Niagara.ENiagaraCoordinateSpace')"
    result = switch_choice(node, caller, {}, {})
    assert result['choice'] == 'World'
    assert result['authority'] == 'UE_NATIVE_ENUM_DECLARATION'


def test_stale_user_enum_label_uses_ue_ordered_pin_value():
    graph, caller, node = fixture("NewEnumerator0")
    caller["pins"][0]["name"] = "Color Channel Mode"
    node["properties"].update(InputParameterName="Color Channel Mode", NumOptionsPerVariable="2",
        SwitchTypeData="(SwitchType=Enum,Enum=/Script/Engine.UserDefinedEnum'\"/Niagara/Enums/E.E\"')")
    node["pins"][0]["name"] = "Value if Old RGBA"
    node["pins"][1]["name"] = "Value if Old RGB"
    context = {"_enum_tables": {"/Niagara/Enums/E.E": [
        {"index": 0, "value": 0, "name": "E::NewEnumerator0"},
        {"index": 1, "value": 1, "name": "E::NewEnumerator1"},
        {"index": 2, "value": 2, "name": "E::E_MAX"}]}}
    labels = {"/Niagara/Enums/E.E": {"NewEnumerator0": "New RGBA"}}
    result = selected_graph(graph, caller, labels, context)
    choice = result["static_choices"]["switch"]
    assert result["missing"] == []
    assert result["reachable_nodes"] == 2
    assert choice["selected_pin"] == "1:0"
    assert choice["stale_display_label"] is True
    assert choice["numeric_authority"] == "UE_ENUM_TABLE_INDEX_VALUE_AND_GET_VAR_INDEX"


def test_debug_switch_uses_caller_debug_state_not_missing_compile_context():
    graph, caller, node = fixture("")
    caller["properties"] = {"DebugState": "NoDebug"}
    node["properties"].update(NumOptionsPerVariable="2",
        SwitchTypeData='(SwitchType=Enum,SwitchConstant="Function.DebugState")')
    node["pins"][0]["name"] = "Value if No Debug"
    node["pins"][1]["name"] = "Value if Basic"
    result = selected_graph(graph, caller, {}, {})
    assert result["missing"] == []
    assert result["static_choices"]["switch"]["selected_pin"] == "1:0"
    assert result["static_choices"]["switch"]["authority"] == "UE_FUNCTION_CALL_DEBUG_STATE"


def test_positional_selection_rejects_malformed_pin_shape():
    graph, caller, node = fixture("")
    caller["properties"] = {"DebugState": "NoDebug"}
    node["properties"].update(NumOptionsPerVariable="3",
        SwitchTypeData='(SwitchType=Enum,SwitchConstant="Function.DebugState")')
    result = selected_graph(graph, caller, {}, {})
    assert result["missing"] == ["SELECTED_BRANCH_PIN_MISSING_OR_AMBIGUOUS"]


def test_linked_selector_records_reads_without_using_mapget_fallback():
    get = {"index": 1, "class": "NiagaraNodeParameterMapGet", "pins": [
        pin("1:0", "Particles.Enabled", "OUTPUT", ("2:0",)),
        pin("1:1", "None", "INPUT", default="false")]}
    reroute = {"index": 2, "class": "NiagaraNodeReroute", "pins": [
        pin("2:0", "InputPin", "INPUT", ("1:0",)),
        pin("2:1", "OutputPin", "OUTPUT", ("3:0",))]}
    switch = {"index": 3, "class": "NiagaraNodeStaticSwitch", "pins": [
        pin("3:0", "Selector", "INPUT", ("2:1",), default="true")]}
    pins = {p["key"]: (n, p) for n in (get, reroute, switch) for p in n["pins"]}
    assert selector_expression(pins, "3:0") == {
        "kind": "PARAMETER_MAP_READ", "pin": "1:0", "variable": "Particles.Enabled"}


def test_exact_compiler_override_selects_bool_branch_without_enum_fallback():
    graph, caller, node = fixture("")
    node['properties']['SwitchTypeData'] = '(bExposeAsPin=True)'
    node['properties']['SelectorGuid'] = 'SELECTOR'
    node['pins'].append(pin('1:3', 'Selector', 'INPUT', default='true'))
    node['pins'][-1]['persistent_guid'] = 'SELECTOR'
    result = selected_graph(graph, caller, {}, {'_compiled_static_overrides': {'switch': 0}})
    assert result['missing'] == []
    assert result['reachable_nodes'] == 2
    assert result['static_choices']['switch']['choice'] == 'false'
    assert result['static_choices']['switch']['authority'] == 'EXACT_STAGE_FRESH_UE_COMPILER_HLSL'


def test_solver_compiled_receipt_rejects_inconsistent_drag_branch():
    # An unrelated graph must never accept a compiler receipt from another stage.
    try:
        solver_compiled_overrides({'nodes': []}, {'rotational_or_static_value': 0,
            'drag_selector_status': 'COMPILED_FALSE', 'drag_static_value': 0})
    except ValueError as error:
        assert 'GRAPH_IDENTITY_MISMATCH' in str(error)
    else:
        raise AssertionError('unmatched graph accepted a compiled selector')
