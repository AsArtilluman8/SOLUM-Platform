"""Disconnected Hue matrix source invocation; never matrix execution semantics."""
import hashlib
import json

import ue_stage2_hue_contract as hue

PACKET = "stage2_hue_static_absence_v1"
STATUS = "PINNED_STATIC_SOURCE_ABSENCE_PROVEN_NOT_NATIVE_SEMANTICS"
VERSION = hue.VERSION
ITEM = hue.DISCONNECTED


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def identity(data):
    work = data["stage2_active_dependency_worklist"]
    parent = work["items"][hue.HUE]
    child = work["items"][ITEM]
    graph = parent["source_graph"]
    if (data["stage2_native_source_batch"]["ue_commit"] != hue.COMMIT
            or graph["graph_sha256"] != hue.GRAPH_SHA
            or graph["resolved_version"] != "BE05C76B4C182A505F8661B63795ED2D"
            or child["code_sha256"] != hue.MATRIX_SHA
            or child["source_graph_sha256"] != hue.GRAPH_SHA):
        raise ValueError("HUE_ABSENCE_SOURCE_IDENTITY_CHANGED")
    deps = [r for r in graph["dependency_calls"] if r["node_guid"] == "6BB997D8471FE9341A8F0F85675C5742"]
    if len(deps) != 1 or deps[0].get("output_connected_unpruned") is not False:
        raise ValueError("HUE_ABSENCE_DEPENDENCY_SELECTED_OR_AMBIGUOUS")
    return {"source_commit": hue.COMMIT, "source_version": VERSION,
            "source_archive_sha256": work["source_archive_sha256"],
            "parent_graph_sha256": hue.GRAPH_SHA, "inline_sha256": hue.MATRIX_SHA,
            "graph_inventory_sha256": digest(graph),
            "compiler_source_sha256": hue.SOURCE["NiagaraHlslTranslator.cpp"][1]}


def context(effect, parent, child):
    # Source absence is unconditional inside this exact pure function graph;
    # no caller default, static selector or compiled alias is substituted.
    return {"asset_path": effect["asset_path"], "pack": effect["pack"],
            "saved_engine": effect["saved_engine"], "source_sha256": effect["source_sha256"],
            "stages": effect["stages"], "emitters": effect["emitters"],
            "parent_inventory": parent["control"]["inventory_by_effect"].get(effect["asset_path"]),
            "child_inventory": child["control"]["inventory_by_effect"].get(effect["asset_path"])}


def records(data):
    items = data["stage2_active_dependency_worklist"]["items"]
    parent, child = items[hue.HUE], items[ITEM]
    rows = []
    for effect in data["effects"]:
        path = effect["asset_path"]
        if (effect["pack"] != "Warrior" or effect["saved_engine"] != VERSION
                or path not in parent["effect_refs"] or path not in child["effect_refs"]):
            continue
        ctx = context(effect, parent, child)
        if ctx["parent_inventory"] not in ("SELECTED", "CONDITIONAL") or ctx["child_inventory"] not in ("SELECTED", "CONDITIONAL"):
            continue
        rows.append({"item_key": ITEM, "effect": path, "source_version": VERSION,
                     "context_sha256": digest(ctx)})
    return sorted(rows, key=lambda r: r["effect"])


def build(data, graph, source_root):
    """Return immutable publication data; root owns ledger integration."""
    current = identity(data)
    if (graph.get("script_path", "") + "@" + graph.get("requested_version", "") != hue.KEY
            or graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1"
            or graph.get("resolved_version") != "BE05C76B4C182A505F8661B63795ED2D"):
        raise ValueError("HUE_ABSENCE_GRAPH_VERSION_CHANGED")
    hue.verify_graph(graph)
    hue.verify_source(source_root)
    matrix = graph["nodes"][7]
    if matrix.get("guid") != "6BB997D8471FE9341A8F0F85675C5742":
        raise ValueError("HUE_ABSENCE_MATRIX_GUID_CHANGED")
    for name, direction in (("Matrix1", "INPUT"), ("Matrix2", "INPUT"), ("OutMatrix", "OUTPUT")):
        pins = [p for p in matrix["pins"] if p["name"] == name]
        if len(pins) != 1 or pins[0]["direction"] != direction:
            raise ValueError("HUE_ABSENCE_MATRIX_PIN_CHANGED")
        native_type = pins[0]["type"]
        fields = {p["name"]: p.get("value_ue_text") for p in native_type.get("properties", [])}
        if fields.get("PinSubCategoryObject") != "/Script/CoreUObject.ScriptStruct'/Script/Niagara.NiagaraMatrix'":
            raise ValueError("HUE_ABSENCE_MATRIX_TYPE_CHANGED")
    if sum(n["class"] == "NiagaraNodeOutput" for n in graph["nodes"]) != 1:
        raise ValueError("HUE_ABSENCE_OUTPUT_ROOT_CHANGED")
    return {"status": STATUS, **current, "records": records(data),
            "reachable_nodes": sorted(hue.output_reachable(graph)), "excluded_nodes": [5, 6, 7, 8, 9],
            "evidence_refs": ["UE_EDITOR_GRAPH:" + hue.GRAPH_SHA,
                              "UE_EDITOR_INLINE_HLSL:" + hue.MATRIX_SHA,
                              "UE511_NiagaraHlslTranslator:1662,9192-9214,9246-9318"],
            "test_refs": ["tools/ue_asset_tool/tests/test_ue_stage2_hue_absence_contract.py"],
            "native_semantics": "UNPROVEN_MATRIX_SEMANTICS_NOT_REQUIRED_IN_EXCLUDED_CONTEXT",
            "compiled_execution": "NOT_CERTIFIED_SOURCE_SELECTION_ONLY"}


def validated_absences(data):
    packet = data.get(PACKET) or {}
    try:
        current = identity(data)
        if (packet.get("status") != STATUS or any(packet.get(k) != v for k, v in current.items())
                or packet.get("reachable_nodes") != [0, 1, 2, 3, 4, 10, 11, 12, 13, 14, 15]
                or packet.get("excluded_nodes") != [5, 6, 7, 8, 9]
                or not packet.get("evidence_refs") or not packet.get("test_refs")):
            return set()
        actual = {(r["item_key"], r["effect"], r["source_version"], r["context_sha256"]) for r in records(data)}
        return {(r["item_key"], r["effect"], VERSION) for r in packet.get("records", [])
                if (r.get("item_key"), r.get("effect"), r.get("source_version"), r.get("context_sha256")) in actual}
    except (KeyError, TypeError, ValueError):
        return set()
