#!/usr/bin/env python3
"""Exact UE5.1.1 cone/sphere intersection graph; source-only, dry-only."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
KEY = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Math/CalculateRandomPointInConeSphereIntersection.CalculateRandomPointInConeSphereIntersection@E642C37745162FB66794119ED368CDF7"
SPECS = {KEY:("a0d3037ebe6ac9b1391badd4a0778e199eb9cd1061a35a4f991f2c48f43fe89e",66,8,False)}
PROJECTION_SHA = "4fc7127213648169a27a7e739f42f6a2d7f28372b58420ff5ddb11cbe0ac9d8f"
QUAT = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/MultiplyVectorWithQuaternion.MultiplyVectorWithQuaternion@"+"0"*32
CHILDREN = (shared.FIND_QUAT,QUAT,shared.V2_RANDOM_FLOAT,shared.ANGLE_UNITS)
DEFAULT_SOURCE_NAMES = ("EdGraphSchema_Niagara.cpp","INiagaraEditorTypeUtilities.h","NiagaraEditorModule.cpp")
ANGLE_MAP = {"NewEnumerator0":"Degrees","NewEnumerator1":"Normalized Angle (0-1)","NewEnumerator2":"Radians"}


def verify_graph(graph):
    if graph["script_path"]+"@"+graph["requested_version"] != KEY.split("::",1)[1]:
        raise ValueError("CONE_SPHERE_GRAPH_VERSION_CHANGED")
    if (graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or
            graph.get("resolved_version") != "E642C37745162FB66794119ED368CDF7"):
        raise ValueError("CONE_SPHERE_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest=hashlib.sha256(json.dumps(wrapper.projection(graph),sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if len(graph["nodes"])!=66 or digest!=PROJECTION_SHA:
        raise ValueError("CONE_SPHERE_GRAPH_SEMANTICS_CHANGED")


def verify_source(directory):
    wrapper.verify_source(directory)
    shared.verify_arithmetic_source(directory)
    for name in DEFAULT_SOURCE_NAMES:
        relative,digest=shared.SOURCE[name]
        if shared.sha_file(directory/relative)!=digest:
            raise ValueError("CONE_SPHERE_DEFAULT_SOURCE_CHANGED:"+name)
    checks={
        "EdGraphSchema_Niagara.cpp":('Pin->DefaultValue.IsEmpty() == false','if (bNeedsValue && bHasValue == false)','FNiagaraEditorUtilities::ResetVariableToDefaultValue(Var);'),
        "NiagaraEditorUtilities.cpp":('TypeEditorUtilities->CanProvideDefaultValue()','ScriptStruct->InitializeDefaultValue(Variable.GetData());'),
        "INiagaraEditorTypeUtilities.h":('virtual bool CanProvideDefaultValue() const override { return false; }',),
        "NiagaraEditorModule.cpp":('RegisterTypeUtilities(FNiagaraTypeDefinition::GetFloatDef(), MakeShareable(new FNiagaraEditorFloatTypeUtilities()));',),
        "NiagaraEditorCommon.cpp":('TEXT("pow(max(0, {0}),{1})")','TEXT("acos({0})")','TEXT("sin({0})")','TEXT("cos({0})")','TEXT("cross({0},{1})")','TEXT("normalize({0})")','TEXT("{0} / {1}")'),
        "NiagaraHlslTranslator.cpp":('OutputHlsl = IOInfo.HlslSnippet;','Outputs.Add(AddBodyChunk(GetUniqueSymbolName(IOInfo.Name), OutputHlsl, OutputType, Inputs));')}
    for name,needles in checks.items():
        text=(directory/shared.SOURCE[name][0]).read_text()
        if any(x not in text for x in needles):
            raise ValueError("CONE_SPHERE_SOURCE_RULE_CHANGED:"+name)


def radius_reference(distribution,random_position,sample):
    """Formula only; sample is supplied from selected child, not generated here."""
    d=max(distribution,0)
    return d if not random_position or d==1 else math.pow(max(0,sample),0.333333)


def angle_to_radians_reference(value,selected_unit):
    """Known selected child case only; missing caller binding is not a default."""
    if selected_unit=="Degrees":
        return (math.pi/180)*value
    if selected_unit=="Normalized Angle (0-1)":
        return (math.pi/180)*(value*360)
    if selected_unit=="Radians":
        return value
    raise ValueError("CONE_SPHERE_ANGLE_INPUT_BINDING_REQUIRED")


def local_direction_reference(cos_theta,phi,flattened):
    """Graph acos→sin/cos reconstruction retained; no hidden domain clamp."""
    theta=math.acos(cos_theta)
    v=(math.sin(theta)*math.cos(phi),math.sin(theta)*math.sin(phi),math.cos(theta))
    return tuple(x/v[2] for x in v) if flattened else v


def contract(graph):
    rule=shared.pure_contract(
        "ConeAxisfloat3,Anglefloat,Scalefloat,Seedint32,ConeDistributionfloat,RadialAnglefloat,InnerAnglefloat; caller EnableRandomPosition/FlattenedEndcaps/ConeAxisRotation staticbools plus matching typed propagatedAngleInput/EvaluationType/FixedRandomSeed/OverrideSeed/RandomnessMode",
        "Input VarData defaults Axis+Z,Angle14,Scale10,Seed0,Distribution1,RadialAngle360,InnerAngle0; empty unlinked FLOAT defaults0 via schema reset/registeredfloatutility/FNiagaraFloat.Value0, not operator catalogue. Calls22/36 SERIALIZE normalizedturns→radians but Angle Input is source-propagated: matching caller name+type replaces it; propagation clears value BEFORE search, so missing match does NOT prove retained serializeddefault. Call61 has NO propagation: fixed degrees→turns. RNG child pin defaults likewise are not authority over four propagated caller controls",
        "RandomPosition true selects child angular samples and radius select; false uses convertedhalfAngle DIRECTLY as acos input, clampedradialAngle as phi and d as radius. AxisRotation and FlattenedEndcaps remain independent compile branches; runtime d==1 Select is not a promise of skipped RNG invocation",
        "a=AngleUnitConverter(Angle*.5,selectedTypedCallerAngleInput,Radians); az=clamp(AngleUnitConverter(RadialAngle,selectedTypedCallerAngleInput,Radians),0,TWO_PI); h=degreesToTurns(InnerAngle*.5); zmax=cos((1-h)*TWO_PI); d=max(Distribution,0). Source children38sample[cos(a),zmax],40sample[0,az],10sample[d,1]. theta=acos(RandomPosition?sample38:a); phi=RandomPosition?sample40:az; v=cos(theta)*Z+sin(theta)*(cos(phi)*X+sin(phi)*Y). Flatten true v/=dot(Z,v) using emitted Numeric::Div HLSL. Radius true=(d==1?d:pow(max(0,sample10),.333333)),false=d; base=radius*v. AxisRotation true rotatesbase by FindQuatBetween(+Z,ConeAxis) then MultiplyVectorQuat. ConeVector=selectedbase*Scale; Normal=normalize(selectedbase); Tangent=cross(cross(Normal,AxisRotation?ConeAxis:+Z),Normal)",
        "Source angle enum bindings, NOT inferred degrees from labels. Scale multiplies outputvector only; defaultConeAxis not silently substituted for calleraxis; radius exponent literal0.333333, not exact1/3",
        "ConeVectorfloat3,ConeNormalfloat3,ConeTangentfloat3. Tangent is NOT normalized; no output state/write")
    rule.update(
        rng="Three authored V2RangeFloat calls for radius/cosangle/azimuth; per-output/static pruning and runtime Select/compiler scheduling remain actual compiled callsite requirements. Child typed seeds/context/history remain authority; no guessed draw count/order or backend-identical stream",
        time="Pure graph invoked in caller stage, no own particle lifecycle or clock",
        space="Canonical basis XYZ, optional proven quaternion rotation to suppliedConeAxis. No world/local transform inserted; caller defines coordinateframe",
        state="No map writes or cached point; selected child RNG stream/counters remain external inputs",
        side_effects="Selected child RNG effects only; no particle spawn,events or renderer commands",
        resource_binding="Exact8authored child calls resolve4unique proven owners; selected graph conversion/pin types retained, noresourceDI",
        typed_external_inputs="Actual caller values/overrides/staticbools; matching typed Angle Input enum value for calls22/36 is REQUIRED, including source propagation resolution/missing-binding handling; fixed node61 mapping; compiled outputreachability and RNG state/context. Source invalid acos/division/pow/normalize inputs retain backend behavior; no synthetic epsilon, range sorting or NaN repair",
        domain_limits="d>1 leaves reversed radius range[d,1]; RandomPositionfalse may supply acos input outside[-1,1]; Numeric::Div catalogue emits {0}/{1}, translator passes HlslSnippet to AddBodyChunk without inserted safetyguard at this source boundary. Backend CPU/GPU exceptional-value behavior NOT proven by Python reference; normalize zero and degeneratecross followactualbackend",
        child_static_propagation={str(i):shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in (10,22,36,38,40,61)})
    return rule


def build_proof(data,graphs,source_dir):
    if data["stage2_native_source_batch"]["ue_commit"]!=COMMIT or set(graphs)!={KEY}:
        raise ValueError("CONE_SPHERE_SOURCE_IDENTITY_CHANGED")
    verify_source(source_dir)
    if data["stage2_selection_batch"]["enum_display_maps"].get(shared.ANGLE_ENUM)!=ANGLE_MAP:
        raise ValueError("CONE_SPHERE_ANGLE_ENUM_CHANGED")
    items=data["stage2_active_dependency_worklist"]["items"]
    for key in CHILDREN:
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            raise ValueError("CONE_SPHERE_CHILD_NOT_PROVEN:"+key)
    if sorted(items[KEY]["control"]["outgoing_graph_edges"])!=sorted(items[k]["control"]["id"] for k in CHILDREN):
        raise ValueError("CONE_SPHERE_DEPENDENCY_CHANGED")
    source=items[KEY]["source_graph"]
    if (source["graph_sha256"],source["node_count"],source["function_dependency_count"],bool(source["custom_hlsl_nodes"]))!=SPECS[KEY]:
        raise ValueError("CONE_SPHERE_GRAPH_IDENTITY_CHANGED")
    verify_graph(graphs[KEY])
    refs=["UE_EDITOR_GRAPH:"+SPECS[KEY][0],"SEMANTIC_PROJECTION_SHA256:"+PROJECTION_SHA,
          "SOURCE_ENUM_MAP:"+shared.ANGLE_ENUM]
    refs += ["CHILD_VERSION_PROOF:"+items[k]["control"]["version_proofs"][VERSION]["id"] for k in CHILDREN]
    refs += ["UE5.1.1:"+n+":source_sha256="+shared.SOURCE[n][1] for n in (*wrapper.SOURCE_NAMES,*DEFAULT_SOURCE_NAMES)]
    refs += ["UE5.1.1:"+n+":source_sha256="+row[1] for n,row in shared.ARITHMETIC_SOURCE.items()]
    refs += ["UE5.1.1:NiagaraNodeFunctionCall.cpp:source_sha256="+wrapper.CALL_SOURCE[1]]
    if not version_rule_proven(items[KEY]["control"]["version_proofs"][VERSION]):
        publish_version_proof(data,KEY,VERSION,contract(graphs[KEY]),refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_random_cone_sphere_contract.py"],
                              "ue_stage2_random_cone_sphere_contract_v1")
    return derive(data)


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements",type=Path,required=True)
    parser.add_argument("--editor-archive",type=Path,required=True)
    parser.add_argument("--ue-source",type=Path,required=True)
    args=parser.parse_args();data=json.loads(args.requirements.read_bytes())
    before=data["stage2_status_ready_v1"]["proven_effect_links"]
    updated=build_proof(data,shared.load_graphs(data,args.editor_archive,SPECS),args.ue_source)
    after=updated["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status":"DRY_SOURCE_CONTRACT_CHECKED","written":False,"strict_before":before,
                      "strict_after":after,"delta":after-before,"runtime":"NOT_TESTED","visual":"NOT_TESTED"}))


if __name__=="__main__":main()
