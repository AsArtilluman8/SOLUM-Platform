#!/usr/bin/env python3
"""Pinned UE5.1.1 AddVelocity D0E source rules; dry-only, not runtime parity."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_random_wrappers_contract as wrapper
import ue_stage2_random_cone_sphere_contract as cone
import ue_stage2_random_unit_vector_contract as unit
import ue_stage2_transform_stack_rotation_contract as stack
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
RESOLVED = "D0E837B24204A3D3DB4348BB499FD849"
KEY = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Spawn/Velocity/AddVelocity.AddVelocity@" + RESOLVED
SPECS = {KEY: ("a04ae13308dc15c21b7a4045455f7b5d14767f07cb0193db2510c7f0a0a425b5", 65, 11, False)}
PROJECTION_SHA = "e9d6d1763356f981b38ed67e8ab2b51e288b9257d1ba1cb90020da84e8aa945d"
CHILDREN = (stack.KEY, cone.KEY, unit.KEY, shared.DIRECTION_14, shared.SATURATE,
            shared.V2_RANDOM_FLOAT, shared.TRANSFORM_VECTOR_OLD, shared.FALLOFF_CURRENT)
MAP_NODES = (2, 5, 8, 15, 18, 31)
PROPAGATED_CALLS = (7, 14, 30, 59)
MODE_ENUM = "/Niagara/Enums/Utility/ENiagara_VelocityMode.ENiagara_VelocityMode"
MODE_MAP = {"NewEnumerator0": "Linear", "NewEnumerator1": "From Point", "NewEnumerator2": "In Cone"}
ENUM_MAPS = {MODE_ENUM: MODE_MAP, stack.MODE_ENUM: stack.MODE_MAP, shared.ANGLE_ENUM: stack.ANGLE_MAP}
ALIAS_SOURCE = ("Source/NiagaraEditor/Public/NiagaraNodeFunctionCall.h",
                "f1b17e4b00014b0e9f5baecde2c9b8aa7901e3871a6f298e8433aabd19973bbb")
ALIAS_GIT_BLOB = "d8cb752d486bd24c33ff3f58bd44d5c591be32ac"
DEFAULT_VALUES = {
    "Local.Module.TransformedVector": "0.000,0.000,0.000", "Particles.Velocity": "0.000,0.000,0.000",
    "Module.Velocity": "0.000,0.000,50.000", "Module.Velocity Speed Scale": "1.000000",
    "Module.Rotation Coordinate Space": "Local", "Module.Yaw / Pitch / Roll": "0.000,0.000,0.000",
    "Module.Rotation Axis": "1.000,0.000,0.000", "Module.Rotation Angle": "0.000000",
    "Module.Rotation Quaternion": "0.000,0.000,0.000,1.000", "Module.Invert Rotation Quaternion": "false",
    "Module.Additional Yaw / Pitch / Roll": "0.000,0.000,0.000", "Module.Rotation Matrix": "",
    "Module.Cone Angle": "45.000000", "Module.UseVelDistribution": "false", "Module.Velocity Speed": "25.000000",
    "Module.Random Seed": "0", "Module.Cone Axis": "1.000,0.000,0.000",
    "Module.Speed Falloff From Cone Axis": "0.700000", "Module.Distribution Along Cone Axis": "0.500000",
    "Module.UseConeFalloff": "false", "Module.Inner Cone Angle": "0.000000",
    "Module.Origin Offset": "0.000,0.000,0.000", "Module.Origin Offset Coordinate Space": "Local",
    "Module.Velocity Origin": "0.000,0.000,0.000", "Module.Default Position": "0.000,0.000,0.000",
    "Module.Constrain To Radius": "0.000000", "Module.Invert Velocity Falloff": "true",
    "Module.Use Falloff Distance": "false", "Module.Radius Falloff Near / Far": "X=1.000 Y=0.000",
    "Module.Radius Falloff Exponent": "1.000000",
}


def verify_graph(graph):
    if graph["script_path"] + "@" + graph["requested_version"] != KEY.split("::", 1)[1]:
        raise ValueError("ADD_VELOCITY_GRAPH_VERSION_CHANGED")
    if graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or graph.get("resolved_version") != RESOLVED or graph.get("status") != "OK":
        raise ValueError("ADD_VELOCITY_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if len(graph["nodes"]) != 65 or digest != PROJECTION_SHA:
        raise ValueError("ADD_VELOCITY_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    # Reuse exact native compiler/default/Select/conversion guards, not the
    # TransformStack graph validator or another parent module's behavior.
    stack.verify_source(directory)
    shared.verify_arithmetic_source(directory)
    if shared.sha_file(directory / ALIAS_SOURCE[0]) != ALIAS_SOURCE[1]:
        raise ValueError("ADD_VELOCITY_ALIAS_SOURCE_CHANGED")
    alias = (directory / ALIAS_SOURCE[0]).read_text()
    if any(x not in alias for x in ("FNiagaraVariable ToVariable() const", "FNiagaraVariable Copy = SwitchParameter;",
                                   "if (!PropagatedName.IsEmpty())", "Copy.SetName(FName(*PropagatedName));")):
        raise ValueError("ADD_VELOCITY_PROPAGATED_ALIAS_RULE_CHANGED")
    ops = (directory / shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    if any(x not in ops for x in ('TEXT("{0} + {1}")', 'TEXT("{0} * {1}")', 'TEXT("dot({0},{1})")',
                                 'TEXT("lerp({0},{1},{2})")', 'TEXT("pow(max(0, {0}),{1})")', 'TEXT("max({0},{1})")')):
        raise ValueError("ADD_VELOCITY_OPERATOR_SOURCE_CHANGED")


def point_speed_reference(speed, near_far, distance, exponent, within, enabled):
    """Source selected scalar formula only; child distance/direction are inputs."""
    if type(within) is not bool or type(enabled) is not bool:
        raise ValueError("ADD_VELOCITY_INVALID_SELECTOR")
    if not enabled:
        return speed
    if not within:
        return 0.0
    weight = math.pow(max(0, distance), max(exponent, .000010))
    near, far = near_far
    return speed*far*(1-weight) + speed*near*weight


def distribution_range_reference(distribution):
    """Range of child59; negative range is intentional and sample clamps later."""
    factor = min(1, max(0, distribution))
    return 1*(1-factor) + (-.5)*factor, 1


def cone_angle_reference(angle, enabled, child_sample):
    if type(enabled) is not bool:
        raise ValueError("ADD_VELOCITY_INVALID_SELECTOR")
    return angle*min(1, max(0, child_sample)) if enabled else angle


def cone_falloff_reference(vector, dot_value, strength, enabled):
    """Finite formula fixture; exact Saturate child's backend primitive governs."""
    if type(enabled) is not bool:
        raise ValueError("ADD_VELOCITY_INVALID_SELECTOR")
    if not enabled:
        return vector
    f = min(1, max(0, strength)); d = min(1, max(0, dot_value))
    factor = (1-f) + f*math.pow(max(0, d), 10*f)
    return tuple(x*factor for x in vector)


def contract(data, graph):
    expected = {name: (value, []) for name, value in DEFAULT_VALUES.items()}
    # Separate joins avoid collapsing repeated variable names before verifying
    # each node's actual PersistentGuid association and fallback value.
    defaults = {}; digest = None
    for index in MAP_NODES:
        mapped, current = shared.parameter_map_defaults(data, graph, (index,))
        if any(name not in expected or value != expected[name] for name, value in mapped.items()):
            raise ValueError("ADD_VELOCITY_MAP_DEFAULT_CHANGED:" + str(index))
        defaults.update(mapped)
        if digest is not None and current != digest:
            raise ValueError("ADD_VELOCITY_PIN_MAP_CHANGED_DURING_JOIN")
        digest = current
    if defaults != expected:
        raise ValueError("ADD_VELOCITY_MAP_DEFAULT_CHANGED")
    rule = shared.pure_contract(
        "InputMap; Velocityfloat3/SpeedScalefloat, VelocitySpeedfloat, ConeAngle/InnerAnglefloat, ConeAxisfloat3, RandomSeedint32, distribution/fallofffloat+bools; OriginOffsetfloat3 with coordinateenum, VelocityOrigin/DefaultPosition typedNiagaraPosition, ConstrainToRadiusFLOAT; NearFarfloat2/RadiusExponentfloat. RotationStack quaternion/matrix/YPR/axis/angle/coordinate controls; static VelocityMode, RotationMode/AngleType/AdditionalQuaternionRotation, ConeAngleMode and typed RNG switches",
        "Each MapGet PersistentGuid joined independently, including repeated localvector/speed/seed. LinearVelocity(0,0,50),SpeedScale1; Speed25,Seed0, ConeAngle45,Axis+X,Inner0,Distribution.5,AxisFalloff.7,UseVelDistributionfalse,UseConeFallofffalse. RadiusFLOAT0,NearFar(1,0),Exponent1,UseFalloffDistancefalse,InvertVelocityFallofftrue, positions/offset0; offset and rotation spacesLOCAL. ExistingVelocity/localvector0. Rotationquaternionidentity,YPR0,axis+X,angle0,Invertfalse,RotationMatrix blank typed source initialization, NOT authored identity. Caller map/typed defaults/bindings remain authority",
        "Static VelocityMode selects13+29: Linear Map6 then RotationStack7/Map9; InCone Map16 then SAME RotationStack7/Map9; FromPoint branch13 forwards unchanged inputMap and branch29 chooses INDEPENDENT Map19 from original inputMap, so no RotationStack. Runtime Select51/38/36/32 handle distribution/conefalloff/withinrange/usefalloff; source options compile as bool1/0, no guaranteed RNG laziness",
        "Linear: Vraw=Module.Velocity*SpeedScale. Cone: axis=DirectionAndLengthSafe(ConeAxis,+X,.000010,1). distribution59 range[min=lerp(1,-.5,saturate(Distribution)),max1],Seed literal-1; a=UseVelDistribution?ConeAngle*saturate(sample59):ConeAngle. ConeSphere14(Angle=a,Scale=Speed,ConeDistribution1,RadialAngle360,Seed=Module.RandomSeed,ConeAxis=axis,InnerAngle=Module.InnerConeAngle,EnableAxisRotationtrue,Flattenedfalse,RandomPositiontrue) yields Vcone and Normal. F=saturate(AxisFalloff),D=saturate(dot(Normal,axis)); Vraw=UseConeFalloff?Vcone*lerp(1,pow(max(0,D),10*F),F):Vcone. Linear/Cone write Local.Module.TransformedVector via6/16,13routesmap,8reads it plusrotationcontrols,7 TransformStack(InputVector=Vraw,allbound rotationinputs,normal/tangent/bitangentzero),9writes rotatedvector. FromPoint: End=VelocityOrigin+TransformVectorOLD619C(OriginOffset,OffsetSpace→Simulation,ApplyScalefalse); child63 Start=DefaultPosition,End=End,Distance=RadiusFLOAT,InvertFalloff=InvertVelocityFalloff,Scale=Speed,FallbackVector=RandomUnitVector30(Seed=Module.RandomSeed). Use child Direction from Start-End, N=NormalizedDistance, Within=PositionIsWithinRange. E=max(RadiusExponent,.000010); ranged=lerp(Speed*NearFar.y,Speed*NearFar.x,pow(max(0,N),E)); S=UseFalloffDistance?(Within?ranged:0):Speed; Map19 writes localvector=S*Direction and Output.Module.NormalizedFalloff=N. Finally selectedmap29→2reads localvector and existingVelocity→3adds→4writesParticles.Velocity→OutputMap",
        "Velocity units distance/time; no DeltaTime multiplication, force/mass or position integration. ConeAngleMode feeds child conversion (degrees/turns/radians); innerAngle is forwarded to child's distinct fixed degrees→turns path. RotationStack own typed units/modes preserved. Runtime bool switches retain types; radius is scalar length, not bool",
        "OutputMap with additive Particles.Velocity update and selected localvector scratch. Output.Module.NormalizedFalloff=N is written ONLY FromPoint; other branches preserve existing map value, not set0. N is raw normalized DISTANCE, not child's inverted/scaled Falloff")
    rule.update(
        time="Spawn module source invoked in caller stage; no own clock, dt, spawn count, lifetime or history integration",
        space="Linear/Cone use exact TransformStack source behavior with default RotationCoordinateSpaceLocal; quaternion/matrix branches do not invent space conversion. FromPoint BYPASSES rotationstack; offset only uses OLD619C no-scale vector transform. DefaultPosition/VelocityOrigin are NiagaraPosition, offsetfloat3; subtraction Start-End child gives outward vector from offsetorigin, no guessed particlePosition/systemOrigin binding or LWC conversion",
        rng="Cone14,UnitVector30 andRangeFloat59 retain three propagated RNG controls FixedRandomSeed/OverrideSeed/RandomnessMode; EvaluationType is savedNewEnumerator0 and NOT propagated.14 and30 linkModuleSeed0;59 literalSeed-1 independent of ModuleSeed. Child14 also uses ConeAngleMode alias; RandomPositiontrue but radiusdistribution1 does not prove skipped RNG. UnitVector fallback may compile/evaluate even when direction nondegenerate. No fixed draw count/order, backendidentity or laziness claim",
        state="Mode-specific scratch map writes precede corresponding reads. Add existingVelocity once, never replace with delta. FromPoint preserves untouched incoming map into19; selected linear/cone rotation map into9. No persistent cache or particle position write",
        side_effects="Map6/16 rawvector,Map9 transformedvector,Map19 pointvector+OutputNormalizedFalloff,Map4 finalvelocity; only compiler-selected branch path. Selected child RNG effects, no renderer/event/spawn commands",
        resource_binding="11calls/8 distinct exact UE5.1.1 children. Old619C TransformVector is required, NOT substituted by newerE2FA. NoDI/resource. TransformStack supplies only TransformedVector consumer; other child outputs not falsely counted as execution",
        typed_external_inputs="Actual VelocityMode and rotation static selections plus matching typed caller propagation.7 propagates RotationMode/RotationAngleType/AdditionalQuaternionRotation;14 AngleInput aliases ConeAngleMode. FNiagaraPropagatedVariable::ToVariable copies type and overrides name iff nonempty; utility CLEARS saved value before same-name+type search, missingbinding cannot use serialized defaults. Other three RNG propagations at14/30/59 require matching caller binding. Saved NewEnumerator0 child AngleInput/RotationAngleType/RotationMode are NOT unconditional resolved caller choices. Position/map/engine transform bindings, actual RNG/backend/context required; no UE5.0/runtime/visual promotion",
        domain_limits="InvertVelocityFalloff andFalloffScale affect child63 outputs Falloff/NormalizedFalloff which this graph DOES NOT consume; its selected N/Direction/Within independent of those inputs. Saturate keeps exact proven CPUClamp/GPUintrinsic; Pow emits pow(max(0,A),B), no invented domainsafe epsilon except literal exponentMax. NearFar multiplies speed FIRST; negative/reversed speeds unsorted. No extra normalize/clamp/dt/falloffinversion",
        parameter_map_defaults=defaults,
        child_static_propagation={str(i): shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in PROPAGATED_CALLS})
    return rule, digest


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != {KEY}:
        raise ValueError("ADD_VELOCITY_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    maps = data["stage2_selection_batch"]["enum_display_maps"]
    if any(maps.get(name) != mapping for name, mapping in ENUM_MAPS.items()):
        raise ValueError("ADD_VELOCITY_ENUM_CHANGED")
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in CHILDREN:
        proof = items[key]["control"]["version_proofs"].get(VERSION)
        if proof is None or proof.get("source_version") != VERSION or not version_rule_proven(proof):
            raise ValueError("ADD_VELOCITY_CHILD_NOT_PROVEN:" + key)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("ADD_VELOCITY_DEPENDENCY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"], bool(source["custom_hlsl_nodes"])) != SPECS[KEY]:
        raise ValueError("ADD_VELOCITY_GRAPH_IDENTITY_CHANGED")
    verify_graph(graphs[KEY]); rule, digest = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:" + SPECS[KEY][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:" + digest, "UE_COMMIT:" + COMMIT,
            "UE5.1.1:NiagaraNodeFunctionCall.h:source_sha256=" + ALIAS_SOURCE[1] + ":git_blob=" + ALIAS_GIT_BLOB]
    refs += ["CHILD_VERSION_PROOF:" + items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["SOURCE_ENUM_MAP:" + name for name in ENUM_MAPS]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + shared.SOURCE[name][1] for name in stack.SOURCE_NAMES]
    refs += ["UE5.1.1:" + name + ":source_sha256=" + entry[1] for name, entry in shared.ARITHMETIC_SOURCE.items()]
    refs += ["UE5.1.1:NiagaraNodeFunctionCall.cpp:source_sha256=" + wrapper.CALL_SOURCE[1]]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_add_velocity_contract.py"], "ue_stage2_add_velocity_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    args = parser.parse_args(); data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    after = updated["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status": "DRY_SOURCE_CONTRACT_CHECKED", "written": False,
                      "strict_before": before, "strict_after": after, "delta": after-before,
                      "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
