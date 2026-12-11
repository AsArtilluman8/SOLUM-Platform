import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ue_stage2_native_source_batch import UE_COMMIT, enrich, verify_cached_source


SOURCE_ROOT = (Path("/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source")
               / UE_COMMIT)


class NativeSourceBatchTests(unittest.TestCase):
    @unittest.skipUnless(SOURCE_ROOT.is_dir(), "exact cached UE source unavailable")
    def test_source_anchors_include_ordered_second_spawn_loop(self):
        rules = verify_cached_source(SOURCE_ROOT)
        cpu = rules["CPU_EXISTING_UPDATE_BEFORE_REGULAR_AND_EVENT_SPAWN"]
        self.assertLess(cpu[0]["line"], cpu[1]["line"])
        self.assertLess(cpu[1]["line"], cpu[2]["line"])
        self.assertGreater(cpu[1]["line"], 1600)
        self.assertEqual(len(rules), 8)

    def test_effect_scope_mismatch_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "STAGE2_WORKLIST_SCOPE_CHANGED"):
            enrich({"stage2_active_dependency_worklist":
                    {"effect_roots": ["/Game/One"], "status": "PARITY"},
                    "effects": []}, {})


if __name__ == "__main__":
    unittest.main()
