import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ueassettool.effect_matrix import _snapshot, build_matrix


class EffectMatrixTests(unittest.TestCase):
    def test_compact_atomic_evidence_keeps_all_values_and_storage_envelope(self):
        from ueassettool.effect_matrix import _atomic
        value={"unicode":"исходник", "rows":[{"id":i,"data":[1,2,3]} for i in range(30)]}
        with TemporaryDirectory() as directory:
            normal=Path(directory)/"normal.json";compact=Path(directory)/"compact.json"
            _atomic(normal,value);_atomic(compact,value,compact=True)
            self.assertEqual(json.loads(normal.read_text()),value)
            self.assertEqual(json.loads(compact.read_text()),value)
            self.assertLess(compact.stat().st_size,normal.stat().st_size)
            self.assertEqual(list(Path(directory).glob('.effect-matrix-*')),[])

    def test_partial_checkpoint_counts_unprocessed_roots_as_pending(self):
        snapshot = _snapshot([{"pack": "Heal", "effect": "FX",
                               "state": "ACTIVE_DEPENDENCIES_EXTRACTED", "calls": []}], 50)
        self.assertEqual(snapshot["processed_effects"], 1)
        self.assertEqual(snapshot["pending_effects"], 49)

    def test_only_active_emitter_and_exact_stages_contribute(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.uasset"
            source.write_bytes(b"fixture")
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({
                "schema": "solum.ue-vfx-effect-catalog/v1", "enumeration_complete": True,
                "pending_class_count": 0, "blocked_count": 0,
                "niagara_systems": [{"pack": "Heal", "object": "FX",
                                     "source_sha256": "source-hash", "source_path": str(source)}]}))
            summary = {"schema": "solum.niagara-translation-summary/v2",
                       "matrix_decoder_fingerprint": "fixture-current",
                       "source": {"sha256": "source-hash", "path": str(source)},
                       "systems": [{"emitters": [
                           {"enabled": True, "emitter": {"object": "FX.Active"}},
                           {"enabled": False, "emitter": {"object": "FX.Inactive"}}]}],
                       "emitters": [{"object": "FX.Active",
                                     **{stage: "FX.Active." + stage for stage in
                                        ("emitter_spawn_script", "emitter_update_script",
                                         "spawn_script", "update_script")}},
                                    {"object": "FX.Inactive"}],
                       "renderers": [{"object": "FX.Active.Sprite",
                                      "class": "NiagaraSpriteRendererProperties"},
                                     {"object": "FX.Inactive.Sprite",
                                      "class": "NiagaraMeshRendererProperties"}],
                       "scripts": [{"object": "FX.Active." + stage, "status": "VERIFIED",
                                    "function_calls": [{"function_script": "/Niagara/Shared",
                                                        "selected_script_version": "v1"}]}
                                   for stage in ("emitter_spawn_script", "emitter_update_script",
                                                 "spawn_script", "update_script")]}
            (root / "fx.niagara.summary.json").write_text(json.dumps(summary))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint",
                       return_value="fixture-current"):
                result = build_matrix(catalog, root, root / "matrix.json")
            self.assertEqual(result["active_dependency_effects"], 1)
            self.assertEqual(result["rows"][0]["active_emitters"], 1)
            self.assertEqual(result["rows"][0]["active_renderers"], 1)
            self.assertEqual(result["rows"][0]["renderer_classes"],
                             {"NiagaraSpriteRendererProperties": 1})
            self.assertEqual(result["shared_renderer_classes"][0]["effect_count"], 1)
            self.assertEqual(result["rows"][0]["source_summary"],
                             str(root / "fx.niagara.summary.json"))
            self.assertEqual(result["rows"][0]["source_summary_sha256"],
                             hashlib.sha256((root / "fx.niagara.summary.json").read_bytes()).hexdigest())
            self.assertEqual(result["rows"][0]["matrix_decoder_fingerprint"], "fixture-current")
            self.assertEqual(result["shared_module_sources"][0]["call_count"], 4)
            self.assertEqual(result["shared_module_sources"][0]["effect_count"], 1)

    def test_complete_stage_pointers_do_not_hide_stale_decoder(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "effect.uasset"
            source.write_bytes(b"fixture")
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({
                "schema": "solum.ue-vfx-effect-catalog/v1", "enumeration_complete": True,
                "pending_class_count": 0, "blocked_count": 0,
                "niagara_systems": [{"pack": "Heal", "object": "FX",
                                     "source_sha256": "hash", "source_path": str(source)}]}))
            stages = ("emitter_spawn_script", "emitter_update_script",
                      "spawn_script", "update_script")
            old = {"schema": "solum.niagara-translation-summary/v2",
                   "matrix_decoder_fingerprint": "old-decoder",
                   "source": {"sha256": "hash", "path": str(source)},
                   "systems": [{"emitters": [{"enabled": True,
                                                "emitter": {"object": "FX.E"}}]}],
                   "emitters": [{"object": "FX.E", **{name: "FX.E." + name
                               for name in stages}}],
                   "renderers": [], "scripts": [{"object": "FX.E." + name,
                       "status": "VERIFIED", "function_calls": []} for name in stages]}
            (root / "old.niagara.summary.json").write_text(json.dumps(old))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint",
                       return_value="new-decoder"), \
                    patch("ueassettool.effect_matrix.subprocess.run") as run:
                result = build_matrix(catalog, root, root / "matrix.json", max_new=0)
            run.assert_not_called()
            self.assertEqual(result["pending_effects"], 1)
            self.assertEqual(result["rows"][0]["reason_codes"],
                             ["SUMMARY_DECODER_FINGERPRINT_STALE"])

    def test_current_cached_summary_wins_over_stale_duplicate(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "effect.uasset"
            source.write_bytes(b"fixture")
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({
                "schema": "solum.ue-vfx-effect-catalog/v1", "enumeration_complete": True,
                "pending_class_count": 0, "blocked_count": 0,
                "niagara_systems": [{"pack": "Heal", "object": "FX",
                                     "source_sha256": "hash", "source_path": str(source)}]}))
            base = {"schema": "solum.niagara-translation-summary/v2",
                    "source": {"sha256": "hash", "path": str(source)},
                    "systems": [{"emitters": [{"enabled": True,
                                                "emitter": {"object": "FX.E"}}]}],
                    "renderers": [], "scripts": []}
            stale = {**base, "emitters": [{"object": "FX.E"}]}
            (root / "old.niagara.summary.json").write_text(json.dumps(stale))
            current = {**base, "matrix_decoder_fingerprint": "current",
                       "emitters": [{"object": "FX.E", **{name: "FX.E." + name
                           for name in ("emitter_spawn_script", "emitter_update_script",
                                        "spawn_script", "update_script")}}],
                       "scripts": [{"object": "FX.E." + name, "status": "VERIFIED",
                                    "function_calls": []} for name in
                                   ("emitter_spawn_script", "emitter_update_script",
                                    "spawn_script", "update_script")]}
            cache = root / "_matrix_cache" / "Heal"
            cache.mkdir(parents=True)
            (cache / "hash.niagara.summary.json").write_text(json.dumps(current))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint", return_value="current"):
                result = build_matrix(catalog, root, root / "matrix.json", max_new=0)
            self.assertEqual(result["active_dependency_effects"], 1)
            self.assertEqual(result["rows"][0]["reason_codes"], [])

    def test_isolated_batch_caches_decode_failure_instead_of_looping(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "effect.uasset"
            source.write_bytes(b"fixture")
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({
                "schema": "solum.ue-vfx-effect-catalog/v1", "enumeration_complete": True,
                "pending_class_count": 0, "blocked_count": 0,
                "niagara_systems": [{"pack": "Heal", "object": "FX",
                                     "source_sha256": "hash", "source_path": str(source)}]}))
            with patch("ueassettool.vfx_pipeline._decoder_fingerprint", return_value="current"), \
                    patch("ueassettool.effect_matrix.subprocess.run") as run:
                run.return_value.returncode = 7
                run.return_value.stderr = "decoder failure"
                first = build_matrix(catalog, root, root / "matrix.json", max_new=-1)
                second = build_matrix(catalog, root, root / "matrix.json", max_new=-1)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(first["rows"][0]["state"], "SUMMARY_DECODE_BLOCKED")
            self.assertEqual(second["rows"][0]["state"], "SUMMARY_DECODE_BLOCKED")


if __name__ == "__main__":
    unittest.main()
