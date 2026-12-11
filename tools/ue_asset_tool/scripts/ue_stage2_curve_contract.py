#!/usr/bin/env python3
"""Exact shared curve graph rules and scoped native LUT source evidence.

Native signatures remain open until direct RichCurve.Eval and bindings close.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

from ue_stage2_easy_vector_contract import (
    SOURCE, VERSION, load_graphs, parameter_map_defaults, pin, properties,
    pure_contract, sha_file)
from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic


FLOAT = "GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve@" + "0" * 32
VECTOR = FLOAT.replace("FloatFromCurve", "VectorFromCurve")
SPECS = {
    FLOAT: ("60041aa857abe17e4081b3034273f78e53e943d620a4c62be9f6d5be5ef1f6fe", 11, 1, False),
    VECTOR: ("b5254572646264da6213a2a8e4b7d90fd226c83710b41df79518ccd8e81533d5", 11, 1, False),
}
NATIVE = {
    "Curve.cpp": ("Source/Niagara/Private/NiagaraDataInterfaceCurve.cpp", "dba6437fa325fe1f1d9fca58aa8e771069a0b76928ec691c196602da369ab8e2"),
    "Vector.cpp": ("Source/Niagara/Private/NiagaraDataInterfaceVectorCurve.cpp", "192bdbbc17d5dfe29fec3e233a96ea5621245d97c5650b9c13552d638cee51b0"),
    "Base.cpp": ("Source/Niagara/Private/NiagaraDataInterfaceCurveBase.cpp", "f2dffc1fbce77455d93c76cd17052a374d016804a9e4f6ee49d1c463bae92f9d"),
    "Curve.h": ("Source/Niagara/Classes/NiagaraDataInterfaceCurve.h", "1bf0c21f2c42f33f04da13667ebbe9975227a1455f5b3a945add90d5aaf51a18"),
    "Vector.h": ("Source/Niagara/Classes/NiagaraDataInterfaceVectorCurve.h", "41723d29962e56fca28ef8535daa1b6eb3586389c69c2fabd443b04606ae9427"),
    "Base.h": ("Source/Niagara/Classes/NiagaraDataInterfaceCurveBase.h", "c8f9126208f9578d32eb00b79fd31d7b9c6c9ee15e09275d86d42f97ab86a72e"),
    "Template.ush": ("Shaders/Private/NiagaraDataInterfaceCurveTemplate.ush", "432f23ce825b6a1ef29ccdf82bb05e901aa1892081fff6adfd3fb3994aa45bd9"),
}
DIRECT = {
    "RichCurve.cpp": ("../../../Source/Runtime/Engine/Private/Curves/RichCurve.cpp", "321a6724bb6807c24f10756e0bcd343ea917d762894c987528f389ed391ccf96"),
    "RichCurve.h": ("../../../Source/Runtime/Engine/Classes/Curves/RichCurve.h", "4fcc70bbd34347d2b9a2bf10aa7bf7feb45a90c1dbea7f5e282a3233a61e7244"),
    "RealCurve.cpp": ("../../../Source/Runtime/Engine/Private/Curves/RealCurve.cpp", "806cae9af234a587464226f8b5322988929752313a8b8a84f0c1bbb70406d179"),
    "RealCurve.h": ("../../../Source/Runtime/Engine/Classes/Curves/RealCurve.h", "01a9e082d6a65c2c0a18cefa0e06cd191c7af43e7d7416358c6f0a23e491cd86"),
    "CurveEvaluation.h": ("../../../Source/Runtime/Engine/Public/Curves/CurveEvaluation.h", "ad70388dc46bfa33ebd5af6cb2d2ea5143f785c018df16cfe0fec35de81a942a"),
    "CurveEvaluation.cpp": ("../../../Source/Runtime/Engine/Private/Curves/CurveEvaluation.cpp", "b416d67129410cee41be1ed1e86618d294ca99db96f515f790ee35214fda75da"),
    "ExecutionStore.cpp": ("Source/Niagara/Private/NiagaraScriptExecutionParameterStore.cpp", "bee9e0bd75b9130abeefcd93fc597756342422b60ddeaa59d89e1ea4e243dcf2"),
    "NiagaraScript.cpp": SOURCE["NiagaraScript.cpp"],
}


def verify_direct_sources(root):
    bodies = {}
    for name, (relative, expected) in DIRECT.items():
        path = root / relative
        if sha_file(path) != expected:
            raise ValueError("CURVE_DIRECT_SOURCE_HASH_CHANGED:" + name)
        bodies[name] = path.read_text()
    needles = {
        "RichCurve.cpp": ("DefaultValue == MAX_flt ? InDefaultValue : DefaultValue", "InTime >= Keys[middle].Time", "UE::Curves::EvalForTwoKeys(Keys[first - 1], Keys[first], InTime)", "return InterpVal+CycleValueOffset;"),
        "RealCurve.cpp": ("FMath::FloorToInt((MaxTime - InTime) / Duration)", "CycleCount = FMath::Abs(CycleCount);"),
        "CurveEvaluation.cpp": ("if (IsItNotWeighted(Key1,Key2))", "double Results[3];", "for (double Result : Results)", "NewInterp = Results[0];", "Coeff[3] != 0.0", "UE_DOUBLE_SMALL_NUMBER * UE_DOUBLE_SMALL_NUMBER"),
        "ExecutionStore.cpp": ("ParameterName = Info.RegisteredParameterMapRead;", "SetDataInterface(Info.DataInterface, VarOffset);", "SetDataInterfaces(SrcStore->GetDataInterfaces(), false);"),
        "NiagaraScript.cpp": ("Src->CopyTo(DI);", "ScriptInfo.UserPtrIdx == INDEX_NONE && ScriptInfo.Name == BindingInfo.OwnerName"),
    }
    if any(needle not in bodies[name] for name, values in needles.items() for needle in values):
        raise ValueError("CURVE_DIRECT_SOURCE_RULE_CHANGED")
    return DIRECT


def bezier_reference(points, alpha):
    """De Casteljau ordering fixture; Python arithmetic is not UE float-bit proof."""
    a, b, c, d = points
    ab, bc, cd = a+(b-a)*alpha, b+(c-b)*alpha, c+(d-c)*alpha
    abc, bcd = ab+(bc-ab)*alpha, bc+(cd-bc)*alpha
    return abc+(bcd-abc)*alpha


def cubic_reference(coefficients, nearly_zero_tolerance, double_small):
    """Finite Cardano fixture. Source math constants are explicit, not guessed."""
    if not all(math.isfinite(v) for v in (*coefficients, nearly_zero_tolerance, double_small)) or nearly_zero_tolerance < 0 or double_small <= 0:
        raise ValueError("CURVE_DIRECT_REFERENCE_INVALID")
    c0,c1,c2,c3 = coefficients
    denominator = c3 if c3 != 0 else double_small*double_small
    a,b,c = c2/denominator,c1/denominator,c0/denominator
    p = (-a*a/3+b)/3
    q = (2*a*a*a/27-a*b/3+c)/2
    cube = p*p*p
    discriminant = q*q+cube
    cbrt = lambda x: math.copysign(abs(x)**(1/3),x)
    if abs(discriminant) <= nearly_zero_tolerance:
        roots = [0.] if abs(q) <= nearly_zero_tolerance else [2*cbrt(-q),-cbrt(-q)]
    elif discriminant < 0:
        phi = math.acos(-q/math.sqrt(-cube))/3
        t = 2*math.sqrt(-p)
        roots = [t*math.cos(phi),-t*math.cos(phi+math.pi/3),-t*math.cos(phi-math.pi/3)]
    else:
        sd = math.sqrt(discriminant)
        roots = [cbrt(sd-q)-cbrt(sd+q)]
    return [root-a/3 for root in roots]


def weighted_root_reference(roots):
    """Do not fabricate uninitialized third slot when source returns two roots."""
    if not all(math.isfinite(v) for v in roots):
        raise ValueError("CURVE_DIRECT_REFERENCE_INVALID")
    if len(roots) == 1:
        return roots[0]  # source does not clamp the single result
    if len(roots) == 2:
        raise ValueError("CURVE_WEIGHTED_UNINITIALIZED_RESULT_SLOT_UNKNOWN")
    if len(roots) != 3:
        raise ValueError("CURVE_DIRECT_REFERENCE_INVALID")
    return max((value for value in roots if 0 <= value <= 1),default=0.)


def rich_curve_reference(keys, time, default=None, incoming_default=0., pre="Constant", post="Constant", nearly_zero_tolerance=None):
    """Finite unweighted source fixture; tolerance must be supplied explicitly.

    Keys dictionaries carry time,value,mode,leave,arrive,weight_mode. None default
    means source MAX_flt sentinel. Weighted coefficients are source-inventoried,
    not silently executed by this bounded reference.
    """
    values = [time,incoming_default] + ([] if default is None else [default])
    values += [v for key in keys for v in (key["time"],key["value"],key.get("leave",0.),key.get("arrive",0.))]
    if nearly_zero_tolerance is None or not math.isfinite(nearly_zero_tolerance) or nearly_zero_tolerance < 0 or not all(math.isfinite(v) for v in values):
        raise ValueError("CURVE_DIRECT_REFERENCE_INVALID")
    if any(a["time"] > b["time"] for a,b in zip(keys,keys[1:])):
        raise ValueError("CURVE_DIRECT_REFERENCE_UNSORTED_KEYS")
    if pre not in ("Constant","Linear","Cycle","CycleWithOffset","Oscillate","None") or post not in ("Constant","Linear","Cycle","CycleWithOffset","Oscillate","None"):
        raise ValueError("CURVE_DIRECT_REFERENCE_INVALID")
    if not keys:
        return incoming_default if default is None else default
    offset = 0.
    first,last = keys[0],keys[-1]
    side = pre if time <= first["time"] else post if time >= last["time"] else None
    if len(keys) >= 2 and side not in (None,"Linear","Constant"):
        minimum,maximum = first["time"],last["time"]
        duration,initial = maximum-minimum,time
        count = 0
        if time > maximum or time < minimum:
            if duration == 0:
                raise ValueError("CURVE_DIRECT_ZERO_DURATION_CYCLE_UNKNOWN")
            if time > maximum:
                count = math.floor((maximum-time)/duration)
                time += duration*count
            else:
                count = math.floor((time-minimum)/duration)
                time -= duration*count
        if time == maximum and initial < minimum: time = minimum
        if time == minimum and initial > maximum: time = maximum
        count = abs(count)
        if side == "CycleWithOffset": offset = (first["value"]-last["value"] if initial <= minimum else last["value"]-first["value"])*count
        elif side == "Oscillate" and count%2: time = minimum+(maximum-time)
    if len(keys) == 1:
        result = first["value"]
    elif time <= first["time"] or time >= last["time"]:
        before = time <= first["time"]
        a,b = (first,keys[1]) if before else (last,keys[-2])
        dt = b["time"]-a["time"]
        mode = pre if before else post
        result = a["value"] if mode != "Linear" or abs(dt) <= nearly_zero_tolerance else (b["value"]-a["value"])/dt*(time-a["time"])+a["value"]
    else:
        index = next(i for i in range(1,len(keys)) if time < keys[i]["time"])
        a,b = keys[index-1],keys[index]
        dt = b["time"]-a["time"]
        alpha = (time-a["time"])/dt
        if a.get("mode","Linear") == "Constant": result = a["value"]
        elif a.get("mode","Linear") == "Linear": result = a["value"]+(b["value"]-a["value"])*alpha
        elif a.get("weight_mode","None") in ("None","Arrive") and b.get("weight_mode","None") in ("None","Leave"):
            result = bezier_reference((a["value"],a["value"]+a.get("leave",0.)*dt/3,b["value"]-b.get("arrive",0.)*dt/3,b["value"]),alpha)
        else: raise ValueError("CURVE_DIRECT_WEIGHTED_REFERENCE_NOT_EXECUTED")
    return result+offset


def verify_graph(data, item, graph):
    vector = item == VECTOR
    op, usage = (10, 5) if vector else (5, 6)
    emitter, particle, system, begin = (6, 7, 8, 9) if vector else (7, 8, 9, 10)
    nodes = graph["nodes"]
    if len(nodes) != 11 or properties(nodes[op]).get("OpName") != "Numeric::Mul":
        raise ValueError("CURVE_GRAPH_OPERATOR_CHANGED")
    di = "VectorCurve" if vector else "FloatCurve"
    signature = "SampleVectorCurve" if vector else "SampleCurve"
    props = properties(nodes[3])
    if (props.get("FunctionScript") != "None" or
            'Name="' + signature + '"' not in props.get("Signature", "") or
            nodes[usage]["class"] != "NiagaraNodeUsageSelector"):
        raise ValueError("CURVE_GRAPH_NATIVE_SIGNATURE_CHANGED")
    for index, name, links in (
            (0, "Value", [f"{op}:2"]), (2, "Module." + di, ["3:0"]),
            (2, "Module.CurveIndex", ["3:1"]), (2, "Module.Scale Curve", [f"{op}:1"]),
            (3, "VectorCurve" if vector else "Curve", ["2:1"]),
            (3, "X", ["2:2"]), (3, "Value", [f"{op}:0"]),
            (op, "A", ["3:2"]), (op, "B", ["2:4"]),
            (usage, "float if Particle", [f"{particle}:1"]),
            (usage, "float if Emitter", [f"{emitter}:1"]),
            (usage, "float if System", [f"{system}:1"]),
            (usage, "float", ["2:5"]),
            (emitter, "Emitter.NormalizedLoopAge", [f"{usage}:1"]),
            (particle, "Particles.NormalizedAge", [f"{usage}:0"]),
            (system, "Engine.System.Age", [f"{usage}:2"]),
            (4, "Input", ["2:3"])):
        pin(nodes, index, name, links)
    if 'Name="Begin Defaults"' not in properties(nodes[begin]).get("Input", ""):
        raise ValueError("CURVE_GRAPH_DEFAULT_CONTEXT_CHANGED")
    defaults, map_sha = parameter_map_defaults(data, graph, (2, emitter, particle, system))
    expected = {
        "Module." + di: ("", ["4:0"]),
        "Module.CurveIndex": ("0.000", [f"{usage}:3"]),
        "Module.Scale Curve": ("1.000,1.000,1.000" if vector else "1.000000", []),
        "Emitter.NormalizedLoopAge": ("0.000000", []),
        "Particles.NormalizedAge": ("0.000000", []),
        "Engine.System.Age": ("0.000000", []),
    }
    if defaults != expected:
        raise ValueError("CURVE_GRAPH_TYPED_DEFAULT_ASSOCIATION_CHANGED")
    return map_sha


def verify_sources(root):
    sources = dict(NATIVE)
    for name in ("NiagaraNodeUsageSelector.cpp", "NiagaraEditorCommon.cpp", "NiagaraNodeParameterMapGet.cpp"):
        sources[name] = SOURCE[name]
    bodies = {}
    for name, (relative, expected) in sources.items():
        path = root / relative
        if sha_file(path) != expected:
            raise ValueError("CURVE_SOURCE_HASH_CHANGED:" + name)
        bodies[name] = path.read_text()
    if ("#if 0" not in bodies["Curve.cpp"] or
            "SampleCurveInternal<UseLUT>(XParam.Get())" not in bodies["Curve.cpp"] or
            "BindingInfo.GetNumOutputs() == 3" not in bodies["Vector.cpp"] or
            'TEXT("SampleVectorCurve")' not in bodies["Vector.cpp"] or
            "return Curve.Eval(X);" not in bodies["Curve.cpp"] or
            "return FVector(XCurve.Eval(X), YCurve.Eval(X), ZCurve.Eval(X));" not in bodies["Vector.cpp"] or
            "return (T - LUTMinTime) * LUTInvTimeRange;" not in bodies["Base.h"] or
            "return StaticInputFloat[{ParameterName}_LUTOffset + index];" not in bodies["Template.ush"]):
        raise ValueError("CURVE_NATIVE_SOURCE_RULE_CHANGED")
    return sources


def lut_reference(values, channels, minimum, inverse, n, time, gpu=False):
    """Finite-input test reference only; not a SOLUM sampler implementation."""
    if channels not in (1, 3) or not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError("CURVE_REFERENCE_INVALID_LAYOUT")
    if len(values) != channels * (n + 1) or not all(math.isfinite(x) for x in (minimum, inverse, time, *values)):
        raise ValueError("CURVE_REFERENCE_INVALID_DOMAIN_OR_DATA")
    normalized = (time - minimum) * inverse
    r = max(0.0, min(1.0, normalized)) * n if gpu else max(0.0, min(float(n), normalized * n))
    a = math.floor(r) if gpu else math.trunc(r)
    b = min(a + 1, n)
    fraction = r - a
    return tuple(values[a * channels + i] + fraction *
                 (values[b * channels + i] - values[a * channels + i]) for i in range(channels))


def build(data, graphs, root):
    sources = verify_sources(root)
    sources.update(verify_direct_sources(root))
    for item in SPECS:
        map_sha = verify_graph(data, item, graphs[item])
        vector = item == VECTOR
        rule = pure_contract(
            "Caller parameter-map DI receiver, float Module.CurveIndex, " +
            ("float3" if vector else "float") + " Module.Scale Curve",
            "Current map overrides fallback. DI fallback=DefaultCurve typed object; Scale Curve=" +
            ("(1,1,1)" if vector else "1") + "; CurveIndex default selected by usage from Begin Defaults map, zero only if that map input absent",
            "Particle usage→Particles.NormalizedAge, Emitter→Emitter.NormalizedLoopAge, System→Engine.System.Age; explicit CurveIndex bypasses fallback; no own clock",
            ("SampleVectorCurve" if vector else "SampleCurve") +
            "(receiver,CurveIndex) then componentwise multiply by Scale Curve; DI sampler remains required child",
            "Sample input follows selected curve domain. System Age is time, not normalized particle lifetime; scale units caller-owned",
            "Value " + ("float3 XYZ" if vector else "float"))
        rule["resource_binding"] = "Module DI receiver overrides typed DefaultCurve; exact node-to-native class/signature and persistent default pins verified; compiled per-owner object/override binding is separate required evidence"
        rule["pin_map_sha256"] = map_sha
        refs = ["UE_EDITOR_GRAPH_SHA256:" + SPECS[item][0], "CURRENT_PIN_MAP_SHA256:" + map_sha]
        refs += [relative + ":sha256=" + sha for relative, sha in sources.values()]
        publish_version_proof(data, item, VERSION, rule, refs,
                              ["test_ue_stage2_curve_contract.py:source_and_negative_mutations"],
                              "ue_stage2_curve_contract_v1")
    data["stage2_curve_sampling_contract"] = {
        "status": "LUT_SOURCE_RULE_PROVEN_DIRECT_EVAL_SOURCE_REVIEWED_MATH_AND_SELECTED_BINDINGS_OPEN",
        "version": VERSION,
        "source_refs": [relative + ":sha256=" + sha for relative, sha in {**NATIVE,**DIRECT}.values()],
        "cpu": "r=clamp((time-min)*samplerInputInverse*N,0,N); A=trunc(r),B=A<N?A+1:A,t=r-A; lerp interleaved samples with stride1/3; current scalar SIMD branch is disabled #if0",
        "gpu": "r=saturate((time-min)*samplerInputInverse)*N; A=floor(r),B=min(A+1,N),t=frac(r); lerp stride1/3; user DI dedicated buffer otherwise StaticInputFloat[LUTOffset+index]",
        "binding": "CPU scalar external SampleCurve1→1, vector SampleVectorCurve1→3; TCurveUseLUTBinder selects current DI.bUseLUT; actual instance/override and GPU storage selection remain required",
        "edge_cases": "N is sample count MINUS ONE; N0 with one scalar/XYZ sample valid. Empty array is distinct. Single-key zero-width domain/nonfinite backend behavior not replaced with invented guard. LUT/domain are sampler inputs, NOT an unconditional byte-identical clone of saved source data",
        "direct_eval": {
            "status": "PINNED_OUTER_AND_INTERPOLATION_ALGORITHM_REVIEWED_NOT_FULL_NUMERICAL_CERTIFICATION",
            "ranges": "RichCurve.cpp1073-1225; RichCurve.h300; RealCurve.cpp5-31; CurveEvaluation.cpp10-278; CurveEvaluation.h25-35",
            "outer": "Remap time before evaluation; N0 uses DefaultValue unless MAX_flt then incoming default0; N1 uses first key. Pre/post Linear uses endpoint secant with NearlyZero(DT) endpoint fallback, not tangent. Interior search advances on time>=keyTime; add CycleValueOffset after interpolation",
            "cycle": "Floor-based signed cycle count, exact endpoint correction, abs(count); CycleWithOffset signed endpoint delta*count; Oscillate reflects on odd count; no invented zero-duration guard",
            "interpolation": "Diff<=0 or left Constant returns left value; left Linear lerps. Otherwise unweighted iff left weightmode None/Arrive AND right None/Leave; cubic P1=P0+leftLeave*Diff/3,P2=P3-rightArrive*Diff/3, De Casteljau repeated lerp. TangentMode IsWeighted helper is NOT called by EvalForTwoKeys",
            "weighted": "atan tangent and sin/cos form control point offsets. Unweighted side uses sqrt(Diff^2+(tangent*Diff)^2)/3, weighted side saved weight. Normalize control X to domain, BezierToPower then subtract Alpha constant, Cardano SolveCubic. Single root accepted without clamp; otherwise maximum root within[0,1], fallback0",
            "root_solver": "Leading coefficient0 substitutes UE_DOUBLE_SMALL_NUMBER squared. D≈0 Q≈0→1root, D≈0 Qnot≈0→2roots, D<0→3real roots, else1. Resubtract A/3. Math tolerances/constants/platform float behavior remain unverified",
            "two_root_unknown": "Weighted caller Results[3] is uninitialized; SolveCubic2 populates only2 but range-for visits3. Reference rejects this branch rather than fabricating missing slot. This is source branch inventory, not a measured runtime defect",
            "references": "Finite unweighted/cycle and Cardano/root-selection fixtures only; Python precision is not UE float-bit parity; weighted full sampling/nonfinite behavior remains unexecuted",
        },
        "copy_binding_route": {
            "status": "PINNED_ROUTE_INVENTORY_INSTANCE_VALUES_AND_BASE_COPY_OPEN",
            "ranges": "NiagaraScript.cpp2568-2577,2694-2725,1409-1445,1586-1623; ExecutionStore.cpp248-271,314-336,356-386; Curve.cpp66-81; Vector.cpp116-137; Base.cpp97-117,152-175",
            "defaults": "Alias-resolved compile DI info→ObjectNameMap resolved object clone via NewObject/Src.CopyTo; unresolved object uses type CDO clone. Execution param uses RegisteredParameterMapRead else InternalNamespace+'.'+Info.Name, AddParameter offset then SetDataInterface",
            "instance": "ExecutionReady per target→instance SetParameterDataArray/SetDataInterfaces/SetUObjects; null store empties. Default external bind needs retained function OwnerName match AND UserPtrIdx INDEX_NONE, then indexed DI.GetVMExternalFunction",
            "clone_branch": "Base CopyToInternal copies bUseLUT,ShaderLUT,N plus exposure/editor optimize fields; no explicit min/max/inverse copy in this function. Scalar/Vector copy key curves; WITH_EDITORONLY_DATA calls UpdateLUT which updates time ranges and rebuilds/optimizes or supplies default LUT. Cooked copy/domain/base/serialization route requires separate authority; no cooked bug asserted",
        },
        "remaining": ["Math default tolerances/constants and platform semantics; weighted two-root uninitialized result slot; nonfinite/degenerate branches", "exact selected graph owner→compiled default/override DI and LUT resource binding, base CopyTo/store binding propagation and cooked domain route", "original UE5.0 behavior boundary"],
        "limits": "Native signatures NOT promoted to full PROVEN. Graph rule is local; dependency closure controls strict progress. Host reference is not GPU/runtime/visual parity",
    }
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    updated = build(data, load_graphs(data, args.archive, SPECS), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, updated)
    print_status(updated)
    print("CURVE_NATIVE_FULL_RULE=OPEN; OWNER=CurveSamplingAndBinding; REASON=MATH_BRANCH_AND_SELECTED_BINDING_AUTHORITY_OPEN; SOURCE_CPP_ACQUIRED_VERIFIED; ACTION=KEEP_NATIVE_SIGNATURES_UNPROMOTED")


if __name__ == "__main__":
    main()
