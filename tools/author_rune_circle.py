#!/usr/bin/env python3
"""User rune-circle fixture: ground rotation vs stationary bands with UV transport.
Cold authoring only; existing MCP -> typed C++GPU -> Filament, no named runtime.
"""
import argparse
import math
import shutil
import struct
from pathlib import Path
from author_black_red_slash import prepare, stage as schema
from author_crimson_descent import runtime_collection
from prepare_vfx_recipe_gpu import Stage
from vfx_material_program import build_program, SCHEMA
from vfx_mesh_shapes import revolved_shell

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'_work/vfx_quality_pipeline_20261111_01/rune_assets'
ROLES=[dict(id='ground',kind='ground',gain=1),dict(id='band_a',kind='band',slope=1,gain=1),
       dict(id='band_b',kind='band',slope=-1,gain=1),dict(id='aura',kind='aura',gain=1.8)]

def mesh(role):
    if role['kind']=='aura':return revolved_shell(radius=1.54,height=1.15,segments=48,axial_segments=12,
        profile=[[0,1],[.2,.96],[.55,.68],[1,.12]],twist=.5)
    v=[];ix=[]
    if role['kind']=='ground':
        for x,z,u,w in ((-1.7,-1.7,0,0),(1.7,-1.7,1,0),(1.7,1.7,1,1),(-1.7,1.7,0,1)):
            v.extend((x,.0007,z,u,w,0,1,0))
        ix=[0,2,1,0,3,2]
    else:
        sign=role['slope'];q=math.sqrt(.5);center=1.55*q+.12
        for i in range(129):
            a=i*math.tau/128
            for side in (0,1):
                r=1.55;x=r*math.cos(a);w=(side-.5)*.30
                # Belt width follows the plane normal,NOT the radial direction:
                # a 90-degree cross-section roll around the circular tangent.
                # The path remains fixed; only the glyph UVs travel around it.
                v.extend((q*x+sign*q*w,center+sign*q*x-q*w,r*math.sin(a),
                          i/128*6,side,q*math.cos(a),sign*q*math.cos(a),math.sin(a)))
        for i in range(128):
            k=i*2;ix.extend((k,k+2,k+1,k+1,k+2,k+3))
    n=len(v)//8
    return b'SVXMESH2'+struct.pack('<4I',2,n,len(ix),8)+struct.pack('<%df'%len(v),*v)+struct.pack('<%dH'%len(ix),*ix),dict(vertices=n,indices=len(ix),shape=role['kind'],basis='SOLUM_Y_UP')

def programme(role):
    s=Stage();b=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base');uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    t=s.emit('FRAME_INPUT',source_field='time');x,y,z=[s.component(b,i) for i in range(3)]
    def mul(a,b):return s.bin('Mul',a,b)
    def add(a,b):return s.bin('Add',a,b)
    def sub(a,b):return s.bin('Subtract',a,b)
    if role['kind']=='ground':
        a=mul(t,s.c(.62));si=s.emit('Numeric::Sine(Radians)',a);co=s.emit('Numeric::Cosine(Radians)',a)
        x,z=sub(mul(x,co),mul(z,si)),add(mul(x,si),mul(z,co))
    elif role['kind']=='aura':
        phase=add(mul(s.component(uv,0),s.c(7*math.tau)),mul(t,s.c(1.5)))
        bulge=add(s.c(1),mul(s.emit('Numeric::Sine(Radians)',phase),s.c(.035)))
        x,z=mul(x,bulge),mul(z,bulge)
    position=s.emit('PACK',x,y,z,width=3)
    alpha=s.curve([[0,0],[.25,1],[3.4,1],[4,0]],t,0)
    color=s.emit('PACK',s.c(1),s.c(1),s.c(1),alpha,width=4)
    doc=schema(dict(id=role['id'],birth=0,pitch=0,color=[1,1,1,1]))
    doc['stages']['UPDATE']=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,
        'Mesh.Aux':s.c([0,0]),'Mesh.Controls':s.c([0,0,0,.1])})
    return doc

def material(resource,kind):
    nodes=[]
    def n(i,f,p=None,**links):
        nodes.append(dict(id=i,function=f,params=p or{},inputs={k:dict(node=v[0],channels=v[1]) if isinstance(v,tuple) else dict(node=v) for k,v in links.items()}));return i
    n('uv','UV');coord='uv'
    if kind in ('band','aura'):coord=n('flow','Pan',dict(speed=[.7,0] if kind=='band' else [.09,-.18]),uv='uv')
    n('image','Sample',dict(resource=resource,color_space='LINEAR_DATA',filter='TRILINEAR',wrap='REPEAT' if kind!='ground' else 'CLAMP'),uv=coord)
    n('zero','Scalar',dict(value=0));n('one','Scalar',dict(value=1));n('cut','Scalar',dict(value=.035))
    n('coverage','Subtract',a=('image','r'),b='cut');n('mask','Clamp',value='coverage',min='zero',max='one')
    n('gain','Parameter',dict(name='Gain',default=1));n('particle','ParticleColor')
    if kind=='aura':
        n('fade','OneMinus',value=('uv','g'));n('fade2','Multiply',a='fade',b='fade');n('faded','Multiply',a='mask',b='fade2')
        n('strength','Scalar',dict(value=.85));n('soft','Multiply',a='faded',b='strength');mask='soft'
        n('color','Color',dict(value=[.025,.6,3.8]));rgb='color'
    else:
        n('blue','Color',dict(value=[.025,.27,2.3]));n('white','Color',dict(value=[2.0,2.3,2.6]))
        n('core_power','Scalar',dict(value=3));n('core','Power',a='mask',b='core_power')
        n('color','Mix',a='blue',b='white',weight='core');rgb='color';mask='mask'
        if kind=='band':
            n('half','Scalar',dict(value=.5));n('two','Scalar',dict(value=2));n('offset','Subtract',a=('uv','g'),b='half')
            n('abs','Abs',value='offset');n('edge','Multiply',a='abs',b='two');n('p','Scalar',dict(value=10))
            n('edgeglow','Power',a='edge',b='p');n('edgelevel','Scalar',dict(value=.22));n('rail','Multiply',a='edgeglow',b='edgelevel')
            n('widealpha','Add',a='mask',b='rail');mask='widealpha'
            n('bandcolor','Mix',a='blue',b='white',weight='core');rgb='bandcolor'
    n('rgb','Multiply',a=rgb,b='gain');n('alpha','Multiply',a=mask,b=('particle','a'))
    return dict(schema=SCHEMA,id='rune_'+kind,blend='add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,
        outputs=dict(color=dict(node='rgb'),opacity=dict(node='alpha')))

def resources(project,register):
    masters={}
    for kind,filename in (('ground','circle.png'),('band','glyph_band.png'),('aura','aura.png')):
        source=ART/filename;shutil.copyfile(source,project/filename)
        rid=register(op='resource.texture',path=filename,alias='rune_'+kind,data=True,wrap='CLAMP' if kind=='ground' else 'REPEAT')['resource_id']
        build_program(material(rid,kind),project/(kind+'_master'))
        for role in ROLES:
            if role['kind']==kind:masters[role['id']]=kind+'_master'
    return masters

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    # Default masters remain valid but all actual layers use the explicit custom masters.
    prepare(a.output.resolve(),roles=[dict(r) for r in ROLES],duration=4,mesh_builder=mesh,stage_builder=programme,
        resource_setup=resources,preview_overrides=dict(width=640,height=640,bloom=True,ambient_lux=2500,receiver_lit=True,origin=[0,.03,0],camera=[.5,3.7,6,0,1,0,0,1,0]),
        lighting_config=dict(r=.12,g=.4,b=1,intensity=1800),
        intent=dict(title='Blue rune circle with two stationary crossing conveyor glyph bands',
            provenance='Original imagegen masks and procedural geometry;no external artwork',
            motion='Ground rigid clockwise rotation;verticalbandverticesSTATIC,texturePanonly;mesh-shellauraNOTfluidsimulation',
            surface='ReceiverY=.03,groundbias=.0007m,notfloatingplane'))
    runtime_collection(a.output.resolve()/'projects/slash',a.output.resolve()/'studio_runtime')

if __name__=='__main__':main()
