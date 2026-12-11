"""Snapshot identity guards with synthetic evidence, NOT native execution proof."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from .vfx_graph_preview import NativeSnapshotPreview


def sha(raw):return hashlib.sha256(raw).hexdigest()


def fixture(root):
    images={};outputs={}
    for view in ('FRONT','SIDE','BACK'):
        file=view+'.png';raw=b'FAKE_TEST_IMAGE_'+view.encode();(root/file).write_bytes(raw)
        images[view]=dict(file=file,sha256=sha(raw));outputs[file]=sha(raw)
    raw=b'{"synthetic_proof":true}';(root/'project_gpu_receipt.json').write_bytes(raw)
    run=dict(status='STUDIO_SPATIAL_REVIEW_CAPTURED',gpu_executed=True,proof_sha256=sha(raw),captures_sha256=outputs)
    raw=json.dumps(run).encode();(root/'run_receipt.json').write_bytes(raw)
    proof=dict(schema='solum.vfx.graph-native-proof/v1',status='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN',
        restore_changed_pixels=0,gpu_run_receipt_sha256=sha(raw),examples=[dict(id='synthetic',
            document_sha256=sha(b'native_document'),status='GRAPH_NATIVE_SNAPSHOT_EXECUTION_PROVEN',images=images)])
    file=root/'graph_execution_receipt.json';file.write_text(json.dumps(proof));return file


class PreviewTests(unittest.TestCase):
    def test_exact_native_identity_and_semantic_edit_stales_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);preview=NativeSnapshotPreview(fixture(root))
            self.assertEqual(preview.describe('native_document')['status'],'NATIVE_SNAPSHOT_MATCH')
            self.assertEqual(preview.image('native_document','FRONT'),b'FAKE_TEST_IMAGE_FRONT')
            self.assertEqual(preview.describe('different_document')['status'],'STALE_NO_MATCHING_NATIVE_CAPTURE')
            with self.assertRaisesRegex(ValueError,'NO_MATCHING_NATIVE_FRAME'):preview.image('different_document','FRONT')
            with self.assertRaises(ValueError):preview.image('native_document','../FRONT')
            self.assertEqual(preview.describe('native_document')['live'],False)
    def test_changed_frame_or_receipt_cannot_be_displayed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);preview=NativeSnapshotPreview(fixture(root))
            (root/'FRONT.png').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'CAPTURE_CHANGED'):preview.image('native_document','FRONT')
            (root/'run_receipt.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'EVIDENCE_CHANGED'):preview.describe('native_document')
    def test_missing_restore_or_path_escape_reject_at_admission(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);file=fixture(root);proof=json.loads(file.read_text());proof['restore_changed_pixels']=1
            file.write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'NATIVE_PROOF_REQUIRED'):NativeSnapshotPreview(file)
            file=fixture(root);proof=json.loads(file.read_text());proof['examples'][0]['images']['FRONT']['file']='../outside.png'
            file.write_text(json.dumps(proof))
            with self.assertRaisesRegex(ValueError,'PATH_ESCAPE'):NativeSnapshotPreview(file)


if __name__=='__main__':unittest.main()
