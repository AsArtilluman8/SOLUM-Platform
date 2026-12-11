import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from ueassettool.effect_catalog import build_catalog


class EffectCatalogTests(unittest.TestCase):
    def test_inspect_all_verifies_every_pack_without_filename_guessing(self):
        with TemporaryDirectory() as temporary:
            base = Path(temporary)
            packs = {name: base / name for name in ("Warrior", "Portal", "Heal")}
            for name, root in packs.items():
                root.mkdir()
                (root / "effect.uasset").write_bytes(name.encode())
            output = base / "catalog.json"

            def verified(path, pack, relative, digest):
                return {"pack": pack, "relative_path": relative,
                        "source_path": str(path), "source_sha256": digest,
                        "state": "PACKAGE_CLASS_VERIFIED", "reason_code": None,
                        "roots": [{"class": "NiagaraSystem", "object": pack + ".effect"}]}

            with mock.patch("ueassettool.effect_catalog.inspect_asset", side_effect=verified) as inspect:
                result = build_catalog(packs, output, inspect_all=True, checkpoint_interval=1)
                self.assertEqual(inspect.call_count, 3)
                self.assertTrue(result["class_verification_complete"])
                self.assertEqual(result["niagara_system_count"], 3)
                build_catalog(packs, output, inspect_all=True, checkpoint_interval=1)
                self.assertEqual(inspect.call_count, 3)

    def test_exact_hash_resume_and_no_filename_based_promotion(self):
        with TemporaryDirectory() as temporary:
            base = Path(temporary)
            packs = {name: base / name for name in ("Warrior", "Portal", "Heal")}
            for root in packs.values():
                root.mkdir()
            source = packs["Portal"] / "LooksLikeSystem.uasset"
            source.write_bytes(b"first")
            output = base / "catalog.json"
            def blocked(path, pack, relative, digest):
                return {"pack": pack, "relative_path": relative,
                        "source_path": str(path), "source_sha256": digest,
                        "state": "BLOCKED", "reason_code": "PACKAGE_CLASS_READ_FAILED"}
            with mock.patch("ueassettool.effect_catalog.inspect_asset", side_effect=blocked) as inspect:
                first = build_catalog(packs, output, inspect_paths=[source], checkpoint_interval=1)
                self.assertEqual(first["niagara_system_count"], 0)
                self.assertEqual(inspect.call_count, 1)
                build_catalog(packs, output, inspect_paths=[source], checkpoint_interval=1)
                self.assertEqual(inspect.call_count, 1)
                source.write_bytes(b"changed")
                build_catalog(packs, output, inspect_paths=[source], checkpoint_interval=1)
                self.assertEqual(inspect.call_count, 2)
            self.assertEqual(json.loads(output.read_text())["total_packages"], 1)


if __name__ == "__main__":
    unittest.main()
