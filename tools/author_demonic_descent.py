#!/usr/bin/env python3
"""Resource-led original combat asset; existing typed/native/MCP execution only."""
import argparse,hashlib,math,shutil,struct
from pathlib import Path
from author_crimson_descent import ROLES as PREVIOUS,mesh as base_mesh,programme as base_programme,combat_material,runtime_collection
from author_black_red_slash import prepare,stage as stage_schema
from prepare_vfx_recipe_gpu import Stage
from vfx_material_program import SCHEMA,build_program

ROOT=Path(__file__).resolve().parents[1]
ROLES=[dict(r) for r in PREVIOUS if r['id'] in ('attacker','target','edge_1','edge_2','edge_3','plunge','shock_ring','embers','dash_wake')]
for r in ROLES:
    if r['shape']=='cut':r.update(width=.42 if r['id']!='dash_wake' else .26,gain=4)
    if r['id']=='embers':r['gain']=5
ROLES += [dict(id='impact_hit',shape='hit',birth=0,gain=5,color=[1,.11,.08,1]),
          dict(id='dark_vapour',shape='smoke',birth=2.4,gain=1,color=[.014,.002,.009,.85]),
          dict(id='ground_scar',shape='scar',birth=2.48,gain=2,color=[.48,.008,.012,1])]
DONORS={
 'hit':('effekseer_cc0_hit.png','ba4b90ba6965184f877677f8644e8998bab82727b76eae64b1dfaa5532c72347'),
 'smoke':('effekseer_cc0_smoke01.png','64a51c25792abd6f2082a29319beb87cc0ab0e67d20b8c5b5595c58359ddc442'),
 'trail':('effekseer_cc0_trail03.png','0288679eadf6ce398a8703c5848e0f8a17714cd3a2f5ccc16152d116434aa0ba')}

def packed(vertices,indices,shape):
    n=len(vertices)//8
    return b'SVXMESH2'+struct.pack('<4I',2,n,len(indices),8)+struct.pack('<%df'%len(vertices),*vertices)+struct.pack('<%dH'%len(indices),*indices),dict(vertices=n,indices=len(indices),shape=shape,basis='SOLUM_Y_UP')

def mesh(role):
    if role['shape'] not in ('hit','smoke','scar'):return base_mesh(role)
    v=[];ix=[]
    if role['shape']=='scar':
        # Actual thin branched surface geometry, NOT a deferred/projected decal.
        for branch in range(11):
            angle=branch*2.399963;points=[(0,0)]
            for k in range(1,6):
                a=angle+.15*math.sin(k*5+branch);radius=k*.21*(.8+.15*math.sin(branch))
                points.append((math.sin(a)*radius,math.cos(a)*radius))
            for k in range(5):
                x,z=points[k];xx,zz=points[k+1];w=.022*(1-k/6);base=len(v)//8
                dx,dz=xx-x,zz-z;length=math.hypot(dx,dz);nx,nz=-dz/length*w,dx/length*w
                for px,pz,u,y in [(x+nx,z+nz,0,0),(x-nx,z-nz,0,1),(xx+nx,zz+nz,1,0),(xx-nx,zz-nz,1,1)]:v.extend((px,-.165,pz,u,y,0,1,0))
                ix.extend(base+i for i in (0,2,1,1,2,3))
    else:
        for plane in range(3):
            angle=plane*math.pi/3;base=len(v)//8
            for x,y,u,w in [(-1,-1,0,1),(1,-1,1,1),(-1,1,0,0),(1,1,1,0)]:
                v.extend((x*math.cos(angle),y,x*math.sin(angle),u,w,-math.sin(angle),0,math.cos(angle)))
            ix.extend(base+i for i in (0,1,2,2,1,3))
    return packed(v,ix,role['shape'].upper())

def programme(role):
    if role['shape'] not in ('hit','smoke','scar'):return base_programme(role)
    s=Stage();b=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base');uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    t=s.emit('FRAME_INPUT',source_field='time');age=s.bin('Subtract',t,s.c(role['birth']))
    def mul(a,b):return s.bin('Mul',a,b)
    def add(a,b):return s.bin('Add',a,b)
    if role['shape']=='hit':
        scale=s.curve([[0,0],[.74,0],[.78,.24],[.85,.6],[1.04,0],[1.16,0],[1.2,.3],[1.28,.65],[1.46,0],[1.58,0],[1.62,.35],[1.7,.7],[1.9,0],[2.45,0],[2.49,.5],[2.57,1.05],[2.85,0],[4,0]],t,0)
        alpha=s.clamp(mul(scale,s.c(8)),0,1)
        center=s.curve([[0,[0,1.15,0]],[2.15,[0,1.15,0]],[2.46,[0,.23,0]],[4,[0,.23,0]]],t,[0,1,0])
    elif role['shape']=='smoke':
        scale=s.curve([[0,.15],[.18,.7],[.8,1.1],[1.6,1.3]],age,0)
        alpha=s.curve([[0,0],[.09,.8],[.65,.7],[1.6,0]],age,0)
        center=s.emit('PACK',s.c(0),add(s.c(.4),mul(s.clamp(age,0,1.6),s.c(.25))),s.c(0),width=3)
    else:
        scale=s.c(1);alpha=s.curve([[0,0],[.025,1],[.7,.95],[1.5,.2]],age,0);center=s.c([0,.18,0])
    position=s.bin('Add',s.bin('Mul',b,scale,width=3),center,width=3)
    color=s.emit('PACK',*[s.c(c) for c in role['color'][:3]],mul(alpha,s.c(role['color'][3])),width=4)
    aux=s.c([0,0]);controls=s.c([0,0,0,.1]);p=stage_schema(dict(id=role['id'],birth=0,pitch=0,color=[1,1,1,1]))
    p['stages']['UPDATE']=dict(instructions=s.code,fields={'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,'Mesh.Aux':aux,'Mesh.Controls':controls})
    assert len(s.code)<512
    return p

def textured(resource,smoke=False,slash=False):
    nodes=[]
    def n(i,fn,p=None,**inputs):nodes.append(dict(id=i,function=fn,params=p or {},inputs={k:dict(node=x[0],channels=x[1]) if isinstance(x,tuple) else dict(node=x) for k,x in inputs.items()}))
    n('p','ParticleColor');n('uv','UV');n('sample','Sample',dict(resource=resource,color_space='LINEAR_DATA',filter='LINEAR',wrap='CLAMP'),uv='uv')
    n('gain','Parameter',dict(name='Gain',default=1));n('rgb','Multiply',a=('p','rgb'),b='gain')
    n('alpha','Multiply',a=('p','a'),b=('sample','a'))
    color='rgb'
    if slash:
        n('half','Scalar',dict(value=.5));n('two','Scalar',dict(value=2));n('off','Subtract',a=('uv','g'),b='half');n('abs','Abs',value='off');n('wide','Multiply',a='abs',b='two');n('core','OneMinus',value='wide');n('power','Scalar',dict(value=5));n('hot','Power',a='core',b='power');n('black','Color',dict(value=[.002,.0002,.001]));n('mix','Mix',a='black',b='rgb',weight='hot');color='mix'
    return dict(schema=SCHEMA,id='textured_energy',blend='transparent' if smoke or slash else 'add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,outputs=dict(color=dict(node=color),opacity=dict(node='alpha')))

def resources(project,register):
    ids={}
    for key,(name,pin) in DONORS.items():
        source=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero'/name
        if hashlib.sha256(source.read_bytes()).hexdigest()!=pin:raise ValueError('DONOR_SHA_MISMATCH:'+key)
        shutil.copyfile(source,project/name)
        ids[key]=register(op='resource.texture',path=name,alias='donor_'+key,data=True,wrap='CLAMP')['resource_id']
        build_program(textured(ids[key],smoke=key=='smoke',slash=key=='trail'),project/(key+'_master'))
    return {r['id']:('hit_master' if r['shape']=='hit' else 'smoke_master' if r['shape']=='smoke' else 'trail_master') for r in ROLES if r['shape'] in ('hit','smoke','cut')}

def main():
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,required=True);out=a.parse_args().output.resolve()
    prepare(out,roles=ROLES,duration=4,stage_builder=programme,mesh_builder=mesh,material_builder=combat_material,resource_setup=resources,
        preview_overrides=dict(width=512,height=512),intent=dict(title='Demonic Descent resource revision',provenance='Effekseer EffectMaterials CC0 commit8bf8edfedb51ac09af3d4cf788cb81746ea75a82; packaged SHA-verified hit/smoke/trail',
        scope='Textured spatial cuts, four timed hit bursts, crossing smoke surfaces, ballistic embers, branched ground scar mesh; scar is NOT a projected decal',art_verdict='PENDING'))
    runtime_collection(out/'projects/slash',out/'studio_runtime')
if __name__=='__main__':main()
