"""Stage-local Niagara binding IR, not a substitute motion executor.

Normalize serialized links by pin direction, not export/list ordering. Preserve
ParameterMapSet/Get and dynamic-input dependencies; defaults never replace links.
"""
from collections import Counter
import hashlib
import json


def _stage_assignments(script, nodes, edges, curves):
    """Resolve only serialized producer identity; never infer Niagara module math.

    A Niagara curve data interface is owned by a NodeInput and is identified by
    its exact object prefix, not by a similarly named curve in another emitter.
    """
    by_index = {n["export_index"]: n for n in nodes if isinstance(n.get("export_index"), int)}
    calls = {c.get("node"): c for c in script.get("function_calls", [])}
    incoming = {(c, d): (a, b) for a, b, c, d in edges}
    rows = []
    for node in nodes:
        if node.get("class") != "NiagaraNodeParameterMapSet":
            continue
        for pin in node.get("pins", []):
            if pin.get("direction") != "input" or pin.get("name") in ("Source", "Add"):
                continue
            sink = (node["export_index"], pin.get("pin_id"))
            producer = incoming.get(sink)
            row = {"target_node": sink[0], "target_pin": sink[1],
                   "target_name": pin.get("name"), "target_type": pin.get("type"),
                   "source_node": producer[0] if producer else None,
                   "source_pin": producer[1] if producer else None,
                   "source_kind": "UNRESOLVED", "source_function": None,
                   "source_function_version": None, "curve_object": None,
                   "curve_channels": None, "curve_scale": None,
                   "curve_scale_status": "NOT_APPLICABLE",
                   "particle_age_semantics": "NOT_CERTIFIED"}
            if not producer:
                row["source_kind"] = pin.get("value_source", "NO_VALUE")
                row["literal"] = pin.get("literal")
                rows.append(row)
                continue
            origin = by_index.get(producer[0], {})
            call = calls.get(origin.get("object"), {})
            row["source_function"] = call.get("function_script")
            row["source_function_version"] = call.get("selected_script_version")
            name = call.get("display_name")
            if name:
                # Preserve exact stage-local rapid-iteration inputs by function
                # instance. This is data provenance, not execution of the donor
                # function or an assumed interpretation of its enum defaults.
                marker = "." + name + "."
                row["source_function_instance_name"] = name
                row["source_function_rapid_parameters"] = [
                    {"name": p["name"].split(marker, 1)[1], "value": p.get("value")}
                    for p in script.get("rapid_iteration_parameters", [])
                    if marker in p.get("name", "")]
            if name and "FromCurve" in name:
                # Rapid iteration values are emitter+module scoped. A similarly
                # named override from another module is not evidence of this value.
                scales = [p for p in script.get("rapid_iteration_parameters", [])
                          if p.get("name", "").endswith("." + name + ".Scale Curve")]
                if len(scales) == 1:
                    row.update(curve_scale=scales[0].get("value"), curve_scale_status="EXACT_RAPID_ITERATION")
                else:
                    row["curve_scale_status"] = "MISSING_OR_AMBIGUOUS_RAPID_ITERATION"
            if origin.get("class") == "NiagaraNodeInput":
                node_path = origin.get("object")
                matches = [c for c in curves if isinstance(node_path, str)
                           and isinstance(c.get("object"), str)
                           and c["object"].startswith(node_path + ".")]
                if len(matches) == 1:
                    row.update(source_kind="CURVE_DATA_INTERFACE", curve_object=matches[0]["object"],
                               curve_channels=matches[0].get("channels"))
                else:
                    target_type = (row.get("target_type") or {}).get("object", "")
                    if "NiagaraDataInterface" in target_type and "Curve" not in target_type:
                        # Renderer-info and other DIs are not curves. The old
                        # fallback hid their actual runtime binding obligation.
                        row["source_kind"] = "DATA_INTERFACE_BINDING_REQUIRED"
                        row["source_data_interface_type"] = target_type
                    else:
                        row["source_kind"] = "CURVE_IDENTITY_" + ("MISSING" if not matches else "AMBIGUOUS")
            elif origin.get("class") == "NiagaraNodeFunctionCall" and name and "FromCurve" in name:
                # Follow the function's InputMap to its exact upstream MapSet.
                # Never choose a curve by a repeated display name alone.
                maps = [by_index[source[0]] for item in origin.get("pins", [])
                        if item.get("direction") == "input" and item.get("name") == "InputMap"
                        for source in [incoming.get((origin["export_index"], item.get("pin_id")))]
                        if source and by_index.get(source[0], {}).get("class") == "NiagaraNodeParameterMapSet"]
                matched = []
                for binding in maps:
                    for item in binding["pins"]:
                        if item.get("name") not in (name + ".FloatCurve", name + ".VectorCurve",
                                                     name + ".ColorCurve"):
                            continue
                        source = incoming.get((binding["export_index"], item.get("pin_id")))
                        if source and by_index.get(source[0], {}).get("class") == "NiagaraNodeInput":
                            prefix = by_index[source[0]]["object"] + "."
                            matched.extend(c for c in curves if isinstance(c.get("object"), str)
                                           and c["object"].startswith(prefix))
                if len({m["object"] for m in matched}) == 1:
                    curve = matched[0]
                    row.update(source_kind="LINKED_CURVE_FUNCTION", curve_object=curve["object"],
                               curve_channels=curve.get("channels"))
                else:
                    row["source_kind"] = "CURVE_IDENTITY_" + ("MISSING" if not matched else "AMBIGUOUS")
            elif origin.get("class") == "NiagaraNodeParameterMapGet":
                outputs = [p for p in origin.get("pins", []) if p.get("pin_id") == producer[1]
                           and p.get("direction") == "output"]
                if len(outputs) == 1 and isinstance(outputs[0].get("name"), str):
                    output = outputs[0]
                    source_type, target_type = output.get("type") or {}, row.get("target_type") or {}
                    row.update(source_parameter=output["name"], source_parameter_type=source_type)
                    if (source_type.get("object") is not None and
                            source_type.get("object") == target_type.get("object") and
                            source_type.get("container") == target_type.get("container")):
                        row["source_kind"] = "LINKED_PARAMETER_READ"
                    else:
                        row["source_kind"] = "LINKED_PARAMETER_TYPE_UNVERIFIED"
                else:
                    row["source_kind"] = "LINKED_PARAMETER_IDENTITY_UNRESOLVED"
            elif call:
                row["source_kind"] = "LINKED_FUNCTION_UNEXECUTED"
            else:
                row["source_kind"] = "LINKED_NODE_UNEXECUTED"
            rows.append(row)
    return rows


def plan_stage(script, curves=()):
    graph = script.get("binding_graph") or {}
    nodes = graph.get("nodes", [])
    failures = []

    def fail(reason, detail):
        failures.append({"owner": "ueassettool.motion_plan", "reason_code": reason,
                         "input_state": detail, "expected": "unique typed stage-local binding",
                         "actual": "binding cannot be certified", "action_taken": "BLOCK_EXECUTION"})

    if len(nodes) > 10000:
        fail("MOTION_NODE_BUDGET", len(nodes))
        nodes = []
    if not nodes or script.get("graph", {}).get("assignment_status") != "VERIFIED":
        fail("MOTION_STAGE_GRAPH_NOT_VERIFIED", script.get("object"))
    by_id, pins = {}, {}
    for node in nodes:
        index = node.get("export_index")
        if not isinstance(index, int) or index in by_id:
            fail("MOTION_DUPLICATE_OR_MISSING_NODE_ID", index)
            continue
        by_id[index] = node
        for pin in node.get("pins", []):
            key = (index, pin.get("pin_id"))
            if not key[1] or key in pins:
                fail("MOTION_DUPLICATE_OR_MISSING_PIN_ID", str(key))
            pins[key] = pin
            if pin.get("status") != "VERIFIED":
                fail("MOTION_PIN_NOT_VERIFIED", str(key))
    edges = set()
    for (index, guid), pin in pins.items():
        links = pin.get("links", [])
        if pin.get("value_source") == "LINKED_GRAPH" and not links:
            fail("MOTION_LINKED_PIN_WITHOUT_SOURCE", str((index, guid)))
        for link in links:
            other = (link.get("node_index"), link.get("pin_id"))
            target = pins.get(other)
            if target is None:
                fail("MOTION_LINK_TARGET_MISSING", str(other))
                continue
            direction, target_direction = pin.get("direction"), target.get("direction")
            if {direction, target_direction} != {"input", "output"}:
                fail("MOTION_LINK_DIRECTION_INVALID", str(((index, guid), other)))
                continue
            source, sink = ((index, guid), other) if direction == "output" else (other, (index, guid))
            edges.add((source[0], source[1], sink[0], sink[1]))
    # All data dependencies matter, not merely the ParameterMap chain.
    parents = {index: set() for index in by_id}
    for source, _, sink, _ in edges:
        parents[sink].add(source)
    order, remaining = [], set(by_id)
    while remaining:
        ready = sorted(i for i in remaining if not (parents[i] & remaining))
        if not ready:
            fail("MOTION_BINDING_CYCLE", sorted(remaining))
            break
        order.extend(ready)
        remaining.difference_update(ready)
    incoming = Counter((e[2], e[3]) for e in edges)
    bindings = []
    for (index, guid), pin in pins.items():
        if pin.get("direction") != "input":
            continue
        count = incoming[(index, guid)]
        if count > 1:
            fail("MOTION_INPUT_MULTIPLE_SOURCES", str((index, guid)))
        bindings.append({"node": index, "pin": guid, "name": pin.get("name"),
                         "type": pin.get("type"),
                         "source": "LINK" if count else pin.get("value_source"),
                         "literal": None if count else pin.get("literal"),
                         "serialized_default": None if count else pin.get("serialized_default"),
                         "default_used": False})
    body = {"script": script.get("object"), "usage": script.get("usage"),
            "node_order": order, "nodes": nodes,
            "edges": [{"source_node": a, "source_pin": b, "target_node": c, "target_pin": d}
                      for a, b, c, d in sorted(edges)],
            "input_bindings": bindings, "function_calls": script.get("function_calls", []),
            "rapid_iteration_parameters": script.get("rapid_iteration_parameters", []),
            "rapid_iteration_status": script.get("rapid_iteration_status"),
            "typed_assignments": _stage_assignments(script, nodes, edges, curves),
            "blockers": failures, "state": "BLOCKED" if failures else "BINDING_IR_ONLY",
            "executable": False,
            "pending": ["versioned_module_semantics", "typed_parameter_map_resolution",
                        "curve_dynamic_input_execution", "runtime_stream_binding"]}
    body["sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return body


def plan_motion(document):
    stages = [plan_stage(s, document.get("curves", [])) for s in document.get("scripts", [])]
    system_parameter_sources, emitter_systems = {}, {}
    for system in document.get("systems", []):
        identity = system.get("object")
        if not isinstance(identity, str) or identity in system_parameter_sources:
            raise ValueError("MOTION_SYSTEM_PARAMETER_OWNER_AMBIGUOUS")
        system_parameter_sources[identity] = {key: system.get(key) for key in (
            "object", "exposed_parameters", "exposed_parameter_count", "parameter_data")}
        for handle in system.get("emitters", []):
            emitter = (handle.get("emitter") or {}).get("object")
            if handle.get("enabled") is True and isinstance(emitter, str):
                emitter_systems.setdefault(emitter, set()).add(identity)
    emitter_spaces = {}
    emitter_sim_targets = {}
    emitter_random_contexts = {}
    emitter_stage_scripts = {}
    for emitter in document.get("emitters", []):
        owner = emitter.get("object")
        explicit_scripts = {stage: emitter.get(stage + "_script") for stage in (
            "spawn", "update", "emitter_spawn", "emitter_update")
            if emitter.get(stage + "_script") is not None}
        if isinstance(owner, str) and explicit_scripts:
            if owner in emitter_stage_scripts or any(not isinstance(path, str)
                    for path in explicit_scripts.values()):
                raise ValueError("MOTION_EMITTER_SCRIPT_OWNER_INVALID:" + owner)
            emitter_stage_scripts[owner] = explicit_scripts
        local = emitter.get("local_space")
        if not isinstance(owner, str) or emitter.get("truth_status") != "VERIFIED":
            continue
        # These three serialized policies have independent evidence. A
        # handle/prototype can expose a verified target and deterministic flag
        # while its local-space bit remains unknown; dropping all three hid
        # the true first Initialize barrier for that active owner.
        if isinstance(local, bool):
            if owner in emitter_spaces:
                raise ValueError("MOTION_EMITTER_SPACE_AMBIGUOUS:" + owner)
            emitter_spaces[owner] = local
        target = emitter.get("sim_target")
        if target in ("ENiagaraSimTarget::CPUSim", "ENiagaraSimTarget::GPUComputeSim"):
            emitter_sim_targets[owner] = target
        deterministic, seed = emitter.get("deterministic"), emitter.get("random_seed")
        random_policy = {}
        if type(deterministic) is bool:
            random_policy["deterministic"] = deterministic
        if type(seed) is int and -(2**31) <= seed < 2**31:
            random_policy["random_seed"] = seed
        if random_policy:
            # Serialized emitter policy only. Engine instance/system seeds,
            # particle UniqueID and compiler CallID remain runtime obligations.
            emitter_random_contexts[owner] = random_policy
    source_kinds = Counter(row["source_kind"] for stage in stages
                           for row in stage["typed_assignments"])
    # Make later semantic gaps visible in the first bounded import, without
    # pretending that serialized producer identity executes Niagara math.
    semantic_gaps = Counter({kind: count for kind, count in source_kinds.items()
                             if kind.startswith("CURVE_IDENTITY_")
                             or kind in ("LINKED_FUNCTION_UNEXECUTED", "LINKED_NODE_UNEXECUTED",
                                         "LINKED_PARAMETER_READ", "LINKED_PARAMETER_TYPE_UNVERIFIED",
                                         "LINKED_PARAMETER_IDENTITY_UNRESOLVED",
                                         "DATA_INTERFACE_BINDING_REQUIRED")})
    missing_curve_scale = sum(row["source_kind"] == "LINKED_CURVE_FUNCTION"
                              and row["curve_scale_status"] == "MISSING_OR_AMBIGUOUS_RAPID_ITERATION"
                              for stage in stages for row in stage["typed_assignments"])
    if missing_curve_scale:
        semantic_gaps["CURVE_SCALE_DEFAULT_UNVERIFIED"] = missing_curve_scale
    return {"schema": "solum.niagara-motion-bindings/v2", "stages": stages,
            "source_engine": (document.get("source") or {}).get("engine"),
            "emitter_local_spaces": emitter_spaces,
            "emitter_sim_targets": emitter_sim_targets,
            "emitter_random_contexts": emitter_random_contexts,
            "system_parameter_sources": system_parameter_sources,
            "emitter_systems": {emitter: sorted(owners) for emitter, owners in emitter_systems.items()},
            # Exact embedded script identities come from the same decoded package.
            # Assignment nodes generate local Module scripts, not stock mount assets.
            "local_function_sources": sorted({script["object"] for script in document.get("scripts", [])
                if isinstance(script.get("object"), str)
                and script.get("usage") == "ENiagaraScriptUsage::Module"
                and script.get("status") in ("VERIFIED", "RAW_VERIFIED")}),
            "emitter_stage_scripts": emitter_stage_scripts,
            "stage_count": len(stages), "executable": False,
            "scope": "SERIALIZED_STAGES_NOT_ACTIVE_MODULE_CERTIFICATION",
            "dispatch_policy": "DO_NOT_EXECUTE_GPU_COMPUTE_AND_SPAWN_UPDATE_TWICE",
            "blocker_counts": dict(Counter(b["reason_code"] for s in stages for b in s["blockers"])),
            "typed_assignment_source_counts": dict(sorted(source_kinds.items())),
            "additional_semantic_obligations": dict(sorted(semantic_gaps.items()))}
