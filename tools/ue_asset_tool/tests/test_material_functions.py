import copy
import unittest

from ueassettool.errors import UEAssetError
from ueassettool.material_functions import expand_functions
from ueassettool.material_kernel import compile_kernel
from ueassettool.material_plan import plan_material


def edge(slot, target, output=0):
    return {"slot": slot, "connected": True, "expression": {"object": target},
            "output_index": output, "mask": {"enabled": False}}


def node(identity, kind, inputs=(), **attrs):
    return {"object": identity, "class": "MaterialExpression" + kind,
            "parse_status": "decoded_properties", "inputs": list(inputs), "attributes": attrs}


def fixtures():
    fn = {"status": "VERIFIED", "source": {"engine": "5.1.1"},
          "roots": [{"object": "/Game/Function.F", "class": "MaterialFunction"}],
          "graph": {"nodes": [
              node("input", "FunctionInput", Id="in-guid", InputType="FunctionInput_Scalar"),
              node("inverse", "OneMinus", [edge("Input", "input")]),
              node("first", "FunctionOutput", [edge("A", "input")], Id="first-guid"),
              node("second", "FunctionOutput", [edge("A", "inverse")], Id="second-guid")]}}
    call = node("call", "MaterialFunctionCall", [edge("FunctionInputs[0].Input", "value")],
                MaterialFunction={"object": "/Game/Function.F"},
                FunctionInputs={"items": [{"fields": {"ExpressionInputId": "in-guid"}}]},
                # Deliberately reversed output serialization order: mapping must follow GUIDs.
                FunctionOutputs={"items": [{"fields": {"ExpressionOutputId": "second-guid"}},
                                            {"fields": {"ExpressionOutputId": "first-guid"}}]})
    material = {"status": "VERIFIED", "source": {"engine": "5.1.1"},
                "graph": {"nodes": [node("value", "Constant", R=.25), call],
                          "material_outputs": [edge("EmissiveColor", "call"), edge("Opacity", "call", 1)]}}
    return material, fn


class MaterialFunctionsTests(unittest.TestCase):
    def test_malformed_pin_array_is_causal_reject_not_batch_crash(self):
        for field in ('FunctionInputs', 'FunctionOutputs'):
            for value in ('None', {'items': 'invalid'}):
                material, fn = fixtures()
                material['graph']['nodes'][1]['attributes'][field] = value
                with self.assertRaisesRegex(UEAssetError, 'FUNCTION_PIN_ARRAY_ENCODING_INVALID'):
                    expand_functions(material, contracts=[fn])

    def test_guid_mapping_and_independent_invocations(self):
        material, fn = fixtures()
        other = copy.deepcopy(material["graph"]["nodes"][1]); other["object"] = "other"
        other["inputs"][0]["expression"]["object"] = "value2"
        material["graph"]["nodes"] += [node("value2", "Constant", R=.75), other]
        material["graph"]["material_outputs"][1]["expression"]["object"] = "other"
        expanded, receipts = expand_functions(material, contracts=[fn])
        self.assertEqual(len(receipts), 2)
        self.assertEqual(expanded["graph"]["material_outputs"][0]["expression"]["object"], "call::second")
        self.assertEqual(expanded["graph"]["material_outputs"][1]["expression"]["object"], "other::first")
        self.assertEqual(compile_kernel(plan_material(expanded))["status"], "LOWERED_HOST_ONLY")
        self.assertNotIn("call::input", [n["object"] for n in material["graph"]["nodes"]])

    def test_preview_dependency_only_when_default_authorized(self):
        material, fn = fixtures()
        material["graph"]["nodes"][1]["inputs"] = []
        inp = fn["graph"]["nodes"][0]
        inp["inputs"] = [edge("Preview", "preview")]
        fn["graph"]["nodes"].append(node("preview", "Constant", R=.6))
        with self.assertRaisesRegex(UEAssetError, "REQUIRED_INPUT_UNBOUND"):
            expand_functions(material, contracts=[fn])
        inp["attributes"]["bUsePreviewValueAsDefault"] = True
        expanded, _ = expand_functions(material, contracts=[fn])
        self.assertEqual(compile_kernel(plan_material(expanded))["status"], "LOWERED_HOST_ONLY")

    def test_missing_body_stays_blocked(self):
        material, _ = fixtures()
        expanded, receipts = expand_functions(material)
        self.assertEqual(receipts, [])
        self.assertEqual(compile_kernel(plan_material(expanded))["status"], "BLOCKED")

    def test_literal_preview_and_constructor_input_width(self):
        material,fn=fixtures();material['graph']['nodes'][1]['inputs']=[]
        attrs=fn['graph']['nodes'][0]['attributes']
        attrs.update(bUsePreviewValueAsDefault=True,PreviewValue=dict(x=.6,y=.2,z=.3,w=.4))
        expanded,_=expand_functions(material,contracts=[fn])
        self.assertEqual(compile_kernel(plan_material(expanded))['status'],'LOWERED_HOST_ONLY')
        del attrs['InputType']
        expanded,_=expand_functions(material,contracts=[fn])
        literal=next(n for n in expanded['graph']['nodes'] if n['object']=='call::input')
        self.assertEqual(literal['class'],'MaterialExpressionConstant3Vector')
        attrs['bUsePreviewValueAsDefault']=False
        with self.assertRaisesRegex(UEAssetError,'REQUIRED_INPUT_UNBOUND'):
            expand_functions(material,contracts=[fn])

    def test_editor_guid_format_and_exact_engine_build_alias(self):
        material,fn=fixtures()
        material['source']['engine']='5.1.1-23901901 ++UE5+Release-5.1'
        fn['source']['engine']='5.1.1-23901901+++UE5+Release-5.1'
        compact='9D6745D9443E616DF97D4B987DA06F15'
        fn['graph']['nodes'][0]['attributes']['Id']=compact
        call=material['graph']['nodes'][1]
        call['attributes']['FunctionInputs']['items'][0]['fields']['ExpressionInputId']='9d6745d9-443e616d-f97d4b98-7da06f15'
        expanded,receipts=expand_functions(material,contracts=[fn])
        self.assertEqual(len(receipts),1)
        self.assertEqual(compile_kernel(plan_material(expanded))['status'],'LOWERED_HOST_ONLY')
        fn['source']['engine']='5.1.1-23901902+++UE5+Release-5.1'
        with self.assertRaisesRegex(UEAssetError,'ENGINE_VERSION_MISMATCH'):
            expand_functions(material,contracts=[fn])
        fn['source']['engine']=material['source']['engine']
        fn['graph']['nodes'][0]['attributes']['Id']='AD6745D9443E616DF97D4B987DA06F15'
        with self.assertRaisesRegex(UEAssetError,'INPUT_GUID_NOT_IN_CALL'):
            expand_functions(material,contracts=[fn])

    def test_invalid_guid_and_version_fail_closed(self):
        material, fn = fixtures()
        fn["source"]["engine"] = "5.4.0"
        with self.assertRaisesRegex(UEAssetError, "ENGINE_VERSION_MISMATCH"):
            expand_functions(material, contracts=[fn])
        fn["source"]["engine"] = "5.1.1"
        fn["graph"]["nodes"][0]["attributes"]["Id"] = "wrong"
        with self.assertRaisesRegex(UEAssetError, "INPUT_GUID_NOT_IN_CALL"):
            expand_functions(material, contracts=[fn])

    def test_recursive_call_rejected(self):
        material, fn = fixtures()
        nested = copy.deepcopy(material["graph"]["nodes"][1])
        nested["object"] = "nested"
        nested["inputs"][0]["expression"]["object"] = "input"
        fn["graph"]["nodes"].append(nested)
        fn["graph"]["nodes"][3]["inputs"][0]["expression"]["object"] = "nested"
        with self.assertRaisesRegex(UEAssetError, "RECURSIVE_CALL"):
            expand_functions(material, contracts=[fn])
