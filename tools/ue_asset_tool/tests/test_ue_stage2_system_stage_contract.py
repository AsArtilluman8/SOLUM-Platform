"""Source and saved-binding checks for the two UE5.1.1 system VM stages."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_system_stage_contract as stages
from ue_stage2_status_ready import derive


class SystemStageSourceAcquisitionTests(unittest.TestCase):
    def test_offline_failure_has_causal_reason(self):
        class Result:
            returncode = 1
            stderr = "check your internet connection\n"
        with patch.object(stages.subprocess, "run", return_value=Result()):
            with self.assertRaisesRegex(ValueError,
                                        "SYSTEM_STAGE_GH_SOURCE_ACQUISITION_FAILED:exit=1:check your internet connection"):
                stages.fetch_source()

    def test_corrupt_cache_fails_closed_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            cached = Path(directory) / "NiagaraSystemSimulation.cpp"
            cached.write_bytes(b"not pinned source")
            with patch.object(stages.subprocess, "run") as network:
                with self.assertRaisesRegex(ValueError, "SYSTEM_STAGE_CACHED_SOURCE_HASH_CHANGED"):
                    stages.fetch_source(cached)
                network.assert_not_called()


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and
                     os.getenv("SOLUM_STAGE2_SYSTEM_SIM_SOURCE_CACHE"),
                     "saved ledger and pinned local UE source not selected")
class SystemStageContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.source = stages.fetch_source(Path(os.environ["SOLUM_STAGE2_SYSTEM_SIM_SOURCE_CACHE"]))

    def test_exact_source_and_saved_bindings(self):
        stages.verify_source(self.source)
        self.assertEqual(stages.verify_saved_inputs(self.ledger), 28)
        for usage in stages.USAGES:
            self.assertEqual(self.ledger["stage2_active_dependency_worklist"]["items"]
                             ["STAGE_USAGE::" + usage]["control"]["version_proofs"]
                             ["5.0.0-19505902 ++UE5+Release-5.0"]["ue_rule"], "UNASSESSED")

    def test_negative_stage_order_and_runtime_override(self):
        changed = self.source.replace(b"SpawnSystemInstances(Context);",
                                      b"SpawnOtherInstances(Context);", 1)
        with patch.object(stages, "SOURCE_SHA256", stages.hashlib.sha256(changed).hexdigest()):
            with self.assertRaisesRegex(ValueError, "SYSTEM_STAGE_SOURCE_ORDER_CHANGED"):
                stages.verify_source(changed)
        self.assertIn("iff runtime UpdateOnSpawn CVar", stages.contract("SystemUpdateScript")["branch"])

    def test_negative_saved_compiled_binding(self):
        effect = next(effect for effect in self.ledger["effects"]
                      if effect["saved_engine"] == stages.VERSION)
        stage = next(stage for stage in effect["stages"] if stage["usage"] == "SystemSpawnScript")
        compiled = stage["current_compiled_source"]
        prior = compiled["source_synchronized"]
        try:
            compiled["source_synchronized"] = False
            with self.assertRaisesRegex(ValueError, "SYSTEM_STAGE_COMPILED_BINDING_CHANGED"):
                stages.verify_saved_inputs(self.ledger)
        finally:
            compiled["source_synchronized"] = prior


if __name__ == "__main__":
    unittest.main()
