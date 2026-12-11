"""Emitter lifecycle source composition: independent vectors and stale-proof rejection."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_emitter_state_contract as subject


class ClockTests(unittest.TestCase):
    def test_recalculation_keeps_emitter_floor_unlike_system(self):
        result = subject.clock_reference(1, .9, 1, 2, .2, 0, "Infinite", recalculate=True)
        self.assertEqual(result["duration"], .016667)
        self.assertAlmostEqual(result["looped_age"], .1)
        self.assertEqual(result["loop_count"], 3)

    def test_once_infinite_duration_suppresses_reset_and_normalization(self):
        result = subject.clock_reference(1, 65499, 65500, 7, 2, 3, "Once", infinite_duration=True)
        self.assertEqual((result["looped_age"], result["duration"], result["loop_count"],
                          result["increased"], result["normalized"]), (65501, 65500, 0, False, 0.))
        delayed = subject.clock_reference(1, 65499, 65500, 7, 2, 3, "Once", infinite_duration=True, use_delay=True)
        self.assertEqual((delayed["looped_age"], delayed["loop_count"], delayed["increased"]), (1, 0, False))

    def test_once_fixed_and_delay_crossing(self):
        result = subject.clock_reference(1, .9, 1, 7, 2.2, 2, "Once", use_delay=True)
        self.assertEqual((result["loop_count"], result["looped_age"], result["duration"]), (10, 0, 2))
        initial = subject.clock_reference(0, 0, 0, 0, .25, 1, "Infinite", use_delay=True, delay=.5)
        self.assertEqual((initial["looped_age"], initial["loop_count"]), (-.25, 0))

    def test_first_frame_uses_previous_age_and_not_initialization(self):
        result = subject.clock_reference(.01, .2, 1, 3, .02, 5, "Multiple")
        self.assertTrue(result["first_frame"])
        self.assertEqual(result["duration"], 1)

    def test_complete_kill_continue_are_distinct(self):
        def complete(response, empty=False, source=1, owner=0):
            return subject.completion_reference("Self", response, "Inactive", source, empty, owner, True)
        self.assertFalse(complete("Complete"))
        self.assertTrue(complete("Complete", empty=True))
        self.assertTrue(complete("Kill"))
        self.assertFalse(complete("Kill", source=0))
        self.assertFalse(complete("Continue"))
        self.assertTrue(complete("Continue", source=0, owner=2))

    def test_system_completion_flag_selects_different_predicate(self):
        self.assertFalse(subject.completion_reference("System", "Complete", "Inactive", 0, False, 0, True))
        self.assertTrue(subject.completion_reference("System", "Complete", "Inactive", 0, False, 0, False))


class ExactSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned evidence environment required")
        cls.path, archive, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.old = copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        cls.graphs = subject.shared.load_graphs(cls.data, archive, subject.SPECS)
        cls.result = subject.build_proof(cls.data, cls.graphs, cls.source)

    def small(self):
        return {"stage2_native_source_batch": {"ue_commit": subject.system.COMMIT},
                "stage2_active_dependency_worklist": {"items": {
                    k: copy.deepcopy(self.result["stage2_active_dependency_worklist"]["items"][k])
                    for k in (subject.KEY, subject.change.ITEM, subject.absence.CHILD)}},
                "stage2_selection_batch": copy.deepcopy(self.data["stage2_selection_batch"]),
                "stage2_editor_supplement": copy.deepcopy(self.data["stage2_editor_supplement"])}

    def test_positive_keeps_sampler_unproven_and_source_versions_separate(self):
        items = self.result["stage2_active_dependency_worklist"]["items"]
        self.assertTrue(subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION]))
        self.assertFalse(subject.version_rule_proven(items[subject.absence.CHILD]["control"]["version_proofs"][subject.VERSION]))
        for version, proof in self.old.items():
            if version != subject.VERSION:
                self.assertEqual(items[subject.KEY]["control"]["version_proofs"][version], proof)
        self.assertEqual(self.result["stage2_status_ready_v1"]["required_effect_links"], 11258)
        self.assertIn(self.result["stage2_status_ready_v1"]["proven_effect_links"]-self.before, (0, 28))
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_mutated_topology_rejected(self):
        graph = copy.deepcopy(self.graphs[subject.KEY])
        graph["nodes"][278]["pins"][2]["linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "TOPOLOGY"):
            subject.contract(self.small(), graph)

    def test_enum_or_missing_child_rejected(self):
        data = self.small()
        data["stage2_selection_batch"]["enum_display_maps"][subject.absence.MODE_ENUM] = {}
        with self.assertRaisesRegex(ValueError, "ENUM"):
            subject.build_proof(data, self.graphs, self.source)
        data = self.small()
        data["stage2_active_dependency_worklist"]["items"][subject.change.ITEM]["control"]["version_proofs"][subject.VERSION]["ue_rule"] = "UNASSESSED"
        with self.assertRaisesRegex(ValueError, "CHILD"):
            subject.build_proof(data, self.graphs, self.source)

    def test_map_default_mutation_rejected(self):
        original = subject.shared.parameter_map_defaults
        def mutate(data, graph, indices):
            values, digest = original(data, graph, indices)
            if indices == (100,):
                values = dict(values, injected="wrong-default")
            return values, digest
        with mock.patch.object(subject.shared, "parameter_map_defaults", side_effect=mutate):
            with self.assertRaisesRegex(ValueError, "DEFAULT_JOIN"):
                subject.contract(self.small(), self.graphs[subject.KEY])


if __name__ == "__main__":
    unittest.main()
