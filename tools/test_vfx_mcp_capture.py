"""Control/metadata tests. Fake preview proves transport,NEVER actual GPU art."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent/'mcp_server'))
import solum_mcp_server as server
import vfx_tools
from vfx_catalog import catalogue


class Preview:
    def __init__(self):
        from PIL import Image
        import io
        b=io.BytesIO();Image.new('RGB',(16,16),(20,60,100)).save(b,format='PNG')
        self.raw=b.getvalue();self.steps=0;self.calls=[];self.backend='VULKAN'
        self._frame=dict(native_gpu_stage_executed=True,backend_actual=self.backend,
            compiled_artifact_sha256='a'*64,native_library_sha256='b'*64)
    def synchronize(self,document,revision):pass
    def control(self,document,revision,action):
        self.calls.append(action);self.steps=0 if action=='restart'else self.steps+1
        self._frame['backend_actual']=self.backend
    def describe(self,document):return dict(age_seconds=.07+.035*self.steps,backend_actual=self.backend)
    def image(self,document,view):return self.raw
    def close(self):pass


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.api=vfx_tools.VfxTools();self.owner=Mock()
        self.owner.request.return_value=dict(status='PASS',document='schema\nlayer.0.stageProgramme\tderived\n',document_revision=2)
        self.preview=Preview();self.api.sessions['test']=dict(owner=self.owner,project=self.root,preview=self.preview)
        self.env=patch.dict(os.environ,{'SOLUM_VFX_PREVIEW_ACCESS':'launcher-test-only'});self.env.start()
    def tearDown(self):self.api.close();self.env.stop();self.tmp.cleanup()
    def capture(self,**kw):return self.api.invoke('vfx.capture',dict(session_id='test',expected_revision=2,steps=[0,2,4],**kw))
    def test_one_export_ordered_replay_hashes_sheet_and_actual_age(self):
        r=self.capture()
        self.assertEqual(r['status'],'NATIVE_GPU_CAPTURE_COMPLETE')
        self.assertEqual(self.preview.calls,['restart']+['step']*4)
        self.assertEqual([x['step_after_restart']for x in r['frames']],[0,2,4])
        self.assertAlmostEqual(r['baseline_age_seconds'],.07) # Not invented0.
        self.assertEqual(self.owner.request.call_count,1)
        self.assertTrue(Path(r['receipt']).is_file())
        self.assertEqual(hashlib.sha256(Path(r['sheet']['image']).read_bytes()).hexdigest(),r['sheet']['image_sha256'])
        self.assertEqual(r['art_verdict'],'NOT_REVIEWED')
    def test_invalid_budget_order_and_bool_steps_reject_before_owner(self):
        for steps in ([],[2,1],[1,1],[True],[115],list(range(9))):
            with self.assertRaisesRegex(ValueError,'VFX_CAPTURE_SORTED'):
                self.api.invoke('vfx.capture',dict(session_id='test',expected_revision=2,steps=steps))
        self.owner.request.assert_not_called()
    def test_stale_revision_no_control(self):
        with self.assertRaisesRegex(ValueError,'DOCUMENT_REVISION_CONFLICT'):
            self.api.invoke('vfx.capture',dict(session_id='test',expected_revision=1,steps=[0]))
        self.assertFalse(self.preview.calls)
    def test_initial_gpu_readiness_delay_is_bounded_and_reported(self):
        original=self.preview.control
        def control(document,revision,action):
            original(document,revision,action)
            self.preview._frame['native_gpu_stage_executed']=self.preview.steps>=2
        self.preview.control=control
        r=self.capture(sheet=False)
        self.assertEqual(r['readiness_advances_before_baseline'],2)
        self.assertEqual(r['initial_readiness_frames_unavailable'],2)
        self.assertAlmostEqual(r['baseline_age_seconds'],.14)
        self.assertEqual(self.preview.calls,['restart']+['step']*6)
    def test_no_unbounded_readiness_retry_or_completion_on_missing_gpu(self):
        self.preview._frame['native_gpu_stage_executed']=False
        with self.assertRaisesRegex(ValueError,'GPU_EXECUTION_UNPROVEN'):self.capture()
        self.assertEqual(len(self.preview.calls),13)
        r=json.loads(next(self.root.glob('.captures/*/receipt.json')).read_text())
        self.assertEqual(r['status'],'INCOMPLETE');self.assertFalse(r['frames'])
    def test_backend_rejection_persists_incomplete_without_fake_sheet(self):
        self.preview.backend='OPENGL'
        with self.assertRaisesRegex(ValueError,'VULKAN_BACKEND'):
            self.capture()
        receipts=list(self.root.glob('.captures/*/receipt.json'));self.assertEqual(len(receipts),1)
        r=json.loads(receipts[0].read_text());self.assertEqual(r['status'],'INCOMPLETE')
        self.assertNotIn('sheet',r);self.assertEqual(r['frames'],[])
        self.assertEqual(r['OWNER'],'VFX_MCP_CAPTURE')
    def test_symlink_capture_root_rejected(self):
        target=self.root/'other';target.mkdir();(self.root/'.captures').symlink_to(target,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'OUTPUT_SYMLINK'):self.capture()
    def test_sheet_disabled_does_not_composite(self):
        r=self.capture(sheet=False);self.assertNotIn('sheet',r)


class CatalogueTests(unittest.TestCase):
    def test_complete_allowlist_and_truthful_enums(self):
        c=catalogue(vfx_tools.EDIT);self.assertEqual({r['op']for r in c['commands']},vfx_tools.EDIT)
        self.assertNotIn('MESH',c['enums']['Space']);self.assertIn('MESH',c['enums']['RendererType'])
        self.assertEqual(len(c['source_files']),2)
    def test_discovery_shapes_and_stateless_catalog(self):
        listed=server.tool_list_payload()['tools'];by={r['name']:r for r in listed}
        self.assertTrue({'vfx.capture','vfx.catalog'}<=set(by))
        ops=by['vfx.edit']['inputSchema']['properties']['operation']['oneOf']
        row=next(x for x in ops if x['properties']['op']['const']=='layer.space')
        self.assertEqual(row['required'],['op','id','space']);self.assertNotIn('MESH',row['properties']['space']['enum'])
        r=server.call_tool('vfx.catalog',dict(dry_run=False));self.assertTrue(r['ok'],r)
    def test_dry_run_explicitly_not_executed_or_semantically_validated(self):
        r=server.call_tool('vfx.capture',dict(session_id='absent',expected_revision=1,steps=[0]))
        self.assertTrue(r['ok']);self.assertFalse(r['executed'])
        self.assertEqual(r['result']['validation_scope'],'ENVELOPE_ONLY_NOT_CANONICAL_OPERATION')
    def test_missing_catalogue_does_not_kill_other_tool_discovery(self):
        with patch('vfx_catalog.catalogue',side_effect=ValueError('TEST_SOURCE_DRIFT')):
            tools=server.tool_list_payload()['tools']
        schema=next(t for t in tools if t['name']=='vfx.edit')['inputSchema']['properties']['operation']
        self.assertNotIn('oneOf',schema);self.assertIn('METADATA_UNAVAILABLE',schema['description'])
        self.assertIn('solum_print_status',{t['name']for t in tools})


class ClipReadinessTests(unittest.TestCase):
    def test_restart_readiness_then_first_frame_no_second_restart(self):
        from capture_black_red_slash import native_frame
        client=Mock();client.call.side_effect=[ValueError('VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN'),{'frame':'actual'}]
        self.assertEqual(native_frame(client,'s',2,action='restart',startup=True),{'frame':'actual'})
        self.assertEqual([c.kwargs['action']for c in client.call.call_args_list],['restart','step'])
    def test_later_frame_failure_not_retried_or_skipped(self):
        from capture_black_red_slash import native_frame
        client=Mock();client.call.side_effect=ValueError('VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN')
        with self.assertRaises(ValueError):native_frame(client,'s',2,action='step')
        self.assertEqual(client.call.call_count,1)


if __name__=='__main__':unittest.main()
