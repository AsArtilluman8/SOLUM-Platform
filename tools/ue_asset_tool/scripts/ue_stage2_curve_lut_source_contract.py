#!/usr/bin/env python3
"""Selected UE5.1.1 default LUT contracts, not actual GPU/visual execution."""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_curve_contract as prior
import ue_stage2_curve_default_store as binding
from ue_stage2_easy_vector_contract import pure_contract
from ue_stage2_status_ready import derive, publish_version_proof, write_atomic

COLOR = {
    "Source/Niagara/Private/NiagaraDataInterfaceColorCurve.cpp":"fd77746b89c7a378e8471e6fbc5d907a694387e526e9279786b38b5cc4e09092",
    "Source/Niagara/Classes/NiagaraDataInterfaceColorCurve.h":"31e50da2b553ec07126fae05827385ec624606c2c08b225b7a7d696c044b754b",
}


def verify_source(root):
    prior.verify_sources(root)
    for name,sha in COLOR.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:
            raise ValueError("CURVE_LUT_COLOR_SOURCE_CHANGED:"+name)
    for klass,(function,channels) in binding.CURVES.items():
        name=klass.rsplit('.',1)[-1]
        body=(root/"Source/Niagara/Private"/(name+".cpp")).read_text()
        header=(root/"Source/Niagara/Classes"/(name+".h")).read_text()
        required=('SampleCurveName(TEXT("'+function+'"))',
            "FunctionInfo.DefinitionName == SampleCurveName",
            "BindingInfo.GetNumInputs() == 1 && BindingInfo.GetNumOutputs() == "+str(channels),
            "TCurveUseLUTBinder<NDI_FUNC_BINDER(",
            "FMath::Clamp(NormalizeTime(X) * LUTNumSamplesMinusOne")
        if any(needle not in body for needle in required) or "CurveLUTNumElems = "+str(channels) not in header:
            raise ValueError("CURVE_LUT_CLASS_DISPATCH_CHANGED:"+klass)
        if "GetCurveNumElems() const override { return CurveLUTNumElems; }" not in header or "GetCurveSampleFunctionName() const override { return SampleCurveName; }" not in header:
            raise ValueError("CURVE_LUT_GPU_ACCESSOR_CHANGED:"+klass)
    base=(root/prior.NATIVE["Base.cpp"][0]).read_text()
    template=(root/prior.NATIVE["Template.ush"][0]).read_text()
    required=((base,'ParamInfo.IsUserParameter() ? TEXT("1") : TEXT("0")'),
        (base,"bUsedByGPU && DataInterfaceInfo.IsUserDataInterface() == false"),
        (base,"LUTOffset = StaticBuffers.AddGpuData(ShaderLUT);"),
        (base,"Parameters->InvTimeRange = DIProxy.LUTInvTimeRange;"),
        (base,"Parameters->CurveLUTNumMinusOne = DIProxy.CurveLUTNumMinusOne;"),
        (template,"IndexA = floor(RemappedTime);"),
        (template,"IndexB = min(IndexA + 1, {ParameterName}_CurveLUTNumMinusOne);"),
        (template,"return {ParameterName}_CurveLUT[index];"),
        (template,"return StaticInputFloat[{ParameterName}_LUTOffset + index];"),
        (template,"IndexA *= {NumElements};"))
    if any(needle not in body for body,needle in required):raise ValueError("CURVE_LUT_GPU_TEMPLATE_CHANGED")


def rule(klass, records, external):
    function,channels=binding.CURVES[klass]
    result=pure_contract("Finite sample time X, initialized curve LUT with "+str(channels)+" interleaved channels; MinTime/InvTimeRange/N and receiver identity",
        "Selected original UE5.1.1 cached-default objects all bUseLUT=True, no registered MapRead, UserPtr=-1. Source branch: initial Editor script store, CPU ready, no subsequent overriding binding. Missing/overridden/direct/cooked/previously initialized instance is NOT certified",
        "CPU external dispatch requires exact "+function+" name, one VM input and "+str(channels)+" outputs; binder selects LUT=True for these receivers. GPU GetFunctionHLSL accepts exact sample name, template channel count from class accessor",
        "CPU r=clamp((X-MinTime)*InvTimeRange*N,0,N); A=trunc(r); B=(A<N?A+1:A); alpha=r-A. Read interleaved A*C+c/B*C+c and lerp. GPU r=saturate((X-MinTime)*InvTimeRange)*uint(N); A=floor(r),B=min(A+1,N),alpha=frac(r); same channel stride. Floating-point bit-equivalence CPU/GPU is not asserted",
        "Caller-owned curve time domain; RGBA remains linear-color typed data without gamma conversion/premultiplication/clamp of sampled values",
        function+" sampled "+str(channels)+" channels")
    result.update(resource_binding="Source compile clones DI BEFORE observed export. Execution-ready AddScriptParams sets the SAME cached DI pointer into indexed store; instance store copies DI pointers. Exact positional compiled-info/owner/type/default and retained VM arity verified. GPU macro UseStaticBuffer=1 reads dedicated CurveLUT; macro0 reads StaticInputFloat[LUTOffset+index]; IsUserParameter shader predicate and IsUserDataInterface cache predicate remain distinct",
        ordering=result["ordering"]+"; native default function binding matches compile-info OwnerName and UserPtr=-1 at the same store index",
        state="LUT/domain are intrinsic receiver state; GPU CacheStaticBuffers resets offset, adds shared GPU data only bUsedByGPU && !IsUserDataInterface, marks dirty on offset change; proxy captures domain/N/offset. No final RGB caching",
        side_effects="Sampler itself reads LUT, writes VM outputs, no spawn/map/event/RNG. GPU resource preparation/dirty/proxy update is separate from successful dispatch; no physical upload claim",
        typed_external_inputs="Current X, actual initialized receiver/override and backend buffers supplied by source owners. Serialized ExportText LUT is rounded decimal, not original float bits; binary numerical parity remains separate. GPU static/dedicated storage classification and upload/dispatch, cooked or changed stores require independent proof",
        saved_consumers=records,
        proof_scope="PARAMETRIC_SOURCE_DEFAULT_LUT_NOT_RUNTIME_PARITY",
        precision_limit="EXPORTED_DECIMAL_INPUTS_NOT_FLOAT_BIT_PARITY",
        execution="NOT_TESTED")
    if external:
        result["saved_consumers"]=[r for r in records if r["retained_vm_calls"]]
        result["outputs"]+="; retained VM function/owner records only, not all default DI entries or fragment invocations"
    return result


def build(data,root,report):
    verify_source(root)
    if report["status"]!="SOURCE_INITIAL_DEFAULT_STORE_BINDING_PROVEN":raise ValueError("CURVE_LUT_BINDING_NOT_PROVEN")
    refs=["UE5.1.1:"+name+":sha256="+sha for name,sha in {**binding.SOURCE_SHA,**COLOR}.items()]
    refs += ["UE5.1.1:"+path+":sha256="+sha for path,sha in prior.NATIVE.values()]
    refs += ["DI_ARCHIVE:"+data["stage2_di_default_binding_closure"]["di_archive_sha256"],
             "COMPILED_ARCHIVE:"+data["stage2_editor_supplement"]["archive_sha256"]]
    for klass,(function,channels) in binding.CURVES.items():
        records=[r for r in report["records"] if r["class"]==klass]
        for key,external in (("COMPILED_DI_CLASS::"+klass,False),("COMPILED_EXTERNAL_FUNCTION::"+function,True)):
            row=data["stage2_active_dependency_worklist"]["items"][key]
            selected=[r for r in records if not external or r["retained_vm_calls"]]
            expected={e["asset_path"] for e in data["effects"] if e["saved_engine"]==binding.VERSION and e["asset_path"] in row["effect_refs"]}
            if not selected or {r["effect"] for r in selected}!=expected:raise ValueError("CURVE_LUT_CONSUMER_SCOPE_CHANGED:"+key)
            publish_version_proof(data,key,binding.VERSION,rule(klass,records,external),refs,
                ["tools/ue_asset_tool/tests/test_ue_stage2_curve_default_store.py","tools/ue_asset_tool/tests/test_ue_stage2_curve_lut_source_contract.py"],"ue_stage2_curve_lut_source_contract_v1")
    data["stage2_curve_default_store_binding_v1"]=report
    return derive(data)


def main():
    p=argparse.ArgumentParser(__doc__)
    for n in ("requirements","ue-source-root","di-archive","compiled-archive"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--write",action="store_true");a=p.parse_args();raw=a.requirements.read_bytes();d=json.loads(raw)
    before=d["stage2_status_ready_v1"]["proven_effect_links"]
    report=binding.build(d,a.ue_source_root,binding.load_di_rows(d,a.di_archive),binding.load_programs(d,a.compiled_archive))
    result=build(d,a.ue_source_root,report)
    if a.write:write_atomic(a.requirements,raw,result)
    print(json.dumps({"before":before,"after":result["stage2_status_ready_v1"]["proven_effect_links"],"written":a.write}))


if __name__=="__main__":main()
