import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ueassettool.renderer_plan import plan_renderers


class RendererPlanTests(unittest.TestCase):
    def test_source_material_binding_join_uses_exact_renderer_and_variant(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        from ueassettool.errors import UEAssetError
        with TemporaryDirectory() as temporary:
            material=Path(temporary)/'m.json'
            material.write_text(json.dumps({'roots':[{'class':'Material','object':'/Game/M.M'}]}))
            native='/Game/Fx.Fx:Emitter.Renderer'
            owner=native.replace(':','.',1)
            source={'coverage':{'renderer_count':1,'active_emitter_handle_status':'VERIFIED'},
                    'game_dependencies':[{'object':'/Game/M.M','class':'Material'}],
                    'renderers':[{'object':owner,'class':'NiagaraSpriteRendererProperties',
                                  'truth_status':'VERIFIED','references':['/Game/M.M']}]}
            kernel={'status':'LOWERED_HOST_ONLY','required_inputs':['dynamic1'],
                    'resources':[],'outputs':{'EmissiveColor':['vec3(1.0)',3],'Opacity':['1.0',1]},
                    'material_contract':{'blend':'add','shading':'unlit','two_sided':True}}
            record={'source_renderer':native,'stream_contract':SOURCE_INDEXED_MATERIAL_STREAM}
            bundle={'rows':[{'source_renderer_material':record}]}
            rows=plan_renderers(source,[{'material':str(material),'kernel':kernel}],
                                source_material_bundle=bundle)['renderers']
            self.assertEqual(rows[0]['source_renderer_material'],record)
            self.assertNotIn('SOURCE_MATERIAL_STREAM_RENDERER_KIND_MISMATCH',rows[0]['adapter_blockers'])
            # An unimplemented stream identity cannot grant admission.
            record['stream_contract']='SPRITE_MATERIAL_STREAM_NOT_IMPLEMENTED'
            rejected=plan_renderers(source,[{'material':str(material),'kernel':kernel}],
                                    source_material_bundle=bundle)['renderers'][0]
            self.assertTrue(rejected['adapter_blockers'])
            bundle['rows']*=2
            with self.assertRaises(UEAssetError):
                plan_renderers(source,[],source_material_bundle=bundle)
    def test_component_renderer_requires_world_consumer_not_invented_material(self):
        source = {"coverage": {"renderer_count": 1,
                               "active_emitter_handle_status": "VERIFIED"},
                  "game_dependencies": [], "renderers": [{
                      "object": "Effect.ComponentRenderer", "class": "NiagaraComponentRendererProperties",
                      "truth_status": "VERIFIED", "references": ["Effect.ComponentRenderer.NativeTemplate"],
                      "component_serialized_bindings": {"ComponentCountLimit": 3,
                          "PropertyBindings": {"items": [{"source": "Particles.Radius"}]}}}]}
        plan = plan_renderers(source, [])
        row = plan["renderers"][0]
        self.assertEqual(row["kind"], "COMPONENT")
        self.assertIsNone(row["material"])
        self.assertEqual(row["component_template_references"], source["renderers"][0]["references"])
        self.assertEqual(row["component_serialized_bindings"], source["renderers"][0]["component_serialized_bindings"])
        row["component_serialized_bindings"]["PropertyBindings"]["items"][0]["source"] = "MUTATION"
        self.assertEqual(source["renderers"][0]["component_serialized_bindings"]["PropertyBindings"]["items"][0]["source"],
                         "Particles.Radius")
        self.assertEqual(row["blockers"], ["CURRENT_COMPONENT_RENDERER_EXECUTOR_REQUIRED"])
        self.assertEqual(row["physical_executor"], "UNVERIFIED")
        self.assertFalse(plan["ready_for_capture"])
        source["renderers"][0]["truth_status"] = "UNASSESSED"
        row = plan_renderers(source, [])["renderers"][0]
        self.assertIn("RENDERER_TYPE_OR_DECODE_UNVERIFIED", row["blockers"])
        self.assertNotIn("MATERIAL_UNKNOWN", row["blockers"])

    def test_mesh_uses_only_verified_matching_single_slot_material(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "chain.json"
            material.write_text(json.dumps({"roots": [{"class": "Material",
                "object": "/Game/Effects/M_Chain.M_Chain"}]}))
            kernel = {"status": "LOWERED_HOST_ONLY", "blockers": [],
                      "required_inputs": [], "resources": [],
                      "glsl_body": "float n0=1.0;",
                      "outputs": {"EmissiveColor": ["vec3(n0)", 3], "Opacity": ["n0", 1]},
                      "material_contract": {"blend": "add", "shading": "unlit",
                                            "two_sided": True, "mask_threshold": 0.3333}}
            owner = "Effect.Chain.MeshRenderer"
            mesh = "/Game/Effects/SM_Chain.SM_Chain"
            source = {"coverage": {"renderer_count": 1,
                                    "active_emitter_handle_status": "VERIFIED"},
                      "game_dependencies": [{"object": mesh, "class": "StaticMesh"}],
                      "renderers": [{"object": owner,
                                     "class": "NiagaraMeshRendererProperties",
                                     "truth_status": "VERIFIED", "references": [mesh]}],
                      "mesh_material_slots": [{"owner": owner, "mesh": mesh,
                                               "status": "VERIFIED_SINGLE_SLOT",
                                               "material": "/Game/Effects/M_Chain.M_Chain"}]}
            items = [{"material": str(material), "kernel": kernel}]
            row = plan_renderers(source, items)["renderers"][0]
            self.assertEqual(row["material"], "/Game/Effects/M_Chain.M_Chain")
            self.assertEqual(row["material_origin"], "VERIFIED_MESH_SINGLE_SLOT")
            self.assertEqual(row["adapter_blockers"], [])
            source["mesh_material_slots"][0]["mesh"] = "/Game/Effects/Other.Other"
            rejected = plan_renderers(source, items)["renderers"][0]
            self.assertIsNone(rejected["material"])
            self.assertIn("MESH_SLOT_MATERIAL_UNVERIFIED", rejected["blockers"])

    def test_depth_adapter_requires_same_explicit_contract_as_compiled_program(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "depth.json"
            material.write_text(json.dumps({"roots": [{"class": "Material", "object": "/Game/Depth.Depth"}]}))
            kernel = {"status": "LOWERED_HOST_ONLY", "blockers": [],
                      "required_inputs": ["particleColor", "linearSceneDepthCm",
                                          "linearFragmentDepthCm", "ueMobileDepthClamp"],
                      "resources": [],
                      "glsl_body": "float n0=1.0;",
                      "outputs": {"EmissiveColor": ["vec3(n0)", 3], "Opacity": ["n0", 1]},
                      "material_contract": {"blend": "transparent", "shading": "unlit",
                                            "two_sided": True, "mask_threshold": 0.3333}}
            source = {"coverage": {"renderer_count": 1, "active_emitter_handle_status": "VERIFIED"},
                      "game_dependencies": [{"object": "/Game/Depth.Depth", "class": "Material"}],
                      "renderers": [{"object": "Effect.Sprite", "class": "NiagaraSpriteRendererProperties",
                                     "sub_image_size": {"x": 8.0, "y": 8.0},
                                     "sub_image_blend": False,
                                     "truth_status": "VERIFIED", "material": {"object": "/Game/Depth.Depth"},
                                     "references": ["/Game/Depth.Depth"]}]}
            items = [{"material": str(material), "kernel": kernel}]
            blocked = plan_renderers(source, items)
            self.assertIn("FILAMENT_INPUT_BINDING_UNSUPPORTED:",
                          blocked["renderers"][0]["host_adapter"])
            contract = {"source": "FULL_RES_CURRENT_OPAQUE_COLOR_COPY",
                        "ue_mobile_depth_clamp": True}
            certified = plan_renderers(source, items, scene_depth_contract=contract)
            self.assertEqual(certified["renderers"][0]["host_adapter"],
                             "HOST_ADAPTER_AVAILABLE_PHYSICAL_UNVERIFIED")
            self.assertEqual(certified["renderers"][0]["adapter_blockers"], [])
            self.assertEqual(certified["renderers"][0]["sub_image_size"], {"x": 8.0, "y": 8.0})
            self.assertIs(certified["renderers"][0]["sub_image_blend"], False)
            self.assertEqual(certified["renderers"][0]["physical_executor"], "UNVERIFIED")

    def test_cooked_none_package_resolves_only_exact_source_suffix(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "cooked.json"
            material.write_text(json.dumps({"status": "VERIFIED",
                "source": {"path": "/verified/payload/Portal/Material/MI/MI_One.uasset"},
                "material_instances": [{"object": "None.MI_One"}]}))
            reference = "/Game/Portal/Material/MI/MI_One.MI_One"
            source = {"coverage": {"renderer_count": 1, "active_emitter_handle_status": "VERIFIED"},
                "game_dependencies": [{"object": reference, "class": "MaterialInstanceConstant"}],
                "renderers": [{"object": "Effect.Sprite", "class": "NiagaraSpriteRendererProperties",
                               "truth_status": "VERIFIED", "material": {"object": reference},
                               "references": [reference]}]}
            plan = plan_renderers(source, [{"instance": str(material),
                "kernel": {"status": "BLOCKED", "blockers": [{"reason_code": "EXACT_UNSUPPORTED"}]}}])
            self.assertEqual(plan["renderers"][0]["host_adapter"],
                             "MATERIAL_KERNEL_NOT_LOWERED")
            self.assertEqual(plan["renderers"][0]["adapter_blockers"],
                             ["MATERIAL_KERNEL_NOT_LOWERED", "EXACT_UNSUPPORTED",
                              "FILAMENT_MATERIAL_CONTRACT_UNVERIFIED",
                              "FILAMENT_VISIBLE_COLOR_OUTPUT_MISSING"])

    def test_real_material_and_engine_ribbon_are_separate_owners(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "m.json"
            material.write_text(json.dumps({"roots": [{"class": "Material", "object": "/Game/M.M"}]}))
            kernel = {"status": "LOWERED_HOST_ONLY", "required_inputs": ["sourceUv0"],
                      "outputs": {"EmissiveColor": ["vec3(1.0)", 3], "OpacityMask": ["1.0", 1]},
                      "glsl_body": "float n0=1.0;",
                      "material_contract": {"blend": "masked", "shading": "unlit",
                                            "two_sided": False, "mask_threshold": 0.3333}}
            source = {"coverage": {"renderer_count": 2, "active_emitter_handle_status": "VERIFIED"},
                "game_dependencies": [
                    {"object": "/Game/M.M", "class": "Material"},
                    {"object": "/Game/Mesh.Mesh", "class": "StaticMesh"}],
                "renderers": [
                    {"object": "Effect.Mesh", "class": "NiagaraMeshRendererProperties", "truth_status": "VERIFIED",
                     "references": ["/Game/M.M", "/Game/Mesh.Mesh"]},
                    {"object": "Effect.Ribbon", "class": "NiagaraRibbonRendererProperties", "truth_status": "VERIFIED",
                     "material": {"object": "/Niagara/DefaultAssets/DefaultRibbonMaterial.DefaultRibbonMaterial"},
                     "references": []}]}
            plan = plan_renderers(source, [{"material": str(material), "kernel": kernel}])
            self.assertEqual(plan["active_renderer_count"], 2)
            self.assertEqual(plan["renderers"][0]["material"], "/Game/M.M")
            self.assertEqual(plan["renderers"][0]["host_adapter"], "HOST_ADAPTER_AVAILABLE_PHYSICAL_UNVERIFIED")
            self.assertEqual(plan["renderers"][1]["blockers"], ["ENGINE_MATERIAL_CONTRACT_REQUIRED"])
            self.assertEqual(plan["missing_capabilities"][0]["affected_renderer_count"], 1)
            self.assertFalse(plan["ready_for_capture"])

    def test_source_tube_is_not_promoted_to_existing_flat_ribbon(self):
        source = {"coverage": {"renderer_count": 1, "active_emitter_handle_status": "VERIFIED"},
                  "game_dependencies": [], "renderers": [{
                      "object": "Effect.Ribbon", "class": "NiagaraRibbonRendererProperties",
                      "truth_status": "VERIFIED", "material": {
                          "object": "/Niagara/DefaultAssets/DefaultRIbbonMaterial.DefaultRibbonMaterial"},
                      "ribbon_serialized_bindings": {"Shape": "ENiagaraRibbonShapeMode::Tube"},
                      "references": []}]}
        row = plan_renderers(source, [])["renderers"][0]
        self.assertEqual(row["ribbon_source_shape"], "ENiagaraRibbonShapeMode::Tube")
        self.assertIn("RIBBON_TUBE_GEOMETRY_NOT_EXECUTED", row["blockers"])
        self.assertIn("ENGINE_MATERIAL_CONTRACT_REQUIRED", row["blockers"])

    def test_explicit_engine_material_kernel_removes_only_material_blocker(self):
        with TemporaryDirectory() as temporary:
            mounted = Path(temporary) / "Niagara"
            material = mounted / "DefaultAssets/DefaultRibbonMaterial.uasset"
            material.parent.mkdir(parents=True)
            material.write_bytes(b"asset")
            contract = Path(temporary) / "contract.json"
            contract.write_text(json.dumps({"status": "VERIFIED", "source": {
                "path": str(material)}, "roots": [{"class": "Material",
                "object": "None.DefaultRibbonMaterial"}]}))
            identity = "/Niagara/DefaultAssets/DefaultRibbonMaterial.DefaultRibbonMaterial"
            source = {"coverage": {"renderer_count": 1,
                                    "active_emitter_handle_status": "VERIFIED"},
                      "game_dependencies": [], "renderers": [{
                          "object": "Effect.Ribbon", "class": "NiagaraRibbonRendererProperties",
                          "truth_status": "VERIFIED", "material": {"object": identity},
                          "references": []}]}
            kernel = {"status": "LOWERED_HOST_ONLY", "blockers": [],
                      "required_inputs": ["particleColor", "sourceUv0"], "resources": [],
                      "glsl_body": "float n0=1.0;",
                      "outputs": {"EmissiveColor": ["vec3(n0)", 3], "Opacity": ["n0", 1]},
                      "material_contract": {"blend": "add", "shading": "unlit",
                                            "two_sided": False, "mask_threshold": 0.3333}}
            row = plan_renderers(source, [{"material": str(contract), "kernel": kernel}],
                                 mount_roots={"Niagara": mounted})["renderers"][0]
            self.assertEqual(row["adapter_blockers"], [])
            self.assertEqual(row["host_adapter"], "HOST_ADAPTER_AVAILABLE_PHYSICAL_UNVERIFIED")
            self.assertEqual(row["physical_executor"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
