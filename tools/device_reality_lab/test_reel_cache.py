"""Cache must invalidate by content, not age, and reject corrupt compiled payloads."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

location=Path(__file__).with_name('reel_compile_cache.py')
if not location.exists():raise AssertionError('VERIFIED_COMPILE_CACHE_NOT_IMPLEMENTED')
spec=importlib.util.spec_from_file_location('reel_cache',location)
cache=importlib.util.module_from_spec(spec);spec.loader.exec_module(cache)

class CacheTests(unittest.TestCase):
    def test_source_content_changes_key(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source';source.write_bytes(b'one')
            before=cache.key_for([source]);source.write_bytes(b'two')
            self.assertNotEqual(before,cache.key_for([source]))
    def test_payload_roundtrip_and_corruption_reject(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);payload=root/'compiled';payload.write_bytes(b'dex payload')
            key=cache.key_for([payload]);cache.store(root/'cache',key,payload)
            self.assertEqual(cache.load(root/'cache',key).read_bytes(),b'dex payload')
            cache.load(root/'cache',key).write_bytes(b'corrupt')
            with self.assertRaises(ValueError):cache.load(root/'cache',key)
    def test_missing_key_is_not_hit(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(cache.load(Path(root),'f'*64))

if __name__=='__main__':unittest.main()
