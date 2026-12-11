"""Pinned-source regression for one small shared UE5.1.1 math bundle."""

import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
REQUIRED_ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE",
                "SOLUM_STAGE2_UE_SOURCE")


class ExactGraphCacheTests(unittest.TestCase):
    def test_cached_exact_bytes_skip_archive_and_corruption_fails_closed(self):
        subject = importlib.import_module("ue_stage2_easy_vector_contract")
        item = "GRAPH_FUNCTION_VERSION::/Fixture.Fixture@0000"
        body = b'{"script_path":"/Fixture.Fixture","requested_version":"0000","nodes":[]}'
        sha = hashlib.sha256(body).hexdigest()
        data = {"stage2_active_dependency_worklist": {
            "source_archive_sha256": "unused_when_exact_cached_graph_exists",
            "items": {item: {"key": "/Fixture.Fixture@0000", "source_graph_file": "graphs/f.json",
                "source_graph": {"graph_sha256": sha, "node_count": 0,
                    "function_dependency_count": 0, "custom_hlsl_nodes": []}}}}}
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.dict(os.environ, SOLUM_STAGE2_RAW_GRAPH_CACHE=directory), \
                mock.patch.object(subject, "GRAPHS", {item: (sha, 0)}):
            # Generated synthetic test fixture, not a project source edit.
            path = Path(directory) / (sha + ".json")
            path.write_bytes(body)
            with mock.patch.object(subject, "sha_file", side_effect=AssertionError("archive reread")):
                self.assertEqual(subject.load_graphs(data, Path("absent.tar.gz"))[item]["nodes"], [])
            path.write_bytes(body + b" ")
            with self.assertRaisesRegex(ValueError, "GRAPH_SHA_CHANGED"):
                subject.load_graphs(data, Path("absent.tar.gz"))


@unittest.skipUnless(all(os.getenv(key) for key in REQUIRED_ENV),
                     "pinned Stage2 inputs not selected")
class EasyVectorContractTests(unittest.TestCase):
    def test_initial_forces_snapshot_order_raw_warmup_and_reset_predicates(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.INITIAL_FORCES]
        subject.verify_graph(subject.INITIAL_FORCES,graph)
        for index,name,links in ((7,"A",["23:2"]),(18,"Output.Module.IncomingPhysicsForce",["19:3"]),
                                 (26,"InputPin",["1:0"]),(19,"Selector",["17:1"])):
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][index]["pins"] if p["name"]==name)["linked_pin_keys"] = links
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.INITIAL_FORCES,wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][16]["native_properties"]["properties"] if p["name"]=="OpName")["value_ue_text"]="Boolean::LogicAnd"
        with self.assertRaisesRegex(ValueError,"OPERATOR_CHANGED"):
            subject.verify_graph(subject.INITIAL_FORCES,wrong)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.INITIAL_FORCES]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("No DeltaTime",rule["units"])
        self.assertIn("RAW original F",rule["units"])
        self.assertIn("original F/R",rule["outputs"])

    def test_initial_force_mass_clamp_and_position_type_are_not_erased(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.INITIAL_FORCES]
        for index in (6,25):
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][index]["pins"] if p["name"]=="B")["default_value"]="0.0"
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.INITIAL_FORCES,wrong)
        wrong = copy.deepcopy(graph)
        typed = next(p for p in wrong["nodes"][9]["pins"] if p["name"]=="NiagaraPosition if True")
        next(p for p in typed["type"]["properties"] if p["name"]=="PinSubCategoryObject")["value_ue_text"]="/Script/CoreUObject.ScriptStruct'/Script/CoreUObject.Vector3f'"
        with self.assertRaisesRegex(ValueError,"TYPED_BRANCH_CHANGED"):
            subject.verify_graph(subject.INITIAL_FORCES,wrong)

    def test_failed_shared_fixture_is_not_recalculated_for_every_consumer(self):
        subject = self.subject()
        cls = self.__class__
        with mock.patch.object(cls,"positive_proof",None), mock.patch.object(cls,"positive_proof_error",None), \
                mock.patch.object(subject,"build_proof",side_effect=ValueError("FIXTURE_BOUNDARY_FAILED")) as build:
            with self.assertRaisesRegex(ValueError,"FIXTURE_BOUNDARY_FAILED"):
                self.shared_positive_proof(subject)
            with self.assertRaisesRegex(RuntimeError,"FIXTURE_BOUNDARY_FAILED"):
                self.shared_positive_proof(subject)
            self.assertEqual(build.call_count,1)

    def test_simulation_position_keeps_local_origin_and_unused_call_inactive(self):
        subject = self.subject()
        for item in (subject.SIM_POSITION_OLD,subject.SIM_POSITION_INPUT,subject.SIM_POSITION):
            graph = self.graphs_from_archive(subject)[item]
            subject.verify_graph(item,graph)
            index = 1 if item == subject.SIM_POSITION_OLD else 3
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][index]["pins"] if p["name"] == "NiagaraPosition if true")["default_value"] = "1.000,0.000,0.000"
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(item,wrong)
        graph = copy.deepcopy(self.graphs_from_archive(subject)[subject.SIM_POSITION])
        next(p for p in graph["nodes"][4]["pins"] if p["name"] == "OutVector")["linked_pin_keys"] = ["0:0"]
        with self.assertRaisesRegex(ValueError,"UNUSED_CALL_CHANGED"):
            subject.verify_graph(subject.SIM_POSITION,graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.SIM_POSITION]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("NOT executed",rule["outputs"])

    def test_system_location_composes_origin_offset_and_preserves_unmatched_group(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.SYSTEM_LOCATION]
        subject.verify_graph(subject.SYSTEM_LOCATION,graph)
        for index,name,replacement in ((5,"Apply Scale","false"),(5,"Destination Space","World")):
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][index]["pins"] if p["name"] == name)["default_value"] = replacement
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(subject.SYSTEM_LOCATION,wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][11]["pins"] if p["name"] == "Position if False")["linked_pin_keys"] = ["4:2"]
        with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
            subject.verify_graph(subject.SYSTEM_LOCATION,wrong)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.SYSTEM_LOCATION]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("Begin Defaults",rule["defaults_overrides"])
        self.assertIn("preserve original position",rule["state"])
        self.assertIn("not added twice",rule["units"])

    def test_transform_base_exhaustive_spaces_and_source_defaults(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.TRANSFORM_BASE]
        subject.verify_transform_base(graph)
        for source in ("Simulation", "World", "Local"):
            for destination in ("Simulation", "World", "Local"):
                for local in (False, True):
                    self.assertEqual(subject.evaluate_transform_base(graph, source, destination, local),
                                     subject.transform_base_reference(source, destination, local))
        self.assertEqual(subject.transform_base_reference("Simulation", "World", False),
                         (True, "WorldToLocalTransform", False))
        self.assertEqual(subject.transform_base_reference("Simulation", "World", True),
                         (False, "LocalToWorldTransform", True))
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][36]["pins"] if p["name"] == "A")["linked_pin_keys"] = ["25:1"]
        with self.assertRaisesRegex(ValueError, "TRUTH_TABLE_CHANGED"):
            subject.verify_transform_base(wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "B")["default_value"] = "Local"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_transform_base(wrong)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.TRANSFORM_BASE]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("NOT identity", rule["defaults_overrides"])

    def test_transform_vectors_keep_w_zero_scale_pair_and_child_version(self):
        subject = self.subject()
        for item, operation, branch, input_name in ((subject.TRANSFORM_VECTOR_OLD,5,12,"LocalToWorld if True"),
                                                   (subject.TRANSFORM_VECTOR,7,10,"Matrix if True")):
            graph = self.graphs_from_archive(subject)[item]
            subject.verify_graph(item, graph)
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][operation]["native_properties"]["properties"] if p["name"] == "OpName")["value_ue_text"] = "Matrix::TransformPosition"
            with self.assertRaisesRegex(ValueError,"CHILD_OR_OPERATOR_CHANGED"):
                subject.verify_graph(item, wrong)
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][branch]["pins"] if p["name"] == input_name)["linked_pin_keys"] = ["8:4"]
            with self.assertRaisesRegex(ValueError,"PIN_CHANGED"):
                subject.verify_graph(item, wrong)
            rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"][VERSION]["rule"]
            self.assertIn("w=0 excludes translation", rule["units"])
            self.assertIn("not normalize", rule["space"])

    def test_transform_current_map_default_mapping_cannot_be_guessed(self):
        subject = self.subject()
        graph = copy.deepcopy(self.graphs_from_archive(subject)[subject.TRANSFORM_VECTOR])
        next(p for p in graph["nodes"][8]["native_properties"]["properties"]
             if p["name"] == "PinOutputToPinDefaultPersistentId")["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError,"DEFAULT_ASSOCIATION_MISSING"):
            subject.transform_contract(subject.TRANSFORM_VECTOR,self.data,graph,self.source)

    def test_timer_reports_active_before_restart_and_rejects_wrong_threshold(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.BOOL_TIMER]
        subject.verify_graph(subject.BOOL_TIMER, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.BOOL_TIMER]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("BEFORE optional restart", rule["ordering"])
        self.assertIn("no automatic writeback", rule["state"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][7]["pins"] if p["name"] == "B")["default_value"] = "1.0"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.BOOL_TIMER, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][0]["pins"] if p["name"] == "Timer Active")["linked_pin_keys"] = ["10:2"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.BOOL_TIMER, wrong)

    def test_sprite_scale_joins_persistent_defaults_and_composes_transient_factor(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.SCALE_SPRITE]
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.SCALE_SPRITE]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("PersistentGuid-joined", rule["defaults_overrides"])
        self.assertIn("initial snapshot", rule["state"])
        self.assertIn("not repeatedly multiplying", rule["outputs"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][7]["pins"] if p["name"] == "A")["linked_pin_keys"] = ["2:4"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.SCALE_SPRITE, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][2]["native_properties"]["properties"]
             if p["name"] == "PinOutputToPinDefaultPersistentId")["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.sprite_scale_contract(self.data, wrong, self.source)

    def test_v2_generic_keeps_specialization_and_backend_range_difference(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.V2_RANDOM_GENERIC]
        subject.verify_graph(subject.V2_RANDOM_GENERIC, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.V2_RANDOM_GENERIC]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("NOT float Min0/Max1", rule["defaults_overrides"])
        self.assertIn("ONE rand4 counter", rule["rng"])
        self.assertIn("Do NOT declare CPU/GPU", rule["rng"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][21]["pins"] if p["name"] == "Seed 2")["linked_pin_keys"] = ["4:0"]
        with self.assertRaisesRegex(ValueError, "CONNECTION_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_GENERIC, wrong)

    def test_v2_integer_keeps_inclusive_extent_and_fixed_seed_output(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.V2_RANDOM_INTEGER]
        subject.verify_graph(subject.V2_RANDOM_INTEGER, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.V2_RANDOM_INTEGER]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("extent=Max-Min+1", rule["ordering"])
        self.assertIn("rand(extent-1)", rule["rng"])
        self.assertIn("IsFixedRandomSeed", rule["outputs"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][32]["pins"] if p["name"] == "B")["default_value"] = "0"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_INTEGER, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][0]["pins"] if p["name"] == "IsFixedRandomSeed")["linked_pin_keys"] = ["7:6"]
        with self.assertRaisesRegex(ValueError, "CONNECTION_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_INTEGER, wrong)

    def test_v2_bool_has_exact_child_defaults_and_typed_value_conversion(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.V2_RANDOM_BOOL]
        subject.verify_graph(subject.V2_RANDOM_BOOL, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.V2_RANDOM_BOOL]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("extent2", rule["ordering"])
        self.assertIn("integer0 assigns false", rule["outputs"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][3]["pins"] if p["name"] == "Integer Max")["default_value"] = "2"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_BOOL, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][1]["native_properties"]["properties"] if p["name"] == "Connections")["value_ue_text"] = ""
        with self.assertRaisesRegex(ValueError, "CONVERT_MAPPING_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_BOOL, wrong)

    def test_v2_random_float_keeps_spawn_only_and_compiler_call_identity(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.V2_RANDOM_FLOAT]
        subject.verify_graph(subject.V2_RANDOM_FLOAT, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.V2_RANDOM_FLOAT]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("outside Spawn", rule["ordering"])
        self.assertIn("still reports false", rule["outputs"])
        self.assertIn("compiler constant", rule["typed_external_inputs"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][15]["pins"] if p["name"] == "Result if Update")["linked_pin_keys"] = ["34:1"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_FLOAT, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][35]["pins"] if p["name"] == "Seed 2")["linked_pin_keys"] = ["4:0"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.V2_RANDOM_FLOAT, wrong)

    def test_distance_versions_preserve_saturation_and_subtraction(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        items = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"]
        for key in (subject.DISTANCE_OLD, subject.DISTANCE_CURRENT, subject.FALLOFF_CURRENT):
            subject.verify_graph(key, graphs[key])
            if key != subject.DISTANCE_OLD:
                self.assertEqual(items[key]["control"]["version_proofs"][VERSION]["ue_rule"], "PROVEN")
        self.assertNotIn(VERSION, items[subject.DISTANCE_OLD]["control"]["version_proofs"])
        old = subject.distance_contract(subject.DISTANCE_OLD)
        current = subject.distance_contract(subject.DISTANCE_CURRENT)
        self.assertIn("NO saturation", old["ordering"])
        self.assertIn("SaturateFloat(q)", current["ordering"])
        wrong = copy.deepcopy(graphs[subject.DISTANCE_CURRENT])
        next(p for p in wrong["nodes"][2]["pins"] if p["name"] == "A")["linked_pin_keys"] = ["10:0"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.DISTANCE_CURRENT, wrong)

    def test_distance_falloff_rejects_denominator_and_connected_extra_node(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        wrong = copy.deepcopy(graphs[subject.DISTANCE_CURRENT])
        next(p for p in wrong["nodes"][7]["pins"] if p["name"] == "B")["default_value"] = "0.001000"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.DISTANCE_CURRENT, wrong)
        wrong = copy.deepcopy(graphs[subject.FALLOFF_CURRENT])
        wrong["nodes"][15]["pins"][0]["linked_pin_keys"] = ["1:3"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED|DISCONNECTED_NODE_NOW_CONNECTED"):
            subject.verify_graph(subject.FALLOFF_CURRENT, wrong)

    def test_saturate_uses_actual_context_and_independent_inline_hash(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.SATURATE]
        subject.verify_graph(subject.SATURATE, graph)
        items = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"]
        for key in (subject.SATURATE, subject.SATURATE_INLINE):
            proof = items[key]["control"]["version_proofs"][VERSION]
            self.assertEqual(proof["ue_rule"], "PROVEN")
            self.assertIn("System context always", proof["rule"]["branch"])
            self.assertIn("NaN/nonfinite", proof["rule"]["outputs"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][3]["native_properties"]["properties"] if p["name"] == "CustomHlsl")["value_ue_text"] = "OutFloat = InFloat;"
        with self.assertRaisesRegex(ValueError, "CODE_CHANGED"):
            subject.verify_graph(subject.SATURATE, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][5]["pins"] if p["name"] == "NiagaraFloat if System")["linked_pin_keys"] = ["4:2"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.SATURATE, wrong)
    def test_drag_preserves_advection_mass_and_blank_typed_default(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.DRAG_VELOCITY]
        subject.verify_graph(subject.DRAG_VELOCITY, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.DRAG_VELOCITY]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("NOT operation catalogue default", rule["defaults_overrides"])
        self.assertIn("Velocity-AdvectionVelocity", rule["ordering"])
        self.assertIn("1+d*DeltaTime", rule["ordering"])
        self.assertIn("No exp decay", rule["ordering"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "B")["default_value"] = "1.0"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.DRAG_VELOCITY, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][13]["pins"] if p["name"] == "NiagaraFloat if True")["linked_pin_keys"] = ["10:2"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.DRAG_VELOCITY, wrong)

    def test_remap_keeps_optional_clamp_and_unprotected_denominator(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.REMAP_RANGE]
        subject.verify_graph(subject.REMAP_RANGE, graph)
        rule = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.REMAP_RANGE]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("No epsilon denominator", rule["ordering"])
        self.assertIn("false→unclamped", rule["branch"])
        self.assertIn("float specialization=0", rule["defaults_overrides"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][10]["pins"] if p["name"] == "NiagaraNumeric if false")["linked_pin_keys"] = ["9:3"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.REMAP_RANGE, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][9]["pins"] if p["name"] == "Min")["default_value"] = "1"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.REMAP_RANGE, wrong)

    def test_random_range_preserves_branches_seed_order_and_original_versions(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.RANDOM_RANGE]
        subject.verify_graph(subject.RANDOM_RANGE, graph)
        proofs = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.RANDOM_RANGE]["control"]["version_proofs"]
        rule = proofs[VERSION]["rule"]
        self.assertIn("Min+selected", rule["ordering"])
        self.assertIn("both input paths", rule["ordering"])
        self.assertIn("ONE counter", rule["rng"])
        self.assertIn("NOT GPU rand4", rule["rng"])
        self.assertIn("lane evaluation/packing not assumed", rule["rng"])
        for version, proof in proofs.items():
            if version != VERSION:
                self.assertEqual(proof, self.data["stage2_active_dependency_worklist"]["items"][subject.RANDOM_RANGE]["control"]["version_proofs"][version])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][8]["pins"] if p["name"] == "Random if True")["linked_pin_keys"] = ["16:1"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.RANDOM_RANGE, wrong)
        wrong = copy.deepcopy(graph)
        prop = next(p for p in wrong["nodes"][13]["native_properties"]["properties"] if p["name"] == "Connections")
        prop["value_ue_text"] = prop["value_ue_text"].replace('SourcePath=("Seed1")', 'SourcePath=("Seed2")', 1)
        with self.assertRaisesRegex(ValueError, "SEED_PACKING_CHANGED"):
            subject.verify_graph(subject.RANDOM_RANGE, wrong)

    def test_random_source_identity_and_counter_inputs_are_not_guessed(self):
        subject = self.subject()
        subject.verify_rng_source(self.source)
        with mock.patch.object(subject, "sha_file", return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "RANDOM_RANGE_SOURCE_CHANGED"):
                subject.verify_rng_source(self.source)
        words = subject.seeded_rand3_words
        self.assertEqual(words(0, 0, 0, 1), words(0, 0, 65536, 1))
        self.assertNotEqual(words(0, 0, 0, 1), words(0, 0, 0, 2))
        self.assertEqual(words(-1, 3, 7, 1), words(0xffffffff, 3, 7, 1))
        seed, fraction = subject.stream_fraction_step(0)
        self.assertEqual(seed, 907633515)
        self.assertEqual(fraction, (seed >> 9) / 8388608)
        self.assertNotEqual(fraction, words(0, 0, 0, 1)[0] / 16777216)
        seed2, fraction2 = subject.stream_fraction_step(seed)
        self.assertEqual(seed2, (seed * 196314165 + 907633515) & 0xffffffff)
        self.assertGreaterEqual(fraction2, 0)
        self.assertLess(fraction2, 1)

    def test_random_info_preserves_usage_defaults_and_seed_order_without_rng_claim(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.RANDOM_INFO]
        subject.verify_graph(subject.RANDOM_INFO, graph)
        ref = subject.random_info_reference
        self.assertEqual(ref("Particle",0,True,12,7,99), ((12,7,99),True))
        self.assertEqual(ref("Particle",0,False,12,7,99), ((-1,-1,-1),False))
        self.assertEqual(ref("System",0,False,12,7,99), ((0,7,0),True))
        self.assertEqual(ref("Emitter",1,False,12,7,99,seed=42,override=True,fixed=True), ((42,0,0),True))
        self.assertEqual(ref("Particle",2,True,12,7,99,seed=42,override=True,fixed=True), ((-1,-1,-1),False))
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][12]["pins"] if p["name"] == "Seed2 if False")["default_value"] = "0"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.RANDOM_INFO, wrong)
        proof = self.shared_positive_proof(subject)["stage2_active_dependency_worklist"]["items"][subject.RANDOM_INFO]["control"]["version_proofs"][VERSION]
        self.assertEqual(proof["ue_rule"], "PROVEN")
        self.assertIn("downstream random draws",proof["rule"]["rng"])

    def test_apply_rotation_preserves_units_threshold_and_multiply_order(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.APPLY_ROTATION]
        subject.verify_graph(subject.APPLY_ROTATION, graph)
        updated = self.shared_positive_proof(subject)
        rule = updated["stage2_active_dependency_worklist"]["items"][subject.APPLY_ROTATION]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("A=delta,B=existing", rule["ordering"])
        self.assertIn("turns/time", rule["units"])
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "Quaternion A")["linked_pin_keys"] = ["11:0"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.APPLY_ROTATION, wrong)
        wrong = copy.deepcopy(graph)
        prop = next(p for p in wrong["nodes"][2]["native_properties"]["properties"] if p["name"] == "Connections")
        prop["value_ue_text"] = prop["value_ue_text"].replace('DestinationPath=("X")', 'DestinationPath=("Y")', 1)
        with self.assertRaisesRegex(ValueError, "AXIS_PACKING_CHANGED"):
            subject.verify_graph(subject.APPLY_ROTATION, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][13]["pins"] if p["name"] == "Vector if true")["linked_pin_keys"] = ["16:1"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.APPLY_ROTATION, wrong)

    def test_find_quaternion_preserves_fallback_threshold_and_child_versions(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        graph = graphs[subject.FIND_QUAT]
        subject.verify_graph(subject.FIND_QUAT, graph)
        self.assertEqual(subject.find_quaternion_reference([1,0,0], [1,0,0]), [0,0,0,1])
        self.assertEqual(subject.find_quaternion_reference([1,0,0], [-1,0,0]), [0,0,1,0])
        self.assertEqual(subject.find_quaternion_reference([0,1,0], [0,-1,0]), [0,0,1,0])
        self.assertEqual(subject.find_quaternion_reference([0,0,0], [1,0,0]), [0,0,0,1])
        q = subject.find_quaternion_reference([1,0,0], [0,1,0])
        self.assertAlmostEqual(q[2], 2**-0.5)
        self.assertAlmostEqual(q[3], 2**-0.5)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][3]["pins"] if p["name"] == "From")["linked_pin_keys"] = ["4:4"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.FIND_QUAT, wrong)
        wrong = copy.deepcopy(graph)
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "Fallback")["default_value"] = "0.000,0.000,1.000"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.FIND_QUAT, wrong)
        updated = self.shared_positive_proof(subject)
        for key in (subject.FIND_QUAT, subject.FIND_INLINE):
            proof = updated["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
            self.assertEqual(proof["ue_rule"], "PROVEN")

    def test_basis_quaternion_preserves_rows_without_extra_normalization(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.BASIS_QUAT, graphs[subject.BASIS_QUAT])
        updated = self.shared_positive_proof(subject)
        proof = updated["stage2_active_dependency_worklist"]["items"][subject.BASIS_QUAT]["control"]["version_proofs"][VERSION]
        self.assertEqual(proof["ue_rule"], "PROVEN")
        self.assertIn("ROWS", proof["rule"]["ordering"])
        self.assertIn("orthogonalize", proof["rule"]["ordering"])
        matrix = [[0.,1.,0.,0.], [-1.,0.,0.,0.], [0.,0.,1.,0.], [0.,0.,0.,0.]]
        self.assertGreater(subject.matrix_quaternion_reference(matrix)[2], 0)
        changed = copy.deepcopy(matrix)
        changed[0][3] = 999
        changed[3] = [999, -999, 333, 7]
        self.assertEqual(subject.matrix_quaternion_reference(matrix), subject.matrix_quaternion_reference(changed))
        wrong = copy.deepcopy(graphs[subject.BASIS_QUAT])
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "Row 0")["linked_pin_keys"] = ["6:1"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.BASIS_QUAT, wrong)

    def test_matrix_quaternion_keeps_native_cpu_gpu_tie_policy(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.MATRIX_QUAT, graphs[subject.MATRIX_QUAT])
        identity = [[float(i == j) for j in range(4)] for i in range(4)]
        for gpu in (False, True):
            self.assertEqual(subject.matrix_quaternion_reference(identity, gpu), [0, 0, 0, 1])
            for axis in range(3):
                matrix = copy.deepcopy(identity)
                for i in range(3):
                    matrix[i][i] = 1 if i == axis else -1
                expected = [0.] * 4
                expected[axis] = 1
                self.assertEqual(subject.matrix_quaternion_reference(matrix, gpu), expected)
        tie = [[0., -1., 0., 0.], [-1., 0., 0., 0.], [0., 0., -1., 0.], [0., 0., 0., 1.]]
        cpu = subject.matrix_quaternion_reference(tie)
        gpu = subject.matrix_quaternion_reference(tie, True)
        self.assertGreater(cpu[0], 0)
        self.assertLess(gpu[0], 0)
        for a, b in zip(cpu, gpu):
            self.assertAlmostEqual(a, -b)
        updated = self.shared_positive_proof(subject)
        proof = updated["stage2_active_dependency_worklist"]["items"][subject.MATRIX_SIGNATURE]["control"]["version_proofs"][VERSION]
        self.assertEqual(proof["ue_rule"], "PROVEN")
        self.assertIn("tie branch differs", proof["rule"]["branch"])
        self.assertIn("GAllowFastPathFunctionLibrary==0", proof["rule"]["resource_binding"])
        self.assertIn("NOT proof of native execution", proof["rule"]["typed_external_inputs"])
        changed = copy.deepcopy(graphs[subject.MATRIX_QUAT])
        row = next(p for p in changed["nodes"][1]["native_properties"]["properties"] if p["name"] == "Signature")
        row["value_ue_text"] = row["value_ue_text"].replace('OwnerName="FastPathLibrary"', 'OwnerName="Other"')
        with self.assertRaisesRegex(ValueError, "NATIVE_BINDING_CHANGED"):
            subject.verify_graph(subject.MATRIX_QUAT, changed)

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.archive = Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"])
        cls.source = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.graphs = None
        cls.positive_proof = None
        cls.positive_proof_error = None

    def subject(self):
        try:
            return importlib.import_module("ue_stage2_easy_vector_contract")
        except ModuleNotFoundError:
            self.fail("Shared source-proof bundle is not implemented")

    def graphs_from_archive(self, subject):
        if self.__class__.graphs is None:
            self.__class__.graphs = subject.load_graphs(self.data, self.archive)
        return self.__class__.graphs

    def shared_positive_proof(self, subject):
        # One identical positive all50 fixture, independent copies for each assertion.
        # Negative cases still invoke the real verifier on individually changed graphs.
        if self.__class__.positive_proof_error is not None:
            raise RuntimeError("Shared positive fixture already failed: " + str(self.__class__.positive_proof_error)) from self.__class__.positive_proof_error
        if self.__class__.positive_proof is None:
            # Only worklist rows/controls are mutable in derive/publish. Saved all50
            # export bodies remain shared read-only instead of cloning 100+ MB.
            worklist = self.data["stage2_active_dependency_worklist"]
            proof_input = dict(self.data)
            proof_input["stage2_active_dependency_worklist"] = {
                **worklist, "items": {key: {**row, "control": copy.deepcopy(row["control"])}
                                     for key, row in worklist["items"].items()}}
            try:
                full = subject.build_proof(
                    proof_input, self.graphs_from_archive(subject), self.source)
            except Exception as error:
                # Preserve the original failure, not a PASS/skip. Identical callers
                # must not rebuild the expensive all50 fixture after that failure.
                self.__class__.positive_proof_error = error
                raise
            # Assertions need only these proof rows and counts, not all50 export bodies.
            wanted = set(subject.GRAPHS) | {subject.XYZ_INLINE, subject.MATRIX_SIGNATURE, subject.FIND_INLINE, subject.SATURATE_INLINE}
            self.__class__.positive_proof = {
                "stage2_status_ready_v1": full["stage2_status_ready_v1"],
                "stage2_active_dependency_worklist": {"items": {
                    key: {"control": {"version_proofs": full["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"]}}
                    for key in wanted}}}
        return copy.deepcopy(self.__class__.positive_proof)

    def test_selected_graph_bundle_retains_all_prior_proofs(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        updated = self.shared_positive_proof(subject)
        self.assertGreaterEqual(updated["stage2_status_ready_v1"]["proven_effect_links"], 665)
        self.assertEqual(updated["stage2_status_ready_v1"]["required_effect_links"], 11258)
        for key in subject.GRAPHS:
            if key in (subject.DISTANCE_OLD,subject.SIM_POSITION_INPUT):
                continue  # Original UE5.0 source boundary remains unpromoted.
            proof = updated["stage2_active_dependency_worklist"]["items"][key][
                "control"]["version_proofs"][VERSION]
            self.assertEqual(proof["ue_rule"], "PROVEN", key)
            self.assertEqual(proof["check"], "SOURCE_CONTRACT_PASS", key)
        direction = updated["stage2_active_dependency_worklist"]["items"][
            subject.DIRECTION_14]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("dot(V,V) < Threshold*Threshold", direction["branch"])
        self.assertIn("length(Fallback)", direction["ordering"])
        self.assertIn("unused", direction["defaults_overrides"])
        camera = updated["stage2_active_dependency_worklist"]["items"][
            subject.CAMERA]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("overwrite", camera["ordering"])

    def test_normalized_execution_preserves_denominator_without_fake_guard(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.NORMALIZED_EXEC, graphs[subject.NORMALIZED_EXEC])
        updated = self.shared_positive_proof(subject)
        selected = updated["stage2_active_dependency_worklist"]["items"][subject.NORMALIZED_EXEC]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("N-1:N", selected["ordering"])
        self.assertIn("No max/clamp/saturate", selected["ordering"])
        self.assertIn("not stable particle ID", selected["units"])
        changed = copy.deepcopy(graphs[subject.NORMALIZED_EXEC])
        next(p for p in changed["nodes"][6]["pins"] if p["name"] == "B")["default_value"] = "1"
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.NORMALIZED_EXEC, changed)
        changed = copy.deepcopy(graphs[subject.NORMALIZED_EXEC])
        next(p for p in changed["nodes"][8]["pins"] if p["name"] == "int32 if True")["linked_pin_keys"] = ["5:0"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.NORMALIZED_EXEC, changed)

    def test_xyz_quaternion_uses_exact_inline_signs_units_and_port_mapping(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.XYZ_QUAT, graphs[subject.XYZ_QUAT])
        updated = self.shared_positive_proof(subject)
        inline = updated["stage2_active_dependency_worklist"]["items"][subject.XYZ_INLINE]["control"]["version_proofs"]
        self.assertEqual(inline[VERSION]["ue_rule"], "PROVEN")
        for version, proof in inline.items():
            if version != VERSION:
                self.assertEqual(proof, self.data["stage2_active_dependency_worklist"]["items"][subject.XYZ_INLINE]["control"]["version_proofs"][version])
        selected = inline[VERSION]["rule"]
        self.assertIn("3.1415927", selected["branch"])
        self.assertIn("-CR*SP*CY-SR*CP*SY", selected["ordering"])
        self.assertIn("not generic XYZ Euler", selected["units"])
        wrong = copy.deepcopy(graphs[subject.XYZ_QUAT])
        next(p for p in wrong["nodes"][4]["pins"] if p["name"] == "Roll")["linked_pin_keys"] = ["2:0"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(subject.XYZ_QUAT, wrong)
        wrong = copy.deepcopy(graphs[subject.XYZ_QUAT])
        next(p for p in wrong["nodes"][4]["native_properties"]["properties"] if p["name"] == "CustomHlsl")["value_ue_text"] += "\n"
        with self.assertRaisesRegex(ValueError, "CODE_CHANGED"):
            subject.verify_graph(subject.XYZ_QUAT, wrong)

    def test_wrong_direction_threshold_edge_is_rejected(self):
        subject = self.subject()
        graphs = copy.deepcopy(self.graphs_from_archive(subject))
        threshold_square = graphs[subject.DIRECTION_14]["nodes"][8]
        pin = next(row for row in threshold_square["pins"] if row["name"] == "B")
        pin["linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.DIRECTION_14, graphs[subject.DIRECTION_14])

    def test_camera_offset_must_write_particle_not_emitter(self):
        subject = self.subject()
        graphs = copy.deepcopy(self.graphs_from_archive(subject))
        output = graphs[subject.CAMERA]["nodes"][3]
        pin = next(row for row in output["pins"] if row["name"] == "Particles.CameraOffset")
        pin["name"] = "Emitter.CameraOffset"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.CAMERA, graphs[subject.CAMERA])

    def test_periodic_trig_rules_cover_polar_and_rotation_consumers(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        updated = self.shared_positive_proof(subject)
        self.assertGreaterEqual(updated["stage2_status_ready_v1"]["proven_effect_links"], 665)
        for name, fragment in (("PolarToCartesianCoordinates", "TWO_PI/Period"),
                               ("RotateVector2D", "normalized full-turn angle")):
            proof = next(row["control"]["version_proofs"][VERSION]
                         for key, row in updated["stage2_active_dependency_worklist"]["items"].items()
                         if key.startswith("NESTED_GRAPH_FUNCTION_VERSION::") and
                         name in key and VERSION in row["control"]["version_proofs"])
            self.assertEqual(proof["ue_rule"], "PROVEN")
            self.assertIn(fragment, proof["rule"]["ordering"])
        wrong_polar = copy.deepcopy(graphs[subject.POLAR])
        next(row for row in wrong_polar["nodes"][7]["pins"]
             if row["name"] == "Period")["linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.POLAR, wrong_polar)
        wrong_rotate = copy.deepcopy(graphs[subject.ROTATE])
        next(row for row in wrong_rotate["nodes"][1]["pins"]
             if row["name"] == "Period")["default_value"] = "2.0"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.ROTATE, wrong_rotate)

    def test_channel_select_source_rule(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        updated = self.shared_positive_proof(subject)
        self.assertGreater(updated["stage2_status_ready_v1"]["proven_effect_links"], 606)
        items = updated["stage2_active_dependency_worklist"]["items"]
        select = items[subject.SELECT_V4]["control"]["version_proofs"][VERSION]
        self.assertEqual(select["ue_rule"], "PROVEN")
        self.assertIn("Target Channel", select["rule"]["branch"])
        wrong_select = copy.deepcopy(graphs[subject.SELECT_V4])
        next(pin for pin in wrong_select["nodes"][4]["pins"]
             if pin["name"] == "NiagaraFloat if W")["linked_pin_keys"] = ["3:4"]
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.SELECT_V4, wrong_select)

    def test_quaternion_vector_uses_output_connected_formula(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        updated = self.shared_positive_proof(subject)
        self.assertGreater(updated["stage2_status_ready_v1"]["proven_effect_links"], 611)
        rule = updated["stage2_active_dependency_worklist"]["items"][
            subject.QUAT_VECTOR]["control"]["version_proofs"][VERSION]["rule"]
        self.assertIn("2*dot(u,v)*u", rule["ordering"])
        self.assertIn("unused", rule["defaults_overrides"])
        wrong_output = copy.deepcopy(graphs[subject.QUAT_VECTOR])
        next(pin for pin in wrong_output["nodes"][0]["pins"]
             if pin["name"] == "Vector")["linked_pin_keys"] = ["18:3"]
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.QUAT_VECTOR, wrong_output)
        wrong_two = copy.deepcopy(graphs[subject.QUAT_VECTOR])
        next(pin for pin in wrong_two["nodes"][4]["pins"]
             if pin["name"] == "B")["default_value"] = "1"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.QUAT_VECTOR, wrong_two)

    def test_spherical_preserves_both_switches_and_period(self):
        subject = self.subject()
        graph = self.graphs_from_archive(subject)[subject.SPHERICAL]
        subject.verify_graph(subject.SPHERICAL, graph)
        rule = subject.spherical_contract()
        self.assertIn("Form false: (cp*ca,cp*sa,sp)", rule["ordering"])
        self.assertIn("form true: (cp*sa,sp*sa,ca)", rule["ordering"])
        for index, name, field, value in (
                (18, "Vector if true", "linked_pin_keys", ["3:1"]),
                (10, "NiagaraFloat if true", "linked_pin_keys", ["7:2"]),
                (6, "Period", "default_value", "6.283185")):
            wrong = copy.deepcopy(graph)
            next(p for p in wrong["nodes"][index]["pins"] if p["name"] == name)[field] = value
            with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
                subject.verify_graph(subject.SPHERICAL, wrong)

    def test_small_conversions_and_angle_reject_wrong_channels_or_units(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        for item in (*subject.SMALL_CONTRACTS, subject.ANGLE):
            subject.verify_graph(item, graphs[item])
        wrong = copy.deepcopy(graphs[subject.MAKE_VEC2])
        next(p for p in wrong["nodes"][3]["pins"] if p["name"] == "Y")["linked_pin_keys"] = ["2:1"]
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.MAKE_VEC2, wrong)
        wrong = copy.deepcopy(graphs[subject.ANGLE])
        next(p for p in wrong["nodes"][3]["native_properties"]["properties"]
             if p["name"] == "OpName")["value_ue_text"] = "Numeric::ArcCosine(Radians)"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_ANGLE_OP_CHANGED"):
            subject.verify_graph(subject.ANGLE, wrong)

    def test_longest_component_has_strict_ties_and_preserves_sign(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.LONGEST, graphs[subject.LONGEST])
        self.assertIn("original V passes through", subject.longest_contract()["branch"])
        wrong = copy.deepcopy(graphs[subject.LONGEST])
        next(p for p in wrong["nodes"][2]["native_properties"]["properties"]
             if p["name"] == "OpName")["value_ue_text"] = "Numeric::CmpGE"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_LONGEST_OP_CHANGED"):
            subject.verify_graph(subject.LONGEST, wrong)
        wrong = copy.deepcopy(graphs[subject.LONGEST])
        next(p for p in wrong["nodes"][3]["pins"] if p["name"] == "Vector if False")["default_value"] = "0,0,0"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.LONGEST, wrong)

    def test_angle_unit_conversion_keeps_all_nine_branches(self):
        subject = self.subject()
        graphs = self.graphs_from_archive(subject)
        subject.verify_graph(subject.ANGLE_UNITS, graphs[subject.ANGLE_UNITS])
        wrong = copy.deepcopy(graphs[subject.ANGLE_UNITS])
        next(p for p in wrong["nodes"][8]["pins"] if p["name"] == "B")["default_value"] = "180.000000"
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.ANGLE_UNITS, wrong)
        wrong = copy.deepcopy(graphs[subject.ANGLE_UNITS])
        next(p for p in wrong["nodes"][9]["pins"] if p["name"] == "NiagaraFloat if Radians")["linked_pin_keys"] = ["12:1"]
        with self.assertRaisesRegex(ValueError, "EASY_VECTOR_PIN_CHANGED"):
            subject.verify_graph(subject.ANGLE_UNITS, wrong)


if __name__ == "__main__":
    unittest.main()
