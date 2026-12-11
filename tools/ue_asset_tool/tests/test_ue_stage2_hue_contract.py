"""Exact saved Hue graph/source checks; these are not runtime parity tests."""

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_hue_contract as hue


@unittest.skipUnless(all(os.getenv(name) for name in (
    "SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")),
    "saved source package not selected")
class HueContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.graph = hue.load_graph(data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]),
                                  os.environ.get("SOLUM_STAGE2_RAW_GRAPH_CACHE"))
        cls.source = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.data = {"stage2_native_source_batch": data["stage2_native_source_batch"],
                    "stage2_active_dependency_worklist": {"items": {
                        key: data["stage2_active_dependency_worklist"]["items"][key]
                        for key in (hue.HUE, hue.INLINE, hue.DISCONNECTED)}}}

    def test_exact_graph_and_source(self):
        hue.verify_graph(self.graph)
        hue.verify_source(self.source)

    def mutate_pin(self, index, name, field, value):
        graph = copy.deepcopy(self.graph)
        next(p for p in graph["nodes"][index]["pins"] if p["name"] == name)[field] = value
        with self.assertRaises(ValueError):
            hue.verify_graph(graph)

    def test_hue_units_are_turns_not_degrees(self):
        self.mutate_pin(12, "B", "default_value", "1.000000")

    def test_hue_input_conversion_wiring(self):
        self.mutate_pin(2, "h", "linked_pin_keys", ["15:0"])

    def test_blank_max_is_not_catalogue_one(self):
        self.mutate_pin(10, "B", "default_value", "1.0")

    def test_no_upper_saturation_clamp(self):
        graph = copy.deepcopy(self.graph)
        self.change_property(graph, 10, "OpName", "Numeric::Min")
        with self.assertRaisesRegex(ValueError, "HUE_OPERATOR_CHANGED"):
            hue.verify_graph(graph)

    @staticmethod
    def change_property(graph, index, name, value):
        next(p for p in graph["nodes"][index]["native_properties"]["properties"]
             if p["name"] == name)["value_ue_text"] = value

    def mutate_hlsl(self, before, after):
        graph = copy.deepcopy(self.graph)
        code = hue.properties(graph["nodes"][2])["CustomHlsl"]
        self.assertIn(before, code)
        self.change_property(graph, 2, "CustomHlsl", code.replace(before, after))
        with self.assertRaisesRegex(ValueError, "HUE_INLINE_CHANGED"):
            hue.verify_graph(graph)

    def test_exact_rounded_coefficients_not_ideal_identity(self):
        self.mutate_hlsl(".300*vscos", ".299*vscos")

    def test_inline_degree_to_radian_conversion(self):
        self.mutate_hlsl("h*3.1415927/180", "h")

    def test_alpha_preserved_not_value_scaled(self):
        self.mutate_hlsl("OutputColor.a = InputColor.a", "OutputColor.a = v*InputColor.a")

    def test_disconnected_matrix_cannot_be_active(self):
        self.mutate_pin(0, "NewOutput", "linked_pin_keys", ["7:2"])
        self.assertNotIn(7, hue.output_reachable(self.graph))

    def test_bad_graph_hash_rejected(self):
        with self.assertRaisesRegex(ValueError, "HUE_GRAPH_CONTENT_CHANGED"):
            hue.admit_graph(b"{}")

    def test_bad_source_hash_rejected(self):
        with patch.object(hue, "verify_arithmetic_source"), patch.object(hue, "sha_file", return_value="bad"):
            with self.assertRaisesRegex(ValueError, "HUE_SOURCE_CHANGED"):
                hue.verify_source(self.source)

    def test_cache_bytes_rechecked(self):
        with tempfile.TemporaryDirectory() as directory:
            # Never writes outside this ephemeral test directory.
            path = Path(directory) / (hue.GRAPH_SHA + ".json")
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "HUE_GRAPH_CONTENT_CHANGED"):
                hue.load_graph(self.data, Path("archive-not-used"), directory)

    def test_publish_preserves_disconnected_and_original_version(self):
        data = copy.deepcopy(self.data)
        before = copy.deepcopy(data["stage2_active_dependency_worklist"]["items"][hue.DISCONNECTED])
        old = copy.deepcopy(data["stage2_active_dependency_worklist"]["items"][hue.HUE]
                            ["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        hue.apply(data, self.graph, self.source)
        self.assertEqual(before, data["stage2_active_dependency_worklist"]["items"][hue.DISCONNECTED])
        self.assertEqual(old, data["stage2_active_dependency_worklist"]["items"][hue.HUE]
                         ["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"])
        proven = copy.deepcopy(data)
        hue.apply(data, self.graph, self.source)
        self.assertEqual(proven, data)


if __name__ == "__main__":
    unittest.main()
