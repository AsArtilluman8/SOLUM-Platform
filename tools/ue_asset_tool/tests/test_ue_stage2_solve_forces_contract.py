"""Source guards and diagnostic vectors for the complete saved solver graph."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_solve_forces_contract as subject


class FormulaTests(unittest.TestCase):
    def test_integrates_velocity_then_position_once(self):
        self.assertEqual(subject.linear_reference((1, 2, 3), (4, 0, 0), (8, 0, 0), 2, .5, (0, 0, 0)),
                         ((4., 2., 3.), (6., 0., 0.)))
        self.assertEqual(subject.linear_reference((1, 2, 3), (4, 0, 0), (8, 0, 0), 2, 0, (0, 0, 0)),
                         ((1., 2., 3.), (4., 0., 0.)))

    def test_mass_floor_does_not_change_dt(self):
        _, velocity = subject.linear_reference((0, 0, 0), (0, 0, 0), (.000001, 0, 0), 0, .25, (0, 0, 0))
        self.assertEqual(velocity, (.25, 0., 0.))

    def test_acceleration_is_delta_velocity_not_acceleration_times_dt(self):
        for dt in (.01, .5):
            _, velocity = subject.linear_reference((0, 0, 0), (100, 0, 0), (0, 0, 0), 1, dt,
                                                    (3, 0, 0), acceleration_limit=2)
            self.assertEqual(velocity, (5., 0., 0.))

    def test_speed_clamp_precedes_acceleration_and_can_be_exceeded_afterwards(self):
        _, velocity = subject.linear_reference((0, 0, 0), (100, 0, 0), (0, 0, 0), 1, .1,
                                                (20, 0, 0), speed_limit=10, acceleration_limit=2)
        self.assertEqual(velocity, (18., 0., 0.))

    def test_rotational_drag_after_force_and_inertia_floor(self):
        self.assertEqual(subject.rotational_velocity_reference((2, 0, 0), (4, 0, 0), 2, 2, .5), (1.5, 0., 0.))
        self.assertEqual(subject.rotational_velocity_reference((2, 0, 0), (0, 0, 0), 2, -2, .5), (2., 0., 0.))


class ExactSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned source/Editor evidence environment required")
        cls.path, archive, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.graphs = subject.shared.load_graphs(cls.data, archive, subject.SPECS)
        cls.graph = cls.graphs[subject.KEY]
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.old = copy.deepcopy(cls.data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        cls.result = subject.build_proof(cls.data, cls.graphs, cls.source)

    def small_data(self):
        return {"stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_active_dependency_worklist": {"items": {
                    key: copy.deepcopy(self.result["stage2_active_dependency_worklist"]["items"][key])
                    for key in (*subject.CHILDREN, subject.KEY)}},
                "stage2_editor_supplement": copy.deepcopy(self.data["stage2_editor_supplement"])}

    def test_positive_does_not_write_disk_or_promote_other_versions(self):
        proofs = self.result["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"]
        self.assertTrue(subject.version_rule_proven(proofs[subject.VERSION]))
        for version, proof in self.old.items():
            if version != subject.VERSION:
                self.assertEqual(proofs[version], proof)
        self.assertEqual(self.path.read_bytes(), self.raw)
        self.assertGreaterEqual(self.result["stage2_status_ready_v1"]["proven_effect_links"], self.before)
        rule, _ = subject.contract(self.data, self.graph)
        self.assertEqual(rule["parameter_map_defaults"]["185"]["Transient.DragIgnoreMass"], ("true", []))
        self.assertIn("NOT solved Output.Module.RotationalVelocity", rule["ordering"])

    def test_source_edges_branches_defaults_types_and_rotation_consumers_rejected(self):
        for node, pin, field, value in (
                (111, 0, "linked_pin_keys", ["112:1"]),
                (19, 2, "linked_pin_keys", ["24:3"]),
                (140, 1, "linked_pin_keys", ["167:1"]),
                (68, 1, "default_value", "1.000,0.000,0.000"),
                (146, 1, "default_value", ".01"),
                (85, 1, "default_value", "1000"),
                (5, 1, "default_value", "0.000010"),
                (97, 1, "default_value", "0.000001")):
            graph = copy.deepcopy(self.graph)
            graph["nodes"][node]["pins"][pin][field] = value
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, "TOPOLOGY_CHANGED"):
                subject.verify_graph(graph)

    def test_dependency_and_source_version_fail_closed(self):
        for key in subject.CHILDREN:
            data = self.small_data()
            del data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][subject.VERSION]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                subject.build_proof(data, self.graphs, self.source)
        data = self.small_data()
        data["stage2_native_source_batch"]["ue_commit"] = "other"
        with self.assertRaisesRegex(ValueError, "IDENTITY_CHANGED"):
            subject.build_proof(data, self.graphs, self.source)

    def test_publication_idempotent_but_guards_still_run(self):
        data = self.small_data()
        before = copy.deepcopy(data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"])
        with mock.patch.object(subject, "derive", side_effect=lambda data: data):
            subject.build_proof(data, self.graphs, self.source)
        self.assertEqual(data["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"], before)

    def test_default_guid_join_missing_rejected(self):
        graph = copy.deepcopy(self.graph)
        properties = graph["nodes"][31]["native_properties"]["properties"]
        next(p for p in properties if p["name"] == "PinOutputToPinDefaultPersistentId")["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data, graph)


if __name__ == "__main__":
    unittest.main()
