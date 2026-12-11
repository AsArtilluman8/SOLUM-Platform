"""Small linked mesh control: retained SOURCE kernels, native-authored mesh consumer.
Not a reconstruction of a Warrior effect or a second particle evaluator.
"""
import hashlib,json,shutil,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b1_20261108/fixture'
SOURCE=ROOT/'_work/vfx_source_population_fixture_linked_01'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    OUT.mkdir(exist_ok=True);data=json.loads((SOURCE/'manifest.json').read_bytes());pair=data['pairs'][0]
    for key in ('spawn','update','compact'):
        entry=pair[key];path=SOURCE/entry['file']
        if sha(path)!=entry['sha256']:raise ValueError('RETAINED_SOURCE_KERNEL_CHANGED')
        shutil.copyfile(path,OUT/(key+'.spv'))
    layout=pair['field_layout'];capacity=8
    instruction=lambda op,kind='float',width=1,args=(),**kw:dict(op=op,kind=kind,width=width,args=list(args),**kw)
    code=[instruction('CURRENT_PARTICLE_FIELD',width=2,source_field='Mesh.Row'),
        instruction('COMPONENT',args=[0],component=0),instruction('CAST',kind='int',args=[1]),
        instruction('LINKED_PARTICLE_FIELD',width=3,args=[2],source_field='Particles.Position'),
        instruction('CONST',values=[.005]),instruction('Numeric::Mul',width=3,args=[3,4]),
        instruction('CURRENT_PARTICLE_FIELD',width=3,source_field='Mesh.Base'),
        instruction('Numeric::Add',width=3,args=[5,6]),
        instruction('LINKED_PARTICLE_FIELD',args=[2],source_field='Particles.Age'),
        instruction('CONST',width=3,values=[4,0,0]),instruction('Numeric::Mul',width=3,args=[8,9]),
        instruction('Numeric::Add',width=3,args=[7,10])]
    source=dict(schema='solum.vfx.stage-programme/v1',id='b1_linked_mesh_control',units='SOLUM_Y_UP_METRES_SECONDS',
        attributes={'Particles.Position':dict(kind='float',width=3,initial=[0,0,0]),
            'Mesh.Base':dict(kind='float',width=3,initial=[0,0,0]),'Mesh.Row':dict(kind='float',width=2,initial=[0,0])},
        particle_input=dict(stride_fields=len(layout),capacity=capacity,fields={
            f['name']:dict(kind=f['kind'],width=f['width'],slot=f['offset_vec4'])for f in layout}),
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.Row':'UV0'},outputs={'POSITION':'Particles.Position'}),
        functions={},stages={'UPDATE':dict(instructions=code,fields={'Particles.Position':11})})
    (OUT/'source.json').write_text(json.dumps(source,sort_keys=True)+'\n')
    mesh=bytearray(b'SVXMESH3')+struct.pack('<5I',3,24,24,8,1)
    # Explicit triangle per compact draw slot; row is lookup, not stable particle ID.
    for row in range(capacity):
        for point in ((-.45,-.4,0),(.45,-.4,0),(0,.5,0)):
            mesh+=struct.pack('<8f',*point,float(row),0.,0.,0.,1.)
    mesh+=struct.pack('<24H',*range(24));(OUT/'mesh.bin').write_bytes(mesh)
    material=ROOT/'_work/vfx_vertex_fixture_factory_03/control.filamat'
    # Position-only retained material, does not claim source material fidelity.
    shutil.copyfile(material,OUT/'control.filamat')
    files={p.name:sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='manifest.json'}
    manifest=dict(schema='solum.vfx.b1-linked-mesh-control/v1',files=files,capacity=capacity,field_layout=layout,
        source_manifest_sha256=sha(SOURCE/'manifest.json'),source_pair=pair['source_program'],
        consumer_position_scale=.005,scope='MECHANICAL_SOURCE_POPULATION_TO_FILAMENT_NOT_DONOR_VISUAL_PARITY')
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if __name__=='__main__':main()
