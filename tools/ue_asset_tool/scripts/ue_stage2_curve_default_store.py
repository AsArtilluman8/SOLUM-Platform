#!/usr/bin/env python3
"""Source-default curve receivers: cached clone -> initial script store -> VM.

This is not current-instance, cooked, GPU transport or float-bit parity evidence.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import tarfile

from ue_stage2_di_default_join import unique_default
from ue_stage2_emitter_sample_curve_packet import load_di_rows
from ue_stage2_renderer_policy_contract import struct_fields, VERSION
from ue_stage2_status_ready import write_atomic

SOURCE_SHA = {
    "Source/Niagara/Private/NiagaraScript.cpp": "18e9753076104ac818bec8ec87a5188863109ffd7a391fcba9c0bbc1b1fbd9dd",
    "Source/Niagara/Private/NiagaraScriptExecutionParameterStore.cpp": "bee9e0bd75b9130abeefcd93fc597756342422b60ddeaa59d89e1ea4e243dcf2",
    "Source/Niagara/Public/NiagaraCommon.h": "5384292a135ecd15dcac91c83845bdc1c96d53f8abe55437a80d68155c9201f3",
}
CURVES = {"/Script/Niagara.NiagaraDataInterfaceCurve": ("SampleCurve",1),
          "/Script/Niagara.NiagaraDataInterfaceVectorCurve": ("SampleVectorCurve",3),
          "/Script/Niagara.NiagaraDataInterfaceColorCurve": ("SampleColorCurve",4)}


def array_entries(raw):
    """Balanced ExportText array; retain positional order and quoted commas."""
    if raw == "":return []
    if not raw.startswith("(") or not raw.endswith(")"):
        raise ValueError("CURVE_STORE_ARRAY_NOT_BRACKETED")
    rows=[];start=1;depth=0;quoted=False;escaped=False
    for i,c in enumerate(raw[1:-1],1):
        if escaped:escaped=False
        elif c=="\\" and quoted:escaped=True
        elif c=='"':quoted=not quoted
        elif not quoted:
            depth+=(c=='(')-(c==')')
            if depth<0:raise ValueError("CURVE_STORE_ARRAY_DEPTH")
            if c==',' and depth==0:rows.append(raw[start:i]);start=i+1
    if quoted or depth:raise ValueError("CURVE_STORE_ARRAY_UNBALANCED")
    if start<len(raw)-1:rows.append(raw[start:-1])
    return rows


def verify_source(root):
    texts={}
    for name,expected in SOURCE_SHA.items():
        raw=(root/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("CURVE_STORE_SOURCE_CHANGED:"+name)
        texts[name]=raw.decode()
    script=texts[next(iter(SOURCE_SHA))]
    store=texts[list(SOURCE_SHA)[1]]
    required=((script,"ScriptExecutionParamStoreCPU.InitFromOwningScript(this, SimTarget, false);"),
        (script,"CachedDefaultDataInterfaces[Idx].DataInterface = CopyDataInterface(FindDIById, this);"),
        (script,"ScriptInfo.UserPtrIdx == INDEX_NONE && ScriptInfo.Name == BindingInfo.OwnerName"),
        (script,"ScriptDataInterfaces[DataInterfaceIt]->GetVMExternalFunction(BindingInfo, nullptr, FuncBind);"),
        (store,"SetDataInterface(Info.DataInterface, VarOffset);"),
        (store,"SetDataInterfaces(SrcStore->GetDataInterfaces(), false);"),
        (store,"NameBuilder.Append(FNiagaraConstants::InternalNamespaceString);"),
        (texts[list(SOURCE_SHA)[2]],"UserPtrIdx(INDEX_NONE)"))
    if any(needle not in text for text,needle in required):raise ValueError("CURVE_STORE_SOURCE_ROUTE_CHANGED")


def load_programs(data, archive):
    expected=data["stage2_editor_supplement"]["archive_sha256"]
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:raise ValueError("CURVE_STORE_COMPILED_ARCHIVE_CHANGED")
    programs={}
    with tarfile.open(archive,"r:gz") as stream:
        for member in stream:
            if not member.isfile() or not member.name.startswith("stage2/systems/"):continue
            system=json.load(stream.extractfile(member))
            for program in system["after"]:
                key=(system["system_path"],program["path"]+"@"+program["version"])
                if key in programs:raise ValueError("CURVE_STORE_DUPLICATE_PROGRAM")
                programs[key]=program
    return programs


def join_program(effect,program,observed,ledger_program):
    if not program["source_synchronized"] or program["compile_status"]!="NCS_UpToDate" or not observed["source_synchronized"]:
        raise ValueError("CURVE_STORE_PROGRAM_NOT_FRESH")
    for name,expected in ledger_program["compiled_code_sha256"].items():
        if hashlib.sha256(program["vm_fields"].get(name,"").encode()).hexdigest()!=expected:
            raise ValueError("CURVE_STORE_COMPILED_CODE_CHANGED")
    info=[struct_fields(raw) for raw in array_entries(program["vm_fields"].get("DataInterfaceInfo",""))]
    cached=observed["cached_default_data_interfaces"]
    if len(info)!=len(cached):raise ValueError("CURVE_STORE_POSITIONAL_COUNT_CHANGED")
    bindings=[];by_owner={}
    instance=program["path"].rsplit(".",1)[0]
    names=[m["name"] for m in effect["emitters"] if m["instance"]==instance]
    # Same authorized alias rule as accepted original DI join.
    import re
    names.append(re.sub(r"_[0-9]+$","",instance.split(":",1)[-1]))
    for index,(compiled,default) in enumerate(zip(info,cached)):
        owner=json.loads(compiled["Name"])
        matching=unique_default(cached,owner,tuple(names))
        if len(matching)!=1 or matching[0]!=default:raise ValueError("CURVE_STORE_POSITIONAL_OWNER_CHANGED")
        type_fields=struct_fields(compiled["Type"])
        if default["class"] not in type_fields.get("ClassStructOrEnum",""):
            raise ValueError("CURVE_STORE_POSITIONAL_TYPE_CHANGED")
        if default["class"] not in CURVES:continue
        if int(compiled.get("UserPtrIdx","-1"))!=-1 or default["user_ptr_index"]!=-1:
            raise ValueError("CURVE_STORE_PER_INSTANCE_USER_DATA_REQUIRED")
        if default["registered_parameter_map_read"]!="None" or compiled.get("RegisteredParameterMapRead","None")!="None":
            raise ValueError("CURVE_STORE_REGISTERED_OVERRIDE_BRANCH")
        props={p["name"]:p["value_ue_text"] for p in default["properties"]["properties"]}
        if props.get("bUseLUT")!="True" or any(not props.get(n) for n in
                ("ShaderLUT","LUTMinTime","LUTMaxTime","LUTInvTimeRange","LUTNumSamplesMinusOne")):
            raise ValueError("CURVE_STORE_SELECTED_LUT_BRANCH_NOT_EXPORTED")
        domain={name:float(props[name]) for name in ("LUTMinTime","LUTMaxTime","LUTInvTimeRange","LUTNumSamplesMinusOne")}
        lut=[float(value) for value in array_entries(props["ShaderLUT"])]
        n=domain["LUTNumSamplesMinusOne"]
        if (not all(math.isfinite(x) for x in (*domain.values(),*lut)) or n<0 or n!=int(n)
                or len(lut)!=(int(n)+1)*CURVES[default["class"]][1]):
            raise ValueError("CURVE_STORE_LUT_DOMAIN_OR_LENGTH_INVALID")
        row={"effect":effect["asset_path"],"script":ledger_program["script"],"index":index,
             "compiled_owner":owner,"default_name":default["name"],"object":default["object"],
             "class":default["class"],"user_ptr_index":-1,"map_read":"None",
             "initial_store_name_expression":"FNiagaraConstants::InternalNamespaceString + '.' + " + default["name"],
             "property_text_sha256":hashlib.sha256(json.dumps(props,sort_keys=True).encode()).hexdigest(),
             "lut_domain_export_text":{name:props[name] for name in domain},"lut_value_count":len(lut),
             "lut_export_text_sha256":hashlib.sha256(props["ShaderLUT"].encode()).hexdigest(),
             "retained_vm_calls":[]}
        if not row["object"] or owner in by_owner:raise ValueError("CURVE_STORE_DEFAULT_IDENTITY_NOT_UNIQUE")
        bindings.append(row);by_owner[owner]=row
    external_rows = array_entries(program["vm_fields"].get("CalledVMExternalFunctions",""))
    observed_calls = {(json.loads(struct_fields(raw)["Name"]),
                       json.loads(struct_fields(raw)["OwnerName"])) for raw in external_rows}
    if observed_calls != {tuple(call) for call in ledger_program["external_calls"]}:
        raise ValueError("CURVE_STORE_COMPILED_CALL_INVENTORY_CHANGED")
    for raw in external_rows:
        call=struct_fields(raw);owner=json.loads(call["OwnerName"])
        if owner not in by_owner:continue
        row=by_owner[owner];function,outputs=CURVES[row["class"]]
        if json.loads(call["Name"])!=function or int(call["NumOutputs"])!=outputs or len(array_entries(call["InputParamLocations"]))!=1:
            raise ValueError("CURVE_STORE_RETAINED_SIGNATURE_CHANGED")
        row["retained_vm_calls"].append({"function":function,"outputs":outputs,"input_locations":call["InputParamLocations"]})
    return bindings


def build(data,root,defaults,programs):
    verify_source(root);records=[]
    for effect in data["effects"]:
        if effect["saved_engine"]!=VERSION:continue
        exported=defaults[effect["asset_path"]]
        stages={(s["script"]+"@"+s["version"]):s for s in exported["stages"]}
        for program in data["stage2_compiled_domain_inventory"]["per_effect"][effect["asset_path"]]["program_bindings"]:
            records.extend(join_program(effect,programs[(effect["asset_path"],program["script"])],stages[program["script"]],program))
    counts=Counter(row["class"] for row in records)
    return {"schema":"SOLUM_STAGE2_CURVE_DEFAULT_STORE_V1","status":"SOURCE_INITIAL_DEFAULT_STORE_BINDING_PROVEN",
        "records":records,"counts":dict(counts),"count":len(records),
        "retained_vm_calls":sum(len(row["retained_vm_calls"]) for row in records),
        "source_sha256":SOURCE_SHA,"scope":"WITH_EDITORONLY_DATA && !IsCooked; initially uninitialized script store; CPU ready; no subsequent overriding bind",
        "limits":["Already initialized/cooked/host-user overrides NOT_CERTIFIED", "GPU store init is not GPU upload/dispatch proof",
                  "LUT ExportText values are not exact float bits; no numerical/runtime/visual parity claim",
                  "Cache clone precedes observed export; initialization uses same DI pointer, no second curve clone"]}


def main():
    p=argparse.ArgumentParser(__doc__)
    for n in ("requirements","ue-source-root","di-archive","compiled-archive"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--write",action="store_true");a=p.parse_args()
    raw=a.requirements.read_bytes();d=json.loads(raw)
    report=build(d,a.ue_source_root,load_di_rows(d,a.di_archive),load_programs(d,a.compiled_archive))
    if a.write:d["stage2_curve_default_store_binding_v1"]=report;write_atomic(a.requirements,raw,d)
    print(json.dumps({"count":report["count"],"retained_vm_calls":report["retained_vm_calls"],"written":a.write}))


if __name__=="__main__":main()
