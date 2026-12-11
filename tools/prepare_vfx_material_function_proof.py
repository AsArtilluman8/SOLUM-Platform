"""Prepare two ordinary function-material fixtures; NOT AAA/visual acceptance.

Uses retained CC0 textures and the existing studio proof collection/command API.
No imported/recorded particles, new renderer, hidden engine branches or tuning.
"""
import argparse
import json
import hashlib
import shutil
from pathlib import Path
from vfx_studio_examples import prepare as prepare_examples, commands
from vfx_material_program import build_program, derive_instance, SCHEMA

ROOT=Path(__file__).resolve().parents[1]


def node(identity,function,params=None,**inputs):
    return dict(id=identity,function=function,params=params or {},
                inputs={key:dict(node=value[0],channels=value[1]) if isinstance(value,tuple)
                        else dict(node=value) for key,value in inputs.items()})


def function_source(shape,noise,erosion=False):
    nodes=[node('uv','UV'),node('pan','Pan',dict(speed=[.13,-.19]),uv='uv'),
        node('noise','Sample',dict(resource=noise,color_space='LINEAR_DATA'),uv='pan'),
        node('particle','ParticleColor')]
    if erosion:
        nodes += [node('threshold','Parameter',dict(name='Erosion',default=.3)),
            node('softness','Scalar',dict(value=.25)),
            node('difference','Subtract',a=('noise','r'),b='threshold'),
            node('edge','Divide',a='difference',b='softness'),
            node('coverage','Saturate',value='edge'),
            node('image','Sample',dict(resource=shape,color_space='SRGB_COLOR'),uv='uv'),
            node('opacity','Multiply',a='coverage',b=('image','a'))]
    else:
        nodes += [node('strength','Parameter',dict(name='Warp',default=.16)),
            node('offset','Multiply',a=('noise','rg'),b='strength'),
            node('warped','Add',a='uv',b='offset'),
            node('image','Sample',dict(resource=shape,color_space='SRGB_COLOR'),uv='warped')]
    nodes += [node('color','Multiply',a=('image','rgb'),b=('particle','rgb')),
              node('alpha','Multiply',a='opacity' if erosion else ('image','a'),b=('particle','a'))]
    return dict(schema=SCHEMA,id='erosion' if erosion else 'warp',
        blend='transparent' if erosion else 'add',color_contract='EXPOSURE_RELATIVE',nodes=nodes,
        outputs=dict(color=dict(node='color'),opacity=dict(node='alpha')))


def flipbook_source(texture,columns,rows,color_space,dynamic=False):
    """One editable surface: particle frame blend plus optional per-particle age fade."""
    nodes=[node('frames','Flipbook',dict(resource=texture,columns=columns,rows=rows,color_space=color_space)),
        node('particle','ParticleColor'),node('age','ParticleNormalizedAge'),
        node('remaining','OneMinus',value='age'),node('one','Scalar',dict(value=1)),
        node('fadeWeight','Parameter',dict(name='AgeFade',default=0)),
        node('tail','Mix',a='one',b='remaining',weight='fadeWeight'),
        node('color','Multiply',a=('frames','rgb'),b=('particle','rgb')),
        node('alpha0','Multiply',a=('frames','a'),b=('particle','a')),
        node('alpha','Multiply',a='alpha0',b='tail')]
    if dynamic:
        nodes += [node('custom','DynamicParameter',dict(default=[1,1,1,1])),
            node('customColor','Multiply',a='color',b=('custom','rgb')),
            node('customAlpha','Multiply',a='alpha',b=('custom','a'))]
    return dict(schema=SCHEMA,id='particle_flipbook',blend='transparent',color_contract='EXPOSURE_RELATIVE',
                nodes=nodes,outputs=dict(color=dict(node='customColor' if dynamic else 'color'),
                    opacity=dict(node='customAlpha' if dynamic else 'alpha')))


def prepare_flipbooks(source,output,dynamic=False,diversity=False):
    """Rebind existing editable compositions, not imported motion or effect-name runtime."""
    source=Path(source).resolve(strict=True);output=Path(output).absolute()
    if output.exists() or source in output.parents:raise ValueError('FLIPBOOK_OUTPUT_INVALID')
    files=list(source.rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):raise ValueError('FLIPBOOK_SOURCE_BUDGET')
    if sum(p.stat().st_size for p in files if p.is_file())>32*1024*1024:raise ValueError('FLIPBOOK_SOURCE_BUDGET')
    shutil.copytree(source,output)
    manifest=json.loads((output/'examples.json').read_text());reused={}
    for item in manifest['examples']:
        if item['id'] not in ('fire','smoke'):continue # only fixture selection; no runtime branch
        root=output/item['id'];pack=item['resource_pack']
        rows=commands(root,[dict(op='pack.open',path=pack),dict(op='load',path='effect.svfx'),dict(op='export')])
        doc=dict(line.split('\t',1) for line in rows[-1]['document'].splitlines()[1:])
        resource_doc=dict(line.split('\t',1) for line in (root/pack).read_text().splitlines()[1:])
        colors={resource_doc[f'resource.{i}.id']:resource_doc[f'resource.{i}.colorSpace']
                for i in range(int(resource_doc['resources']))}
        locations={resource_doc[f'resource.{i}.id']:resource_doc[f'resource.{i}.location']
                for i in range(int(resource_doc['resources']))}
        # CLI prepares resources BEFORE opening a pack. Replay exact fixture
        # registrations rather than invent a second resource-merge owner.
        originals=[];original_ids=[]
        for i in range(int(resource_doc['resources'])):
            p=f'resource.{i}.';kind=resource_doc[p+'type']
            if kind=='MASK':continue # registered with its texture by the owner
            location=resource_doc[p+'location']
            if not location.startswith('project:'):raise ValueError('FLIPBOOK_NONPROJECT_RESOURCE')
            identity=resource_doc[p+'id'];alias=identity.rsplit('.',1)[0]
            if kind=='MATERIAL':alias=alias.removeprefix('authored_fn.')
            op=dict(op={'TEXTURE':'resource.texture','MESH':'resource.mesh','MATERIAL':'resource.material'}[kind],
                    path=location.removeprefix('project:'),alias=alias)
            if kind=='TEXTURE':op.update(data=resource_doc[p+'colorSpace']=='LINEAR_DATA',wrap=resource_doc[p+'wrap'])
            elif kind=='MESH':op.update(max_vertices=int(resource_doc[p+'vertices']),
                max_indices=int(resource_doc[p+'indices']),basis=resource_doc[p+'basis'])
            originals.append(op);original_ids.append(identity)
        verified=commands(root,originals)
        if [r['resource_id'] for r in verified]!=original_ids:raise ValueError('FLIPBOOK_SOURCE_REGISTRATION_CHANGED')
        registrations=[];assignments=[];bundles={}
        for index in range(int(doc['system.layers'])):
            prefix=f'layer.{index}.'
            mesh=dynamic and doc[prefix+'renderer']=='MESH' and doc[prefix+'material.id'].startswith('authored_fn.')
            if doc[prefix+'renderer']!='FLIPBOOK' and not mesh:continue
            texture=doc[prefix+'material.texture'];columns=int(doc[prefix+'material.columns']);gridrows=int(doc[prefix+'material.rows'])
            if mesh:
                location=locations[doc[prefix+'material.id']]
                if not location.startswith('project:'):raise ValueError('DYNAMIC_NONPROJECT_MATERIAL')
                program=json.loads((root/location.removeprefix('project:')).with_name('functions.json').read_text())
                # Explicit edit of OUR known editable proof surface, not a generic import rewrite.
                program['nodes']=[n for n in program['nodes'] if n['id'] not in ('warp','gain')]
                by_id={n['id']:n for n in program['nodes']}
                by_id['offset']['inputs']['b']={'node':'custom','channels':'r'}
                by_id['erosion']['inputs']['b']={'node':'custom','channels':'g'}
                by_id['color']['inputs']['b']={'node':'custom','channels':'b'}
                program['nodes'] += [node('custom','DynamicParameter',dict(default=[.06,.5,1.4,1])),
                    node('customAlpha','Multiply',a='opacity',b=('custom','a'))]
                program['outputs']['opacity']={'node':'customAlpha'}
                key=('mesh',doc[prefix+'material.id'])
            else:
                key=(texture,columns,gridrows,colors[texture])
                program=flipbook_source(*key,dynamic=dynamic)
            if key not in bundles:
                alias=f'{"dynamic" if dynamic else "atlas"}.{len(bundles)}';relative=f'authored-{alias}/program.svfxmat'
                destination=root/f'authored-{alias}'
                if key in reused:derive_instance(reused[key],destination,{})
                else:
                    build_program(program,destination);reused[key]=destination
                bundles[key]=alias
                registrations.append(dict(op='resource.material',path=relative,alias=alias))
            assignments.append(dict(op='material.program',id=doc[prefix+'id'],resource='@'+bundles[key]))
            if dynamic:
                lid=doc[prefix+'id'];mid='authored.dynamic0'
                if diversity:
                    assignments.append(dict(op='layer.emission',id=lid,budget=3,
                        lifetime=float.fromhex(doc[prefix+'lifetime.a']),radius=float.fromhex(doc[prefix+'radius.a'])))
                assignments.append(dict(op='module.add',id=lid,module_id=mid,type='DYNAMIC_MATERIAL_0',
                    x=.06 if mesh else 1,y=.5 if mesh else 1,z=1.4 if mesh else 1,value=1))
                assignments.append(dict(op='module.source',id=lid,module_id=mid,slot='x',kind='RANDOM_RANGE',
                    min=.02 if mesh else .85,max=.12 if mesh else 1.1))
        if not assignments:raise ValueError('FLIPBOOK_FIXTURE_HAS_NO_TARGETS')
        rows=commands(root,[*originals,*registrations,
            dict(op='resources.save',path='authored-atlas.svfxpack',provenance='Existing private editable composition; authored SubUV materials; no recorded particles'),
            dict(op='pack.open',path='authored-atlas.svfxpack'),dict(op='load',path='effect.svfx'),
            *assignments,dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='export'),dict(op='inspect')])
        reopened=commands(root,[dict(op='pack.open',path='authored-atlas.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
        if reopened['document']!=rows[-2]['document']:raise ValueError('FLIPBOOK_REOPEN_MISMATCH')
        item.update(resource_pack='authored-atlas.svfxpack',document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),
                    layers=rows[-1]['layers'],authored_flipbook_layers=sum(a['op']=='material.program' for a in assignments),visual_status='NOT_RUN')
    manifest.update(purpose='SHARED_AUTHORED_DYNAMIC0_ON_EXISTING_QUADS_AND_MESHES' if dynamic else 'SHARED_AUTHORED_SUBUV_ON_EXISTING_TWO_EDITABLE_COMPOSITIONS',runtime_status='NOT_RUN')
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def prepare(output):
    output=Path(output)
    manifest=prepare_examples(output)
    for effect in ('fire','smoke'):
        root=output/effect
        for source,target in [('effekseer_cc0_noise03_rgba.png','noise.png'),('effekseer_cc0_hit.png','shape.png')]:
            shutil.copyfile(ROOT/'apps/engine/src/main/assets/env/p63/vfx/hero'/source,root/target)
        texture_ops=[dict(op='resource.texture',path='noise.png',alias='functions.noise',data=True,wrap='REPEAT'),
                     dict(op='resource.texture',path='shape.png',alias='functions.shape',data=False)]
        ids=commands(root,texture_ops)
        source=function_source(ids[1]['resource_id'],ids[0]['resource_id'],erosion=effect=='smoke')
        build=build_program(source,root/'material')
        layers=commands(root,[dict(op='load',path='effect.svfx'),dict(op='inspect')])[-1]['layers']
        layer=layers[0]['id']
        ops=texture_ops+[dict(op='resource.material',path='material/program.svfxmat',alias='functions.material'),
            dict(op='resources.save',path='functions.svfxpack',provenance='SOLUM authored functions; retained CC0 textures; not imported source playback'),
            dict(op='pack.open',path='functions.svfxpack'),dict(op='load',path='effect.svfx'),
            dict(op='layers.keep',ids=[layer]),dict(op='material.program',id=layer,resource='@functions.material'),
            dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='export'),dict(op='inspect')]
        rows=commands(root,ops)
        reopened=commands(root,[dict(op='pack.open',path='functions.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
        if rows[-2]['document']!=reopened['document']:raise ValueError('FUNCTION_MATERIAL_REOPEN_MISMATCH')
        item=next(item for item in manifest['examples'] if item['id']==effect)
        item.update(resource_pack='functions.svfxpack',document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),
            layers=rows[-1]['layers'],functions=build['source_sha256'],visual_status='NOT_RUN')
    manifest['purpose']='ORDINARY_AUTHORED_MATERIAL_FUNCTION_BRIDGE_NOT_PREMIUM_EFFECT_ACCEPTANCE'
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def prepare_instances(source,output):
    """Same simulation/camera; only declared material scalar values differ."""
    source=Path(source).resolve(strict=True);output=Path(output)
    if output.exists() or source in output.resolve().parents:raise ValueError('INSTANCE_PROOF_OUTPUT_INVALID')
    files=list(source.rglob('*'))
    if len(files)>128 or any(file.is_symlink() for file in files):raise ValueError('INSTANCE_PROOF_SOURCE_BUDGET')
    if sum(file.stat().st_size for file in files if file.is_file())>32*1024*1024:raise ValueError('INSTANCE_PROOF_SOURCE_BUDGET')
    shutil.copytree(source,output)
    manifest=json.loads((output/'examples.json').read_text())
    for effect,override in [('fire',{'Warp':0}),('smoke',{'Erosion':.8})]:
        root=output/effect
        derived=derive_instance(root/'material',root/'instance',override)
        ops=[dict(op='resource.texture',path='noise.png',alias='functions.noise',data=True,wrap='REPEAT'),
             dict(op='resource.texture',path='shape.png',alias='functions.shape',data=False),
             dict(op='resource.material',path='material/program.svfxmat',alias='functions.material'),
             dict(op='resource.material',path='instance/program.svfxmat',alias='functions.instance'),
             dict(op='resources.save',path='instances.svfxpack',provenance='Controlled scalar override; identical compiled program and simulation'),
             dict(op='pack.open',path='instances.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='inspect')]
        rows=commands(root,ops);layer=rows[-1]['layers'][0]['id']
        rows=commands(root,[dict(op='pack.open',path='instances.svfxpack'),dict(op='load',path='effect.svfx'),
            dict(op='export'),dict(op='material.program',id=layer,resource=rows[3]['resource_id']),dict(op='export'),
            dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
            dict(op='save',path='effect.svfx'),dict(op='inspect')])
        if rows[2]['document']!=rows[6]['document'] or rows[4]['document']!=rows[8]['document']:
            raise ValueError('INSTANCE_PROOF_HISTORY_MISMATCH')
        item=next(item for item in manifest['examples'] if item['id']==effect)
        item.update(resource_pack='instances.svfxpack',document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),
            layers=rows[-1]['layers'],instance_overrides=override,program_binary_sha256=derived['binary_sha256'])
    manifest['purpose']='CONTROLLED_INSTANCE_OVERRIDE_SAME_BINARY_SIMULATION_CAMERA'
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def prepare_warm(source,output):
    """Feed an authored program to the EXISTING indexed-mesh warm/Undo soak."""
    source=Path(source).resolve(strict=True);output=Path(output)
    if output.exists() or source in output.resolve().parents:raise ValueError('WARM_FUNCTION_OUTPUT_INVALID')
    shutil.copytree(source,output)
    root=output/'slash';fire=output/'fire'
    for name in ('noise.png','shape.png'):shutil.copyfile(fire/name,root/name)
    # Existing warm test requires a visible >40pixel color footprint at384px.
    # A high-frequency hit-spokes image on a thin arc yielded only35pixels;
    # use the existing arc profile, not a weaker gate or a renderer adjustment.
    shutil.copyfile(root/'prepared/texture.png',root/'shape.png')
    from vfx_mesh_shapes import arc_ribbon
    _,mesh=arc_ribbon()
    ops=[dict(op='resource.mesh',path='arc.svxm',alias='studio.arc',max_vertices=mesh['vertices'],max_indices=mesh['indices'],basis='SOLUM_Y_UP'),
        dict(op='resource.texture',path='prepared/texture.png',alias='studio.edge',data=False),
        dict(op='resource.texture',path='noise.png',alias='functions.noise',data=True,wrap='REPEAT'),
        dict(op='resource.texture',path='shape.png',alias='functions.shape',data=False),
        dict(op='resource.material',path='warm-material/program.svfxmat',alias='functions.material'),
        dict(op='resources.save',path='warm-functions.svfxpack',provenance='Same authored program on existing indexed mesh; existing warm proof'),
        dict(op='pack.open',path='warm-functions.svfxpack'),dict(op='load',path='effect.svfx'),
        dict(op='material.program',id='spatial.arc',resource='@functions.material'),dict(op='validate'),
        dict(op='save',path='effect.svfx'),dict(op='inspect')]
    ids=commands(root,ops[:4])
    build_program(function_source(ids[3]['resource_id'],ids[2]['resource_id']),root/'warm-material')
    rows=commands(root,ops)
    manifest=json.loads((output/'examples.json').read_text())
    item=next(item for item in manifest['examples'] if item['id']=='slash')
    item.update(resource_pack='warm-functions.svfxpack',
        document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),layers=rows[-1]['layers'])
    manifest['purpose']='EXISTING_WARM_UNDO_SOAK_WITH_AUTHORED_PROGRAM_ON_INDEXED_MESH'
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def prepare_particle_clocks(source,output,compiled=None):
    """One identical clock shader on ordinary quad and indexed-mesh streams.

    Color channels encode actual particle data, not artistic quality. Retain
    existing resources/geometry and canonical persistence for the device probe.
    """
    source=Path(source).resolve(strict=True);output=Path(output)
    if output.exists() or source in output.resolve().parents:raise ValueError('CLOCK_PROOF_OUTPUT_INVALID')
    if sum(p.stat().st_size for p in source.rglob('*') if p.is_file())>32*1024*1024:
        raise ValueError('CLOCK_PROOF_SOURCE_BUDGET')
    if any(p.is_symlink() for p in source.rglob('*')):raise ValueError('CLOCK_PROOF_SOURCE_SYMLINK')
    shutil.copytree(source,output)
    doc=dict(schema=SCHEMA,id='particle_clock',blend='transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=[node('age','ParticleAge'),node('normalized','ParticleNormalizedAge'),
               node('red','Color',dict(value=[1,0,0])),node('green','Color',dict(value=[0,.25,0])),
               node('r','Multiply',a='red',b='normalized'),node('g','Multiply',a='green',b='age'),
               node('color','Add',a='r',b='g'),node('alpha','Scalar',dict(value=.8))],
        outputs=dict(color=dict(node='color'),opacity=dict(node='alpha')))
    if compiled is None:build_program(doc,output/'fire/clock-material')
    else:
        compiled=Path(compiled)
        if json.loads((compiled/'functions.json').read_text())!=doc:
            raise ValueError('CLOCK_COMPILED_SOURCE_MISMATCH')
        derive_instance(compiled,output/'fire/clock-material',{})
    manifest=json.loads((output/'examples.json').read_text())
    from vfx_mesh_shapes import arc_ribbon
    _,mesh=arc_ribbon()
    for effect in ('fire','smoke','slash'):
        root=output/effect
        if effect!='fire':shutil.copytree(output/'fire/clock-material',root/'clock-material')
        for name in ('noise.png','shape.png'):
            if not (root/name).exists():shutil.copyfile(output/'fire'/name,root/name)
        ops=[dict(op='resource.texture',path='noise.png',alias='functions.noise',data=True,wrap='REPEAT'),
             dict(op='resource.texture',path='shape.png',alias='functions.shape',data=False)]
        if effect=='slash':
            ops += [dict(op='resource.mesh',path='arc.svxm',alias='studio.arc',max_vertices=mesh['vertices'],max_indices=mesh['indices'],basis='SOLUM_Y_UP'),
                    dict(op='resource.texture',path='prepared/texture.png',alias='studio.edge',data=False)]
        # Loading the original document still needs its original program before
        # assigning the new one. Pack the whole active resource closure first.
        if (root/'material/program.svfxmat').is_file():
            ops += [dict(op='resource.material',path='material/program.svfxmat',alias='functions.material')]
        ops += [dict(op='resource.material',path='clock-material/program.svfxmat',alias='clock'),
                dict(op='resources.save',path='clock.svfxpack',provenance='Actual per-particle clock; same program for quad/mesh; not AAA'),
                dict(op='pack.open',path='clock.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='inspect')]
        rows=commands(root,ops);layer=rows[-1]['layers'][0]['id'];material_id=rows[-5]['resource_id']
        rows=commands(root,[dict(op='pack.open',path='clock.svfxpack'),dict(op='load',path='effect.svfx'),
            dict(op='layers.keep',ids=[layer]),dict(op='material.program',id=layer,
                resource=material_id),
            dict(op='layer.emission',id=layer,budget=4,lifetime=2,radius=.2),
            dict(op='module.add',id=layer,module_id='clock.phase',type='EMISSION_PHASE',x=0,y=0,z=0,value=.8),
            dict(op='validate'),dict(op='save',path='effect.svfx'),dict(op='inspect')])
        item=next(r for r in manifest['examples'] if r['id']==effect)
        item.update(resource_pack='clock.svfxpack',document_sha256=hashlib.sha256((root/'effect.svfx').read_bytes()).hexdigest(),
                    layers=rows[-1]['layers'],visual_status='TECHNICAL_CLOCK_PROOF_NOT_AAA')
    manifest['purpose']='PER_PARTICLE_SECONDS_AND_NORMALIZED_AGE_SAME_PROGRAM_QUAD_MESH'
    (output/'examples.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--instances-from',type=Path)
    mode.add_argument('--warm-from',type=Path)
    mode.add_argument('--particle-clocks-from',type=Path)
    mode.add_argument('--flipbooks-from',type=Path)
    mode.add_argument('--dynamic-from',type=Path)
    mode.add_argument('--dynamic-diversity-from',type=Path)
    parser.add_argument('--clock-compiled',type=Path,help='Verified existing clock program; avoid repeated matc during fixture repair')
    args=parser.parse_args()
    if args.clock_compiled and not args.particle_clocks_from:parser.error('--clock-compiled requires --particle-clocks-from')
    if args.dynamic_diversity_from:prepare_flipbooks(args.dynamic_diversity_from,args.output,dynamic=True,diversity=True)
    elif args.dynamic_from:prepare_flipbooks(args.dynamic_from,args.output,dynamic=True)
    elif args.flipbooks_from:prepare_flipbooks(args.flipbooks_from,args.output)
    elif args.particle_clocks_from:prepare_particle_clocks(args.particle_clocks_from,args.output,args.clock_compiled)
    elif args.instances_from:prepare_instances(args.instances_from,args.output)
    elif args.warm_from:prepare_warm(args.warm_from,args.output)
    else:prepare(args.output)
    print('AUTHORED_FUNCTION_FIXTURES_PREPARED_NOT_DEVICE_PROVEN')
