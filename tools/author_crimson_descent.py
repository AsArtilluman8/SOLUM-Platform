#!/usr/bin/env python3
"""Original combat timeline, cold-authored via existing SOLUM MCP/GPU contracts.

No image reconstruction, CPU frame evaluator or effect-specific renderer. All
motion below becomes ordinary typed GPU instructions stored with the asset.
"""
import argparse
import json
import math
import struct
import shutil
from pathlib import Path
from author_black_red_slash import prepare, stage as stage_schema, material
from prepare_vfx_recipe_gpu import Stage
from vfx_mesh_shapes import arc_ribbon, revolved_shell

DURATION = 4
REFERENCE = 'https://www.pinterest.com/pin/667377238530580700/'

def runtime_collection(project, destination):
    """Existing host gets only runtime closure; editable masters stay at source.

    Native collection limit counts directories as well as files. Fourteen
    material instances otherwise exceed it with unneeded compiler intermediates.
    No admission limit is raised and no source/evidence is deleted.
    """
    destination.mkdir(parents=True,exist_ok=False)
    shutil.copytree(project,destination/'slash',ignore=shutil.ignore_patterns(
        '*_master','functions.json','receipt.json','program.mat','.vfx-authoring-owner.lock'))
    from author_black_red_slash import sha,write_json
    write_json(destination/'examples.json',dict(schema='solum.vfx.studio-review/v2',examples=[
        dict(id='slash',document_sha256=sha(project/'effect.svfx'),resource_pack='resources.svfxpack')]))
    entries=list(destination.rglob('*'))
    if len(entries)>128:raise ValueError('NATIVE_COLLECTION_STILL_OVER_BUDGET')
ROLES = [
    dict(id='attacker', shape='sphere', color=[.72,.025,.045,1], gain=1, birth=0, material_profile='solid'),
    dict(id='target', shape='sphere', color=[.28,.36,.48,1], gain=1, birth=0, material_profile='solid'),
]
for number, birth, pitch, yaw in [(1,.72,.8,-.5),(2,1.12,-.95,.7),(3,1.55,1.4,-.2)]:
    for dark in (True,False):
        ROLES.append(dict(id=('dark_' if dark else 'edge_')+str(number),shape='cut',
            color=[.004,.001,.004,.98] if dark else [3.8,.035,.08,.96],gain=1,
            birth=birth,life=.56,pitch=pitch,yaw=yaw,width=.32 if dark else .065))
ROLES += [
    dict(id='plunge',shape='cut',birth=2.12,life=.46,pitch=1.53,yaw=.2,width=.16,color=[2.4,.01,.03,.9],gain=1),
    dict(id='dark_ground',shape='ring',birth=2.47,life=1.18,width=.3,color=[.003,.001,.003,.9],gain=1),
    dict(id='shock_ring',shape='ring',birth=2.49,life=.92,width=.09,color=[3.2,.025,.045,.95],gain=1),
    dict(id='impact_core',shape='core',birth=2.46,life=.5,color=[4,.14,.035,.9],gain=1,material_profile='solid'),
    dict(id='embers',shape='debris',birth=2.5,life=1.25,color=[3,.11,.015,1],gain=1),
    dict(id='dash_wake',shape='cut',birth=.32,life=.41,pitch=0,yaw=-1.1,width=.16,color=[1.1,.005,.025,.75],gain=1),
]
for role in ROLES:
    # Keep artistic HDR gain in the fragment material parameter, independently
    # of the authored vertex tint. Dense black must not become additive light.
    if role['shape']!='sphere' and not role['id'].startswith('dark'):
        role['gain']=6 if role['shape']=='ring' else (4 if role['id']=='dash_wake' else 10)

def mesh(role):
    kind=role['shape']
    if kind in ('sphere','core'):
        radius=.18
        return revolved_shell(radius=radius,height=radius*2,segments=24,axial_segments=16,
            profile=[[i/16,math.sin(math.pi*i/16) if i not in(0,16) else 0] for i in range(17)])
    if kind=='debris':
        vertices=[];indices=[]
        for i in range(28):
            start=len(vertices)//8
            for p in [(-.018,0,0),(.018,0,0),(0,.11,0),(0,.025,.026)]:
                vertices.extend((*p,.5,.5,0,0,1))
            indices.extend(start+x for x in [0,2,1,0,1,3,1,2,3,2,0,3])
        count=len(vertices)//8
        payload=b'SVXMESH2'+struct.pack('<4I',2,count,len(indices),8)
        payload+=struct.pack('<%df'%len(vertices),*vertices)+struct.pack('<%dH'%len(indices),*indices)
        return payload,dict(vertices=count,indices=len(indices),shape='AUTHORED_TETRA_FRAGMENTS',basis='SOLUM_Y_UP')
    return arc_ribbon(radius=1.02 if kind=='cut' else 1,width=.32 if kind=='cut' else .3,
        sweep=3.7 if kind=='cut' else 2*math.pi,lift=.18 if kind=='cut' else .025,
        twist=.7 if kind=='cut' else .1,pitch=0,segments=72,
        width_profile=[[0,0],[.18,.7],[.48,1],[.8,.6],[1,0]])

def programme(role):
    s=Stage();base=s.emit('INITIAL_PARTICLE_FIELD',width=3,source_field='Mesh.Base')
    uv=s.emit('INITIAL_PARTICLE_FIELD',width=2,source_field='Mesh.UV')
    t=s.emit('FRAME_INPUT',source_field='time');age=s.bin('Subtract',t,s.c(role['birth']))
    def op(name,a,b):return s.bin(name,a,b)
    def add(a,b):return op('Add',a,b)
    def sub(a,b):return op('Subtract',a,b)
    def mul(a,b):return op('Mul',a,b)
    def trig(name,a):return s.emit('Numeric::'+name+'(Radians)',a)
    def path(rows):
        # C1 easing avoids position/velocity jumps at authored path knots.
        out=s.c(rows[0][1])
        for i in range(1,len(rows)):
            w=s.clamp(op('Div',sub(t,s.c(rows[i-1][0])),s.c(rows[i][0]-rows[i-1][0])),0,1)
            w=mul(mul(w,w),sub(s.c(3),mul(s.c(2),w)))
            out=s.emit('Numeric::Lerp',out,s.c(rows[i][1]),w,width=3)
        return out
    x,y,z=[s.component(base,i) for i in range(3)];u=s.component(uv,0)
    alpha=s.c(role['color'][3]);brightness=s.c(1);kind=role['shape']
    if kind in ('cut','ring'):
        # One canonical resource per topology, not one template per colour/cut.
        # Per-role width and plane are ordinary authored GPU deformation.
        sweep=3.7 if kind=='cut' else 2*math.pi
        angle=mul(sub(u,s.c(.5)),s.c(sweep));radius=1.02 if kind=='cut' else 1
        center=[mul(trig('Sine',angle),s.c(radius)),
            mul(trig('Sine',mul(u,s.c(math.pi))),s.c(.18 if kind=='cut' else .025)),
            mul(trig('Cosine',angle),s.c(-radius))]
        ratio=s.c(role['width']/(.32 if kind=='cut' else .3))
        x,y,z=[add(c,mul(sub(v,c),ratio)) for c,v in zip(center,(x,y,z))]
        cp,sp=math.cos(role.get('pitch',0)),math.sin(role.get('pitch',0))
        y,z=sub(mul(y,s.c(cp)),mul(z,s.c(sp))),add(mul(y,s.c(sp)),mul(z,s.c(cp)))
    if kind=='sphere':
        if role['id']=='attacker':
            points=[[0,[1.45,0,0]],[.28,[1.35,0,0]],[.56,[-.14,.15,0]],
                [.86,[-.35,1.08,0]],[1.28,[.4,1.2,0]],[1.72,[-.26,1.35,0]],
                [2.12,[.12,1.7,0]],[2.49,[0,0,0]],[2.75,[-.35,0,0]],[4,[-.35,0,0]]]
        else:
            points=[[0,[0,0,0]],[.53,[0,0,0]],[.86,[.05,.85,-.1]],
                [1.3,[-.05,1.1,-.1]],[1.85,[.12,1.16,-.1]],[2.18,[0,1.25,0]],
                [2.5,[.05,0,0]],[2.8,[.45,0,.1]],[4,[.45,0,.1]]]
        center=path(points)
        x,y,z=[add(a,s.component(center,i)) for i,a in enumerate((x,y,z))]
        # Explicit stylized latitude shading, not a claim of dynamic PBR light.
        brightness=add(s.c(.35),mul(s.component(uv,1),s.c(.9)))
    elif kind=='debris':
        index=s.emit('Util::ExecIndex',kind='int')
        slot=s.emit('Numeric::Div',index,s.c(4,'int'),kind='int')
        group=s.emit('Numeric::Div',slot,s.c(7,'int'),kind='int')
        final=s.emit('CMP_EQ',group,s.c(3,'int'),kind='bool')
        group_float=s.emit('CAST',group,kind='float')
        birth=s.emit('SELECT',final,s.c(2.5),add(s.c(.78),mul(group_float,s.c(.42))))
        origin_y=s.emit('SELECT',final,s.c(0),add(s.c(.95),mul(group_float,s.c(.12))))
        age=sub(t,birth)
        # Numeric int -> float cast uses the existing typed compiler.
        slot=s.emit('CAST',slot,kind='float')
        angle=mul(slot,s.c(2.39996323));a=s.clamp(age,0,1.25)
        speed=add(s.c(.6),mul(add(trig('Sine',mul(slot,s.c(1.7))),s.c(1)),s.c(.9)))
        distance=mul(speed,a);shrink=s.clamp(sub(s.c(1),op('Div',a,s.c(1.25))),0,1)
        x=add(mul(x,shrink),mul(trig('Sine',angle),distance))
        z=add(mul(z,shrink),mul(trig('Cosine',angle),distance))
        y=add(origin_y,add(mul(y,shrink),s.bin('Max',s.c(0),sub(mul(a,s.c(1.9)),mul(mul(a,a),s.c(2.5))))))
        alpha=s.curve([[0,0],[.02,1],[.55,.9],[1.12,0],[1.25,0]],age,0)
        brightness=add(s.c(.12),mul(shrink,s.c(.88)))
    else:
        life=role['life'];n=s.clamp(op('Div',age,s.c(life)),0,1)
        alpha=s.curve([[0,0],[.025,role['color'][3]],[life*.35,role['color'][3]],[life,0]],age,0)
        if kind=='ring':
            scale=add(s.c(.18),mul(n,s.c(1.65)))
            x,z=mul(x,scale),mul(z,scale);y=add(y,s.c(-.12))
        elif kind=='core':
            scale=mul(add(s.c(.15),mul(n,s.c(1.7))),s.c(.44/.18))
            ruffle=add(s.c(1),mul(trig('Sine',mul(u,s.c(55))),s.c(.13)))
            x,z=mul(x,mul(scale,ruffle)),mul(z,mul(scale,ruffle));y=mul(y,mul(s.c(3),sub(s.c(1),n)))
        else:
            # A stroke travels along its own surface; residue contracts and tears.
            behind=sub(mul(n,s.c(1.65)),u)
            reveal=s.clamp(mul(behind,s.c(30)),0,1)
            tail=s.clamp(sub(s.c(1),op('Div',behind,s.c(.85))),0,1)
            alpha=mul(alpha,mul(reveal,tail))
            yaw=add(s.c(role['yaw']),mul(n,s.c(.35)))
            cs,sn=trig('Cosine',yaw),trig('Sine',yaw)
            x,z=add(mul(x,cs),mul(z,sn)),sub(mul(z,cs),mul(x,sn))
            height=0 if role['id']=='dash_wake' else (1.05 if role['birth']<1.4 else 1.35)
            if role['id']=='plunge':height_reg=sub(s.c(1.6),mul(n,s.c(1.4)))
            else:height_reg=s.c(height)
            y=add(y,height_reg)
    position=s.emit('PACK',x,add(y,s.c(.18)),z,width=3)
    color=s.emit('PACK',*[mul(s.c(c),brightness) for c in role['color'][:3]],alpha,width=4)
    aux=s.c([0,0]);controls=s.c([0,0,0,.1])
    result=stage_schema(dict(id=role['id'],birth=0,color=[1,1,1,1],pitch=0))
    result['stages']['UPDATE']=dict(instructions=s.code,fields={
        'Mesh.Position':position,'Mesh.Color':color,'Mesh.UV':uv,'Mesh.Aux':aux,'Mesh.Controls':controls})
    assert len(s.code)<512
    return result

def combat_material(texture_id, dense=False):
    if dense!='solid':return material(texture_id,dense)
    from vfx_material_program import SCHEMA
    return dict(schema=SCHEMA,id='solid_particle_surface',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=[dict(id='particle',function='ParticleColor',inputs={},params={}),
            dict(id='gain',function='Parameter',params=dict(name='Gain',default=1),inputs={}),
            dict(id='color',function='Multiply',params={},inputs=dict(a=dict(node='particle',channels='rgb'),b=dict(node='gain')))],
        outputs=dict(color=dict(node='color'),opacity=dict(node='particle',channels='a')))

def refresh_stages(out):
    """Recook changed authored stages through the same canonical MCP owner."""
    from check_vfx_mcp_bundle import Mcp
    from author_black_red_slash import write_json,sha
    project=out/'projects/slash'
    for role in ROLES:write_json(project/(role['id']+'.stage.json'),programme(role))
    client=Mcp(out,out/'projects')
    try:
        opened=client.call('vfx.open',project='slash',document='effect.svfx',pack='resources.svfxpack',preview_profile='preview.json')
        sid=opened['session_id'];rev=opened['inspection']['document_revision']
        change=client.call('vfx.edit',session_id=sid,expected_revision=rev,operation=dict(
            op='construction.stages',sources=','.join(r['id']+'.stage.json' for r in ROLES)))
        rev=change['command']['document_revision']
        client.call('vfx.save',session_id=sid,expected_revision=rev,document='effect.svfx')
        client.call('vfx.close',session_id=sid)
        write_json(out/'STAGE_REFRESH_RECEIPT.json',dict(status='COLD_STAGES_REFRESHED_NATIVE_PENDING',
            document_sha256=sha(project/'effect.svfx'),revision=rev,construction=change))
    finally:
        write_json(out/'STAGE_REFRESH_TRANSCRIPT.json',client.rows);client.close()
    for collection in ('studio','studio_runtime'):
        destination=out/collection/'slash'
        for name in ['effect.svfx']+[r['id']+'.stage.json' for r in ROLES]:
            shutil.copyfile(project/name,destination/name)
        write_json(out/collection/'examples.json',dict(schema='solum.vfx.studio-review/v2',examples=[
            dict(id='slash',document_sha256=sha(project/'effect.svfx'),resource_pack='resources.svfxpack')]))

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--refresh-stages',action='store_true');a=p.parse_args()
    if a.refresh_stages:return refresh_stages(a.output.resolve())
    prepare(a.output.resolve(),roles=ROLES,duration=DURATION,stage_builder=programme,mesh_builder=mesh,material_builder=combat_material,
        preview_overrides=dict(width=640,height=640),
        intent=dict(title='Crimson Descent',reference=REFERENCE,reference_use='Coarse timing/layer idea only; original assets and motion',
            phases=['.0-.32 anticipation','.32-.72 dash/launch','.72-2.12 three aerial cleaves',
                '2.12-2.49 plunge','2.49-3.75 shock ring/ballistic embers/energy decay'],
            rendering='Existing native WORLD/MESH typed GPU; spheres are stylized role markers, not characters'))
    runtime_collection(a.output.resolve()/'projects/slash',a.output.resolve()/'studio_runtime')

if __name__=='__main__':main()
