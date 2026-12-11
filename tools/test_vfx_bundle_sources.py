"""Source/profile closure checks only;separate from actual native relocation."""
import copy,json,tempfile,unittest
from pathlib import Path
from vfx_public_bundle import attachments,preview_profile,PublicBundleError,digest
from vfx_material_program import SCHEMA,compile_program

def profile():return dict(schema='solum.vfx.preview-profile/v1',backend='VULKAN',width=384,height=384,
    bloom=False,ambient_lux=0,receiver_lit=False,view_profile='FILAMENT_DEFAULT',
    clock_profile='ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME')

class SourceBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.master=dict(schema=SCHEMA,id='own_source',blend='transparent',color_contract='EXPOSURE_RELATIVE',
            nodes=[dict(id='particle',function='ParticleColor',params={},inputs={})],
            outputs=dict(color=dict(node='particle',channels='rgb'),opacity=dict(node='particle',channels='a')))
        source=compile_program(self.master)['source_sha256']
        binding=('solum.vfx.authored-material-binding/v1\norigin\tSOLUM_AUTHORED\nsource.sha256\t'+source+'\nprogram.sha256\t'+'a'*64+'\n').encode()
        self.write('master.json',self.master);self.write('preview.json',profile());(self.root/'binding').write_bytes(binding)
        self.write('instance.json',dict(schema='solum.vfx.material-build/v1',source_sha256=source,binary_sha256='a'*64,binding_sha256=digest(binding)))
        self.policy=dict(attachments=[dict(path='master.json',role='MATERIAL_MASTER'),
            dict(path='instance.json',role='MATERIAL_INSTANCE_RECEIPT'),dict(path='preview.json',role='PREVIEW_PROFILE')])
    def write(self,name,data):(self.root/name).write_text(json.dumps(data))
    def test_complete_source_identity_and_profile(self):
        self.assertEqual(set(attachments(self.root,self.policy,['binding'])),{'master.json','instance.json','preview.json'})
    def test_wrong_master_or_missing_source_rejected(self):
        p=copy.deepcopy(self.policy);p['attachments']=p['attachments'][1:]
        with self.assertRaisesRegex(PublicBundleError,'EDITABLE_MATERIAL_SOURCE_CLOSURE'):attachments(self.root,p,['binding'])
        changed=copy.deepcopy(self.master);changed['id']='different';self.write('master.json',changed)
        with self.assertRaisesRegex(PublicBundleError,'EDITABLE_MATERIAL_SOURCE_CLOSURE'):attachments(self.root,self.policy,['binding'])
    def test_wrong_instance_rejected(self):
        self.write('instance.json',dict(schema='solum.vfx.material-build/v1',source_sha256='a'*64,binding_sha256='b'*64))
        with self.assertRaisesRegex(PublicBundleError,'INSTANCE_SOURCE_BINDING_MISMATCH'):attachments(self.root,self.policy,['binding'])
    def test_receipt_binary_sha_is_not_ignored(self):
        receipt=json.loads((self.root/'instance.json').read_text());receipt['binary_sha256']='0'*64;self.write('instance.json',receipt)
        with self.assertRaisesRegex(PublicBundleError,'INSTANCE_SOURCE_BINDING_MISMATCH'):attachments(self.root,self.policy,['binding'])
    def test_profile_is_required_not_assumed(self):
        p=copy.deepcopy(self.policy);p['attachments'].pop()
        with self.assertRaisesRegex(PublicBundleError,'ONE_PREVIEW_PROFILE_REQUIRED'):attachments(self.root,p,['binding'])
    def test_profile_types_backend_clock_and_budget(self):
        for key,value in [('width',True),('bloom',1),('backend','OPENGL'),('clock_profile','guessed'),('ambient_lux',float('nan'))]:
            p=profile();p[key]=value
            with self.subTest(key=key),self.assertRaises(PublicBundleError):preview_profile(json.dumps(p).encode())
    def test_duplicate_or_escaping_attachment_rejected(self):
        p=copy.deepcopy(self.policy);p['attachments'].append(p['attachments'][0])
        with self.assertRaisesRegex(PublicBundleError,'ATTACHMENT_SCHEMA'):attachments(self.root,p,['binding'])
        p['attachments']=[dict(path='../outside',role='MATERIAL_MASTER')]
        with self.assertRaisesRegex(PublicBundleError,'PATH_ESCAPE'):attachments(self.root,p,['binding'])
    def test_mcp_rejects_wrong_profile_or_changed_profile_without_output(self):
        import sys,os
        from unittest.mock import Mock,patch
        sys.path.insert(0,str(Path(__file__).resolve().parent/'mcp_server'))
        import vfx_tools
        adapter=vfx_tools.VfxTools();old=vfx_tools._adapter;vfx_tools._adapter=adapter
        owner=Mock();owner.request.return_value=dict(status='PASS',document='schema\nlayer.0.stageProgramme\tbound',document_revision=1)
        preview=Mock();preview._frame=dict(native_gpu_stage_executed=True,backend_actual='VULKAN',
            compiled_artifact_sha256='a'*64,native_library_sha256='b'*64,preview_profile_sha256='0'*64)
        pin=digest((self.root/'preview.json').read_bytes())
        adapter.sessions['test']=dict(owner=owner,project=self.root,preview=preview,profile_path='preview.json',profile_sha256=pin)
        configured=patch.dict(os.environ,{'SOLUM_VFX_PREVIEW_ACCESS':'MOCK_EXISTING_CLIENT_NO_FILE_READ'});configured.start()
        try:
            reply=vfx_tools.call('vfx.preview',dict(dry_run=False,session_id='test',expected_revision=1))
            self.assertFalse(reply['ok']);self.assertIn('VFX_PREVIEW_PROFILE_MISMATCH',str(reply));preview.image.assert_not_called()
            preview._frame['preview_profile_sha256']=pin;self.write('preview.json',dict(profile(),ambient_lux=100))
            reply=vfx_tools.call('vfx.preview',dict(dry_run=False,session_id='test',expected_revision=1))
            self.assertFalse(reply['ok']);self.assertIn('VFX_PROFILE_CHANGED_REOPEN_REQUIRED',str(reply));preview.image.assert_not_called()
        finally:configured.stop();adapter.close();vfx_tools._adapter=old

if __name__=='__main__':unittest.main()
