import hashlib
import base64
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("source_cache", Path(__file__).parents[1] / "scripts/ue_source_behavior_cache.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SourceIdentityTests(unittest.TestCase):
    def metadata(self, raw):
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        return subprocess.CompletedProcess([], 0, json.dumps({"type": "file", "size": len(raw), "sha": blob}).encode(), b"")

    def test_exact_bytes_and_commit_are_preserved(self):
        raw, commit = b"source without newline", "a" * 40
        with tempfile.TemporaryDirectory() as directory, patch.object(module.subprocess, "run", side_effect=[self.metadata(raw), subprocess.CompletedProcess([], 0, raw, b"")]) as run:
            module.source_cache(Path(directory), ["Engine/Test.cpp"], commit)
            self.assertEqual((Path(directory) / commit / "Engine/Test.cpp").read_bytes(), raw)
            self.assertTrue(all(commit in call.args[0][-1] for call in run.call_args_list))

    def test_verified_cache_does_not_redownload_body(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / module.UE_COMMIT / "Engine/Test.cpp"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"cached")
            with patch.object(module.subprocess, "run", return_value=self.metadata(b"cached")) as run:
                module.source_cache(Path(directory), ["Engine/Test.cpp"])
                self.assertEqual(run.call_count, 1)

    def test_mismatch_preserves_cache_and_checks_independent_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / module.UE_COMMIT / "Engine/Bad.cpp"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"bad")
            with patch.object(module.subprocess, "run", side_effect=[self.metadata(b"good"), self.metadata(b"next"), subprocess.CompletedProcess([], 0, b"next", b"")]):
                with self.assertRaisesRegex(RuntimeError, "MISSING_FILES:1"):
                    module.source_cache(Path(directory), ["Engine/Bad.cpp", "Engine/Next.cpp"])
            self.assertEqual(target.read_bytes(), b"bad")
            self.assertEqual(target.with_name("Next.cpp").read_bytes(), b"next")

    def test_short_commit_rejected_without_network(self):
        with patch.object(module.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                module.source_cache(Path("unused"), [], "abc")
            run.assert_not_called()

    def test_inline_metadata_blob_needs_no_second_request(self):
        raw=b'authoritative exact source\n'
        meta=json.loads(self.metadata(raw).stdout)
        meta.update(encoding='base64',content=base64.b64encode(raw).decode()+'\n')
        with tempfile.TemporaryDirectory() as directory, patch.object(module.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(meta).encode(),b'')) as run:
            module.source_cache(Path(directory),['Engine/Test.cpp'])
            self.assertEqual(run.call_count,1)
            self.assertEqual((Path(directory)/module.UE_COMMIT/'Engine/Test.cpp').read_bytes(),raw)

    def test_inline_metadata_mismatch_is_not_saved(self):
        meta=json.loads(self.metadata(b'expected').stdout)
        meta.update(encoding='base64',content=base64.b64encode(b'wrong').decode())
        with tempfile.TemporaryDirectory() as directory, patch.object(module.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(meta).encode(),b'')):
            with self.assertRaisesRegex(RuntimeError,'MISSING_FILES:1'):module.source_cache(Path(directory),['Engine/Test.cpp'])
            self.assertFalse((Path(directory)/module.UE_COMMIT/'Engine/Test.cpp').exists())
