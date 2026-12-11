"""Cold prepared construction -> existing canonical app asset. No simulation.

Native packet generation, material compilation, resource admission, document
publication/history remain their existing owners. This adapter only connects
them. Explicit straight-RGBA sprites use existing unlit or lit/PBR graphs;
lit alpha materials separate base color from emissive and keep depth testing.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
from vfx_author import run
from vfx_material_program import build_program
from vfx_public_bundle import publish_noreplace
from vfx_resource_catalog import _read,valid_hash
from vfx_visual_observation import unique


class FreshAssetError(ValueError):
    def __init__(self,reason,actual='candidate rejected'):
        self.receipt=dict(OWNER='VFX_FRESH_ASSET_ASSEMBLY',REASON_CODE=reason,
            INPUT_STATE='prepared construction bundle;trusted hash-pinned native library',
            EXPECTED='complete canonical app asset without retained base/export or partial publication',
            ACTUAL=actual,ACTION_TAKEN='preserve source/previous output;no fallback or retry')
        super().__init__(reason)


def need(ok,reason):
    if not ok:raise FreshAssetError(reason)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def encode(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
def decode(raw):return json.loads(raw.decode('utf-8'),object_pairs_hook=unique)


def snapshot(folder):
    try:fd=os.open(Path(folder).absolute(),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    except OSError as error:raise FreshAssetError('PREPARED_ROOT_UNAVAILABLE',str(error)[-512:]) from error
    try:
        manifest_raw=_read(fd,'manifest.json',128*1024);manifest=decode(manifest_raw)
        need(manifest.get('schema')=='solum.vfx.semantic-cook/v1' and isinstance(manifest.get('files'),dict),'PREPARED_MANIFEST_SCHEMA')
        need(1<=len(manifest['files'])<=128,'PREPARED_FILE_COUNT')
        files={};total=0
        for path,digest in manifest['files'].items():
            need(valid_hash(digest),'PREPARED_HASH')
            transient_lock=Path(path).name=='.vfx-image-cook.lock'
            raw=_read(fd,path,16*1024*1024,allow_empty=transient_lock);total+=len(raw)
            need(total<=32*1024*1024 and sha(raw)==digest,'PREPARED_HASH_OR_TOTAL_BYTES')
            if transient_lock:
                need(raw==b'','PREPARED_LOCK_NOT_EMPTY')
                continue # verified transport mutex,not a resource or editable truth
            files[path]=raw
        for name in ('program.json','recipe.json','native_report.json','derived_batches.json'):
            need(name in files and len(files[name])<=128*1024,'PREPARED_REQUIRED_FILE')
        return files,manifest_raw
    except FreshAssetError:raise
    except (OSError,ValueError,KeyError,TypeError,RecursionError) as error:
        raise FreshAssetError('PREPARED_INPUT_UNREADABLE_OR_INVALID',str(error)[-1024:]) from error
    finally:os.close(fd)


def commands(root,ops,library,digest,compiled_authoring=None):
    response=run(root,dict(schema='solum.vfx.commands/v1',commands=ops),
                 native_library=library,native_sha256=digest,compiled_authoring=compiled_authoring)
    rejected=[row for row in response['results'] if row.get('status')!='PASS']
    if rejected:raise FreshAssetError('CANONICAL_OWNER_REJECTED',rejected)
    return response['results']


def sprite_program(material,texture):
    if 'authored_functions' in material:
        from vfx_material_program import construction_graph
        need({'surface_model','sprite','authored_functions'}<=set(material)<=
             {'surface_model','sprite','authored_functions','material_inputs'},'FRESH_GRAPH_SURFACE_OWNERSHIP')
        graph=construction_graph(material['authored_functions'],texture,inputs=material.get('material_inputs'))
        need(material['surface_model']==('lit' if graph['schema'].endswith('/v2') else 'unlit')
             and material['sprite'].get('blend','alpha')==('additive' if graph['blend']=='add' else 'alpha'),
             'FRESH_GRAPH_SURFACE_MISMATCH')
        need(set(material['sprite'])<= {'resource','fixed_uv','over_life','blend','filter','fade'}
             and material['sprite'].get('fixed_uv')==dict(rect=[0,0,1,1],row_origin='top'),'FRESH_GRAPH_SPRITE_PROFILE')
        return graph
    # No material evaluator: construct a tiny ordinary function graph for the
    # existing compiler, with no implicit palette/emission/opacity overrides.
    lit=material.get('surface_model')=='lit'
    need(set(material)<= ({'surface_model','sprite','emission','roughness'} if lit else {'surface_model','sprite','emission'})
        and material.get('surface_model')in ('lit','unlit'),'FRESH_MATERIAL_PROFILE')
    sprite=material['sprite'];need(set(sprite)<= {'resource','fixed_uv','over_life','blend','filter','fade'},'FRESH_SPRITE_PROFILE')
    need(sprite.get('fixed_uv')==dict(rect=[0,0,1,1],row_origin='top'),'FRESH_FULL_RECT_REQUIRED')
    need(sprite.get('filter','linear_cell_clamp') in ('linear_cell_clamp','nearest'),'FRESH_SAMPLER_PROFILE')
    blend=sprite.get('blend','alpha');need(blend in ('alpha','additive'),'FRESH_BLEND')
    emission=material.get('emission',1);need(type(emission)in(int,float) and 0<=emission<=100,'FRESH_EMISSION')
    def node(ident,function,params=None,**inputs):return dict(id=ident,function=function,params=params or {},inputs=inputs)
    def ref(ident,channels=None):return dict(node=ident,**({'channels':channels} if channels else {}))
    if lit:
        need(blend=='alpha','FRESH_LIT_BLEND_PROFILE')
        roughness=material.get('roughness',.9)
        need(type(roughness)in(int,float) and .05<=roughness<=1,'FRESH_ROUGHNESS')
        return dict(schema='solum.vfx.material-functions/v2',id='authored_sprite',shading='lit',
            blend='transparent',color_contract='LINEAR_SURFACE_EMISSION_RELATIVE',
            nodes=[node('uv','UV'),node('image','Sample',dict(resource=texture,color_space='SRGB_COLOR',
                filter='NEAREST' if sprite.get('filter')=='nearest' else 'LINEAR',wrap='CLAMP'),uv=ref('uv')),
                node('particle','ParticleColor'),node('tint','Multiply',a=ref('image','rgb'),b=ref('particle','rgb')),
                node('emission','Parameter',dict(name='Emission',default=emission)),
                node('radiance','Multiply',a=ref('tint'),b=ref('emission')),
                node('opacity','Multiply',a=ref('image','a'),b=ref('particle','a')),
                node('roughness','Scalar',dict(value=roughness)),node('zero','Scalar',dict(value=0))],
            outputs=dict(base_color=ref('tint'),emissive=ref('radiance'),opacity=ref('opacity'),
                roughness=ref('roughness'),metallic=ref('zero'),specular=ref('zero')))
    return dict(schema='solum.vfx.material-functions/v1',id='authored_sprite',
        blend='add' if blend=='additive' else 'transparent',color_contract='EXPOSURE_RELATIVE',
        nodes=[node('uv','UV'),node('image','Sample',dict(resource=texture,color_space='SRGB_COLOR',
            filter='NEAREST' if sprite.get('filter')=='nearest' else 'LINEAR',wrap='CLAMP'),uv=ref('uv')),
            node('particle','ParticleColor'),node('tint','Multiply',a=ref('image','rgb'),b=ref('particle','rgb')),
            node('emission','Parameter',dict(name='Emission',default=emission)),
            node('radiance','Multiply',a=ref('tint'),b=ref('emission')),
            node('opacity','Multiply',a=ref('image','a'),b=ref('particle','a'))],
        outputs=dict(color=ref('radiance'),opacity=ref('opacity')))


def assemble(prepared,output,*,native_library,native_sha256,compiled_authoring=None):
    output=Path(output).absolute();need(not output.exists() and not output.is_symlink(),'OUTPUT_EXISTS')
    files,input_manifest=snapshot(prepared)
    source=decode(files['program.json']);recipe=decode(files['recipe.json'])
    report=decode(files['native_report.json']);batches=decode(files['derived_batches.json'])
    need(batches.get('generator')in ('solum.pcg32-plane-sprite/v1','solum.pcg32-sprite/v2','solum.pcg32-emitter/v3','solum.pcg32-modifiers/v4'),'PREPARED_GENERATOR')
    need(valid_hash(report.get('native_compiler_sha256')),'PREPARED_PRODUCER')
    rows=batches['batches'];need(isinstance(rows,list) and 1<=len(rows)<=16,'PREPARED_BATCH_COUNT')
    bindings={row['layer']:row for row in report['bindings']}
    need(len(bindings)==len(rows)==len(source['layers']),'PREPARED_LAYER_CLOSURE')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.fresh-asset-',dir=output.parent) as temporary:
        root=Path(temporary)
        for name,raw in files.items():
            # Prepared JSON is immutable import evidence,NOT another live
            # editable programme next to the canonical .svfx document.
            target=root/('import_evidence/'+name if '/'not in name and name.endswith('.json') else name)
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        (root/'import_evidence/source_manifest.json').write_bytes(input_manifest)
        textures={};meshes={};materials={};seen=set()
        texture_keys={};texture_specs={};mesh_keys={};mesh_specs={}
        source_phases={item['id']:item for item in source['phases']}
        source_layers={item['id']:item for item in source['layers']}
        recipe_nodes={item['id']:item for item in recipe.get('nodes',[])}
        # Preflight dependencies before shader compilation/JVM work.
        for row in rows:
            ident=row['layer'];need(ident in bindings and ident not in seen,'PREPARED_LAYER_ID');seen.add(ident)
            binding=bindings[ident];authored_phase=source_phases[source_layers[ident]['phase']]
            need(not set(authored_phase)-{'id','start','end','provenance'},'FRESH_PHASE_CURVES_NOT_CONNECTED')
            need(binding['start']==authored_phase['start'] and abs(binding['span']-(authored_phase['end']-authored_phase['start']))<1e-9,
                 'PREPARED_PHASE_BINDING')
            material=recipe['materials'][row['material']]
            # Existing material binding requires the admitted texture wrap to
            # match the graph's explicit sampler. Same pixels with different
            # wrapping are distinct resources,not a silent global mutation.
            from vfx_material_program import compile_program
            preflight=sprite_program(material,'layer_texture')
            sampling=compile_program(preflight)['textures']
            inputs=dict(layer_texture=dict(resource=material['sprite']['resource'],color_space='SRGB_COLOR'))
            inputs.update(material.get('material_inputs',{}))
            need({s['resource'] for s in sampling}==set(inputs),'PREPARED_TEXTURE_SLOT_CLOSURE')
            keys={}
            for slot,entry in inputs.items():
                need(isinstance(entry,dict) and set(entry)=={'resource','color_space'},'PREPARED_TEXTURE_INPUT')
                resource=entry['resource'];role=entry['color_space']
                need(role in ('SRGB_COLOR','LINEAR_DATA') and resource['color_space']==('srgb' if role=='SRGB_COLOR' else 'linear')
                     and resource['alpha_mode']=='straight','PREPARED_COLOR_ALPHA')
                path=resource['path'];need(path in files and sha(files[path])==resource['sha256'],'PREPARED_TEXTURE_CLOSURE')
                samples=[item for item in sampling if item['resource']==slot]
                need(all(item['color_space']==role for item in samples),'PREPARED_GRAPH_COLOR_ROLE')
                wraps={item.get('wrap','RESOURCE') for item in samples}
                need(len(wraps)==1,'FRESH_GRAPH_SAMPLER_CONFLICT')
                wrap=next(iter(wraps));wrap='CLAMP' if wrap=='RESOURCE' else wrap
                key=(resource['sha256'],wrap,role);keys[slot]=key
                texture_specs.setdefault(key,path)
            texture_keys[row['material']]=keys
            packet_name='geometry.svxf' if row.get('packet_kind')=='PATH_FUNCTIONS' else 'particles.svxf'
            need(row.get('packet_kind') in ('PATH_FUNCTIONS','PARTICLE_BIRTHS'),'PREPARED_PACKET_KIND')
            need(row['packet_kind']!='PATH_FUNCTIONS' or ident in recipe_nodes,'FRESH_PATH_RECIPE_NODE')
            packet=row['files'][packet_name];mesh=row['files']['base.svxm']
            need(packet['path']in files and mesh['path']in files and sha(files[packet['path']])==packet['sha256']
                and sha(files[mesh['path']])==mesh['sha256'],'PREPARED_BINARY_CLOSURE')
            vertices,indices=struct.unpack_from('<2I',files[packet['path']],8)
            key=(mesh['sha256'],vertices,indices);mesh_keys[ident]=key
            mesh_specs.setdefault(key,mesh['path'])
        texture_names={key:'tex_'+str(i) for i,key in enumerate(texture_specs)}
        texture_ops=[dict(op='resource.texture',path=path,alias=texture_names[key],data=key[2]=='LINEAR_DATA',wrap=key[1])
                     for key,path in texture_specs.items()]
        admitted=commands(root,texture_ops,native_library,native_sha256,compiled_authoring)
        texture_ids={key:row['resource_id'] for key,row in zip(texture_specs,admitted)}
        textures={material:{slot:texture_ids[key] for slot,key in keys.items()} for material,keys in texture_keys.items()}
        shader_specs={};shader_keys={}
        for key,texture in textures.items():
            material=recipe['materials'][key]
            document=sprite_program(material,texture if 'authored_functions' in material else texture['layer_texture'])
            digest=sha(encode(document));shader_keys[key]=digest
            if digest not in shader_specs:
                relative=Path('materials')/('program_'+str(len(shader_specs)))
                build_program(document,root/relative);shader_specs[digest]=(relative/'program.svfxmat').as_posix()
        shader_names={key:'mat_'+str(i) for i,key in enumerate(shader_specs)}
        mesh_names={key:'mesh_'+str(i) for i,key in enumerate(mesh_specs)}
        # Exactly two registration processes regardless of layer count. IDs are
        # assigned by existing Java owners,never guessed from a hash/filename.
        ops=list(texture_ops)
        ops += [dict(op='resource.material',path=path,alias=shader_names[key]) for key,path in shader_specs.items()]
        ops += [dict(op='resource.mesh',path=path,alias=mesh_names[key],max_vertices=key[1],
                     max_indices=key[2],basis='SOLUM_Y_UP') for key,path in mesh_specs.items()]
        ops.append(dict(op='resources.save',path='resources.svfxpack',
                        provenance='Fresh native coefficients and typed resource preparation;not visual approval'))
        registered=commands(root,ops,native_library,native_sha256,compiled_authoring)
        by_alias={op['alias']:row['resource_id'] for op,row in zip(ops,registered) if 'alias'in op}
        for key,identity in texture_ids.items():need(by_alias[texture_names[key]]==identity,'RESOURCE_ID_NOT_STABLE')
        materials={key:by_alias[shader_names[digest]] for key,digest in shader_keys.items()}
        meshes={ident:by_alias[mesh_names[key]] for ident,key in mesh_keys.items()}
        fresh=root/'fresh';fresh.mkdir();phase=[];lines=[]
        for row in rows:
            ident=row['layer'];binding=bindings[ident]
            phase.extend([binding['start'],binding['start']+binding['span']])
            animation=recipe_nodes[ident].get('animation',{}) if row['packet_kind']=='PATH_FUNCTIONS' else {}
            for channel in ('visibility','radius','angle'):
                keys=animation.get(channel,[]);need(isinstance(keys,list) and len(keys)<=32,'FRESH_PATH_PHASE_KEYS')
                phase.append(len(keys))
                for t,value in keys:phase.extend([(t-binding['start'])/binding['span'],value])
            packet=row['files']['geometry.svxf' if row['packet_kind']=='PATH_FUNCTIONS' else 'particles.svxf']
            fields=[ident,ident,materials[row['material']],meshes[ident],packet['path'],packet['sha256']]
            if 'instance_tint' in binding:
                tint=binding['instance_tint']
                need(isinstance(tint,list) and len(tint)==4 and all(type(v)in(int,float)
                    and 0<=v<=(1 if i==3 else 100) for i,v in enumerate(tint)),'FRESH_INSTANCE_TINT')
                fields += [str(v) for v in tint]
            lines.append('\t'.join(fields))
        (fresh/'source.json').write_bytes(files['program.json'])
        (fresh/'producer.sha256').write_text(report['native_compiler_sha256'])
        (fresh/'asset_id.txt').write_text('authored_'+sha(files['program.json'])[:24])
        (fresh/'duration.txt').write_text(str(recipe['duration']))
        (fresh/'phase.bin').write_bytes(struct.pack('<'+'d'*len(phase),*phase))
        (fresh/'layers.tsv').write_text('\n'.join(lines)+'\n')
        results=commands(root,[dict(op='pack.open',path='resources.svfxpack'),
            dict(op='pack.inventory',path='resources.svfxpack'),
            dict(op='construction.fresh',folder='fresh',pack='resources.svfxpack',expected_revision=1),
            dict(op='save',path='effect.svfx'),dict(op='export')],native_library,native_sha256,compiled_authoring)
        need(results[-1]['document'].startswith('solum.vfx.authoring/v5\n'),'CANONICAL_SOURCE_DOCUMENT_REQUIRED')
        receipt=dict(OWNER='VFX_FRESH_ASSET_ASSEMBLY',status='CANONICAL_FRESH_APP_ASSET_CREATED_NOT_RENDERED',
            REASON_CODE='EXISTING_RESOURCE_MATERIAL_DOCUMENT_API_CONNECTED',INPUT_STATE='new prepared programme,not retained base',
            EXPECTED='single source/resources/native packets/canonical app document',
            ACTUAL=dict(layers=len(rows),resources=len(results[1]['resources']),resource_registrations=len(ops)-1),
            ACTION_TAKEN='atomic non-overwrite publication after native/API admission',
            input_manifest_sha256=sha(input_manifest),native_library_sha256=native_sha256,
            native_compiler_sha256=report['native_compiler_sha256'],gpu_render=False,visual_approval=False)
        receipt['editable_truth']='effect.svfx with embedded source;fresh/* and import_evidence/* are immutable initial import,not edit inputs'
        (root/'ASSET_TRUTH_RU.txt').write_text('Редактируемая истина: effect.svfx (исходная программа встроена).\n'
            'resources.svfxpack и материалы/текстуры — зависимости.\n'
            'fresh/ и import_evidence/ — начальный импорт, НЕ текущее состояние после правок.\n'
            'Не редактировать derived cache вместо исходной программы; использовать общий API/history.\n')
        (root/'asset_receipt.json').write_bytes(encode(receipt))
        inventory={str(path.relative_to(root)):sha(path.read_bytes()) for path in root.rglob('*') if path.is_file() and path.name!='manifest.json'}
        (root/'manifest.json').write_bytes(encode(dict(schema='solum.vfx.fresh-asset-bundle/v1',files=inventory)))
        publish_noreplace(root,output)
    return receipt


def main():
    p=argparse.ArgumentParser();p.add_argument('--prepared',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--native-library',type=Path,required=True);p.add_argument('--native-sha256',required=True)
    p.add_argument('--compiled-authoring',type=Path);args=p.parse_args()
    try:
        result=assemble(args.prepared,args.output,native_library=args.native_library,native_sha256=args.native_sha256,
                        compiled_authoring=args.compiled_authoring)
        print(json.dumps(result))
    except Exception as error:
        receipt=getattr(error,'receipt',FreshAssetError('FRESH_ASSEMBLY_FAILURE',str(error)[-1600:]).receipt)
        print(json.dumps(receipt));raise SystemExit(1)


if __name__=='__main__':main()
