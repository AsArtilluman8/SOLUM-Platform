#!/usr/bin/env python3
"""Summarize selected UE5.1.1 lifecycle/ribbon source requirements for all 50.

This is saved-source analysis. It does not claim UE runtime, SOLUM execution,
visual parity, or original UE5.0 behavior.
"""
from __future__ import annotations

from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile


ATTRIBUTE = re.compile(r'Name="([^"]+)"')
RIBBON_CLASS = "/Script/Niagara.NiagaraRibbonRendererProperties"
RIBBON_SOURCE_COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
SPAWN_RATE_BODY = re.compile(
    r'^void SpawnRate_([A-Za-z0-9_]+)_Func_\(inout FSimulationContext Context\)\s*\{',
    re.MULTILINE)
SPAWN_RATE_REQUIRED_FORMULA = (
    "Reciprocal(", ".SpawnRemainder", "Engine.DeltaTime", "floor(",
    ".LoopedAge >=", ".SpawnOutputInfo =", "HasSpawnedThisFrame =")
EMITTER_STATE_BODY = re.compile(
    r'^void EmitterState_([A-Za-z0-9_]+)_Func_\(inout FSimulationContext Context\)\s*\{',
    re.MULTILINE)
SPAWN_BURST_BODY = re.compile(
    r'^void (SpawnBurst_Instantaneous[0-9]*_[A-Za-z0-9_]+_Func_)\(inout FSimulationContext Context\)\s*\{',
    re.MULTILINE)
SPAWN_BURST_OUTPUT = re.compile(r'Context\.Map\.([A-Za-z0-9_]+)\.(SpawnBurst_Instantaneous[0-9]*)\.SpawnBurst\s*=')
EMITTER_UPDATE_OUTPUT_GUID = "3BF0B8D04A099337B629A3B726579754"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def compiled_systems(archive: Path) -> dict[str, dict]:
    systems = {}
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            if not (member.isfile() and member.name.startswith("stage2/systems/")
                    and member.name.endswith(".json")):
                continue
            doc = json.load(stream.extractfile(member))
            path = doc["system_path"]
            if path in systems:
                raise ValueError("DUPLICATE_COMPILED_SYSTEM:" + path)
            systems[path] = doc
    return systems


def graph_to_compiled_omissions(requirements: dict, compiled: dict,
                                graph_archive: Path) -> dict:
    """Join selected emitter-update calls to their actual output and compiled body.

    This narrows an omission boundary; graph reachability is not UE execution.
    """
    if file_sha256(graph_archive) != requirements["authority"]["editor_export_archive_sha256"]:
        raise ValueError("SOURCE_GRAPH_ARCHIVE_HASH_MISMATCH")
    rate_by_effect = {row["effect"]: row for row in compiled["spawn_rate_compiled"]["per_effect"]}
    burst_by_effect = {row["effect"]: row for row in compiled["spawn_burst_compiled"]["per_effect"]}
    graph_requests = {}
    for effect in requirements["effects"]:
        path = effect["asset_path"]
        emitter_names = {row["instance"]: row["name"] for row in effect["emitters"]}
        rate_present = ({row["name"] for row in effect["emitters"]}
                        - set(rate_by_effect.get(path, {}).get("absent_hlsl_names", [])))
        burst_present = {name.casefold() for name in burst_by_effect[path]["function_names"]}
        for stage in effect["stages"]:
            if stage["usage"] != "EmitterUpdateScript" or stage["owner"] not in emitter_names:
                continue
            owner = emitter_names[stage["owner"]]
            for call in stage["module_calls"]:
                function = call["function_display_name"]
                if function == "SpawnRate":
                    kind = "RATE"
                    is_compiled = owner in rate_present
                elif function.startswith("SpawnBurst_Instantaneous"):
                    kind = "BURST"
                    is_compiled = (function + "_" + owner + "_Func_").casefold() in burst_present
                else:
                    continue
                graph_requests.setdefault("export/" + stage["graph_file"], []).append(
                    (path, owner, call["node_guid"], kind, is_compiled, effect["saved_engine"],
                     stage["script_key"].split("@", 1)[0], stage["usage_id"]))

    counts = Counter()
    absent_by_effect = {}
    seen_graphs = set()
    with tarfile.open(graph_archive, "r|gz") as stream:
        for member in stream:
            if member.name not in graph_requests:
                continue
            graph = json.load(stream.extractfile(member))
            seen_graphs.add(member.name)
            nodes = graph["nodes"]
            by_guid = {node["guid"]: node for node in nodes}
            by_index = {node["index"]: node for node in nodes}
            outputs = []
            for node in nodes:
                if node["class"] != "NiagaraNodeOutput":
                    continue
                props = {row["name"]: row["value_ue_text"]
                         for row in node["native_properties"]["properties"]}
                if props.get("ScriptType") == "EmitterUpdateScript" and props.get("ScriptTypeId") == "0" * 32:
                    outputs.append(node)
            if len(outputs) != 1:
                raise ValueError("EMITTER_UPDATE_OUTPUT_AMBIGUOUS:" + member.name)
            reachable = set()
            pending = [outputs[0]["index"]]
            while pending:
                index = pending.pop()
                if index in reachable:
                    continue
                reachable.add(index)
                for pin in by_index[index]["pins"]:
                    if pin["direction"] == "INPUT":
                        pending.extend(int(key.split(":", 1)[0])
                                       for key in pin.get("linked_pin_keys", []))
            for path, owner, guid, kind, is_compiled, version, script, usage_id in graph_requests[member.name]:
                if graph["script_path"] != script or usage_id != "0" * 32:
                    raise ValueError("SELECTED_GRAPH_STAGE_IDENTITY_CHANGED:" + member.name)
                node = by_guid.get(guid)
                if node is None:
                    raise ValueError("SELECTED_NODE_GUID_MISSING:" + member.name + ":" + guid)
                props = {row["name"]: row["value_ue_text"]
                         for row in node["native_properties"]["properties"]}
                if node["index"] not in reachable or props.get("bIsNodeEnabled") != "True":
                    raise ValueError("SELECTED_CALL_NOT_ENABLED_ON_OUTPUT:" + member.name + ":" + guid)
                state = "COMPILED" if is_compiled else "ABSENT_IN_COMPILED_HLSL"
                counts[kind + ":" + state] += 1
                counts[kind + ":" + state + ":" + version] += 1
                counts[kind + ":user_set_enabled:" + props.get("bUserSetEnabledState", "UNKNOWN")
                       + ":" + state] += 1
                if not is_compiled:
                    absent_by_effect.setdefault(path, []).append({"owner": owner, "kind": kind,
                                                                   "node_guid": guid})
    if seen_graphs != set(graph_requests):
        raise ValueError("SELECTED_GRAPH_FILES_MISSING")
    if any(counts[key] != value for key, value in {
            "RATE:COMPILED": 130, "RATE:ABSENT_IN_COMPILED_HLSL": 61,
            "BURST:COMPILED": 221, "BURST:ABSENT_IN_COMPILED_HLSL": 60}.items()):
        raise ValueError("GRAPH_COMPILED_CALL_COUNTS_CHANGED")
    return {"status": "OUTPUT_REACHABILITY_PROVEN_COMPILER_OMISSION_CAUSE_UNASSESSED",
            "graph_archive_sha256": requirements["authority"]["editor_export_archive_sha256"],
            "counts": dict(sorted(counts.items())),
            "selected_output_reachable": 472,
            "selected_enabled": 472,
            "omitted_by_effect": absent_by_effect,
            "limits": ["Reachability proves selected graph wiring, not that UE compiled or executed the call",
                       "Missing calls may be compiler selection/pruning or source-version reconciliation; exact cause is not proven",
                       "Stored positive SpawnRate is not necessarily the final runtime input"]}


def post_compile_graph_reachability(requirements: dict, supplement_archive: Path) -> dict:
    """Verify that the saved post-compile graph-pin snapshot still links calls.

    This does not prove the compiler translated this particular graph snapshot.
    """
    expected = {}
    for effect in requirements["effects"]:
        for stage in effect["stages"]:
            if stage["usage"] != "EmitterUpdateScript":
                continue
            for call in stage["module_calls"]:
                name = call["function_display_name"]
                if name == "SpawnRate" or name.startswith("SpawnBurst_Instantaneous"):
                    expected.setdefault(stage["script_key"], []).append(call["node_guid"])
    seen = set()
    counts = Counter()
    with tarfile.open(supplement_archive, "r:gz") as archive:
        with gzip.GzipFile(fileobj=archive.extractfile("stage2/selected_graph_pins.jsonl.gz")) as stream:
            for line in stream:
                graph = json.loads(line)
                key = graph["graph_key"]
                if key not in expected:
                    continue
                if key in seen:
                    raise ValueError("DUPLICATE_POST_COMPILE_GRAPH:" + key)
                seen.add(key)
                nodes = {node["index"]: node for node in graph["nodes"]}
                by_guid = {node["guid"]: node for node in graph["nodes"]}
                outputs = [node for node in graph["nodes"]
                           if node["class_name"] == "NiagaraNodeOutput"
                           and node["guid"] == EMITTER_UPDATE_OUTPUT_GUID]
                if len(outputs) != 1:
                    raise ValueError("POST_COMPILE_EMITTER_UPDATE_OUTPUT_AMBIGUOUS:" + key)
                reachable = set()
                pending = [outputs[0]["index"]]
                while pending:
                    index = pending.pop()
                    if index in reachable:
                        continue
                    reachable.add(index)
                    for pin in nodes[index]["pins"]:
                        if pin["direction"] == "INPUT":
                            pending.extend(int(link.split(":", 1)[0])
                                           for link in pin["linked_pin_keys"])
                for guid in expected[key]:
                    node = by_guid.get(guid)
                    if node is None or node["index"] not in reachable:
                        raise ValueError("POST_COMPILE_SELECTED_CALL_DISCONNECTED:" + key + ":" + guid)
                    counts["selected_call_reachable"] += 1
                counts["script_graphs"] += 1
    if seen != set(expected) or counts != {"script_graphs": 366, "selected_call_reachable": 472}:
        raise ValueError("POST_COMPILE_GRAPH_BATCH_IDENTITY_CHANGED")
    return {"status": "POST_COMPILE_GRAPH_REACHABILITY_PROVEN_TRANSLATION_OMISSION_CAUSE_UNASSESSED",
            "counts": dict(sorted(counts.items())),
            "source": "saved UE5.1.1 stage2/selected_graph_pins.jsonl.gz after request-compile",
            "limits": ["Post-compile graph pins are still not the actual compiler traversal receipt",
                       "UE5.0 authored behavior and runtime execution remain unproven"]}


def analyze(requirements: dict, systems: dict[str, dict]) -> dict:
    effects = requirements["effects"]
    expected = {effect["asset_path"] for effect in effects}
    if len(expected) != 50 or set(systems) != expected:
        raise ValueError("SYSTEM_ROOT_SET_MISMATCH")
    lifecycle, burst, rate, ribbon_counts = Counter(), Counter(), Counter(), Counter()
    ribbon_rows, missing_rate_rows, per_effect = [], [], {}
    compiled_rate, compiled_state, omitted_rate, compiled_burst = Counter(), Counter(), Counter(), Counter()
    compiled_rate_rows = []
    compiled_state_rows = []
    compiled_burst_rows = []
    for effect in effects:
        path = effect["asset_path"]
        local_lifecycle, local_burst, local_rate = Counter(), Counter(), Counter()
        for call in effect["lifecycle_source_selection"]:
            script = call["script"].split("@", 1)[0]
            selected = call["static_inputs"]
            if script.endswith("EmitterState.EmitterState"):
                mode = selected["Life Cycle Mode"]["choice"]
                local_lifecycle["total"] += 1
                local_lifecycle["life:" + mode] += 1
                if mode == "Self":
                    for name in ("Loop Behavior", "UseLoopDelay", "Inactive Response"):
                        local_lifecycle[name + ":" + selected[name]["choice"]] += 1
                elif mode != "System":
                    raise ValueError("UNKNOWN_LIFECYCLE_MODE:" + mode)
            elif script.endswith("SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"):
                local_burst["total"] += 1
                local_burst["version:" + call["script"].rsplit("@", 1)[-1]] += 1
                local_burst["probability:" + selected["Use Spawn Probability"]["choice"]] += 1
                if "UseLoopCountLimit" in selected:
                    local_burst["loop_count_limit:" + selected["UseLoopCountLimit"]["choice"]] += 1
        lifecycle.update(local_lifecycle)
        burst.update(local_burst)
        for stage in effect["stages"]:
            for call in stage["module_calls"]:
                if call["script_path"] != "/Niagara/Modules/Emitter/SpawnRate.SpawnRate":
                    continue
                local_rate["total"] += 1
                choices = call["source_selection"]["static_choices"].values()
                probability = [item["choice"] for item in choices
                               if item["parameter"] == "Use Spawn Probability"]
                if probability != ["false"]:
                    raise ValueError("UNASSESSED_SPAWN_RATE_STATIC_BRANCH:" + stage["owner"])
                local_rate["probability:false"] += 1
                stored = [row for row in stage["source_stored_parameters"]
                          if row["name"].endswith(".SpawnRate.SpawnRate")]
                if len(stored) == 1 and stored[0].get("value_status") == "NATIVE_TYPED_STORED_VALUE":
                    local_rate["typed_stored_rate"] += 1
                elif not stored:
                    local_rate["rate_not_in_stored_ri"] += 1
                    missing_rate_rows.append({"effect": path, "emitter": stage["owner"],
                                              "reason": "RATE_NOT_IN_STORED_RI_FINAL_INPUT_UNKNOWN"})
                else:
                    raise ValueError("AMBIGUOUS_SPAWN_RATE_STORED_INPUT:" + stage["owner"])
        rate.update(local_rate)
        after = systems[path]["after"]
        selected_rate_names = {emitter["name"] for emitter in effect["emitters"]
                               for stage in effect["stages"]
                               if stage["owner"] == emitter["instance"]
                               for call in stage["module_calls"]
                               if call["script_path"] == "/Niagara/Modules/Emitter/SpawnRate.SpawnRate"}
        if len(selected_rate_names) != local_rate["total"]:
            raise ValueError("SPAWN_RATE_OWNER_NOT_UNIQUE:" + path)
        system_updates = [row for row in after if row["usage"] == "SystemUpdateScript"]
        if len(system_updates) != 1:
            raise ValueError("SPAWN_RATE_SYSTEM_UPDATE_COUNT_CHANGED:" + path)
        update = system_updates[0]
        expected_stage = [stage for stage in effect["stages"]
                          if stage["usage"] == "SystemUpdateScript"]
        code = update["vm_fields"].get("LastHlslTranslation", "")
        if (len(expected_stage) != 1 or update["compile_status"] != "NCS_UpToDate" or
                not update["source_synchronized"] or
                hashlib.sha256(code.encode()).hexdigest() !=
                expected_stage[0]["current_compiled_source"]["code"]["LastHlslTranslation"]["sha256"]):
            raise ValueError("SPAWN_RATE_COMPILED_IDENTITY_CHANGED:" + path)
        compiled_names = set()
        for match in SPAWN_RATE_BODY.finditer(code):
            name = match.group(1)
            if name in compiled_names or name not in selected_rate_names:
                raise ValueError("SPAWN_RATE_COMPILED_OWNER_MISMATCH:" + path + ":" + name)
            compiled_names.add(name)
            body_end = code.find("\n}\n", match.end())
            if body_end < 0 or "SpawnRate_" + name + "_Func_(Context);" not in code:
                raise ValueError("SPAWN_RATE_COMPILED_CALL_MISSING:" + path + ":" + name)
            body = code[match.start():body_end]
            if any(term not in body for term in SPAWN_RATE_REQUIRED_FORMULA):
                raise ValueError("SPAWN_RATE_COMPILED_FORMULA_CHANGED:" + path + ":" + name)
            attribute = 'Name="' + name + '.SpawnRate.SpawnOutputInfo"'
            if attribute not in update["vm_fields"].get("Attributes", ""):
                raise ValueError("SPAWN_RATE_COMPILED_OUTPUT_UNBOUND:" + path + ":" + name)
        missing_names = sorted(selected_rate_names - compiled_names)
        for name in missing_names:
            emitter = next((row for row in effect["emitters"] if row["name"] == name), None)
            stages = [row for row in effect["stages"]
                      if emitter is not None and row["owner"] == emitter["instance"]]
            rate_calls = [call for stage in stages for call in stage["module_calls"]
                          if call["script_path"] == "/Niagara/Modules/Emitter/SpawnRate.SpawnRate"]
            if emitter is None or len(rate_calls) != 1:
                raise ValueError("SPAWN_RATE_OMITTED_OWNER_AMBIGUOUS:" + path + ":" + name)
            omitted_rate["enabled:" + str(emitter["enabled"])] += 1
            omitted_rate["simulation:" + emitter["sim_target"]] += 1
            omitted_rate["has_particle_spawn:" + str(any("ParticleSpawn" in stage["usage"]
                                                          for stage in stages))] += 1
            omitted_rate["has_renderer:" + str(emitter["renderer_count"] > 0)] += 1
            omitted_rate["node_enabled:" + rate_calls[0]["node_enabled"]] += 1
            stored_rate = [row for stage in stages for row in stage["source_stored_parameters"]
                           if row["name"].endswith(".SpawnRate.SpawnRate")]
            if len(stored_rate) != 1 or stored_rate[0].get("value_status") != "NATIVE_TYPED_STORED_VALUE":
                raise ValueError("SPAWN_RATE_OMITTED_STORED_RATE_UNASSESSED:" + path + ":" + name)
            omitted_rate["stored_rate_positive:" + str(float(stored_rate[0]["value"]) > 0)] += 1
        version = effect["saved_engine"]
        compiled_rate["selected:" + version] += len(selected_rate_names)
        compiled_rate["compiled:" + version] += len(compiled_names)
        compiled_rate["not_in_system_update_hlsl:" + version] += len(missing_names)
        if selected_rate_names:
            compiled_rate_rows.append({"effect": path, "saved_engine": version,
                                       "selected": len(selected_rate_names),
                                       "compiled_called_and_output_bound": len(compiled_names),
                                       "absent_hlsl_names": missing_names,
                                       "system_update_hlsl_sha256": hashlib.sha256(code.encode()).hexdigest()})
        selected_state = {}
        compiled_owner_by_instance = {row["instance"]: row["name"] for row in effect["emitters"]}
        for selected in effect["lifecycle_source_selection"]:
            if selected["script"].split("@", 1)[0].endswith("EmitterState.EmitterState"):
                owner = compiled_owner_by_instance.get(selected["owner"])
                if owner is None:
                    raise ValueError("EMITTER_STATE_SELECTED_INSTANCE_UNKNOWN:" + path)
                if owner in selected_state:
                    raise ValueError("EMITTER_STATE_DUPLICATE_SELECTED_OWNER:" + path + ":" + owner)
                selected_state[owner] = selected["static_inputs"]["Life Cycle Mode"]["choice"]
        bodies = {}
        for match in EMITTER_STATE_BODY.finditer(code):
            owner = match.group(1)
            selected_owner = next((name for name in selected_state if name.casefold() == owner.casefold()), None)
            if owner in bodies or selected_owner is None:
                raise ValueError("EMITTER_STATE_COMPILED_OWNER_MISMATCH:" + path + ":" + owner)
            body_end = code.find("\n}\n", match.end())
            if body_end < 0 or "EmitterState_" + owner + "_Func_(Context);" not in code:
                raise ValueError("EMITTER_STATE_COMPILED_CALL_MISSING:" + path + ":" + owner)
            body = code[match.start():body_end]
            if "EmitterChangeState" not in body or "Engine.DeltaTime" not in body:
                raise ValueError("EMITTER_STATE_COMPILED_REQUIRED_OP_MISSING:" + path + ":" + owner)
            if selected_state[selected_owner] == "System":
                required = ("System.LoopCount", "System.CurrentLoopDuration")
            else:
                required = ("LoopCountIncreased", "CurrentLoopDuration")
            if any(term not in body for term in required):
                raise ValueError("EMITTER_STATE_COMPILED_BRANCH_MISMATCH:" + path + ":" + owner)
            bodies[owner] = hashlib.sha256(body.encode()).hexdigest()
            compiled_state["compiled:" + effect["saved_engine"]] += 1
            compiled_state["life:" + selected_state[selected_owner]] += 1
        if {name.casefold() for name in bodies} != {name.casefold() for name in selected_state}:
            raise ValueError("EMITTER_STATE_SELECTED_COMPILED_MISMATCH:" + path)
        compiled_state_rows.append({"effect": path, "saved_engine": effect["saved_engine"],
                                    "selected": len(selected_state), "bound": len(bodies),
                                    "body_sha256_by_emitter": bodies,
                                    "system_update_hlsl_sha256": hashlib.sha256(code.encode()).hexdigest()})
        burst_bodies = []
        for match in SPAWN_BURST_BODY.finditer(code):
            function = match.group(1)
            body_end = code.find("\n}\n", match.end())
            if body_end < 0 or function + "(Context);" not in code:
                raise ValueError("SPAWN_BURST_COMPILED_CALL_MISSING:" + path + ":" + function)
            body = code[match.start():body_end]
            outputs = SPAWN_BURST_OUTPUT.findall(body)
            if len(outputs) != 1 or not all(term in body for term in (
                    "NiagaraSpawnInfo", ".Count =", ".InterpStartDt =", ".IntervalDt =", ".SpawnGroup =")):
                raise ValueError("SPAWN_BURST_COMPILED_OUTPUT_MISSING:" + path + ":" + function)
            owner, module = outputs[0]
            if 'Name="' + owner + '.' + module + '.SpawnBurst"' not in update["vm_fields"].get("Attributes", ""):
                raise ValueError("SPAWN_BURST_COMPILED_ATTRIBUTE_MISSING:" + path + ":" + function)
            burst_bodies.append(function)
        if len(burst_bodies) > local_burst["total"]:
            raise ValueError("SPAWN_BURST_COMPILED_EXCEEDS_SELECTED:" + path)
        compiled_burst["selected:" + effect["saved_engine"]] += local_burst["total"]
        compiled_burst["compiled_called_and_bound:" + effect["saved_engine"]] += len(burst_bodies)
        compiled_burst["selected_not_compiled:" + effect["saved_engine"]] += local_burst["total"] - len(burst_bodies)
        compiled_burst_rows.append({"effect": path, "saved_engine": effect["saved_engine"],
                                    "selected": local_burst["total"], "compiled_called_and_bound": len(burst_bodies),
                                    "function_names": burst_bodies})
        local_ribbons = 0
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if renderer["class"] != RIBBON_CLASS or props.get("bIsEnabled") != "True":
                    continue
                local_ribbons += 1
                scripts = [row for row in after
                           if row["path"].startswith(emitter["instance"] + ".")
                           and row["usage"] in ("ParticleSpawnScriptInterpolated",
                                                "ParticleSpawnScript", "ParticleUpdateScript")]
                if len(scripts) != 2 or not all(row.get("source_synchronized") for row in scripts):
                    raise ValueError("RIBBON_SCRIPT_NOT_SYNCHRONIZED:" + emitter["instance"])
                attrs = set().union(*(set(ATTRIBUTE.findall(str(row.get("vm_fields", {}).get("Attributes", ""))))
                                      for row in scripts))
                if not {"Position", "NormalizedAge"} <= attrs:
                    raise ValueError("RIBBON_REQUIRED_ATTRIBUTE_MISSING:" + emitter["instance"])
                has_id = "RibbonID" in attrs
                has_order = "RibbonLinkOrder" in attrs
                id_source = "bBindingExistsOnSource=True" in props.get("RibbonIdBinding", "")
                order_source = "bBindingExistsOnSource=True" in props.get("RibbonLinkOrderBinding", "")
                if has_id != id_source or has_order != order_source:
                    raise ValueError("RIBBON_SOURCE_COMPILED_BINDING_MISMATCH:" + emitter["instance"])
                if props.get("FacingMode") != "Screen":
                    raise ValueError("UNASSESSED_RIBBON_FACING:" + emitter["instance"])
                row = {"effect": path, "pack": effect["pack"], "emitter": emitter["instance"],
                       "renderer": renderer["path"],
                       "local_space": emitter["simulation_properties"].get("bLocalSpace") == "True",
                       "compiled_position": True, "compiled_normalized_age": True,
                       "compiled_ribbon_id": has_id, "compiled_link_order": has_order,
                       "sort_requirement": "LINK_ORDER" if has_order else "NORMALIZED_AGE_FALLBACK",
                       "group_requirement": "RIBBON_ID" if has_id else "SINGLE_RIBBON_FALLBACK",
                       "facing_requirement": "CURRENT_VIEW_SCREEN"}
                ribbon_rows.append(row)
                ribbon_counts["total"] += 1
                ribbon_counts["pack:" + effect["pack"]] += 1
                ribbon_counts["sort:" + row["sort_requirement"]] += 1
                ribbon_counts["group:" + row["group_requirement"]] += 1
                ribbon_counts["local_space:" + str(row["local_space"])] += 1
        per_effect[path] = {"emitter_state": dict(local_lifecycle),
                            "spawn_burst": dict(local_burst), "spawn_rate": dict(local_rate),
                            "active_ribbons": local_ribbons}
    if (lifecycle["total"] != 371 or burst["total"] != 281 or rate["total"] != 191
            or ribbon_counts["total"] != 19):
        raise ValueError("SELECTED_CALL_COUNTS_CHANGED")
    if sum(row["active_ribbons"] for row in per_effect.values()) != ribbon_counts["total"]:
        raise ValueError("RIBBON_EFFECT_COUNT_MISMATCH")
    if (sum(value for key, value in compiled_rate.items() if key.startswith("compiled:")) != 130 or
            sum(value for key, value in compiled_rate.items()
                if key.startswith("not_in_system_update_hlsl:")) != 61):
        raise ValueError("SPAWN_RATE_COMPILED_BATCH_COUNT_CHANGED")
    if sum(value for key, value in compiled_state.items() if key.startswith("compiled:")) != 371:
        raise ValueError("EMITTER_STATE_COMPILED_BATCH_COUNT_CHANGED")
    if (sum(value for key, value in compiled_burst.items() if key.startswith("compiled_called_and_bound:")) != 221 or
            sum(value for key, value in compiled_burst.items() if key.startswith("selected_not_compiled:")) != 60):
        raise ValueError("SPAWN_BURST_COMPILED_BATCH_COUNT_CHANGED")
    return {"status": "SOURCE_SELECTED_BEHAVIOR_REQUIREMENTS_ONLY",
            "scope": "50 selected UE5.1.1 effects; enabled emitter and renderer paths only",
            "counts": {"emitter_state": dict(sorted(lifecycle.items())),
                       "spawn_burst": dict(sorted(burst.items())),
                       "spawn_rate": dict(sorted(rate.items())),
                       "ribbon": dict(sorted(ribbon_counts.items()))},
            "per_effect": per_effect,
            "missing_rate_rows": missing_rate_rows,
            "spawn_rate_compiled": {
                "status": "COMPILED_CALL_AND_OUTPUT_BOUND_NOT_FULL_UE_BEHAVIOR",
                "counts": dict(sorted(compiled_rate.items())),
                "omitted_selected_owner_classification": dict(sorted(omitted_rate.items())),
                "per_effect": compiled_rate_rows,
                "source_consumer": "UE5.1.1 NiagaraSystem.cpp:3200-3230; NiagaraSystemSimulation.cpp:2053-2080; NiagaraEmitterInstance.cpp:1362-1375,1751-1769",
                "limits": ["61 graph-selected calls lack a named compiled SystemUpdate HLSL body despite enabled CPU emitters, active SpawnRate nodes, positive stored rates, ParticleSpawn stages and renderers; exact compiler/selection omission cause is UNASSESSED, not presumed inactive",
                           "UE5.0 saved version semantics are not proven by UE5.1.1 compiled output",
                           "Dynamic SpawnRate inputs, owner activation and nested FloatFromCurve remain separate requirements"]},
            "emitter_state_compiled": {
                "status": "COMPILED_BRANCH_AND_CALL_BOUND_NOT_FULL_UE_BEHAVIOR",
                "counts": dict(sorted(compiled_state.items())), "per_effect": compiled_state_rows,
                "limits": ["Compiled UE5.1.1 output does not prove original UE5.0 semantics",
                           "Host inputs, static value binding, nested dynamics, and runtime activation remain separate requirements"]},
            "spawn_burst_compiled": {
                "status": "COMPILED_CALL_AND_OUTPUT_BOUND_NOT_FULL_UE_BEHAVIOR",
                "counts": dict(sorted(compiled_burst.items())), "per_effect": compiled_burst_rows,
                "limits": ["60 graph-selected UE5.0-saved calls lack compiled SystemUpdate bodies; exact omission cause and owner-level alignment remain UNASSESSED",
                           "Saved graph selection and compiled UE5.1.1 output do not prove original UE5.0 behavior or dynamic inputs"]},
            "ribbon_rows": ribbon_rows,
            "ribbon_ue_source": {"commit": RIBBON_SOURCE_COMMIT,
                                 "binding": "NiagaraRibbonRendererProperties.cpp:314-357",
                                 "sort_and_group": "NiagaraRendererRibbons.cpp:1582-1648",
                                 "position_sort_minimum": "NiagaraRendererRibbons.cpp:893",
                                 "view_dependent_facing": "NiagaraRendererRibbons.cpp:1948-1953,1991-1995"},
            "limits": ["Compiled attributes and source bindings are not runtime ribbon geometry receipts",
                       "Typed rapid-iteration values are stored parameters, not final dynamic inputs or execution",
                       "Selected static branches are not final dynamic input values or owner/host activation",
                       "Material shader selection/cook result is still unknown",
                       "No SOLUM execution, visual parity, or original UE5.0 behavior proven"]}


def main() -> None:
    if len(sys.argv) not in (3, 4):
        raise SystemExit("usage: ue_stage2_selected_lifecycle_ribbon.py REQUIREMENTS_JSON SUPPLEMENT_TAR_GZ [GRAPH_TAR_GZ]")
    requirements_path, archive_path = map(Path, sys.argv[1:3])
    original = requirements_path.read_bytes()
    requirements = json.loads(original)
    if file_sha256(archive_path) != requirements["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("COMPILED_ARCHIVE_HASH_MISMATCH")
    result = analyze(requirements, compiled_systems(archive_path))
    if len(sys.argv) == 4:
        result["graph_to_compiled_omissions"] = graph_to_compiled_omissions(
            requirements, result, Path(sys.argv[3]))
        result["post_compile_graph_reachability"] = post_compile_graph_reachability(
            requirements, archive_path)
    requirements["stage2_selected_lifecycle_ribbon_contract"] = result
    # Same canonical ledger; stage2_completion_gate remains NOT_CLOSED.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=requirements_path.parent,
                                     prefix=".stage2-selected-", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(requirements, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    if requirements_path.read_bytes() != original:
        temporary.unlink()
        raise ValueError("CANONICAL_LEDGER_CHANGED_DURING_ANALYSIS")
    os.replace(temporary, requirements_path)
    print(json.dumps({"status": result["status"], "counts": result["counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
