import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[3];SCRIPTS=ROOT/'tools/ue_asset_tool/scripts'
sys.path.insert(0,str(SCRIPTS))
spec=importlib.util.spec_from_file_location('capture_collect',SCRIPTS/'collect_ue_runtime_capture.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class ResourceCollectionTests(unittest.TestCase):
    def prepare(self,root,mutated=False,bad_binary=False):
        folder='a'*32;child=root/'runtime_capture'/folder;child.mkdir(parents=True)
        payload=b'original-package-bytes';sha=hashlib.sha256(payload).hexdigest()
        rows=[dict(files=[dict(path='NiagaraContent/a.uasset',bytes=len(payload),sha256='0'*64 if bad_binary else sha)])]
        (child/'selected_resource_index.json').write_text(json.dumps(dict(rows=rows)))
        (root/'runtime_capture/stage2_index.json').write_text(json.dumps(dict(roots=[dict(folder=folder)],engine_version='5.1.1')))
        archive=root/'runtime_capture_all50.tar.gz'
        with tarfile.open(archive,'w:gz') as stream:
            item=tarfile.TarInfo('stage2/'+folder+'/NiagaraContent/a.uasset');item.size=len(payload)
            stream.addfile(item,io.BytesIO(payload))
        (root/'stage2_execution_receipt.json').write_text(json.dumps(dict(schema='SOLUM_STAGE2_EXECUTION_RECEIPT_V1',
            editor_exit=0,input_files_unchanged=not mutated,original_assets_resaved=False,editor_version='5.1.1',
            output_files={'runtime_capture_all50.tar.gz':dict(bytes=archive.stat().st_size,sha256=hashlib.sha256(archive.read_bytes()).hexdigest())})))
        return child/'NiagaraContent/a.uasset'

    def test_archive_prefix_and_reuse_remain_fresh_capture_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);target=self.prepare(root)
            result=module.collect_capture_resource_subset('solum-test',root)
            self.assertEqual(target.read_bytes(),b'original-package-bytes')
            self.assertTrue(result['particles_recaptured']);self.assertFalse(result['old_capture_context_certified'])
            self.assertEqual(module.collect_capture_resource_subset('solum-test',root)['files'],result['files'])

    def test_mutated_inputs_reject_before_extract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);target=self.prepare(root,mutated=True)
            with self.assertRaisesRegex(ValueError,'EXECUTION_AUTHORITY'):module.collect_capture_resource_subset('solum-test',root)
            self.assertFalse(target.exists())

    def test_binary_identity_reject_before_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);target=self.prepare(root,bad_binary=True)
            with self.assertRaisesRegex(ValueError,'BINARY_HASH'):module.collect_capture_resource_subset('solum-test',root)
            self.assertFalse(target.exists())


if __name__=='__main__':unittest.main()
