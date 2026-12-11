"""Actual MCP->single canonical JVM owner checks;NO GPU/AAA acceptance."""
import json,os,sys,tempfile,unittest,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools/mcp_server'))
import solum_mcp_server as server
import vfx_tools

class VfxMcpTests(unittest.TestCase):
    def setUp(self):
        vfx_tools._adapter.close();self.tmp=tempfile.TemporaryDirectory();self.old=os.environ.get('SOLUM_VFX_PROJECTS_ROOT');os.environ['SOLUM_VFX_PROJECTS_ROOT']=self.tmp.name
    def tearDown(self):
        vfx_tools._adapter.close()
        if self.old is None:os.environ.pop('SOLUM_VFX_PROJECTS_ROOT',None)
        else:os.environ['SOLUM_VFX_PROJECTS_ROOT']=self.old
        self.tmp.cleanup()
    def call(self,name,**args):return server.call_tool(name,dict(dry_run=False,**args))
    def opened(self):
        r=self.call('vfx.open',project='fixture');self.assertTrue(r['ok'],r);return r['result']['session_id'],r['result']['inspection']['document_revision']
    def test_registered_in_existing_json_rpc_server(self):
        reply=server.handle_json_rpc(dict(jsonrpc='2.0',id=1,method='tools/list',params={}))
        names={t['name']for t in reply['result']['tools']}
        self.assertTrue({'vfx.inspect','vfx.edit','vfx.preview','vfx.save','vfx.open','vfx.resources'}<=names)
        self.assertIn('solum_print_status',names)
    def test_dry_run_starts_no_owner(self):
        r=server.call_tool('vfx.open',dict(project='fixture'));self.assertTrue(r['ok']);self.assertFalse(vfx_tools._adapter.sessions);self.assertEqual(list(Path(self.tmp.name).iterdir()),[])
    def test_rpc_keeps_vfx_causal_receipt_and_release_closes_owner_if_host_lost(self):
        from unittest.mock import Mock
        cause=dict(OWNER='VFX_MCP_ADAPTER',REASON_CODE='NATIVE_HOST_LOST',INPUT_STATE='vfx.preview',
            EXPECTED='LIVE_NATIVE_HOST',ACTUAL='CONNECTION_REFUSED',ACTION_TAKEN='NO_IMAGE')
        payload=dict(ok=False,tool='vfx.preview',result=cause,errors=['NATIVE_HOST_LOST'])
        wire=server.mcp_tool_result(payload);self.assertTrue(wire['isError'])
        self.assertEqual(json.loads(wire['content'][0]['text'])['result'],cause)
        preview=Mock();preview.close.side_effect=ConnectionRefusedError();owner=Mock()
        self.assertEqual(vfx_tools.VfxTools.release(dict(preview=preview,owner=owner)),'UNAVAILABLE_HOST_LOST')
        owner.close.assert_called_once()
    def test_revision_is_retained_by_actual_authoring_api(self):
        sid,rev=self.opened();r=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='layer.add',id='new_layer'))
        self.assertTrue(r['ok'],r);new=r['result']['command']['document_revision'];self.assertGreater(new,rev)
        stale=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='layer.remove',id='new_layer'));self.assertFalse(stale['ok']);self.assertIn('DOCUMENT_REVISION_CONFLICT',str(stale))
        current=self.call('vfx.inspect',session_id=sid);self.assertEqual(current['result']['inspection']['document_revision'],new)
        self.assertIn('new_layer',{x['id']for x in current['result']['inspection']['layers']})
    def test_save_close_new_owner_reopen(self):
        sid,rev=self.opened();r=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='layer.add',id='saved_layer'));rev=r['result']['command']['document_revision']
        saved=self.call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx');self.assertTrue(saved['ok'],saved)
        raw=(Path(self.tmp.name)/'fixture/effect.svfx').read_bytes();closed=self.call('vfx.close',session_id=sid);self.assertTrue(closed['ok'])
        reopened=self.call('vfx.open',project='fixture',document='effect.svfx');self.assertTrue(reopened['ok'],reopened)
        self.assertIn('saved_layer',{x['id']for x in reopened['result']['inspection']['layers']});self.assertEqual(raw,(Path(self.tmp.name)/'fixture/effect.svfx').read_bytes())
    def test_native_preview_is_not_faked_for_cpu_or_unbound_document(self):
        sid,rev=self.opened();r=self.call('vfx.preview',session_id=sid,expected_revision=rev);self.assertFalse(r['ok']);self.assertIn('VFX_PREVIEW_GPU_STAGE_DOCUMENT_REQUIRED',str(r));self.assertNotIn('image',r['result'])
    def test_escape_and_unknown_operations_are_rejected(self):
        r=self.call('vfx.open',project='../escape');self.assertFalse(r['ok']);sid,rev=self.opened()
        before=self.call('vfx.inspect',session_id=sid)['result']['inspection']
        r=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='shell',cmd='anything'));self.assertFalse(r['ok'])
        r=self.call('vfx.save',session_id=sid,expected_revision=rev,document='../escape.svfx');self.assertFalse(r['ok']);after=self.call('vfx.inspect',session_id=sid)['result']['inspection'];self.assertEqual(before,after)
    def test_one_active_owner_and_strict_types(self):
        sid,rev=self.opened();self.assertFalse(self.call('vfx.open',project='second')['ok'])
        self.assertFalse(self.call('vfx.edit',session_id=sid,expected_revision=True,operation=dict(op='layer.add',id='bad'))['ok'])
        self.assertTrue(self.call('vfx.resources',session_id=sid)['ok'])
    def test_owner_exit_leaves_durable_cause_and_saved_file(self):
        sid,rev=self.opened();self.assertTrue(self.call('vfx.save',session_id=sid,expected_revision=rev,document='safe.svfx')['ok'])
        path=Path(self.tmp.name)/'fixture/safe.svfx';raw=path.read_bytes();owner=vfx_tools._adapter.sessions[sid]['owner'];owner.process.kill();owner.process.wait(timeout=3)
        reply=self.call('vfx.inspect',session_id=sid);self.assertFalse(reply['ok']);self.assertEqual(raw,path.read_bytes())
        receipt=json.loads((path.parent/'.diagnostics/authoring_exit.json').read_bytes());self.assertEqual(receipt['OWNER'],'VFX_AUTHORING_TRANSPORT');self.assertIsNotNone(receipt['ACTUAL']['process_exit'])
    def test_resource_closure_reopens_in_another_project_and_resaves(self):
        from PIL import Image
        sid,rev=self.opened();folder=Path(self.tmp.name)/'fixture';Image.new('RGBA',(8,8),(255,120,50,190)).save(folder/'original.png')
        r=self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='resource.texture',path='original.png',alias='owned',data=False));self.assertTrue(r['ok'],r)
        self.assertTrue(self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='resources.save',path='resources.svfxpack',provenance='SOLUM original bounded test texture'))['ok'])
        self.assertTrue(self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='pack.open',path='resources.svfxpack'))['ok'])
        edited=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='layer.add',id='owned_layer'));rev=edited['result']['command']['document_revision']
        edited=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(op='layer.texture',id='owned_layer',texture='@owned',columns=1,rows=1));self.assertTrue(edited['ok'],edited);rev=edited['result']['command']['document_revision']
        self.assertTrue(self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='resources.save',path='resources.svfxpack',provenance='SOLUM original bounded test texture'))['ok'])
        self.assertTrue(self.call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx')['ok']);self.assertTrue(self.call('vfx.close',session_id=sid)['ok'])
        moved=Path(self.tmp.name)/'moved';moved.mkdir()
        for name in ('original.png','effect.svfx','resources.svfxpack'):shutil.copyfile(folder/name,moved/name)
        opened=self.call('vfx.open',project='moved',document='effect.svfx',pack='resources.svfxpack');self.assertTrue(opened['ok'],opened);sid=opened['result']['session_id'];rev=opened['result']['inspection']['document_revision']
        inventory=self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='pack.inventory',path='resources.svfxpack'));self.assertTrue(inventory['ok'],inventory);self.assertEqual(len(inventory['result']['resources']),2)
        self.assertTrue(self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=dict(op='resources.save',path='resaved.svfxpack',provenance='SOLUM original bounded test texture'))['ok'])
        self.assertEqual((moved/'resources.svfxpack').read_bytes(),(moved/'resaved.svfxpack').read_bytes())
if __name__=='__main__':unittest.main()
