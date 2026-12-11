"""Selected parent proof guards; saved fixture never changes."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_initialize_parent_contract as subject


class InitializeParentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_INITIALIZE_GRAPH", "SOLUM_STAGE2_UE_SOURCE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned evidence environment required")
        cls.path, graph_path, cls.source = (Path(os.environ[name]) for name in names)
        cls.raw = cls.path.read_bytes()
        cls.data = json.loads(cls.raw)
        cls.graph = json.loads(graph_path.read_bytes())
        cls.packet = subject.build(cls.data, cls.graph, cls.source)

    def fixture(self):
        effect = next(effect for effect in self.data["effects"] if effect["saved_engine"] == subject.VERSION)
        data = dict(self.data, effects=[copy.deepcopy(effect)])
        return data

    def call(self, data):
        return next(call for stage in data["effects"][0]["stages"] for call in stage["module_calls"]
                    if call["script_path"] == subject.absence.SCRIPT)

    def test_saved_selected_scope(self):
        self.assertEqual(self.packet["status"], "SOURCE_CONTRACT_PASS", self.packet["rejected_contexts"][:2])
        self.assertEqual(len(self.packet["records"]), 28)
        self.assertEqual(sum(row["call_count"] for row in self.packet["records"]), 172)
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_rule_preserves_default_rng_passthrough_and_ieee_expression(self):
        self.assertEqual(self.packet["default_associations"]["Module.Material Random"][1], ["38:7"])
        self.assertIn("typedFloatZero", self.packet["rule"]["space"])
        self.assertIn("Mass Unset writes1", self.packet["rule"]["side_effects"])
        self.assertIn("preserve map", self.packet["rule"]["side_effects"])

    def test_linked_selector_and_missing_child_reject(self):
        data = self.fixture()
        call = self.call(data)
        pin = next(pin for pin in call["pin_inputs"] if pin["name"] == "Color Mode")
        pin["links"] = ["unknown:0"]
        packet = subject.build(data, self.graph, self.source)
        self.assertEqual(packet["status"], "WIP_UNCREDITED")
        self.assertEqual(packet["records"], [])
        call = self.call(self.fixture())
        call["source_selection"]["calls"].append({"guid": "unknown", "dependency": {"script_path": "/unknown", "selected_version": "unknown"}})
        with self.assertRaisesRegex(ValueError, "CHILD_IDENTITY"):
            subject.child_proofs(self.data, call)

    def test_graph_mutation_rejects(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"][131]["pins"][1]["default_value"] = "1"
        with self.assertRaisesRegex(ValueError, "GRAPH_CHANGED"):
            subject.build(self.data, graph, self.source)


if __name__ == "__main__":
    unittest.main()
