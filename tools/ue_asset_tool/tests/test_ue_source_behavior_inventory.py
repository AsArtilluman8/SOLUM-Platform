"""Narrow structural checks; these do not certify Niagara runtime semantics."""

import importlib.util
import base64
import struct
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ue_source_behavior_inventory.py"
SPEC = importlib.util.spec_from_file_location("ue_source_behavior_inventory", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def node(index, kind, pins, **props):
    return {"index": index, "guid": f"guid{index}", "class": kind, "pins": pins,
            "native_properties": {"properties": [{"name": k, "value_ue_text": v}
                                                  for k, v in props.items()]}}


def pin(key, direction, links=()):
    return {"key": key, "direction": direction, "linked_pin_keys": list(links),
            "name": "Out" if direction == "OUTPUT" else "InputMap"}


def test_selected_output_excludes_independent_sibling():
    graph = {"script_path": "fixture", "status": "OK", "resolved_version": "v1",
             "function_dependencies": [
                 {"node_guid": "guid1", "script_path": "/Niagara/One", "selected_version": "a"},
                 {"node_guid": "guid3", "script_path": "/Niagara/Other", "selected_version": "b"}],
             "nodes": [
                 node(0, "NiagaraNodeOutput", [pin("0:0", "INPUT", ("1:1",))],
                      ScriptType="ParticleSpawnScript", ScriptTypeId="0" * 32),
                 node(1, "NiagaraNodeFunctionCall", [pin("1:0", "INPUT"), pin("1:1", "OUTPUT")],
                      bIsNodeEnabled="True"),
                 node(2, "NiagaraNodeOutput", [pin("2:0", "INPUT", ("3:1",))],
                      ScriptType="ParticleUpdateScript", ScriptTypeId="0" * 32),
                 node(3, "NiagaraNodeFunctionCall", [pin("3:0", "INPUT"), pin("3:1", "OUTPUT")],
                      bIsNodeEnabled="True"),
             ]}
    summary = MODULE.graph_summary(graph)
    spawn = summary["outputs"]["ParticleSpawnScript"][0]
    update = summary["outputs"]["ParticleUpdateScript"][0]
    assert [x["script_path"] for x in spawn["function_calls_upstream_order"]] == ["/Niagara/One"]
    assert [x["script_path"] for x in update["function_calls_upstream_order"]] == ["/Niagara/Other"]
    assert not spawn["unresolved_pin_links"]


def test_missing_link_is_explicit():
    graph = {"script_path": "fixture", "status": "OK", "resolved_version": "v1",
             "function_dependencies": [], "nodes": [
                 node(0, "NiagaraNodeOutput", [pin("0:0", "INPUT", ("missing:2",))],
                      ScriptType="ParticleSpawnScript", ScriptTypeId="0" * 32)]}
    output = MODULE.graph_summary(graph)["outputs"]["ParticleSpawnScript"][0]
    assert output["unresolved_pin_links"] == ["missing:2"]


def test_target_rapid_iteration_preserves_bytes_and_scope():
    script = {"rapid_iteration": {"properties": [
        {"name": "SortedParameterOffsets", "value_ue_text":
         '((Offset=0,Name="Constants.E.EmitterState.Loop Count",TypeDefHandle=(RegisteredTypeIndex=75)),'
         '(Offset=4,Name="Constants.E.Other.Value",TypeDefHandle=(RegisteredTypeIndex=73)))'},
        {"name": "ParameterData", "value_ue_text": "(3,0,0,0,0,0,128,63)"}]}}
    rows = MODULE.target_rapid_iteration(script)
    assert len(rows) == 1
    assert rows[0]["name"] == "Constants.E.EmitterState.Loop Count"
    assert rows[0]["raw_le_hex"] == "03000000"
    assert rows[0]["int32_le_if_scalar"] == 3


def test_target_rapid_iteration_accepts_numbered_module_instance():
    script = {"rapid_iteration": {"properties": [
        {"name": "SortedParameterOffsets", "value_ue_text":
         '((Offset=0,Name="Constants.E.SpawnBurst_Instantaneous001.Spawn Count",TypeDefHandle=(RegisteredTypeIndex=75)))'},
        {"name": "ParameterData", "value_ue_text": "(2,0,0,0)"}]}}
    rows = MODULE.target_rapid_iteration(script)
    assert len(rows) == 1
    assert rows[0]["name"].endswith("SpawnBurst_Instantaneous001.Spawn Count")
    assert rows[0]["int32_le_if_scalar"] == 2


def test_native_typed_store_precedes_legacy_registry_guess():
    store = {"parameter_bytes_base64": base64.b64encode(struct.pack("<if", 3, 1.25)).decode(),
             "variables": [{"name": "Constants.E.EmitterState.Loop Count", "type": "NiagaraInt32",
                            "size": 4, "offset": 0, "data_interface": False, "uobject": False},
                           {"name": "Constants.E.Other.Value", "type": "NiagaraFloat",
                            "size": 4, "offset": 4, "data_interface": False, "uobject": False}]}
    rows = MODULE.target_rapid_iteration({"rapid_iteration": store})
    assert len(rows) == 1 and rows[0]["value"] == 3
    assert rows[0]["value_status"] == "NATIVE_TYPED_STORED_VALUE"
    assert "float32_le_if_scalar" not in rows[0]
    assert MODULE.decode_parameter_store(store)[1]["value"] == 1.25


def test_typed_store_size_mismatch_rejected():
    store = {"parameter_bytes_base64": "AAAAAA==", "variables": [
        {"name": "bad", "type": "Vector3f", "size": 4, "offset": 0}]}
    try:
        MODULE.decode_parameter_store(store)
    except ValueError as exc:
        assert str(exc) == "TYPED_STORE_SIZE_MISMATCH:bad"
    else:
        raise AssertionError("accepted incorrect type size")


def test_di_store_uses_reference_array_not_parameter_bytes():
    store = {"parameter_bytes_base64": "", "variables": [
        {"name": "Curve", "type": "NiagaraDataInterfaceCurve", "offset": 0,
         "size": 0, "data_interface": True, "uobject": False}], "data_interfaces": ["/Curve"]}
    row = MODULE.decode_parameter_store(store)[0]
    assert row["resource"] == "/Curve" and "raw_le_hex" not in row
