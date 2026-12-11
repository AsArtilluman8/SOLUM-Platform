import copy
import json
import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_emitter_change_state_contract import (
    GRAPH_HASH, ITEM, VERSION, contract, source_graph, verify_enum_source,
    verify_graph_rule, verify_vectors)
from ue_stage2_status_ready import derive, publish_version_proof


@unittest.skipUnless(all(os.getenv(name) for name in (
    "SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_TYPES")),
    "exact saved source inputs not selected")
class EmitterChangeStateSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.graph = source_graph(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]))
        cls.ue_types = Path(os.environ["SOLUM_STAGE2_UE_TYPES"])

    def test_exact_source_graph_enum_and_vectors(self):
        verify_graph_rule(self.graph)
        verify_enum_source(self.ue_types)
        self.assertEqual(verify_vectors(), 6)
        self.assertEqual(self.data["stage2_active_dependency_worklist"]["items"][ITEM]
                         ["source_graph"]["graph_sha256"], GRAPH_HASH)

    def test_changed_precedence_pin_fails_closed(self):
        broken = copy.deepcopy(self.graph)
        pin = next(pin for node in broken["nodes"] for pin in node.get("pins", [])
                   if pin["key"] == "13:1")
        pin["linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "EMITTER_CHANGE_STATE_PIN_CHANGED:13:1"):
            verify_graph_rule(broken)

    def test_ue51_only_proof_does_not_promote_ue50_effects(self):
        data = copy.deepcopy(self.data)
        proof_id = publish_version_proof(
            data, ITEM, VERSION, contract(), ["source-graph-hash", "UE-types-hash"],
            ["exact-pin-test", "reference-vectors"], "test-owner")
        result = derive(data)
        self.assertEqual(result["stage2_status_ready_v1"]["proven_effect_links"], 28)
        self.assertTrue(proof_id.startswith("S2V-"))
        row = result["stage2_active_dependency_worklist"]["items"][ITEM]
        self.assertEqual(next(proof["ue_rule"] for version, proof in
                              row["control"]["version_proofs"].items()
                              if version.startswith("5.0")), "UNASSESSED")


if __name__ == "__main__":
    unittest.main()
