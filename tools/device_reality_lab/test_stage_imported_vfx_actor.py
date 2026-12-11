import unittest
import hashlib
import json
import copy
from unittest import mock
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_imported_vfx_layer import (actor_motion_contract, auto_bindable_owners,
                                      skill_spawn_contract, actor_lifecycle_contract,
                                      replay_diagnostic, stage_many, StageBatchError)


class ImportedActorMotionTest(unittest.TestCase):
    def test_batch_collects_independent_failures_without_publishing_partial_bundle(self):
        with TemporaryDirectory() as directory:
            output=Path(directory);base=output/'assets/env/p63/vfx/imported_layer'
            base.mkdir(parents=True);existing=base/'binding.json'
            existing.write_text('previous retained bundle')
            owners=['first','good','last']
            def prepare(*args):
                owner=args[5]
                if owner!='good':raise ValueError('EXACT_SOURCE_GAP:'+owner)
                return {'source_owner':owner}
            with mock.patch('stage_imported_vfx_layer.stage',side_effect=prepare) as call:
                with self.assertRaises(StageBatchError) as caught:
                    stage_many({}, {}, {}, output, output, owners)
            receipt=caught.exception.receipt
            self.assertEqual(call.call_count,3)
            self.assertEqual([d['OWNER'] for d in receipt['diagnostics']],['first','last'])
            self.assertEqual(receipt['prepared_owners'],['good'])
            self.assertFalse(receipt['published_bundle'])
            self.assertEqual(existing.read_text(),'previous retained bundle')

    def test_full_bundle_uses_runtime_capacity_without_silently_omitting_layers(self):
        from stage_imported_vfx_layer import canonical_layer_capacity
        capacity=canonical_layer_capacity()
        self.assertEqual(capacity,24)
        with TemporaryDirectory() as directory:
            for count in (12,capacity):
                owners=[f"source.renderer.{i}" for i in range(count)]
                with mock.patch("stage_imported_vfx_layer.stage",side_effect=lambda *a,**k:{"source_owner":a[5]}):
                    result=stage_many({}, {}, {}, Path(directory), Path(directory), owners)
                self.assertEqual([r["source_owner"] for r in result["layers"]],owners)
                self.assertFalse(result["ready_for_capture"])
            with self.assertRaisesRegex(ValueError,"BUNDLE_OWNER_COUNT_OR_IDENTITY_INVALID"):
                stage_many({}, {}, {}, Path(directory), Path(directory), [str(i) for i in range(capacity+1)])
            with self.assertRaisesRegex(ValueError,"BUNDLE_OWNER_COUNT_OR_IDENTITY_INVALID"):
                stage_many({}, {}, {}, Path(directory), Path(directory), ["same","same"])

    def test_one_renderer_system_uses_bundle_without_dummy_layer(self):
        with TemporaryDirectory() as directory:
            with mock.patch("stage_imported_vfx_layer.stage", return_value={"source_owner": "one.owner"}):
                result = stage_many({}, {}, {}, Path(directory), Path(directory), ["one.owner"])
                self.assertEqual(len(result["layers"]), 1)
                self.assertTrue(result["diagnostic_only"])
                self.assertFalse(result["ready_for_capture"])
            with self.assertRaisesRegex(ValueError, "BUNDLE_OWNER_COUNT_OR_IDENTITY_INVALID"):
                stage_many({}, {}, {}, Path(directory), Path(directory), [])

    def setUp(self):
        self.source_dir = TemporaryDirectory()
        self.addCleanup(self.source_dir.cleanup)
        source_path = Path(self.source_dir.name) / "Projectile.uasset"
        source_path.write_bytes(b"typed-source-actor")
        self.asset = "/Game/FX/Projectile.Projectile"
        self.owners = [self.asset + ".EmitterA.Renderer", self.asset + ".EmitterB.Renderer"]
        self.plan = {
            "schema": "solum.vfx-blueprint-actor-plan/v1",
            "source": {"package": "/Game/BP/Projectile",
                       "path": str(source_path),
                       "sha256": hashlib.sha256(source_path.read_bytes()).hexdigest()},
            "niagara_assets": [self.asset],
            "projectile_movement": {"initial_speed_cm_s": 1500.0,
                                    "gravity_scale": 0.0,
                                    "rotation_follows_velocity": True},
        }
        skill_path = Path(self.source_dir.name) / "Skill.uasset"
        skill_path.write_bytes(b"verified-skill")
        actor_class = "/Game/BP/Projectile.Projectile_C"
        self.skill = {
            "schema": "ueassettool.blueprint-contract/v1", "status": "RAW_VERIFIED",
            "source": {"path": str(skill_path), "package": "/Game/BP/Skill",
                       "sha256": hashlib.sha256(skill_path.read_bytes()).hexdigest()},
            "graph": {"status": "VERIFIED", "integrity": {
                key: 0 for key in ("duplicate_pin_id_count", "pin_owner_mismatch_count",
                                  "dangling_link_count", "asymmetric_link_count",
                                  "self_link_count")},
                "graphs": [{"nodes": [
                    {"name": "K2Node_CallFunction_0", "class": "K2Node_CallFunction",
                     "properties": {"FunctionReference": {"properties": [
                         {"name": "MemberName", "value": "K2_GetActorLocation"}]}},
                     "pins": []},
                    {"name": "K2Node_SpawnActorFromClass_0",
                     "class": "K2Node_SpawnActorFromClass", "pins": [
                         {"name": "Class", "default_object": actor_class, "linked_to": []},
                         {"name": "Projectile", "default_object": self.asset,
                          "linked_to": []},
                         {"name": "SpawnTransform_Rotation", "default_value": "0, 0, 0",
                          "linked_to": []},
                         {"name": "SpawnTransform_Location", "linked_to": [
                             {"owning_node": "/Game/BP/Skill.EventGraph.K2Node_CallFunction_0"}]},
                         {"name": "Speed", "default_value": "1500.000000",
                          "linked_to": []},
                         {"name": "LifeTime", "default_value": "1.000000",
                          "linked_to": []}]}]}]}}
        ref = lambda name: [{"owning_node": "/Game/BP/Projectile.EventGraph." + name}]
        call = lambda name, member, pins: {
            "name": name, "class": "K2Node_CallFunction",
            "properties": {"FunctionReference": {"properties": [
                {"name": "MemberName", "value": member}]}}, "pins": pins}
        self.actor = {
            "schema": "ueassettool.blueprint-contract/v1", "status": "RAW_VERIFIED",
            "source": self.plan["source"],
            "graph": {"status": "VERIFIED", "integrity": {
                key: 0 for key in ("duplicate_pin_id_count", "pin_owner_mismatch_count",
                                  "dangling_link_count", "asymmetric_link_count",
                                  "self_link_count")},
                "graphs": [{"nodes": [
                    {"name": "begin", "class": "K2Node_Event",
                     "properties": {"EventReference": {"properties": [
                         {"name": "MemberName", "value": "ReceiveBeginPlay"}]}},
                     "pins": [{"name": "then", "linked_to": ref("set")}]},
                    call("set", "SetAsset", [
                        {"name": "then", "linked_to": ref("delay_stop")},
                        {"name": "self", "linked_to": ref("target_a")},
                        {"name": "InAsset", "linked_to": ref("asset_source")}]),
                    call("delay_stop", "Delay", [
                        {"name": "then", "linked_to": ref("deactivate")},
                        {"name": "Duration", "linked_to": ref("life")}]),
                    call("deactivate", "Deactivate", [
                        {"name": "then", "linked_to": ref("delay_destroy")},
                        {"name": "self", "linked_to": ref("target_b")}]),
                    call("delay_destroy", "Delay", [
                        {"name": "then", "linked_to": ref("destroy")},
                        {"name": "Duration", "default_value": "2.0", "linked_to": []}]),
                    call("destroy", "K2_DestroyActor", []),
                    {"name": "life", "class": "K2Node_VariableGet", "pins": [
                        {"name": "LifeTime", "linked_to": ref("delay_stop")} ]},
                    {"name": "target_a", "class": "K2Node_VariableGet", "pins": [
                        {"name": "Niagara", "default_object": "/Game/BP/Projectile",
                         "linked_to": ref("set")} ]},
                    {"name": "target_b", "class": "K2Node_VariableGet", "pins": [
                        {"name": "Niagara", "default_object": "/Game/BP/Projectile",
                         "linked_to": ref("deactivate")} ]},
                    {"name": "asset_source", "class": "K2Node_VariableGet", "pins": [
                        {"name": "Projectile", "default_object": "/Game/BP/Projectile",
                         "linked_to": ref("set")} ]},
                ]}]}}

    def test_source_speed_is_meters_per_second_and_direction_is_required(self):
        result = actor_motion_contract(self.plan, self.owners)
        self.assertEqual(result["speed_meters_per_second"], 15.0)
        self.assertEqual(result["status"], "BOUNDED_ADAPTATION")
        self.assertEqual(result["direction"], "EXPLICIT_CURRENT_SPAWN_INPUT_REQUIRED")

    def test_wrong_niagara_owner_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "ACTOR_NIAGARA_IDENTITY_MISMATCH"):
            actor_motion_contract(self.plan, ["/Game/Other.Other.Emitter.Renderer"])

    def test_stale_actor_plan_is_rejected(self):
        self.plan["source"]["sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "ACTOR_SOURCE_HASH_MISMATCH"):
            actor_motion_contract(self.plan, self.owners)

    def test_unsupported_motion_is_not_approximated_silently(self):
        self.plan["projectile_movement"]["gravity_scale"] = 1.0
        with self.assertRaisesRegex(ValueError, "ACTOR_MOVEMENT_PROFILE_UNSUPPORTED"):
            actor_motion_contract(self.plan, self.owners)

    def test_verified_zero_rotation_spawn_maps_ue_forward(self):
        result = skill_spawn_contract(self.skill, self.plan)
        self.assertEqual(result["direction"], "UE_POSITIVE_X_TO_SOLUM_NEGATIVE_Z")
        self.assertEqual(result["spawn_location"], "SKILL_ACTOR_CURRENT_LOCATION")
        self.assertEqual(result["speed_cm_s"], 1500.0)

    def test_dynamic_or_nonzero_spawn_rotation_fails_closed(self):
        rotation = self.skill["graph"]["graphs"][0]["nodes"][1]["pins"][2]
        rotation["default_value"] = "0, 0, 90"
        with self.assertRaisesRegex(ValueError, "SKILL_SPAWN_ROTATION_UNSUPPORTED"):
            skill_spawn_contract(self.skill, self.plan)
        rotation["default_value"] = "0, 0, 0"
        rotation["linked_to"] = [{"owning_node": "dynamic_rotation"}]
        with self.assertRaisesRegex(ValueError, "SKILL_SPAWN_ROTATION_UNSUPPORTED"):
            skill_spawn_contract(self.skill, self.plan)

    def test_source_lifecycle_stops_emission_and_destroys_after_tail(self):
        spawn = skill_spawn_contract(self.skill, self.plan)
        result = actor_lifecycle_contract(self.actor, self.plan, spawn)
        self.assertEqual(result["emission_stop_seconds"], 1.0)
        self.assertEqual(result["actor_destroy_seconds"], 3.0)

    def test_lifecycle_wrong_order_or_component_fails_closed(self):
        spawn = skill_spawn_contract(self.skill, self.plan)
        nodes = self.actor["graph"]["graphs"][0]["nodes"]
        nodes[3]["pins"][0]["linked_to"] = [
            {"owning_node": "/Game/BP/Projectile.EventGraph.destroy"}]
        with self.assertRaisesRegex(ValueError, "ACTOR_LIFECYCLE_ORDER_OR_TARGET_UNVERIFIED"):
            actor_lifecycle_contract(self.actor, self.plan, spawn)
        nodes[3]["pins"][0]["linked_to"] = [
            {"owning_node": "/Game/BP/Projectile.EventGraph.delay_destroy"}]
        nodes[8]["pins"][0]["default_object"] = "/Game/BP/Other"
        with self.assertRaisesRegex(ValueError, "ACTOR_LIFECYCLE_ORDER_OR_TARGET_UNVERIFIED"):
            actor_lifecycle_contract(self.actor, self.plan, spawn)

    def test_auto_selection_reports_missing_active_ribbon(self):
        renderers = {"renderers": [{"owner": owner} for owner in self.owners]}
        bindings = {"bindings": [
            {"owner": self.owners[0], "state": "HOST_BINDABLE_PHYSICAL_UNVERIFIED",
             "consumer": "MESH"},
            {"owner": self.owners[1], "state": "BLOCKED", "consumer": "RIBBON",
             "reason_code": "ENGINE_MATERIAL_CONTRACT_REQUIRED"}]}
        selected, omitted = auto_bindable_owners(bindings, renderers)
        self.assertEqual(selected, [self.owners[0]])
        self.assertEqual(omitted, [{"owner": self.owners[1],
                                    "reason_code": "ENGINE_MATERIAL_CONTRACT_REQUIRED"}])

    def test_auto_selection_fails_on_incomplete_owner_coverage(self):
        with self.assertRaisesRegex(ValueError, "ACTIVE_RENDERER_BINDING_COVERAGE_MISMATCH"):
            auto_bindable_owners({"bindings": [{"owner": self.owners[0]}]},
                                 {"renderers": [{"owner": owner} for owner in self.owners]})


class ArchivedDiagnosticReplayTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.program = self.root / "program.filamat"
        self.program.write_bytes(b"fixture-program")
        self.manifest_path = self.root / "manifest.json"
        self.output = self.root / "staged"
        self.manifest = {"schema": "solum.vfx-imported-layer-execution-bundle/v1",
                         "diagnostic_only": True, "ready_for_capture": False,
                         "layers": []}
        self.bindings = {"bindings": []}
        for index in range(2):
            owner = f"/Game/Fixture.Emitter{index}.Renderer"
            self.manifest["layers"].append({
                "source_owner": owner, "consumer": "SPRITE", "mesh": None,
                "textures": [], "diagnostic_only": True, "ready_for_capture": False,
                "program": {"asset_path": f"env/p63/vfx/imported_layer/{index}/program.filamat",
                            "byte_length": self.program.stat().st_size,
                            "sha256": hashlib.sha256(self.program.read_bytes()).hexdigest()}})
            self.bindings["bindings"].append({"owner": owner, "consumer": "SPRITE",
                                              "program": {"path": str(self.program)}})

    def replay(self):
        self.manifest_path.write_text(json.dumps(self.manifest))
        return replay_diagnostic(self.manifest_path, self.bindings, self.root, self.output)

    def test_exact_manifest_and_payload_preserved(self):
        self.replay()
        self.assertEqual((self.output / "assets/env/p63/vfx/imported_layer/binding.json")
                         .read_bytes(), self.manifest_path.read_bytes())
        self.assertEqual((self.output / "assets/env/p63/vfx/imported_layer/0/program.filamat")
                         .read_bytes(), self.program.read_bytes())

    def test_mutated_resource_rejects_before_output(self):
        self.program.write_bytes(b"other-program")
        with self.assertRaisesRegex(ValueError, "REPLAY_RESOURCE_BYTES_MISMATCH"):
            self.replay()
        self.assertFalse(self.output.exists())

    def test_path_escape_rejected(self):
        self.manifest["layers"][0]["program"]["asset_path"] = "../../outside"
        with self.assertRaisesRegex(ValueError, "REPLAY_ASSET_PATH_INVALID"):
            self.replay()

    def test_no_ready_promotion(self):
        self.manifest["ready_for_capture"] = True
        with self.assertRaisesRegex(ValueError, "REPLAY_REQUIRES_UNCERTIFIED"):
            self.replay()

    def test_owner_mismatch_rejected(self):
        self.bindings["bindings"][0]["owner"] = "different"
        with self.assertRaisesRegex(ValueError, "REPLAY_OWNER_NOT_UNIQUE"):
            self.replay()

    def test_explicit_archived_update_keeps_matching_resources_and_provenance(self):
        self.manifest_path.write_text(json.dumps(self.manifest))
        updates = copy.deepcopy(self.manifest)
        updates["layers"] = updates["layers"][:1]
        updates["layers"][0]["motion_adapters"] = {"fixture": "newer_archive"}
        path = self.root / "updates.json"
        path.write_text(json.dumps(updates))
        result = replay_diagnostic(self.manifest_path, self.bindings, self.root,
                                   self.output, path)
        self.assertEqual(result["layers"][0]["motion_adapters"],
                         {"fixture": "newer_archive"})
        self.assertEqual(len(result["diagnostic_replay_inputs"]), 2)
        updates["layers"][0]["consumer"] = "MESH"
        path.write_text(json.dumps(updates))
        with self.assertRaisesRegex(ValueError, "REPLAY_UPDATE_RESOURCE_CHANGED"):
            replay_diagnostic(self.manifest_path, self.bindings, self.root,
                              self.output, path)


if __name__ == "__main__":
    unittest.main()
