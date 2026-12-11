import unittest

from tools.ue_asset_tool.scripts.summarize_niagara_contract import (
    curve_summary, emitter_summary, renderer_summary, summarize, system_summaries,
)


class NiagaraEmitterSummaryTests(unittest.TestCase):
    def test_sprite_atlas_cdo_values_do_not_overwrite_serialized_values(self):
        export={'class':'NiagaraSpriteRendererProperties','object':'Effect.Sprite',
            'truth_status':'VERIFIED','properties':[{'name':'bSubImageBlend','value':True}],
            'native_renderer_defaults':{'status':'SOURCE_PROVEN_NATIVE_CDO_DEFAULTS',
                'values':{'SubImageSize':{'x':1.,'y':1.},'bSubImageBlend':False}}}
        row=renderer_summary(export)
        self.assertIs(row['sub_image_blend'],True)
        self.assertEqual(row['sub_image_size'],{'x':1.,'y':1.})
        self.assertEqual(row['serialized_property_names'],['bSubImageBlend'])
        self.assertEqual(row['native_renderer_defaults'],export['native_renderer_defaults'])

    def test_subimage_blend_preserves_false_true_and_missing_without_default(self):
        for value in (False,True,None):
            properties=[] if value is None else [{'name':'bSubImageBlend','value':value}]
            row=renderer_summary({'class':'NiagaraSpriteRendererProperties',
                'object':'Effect.Sprite','truth_status':'VERIFIED','properties':properties})
            self.assertIs(row['sub_image_blend'],value)

    def test_mesh_orientation_and_mesh_local_transform_bindings_are_not_discarded(self):
        values={'MeshOrientationBinding':{'name':'Particles.CustomOrientation'},
                'Meshes':{'items':[{'MeshRotation':{'X':0.,'Y':0.,'Z':90.},'Scale':{'X':1.,'Y':2.,'Z':3.}}]},
                'FacingMode':'ENiagaraMeshFacingMode::Default'}
        row=renderer_summary({'class':'NiagaraMeshRendererProperties','object':'Effect.Mesh',
            'truth_status':'VERIFIED','properties':[{'name':k,'value':v} for k,v in values.items()]})
        self.assertEqual(row['mesh_serialized_bindings'],values)
        self.assertNotIn('CameraOffsetBinding',row['mesh_serialized_bindings'])
        row['mesh_serialized_bindings']['Meshes']['items'][0]['Scale']['X']=9.
        self.assertEqual(values['Meshes']['items'][0]['Scale']['X'],1.)

    def test_component_class_template_and_bindings_survive_without_invented_defaults(self):
        values = {"ComponentType": {"object": "/Script/Engine.CameraShakeSourceComponent"},
                  "TemplateComponent": {"object": "Effect.Renderer.Template"},
                  "ComponentCountLimit": 3,
                  "PropertyBindings": {"items": [{"property": "AttenuationRadius",
                                                    "source": "Particles.Radius"}]}}
        export = {"class": "NiagaraComponentRendererProperties", "object": "Effect.Renderer",
                  "truth_status": "VERIFIED",
                  "properties": [{"name": k, "value": v} for k, v in values.items()]}
        row = renderer_summary(export)
        self.assertEqual(row["component_serialized_bindings"], values)
        self.assertIsNone(row["material"])
        self.assertNotIn("RendererEnabledBinding", row["component_serialized_bindings"])
        row["component_serialized_bindings"]["PropertyBindings"]["items"][0]["source"] = "MUTATION"
        self.assertEqual(values["PropertyBindings"]["items"][0]["source"], "Particles.Radius")

    def test_source_native_defaults_do_not_override_serialized_or_versioned_values(self):
        emitter={"class":"NiagaraEmitter","truth_status":"VERIFIED","properties":[
            {"name":"bDeterminism","value":True}],"native_emitter_defaults":{
                "status":"SOURCE_PROVEN_NATIVE_CDO_DEFAULTS",
                "values":{"bDeterminism":False,"RandomSeed":0,"SimTarget":"ENiagaraSimTarget::CPUSim"}}}
        row=emitter_summary(emitter)
        self.assertTrue(row["deterministic"]);self.assertEqual(row["random_seed"],0)
        emitter["properties"].append({"name":"VersionData","value":{"items":[{"properties":[
            {"name":"bDeterminism","value":False}]}]}})
        self.assertFalse(emitter_summary(emitter)["deterministic"])
        emitter["native_emitter_defaults"]["status"]="UNVERIFIED"
        self.assertIsNone(emitter_summary(emitter)["random_seed"])

    def test_ue51_curve_default_post_extrapolation_is_explicitly_preserved(self):
        curve = {"class": "NiagaraDataInterfaceCurve", "object": "FX.Curve",
                 "parse_status": "decoded_properties", "properties": [
                     {"name": "Curve", "value": {"properties": [
                         {"name": "Keys", "value": {"items": [
                             {"time": 0.0, "value": 1.0},
                             {"time": 0.4, "value": 0.0}]}}]}}]}
        row = curve_summary(curve, "5.1.1-23901901 ++UE5+Release-5.1")
        self.assertEqual(row["channels"][0]["post_infinity_extrap"], "RCCE_Constant")
        self.assertEqual(row["channels"][0]["pre_infinity_extrap"], "RCCE_Constant")
        self.assertIsNone(curve_summary(curve, "5.0.0")["channels"][0]
                          ["post_infinity_extrap"])
        curve["properties"][0]["value"]["properties"].append(
            {"name": "PostInfinityExtrap", "value": "RCCE_Linear"})
        self.assertEqual(curve_summary(curve, "5.1.1")["channels"][0]
                         ["post_infinity_extrap"], "RCCE_Linear")

    def test_engine_default_ribbon_material_is_not_lost_by_game_dependency_filter(self):
        ribbon = {"class": "NiagaraRibbonRendererProperties", "object": "Effect.Ribbon",
            "truth_status": "VERIFIED", "properties": [{"name": "Material",
                "value": {"object": "/Niagara/DefaultAssets/DefaultRIbbonMaterial.DefaultRibbonMaterial"}}]}
        row = renderer_summary(ribbon)
        self.assertEqual(row["references"], [])
        self.assertEqual(row["material"]["object"],
            "/Niagara/DefaultAssets/DefaultRIbbonMaterial.DefaultRibbonMaterial")
        self.assertEqual(row["serialized_property_names"], ["Material"])
        self.assertEqual(row["ribbon_serialized_bindings"], {})

    def test_ribbon_binding_overrides_are_preserved_not_synthesized(self):
        ribbon = {"class": "NiagaraRibbonRendererProperties", "object": "Effect.Ribbon",
                  "truth_status": "VERIFIED", "properties": [
                      {"name": "RibbonLinkOrderBinding", "value": {"name": "Particles.CustomOrder"}},
                      {"name": "FacingMode", "value": "Custom"},
                      {"name": "Shape", "value": "ENiagaraRibbonShapeMode::Tube"},
                      {"name": "TubeSubdivisions", "value": 5}]}
        row = renderer_summary(ribbon)
        self.assertEqual(row["ribbon_serialized_bindings"], {
            "RibbonLinkOrderBinding": {"name": "Particles.CustomOrder"}, "FacingMode": "Custom",
            "Shape": "ENiagaraRibbonShapeMode::Tube", "TubeSubdivisions": 5})
        self.assertNotIn("RibbonWidthBinding", row["ribbon_serialized_bindings"])

    def test_legacy_direct_local_space_is_preserved(self):
        emitter = {"class": "NiagaraEmitter", "object": "LegacyEmitter",
                   "truth_status": "VERIFIED",
                   "properties": [{"name": "bLocalSpace", "value": True}]}
        self.assertIs(emitter_summary(emitter)["local_space"], True)

    def test_emitter_update_script_uses_serialized_pointer_not_name_guess(self):
        emitter = {"class": "NiagaraEmitter", "object": "Effect.Emitter",
                   "truth_status": "VERIFIED", "properties": [
                       {"name": "UpdateScriptProps", "value": {"properties": [
                           {"name": "Script", "value": {"object":
                            "Effect.Emitter.UpdateScript_1", "package_index": 596}}]}}]}
        self.assertEqual(emitter_summary(emitter)["update_script"],
                         "Effect.Emitter.UpdateScript_1")

    def test_selected_version_overrides_direct_field(self):
        emitter = {"class": "NiagaraEmitter", "object": "VersionedEmitter",
                   "truth_status": "VERIFIED", "properties": [
                       {"name": "bLocalSpace", "value": False},
                       {"name": "VersionData", "value": {"items": [{"properties": [
                           {"name": "bLocalSpace", "value": True}
                       ]}]}}
                   ]}
        self.assertIs(emitter_summary(emitter)["local_space"], True)

    def test_missing_field_remains_unknown(self):
        emitter = {"class": "NiagaraEmitter", "object": "UnknownEmitter",
                   "truth_status": "VERIFIED", "properties": []}
        self.assertIsNone(emitter_summary(emitter)["local_space"])

    def test_only_system_handle_renderer_is_live(self):
        active = "Effect.Active"
        contract = {"systems": [{"emitters": [{"enabled": True,
                     "emitter": {"object": active}}]}], "exports": [
                         {"class": "NiagaraMeshRendererProperties",
                          "object": active + ".Renderer", "properties": []},
                         {"class": "NiagaraMeshRendererProperties",
                          "object": "Effect.Stale.Renderer", "properties": []},
                     ]}
        result = summarize(contract)
        self.assertEqual([row["object"] for row in result["renderers"]],
                         [active + ".Renderer"])
        self.assertEqual(result["coverage"]["renderer_export_count"], 2)
        self.assertEqual(result["coverage"]["active_emitter_handle_status"], "VERIFIED")

    def test_unresolved_handle_does_not_guess_live_renderer(self):
        contract = {"systems": [{"emitters": [{"enabled": True, "emitter": None}]}],
                    "exports": [{"class": "NiagaraMeshRendererProperties",
                                 "object": "Effect.Possible.Renderer", "properties": []}]}
        result = summarize(contract)
        self.assertEqual(result["coverage"]["active_emitter_handle_status"], "UNKNOWN")
        self.assertEqual(len(result["renderers"]), 1)

    def test_two_handles_may_share_a_verified_emitter(self):
        contract = {"systems": [{"emitters": [
            {"enabled": True, "emitter": {"object": "Effect.Shared"}},
            {"enabled": True, "emitter": {"object": "Effect.Shared"}},
        ]}], "exports": [{"class": "NiagaraMeshRendererProperties",
                         "object": "Effect.Shared.Renderer", "properties": []}]}
        self.assertEqual(summarize(contract)["coverage"]["active_emitter_handle_status"],
                         "VERIFIED")

    def test_legacy_instance_handle_recovers_from_same_system_export(self):
        contract = {"systems": [{"object": "Effect", "emitters": [
            {"id": "guid", "enabled": True, "emitter": None}]}],
            "exports": [{"class": "NiagaraSystem", "object": "Effect",
                         "properties": [{"name": "EmitterHandles", "value": {"items": [
                             {"properties": [
                                 {"name": "Id", "value": "guid"},
                                 {"name": "Instance", "value": {"object": "Effect.Active"}},
                             ]}
                         ]}}]}]}
        self.assertEqual(system_summaries(contract)[0]["emitters"][0]["emitter"],
                         {"object": "Effect.Active"})


if __name__ == "__main__":
    unittest.main()
