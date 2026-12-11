"""Pinned InitialMeshOrientation source composition and fail-closed mutation tests."""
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
import ue_stage2_initial_mesh_orientation_contract as subject


class CompositionTests(unittest.TestCase):
    def test_noncommuting_order_and_none_bypass_without_normalization(self):
        # Hamilton basis products: i*j=k; j*i=-k. Nonunit scale must survive.
        rotation = (2, 0, 0, 0)
        orientation = (0, 3, 0, 0)
        for space in ("Simulation", "World", "Local"):
            self.assertEqual(subject.compose_reference(rotation, orientation, "Random", space), (0, 0, 6, 0))
        self.assertEqual(subject.compose_reference(rotation, orientation, "Random", "Mesh"), (0, 0, -6, 0))
        for mode in ("System", "Orient to Vector", "Orient to Matrix", "Orient to Quaternion"):
            self.assertEqual(subject.compose_reference(rotation, orientation, mode, "Mesh"), (0, 0, -6, 0))
        self.assertEqual(subject.compose_reference(rotation, orientation, "None", "Mesh"), rotation)
        for mode, space in (("Unknown", "Mesh"), ("Random", "Unknown")):
            with self.assertRaisesRegex(ValueError, "SELECTOR"):
                subject.compose_reference(rotation, orientation, mode, space)

    def test_target_space_and_rotation_existing_source_selection(self):
        for space, local, target in (("Simulation", True, "RAW"), ("Simulation", False, "RAW"),
                                     ("World", True, "World->Local"), ("World", False, "RAW"),
                                     ("Local", True, "RAW"), ("Local", False, "Local->World")):
            self.assertEqual(subject.vector_target_transform(space, local), target)
        for space, source, existing in (("Simulation", "Simulation", "IDENTITY"),
                                       ("World", "World", "IDENTITY"),
                                       ("Local", "Local", "IDENTITY"),
                                       ("Mesh", "Simulation", "Particles.MeshOrientation")):
            self.assertEqual(subject.rotation_vector_bindings(space), (source, "Simulation", False, existing, 1.0, True))
        for space, local in (("Mesh", True), ("World", 1)):
            with self.assertRaisesRegex(ValueError, "SELECTOR"):
                subject.vector_target_transform(space, local)
        with self.assertRaisesRegex(ValueError, "SELECTOR"):
            subject.rotation_vector_bindings("Unknown")


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV), "pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        raw = cls.path.read_bytes()
        cls.hash = hashlib.sha256(raw).hexdigest()
        cls.data = json.loads(raw)
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.graph = cls.graphs[subject.KEY]
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.others = cls.unrelated(items)
        cls.older = copy.deepcopy(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.expected_delta = (0 if subject.version_rule_proven(
            items[subject.KEY]["control"]["version_proofs"][subject.VERSION]) else 23)
        cls.proof = subject.build_proof(cls.data, cls.graphs, cls.source)

    @staticmethod
    def unrelated(items):
        return hashlib.sha256(json.dumps({k: v["control"]["version_proofs"] for k, v in items.items()
                                          if k != subject.KEY}, sort_keys=True).encode()).hexdigest()

    def small_data(self):
        items = self.data["stage2_active_dependency_worklist"]["items"]
        return {"stage2_native_source_batch": {"ue_commit": subject.COMMIT},
                "stage2_active_dependency_worklist": {"items": {k: copy.deepcopy(items[k]) for k in (*subject.CHILDREN, subject.KEY)}},
                "stage2_selection_batch": copy.deepcopy(self.data["stage2_selection_batch"]),
                "stage2_editor_supplement": copy.deepcopy(self.data["stage2_editor_supplement"])}

    def pin_mutation(self, index, name, field, value):
        graph = copy.deepcopy(self.graph)
        next(p for p in graph["nodes"][index]["pins"] if p["name"] == name)[field] = value
        return graph

    def property_mutation(self, index, name, value):
        graph = copy.deepcopy(self.graph)
        next(p for p in graph["nodes"][index]["native_properties"]["properties"] if p["name"] == name)["value_ue_text"] = value
        return graph

    def test_positive_is_source_only_preserves_other_versions_and_disk(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        proof = items[subject.KEY]["control"]["version_proofs"][subject.VERSION]
        self.assertTrue(subject.version_rule_proven(proof))
        self.assertEqual(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"], self.older)
        self.assertEqual(self.unrelated(items), self.others)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), self.hash)
        self.assertEqual(self.proof["stage2_status_ready_v1"]["proven_effect_links"] - self.before, self.expected_delta)
        rule, digest = subject.contract(self.data, self.graph)
        self.assertEqual(digest, "403dd4a01384e95b961933ca0dc2852e8043b17239703f01f3e4c0594d8581ae")
        self.assertEqual(rule["parameter_map_defaults"]["Module.Random Seed"], ("1", []))
        self.assertEqual(rule["parameter_map_defaults"]["Engine.Owner.Rotation"], ("0.000,0.000,0.000,0.000", []))
        self.assertEqual(rule["parameter_map_defaults"]["Particles.MeshOrientation"], ("0.000,0.000,0.000,1.000", []))
        self.assertEqual(set(rule["child_static_propagation"]), {"3", "7", "16", "20", "21", "22", "26", "38", "39", "51", "55"})

    def test_quaternion_order_none_bypass_and_output_writes_rejected(self):
        for index, name, value in ((3, "Quaternion A", ["6:1"]), (7, "Quaternion A", ["11:1"]),
                                   (71, "Quat if None", ["9:4"]), (2, "Particles.InitialRotation", ["11:1"]),
                                   (34, "Local.Module.OrientationQuat", ["5:1"]), (48, "Local.Module.RotationQuat", ["49:6"])):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.pin_mutation(index, name, "linked_pin_keys", value))

    def test_time_units_existing_quaternion_and_coordinate_edges_rejected(self):
        for index, name, field, value in ((38, "DeltaTime", "default_value", "0.016667"),
                                         (38, "Normalize Rotations", "default_value", "false"),
                                         (46, "Quat if Mesh", "linked_pin_keys", ["41:1"]),
                                         (39, "Apply Scale", "default_value", "true"),
                                         (45, "ENiagaraCoordinateSpace if Mesh", "default_value", "Local"),
                                         (19, "Orientation Vector if Simulation", "linked_pin_keys", ["22:5"]),
                                         (18, "Vector if false", "linked_pin_keys", ["22:5"]),
                                         (63, "Quat if true", "linked_pin_keys", ["61:1"]),
                                         (74, "NiagaraMatrix if false", "linked_pin_keys", ["52:1"])):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.pin_mutation(index, name, field, value))

    def test_safe_normalize_matrix_conversion_types_and_child_propagation_rejected(self):
        for index, name, value in ((16, "Threshold", "0.000001"), (20, "Fallback", "0.000,0.000,1.000"),
                                   (52, "Row 3", "0,0,0,0.000000"), (55, "Override Seed", "false")):
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.pin_mutation(index, name, "default_value", value))
        for index, name, value in ((55, "PropagatedStaticSwitchParameters", "((ParameterName=RandomnessMode))"),
                                   (39, "SelectedScriptVersion", "OTHER"), (38, "FunctionScript", "WRONG"),
                                   (17, "SwitchTypeData", "(SwitchConstant=Wrong)"), (41, "Connections", "()")):
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.property_mutation(index, name, value))
        graph = copy.deepcopy(self.graph)
        typed = graph["nodes"][68]["pins"][1]["type"]["properties"]
        next(p for p in typed if p["name"] == "PinSubCategoryObject")["value_ue_text"] = "NiagaraVector"
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            subject.verify_graph(graph)

    def test_persistent_default_association_and_joined_values_rejected(self):
        graph = self.property_mutation(10, "PinOutputToPinDefaultPersistentId", "()")
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data, graph)
        for index, name, value in ((53, "None", "0"), (61, "None", "0.000,0.000,0.000,1.000"),
                                   (37, "None", "1.000,0.000,0.000")):
            # The source-bound supplement validates pin shape/defaults before
            # exposing joined values; an altered pin must fail at that boundary.
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH"):
                subject.contract(self.data, self.pin_mutation(index, name, "default_value", value))

    def test_exact_version_commit_enum_and_raw_summary_rejected(self):
        for field, value in (("engine_version", "5.0"), ("requested_version", "OTHER"), ("resolved_version", "OTHER")):
            graph = copy.deepcopy(self.graph); graph[field] = value
            with self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                subject.verify_graph(graph)
        small = self.small_data()
        small["stage2_native_source_batch"]["ue_commit"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        small["stage2_selection_batch"]["enum_display_maps"][subject.ROTATION_ENUM]["NewEnumerator3"] = "World"
        with self.assertRaisesRegex(ValueError, "ENUM_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        small["stage2_active_dependency_worklist"]["items"][subject.KEY]["source_graph"]["graph_sha256"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "GRAPH_IDENTITY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)

    def test_all_exact_children_and_dependency_join_rejected(self):
        for child in subject.CHILDREN:
            small = self.small_data()
            small["stage2_active_dependency_worklist"]["items"][child]["control"]["version_proofs"][subject.VERSION]["ue_rule"] = "UNASSESSED"
            with self.subTest(child=child), self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        small["stage2_active_dependency_worklist"]["items"][subject.CHILDREN[0]]["control"]["version_proofs"][subject.VERSION]["source_version"] = "5.0.0-19505902 ++UE5+Release-5.0"
        with self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        del small["stage2_active_dependency_worklist"]["items"][subject.CHILDREN[0]]["control"]["version_proofs"][subject.VERSION]
        with self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        small["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["outgoing_graph_edges"] = []
        with self.assertRaisesRegex(ValueError, "DEPENDENCY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)

    def test_source_hash_and_missing_pin_supplement_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError, FileNotFoundError)):
                subject.verify_source(Path(directory))
        # Real verifier against all real files, with only the returned hash corrupted.
        original = subject.shared.sha_file
        selected = self.source / subject.shared.SOURCE["NiagaraNodeStaticSwitch.cpp"][0]
        with mock.patch.object(subject.shared, "sha_file", side_effect=lambda p: "OTHER" if p == selected else original(p)):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                subject.verify_source(self.source)
        small = self.small_data()
        small["stage2_editor_supplement"]["archive_sha256"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "CURRENT_PIN_MAP_IDENTITY_CHANGED"):
            subject.contract(small, self.graph)


if __name__ == "__main__":
    unittest.main()
