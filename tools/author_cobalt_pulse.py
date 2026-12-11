#!/usr/bin/env python3
"""Original spatial art-skill trial through existing MCP/native owners.

Cold geometry/material authoring only,not another runtime. Retained original
mask is a resource,not a rendered effect or an offline ML generator.
"""
import argparse
import math
import shutil
import struct
from pathlib import Path
from author_black_red_slash import prepare, stage as stage_schema
from author_crimson_descent import runtime_collection
from prepare_vfx_recipe_gpu import Stage
from vfx_material_program import SCHEMA, build_program

ROOT=Path(__file__).resolve().parents[1]
MASK=ROOT/'_work/vfx_quality_pipeline_20261111_01/rune_assets/aura.png'
ROLES=[dict(id=k,kind=k,gain=g,birth=0,color=[1,1,1,1],pitch=0)for k,g in
    [('core',1),('shell',1),('coils',1),('sparks',1),('wave',1)]]


def mesh(role):
    kind=role['kind'];v=[];ix=[]
    def vertex(p,uv,n):v.extend((*p,*uv,*n))
    if kind in ('core','shell'):
        lat,lon=12,32;r=.40 if kind=='core' else .78
        for j in range(lat+1):
            phi=math.pi*j/lat
            for i in range(lon+1):
                a=math.tau*i/lon;n=(math.sin(phi)*math.cos(a),math.cos(phi),math.sin(phi)*math.sin(a))
                vertex(tuple(r*x for x in n),(i/lon,j/lat),n)
        for j in range(lat):
            for i in range(lon):
                k=j*(lon+1)+i
                if j:ix.extend((k,k+lon+1,k+1))
                if j<lat-1:ix.extend((k+1,k+lon+1,k+lon+2))
    elif kind=='coils':
        for strand in range(3):
            start=len(v)//8
            for i in range(97):
                t=i/96;a=t*math.tau*1.35+strand*math.tau/3
                radius=.85*(.85+.15*math.sin(t*math.pi));y=(t-.5)*1.5
                for side in (0,1):
                    width=.10*(.15+.85*math.sin(math.pi*t)**.6)
                    rr=radius+(side-.5)*width
                    vertex((rr*math.cos(a),y,rr*math.sin(a)),(t*2,side),(math.cos(a),0,math.sin(a)))
            for i in range(96):
                k=start+i*2;ix.extend((k,k+2,k+1,k+1,k+2,k+3))
    elif kind=='sparks':
        for i in range(48):
            y=1-2*(i+.5)/48;a=i*2.39996323;rr=math.sqrt(1-y*y)
            d=(math.cos(a)*rr,y,math.sin(a)*rr);speed=.7+(i%7)*.09
            side=(-math.sin(a)*.006,0,math.cos(a)*.006);start=len(v)//8
            for length,w,u,t in ((0,-1,0,0),(0,1,0,1),(.09,-1,1,0),(.09,1,1,1)):
                vertex(tuple(d[k]*(speed+length)+side[k]*w for k in range(3)),(u,t),d)
            ix.extend((start,start+2,start+1,start+1,start+2,start+3))
    else:
        n,cross=80,4
        for i in range(n+1):
            a=i*math.tau/n
            for j in range(cross+1):
                b=j*math.tau/cross;r=.9+math.cos(b)*.028
                vertex((r*math.cos(a),math.sin(b)*.028,r*math.sin(a)),(i/n,j/cross),(math.cos(a)*math.cos(b),math.sin(b),math.sin(a)*math.cos(b)))
        for i in range(n):
            for j in range(cross):
                k=i*(cross+1)+j;ix.extend((k,k+cross+1,k+1,k+1,k+cross+1,k+cross+2))
    count=len(v)//8
    raw=b'SVXMESH2'+struct.pack('<4I',2,count,len(ix),8)+struct.pack('<%df'%len(v),*v)+struct.pack('<%dH'%len(ix),*ix)
    return raw,dict(vertices=count,indices=len(ix),shape=kind,basis='SOLUM_Y_UP')


def programme(role):
    s=Stage();base=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base')
    uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV');t=s.emit('FRAME_INPUT',source_field='time')
    def mul(a,b):return s.bin('Mul',a,b)
    def add(a,b):return s.bin('Add',a,b)
    def sub(a,b):return s.bin('Subtract',a,b)
    k=role['kind'];x,y,z=[s.component(base,i)for i in range(3)]
    if k=='core':
        scale=s.curve([[0,.1],[.25,1],[.6,.9],[.78,.48],[.88,1.5],[1.12,.65],[1.6,0]],t,0)
        alpha=s.curve([[0,0],[.12,.75],[.65,.95],[.82,1],[1.12,.5],[1.6,0]],t,0)
    elif k=='shell':
        scale=s.curve([[0,.1],[.3,1],[.7,.8],[.86,1.15],[1.7,1.55],[2.3,1.7]],t,0)
        alpha=s.curve([[0,0],[.2,.25],[.7,.6],[.86,.9],[1.2,.55],[2.3,0]],t,0)
    elif k=='coils':
        scale=s.curve([[0,.6],[.25,1],[.74,.72],[.9,1.3],[1.65,1.6]],t,0)
        alpha=s.curve([[0,0],[.2,.75],[.7,1],[.95,.65],[1.65,0]],t,0)
    elif k=='sparks':
        age=s.bin('Max',sub(t,s.c(.84)),s.c(0));scale=add(s.c(.5),mul(age,s.c(2.4)))
        y=sub(y,mul(mul(age,age),s.c(.34)))
        alpha=s.curve([[0,0],[.82,0],[.87,1],[1.25,.8],[2.4,0]],t,0)
    else:
        scale=s.curve([[0,0],[.82,0],[.86,.5],[1.1,1.5],[1.6,2.5]],t,0)
        alpha=s.curve([[0,0],[.82,0],[.88,1],[1.12,.7],[1.6,0]],t,0)
    x,y,z=[mul(a,scale)for a in (x,y,z)]
    angle=mul(t,s.c(.6 if k!='coils'else-1.4))
    co=s.emit('Numeric::Cosine(Radians)',angle);si=s.emit('Numeric::Sine(Radians)',angle)
    x,z=sub(mul(x,co),mul(z,si)),add(mul(x,si),mul(z,co))
    position=s.emit('PACK',x,add(y,s.c(1.25)),z,width=3)
    color=s.emit('PACK',s.c(1),s.c(1),s.c(1),alpha,width=4)
    doc=stage_schema(dict(id=k,birth=0,pitch=0,color=[1,1,1,1]))
    doc['stages']['UPDATE']=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,
        'Mesh.Aux':s.c([0,0]),'Mesh.Controls':s.c([0,0,0,.1])})
    return doc


def material(resource,kind):
    nodes=[]
    def n(i,f,p=None,**links):
        nodes.append(dict(id=i,function=f,params=p or{},inputs={k:dict(node=v[0],channels=v[1])if isinstance(v,tuple)else dict(node=v)for k,v in links.items()}));return i
    n('uv','UV');n('flow','Pan',dict(speed=[.08,-.12]),uv='uv')
    n('image','Sample',dict(resource=resource,color_space='LINEAR_DATA',filter='TRILINEAR',wrap='REPEAT'),uv='flow')
    n('particle','ParticleColor');n('gain','Parameter',dict(name='Gain',default=1))
    n('detailpow','Scalar',dict(value=2.4));n('detail','Power',a=('image','r'),b='detailpow')
    n('base','Color',dict(value=[.006,.025,.16] if kind=='core'else[.008,.09,.55]))
    n('hot','Color',dict(value=[.15,1.5,3.2]if kind!='sparks'else[2.0,.55,.045]))
    n('color','Mix',a='base',b='hot',weight='detail')
    if kind=='core':
        n('floor','Scalar',dict(value=.72));n('weight','Scalar',dict(value=.22))
        n('coverage','Multiply',a=('image','r'),b='weight');n('mass','Add',a='floor',b='coverage');mask='mass'
    elif kind=='shell':
        n('cut','Scalar',dict(value=.18));n('eroded','Subtract',a=('image','r'),b='cut')
        n('zero','Scalar',dict(value=0));n('one','Scalar',dict(value=1));n('mass','Clamp',value='eroded',min='zero',max='one');mask='mass'
    elif kind in ('coils','wave'):
        n('half','Scalar',dict(value=.5));n('two','Scalar',dict(value=2))
        n('offset','Subtract',a=('uv','g'),b='half');n('across','Multiply',a='offset',b='two')
        n('edgeabs','Abs',value='across');n('edge','OneMinus',value='edgeabs')
        n('mass','Multiply',a='detail',b='edge');mask='mass'
    else:
        n('one','Scalar',dict(value=1));mask='one'
    n('rgb','Multiply',a='hot'if kind=='sparks'else'color',b='gain');n('opacity','Multiply',a=mask,b=('particle','a'))
    return dict(schema=SCHEMA,id='cobalt_'+kind,blend='transparent'if kind=='core'else'add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,
        outputs=dict(color=dict(node='rgb'),opacity=dict(node='opacity')))


def resources(project,register):
    shutil.copyfile(MASK,project/'density.png')
    rid=register(op='resource.texture',path='density.png',alias='cobalt_density',data=True,wrap='REPEAT')['resource_id']
    masters={}
    for role in ROLES:
        name=role['kind']+'_master';build_program(material(rid,role['kind']),project/name);masters[role['id']]=name
    return masters


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    prepare(a.output.resolve(),roles=[dict(x)for x in ROLES],duration=3,mesh_builder=mesh,stage_builder=programme,
        resource_setup=resources,preview_overrides=dict(width=480,height=480,bloom=True,ambient_lux=900,receiver_lit=True,
            origin=[0,.03,0],camera=[2.3,2.35,4.4,0,1.2,0,0,1,0]),lighting_config=dict(r=.05,g=.3,b=1,intensity=1500),
        intent=dict(title='Cobalt pulse',provenance='Original procedural geometry;retained original generated grayscale mask;no donor effect playback',
            brief='Floating cobalt mass contracts then releases one spatial pulse;cyan filaments carry tension,gold sparks accent the release,ring and residue decay coherently.',
            representations='Real3Dmesh surfaces and explicit spatial streak geometry;notfluidvolume,notflipbook.',
            phases='gather0-.7,compression.7-.84,release.84-1.12,decay1.12-2.4',
            acceptance='visible primary mass,coherent timed release,spatial arcs,no whole-frame white clipping or checker/stipple;user art verdict required'))
    runtime_collection(a.output.resolve()/'projects/slash',a.output.resolve()/'studio_runtime')


if __name__=='__main__':main()
