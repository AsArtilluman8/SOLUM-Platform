import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

MODULE = Path(__file__).resolve().parents[3] / 'tools/device_reality_lab/package_recorded_vfx_overlay.py'
spec = importlib.util.spec_from_file_location('recorded_overlay', MODULE)
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)


class RecordedCaptureOverlayTests(unittest.TestCase):
    def test_owner_closure_follows_child_bindings_and_rejects_cycles(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);binding,_,document,_=self.fixture(root)
            child=binding.parent/'component_0000.binding.json';binding.rename(child)
            binding.write_text(json.dumps(dict(owner_instances=[dict(binding_asset='env/test/component_0000.binding.json')])))
            # Owner links deliberately restricted to the actual import namespace.
            with self.assertRaisesRegex(ValueError,'CHILD_BINDING_PATH_INVALID'):
                overlay.resource_closure(root,binding)
            target=root/'assets/env/p63/vfx/imported_layer';target.mkdir(parents=True)
            new_child=target/child.name;child.rename(new_child)
            binding.write_text(json.dumps(dict(owner_instances=[dict(binding_asset='env/p63/vfx/imported_layer/'+child.name)])))
            members=overlay.resource_closure(root,binding)
            self.assertEqual(len(members),3)
            new_child.write_text(json.dumps(dict(owner_instances=[dict(binding_asset='env/p63/vfx/imported_layer/'+child.name)])))
            with self.assertRaisesRegex(ValueError,'CHILD_BINDING_CYCLE'):
                overlay.resource_closure(root,binding)

    def fixture(self, root):
        assets = root / 'assets/env/test'
        assets.mkdir(parents=True)
        resource = assets / 'packet.svrp'
        resource.write_bytes(b'original-source-packet')
        ref = dict(asset_path='env/test/packet.svrp', byte_length=resource.stat().st_size,
                   sha256=hashlib.sha256(resource.read_bytes()).hexdigest())
        binding = assets / 'binding.json'
        document = dict(recorded_source=dict(source=dict(asset_path='/Game/Source.Source'), packet=ref),
                        layers=[dict(program=ref)], component_tracks=[dict(packet=ref)])
        binding.write_text(json.dumps(document))
        return binding, resource, document, ref

    def test_complete_recursive_closure_deduplicates_and_excludes_unrelated_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); binding, _, _, _ = self.fixture(root)
            (binding.parent / 'unrelated.png').write_bytes(b'not-selected')
            destination = root / 'overlay.zip'
            result = overlay.package(root, binding, destination)
            self.assertEqual(result['member_count'], 2)
            with zipfile.ZipFile(destination) as archive:
                self.assertEqual(set(archive.namelist()),
                                 {'assets/env/test/binding.json', 'assets/env/test/packet.svrp'})

    def test_hash_and_length_fail_closed_before_any_zip_write(self):
        for key, value in [('sha256', '0' * 64), ('byte_length', 999)]:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); binding, _, document, ref = self.fixture(root)
                ref[key] = value; binding.write_text(json.dumps(document))
                destination = root / 'overlay.zip'
                with self.assertRaises(ValueError): overlay.package(root, binding, destination)
                self.assertFalse(destination.exists())

    def test_path_traversal_missing_identity_and_conflicts_are_rejected(self):
        for mutation in ('traversal', 'missing', 'conflict'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); binding, _, document, ref = self.fixture(root)
                if mutation == 'traversal': ref['asset_path'] = 'env/../../secret'
                elif mutation == 'missing': del ref['sha256']
                else: document['other'] = dict(ref, sha256='0' * 64)
                binding.write_text(json.dumps(document))
                with self.assertRaises(ValueError): overlay.resource_closure(root, binding)

    def test_symlink_escape_is_not_packaged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); binding, resource, _, _ = self.fixture(root)
            outside = root / 'outside'; resource.rename(outside); resource.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, 'SYMLINK_ESCAPE'):
                overlay.resource_closure(root, binding)

    def test_duplicate_archive_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); binding, _, _, _ = self.fixture(root)
            destination = root / 'overlay.zip'
            overlay.package(root, binding, destination)
            with self.assertRaisesRegex(ValueError, 'DUPLICATE_ZIP_MEMBER'):
                overlay.package(root, binding, destination)


if __name__ == '__main__': unittest.main()
