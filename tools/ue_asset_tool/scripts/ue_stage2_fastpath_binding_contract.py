#!/usr/bin/env python3
"""Source-derived FastPathLibrary compiled binding, not VM/SOLUM execution proof."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import ue_stage2_easy_vector_contract as shared
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven, write_atomic

VERSION = shared.VERSION
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
KEYS = ("COMPILED_EXTERNAL_FUNCTION::FastMatrixToQuaternion", "COMPILED_EXTERNAL_OWNER::FastMatrixToQuaternion")
CONTEXT = ("Source/Niagara/Private/NiagaraScriptExecutionContext.cpp", "bfb057973195825d2df9cea31be528057427f57563ebd08f98c273b5a8c45d40")
ARCHIVE = "dd3b9b08479400787e55873872b0663b4910a8e7e368c2da858b71e130888c4a"
BINDINGS_SHA = "27930a93009018e75213424567c9fc35ac50335a190f5dc12468cfdedd0e4afa"


def binding_rows(data):
    inventory = data["stage2_compiled_domain_inventory"]
    if (inventory["archive_sha256"] != ARCHIVE or inventory["ue_source_commit"] != COMMIT or
            inventory["ue_engine"] != "5.1.1-23901901+++UE5+Release-5.1"):
        raise ValueError("FASTPATH_COMPILED_SOURCE_IDENTITY_CHANGED")
    rows = []
    for effect, record in inventory["per_effect"].items():
        if not effect.startswith("/Game/Barbar/"):
            continue
        for program in record["program_bindings"]:
            for name, owner in program["external_calls"]:
                if name != "FastMatrixToQuaternion":
                    continue
                if (owner != "FastPathLibrary" or [name, owner] not in program["external_owners_not_in_compiled_di_table"]
                        or any(alias == owner for alias, _ in program["di_owners"])):
                    raise ValueError("FASTPATH_COMPILED_OWNER_CHANGED")
                rows.append({"effect": effect, "script": program["script"], "usage": program["usage"],
                             "compiled_code_sha256": program["compiled_code_sha256"], "call": [name, owner]})
    if len(rows) != 5 or len({r["script"] for r in rows}) != 5:
        raise ValueError("FASTPATH_COMPILED_SCOPE_CHANGED")
    rows.sort(key=lambda row: row["script"])
    if hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest() != BINDINGS_SHA:
        raise ValueError("FASTPATH_COMPILED_BINDINGS_CHANGED")
    return rows


def verify_source(root):
    shared.verify_source(root)
    if shared.sha_file(root / CONTEXT[0]) != CONTEXT[1]:
        raise ValueError("FASTPATH_EXECUTION_CONTEXT_SOURCE_CHANGED")
    body = (root / CONTEXT[0]).read_text()
    begin = body.index("// First check to see if we can pull from the fast path library..")
    end = body.index("for (int32 i = 0; i < ScriptExecutableData.DataInterfaceInfo.Num(); i++)", begin)
    branch = body[begin:end]
    if any(n not in branch for n in ("GetVectorVMFastPathExternalFunction(BindingInfo, FuncBind) && FuncBind.IsBound()",
                                     "LocalFunctionTable.Add(FuncBind);", "LocalFunctionTableIndices.Add(FunctionIt);", "continue;")):
        raise ValueError("FASTPATH_BEFORE_DI_BINDING_CHANGED")
    native = (root / shared.SOURCE["NiagaraFunctionLibrary.cpp"][0]).read_text()
    begin = native.index("struct FVectorKernelFastMatrixToQuaternion")
    end = native.index("static FString GetFunctionHLSL()", begin)
    signature = native[begin:end]
    if any(n not in signature for n in ("Sig.OwnerName = FastPathLibraryName;", "Sig.bMemberFunction = false;",
                                        "Sig.bRequiresContext = false;", 'GetMatrix4Def(), TEXT("Mat")',
                                        'GetQuatDef(), TEXT("Quat")')):
        raise ValueError("FASTPATH_TYPED_SIGNATURE_CHANGED")


def build_proof(data, root):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("FASTPATH_SOURCE_COMMIT_CHANGED")
    verify_source(root)
    rows = binding_rows(data)
    items = data["stage2_active_dependency_worklist"]["items"]
    child = items[shared.MATRIX_SIGNATURE]["control"]["version_proofs"].get(VERSION)
    if child is None or child.get("source_version") != VERSION or not version_rule_proven(child):
        raise ValueError("FASTPATH_MATRIX_SOURCE_NOT_PROVEN")
    # Preserve exact CPU FQuat4f / GPU trace-diagonal branches from accepted
    # source contract; do not replace both backends with a convenient formula.
    rule = copy.deepcopy(child["rule"])
    rule.update(inputs="Native nonmember Mat float4x4 -> Quat float4 XYZW; CPU VM16 scalar input handlers/4output handlers, GPU emitted float4x4 signature; actual compiler Mat operand retained",
                branch="ExecutionContext asks FastPath native binder FIRST by BindingInfo.Name. Successful bound Func enters indexed local function table and CONTINUE bypasses DI-owner loop. Matching native function GetVectorVMFastPathExternalFunction returns static FVectorKernelFastMatrixToQuaternion::Exec",
                resource_binding="Compiled owner FastPathLibrary is native function-library namespace, NOT a UNiagaraDataInterface; no DI table row expected. Exact five compiled calls/aliases joined. Native function signature nonmember/requiresContextfalse; compile fastpath policy and current Mat operand are separate inputs",
                side_effects="CPU external function table binding and scalar input advancement/output writes only; no DI allocation, texture, spawn or particle-map side effect invented",
                typed_external_inputs="Current16matrix scalars and exact compile/backend version required. Saved called-function table proves declared binding, not actual VM dispatch, SOLUM execution, owner transform producer or visual parity",
                compiled_binding_rows=rows)
    refs = ["UE_COMMIT:" + COMMIT, "COMPILED_ARCHIVE_SHA256:" + ARCHIVE,
            "COMPILED_BINDINGS_SHA256:" + BINDINGS_SHA,
            "MATRIX_SOURCE_PROOF:" + child["id"], "EXECUTION_CONTEXT_SHA256:" + CONTEXT[1]]
    for key in KEYS:
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            publish_version_proof(data, key, VERSION, rule, refs,
                                  ["tools/ue_asset_tool/tests/test_ue_stage2_fastpath_binding_contract.py"],
                                  "ue_stage2_fastpath_binding_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = args.requirements.read_bytes(); data = json.loads(raw)
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    updated = build_proof(data, args.ue_source)
    if args.write:
        write_atomic(args.requirements, raw, updated)
    print(json.dumps(dict(before=before, after=updated["stage2_status_ready_v1"]["proven_effect_links"],
                          written=args.write, execution="NOT_TESTED")))


if __name__ == "__main__":
    main()
