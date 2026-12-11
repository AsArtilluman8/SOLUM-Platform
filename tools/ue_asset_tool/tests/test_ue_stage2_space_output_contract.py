"""Exact version/default/dataflow mutation tests; no visual or backend parity claim."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_space_output_contract as subject


class FormulaTests(unittest.TestCase):
    def test_initial_force_controls_preserve_originals_and_use_raw_warmup(self):
        for v in (False, True):
            for p in (False, True):
                for a in (False, True):
                    r = subject.initial_force_reference((6, 0, 0), (0, 12, 0), (1, 2, 3),
                                                         (4, 5, 6), (7, 8, 9), 2, 4, .5, v, p, a)
                    self.assertEqual(r['velocity'], (4, 2, 3) if v else (1, 2, 3))
                    self.assertEqual(r['angular_velocity'], (4, 8, 6) if a else (4, 5, 6))
                    self.assertEqual(r['position'], (10, 8, 9) if p else (7, 8, 9))
                    self.assertEqual(r['force'], (0, 0, 0) if v or p else (6, 0, 0))
                    self.assertEqual(r['rotational_force'], (0, 0, 0) if a else (0, 12, 0))
                    self.assertEqual(r['incoming_force'], (6, 0, 0))
                    self.assertEqual(r['incoming_rotational_force'], (0, 12, 0))
        r = subject.initial_force_reference((1, 0, 0), (0, 1, 0), (0, 0, 0), (0, 0, 0),
                                            (0, 0, 0), -2, 0, -3, True, True, True)
        self.assertEqual(r['position'], (-3, 0, 0))
        self.assertEqual(r['velocity'], (1000000, 0, 0))
    def test_local_translation_and_lwc_offset_not_direction_transform(self):
        matrix = ((2, 0, 0, 0), (0, 3, 0, 0), (0, 0, 4, 0), (10, 20, 30, 1))
        self.assertEqual(subject.position_reference((1, 2, 3), True, matrix, (2, -1, 3, 100)), (212, -74, 342))
        self.assertEqual(subject.position_reference((1, 2, 3), False, matrix, (2, -1, 3, 100)), (201, -98, 303))
        with self.assertRaisesRegex(ValueError, "SELECTOR"):
            subject.position_reference((1, 2, 3), 1, matrix, (0, 0, 0, 0))


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV), "pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.other = cls.other_proofs(items)
        cls.updated = subject.build_proof(cls.data, cls.graphs, cls.source)

    @staticmethod
    def other_proofs(items):
        return hashlib.sha256(json.dumps({k: {v: p for v, p in row["control"]["version_proofs"].items()
                                              if k not in subject.SPECS or v != subject.VERSION}
                                          for k, row in items.items()}, sort_keys=True).encode()).hexdigest()

    def small_data(self):
        selected = set(subject.SPECS) | set(subject.CHILDREN.values())
        return {"stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_active_dependency_worklist": {"items": {k: copy.deepcopy(self.data["stage2_active_dependency_worklist"]["items"][k]) for k in selected}},
                "stage2_editor_supplement": self.data["stage2_editor_supplement"]}

    def test_positive_preserves_disk_other_versions_and_exact_defaults(self):
        items = self.updated["stage2_active_dependency_worklist"]["items"]
        self.assertEqual(self.other_proofs(items), self.other)
        self.assertEqual(self.path.read_bytes(), self.raw)
        for key in subject.SPECS:
            self.assertTrue(subject.version_rule_proven(items[key]["control"]["version_proofs"][subject.VERSION]))
        for key in subject.DEFAULTS:
            rule, digest = subject.contract(self.data, key, self.graphs[key])
            self.assertEqual(rule["parameter_map_defaults"], subject.DEFAULTS[key])
            self.assertEqual(len(digest), 64)

    def test_semantic_pins_and_types_cannot_change(self):
        mutations = ((subject.POSITION, 9, "NiagaraPosition if false", "linked_pin_keys", ["10:2"]),
                     (subject.POSITION, 3, "Target Channel", "default_value", "NewEnumerator0"),
                     (subject.VELOCITY, 6, "Apply Scale", "default_value", "true"),
                     (subject.VELOCITY, 5, "B", "linked_pin_keys", ["2:4"]),
                     (subject.ALIGN, 3, "Particles.SpriteAlignment", "linked_pin_keys", ["4:2"]))
        for key, index, name, field, value in mutations:
            graph = copy.deepcopy(self.graphs[key])
            next(p for p in graph["nodes"][index]["pins"] if p["name"] == name)[field] = value
            with self.subTest(key=key, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(key, graph)
        graph = copy.deepcopy(self.graphs[subject.POSITION])
        graph["nodes"][2]["pins"][0]["type"] = {}
        with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
            subject.verify_graph(subject.POSITION, graph)
        for index, name, field, value in ((14, 'B', 'linked_pin_keys', ['2:2']),
                                         (12, 'RotationalForce if True', 'default_value', '0,0,1'),
                                         (3, 'Output.Module.IncomingPhysicsForce', 'linked_pin_keys', ['19:3']),
                                         (9, 'B', 'default_value', '0.000010')):
            graph = copy.deepcopy(self.graphs[subject.FORCES])
            next(p for p in graph['nodes'][index]['pins'] if p['name'] == name)[field] = value
            with self.assertRaisesRegex(ValueError, 'SEMANTICS_CHANGED'):
                subject.verify_graph(subject.FORCES, graph)

    def test_version_and_dependency_identity_fail_closed(self):
        for key in subject.SPECS:
            for field in ("engine_version", "requested_version", "resolved_version"):
                graph = copy.deepcopy(self.graphs[key]); graph[field] = "OTHER"
                with self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                    subject.verify_graph(key, graph)
            small = self.small_data()
            small["stage2_active_dependency_worklist"]["items"][key]["control"]["outgoing_graph_edges"] = [] if key != subject.FORCES else ['INVENTED_CHILD']
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_CHANGED"):
                subject.build_proof(small, self.graphs, self.source)
            small = self.small_data()
            small["stage2_active_dependency_worklist"]["items"][key]["source_graph"]["graph_sha256"] = "OTHER"
            with self.assertRaisesRegex(ValueError, "GRAPH_IDENTITY_CHANGED"):
                subject.build_proof(small, self.graphs, self.source)

    def test_child_unproven_or_wrong_version_cannot_certify_parent(self):
        for key in subject.CHILDREN.values():
            for field, value in (("ue_rule", "UNASSESSED"), ("source_version", "5.0")):
                small = self.small_data()
                small["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][subject.VERSION][field] = value
                with self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                    subject.build_proof(small, self.graphs, self.source)

    def test_default_association_source_and_commit_fail_closed(self):
        graph = copy.deepcopy(self.graphs[subject.ALIGN])
        next(p for p in graph["nodes"][2]["native_properties"]["properties"] if p["name"] == "PinOutputToPinDefaultPersistentId")["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data, subject.ALIGN, graph)
        with mock.patch.object(subject.shared, "sha_file", return_value="OTHER"):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                subject.verify_source(self.source)
        small = self.small_data(); small["stage2_native_source_batch"]["ue_commit"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)


if __name__ == "__main__":
    unittest.main()
