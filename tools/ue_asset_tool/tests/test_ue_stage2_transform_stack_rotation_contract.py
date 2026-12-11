"""Bounded exact-source TransformStack rotation contract tests."""
import importlib.util
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_transform_stack_rotation_contract as subject


class AvailabilityTests(unittest.TestCase):
    def test_exact_source_helper_exists(self):
        self.assertIsNotNone(importlib.util.find_spec("ue_stage2_transform_stack_rotation_contract"))


class FormulaTests(unittest.TestCase):
    def test_all_six_mode_branches_and_missing_binding(self):
        self.assertEqual([subject.mode_branch_reference(mode) for mode in subject.MODE_MAP.values()],
                         [20, 9, 112, 31, 117, 70])
        with self.assertRaisesRegex(ValueError, "MODE_BINDING_REQUIRED"):
            subject.mode_branch_reference(None)

    def test_ypr_basis_all_spaces_and_local_inversion(self):
        expected = {("Simulation", False): ("canonical_axes", False),
                    ("Simulation", True): ("canonical_axes", True),
                    ("World", False): ("canonical_axes", False),
                    ("World", True): ("owner_axes", True),
                    ("Local", False): ("owner_axes", False),
                    ("Local", True): ("canonical_axes", True)}
        for args, value in expected.items():
            self.assertEqual(subject.basis_selection_reference(*args), value)
        for args in ((None, False), ("World", None), ("Local", 1)):
            with self.assertRaisesRegex(ValueError, "COORDINATE_BINDING_REQUIRED"):
                subject.basis_selection_reference(*args)

    def test_matrix_row_wzero_translation_ignored_magnitude_retained(self):
        matrix = ((1, 2, 3, 100), (4, 5, 6, 200), (7, 8, 9, 300), (40, 50, 60, 1))
        self.assertEqual(subject.matrix_vector_reference(matrix, (1, 2, 3)), (30, 36, 42))
        self.assertEqual(subject.matrix_vector_reference(matrix, (0, 0, 0)), (0, 0, 0))


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(name) for name in ENV), "pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        raw = cls.path.read_bytes()
        cls.digest = hashlib.sha256(raw).hexdigest()
        cls.data = json.loads(raw)
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.graph = cls.graphs[subject.KEY]
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.original_unrelated = cls.unrelated(items)
        cls.original_old = copy.deepcopy(items[subject.KEY]["control"]["version_proofs"][
            "5.0.0-19505902 ++UE5+Release-5.0"])
        cls.was_proven = subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION])
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.proof = subject.build_proof(cls.data, cls.graphs, cls.source)

    @staticmethod
    def unrelated(items):
        return hashlib.sha256(json.dumps({k: v["control"]["version_proofs"] for k, v in items.items()
                                         if k != subject.KEY}, sort_keys=True).encode()).hexdigest()

    def mutate_pin(self, index, name, field, value):
        graph = copy.deepcopy(self.graph)
        next(pin for pin in graph["nodes"][index]["pins"] if pin["name"] == name)[field] = value
        return graph

    def mutate_property(self, index, name, value):
        graph = copy.deepcopy(self.graph)
        next(row for row in graph["nodes"][index]["native_properties"]["properties"]
             if row["name"] == name)["value_ue_text"] = value
        return graph

    def test_positive_dry_scope_old_version_unrelated_proofs_and_disk(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        self.assertTrue(subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual(items[subject.KEY]["control"]["version_proofs"][
            "5.0.0-19505902 ++UE5+Release-5.0"], self.original_old)
        self.assertEqual(self.unrelated(items), self.original_unrelated)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), self.digest)
        after = self.proof["stage2_status_ready_v1"]["proven_effect_links"]
        self.assertGreaterEqual(after, self.before)
        if not self.was_proven:
            self.assertGreater(after, self.before)
        rule = items[subject.KEY]["control"]["version_proofs"][subject.VERSION]["rule"]
        self.assertIn("XYZQuaternion(convert(Z),convert(Y),convert(X))", rule["ordering"])
        self.assertIn("literal child(x,y,z,-w)", rule["branch"])
        self.assertIn("Quaternion and Matrix modes do NOT", rule["space"])
        self.assertIn("PROPAGATE caller Rotation Angle Type", rule["defaults_overrides"])
        self.assertEqual(set(rule["child_static_propagation"]), {str(i) for i in subject.ANGLE_CALLS})
        self.assertEqual(rule["pin_map_sha256"], subject.PIN_MAP_SHA)

    def test_each_actual_persistent_guid_map_default_not_overwritten(self):
        for index in subject.MAP_NODES:
            defaults, digest = subject.shared.parameter_map_defaults(self.data, self.graph, (index,))
            self.assertEqual(digest, subject.PIN_MAP_SHA)
            self.assertTrue(defaults)
            self.assertTrue(all(value == ("0.000,0.000,0.000", []) for value in defaults.values()))

    def test_source_all_mode_map_inputs_outputs_fail_closed(self):
        for index, name, links in ((86, "Local.Module.LocalTransformNormal", ["84:0"]),
                                   (11, "NiagaraParameterMap if None", ["10:1"]),
                                   (11, "NiagaraParameterMap if Default", ["70:1"]),
                                   (85, "Source", ["86:1"]), (0, "TransformedBitangent", ["85:4"]),
                                   (117, "Local.Module.LocalTransformBitangent", ["119:2"])):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(self.mutate_pin(index, name, "linked_pin_keys", links))

    def test_axis_angle_normalization_composition_and_transforms_fail_closed(self):
        changes = ((5, "Fallback", "default_value", "1.000,0.000,0.000"),
                   (5, "Threshold", "default_value", "0.000000"),
                   (6, "Normalize Axis", "default_value", "false"),
                   (4, "Quaternion A", "linked_pin_keys", ["6:2"]),
                   (13, "Apply Scale", "default_value", "true"),
                   (13, "Destination Space", "default_value", "World"),
                   (12, "Angle Output", "default_value", "NewEnumerator1"))
        for index, name, field, value in changes:
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(self.mutate_pin(index, name, field, value))

    def test_ypr_quaternion_basis_literal_invert_and_additional_order_fail_closed(self):
        changes = ((54, "X", ["73:3"]), (54, "Z", ["75:3"]),
                   (55, "Quaternion A", ["54:3"]), (57, "Quat if true", ["53:3"]),
                   (58, "Vector if true", ["59:4"]), (36, "X if World", ["33:1"]),
                   (30, "Quat if True", ["95:0"]), (76, "Quaternion A", ["79:3"]),
                   (79, "X", ["80:3"]), (77, "Quat4f if false", ["76:2"]))
        for index, name, links in changes:
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(self.mutate_pin(index, name, "linked_pin_keys", links))

    def test_static_propagation_types_input_defaults_and_matrix_opcode_fail_closed(self):
        for index, name, value in ((12, "PropagatedStaticSwitchParameters", ""),
                                   (80, "PropagatedStaticSwitchParameters", ""),
                                   (37, "SwitchTypeData", '(SwitchConstant="Other")'),
                                   (77, "InputParameterName", "Other"),
                                   (98, "Input", '(Name="Rotation Matrix")'),
                                   (1, "SelectedScriptVersion", "OTHER"),
                                   (120, "OpName", "Matrix::TransformPosition")):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(self.mutate_property(index, name, value))
        graph = copy.deepcopy(self.graph)
        prop = next(row for row in graph["nodes"][13]["pins"][2]["type"]["properties"]
                    if row["name"] == "PinSubCategoryObject")
        prop["value_ue_text"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
            subject.verify_graph(graph)

    def small_fixture(self):
        return {"stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_selection_batch": {"enum_display_maps": {subject.MODE_ENUM: dict(subject.MODE_MAP),
                                                                  subject.shared.ANGLE_ENUM: dict(subject.ANGLE_MAP)}},
                "stage2_active_dependency_worklist": {"items": {
                    k: copy.deepcopy(self.data["stage2_active_dependency_worklist"]["items"][k])
                    for k in (*subject.CHILDREN, subject.KEY)}}}

    def test_native_identity_graph_metadata_enum_child_versions_and_edges_reject(self):
        for field, value in (("engine_version", "5.0"), ("resolved_version", "OTHER"),
                             ("requested_version", "OTHER"), ("status", "OTHER")):
            graph = copy.deepcopy(self.graph)
            graph[field] = value
            with self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                subject.verify_graph(graph)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError, FileNotFoundError)):
                subject.verify_source(Path(directory))
        with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
            subject.build_proof({"stage2_native_source_batch": {"ue_commit": "OTHER"}}, self.graphs, self.source)
        with mock.patch.object(subject, "verify_source"):
            for child in subject.CHILDREN:
                small = self.small_fixture()
                small["stage2_active_dependency_worklist"]["items"][child]["control"]["version_proofs"][subject.VERSION]["ue_rule"] = "UNASSESSED"
                with self.subTest(child=child), self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                    subject.build_proof(small, self.graphs, self.source)
            small = self.small_fixture()
            small["stage2_selection_batch"]["enum_display_maps"][subject.MODE_ENUM]["NewEnumerator2"] = "None"
            with self.assertRaisesRegex(ValueError, "ENUM_BINDINGS_CHANGED"):
                subject.build_proof(small, self.graphs, self.source)
            small = self.small_fixture()
            small["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["outgoing_graph_edges"].pop()
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_CHANGED"):
                subject.build_proof(small, self.graphs, self.source)
            small = self.small_fixture()
            small["stage2_active_dependency_worklist"]["items"][subject.KEY]["source_graph"]["graph_sha256"] = "OTHER"
            with self.assertRaisesRegex(ValueError, "GRAPH_IDENTITY_CHANGED"):
                subject.build_proof(small, self.graphs, self.source)

    def test_changed_joined_fallback_or_supplement_identity_reject(self):
        with mock.patch.object(subject.shared, "parameter_map_defaults", return_value=({}, subject.PIN_MAP_SHA)):
            with self.assertRaisesRegex(ValueError, "MAP_DEFAULT_BINDINGS_CHANGED"):
                subject.contract(self.data, self.graph)
        actual = subject.shared.parameter_map_defaults(self.data, self.graph, subject.MAP_NODES)[0]
        with mock.patch.object(subject.shared, "parameter_map_defaults", return_value=(actual, "OTHER")):
            with self.assertRaisesRegex(ValueError, "MAP_DEFAULT_BINDINGS_CHANGED"):
                subject.contract(self.data, self.graph)


if __name__ == "__main__":
    unittest.main()
