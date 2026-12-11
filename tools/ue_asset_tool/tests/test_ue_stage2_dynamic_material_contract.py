import copy
import itertools
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_dynamic_material_contract import (
    ATTRIBUTES, E99C, F9DC, FAMILY, SPECS, VERSION, build, consumer_packet,
    dynamic_material_reference, load_graphs, verify_convert, verify_graph, verify_sources)


class DynamicMaterialEquationTests(unittest.TestCase):
    def setUp(self):
        self.incoming = {name: tuple(10 * i + c + 1 for c in range(4))
                         for i, name in enumerate(ATTRIBUTES)}
        self.incoming["unrelated"] = "preserve"
        self.values = [(100 * i + 101, 100 * i + 102, 100 * i + 103, 100 * i + 104)
                       for i in range(4)]

    def test_all_static_index_combinations_preserve_unselected_destinations(self):
        masks = [(True,) * 4] * 4
        for version in SPECS:
            for indices in itertools.product((False, True), repeat=4):
                result = dynamic_material_reference(version, self.incoming, indices, masks, self.values)
                for i, name in enumerate(ATTRIBUTES):
                    self.assertEqual(result[name], self.values[i] if indices[i] else self.incoming[name])
                self.assertEqual(result["unrelated"], "preserve")

    def test_each_channel_preserves_exact_own_attribute_e99c(self):
        for index in range(4):
            for channel in range(4):
                masks = [[True] * 4 for _ in range(4)]
                masks[index][channel] = False
                result = dynamic_material_reference(E99C, self.incoming, [True] * 4, masks, self.values)
                expected = list(self.values[index])
                expected[channel] = self.incoming[ATTRIBUTES[index]][channel]
                self.assertEqual(result[ATTRIBUTES[index]], tuple(expected))

    def test_f9dc_index1_reads_post_index0_not_old_index1(self):
        masks = [[True] * 4, [False, True, False, True], [True] * 4, [True] * 4]
        result = dynamic_material_reference(F9DC, self.incoming, [True] * 4, masks, self.values)
        self.assertEqual(result[ATTRIBUTES[1]], (101, 202, 103, 204))
        result = dynamic_material_reference(F9DC, self.incoming, [False, True, False, False], masks, self.values)
        self.assertEqual(result[ATTRIBUTES[1]], (1, 202, 3, 204))

    def test_f9dc_index1_is_sensitive_to_index0_channel_preservation(self):
        masks = [[False, True, False, True], [False] * 4, [True] * 4, [True] * 4]
        result = dynamic_material_reference(F9DC, self.incoming, [True, True, False, False], masks, self.values)
        self.assertEqual(result[ATTRIBUTES[1]], (1, 102, 3, 104))

    def test_absent_attribute_versioned_fallback_and_no_synthesis_when_disabled(self):
        values = [(0.,) * 4] * 4
        masks = [(False,) * 4] * 4
        for version in SPECS:
            self.assertEqual(dynamic_material_reference(version, {}, [False] * 4, masks, values), {})
        e = dynamic_material_reference(E99C, {}, [True] * 4, masks, values)
        f = dynamic_material_reference(F9DC, {}, [True] * 4, masks, values)
        self.assertEqual(e[ATTRIBUTES[1]], (1.,) * 4)
        self.assertEqual(f[ATTRIBUTES[1]], (0.,) * 4)

    def test_raw_values_not_clamped_and_caller_map_not_mutated(self):
        incoming = copy.deepcopy(self.incoming)
        values = [(-2., 3., 20., -10.)] * 4
        result = dynamic_material_reference(E99C, incoming, [True] * 4, [(True,) * 4] * 4, values)
        self.assertEqual(result[ATTRIBUTES[0]], values[0])
        self.assertEqual(incoming, self.incoming)

    def test_fixture_unknown_selector_not_silently_true(self):
        with self.assertRaisesRegex(ValueError, "INPUT_UNSUPPORTED"):
            dynamic_material_reference(E99C, self.incoming, ["false"] * 4,
                                       [(True,) * 4] * 4, self.values)


@unittest.skipUnless(all(os.getenv(name) for name in
                         ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE",
                          "SOLUM_STAGE2_UE_SOURCE")), "exact saved inputs not selected")
class DynamicMaterialSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.root = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.graphs = load_graphs(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]), SPECS)

    def test_both_source_versions_proven_without_other_proof_changes(self):
        before = copy.deepcopy(self.data)
        data = build(copy.deepcopy(before), self.graphs, self.root)
        for item in SPECS:
            proofs = data["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"]
            self.assertEqual(proofs[VERSION]["ue_rule"], "PROVEN")
            for version, proof in proofs.items():
                if version != VERSION:
                    self.assertEqual(proof, before["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"][version])
        for key in ("stage2_particle_hlsl_contract", "stage2_particle_state_contract", "stage2_emitter_sample_curve_packet"):
            self.assertEqual(data[key], before[key])

    def test_saved_all50_and_ultimate_call_inventory(self):
        packet = consumer_packet(self.data)
        self.assertEqual(packet["calls"], 133)
        self.assertEqual(packet["usage_counts"], {"ParticleUpdateScript": 117, "ParticleSpawnScriptInterpolated": 16})
        ultimate = {key: len(value) for key, value in packet["per_effect"].items() if "Ultimate" in key}
        self.assertEqual(sorted(ultimate.values()), [2, 3, 10])

    def test_attribute_read_version_mutation_fails_closed(self):
        graph = copy.deepcopy(self.graphs[F9DC])
        graph["nodes"][25]["pins"][1]["name"] = ATTRIBUTES[1]
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            verify_graph(self.data, F9DC, graph)

    def test_channel_default_and_sequential_map_mutations_fail_closed(self):
        for node, pin, field, value in ((2, 5, "default_value", "false"),
                                        (25, 0, "linked_pin_keys", ["1:0"])):
            graph = copy.deepcopy(self.graphs[E99C])
            graph["nodes"][node]["pins"][pin][field] = value
            with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
                verify_graph(self.data, E99C, graph)

    def test_converter_paths_and_pin_ids_are_not_guessed(self):
        node = copy.deepcopy(self.graphs[E99C]["nodes"][4])
        entries = node["native_properties"]["properties"]
        entry = next(p for p in entries if p["name"] == "Connections")
        entry["value_ue_text"] = entry["value_ue_text"].replace('SourcePath=("X")', 'SourcePath=("Y")')
        with self.assertRaisesRegex(ValueError, "CONVERSION_CHANNEL_CHANGED"):
            verify_convert(node, False)
        graph = copy.deepcopy(self.graphs[E99C])
        entry = next(p for p in graph["nodes"][2]["native_properties"]["properties"]
                     if p["name"] == "PinOutputToPinDefaultPersistentId")
        entry["value_ue_text"] = "()"
        with self.assertRaisesRegex(ValueError, "GRAPH_SEMANTICS_CHANGED"):
            verify_graph(self.data, E99C, graph)

    def test_unresolved_static_caller_selection_fails_closed(self):
        data = copy.deepcopy(self.data)
        call = next(c for e in data["effects"] for s in e["stages"]
                    for c in s.get("module_calls", []) if c.get("script_path") == FAMILY)
        first = next(iter(call["source_selection"]["static_choices"].values()))
        first["choice"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "STATIC_SELECTION_UNRESOLVED"):
            consumer_packet(data)

    def test_native_source_hash_mutation_fails_closed(self):
        with mock.patch("ue_stage2_dynamic_material_contract.sha_file", return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                verify_sources(self.root)


if __name__ == "__main__":
    unittest.main()
