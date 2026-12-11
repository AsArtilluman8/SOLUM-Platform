"""Cold source-derived shaders and explicit geometry for a PORT diagnostic.

This is not an admitted SVXSTG01 asset:three distinct explicit native seeds
exercise geometry without pretending V1 admits particle-index/RNG authoring.
No CPU particle evaluator or new renderer. Run under existing CPU guard.
"""
import argparse,hashlib,json,shutil,struct,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/src'))
from ueassettool.gpu_particle_program import compile_authored_gpu_programme,cook_authored_gpu_programme
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True)
    p.add_argument('--product-factory',action='store_true');p.add_argument('--owner-context',action='store_true');a=p.parse_args()
    if a.owner_context and not a.product_factory:raise ValueError('OWNER_CONTEXT_REQUIRES_PRODUCT_FACTORY')
    out=Path(a.output).absolute()
    if out.parent.resolve()!=(ROOT/'_work').resolve() or not out.name.startswith('vfx_vertex_fixture_'):
        raise ValueError('VERTEX_FIXTURE_OUTPUT_SCOPE')
    out.mkdir(exist_ok=False)
    source=dict(schema='solum.vfx.stage-programme/v1',id='vertex_port_translation',
        units='SOLUM_Y_UP_METRES_SECONDS',attributes={'Particles.Position':dict(kind='float',width=3,initial=[0,0,0])},
        functions={},stages={'UPDATE':dict(instructions=[
            dict(op='CURRENT_PARTICLE_FIELD',kind='float',width=3,args=[],source_field='Particles.Position'),
            dict(op='CONST',kind='float',width=3,args=[],values=[1,0,0]),
            dict(op='CURRENT_STEP_DELTA',kind='float',width=1,args=[]),
            dict(op='Numeric::Mul',kind='float',width=3,args=[1,2]),
            dict(op='Numeric::Add',kind='float',width=3,args=[0,3])],fields={'Particles.Position':4})})
    if a.product_factory:
        source['attributes'].update({'Mesh.UV':dict(kind='float',width=2,initial=[0,0]),
            'Surface.Color':dict(kind='float',width=4,initial=[1,.2,.8,1])})
        source['ports']=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Particles.Position':'POSITION','Mesh.UV':'UV0'},
            outputs={'POSITION':'Particles.Position','UV0':'Mesh.UV','COLOR':'Surface.Color'})
        source['stages']['OUTPUT']=dict(instructions=[dict(op='CONST',kind='float',width=4,args=[],values=[.2,.8,1,1])],
            fields={'Surface.Color':0})
        if a.owner_context:
            source['stages']['INITIALIZE']=dict(instructions=[
                dict(op='CURRENT_PARTICLE_FIELD',kind='float',width=3,args=[],source_field='Particles.Position'),
                dict(op='OWNER_POSITION',kind='float',width=3,args=[]),
                dict(op='Numeric::Add',kind='float',width=3,args=[0,1])],fields={'Particles.Position':2})
    (out/'source.json').write_text(json.dumps(source,sort_keys=True,indent=2)+'\n')
    compiled=compile_authored_gpu_programme(source)
    compiler,validator=shutil.which('glslc'),shutil.which('spirv-val')
    if not compiler or not validator:raise ValueError('LOCAL_SHADER_COMPILER_REQUIRED')
    files={};commands=[]
    for stage in ('INITIALIZE','UPDATE'):
        text=out/(stage+'.comp');text.write_text(compiled['stages'][stage]['shader'])
        binary=out/(stage+'.spv')
        for cmd in ([compiler,'--target-env=vulkan1.0','-O',str(text),'-o',str(binary)],
                [validator,'--target-env','vulkan1.0',str(binary)]):
            commands.append(cmd);subprocess.run(cmd,check=True,capture_output=True,timeout=20)
        files[binary.name]=sha(binary)
    positions=[[-.8,-.6,0],[-.2,-.6,0],[-.5,.3,0]]
    (out/'seed.bin').write_bytes(b''.join(struct.pack('<4f',*point,0) for point in positions))
    files['seed.bin']=sha(out/'seed.bin');files['source.json']=sha(out/'source.json')
    mat=ROOT/'tools/device_reality_lab/probes/vfx_vertex_position_control.mat'
    matc=ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    cmd=[str(matc),'-p','mobile','-a','vulkan','-S','-o',str(out/'control.filamat'),str(mat)]
    commands.append(cmd);subprocess.run(cmd,check=True,capture_output=True,timeout=20)
    files['control.filamat']=sha(out/'control.filamat')
    receipt=dict(schema='solum.vfx.vertex-port-fixture/v1',status='COLD_FIXTURE_PASS',
        scope='mechanical native GPU-to-Filament vertex position diagnostic,not product source admission or AAA',
        source_sha256=sha(out/'source.json'),compiler_sha256=sha(compiler),validator_sha256=sha(validator),
        material_source_sha256=sha(mat),material_compiler_sha256=sha(matc),files=files,commands=commands,
        fields=1,position_field=0,count=3,positions=positions,delta=1,expected_translation=[1,0,0],
        gpu_executed=False,product_admitted=False)
    if a.product_factory:
        # Two independent shared-compiler cooks;target admission compares the
        # cache with the separately derived installed test-provider artefact.
        packet=cook_authored_gpu_programme(source,3);fresh=cook_authored_gpu_programme(source,3)
        if packet!=fresh:raise ValueError('PINNED_SOURCE_RECOOK_NOT_REPRODUCIBLE')
        (out/'programme.bin').write_bytes(packet);(out/'fresh.bin').write_bytes(fresh)
        # Same verified mesh payload format used by product resource decode.
        # UV convention1 explicitly canonical glTF,not inferred legacy/UE UV.
        mesh=bytearray(b'SVXMESH3')+struct.pack('<5I',3,3,3,8,1)
        for point,uv in zip(positions,([0,0],[1,0],[.5,1])):mesh+=struct.pack('<8f',*point,*uv,0,0,1)
        mesh+=struct.pack('<3H',0,1,2);(out/'mesh.bin').write_bytes(mesh)
        material_source='''material { name : StageFactoryAttributeControl, shadingModel : unlit,
            blending : opaque, culling : none, requires : [ uv0, color ] }
            fragment { void material(inout MaterialInputs material) { prepareMaterial(material);
            material.baseColor = getColor() * vec4(0.5+0.5*getUV0().x,0.5+0.5*getUV0().y,1.0,1.0); } }
            '''
        (out/'factory.mat').write_text(material_source)
        cmd=[str(matc),'-p','mobile','-a','vulkan','-S','-o',str(out/'factory.filamat'),str(out/'factory.mat')]
        subprocess.run(cmd,check=True,capture_output=True,timeout=20);commands.append(cmd)
        receipt.update(schema='solum.vfx.stage-factory-fixture/v1',fields=3,
            initial_owner=[.25,0,0] if a.owner_context else [0,0,0],owner_context_shader=a.owner_context,
            scope='canonical source/cache admission -> product Java/C++ factory -> actual renderer;not app history or AAA',
            files={name:sha(out/name) for name in ('programme.bin','fresh.bin','mesh.bin','factory.filamat','source.json')})
    (out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],output=str(out))))
if __name__=='__main__':main()
