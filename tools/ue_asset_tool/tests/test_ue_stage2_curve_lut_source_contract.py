"""Versioned source contracts must not become runtime or float-bit claims."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_curve_default_store as binding
import ue_stage2_curve_lut_source_contract as subject


class CurveLutSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_UE_SOURCE",
                 "SOLUM_STAGE2_DI_ARCHIVE", "SOLUM_STAGE2_COMPILED_ARCHIVE")
        if not all(os.environ.get(name) for name in names):
            raise unittest.SkipTest("Pinned source and archive inputs required")
        ledger, cls.root, di, compiled = (Path(os.environ[name]) for name in names)
        cls.data = json.loads(ledger.read_bytes())
        cls.report = binding.build(cls.data, cls.root, binding.load_di_rows(cls.data, di),
                                   binding.load_programs(cls.data, compiled))

    def test_six_rules_are_source_only_and_consumers_are_distinct(self):
        result = subject.build(copy.deepcopy(self.data), self.root, self.report)
        self.assertGreaterEqual(result["stage2_status_ready_v1"]["proven_effect_links"], 4318)
        for klass in binding.CURVES:
            records = [row for row in self.report["records"] if row["class"] == klass]
            for external in (False, True):
                rule = subject.rule(klass, records, external)
                self.assertEqual(rule["execution"], "NOT_TESTED")
                self.assertEqual(rule["proof_scope"], "PARAMETRIC_SOURCE_DEFAULT_LUT_NOT_RUNTIME_PARITY")
                self.assertEqual(len(rule["saved_consumers"]),
                                 sum(bool(row["retained_vm_calls"]) for row in records) if external else len(records))
                self.assertIn("rounded decimal", rule["typed_external_inputs"])
                self.assertIn("macro0 reads StaticInputFloat", rule["resource_binding"])

    def test_missing_consumer_rejected(self):
        report = copy.deepcopy(self.report)
        effect = report["records"][0]["effect"]
        report["records"] = [row for row in report["records"] if row["effect"] != effect]
        with self.assertRaisesRegex(ValueError, "CONSUMER_SCOPE_CHANGED"):
            subject.build(copy.deepcopy(self.data), self.root, report)

    def test_unproven_binding_rejected(self):
        report = dict(self.report, status="UNKNOWN")
        with self.assertRaisesRegex(ValueError, "BINDING_NOT_PROVEN"):
            subject.build(copy.deepcopy(self.data), self.root, report)

    def test_missing_pinned_source_rejected(self):
        with self.assertRaises((OSError, ValueError)):
            subject.verify_source(self.root / "missing")


if __name__ == "__main__":
    unittest.main()
