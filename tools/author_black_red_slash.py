#!/usr/bin/env python3
"""Original Gate B example, authored through existing MCP/native owners.

Cold asset generation only: existing mesh generators, typed stage functions and
material compiler. No particle evaluator, named-effect runtime or new renderer.
"""
import argparse
import hashlib
import json
import math
import shutil
import struct
import zlib
from pathlib import Path

from check_vfx_mcp_bundle import Mcp
from prepare_vfx_recipe_gpu import Stage
from vfx_mesh_shapes import arc_ribbon, revolved_shell
from vfx_material_program import build_program, derive_instance, SCHEMA
from run_vfx_authoring_gpu_proof import png

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'_work/vfx_mcp_a5_20261110_01'
LAYERS=[
    dict(id='dark_blade',width=.50,radius=1.36,pitch=.95,twist=1.1,color=[.0015,.0004,.0007,1],gain=1,birth=.025),
    dict(id='crimson_body',width=.29,radius=1.35,pitch=.95,twist=.9,color=[.62,.004,.018,.92],gain=1.1,birth=.04),
    dict(id='scarlet_edge',width=.045,radius=1.52,pitch=.95,twist=.7,color=[2.3,.014,.036,.98],gain=1.35,birth=.045),
    dict(id='curved_core',tube=True,width=.035,radius=1.37,pitch=.95,twist=0,color=[1.7,.006,.018,.9],gain=1.3,birth=.055),
    dict(id='dark_echo',width=.32,radius=1.23,pitch=1.20,twist=1.7,color=[.002,.0003,.0006,.88],gain=1,birth=.12),
    dict(id='red_afterimage',width=.07,radius=1.30,pitch=.72,twist=1.4,color=[.9,.003,.014,.60],gain=1.15,birth=.13),
]

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write_json(path,data):path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')

def canonical_mesh(payload):
    # These are newly authored meshes with known UV intent, NOT a general legacy migration.
    if payload[:8]!=b'SVXMESH2':raise ValueError('AUTHORED_MESH_FORMAT')
    version,vertices,indices,stride=struct.unpack_from('<4I',payload,8)
    if version!=2 or stride!=8 or len(payload)!=24+vertices*32+indices*2:raise ValueError('AUTHORED_MESH_LAYOUT')
    return b'SVXMESH3'+struct.pack('<5I',3,vertices,indices,stride,1)+payload[24:]

def texture(path):
    """Original periodic scalar field, not image editing or a captured effect."""
    width,height=128,64;raw=bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            u,v=x/width,y/height
            grain=.5+.5*math.sin(2*math.pi*(7*u+.13*math.sin(2*math.pi*v)))
            strands=max(0,math.cos(2*math.pi*(3*v+.11*math.sin(2*math.pi*u))))**6
            a=round(255*min(1,.25+.5*grain+.25*strands));raw.extend((a,a,a,255))
    def chunk(tag,payload):return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload)&0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',width,height,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(raw)))+chunk(b'IEND',b''))

def stage(role):
    s=Stage();base=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base')
    uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    tube=role.get('tube',False);u=s.component(uv,1 if tube else 0)
    time=s.emit('FRAME_INPUT',source_field='time');age=s.bin('Subtract',time,s.c(role['birth']))
    def mul(a,b):return s.bin('Mul',a,b)
    def add(a,b):return s.bin('Add',a,b)
    def sub(a,b):return s.bin('Subtract',a,b)
    def trig(name,value):return s.emit('Numeric::'+name+'(Radians)',value)
    if tube:
        angle=mul(sub(u,s.c(.5)),s.c(3.7));sn=trig('Sine',angle);cs=trig('Cosine',angle)
        radial=add(s.c(role['radius']),s.component(base,0))
        x=mul(radial,sn);z=mul(radial,mul(cs,s.c(-1)))
        y=add(mul(trig('Sine',mul(u,s.c(math.pi))),s.c(.24)),s.component(base,2))
        cp,sp=math.cos(role['pitch']),math.sin(role['pitch'])
        y,z=sub(mul(y,s.c(cp)),mul(z,s.c(sp))),add(mul(y,s.c(sp)),mul(z,s.c(cp)))
    else:x,y,z=[s.component(base,i)for i in range(3)]
    yaw=add(mul(age,s.c(.65)),s.c(-.1));sy=trig('Sine',yaw);cy=trig('Cosine',yaw)
    x,z=add(mul(x,cy),mul(z,sy)),sub(mul(z,cy),mul(x,sy))
    position=s.emit('PACK',x,add(y,s.c(.82)),sub(z,s.c(.65)),width=3)
    head=mul(age,s.c(3.6));behind=sub(head,u)
    front=s.clamp(mul(behind,s.c(24)),0,1)
    tail=s.clamp(sub(s.c(1),s.bin('Div',behind,s.c(.72))),0,1)
    envelope=s.curve([[0,0],[.035,1],[.5,1],[.88,0],[1,0]],time,0)
    alpha=mul(mul(front,tail),mul(envelope,s.c(role['color'][3])))
    color=s.emit('PACK',*[s.c(c)for c in role['color'][:3]],alpha,width=4)
    mapped=s.emit('PACK',u,s.component(uv,0 if tube else 1),width=2)
    aux=s.c([0,0]);controls=s.c([0,0,0,.1])
    attrs={name:dict(kind='float',width=len(value),initial=value)for name,value in {
        'Mesh.Base':[0,0,0],'Mesh.Position':[0,0,0],'Mesh.Color':[1,1,1,0],
        'Mesh.UV':[0,0],'Mesh.Aux':[0,0],'Mesh.Controls':[0,0,0,.1]}.items()}
    return dict(schema='solum.vfx.stage-programme/v1',id='authored_'+role['id'],units='SOLUM_Y_UP_METRES_SECONDS',
        execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',functions={},attributes=attrs,
        frame_inputs=dict(time=dict(kind='float',width=1,units='SECONDS',keys=['Engine.GameTime'])),
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.UV':'UV0'},
            outputs={'POSITION':'Mesh.Position','COLOR':'Mesh.Color','UV0':'Mesh.UV','UV1':'Mesh.Aux','CUSTOM0':'Mesh.Controls'}),
        stages=dict(UPDATE=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':mapped,'Mesh.Aux':aux,'Mesh.Controls':controls})))

def material(texture_id,dense=False):
    nodes=[]
    def node(i,f,params=None,**inputs):
        nodes.append(dict(id=i,function=f,params=params or {},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in inputs.items()}));return i
    node('particle','ParticleColor');node('uv','UV');node('half','Scalar',dict(value=.5));node('two','Scalar',dict(value=2))
    node('offset','Subtract',a=('uv','g'),b='half');node('distance','Abs',value='offset');node('scaled','Multiply',a='distance',b='two')
    node('edge','OneMinus',value='scaled');node('gain','Parameter',dict(name='Gain',default=1))
    if dense:
        # Dense black uses ordinary alpha blending, not black additive emission.
        node('power','Scalar',dict(value=.25));node('opacityMask','Power',a='edge',b='power')
    else:
        node('flow','Pan',dict(speed=[-.6,.12]),uv='uv')
        node('sample','Sample',dict(resource=texture_id,color_space='LINEAR_DATA',filter='LINEAR',wrap='REPEAT'),uv='flow')
        node('opacityMask','Multiply',a='edge',b=('sample','r'))
    node('color','Multiply',a=('particle','rgb'),b='gain');node('alpha','Multiply',a=('particle','a'),b='opacityMask')
    return dict(schema=SCHEMA,id='dense_cut'if dense else'streaming_energy',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=nodes,outputs=dict(color=dict(node='color'),opacity=dict(node='alpha')))

def prepare(out, *, roles=LAYERS, duration=1, stage_builder=stage,
            mesh_builder=None, material_builder=material, intent=None, preview_overrides=None, resource_setup=None, lighting_config=None):
    out.mkdir(parents=True,exist_ok=False);project=out/'projects/slash';project.mkdir(parents=True)
    shutil.copyfile(BASE/'providers.json',out/'providers.json')
    shutil.copyfile(BASE/'runtime_carrier.zip',out/'runtime_carrier.zip')
    shutil.copyfile(BASE/'source/original/preview.json',project/'preview.json')
    if preview_overrides:
        from vfx_public_bundle import preview_profile
        settings=json.loads((project/'preview.json').read_text());settings.update(preview_overrides)
        raw=(json.dumps(settings,sort_keys=True,indent=2)+'\n').encode();preview_profile(raw)
        (project/'preview.json').write_bytes(raw)
    texture(project/'flow.png');(project/'white.png').write_bytes(png([255,255,255,255]));geometry=[]
    for role in roles:
        if mesh_builder is not None:
            mesh,meta=mesh_builder(role)
        elif role.get('tube'):
            mesh,meta=revolved_shell(radius=role['width'],height=1,segments=10,axial_segments=48,profile=[[0,0],[.12,1],[.8,.7],[1,0]])
        else:
            mesh,meta=arc_ribbon(radius=role['radius'],width=role['width'],sweep=3.7,lift=.24,twist=role['twist'],pitch=role['pitch'],segments=64,
                width_profile=[[0,0],[.13,.65],[.4,1],[.75,.8],[1,0]])
        mesh=canonical_mesh(mesh);meta.update(uv_convention='GLTF_EXPLICIT_AUTHORED',sha256=hashlib.sha256(mesh).hexdigest())
        (project/(role['id']+'.svxm')).write_bytes(mesh);write_json(project/(role['id']+'.stage.json'),stage_builder(role));geometry.append(dict(id=role['id'],**meta))
    write_json(project/'intent.json',dict(intent=intent or 'Forceful diagonal magical cleave; anticipation, sharp black/red stroke, delayed torn residue, dissolve. Not an explosion.',
        palette=['#050306','#38020C','#B00820','#FF253F'],layers=roles,geometry=geometry,visual_status='NOT_YET_CAPTURED'))
    client=Mcp(out,out/'projects')
    try:
        opened=client.call('vfx.open',project='slash',preview_profile='preview.json');sid=opened['session_id'];rev=opened['inspection']['document_revision']
        def edit(**op):
            nonlocal rev
            row=client.call('vfx.edit',session_id=sid,expected_revision=rev,operation=op);rev=row['command']['document_revision'];return row
        def resource(**op):return client.call('vfx.resources',session_id=sid,expected_revision=rev,operation=op)
        edit(op='layer.add',id=roles[0]['id']);edit(op='layers.keep',ids=[roles[0]['id']]);edit(op='recipe.duration',value=duration)
        flow=resource(op='resource.texture',path='flow.png',alias='flow',data=True,wrap='REPEAT')['resource_id']
        white=resource(op='resource.texture',path='white.png',alias='white',data=False,wrap='CLAMP')['resource_id']
        for dense in (False,True):build_program(material_builder(flow,dense),project/('dense_master'if dense else'energy_master'))
        if any(role.get('material_profile')=='solid' for role in roles):
            build_program(material_builder(flow,'solid'),project/'solid_master')
        custom_masters=resource_setup(project,resource) if resource_setup else {}
        registered_meshes={}
        for index,role in enumerate(roles):
            key=role['id']
            if index:edit(op='layer.add',id=key)
            state=client.call('vfx.inspect',session_id=sid)['inspection']
            layer=next(row for row in state['layers']if row['id']==key)
            for module in layer['module_stack']:edit(op='module.remove',id=key,module_id=module['id'])
            edit(op='module.add',id=key,module_id='burst',type='INSTANT_BURST',x=0,y=0,z=0,value=1)
            meta=geometry[index];mesh=registered_meshes.get(meta['sha256'])
            if mesh is None:
                mesh=resource(op='resource.mesh',path=key+'.svxm',alias=key,max_vertices=meta['vertices'],max_indices=meta['indices'],basis='SOLUM_Y_UP')
                registered_meshes[meta['sha256']]=mesh
            master='solid_master'if role.get('material_profile')=='solid'else('dense_master'if key.startswith('dark')else'energy_master')
            master=custom_masters.get(key,master)
            derive_instance(project/master,project/(key+'_material'),dict(Gain=role['gain'],**role.get('material_parameters',{})))
            binding=resource(op='resource.material',path=key+'_material/program.svfxmat',alias=key+'_material')
            role['mesh_resource_id']=mesh['resource_id'];role['material_resource_id']=binding['resource_id']
        provenance=intent.get('provenance') if isinstance(intent,dict) else None
        resource(op='resources.save',path='resources.svfxpack',provenance=provenance or 'Original authored black/red slash; original procedural geometry and scalar flow texture; no donor artwork')
        resource(op='pack.open',path='resources.svfxpack')
        for role in roles:
            key=role['id'];edit(op='layer.mesh',id=key,mesh=role['mesh_resource_id'])
            edit(op='layer.texture',id=key,texture=white,columns=1,rows=1)
            edit(op='layer.renderer',id=key,renderer='MESH');edit(op='layer.space',id=key,space='WORLD');edit(op='layer.spawn',id=key,shape='POINT')
            edit(op='layer.emission',id=key,budget=1,lifetime=duration,radius=0);edit(op='layer.size',id=key,value=1)
            edit(op='material.color',id=key,r=1,g=1,b=1,a=1);edit(op='material.program',id=key,resource=role['material_resource_id'])
        edit(op='lighting.configure',**(lighting_config or dict(r=1,g=.015,b=.03,intensity=1000)))
        compiled=edit(op='construction.stages',sources=','.join(role['id']+'.stage.json'for role in roles))
        client.call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx')
        inspected=client.call('vfx.inspect',session_id=sid)
        client.call('vfx.close',session_id=sid)
        receipt=dict(status='GATE_B_COLD_AUTHORED_NATIVE_CAPTURE_PENDING',layers=len(roles),revision=rev,
            document_sha256=sha(project/'effect.svfx'),geometry=geometry,construction=compiled,inspection=inspected,gpu_executed=False)
        write_json(out/'PREPARE_RECEIPT.json',receipt)
        studio=out/'studio';studio.mkdir();shutil.copytree(project,studio/'slash')
        write_json(studio/'examples.json',dict(schema='solum.vfx.studio-review/v2',examples=[dict(id='slash',document_sha256=sha(project/'effect.svfx'),resource_pack='resources.svfxpack')]))
    finally:
        write_json(out/'PREPARE_TRANSCRIPT.json',client.rows);client.close()
    print(json.dumps(dict(status=receipt['status'],layers=len(roles),output=str(out))))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    prepare(parser.parse_args().output.resolve())
