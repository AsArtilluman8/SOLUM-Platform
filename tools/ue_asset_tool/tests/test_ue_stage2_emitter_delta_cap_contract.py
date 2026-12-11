"""Bounded source and saved-input checks for the UE5.1.1 system delta cap."""

import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_emitter_delta_cap_contract as cap
from ue_stage2_status_ready import derive


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and os.getenv("SOLUM_UE51_SYSTEM_CPP"),
                     "saved ledger/source not selected")
class DeltaCapContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.system = Path(os.environ["SOLUM_UE51_SYSTEM_CPP"]).read_bytes()
        cls.simulation = cap.fetch_source(cap.SIMULATION_CPP)

    def test_exact_sources_and_all_enabled_emitters(self):
        cap.verify_source(self.system, self.simulation)
        affected, enabled = cap.verify_saved_inputs(self.ledger)
        self.assertEqual((len(affected), enabled), (28, 172))

    def test_negative_changed_ue_source_and_saved_value(self):
        changed = self.simulation.replace(b"!System->HasFixedTickDelta()",
                                          b"System->HasFixedTickDelta()", 1)
        with patch.object(cap, "SIMULATION_CPP_SHA256", cap.sha256(changed)):
            with self.assertRaisesRegex(ValueError, "DELTA_CAP_SIMULATION_RULE_CHANGED"):
                cap.verify_source(self.system, changed)
        broken = copy.deepcopy(self.ledger)
        effect = next(e for e in broken["effects"] if e["saved_engine"] == cap.VERSION)
        emitter = next(e for e in effect["emitters"] if e["enabled"])
        emitter["simulation_properties"]["MaxDeltaTimePerTick"] = "0.250000"
        with self.assertRaisesRegex(ValueError, "DELTA_CAP_ENABLED_EMITTER_VALUE_CHANGED"):
            cap.verify_saved_inputs(broken)

    def test_reference_vectors_and_versioned_credit(self):
        self.assertEqual(cap.reference_delta(0.25, 0.125), 0.125)
        self.assertEqual(cap.reference_delta(-0.02, 0.125), 0.0)
        self.assertEqual(cap.reference_delta(0.25, 0.125, fixed_delta=0.02), 0.02)
        self.assertEqual(cap.reference_delta(0.25, None), 0.25)
        self.assertEqual(self.ledger["stage2_status_ready_v1"]["proven_effect_links"], 110)
        for key in cap.ITEMS:
            row = self.ledger["stage2_active_dependency_worklist"]["items"][key]
            self.assertEqual(row["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"]["ue_rule"],
                             "UNASSESSED")


if __name__ == "__main__":
    unittest.main()
