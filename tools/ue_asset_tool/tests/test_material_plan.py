import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from ueassettool.material_plan import plan_material, source_matches_mount_reference
from ueassettool.errors import UEAssetError


def node(name, kind, **attributes):
    return {"object": name, "class": "MaterialExpression" + kind,
            "parse_status": "decoded_properties", "attributes": attributes, "inputs": []}


def link(slot, target):
    return {"slot": slot, "connected": True, "expression": {"object": target}}


class MaterialPlanTests(unittest.TestCase):
    def test_explicit_mount_resolves_verified_overlay_link_both_sides(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary);physical=root/'original.uasset';physical.write_bytes(b'fixture')
            mount=root/'Engine';logical=mount/'Functions/Test.uasset'
            logical.parent.mkdir(parents=True);logical.symlink_to(physical)
            document=dict(status='VERIFIED',source=dict(package='None',path=str(logical)))
            mounts={'Engine':mount}
            self.assertTrue(source_matches_mount_reference(document,'/Engine/Functions/Test.Test',mounts))
            self.assertFalse(source_matches_mount_reference(document,'/Engine/Functions/Other.Other',mounts))
            self.assertFalse(source_matches_mount_reference(document,'/Engine/../Test.Test',mounts))
            self.assertFalse(source_matches_mount_reference(document,'/Engine/Functions/Test.Test',{}))

    def test_source_normal_space_and_refraction_bias_are_retained(self):
        material = self.fixture()
        material['roots'] = [{'class': 'Material', 'object': 'material', 'attributes': {}}]
        contract = plan_material(material)['material_contract']
        self.assertIs(contract['bTangentSpaceNormal'], True)
        self.assertEqual(contract['RefractionDepthBias'], 0.0)
        self.assertEqual(contract['RefractionMode'], 'RM_IndexOfRefraction')
        attributes = material['roots'][0]['attributes']
        attributes.update(bTangentSpaceNormal=False, RefractionDepthBias=2.5)
        contract = plan_material(material)['material_contract']
        self.assertIs(contract['bTangentSpaceNormal'], False)
        self.assertEqual(contract['RefractionDepthBias'], 2.5)
        attributes['RefractionMode']='RM_PixelNormalOffset'
        self.assertEqual(plan_material(material)['material_contract']['RefractionMode'], 'RM_PixelNormalOffset')
        attributes['RefractionMode']='invented'
        with self.assertRaisesRegex(UEAssetError, 'MATERIAL_SOURCE_REFRACTION_MODE_UNSUPPORTED'):
            plan_material(material)
        attributes.pop('RefractionMode')
        self.assertEqual(contract['property_provenance']['bTangentSpaceNormal'], 'serialized_parent')
        attributes['bTangentSpaceNormal'] = 1
        with self.assertRaisesRegex(UEAssetError, 'MATERIAL_SOURCE_INPUT_PROPERTY_INVALID'):
            plan_material(material)

    def test_deferred_decal_domain_is_preserved_not_replaced_by_surface_contract(self):
        material=self.fixture()
        material['roots']=[{'class':'Material','object':'material','attributes':{
            'MaterialDomain':'MD_DeferredDecal','BlendMode':'BLEND_Translucent'}}]
        contract=plan_material(material)['material_contract']
        self.assertEqual(contract['domain'],'MD_DeferredDecal')
        self.assertEqual(contract['property_provenance']['MaterialDomain'],'serialized_parent')

    def test_ue51_instance_inherits_parent_render_contract_not_serialized_inactive_values(self):
        material = self.fixture()
        material["roots"] = [{"class": "Material", "object": "material", "attributes": {
            "BlendMode": "BLEND_Translucent", "ShadingModel": "MSM_Unlit", "TwoSided": True}}]
        instance = {"status": "VERIFIED", "source": {"engine": "5.1.1"},
            "material_instances": [{"parent": {"object": "material"},
                "base_property_overrides": {
                    "serialized_fields": {"BlendMode": "BLEND_Opaque",
                                          "ShadingModel": "MSM_DefaultLit"},
                    "override_flags": {},
                    "provenance": {"container": {"decode_status": "decoded"}}}}]}
        contract = plan_material(material, instance)["material_contract"]
        self.assertEqual((contract["blend"], contract["shading"], contract["two_sided"]),
                         ("transparent", "unlit", True))
        instance["material_instances"][0]["base_property_overrides"]["override_flags"] = {
            "bOverride_ShadingModel": True}
        self.assertEqual(plan_material(material, instance)["material_contract"]["shading"], "lit")
        instance['material_instances'][0]['base_property_overrides']['override_flags']={
            'bOverride_TwoSided':True}
        defaulted=plan_material(material,instance)['material_contract']
        self.assertFalse(defaulted['two_sided'])
        self.assertEqual(defaulted['property_provenance']['TwoSided'],
            'UE5.1_FMaterialInstanceBasePropertyOverrides_constructor')
        base=instance['material_instances'][0]['base_property_overrides']
        base['override_flags']={'bOverride_ShadingModel':True,'bOverride_BlendMode':True}
        base['serialized_fields']={}
        missing=plan_material(material,instance)['material_contract']
        self.assertEqual((missing['blend'],missing['shading']),('opaque','lit'))
        material['source']['engine']='5.1.1-23901901+++UE5+Release-5.1'
        instance['source'].update(engine='4.27.1-17735300 ++UE4+Release-4.27',sha256='a'*64)
        self.assertIsNone(plan_material(material,instance)['material_contract'])
        instance['source']['loaded_execution']={'authority':'HASH_BOUND_UNCHANGED_EDITOR_INSTANCE',
            'engine':'5.1.1-23901901+++UE5+Release-5.1','original_source_sha256':'a'*64,
            'loaded_graph_sha256':'b'*64,'index_sha256':'c'*64}
        self.assertEqual(plan_material(material,instance)['material_contract']['shading'],'lit')
        instance['source']['loaded_execution']['original_source_sha256']='d'*64
        with self.assertRaisesRegex(UEAssetError,'LOADED_EXECUTION_PROOF_INVALID'):
            plan_material(material,instance)
        instance['source'].pop('loaded_execution');instance['source']['engine']='5.1.1'
        instance["material_instances"][0]["base_property_overrides"]["override_flags"] = {
            "bOverride_UnknownProperty": True}
        self.assertIsNone(plan_material(material, instance)["material_contract"])

    def test_ue51_direct_masked_unlit_root_retains_clip_contract(self):
        material = self.fixture()
        material["roots"] = [{"class": "Material", "object": "material", "attributes": {
            "BlendMode": "BLEND_Masked", "ShadingModel": "MSM_Unlit"}}]
        plan = plan_material(material)
        self.assertEqual(plan["material_contract"]["mask_threshold"], 0.3333)
        self.assertEqual(plan["material_contract"]["threshold_source"], "UE5.1_UMaterial_constructor")
        material["roots"][0]["attributes"]["OpacityMaskClipValue"] = 0.42
        self.assertEqual(plan_material(material)["material_contract"]["mask_threshold"], 0.42)
        material["source"]["engine"] = "unknown"
        self.assertIsNone(plan_material(material)["material_contract"])

    def test_ue50_direct_additive_unlit_root_has_versioned_contract(self):
        material = self.fixture("5.0.0-19002957 ++UE5+Release-5.0")
        material["roots"] = [{"class": "Material", "object": "material", "attributes": {
            "BlendMode": "BLEND_Additive", "ShadingModel": "MSM_Unlit"}}]
        contract = plan_material(material)["material_contract"]
        self.assertEqual((contract["blend"], contract["shading"], contract["two_sided"]),
                         ("add", "unlit", False))
        self.assertEqual(contract["property_provenance"]["TwoSided"],
                         "UE5.0_UMaterial_constructor")

    def test_explicit_mount_accepts_ue_fname_case_but_not_wrong_package(self):
        with TemporaryDirectory() as temporary:
            mounted = Path(temporary) / "Niagara"
            source = mounted / "DefaultAssets/DefaultRIbbonMaterial.uasset"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"asset")
            document = {"status": "VERIFIED", "source": {"path": str(source)}}
            mounts = {"Niagara": mounted}
            self.assertTrue(source_matches_mount_reference(document,
                "/Niagara/DefaultAssets/DefaultRIbbonMaterial.DefaultRibbonMaterial", mounts))
            self.assertFalse(source_matches_mount_reference(document,
                "/Niagara/DefaultAssets/Other.Other", mounts))
            self.assertFalse(source_matches_mount_reference(document,
                "/Niagara/DefaultAssets/DefaultRIbbonMaterial.DefaultRibbonMaterial"))

    def fixture(self, engine="5.1.1-test"):
        control = node("control", "StaticBoolParameter", ParameterName="Depthfade")
        switch = node("switch", "StaticSwitch")
        switch["inputs"] = [link("Value", "control"), link("A", "depth"), link("B", "color")]
        return {"status": "VERIFIED", "source": {"engine": engine}, "roots": [{"object": "material"}],
                "graph": {"nodes": [control, switch, node("depth", "DepthFade"), node("color", "Constant")],
                          "material_outputs": [link("Opacity", "switch")]}}

    def test_source_default_prunes_depth_but_not_control(self):
        plan = plan_material(self.fixture())
        self.assertEqual(plan["unreachable_nodes"], ["depth"])
        self.assertEqual(plan["switch_decisions"][0]["selected"], "B")
        self.assertEqual(len(plan["class_defaults_used"]), 1)
        self.assertFalse(plan["ready_for_capture"])
        self.assertNotIn("LINEAR_SCENE_DEPTH_AND_FRAGMENT_DEPTH",
                         [r["requirement"] for r in plan["required_executor_inputs"]])

    def test_unknown_engine_keeps_both_branches_and_reports(self):
        plan = plan_material(self.fixture("unknown"))
        self.assertEqual(plan["unreachable_nodes"], [])
        self.assertEqual(plan["blockers"][0]["reason"], "STATIC_CONTROL_NOT_RESOLVED")

    def test_ue50_zero_initialized_static_bool_is_versioned(self):
        plan = plan_material(self.fixture("5.0.0-19505902 ++UE5+Release-5.0"))
        self.assertEqual(plan["switch_decisions"][0]["selected"], "B")
        self.assertEqual(plan["unreachable_nodes"], ["depth"])
        self.assertEqual(plan["class_defaults_used"][0]["source_commit"],
                         "05ce24e3038cb1994a7c71d4d0058dbdb112f52b")

    def test_serialized_true_is_authoritative(self):
        data = self.fixture()
        data["graph"]["nodes"][0]["attributes"]["DefaultValue"] = True
        plan = plan_material(data)
        self.assertEqual(plan["unreachable_nodes"], ["color"])
        self.assertIn("LINEAR_SCENE_DEPTH_AND_FRAGMENT_DEPTH",
                      [r["requirement"] for r in plan["required_executor_inputs"]])

    def test_cycle_rejects(self):
        data = self.fixture()
        data["graph"]["nodes"][3]["inputs"] = [link("A", "switch")]
        with self.assertRaisesRegex(UEAssetError, "GRAPH_CYCLE"):
            plan_material(data)

    def test_wrong_instance_parent_rejects(self):
        with self.assertRaisesRegex(UEAssetError, "PARENT_MISMATCH"):
            plan_material(self.fixture(), {"status": "VERIFIED", "material_instances": [
                {"parent": {"object": "other"}}]})

    def test_cooked_none_package_uses_exact_source_path_identity(self):
        material = self.fixture()
        material["source"]["path"] = "/verified/content/PortalVFX/Materials/M.uasset"
        instance = {"status": "VERIFIED", "material_instances": [
            {"parent": {"object": "/Game/PortalVFX/Materials/M.M"}}]}
        self.assertEqual(plan_material(material, instance)["status"], "PLANNED_NOT_LOWERED")
        instance["material_instances"][0]["parent"]["object"] = "/Game/Other/Materials/M.M"
        with self.assertRaisesRegex(UEAssetError, "PARENT_MISMATCH"):
            plan_material(material, instance)
