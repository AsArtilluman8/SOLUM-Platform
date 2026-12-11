import json
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_particle_initialize_contract import summarize_calls


PARTICLE = "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"
INIT = "/Niagara/Modules/Spawn/Initialization/InitializeParticle.InitializeParticle"
INIT_V2 = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"


def selected(choices):
    return {str(index): {"parameter": parameter, "choice": choice}
            for index, (parameter, choice) in enumerate(choices)}


def call(path, version, choices):
    return {"script_path": path, "selected_version": version,
            "source_selection": {"status": "STATIC_PRUNED_POSSIBLE_REQUIREMENTS_NOT_COMPILED_CULLING",
                                 "static_choices": selected(choices), "missing": []}}


class ParticleInitializeContractTests(unittest.TestCase):
    def test_selected_branches_stay_versioned_and_consumer_specific(self):
        effect = {"asset_path": "/Game/Test.Test", "pack": "TEST", "stages": [
            {"module_calls": [
                call(PARTICLE, "AE768863410258ABBB1ACA98A10435B9",
                     [("Kill Particles When Lifetime Has Elapsed", "true")]),
                call(INIT, "00000000000000000000000000000000", []),
                call(INIT_V2, "00000000000000000000000000000000",
                     [("Lifetime Mode", "Random"), ("Color Mode", "Direct Set"),
                      ("Position Mode", "Simulation Position")]),
            ]}]}
        result = summarize_calls([effect])
        self.assertEqual(result["counts"]["particle_state_calls"], 1)
        self.assertEqual(result["counts"]["initialize_legacy_calls"], 1)
        self.assertEqual(result["counts"]["initialize_v2_calls"], 1)
        self.assertEqual(result["particle_state_kill_choice_counts"], {"true": 1})
        self.assertEqual(result["initialize_v2_choice_counts"]["Lifetime Mode"], {"Random": 1})
        self.assertEqual(result["per_effect"]["/Game/Test.Test"]["initialize_v2"], 1)

    def test_missing_kill_choice_fails_closed(self):
        effect = {"asset_path": "/Game/Test.Test", "pack": "TEST", "stages": [
            {"module_calls": [call(PARTICLE, "AE768863410258ABBB1ACA98A10435B9", [])]}]}
        with self.assertRaisesRegex(ValueError, "PARTICLE_STATE_KILL_BRANCH_UNRESOLVED"):
            summarize_calls([effect])

    def test_saved_all_50_selected_calls(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/"
                    "three_pack_source_behavior_requirements.json")
        if not path.is_file():
            self.skipTest("exact saved UE Stage2 evidence unavailable")
        data = json.loads(path.read_text())
        result = summarize_calls(data["effects"])
        self.assertEqual(result["effects_total"], 50)
        self.assertEqual(result["counts"]["particle_state_calls"], 371)
        self.assertEqual(result["counts"]["initialize_legacy_calls"], 75)
        self.assertEqual(result["counts"]["initialize_v2_calls"], 350)
        self.assertEqual(result["particle_state_kill_choice_counts"],
                         {"false": 24, "true": 347})
        self.assertEqual(result["initialize_v2_choice_counts"]["Lifetime Mode"],
                         {"Direct Set": 136, "Random": 214})


if __name__ == "__main__":
    unittest.main()
