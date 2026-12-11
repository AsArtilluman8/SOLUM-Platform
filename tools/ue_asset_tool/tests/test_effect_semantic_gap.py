import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ueassettool.effect_semantic_gap import (_blockers, audit_one, audit_selected_current,
                                            dependency_breadth, audit_saved_breadth)


class EffectSemanticGapTests(unittest.TestCase):
    def test_fresh_selected_cross_pack_keeps_source_barriers_and_historical_rows(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        matrix_path = root / "translated/three_pack_active_gap_matrix.json"
        if not matrix_path.is_file():
            self.skipTest("saved exact three-pack source matrix absent")
        matrix = json.loads(matrix_path.read_text())
        names = {"Heal": "Vfx_HpUp", "Portal": "NS_ArchGate",
                 "Warrior": "PS_BarBar_Ultimate_Chain_Shield"}
        indices = [next(index for index, row in enumerate(matrix["rows"])
                        if row["pack"] == pack and row["effect"].endswith("." + name))
                   for pack, name in names.items()]
        for index in indices:
            source = Path(json.loads(Path(matrix["rows"][index]["source_summary"])
                                     .read_text())["source"]["path"])
            if not source.is_file():
                self.skipTest("exact selected donor source absent")
        with TemporaryDirectory(prefix="solum-three-pack-ledger-") as directory:
            output = Path(directory) / "ledger.json"
            output.write_text(json.dumps({"rows": [{"historical": True}]}))
            result = audit_selected_current(matrix_path, output, indices)
            self.assertEqual(result["effects_refreshed"], 3)
            self.assertEqual(result["effects_not_refreshed"], 47)
            self.assertEqual({row["pack"] for row in result["rows"]}, set(names))
            self.assertEqual(json.loads(output.read_text())["rows"], [{"historical": True}])
            self.assertEqual({row["pack"]: row["selected_initialize"]["active_roots"]
                              for row in result["rows"]},
                             {"Heal": 7, "Portal": 4, "Warrior": 12})
            for row in result["rows"]:
                self.assertEqual(row["selected_initialize"]["binding_barriers"], {})
                self.assertEqual(row["selected_initialize"]["source_graphs_blocked"], 0)
                self.assertEqual(row["runtime_execution"], "NOT_PROVEN")
                self.assertEqual(row["lowerer_source_graph_join"],
                                 "EXACT_SELECTED_GRAPH_CACHE_JOINED")
                self.assertIn("INITIALIZE_SELECTED_BINDINGS:INITIALIZE_BODY_EXECUTOR_UNLOWERED",
                              row["independent_lowerer_reasons"])

    def _breadth_fixture(self):
        m = {"object": "/Script/Niagara.NiagaraParameterMap", "container": "none"}
        def node(ident, kind, parent=None):
            return {"export_index": ident, "class": kind, "object": "node" + str(ident),
                    "pins": [] if parent is None else [{"pin_id": "in", "name": "InputMap",
                        "direction": "input", "type": m, "status": "VERIFIED",
                        "value_source": "LINKED_GRAPH", "links": [{"node_index": parent,
                                                                    "pin_id": "out"}]}]}
        nodes = [node(1, "NiagaraNodeInput"), node(2, "NiagaraNodeAssignment", 1),
                 node(3, "NiagaraNodeFunctionCall", 2), node(4, "NiagaraNodeOutput", 3),
                 node(5, "NiagaraNodeFunctionCall")]
        for i in (1, 2, 3):
            nodes[i-1]["pins"].append({"pin_id": "out", "name": "OutputMap",
                "direction": "output", "type": m, "status": "VERIFIED", "links": []})
        script = {"object": "Fx.Spawn", "usage": "ENiagaraScriptUsage::ParticleSpawnScript",
                  "graph": {"assignment_status": "VERIFIED"}, "binding_graph": {"nodes": nodes},
                  "function_calls": [{"node": "node3", "function_script": "/Niagara/Needed",
                                      "selected_script_version": "exact"},
                                     {"node": "node5", "function_script": "/Niagara/Unused"}]}
        return {"systems": [{"emitters": [{"enabled": True, "emitter": {"object": "Fx.E"}},
                                          {"enabled": False, "emitter": {"object": "Fx.Disabled"}}]}],
                "emitters": [{"object": "Fx.E", "spawn_script": "Fx.Spawn"}], "scripts": [script]}

    def test_breadth_does_not_stop_at_assignment_or_credit_unvisited_work(self):
        result = dependency_breadth(self._breadth_fixture())
        self.assertFalse(result["executable"])
        self.assertEqual(result["active_emitter_count"], 1)
        stage = result["stages"][0]
        reasons = {f["reason_code"] for f in stage["findings"]}
        self.assertIn("ASSIGNMENT_PAYLOAD_OMITTED_FROM_STAGE_IR", reasons)
        calls = [f for f in stage["findings"] if f["reason_code"] ==
                 "CALL_SOURCE_BODY_AND_EXECUTOR_UNASSESSED"]
        self.assertEqual([f["input_state"]["function"] for f in calls], ["/Niagara/Needed"])
        self.assertEqual(calls[0]["classification"], "UNASSESSED")
        self.assertEqual(len(result["findings"]), 3)  # other missing stage pointers remain visible
        self.assertEqual(stage["runtime_execution"], "NOT_ASSESSED")

    def test_unknown_output_marks_candidate_scope_not_active_execution(self):
        summary = self._breadth_fixture()
        summary["scripts"][0]["binding_graph"]["nodes"].pop(3)
        result = dependency_breadth(summary)
        stage = result["stages"][0]
        self.assertTrue(any(f["reason_code"] == "STAGE_OUTPUT_REACHABILITY_UNVERIFIED"
                            for f in stage["findings"]))
        self.assertTrue(all(r["selection"] == "CANDIDATE_REACHABILITY_UNVERIFIED"
                            for r in stage["requirements"]))

    def test_bad_stage_does_not_hide_independent_other_stage(self):
        summary = self._breadth_fixture()
        broken = {"object": "Fx.Update", "graph": {"assignment_status": "VERIFIED"},
                  "binding_graph": {"nodes": [
                      {"class": "NiagaraNodeParameterMapSet", "export_index": "bad",
                       "pins": [{"direction": "input", "name": "A"}]}]}}
        summary["scripts"].append(broken)
        summary["emitters"][0]["update_script"] = "Fx.Update"
        result = dependency_breadth(summary)
        self.assertEqual(len(result["stages"]), 2)
        self.assertTrue(any(f["reason_code"] == "CALL_SOURCE_BODY_AND_EXECUTOR_UNASSESSED"
                            for f in result["stages"][0]["findings"]))
        self.assertTrue(any(f["reason_code"] == "MOTION_DUPLICATE_OR_MISSING_NODE_ID"
                            for f in result["stages"][1]["findings"]))

    def test_shared_emitter_handles_are_not_reported_as_missing_owner(self):
        summary = self._breadth_fixture()
        summary["systems"][0]["emitters"].append(
            {"enabled": True, "emitter": {"object": "Fx.E"}})
        result = dependency_breadth(summary)
        self.assertFalse(any(f["reason_code"] == "ACTIVE_EMITTER_OWNER_UNRESOLVED"
                             for f in result["findings"]))

    def test_saved_breadth_retains_historical_receipts_and_reports_decoder_staleness(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            summary = {**self._breadth_fixture(), "source": {"sha256": "source"},
                       "matrix_decoder_fingerprint": "old"}
            path, matrix_path, output = root / "saved.json", root / "matrix.json", root / "audit.json"
            path.write_text(json.dumps(summary))
            matrix_path.write_text(json.dumps({"rows": [{"pack": "Fixture", "effect": "Fx",
                "source_sha256": "source", "source_summary": str(path),
                "source_summary_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]}))
            output.write_text(json.dumps({"rows": [{"historical": True}]}))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint", return_value="new"):
                result = audit_saved_breadth(matrix_path, output)
            self.assertEqual(json.loads(output.read_text())["rows"], [{"historical": True}])
            self.assertEqual(result["rows"][0]["source_decoder_freshness"], "STALE_RECHECK_REQUIRED")
            self.assertFalse(result["executable"])

    def test_known_lifetime_and_current_motion_obligations_are_not_hidden(self):
        result = _blockers({
            "particle_state": {"status": "SERIALIZED_CALLSITE_POLICY",
                               "kill_when_lifetime_elapsed": False},
            "particle_setup": {"status": "BOUNDED_ADAPTATION",
                               "update_execution_status": "NOT_LOWERED"},
            "unhandled_target_count": 2,
            "gpu_composite_status": "UNVERIFIED_GRAPH",
            "ready_for_full_effect": False,
        })
        self.assertEqual(result[0], "PARTICLE_STATE_LIFETIME_KILL_DISABLED_EXECUTOR_MISSING")
        self.assertIn("PARTICLE_UPDATE_NOT_LOWERED", result)
        self.assertIn("PARAMETER_MAP_BINDINGS_UNLOWERED", result)
        self.assertIn("GPU_COMPOSITE_UNVERIFIED", result)

    def test_no_fabricated_success_if_full_effect_is_not_certified(self):
        result = _blockers({"particle_state": {"status": "NOT_PRESENT"},
                            "particle_setup": {"status": "BOUNDED_ADAPTATION"},
                            "unhandled_target_count": 0,
                            "gpu_composite_status": "INACTIVE_CPU_SIM_TARGET",
                            "ready_for_full_effect": False})
        self.assertEqual(result, ["FULL_EFFECT_SEMANTICS_NOT_CERTIFIED"])

    def test_source_summary_content_and_decoder_must_both_match_matrix(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            summary_path = root / "source.json"
            summary_path.write_text(json.dumps({
                "source": {"sha256": "original-source"},
                "matrix_decoder_fingerprint": "old-decoder"}))
            row = {"state": "ACTIVE_DEPENDENCIES_EXTRACTED",
                   "source_summary": str(summary_path),
                   "source_sha256": "original-source",
                   "source_summary_sha256": "stale-summary-bytes",
                   "matrix_decoder_fingerprint": "old-decoder"}
            matrix = {"schema": "solum.ue-vfx-active-dependency-matrix/v1",
                      "pending_effects": 0, "rows": [row]}
            matrix_path = root / "matrix.json"
            matrix_path.write_text(json.dumps(matrix))
            with patch("ueassettool.motion_plan.plan_motion") as plan:
                with self.assertRaisesRegex(ValueError, "SUMMARY_CONTENT_CHANGED"):
                    audit_one(matrix_path, 0)
                plan.assert_not_called()
                row["source_summary_sha256"] = hashlib.sha256(
                    summary_path.read_bytes()).hexdigest()
                matrix_path.write_text(json.dumps(matrix))
                with patch("ueassettool.vfx_pipeline._decoder_fingerprint",
                           return_value="current-decoder"):
                    with self.assertRaisesRegex(ValueError, "DECODER_CHANGED"):
                        audit_one(matrix_path, 0)
                plan.assert_not_called()

    def test_source_identity_mismatch_is_not_repaired_by_fresh_summary_hash(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            summary_path = root / "source.json"
            summary_path.write_text(json.dumps({
                "source": {"sha256": "different-effect"},
                "matrix_decoder_fingerprint": "current"}))
            matrix_path = root / "matrix.json"
            matrix_path.write_text(json.dumps({
                "schema": "solum.ue-vfx-active-dependency-matrix/v1",
                "pending_effects": 0,
                "rows": [{"state": "ACTIVE_DEPENDENCIES_EXTRACTED",
                          "source_summary": str(summary_path),
                          "source_sha256": "expected-effect",
                          "source_summary_sha256": hashlib.sha256(
                              summary_path.read_bytes()).hexdigest(),
                          "matrix_decoder_fingerprint": "current"}]}))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint",
                       return_value="current"), \
                    patch("ueassettool.motion_plan.plan_motion") as plan:
                with self.assertRaisesRegex(ValueError, "SOURCE_HASH_MISMATCH"):
                    audit_one(matrix_path, 0)
                plan.assert_not_called()


if __name__ == "__main__":
    unittest.main()
