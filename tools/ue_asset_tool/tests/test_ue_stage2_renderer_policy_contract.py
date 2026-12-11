"""Cross-consumer and negative checks for one shared renderer policy bundle."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_renderer_policy_contract import (VERSION, atlas_reference, binding_rule,
                                               component_gate_rule, component_gate_consumers,
                                               component_lifecycle_rule, validate_component_lifecycle,
                                               publish_component_class_bundle,
                                               verify_component_raw_owner,
                                               build, config_rule, parse_particle_binding,
                                               presentation_rule, rule,
                                               saved_consumers, sort_mode_rule, sprite_material_rule, struct_fields,
                                               validate_disabled_locked_axis, validate_inactive_legacy_mesh,
                                               validate_single_static_mesh, validate_explicit_material_override,
                                               validate_sprite_optional_controls)
from ue_stage2_status_ready import digest, version_rule_proven


class RendererPolicyRuleTests(unittest.TestCase):
    def test_component_raw_owner_requires_actual_enabled_cpu_and_version(self):
        owner = {"enabled": True, "instance": "owner", "selected_version": "version",
                 "selected_data": {"properties": [{"name":"SimTarget", "value_ue_text":"CPUSim"}]}}
        ledger = {"enabled":True,"instance":"owner","selected_version":"version","sim_target":"CPUSim"}
        verify_component_raw_owner(owner, ledger)
        for change in ({"enabled":False},{"instance":"other"},{"selected_version":"other"},
                       {"selected_data":{"properties":[{"name":"SimTarget","value_ue_text":"GPUComputeSim"}]}}):
            with self.assertRaisesRegex(ValueError,"COMPONENT_CLASS_RAW_OWNER"):
                verify_component_raw_owner({**owner,**change},ledger)

    def test_component_lifecycle_does_not_use_deprecated_flag_as_effective_policy(self):
        props = {"ComponentCountLimit": "1", "bAssignComponentsOnParticleID": "True",
                 "bOnlyActivateNewlyAquiredComponents": "True",
                 "bCreateComponentFirstParticleFrame": "False",
                 "bOnlyCreateComponentsOnParticleSpawn": "True"}
        validate_component_lifecycle(props, "fixture")
        rule = component_lifecycle_rule([])
        self.assertIn("actual new flag=false", rule["branch"])
        self.assertIn("RealTimeSeconds", rule["time"])
        with self.assertRaisesRegex(ValueError, "COMPONENT_LIFECYCLE_POLICY"):
            validate_component_lifecycle({k:v for k,v in props.items()
                                          if k != "bCreateComponentFirstParticleFrame"}, "fixture")
        with self.assertRaisesRegex(ValueError, "COMPONENT_LIFECYCLE_POLICY"):
            validate_component_lifecycle({**props, "bCreateComponentFirstParticleFrame": "True"}, "fixture")

    def test_component_gate_distinguishes_reader_default_and_host_activation(self):
        enabled = component_gate_rule("EnabledBinding", [])
        self.assertIn("GetSafe(particle,true)", enabled["branch"])
        self.assertIn("NOT injected", enabled["outputs"])
        visibility = component_gate_rule("RendererVisibilityTagBinding", [])
        self.assertIn("missing reader bypasses", visibility["branch"])
        self.assertIn("NOT replaced", visibility["outputs"])
        unnamed = component_gate_rule("RendererEnabledBinding", [])
        self.assertIn("IsValid false", unnamed["branch"])
        self.assertIn("NOT unconditional", unnamed["outputs"])

    def test_component_sort_hint_is_not_host_tick_order(self):
        hint = component_gate_rule("SortOrderHint", [])
        self.assertIn("no stable equal-key", hint["branch"])
        self.assertIn("NOT a promise", hint["ordering"])
        self.assertIn("CPUSim only", component_gate_rule("bIsEnabled", [])["branch"])
        with self.assertRaisesRegex(ValueError, "UNASSESSED"):
            component_gate_rule("PropertyBindings", [])

    def test_sprite_optional_controls_keep_uv_and_runtime_coverage_boundaries(self):
        properties = {"MacroUVRadius": "0.000000", "FacingMode": "CustomFacingVector",
                      "MinFacingCameraBlendDistance": "0.000000", "MaxFacingCameraBlendDistance": "0.000000",
                      "bUseMaterialCutoutTexture": "False", "CutoutTexture": "None", "OpacitySourceMode": "OSM_Alpha"}
        for prop in properties.keys()-{"FacingMode"}:
            validate_sprite_optional_controls(properties, prop, "fixture")
        macro = config_rule("NiagaraSpriteRendererProperties", "MacroUVRadius", [])
        self.assertIn("(0,0,1,1)", macro["outputs"])
        distance = config_rule("NiagaraSpriteRendererProperties", "MinFacingCameraBlendDistance", [])
        self.assertIn("No FaceCameraDistanceBlend", distance["defaults_overrides"])
        cutout = config_rule("NiagaraSpriteRendererProperties", "OpacitySourceMode", [])
        self.assertIn("serialized/runtime derived geometry", cutout["outputs"])
        self.assertIn("NOT removal of shader masking", cutout["side_effects"])
        for prop, changes, reason in (("MacroUVRadius", {"MacroUVRadius": "1.000000"}, "RADIUS_BRANCH"),
                                     ("MaxFacingCameraBlendDistance", {"FacingMode": "FaceCameraDistanceBlend"}, "FACING_DISTANCE"),
                                     ("CutoutTexture", {"CutoutTexture": "SomeTexture"}, "CUTOUT_AUTHORING")):
            with self.assertRaisesRegex(ValueError, reason):
                validate_sprite_optional_controls({**properties, **changes}, prop, "fixture")

    def test_mesh_index_keeps_missing_offset_and_original_source_slot_semantics(self):
        selected = config_rule("NiagaraMeshRendererProperties", "MeshIndexBinding", [])
        self.assertIn("NOT injected", selected["defaults_overrides"])
        self.assertIn("Missing offset skips", selected["branch"])
        self.assertIn("NOT OR", selected["outputs"])
        self.assertIn("not remapped", selected["units"])
        self.assertIn("neither culling nor GPUScene", selected["ordering"])

    def test_material_override_keeps_slot_and_rejects_unproven_user_binding(self):
        properties = {"bOverrideMaterials": "True", "OverrideMaterials": ""}
        self.assertIsNone(validate_explicit_material_override(properties, "fixture"))
        raw = "((ExplicitMat=/Script/Engine.MaterialInstanceConstant'\"/Game/New.Material\"'))"
        self.assertIn("New.Material", validate_explicit_material_override({**properties, "OverrideMaterials": raw}, "fixture"))
        for value in (None, "((ExplicitMat=None))", raw.replace("))", ",UserParamBinding=(Name=User.X)))")):
            with self.assertRaises(ValueError):
                validate_explicit_material_override({**properties, "OverrideMaterials": value}, "fixture")
        selected = config_rule("NiagaraMeshRendererProperties", "OverrideMaterials", [])
        self.assertIn("ONLY occupied non-null slots", selected["branch"])
        self.assertIn("Empty override list writes no slots", selected["outputs"])
        self.assertIn("NAME_None", selected["defaults_overrides"])

    def test_empty_deprecated_material_bindings_do_not_disable_dynamic_attributes(self):
        for cls in ("NiagaraMeshRendererProperties", "NiagaraSpriteRendererProperties"):
            selected = config_rule(cls, "MaterialParameterBindings", [])
            self.assertIn("ONLY when Num()>0", selected["branch"])
            self.assertIn("DynamicMaterial", selected["outputs"])
            self.assertIn("NOT material evaluation removal", selected["side_effects"])

    def test_mesh_slot_preserves_source_resource_and_does_not_invent_render_data(self):
        raw = "((Mesh=/Script/Engine.StaticMesh'\"/Game/Any.NewMesh\"'))"
        self.assertIn("Any.NewMesh", validate_single_static_mesh(raw, "fixture"))
        selected = config_rule("NiagaraMeshRendererProperties", "Meshes", [])
        self.assertIn("GetRenderData", selected["branch"])
        self.assertIn("SourceMeshIndex retained", selected["outputs"])
        self.assertIn("NAME_None", selected["defaults_overrides"])
        for value in ("()", "((Mesh=None))", raw.replace("))", ",Scale=(X=2,Y=1,Z=1)))"), raw[:-1] + "," + raw[1:]):
            with self.assertRaises(ValueError):
                validate_single_static_mesh(value, "fixture")

    def test_legacy_mesh_pivot_is_not_actual_nested_mesh_pivot(self):
        properties = {"ParticleMesh": "None", "PivotOffset": "(X=0,Y=0,Z=0)", "PivotOffsetSpace": "Mesh", "Meshes": "((Mesh=SomeMesh,PivotOffset=(X=10,Y=0,Z=0)))"}
        validate_inactive_legacy_mesh(properties, "fixture")
        for prop in ("ParticleMesh", "PivotOffset", "PivotOffsetSpace"):
            selected = config_rule("NiagaraMeshRendererProperties", prop, [])
            self.assertIn("ParticleMesh_DEPRECATED!=nullptr", selected["branch"])
            self.assertIn("NOT proof of current mesh pivot", selected["outputs"])
            self.assertIn("*_DEPRECATED", selected["defaults_overrides"])
        with self.assertRaisesRegex(ValueError, "MIGRATION_BRANCH"):
            validate_inactive_legacy_mesh({**properties, "ParticleMesh": "SomeMesh"}, "fixture")
        with self.assertRaisesRegex(ValueError, "PIVOT_INVALID"):
            validate_inactive_legacy_mesh({**properties, "PivotOffset": "(X=inf,Y=0,Z=0)"}, "fixture")

    def test_disabled_axis_keeps_facing_and_rejects_uncertified_enabled_branch(self):
        properties = {"bLockedAxisEnable": "False", "LockedAxis": "(X=0,Y=0,Z=0)", "LockedAxisSpace": "Simulation"}
        validate_disabled_locked_axis(properties, "fixture")
        for prop in ("LockedAxis", "LockedAxisSpace"):
            selected = config_rule("NiagaraMeshRendererProperties", prop, [])
            self.assertIn("not entered", selected["branch"])
            self.assertIn("NOT identity orientation", selected["outputs"])
            self.assertIn("resets to world-Z", selected["defaults_overrides"])
        for key, value, reason in (("bLockedAxisEnable", "True", "ENABLED_BRANCH"),
                                  ("LockedAxisSpace", "Unknown", "SPACE_UNBOUND"),
                                  ("LockedAxis", "(X=nan,Y=0,Z=1)", "VECTOR_INVALID"),
                                  ("LockedAxis", None, "VECTOR_UNBOUND")):
            with self.assertRaisesRegex(ValueError, reason):
                validate_disabled_locked_axis({**properties, key: value}, "fixture")

    def test_sort_keeps_culling_and_cpu_gpu_key_differences(self):
        rule = sort_mode_rule("NiagaraMeshRendererProperties", [])
        self.assertIn("independent culling", rule["branch"])
        self.assertIn("squared distance", rule["outputs"])
        self.assertIn("length", rule["outputs"])
        self.assertIn("no promised stable tie", rule["outputs"])
        self.assertIn("not equivalent to renderer SKIP", rule["ordering"])
    def test_unnamed_material_binding_is_not_guessed_resource_type_or_default(self):
        rule = sprite_material_rule("Material", [])
        self.assertIn("BEFORE override", rule["ordering"])
        self.assertIn("regardless of RegisteredTypeIndex", rule["branch"])
        self.assertIn("nullptr", rule["outputs"])
        self.assertIn("No invented default", rule["outputs"])
        self.assertIn("does NOT disable", rule["side_effects"])
    def test_export_struct_preserves_nested_quoted_and_byte_payload(self):
        self.assertEqual(struct_fields('(Name="x,y",Nested=(A=1,B=2),VarData=(0,1,2))'),
                         {"Name": '"x,y"', "Nested": "(A=1,B=2)", "VarData": "(0,1,2)"})
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            struct_fields('(Name="x",Name="y")')
        with self.assertRaisesRegex(ValueError, "UNBALANCED"):
            struct_fields('(A=(B=2)')

    def test_binding_namespace_type_and_route_not_inferred_by_names(self):
        raw = ('(ParamMapVariable=(Name="Particles.Color",TypeDefHandle=(RegisteredTypeIndex=80)),'
               'DataSetVariable=(Name="Color",TypeDefHandle=(RegisteredTypeIndex=80)),'
               'RootVariable=(Name="Color",TypeDefHandle=(RegisteredTypeIndex=80)),bIsCachedParticleValue=True)')
        parsed = parse_particle_binding(raw)
        self.assertEqual(parsed["dataset_name"], "Color")
        self.assertEqual(parsed["root_default_bytes"], "OMITTED")
        for changed, reason in (
                (raw.replace('Particles.Color', 'Emitter.Color'), "NAMESPACE"),
                (raw.replace('True', 'False'), "NONPARTICLE"),
                (raw.replace('DataSetVariable=(Name="Color",TypeDefHandle=(RegisteredTypeIndex=80))',
                             'DataSetVariable=(Name="Color",TypeDefHandle=(RegisteredTypeIndex=79))'), "TYPE_HANDLE")):
            with self.assertRaisesRegex(ValueError, reason):
                parse_particle_binding(changed)

    def test_layout_contract_retains_packing_alias_and_native_fallback(self):
        r = binding_rule("NiagaraSpriteRendererProperties", "SpriteSizeBinding", [])
        self.assertIn("(50,50)", r["defaults_overrides"])
        self.assertIn("NOT substituted", r["defaults_overrides"])
        self.assertIn("CPU upload packs", r["state"])
        self.assertIn("GPU uses real dataset offsets", r["state"])
        self.assertIn("half-kind shares", r["state"])
        self.assertIn("no inference from numeric", r["units"])

    def test_atlas_keeps_two_frames_fraction_and_no_total_frame_wrap(self):
        for sprite in (False, True):
            coords, fraction = atlas_reference(24.25, 5, 5, (0, 0), True, sprite)
            self.assertEqual(coords, [(0.8, 0.8), (0, 1)])
            self.assertEqual(fraction, .25)
            self.assertEqual(atlas_reference(24.25, 5, 5, (0, 0), False, sprite)[1], 0)
        # Integer grids normally agree; preserve distinct source formulas rather
        # than requiring a visible difference. Fractional native grid is an edge vector.
        self.assertNotEqual(atlas_reference(-2.25, 2.5, 5, (0, 0), True, False),
                            atlas_reference(-2.25, 2.5, 5, (0, 0), True, True))

    def test_project_defaults_are_live_inputs_not_guessed_precise_or_high(self):
        motion = presentation_rule("NiagaraSpriteRendererProperties", "MotionVectorSetting", [])
        sort = presentation_rule("NiagaraMeshRendererProperties", "SortPrecision", [])
        self.assertIn("project", motion["branch"])
        self.assertIn("project", sort["branch"])
        self.assertIn("NOT proof", motion["outputs"])

    def test_selected_empty_and_disabled_config_is_not_blanket_effect_disable(self):
        material = config_rule("NiagaraMeshRendererProperties", "MaterialParameters", [])
        flipbook = config_rule("NiagaraMeshRendererProperties", "bEnableMeshFlipbook", [])
        locked = config_rule("NiagaraMeshRendererProperties", "bLockedAxisEnable", [])
        self.assertIn("DynamicMaterial", material["outputs"])
        self.assertIn("NOT disabled", material["outputs"])
        self.assertIn("without changing Meshes", flipbook["branch"])
        self.assertIn("no per-frame", flipbook["time"])
        self.assertIn("Default facing retains", locked["branch"])
        self.assertIn("NOT mean identity", locked["branch"])
        override = config_rule("NiagaraMeshRendererProperties", "bOverrideMaterials", [])
        self.assertIn("min(OverrideMaterials.Num,OutMaterials.Num)", override["branch"])
        self.assertIn("only non-null occupied slots", override["branch"])
        self.assertIn("user material wins", override["branch"])
        self.assertIn("allLODs", override["branch"])
        distance = config_rule("NiagaraMeshRendererProperties", "MinCameraDistance", [])
        self.assertIn("inactive", distance["branch"])
        self.assertIn("squared range", distance["branch"])
        self.assertIn("No sqrt/square applied twice", distance["outputs"])
        enabled = config_rule("NiagaraMeshRendererProperties", "RendererEnabledBinding", [])
        self.assertIn("without store lookup", enabled["branch"])
        self.assertIn("NOT proof of draw", enabled["outputs"])
        self.assertIn("absent value permits", enabled["branch"])
        visibility = config_rule("NiagaraMeshRendererProperties", "RendererVisibility", [])
        self.assertIn("INDEX_NONE skips", visibility["defaults_overrides"])
        self.assertIn("not inserted", visibility["defaults_overrides"])
        self.assertIn("equality passes", visibility["branch"])
        self.assertIn("GPUScene", visibility["outputs"])
        hint = config_rule("NiagaraMeshRendererProperties", "SortOrderHint", [])
        bit = config_rule("NiagaraMeshRendererProperties", "bIsEnabled", [])
        self.assertIn("not per-particle", hint["outputs"])
        self.assertIn("no equal-hint tie promise", hint["outputs"])
        self.assertIn("CPU and GPU", bit["branch"])
        self.assertIn("not proof", bit["outputs"])
        facing = config_rule("NiagaraMeshRendererProperties", "FacingMode", [])
        self.assertIn("NOT replacement", facing["outputs"])
        self.assertIn("-sign(dot)*world-X", facing["outputs"])
        self.assertIn("magnitude zero chooses world-Z", facing["defaults_overrides"])
        self.assertIn("negative camera-forward", facing["branch"])
        sprite = config_rule("NiagaraSpriteRendererProperties", "Alignment", [])
        self.assertIn("VelocityAligned sets scale0", sprite["outputs"])
        self.assertIn("SpriteRotation is ignored", sprite["outputs"])
        self.assertIn("neither particle attribute nor host", sprite["defaults_overrides"])
        self.assertIn("negative view-up", sprite["branch"])
        self.assertIn("camera origin minus particle position", sprite["branch"])
        self.assertIn("From original R,U", sprite["outputs"])

    def test_sort_policy_preserves_material_and_layout_conditions(self):
        mesh = rule("NiagaraMeshRendererProperties", "bSortOnlyWhenTranslucent", [])
        sprite = rule("NiagaraSpriteRendererProperties", "bSortOnlyWhenTranslucent", [])
        self.assertIn("has_translucent_mesh_material", mesh["branch"])
        self.assertIn("AlphaComposite,AlphaHoldout,Translucent", sprite["branch"])
        for r in (mesh, sprite):
            self.assertIn("INDEX_NONE", r["branch"])
            self.assertIn("does NOT force sorting", r["outputs"])

    def test_disabled_distance_is_not_unconditional_visibility(self):
        for cls in ("NiagaraMeshRendererProperties", "NiagaraSpriteRendererProperties"):
            r = rule(cls, "bEnableCameraDistanceCulling", [])
            self.assertIn("[0,FLT_MAX]", r["branch"])
            self.assertIn("independent", r["branch"])


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and
                     os.getenv("SOLUM_STAGE2_SOURCE_CACHE_ROOT"), "saved inputs not selected")
class RendererPolicySavedTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("SOLUM_STAGE2_COMPONENT_CACHE"), "select exact raw component root cache")
    def test_component_class_uses_raw_current_policy_and_does_not_certify_host_camera(self):
        result = publish_component_class_bundle(copy.deepcopy(self.saved), self.cache,
                                               Path(os.environ["SOLUM_STAGE2_COMPONENT_CACHE"]))
        receipt = result["stage2_component_class_contract_v1"]
        self.assertEqual(len(receipt["consumers"]), 4)
        self.assertTrue(all(c["effective_first_frame_only"] is False for c in receipt["consumers"]))
        self.assertIn("observed execution remain independent", receipt["limits"])
        proof = result["stage2_active_dependency_worklist"]["items"][
            "RENDERER_CLASS::/Script/Niagara.NiagaraComponentRendererProperties"]["control"]["version_proofs"][VERSION]
        self.assertTrue(version_rule_proven(proof))

    @unittest.skipUnless(os.getenv("SOLUM_STAGE2_COMPONENT_CACHE"), "select exact raw component root cache")
    def test_component_class_rejects_selected_gpu_owner(self):
        data = copy.deepcopy(self.saved)
        for effect in data["effects"]:
            for emitter in effect["emitters"]:
                if emitter["enabled"] and any(r["class"].endswith("NiagaraComponentRendererProperties")
                                              for r in emitter["renderers"]):
                    emitter["sim_target"] = "GPUComputeSim"
                    with self.assertRaisesRegex(ValueError, "COMPONENT_CLASS_RAW_OWNER"):
                        publish_component_class_bundle(data, self.cache,
                                                       Path(os.environ["SOLUM_STAGE2_COMPONENT_CACHE"]))
                    return
        self.fail("No selected compatible component owner")

    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.cache = Path(os.environ["SOLUM_STAGE2_SOURCE_CACHE_ROOT"])

    def test_shared_four_contracts_and_repeat_without_ue50_promotion(self):
        result = build(copy.deepcopy(self.saved), self.cache)
        receipt = result["stage2_renderer_policy_contract_v1"]["receipts"]
        self.assertEqual(len(receipt), 4)
        self.assertEqual(sorted(r["renderers"] for r in receipt), [47, 47, 121, 121])
        bindings = result["stage2_renderer_binding_bundle_v1"]["receipts"]
        self.assertEqual(len(bindings), 32)
        self.assertEqual(sum(r["effects"] for r in bindings), 684)
        presentation = result["stage2_renderer_presentation_bundle_v1"]["receipts"]
        self.assertEqual(len(presentation), 8)
        self.assertEqual(sum(r["effects"] for r in presentation), 176)
        configs = result["stage2_renderer_config_bundle_v1"]["receipts"]
        self.assertEqual(len(configs), 41)
        self.assertGreater(sum(r["effects"] for r in configs), 159)
        for config in configs:
            control = result["stage2_active_dependency_worklist"]["items"][config["item_key"]]["control"]
            self.assertTrue(version_rule_proven(control["version_proofs"][VERSION]))
            for version, proof in control["version_proofs"].items():
                if version != VERSION:
                    self.assertEqual(proof, self.saved["stage2_active_dependency_worklist"]["items"][config["item_key"]]["control"]["version_proofs"][version])
        materials = result["stage2_sprite_material_selection_bundle_v1"]["receipts"]
        self.assertEqual(len(materials), 2)
        self.assertEqual([r["renderers"] for r in materials], [47, 47])
        sorting = result["stage2_sort_mode_bundle_v1"]["receipts"]
        self.assertEqual(sorted(r["renderers"] for r in sorting), [47, 121])
        components = result["stage2_component_gate_bundle_v1"]["receipts"]
        self.assertEqual(len(components), 6)
        self.assertEqual([len(r["consumers"]) for r in components], [4]*6)
        self.assertEqual([len({c["effect"] for c in r["consumers"]}) for r in components], [3]*6)
        self.assertNotIn("PropertyBindings", [r["item_key"].rsplit("::", 1)[-1] for r in components])
        for sort_receipt in sorting:
            proof = result["stage2_active_dependency_worklist"]["items"][sort_receipt["item_key"]]["control"]["version_proofs"][VERSION]
            self.assertTrue(version_rule_proven(proof))
        for r in receipt:
            control = result["stage2_active_dependency_worklist"]["items"][r["item_key"]]["control"]
            self.assertTrue(version_rule_proven(control["version_proofs"][VERSION]))
            for version, proof in control["version_proofs"].items():
                if version != VERSION:
                    old = self.saved["stage2_active_dependency_worklist"]["items"][r["item_key"]]["control"]["version_proofs"][version]
                    self.assertEqual(old, proof)
        self.assertEqual(digest(result), digest(build(copy.deepcopy(result), self.cache)))

    def test_component_gate_rejects_unassessed_enable_binding_and_wrong_int(self):
        # Retain exact saved inputs but copy only this four-renderer bundle.
        selected = []
        for effect in self.saved["effects"]:
            if effect["saved_engine"] != VERSION:
                continue
            emitters = []
            for emitter in effect["emitters"]:
                renderers = [copy.deepcopy(r) for r in emitter["renderers"]
                             if emitter["enabled"] and r["class"].endswith("NiagaraComponentRendererProperties")]
                if renderers:
                    emitters.append({"enabled": True, "renderers": renderers})
            if emitters:
                selected.append({"asset_path": effect["asset_path"], "saved_engine": VERSION, "emitters": emitters})
        data = {"effects": selected, "stage2_active_dependency_worklist": self.saved["stage2_active_dependency_worklist"]}
        component_gate_consumers(data, "RendererEnabledBinding")
        properties = data["effects"][0]["emitters"][0]["renderers"][0]["source_properties"]
        old = properties["RendererEnabledBinding"]
        properties["RendererEnabledBinding"] = old.replace("ParamMapVariable=(", 'ParamMapVariable=(Name="User.Enabled",', 1)
        with self.assertRaisesRegex(ValueError, "NAMED_ENABLE_UNASSESSED"):
            component_gate_consumers(data, "RendererEnabledBinding")
        properties["RendererEnabledBinding"] = old
        properties["RendererVisibility"] = "2147483648"
        with self.assertRaisesRegex(ValueError, "INT32_UNBOUND"):
            component_gate_consumers(data, "RendererVisibility")

    def test_unknown_bool_is_rejected_not_silently_skipped(self):
        broken = copy.deepcopy(self.saved)
        renderer = next(r for e in broken["effects"] if e["saved_engine"] == VERSION
                        for m in e["emitters"] if m["enabled"] for r in m["renderers"]
                        if r["class"].endswith("NiagaraMeshRendererProperties") and
                        r["source_properties"].get("bIsEnabled") == "True")
        renderer["source_properties"]["bSortOnlyWhenTranslucent"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "TYPED_BOOL_UNBOUND"):
            saved_consumers(broken, "NiagaraMeshRendererProperties", "bSortOnlyWhenTranslucent")

    def test_missing_enabled_consumer_invalidates_join(self):
        broken = copy.deepcopy(self.saved)
        for e in broken["effects"]:
            if e["saved_engine"] == VERSION:
                for m in e["emitters"]:
                    for r in m["renderers"]:
                        if r["class"].endswith("NiagaraMeshRendererProperties"):
                            r["source_properties"]["bIsEnabled"] = "False"
        with self.assertRaisesRegex(ValueError, "CONSUMER_JOIN_CHANGED"):
            saved_consumers(broken, "NiagaraMeshRendererProperties", "bSortOnlyWhenTranslucent")

    def test_enabled_distance_requires_finite_bounds(self):
        broken = copy.deepcopy(self.saved)
        renderer = next(r for e in broken["effects"] if e["saved_engine"] == VERSION
                        for m in e["emitters"] if m["enabled"] for r in m["renderers"]
                        if r["class"].endswith("NiagaraSpriteRendererProperties") and
                        r["source_properties"].get("bEnableCameraDistanceCulling") == "True")
        renderer["source_properties"]["MinCameraDistance"] = "nan"
        with self.assertRaisesRegex(ValueError, "DISTANCE_NONFINITE"):
            saved_consumers(broken, "NiagaraSpriteRendererProperties", "bEnableCameraDistanceCulling")


if __name__ == "__main__":
    unittest.main()
