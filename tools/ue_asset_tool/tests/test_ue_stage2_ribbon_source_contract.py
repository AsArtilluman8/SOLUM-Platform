"""Current Ribbon post-load semantics, exact source/raw joins and negatives."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_ribbon_source_contract as subject


class FormulaTests(unittest.TestCase):
    def test_current_locked_segment_length(self):
        self.assertEqual(subject.uv_locked_segment_reference(2, 8), .25)
        with self.assertRaises(ZeroDivisionError):
            subject.uv_locked_segment_reference(0, 0)

    def test_v_override_literal_not_repaired_lerp(self):
        self.assertEqual(subject.v_range_reference(.25, 0, 1), 1.25)
        self.assertNotEqual(subject.v_range_reference(.25, .2, .8), .2 + .25 * (.8 - .2))

    def test_migration_current_is_not_deprecated_reset(self):
        current = dict(distribution="ScaledUsingRibbonSegmentLength", leading="Locked", trailing="Locked", tiling_length=100)
        self.assertEqual(subject.uv_migration_reference(current, False, 0, (7, 8), (4, 5)), current)
        with self.assertRaisesRegex(ValueError, "CUSTOM_VERSION_CONDITION_REQUIRED"):
            subject.uv_migration_reference(current, None, 0, (0, 0), (1, 1))

    def test_upgrade_zero_distance_retains_current_tiling_length(self):
        result = subject.uv_migration_reference(dict(tiling_length=100), True, 0, (2, 3), (4, 5))
        self.assertEqual(result, dict(tiling_length=100, distribution="ScaledUniformly", leading="SmoothTransition", trailing="SmoothTransition", offset=(2, 3), scale=(4, 5)))

    def test_upgrade_nonzero_distance(self):
        result = subject.uv_migration_reference({}, True, 25, (0, 0), (1, 1))
        self.assertEqual(result["distribution"], "TiledOverRibbonLength")
        self.assertEqual(result["tiling_length"], 25)
        self.assertEqual(result["leading"], "Locked")


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_UE_SOURCE", "SOLUM_STAGE2_EDITOR_ARCHIVE")
@unittest.skipUnless(all(os.environ.get(k) for k in ENV), "exact source/archive inputs required")
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.cache = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        archive = Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"])
        cls.roots, cls.refs = subject.owner.load_raw_roots(cls.data, archive, archive.with_name("index.json"))

    def candidate(self):
        data = dict(self.data)
        worklist = dict(data["stage2_active_dependency_worklist"])
        worklist["items"] = dict(worklist["items"])
        keys = ["RENDERER_CLASS::" + subject.CLS] + ["RENDERER_PROPERTY::" + subject.CLS + "::" + p for p in subject.PROPERTIES]
        for key in keys:
            worklist["items"][key] = copy.deepcopy(worklist["items"][key])
        data["stage2_active_dependency_worklist"] = worklist
        return data

    def test_source_raw_current_join_all41(self):
        data = self.candidate()
        result = subject.build_proof(data, self.cache, self.roots, self.refs)
        self.assertEqual(result["requirements"], 41)
        for key in result["keys"]:
            proof = data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][subject.VERSION]
            self.assertTrue(subject.owner.version_rule_proven(proof))
            for version, other in data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"].items():
                if version != subject.VERSION:
                    self.assertEqual(other, self.data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][version])

    def test_exact_commit_negative(self):
        data = self.candidate()
        data["stage2_native_source_batch"] = dict(data["stage2_native_source_batch"], ue_commit="0" * 40)
        with self.assertRaisesRegex(ValueError, "PINNED_INPUT_REQUIRED"):
            subject.build_proof(data, self.cache, self.roots, self.refs)

    def test_raw_join_missing(self):
        with self.assertRaisesRegex(ValueError, "PINNED_INPUT_REQUIRED"):
            subject.build_proof(self.data, self.cache, {}, [])

    def test_native_source_hash_negative(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / subject.BASE
            path.mkdir(parents=True)
            (path / "NiagaraRendererRibbons.cpp").write_text("wrong")
            with self.assertRaisesRegex(ValueError, "SOURCE_HASH_CHANGED"):
                subject.verify_sources(Path(name))

    def test_deprecated_not_runtime_settings(self):
        text = subject.PROPERTIES["UV0TilingDistance"]
        self.assertIn("customVersion<RibbonRendererUVRefactor", text)
        self.assertIn("NOT read", subject.PROPERTIES["UV0AgeOffsetMode"])
        self.assertIn("Locked", subject.PROPERTIES["UV0Settings"])

    def test_raw_shape_not_constructor_default(self):
        effect, _, _, supplements = subject.selected_consumer(self.data, self.roots)
        self.assertEqual(supplements["Shape"], "Tube")
        self.assertEqual(supplements["TubeSubdivisions"], "3")
        path = effect["asset_path"]
        doc = self.roots[path]
        changed = dict(doc, emitters=[dict(e, renderers=[dict(r, properties=[
            dict(p, value_ue_text="Plane") if p["name"] == "Shape" else p
            for p in r["properties"]]) for r in e["renderers"]]) for e in doc["emitters"]])
        roots = dict(self.roots, **{path: changed})
        with self.assertRaisesRegex(ValueError, "UNASSESSED_SHAPE_OR_MOTION_BRANCH"):
            subject.selected_consumer(self.data, roots)


if __name__ == "__main__":
    unittest.main()
