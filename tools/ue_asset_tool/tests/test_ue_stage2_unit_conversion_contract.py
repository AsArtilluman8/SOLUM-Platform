import copy
import json
import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_unit_conversion_contract import (
    GRAPH_HASH, ITEM, VERSION, contract, source_graph, verify_graph_rule)
from ue_stage2_status_ready import derive, publish_version_proof


@unittest.skipUnless(all(os.getenv(name) for name in (
    "SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_OP_SOURCE")),
    "exact saved source inputs not selected")
class UnitConversionSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.graph = source_graph(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]))
        cls.op_source = Path(os.environ["SOLUM_STAGE2_UE_OP_SOURCE"])

    def test_exact_cm_m_source(self):
        verify_graph_rule(self.graph, self.op_source)
        self.assertEqual(self.data["stage2_active_dependency_worklist"]["items"][ITEM]
                         ["source_graph"]["graph_sha256"], GRAPH_HASH)
        self.assertEqual(123.0 * .01, 1.23)
        self.assertEqual(1.23 * 100.0, 123.0)

    def test_changed_unit_constant_fails_closed(self):
        broken = copy.deepcopy(self.graph)
        pin = next(pin for node in broken["nodes"] for pin in node.get("pins", [])
                   if pin["key"] == "1:1")
        pin["default_value"] = "0.020000"
        with self.assertRaisesRegex(ValueError, "UNIT_CONVERSION_PIN_CHANGED:1:1"):
            verify_graph_rule(broken, self.op_source)

    def test_ue51_proof_only_and_progress(self):
        data = copy.deepcopy(self.data)
        publish_version_proof(data, ITEM, VERSION, contract(),
                              ["exact-graph", "exact-op-source"],
                              ["exact-pins", "negative-constant"], "test-owner")
        result = derive(data)
        self.assertEqual(result["stage2_status_ready_v1"]["proven_effect_links"], 82)
        self.assertEqual(next(proof["ue_rule"] for version, proof in
                              result["stage2_active_dependency_worklist"]["items"][ITEM]
                              ["control"]["version_proofs"].items()
                              if version.startswith("5.0")), "UNASSESSED")


if __name__ == "__main__":
    unittest.main()
