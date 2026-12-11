"""Bounded Niagara stage bindings -> existing SOLUM VFX particle operators.

This is not a Niagara runtime.  The per-particle clock/curve/custom-data split
also exists in Effekseer (ParticleTime, F-Curve, CustomData), but that reference
does not certify a donor's hidden Niagara dynamic-input implementation.
"""
import hashlib
import json
import math

from .curve import INTERP_MODES


# These bytes are FRichCurveKey::InterpMode, NOT EInterpCurveMode from
# InterpCurvePoint.h. UE5.1.1 RealCurve.h: linear=0, constant=1, cubic=2,
# none=3. Reuse the source curve decoder's enum instead of a second mapping.
_INTERPOLATION = {value: name.upper() for value, name in INTERP_MODES.items()
                  if name in ("linear", "constant", "cubic")}
_DYNAMIC_X = "DynamicMaterialParameters.Index 0 Param 1"
_MESH_SCALE = "ScaleMeshSize.Scale Factor"
_PARTICLE_ALPHA = "Color.Scale Alpha"
_SPRITE_SCALE = "ScaleSpriteSize.Uniform Curve Sprite Scale"
_SUBUV_V2 = "/Niagara/Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation"


def _sprite_subuv(update, gpu):
    def module(stage):
        matches = [row for row in stage.get("function_calls", [])
                   if row.get("display_name") == "SubUVAnimation"]
        if len(matches) > 1:
            raise ValueError("SEMANTIC_SUBUV_MODULE_NOT_UNIQUE")
        return matches[0].get("function_script") if matches else None

    source = module(update)
    if gpu is not None and source != module(gpu):
        raise ValueError("SEMANTIC_GPU_COMPOSITE_SUBUV_MISMATCH")
    if source is None:
        return {"status": "NOT_PRESENT", "playback": "STATIC"}
    if source != _SUBUV_V2:
        raise ValueError("SEMANTIC_SUBUV_MODULE_UNSUPPORTED")
    return {"status": "BOUNDED_ADAPTATION", "source_function": source,
            "playback": "PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE51_ENUM"}


def _finite(value, reason):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(reason)
    return float(value)


def _curve(channel, scale, source_object):
    scale = _finite(scale, "SEMANTIC_CURVE_SCALE_INVALID")
    keys = channel.get("keys")
    if not isinstance(keys, list) or not 1 <= len(keys) <= 1024:
        raise ValueError("SEMANTIC_CURVE_KEY_COUNT_INVALID")
    result, previous = [], -math.inf
    for raw in keys:
        time = _finite(raw.get("time"), "SEMANTIC_CURVE_TIME_INVALID")
        if time <= previous:
            raise ValueError("SEMANTIC_CURVE_TIME_ORDER_INVALID")
        previous = time
        mode = raw.get("interp_mode")
        if mode not in _INTERPOLATION:
            raise ValueError("SEMANTIC_CURVE_INTERPOLATION_UNSUPPORTED")
        result.append({"time": time, "value": _finite(raw.get("value"), "SEMANTIC_CURVE_VALUE_INVALID") * scale,
                       "arrive_tangent": _finite(raw.get("arrive_tangent"), "SEMANTIC_CURVE_TANGENT_INVALID") * scale,
                       "leave_tangent": _finite(raw.get("leave_tangent"), "SEMANTIC_CURVE_TANGENT_INVALID") * scale,
                       "interpolation": _INTERPOLATION[mode]})
    # The V0 adapter samples normalized particle age. UE5.1 FRichCurve::Eval
    # and Niagara's curve LUT hold the last key for RCCE_None / Constant;
    # SolumCurveAssetV1 has the same endpoint clamp. Never stretch a short
    # source curve to 1.0 or admit unknown/nonconstant extrapolation.
    post = channel.get("post_infinity_extrap")
    pre = channel.get("pre_infinity_extrap")
    single = len(result) == 1
    domain_valid = (0.0 <= result[0]["time"] <= 1.0) if single else (
        0.0 <= result[0]["time"] < result[-1]["time"] <= 1.0 and
        (result[0]["time"] == 0.0 or pre in ("RCCE_None", "RCCE_Constant")) and
        (result[-1]["time"] == 1.0 or post in ("RCCE_None", "RCCE_Constant")))
    if not domain_valid:
        raise ValueError("SEMANTIC_CURVE_NORMALIZED_DOMAIN_UNVERIFIED")
    identity = json.dumps({"object": source_object, "channel": channel.get("channel"),
                           "keys": result}, sort_keys=True).encode()
    return {"asset_id": "imported.curve." + hashlib.sha256(identity).hexdigest()[:24],
            "source_object": source_object, "source_channel": channel.get("channel"),
            "keys": result, "pre_infinity_extrap": pre, "post_infinity_extrap": post}


def _assignment(stage, target):
    rows = [row for row in stage.get("typed_assignments", []) if row.get("target_name") == target]
    if len(rows) > 1:
        raise ValueError("SEMANTIC_TARGET_NOT_UNIQUE:" + target)
    return rows[0] if rows else None


def _mesh_scalar_curve_chain(stage, row, source_engine):
    """Resolve the UE5.0/5.1.1 FloatFromCurve -> VectorFromFloat mesh-scale chain.

    The exact UE5.0 and UE5.1.1 VectorFromFloat source graphs wire Module.Value to all
    three vector components. A different function/version or broken link must
    remain unsupported; matching a display name alone is insufficient.
    """
    if row is None or row.get("source_kind") != "LINKED_FUNCTION_UNEXECUTED" \
            or row.get("source_function") != (
                "/Niagara/DynamicInputs/TypeConversions/"
                "VectorFromFloat.VectorFromFloat"):
        return row
    # Official 5.1.1 GitDependencies file SHA1 9aab2e7b7c09cfa18f2894e6a9935b66355a6dc9:
    # the single graph 826a2d4a-4a2aa857-e8f1f280-36d657c4 replicates
    # Module.Value to X/Y/Z, like the independently verified UE5.0 graph.
    if not isinstance(source_engine, str) or not source_engine.startswith(("5.0.0-", "5.1.1-")) \
            or row.get("source_function_version") is not None:
        return row
    nodes = {node.get("export_index"): node for node in stage.get("nodes", [])}
    incoming = {(edge["target_node"], edge["target_pin"]):
                (edge["source_node"], edge["source_pin"])
                for edge in stage.get("edges", [])}
    origin = nodes.get(row.get("source_node"), {})
    calls = [call for call in stage.get("function_calls", [])
             if call.get("node") == origin.get("object")]
    if len(calls) != 1 or calls[0].get("function_script") != row["source_function"] \
            or calls[0].get("selected_script_version") is not None:
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_CALL_UNVERIFIED")
    outputs = [pin for pin in origin.get("pins", [])
               if pin.get("direction") == "output" and pin.get("name") == "Vec3"
               and pin.get("pin_id") == row.get("source_pin")]
    inputs = [pin for pin in origin.get("pins", [])
              if pin.get("direction") == "input" and pin.get("name") == "InputMap"]
    if len(outputs) != 1 or len(inputs) != 1:
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_PINS_UNVERIFIED")
    parent = incoming.get((origin["export_index"], inputs[0]["pin_id"]))
    mapping = nodes.get(parent[0], {}) if parent else {}
    if mapping.get("class") != "NiagaraNodeParameterMapSet":
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_INPUT_MAP_MISSING")
    name = calls[0].get("display_name")
    if not isinstance(name, str) or not name.startswith("VectorFromFloat"):
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_INSTANCE_UNVERIFIED")
    values = [pin for pin in mapping.get("pins", [])
              if pin.get("direction") == "input" and pin.get("name") == name + ".Value"]
    if len(values) != 1:
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_VALUE_AMBIGUOUS")
    value_rows = [binding for binding in stage.get("typed_assignments", [])
                  if binding.get("target_node") == mapping["export_index"]
                  and binding.get("target_pin") == values[0]["pin_id"]]
    if len(value_rows) != 1:
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_VALUE_UNRESOLVED")
    scalar = value_rows[0]
    if scalar.get("source_kind") != "LINKED_CURVE_FUNCTION" \
            or scalar.get("source_function") != (
                "/Niagara/DynamicInputs/ValueFromCurve/"
                "FloatFromCurve.FloatFromCurve") \
            or scalar.get("source_function_version") is not None \
            or scalar.get("curve_scale_status") != "EXACT_RAPID_ITERATION" \
            or not isinstance(scalar.get("curve_channels"), list) \
            or len(scalar["curve_channels"]) != 1 or not scalar.get("curve_object"):
        raise ValueError("SEMANTIC_VECTOR_FROM_FLOAT_SCALAR_SOURCE_UNVERIFIED")
    return {**row, "source_kind": "LINKED_CURVE_FUNCTION",
            "curve_object": scalar["curve_object"],
            "curve_channels": scalar["curve_channels"] * 3,
            "curve_scale": [scalar["curve_scale"]] * 3,
            "curve_scale_status": scalar["curve_scale_status"],
            "source_chain": ["FloatFromCurve", "VectorFromFloat", "ScaleMeshSize"],
            "source_chain_binding_target": scalar["target_name"]}


def _source_signature(row):
    if row is None:
        return None
    return json.dumps({field: row.get(field) for field in
                       ("source_kind", "curve_object", "curve_channels", "curve_scale")},
                      sort_keys=True)


def _one_stage(stages, script, ambiguity):
    matches = [stage for stage in stages if stage.get("script") == script]
    if len(matches) > 1:
        raise ValueError(ambiguity)
    if not matches or matches[0].get("blockers"):
        return None
    return matches[0]


def _active_stage_path(emitter, stage_scripts, kind):
    """Use the emitter's serialized ScriptProps owner, not an export suffix.

    Older synthetic/legacy motion plans have no pointer map and retain their
    bounded name fallback. A partially decoded map must never mix a verified
    pointer for one stage with a guessed owner for another.
    """
    if stage_scripts:
        path = stage_scripts.get(kind)
        if not isinstance(path, str) or not path:
            raise ValueError("SEMANTIC_ACTIVE_STAGE_POINTER_MISSING:" + kind)
        return path
    return emitter + "." + {
        "spawn": "SpawnScript", "update": "UpdateScript",
        "emitter_update": "EmitterUpdateScript",
    }[kind]


def _unique_suffix(stage, suffix):
    matches = [entry.get("value") for entry in stage.get("rapid_iteration_parameters", [])
               if entry.get("name", "").endswith(suffix)]
    if len(matches) > 1:
        raise ValueError("SEMANTIC_RAPID_VALUE_AMBIGUOUS:" + suffix)
    return matches[0] if matches else None


def _mode_literal(stage, name):
    matches = [row.get("literal") for row in stage.get("input_bindings", [])
               if row.get("name") == name]
    # Several active call sites can expose the same named input. Equal
    # serialized values are unambiguous; conflicting values still fail closed.
    if matches and any(value != matches[0] for value in matches[1:]):
        raise ValueError("SEMANTIC_MODE_AMBIGUOUS:" + name)
    return matches[0] if matches else None


def _active_initialize_calls(spawn):
    """Do not execute one initializer while silently dropping another one."""
    calls = [row for row in spawn.get("function_calls", [])
             if (row.get("function_script") or "").rsplit("/", 1)[-1] ==
             "InitializeParticle.InitializeParticle"
             or row.get("display_name") == "InitializeParticle"]
    nodes = spawn.get("nodes") or []
    if nodes and calls:
        outputs = [row["export_index"] for row in nodes
                   if row.get("class") == "NiagaraNodeOutput"]
        by_name = {row.get("object"): row.get("export_index") for row in nodes}
        if len(outputs) != 1 or any(by_name.get(call.get("node")) is None
                                    for call in calls):
            raise ValueError("INITIALIZE_GRAPH_REACHABILITY_UNVERIFIED")
        reached = set(outputs)
        edges = spawn.get("edges") or []
        for _ in range(len(nodes)):
            previous = len(reached)
            reached.update(edge["source_node"] for edge in edges
                           if edge["target_node"] in reached)
            if len(reached) == previous:
                break
        calls = [call for call in calls if by_name[call["node"]] in reached]
    return calls


def _initialize_call_chain_status(spawn):
    try:
        calls = _active_initialize_calls(spawn)
    except ValueError as exc:
        return str(exc)
    if len(calls) != 1:
        return "INITIALIZE_CALL_CHAIN_UNLOWERED"
    source = calls[0].get("function_script")
    if source is not None and source != (
            "/Niagara/Modules/Spawn/Initialization/InitializeParticle.InitializeParticle"):
        return "INITIALIZE_VERSION_UNLOWERED"
    return None


def _initialize_binding_contract(motion, emitter):
    """Selected Initialize roots, independently of existing diagnostic setup limits."""
    pointers = motion.get("emitter_stage_scripts", {}).get(emitter, {})
    stage = _one_stage(motion.get("stages", []), _active_stage_path(emitter, pointers, "spawn"),
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    if stage is None:
        raise ValueError("SEMANTIC_SPAWN_STAGE_UNVERIFIED")
    calls = _active_initialize_calls(stage)
    calls = [call for call in calls if call.get("function_script") ==
             "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"]
    if not calls:
        return {"status": "NOT_PRESENT"}
    from .module_eval import analyze_callsite_bindings, source_system_parameters
    bodies, barriers = [], []
    for call in calls:
        key = call["function_script"] + "|" + str(call.get("selected_script_version"))
        graph = motion.get("source_module_graphs", {}).get(key)
        if graph is None:
            raise ValueError("INITIALIZE_SELECTED_SOURCE_GRAPH_UNAVAILABLE:" + key)
        if not graph.get("source_enum_root"):
            raise ValueError("INITIALIZE_SOURCE_ENUM_MOUNT_UNAVAILABLE")
        random = motion.get("emitter_random_contexts", {}).get(emitter, {})
        try:
            bodies.append(analyze_callsite_bindings(graph, stage, call, graph["source_enum_root"],
                local_space=motion.get("emitter_local_spaces", {}).get(emitter),
                determinism=random.get("deterministic"),
                sim_target=motion.get("emitter_sim_targets", {}).get(emitter),
                assignment_graphs=motion.get("source_module_graphs"),
                parameters=source_system_parameters(motion, emitter)))
        except ValueError as exc:
            # Continue other exact roots for diagnosis, never promote this call.
            barriers.append({"owner": "Initialize selected call bindings",
                "reason_code": str(exc).split(":", 1)[0], "detail": str(exc),
                "input_state": {"stage": stage.get("script"), "call": call.get("node"),
                    "source_identity": graph.get("source_identity"),
                    "source_version": graph.get("selected_version"),
                    "source_sha256": graph.get("source_sha256")},
                "expected": "Exact upstream InputMap and selected source body",
                "actual": "Selected binding analysis incomplete",
                "action_taken": "NOT_EXECUTED; continue independent call diagnostics"})
    return {"status": "BINDING_BLOCKED" if barriers else "SOURCE_SELECTED_BINDINGS_ONLY",
            "reason": "INITIALIZE_BODY_EXECUTOR_UNLOWERED",
            "parameter_context_scope": "SOURCE_SYSTEM_DEFAULTS_NOT_BLUEPRINT_OR_LIVE_OVERRIDES",
            "execution_status": "NOT_EXECUTED", "bindings": bodies, "barriers": barriers}


def evaluate_initialize_birth(motion, emitter, *, engine_parameters=None,
                              vm_intrinsics=None, omit_independent_fields=None):
    """Source-selected host birth evaluation with EXPLICIT caller-owned inputs.

    This is not a runtime admission or emitter scheduler. A moving owner's
    position, dispatch state and RNG seeds are never guessed. The caller's VM
    state commits only when the entire selected body succeeds, not on failure.
    """
    import copy
    from .module_eval import (bind_callsite_parameters, evaluate_graph,
        resolve_callsite_static_switches, resolve_compiler_static_switches, source_system_parameters)
    stage = _one_stage(motion["stages"], motion["emitter_stage_scripts"][emitter]["spawn"],
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    calls = _active_initialize_calls(stage) if stage else []
    identity = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
    if len(calls) != 1 or calls[0].get("function_script") != identity:
        raise ValueError("INITIALIZE_CONSTANT_ROOT_UNVERIFIED")
    call = calls[0]
    graphs = motion.get("source_module_graphs", {})
    graph = graphs.get(identity + "|" + str(call.get("selected_script_version")))
    if not graph or graph.get("source_identity") != identity or not graph.get("source_sha256"):
        raise ValueError("INITIALIZE_CONSTANT_SOURCE_UNAVAILABLE")
    context = {"usage": stage["usage"], "local_space": motion["emitter_local_spaces"].get(emitter),
               "sim_target": motion["emitter_sim_targets"].get(emitter),
               "determinism": motion["emitter_random_contexts"].get(emitter, {}).get("deterministic")}
    parameters = source_system_parameters(motion, emitter)
    if engine_parameters is not None and not isinstance(engine_parameters, dict):
        raise ValueError("INITIALIZE_ENGINE_CONTEXT_INVALID")
    for name, value in (engine_parameters or {}).items():
        if not isinstance(name, str) or not name.startswith("Engine."):
            raise ValueError("INITIALIZE_ENGINE_CONTEXT_NAME_INVALID")
        value = copy.deepcopy(value)  # birth snapshot, not a live mutable alias
        parameters[name] = value
        parameters.setdefault("InputMap", {})[name] = value
    intrinsic_state = copy.deepcopy(vm_intrinsics) if vm_intrinsics is not None else {}
    if not isinstance(intrinsic_state, dict):
        raise ValueError("INITIALIZE_VM_CONTEXT_INVALID")
    for rng_name in ("Niagara.GpuRandom", "Niagara.CpuVectorVmRandom"):
        if rng_name in intrinsic_state:
            if not isinstance(intrinsic_state[rng_name], dict):
                raise ValueError("INITIALIZE_VM_CONTEXT_INVALID")
            if intrinsic_state[rng_name].get("sim_target") != context["sim_target"]:
                raise ValueError("INITIALIZE_VM_BACKEND_MISMATCH")
    parameters = bind_callsite_parameters(stage, call, parameters,
        defer_unresolved=True, assignment_graphs=graphs, compiler_context=context,
        intrinsics=intrinsic_state)
    switches = resolve_callsite_static_switches(graph, call, graph.get("source_enum_root"))
    switches.update(resolve_compiler_static_switches(graph, **context))
    outputs = evaluate_graph(graph, parameters, switches, function_graphs=graphs,
        omit_independent_fields=omit_independent_fields, compiler_context=context,
        intrinsics=intrinsic_state)
    fields = {name: value for name, value in outputs.items() if name.startswith("Particles.")}
    if vm_intrinsics is not None:
        vm_intrinsics.clear()
        vm_intrinsics.update(intrinsic_state)
    return {"status": "SOURCE_BIRTH_EVALUATED_HOST_ONLY", "source_identity": identity,
            "source_version": call.get("selected_script_version"), "source_sha256": graph["source_sha256"],
            "source_stage": stage["script"], "context": context, "fields": fields,
            "runtime_admitted": False, "physical_executed": False}


def _constant_initialize(motion, emitter):
    """Compile a source-selected constant birth residual, not a frozen RNG.

    MaterialRandom remains a declared unexecuted residual. Projection rejects
    cross-reads: random lifetime/size/position never become sampled constants.
    Runtime/material consumers must not admit this as a complete initialization.
    """
    graphs = motion.get("source_module_graphs", {})
    omitted = ["Particles.MaterialRandom", "Particles.Mass", "Particles.MeshIndex",
               "Particles.SpriteRotation", "Particles.SpriteSize", "Particles.UVScale",
               "Particles.RibbonFacing", "Particles.RibbonTwist", "Particles.RibbonWidth"]
    update = _one_stage(motion["stages"], motion["emitter_stage_scripts"][emitter]["update"],
                        "SEMANTIC_UPDATE_STAGE_AMBIGUOUS")
    current_color = _color_operation(update, graphs) if update else None
    if current_color is not None:
        # Render-only residual: the canonical current Color operator dominates
        # the initial color before each draw. No random birth color is frozen.
        # Physics/event readers of Mass/Color remain full-effect obligations.
        omitted.append("Particles.Color")
    evaluated = evaluate_initialize_birth(motion, emitter, omit_independent_fields=omitted)
    context, fields = evaluated["context"], evaluated["fields"]
    # Nonzero WORLD position still requires a current owner transform. Do not
    # treat an unavailable context as zero or admit moving-owner snapshots.
    if context["local_space"] is not True:
        raise ValueError("INITIALIZE_CONSTANT_CURRENT_SPACE_REQUIRED")
    if current_color is not None:
        fields["Particles.Color"] = (1.0, 1.0, 1.0, 1.0) # unused before source current overwrite
    required = {"Particles.Lifetime", "Particles.Scale", "Particles.Color", "Particles.Position"}
    if not required <= fields.keys():
        raise ValueError("INITIALIZE_CONSTANT_RENDER_FIELDS_MISSING")
    return {**evaluated, "status": "SOURCE_EVALUATED_CONSTANT_RESIDUAL",
            "unexecuted_outputs": omitted, "color_replaced_by_current_update": current_color is not None,
            "full_initialization": False}


def _particle_setup(stages, emitter, stage_scripts, source_initialize=None):
    """Diagnostic lowering of source init/emission values, never exact UE enum parity."""
    spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    emitter_update = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "emitter_update"),
                                "SEMANTIC_EMITTER_UPDATE_STAGE_AMBIGUOUS")
    unsupported = {"status": "UNSUPPORTED", "reason": "INITIALIZE_OR_EMISSION_UNAVAILABLE"}
    if spawn is None or emitter_update is None:
        return unsupported
    initializer_issue = _initialize_call_chain_status(spawn)
    if initializer_issue and source_initialize is None:
        return {"status": "UNSUPPORTED", "reason": initializer_issue}
    rate_calls = sum(row.get("display_name") == "SpawnRate"
                     for row in emitter_update.get("function_calls", []))
    burst_calls = sum(row.get("display_name") == "SpawnBurst_Instantaneous"
                      for row in emitter_update.get("function_calls", []))
    if (sum(row.get("display_name") == "InitializeParticle"
            for row in spawn.get("function_calls", [])) != 1
            or (rate_calls, burst_calls) not in ((1, 0), (0, 1), (1, 1))):
        return unsupported
    lifetime_mode = _mode_literal(spawn, "Lifetime Mode")
    scale_mode = _mode_literal(spawn, "Mesh Scale Mode")
    if source_initialize is not None:
        fields = source_initialize["fields"]
        life_values = [fields["Particles.Lifetime"]] * 2
        axis_scale = list(fields["Particles.Scale"])
        scale_values = [1.0, 1.0]
        color = list(fields["Particles.Color"])
        lifetime_mode, scale_mode = "SOURCE_CONSTANT", "SOURCE_VECTOR3"
    elif lifetime_mode not in ("NewEnumerator0", "NewEnumerator1") or scale_mode not in (
            "NewEnumerator1", "NewEnumerator3", "NewEnumerator4"):
        return {"status": "UNSUPPORTED", "reason": "INITIALIZE_MODE_NOT_MAPPED",
                "lifetime_mode_literal": lifetime_mode,
                "mesh_scale_mode_literal": scale_mode}
    if source_initialize is not None:
        pass  # exact source-evaluated fields above, not enum/rapid-value inference
    elif lifetime_mode == "NewEnumerator0":
        life = _unique_suffix(spawn, ".InitializeParticle.Lifetime")
        life_values = [life, life]
    else:
        life_values = [_unique_suffix(spawn, suffix) for suffix in (
            ".InitializeParticle.Lifetime Min", ".InitializeParticle.Lifetime Max")]
    if source_initialize is not None:
        pass
    elif scale_mode == "NewEnumerator4":
        axis_scale = _unique_suffix(spawn, ".InitializeParticle.Mesh Scale")
        scale_values = [1.0, 1.0]
    elif scale_mode == "NewEnumerator3":
        axis_scale = None
        uniform = _unique_suffix(spawn, ".InitializeParticle.Mesh Uniform Scale")
        scale_values = [uniform, uniform]
    else:
        axis_scale = None
        scale_values = [_unique_suffix(spawn, suffix) for suffix in (
            ".InitializeParticle.Mesh Uniform Scale Min",
            ".InitializeParticle.Mesh Uniform Scale Max")]
    if source_initialize is None:
        color = _unique_suffix(spawn, ".InitializeParticle.Color")
    rate_value = _unique_suffix(emitter_update, ".SpawnRate.SpawnRate") if rate_calls else None
    burst_values = [_unique_suffix(emitter_update, suffix) for suffix in (
        ".SpawnBurst_Instantaneous.Spawn Count",
        ".SpawnBurst_Instantaneous.Spawn Time",
        ".SpawnBurst_Instantaneous.Spawn Probability")] if burst_calls else []
    if any(value is None for value in life_values + scale_values + [color]
           + ([rate_value] if rate_calls else burst_values)) \
            or (scale_mode == "NewEnumerator4" and axis_scale is None):
        return {"status": "UNSUPPORTED", "reason": "INITIALIZE_VALUE_MISSING"}
    minimum_life, maximum_life, minimum_scale, maximum_scale = [
        _finite(value, "SEMANTIC_INITIALIZE_NONFINITE")
        for value in life_values + scale_values]
    rate = _finite(rate_value, "SEMANTIC_SPAWN_RATE_NONFINITE") if rate_calls else 0.0
    burst_count = 0
    burst_time = 0.0
    if burst_calls:
        count = _finite(burst_values[0], "SEMANTIC_BURST_COUNT_NONFINITE")
        burst_time = _finite(burst_values[1], "SEMANTIC_BURST_TIME_NONFINITE")
        probability = _finite(burst_values[2], "SEMANTIC_BURST_PROBABILITY_NONFINITE")
        if (not count.is_integer() or not 1 <= count <= 128
                or burst_time != 0.0 or probability != 1.0
                or _mode_literal(emitter_update, "Use Spawn Probability") not in (None, "false")
                or _mode_literal(emitter_update, "Scale Spawn Count") not in (None, "false")):
            return {"status": "UNSUPPORTED", "reason": "BURST_SCHEDULE_UNSUPPORTED"}
        burst_count = int(count)
        if rate_calls:
            burst_call = next(row for row in emitter_update["function_calls"]
                              if row.get("display_name") == "SpawnBurst_Instantaneous")
            if (burst_call.get("function_script") !=
                    "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"
                    or burst_call.get("selected_script_version") not in (
                        "2bf98148-4c8c7d22-b0e909bb-fe8aac7d",
                        "d8b33315-4794fc85-29c27191-50426501")):
                return {"status": "UNSUPPORTED",
                        "reason": "COMBINED_BURST_VERSION_UNVERIFIED"}
    if axis_scale is not None:
        axis_scale = _ue_vector(axis_scale, "SEMANTIC_MESH_AXIS_SCALE_INVALID")
        # Axis scale changes extent, not mesh vertex capacity. Use the same
        # bounded positive range as uniform scale; UE donor scales 70/150 are
        # legitimate and were rejected by the unrelated old 64x ceiling.
        if any(component <= 0.0 or component > 1024.0 for component in axis_scale):
            return {"status": "UNSUPPORTED", "reason": "INITIALIZE_AXIS_SCALE_UNSUPPORTED"}
    if (not isinstance(color, list) or len(color) != 4
            or not 0.0 < minimum_life <= maximum_life <= 30.0
            or not 0.0 < minimum_scale <= maximum_scale <= 1024.0
            or (rate_calls and not 0.0 < rate <= 1000.0)):
        return {"status": "UNSUPPORTED", "reason": "INITIALIZE_RANGE_UNSUPPORTED"}
    color = [_finite(value, "SEMANTIC_INITIALIZE_COLOR_NONFINITE") for value in color]
    if any(value < 0.0 or value > 128.0 for value in color):
        return {"status": "UNSUPPORTED", "reason": "INITIALIZE_COLOR_RANGE_UNSUPPORTED"}
    # +1 retains the particle born at the endpoint; never silently cap the population.
    budget = (math.ceil(rate * maximum_life) + 1 if rate_calls else 0) + burst_count
    if budget > 128:
        return {"status": "UNSUPPORTED", "reason": "INITIALIZE_BUDGET_EXCEEDS_SOLUM"}
    return {"status": "BOUNDED_ADAPTATION", "source_spawn_stage": spawn["script"],
            "source_emitter_update_stage": emitter_update["script"],
            "lifetime_mode_literal": lifetime_mode,
            "mesh_scale_mode_literal": scale_mode,
            "color_mode_literal": _mode_literal(spawn, "Color Mode"),
            "source_initialize": source_initialize,
            "mode_certainty": "SOURCE_EVALUATED_CONSTANT_RESIDUAL" if source_initialize else "INFERRED_SOURCE_FIELD_NOT_UE51_ENUM_ASSET"
            if lifetime_mode == "NewEnumerator0" or scale_mode in ("NewEnumerator3", "NewEnumerator4")
            else "UNVERIFIED_UE_ENUM_ORDER",
            "lifetime_seconds": [minimum_life, maximum_life],
            "mesh_scale": [minimum_scale, maximum_scale],
            "mesh_axis_scale_ue": axis_scale,
            "color_rgba": color, "spawn_rate_per_second": rate,
            "emission_kind": ("COMBINED_RATE_BURST_DIAGNOSTIC"
                              if rate_calls and burst_calls else
                              "CONTINUOUS_RATE" if rate_calls else
                              "INSTANT_BURST_DIAGNOSTIC"),
            "burst_count": burst_count, "burst_time_seconds": burst_time,
            "burst_source_version": (burst_call.get("selected_script_version")
                                     if rate_calls and burst_calls else None),
            "budget": budget}


def _sprite_setup(stages, emitter, stage_scripts):
    """Decode source sprite dimensions without pretending its update graph runs."""
    spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    emitter_update = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "emitter_update"),
                                "SEMANTIC_EMITTER_UPDATE_STAGE_AMBIGUOUS")
    if spawn is None or emitter_update is None:
        return {"status": "UNSUPPORTED", "reason": "SPRITE_INITIALIZE_OR_EMISSION_UNAVAILABLE"}
    initializer_issue = _initialize_call_chain_status(spawn)
    if initializer_issue:
        return {"status": "UNSUPPORTED", "reason": initializer_issue}
    rate_calls = sum(row.get("display_name") == "SpawnRate"
                     for row in emitter_update.get("function_calls", []))
    burst_calls = sum(row.get("display_name") == "SpawnBurst_Instantaneous"
                      for row in emitter_update.get("function_calls", []))
    if (sum(row.get("display_name") == "InitializeParticle"
            for row in spawn.get("function_calls", [])) != 1
            or (rate_calls, burst_calls) not in ((1, 0), (1, 1), (0, 1))):
        return {"status": "UNSUPPORTED", "reason": "SPRITE_INITIALIZE_OR_RATE_NOT_UNIQUE"}
    lifetime_mode = _mode_literal(spawn, "Lifetime Mode")
    size_mode = _mode_literal(spawn, "Sprite Size Mode")
    # The UE5.1 ENiagara_LifetimeMode and ENiagara_SizeScaleMode assets map
    # NewEnumerator0=Direct Set and NewEnumerator3=Uniform respectively.
    if lifetime_mode not in ("NewEnumerator0", "NewEnumerator1") or size_mode not in (
            "NewEnumerator1", "NewEnumerator2", "NewEnumerator3") or (
            lifetime_mode == "NewEnumerator0" and size_mode != "NewEnumerator3"):
        return {"status": "UNSUPPORTED", "reason": "SPRITE_INITIALIZE_MODE_NOT_MAPPED",
                "lifetime_mode_literal": lifetime_mode, "sprite_size_mode_literal": size_mode}
    if lifetime_mode == "NewEnumerator0":
        lifetime = _unique_suffix(spawn, ".InitializeParticle.Lifetime")
        life_values = [lifetime, lifetime]
    else:
        life_values = [_unique_suffix(spawn, suffix) for suffix in (
            ".InitializeParticle.Lifetime Min", ".InitializeParticle.Lifetime Max")]
    size_suffixes = (
        (".InitializeParticle.Uniform Sprite Size Min",
         ".InitializeParticle.Uniform Sprite Size Max")
        if size_mode == "NewEnumerator1" else
        (".InitializeParticle.Sprite Size Min", ".InitializeParticle.Sprite Size Max")
        if size_mode == "NewEnumerator2" else ())
    if size_mode == "NewEnumerator3":
        direct_size = _unique_suffix(spawn, ".InitializeParticle.Uniform Sprite Size")
        size_values = [direct_size, direct_size]
    else:
        size_values = [_unique_suffix(spawn, suffix) for suffix in size_suffixes]
    color = _unique_suffix(spawn, ".InitializeParticle.Color")
    rate_value = _unique_suffix(emitter_update, ".SpawnRate.SpawnRate") if rate_calls else None
    if any(value is None for value in life_values + size_values + [color]
           + ([rate_value] if rate_calls else [])):
        return {"status": "UNSUPPORTED", "reason": "SPRITE_INITIALIZE_VALUE_MISSING"}
    min_life, max_life = [
        _finite(value, "SEMANTIC_SPRITE_INITIALIZE_NONFINITE") for value in life_values]
    if size_mode in ("NewEnumerator1", "NewEnumerator3"):
        min_size_cm, max_size_cm = [
            _finite(value, "SEMANTIC_SPRITE_INITIALIZE_NONFINITE") for value in size_values]
        size_meters = {"sprite_size_meters": [min_size_cm * .01, max_size_cm * .01]}
        valid_size = 0 < min_size_cm <= max_size_cm <= 100000
    else:
        if any(not isinstance(value, list) or len(value) != 2 for value in size_values):
            return {"status": "UNSUPPORTED", "reason": "SPRITE_VECTOR2_SIZE_ARITY_INVALID"}
        min_xy = [_finite(value, "SEMANTIC_SPRITE_INITIALIZE_NONFINITE")
                  for value in size_values[0]]
        max_xy = [_finite(value, "SEMANTIC_SPRITE_INITIALIZE_NONFINITE")
                  for value in size_values[1]]
        valid_size = all(0 < lo <= hi <= 100000 for lo, hi in zip(min_xy, max_xy))
        size_meters = {"sprite_size_xy_meters": {
            "min": [value * .01 for value in min_xy],
            "max": [value * .01 for value in max_xy]}}
    rate = _finite(rate_value, "SEMANTIC_SPRITE_RATE_NONFINITE") if rate_calls else 0.0
    if (not 0 < min_life <= max_life <= 30 or not valid_size
            or (rate_calls and not 0 < rate <= 1000)
            or not isinstance(color, list) or len(color) != 4):
        return {"status": "UNSUPPORTED", "reason": "SPRITE_INITIALIZE_RANGE_UNSUPPORTED"}
    rgba = [_finite(value, "SEMANTIC_SPRITE_COLOR_NONFINITE") for value in color]
    if any(value < 0 or value > 1024 for value in rgba):
        return {"status": "UNSUPPORTED", "reason": "SPRITE_HDR_COLOR_RANGE_UNSUPPORTED"}
    burst = None
    if burst_calls:
        burst_values = [_unique_suffix(emitter_update, suffix) for suffix in (
            ".SpawnBurst_Instantaneous.Spawn Count",
            ".SpawnBurst_Instantaneous.Spawn Time",
            ".SpawnBurst_Instantaneous.Spawn Probability")]
        if any(value is None for value in burst_values):
            return {"status": "UNSUPPORTED", "reason": "SPRITE_BURST_VALUE_MISSING"}
        count, time, probability = [
            _finite(value, "SEMANTIC_SPRITE_BURST_NONFINITE") for value in burst_values]
        if not count.is_integer() or not 0 <= count <= 128 or not 0 <= time <= 30 \
                or not 0 <= probability <= 1:
            return {"status": "UNSUPPORTED", "reason": "SPRITE_BURST_RANGE_UNSUPPORTED"}
        burst_call = next(row for row in emitter_update["function_calls"]
                          if row.get("display_name") == "SpawnBurst_Instantaneous")
        source_version = burst_call.get("selected_script_version")
        simple_burst = (count >= 1 and time == 0.0 and probability == 1.0
            and burst_call.get("function_script") ==
                "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"
            and source_version in ("2bf98148-4c8c7d22-b0e909bb-fe8aac7d",
                                   "d8b33315-4794fc85-29c27191-50426501")
            and _mode_literal(emitter_update, "Use Spawn Probability") in (None, "false")
            and _mode_literal(emitter_update, "Scale Spawn Count") in (None, "false"))
        if not rate_calls and not simple_burst:
            return {"status": "UNSUPPORTED", "reason": "SPRITE_BURST_ONLY_SCHEDULE_UNVERIFIED"}
        burst = {"count": int(count), "time_seconds": time,
                 "probability": probability, "source_version": source_version,
                 "execution_status": (("BOUNDED_RATE_BURST_DIAGNOSTIC" if rate_calls
                                       else "BOUNDED_INSTANT_BURST_DIAGNOSTIC") if simple_burst
                                      else "NOT_LOWERED")}
    # Capacity is an obligation, not a license to cap source population.
    budget = (math.ceil(rate * max_life) + 1 if rate_calls else 0) + (burst["count"] if burst else 0)
    if budget > 128:
        return {"status": "UNSUPPORTED", "reason": "SPRITE_BUDGET_EXCEEDS_SOLUM"}
    return {"status": "BOUNDED_ADAPTATION", "source_spawn_stage": spawn["script"],
            "source_emitter_update_stage": emitter_update["script"],
            "mode_certainty": ("VERIFIED_UE51_DIRECT_LIFETIME_UNIFORM_SIZE_ENUMS"
                               if lifetime_mode == "NewEnumerator0" and size_mode == "NewEnumerator3"
                               else "UNVERIFIED_UE51_ENUM_ORDER" if size_mode == "NewEnumerator1"
                               else "INFERRED_VECTOR2_SIZE_FROM_SOURCE_FIELDS"
                               if size_mode == "NewEnumerator2"
                               else "VERIFIED_UE51_UNIFORM_SIZE_ENUM"),
            "lifetime_mode_literal": lifetime_mode, "sprite_size_mode_literal": size_mode,
            "lifetime_seconds": [min_life, max_life],
            **size_meters,
            "color_rgba": rgba, "spawn_rate_per_second": rate,
            "burst": burst, "budget": budget,
            "emission_kind": ("INSTANT_BURST_DIAGNOSTIC"
                              if burst and not rate_calls else
                              "COMBINED_RATE_BURST_DIAGNOSTIC"
                              if burst and burst["execution_status"] ==
                              "BOUNDED_RATE_BURST_DIAGNOSTIC" else
                              "CONTINUOUS_RATE_WITH_UNLOWERED_BURST" if burst else
                              "CONTINUOUS_RATE"),
            "update_execution_status": "NOT_LOWERED"}


def _ribbon_setup(stages, emitter, stage_scripts):
    """Preserve direct ribbon particle inputs without applying mesh-size enum rules.

    This certifies serialized values, not UE Tube topology or force simulation.
    A mesh-scale mode has no bearing on the width of a ribbon particle.
    """
    spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                       "SEMANTIC_RIBBON_SPAWN_STAGE_AMBIGUOUS")
    emitter_update = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "emitter_update"),
                                "SEMANTIC_RIBBON_RATE_STAGE_AMBIGUOUS")
    if spawn is None or emitter_update is None:
        return {"status": "UNSUPPORTED", "reason": "RIBBON_INITIALIZE_OR_RATE_UNVERIFIED"}
    initializer_issue = _initialize_call_chain_status(spawn)
    if initializer_issue:
        return {"status": "UNSUPPORTED", "reason": initializer_issue}
    if (sum(row.get("display_name") == "InitializeParticle"
            for row in spawn.get("function_calls", [])) != 1
            or sum(row.get("display_name") == "SpawnRate"
                   for row in emitter_update.get("function_calls", [])) != 1):
        return {"status": "UNSUPPORTED", "reason": "RIBBON_INITIALIZE_OR_RATE_NOT_UNIQUE"}
    life_mode = _mode_literal(spawn, "Lifetime Mode")
    width_mode = _mode_literal(spawn, "Ribbon Width Mode")
    if life_mode != "NewEnumerator0" or width_mode != "NewEnumerator1":
        return {"status": "UNSUPPORTED", "reason": "RIBBON_INITIALIZE_MODE_NOT_MAPPED",
                "lifetime_mode_literal": life_mode, "ribbon_width_mode_literal": width_mode}
    lifetime = _unique_suffix(spawn, ".InitializeParticle.Lifetime")
    width = _unique_suffix(spawn, ".InitializeParticle.Ribbon Width")
    rate = _unique_suffix(emitter_update, ".SpawnRate.SpawnRate")
    color = _unique_suffix(spawn, ".InitializeParticle.Color")
    if any(value is None for value in (lifetime, width, rate, color)):
        return {"status": "UNSUPPORTED", "reason": "RIBBON_INITIALIZE_VALUE_MISSING"}
    lifetime = _finite(lifetime, "SEMANTIC_RIBBON_VALUE_NONFINITE")
    width = _finite(width, "SEMANTIC_RIBBON_VALUE_NONFINITE")
    rate = _finite(rate, "SEMANTIC_RIBBON_VALUE_NONFINITE")
    if (not isinstance(color, list) or len(color) != 4
            or not 0 < lifetime <= 30 or not 0 < width <= 100000
            or not 0 < rate <= 1000):
        return {"status": "UNSUPPORTED", "reason": "RIBBON_INITIALIZE_RANGE_UNSUPPORTED"}
    rgba = [_finite(value, "SEMANTIC_RIBBON_COLOR_NONFINITE") for value in color]
    if any(value < 0 or value > 1024 for value in rgba):
        return {"status": "UNSUPPORTED", "reason": "RIBBON_COLOR_RANGE_UNSUPPORTED"}
    budget = math.ceil(rate * lifetime) + 1
    if budget > 128:
        return {"status": "UNSUPPORTED", "reason": "RIBBON_PARTICLE_BUDGET_EXCEEDS_SOLUM"}
    color_update = _ribbon_color_update(stages, emitter, stage_scripts)
    return {"status": "BOUNDED_ADAPTATION", "source_spawn_stage": spawn["script"],
            "source_emitter_update_stage": emitter_update["script"],
            "lifetime_mode_literal": life_mode, "ribbon_width_mode_literal": width_mode,
            "mode_certainty": "DIRECT_FIELDS_ENUM_ORDER_UNVERIFIED",
            "lifetime_seconds": [lifetime, lifetime],
            "ribbon_width_meters": width * .01, "color_rgba": rgba,
            "color_update": color_update,
            "spawn_rate_per_second": rate, "budget": budget,
            "tube_geometry_status": "NOT_EXECUTED",
            "update_execution_status": "NOT_LOWERED"}


def _ribbon_color_update(stages, emitter, stage_scripts):
    """Lower only UE Color module's verified normalized-age curve inputs.

    Color's Niagara graph writes Particles.Color from Module.Color and multiplies
    alpha by Module.Scale Alpha.  Other UpdateScript operations remain unlowered.
    """
    update = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "update"),
                        "SEMANTIC_RIBBON_UPDATE_STAGE_AMBIGUOUS")
    if update is None:
        return {"status": "NOT_LOWERED", "reason": "UPDATE_GRAPH_UNVERIFIED"}
    modules = [call for call in update.get("function_calls", [])
               if call.get("display_name") == "Color"]
    if not modules:
        return {"status": "NOT_PRESENT"}
    if len(modules) != 1 or modules[0].get("function_script") != \
            "/Niagara/Modules/Update/Color/Color.Color":
        raise ValueError("SEMANTIC_RIBBON_COLOR_MODULE_UNSUPPORTED")
    color = _assignment(update, "Color.Color")
    alpha_scale = _assignment(update, "Color.Scale Alpha")
    color_input = _assignment(update, "ColorFromCurve.ColorCurve")
    scale_input = _assignment(update, "FloatFromCurve.FloatCurve")
    def linked_curve(output, source, function):
        return (output is not None and source is not None
                and output.get("source_kind") == "LINKED_CURVE_FUNCTION"
                and output.get("source_function") == function
                and source.get("source_kind") == "CURVE_DATA_INTERFACE"
                and output.get("curve_object") == source.get("curve_object")
                and output.get("curve_channels") == source.get("curve_channels")
                and output.get("curve_scale") in (None, 1.0))

    if not linked_curve(color, color_input,
                        "/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve") \
            or not linked_curve(alpha_scale, scale_input,
                                "/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve"):
        return {"status": "NOT_LOWERED", "reason": "COLOR_CURVE_LINK_NOT_VERIFIED"}

    def channels(row, expected):
        source = row.get("curve_channels")
        if not isinstance(source, list) or [item.get("channel") for item in source] != expected:
            raise ValueError("SEMANTIC_RIBBON_COLOR_CHANNELS_INVALID")
        result = []
        for channel in source:
            keys = channel.get("keys")
            if not isinstance(keys, list) or not 1 <= len(keys) <= 32:
                raise ValueError("SEMANTIC_RIBBON_COLOR_KEYS_INVALID")
            lowered, previous = [], -math.inf
            for key in keys:
                time = _finite(key.get("time"), "SEMANTIC_RIBBON_COLOR_TIME_INVALID")
                mode = key.get("interp_mode")
                if not 0 <= time <= 1 or time <= previous or mode not in _INTERPOLATION:
                    raise ValueError("SEMANTIC_RIBBON_COLOR_KEY_INVALID")
                previous = time
                lowered.append({"time": time,
                                "value": _finite(key.get("value"), "SEMANTIC_RIBBON_COLOR_VALUE_INVALID"),
                                "arrive_tangent": _finite(key.get("arrive_tangent"), "SEMANTIC_RIBBON_COLOR_TANGENT_INVALID"),
                                "leave_tangent": _finite(key.get("leave_tangent"), "SEMANTIC_RIBBON_COLOR_TANGENT_INVALID"),
                                "interpolation": _INTERPOLATION[mode]})
            result.append(lowered)
        return result

    return {"status": "BOUNDED_COLOR_MODULE",
            "source_function": modules[0]["function_script"],
            "time_domain": "PARTICLE_NORMALIZED_AGE",
            "channels": channels(color, ["RedCurve", "GreenCurve", "BlueCurve", "AlphaCurve"]),
            "alpha_scale": channels(alpha_scale, ["Curve"])[0]}


def diagnose_particle_setup(motion, emitter, consumer):
    """Independent spawn diagnosis, even when update lowering fails first."""
    stages = motion.get("stages", [])
    stage_scripts = motion.get("emitter_stage_scripts", {}).get(emitter, {})
    spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    if consumer in ("MESH", "SPRITE", "RIBBON") and spawn and _initialize_call_chain_status(spawn) == "INITIALIZE_VERSION_UNLOWERED":
        try:
            return _source_birth_setup(motion, emitter, consumer)
        except (KeyError, TypeError, ValueError) as exc:
            return {"status": "UNSUPPORTED", "reason": str(exc)}
    if consumer == "SPRITE":
        return _sprite_setup(stages, emitter, stage_scripts)
    if consumer == "RIBBON":
        return _ribbon_setup(stages, emitter, stage_scripts)
    if consumer == "MESH":
        spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                           "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
        if spawn and _initialize_call_chain_status(spawn) == "INITIALIZE_VERSION_UNLOWERED":
            try:
                residual = _constant_initialize(motion, emitter)
            except (KeyError, TypeError, ValueError) as exc:
                return {"status": "UNSUPPORTED", "reason": str(exc)}
            return _particle_setup(stages, emitter, stage_scripts, source_initialize=residual)
        return _particle_setup(stages, emitter, stage_scripts)
    raise ValueError("SEMANTIC_RENDERER_CONSUMER_UNSUPPORTED")


def _source_birth_setup(motion, emitter, consumer):
    """Join live Initialize to the existing bounded emission/clock consumer.

    The envelope sizes buffers only. It NEVER replaces actual per-birth fields.
    Source emission scheduling/GPU composite parity remain independent gates.
    """
    from .birth_program import compile_initialize_birth, field_bounds
    program = compile_initialize_birth(motion, emitter)
    life = field_bounds(program, "Particles.Lifetime")[0]
    if not 0 < life[0] <= life[1] <= 30:
        raise ValueError("BIRTH_LIFETIME_ENVELOPE_UNSUPPORTED")
    shape_field = {"MESH":"Particles.Scale", "SPRITE":"Particles.SpriteSize",
                   "RIBBON":"Particles.RibbonWidth"}[consumer]
    extent = field_bounds(program, shape_field)
    limit = 1024 if consumer == "MESH" else 100000
    if len(extent) != {"MESH":3,"SPRITE":2,"RIBBON":1}[consumer] or any(
            not 0 < lo <= hi <= limit for lo, hi in extent):
        raise ValueError("BIRTH_EXTENT_ENVELOPE_UNSUPPORTED:" + shape_field)
    if consumer == "SPRITE" and "Particles.UVScale" in program["fields"]:
        # Generic arbitrary UV scale is a separate material/atlas contract.
        # This consumer supports the source Initialize flip (+/-1) profile.
        if any(lo < -1 or hi > 1 for lo, hi in field_bounds(program, "Particles.UVScale")):
            raise ValueError("BIRTH_SPRITE_UV_SCALE_NOT_FLIP_PROFILE")
    pointers = motion["emitter_stage_scripts"][emitter]
    update = _one_stage(motion["stages"], pointers["emitter_update"],
                        "SEMANTIC_EMITTER_UPDATE_STAGE_AMBIGUOUS")
    if not update or update.get("blockers"):
        raise ValueError("BIRTH_EMISSION_STAGE_UNVERIFIED")
    calls = update.get("function_calls", [])
    rates = [r for r in calls if r.get("display_name") == "SpawnRate"]
    bursts = [r for r in calls if r.get("display_name") == "SpawnBurst_Instantaneous"]
    if (len(rates), len(bursts)) not in ((1, 0), (0, 1), (1, 1)):
        raise ValueError("BIRTH_EMISSION_SCHEDULE_UNSUPPORTED")
    rate = _finite(_unique_suffix(update, ".SpawnRate.SpawnRate"),
                   "BIRTH_RATE_VALUE_UNAVAILABLE") if rates else 0.
    if rates and not 0 < rate <= 1000:
        raise ValueError("BIRTH_RATE_RANGE_UNSUPPORTED")
    count = 0
    if bursts:
        burst = bursts[0]
        values = [_finite(_unique_suffix(update, ".SpawnBurst_Instantaneous." + field),
                          "BIRTH_BURST_VALUE_UNAVAILABLE")
                  for field in ("Spawn Count", "Spawn Time", "Spawn Probability")]
        n, time, probability = values
        if (burst.get("function_script") != "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous"
                or burst.get("selected_script_version") not in (
                    "2bf98148-4c8c7d22-b0e909bb-fe8aac7d", "d8b33315-4794fc85-29c27191-50426501")
                or not n.is_integer() or not 1 <= n <= 128 or time != 0 or probability != 1
                or _mode_literal(update, "Use Spawn Probability") not in (None, "false")
                or _mode_literal(update, "Scale Spawn Count") not in (None, "false")):
            raise ValueError("BIRTH_BURST_SCHEDULE_UNVERIFIED")
        count = int(n)
    budget = count + (math.ceil(rate * life[1]) + 1 if rates else 0)
    if not 1 <= budget <= 128:
        raise ValueError("BIRTH_CAPACITY_EXCEEDS_SOLUM")
    setup = {"status": "SOURCE_BIRTH_PROGRAM_DIAGNOSTIC",
             "mode_certainty": "SOURCE_SELECTED_LIVE_PROGRAM",
             "birth_program": program, "consumer": consumer,
             "lifetime_seconds": list(life), "budget": budget,
             "spawn_rate_per_second": rate, "burst_count": count,
             "source_emitter_update_stage": update["script"],
             "emission_kind": "COMBINED_RATE_BURST_DIAGNOSTIC" if count and rates else
                              "INSTANT_BURST_DIAGNOSTIC" if count else "CONTINUOUS_RATE",
             "emission_parity": "BOUNDED_SOLUM_DISPATCH_NOT_UE_SCHEDULER",
             "full_initialization": False, "update_execution_status": "NOT_LOWERED"}
    if consumer == "MESH":
        setup.update(mesh_scale=[1., 1.], mesh_axis_scale_ue=[hi for lo, hi in extent])
    elif consumer == "SPRITE":
        setup["sprite_size_xy_meters"] = {"min": [lo*.01 for lo, hi in extent],
                                         "max": [hi*.01 for lo, hi in extent]}
    else:
        setup.update(ribbon_width_meters=extent[0][1]*.01,
                     tube_geometry_status="NOT_EXECUTED")
    return setup


def _ue_vector(value, reason):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(reason)
    return [_finite(component, reason) for component in value]


def _ue_to_solum(vector):
    # Existing importer mesh/scene convention: UE cm (X,Y,Z) -> SOLUM m (Y,Z,-X).
    return [vector[1] * .01, vector[2] * .01, -vector[0] * .01]


def _initial_velocity(stages, emitter, stage_scripts):
    spawn = _one_stage(stages, _active_stage_path(emitter, stage_scripts, "spawn"),
                       "SEMANTIC_SPAWN_STAGE_AMBIGUOUS")
    if spawn is None:
        return None
    rows = [row for row in spawn.get("typed_assignments", [])
            if row.get("target_name") == "AddVelocity.Velocity"]
    if len(rows) > 1:
        raise ValueError("SEMANTIC_VELOCITY_TARGET_AMBIGUOUS")
    if not rows:
        return None
    row = rows[0]
    if (row.get("source_kind") != "LINKED_FUNCTION_UNEXECUTED"
            or not str(row.get("source_function", "")).endswith(
                "/RandomRangeVector.RandomRangeVector")):
        raise ValueError("SEMANTIC_VELOCITY_SOURCE_UNSUPPORTED")
    parameters = row.get("source_function_rapid_parameters", [])
    def parameter(name):
        found = [item.get("value") for item in parameters if item.get("name") == name]
        if len(found) != 1:
            raise ValueError("SEMANTIC_VELOCITY_RANGE_UNVERIFIED")
        return found[0]
    minimum = _ue_vector(parameter("Minimum"), "SEMANTIC_VELOCITY_RANGE_UNVERIFIED")
    maximum = _ue_vector(parameter("Maximum"), "SEMANTIC_VELOCITY_RANGE_UNVERIFIED")
    # Only the identity AddVelocity transform can be mapped without the hidden UE module body.
    identity = ((".AddVelocity.Rotation Angle", 0.0),
                (".AddVelocity.Velocity Speed Scale", 1.0),
                (".AddVelocity.Rotation Quaternion", [0.0, 0.0, 0.0, 1.0]),
                (".AddVelocity.Yaw / Pitch / Roll", [0.0, 0.0, 0.0]),
                (".AddVelocity.Additional Yaw / Pitch / Roll", [0.0, 0.0, 0.0]))
    for suffix, expected in identity:
        if _unique_suffix(spawn, suffix) != expected:
            raise ValueError("SEMANTIC_VELOCITY_TRANSFORM_UNVERIFIED")
    transformed_min = _ue_to_solum(minimum)
    transformed_max = _ue_to_solum(maximum)
    return {"operation": "INITIAL_VELOCITY_UE_RANDOM_VECTOR",
            "status": "BOUNDED_ADAPTATION", "source_target": "AddVelocity.Velocity",
            "source_function": row["source_function"], "source_stage": spawn["script"],
            "random_stream_certainty": "UNVERIFIED_UE_RANDOM_STREAM",
            "min_mps": [min(a, b) for a, b in zip(transformed_min, transformed_max)],
            "max_mps": [max(a, b) for a, b in zip(transformed_min, transformed_max)]}


def _constant_acceleration(stage):
    if sum(row.get("display_name") == "GravityForce"
           for row in stage.get("function_calls", [])) != 1:
        return None
    value = _unique_suffix(stage, ".GravityForce.Gravity")
    if value is None:
        raise ValueError("SEMANTIC_GRAVITY_VALUE_UNVERIFIED")
    vector = _ue_vector(value, "SEMANTIC_GRAVITY_VALUE_UNVERIFIED")
    acceleration = _ue_to_solum(vector)
    if any(abs(component) > 1000.0 for component in acceleration):
        raise ValueError("SEMANTIC_GRAVITY_UNBOUNDED")
    return {"operation": "CONSTANT_ACCELERATION_UE", "status": "BOUNDED_ADAPTATION",
            "source_stage": stage["script"], "source_module": "GravityForce",
            "solver_certainty": "ANALYTIC_CONSTANT_FORCE_NOT_UE_SOLVER_PARITY",
            "mps2": acceleration}


def _particle_state_contract(update, source_graphs=None):
    """Preserve the serialized ParticleState lifetime policy per emitter.

    This is call-site truth, not a claim that the complete module is lowered.
    In particular, disabling lifetime kill must never silently inherit the
    presenter's finite-lifetime particle rule.
    """
    calls = [call for call in update.get("function_calls", [])
             if call.get("function_script") ==
             "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"]
    if not calls:
        return {"status": "NOT_PRESENT"}
    if len(calls) != 1:
        return {"status": "AMBIGUOUS_CALL_COUNT", "call_count": len(calls)}
    call = calls[0]
    pins = [pin for pin in call.get("input_pins", [])
            if pin.get("name") == "Kill Particles When Lifetime Has Elapsed"]
    if len(pins) != 1 or pins[0].get("value_source") not in (
            "LITERAL_OVERRIDE", "AUTOGENERATED_DEFAULT") or pins[0].get("literal") not in (
            "true", "false"):
        return {"status": "LIFETIME_POLICY_INPUT_UNRESOLVED",
                "selected_script_version": call.get("selected_script_version")}
    result = {"status": "SERIALIZED_CALLSITE_POLICY",
            "selected_script_version": call.get("selected_script_version"),
            "kill_when_lifetime_elapsed": pins[0]["literal"] == "true",
            "execution_status": "MODULE_BODY_NOT_LOWERED"}
    version = call.get("selected_script_version")
    key = call["function_script"] + "|" + str(version)
    graph = (source_graphs or {}).get(key)
    if graph is None:
        return result
    # Both official UE5.0 and5.1 selected packages have exactly these bytes.
    # A different module revision must be re-derived, not admitted by its name.
    from .module_eval import bind_callsite_parameters, module_constant_input
    if (graph.get("source_identity") != call["function_script"]
            or graph.get("selected_version") != version
            or graph.get("source_sha256") !=
                "bc94b337bbb1036ef3f058b691494bcfa88e738390d9999edf78ef3a215ab09d"
            or version not in ("ae768863-410258ab-bb1aca98-a10435b9",
                               "5257d106-49130170-9e7d6b92-13dee327")):
        raise ValueError("SEMANTIC_PARTICLE_STATE_SOURCE_VERSION_UNVERIFIED")
    parameters = bind_callsite_parameters(update, call, assignment_graphs=source_graphs)
    if any(name in parameters for name in ("Module.Lifetime", "Module.DeltaTime")):
        raise ValueError("SEMANTIC_PARTICLE_STATE_CUSTOM_TIME_INPUT_UNLOWERED")
    loop = module_constant_input(graph, parameters, "Module.Loop Particles Lifetime")
    die = module_constant_input(graph, parameters,
        "Module.Let Infinitely Lived Particles Die When Emitter Deactivates")
    if type(loop) is not bool or type(die) is not bool:
        raise ValueError("SEMANTIC_PARTICLE_STATE_POLICY_TYPE_INVALID")
    kill = result["kill_when_lifetime_elapsed"]
    clamp_age = version == "5257d106-49130170-9e7d6b92-13dee327"
    flags = int(kill) | int(loop) << 1 | int(die) << 2 | int(clamp_age) << 3
    return {**result, "status": "BOUNDED_ADAPTATION",
            "execution_status": "SOURCE_DERIVED_CLOCK_SUBSET",
            "loop_lifetime": loop, "die_when_deactivated": die,
            "clamp_normalized_age_when_kill": clamp_age,
            "kill_threshold": "SAFE_LIFETIME" if clamp_age else "SAFE_LIFETIME_MINUS_0_0001",
            "preserve_positive_lifetime_first_frame": clamp_age,
            "source_sha256": graph["source_sha256"], "policy_flags": flags,
            "runtime_blocker": "INFINITE_DEACTIVATION_REQUIRES_FRAME_STATE"
                if not kill and die else None,
            "scope": "CLOCK_ALIVE_ONLY_NOT_OTHER_UPDATE_MODULES",
            "runtime_limits": ["FINITE_RATE_KILL_ONLY", "BURST_INFINITE_NONRECYCLING",
                               "INFINITE_DEACTIVATION_REQUIRES_FRAME_STATE"]}


def particle_state_executor_blocker(state, setup=None):
    """One importer decision; canonical Java compiler independently validates emission bounds."""
    status = state.get("status", "NOT_PRESENT")
    if status == "NOT_PRESENT":
        return None
    if status == "SERIALIZED_CALLSITE_POLICY":
        return ("PARTICLE_STATE_LIFETIME_KILL_DISABLED_EXECUTOR_MISSING"
                if state.get("kill_when_lifetime_elapsed") is False else None)
    if (status != "BOUNDED_ADAPTATION"
            or state.get("execution_status") != "SOURCE_DERIVED_CLOCK_SUBSET"):
        return "PARTICLE_STATE_POLICY_UNRESOLVED:" + str(status)
    if state.get("runtime_blocker"):
        return state["runtime_blocker"]
    if not state.get("kill_when_lifetime_elapsed") and \
            (setup or {}).get("spawn_rate_per_second", 0) > 0:
        return "INFINITE_RATE_REQUIRES_NONRECYCLING_CAPACITY"
    return None


_CURVE_OPERATIONS = ((_DYNAMIC_X, "DYNAMIC_MATERIAL_0_X", 1),
                     ("DynamicMaterialParameters.Index 0 Param 2", "DYNAMIC_MATERIAL_0_Y", 1),
                     ("DynamicMaterialParameters.Index 0 Param 3", "DYNAMIC_MATERIAL_0_Z", 1),
                     ("DynamicMaterialParameters.Index 0 Param 4", "DYNAMIC_MATERIAL_0_W", 1),
                     (_MESH_SCALE, "MESH_SCALE_UE_XYZ", 3),
                     (_PARTICLE_ALPHA, "PARTICLE_ALPHA_CURVE", 1))


def _source_update_call(update, graphs, identity, expected_hash):
    from .module_eval import bind_callsite_parameters
    calls = [call for call in update.get("function_calls", [])
             if call.get("function_script") == identity]
    if not calls:
        return None, None, None
    if len(calls) != 1:
        raise ValueError("SEMANTIC_UPDATE_CALL_AMBIGUOUS:" + identity)
    call = calls[0]
    graph = (graphs or {}).get(identity + "|" + str(call.get("selected_script_version")))
    if not graph or graph.get("source_sha256") != expected_hash:
        raise ValueError("SEMANTIC_UPDATE_SOURCE_UNAVAILABLE:" + identity)
    parameters = bind_callsite_parameters(update, call, defer_unresolved=True,
                                         assignment_graphs=graphs)
    return call, graph, parameters


def _dynamic_write_enabled(update, target, graphs):
    """Exact UE5.1 module write policy; serialized inactive curves are not work."""
    from .module_eval import module_constant_input, resolve_callsite_static_switches
    identity = "/Niagara/Modules/Update/Material/DynamicMaterialParameters.DynamicMaterialParameters"
    call, graph, parameters = _source_update_call(update, graphs, identity,
        "12abe7252c86dde9bee532eb50a338156886d8db3003f08f33230de1c466779d")
    if call is None:
        # Old diagnostic fixtures/plans do not contain source module calls.
        # They remain explicitly bounded, not promoted to source certification.
        return True, None
    switches = resolve_callsite_static_switches(graph, call, graph.get("source_enum_root"))
    if switches.get("Write Parameter Index 0") is not True:
        if switches.get("Write Parameter Index 0") is False:
            return False, graph["source_sha256"]
        raise ValueError("SEMANTIC_DYNAMIC_INDEX_WRITE_UNRESOLVED")
    channel = int(target.rsplit(" ", 1)[-1]) - 1
    enabled = module_constant_input(graph, parameters, "Module.Param%dWriteEnabled" % channel)
    if type(enabled) is not bool:
        raise ValueError("SEMANTIC_DYNAMIC_CHANNEL_WRITE_UNRESOLVED:" + target)
    return enabled, graph["source_sha256"]


def _curve_operation(update, target, operation, count, source_engine, source_graphs=None):
    """Single owner for execution lowering AND independent diagnostic checks."""
    row = _assignment(update, target)
    if row is None:
        return None, None
    policy_sha = None
    if operation.startswith("DYNAMIC_MATERIAL_0_"):
        enabled, policy_sha = _dynamic_write_enabled(update, target, source_graphs)
        if not enabled:
            return {"operation": "DYNAMIC_MATERIAL_0_PRESERVE",
                    "status": "BOUNDED_ADAPTATION", "source_target": target,
                    "channel": int(target.rsplit(" ", 1)[-1]) - 1,
                    "write_enabled": False, "source_policy_sha256": policy_sha,
                    "execution_scope": "PRESERVE_DIAGNOSTIC_PRIOR_VALUE_NOT_BIRTH_CERTIFICATION"}, None
    if target == _MESH_SCALE:
        row = _mesh_scalar_curve_chain(update, row, source_engine)
    if row.get("source_kind") != "LINKED_CURVE_FUNCTION" or not row.get("curve_object"):
        raise ValueError("SEMANTIC_TARGET_NOT_CURVE:" + target)
    channels, scales = row.get("curve_channels"), row.get("curve_scale")
    if not isinstance(channels, list) or len(channels) != count:
        raise ValueError("SEMANTIC_CURVE_CHANNELS_INVALID:" + target)
    if count == 1:
        scales = [scales]
    if not isinstance(scales, list) or len(scales) != count:
        raise ValueError("SEMANTIC_CURVE_SCALES_INVALID:" + target)
    curves = [_curve(channel, scales[index], row["curve_object"])
              for index, channel in enumerate(channels)]
    return {"operation": operation, "status": "BOUNDED_ADAPTATION",
            "source_target": target, "source_function": row.get("source_function"),
            "source_function_version": row.get("source_function_version"),
            "time_input": "PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE_FUNCTION_BODY",
            "curves": curves,
            **({"source_policy_sha256": policy_sha, "write_enabled": True} if policy_sha else {}),
            **({"source_chain": row["source_chain"], "curve_scale": scales[0]}
               if row.get("source_chain") else {})}, row.get("source_chain_binding_target")


def _color_operation(update, source_graphs):
    """UE Color writes RGBA, independent of birth color and material emissive.

    Source-selected constant scale inputs are applied to the source curve; a
    linked Scale Alpha remains owned by the existing alpha-curve executor.
    Unknown scale or clock semantics remain a reject, never an artistic value.
    """
    from .module_eval import module_constant_input, UnresolvedCallInput
    if source_graphs is None:
        # Legacy diagnostic plans do not carry source graphs. Leave their
        # Color targets unhandled rather than changing an old partial plan's
        # behavior or pretending that the new executor was source verified.
        return None
    identity = "/Niagara/Modules/Update/Color/Color.Color"
    call, graph, parameters = _source_update_call(update, source_graphs, identity,
        "00b3524e6197251e4f3a748b1acff3fc9b345c0212a3ab1203865345d11361a7")
    if call is None:
        return None
    rgb = module_constant_input(graph, parameters, "Module.Scale Color")
    if not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
        raise ValueError("SEMANTIC_COLOR_SCALE_ARITY_INVALID")
    alpha = parameters.get("Module.Scale Alpha")
    if isinstance(alpha, UnresolvedCallInput):
        alpha_row = _assignment(update, _PARTICLE_ALPHA)
        if not alpha_row or alpha_row.get("source_kind") != "LINKED_CURVE_FUNCTION":
            raise ValueError("SEMANTIC_COLOR_ALPHA_INPUT_UNLOWERED")
        # This multiplier is executed separately, after the RGBA write.
        alpha = 1.0
    else:
        alpha = module_constant_input(graph, parameters, "Module.Scale Alpha")
    emitter_alpha = module_constant_input(graph, parameters, "Emitter.AlphaScale")
    scales = [_finite(value, "SEMANTIC_COLOR_SCALE_NONFINITE") for value in rgb] + [
        _finite(alpha, "SEMANTIC_COLOR_ALPHA_NONFINITE") *
        _finite(emitter_alpha, "SEMANTIC_COLOR_EMITTER_ALPHA_NONFINITE")]
    row = _assignment(update, "Color.Color")
    if row and row.get("source_kind") == "LINKED_CURVE_FUNCTION":
        curve_identity = "/Niagara/DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve"
        curve_graph = (source_graphs or {}).get(curve_identity + "|None")
        if row.get("source_function") != curve_identity or not curve_graph or \
                curve_graph.get("source_sha256") != (
                    "ba94958f6dc88f2f8a3a2f163693e79bb4767acb6cac7640c9a83b3ec420d878"):
            raise ValueError("SEMANTIC_COLOR_CURVE_SOURCE_UNAVAILABLE")
        channels = row.get("curve_channels")
        if not isinstance(channels, list) or len(channels) != 4:
            raise ValueError("SEMANTIC_COLOR_CURVE_ARITY_INVALID")
        sources = [{"kind": "CURVE", "curve": _curve(channel, scales[i], row["curve_object"])}
                   for i, channel in enumerate(channels)]
    else:
        rgba = module_constant_input(graph, parameters, "Module.Color")
        if not isinstance(rgba, (list, tuple)) or len(rgba) != 4:
            raise ValueError("SEMANTIC_COLOR_VALUE_ARITY_INVALID")
        sources = [{"kind": "CONSTANT", "value": _finite(value, "SEMANTIC_COLOR_NONFINITE") * scales[i]}
                   for i, value in enumerate(rgba)]
    return {"operation": "PARTICLE_COLOR_SOURCE", "status": "BOUNDED_ADAPTATION",
            "source_target": "Color.Color", "source_policy_sha256": graph["source_sha256"],
            "sources": sources, "time_input": "PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE_FUNCTION_BODY",
            "scope": "RGBA_UPDATE_ONLY_NOT_COMPLETE_EMITTER"}


def _sprite_scale_operation(update, consumer):
    row = _assignment(update, _SPRITE_SCALE)
    if row is None:
        return None
    if consumer != "SPRITE" or row.get("source_kind") != "CURVE_DATA_INTERFACE" \
            or not row.get("curve_object") or not isinstance(row.get("curve_channels"), list) \
            or len(row["curve_channels"]) != 1:
        raise ValueError("SEMANTIC_SPRITE_SCALE_CURVE_UNSUPPORTED")
    return {"operation": "PARTICLE_UNIFORM_SPRITE_SCALE_CURVE",
            "status": "BOUNDED_ADAPTATION", "source_target": _SPRITE_SCALE,
            "source_stage": update["script"],
            "time_input": "PARTICLE_NORMALIZED_AGE_UNVERIFIED_UE_MODULE_BODY",
            "curves": [_curve(row["curve_channels"][0], 1.0, row["curve_object"])]}


def diagnose_layer_capabilities(motion, emitter, consumer):
    """Collect independent gaps without publishing or altering an executable plan.

    Uses the SAME lowering functions, never deletes failing nodes to manufacture
    success. A bounded adapter is not certified module execution. Invalid active
    stage identity prevents only checks dependent on that stage.
    """
    checks = []
    stages = motion.get("stages", [])
    pointers = motion.get("emitter_stage_scripts", {}).get(emitter, {})

    def check(scope, function, source_stage=None, target=None):
        receipt = {"owner": "ueassettool.semantic_adapter", "capability": scope,
                   "source_emitter": emitter, "source_stage": source_stage,
                   "source_target": target, "action_taken": "DIAGNOSE_ONLY_NO_PUBLICATION"}
        try:
            value = function()
            if value is None or value.get("status") == "NOT_PRESENT":
                receipt.update(status="NOT_PRESENT", reason_code="NO_ACTIVE_BINDING")
            elif value.get("status") == "BOUNDED_ADAPTATION" and value.get("runtime_blocker"):
                receipt.update(status="BLOCKED", reason_code=value["runtime_blocker"])
            elif value.get("status") == "BOUNDED_ADAPTATION":
                receipt.update(status="BOUNDED_ADAPTER_NOT_PARITY",
                               reason_code="NATIVE_TEMPORAL_PARITY_NOT_PROVEN")
            else:
                receipt.update(status="BLOCKED", reason_code=value.get("reason") or
                               value.get("execution_status") or value.get("status") or
                               "CAPABILITY_EXECUTION_NOT_CERTIFIED")
            # Preserve compact source mode/reason, not entire curves/graphs.
            if value is not None:
                receipt["actual"] = {key: value[key] for key in (
                    "status", "reason", "execution_status", "update_execution_status",
                    "lifetime_mode_literal", "sprite_size_mode_literal", "mesh_scale_mode_literal",
                    "selected_script_version", "kill_when_lifetime_elapsed") if key in value}
                if value.get("status") in ("SOURCE_SELECTED_BINDINGS_ONLY", "BINDING_BLOCKED"):
                    receipt["binding_analysis"] = value["bindings"]
                    receipt["binding_barriers"] = value.get("barriers", [])
        except (KeyError, TypeError, ValueError) as exc:
            value = None
            receipt.update(status="BLOCKED", reason_code=str(exc), actual=type(exc).__name__)
        receipt["expected"] = "source-verified capability through existing runtime"
        checks.append(receipt)
        return value

    check("PARTICLE_SETUP", lambda: diagnose_particle_setup(motion, emitter, consumer))
    check("INITIALIZE_SELECTED_BINDINGS", lambda: _initialize_binding_contract(motion, emitter))
    check("INITIAL_VELOCITY", lambda: _initial_velocity(stages, emitter, pointers))
    try:
        script = _active_stage_path(emitter, pointers, "update")
        update = _one_stage(stages, script, "SEMANTIC_UPDATE_STAGE_AMBIGUOUS")
        if update is None:
            raise ValueError("SEMANTIC_UPDATE_STAGE_UNVERIFIED")
    except (KeyError, TypeError, ValueError) as exc:
        checks.append({"owner": "ueassettool.semantic_adapter", "capability": "UPDATE_STAGE",
                       "status": "BLOCKED", "reason_code": str(exc),
                       "expected": "one verified serialized active update stage",
                       "actual": "UNRESOLVED", "source_emitter": emitter,
                       "action_taken": "UPDATE_DEPENDENT_CHECKS_NOT_ASSESSED"})
        return checks
    check("PARTICLE_LIFECYCLE", lambda: _particle_state_contract(
        update, motion.get("source_module_graphs")), script)
    check("GRAVITY", lambda: _constant_acceleration(update), script)
    for target, operation, count in _CURVE_OPERATIONS:
        check(operation, lambda t=target, o=operation, n=count:
              _curve_operation(update, t, o, n, motion.get("source_engine"),
                               motion.get("source_module_graphs"))[0], script, target)
    check("PARTICLE_COLOR_SOURCE", lambda: _color_operation(update,
          motion.get("source_module_graphs")), script, "Color.Color")
    check("SPRITE_SCALE", lambda: _sprite_scale_operation(update, consumer), script, _SPRITE_SCALE)
    if consumer == "SPRITE":
        # Composite equality is still checked by lower_layer, never certified
        # by this independent source UpdateScript-only check.
        check("SUBUV", lambda: _sprite_subuv(update, None), script)
    return checks


def lower_layer(motion, renderer_owner, consumer="MESH"):
    """Lower only certified serialized bindings; expose every remaining gap.

    UpdateScript supplies typed source bindings. GPUComputeScript is relevant
    only for a verified GPU emitter; a CPU emitter must not be blocked by an
    inactive GPU composite. Never execute both simulation targets.
    """
    if motion.get("schema") != "solum.niagara-motion-bindings/v2":
        raise ValueError("SEMANTIC_MOTION_SCHEMA_UNSUPPORTED")
    if not isinstance(renderer_owner, str) or "." not in renderer_owner:
        raise ValueError("SEMANTIC_RENDERER_OWNER_INVALID")
    if consumer not in ("MESH", "SPRITE", "RIBBON"):
        raise ValueError("SEMANTIC_RENDERER_CONSUMER_UNSUPPORTED")
    emitter = renderer_owner.rsplit(".", 1)[0]
    stage_scripts = motion.get("emitter_stage_scripts", {}).get(emitter, {})
    if not isinstance(stage_scripts, dict):
        raise ValueError("SEMANTIC_EMITTER_SCRIPT_POINTERS_INVALID")
    update_script = _active_stage_path(emitter, stage_scripts, "update")
    emitter_local_space = motion.get("emitter_local_spaces", {}).get(emitter)
    if emitter_local_space is not None and not isinstance(emitter_local_space, bool):
        raise ValueError("SEMANTIC_EMITTER_SPACE_INVALID")
    sim_target = motion.get("emitter_sim_targets", {}).get(emitter)
    if sim_target is not None and sim_target not in (
            "ENiagaraSimTarget::CPUSim", "ENiagaraSimTarget::GPUComputeSim"):
        raise ValueError("SEMANTIC_EMITTER_SIM_TARGET_INVALID")
    stages = motion.get("stages", [])
    updates = [stage for stage in stages if stage.get("script") == update_script]
    if len(updates) != 1 or updates[0].get("blockers"):
        raise ValueError("SEMANTIC_UPDATE_STAGE_UNVERIFIED")
    update = updates[0]
    gpu = [stage for stage in stages if stage.get("script") == emitter + ".GPUComputeScript"]
    if len(gpu) > 1:
        raise ValueError("SEMANTIC_GPU_STAGE_AMBIGUOUS")
    if sim_target == "ENiagaraSimTarget::CPUSim":
        gpu = []
    # A composite GPU stage with an unverified graph cannot certify equality
    # (or inequality) with the independently verified particle Update stage.
    # Keep it visible as an obligation; never substitute its serialized defaults.
    gpu_composite_status = "INACTIVE_CPU_SIM_TARGET" if sim_target == "ENiagaraSimTarget::CPUSim" else "NOT_PRESENT" if not gpu else (
        "UNVERIFIED_GRAPH" if gpu[0].get("blockers") else "BINDINGS_COMPARED")
    if gpu and not gpu[0].get("blockers"):
        for target in tuple(row[0] for row in _CURVE_OPERATIONS) + (_SPRITE_SCALE,):
            update_row = _assignment(update, target)
            gpu_row = _assignment(gpu[0], target)
            if target == _MESH_SCALE:
                update_row = _mesh_scalar_curve_chain(update, update_row,
                                                     motion.get("source_engine"))
                gpu_row = _mesh_scalar_curve_chain(gpu[0], gpu_row,
                                                  motion.get("source_engine"))
            if _source_signature(update_row) != _source_signature(gpu_row):
                raise ValueError("SEMANTIC_GPU_COMPOSITE_BINDING_MISMATCH:" + target)
    sub_uv_animation = _sprite_subuv(update, gpu[0] if gpu else None) \
        if consumer == "SPRITE" else None
    operations = []
    particle_state = _particle_state_contract(update, motion.get("source_module_graphs"))
    velocity = _initial_velocity(stages, emitter, stage_scripts)
    if velocity is not None:
        operations.append(velocity)
    if particle_state.get("execution_status") == "SOURCE_DERIVED_CLOCK_SUBSET":
        operations.append({"operation": "PARTICLE_STATE_CLOCK", "status": "BOUNDED_ADAPTATION",
                           "source_stage": update["script"], **particle_state})
    gravity = _constant_acceleration(update)
    if gravity is not None:
        operations.append(gravity)
    resolved_chain_targets = set()
    for target, operation, count in _CURVE_OPERATIONS:
        value, chain_target = _curve_operation(update, target, operation, count,
                                               motion.get("source_engine"), motion.get("source_module_graphs"))
        if value is not None:
            operations.append(value)
        if chain_target:
            resolved_chain_targets.add(chain_target)
    color = _color_operation(update, motion.get("source_module_graphs"))
    if color is not None:
        operations.append(color)
        resolved_chain_targets.update(("Color.Color", "Color.Scale Color"))
    sprite_scale = _sprite_scale_operation(update, consumer)
    if sprite_scale is not None:
        operations.append(sprite_scale)
    handled = {row[0] for row in _CURVE_OPERATIONS} | {_SPRITE_SCALE} \
              | resolved_chain_targets
    consumed_curves = {curve["source_object"] for operation in operations
                       for curve in operation.get("curves", [])}
    remaining = [row.get("target_name") for row in update.get("typed_assignments", [])
                 if row.get("target_name") not in handled and not (
                     row.get("source_kind") == "CURVE_DATA_INTERFACE"
                     and row.get("curve_object") in consumed_curves
                     and str(row.get("target_name", "")).endswith((
                         ".FloatCurve", ".VectorCurve", ".ColorCurve")))]
    return {"schema": "solum.vfx-semantic-adapters/v1", "source_emitter": emitter,
            "source_emitter_local_space": emitter_local_space,
            "source_emitter_sim_target": sim_target,
            "source_stage": update.get("script"), "dispatch_policy": "UPDATE_ONLY_NO_GPU_DOUBLE_EXECUTION",
            "particle_state": particle_state,
            "gpu_composite_status": gpu_composite_status,
            "status": "BOUNDED_ADAPTATION" if operations or (sub_uv_animation is not None
                and sub_uv_animation["status"] == "BOUNDED_ADAPTATION") else "UNSUPPORTED",
            "ready_for_full_effect": False, "operations": operations,
            "sub_uv_animation": sub_uv_animation,
            "particle_setup": diagnose_particle_setup(motion, emitter, consumer),
            "unhandled_target_count": len(remaining), "unhandled_targets": remaining,
            "reference_role": "EFFEKSEER_PARTICLE_TIME_FCURVE_CUSTOM_DATA_PATTERN_NOT_NIAGARA_PARITY"}
