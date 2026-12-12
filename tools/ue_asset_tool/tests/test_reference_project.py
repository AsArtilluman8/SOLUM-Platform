import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ueassettool.material_formula import formulas_text, material_formulas
from ueassettool.reference_project import (
    build_index, classify, graph_summary, node_label, summarize_material, techniques_for,
)


def node(name, short, inputs=(), **attributes):
    return {"object": f"/Game/M.M:{name}", "name": name, "class": "MaterialExpression" + short,
            "attributes": attributes, "inputs": list(inputs)}


def wire(slot, target, output_index=0, mask=None, input_name=""):
    return {"slot": slot, "connected": True, "expression": {"object": f"/Game/M.M:{target}"},
            "output_index": output_index, "mask": mask or {"enabled": 0}, "serialized_input_name": input_name}


def water_contract():
    nodes = [
        node("Shallow", "VectorParameter", ParameterName="ShallowColor",
             DefaultValue={"R": 0.1, "G": 0.5, "B": 0.6, "A": 1.0}),
        node("Deep", "VectorParameter", ParameterName="DeepColor",
             DefaultValue={"R": 0.0, "G": 0.1, "B": 0.2, "A": 1.0}),
        node("Depth", "ScalarParameter", ParameterName="DepthScale", DefaultValue=250.0),
        node("PixDepth", "PixelDepth"),
        node("Div", "Divide", [wire("A", "PixDepth"), wire("B", "Depth")]),
        node("Sat", "Saturate", [wire("Input", "Div")]),
        node("Lerp", "LinearInterpolate", [wire("A", "Shallow"), wire("B", "Deep"), wire("Alpha", "Sat")]),
        node("Foam", "TextureSampleParameter2D", [wire("Coordinates", "Pan")], ParameterName="FoamMask",
             Texture={"package_index": -3, "object": "/Game/T/T_Foam.T_Foam"}),
        node("Pan", "Panner", [], SpeedX=0.05, SpeedY=0.0),
        node("Flow", "MaterialFunctionCall", [wire("FunctionInputs[0].Input", "Sat", input_name="Speed")],
             MaterialFunction={"package_index": -5, "object": "/Game/F/MF_FlowMap.MF_FlowMap"},
             FunctionOutputs={"items": [{"fields": {"Output": {"fields": {"OutputName": "UV"}}}},
                                        {"fields": {"Output": {"fields": {"OutputName": "Blend"}}}}]}),
        node("Caustic", "Custom", [wire("Inputs[0].Input", "Flow", output_index=1)], Description="Caustics",
             Code="return sin(t*6.2831);", OutputType="CMOT_Float1",
             Inputs={"items": [{"fields": {"InputName": "t"}}]}),
        node("Add", "Add", [wire("A", "Lerp"), wire("B", "Foam", output_index=1)]),
        node("Mul", "Multiply", [wire("A", "Caustic")], ConstB=0.5),
    ]
    outputs = [
        {"slot": "BaseColor", "connected": True, "expression": {"object": "/Game/M.M:Add"}, "output_index": 0,
         "mask": {"enabled": 0}},
        {"slot": "EmissiveColor", "connected": True, "expression": {"object": "/Game/M.M:Mul"}, "output_index": 0,
         "mask": {"enabled": 0}},
        {"slot": "Opacity", "connected": False, "expression": {"object": None}},
    ]
    return {"asset_kind": "material_graph", "status": "VERIFIED", "roots": [{"class": "Material", "attributes": {}}],
            "graph": {"node_count": len(nodes), "nodes": nodes, "material_outputs": outputs},
            "parameters": [{"name": "DepthScale", "class": "MaterialExpressionScalarParameter", "default_value": 250.0}]}


class ProjectCacheTests(unittest.TestCase):
    def test_texture_all_upgrades_inventory_only_cache(self):
        from unittest.mock import patch
        from ueassettool.reference_project import decode_project

        with TemporaryDirectory() as td:
            out = Path(td)
            key = "FluidFlux/Demo/T_Color"
            record = {"key": key, "size": 1, "family": "texture", "classes": ["Texture2D"],
                      "path": str(out / "T_Color.uasset")}
            with patch("ueassettool.reference_project.inventory", return_value={"assets": [record]}), \
                    patch("ueassettool.reference_project.export_texture", return_value={"status": "VERIFIED"}) as export:
                decode_project(out, out, textures="water", log=lambda _: None)
                export.assert_not_called()
                upgraded = decode_project(out, out, textures="all", log=lambda _: None)
                cached = decode_project(out, out, textures="all", log=lambda _: None)
                self.assertEqual(upgraded["decoded"], 1)
                self.assertEqual(cached["reused"], 1)
                export.assert_called_once()


class MaterialFormulaTests(unittest.TestCase):
    def test_outputs_formulas_parameters_and_custom_code(self):
        result = material_formulas(water_contract())
        self.assertEqual(result["status"], "DESCRIBED")
        outputs = {item["output"]: item["expr"] for item in result["outputs"]}
        self.assertEqual(set(outputs), {"BaseColor", "EmissiveColor"})
        # Sat feeds both the lerp and the flow function: one shared temporary.
        self.assertEqual([item["name"] for item in result["statements"]], ["t0_Saturate"])
        self.assertEqual(result["statements"][0]["expr"], "saturate((PixelDepth / $DepthScale))")
        self.assertEqual(outputs["BaseColor"],
                         "(lerp($ShallowColor, $DeepColor, t0_Saturate) + "
                         "tex($FoamMask, pan(UV0, Time, float2(0.05, 0))).r)")
        self.assertEqual(outputs["EmissiveColor"], "(custom:Caustics(t=MF_FlowMap(Speed=t0_Saturate).Blend) * 0.5)")
        self.assertEqual(result["custom_code"]["Caustics"]["code"], "return sin(t*6.2831);")
        self.assertEqual(result["function_calls"], {"MF_FlowMap": 1})
        self.assertEqual(result["textures"], {"$FoamMask": "T_Foam"})
        self.assertIn("DepthScale", result["parameters"])
        self.assertIn("BaseColor = (lerp(", formulas_text(result))

    def test_function_outputs_and_mask(self):
        contract = {"graph": {"nodes": [
            node("In", "FunctionInput", InputName="Height"),
            node("Mask", "ComponentMask", [wire("Input", "In")], R=1, G=1),
            node("Out", "FunctionOutput", [wire("A", "Mask", mask={"enabled": 1, "r": 1, "g": 0, "b": 0, "a": 0})],
                 OutputName="Slope"),
        ], "material_outputs": []}}
        result = material_formulas(contract)
        self.assertEqual(result["outputs"], [{"output": "out.Slope", "expr": "in.Height.rg.r"}])

    def test_unknown_class_is_generic_not_guessed(self):
        contract = {"graph": {"nodes": [
            node("X", "SceneDepth", [], InputMode="SCDM_ScreenPosition"),
        ], "material_outputs": [{"slot": "Opacity", "connected": True, "expression": {"object": "/Game/M.M:X"},
                                  "output_index": 0}]}}
        self.assertEqual(material_formulas(contract)["outputs"][0]["expr"], "SceneDepth(InputMode=SCDM_ScreenPosition)")

    def test_unserialized_class_defaults(self):
        contract = {"graph": {"nodes": [
            node("T", "Time"),
            node("S", "Sine", [wire("Input", "T")]),
            node("Sub", "Subtract", [wire("B", "S")]),
            node("Div", "Divide", [wire("A", "Sub")]),
        ], "material_outputs": [{"slot": "Opacity", "connected": True, "expression": {"object": "/Game/M.M:Div"},
                                  "output_index": 0}]}}
        self.assertEqual(material_formulas(contract)["outputs"][0]["expr"], "((1 - sin(Time * 6.28319)) / 2)")


class ReferenceProjectTests(unittest.TestCase):
    def test_classify_and_techniques(self):
        self.assertEqual(classify({"Material", "MaterialExpressionAdd"}), "material")
        self.assertEqual(classify({"NiagaraSystem"}), "niagara")
        self.assertEqual(classify({"Blueprint", "BlueprintGeneratedClass", "K2Node_CallFunction"}), "blueprint")
        self.assertEqual(classify({"Texture2D"}), "texture")
        self.assertEqual(classify({"StaticMesh"}), "skip")
        self.assertEqual(classify({"BP_Buoyancy_C"}), "data")
        found = techniques_for("FluidFlux/Simulation/M_ShallowWaterVelocity FoamMask MF_FlowMap T_Caustics DA_Buoyancy")
        for name in ("shallow_water_simulation", "flow_map", "foam", "caustics", "buoyancy"):
            self.assertIn(name, found)

    def test_blueprint_node_labels_and_graph(self):
        call = {"class": "K2Node_CallFunction", "properties": {"FunctionReference": {"properties": [
            {"name": "MemberParent", "value": {"package_index": -2, "object": "/Script/Engine.KismetRenderingLibrary"},
             "decode_status": "decoded"},
            {"name": "MemberName", "value": "DrawMaterialToRenderTarget", "decode_status": "decoded"}]}}}
        event = {"class": "K2Node_CustomEvent", "properties": {"CustomFunctionName": "SimulationStep"}}
        self.assertEqual(node_label(call), "CallFunction:KismetRenderingLibrary.DrawMaterialToRenderTarget")
        self.assertEqual(node_label(event), "CustomEvent:SimulationStep")
        summary = graph_summary({"graphs": [{"graph": "/Game/BP.BP:EventGraph", "nodes": [event, call, call],
                                             "edges": [{}]}]})
        self.assertEqual(summary[0]["graph"], "EventGraph")
        self.assertEqual(summary[0]["nodes"], ["CustomEvent:SimulationStep",
                                               "CallFunction:KismetRenderingLibrary.DrawMaterialToRenderTarget"])

    def test_index_lists_techniques_formulas_and_pending(self):
        contract = water_contract()
        summary = summarize_material(contract, material_formulas(contract))
        with TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "INVENTORY.json").write_text(json.dumps({"content_root": "/x/Content", "assets": [
                {"key": "FluidFlux/Surface/M_WaterSurface", "family": "material"},
                {"key": "FluidFlux/Foam/T_Foam", "family": "texture"},
            ]}))
            brief = out / "summaries" / "FluidFlux" / "Surface" / "M_WaterSurface.json"
            brief.parent.mkdir(parents=True)
            brief.write_text(json.dumps({"key": "FluidFlux/Surface/M_WaterSurface", "family": "material",
                                         "classes": ["Material"], "summary": summary}))
            result = build_index(out, title="Fluid Flux")
            text = (out / "INDEX.md").read_text()
        self.assertEqual(result["pending"], 1)
        self.assertIn("foam", result["techniques"])
        self.assertIn("[FluidFlux/Surface/M_WaterSurface](assets/FluidFlux/Surface/M_WaterSurface.json)", text)
        self.assertIn("DepthScale=250", text)
        self.assertIn("return sin(t*6.2831);", text)
        self.assertIn("pending: FluidFlux/Foam/T_Foam", text)


if __name__ == "__main__":
    unittest.main()
