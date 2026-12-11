"""B2 fixture: retained SOURCE, ordinary expanded quad, existing offline material compiler.
No new donor/image, custom renderer or particle evaluator. ExecIndex is only
the contiguous mesh vertex row, never a persistent particle ID.
"""
import hashlib,json,shutil,struct
from pathlib import Path
from vfx_material_program import build_program,derive_instance,SCHEMA
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b2_material_20261108/fixture'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def prepare_diagnostics(output,texture_id):
    """Failure-only orthogonal framebuffer controls;never B2 acceptance."""
    output=Path(output);output.mkdir(exist_ok=False)
    for name in ('source_rgb','source_alpha','texture_rgb','texture_alpha'):
        particle=name.startswith('source')
        nodes=[dict(id='value',function='ParticleColor' if particle else 'Sample',
            params={} if particle else dict(resource=texture_id,color_space='SRGB_COLOR'),
            inputs={} if particle else dict(uv=dict(node='uv'))),
            dict(id='one',function='Scalar',params=dict(value=1),inputs={})]
        if not particle:nodes.insert(0,dict(id='uv',function='UV',params={},inputs={}))
        color=dict(node='value',channels='rgb')
        if name.endswith('alpha'):
            alpha=dict(node='value',channels='a')
            nodes += [dict(id='aa',function='Append',params={},inputs=dict(a=alpha,b=alpha)),
                dict(id='aaa',function='Append',params={},inputs=dict(a=dict(node='aa'),b=alpha))]
            color=dict(node='aaa')
        build_program(dict(schema=SCHEMA,id=name,blend='transparent',color_contract='EXPOSURE_RELATIVE',
            nodes=nodes,outputs=dict(color=color,opacity=dict(node='one'))),output/name)
def main():
    OUT.mkdir(parents=True,exist_ok=False)
    base=ROOT/'_work/vfx_b1_app_20261108/fixture_typed';old=json.loads((base/'manifest.json').read_bytes())
    for name,h in old['files'].items():
        if sha(base/name)!=h:raise RuntimeError('B1_FIXTURE_CHANGED:'+name)
    for name in ['selected_source.json','spawn.spv','update.spv','compact.spv']:shutil.copyfile(base/name,OUT/name)
    projection=json.loads((base/'projection.json').read_bytes())
    code=projection['stages']['UPDATE']['instructions']
    code[:3]=[dict(op='Util::ExecIndex',kind='int',width=1,args=[]),
        dict(op='CONST',kind='int',width=1,args=[],values=[4]),
        dict(op='Numeric::Div',kind='int',width=1,args=[0,1])]
    projection['execution_profile']='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1'
    projection['ports']['inputs']={'Mesh.Base':'POSITION','Mesh.UV':'UV0'}
    del projection['attributes']['Mesh.Row']
    # Source Color is not synthesized from an atlas/preview palette.
    code.append(dict(op='LINKED_PARTICLE_FIELD',kind='float',width=4,args=[2],source_field='Particles.Color'))
    projection['stages']['UPDATE']['fields']['Mesh.Tint']=len(code)-1
    (OUT/'projection.json').write_text(json.dumps(projection,sort_keys=True)+'\n')
    mesh=bytearray(b'SVXMESH3')+struct.pack('<5I',3,32,48,8,1)
    for row in range(8):
        for x,y,u,v in [(-.5,-.5,0,0),(.5,-.5,1,0),(.5,.5,1,1),(-.5,.5,0,1)]:
            mesh+=struct.pack('<8f',x,y,0,u,v,0,0,1)
    mesh+=struct.pack('<48H',*[row*4+i for row in range(8)for i in (0,1,2,0,2,3)])
    (OUT/'mesh.bin').write_bytes(mesh)
    texture=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero/solum_vfx_hero_atlas_v1.png'
    provenance=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero/hero_resource_manifest.json'
    known=json.loads(provenance.read_bytes())
    # Retain the existing source manifest as provenance; selected bytes also
    # enter the fixture's exact SHA table and Android project-resource verifier.
    if texture.name not in json.dumps(known):raise RuntimeError('SOLUM_TEXTURE_PROVENANCE_REQUIRED')
    shutil.copyfile(texture,OUT/'texture.png')
    identity=hashlib.sha256((sha(texture)+'|SOFT_DENSITY_ALPHA|SRGB_COLOR|STRAIGHT_OPACITY|CLAMP|AVERAGE').encode()).hexdigest()
    texture_id='b2.texture.'+identity
    def node(i,f,params=None,**inputs):return dict(id=i,function=f,params=params or {},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in inputs.items()})
    nodes=[node('uv','UV'),node('image','Sample',dict(resource=texture_id,color_space='SRGB_COLOR'))]
    nodes[1]['inputs']={'uv':{'node':'uv'}}
    nodes += [node('particle','ParticleColor')]
    for n,v in [('TintR',.15),('TintG',.8),('TintB',1),('Opacity',.85)]:nodes.append(node(n,'Parameter',dict(name=n,default=v)))
    nodes += [node('rg','Append',a='TintR',b='TintG'),node('rgb','Append',a='rg',b='TintB'),
        node('tinted','Multiply',a=('image','rgb'),b='rgb'),node('color','Multiply',a='tinted',b=('particle','rgb')),
        node('coverage','Multiply',a=('image','a'),b='Opacity'),node('alpha','Multiply',a='coverage',b=('particle','a'))]
    document=dict(schema=SCHEMA,id='native_textured_tint',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=nodes,outputs=dict(color=dict(node='color'),opacity=dict(node='alpha')))
    build_program(document,OUT/'material_a')
    derive_instance(OUT/'material_a',OUT/'material_b',dict(TintR=1,TintG=.15,TintB=.1,Opacity=.35))
    result=dict(old,authored_material_profile=True,typed_position_proof=False,vertices=32,indices=48,vertices_per_particle=4,indices_per_particle=6,
        texture_id=texture_id,coordinate_contract=old['coordinate_contract']+';mesh row=vertex ExecIndex/4,not particle ID',
        provenance={**old['provenance'],str(base/'manifest.json'):sha(base/'manifest.json'),str(texture):sha(texture),str(provenance):sha(provenance)},
        files={p.relative_to(OUT).as_posix():sha(p)for p in OUT.rglob('*')if p.is_file()},
        scope='Native material/resource binding proof; retained source kernels; mechanical quad/controller/projection;not donor visual parity or AAA')
    (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print('B2_PROFILE_PREPARED')
if __name__=='__main__':main()
