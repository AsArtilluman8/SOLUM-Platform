#!/usr/bin/env python3
"""UE5.1.1 position, velocity and sprite-basis source contracts; no runtime claim."""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_initial_mesh_orientation_contract as compiler
import ue_stage2_random_wrappers_contract as wrapper
import ue_stage2_solve_forces_contract as solver
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
POSITION = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/PositionToVector.PositionToVector@34529596408E3C6635D7D8A4EE4BAD2A"
VELOCITY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Spawn/Velocity/AddVelocity.AddVelocity@F7718A1C45B8DBDBAED988940D90A5D5"
ALIGN = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Orientation/AlignSpriteToMeshOrientation.AlignSpriteToMeshOrientation@7FFC84B74ADD567AE57ADA8622E3F890"
FORCES = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Solvers/ApplyInitialForces.ApplyInitialForces@9D1065BE4D51AA35DD8381876023CC14"
SPECS = {
    POSITION: ("f90b53a7e9b9e3e79caf17e687fa5c8990516d1e9b663ba50fb76ff3c0f323bb", 11, 1, False),
    VELOCITY: ("2c0519ad03f0814e85afd00f86f2ecdaad96b3a0222fd814d7785f2cf7388f5f", 7, 1, False),
    ALIGN: ("69d7ab233e5586bbcf9e56a1d6c8ff4ca687cbd67a28e70cd62076fa678043ed", 6, 2, False),
    FORCES: ("7c10659d8b4bc4b6915a553c59d62765beff482fd02efd8bbe72e4ca84a99db4", 20, 0, False),
}
PROJECTIONS = {
    POSITION: "04956c8713d4a37607739e559393090cf001b63ca18e24e3fd4519f0753fca00",
    VELOCITY: "16136b8ccf4b2e6b24eb45298c0e18fc63f53e90e1e92c9245e331a35a773bff",
    ALIGN: "a4d43af2df117f947682c1bb2ede3e7efd692deaefabd68c30d881b0ce6ebe4e",
    FORCES: "41b68a626c41e06ebd71cd5d6ff416c263bc20d546d6c55f9ce3a1628ff3f8fe",
}
CHILDREN = {POSITION: shared.SELECT_V4, VELOCITY: shared.TRANSFORM_VECTOR, ALIGN: shared.QUAT_VECTOR}
DEFAULTS = {
    VELOCITY: {"Module.Velocity": ("0.000,0.000,0.000", []),
               "Module.Coordinate Space": ("Local", []),
               "Particles.Velocity": ("0.000,0.000,0.000", []),
               "Module.Scale Added Velocity": ("1.000000,1.000000,1.000000", [])},
    ALIGN: {"Module.Mesh Orientation Relative Sprite Facing Vector": ("1.000000,0.000,0.000", []),
            "Module.Mesh Orientation Relative Sprite Alignment Vector": ("0.000,1.000000,0.000", []),
            "Module.Orientation Quaternion": ("0.000,0.000,0.000,1.000", [])},
}
DEFAULTS[FORCES] = {name: ("0.000,0.000,0.000", []) for name in
                    ("Transient.PhysicsForce", "Particles.Velocity", "Particles.RotationalVelocity",
                     "Transient.PhysicsRotationalForce", "Particles.Position")}
DEFAULTS[FORCES].update({name: ("1.000000", []) for name in
                        ("Particles.Mass", "Particles.RotationalInertia", "Module.Positional Force Warmup Time")})
DEFAULTS[FORCES].update({"Module.Apply Force to Velocity": ("true", []),
                         "Module.Apply Force to Position": ("false", []),
                         "Module.Apply Rotational Force to Rotational Velocity": ("true", [])})


def verify_graph(key, graph):
    if (graph["script_path"] + "@" + graph["requested_version"] != key.split("::", 1)[1]
            or graph.get("resolved_version") != key.rsplit("@", 1)[1]
            or graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1"):
        raise ValueError("SPACE_OUTPUT_GRAPH_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if len(graph["nodes"]) != SPECS[key][1] or digest != PROJECTIONS[key]:
        raise ValueError("SPACE_OUTPUT_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    compiler.verify_source(directory)
    shared.verify_source(directory)
    for path, digest in solver.DEFAULT_SOURCE.items():
        if shared.sha_file(directory.parents[3] / path) != digest:
            raise ValueError("SPACE_OUTPUT_STRUCT_DEFAULT_SOURCE_CHANGED")
    vector = (directory.parents[3] / "Engine/Source/Runtime/Core/Public/Math/Vector.h").read_text()
    structure = (directory.parents[3] / "Engine/Source/Runtime/CoreUObject/Private/UObject/Class.cpp").read_text()
    if ("FORCEINLINE TVector<T>::TVector()\n{}" not in vector or
            "FMemory::Memzero(Dest, ArrayDim * Stride);" not in structure or
            "InitializeStruct(InStructData);" not in structure):
        raise ValueError("SPACE_OUTPUT_STRUCT_DEFAULT_RULE_CHANGED")
    ops = (directory / shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    for text in ('TEXT("mul(float4({1},1.0),{0}).xyz")', 'TEXT("{0} * {1}")', 'TEXT("{0} + {1}")'):
        if text not in ops:
            raise ValueError("SPACE_OUTPUT_OPERATOR_CHANGED")


def position_reference(position, local_space, local_to_world, tile):
    """Saved graph formula fixture, not a host world-transform or float32 emulator."""
    if type(local_space) is not bool:
        raise ValueError("SPACE_OUTPUT_LOCAL_SELECTOR_INVALID")
    p = tuple(sum((*position, 1)[j] * local_to_world[j][i] for j in range(4))
              for i in range(3)) if local_space else position
    return tuple(p[i] + tile[i] * tile[3] for i in range(3))


def initial_force_reference(force, rotational_force, velocity, angular_velocity,
                            position, mass, inertia, warmup, apply_velocity, apply_position, apply_rotation):
    """Finite source-formula fixture, not a solver timestep or backend emulator."""
    if any(type(v) is not bool for v in (apply_velocity, apply_position, apply_rotation)):
        raise ValueError("SPACE_OUTPUT_FORCE_SELECTOR_INVALID")
    return dict(velocity=tuple(v + f / max(mass, .000001) for v, f in zip(velocity, force)) if apply_velocity else velocity,
                angular_velocity=tuple(v + f / max(inertia, .000001) for v, f in zip(angular_velocity, rotational_force)) if apply_rotation else angular_velocity,
                position=tuple(p + f * warmup for p, f in zip(position, force)) if apply_position else position,
                force=(0., 0., 0.) if apply_velocity or apply_position else force,
                rotational_force=(0., 0., 0.) if apply_rotation else rotational_force,
                incoming_force=force, incoming_rotational_force=rotational_force)


def contract(data, key, graph):
    digest = None
    if key == POSITION:
        rule = shared.pure_contract(
            "Position NiagaraPosition float3; Engine.Owner.SystemLocalToWorld float4x4; Engine.Owner.LWCTile float4; compiler Emitter.LocalSpace bool",
            "Saved parameter Input VarData: position zero, owner matrix identity, LWCTile zero float4. Actual current owner bindings override defaults; not evidence that a live owner is at origin",
            "Compile-time Emitter.LocalSpace selects transformed position iff true, otherwise raw position. SelectV4Channel Target Channel NewEnumerator3 selects tile.w",
            "P=Emitter.LocalSpace?mul(float4(Position,1),SystemLocalToWorld).xyz:Position; OutVector=P+LWCTile.xyz*LWCTile.w. Conversion nodes preserve XYZ; tile offset is added exactly once AFTER selection",
            "UE source world-coordinate units and caller LWC tile multiplier; no hardcoded tile size, meters conversion, direction w=0, division or normalization",
            "Vector float3 in absolute world coordinates represented by source expression")
        rule.update(space="Local input transformed with translation w=1, world-simulation input bypasses matrix; both add owner LWC tile origin. This is not TransformVector direction math",
                    resource_binding="Exact SelectV4Channel child version and compiler/operator source; no DI or texture",
                    typed_external_inputs="Current owner SystemLocalToWorld and full LWCTile float4, typed Position and compiler local-space remain required; no reconstruction of host LWC binding from guessed world positions")
    else:
        defaults, digest = shared.parameter_map_defaults(data, graph, (2, 10) if key == FORCES else (2,))
        if defaults != DEFAULTS[key]:
            raise ValueError("SPACE_OUTPUT_DEFAULT_CHANGED")
        if key == FORCES:
            rule = shared.pure_contract(
                "Current InputMap original force F/rotational force R, velocity V/angular velocity A, mass m/inertia I, position P, warmup W; runtime ApplyForceToVelocity/Position/Rotation bools",
                "PersistentGuid joined vectors/position0,mass/inertia/warmup1,velocity=true,position=false,rotation=true. Blank selected If force-reset float3 is ZERO via schema ResetVariableToDefaultValue -> UScriptStruct.InitializeStruct Memzero; TVector default constructor does not overwrite. No authored identity/up vector inferred",
                "Independent runtime velocity Vflag,position Pflag,rotation Aflag. Linear force clears if Vflag OR Pflag; rotational force clears iff Aflag",
                "All reads derive from SAME incoming map; single MapSet3 commits velocity=Vflag?V+F/max(m,.000001):V; angular=Aflag?A+R/max(I,.000001):A; position=Pflag?P+F*W:P; force=(Vflag||Pflag)?typedZero:F; rotationalForce=Aflag?typedZero:R; IncomingPhysicsForce/IncomingPhysicsRotationalForce outputs preserve original F/R",
                "No DeltaTime multiplication; positional warmup uses original RAW F*W, not mass-normalized acceleration or new velocity. Denominator max .000001, not arbitrary abs/clamp of force",
                "OutputMap with updated particle position/velocities, transient resets and both original incoming force outputs")
            rule.update(time="Initial-force invocation, not per-frame integration or timer; caller controls scheduling",
                        state="All source getters use input map, not sequential mutation of one live dictionary; output originals remain nonzero even when transients reset",
                        side_effects="One MapSet writes seven attributes; no events/RNG/spawn/mesh orientation writes",
                        space="Incoming simulation-space force/position values retained, no local/world or LWC conversion",
                        resource_binding="Exact legacy20-node graph/default/type joins and native If/default/operator source; no child function/DI",
                        typed_external_inputs="Actual caller map values and bool controls; float32/nonfinite source backend behavior is not repaired by Python fixture. Separate33-node version is not substituted for this20-node contract")
        elif key == VELOCITY:
            rule = shared.pure_contract(
                "InputMap: Module.Velocity float3, Module.Scale Added Velocity float3, Module.Coordinate Space ENiagaraCoordinateSpace, current Particles.Velocity float3; current owner matrices and Emitter.LocalSpace consumed by child",
                "PersistentGuid joined Velocity0,ScaleAddedVelocity(1,1,1),CoordinateSpace Local,Particles.Velocity0; current map/caller overrides take precedence",
                "Child TransformVector SourceSpace=Module.CoordinateSpace, DestinationSpace literal Simulation, ApplyScale literal false; no switch or integration in parent",
                "scaled=Module.Velocity*Module.ScaleAddedVelocity componentwise BEFORE child; added=TransformVector(scaled,SourceSpace,Simulation,false); map.Particles.Velocity=oldParticlesVelocity+added; output map preserves other attributes",
                "Velocity units, not displacement; no DeltaTime factor, normalize, owner translation or multiplication of existing velocity by module scale",
                "OutputMap with Particles.Velocity updated once")
            rule.update(space="Exact already proven TransformVector local/world/simulation alias and supplied no-scale matrix rules; module scale is independent componentwise pre-transform scaling",
                        state="Reads current particle velocity before one map overwrite; additive composition at caller invocation, no hidden persistent accumulator",
                        side_effects="One Particles.Velocity map write, no position/spawn/lifetime/renderer mutation",
                        resource_binding="Exact selected TransformVector E2FA child and current typed owner matrices; no resource sample")
        else:
            rule = shared.pure_contract(
                "InputMap: Module.Mesh Orientation Relative Sprite Facing Vector float3, Alignment Vector float3, Module.Orientation Quaternion quat",
                "PersistentGuid joined facing+X, alignment+Y, quat identity; current map/caller overrides take precedence",
                "This 7FFC source version has NO SetFacing/SetAlignment switches: BOTH outputs are written by the same MapSet; do not borrow optional flags from 0873 version",
                "facing=MultiplyVectorWithQuaternion(ModuleFacing,ModuleQuaternion); alignment=MultiplyVectorWithQuaternion(ModuleAlignment,ModuleQuaternion); write both Particles.SpriteFacing and Particles.SpriteAlignment then return map",
                "Vector basis in caller simulation space, quaternion XYZW; no normalization or orthogonalization at parent or implicit owner/local transform",
                "OutputMap containing both SpriteFacing and SpriteAlignment")
            rule.update(state="No history; current caller orientation each invocation; parent never reads Particles.MeshOrientation implicitly",
                        side_effects="One MapSet writes two sprite attributes; unused Add editor pins are not a third output",
                        resource_binding="Two authored calls to exact MultiplyVectorWithQuaternion child; no propagation, no new renderer alignment claim")
        rule["parameter_map_defaults"] = defaults
    return rule, digest


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != set(SPECS):
        raise ValueError("SPACE_OUTPUT_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in SPECS:
        child_key = CHILDREN.get(key)
        child = items[child_key]["control"]["version_proofs"].get(VERSION) if child_key else None
        if child_key and (child is None or child.get("source_version") != VERSION or not version_rule_proven(child)):
            raise ValueError("SPACE_OUTPUT_CHILD_NOT_PROVEN")
        if items[key]["control"]["outgoing_graph_edges"] != ([items[child_key]["control"]["id"]] if child_key else []):
            raise ValueError("SPACE_OUTPUT_DEPENDENCY_CHANGED")
        summary = items[key]["source_graph"]
        if (summary["graph_sha256"], summary["node_count"], summary["function_dependency_count"], bool(summary["custom_hlsl_nodes"])) != SPECS[key]:
            raise ValueError("SPACE_OUTPUT_GRAPH_IDENTITY_CHANGED")
        verify_graph(key, graphs[key])
        rule, digest = contract(data, key, graphs[key])
        refs = ["UE_EDITOR_GRAPH:" + SPECS[key][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTIONS[key]]
        if child:
            refs.append("CHILD_VERSION_PROOF:" + child["id"])
        refs += ["UE5.1.1:" + name + ":source_sha256=" + shared.SOURCE[name][1] for name in compiler.SOURCE_NAMES]
        if key == FORCES:
            refs += ["UE5.1.1:" + name + ":source_sha256=" + shared.SOURCE[name][1] for name in ("NiagaraNodeIf.cpp", "NiagaraIntegerTypeEditorUtilities.h")]
            refs += ["UE5.1.1:" + path + ":source_sha256=" + digest for path, digest in solver.DEFAULT_SOURCE.items()]
        if digest:
            refs.append("CURRENT_PIN_MAP_SHA256:" + digest)
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            publish_version_proof(data, key, VERSION, rule, refs,
                                  ["tools/ue_asset_tool/tests/test_ue_stage2_space_output_contract.py"],
                                  "ue_stage2_space_output_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.requirements.read_bytes()
    data = json.loads(raw)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, raw, updated)
    print(json.dumps(dict(written=args.write, before=before,
                          after=updated["stage2_status_ready_v1"]["proven_effect_links"],
                          runtime="NOT_TESTED", visual="NOT_TESTED")))


if __name__ == "__main__":
    main()
