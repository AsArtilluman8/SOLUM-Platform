#!/usr/bin/env python3
"""Pinned TransformStack_Rotation source contract, dry-only; no runtime parity."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import ue_stage2_random_wrappers_contract as wrapper
import ue_stage2_quaternion_math_contract as quaternion
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
KEY = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/TransformStack/"
       "TransformStack_Rotation.TransformStack_Rotation@" + "0" * 32)
SPECS = {KEY: ("b1a845315e0fe2f667baee8c284c832da5f3e93ad45fae5181b5e66a74d7f983", 121, 35, False)}
PROJECTION_SHA = "8434ba8f01b9266f5eac5a6af6d1792292b1c40cadb2b59615501d6c09ccff96"
PIN_MAP_SHA = "403dd4a01384e95b961933ca0dc2852e8043b17239703f01f3e4c0594d8581ae"
RESOLVED = "3BCC32F44DE3BF52A0E2A7B9DBD943BF"
CHILDREN = (shared.FIND_QUAT, shared.DIRECTION_14, shared.QUAT_VECTOR,
            quaternion.INVERT, shared.AXIS_QUAT, shared.XYZ_QUAT,
            shared.ANGLE_UNITS, shared.MUL_QUAT, shared.TRANSFORM_VECTOR,
            shared.BASIS_QUAT)
MODE_ENUM = "/Niagara/Enums/Transforms/ENiagara_RotationMode.ENiagara_RotationMode"
MODE_MAP = {"NewEnumerator" + str(i): name for i, name in enumerate(
    ("Default", "Axis Angle", "Yaw / Pitch / Roll", "Quaternion", "Matrix", "None"))}
ANGLE_MAP = {"NewEnumerator0": "Degrees", "NewEnumerator1": "Normalized Angle (0-1)",
             "NewEnumerator2": "Radians"}
MODE_BRANCHES = {"Default": 20, "Axis Angle": 9, "Yaw / Pitch / Roll": 112,
                 "Quaternion": 31, "Matrix": 117, "None": 70}
MAP_NODES = (3, 18, 26, 35, 39, 43, 85, 111, 116)
ANGLE_CALLS = (12, 73, 74, 75, 80, 81, 82)
LOCAL_SWITCHES = (37, 41, 45, 57, 58, 60, 63, 64, 67, 69)
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp", "NiagaraTypes.h",
                "NiagaraNodeParameterMapGet.cpp", "NiagaraNodeStaticSwitch.cpp",
                "NiagaraEditorUtilities.cpp", "EdGraphSchema_Niagara.cpp",
                "NiagaraEditorModule.cpp", "INiagaraEditorTypeUtilities.h")


def verify_graph(graph):
    if graph["script_path"] + "@" + graph["requested_version"] != KEY.split("::", 1)[1]:
        raise ValueError("TRANSFORM_STACK_GRAPH_VERSION_CHANGED")
    if (graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or
            graph.get("resolved_version") != RESOLVED or graph.get("status") != "OK"):
        raise ValueError("TRANSFORM_STACK_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    if len(graph["nodes"]) != 121 or digest != PROJECTION_SHA:
        raise ValueError("TRANSFORM_STACK_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    sources = {name: shared.SOURCE[name] for name in SOURCE_NAMES}
    sources.update({name: shared.ARITHMETIC_SOURCE[name] for name in
                    ("NiagaraNodeSelect.cpp", "NiagaraFloatTypeEditorUtilities.h")})
    sources["NiagaraNodeFunctionCall.cpp"] = wrapper.CALL_SOURCE
    for name, (relative, digest) in sources.items():
        if shared.sha_file(directory / relative) != digest:
            raise ValueError("TRANSFORM_STACK_SOURCE_CHANGED:" + name)
    checks = {
        "NiagaraEditorCommon.cpp": ('TEXT("mul(float4({1},0.0),{0}).xyz")',),
        "NiagaraNodeParameterMapGet.cpp": ("PinOutputToPinDefaultPersistentId.Find(OutputPin->PersistentGuid)",
                                           "(*InputGuid) == InputPin->PersistentGuid"),
        "NiagaraNodeStaticSwitch.cpp": ("Translator->GetLiteralConstantVariable(Constant)",
                                        "VarIndexOut = Value ? 0 : InputPinCount / 2;",
                                        "VarIndexOut = Value * (InputPinCount / MaxValue);"),
        "NiagaraNodeSelect.cpp": ("SelectorValues = { 1, 0 };", "Enum->GetValueByIndex(EnumIndex)",
                                   "OptionValues[SelectorValues[SelectorValueIndex]].Add(CodeChunkIndex);"),
        "NiagaraHlslTranslator.cpp": ("Outputs[0] = Inputs[0].CompilationIndex;",
                                      "ParamMapSetVariablesToChunks[ParamMapHistoryIdx][VarIdx] = Inputs[i].CompilationIndex;",
                                      "Var = ActiveHistoryForFunctionCalls.ResolveAliases(Var);",
                                      "for (FNiagaraConvertConnection& Connection : Convert->GetConnections())",
                                      "GenerateAssignment(SrcPinType, ConditionedSourcePath, DestPinType, ConditionedDestinationPath)",
                                      "OutputHlsl = IOInfo.HlslSnippet;",
                                      "const FNiagaraVariable DefaultVar(Variable.GetType(), Variable.GetName());"),
        "NiagaraEditorUtilities.cpp": ("ValuePin->DefaultValue = FString();",
                                       "InputPin->PinType == ValuePin->PinType",
                                       "ValuePin->DefaultValue = InputPin->DefaultValue;",
                                       "ScriptStruct->InitializeDefaultValue(Variable.GetData());"),
        "EdGraphSchema_Niagara.cpp": ("Pin->DefaultValue.IsEmpty() == false",
                                      "FNiagaraEditorUtilities::ResetVariableToDefaultValue(Var);"),
        "INiagaraEditorTypeUtilities.h": ("virtual bool CanProvideDefaultValue() const override { return false; }",),
        "NiagaraTypes.h": ("float Value = 0;",),
    }
    for name, needles in checks.items():
        body = (directory / sources[name][0]).read_text()
        if any(needle not in body for needle in needles):
            raise ValueError("TRANSFORM_STACK_SOURCE_RULE_CHANGED:" + name)
    types = (directory / shared.SOURCE["NiagaraTypes.h"][0]).read_text()
    if not re.search(r'enum class ENiagaraCoordinateSpace\s*:\s*uint32\s*\{\s*/\*.*?\*/\s*Simulation,\s*/\*.*?\*/\s*World,\s*/\*.*?\*/\s*Local,', types, re.S):
        raise ValueError("TRANSFORM_STACK_COORDINATE_ENUM_CHANGED")
    float_utility = (directory / sources["NiagaraFloatTypeEditorUtilities.h"][0]).read_text()
    module = (directory / shared.SOURCE["NiagaraEditorModule.cpp"][0]).read_text()
    if ("CanProvideDefaultValue" in float_utility or
            "RegisterTypeUtilities(FNiagaraTypeDefinition::GetFloatDef(), MakeShareable(new FNiagaraEditorFloatTypeUtilities()));" not in module):
        raise ValueError("TRANSFORM_STACK_EMPTY_FLOAT_DEFAULT_CHANGED")


def mode_branch_reference(mode):
    """Valid caller-selected mode case only; no fabricated static default."""
    if mode not in MODE_BRANCHES:
        raise ValueError("TRANSFORM_STACK_MODE_BINDING_REQUIRED")
    return MODE_BRANCHES[mode]


def basis_selection_reference(space, emitter_local):
    """(basis supplier, use literal InvertQuaternion child) for six valid cases."""
    if space not in ("Simulation", "World", "Local") or type(emitter_local) is not bool:
        raise ValueError("TRANSFORM_STACK_COORDINATE_BINDING_REQUIRED")
    return ("owner_axes" if space == ("World" if emitter_local else "Local") else "canonical_axes",
            emitter_local)


def matrix_vector_reference(matrix, vector):
    """Literal HLSL mul(float4(V,0),M).xyz, not column-vector multiplication."""
    return tuple(sum(vector[i] * matrix[i][j] for i in range(3)) for j in range(3))


def contract(data, graph):
    defaults, digest = shared.parameter_map_defaults(data, graph, MAP_NODES)
    expected = {"Local.Module.LocalTransform" + name: ("0.000,0.000,0.000", [])
                for name in ("Vector", "Normal", "Tangent", "Bitangent")}
    expected.update({"Engine.Owner.System" + axis + "Axis": ("0.000,0.000,0.000", [])
                     for axis in "XYZ"})
    if digest != PIN_MAP_SHA or defaults != expected:
        raise ValueError("TRANSFORM_STACK_MAP_DEFAULT_BINDINGS_CHANGED")
    rule = shared.pure_contract(
        "Input ParameterMap, InputVector/Normal/Tangent/Bitangent float3; RotationCoordinateSpace ENiagaraCoordinateSpace; Axisfloat3/Anglefloat; YawPitchRollfloat3; Quaternionfloat4/Invertbool; AdditionalYawPitchRollfloat3; Matrixfloat4x4. Static RotationMode, AdditionalQuaternionRotation, RotationAngleType and compiler Emitter.LocalSpace REQUIRED",
        "Stored input fourvectors/YPR/additionalYPR0, Axis+X, Angle0, Quaternionidentity, Invertfalse, Matrixidentity, CoordinateSpaceSimulation0. PersistentGuid joined localfourvector and ownerXYZaxis fallbackzero; previous current writes/external engine binding govern reads, not adjacent None-pin guess. Axis normalization fallback+Z and threshold.000010; empty canonicalbasis floatpins reset0. Angle calls serialize normalizedangle but PROPAGATE caller Rotation Angle Type by matching name AND type: clear-before-search means missing matching binding cannot use saved selection",
        "Rotation Mode enum cases Default20/AxisAngle9/YawPitchRoll112/Quaternion31/Matrix117/None70 compile-select parameter map then output85. Emitter.LocalSpace is compiler literal, not guessed runtime input. Invert Quaternion dynamic bool Select30 uses literal child(x,y,z,-w) when true. Additional Quaternion Rotation static77 affects ONLY Quaternion mode",
        "86 firstwrites fourinputvectors into Local.Module.LocalTransform*. Default: TransformVector each from callerSpace→Simulation, ApplyScalefalse. AxisAngle: n=DirectionAndLengthSafe(Axis,+Z,.000010); a=AngleConverter(Angle,typedcallerRotationAngleType,Radians); Q=MultiplyQuaternion(FindQuatBetween(+Z,TransformVector(n.Direction,callerSpace→Simulation,false)),AxisAngleToQuaternion(float4(+Z,a),NormalizeAxistrue)); rotate each vector by Q. YPR: split caller(X,Y,Z); AngleConverter each→normalizedturns; Qrot=XYZQuaternion(convert(Z),convert(Y),convert(X)); Qbasis=MakeQuaternionFrom3BasisVectors(selectedXYZaxes); Qbase=EmitterLocalSpace?literalInvert(Qbasis):Qbasis; Q=MultiplyQuaternion(Qbase,Qrot); rotate fourvectors. Quaternion: Qinput=Invert?literalInvert(Quaternion):Quaternion; Q=Additional?MultiplyQuaternion(Qinput,XYZQuaternion(convert(additionalZ),convert(additionalY),convert(additionalX))):Qinput; rotate fourvectors. Matrix: each=mul(float4(input,0),RotationMatrix).xyz. None: preserve initial86values. Branchwrite then85reads outputs; no normalization/rescaling/normal inverse-transpose inserted",
        "Source normalizedturns for XYZQuaternion; radians for AxisAngle; callerangleunit enum authoritative, not serialized child pin. Matrix row-vector w0 excludes translation; quaternion multiplication operand order remains source A,B",
        "TransformedVector,TransformedNormal,TransformedTangent,TransformedBitangent float3 only; parameter map is internal scratch, not an OutputMap or particleattribute write")
    rule.update(
        space="Default/AxisAngle use selected TransformVector no-scale owner matrices. YPR basis: local emitter World→owneraxes, Simulation/Local→canonical; world emitter Local→owneraxes, Simulation/World→canonical. Literal InvertQuaternion child is applied to basis iff emitterlocal. Quaternion and Matrix modes do NOT apply coordinate-space conversion; no guessed correction",
        state="No cache/time/history/RNG. Local.Module aliases are function/compiler scoped scratch; all four initialized before selected branch, output node exposes no map. Caller current engine bindings and compiler scope remain required",
        side_effects="Six authored scratch MapSet nodes, no particle spawn/death/event/renderer command; only selected static branch contributes",
        resource_binding="35 authored calls,10 exact versioned child owners; no DI/resource. Actual Engine.Owner.SystemXYZAxis and TransformVector full/no-scale matrix bindings are external; zero saved fallback is NOT proof of actual owneraxes",
        typed_external_inputs="Actual typed caller mode/space/angle selectors, vector inputs, owneraxis/matrices, compile emitterlocal flag. Named InvertQuaternion=(x,y,z,-w), NOT general algebraic inverse; no quaternion unitlength assumption invented. UE5.0, compiled callsite reachability, host integration and exceptional GPU/CPU values remain separate",
        domain_limits="No new epsilon/clamp/sort/orthogonalize/normalize. DirectionAndLengthSafe retains proven strict threshold/fallback. Matrix normals are intentionally not inverse-transposed. Select compiles options and initializes source defaultconstant for unmatched enum; valid-case fixture rejects unknown selectors only to avoid inventing a caller branch, not as a claim of UE runtime error",
        pin_map_sha256=digest,
        child_static_propagation={str(i): shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"]
                                  for i in ANGLE_CALLS},
        ypr_basis_cases={space + ":" + str(local): basis_selection_reference(space, local)
                         for space in ("Simulation", "World", "Local") for local in (False, True)})
    return rule


def build_proof(data, graphs, source_dir):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != {KEY}:
        raise ValueError("TRANSFORM_STACK_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    maps = data["stage2_selection_batch"]["enum_display_maps"]
    if maps.get(MODE_ENUM) != MODE_MAP or maps.get(shared.ANGLE_ENUM) != ANGLE_MAP:
        raise ValueError("TRANSFORM_STACK_ENUM_BINDINGS_CHANGED")
    items = data["stage2_active_dependency_worklist"]["items"]
    for child in CHILDREN:
        if not version_rule_proven(items[child]["control"]["version_proofs"][VERSION]):
            raise ValueError("TRANSFORM_STACK_CHILD_NOT_PROVEN:" + child)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"]) != sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("TRANSFORM_STACK_DEPENDENCY_CHANGED")
    source = items[KEY]["source_graph"]
    if (source["graph_sha256"], source["node_count"], source["function_dependency_count"],
            bool(source["custom_hlsl_nodes"])) != SPECS[KEY] or source["resolved_version"] != RESOLVED:
        raise ValueError("TRANSFORM_STACK_GRAPH_IDENTITY_CHANGED")
    verify_graph(graphs[KEY])
    rule = contract(data, graphs[KEY])
    refs = ["UE_EDITOR_GRAPH:" + SPECS[KEY][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTION_SHA,
            "CURRENT_PIN_MAP_SHA256:" + PIN_MAP_SHA, "SOURCE_ENUM_MAP:" + MODE_ENUM,
            "SOURCE_ENUM_MAP:" + shared.ANGLE_ENUM]
    refs += ["CHILD_VERSION_PROOF:" + items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["UE5.1.1:" + n + ":source_sha256=" + shared.SOURCE[n][1] for n in SOURCE_NAMES]
    refs += ["UE5.1.1:" + n + ":source_sha256=" + shared.ARITHMETIC_SOURCE[n][1] for n in
             ("NiagaraNodeSelect.cpp", "NiagaraFloatTypeEditorUtilities.h")]
    refs += ["UE5.1.1:NiagaraNodeFunctionCall.cpp:source_sha256=" + wrapper.CALL_SOURCE[1]]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data, KEY, VERSION, rule, refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_transform_stack_rotation_contract.py"],
                              "ue_stage2_transform_stack_rotation_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    result = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    after = result["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status": "DRY_SOURCE_CONTRACT_CHECKED", "written": False,
                      "strict_before": before, "strict_after": after, "delta": after - before,
                      "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
