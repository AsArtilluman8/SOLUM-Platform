#!/usr/bin/env python3
"""Prove static source-call absence, without certifying the excluded native function."""
import hashlib
import json

import ue_stage2_random_wrappers_contract as wrapper

VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
PARENT = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Emitter/EmitterState.EmitterState@00000000000000000000000000000000"
GUID = "D7EE4B6B40280C9E9C94E192DF04354E"
CHILD = "REACHABLE_SCRIPTLESS_SIGNATURE::" + PARENT.split("::", 1)[1] + ":" + GUID + ":SampleCurve"
GRAPH_SHA = "94adcb23da7de19411b0b8f62aefdcc4c0409750a4a48893a7c20259a83fcfae"
PROJECTION_SHA = "92ff60b17403a582103bfffb14b75d3f2c7a96476889a0de006dbb395ed854e3"
SPECS = {PARENT: (GRAPH_SHA, 294, 10, False)}
MODE_ENUM = "/Niagara/Enums/ENiagaraEmitterScalabilityMode_Limited.ENiagaraEmitterScalabilityMode_Limited"
MODE_MAP = {"NewEnumerator0": "System", "NewEnumerator1": "Self"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def context(effect):
    calls = []
    for stage in effect["stages"]:
        for call in stage.get("module_calls", []):
            if call.get("script_path") == PARENT.split("::", 1)[1].split("@")[0]:
                calls.append({"stage_owner": stage["owner"], "script_key": stage["script_key"],
                              "node_guid": call["node_guid"], "selected_version": call["selected_version"],
                              "node_enabled": call["node_enabled"], "pin_inputs": call["pin_inputs"],
                              "source_selection": call["source_selection"]})
    return {"asset_path": effect["asset_path"], "saved_engine": effect["saved_engine"], "calls": calls}


def excluded(caller):
    # Unknown/linked inputs do not establish a false condition. Conversely a
    # literal false in ANY dominating static selector is sufficient.
    if caller["selected_version"] != "00000000000000000000000000000000":
        return False
    selection = caller["source_selection"]
    if selection.get("missing") or GUID in {r["guid"] for r in selection.get("calls", [])}:
        return False
    pins = {p["name"]: p for p in caller["pin_inputs"]}
    modes = (("Scalability Mode", "NewEnumerator0"),
             ("Enable Distance Culling", "false"), ("Scale Spawn Count", "false"))
    choices = list(selection.get("static_choices", {}).values())
    for name, value in modes:
        matches = [row for row in choices if row.get("parameter") == name]
        if (name in pins and not pins[name]["links"] and pins[name]["default"] == value
                and matches and all(row.get("raw") == value and
                    row.get("authority") in ("CALLER_TYPED_LITERAL", "EDITOR_ENUM_DISPLAY_LABEL") and
                    not row.get("stale_display_label", False) for row in matches)):
            return True
    return False


def records(data):
    result = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue  # Converted Editor selections must not certify original UE5.0.
        current = context(effect)
        if current["calls"] and all(excluded(call) for call in current["calls"]):
            result.append({"item_key": CHILD, "effect": effect["asset_path"], "source_version": VERSION,
                           "context_sha256": digest(current), "call_count": len(current["calls"])})
    return sorted(result, key=lambda r: r["effect"])


def verify_graph(graph):
    if digest(wrapper.projection(graph)) != PROJECTION_SHA:
        raise ValueError("STATIC_ABSENCE_GRAPH_TOPOLOGY_CHANGED")
    for node, pin, links in ((192, 1, ["224:2"]), (224, 0, ["141:2"]),
                             (141, 0, ["101:1"]), (101, 2, ["123:2"]),
                             (123, 1, ["122:3"]), (122, 1, ["121:2"])):
        if graph["nodes"][node]["pins"][pin]["linked_pin_keys"] != links:
            raise ValueError("STATIC_ABSENCE_DOMINATOR_CHANGED")


def build_packet(data, graph, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("STATIC_ABSENCE_COMMIT_CHANGED")
    wrapper.shared.verify_source(source_dir)
    verify_graph(graph)
    if data["stage2_selection_batch"]["enum_display_maps"].get(MODE_ENUM) != MODE_MAP:
        raise ValueError("STATIC_ABSENCE_ENUM_CHANGED")
    archive = data["stage2_active_dependency_worklist"]["source_archive_sha256"]
    proof = {"status": "PINNED_STATIC_SOURCE_ABSENCE_PROVEN_NOT_NATIVE_SEMANTICS",
             "source_version": VERSION, "source_commit": COMMIT, "source_archive_sha256": archive,
             "parent_graph_sha256": GRAPH_SHA, "parent_projection_sha256": PROJECTION_SHA,
             "records": records(data), "evidence_refs": ["UE_EDITOR_GRAPH:"+GRAPH_SHA,
                 "UE_COMMIT:"+COMMIT, "UE_STATIC_SWITCH_SOURCE_SHA256:"+wrapper.shared.SOURCE["NiagaraNodeStaticSwitch.cpp"][1]],
             "test_refs": ["tools/ue_asset_tool/tests/test_ue_stage2_static_absence_contract.py"],
             "native_sampler": "UNPROVEN_OUTSIDE_EXCLUDED_CONTEXTS",
             "compiled_execution": "NOT_CERTIFIED_SOURCE_SELECTION_ONLY"}
    data["stage2_static_source_absence_v1"] = proof
    return data


def validated_absences(data):
    """Revalidate current caller contexts once per gate, never inside each link."""
    proof = data.get("stage2_static_source_absence_v1")
    if not proof:
        return set()
    items = data["stage2_active_dependency_worklist"]["items"]
    if (proof.get("status") != "PINNED_STATIC_SOURCE_ABSENCE_PROVEN_NOT_NATIVE_SEMANTICS" or
            proof.get("source_commit") != COMMIT or
            data["stage2_native_source_batch"]["ue_commit"] != COMMIT or
            proof.get("source_version") != VERSION or
            proof.get("source_archive_sha256") != data["stage2_active_dependency_worklist"]["source_archive_sha256"] or
            proof.get("parent_graph_sha256") != GRAPH_SHA or
            proof.get("parent_projection_sha256") != PROJECTION_SHA or
            items[PARENT]["source_graph"]["graph_sha256"] != GRAPH_SHA or
            data["stage2_selection_batch"]["enum_display_maps"].get(MODE_ENUM) != MODE_MAP or
            not proof.get("evidence_refs") or not proof.get("test_refs")):
        return set()  # Stale scope/source identity cannot certify anything.
    actual = {(r["effect"], r["context_sha256"], r["call_count"]) for r in records(data)}
    return {(CHILD, r["effect"], VERSION) for r in proof.get("records", [])
            if r.get("item_key") == CHILD and r.get("source_version") == VERSION
            and (r.get("effect"), r.get("context_sha256"), r.get("call_count")) in actual}
