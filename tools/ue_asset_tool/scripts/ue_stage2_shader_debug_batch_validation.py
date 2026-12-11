"""Bounded validation/cache of existing UE material shader source artifacts.

No Editor invocation, shader execution or automatic semantic credit. Missing
compiler output hashes remain explicit, independently for each material.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile

from ue_stage2_material_variant_capture import validate_receipt,validate_debug_join


def sha(raw):return hashlib.sha256(raw).hexdigest()


def validate_metadata(submission,execution,index,archive_sha):
    if (execution.get('editor_exit')!=0 or execution.get('input_files_unchanged') is not True or
        execution.get('original_assets_resaved') is not False or
        execution.get('editor_version')!='5.1.1-23901901+++UE5+Release-5.1' or
        execution.get('prior_export_sha256')!=submission['original_export_sha256'] or
        execution.get('plugin_source_sha256')!=submission['plugin_sha256']):
        raise ValueError('SHADER_BATCH_EXECUTION_IDENTITY_CHANGED')
    if (index.get('engine_version')!=execution['editor_version'] or
        index.get('input_archive_sha256')!=execution['input_archive_sha256'] or
        index.get('original_assets_resaved') is not False or index.get('errors') or
        sha(json.dumps(index['targets'],sort_keys=True).encode())!=submission['targets_sha256'] or
        index['counts']['materials']!=submission['counts']['materials'] or
        index['counts']['captured']!=submission['counts']['materials']):
        raise ValueError('SHADER_BATCH_TARGET_OR_INPUT_CHANGED')
    if execution['output_files']['stage2_material_shader_debug_supplement.tar.gz']['sha256']!=archive_sha:
        raise ValueError('SHADER_BATCH_ARCHIVE_CHANGED')


def cache_validate(submission_path,directory,cache):
    submission=json.loads(submission_path.read_bytes())
    execution=json.loads((directory/'stage2_material_shader_debug_execution_receipt.json').read_bytes())
    index_path=directory/'stage2_material_shader_debug_index.json';index_raw=index_path.read_bytes()
    index=json.loads(index_raw)
    if sha(index_raw)!=execution['output_files'][index_path.name]['sha256']:
        raise ValueError('SHADER_BATCH_INDEX_CHANGED')
    archive=directory/'stage2_material_shader_debug_supplement.tar.gz'
    with archive.open('rb') as stream:archive_sha=hashlib.file_digest(stream,'sha256').hexdigest()
    validate_metadata(submission,execution,index,archive_sha)
    cache.mkdir(parents=True,exist_ok=True)
    manifest={};materials={};meshes={};join=None;seen=set();total=0
    # Stream once. Keep only named material rows and already deduplicated
    # output-hash source blobs; do not unpack duplicate debug directories.
    with tarfile.open(archive,'r|gz') as stream:
        for member in stream:
            if not member.isfile():continue
            name=member.name.removeprefix('stage2/')
            path=PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts:raise ValueError('SHADER_BATCH_UNSAFE_MEMBER')
            if name in seen:raise ValueError('SHADER_BATCH_DUPLICATE_MEMBER')
            seen.add(name)
            wanted=(name.startswith(('materials/','mesh_sections/','shader_debug_by_output/')) or name=='selected_shader_debug_output_join.json')
            if not wanted:continue
            if not 0<member.size<=4*1024*1024:raise ValueError('SHADER_BATCH_MEMBER_SIZE_LIMIT')
            total+=member.size
            if total>300*1024*1024:raise ValueError('SHADER_BATCH_TOTAL_SIZE_LIMIT')
            raw=stream.extractfile(member).read()
            blobsha=sha(raw);dest=cache/(blobsha+'.gz')
            if not dest.exists():dest.write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
            manifest[name]={'sha256':blobsha,'bytes':len(raw),'cache':dest.name}
            if name.startswith('materials/'):
                row=json.loads(raw);validate_receipt(row)
                if row['path'] in materials:raise ValueError('SHADER_BATCH_DUPLICATE_MATERIAL')
                materials[row['path']]=row
            elif name.startswith('mesh_sections/'):
                row=json.loads(raw)
                if row['path'] in meshes:raise ValueError('SHADER_BATCH_DUPLICATE_MESH')
                meshes[row['path']]=row
            elif name=='selected_shader_debug_output_join.json':join=json.loads(raw)
    if set(materials)!=set(index['targets']['materials']) or set(meshes)!=set(index['targets']['meshes']) or join is None:
        raise ValueError('SHADER_BATCH_MATERIAL_SET_CHANGED')
    def read_blob(name):
        r=manifest[name];raw=gzip.decompress((cache/r['cache']).read_bytes())
        if len(raw)!=r['bytes'] or sha(raw)!=r['sha256']:raise ValueError('SHADER_BATCH_CACHE_CHANGED')
        return raw
    per_material={}
    missing=set(join.get('missing_output_hashes',[]))
    for path,row in materials.items():
        required={s['output_hash'].upper() for s in row['shaders']}
        absent=sorted(required & missing)
        if absent:
            per_material[path]={'status':'SOURCE_OUTPUT_HASH_UNJOINED','missing_output_hashes':absent,'shader_count':len(row['shaders']),'proof_credit':0}
            continue
        # Filter identities, not shader output or requirements, for independent
        # material validation; never erase a missing hash to produce PASS.
        joins=[]
        for j in join['joins']:
            identities=[entry for entry in j['matched_shader_identities'] if entry['material']==path]
            if identities:joins.append({**j,'matched_shader_identities':identities})
        scoped={**join,'joins':joins,'missing_output_hashes':[]}
        per_material[path]=validate_debug_join({path:row},scoped,read_blob)
    result={'schema':'SOLUM_SHADER_DEBUG_BATCH_VALIDATION_V1','archive_sha256':archive_sha,
            'submission_source_sha256':submission['source_sha256'],'targets_sha256':submission['targets_sha256'],
            'materials':per_material,'mesh_sections':meshes,'missing_output_hashes':sorted(missing),
            'cache_manifest':manifest,'runtime_shader_selection':'NOT_PROVEN','pixel_equivalence':'NOT_PROVEN','proof_credit':0}
    (cache/'manifest.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    return result


def validate_inherited_sections(bindings, meshes):
    """Join authored fallback slots to native sections, not RHI/device proof.

    Every captured LOD/section must address an actual authored slot. A sibling
    material or merely a valid slot index is not an exact material binding.
    """
    result=[]
    grouped={}
    for row in bindings:
        grouped.setdefault(row['mesh'], {})[row['slot']]=row['material']
    for mesh, expected in grouped.items():
        native=meshes.get(mesh)
        if (not native or native.get('path')!=mesh or
            native.get('schema')!='SOLUM_NATIVE_MESH_SECTIONS_V1' or
            native.get('status')!='NATIVE_MESH_SECTIONS_CAPTURED'):
            raise ValueError('INHERITED_NATIVE_MESH_IDENTITY_MISSING')
        slots=native.get('static_material_slots',[])
        if set(expected)!=set(range(len(slots))) or any(
            slots[i].get('material')!=material for i,material in expected.items()):
            raise ValueError('INHERITED_NATIVE_SLOT_MATERIAL_CHANGED')
        lods=native.get('lods',[])
        if not lods or len({r['lod'] for r in lods})!=len(lods):
            raise ValueError('INHERITED_NATIVE_LODS_MISSING_OR_DUPLICATED')
        for lod in lods:
            if not lod.get('sections'):raise ValueError('INHERITED_NATIVE_SECTIONS_MISSING')
            for index, section in enumerate(lod['sections']):
                slot=section.get('material_index')
                if (type(slot)!=int or slot not in expected or
                    section.get('material_index_valid') is not True):
                    raise ValueError('INHERITED_NATIVE_SECTION_SLOT_INVALID')
                result.append(dict(mesh=mesh,lod=lod['lod'],section=index,slot=slot,
                    material=expected[slot],native_section=section))
    return result


def merge_validated_sources(sources, destination):
    """Deduplicate already validated source blobs; retain every acquisition hash."""
    destination.mkdir(parents=True,exist_ok=True)
    manifests={};materials={};meshes={};archives=[];submissions=[];targets=[]
    for validation,cache in sources:
        archives.append(validation['archive_sha256'])
        submissions.append(validation['submission_source_sha256'])
        targets.append(validation['targets_sha256'])
        for path,row in validation['materials'].items():
            if path in materials and materials[path]!=row:
                raise ValueError('SHADER_SOURCE_MERGE_MATERIAL_CONFLICT')
            materials[path]=row
        for path,row in validation.get('mesh_sections',{}).items():
            if path in meshes and meshes[path]!=row:
                raise ValueError('SHADER_SOURCE_MERGE_MESH_CONFLICT')
            meshes[path]=row
        for name,entry in validation['cache_manifest'].items():
            # Per-job index/join names repeat; retain hashed source/material/mesh
            # blobs only. Their validated joins remain in the original manifests.
            if not name.startswith(('materials/','mesh_sections/')):continue
            if name in manifests and manifests[name]!=entry:
                raise ValueError('SHADER_SOURCE_MERGE_BLOB_CONFLICT')
            packed=(cache/entry['cache']).read_bytes();raw=gzip.decompress(packed)
            if sha(raw)!=entry['sha256'] or len(raw)!=entry['bytes']:
                raise ValueError('SHADER_SOURCE_MERGE_CACHE_CHANGED')
            target=destination/entry['cache']
            if target.exists() and target.read_bytes()!=packed:
                raise ValueError('SHADER_SOURCE_MERGE_DESTINATION_CHANGED')
            if not target.exists():target.write_bytes(packed)
            manifests[name]=entry
    return dict(archive_sha256=sha(json.dumps(sorted(archives)).encode()),
        source_archives=sorted(archives),
        submission_source_sha256=sha(json.dumps(sorted(submissions)).encode()),
        targets_sha256=sha(json.dumps(sorted(targets)).encode()),
        materials=materials,mesh_sections=meshes,cache_manifest=manifests,
        missing_output_hashes=sorted({h for v,_ in sources for h in v['missing_output_hashes']}),
        proof_credit=0)


def inherited_mesh_material_diagnostic(effect, mesh_documents, captured_material_paths):
    """Resolve authored fallback slots, never substitute another shader variant.

    Source slots identify a missing acquisition target. They do not independently
    certify native section mapping or runtime material/VF selection.
    """
    from ue_source_behavior_cache import props
    from ue_stage2_curve_default_store import array_entries
    from ue_stage2_renderer_policy_contract import struct_fields
    import ue_stage2_material_instance_chain as mi
    renderers = {r['path']: (em, r) for em in effect['emitters'] for r in em['renderers']}
    result = []
    for declaration in effect['renderer_resource_requirements']:
        if declaration['material_parent_chains']:
            continue
        if declaration['renderer'] not in renderers:
            raise ValueError('INHERITED_MATERIAL_RENDERER_JOIN_MISSING')
        emitter, renderer = renderers[declaration['renderer']]
        properties = renderer['source_properties']
        if not emitter['enabled'] or properties.get('bIsEnabled') != 'True':
            continue
        if not renderer['class'].endswith('.NiagaraMeshRendererProperties'):
            continue
        if properties.get('bOverrideMaterials') != 'False':
            raise ValueError('INHERITED_MATERIAL_OVERRIDE_REQUIRES_SEPARATE_BINDING')
        meshes = [p for p in declaration['resources'] if p in mesh_documents]
        if not meshes:
            raise ValueError('INHERITED_MATERIAL_MESH_SOURCE_MISSING')
        for mesh in meshes:
            objects = [o for o in mesh_documents[mesh]['objects']
                       if o['path'] == mesh and o['class'] == '/Script/Engine.StaticMesh']
            if len(objects) != 1:
                raise ValueError('INHERITED_MATERIAL_MESH_OWNER_AMBIGUOUS')
            slots = array_entries(props(objects[0]).get('StaticMaterials', ''))
            if not slots:
                raise ValueError('INHERITED_MATERIAL_NO_AUTHORED_SLOTS')
            for slot, text in enumerate(slots):
                material = mi.reference(struct_fields(text).get('MaterialInterface'))
                if not material:
                    raise ValueError('INHERITED_MATERIAL_SLOT_MATERIAL_UNBOUND')
                result.append(dict(effect=effect['asset_path'], renderer=renderer['path'],
                    mesh=mesh, slot=slot, material=material, source_slot=text,
                    material_capture_available=material in captured_material_paths,
                    status=('CAPTURE_PRESENT_NATIVE_SLOT_JOIN_STILL_REQUIRED'
                            if material in captured_material_paths else 'EXACT_MATERIAL_CAPTURE_MISSING'),
                    proof_credit=0, runtime='NOT_TESTED'))
    return result


def publish_selected_cook(data,validation,cache,only_unproven=False, inherited=None):
    """Root-reviewed selected native cook/source-output contract, not shading parity.

    A material with any unmatched native output stays open. Master-expression
    semantics, current draw/VF selection and SOLUM mapping are independent gates.
    """
    from ue_stage2_status_ready import publish_version_proof
    from ue_stage2_easy_vector_contract import VERSION
    effects=[e for e in data['effects'] if e['pack']=='Warrior' and e['saved_engine']==VERSION]
    if len(effects)!=28:raise ValueError('SHADER_COOK_WARRIOR_SOURCE_SCOPE_CHANGED')
    inherited=inherited or {}
    effect_paths={e['asset_path'] for e in effects}
    if set(inherited)-effect_paths:raise ValueError('SHADER_COOK_INHERITED_EFFECT_SCOPE_CHANGED')
    for effect_path,entry in inherited.items():
        if not entry.get('bindings') or not entry.get('sections'):
            raise ValueError('SHADER_COOK_INHERITED_BINDING_MISSING')
        if validate_inherited_sections(entry['bindings'],entry['meshes'])!=entry['sections']:
            raise ValueError('SHADER_COOK_INHERITED_SECTION_CHANGED')
        effect=next(e for e in effects if e['asset_path']==effect_path)
        diagnostics=inherited_mesh_material_diagnostic(effect,entry['mesh_documents'],set(validation['materials']))
        if diagnostics!=entry['bindings']:
            raise ValueError('SHADER_COOK_INHERITED_AUTHORED_BINDING_CHANGED')
    targets=sorted({chain[0]['path'] for e in effects for r in e['renderer_resource_requirements']
                    for chain in r['material_parent_chains'] if chain} |
                   {b['material'] for entry in inherited.values() for b in entry['bindings']})
    if set(targets)!=set(validation['materials']):raise ValueError('SHADER_COOK_ACTIVE_TARGET_JOIN_CHANGED')
    material_records={}
    for name,entry in validation['cache_manifest'].items():
        if not name.startswith('materials/'):continue
        raw=gzip.decompress((cache/entry['cache']).read_bytes())
        if sha(raw)!=entry['sha256'] or len(raw)!=entry['bytes']:raise ValueError('SHADER_COOK_CACHE_CHANGED')
        m=json.loads(raw);validate_receipt(m);material_records[m['path']]=m
    published=[];unresolved=[]
    for effect in effects:
        key='MATERIAL_COOK_EFFECT::'+effect['asset_path']
        existing=data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'].get(VERSION,{})
        if only_unproven and existing.get('ue_rule')=='PROVEN':
            continue
        paths=sorted({chain[0]['path'] for r in effect['renderer_resource_requirements']
                      for chain in r['material_parent_chains'] if chain} |
                     {b['material'] for b in inherited.get(effect['asset_path'],{}).get('bindings',[])})
        if not paths:
            unresolved.append({'effect':effect['asset_path'],'materials':[],
                'OWNER':'UE_MATERIAL_SOURCE_OUTPUT_JOIN','REASON_CODE':'NO_SELECTED_MATERIAL_CHAIN',
                'INPUT_STATE':'saved renderer resource requirements contain no selected material chain',
                'EXPECTED':'selected material identities required before cook proof',
                'ACTUAL':[],'ACTION_TAKEN':'NO_COOK_PROOF; retain independent renderer absence requirements'})
            continue
        absent=[p for p in paths if validation['materials'][p]['status']!='OUTPUT_HASH_SOURCE_JOIN_VALIDATED']
        if absent:
            unresolved.append({'effect':effect['asset_path'],'materials':absent,
                'OWNER':'UE_MATERIAL_SOURCE_OUTPUT_JOIN','REASON_CODE':'NATIVE_SHADER_OUTPUT_SOURCE_UNJOINED',
                'EXPECTED':'all required captured material compiler output hashes linked to exact source',
                'ACTUAL':{p:validation['materials'][p]['missing_output_hashes'] for p in absent},
                'ACTION_TAKEN':'KEEP_SELECTED_COOK_RULE_UNPROVEN; retain successful independent materials'})
            continue
        rows={p:material_records[p] for p in paths}
        if any(m.get('platform')!='SP_VULKAN_SM5' or m.get('feature_level')!='SM5' or
                           m.get('quality_level')!='High' for m in rows.values()):
            raise ValueError('SHADER_COOK_NATIVE_CONTEXT_CHANGED')
        rule=dict(inputs='Exact selected saved renderer material paths/chains; unchanged UE5.1.1 assets, native Vulkan SM5 High material resources and compiler-output/source identities below',
            defaults_overrides='Typed MI overrides/static-owner/parent delegation remain separate material-chain proof. Native material resource snapshot is explicit SM5/High, not assumed Mali/mobile runtime quality',
            branch='Native material cache finished, shader map present/finalized/successful required. Every captured identity for every selected material has compiler OutputHash→source-file hash join; any missing material remains UNPROVEN',
            ordering='Acquire through UObject-owned material compile/cache lifetime; drain ShaderCompilingManager, capture finalized native material map/identities, join exact successful compiler OutputHash directories to retained shader source. Never use VF/type candidate as exact permutation source',
            time='Source compile/cache acquisition epoch only. Current material/renderer/static-parameter/quality changes invalidate this selected source context; not a per-frame GPU query',
            units='Source shader uniforms/resources preserve source typed declarations; color/exposure and depth units are not modified by this acquisition contract',
            space='Current scene/view/primitive/VF inputs remain source shader ports, not substituted with capture constants',
            rng='None in cook observation; source shader/noise expressions independently required',
            state='UObject owns material resources and source cache; no manual FMaterialResource lifetime. Editor originals not resaved and input files unchanged. Runtime render-state selection and shader parameter lifetime NOT_PROVEN by compilation',
            outputs='Validated selected native material shader identities and compiler source artifact bindings; not Solum execution or pixel parity',
            side_effects='Bounded compiler/cache preparation and evidence capture only; no authoritative world/particle state writes',
            resource_binding={'selected_materials':paths,'archive_sha256':validation['archive_sha256'],
                'native_variants':{p:m['shaders'] for p,m in rows.items()},
                'inherited_source_sections':inherited.get(effect['asset_path'],{}),
                'source_archives':validation.get('source_archives',[validation['archive_sha256']])},
            typed_external_inputs='Renderer/current VF and material resource selected by source material/renderer owners; compiler context platform/feature/quality fixed here; current Scene/View/Primitive/VF uniforms consumed by source shader. Actual target draw bindings are a later independent mapping/execution obligation',
            independent_requirements=['master material expression/native lighting semantics','renderer resources and current draw bindings','SOLUM map/execution/visual parity'],
            execution='NOT_TESTED',visual='NOT_TESTED',runtime_shader_selection='NOT_PROVEN')
        refs=['UE_COMMIT:'+data['stage2_native_source_batch']['ue_commit'],
              'SHADER_SOURCE_ARCHIVE_SHA256:'+validation['archive_sha256'],
              'SUBMISSION_SOURCE_SHA256:'+validation['submission_source_sha256'],
              'TARGETS_SHA256:'+validation['targets_sha256']]
        publish_version_proof(data,key,VERSION,rule,refs,['test_ue_stage2_shader_debug_batch_validation.py','ue_stage2_material_variant_capture.validate_debug_join'],'ue_stage2_selected_cook_source_v1')
        published.append(key)
    return {'published':published,'unresolved':unresolved}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('submission','directory','cache'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();r=cache_validate(a.submission,a.directory,a.cache)
    print(json.dumps({'archive_sha256':r['archive_sha256'],'materials':len(r['materials']),
        'source_join_validated':sum(x['status']=='OUTPUT_HASH_SOURCE_JOIN_VALIDATED' for x in r['materials'].values()),
        'missing_hashes':len(r['missing_output_hashes']),'proof_credit':0}))
