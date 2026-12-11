"""Real cold C++/JNI admission over MCP;not device-render or AAA acceptance."""
import hashlib,json,os,struct,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/mcp_server'))
import solum_mcp_server as server
import vfx_tools
from vfx_author import open_session

def providers():
    return dict(native_library='/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024/target_integration/construction_motion_jni_01/libsolum-vfx-facing.so',
        native_sha256='c8de5197d77da1d5a0580400af1ef3ab9a81b1ab22ca75f156c5fa5a17901801',
        stage_library=str(ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so'),
        stage_sha256='e96c69fc2c0b206fa37619883138f678bee094829b7033cd4ce873e7ad822252',
        consumer_library=str(ROOT/'_work/vfx_programme_native_b1_app_02/libfilament-jni.so'),
        consumer_sha256='a4fe9bc16d5909ecad402aeb66c064c8214a447069c2f69ed744ea882ba92715')

def source(size=1,speed=1,color=(1,.3,.05,1)):
    # Exact typed graph;C++ compiler owns type checking,SPIR-V and validation.
    def ins(op,args=(),width=1,**kw):return dict(op=op,kind='float',width=width,args=list(args),**kw)
    code=[ins('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base'),ins('CONST',values=[size]),
        ins('Numeric::Mul',[0,1],3),ins('FRAME_INPUT',source_field='time'),ins('CONST',values=[speed]),
        ins('Numeric::Mul',[3,4]),ins('CONST',values=[0]),ins('PACK',[5,6,6],3),
        ins('Numeric::Add',[2,7],3),ins('CONST',width=4,values=list(color)),
        ins('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV'),
        ins('CONST',width=2,values=[0,0]),ins('CONST',width=4,values=[0,0,0,.1])]
    return dict(schema='solum.vfx.stage-programme/v1',id='mcp_editable_mesh',units='SOLUM_Y_UP_METRES_SECONDS',
        execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',functions={},
        attributes={'Mesh.Base':dict(kind='float',width=3,initial=[0,0,0]),
            'Mesh.Position':dict(kind='float',width=3,initial=[0,0,0]),'Mesh.Color':dict(kind='float',width=4,initial=[1,1,1,1]),
            'Mesh.UV':dict(kind='float',width=2,initial=[0,0]),'Mesh.Aux':dict(kind='float',width=2,initial=[0,0]),
            'Mesh.Controls':dict(kind='float',width=4,initial=[0,0,0,.1])},
        frame_inputs=dict(time=dict(kind='float',width=1,units='SECONDS',keys=['Engine.GameTime'])),
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.UV':'UV0'},
            outputs={'POSITION':'Mesh.Position','COLOR':'Mesh.Color','UV0':'Mesh.UV','UV1':'Mesh.Aux','CUSTOM0':'Mesh.Controls'}),
        stages=dict(UPDATE=dict(instructions=code,fields={'Mesh.Position':8,'Mesh.Color':9,'Mesh.UV':10,'Mesh.Aux':11,'Mesh.Controls':12})))

def mesh():
    vertices=(-.4,0,0,0,0,0,0,1, .4,0,0,1,0,0,0,1, 0,.8,0,.5,1,0,0,1)
    return b'SVXMESH3'+struct.pack('<5I',3,3,3,8,1)+struct.pack('<24f',*vertices)+struct.pack('<3H',0,1,2)

class NativeMcpTests(unittest.TestCase):
    def setUp(self):
        vfx_tools._adapter.close();self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.old={k:os.environ.get(k)for k in ('SOLUM_VFX_PROJECTS_ROOT','SOLUM_VFX_NATIVE_PROVIDERS')}
        os.environ['SOLUM_VFX_PROJECTS_ROOT']=str(self.root)
        config=self.root/'providers.json';config.write_text(json.dumps(providers()))
        os.environ['SOLUM_VFX_NATIVE_PROVIDERS']=str(config)
    def tearDown(self):
        vfx_tools._adapter.close()
        for k,v in self.old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        self.tmp.cleanup()
    def call(self,name,**args):
        r=server.call_tool(name,dict(dry_run=False,**args));self.assertTrue(r['ok'],r);return r['result']
    def test_native_lease_pin_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            owner=open_session(Path(tmp),**providers());folder=Path(owner.native_scope.name)
            try:
                self.assertTrue(owner.request(dict(op='native.providers'))['stage_compiler_available'])
                self.assertEqual(len(owner.native_pins),3)
                for p,h in owner.native_pins.items():self.assertEqual(hashlib.sha256(Path(p).read_bytes()).hexdigest(),h)
            finally:owner.close()
            self.assertFalse(folder.exists())
        bad=providers();bad['stage_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'NATIVE_LIBRARY_IDENTITY'):open_session(self.root,**bad)
    def test_all_layer_native_recook_is_atomic_and_persisted(self):
        r=self.call('vfx.open',project='native');sid=r['session_id'];rev=r['inspection']['document_revision'];folder=self.root/'native'
        def edit(**op):
            nonlocal rev
            r=self.call('vfx.edit',session_id=sid,expected_revision=rev,operation=op);rev=r['command']['document_revision'];return r
        edit(op='layer.add',id='shape');edit(op='layers.keep',ids=['shape'])
        inspected=self.call('vfx.inspect',session_id=sid)['inspection']
        for module in inspected['layers'][0]['module_stack']:edit(op='module.remove',id='shape',module_id=module['id'])
        edit(op='module.add',id='shape',module_id='burst',type='INSTANT_BURST',x=0,y=0,z=0,value=1)
        (folder/'mesh.svxm').write_bytes(mesh());(folder/'stage.json').write_text(json.dumps(source()))
        def resource(**op):return self.call('vfx.resources',session_id=sid,expected_revision=rev,operation=op)
        descriptor=resource(op='resource.mesh',path='mesh.svxm',alias='shape',max_vertices=3,max_indices=3,basis='SOLUM_Y_UP')
        resource(op='resources.save',path='resources.svfxpack',provenance='Original diagnostic geometry;no external donor')
        resource(op='pack.open',path='resources.svfxpack')
        edit(op='layer.mesh',id='shape',mesh=descriptor['resource_id']);edit(op='layer.renderer',id='shape',renderer='MESH')
        edit(op='layer.space',id='shape',space='WORLD');edit(op='layer.spawn',id='shape',shape='POINT')
        edit(op='layer.emission',id='shape',budget=1,lifetime=1,radius=0)
        edit(op='layer.size',id='shape',value=1)
        edit(op='layer.duplicate',id='shape',new_id='shape2')
        sources='stage.json,stage.json'
        self.assertEqual(edit(op='construction.stages',sources=sources)['command']['staged_layers'],2)
        owner=vfx_tools._adapter.sessions[sid]['owner']
        before=owner.request(dict(op='export'))['document'];self.assertIn('.stageProgramme',before)
        (folder/'stage.json').write_text(json.dumps(source(size=1.7,speed=.2,color=(.2,.4,1,1))))
        edit(op='construction.stages',sources=sources);after=owner.request(dict(op='export'))['document'];self.assertNotEqual(before,after)
        edit(op='undo');self.assertEqual(owner.request(dict(op='export'))['document'],before)
        edit(op='redo');self.assertEqual(owner.request(dict(op='export'))['document'],after)
        (folder/'stage.json').write_text('{}')
        bad=server.call_tool('vfx.edit',dict(dry_run=False,session_id=sid,expected_revision=rev,operation=dict(op='construction.stages',sources=sources)))
        self.assertFalse(bad['ok']);self.assertEqual(owner.request(dict(op='export'))['document'],after)
        self.call('vfx.save',session_id=sid,expected_revision=rev,document='native.svfx')
        self.call('vfx.close',session_id=sid)
        reopened=self.call('vfx.open',project='native',document='native.svfx',pack='resources.svfxpack')
        new_owner=vfx_tools._adapter.sessions[reopened['session_id']]['owner']
        self.assertEqual(new_owner.request(dict(op='export'))['document'],after)

if __name__=='__main__':unittest.main()
