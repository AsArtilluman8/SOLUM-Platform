"""Exact-version seed-property proof and mutation checks."""

import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_seed_identity_contract as seed
from ue_stage2_status_ready import derive


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and os.getenv("SOLUM_STAGE2_SOURCE_CACHE_ROOT"),
                     "saved ledger and pinned UE source not selected")
class SeedIdentityContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = derive(json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text()))
        cls.root = Path(os.environ["SOLUM_STAGE2_SOURCE_CACHE_ROOT"])

    def test_source_and_saved_values(self):
        seed.verify_sources(self.root)
        self.assertEqual(seed.verify_saved(self.data), (28, 172))
        for key in seed.ITEMS:
            self.assertEqual(self.data["stage2_active_dependency_worklist"]["items"][key]
                             ["control"]["version_proofs"]["5.0.0-19505902 ++UE5+Release-5.0"]
                             ["ue_rule"], "UNASSESSED")

    def test_value_mutations_rejected(self):
        effect = next(effect for effect in self.data["effects"] if effect["saved_engine"] == seed.VERSION)
        emitter = next(emitter for emitter in effect["emitters"] if emitter["enabled"])
        props = emitter["simulation_properties"]
        for name, changed in (("RandomSeed", "123"),
                              ("bDeterminism", "True"),
                              ("bGpuAlwaysRunParticleUpdateScript", "True"),
                              ("bRequiresPersistentIDs", "True")):
            previous = props[name]
            try:
                props[name] = changed
                with self.assertRaisesRegex(ValueError, "SEED_SAVED_VALUE_CHANGED"):
                    seed.verify_saved(self.data)
            finally:
                props[name] = previous

    def test_rule_does_not_claim_random_sequence(self):
        for key in seed.ITEMS[:2]:
            self.assertIn("remain separate UNASSESSED", seed.contract(key)["rng"])
        self.assertIn("update after spawn", seed.contract(seed.ITEMS[2])["branch"])
        self.assertIn("dataset can still require IDs", seed.contract(seed.ITEMS[3])["branch"])

    def test_property_groups_bind_all_enabled_emitters_and_source(self):
        seed.verify_property_source(self.root)
        groups = seed.verify_property_groups(self.data)
        self.assertEqual(len(groups), 7)
        self.assertEqual(groups["EMITTER_SIM_PROPERTY::bLocalSpace=True"], 72)
        self.assertEqual(groups["EMITTER_SIM_PROPERTY::bInterpolatedSpawning=False"], 1)
        self.assertEqual(groups["EMITTER_SIM_PROPERTY::SimTarget=GPUComputeSim"], 61)

    def test_property_binding_mutation_is_rejected(self):
        effect = next(e for e in self.data["effects"] if e["saved_engine"] == seed.VERSION)
        emitter = next(m for m in effect["emitters"] if m["enabled"])
        props = emitter["simulation_properties"]
        for name in seed.PROPERTY_GROUPS:
            previous = props[name]
            try:
                props[name] = "INVALID_SAVED_VALUE"
                with self.assertRaisesRegex(ValueError, "EMITTER_PROPERTY_SAVED_BINDING_CHANGED"):
                    seed.verify_property_groups(self.data)
            finally:
                props[name] = previous

    def test_false_properties_do_not_suppress_independent_overrides(self):
        combine = seed.property_contract("EMITTER_SIM_PROPERTY::bCombineEventSpawn=False")
        self.assertIn("console2→true", combine["branch"])
        interpolation = seed.property_contract("EMITTER_SIM_PROPERTY::bInterpolatedSpawning=False")
        self.assertIn("OR usage independently", interpolation["branch"])
        gpu = seed.property_contract("EMITTER_SIM_PROPERTY::SimTarget=GPUComputeSim")
        self.assertIn("system control stays CPU", gpu["outputs"])


if __name__ == "__main__":
    unittest.main()
