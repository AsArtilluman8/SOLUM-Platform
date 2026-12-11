"""Saved SystemState topology, default binding and loop timing regression."""
import copy
import os
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_system_state_contract as subject


class ClockTests(unittest.TestCase):
    def test_complete_response_does_not_immediately_complete_and_owner_runs_last(self):
        self.assertEqual(subject.requests_reference("Active", 0, "Active", True, False, "Active"), ("Inactive", 1))
        self.assertEqual(subject.requests_reference("Active", 0, "Active", True, False, "Disabled"), ("Disabled", 2))
        self.assertEqual(subject.requests_reference("Active", 0, "Active", True, True, "Disabled"), ("Complete", 3))

    def test_scalability_inactive_is_not_killed_and_system_has_no_terminal_guard(self):
        self.assertEqual(subject.requests_reference("Active", 0, "Inactive", False, True, "Active"), ("Inactive", 0))
        self.assertEqual(subject.requests_reference("Complete", 0, "Active", False, False, "Active"), ("Active", 0))

    def test_once_no_delay_resets_count_and_loops_only_on_boundary(self):
        before = subject.clock_reference(.25, .25, 1, 7, .5, 1, "Once")
        self.assertEqual((before["loop_count"], before["looped_age"], before["increased"]), (0, .75, False))
        at = subject.clock_reference(.5, .5, 1, 7, .5, 2, "Once")
        self.assertEqual((at["loop_count"], at["looped_age"], at["duration"], at["increased"]), (0, 0, 2, True))

    def test_initial_duration_floor_only_and_first_frame_not_same_as_initialization(self):
        first = subject.clock_reference(0, 0, 0, 0, .001, 0, "Infinite")
        self.assertEqual(first["duration"], .016667)
        self.assertTrue(first["first_frame"])
        next_frame = subject.clock_reference(.01, .01, 1, 0, .02, 2, "Infinite")
        self.assertTrue(next_frame["first_frame"])
        self.assertEqual(next_frame["duration"], 1)

    def test_general_loop_counts_multiple_crossings_uses_old_duration_for_remainder(self):
        result = subject.clock_reference(2, .25, 1, 3, 2.5, 5, "Multiple", recalculate=True)
        self.assertEqual((result["loop_count"], result["looped_age"], result["duration"]), (5, .75, 5))
        self.assertEqual(result["normalized"], .15)

    def test_delay_subtracts_from_age_not_added_to_duration(self):
        result = subject.clock_reference(0, 0, 0, 0, .25, 1, "Infinite", use_delay=True, delay=.5)
        self.assertEqual((result["looped_age"], result["loop_count"], result["duration"]), (-.25, 0, 1))
        crossed = subject.clock_reference(1, .75, 1, 0, .5, 1, "Infinite", use_delay=True, delay=.5)
        self.assertEqual((crossed["looped_age"], crossed["delay"]), (-.25, .5))
        only_first = subject.clock_reference(1, .75, 1, 0, .5, 1, "Infinite", use_delay=True, delay=.5, delay_first_only=True)
        self.assertEqual((only_first["looped_age"], only_first["delay"]), (.25, 0))

    def test_once_with_delay_uses_general_count_but_post_loop_clears_remainder(self):
        result = subject.clock_reference(1, .75, 1, 4, 2.5, 2, "Once", use_delay=True, delay=.5)
        self.assertEqual((result["loop_count"], result["looped_age"], result["duration"]), (7, 0, 2))

    def test_invalid_selector_is_not_guessed(self):
        for mode, delay in (("unknown", False), ("Once", 1)):
            with self.assertRaisesRegex(ValueError, "SELECTOR"):
                subject.clock_reference(0, 0, 1, 0, .1, 1, mode, use_delay=delay)


class ExactSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned evidence environment required")
        cls.path, archive, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.old = copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        cls.graphs = subject.shared.load_graphs(cls.data, archive, subject.SPECS)
        cls.graph = cls.graphs[subject.KEY]
        cls.result = subject.build_proof(cls.data, cls.graphs, cls.source)

    def small_data(self):
        return {"stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_active_dependency_worklist": {"items": {
                    key: copy.deepcopy(self.result["stage2_active_dependency_worklist"]["items"][key])
                    for key in (subject.KEY, subject.change.ITEM)}},
                "stage2_selection_batch": copy.deepcopy(self.data["stage2_selection_batch"]),
                "stage2_editor_supplement": copy.deepcopy(self.data["stage2_editor_supplement"])}

    def test_positive_old_version_and_disk_untouched(self):
        proofs = self.result["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"]
        self.assertTrue(subject.version_rule_proven(proofs[subject.VERSION]))
        for version, proof in self.old.items():
            if version != subject.VERSION:
                self.assertEqual(proof, proofs[version])
        self.assertEqual(self.raw, self.path.read_bytes())
        rule, _ = subject.contract(self.data, self.graph)
        self.assertIn("unconnected", rule["side_effects"])

    def test_disconnected_completion_default_count_and_owner_order_not_rewritten(self):
        for node, pin, field, value in ((111, 0, "linked_pin_keys", ["109:2"]),
                                       (85, 5, "linked_pin_keys", ["25:2"]),
                                       (9, 0, "linked_pin_keys", ["11:4"]),
                                       (120, 1, "default_value", "0.1"),
                                       (60, 1, "default_value", "1.0"),
                                       (123, 2, "linked_pin_keys", ["89:2"]),
                                       (83, 1, "linked_pin_keys", ["73:4"])):
            graph = copy.deepcopy(self.graph)
            graph["nodes"][node]["pins"][pin][field] = value
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, "TOPOLOGY"):
                subject.verify_graph(graph)

    def test_child_version_and_enum_changes_rejected(self):
        data = self.small_data()
        del data["stage2_active_dependency_worklist"]["items"][subject.change.ITEM]["control"]["version_proofs"][subject.VERSION]
        with self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
            subject.build_proof(data, self.graphs, self.source)
        data = self.small_data()
        data["stage2_selection_batch"]["enum_display_maps"][subject.LOOP_ENUM]["NewEnumerator1"] = "Infinite"
        with self.assertRaisesRegex(ValueError, "ENUM_CHANGED"):
            subject.build_proof(data, self.graphs, self.source)

    def test_publication_is_idempotent(self):
        data = self.small_data()
        before = copy.deepcopy(data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        with mock.patch.object(subject, "derive", side_effect=lambda data: data):
            subject.build_proof(data, self.graphs, self.source)
        self.assertEqual(before, data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])

    def test_default_association_missing_rejected(self):
        graph = copy.deepcopy(self.graph)
        properties = graph["nodes"][84]["native_properties"]["properties"]
        next(p for p in properties if p["name"] == "PinOutputToPinDefaultPersistentId")["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data, graph)


if __name__ == "__main__":
    unittest.main()
