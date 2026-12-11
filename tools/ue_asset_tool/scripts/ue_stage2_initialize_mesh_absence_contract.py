"""Pinned source-selected dependency absence; never native mesh-count semantics."""
import hashlib
import json
from pathlib import Path

VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
SCRIPT = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
ZERO = "0" * 32
PARENT = "GRAPH_FUNCTION_VERSION::" + SCRIPT + "@" + ZERO
GRAPH_SHA = "ada6e43f89a395ad38a922d4c5287016c65fdd480100d567eed5282a609c0d24"
GRAPH_CONTENT_SHA = "18b29f2fdd1a3301749df133bc1f3b44cb267581059864ef122ece386bf66cb1"
RESOLVED = "80093910437B53C3F4ABFBA3C3DF178B"
ENUM = "/Niagara/Enums/Ribbons/ENiagara_UnsetDirectSetRandom.ENiagara_UnsetDirectSetRandom"
ENUM_MAP = {"NewEnumerator0": "Unset", "NewEnumerator1": "Direct Set", "NewEnumerator3": "Random"}
PARAMETER = "Mesh Renderer Array Visibility Mode"
GUIDS = ("187153C14C895C8462FE94A94FCEA72D", "B1EAD4E14657FEB7FC7EB9BF9B406405")
CHILDREN = tuple("REACHABLE_SCRIPTLESS_SIGNATURE::" + SCRIPT + "@" + ZERO + ":" + guid + ":" + alias
                 for guid, alias in zip(GUIDS, ("GetNumMeshes", "GetNumMeshes001")))
PACKET = "stage2_initialize_mesh_static_absence_v1"
STATUS = "PINNED_STATIC_SOURCE_ABSENCE_PROVEN_NOT_NATIVE_SEMANTICS"
SOURCE_PATH = "Source/NiagaraEditor/Private/NiagaraNodeStaticSwitch.cpp"
SOURCE_SHA = "cb8bd6a53b040e4db0a619714044a63db83f4f423c37aaf14af89115110601eb"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def context(effect):
    calls = []
    for stage in effect.get("stages", []):
        for call in stage.get("module_calls", []):
            if call.get("script_path") == SCRIPT:
                calls.append({"stage_owner": stage["owner"], "script_key": stage["script_key"],
                              "current_compiled_source": stage.get("current_compiled_source", {}),
                              **{key: call.get(key) for key in ("node_guid", "node_enabled", "selected_version", "pin_inputs", "source_selection")}})
    return {"asset_path": effect["asset_path"], "saved_engine": effect["saved_engine"], "calls": calls}


def exclusion_reason(call):
    if call.get("selected_version") != ZERO or call.get("node_enabled") != "True":
        return "CALLER_VERSION_OR_ENABLED_STATE_UNPROVEN"
    compiled = call.get("current_compiled_source", {})
    if not (compiled.get("compilable") is True and compiled.get("source_synchronized") is True
            and compiled.get("compile_status") == "NCS_UpToDate"):
        return "CURRENT_COMPILED_SOURCE_NOT_FRESH"
    selection = call.get("source_selection") or {}
    if "missing" not in selection or selection["missing"] or "calls" not in selection:
        return "SOURCE_SELECTION_INCOMPLETE"
    if set(GUIDS) & {row.get("guid") for row in selection["calls"]}:
        return "EXCLUDED_DEPENDENCY_SELECTED"
    pins = [pin for pin in (call.get("pin_inputs") or []) if pin.get("name") == PARAMETER]
    if len(pins) != 1 or pins[0].get("links") != [] or pins[0].get("default") != "NewEnumerator0":
        return "CALLER_SELECTOR_NOT_EXPLICIT_UNLINKED_UNSET"
    choices = [row for row in selection.get("static_choices", {}).values() if row.get("parameter") == PARAMETER]
    if len(choices) != 1:
        return "SELECTOR_AUTHORITY_MISSING_OR_AMBIGUOUS"
    choice = choices[0]
    expected = {"enum": ENUM, "raw": "NewEnumerator0", "choice": "Unset", "numeric_value": 0,
                "numeric_authority": "UE_ENUM_TABLE_INDEX_VALUE_AND_GET_VAR_INDEX",
                "authority": "EDITOR_ENUM_DISPLAY_LABEL", "selected_pin": "141:0",
                "branch_authority": "UE_STATIC_SWITCH_ORDERED_PIN_INDEX", "stale_display_label": False}
    if any(choice.get(key) != value for key, value in expected.items()):
        return "ENUM_TABLE_OR_SELECTED_PIN_AUTHORITY_UNPROVEN"
    return None


def records(data):
    result = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        current = context(effect)
        if current["calls"] and all(exclusion_reason(call) is None for call in current["calls"]):
            result.extend({"item_key": child, "effect": effect["asset_path"], "source_version": VERSION,
                           "context_sha256": digest(current), "call_count": len(current["calls"])} for child in CHILDREN)
    return sorted(result, key=lambda row: (row["effect"], row["item_key"]))


def identity(data):
    graph = data["stage2_active_dependency_worklist"]["items"][PARENT]["source_graph"]
    if (data["stage2_native_source_batch"]["ue_commit"] != COMMIT
            or data["stage2_selection_batch"].get("source_commit") != COMMIT
            or graph.get("graph_sha256") != GRAPH_SHA or graph.get("resolved_version") != RESOLVED
            or data["stage2_selection_batch"]["enum_display_maps"].get(ENUM) != ENUM_MAP):
        raise ValueError("INITIALIZE_MESH_ABSENCE_SOURCE_GRAPH_ENUM_IDENTITY_MISMATCH")
    return {"source_commit": COMMIT, "source_version": VERSION, "parent_graph_sha256": GRAPH_SHA,
            "resolved_version": RESOLVED, "parent_content_sha256": GRAPH_CONTENT_SHA,
            "static_switch_source_sha256": SOURCE_SHA,
            "source_archive_sha256": data["stage2_active_dependency_worklist"]["source_archive_sha256"],
            "enum_authority_sha256": digest(ENUM_MAP)}


def build(data, graph, source_root):
    """Return a packet without mutating input, ledger, or native version proofs."""
    current = identity(data)
    if digest(graph) != GRAPH_CONTENT_SHA or graph.get("resolved_version") != RESOLVED:
        raise ValueError("INITIALIZE_MESH_ABSENCE_GRAPH_TOPOLOGY_OR_VERSION_CHANGED")
    root = Path(source_root)
    paths = (root / SOURCE_PATH, root / "Engine/Plugins/FX/Niagara" / SOURCE_PATH)
    source = next((path for path in paths if path.is_file()), None)
    if source is None or hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("INITIALIZE_MESH_ABSENCE_PINNED_SWITCH_SOURCE_MISSING_OR_CHANGED")
    rejected = []
    for effect in data["effects"]:
        if effect["saved_engine"] == VERSION:
            for call in context(effect)["calls"]:
                reason = exclusion_reason(call)
                if reason:
                    rejected.append({"effect": effect["asset_path"], "node_guid": call.get("node_guid"), "reason_code": reason})
    return {"status": STATUS, **current, "records": records(data), "rejected_contexts": rejected,
            "evidence_refs": ["UE_EDITOR_GRAPH:" + GRAPH_SHA, "UE_COMMIT:" + COMMIT,
                              "UE_STATIC_SWITCH_SOURCE_SHA256:" + SOURCE_SHA],
            "test_refs": ["tools/ue_asset_tool/tests/test_ue_stage2_initialize_mesh_absence_contract.py"],
            "native_semantics": "UNPROVEN_OUTSIDE_EXCLUDED_CONTEXTS", "compiled_execution": "NOT_CERTIFIED_SOURCE_SELECTION_ONLY"}


def validated_absences(data):
    packet = data.get(PACKET) or {}
    try:
        current = identity(data)
        if packet.get("status") != STATUS or any(packet.get(key) != value for key, value in current.items()):
            return set()
        if not packet.get("evidence_refs") or not packet.get("test_refs"):
            return set()
        actual = {(row["item_key"], row["effect"], row["source_version"], row["context_sha256"], row["call_count"])
                  for row in records(data)}
        return {(row["item_key"], row["effect"], VERSION) for row in packet.get("records", [])
                if (row.get("item_key"), row.get("effect"), row.get("source_version"),
                    row.get("context_sha256"), row.get("call_count")) in actual}
    except (KeyError, TypeError, ValueError):
        return set()
