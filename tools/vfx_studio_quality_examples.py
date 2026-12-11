"""Editable reference-quality candidates through the existing Studio commands.

Private donor textures remain private test dependencies, never public defaults.
This authors NEW particle/module systems, not recorded UE particle playback.
No renderer, effect-name runtime branch, APK or automatic quality acceptance.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from PIL import Image
from vfx_studio_examples import commands
from vfx_material_program import build_program, derive_instance, SCHEMA
from prepare_vfx_material_function_proof import node
from vfx_mesh_shapes import arc_ribbon

ROOT=Path(__file__).resolve().parents[1]
HERO=ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def module(layer,name,kind,x=0,y=0,z=0,value=0):
    return dict(op='module.add',id=layer,module_id=name,type=kind,x=x,y=y,z=z,value=value)


def curve(layer,field,times,values):
    return dict(op='material.source',id=layer,field=field,kind='CURVE_OVER_LIFETIME',times=times,values=values)


def program_source(profile,noise):
    """Same advected/eroding surface for impact ring and traveling wave mesh."""
    nodes=[node('uv','UV'),node('age','ParticleNormalizedAge'),node('particle','ParticleColor'),
        node('pan','Pan',dict(speed=[.12,-.18]),uv='uv'),
        node('noise','Sample',dict(resource=noise,color_space='LINEAR_DATA'),uv='pan'),
        node('half','Scalar',dict(value=.5)),node('center','Subtract',a=('noise','rg'),b='half'),
        node('warp','Parameter',dict(name='Warp',default=.06)),node('offset','Multiply',a='center',b='warp'),
        node('uv_flow','Add',a='uv',b='offset'),
        node('shape','Sample',dict(resource=profile,color_space='SRGB_COLOR'),uv='uv_flow'),
        node('erosion','Multiply',a='age',b='half'),node('remaining','Subtract',a=('noise','r'),b='erosion'),
        node('softness','Scalar',dict(value=.2)),node('edge','Divide',a='remaining',b='softness'),
        node('coverage','Saturate',value='edge'),node('tail','OneMinus',value='age'),
        node('a0','Multiply',a=('shape','a'),b='coverage'),node('a1','Multiply',a='a0',b='tail'),
        node('opacity','Multiply',a='a1',b=('particle','a')),
        node('gain','Parameter',dict(name='Radiance',default=1.4)),
        node('color','Multiply',a=('particle','rgb'),b='gain')]
    return dict(schema=SCHEMA,id='advected_ember_surface',blend='add',color_contract='EXPOSURE_RELATIVE',
                nodes=nodes,outputs=dict(color=dict(node='color'),opacity=dict(node='opacity')))


def layers(kind):
    """Ordinary artist-authored phases; no inferred claim about donor emitters."""
    ops=[];ids=[]
    def clip(identity,texture,grid,life,onset,size,pos,opacity,color=(1,1,1,1),rise=.2):
        ids.append(identity)
        ops.extend([dict(op='layer.baked',id=identity,texture=texture,columns=grid,rows=grid,
            frames=grid*grid,duration=life,onset=onset,repeat=False,fade_in=.035,fade_out=.2,size=size),
            dict(op='material.surface',id=identity,texture=texture,columns=grid,rows=grid,
                 blend='ALPHA',lighting='UNLIT',lighting_emission=0),
            dict(op='material.color',id=identity,r=color[0],g=color[1],b=color[2],a=color[3]),
            dict(op='material.scalar',id=identity,field='emissive',value=1),
            module(identity,'origin','POSITION_OFFSET',*pos),module(identity,'pivot','SPRITE_PIVOT',value=1),
            module(identity,'velocity','INITIAL_VELOCITY',0,rise,0),
            curve(identity,'opacity',*opacity)])
    # A single strong primary, secondary masses intentionally weaker/smaller.
    if kind=='impact':
        clip('impact.thermal','@ignition',4,.95,0,2.2,(0,.02,0),([0,.035,.5,1],[0,.95,.8,0]),rise=.18)
        clip('impact.residual','@volume',8,3.15,.06,2.55,(.08,.03,.03),
             ([0,.07,.22,.72,1],[0,.16,.75,.45,0]),color=(.85,.83,.80,1),rise=.35)
        clip('impact.dust_left','@smoke',5,1.8,.10,1.0,(-.6,.01,.05),
             ([0,.08,.65,1],[0,.35,.2,0]),color=(.4,.32,.26,1),rise=.12)
        clip('impact.dust_right','@smoke',5,2.0,.12,1.2,(.7,.01,-.1),
             ([0,.08,.65,1],[0,.3,.18,0]),color=(.4,.32,.26,1),rise=.14)
    elif kind=='wave':
        for i in range(3):
            clip('wave.thermal.'+str(i),'@ignition',4,.65,.18+i*.19,1.15,
                 (.25+i*.75,.02,0),([0,.05,.5,1],[0,.8,.6,0]),rise=.18)
            clip('wave.wake.'+str(i),'@smoke',5,2.0,.23+i*.19,1.15,
                 (.25+i*.75,.02,0),([0,.08,.6,1],[0,.4,.3,0]),color=(.25,.21,.19,1),rise=.28)
    else:raise ValueError('QUALITY_COMPOSITION_UNKNOWN')
    lid=kind+'.front';ids.append(lid)
    ops.extend([dict(op='layer.add',id=lid),dict(op='layer.renderer',id=lid,renderer='MESH'),
        dict(op='layer.spawn',id=lid,shape='POINT'),
        dict(op='layer.resources',id=lid,mesh='@front.mesh',mask='hero_atlas'),
        dict(op='layer.emission',id=lid,budget=1,lifetime=.8 if kind=='wave' else .45,radius=0),
        dict(op='layer.size',id=lid,value=1),dict(op='material.program',id=lid,resource='@front.material'),
        dict(op='material.color',id=lid,r=1,g=.26,b=.035,a=.75),
        module(lid,'front.origin','POSITION_OFFSET',.1,.065,0),
        module(lid,'front.delay','LAYER_DELAY',value=.15 if kind=='wave' else .025)])
    for name in ('rise','drift','fade'):ops.append(dict(op='module.remove',id=lid,module_id=name))
    if kind=='wave':ops.append(module(lid,'front.velocity','INITIAL_VELOCITY',2.8,0,0))
    else:
        ops.extend([module(lid,'front.growth','SCALE_OVER_LIFETIME',value=1),
            dict(op='module.source',id=lid,module_id='front.growth',slot='value',kind='CURVE_OVER_LIFETIME',
                 times=[0,.15,1],values=[.2,.8,2.2])])
    # World-space fragments: initial impulse, gravity and fading independently.
    lid=kind+'.fragments';ids.append(lid)
    ops.extend([dict(op='layer.add',id=lid),dict(op='layer.renderer',id=lid,renderer='MESH'),
        dict(op='layer.resources',id=lid,mesh='imported.mesh.shard_v1',mask='hero_atlas'),
        dict(op='layer.spawn',id=lid,shape='SPHERE'),
        dict(op='layer.emission',id=lid,budget=14,lifetime=1.25,radius=.14),dict(op='layer.size',id=lid,value=.09),
        dict(op='material.surface',id=lid,texture='@white',columns=1,rows=1,blend='ALPHA',lighting='SCENE_LIT',lighting_emission=0),
        dict(op='material.color',id=lid,r=.18,g=.12,b=.075,a=1),
        module(lid,'fragment.origin','POSITION_OFFSET',.5 if kind=='wave' else 0,.2,0),
        module(lid,'fragment.delay','LAYER_DELAY',value=.23 if kind=='wave' else .04)])
    for name in ('rise','drift','fade'):ops.append(dict(op='module.remove',id=lid,module_id=name))
    ops.extend([module(lid,'fragment.velocity','INITIAL_VELOCITY',0,3,0),
        module(lid,'fragment.gravity','GRAVITY',value=5),module(lid,'fragment.spin','ANGULAR_VELOCITY',value=2),
        curve(lid,'opacity',[0,.6,1],[1,1,0])])
    for slot,lo,hi in [('x',.2 if kind=='wave' else -1.5,3.5 if kind=='wave' else 1.5),('y',2,4.5),('z',-1.2,1.2)]:
        ops.append(dict(op='module.source',id=lid,module_id='fragment.velocity',slot=slot,kind='RANDOM_RANGE',min=lo,max=hi))
    return ops,ids


def lossless_png(source,target):
    """Container compression only; never edit source pixels or artistic colors."""
    with Image.open(source) as image:
        original=image.convert('RGBA');original.save(target,format='PNG',compress_level=6)
        with Image.open(target) as decoded:
            if decoded.convert('RGBA').tobytes()!=original.tobytes():raise ValueError('QUALITY_RESOURCE_PIXEL_CHANGED')
    return dict(source=str(source),source_sha256=sha(source),derived_sha256=sha(target),pixel_identity=True)


def prepare(output,reuse_program=None):
    output=Path(output)
    if output.exists():raise FileExistsError(output)
    output.mkdir(parents=True)
    retained=ROOT/'_work/vfx_reference_quality_20261018/warrior_corrected_surface_collection/smoke/source_explosion.png'
    smoke=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/owner_runtime_materials/resources/Barbar/Textures/Flipbooks/T_smoke_soft_5x5.png')
    for p in [retained,smoke,HERO/'solum_ignition_rgba_4x4.png']:
        if not p.is_file():raise ValueError('QUALITY_REQUIRED_RESOURCE_MISSING:'+str(p))
    # Standard third slot is retained only because the bounded native review
    # harness currently expects these three IDs; never call it a new third effect.
    baseline=ROOT/'_work/vfx_material_functions_20261018/collection_uv_contract'
    old=json.loads((baseline/'examples.json').read_text())
    shutil.copytree(baseline/'slash',output/'slash')
    examples=[]
    for key,kind in [('fire','impact'),('smoke','wave')]:
        root=output/key;root.mkdir();resources=[]
        for source,name in [(retained,'volume.png'),(smoke,'smoke.png'),(HERO/'solum_ignition_rgba_4x4.png','ignition.png')]:
            resources.append(lossless_png(source,root/name))
        for src,dst in [(HERO/'effekseer_cc0_noise03_rgba.png','noise.png'),(baseline/'slash/prepared/texture.png','profile.png'),(baseline/'slash/white.png','white.png')]:shutil.copyfile(src,root/dst)
        payload,mesh=arc_ribbon(radius=.9,width=.28,sweep=5.8 if kind=='impact' else 3.3,lift=.04,twist=.16,
            segments=48,width_profile=[[0,0],[.12,1],[.5,1.25],[.88,1],[1,0]])
        (root/'front.svxm').write_bytes(payload)
        registrations=[dict(op='resource.texture',path=name+'.png',alias=name,data=False) for name in ('volume','smoke','ignition','profile','white')]
        registrations += [dict(op='resource.texture',path='noise.png',alias='noise',data=True,wrap='REPEAT'),
            dict(op='resource.mesh',path='front.svxm',alias='front.mesh',max_vertices=mesh['vertices'],max_indices=mesh['indices'],basis='SOLUM_Y_UP')]
        identities=commands(root,registrations)
        source=program_source(identities[3]['resource_id'],identities[5]['resource_id'])
        if reuse_program is None:build_program(source,root/'front-material');reuse_program=root/'front-material'
        else:
            if json.loads((Path(reuse_program)/'functions.json').read_text())!=source:
                raise ValueError('QUALITY_COMPILED_SOURCE_MISMATCH')
            derive_instance(reuse_program,root/'front-material',{})
        prefix=registrations+[dict(op='resource.material',path='front-material/program.svfxmat',alias='front.material'),
            dict(op='resources.save',path='quality.svfxpack',provenance='PRIVATE donor texture proof; new ordinary simulation, not recorded UE particles; '+json.dumps(resources)),
            dict(op='pack.open',path='quality.svfxpack')]
        commands(root,prefix+[dict(op='create',archetype='SMOKE',attachment='WORLD',size=1,duration=3.8),
            dict(op='lighting.configure',r=1,g=.28,b=.06,intensity=80),dict(op='save',path='effect.svfx')])
        ops,ids=layers(kind)
        if kind=='impact':
            # This particular volume resource encodes hot detail in blue with
            # an HDR tint envelope, not final orange beauty RGB. Preserve that
            # recorded RESOURCE color contract, not its source particle motion.
            palette=ROOT/'_work/vfx_reference_quality_20261018/warrior_surface_collection/smoke/source_surface_commands.json'
            palette_ops=json.loads(palette.read_text())
            ops.append(module('impact.residual','volume.thermal','COLOR_OVER_LIFETIME',1,1,1,1))
            for row in palette_ops:
                if row.get('op')=='module.source' and row.get('module_id')=='source.color' and row.get('slot') in ('x','y','z'):
                    ops.append(dict(row,id='impact.residual',module_id='volume.thermal'))
        # Keep canonical per-command history and bounded CLI transport; every
        # later batch reopens its exact saved document and same resource scope.
        for start in range(0,len(ops),90):
            commands(root,prefix+[dict(op='load',path='effect.svfx')]+ops[start:start+90]+[dict(op='save',path='effect.svfx')])
        rows=commands(root,[dict(op='pack.open',path='quality.svfxpack'),dict(op='load',path='effect.svfx'),
            dict(op='layers.keep',ids=ids),dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='export'),dict(op='inspect')])
        reopened=commands(root,[dict(op='pack.open',path='quality.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
        if rows[-2]['document']!=reopened['document']:raise ValueError('QUALITY_REOPEN_CHANGED')
        (root/'composition_commands.json').write_text(json.dumps(ops,indent=2)+'\n')
        examples.append(dict(id=key,label=kind,document_sha256=sha(root/'effect.svfx'),resource_pack='quality.svfxpack',
            layers=rows[-1]['layers'],origin=[0,.04,-1.4] if kind=='impact' else [-1.1,.04,-1.4],
            host_status='PASS',visual_status='NOT_RUN',resource_provenance=resources))
    examples.append(next(x for x in old['examples'] if x['id']=='slash'))
    # Preserve the existing harness order, without effect-name runtime behavior.
    manifest=dict(schema='solum.vfx.studio-review/v2',purpose='TWO_NEW_EDITABLE_PRIVATE_REFERENCE_QUALITY_CANDIDATES_NOT_AAA_ACCEPTANCE',
        examples=sorted(examples,key=lambda x:['smoke','fire','slash'].index(x['id'])))
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path)
    p.add_argument('--reuse-program',type=Path,help='Verified shared program from prior preparation; no repeated matc')
    a=p.parse_args();prepare(a.output,a.reuse_program);print('QUALITY_COMPOSITIONS_PREPARED_NATIVE_NOT_RUN')
