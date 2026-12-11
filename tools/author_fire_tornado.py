#!/usr/bin/env python3
"""Cold authored Effekseer craft -> canonical SOLUM MCP/stage/material assets.

No Effekseer binary importer, CPU particle tick or new renderer. The saved GPU
programmes deform spatial ribbons and discrete world-space ember/smoke cards.
"""
import argparse
import copy
import hashlib
import json
import math
import shutil
import struct
from pathlib import Path

from author_black_red_slash import prepare, stage as schema_stage
from author_crimson_descent import runtime_collection
from prepare_vfx_recipe_gpu import Stage
from vfx_material_program import SCHEMA, build_program

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT/'.codex/skills/effekseer-vfx'
ROLES = [
    dict(id='soot', kind='smoke', count=22, color=[.16,.12,.09,.36], gain=1, birth=0),
    dict(id='outer_flame', kind='ribbon', phase=0, width=.42, color=[1,.105,.012,.77], gain=1.8, birth=0),
    dict(id='inner_flame', kind='ribbon', phase=2.4, width=.26, color=[1,.36,.045,.86], gain=2, birth=0),
    dict(id='flame_tongues', kind='flame', count=36, color=[1,.23,.025,.7], gain=1.65, birth=0),
    dict(id='ground_inflow', kind='ground', color=[1,.12,.009,.68], gain=1.2, birth=0),
    dict(id='embers', kind='ember', count=72, color=[1,.45,.085,1], gain=3.2, birth=0),
]

def mesh(role):
    vertices=[]; indices=[]
    def vertex(x,y,z,u,v):
        vertices.extend((x,y,z,u,v,0,0,1))
    if role['kind']=='ribbon':
        for i in range(97):
            for side in (-1,1): vertex(side,i/96,0,i/96,(side+1)/2)
        for i in range(96):
            b=i*2; indices.extend((b,b+2,b+1,b+1,b+2,b+3))
    else:
        for i in range(role.get('count',1)):
            b=len(vertices)//8
            for x,y,u,v in ((-1,-1,0,1),(1,-1,1,1),(-1,1,0,0),(1,1,1,0)):
                vertex(x,y,0,u,v)
            indices.extend(b+j for j in (0,1,2,2,1,3))
    n=len(vertices)//8
    data=b'SVXMESH2'+struct.pack('<4I',2,n,len(indices),8)
    data+=struct.pack('<%df'%len(vertices),*vertices)+struct.pack('<%dH'%len(indices),*indices)
    return data,dict(vertices=n,indices=len(indices),basis='SOLUM_Y_UP',shape=role['kind'],elements=role.get('count',1))

def programme(role):
    s=Stage()
    b=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base')
    uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    t=s.emit('FRAME_INPUT',source_field='time')
    def c(x):return s.c(x)
    def add(a,b,w=1):return s.bin('Add',a,b,w)
    def sub(a,b):return s.bin('Subtract',a,b)
    def mul(a,b,w=1):return s.bin('Mul',a,b,w)
    def sin(x):return s.emit('Numeric::Sine(Radians)',x)
    def cos(x):return s.emit('Numeric::Cosine(Radians)',x)
    def fract(x):return sub(x,s.emit('Numeric::Floor',x))
    def pack(*a):return s.emit('PACK',*a,width=len(a))
    kind=role['kind']; x=s.component(b,0);y=s.component(b,1)
    envelope=s.curve([[0,0],[.15,.12],[.55,1],[2.5,1],[2.9,.7],[3.4,0],[4,0]],t,0)
    growth=s.curve([[0,.08],[.5,.6],[.9,1],[2.8,1],[3.5,1.15],[4,1.2]],t,0)
    alpha=envelope
    if kind=='ribbon':
        h=s.component(uv,0)
        a=add(add(mul(h,c(14.3)),mul(t,c(-5.4))),c(role['phase']))
        wobble=mul(sin(add(mul(h,c(21)),mul(t,c(4)))),c(.10))
        radius=add(add(c(.17),mul(h,c(.78))),wobble)
        width=mul(c(role['width']),add(c(.35),mul(sin(mul(h,c(math.pi))),c(.65))))
        # Narrow base, broad upper funnel; ribbon width is vertical, not a tube.
        radius=mul(radius,growth)
        height=add(mul(h,mul(c(2.75),growth)),mul(x,width))
        position=pack(mul(cos(a),radius),add(c(.12),height),mul(sin(a),radius))
        alpha=mul(alpha,mul(s.clamp(mul(h,c(12)),0,1),s.clamp(mul(sub(c(1),h),c(8)),0,1)))
    elif kind=='ground':
        a=mul(t,c(-2.5));xx=sub(mul(x,cos(a)),mul(y,sin(a)));zz=add(mul(x,sin(a)),mul(y,cos(a)))
        scale=s.curve([[0,.1],[.3,1.3],[.8,1.55],[2.7,1.7],[3.4,1.9],[4,1.9]],t,0)
        position=pack(mul(xx,scale),c(.016),mul(zz,scale))
    else:
        i=s.emit('Util::ExecIndex',kind='int')
        i=s.emit('Numeric::Div',i,s.c(4,'int'),kind='int')
        i=s.emit('CAST',i,kind='float')
        phase=mul(i,c(.61803399))
        speed=.65 if kind=='smoke' else 1.2 if kind=='flame' else .8
        life=fract(add(mul(t,c(speed)),phase))
        a=add(add(mul(t,c(-4.8)),mul(i,c(2.399963))),mul(life,c(5.4)))
        radius=add(c(.18),mul(life,c(1.0 if kind!='ember' else 1.6)))
        rise=mul(life,c(3.0 if kind!='smoke' else 3.35))
        if kind=='smoke':
            radius=add(radius,c(.18));rise=add(rise,c(.3))
            alpha=mul(s.curve([[0,0],[.5,.2],[1.1,1],[3.05,1],[3.9,0],[4,0]],t,0),mul(sin(mul(life,c(math.pi))),c(.65)))
            scale=add(c(.16),mul(life,c(.44)))
        elif kind=='flame':
            alpha=mul(envelope,sin(mul(life,c(math.pi))))
            scale=add(c(.12),mul(life,c(.20)))
        else:
            alpha=mul(envelope,s.clamp(mul(sub(c(1),life),c(3)),0,1));scale=c(.018)
        radius=mul(radius,growth);rise=mul(rise,growth)
        center=pack(mul(cos(a),radius),add(c(.08),rise),mul(sin(a),radius))
        right=s.emit('FRAME_INPUT',width=3,source_field='viewRight')
        up=s.emit('FRAME_INPUT',width=3,source_field='viewUp')
        stretch=3.2 if kind=='ember' else 1.4 if kind=='flame' else 1
        local=add(mul(right,mul(x,scale),3),mul(up,mul(y,mul(scale,c(stretch))),3),3)
        position=add(center,local,3)
        if kind=='smoke':
            # 4x4 donated rolling-smoke atlas, each puff advances independently.
            frame=mul(life,c(13.999));whole=s.emit('Numeric::Floor',frame)
            row=s.emit('Numeric::Floor',s.bin('Div',whole,c(4)))
            col=sub(whole,mul(row,c(4)))
            uv=pack(s.bin('Div',add(s.component(uv,0),col),c(4)),s.bin('Div',add(s.component(uv,1),row),c(4)))
    color=pack(*[c(v) for v in role['color'][:3]],mul(alpha,c(role['color'][3])))
    p=schema_stage(dict(id=role['id'],birth=0,pitch=0,color=[1,1,1,1]))
    p['stages']['UPDATE']=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,'Mesh.Aux':c([0,0]),'Mesh.Controls':c([0,0,0,.1])})
    if kind in ('smoke','flame','ember'):
        for key,axis in (('viewRight','Right'),('viewUp','Up')):
            p['frame_inputs'][key]=dict(kind='float',width=3,units='SCALAR',keys=['SOLUM.View.'+axis+'Local.'+a for a in 'XYZ'])
    assert len(s.code)<512
    return p

def material(resource=None,dense=False,*,kind='ribbon'):
    nodes=[]
    def n(i,fn,params=None,**inputs):
        nodes.append(dict(id=i,function=fn,params=params or {},inputs={k:dict(node=v[0],channels=v[1]) if isinstance(v,tuple) else dict(node=v) for k,v in inputs.items()}));return i
    n('p','ParticleColor');n('uv','UV');n('gain','Parameter',dict(name='Gain',default=1))
    n('rgb','Multiply',a=('p','rgb'),b='gain')
    if resource:
        coord='uv'
        if kind=='ribbon':coord=n('pan','Pan',dict(speed=[-.7,0]),uv='uv')
        n('tex','Sample',dict(resource=resource,color_space='LINEAR_DATA',filter='LINEAR',wrap='REPEAT' if kind in ('ribbon','flame') else 'CLAMP'),uv=coord)
        n('alpha','Multiply',a=('p','a'),b=('tex','a'))
    else:
        n('half','Scalar',dict(value=.5));n('two','Scalar',dict(value=2))
        n('off','Subtract',a=('uv','r'),b='half');n('abs','Abs',value='off')
        n('wide','Multiply',a='abs',b='two');n('core','OneMinus',value='wide')
        n('alpha','Multiply',a=('p','a'),b='core')
    return dict(schema=SCHEMA,id='tornado_'+kind,blend='transparent' if kind=='smoke' else 'add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,outputs=dict(color=dict(node='rgb'),opacity=dict(node='alpha')))

def resources(project,register):
    texture_ids={}; records=[]
    for kind,name in [('ribbon','T_WispTrail01'),('smoke','T_SmokeSheet02'),('ground','T_Vortex01')]:
        source=SKILL/'assets/examples/textures'/(name+'.png')
        shutil.copyfile(source,project/source.name)
        texture_ids[kind]=register(op='resource.texture',path=source.name,alias=name,data=True,wrap='REPEAT' if kind=='ribbon' else 'CLAMP')['resource_id']
        records.append(dict(path=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),license='MIT',source='kanaworksai-hue/effekseer-vfx-skill@b0eea1085f2e3e0fa0b5cc77c58c9a845f0bec96'))
    shutil.copyfile(SKILL/'LICENSE',project/'DONOR_LICENSE.txt')
    for kind in ('ribbon','smoke','ground','flame','ember'):
        texture=texture_ids.get(kind,texture_ids['ribbon'] if kind=='flame' else None)
        build_program(material(texture,kind=kind),project/(kind+'_master'))
    (project/'donor_provenance.json').write_text(json.dumps(records,indent=2)+'\n')
    return {r['id']:r['kind']+'_master' for r in ROLES}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    roles=copy.deepcopy(ROLES)
    prepare(a.output.resolve(),roles=roles,duration=4,mesh_builder=mesh,stage_builder=programme,
        material_builder=material,resource_setup=resources,
        lighting_config=dict(r=1,g=.24,b=.045,intensity=1600),
        preview_overrides=dict(width=384,height=384,bloom=True,ambient_lux=100,receiver_lit=True),
        intent=dict(title='Cinder Vortex — fire tornado',
            provenance='Original spatial recipe and typed GPU stages;MIT Effekseer skill wisp/smoke/vortex textures',
            phases='0-.5s ground draw-in;.5-2.7s rising fiery vortex;2.7-4s fire extinction then smoke',
            limits='Discrete depth-distributed cards and deforming ribbons,not fluid simulation;no AAA acceptance'))
    project=a.output.resolve()/'projects/slash'
    # The existing diagnostic runner uses fixed legacy slot names. Only slash
    # carries this asset; smoke/fire remain untouched reference slots below.
    dest=a.output.resolve()/'studio_runtime';runtime_collection(project,dest)
    manifest=json.loads((dest/'examples.json').read_text());tornado=manifest['examples'][0];tornado['origin']=[0,.03,-1.4]
    refs=[]
    for slot in ('smoke','fire'):
        source=ROOT/'_work/vfx_studio_v2_spatial_projects'/slot
        shutil.copytree(source,dest/slot)
        refs.append(dict(id=slot,document_sha256=hashlib.sha256((dest/slot/'effect.svfx').read_bytes()).hexdigest()))
    manifest['examples']=refs+[tornado]
    assert len(list(dest.rglob('*')))<=128,'REVIEW_COLLECTION_BOUND'
    (dest/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')

if __name__=='__main__':main()
