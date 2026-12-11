#!/usr/bin/env python3
"""Stream the saved UE Editor export into an ALL50 source-behavior worklist.

This establishes selected stage/output reachability, not Niagara execution parity.
Unknown branch selection, native modules, and missing source remain explicit.
"""

import argparse
import base64
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import struct
import tarfile


ZERO_VERSION = "0" * 32
RENDERER_FIELD = re.compile(
    r"Material|Mesh|Ribbon|Sprite|Binding|SubImage|Facing|Sort|SourceMode|Pivot|Visibility|"
    r"MotionVector|bIsEnabled|RendererVisibility|CameraDistance|Cutout|Alignment|Axis|UV|Width",
    re.IGNORECASE)
EMITTER_FIELD = {"bLocalSpace", "bDeterminism", "RandomSeed", "bInterpolatedSpawning",
                 "SimTarget", "EventHandlerScriptProps", "bRequiresPersistentIDs", "bCombineEventSpawn",
                 "bLimitDeltaTime", "MaxDeltaTimePerTick", "bGpuAlwaysRunParticleUpdateScript"}
RI_ENTRY = re.compile(r'Offset=(\d+),Name="([^"]+)",TypeDefHandle=\(RegisteredTypeIndex=(\d+)\)')
RI_TARGET = re.compile(r"\.(?:EmitterState|SpawnBurst_Instantaneous)\d*\.")
STORE_FORMATS = {"NiagaraFloat": "f", "NiagaraInt32": "i", "NiagaraBool": "i",
                 "Vector2f": "2f", "Vector3f": "3f", "Vector4f": "4f",
                 "Quat4f": "4f", "LinearColor": "4f", "NiagaraPosition": "3f",
                 "NiagaraMatrix": "16f"}


def properties(obj):
    return {p.get("name"): p.get("value_ue_text") for p in
            obj.get("native_properties", {}).get("properties", [])}


def stage_output_usage(usage):
    return "ParticleSpawnScript" if usage == "ParticleSpawnScriptInterpolated" else usage


def decode_parameter_store(store, targets=None):
    """Use the native export's GetType/GetSizeInBytes, not registry-index guesses.

    Store values are authored defaults, NOT final overrides/compiled values.
    Preserve unknown types and do not interpret DI/UObject offsets as byte offsets.
    """
    raw = base64.b64decode(store["parameter_bytes_base64"], validate=True)
    rows = []
    for var in store["variables"]:
        name = var["name"]
        if targets and not (targets.search(name) if hasattr(targets, "search")
                            else any(target in name for target in targets)):
            continue
        row = dict(var)
        if var.get("data_interface") or var.get("uobject"):
            resources = store.get("data_interfaces" if var.get("data_interface") else "objects", [])
            row["resource"] = resources[var["offset"]] if 0 <= var["offset"] < len(resources) else None
            row["value_status"] = "RESOURCE_REFERENCE" if row["resource"] else "RESOURCE_OFFSET_UNRESOLVED"
        else:
            offset, size = var["offset"], var["size"]
            if offset < 0 or size < 0 or offset + size > len(raw):
                raise ValueError("TYPED_STORE_RANGE_INVALID:" + name)
            data = raw[offset:offset + size]
            row["raw_le_hex"] = data.hex()
            row["byte_count"] = size
            fmt = STORE_FORMATS.get(var["type"])
            if fmt is None:
                row["value_status"] = "TYPE_LAYOUT_UNKNOWN"
            elif struct.calcsize("<" + fmt) != size:
                raise ValueError("TYPED_STORE_SIZE_MISMATCH:" + name)
            else:
                values = struct.unpack("<" + fmt, data)
                row["value"] = values[0] if len(values) == 1 else list(values)
                row["value_status"] = "NATIVE_TYPED_STORED_VALUE"
                # NiagaraBool is retained as exact int32 bits, not Python bool.
        row["execution_limit"] = "STORED_PARAMETER_NOT_FINAL_BINDING_OR_EXECUTION"
        rows.append(row)
    return rows


def target_rapid_iteration(script):
    """Prefer typed native store; legacy fixtures retain unknown raw bytes."""
    store = script.get("rapid_iteration", {})
    if "variables" in store and "parameter_bytes_base64" in store:
        return decode_parameter_store(store, RI_TARGET)
    props = properties({"native_properties": script.get("rapid_iteration", {})})
    offsets = sorted(RI_ENTRY.findall(props.get("SortedParameterOffsets", "")),
                     key=lambda row: int(row[0]))
    raw = props.get("ParameterData", "")
    data = [int(x) for x in re.findall(r"\d+", raw)] if raw else []
    if any(x > 255 for x in data):
        raise ValueError("RI_BYTE_OUT_OF_RANGE")
    rows = []
    for index, (start_text, name, type_index) in enumerate(offsets):
        if not RI_TARGET.search(name):
            continue
        start = int(start_text)
        end = int(offsets[index + 1][0]) if index + 1 < len(offsets) else len(data)
        if not (0 <= start < end <= len(data)):
            raise ValueError(f"RI_OFFSET_INVALID:{name}:{start}:{end}:{len(data)}")
        value = bytes(data[start:end])
        rows.append({"name": name, "registered_type_index": int(type_index),
                     "raw_le_hex": value.hex(), "byte_count": len(value),
                     "float32_le_if_scalar": struct.unpack("<f", value)[0] if len(value) == 4 else None,
                     "int32_le_if_scalar": struct.unpack("<i", value)[0] if len(value) == 4 else None,
                     "decode_limit": "TYPE_REGISTRY_NOT_EXPORTED"})
    return rows


def graph_summary(doc):
    nodes = doc.get("nodes", [])
    by_pin = {p.get("key"): (n, p) for n in nodes for p in n.get("pins", [])}
    deps = {d.get("node_guid"): d for d in doc.get("function_dependencies", [])}
    outputs = {}
    for output in nodes:
        if output.get("class") != "NiagaraNodeOutput":
            continue
        op = properties(output)
        usage = op.get("ScriptType")
        if not usage:
            continue
        seen = set()
        ordered = []
        unresolved_links = []

        def visit(pin_key):
            if pin_key not in by_pin:
                unresolved_links.append(pin_key)
                return
            node, pin = by_pin[pin_key]
            key = node.get("index")
            if key in seen:
                return
            seen.add(key)
            for inp in node.get("pins", []):
                if inp.get("direction") == "INPUT":
                    for source_key in inp.get("linked_pin_keys", []):
                        visit(source_key)
            if node.get("class") == "NiagaraNodeFunctionCall":
                dep = deps.get(node.get("guid"))
                call_props = properties(node)
                ordered.append({
                    "node_guid": node.get("guid"),
                    "script_path": dep.get("script_path") if dep else None,
                    "selected_version": dep.get("selected_version") if dep else None,
                    "node_enabled": call_props.get("bIsNodeEnabled"),
                    "function_script": call_props.get("FunctionScript"),
                    "function_display_name": call_props.get("FunctionDisplayName"),
                    "native_signature": call_props.get("Signature"),
                    "pin_inputs": [{"name": p.get("name"), "default": p.get("default_value"),
                                    "links": p.get("linked_pin_keys", [])}
                                   for p in node.get("pins", []) if p.get("direction") == "INPUT"
                                   and (p.get("default_value") or p.get("linked_pin_keys"))],
                })

        for pin in output.get("pins", []):
            if pin.get("direction") == "INPUT":
                for source_key in pin.get("linked_pin_keys", []):
                    visit(source_key)
        reachable = [n for n in nodes if n.get("index") in seen]
        writes = sorted({p.get("name") for n in reachable
                         if n.get("class") == "NiagaraNodeParameterMapSet"
                         for p in n.get("pins", []) if p.get("direction") == "INPUT"
                         and p.get("name") not in ("Source", "Add") and p.get("name")})
        reads = sorted({p.get("name") for n in reachable
                        if n.get("class") == "NiagaraNodeParameterMapGet"
                        for p in n.get("pins", []) if p.get("direction") == "OUTPUT"
                        and p.get("name") not in ("Source", "Add") and p.get("name")})
        outputs.setdefault(usage, []).append({
            "usage_id": op.get("ScriptTypeId"),
            "function_calls_upstream_order": ordered,
            "reachable_node_count": len(seen),
            "reads": reads, "writes": writes,
            "unresolved_pin_links": sorted(set(unresolved_links)),
            "selection_limit": "GRAPH_REACHABLE_STATIC_BRANCHES_NOT_EVALUATED",
        })
    return {"script_path": doc.get("script_path"), "status": doc.get("status"),
            "resolved_version": doc.get("resolved_version"), "outputs": outputs,
            "function_dependencies": doc.get("function_dependencies", []),
            "node_classes": sorted({n.get("class") for n in nodes if n.get("class")})}


def build(directory):
    index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
    receipt = json.loads((directory / "execution_receipt.json").read_text(encoding="utf-8"))
    archive_name = "ue_editor_all50_export.tar.gz"
    archive = directory / archive_name
    if archive.stat().st_size != receipt["output_files"][archive_name]["bytes"]:
        raise ValueError("ARCHIVE_SIZE_MISMATCH")
    graph_files = {v["file"]: key for key, v in index["graphs"].items() if v.get("file")}
    root_files = {r["file"]: r for r in index["roots"]}
    graphs = {}
    systems = {}
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if not member.isfile() or (name not in graph_files and name not in root_files):
                continue
            doc = json.load(stream.extractfile(member))
            if name in graph_files:
                graphs[graph_files[name]] = graph_summary(doc)
            else:
                systems[name] = doc
    if len(systems) != 50:
        raise ValueError(f"ROOT_COUNT_MISMATCH:{len(systems)}")

    closure_cache = {}

    def nested_closure(key, visiting=frozenset()):
        if key in closure_cache:
            return closure_cache[key]
        if key in visiting:
            return {"keys": [], "unresolved": [f"CYCLE:{key}"]}
        graph = graphs.get(key)
        if not graph:
            status = index["graphs"].get(key, {}).get("status", "SOURCE_GRAPH_ABSENT")
            return {"keys": [], "unresolved": [f"{status}:{key}"]}
        paths = set()
        problems = set()
        outputs = graph.get("outputs", {})
        if len(outputs) != 1:
            problems.add(f"NESTED_OUTPUT_SELECTION_UNPROVEN:{key}")
        for output_group in outputs.values():
            for output in output_group:
                for call in output["function_calls_upstream_order"]:
                    if call.get("node_enabled") == "False":
                        continue
                    path = call.get("script_path")
                    version = call.get("selected_version") or ZERO_VERSION
                    if not path:
                        if call.get("function_script") == "None" and call.get("native_signature"):
                            category = ("DATA_INTERFACE_MEMBER_SIGNATURE_SEMANTICS_UNPROVEN"
                                        if "bMemberFunction=True" in call["native_signature"] else
                                        "SCRIPTLESS_NATIVE_SIGNATURE_SEMANTICS_UNPROVEN")
                        else:
                            category = "REACHABLE_NESTED_CALL_PATH_MISSING"
                        problems.add(f"{category}:{key}:{call['node_guid']}:"
                                     f"{call.get('function_display_name') or 'UNKNOWN'}")
                        continue
                    child = f"{path}@{version}"
                    paths.add(child)
                    deeper = nested_closure(child, visiting | {key})
                    paths.update(deeper["keys"])
                    problems.update(deeper["unresolved"])
        value = {"keys": sorted(paths), "unresolved": sorted(problems)}
        closure_cache[key] = value
        return value

    rows = []
    families = defaultdict(lambda: {"effects": set(), "stage_calls": 0, "versions": set()})
    unresolved = Counter()
    nested_unresolved = Counter()
    for root in index["roots"]:
        system = systems[root["file"]]
        stages = [("SYSTEM", s) for s in system.get("system_scripts", [])]
        emitters = []
        for emitter in system.get("emitters", []):
            selected_props = {p.get("name"): p.get("value_ue_text") for p in
                              emitter.get("selected_data", {}).get("properties", [])}
            renderer_contracts = []
            for renderer in emitter.get("renderers", []):
                selected_renderer = {p.get("name"): p.get("value_ue_text") for p in
                                     renderer.get("properties", []) if RENDERER_FIELD.search(p.get("name", ""))}
                renderer_contracts.append({"class": renderer.get("class"), "path": renderer.get("path"),
                                           "source_properties": selected_renderer,
                                           "omitted_property_names": [p.get("name") for p in renderer.get("properties", [])
                                                                      if not RENDERER_FIELD.search(p.get("name", ""))],
                                           "semantic_status": "SOURCE_SEMANTICS_UNKNOWN"})
            emitters.append({"instance": emitter.get("instance"), "name": emitter.get("name"),
                             "enabled": emitter.get("enabled"), "selected_version": emitter.get("selected_version"),
                             "renderer_count": len(renderer_contracts), "renderers": renderer_contracts,
                             "simulation_properties": {name: selected_props.get(name) for name in sorted(EMITTER_FIELD)
                                                       if name in selected_props},
                             "selected_data_omitted_property_names": sorted(set(selected_props) - EMITTER_FIELD),
                             "sim_target": selected_props.get("SimTarget")})
            if emitter.get("enabled"):
                stages.extend((emitter.get("instance"), s) for s in emitter.get("scripts", []))
        stage_rows = []
        effect_closure = set()
        for owner, script in stages:
            key = f"{script['path']}@{script.get('exposed_version', ZERO_VERSION)}"
            graph = graphs.get(key)
            usage = stage_output_usage(script.get("usage"))
            possible = graph.get("outputs", {}).get(usage, []) if graph else []
            usage_id = script.get("usage_id")
            matches = [o for o in possible if o.get("usage_id") == usage_id]
            if not matches and usage_id == ZERO_VERSION and len(possible) == 1:
                matches = possible
            if script.get("usage") == "ParticleGPUComputeScript" and graph:
                # UE exports this as a GPU execution script; its source graph has
                # particle Spawn/Update outputs, not a GPUCompute output node.
                # Do not double-count those calls as a separate runtime stage.
                reason = "GPU_COMPOSITE_EXECUTION_SEMANTICS_UNVERIFIED"
                matches = []
                unresolved[reason] += 1
            elif len(matches) != 1:
                reason = "EXACT_GRAPH_ABSENT" if not graph else "SELECTED_OUTPUT_UNRESOLVED"
                unresolved[reason] += 1
            else:
                reason = None
            calls = matches[0]["function_calls_upstream_order"] if matches else []
            if matches and matches[0]["unresolved_pin_links"]:
                unresolved["GRAPH_PIN_LINK_UNRESOLVED"] += 1
            for call in calls:
                dep = call.get("script_path")
                if not dep:
                    unresolved["REACHABLE_CALL_DEPENDENCY_UNRESOLVED"] += 1
                    continue
                fam = families[dep]
                fam["effects"].add(root["asset_path"])
                fam["stage_calls"] += 1
                fam["versions"].add(call.get("selected_version"))
                dep_key = f"{dep}@{call.get('selected_version') or ZERO_VERSION}"
                effect_closure.add(dep_key)
                deeper = nested_closure(dep_key)
                effect_closure.update(deeper["keys"])
                nested_unresolved.update(deeper["unresolved"])
            stage_rows.append({"owner": owner, "usage": script.get("usage"), "usage_id": usage_id,
                               "script_key": key, "graph_file": index["graphs"].get(key, {}).get("file"),
                               "selected_output_status": "GRAPH_REACHABLE" if matches else reason,
                               "source_graph_outputs": sorted(graph.get("outputs", {})) if graph else [],
                               "module_calls": calls, "selection_limit":
                               "STATIC_SWITCH_AND_RUNTIME_BRANCHES_UNPROVEN",
                               "target_rapid_iteration": target_rapid_iteration(script),
                               "graph_reads": matches[0]["reads"] if matches else [],
                               "graph_writes": matches[0]["writes"] if matches else []})
        rows.append({"asset_path": root["asset_path"], "pack": root["pack"],
                     "source_sha256": root.get("source_sha256"), "saved_engine": root.get("saved_engine"),
                     "source_engine_conversion": index.get("source_engine_conversion"),
                     "emitters": emitters, "stages": stage_rows,
                     "graph_reachable_dependency_closure": sorted(effect_closure),
                     "closure_limit": "STATIC_SWITCH_AND_RUNTIME_BRANCHES_NOT_RESOLVED",
                     "behavior_status": "SOURCE_SEMANTICS_UNKNOWN",
                     "runtime_status": "RUNTIME_PARITY_NOT_TESTED"})
    target_stages = [stage for effect in rows for stage in effect["stages"]
                     if stage["usage"] == "EmitterUpdateScript"]
    target_ri = [entry for stage in target_stages for entry in stage["target_rapid_iteration"]]
    target_ri_counts = Counter(entry["name"].split(".")[-1] for entry in target_ri)
    emitter_state_calls = [call for stage in target_stages for call in stage["module_calls"]
                           if call["script_path"] == "/Niagara/Modules/Emitter/EmitterState.EmitterState"]
    burst_calls = [call for stage in target_stages for call in stage["module_calls"]
                   if call["script_path"] == "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"]
    emitter_pin_defaults = Counter((pin["name"], pin["default"])
                                   for call in emitter_state_calls for pin in call["pin_inputs"]
                                   if pin["name"] in ("Life Cycle Mode", "Loop Behavior", "Inactive Response", "UseLoopDelay"))
    return {"schema": "solum.ue_source_behavior_requirements.v1",
            "authority": {"editor_export_archive_sha256": receipt["output_files"][archive_name]["sha256"],
                          "editor_engine_version": index.get("engine_version"),
                          "source_semantics_validation": "NOT_PROVEN_BY_GRAPH_INVENTORY"},
            "coverage": {"roots": len(rows), "enabled_emitters": sum(e["enabled"] is True for r in rows for e in r["emitters"]),
                         "selected_stage_rows": sum(len(r["stages"]) for r in rows),
                         "unresolved": dict(sorted(unresolved.items())),
                         "nested_unresolved_unique": len(nested_unresolved),
                         "nested_unresolved_codes": dict(sorted(Counter(x.split(":", 1)[0]
                                                                   for x in nested_unresolved).items())),
                         "nested_unresolved": sorted(nested_unresolved)},
            "lifecycle_burst_batch": {
                "emitter_state_calls": len(emitter_state_calls),
                "emitter_state_pin_defaults": [{"pin": name, "raw_default": value, "calls": count}
                                               for (name, value), count in sorted(emitter_pin_defaults.items())],
                "burst_calls": len(burst_calls),
                "burst_versions": dict(sorted(Counter(call["selected_version"] for call in burst_calls).items())),
                "emitter_update_rapid_iteration_fields": dict(sorted(target_ri_counts.items())),
                "interpretation_limit": "NATIVE_RI_TYPE_AND_SIZE_EXPORTED; PIN_DEFAULTS_AND_STORED_VALUES_NOT_FINAL_BRANCH_OR_BINDING"},
            "families": {p: {"effects": sorted(v["effects"]), "stage_calls": v["stage_calls"],
                              "versions": {version: {
                                  "graph_status": graphs.get(f"{p}@{version}", {}).get("status", "UNKNOWN"),
                                  "resolved_version": graphs.get(f"{p}@{version}", {}).get("resolved_version"),
                                  "output_signatures": [{"usage": usage, "reads": row["reads"],
                                                          "writes": row["writes"],
                                                          "reachable_node_count": row["reachable_node_count"]}
                                                         for usage, outputs in graphs.get(f"{p}@{version}", {}).get("outputs", {}).items()
                                                         for row in outputs],
                                  "semantic_status": "SOURCE_SEMANTICS_UNKNOWN"
                              } for version in sorted(x for x in v["versions"] if x)}}
                         for p, v in sorted(families.items())},
            "shared_semantic_evidence": [
                {"owner": "UE5.1.1 GPU composite spawn/update scheduling boundary",
                 "status": "SOURCE_SEMANTICS_PROVEN_SCOPED",
                 "source": "EpicGames/UnrealEngine@bd14f12b6ec2153ef168a4ae958be8f68d3cd68b:Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraEmitterInstance.cpp:406-418,1156-1164,1426-1523",
                 "facts": ["GPU emitters create a separate FNiagaraComputeExecutionContext initialized from GetGPUComputeScript with combined spawn/update parameter store",
                           "CPU-side SpawnExecContext and UpdateExecContext tick, then GPUExecContext ticks and is queued for GPU simulation",
                           "active GPU emitters package positive regular SpawnInfos with count/interpolation/group into bounded FNiagaraGpuSpawnInfo for render thread; event spawn total is separate"],
                 "limit": "64 GPUCompute selected stage rows are composite execution, not 64 missing modules or duplicate CPU stages; exact compiled GPU shader/dispatch/per-effect particle behavior and UE5.0 original parity remain unproven"},
                {"owner": "UE5.1.1 EmitterState selected graph and emitter-update RI stores",
                 "status": "SOURCE_STRUCTURE_AND_PARAMETER_BYTES_PROVEN",
                 "source": "UE Editor export graphs/ef0db69f34c83a65260b9287905876f4.json resolved_version=CEC7D3454F48E874B57E76B5DDB298F9; all50 system emitter-update rapid_iteration stores",
                 "affected_effects": sorted(families.get("/Niagara/Modules/Emitter/EmitterState.EmitterState", {}).get("effects", [])),
                 "facts": ["EmitterState has distinct System/Self lifecycle branches, Infinite/Once/Multiple loop branches, optional loop delay and Complete/Kill/Continue inactive-response branches",
                           "raw pin defaults are preserved per 371 calls without claiming enum ordinal semantics",
                           "emitter-update RI stores preserve exact per-emitter duration/delay/count bytes and expose distinct authored values"],
                 "limit": "static-switch final selection, user bindings, original UE5.0 parity and frame behavior unproven; native RI type/size are exported and now decoded"},
                {"owner": "UE5.1.1 SpawnBurst_Instantaneous selected graphs and emitter-update RI stores",
                 "status": "SOURCE_STRUCTURE_AND_PARAMETER_BYTES_PROVEN",
                 "source": "UE Editor export graphs/03c9b0919652ecda59881c0ea11dabb9.json@2BF981484C8C7D22B0E909BBFE8AAC7D and graphs/f9847e5bf8b8d3a8623b7e48507cd94b.json@D8B333154794FC8529C2719150426501",
                 "affected_effects": sorted(families.get("/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous", {}).get("effects", [])),
                 "facts": ["two selected versions occur across 281 emitter-update calls and must not be merged by display name",
                           "both versions compare age against Spawn Time and use Spawn Count/Probability/scalability before writing Emitter.Module.SpawnBurst and HasSpawnedThisFrame",
                           "2BF version additionally reads Loop Count Limit and Emitter.LoopCount; D8B version reads Emitter.LoopedAge and has a different count/condition graph",
                           "emitter-update RI stores contain distinct authored Spawn Count and Spawn Time values"],
                 "limit": "final static switches, probability RNG state, all overrides and exact frame spawn count unproven; native RI type/size are exported and now decoded"},
                {"owner": "UE5.1.1 CPU emitter lifecycle", "status": "SOURCE_SEMANTICS_PROVEN_SCOPED",
                 "source": "EpicGames/UnrealEngine@bd14f12b6ec2153ef168a4ae958be8f68d3cd68b:Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraEmitterInstance.cpp:1277-1379,1634-1660,1710-1768",
                 "facts": ["EmitterAge increments by DeltaSeconds", "InactiveClear resets particle data and becomes Inactive",
                           "regular SpawnInfos contribute only when emitter execution state is Active",
                           "existing CPU particles run UpdateExecContext before new regular SpawnExecContext",
                           "event-spawn is separately counted; CPU UniqueID uses TotalSpawnedParticles plus ExecIndex"],
                 "limit": "CPU path in 5.1.1 only; source5.0 original scheduling and GPU execution not established"},
                {"owner": "UE5.1.1 SpawnRate selected module graph", "status": "SOURCE_SEMANTICS_PARTIAL",
                 "source": "UE Editor export graphs/e367530871428014d810f548dcf88645.json; resolved_version=649C92BD4730379C14EC1A88C14A4C1C; nodes2,4,5,6,7,8,9,12,13,14,16,21,22,26-28",
                 "affected_effects": sorted(families.get("/Niagara/Modules/Emitter/SpawnRate.SpawnRate", {}).get("effects", [])),
                 "facts": ["effective rate reads Module.SpawnRate, Transient.ScalabilityEmitterSpawnCountScale and Engine.Emitter.SpawnCountScale",
                           "graph multiplies DeltaTime with gated rate, adds previous Emitter.Module.SpawnRemainder, floors count and writes a new remainder",
                           "SpawnOutputInfo carries Count, Interp Start Dt, Interval Dt and Spawn Group"],
                 "limit": "static switch/probability, rapid-iteration overrides, timing history and exact generated count remain unresolved"},
                {"owner": "UE5.1.1 ParticleState selected module graphs", "status": "SOURCE_SEMANTICS_PARTIAL",
                 "source": "UE Editor export graphs/891d9c2ee9c304cf299081e7d47e472f.json@5257D106491301709E7D6B9213DEE327 and graphs/568863a182ce03996585343570cdf007.json@AE768863410258ABBB1ACA98A10435B9; EpicGames/UnrealEngine@bd14f12b6ec2153ef168a4ae958be8f68d3cd68b:Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/NiagaraNodeParameterMapSet.cpp:204-263",
                 "affected_effects": sorted(families.get("/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState", {}).get("effects", [])),
                 "facts": ["both selected versions write Particles.Age, Particles.NormalizedAge and DataInstance.Alive",
                           "graph adds Module.DeltaTime to prior Particles.Age; optional loop path uses FMod against a lifetime guarded by a small positive minimum",
                           "normalization reads Module.Lifetime; lifetime and execution-state conditions drive Alive, with an infinite-life static switch",
                           "version 5257 graph also calls SaturateFloat on normalized age"],
                 "limit": "per-emitter static-switch selection, module overrides, exact Alive condition and UE5.0 original behavior not yet proven"},
                {"owner": "UE5.1.1 float Curve DI SampleCurve", "status": "SOURCE_SEMANTICS_PROVEN_SCOPED",
                 "source": "EpicGames/UnrealEngine@bd14f12b6ec2153ef168a4ae958be8f68d3cd68b:Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceCurve.cpp:98-109,158-190,247-259; UE Editor FloatFromCurve graph 8c517d56ca47be00d5df2ed23f69637e.json",
                 "affected_effects": sorted(families.get("/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve", {}).get("effects", [])),
                 "facts": ["scriptless SampleCurve is a Data Interface member signature with Curve and X inputs and float Value output",
                           "CPU uses either direct Curve.Eval(X) or normalized/clamped LUT interpolation according to UseLUT"],
                 "limit": "specific DI curve values, caller X binding, GPU HLSL and Color/Vector curve variants not established"},
                {"owner": "UE5.1.1 Color/Vector Curve DI sampling", "status": "SOURCE_SEMANTICS_PROVEN_SCOPED",
                 "source": "EpicGames/UnrealEngine@bd14f12b6ec2153ef168a4ae958be8f68d3cd68b:Engine/Plugins/FX/Niagara/Source/Niagara/Private/NiagaraDataInterfaceColorCurve.cpp:18,83-115,166-173,197-217 and NiagaraDataInterfaceVectorCurve.cpp:18,108,157-165,188-217",
                 "affected_effects": sorted(set(families.get("/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve", {}).get("effects", [])) |
                                            set(families.get("/Niagara/DynamicInputs/ValueFromCurve/VectorFromCurve.VectorFromCurve", {}).get("effects", []))),
                 "facts": ["SampleColorCurve has ColorCurve/X inputs and color Value output; channel curves are R,G,B,A",
                           "SampleVectorCurve has VectorCurve/X inputs and vec3 Value output; component curves are X,Y,Z",
                           "both expose direct curve evaluation and normalized/clamped LUT interpolation paths"],
                 "limit": "specific curve keys, caller X binding, LUT selection and GPU source parity remain per-call requirements"},
            ],
            "effects": rows}


def repair_target_ri(directory, output):
    """Refresh only stored RI bytes, preserving later Stage2 source/compile joins."""
    ledger = json.loads(output.read_text(encoding="utf-8"))
    index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
    root_files = {row["file"]: row["asset_path"] for row in index["roots"]}
    effects = {row["asset_path"]: row for row in ledger["effects"]}
    if len(effects) != 50 or set(effects) != set(root_files.values()):
        raise ValueError("RI_REPAIR_ROOT_IDENTITY_MISMATCH")
    changes = []
    seen = set()
    with tarfile.open(directory / "ue_editor_all50_export.tar.gz", "r|gz") as stream:
        for member in stream:
            name = member.name.removeprefix("export/")
            if name not in root_files:
                continue
            root = root_files[name]
            seen.add(root)
            system = json.load(stream.extractfile(member))
            stages = {(stage["owner"], stage["usage"], stage["script_key"], stage["usage_id"]): stage
                      for stage in effects[root]["stages"]}
            for emitter in system["emitters"]:
                if not emitter.get("enabled"):
                    continue
                for script in emitter["scripts"]:
                    if script["usage"] != "EmitterUpdateScript":
                        continue
                    key = (emitter["instance"], script["usage"],
                           f"{script['path']}@{script.get('exposed_version', ZERO_VERSION)}",
                           script.get("usage_id"))
                    stage = stages.get(key)
                    if stage is None:
                        raise ValueError(f"RI_REPAIR_STAGE_JOIN_MISSING:{root}:{key}")
                    fresh = target_rapid_iteration(script)
                    prior = stage.get("target_rapid_iteration", [])
                    if prior != fresh:
                        if not set(row["name"] for row in prior).issubset(row["name"] for row in fresh):
                            raise ValueError(f"RI_REPAIR_EXISTING_ENTRY_LOST:{root}:{key}")
                        stage["target_rapid_iteration"] = fresh
                        changes.append({"effect": root, "owner": emitter["instance"],
                                        "old": len(prior), "new": len(fresh)})
    if len(seen) != 50:
        raise ValueError(f"RI_REPAIR_ROOTS_READ:{len(seen)}")
    if changes:
        update_stages = [stage for effect in ledger["effects"] for stage in effect["stages"]
                         if stage["usage"] == "EmitterUpdateScript"]
        counts = Counter(entry["name"].split(".")[-1] for stage in update_stages
                         for entry in stage["target_rapid_iteration"])
        ledger["lifecycle_burst_batch"]["emitter_update_rapid_iteration_fields"] = dict(sorted(counts.items()))
        temp = output.with_suffix(".json.partial")
        temp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(output)
    return changes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("export_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repair-ri-only", action="store_true")
    args = parser.parse_args()
    if args.repair_ri_only:
        print(json.dumps({"ri_repaired_stages": repair_target_ri(args.export_dir, args.output)},
                         ensure_ascii=False))
        return
    result = build(args.export_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".pending")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    coverage = result["coverage"]
    print(json.dumps({"output": str(args.output), "roots": coverage["roots"],
                      "enabled_emitters": coverage["enabled_emitters"],
                      "selected_stage_rows": coverage["selected_stage_rows"],
                      "unresolved": coverage["unresolved"],
                      "nested_unresolved_unique": coverage["nested_unresolved_unique"],
                      "nested_unresolved_codes": coverage["nested_unresolved_codes"],
                      "families": len(result["families"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
