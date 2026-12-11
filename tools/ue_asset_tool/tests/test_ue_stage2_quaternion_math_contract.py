"""Small exact-source tests for a shared two-function quaternion batch."""

import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_quaternion_math_contract import (
    AXIS_ANGLE, INVERT, MULTIPLY, read_graphs, verify_axis_angle, verify_invert,
    verify_multiply)


@unittest.skipUnless(all(os.getenv(name) for name in (
    "SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_GRAPH_ARCHIVE", "SOLUM_UE_OP_SOURCE",
    "SOLUM_UE_TRANSLATOR_SOURCE")), "saved source package not selected")
class QuaternionMathContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.graphs = read_graphs(cls.data, Path(os.environ["SOLUM_STAGE2_GRAPH_ARCHIVE"]))
        cls.op_source = Path(os.environ["SOLUM_UE_OP_SOURCE"])
        cls.translator_source = Path(os.environ["SOLUM_UE_TRANSLATOR_SOURCE"])

    def test_two_exact_graphs(self):
        verify_invert(self.graphs[INVERT], self.op_source)
        verify_multiply(self.graphs[MULTIPLY], self.translator_source)
        verify_axis_angle(self.graphs[AXIS_ANGLE], self.op_source, self.translator_source)

    def test_invert_w_sign_mutation_rejected(self):
        graph = copy.deepcopy(self.graphs[INVERT])
        next(pin for pin in graph["nodes"][3]["pins"] if pin["name"] == "W")["default_value"] = "1.000000"
        with self.assertRaisesRegex(ValueError, "QUATERNION_PIN_CHANGED"):
            verify_invert(graph, self.op_source)

    def test_multiply_operand_order_mutation_rejected(self):
        graph = copy.deepcopy(self.graphs[MULTIPLY])
        props = graph["nodes"][3]["native_properties"]["properties"]
        code = next(row for row in props if row["name"] == "CustomHlsl")
        code["value_ue_text"] = code["value_ue_text"].replace("Quat1.wwww * Quat2", "Quat2.wwww * Quat1")
        with self.assertRaisesRegex(ValueError, "MULTIPLY_QUATERNION_INLINE_HASH_CHANGED"):
            verify_multiply(graph, self.translator_source)

    def test_axis_angle_half_angle_mutation_rejected(self):
        graph = copy.deepcopy(self.graphs[AXIS_ANGLE])
        next(pin for pin in graph["nodes"][3]["pins"] if pin["name"] == "B")["default_value"] = "1"
        with self.assertRaisesRegex(ValueError, "QUATERNION_PIN_CHANGED"):
            verify_axis_angle(graph, self.op_source, self.translator_source)


if __name__ == "__main__":
    unittest.main()
