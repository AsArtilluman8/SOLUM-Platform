#!/usr/bin/env python3
"""UE5.1.1 saved Torus/Knot graph + inline source contracts, not execution parity.

build() mutates only its supplied in-memory ledger. No CLI ledger writer.
"""
import hashlib
import json
import math

import ue_stage2_easy_vector_contract as shared
from ue_stage2_status_ready import derive, publish_version_proof

VERSION = shared.VERSION
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
TORUS = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/ParametricTorus.ParametricTorus@00000000000000000000000000000000"
KNOT = TORUS.replace("ParametricTorus.", "ParametricTorusKnot.").replace("ParametricTorus@", "ParametricTorusKnot@")
SPECS = {
    TORUS: ("bcdc187800ab83c48c5a3f1469dbf85da1f98e6de3d1cb884a3367aeaec79db7", 10, 1, True),
    KNOT: ("72377ee9c56c9423a74281cade0a6d919c3684bdee6a238b993ea7b86d199463", 16, 1, True),
}
INLINE_GUID = {TORUS: "E548EF1441649C36D35230847F667303", KNOT: "6F4319F648ED928247AB4FAAD404A146"}
CODE_SHA = {TORUS: "4c68d27c2b129efe04cc2065048fc5764de0dcf800c928b1a5153eb2df6a3d63",
            KNOT: "da3f86ea2c2fa28eaaf3eb8cba58ac4cd3517ce12aba854cd69b4b055e2858a7"}
PROJECTION_SHA = {TORUS: "259345151dd328f3ed8b2839b1e0900c1c80f19ac3d3113039188d22a8042e7c",
                  KNOT: "478fe869dc1b23e10a23eaa49fc1f7bfcfe5cc5c3b7680ba39d591ce64658bf3"}
RESOLVED = {TORUS: "5B404850475C8C32388A92AC3D2FDF07", KNOT: "417F2E944C702E9B6F95B19ADE973CF2"}
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp")


def inline_item(item):
    return "INLINE_CUSTOM_HLSL::" + item.split("::", 1)[1] + ":" + INLINE_GUID[item]


def projection(graph):
    keys = {"Input", "Usage", "ExposureOptions", "OpName", "CustomHlsl", "Signature",
            "SelectedScriptVersion", "FunctionScript", "bIsNodeEnabled", "EnabledState"}
    return [{"class": n["class"], "properties": {k: v for k, v in shared.properties(n).items() if k in keys},
             "pins": [{k: p[k] for k in ("key", "name", "direction", "default_value", "linked_pin_keys", "type")}
                      for p in n["pins"]]} for n in graph["nodes"]]


def verify_graph(item, graph):
    if item not in SPECS or graph["script_path"] + "@" + graph["requested_version"] != item.split("::", 1)[1]:
        raise ValueError("TORUS_GRAPH_VERSION_CHANGED")
    if graph["resolved_version"] != RESOLVED[item] or graph["engine_version"] != "5.1.1-23901901+++UE5+Release-5.1":
        raise ValueError("TORUS_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    expected_dependency = [{"node_guid": INLINE_GUID[item], "script_path": "", "selected_version": "00000000000000000000000000000000"}]
    if graph["function_dependencies"] != expected_dependency:
        raise ValueError("TORUS_DEPENDENCY_OWNER_CHANGED")
    digest = hashlib.sha256(json.dumps(projection(graph), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if digest != PROJECTION_SHA[item]:
        raise ValueError("TORUS_GRAPH_SEMANTICS_CHANGED")
    node = graph["nodes"][9 if item == TORUS else 5]
    if node["guid"] != INLINE_GUID[item] or hashlib.sha256(shared.properties(node)["CustomHlsl"].encode()).hexdigest() != CODE_SHA[item]:
        raise ValueError("TORUS_INLINE_CODE_OR_OWNER_CHANGED")
    # Semantic projection covers every edge, typed pin, literal and signature;
    # these checks explicitly certify the source's periodic operators.
    for index in ((5, 6, 7, 8) if item == TORUS else (1, 2, 3, 4)):
        shared.pin(graph["nodes"], index, "Period", [], "1.0")
    return CODE_SHA[item]


def verify_source(root):
    for name in SOURCE_NAMES:
        path, expected = shared.SOURCE[name]
        if shared.sha_file(root / path) != expected:
            raise ValueError("TORUS_NATIVE_SOURCE_CHANGED:" + name)
    text = (root / shared.SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    if any(token not in text for token in ('TEXT("sin({0}*(TWO_PI/{1}))")', 'TEXT("cos({0}*(TWO_PI/{1}))")', 'TEXT("{0} * {1}")')):
        raise ValueError("TORUS_TRIG_OR_MULTIPLY_SOURCE_CHANGED")


def normalize(v):
    length = math.sqrt(sum(x*x for x in v))
    if not length:
        raise ValueError("TORUS_HOST_FIXTURE_DEGENERATE_NO_SOURCE_FALLBACK_INFERRED")
    return tuple(x/length for x in v)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def reference(item, a, c, u, v=None, p=None, q=None):
    """Finite nondegenerate host fixtures of the source equations; not float32/VM parity."""
    if item == KNOT:
        if type(p) is not int or type(q) is not int or max(abs(p), abs(q)) > 32767:
            raise ValueError("TORUS_HOST_FIXTURE_INTEGER_DOMAIN_UNSUPPORTED")
        t = u
        u, v = q*t, p*t
    if item not in SPECS or v is None or not all(math.isfinite(x) for x in (a, c, u, v)):
        raise ValueError("TORUS_HOST_FIXTURE_INPUT_UNSUPPORTED")
    cu, su, cv, sv = math.cos(math.tau*u), math.sin(math.tau*u), math.cos(math.tau*v), math.sin(math.tau*v)
    radius = c+a*cv
    position = (radius*cu, radius*su, a*sv)
    if item == TORUS:
        # Preserve literal source factor (1+cosv), not radius or derivative.
        tangent = normalize(((1+cv)*-su, (1+cv)*cu, 0.))
        bitangent = normalize((-sv*cu, -sv*su, cv))
        normal = cross(tangent, bitangent)
    else:
        tangent = normalize((-q*radius*su-a*p*sv*cu, q*radius*cu-a*p*sv*su, a*p*cv))
        normal = normalize((-(2*a*p*q*sv*su+((-a*q*q-a*p*p)*cv-c*q*q)*cu),
                            -(-((a*q*q+a*p*p)*cv+c*q*q)*su-2*a*p*q*sv*cu), a*p*p*sv))
        bitangent = cross(normal, tangent)
    return position, tangent, bitangent, normal


def contract(item):
    equation = ("cu=cos(TWO_PI*U),su=sin(TWO_PI*U),cv=cos(TWO_PI*V),sv=sin(TWO_PI*V); position=((c+a*cv)*cu,(c+a*cv)*su,a*sv); T=normalize((1+cv)*(-su,cu,0)); B=normalize((-sv*cu,-sv*su,cv)); N=cross(T,B)" if item == TORUS else
                "U=q*t,V=p*t; cu/su/cv/sv periodic with TWO_PI. position=((c+a*cv)*cu,(c+a*cv)*su,a*sv); T=normalize((-q*(a*cv+c)*su-a*p*sv*cu,q*(a*cv+c)*cu-a*p*sv*su,a*p*cv)); N=normalize((-(2*a*p*q*sv*su+((-a*q*q-a*p*p)*cv-c*q*q)*cu),-(-((a*q*q+a*p*p)*cv+c*q*q)*su-2*a*p*q*sv*cu),a*p*p*sv)); B=cross(N,T)")
    rule = shared.pure_contract(
        "a=Handle Radius,c=Large Radius float; U,V float" if item == TORUS else "a=Handle Radius,c=Large Radius,t=Position float; p=Ring Loops,q=Helix Loops int32",
        "Serialized exposed input VarData all zero; caller values override. Period pins explicitly1. No radius/order clamp, no fabricated defaults",
        "No static/runtime selection; one inline CustomHlsl, outputs directly wired to function output", equation,
        "Radii caller length units; U,V and t full turns; p,q integer winding counts; caller space unchanged", "Four float3 outputs: position,tangent,bitangent,normal")
    rule.update(degenerate="Literal HLSL normalize; zero vectors/invalid values remain actual CPU/GPU backend behavior. Host rejects degenerate fixtures only; this is not a source fallback. Knot cross product NOT subsequently normalized; source normal need not be orthogonal to tangent",
                precision="Knot psq/qsq evaluate p*p,q*q as int32 before explicit float cast; multiplication overflow/backend precision not proven by host fixture",
                code_sha256=CODE_SHA[item], requested_version="00000000000000000000000000000000", resolved_version=RESOLVED[item],
                backend="Exact saved graph/inline and pinned operator source only; no compiled invocation, UE5.0 proof, SOLUM lowering or runtime parity")
    return rule


def build(data, graphs, root):
    if data.get("stage2_native_source_batch", {}).get("ue_commit") != COMMIT:
        raise ValueError("TORUS_PINNED_COMMIT_CHANGED")
    if set(graphs) != set(SPECS):
        raise ValueError("TORUS_GRAPH_SET_CHANGED")
    items = data["stage2_active_dependency_worklist"]["items"]
    for item in SPECS:
        inline = items[inline_item(item)]
        if (items[item]["control"]["outgoing_graph_edges"] != [inline["control"]["id"]] or
                inline.get("code_sha256") != CODE_SHA[item] or
                inline.get("source_graph_sha256") != SPECS[item][0]):
            raise ValueError("TORUS_LEDGER_INLINE_DEPENDENCY_JOIN_CHANGED")
    verify_source(root)
    refs_native = [path+":sha256="+sha for path, sha in (shared.SOURCE[n] for n in SOURCE_NAMES)]
    for item in SPECS:
        verify_graph(item, graphs[item])
        refs = ["UE_SOURCE_COMMIT:"+COMMIT, "UE_EDITOR_GRAPH_SHA256:"+SPECS[item][0], "INLINE_HLSL_SHA256:"+CODE_SHA[item]] + refs_native
        for owner in (item, inline_item(item)):
            publish_version_proof(data, owner, VERSION, contract(item), refs,
                                  ["test_ue_stage2_parametric_torus_contract.py"], "ue_stage2_parametric_torus_contract_v1")
    return derive(data)
