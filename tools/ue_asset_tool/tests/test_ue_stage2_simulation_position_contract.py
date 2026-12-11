import copy
import json
import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_simulation_position_contract import (
    GRAPH_HASH, ITEM, VERSION, contract, source_graph, verify_graph_rule)
from ue_stage2_status_ready import derive, publish_version_proof


@unittest.skipUnless(all(os.getenv(name) for name in (
    "SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SWITCH_SOURCE")),
    "exact saved source inputs not selected")
class SimulationPositionSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.graph = source_graph(cls.data, Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"]))
        cls.switch_source = Path(os.environ["SOLUM_STAGE2_UE_SWITCH_SOURCE"])

    def test_exact_static_source_rule(self):
        verify_graph_rule(self.graph, self.switch_source)
        self.assertEqual(self.data["stage2_active_dependency_worklist"]["items"][ITEM]
                         ["source_graph"]["graph_sha256"], GRAPH_HASH)
        for effect in self.data["effects"]:
            for emitter in effect["emitters"]:
                self.assertIn(emitter["simulation_properties"]["bLocalSpace"],
                              ("True", "False"))

    def test_changed_static_switch_binding_fails_closed(self):
        broken = copy.deepcopy(self.graph)
        node = next(node for node in broken["nodes"]
                    if node["class"] == "NiagaraNodeStaticSwitch")
        prop = next(prop for prop in node["native_properties"]["properties"]
                    if prop["name"] == "SwitchTypeData")
        prop["value_ue_text"] = '(SwitchConstant="Engine.Owner.LocalSpace")'
        with self.assertRaisesRegex(ValueError, "SIMULATION_POSITION_OWNER_BINDING_CHANGED"):
            verify_graph_rule(broken, self.switch_source)

    def test_ue51_proof_only_and_progress(self):
        data = copy.deepcopy(self.data)
        publish_version_proof(data, ITEM, VERSION, contract(),
                              ["exact-graph", "exact-switch-source"],
                              ["exact-pins", "negative-binding"], "test-owner")
        result = derive(data)
        self.assertEqual(result["stage2_status_ready_v1"]["proven_effect_links"], 110)
        self.assertEqual(next(proof["ue_rule"] for version, proof in
                              result["stage2_active_dependency_worklist"]["items"][ITEM]
                              ["control"]["version_proofs"].items()
                              if version.startswith("5.0")), "UNASSESSED")


if __name__ == "__main__":
    unittest.main()
