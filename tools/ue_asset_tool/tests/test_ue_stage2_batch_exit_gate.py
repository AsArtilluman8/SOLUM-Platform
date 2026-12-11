import json
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_batch_exit_gate import (_effect_family_gaps, _source_contract_proven,
                                       classify, load_material_cook_recovery)


class Stage2BatchExitGateTests(unittest.TestCase):
    def test_source_contract_requires_matching_archive_and_evidence(self):
        data = {"stage2_editor_supplement": {"archive_sha256": "trusted"},
                "stage2_material_shader_contract": {"source_archive_sha256": "trusted",
                    "per_effect": {"fx": {"status": "SOURCE_SEMANTICS_PROVEN_FULL",
                                          "evidence_refs": ["shader-hash"]}}}}
        self.assertTrue(_source_contract_proven(data, "stage2_material_shader_contract", "fx"))
        data["stage2_material_shader_contract"]["source_archive_sha256"] = "stale"
        self.assertFalse(_source_contract_proven(data, "stage2_material_shader_contract", "fx"))

    def test_family_gaps_are_per_effect_and_per_version(self):
        effect = {"stages": [{"module_calls": [
            {"script_path": "family", "selected_version": "v1"},
            {"script_path": "family", "selected_version": "v2"}]}]}
        families = {"family": {"versions": {
            "v1": {"semantic_status": "SOURCE_SEMANTICS_PROVEN_FULL"},
            "v2": {"semantic_status": "SELECTED_HLSL_EQUATIONS_PROVEN_MODULO_DEPENDENCY_OPEN"}}}}
        self.assertEqual(_effect_family_gaps(effect, families), [{
            "source": "family", "version": "v2",
            "status": "SELECTED_HLSL_EQUATIONS_PROVEN_MODULO_DEPENDENCY_OPEN"}])

    @classmethod
    def setUpClass(cls):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        cls.requirements_path = root / "translated/three_pack_source_behavior_requirements.json"
        cls.triage_path = root / "editor_native_export_v1/run_repair_v1/extraction_triage.json"
        cls.material_cook_dir = root / "editor_native_export_v1/stage2_material_cook_v1"
        if cls.requirements_path.is_file() and cls.triage_path.is_file():
            cls.requirements = json.loads(cls.requirements_path.read_text())
            cls.triage = json.loads(cls.triage_path.read_text())

    def test_all_50_have_independent_nonempty_blockers(self):
        if not hasattr(self, "requirements"):
            self.skipTest("exact Stage2 saved evidence unavailable")
        result = classify(self.requirements, self.triage)
        self.assertEqual(result["effects_total"], 50)
        self.assertEqual(result["fully_explained_effects"], 0)
        self.assertEqual(result["reason_effect_counts"]["SELECTED_MATERIAL_SHADER_NOT_BOUND"], 50)
        self.assertEqual(result["reason_effect_counts"]["MATERIAL_COOK_NOT_FINISHED"], 43)
        self.assertEqual(result["reason_effect_counts"]
                         ["RENDERER_NON_MATERIAL_RESOURCE_BINDING_UNASSESSED"], 42)
        self.assertEqual(result["reason_effect_counts"]["ORIGINAL_UE50_BEHAVIOR_VS_UE511_CONVERSION_UNPROVEN"], 22)
        self.assertEqual(result["reason_effect_counts"]["EVENT_ROWS_AND_ORDER_NOT_TRACED"], 10)
        self.assertEqual(result["reason_effect_counts"]["RIBBON_TIMED_GEOMETRY_NOT_TRACED"], 9)
        self.assertEqual(result["next_shared_bundle"]["affected_effects"], 50)
        self.assertEqual(result["next_shared_bundle"]["selected_emitter_state_calls"], 371)
        self.assertTrue(result["shared_unclosed_family_priority"])
        self.assertTrue(all(row["unclosed_reason_codes"] for row in result["per_effect"]))

    def test_missing_refs_are_not_silently_declared_inactive(self):
        if not hasattr(self, "requirements"):
            self.skipTest("exact Stage2 saved evidence unavailable")
        result = classify(self.requirements, self.triage)
        missing = result["missing_source_references"]
        self.assertEqual(len(missing), 2)
        self.assertEqual(len(missing["/Game/Test/03/CurveAtlas"]["active_renderer_effects"]), 1)
        self.assertEqual(missing["/Game/Barbar/Blueprints/CameraShakes/"
                                 "BP_CameraShake_ZoomIn"]["active_renderer_effects"], [])

    def test_stale_domain_join_fails_closed(self):
        if not hasattr(self, "requirements"):
            self.skipTest("exact Stage2 saved evidence unavailable")
        stale = dict(self.requirements)
        stale["stage2_compiled_domain_inventory"] = {
            "per_effect": dict(self.requirements["stage2_compiled_domain_inventory"]["per_effect"])}
        stale["stage2_compiled_domain_inventory"]["per_effect"].pop(
            next(iter(stale["stage2_compiled_domain_inventory"]["per_effect"])))
        with self.assertRaisesRegex(ValueError,
                                    "STAGE2_INDEPENDENT_DOMAIN_EFFECT_JOIN_MISMATCH"):
            classify(stale, self.triage)

    def test_stale_stage1_triage_fails_closed(self):
        if not hasattr(self, "requirements"):
            self.skipTest("exact Stage2 saved evidence unavailable")
        stale = dict(self.triage, archive_sha256="wrong")
        with self.assertRaisesRegex(ValueError,
                                    "STAGE2_TRIAGE_ARCHIVE_IDENTITY_MISMATCH"):
            classify(self.requirements, stale)

    def test_stale_compiled_call_preflight_fails_closed(self):
        if not hasattr(self, "requirements"):
            self.skipTest("exact Stage2 saved evidence unavailable")
        stale = dict(self.requirements, stage2_compiled_call_preflight={})
        with self.assertRaisesRegex(ValueError,
                                    "STAGE2_COMPILED_CALL_PREFLIGHT_STALE_OR_MISSING"):
            classify(stale, self.triage)

    def test_recovered_material_cook_is_partial_and_hash_bound(self):
        if not hasattr(self, "requirements") or not self.material_cook_dir.is_dir():
            self.skipTest("material cook output unavailable")
        result = load_material_cook_recovery(self.requirements, self.material_cook_dir)
        self.assertEqual(result["status"], "PARTIAL_COOK_SELECTED_SHADER_UNBOUND")
        self.assertEqual(result["target_materials"], 126)
        self.assertEqual(result["observation_status_counts"]
                         ["COOK_FINISHED_OWNER_CLEARED"], 46)
        self.assertEqual(result["observation_status_counts"]["COOK_NOT_FINISHED"], 80)
        self.assertEqual(len(result["per_effect"]), 50)
        self.assertTrue(all(row["selected_shader_binding"] != "PROVEN"
                            for row in result["per_effect"].values()))

    def test_material_cook_wrong_input_archive_fails_closed(self):
        if not hasattr(self, "requirements") or not self.material_cook_dir.is_dir():
            self.skipTest("material cook output unavailable")
        stale = dict(self.requirements)
        stale["stage2_di_default_binding_closure"] = dict(
            self.requirements["stage2_di_default_binding_closure"],
            input_archive_sha256="wrong")
        with self.assertRaisesRegex(ValueError, "STAGE2_MATERIAL_COOK_INPUT_ARCHIVE_MISMATCH"):
            load_material_cook_recovery(stale, self.material_cook_dir)


if __name__ == "__main__":
    unittest.main()
