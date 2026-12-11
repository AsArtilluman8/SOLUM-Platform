import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from .vfx_graph_warm_preview import WarmNativePreview


class WarmPreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.file=Path(self.temp.name)/'control_access.json'
        self.file.write_text(json.dumps(dict(schema='solum.vfx.control-access/v1',port=12345,key='a'*64)))
        self.client=WarmNativePreview(self.file)
        self.client._attached=True  # Transport lease mocked except in dedicated attach test.
        self.document='canonical document';self.image=b'\x89PNG\r\n\x1a\nfixture'

    def reply(self,revision=1,**overrides):
        return dict(status='NATIVE_FRAME',revision=revision,session=self.client._session,
                    document_sha256=hashlib.sha256(self.document.encode()).hexdigest(),
                    frame=4,age_seconds=.14,image_sha256=hashlib.sha256(self.image).hexdigest(),
                    image_base64=base64.b64encode(self.image).decode(),**overrides)

    def test_exact_identity_and_no_redundant_render(self):
        with patch.object(self.client,'_request',return_value=self.reply()) as request:
            self.client.synchronize(self.document,1);self.client.synchronize(self.document,1)
            self.assertEqual(request.call_count,1)
            self.assertEqual(self.client.image(self.document,'FRONT'),self.image)
            self.assertFalse(self.client.describe(self.document)['live'])
            self.assertEqual(self.client.describe('changed')['status'],'STALE_NATIVE_FRAME')

    def test_wrong_revision_hash_or_image_is_never_displayed(self):
        for key,value in [('revision',0),('revision',True),('session','0'*32),('document_sha256','0'*64),('image_sha256','0'*64),('age_seconds',float('nan'))]:
            response=self.reply();response[key]=value
            with patch.object(self.client,'_request',return_value=response):
                with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.synchronize(self.document,1)
            with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.image(self.document,'FRONT')

    def test_reject_keeps_previous_frame_but_never_labels_it_as_new(self):
        with patch.object(self.client,'_request',return_value=self.reply()):self.client.synchronize(self.document,1)
        with patch.object(self.client,'_request',return_value=dict(status='REJECTED',REASON_CODE='CANDIDATE_INVALID')):
            with self.assertRaisesRegex(ValueError,'CANDIDATE_INVALID'):self.client.synchronize('new',2)
        self.assertEqual(self.client.image(self.document,'FRONT'),self.image)
        with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.image('new','FRONT')

    def test_step_requires_current_identity_and_advancing_frame(self):
        with patch.object(self.client,'_request',return_value=self.reply()):self.client.synchronize(self.document,1)
        response=self.reply();response.update(frame=5,age_seconds=.175)
        with patch.object(self.client,'_request',return_value=response):self.client.control(self.document,1,'step')
        with patch.object(self.client,'_request',return_value=response):
            with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.control(self.document,1,'step')
        with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.control('stale',2,'step')

    def test_private_channel_config_is_bounded(self):
        self.file.write_text(json.dumps(dict(schema='solum.vfx.control-access/v1',port=0,key='bad')))
        with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):WarmNativePreview(self.file)

    def test_native_metadata_is_forwarded_not_invented(self):
        response=self.reply(native_gpu_stage_executed=True,native_gpu_stages=2,native_gpu_accepted_stages=2,
            native_gpu_min_accepted_sequence=4,preview_world_time_seconds=.14,
            preview_clock_profile='ISOLATED_TEST_WORLD',backend_actual='VULKAN',
            compiled_artifact_sha256='b'*64,native_library_sha256='c'*64)
        with patch.object(self.client,'_request',return_value=response):self.client.synchronize(self.document,1)
        described=self.client.describe(self.document)
        self.assertEqual(described['native_execution']['native_gpu_accepted_stages'],2)
        self.assertEqual(described['preview_world_time_seconds'],.14)
        self.assertEqual(described['backend_actual'],'VULKAN')
        self.assertEqual(described['quality'],'NOT_ACCEPTED')

    def test_missing_native_evidence_is_unavailable_not_pass(self):
        with patch.object(self.client,'_request',return_value=self.reply()):self.client.synchronize(self.document,1)
        described=self.client.describe(self.document)
        self.assertEqual(described['native_execution']['native_gpu_stage_executed'],'UNAVAILABLE')
        self.assertEqual(described['backend_actual'],'UNAVAILABLE')
        self.assertEqual(described['compiled_artifact_sha256'],'UNAVAILABLE')

    def test_exclusive_attach_and_release(self):
        self.client._attached=False
        with patch.object(self.client,'_request',return_value=dict(status='REJECTED',REASON_CODE='CONTROL_OWNER_BUSY')):
            with self.assertRaisesRegex(ValueError,'OWNER_ATTACH_REJECTED'):self.client.synchronize(self.document,1)
        self.assertFalse(self.client._attached)
        with patch.object(self.client,'_request',side_effect=[dict(status='ATTACHED',session=self.client._session),self.reply()]):
            self.client.synchronize(self.document,1)
        with patch.object(self.client,'_request',return_value=dict(status='DETACHED')):self.client.close()
        self.assertFalse(self.client._attached)
        with self.assertRaisesRegex(ValueError,'WARM_PREVIEW_'):self.client.image(self.document,'FRONT')


if __name__=='__main__':unittest.main()
