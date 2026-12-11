#!/usr/bin/env python3
"""Compile retained source kernels for recorded playback, never replace dynamic inputs.

Material preparation only: this does not certify scene admission or visual parity.
All independent kernels are checked; a failure forbids a READY bundle.
"""
import argparse
import hashlib
import json
import gzip
from pathlib import Path
import subprocess
import shutil
import re
import struct
import math
import io
import base64
import ast

from ueassettool.material_kernel import (
    filament_source, filament_distortion_material_pair,
    SOURCE_INDEXED_MATERIAL_STREAM, SOURCE_WORLD_LWC_CONTRACT,
    SOURCE_CURRENT_INSTANCE_CONTRACT, SOURCE_CURRENT_INSTANCE_INPUTS,
    filament_distortion_resolve_source,
)
from stage_imported_vfx_layer import mesh_identity, verify_mesh, digest_file
from ueassettool.binding_plan import resolve_material_curve_rows
from ueassettool.renderer_plan import _material_identity
from ueassettool.dependency_plan import resolve_mesh_slot_materials, prepare_material_dependencies
from ueassettool.import_preflight import preflight
from ueassettool.resource_plan import prepare_normal_sampling_inputs,prepare_resources,source_content_root
from ueassettool.texture_precision import validate_source_rgba16f_transport
from ueassettool.material_kernel import compile_material_stages
from ueassettool.errors import UEAssetError
from ueassettool.editor_material import parse_export_text


def source_ribbon_uv_profile(text,export_mode):
    """Actual top-level struct ExportText with Defaults=null, not CDO defaults.

    SolumTruthProperties ExportTextItem_Direct(...nullptr...), PropertyStruct
    ExportText_Internal→UScriptStruct::ExportText→ExportText_InContainer→
    numeric Identical(nullptr) compares zero. Array-element exports instead
    have initialized Defaults and MUST NOT use this interpretation.
    """
    if export_mode!='DIRECT_NO_DEFAULTS':
        raise ValueError('SOURCE_RIBBON_UV_EXPORT_CONTEXT_UNASSESSED')
    values=parse_export_text(text)
    allowed={'DistributionMode','LeadingEdgeMode','TrailingEdgeMode','TilingLength','Offset','Scale',
             'bEnablePerParticleUOverride','bEnablePerParticleVRangeOverride'}
    if not isinstance(values,dict) or set(values)-allowed:
        raise ValueError('SOURCE_RIBBON_UV_FIELDS_UNASSESSED')
    def enum(name,names):
        value=values.get(name,0)
        if type(value) is int and value==0:return 0
        if isinstance(value,str) and value.rsplit('::',1)[-1] in names:
            return names.index(value.rsplit('::',1)[-1])
        raise ValueError('SOURCE_RIBBON_UV_ENUM_UNASSESSED:'+name)
    def vector(name):
        value=values.get(name)
        if not isinstance(value,dict) or set(value)!={'X','Y'}:
            raise ValueError('SOURCE_RIBBON_UV_EXPLICIT_VECTOR_REQUIRED:'+name)
        result=[value['X'],value['Y']]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in result):
            raise ValueError('SOURCE_RIBBON_UV_VECTOR_INVALID:'+name)
        return result
    for key in ('bEnablePerParticleUOverride','bEnablePerParticleVRangeOverride'):
        if type(values.get(key,False)) is not bool:raise ValueError('SOURCE_RIBBON_UV_BOOL_INVALID:'+key)
    tiling=values.get('TilingLength',0)
    if type(tiling) not in (int,float) or not math.isfinite(tiling):raise ValueError('SOURCE_RIBBON_UV_TILING_INVALID')
    return dict(schema='solum.source-ribbon-uv/v1',
        distribution=enum('DistributionMode',['ScaledUniformly','ScaledUsingRibbonSegmentLength','TiledOverRibbonLength','TiledFromStartOverRibbonLength']),
        leading_smooth=enum('LeadingEdgeMode',['SmoothTransition','Locked'])==0,
        trailing_smooth=enum('TrailingEdgeMode',['SmoothTransition','Locked'])==0,
        tiling_length_cm=tiling,offset=vector('Offset'),scale=vector('Scale'),
        override_u=values.get('bEnablePerParticleUOverride',False),
        override_v=values.get('bEnablePerParticleVRangeOverride',False),
        omission_authority='UE51_DIRECT_EXPORT_DEFAULTS_NULL_NUMERIC_ZERO_NOT_CTOR')


def prepare_owner_material_resources(ledger_path,actor_plan_path,contracts,output):
    """Re-plan already decoded contracts for newly required owner materials.

    No Niagara re-extraction: the source owner capture supplies the consumers;
    existing original contracts supply material graphs/functions and instances.
    """
    ledger=json.loads(Path(ledger_path).read_text());plan=json.loads(Path(actor_plan_path).read_text())
    if ledger['provenance'].get(str(actor_plan_path))!=digest_file(Path(actor_plan_path)):
        raise ValueError('OWNER_MATERIAL_RESOURCE_PROVENANCE_REQUIRED')
    source=plan['source']
    if digest_file(Path(source['path']))!=source['sha256']:raise ValueError('OWNER_SOURCE_BYTES_CHANGED')
    selected=sorted({m for r in ledger['rows'] for m,candidates in r['kernel_candidates'].items() if not candidates})
    if not selected or len(selected)>32:raise ValueError('OWNER_MATERIAL_PREPARATION_EMPTY_OR_BUDGET')
    consumers={r['source_renderer']:r for r in ledger['rows'] if set(r['source_materials'])&set(selected)}
    document=dict(schema='ueassettool.source-owner-renderer-resource-selection/v1',source=source,
        authority='ACTUAL_UE_OWNER_CAPTURE_NATIVE_RENDERER_REFERENCES_NOT_PARTICLE_GRAPHS',
        renderers=[dict(object=identity,class_=r['renderer_class'].rsplit('.',1)[-1],
            references=[dict(object=m) for m in r['source_materials'] if m in selected]) for identity,r in consumers.items()],
        provenance=ledger['provenance'])
    for r in document['renderers']:r['class']=r.pop('class_')
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    manifest=output/'source_owner_material_selection.json';manifest.write_text(json.dumps(document,indent=2)+'\n')
    return prepare_selected_material_resources(document,selected,manifest,contracts,output)


def prepare_selected_material_resources(document,selected,manifest,contracts,output,mount_roots=None):
    """Shared decoded-material preparation; source selection owns semantics."""
    output=Path(output)
    discovery=preflight(manifest,contracts,mount_roots=mount_roots)
    rows=discovery['material_plans'];plans=[r['plan'] for r in rows if 'plan' in r]
    inputs=prepare_normal_sampling_inputs(document,plans,mount_roots,include_all_textures=True)
    kernels=[];failures=[]
    for row in rows:
        try:
            if 'plan' not in row:raise ValueError(row.get('reason','MATERIAL_PLAN_UNASSESSED'))
            kernel=compile_material_stages(row['plan'],normal_texture_encodings=inputs['encodings'],
                texture_address_modes=inputs['address_modes'])
            kernel['normal_sampling_source_inputs']=inputs
            if row['plan'].get('instance_chain'):kernel['source_instance_chain']=row['plan']['instance_chain']
            kernels.append(dict(source_kind=row.get('source_kind','MATERIAL_INSTANCE'),
                instance=row.get('instance'),material=row.get('material'),parent=row.get('parent'),kernel=kernel))
            if kernel.get('status')!='LOWERED_HOST_ONLY' or kernel.get('blockers'):
                failures.append(dict(OWNER=row.get('instance') or row.get('material'),
                    REASON_CODE='OWNER_MATERIAL_SOURCE_CAPABILITY_REQUIRED',
                    INPUT_STATE=kernel.get('status'),
                    EXPECTED='All selected original outputs lowered without unresolved dependencies',
                    ACTUAL=kernel.get('blockers',[]),
                    ACTION_TAKEN='PRESERVE_BLOCKED_KERNEL_CONTINUE_INDEPENDENT_MATERIALS'))
        except (UEAssetError,ValueError,KeyError,TypeError) as error:
            failures.append(dict(OWNER=row.get('instance') or row.get('material'),
                REASON_CODE='OWNER_MATERIAL_PREPARATION_REJECT',INPUT_STATE=row.get('status'),
                EXPECTED='Original selected material with all source functions and sampling contracts',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_OPEN_CONTINUE_INDEPENDENT_MATERIALS'))
    identities={_material_identity(k,selected) for k in kernels}
    for missing in sorted(set(selected)-identities):
        failures.append(dict(OWNER=missing,REASON_CODE='OWNER_MATERIAL_CONTRACT_NOT_JOINED',
            INPUT_STATE=dict(contracts=str(contracts)),EXPECTED='Exact existing source material contract',
            ACTUAL='No independently identified prepared kernel',ACTION_TAKEN='NO_READY_CLAIM_KEEP_OPEN'))
    packet=dict(schema='solum.recorded-owner-material-kernels/v1',kernels=kernels,
        source_selection=selected,failures=failures,physical_executed=False)
    (output/'kernels.json').write_text(json.dumps(packet,indent=2)+'\n')
    previous_path=output/'resources.json'
    previous=json.loads(previous_path.read_text()) if previous_path.exists() else None
    resources=prepare_resources(document,kernels,output,previous,mount_roots=mount_roots)
    (output/'resources.json').write_text(json.dumps(resources,indent=2)+'\n')
    result=dict(selected=len(selected),examined=len(kernels),
        prepared=sum(k['kernel'].get('status')=='LOWERED_HOST_ONLY' and not k['kernel'].get('blockers') for k in kernels),failures=failures,
        source_selection_sha256=digest_file(manifest),resource_counts=dict(
            textures=resources['texture_count'],verified=resources['texture_verified_count'],
            blockers=resources['blocker_counts']),
        native_admission=False,visual_parity='NOT_TESTED')
    (output/'owner_material_resource_preparation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def prepare_catalog_material_resources(ledger_path,source_contract,output,engine_content=None,source_package_prefix=None,
                                      include_missing_programs=False):
    """Prepare all independently missing native-header materials, not one effect.

    Reuse dependency_plan's exact package/parent/function reader and the same
    compiler/resources as the owner path. A source contract establishes the
    mount; it does NOT claim Blueprint or gameplay execution.
    """
    ledger_path=Path(ledger_path);ledger=json.loads(ledger_path.read_text())
    if ledger.get('schema')!='solum.recorded-catalog-resource-inventory/v1':
        raise ValueError('CATALOG_MATERIAL_SOURCE_LEDGER_REQUIRED')
    source_contract=Path(source_contract);anchor=json.loads(source_contract.read_text())
    source=anchor['source'];source_path=Path(source['path'])
    if digest_file(source_path)!=source['sha256']:
        raise ValueError('CATALOG_MATERIAL_SOURCE_MOUNT_STALE')
    if source_content_root(anchor) is None:
        raise ValueError('CATALOG_MATERIAL_SOURCE_MOUNT_REQUIRED')
    if source_package_prefix and (not source_package_prefix.startswith('/Game/') or '..' in source_package_prefix
                                  or not source_package_prefix.endswith('/')):
        raise ValueError('CATALOG_MATERIAL_SCOPE_PREFIX_INVALID')
    eligible=[r for r in ledger['rows'] if r.get('native_properties') and not r.get('input_gaps')
              and (not source_package_prefix or r['source_system'].startswith(source_package_prefix))]
    selected=sorted({identity for r in eligible for identity,candidates in r['kernel_candidates'].items()
        if not candidates or (engine_content and not any(c['status']=='LOWERED_HOST_ONLY' and not c['blockers'] for c in candidates))
        or (include_missing_programs and not r['prepared_program_candidates'].get(identity))})
    if not selected or len(selected)>32:raise ValueError('CATALOG_MATERIAL_SELECTION_EMPTY_OR_BUDGET')
    consumers=[r for r in eligible if set(r['source_materials'])&set(selected)]
    provenance={str(source_contract):digest_file(source_contract),str(ledger_path):digest_file(ledger_path)}
    for row in consumers:
        header=Path(row['source_metadata'])
        expected=ledger['provenance'].get(str(header))
        if not expected or digest_file(header)!=expected:
            raise ValueError('CATALOG_MATERIAL_NATIVE_HEADER_STALE')
        capture=json.loads(header.read_text())
        if capture['system']!=row['source_system'] or capture['original_input']['saved_engine']!=source['engine']:
            raise ValueError('CATALOG_MATERIAL_SOURCE_VERSION_OR_SYSTEM_MISMATCH')
        provenance[str(header)]=expected
    # Material references carry exact package identities. dependency_plan
    # rejects unavailable mounts; no recursive filename/name guessing.
    document=dict(schema='ueassettool.source-recorded-renderer-resource-selection/v1',
        source=source,authority='EXACT_NATIVE_RENDERER_REFERENCES_SOURCE_MOUNT_ONLY_NO_GAMEPLAY_CLAIM',
        renderers=[dict(object=r['source_renderer'],class_=r['renderer_class'].rsplit('.',1)[-1],
            material=dict(object=m),references=[dict(object=m)])
            for r in consumers for m in r['source_materials'] if m in selected],provenance=provenance)
    for row in document['renderers']:row['class']=row.pop('class_')
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    manifest=output/'source_catalog_material_selection.json'
    manifest.write_text(json.dumps(document,indent=2)+'\n')
    mounts={'Game':str(source_content_root(anchor))}
    if engine_content:mounts['Engine']=str(Path(engine_content).resolve())
    dependency_path=output/'material_dependencies.json'
    previous=json.loads(dependency_path.read_text()) if dependency_path.is_file() else None
    dependencies=prepare_material_dependencies(document,output,previous,mount_roots=mounts)
    dependency_path.write_text(json.dumps(dependencies,indent=2)+'\n')
    result=prepare_selected_material_resources(document,selected,manifest,output/'contracts',output,mounts)
    result.update(affected_systems=len({r['source_system'] for r in consumers}),
        affected_renderers=len(consumers),dependency_blockers=dependencies['blocker_counts'],
        source_ledger_sha256=digest_file(ledger_path),source_package_prefix=source_package_prefix,
        native_admission=False,visual_parity='NOT_TESTED')
    (output/'catalog_material_resource_preparation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def prepare_catalog_programs(ledger_path,output,matc,depth_contract,source_package_prefix=None):
    """Compile missing programs from hash-matched, already lowered graphs.

    Independent material failures do not stop siblings. This is resource
    preparation, never an original recording/context or visual certificate.
    """
    ledger_path=Path(ledger_path);ledger=json.loads(ledger_path.read_text())
    if ledger.get('schema')!='solum.recorded-catalog-resource-inventory/v1':
        raise ValueError('CATALOG_MATERIAL_SOURCE_LEDGER_REQUIRED')
    if source_package_prefix and (not source_package_prefix.startswith('/Game/')
            or not source_package_prefix.endswith('/') or '..' in source_package_prefix):
        raise ValueError('CATALOG_MATERIAL_SCOPE_PREFIX_INVALID')
    selected={};systems=set();renderers=set()
    for row in ledger['rows']:
        if source_package_prefix and not row['source_system'].startswith(source_package_prefix):continue
        for material,programs in row['prepared_program_candidates'].items():
            if programs:continue
            candidates=[k for k in row['kernel_candidates'][material]
                        if k['status']=='LOWERED_HOST_ONLY' and not k['blockers']]
            if not candidates:continue
            selected.setdefault(material,{}).update({c['kernel_sha256']:c for c in candidates})
            systems.add(row['source_system']);renderers.add(row['source_renderer'])
    if len(selected)>32:raise ValueError('CATALOG_MATERIAL_SELECTION_BUDGET')
    records=[];failures=[];candidate_rejections=[];provenance={str(ledger_path):digest_file(ledger_path)}
    cached={}
    for material,candidates in sorted(selected.items()):
        try:
            valid={}
            for sha,candidate in sorted(candidates.items()):
                try:
                    path=Path(candidate['path'])
                    if path not in cached:cached[path]=json.loads(path.read_text())
                    matches=[r for r in cached[path]['kernels'] if _material_identity(r,list(selected))==material
                        and hashlib.sha256(json.dumps(r['kernel'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==sha]
                    if len(matches)!=1:raise ValueError('CATALOG_SOURCE_KERNEL_CHANGED')
                    record=matches[0];contract_path=Path(record.get('instance') or record.get('material'))
                    contract=json.loads(contract_path.read_text());source=contract['source']
                    if digest_file(Path(source['path']))!=source['sha256']:
                        raise ValueError('CATALOG_SOURCE_MATERIAL_CHANGED')
                    if not record['kernel'].get('material_contract') or not record['kernel'].get('source_engine'):
                        raise ValueError('CATALOG_LEGACY_KERNEL_CURRENT_CONTRACT_REQUIRED')
                    provenance.update({str(p):digest_file(p) for p in (path,contract_path)})
                    valid[sha]=record
                except (OSError,ValueError,KeyError,TypeError) as error:
                    candidate_rejections.append(dict(material=material,path=candidate['path'],reason=str(error)))
            if not valid:raise ValueError('CATALOG_CURRENT_SOURCE_KERNEL_REQUIRED')
            if len(valid)!=1:raise ValueError('CATALOG_SOURCE_KERNEL_AMBIGUOUS')
            record=next(iter(valid.values()))
            records.append(record)
        except (OSError,ValueError,KeyError,TypeError) as error:
            failures.append(dict(OWNER=material,REASON_CODE='CATALOG_SOURCE_PROGRAM_SELECTION_REJECTED',
                INPUT_STATE=list(candidates),EXPECTED='One unchanged source kernel and material',
                ACTUAL=str(error),ACTION_TAKEN='QUARANTINE_MATERIAL_CONTINUE_SIBLINGS'))
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    kernels_path=output/'kernels.json'
    kernels_path.write_text(json.dumps(dict(schema='solum.recorded-catalog-program-kernels/v1',
        kernels=records,source_selection=sorted(selected),provenance=provenance),indent=2)+'\n')
    result=prepare(kernels_path,output/'programs',matc,depth_contract)
    result['failures']=failures+result['failures']
    result.update(status='REJECTED' if result['failures'] else 'PREPARED_NOT_EXECUTED',
        affected_systems=len(systems),affected_renderers=len(renderers),
        candidate_rejections=candidate_rejections,
        source_ledger_sha256=digest_file(ledger_path),source_package_prefix=source_package_prefix)
    (output/'programs'/'material_preparation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def acquire_owner_engine_functions(ledger_path,output):
    """Selected blocked Engine functions only; original file SHA1 is authority.
    Reuse the existing bounded dependency transport, not an Editor reinstall.
    """
    from vfx_parent_closure import inspect_source_gitdeps,acquire_source_gitdeps
    ledger=json.loads(Path(ledger_path).read_text());refs=set()
    for row in ledger['rows']:
        for candidates in row['kernel_candidates'].values():
            for candidate in candidates:
                for blocker in candidate['blockers']:
                    reason=blocker.get('reason_code','')
                    prefix='FUNCTION_BODY_OR_ADAPTER_UNAVAILABLE:'
                    if reason.startswith(prefix+'/Engine/'):refs.add(reason[len(prefix):])
    if not refs:raise ValueError('OWNER_ENGINE_FUNCTION_REQUESTS_EMPTY')
    root=Path(output);root.mkdir(parents=True,exist_ok=True)
    revision='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    locations=inspect_source_gitdeps({},revision,sorted(refs))
    report=dict(current_source_gitdeps_locations=locations,current_source_gitdeps_transport=locations,
        source_ledger_sha256=digest_file(Path(ledger_path)),runtime_credit=False)
    for row in report['current_source_gitdeps_transport']['rows']:
        row['original_binary_identity_preserved']=True
    receipt=root/'source_engine_functions.json'
    receipt.write_text(json.dumps(report,indent=2)+'\n')
    result=acquire_source_gitdeps(report,root/'Content',prefix='Engine/Content/')
    report['acquisition']=result;receipt.write_text(json.dumps(report,indent=2)+'\n')
    return report


def apply_effective_owner_texture_sampling(resources,supplement):
    """Native loaded UE properties for stock textures saved in older versions.
    No conversion based merely on a name/version. Exact exported source bytes,
    mount path and Editor package are joined before changing sampling metadata.
    """
    root=Path(supplement);index_path=root/'stage2_index.json';index=json.loads(index_path.read_text())
    if index.get('errors') or not index.get('engine_version','').startswith('5.1.1-'):
        raise ValueError('SOURCE_EFFECTIVE_TEXTURE_INDEX_REQUIRED')
    wrap={'TA_Wrap':'REPEAT','TA_Clamp':'CLAMP','TA_Mirror':'MIRROR'}
    for extra in index.get('extra_resources',[]):
        package=extra['package'];name=package.rsplit('/',1)[-1];identity=package+'.'+name
        matches=[r for r in resources['textures'] if r['object']==identity]
        if not matches:continue
        if len(matches)!=1:raise ValueError('SOURCE_EFFECTIVE_TEXTURE_IDENTITY_DUPLICATE')
        row=matches[0]
        if row['state']!='VERIFIED_EXPORTED' or row['source_sha256']!=extra['source_sha256']:
            raise ValueError('SOURCE_EFFECTIVE_TEXTURE_BYTES_REQUIRED')
        source=Path(row['source_path'])
        files=[f for f in extra['files'] if f['path'].endswith('.uasset')]
        if len(files)!=1 or source.resolve()!=(root/files[0]['path']).resolve() or digest_file(source)!=extra['source_sha256']:
            raise ValueError('SOURCE_EFFECTIVE_TEXTURE_MOUNT_REQUIRED')
        editor_path=root/(name+'.editor.json');editor=json.loads(editor_path.read_text())
        objects=[o for o in editor.get('objects',[]) if o.get('class','').endswith('Texture2D')]
        if editor.get('status')!='EXPORTED' or editor.get('package')!=package or len(objects)!=1 or editor.get('package_saved') is not False:
            raise ValueError('SOURCE_EFFECTIVE_TEXTURE_EDITOR_REQUIRED')
        p={r['name']:r['value_ue_text'] for r in objects[0]['properties']}
        if p.get('SRGB') not in ('True','False') or p.get('AddressX') not in wrap or p.get('AddressY') not in wrap:
            raise ValueError('SOURCE_EFFECTIVE_TEXTURE_SAMPLING_FIELDS_REQUIRED')
        row['sampling'].update(color_space='SRGB_COLOR' if p['SRGB']=='True' else 'LINEAR_DATA',
            color_space_basis='ACTUAL_UE51_EDITOR_LOADED_TEXTURE',address_u=wrap[p['AddressX']],address_v=wrap[p['AddressY']],
            address_u_basis='ACTUAL_UE51_EDITOR_LOADED_TEXTURE',address_v_basis='ACTUAL_UE51_EDITOR_LOADED_TEXTURE')
        row['source_effective_sampling_receipt']=dict(path=str(editor_path),sha256=digest_file(editor_path),
            index_sha256=digest_file(index_path),engine=index['engine_version'])
    return resources


def source_renderer_order_profile(properties,ribbon=False,light=False):
    """Cold native property/binding contract, not inferred from packet fields.

    Unsupported host aliases/current renderer-enable stores stay fail-closed.
    Missing serialized native defaults require the existing Editor property
    projection, not guessed enum/default values.
    """
    modes={'None':'NONE','ViewDepth':'VIEW_DEPTH','ViewDistance':'VIEW_DISTANCE',
        'CustomAscending':'CUSTOM_ASCENDING','CustomDecending':'CUSTOM_DESCENDING'}
    # Ribbons have their own ID/link/age path ordering, not Mesh/Sprite SortMode.
    mode='NONE' if ribbon or light else modes.get(properties.get('SortMode'))
    if mode is None:raise ValueError('SOURCE_RENDERER_SORT_MODE_UNASSESSED')
    only='False' if ribbon or light else properties.get('bSortOnlyWhenTranslucent')
    if only not in ('True','False'):raise ValueError('SOURCE_RENDERER_SORT_TRANSLUCENT_RULE_UNASSESSED')
    hint=int(properties['SortOrderHint'])
    if not -(1<<31)<=hint<(1<<31):raise ValueError('SOURCE_RENDERER_ORDER_HINT_RANGE_INVALID')
    enabled=properties.get('RendererEnabledBinding','')
    if not enabled or re.search(r'Name="',enabled):
        raise ValueError('SOURCE_RENDERER_CURRENT_ENABLED_HOST_STORE_REQUIRED')
    def dataset(key,required=False):
        text=properties.get(key,'')
        if not text:raise ValueError('SOURCE_RENDERER_BINDING_UNASSESSED:'+key)
        if re.search(r'BoundVariable=\([^)]*Name=',text):
            raise ValueError('SOURCE_RENDERER_HOST_BINDING_REQUIRED:'+key)
        bound='bBindingExistsOnSource=True' in text
        if not bound:
            if required:raise ValueError('SOURCE_RENDERER_REQUIRED_DATASET_MISSING:'+key)
            return None
        if 'bIsCachedParticleValue=True' not in text:raise ValueError('SOURCE_RENDERER_NONPARTICLE_BINDING_REQUIRED:'+key)
        match=re.search(r'DataSetVariable=\(Name="([^"]+)"',text)
        if not match:raise ValueError('SOURCE_RENDERER_DATASET_IDENTITY_UNASSESSED:'+key)
        field='Particles.'+match[1]
        if not re.fullmatch(r'Particles\.[A-Za-z_][A-Za-z0-9_.]*',field):
            raise ValueError('SOURCE_RENDERER_DATASET_NAME_INVALID:'+field)
        # Canonical Java Field.source owns storage/type admission. Do not
        # introduce a second field table that can drift from the executor.
        return field
    position=dataset('PositionBinding',required=True)
    if position!='Particles.Position':raise ValueError('SOURCE_RENDERER_POSITION_ALIAS_CONSUMER_REQUIRED')
    return dict(schema='solum.source-renderer-order/v1',mode=mode,only_translucent=only=='True',
        custom_field=dataset('CustomSortingBinding') if mode.startswith('CUSTOM_') else None,
        visibility_field=None if ribbon or light else dataset('RendererVisibilityTagBinding'),
        visibility_value=0 if ribbon or light else int(properties['RendererVisibility']),
        position_field=position,sort_order_hint=hint,
        renderer_enable='UNBOUND_NATIVE_TRUE',
        source_authority=('UE5.1 Light per-particle enabled/visibility profile; no triangle SortIndices' if light else
            'UE5.1 Ribbon fullID/path sort + RendererBase enable/visibility' if ribbon else
            'UE5.1 NiagaraRenderer::SortIndices/IsRendererEnabled;NiagaraRendererMeshes/Sprites::InitializeSortInfo'),
        equal_key_order='UE_STABILITY_UNSPECIFIED',gpu_precision_parity='UNVERIFIED')


def source_ribbon_profile(properties,required_inputs):
    """Cold source-property closure; runtime CVars/current view are separate.
    Never marks a source root capture-ready merely because this profile exists.
    """
    p=properties
    if p.get('Shape')!='Plane' or p.get('FacingMode')!='Screen' or p.get('WidthSegmentationCount')!='1':
        raise ValueError('SOURCE_RIBBON_PLANE_SCREEN_SINGLE_WIDTH_REQUIRED')
    if set(required_inputs)&{'sourceVertexNormalWS','sourceTangentCameraVector','sourceUv1'}:
        raise ValueError('SOURCE_RIBBON_RAW_FRAME_OR_UV1_PRODUCER_REQUIRED')
    order=source_renderer_order_profile(p,ribbon=True)
    def bound(key,name,required=True):
        value=p.get(key)
        if not value or re.search(r'BoundVariable=\([^)]*Name=',value):
            raise ValueError('SOURCE_RIBBON_DATASET_BINDING_REQUIRED:'+key)
        if 'bIsCachedParticleValue=True' not in value:
            raise ValueError('SOURCE_RIBBON_PARTICLE_BINDING_REQUIRED:'+key)
        actual=re.search(r'DataSetVariable=\(Name="([^"]+)"',value)
        if actual is None or actual[1]!=name:
            raise ValueError('SOURCE_RIBBON_DATASET_ALIAS_REQUIRED:'+key)
        exists='bBindingExistsOnSource=True' in value
        if required and not exists:raise ValueError('SOURCE_RIBBON_REQUIRED_DATASET_MISSING:'+key)
        return exists
    bound('RibbonIdBinding','RibbonID');bound('PositionBinding','Position')
    bound('ColorBinding','Color');bound('RibbonWidthBinding','RibbonWidth')
    twist=bound('RibbonTwistBinding','RibbonTwist',False)
    link=bound('RibbonLinkOrderBinding','RibbonLinkOrder',False)
    age=bound('NormalizedAgeBinding','NormalizedAge',False)
    uv=source_ribbon_uv_profile(p.get('UV0Settings'),'DIRECT_NO_DEFAULTS')
    if uv['distribution']==3 or uv['override_u'] or uv['override_v']:
        raise ValueError('SOURCE_RIBBON_PARTICLE_UV_OVERRIDE_PRODUCER_REQUIRED')
    if (not link or uv['leading_smooth'] or uv['trailing_smooth']) and not age:
        raise ValueError('SOURCE_RIBBON_NORMALIZED_AGE_DATASET_REQUIRED')
    mode=p.get('TessellationMode')
    if mode not in ('Automatic','Custom','Disabled'):raise ValueError('SOURCE_RIBBON_TESSELLATION_MODE_UNASSESSED')
    try:
        tension=float(p['CurveTension']);factor=int(p['TessellationFactor']);angle=float(p['TessellationAngle'])
    except (KeyError,ValueError):raise ValueError('SOURCE_RIBBON_NUMERIC_PROPERTIES_REQUIRED')
    if not math.isfinite(tension) or not 0<=tension<=1 or factor<1 or not math.isfinite(angle) or angle<0:
        raise ValueError('SOURCE_RIBBON_NUMERIC_PROPERTIES_INVALID')
    for key in ('bUseConstantFactor','bScreenSpaceTessellation'):
        if p.get(key) not in ('True','False'):raise ValueError('SOURCE_RIBBON_BOOL_PROPERTY_REQUIRED:'+key)
    return dict(schema='solum.source-ribbon-profile/v1',shape='PLANE',facing='SCREEN',width_segments=1,
        full_ids=True,sort_key='Particles.RibbonLinkOrder' if link else 'Particles.NormalizedAge',
        has_twist=twist,curve_tension=tension,uv0=uv,renderer_order=order,
        tessellation_mode=mode,custom_factor=factor,
        custom_min_angle_radians=math.radians(1 if 0<angle<1 else angle),
        custom_constant=p['bUseConstantFactor']=='True',custom_screen=p['bScreenSpaceTessellation']=='True',
        disable_backface_culling=True,runtime_controls='REQUIRED_FROM_CURRENT_RENDERER_OWNER_NOT_CAPTURED_DEFAULTS',
        physical_execution=False)


def source_light_profile(properties):
    """Exact Light reader/default closure, no material/mesh slot or fake light.
    UE51 NiagaraRendererLights::GenerateDynamicData. Photometric executor and
    current shading-path/settings inputs are independent admission gates.
    """
    p=properties
    enabled=p.get('RendererEnabledBinding','')
    if not enabled or re.search(r'Name="',enabled):raise ValueError('SOURCE_LIGHT_CURRENT_RENDERER_ENABLED_HOST_REQUIRED')
    def binding(key,name,width,kind='FLOAT',fallback=None):
        text=p.get(key)
        if not text or 'bIsCachedParticleValue=True' not in text or re.search(r'BoundVariable=\([^)]*Name=',text):
            raise ValueError('SOURCE_LIGHT_PARTICLE_BINDING_REQUIRED:'+key)
        parsed=parse_export_text(text)
        dataset=parsed.get('DataSetVariable',{})
        if dataset.get('Name')!=name:raise ValueError('SOURCE_LIGHT_DATASET_ALIAS_REQUIRED:'+key)
        exists=parsed.get('bBindingExistsOnSource',False)
        if type(exists) is not bool:raise ValueError('SOURCE_LIGHT_BINDING_FLAG_INVALID:'+key)
        default=fallback
        if default is None:
            raw=parsed.get('RootVariable',{}).get('VarData')
            if not isinstance(raw,list) or len(raw)!=width*4 or any(type(v) is not int or not 0<=v<=255 for v in raw):
                if exists:default=None
                else:raise ValueError('SOURCE_LIGHT_BINDING_DEFAULT_BYTES_REQUIRED:'+key)
            else:
                default=list(struct.unpack('<'+('i' if kind in ('INT','BOOL') else 'f')*width,bytes(raw)))
        if default is not None and not isinstance(default,str) and any(not math.isfinite(v) for v in default):
            raise ValueError('SOURCE_LIGHT_DEFAULT_NONFINITE:'+key)
        return dict(field='Particles.'+name if exists else None,width=width,kind=kind,default=default)
    def boolean(key):
        if p.get(key) not in ('True','False'):raise ValueError('SOURCE_LIGHT_BOOL_PROPERTY_REQUIRED:'+key)
        return p[key]=='True'
    inverse=boolean('bUseInverseSquaredFalloff')
    readers=dict(position=binding('PositionBinding','Position',3,fallback='CURRENT_LOCAL_ZERO_OR_WORLD_COMPONENT_LOCATION'),
        color=binding('ColorBinding','Color',4),radius=binding('RadiusBinding','LightRadius',1),
        enabled=binding('LightRenderingEnabledBinding','LightEnabled',1,'BOOL',[1]),
        visibility=binding('RendererVisibilityTagBinding','VisibilityTag',1,'INT',[0]),
        scattering=binding('VolumetricScatteringBinding','LightVolumetricScattering',1))
    if not inverse:readers['exponent']=binding('LightExponentBinding','LightExponent',1,fallback=[float(p['DefaultExponent'])])
    add=parse_export_text(p['ColorAdd'])
    if not isinstance(add,dict) or set(add)!={'X','Y','Z'}:raise ValueError('SOURCE_LIGHT_COLOR_ADD_SHAPE_INVALID')
    scale=float(p['RadiusScale']);color_add=[add[c] for c in ('X','Y','Z')]
    if not math.isfinite(scale) or any(type(v) not in (int,float) or not math.isfinite(v) for v in color_add):
        raise ValueError('SOURCE_LIGHT_SCALARS_NONFINITE')
    override=boolean('bOverrideInverseExposureBlend')
    return dict(schema='solum.source-light-profile/v1',readers=readers,radius_scale=scale,color_add=color_add,
        inverse_squared=inverse,alpha_scales_brightness=boolean('bAlphaScalesBrightness'),
        affects_translucency=boolean('bAffectsTranslucency'),allow_cull_proxies=boolean('bAllowInCullProxies'),
        visibility_value=int(p['RendererVisibility']),sort_order_hint=int(p['SortOrderHint']),
        inverse_exposure_blend=float(p['InverseExposureBlend']) if override else 'CURRENT_NIAGARA_SETTINGS_REQUIRED',
        source_shading_path='DEFERRED_ONLY',physical_execution=False,
        executor='REQUIRED_SOURCE_LIGHT_NOT_GENERIC_RECIPE_LIGHT')


def source_sprite_profile(properties,local_space=False):
    """Cold source admission from actual renderer bindings, never particle has().
    Default bytes match NiagaraRendererSprites.cpp pinned UE5.1 VF defaults.
    Global pixel-coverage CDO/config selection is intentionally an input, not
    fabricated by the serialized renderer's 'Automatic' property.
    """
    p=properties
    if p.get('bRemoveHMDRollInVR')!='False' or p.get('bUseMaterialCutoutTexture')!='False':
        raise ValueError('SOURCE_SPRITE_NON_HMD_QUAD_REQUIRED')
    if p.get('PixelCoverageBlend') not in (None,'1.000000'):
        raise ValueError('SOURCE_SPRITE_PIXEL_COVERAGE_BLEND_CONSUMER_REQUIRED')
    alignment={'Unaligned':'UNALIGNED','VelocityAligned':'VELOCITY','CustomAlignment':'CUSTOM'}.get(p.get('Alignment'))
    if alignment is None or p.get('FacingMode') not in ('FaceCamera','CustomFacingVector'):
        raise ValueError('SOURCE_SPRITE_FACING_PROFILE_UNSUPPORTED')
    grid=[float(v) for v in re.findall(r'[XY]=([-+0-9.eE]+)',p.get('SubImageSize',''))]
    if len(grid)!=2 or any(v!=int(v) or not 1<=v<=16 for v in grid):
        raise ValueError('SOURCE_SPRITE_GRID_UNSUPPORTED')
    pivot_match=re.fullmatch(r'\(X=([-+0-9.eE]+),Y=([-+0-9.eE]+)\)',p.get('PivotInUVSpace',''))
    if not pivot_match:raise ValueError('SOURCE_SPRITE_PIVOT_PROFILE_UNSUPPORTED')
    pivot=[float(v) for v in pivot_match.groups()]
    if not all(math.isfinite(v) for v in pivot):raise ValueError('SOURCE_SPRITE_PIVOT_NONFINITE')
    names={'PositionBinding':('Position',None),'ColorBinding':('Color',None),
        'SpriteSizeBinding':('SpriteSize',None),'VelocityBinding':('Velocity',(0,0,0)),
        'SpriteFacingBinding':('SpriteFacing',(1,0,0)),'SpriteAlignmentBinding':('SpriteAlignment',(1,0,0)),
        'SpriteRotationBinding':('SpriteRotation',(0,)),'CameraOffsetBinding':('CameraOffset',(0,)),
        'UVScaleBinding':('UVScale',(1,1)),'PivotOffsetBinding':('PivotOffset',(.5,.5)),
        'SubImageIndexBinding':('SubImageIndex',(0,))}
    bindings={}
    for key,(name,default) in names.items():
        text=p.get(key,'')
        if not re.search(r'DataSetVariable=\(Name="'+re.escape(name)+'"',text):
            raise ValueError('SOURCE_SPRITE_DATASET_ALIAS_UNASSESSED:'+key)
        if re.search(r'BoundVariable=\([^)]*Name=',text):
            raise ValueError('SOURCE_SPRITE_HOST_OVERRIDE_UNASSESSED:'+key)
        bound='bBindingExistsOnSource=True' in text
        if default is None and not bound:raise ValueError('SOURCE_SPRITE_REQUIRED_BINDING_MISSING:'+key)
        if not bound and default is not None:
            match=re.search(r'RootVariable=\(VarData=\(([^)]*)\)',text)
            data=bytes(int(v) for v in match[1].split(',')) if match else b''
            if data!=struct.pack('<'+'f'*len(default),*default):
                raise ValueError('SOURCE_SPRITE_DEFAULT_BYTES_MISMATCH:'+key)
        bindings[key]=dict(bound=bound,dataset=name,default=default)
    if bindings['PivotOffsetBinding']['bound']:
        raise ValueError('SOURCE_SPRITE_CURRENT_PIVOT_CONSUMER_REQUIRED')
    return dict(schema='solum.source-sprite-world-quad/v1',alignment=alignment,
        pivot_uv=pivot,local_space=bool(local_space),
        custom_facing=p['FacingMode']=='CustomFacingVector',bindings=bindings,
        grid=[int(v) for v in grid],blend=p.get('bSubImageBlend')=='True',
        pixel_coverage_mode=p.get('PixelCoverageMode','UNKNOWN'),
        pixel_coverage_global_selection='CURRENT_SOURCE_CONFIG_REQUIRED',
        source_rotation_units='DEGREES_RAW_DATASET_VF_CONVERTS_PI_OVER_180_THEN_ROTATION_SCALE_1',
        source_authority='UE5.1 NiagaraRendererSprites.cpp/GetTangents NiagaraSpriteVertexFactory.ush')


def source_subimage_contract(properties):
    """Renderer binding/default proof, independent of particle-field presence."""
    grid=[float(v) for v in re.findall(r'[XY]=([-+0-9.eE]+)',properties.get('SubImageSize',''))]
    if len(grid)!=2 or any(v!=int(v) or not 1<=v<=16 for v in grid):raise ValueError('SOURCE_SUBIMAGE_GRID_UNSUPPORTED')
    text=properties.get('SubImageIndexBinding','')
    if not re.search(r'DataSetVariable=\(Name="SubImageIndex"',text) or re.search(r'BoundVariable=\([^)]*Name=',text):
        raise ValueError('SOURCE_SUBIMAGE_BINDING_UNASSESSED')
    bound='bBindingExistsOnSource=True' in text
    if not bound:
        default=re.search(r'RootVariable=\(VarData=\(([^)]*)\)',text)
        if not default or bytes(int(v) for v in default[1].split(','))!=struct.pack('<f',0):
            raise ValueError('SOURCE_SUBIMAGE_DEFAULT_UNASSESSED')
    blend=properties.get('bSubImageBlend')
    if blend not in ('True','False'):raise ValueError('SOURCE_SUBIMAGE_BLEND_UNASSESSED')
    return dict(schema='solum.source-renderer-subimage/v1',grid=[int(v) for v in grid],bound=bound,blend=blend=='True',default=0)


def owner_resource_inventory(capture_path,reconciliation_path,resource_root,output,actor_plan_path=None,
                             prepared_material_paths=(),additional_kernel_paths=()):
    """All actual source renderer instances, not a first-reject runtime loop.

    Availability is deliberately separate from admission/physical execution.
    Native reflected resource references remain explicit when slot selection is
    unresolved; never pick a material just because its name looks plausible.
    """
    capture_path=Path(capture_path);capture=json.loads(capture_path.read_text())
    if capture['owner_gate']['status']!='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY':
        raise ValueError('OWNER_RESOURCE_SOURCE_GATE_REQUIRED')
    reconciliation=json.loads(Path(reconciliation_path).read_text())
    bindings={r['renderer']:r for r in reconciliation['current_material_dataset_bundle']['rows']}
    reference_pattern=r'/Game/[A-Za-z0-9_/-]+\.[A-Za-z0-9_]+'
    requests=[];references=set()
    for component in capture['component_tracks']:
        for emitter in component['emitters']:
            for renderer in emitter['renderers']:
                props={p['name']:p['value_ue_text'] for p in renderer['properties']['properties']}
                meshes=sorted(set(re.findall(reference_pattern,props.get('Meshes',''))))
                material_property='OverrideMaterials' if props.get('bOverrideMaterials')=='True' else 'Material'
                materials=sorted(set(re.findall(reference_pattern,props.get(material_property,''))))
                references.update(materials)
                requests.append(dict(instance_id=component['instance_id'],source_system=component['system'],
                    source_renderer=renderer['owner'],source_emitter_handle=emitter['emitter_handle'],
                    cache_emitter=emitter['cache_emitter_name'],local_space=emitter['local_space'],
                    renderer_class=renderer['class'],source_meshes=meshes,source_materials=materials,
                    source_properties=props,material_selection='EXPLICIT_NATIVE_PROPERTY' if materials else
                    'STATIC_MESH_SLOT_OR_COMPONENT_CONTEXT_REQUIRED'))
    provenance={str(capture_path):digest_file(capture_path),str(reconciliation_path):digest_file(Path(reconciliation_path))}
    if actor_plan_path:
        plan=json.loads(Path(actor_plan_path).read_text());source=plan['source']
        expected_class=source['package']+'.'+source['package'].rsplit('/',1)[-1]+'_C'
        if capture['actor_class']!=expected_class or digest_file(Path(source['path']))!=source['sha256']:
            raise ValueError('OWNER_SLOT_SOURCE_PROVENANCE_MISMATCH')
        missing={r['source_renderer']:r for r in requests if not r['source_materials']
                 and r['renderer_class'].endswith('NiagaraMeshRendererProperties')}
        doc=dict(source=source,renderers=[dict(object=identity,class_='NiagaraMeshRendererProperties',
            references=row['source_meshes']) for identity,row in missing.items()],
            game_dependencies=[dict(object=m,class_='StaticMesh') for m in sorted({m for r in missing.values() for m in r['source_meshes']})])
        for dependency in doc['game_dependencies']:dependency['class']=dependency.pop('class_')
        for renderer in doc['renderers']:renderer['class']=renderer.pop('class_')
        slots={r['owner']:r for r in resolve_mesh_slot_materials(doc)}
        for row in requests:
            proof=slots.get(row['source_renderer'])
            if proof is None:continue
            row['source_material_selection_proof']=proof
            if proof['status']=='VERIFIED_SINGLE_SLOT':
                row['source_materials']=[proof['material']];references.add(proof['material'])
                row['material_selection']='VERIFIED_ORIGINAL_STATIC_MESH_SINGLE_SLOT'
        provenance[str(actor_plan_path)]=digest_file(Path(actor_plan_path))
    kernels,programs,meshes,_errors=recorded_resource_candidates(requests,resource_root,provenance,
        prepared_material_paths,additional_kernel_paths)
    kinds,gaps=join_recorded_resource_requests(requests,bindings,kernels,programs,meshes)
    result=dict(schema='solum.recorded-owner-resource-inventory/v1',
        provenance=provenance,
        source_components=len(capture['component_tracks']),source_systems=len({r['source_system'] for r in requests}),
        source_renderer_instances=len(requests),renderer_classes=kinds,shared_join_actions=gaps,rows=requests,
        admitted=False,physical_execution=False,visual_parity='NOT_TESTED',
        warning='Candidate availability is not execution; all independent source renderer instances retained')
    Path(output).write_text(json.dumps(result,indent=2)+'\n')
    return result


def prepared_catalog_mesh_paths(receipt_paths,provenance,errors):
    paths=[]
    for receipt_path in map(Path,receipt_paths):
        try:
            document=json.loads(receipt_path.read_text());provenance[str(receipt_path)]=digest_file(receipt_path)
            if document.get('schema')!='solum.recorded-catalog-built-mesh-preparation/v1':
                raise ValueError('CATALOG_PREPARED_MESH_SCHEMA_REQUIRED')
            source=Path(document['collection'])
            if digest_file(source)!=document['source_collection_sha256']:
                raise ValueError('CATALOG_PREPARED_MESH_COLLECTION_STALE')
            provenance[str(source)]=document['source_collection_sha256']
            for row in document['rows']:
                try:
                    metadata=Path(row['metadata']);payload=Path(row['payload'])
                    if (not metadata.resolve().is_relative_to(receipt_path.parent.resolve())
                            or not payload.resolve().is_relative_to(receipt_path.parent.resolve())
                            or digest_file(metadata)!=row['metadata_sha256'] or digest_file(payload)!=row['sha256']):
                        raise ValueError('CATALOG_PREPARED_MESH_FILE_IDENTITY_STALE')
                    value=json.loads(metadata.read_text())
                    if mesh_identity(value)!=row['object']:raise ValueError('CATALOG_PREPARED_MESH_OBJECT_MISMATCH')
                    verify_mesh(payload.read_bytes(),value)
                    paths.append(metadata);provenance[str(metadata)]=row['metadata_sha256'];provenance[str(payload)]=row['sha256']
                except (OSError,ValueError,KeyError,TypeError) as error:
                    errors.append(dict(OWNER='RecordedCatalogMeshIndex',REASON_CODE='PREPARED_MESH_ITEM_REJECTED',
                        INPUT_STATE=row.get('object'),EXPECTED='Exact saved source,metadata and payload identities',
                        ACTUAL=str(error),ACTION_TAKEN='Quarantine item; continue siblings'))
        except (OSError,ValueError,KeyError,TypeError) as error:
            errors.append(dict(OWNER='RecordedCatalogMeshIndex',REASON_CODE='PREPARED_MESH_RECEIPT_REJECTED',
                INPUT_STATE=str(receipt_path),EXPECTED='Immutable collected/converted resource receipt',
                ACTUAL=str(error),ACTION_TAKEN='Quarantine receipt; continue siblings'))
    return paths


def apply_prepared_mesh_slots(requests,metadata_paths,provenance):
    """Only one active source section with bOverrideMaterials=False.

    Multiple active sections, overridden/null materials and dynamic binding stay unresolved;
    do not turn a convenient default into the selected source material.
    """
    candidates={}
    for path in metadata_paths:
        metadata=json.loads(Path(path).read_text());source=metadata['source'];identity=mesh_identity(metadata)
        slots=source.get('source_static_material_slots',[]);sections=metadata['geometry'].get('source_sections',[])
        if len(sections)!=1:continue
        slot=sections[0]['material_index']
        if (not isinstance(slots,list) or type(slot) is not int or not 0<=slot<len(slots)
                or not isinstance(slots[slot],str)
                or not re.fullmatch(r'/(?:Game|Engine)/[A-Za-z0-9_/-]+\.[A-Za-z0-9_]+',slots[slot])):continue
        candidates.setdefault(identity,[]).append((Path(path),source,slots[slot],slot,len(slots)))
    for row in requests:
        if row['source_materials'] or len(row['source_meshes'])!=1 or row.get('source_properties',{}).get('bOverrideMaterials')!='False':continue
        matches=candidates.get(row['source_meshes'][0],[])
        if len(matches)!=1:continue
        path,source,material,slot,slot_count=matches[0]
        try:
            asset=Path(source['path']);capture_path=Path(source['built_capture']);collection=Path(source['collection'])
            valid=(digest_file(asset)==source['sha256'] and digest_file(capture_path)==source['built_capture_sha256']
                   and digest_file(collection)==source['collection_sha256'])
        except (OSError,KeyError,TypeError):valid=False
        if not valid:
            row['input_gaps'].append('SOURCE_BUILT_MESH_SLOT_PROOF_STALE');continue
        for p in (asset,capture_path,collection):provenance[str(p)]=digest_file(p)
        proof=dict(status='VERIFIED_SINGLE_SLOT' if slot_count==1 else 'VERIFIED_SINGLE_ACTIVE_SECTION',
            mesh=row['source_meshes'][0],source_export=row['source_meshes'][0],material_index=slot,
            material=material,source_path=str(asset),source_sha256=source['sha256'],built_capture=str(capture_path),
            built_capture_sha256=source['built_capture_sha256'],metadata=str(path),
            authority='ACTUAL_UE51_UStaticMesh_STATIC_MATERIALS_WITH_EXPLICIT_NON_OVERRIDE_RENDERER')
        row.update(source_materials=[material],source_material_selection_proof=proof,
            material_selection='VERIFIED_SOURCE_BUILT_STATIC_MESH_SINGLE_SLOT')


def recorded_resource_candidates(requests,resource_root,provenance,prepared_material_paths=(),
                                 additional_kernel_paths=(),*,collect_errors=False,prepared_mesh_paths=()):
    """One index for owner and catalogue joins; never compile/re-extract here."""
    resource_root=Path(resource_root);kernels={};meshes={};programs={};errors=[]
    references=sorted({m for row in requests for m in row['source_materials']})
    def load(path):
        document=json.loads(path.read_text());provenance[str(path)]=digest_file(path)
        return document
    def failure(path,error):
        if not collect_errors:raise error
        errors.append(dict(OWNER='RecordedResourceIndex',REASON_CODE='RESOURCE_CANDIDATE_INVALID',
            INPUT_STATE=str(path),EXPECTED='source-identified hash-verified existing resource',
            ACTUAL=str(error),ACTION_TAKEN='QUARANTINE_RESOURCE_CONTINUE_SIBLINGS'))
    for path in sorted({*resource_root.rglob('kernels.json'),*(Path(p) for p in additional_kernel_paths)}):
        try:document=load(path)
        except (OSError,ValueError,KeyError,TypeError) as error:failure(path,error);continue
        for row in document.get('kernels',[]):
            try:
                identity=_material_identity(row,list(references))
                if identity:
                    kernel=row['kernel'];kernels.setdefault(identity,[]).append(dict(path=str(path),
                        input_sha256=kernel['input_sha256'],status=kernel['status'],blockers=kernel['blockers'],
                        kernel_sha256=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
            except (OSError,ValueError,KeyError,TypeError) as error:failure(path,error)
    for path in sorted({*resource_root.rglob('material_preparation.json'),*(Path(p) for p in prepared_material_paths)}):
        try:document=load(path)
        except (OSError,ValueError,KeyError,TypeError) as error:failure(path,error);continue
        if document.get('schema')!='solum.recorded-source-material-preparation/v1':continue
        provenance[str(path)]=digest_file(path)
        for row in document['rows']:
            try:
                source=row['source_identity'];contract=json.loads(Path(source).read_text())
                key='instance' if contract.get('material_instances') else 'material'
                identity=_material_identity({key:source},list(references))
                if not identity:continue
                hashes_valid=all(Path(p['path']).is_file() and digest_file(Path(p['path']))==p['sha256']
                    for p in row['programs'].values())
                candidates=kernels.get(identity,[])
                matches=[k for k in candidates if k['kernel_sha256']==row['kernel_sha256']
                         and k['status']=='LOWERED_HOST_ONLY' and not k['blockers']]
                if hashes_valid and matches and row['stream_contract']==SOURCE_INDEXED_MATERIAL_STREAM:
                    programs.setdefault(identity,[]).append(dict(receipt=str(path),kernel_sha256=row['kernel_sha256'],
                        source_identity=source,programs=row['programs'],stream_contract=row['stream_contract'],
                        source_subuv_transport=row.get('source_subuv_transport','NOT_DECLARED')))
                elif not hashes_valid and collect_errors:raise ValueError('PREPARED_PROGRAM_HASH_MISMATCH:'+identity)
            except (OSError,ValueError,KeyError,TypeError) as error:failure(path,error);continue
    for path in sorted({*resource_root.rglob('*.mesh.json'),*(Path(p) for p in prepared_mesh_paths)}):
        try:
            document=load(path)
            identity=mesh_identity(document);payload=path.with_name(path.name.removesuffix('.mesh.json')+'.svxm3')
            if payload.exists():
                verify_mesh(payload.read_bytes(),document)
                meshes.setdefault(identity,[]).append(dict(path=str(payload),metadata=str(path),sha256=digest_file(payload)))
        except (OSError,ValueError,KeyError,TypeError) as error:failure(path,error)
    return kernels,programs,meshes,errors


def join_recorded_resource_requests(requests,bindings,kernels,programs,meshes,*,catalog=False):
    gaps={};kinds={}
    for row in requests:
        kind=row['renderer_class'].rsplit('.',1)[-1];kinds[kind]=kinds.get(kind,0)+1
        row['material_binding']=bindings.get(row['source_renderer'],{}).get('source_renderer_material')
        row['kernel_candidates']={m:kernels.get(m,[]) for m in row['source_materials']}
        row['prepared_program_candidates']={m:programs.get(m,[]) for m in row['source_materials']}
        row['mesh_candidates']={m:meshes.get(m,[]) for m in row['source_meshes']}
        causes=list(row.get('input_gaps',[]))
        if row.get('source_header_scope')=='SOURCE_METADATA_ONLY_NOT_OLD_CAPTURE_CONTEXT':
            causes.append('ORIGINAL_RECORDED_CONTEXT_CERTIFICATE_REQUIRED')
        if row['material_binding'] is None and kind not in ('NiagaraComponentRendererProperties','NiagaraLightRendererProperties'):
            causes.append('SOURCE_MATERIAL_DATASET_BINDING_UNAVAILABLE')
        if kind=='NiagaraComponentRendererProperties':causes.append('COMPONENT_CURRENT_WORLD_CONSUMER_REQUIRED')
        elif kind!='NiagaraLightRendererProperties':
            if not row['source_materials']:causes.append('MATERIAL_SLOT_SELECTION_UNASSESSED')
            if any(not k for k in row['kernel_candidates'].values()):causes.append('ORIGINAL_MATERIAL_KERNEL_NOT_PREPARED')
            if any(k and not any(c['status']=='LOWERED_HOST_ONLY' and not c['blockers'] for c in k)
                    for k in row['kernel_candidates'].values()):causes.append('SOURCE_MATERIAL_CAPABILITY_NOT_LOWERED')
            if any(not p for p in row['prepared_program_candidates'].values()):causes.append('ORIGINAL_MATERIAL_PROGRAM_NOT_PREPARED')
        if kind=='NiagaraMeshRendererProperties':
            if not row['source_meshes'] or any(not m for m in row['mesh_candidates'].values()):
                causes.append('ORIGINAL_GEOMETRY_PAYLOAD_NOT_PREPARED')
            allowed_facing=('Default','CameraPlane','Velocity','CameraPosition') if catalog else ('Default','CameraPlane')
            if row['source_properties'].get('FacingMode') not in allowed_facing:
                causes.append('RECORDED_MESH_FACING_CONSUMER_NOT_CONNECTED')
            if row['source_properties'].get('FacingMode')=='CameraPosition' and row['source_properties'].get('bLockedAxisEnable')!='False':
                causes.append('RECORDED_MESH_LOCKED_AXIS_CONSUMER_NOT_CONNECTED')
        if kind=='NiagaraSpriteRendererProperties' and not catalog:causes.append('RECORDED_SPRITE_RESOURCE_RECIPE_NOT_CONNECTED')
        if catalog and kind not in ('NiagaraMeshRendererProperties','NiagaraSpriteRendererProperties','NiagaraRibbonRendererProperties','NiagaraLightRendererProperties','NiagaraComponentRendererProperties'):
            causes.append('SOURCE_RENDERER_CONSUMER_UNASSESSED')
        row['remaining_join_actions']=causes
        row['admitted']=False;row['physical_executed']=False
        for cause in causes:gaps[cause]=gaps.get(cause,0)+1
    return kinds,gaps


def native_object_references(text):
    """Object paths in UE text, including Engine/plugin mounts, not class tags."""
    pattern=r'/[A-Za-z_][A-Za-z0-9_]*/[A-Za-z0-9_/-]+\.[A-Za-z0-9_]+'
    return sorted({p for p in re.findall(pattern,text) if not p.startswith('/Script/')})


def catalog_resource_inventory(readiness_path,reconciliation_path,resource_root,output,
                               prepared_material_paths=(),additional_kernel_paths=(),existing_owner_ledger=None,
                               prepared_mesh_receipts=()):
    """Join every source renderer to existing resources, with native headers separate.

    Serialized source requirements are not fabricated compiled binding flags.
    An unsafe root/renderer is retained with a causal gap while siblings proceed.
    """
    readiness_path=Path(readiness_path);readiness=json.loads(readiness_path.read_text())
    if readiness.get('schema')!='solum.recorded-catalog-readiness/v1':
        raise ValueError('CATALOG_READINESS_SCHEMA_REQUIRED')
    reconciliation_path=Path(reconciliation_path);reconciliation=json.loads(reconciliation_path.read_text())
    bindings={r['renderer']:r for r in reconciliation['current_material_dataset_bundle']['rows']}
    provenance={str(p):digest_file(p) for p in (readiness_path,reconciliation_path)}
    requests=[];errors=[]
    for root in readiness['rows']:
        native={};source_gaps=[]
        source_evidence=root.get('source_renderer_evidence')
        if source_evidence:
            path=Path(source_evidence['path'])
            if not path.is_file() or digest_file(path)!=source_evidence['sha256']:
                source_gaps.append('SAVED_SOURCE_INVENTORY_STALE')
            else:provenance[str(path)]=source_evidence['sha256']
        else:source_gaps.append('SAVED_SOURCE_INVENTORY_PROVENANCE_UNAVAILABLE')
        try:
            header_sources=[(path,False) for path in root['local_capture_metadata']]
            observation=root.get('resource_source_header')
            if observation:
                observed=Path(observation['path']);collection=Path(observation['collection'])
                receipt=json.loads(collection.read_text());relative=observed.resolve().relative_to(collection.parent.resolve()).as_posix()
                if (observation.get('old_capture_context_certified') is not False
                        or digest_file(observed)!=observation['sha256']
                        or receipt.get('schema')!='solum.recorded-catalog-resource-collection/v1'
                        or not receipt.get('submitted_source_sha256') or not receipt.get('authority_sha256')
                        or receipt['files'][relative]['sha256']!=observation['sha256']):
                    raise ValueError('CATALOG_RESOURCE_ONLY_HEADER_IDENTITY_STALE')
                provenance[str(collection)]=digest_file(collection)
                header_sources.append((str(observed),True))
            for path,resource_only in header_sources:
                path=Path(path);header=json.loads(path.read_text());provenance[str(path)]=digest_file(path)
                if header['system']!=root['asset']:raise ValueError('CATALOG_NATIVE_SYSTEM_MISMATCH')
                if resource_only and (header.get('schema')!='SOLUM_UE51_REFLECTED_RENDERER_HEADER_V1'
                        or header.get('status')!='SOURCE_RENDERER_HEADER_EXPORTED_NOT_OLD_CAPTURE_CERTIFICATE'
                        or header.get('particles_simulated') is not False
                        or header['original_input']['asset_path']!=root['asset']):
                    raise ValueError('CATALOG_RESOURCE_ONLY_HEADER_SCOPE_INVALID')
                for emitter in header.get('emitters',[]):
                    for renderer in emitter.get('renderers',[]):
                        props={p['name']:p['value_ue_text'] for p in renderer['properties']['properties']}
                        if props.get('bIsEnabled')=='False':continue
                        item=dict(renderer=renderer,emitter=emitter,properties=props,metadata=str(path),
                            scope='SOURCE_METADATA_ONLY_NOT_OLD_CAPTURE_CONTEXT' if resource_only else 'ORIGINAL_CAPTURE_HEADER')
                        old=native.get(renderer['owner'])
                        if old and (old['properties']!=props or old['emitter']['local_space']!=emitter['local_space']):
                            raise ValueError('CATALOG_NATIVE_RENDERER_AMBIGUOUS')
                        if old and old['scope']=='ORIGINAL_CAPTURE_HEADER' and resource_only:continue
                        native[renderer['owner']]=item
        except (OSError,ValueError,KeyError,TypeError) as error:
            errors.append(dict(OWNER='RecordedCatalogResources',REASON_CODE='CATALOG_NATIVE_JOIN_INVALID',
                INPUT_STATE=root['asset'],EXPECTED='unambiguous exact native source metadata',ACTUAL=str(error),
                ACTION_TAKEN='QUARANTINE_NATIVE_JOIN_CONTINUE_SOURCE_INVENTORY'))
            native={}
        for source in root['source_renderer_inventory']:
            owner=source['owner'];actual=native.get(owner);input_gaps=list(source_gaps)
            props=source.get('source_properties',{})
            if actual:
                emitter=actual['emitter'];renderer=actual['renderer']
                # The first retained native capture predates the separate
                # cache_emitter_name field; same versioned fallback as SVRP.
                cache_name=emitter.get('cache_emitter_name',emitter.get('emitter_name'))
                if (renderer['class']!=source['renderer_class'] or emitter['local_space']!=source['local_space']
                    or emitter['emitter_handle'].replace('-','').lower()!=source['source_handle'].replace('-','').lower()
                    or not isinstance(cache_name,str) or not cache_name):
                    input_gaps.append('SOURCE_NATIVE_RENDERER_IDENTITY_MISMATCH');actual=None
                else:props=actual['properties']
            if not actual:input_gaps.append('SOURCE_NATIVE_RENDERER_HEADER_UNAVAILABLE')
            selected='OverrideMaterials' if props.get('bOverrideMaterials')=='True' else 'Material'
            requests.append(dict(instance_id=root['folder'],source_system=root['asset'],source_renderer=owner,
                source_emitter_handle=source['source_handle'],cache_emitter=cache_name if actual else None,
                local_space=source['local_space'],renderer_class=source['renderer_class'],source_properties=props,
                source_meshes=native_object_references(props.get('Meshes','')) if props else source['meshes'],
                source_materials=native_object_references(props.get(selected,'')) if props else source['materials'],
                material_selection='EXPLICIT_NATIVE_PROPERTY' if actual else source['material_selection'],
                input_gaps=input_gaps,source_metadata=actual['metadata'] if actual else None,
                native_properties=actual['renderer']['properties'] if actual else None,
                source_header_scope=actual['scope'] if actual else 'UNAVAILABLE',
                resource_readiness='UNASSESSED',runtime_execution='UNASSESSED'))
        if set(native)-{s['owner'] for s in root['source_renderer_inventory']}:
            errors.append(dict(OWNER='RecordedCatalogResources',REASON_CODE='SOURCE_NATIVE_RENDERER_SET_MISMATCH',
                INPUT_STATE=root['asset'],EXPECTED='all active native owners present in saved source inventory',
                ACTUAL=sorted(set(native)-{s['owner'] for s in root['source_renderer_inventory']}),
                ACTION_TAKEN='RECONCILE_SOURCE_SET_BEFORE_ADMISSION'))
    if existing_owner_ledger:
        old_path=Path(existing_owner_ledger);old=json.loads(old_path.read_text());provenance[str(old_path)]=digest_file(old_path)
        slots={}
        for row in old['rows']:
            proof=row.get('source_material_selection_proof',{})
            if proof.get('status')=='VERIFIED_SINGLE_SLOT' and proof.get('source_export')==proof.get('mesh'):
                slots.setdefault(proof['mesh'],{})[proof['material']]=proof
        for row in requests:
            if row['source_materials'] or len(row['source_meshes'])!=1:continue
            proofs=slots.get(row['source_meshes'][0],{})
            if len(proofs)!=1:continue
            proof=next(iter(proofs.values()));path=Path(proof['source_path'])
            if not path.is_file() or digest_file(path)!=proof['source_sha256']:
                row['input_gaps'].append('SOURCE_MESH_SLOT_PROOF_STALE');continue
            provenance[str(path)]=proof['source_sha256']
            row.update(source_materials=[proof['material']],source_material_selection_proof=proof,
                material_selection='REUSED_VERIFIED_ORIGINAL_STATIC_MESH_SINGLE_SLOT')
    mesh_paths=prepared_catalog_mesh_paths(prepared_mesh_receipts,provenance,errors)
    apply_prepared_mesh_slots(requests,mesh_paths,provenance)
    kernels,programs,meshes,index_errors=recorded_resource_candidates(requests,resource_root,provenance,
        prepared_material_paths,additional_kernel_paths,collect_errors=True,prepared_mesh_paths=mesh_paths)
    kinds,gaps=join_recorded_resource_requests(requests,bindings,kernels,programs,meshes,catalog=True)
    result=dict(schema='solum.recorded-catalog-resource-inventory/v1',rows=requests,
        source_systems=len(readiness['rows']),source_renderer_instances=len(requests),renderer_classes=kinds,
        shared_join_actions=gaps,errors=errors+index_errors,provenance=provenance,
        admitted=False,physical_execution=False,visual_parity='NOT_TESTED')
    Path(output).write_text(json.dumps(result,indent=2)+'\n');return result


def audit_recorded_render(bundle, source_frames, log, receipt):
    """Independent finite-state -> actual command-range accounting, all layers.
    Does not equate submitted ranges or material readback with visual parity.
    Collects independent mismatches instead of stopping at the first layer.
    """
    rows={re.sub(r'[^A-Za-z0-9_.-]','_',bundle['source']['asset_path']+'.'+r['cache_emitter']):r
          for r in bundle['rows']}
    if len(rows)!=len(bundle['rows']):raise ValueError('RECORDED_RENDER_LAYER_ID_COLLISION')
    expected={};accepted=0;failures=[]
    for frame in source_frames:
        if not frame.get('cache_frame_accepted'):
            if frame.get('component_complete') is True:
                # Original UE completion tick is meaningful even without a
                # SimCache row: source must render empty, never latch old mass.
                accepted+=1
                if any(e.get('instances',0) for e in frame.get('emitters',[]) or []):
                    failures.append(dict(frame=accepted,reason='COMPLETE_SOURCE_TICK_NOT_EMPTY'))
                for layer in rows:expected[(accepted,layer)]=0
            continue
        accepted+=1
        emitters={e['emitter_name']:e for e in frame['emitters'] if e['emitter_index']>=0}
        for layer,row in rows.items():
            if row['cache_emitter'] not in emitters:
                failures.append(dict(frame=accepted,layer=layer,reason='SOURCE_EMITTER_MISSING'));continue
            topology=6 if row.get('consumer')=='SPRITE' else row['mesh']['index_count']
            expected[(accepted,layer)]=emitters[row['cache_emitter']]['instances']*topology
    actual={};duplicates=0
    pattern=r'VFX_FILAMENT_INDEXED_ADMISSION FRAME=(\d+) LAYER=(\S+) SLOT=\d+ INDEX_COUNT=(\d+) PREPARED_COMMANDS=(\d+) MATCHING_SOURCE_COMMANDS=(\d+) DUPLICATE=(\d+)'
    for match in re.finditer(pattern,log):
        frame,layer,count,prepared,source,duplicate=match.groups();key=(int(frame),layer)
        if key in actual:failures.append(dict(frame=key[0],layer=layer,reason='DUPLICATE_COMMAND_RECEIPT'))
        actual[key]=int(count)
        duplicates+=int(duplicate)+int(source)
        if int(prepared)!=1:failures.append(dict(frame=key[0],layer=layer,reason='PREPARED_COMMAND_NOT_SINGLE'))
    for key,count in expected.items():
        if actual.get(key,0)!=count:
            failures.append(dict(frame=key[0],layer=key[1],reason='SOURCE_COMMAND_INDEX_RANGE_MISMATCH',
                                 expected=count,actual=actual.get(key,0)))
    for key in actual.keys()-expected.keys():
        failures.append(dict(frame=key[0],layer=key[1],reason='UNEXPECTED_RENDER_COMMAND'))
    if duplicates:failures.append(dict(reason='SOURCE_OR_DUPLICATE_EXECUTION',count=duplicates))
    if receipt.get('rendered_frames')!=accepted:
        failures.append(dict(reason='FRAME_COUNT_MISMATCH',expected=accepted,actual=receipt.get('rendered_frames')))
    if receipt.get('restore_matches_source') is not True:
        failures.append(dict(reason='SOURCE_RESTORE_NOT_PROVEN'))
    return dict(schema='solum.vfx-recorded-command-audit/v1',status='PASS' if not failures else 'FAIL',
                source_frames=accepted,mesh_layers=len(rows),checked_layer_frames=len(expected),
                nonempty_commands=len(actual),source_or_duplicate_commands=duplicates,
                native_material_readback='VFX_NATIVE_MATERIAL_RECEIPT' in log,
                source_index_counts={layer:sum(v for (f,l),v in expected.items() if l==layer) for layer in rows},
                failures=failures,visual_parity='NOT_CERTIFIED',live_editable_niagara=False)


def audit_recorded_owner_render(join_path,manifest_path,log,receipt):
    """Independent original Editor traces versus downstream admitted ranges.
    All instances/layers and dead/held ticks are covered, not just cache frames.
    Sprite topology is the real source consumer's four vertices/six indices.
    This proves command accounting/restoration, NOT source visual semantics.
    """
    join=json.loads(Path(join_path).read_text());manifest=json.loads(Path(manifest_path).read_text())
    if join['failures']:raise ValueError('AUDIT_FULL_OWNER_JOIN_REQUIRED')
    selected=receipt.get('source_selected_frames')
    if selected is not None:
        if (not isinstance(selected,list) or not selected or len(selected)!=len(set(selected))
                or any(type(f) is not int or f<1 or f>manifest['shared_steps'] for f in selected)):
            raise ValueError('AUDIT_SOURCE_FRAME_SELECTION_INVALID')
        selected=set(selected)
    actual={};failures=[];duplicate=0;checked=0;nonempty_expected=0
    pattern=r'VFX_FILAMENT_INDEXED_ADMISSION FRAME=(\d+) LAYER=(\S+) SLOT=\d+ INDEX_COUNT=(\d+) PREPARED_COMMANDS=(\d+) MATCHING_SOURCE_COMMANDS=(\d+) DUPLICATE=(\d+)'
    for m in re.finditer(pattern,log):
        frame,layer,count,prepared,source,dup=m.groups();key=(int(frame),layer)
        if key in actual:failures.append(dict(reason='DUPLICATE_COMMAND_RECEIPT',frame=key[0],layer=layer))
        actual[key]=int(count);duplicate+=int(source)+int(dup)
        if int(prepared)!=1:failures.append(dict(reason='PREPARED_COMMAND_NOT_SINGLE',frame=key[0],layer=layer))
    expected_keys=set();instance_rows=[]
    for component in join['components']:
        bundle=json.loads(Path(component['bundle']).read_text());identity=bundle['instance_id']
        layers={re.sub(r'[^A-Za-z0-9_.-]','_',identity+'.'+bundle['source']['asset_path']+'.'+r['cache_emitter']):r
            for r in bundle['rows']}
        if len(layers)!=len(bundle['rows']):raise ValueError('AUDIT_OWNER_LAYER_ID_COLLISION')
        path=Path(next(p for p in bundle['provenance'] if p.endswith('/'+identity+'/frames.jsonl.gz')))
        if digest_file(path)!=bundle['provenance'][str(path)]:raise ValueError('AUDIT_ORIGINAL_TRACE_CHANGED')
        count=0;last=None;last_tick=None;sha=hashlib.sha256()
        with gzip.open(path,'rb') as stream:
            for raw in stream:
                sha.update(raw);frame=json.loads(raw)
                if frame['step']!=count:raise ValueError('AUDIT_SOURCE_STEP_GAP')
                count+=1
                if frame.get('cache_frame_accepted') is True:
                    current={e['emitter_name']:e['instances'] for e in frame['emitters'] if e['emitter_index']>=0}
                    last=current;last_tick=frame['source_tick_count']
                elif frame.get('component_complete') is True and frame.get('component_active') is False and not frame.get('emitters'):
                    current={};last=None;last_tick=None
                elif frame.get('same_source_tick_as_last_capture') is True and last is not None and frame.get('source_tick_count')==last_tick and frame.get('component_exists') is True:
                    current=last
                else:raise ValueError('AUDIT_SOURCE_FRAME_WITHOUT_CAUSAL_AUTHORITY')
                if selected is not None and count not in selected:continue
                for layer,row in layers.items():
                    n=current.get(row['cache_emitter'],0)
                    indices=row['mesh']['index_count'] if row['consumer']=='MESH' else 6
                    required=n*indices;key=(count,layer);expected_keys.add(key);checked+=1
                    nonempty_expected+=int(required>0)
                    if actual.get(key,0)!=required:
                        failures.append(dict(reason='SOURCE_COMMAND_INDEX_RANGE_MISMATCH',instance=identity,
                            frame=count,layer=layer,expected=required,actual=actual.get(key,0)))
        if sha.hexdigest()!=bundle['packet']['source_trace_sha256'] or count!=manifest['shared_steps']:
            raise ValueError('AUDIT_SOURCE_TRACE_IDENTITY_OR_SHARED_CLOCK_MISMATCH')
        instance_rows.append(dict(instance_id=identity,source_frames=count,layers=len(layers)))
    for key in actual.keys()-expected_keys:failures.append(dict(reason='UNEXPECTED_RENDER_COMMAND',frame=key[0],layer=key[1]))
    if duplicate:failures.append(dict(reason='SOURCE_OR_DUPLICATE_EXECUTION',count=duplicate))
    if receipt.get('owner_instances')!=len(instance_rows) or receipt.get('rendered_frames')!=(len(selected) if selected else manifest['shared_steps']):
        failures.append(dict(reason='OWNER_FRAME_OR_INSTANCE_COUNT_MISMATCH'))
    if receipt.get('restore_matches_source') is not True or receipt.get('restore_changed_pixels')!=0:
        failures.append(dict(reason='SOURCE_RESTORE_NOT_PROVEN'))
    instrumentation_missing=nonempty_expected>0 and not actual and receipt.get('native_admission_trace_requested') is not True
    if instrumentation_missing:
        # Absence of the mandatory trace cannot prove vanished GPU commands.
        # Keep independent restore findings; replace fabricated per-row zeros.
        failures=[f for f in failures if f['reason']!='SOURCE_COMMAND_INDEX_RANGE_MISMATCH']
        failures.append(dict(OWNER='RecordedOwnerProof',REASON_CODE='NATIVE_COMMAND_TRACE_NOT_AVAILABLE',
            reason='NATIVE_COMMAND_TRACE_NOT_AVAILABLE',INPUT_STATE=receipt.get('native_admission_trace_requested','UNKNOWN_LEGACY_RECEIPT'),
            EXPECTED='Downstream source-identified command receipts for nonempty layers',ACTUAL='No receipt lines',
            ACTION_TAKEN='BLOCK_COMMAND_VERDICT_RETAIN_INDEPENDENT_IMAGE_AND_RESTORE_EVIDENCE'))
    return dict(schema='solum.vfx-recorded-owner-command-audit/v1',status='BLOCKED' if instrumentation_missing else 'FAIL' if failures else 'PASS',
        instances=instance_rows,checked_layer_frames=checked,expected_nonempty_commands=nonempty_expected,
        nonempty_commands=len(actual),source_or_duplicate_commands=duplicate,failures=failures,
        native_material_readback='VFX_NATIVE_MATERIAL_RECEIPT' in log,visual_parity='NOT_CERTIFIED',
        live_editable_niagara=False)


def audit_recorded_temporal_tracks(packet_path):
    """Bounded sequential timing audit; never trim empty leading samples."""
    rows=[]
    with Path(packet_path).open('rb') as stream:
        def read(size):
            raw=stream.read(size)
            if len(raw)!=size:raise ValueError('TEMPORAL_PACKET_TRUNCATED')
            return raw
        def integer():return struct.unpack('>I',read(4))[0]
        def string():
            size=integer()
            if size>8192:raise ValueError('TEMPORAL_STRING_BUDGET')
            return read(size).decode()
        if read(8) not in (b'SVRP0001',b'SVRP0002'):raise ValueError('TEMPORAL_PACKET_VERSION')
        string();string();tracks=integer()
        if not 0<tracks<=256:raise ValueError('TEMPORAL_TRACK_BUDGET')
        for _ in range(tracks):
            name=string();count=integer();first=None;last=None;peak=0;nonempty=0;prev=None
            if not 0<count<=10000:raise ValueError('TEMPORAL_FRAME_BUDGET')
            for index in range(count):
                time,step=struct.unpack('>dQ',read(16));instances=integer();fields=integer()
                if not math.isfinite(time) or (prev and (time<=prev[0] or step<=prev[1])):
                    raise ValueError('TEMPORAL_CLOCK_NOT_MONOTONIC')
                prev=(time,step)
                if instances>4096 or fields>256:raise ValueError('TEMPORAL_FIELD_BUDGET')
                for _ in range(fields):string()
                size=integer()
                if size!=instances*fields*16:raise ValueError('TEMPORAL_PARTICLE_STRIDE')
                # Validate truncation without retaining the full state/another copy.
                remaining=size
                while remaining:
                    chunk=min(remaining,65536);read(chunk);remaining-=chunk
                if instances:
                    if first is None:first=(index,step,time)
                    last=(index,step,time);peak=max(peak,instances);nonempty+=1
            rows.append(dict(emitter=name,frames=count,nonempty_frames=nonempty,peak_particles=peak,
                first_nonempty_index=first[0] if first else None,
                first_nonempty_step=first[1] if first else None,
                first_nonempty_time=first[2] if first else None,
                last_nonempty_time=last[2] if last else None))
    return rows


def audit_owner_material_contracts(join_path, output):
    """Read-only whole-parent source->compiled material audit, before images.

    Compare complete generated programs, not just a list of compiled packages.
    This proves translation/staging only. Missing scene/view authority remains
    an explicit downstream unknown; it is never converted into visual PASS.
    """
    join=json.loads(Path(join_path).read_text());output=Path(output)
    if join.get('failures'):raise ValueError('MATERIAL_AUDIT_COMPLETE_JOIN_REQUIRED')
    programs={};kernels_cache={};rows=[]
    for source in (output/'source_depth_policy').glob('*.mat'):
        binary=source.with_suffix('.filamat')
        if binary.exists():programs[digest_file(binary)]=source
    for component in join['components']:
        bundle=json.loads(Path(component['bundle']).read_text())
        doc=json.loads((output/'assets/env/p63/vfx/imported_layer'/
            (bundle['instance_id']+'.binding.json')).read_text())
        staged={r['source_owner']:r for r in doc['layers']}
        for row in bundle['rows']:
            owner=row['native_owner'];reasons=[];source=None
            try:
                material=row['material'];binding=staged[owner]
                kp=material['kernel_path']
                if kp not in kernels_cache:
                    kernels_cache[kp]={hashlib.sha256(json.dumps(k['kernel'],sort_keys=True,
                        separators=(',',':')).encode()).hexdigest():k['kernel']
                        for k in json.loads(Path(kp).read_text())['kernels']}
                kernel=kernels_cache[kp][material['kernel_sha256']]
                contract=kernel['material_contract']
                if binding['source_material_contract']!=contract:reasons.append('SOURCE_CONTRACT_MISMATCH')
                original=material['programs']['color']
                original_source=Path(original['path']).with_suffix('.mat')
                if digest_file(original_source)!=original['source_sha256']:reasons.append('SOURCE_PROGRAM_IDENTITY_MISMATCH')
                program=binding['program'];actual=output/'assets'/program['asset_path']
                if digest_file(actual)!=program['sha256']:reasons.append('COMPILED_PAYLOAD_IDENTITY_MISMATCH')
                source=programs.get(program['sha256'])
                if source is None and program['sha256']==original['sha256']:source=original_source
                if source is None:reasons.append('COMPILED_SOURCE_PROVENANCE_UNAVAILABLE')
                if source is not None and contract['shading']=='lit' and contract['blend']=='transparent':
                    # Independent backend contract: do NOT rely only on this
                    # translator agreeing with its own generated output.
                    base,bw=kernel['outputs'].get('BaseColor',('vec3(0.0)',3))
                    if bw==1:base=f'vec3({base})'
                    alpha,aw=kernel['outputs'].get('Opacity',('1.0',1))
                    if aw!=1:alpha='('+alpha+').x'
                    wanted=f'material.baseColor = vec4(({base}) * (clamp({alpha}, 0.0, 1.0)), clamp({alpha}, 0.0, 1.0));'
                    text=source.read_text()
                    if not re.search(r'blending\s*:\s*fade\s*,',text) or wanted not in text:
                        reasons.append('FILAMENT_LIT_PREMULTIPLIED_FADE_CONTRACT_VIOLATION')
                previous=json.loads(Path(material['receipt']).read_text())
                kw=dict(scene_depth_contract=previous['depth_contract'],
                    material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
                    source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
                if set(kernel.get('required_inputs',[])) & SOURCE_CURRENT_INSTANCE_INPUTS:
                    kw['source_current_instance_contract']=SOURCE_CURRENT_INSTANCE_CONTRACT
                expected=(filament_distortion_material_pair(kernel,**kw)['color_shader']
                    if binding.get('distortion_program') else filament_source(kernel,
                        blend=contract['blend'],shading=contract['shading'],two_sided=contract.get('two_sided'),
                        mask_threshold=contract.get('mask_threshold') if contract['blend']=='masked' else None,**kw))
                if source is not None and source.read_text()!=expected:reasons.append('SOURCE_TO_BACKEND_PROGRAM_MISMATCH')
                requirements=sorted(kernel.get('required_inputs',[]))
            except (KeyError,ValueError,OSError,UEAssetError) as error:
                reasons.append('MATERIAL_AUDIT_INPUT_FAILURE:'+str(error));requirements=[]
            rows.append(dict(instance=bundle['instance_id'],owner=owner,
                status='FAIL' if reasons else 'PASS_TRANSLATION_ONLY',reasons=reasons,
                required_inputs=requirements,compiled_source=str(source) if source else None))
    return dict(schema='solum.source-material-contract-audit/v1',examined=len(rows),
        passed=sum(r['status']=='PASS_TRANSLATION_ONLY' for r in rows),
        failed=sum(r['status']=='FAIL' for r in rows),rows=rows,
        downstream_unknowns=['EFFECTIVE_AUTHOR_VIEW_CAMERA_EXPOSURE_LIGHTING',
            'SCENE_RECEIVER_DEPTH_PARITY','LIVE_NIAGARA_EXECUTION_PARITY'],
        visual_parity='UNVERIFIED',physical_execution='NOT_TESTED_BY_THIS_AUDIT')


def restage_owner_material_depth(join_path, output, matc, *, shared_emission=False):
    """Repair source-proven translucent depth policy in existing staged bindings.

    Inspect every independent consumer first; only shared affected programs
    compile. Preserve original bundles/programs and texture payloads. Reject
    unrelated shader changes instead of hiding them in a policy patch.
    """
    join=json.loads(Path(join_path).read_text());output=Path(output)
    if join.get('failures'):raise ValueError('DEPTH_POLICY_COMPLETE_JOIN_REQUIRED')
    pending=[];changes=[];failures=[];examined=0;compiled={}
    approved={}
    for name in ('material_depth_policy_restage.json','material_uv_policy_restage.json'):
        prior_path=output/name
        if not prior_path.exists():continue
        prior=json.loads(prior_path.read_text())
        if (prior.get('status')!='STAGED_NOT_PHYSICALLY_PROVEN'
                or prior.get('source_join_sha256')!=digest_file(Path(join_path))):continue
        for r in prior.get('changes',[]):
            if r.get('program_kind','program')!='program':continue
            key=(r['instance'],r['owner'],r['source_kernel_sha256'])
            approved.setdefault(key,{})[r['new_program']['sha256']]=r['source_shader_sha256']
    generated=output/'source_depth_policy';generated.mkdir(exist_ok=True)
    for component in join['components']:
        bundle=json.loads(Path(component['bundle']).read_text())
        binding=output/'assets/env/p63/vfx/imported_layer'/(bundle['instance_id']+'.binding.json')
        raw=binding.read_bytes();document=json.loads(raw)
        by_owner={r['source_owner']:r for r in document['layers']}
        for row in bundle['rows']:
            examined+=1;owner=row['native_owner']
            try:
                staged=by_owner[owner];contract=staged['source_material_contract']
                if not shared_emission and (contract.get('bDisableDepthTest') is not True or contract['blend'] not in ('transparent','add')):continue
                # Source distortion already has its own exact current depth path.
                if staged.get('distortion_program') and not shared_emission:continue
                source=Path(row['material']['programs']['color']['path']).with_suffix('.mat')
                old=source.read_text();old_program=row['material']['programs']['color']
                if digest_file(source)!=old_program['source_sha256']:raise ValueError('DEPTH_SOURCE_SHADER_IDENTITY_CHANGED')
                original_shader=old.split('fragment {',1)[0]
                if 'depthCulling : false' in original_shader and not shared_emission:continue
                kp=Path(row['material']['kernel_path']);kernels=json.loads(kp.read_text())['kernels']
                matches=[k['kernel'] for k in kernels if hashlib.sha256(json.dumps(k['kernel'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==row['material']['kernel_sha256']]
                if len(matches)!=1:raise ValueError('DEPTH_POLICY_KERNEL_IDENTITY_AMBIGUOUS')
                kernel=matches[0]
                if kernel['material_contract']!=contract:raise ValueError('DEPTH_POLICY_SOURCE_CONTRACT_CHANGED')
                previous=json.loads(Path(row['material']['receipt']).read_text())
                kw=dict(scene_depth_contract=previous['depth_contract'],material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
                    source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
                if set(kernel.get('required_inputs',[])) & SOURCE_CURRENT_INSTANCE_INPUTS:
                    kw['source_current_instance_contract']=SOURCE_CURRENT_INSTANCE_CONTRACT
                if staged.get('distortion_program'):
                    shader=filament_distortion_material_pair(kernel,**kw)['color_shader']
                else:
                    shader=filament_source(kernel,blend=contract['blend'],shading=contract['shading'],two_sided=contract.get('two_sided'),
                        mask_threshold=contract.get('mask_threshold') if contract['blend']=='masked' else None,**kw)
                def stable_lines(text):
                    lines=[]
                    # Permit only the exact source-output alpha adapter, not
                    # arbitrary edits to a material graph or artistic gains.
                    lit_alpha=None
                    if shared_emission and contract['shading']=='lit' and contract['blend']=='transparent':
                        base,bw=kernel['outputs'].get('BaseColor',('vec3(0.0)',3))
                        if bw==1:base=f'vec3({base})'
                        opacity,ow=kernel['outputs'].get('Opacity',('1.0',1))
                        if ow!=1:opacity='('+opacity+').x'
                        lit_alpha=(f'material.baseColor = vec4(({base}) * (clamp({opacity}, 0.0, 1.0)), clamp({opacity}, 0.0, 1.0));',
                                   f'material.baseColor = vec4({base}, {opacity});')
                    for line in text.splitlines():
                        line=line.strip()
                        if not line or line in ('depthCulling : false,','flipUV : false,'):continue
                        if shared_emission:
                            if line=='doubleSided : true,':continue
                            if lit_alpha:
                                if line=='blending : fade,':line='blending : transparent,'
                                if line==lit_alpha[0]:line=lit_alpha[1]
                            line=re.sub(r'(material.baseColor = vec4)\(\((.*)\) \* getExposure\(\), (.*)\);',r'\1(\2, \3);',line)
                        lines.append(line)
                    return lines
                if ((not shared_emission and shader.count('depthCulling : false,')!=1)
                        or stable_lines(shader)!=stable_lines(old)):
                    raise ValueError('DEPTH_POLICY_UNRELATED_SHADER_CHANGE_REQUIRES_SEPARATE_REVIEW')
                sha=hashlib.sha256(shader.encode()).hexdigest()
                if sha==old_program['source_sha256']:continue
                current=staged['program']
                key=(bundle['instance_id'],owner,row['material']['kernel_sha256'])
                if digest_file(output/'assets'/current['asset_path'])!=current['sha256']:
                    raise ValueError('DEPTH_POLICY_STAGED_PAYLOAD_CHANGED')
                # A later source-UV correction may already contain this exact
                # depth/emission graph. Do not recompile or erase its provenance.
                if approved.get(key,{}).get(current['sha256'])==sha:continue
                if sha not in compiled:
                    src=generated/(sha+'.mat');binary=generated/(sha+'.filamat');src.write_text(shader)
                    run=subprocess.run([str(matc),'-p','mobile','-a','all','-S','-o',str(binary),str(src)],capture_output=True,text=True,timeout=120)
                    if run.returncode:raise ValueError('DEPTH_POLICY_MATC_REJECT:'+run.stderr[-2048:])
                    payload=binary.read_bytes();program_sha=hashlib.sha256(payload).hexdigest()
                    asset='env/p63/vfx/imported_layer/'+program_sha+'.filamat'
                    (output/'assets'/asset).write_bytes(payload)
                    compiled[sha]=dict(asset_path=asset,sha256=program_sha,byte_length=len(payload))
                if (current['sha256'] not in (old_program['sha256'],compiled[sha]['sha256'])
                        and current['sha256'] not in approved.get(key,{})):
                    raise ValueError('DEPTH_POLICY_STAGED_PROGRAM_UNEXPECTED')
                if current==compiled[sha]:continue
                changes.append(dict(instance=bundle['instance_id'],owner=owner,source_kernel_sha256=row['material']['kernel_sha256'],
                    old_program=current,new_program=compiled[sha],source_shader_sha256=sha,
                    source_authority=('UE5.1 BasePassPixelShader.usf shared ViewPreExposure;translucent SRC_ALPHA complete-output coverage;Filament surface_shading_lit.fs premultiplied fade;MaterialTemplate.ush TwoSidedSign;BasePassRendering.cpp depth CF_Always;Filamat explicit source-UV policy'
                        if shared_emission else 'UE5.1 BasePassRendering.cpp:SetTranslucentRenderState depth CF_Always;Filamat explicit source-UV policy')))
                staged['program']=compiled[sha]
            except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired,UEAssetError) as error:
                failures.append(dict(OWNER=owner,REASON_CODE='SOURCE_DEPTH_POLICY_RESTAGE_REJECT',INPUT_STATE=row.get('material'),
                    EXPECTED='Only source-proven native depth-test policy changes',ACTUAL=str(error),ACTION_TAKEN='NO_BINDING_PUBLICATION_CONTINUE_SIBLINGS'))
        pending.append((binding,raw,document))
    if not failures:
        if any(path.read_bytes()!=raw for path,raw,_ in pending):raise ValueError('DEPTH_POLICY_CONCURRENT_BINDING_CHANGE')
        for path,raw,document in pending:
            if json.loads(raw)!=document:path.write_text(json.dumps(document,indent=2)+'\n')
    return dict(schema='solum.source-material-depth-policy-restage/v1',status='REJECTED' if failures else 'STAGED_NOT_PHYSICALLY_PROVEN',
        examined=examined,compiled_shared_programs=len(compiled),changes=changes if not failures else [],failures=failures,
        source_join_sha256=digest_file(Path(join_path)),physical_execution=False,visual_parity='UNVERIFIED',
        shared_emission=shared_emission,absolute_ue_capture_exposure='UNKNOWN')


def _explicit_source_uv_shader(shader):
    """One material-builder policy change; never rewrite graph expressions."""
    header, rest = shader.split('vertex {', 1)
    if 'name : SolumImportedMaterial,' not in header:
        raise ValueError('SOURCE_UV_MATERIAL_DOMAIN_UNVERIFIED')
    fields = re.findall(r'\bflipUV\s*:\s*(\w+)\s*,', header)
    if len(fields) > 1 or any(v not in ('true', 'false') for v in fields):
        raise ValueError('SOURCE_UV_POLICY_UNVERIFIED')
    if fields == ['false']:return shader
    if fields:
        header = re.sub(r'\bflipUV\s*:\s*true\s*,', 'flipUV : false,', header)
    else:
        header = header.replace('name : SolumImportedMaterial,',
                                'name : SolumImportedMaterial,\n    flipUV : false,', 1)
    return header + 'vertex {' + rest


def restage_owner_source_uv(join_path, output, matc):
    """Repair all source color/distortion programs without re-extracting assets.

    Source matrices, particle states, textures and shader graph math stay exact.
    Only a proven material-builder flip is removed; all sibling failures collect
    before ANY binding is published. This is staging, not visual parity proof.
    """
    join_path=Path(join_path);output=Path(output)
    join=json.loads(join_path.read_text())
    if join.get('failures'):raise ValueError('SOURCE_UV_COMPLETE_JOIN_REQUIRED')
    known={}
    for name in ('material_depth_policy_restage.json','material_uv_policy_restage.json'):
        path=output/name
        if not path.exists():continue
        receipt=json.loads(path.read_text())
        if (receipt.get('status')!='STAGED_NOT_PHYSICALLY_PROVEN'
                or receipt.get('source_join_sha256')!=digest_file(join_path)):continue
        for change in receipt.get('changes',[]):
            key=(change['instance'],change['owner'],change.get('program_kind','program'),change['new_program']['sha256'])
            known[key]=change['source_shader_sha256']
    generated=output/'source_depth_policy';generated.mkdir(exist_ok=True)
    pending=[];changes=[];failures=[];compiled={};examined=0
    for component in join['components']:
        bundle=json.loads(Path(component['bundle']).read_text())
        binding=output/'assets/env/p63/vfx/imported_layer'/(bundle['instance_id']+'.binding.json')
        raw=binding.read_bytes();document=json.loads(raw)
        by_owner={row['source_owner']:row for row in document['layers']}
        for row in bundle['rows']:
            for kind,original in (('program','color'),('distortion_program','accumulation')):
                staged=by_owner[row['native_owner']]
                if staged.get(kind) is None:continue
                examined+=1;owner=row['native_owner']
                try:
                    current=staged[kind];old=row['material']['programs'][original]
                    if digest_file(output/'assets'/current['asset_path'])!=current['sha256']:
                        raise ValueError('SOURCE_UV_ACTIVE_PROGRAM_BYTES_CHANGED')
                    if current['sha256']==old['sha256']:
                        source=Path(old['path']).with_suffix('.mat');expected=old['source_sha256']
                    else:
                        expected=known.get((bundle['instance_id'],owner,kind,current['sha256']))
                        if not expected:raise ValueError('SOURCE_UV_ACTIVE_PROGRAM_PROVENANCE_REQUIRED')
                        source=generated/(expected+'.mat')
                    if digest_file(source)!=expected:raise ValueError('SOURCE_UV_ACTIVE_SHADER_BYTES_CHANGED')
                    old_shader=source.read_text();shader=_explicit_source_uv_shader(old_shader)
                    if shader==old_shader:continue
                    sha=hashlib.sha256(shader.encode()).hexdigest()
                    if sha not in compiled:
                        src=generated/(sha+'.mat');binary=generated/(sha+'.filamat');src.write_text(shader)
                        run=subprocess.run([str(matc),'-p','mobile','-a','all','-S','-o',str(binary),str(src)],
                            capture_output=True,text=True,timeout=120)
                        if run.returncode:raise ValueError('SOURCE_UV_MATC_REJECT:'+run.stderr[-1024:])
                        payload=binary.read_bytes();program_sha=hashlib.sha256(payload).hexdigest()
                        asset='env/p63/vfx/imported_layer/'+program_sha+'.filamat'
                        (output/'assets'/asset).write_bytes(payload)
                        compiled[sha]=dict(asset_path=asset,sha256=program_sha,byte_length=len(payload))
                    changes.append(dict(instance=bundle['instance_id'],owner=owner,program_kind=kind,
                        source_kernel_sha256=row['material']['kernel_sha256'],old_program=current,
                        new_program=compiled[sha],source_shader_sha256=sha,previous_shader_sha256=expected,
                        source_authority='Filamat MaterialBuilder mFlipUV=true;surface_material_inputs.vs initMaterialVertex;explicit source uvFlipV'))
                    staged[kind]=compiled[sha]
                except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as error:
                    failures.append(dict(OWNER=owner,REASON_CODE='SOURCE_UV_POLICY_RESTAGE_REJECT',
                        INPUT_STATE=dict(instance=bundle['instance_id'],program_kind=kind),
                        EXPECTED='Only remove implicit builder UV flip, preserve exact source graph',
                        ACTUAL=str(error),ACTION_TAKEN='NO_BINDING_PUBLICATION_CONTINUE_SIBLINGS'))
        pending.append((binding,raw,document))
    if not failures:
        if any(path.read_bytes()!=raw for path,raw,_ in pending):raise ValueError('SOURCE_UV_CONCURRENT_BINDING_CHANGE')
        for path,raw,document in pending:
            if json.loads(raw)!=document:path.write_text(json.dumps(document,indent=2)+'\n')
    return dict(schema='solum.source-material-uv-policy-restage/v1',
        status='REJECTED' if failures else 'STAGED_NOT_PHYSICALLY_PROVEN',examined=examined,
        compiled_shared_programs=len(compiled),changes=changes if not failures else [],failures=failures,
        source_join_sha256=digest_file(join_path),physical_execution=False,visual_parity='UNVERIFIED')


def _source_dataset_value(emitter, particle, name, width):
    attrs={a['name']:a for a in emitter['attributes']}
    a=attrs.get(name)
    if not a or a['float_components']+a['half_components']!=width or a['int_components']:
        raise ValueError('SOURCE_MESH_DATASET_UNAVAILABLE:'+name)
    code='f' if a['float_components']==width else 'e' if a['half_components']==width else None
    if code is None:raise ValueError('SOURCE_MESH_MIXED_NUMERIC_LAYOUT_UNASSESSED:'+name)
    raw=base64.b64decode(a['float32_le_aos_base64'] if code=='f' else a['float16_le_aos_base64'],validate=True)
    if not 0<=particle<emitter['instances'] or len(raw)!=emitter['instances']*width*struct.calcsize(code):
        raise ValueError('SOURCE_MESH_DATASET_SIZE_MISMATCH')
    values=struct.unpack_from('<'+code*width,raw,particle*width*struct.calcsize(code))
    if not all(math.isfinite(v) for v in values):raise ValueError('SOURCE_MESH_DATASET_NONFINITE:'+name)
    return values


def _source_renderer_binding(row, emitter, particle, key, name, width):
    props={p['name']:p['value_ue_text'] for p in row['source_renderer_properties']['properties']}
    text=props.get(key,'')
    if not re.search(r'DataSetVariable=\(Name="'+re.escape(name)+'"',text) or re.search(r'BoundVariable=\([^)]*Name=',text):
        raise ValueError('SOURCE_MESH_GEOMETRY_BINDING_UNASSESSED:'+key)
    if 'bBindingExistsOnSource=True' in text:
        return _source_dataset_value(emitter,particle,name,width)
    match=re.search(r'RootVariable=\(VarData=\(([^)]*)\)',text)
    if not match:raise ValueError('SOURCE_MESH_BINDING_DEFAULT_UNAVAILABLE:'+key)
    raw=bytes(int(v) for v in match[1].split(','))
    if len(raw)!=width*4:raise ValueError('SOURCE_MESH_BINDING_DEFAULT_WIDTH:'+key)
    values=struct.unpack('<'+'f'*width,raw)
    if not all(math.isfinite(v) for v in values):raise ValueError('SOURCE_MESH_BINDING_DEFAULT_NONFINITE:'+key)
    return values


def _source_mesh_material_attributes(row, emitter, particle, payload):
    """Expected pre-VF values from original dataset bindings and verified mesh.

    Compiled mask determines bank validity; disconnected coincident fields do
    not override VF defaults. This is transport proof, NOT shader evaluation.
    """
    contract=row['source_renderer_material']
    if contract.get('host_policy')!='PARTICLE_BINDINGS_EXCLUDE_HOST_STORE':
        raise ValueError('SOURCE_MATERIAL_HOST_STORE_UNASSESSED')
    mask=contract['compiled_mask'];banks=contract['bank_fields'];defaults=contract['source_vf_defaults']
    if type(mask) is not int or not 0<=mask<=15 or len(banks)!=4 or len(defaults)!=17:
        raise ValueError('SOURCE_MATERIAL_BINDING_SHAPE_INVALID')
    material=list(defaults)
    for bank,name in enumerate(banks):
        if mask&(1<<bank):
            if not isinstance(name,str) or not name.startswith('Particles.'):
                raise ValueError('SOURCE_MATERIAL_BANK_BINDING_UNASSESSED')
            material[bank*4:bank*4+4]=_source_dataset_value(emitter,particle,name[len('Particles.'):],4)
        elif name is not None:raise ValueError('SOURCE_MATERIAL_BANK_MASK_CONTRADICTION')
    random=contract['random_field']
    if random is not None:
        if not random.startswith('Particles.'):raise ValueError('SOURCE_MATERIAL_RANDOM_BINDING_UNASSESSED')
        material[16]=_source_dataset_value(emitter,particle,random[len('Particles.'):],1)[0]
    material.append(mask)
    color=_source_renderer_binding(row,emitter,particle,'ColorBinding','Color',4)
    magic,version,count,_,width,uv=struct.unpack_from('<8sIIIII',payload)
    if uv!=2:raise ValueError('SOURCE_MATERIAL_UV_CONVENTION_UNASSESSED')
    colored=(magic==b'SVXMESH3' and width==12) or (magic==b'SVXMESH4' and width==16) or magic==b'SVXMESH5'
    result={}
    for index in (0,count//3,count*2//3,count-1):
        vertex=struct.unpack_from('<'+'f'*width,payload,28+index*width*4)
        result[index]=list(vertex[3:5])+list(color)+(list(vertex[8:12]) if colored else [1]*4)+material+list(vertex[:3])
    return result


def _audit_straight_texture_decode(log):
    """Cold Android paired decode receipts, not GPU sampling/parity credit."""
    resources=[];failures=[];seen=set()
    for line in log.splitlines():
        if not line.startswith('VFX_TEXTURE_DECODE '):continue
        try:
            fields=dict(v.split('=',1) for v in line.split()[1:]);identity=fields['RESOURCE']
            if identity in seen:raise ValueError('DUPLICATE_TEXTURE_DECODE_RECEIPT')
            seen.add(identity)
            if fields['PREMULTIPLIED']!='false' or fields['BOUNDARY']!='ANDROID_DECODE_BEFORE_GPU_UPLOAD':
                raise ValueError('TEXTURE_DECODE_NOT_STRAIGHT')
            old=[int(v,16) for v in fields['DEFAULT'].split(',')];new=[int(v,16) for v in fields['STRAIGHT'].split(',')]
            if len(old)!=9 or len(new)!=9 or any(v<0 or v>0xffffffff for v in old+new):
                raise ValueError('TEXTURE_DECODE_RECEIPT_SHAPE_INVALID')
            if any((a>>24)!=(b>>24) for a,b in zip(old,new)):
                raise ValueError('TEXTURE_DECODE_CHANGED_ALPHA')
            resources.append(dict(id=identity,default_argb=old,straight_argb=new,
                changed_samples=sum(a!=b for a,b in zip(old,new)),
                recovered_zero_alpha_rgb=sum(a==0 and b>>24==0 and b&0xffffff!=0 for a,b in zip(old,new))))
        except (ValueError,KeyError) as error:
            failures.append(dict(reason=str(error),receipt=line[:400]))
    return dict(status='FAIL' if failures else 'PASS_COLD_DECODE_ONLY' if resources else 'NOT_REQUESTED',
        resources=resources,failures=failures,
        recovered_zero_alpha_rgb=sum(r['recovered_zero_alpha_rgb'] for r in resources),
        gpu_texture_fetch='NOT_TESTED',source_texture_precision='OUTSIDE_PNG_DECODE_AUDIT_USE_TYPED_UPLOAD_AUDIT')


def _source_mesh_geometry(row, frame, emitter, particle, camera, vertices):
    """Independent UE5.1 MeshParticleUtils SRT, in UE centimetres.

    Only the source-confirmed unlocked, single default-mesh profile is admitted.
    Unsupported bindings are explicit unknowns, not fallback guessed values.
    This does not evaluate the material's GPU world-position offset.
    """
    props={p['name']:p['value_ue_text'] for p in row['source_renderer_properties']['properties']}
    if props.get('bLockedAxisEnable')!='False' or not re.fullmatch(
            r'\(\(Mesh=/Script/Engine.StaticMesh\x27"[^"\n]+"\x27\)\)',props.get('Meshes','')):
        raise ValueError('SOURCE_MESH_NONDEFAULT_RESOURCE_SRT_UNASSESSED')
    # Omitted per-mesh fields use the pinned struct constructor, NOT guessed
    # renderer properties: Scale=1, Rotation=0, Pivot=0, Mesh pivot space.
    def binding(key,name,width):
        return _source_renderer_binding(row,emitter,particle,key,name,width)
    position=binding('PositionBinding','Position',3)
    scale=binding('ScaleBinding','Scale',3)
    rotation=binding('MeshOrientationBinding','MeshOrientation',4)
    offset=binding('CameraOffsetBinding','CameraOffset',1)[0]
    if offset!=0:raise ValueError('SOURCE_MESH_NONZERO_CAMERA_OFFSET_UNASSESSED')
    pose=frame['component_pose'];owner_scale=pose['scale'];owner_q=pose['quaternion_xyzw']
    def rotate(v,q):
        length=math.sqrt(sum(x*x for x in q))
        if not length or not math.isfinite(length):raise ValueError('SOURCE_GEOMETRY_INVALID_QUATERNION')
        x,y,z,w=[a/length for a in q];a,b,c=v
        dx,dy,dz=2*(y*c-z*b),2*(z*a-x*c),2*(x*b-y*a)
        return [a+w*dx+y*dz-z*dy,b+w*dy+z*dx-x*dz,c+w*dz+x*dy-y*dx]
    def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def unit(v):
        n=math.sqrt(sum(x*x for x in v))
        if not n or not math.isfinite(n):raise ValueError('SOURCE_GEOMETRY_FACING_BASIS_UNASSESSED')
        return [x/n for x in v]
    facing=row['source_facing_mode'];basis=None
    if facing!='Default':
        if facing=='Velocity':
            velocity=binding('VelocityBinding','Velocity',3)
            direction=unit(velocity) if any(velocity) else [0,0,1]
            inverse=[-owner_q[0],-owner_q[1],-owner_q[2],owner_q[3]]
            if row['local_space'] and not any(velocity):direction=rotate(direction,inverse)
            ref=[-math.copysign(1,direction[2]),0,0] if abs(direction[2])>.99 else [0,0,1]
            if row['local_space']:ref=rotate(ref,inverse)
        elif facing=='CameraPlane':
            if not camera:raise ValueError('SOURCE_CURRENT_VIEW_UNAVAILABLE')
            pitch,yaw,roll=[math.radians(x) for x in camera['rotation_degrees']]
            if roll!=0:raise ValueError('SOURCE_VIEW_ROLL_UNASSESSED')
            direction=[-math.cos(pitch)*math.cos(yaw),-math.cos(pitch)*math.sin(yaw),-math.sin(pitch)]
            ref=[-math.sin(pitch)*math.cos(yaw),-math.sin(pitch)*math.sin(yaw),math.cos(pitch)]
            if row['local_space']:
                inverse=[-owner_q[0],-owner_q[1],-owner_q[2],owner_q[3]]
                direction=rotate(direction,inverse);ref=rotate(ref,inverse)
        else:raise ValueError('SOURCE_MESH_FACING_UNASSESSED:'+facing)
        yaxis=unit(cross(ref,direction));basis=[direction,yaxis,cross(direction,yaxis)]
    def transform(local):
        # Payload is hash-verified SOLUM_Y_UP metres: reverse C and units once.
        local=[-local[2]*100,local[0]*100,local[1]*100]
        v=rotate([local[i]*scale[i] for i in range(3)],rotation)
        if basis:v=[sum(basis[a][i]*v[a] for a in range(3)) for i in range(3)]
        v=[v[i]+position[i] for i in range(3)]
        if row['local_space']:
            v=rotate([v[i]*owner_scale[i] for i in range(3)],owner_q)
            v=[v[i]+pose['translation_cm'][i] for i in range(3)]
        return [v[1]*.01,v[2]*.01,-v[0]*.01]
    points=[transform(v) for v in vertices]
    bounds=[min(v[a] for v in points) for a in range(3)]+[max(v[a] for v in points) for a in range(3)]
    indices=(0,len(vertices)//3,len(vertices)*2//3,len(vertices)-1)
    return bounds,{v:points[v] for v in indices}


def source_camera_spatial_receipt(camera, anchor_m, bounds_m, source_samples, uploaded_samples,
                                  *, uploaded_anchor_m=None):
    """Cold, bounded camera-depth evidence; facing is not camera attachment.

    Inputs are world-space SOLUM metres before material WPO. AABB depth is
    conservative, not the actual surface/fragment depth or visual parity.
    The captured fixture camera is NOT relabelled as the author's camera.
    """
    if not camera:raise ValueError('SOURCE_CURRENT_VIEW_UNAVAILABLE')
    if set(source_samples)!=set(uploaded_samples):
        raise ValueError('SOURCE_SPATIAL_SAMPLE_IDENTITY_MISMATCH')
    location=camera.get('location_cm',[]);angles=camera.get('rotation_degrees',[])
    inputs=[location,angles,anchor_m,bounds_m,*source_samples.values(),*uploaded_samples.values()]
    if uploaded_anchor_m is not None:inputs.append(uploaded_anchor_m)
    if (len(location)!=3 or len(angles)!=3 or len(anchor_m)!=3 or len(bounds_m)!=6
            or (uploaded_anchor_m is not None and len(uploaded_anchor_m)!=3)
            or not source_samples or any(len(v)!=3 for v in [*source_samples.values(),*uploaded_samples.values()])
            or any(not isinstance(v,(int,float)) or not math.isfinite(v) for group in inputs for v in group)
            or any(bounds_m[i]>bounds_m[i+3] for i in range(3))):
        raise ValueError('SOURCE_SPATIAL_INPUT_INVALID')
    pitch,yaw,_=[math.radians(x) for x in angles]
    ue_forward=[math.cos(pitch)*math.cos(yaw),math.cos(pitch)*math.sin(yaw),math.sin(pitch)]
    forward=[ue_forward[1],ue_forward[2],-ue_forward[0]]
    origin=[location[1]*.01,location[2]*.01,-location[0]*.01]
    def depth(point):return sum((point[i]-origin[i])*forward[i] for i in range(3))
    low=sum((bounds_m[i if forward[i]>=0 else i+3]-origin[i])*forward[i] for i in range(3))
    high=sum((bounds_m[i+3 if forward[i]>=0 else i]-origin[i])*forward[i] for i in range(3))
    anchor_depth=depth(anchor_m)
    return dict(source_camera_authority=camera.get('authority','UNAVAILABLE'),
        source_anchor_m=anchor_m,camera_position_m=origin,anchor_depth_m=anchor_depth,
        anchor_distance_m=math.sqrt(sum((anchor_m[i]-origin[i])**2 for i in range(3))),
        source_extent_m=[bounds_m[i+3]-bounds_m[i] for i in range(3)],
        bounds_depth_conservative_m=[low,high],
        source_sample_depth_m={i:depth(v) for i,v in source_samples.items()},
        uploaded_sample_depth_error_m=max(abs(depth(v)-depth(uploaded_samples[i])) for i,v in source_samples.items()),
        uploaded_anchor_m=uploaded_anchor_m,
        uploaded_anchor_error_m=max(abs(anchor_m[i]-uploaded_anchor_m[i]) for i in range(3)) if uploaded_anchor_m is not None else None,
        anchor_at_or_behind_near_plane=anchor_depth<=.1,
        near_plane_m=.1,near_plane_authority='EXISTING_SOLUM_DIAGNOSTIC_CAMERA_NOT_AUTHOR_NEAR_CLIP',
        boundary='SOURCE_WORLD_ANCHOR_AND_ACTUAL_CPU_UPLOAD_PRE_WPO',
        gpu_fragment_depth='UNAVAILABLE',visual_parity='NOT_CERTIFIED')


def _source_mesh_anchor(row,frame,emitter,particle):
    position=list(_source_renderer_binding(row,emitter,particle,'PositionBinding','Position',3))
    if row['local_space']:
        pose=frame['component_pose'];q=pose['quaternion_xyzw']
        length=math.sqrt(sum(v*v for v in q))
        if not length or not math.isfinite(length):raise ValueError('SOURCE_GEOMETRY_INVALID_QUATERNION')
        x,y,z,w=[v/length for v in q];a,b,c=[position[i]*pose['scale'][i] for i in range(3)]
        dx,dy,dz=2*(y*c-z*b),2*(z*a-x*c),2*(x*b-y*a)
        position=[a+w*dx+y*dz-z*dy,b+w*dy+z*dx-x*dz,c+w*dz+x*dy-y*dx]
        position=[position[i]+pose['translation_cm'][i] for i in range(3)]
    return [position[1]*.01,position[2]*.01,-position[0]*.01]


def audit_recorded_owner_geometry(join_path, manifest_path, log, receipt, frames, *, material_attributes=False):
    """Reverse trace actual CPU upload + admitted draw to ORIGINAL UE data.

    Fixed 1mm pre-WPO tolerance; no renderer-image or GPU-position credit.
    Independent unknown siblings are collected instead of stopping the batch.
    """
    tolerance=.001
    join=json.loads(Path(join_path).read_text());manifest=json.loads(Path(manifest_path).read_text())
    if join.get('failures'):raise ValueError('GEOMETRY_COMPLETE_OWNER_JOIN_REQUIRED')
    if not frames or len(frames)>16 or any(v<1 or v>manifest['shared_steps'] for v in frames):
        raise ValueError('GEOMETRY_AUDIT_FRAME_SCOPE_INVALID')
    actual={};failures=[];unknown=[];mesh_cache={};mesh_payloads={};mesh_identities={};checked=0;max_error=0;expected_keys=set();mesh_inventory=[]
    checked_attributes=0;attribute_max_error=0;attribute_failures=[];attribute_unknown=[]
    for line in log.splitlines():
        if not line.startswith('VFX_SOURCE_MESH_GEOMETRY '):continue
        values=dict(value.split('=',1) for value in line.split()[1:])
        key=(int(values['FRAME']),values['LAYER'],int(values['PARTICLE']))
        if key in actual:failures.append(dict(reason='DUPLICATE_GEOMETRY_RECEIPT',key=key))
        actual[key]=values
    admissions={(int(m[0]),m[1]):int(m[2]) for m in re.findall(
        r'VFX_FILAMENT_INDEXED_ADMISSION FRAME=(\d+) LAYER=(\S+) SLOT=\d+ INDEX_COUNT=(\d+)',log)}
    models={}
    for line in log.splitlines():
        if not line.startswith('VFX_SOURCE_NATIVE_MODEL '):continue
        values=dict(value.split('=',1) for value in line.split()[1:])
        key=(int(values['FRAME']),values['LAYER'])
        if key in models:failures.append(dict(reason='DUPLICATE_NATIVE_MODEL_RECEIPT',key=key))
        models[key]=values
    checked_models=set();spatial_rows=[];spatial_unknown=[]
    for component in join['components']:
        bundle=json.loads(Path(component['bundle']).read_text());identity=bundle['instance_id']
        rows={row['cache_emitter']:row for row in bundle['rows'] if row['consumer']=='MESH'}
        trace=Path(next(p for p in bundle['provenance'] if p.endswith('/'+identity+'/frames.jsonl.gz')))
        if digest_file(trace)!=bundle['provenance'][str(trace)]:raise ValueError('GEOMETRY_ORIGINAL_TRACE_CHANGED')
        capture=json.loads(Path(next(p for p in bundle['provenance'] if p.endswith('/capture.json'))).read_text())
        camera=capture.get('scenario',{}).get('view')
        for name,row in rows.items():
            mesh=row['mesh'];sha=mesh['sha256']
            if sha not in mesh_cache:
                payload=Path(mesh['path']).read_bytes();metadata=json.loads(Path(mesh['metadata']).read_text())
                if hashlib.sha256(payload).hexdigest()!=sha:raise ValueError('GEOMETRY_ORIGINAL_MESH_CHANGED')
                verify_mesh(payload,metadata)
                mesh_payloads[sha]=payload
                count,components=struct.unpack_from('<I',payload,12)[0],struct.unpack_from('<I',payload,20)[0]
                mesh_cache[sha]=[struct.unpack_from('<3f',payload,28+i*components*4) for i in range(count)]
                mesh_identities[sha]=mesh_identity(metadata)
            mesh_inventory.append(dict(instance=identity,emitter=name,mesh=mesh_identities[sha],
                mesh_sha256=sha,vertex_count=mesh['vertex_count'],local_space=row['local_space'],facing=row['source_facing_mode']))
        last=None;last_tick=None
        with gzip.open(trace,'rt') as stream:
            for raw in stream:
                frame=json.loads(raw);number=frame['step']+1
                if frame.get('cache_frame_accepted') is True:
                    current={e['emitter_name']:e for e in frame['emitters'] if e['emitter_index']>=0};last=current;last_tick=frame['source_tick_count']
                elif frame.get('component_complete') is True and not frame.get('component_active') and not frame.get('emitters'):
                    current={};last=None;last_tick=None
                elif frame.get('same_source_tick_as_last_capture') is True and last is not None and frame.get('source_tick_count')==last_tick:
                    current=last
                else:raise ValueError('GEOMETRY_SOURCE_FRAME_AUTHORITY_MISSING')
                if number not in frames:continue
                for name,row in rows.items():
                    emitter=current.get(name,dict(instances=0));layer=re.sub(r'[^A-Za-z0-9_.-]','_',identity+'.'+bundle['source']['asset_path']+'.'+name)
                    for particle in range(emitter['instances']):
                        key=(number,layer,particle);expected_keys.add(key);values=actual.get(key)
                        if not values:failures.append(dict(reason='GEOMETRY_RECEIPT_MISSING',key=key));continue
                        try:bounds,samples=_source_mesh_geometry(row,frame,emitter,particle,camera,mesh_cache[row['mesh']['sha256']])
                        except (ValueError,KeyError,TypeError) as error:
                            unknown.append(dict(reason=str(error),key=key));continue
                        checked+=1
                        observed=[float(v) for v in values['BOUNDS'].split(',')]
                        observed_samples={int(a[0]):list(map(float,a[1:])) for a in (v.split(',') for v in values['SAMPLES'].split(';'))}
                        errors=[abs(a-b) for a,b in zip(bounds,observed)]
                        errors.extend(abs(a-b) for v,point in samples.items() for a,b in zip(point,observed_samples.get(v,[])))
                        error=max(errors);max_error=max(max_error,error)
                        try:
                            spatial=source_camera_spatial_receipt(camera,
                                _source_mesh_anchor(row,frame,emitter,particle),bounds,samples,observed_samples,
                                uploaded_anchor_m=list(map(float,values['CENTER'].split(','))))
                            spatial_rows.append(dict(frame=number,instance=identity,emitter=name,
                                particle_index_in_frame=particle,facing=row['source_facing_mode'],**spatial))
                            if spatial['uploaded_anchor_error_m']>tolerance:
                                failures.append(dict(reason='SOURCE_PARTICLE_ANCHOR_MISMATCH',key=key,
                                    expected=spatial['source_anchor_m'],actual=spatial['uploaded_anchor_m']))
                        except (ValueError,KeyError,TypeError) as spatial_error:
                            spatial_unknown.append(dict(reason=str(spatial_error),key=key))
                        if len(observed)!=6 or set(observed_samples)!=set(samples) or any(len(v)!=3 for v in observed_samples.values()) or not all(math.isfinite(v) for v in observed) or not all(math.isfinite(x) for v in observed_samples.values() for x in v):
                            failures.append(dict(reason='GEOMETRY_RECEIPT_SHAPE_INVALID',key=key))
                        elif error>tolerance:failures.append(dict(reason='SOURCE_PRE_WPO_GEOMETRY_MISMATCH',key=key,error_m=error,expected_bounds=bounds,actual_bounds=observed))
                        if material_attributes:
                            try:
                                expected=_source_mesh_material_attributes(row,emitter,particle,mesh_payloads[row['mesh']['sha256']])
                                if values.get('MATERIAL_LAYOUT')!='UV0_COLOR_CUSTOM1_TO7' or 'MATERIAL_SAMPLES' not in values:
                                    raise ValueError('ACTUAL_MATERIAL_UPLOAD_RECEIPT_MISSING')
                                observed_attributes={int(a[0]):list(map(float,a[1:])) for a in
                                    (v.split(',') for v in values['MATERIAL_SAMPLES'].split(';'))}
                                if set(observed_attributes)!=set(expected) or any(len(v)!=31 or not all(math.isfinite(x) for x in v)
                                        for v in observed_attributes.values()):
                                    attribute_failures.append(dict(reason='MATERIAL_UPLOAD_RECEIPT_SHAPE_INVALID',key=key))
                                else:
                                    checked_attributes+=1
                                    differences=[(i,c,a,b) for i,channels in expected.items()
                                        for c,(a,b) in enumerate(zip(channels,observed_attributes[i])) if abs(a-b)>1e-5*max(1,abs(a))]
                                    attribute_max_error=max(attribute_max_error,max(abs(a-b) for i,channels in expected.items()
                                        for a,b in zip(channels,observed_attributes[i])))
                                    if differences:attribute_failures.append(dict(reason='SOURCE_MATERIAL_UPLOAD_MISMATCH',key=key,
                                        channels=differences[:16],channel_layout='UV0[0:2],COLOR[2:6],MESH_COLOR[6:10],BANKS[10:26],RANDOM[26],MASK[27],LOCAL_XYZ[28:31]'))
                            except (ValueError,KeyError,TypeError) as error:
                                attribute_unknown.append(dict(reason=str(error),key=key))
                        required=emitter['instances']*row['mesh']['index_count']
                        if admissions.get((number,layer))!=required:failures.append(dict(reason='GEOMETRY_NATIVE_ADMISSION_RANGE_MISMATCH',key=key))
                        model_key=(number,layer)
                        if models and model_key not in checked_models:
                            checked_models.add(model_key);model=models.get(model_key)
                            if model is None:failures.append(dict(reason='NATIVE_MODEL_RECEIPT_MISSING',key=model_key))
                            else:
                                matrix=[float(v) for v in model['MATRIX'].split(',')]
                                if model.get('BOUNDARY')!='NATIVE_TRANSFORM_MANAGER' or len(matrix)!=16 or any(
                                        not math.isfinite(v) or abs(v-(1 if i%5==0 else 0))>1e-6 for i,v in enumerate(matrix)):
                                    failures.append(dict(reason='WORLD_GEOMETRY_NATIVE_MODEL_NOT_IDENTITY',key=model_key,actual=matrix,
                                        expected='Identity;source particle/owner TRS already baked into upload stream'))
                        if int(values['VERTEX_COUNT'])!=row['mesh']['vertex_count'] or int(values['INDEX_COUNT'])!=row['mesh']['index_count'] or values['BOUNDARY']!='CPU_UPLOAD_PRE_WPO':
                            failures.append(dict(reason='GEOMETRY_PAYLOAD_OR_BOUNDARY_MISMATCH',key=key))
    for key in actual.keys()-expected_keys:failures.append(dict(reason='UNEXPECTED_GEOMETRY_RECEIPT',key=key))
    if not receipt.get('restore_matches_source'):failures.append(dict(reason='GEOMETRY_RESTORE_NOT_PROVEN'))
    texture_audit=_audit_straight_texture_decode(log)
    failures.extend(texture_audit['failures'])
    return dict(schema='solum.vfx-recorded-owner-geometry-audit/v1',status='FAIL' if failures or attribute_failures else 'PARTIAL' if unknown or attribute_unknown else 'PASS' if checked else 'BLOCKED',
        source_frames=sorted(frames),checked_particles=checked,expected_particles=len(expected_keys),receipts=len(actual),max_error_m=max_error,tolerance_m=tolerance,
        mesh_inventory=mesh_inventory,failures=failures,unassessed=unknown,boundary='CPU_UPLOAD_PRE_WPO_PLUS_NATIVE_DRAW_ADMISSION',
        native_model_status='PASS_IDENTITY_READBACK' if models and not any('MODEL' in f['reason'] for f in failures) else 'FAIL' if models else 'UNAVAILABLE',
        checked_native_models=len(checked_models),
        camera_space_audit=dict(status='PARTIAL' if spatial_unknown else 'PASS_SCOPED' if spatial_rows else 'UNAVAILABLE',
            mesh_rows=spatial_rows,unassessed=spatial_unknown,
            sprite_geometry='UNASSESSED_BY_MESH_AUDIT',
            author_camera='NOT_CAPTURED',gpu_vertex_positions='UNAVAILABLE',visual_parity='NOT_CERTIFIED'),
        material_attribute_audit=dict(requested=material_attributes,checked_particles=checked_attributes,max_error=attribute_max_error,
            failures=attribute_failures,unassessed=attribute_unknown,boundary='ACTUAL_CPU_UPLOAD_BEFORE_GPU_ATTRIBUTE_FETCH',
            gpu_attribute_fetch='NOT_TESTED'),
        texture_decode_audit=texture_audit,
        gpu_vertex_positions='UNAVAILABLE',world_position_offset_parity='NOT_TESTED',visual_parity='NOT_CERTIFIED',autonomous_niagara=False)


def recorded_mesh_bounds(packet_path, mesh_rows):
    """Conservative WORLD bounds from exact packet frames and owner TRS.

    Do not frame local particles as world-space particles. Retain V1 support;
    V2 lifecycle/pose frames follow the unchanged track layout. Two bounded
    passes avoid allocating a second particle snapshot of the packet.
    """
    stream=io.BytesIO(Path(packet_path).read_bytes())
    def read(size):
        data=stream.read(size)
        if len(data)!=size:raise ValueError('RECORDED_FRAMING_TRUNCATED')
        return data
    def integer():return struct.unpack('>I',read(4))[0]
    def bounded(value,maximum):
        if not 0<=value<=maximum:raise ValueError('RECORDED_FRAMING_BUDGET')
        return value
    def string():return read(bounded(integer(),4096)).decode()
    version=read(8)
    if version not in (b'SVRP0001',b'SVRP0002'):raise ValueError('RECORDED_FRAMING_PACKET_VERSION')
    string();string();start=stream.tell();tracks=bounded(integer(),128)
    frame_count=None
    for _ in range(tracks):
        string();count=bounded(integer(),10000)
        if frame_count is None:frame_count=count
        if count!=frame_count:raise ValueError('RECORDED_FRAMING_CLOCK_MISMATCH')
        for _ in range(count):
            read(16);bounded(integer(),4096)
            for _ in range(bounded(integer(),128)):string()
            read(bounded(integer(),32*1024*1024))
    poses=None
    if version==b'SVRP0002':
        identity=string()
        if not re.fullmatch(r'component_[0-9]{4}',identity):raise ValueError('RECORDED_FRAMING_OWNER_ID')
        if integer()!=frame_count:raise ValueError('RECORDED_FRAMING_POSE_CLOCK_MISMATCH')
        poses=[]
        for _ in range(frame_count):
            flags=read(3)
            if any(v not in (0,1) for v in flags):raise ValueError('RECORDED_FRAMING_LIFECYCLE_INVALID')
            exists,active,complete=flags
            if not exists and (active or not complete):raise ValueError('RECORDED_FRAMING_LIFECYCLE_INVALID')
            pose=struct.unpack('>10d',read(80)) if exists else None
            if pose and (not all(math.isfinite(v) for v in pose) or any(v<=0 for v in pose[3:6])
                    or sum(v*v for v in pose[6:])<=0):raise ValueError('RECORDED_FRAMING_POSE_INVALID')
            poses.append(pose)
    if stream.read(1):raise ValueError('RECORDED_FRAMING_TRAILING_BYTES')
    stream.seek(start);integer();bounds=[math.inf]*3+[-math.inf]*3
    for _ in range(tracks):
        name=string();count=integer();row=mesh_rows.get(name)
        extent=[0,0,0]
        if row and row.get('consumer','MESH')=='MESH':
            geometry=json.loads(Path(row['mesh']['metadata']).read_text())['geometry']
            extent=[max(abs(geometry['bounds_min'][a]),abs(geometry['bounds_max'][a])) for a in range(3)]
        for frame in range(count):
            read(16);instances=integer();fields=[string() for _ in range(integer())];data=read(integer())
            if len(data)!=instances*len(fields)*16:raise ValueError('RECORDED_FRAMING_FIELD_STRIDE')
            if not row or not instances:continue
            if 'Particles.Position' not in fields:raise ValueError('RECORDED_FRAMING_POSITION_MISSING')
            stride=len(fields)*16;position=fields.index('Particles.Position')*16
            scale=fields.index('Particles.Scale')*16 if 'Particles.Scale' in fields else None
            sprite_size=fields.index('Particles.SpriteSize')*16 if 'Particles.SpriteSize' in fields else None
            local=row.get('local_space',False);pose=poses[frame] if poses is not None else None
            if poses is not None and pose is None:raise ValueError('RECORDED_FRAMING_PARTICLES_WITHOUT_OWNER')
            for particle in range(instances):
                x,y,z=struct.unpack_from('<3f',data,particle*stride+position)
                sx,sy,sz=struct.unpack_from('<3f',data,particle*stride+scale) if scale is not None else (1,1,1)
                radius=math.sqrt((extent[0]*sy)**2+(extent[1]*sz)**2+(extent[2]*sx)**2)
                if row.get('consumer','MESH')=='SPRITE':
                    if sprite_size is None:raise ValueError('RECORDED_FRAMING_SPRITE_SIZE_REQUIRED')
                    size=struct.unpack_from('<2f',data,particle*stride+sprite_size)
                    radius=math.hypot(*size)*.005
                    if 'Particles.CameraOffset' in fields:
                        radius+=abs(struct.unpack_from('<f',data,particle*stride+fields.index('Particles.CameraOffset')*16)[0])*.01
                if pose is not None and local:
                    tx,ty,tz,ox,oy,oz,qx,qy,qz,qw=pose
                    qlen=math.sqrt(qx*qx+qy*qy+qz*qz+qw*qw)
                    qx,qy,qz,qw=(v/qlen for v in (qx,qy,qz,qw))
                    x,y,z=x*ox,y*oy,z*oz
                    cx,cy,cz=2*(qy*z-qz*y),2*(qz*x-qx*z),2*(qx*y-qy*x)
                    x,y,z=x+qw*cx+qy*cz-qz*cy+tx,y+qw*cy+qz*cx-qx*cz+ty,z+qw*cz+qx*cy-qy*cx+tz
                    radius*=max(ox,oy,oz)
                if not all(math.isfinite(v) for v in (x,y,z,radius)):raise ValueError('RECORDED_FRAMING_NONFINITE')
                for axis,value in enumerate((y*.01,z*.01,-x*.01)):
                    bounds[axis]=min(bounds[axis],value-radius);bounds[axis+3]=max(bounds[axis+3],value+radius)
    if not all(math.isfinite(v) for v in bounds):raise ValueError('RECORDED_FRAMING_EMPTY_OR_INVALID')
    return bounds


def serialized_source_mesh_bounds(metadata):
    """Exact saved ExtendedBounds, not vertex-extrema reconstruction.

    UE5.1 StaticMesh.cpp3526/5833 preserves this property for UE4 version
    >=474 and ReleaseObjectVersion>=StaticMeshExtendedBoundsFix(1).
    Only unchanged source packages in the current 5.0/5.1 load profile enter.
    """
    from ueassettool.package import UnrealPackage
    from ueassettool.properties import PropertyParser
    source=metadata['source'];path=Path(source['path'])
    if digest_file(path)!=source['sha256']:raise ValueError('SOURCE_BOUNDS_PACKAGE_HASH_CHANGED')
    with UnrealPackage(path) as package:
        version=package.summary.saved_by_engine_version
        release=next((r['version'] for r in package.summary.custom_versions
            if r['guid'].lower()=='9c54d522-a8264fbe-94210746-61b482d0'),-1)
        if ((version.major,version.minor) not in ((5,0),(5,1))
                or package.summary.file_version_ue4<474 or release<1):
            raise ValueError('SOURCE_BOUNDS_POSTLOAD_PRESERVATION_UNASSESSED')
        meshes=[i for i,e in enumerate(package.exports,1) if e.class_name=='StaticMesh' and e.is_asset]
        if len(meshes)!=1:raise ValueError('SOURCE_BOUNDS_MESH_NOT_UNIQUE')
        document=PropertyParser(package).parse_export(meshes[0])
    props=[r for r in document['properties'] if r['name']=='ExtendedBounds']
    if len(props)!=1 or props[0]['decode_status']!='decoded':raise ValueError('SOURCE_EXTENDED_BOUNDS_NOT_DECODED')
    values=props[0]['value']
    if not values.get('terminated'):raise ValueError('SOURCE_EXTENDED_BOUNDS_NOT_TERMINATED')
    fields={r['name']:r for r in values['properties']}
    def vector(name):
        field=fields[name]
        if field['decode_status']!='decoded':raise ValueError('SOURCE_BOUNDS_VECTOR_NOT_DECODED')
        return [field['value'][axis] for axis in ('x','y','z')]
    origin=vector('Origin');extent=vector('BoxExtent')
    if (any(not math.isfinite(v) for v in origin+extent) or any(v<=0 for v in extent)):
        raise ValueError('SOURCE_BOUNDS_NONFINITE_OR_DEGENERATE')
    return dict(bounds_min_cm=[a-b for a,b in zip(origin,extent)],
        bounds_max_cm=[a+b for a,b in zip(origin,extent)],bounds_source_sha256=source['sha256'],
        bounds_source_object=mesh_identity(metadata),
        bounds_source_authority='SOURCE_SERIALIZED_EXTENDED_BOUNDS_UE51_POSTLOAD_PRESERVED',
        bounds_property_sha256=props[0]['raw']['sha256'],bounds_release_custom_version=release)


def source_current_instance_inputs(kernel,row,capture_path,resource_inputs):
    """Explicit recorded-fixture producers, never implicit runtime defaults.
    The shader cannot admit this profile without source bounds and stateless
    view authority. Singleton material uniforms are deliberately bounded.
    """
    required=set(kernel.get('required_inputs',[])) & SOURCE_CURRENT_INSTANCE_INPUTS
    if not required:return None
    if not resource_inputs:raise ValueError('CURRENT_INSTANCE_SOURCE_RESOURCE_INPUTS_REQUIRED')
    root=Path(resource_inputs);index_path=root/'stage2_index.json'
    index=json.loads(index_path.read_text())
    if index.get('errors') or not index.get('engine_version','').startswith('5.1.1-'):
        raise ValueError('CURRENT_INSTANCE_SOURCE_RESOURCE_INDEX_INVALID')
    capture=json.loads(Path(capture_path).read_text())
    context=capture.get('context')
    if context not in ('SOURCE_BLUEPRINT_BEGINPLAY_SHARED_WORLD_FIXTURE_NOT_AUTHOR_GAMEPLAY',
                       'ISOLATED_GAME_WORLD_IDENTITY_TRANSFORM_NO_BLUEPRINT_INPUTS'):
        raise ValueError('CURRENT_INSTANCE_CAPTURE_CONTEXT_UNSUPPORTED')
    result=dict(contract=SOURCE_CURRENT_INSTANCE_CONTRACT,required_inputs=sorted(required),
        source_capture_sha256=digest_file(Path(capture_path)),resource_index_sha256=digest_file(index_path))
    if required & {'sourceParticleWorldOffset','sourceWorldToInstance'}:
        if row['consumer']!='MESH' or row['particle_peak']!=1:
            raise ValueError('SOURCE_CURRENT_INSTANCE_UNIFORM_REQUIRES_SINGLETON_MESH')
        result['singleton_source_particle_peak']=1
    if required & {'sourceInstanceLocalPositionCm','sourceInstanceBoundsMinCm','sourceInstanceBoundsMaxCm'}:
        if row['consumer']!='MESH':raise ValueError('SOURCE_INSTANCE_LOCAL_PRODUCER_REQUIRES_MESH')
        metadata=json.loads(Path(row['mesh']['metadata']).read_text())
        identity=mesh_identity(metadata)
        bounds_path=root/index['owner_mesh_bounds_file'];bounds=json.loads(bounds_path.read_text())
        matches=[r for r in bounds['rows'] if r['object']==identity]
        if len(matches)==1 and matches[0]['status']=='ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED':
            result.update(bounds_min_cm=matches[0]['min_ue_cm'],bounds_max_cm=matches[0]['max_ue_cm'],
                bounds_source_sha256=digest_file(bounds_path),bounds_source_object=identity,
                bounds_source_authority='ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED')
        elif not matches:
            result.update(serialized_source_mesh_bounds(metadata))
        else:raise ValueError('SOURCE_INSTANCE_ACTUAL_PRIMITIVE_BOUNDS_REQUIRED')
    if 'sourceTemporalSampleIndex' in required:
        # This exact submitted capture uses a NEW separate SceneCapture2D with
        # both capture flags false and no persistent view state. UE GetViewState
        # stays null; FViewInfo initializes TemporalJitterIndex=0, and
        # SceneVisibility only changes it inside a ViewState-gated branch.
        runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        owner=context=='SOURCE_BLUEPRINT_BEGINPLAY_SHARED_WORLD_FIXTURE_NOT_AUTHOR_GAMEPLAY'
        job=runtime/('ue_runtime_owner_job.py' if owner else 'ue_runtime_capture_job.py')
        expected_job=('37d80182b1d0c612c59bd6ae1dc0dc4044a4f284bbba0cca727f60e838a06e93' if owner else
                      '42bc9866ac5d5c07bc2405091626a4897f83cae6f1223f5be0ad22582dc0adab')
        if digest_file(job)!=expected_job:
            raise ValueError('SOURCE_STATELESS_CAPTURE_JOB_IDENTITY_REQUIRED')
        if not owner:
            # Bind this standalone header to the immutable submitted job, not
            # today's exporter. Its NEW SceneCapture has both flags false;
            # the pinned UE constructor leaves persistent rendering false.
            collection=Path(capture_path).parents[2]/'collection_receipt.json'
            collected=json.loads(collection.read_text());key=str(Path(capture_path).relative_to(collection.parent))
            identity=collected.get('downloaded',{}).get(key,{})
            if not identity and isinstance(collected.get('reused'),dict):identity=collected['reused'].get(key,{})
            if (collected.get('job')!='solum-vfx50-render-synchronized-capture'
                    or identity.get('sha256')!=digest_file(Path(capture_path))):
                raise ValueError('SOURCE_STATELESS_CAPTURE_OUTPUT_IDENTITY_REQUIRED')
            files=next(ast.literal_eval(n.value) for n in ast.parse(job.read_bytes()).body
                if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOLUM_PLUGIN_FILES' for t in n.targets))
            cpp=files['Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp']
            if hashlib.sha256(cpp.encode()).hexdigest()!='177446b3aef19b2c9d8a65053e993d05375d6b035837e9842672f332d7aa65d1':
                raise ValueError('SOURCE_STATELESS_CAPTURE_CPP_CHANGED')
            result['standalone_capture_authority']=dict(collection_sha256=digest_file(collection),cpp_sha256=hashlib.sha256(cpp.encode()).hexdigest(),
                context=context,author_gameplay_inputs='NOT_CAPTURED')
        source=runtime/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
        visibility=source/'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Source/Runtime/Renderer/Private/SceneVisibility.cpp'
        component=source/'Engine/Source/Runtime/Engine/Private/Components/SceneCaptureComponent.cpp'
        if digest_file(visibility)!='384b54d87c301781a1b3e8fde460101b8d36bd19995c2673dabe9607b5eaaf02' or digest_file(component)!='9f46e8fa5cbe4381ed1f4646d2ae7c552aca8bb3479d8b09deff04fc521e2b62':
            raise ValueError('SOURCE_STATELESS_CAPTURE_RULE_IDENTITY_REQUIRED')
        result.update(temporal_sample_index=0,temporal_authority='STATELESS_SEPARATE_SCENE_CAPTURE',
            temporal_source=dict(job_sha256=digest_file(job),visibility_sha256=digest_file(visibility),
                capture_component_sha256=digest_file(component)))
    return result


def source_mip_request(values, major, minor, texture_class):
    """Source intent only: a group request is NOT an effective device profile.
    UE5.1 UTexture constructor/CurveLinearColorAtlas constructor are pinned.
    Storage precision never determines mip policy.
    """
    certified=(major,minor)==(5,1) and texture_class in ('Texture2D','CurveLinearColorAtlas')
    raw=values.get('MipGenSettings')
    basis='TAGGED_PROPERTY'
    if raw is None and certified:
        raw='TMGS_NoMipmaps' if texture_class=='CurveLinearColorAtlas' else 'TMGS_FromTextureGroup'
        basis='UE5.1_CLASS_CONSTRUCTOR'
    request={'TMGS_NoMipmaps':'NONE','TMGS_FromTextureGroup':'FROM_GROUP',
             'TMGS_SimpleAverage':'AVERAGE'}.get(raw,'UNKNOWN') if certified else 'UNKNOWN'
    return dict(request=request,basis=basis,source_setting=raw,
                effective_profile_verified=False)


def source_texture_mip_request(source):
    from ueassettool.package import UnrealPackage
    from ueassettool.properties import PropertyParser
    path=Path(source['source_path'])
    if digest_file(path)!=source['source_sha256']:
        raise ValueError('SOURCE_TEXTURE_MIP_IDENTITY_MISMATCH')
    with UnrealPackage(path,hash_export_payloads=False) as package:
        exports=[i for i,e in enumerate(package.exports,1)
            if e.class_name in ('Texture2D','CurveLinearColorAtlas') and package.object_path(i)==source['object']]
        if len(exports)!=1:raise ValueError('SOURCE_TEXTURE_MIP_EXPORT_UNAVAILABLE')
        parsed=PropertyParser(package).parse_export(exports[0])
        if parsed.get('parse_status')!='decoded_properties':
            raise ValueError('SOURCE_TEXTURE_MIP_PROPERTIES_UNAVAILABLE')
        values={p['name']:p['value'] for p in parsed.get('properties',[]) if p.get('decode_status')=='decoded'}
        version=package.summary.saved_by_engine_version
        result=source_mip_request(values,version.major if version else None,
            version.minor if version else None,package.exports[exports[0]-1].class_name)
        result.update(source_sha256=source['source_sha256'],
            group=values.get('LODGroup','UE5.1_ZERO_CDO_GROUP_UNRESOLVED'),
            filter=values.get('Filter','TF_Default') if version and (version.major,version.minor)==(5,1) else 'UNKNOWN')
        return result


def source_texture_transport(source):
    """Use the existing verified precision transport, never Bitmap-quantize PNG16.
    Cold import selection only; original source resource remains unchanged.
    """
    path=Path(source['output_path']);sha=source['output_sha256']
    if source.get('state')!='VERIFIED_EXPORTED' or digest_file(path)!=sha:
        raise ValueError('SOURCE_TEXTURE_BYTES_NOT_VERIFIED')
    fmt=source.get('source_format')
    result=dict(path=str(path),sha256=sha,source_sha256=sha,source_format=fmt,
                format='ORIGINAL',max_component_absolute_error=0.0)
    if fmt in ('TSF_BGRA8','TSF_RGBA8','TSF_G8'):return result
    if fmt not in ('TSF_RGBA16','TSF_RGBA16F','TSF_G16'):
        raise ValueError('SOURCE_TEXTURE_PRECISION_FORMAT_UNSUPPORTED:'+str(fmt))
    if source['sampling']['color_space']!='LINEAR_DATA':
        raise ValueError('SOURCE_PRECISION_TRANSPORT_REQUIRES_LINEAR_DATA')
    if fmt=='TSF_RGBA16F':
        # Older source manifests already export exact NPY, without the newer
        # redundant runtime_half_* cache metadata. Validate those original bytes.
        try:validate_source_rgba16f_transport(path.read_bytes(),source['width'],source['height'])
        except UEAssetError as error:raise ValueError('SOURCE_HALF_TRANSPORT_INVALID:'+str(error)) from error
        result.update(format='RGBA16F_NPY')
        return result
    prefix='runtime_float' if fmt=='TSF_G16' else 'runtime_half'
    expected=('FLOAT32_RED_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED' if fmt=='TSF_G16'
              else 'HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED')
    if source.get('runtime_upload_state')!=expected:
        raise ValueError('SOURCE_PRECISION_TRANSPORT_NOT_PREPARED')
    selected=source.get(prefix+'_path');selected_sha=source.get(prefix+'_sha256')
    if (not selected or source.get(prefix+'_source_sha256')!=sha
            or digest_file(Path(selected))!=selected_sha):
        raise ValueError('SOURCE_PRECISION_TRANSPORT_IDENTITY_MISMATCH')
    error=source.get(prefix+'_max_component_absolute_error')
    if not isinstance(error,(int,float)) or not math.isfinite(error) or error<0:
        raise ValueError('SOURCE_PRECISION_TRANSPORT_ERROR_RECEIPT_MISSING')
    result.update(path=selected,sha256=selected_sha,
                  format='R32F_NPY' if fmt=='TSF_G16' else 'RGBA16F_NPY',
                  max_component_absolute_error=error)
    if fmt=='TSF_G16':
        from ueassettool.resource_plan import source_g16_sample_channels
        result['sample_channels']=source_g16_sample_channels(source)
    return result


def source_map_presentation_inputs(map_path,project_config=None):
    """Retain authored context with provenance, not invented final view values.
    Uses the existing strict package/property/graph readers; no Editor job or
    effect-name lookup. Constructor/CVar/dynamic inputs remain explicit gaps.
    """
    from ueassettool.package import UnrealPackage
    from ueassettool.properties import PropertyParser
    from ueassettool.blueprint import BlueprintGraphDecoder
    from ueassettool.model import to_plain
    volumes=[];spawns=[];failures=[];renderer_config=None
    if project_config:
        config=Path(project_config);section='';values={}
        # Only public renderer settings: never serialize an entire project
        # config, which may also contain credentials/security tokens.
        allowed={'r.DefaultFeature.AutoExposure','r.DefaultFeature.AutoExposure.Method',
            'r.DefaultFeature.AutoExposure.Bias','r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange'}
        for line in config.read_text().splitlines():
            line=line.strip()
            if line.startswith('['):section=line
            if section=='[/Script/Engine.RendererSettings]' and '=' in line:
                key,value=line.split('=',1)
                if key.strip() in allowed:values[key.strip()]=value.strip()
        renderer_config=dict(path=str(config),sha256=digest_file(config),authored_values=values,
            effective_renderer_cvars=False)
    with UnrealPackage(map_path) as package:
        parser=PropertyParser(package)
        for index,export in enumerate(package.exports,1):
            if export.class_name!='PostProcessVolume':continue
            try:
                decoded=parser.parse_export(index)
                if decoded.get('parse_status')!='decoded_properties' or not decoded.get('property_terminator_found'):
                    raise ValueError('SOURCE_POSTPROCESS_PROPERTIES_NOT_FULLY_DECODED')
                properties={p['name']:p for p in decoded['properties']}
                settings={p['name']:p for p in properties['Settings']['value']['properties']}
                overrides=[]
                for name,row in settings.items():
                    if not name.startswith('bOverride_') or row.get('value') is not True:continue
                    target=name[len('bOverride_'):];value=settings.get(target)
                    overrides.append(dict(parameter=target,value=None if value is None else value['value'],
                        state='NATIVE_CONSTRUCTOR_REQUIRED' if value is None else 'TAGGED_SOURCE_VALUE',
                        override_provenance={k:row.get(k) for k in ('header_physical_offset','value_physical_offset','size','sha256')},
                        value_provenance=None if value is None else {k:value.get(k) for k in ('header_physical_offset','value_physical_offset','size','sha256')}))
                volumes.append(dict(object=package.object_path(index),overrides=overrides,
                    volume_controls={k:dict(value=properties[k]['value'],state='TAGGED_SOURCE_VALUE') if k in properties
                        else dict(value=None,state='NATIVE_CONSTRUCTOR_REQUIRED')
                        for k in ('bUnbound','bEnabled','Priority','BlendWeight','BlendRadius')},
                    final_view_executed=False))
            except (UEAssetError,ValueError,KeyError,TypeError) as error:
                failures.append(dict(OWNER=package.object_path(index),REASON_CODE='SOURCE_POSTPROCESS_CONTEXT_UNASSESSED',
                    INPUT_STATE=str(map_path),EXPECTED='Exact tagged volume settings',ACTUAL=str(error),
                    ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_INDEPENDENT_SOURCE_OWNERS'))
        try:graph=BlueprintGraphDecoder(package).decode(include_niagara=False)
        except UEAssetError as error:
            failures.append(dict(OWNER='SourceMapBlueprintGraph',REASON_CODE='SOURCE_CONTEXT_GRAPH_UNASSESSED',
                INPUT_STATE=str(map_path),EXPECTED='Strict complete source graph',ACTUAL=str(error),
                ACTION_TAKEN='RETAIN_INDEPENDENT_POSTPROCESS_INPUTS_DO_NOT_EXECUTE_GRAPH'))
            graph=dict(graphs=[],status='UNASSESSED',integrity={})
        for group in graph['graphs']:
            for node in group['nodes']:
                if node['class']!='K2Node_SpawnActorFromClass':continue
                fields=[]
                for pin in node['pins']:
                    if pin['name']!='Class' and not pin['name'].startswith('SpawnTransform'):continue
                    fields.append(dict(name=pin['name'],default_value=pin['default_value'],
                        default_object=pin['default_object'],linked_to=pin['linked_to'],
                        state='SOURCE_SPLIT_INPUTS_REQUIRED' if pin.get('sub_pins')
                            else 'CURRENT_LINKED_INPUT_REQUIRED' if pin['linked_to'] else 'SOURCE_UNLINKED_PIN_DEFAULT',
                        provenance=pin['provenance']))
                spawns.append(dict(node=node['object'],fields=fields,execution_proven=False))
        return dict(schema='solum.source-map-presentation-inputs/v1',
            status='SOURCE_TAGS_RETAINED_NOT_FINAL_VIEW' if not failures else 'PARTIAL_SOURCE_CONTEXT',
            source=dict(path=str(map_path),sha256=package.sha256,engine_version=to_plain(package.summary.saved_by_engine_version)),
            authored_renderer_config=renderer_config,
            postprocess_volumes=volumes,spawn_calls=spawns,graph_status=graph['status'],graph_integrity=graph['integrity'],
            failures=failures,source_final_view=False,author_camera=False,solum_execution=False,
            required_context=['Effective renderer CVars including extended luminance range',
                'Native defaults for untagged overridden values and volume controls',
                'Actual view exposure/pre-exposure, tone curve and bloom resolve',
                'Current linked spawn locations and actual author camera',
                'Receiver/lighting and other author scene dependencies'])


def audit_owner_texture_uploads(proof_path,assets_path):
    """Join source-derived texture bindings to actual cold native-format receipts.
    This certifies allocation/upload transport, NOT GPU texel values or shading.
    """
    proof=Path(proof_path);assets=Path(assets_path);expected={};failures=[];actual={}
    owner=json.loads((assets/'assets/env/p63/vfx/imported_layer/binding.json').read_text())
    for component in owner['owner_instances']:
        binding=json.loads((assets/'assets'/component['binding_asset']).read_text())
        for layer in binding['layers']:
            for texture in layer['textures']:
                try:
                    source=texture.get('source_transport',{})
                    fmt=source.get('format','ORIGINAL')
                    native,transport={'RGBA16F_NPY':('RGBA16F','HALF'),'R32F_NPY':('R32F','FLOAT')}.get(fmt,
                        ('SRGB8_A8' if texture['color_space']=='SRGB_COLOR' else 'RGBA8','UBYTE'))
                    if fmt not in ('ORIGINAL','RGBA16F_NPY','R32F_NPY'):
                        raise ValueError('SOURCE_TEXTURE_TRANSPORT_FORMAT_UNSUPPORTED')
                    path=assets/'assets'/texture['asset_path']
                    if digest_file(path)!=texture['sha256'] or path.stat().st_size!=texture['byte_length']:
                        raise ValueError('STAGED_TEXTURE_BYTES_CHANGED')
                    item=dict(native_format=native,transport=transport,byte_length=texture['byte_length'],
                        sha256=texture['sha256'],source_format=source.get('source_format','ORIGINAL'),
                        sample_channels=texture.get('sample_channels','IDENTITY'))
                    previous=expected.setdefault(texture['id'],item)
                    if previous!=item:raise ValueError('SOURCE_TEXTURE_ID_COLLISION')
                except (ValueError,KeyError,OSError) as error:
                    failures.append(dict(OWNER=layer['source_owner'],REASON_CODE='TEXTURE_UPLOAD_BINDING_INVALID',
                        INPUT_STATE=texture.get('id'),EXPECTED='Verified source transport',ACTUAL=str(error),
                        ACTION_TAKEN='COLLECT_INDEPENDENT_TEXTURES_NO_PARITY_CREDIT'))
    for line in (proof/'device.log').read_text().splitlines():
        if not line.startswith('VFX_TEXTURE_UPLOAD '):continue
        fields=dict(item.split('=',1) for item in line.split()[1:])
        resource=fields['RESOURCE'];pair=(fields['NATIVE_FORMAT'],fields['TRANSPORT'],fields.get('SAMPLE_CHANNELS','IDENTITY'))
        if resource in actual and actual[resource]!=pair:
            failures.append(dict(OWNER=resource,REASON_CODE='NATIVE_TEXTURE_FORMAT_CONFLICT',INPUT_STATE=pair,
                EXPECTED=actual[resource],ACTUAL=pair,ACTION_TAKEN='PRESERVE_FAILURE_CONTINUE_SIBLINGS'))
        actual[resource]=pair
    for resource,item in expected.items():
        pair=(item['native_format'],item['transport'],item['sample_channels'])
        if actual.get(resource)!=pair:
            failures.append(dict(OWNER=resource,REASON_CODE='NATIVE_TEXTURE_UPLOAD_NOT_PROVEN',
                INPUT_STATE=item,EXPECTED=pair,ACTUAL=actual.get(resource),
                ACTION_TAKEN='NO_UPLOAD_CREDIT_CONTINUE_OTHER_RESOURCES'))
    # The existing hero backend also allocates common atlases. They are not
    # source import bindings; retain them explicitly, never silently credit
    # their formats as additional source texture proof.
    unjoined=[dict(OWNER=resource,REASON_CODE='ALLOCATION_OUTSIDE_SOURCE_BINDING_SCOPE',
        INPUT_STATE=actual[resource],EXPECTED='Separately assessed allocation owner',ACTUAL='NOT_JOINED',
        ACTION_TAKEN='RETAIN_UNASSESSED_NO_SOURCE_CREDIT') for resource in sorted(actual.keys()-expected.keys())]
    return dict(schema='solum.source-texture-upload-audit/v1',
        status='FAIL' if failures else ('PASS_SCOPED' if unjoined else 'PASS'),
        checked_resources=len(expected),native_resources=len(actual),failures=failures,
        outside_source_scope=unjoined,
        native_formats={fmt:sum(pair[0]==fmt for pair in actual.values()) for fmt in sorted({p[0] for p in actual.values()})},
        source_bindings=expected,device_log_sha256=digest_file(proof/'device.log'),
        gpu_texel_fetch='NOT_MEASURED',scene_parity=False)


def restage_owner_texture_precision(join_path,output):
    """Visit all independent source rows; publish bindings only after a clean batch.
    Reuse existing shaders, mesh, packet, and converted texture files.
    """
    join=json.loads(Path(join_path).read_text());output=Path(output)
    if join.get('failures'):raise ValueError('TEXTURE_PRECISION_COMPLETE_OWNER_JOIN_REQUIRED')
    folder=output/'assets/env/p63/vfx/imported_layer';pending=[];changes=[];failures=[];examined=0
    verified={};copies={};resources_cache={}
    for component in join['components']:
        identity=component['instance_id'];binding=folder/(identity+'.binding.json')
        try:
            original=binding.read_bytes();current=json.loads(original)
            bundle=json.loads(Path(component['bundle']).read_text())
            source_rows={r['native_owner']:r for r in bundle['rows']}
            for layer in current['layers']:
                examined+=1
                try:
                    source_row=source_rows[layer['source_owner']]
                    kernel_path=Path(source_row['material']['kernel_path'])
                    resource_path=kernel_path.parent/'resources.json'
                    if resource_path not in resources_cache:
                        resources_cache[resource_path]={r['object']:r for r in json.loads(resource_path.read_text())['textures']}
                    for texture in layer['textures']:
                        source=resources_cache[resource_path][texture['object']]
                        key=(str(resource_path),texture['object'])
                        if key not in verified:
                            verified[key]=source_texture_transport(source)
                            if verified[key]['format']!='ORIGINAL':
                                verified[key]['mip_request']=source_texture_mip_request(source)
                        transport=verified[key]
                        if transport['format']=='ORIGINAL':continue
                        old_sha=texture['sha256']
                        if old_sha not in (transport['source_sha256'],transport['sha256']):
                            raise ValueError('STAGED_TEXTURE_NOT_ORIGINAL_OR_VERIFIED_TRANSPORT')
                        selected=Path(transport['path']);destination=folder/(transport['sha256']+selected.suffix)
                        updated=dict(texture,id='recorded.texture.'+transport['sha256'][:20],
                            sha256=transport['sha256'],byte_length=selected.stat().st_size,
                            asset_path='env/p63/vfx/imported_layer/'+destination.name,
                            source_transport=transport,sample_channels=transport.get('sample_channels','IDENTITY'),
                            source_mip_request=transport['mip_request'])
                        if updated!=texture:
                            texture.update(updated);changes.append(dict(instance=identity,layer=layer['layer_id'],
                                object=texture['object'],previous_sha256=old_sha,transport=transport))
                        copies[str(destination)]=selected
                except (KeyError,ValueError,OSError) as error:
                    failures.append(dict(OWNER='source_texture_transport',REASON_CODE='TEXTURE_PRECISION_BINDING_REJECTED',
                        INPUT_STATE=layer.get('source_owner'),EXPECTED='Verified original-to-precision resource mapping',
                        ACTUAL=str(error),ACTION_TAKEN='COLLECT_SIBLINGS_REJECT_BATCH'))
            pending.append((binding,original,current))
        except (KeyError,ValueError,OSError) as error:
            failures.append(dict(OWNER='restage_owner_texture_precision',REASON_CODE='TEXTURE_PRECISION_COMPONENT_REJECTED',
                INPUT_STATE=identity,EXPECTED='Existing source bundle and staged binding',ACTUAL=str(error),
                ACTION_TAKEN='COLLECT_OTHER_COMPONENTS_REJECT_BATCH'))
    if not failures:
        for binding,original,current in pending:
            if binding.read_bytes()!=original:raise ValueError('TEXTURE_PRECISION_CONCURRENT_BINDING_CHANGE')
        for destination,source in copies.items():
            destination=Path(destination)
            if destination.exists():
                if digest_file(destination)!=digest_file(source):raise ValueError('TEXTURE_PRECISION_DESTINATION_CONFLICT')
            else:shutil.copyfile(source,destination)
        for binding,original,current in pending:
            binding.write_text(json.dumps(current,indent=2)+'\n')
    return dict(schema='solum.recorded-texture-precision-restage/v1',
        status='REJECTED' if failures else 'STAGED_NOT_PHYSICALLY_PROVEN',examined=examined,
        unique_textures=len(verified),changes=changes,failures=failures,
        source_join_sha256=digest_file(Path(join_path)),physical_texture_fetch=False,
        binding_sha256={str(binding):digest_file(binding) for binding,_,_ in pending})


def recorded_bundle_capture_path(bundle):
    """The packet selects its source capture; provenance iteration is not identity."""
    capture=bundle.get('source_capture') or bundle.get('packet',{}).get('source_metadata')
    if not capture:
        candidates=[p for p in bundle['provenance'] if p.endswith('/capture.json')]
        if len(candidates)!=1:raise ValueError('RECORDED_CAPTURE_SOURCE_AMBIGUOUS')
        capture=candidates[0]
    expected=bundle['provenance'].get(capture)
    if not expected or digest_file(Path(capture))!=expected:raise ValueError('RECORDED_CAPTURE_SOURCE_CHANGED')
    return capture


def index_repaired_source_programs(roots):
    """Reuse only paired, receipt-hashed shader/binary repairs, not file names."""
    result={}
    for root in map(Path,roots):
        for name in ('material_uv_policy_restage.json','material_depth_policy_restage.json'):
            receipt_path=root/name
            if not receipt_path.is_file():continue
            receipt=json.loads(receipt_path.read_text())
            if receipt.get('status')!='STAGED_NOT_PHYSICALLY_PROVEN' or receipt.get('failures'):continue
            for row in receipt['changes']:
                source_sha=row['source_shader_sha256'];source=root/'source_depth_policy'/(source_sha+'.mat')
                program=row['new_program'];binary=root/'assets'/program['asset_path']
                if not source.is_file() or not binary.is_file():continue
                if digest_file(source)!=source_sha or digest_file(binary)!=program['sha256']:continue
                item=dict(path=str(binary),sha256=program['sha256'],source_path=str(source),source_sha256=source_sha,
                    byte_length=binary.stat().st_size,repair_receipt=str(receipt_path),repair_receipt_sha256=digest_file(receipt_path))
                previous=result.get(source_sha)
                if previous and previous['sha256']!=item['sha256']:raise ValueError('SOURCE_PROGRAM_REPAIR_BINARY_AMBIGUOUS')
                result[source_sha]=item
    return result


def select_current_source_programs(kernel,material,repaired):
    """Current full shader policy must match; a green old compile isn't enough."""
    contract=kernel['material_contract'];preparation=json.loads(Path(material['receipt']).read_text())
    kw=dict(scene_depth_contract=preparation['depth_contract'],material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
        source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
    if set(kernel.get('required_inputs',[])) & SOURCE_CURRENT_INSTANCE_INPUTS:
        kw['source_current_instance_contract']=SOURCE_CURRENT_INSTANCE_CONTRACT
    if 'accumulation' in material['programs']:
        pair=filament_distortion_material_pair(kernel,**kw)
        shaders=dict(color=pair['color_shader'],accumulation=pair['accumulation_shader'])
    else:
        shaders=dict(color=filament_source(kernel,blend=contract['blend'],shading=contract['shading'],
            two_sided=contract.get('two_sided'),mask_threshold=contract.get('mask_threshold') if contract['blend']=='masked' else None,**kw))
    selected={}
    for kind,shader in shaders.items():
        original=material['programs'][kind];source=Path(original['path']).with_suffix('.mat')
        if digest_file(source)!=original['source_sha256']:raise ValueError('SOURCE_ORIGINAL_PROGRAM_SHADER_CHANGED')
        expected=hashlib.sha256(shader.encode()).hexdigest()
        if original['source_sha256']==expected:
            if digest_file(Path(original['path']))!=original['sha256']:raise ValueError('SOURCE_ORIGINAL_PROGRAM_BYTES_CHANGED')
            selected[kind]=dict(original,source_path=str(source))
        elif expected in repaired:
            candidate=repaired[expected]
            if digest_file(Path(candidate['path']))!=candidate['sha256'] or digest_file(Path(candidate['source_path']))!=expected:
                raise ValueError('SOURCE_REPAIRED_PROGRAM_CHANGED')
            selected[kind]=candidate
        else:raise ValueError('SOURCE_CURRENT_SHADER_POLICY_NOT_PREPARED:'+kind+':'+expected)
    return selected


def stage_render_assets(bundle_path, packet_path, output, matc=None,resource_inputs=None,binding_filename='binding.json',
                        repaired_programs=None):
    """Stage existing verified resources for the SAME imported-layer presenter.
    Content-addressed IDs deduplicate across layers. No material compilation or UE run.
    """
    bundle=json.loads(Path(bundle_path).read_text())
    if bundle['status']!='RESOURCES_JOINED_NOT_ADMITTED' or bundle['failures']:
        raise ValueError('RECORDED_STAGING_REQUIRES_JOINED_BUNDLE')
    if bundle.get('source_capture') or repaired_programs is not None:
        for path,sha in bundle['provenance'].items():
            if not Path(path).is_file() or digest_file(Path(path))!=sha:
                raise ValueError('RECORDED_STAGING_PROVENANCE_CHANGED:'+path)
    output=Path(output);assets=output/'assets/env/p63/vfx/imported_layer'
    assets.mkdir(parents=True,exist_ok=True)
    pipeline=next((Path(p).parent for p in bundle['provenance'] if p.endswith('/runtime_bindings.json')),None)
    def copy(path,sha,extension):
        path=Path(path)
        if digest_file(path)!=sha:raise ValueError('RECORDED_STAGING_HASH_CHANGED:'+str(path))
        name=sha+extension;destination=assets/name
        if destination.exists():
            if digest_file(destination)!=sha:raise ValueError('RECORDED_STAGING_DESTINATION_CONFLICT')
        else:shutil.copyfile(path,destination)
        return dict(asset_path='env/p63/vfx/imported_layer/'+name,sha256=sha,byte_length=path.stat().st_size)
    packet=copy(packet_path,bundle['packet']['packet_sha256'],'.svrp')
    capture_path=recorded_bundle_capture_path(bundle)
    rows=[]
    for row in bundle['rows']:
        consumer=row.get('consumer','MESH')
        props={p['name']:p['value_ue_text'] for p in row['source_renderer_properties']['properties']}
        if consumer=='LIGHT':
            # Light has no material/mesh slot. Preserve its source contract;
            # serialization is not admission of a physical light executor.
            rows.append(dict(schema='solum.vfx-imported-layer-execution-proof/v1',diagnostic_only=True,
                ready_for_capture=False,consumer=consumer,source_owner=row['native_owner'],
                layer_id=re.sub(r'[^A-Za-z0-9_.-]','_',
                    (bundle['instance_id']+'.' if 'instance_id' in bundle else '')+bundle['source']['asset_path']+'.'+row['cache_emitter']),
                recorded_emitter=row['source_emitter']+'.EmitterUpdateScript',
                source_local_space=row['local_space'],particle_peak=max(1,row['particle_peak']),
                source_light_profile=row['source_light_profile'],
                source_renderer_order=source_renderer_order_profile(props,light=True),
                physical_execution=False,distortion_program=None))
            continue
        kernel_path=Path(row['material']['kernel_path']) if 'kernel_path' in row['material'] else pipeline/'kernels.json'
        kernels=json.loads(kernel_path.read_text())['kernels']
        texture_sources={r['object']:r for r in json.loads((kernel_path.parent/'resources.json').read_text())['textures']}
        props={p['name']:p['value_ue_text'] for p in row['source_renderer_properties']['properties']}
        consumer=row.get('consumer','MESH');facing=row.get('source_facing_mode','Default')
        if consumer=='MESH' and (facing not in ('Default','CameraPlane','Velocity','CameraPosition') or props.get('bLockedAxisEnable')!='False'):
            raise ValueError('RECORDED_MESH_FACING_PROFILE_UNSUPPORTED:'+row['source_owner'])
        if consumer=='MESH' and facing=='Velocity':
            velocity_binding=props.get('VelocityBinding','')
            if (not re.search(r'ParamMapVariable=\(Name="Particles\.Velocity"',velocity_binding)
                    or not re.search(r'DataSetVariable=\(Name="Velocity"',velocity_binding)
                    or 'bBindingExistsOnSource=True' not in velocity_binding
                    or re.search(r'BoundVariable=\([^)]*Name=',velocity_binding)):
                raise ValueError('RECORDED_SIMULATION_VELOCITY_BINDING_REQUIRED:'+row['source_owner'])
        m=None
        if consumer=='MESH':
            mesh=row['mesh'];metadata=json.loads(Path(mesh['metadata']).read_text())
            verify_mesh(Path(mesh['path']).read_bytes(),metadata)
            m=copy(mesh['path'],mesh['sha256'],'.svxm3')
            m.update(id='recorded.mesh.'+mesh['sha256'][:20],source_object=mesh_identity(metadata),
                vertex_count=mesh['vertex_count'],index_count=mesh['index_count'],
                coordinate_basis='SOLUM_Y_UP',uv_convention='UE_TO_GLTF_FLIP_V',
                bounds_min=metadata['geometry']['bounds_min'],bounds_max=metadata['geometry']['bounds_max'])
        elif consumer not in ('SPRITE','RIBBON'):raise ValueError('RECORDED_STAGED_CONSUMER_UNSUPPORTED')
        candidates=[k['kernel'] for k in kernels if hashlib.sha256(json.dumps(k['kernel'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==row['material']['kernel_sha256']]
        if len(candidates)!=1:raise ValueError('RECORDED_KERNEL_IDENTITY_NOT_UNIQUE')
        kernel=candidates[0];textures=[]
        current_inputs=source_current_instance_inputs(kernel,row,capture_path,resource_inputs)
        for request in kernel['resources']:
            source=texture_sources[request['object']]
            if source['state']!='VERIFIED_EXPORTED':raise ValueError('RECORDED_TEXTURE_NOT_EXPORTED')
            sampling=source['sampling'];transport=source_texture_transport(source)
            sha=transport['sha256'];path=transport['path']
            texture=copy(path,sha,Path(path).suffix)
            texture.update(id='recorded.texture.'+sha[:20],parameter=request['parameter'],object=request['object'],
                width=source['width'],height=source['height'],color_space=sampling['color_space'],
                wrap=sampling['address_u'],wrap_u=sampling['address_u'],wrap_v=sampling['address_v'],source_transport=transport,
                sample_channels=transport.get('sample_channels','IDENTITY'))
            textures.append(texture)
        curve_rows=resolve_material_curve_rows(kernel,texture_sources)
        if any(r['reason_code'] is not None for r in curve_rows):raise ValueError('RECORDED_CURVE_ATLAS_ROW_UNRESOLVED')
        program_inputs=row['material']['programs'] if repaired_programs is None else select_current_source_programs(kernel,row['material'],repaired_programs)
        programs={key:copy(value['path'],value['sha256'],'.filamat') for key,value in program_inputs.items()}
        if repaired_programs is not None:
            # Retain source/binary pairs for the existing material audit, with
            # no shader compile and no duplicate textures/mesh trees.
            directory=output/'source_depth_policy';directory.mkdir(exist_ok=True)
            for value in program_inputs.values():
                source=Path(value['source_path']);source_sha=value['source_sha256']
                shutil.copyfile(source,directory/(source_sha+'.mat'))
                shutil.copyfile(value['path'],directory/(source_sha+'.filamat'))
        rows.append(dict(schema='solum.vfx-imported-layer-execution-proof/v1',diagnostic_only=True,
            ready_for_capture=False,consumer=consumer,source_owner=row['native_owner'],
            layer_id=re.sub(r'[^A-Za-z0-9_.-]','_',
                (bundle['instance_id']+'.' if 'instance_id' in bundle else '')+bundle['source']['asset_path']+'.'+row['cache_emitter']),
            recorded_emitter=row['source_emitter']+'.EmitterUpdateScript',source_local_space=row['local_space'],
            particle_peak=max(1,row['particle_peak']),source_facing_mode=row['source_facing_mode'],
            source_renderer_material=row['source_renderer_material'],mesh=m,textures=textures,
            source_uniforms={r['parameter']:r['uniform_value'] for r in curve_rows},
            source_material_contract=kernel['material_contract'],
            program=programs['color'],distortion_program=programs.get('accumulation'),
            requires_scene_depth='accumulation' in programs or bool(set(kernel['required_inputs'])&{'linearSceneDepthCm','linearFragmentDepthCm'})))
        rows[-1]['source_renderer_order']=source_renderer_order_profile(props,ribbon=consumer=='RIBBON')
        if consumer=='RIBBON':
            rows[-1]['source_ribbon_profile']=row['source_ribbon_profile']
        if repaired_programs is not None:
            rows[-1]['source_program_provenance']={kind:dict(path=value['path'],sha256=value['sha256'],
                source_path=value['source_path'],source_sha256=value['source_sha256'],
                repair_receipt=value.get('repair_receipt'),repair_receipt_sha256=value.get('repair_receipt_sha256'))
                for kind,value in program_inputs.items()}
        if current_inputs is not None:rows[-1]['source_current_inputs']=current_inputs
        if consumer=='SPRITE':
            rows[-1]['source_sprite_profile']=row['source_sprite_profile']
            rows[-1]['sub_uv_grid']=row['source_sprite_profile']['grid']
            rows[-1]['sub_uv_grid_status']='SOURCE_NATIVE_RENDERER_PROPERTIES'
        if 'source_subimage_contract' in row:
            rows[-1]['source_subimage_contract']=row['source_subimage_contract']
            rows[-1]['requires_source_subuv_transport']=bool(set(kernel['required_inputs'])&{'particleSubUv0','particleSubUv1'})
    # UNiagaraSystem::ComputeRenderersDrawOrder orders enabled renderers by
    # signed SortOrderHint. Recipe iteration becomes native span/blendOrder
    # in the SAME component presenter. Equal-hint stability is not certified.
    rows.sort(key=lambda row:row['source_renderer_order']['sort_order_hint'])
    for rank,row in enumerate(rows):row['source_renderer_order']['draw_rank']=rank
    root=dict(schema='solum.vfx-imported-layer-execution-bundle/v1',diagnostic_only=True,
        ready_for_capture=False,layers=rows,recorded_source=dict(source=bundle['source'],
            packet=packet,cache_to_source=bundle['packet']['cache_to_source'],
            canonical_frame_sha256=bundle['packet']['canonical_frame_sha256']),
        component_tracks=bundle['component_tracks'])
    # Conservative camera framing from the actual finite packet and mesh bounds.
    by_cache={r['cache_emitter']:r for r in bundle['rows']}
    root['recorded_source']['bounds']=recorded_mesh_bounds(packet_path,by_cache)
    capture_path=recorded_bundle_capture_path(bundle)
    capture=json.loads(Path(capture_path).read_text())
    if digest_file(Path(capture_path))!=bundle['provenance'][capture_path]:raise ValueError('RECORDED_CAMERA_SOURCE_CHANGED')
    if 'scenario' in capture:root['recorded_source']['camera_view']=capture['scenario']['view']
    else:root['recorded_source']['camera']=capture['camera']
    if any(r['distortion_program'] for r in rows):
        if not matc:raise ValueError('RECORDED_DISTORTION_RESOLVE_MATC_REQUIRED')
        source_path=output/'source_distortion_resolve.mat';binary_path=output/'source_distortion_resolve.filamat'
        source_path.write_text(filament_distortion_resolve_source())
        result=subprocess.run([str(matc),'-p','mobile','-a','all','-S','-o',str(binary_path),str(source_path)],capture_output=True,text=True,timeout=120)
        if result.returncode:raise ValueError('RECORDED_RESOLVE_COMPILE_REJECTED:'+result.stderr[-2048:])
        root['distortion_resolve']=copy(binary_path,digest_file(binary_path),'.filamat')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+\.json',binding_filename):raise ValueError('RECORDED_BINDING_FILE_NAME_INVALID')
    (assets/binding_filename).write_text(json.dumps(root,indent=2)+'\n')
    return root


def stage_catalog_render_assets(join_path,packet_root,output,matc,resource_inputs,repaired_program_roots=()):
    """One command/shared asset tree, durable per-root result; no visual claims."""
    join_path=Path(join_path);join=json.loads(join_path.read_text());output=Path(output);output.mkdir(parents=True,exist_ok=True)
    if join['schema']!='solum.recorded-catalog-bundle-join/v1':raise ValueError('CATALOG_BUNDLE_SCHEMA_REQUIRED')
    repaired=index_repaired_source_programs(repaired_program_roots);rows=[];failures=[]
    result=dict(schema='solum.recorded-catalog-staging/v1',source_join=str(join_path),source_join_sha256=digest_file(join_path),
        rows=rows,failures=failures,ready_for_capture=False,visual_parity='NOT_TESTED')
    def save():
        result['staged']=sum(row['status']=='STAGED_NOT_EXECUTED' for row in rows)
        result['rejected']=sum(row['status']=='STAGING_REJECTED' for row in rows)
        result['deferred']=sum(row['status']=='SOURCE_JOIN_DEFERRED' for row in rows)
        (output/'catalog_staging_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    for source in join['roots']:
        row=dict(asset=source['asset'],folder=source['folder'],status='SOURCE_JOIN_DEFERRED',source_join_status=source['status'])
        rows.append(row)
        if source['status']!='RESOURCES_JOINED_NOT_ADMITTED':save();continue
        try:
            folder=source['folder']
            if not re.fullmatch('[0-9a-f]{32}',folder):raise ValueError('CATALOG_STAGING_FOLDER_INVALID')
            name=folder+'.binding.json';packet=Path(packet_root)/(folder+'.svrp')
            binding=stage_render_assets(source['bundle'],packet,output,matc,resource_inputs,name,repaired)
            path=output/'assets/env/p63/vfx/imported_layer'/name
            row.update(status='STAGED_NOT_EXECUTED',binding_file=name,binding_sha256=digest_file(path),
                bundle=source['bundle'],bundle_sha256=digest_file(Path(source['bundle'])),
                packet_sha256=binding['recorded_source']['packet']['sha256'],layers=len(binding['layers']))
        except (OSError,ValueError,KeyError,TypeError,UEAssetError,subprocess.TimeoutExpired) as error:
            row['status']='STAGING_REJECTED'
            failure=dict(OWNER=source['asset'],REASON_CODE='CATALOG_STAGING_REJECTED',INPUT_STATE=source.get('bundle'),
                EXPECTED='Exact current source programs/resources in existing presenter',ACTUAL=str(error),
                ACTION_TAKEN='NO_ROOT_ADMISSION_CONTINUE_SIBLINGS')
            row['error']=failure;failures.append(failure)
        save()
    return result


def restage_owner_renderer_order(join_path,output):
    """Update only JSON policies in an existing verified recorded asset stage.

    Reuses all meshes/textures/material binaries. Diagnoses all independent
    source consumers before publication; no partial runnable stage on failure.
    """
    join=json.loads(Path(join_path).read_bytes())
    root=Path(output)/'assets/env/p63/vfx/imported_layer';pending=[];failures=[];examined=0
    if join.get('status')!='RESOURCES_JOINED_NOT_ADMITTED' or join.get('failures'):
        raise ValueError('RENDERER_POLICY_JOIN_NOT_READY')
    for component in join['components']:
        binding=root/(component['instance_id']+'.binding.json')
        try:
            bundle=json.loads(Path(component['bundle']).read_bytes());original=binding.read_bytes();current=json.loads(original)
            if current['recorded_source']['canonical_frame_sha256']!=bundle['packet']['canonical_frame_sha256']:
                raise ValueError('RENDERER_POLICY_SOURCE_CLOCK_CHANGED')
            source={row['native_owner']:row for row in bundle['rows']}
            if len(source)!=len(bundle['rows']) or len(current['layers'])!=len(source):
                raise ValueError('RENDERER_POLICY_CONSUMER_JOIN_NOT_UNIQUE')
            for row in current['layers']:
                examined+=1
                try:
                    native=source[row['source_owner']]
                    props={p['name']:p['value_ue_text'] for p in native['source_renderer_properties']['properties']}
                    row['source_renderer_order']=source_renderer_order_profile(props)
                except (ValueError,KeyError,TypeError) as error:
                    failures.append(dict(OWNER=row.get('source_owner'),REASON_CODE='SOURCE_RENDERER_POLICY_REJECTED',
                        INPUT_STATE=component['instance_id'],EXPECTED='Exact saved source renderer binding',ACTUAL=str(error),
                        ACTION_TAKEN='DO_NOT_PUBLISH_ANY_CHANGED_POLICY_CONTINUE_SIBLINGS'))
            if all('source_renderer_order' in row for row in current['layers']):
                current['layers'].sort(key=lambda row:row['source_renderer_order']['sort_order_hint'])
                for rank,row in enumerate(current['layers']):row['source_renderer_order']['draw_rank']=rank
            pending.append((binding,original,current))
        except (OSError,ValueError,KeyError,TypeError) as error:
            failures.append(dict(OWNER=component['instance_id'],REASON_CODE='SOURCE_RENDERER_POLICY_INPUT_REJECTED',
                INPUT_STATE=str(binding),EXPECTED='Same current recorded stage/source bundle',ACTUAL=str(error),
                ACTION_TAKEN='PRESERVE_STAGE_CONTINUE_INDEPENDENT_COMPONENTS'))
    if not failures:
        for path,original,current in pending:
            if path.read_bytes()!=original:raise ValueError('RENDERER_POLICY_CONCURRENT_STAGE_CHANGE')
        for path,original,current in pending:
            temp=path.with_suffix('.json.policy.tmp');temp.write_text(json.dumps(current,indent=2)+'\n');temp.replace(path)
    return dict(schema='solum.source-renderer-policy-restage/v1',examined=examined,components=len(pending),
        status='STAGED_NOT_PHYSICALLY_PROVEN' if not failures else 'REJECTED',failures=failures,
        source_join_sha256=digest_file(Path(join_path)),
        binding_sha256={str(path):digest_file(path) for path,_,_ in pending},
        native_execution=False,scene_parity=False)


def stage_owner_render_assets(join_path,packet_manifest_path,output,matc,resource_inputs):
    """One shared catalog, independent immutable bindings for every instance.
    Admission is atomic over the complete owner. No partial-final fallback.
    """
    join=json.loads(Path(join_path).read_text());manifest=json.loads(Path(packet_manifest_path).read_text())
    if join['failures'] or len(join['components'])!=len(manifest['components']):
        raise ValueError('RECORDED_FULL_OWNER_JOIN_REQUIRED')
    packets={r['instance_id']:r for r in manifest['components']};rows=[]
    if len(packets)!=len(manifest['components']):raise ValueError('RECORDED_FULL_OWNER_INSTANCE_DUPLICATE')
    for r in join['components']:
        identity=r['instance_id']
        if identity not in packets:raise ValueError('RECORDED_FULL_OWNER_INSTANCE_MISMATCH')
        filename=identity+'.binding.json'
        root=stage_render_assets(r['bundle'],packets[identity]['packet'],output,matc,resource_inputs,filename)
        rows.append(dict(instance_id=identity,binding_asset='env/p63/vfx/imported_layer/'+filename,
            layer_count=len(root['layers'])))
    result=dict(schema='solum.vfx-imported-layer-owner/v1',owner_instances=rows,
        source_capture_sha256=manifest['capture_sha256'],source_packet_manifest_sha256=digest_file(Path(packet_manifest_path)),
        physical_execution=False,visual_parity='NOT_TESTED')
    (Path(output)/'assets/env/p63/vfx/imported_layer/binding.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def recorded_bundle(metadata_path, namespace_path, packet_receipt_path, reconciliation_path,
                    binding_path, renderer_path, material_receipt_path, mesh_directory, frames_path, output):
    """Join captured handles to existing source resources, collect all independent failures.

    Keeps component tracks explicit. Inactive camera behavior is not silently accepted.
    Original resources stay in place; this receipt does not publish a runnable scene.
    """
    def load(path):return json.loads(Path(path).read_text())
    metadata=load(metadata_path);namespace=load(namespace_path)['plan']['emitters']
    packet=load(packet_receipt_path);prepared=load(material_receipt_path)
    if packet['system']!=metadata['system'] or prepared['status']!='PREPARED_NOT_EXECUTED':
        raise ValueError('RECORDED_BUNDLE_SOURCE_OR_MATERIAL_NOT_PREPARED')
    packet_path=Path(str(packet_receipt_path).removesuffix('.json'))
    if digest_file(packet_path)!=packet['packet_sha256']:
        raise ValueError('RECORDED_PACKET_HASH_MISMATCH')
    if digest_file(Path(namespace_path))!=packet['namespace_binding_sha256']:
        raise ValueError('RECORDED_PACKET_NAMESPACE_HASH_MISMATCH')
    contracts={r['renderer']:r['source_renderer_material'] for r in
        load(reconciliation_path)['current_material_dataset_bundle']['rows'] if r['effect']==metadata['system']}
    bindings={r['owner']:r for r in load(binding_path)['bindings']}
    renderers={r['owner']:r for r in load(renderer_path)['renderers']}
    materials={}
    for row in prepared['rows']:
        material=load(row['source_identity'])
        main=[e['object'] for e in material.get('roots',[]) if e.get('class') in ('Material','MaterialInstanceConstant')]
        if not main:
            main=[e['object'] for e in material.get('material_instances',[]) if e.get('class') in ('Material','MaterialInstanceConstant')]
        if len(main)!=1:raise ValueError('RECORDED_MATERIAL_OBJECT_IDENTITY_UNAVAILABLE:'+row['source_identity'])
        if main[0] in materials:raise ValueError('RECORDED_MATERIAL_OBJECT_DUPLICATE')
        materials[main[0]]=row
    meshes={}
    for path in Path(mesh_directory).glob('*.mesh.json'):
        m=load(path);identity=mesh_identity(m)
        if identity in meshes:raise ValueError('RECORDED_MESH_DUPLICATE')
        payload=path.with_name(path.name.removesuffix('.mesh.json')+'.svxm3')
        counts=verify_mesh(payload.read_bytes(),m)
        meshes[identity]=dict(path=str(payload),sha256=digest_file(payload),vertex_count=counts[0],index_count=counts[1],metadata=str(path))
    rows=[];components=[];failures=[]
    for emitter in metadata['emitters']:
        cache=emitter['cache_emitter_name']
        try:
            source=packet['cache_to_source'][cache].removesuffix('.EmitterUpdateScript')
            ns=namespace[source]
            if ns['handle_id'].replace('-','').lower()!=emitter['emitter_handle'].replace('-','').lower() or ns['unique_emitter_name']!=cache:
                raise ValueError('CAPTURE_SOURCE_HANDLE_IDENTITY_MISMATCH')
            for renderer in emitter['renderers']:
                native=renderer['owner'];suffix=native.rsplit('.',1)[1];owner=source+'.'+suffix
                if renderer['class'].endswith('NiagaraComponentRendererProperties'):
                    components.append(dict(owner=owner,native_owner=native,cache_emitter=cache,
                        properties=renderer['properties'],execution='UNASSESSED_COMPONENT_CONTEXT'))
                    continue
                if not renderer['class'].endswith('NiagaraMeshRendererProperties'):
                    raise ValueError('RECORDED_RENDERER_CONSUMER_UNSUPPORTED')
                old=bindings[owner];plan=renderers[owner];contract=contracts[native]
                if contract['source_renderer']!=native or contract['source_emitter']!=native.rsplit('.',1)[0]:
                    raise ValueError('CURRENT_MATERIAL_SOURCE_OWNER_MISMATCH')
                mat=materials[old['material']];mesh=meshes[plan['mesh']]
                for program in mat['programs'].values():
                    if digest_file(Path(program['path']))!=program['sha256']:raise ValueError('PREPARED_PROGRAM_HASH_MISMATCH')
                for texture in old['textures']:
                    if digest_file(Path(texture['path']))!=texture['sha256']:raise ValueError('TEXTURE_SOURCE_HASH_MISMATCH')
                properties={p['name']:p['value_ue_text'] for p in renderer['properties']['properties']}
                rows.append(dict(source_owner=owner,native_owner=native,source_emitter=source,
                    cache_emitter=cache,local_space=emitter['local_space'],consumer='MESH',
                    source_facing_mode=properties.get('FacingMode','UNAVAILABLE'),
                    source_renderer_material=contract,material=mat,mesh=mesh,textures=old['textures'],
                    source_renderer_properties=renderer['properties'],physical_execution=False))
        except (ValueError,KeyError,TypeError,OSError) as error:
            failures.append(dict(OWNER=cache,REASON_CODE='RECORDED_RESOURCE_JOIN_REJECTED',INPUT_STATE=dict(handle=emitter['emitter_handle']),
                EXPECTED='Exact handle/source renderer/material/mesh/texture join',ACTUAL=str(error),
                ACTION_TAKEN='QUARANTINE_BUNDLE_CONTINUE_SIBLINGS'))
    by_cache={row['cache_emitter']:row for row in rows}
    peaks={name:0 for name in by_cache};maximum_vertices=maximum_indices=0
    with gzip.open(frames_path,'rt') as stream:
        for line in stream:
            frame=json.loads(line)
            if not frame.get('cache_frame_accepted',True):continue
            vertices=indices=0
            for sample in frame['emitters']:
                name=sample['emitter_name']
                if name not in by_cache:continue
                count=sample['instances'];peaks[name]=max(peaks[name],count)
                vertices+=count*by_cache[name]['mesh']['vertex_count']
                indices+=count*by_cache[name]['mesh']['index_count']
            maximum_vertices=max(maximum_vertices,vertices);maximum_indices=max(maximum_indices,indices)
    for row in rows:row['particle_peak']=peaks[row['cache_emitter']]
    max_budget_vertices=sum(row['particle_peak']*row['mesh']['vertex_count'] for row in rows)
    max_budget_indices=sum(row['particle_peak']*row['mesh']['index_count'] for row in rows)
    receipt=dict(schema='solum.recorded-source-render-bundle-preparation/v1',
        status='RESOURCES_JOINED_NOT_ADMITTED' if not failures else 'REJECTED',
        source=metadata['original_input'],packet=packet,rows=rows,component_tracks=components,failures=failures,
        provenance={str(path):digest_file(Path(path)) for path in
            (metadata_path,namespace_path,packet_receipt_path,reconciliation_path,binding_path,
             renderer_path,material_receipt_path,frames_path)},
        geometry=dict(actual_peak_vertices=maximum_vertices,actual_peak_indices=maximum_indices,
            conservative_vertices=max_budget_vertices,conservative_indices=max_budget_indices,
            conservative_indexed_ring_bytes=3*(max_budget_vertices*39*4+max_budget_indices*4),
            current_vertex_cap=98304,current_component_upload_cap=32*1024*1024),
        scene_admitted=False,visual_parity='UNVERIFIED')
    Path(output).write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def capture_component_surface_scope(properties,capture):
    """Source no-surface proof ONLY for the retained separate SceneCapture.
    This is not a general CameraShake runtime implementation or a skip in a
    gameplay camera. Keep the original renderer row+proof in every bundle.
    """
    if properties.get('ComponentType')!="/Script/CoreUObject.Class'/Script/Engine.CameraShakeSourceComponent'":
        raise ValueError('SOURCE_COMPONENT_CAPTURE_CONTEXT_PROOF_REQUIRED')
    if (capture.get('context')!='SOURCE_BLUEPRINT_BEGINPLAY_SHARED_WORLD_FIXTURE_NOT_AUTHOR_GAMEPLAY'
            or capture.get('scenario',{}).get('view',{}).get('authority')!='EXPLICIT_CAPTURE_FIXTURE_NOT_SOURCE_CAMERA'):
        raise ValueError('SOURCE_COMPONENT_SEPARATE_CAPTURE_CONTEXT_REQUIRED')
    # Validate the exact submitted capture body, not today's mutable script.
    runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
    submitted=runtime/'ue_runtime_owner_job.py'
    source=runtime/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    files={source/'Engine/Source/Runtime/Engine/Private/Camera/CameraShakeSourceComponent.cpp':
               'd059bbcbddc499e7f05be8d5fdf31c497d62918a4283b8e024ba58ea2f85e190'}
    # SceneComponent source confirms bVisualizeComponents cannot create an
    # editor billboard in the exact GameWorld captured by the original job.
    scene=source/'Engine/Source/Runtime/Engine/Private/Components/SceneComponent.cpp'
    if not scene.is_file() or '!GetWorld()->IsGameWorld()' not in scene.read_text():
        raise ValueError('SOURCE_COMPONENT_GAME_WORLD_BILLBOARD_EVIDENCE_REQUIRED')
    if not submitted.is_file() or digest_file(submitted)!='37d80182b1d0c612c59bd6ae1dc0dc4044a4f284bbba0cca727f60e838a06e93':
        raise ValueError('SOURCE_COMPONENT_CAPTURE_PROVENANCE_REQUIRED')
    for path,sha in files.items():
        if not path.is_file() or digest_file(path)!=sha:raise ValueError('SOURCE_COMPONENT_UE_EVIDENCE_CHANGED')
    files[scene]=digest_file(scene)
    return dict(status='NO_SURFACE_CONTRIBUTION_SEPARATE_SCENE_CAPTURE_ONLY',
        component_type=properties['ComponentType'],capture_view=capture['scenario']['view'],
        evidence={str(p):sha for p,sha in files.items()},capture_cpp_job_sha256=digest_file(submitted),
        source_functions=['UCameraShakeSourceComponent::StartCameraShake:PlayerCameraManager only',
                          'USceneComponent::CreateSpriteComponent:!IsGameWorld',
                          'OWNER_CPP:separate ASceneCapture2D/SCS_FinalColorLDR'],
        gameplay_camera_consumer='UNASSESSED_NOT_IMPLEMENTED',physical_surface_draws=0)


def join_recorded_renderer_resource(original,packet,settings,sprite_settings_path,provenance):
    """Same exact resource closure for Blueprint instances and standalone roots."""
    owner=original['source_renderer'];kind=original['renderer_class'].rsplit('.',1)[-1]
    if kind=='NiagaraLightRendererProperties':
        if original['source_materials'] or original['source_meshes']:
            raise ValueError('SOURCE_LIGHT_UNEXPECTED_MATERIAL_OR_MESH_SLOT')
        cache=original['cache_emitter'];source=packet['cache_to_source'].get(cache)
        if not source or not source.endswith('.EmitterUpdateScript'):raise ValueError('SOURCE_RECORDED_EMITTER_JOIN_REQUIRED')
        return dict(source_owner=owner,native_owner=owner,cache_emitter=cache,
            source_emitter=source[:-len('.EmitterUpdateScript')],local_space=original['local_space'],
            consumer='LIGHT',source_light_profile=source_light_profile(original['source_properties']),
            source_renderer_properties=dict(properties=[dict(name=k,value_ue_text=v) for k,v in original['source_properties'].items()]),
            physical_execution=False)
    consumer={'NiagaraMeshRendererProperties':'MESH','NiagaraSpriteRendererProperties':'SPRITE',
              'NiagaraRibbonRendererProperties':'RIBBON'}.get(kind)
    if consumer is None:raise ValueError('SOURCE_RENDERER_CONSUMER_UNASSESSED')
    materials=original['source_materials']
    if len(materials)!=1:raise ValueError('SOURCE_SINGLE_MATERIAL_SLOT_REQUIRED')
    material=materials[0];candidates=original['prepared_program_candidates'].get(material,[])
    current=[r for r in candidates if r.get('source_subuv_transport')=='SOURCE_CELL_METADATA_MESH_SPRITE_V1']
    if current:candidates=current
    unique={r['kernel_sha256']:r for r in candidates}
    if len(unique)!=1:raise ValueError('SOURCE_EXACT_MATERIAL_PROGRAM_JOIN_REQUIRED')
    prepared=next(iter(unique.values()))
    kernels=[r for r in original['kernel_candidates'][material]
             if r['kernel_sha256']==prepared['kernel_sha256'] and r['status']=='LOWERED_HOST_ONLY' and not r['blockers']]
    if not kernels:raise ValueError('SOURCE_EXACT_LOWERED_KERNEL_JOIN_REQUIRED')
    candidate=kernels[0];kernel_path=Path(candidate['path'])
    kernel=next(k['kernel'] for k in json.loads(kernel_path.read_text())['kernels']
        if hashlib.sha256(json.dumps(k['kernel'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==candidate['kernel_sha256'])
    if set(kernel['required_inputs'])&{'particleSubUv0','particleSubUv1'} and not current:
        raise ValueError('SOURCE_SUBUV_ORIGINAL_PROGRAM_TRANSPORT_STALE')
    provenance[str(kernel_path)]=digest_file(kernel_path)
    mesh=None
    if consumer=='MESH':
        names=original['source_meshes']
        if len(names)!=1:raise ValueError('SOURCE_SINGLE_MESH_SELECTION_REQUIRED')
        meshes={r['sha256']:r for r in original['mesh_candidates'].get(names[0],[])}
        if len(meshes)!=1:raise ValueError('SOURCE_EXACT_BUILT_GEOMETRY_JOIN_REQUIRED')
        mesh=dict(next(iter(meshes.values())));metadata=json.loads(Path(mesh['metadata']).read_text())
        vertices,indices=verify_mesh(Path(mesh['path']).read_bytes(),metadata)
        mesh.update(vertex_count=vertices,index_count=indices)
    cache=original['cache_emitter'];source=packet['cache_to_source'].get(cache)
    if not source or not source.endswith('.EmitterUpdateScript'):raise ValueError('SOURCE_RECORDED_EMITTER_JOIN_REQUIRED')
    row=dict(source_owner=owner,native_owner=owner,source_emitter=source[:-len('.EmitterUpdateScript')],
        cache_emitter=cache,local_space=original['local_space'],consumer=consumer,
        source_facing_mode=original['source_properties'].get('FacingMode','Default'),
        source_renderer_material=original['material_binding'],
        source_renderer_properties=dict(properties=[dict(name=k,value_ue_text=v) for k,v in original['source_properties'].items()]),
        material=dict(prepared,kernel_path=str(kernel_path)),mesh=mesh,physical_execution=False)
    if consumer=='RIBBON':
        row['source_ribbon_profile']=source_ribbon_profile(original['source_properties'],kernel['required_inputs'])
    else:
        row['source_subimage_contract']=source_subimage_contract(original['source_properties'])
    if row['source_renderer_material'] is None:raise ValueError('SOURCE_MATERIAL_DATASET_BINDING_REQUIRED')
    if consumer=='SPRITE':
        profile=source_sprite_profile(original['source_properties'],original['local_space'])
        if profile['pixel_coverage_mode']!='Automatic' or settings is None:
            raise ValueError('SOURCE_SPRITE_EFFECTIVE_GLOBAL_PIXEL_CONFIG_REQUIRED')
        mode=settings['pixel_coverage_mode']
        if mode not in ('Enabled','Disabled'):raise ValueError('SOURCE_SPRITE_GLOBAL_ENUM_UNKNOWN')
        profile['pixel_coverage_enabled']=mode=='Enabled'
        profile['pixel_coverage_global_selection']=dict(value=mode,source_sha256=digest_file(Path(sprite_settings_path)))
        row['source_sprite_profile']=profile
    return row


def recorded_catalog_bundles(ledger_path,packet_root,output,sprite_settings_path=None):
    """All independent catalogue resource joins; no partial root admission."""
    ledger_path=Path(ledger_path);ledger=json.loads(ledger_path.read_text());packet_root=Path(packet_root)
    if ledger['schema']!='solum.recorded-catalog-resource-inventory/v1':raise ValueError('CATALOG_RESOURCE_SCHEMA_REQUIRED')
    settings=json.loads(Path(sprite_settings_path).read_text()) if sprite_settings_path else None
    if settings is not None and settings.get('schema')!='SOLUM_UE51_SPRITE_GLOBAL_SETTINGS_V1':
        raise ValueError('SOURCE_SPRITE_GLOBAL_SETTINGS_SCHEMA')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);results=[];failures=[]
    shared_provenance=dict(ledger['provenance']);shared_provenance[str(ledger_path)]=digest_file(ledger_path)
    if sprite_settings_path:shared_provenance[str(sprite_settings_path)]=digest_file(Path(sprite_settings_path))
    for path,sha in shared_provenance.items():
        if digest_file(Path(path))!=sha:raise ValueError('RECORDED_CATALOG_PROVENANCE_CHANGED:'+path)
    for asset in sorted({r['source_system'] for r in ledger['rows']}):
        originals=[r for r in ledger['rows'] if r['source_system']==asset];folder=originals[0]['instance_id']
        packet_path=packet_root/(folder+'.svrp');receipt_path=packet_path.with_suffix('.svrp.json')
        if not packet_path.is_file() or not receipt_path.is_file():
            results.append(dict(asset=asset,folder=folder,status='PENDING_RECORDED_PACKET'));continue
        rows=[];errors=[];provenance=dict(shared_provenance)
        try:
            packet=json.loads(receipt_path.read_text())
            if packet['system']!=asset or digest_file(packet_path)!=packet['packet_sha256']:
                raise ValueError('RECORDED_CATALOG_PACKET_IDENTITY_REQUIRED')
            capture_path=Path(packet['source_metadata']);capture=json.loads(capture_path.read_text())
            if capture['system']!=asset or digest_file(capture_path)!=packet['catalog_inputs']['metadata']:
                raise ValueError('RECORDED_CATALOG_NATIVE_HEADER_CHANGED')
            provenance.update({str(p):digest_file(p) for p in (packet_path,receipt_path,capture_path)})
            for original in originals:
                try:
                    if original['remaining_join_actions']:
                        raise ValueError('SOURCE_RESOURCE_CLOSURE_INCOMPLETE:'+','.join(original['remaining_join_actions']))
                    rows.append(join_recorded_renderer_resource(original,packet,settings,sprite_settings_path,provenance))
                except (ValueError,KeyError,TypeError,OSError,UEAssetError) as error:
                    errors.append(dict(OWNER=original['source_renderer'],REASON_CODE='RECORDED_CATALOG_RESOURCE_JOIN_REJECTED',
                        INPUT_STATE=original['renderer_class'],EXPECTED='Complete exact source resource and consumer closure',
                        ACTUAL=str(error),ACTION_TAKEN='BLOCK_ROOT_CONTINUE_SIBLING_RENDERERS_AND_ROOTS'))
            # Same bounded packet reader already used for owner timing; no big
            # JSON trace reload or second particle-state allocation.
            tracks={r['emitter']:r for r in audit_recorded_temporal_tracks(packet_path)}
            for row in rows:row['particle_peak']=tracks[row['cache_emitter']]['peak_particles']
            bundle=dict(schema='solum.recorded-source-render-bundle-preparation/v1',
                status='REJECTED' if errors else 'RESOURCES_JOINED_NOT_ADMITTED',
                source=capture['original_input'],source_capture=str(capture_path),packet=packet,rows=rows,component_tracks=[],failures=errors,
                provenance=provenance,scene_admitted=False,visual_parity='NOT_TESTED',
                capture_context=capture['context'],author_blueprint_inputs='NOT_CAPTURED')
            path=output/(folder+'.bundle.json');path.write_text(json.dumps(bundle,indent=2)+'\n')
            results.append(dict(asset=asset,folder=folder,status=bundle['status'],bundle=str(path),rows=len(rows),failed_renderers=len(errors)))
            failures.extend(errors)
        except (ValueError,KeyError,TypeError,OSError,UEAssetError) as error:
            failure=dict(OWNER=asset,REASON_CODE='RECORDED_CATALOG_BUNDLE_REJECTED',INPUT_STATE=str(packet_path),
                EXPECTED='Exact recorded source metadata, packet and closure',ACTUAL=str(error),
                ACTION_TAKEN='QUARANTINE_ROOT_CONTINUE_INDEPENDENT_ROOTS')
            failures.append(failure);results.append(dict(asset=asset,folder=folder,status='REJECTED',error=failure))
    result=dict(schema='solum.recorded-catalog-bundle-join/v1',roots=results,failures=failures,
        joined=sum(r['status']=='RESOURCES_JOINED_NOT_ADMITTED' for r in results),
        rejected=sum(r['status']=='REJECTED' for r in results),pending=sum(r['status']=='PENDING_RECORDED_PACKET' for r in results),
        visual_parity='NOT_TESTED')
    (output/'catalog_bundle_join.json').write_text(json.dumps(result,indent=2)+'\n');return result


def recorded_owner_bundles(ledger_path,packet_manifest_path,output,sprite_settings_path=None):
    """Cold batch join of ALL captured owner consumers from retained evidence.
    No particle re-extraction or names/presets. Independent rejects are durable;
    none are discarded to produce a misleading half-owner READY bundle.
    """
    ledger_path=Path(ledger_path);manifest_path=Path(packet_manifest_path)
    ledger=json.loads(ledger_path.read_text());manifest=json.loads(manifest_path.read_text())
    provenance=dict(ledger['provenance']);provenance.update({str(ledger_path):digest_file(ledger_path),str(manifest_path):digest_file(manifest_path)})
    capture_path=Path(next(p for p in provenance if p.endswith('/capture.json')))
    capture=json.loads(capture_path.read_text())
    if manifest['capture_sha256']!=digest_file(capture_path) or capture['owner_gate']['issues']:
        raise ValueError('RECORDED_OWNER_CAPTURE_IDENTITY_REQUIRED')
    for path,sha in provenance.items():
        if digest_file(Path(path))!=sha:raise ValueError('RECORDED_OWNER_PROVENANCE_CHANGED:'+path)
    actor_source=capture['scenario']['source'];actor_path=Path(actor_source['path'])
    if digest_file(actor_path)!=actor_source['sha256']:raise ValueError('RECORDED_OWNER_SOURCE_CHANGED')
    content_root=actor_path.parents[len(Path(actor_source['package'].removeprefix('/Game/')).parts)-1]
    settings=json.loads(Path(sprite_settings_path).read_text()) if sprite_settings_path else None
    if settings is not None:
        if settings.get('schema')!='SOLUM_UE51_SPRITE_GLOBAL_SETTINGS_V1':raise ValueError('SOURCE_SPRITE_GLOBAL_SETTINGS_SCHEMA')
        provenance[str(sprite_settings_path)]=digest_file(Path(sprite_settings_path))
    output=Path(output);output.mkdir(parents=True,exist_ok=True);all_failures=[];bundles=[]
    for instance in manifest['components']:
        identity=instance['instance_id'];packet_path=Path(instance['packet'])
        receipt_path=packet_path.with_suffix('.svrp.json');packet=json.loads(receipt_path.read_text())
        if packet['instance_id']!=identity or digest_file(packet_path)!=instance['packet_sha256']:
            raise ValueError('RECORDED_OWNER_PACKET_IDENTITY_MISMATCH')
        rows=[];components=[];failures=[]
        for original in (r for r in ledger['rows'] if r['instance_id']==identity):
            owner=original['source_renderer'];kind=original['renderer_class'].rsplit('.',1)[-1]
            try:
                if kind=='NiagaraComponentRendererProperties':
                    scope=capture_component_surface_scope(original['source_properties'],capture)
                    components.append(dict(original,capture_surface_scope=scope))
                    provenance.update(scope['evidence'])
                    continue
                rows.append(join_recorded_renderer_resource(original,packet,settings,sprite_settings_path,provenance))
            except (ValueError,KeyError,TypeError,OSError) as error:
                failures.append(dict(OWNER=owner,INSTANCE=identity,REASON_CODE='RECORDED_OWNER_RESOURCE_JOIN_REJECTED',
                    INPUT_STATE=kind,EXPECTED='Exact source resource,binding and consumer closure',ACTUAL=str(error),
                    ACTION_TAKEN='BLOCK_FULL_OWNER_READY_CONTINUE_INDEPENDENT_CONSUMERS'))
        peaks={r['cache_emitter']:0 for r in rows}
        frames_path=capture_path.parent/'components'/identity/'frames.jsonl.gz'
        trace_digest=hashlib.sha256();trace_bytes=0;trace_steps=0
        with gzip.open(frames_path,'rb') as stream:
            for line in stream:
                trace_digest.update(line);trace_bytes+=len(line);trace_steps+=1
                if trace_bytes>256*1024*1024:raise ValueError('RECORDED_OWNER_TRACE_MEMORY_BOUND')
                frame=json.loads(line)
                for emitter in frame.get('emitters',[]):
                    if emitter['emitter_name'] in peaks:peaks[emitter['emitter_name']]=max(peaks[emitter['emitter_name']],emitter['instances'])
        if trace_digest.hexdigest()!=packet['source_trace_sha256'] or trace_steps!=manifest['shared_steps']:
            raise ValueError('RECORDED_OWNER_TRACE_CHANGED')
        provenance[str(frames_path)]=digest_file(frames_path)
        for row in rows:row['particle_peak']=peaks[row['cache_emitter']]
        asset_path=content_root/(instance['asset'].split('.')[0].removeprefix('/Game/')+'.uasset')
        from ueassettool.package import UnrealPackage
        with UnrealPackage(asset_path,hash_export_payloads=False) as package:
            saved=package.summary.saved_by_engine_version
            if saved is None:raise ValueError('SOURCE_ASSET_SAVED_ENGINE_VERSION_REQUIRED')
            saved_engine=saved.display
        source=dict(asset_path=instance['asset'],source_sha256=digest_file(asset_path),
            saved_engine=saved_engine,runtime_engine=capture['engine_version'])
        bundle=dict(schema='solum.recorded-source-render-bundle-preparation/v1',
            status='RESOURCES_JOINED_NOT_ADMITTED' if not failures else 'REJECTED',source=source,packet=packet,
            rows=rows,component_tracks=components,failures=failures,provenance=dict(provenance),
            instance_id=identity,scene_admitted=False,visual_parity='NOT_TESTED')
        path=output/(identity+'.bundle.json');path.write_text(json.dumps(bundle,indent=2)+'\n')
        bundles.append(dict(instance_id=identity,bundle=str(path),rows=len(rows),failures=len(failures)))
        all_failures.extend(failures)
        result=dict(schema='solum.recorded-owner-bundle-join/v1',status='REJECTED' if all_failures else 'RESOURCES_JOINED_NOT_ADMITTED',
            components=bundles,failures=all_failures,provenance=provenance,physical_execution=False,visual_parity='NOT_TESTED')
        (output/'owner_bundle_join.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def prepare(kernels_path, output, matc, depth_contract, source_identities=None):
    raw=Path(kernels_path).read_bytes()
    document=json.loads(raw)
    selected=set(source_identities or ())
    available={r.get('instance') or r.get('material') for r in document['kernels']}
    if selected-available:raise ValueError('RECORDED_MATERIAL_SELECTION_NOT_IN_SOURCE_KERNELS')
    records=[r for r in document['kernels'] if not selected or (r.get('instance') or r.get('material')) in selected]
    rows=[]; failures=[]
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    for index,record in enumerate(records):
        identity=record.get('instance') or record.get('material')
        try:
            if not isinstance(identity,str) or not identity:
                raise ValueError('MATERIAL_SOURCE_IDENTITY_MISSING')
            kernel=record['kernel'];contract=kernel['material_contract']
            kw=dict(scene_depth_contract=depth_contract,
                material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
                source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
            if set(kernel.get('required_inputs',[])) & SOURCE_CURRENT_INSTANCE_INPUTS:
                kw['source_current_instance_contract']=SOURCE_CURRENT_INSTANCE_CONTRACT
            if 'Refraction' in kernel['outputs']:
                pair=filament_distortion_material_pair(kernel,**kw)
                shaders={'color':pair['color_shader'],'accumulation':pair['accumulation_shader']}
                owners=pair['output_owners']
            else:
                shaders={'color':filament_source(kernel,blend=contract['blend'],
                    shading=contract['shading'],two_sided=contract.get('two_sided'),
                    mask_threshold=contract.get('mask_threshold') if contract['blend']=='masked' else None,
                    **kw)}
                owners={key:('SOURCE_INACTIVE_NON_MASKED_OUTPUT'
                    if key=='OpacityMask' and contract['blend'] in ('transparent','add')
                    else 'SOURCE_MATERIAL_COLOR') for key in kernel['outputs']}
            programs={}
            for stage,source in shaders.items():
                stem=output/(str(index)+'_'+stage)
                source_path=stem.with_suffix('.mat');binary=stem.with_suffix('.filamat')
                source_path.write_text(source)
                result=subprocess.run([str(matc),'-p','mobile','-a','all','-S','-o',str(binary),str(source_path)],
                    capture_output=True,text=True,timeout=120)
                if result.returncode!=0:
                    raise ValueError('MATC_REJECTED:'+stage+':'+result.stderr[-2048:])
                payload=binary.read_bytes()
                programs[stage]=dict(path=str(binary),sha256=hashlib.sha256(payload).hexdigest(),
                    source_sha256=hashlib.sha256(source.encode()).hexdigest(),bytes=len(payload))
            rows.append(dict(source_identity=identity,programs=programs,output_owners=owners,
                stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
                source_subuv_transport='SOURCE_CELL_METADATA_MESH_SPRITE_V1' if set(kernel.get('required_inputs',[]))&{'particleSubUv0','particleSubUv1'} else 'NOT_USED',
                kernel_sha256=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
        except (UEAssetError,ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as error:
            failures.append(dict(OWNER=identity or str(index),REASON_CODE='RECORDED_MATERIAL_PREPARATION_REJECTED',
                INPUT_STATE=dict(kernel_index=index),EXPECTED='All original selected outputs and current source stream',
                ACTUAL=str(error),ACTION_TAKEN='QUARANTINE_BUNDLE_CONTINUE_SIBLINGS'))
    receipt=dict(schema='solum.recorded-source-material-preparation/v1',
        status='PREPARED_NOT_EXECUTED' if not failures else 'REJECTED',
        input_sha256=hashlib.sha256(raw).hexdigest(),depth_contract=depth_contract,
        rows=rows,failures=failures,expected_materials=len(records),source_selection=sorted(selected),
        scene_admitted=False,physical_execution=False,visual_parity='UNVERIFIED')
    (output/'material_preparation.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def audit_recorded_catalog(index_path, capture_roots, packet_root, owner_ledger=None,source_components=None):
    """Bounded all-root local readiness; never infer execution from a recording.

    Small existing metadata only. No decompression of particle traces, cloud
    requests, simulation or generated per-effect folders. Every independent
    missing boundary is retained and grouped into a shared actionable bundle.
    Owner-component coverage is explicitly a fixture, not standalone parity.
    """
    index_path=Path(index_path)
    index=json.loads(index_path.read_text())
    roots=index['roots']
    rows=[];bundles={};packet_by_system={};fixture_by_system={};packet_errors=[]
    def issue(row, code, classification, expected, actual, action):
        receipt=dict(OWNER='RecordedCatalog',REASON_CODE=code,
            INPUT_STATE=row['asset'],EXPECTED=expected,ACTUAL=actual,
            ACTION_TAKEN=action,classification=classification)
        row['issues'].append(receipt)
        bundles.setdefault(code,dict(reason=code,classification=classification,
            assets=[],next_action=action))['assets'].append(row['asset'])
    def load_candidate(path,row):
        try:
            if path.stat().st_size>16*1024*1024:
                raise ValueError('METADATA_SIZE_BOUND')
            # The retained Editor export cache uses gzip even for .json names.
            # Bound expanded size before JSON parsing; never reload big graphs.
            with path.open('rb') as probe:compressed=probe.read(2)==b'\x1f\x8b'
            opener=gzip.open if compressed else open
            with opener(path,'rb') as stream:raw=stream.read(16*1024*1024+1)
            if len(raw)>16*1024*1024:raise ValueError('METADATA_EXPANDED_SIZE_BOUND')
            return json.loads(raw)
        except (OSError,ValueError,TypeError) as error:
            issue(row,'LOCAL_METADATA_INVALID','CONFIRMED_GAP',
                'readable bounded JSON',str(path)+':'+str(error),
                'repair or recollect this existing metadata; continue siblings')
            return None
    if owner_ledger:
        owner=json.loads(Path(owner_ledger).read_text())
        for item in owner.get('rows',[]):
            fixture_by_system.setdefault(item['source_system'],set()).add(item['source_renderer'])
    # Only receipts already produced by the packer; names never imply identity.
    for receipt_path in sorted(Path(packet_root).glob('*.svrp.json')):
        try:
            receipt=json.loads(receipt_path.read_text())
            system=receipt.get('system')
            if system:packet_by_system.setdefault(system,[]).append(receipt_path)
        except (OSError,ValueError,TypeError) as error:
            packet_errors.append(dict(OWNER='RecordedCatalog',REASON_CODE='PACKET_RECEIPT_INVALID',
                INPUT_STATE=str(receipt_path),EXPECTED='readable packer JSON',ACTUAL=str(error),
                ACTION_TAKEN='quarantine receipt; continue independent packets'))
    seen=set()
    accepted={'STATE_CAPTURED_NOT_VISUAL_PARITY',
        'STATE_RETAINED_NATIVE_SUMMARY_AVAILABLE',
        'RAW_STATE_RETAINED_NATIVE_SUMMARY_UNAVAILABLE'}
    for source in roots:
        row=dict(asset=source.get('asset_path'),folder=source.get('folder'),
            source_status=source.get('status'),source_recording_available=False,
            local_capture_metadata=[],local_trace_candidates=[],packet_receipts=[],
            local_recovery_summaries=[],
            renderer_requirements=[],source_renderer_inventory=[],
            owner_fixture_renderers=0,issues=[],execution='UNASSESSED',visual='UNASSESSED')
        rows.append(row)
        if not isinstance(row['asset'],str) or row['asset'] in seen:
            issue(row,'CATALOG_IDENTITY_INVALID','CONFIRMED_GAP',
                'unique source asset path',row['asset'],'repair catalog identity without guessing')
            continue
        seen.add(row['asset'])
        folder=row['folder']
        if not isinstance(folder,str) or not re.fullmatch('[0-9a-f]{32}',folder):
            issue(row,'CATALOG_FOLDER_INVALID','CONFIRMED_GAP',
                '32 hex source folder',folder,'repair source index folder identity')
            continue
        row['source_recording_available']=row['source_status'] in accepted
        if source_components:
            saved=Path(source_components)/(folder+'.json')
            if saved.is_file():
                document=load_candidate(saved,row)
                if (document and document.get('schema')=='SOLUM_UE_EDITOR_SYSTEM_V1'
                        and document.get('system',{}).get('path')==row['asset']
                        and document.get('engine_version')==index.get('engine_version')):
                    row['source_renderer_evidence']=dict(path=str(saved),sha256=digest_file(saved),
                        authority='RETAINED_EDITOR_SOURCE_REQUIREMENTS_NOT_CURRENT_CAPTURE_HEADER')
                    for emitter in document.get('emitters',[]):
                        if emitter.get('enabled') is not True:continue
                        for renderer in emitter.get('renderers',[]):
                            props={p['name']:p['value_ue_text'] for p in renderer.get('properties',[])}
                            if props.get('bIsEnabled')=='False':continue
                            selected='OverrideMaterials' if props.get('bOverrideMaterials')=='True' else 'Material'
                            row['source_renderer_inventory'].append(dict(owner=renderer.get('path'),
                                renderer_class=renderer.get('class'),source_emitter=emitter.get('instance'),
                                source_handle=emitter.get('id'),source_name=emitter.get('name'),
                                local_space=next((p['value_ue_text']=='True' for p in
                                    emitter.get('selected_data',{}).get('properties',[]) if p['name']=='bLocalSpace'),None),
                                source_properties=props,
                                meshes=native_object_references(props.get('Meshes','')),
                                materials=native_object_references(props.get(selected,'')),
                                material_selection='EXPLICIT_SOURCE_PROPERTY' if native_object_references(props.get(selected,'')) else
                                    'SOURCE_SLOT_OR_COMPONENT_CONTEXT_REQUIRED',
                                runtime_binding='UNASSESSED_NOT_INFERRED_FROM_SOURCE_SERIALIZATION'))
                elif document:
                    issue(row,'SOURCE_COMPONENT_IDENTITY_MISMATCH','CONFIRMED_GAP',
                        'exact saved Editor source system/version',str(saved),'quarantine source join; no guessed source requirements')
        for root in capture_roots:
            directory=Path(root)/folder
            recovery=directory/'empty_tail_recovery.json'
            if recovery.is_file():
                recovered=load_candidate(recovery,row)
                if (row['source_status']=='CAPTURE_INCOMPLETE' and recovered
                    and recovered.get('status')=='STATE_RECOVERED_EMPTY_TAIL_METADATA_BUG'
                    and recovered.get('original_native_cache_valid') is False
                    and recovered.get('native_final_chunk_valid') is False):
                    row['source_recording_available']=True
                    row['recovery_evidence']=str(recovery)
            header=directory/'capture.json'
            if header.is_file():
                metadata=load_candidate(header,row)
                if metadata and metadata.get('schema')=='SOLUM_UE_RECORDED_STATE_RECOVERY_V1':
                    # Recovery is a typed-state summary, not a renderer header.
                    # Its identity is explicitly NOT_CERTIFIED. Join only the
                    # saved canonical hash from the authoritative root index.
                    if metadata.get('canonical_state_sha256')==source.get('canonical_state_sha256') and source.get('canonical_state_sha256'):
                        row['local_recovery_summaries'].append(str(header))
                    else:
                        issue(row,'RECOVERY_SUMMARY_HASH_UNASSESSED','UNASSESSED',
                            'summary canonical hash matches existing source index',str(header),
                            'verify saved recovery index hash; do not treat summary as renderer header')
                elif metadata and metadata.get('system')==row['asset']:
                    row['local_capture_metadata'].append(str(header))
                    known={r['owner'] for r in row['renderer_requirements']}
                    for emitter in metadata.get('emitters',[]):
                        for renderer in emitter.get('renderers',[]):
                            identity=renderer.get('owner')
                            if identity in known:continue
                            known.add(identity)
                            req=dict(owner=identity,renderer_class=renderer.get('class'),
                                source_engine=metadata.get('engine_version'),
                                source_metadata=str(header),checks=[],issues=[])
                            row['renderer_requirements'].append(req)
                            try:
                                props={p['name']:p['value_ue_text'] for p in
                                    renderer['properties']['properties']}
                            except (KeyError,TypeError) as error:
                                issue(row,'RENDERER_PROPERTIES_UNAVAILABLE','BLOCKED_BY_DEPENDENCY',
                                    'actual reflected renderer properties',identity,
                                    'collect existing complete renderer property projection')
                                req['issues'].append(type(error).__name__)
                                continue
                            checks=[]
                            if req['renderer_class'] in (
                                '/Script/Niagara.NiagaraMeshRendererProperties',
                                '/Script/Niagara.NiagaraSpriteRendererProperties'):
                                checks.append(('ORDER',lambda:source_renderer_order_profile(props)))
                            if req['renderer_class']=='/Script/Niagara.NiagaraSpriteRendererProperties':
                                checks.append(('SPRITE',lambda:source_sprite_profile(props,emitter.get('local_space',False))))
                                checks.append(('SUBIMAGE',lambda:source_subimage_contract(props)))
                            if not checks:
                                issue(row,'SOURCE_RENDERER_CONSUMER_UNASSESSED','UNASSESSED',
                                    'source-bound consumer for active renderer',req['renderer_class'],
                                    'map class to existing runtime owner; no guessed layer omission')
                            # Check every independent contract even when ORDER rejects.
                            for check,execute in checks:
                                try:
                                    execute();req['checks'].append(check)
                                except (ValueError,KeyError,TypeError) as error:
                                    reason=str(error) if type(error) is ValueError else type(error).__name__
                                    req['issues'].append(dict(check=check,reason=reason))
                                    issue(row,'RENDERER_'+check+'_CONTRACT_GAP','UNASSESSED',
                                        'existing source admission contract',dict(renderer=identity,reason=reason),
                                        'group exact source properties; extend shared consumer where missing')
                elif metadata:
                    issue(row,'CAPTURE_IDENTITY_MISMATCH','CONFIRMED_GAP',
                        row['asset'],metadata.get('system'),
                        'quarantine mismatched capture; retain original source')
            for name in ('frames.jsonl.gz','frames.jsonl'):
                trace=directory/name
                if trace.is_file():row['local_trace_candidates'].append(str(trace))
        for receipt_path in packet_by_system.get(row['asset'],[]):
            receipt=load_candidate(receipt_path,row)
            packet=Path(str(receipt_path).removesuffix('.json'))
            if receipt and packet.is_file() and receipt.get('packet_sha256')==digest_file(packet):
                row['packet_receipts'].append(str(receipt_path))
            else:
                issue(row,'PACKET_IDENTITY_INVALID','CONFIRMED_GAP',
                    'packet exists and matches packer SHA256',str(receipt_path),
                    'repair packet transport; reuse original capture')
        row['owner_fixture_renderers']=len(fixture_by_system.get(row['asset'],()))
        if not row['source_recording_available']:
            issue(row,'SOURCE_RECORDING_UNAVAILABLE','BLOCKED_BY_DEPENDENCY',
                'complete or explicitly recovered recording',source.get('reason',row['source_status']),
                'retain source failure; do not execute incomplete capture')
        if not row['local_capture_metadata']:
            issue(row,'LOCAL_CAPTURE_HEADER_MISSING','BLOCKED_BY_DEPENDENCY',
                'identity-matched existing capture.json','not collected locally',
                'collect small existing metadata in one batch; NO new Editor run')
        if not row['packet_receipts']:
            issue(row,'STANDALONE_PACKET_UNASSESSED','UNASSESSED',
                'source-bound checked playback packet','no checked local packet receipt',
                'join existing source trace/header and pack with existing generic packer')
        issue(row,'RENDER_BUNDLE_EXECUTION_UNASSESSED','UNASSESSED',
            'all active resource bindings plus runtime receipts in declared context',
            dict(owner_fixture_renderers=row['owner_fixture_renderers']),
            'batch shared mesh/material/texture/space bindings then bounded runtime gate; fixture is not parity')
    for bundle in bundles.values():bundle['assets']=sorted(set(bundle['assets']))
    counts=dict(total=len(rows),source_recordings_available=sum(r['source_recording_available'] for r in rows),
        local_headers=sum(bool(r['local_capture_metadata']) for r in rows),
        matched_local_recovery_summaries=sum(bool(r['local_recovery_summaries']) for r in rows),
        saved_source_renderer_inventories=sum(bool(r.get('source_renderer_evidence')) for r in rows),
        source_renderer_layers=sum(len(r['source_renderer_inventory']) for r in rows),
        local_renderer_requirements=sum(len(r['renderer_requirements']) for r in rows),
        checked_packets=sum(bool(r['packet_receipts']) for r in rows),
        owner_fixture_covered=sum(r['owner_fixture_renderers']>0 for r in rows),
        fully_executed_effects=None,visual_parity_effects=None)
    return dict(schema='solum.recorded-catalog-readiness/v1',
        status='AUDITED_NOT_EXECUTION_PARITY',source_index=str(index_path),
        source_index_sha256=digest_file(index_path),counts=counts,rows=rows,
        shared_bundles=list(bundles.values()),packet_errors=packet_errors,
        scope='Existing recorded transport; not autonomous Niagara implementation')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--kernels');parser.add_argument('--output',required=True)
    parser.add_argument('--owner-capture')
    parser.add_argument('--audit-recorded-catalog',help='Read-only all-root readiness from existing capture index')
    parser.add_argument('--catalog-resources',help='Existing all-root readiness ledger; shared candidate resource join, not admission')
    parser.add_argument('--catalog-bundles',help='Catalogue resource ledger; exact source joins for all locally packed roots')
    parser.add_argument('--stage-catalog',help='Catalogue joined root manifest; stage all resource-complete roots once, failures collected')
    parser.add_argument('--prepare-catalog-materials',help='Existing catalogue resource ledger; prepare all independently missing native materials using existing compiler')
    parser.add_argument('--prepare-catalog-programs',help='Compile shared missing programs from existing hash-bound lowered kernels; no material re-extraction')
    parser.add_argument('--include-missing-programs',action='store_true',help='Re-plan retained material contracts whose old partial kernels cannot supply current programs')
    parser.add_argument('--material-source-mount',help='Exact existing decoded source contract establishing the Content mount and saved engine version')
    parser.add_argument('--engine-content',help='Optional existing original Engine/Content mount; no acquisition')
    parser.add_argument('--source-package-prefix',help='Explicit data scope for a source mount/version batch, e.g. /Game/Pack/')
    parser.add_argument('--repaired-program-cache',action='append',default=[],help='Existing receipt-hashed material policy repairs; no repeated compile')
    parser.add_argument('--capture-root',action='append',default=[],help='Existing runtime_capture directory; repeatable')
    parser.add_argument('--packet-root',help='Existing standalone .svrp packet directory')
    parser.add_argument('--source-components',help='Existing Editor component input cache; no re-export')
    parser.add_argument('--owner-bundle-ledger',help='Existing ledger; join all nine recorded instances without re-extraction')
    parser.add_argument('--owner-packets',help='Existing nine-instance packet manifest')
    parser.add_argument('--stage-owner',help='Complete owner_bundle_join.json; stage all admitted instance bindings')
    parser.add_argument('--restage-renderer-order',help='Existing owner bundle join;change only staged JSON policies, reuse all verified assets/programs')
    parser.add_argument('--restage-texture-precision',help='Select already verified half/float texture transports for all existing staged owner bindings')
    parser.add_argument('--audit-texture-upload',help='Existing physical proof directory with cold actual-native texture-format receipts')
    parser.add_argument('--texture-assets',help='Existing staged source assets for the texture upload audit')
    parser.add_argument('--source-map-context',help='Existing source umap; retain original authored postprocess/spawn inputs without a new Editor run')
    parser.add_argument('--source-project-config',help='Optional source DefaultEngine.ini; retain whitelisted renderer settings only, never entire config')
    parser.add_argument('--restage-material-depth',help='Repair only source-confirmed depth policy in existing staged materials/bindings')
    parser.add_argument('--audit-owner-material-contracts',help='Read-only whole-parent complete source-to-compiled material audit')
    parser.add_argument('--audit-owner-timing',help='Read-only exact packet onset/lifetime audit from existing owner manifest')
    parser.add_argument('--restage-source-uv',help='Remove only implicit Filamat UV flip in all existing source color/distortion programs')
    parser.add_argument('--shared-emission-policy',action='store_true',help='Include proven common emission exposure and two-sided policy;no graph/material tuning')
    parser.add_argument('--audit-owner',help='Completed full owner proof directory; no new draw')
    parser.add_argument('--audit-owner-geometry',help='Completed owner proof with bounded actual upload-stream receipts')
    parser.add_argument('--geometry-frames',help='Comma-separated source frame IDs; same scope as recorded geometry trace')
    parser.add_argument('--material-attributes',action='store_true',help='Also audit actual UV/color/bank/random/mask/local-position upload against source')
    parser.add_argument('--sprite-global-settings',help='Actual UE capture resource supplement settings')
    parser.add_argument('--reconciliation')
    parser.add_argument('--resource-root')
    parser.add_argument('--actor-plan')
    parser.add_argument('--prepared-materials',action='append',default=[],
        help='Existing exact program preparation receipt outside the resource root')
    parser.add_argument('--prepared-meshes',action='append',default=[],
        help='Existing bounded catalogue built-mesh preparation receipt outside the resource root')
    parser.add_argument('--source-kernels',action='append',default=[],help='Additional exact source kernel receipt; no copied duplicate tree')
    parser.add_argument('--source-resource-inputs',help='Verified current owner source resource supplement directory')
    parser.add_argument('--owner-material-ledger')
    parser.add_argument('--contracts')
    parser.add_argument('--matc')
    parser.add_argument('--source-identity',action='append',default=[],
        help='Exact existing source contract path; compile only requested unchanged kernels')
    parser.add_argument('--stage-bundle');parser.add_argument('--packet')
    parser.add_argument('--audit-render',help='Existing recorded proof directory; no rendering or material compile')
    parser.add_argument('--source-frames',help='Original gzip JSONL trace for independent command audit')
    parser.add_argument('--depth-contract',
        help='JSON file with the existing explicit current-view depth handoff contract')
    parser.add_argument('--recorded-inputs',help='Optional JSON named inputs for recorded_bundle, after all materials compile')
    parser.add_argument('--acquire-owner-engine-functions',help='Existing owner resource ledger; selected pinned binary functions only')
    args=parser.parse_args()
    if args.prepare_catalog_programs:
        if not args.matc or not args.depth_contract:parser.error('--prepare-catalog-programs requires --matc/--depth-contract')
        result=prepare_catalog_programs(args.prepare_catalog_programs,args.output,args.matc,
            json.loads(Path(args.depth_contract).read_text()),args.source_package_prefix)
        print(json.dumps(dict(status=result['status'],prepared=len(result['rows']),
            affected_systems=result['affected_systems'],affected_renderers=result['affected_renderers'],failures=result['failures'])))
        return 0 if not result['failures'] else 1
    if args.prepare_catalog_materials:
        if not args.material_source_mount:parser.error('--prepare-catalog-materials requires --material-source-mount')
        result=prepare_catalog_material_resources(args.prepare_catalog_materials,args.material_source_mount,args.output,args.engine_content,args.source_package_prefix,args.include_missing_programs)
        print(json.dumps({k:result[k] for k in ('selected','prepared','affected_systems','affected_renderers','dependency_blockers','resource_counts')}|dict(failures=len(result['failures']))));return 0 if not result['failures'] else 1
    if args.stage_catalog:
        if not args.packet_root:parser.error('--stage-catalog requires --packet-root')
        result=stage_catalog_render_assets(args.stage_catalog,args.packet_root,args.output,args.matc,args.source_resource_inputs,args.repaired_program_cache)
        print(json.dumps({k:result[k] for k in ('staged','rejected','deferred')}));return 0 if not result['failures'] else 1
    if args.catalog_bundles:
        if not args.packet_root:parser.error('--catalog-bundles requires --packet-root')
        result=recorded_catalog_bundles(args.catalog_bundles,args.packet_root,args.output,args.sprite_global_settings)
        print(json.dumps({k:result[k] for k in ('joined','rejected','pending')}));return 0
    if args.catalog_resources:
        if not args.reconciliation or not args.resource_root:parser.error('--catalog-resources requires --reconciliation/--resource-root')
        result=catalog_resource_inventory(args.catalog_resources,args.reconciliation,args.resource_root,args.output,
            args.prepared_materials,args.source_kernels,args.owner_bundle_ledger,args.prepared_meshes)
        print(json.dumps(dict(source_systems=result['source_systems'],source_renderer_instances=result['source_renderer_instances'],
            renderer_classes=result['renderer_classes'],shared_join_actions=result['shared_join_actions'],
            resource_errors=len(result['errors']))))
        return 0
    if args.audit_recorded_catalog:
        if not args.packet_root:parser.error('--audit-recorded-catalog requires --packet-root')
        result=audit_recorded_catalog(args.audit_recorded_catalog,args.capture_root,
            args.packet_root,args.owner_bundle_ledger,args.source_components)
        Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(status=result['status'],counts=result['counts'],
            bundles=[dict(reason=b['reason'],assets=len(b['assets'])) for b in result['shared_bundles']])))
        return 0
    if args.source_map_context:
        result=source_map_presentation_inputs(args.source_map_context,args.source_project_config)
        Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:result[k] for k in ('status','graph_status','failures')},ensure_ascii=False))
        print('SOURCE_CONTEXT_VOLUMES=%d SOURCE_SPAWN_CALLS=%d FINAL_VIEW_NOT_EXECUTED'%(len(result['postprocess_volumes']),len(result['spawn_calls'])))
        return 0 if not result['failures'] else 1
    if args.audit_texture_upload:
        if not args.texture_assets:parser.error('--audit-texture-upload requires --texture-assets')
        result=audit_owner_texture_uploads(args.audit_texture_upload,args.texture_assets)
        Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:result[k] for k in ('status','checked_resources','native_resources','native_formats','failures','outside_source_scope')}))
        return 0 if not result['failures'] else 1
    if args.restage_texture_precision:
        result=restage_owner_texture_precision(args.restage_texture_precision,args.output)
        (Path(args.output)/'texture_precision_restage.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(status=result['status'],examined=result['examined'],unique_textures=result['unique_textures'],
                              changed=len(result['changes']),failures=result['failures'])))
        return 0 if not result['failures'] else 1
    if args.restage_source_uv:
        if not args.matc:parser.error('--restage-source-uv requires --matc')
        result=restage_owner_source_uv(args.restage_source_uv,args.output,args.matc)
        receipt=Path(args.output)/'material_uv_policy_restage.json'
        attempt=result
        if result['changes'] or not receipt.exists() or result['failures']:
            if receipt.exists() and result['failures']:
                result=dict(json.loads(receipt.read_text()),last_attempt=result)
            receipt.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(status=attempt['status'],examined=attempt['examined'],
            compiled_shared_programs=attempt['compiled_shared_programs'],changed=len(attempt['changes']),
            failure_count=len(attempt['failures']),first_failures=attempt['failures'][:3])))
        return 0 if not attempt['failures'] else 1
    if args.audit_owner_timing:
        manifest=json.loads(Path(args.audit_owner_timing).read_text());rows=[]
        for component in manifest['components']:
            packet=Path(component['packet'])
            if digest_file(packet)!=component['packet_sha256']:raise ValueError('TEMPORAL_PACKET_IDENTITY_MISMATCH')
            for row in audit_recorded_temporal_tracks(packet):
                rows.append(dict(instance=component['instance_id'],**row))
        result=dict(schema='solum.owner-temporal-audit/v1',rows=rows,
            authority='RETAINED_SOURCE_PACKETS_NOT_AUTHOR_VIDEO',visual_parity='UNVERIFIED')
        receipt=Path(args.output)/'owner_temporal_audit.json'
        receipt.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(tracks=len(rows),receipt=str(receipt),visual_parity='UNVERIFIED')));return
    if args.audit_owner_material_contracts:
        result=audit_owner_material_contracts(args.audit_owner_material_contracts,args.output)
        receipt=Path(args.output)/'material_contract_audit.json'
        receipt.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(dict(examined=result['examined'],passed=result['passed'],failed=result['failed'],
            receipt=str(receipt),visual_parity=result['visual_parity'])));return
    if args.restage_material_depth:
        if not args.matc:parser.error('--restage-material-depth requires --matc')
        result=restage_owner_material_depth(args.restage_material_depth,args.output,args.matc,shared_emission=args.shared_emission_policy)
        receipt=Path(args.output)/'material_depth_policy_restage.json'
        durable=result
        if result['failures'] and receipt.exists():
            published=json.loads(receipt.read_text())
            if published.get('status')=='STAGED_NOT_PHYSICALLY_PROVEN':
                # Failed attempt must not erase provenance of active programs.
                durable=dict(published,last_attempt=result)
        elif not result['changes'] and receipt.exists():
            published=json.loads(receipt.read_text())
            if (published.get('status')=='STAGED_NOT_PHYSICALLY_PROVEN'
                    and published.get('source_join_sha256')==result['source_join_sha256']):
                durable=dict(published,last_verification=dict(status=result['status'],
                    examined=result['examined'],compiled_shared_programs=result['compiled_shared_programs'],
                    changes=0,failures=[]))
        receipt.write_text(json.dumps(durable,indent=2)+'\n')
        print(json.dumps(dict(status=result['status'],examined=result['examined'],compiled_shared_programs=result['compiled_shared_programs'],changed=len(result['changes']),failures=result['failures'])))
        return 0 if not result['failures'] else 1
    if args.audit_owner_geometry:
        if not args.stage_owner or not args.owner_packets or not args.geometry_frames:
            parser.error('--audit-owner-geometry requires --stage-owner/--owner-packets/--geometry-frames')
        proof=Path(args.audit_owner_geometry)
        result=audit_recorded_owner_geometry(args.stage_owner,args.owner_packets,(proof/'device.log').read_text(),
            json.loads((proof/'recorded_render_receipt.json').read_text()),set(map(int,args.geometry_frames.split(','))),material_attributes=args.material_attributes)
        Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:result[k] for k in ('status','checked_particles','expected_particles','max_error_m')}))
        return 0 if result['status']=='PASS' else 1
    if args.restage_renderer_order:
        result=restage_owner_renderer_order(args.restage_renderer_order,args.output)
        (Path(args.output)/'renderer_policy_restage.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result));return 0 if not result['failures'] else 1
    if args.audit_owner:
        if not args.stage_owner or not args.owner_packets:parser.error('--audit-owner requires --stage-owner join/--owner-packets')
        proof=Path(args.audit_owner)
        result=audit_recorded_owner_render(args.stage_owner,args.owner_packets,(proof/'device.log').read_text(),
            json.loads((proof/'recorded_render_receipt.json').read_text()))
        Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:result[k] for k in ('status','checked_layer_frames','nonempty_commands','source_or_duplicate_commands')}))
        return 0 if result['status']=='PASS' else 1
    if args.stage_owner:
        if not args.owner_packets or not args.matc or not args.source_resource_inputs:
            parser.error('--stage-owner requires --owner-packets/--matc/--source-resource-inputs')
        result=stage_owner_render_assets(args.stage_owner,args.owner_packets,args.output,args.matc,args.source_resource_inputs)
        print(json.dumps(dict(status='FULL_OWNER_STAGED_NOT_EXECUTED',instances=len(result['owner_instances']))));return 0
    if args.owner_bundle_ledger:
        if not args.owner_packets:parser.error('--owner-bundle-ledger requires --owner-packets')
        result=recorded_owner_bundles(args.owner_bundle_ledger,args.owner_packets,args.output,args.sprite_global_settings)
        causes={}
        for row in result['failures']:causes[row['ACTUAL']]=causes.get(row['ACTUAL'],0)+1
        print(json.dumps(dict(status=result['status'],components=len(result['components']),
            rows=sum(r['rows'] for r in result['components']),failed_consumers=len(result['failures']),causes=causes)))
        return 0 if not result['failures'] else 1
    if args.acquire_owner_engine_functions:
        result=acquire_owner_engine_functions(args.acquire_owner_engine_functions,args.output)
        print(json.dumps(result['acquisition']));return 0
    if args.owner_material_ledger:
        if not args.actor_plan or not args.contracts:parser.error('--owner-material-ledger requires --actor-plan/--contracts')
        result=prepare_owner_material_resources(args.owner_material_ledger,args.actor_plan,args.contracts,args.output)
        print(json.dumps(result));return 0 if not result['failures'] else 1
    if args.owner_capture:
        if not args.reconciliation or not args.resource_root:parser.error('--owner-capture requires --reconciliation/--resource-root')
        result=owner_resource_inventory(args.owner_capture,args.reconciliation,args.resource_root,args.output,args.actor_plan,
                                        args.prepared_materials,args.source_kernels)
        print(json.dumps({k:result[k] for k in ('source_components','source_systems','source_renderer_instances','renderer_classes','shared_join_actions')}))
        return 0
    if args.audit_render:
        if not args.stage_bundle or not args.source_frames:
            parser.error('--audit-render requires --stage-bundle/--source-frames')
        proof=Path(args.audit_render)
        with gzip.open(args.source_frames,'rt') as frames:
            receipt=audit_recorded_render(json.loads(Path(args.stage_bundle).read_text()),map(json.loads,frames),
                (proof/'device.log').read_text(),json.loads((proof/'recorded_render_receipt.json').read_text()))
        receipt['provenance']={str(path):digest_file(Path(path)) for path in
            (args.stage_bundle,args.source_frames,proof/'device.log',proof/'recorded_render_receipt.json')}
        Path(args.output).write_text(json.dumps(receipt,indent=2)+'\n')
        print(json.dumps({k:receipt[k] for k in ('status','source_frames','mesh_layers',
            'checked_layer_frames','nonempty_commands','source_or_duplicate_commands','failures')}))
        return 0 if receipt['status']=='PASS' else 1
    if args.stage_bundle:
        if not args.packet:parser.error('--stage-bundle requires --packet')
        root=stage_render_assets(args.stage_bundle,args.packet,args.output,args.matc,args.source_resource_inputs)
        print(json.dumps(dict(status='STAGED_NOT_EXECUTED',layers=len(root['layers']))));return 0
    if not args.kernels or not args.matc or not args.depth_contract:
        parser.error('material preparation requires --kernels/--matc/--depth-contract')
    receipt=prepare(args.kernels,args.output,args.matc,json.loads(Path(args.depth_contract).read_text()),args.source_identity)
    print(json.dumps(dict(status=receipt['status'],prepared=len(receipt['rows']),failures=receipt['failures'])))
    if receipt['failures']:return 1
    if args.recorded_inputs:
        inputs=json.loads(Path(args.recorded_inputs).read_text())
        inputs['material_receipt_path']=str(Path(args.output)/'material_preparation.json')
        bundle=recorded_bundle(**inputs)
        print(json.dumps(dict(status=bundle['status'],joined=len(bundle['rows']),failures=bundle['failures'])))
        if bundle['failures']:return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
