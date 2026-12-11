#!/usr/bin/env python3
"""Certify two small shared UE5.1.1 Niagara quaternion source rules.

The named InvertQuaternion graph is deliberately reported as its actual
component formula, not as a generic mathematical inverse. No UE5.0 or runtime
equivalence is inferred.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
BASE = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
INVERT = BASE + "InvertQuaternion.InvertQuaternion@00000000000000000000000000000000"
MULTIPLY = BASE + "MultiplyQuaternion.MultiplyQuaternion@00000000000000000000000000000000"
AXIS_ANGLE = BASE + "AxisAngleToQuaternion.AxisAngleToQuaternion@00000000000000000000000000000000"
MULTIPLY_INLINE = ("INLINE_CUSTOM_HLSL::/Niagara/Functions/Rotation/"
                   "MultiplyQuaternion.MultiplyQuaternion@00000000000000000000000000000000:"
                   "624D816540ECD5F976902A85E139007C")
MULTIPLY_INLINE_HASH = "5db8066f8e99500867ada6b84777834d3f5cb32f7c0ba8c09be1e2a836f29892"
GRAPH_HASHES = {
    INVERT: "e1f532297d710255c83160ba0ccde4a23ecc42e272fc78a332b9c9b6f0950b78",
    MULTIPLY: "dcec2803853b8a3eebf4988039de608703e56c8278d05ffc5b453f4b598c76dc",
    AXIS_ANGLE: "cdef1a4466944e2b5cb57f671a179eb0cdaa68c22517a44129b2a8c83057e4d2",
}
GRAPH_NODES = {INVERT: 4, MULTIPLY: 4, AXIS_ANGLE: 11}
OP_SOURCE_HASH = "eaabfe94ad32ff777205d065521c4a3ad3b9a505a6d2e703ffecff4d1d5ea974"
TRANSLATOR_SOURCE_HASH = "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da"


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_graphs(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    if sha_file(archive_path) != worklist["source_archive_sha256"]:
        raise ValueError("QUATERNION_GRAPH_ARCHIVE_IDENTITY_CHANGED")
    targets = {}
    for item, expected_hash in GRAPH_HASHES.items():
        row = worklist["items"][item]
        if (row["source_graph"]["graph_sha256"] != expected_hash or
                row["source_graph"]["node_count"] != GRAPH_NODES[item]):
            raise ValueError("QUATERNION_GRAPH_WORKLIST_CHANGED:" + item)
        targets["export/" + row["source_graph_file"]] = (item, expected_hash, row["key"])
    graphs = {}
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name not in targets:
                continue
            item, expected_hash, key = targets[member.name]
            raw = archive.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest() != expected_hash:
                raise ValueError("QUATERNION_GRAPH_CONTENT_CHANGED:" + item)
            graph = json.loads(raw)
            if (graph["status"] != "OK" or
                    graph["script_path"] + "@" + graph["requested_version"] != key):
                raise ValueError("QUATERNION_GRAPH_VERSION_CHANGED:" + item)
            graphs[item] = graph
    if set(graphs) != set(GRAPH_HASHES):
        raise ValueError("QUATERNION_GRAPH_MISSING")
    return graphs


def properties(node):
    return {row["name"]: row["value_ue_text"]
            for row in node["native_properties"]["properties"]}


def verify_pin(node, name, links, default=None):
    pins = [pin for pin in node["pins"] if pin["name"] == name]
    if (len(pins) != 1 or sorted(pins[0]["linked_pin_keys"]) != sorted(links) or
            (default is not None and pins[0]["default_value"] != default)):
        raise ValueError("QUATERNION_PIN_CHANGED:" + str(node["index"]) + ":" + name)


def verify_invert(graph, op_source):
    nodes = graph["nodes"]
    if [node["class"] for node in nodes] != ["NiagaraNodeOutput", "NiagaraNodeInput",
                                               "NiagaraNodeOp", "NiagaraNodeConvert"]:
        raise ValueError("INVERT_QUATERNION_TOPOLOGY_CHANGED")
    verify_pin(nodes[0], "Quaternion", ["2:2"])
    verify_pin(nodes[1], "Input", ["2:0"])
    verify_pin(nodes[2], "A", ["1:0"])
    verify_pin(nodes[2], "B", ["3:1"])
    verify_pin(nodes[2], "Result", ["0:0"])
    if properties(nodes[2]).get("OpName") != "Numeric::Mul":
        raise ValueError("INVERT_QUATERNION_OPERATOR_CHANGED")
    verify_pin(nodes[3], "X", [], "1.000000")
    verify_pin(nodes[3], "Y", [], "1.000000")
    verify_pin(nodes[3], "Z", [], "1.000000")
    verify_pin(nodes[3], "W", [], "-1.000000")
    verify_pin(nodes[3], "Output 1", ["2:1"])
    if ("Name=\"Quat A\"" not in properties(nodes[1]).get("Input", "") or
            sha_file(op_source) != OP_SOURCE_HASH):
        raise ValueError("INVERT_QUATERNION_SOURCE_CHANGED")
    source = op_source.read_text()
    if ('Op->BuildName(TEXT("Mul"), CategoryName)' not in source or
            'TEXT("{0} * {1}")' not in source):
        raise ValueError("INVERT_QUATERNION_MULTIPLY_RULE_CHANGED")


def verify_multiply(graph, translator_source):
    nodes = graph["nodes"]
    if [node["class"] for node in nodes] != ["NiagaraNodeOutput", "NiagaraNodeInput",
                                               "NiagaraNodeInput", "NiagaraNodeCustomHlsl"]:
        raise ValueError("MULTIPLY_QUATERNION_TOPOLOGY_CHANGED")
    verify_pin(nodes[0], "Quaternion", ["3:2"])
    verify_pin(nodes[1], "Input", ["3:0"])
    verify_pin(nodes[2], "Input", ["3:1"])
    verify_pin(nodes[3], "Quat1", ["1:0"])
    verify_pin(nodes[3], "Quat2", ["2:0"])
    verify_pin(nodes[3], "Result", ["0:0"])
    props = properties(nodes[3])
    if hashlib.sha256(props.get("CustomHlsl", "").encode()).hexdigest() != MULTIPLY_INLINE_HASH:
        raise ValueError("MULTIPLY_QUATERNION_INLINE_HASH_CHANGED")
    hlsl = re.sub(r"\s+", "", props.get("CustomHlsl", ""))
    expected = (
        "float4SIGN_MASK0=float4(1.f,-1.f,1.f,-1.f);"
        "float4SIGN_MASK1=float4(1.f,1.f,-1.f,-1.f);"
        "float4SIGN_MASK2=float4(-1.f,1.f,1.f,-1.f);"
        "Result=(Quat1.wwww*Quat2);"
        "Result=((Quat1.xxxx*Quat2.wzyx)*SIGN_MASK0)+Result;"
        "Result=((Quat1.yyyy*Quat2.zwxy)*SIGN_MASK1)+Result;"
        "Result=((Quat1.zzzz*Quat2.yxwz)*SIGN_MASK2)+Result;"
    )
    if hlsl != expected or "bSupportsCPU=True,bSupportsGPU=True" not in props.get("Signature", ""):
        raise ValueError("MULTIPLY_QUATERNION_HLSL_CHANGED")
    if sha_file(translator_source) != TRANSLATOR_SOURCE_HASH:
        raise ValueError("MULTIPLY_QUATERNION_TRANSLATOR_SOURCE_CHANGED")
    source = translator_source.read_text()
    if ("HandleCustomHlslNode(CustomFunctionHlsl" not in source or
            "ProcessCustomHlsl(const FString& InCustomHlsl" not in source):
        raise ValueError("MULTIPLY_QUATERNION_TRANSLATOR_PATH_CHANGED")


def verify_axis_angle(graph, op_source, translator_source):
    nodes = graph["nodes"]
    if [node["class"] for node in nodes] != [
            "NiagaraNodeOutput", "NiagaraNodeInput", "NiagaraNodeOp", "NiagaraNodeOp",
            "NiagaraNodeOp", "NiagaraNodeOp", "NiagaraNodeInput", "NiagaraNodeIf",
            "NiagaraNodeConvert", "NiagaraNodeOp", "NiagaraNodeConvert"]:
        raise ValueError("AXIS_ANGLE_QUATERNION_TOPOLOGY_CHANGED")
    verify_pin(nodes[0], "Quaternion", ["8:3"])
    verify_pin(nodes[1], "Input", ["10:0"])
    verify_pin(nodes[6], "Input", ["7:0"])
    if ("Name=\"Axis Angle\"" not in properties(nodes[1]).get("Input", "") or
            "Name=\"Normalize Axis\"" not in properties(nodes[6]).get("Input", "")):
        raise ValueError("AXIS_ANGLE_INPUT_CONTRACT_CHANGED")
    verify_pin(nodes[2], "A", ["10:2"])
    verify_pin(nodes[3], "A", ["10:3"])
    verify_pin(nodes[3], "B", [], "2")
    verify_pin(nodes[4], "A", ["3:2"])
    verify_pin(nodes[5], "A", ["3:2"])
    verify_pin(nodes[7], "Condition", ["6:0"])
    verify_pin(nodes[7], "Vector if True", ["2:1"])
    verify_pin(nodes[7], "Vector if False", ["10:2"])
    verify_pin(nodes[9], "A", ["7:3"])
    verify_pin(nodes[9], "B", ["5:1"])
    verify_pin(nodes[8], "Vector", ["9:2"])
    verify_pin(nodes[8], "Input2", ["4:1"])
    for index, op in ((2, "Numeric::Normalize"), (3, "Numeric::Div"),
                      (4, "Numeric::Cosine(Radians)"), (5, "Numeric::Sine(Radians)"),
                      (9, "Numeric::Mul")):
        if properties(nodes[index]).get("OpName") != op:
            raise ValueError("AXIS_ANGLE_OPERATOR_CHANGED:" + str(index))
    if ('DestinationPath=("W")' not in properties(nodes[8]).get("Connections", "") or
            'SourcePath=("W")' not in properties(nodes[10]).get("Connections", "")):
        raise ValueError("AXIS_ANGLE_QUATERNION_W_MAPPING_CHANGED")
    if sha_file(op_source) != OP_SOURCE_HASH or sha_file(translator_source) != TRANSLATOR_SOURCE_HASH:
        raise ValueError("AXIS_ANGLE_PINNED_UE_SOURCE_CHANGED")
    source = op_source.read_text()
    for marker in ('TEXT("normalize({0})")', 'TEXT("{0} / {1}")',
                   'TEXT("sin({0})")', 'TEXT("cos({0})")', 'TEXT("{0} * {1}")'):
        if marker not in source:
            raise ValueError("AXIS_ANGLE_UE_OPERATOR_RULE_CHANGED:" + marker)
    if "void FHlslNiagaraTranslator::Convert(" not in translator_source.read_text():
        raise ValueError("AXIS_ANGLE_CONVERT_RULE_CHANGED")


def invert_contract():
    return {
        "inputs": "Quaternion A as Niagara quaternion/four components (x,y,z,w)",
        "defaults_overrides": "Caller supplies Quaternion A; graph has no dynamic default branch",
        "branch": "NOT_APPLICABLE: no static or runtime selector in four-node graph",
        "ordering": "Componentwise Numeric::Mul of input and (1,1,1,-1)",
        "time": "Pure invocation; no clock or history",
        "units": "Dimensionless quaternion components",
        "space": "Caller owns rotation/coordinate-space interpretation",
        "rng": "NOT_APPLICABLE: no RNG node",
        "state": "NOT_APPLICABLE: no persistent state",
        "outputs": "(x,y,z,-w); named InvertQuaternion, but not a general algebraic inverse for arbitrary non-unit input",
        "side_effects": "NOT_APPLICABLE: no parameter-map write or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Quaternion A from caller; normalization is not performed by this graph",
    }


def multiply_contract():
    return {
        "inputs": "Quaternion A and Quaternion B, each four components (x,y,z,w)",
        "defaults_overrides": "Both quaternion values are caller-bound; graph has no selector",
        "branch": "NOT_APPLICABLE: literal Custom HLSL, no branch",
        "ordering": "Result=A*B Hamilton order: xyz=A.w*B.xyz+B.w*A.xyz+cross(A.xyz,B.xyz); w=A.w*B.w-dot(A.xyz,B.xyz)",
        "time": "Pure invocation; no clock or history",
        "units": "Dimensionless quaternion components",
        "space": "Caller owns rotation/coordinate-space interpretation",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "NOT_APPLICABLE: no persistent state",
        "outputs": "Quaternion product in exact authored operand order; no normalization",
        "side_effects": "NOT_APPLICABLE: no parameter-map write or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Quaternion A/B supplied by caller; no hidden host value",
    }


def axis_angle_contract():
    return {
        "inputs": "Axis Angle=(axis xyz, angle w) and boolean Normalize Axis",
        "defaults_overrides": "Both are caller-bound; division divisor is authored constant 2; no implicit degree conversion",
        "branch": "If Normalize Axis true, normalize axis xyz; otherwise use xyz unchanged",
        "ordering": "half=w/2 in radians; xyz=chosen_axis*sin(half); quaternion.w=cos(half)",
        "time": "Pure invocation; no clock or history",
        "units": "Angle w is radians as selected Sine/Cosine(Radians) operators require",
        "space": "Axis space is caller-owned; graph does not transform local/world space",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "NOT_APPLICABLE: no persistent state",
        "outputs": "Quaternion (axis.x*sin(w/2),axis.y*sin(w/2),axis.z*sin(w/2),cos(w/2))",
        "side_effects": "NOT_APPLICABLE: no parameter-map write or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Axis Angle and Normalize Axis come from caller; zero-axis normalization behavior is delegated to UE normalize operator",
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--op-source", required=True, type=Path)
    parser.add_argument("--translator-source", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("QUATERNION_UE_COMMIT_CHANGED")
    graphs = read_graphs(data, args.archive)
    verify_invert(graphs[INVERT], args.op_source)
    verify_multiply(graphs[MULTIPLY], args.translator_source)
    verify_axis_angle(graphs[AXIS_ANGLE], args.op_source, args.translator_source)
    inline = data["stage2_active_dependency_worklist"]["items"][MULTIPLY_INLINE]
    if (inline["code_sha256"] != MULTIPLY_INLINE_HASH or
            inline["source_graph_sha256"] != GRAPH_HASHES[MULTIPLY]):
        raise ValueError("MULTIPLY_QUATERNION_INLINE_WORKLIST_CHANGED")
    publish_version_proof(
        data, MULTIPLY_INLINE, VERSION, multiply_contract(),
        ["UE_EDITOR_GRAPH:" + GRAPH_HASHES[MULTIPLY] + ":" +
         data["stage2_active_dependency_worklist"]["items"][MULTIPLY]["source_graph_file"],
         "UE_EDITOR_INLINE_HLSL:sha256=" + MULTIPLY_INLINE_HASH,
         "UE5.1.1:NiagaraHlslTranslator.cpp:7172-7178,7427-7749:sha256=" +
         TRANSLATOR_SOURCE_HASH],
        ["ue_stage2_quaternion_math_contract.py:exact_inline_hash_and_operand_order_mutation"],
        "ue_stage2_quaternion_math_contract_v1")
    for item, rule, source_ref in (
            (INVERT, invert_contract(), "UE5.1.1:NiagaraEditorCommon.cpp:250-275:sha256=" + OP_SOURCE_HASH),
            (MULTIPLY, multiply_contract(), "UE5.1.1:NiagaraHlslTranslator.cpp:7172-7178,7427-7749:sha256=" + TRANSLATOR_SOURCE_HASH),
            (AXIS_ANGLE, axis_angle_contract(), "UE5.1.1:NiagaraEditorCommon.cpp:276-292,540-589,1060-1075:sha256=" + OP_SOURCE_HASH)):
        publish_version_proof(
            data, item, VERSION, rule,
            ["UE_EDITOR_GRAPH:" + GRAPH_HASHES[item] + ":" +
             data["stage2_active_dependency_worklist"]["items"][item]["source_graph_file"],
             source_ref],
            ["ue_stage2_quaternion_math_contract.py:two_graph_batch_and_negative_mutations"],
            "ue_stage2_quaternion_math_contract_v1")
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print_status(data)


if __name__ == "__main__":
    main()
