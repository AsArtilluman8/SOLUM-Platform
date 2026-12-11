#!/usr/bin/env python3
"""Exact UE5.1.1 scriptless curve member contracts; no per-node default binding claim."""
import argparse
import hashlib
import json
from pathlib import Path

import ue_stage2_curve_lut_source_contract as native
from ue_stage2_easy_vector_contract import VERSION, load_graphs, properties
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

ZERO = "0" * 32
BASE = "/Niagara/"
GRAPH_DATA = (
    ("DynamicInputs/ValueFromCurve/ColorFromCurve.ColorFromCurve", ZERO, "27a25a6d081d0e5dd4952f694946cb9ff264945b6e0f06b6992951e6537a2b78", 10, 1),
    ("DynamicInputs/ValueFromCurve/FloatFromCurve.FloatFromCurve", ZERO, "60041aa857abe17e4081b3034273f78e53e943d620a4c62be9f6d5be5ef1f6fe", 11, 1),
    ("DynamicInputs/ValueFromCurve/VectorFromCurve.VectorFromCurve", ZERO, "b5254572646264da6213a2a8e4b7d90fd226c83710b41df79518ccd8e81533d5", 11, 1),
    ("Modules/Emitter/EmitterState.EmitterState", ZERO, "94adcb23da7de19411b0b8f62aefdcc4c0409750a4a48893a7c20259a83fcfae", 294, 10),
    ("Modules/Spawn/Location/V2/ShapeLocation.ShapeLocation", "0040A4B841E5CEFBA015C5A07275C2DA", "ac9b67923f5989c04afdbf13bb554449a6366b0b3c2e40092f9771800fa6efb9", 771, 59),
    ("Modules/Update/Color/ScaleColor.ScaleColor", ZERO, "4859a21c1ccf435026d92c7e7436a43790a902485809e2af62aa9ffb7c410372", 40, 1),
    ("Modules/Update/Size/ScaleSpriteSize.ScaleSpriteSize", "04AB280248747B9A305ECF85D283445F", "d7362405e6d40e3303d0837b46e155eb5b9efe00bdd7d7f29a1915da5cb1db7e", 32, 2),
    ("Modules/Update/Size/ScaleSpriteSizeBySpeed.ScaleSpriteSizeBySpeed", ZERO, "84c35729e9d3262f1dc29ed778f247b466dc0fd389af5098d35ad08b9521b8c8", 27, 2),
    ("Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation", "4FEB79C0430C227C7F90B5ADF01C5F7A", "bdf5a5368f95c0086df924a0d5636b0aef4f7ac80986a3d5a5a15809519d1db4", 288, 9),
    ("Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation", "6248CE9B43640068B1BD0984D4598179", "4549e43574946fb209d2bc136938f8f6c8e30545ba89442ebce023055c24134e", 43, 2),
)
GRAPH_KEYS = ["GRAPH_FUNCTION_VERSION::" + BASE + p + "@" + v for p, v, *_ in GRAPH_DATA]
SPECS = {key: (sha, nodes, deps, False) for key, (_, _, sha, nodes, deps) in zip(GRAPH_KEYS, GRAPH_DATA)}
# graph, GUID, display name, node, receiver/X/output edges, receiver origin, Warrior links
MEMBERS = (
    (0,"A67DB8E54010B84CBEA9A7BA189E3894","SampleColorCurve",3,"2:1","2:2",("0:0",),"Module.ColorCurve",14),
    (1,"65D5F967470474F01DC1ABB8840574DD","SampleCurve",3,"2:1","2:2",("5:0",),"Module.FloatCurve",27),
    (2,"0ACFFF0B4C1F1DC464830E89F9CFEEEB","SampleVectorCurve",3,"2:1","2:2",("10:0",),"Module.VectorCurve",20),
    (3,"D7EE4B6B40280C9E9C94E192DF04354E","SampleCurve",121,"107:4","107:6",("122:1",),"Module.Spawn Count Scale By Distance",28),
    (4,"33973F33429A29D7F045C78DEBAD084E","SampleCurve",254,"255:1","256:2",("259:1",),"Module.Lathe Profile",19),
    (4,"5ED36B844548BBAA3F62A8A8C654382E","SampleCurve001",55,"255:1","65:4",("54:0","54:3","259:0"),"Module.Lathe Profile",19),
    (5,"5A31601044D81812884FBC8AF64F5CBB","SampleColorCurve",34,"25:5","25:6",("32:0",),"Module.Linear Color Curve",19),
    (6,"42D962F444DDFBCB5B7C67A95160ECBC","SampleCurve",16,"11:4","11:6",("18:0",),"Module.Uniform Curve Sprite Scale",14),
    (7,"F69AFDD74DEDD2B9B61E6CA85668C6F9","SampleCurve",7,"17:2","17:4",("8:1",),"Module.Scale Factor Curve",12),
    (8,"646E3F8E486F6FCDCE86668668A4C2C1","SampleCurve001",76,"13:2","13:3",("102:0",),"Module.Playback Scale Curve",1),
    (8,"66DF1BEB43C097CC7B3FE4B67C0E2C54","SampleCurve",11,"8:2","8:4",("74:2",),"Module.SubUV Curve",1),
    (9,"66DF1BEB43C097CC7B3FE4B67C0E2C54","SampleCurve",17,"11:4","11:6",("24:0",),"Module.SubUV Curve",10),
)
BRIDGE = {
    "Source/NiagaraEditor/Private/NiagaraNodeFunctionCall.cpp": "b55b1e9bd56363aacbe0f67823b1f9b0bc273713dc4d5d7e71c582d4da48c586",
    "Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp": "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da",
}
TYPES = {
    "SampleCurve": ("Curve","NiagaraDataInterfaceCurve",37,73,"/Script/Niagara.NiagaraFloat",1,"Curve.cpp","GetFloatDef"),
    "SampleVectorCurve": ("VectorCurve","NiagaraDataInterfaceVectorCurve",62,78,"/Script/CoreUObject.Vector3f",3,"Vector.cpp","GetVec3Def"),
    "SampleColorCurve": ("ColorCurve","NiagaraDataInterfaceColorCurve",34,80,"/Script/CoreUObject.LinearColor",4,"Color.cpp","GetColorDef"),
}
TEST = "tools/ue_asset_tool/tests/test_ue_stage2_curve_member_contract.py"


def member_key(spec):
    graph, guid, display, *_ = spec
    return "REACHABLE_SCRIPTLESS_SIGNATURE::" + GRAPH_KEYS[graph].split("::",1)[1] + ":" + guid + ":" + display


def signature(function):
    receiver, _, ri, oi, *_ = TYPES[function]
    return ('(Name="' + function + '",Inputs=((Name="' + receiver + '",TypeDefHandle=(RegisteredTypeIndex=' + str(ri) + ')),(Name="X",TypeDefHandle=(RegisteredTypeIndex=73))),Outputs=((Name="Value",TypeDefHandle=(RegisteredTypeIndex=' + str(oi) + '))),bMemberFunction=True,bSupportsCPU=True,bSupportsGPU=True,ContextStageIndex=-1)')


def verify_sources(root):
    native.verify_source(root)
    bodies = {}
    for path, sha in BRIDGE.items():
        raw = (root/path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("CURVE_MEMBER_SOURCE_HASH_CHANGED:" + path)
        bodies[path] = raw.decode()
    call, translator = bodies.values()
    for body, needle in ((call,"Signature.FunctionSpecifiers = FunctionSpecifiers;"),
            (call,"Translator->FunctionCall(this, Inputs, Outputs);"),
            (translator,"int32 DataInterfaceOwnerIdx = Inputs[0];"),
            (translator,"Sig.EqualsIgnoringSpecifiers(OutSignature)"),
            (translator,"OutSignature.OwnerName = Info.Name;"),
            (translator,"Info.RegisteredFunctions.Add(OutSignature);")):
        if needle not in body: raise ValueError("CURVE_MEMBER_TRANSLATOR_BRIDGE_CHANGED")
    for function, (receiver, klass, _, _, _, _, file, output_def) in TYPES.items():
        relative = native.prior.NATIVE[file][0] if file != "Color.cpp" else "Source/Niagara/Private/NiagaraDataInterfaceColorCurve.cpp"
        body = (root/relative).read_text()
        for needle in ('TEXT("' + function + '")', 'Sig.bMemberFunction = true;',
                'Sig.bRequiresContext = false;', 'FNiagaraTypeDefinition(GetClass()), TEXT("' + receiver + '")',
                'FNiagaraTypeDefinition::GetFloatDef(), TEXT("X")',
                'FNiagaraTypeDefinition::' + output_def + '(), TEXT("Value")'):
            if needle not in body: raise ValueError("CURVE_MEMBER_GETFUNCTIONS_CHANGED:" + klass)


def verify_graph(graph, spec):
    _, guid, display, node_index, receiver_edge, x_edge, output_edges, origin, _ = spec
    function = display.removesuffix("001")
    receiver, klass, _, _, output_type, channels, *_ = TYPES[function]
    nodes = graph["nodes"]
    node = nodes[node_index]
    props = properties(node)
    if node["guid"] != guid or node["class"] != "NiagaraNodeFunctionCall" or any(
            props.get(k) != v for k,v in {"FunctionScript":"None", "Signature":signature(function),
                "FunctionSpecifiers":"()", "FunctionDisplayName":display}.items()):
        raise ValueError("CURVE_MEMBER_SIGNATURE_CHANGED")
    pins = {p["key"]:p for n in nodes for p in n["pins"]}
    expected = ((receiver,"INPUT","Class","/Script/Niagara."+klass,(receiver_edge,)),
                ("X","INPUT","Type","/Script/Niagara.NiagaraFloat",(x_edge,)),
                ("Value","OUTPUT","Type",output_type,output_edges))
    if len(node["pins"]) != 3: raise ValueError("CURVE_MEMBER_ARITY_CHANGED")
    for index,(name,direction,category,typ,edges) in enumerate(expected):
        p = node["pins"][index]
        pin_type = {entry["name"]:entry["value_ue_text"] for entry in p["type"]["properties"]}
        if (p["key"] != str(node_index)+":"+str(index) or p["name"] != name or
                p["direction"] != direction or pin_type.get("PinCategory") != category or
                pin_type.get("PinSubCategoryObject","").split("'")[1:2] != [typ] or
                sorted(p["linked_pin_keys"]) != sorted(edges) or p.get("orphaned",False)):
            raise ValueError("CURVE_MEMBER_PIN_TYPE_ORDER_TOPOLOGY_CHANGED")
        if any(p["key"] not in pins[e]["linked_pin_keys"] for e in edges):
            raise ValueError("CURVE_MEMBER_RECIPROCAL_EDGE_CHANGED")
    chain = [receiver_edge]
    if receiver_edge == "255:1":
        for source, target in (("255:0","61:1"),("61:0","57:1")):
            if pins[source]["linked_pin_keys"] != [target] or source not in pins[target]["linked_pin_keys"]:
                raise ValueError("CURVE_MEMBER_REROUTE_CHANGED")
            chain += [source,target]
    if pins[chain[-1]]["name"] != origin:
        raise ValueError("CURVE_MEMBER_RECEIVER_ALIAS_CHANGED")
    return {"signature":signature(function),"function":function,"class":"/Script/Niagara."+klass,
        "node_guid":guid,"receiver_alias":origin,"receiver_chain":chain,
        "sample_pin":str(node_index)+":1","sample_source":x_edge,
        "sample_source_alias":pins[x_edge]["name"],
        "output_edges":list(output_edges),"channels":channels}


def build(data, root, graphs):
    """Apply exact-version proofs to the supplied in-memory ledger only; return derived ledger."""
    verify_sources(root)
    items = data["stage2_active_dependency_worklist"]["items"]
    records = []
    for spec in MEMBERS:
        key = member_key(spec); graph_key = GRAPH_KEYS[spec[0]]; row = items[key]
        receipt = verify_graph(graphs[graph_key],spec)
        for child in ("COMPILED_DI_CLASS::"+receipt["class"], "COMPILED_EXTERNAL_FUNCTION::"+receipt["function"]):
            if not version_rule_proven(items[child]["control"]["version_proofs"][VERSION]):
                raise ValueError("CURVE_MEMBER_NATIVE_CHILD_UNPROVEN:"+child)
        selected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION}
        effects = sorted(selected.intersection(row["effect_refs"]))
        if sum(e.startswith("/Game/Barbar/") for e in effects) != spec[-1]:
            raise ValueError("CURVE_MEMBER_SELECTED_SCOPE_CHANGED:"+key)
        rule = native.rule(receipt["class"],[],False)
        rule.update(inputs="Typed member receiver " + receipt["class"] + " and finite caller float X; exact graph pins retained; initialized interleaved LUT/domain are external receiver state",
            defaults_overrides="Graph alias is a receiver expression, NOT a proved compiled object binding. Current parameter-map overrides/default fallback remain caller-owned. No inference from the 999 default-store records",
            branch="Exact member signature/name/types/order/specifiers; source translator uses registered first input as DI owner and validates native GetFunctions. Certified sampling prerequisite: actual initialized receiver bUseLUT=True. bUseLUT=False direct evaluation is outside this LUT packet, not assumed absent",
            ordering=rule["ordering"].split("; native default function binding")[0],
            resource_binding="Typed graph receiver edge/alias certified; translator requires registered DI, matches GetFunctions, sets OwnerName from indexed compile info. Graph node -> compiled receiver object/default/override join is NOT_CERTIFIED",
            typed_external_inputs="Actual receiver identity, actual bUseLUT, initialized LUT/domain, caller X/backend buffers, current override and compiled activation remain typed external prerequisites. No assertion that a graph node uses one of the 999 source-default receivers",
            state="Read-only receiver LUT/domain; initialization and CPU/GPU storage availability are external prerequisites",
            saved_consumers=[], proof_scope="PARAMETRIC_REACHABLE_DI_MEMBER_LUT_NOT_COMPILED_BINDING",
            graph_member=receipt, compiled_activation="NOT_CERTIFIED", per_node_default_binding="NOT_CERTIFIED")
        refs = ["UE_EDITOR_GRAPH_SHA256:"+SPECS[graph_key][0]] + ["UE5.1.1:"+p+":sha256="+h for p,h in BRIDGE.items()]
        refs += ["UE5.1.1:"+p+":sha256="+h for p,h in native.prior.NATIVE.values()]
        refs += ["UE5.1.1:"+p+":sha256="+h for p,h in native.COLOR.items()]
        refs += ["UNiagaraNodeFunctionCall::Compile:719-757",
            "FHlslNiagaraTranslator::RegisterFunctionCall:8144-8263",
            "UNiagaraDataInterfaceCurve::GetFunctions:98-111",
            "UNiagaraDataInterfaceVectorCurve::GetFunctions:156-169",
            "UNiagaraDataInterfaceColorCurve::GetFunctions:165-178"]
        refs += ["PROVEN_SELECTED_NATIVE_CHILD:"+receipt["class"], "PROVEN_SELECTED_NATIVE_CHILD:"+receipt["function"]]
        publish_version_proof(data,key,VERSION,rule,refs,[TEST],"ue_stage2_curve_member_contract_v1")
        records.append(dict(receipt,key=key,graph_sha256=SPECS[graph_key][0],effect_refs=effects))
    data["stage2_curve_member_contract_v1"] = {"schema":"REACHABLE_CURVE_DI_MEMBER_SIGNATURE_V1",
        "rows":len(records),"warrior_effect_links":sum(sum(e.startswith("/Game/Barbar/") for e in r["effect_refs"]) for r in records),
        "records":records,"execution":"NOT_TESTED","per_node_default_binding":"NOT_CERTIFIED"}
    return derive(data)


apply = build


def main():
    parser = argparse.ArgumentParser(__doc__)
    for name in ("requirements","archive","ue-source-root"):
        parser.add_argument("--"+name,type=Path,required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    result = build(data,args.ue_source_root,load_graphs(data,args.archive,SPECS))
    packet = result["stage2_curve_member_contract_v1"]
    print(json.dumps({"before":before,"after":result["stage2_status_ready_v1"]["proven_effect_links"],
        "rows":packet["rows"],"warrior_effect_links":packet["warrior_effect_links"],"written":False}))


if __name__ == "__main__":main()
