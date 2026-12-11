import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_particle_state_contract import (
    CURRENT, OLDER, SPECS, VERSION, build, load_graphs, state_reference,
    verify_graph, verify_saved_hlsl, verify_sources)


class ParticleStateEquationTests(unittest.TestCase):
    def test_dead_alive_is_preserved_in_all_branches(self):
        for version in SPECS:
            for kill in (True, False):
                result = state_reference(version, 0, .01, .01, 1,
                                         alive=False, kill=kill, loop=True)
                self.assertFalse(result["alive"])

    def test_first_frame_uses_incoming_age_and_engine_not_module_dt(self):
        result = state_reference(CURRENT, .1, 2, .1, 1)
        self.assertTrue(result["first_frame"])
        self.assertTrue(result["alive"])
        self.assertEqual(result["age"], 2.1)
        self.assertEqual(result["normalized_age"], 1)
        self.assertFalse(state_reference(CURRENT, .100001, 2, .1, 1)["alive"])
        self.assertFalse(state_reference(OLDER, .1, 2, .1, 1)["alive"])

    def test_first_frame_lifetime_threshold_is_raw_and_strict(self):
        self.assertFalse(state_reference(CURRENT, 0, 1, .1, 1e-6)["alive"])
        self.assertTrue(state_reference(CURRENT, 0, 1, .1, 1.0001e-6)["alive"])
        self.assertEqual(state_reference(CURRENT, 0, 1, .1, 0)["normalized_age"], 1)

    def test_current_lifetime_boundary_vs_older_epsilon(self):
        self.assertFalse(state_reference(CURRENT, 1, 0, 0, 1)["alive"])
        self.assertTrue(state_reference(CURRENT, .99995, 0, 0, 1)["alive"])
        self.assertFalse(state_reference(OLDER, .99995, 0, 0, 1)["alive"])
        self.assertGreater(state_reference(OLDER, 1.1, 0, 0, 1)["normalized_age"], 1)

    def test_loop_multiple_lifetimes_and_negative_truncating_remainder(self):
        for version in SPECS:
            self.assertAlmostEqual(state_reference(version, 3.25, 0, 0, 1,
                                                   kill=False, loop=True)["age"], .25)
            self.assertAlmostEqual(state_reference(version, -.25, 0, 0, 1,
                                                   kill=False, loop=True)["age"], -.25)
            self.assertEqual(state_reference(version, 3, 0, 0, 1,
                                              kill=False, loop=True)["age"], 0)

    def test_deactivation_disables_loop_and_strict_kill_threshold(self):
        for field in ("emitter_state", "system_state"):
            values = {field: 1}
            boundary = 1 - 1e-4
            at = state_reference(CURRENT, boundary, 0, 0, 1,
                                 kill=False, loop=True, let_die=True, **values)
            self.assertTrue(at["alive"])
            self.assertEqual(at["age"], boundary)
            above = state_reference(CURRENT, boundary + 1e-7, 0, 0, 1,
                                    kill=False, loop=True, let_die=True, **values)
            self.assertFalse(above["alive"])
            self.assertTrue(at["can_die_when_emitter_deactivates"])
        active = state_reference(CURRENT, 1.25, 0, 0, 1,
                                 kill=False, loop=True, let_die=True)
        self.assertEqual(active["age"], .25)
        self.assertTrue(active["can_die_when_emitter_deactivates"])

    def test_kill_false_nonloop_is_unbounded_without_deactivation(self):
        result = state_reference(CURRENT, 10, 0, 0, 1, kill=False)
        self.assertTrue(result["alive"])
        self.assertEqual(result["normalized_age"], 10)
        self.assertTrue(result["is_infinitely_lived"])

    def test_nonfinite_fixture_not_falsely_claimed(self):
        with self.assertRaisesRegex(ValueError, "INPUT_UNSUPPORTED"):
            state_reference(CURRENT, float("nan"), 1, 1, 1)


@unittest.skipUnless(all(os.getenv(name) for name in
                         ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE",
                          "SOLUM_STAGE2_UE_SOURCE")), "exact saved inputs not selected")
class ParticleStateSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.root = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.graphs = load_graphs(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]), SPECS)

    def test_exact_source_build_preserves_other_versions_and_prior_packet(self):
        before = copy.deepcopy(self.data)
        data = build(copy.deepcopy(before), self.graphs, self.root)
        for item in SPECS:
            proofs = data["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"]
            self.assertEqual(proofs[VERSION]["ue_rule"], "PROVEN")
            for version, proof in proofs.items():
                if version != VERSION:
                    self.assertEqual(proof, before["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"][version])
        self.assertEqual(data["stage2_particle_hlsl_contract"], before["stage2_particle_hlsl_contract"])
        self.assertEqual(data["stage2_emitter_sample_curve_packet"], before["stage2_emitter_sample_curve_packet"])

    def test_wiring_threshold_and_operation_mutations_fail_closed(self):
        for index, field, value in ((1, "default_value", "0.000100"),
                                    (0, "linked_pin_keys", [])):
            graph = copy.deepcopy(self.graphs[CURRENT])
            graph["nodes"][17]["pins"][index][field] = value
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                verify_graph(self.data, CURRENT, graph)
        graph = copy.deepcopy(self.graphs[CURRENT])
        properties = graph["nodes"][7]["native_properties"]["properties"]
        next(p for p in properties if p["name"] == "OpName")["value_ue_text"] = "Numeric::Add"
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            verify_graph(self.data, CURRENT, graph)

    def test_saved_canonical_hlsl_mutation_fails_closed(self):
        data = copy.deepcopy(self.data)
        group = next(iter(data["stage2_particle_hlsl_contract"]["signature_groups"].values()))
        group["canonical_body_and_helpers"] += " mutation"
        with self.assertRaisesRegex(ValueError, "SAVED_HLSL_BODY_CHANGED"):
            verify_saved_hlsl(data)

    def test_saved_branch_and_version_join_mutations_fail_closed(self):
        for field in ("kill_choice_counts", "version_counts", "mode_counts"):
            data = copy.deepcopy(self.data)
            group = next(iter(data["stage2_particle_hlsl_contract"]["signature_groups"].values()))
            group[field] = {"wrong": group["count"]}
            with self.assertRaisesRegex(ValueError, "SAVED_HLSL_COUNTS_CHANGED"):
                verify_saved_hlsl(data)

    def test_source_hash_mutation_fails_closed(self):
        with mock.patch("ue_stage2_particle_state_contract.sha_file", return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                verify_sources(self.root)

    def test_saturate_child_open_prevents_false_promotion(self):
        from ue_stage2_particle_state_contract import SATURATE
        data = copy.deepcopy(self.data)
        data["stage2_active_dependency_worklist"]["items"][SATURATE]["control"]["version_proofs"][VERSION]["ue_rule"] = "UNASSESSED"
        with self.assertRaisesRegex(ValueError, "SATURATE_CHILD_NOT_PROVEN"):
            build(data, self.graphs, self.root)


if __name__ == "__main__":
    unittest.main()
