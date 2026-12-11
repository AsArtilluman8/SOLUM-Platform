import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_emitter_sample_curve_packet import (load_di_rows, load_graph,
                                                    load_system_update_hlsl, packet, verify_graph,
                                                    verify_source)
from ue_stage2_status_ready import derive


@unittest.skipUnless(all(os.getenv(name) for name in
                         ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE",
                          "SOLUM_STAGE2_CURVE_SOURCE", "SOLUM_STAGE2_DI_ARCHIVE",
                          "SOLUM_STAGE2_SUPPLEMENT_ARCHIVE")),
                         "exact saved source inputs not selected")
class SampleCurvePacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.graph = load_graph(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]))
        cls.source = Path(os.environ["SOLUM_STAGE2_CURVE_SOURCE"])
        cls.di_rows = load_di_rows(cls.data, Path(os.environ["SOLUM_STAGE2_DI_ARCHIVE"]))
        cls.hlsl_rows = load_system_update_hlsl(
            cls.data, Path(os.environ["SOLUM_STAGE2_SUPPLEMENT_ARCHIVE"]))

    def test_all50_shared_packet_source_checked_without_false_promotion(self):
        verify_graph(self.graph)
        verify_source(self.source)
        result = packet(self.data, self.di_rows, self.hlsl_rows)
        self.assertEqual(result["counts"]["selected_graph_calls"], 87)
        self.assertEqual(result["counts"]["compiled_system_update_di_owners"], 87)
        self.assertEqual(result["counts"]["compiled_vm_external_calls"], 77)
        self.assertEqual(result["counts"]["compiled_default_curve_objects"], 87)
        self.assertEqual(result["counts"]["compiled_hlsl_callsites"], 87)
        self.assertEqual(result["affected_authored_versions"],
                         {"5.0.0-19505902 ++UE5+Release-5.0": 21})
        self.assertEqual(result["counts"]["effects_with_di_owner_without_vm_external"], 6)
        self.assertEqual(result["status"],
                         "UE511_LOADED_UE50_87_DEFAULTS_77_VM_BINDINGS_10_NOT_BOUND")
        self.assertIn("output-use check", result["vm_binding_rule"])
        self.assertEqual(sum(len(row["di_owners_without_vm_external"])
                             for row in result["per_effect"].values()), 10)
        self.assertEqual(self.data["stage2_status_ready_v1"]["proven_effect_links"], 110)

    def test_changed_curve_input_link_fails_closed(self):
        graph = copy.deepcopy(self.graph)
        pin = next(p for n in graph["nodes"] for p in n.get("pins", [])
                   if p["key"] == "121:1")
        pin["linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "SAMPLE_CURVE_PIN_CHANGED:121:1"):
            verify_graph(graph)

    def test_changed_cpu_source_fails_closed(self):
        with mock.patch("ue_stage2_emitter_sample_curve_packet.sha_file",
                        return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "SAMPLE_CURVE_SOURCE_HASH_CHANGED"):
                verify_source(self.source)


if __name__ == "__main__":
    unittest.main()
