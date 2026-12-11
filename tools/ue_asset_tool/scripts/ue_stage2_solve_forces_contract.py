#!/usr/bin/env python3
"""Pinned SolveForcesAndVelocity source composition, not SOLUM execution parity."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
KEY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Solvers/SolveForcesAndVelocity.SolveForcesAndVelocity@8EF4C26B47CEBD77E13A6C922A3D9E13"
SPECS = {KEY: ("4bf6d9b9ac1f76197ed9d74294d61e233f6cae2404a6a18ae4e6523b795ddc03", 188, 6, False)}
PROJECTION_SHA = "5b58b525a1fbe60f94ef3fac2b4371711818e996875c0d6a25da135d8594f18e"
MAP_SHA = "b6b195ecb8691ebdf1286bec922004686e20d57181cf73f5661e6904eb0ed05e"
CM = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Math/CentimeterMeterConversion.CentimeterMeterConversion@00000000000000000000000000000000"
CHILDREN = (shared.DIRECTION_14, shared.DRAG_VELOCITY, CM, shared.QUAT_VECTOR, shared.APPLY_ROTATION)
DEFAULT_SOURCE = {
    "Engine/Source/Runtime/Core/Public/Math/Vector.h": "eb53f849263ddaa121ed3f318b622c837bdaa0847ea3163e8eea8e260aa03a8a",
    "Engine/Source/Runtime/CoreUObject/Private/UObject/Class.cpp": "f4bccb18a55df803f7119382b64d03e7a45a178f4bcd03a22f5e422c9f8f8280",
    "Engine/Plugins/FX/Niagara/Source/NiagaraEditor/Private/TypeEditorUtilities/NiagaraVectorTypeEditorUtilities.h": "54cf4a63d6d975a88a1b22613bd190065b07687964e2480f4e911e1ca03580a8",
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def verify_graph(graph):
    if digest(wrapper.projection(graph)) != PROJECTION_SHA:
        raise ValueError("SOLVER_ACTIVE_TOPOLOGY_CHANGED")
    # Two surprising source edges are intentional: acceleration is a delta-V
    # clamp, while orientation consumes Module velocity, not solved output.
    for key, links in (("19:2", ["15:4"]), ("111:0", ["117:1"]),
                       ("117:1", ["111:0"]), ("140:0", ["133:1"]),
                       ("140:1", ["133:1"]), ("0:0", ["89:3"])):
        n, p = map(int, key.split(":"))
        if graph["nodes"][n]["pins"][p]["linked_pin_keys"] != links:
            raise ValueError("SOLVER_SOURCE_EDGE_CHANGED:" + key)


def verify_source(source_dir):
    shared.verify_source(source_dir)
    shared.verify_arithmetic_source(source_dir)
    for path, expected in DEFAULT_SOURCE.items():
        if shared.sha_file(source_dir.parents[3] / path) != expected:
            raise ValueError("SOLVER_DEFAULT_SOURCE_CHANGED:" + path)
    vector = (source_dir.parents[3] / "Engine/Source/Runtime/Core/Public/Math/Vector.h").read_text()
    if "FORCEINLINE TVector<T>::TVector()\n{}" not in vector:
        raise ValueError("SOLVER_VECTOR_DEFAULT_CONSTRUCTOR_CHANGED")
    ops = (source_dir / shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    if any(text not in ops for text in ('TEXT("{0} * {1} + {2}")',
                                        'TEXT("Modulo({0}, {1})")',
                                        'Op->BuildName(TEXT("FModFast"), CategoryName);')):
        raise ValueError("SOLVER_OPERATOR_AUTHORITY_CHANGED")


def clamp_vector_reference(vector, maximum):
    """Finite nondegenerate fixture; exact child defines near-zero fallback."""
    length = math.sqrt(sum(x*x for x in vector))
    if length < .000010:
        return (0., 0., 0.)
    magnitude = min(max(length, 0.), maximum)
    return tuple(x / length * magnitude for x in vector)


def linear_reference(position, velocity, force, mass, dt, previous_velocity,
                     speed_limit=None, acceleration_limit=None):
    """No drag fixture. Limits preserve source order and are not multiplied by dt."""
    inverse_mass = 1. / max(mass, .000001)
    result = tuple(v + f*inverse_mass*dt for v, f in zip(velocity, force))
    if speed_limit is not None:
        result = clamp_vector_reference(result, speed_limit)
    if acceleration_limit is not None:
        difference = tuple(v-p for v, p in zip(result, previous_velocity))
        limited = clamp_vector_reference(difference, acceleration_limit)
        result = tuple(p+d for p, d in zip(previous_velocity, limited))
    return tuple(p+v*dt for p, v in zip(position, result)), result


def rotational_velocity_reference(velocity, force, inertia, drag, dt):
    divisor = 1. + max(drag, 0.)*dt
    return tuple((v+f/max(inertia, .000010)*dt)/divisor for v, f in zip(velocity, force))


def contract(data, graph):
    defaults = {}
    pin_map_hashes = set()
    for node in graph["nodes"]:
        if node["class"] == "NiagaraNodeParameterMapGet":
            values, pin_hash = shared.parameter_map_defaults(data, graph, (node["index"],))
            defaults[str(node["index"])] = values
            pin_map_hashes.add(pin_hash)
    if digest(defaults) != MAP_SHA or len(pin_map_hashes) != 1:
        raise ValueError("SOLVER_TYPED_MAP_DEFAULTS_CHANGED")
    rule = shared.pure_contract(
        "Typed input map and caller-bound Module position/velocity/force/mass/dt/previousVelocity; speed and acceleration limits; intrinsic write bool; rotational force/inertia/velocity/orientation. Static ClampVelocity,LimitAcceleration,WriteToPresolveProperties,RotationalSolverIsEnabled; linked runtime rotational enable and drag-offset bools",
        "34 PersistentGuid-joined MapGet records checked independently, including duplicate names with distinct defaults. Module.dt -> Transient.PhysicsDeltaTime -> Engine.DeltaTime -> float0; missing mass -> Particles.Mass ->1. Module.force -> Transient.PhysicsForce ->vector0, velocity ->Particles.Velocity ->0, position ->Particles.Position ->0; previousVelocity ->Particles.Previous.Velocity ->0. SpeedLimit1000,AccelerationLimit9999, intrinsicWrite true, advection0,drag0,IgnoreMass true. Rotation force Module fallback0 (NOT automatically Transient.PhysicsRotationalForce), inertia ->Particles.RotationalInertia ->0; orientation identity, angularVelocity0. Present caller inputs override defaults, never replaced based on value equality",
        "Static presolve capture precedes integration. Static velocity clamp precedes static acceleration clamp. Intrinsic bool writes solved particles or preserves existing particles and controls accumulator clearing. Rotational branch89 is runtime OR(Particles.RotationalVelocityEnabled,Module.ManuallyEnableRotationalSolver). Static140 has identical true/false maps, thus cannot disable body. Runtime DragLocalOffsetEnabled selects torque branch178; no guessed compiler selections",
        "39 resolves dt;162 inverseDt=1/max(dt,.000010);32 saves incoming force/velocity/mass/position;82 optional presolve writes these UNSOLVED values.6 invMass=1/max(mass,.000001),force*=invMass;150 V=force*dt+V.186 copies advection/drag/ignoreMass.187 exact DragVelocity(V,advection,invMass,drag,dt,ignoreMass);8 saves dragDelta=VafterDrag-VbeforeDrag and raw IncomingPhysicsDrag.59 optionally DirectionAndLengthSafe then clamp length[typed0,SpeedLimit];49 optionally delta=V-PreviousVelocity, DirectionAndLengthSafe(delta),clamp length[typed0,AccelerationLimit],V=PreviousVelocity+deltaLimited (NO dt scaling).25 position +=V*dt.47 intrinsic bool chooses solved vs existing particles.67 clears force/drag to typedzero ONLY intrinsicWrite; otherwise preserves.86 DistanceTraveled=length(currentParticlesPosition-PreviousPosition)*.333300 + Modulo(oldDistance,100000000); this is not CM conversion and not outputPosition when intrinsicWritefalse. Rotation true:157 resolves Module force/inertia.178 optional torque+=cross(MultiplyVectorWithQuaternion(DragLocalOffset,Module.MeshOrientation),CentimeterMeterConversion(dragDelta).CentimetersToMeters*inverseDt).101 deltaOmega=force/max(inertia,.000010)*dt;115 omega=Module.RotationalVelocity+deltaOmega;116 omega/=1+max(Transient.PhysicsRotationalDrag,typed0)*dt.106 ApplyRotationVector uses Module.RotationalVelocity and Module.MeshOrientation from117, NOT solved Output.Module.RotationalVelocity; NormalizeRotations literalfalse.95 intrinsicWrite selects output orientation/angularVelocity or originalModule values and writes HasAppliedRotationalSolver=intrinsicWrite.126 clears rotational force/drag iff intrinsicWrite; rotation-disabled branch preserves all rotational maps",
        "Caller distance/time/mass units; mass floor .000001, inertia/inverseDt floor .000010. AccelerationLimit is source delta-speed bound per invocation, not acceleration*dt. No extra TAU conversion despite ForceRotationsInRadians name. Drag-offset child converts centimeters to meters; distance counter separately literal .3333",
        "OutputMap with Output.Module.Position/Velocity/incoming force+drag, optional unsolved Presolve fields, intrinsic particle writes, distance counter; conditional rotational outputs and transient accumulator resets")
    rule.update(time="Caller stage supplies dt and previous particle attributes. No spawn/lifetime/scheduler introduced. No repeated dt substitution for present zero inputs",
        space="Caller simulation coordinates/typed NiagaraPosition preserved. Only drag-offset torque uses supplied orientation quaternion and CM child; no invented world/local conversion",
        state="Parameter-map chain order preserved; previous values supplied by caller, not this function. Source rotation input-vs-output distinction intentional and must not be repaired during translation",
        side_effects="Exact map writes and conditional accumulator clearing; no event/render/spawn commands",
        domain_limits="Finite reference vectors are diagnostics, not binary-float parity. Negative/reversed limits unsorted, negative dt unclamped except inverseDt denominator. Near-zero uses exact DirectionAndLengthSafe child with zero fallback. Blank scalar pins typed float zero via pinned schema/reset utilities. Modulo is exact emitted UE operator/backend, no inferred full precision; GPU/CPU rounding and nonfinite behavior remain backend-specific",
        resource_binding="Six calls/five exact proven children, no DI/resource. Same-version child proofs required; no UE5.0 promotion",
        typed_external_inputs="Actual caller static switches, map bindings, frame history and stage context required; module source contract is NOT proof that external inputs/owner dispatch are bound",
        parameter_map_defaults=defaults)
    return rule, next(iter(pin_map_hashes))


def build_proof(data, graphs, source_dir):
    items = data["stage2_active_dependency_worklist"]["items"]
    if set(graphs) != {KEY} or data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("SOLVER_SOURCE_IDENTITY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"], bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("SOLVER_GRAPH_IDENTITY_CHANGED")
    for key in CHILDREN:
        proof = items[key]["control"]["version_proofs"].get(VERSION)
        if not proof or proof.get("source_version") != VERSION or not version_rule_proven(proof):
            raise ValueError("SOLVER_CHILD_NOT_PROVEN:" + key)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("SOLVER_DEPENDENCY_CHANGED")
    verify_source(source_dir)
    verify_graph(graphs[KEY])
    rule, pin_hash = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:" + SPECS[KEY][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:" + pin_hash, "MAP_DEFAULTS_SHA256:" + MAP_SHA, "UE_COMMIT:" + COMMIT]
    refs += ["CHILD_VERSION_PROOF:" + items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + entry[1] for name, entry in shared.SOURCE.items()]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + entry[1] for name, entry in shared.ARITHMETIC_SOURCE.items()]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + sha for name, sha in DEFAULT_SOURCE.items()]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_solve_forces_contract.py"], "ue_stage2_solve_forces_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    result = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, result)
    print(json.dumps({"written": args.write, "before": before,
                      "after": result["stage2_status_ready_v1"]["proven_effect_links"],
                      "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
