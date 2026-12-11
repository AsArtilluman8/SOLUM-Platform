"""Synthetic transport/item failures are not a UE or visual certificate."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import collect_recorded_catalog_resources as collector


class Response(io.BytesIO):
    def __init__(self, data, status=200, content_range=''):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Range': content_range}


def proof(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


class CatalogueResourceCollectionTests(unittest.TestCase):
    def test_verified_archive_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'resources.tar.gz'
            data = b'archive'; target.write_bytes(data)
            with patch.object(collector.urllib.request, 'urlopen') as network:
                result = collector.download_archive('mock', proof(data), target)
                network.assert_not_called()
            self.assertTrue(result['reused'])

    def test_partial_download_survives_then_range_resumes(self):
        data = b'abcdefghij'
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'resources.tar.gz'
            with patch.object(collector.urllib.request, 'urlopen', return_value=Response(data[:4])):
                with self.assertRaisesRegex(ValueError, 'INTERRUPTED_PARTIAL_RETAINED'):
                    collector.download_archive('https://mock', proof(data), target)
            self.assertEqual(target.with_suffix('.gz.part').read_bytes(), data[:4])
            with patch.object(collector.urllib.request, 'urlopen', return_value=Response(data[4:], 206, 'bytes 4-9/10')) as network:
                result = collector.download_archive('https://mock', proof(data), target)
            self.assertEqual(network.call_args.args[0].get_header('Range'), 'bytes=4-')
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(result['resumed_bytes'], 4)
            self.assertEqual(result['downloaded_bytes'], 6)

    def test_server_ignoring_range_compares_prefix_does_not_duplicate(self):
        data = b'abcdefghij'
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'resources.tar.gz'
            target.with_suffix('.gz.part').write_bytes(data[:4])
            collector.save(target.with_suffix('.gz.download.json'), proof(data))
            with patch.object(collector.urllib.request, 'urlopen', return_value=Response(data)):
                collector.download_archive('https://mock', proof(data), target)
            self.assertEqual(target.read_bytes(), data)

    def test_wrong_range_prefix_or_final_hash_never_admitted(self):
        for status, payload, content_range in [(206, b'efghij', 'bytes 0-5/10'), (200, b'wrongbytes', '')]:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / 'resources.tar.gz'
                target.with_suffix('.gz.part').write_bytes(b'abcd')
                collector.save(target.with_suffix('.gz.download.json'), proof(b'abcdefghij'))
                with patch.object(collector.urllib.request, 'urlopen', return_value=Response(payload, status, content_range)):
                    with self.assertRaises(ValueError):
                        collector.download_archive('https://mock', proof(b'abcdefghij'), target)
                self.assertFalse(target.exists())
                self.assertEqual(target.with_suffix('.gz.part').read_bytes(), b'abcd')
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'resources.tar.gz'
            with patch.object(collector.urllib.request, 'urlopen', return_value=Response(b'wrong')):
                with self.assertRaisesRegex(ValueError, 'HASH_MISMATCH'):
                    collector.download_archive('https://mock', proof(b'right'), target)
            self.assertFalse(target.exists())

    def test_partial_without_identity_and_over_budget_are_rejected_before_network(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'resources.tar.gz'
            target.with_suffix('.gz.part').write_bytes(b'a')
            with patch.object(collector.urllib.request, 'urlopen') as network:
                with self.assertRaisesRegex(ValueError, 'UNOWNED_PARTIAL'):
                    collector.download_archive('mock', proof(b'abc'), target)
                with self.assertRaisesRegex(ValueError, 'BUDGET'):
                    collector.download_archive('mock', dict(bytes=collector.ARCHIVE_LIMIT + 1, sha256='0' * 64), target)
                network.assert_not_called()

    def fixture(self, root, bad_mesh=False, missing_mesh=False, unsafe=False, source_error=False):
        asset = '/Game/Test.Test'; mesh = '/Game/M.M'; folder = '1' * 32
        header = dict(system=asset, engine_version='exact UE', particles_simulated=False,
                      status='SOURCE_RENDERER_HEADER_EXPORTED_NOT_OLD_CAPTURE_CERTIFICATE')
        hraw = json.dumps(header).encode(); mraw = b'{"mesh":"source"}'
        hname = 'headers/' + folder + '.json'
        mname = 'meshes/' + hashlib.sha256(mesh.encode()).hexdigest()[:32] + '.json'
        index = dict(schema='SOLUM_UE51_CATALOG_RESOURCE_SUPPLEMENT_V1', engine_version='exact UE',
            input_archive_sha256='input', particles_recaptured=False, old_capture_context_certified=False,
            original_assets_resaved=False, headers=[dict(asset=asset, file=hname, sha256=proof(hraw)['sha256'])],
            meshes=[dict(object=mesh, file=mname, sha256='0'*64 if bad_mesh else proof(mraw)['sha256'])], functions=[])
        stage = dict(counts=dict(headers_exported=1, meshes_exported=1, functions_exported=0),
                     errors=[dict(reason='source failure')] if source_error else [])
        submission = dict(headers=1, mesh_ids=[mesh], function_paths=['/Engine/Functions/Test'])
        request = dict(native_header_roots=[dict(asset=asset, folder=folder)])
        execution = dict(editor_version='exact UE', input_archive_sha256='input')
        files = {'catalog_resource_index.json': json.dumps(index).encode(), 'stage2_index.json': json.dumps(stage).encode(),
                 hname: hraw}
        if not missing_mesh: files[mname] = mraw
        if unsafe: files['../escape.json'] = b'{}'
        archive = root / 'resources.tar.gz'
        with tarfile.open(archive, 'w:gz') as target:
            for name, raw in files.items():
                member = tarfile.TarInfo('stage2/' + name); member.size = len(raw)
                target.addfile(member, io.BytesIO(raw))
        return archive, root / 'retained', submission, request, execution, stage

    def test_complete_verified_metadata_never_certifies_capture_context(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self.fixture(Path(directory)); args[1].mkdir()
            result = collector.extract_resources(*args)
            self.assertEqual(len(result['files']), 4)
            self.assertEqual(result['status'], 'COLLECTED_SOURCE_RESOURCES_NOT_SOLUM_PARITY')
            self.assertFalse(result['old_capture_context_certified'])
            second = collector.extract_resources(*args)
            self.assertEqual(second['files'], result['files'])

    def test_item_failure_keeps_independent_headers_and_durable_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self.fixture(Path(directory), bad_mesh=True); args[1].mkdir()
            result = collector.extract_resources(*args)
            self.assertEqual(result['status'], 'PARTIAL_ITEM_ERRORS')
            self.assertEqual(len(result['files']), 3)
            self.assertEqual(result['errors'][0]['REASON_CODE'], 'CATALOG_RESOURCE_ITEM_SOURCE_HASH_MISMATCH')
            self.assertTrue((args[1] / 'headers' / ('1'*32 + '.json')).exists())
            self.assertEqual(json.loads((args[1]/'catalog_resource_collection_receipt.json').read_text())['files'], result['files'])

    def test_missing_and_unsafe_members_are_all_reported_without_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); args = self.fixture(root, missing_mesh=True, unsafe=True); args[1].mkdir()
            result = collector.extract_resources(*args)
            self.assertEqual({e['REASON_CODE'] for e in result['errors']},
                             {'CATALOG_RESOURCE_PATH_UNSAFE', 'CATALOG_RESOURCE_DECLARED_MEMBER_MISSING'})
            self.assertFalse((root/'escape.json').exists())
            self.assertEqual(len(result['files']), 3)

    def test_source_partial_does_not_discard_successes_or_become_global_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self.fixture(Path(directory), source_error=True); args[1].mkdir()
            result = collector.extract_resources(*args)
            self.assertEqual(result['status'], 'PARTIAL_ITEM_ERRORS')
            self.assertEqual(len(result['files']), 4)
            self.assertEqual(result['source_item_errors'], [dict(reason='source failure')])

    def test_reflected_header_simulation_claim_is_rejected(self):
        index = dict(schema='SOLUM_UE51_CATALOG_RESOURCE_SUPPLEMENT_V1', particles_recaptured=False,
                     old_capture_context_certified=True, original_assets_resaved=False)
        with self.assertRaisesRegex(ValueError, 'SCOPE_INVALID'):
            collector.allowed_resources(index, {}, {})


if __name__ == '__main__':
    unittest.main()
