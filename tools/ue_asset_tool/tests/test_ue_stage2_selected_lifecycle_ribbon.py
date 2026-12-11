"""Saved all-50 compiled SpawnRate binding; no runtime-parity claim."""

import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_selected_lifecycle_ribbon import (
    analyze, compiled_systems, file_sha256, graph_to_compiled_omissions,
    post_compile_graph_reachability)


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and
                     os.getenv("SOLUM_STAGE2_SUPPLEMENT_ARCHIVE"),
                     "saved ledger and compiled supplement not selected")
class SelectedLifecycleRibbonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        archive = Path(os.environ["SOLUM_STAGE2_SUPPLEMENT_ARCHIVE"])
        if file_sha256(archive) != cls.data["stage2_editor_supplement"]["archive_sha256"]:
            raise ValueError("TEST_COMPILED_ARCHIVE_HASH_CHANGED")
        cls.systems = compiled_systems(archive)

    def test_compiled_spawn_rate_batch(self):
        packet = analyze(self.data, self.systems)["spawn_rate_compiled"]
        counts = packet["counts"]
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("compiled:")), 130)
        self.assertEqual(sum(v for k, v in counts.items()
                             if k.startswith("not_in_system_update_hlsl:")), 61)
        self.assertEqual(counts["selected:5.1.1-23901901 ++UE5+Release-5.1"], 21)
        self.assertEqual(counts["compiled:5.1.1-23901901 ++UE5+Release-5.1"], 21)
        omitted = packet["omitted_selected_owner_classification"]
        for key in ("enabled:True", "simulation:CPUSim", "has_particle_spawn:True",
                    "has_renderer:True", "node_enabled:True", "stored_rate_positive:True"):
            self.assertEqual(omitted[key], 61)
        self.assertEqual(packet["status"], "COMPILED_CALL_AND_OUTPUT_BOUND_NOT_FULL_UE_BEHAVIOR")

    def test_compiled_emitter_state_batch(self):
        packet = analyze(self.data, self.systems)["emitter_state_compiled"]
        counts = packet["counts"]
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("compiled:")), 371)
        self.assertEqual(counts["life:Self"], 366)
        self.assertEqual(counts["life:System"], 5)
        self.assertEqual(len(packet["per_effect"]), 50)
        self.assertEqual(packet["status"], "COMPILED_BRANCH_AND_CALL_BOUND_NOT_FULL_UE_BEHAVIOR")

    def test_compiled_spawn_burst_batch(self):
        packet = analyze(self.data, self.systems)["spawn_burst_compiled"]
        counts = packet["counts"]
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("selected:")), 281)
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("compiled_called_and_bound:")), 221)
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("selected_not_compiled:")), 60)
        self.assertEqual(len(packet["per_effect"]), 50)

    def test_stale_compiled_identity_rejected(self):
        packet = analyze(self.data, self.systems)["spawn_rate_compiled"]
        asset = packet["per_effect"][0]["effect"]
        row = next(row for row in self.systems[asset]["after"]
                   if row["usage"] == "SystemUpdateScript")
        previous = row["source_synchronized"]
        try:
            row["source_synchronized"] = False
            with self.assertRaisesRegex(ValueError, "SPAWN_RATE_COMPILED_IDENTITY_CHANGED"):
                analyze(self.data, self.systems)
        finally:
            row["source_synchronized"] = previous

    @unittest.skipUnless(os.getenv("SOLUM_STAGE2_GRAPH_ARCHIVE"),
                         "saved graph archive not selected")
    def test_all_selected_spawn_nodes_reach_emitter_update_output(self):
        packet = graph_to_compiled_omissions(
            self.data, analyze(self.data, self.systems),
            Path(os.environ["SOLUM_STAGE2_GRAPH_ARCHIVE"]))
        self.assertEqual(packet["selected_output_reachable"], 472)
        self.assertEqual(packet["selected_enabled"], 472)
        counts = packet["counts"]
        self.assertEqual(counts["RATE:COMPILED"], 130)
        self.assertEqual(counts["RATE:ABSENT_IN_COMPILED_HLSL"], 61)
        self.assertEqual(counts["BURST:COMPILED"], 221)
        self.assertEqual(counts["BURST:ABSENT_IN_COMPILED_HLSL"], 60)
        self.assertEqual(packet["status"],
                         "OUTPUT_REACHABILITY_PROVEN_COMPILER_OMISSION_CAUSE_UNASSESSED")

    def test_post_compile_graph_pins_still_reach_output(self):
        packet = post_compile_graph_reachability(
            self.data, Path(os.environ["SOLUM_STAGE2_SUPPLEMENT_ARCHIVE"]))
        self.assertEqual(packet["counts"],
                         {"script_graphs": 366, "selected_call_reachable": 472})


if __name__ == "__main__":
    unittest.main()
