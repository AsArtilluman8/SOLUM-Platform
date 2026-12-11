#!/usr/bin/env python3
"""Exact UE5.1.1 InitialMeshOrientation A585 source contract; dry-only.

This certifies the saved module's source behavior, not SOLUM execution, visual
parity, backend-identical quaternion arithmetic or RNG invocation ordering.
"""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
RESOLVED = "A585C8844EB937478DF89D98709D6683"
KEY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Spawn/Orientation/V3/InitialMeshOrientation.InitialMeshOrientation@" + RESOLVED
SPECS = {KEY: ("528261d539a11fbfc14fdca0ad8f06a090ed995f473f7459c605c75d9bf75a01", 75, 11, False)}
# wrapper.projection retains complete pin/type/default/link records; the raw
# graph hash above pins provenance separately from this exact semantic shape.
PROJECTION_SHA = "7503d995f48400e5088fc4c5b101ec63bd1be6e44be38452f3a0d550b3a23727"
CHILDREN = (shared.DIRECTION_14, shared.TRANSFORM_VECTOR, shared.FIND_QUAT,
            shared.MATRIX_QUAT, shared.MUL_QUAT, wrapper.QUATERNION, shared.APPLY_ROTATION)
CALLS = (3, 7, 16, 20, 21, 22, 26, 38, 39, 51, 55)
MAP_NODES = (10, 35, 37, 50, 53, 61, 68, 72)
DEFAULTS = {
    "Module.Mesh Axis To Orient": ("1.000,0.000,0.000", []),
    "Module.Orientation Vector": ("1.000000,0.000,0.000000", []),
    "Local.Module.OrientationQuat": ("0.000,0.000,0.000,0.000", []),
    "Local.Module.RotationQuat": ("0.000,0.000,0.000,0.000", []),
    "Module.Rotation": ("0.000,0.000,0.000", []),
    "Particles.MeshOrientation": ("0.000,0.000,0.000,1.000", []),
    "Module.Orientation Matrix": ("", ["74:2"]),
    "Module.Random Seed": ("1", []),
    "Engine.Owner.Rotation": ("0.000,0.000,0.000,0.000", []),
    "Module.Orientation Quaternion": ("0.000,0.000,0.000,1.000", []),
    "Engine.Owner.SystemLocalToWorldNoScale": ("", []),
}
MODE_ENUM = "/Niagara/Enums/Transforms/ENiagara_MeshOrientationOptions.ENiagara_MeshOrientationOptions"
ROTATION_ENUM = "/Niagara/Enums/ENiagaraMeshTransforms.ENiagaraMeshTransforms"
ENUM_MAPS = {
    MODE_ENUM: {"NewEnumerator0": "Random", "NewEnumerator1": "System", "NewEnumerator2": "Orient to Vector",
                "NewEnumerator5": "Orient to Matrix", "NewEnumerator6": "Orient to Quaternion", "NewEnumerator7": "None"},
    ROTATION_ENUM: {"NewEnumerator0": "Simulation", "NewEnumerator1": "World", "NewEnumerator2": "Local", "NewEnumerator3": "Mesh"},
}
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp", "NiagaraNodeParameterMapGet.cpp",
                "NiagaraNodeStaticSwitch.cpp", "EdGraphSchema_Niagara.cpp", "NiagaraEditorUtilities.cpp",
                "INiagaraEditorTypeUtilities.h", "NiagaraEditorModule.cpp", "NiagaraTypes.h")


def verify_graph(graph):
    if graph["script_path"] + "@" + graph["requested_version"] != KEY.split("::", 1)[1]:
        raise ValueError("INITIAL_MESH_GRAPH_VERSION_CHANGED")
    if graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or graph.get("resolved_version") != RESOLVED:
        raise ValueError("INITIAL_MESH_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if len(graph["nodes"]) != 75 or digest != PROJECTION_SHA:
        raise ValueError("INITIAL_MESH_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    for name in SOURCE_NAMES:
        relative, digest = shared.SOURCE[name]
        if shared.sha_file(directory / relative) != digest:
            raise ValueError("INITIAL_MESH_SOURCE_CHANGED:" + name)
    # These ranges own the saved graph's switches/default joins/map dataflow.
    checks = {
        "NiagaraNodeParameterMapGet.cpp": ("PinOutputToPinDefaultPersistentId.Find(OutputPin->PersistentGuid)",
                                          "(*InputGuid) == InputPin->PersistentGuid"),
        "NiagaraNodeStaticSwitch.cpp": ("Translator->GetLiteralConstantVariable(Constant)", "SwitchValue = Constant.GetValue<bool>();",
                                       "VarIndexOut = Value ? 0 : InputPinCount / 2;", "VarIndexOut = Value * (InputPinCount / MaxValue);",
                                       "UEdGraphPin* InputPin = InputPins[VarIdx + i];", "int32 CompiledInput = Translator->CompilePin(InputPin);"),
        "NiagaraHlslTranslator.cpp": ("void FHlslNiagaraTranslator::ParameterMapSet(", "void FHlslNiagaraTranslator::Convert(",
                                      "ParamMapSetVariablesToChunks[ParamMapHistoryIdx][VarIdx] = Inputs[i].CompilationIndex;",
                                      "HandleParameterRead(ParamMapHistoryIdx, Var, GetNode->GetDefaultPin(OutputPins[i])"),
        "EdGraphSchema_Niagara.cpp": ("Pin->DefaultValue.IsEmpty() == false", "if (bNeedsValue && bHasValue == false)",
                                     "FNiagaraEditorUtilities::ResetVariableToDefaultValue(Var);"),
        "NiagaraEditorUtilities.cpp": ("TypeEditorUtilities->CanProvideDefaultValue()", "ScriptStruct->InitializeDefaultValue(Variable.GetData());"),
        "INiagaraEditorTypeUtilities.h": ("virtual bool CanProvideDefaultValue() const override { return false; }",),
        "NiagaraEditorModule.cpp": ("RegisterTypeUtilities(FNiagaraTypeDefinition::GetFloatDef(), MakeShareable(new FNiagaraEditorFloatTypeUtilities()));",),
        "NiagaraTypes.h": ("float Value = 0;",),
    }
    for name, needles in checks.items():
        body = (directory / shared.SOURCE[name][0]).read_text()
        if any(needle not in body for needle in needles):
            raise ValueError("INITIAL_MESH_SOURCE_RULE_CHANGED:" + name)


def vector_target_transform(space, local):
    """Source branch fixture only; mesh axis stays raw normalized in all cases."""
    if space not in ("Simulation", "World", "Local") or type(local) is not bool:
        raise ValueError("INITIAL_MESH_INVALID_SELECTOR")
    if space == "World" and local:
        return "World->Local"
    if space == "Local" and not local:
        return "Local->World"
    return "RAW"


def rotation_vector_bindings(space):
    """Literal call39/call38 bindings, not a simulation step or live transform."""
    if space not in ("Simulation", "World", "Local", "Mesh"):
        raise ValueError("INITIAL_MESH_INVALID_SELECTOR")
    return ("Simulation" if space == "Mesh" else space, "Simulation", False,
            "Particles.MeshOrientation" if space == "Mesh" else "IDENTITY", 1.0, True)


def compose_reference(rotation, orientation, mode, space):
    """Hamilton fixture from proven child; no normalize/exceptional-value repair."""
    if mode not in ENUM_MAPS[MODE_ENUM].values() or space not in ENUM_MAPS[ROTATION_ENUM].values():
        raise ValueError("INITIAL_MESH_INVALID_SELECTOR")
    if mode == "None":
        return rotation
    a, b = (orientation, rotation) if space == "Mesh" else (rotation, orientation)
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz)


def contract(data, graph):
    defaults, digest = shared.parameter_map_defaults(data, graph, MAP_NODES)
    if defaults != DEFAULTS:
        raise ValueError("INITIAL_MESH_MAP_DEFAULT_CHANGED")
    rule = shared.pure_contract(
        "InputMap; Module.Rotation float3, Particles.MeshOrientation quat, Module.Mesh Axis To Orient/Orientation Vector float3, Module.Random Seed int32, Orientation Quaternion quat, Orientation Matrix matrix; Engine.Owner.Rotation quat and SystemLocalToWorldNoScale matrix. Typed static Use Rotation Vector, Mesh Orientation Mode, Rotation Coordinate Space, Orientation Coordinate Space and compiler bool Emitter.LocalSpace",
        "PersistentGuid joined fallback values: meshAxis+X,target+X,Rotation0,existingMeshQuat identity,RandomSeed1,OrientationQuaternion identity,Local.Module.RotationQuat/OrientationQuat and Owner.Rotation ZERO quaternion (not identity). Local quats are read AFTER own writes, so zero fallbacks are not computed orientation. Matrix input fallback is LINKED node74: identity literal for local emitter, Owner.SystemLocalToWorldNoScale otherwise; owner's empty matrix pin is not authored identity. Actual map overrides/bindings take precedence",
        "UseRotationVector false R=existingParticlesMeshOrientation. True transforms Module.Rotation from RotationCoordinateSpace(Simulation/World/Local;Mesh maps Simulation) to Simulation with ApplyScale=false; call38 DeltaTime=1 and NormalizeRotations=true. Existing for call38 identity except Mesh uses current particle quat. Mode None final returns R directly; all other modes compose with O, R*O for Simulation/World/Local versus O*R for Mesh",
        "InputMap -> node48 write Local.Module.RotationQuat=R -> node49 choose O -> node34 write Local.Module.OrientationQuat=O -> node35 read both -> node9 orderedMultiply -> node71 None bypass -> node2 write SAME final quat to Particles.InitialRotation AND Particles.MeshOrientation -> empty mapSet15 -> OutputMap. O None identity;Random=RandomQuaternion(seed=Module.RandomSeed);System=(Emitter.LocalSpace?identity:Engine.Owner.Rotation);Vector=FindQuatBetween(meshAxis,target);Matrix=MatrixToQuaternion(selected OrientationMatrix);Quaternion=supplied OrientationQuaternion. Vector branch safe-normalizes BOTH raw vectors using DirectionAndLengthSafe v14 Fallback+X,Threshold0.000010,FallbackLength1. MeshAxis remains raw normalized for all spaces. Target Simulation raw;World transforms World->Local iff emitterLocal;Local transforms Local->World iff !emitterLocal; both explicit transforms ApplyScale=false. No parent-level quaternion normalize, Euler conversion or hidden transform",
        "Module.Rotation is turns, not degrees/radians/time: selected ApplyRotation child multiplies velocity*literal1 by TWO_PI, safe direction/length then AxisAngle child, delta*existing unless BelowThreshold retains existing. NormalizeRotations is angle-unit scaling, NOT normalize final quaternion. Typed vectors/matrices/quaternions retain actual spaces and selected child CPU/GPU math",
        "OutputMap containing Particles.InitialRotation=Particles.MeshOrientation=final quat and own Local.Module.RotationQuat/OrientationQuat intermediates")
    rule.update(
        time="Initial spawn module source graph at caller invocation; literal DeltaTime1, NOT Engine.DeltaTime or integration over frames; no own clocks/events/lifetime",
        space="Rotation and orientation selectors are independent. Emitter.LocalSpace is compiler boolean, never inferred from matrices or labels. System O identity in local simulation, owner quaternion in world simulation. Matrix default similarly identity local/ownerNoScale world. Mesh changes existing rotation quat and product order; mesh axis itself is NEVER transformed",
        rng="One authored RandomQuaternion call55 in Random mode, selected source child has no propagated controls here: EvaluationType NewEnumerator0,FixedRandomSeed false,OverrideSeed true,RandomnessMode NewEnumerator0; Seed linked to joined Module.RandomSeed(default1). Child exact-version proof owns seeded RNG/context/CPU-GPU behavior. No fixed draw count, invocation order or runtime pruning claimed from serialized alternatives",
        state="Map chain writes Local.Module.RotationQuat first then OrientationQuat and reads those writes; reads current Particles.MeshOrientation before overwrite. Final identical value initializes both particle attributes. No hidden cached orientation or next-frame evolution",
        side_effects="Parameter-map writes at48/34/2 and selected child RNG effects; no spawn count,event,DI or renderer command. Empty terminal MapSet preserves map. Static graph pruning and actual compiler output reachability are not claims of all authored calls executing",
        resource_binding="11 saved function-call nodes resolve7 distinct exact children at UE5.1.1. No call has PropagatedStaticSwitchParameters; connected static SourceSpace at39 still chooses transform child. Random55 literal controls are not promoted to unrecorded caller propagation",
        typed_external_inputs="Actual caller map values/static selections/compile local-space and output reachability; required owner quaternion/no-scale matrix binding in selected world branches; proven child RNG backend/context/history. Missing source or child proof rejects this proof. Blank owner matrix default is retained as source typed initialization/binding, not invented identity. Backend float32/degenerate matrix/invalid quaternion behavior remains child/backend authority, not Python parity",
        parameter_map_defaults=defaults,
        child_static_propagation={str(i): shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in CALLS})
    return rule, digest


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != {KEY}:
        raise ValueError("INITIAL_MESH_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    maps = data["stage2_selection_batch"]["enum_display_maps"]
    if any(maps.get(name) != mapping for name, mapping in ENUM_MAPS.items()):
        raise ValueError("INITIAL_MESH_ENUM_CHANGED")
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in CHILDREN:
        proof = items[key]["control"]["version_proofs"].get(VERSION)
        if proof is None or proof.get("source_version") != VERSION or not version_rule_proven(proof):
            raise ValueError("INITIAL_MESH_CHILD_NOT_PROVEN:" + key)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("INITIAL_MESH_DEPENDENCY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"], bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("INITIAL_MESH_GRAPH_IDENTITY_CHANGED")
    verify_graph(graphs[KEY])
    rule, digest = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:" + SPECS[KEY][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:" + digest]
    refs += ["SOURCE_ENUM_MAP:" + name for name in ENUM_MAPS]
    refs += ["CHILD_VERSION_PROOF:" + items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + shared.SOURCE[name][1] for name in SOURCE_NAMES]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_initial_mesh_orientation_contract.py"],
                              "ue_stage2_initial_mesh_orientation_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    after = updated["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status": "DRY_SOURCE_CONTRACT_CHECKED", "written": False,
                      "strict_before": before, "strict_after": after, "delta": after - before,
                      "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
