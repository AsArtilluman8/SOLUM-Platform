"""Exact source and negative-mutation checks for two shared update modules."""

import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_simple_update_contract import (
    COLOR, SCALE, read_source_graphs, read_compiled_pin_ids,
    verify_color, verify_scale)


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_GRAPH_ARCHIVE",
       "SOLUM_STAGE2_SUPPLEMENT", "SOLUM_UE_OP_SOURCE",
       "SOLUM_UE_GET_SOURCE", "SOLUM_UE_TRANSLATOR_SOURCE")


@unittest.skipUnless(all(os.getenv(name) for name in ENV), "saved source package not selected")
class SimpleUpdateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.graphs = read_source_graphs(data, Path(os.environ["SOLUM_STAGE2_GRAPH_ARCHIVE"]))
        cls.selected = read_compiled_pin_ids(data, Path(os.environ["SOLUM_STAGE2_SUPPLEMENT"]))
        cls.op = Path(os.environ["SOLUM_UE_OP_SOURCE"])
        cls.get = Path(os.environ["SOLUM_UE_GET_SOURCE"])
        cls.translator = Path(os.environ["SOLUM_UE_TRANSLATOR_SOURCE"])

    def test_exact_update_graphs(self):
        verify_scale(self.graphs[SCALE], self.selected[SCALE], self.op, self.get)
        verify_color(self.graphs[COLOR], self.selected[COLOR], self.op, self.get,
                     self.translator)

    def test_scale_factor_path_mutation_rejected(self):
        graph = copy.deepcopy(self.graphs[SCALE])
        next(pin for pin in graph["nodes"][7]["pins"] if pin["key"] == "7:2")[
            "linked_pin_keys"] = ["3:3"]
        with self.assertRaisesRegex(ValueError, "UPDATE_PIN_CHANGED"):
            verify_scale(graph, self.selected[SCALE], self.op, self.get)

    def test_color_alpha_path_mutation_rejected(self):
        graph = copy.deepcopy(self.graphs[COLOR])
        next(pin for pin in graph["nodes"][2]["pins"] if pin["key"] == "2:6")[
            "linked_pin_keys"] = []
        with self.assertRaisesRegex(ValueError, "UPDATE_PIN_CHANGED"):
            verify_color(graph, self.selected[COLOR], self.op, self.get,
                         self.translator)


if __name__ == "__main__":
    unittest.main()
