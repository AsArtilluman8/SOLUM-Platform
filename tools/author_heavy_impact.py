#!/usr/bin/env python3
"""Original five-role Art Kit fixture over existing MCP, typed C++ GPU and Filament.

All generation is cold asset work. No named-effect runtime or CPU particle tick.
Rock/dust groups share a mesh draw, but retain per-element GPU trajectories.
"""
import argparse
import math
import random
import shutil
import struct
from pathlib import Path
from author_black_red_slash import prepare
from author_crimson_descent import runtime_collection
from prepare_vfx_recipe_gpu import Stage
from vfx_material_program import build_program, SCHEMA, SURFACE_SCHEMA

ROOT=Path(__file__).resolve().parents[1]
ROLES=[dict(id=name,shape=name,birth=birth,gain=1,color=color,count=count)
       for name,birth,color,count in (
           ('blade',0,[.23,.26,.29,1],1),
           ('fragments',.55,[1,1,1,1],12),
           ('dust',.56,[.28,.22,.15,.55],24),
           ('contact',.55,[1,.045,.012,.75],1),
           ('surface',.55,[.065,.042,.025,1],1))]

def mesh(role):
    """Flat-normal volumes, individual billboards, or surface geometry; no crossed sheets."""
    vertices=[];indices=[];shape=role['shape'];rng=random.Random(671)
    def triangle(a,b,c,uvs=((0,0),(1,0),(.5,1))):
        u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
        n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
        length=math.sqrt(sum(x*x for x in n));assert length>1e-8
        for p,uv in zip((a,b,c),uvs):
            indices.append(len(vertices)//8);vertices.extend((*p,*uv,*(x/length for x in n)))
    if shape in ('dust','contact'):
        for i in range(role['count']):
            triangle((-1,-1,0),(1,-1,0),(1,1,0),((0,1),(1,1),(1,0)))
            triangle((-1,-1,0),(1,1,0),(-1,1,0),((0,1),(1,0),(0,0)))
        role['per']=6
    elif shape=='fragments':
        t=(1+math.sqrt(5))/2
        p=[(-1,t,0),(1,t,0),(-1,-t,0),(1,-t,0),(0,-1,t),(0,1,t),(0,-1,-t),(0,1,-t),(t,0,-1),(t,0,1),(-t,0,-1),(-t,0,1)]
        faces=[(0,11,5),(0,5,1),(0,1,7),(0,7,10),(0,10,11),(1,5,9),(5,11,4),(11,10,2),(10,7,6),(7,1,8),(3,9,4),(3,4,2),(3,2,6),(3,6,8),(3,8,9),(4,9,5),(2,4,11),(6,2,10),(8,6,7),(9,8,1)]
        for i in range(role['count']):
            axes=[rng.uniform(.55,1.25) for _ in range(3)]
            points=[[x*axes[j]*rng.uniform(.82,1.15)/t for j,x in enumerate(point)] for point in p]
            for f in faces:
                a,b,c=[points[j] for j in f]
                def midpoint(x,y):return [(x[j]+y[j])*.54 for j in range(3)]
                ab,bc,ca=midpoint(a,b),midpoint(b,c),midpoint(c,a)
                for tri in ((a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)):
                    uvs=[]
                    for x,y,z in tri:
                        length=math.sqrt(x*x+y*y+z*z)
                        uvs.append((math.atan2(z,x)/math.tau+.5,math.acos(max(-1,min(1,y/length)))/math.pi))
                    # Keep UV interpolation on the same side of the longitude seam.
                    if max(u[0] for u in uvs)-min(u[0] for u in uvs)>.5:
                        uvs=[(u+1 if u<.5 else u,v) for u,v in uvs]
                    triangle(*tri,uvs=uvs)
        role['per']=240
    elif shape=='blade':
        # A tapered bevelled blade, not a glowing tube; tip is at contact origin.
        points=[(0,0,0),(-.17,.55,0),(-.13,1.65,0),(.13,1.65,0),(.17,.55,0),(0,.6,.075),(0,1.65,.05),(0,.6,-.075),(0,1.65,-.05)]
        for f in ((0,1,5),(1,2,6),(1,6,5),(0,5,4),(4,5,6),(4,6,3),(2,3,6),
                  (0,7,1),(1,8,2),(1,7,8),(0,4,7),(4,8,7),(4,3,8),(2,8,3)):
            triangle(*(points[j] for j in f))
        role['per']=len(indices)
    else:
        for i in range(32):
            a=i*math.tau/32;b=(i+1)*math.tau/32
            r1=1+.11*math.sin(i*7.31);r2=1+.11*math.sin((i+1)*7.31)
            triangle((0,0,0),(math.cos(b)*r2,0,math.sin(b)*r2),(math.cos(a)*r1,0,math.sin(a)*r1))
        role['per']=len(indices)
    n=len(vertices)//8
    payload=b'SVXMESH2'+struct.pack('<4I',2,n,len(indices),8)+struct.pack('<%df'%len(vertices),*vertices)+struct.pack('<%dH'%len(indices),*indices)
    return payload,dict(vertices=n,indices=len(indices),shape=shape,basis='SOLUM_Y_UP',elements=role['count'])

def programme(role):
    s=Stage();base=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base')
    normal=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Normal')
    uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    time=s.emit('FRAME_INPUT',source_field='time');raw=s.bin('Subtract',time,s.c(role['birth']));age=s.clamp(raw,0,3)
    def mul(a,b,w=1):return s.bin('Mul',a,b,w)
    def add(a,b,w=1):return s.bin('Add',a,b,w)
    def sub(a,b):return s.bin('Subtract',a,b)
    def trig(op,x):return s.emit('Numeric::'+op+'(Radians)',x)
    index=s.emit('Util::ExecIndex',kind='int');group=s.emit('Numeric::Div',index,s.c(role['per'],'int'),kind='int')
    # Explicit numeric conversion,not bit reinterpretation.
    group=s.emit('CAST',group,width=1,kind='float')
    angle=mul(group,s.c(2.399963));sn=trig('Sine',angle);cs=trig('Cosine',angle)
    variance=add(s.c(.5),mul(trig('Sine',mul(group,s.c(4.13))),s.c(.5)))
    shape=role['shape'];alpha=s.c(1);transformed=base;worldnormal=normal;center=s.c([0,0,0]);scale=s.c(1)
    if shape=='blade':
        theta=s.curve([[0,-1.4],[.3,-1.1],[.55,.12],[.65,.17],[2.5,.17]],time,0)
        si=trig('Sine',theta);co=trig('Cosine',theta)
        def rotate(v):
            x,y,z=[s.component(v,i) for i in range(3)]
            return s.emit('PACK',sub(mul(x,co),mul(y,si)),add(mul(x,si),mul(y,co)),z,width=3)
        transformed=rotate(base);worldnormal=rotate(normal)
        center=s.emit('PACK',s.c(0),s.curve([[0,.9],[.32,.65],[.55,.015],[2.5,.015]],time,0),s.c(0),width=3)
    elif shape=='fragments':
        speed=add(s.c(1.05),mul(variance,s.c(2.25)));radial=mul(speed,age)
        height=s.bin('Max',s.c(.04),sub(mul(add(s.c(2.4),variance),age),mul(s.c(4.905),mul(age,age))))
        center=s.emit('PACK',mul(cs,radial),height,mul(sn,radial),width=3)
        scale=add(s.c(.035),mul(variance,s.c(.13)))
        alpha=s.curve([[0,0],[.015,1],[1.1,1],[1.65,0]],raw,0)
        # Opaque lit geometry cannot disappear through alpha blending.
        scale=mul(scale,alpha)
    elif shape in ('dust','contact'):
        if shape=='dust':
            radial=mul(add(s.c(.3),mul(variance,s.c(1.6))),sub(s.c(1),s.emit('Numeric::Exp',mul(s.c(-1.8),age))))
            center=s.emit('PACK',mul(cs,radial),add(s.c(.15),mul(age,add(s.c(.08),mul(variance,s.c(.2))))),mul(sn,radial),width=3)
            scale=mul(add(s.c(.18),mul(variance,s.c(.22))),add(s.c(.4),mul(age,s.c(1.2))))
            alpha=s.curve([[0,0],[.08,.7],[.35,.6],[1.1,.3],[2.1,0]],raw,0)
        else:
            center=s.c([0,.08,0]);scale=s.curve([[0,0],[.015,.28],[.07,.36],[.16,0]],raw,0)
        right=s.emit('FRAME_INPUT',width=3,source_field='viewRight');up=s.emit('FRAME_INPUT',width=3,source_field='viewUp')
        transformed=add(mul(right,s.component(base,0),3),mul(up,s.component(base,1),3),3)
        worldnormal=s.emit('Vector3::Cross',right,up,width=3)
    else:
        center=s.c([0,.006,0]);scale=s.curve([[0,0],[.03,.24],[.35,.7],[2.5,.7]],raw,0)
        alpha=s.curve([[0,0],[.03,1],[1.4,.85],[2.5,0]],raw,0)
    position=add(center,mul(transformed,scale,3),3)
    # Analytic no-normal-map frame. Rotate normals with vertices; keep antipodal fallback.
    nx,ny,nz=[s.component(worldnormal,i) for i in range(3)]
    quat=s.emit('PACK',mul(ny,s.c(-1)),nx,s.c(0),add(s.c(1),nz),width=4)
    quat=s.emit('SELECT',s.emit('CMP_LT',nz,s.c(-.999999),kind='bool'),s.c([1,0,0,0]),quat,width=4)
    quat=s.emit('NORMALIZE',quat,width=4)
    color=s.emit('PACK',*[s.c(c) for c in role['color'][:3]],mul(alpha,s.c(role['color'][3])),width=4)
    attrs={k:dict(kind='float',width=len(v),initial=v) for k,v in {
        'Mesh.Base':[0,0,0],'Mesh.Normal':[0,0,1],'Mesh.UV':[0,0],
        'Mesh.Position':[0,0,0],'Mesh.Color':[1,1,1,0],'Mesh.Tangent':[0,0,0,1]}.items()}
    inputs=dict(time=dict(kind='float',width=1,units='SECONDS',keys=['Engine.GameTime']))
    if shape in ('dust','contact'):
        for key,axis in (('viewRight','Right'),('viewUp','Up')):
            inputs[key]=dict(kind='float',width=3,units='SCALAR',keys=['SOLUM.View.'+axis+'Local.'+c for c in 'XYZ'])
    assert len(s.code)<512
    return dict(schema='solum.vfx.stage-programme/v1',id='kit_'+shape,units='SOLUM_Y_UP_METRES_SECONDS',
        execution_profile='FIXED_POPULATION_ACCEPTED_SEQUENCE_V1',functions={},attributes=attrs,frame_inputs=inputs,
        ports=dict(domain='MESH_VERTICES',space='LOCAL',inputs={'Mesh.Base':'POSITION','Mesh.Normal':'NORMAL','Mesh.UV':'UV0'},
            outputs={'POSITION':'Mesh.Position','UV0':'Mesh.UV','COLOR':'Mesh.Color','TANGENTS':'Mesh.Tangent'}),
        stages=dict(UPDATE=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,'Mesh.Tangent':quat})))

def material(texture=None,contact=False,dust=False,albedo=None,metallic=0,roughness=None,translucent=False):
    nodes=[]
    def n(i,f,p=None,**links):
        nodes.append(dict(id=i,function=f,params=p or {},inputs={k:dict(node=v[0],channels=v[1]) if isinstance(v,tuple) else dict(node=v) for k,v in links.items()}))
        return i
    n('particle','ParticleColor');n('gain','Parameter',dict(name='Gain',default=1))
    n('rgb','Multiply',a=('particle','rgb'),b='gain');alpha=('particle','a')
    rgb='rgb'
    if albedo:
        n('albedo_uv','UV');n('albedo','Sample',dict(resource=albedo,color_space='SRGB_COLOR',filter='LINEAR',wrap='REPEAT'),uv='albedo_uv')
        n('textured_rgb','Multiply',a='rgb',b=('albedo','rgb'));rgb='textured_rgb'
    if texture:
        n('uv','UV');n('sample','Sample',dict(resource=texture,color_space='LINEAR_DATA',filter='LINEAR',wrap='CLAMP'),uv='uv')
        n('opacity','Multiply',a=alpha,b=('sample','a'));alpha='opacity'
    if contact:
        outputs=dict(color=dict(node='rgb'),opacity=dict(node=alpha) if isinstance(alpha,str) else dict(node=alpha[0],channels=alpha[1]))
        return dict(schema=SCHEMA,id='kit_contact',blend='add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,outputs=outputs)
    n('zero','Color',dict(value=[0,0,0]));n('roughness','Parameter',dict(name='Roughness',default=roughness if roughness is not None else .96 if dust else .72));n('metallic','Parameter',dict(name='Metallic',default=metallic));n('specular','Scalar',dict(value=.5))
    outputs={k:dict(node=v) for k,v in dict(base_color=rgb,emissive='zero',roughness='roughness',metallic='metallic',specular='specular').items()}
    outputs['opacity']=dict(node=alpha) if isinstance(alpha,str) else dict(node=alpha[0],channels=alpha[1])
    return dict(schema=SURFACE_SCHEMA,id='kit_surface',shading='lit',blend='transparent' if dust or translucent else 'opaque',
        color_contract='LINEAR_SURFACE_EMISSION_RELATIVE',nodes=nodes,outputs=outputs)

def resources(project,register):
    from author_demonic_descent import DONORS
    from author_black_red_slash import sha
    ids={}
    for key in ('smoke','hit'):
        name,pin=DONORS[key];source=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero'/name
        assert sha(source)==pin,'CC0_RESOURCE_DRIFT'
        shutil.copyfile(source,project/name)
        ids[key]=register(op='resource.texture',path=name,alias='kit_'+key,data=True,wrap='CLAMP')['resource_id']
    build_program(material(ids['smoke'],dust=True),project/'dust_master')
    build_program(material(ids['hit'],contact=True),project/'contact_master')
    source=ROOT/'_work/vfx_quality_pipeline_20261111_01/references/rock_01_diff_1k.png'
    assert sha(source)=='60404f5c3e505db17fc6501b3d0045e7aa6516e0baf08e81487f9a008a9c1dac','ROCK_RESOURCE_DRIFT'
    shutil.copyfile(source,project/source.name)
    rock=register(op='resource.texture',path=source.name,alias='rock_albedo',data=False,wrap='REPEAT')['resource_id']
    white=register(op='resource.texture',path='white.png',alias='metal_albedo',data=False,wrap='REPEAT')['resource_id']
    rock_program=build_program(material(albedo=rock),project/'rock_master')
    blade_program=build_program(material(albedo=white),project/'blade_master')
    assert rock_program['binary_sha256']==blade_program['binary_sha256'],'OPAQUE_PROGRAM_REUSE_REQUIRED'
    build_program(material(translucent=True),project/'surface_master')
    return dict(dust='dust_master',contact='contact_master',fragments='rock_master',blade='blade_master',surface='surface_master')

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    roles=[dict(r) for r in ROLES]
    next(r for r in roles if r['id']=='blade')['material_parameters']=dict(Metallic=.8,Roughness=.28)
    prepare(a.output.resolve(),roles=roles,duration=3,mesh_builder=mesh,stage_builder=programme,
        material_builder=lambda *args:material(),resource_setup=resources,lighting_config=dict(r=1,g=.87,b=.73,intensity=1500),preview_overrides=dict(width=512,height=512,bloom=False,ambient_lux=3500,receiver_lit=True,origin=[0,.03,0]),
        intent=dict(title='Heavy Sword Ground Impact — component validity candidate',
            provenance='Original volume meshes and typed programmes;Effekseer EffectMaterials CC0 pinned8bf8edfedb51ac09af3d4cf788cb81746ea75a82 masks;Poly Haven rock_01 CC0 albedo,Powered by Poly Haven',
            limitations='Dust uses discrete camera-facing depth-distributed cards,not fluid or raymarched volume;surface patch is not terrain deformation;no artistic acceptance'))
    runtime_collection(a.output.resolve()/'projects/slash',a.output.resolve()/'studio_runtime')

if __name__=='__main__':main()
