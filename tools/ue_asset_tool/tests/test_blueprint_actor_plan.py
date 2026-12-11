import unittest

from ueassettool.blueprint_actor_plan import plan_vfx_actor


def _property(name, value):
    return {"name": name, "value": value, "decode_status": "decoded"}


class BlueprintActorPlanTests(unittest.TestCase):
    def test_decal_volume_uses_exact_source_size_basis_and_quarantines_unknown_versions(self):
        from ueassettool.blueprint_actor_plan import _decal_volume
        source={'engine':'5.1.1-23901901 ++UE5+Release-5.1','file_version_ue4':522,'file_version_ue5':1008}
        template={'class':'DecalComponent','properties':[]}
        volume=_decal_volume(template,source)
        self.assertEqual(volume['half_extent_cm'],[128.,256.,256.])
        self.assertEqual(volume['renderer_local_half_extent_m'],[2.56,2.56,1.28])
        self.assertFalse(volume['current_scene_geometry_bound'])
        template['properties']=[_property('DecalSize',{'x':100.,'y':200.,'z':300.})]
        self.assertEqual(_decal_volume(template,source)['renderer_local_half_extent_m'],[2.,3.,1.])
        template['properties'][0]['decode_status']='raw'
        self.assertEqual(_decal_volume(template,source)['status'],'BLOCKED')
        for version in (0,221,521):
            self.assertEqual(_decal_volume(template,dict(source,file_version_ue4=version))['status'],'UNASSESSED')

    def hierarchy_contract(self):
        contract = self.contract()
        for index, node, children in ((10, "SCS_0", [11]), (11, "SCS_1", [])):
            contract["exports"].append({
                "export_index": index, "object": node, "class": "SCS_Node",
                "truth_status": "VERIFIED", "properties": [
                    _property("ChildNodes", {"count": len(children), "items": [
                        {"package_index": child, "object": "SCS_1"} for child in children]}),
                    _property("InternalVariableName", "Fx" if index == 10 else "Movement"),
                    _property("VariableGuid", "11111111-22222222-33333333-44444444" if index == 10
                              else "55555555-66666666-77777777-88888888"),
                ]})
        contract["exports"].append({"export_index": 12, "object": "SCS", "class": "SimpleConstructionScript",
            "truth_status": "VERIFIED", "properties": [
                _property("RootNodes", {"count": 1, "items": [{"package_index": 10, "object": "SCS_0"}]}),
                _property("AllNodes", {"count": 2, "items": [
                    {"package_index": 10, "object": "SCS_0"}, {"package_index": 11, "object": "SCS_1"}]}),
            ]})
        return contract

    def test_construction_preserves_authored_parent_order_and_variable_identity(self):
        result = plan_vfx_actor(self.hierarchy_contract())
        construction = result.get("construction", {})
        self.assertEqual(construction.get("status"), "VERIFIED_TOPOLOGY_ONLY")
        self.assertEqual(construction["registration_order"], ["SCS_0", "SCS_1"])
        self.assertEqual(construction["roots"], ["SCS_0"])
        self.assertEqual(result["components"][1]["parent_node"], "SCS_0")
        self.assertEqual(result["components"][1]["member_name"], "Movement")
        self.assertEqual(result["components"][1]["member_guid"], "55555555-66666666-77777777-88888888")

    def test_construction_rejects_child_reference_identity_mismatch(self):
        contract = self.hierarchy_contract()
        contract["exports"][2]["properties"][0]["value"]["items"][0]["object"] = "OTHER_NODE"
        result = plan_vfx_actor(contract)
        self.assertIn("SCS_CHILD_REFERENCE_INVALID", result["blockers"])

    def test_construction_rejects_cycle_not_a_flat_ready_list(self):
        contract = self.hierarchy_contract()
        contract["exports"][3]["properties"][0]["value"] = {
            "count": 1, "items": [{"package_index": 10, "object": "SCS_0"}]}
        result = plan_vfx_actor(contract)
        self.assertIn("SCS_HIERARCHY_CYCLE", result["blockers"])

    def test_absent_construction_is_unknown_not_implicitly_registered(self):
        result = plan_vfx_actor(self.contract())
        self.assertEqual(result.get("construction", {}).get("status"), "UNASSESSED")
        self.assertFalse(result["physical_executed"])

    def test_decal_actor_is_not_rejected_for_having_no_niagara_component(self):
        contract = self.contract()
        contract["exports"][0]["class"] = "DecalComponent"
        result = plan_vfx_actor(contract)
        self.assertNotIn("NIAGARA_COMPONENT_ABSENT", result["blockers"])

    def test_source_pose_converts_translation_rotation_and_scale_together(self):
        contract = self.contract()
        contract["source"]["engine"] = "5.1.1-23901901 ++UE5+Release-5.1"
        contract["exports"][0]["properties"] += [
            _property("RelativeLocation", {"x": 100, "y": 200, "z": 300}),
            _property("RelativeRotation", {"pitch": 0, "yaw": 90, "roll": 0}),
            _property("RelativeScale3D", {"x": 2, "y": 3, "z": 4}),
        ]
        component = plan_vfx_actor(contract)["components"][0]
        pose = component.get("relative_pose", {})
        self.assertEqual(pose.get("status"), "VERIFIED_SOURCE_RELATIVE_ONLY")
        expected = [0, 0, 3, 0, 0, 4, 0, 0, -2, 0, 0, 0, 2, 3, -1, 1]
        for actual, want in zip(pose["renderer_column_major"], expected):
            self.assertAlmostEqual(actual, want, places=6)

    def test_unknown_engine_does_not_inherit_native_pose_defaults(self):
        component = plan_vfx_actor(self.contract())["components"][0]
        self.assertEqual(component.get("relative_pose", {}).get("status"), "UNASSESSED")

    def test_serialized_but_raw_pose_is_not_replaced_with_native_default(self):
        contract = self.contract()
        contract["source"]["engine"] = "5.1.1-23901901 ++UE5+Release-5.1"
        contract["exports"][0]["properties"].append({"name": "RelativeLocation", "decode_status": "raw", "value": None})
        pose = plan_vfx_actor(contract)["components"][0]["relative_pose"]
        self.assertEqual(pose["status"], "BLOCKED")
        self.assertIn("RelativeLocation", pose["reason"])

    def test_serialized_but_raw_children_are_not_treated_as_empty(self):
        contract = self.hierarchy_contract()
        contract["exports"][2]["properties"][0]["decode_status"] = "raw"
        self.assertIn("SCS_CHILD_REFERENCE_UNDECODED", plan_vfx_actor(contract)["blockers"])

    def contract(self):
        return {
            "schema": "ueassettool.blueprint-contract/v1",
            "source": {"package": "/Game/Any/BP_Fx"},
            "exports": [
                {"export_index": 4, "object": "/Game/Any/BP_Fx.Niagara_GEN_VARIABLE",
                 "class": "NiagaraComponent", "truth_status": "RAW_VERIFIED",
                 "properties": [_property("Asset", {"object": "/Game/Any/PS_Fx.PS_Fx"})]},
                {"export_index": 7, "object": "/Game/Any/BP_Fx.Movement_GEN_VARIABLE",
                 "class": "ProjectileMovementComponent", "truth_status": "RAW_VERIFIED",
                 "properties": [_property("InitialSpeed", 1500.0),
                                _property("ProjectileGravityScale", 0.0),
                                _property("bRotationFollowsVelocity", True)]},
            ],
            "component_templates": [
                {"status": "VERIFIED", "node": "SCS_0", "template_export_index": 4,
                 "template_object": "/Game/Any/BP_Fx.Niagara_GEN_VARIABLE"},
                {"status": "VERIFIED", "node": "SCS_1", "template_export_index": 7,
                 "template_object": "/Game/Any/BP_Fx.Movement_GEN_VARIABLE"},
            ],
        }

    def test_verified_components_keep_pose_and_event_execution_open(self):
        result = plan_vfx_actor(self.contract())
        self.assertEqual(result["status"], "BINDING_IR_ONLY")
        self.assertEqual(result["niagara_assets"], ["/Game/Any/PS_Fx.PS_Fx"])
        self.assertEqual(result["projectile_movement"]["initial_speed_cm_s"], 1500.0)
        self.assertTrue(result["projectile_movement"]["rotation_follows_velocity"])
        self.assertIn("SPAWN_TRANSFORM_AND_DIRECTION", result["execution_obligations"])
        self.assertFalse(result["physical_executed"])

    def test_missing_native_default_blocks_execution_semantics(self):
        contract = self.contract()
        contract["exports"][1]["properties"] = [_property("InitialSpeed", 1500.0)]
        result = plan_vfx_actor(contract)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("PROJECTILE_MOVEMENT_NATIVE_DEFAULT_UNVERIFIED:ProjectileGravityScale,bRotationFollowsVelocity",
                      result["blockers"])

    def test_mismatched_reference_cannot_join_different_template(self):
        contract = self.contract()
        contract["component_templates"][1]["template_object"] = "/Game/Other"
        result = plan_vfx_actor(contract)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIsNone(result["projectile_movement"])
        self.assertIn("SCS_COMPONENT_TEMPLATE_NOT_EXPORTED", result["blockers"])


if __name__ == "__main__":
    unittest.main()
