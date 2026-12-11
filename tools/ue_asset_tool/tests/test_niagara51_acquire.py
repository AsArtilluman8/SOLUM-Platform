import gzip
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

from ueassettool.niagara51_acquire import UE50_SOURCE_VERSION, acquire_selected
from ueassettool.niagara51_inventory import (CONTENT_PREFIX, GITDEPS_BLOB,
                                               GITDEPS_RELEASE_ASSET_ID,
                                               GITDEPS_RELEASE_SHA256, UE_COMMIT, UE_REF)


class _Response(io.BytesIO):
    pass


class Niagara51AcquireTests(unittest.TestCase):
    def test_exact_pack_and_blob_verified_before_output(self):
        body = b"UE5.1 module test bytes"
        raw = b"header!!" + body + b"tail"
        pack_hash = hashlib.sha1(raw).hexdigest()
        file_hash = hashlib.sha1(body).hexdigest()
        compressed = gzip.compress(raw)
        metadata = {"source_version": {"tag": UE_REF, "commit": UE_COMMIT,
                                       "gitdeps_manifest_blob": GITDEPS_BLOB},
                    "base_url": "http://cdn.unrealengine.com/dependencies",
                    "selected": [{"path": CONTENT_PREFIX + "Modules/Test.uasset",
                                  "file_sha1": file_hash,
                                  "blob": {"hash": file_hash, "size": len(body),
                                           "pack_hash": pack_hash, "pack_offset": 8},
                                  "pack": {"hash": pack_hash, "size": len(raw),
                                           "compressed_size": len(compressed),
                                           "remote_path": "UnrealEngine-test"}}]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "metadata.json"
            source.write_text(json.dumps(metadata))
            def fetch(url, timeout):
                self.assertTrue(url.startswith("https://cdn.unrealengine.com/dependencies/"))
                return _Response(compressed)
            result = acquire_selected(source, root / "assets", fetch)
            self.assertTrue(result["verified"])
            self.assertEqual(result["downloaded_packs"], 1)
            self.assertEqual((root / "assets/Modules/Test.uasset").read_bytes(), body)
            def no_fetch(url, timeout):
                self.fail("verified local body must not redownload its pack")
            cached_result = acquire_selected(source, root / "assets", no_fetch)
            self.assertEqual(cached_result["downloaded_packs"], 0)
            self.assertEqual(cached_result["assets"][0]["source"], "VERIFIED_LOCAL")
            metadata["source_version"] = {"tag": UE_REF, "commit": UE_COMMIT,
                                           "gitdeps_release_asset_id": GITDEPS_RELEASE_ASSET_ID,
                                           "gitdeps_release_sha256": GITDEPS_RELEASE_SHA256}
            source.write_text(json.dumps(metadata))
            self.assertTrue(acquire_selected(source, root / "release_assets", fetch)["verified"])
            metadata["source_version"] = UE50_SOURCE_VERSION
            source.write_text(json.dumps(metadata))
            self.assertTrue(acquire_selected(source, root / "ue50_assets", fetch)["verified"])
            metadata["source_version"] = {**UE50_SOURCE_VERSION, "commit": "wrong"}
            source.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "WRONG_SOURCE_VERSION"):
                acquire_selected(source, root / "wrong_version", fetch)
            metadata["source_version"] = UE50_SOURCE_VERSION
            metadata["selected"][0]["file_sha1"] = "0" * 40
            source.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "FILE_HASH_MISMATCH"):
                acquire_selected(source, root / "invalid", fetch)
            self.assertFalse((root / "invalid/Modules/Test.uasset").exists())
            def blocked(url, timeout):
                raise HTTPError(url, 403, "Forbidden", {}, None)
            with self.assertRaisesRegex(ValueError, "NIAGARA_ACQUIRE_CDN_HTTP_403"):
                acquire_selected(source, root / "blocked", blocked)
            self.assertFalse((root / "blocked").exists())


if __name__ == "__main__":
    unittest.main()
