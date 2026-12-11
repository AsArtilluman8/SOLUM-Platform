"""Exact AddVelocity D0E source formulas and source/dependency mutation guards."""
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
import ue_stage2_add_velocity_contract as subject


class FormulaTests(unittest.TestCase):
    def test_point_uses_distance_not_inverted_falloff_and_gate_is_optional(self):
        self.assertEqual(subject.point_speed_reference(10, (2, .5), .5, 2, True, True), 8.75)
        self.assertEqual(subject.point_speed_reference(10, (2, .5), 0, 2, True, True), 5)
        self.assertEqual(subject.point_speed_reference(10, (2, .5), 1, 2, True, True), 20)
        self.assertEqual(subject.point_speed_reference(10, (2, .5), .5, 2, False, True), 0)
        self.assertEqual(subject.point_speed_reference(10, (2, .5), .5, 2, False, False), 10)
        self.assertEqual(subject.point_speed_reference(10, (2, .5), -1, 2, True, True), 5)
        for within, enabled in ((1, True), (True, 0)):
            with self.assertRaisesRegex(ValueError, "SELECTOR"):
                subject.point_speed_reference(10, (2, .5), .5, 2, within, enabled)

    def test_cone_distribution_range_saturates_sample_not_angles(self):
        self.assertEqual(subject.distribution_range_reference(0), (1, 1))
        self.assertEqual(subject.distribution_range_reference(.5), (.25, 1))
        self.assertEqual(subject.distribution_range_reference(2), (-.5, 1))
        self.assertEqual(subject.cone_angle_reference(45, True, .25), 11.25)
        self.assertEqual(subject.cone_angle_reference(45, True, -.2), 0)
        self.assertEqual(subject.cone_angle_reference(720, True, 2), 720)
        self.assertEqual(subject.cone_angle_reference(45, False, -.2), 45)
        with self.assertRaisesRegex(ValueError, "SELECTOR"):
            subject.cone_angle_reference(45, 1, .5)

    def test_cone_speed_falloff_after_child_speed_and_no_hidden_normalize(self):
        self.assertEqual(subject.cone_falloff_reference((2, -4, 0), .5, .5, True), (1.03125, -2.0625, 0))
        self.assertEqual(subject.cone_falloff_reference((2, -4, 0), -.2, 2, True), (0, 0, 0))
        self.assertEqual(subject.cone_falloff_reference((2, -4, 0), .5, .5, False), (2, -4, 0))
        with self.assertRaisesRegex(ValueError, "SELECTOR"):
            subject.cone_falloff_reference((1, 0, 0), 1, 1, 0)


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(x) for x in ENV), "pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        raw = cls.path.read_bytes(); cls.hash = hashlib.sha256(raw).hexdigest()
        cls.data = json.loads(raw); cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.graph = cls.graphs[subject.KEY]
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.other = cls.unrelated(items)
        cls.older = copy.deepcopy(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        cls.was_proven = subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION])
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.proof = subject.build_proof(cls.data, cls.graphs, cls.source)

    @staticmethod
    def unrelated(items):
        return hashlib.sha256(json.dumps({k: r["control"]["version_proofs"] for k, r in items.items() if k != subject.KEY}, sort_keys=True).encode()).hexdigest()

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

    def test_source_only_positive_old_version_and_unrelated_disk_preserved(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        self.assertTrue(subject.version_rule_proven(items[subject.KEY]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual(items[subject.KEY]["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"], self.older)
        self.assertEqual(self.unrelated(items), self.other)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), self.hash)
        self.assertEqual(self.proof["stage2_status_ready_v1"]["proven_effect_links"] - self.before, 0 if self.was_proven else 23)
        rule, digest = subject.contract(self.data, self.graph)
        self.assertEqual(digest, "403dd4a01384e95b961933ca0dc2852e8043b17239703f01f3e4c0594d8581ae")
        self.assertEqual(rule["parameter_map_defaults"]["Module.Rotation Coordinate Space"], ("Local", []))
        self.assertEqual(rule["parameter_map_defaults"]["Module.Invert Velocity Falloff"], ("true", []))
        self.assertEqual(rule["parameter_map_defaults"]["Module.Constrain To Radius"], ("0.000000", []))
        self.assertEqual(set(rule["child_static_propagation"]), {"7", "14", "30", "59"})

    def test_repeated_proof_is_idempotent_and_still_checks_semantic_guards(self):
        # Aggregation is already exercised on the full ledger in setUpClass;
        # isolate repeated publication without deriving a second full ledger.
        small = self.small_data()
        existing = copy.deepcopy(small["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"][subject.VERSION])
        with mock.patch.object(subject, "derive", side_effect=lambda data: data):
            result = subject.build_proof(small, self.graphs, self.source)
            self.assertEqual(result["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["version_proofs"][subject.VERSION], existing)
            graphs = {subject.KEY: self.pin_mutation(4, "Particles.Velocity", "linked_pin_keys", ["2:1"])}
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.build_proof(small, graphs, self.source)

    def test_branch_and_map_order_accumulation_output_edges_rejected(self):
        for index, name, links in ((29, "NiagaraParameterMap if From Point", ["9:1"]),
                                   (13, "NiagaraParameterMap if In Cone", ["6:1"]),
                                   (9, "Source", ["1:0"]), (4, "Particles.Velocity", ["2:1"]),
                                   (2, "Particles.Velocity", ["7:16"]),
                                   (19, "Output.Module.NormalizedFalloff", ["63:7"]),
                                   (36, "Selector", ["18:11"]), (32, "NiagaraFloat if False", ["36:3"])):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.pin_mutation(index, name, "linked_pin_keys", links))

    def test_cone_units_rng_seeds_falloff_and_transform_bindings_rejected(self):
        for index, name, field, value in ((59, "Seed", "default_value", "0"),
                                         (14, "Seed", "linked_pin_keys", ["31:1"]),
                                         (14, "Evaluation Type", "default_value", "NewEnumerator1"),
                                         (14, "Cone Distribution", "default_value", "0.500000"),
                                         (14, "Enable Cone Axis Rotation", "default_value", "false"),
                                         (14, "Enable Flattened Endcaps", "default_value", "true"),
                                         (14, "Enable Random Position", "default_value", "false"),
                                         (62, "Apply Scale", "default_value", "true"),
                                         (63, "Start Position", "linked_pin_keys", ["64:2"]),
                                         (33, "A", "linked_pin_keys", ["34:1"]),
                                         (56, "A", "linked_pin_keys", ["63:10"]),
                                         (55, "B", "default_value", "0.000000"),
                                         (48, "B", "default_value", "1.000000"),
                                         (60, "B", "default_value", "0.000000")):
            with self.subTest(index=index, name=name), self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.pin_mutation(index, name, field, value))

    def test_static_alias_propagation_versions_operators_and_position_types_rejected(self):
        for index, name, value in ((14, "PropagatedStaticSwitchParameters", "()"),
                                   (7, "PropagatedStaticSwitchParameters", "()"),
                                   (30, "PropagatedStaticSwitchParameters", "()"),
                                   (59, "PropagatedStaticSwitchParameters", "()"),
                                   (62, "SelectedScriptVersion", "E2FA8534416015E3F1F21E9E9155CE60"),
                                   (63, "FunctionScript", "WRONG"), (45, "OpName", "Numeric::Mul")):
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                subject.verify_graph(self.property_mutation(index, name, value))
        alias = subject.shared.properties(self.graph["nodes"][14])["PropagatedStaticSwitchParameters"]
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            subject.verify_graph(self.property_mutation(14, "PropagatedStaticSwitchParameters", alias.replace("Cone Angle Mode", "Angle Input")))
        graph = copy.deepcopy(self.graph)
        props = graph["nodes"][18]["pins"][4]["type"]["properties"]
        next(p for p in props if p["name"] == "PinSubCategoryObject")["value_ue_text"] = "NiagaraVector"
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            subject.verify_graph(graph)

    def test_defaults_association_and_supplement_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.contract(self.data, self.property_mutation(15, "PinOutputToPinDefaultPersistentId", "()"))
        for index, name, value in ((15, "None", "0.000,0.000,1.000"), (31, "None", "1")):
            with self.assertRaisesRegex(ValueError, "CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH"):
                subject.contract(self.data, self.pin_mutation(index, name, "default_value", value))
        small = self.small_data(); small["stage2_editor_supplement"]["archive_sha256"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "CURRENT_PIN_MAP_IDENTITY_CHANGED"):
            subject.contract(small, self.graph)

    def test_child_exact_version_dependencies_raw_commit_and_engine_guards(self):
        for child in subject.CHILDREN:
            small = self.small_data()
            small["stage2_active_dependency_worklist"]["items"][child]["control"]["version_proofs"][subject.VERSION]["ue_rule"] = "UNASSESSED"
            with self.subTest(child=child), self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                subject.build_proof(small, self.graphs, self.source)
        small = self.small_data()
        small["stage2_active_dependency_worklist"]["items"][subject.CHILDREN[0]]["control"]["version_proofs"][subject.VERSION]["source_version"] = "5.0"
        with self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data(); small["stage2_active_dependency_worklist"]["items"][subject.KEY]["control"]["outgoing_graph_edges"] = []
        with self.assertRaisesRegex(ValueError, "DEPENDENCY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)
        small = self.small_data(); small["stage2_active_dependency_worklist"]["items"][subject.KEY]["source_graph"]["graph_sha256"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "GRAPH_IDENTITY_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)
        with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
            subject.build_proof({"stage2_native_source_batch": {"ue_commit": "OTHER"}}, self.graphs, self.source)
        for field in ("engine_version", "requested_version", "resolved_version"):
            graph = copy.deepcopy(self.graph); graph[field] = "OTHER"
            with self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                subject.verify_graph(graph)

    def test_enum_and_native_source_alias_hash_guards(self):
        small = self.small_data()
        small["stage2_selection_batch"]["enum_display_maps"][subject.MODE_ENUM]["NewEnumerator1"] = "Linear"
        with self.assertRaisesRegex(ValueError, "ENUM_CHANGED"):
            subject.build_proof(small, self.graphs, self.source)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError, FileNotFoundError)):
                subject.verify_source(Path(directory))
        original = subject.shared.sha_file
        selected = self.source / subject.ALIAS_SOURCE[0]
        with mock.patch.object(subject.shared, "sha_file", side_effect=lambda p: "OTHER" if p == selected else original(p)):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                subject.verify_source(self.source)


if __name__ == "__main__":
    unittest.main()
