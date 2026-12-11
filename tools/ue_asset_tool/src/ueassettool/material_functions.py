"""Expand verified material function graphs by serialized input/output GUID.

Function names never select an implementation. Each invocation has its own namespace;
missing bodies stay explicit calls, so the kernel rejects them rather than guessing.
"""
from copy import deepcopy
import hashlib
import json
import re

from .errors import UEAssetError
from .material_plan import plan_material, source_matches_mount_reference


def _guid_identity(value):
    """Same 128-bit ID in package FGuid and Editor ExportText formats."""
    if isinstance(value,str) and re.fullmatch(
            r'(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{8}){3}|'
            r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})',value):
        return value.replace('-','').lower()
    return value

# UE 5.1.1 bd14f12b ships this stock function saved by UE 5.0.0.
# Official GitDependencies SHA1 ae0f9a7e8282c3976e286ce4ae3e757f551c114e.
# This permits its actual graph, not a function-name implementation or a
# blanket cross-version exception. Changed bytes remain rejected.
_UE51_SHIPPED_FUNCTIONS = {
    # Exact bd14f12b GitDeps SHA1 matches + unchanged UE5.1.1 Editor
    # resource export, archive05450f2e (catalogue supplement v1). Old saved
    # package versions are not the loaded execution version. Hash-only
    # admission; GUID-based graph expansion remains mandatory.
    "2d46dc69061ab484745b5340ce2280056950fb7c2a00b947c9452eb363f12dcd",
    "43f67caf2a5ed3502e2e5ef6d2c2263a6207d27b2699453c07dd53480ac9323e",
    "6a870973103f5579e1bef8ea084c92d1052c34b51e34f3268d6d0c361d37db86",
    "931990e26244b6b2eb852d8fba17936ed2b19547ccbc597cb199fa419952d0cb",
    "11e9c915fb44a3cedb95847196ea650bc6fb26718dd68ee26fa0e5b4383340f2",
    "2b2511ef16622a88c15292668f91d126c31df0d3b20a9fdad5d2f30097618c37",
    # Actual UE5.1.1-23901901 unchanged EngineContent from owner resource
    # supplement v2, indexSHA9a46cd8fb5ba499452c4e6d32a892431a00d0cc008cb63a31fc93488f2ada3d7.
    # Editor loaded/exported these exact bytes; saved 5.0 version is NOT
    # their execution version. Only these identities/hashes are accepted.
    "d3d0b5ff6800f898596d14700a2294d935d699e3b33f37596916e15c00201370",
    "04567e9b74960f2803a1781eabe0a38a15b9ba325565686754a1487ac852f907",
    "f1d75f07bb9bcc88b85b544e29ecf2ef0eb5a433beaa13508b81c33e0215a7dc",
    # Same unchanged UE5.1 loader, v3 indexSHA897a317ba912e6487a9de016b4caa171808d375e881fabbd1b8fdd3ed253dc31.
    "bc0b070d465244098c253ca523657c779ca0a62c44ba9fab3fc073744db36eeb",
    "ab5d4bcb581adc6d286a9ce44d779772717c93e06228213bb43269b0a73f736b",
    "28789b88f4c6ab89a23589cfe2bd739dcfc9217325eb1e3808048e175fac112c",
    "df6e41b73a25a943e874c36f6a2290565b8dc843b453ad0bdcb42367eb4f272b",
    "d638888e5a3e28978b6576afc79ff5b3dd123a06ac716e99a77ca5b4196d75e8",
}


def expand_functions(material, instance=None, *, contracts=(), mount_roots=None):
    active = plan_material(material, instance)
    catalog = {}
    for document in contracts:
        for root in document.get("roots", []):
            if root.get("class") != "MaterialFunction":
                continue
            identity = root["object"]
            if identity in catalog:
                raise UEAssetError("FUNCTION_BODY_AMBIGUOUS:" + identity)
            catalog[identity] = document
    result = deepcopy(material)
    emitted, receipts, expanded, visiting = {}, [], {}, set()

    def emit(node):
        if len(emitted) >= 4096:
            raise UEAssetError("FUNCTION_EXPANSION_NODE_BUDGET")
        if node["object"] in emitted:
            raise UEAssetError("FUNCTION_EXPANSION_DUPLICATE_NODE")
        emitted[node["object"]] = node

    def expand_call(call, stack):
        call_id = call["object"]
        if call_id in expanded:
            return expanded[call_id]
        if call_id in visiting:
            raise UEAssetError("FUNCTION_EXPANSION_GRAPH_CYCLE")
        attributes = call.get("attributes", {})
        function_id = attributes.get("MaterialFunction", {}).get("object")
        body = catalog.get(function_id)
        if body is None and mount_roots:
            candidates = [document for document in catalog.values()
                          if source_matches_mount_reference(document, function_id, mount_roots)]
            if len(candidates) > 1:
                raise UEAssetError("FUNCTION_BODY_AMBIGUOUS:" + function_id)
            body = candidates[0] if candidates else None
        if body is None:
            return None
        if function_id in stack or len(stack) >= 16:
            raise UEAssetError("FUNCTION_EXPANSION_RECURSIVE_CALL:" + function_id)
        if body.get("status") != "VERIFIED":
            raise UEAssetError("FUNCTION_BODY_NOT_VERIFIED:" + function_id)
        target_engine = material.get("source", {}).get("engine", "")
        shipped = (target_engine.startswith("5.1.") and
                   body.get("source", {}).get("sha256") in _UE51_SHIPPED_FUNCTIONS)
        # SystemLibrary serializes the release branch without the separator
        # used by FEngineVersion in package summaries. This is one exact build,
        # not permission to mix minor versions or different changelists.
        engine_aliases = {'5.1.1-23901901 ++UE5+Release-5.1',
                          '5.1.1-23901901+++UE5+Release-5.1'}
        same_build = (target_engine in engine_aliases and
                      body.get('source',{}).get('engine') in engine_aliases)
        if body.get("source", {}).get("engine") != target_engine and not shipped and not same_build:
            raise UEAssetError("FUNCTION_ENGINE_VERSION_MISMATCH:" + function_id)
        visiting.add(call_id)
        local = {}
        for original in body.get("graph", {}).get("nodes", []):
            identity = original["object"]
            if identity in local or original.get("parse_status") != "decoded_properties":
                raise UEAssetError("FUNCTION_NODE_NOT_UNIQUELY_VERIFIED:" + identity)
            local[identity] = deepcopy(original)
        remap = {key: call_id + "::" + key for key in local}
        input_table = attributes.get("FunctionInputs", {})
        output_table = attributes.get("FunctionOutputs", {})
        if not isinstance(input_table, dict) or not isinstance(output_table, dict):
            raise UEAssetError("FUNCTION_PIN_ARRAY_ENCODING_INVALID:" + call_id)
        parameters = input_table.get("items", [])
        if not isinstance(parameters, list) or not isinstance(output_table.get("items", []), list):
            raise UEAssetError("FUNCTION_PIN_ARRAY_ENCODING_INVALID:" + call_id)
        incoming = {}
        linked = {link["slot"]: link for link in call.get("inputs", []) if link.get("connected")}
        for index, record in enumerate(parameters):
            guid = _guid_identity(record.get("fields", {}).get("ExpressionInputId"))
            if not guid or guid in incoming:
                raise UEAssetError("FUNCTION_INPUT_GUID_INVALID")
            incoming[guid] = linked.get(f"FunctionInputs[{index}].Input")
        output_nodes = {}
        for key, node in local.items():
            node["object"] = remap[key]
            for link in node.get("inputs", []):
                target = link.get("expression", {}).get("object")
                if link.get("connected"):
                    if target not in remap:
                        raise UEAssetError("FUNCTION_EXTERNAL_GRAPH_EDGE:" + str(target))
                    link["expression"] = {"object": remap[target]}
            attrs = node.get("attributes", {})
            if node["class"] == "MaterialExpressionFunctionInput":
                # UE5.1 UMaterialExpressionFunctionInput constructor explicitly
                # defaults InputType to Vector3 (not enum zero/Scalar).
                if 'InputType' not in attrs and target_engine.startswith('5.1.'):
                    attrs=dict(attrs,InputType='FunctionInput_Vector3')
                guid = _guid_identity(attrs.get("Id"))
                if guid not in incoming:
                    raise UEAssetError("FUNCTION_INPUT_GUID_NOT_IN_CALL:" + str(guid))
                edge = incoming[guid]
                if edge is None:
                    if attrs.get("bUsePreviewValueAsDefault") is not True:
                        raise UEAssetError("FUNCTION_REQUIRED_INPUT_UNBOUND:" + str(guid))
                    edge = next((i for i in node.get("inputs", [])
                                 if i["slot"] == "Preview" and i.get("connected")), None)
                if edge is None:
                    # UE5.1 MaterialExpressions.cpp CompilePreviewValue:
                    # unbound input+explicit preview default compiles the
                    # selected Float1..4 lanes, not a missing dependency.
                    width={"FunctionInput_Scalar":1,"FunctionInput_Vector2":2,
                           "FunctionInput_Vector3":3,"FunctionInput_Vector4":4}.get(attrs.get("InputType"))
                    preview=attrs.get("PreviewValue")
                    if width is None or not isinstance(preview,dict) or any(k not in preview for k in "xyzw"[:width]):
                        raise UEAssetError("FUNCTION_LITERAL_PREVIEW_NOT_IMPLEMENTED:" + str(guid))
                    if width==1:
                        node["class"]="MaterialExpressionConstant";node["attributes"]={"R":preview['x']}
                    elif width==2:
                        node["class"]="MaterialExpressionConstant2Vector";node["attributes"]={"R":preview['x'],"G":preview['y']}
                    else:
                        node["class"]="MaterialExpressionConstant"+str(width)+"Vector"
                        node["attributes"]={"Constant":dict(zip('rgba',(preview['x'],preview['y'],preview['z'],preview.get('w',0))))}
                    node["inputs"]=[]
                else:
                    node["class"] = "MaterialExpressionReroute"
                    node["inputs"] = [{**deepcopy(edge), "slot": "Input"}]
                    node["attributes"] = {"SolumFunctionInputType": attrs.get("InputType")}
            elif node["class"] == "MaterialExpressionFunctionOutput":
                guid = _guid_identity(attrs.get("Id"))
                if not guid or guid in output_nodes:
                    raise UEAssetError("FUNCTION_OUTPUT_GUID_INVALID")
                output_nodes[guid] = node["object"]
                edge = next((i for i in node.get("inputs", []) if i["slot"] == "A" and i.get("connected")), None)
                if edge is None:
                    raise UEAssetError("FUNCTION_OUTPUT_UNBOUND:" + guid)
                node["class"] = "MaterialExpressionReroute"
                node["inputs"] = [{**edge, "slot": "Input"}]
            node["function_provenance"] = {"call": call_id, "source_object": key, "function": function_id}
        output_map = {}
        for index, record in enumerate(output_table.get("items", [])):
            guid = _guid_identity(record.get("fields", {}).get("ExpressionOutputId"))
            if guid not in output_nodes:
                raise UEAssetError("FUNCTION_OUTPUT_GUID_NOT_IN_BODY:" + str(guid))
            output_map[index] = output_nodes[guid]
        if not output_map:
            raise UEAssetError("FUNCTION_CALL_NO_OUTPUTS")
        rewrite_graph(list(local.values()), stack + (function_id,))
        expanded[call_id] = output_map
        visiting.remove(call_id)
        receipts.append({"call": call_id, "function": function_id,
                         "body_sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
                         "outputs": output_map, "state": "EXPANDED_NOT_EXECUTED"})
        return output_map

    def rewrite_graph(nodes, stack):
        calls = {n["object"]: n for n in nodes if n["class"] == "MaterialExpressionMaterialFunctionCall"}
        # Resolve connected call inputs before expanding their body.
        resolved = set()

        def resolve_call(identity, chain=()):
            if identity in chain:
                raise UEAssetError("FUNCTION_CALL_GRAPH_CYCLE")
            call = calls[identity]
            if identity not in resolved:
                for edge in call.get("inputs", []):
                    target = edge.get("expression", {}).get("object")
                    if edge.get("connected") and target in calls:
                        mapping = resolve_call(target, chain + (identity,))
                        replace(edge, mapping)
                resolved.add(identity)
            return expand_call(call, stack)

        def replace(edge, mapping):
            if mapping is not None:
                output = edge.get("output_index", 0)
                if output not in mapping:
                    raise UEAssetError("FUNCTION_OUTPUT_INDEX_INVALID")
                edge["expression"] = {"object": mapping[output]}
                edge["output_index"] = 0

        for node in nodes:
            for edge in node.get("inputs", []):
                target = edge.get("expression", {}).get("object")
                if edge.get("connected") and target in calls:
                    replace(edge, resolve_call(target))
            if node["object"] not in calls or resolve_call(node["object"]) is None:
                emit(node)

    nodes = deepcopy(active["nodes"])
    for node in nodes:
        node["parse_status"] = "decoded_properties"
    # Output carriers let the same rewrite handle a function directly connected to a material output.
    carriers = []
    for index, edge in enumerate(active["outputs"]):
        if edge.get("connected"):
            carriers.append({"object": "solum:output:" + str(index), "class": "MaterialExpressionReroute",
                             "inputs": [{**deepcopy(edge), "slot": "Input"}], "attributes": {},
                             "parse_status": "decoded_properties"})
    rewrite_graph(nodes + carriers, ())
    result["graph"]["nodes"] = [n for key, n in emitted.items() if not key.startswith("solum:output:")]
    for index, edge in enumerate(result["graph"]["material_outputs"]):
        if edge.get("connected"):
            rewritten = emitted["solum:output:" + str(index)]["inputs"][0]
            edge.update({key: rewritten[key] for key in ("expression", "output_index") if key in rewritten})
    return result, receipts
