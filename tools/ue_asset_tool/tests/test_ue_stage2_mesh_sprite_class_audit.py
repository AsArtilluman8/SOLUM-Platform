"""Pinned saved-input owner audit, read-only and fail-closed."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_mesh_sprite_class_audit as subject


@unittest.skipUnless(os.environ.get("SOLUM_STAGE2_LEDGER") and os.environ.get("SOLUM_STAGE2_UE_SOURCE"), "saved inputs required")
class SavedInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.cache = Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.roots = cls.refs = None
        if os.environ.get("SOLUM_STAGE2_EDITOR_ARCHIVE"):
            archive = Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"])
            cls.roots, cls.refs = subject.load_raw_roots(cls.data, archive, archive.with_name("index.json"))

    def changed_first_renderer(self, **values):
        # Copy only the affected effect/emitter/renderer chain, not the large ledger.
        data = dict(self.data, effects=list(self.data["effects"]))
        for i, effect in enumerate(data["effects"]):
            if effect["saved_engine"] != subject.VERSION:
                continue
            for j, emitter in enumerate(effect["emitters"]):
                for k, renderer in enumerate(emitter["renderers"]):
                    if (emitter["enabled"] and renderer["class"].endswith(subject.CLASSES[0])
                            and renderer["source_properties"].get("bIsEnabled") == "True"):
                        effect = dict(effect, emitters=list(effect["emitters"]))
                        emitter = dict(emitter, renderers=list(emitter["renderers"]))
                        renderer = dict(renderer, source_properties=dict(renderer["source_properties"]))
                        renderer["source_properties"].update(values)
                        emitter["renderers"][k] = renderer
                        effect["emitters"][j] = emitter
                        data["effects"][i] = effect
                        return data
        self.fail("missing mesh fixture")

    def test_saved_scope_and_no_credit(self):
        before = json.dumps(self.data, sort_keys=True)
        report = subject.audit(self.data, self.cache)
        self.assertEqual(report["proof_credit"], 0)
        self.assertEqual(json.dumps(self.data, sort_keys=True), before)
        counts = []
        for bundle in report["bundles"].values():
            counts.append(len({c["effect"] for c in bundle["selected_consumers"]}))
            self.assertGreater(len(bundle["required_proven_properties"]), 40)
            self.assertTrue(bundle["unclosed_boundaries"])
        self.assertEqual(counts, [27, 17])

    def test_engine_commit(self):
        changed = dict(self.data, stage2_native_source_batch=dict(
            self.data["stage2_native_source_batch"], ue_commit="0" * 40))
        with self.assertRaisesRegex(ValueError, "COMMIT_CHANGED"):
            subject.audit(changed, self.cache)

    def test_source_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / subject.SOURCE_DIR
            path.mkdir(parents=True)
            (path / "NiagaraRenderer.cpp").write_text("not pinned source")
            with self.assertRaisesRegex(ValueError, "SOURCE_HASH_CHANGED"):
                subject.verify_sources(Path(temp))

    def test_unassessed_source_mode(self):
        with self.assertRaisesRegex(ValueError, "UNASSESSED_SOURCE_MODE"):
            subject.select_consumers(self.changed_first_renderer(SourceMode="Emitter"), subject.CLASSES[0])

    def test_unknown_property(self):
        with self.assertRaisesRegex(ValueError, "PROPERTY_REQUIREMENT_MISSING"):
            subject.select_consumers(self.changed_first_renderer(UnknownNewBinding="bad"), subject.CLASSES[0])

    def test_missing_property_proof(self):
        key = "RENDERER_PROPERTY::/Script/Niagara." + subject.CLASSES[0] + "::SourceMode"
        row = copy.deepcopy(self.data["stage2_active_dependency_worklist"]["items"][key])
        row["control"]["version_proofs"][subject.VERSION]["check"] = "NOT_RUN"
        items = dict(self.data["stage2_active_dependency_worklist"]["items"], **{key: row})
        data = dict(self.data, stage2_active_dependency_worklist=dict(
            self.data["stage2_active_dependency_worklist"], items=items))
        with self.assertRaisesRegex(ValueError, "PROPERTY_NOT_PROVEN"):
            subject.select_consumers(data, subject.CLASSES[0])

    def test_expected_scope_missing(self):
        data = dict(self.data, effects=[e for e in self.data["effects"] if e["saved_engine"] != subject.VERSION])
        with self.assertRaisesRegex(ValueError, "ACTIVE_SCOPE_JOIN_CHANGED"):
            subject.select_consumers(data, subject.CLASSES[0])

    def test_raw_join_and_candidate_no_disk_write(self):
        if self.roots is None:
            self.skipTest("exact archive not selected")
        subject.join_raw(self.data, self.roots)
        # Only class controls are mutable; all unrelated worklist rows remain shared/read-only.
        items = dict(self.data["stage2_active_dependency_worklist"]["items"])
        for cls in subject.CLASSES:
            key = "RENDERER_CLASS::/Script/Niagara." + cls
            items[key] = copy.deepcopy(items[key])
        data = dict(self.data, stage2_active_dependency_worklist=dict(
            self.data["stage2_active_dependency_worklist"], items=items))
        subject.build_proof(data, self.cache, self.roots, self.refs)
        for cls in subject.CLASSES:
            key = "RENDERER_CLASS::/Script/Niagara." + cls
            self.assertTrue(subject.version_rule_proven(items[key]["control"]["version_proofs"][subject.VERSION]))
            self.assertIsNot(items[key], self.data["stage2_active_dependency_worklist"]["items"][key])

    def test_raw_current_value_not_artistic_override(self):
        if self.roots is None:
            self.skipTest("exact archive not selected")
        with self.assertRaisesRegex(ValueError, "RAW_CURRENT_PROPERTY_CHANGED"):
            subject.join_raw(self.changed_first_renderer(SortMode="InventedSort"), self.roots)

    def test_raw_required_before_candidate(self):
        with self.assertRaisesRegex(ValueError, "RAW_PROOF_REQUIRED"):
            subject.build_proof(self.data, self.cache, None, [])


if __name__ == "__main__":
    unittest.main()
