#!/usr/bin/env python3
"""Breadth-first retained parent/binding evidence join, not a parity certificate.

Never infer readiness from an empty blocker list. Missing evidence is UNASSESSED,
not a missing executor claim. Every instance remains visible even when a sibling
cannot execute. No extraction, source graph reload or renderer state mutation.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import inspect
import json
import math
import re
import sys
import subprocess
import gzip
import io
import tempfile
import tarfile
import xml.etree.ElementTree as ET
import urllib.request
import shutil
from pathlib import Path

# Use the existing translator package for a single-command cold diagnostic run.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ue_asset_tool/src'))


def assess_parent(parent, bindings):
    components=[]; instances=Counter()
    for c in parent['components']:
        props=c.get('properties',{}); kind=c['class']
        asset=(props.get('Asset') or {}).get('object') if kind=='NiagaraComponent' else None
        material=(props.get('DecalMaterial') or {}).get('object') if kind=='DecalComponent' else None
        if asset: instances[asset]+=1
        components.append({'identity':c.get('template',c.get('member_name')),'class':kind,
                           'member_guid':c.get('member_guid'),'member_name':c.get('member_name'),
                           'asset':asset,'material':material,
                           'auto_activate_serialized':props.get('bAutoActivate','UNAVAILABLE_NATIVE_DEFAULT'),
                           'world_pose_verified':c.get('relative_pose',{}).get('world_pose_verified',False),
                           'runtime_receipt':'UNAVAILABLE',
                           'classification':'UNASSESSED'})
    systems=[]
    for asset,count in instances.items():
        matches=[b for b in bindings if b.get('owner','').startswith(asset+'.')]
        blocked=[b for b in matches if b.get('state')=='BLOCKED']
        systems.append({'asset':asset,'instance_count':count,'retained_bindings':len(matches),
            'host_bindable':sum(b.get('state')=='HOST_BINDABLE_PHYSICAL_UNVERIFIED' for b in matches),
            'physical_receipts':sum(b.get('physical_executed') is True for b in matches),
            'classification':'CONFIRMED_GAP' if blocked else 'UNASSESSED',
            'reason':'RETAINED_BINDING_REJECTS' if blocked else
                'DOWNSTREAM_EVIDENCE_REQUIRED' if matches else 'NO_MATCHED_RETAINED_BINDING_EVIDENCE',
            'rejects':[{'owner':b['owner'],'reason':b.get('reason_code')} for b in blocked],
            'renderer_obligations':[{'owner':b['owner'],'consumer':b.get('consumer'),
                'binding_state':b.get('state'),'physical_executed':b.get('physical_executed'),
                'runtime_inputs':b.get('runtime_input_obligations',[]),
                'quality_inputs':b.get('quality_obligations',[]),
                'source_removed':b.get('source_removed'),'duplicate':b.get('duplicate_execution'),
                'classification':'CONFIRMED_GAP' if b.get('state')=='BLOCKED' else 'UNASSESSED'}
                for b in matches],
            'remaining_gates':['CURRENT_ACTIVATION_EVENTS','CURRENT_WORLD_TRANSFORM',
                               'PARTICLE_STATE_PARITY','RENDERER_MATERIAL_BINDING',
                               'NATIVE_COMMAND_RECEIPT','IMAGE_AND_TEMPORAL_PARITY']})
    return {'schema':'solum.vfx-parent-closure/v1','parent_source':parent.get('source',{}),
            'components':components,'systems':systems,
            'niagara_instances':sum(instances.values()),
            'decal_instances':sum(c['class']=='DecalComponent' for c in components),
            'parent_obligations':parent.get('execution_obligations',[]),
            'construction_state':'UNASSESSED_REUSE_RETAINED_SOURCE_PLAN',
            'source_coverage_complete':False,'runtime_parity':False,'video_ready':False,
            'scope':'EXPLICIT_PARENT_AND_SUPPLIED_BINDINGS_ONLY',
            'policy':'Host-bindable/compile evidence never closes current execution or image gates.'}


def assess_retained_dependencies(parent_report, matrix, coverage):
    """Join the entire selected parent, without admitting or re-extracting it.

    Retain every selected call and matching prior requirement. A bad sibling
    cannot suppress others. Existing stage receipts are reusable evidence, not
    automatic current scene certification. This does not certify recursive
    source closure from the shallow matrix alone.
    """
    assets={s['asset'] for s in parent_report['systems']}
    by_asset={asset:[] for asset in assets}
    for row in matrix.get('rows',[]):
        if row.get('effect') in by_asset:
            by_asset[row['effect']].append(row)
    systems=[];diagnostics=[];requirements=[];excluded=[];seen=set()
    parent_package=parent_report.get('parent_source',{}).get('package')
    parent_class=(parent_package+'.'+parent_package.rsplit('/',1)[-1]+'_C') if parent_package else None
    def issue(owner, reason, actual):
        diagnostics.append(dict(OWNER=owner,REASON_CODE=reason,INPUT_STATE='RETAINED_PARENT_BATCH',
            EXPECTED='One source-identified active dependency row per system',ACTUAL=actual,
            ACTION_TAKEN='QUARANTINE_AFFECTED_CHAIN_CONTINUE_INDEPENDENT_SIBLINGS'))
    for asset in sorted(assets):
        matches=by_asset[asset]
        if len(matches)!=1:
            issue(asset,'SOURCE_DEPENDENCY_JOIN_NOT_UNIQUE',len(matches))
            systems.append(dict(asset=asset,state='BLOCKED_BY_DEPENDENCY',calls=[]))
            continue
        row=matches[0]; digest=row.get('source_sha256','')
        valid=(len(digest)==64 and all(c in '0123456789abcdef' for c in digest))
        if not valid:issue(asset,'SOURCE_IDENTITY_MISSING',digest)
        for failure in row.get('stage_failures',[]):
            issue(asset,'RETAINED_STAGE_FAILURE',failure)
        calls=[]
        for call in row.get('calls',[]):
            if not isinstance(call,dict) or not call.get('function') or not call.get('stage'):
                issue(asset,'DEPENDENCY_CALL_IDENTITY_INCOMPLETE',call)
                continue
            calls.append({k:call.get(k) for k in ('function','version','stage','emitter','display')})
        systems.append(dict(asset=asset,source_sha256=digest,source_state=row.get('state'),
            state='RETAINED_SOURCE_JOINED' if valid else 'BLOCKED_BY_DEPENDENCY',
            active_emitters=row.get('active_emitters'),active_renderers=row.get('active_renderers'),
            calls=calls,renderer_classes=row.get('renderer_classes',{}),
            source_summary=row.get('source_summary'),source_summary_sha256=row.get('source_summary_sha256'),
            matrix_decoder_fingerprint=row.get('matrix_decoder_fingerprint'),
            emitter_stage_owners=row.get('owners',[]),
            recursive_semantic_closure='REUSE_SOURCE_LEDGER_REQUIRED',runtime_certified=False))
    for requirement in coverage.get('contracts',[]):
        affected=sorted(assets.intersection(requirement.get('effect_refs',[])))
        if not affected:continue
        key=requirement.get('item_key')
        if key and key.startswith('SOURCE_COMPONENT_INSTANCE::'):
            source_owner=key.split('::',1)[1].split(':',1)[0]
            if parent_class and source_owner!=parent_class:
                excluded.append(dict(stable_id=key,reason='OTHER_SOURCE_ACTOR_OWNER'))
                continue
        if not key or key in seen:
            issue('stage3_runtime_coverage','REQUIREMENT_ID_NOT_UNIQUE',key)
            continue
        seen.add(key)
        requirements.append(dict(stable_id=key,affected_assets=affected,
            family=requirement.get('family'),source_rule_sha256=requirement.get('source_rule_sha256'),
            prior_implementation=requirement.get('implementation'),
            prior_implementation_evidence=requirement.get('implementation_evidence'),
            prior_current_binding=requirement.get('current_binding'),
            prior_binding_reason=requirement.get('current_binding_reason'),
            prior_device_execution=requirement.get('device_execution'),prior_parity=requirement.get('parity'),
            closure='CURRENT_OWNER_AND_SOURCE_EVIDENCE_REVIEW_REQUIRED'))
    groups=[]
    for family in sorted({r['family'] or 'UNCLASSIFIED' for r in requirements}):
        members=[r for r in requirements if (r['family'] or 'UNCLASSIFIED')==family]
        groups.append(dict(family=family,requirement_ids=[r['stable_id'] for r in members],
            affected_assets=sorted({a for r in members for a in r['affected_assets']}),
            state='REUSE_EXISTING_IMPLEMENTATION_BEFORE_REPAIR'))
    return dict(schema='solum.parent-retained-dependency-join/v1',systems=systems,
        requirements=requirements,shared_groups=groups,independent_diagnostics=diagnostics,
        excluded_other_owner_requirements=excluded,
        source_ledger=coverage.get('source_ledger'),source_ledger_sha256=coverage.get('source_ledger_sha256'),
        reused_stage_checklist=coverage.get('pre_video_checklist',{}),
        baseline_certified=False,user_progress=None,
        remaining_baseline_checks=['RECURSIVE_SOURCE_REQUIREMENT_CLOSURE',
            'CURRENT_JAVA_CPP_OWNER_AND_EVIDENCE_JOIN','PARENT_WORLD_CAMERA_DECAL_EXTERNAL_INPUT_CLOSURE'],
        policy='Do not turn retained requirement counts into implementation percent.')


def assess_owner_operations(parent_report, routes):
    """Retain every selected owner action, including unsupported siblings.

    A known canonical handler is reusable code, not proof of current instance
    wiring. Generic CallFunction/SpawnActor never become guessed operations.
    """
    package=parent_report.get('parent_source',{}).get('package')
    matches=[row for row in routes.get('bindings',[]) if row.get('owner')==package]
    if len(matches)!=1:
        return {'state':'BLOCKED_BY_DEPENDENCY','owner':package,'operations':[],
                'reason_code':'SELECTED_OWNER_ROUTE_NOT_UNIQUE','matching_routes':len(matches)}
    binding=matches[0]
    retained_delivery={call.get('input'):call
        for owner in routes.get('native_delivery',{}).get('owners',[]) if owner.get('owner')==package
        for call in owner.get('calls',[])}
    runtime='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java'
    adapter='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java'
    reviewed={
        'Activate':(runtime,'OwnerLifecycleActions',adapter,'ownerNativeLifecycleActions'),
        'Deactivate':(runtime,'OwnerLifecycleActions',adapter,'ownerNativeLifecycleActions'),
        'Delay':(runtime,'OwnerDelayActions',adapter,'ownerDelayActions'),
        'K2Node_Timeline':(runtime,'OwnerTimelineActions',adapter,'ownerTimelineActions'),
        'K2Node_ExecutionSequence':(runtime,'BoundOwnerExecution',adapter,'ownerExecution'),
        'K2Node_VariableSet':(runtime,'OwnerVariableSetActions',adapter,'ownerVariableSetActions'),
        'CreateDynamicMaterialInstance':(
            'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java',
            'NativeCreationActions',adapter,'ownerMaterialCreationCalls'),
        'SetScalarParameterValue':(runtime,'OwnerNativeDataActions',adapter,'ownerNativeScalarActions'),
        'SetDecalMaterial':(runtime,'OwnerNativeDataActions',adapter,'ownerNativeDecalAssignments')}
    items=[]
    data_nodes={r.get('node'):r for r in binding.get('data_contracts',[])}
    for row in binding.get('inputs',[]):
        operation=row.get('operation'); code=reviewed.get(operation)
        source_node=data_nodes.get(row.get('node'),{})
        function_reference=source_node.get('source_properties',{}).get('FunctionReference',{}).get('value_ue_text')
        dependencies=[{'pin':p.get('identity'),'name':p.get('name'),
            'resource':p['default_object_path'],
            'selection':'CURRENT_LINKED_VALUE_REQUIRED' if p.get('linked_owner_pin_guids') else 'SOURCE_DEFAULT',
            'state':'RETAINED_SOURCE_DEPENDENCY_IMPLEMENTATION_REVIEW_REQUIRED'}
            for p in source_node.get('pins',[]) if p.get('default_object_path')]
        items.append(dict(stable_id=row.get('input'),node=row.get('node'),operation=operation,
            retained_native_delivery=retained_delivery.get(row.get('input')),
            source_function_reference=function_reference,source_object_dependencies=dependencies,
            source_program_sha256=binding.get('source_program_sha256'),
            existing_handler=({'runtime_path':code[0],'runtime_symbol':code[1],
                'adapter_path':code[2],'adapter_symbol':code[3]} if code else None),
            implementation_assessment=('EXISTING_SHARED_HANDLER_CURRENT_WIRING_UNASSESSED'
                if code else 'EXACT_NATIVE_HANDLER_REVIEW_REQUIRED'),
            remaining_action=('Bind and verify actual selected instance/current pins/continuation'
                if code else 'Resolve exact source native action and inspect canonical owner;no guessed lowering'),
            closed=False,closure_criterion='Exact source call/current data/native side effect/continuation receipt'))
    return dict(state='RETAINED_OWNER_ACTIONS_CURRENT_WIRING_UNASSESSED',owner=package,
        source_program_sha256=binding.get('source_program_sha256'),operations=items,
        required_current_inputs=binding.get('required_current_inputs',[]),
        operation_counts=dict(Counter(row['operation'] for row in items)),
        baseline_certified=False,policy='No missing handler inference from absent evidence;all siblings retained')


def assess_binding_findings(parent_report, bindings):
    """Collect every existing independent assessment, not only first rejection.

    Findings retain the packet's scope and revision; a native fixture does not
    clear a current-source-material binding defect. Missing system packets are
    unassessed scope, not fabricated missing executors.
    """
    systems=[];findings=[];seen=set()
    for system in parent_report['systems']:
        asset=system['asset']
        selected=[b for b in bindings if b.get('owner','').startswith(asset+'.')]
        systems.append(dict(asset=asset,binding_count=len(selected),
            assessment_scope='SUPPLIED_BINDINGS_ONLY' if selected else 'NO_CURRENT_PACKET_IN_INPUT_SET',
            state='RETAINED_ASSESSMENTS_NOT_EXECUTION' if selected else 'UNASSESSED'))
        for binding in selected:
            for item in binding.get('requirement_assessments',[]):
                key=(binding['owner'],item.get('requirement'),item.get('reason_code'))
                if key in seen:continue
                seen.add(key)
                findings.append({**item,'owner':binding['owner'],'asset':asset,
                    'packet_binding_state':binding.get('state'),
                    'interpretation':'EXACT_CURRENT_PACKET_ASSESSMENT_NOT_WHOLE_EFFECT_PARITY'})
    grouped=[]
    for reason in sorted({r.get('reason_code') or 'UNCLASSIFIED' for r in findings}):
        members=[r for r in findings if (r.get('reason_code') or 'UNCLASSIFIED')==reason]
        grouped.append(dict(reason_code=reason,affected_assets=sorted({r['asset'] for r in members}),
            classification_counts=dict(Counter(r.get('classification','UNASSESSED') for r in members)),
            obligation_refs=[{'owner':r['owner'],'requirement':r.get('requirement')} for r in members]))
    return dict(schema='solum.parent-independent-binding-findings/v1',systems=systems,
        findings=findings,shared_causes=grouped,baseline_certified=False,
        policy='Occurrences are not independent defect count;retain all unassessed systems/inputs')


def assess_indexed_facing_composition(report, repo, source_root):
    """Scoped reviewed source-vs-current indexed-path incompatibility.

    UE composes particle quaternion AND renderer facing. The current indexed
    presenter rejects its velocity-frame path in that quaternion branch. This
    is not a claim about other rendering paths, observed frames or all modes.
    """
    revision='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    current=Path(repo)/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java'
    source=Path(source_root)/revision/'Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraMeshParticleUtils.ush'
    try:
        if any(p.stat().st_size>1024*1024 for p in (current,source)):
            raise ValueError('FACING_SOURCE_REVIEW_BUDGET')
        current_raw=current.read_bytes();source_raw=source.read_bytes()
        code=current_raw.decode();ue=source_raw.decode()
        start=code.index('if(selectedBirth!=null && selectedBirth.has(SolumVfxBirthProgram.Field.MESH_ORIENTATION))')
        end=code.index('boolean initialAxisApplied',start)
        branch=code[start:end]
        if 'if(velocityFrame!=null || hasModule(layer,SolumVfxSystem.ModuleType.ANGULAR_VELOCITY))' not in branch \
                or 'vfx_source_mesh_orientation_facing_update_not_bound' not in branch \
                or 'selectedBirth.writeMappedMeshOrientation' not in branch:
            raise ValueError('CURRENT_QUATERNION_BRANCH_CHANGED_REVIEW_REQUIRED')
        if 'if (Params.FacingMode != MESH_FACING_DEFAULT)' not in ue \
                or 'SRT.Rotation = mul(SRT.Rotation, FacingMat);' not in ue \
                or 'case MESH_FACING_VELOCITY:' not in ue:
            raise ValueError('SOURCE_FACING_COMPOSITION_CHANGED_REVIEW_REQUIRED')
        consumers=[]
        for index,row in enumerate(report.get('current_renderer_property_transport',{}).get('rows',[])):
            if row['source_class']!='/Script/Niagara.NiagaraMeshRendererProperties':continue
            props={p['name']:p['value_ue_text'] for p in row['properties']}
            # Velocity is the precise conflicting current branch reviewed here.
            # Camera modes stay separate, rather than being silently generalized.
            if props.get('FacingMode')=='Velocity' and 'bBindingExistsOnSource=True' in props.get('MeshOrientationBinding',''):
                consumers.append(dict(owner=row['owner'],asset=row['asset'],
                    source_ref='#/current_renderer_property_transport/rows/'+str(index)))
        finding=dict(OWNER='SolumFilamentHeroVfxPresenter indexed source quaternion branch',
            REASON_CODE='SOURCE_QUATERNION_PLUS_VELOCITY_FACING_COMPOSITION_REJECTED',
            INPUT_STATE='Source mesh renderer FacingMode=Velocity and MeshOrientationBinding exists on source',
            EXPECTED='UE particle quaternion composed with current velocity-facing matrix',
            ACTUAL='Current indexed quaternion branch rejects velocityFrame instead of composing both',
            ACTION_TAKEN='RECORD_SHARED_SCOPED_GAP_NO_ENGINE_EDIT_CONTINUE_OTHER_CONTRACTS',
            consumers=consumers,requirement_ids=[
                'REQ::RENDERER_PROPERTY::/Script/Niagara.NiagaraMeshRendererProperties::FacingMode',
                'REQ::RENDERER_PROPERTY::/Script/Niagara.NiagaraMeshRendererProperties::MeshOrientationBinding'],
            source_revision=revision,source_path=str(source),source_sha256=hashlib.sha256(source_raw).hexdigest(),
            current_path=str(current),current_sha256=hashlib.sha256(current_raw).hexdigest(),
            current_condition='Imported indexed mesh, selectedBirth MESH_ORIENTATION plus enabled velocityFrame',
            scope='Reviewed incompatibility in this existing indexed path; NOT measured visual failure or absent functionality in every owner')
        return dict(findings=[finding] if consumers else [],independent_diagnostics=[],execution_credit=False)
    except (OSError,ValueError,UnicodeError,KeyError) as error:
        return dict(findings=[],execution_credit=False,independent_diagnostics=[dict(
            OWNER='INDEXED_FACING_COMPOSITION_REVIEW',REASON_CODE='FACING_COMPOSITION_REVIEW_UNASSESSED',
            INPUT_STATE=str(source),EXPECTED='Pinned source and unchanged reviewed current branch',ACTUAL=str(error),
            ACTION_TAKEN='NO_GAP_CREDIT_CONTINUE_OTHER_CONTRACTS')])


def assess_current_material_closure(report, contract_root):
    """Bounded material breadth pass using the existing importer and lowerer.

    Reuse verified contracts; prepare only missing exact /Game references from
    the same retained Content root. No Editor/cloud/shader binary build. All
    independent materials are diagnosed, and source lowering gets no runtime credit.
    """
    from ueassettool.material import export_material_contract
    from ueassettool.errors import UEAssetError
    from ueassettool.material_functions import expand_functions
    from ueassettool.material_plan import plan_material,source_matches_game_reference
    from ueassettool.material_kernel import compile_material_stages,filament_adaptation_blockers
    from ueassettool.module_graph import _atomic_json
    root=Path(contract_root);documents={};witnesses={};errors={};roots=set();rows=[];identities={}
    document_bytes=0
    ids=[r['stable_id'].split('::',1)[1] for r in report.get('retained_dependency_join',{}).get(
        'requirements',[]) if r['stable_id'].startswith('MATERIAL_CHAIN_OBJECT::')]
    if len(ids)>128:raise ValueError('MATERIAL_REQUIREMENT_BUDGET')
    def address(identity):
        package,dot,name=identity.rpartition('.')
        if not dot or not package.startswith('/Game/') or name!=package.rsplit('/',1)[-1] \
                or any(p in ('','..','.') for p in package[len('/Game/'):].split('/')) \
                or '\\' in package:raise ValueError('MATERIAL_GAME_REFERENCE_REQUIRED:'+identity)
        return package,package[len('/Game/'):]
    # Existing input contracts establish one actual Content root. Names do not.
    for identity in ids:
        try:
            package,relative=address(identity);path=root/(relative+'.material.json')
            if not path.exists():continue
            if path.stat().st_size>4*1024*1024:raise ValueError('MATERIAL_CONTRACT_BUDGET')
            doc=json.loads(path.read_bytes());src=doc.get('source',{})
            if not source_matches_game_reference(doc,identity):raise ValueError('MATERIAL_SOURCE_IDENTITY_CHANGED')
            if not isinstance(src.get('path'),str):raise ValueError('MATERIAL_SOURCE_PATH_INVALID')
            suffix=relative+'.uasset';original=src['path'].replace('\\','/')
            if not original.endswith(suffix):raise ValueError('MATERIAL_CONTENT_ROOT_UNPROVEN')
            roots.add(original[:-len(suffix)])
        except (OSError,ValueError,KeyError,TypeError) as error:errors[identity]=str(error)
    content=Path(next(iter(roots))) if len(roots)==1 else None
    def load(identity):
        nonlocal document_bytes
        if identity in documents:return documents[identity]
        if identity in errors:raise ValueError(errors[identity])
        if len(documents)>=128:raise ValueError('MATERIAL_DEPENDENCY_BUDGET')
        package,relative=address(identity);path=root/(relative+'.material.json')
        if content is None:raise ValueError('MATERIAL_CONTENT_ROOT_NOT_UNIQUE:'+str(len(roots)))
        original=content/(relative+'.uasset')
        if original.stat().st_size>16*1024*1024:raise ValueError('MATERIAL_SOURCE_BYTES_BUDGET')
        digest=hashlib.sha256(original.read_bytes()).hexdigest()
        reused=path.exists()
        if reused:
            if path.stat().st_size>4*1024*1024:raise ValueError('MATERIAL_CONTRACT_BUDGET')
            doc=json.loads(path.read_bytes())
        else:doc=export_material_contract(original)
        if not source_matches_game_reference(doc,identity) or doc['source']['sha256']!=digest:
            raise ValueError('MATERIAL_CONTRACT_SOURCE_BYTES_CHANGED:'+identity)
        size=len(json.dumps(doc,separators=(',',':')).encode())
        if document_bytes+size>16*1024*1024:raise ValueError('MATERIAL_BATCH_DOCUMENT_BYTES_BUDGET')
        document_bytes+=size
        if not reused:
            path.parent.mkdir(parents=True,exist_ok=True);_atomic_json(path,doc)
        documents[identity]=doc
        witnesses[identity]=dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            source_sha256=digest,engine=doc['source']['engine'],reused=reused)
        identities[str(path)]=witnesses[identity]['sha256'];identities[str(original)]=digest
        return doc
    # Discover complete parent/function chains before lowering independent roots.
    pending=list(ids);visited=set();edges=[]
    while pending:
        identity=pending.pop()
        if identity in visited:continue
        visited.add(identity)
        try:
            doc=load(identity);dependencies=[]
            dependencies.extend(i.get('parent',{}).get('object') for i in doc.get('material_instances',[]))
            dependencies.extend(n.get('attributes',{}).get('MaterialFunction',{}).get('object')
                for n in doc.get('graph',{}).get('nodes',[]) if n.get('kind')=='MaterialFunctionCall'
                or n.get('class','').endswith('MaterialExpressionMaterialFunctionCall'))
            for target in sorted({d for d in dependencies if d}):
                edges.append(dict(source=identity,target=target));pending.append(target)
        except (OSError,ValueError,KeyError,TypeError,UEAssetError) as error:errors[identity]=str(error)
    for identity in ids:
        row=dict(id='REQ::MATERIAL_CHAIN_OBJECT::'+identity,source=identity,implementation_credit=False,
            execution_credit=False)
        try:
            doc=load(identity);instances=doc.get('material_instances',[]);instance=None
            if instances:
                if len(instances)!=1:raise ValueError('MATERIAL_INSTANCE_COUNT')
                instance=doc;doc=load(instances[0]['parent']['object'])
            expanded,receipts=expand_functions(doc,instance,contracts=documents.values())
            plan=plan_material(expanded,instance);kernel=compile_material_stages(plan)
            row.update(status=kernel['status'],source_witness=witnesses[identity],
                required_inputs=kernel.get('required_inputs',[]),active_outputs=kernel.get('active_output_slots',[]),
                material_contract=kernel.get('material_contract'),blockers=kernel.get('blockers',[]),
                consumer_requirements=filament_adaptation_blockers(kernel),function_expansion=receipts,
                consumer_requirements_scope='Unsatisfied without explicit binding contracts in this preflight;NOT proof current renderer capability is absent',
                remaining_action='Bind exact inputs/resources/output consumer;source lowering is not current execution')
        except (OSError,ValueError,KeyError,TypeError,UEAssetError) as error:
            row.update(status='UNASSESSED_SOURCE_OR_PLAN',diagnostic=dict(OWNER=identity,
                REASON_CODE='MATERIAL_CLOSURE_NOT_LOWERED',INPUT_STATE=witnesses.get(identity),
                EXPECTED='Exact parent/function closure and current canonical lowerer',ACTUAL=str(error),
                ACTION_TAKEN='NO_ADMISSION_CONTINUE_INDEPENDENT_MATERIALS'))
        rows.append(row)
    library=Path(__file__).resolve().parents[1]/'ue_asset_tool/src/ueassettool'
    for name in ('material.py','material_plan.py','material_functions.py','material_kernel.py','material_lwc.py'):
        path=library/name;identities[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(schema='solum.current-material-closure/v1',rows=rows,input_identities=identities,
        current_credit_allowed=True,
        counts=dict(Counter(r['status'] for r in rows)),documents=list(witnesses.values()),edges=edges,
        source_dependency_failures=[dict(owner=k,reason=v) for k,v in sorted(errors.items())],
        implementation_credit=False,execution_credit=False,
        policy='Source/compiler diagnostics only;no artistic tuning,shader binary build or runtime admission')


def retain_current_material_closure(previous):
    result=dict(previous);diagnostics=[]
    for name,expected in previous.get('input_identities',{}).items():
        try:
            path=Path(name)
            if path.stat().st_size>16*1024*1024:raise ValueError('INPUT_BUDGET')
            if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('INPUT_HASH_CHANGED')
        except (OSError,ValueError) as error:
            diagnostics.append(dict(OWNER=name,REASON_CODE='MATERIAL_PREFLIGHT_REUSE_INVALID',
                INPUT_STATE=expected,EXPECTED='Unchanged source/contract/canonical lowerer',ACTUAL=str(error),
                ACTION_TAKEN='REVOKE_CURRENT_CREDIT_PRESERVE_OLD_DIAGNOSTIC_RECOMPUTE_AFFECTED'))
    result.update(current_credit_allowed=bool(previous.get('input_identities')) and not diagnostics,
        reuse_diagnostics=diagnostics,replay_state='HASH_VERIFIED_SOURCE_LOWERING_NOT_EXECUTION')
    return result


def assess_renderer_conditional_requirements(report, source_root):
    """Exact saved selectors, not a claim that an inactive feature is implemented.

    Keep every fixed requirement ID. Inactive source branches need their selector
    preserved by transport; they do not need a made-up active runtime consumer.
    Unknown/mixed selectors remain visible and never suppress sibling review.
    """
    revision='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    base=Path(source_root)/revision/'Engine/Plugins/FX/Niagara'
    specifications={
        'mesh':('Source/Niagara/Private/NiagaraRendererMeshes.cpp',
            '605f640296048fb67ed235f9a90a437596105545f42d00baeabe1feabdd10a44'),
        'sprite':('Source/Niagara/Private/NiagaraRendererSprites.cpp',
            'bc5d4df03c0c743b02ea6b5b4689099cdf5b0e192a3789f52c50ffe4ff3a62e7'),
        'axis':('Shaders/Private/NiagaraMeshParticleUtils.ush',
            '10d422e5fa85a26beeb156002eefd62f7c1700ae50226147a6cde0e0371721b3')}
    witnesses={};diagnostics=[]
    for key,(relative,expected) in specifications.items():
        path=base/relative
        try:
            if path.stat().st_size>1024*1024:raise ValueError('SOURCE_FILE_BUDGET')
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if digest!=expected:raise ValueError('PINNED_SOURCE_HASH_CHANGED')
            witnesses[key]=dict(path=str(path),sha256=digest,source_revision=revision)
        except (OSError,ValueError) as error:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='SOURCE_RENDERER_BRANCH_UNASSESSED',
                INPUT_STATE=revision,EXPECTED=expected,ACTUAL=str(error),
                ACTION_TAKEN='KEEP_BRANCH_UNASSESSED_CONTINUE_SIBLINGS'))
    rules={}
    for cls,key in (('NiagaraMeshRendererProperties','mesh'),('NiagaraSpriteRendererProperties','sprite')):
        for name in ('MinCameraDistance','MaxCameraDistance'):
            rules[(cls,name)]=('bEnableCameraDistanceCulling',('False',),('True',),key)
        rules[(cls,'CustomSortingBinding')]=('SortMode',('None','ViewDepth','ViewDistance'),
            ('CustomAscending','CustomDecending'),key)
    for name in ('LockedAxis','LockedAxisSpace'):
        rules[('NiagaraMeshRendererProperties',name)]=('bLockedAxisEnable',('False',),('True',),'axis')
    properties=report.get('current_renderer_property_transport',{})
    renderer_by_owner={r['owner']:r for r in properties.get('rows',[])}
    rows=[]
    for requirement in properties.get('requirement_rows',[]):
        identity=requirement['id'];parts=identity.split('::')
        if len(parts)<3:continue
        rule=rules.get((parts[-2].rsplit('.',1)[-1],parts[-1]))
        if not rule:continue
        selector,inactive,active,key=rule;consumers=[]
        for consumer in requirement.get('consumers',[]):
            owner=consumer.get('owner');source=renderer_by_owner.get(owner,{})
            values=[p['value_ue_text'] for p in source.get('properties',[]) if p['name']==selector]
            value=values[0] if len(values)==1 else None
            state=('UNASSESSED' if key not in witnesses else 'SOURCE_INACTIVE' if value in inactive
                else 'SOURCE_ACTIVE' if value in active else 'UNASSESSED')
            consumers.append(dict(owner=owner,selector=selector,source_value=value,state=state,
                source_property_ref=consumer,source_witness=witnesses.get(key)))
        states={c['state'] for c in consumers}
        state=('SOURCE_INACTIVE' if states=={'SOURCE_INACTIVE'} else
            'SOURCE_ACTIVE_OR_MIXED' if states and 'UNASSESSED' not in states else 'UNASSESSED')
        rows.append(dict(id=identity,state=state,consumers=consumers,
            source_only=True,implementation_credit=False,execution_credit=False,
            remaining_action='Preserve exact disabled selector at current transport; no active consumer required'
                if state=='SOURCE_INACTIVE' else 'Assess selected branches/current typed consumer',
            meaning='Source branch selection only; fixed membership and implementation acceptance unchanged'))
    return dict(schema='solum.renderer-conditional-requirements/v1',rows=rows,
        counts=dict(Counter(r['state'] for r in rows)),source_witnesses=witnesses,
        independent_diagnostics=diagnostics,implementation_credit=False,execution_credit=False)


def assess_renderer_property_transport(report, cache, bindings=()):
    """Recover all selected renderer property values from the EXISTING export.

    An old summary can retain property names while dropping their values. That
    is an extraction/transport boundary, not proof that the engine lacks the
    corresponding behavior. Never count these source witnesses as execution.
    Read each selected package once and continue after independent failures.
    """
    rows=[];diagnostics=[];requirements={};packages=[]
    binding_owners={}
    for binding in bindings:
        binding_owners.setdefault(binding.get('owner'),[]).append(binding)
    selected=report.get('saved_system_resources',{}).get('systems',[])
    try:
        manifest_raw=(Path(cache)/'manifest.json').read_bytes()
        manifest=json.loads(manifest_raw)
        if manifest.get('schema')!=2 or not isinstance(manifest.get('files'),dict):
            raise ValueError('SOURCE_CACHE_MANIFEST_SCHEMA_CHANGED')
    except (OSError,ValueError,TypeError) as error:
        return dict(rows=[],requirement_rows=[],packages=[],execution_credit=False,
            independent_diagnostics=[dict(OWNER=str(cache),REASON_CODE='RENDERER_PROPERTY_CACHE_REJECTED',
                INPUT_STATE='SELECTED_RENDERERS',EXPECTED='Existing Editor export manifest',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_REQUIREMENTS_UNASSESSED_NO_EXPORT')])
    for system in selected:
        asset=system['asset'];package=asset.split('.',1)[0]
        relative='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
        path=Path(cache)/relative
        try:
            entry=manifest['files'].get(relative)
            if not isinstance(entry,dict):raise ValueError('PACKAGE_NOT_IN_EXPORT_MANIFEST')
            if path.stat().st_size!=entry.get('compact_bytes') or path.stat().st_size>2*1024*1024:
                raise ValueError('CACHE_BYTES_CHANGED_OR_OVER_BUDGET')
            raw=path.read_bytes()
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) if raw.startswith(b'\x1f\x8b') else io.BytesIO(raw) as stream:
                decoded=stream.read(16*1024*1024+1)
            if len(decoded)>16*1024*1024:raise ValueError('DECODED_PACKAGE_OVER_BUDGET')
            packet=json.loads(decoded)
            if packet.get('package')!=package or packet.get('status')!='EXPORTED':
                raise ValueError('EXPORTED_PACKAGE_IDENTITY_CHANGED')
            by_path={}
            for obj in packet.get('objects',[]):
                if 'RendererProperties' not in obj.get('class',''):continue
                # Export uses the UObject subobject separator; thin summaries
                # flatten that separator. Canonicalize ONLY the selected root.
                owner=obj.get('path','').replace(asset+':',asset+'.',1)
                by_path.setdefault(owner,[]).append(obj)
            package_ref=len(packages)
            packages.append(dict(asset=asset,path=str(path),sha256=hashlib.sha256(raw).hexdigest(),
                manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                original_export_sha256=entry.get('source_sha256'),archive_sha256=manifest.get('source_sha256'),
                package_dirty_after_load=packet.get('package_dirty_after_load'),
                package_saved=packet.get('package_saved'),
                scope='Existing Editor loaded-object values/defaults; NOT re-saved asset or runtime execution'))
            for renderer in system.get('selected_renderer_dependencies',[]):
                owner=renderer['object'];matches=by_path.get(owner,[])
                if len(matches)!=1:
                    diagnostics.append(dict(OWNER=owner,REASON_CODE='RENDERER_EXPORTED_OWNER_NOT_UNIQUE',
                        INPUT_STATE=asset,EXPECTED='One exact selected renderer object',ACTUAL=len(matches),
                        ACTION_TAKEN='KEEP_THIS_OWNER_UNASSESSED_CONTINUE_SIBLINGS'))
                    continue
                obj=matches[0];properties=obj.get('properties',[])
                if not isinstance(properties,list) or any(not isinstance(p,dict) or not isinstance(p.get('name'),str)
                    or not isinstance(p.get('value_ue_text'),str) for p in properties):
                    diagnostics.append(dict(OWNER=owner,REASON_CODE='RENDERER_EXPORTED_PROPERTIES_INVALID',
                        INPUT_STATE=obj.get('path'),EXPECTED='Typed named source property values',
                        ACTUAL='MALFORMED_PROPERTIES',ACTION_TAKEN='KEEP_THIS_OWNER_UNASSESSED_CONTINUE_SIBLINGS'))
                    continue
                index=len(rows)
                current= binding_owners.get(owner,[])
                controls={'FacingMode':'facing_mode','Alignment':'alignment','SortMode':'sort_mode'}
                control_values={p['name']:p['value_ue_text'] for p in properties if p['name'] in controls}
                rows.append(dict(owner=owner,asset=asset,source_class=obj['class'],
                    export_object=obj['path'],package_ref=package_ref,properties=properties,
                    retained_summary_fields=sorted(renderer),
                    full_serialized_property_map_absent=bool(renderer.get('serialized_property_names')) and not any(
                        renderer.get(k) for k in ('mesh_serialized_bindings','component_serialized_bindings','sprite_serialized_bindings')),
                    supplied_binding_count=len(current),
                    supplied_binding_state='UNIQUE_PACKET' if len(current)==1 else
                        'PACKET_NOT_SUPPLIED' if not current else 'AMBIGUOUS_PACKETS',
                    source_controls=control_values,
                    controls_not_carried_by_supplied_packet=[name for name in sorted(control_values)
                        if len(current)==1 and controls[name] not in current[0]],
                    transport_scope='Supplied packet only; alternate geometry/current providers still require reconciliation',
                    status='SOURCE_VALUES_RECOVERED_CURRENT_CONSUMER_NOT_CERTIFIED',execution_credit=False))
                for prop in properties:
                    identity='REQ::RENDERER_PROPERTY::'+obj['class']+'::'+prop['name']
                    requirements.setdefault(identity,[]).append(dict(owner=owner,
                        source_ref='#/current_renderer_property_transport/rows/'+str(index),
                        property=prop['name'],value_ue_text=prop['value_ue_text'],type=prop.get('type'),
                        array_index=prop.get('array_index')))
        except (OSError,ValueError,TypeError,KeyError,EOFError) as error:
            diagnostics.append(dict(OWNER=asset,REASON_CODE='RENDERER_PROPERTY_PACKAGE_REJECTED',
                INPUT_STATE=str(path),EXPECTED='Bounded retained matching source export',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_THIS_PACKAGE_UNASSESSED_CONTINUE_SIBLINGS'))
    ids={r['id'] for r in report.get('completion_ledger',{}).get('items',[])}
    return dict(schema='solum.renderer-property-transport-assessment/v1',rows=rows,packages=packages,
        requirement_rows=[dict(id=k,consumers=v,current_implementation='UNASSESSED',execution_credit=False)
            for k,v in sorted(requirements.items()) if k in ids],
        recovered_renderers=len(rows),expected_renderers=sum(len(s.get('selected_renderer_dependencies',[])) for s in selected),
        supplied_binding_counts=dict(Counter(r['supplied_binding_state'] for r in rows)),
        control_transport_missing_counts=dict(Counter(name for r in rows for name in r['controls_not_carried_by_supplied_packet'])),
        independent_diagnostics=diagnostics,execution_credit=False,
        policy='Property values are source witnesses only; serialized branches require selection and current consumer proof; no inferred missing engine feature')


def assess_saved_system_resources(join):
    """Sequential exact cached summary projection for ALL selected systems.

    This broadens resource/input inventory without decoding assets or loading
    the large source ledger. Serialized imports remain candidates, not silently
    promoted active work. Missing/corrupt summaries never suppress siblings.
    """
    results=[];diagnostics=[]
    for system in join.get('systems',[]):
        try:
            path=Path(system.get('source_summary') or '')
            if not path.is_file() or path.stat().st_size>16*1024*1024:
                raise ValueError('SAVED_SUMMARY_MISSING_OR_OVER_BUDGET')
            raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
            changed=digest!=system.get('source_summary_sha256')
            summary=json.loads(raw)
            if summary.get('source',{}).get('sha256')!=system['source_sha256']:
                raise ValueError('SAVED_SUMMARY_SOURCE_IDENTITY_CHANGED')
            if changed:
                diagnostics.append(dict(OWNER=system['asset'],REASON_CODE='SAVED_SUMMARY_HASH_CHANGED',
                    INPUT_STATE=system.get('source_summary'),EXPECTED=system.get('source_summary_sha256'),
                    ACTUAL=digest,ACTION_TAKEN='RETAIN_CANDIDATE_FOR_INVENTORY_ONLY_NO_ADMISSION'))
            relationship_review=None
            if summary.get('schema')=='solum.niagara-translation-summary/v2':
                from ueassettool.effect_matrix import _active_row
                fresh=_active_row({'pack':'SELECTED_PARENT','object':system['asset'],
                    'source_sha256':system['source_sha256']},summary)
                fields=('function','version','stage','emitter')
                def signatures(calls):
                    return sorted([tuple(str(c.get(k)) for k in fields) for c in calls])
                relationship_review=dict(
                    calls_unchanged=signatures(fresh['calls'])==signatures(system.get('calls',[])),
                    owners_unchanged=fresh['owners']==system.get('emitter_stage_owners',[]),
                    renderer_classes_unchanged=fresh['renderer_classes']==system.get('renderer_classes',{}),
                    current_stage_failures=fresh['stage_failures'],
                    old_decoder_fingerprint=system.get('matrix_decoder_fingerprint'),
                    current_decoder_fingerprint=summary.get('matrix_decoder_fingerprint'),
                    scope='Active relationships only;NOT all summary fields or runtime parity')
            selected={o['emitter'] for o in system.get('emitter_stage_owners',[])}
            emitters=[e for e in summary.get('emitters',[]) if e.get('object') in selected]
            renderers=[r for r in summary.get('renderers',[]) if
                any(r.get('object','').startswith(e+'.') for e in selected)]
            results.append(dict(asset=system['asset'],source=summary['source'],summary_sha256=digest,
                selected_emitter_defaults=emitters,selected_renderer_dependencies=renderers,
                serialized_dependency_candidates=summary.get('game_dependencies',[]),
                state=('CANDIDATE_CHANGED_SUMMARY_NOT_ADMITTED' if changed else
                    'SOURCE_IDENTIFIED_RESOURCES_CURRENT_BINDING_REVIEW_REQUIRED'),
                admitted=False,source_root_identity_matches=True,
                retained_relationship_review=relationship_review,
                current_input_obligations=['Current selected instance transforms/view/time/RNG/history',
                    'Source-selected particle/DI/material parameters and actual output consumers'],
                serialized_import_policy='Candidates only;resolve actual selected use before requiring execution'))
        except (OSError,ValueError,TypeError,KeyError) as error:
            diagnostics.append(dict(OWNER=system['asset'],REASON_CODE='SAVED_SYSTEM_RESOURCE_ASSESSMENT_REJECTED',
                INPUT_STATE=system.get('source_summary'),EXPECTED='Exact bounded saved source summary',
                ACTUAL=str(error),ACTION_TAKEN='QUARANTINE_THIS_SUMMARY_CONTINUE_SIBLINGS'))
    return dict(schema='solum.parent-source-resource-breadth/v1',systems=results,
        independent_diagnostics=diagnostics,baseline_certified=False,
        coverage='All selected retained matrix systems;recursive material/function/current input closure still explicit')


def assess_controller_receipts(parent_report, paths, actor_digest):
    """Reuse exact decoded-document -> raw-asset hash bridge, without rerun.

    GPU/CPU receipts have controlled current inputs and zero rendered frames;
    these scopes remain explicit and never close material/whole-parent parity.
    """
    assets={r['asset'] for r in parent_report['systems']};rows=[];diagnostics=[]
    if len(paths)>32:raise ValueError('CONTROLLER_RECEIPT_INPUT_BUDGET')
    for path in paths:
        try:
            if path.stat().st_size>1024*1024:raise ValueError('CONTROLLER_RECEIPT_BYTES_BUDGET')
            raw=path.read_bytes();receipt=json.loads(raw)
            metadata=json.loads((path.parent/'decoded_source_meta.json').read_bytes())
            if (receipt.get('status')!='PASS' or receipt.get('actor_sha256')!=actor_digest
                    or receipt.get('gate')!='SOURCE_CONTROLLER_NATIVE_ATOMIC_BIND'
                    or receipt.get('backend')!='VULKAN'):
                raise ValueError('CONTROLLER_RECEIPT_STATUS_OR_ACTOR_IDENTITY')
            asset_matches=[r['asset'] for r in parent_report['systems']
                if r['asset'] in assets and r.get('source_sha256')==metadata.get('source_sha256')]
            # assess_parent roots carry source identity via the retained join,
            # so callers pass its full system records rather than infer names.
            if len(asset_matches)!=1:raise ValueError('CONTROLLER_RAW_ASSET_NOT_UNIQUE')
            system=next(r for r in parent_report['systems'] if r['asset']==asset_matches[0])
            expected_stages={o.get('stages',{}).get('spawn_script') for o in system.get('emitter_stage_owners',[])}
            actual_stages={r.get('source_particle_stage') for r in receipt.get('emission_receipts',[])}
            if (None in expected_stages or actual_stages!=expected_stages
                    or len(receipt.get('emission_receipts',[]))!=len(expected_stages)
                    or receipt.get('emitter_controllers_bound')!=len(expected_stages)):
                raise ValueError('CONTROLLER_SELECTED_STAGE_SCOPE_CHANGED')
            decoded=path.parent/'decoded_source.json';hasher=hashlib.sha256()
            with decoded.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):hasher.update(block)
            decoded_digest=hasher.hexdigest()
            if decoded_digest!=metadata.get('decoded_sha256') or decoded_digest!=receipt.get('source_sha256'):
                raise ValueError('CONTROLLER_DECODED_DOCUMENT_IDENTITY_CHANGED')
            rows.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),
                asset=asset_matches[0],raw_asset_sha256=metadata['source_sha256'],
                decoded_document_sha256=decoded_digest,actor_sha256=actor_digest,
                status='RETAINED_IDENTIFIED_SCOPED_EXECUTION',receipt=receipt,
                interpretation='Controlled source controller/body execution only;UE_parity/rendered_frames retained;not current whole-parent admission'))
        except (OSError,ValueError,TypeError,KeyError) as error:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='CONTROLLER_RECEIPT_JOIN_REJECTED',
                INPUT_STATE='RETAINED_PARENT_RECEIPT',EXPECTED='Exact actor/decoded/raw identity bridge',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_OTHER_RECEIPTS'))
    return dict(schema='solum.parent-retained-controller-receipts/v1',receipts=rows,
        independent_diagnostics=diagnostics,full_parent_certified=False)


def assess_prepared_material_programs(paths):
    """Check all independent saved ordinary/paired program artifacts, no compile.

    Compilation/cache bytes are reusable preparation, not runtime binding or
    source-material parity. Preserve blocked siblings in this same inventory.
    """
    rows=[];diagnostics=[]
    if len(paths)>32:raise ValueError('PROGRAM_PACKET_INPUT_BUDGET')
    for path in paths:
        try:
            if path.stat().st_size>4*1024*1024:raise ValueError('PROGRAM_PACKET_BYTES_BUDGET')
            raw=path.read_bytes();packet=json.loads(raw)
            if not isinstance(packet,dict):raise ValueError('PROGRAM_PACKET_OBJECT_REQUIRED')
            packets=[('ORDINARY',packet)]
            for role,key in [('COLOR','source_distortion_color_preparation'),
                             ('AUXILIARY','source_distortion_preparation'),
                             ('RESOLVE','source_distortion_resolve')]:
                if key in packet:packets.append((role,packet[key]))
            for role,prepared in packets:
                if not isinstance(prepared,dict):
                    diagnostics.append(dict(OWNER=str(path),REASON_CODE='PROGRAM_ROLE_PACKET_REJECTED',
                        INPUT_STATE=role,EXPECTED='Prepared program object',ACTUAL=type(prepared).__name__,
                        ACTION_TAKEN='QUARANTINE_ROLE_CONTINUE_SIBLINGS'))
                    continue
                entries=prepared.get('programs',[])
                if not isinstance(entries,list):
                    diagnostics.append(dict(OWNER=str(path),REASON_CODE='PROGRAM_ROLE_LIST_REJECTED',
                        INPUT_STATE=role,EXPECTED='Program list',ACTUAL=type(entries).__name__,
                        ACTION_TAKEN='QUARANTINE_ROLE_CONTINUE_SIBLINGS'))
                    continue
                for program in entries:
                    if not isinstance(program,dict):
                        diagnostics.append(dict(OWNER=str(path),REASON_CODE='PROGRAM_ROW_REJECTED',
                            INPUT_STATE=role,EXPECTED='Program object',ACTUAL=type(program).__name__,
                            ACTION_TAKEN='QUARANTINE_ROW_CONTINUE_SIBLINGS'))
                        continue
                    row={k:program.get(k) for k in ('id','status','source_material','binary_path',
                                                  'binary_sha256','reason_codes','source_path','source_sha256')}
                    row.update(role=role,packet=str(path),packet_sha256=hashlib.sha256(raw).hexdigest(),
                        artifact_verified=False,shader_source_verified=False,runtime_certified=False)
                    if program.get('status')=='COMPILED_HOST_ONLY':
                        try:
                            binary=Path(program['binary_path']);hasher=hashlib.sha256()
                            if binary.stat().st_size>32*1024*1024:raise ValueError('PROGRAM_BINARY_BYTES_BUDGET')
                            with binary.open('rb') as stream:
                                for block in iter(lambda:stream.read(1024*1024),b''):hasher.update(block)
                            if hasher.hexdigest()!=program.get('binary_sha256'):
                                raise ValueError('PREPARED_PROGRAM_BINARY_HASH_CHANGED')
                            row['artifact_verified']=True
                        except (OSError,ValueError,TypeError,KeyError) as error:
                            diagnostics.append(dict(OWNER=program.get('id'),REASON_CODE='PROGRAM_ARTIFACT_REJECTED',
                                INPUT_STATE=program.get('binary_path'),EXPECTED=program.get('binary_sha256'),
                                ACTUAL=str(error),ACTION_TAKEN='NO_PROGRAM_ADMISSION_CONTINUE_SIBLINGS'))
                        if program.get('source_path'):
                            try:
                                source=Path(program['source_path'])
                                if source.stat().st_size>4*1024*1024:
                                    raise ValueError('PROGRAM_SHADER_BYTES_BUDGET')
                                if hashlib.sha256(source.read_bytes()).hexdigest()!=program.get('source_sha256'):
                                    raise ValueError('PREPARED_SHADER_SOURCE_HASH_CHANGED')
                                row['shader_source_verified']=True
                            except (OSError,ValueError,TypeError) as error:
                                diagnostics.append(dict(OWNER=program.get('id'),
                                    REASON_CODE='PROGRAM_SHADER_SOURCE_REJECTED',
                                    INPUT_STATE=program.get('source_path'),EXPECTED=program.get('source_sha256'),
                                    ACTUAL=str(error),ACTION_TAKEN='NO_CURRENT_SHADER_CREDIT_CONTINUE_SIBLINGS'))
                    rows.append(row)
        except (OSError,ValueError,TypeError,KeyError) as error:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='PROGRAM_PACKET_REJECTED',
                INPUT_STATE='RETAINED_PROGRAMS',EXPECTED='Bounded saved programs packet',ACTUAL=str(error),
                ACTION_TAKEN='QUARANTINE_PACKET_CONTINUE_SIBLINGS'))
    return dict(schema='solum.parent-retained-material-programs/v1',programs=rows,
        independent_diagnostics=diagnostics,full_material_parity=False)


def assess_current_owner_inventory(join, repo_root):
    """One cold breadth pass over every retained requirement, never first-error exit.

    File identity/existing owner are transport facts, not semantic parity. Keep
    unreviewed requirements and external closure boundaries in the same output.
    Read each bounded current source once, rather than once per requirement.
    """
    java='apps/engine/src/main/java/com/solum/engine/vfx/'
    owners={
        'LIFECYCLE_SCHEDULER':[(java+'SolumVfxRuntime.java','SourceEmitterStep')],
        'PARTICLE_PROGRAM':[(java+'SolumVfxRuntime.java','SourceParticleStep'),
                            (java+'SolumVfxBirthProgram.java','execute'),
                            ('tools/ue_asset_tool/src/ueassettool/module_eval.py','evaluate_graph')],
        'OWNER_WORLD':[(java+'SolumVfxRuntime.java','BoundOwnerExecution'),
                       (java+'SolumFilamentVfxComponentTree.java','SourceComponent')],
        'NATIVE_DATA':[(java+'SolumVfxImportedSemanticAdapter.java','nativeCurveLookup'),
                       (java+'SolumVfxBirthProgram.java','NATIVE_CURVE'),
                       ('tools/ue_asset_tool/src/ueassettool/module_eval.py','FastMatrixToQuaternion')],
        'MATERIAL_PROGRAM':[(java+'SolumFilamentHeroVfxPresenter.java','PreparedMaterialProvider'),
                            ('tools/ue_asset_tool/src/ueassettool/material_kernel.py','')],
        'RENDERER_RESOURCES':[(java+'SolumFilamentHeroVfxPresenter.java',''),
                              ('tools/ue_asset_tool/src/ueassettool/resource_plan.py','')]}
    cached={};rows=[];diagnostics=[]
    for requirement in join.get('requirements',[]):
        references=[]
        for path,symbol in owners.get(requirement.get('family'),[]):
            if path not in cached:
                try:
                    candidate=repo_root/path
                    if candidate.stat().st_size>2*1024*1024:
                        raise ValueError('CURRENT_SOURCE_FILE_BUDGET')
                    raw=candidate.read_bytes()
                    cached[path]=(raw,hashlib.sha256(raw).hexdigest(),None)
                except (OSError,ValueError) as error:cached[path]=(b'',None,str(error))
            raw,digest,error=cached[path]
            present=error is None and (not symbol or symbol.encode() in raw)
            references.append(dict(path=path,symbol=symbol,sha256=digest,available=present))
            if not present:
                diagnostics.append(dict(OWNER=path,REASON_CODE='CURRENT_OWNER_REFERENCE_UNAVAILABLE',
                    INPUT_STATE=requirement['stable_id'],EXPECTED=symbol or 'Readable current source',
                    ACTUAL=error or 'Symbol not found',
                    ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_SIBLINGS'))
        rows.append(dict(stable_id=requirement['stable_id'],family=requirement.get('family'),
            affected_assets=requirement['affected_assets'],source_rule_sha256=requirement.get('source_rule_sha256'),
            current_code_owners=references,
            retained_implementation=requirement.get('prior_implementation'),
            retained_implementation_evidence=requirement.get('prior_implementation_evidence'),
            retained_current_binding=requirement.get('prior_current_binding'),
            retained_binding_reason=requirement.get('prior_binding_reason'),
            retained_device_execution=requirement.get('prior_device_execution'),
            retained_parity=requirement.get('prior_parity'),
            assessment='UNASSESSED_REQUIREMENT_LEVEL_CURRENT_BINDING_AND_SOURCE_PARITY',
            remaining_action='Join exact requirement semantics/prior proof to actual current instance consumer',
            closure_criterion='Source/version identity plus required inputs/order/lifetime and actual consumer evidence',
            closed=False))
    return dict(schema='solum.parent-current-owner-inventory/v1',requirements=rows,
        retained_requirement_count=len(rows),source_files_read=len(cached),
        independent_diagnostics=diagnostics,baseline_certified=False,user_progress=None,
        unrepresented_boundaries=join.get('remaining_baseline_checks',[]),
        policy='All retained requirements assessed for code location;symbol existence is NOT implementation parity')


def assess_nested_owner_dependencies(owner_assessment, audit):
    """Join all discovered Blueprint class/function roots to retained Stage2 data.

    Both merged/original serialized nodes remain conditional until selected
    compiled identity is checked. Never double execute the two representations.
    """
    pending=set()
    for operation in owner_assessment.get('operations',[]):
        reference=operation.get('source_function_reference') or ''
        pending.update(match.split('.',1)[0] for match in re.findall(r'/Game/[^\s\'\"]+',reference))
        for dep in operation.get('source_object_dependencies',[]):
            resource=dep['resource']
            if resource.endswith('_C') and dep['selection']=='SOURCE_DEFAULT':
                pending.add(resource.split('.',1)[0])
    seen=set();items=[]
    while pending:
        package=min(pending);pending.remove(package)
        if package in seen:continue
        seen.add(package);nodes=audit.get('blueprints',{}).get(package)
        if nodes is None:
            items.append(dict(package=package,state='RETAINED_SOURCE_JOIN_REQUIRED',nodes=[],
                remaining_action='Find later retained class/default/program evidence;not new Editor export by default'))
            continue
        refs=[]
        for node in nodes:
            props=node.get('semantic_properties',{})
            ref=props.get('FunctionReference',{}).get('value_ue_text')
            refs.append(dict(node=node.get('path'),node_class=node.get('class'),function_reference=ref,
                inventory_state=node.get('inventory_state'),
                input_pins=[{'identity':p.get('guid'),'name':p.get('name'),
                    'links':p.get('linked_owner_pin_guids',[]),'typed_join':p.get('typed_join')}
                    for p in node.get('pins',[]) if p.get('direction')=='INPUT']))
            pending.update(match.split('.',1)[0] for match in re.findall(r'/Game/[^\s\'\"]+',ref or '')
                           if match.split('.',1)[0] not in seen)
        items.append(dict(package=package,state='RETAINED_CONDITIONAL_NODES_NOT_CURRENT_EXECUTION_PROOF',
            nodes=refs,remaining_action='Reuse exact selected source proof and join canonical execution/material/world consumer'))
    return dict(schema='solum.parent-nested-owner-join/v1',dependencies=items,
        baseline_certified=False,policy='Full discovered nested roots;missing root does not suppress siblings;conditional nodes not active proof')


def completion_worklist(coverage):
    """Preserve the already accepted 17-step foundation/integration baseline.

    These are unweighted completion milestones, never time/visual estimates.
    Reused PASS retains its original scope; final selected-execution and video
    gates are required to close the effect. No prepared-program count promotes
    an open material or runtime gate.
    """
    prior=coverage.get('pre_video_checklist',{})
    gates=prior.get('gates',[])
    if len(gates)!=prior.get('total') or len({r.get('id') for r in gates})!=len(gates):
        raise ValueError('COMPLETION_BASELINE_IDENTITY_OR_COUNT_INVALID')
    items=[]
    for gate in gates:
        status=gate.get('status','UNASSESSED')
        closed=status in ('PASS_HOST_METADATA','PASS_HOST','PASS_HOST_API_NOT_GPU',
                          'PASS_DEVICE_SCOPED_MOBILE_CONSUMER')
        items.append(dict(stable_id=gate['id'],closed=closed,
            status='REUSED_ACCEPTED_SHARED_PREREQUISITE' if closed else 'OPEN_ULTIMATE_INTEGRATION',
            original_evidence_status=status,original_evidence_scope=gate.get('does_not_certify'),
            source='stage3_runtime_coverage.pre_video_checklist.gates',
            closure_scope='ORIGINAL_SHARED_PREREQUISITE' if closed else 'FULL_SELECTED_PARENT_REQUIRED'))
    closed=sum(row['closed'] for row in items)
    if closed!=prior.get('passed'):
        raise ValueError('COMPLETION_BASELINE_PRIOR_PASS_COUNT_DIVERGED')
    return dict(schema='solum.ultimate-completion-worklist/v1',revision='20261007_RETAINED17_V1',
        ultimate_baseline_certified=False,ultimate_progress=None,
        progress_scope='LEGACY_SHARED_PREREQUISITES_ONLY_NOT_FULL_ULTIMATE',
        phase='SHARED_FOUNDATION_THEN_FULL_ULTIMATE_INTEGRATION',items=items,
        closed=closed,total=len(items),remaining=len(items)-closed,
        percent=round(100*closed/len(items),2) if items else None,
        measure='UNWEIGHTED_ACCEPTED_MILESTONES_NOT_ELAPSED_EFFORT_OR_VISUAL_QUALITY',
        denominator_policy='Reuse original17;new mandatory milestone requires explicit revision.',
        full_ultimate_ready=all(row['closed'] for row in items) and bool(items))


def iter_saved_audit_rows(path):
    """Read the known pretty-printed audit cache one row at a time.

    Do not json.load the 29MiB all-50 report on a memory-constrained phone.
    A changed serialization format is an explicit input failure, not guessed
    extraction. This reads a retained diagnostic cache, not UE asset data.
    """
    if path.stat().st_size>64*1024*1024:raise ValueError('SEMANTIC_AUDIT_FILE_BUDGET')
    decoder=json.JSONDecoder();buffer='';found=False
    with path.open(encoding='utf-8') as stream:
        while not found:
            block=stream.read(64*1024)
            if not block:raise ValueError('SEMANTIC_AUDIT_ROWS_FORMAT_CHANGED')
            buffer+=block
            marker=re.search(r'\n  "rows":\s*\[',buffer)
            if marker:
                buffer=buffer[marker.end():];found=True
            elif len(buffer)>1024*1024:
                raise ValueError('SEMANTIC_AUDIT_HEADER_BUDGET')
        while True:
            buffer=buffer.lstrip()
            if buffer.startswith(']'):return
            if buffer.startswith(','):buffer=buffer[1:].lstrip()
            try:
                row,end=decoder.raw_decode(buffer)
            except json.JSONDecodeError:
                block=stream.read(256*1024)
                if not block:raise ValueError('SEMANTIC_AUDIT_ROW_TRUNCATED')
                buffer+=block
                if len(buffer)>8*1024*1024:raise ValueError('SEMANTIC_AUDIT_ROW_BUDGET')
                continue
            # Typed row validation belongs to the per-row consumer so one
            # malformed-but-delimited value cannot hide valid later siblings.
            yield row
            buffer=buffer[end:]


def assess_retained_semantic_audit(join,path):
    """Reuse every selected renderer's old findings without reviving stale gaps."""
    selected={s['asset']:s for s in join.get('systems',[])}
    rows=[];diagnostics=[];seen=set();ambiguous=set()
    try:
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
        packet_sha=digest.hexdigest()
        for index,row in enumerate(iter_saved_audit_rows(path)):
            if not isinstance(row,dict) or not isinstance(row.get('effect'),str):
                diagnostics.append(dict(OWNER=str(path),REASON_CODE='SEMANTIC_AUDIT_ROW_INVALID',
                    INPUT_STATE=index,EXPECTED='Typed effect identity',ACTUAL='Malformed row identity',
                    ACTION_TAKEN='QUARANTINE_ROW_CONTINUE_SIBLINGS'))
                continue
            asset=row.get('effect')
            if asset not in selected:continue
            source=selected[asset]
            if asset in seen:
                ambiguous.add(asset)
                diagnostics.append(dict(OWNER=asset,REASON_CODE='SEMANTIC_AUDIT_SELECTED_ROW_DUPLICATE',
                    INPUT_STATE=index,EXPECTED='One exact selected source row',ACTUAL='Duplicate source identity',
                    ACTION_TAKEN='QUARANTINE_ALL_MATCHING_ROWS_CONTINUE_INDEPENDENT_ASSETS'))
                continue
            seen.add(asset)
            if not isinstance(row.get('renderers',[]),list) or any(
                    not isinstance(r,dict) for r in row.get('renderers',[])):
                ambiguous.add(asset)
                diagnostics.append(dict(OWNER=asset,REASON_CODE='SEMANTIC_AUDIT_RENDERER_ROWS_INVALID',
                    INPUT_STATE=index,EXPECTED='Independent renderer objects',ACTUAL='Malformed renderer list',
                    ACTION_TAKEN='QUARANTINE_ASSET_CONTINUE_INDEPENDENT_ASSETS'))
                continue
            exact=row.get('source_sha256')==source.get('source_sha256')
            summary_matches=row.get('source_summary_sha256')==source.get('source_summary_sha256')
            if not exact:
                diagnostics.append(dict(OWNER=asset,REASON_CODE='SEMANTIC_AUDIT_SOURCE_HASH_CHANGED',
                    INPUT_STATE=row.get('source_sha256'),EXPECTED=source.get('source_sha256'),
                    ACTUAL='Retained audit belongs to another source',
                    ACTION_TAKEN='KEEP_HISTORICAL_NO_GAP_ADMISSION_CONTINUE_SIBLINGS'))
            rows.append(dict(asset=asset,packet=str(path),packet_sha256=packet_sha,
                source_identity_matches=exact,retained_summary_identity_matches=summary_matches,
                state='HISTORICAL_REQUIREMENT_REVIEW_NOT_CURRENT_GAP_PROOF',
                renderers=row.get('renderers',[]),
                retained_source_graph_closure=row.get('source_graph_closure'),
                retained_material_execution=row.get('material_execution'),
                retained_visual_parity=row.get('visual_parity'),
                missing_action='Compare retained independent checks to current owners/proofs;do not repeat source audit'))
    except (OSError,ValueError,TypeError) as error:
        diagnostics.append(dict(OWNER=str(path),REASON_CODE='RETAINED_SEMANTIC_AUDIT_INPUT_REJECTED',
            INPUT_STATE='ALL_SELECTED_SYSTEMS',EXPECTED='Bounded saved diagnostic rows',ACTUAL=str(error),
            ACTION_TAKEN='KEEP_OTHER_PACKET_ASSESSMENTS_CONTINUE_SIBLINGS'))
    rows=[r for r in rows if r['asset'] not in ambiguous]
    represented={r['asset'] for r in rows}
    return dict(schema='solum.parent-retained-semantic-audit/v1',systems=rows,
        unrepresented_systems=sorted(set(selected)-represented),independent_diagnostics=diagnostics,
        policy='Old blockers/current code reconciliation required;no runtime or visual credit')


def read_binding_inputs(paths):
    """One bad file/row cannot suppress the other system binding inventories."""
    bindings=[];provenance=[];diagnostics=[]
    if len(paths)>32:raise ValueError('BINDING_INPUT_COUNT_BUDGET')
    for path in paths:
        try:
            if path.stat().st_size>16*1024*1024:raise ValueError('BINDING_INPUT_BYTES_BUDGET')
            raw=path.read_bytes()
            provenance.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()))
            packet=json.loads(raw)
            if not isinstance(packet,dict) or not isinstance(packet.get('bindings'),list):
                raise ValueError('BINDING_PACKET_LIST_REQUIRED')
            if len(packet['bindings'])>4096:raise ValueError('BINDING_ROW_COUNT_BUDGET')
            for index,row in enumerate(packet['bindings']):
                if (not isinstance(row,dict) or not isinstance(row.get('owner'),str)
                        or not isinstance(row.get('requirement_assessments',[]),list)
                        or any(not isinstance(item,dict) for item in row.get('requirement_assessments',[]))):
                    diagnostics.append(dict(OWNER=str(path),REASON_CODE='BINDING_ROW_REJECTED',
                        INPUT_STATE=index,EXPECTED='Typed owner and independent assessment objects',
                        ACTUAL='Malformed retained binding',
                        ACTION_TAKEN='QUARANTINE_ROW_CONTINUE_SIBLINGS'))
                    continue
                bindings.append(row)
        except (OSError,ValueError,TypeError) as error:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='BINDING_INPUT_REJECTED',
                INPUT_STATE='RETAINED_BINDINGS',EXPECTED='Bounded saved binding packet',ACTUAL=str(error),
                ACTION_TAKEN='QUARANTINE_INPUT_CONTINUE_SIBLINGS'))
    return bindings,provenance,diagnostics


def assess_cached_nested_packages(nested,cache):
    """Follow retained Game/Engine references breadth-first through the existing cache.

    Serialized references are conditional candidates until source selection is
    established. This never repeats Editor export or admits an unknown asset.
    Reuse the cache owner's decoder (these .json files can actually be gzip).
    """
    loader=Path(__file__).resolve().parents[1]/'ue_asset_tool/scripts/ue_source_behavior_cache.py'
    spec=importlib.util.spec_from_file_location('solum_existing_source_cache_reader',loader)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    rows=[];diagnostics=[];visited=set()
    queue=[r['package'] for r in nested.get('dependencies',[]) if r.get('package')]
    try:
        manifest_raw=(cache/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
        if manifest.get('schema')!=2 or not isinstance(manifest.get('files'),dict):
            raise ValueError('SOURCE_CACHE_MANIFEST_SCHEMA_CHANGED')
    except (OSError,ValueError,TypeError) as error:
        return dict(packages=[],unvisited_packages=queue,independent_diagnostics=[dict(
            OWNER=str(cache),REASON_CODE='SOURCE_CACHE_MANIFEST_REJECTED',INPUT_STATE='NESTED_ROOTS',
            EXPECTED='Existing source-hashed cache manifest',ACTUAL=str(error),
            ACTION_TAKEN='KEEP_OTHER_PARENT_ASSESSMENTS_NO_EXPORT')])
    while queue and len(visited)<64:
        package=queue.pop(0)
        if package in visited:continue
        visited.add(package)
        rel='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
        path=cache/rel;entry=manifest['files'].get(rel)
        try:
            if not isinstance(entry,dict):raise ValueError('SOURCE_CACHE_PACKAGE_NOT_IN_MANIFEST')
            if path.stat().st_size!=entry.get('compact_bytes') or path.stat().st_size>2*1024*1024:
                raise ValueError('SOURCE_CACHE_PACKAGE_BYTES_CHANGED_OR_BUDGET')
            raw=path.read_bytes();packet=module.read_cached(path)
            if packet.get('package')!=package or packet.get('status')!='EXPORTED':
                raise ValueError('SOURCE_CACHE_PACKAGE_IDENTITY_CHANGED')
            objects=packet.get('objects',[])
            if not isinstance(objects,list) or any(not isinstance(o,dict) for o in objects):
                raise ValueError('SOURCE_CACHE_OBJECT_LIST_REQUIRED')
            references=[]
            for obj in objects:
                for prop in obj.get('properties',[]):
                    value=prop.get('value_ue_text')
                    if not isinstance(value,str):continue
                    for resource in sorted(set(re.findall(r'/(?:Game|Engine)/[A-Za-z0-9_/.]+',value))):
                        target=resource.split('.',1)[0]
                        if target==package:continue
                        references.append(dict(owner=obj.get('path'),property=prop.get('name'),
                            resource=resource,package=target,selection='SERIALIZED_CANDIDATE_NOT_ACTIVE_PROOF'))
                        if target not in visited and target not in queue:queue.append(target)
            rows.append(dict(package=package,path=str(path),cache_sha256=hashlib.sha256(raw).hexdigest(),
                manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                retained_export_sha256=entry.get('source_sha256'),
                archive_sha256=manifest.get('source_sha256'),
                state='RETAINED_EXPORTED_OBJECTS_CURRENT_CONSUMER_REVIEW_REQUIRED',
                objects=objects,serialized_dependency_candidates=references,
                source_cache_reader_sha256=hashlib.sha256(loader.read_bytes()).hexdigest(),
                runtime_certified=False))
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as error:
            diagnostics.append(dict(OWNER=package,REASON_CODE='NESTED_SOURCE_CACHE_JOIN_REJECTED',
                INPUT_STATE=str(path),EXPECTED='Existing manifest-bound exported package objects',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_INDEPENDENT_PACKAGES'))
    return dict(schema='solum.parent-nested-source-cache/v1',packages=rows,
        independent_diagnostics=diagnostics,unvisited_packages=queue,baseline_certified=False,
        policy='Cached source records reused;conditional references are not active dependency closure')


def reconcile_retained_renderer_audit(report):
    """Join all renderer siblings to newer scoped proof, not old first rejects."""
    current={r['owner']:r for s in report.get('systems',[])
             for r in s.get('renderer_obligations',[])}
    particle_proofs={}
    for wrapper in report.get('retained_controller_receipts',{}).get('receipts',[]):
        for row in wrapper.get('receipt',{}).get('emission_receipts',[]):
            stage=row.get('source_particle_stage')
            if stage:
                particle_proofs.setdefault(stage,[]).append(dict(
                    path=wrapper['path'],sha256=wrapper['sha256'],
                    emission=row,rendered_frames=wrapper['receipt'].get('rendered_frames'),
                    ue_parity=wrapper['receipt'].get('UE_parity')))
    rows=[]
    for system in report.get('retained_semantic_audit',{}).get('systems',[]):
        for renderer in system.get('renderers',[]):
            owner=renderer.get('owner');kind=renderer.get('class')
            stage=owner.rsplit('.',1)[0]+'.SpawnScript' if isinstance(owner,str) else None
            is_component=kind=='NiagaraComponentRendererProperties'
            references=renderer.get('renderer_requirements',{}).get('source_references',[])
            camera_candidate=is_component and any('.CameraShakeSourceComponent_' in r
                for r in references if isinstance(r,str))
            rows.append(dict(owner=owner,asset=system['asset'],renderer_class=kind,
                source_identity_matches=system['source_identity_matches'],
                retained_independent_checks=renderer.get('independent_capability_checks',[]),
                retained_motion_blockers=renderer.get('motion_blockers',[]),
                current_binding=current.get(owner),
                scoped_source_particle_receipts=particle_proofs.get(stage,[])
                    if system['source_identity_matches'] else [],
                consumer_domain='SOURCE_COMPONENT_INSTANCE' if is_component else 'SURFACE_OUTPUT',
                material_unknown_interpretation=('NOT_A_MISSING_SURFACE_MATERIAL_REQUIREMENT'
                    if camera_candidate else 'REVIEW_ACTUAL_SOURCE_MATERIAL_AND_CURRENT_CONSUMER'),
                source_component_refs=references if is_component else [],
                remaining_action=('Join exact source component/template/pooling/view side effects'
                    if is_component else 'Join current renderer/material/particle streams for actual parent instance'),
                state='CURRENT_BINDING_REVIEW_REQUIRED',closed=False))
    return dict(schema='solum.parent-renderer-reconciliation/v1',renderers=rows,
        retained_renderer_count=len(rows),
        with_current_binding=sum(r['current_binding'] is not None for r in rows),
        with_scoped_particle_receipt=sum(bool(r['scoped_source_particle_receipts']) for r in rows),
        component_domains=sum(r['consumer_domain']=='SOURCE_COMPONENT_INSTANCE' for r in rows),
        baseline_certified=False,
        policy='New scoped particle execution invalidates absence inference,not full visual/parity blockers')


def build_shared_work_queue(report):
    """Partition the complete retained input set; never drop unknown siblings.

    This is a repair/preparation queue, not a newly invented progress baseline.
    Requirement IDs and source evidence stay in their original sections. The
    queue references them so one shared repair can cover multiple systems.
    """
    join=report.get('retained_dependency_join',{})
    inventory={r['stable_id']:r for r in
               report.get('current_owner_inventory',{}).get('requirements',[])}
    packages=[];assigned=set();unassigned=[]
    actions={
        'LIFECYCLE_SCHEDULER':'Join saved source controller stages and current per-instance clocks/events',
        'PARTICLE_PROGRAM':'Join selected Spawn/Update bodies to CPU/GPU execution and residual operators',
        'NATIVE_DATA':'Review all curve widths/DI receivers/native signatures as one capability bundle',
        'OWNER_WORLD':'Join source Actor actions/current world pins/nested helper and camera consumers',
        'MATERIAL_PROGRAM':'Join original material programs/current channels and COLOR/AUX/resolve consumers',
        'RENDERER_RESOURCES':'Join selected renderers/meshes/textures/decal resources and actual consumers'}
    for group in join.get('shared_groups',[]):
        ids=group.get('requirement_ids',[])
        assigned.update(ids)
        packages.append(dict(id=group['family'],requirement_ids=ids,
            affected_assets=group.get('affected_assets',[]),
            current_owner_refs=[dict(requirement_id=key,
                owners=inventory.get(key,{}).get('current_code_owners',[])) for key in ids],
            state='PREPARATION_OPEN',implementation_closed=False,
            next_action=actions.get(group['family'],'Classify source requirement before admission'),
            closure_criterion='Each member: exact selected source semantics, current owner, reused proof, remaining work and check'))
    for row in join.get('requirements',[]):
        if row['stable_id'] not in assigned:
            unassigned.append(dict(requirement_id=row['stable_id'],reason='NO_SHARED_PACKAGE'))
        if row['stable_id'] not in inventory:
            unassigned.append(dict(requirement_id=row['stable_id'],reason='NO_CURRENT_OWNER_ASSESSMENT'))
    # Non-Niagara parent dependencies cannot disappear behind the 290-row list.
    owner=report.get('owner_operation_assessment',{})
    nested=report.get('nested_owner_dependency_join',{})
    boundaries=dict(
        owner_operations=owner.get('operations',[]),
        current_owner_inputs=owner.get('required_current_inputs',[]),
        nested_source_dependencies=nested.get('dependencies',[]),
        components=report.get('components',[]),
        parent_source_obligations=report.get('parent_obligations',[]),
        unresolved_source_domains=join.get('remaining_baseline_checks',[]),
        retained_renderer_audits=dict(source_ref='#/retained_semantic_audit',
            system_refs=[dict(asset=s['asset'],renderer_count=len(s.get('renderers',[])))
                for s in report.get('retained_semantic_audit',{}).get('systems',[])]),
        renderer_reconciliation=dict(source_ref='#/renderer_reconciliation',
            retained_renderer_count=report.get('renderer_reconciliation',{}).get('retained_renderer_count',0)),
        nested_source_cache=dict(source_ref='#/nested_source_cache',
            package_refs=[dict(package=p['package'],cache_sha256=p.get('cache_sha256'),state=p.get('state'))
                for p in report.get('nested_source_cache',{}).get('packages',[])]))
    diagnostics=[]
    for section,value in report.items():
        if isinstance(value,dict):
            diagnostics.extend(dict(section=section,**item)
                for item in value.get('independent_diagnostics',[]))
    bindings=report.get('independent_binding_findings',{})
    receipts=report.get('retained_controller_receipts',{})
    programs=report.get('retained_material_programs',{})
    return dict(schema='solum.parent-shared-work-queue/v1',packages=packages,
        external_boundaries=boundaries,unassigned_obligations=unassigned,
        known_binding_causes=bindings.get('shared_causes',[]),
        independent_diagnostics=diagnostics,
        retained_done_evidence=dict(
            controller_receipts=receipts.get('receipts',[]),
            material_artifact_refs=[dict(id=p.get('id'),role=p.get('role'),
                artifact_verified=p.get('artifact_verified'),runtime_certified=False)
                for p in programs.get('programs',[])],
            legacy_prerequisites=report.get('completion_worklist',{})),
        coverage=dict(retained_requirements=len(join.get('requirements',[])),
            assigned_requirement_ids=len(assigned),
            unassigned_obligations=len(unassigned),
            parent_operation_count=len(boundaries['owner_operations']),
            nested_dependency_count=len(boundaries['nested_source_dependencies']),
            missing_current_binding_systems=[s['asset'] for s in bindings.get('systems',[])
                if s.get('assessment_scope')=='NO_CURRENT_PACKET_IN_INPUT_SET']),
        baseline_certified=False,user_progress=None,
        policy='All supplied independent branches retained;queue coverage is NOT full source closure or implementation progress')


def summarize_implementation(report):
    """Conservative implementation snapshot, never count names as completion.

    Large blocks are unweighted functional domains of the retained parent, NOT
    a claimed percentage of labour. Small requirements retain UNKNOWN unless
    a requirement-level proof exists. Shared/host proof permits PARTIAL only.
    """
    groups=report.get('retained_dependency_join',{}).get('shared_groups',[])
    requirements=report.get('retained_dependency_join',{}).get('requirements',[])
    inventory={r['stable_id']:r for r in report.get('current_owner_inventory',{}).get('requirements',[])}
    legacy=report.get('completion_worklist',{}).get('items',[])
    accepted={r['stable_id'] for r in legacy if r.get('closed') and
        str(r.get('original_evidence_status','')).startswith('PASS') and
        r.get('closure_scope')=='ORIGINAL_SHARED_PREREQUISITE'}
    controllers=report.get('retained_controller_receipts',{}).get('receipts',[])
    programs=[r for r in report.get('retained_material_programs',{}).get('programs',[])
              if r.get('artifact_verified') and r.get('shader_source_verified')]
    renderer=report.get('renderer_reconciliation',{})
    proof_counts={
        'LIFECYCLE_SCHEDULER':len(controllers),'PARTICLE_PROGRAM':len(controllers),
        'NATIVE_DATA':sum(bool(r.get('prior_implementation')=='PARTIAL_HOST_ONLY' and
            r.get('prior_implementation_evidence')) for r in requirements if r.get('family')=='NATIVE_DATA'),
        'OWNER_WORLD':len(accepted.intersection({'OWNER_TIMELINE_RUNTIME',
            'OWNER_EXECUTION_ROUTE_AND_SEQUENCE','LIVE_OWNER_SCALAR_MATERIAL_KERNEL'})),
        'MATERIAL_PROGRAM':len(programs),
        'RENDERER_RESOURCES':min(len(programs),renderer.get('with_current_binding',0))}
    labels={'LIFECYCLE_SCHEDULER':'Рождение и жизненный цикл эмиттеров',
        'PARTICLE_PROGRAM':'Полное поведение частиц CPU/GPU',
        'NATIVE_DATA':'Кривые и текущие входные данные',
        'OWNER_WORLD':'Управление Actor, миром и событиями',
        'MATERIAL_PROGRAM':'Исходные материалы и их вывод',
        'RENDERER_RESOURCES':'Все слои, геометрия, камера и ресурсы'}
    blocks=[]
    for group in groups:
        family=group['family'];proof_count=proof_counts.get(family,0)
        # Do not advance a family solely from an old note if its current owner
        # locations are unreadable. This remains scoped PARTIAL, not parity.
        if family=='NATIVE_DATA':
            proof_count=sum(bool(r.get('prior_implementation')=='PARTIAL_HOST_ONLY' and
                r.get('prior_implementation_evidence') and
                inventory.get(r['stable_id'],{}).get('current_code_owners') and
                all(c.get('available') for c in inventory[r['stable_id']]['current_code_owners']))
                for r in requirements if r.get('family')==family)
        blocks.append(dict(id=family,title_ru=labels.get(family,family),
            status='PARTIAL' if proof_count else 'UNASSESSED',
            reused_evidence_count=proof_count,requirement_ids=group['requirement_ids'],
            remaining_action=next((p['next_action'] for p in report.get('shared_work_queue',{}).get('packages',[])
                                   if p['id']==family),'Current source/owner review required'),
            closure_criterion='All selected instances/members/current consumers,not only a shared primitive',
            evidence_scope='Retained shared/host/scoped execution only;current full-parent binding not certified'))
    domains=[]
    # Actual nested source materials can introduce a domain absent from old rows.
    from ueassettool.material_kernel import filament_adaptation_blockers
    for package in report.get('nested_source_cache',{}).get('packages',[]):
        for obj in package.get('objects',[]):
            if obj.get('class')!='/Script/Engine.Material':continue
            props={r.get('name'):r.get('value_ue_text') for r in obj.get('properties',[])}
            domain=props.get('MaterialDomain')
            if domain!='MD_PostProcess':continue
            # Query the real admission owner. Unknown other fields stay unknown.
            reasons=filament_adaptation_blockers({'status':'NOT_LOWERED',
                'material_contract':{'domain':domain}})
            unsupported='FILAMENT_MATERIAL_DOMAIN_UNSUPPORTED:'+domain in reasons
            domains.append(dict(package=package['package'],object=obj.get('path'),domain=domain,
                blendable_location=props.get('BlendableLocation'),
                cache_sha256=package['cache_sha256'],unsupported=unsupported,
                reason_codes=reasons,owner='ueassettool.material_kernel.filament_adaptation_blockers'))
    if domains:
        blocks.append(dict(id='SOURCE_POSTPROCESS_DOMAIN',title_ru='Исходная постобработка Ultimate',
            status='NOT_IMPLEMENTED' if all(r['unsupported'] for r in domains) else 'UNASSESSED',
            source_requirements=domains,requirement_ids=[],
            remaining_action='Add source-domain/current-input/order consumer;do not substitute pre-grading distortion',
            closure_criterion='Exact source material/custom function chain and after-tonemap execution'))
    for key,title in [('FULL_PARENT_DEVICE_EXECUTION','Полный запуск и восстановление Ultimate на Mali'),
                      ('FULL_PARENT_VIDEO_QUALITY','Видео и проверка исходной анимации')]:
        blocks.append(dict(id=key,title_ru=title,status='UNASSESSED',requirement_ids=[],
            remaining_action='Run after full source integration;no full-parent proof supplied',
            closure_criterion='Matched full-parent identity/all layers/current lifecycle and timed output'))
    details=[]
    for row in requirements:
        old_partial=(row.get('prior_implementation')=='PARTIAL_HOST_ONLY' and
                     bool(row.get('prior_implementation_evidence')))
        code=inventory.get(row['stable_id'],{}).get('current_code_owners',[])
        partial=old_partial and bool(code) and all(r.get('available') for r in code)
        details.append(dict(id=row['stable_id'],family=row.get('family'),
            status='PARTIAL' if partial else 'UNASSESSED',
            reason='RETAINED_SCOPED_HOST_IMPLEMENTATION_CURRENT_BINDING_OPEN' if partial else
                   'NO_REQUIREMENT_LEVEL_CURRENT_IMPLEMENTATION_PROOF',
            code_locations_present=bool(code) and all(r.get('available') for r in code),
            retained_evidence=row.get('prior_implementation_evidence') if partial else None))
    counts={k:sum(r['status']==k for r in blocks)
            for k in ('IMPLEMENTED','PARTIAL','NOT_IMPLEMENTED','UNASSESSED')}
    detail_counts={k:sum(r['status']==k for r in details) for k in counts}
    assigned={key for b in blocks for key in b.get('requirement_ids',[])}
    return dict(schema='solum.parent-implementation-summary/v1',
        revision='KNOWN_PARENT_FUNCTIONAL_DOMAINS_V1',
        parent_source_sha256=report.get('parent_source',{}).get('sha256'),
        scope='KNOWN_RETAINED_ULTIMATE_SCOPE_NOT_CERTIFIED_FULL_RECURSIVE_CLOSURE',
        blocks=blocks,counts=counts,total_blocks=len(blocks),
        remaining_blocks=len(blocks)-counts['IMPLEMENTED'],
        completion_percent=round(100*counts['IMPLEMENTED']/len(blocks),2) if blocks else None,
        completion_percent_meaning='Fully closed integration blocks only,NOT elapsed effort or amount of engine code',
        requirement_assessments=details,requirement_counts=detail_counts,
        unmapped_requirement_ids=sorted(set(r['stable_id'] for r in requirements)-assigned),
        independent_diagnostics=report.get('shared_work_queue',{}).get('independent_diagnostics',[]),
        known_shared_binding_causes=report.get('independent_binding_findings',{}).get('shared_causes',[]),
        evidence_refs=dict(controllers='#/retained_controller_receipts',
            material_artifacts='#/retained_material_programs',owner_actions='#/owner_operation_assessment',
            renderer_instances='#/renderer_reconciliation',nested_source='#/nested_source_cache'),
        remaining_unknown_boundaries=report.get('retained_dependency_join',{}).get('remaining_baseline_checks',[]),
        full_source_baseline_certified=False,
        status_policy='IMPLEMENTED needs full exact current contract proof;partial not completion;missing proof not missing code')


def resolve_unversioned_script_record(function, properties):
    """Conservative single-record disabled-version case using the existing UE selector."""
    from ueassettool.versioned_niagara_selection import select_script_data_record
    text=properties.get('VersionData','')
    guids=re.findall(r'\bVersionGuid=([0-9A-Fa-f]{32})\b',text)
    sources=re.findall(r"\bSource=/Script/NiagaraEditor\.NiagaraScriptSource['\"]+([^'\"),]+)",text)
    if properties.get('bVersioningEnabled')!='False' or len(guids)!=1 or len(sources)!=1:
        return dict(status='UNASSESSED_SELECTION_RECORD_LAYOUT',selected_version=None,
            action='Use exact ordered multi-version/fixup source data;do not select exposed GUID')
    result=select_script_data_record([dict(version=dict(guid=guids[0]),source=sources[0])],
        versioning_enabled=False,exposed_guid=properties.get('ExposedVersion'),
        requested_guid=None,entrypoint='GET_SCRIPT_DATA')
    return dict(status='PROVEN_DISABLED_VERSION_SINGLE_RECORD',selected_version=result['selected_guid'],
        source_body=result['source'],selection_reason=result['reason_code'],
        source_owner='ueassettool.versioned_niagara_selection.select_script_data_record',
        graph_execution_proven=False,action='Reuse exact selected source record;current implementation/binding/parity remain separate')


def assess_retained_version_inputs(join, cache, archive=None, previous=None):
    """Read existing script metadata once per unversioned function, never select by guess."""
    loader=Path(__file__).resolve().parents[1]/'ue_asset_tool/scripts/ue_source_behavior_cache.py'
    spec=importlib.util.spec_from_file_location('solum_version_source_cache_reader',loader)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    functions=sorted({call['function'] for system in join.get('systems',[])
        for call in system.get('calls',[]) if call.get('function') and call.get('version') is None})
    try:
        manifest_raw=(cache/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
        if not isinstance(manifest.get('files'),dict):raise ValueError('CACHE_MANIFEST_FILES_INVALID')
    except (OSError,ValueError,TypeError) as error:
        return dict(functions=[dict(function=function,status='UNASSESSED',selected_version=None,
            reason_code='VERSION_SOURCE_MANIFEST_UNAVAILABLE',action='Restore exact existing cache manifest;do not re-export siblings')
            for function in functions],diagnostic=dict(OWNER=str(cache),
            REASON_CODE='VERSION_SOURCE_MANIFEST_UNAVAILABLE',INPUT_STATE='SAVED_CACHE',
            EXPECTED='Valid files mapping',ACTUAL=str(error),ACTION_TAKEN='NO_SELECTION_CREDIT_KEEP_OTHER_PARENT_BRANCHES'))
    rows=[]
    for function in functions:
        package=function.rpartition('.')[0]
        rel='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
        try:
            entry=manifest['files'][rel];path=cache/rel
            if path.stat().st_size!=entry['compact_bytes'] or path.stat().st_size>2*1024*1024:
                raise ValueError('CACHE_BYTES_CHANGED_OR_BUDGET')
            raw=path.read_bytes();packet=module.read_cached(path)
            if packet.get('package')!=package or packet.get('status')!='EXPORTED':
                raise ValueError('SCRIPT_PACKAGE_IDENTITY_CHANGED')
            scripts=[s for s in packet.get('scripts',[]) if s.get('path')==function]
            if len(scripts)!=1:raise ValueError('SCRIPT_METADATA_IDENTITY_NOT_UNIQUE')
            script=scripts[0]
            required=('ordered VersionData','versioning_enabled','entrypoint','PostLoad custom-version reset')
            rows.append(dict(function=function,cache_path=str(path),cache_sha256=hashlib.sha256(raw).hexdigest(),
                retained_export_sha256=entry.get('source_sha256'),
                manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                exposed_version=script.get('exposed_version'),
                status='RETAINED_SCRIPT_METADATA_SELECTION_INPUTS_INCOMPLETE',
                missing_selection_inputs=list(required),selected_version=None,
                action='Recover exact versioning/ordered records/load entrypoint from retained source or scoped export;exposed is not automatically selected'))
        except (OSError,ValueError,KeyError,TypeError) as error:
            rows.append(dict(function=function,status='UNASSESSED',reason_code=str(error),selected_version=None,
                action='Recover this exact retained script metadata;continue siblings'))
    if archive:
        expected_archive=manifest.get('source_sha256')
        try:
            with archive.open('rb') as stream: archive_sha=hashlib.file_digest(stream,'sha256').hexdigest()
            if archive_sha!=expected_archive:raise ValueError('ORIGINAL_EXPORT_ARCHIVE_SHA_CHANGED')
            old={r.get('function'):r for r in (previous or {}).get('functions',[])}
            waiting={}
            for row in rows:
                function=row['function'];package=function.rpartition('.')[0]
                rel='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
                saved=old.get(function,{})
                props=saved.get('original_script_properties')
                if (isinstance(props,dict) and saved.get('original_export_sha256')==manifest['files'].get(rel,{}).get('source_sha256')
                    and saved.get('original_properties_sha256')==hashlib.sha256(json.dumps(props,sort_keys=True).encode()).hexdigest()
                    and saved.get('archive_sha256')==archive_sha):
                    row.update(original_script_properties=props,original_export_sha256=saved['original_export_sha256'],
                        original_properties_sha256=saved['original_properties_sha256'],archive_sha256=archive_sha)
                    row.update(resolve_unversioned_script_record(function,props))
                    if row.get('selected_version'):row['missing_selection_inputs']=[]
                else:waiting[rel]=row
            if waiting:
                with tarfile.open(archive,'r|gz') as stream:
                    for member in stream:
                        rel=member.name.removeprefix('export/')
                        if rel not in waiting:continue
                        row=waiting.pop(rel)
                        try:
                            if not member.isfile() or member.size>4*1024*1024:raise ValueError('SCRIPT_MEMBER_SIZE_INVALID')
                            raw=stream.extractfile(member).read();digest=hashlib.sha256(raw).hexdigest()
                            if digest!=manifest['files'][rel]['source_sha256']:raise ValueError('ORIGINAL_SCRIPT_MEMBER_SHA_CHANGED')
                            packet=json.loads(raw)
                            scripts=[o for o in packet.get('objects',[]) if o.get('path')==row['function'] and
                                o.get('class')=='/Script/Niagara.NiagaraScript']
                            if len(scripts)!=1:raise ValueError('ORIGINAL_SCRIPT_OBJECT_NOT_UNIQUE')
                            props={p['name']:p.get('value_ue_text') for p in scripts[0].get('properties',[])
                                if p.get('name') in ('VersionData','bVersioningEnabled','ExposedVersion')}
                            row.update(original_script_properties=props,original_export_sha256=digest,
                                original_properties_sha256=hashlib.sha256(json.dumps(props,sort_keys=True).encode()).hexdigest(),
                                archive_sha256=archive_sha)
                            row.update(resolve_unversioned_script_record(row['function'],props))
                            if row.get('selected_version'):row['missing_selection_inputs']=[]
                        except (ValueError,TypeError,KeyError) as error:
                            row.update(status='UNASSESSED',reason_code=str(error),selected_version=None)
                        if not waiting:break
                for row in waiting.values():row.update(status='UNASSESSED',reason_code='ORIGINAL_SCRIPT_MEMBER_MISSING')
        except (OSError,ValueError,tarfile.TarError) as error:
            for row in rows:row.update(status='UNASSESSED',reason_code=str(error),selected_version=None)
    return dict(functions=rows,policy='Verified original script record selection is source proof only;not current runtime parity')


def build_completion_ledger(report, previous=None):
    """Finite, versioned work list for the supplied parent; not a completeness oracle.

    Traverse every supplied independent branch. Graph/cache transport, shared
    code, compile and scoped receipts remain evidence, never automatic closure.
    Conditional serialized references stay outside mandatory execution counts.
    """
    items={};edges=set();diagnostics=[];candidates=[]
    def add(identity, kind, ref, package, dependencies=(), evidence=None, gap=None):
        if not isinstance(identity,str) or not identity:
            diagnostics.append(dict(OWNER=ref,REASON_CODE='COMPLETION_ITEM_ID_MISSING',
                INPUT_STATE=kind,EXPECTED='Stable source identity',ACTUAL=identity,
                ACTION_TAKEN='KEEP_BRANCH_UNASSESSED_CONTINUE_SIBLINGS'))
            return
        if identity in items:
            diagnostics.append(dict(OWNER=identity,REASON_CODE='COMPLETION_ITEM_DUPLICATE',
                INPUT_STATE=kind,EXPECTED='Unique obligation',ACTUAL=ref,
                ACTION_TAKEN='RETAIN_FIRST_AND_DIAGNOSTIC_NO_COMPLETION_CREDIT'))
            return
        items[identity]=dict(id=identity,kind=kind,source_ref=ref,package=package,
            dependencies=sorted(set(dependencies)),evidence_refs=evidence or [],
            status='CONFIRMED_GAP' if gap else 'UNASSESSED',reason_code=gap or
                'EXACT_CURRENT_CONTRACT_AND_CONSUMER_PROOF_REQUIRED',closed=False,
            closure_criterion='Selected source/version+inputs/order/lifetime, current owner, implementation and scoped execution/parity proof',
            next_action='Review exact member/current instance against retained evidence;repair shared cause,not asset name')
        edges.update((identity,target) for target in dependencies)
    join=report.get('retained_dependency_join',{})
    requirement_ids={r['stable_id'] for r in join.get('requirements',[])}
    requirement_families={r['stable_id']:r.get('family') for r in join.get('requirements',[])}
    graph_candidates={}
    for key in sorted(requirement_ids):
        if key.startswith('GRAPH_FUNCTION_VERSION::'):
            function,_,version=key[len('GRAPH_FUNCTION_VERSION::'):].rpartition('@')
            graph_candidates.setdefault(function,[]).append(dict(requirement_id=key,version=version))
    version_sources={r.get('function'):r for r in report.get('retained_version_inputs',{}).get('functions',[])}
    detail={r['id']:r for r in report.get('implementation_summary',{}).get('requirement_assessments',[])}
    owners={r['stable_id']:r for r in report.get('current_owner_inventory',{}).get('requirements',[]) if r.get('stable_id')}
    for index,row in enumerate(join.get('requirements',[])):
        identity='REQ::'+row['stable_id']
        add(identity,'BEHAVIOR_REQUIREMENT',f'#/retained_dependency_join/requirements/{index}',
            row.get('family'),evidence=[f'#/implementation_summary/requirement_assessments/{index}'])
        if identity in items:
            items[identity]['retained_status']=detail.get(row['stable_id'],{}).get('status','UNASSESSED')
            items[identity]['affected_assets']=row.get('affected_assets',[])
            items[identity]['source_rule_sha256']=row.get('source_rule_sha256')
            items[identity]['current_code_owners']=owners.get(row['stable_id'],{}).get('current_code_owners',[])
            items[identity]['existing_work']={key:row.get(key) for key in
                ('prior_implementation','prior_implementation_evidence','prior_current_binding',
                 'prior_binding_reason','prior_device_execution','prior_parity')}
            items[identity]['next_action']=owners.get(row['stable_id'],{}).get('remaining_action') or items[identity]['next_action']
    # Include every source-selected call, even when no old requirement key joins.
    for si,system in enumerate(join.get('systems',[])):
        occurrences=Counter()
        for ci,call in enumerate(system.get('calls',[])):
            signature={key:call.get(key) for key in ('function','version','stage','emitter')}
            version=call.get('version')
            compact=re.sub(r'-','',version).upper() if isinstance(version,str) else None
            normalized=compact if compact and re.fullmatch(r'[0-9A-F]{32}',compact) else version
            key='GRAPH_FUNCTION_VERSION::'+str(call.get('function'))+'@'+str(normalized)
            target='REQ::'+key if key in requirement_ids else None
            join_kind='EXACT_ID' if target else 'UNASSESSED_SOURCE_REQUIREMENT_JOIN'
            witness=version_sources.get(call.get('function'),{})
            zero_key='GRAPH_FUNCTION_VERSION::'+str(call.get('function'))+'@'+'0'*32
            # The retained zero key denotes the unversioned request, NOT the
            # actual selected GUID. Preserve both and the independent witness.
            if (target is None and version is None and zero_key in requirement_ids
                and witness.get('status')=='PROVEN_DISABLED_VERSION_SINGLE_RECORD'
                and re.fullmatch(r'[0-9A-Fa-f]{32}',str(witness.get('selected_version','')))
                and re.fullmatch(r'[0-9a-f]{64}',str(witness.get('original_export_sha256','')))):
                key=zero_key;target='REQ::'+key;join_kind='PROVEN_UNVERSIONED_REQUEST_ID'
            callsite=dict(node=call.get('node'),display=call.get('display'))
            occurrence_key=json.dumps([signature,callsite],sort_keys=True)
            callsite['occurrence']=occurrences[occurrence_key];occurrences[occurrence_key]+=1
            digest=hashlib.sha256(json.dumps([system['asset'],signature,callsite],sort_keys=True).encode()).hexdigest()[:24]
            identity='CALL::'+digest
            # Repeated occurrences of one source call are consumers, not capabilities.
            if identity in items:continue
            add(identity,'SELECTED_CALL_CONSUMER',f'#/retained_dependency_join/systems/{si}/calls/{ci}',
                requirement_families.get(key) or 'PARTICLE_PROGRAM',[target] if target else [])
            if identity in items:
                items[identity]['source_signature']=signature
                items[identity]['callsite_identity']=callsite
                items[identity]['callsite_node_link']='RETAINED_NODE' if call.get('node') else 'MATRIX_DISPLAY_OCCURRENCE_NODE_LINK_UNASSESSED'
                items[identity]['requirement_join']=join_kind
                if join_kind=='PROVEN_UNVERSIONED_REQUEST_ID':
                    items[identity]['selected_source_record']=dict(version=witness['selected_version'],
                        source_body=witness.get('source_body'),export_sha256=witness['original_export_sha256'],
                        source_ref='#/retained_version_inputs',request_id_is_not_selected_guid=True)
                items[identity]['next_action']=('Reuse matched requirement review; verify this emitter/stage consumer'
                    if target else 'Resolve selected version from retained Editor call/node/body; do not infer zero GUID')
                items[identity]['affected_assets']=[system['asset']]
                if not target:
                    items[identity]['retained_version_candidates']=graph_candidates.get(call.get('function'),[])
                    items[identity]['selection_owner']='ueassettool.versioned_niagara_selection.select_script_data_record'
                    items[identity]['selection_inputs_required']=['ordered VersionData','versioning_enabled',
                        'exposed_guid','requested_guid','entrypoint','PostLoad custom-version reset']
    for index,row in enumerate(report.get('owner_operation_assessment',{}).get('operations',[])):
        deps=['INPUT::'+str(value) for value in
              report.get('owner_operation_assessment',{}).get('required_current_inputs',[])]
        add('ACTION::'+str(row.get('stable_id') or ''),'OWNER_ACTION',
            f'#/owner_operation_assessment/operations/{index}','OWNER_WORLD',deps,
            evidence=[f'#/owner_operation_assessment/operations/{index}/retained_native_delivery']
                     if row.get('retained_native_delivery') else [])
    for index,value in enumerate(report.get('owner_operation_assessment',{}).get('required_current_inputs',[])):
        add('INPUT::'+str(value),'CURRENT_OWNER_INPUT',
            f'#/owner_operation_assessment/required_current_inputs/{index}','OWNER_WORLD')
    for index,row in enumerate(report.get('components',[])):
        deps=[]
        for asset in (row.get('asset'),row.get('material')):
            if asset:deps.append('RESOURCE::'+asset)
        add('INSTANCE::'+str(row.get('identity') or index),'PARENT_COMPONENT',
            f'#/components/{index}','RENDERER_RESOURCES',deps)
    for index,row in enumerate(report.get('renderer_reconciliation',{}).get('renderers',[])):
        add('RENDERER::'+str(row.get('owner') or ''),'RENDERER_CONSUMER',
            f'#/renderer_reconciliation/renderers/{index}','RENDERER_RESOURCES',
            evidence=[f'#/renderer_reconciliation/renderers/{index}/scoped_source_particle_receipts']
                     if row.get('scoped_source_particle_receipts') else [])
    for index,row in enumerate(report.get('nested_owner_dependency_join',{}).get('dependencies',[])):
        add('NESTED::'+row['package'],'NESTED_SOURCE_ROUTING',
            f'#/nested_owner_dependency_join/dependencies/{index}','OWNER_WORLD')
    for index,row in enumerate(report.get('nested_source_cache',{}).get('packages',[])):
        # Cache availability does not select authored branches or establish semantics.
        for ri,reference in enumerate(row.get('serialized_dependency_candidates',[])):
            candidates.append(dict(source_ref=f'#/nested_source_cache/packages/{index}/serialized_dependency_candidates/{ri}',
                package=reference.get('package'),selection='SERIALIZED_CANDIDATE_NOT_ACTIVE_PROOF',
                status='UNASSESSED',mandatory_execution=False))
    for block in report.get('implementation_summary',{}).get('blocks',[]):
        if block['id'] not in ('SOURCE_POSTPROCESS_DOMAIN','FULL_PARENT_DEVICE_EXECUTION','FULL_PARENT_VIDEO_QUALITY'):
            continue
        gap='SOURCE_POSTPROCESS_CONSUMER_UNSUPPORTED' if block.get('status')=='NOT_IMPLEMENTED' else None
        add('GATE::'+block['id'],'PARENT_ACCEPTANCE',
            '#/implementation_summary/blocks','PARENT_ACCEPTANCE',
            ['REQ::'+key for key in requirement_ids] if block['id']=='FULL_PARENT_DEVICE_EXECUTION' else
            ['GATE::FULL_PARENT_DEVICE_EXECUTION'] if block['id']=='FULL_PARENT_VIDEO_QUALITY' else [],gap=gap)
    # Never discard absent dependency nodes. They are acquisition/review work,
    # not proof that the engine lacks a feature.
    # A selected system is a provider root, not an unexplained missing resource.
    for index,system in enumerate(join.get('systems',[])):
        deps=['REQ::'+r['stable_id'] for r in join.get('requirements',[])
              if system['asset'] in r.get('affected_assets',[])]
        deps += [key for key,row in items.items() if row['kind']=='SELECTED_CALL_CONSUMER'
                 and row['source_ref'].startswith(f'#/retained_dependency_join/systems/{index}/')]
        deps += ['RENDERER::'+row['owner'] for row in
                 report.get('renderer_reconciliation',{}).get('renderers',[])
                 if row.get('asset')==system['asset']]
        add('RESOURCE::'+system['asset'],'SELECTED_SYSTEM_PROVIDER',
            f'#/retained_dependency_join/systems/{index}','RENDERER_RESOURCES',deps)
    for identity in sorted({target for _,target in edges}-set(items)):
        add(identity,'UNRESOLVED_DEPENDENCY','#/components','RENDERER_RESOURCES')
    device=items.get('GATE::FULL_PARENT_DEVICE_EXECUTION')
    if device:
        # Full-parent acceptance includes owner, resource and renderer branches,
        # not merely the retained Niagara behavior requirement table.
        device['dependencies']=sorted(key for key in items
            if key not in ('GATE::FULL_PARENT_DEVICE_EXECUTION','GATE::FULL_PARENT_VIDEO_QUALITY'))
        edges.update((device['id'],key) for key in device['dependencies'])
    issues=[dict(section='completion_ledger',**r) for r in diagnostics]
    issues+=report.get('shared_work_queue',{}).get('independent_diagnostics',[])
    findings=report.get('independent_binding_findings',{}).get('findings',[])
    causes={}
    for finding in findings:
        key=finding.get('reason_code') or 'UNCLASSIFIED'
        cause=causes.setdefault(key,dict(reason_code=key,classification_counts=Counter(),consumers=[]))
        cause['classification_counts'][finding.get('classification','UNASSESSED')]+=1
        cause['consumers'].append(dict(owner=finding.get('owner'),requirement=finding.get('requirement')))
    # Reviewed closure records are explicitly scoped decisions, not inferred
    # from a symbol/old PASS. Preserve them across runs and revoke stale proof.
    previous=previous or {};reviews=previous.get('reviewed_closures',[])
    source_scope_payload=dict(
        roots=[(s.get('asset'),s.get('source_sha256')) for s in join.get('systems',[])],
        rules=[(r.get('stable_id'),r.get('source_rule_sha256')) for r in join.get('requirements',[])],
        version_inputs=report.get('retained_version_inputs',{}).get('functions',[]))
    source_scope_sha256=hashlib.sha256(json.dumps(source_scope_payload,sort_keys=True).encode()).hexdigest()
    if not isinstance(reviews,list):
        issues.append(dict(OWNER='completion_ledger',REASON_CODE='REVIEW_LIST_SCHEMA_INVALID',
            INPUT_STATE=type(reviews).__name__,EXPECTED='List of scoped closure records',
            ACTUAL='Malformed saved reviews',ACTION_TAKEN='NO_CREDIT_CONTINUE_INDEPENDENT_BRANCHES'))
        reviews=[]
    owner_hashes={owner.get('path'):owner.get('sha256')
        for row in report.get('current_owner_inventory',{}).get('requirements',[])
        for owner in row.get('current_code_owners',[]) if owner.get('available')}
    eligible=set();review_diagnostics=[]
    for review in reviews:
        key=review.get('id') if isinstance(review,dict) else None
        item=items.get(key)
        valid=bool(item and item['status']!='CONFIRMED_GAP'
            and isinstance(review.get('axes'),dict)
            and isinstance(review.get('current_owner_sha256'),dict)
            and isinstance(review.get('evidence'),list)
            and re.fullmatch(r'[0-9a-f]{64}',str(review.get('parent_source_sha256','')))
            and review.get('parent_source_sha256')==report.get('parent_source',{}).get('sha256')
            and (not join.get('systems') or review.get('source_scope_sha256')==source_scope_sha256)
            and review.get('scope')=='FULL_SELECTED_CURRENT_CONTRACT'
            and review.get('reviewer_verdict')=='PASS'
            and all(review.get('axes',{}).get(axis)=='PASS'
                    for axis in ('source','implementation','binding','execution','parity'))
            and review.get('current_owner_sha256')
            and all(owner_hashes.get(path)==digest for path,digest in review['current_owner_sha256'].items())
            and review.get('evidence'))
        if valid:
            for proof in review['evidence']:
                try:
                    path=Path(proof['path'])
                    if path.stat().st_size>4*1024*1024:raise ValueError('PROOF_SIZE_BUDGET')
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=proof['sha256']:
                        raise ValueError('PROOF_HASH_CHANGED')
                except (OSError,ValueError,KeyError,TypeError):
                    valid=False;break
        if valid:eligible.add(key)
        else:
            review_diagnostics.append(dict(OWNER=key,REASON_CODE='REVIEWED_CLOSURE_NOT_CURRENT',
                INPUT_STATE='SAVED_REVIEWED_CONTRACT',EXPECTED='Exact source/current owner/hashed scoped evidence/all axes PASS',
                ACTUAL='Missing or changed closure input',ACTION_TAKEN='REVOKE_CREDIT_KEEP_OBLIGATION'))
    # A reviewed consumer cannot close over an unknown prerequisite. Cycles
    # remain explicit rather than being silently treated as successful.
    closed=set()
    while True:
        ready={key for key in eligible-closed if set(items[key]['dependencies'])<=closed}
        if not ready:break
        closed.update(ready)
    for key in closed:
        items[key]['closed']=True;items[key]['status']='CLOSED_REVIEWED_CURRENT_CONTRACT'
        items[key]['reason_code']='SCOPED_REVIEW_AND_DEPENDENCIES_CONFIRMED'
    ids=sorted(items)
    digest=hashlib.sha256(json.dumps(ids,separators=(',',':')).encode()).hexdigest()
    dependency_digest=hashlib.sha256(json.dumps(sorted(edges),separators=(',',':')).encode()).hexdigest()
    old_ids=set(previous.get('item_ids',[]))
    source_changed=bool(previous) and previous.get('parent_source_sha256')!=report.get('parent_source',{}).get('sha256')
    scope_source_changed=bool(previous) and previous.get('source_scope_sha256')!=source_scope_sha256
    dependency_changed=bool(previous) and previous.get('dependency_sha256')!=dependency_digest
    changed=bool(previous) and (previous.get('membership_sha256')!=digest or source_changed or dependency_changed or scope_source_changed)
    revision=previous.get('revision',0)+(1 if changed or not previous else 0)
    packages=[]
    for block in report.get('implementation_summary',{}).get('blocks',[]):
        members=[key for key,row in items.items() if row['package']==block['id'] or
                 key=='GATE::'+block['id']]
        packages.append(dict(id=block['id'],title_ru=block.get('title_ru'),item_ids=sorted(members),
            closed=bool(members) and all(key in closed for key in members),
            retained_status=block.get('status'),remaining_items=sum(key not in closed for key in members),
            closure_criterion=block.get('closure_criterion'),
            next_action=block.get('remaining_action'),
            reused_evidence_count=block.get('reused_evidence_count',0),
            requirement_ids=block.get('requirement_ids',[]),
            source_evidence_refs=[items[key]['source_ref'] for key in members],
            existing_owner_refs=sorted({owner['path'] for key in members
                for owner in items[key].get('current_code_owners',[]) if owner.get('path')})))
    assigned={key for packet in packages for key in packet['item_ids']}
    unassigned=sorted(set(ids)-assigned)
    # One actionable queue, not one task per repeated pin/call occurrence.
    work=[]
    missing_calls=[key for key,row in items.items() if row.get('requirement_join')=='UNASSESSED_SOURCE_REQUIREMENT_JOIN']
    if missing_calls:
        by_function={}
        for key in missing_calls:
            row=items[key];signature=row.get('source_signature',{})
            group=by_function.setdefault(signature.get('function'),dict(function=signature.get('function'),
                obligation_ids=[],retained_version_candidates=row.get('retained_version_candidates',[])))
            group['obligation_ids'].append(key)
        work.append(dict(id='SOURCE_SELECTED_VERSION_RECONCILIATION',kind='SOURCE_REVIEW',
            status='UNASSESSED',obligation_ids=sorted(missing_calls),
            shared_function_groups=list(by_function.values()),
            retained_version_inputs_ref='#/retained_version_inputs',
            existing_owner='ueassettool.versioned_niagara_selection.select_script_data_record',
            action='Batch saved Editor node/function/body selections by exact function; retain unknown branches',
            checks='Each selected call has exact requirement/version identity or explicit source-selection blocker',
            do_not_repeat='No fresh Editor export or full Stage2 audit'))
    for key,cause in sorted(causes.items()):
        if not cause['classification_counts'].get('CONFIRMED_GAP'):continue
        work.append(dict(id='BINDING_CAUSE::'+key,kind='CURRENT_PACKET_GAP',status='CONFIRMED_GAP',
            source_ref='#/independent_binding_findings',consumers=cause['consumers'],
            action='Review current shared consumer/admission and connect original source outputs; validate affected siblings',
            checks='Original selected inputs arrive at physical consumer; no duplicate/source substitution',
            scope='Supplied current binding packet only;not general absence of renderer capability'))
    for packet in packages:
        work.append(dict(id='PACKAGE::'+packet['id'],kind='INTEGRATION_PACKAGE',
            status='CLOSED' if packet['closed'] else packet['retained_status'],
            obligation_ids=packet['item_ids'],owners=packet['existing_owner_refs'],
            action=packet['next_action'],checks=packet['closure_criterion'],
            reused_evidence_count=packet['reused_evidence_count'],
            dependencies=['PACKAGE::FULL_PARENT_DEVICE_EXECUTION'] if packet['id']=='FULL_PARENT_VIDEO_QUALITY' else
                ['PACKAGE::'+p['id'] for p in packages if p['id'] not in ('FULL_PARENT_DEVICE_EXECUTION','FULL_PARENT_VIDEO_QUALITY')]
                if packet['id']=='FULL_PARENT_DEVICE_EXECUTION' else []))
    accounting=dict(obligations=len(ids),assigned_to_package=len(assigned),unassigned=unassigned,
        dependency_nodes_missing=sorted({b for _,b in edges}-set(ids)),
        supplied_scope_accounted_percent=round(100*len(assigned)/len(ids),2) if ids else None,
        meaning='Accounting of supplied obligations only;not semantic source closure or completed VFX')
    calls=[row for row in items.values() if row['kind']=='SELECTED_CALL_CONSUMER']
    mapped=sum(row.get('requirement_join') in ('EXACT_ID','PROVEN_UNVERSIONED_REQUEST_ID') for row in calls)
    source_mapping=dict(total=len(calls),mapped=mapped,remaining=len(calls)-mapped,
        percent=round(100*mapped/len(calls),2) if calls else None,
        meaning='Selected-call requirement identity bridge only,not full graph behavior/runtime parity')
    return dict(schema='solum.parent-completion-ledger/v1',revision=revision,
        scope='SUPPLIED_PARENT_DEPENDENCIES_AND_EXPLICIT_UNASSESSED_BOUNDARIES',
        parent_source_sha256=report.get('parent_source',{}).get('sha256'),
        source_scope_sha256=source_scope_sha256,
        item_ids=ids,membership_sha256=digest,dependency_sha256=dependency_digest,items=[items[key] for key in ids],
        dependency_edges=[dict(consumer=a,dependency=b) for a,b in sorted(edges)],
        conditional_candidates=candidates,
        baseline_change=dict(changed=changed,added=sorted(set(ids)-old_ids) if previous else [],
            removed=sorted(old_ids-set(ids)),source_changed=source_changed,
            dependency_changed=dependency_changed,scope_source_changed=scope_source_changed,requires_review=changed),
        reviewed_closures=reviews,review_diagnostics=review_diagnostics,
        implementation_reviews=previous.get('implementation_reviews',[]),
        packages=packages,unassigned_item_ids=unassigned,
        remaining_work=work,accounting=accounting,source_mapping=source_mapping,
        confirmed_shared_gap_count=sum(bool(c['classification_counts'].get('CONFIRMED_GAP')) for c in causes.values())+
            sum(row['status']=='CONFIRMED_GAP' for row in items.values()),
        user_progress=dict(phase='DEPENDENCY_AND_CURRENT_PROOF_RECONCILIATION',
            closed=sum(p['closed'] for p in packages),total=len(packages),
            remaining=sum(not p['closed'] for p in packages),percent=None,
            known_scope_acceptance_percent=round(100*sum(p['closed'] for p in packages)/len(packages),2) if packages else None,
            percent_meaning='Equal-weight fully accepted known integration packages,not code amount/time;PARTIAL receives no guessed fraction',
            baseline_certified=False,
            reason='Active nested selection,exact requirement/current-owner joins and runtime boundaries remain unassessed'),
        counts=dict(Counter(row['kind'] for row in items.values())),
        member_progress=dict(closed=len(closed),total=len(ids),remaining=len(ids)-len(closed)),
        confirmed_work_gaps=[row['id'] for row in items.values() if row['status']=='CONFIRMED_GAP'],
        shared_binding_causes=list(causes.values()),run_diagnostics=issues,
        inherited_done_evidence_ref='#/shared_work_queue/retained_done_evidence',
        legacy_prerequisite_progress_ref='#/completion_worklist',
        policy='One bounded breadth pass;unknown is not missing;source/code/host/native/video proof scopes never promoted;static enumeration cannot guarantee no future runtime bugs')


def assess_current_controller_preflight(report):
    """One shared current-lowerer pass over retained source controller callers.

    No extraction, publication or runtime execution. A successful body lowering
    is a reusable implementation subset, never an admitted complete emitter.
    """
    from ueassettool.motion_plan import plan_motion
    from ueassettool.birth_program import inspect_source_emitter_batch
    from ueassettool.module_graph import reuse_source_policy_graphs
    from ueassettool.binding_plan import plan_emitter_current_curve_ports
    witnesses={r['function']:r for r in report.get('retained_version_inputs',{}).get('functions',[])
               if r.get('status')=='PROVEN_DISABLED_VERSION_SINGLE_RECORD'}
    graphs={};refs=[];diagnostics=[];systems=[];candidates=[];existing_pipelines={}
    for item in report.get('retained_controller_receipts',{}).get('receipts',[]):
        path=Path(item['path']).parent/'source_component_runtime_bundle.json'
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=item['receipt']['packet_sha256']:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='CONTROLLER_SHARED_PACKET_CHANGED',
                INPUT_STATE=item['asset'],EXPECTED=item['receipt']['packet_sha256'],
                ACTUAL=hashlib.sha256(raw).hexdigest(),ACTION_TAKEN='NO_REUSE_CONTINUE_OTHER_SOURCES'))
            continue
        packet=json.loads(raw)
        existing_pipelines[item['asset']]=path.parent
        for key,graph in packet.get('controller_module_graphs',{}).items():
            graphs[key]=graph
            witness=witnesses.get(graph.get('source_identity'))
            if witness and str(graph.get('selected_version','')).replace('-','').upper()==witness['selected_version'].replace('-','').upper():
                # Preserve None request in the caller. Only the lookup alias is
                # justified by original disabled-version/single-record proof.
                graphs[graph['source_identity']+'|None']=graph
        refs.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()))
        # Existing shared IR bundles contain nested controller dependencies
        # omitted from the compact component packet. Reuse through the SAME
        # hash/type/version verifier, not a new permissive source-name join.
        for cached in sorted(path.parent.parents[1].glob('*/import_pipeline/module_graphs/*dispatch_bundle.json')):
            if any(r['path']==str(cached) for r in refs):continue
            if cached.stat().st_size>4*1024*1024:raise ValueError('SHARED_CONTROLLER_CACHE_BUDGET')
            content=cached.read_bytes();bundle=json.loads(content)
            candidates.append(dict(source_engine='5.1.1-23901901 ++UE5+Release-5.1',
                                   source_module_graphs=bundle.get('graphs',{})))
            refs.append(dict(path=str(cached),sha256=hashlib.sha256(content).hexdigest()))
    for system in report.get('retained_dependency_join',{}).get('systems',[]):
        path=Path(system['source_summary'])
        try:
            raw=path.read_bytes()
            if len(raw)>16*1024*1024:raise ValueError('CONTROLLER_SUMMARY_BUDGET')
            summary=json.loads(raw)
            if summary.get('source',{}).get('sha256')!=system['source_sha256']:
                raise ValueError('CONTROLLER_SOURCE_ROOT_CHANGED')
            document=summary;curve_ports=None
            pipeline=existing_pipelines.get(system['asset'])
            if pipeline:
                # Preserve existing namespace aliases and exact curve receiver
                # ports; a thin matrix summary is not the already-proved input
                # packet and must not manufacture missing dependency reports.
                namespace=pipeline/'source_emitter_namespace_binding.json'
                preparation=pipeline/'component_control_preparation.json'
                ns_raw=namespace.read_bytes();prep_raw=preparation.read_bytes();prepared=json.loads(prep_raw)
                refs.append(dict(path=str(preparation),sha256=hashlib.sha256(prep_raw).hexdigest()))
                if hashlib.sha256(ns_raw).hexdigest()!=prepared['source_inputs'].get(str(namespace)):
                    raise ValueError('CONTROLLER_NAMESPACE_PACKET_CHANGED')
                document=json.loads(ns_raw)['source_document']
                if document['source']['sha256']!=system['source_sha256']:
                    raise ValueError('CONTROLLER_NAMESPACE_SOURCE_ROOT_CHANGED')
                native=pipeline.parents[1]/'source_native_curve_bindings.json'
                native_raw=native.read_bytes()
                ports=plan_emitter_current_curve_ports(document,json.loads(native_raw))
                curve_ports={key:value['curve_ports'] for key,value in ports['emitters'].items()}
                refs.extend([dict(path=str(namespace),sha256=hashlib.sha256(ns_raw).hexdigest()),
                             dict(path=str(native),sha256=hashlib.sha256(native_raw).hexdigest())])
            if pipeline:
                motion_path=pipeline/'motion_bindings.json';motion_raw=motion_path.read_bytes()
                if len(motion_raw)>24*1024*1024:raise ValueError('CONTROLLER_SAVED_MOTION_BUDGET')
                if hashlib.sha256(motion_raw).hexdigest()!=prepared['source_inputs'].get(str(motion_path)):
                    raise ValueError('CONTROLLER_SAVED_MOTION_CHANGED')
                motion=json.loads(motion_raw)
                if motion.get('source_engine')!=summary['source']['engine']:
                    raise ValueError('CONTROLLER_SAVED_MOTION_ENGINE_MISMATCH')
                refs.append(dict(path=str(motion_path),sha256=hashlib.sha256(motion_raw).hexdigest()))
            else:motion=plan_motion(summary)
            motion.setdefault('source_module_graphs',{}).update(graphs)
            for _ in range(1+sum(len(c['source_module_graphs']) for c in candidates)):
                if not reuse_source_policy_graphs(motion,candidates)['joined']:break
            else:raise ValueError('CONTROLLER_CACHE_CLOSURE_DID_NOT_CONVERGE')
            selected={r['emitter'] for r in system.get('emitter_stage_owners',[])}
            motion['emitter_stage_scripts']={k:v for k,v in motion.get('emitter_stage_scripts',{}).items() if k in selected}
            batch=inspect_source_emitter_batch(motion,system['source_sha256'],curve_ports_by_emitter=curve_ports)
            findings=batch['findings']
            systems.append(dict(asset=system['asset'],source_sha256=system['source_sha256'],
                summary_sha256=hashlib.sha256(raw).hexdigest(),rows=findings,
                counts=dict(Counter(r['status'] for r in findings)),runtime_admitted=False))
        except (OSError,ValueError,KeyError,TypeError) as error:
            diagnostics.append(dict(OWNER=str(path),REASON_CODE='CURRENT_CONTROLLER_PREFLIGHT_UNASSESSED',
                INPUT_STATE=system['asset'],EXPECTED='Source identified saved callers plus exact shared module bodies',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_SYSTEM_UNASSESSED_CONTINUE_SIBLINGS'))
    causes={}
    for system in systems:
        for row in system['rows']:
            key=row['status']+'::'+str(row.get('reason'))+'::'+str(row.get('detail'))
            group=causes.setdefault(key,dict(status=row['status'],reason=row.get('reason'),detail=row.get('detail'),consumers=[]))
            group['consumers'].append(dict(asset=system['asset'],emitter=row.get('emitter'),
                stage=row.get('stage'),call=row.get('call'),module=row.get('module'),version=row.get('version')))
    repo=Path(__file__).resolve().parents[2]
    owner_dir=repo/'tools/ue_asset_tool/src/ueassettool'
    for name in ('birth_program.py','module_eval.py','module_graph.py','motion_plan.py',
                 'binding_plan.py','contracts.py','curve.py','renderer_plan.py'):
        path=owner_dir/name
        refs.append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    for system in systems:
        source=next(r for r in report['retained_dependency_join']['systems'] if r['asset']==system['asset'])
        refs.append(dict(path=source['source_summary'],sha256=system['summary_sha256']))
    counts=Counter(r['status'] for s in systems for r in s['rows'])
    mechanisms={}
    for s in systems:
        for row in s['rows']:
            key=str(row.get('module'))+'|'+str(row.get('version'))
            group=mechanisms.setdefault(key,dict(module=row.get('module'),requested_version=row.get('version'),
                consumers=[],counts={}))
            group['consumers'].append(dict(asset=s['asset'],emitter=row.get('emitter'),call=row.get('call')))
            group['counts'][row['status']]=group['counts'].get(row['status'],0)+1
    ready=counts['BODY_LOWERED']+counts['COMPOSED_BODY_LOWERED'];total=sum(counts.values())
    return dict(schema='solum.current-controller-preflight/v1',systems=systems,
        diagnostic_code=dict(function='assess_current_controller_preflight',
            sha256=hashlib.sha256(inspect.getsource(assess_current_controller_preflight).encode()).hexdigest()),
        shared_causes=list(causes.values()),shared_source_refs=refs,independent_diagnostics=diagnostics,
        counts=dict(counts),mechanism_groups=list(mechanisms.values()),
        lowering_progress=dict(closed=ready,total=total,remaining=total-ready,
            percent=round(100*ready/total,2) if total else None,
            scope='Current selected controller-call BODY lowering, NOT native scheduling/whole effect implementation'),
        policy='Current source body lowering only;composed scheduling/world inputs/native admission/source parity stay separate')


def retain_current_controller_preflight(previous):
    """Never discard a retained batch just because the cheap run omitted its flag.

    Changes revoke current credit but preserve its exact prior evidence for a
    scoped refresh. Invalidating is not deletion or a demand for a full audit.
    """
    if not isinstance(previous,dict):return None
    refs=previous.get('shared_source_refs',[])
    changed=[]
    code=previous.get('diagnostic_code')
    if code and (code.get('function')!='assess_current_controller_preflight' or
            code.get('sha256')!=hashlib.sha256(inspect.getsource(assess_current_controller_preflight).encode()).hexdigest()):
        changed.append('DIAGNOSTIC_FUNCTION_CHANGED')
    if not refs:changed.append('NO_DEPENDENCY_IDENTITIES')
    for ref in refs:
        try:
            hasher=hashlib.sha256()
            with Path(ref['path']).open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):hasher.update(block)
            if hasher.hexdigest()!=ref['sha256']:changed.append(ref['path'])
        except (OSError,KeyError,TypeError):changed.append(ref.get('path','INVALID_REF'))
    return dict(previous,reuse_validation=dict(status='CURRENT_HASHES_MATCH' if not changed else 'STALE_REFRESH_ONLY_AFFECTED',
        changed_dependencies=changed,current_credit_allowed=not changed))


def validate_native_dispatch_counts(physical):
    """Validate causal receipt counters, not an obsolete fixed sample count."""
    bodies=physical.get('programs',[])
    spawn=[p for p in bodies if str(p.get('source_identity','')).endswith('.SpawnScript') and p.get('stage') is None]
    update=[p for p in bodies if str(p.get('source_identity','')).endswith('.UpdateScript') and p.get('stage') in (None,'update')]
    append=[p for p in bodies if str(p.get('source_identity','')).endswith('.SpawnScript')
            and p.get('stage')=='append_spawn_and_update'
            and p.get('survivors_bit_preserved') and p.get('newborn_fractional_age_verified')]
    if (not bodies or len({p['source_identity'] for p in spawn})!=physical.get('spawn_programs_executed')
            or len(update)+len(append)!=physical.get('update_dispatches')
            or len(spawn)+len(update)+len(append)!=len(bodies)
            or not physical.get('compaction')
            or physical.get('compaction_dispatches')!=len(physical['compaction'])):
        raise ValueError('NATIVE_GPU_BODY_COMPACTION_COUNTERS_DISAGREE')
    return dict(body_receipt_records=len(bodies),spawn_dispatches=len(spawn)+len(append),
                update_dispatches=len(update)+len(append),
                body_dispatches=len(spawn)+len(update)+2*len(append))


def revalidate_retained_gpu_codegen(base, manifest, repo):
    """Prove unchanged GLSL from current compiler, retaining original bytecode receipts.

    No build/GPU run and no mutation of the original manifest. A changed source,
    layout or output revokes reuse; adding an unrelated opcode need not erase it.
    """
    from ueassettool.gpu_particle_program import compile_gpu_particle_program
    inputs={}
    paths=(base/'source_component_runtime_bundle.json',base/'decoded_source.json',
        base.parents[1]/'source_native_curve_bindings.json')
    for path in paths:
        if path.stat().st_size>16*1024*1024:raise ValueError('GPU_REUSE_INPUT_BUDGET')
        raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if manifest.get('input_identities',{}).get(str(path))!=digest:
            raise ValueError('GPU_REUSE_INPUT_HASH_CHANGED:'+str(path))
        inputs[path.name]=json.loads(raw)
    packet=inputs['source_component_runtime_bundle.json'];source=inputs['decoded_source.json']
    if source['source']['engine']!='5.1.1-23901901 ++UE5+Release-5.1' \
            or packet['source']['sha256']!=source['source']['sha256']:
        raise ValueError('GPU_REUSE_SOURCE_IDENTITY_CHANGED')
    bodies={}
    for row in packet['particle_stage_preflight']['rows']:
        for stage in ('spawn','update'):
            program=row[stage];identity=program['source_identity']
            if identity in bodies:raise ValueError('GPU_REUSE_BODY_AMBIGUOUS')
            bodies[identity]=program
    outputs=[]
    for old in manifest['programs']:
        if any(row['source_identity']==old['source_identity'] for row in outputs):
            raise ValueError('GPU_REUSE_PROGRAM_AMBIGUOUS')
        program=bodies.get(old['source_identity'])
        if program is None:raise ValueError('GPU_REUSE_SOURCE_BODY_MISSING')
        layout={f['name']:(f['kind'],f['width']) for f in old['field_layout']}
        if len(layout)!=len(old['field_layout']):raise ValueError('GPU_REUSE_LAYOUT_AMBIGUOUS')
        shader,current=compile_gpu_particle_program(program,inputs['source_native_curve_bindings.json'],
            source_revision=manifest['source_revision'],field_layout=layout,
            previous_snapshots=old['source_previous_snapshots'],
            birth_zero_fields={name:layout[name] for name in old['source_birth_zero_fields']},
            initial_snapshots=old['source_initial_snapshots'],source_unique_id=old['source_unique_id'],
            source_spawn_schedule=old['source_spawn_schedule'])
        digest=hashlib.sha256(shader.encode()).hexdigest()
        if digest!=old['shader_sha256'] or current['program_sha256']!=old['program_sha256']:
            raise ValueError('GPU_REUSE_CURRENT_CODEGEN_CHANGED:'+old['source_identity'])
        outputs.append(dict(source_identity=old['source_identity'],shader_sha256=digest))
    compiler=repo/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
    return dict(path=str(compiler),sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
        compatibility='CURRENT_CODEGEN_BYTE_IDENTICAL_TO_RETAINED_SHADERS',outputs=outputs,
        new_gpu_execution=False,full_parent_parity=False)


def reconcile_delivery_slices(report, repo):
    """Validate retained implementation slices independently, not whole-parent PASS.

    A stale bytecode/compiler pair cannot erase unrelated CPU evidence. Nor can
    a controlled GPU receipt close production scheduling, renderers or siblings.
    No artifact is executed here; hashes and exact receipt scope are retained.
    """
    facts=[]; failures=[]
    def verify(identity, scope, owner, function):
        try:
            result=function()
            facts.append(dict(id=identity,status='RETAINED_SCOPE_VERIFIED',scope=scope,
                              owner=owner,evidence=result,full_parent_closed=False))
        except (OSError,ValueError,KeyError,TypeError) as error:
            failures.append(dict(OWNER=owner,REASON_CODE='DELIVERY_EVIDENCE_NOT_CURRENT',
                INPUT_STATE=identity,EXPECTED=scope,ACTUAL=str(error),
                ACTION_TAKEN='KEEP_SLICE_UNASSESSED_CONTINUE_INDEPENDENT_SLICES'))
            facts.append(dict(id=identity,status='UNASSESSED',scope=scope,owner=owner,
                              reason=str(error),full_parent_closed=False))
    def load(path):
        if path.stat().st_size>4*1024*1024:raise ValueError('DELIVERY_RECEIPT_BUDGET')
        raw=path.read_bytes()
        return json.loads(raw),dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
    def matches(path,digest):
        if not isinstance(digest,str) or len(digest)!=64:raise ValueError('MISSING_EXPECTED_HASH:'+str(path))
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        if actual!=digest:raise ValueError('HASH_CHANGED:'+str(path))
        return dict(path=str(path),sha256=actual)
    # Only receipts whose decoded/root/parent identity was already independently
    # joined are eligible. Empty receipts do not manufacture a success.
    for item in report.get('retained_controller_receipts',{}).get('receipts',[]):
        path=Path(item['path']);base=path.parent
        def controller(item=item,base=base):
            r=item['receipt']
            ref=matches(base/'source_component_runtime_bundle.json',r['packet_sha256'])
            if (r.get('status')!='PASS' or not r.get('partial_bind_rejected')
                    or r.get('rendered_frames')!=0 or r.get('emitter_controllers_bound')!=12):
                raise ValueError('SOURCE_CONTROL_SCOPE_OR_ATOMIC_BIND_CHANGED')
            rows=r['emission_receipts']
            cpu=[x for x in rows if x.get('execution')=='CPU_TYPED_SOURCE_POOL']
            if len(cpu)!=6 or any(not isinstance(x.get('actual_births'),int) or x['actual_births']<1
                    or x.get('actual_births')!=x.get('active_requested_births')
                    or x.get('alive_at_end')!=0 or x.get('updates',0)<1 for x in cpu):
                raise ValueError('CPU_SOURCE_BIRTH_UPDATE_DEATH_SCOPE_CHANGED')
            return dict(receipt=dict(path=item['path'],sha256=item['sha256']),runtime=ref,
                        asset=item['asset'],controllers=12,cpu_pools=6,
                        current_binary_revalidated=False,visual_parity=False)
        verify('SOURCE_CONTROLLER_CPU_SLICE::'+item['asset'],
               'Retained exact source controller/CPU6 lifecycle under controlled inputs',
               'SolumVfxRuntime.SourceParticleStep',controller)
        def gpu_programs(base=base):
            m,ref=load(base/'gpu_programs/manifest.json')
            if (m.get('status')!='COMPILE_PASS' or m.get('programs_compiled')!=12
                    or len(m.get('programs',[]))!=12 or m.get('gpu_emitters_required')!=6
                    or m.get('rejects')!=[]):
                raise ValueError('SOURCE_GPU_PROGRAM_SET_NOT_COMPLETE')
            compiler_path=repo/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
            if hashlib.sha256(compiler_path.read_bytes()).hexdigest()==m['compiler_source_sha256']:
                compiler=matches(compiler_path,m['compiler_source_sha256'])
            else:
                compiler=revalidate_retained_gpu_codegen(base,m,repo)
            refs=[]
            for p in m['programs']:
                refs.append(matches(base/'gpu_programs'/p['source_filename'],p['shader_sha256']))
                refs.append(matches(base/'gpu_programs'/p['spirv_filename'],p['spirv_sha256']))
            return dict(manifest=ref,compiler=compiler,programs=12,artifacts=refs,
                        source_rng_order_parity=False,production_connected=False)
        verify('SOURCE_GPU_BODY_COMPILATION::'+item['asset'],
               '12 original GPU Spawn/Update programs with current compiler and retained bytecode',
               'ueassettool.gpu_particle_program',gpu_programs)
    def native_gpu():
        physical,ref=load(repo/'_work/vfx_compute_native_v1/physical_spawn_proof.json')
        candidate,cref=load(repo/'_work/vfx_compute_native_v1/manifest.json')
        if physical.get('status')!='PASS' or physical.get('process_exit')!=0 or not physical.get('gpu_executed'):
            raise ValueError('NATIVE_GPU_EXECUTION_RECEIPT_NOT_PASS')
        owner=matches(repo/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h',
                      candidate['diagnostic_probe']['native_resource_owner_sha256'])
        binary=matches(Path(candidate['candidate_jni']),candidate['candidate_jni_sha256'])
        if physical.get('native_sha256')!=binary['sha256']:
            raise ValueError('NATIVE_GPU_PROOF_BINARY_MISMATCH')
        diagnostics=physical.get('diagnostic_sources',{})
        if len(diagnostics)!=3:raise ValueError('NATIVE_GPU_DIAGNOSTIC_PROVENANCE_MISSING')
        for p,digest in diagnostics.items():matches(repo/p,digest)
        if not physical.get('resident_body_resources') or physical.get('update_current_particle_cpu_uploads')!=0:
            raise ValueError('RESIDENT_GPU_SCOPE_NOT_VERIFIED')
        # A newer receipt may add real update cases. Do not reject it merely
        # because an old summary had 30 rather than 36 dispatch records.
        dispatch_counts=validate_native_dispatch_counts(physical)
        identified=[]
        for item in report.get('retained_controller_receipts',{}).get('receipts',[]):
            path=Path(item['path']).parent/'gpu_programs/manifest.json'
            if hashlib.sha256(path.read_bytes()).hexdigest()==physical.get('manifest_sha256'):
                m,_=load(path);identified.append(m)
        if len(identified)!=1:raise ValueError('NATIVE_GPU_PROGRAM_MANIFEST_NOT_UNIQUE_OR_CHANGED')
        shaders={p['source_identity']:p['spirv_sha256'] for p in identified[0]['programs']}
        if set(p.get('source_identity') for p in physical['programs'])!=set(shaders) or any(
                (p.get('stage')!='append_spawn_and_update' and
                 p.get('spirv_sha256')!=shaders.get(p.get('source_identity')))
                or not p.get('actual_compute_dispatch') or not p.get('readback_received')
                for p in physical['programs']):
            raise ValueError('NATIVE_GPU_BYTECODE_OR_ACTUAL_DISPATCH_NOT_MATCHED')
        return dict(receipt=ref,candidate=cref,owner=owner,binary=binary,
                    dispatch_counts=dispatch_counts,
                    compaction_dispatches=physical.get('compaction_dispatches'),
                    controlled_inputs_only=True,production_connected=False,rendered_frames=0)
    verify('RESIDENT_GPU_NATIVE_SLICE','Retained native GPU bodies/resources, not complete-effect renderer',
           'SolumVfxSourceGpuResources',native_gpu)
    verified={r['id'] for r in facts if r['status']=='RETAINED_SCOPE_VERIFIED'}
    executed={}
    for item in report.get('retained_controller_receipts',{}).get('receipts',[]):
        asset=item['asset']
        if 'SOURCE_CONTROLLER_CPU_SLICE::'+asset not in verified:continue
        gpu_ok=('SOURCE_GPU_BODY_COMPILATION::'+asset in verified
                and 'RESIDENT_GPU_NATIVE_SLICE' in verified)
        for row in item['receipt']['emission_receipts']:
            cpu=row.get('execution')=='CPU_TYPED_SOURCE_POOL'
            gpu=(gpu_ok and row.get('execution')=='NATIVE_GPU_SOURCE_POOL_RENDERER_MIRROR'
                 and row.get('body_dispatches',0)>0 and row.get('compaction_dispatches',0)>0
                 and row.get('cpu_body_execution')==0 and row.get('alive_at_end')==0)
            if cpu or gpu:executed[row['source_particle_stage']]=(item,row)
    emitter_rows=[]
    for system in report.get('retained_dependency_join',{}).get('systems',[]):
        for emitter in system.get('emitter_stage_owners',[]):
            spawn=emitter.get('stages',{}).get('spawn_script');entry=executed.get(spawn)
            emitter_rows.append(dict(asset=system['asset'],emitter=emitter['emitter'],
                source_stages=emitter.get('stages',{}),
                status='SCOPED_BODY_EXECUTION_VERIFIED' if entry else 'UNASSESSED_CURRENT_BODY_EXECUTION',
                receipt_ref=entry[0]['path'] if entry else None,
                execution=entry[1]['execution'] if entry else None,
                full_source_inputs_and_parent_consumers_verified=False,
                remaining_action=('Reuse proved bodies;connect exact owner/current inputs/renderers without repeating controlled proof'
                    if entry else 'Locate current complete source bodies/ports and match existing execution evidence; absence of receipt is not absence of code')))
    covered=sum(r['status']=='SCOPED_BODY_EXECUTION_VERIFIED' for r in emitter_rows)
    body_coverage=dict(closed=covered,total=len(emitter_rows),remaining=len(emitter_rows)-covered,
        percent=round(100*covered/len(emitter_rows),2) if emitter_rows else None,
        scope='Distinct enabled emitter bodies with retained source-identified controlled execution;NOT full VFX adaptation or full-branch UE parity',
        rows=emitter_rows,denominator_policy='Selected enabled emitter identities; duplicates at parent instance level do not manufacture new body capabilities')
    remaining=[]
    for system in report.get('systems',[]):
        renderers=[r for r in report.get('renderer_reconciliation',{}).get('renderers',[])
                   if r['asset']==system['asset']]
        remaining.append(dict(asset=system['asset'],instance_count=system['instance_count'],
            renderers=len(renderers),renderer_owners=[r['owner'] for r in renderers],
            current_packet_rows=sum(r.get('current_binding') is not None for r in renderers),
            scoped_particle_rows=sum(bool(r.get('scoped_source_particle_receipts')) for r in renderers),
            full_parent_binding_verified=False,
            action='Join source controller/current inputs, complete particle streams and original material/renderer consumers; reuse scoped slices above',
            closure='All selected instances: actual source data/current execution/restore and source parity, not symbols or host artifact count'))
    return dict(schema='solum.current-delivery-reconciliation/v1',slices=facts,
        retained_scope_verified=sum(r['status']=='RETAINED_SCOPE_VERIFIED' for r in facts),
        unassessed_slices=sum(r['status']=='UNASSESSED' for r in facts),
        independent_diagnostics=failures,remaining_system_bindings=remaining,
        source_body_execution_coverage=body_coverage,
        final_implementation_percent=None,
        reason='These receipts close bounded implementation slices, not all selected source contracts; do not turn their ratio into VFX completion',
        repeat_policy='Reuse exact current hashes; reverify only changed identity/consumer or explicitly missing proof')


def assess_retained_parent_decals(report, root):
    """Reuse existing owner material packets for exact parent decal identities.

    Other owners in a shared packet are not parent consumers. Compiled mobile
    decal artifacts do not certify native registration or desktop DBuffer.
    """
    components=[r for r in report.get('components',[]) if r.get('class')=='DecalComponent']
    if not components:return dict(rows=[],independent_diagnostics=[])
    base=Path(root)/'owner_materials/mobile_component_volume'
    programs=assess_prepared_material_programs([base/'program_receipt.json'])
    bindings,refs,diagnostics=read_binding_inputs([base/'runtime_bindings.json'])
    selected={r.get('material') for r in components};joined={};inputs=[]
    for index,program in enumerate(programs['programs']):
        try:
            path=Path(program['source_material'])
            if path.stat().st_size>4*1024*1024:raise ValueError('PARENT_DECAL_SOURCE_BUDGET')
            raw=path.read_bytes();document=json.loads(raw);source=document['source']
            identities={r['object'] for r in document.get('roots',[])} & selected
            for identity in identities:joined[identity]=(index,program,source)
            if identities:inputs.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),
                source_sha256=source['sha256'],source_identity=sorted(identities)))
        except (OSError,ValueError,KeyError,TypeError) as error:
            diagnostics.append(dict(OWNER=program.get('id'),REASON_CODE='PARENT_DECAL_SOURCE_UNASSESSED',
                INPUT_STATE=program.get('source_material'),EXPECTED='Exact saved source material identity',
                ACTUAL=str(error),ACTION_TAKEN='CONTINUE_INDEPENDENT_MATERIALS_NO_CREDIT'))
    owner=report.get('parent_source',{}).get('package');rows=[]
    for component in components:
        entry=joined.get(component['material'])
        matching=[r for r in bindings if r.get('owner')==owner and r.get('material')==component['material']]
        binding=matching[0] if len(matching)==1 else None
        verified=bool(entry and entry[1].get('artifact_verified') and entry[1].get('shader_source_verified'))
        rows.append(dict(component=component['identity'],material=component['material'],
            source_identified=bool(entry),program_ref='#/retained_parent_decals/programs/programs/'+str(entry[0]) if entry else None,
            host_artifact_verified=verified,binding=binding,physical_executed=False,
            remaining_boundary=(binding.get('reason_code') if binding and binding.get('state')=='BLOCKED'
                else 'CURRENT_PARENT_DECAL_REGISTRATION_AND_SOURCE_INPUTS'),
            status='PARTIAL_HOST_MATERIAL' if verified else 'UNASSESSED',
            policy='Source decoder/compiled shader is reusable;parent consumer/temporal parity still unproved'))
    return dict(schema='solum.parent-retained-decal-join/v1',rows=rows,programs=programs,
        source_inputs=inputs,binding_inputs=refs,independent_diagnostics=diagnostics,
        source_identified=sum(r['source_identified'] for r in rows),
        host_artifact_verified=sum(r['host_artifact_verified'] for r in rows),
        physical_executed=0)


def reconcile_renderer_inputs(report, path, repo):
    """Join every selected renderer to saved dataset contracts, not other effects.

    The ':' -> '.' alias is exactly the existing Java import boundary's alias.
    It is applied only after the complete selected system path, never by suffix.
    Source/compiler witnesses cannot certify draw execution or current wiring.
    """
    diagnostics=[];rows=[];inputs=[];owners=[]
    def issue(owner, reason, actual, expected):
        diagnostics.append(dict(OWNER=owner,REASON_CODE=reason,
            INPUT_STATE='SAVED_RENDERER_INPUT_RECONCILIATION',EXPECTED=expected,
            ACTUAL=actual,ACTION_TAKEN='NO_CREDIT_CONTINUE_INDEPENDENT_RENDERERS'))
    try:
        if path.stat().st_size>12*1024*1024:raise ValueError('RENDERER_INPUT_BUDGET')
        raw=path.read_bytes();document=json.loads(raw)
        supplied=document['current_material_dataset_bundle']['rows']
        if not isinstance(supplied,list):raise ValueError('RENDERER_INPUT_ROWS_NOT_LIST')
        inputs.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()))
    except (OSError,ValueError,KeyError,TypeError) as error:
        issue(str(path),'RENDERER_INPUT_DOCUMENT_UNAVAILABLE',str(error),'Bounded saved dataset rows')
        supplied=[]
    # This reads real declarations as routing candidates, not semantic proof.
    fields={}
    for relative,symbols in (
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
         ('RendererMaterialBindings','public enum Field')),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java',
         ('sourceRendererMaterialBindings',)),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java',
         ('SourceMaterialHostInputs','sourceMaterialBindings','writeMesh'))):
        try:
            content=(repo/relative).read_bytes();text=content.decode()
            locations=[dict(symbol=s,line=text[:text.index(s)].count('\n')+1)
                       for s in symbols if s in text]
            owners.append(dict(path=relative,sha256=hashlib.sha256(content).hexdigest(),
                locations=locations,scope='CURRENT_CODE_LOCATION_NOT_EXECUTION_PROOF'))
            if 'public enum Field' in text:
                enum=text.split('public enum Field {',1)[1].split('public final String sourceName',1)[0]
                fields={name:int(width) for name,width in re.findall(r'\("([^"]+)",(\d+)',enum)}
        except (OSError,UnicodeError) as error:
            issue(relative,'RENDERER_CURRENT_OWNER_UNAVAILABLE',str(error),'Current canonical owner')
    index={}
    selected={r['asset'] for r in report.get('renderer_reconciliation',{}).get('renderers',[])}
    for i,row in enumerate(supplied):
        if not isinstance(row,dict):
            issue(str(path)+'#/rows/'+str(i),'RENDERER_INPUT_ROW_INVALID',type(row).__name__,'Object row')
            continue
        asset=row.get('effect')
        if not isinstance(asset,str):
            issue(str(path)+'#/rows/'+str(i),'RENDERER_INPUT_EFFECT_INVALID',asset,'String effect identity')
            continue
        if asset not in selected:continue
        renderer=row.get('renderer')
        if not isinstance(renderer,str) or not renderer.startswith(asset+':'):
            issue(str(renderer),'RENDERER_INPUT_IDENTITY_INVALID',renderer,'Exact system:emitter.renderer')
            continue
        identity=asset+'.'+renderer[len(asset)+1:]
        index.setdefault(identity,[]).append((i,row))
    for renderer in report.get('renderer_reconciliation',{}).get('renderers',[]):
        owner=renderer['owner'];matches=index.get(owner,[])
        row=dict(owner=owner,asset=renderer['asset'],source_identity_matches=renderer.get('source_identity_matches'),
            current_binding=renderer.get('current_binding'),full_closed=False,
            source_contract_ref=None,source_input_status='UNASSESSED',remaining=[])
        if renderer.get('consumer_domain')=='SOURCE_COMPONENT_INSTANCE':
            row.update(source_input_status='NOT_APPLICABLE_COMPONENT_OUTPUT',
                remaining=['SOURCE_COMPONENT_CLASS_AND_CURRENT_CAMERA_ACTION_EXECUTOR'])
        elif len(matches)!=1:
            row['remaining']=['EXACT_SAVED_RENDERER_DATASET_JOIN']
            issue(owner,'RENDERER_INPUT_JOIN_NOT_UNIQUE',len(matches),'Exactly one selected renderer dataset row')
        else:
            i,saved=matches[0];contract=saved.get('source_renderer_material') or {}
            if not isinstance(contract,dict):
                issue(owner,'RENDERER_INPUT_CONTRACT_INVALID',type(contract).__name__,'Object source contract')
                row['remaining']=['VALID_SOURCE_RENDERER_CONTRACT'];rows.append(row);continue
            row['source_contract_ref']=str(path)+'#/current_material_dataset_bundle/rows/'+str(i)
            mask=contract.get('compiled_mask');banks=contract.get('bank_fields');programs=contract.get('source_programs')
            invalid=[]
            if (contract.get('schema')!='solum.vfx-source-renderer-material/v1' or
                    contract.get('stream_contract')!='SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1' or
                    contract.get('host_policy')!='PARTICLE_BINDINGS_EXCLUDE_HOST_STORE' or
                    not re.fullmatch(r'[0-9a-f]{64}',str(contract.get('source_capture_sha256','')))):
                invalid.append('SOURCE_STREAM_PROVENANCE')
            if (contract.get('source_renderer')!=saved['renderer'] or
                    contract.get('source_emitter')!=saved.get('emitter') or
                    contract.get('source_version')!='5.1.1' or
                    not renderer.get('source_identity_matches')):invalid.append('SOURCE_RENDERER_IDENTITY_OR_VERSION')
            if type(mask) is not int or not 0<=mask<=15:invalid.append('COMPILED_MASK')
            if not isinstance(banks,list) or len(banks)!=4:invalid.append('BANK_SHAPE')
            elif type(mask) is int and 0<=mask<=15:
                for bank,field in enumerate(banks):
                    if mask & (1<<bank):
                        if not isinstance(field,str) or fields.get(field)!=4:invalid.append('CURRENT_BANK_FIELD:'+str(field))
                    elif field is not None:invalid.append('UNBOUND_BANK_FIELD:'+str(field))
            defaults=contract.get('source_vf_defaults')
            if (not isinstance(defaults,list) or len(defaults)!=17 or
                    any(type(v) not in (int,float) or not math.isfinite(v) for v in defaults)):
                invalid.append('SOURCE_VF_DEFAULTS')
            random=contract.get('random_field')
            if random is not None and (not isinstance(random,str) or fields.get(random)!=1):
                invalid.append('CURRENT_RANDOM_FIELD:'+str(random))
            if (not isinstance(programs,list) or not 1<=len(programs)<=2 or
                    any(not isinstance(p,dict) or p.get('source_synchronized') is not True or
                        p.get('compile_status')!='NCS_UpToDate' or
                        not str(p.get('path','')).startswith(str(saved.get('emitter'))+'.') or
                        not re.fullmatch(r'[0-9A-Fa-f]{32}',str(p.get('version',''))) or
                        not re.fullmatch(r'[0-9a-f]{64}',str(p.get('attributes_sha256','')))
                        for p in programs)):invalid.append('SOURCE_COMPILED_PROGRAM_WITNESS')
            if saved.get('unresolved'):invalid.append('SAVED_DATASET_UNRESOLVED')
            row.update(compiled_mask=mask,bank_fields=banks,random_field=random,
                source_input_status='SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE' if not invalid else 'SOURCE_INPUT_REVIEW_REQUIRED',
                input_failures=invalid,
                remaining=invalid+['CURRENT_PARTICLE_VALUES_AND_MATERIAL_PROVIDER_WIRING',
                    'SOURCE_MATERIAL_GEOMETRY_TEXTURE_DRAW_RECEIPT'])
            for failure in invalid:issue(owner,'RENDERER_INPUT_CONTRACT_UNASSESSED',failure,'Exact source contract/current field route')
        rows.append(row)
    return dict(schema='solum.parent-renderer-input-reconciliation/v1',rows=rows,
        counts=dict(Counter(r['source_input_status'] for r in rows)),provenance=inputs,
        current_owner_candidates=owners,independent_diagnostics=diagnostics,
        policy='Exact source/dataset/current storage join only; no shader/draw or complete renderer credit')


def reconcile_identity_sidecar(path, allowed_roots):
    """Recover named artifact identities, never infer unlisted build inputs.

    Stream hashes inside approved code/evidence roots only. Record unavailable
    and changed siblings without executing anything or reading private paths.
    """
    rows=[];diagnostics=[];roots=[Path(r).resolve() for r in allowed_roots]
    try:
        if not roots:raise ValueError('IDENTITY_ALLOWED_ROOTS_REQUIRED')
        if path.stat().st_size>64*1024:raise ValueError('IDENTITY_SIDECAR_BUDGET')
        raw=path.read_bytes();lines=raw.decode('utf-8').splitlines()
        for index,line in enumerate(lines):
            try:
                match=re.fullmatch(r'([0-9a-f]{64}) [ *](.+)',line)
                if not match:raise ValueError('IDENTITY_SIDECAR_LINE_INVALID')
                expected,name=match.groups();candidate=Path(name)
                if not candidate.is_absolute():candidate=roots[0]/candidate
                resolved=candidate.resolve()
                approved=any(resolved.is_relative_to(root) for root in roots)
                # Android/proot exposes the same repo through bind-mount
                # aliases; lexical resolve alone does not canonicalize them.
                # Admit an alias only by filesystem identity of its ancestor,
                # never basename/suffix similarity or a broad /mnt root.
                if not approved:
                    for parent in resolved.parents:
                        for root in roots:
                            try:approved=parent.samefile(root)
                            except OSError:continue
                            if approved:break
                        if approved:break
                if not approved:
                    state='OUTSIDE_ALLOWED_ROOTS_NOT_READ';digest=None
                elif not resolved.is_file():state='ARTIFACT_UNAVAILABLE';digest=None
                else:
                    hasher=hashlib.sha256()
                    with resolved.open('rb') as stream:
                        for block in iter(lambda:stream.read(1024*1024),b''):hasher.update(block)
                    digest=hasher.hexdigest();state='CURRENT_BYTES_MATCH' if digest==expected else 'CURRENT_BYTES_CHANGED'
                rows.append(dict(recorded_path=name,expected_sha256=expected,current_sha256=digest,state=state))
            except (OSError,ValueError,UnicodeError) as error:
                diagnostics.append(dict(OWNER=str(path),REASON_CODE='IDENTITY_SIDECAR_ROW_UNASSESSED',
                    INPUT_STATE=dict(line=index+1),EXPECTED='SHA256 plus path inside approved roots',ACTUAL=str(error),
                    ACTION_TAKEN='NO_IDENTITY_CREDIT_CONTINUE_SIBLINGS'))
        return dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),rows=rows,
            counts=dict(Counter(r['state'] for r in rows)),independent_diagnostics=diagnostics,
            full_build_dependency_closure_verified=False)
    except (OSError,ValueError,UnicodeError) as error:
        return dict(path=str(path),rows=[],counts={},full_build_dependency_closure_verified=False,
            independent_diagnostics=[dict(OWNER=str(path),REASON_CODE='IDENTITY_SIDECAR_UNASSESSED',
                INPUT_STATE='Saved identity sidecar',EXPECTED='Existing bounded identity list',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_SCOPED_RECEIPT_NO_CURRENT_BUILD_CREDIT')])


def reconcile_component_defaults(report, path, identity_path=None, allowed_identity_roots=()):
    """Retain exact owner's existing physical SCS witness, not full execution.

    An optional sidecar recovers recorded artifact hashes. Unlisted build
    inputs and actual current execution remain unproved even if hashes match.
    """
    diagnostics=[];rows=[];provenance=[]
    try:
        if path.stat().st_size>2*1024*1024:raise ValueError('COMPONENT_RECEIPT_BUDGET')
        raw=path.read_bytes();document=json.loads(raw)
        provenance.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()))
        source=report.get('parent_source',{})
        candidates=[(i,r) for i,r in enumerate(document.get('owners',[])) if isinstance(r,dict)
            and r.get('source',{}).get('package')==source.get('package')
            and r.get('source',{}).get('sha256')==source.get('sha256')
            and r.get('source',{}).get('engine')==source.get('engine')]
        if len(candidates)!=1:raise ValueError('COMPONENT_RECEIPT_PARENT_NOT_UNIQUE')
        index,owner=candidates[0]
        if document.get('status')!='NATIVE_COMPONENT_TREE_PARTIAL_PASS':
            raise ValueError('COMPONENT_RECEIPT_GATE_NOT_ACCEPTED')
        initial=owner.get('initial',{}).get('components',[]);moved=owner.get('moved',{}).get('components',[])
        def normalized(value):return str(value or '').replace('-','').lower()
        for component in report.get('components',[]):
            guid=normalized(component.get('member_guid'))
            a=[r for r in initial if normalized(r.get('member_guid'))==guid and guid]
            b=[r for r in moved if normalized(r.get('member_guid'))==guid and guid]
            valid=(bool(re.fullmatch(r'[0-9a-f]{32}',guid)) and len(a)==1 and len(b)==1 and a[0].get('member_name')==component.get('member_name')
                and b[0].get('member_name')==component.get('member_name') and
                isinstance(a[0].get('native_world'),list) and len(a[0]['native_world'])==16 and
                isinstance(b[0].get('native_world'),list) and len(b[0]['native_world'])==16 and
                all(type(v) in (int,float) and math.isfinite(v) for r in (a[0],b[0]) for v in r['native_world']))
            rows.append(dict(component=component['identity'],member_guid=guid,
                state='RETAINED_SOURCE_COMPONENT_TREE_WITNESS' if valid else 'UNASSESSED_COMPONENT_RECEIPT_JOIN',
                proof_ref=str(path)+'#/owners/'+str(index),build_identity='UNAVAILABLE',
                physical_scope='Historical native component construction and moved transform;not current build/actor/particle parity',
                remaining=['CURRENT_BUILD_AND_PARENT_ACTION_BINDING','CURRENT_WORLD_INPUTS_AND_DOWNSTREAM_CONSUMERS']))
            if not valid:
                diagnostics.append(dict(OWNER=component['identity'],REASON_CODE='COMPONENT_RECEIPT_IDENTITY_OR_SHAPE_UNASSESSED',
                    INPUT_STATE=guid,EXPECTED='Unique exact member name/GUID and finite 4x4 native transforms',
                    ACTUAL=dict(initial=len(a),moved=len(b)),ACTION_TAKEN='NO_CREDIT_CONTINUE_SIBLINGS'))
    except (OSError,ValueError,KeyError,TypeError) as error:
        diagnostics.append(dict(OWNER=str(path),REASON_CODE='COMPONENT_DEFAULT_RECEIPT_UNASSESSED',
            INPUT_STATE='RETAINED_NATIVE_COMPONENT_DEFAULTS',EXPECTED='Exact owner/source scoped receipt',
            ACTUAL=str(error),ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_OTHER_FAMILIES'))
    identities=(reconcile_identity_sidecar(identity_path,allowed_identity_roots)
        if identity_path and allowed_identity_roots else None)
    if identities:
        for row in rows:
            row['build_identity']='RECORDED_ARTIFACT_SIDECAR_NOT_FULL_DEPENDENCY_CLOSURE'
            row['build_identity_ref']='#/retained_component_defaults/recorded_build_identities'
    return dict(schema='solum.parent-component-default-reconciliation/v1',rows=rows,
        provenance=provenance,independent_diagnostics=diagnostics,
        recorded_build_identities=identities,
        current_execution_certified=False,full_actor_execution=False,
        policy='Historical subset; unverified complete build dependencies/current execution prevent current physical credit')


def reconcile_current_finish_queue(report):
    """Attach scoped current witnesses to the fixed ledger, never promote parity.

    Source membership and accepted closure are unchanged. This prevents the
    next worker from treating already-proved subsets as completely unknown,
    while keeping missing wiring/proof distinct from a missing implementation.
    """
    ledger=report['completion_ledger'];items=ledger['items']
    preflight=report.get('current_controller_preflight',{})
    current=preflight.get('reuse_validation',{}).get('current_credit_allowed',True)
    def version(value):
        return str(value).replace('-','').upper()
    by_signature={}
    if current:
        for system in preflight.get('systems',[]):
            for index,row in enumerate(system.get('rows',[])):
                key=(system['asset'],row.get('emitter'),row.get('module'),version(row.get('version')))
                by_signature.setdefault(key,[]).append((row,
                    '#/current_controller_preflight/systems/'+str(preflight['systems'].index(system))+'/rows/'+str(index)))
    # A module/name match is insufficient when multiple call instances exist.
    candidates={}
    for item in items:
        if item.get('kind')!='SELECTED_CALL_CONSUMER':continue
        signature=item.get('source_signature',{})
        if signature.get('stage')!='emitter_update_script':continue
        for asset in item.get('affected_assets',[]):
            key=(asset,signature.get('emitter'),signature.get('function'),version(signature.get('version')))
            candidates.setdefault(key,[]).append(item['id'])
    body={r['emitter']:r for r in report.get('current_delivery_reconciliation',{}).get(
        'source_body_execution_coverage',{}).get('rows',[]) if r.get('execution')}
    particle=report.get('current_particle_stage_preflight',{})
    lowered_stages={};failed_stages={};caller_bindings={}
    if particle.get('current_credit_allowed',False):
        for si,system in enumerate(particle.get('rows',[])):
            for ci,call in enumerate(system.get('independent_call_binding_assessment',[])):
                key=(system['asset'],call['emitter'],call['phase']+'_script',call['function'],version(call.get('version')))
                caller_bindings.setdefault(key,[]).append((call,
                    '#/current_particle_stage_preflight/rows/'+str(si)+'/independent_call_binding_assessment/'+str(ci)))
            for ei,row in enumerate(system.get('rows',[])):
                for phase in ('spawn','update'):
                    stage=row.get(phase,{})
                    if stage.get('status')=='LOWERED_NOT_EXECUTED':
                        lowered_stages[(system['asset'],row['emitter'],phase+'_script')]=(
                            '#/current_particle_stage_preflight/rows/'+str(si)+'/rows/'+str(ei)+'/'+phase)
                    elif stage.get('status') in ('REJECTED','BLOCKED_BY_DEPENDENCY'):
                        failed_stages[(system['asset'],row['emitter'],phase+'_script')]=(
                            stage,'#/current_particle_stage_preflight/rows/'+str(si)+'/rows/'+str(ei)+'/'+phase)
    renderer={r['owner']:r for r in report.get('renderer_reconciliation',{}).get('renderers',[])}
    renderer_inputs={r['owner']:(i,r) for i,r in enumerate(
        report.get('current_renderer_inputs',{}).get('rows',[]))}
    actions={r['stable_id']:r for r in report.get('owner_operation_assessment',{}).get('operations',[])}
    decals=report.get('retained_parent_decals',{}).get('rows',[])
    component_witnesses={r['component']:(i,r) for i,r in enumerate(
        report.get('retained_component_defaults',{}).get('rows',[]))}
    materials={};material_inputs=[];material_diagnostics=[];seen_material_paths=set()
    for index,program in enumerate(report.get('retained_material_programs',{}).get('programs',[])):
        if not (program.get('artifact_verified') and program.get('shader_source_verified')):continue
        if program.get('role')=='RESOLVE':continue
        path=Path(program.get('source_material',''))
        if str(path) in seen_material_paths:continue
        seen_material_paths.add(str(path))
        try:
            if path.stat().st_size>4*1024*1024:raise ValueError('MATERIAL_CONTRACT_BUDGET')
            raw=path.read_bytes();source=json.loads(raw)['source']
            package=source['package'];identity=package+'.'+package.rsplit('/',1)[-1]
            materials[identity]='#/retained_material_programs/programs/'+str(index)
            material_inputs.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest(),
                source_identity=identity,source_sha256=source.get('sha256'),engine=source.get('engine')))
        except (OSError,ValueError,KeyError,TypeError) as error:
            # Synthetic resolve programs have no source asset; they cannot
            # silently close a Niagara material requirement.
            material_diagnostics.append(dict(OWNER=str(path),REASON_CODE='MATERIAL_SOURCE_JOIN_UNASSESSED',
                INPUT_STATE=program.get('id'),EXPECTED='Retained source material contract',ACTUAL=str(error),
                ACTION_TAKEN='NO_MATERIAL_REQUIREMENT_CREDIT_CONTINUE_SIBLINGS'))
    source_properties={r['id']:(index,r) for index,r in enumerate(report.get(
        'current_renderer_property_transport',{}).get('requirement_rows',[]))}
    facing_findings={identity:(index,row) for index,row in enumerate(report.get(
        'current_indexed_facing_composition',{}).get('findings',[]))
        for identity in row.get('requirement_ids',[])}
    conditional={row['id']:(index,row) for index,row in enumerate(report.get(
        'current_renderer_conditional_requirements',{}).get('rows',[]))}
    material_preflight=report.get('current_material_closure',{})
    material_rows={row['id']:(index,row) for index,row in enumerate(material_preflight.get('rows',[]))}
    groups={};counts=Counter()
    implementation_rows={r['id']:(index,r) for index,r in enumerate(report.get(
        'implementation_axis',{}).get('rows',[])) if r['status']=='IMPLEMENTED'}
    for item in items:
        material_row=material_rows.get(item['id']) if material_preflight.get('current_credit_allowed') else None
        if material_row:
            index,row=material_row
            item['current_material_preflight_ref']='#/current_material_closure/rows/'+str(index)
        else:item.pop('current_material_preflight_ref',None)
        selected=conditional.get(item['id'])
        if selected:
            index,row=selected
            item['source_branch_selection']=dict(state=row['state'],
                evidence_ref='#/current_renderer_conditional_requirements/rows/'+str(index),
                remaining_action=row['remaining_action'],implementation_credit=False)
        else:item.pop('source_branch_selection',None)
        source_property=source_properties.get(item['id'])
        if source_property:
            index,source_row=source_property
            item['source_property_assessment']=dict(
                evidence_ref='#/current_renderer_property_transport/requirement_rows/'+str(index),
                source_consumer_count=len(source_row['consumers']),
                source_values_available=True,current_execution_credit=False,
                remaining='SOURCE_BRANCH_SELECTION_AND_CURRENT_TYPED_CONSUMER_PROOF',
                scope='Reused Editor loaded-object source values; NOT implementation completion')
        else:item.pop('source_property_assessment',None)
        evidence=[];detail=None
        status='UNASSESSED';boundary='EXACT_CURRENT_CONTRACT_REVIEW'
        if item.get('closed'):
            status='CLOSED';boundary='NONE';evidence=list(item.get('evidence_refs',[]))
        elif item.get('status')=='CONFIRMED_GAP':
            status='CONFIRMED_GAP';boundary=item.get('reason_code')
        if material_row and not item.get('closed') and status!='CONFIRMED_GAP':
            index,row=material_row;evidence.append(item['current_material_preflight_ref'])
            if row['status']=='LOWERED_HOST_ONLY':
                status='PARTIAL';boundary='CURRENT_MATERIAL_BINDINGS_AND_OUTPUT_CONSUMERS_REQUIRED'
            else:
                # Failed source graph/preflight is not proof every material
                # operation is absent. Keep all independent causal producers.
                boundary='EXACT_MATERIAL_PREFLIGHT_REJECTS_OR_SOURCE_DEPENDENCIES'
                detail=json.dumps(row.get('diagnostic') or row.get('consumer_requirements',[]),
                    sort_keys=True,separators=(',',':'))
        if item['kind']=='SELECTED_CALL_CONSUMER' and not item.get('closed'):
            item.pop('containing_stage_failure_refs',None)
            sig=item.get('source_signature',{})
            source_bindings=[]
            for asset in item.get('affected_assets',[]):
                source_bindings.extend(caller_bindings.get((asset,sig.get('emitter'),sig.get('stage'),
                    sig.get('function'),version(sig.get('version'))),[]))
            if len(source_bindings)==1:
                call,ref=source_bindings[0]
                item['source_binding_requirements']=dict(evidence_ref=ref,status=call['status'],
                    active_unresolved_inputs=call.get('binding_analysis',{}).get('active_unresolved_inputs',[]),
                    diagnostic=call.get('diagnostic'),current_execution_credit=False,
                    scope='Exact unique caller source requirements only; NOT code absence or actual current value availability')
            elif source_bindings:
                item['source_binding_requirements']=dict(status='AMBIGUOUS_CALL_OCCURRENCE_NO_CREDIT',
                    candidate_refs=[ref for _,ref in source_bindings],current_execution_credit=False)
            else:item.pop('source_binding_requirements',None)
            for asset in item.get('affected_assets',[]):
                key=(asset,sig.get('emitter'),sig.get('function'),version(sig.get('version')))
                matches=by_signature.get(key,[]) if sig.get('stage')=='emitter_update_script' else []
                if len(matches)==1 and len(candidates.get(key,[]))==1:
                    row,ref=matches[0];evidence.append(ref)
                    if row['status'] in ('BODY_LOWERED','COMPOSED_BODY_LOWERED'):
                        status='PARTIAL';boundary='CURRENT_CONTROLLER_SCHEDULING_AND_SOURCE_INPUTS'
                    else:
                        status=row['status'];boundary=row.get('reason');detail=row.get('detail')
            receipt=body.get(sig.get('emitter'))
            if receipt and sig.get('stage') in ('spawn_script','update_script'):
                evidence.append('#/current_delivery_reconciliation/source_body_execution_coverage')
                status='PARTIAL';boundary='COMPLETE_CURRENT_INPUTS_AND_PARENT_CONSUMERS'
            elif status=='UNASSESSED':
                refs=[lowered_stages[(asset,sig.get('emitter'),sig.get('stage'))]
                    for asset in item.get('affected_assets',[])
                    if (asset,sig.get('emitter'),sig.get('stage')) in lowered_stages]
                if refs:
                    evidence.extend(refs);status='PARTIAL'
                    boundary='CONTAINING_STAGE_LOWERED_CALL_EXECUTION_AND_CURRENT_PORTS_NOT_PROVEN'
                else:
                    failures=[failed_stages[(asset,sig.get('emitter'),sig.get('stage'))]
                        for asset in item.get('affected_assets',[])
                        if (asset,sig.get('emitter'),sig.get('stage')) in failed_stages]
                    if failures:
                        status='BLOCKED_BY_DEPENDENCY'
                        boundary='CONTAINING_SOURCE_STAGE_NOT_LOWERED'
                        detail='; '.join(sorted({str(stage.get('diagnostic',{}).get('ACTUAL') or
                            stage.get('reason') or stage.get('status')) for stage,_ in failures}))
                        evidence.extend(ref for _,ref in failures)
                        # A failed containing stage blocks this call's execution;
                        # it does NOT establish that every call is defective.
                        item['containing_stage_failure_refs']=sorted(ref for _,ref in failures)
        elif item['kind']=='RENDERER_CONSUMER' and not item.get('closed'):
            row=renderer.get(item['id'].removeprefix('RENDERER::'))
            binding=(row or {}).get('current_binding') or {}
            if binding.get('binding_state')=='HOST_BINDABLE_PHYSICAL_UNVERIFIED':
                status='PARTIAL';boundary='NATIVE_DRAW_AND_MATERIAL_INPUT_RECEIPT'
                evidence.append(item['source_ref']+'/current_binding')
            elif binding.get('binding_state')=='BLOCKED':
                status='BLOCKED_BY_DEPENDENCY';boundary='SUPPLIED_RENDERER_PACKET_REJECT'
                evidence.append(item['source_ref']+'/current_binding')
            else:boundary='CURRENT_RENDERER_PACKET_REQUIRED_NOT_PROOF_OF_MISSING_CODE'
            matched=renderer_inputs.get(item['id'].removeprefix('RENDERER::'))
            if matched:
                index,inputs=matched
                item['current_renderer_input_ref']='#/current_renderer_inputs/rows/'+str(index)
                evidence.append(item['current_renderer_input_ref'])
                if status=='UNASSESSED' and inputs['source_input_status']=='SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE':
                    status='PARTIAL';boundary='CURRENT_RENDERER_VALUES_PROVIDER_AND_DRAW_REQUIRED'
        elif item['kind']=='OWNER_ACTION' and not item.get('closed'):
            action=actions.get(item['id'].removeprefix('ACTION::'),{})
            detail=action.get('operation');handler=action.get('existing_handler')
            boundary=('EXISTING_HANDLER_EXACT_CURRENT_CALL_WIRING_UNASSESSED' if handler
                else 'EXACT_NATIVE_OWNER_HANDLER_REVIEW_REQUIRED')
            # A symbol is not an implementation witness. Keep UNASSESSED,
            # but group repeated action types instead of 25 isolated tasks.
            item['existing_handler_candidate']=handler
        elif item['id'].startswith('REQ::MATERIAL_CHAIN_OBJECT::') and not item.get('closed'):
            identity=item['id'].removeprefix('REQ::MATERIAL_CHAIN_OBJECT::')
            ref=materials.get(identity)
            if ref:
                status='PARTIAL';boundary='RETAINED_HOST_MATERIAL_CURRENT_INPUTS_AND_DRAW_REQUIRED'
                evidence.append(ref)
            else:boundary='SOURCE_MATERIAL_CHAIN_CURRENT_PROGRAM_JOIN_REQUIRED'
        elif item['kind'] in ('UNRESOLVED_DEPENDENCY','PARENT_COMPONENT') and not item.get('closed'):
            identity=item['id'].split('::',1)[-1]
            matching=[r for r in decals if (r['material'] if item['kind']=='UNRESOLVED_DEPENDENCY'
                else r['component'])==identity]
            if matching and all(r['host_artifact_verified'] for r in matching):
                status='PARTIAL';boundary='RETAINED_DECAL_MATERIAL_PARENT_CONSUMER_REQUIRED'
                detail=matching[0]['remaining_boundary'];evidence.append('#/retained_parent_decals/rows')
            witness=component_witnesses.get(identity) if item['kind']=='PARENT_COMPONENT' else None
            if witness and witness[1]['state']=='RETAINED_SOURCE_COMPONENT_TREE_WITNESS':
                evidence.append('#/retained_component_defaults/rows/'+str(witness[0]))
                if status=='UNASSESSED':
                    status='PARTIAL';boundary='RETAINED_COMPONENT_DEFAULTS_CURRENT_BUILD_ACTIONS_AND_CONSUMERS_REQUIRED'
        implementation=implementation_rows.get(item['id'])
        if implementation and status=='UNASSESSED':
            index,reviewed=implementation
            status='PARTIAL';boundary=reviewed['binding']
            evidence.append('#/implementation_axis/rows/'+str(index))
        facing=facing_findings.get(item['id'])
        if facing and not item.get('closed'):
            index,finding=facing
            status='CONFIRMED_GAP';boundary=finding['REASON_CODE'];detail=finding['current_condition']
            evidence.append('#/current_indexed_facing_composition/findings/'+str(index))
        item['current_assessment']=dict(status=status,remaining_boundary=boundary,
            detail=detail,evidence_refs=evidence,
            scope='Scoped current witness only; original full-contract closure unchanged')
        counts[status]+=1
        if status=='CLOSED':continue
        key=(item['package'],item['kind'],status,boundary,detail)
        group=groups.setdefault(key,dict(package=item['package'],kind=item['kind'],status=status,
            reason_code=boundary,detail=detail,item_ids=[],owner_refs=set(),
            action='Reuse attached evidence; assess or repair this shared boundary for all listed consumers',
            closure='Exact selected source/current inputs/order plus downstream execution; no guessed partial credit'))
        group['item_ids'].append(item['id'])
        group['owner_refs'].update(c.get('path') for c in item.get('current_code_owners',[]) if c.get('path'))
        if item['kind']=='RENDERER_CONSUMER':
            group['owner_refs'].update(c['path'] for c in report.get('current_renderer_inputs',{}).get(
                'current_owner_candidates',[]))
        handler=item.get('existing_handler_candidate') or {}
        group['owner_refs'].update(handler[k] for k in ('runtime_path','adapter_path') if handler.get(k))
    queue=[]
    for key,group in sorted(groups.items(),key=lambda pair:str(pair[0])):
        group['id']='CURRENT_FINISH::'+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24]
        group['owner_refs']=sorted(group['owner_refs']);group['item_ids'].sort();queue.append(group)
    total=len(items);unknown=counts['UNASSESSED'];closed=counts['CLOSED']
    return dict(schema='solum.parent-current-finish-queue/v1',membership_sha256=ledger['membership_sha256'],
        total=total,counts=dict(counts),remaining_items=total-closed,shared_batches=queue,
        assessed_subset=total-unknown,unassessed_items=unknown,
        assessment_percent=round(100*(total-unknown)/total,2) if total else None,
        full_implementation_percent=None,material_source_inputs=material_inputs,
        independent_diagnostics=material_diagnostics,
        reason='Partial witnesses do not determine the amount of unimplemented behavior; unknown contracts prohibit an exact implementation percent',
        policy='Assessment percentage is knowledge coverage, NOT VFX implementation readiness or elapsed work; fixed original membership and closure stay unchanged')


def assess_selected_native_lut_core(report, catalog_path, source_root, repo, receipt_path):
    """One bounded host batch for retained default-LUT core, not a DI publisher.

    The matching source selects LUT mode in binding_plan before transport.
    This review covers the typed sample operation under declared current ports;
    actual parent receivers, overrides and native GPU dispatch stay open.
    """
    from ueassettool.module_graph import _atomic_json
    ledger=report['completion_ledger'];proof_inputs=[]
    def witness(path,role,expected=None):
        candidate=repo/path if role=='CURRENT_OWNER' else Path(path)
        if candidate.stat().st_size>4*1024*1024:raise ValueError('NATIVE_CORE_INPUT_BUDGET')
        digest=hashlib.sha256(candidate.read_bytes()).hexdigest()
        if expected and digest!=expected:raise ValueError('PINNED_NATIVE_CORE_SOURCE_CHANGED')
        row=dict(role=role,path=str(path),sha256=digest);proof_inputs.append(row);return row
    version='5.1.1-23901901 ++UE5+Release-5.1'
    witness(catalog_path,'SOURCE');native=json.loads(catalog_path.read_bytes())
    if native.get('source_version')!=version:raise ValueError('NATIVE_CORE_VERSION_REQUIRED')
    curve_root=source_root/'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Source/Niagara'
    source_files={
        'Private/NiagaraDataInterfaceCurve.cpp':'dba6437fa325fe1f1d9fca58aa8e771069a0b76928ec691c196602da369ab8e2',
        'Private/NiagaraDataInterfaceVectorCurve.cpp':'192bdbbc17d5dfe29fec3e233a96ea5621245d97c5650b9c13552d638cee51b0',
        'Private/NiagaraDataInterfaceColorCurve.cpp':'fd77746b89c7a378e8471e6fbc5d907a694387e526e9279786b38b5cc4e09092',
        'Classes/NiagaraDataInterfaceCurveBase.h':'c8f9126208f9578d32eb00b79fd31d7b9c6c9ee15e09275d86d42f97ab86a72e'}
    for relative,digest in source_files.items():witness(curve_root/relative,'SOURCE',digest)
    for relative in (
        'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
        'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
        'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java',
        'tools/ue_asset_tool/src/ueassettool/binding_plan.py',
        'tools/ue_asset_tool/src/ueassettool/birth_program.py',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py',
        'tools/ue_asset_tool/src/ueassettool/curve.py',
        'tools/ue_asset_tool/tests/test_native_curve_dimensions.py',
        'tools/ue_asset_tool/tests/test_birth_program.py'):
        witness(relative,'CURRENT_OWNER')
    refs=sorted({r['lookup_ref'] for r in report['current_native_curve_catalog']['rows']})
    payload=dict(source_version=version,lookup_resources={ref:native['lookup_resources'][ref] for ref in refs})
    if not refs or len(refs)>128:raise ValueError('SELECTED_NATIVE_CORE_RESOURCE_BUDGET')
    worker='''import sys,json,unittest
sys.path[:0]=sys.argv[1:3]
from test_native_curve_dimensions import NativeCurveDimensionTests as T
case=T('test_selected_original_lut_resources_execute_current_lookup_in_one_batch')
case.selected_lut_inputs=json.load(sys.stdin)
suite=unittest.TestSuite([case,T('test_five_signatures_execute_current_java_lut_cpu_and_gpu_math'),
T('test_actual_adapter_method_accepts_all_supported_widths_and_keeps_layout_rejects')])
result=unittest.TextTestRunner(stream=sys.stderr).run(suite)
print(json.dumps(dict(status='PASS' if result.wasSuccessful() and not result.skipped else 'FAIL',
tests=result.testsRun,lookup=getattr(case,'selected_lut_result',None))))
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
'''
    run=subprocess.run([sys.executable,'-c',worker,str(repo/'tools/ue_asset_tool/src'),
        str(repo/'tools/ue_asset_tool/tests')],input=json.dumps(payload),capture_output=True,text=True,timeout=100)
    if run.returncode:raise ValueError('NATIVE_CORE_CHECK_FAILED:'+run.stderr[-2000:])
    checked=json.loads(run.stdout)
    if checked.get('status')!='PASS' or checked.get('tests')!=3 or not checked.get('lookup'):
        raise ValueError('NATIVE_CORE_CHECK_RECEIPT_INVALID')
    selected={r['source_class'] for r in report['current_native_curve_catalog']['rows']}
    names={'/Script/Niagara.NiagaraDataInterfaceCurve':'SampleCurve',
           '/Script/Niagara.NiagaraDataInterfaceVectorCurve':'SampleVectorCurve',
           '/Script/Niagara.NiagaraDataInterfaceColorCurve':'SampleColorCurve'}
    ids=sorted({'REQ::'+prefix+value for cls,function in names.items() if cls in selected
        for prefix,value in [('COMPILED_DI_CLASS::',cls),('COMPILED_EXTERNAL_FUNCTION::',function)]})
    items={r['id']:r for r in ledger['items']}
    if any(identity not in items for identity in ids):raise ValueError('NATIVE_CORE_REQUIREMENT_JOIN_MISSING')
    receipt=dict(schema='solum.implementation-check/v1',status='PASS',implementation_only=True,
        source_version=version,requirement_ids=ids,inputs=proof_inputs,check=checked,
        semantic_scope='Selected original bUseLUT=True default resources; typed HOST sample core under declared current ports',
        binding_certified=False,native_gpu_execution_certified=False,parent_parity_certified=False)
    _atomic_json(receipt_path,receipt)
    witness(receipt_path,'CHECK_RECEIPT')
    reviews=[]
    for identity in ids:
        reviews.append(dict(id=identity,scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
            parent_source_sha256=ledger['parent_source_sha256'],source_scope_sha256=ledger['source_scope_sha256'],
            source_rule_sha256=items[identity]['source_rule_sha256'],verdict='IMPLEMENTED',
            criterion='Selected default-LUT typed resource parsing, source dimensional signature, declared current-index sample and fail-closed receiver guards',
            source_semantics='Pinned UE5.1.1 CurveBase NormalizeTime and Curve/VectorCurve/ColorCurve LUT clamp/trunc/stride/lerp branches; bUseLUT source producer guarded in binding_plan',
            inputs=proof_inputs.copy(),remaining_binding='CURRENT_PARENT_RECEIVER_OVERRIDE_INDEX_AND_STAGE_REQUIRED',
            remaining_execution='NATIVE_GPU_DISPATCH_AND_FULL_PARENT_TRACE_NOT_PROVEN',
            remaining_action='Connect selected instance receiver/current CurveIndex through existing context and native dispatch; retain this checked core'))
    ledger['implementation_reviews']=[r for r in ledger.get('implementation_reviews',[])
        if not isinstance(r,dict) or r.get('id') not in ids]+reviews
    return dict(receipt_path=str(receipt_path),requirement_ids=ids,check=checked,
        binding_credit=False,execution_credit=False)


def assess_selected_owner_control_core(report, repo, parent_path, routes_path,
                                      timelines_path, receipt_path):
    """Review saved ordered control cores, not native targets or actor launch.

    Reuse the original source-edge / saved-key fixtures. Select by source
    operation and exact node join, never effect name or a historical PASS count.
    Native handlers, current world update and material receivers remain separate.
    """
    from ueassettool.module_graph import _atomic_json
    ledger=report['completion_ledger'];proof_inputs=[]
    def witness(path,role):
        actual=repo/path if role=='CURRENT_OWNER' else Path(path)
        limit=128*1024*1024 if role=='SOURCE' else 4*1024*1024
        if actual.stat().st_size>limit:raise ValueError('OWNER_CORE_INPUT_BUDGET')
        digest=hashlib.sha256()
        with actual.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
        proof_inputs.append(dict(path=str(path),role=role,
            sha256=digest.hexdigest(),bytes=actual.stat().st_size))
    parent=json.loads(parent_path.read_bytes());source=parent['source']
    if (source['sha256']!=ledger['parent_source_sha256'] or
            source['engine']!='5.1.1-23901901 ++UE5+Release-5.1'):
        raise ValueError('OWNER_CORE_EXACT_PARENT_REQUIRED')
    routes=json.loads(routes_path.read_bytes());timelines=json.loads(timelines_path.read_bytes())
    selected=[row for row in routes['bindings'] if row['owner']==source['package']]
    if len(selected)!=1:raise ValueError('OWNER_CORE_SAVED_ROUTE_JOIN_REQUIRED')
    binding=selected[0];inputs={row['node']:row for row in binding['inputs']}
    delays={row['node']:row for row in binding['delay_actions']}
    tracks={row['node']:row for row in timelines['bindings'] if row['owner']==source['package']}
    operations={row['stable_id']:row for row in report.get(
        'owner_operation_assessment',{}).get('operations',[])}
    reviewed=[];diagnostics=[]
    for item in ledger['items']:
        if item['kind']!='OWNER_ACTION':continue
        operation=operations.get(item['id'].removeprefix('ACTION::'),{}).get('operation')
        if operation not in ('Delay','K2Node_ExecutionSequence','K2Node_Timeline'):continue
        node=item['id'].removeprefix('ACTION::').rsplit(':',1)[0]
        try:
            if operation=='Delay':
                row=delays[node]
                if not row.get('source_node_guid') or not row.get('completed_output'):
                    raise ValueError('SAVED_DELAY_KEYS_REQUIRED')
            elif operation=='K2Node_ExecutionSequence':
                row=inputs[node]
                if row['mode']!='SEQUENCE' or not row['outputs']:
                    raise ValueError('SAVED_SEQUENCE_OUTPUT_ORDER_REQUIRED')
            else:
                row=tracks[node]
                if row.get('source_program_sha256')!=binding['source_program_sha256']:
                    raise ValueError('SAVED_TIMELINE_SOURCE_PROGRAM_MISMATCH')
            reviewed.append((item,operation))
        except (KeyError,ValueError,TypeError) as error:
            diagnostics.append(dict(OWNER=item['id'],REASON_CODE='OWNER_CORE_SOURCE_JOIN_FAILED',
                INPUT_STATE=operation,EXPECTED='Exact saved source node and control data',
                ACTUAL=str(error),ACTION_TAKEN='NO_CREDIT_CONTINUE_INDEPENDENT_CONTROL'))
    if not reviewed:raise ValueError('NO_SELECTED_OWNER_CONTROL_CORES')
    for path in (parent_path,routes_path,timelines_path):witness(path,'SOURCE')
    # Existing original exec-edge/key oracle used by these tests is large.
    # Hash it in chunks, do not duplicate it or omit it from proof identities.
    witness(routes_path.parent.parent/'three_pack_source_behavior_requirements.json','SOURCE')
    for path in (
        'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
        'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java',
        'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
        'tools/ue_asset_tool/src/ueassettool/binding_plan.py',
        'tools/ue_asset_tool/tests/test_imported_particle_runtime.py'):
        witness(path,'CURRENT_OWNER')
    tests=['test_all_fifteen_source_delays_resume_original_native_frontiers',
        'test_owner_delays_wait_for_world_updates_keep_source_keys_and_cancel_on_release',
        'test_all_saved_owner_routes_execute_source_sequence_frontiers',
        'test_all_six_saved_owner_tracks_execute_through_canonical_bound_runtime',
        'test_source_owner_timeline_executes_terminal_and_control_callback_order']
    worker='''import sys,json,unittest
sys.path[:0]=sys.argv[1:3]
from test_imported_particle_runtime import SpawnRateRuntimeTests as T
names=json.load(sys.stdin)
result=unittest.TextTestRunner(stream=sys.stderr).run(unittest.TestSuite(T(n) for n in names))
print(json.dumps(dict(status='PASS' if result.wasSuccessful() and not result.skipped else 'FAIL',
tests=result.testsRun,failures=[dict(test=str(t),detail=s[-1800:]) for t,s in result.failures],
errors=[dict(test=str(t),detail=s[-1800:]) for t,s in result.errors])))
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
'''
    run=subprocess.run([sys.executable,'-c',worker,str(repo/'tools/ue_asset_tool/src'),
        str(repo/'tools/ue_asset_tool/tests')],input=json.dumps(tests),capture_output=True,
        text=True,timeout=180)
    if run.returncode:raise ValueError('OWNER_CORE_CHECK_FAILED:'+run.stdout[-6000:])
    checked=json.loads(run.stdout)
    if checked.get('tests')!=len(tests) or checked.get('status')!='PASS':
        raise ValueError('OWNER_CORE_CHECK_RECEIPT_INVALID')
    ids=[item['id'] for item,operation in reviewed]
    receipt=dict(schema='solum.implementation-check/v1',status='PASS',implementation_only=True,
        requirement_ids=ids,inputs=proof_inputs,check=checked,tests=tests,
        source_version=source['engine'],source_program_sha256=binding['source_program_sha256'],
        semantic_scope='Ordered source control core under declared current world/native ports',
        binding_certified=False,native_gpu_execution_certified=False,parent_parity_certified=False)
    _atomic_json(receipt_path,receipt);witness(receipt_path,'CHECK_RECEIPT')
    reviews=[]
    for item,operation in reviewed:
        reviews.append(dict(id=item['id'],scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
            parent_source_sha256=ledger['parent_source_sha256'],source_scope_sha256=ledger['source_scope_sha256'],
            source_rule_sha256=item.get('source_rule_sha256'),verdict='IMPLEMENTED',
            criterion='Saved '+operation+' control semantics under declared current owner/world/native ports',
            source_semantics='Exact saved exec-edge order, source delay UUID/frontier/world clock, timeline keys and terminal/control callback order; original source-edge/key fixtures, not hand-tuned animation',
            inputs=proof_inputs.copy(),remaining_binding='CURRENT_SELECTED_OWNER_AND_WORLD_NATIVE_RECEIVERS_REQUIRED',
            remaining_execution='FULL_PARENT_NATIVE_SIDE_EFFECT_TRACE_AND_VISUAL_PARITY_NOT_PROVEN',
            remaining_action='Bind existing checked control core to selected current owner; do not reimplement Delay/Sequence/Timeline'))
    ledger['implementation_reviews']=[r for r in ledger.get('implementation_reviews',[])
        if not isinstance(r,dict) or r.get('id') not in ids]+reviews
    return dict(receipt_path=str(receipt_path),requirement_ids=ids,check=checked,
        independent_diagnostics=diagnostics,binding_credit=False,execution_credit=False)


def lower_original_curve_signature_node(graph, guid):
    """Exercise the original external-call node under declared receiver/index ports.

    The surrounding module, selected branch and live receiver are NOT replaced
    or certified by this isolated typed bridge check.
    """
    import copy
    from ueassettool.birth_program import Builder
    from ueassettool.module_eval import evaluate_graph, _decoded_values
    from ueassettool.curve import NIAGARA_NATIVE_CURVE_SIGNATURES
    nodes=[n for n in graph.get('nodes',[]) if str(n.get('source_properties',{}).get(
        'NodeGuid','')).replace('-','').upper()==guid.replace('-','').upper()]
    if len(nodes)!=1:raise ValueError('ORIGINAL_CURVE_SIGNATURE_NODE_NOT_UNIQUE')
    node=copy.deepcopy(nodes[0]);signature=_decoded_values(node.get('source_properties',{}).get('Signature',{}))
    inputs=[p for p in node['pins'] if p['direction']=='input']
    outputs=[p for p in node['pins'] if p['direction']=='output']
    if len(inputs)!=2 or len(outputs)!=1:raise ValueError('ORIGINAL_CURVE_SIGNATURE_PIN_COUNT')
    cls=inputs[0].get('type',{}).get('object')
    contract=NIAGARA_NATIVE_CURVE_SIGNATURES.get((signature.get('Name'),cls))
    if contract is None:raise ValueError('ORIGINAL_CURVE_SIGNATURE_CLASS_OR_NAME_UNASSESSED')
    receiver,width,output_type=contract
    # Real serialized pin names/types/member flags are validated by the actual
    # existing evaluator. Only receiver/index values are explicit fixture inputs.
    unit=dict(schema=graph.get('schema'),status='STRUCTURAL_IR_ONLY',executable=False,nodes=[
        dict(id='declared_receiver',kind='NiagaraNodeInput',source_properties={'Input':{'name':'Receiver'}},
            pins=[dict(id='r',name='Receiver',direction='output',type={'object':cls})]),
        dict(id='declared_index',kind='NiagaraNodeInput',source_properties={'Input':{'name':'Index'}},
            pins=[dict(id='x',name='Index',direction='output',type={'object':'/Script/Niagara.NiagaraFloat'})]),
        node,dict(id='declared_output',kind='NiagaraNodeOutput',pins=[dict(id='v',name='Result',
            direction='input',type={'object':output_type})])],edges=[
        dict(source_node='declared_receiver',source_pin='r',target_node=node['id'],target_pin=inputs[0]['id']),
        dict(source_node='declared_index',source_pin='x',target_node=node['id'],target_pin=inputs[1]['id']),
        dict(source_node=node['id'],source_pin=outputs[0]['id'],target_node='declared_output',target_pin='v')])
    builder=Builder('ENiagaraSimTarget::CPUSim')
    current=dict(schema='solum.native-curve-current-receiver/v1',channels=width,receiver='/Fixture.Curve',
        source_sha256='0'*64,minimum=0.,inverse=1.,intervals=1)
    result=evaluate_graph(unit,{'Receiver':current,'Index':.25},intrinsics={
        'Solum.SourceEngine':'5.1.1-23901901 ++UE5+Release-5.1','Solum.BirthLowering':builder})['Result']
    if result.width!=width or builder.instructions[-1]['op']!='NATIVE_CURVE':
        raise ValueError('ORIGINAL_CURVE_SIGNATURE_BRIDGE_OUTPUT_MISMATCH')
    return builder,result,dict(function=signature['Name'],receiver=receiver,receiver_class=cls,
        channels=width,output_type=output_type,node_guid=guid)


def assess_selected_curve_signature_core(report, repo, receipt_path):
    """Check every retained native curve signature, continuing independent failures."""
    from ueassettool.module_graph import compile_module_source, _atomic_json
    ledger=report['completion_ledger'];preflight=report.get('current_particle_stage_preflight',{})
    if not preflight.get('current_credit_allowed'):raise ValueError('CURVE_SIGNATURE_SOURCE_PREFLIGHT_STALE')
    refs={ref['path']:ref['sha256'] for row in preflight.get('rows',[]) for ref in
        row.get('current_lowering_input_identities',[])}
    inputs=[];graphs={};rows=[];diagnostics=[];payload=[]
    cache_path=receipt_path.with_name('curve_signature_source_nodes.json')
    cache_ref=report.get('current_curve_signature_core',{}).get('source_node_cache_artifact',{})
    ir_tools=('module_graph.py','contracts.py','properties.py','package.py')
    ir_fingerprint=hashlib.sha256(b''.join((repo/'tools/ue_asset_tool/src/ueassettool'/name).read_bytes()
        for name in ir_tools)).hexdigest()
    retained={}
    if cache_ref.get('path')==str(cache_path):
        try:
            raw=cache_path.read_bytes()
            if len(raw)>4*1024*1024 or hashlib.sha256(raw).hexdigest()!=cache_ref.get('sha256'):
                raise ValueError('CURVE_SIGNATURE_SOURCE_CACHE_CHANGED')
            cached=json.loads(raw)
            if (cached.get('schema')=='solum.original-curve-signature-nodes/v1'
                    and cached.get('source_ir_tools_sha256')==ir_fingerprint):
                retained={(r['path'],r['version']):r for r in cached['rows']}
        except (OSError,ValueError,KeyError,TypeError):
            retained={}
    cache_rows=[]
    for item in ledger['items']:
        identity=item['id']
        if not identity.startswith('REQ::REACHABLE_SCRIPTLESS_SIGNATURE::') or ':Sample' not in identity:continue
        try:
            root,guid,display_name=identity.split('::',2)[2].rsplit(':',2)
            function,version=root.rsplit('@',1)
            relative=function.split('.',1)[0].removeprefix('/Niagara/')+'.uasset'
            candidates=[Path(p) for p in refs if p.endswith('/'+relative)]
            if len(candidates)!=1:raise ValueError('CURVE_SIGNATURE_SOURCE_PACKAGE_NOT_UNIQUE')
            path=candidates[0];key=(str(path),version)
            selected=None if version=='0'*32 else '-'.join(version[i:i+8] for i in range(0,32,8)).lower()
            if key not in graphs:
                retained_row=retained.get(key)
                current_sha=hashlib.sha256(path.read_bytes()).hexdigest()
                if current_sha!=refs[str(path)]:raise ValueError('CURVE_SIGNATURE_ORIGINAL_INPUT_CHANGED')
                if retained_row and retained_row.get('source_sha256')==current_sha:
                    graphs[key]=retained_row['graph']
                else:
                    graph=compile_module_source(path,function,selected,current_sha)
                    # Keep original external-call nodes only. No whole-module
                    # lowering or active-branch proof is inferred from this cache.
                    graphs[key]={k:graph[k] for k in ('schema','status','executable','source_identity',
                        'source_sha256','selected_version')}
                    graphs[key]['nodes']=[n for n in graph['nodes'] if n.get('kind')=='NiagaraNodeFunctionCall'
                        and not n.get('function_script')]
                cache_rows.append(dict(path=str(path),version=version,source_sha256=current_sha,graph=graphs[key]))
                inputs.append(dict(role='SOURCE',path=str(path),sha256=refs[str(path)]))
            graph=graphs[key];builder,value,contract=lower_original_curve_signature_node(graph,guid)
            rows.append(dict(id=identity,contract=contract,selected_version=graph.get('selected_version'),
                source_sha256=graph['source_sha256'],display_name=display_name,
                status='ORIGINAL_TYPED_BRIDGE_LOWERED_NOT_PARENT_BOUND'))
            payload.append(dict(graph=graph,guid=guid,contract=contract))
        except (OSError,ValueError,KeyError,TypeError) as error:
            diagnostics.append(dict(OWNER=identity,REASON_CODE='CURVE_SIGNATURE_SOURCE_OR_BRIDGE_UNASSESSED',
                INPUT_STATE=identity,EXPECTED='Exact original selected node and existing typed bridge',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_THIS_SIGNATURE_OPEN_CONTINUE_SIBLINGS'))
    _atomic_json(cache_path,dict(schema='solum.original-curve-signature-nodes/v1',rows=cache_rows,
        source_ir_tools_sha256=ir_fingerprint,
        scope='Original external-call node inspection only,NOT all source dependencies/active branches'))
    source_cache=dict(path=str(cache_path),sha256=hashlib.sha256(cache_path.read_bytes()).hexdigest())
    if not rows:
        return dict(rows=[],independent_diagnostics=diagnostics,check=dict(status='NO_BRIDGES_JOINED'),
            source_node_cache_artifact=source_cache,binding_credit=False,execution_credit=False)
    # The existing canonical Java execution fixture receives the actual source
    # nodes, not a synthetic signature lookalike. No production method is mocked.
    worker='''import sys,json,unittest
sys.path[:0]=sys.argv[1:4]
from vfx_parent_closure import lower_original_curve_signature_node
import test_native_curve_dimensions as m
payload=json.load(sys.stdin);cursor=iter(payload)
m.CONTRACTS=[(p['contract']['function'],p['contract']['receiver'],p['contract']['channels'],p['contract']['output_type']) for p in payload]
def lower(contract,graph=None):
 p=next(cursor);b,v,c=lower_original_curve_signature_node(p['graph'],p['guid'])
 if tuple(contract)!=(c['function'],c['receiver'],c['channels'],c['output_type']):raise AssertionError('Source signature order mismatch')
 return b,v
m.lower=lower
r=unittest.TextTestRunner(stream=sys.stderr).run(unittest.TestSuite([m.NativeCurveDimensionTests('test_five_signatures_execute_current_java_lut_cpu_and_gpu_math')]))
print(json.dumps(dict(status='PASS' if r.wasSuccessful() and not r.skipped else 'FAIL',tests=r.testsRun,source_signatures=len(payload))))
sys.exit(0 if r.wasSuccessful() and not r.skipped else 1)
'''
    run=subprocess.run([sys.executable,'-c',worker,str(repo/'tools/device_reality_lab'),
        str(repo/'tools/ue_asset_tool/src'),str(repo/'tools/ue_asset_tool/tests')],input=json.dumps(payload),
        capture_output=True,text=True,timeout=90)
    if run.returncode:raise ValueError('ORIGINAL_CURVE_BRIDGE_EXECUTOR_CHECK_FAILED:'+run.stderr[-2000:])
    checked=json.loads(run.stdout)
    for relative in ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
        'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py','tools/ue_asset_tool/src/ueassettool/birth_program.py',
        'tools/ue_asset_tool/src/ueassettool/curve.py','tools/ue_asset_tool/src/ueassettool/module_graph.py',
        'tools/ue_asset_tool/tests/test_native_curve_dimensions.py',
        'tools/ue_asset_tool/src/ueassettool/contracts.py','tools/ue_asset_tool/src/ueassettool/properties.py',
        'tools/ue_asset_tool/src/ueassettool/package.py'):
        inputs.append(dict(role='CURRENT_OWNER',path=relative,sha256=hashlib.sha256((repo/relative).read_bytes()).hexdigest()))
    runner='tools/device_reality_lab/vfx_parent_closure.py'
    for symbol in ('lower_original_curve_signature_node','assess_selected_curve_signature_core'):
        inputs.append(dict(role='CURRENT_OWNER',path=runner,function=symbol,
            sha256=scoped_current_owner_sha256(repo/runner,symbol)))
    ids=[r['id'] for r in rows]
    receipt=dict(schema='solum.implementation-check/v1',status='PASS',implementation_only=True,
        requirement_ids=ids,inputs=inputs,check=checked,rows=rows,independent_diagnostics=diagnostics,
        semantic_scope='Original scriptless typed call bridge under explicit current receiver/index;NOT surrounding module/default or override binding',
        binding_certified=False,native_gpu_execution_certified=False,parent_parity_certified=False)
    _atomic_json(receipt_path,receipt)
    inputs=inputs+[dict(role='CHECK_RECEIPT',path=str(receipt_path),sha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest())]
    items={r['id']:r for r in ledger['items']}
    reviews=[dict(id=key,scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
        parent_source_sha256=ledger['parent_source_sha256'],source_scope_sha256=ledger['source_scope_sha256'],
        source_rule_sha256=items[key]['source_rule_sha256'],verdict='IMPLEMENTED',
        criterion='Original native curve call signature -> typed canonical instruction -> Java kernel under declared receiver/index ports',
        source_semantics='Original node GUID/signature/member flag/receiver/input/output type;source function name not display alias;typed LUT bridge',
        inputs=inputs,remaining_binding='CURRENT_SOURCE_BRANCH_RECEIVER_DEFAULT_OVERRIDE_AND_INDEX_REQUIRED',
        remaining_execution='SELECTED_PARENT_GPU_CPU_DISPATCH_AND_UE_PARITY_NOT_PROVEN',
        remaining_action='Reuse original typed bridge;connect exact selected current receiver and index without replacing surrounding module') for key in ids]
    ledger['implementation_reviews']=[r for r in ledger.get('implementation_reviews',[])
        if not isinstance(r,dict) or r.get('id') not in ids]+reviews
    return dict(receipt_path=str(receipt_path),rows=rows,independent_diagnostics=diagnostics,
        source_node_cache_artifact=source_cache,check=checked,binding_credit=False,execution_credit=False)


def assess_selected_particle_clock_core(report, repo, receipt_path):
    """Reuse a source-identical clock proof, not an inferred whole stage verdict."""
    from ueassettool.module_graph import _atomic_json
    ledger=report['completion_ledger']
    identity='/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState'
    versions=('AE768863410258ABBB1ACA98A10435B9','5257D106491301709E7D6B9213DEE327')
    ids=['REQ::GRAPH_FUNCTION_VERSION::'+identity+'@'+version for version in versions]
    items={row['id']:row for row in ledger['items']}
    if any(key not in items for key in ids):raise ValueError('SELECTED_CLOCK_REQUIREMENT_JOIN_MISSING')
    preflight=report.get('current_particle_stage_preflight',{})
    if not preflight.get('current_credit_allowed'):raise ValueError('SELECTED_CLOCK_SOURCE_PREFLIGHT_STALE')
    joined={key for row in preflight.get('rows',[]) for key in
        row.get('source_graph_reuse',{}).get('joined',[])}
    selected={key.rsplit('|',1)[-1].replace('-','').upper() for key in joined
        if key.startswith(identity+'|')}
    if not set(versions).issubset(selected):raise ValueError('SELECTED_CLOCK_VERSION_NOT_JOINED')
    donors=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS');inputs=[]
    for relative in ('Modules/Update/Lifetime/ParticleState.uasset','Functions/Math/SaturateFloat.uasset'):
        originals=[]
        for edition in ('ue50_builtin_selected','ue51_builtin_selected'):
            path=donors/edition/relative;raw=path.read_bytes()
            if len(raw)>4*1024*1024:raise ValueError('CLOCK_SOURCE_INPUT_BUDGET')
            sha=hashlib.sha256(raw).hexdigest();originals.append(sha)
            inputs.append(dict(path=str(path),role='SOURCE',sha256=sha))
        if originals[0]!=originals[1]:raise ValueError('CLOCK_TEST_SOURCE_NOT_IDENTICAL_TO_SELECTED_UE51')
        # The exact package must also be a recorded input of current selected lowering.
        source_path=str(donors/'ue51_builtin_selected'/relative)
        witnesses=[ref for row in preflight.get('rows',[]) for ref in
            row.get('current_lowering_input_identities',[]) if ref.get('path')==source_path]
        if not witnesses or any(ref['sha256']!=originals[1] for ref in witnesses):
            raise ValueError('CLOCK_ORIGINAL_PACKAGE_NOT_SELECTED_INPUT')
    for relative in ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParticleClock.java',
        'tools/ue_asset_tool/src/ueassettool/module_graph.py',
        'tools/ue_asset_tool/src/ueassettool/module_eval.py',
        'tools/ue_asset_tool/tests/test_imported_particle_runtime.py'):
        raw=(repo/relative).read_bytes()
        inputs.append(dict(path=relative,role='CURRENT_OWNER',sha256=hashlib.sha256(raw).hexdigest()))
    worker='''import sys,json,unittest
sys.path[:0]=sys.argv[1:3]
from test_imported_particle_runtime import ImportedParticleRuntimeTests as T
r=unittest.TextTestRunner(stream=sys.stderr).run(unittest.TestSuite([T('test_exact_graph_matches_canonical_java_clock_across_policy_versions')]))
print(json.dumps(dict(status='PASS' if r.wasSuccessful() and not r.skipped else 'FAIL',tests=r.testsRun,skipped=len(r.skipped))))
sys.exit(0 if r.wasSuccessful() and not r.skipped else 1)
'''
    run=subprocess.run([sys.executable,'-c',worker,str(repo/'tools/ue_asset_tool/src'),
        str(repo/'tools/ue_asset_tool/tests')],capture_output=True,text=True,timeout=90)
    if run.returncode:raise ValueError('CLOCK_CORE_CHECK_FAILED:'+run.stdout[-1500:]+run.stderr[-1500:])
    checked=json.loads(run.stdout)
    if checked.get('tests')!=1 or checked.get('status')!='PASS':raise ValueError('CLOCK_CORE_CHECK_INVALID')
    receipt=dict(schema='solum.implementation-check/v1',status='PASS',implementation_only=True,
        requirement_ids=ids,source_version='UE5.1 selected source bytes identical to retained test originals',
        inputs=inputs,check=checked,semantic_scope='Age/normalized age/alive policies under declared input ports;two exact selected graph versions',
        binding_certified=False,native_gpu_execution_certified=False,parent_parity_certified=False)
    _atomic_json(receipt_path,receipt)
    inputs=inputs+[dict(path=str(receipt_path),role='CHECK_RECEIPT',
        sha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest())]
    reviews=[dict(id=key,scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
        parent_source_sha256=ledger['parent_source_sha256'],source_scope_sha256=ledger['source_scope_sha256'],
        source_rule_sha256=items[key]['source_rule_sha256'],verdict='IMPLEMENTED',
        criterion='Canonical age/normalized age/alive core with exact selected policy version and declared current ports',
        source_semantics='Original selected ParticleState graphs plus SaturateFloat;kill/loop/deactivation/prior alive/first-update/time/lifetime policy branches',
        inputs=inputs,remaining_binding='EXACT_SELECTED_STAGE_INPUT_POLICY_AND_ORDER_REQUIRED',
        remaining_execution='CURRENT_PARENT_NATIVE_GPU_STAGE_AND_UE_TRACE_NOT_CERTIFIED',
        remaining_action='Reuse checked clock core;join original current inputs and selected stage execution,do not replace full ParticleUpdate with analytic clock') for key in ids]
    ledger['implementation_reviews']=[row for row in ledger.get('implementation_reviews',[])
        if not isinstance(row,dict) or row.get('id') not in ids]+reviews
    return dict(receipt_path=str(receipt_path),requirement_ids=ids,check=checked,
        implementation_scope='DECLARED_CLOCK_CORE_ONLY',binding_credit=False,execution_credit=False)


def scoped_current_owner_sha256(path, symbol):
    """Fingerprint one explicitly scoped, standalone Python diagnostic owner.

    Imported production owners still use whole-file identities. This avoids
    rerunning an unchanged fixture merely because another review was appended
    to the same CLI. Callers must list its actual helper/import dependencies.
    """
    import ast
    if path.suffix!='.py' or not re.fullmatch(r'[A-Za-z_]\w*',str(symbol)):
        raise ValueError('SCOPED_PYTHON_OWNER_REQUIRED')
    text=path.read_text()
    try:tree=ast.parse(text)
    except SyntaxError as error:raise ValueError('SCOPED_OWNER_SOURCE_INVALID') from error
    nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==symbol]
    if len(nodes)!=1 or nodes[0].decorator_list:raise ValueError('SCOPED_OWNER_FUNCTION_NOT_UNIQUE_OR_DECORATED')
    return hashlib.sha256(ast.get_source_segment(text,nodes[0]).encode()).hexdigest()


def assess_selected_renderer_material_core(report, repo, source_path, receipt_path):
    """Review shared bank/stream subset for exact renderer members, not draws.

    Component outputs are deliberately excluded. Missing/stale siblings are
    diagnosed independently. This is PARTIAL implementation of each complete
    renderer contract, never certification of geometry, materials or parity.
    """
    import os
    from ueassettool.module_graph import _atomic_json
    ledger=report['completion_ledger'];diagnostics=[];selected=[]
    if source_path.stat().st_size>12*1024*1024:raise ValueError('RENDERER_CORE_SOURCE_BUDGET')
    source_raw=source_path.read_bytes()
    source_digest=hashlib.sha256(source_raw).hexdigest()
    if not any(row.get('path')==str(source_path) and row.get('sha256')==source_digest
               for row in report['current_renderer_inputs'].get('provenance',[])):
        raise ValueError('RENDERER_CORE_SOURCE_RECONCILIATION_STALE')
    document=json.loads(source_raw)
    source_rows=document['current_material_dataset_bundle']['rows']
    current={row['owner']:row for row in report['current_renderer_inputs']['rows']}
    for item in ledger['items']:
        if item['kind']!='RENDERER_CONSUMER':continue
        identity=item['id'].removeprefix('RENDERER::');row=current.get(identity,{})
        if row.get('source_input_status')=='NOT_APPLICABLE_COMPONENT_OUTPUT':continue
        try:
            if (row.get('source_input_status')!='SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE'
                    or not row.get('source_identity_matches') or row.get('input_failures')):
                raise ValueError('EXACT_CURRENT_RENDERER_INPUT_JOIN_REQUIRED')
            ref=row['source_contract_ref'];prefix=str(source_path)+'#/current_material_dataset_bundle/rows/'
            if not ref.startswith(prefix):raise ValueError('SOURCE_RENDERER_DOCUMENT_MISMATCH')
            source=source_rows[int(ref[len(prefix):])];contract=source['source_renderer_material']
            renderer=source['renderer'];separator=renderer.index(':')
            normalized=renderer[:separator]+'.'+renderer[separator+1:]
            if (normalized!=identity or source['effect']!=row['asset']
                    or contract.get('source_version')!='5.1.1'
                    or contract.get('source_renderer')!=renderer
                    or contract.get('compiled_mask')!=row['compiled_mask']
                    or contract.get('bank_fields')!=row['bank_fields']
                    or contract.get('random_field')!=row['random_field']):
                raise ValueError('RENDERER_CORE_SOURCE_MEMBER_MISMATCH')
            selected.append(item)
        except (KeyError,ValueError,TypeError,IndexError) as error:
            diagnostics.append(dict(OWNER=item['id'],REASON_CODE='RENDERER_CORE_JOIN_UNASSESSED',
                INPUT_STATE='Saved selected source renderer dataset',EXPECTED='Exact source/current typed bank join',
                ACTUAL=str(error),ACTION_TAKEN='NO_REVIEW_CREDIT_CONTINUE_SIBLINGS'))
    if not selected:raise ValueError('NO_SELECTED_RENDERER_MATERIAL_CORE')
    previous={r.get('id'):r for r in ledger.get('implementation_reviews',[]) if isinstance(r,dict)}
    if any(previous.get(item['id'],{}).get('verdict')=='IMPLEMENTED' for item in selected):
        raise ValueError('RENDERER_CORE_REFUSE_DOWNGRADE_COMPLETE_REVIEW')
    owners=[
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
         ('class RendererMaterialBindings','int compiledMask','Validate every selected source before publishing')),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java',
         ('sourceRendererMaterialBindings','source_renderer_material_owner_mismatch','Field.source(banks.getString(bank))')),
        ('apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java',
         ('SourceMaterialHostInputs','sourceMaterialBindings','writeMesh')),
        ('tools/ue_asset_tool/tests/test_source_sprite_consumer.py',
         ('test_material_binding_validity_is_not_particle_field_presence','test_source_indexed_material_stream_packing_preserves_legacy_abi')),
        ('_work/filament_v1714_patchcheck/android/filament-android/src/main/java/com/google/android/filament/MaterialInstance.java',
         ('enableSolumSourceDistortionRole',)),
    ]
    inputs=[dict(role='SOURCE',path=str(source_path),sha256=hashlib.sha256(source_raw).hexdigest())]
    for path,guards in owners:
        body=(repo/path).read_bytes();text=body.decode()
        if any(guard not in text for guard in guards):raise ValueError('RENDERER_CORE_OWNER_GUARD:'+path)
        inputs.append(dict(role='CURRENT_OWNER',path=path,sha256=hashlib.sha256(body).hexdigest()))
    diagnostic_owner='tools/device_reality_lab/vfx_parent_closure.py'
    inputs.append(dict(role='CURRENT_OWNER',path=diagnostic_owner,function='assess_selected_renderer_material_core',
        sha256=scoped_current_owner_sha256(repo/diagnostic_owner,'assess_selected_renderer_material_core')))
    command=[sys.executable,'-m','unittest','test_source_sprite_consumer']
    environment=dict(os.environ,PYTHONPATH=str(repo/'tools/ue_asset_tool/src')+':'+str(repo/'tools/ue_asset_tool/tests'))
    ids=[item['id'] for item in selected]
    # Reuse ONLY the unchanged runtime/source/test result, not the diagnostic
    # selection/review. New guards and every exact member join above still run.
    runtime_inputs=[row for row in inputs if not row.get('function')]
    checked=None
    if receipt_path.exists() and receipt_path.stat().st_size<=4*1024*1024:
        try:
            old=json.loads(receipt_path.read_bytes())
            if (old.get('schema')=='solum.implementation-check/v1' and old.get('status')=='PASS'
                    and old.get('implementation_only') is True and old.get('source_version')=='UE5.1.1'
                    and old.get('requirement_ids')==ids
                    and [row for row in old.get('inputs',[]) if not row.get('function')]==runtime_inputs
                    and old.get('check',{}).get('command')==command
                    and old['check'].get('returncode')==0 and 'skipped=' not in old['check'].get('output','')):
                checked=dict(old['check'],runtime_test_reused=True)
        except (OSError,ValueError,TypeError,KeyError):pass
    if checked is None:
        run=subprocess.run(command,cwd=repo,env=environment,capture_output=True,text=True,timeout=180)
        if run.returncode or 'skipped=' in run.stderr:raise ValueError('RENDERER_CORE_CHECK_FAILED:'+run.stderr[-4000:])
        checked=dict(command=command,returncode=run.returncode,output=run.stderr[-4000:],runtime_test_reused=False)
    for record in inputs:
        path=repo/record['path'] if record['role']=='CURRENT_OWNER' else Path(record['path'])
        digest=(scoped_current_owner_sha256(path,record['function']) if record.get('function')
                else hashlib.sha256(path.read_bytes()).hexdigest())
        if digest!=record['sha256']:
            raise ValueError('RENDERER_CORE_INPUT_CHANGED_DURING_CHECK')
    receipt=dict(schema='solum.implementation-check/v1',status='PASS',implementation_only=True,
        requirement_ids=ids,inputs=inputs.copy(),check=checked,
        source_version='UE5.1.1',semantic_scope='PARTIAL:compiled bank masks,typed fields/defaults and existing indexed/sprite material stream ABI',
        binding_certified=False,native_gpu_execution_certified=False,parent_parity_certified=False)
    _atomic_json(receipt_path,receipt)
    inputs.append(dict(role='CHECK_RECEIPT',path=str(receipt_path),sha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest()))
    reviews=[dict(id=item['id'],scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
        parent_source_sha256=ledger['parent_source_sha256'],source_scope_sha256=ledger['source_scope_sha256'],
        source_rule_sha256=item.get('source_rule_sha256'),verdict='PARTIAL',
        criterion='Shared compiled bank/default/typed stream core only;NOT the complete renderer contract',
        source_semantics='Exact selected UE5.1.1 renderer/source dataset join;mask is compiled binding validity,not particle presence;four banks/current random and VF defaults stay independent',
        inputs=inputs.copy(),remaining_binding='SELECTED_PARENT_CURRENT_PARTICLE_AND_MATERIAL_PROVIDER_WIRING_UNPROVEN',
        remaining_execution='FULL_SOURCE_GEOMETRY_LIGHTING_FACING_SORTING_NATIVE_DRAW_AND_PARENT_PARITY_UNPROVEN',
        remaining_action='Reuse existing bank/stream core;review remaining renderer-specific geometry/view/material semantics,not rebuild banks')
        for item in selected]
    ledger['implementation_reviews']=[r for r in ledger.get('implementation_reviews',[])
        if not isinstance(r,dict) or r.get('id') not in ids]+reviews
    return dict(receipt_path=str(receipt_path),requirement_ids=ids,partial_review_count=len(ids),
        independent_diagnostics=diagnostics,binding_credit=False,execution_credit=False)


def reconcile_implementation_reviews(report, repo):
    """Count reviewed implementation independently of binding/execution/parity.

    A lowerable graph or a found method is not a review. Certificates explicitly
    name the requirement, source scope, current code and bounded check receipt.
    Unreviewed items remain unknown, not implicitly absent or 50% implemented.
    The original all-axes acceptance ledger and its membership are untouched.
    """
    ledger=report['completion_ledger'];items={r['id']:r for r in ledger['items']}
    diagnostics=[];decisions={};cache={}
    reviews=ledger.get('implementation_reviews',[])
    if not isinstance(reviews,list):reviews=[]
    occurrences=Counter(r.get('id') for r in reviews if isinstance(r,dict)
        and isinstance(r.get('id'),str))
    allowed=[repo.resolve(),Path('/root/.local/state/solum-codex/644af050bc09e8fe').resolve(),
        Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS').resolve()]
    for review in reviews:
        identity=review.get('id') if isinstance(review,dict) else None
        try:
            item=items[identity]
            if occurrences[identity]!=1:raise ValueError('DUPLICATE_IMPLEMENTATION_REVIEW')
            if (review.get('scope')!='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY'
                    or review.get('parent_source_sha256')!=ledger.get('parent_source_sha256')
                    or review.get('source_scope_sha256')!=ledger.get('source_scope_sha256')
                    or review.get('source_rule_sha256')!=item.get('source_rule_sha256')
                    or not review.get('criterion') or not review.get('source_semantics')
                    or review.get('verdict') not in ('IMPLEMENTED','NOT_IMPLEMENTED','PARTIAL')):
                raise ValueError('EXACT_IMPLEMENTATION_REVIEW_REQUIRED')
            files=review.get('inputs')
            if not isinstance(files,list) or not files or len(files)>32:
                raise ValueError('BOUNDED_HASHED_REVIEW_INPUTS_REQUIRED')
            roles=set()
            for record in files:
                role=record['role'];path=Path(record['path']);expected=record['sha256']
                if role not in ('SOURCE','CURRENT_OWNER','CHECK_RECEIPT'):
                    raise ValueError('REVIEW_INPUT_ROLE_INVALID')
                if role=='CURRENT_OWNER':
                    if path.is_absolute() or '..' in path.parts:raise ValueError('REPO_OWNER_REQUIRED')
                    path=repo/path
                    if not path.resolve().is_relative_to(repo.resolve()):raise ValueError('OWNER_ESCAPES_REPO')
                if not any(path.resolve().is_relative_to(root) for root in allowed):
                    raise ValueError('REVIEW_INPUT_OUTSIDE_MISSION_ROOTS')
                limit=128*1024*1024 if role=='SOURCE' else 4*1024*1024
                if path.stat().st_size>limit:raise ValueError('REVIEW_INPUT_BUDGET')
                symbol=record.get('function')
                if symbol is not None and role!='CURRENT_OWNER':raise ValueError('SCOPED_OWNER_ROLE_INVALID')
                key=(str(path),symbol)
                if key not in cache:
                    if symbol is not None:
                        cache[key]=scoped_current_owner_sha256(path,symbol)
                    else:
                        digest=hashlib.sha256()
                        with path.open('rb') as stream:
                            for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
                        cache[key]=digest.hexdigest()
                if not re.fullmatch(r'[0-9a-f]{64}',str(expected)) or cache[key]!=expected:
                    raise ValueError('IMPLEMENTATION_REVIEW_INPUT_CHANGED')
                if role=='CHECK_RECEIPT':
                    receipt=json.loads(path.read_bytes())
                    if (receipt.get('schema')!='solum.implementation-check/v1'
                            or receipt.get('status')!='PASS' or receipt.get('implementation_only') is not True
                            or identity not in receipt.get('requirement_ids',[])):
                        raise ValueError('SCOPED_IMPLEMENTATION_CHECK_NOT_PASS')
                roles.add(role)
            if roles!={'SOURCE','CURRENT_OWNER','CHECK_RECEIPT'}:
                raise ValueError('SOURCE_OWNER_CHECK_RECEIPT_REQUIRED')
            if not review.get('remaining_binding') or not review.get('remaining_execution'):
                raise ValueError('SEPARATE_BINDING_AND_EXECUTION_ASSESSMENT_REQUIRED')
            decisions[identity]=review
        except (OSError,KeyError,ValueError,TypeError) as error:
            diagnostics.append(dict(OWNER=identity,REASON_CODE='IMPLEMENTATION_REVIEW_NOT_CURRENT',
                INPUT_STATE='SAVED_IMPLEMENTATION_AXIS_REVIEW',EXPECTED='Exact source/code/check identities and explicit criterion',
                ACTUAL=str(error),ACTION_TAKEN='REVOKE_IMPLEMENTATION_CREDIT_CONTINUE_SIBLINGS'))
    rows=[]
    for identity,item in sorted(items.items()):
        review=decisions.get(identity)
        verdict=review['verdict'] if review else 'UNASSESSED'
        rows.append(dict(id=identity,status=verdict,
            criterion=review['criterion'] if review else None,
            remaining_action=review.get('remaining_action') if review else item.get('next_action'),
            binding=review['remaining_binding'] if review else 'UNASSESSED',
            execution=review['remaining_execution'] if review else 'UNASSESSED',
            acceptance_closed=bool(item.get('closed'))))
    counts=dict(Counter(r['status'] for r in rows));total=len(rows);done=counts.get('IMPLEMENTED',0)
    complete=bool(total and not counts.get('UNASSESSED') and not diagnostics)
    result=dict(schema='solum.parent-implementation-axis/v1',rows=rows,counts=counts,
        baseline_revision=ledger['revision'],membership_sha256=ledger['membership_sha256'],
        total=total,implemented=done,not_yet_certified=total-done,
        verified_implementation_percent=round(100*done/total,6) if total else None,
        actual_implementation_percent=round(100*done/total,6) if complete else None,
        assessment_complete=complete,independent_diagnostics=diagnostics,
        meaning='Equal-weight source obligations with reviewed implementation; lower bound until every item assessed. Not code volume, effort, current parent binding, parity or visual readiness.')
    report['implementation_axis']=result
    return result


def attach_finish_plan(report):
    """One actionable view of the existing IDs, never a second truth/denominator.

    Exact accepted-closure progress is computable even when the fraction of
    already implemented engine code is not. Publish both limitations explicitly.
    """
    ledger=report['completion_ledger'];queue=report['current_finish_queue']
    items={r['id']:r for r in ledger['items']};assignments={};diagnostics=[]
    plans={
        'LIFECYCLE_SCHEDULER':('Compare source timestep/age/loop/interpolated-spawn ordering with current scheduler; bind selected controls',
            'Matched source/current ordered birth/update/death/count trace'),
        'PARTICLE_PROGRAM':('Reuse saved selected graphs/compiler; collect independent Spawn/Update lowering and input rejects across all selected emitters',
            'Exact source values/order reach current body and scheduled execution at every listed callsite'),
        'NATIVE_DATA':('Join original DI function/receiver/LUT to current adapter; check dimensions/lookup/domain and selected invocation',
            'Exact source formula/defaults/resource hash and current receiver/value receipt'),
        'MATERIAL_PROGRAM':('Join original graphs/instances to current programs, named parameters, masks, CurveAtlas and paired COLOR/AUX inputs',
            'Original material channels/resources/current inputs reach matched shader and draw'),
        'OWNER_WORLD':('Reuse owner program/handlers; resolve current linked pins, instance transforms, latent continuation and component actions',
            'Original action order/current inputs/side effects/continuation receipts'),
        'RENDERER_RESOURCES':('Join selected renderer datasets/materials/geometry/textures to current canonical provider and actual parent instance',
            'Matched current stream and original resources reach native draw or component consumer'),
        'PARENT_ACCEPTANCE':('Connect source postprocess; after prerequisite closure run full-parent lifecycle/restore and timed visual gate',
            'Full selected parent/all layers/lifecycle/restore and required visual review')}
    requirement_owners={item['id']:item.get('current_code_owners',[]) for item in ledger['items']}
    # A selected call inherits code *candidates* only from its exact matched
    # source requirement, never from another similarly named effect/module.
    for item in ledger['items']:
        if item.get('kind')!='SELECTED_CALL_CONSUMER':continue
        item['current_code_owner_candidates']=[owner for dep in item.get('dependencies',[])
            for owner in requirement_owners.get(dep,[]) if owner.get('available')]
    for batch in queue['shared_batches']:
        action,check=plans.get(batch['package'],('Review exact source/current owner contract','Scoped contract proof'))
        batch['action']=action;batch['checks']=check
        batch['dependencies']=sorted({dep for identity in batch['item_ids']
            for dep in items[identity].get('dependencies',[])})
        batch['unclosed_dependencies']=sorted(dep for dep in batch['dependencies']
            if not items.get(dep,{}).get('closed'))
        batch['source_refs']=sorted({items[i]['source_ref'] for i in batch['item_ids']})
        batch['evidence_refs']=sorted({ref for i in batch['item_ids']
            for ref in items[i].get('current_assessment',{}).get('evidence_refs',[])})
        batch['owner_refs']=sorted(set(batch.get('owner_refs',[]))|{
            owner['path'] for i in batch['item_ids'] for owner in
            items[i].get('current_code_owner_candidates',[])})
        batch['readiness']='REVIEW_READY_NOT_EXECUTION_ADMITTED'
        for identity in batch['item_ids']:assignments.setdefault(identity,[]).append(batch['id'])
    for item in ledger['items']:
        if item.get('closed'):continue
        item['finish_batch_ids']=assignments.get(item['id'],[])
        item['remaining_work_type']=('IMPLEMENT_OR_CONNECT_CONFIRMED_GAP' if item['current_assessment']['status']=='CONFIRMED_GAP'
            else 'RESOLVE_NAMED_BLOCKING_DEPENDENCY' if item['current_assessment']['status']=='BLOCKED_BY_DEPENDENCY'
            else 'FINISH_SCOPED_CONNECTION_AND_EXECUTION_PROOF' if item['current_assessment']['status']=='PARTIAL'
            else 'VERIFY_EXISTING_OWNER_OR_ESTABLISH_SPECIFIC_GAP')
        if len(item['finish_batch_ids'])!=1:
            diagnostics.append(dict(OWNER=item['id'],REASON_CODE='FINISH_ASSIGNMENT_NOT_UNIQUE',
                INPUT_STATE=item['finish_batch_ids'],EXPECTED='One review/repair batch per unfinished obligation',
                ACTUAL=len(item['finish_batch_ids']),ACTION_TAKEN='KEEP_VISIBLE_NO_COMPLETION_CREDIT'))
    total=len(items);closed=sum(bool(r.get('closed')) for r in items.values())
    unassessed=queue['counts'].get('UNASSESSED',0)+max(0,total-sum(queue['counts'].values()))
    result=dict(schema='solum.parent-finish-plan/v1',phase='CURRENT_CONTRACT_RECONCILIATION',
        baseline_revision=ledger['revision'],membership_sha256=ledger['membership_sha256'],
        accepted_contracts=closed,total_contracts=total,remaining_contracts=total-closed,
        verified_acceptance_percent=round(100*closed/total,6) if total else None,
        actual_implementation_percent=None,actual_implementation_percent_certified=False,
        counts=queue['counts'],shared_batches=len(queue['shared_batches']),
        remaining_list_ref='#/completion_ledger/items',batch_queue_ref='#/current_finish_queue/shared_batches',
        source_baseline_scope=ledger['scope'],global_source_scope_certified=False,
        unassigned_remaining=sum(not r.get('closed') and not assignments.get(r['id']) for r in items.values()),
        independent_diagnostics=diagnostics,
        meaning='Verified acceptance of fixed supplied contracts, NOT fraction of existing engine code/effort; unassessed and partial contracts may already contain implemented code',
        user_requested_actual_implementation_percentage_task_complete=False,
        user_phase_progress=dict(phase='DIAGNOSTIC_CLASSIFICATION_NOT_IMPLEMENTATION_COMPLETION',
            classified=total-unassessed,total=total,remaining_unassessed=unassessed,
            percent=round(100*(total-unassessed)/total,2) if total else None,
            done_list_ref='#/completion_ledger/items',remaining_list_ref='#/current_finish_queue/shared_batches',
            meaning='Classified scoped evidence or named blocking cause; PARTIAL and BLOCKED are NOT finished implementation'),
        missing_for_requested_percent='Current implementation/connection assessment with adequate scoped proof for every unassessed contract, and complete selected source baseline')
    report['finish_plan']=result
    axis=report.get('implementation_axis')
    if axis:
        result['implementation_axis_ref']='#/implementation_axis'
        result['verified_implementation_percent']=axis['verified_implementation_percent']
        result['actual_implementation_percent']=axis['actual_implementation_percent']
        result['actual_implementation_percent_certified']=axis['assessment_complete']
        result['implementation_done']=axis['implemented']
        result['implementation_not_yet_certified']=axis['not_yet_certified']
        result['user_requested_actual_implementation_percentage_task_complete']=bool(
            axis['assessment_complete'] and report.get('source_coverage_complete') and not diagnostics)
    ledger['finish_plan_ref']='#/finish_plan'
    return result


def audit_completion_links(report, repo):
    """Check every supplied obligation, not only the first rejected branch.

    This is reusable structural/code-identity validation, not a semantic
    verifier. Unknown owners are explicit; a found symbol never closes a
    behavior contract. Read each source file once with a bounded budget.
    """
    items=report['completion_ledger']['items'];by_id={};diagnostics=[];cache={}
    def problem(owner,reason,inputs,expected,actual):
        diagnostics.append(dict(OWNER=owner,REASON_CODE=reason,INPUT_STATE=inputs,
            EXPECTED=expected,ACTUAL=actual,ACTION_TAKEN='NO_LINK_CREDIT_CONTINUE_INDEPENDENT_SIBLINGS'))
    for item in items:
        identity=item.get('id')
        if identity in by_id:
            problem(str(identity),'COMPLETION_ID_DUPLICATE',identity,'Unique source obligation','Duplicate')
        by_id[identity]=item
    def pointer(ref):
        if not isinstance(ref,str) or not ref.startswith('#/'):
            raise ValueError('LOCAL_JSON_POINTER_REQUIRED')
        value=report
        for part in ref[2:].split('/'):
            # RFC6901 escapes are decoded exactly once; no URI/name guessing.
            if re.search(r'~(?![01])',part):raise ValueError('JSON_POINTER_ESCAPE_INVALID')
            key=part.replace('~1','/').replace('~0','~')
            if isinstance(value,list):
                if not re.fullmatch(r'0|[1-9][0-9]*',key):raise ValueError('ARRAY_INDEX_INVALID')
                value=value[int(key)]
            else:value=value[key]
        return value
    rows=[];edges={}
    for item in items:
        identity=item['id'];failures_before=len(diagnostics);refs=[]
        for role,values in [('SOURCE',[item.get('source_ref')]),
                ('SCOPED_EVIDENCE',item.get('current_assessment',{}).get('evidence_refs',[]))]:
            for ref in values:
                try:pointer(ref);state='RESOLVED_NOT_SEMANTIC_PROOF'
                except (KeyError,IndexError,ValueError,TypeError) as error:
                    state='UNRESOLVED';problem(identity,'COMPLETION_REFERENCE_UNRESOLVED',
                        dict(role=role,ref=ref),'Existing exact local evidence/source pointer',str(error))
                refs.append(dict(role=role,ref=ref,state=state))
        dependencies=item.get('dependencies',[]);edges[identity]=[]
        for dep in dependencies:
            if dep not in by_id:
                problem(identity,'COMPLETION_DEPENDENCY_UNRESOLVED',dep,'Existing obligation ID','Not in supplied baseline')
            else:edges[identity].append(dep)
        candidates=list(item.get('current_code_owners',[]))+list(item.get('current_code_owner_candidates',[]))
        handler=item.get('existing_handler_candidate') or {}
        for prefix in ('runtime','adapter'):
            if handler.get(prefix+'_path'):
                candidates.append(dict(path=handler[prefix+'_path'],symbol=handler.get(prefix+'_symbol','')))
        if item.get('kind')=='RENDERER_CONSUMER':
            candidates.extend(report.get('current_renderer_inputs',{}).get('current_owner_candidates',[]))
        checked=[];seen=set()
        for candidate in candidates:
            if not isinstance(candidate,dict) or not isinstance(candidate.get('path'),str):
                problem(identity,'OWNER_CANDIDATE_INVALID',candidate,'Typed repo-relative code reference','Missing/invalid path')
                checked.append(dict(state='OWNER_CANDIDATE_INVALID'));continue
            path=candidate.get('path');symbol=candidate.get('symbol','');expected=candidate.get('sha256')
            locations=candidate.get('locations',[])
            if not isinstance(symbol,str) or (expected is not None and
                    (not isinstance(expected,str) or not re.fullmatch(r'[0-9a-f]{64}',expected))) or not isinstance(locations,list):
                problem(identity,'OWNER_CANDIDATE_INVALID',candidate,'String symbol and optional SHA256','Invalid identity fields')
                checked.append(dict(path=path,state='OWNER_CANDIDATE_INVALID'));continue
            key=(path,symbol,expected)
            if key in seen:continue
            seen.add(key)
            if path not in cache:
                try:
                    source=Path(path)
                    if source.is_absolute() or '..' in source.parts:raise ValueError('RELATIVE_REPO_OWNER_REQUIRED')
                    source=repo/source
                    if not source.resolve().is_relative_to(repo.resolve()):
                        raise ValueError('OWNER_PATH_ESCAPES_REPO')
                    if source.stat().st_size>2*1024*1024:raise ValueError('OWNER_SOURCE_BUDGET_EXCEEDED')
                    raw=source.read_bytes();cache[path]=(raw,hashlib.sha256(raw).hexdigest(),None)
                except (OSError,ValueError,TypeError) as error:cache[path]=(b'',None,str(error))
            raw,digest,error=cache[path]
            if error:state='OWNER_UNAVAILABLE'
            elif expected and expected!=digest:state='OWNER_IDENTITY_CHANGED'
            elif (symbol and symbol.encode() not in raw) or any(
                    not isinstance(loc,dict) or not isinstance(loc.get('symbol'),str)
                    or loc['symbol'].encode() not in raw for loc in locations):
                state='OWNER_SYMBOL_UNRESOLVED'
            else:state='CODE_LOCATION_VERIFIED_NOT_BEHAVIOR_PROOF'
            checked.append(dict(path=path,symbol=symbol,expected_sha256=expected,
                current_sha256=digest,state=state))
            if state!='CODE_LOCATION_VERIFIED_NOT_BEHAVIOR_PROOF':
                problem(identity,state,dict(path=path,symbol=symbol,expected_sha256=expected),
                    'Current exact code identity and declared symbol',error or digest)
        rows.append(dict(id=identity,references=refs,dependencies=dependencies,code_candidates=checked,
            code_location_state='CANDIDATES_VERIFIED' if checked and all(
                r['state']=='CODE_LOCATION_VERIFIED_NOT_BEHAVIOR_PROOF' for r in checked)
                else 'CANDIDATE_VALIDATION_FAILED' if checked else 'OWNER_NOT_REGISTERED_FOR_THIS_OBLIGATION',
            independent_errors=len(diagnostics)-failures_before,
            behavior_execution_certified=False))
    # Iterative DFS bounds stack/memory on deep dependency trees. Cycles remain
    # visible, but never prevent unrelated branches from being inventoried.
    colors={};cycles=set()
    for root in edges:
        if colors.get(root):continue
        colors[root]=1;stack=[(root,iter(edges[root]))]
        while stack:
            node,children=stack[-1]
            child=next(children,None)
            if child is None:colors[node]=2;stack.pop();continue
            if colors.get(child)==1:cycles.add((node,child))
            elif not colors.get(child):colors[child]=1;stack.append((child,iter(edges[child])))
    for node,child in sorted(cycles):
        problem(node,'COMPLETION_DEPENDENCY_CYCLE',child,'Acyclic supplied prerequisite graph','Back edge')
    result=dict(schema='solum.parent-completion-links/v1',rows=rows,
        counts=dict(Counter(r['code_location_state'] for r in rows)),
        source_files_read=len(cache),independent_diagnostics=diagnostics,
        structural_links_valid=not diagnostics,actual_implementation_percent=None,
        policy='Structural links/current file identities only; unavailable registration is NOT absent capability; no closure from code symbols')
    report['completion_link_audit']=result
    report['completion_ledger']['link_audit_ref']='#/completion_link_audit'
    report['finish_plan']['link_audit_ref']='#/completion_link_audit'
    report['finish_plan']['structural_links_valid']=result['structural_links_valid']
    return result


def collect_batch_diagnostics(report):
    """Consolidate explicit causal receipts from every evaluated sibling.

    Do not mistake source metadata or an unassessed capability for a failure.
    Shared implementation gaps and incomplete review stay references to the
    existing queue, not another ledger or another progress denominator.
    """
    required={'OWNER','REASON_CODE','INPUT_STATE','EXPECTED','ACTUAL','ACTION_TAKEN'}
    receipts={};identity_barriers=[];visited=0
    def escaped(key):return str(key).replace('~','~0').replace('/','~1')
    stack=[('#',report)]
    while stack:
        ref,value=stack.pop();visited+=1
        if isinstance(value,dict):
            if required<=value.keys():
                payload={key:value[key] for key in sorted(required)}
                key=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                row=receipts.setdefault(key,dict(receipt=payload,refs=[]));row['refs'].append(ref)
            if value.get('state') in ('CURRENT_BYTES_CHANGED','ARTIFACT_UNAVAILABLE','OUTSIDE_ALLOWED_ROOTS_NOT_READ'):
                identity_barriers.append(dict(ref=ref,state=value['state'],
                    scope='Recorded evidence recertification boundary,NOT proof of a missing engine capability'))
            stack.extend((ref+'/'+escaped(k),v) for k,v in value.items() if k!='batch_diagnostics')
        elif isinstance(value,list):stack.extend((ref+'/'+str(i),v) for i,v in enumerate(value))
    rows=list(receipts.values())
    for row in rows:row['refs'].sort()
    groups={}
    for index,row in enumerate(rows):
        receipt=row['receipt'];key=(str(receipt['OWNER']),str(receipt['REASON_CODE']))
        group=groups.setdefault(key,dict(owner=key[0],reason_code=key[1],receipt_indices=[]))
        group['receipt_indices'].append(index)
    queue=report['current_finish_queue']
    return dict(schema='solum.parent-batch-diagnostics/v1',causal_receipts=rows,
        shared_causal_groups=[groups[key] for key in sorted(groups)],
        independent_causal_receipts=len(rows),traversed_values=visited,
        recorded_evidence_identity_barriers=identity_barriers,
        current_confirmed_gap_refs=['#/current_finish_queue/shared_batches/'+str(i)
            for i,b in enumerate(queue['shared_batches']) if b['status']=='CONFIRMED_GAP'],
        current_blocked_connection_refs=['#/current_finish_queue/shared_batches/'+str(i)
            for i,b in enumerate(queue['shared_batches']) if b['status']=='BLOCKED_BY_DEPENDENCY'],
        remaining_unassessed_ref='#/current_finish_queue/shared_batches',
        scope='All explicit receipts in evaluated input families;NOT guarantee of every possible future/runtime/source error',
        actual_implementation_percent=None)


def build_semantic_reuse_index(report):
    """Plan one shared rule review, not one manual search per call/asset.

    Exact dependency IDs own semantics. Different rule identities or changed
    current owners never share a review, even when display names match. This
    index does NOT propagate binding/execution/parity to other consumers.
    """
    items=report['completion_ledger']['items'];by_id={r['id']:r for r in items}
    units={};diagnostics=[];calls=0;joined=0
    for item in items:
        if item.get('kind')!='SELECTED_CALL_CONSUMER':continue
        calls+=1;matches=[]
        for identity in item.get('dependencies',[]):
            requirement=by_id.get(identity)
            if not requirement or requirement.get('kind')!='BEHAVIOR_REQUIREMENT':continue
            if not identity.startswith('REQ::GRAPH_FUNCTION_VERSION::'):continue
            digest=requirement.get('source_rule_sha256')
            if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
                diagnostics.append(dict(OWNER=item['id'],REASON_CODE='SHARED_RULE_IDENTITY_UNVERIFIED',
                    INPUT_STATE=identity,EXPECTED='Exact source-rule SHA256 and dependency ID',
                    ACTUAL=digest,ACTION_TAKEN='NO_SHARED_REVIEW_CREDIT_KEEP_CONSUMER_VISIBLE'))
                continue
            refs=requirement.get('current_code_owners',[])
            current=sorted((r.get('path'),r.get('sha256'),r.get('symbol')) for r in refs)
            key=json.dumps([identity,digest,current],sort_keys=True,separators=(',',':'))
            unit=units.setdefault(key,dict(
                id='RULE_REVIEW::'+hashlib.sha256(key.encode()).hexdigest()[:24],
                requirement_id=identity,source_rule_sha256=digest,
                source_ref=requirement['source_ref'],current_owner_refs=refs,
                affected_assets=set(),consumer_ids=[],consumer_evidence_refs=[],
                assessment='SHARED_SEMANTIC_REVIEW_NOT_YET_CERTIFIED',
                action='Review exact rule/current lowerer once;then validate each linked caller input/order and downstream consumer',
                no_automatic_credit_axes=['binding','execution','parity']))
            unit['consumer_ids'].append(item['id'])
            unit['affected_assets'].update(item.get('affected_assets',[]))
            unit['consumer_evidence_refs'].extend(item.get('current_assessment',{}).get('evidence_refs',[]))
            matches.append(unit['id'])
        if matches:joined+=1
        else:
            diagnostics.append(dict(OWNER=item['id'],REASON_CODE='SHARED_RULE_DEPENDENCY_UNASSESSED',
                INPUT_STATE=item.get('dependencies',[]),EXPECTED='Exact behavior-rule dependency',
                ACTUAL='No eligible source-rule review unit',ACTION_TAKEN='KEEP_SEPARATE_CONSUMER_REVIEW_CONTINUE_SIBLINGS'))
    rows=list(units.values())
    for unit in rows:
        unit['affected_assets']=sorted(unit['affected_assets'])
        unit['consumer_ids']=sorted(set(unit['consumer_ids']))
        unit['consumer_evidence_refs']=sorted(set(unit['consumer_evidence_refs']))
        unit['linked_consumer_count']=len(unit['consumer_ids'])
    rows.sort(key=lambda u:(-u['linked_consumer_count'],u['id']))
    return dict(schema='solum.shared-semantic-review-index/v1',review_units=rows,
        selected_calls=calls,exactly_joined_calls=joined,unjoined_calls=calls-joined,
        shared_rule_units=len(rows),independent_diagnostics=diagnostics,
        source_membership_unchanged=True,actual_implementation_percent=None,
        policy='Largest shared rules first; no asset-name/display-name inference or full consumer closure from one example')


def reconcile_native_curve_catalog(report, path):
    """Inspect all selected cached DI resources, not one failing receiver.

    Reuse the existing resource layout/hash contract. Catalog validity never
    proves the current CurveIndex/receiver override/storage/dispatch binding.
    """
    from ueassettool.curve import NIAGARA_NATIVE_CURVE_CHANNELS
    assets={r['asset'] for r in report.get('systems',[])}
    version=report.get('parent_source',{}).get('engine');rows=[];errors=[];checked={}
    provenance=None
    try:
        if path.stat().st_size>16*1024*1024:raise ValueError('CURVE_CATALOG_BUDGET')
        raw=path.read_bytes();packet=json.loads(raw)
        provenance=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        if not isinstance(packet,dict) or packet.get('schema')!='solum.native-curve-bindings/v1' or packet.get('source_version')!=version:
            raise ValueError('CURVE_CATALOG_SCHEMA_OR_SOURCE_VERSION_CHANGED')
        resources=packet['lookup_resources'];bindings=packet['bindings']
        if not isinstance(resources,dict) or not isinstance(bindings,list):raise ValueError('CURVE_CATALOG_COLLECTION_SCHEMA')
    except (OSError,ValueError,KeyError,TypeError) as error:
        return dict(rows=[],input=provenance,independent_diagnostics=[dict(OWNER=str(path),
            REASON_CODE='CURVE_CATALOG_UNASSESSED',INPUT_STATE=version,EXPECTED='Bounded existing source-matched catalog',
            ACTUAL=str(error),ACTION_TAKEN='NO_CURVE_RESOURCE_CREDIT_CONTINUE_OTHER_FAMILIES')])
    seen=set();duplicates=set()
    for index,binding in enumerate(bindings):
        if not isinstance(binding,dict):
            errors.append(dict(OWNER=str(path),REASON_CODE='CURVE_BINDING_SCHEMA_INVALID',INPUT_STATE=index,
                EXPECTED='Typed source receiver row',ACTUAL=type(binding).__name__,
                ACTION_TAKEN='QUARANTINE_ROW_CONTINUE_SIBLINGS'));continue
        if not isinstance(binding.get('effect'),str):
            errors.append(dict(OWNER=str(path),REASON_CODE='CURVE_BINDING_EFFECT_INVALID',INPUT_STATE=index,
                EXPECTED='String exact source effect identity',ACTUAL=type(binding.get('effect')).__name__,
                ACTION_TAKEN='QUARANTINE_ROW_CONTINUE_SIBLINGS'));continue
        if binding.get('effect') not in assets:continue
        identity=(binding.get('effect'),binding.get('script'),binding.get('slot'))
        try:
            if any(not isinstance(binding.get(k),str) for k in ('effect','script','receiver','lookup_ref','source_class')):
                raise ValueError('CURVE_BINDING_IDENTITY_FIELDS')
            if type(binding.get('slot')) is not int or binding['slot']<0:raise ValueError('CURVE_BINDING_SLOT_INVALID')
            if identity in seen:
                duplicates.add(identity);raise ValueError('CURVE_BINDING_DUPLICATE')
            seen.add(identity)
            if binding.get('source_version')!=version:raise ValueError('CURVE_BINDING_SOURCE_VERSION_CHANGED')
            key=binding['lookup_ref']
            if key not in checked:
                resource=resources[key]
                expected=hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                if expected!=key:raise ValueError('CURVE_LOOKUP_CONTENT_HASH_CHANGED')
                channels=resource['channels'];n=resource['intervals'];values=resource['values']
                if (type(channels) is not int or channels not in (1,2,3,4)
                    or type(n) is not int or not 0<=n<=4096 or not isinstance(values,list)
                    or len(values)!=channels*(n+1)):
                    raise ValueError('CURVE_LOOKUP_LAYOUT_INVALID')
                if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>3.4028234663852886e38
                    for v in [resource['minimum'],resource['inverse'],*values]):
                    raise ValueError('CURVE_LOOKUP_NONFINITE_OR_NONNUMERIC')
                checked[key]=resource
            resource=checked[key]
            if (not re.fullmatch(r'[0-9a-f]{64}',str(resource.get('source_sha256','')))
                or binding.get('source_sha256')!=resource.get('source_sha256')):
                raise ValueError('CURVE_RECEIVER_LOOKUP_IDENTITY_CHANGED')
            if NIAGARA_NATIVE_CURVE_CHANNELS.get(binding['source_class'])!=resource['channels']:
                raise ValueError('CURVE_RECEIVER_CLASS_CHANNEL_MISMATCH')
            rows.append(dict(effect=binding['effect'],script=binding['script'],slot=binding['slot'],
                receiver=binding['receiver'],source_class=binding['source_class'],lookup_ref=key,
                channels=resource['channels'],state='RETAINED_TYPED_CURVE_RESOURCE_VERIFIED',
                current_binding_verified=False,current_execution_verified=False,
                remaining_inputs=binding.get('required_current_inputs',[])))
        except (ValueError,KeyError,TypeError) as error:
            errors.append(dict(OWNER=binding.get('receiver',str(path)),REASON_CODE='CURVE_RESOURCE_JOIN_REJECTED',
                INPUT_STATE=dict(index=index,identity=identity),EXPECTED='Exact source/version/layout/LUT content hash',
                ACTUAL=str(error),ACTION_TAKEN='NO_RESOURCE_CREDIT_CONTINUE_INDEPENDENT_RECEIVERS'))
    rows=[r for r in rows if (r['effect'],r['script'],r['slot']) not in duplicates]
    return dict(schema='solum.selected-native-curve-catalog/v1',input=provenance,rows=rows,
        selected_resources_verified=len(rows),unique_lookups_verified=len({r['lookup_ref'] for r in rows}),
        independent_diagnostics=errors,full_current_binding_verified=False,
        actual_implementation_percent=None)


def pack_source_caller_graphs(graphs):
    """Lossless shared graph payloads; stage/version headers stay independent."""
    payloads={};refs={};header_keys={'source_identity','selected_version','version_mode'}
    for identity,graph in graphs.items():
        payload={k:v for k,v in graph.items() if k not in header_keys}
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        payloads.setdefault(digest,payload)
        refs[identity]=dict(header={k:graph[k] for k in header_keys if k in graph},payload_ref=digest)
    return refs,payloads


def load_source_caller_cache(path):
    if path.stat().st_size>16*1024*1024:raise ValueError('SOURCE_CALLER_CACHE_BYTE_BUDGET')
    raw=path.read_bytes()
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:raw=stream.read(128*1024*1024+1)
        if len(raw)>128*1024*1024:raise ValueError('SOURCE_CALLER_CACHE_EXPANSION_BUDGET')
    saved=json.loads(raw)
    if saved.get('schema')=='solum.source-caller-graph-cache/v2':
        payloads=saved['graph_payloads'];graphs={}
        for digest,payload in payloads.items():
            actual=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if actual!=digest:raise ValueError('SOURCE_CALLER_PAYLOAD_CONTENT_HASH_CHANGED')
        for identity,row in saved['graphs'].items():
            if set(row['header'])-{'source_identity','selected_version','version_mode'}:
                raise ValueError('SOURCE_CALLER_HEADER_SCHEMA_INVALID')
            graphs[identity]={**payloads[row['payload_ref']],**row['header']}
            if graphs[identity].get('source_identity')!=identity:
                raise ValueError('SOURCE_CALLER_SCRIPT_HEADER_IDENTITY_CHANGED')
        saved['graphs']=graphs
    elif saved.get('schema')!='solum.source-caller-graph-cache/v1':
        raise ValueError('SOURCE_CALLER_CACHE_SCHEMA_UNSUPPORTED')
    return saved


def write_source_caller_cache(path, saved):
    """Stream compressed generated IR atomically, without giant JSON copies."""
    temporary=None
    try:
        with tempfile.NamedTemporaryFile('wb',dir=path.parent,prefix='.source-callers-',delete=False) as stream:
            temporary=Path(stream.name)
            with gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0,compresslevel=3) as compressed:
                with io.TextIOWrapper(compressed,encoding='utf-8') as text:
                    json.dump(saved,text,sort_keys=True,ensure_ascii=False,separators=(',',':'))
        if temporary.stat().st_size>16*1024*1024:raise ValueError('SOURCE_CALLER_COMPRESSED_OUTPUT_BUDGET')
        temporary.replace(path)
    finally:
        if temporary is not None and temporary.exists():temporary.unlink()


def acquire_source_caller_graphs(system, cache, *, allow_acquire=True):
    """Acquire absent original caller IR once; cached bytes are reusable data.

    Called explicitly, never by ordinary diagnostic replay. The caller must
    bound worker memory/CPU. Every independent Spawn/Update is attempted.
    Source structural IR does not certify runtime selection or implementation.
    """
    from ueassettool.contracts import export_niagara_contract
    from ueassettool.module_graph import compile_graph_contract
    source_path=Path(system['source_summary'])
    summary=json.loads(source_path.read_bytes());source=summary['source']
    root=Path(source['path']);digest=hashlib.sha256(root.read_bytes()).hexdigest()
    if digest!=system['source_sha256'] or digest!=source['sha256']:
        raise ValueError('SOURCE_CALLER_ROOT_IDENTITY_CHANGED')
    targets=sorted({e['stages'][phase] for e in system['emitter_stage_owners']
        for phase in ('spawn_script','update_script')})
    decoder_refs={str(p.relative_to(Path(__file__).resolve().parents[2])):
        hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [Path(__file__).resolve().parents[1]/'ue_asset_tool/src/ueassettool'/name
            for name in ('contracts.py','blueprint.py','properties.py','package.py','module_graph.py')]}
    destination=cache/(digest+'.source-callers.json')
    if destination.exists():
        saved=load_source_caller_cache(destination)
        if (saved.get('source_root_sha256')!=digest or saved.get('requested_scripts')!=targets
            or saved.get('source_engine')!=source['engine'] or saved.get('decoder_refs')!=decoder_refs):
            raise ValueError('SOURCE_CALLER_CACHE_IDENTITY_CHANGED')
        return dict(path=str(destination),sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
            status='REUSED_SOURCE_STRUCTURAL_IR',graphs=len(saved['graphs']),failures=saved['independent_diagnostics'],
            runtime_credit=False)
    if not allow_acquire:raise ValueError('SOURCE_CALLER_ACQUISITION_NOT_AUTHORIZED')
    contract=export_niagara_contract(root)
    if contract['source']['sha256']!=digest or contract['source']['engine']!=source['engine']:
        raise ValueError('SOURCE_CALLER_DECODED_IDENTITY_CHANGED')
    graphs={};errors=[]
    for identity in targets:
        try:graphs[identity]=compile_graph_contract(contract,identity,None)
        except (ValueError,KeyError,TypeError) as error:
            errors.append(dict(OWNER=identity,REASON_CODE='SOURCE_CALLER_GRAPH_UNASSESSED',
                INPUT_STATE=digest,EXPECTED='Original structural script graph with typed pins/defaults/edges',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_STAGE_UNASSESSED_CONTINUE_INDEPENDENT_STAGES'))
    graph_refs,payloads=pack_source_caller_graphs(graphs)
    saved=dict(schema='solum.source-caller-graph-cache/v2',source_root_sha256=digest,
        source_engine=source['engine'],decoder_refs=decoder_refs,requested_scripts=targets,
        graphs=graph_refs,graph_payloads=payloads,
        independent_diagnostics=errors,runtime_selection_certified=False,
        policy='Original structural IR only; preserve version_mode and exact source selection boundaries')
    cache.mkdir(parents=True,exist_ok=True);write_source_caller_cache(destination,saved)
    return dict(path=str(destination),sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
        status='ACQUIRED_SOURCE_STRUCTURAL_IR',graphs=len(graphs),failures=errors,runtime_credit=False)


def reconcile_source_caller_graph_cache(report, cache, *, acquire=False):
    """One bounded worker per absent source root; ordinary replay never decodes.

    Reuse existing body execution/IR first, not re-acquire proved ChainShield.
    Workers isolate memory pressure from Termux/the report writer. Failed roots
    do not suppress independent roots and never admit incomplete source.
    """
    rows=[];errors=[]
    body=report['current_delivery_reconciliation']['source_body_execution_coverage']['rows']
    script=Path(__file__).resolve()
    worker=('import sys,json,resource;from pathlib import Path;'
        'resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024));'
        'resource.setrlimit(resource.RLIMIT_CPU,(90,90));'
        'sys.path.insert(0,str(Path(sys.argv[1]).parent));'
        'from vfx_parent_closure import acquire_source_caller_graphs;'
        's=json.load(sys.stdin);print(json.dumps(acquire_source_caller_graphs(s,Path(sys.argv[2]),allow_acquire=sys.argv[3]=="1")))')
    for system in sorted(report['retained_dependency_join']['systems'],
            key=lambda s:(len(s.get('emitter_stage_owners',[])),s['asset'])):
        asset=system['asset'];current=[r for r in body if r['asset']==asset]
        if current and all(r.get('execution') for r in current):
            rows.append(dict(asset=asset,status='REUSE_EXISTING_SCOPED_BODY_IR_NO_REDECODE',
                stages=len(current)*2,source_ref='#/current_delivery_reconciliation/source_body_execution_coverage',
                runtime_credit=False));continue
        path=cache/(system['source_sha256']+'.source-callers.json')
        if not path.exists() and not acquire:
            rows.append(dict(asset=asset,status='SOURCE_CALLER_IR_NOT_PREPARED',stages=0,
                path=str(path),runtime_credit=False));continue
        try:
            # Cache validation and acquisition use the same bounded worker.
            # The worker only decodes when explicitly permitted and absent.
            result=subprocess.run([sys.executable,'-c',worker,str(script),str(cache),'1' if acquire else '0'],
                input=json.dumps(system),capture_output=True,text=True,timeout=120)
            if result.returncode:raise ValueError('SOURCE_CALLER_WORKER_EXIT_'+str(result.returncode)+':'+result.stderr[-400:])
            receipt=json.loads(result.stdout)
            rows.append(dict(asset=asset,**receipt))
        except (OSError,ValueError,subprocess.TimeoutExpired) as error:
            errors.append(dict(OWNER=asset,REASON_CODE='SOURCE_CALLER_WORKER_FAILED',
                INPUT_STATE=system['source_sha256'],EXPECTED='Bounded original graph acquisition or cached identity reuse',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_ROOT_UNASSESSED_CONTINUE_INDEPENDENT_SOURCE_ROOTS'))
            rows.append(dict(asset=asset,status='SOURCE_CALLER_IR_UNASSESSED',runtime_credit=False))
    return dict(schema='solum.source-caller-graph-reconciliation/v1',rows=rows,
        independent_diagnostics=errors,actual_implementation_percent=None,
        policy='Original structural IR only; not runtime selection/lowering/inputs/execution/parity; no fresh Editor job')


def assess_canonical_particle_admission(programs, repo):
    """Admit every prepared body in current production Java, without executing it.

    Collect independent field/constructor rejects, not just the first program.
    This is data-model/implementation evidence; no current port, scheduler,
    GPU dispatch, numerical parity or parent execution credit.
    """
    if not programs:return dict(rows=[],status='NO_PREPARED_PROGRAMS',execution_credit=False)
    if len(programs)>128:raise ValueError('CANONICAL_ADMISSION_PROGRAM_BUDGET')
    spec=importlib.util.spec_from_file_location('solum_admission_fixture',
        repo/'tools/ue_asset_tool/tests/test_birth_program.py')
    fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
    methods=[];calls=[];ids=[];fields=set();field_contracts={}
    for index,row in enumerate(programs):
        p=row['program'];identity=row['emitter']+'::'+row['phase'];ids.append(identity)
        fields.update(p['fields'])
        fields.update(r['source_field'] for r in p['instructions']
            if r['op'] in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD'))
        for name,reg in p['fields'].items():
            value=p['instructions'][reg]
            field_contracts.setdefault(name,set()).add((value['kind'],value['width']))
        for instruction in p['instructions']:
            if instruction['op'] in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD'):
                field_contracts.setdefault(instruction['source_field'],set()).add(
                    (instruction['kind'],instruction['width']))
        expression=fixture.java_program(p)
        # Resolve names at runtime, so an unsupported enum in one program does
        # not prevent compilation and inspection of independent siblings.
        expression=re.sub(r'Op\.([A-Z][A-Z_0-9]*)',r'Op.valueOf("\1")',expression)
        expression=re.sub(r'Kind\.([A-Z][A-Z_0-9]*)',r'Kind.valueOf("\1")',expression)
        methods.append('static void p'+str(index)+'(){'+expression+';}')
        calls.append('try{p'+str(index)+'();System.out.println("P\t'+str(index)+'\tPASS");}'
            'catch(RuntimeException e){System.out.println("P\t'+str(index)+'\tREJECT\t"+e.getMessage());}')
    probes=['try{Field.source('+json.dumps(field)+');}catch(RuntimeException e){'
        'System.out.println("F\t"+'+json.dumps(field)+'+"\t"+e.getMessage());}' for field in sorted(fields)]
    code=('import com.solum.engine.vfx.SolumVfxBirthProgram;'
        'import com.solum.engine.vfx.SolumVfxBirthProgram.*;'
        'public class SourceBodyAdmission {'+''.join(methods)+
        'public static void main(String[]args){'+''.join(probes+calls)+'}}')
    if len(code.encode())>4*1024*1024:raise ValueError('CANONICAL_ADMISSION_SOURCE_BUDGET')
    with tempfile.TemporaryDirectory(prefix='solum-body-admission-') as temporary:
        root=Path(temporary);path=root/'SourceBodyAdmission.java';path.write_text(code)
        compiled=subprocess.run(['javac','-J-Xmx128m','-sourcepath',str(repo/'apps/engine/src/main/java'),
            '-d',str(root),str(path)],capture_output=True,text=True,timeout=90)
        if compiled.returncode:raise ValueError('CANONICAL_ADMISSION_COMPILE_FAILED:'+compiled.stderr[-2000:])
        run=subprocess.run(['java','-Xmx64m','-cp',str(root),'SourceBodyAdmission'],
            capture_output=True,text=True,timeout=30)
        if run.returncode:raise ValueError('CANONICAL_ADMISSION_PROCESS_FAILED:'+run.stderr[-2000:])
    rows=[];field_failures=[]
    for line in run.stdout.splitlines():
        parts=line.split('\t',3)
        if parts[0]=='F':field_failures.append(dict(field=parts[1],reason=parts[2]))
        elif parts[0]=='P':
            index=int(parts[1]);rows.append(dict(id=ids[index],status=parts[2],
                reason=parts[3] if len(parts)>3 else None,
                program_sha256=hashlib.sha256(json.dumps(programs[index]['program'],sort_keys=True).encode()).hexdigest()))
    if len(rows)!=len(programs):raise ValueError('CANONICAL_ADMISSION_RECEIPT_COVERAGE')
    return dict(schema='solum.canonical-body-admission/v1',rows=rows,
        current_credit_allowed=True,
        counts=dict(Counter(row['status'] for row in rows)),independent_field_failures=field_failures,
        field_contracts=[dict(field=field,types=[dict(kind=kind,width=width) for kind,width in sorted(types)])
            for field,types in sorted(field_contracts.items())],
        input_identities=[dict(path=str(repo/relative),sha256=hashlib.sha256((repo/relative).read_bytes()).hexdigest())
            for relative in ('apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java',
                'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
                'tools/ue_asset_tool/tests/test_birth_program.py')],
        factory_function_sha256=hashlib.sha256(inspect.getsource(assess_canonical_particle_admission).encode()).hexdigest(),
        execution_credit=False,binding_credit=False,
        scope='Current production constructor and field/operation admission only,not execution or UE parity')


def assess_cached_particle_stages(system, caller_cache, shared_motion, witnesses, native_curves, source_cache, builtin_source_root=None):
    """Exercise current full-body lowerers, reusing exact source IR, not Editor.

    A rejected Spawn never supplies invented fields to Update. Independent
    emitters continue; the blocked Update remains an explicit obligation.
    This is compile readiness, never runtime/visual acceptance.
    """
    from ueassettool.motion_plan import plan_motion
    from ueassettool.module_graph import reuse_source_policy_graphs
    from ueassettool.birth_program import compile_spawn_graph_birth, compile_update_graph_step
    from ueassettool.binding_plan import plan_emitter_current_curve_ports
    raw=Path(system['source_summary']).read_bytes();source=json.loads(raw)
    if source['source']['sha256']!=system['source_sha256']:
        raise ValueError('PARTICLE_SUMMARY_SOURCE_IDENTITY_CHANGED')
    saved=load_source_caller_cache(Path(caller_cache)/(system['source_sha256']+'.source-callers.json'))
    if saved['source_root_sha256']!=system['source_sha256'] or saved['source_engine']!=source['source']['engine']:
        raise ValueError('PARTICLE_CALLER_SOURCE_IDENTITY_CHANGED')
    motion=plan_motion(source);shared=json.loads(Path(shared_motion).read_bytes())
    # Reuse the verifier, not a permissive function-name join. Disabled-version
    # aliases require the retained exact selected-version witness.
    graphs=dict(shared.get('source_module_graphs',{}))
    for graph in list(graphs.values()):
        witness=witnesses.get(graph.get('source_identity'))
        if witness and str(graph.get('selected_version','')).replace('-','').upper()==witness['selected_version'].replace('-','').upper():
            graphs.setdefault(graph['source_identity']+'|None',graph)
    candidates=[dict(source_engine=shared['source_engine'],source_module_graphs=graphs)]
    module_files=list(Path(shared_motion).parent.joinpath('module_graphs').glob('*.json'))
    for path in sorted(module_files):
        if path.stat().st_size>16*1024*1024:raise ValueError('PARTICLE_SELECTED_MODULE_CACHE_BUDGET')
        graph=json.loads(path.read_bytes())
        if graph.get('schema')!='solum.niagara-versioned-graph-ir/v1':continue
        key=graph['source_identity']+'|'+str(graph.get('selected_version'))
        bank={key:graph}
        if graph.get('version_mode')=='SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION':
            bank[graph['source_identity']+'|None']=graph
        candidates.append(dict(source_engine=shared['source_engine'],source_module_graphs=bank))
    reuse=reuse_source_policy_graphs(motion,candidates)
    native=json.loads(Path(native_curves).read_bytes());rows=[];failures=[]
    from ueassettool.module_eval import analyze_callsite_bindings, source_system_parameters
    call_bindings=[]
    # Diagnose every independent direct caller before full-stage execution.
    # Missing producer values remain unresolved; never manufacture particle
    # fields to get past a failed Spawn. This pass can inspect Update siblings.
    admission_programs=[]
    for emitter in system['emitter_stage_owners']:
        name=emitter['emitter']
        for phase in ('spawn','update'):
            selected=[s for s in motion['stages'] if s['script']==emitter['stages'][phase+'_script']]
            if len(selected)!=1:continue  # Full-stage gate below retains the rejection.
            stage=selected[0]
            for call in stage.get('function_calls',[]):
                identity=call.get('function_script');version=call.get('selected_script_version')
                item=dict(emitter=name,stage=stage['script'],phase=phase,node=call.get('node'),
                    function=identity,version=version,execution_credit=False)
                try:
                    graph=motion.get('source_module_graphs',{}).get(str(identity)+'|'+str(version))
                    if graph is None:raise ValueError('EXACT_CALL_MODULE_GRAPH_UNAVAILABLE')
                    parameters=source_system_parameters(motion,name)
                    item['binding_analysis']=analyze_callsite_bindings(graph,stage,call,graph.get('source_enum_root'),
                        local_space=motion['emitter_local_spaces'].get(name),
                        sim_target=motion['emitter_sim_targets'].get(name),
                        determinism=motion['emitter_random_contexts'].get(name,{}).get('deterministic'),
                        assignment_graphs=motion.get('source_module_graphs',{}),parameters=parameters)
                    item['status']='SOURCE_BINDING_REQUIREMENTS_ANALYZED_NOT_CURRENT_EXECUTION'
                except (ValueError,KeyError,TypeError) as error:
                    item.update(status='CALL_BINDING_UNASSESSED',diagnostic=dict(OWNER=call.get('node') or stage['script'],
                        REASON_CODE='PARTICLE_INDEPENDENT_CALL_BINDING_UNASSESSED',INPUT_STATE=dict(function=identity,version=version),
                        EXPECTED='Exact selected caller binding analysis without invented current values',ACTUAL=str(error),
                        ACTION_TAKEN='KEEP_CALL_OPEN_CONTINUE_ALL_INDEPENDENT_CALLS'))
                call_bindings.append(item)
    # Recover serialized namespaces from the retained Editor package, not from
    # display names or by stripping an instance suffix. This input was omitted
    # by the old thin matrix summary; it is not a missing runtime feature.
    root=source['source']['package'];relative='packages/'+hashlib.sha256(root.encode()).hexdigest()[:32]+'.json'
    cache=Path(source_cache);manifest=json.loads((cache/'manifest.json').read_bytes())
    entry=manifest['files'].get(relative);raw=(cache/relative).read_bytes()
    if not entry or len(raw)!=entry['compact_bytes'] or len(raw)>2*1024*1024:
        raise ValueError('PARTICLE_NAMESPACE_PACKAGE_IDENTITY_OR_BUDGET')
    package=json.loads(gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
    if package['package']!=root or package['status']!='EXPORTED':raise ValueError('PARTICLE_NAMESPACE_PACKAGE_OWNER')
    aliases={}
    for obj in package['objects']:
        if obj.get('class')!='/Script/Niagara.NiagaraEmitter':continue
        path=obj['path'];owner=path.replace(':','.',1)
        values=[p['value_ue_text'] for p in obj.get('properties',[]) if p.get('name')=='UniqueEmitterName']
        if owner in aliases or len(values)!=1:raise ValueError('PARTICLE_NAMESPACE_ALIAS_NOT_UNIQUE:'+owner)
        aliases[owner]=values[0]
    curve_source=dict(source,emitters=[dict(e,unique_emitter_name=aliases.get(e['object'])) for e in source['emitters']])
    from ueassettool.gpu_wrapper_fields import load_source_scripts, source_dataset_contract, source_particle_static_booleans, source_cpu_unique_id_contract
    from ueassettool.gpu_particle_program import SOURCE_REVISION
    datasets={};dataset_errors={};compiled_scripts={}
    gpu_manifest=Path(caller_cache)/'manifest.json'
    if gpu_manifest.exists():
        for script in load_source_scripts(caller_cache,root+'.'+root.rsplit('/',1)[1]):
            if script['path'] in compiled_scripts:raise ValueError('PARTICLE_COMPILED_SCRIPT_NOT_UNIQUE')
            compiled_scripts[script['path']]=script
            if not script['path'].endswith('.GPUComputeScript'):continue
            name=script['path'].rsplit(':',1)[-1].removesuffix('.GPUComputeScript')
            if name in datasets or name in dataset_errors:raise ValueError('PARTICLE_GPU_DATASET_OWNER_NOT_UNIQUE')
            try:datasets[name]=source_dataset_contract(script,source_revision=SOURCE_REVISION)
            except (ValueError,KeyError,TypeError) as error:dataset_errors[name]=str(error)
    # Index every unresolved direct/nested graph before full-stage evaluation.
    # It remains a structural candidate when branch selection is not proven;
    # the first lowering reject does not hide these independent requirements.
    unresolved=[]
    mount_roots={str(Path(g['source_enum_root']).parent) for g in graphs.values() if g.get('source_enum_root')}
    for key in sorted(set(reuse['remaining_direct_keys'])|set(reuse['remaining_nested_keys'])):
        identity,version=key.rsplit('|',1)
        paths=[Path(mount)/(identity.split('.',1)[0][len('/Niagara/'):]+'.uasset') for mount in sorted(mount_roots)]
        available=[p for p in paths if p.is_file()]
        # Only use the pinned acquired source mirror when original retained
        # mounts have no bytes. Never replace or prefer a different old asset.
        if not available and builtin_source_root:
            candidate=Path(builtin_source_root)/(identity.split('.',1)[0][len('/Niagara/'):]+'.uasset')
            if candidate.is_file():available=[candidate]
        unresolved.append(dict(identity=identity,selected_version=version,
            classification='SOURCE_GRAPH_NOT_CONNECTED' if available else 'SOURCE_BYTES_NOT_IN_CURRENT_MOUNTS',
            available_source_paths=[str(p) for p in available],
            active_branch_certified=False,implementation_gap_certified=False))
    def failure(emitter,phase,error,status='REJECTED'):
        receipt=dict(OWNER=emitter+'.'+phase,REASON_CODE='CURRENT_PARTICLE_STAGE_PREFLIGHT_REJECT',
            INPUT_STATE=system['source_sha256'],EXPECTED='Exact source full-stage lowering with typed inputs',
            ACTUAL=str(error),ACTION_TAKEN='NO_RUNTIME_ADMISSION_CONTINUE_INDEPENDENT_EMITTERS')
        failures.append(receipt);return dict(status=status,diagnostic=receipt)
    for emitter in system['emitter_stage_owners']:
        name=emitter['emitter'];row=dict(emitter=name,runtime_admitted=False)
        try:
            graph=dict(saved['graphs'][emitter['stages']['spawn_script']],source_sha256=system['source_sha256'])
            spawn=compile_spawn_graph_birth(motion,name,graph,system['source_sha256'],dataset_fields={
                'Particles.Age':(1,'float'),'Particles.NormalizedAge':(1,'float'),'DataInstance.Alive':(1,'bool')})
            row['spawn']=dict(status='LOWERED_NOT_EXECUTED',instructions=len(spawn['instructions']),sim_target=spawn['sim_target'])
            admission_programs.append(dict(emitter=name,phase='spawn',program=spawn))
        except (ValueError,KeyError,TypeError) as error:
            row['spawn']=failure(name,'spawn',error)
            row['update']=failure(name,'update','SPAWN_OUTPUT_FIELDS_UNAVAILABLE','BLOCKED_BY_DEPENDENCY')
            rows.append(row);continue
        try:
            fields={field:(spawn['instructions'][reg]['width'],spawn['instructions'][reg]['kind'])
                    for field,reg in spawn['fields'].items()}
            # GPU persisted fields require the saved UE wrapper dataset. Do not
            # substitute inferred Spawn outputs for its authoritative layout.
            dataset=None
            if spawn['sim_target']=='ENiagaraSimTarget::GPUComputeSim':
                emitter_short=name.rsplit('.',1)[-1]
                if emitter_short in dataset_errors:raise ValueError(dataset_errors[emitter_short])
                dataset=datasets.get(emitter_short)
                if dataset is None:raise ValueError('PARTICLE_GPU_SOURCE_DATASET_REQUIRED')
                for field,(kind,width) in dataset['field_layout'].items():
                    if field.startswith(('Particles.Initial.','Particles.Previous.')):continue
                    if field in fields and fields[field]!=(width,kind):raise ValueError('PARTICLE_GPU_DATASET_TYPE_CONFLICT:'+field)
                    fields[field]=(width,kind)
            fields.update({'Particles.Age':(1,'float'),'Particles.NormalizedAge':(1,'float'),'DataInstance.Alive':(1,'bool')})
            initial={'Particles.Initial.'+field[len('Particles.'):]:shape for field,shape in fields.items() if field.startswith('Particles.')}
            ports=plan_emitter_current_curve_ports(curve_source,native,source_script=emitter['stages']['update_script'])
            graph=dict(saved['graphs'][emitter['stages']['update_script']],source_sha256=system['source_sha256'])
            suffix='.GPUComputeScript' if dataset else '.UpdateScript'
            source_path=root+'.'+root.rsplit('/',1)[1]+':'+name.rsplit('.',1)[-1]+suffix
            compiled=compiled_scripts.get(source_path)
            if compiled is None:raise ValueError('PARTICLE_CURRENT_COMPILED_STAGE_REQUIRED:'+source_path)
            static_fields=source_particle_static_booleans(compiled,source_revision=SOURCE_REVISION)
            wrapper_inputs={}
            if dataset is None and 'Name="UniqueID"' in compiled.get('vm_fields',{}).get('Attributes',''):
                source_spawn=compiled_scripts.get(source_path.removesuffix('.UpdateScript')+'.SpawnScript')
                if source_spawn is None:raise ValueError('PARTICLE_CURRENT_COMPILED_SPAWN_REQUIRED')
                unique=source_cpu_unique_id_contract(source_spawn,compiled,source_revision=SOURCE_REVISION)
                fields[unique['field']]=(unique['width'],unique['kind'])
                wrapper_inputs['unique_id']=unique
            update=compile_update_graph_step(motion,name,graph,system['source_sha256'],current_fields=fields,
                initial_fields=initial,curve_ports=ports['emitters'][name]['curve_ports'],
                previous_fields=dataset['previous_snapshots']['existing'] if dataset else None,
                static_fields=static_fields,source_compiled_script=compiled if dataset is None else None)
            row['update']=dict(status='LOWERED_NOT_EXECUTED',instructions=len(update['instructions']),
                source_static_fields=static_fields,source_wrapper_inputs=wrapper_inputs,
                source_compiler_constants=update.get('source_compiler_constants',{}))
            admission_programs.append(dict(emitter=name,phase='update',program=update))
        except (ValueError,KeyError,TypeError) as error:row['update']=failure(name,'update',error)
        rows.append(row)
    repo=Path(__file__).resolve().parents[2]
    inputs={Path(system['source_summary']),Path(shared_motion),Path(native_curves),cache/relative,
        cache/'manifest.json',Path(source['source']['path']),
        Path(caller_cache)/(system['source_sha256']+'.source-callers.json')}
    inputs.update(module_files)
    if gpu_manifest.exists():
        inputs.add(gpu_manifest)
        for entry in json.loads(gpu_manifest.read_bytes())['files']:
            if entry['system_path']==root+'.'+root.rsplit('/',1)[1]:inputs.add(Path(caller_cache)/entry['file'])
    inputs.update(repo/'tools/ue_asset_tool/src/ueassettool'/name for name in (
        'birth_program.py','module_eval.py','motion_plan.py','module_graph.py','binding_plan.py',
        'gpu_wrapper_fields.py','gpu_particle_program.py','gpu_composite_schedule.py'))
    for graph in motion.get('source_module_graphs',{}).values():
        identity=graph.get('source_identity','');enum=graph.get('source_enum_root')
        if enum and identity.startswith('/Niagara/'):
            inputs.add(Path(enum).parent/(identity.split('.',1)[0][len('/Niagara/'):]+'.uasset'))
            inputs.update(Path(enum).rglob('*.uasset'))
    identities=[]
    for path in sorted(inputs):
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        identities.append(dict(path=str(path),sha256=digest))
    return dict(asset=system['asset'],rows=rows,source_graph_reuse=reuse,independent_diagnostics=failures,
        host_admission_programs=admission_programs,
        current_lowering_input_identities=identities,
        independent_call_binding_assessment=call_bindings,
        preflight_function_sha256=hashlib.sha256(inspect.getsource(assess_cached_particle_stages).encode()).hexdigest(),
        unresolved_source_graph_candidates=unresolved,
        namespace_source=dict(path=str(cache/relative),sha256=hashlib.sha256(raw).hexdigest(),aliases=aliases),
        policy='Full-stage current lowering only; rejected stages do not establish missing engine capability; no runtime credit')


def reconcile_particle_stage_preflight(report, caller_cache, shared_motion, native_curves, source_cache, builtin_source_root=None, artifact_path=None):
    """Bounded one-root workers; collect all independent source-body rejects."""
    witnesses={r['function']:r for r in report.get('retained_version_inputs',{}).get('functions',[])
        if r.get('status')=='PROVEN_DISABLED_VERSION_SINGLE_RECORD'}
    rows=[];diagnostics=[];admission_programs=[]
    body=report['current_delivery_reconciliation']['source_body_execution_coverage']['rows']
    worker=('import sys,json,resource;from pathlib import Path;'
        'resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024));'
        'resource.setrlimit(resource.RLIMIT_CPU,(90,90));'
        'sys.path.insert(0,str(Path(sys.argv[1]).parent));'
        'from vfx_parent_closure import assess_cached_particle_stages;'
        'p=json.load(sys.stdin);print(json.dumps(assess_cached_particle_stages(**p)))')
    for system in sorted(report['retained_dependency_join']['systems'],key=lambda s:len(s['emitter_stage_owners'])):
        retained=[r for r in body if r['asset']==system['asset']]
        if retained and all(r.get('execution') for r in retained):
            rows.append(dict(asset=system['asset'],status='REUSE_EXISTING_BODY_EXECUTION',emitters=len(retained)));continue
        try:
            inputs=dict(system=system,caller_cache=str(caller_cache),shared_motion=str(shared_motion),
                witnesses=witnesses,native_curves=str(native_curves),source_cache=str(source_cache),
                builtin_source_root=str(builtin_source_root) if builtin_source_root else None)
            result=subprocess.run([sys.executable,'-c',worker,str(Path(__file__).resolve())],
                input=json.dumps(inputs),capture_output=True,text=True,timeout=120)
            if result.returncode:raise ValueError('PARTICLE_WORKER_EXIT_'+str(result.returncode)+':'+result.stderr[-500:])
            row=json.loads(result.stdout);admission_programs.extend(row.pop('host_admission_programs',[]))
            rows.append(row);diagnostics.extend(row['independent_diagnostics'])
        except (OSError,ValueError,subprocess.TimeoutExpired) as error:
            diagnostics.append(dict(OWNER=system['asset'],REASON_CODE='PARTICLE_PREFLIGHT_WORKER_FAILED',
                INPUT_STATE=system['source_sha256'],EXPECTED='Bounded retained full-stage preflight',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_ROOT_UNASSESSED_CONTINUE_OTHER_ROOTS'))
            rows.append(dict(asset=system['asset'],status='UNASSESSED_WORKER_FAILURE'))
    prepared=None
    if artifact_path and admission_programs:
        from ueassettool.module_graph import _atomic_json
        prepared=dict(schema='solum.prepared-source-particle-stages/v1',programs=admission_programs,
            source_inputs=[ref for system in rows for ref in system.get('current_lowering_input_identities',[])],
            preflight_function_sha256=hashlib.sha256(inspect.getsource(assess_cached_particle_stages).encode()).hexdigest(),
            current_parent_binding=False,execution_credit=False)
        encoded=json.dumps(prepared).encode()
        if len(encoded)>8*1024*1024:raise ValueError('PREPARED_SOURCE_BODY_CACHE_BUDGET')
        _atomic_json(artifact_path,prepared)
        prepared=dict(path=str(artifact_path),sha256=hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
            program_count=len(admission_programs),scope='Original selected full-body normalized IR;no current-parent admission')
    try:admission=assess_canonical_particle_admission(admission_programs,Path(__file__).resolve().parents[2])
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
        admission=dict(rows=[],diagnostic=dict(OWNER='CANONICAL_PARTICLE_BODY',
            REASON_CODE='CANONICAL_BODY_ADMISSION_UNASSESSED',INPUT_STATE=len(admission_programs),
            EXPECTED='Bounded current production constructor batch',ACTUAL=str(error),
            ACTION_TAKEN='RETAIN_LOWERING_ONLY_NO_RUNTIME_CREDIT'))
    return dict(schema='solum.current-particle-stage-preflight/v1',rows=rows,canonical_admission=admission,
        prepared_program_artifact=prepared,
        independent_diagnostics=diagnostics,current_credit_allowed=True,
        runtime_credit=False,actual_implementation_percent=None)


def refresh_cached_particle_admission(preflight, repo):
    """Recheck current storage/bytecode without re-lowering retained source IR."""
    artifact=preflight.get('prepared_program_artifact') or {}
    path=Path(artifact.get('path',''))
    roots=[repo.resolve(),Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS').resolve()]
    if not any(path.resolve().is_relative_to(root) for root in roots):
        raise ValueError('PREPARED_PROGRAM_CACHE_OUTSIDE_MISSION_ROOTS')
    if path.stat().st_size>8*1024*1024:raise ValueError('PREPARED_PROGRAM_CACHE_BUDGET')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=artifact.get('sha256'):raise ValueError('PREPARED_PROGRAM_CACHE_CHANGED')
    data=json.loads(raw)
    if data.get('schema')!='solum.prepared-source-particle-stages/v1':raise ValueError('PREPARED_PROGRAM_CACHE_SCHEMA')
    if not preflight.get('current_credit_allowed'):raise ValueError('PREPARED_PROGRAM_SOURCE_INPUTS_STALE')
    expected={r['id']:r['program_sha256'] for r in preflight.get('canonical_admission',{}).get('rows',[])}
    actual={r['emitter']+'::'+r['phase']:hashlib.sha256(json.dumps(r['program'],sort_keys=True).encode()).hexdigest()
        for r in data['programs']}
    if len(actual)!=len(data['programs']):raise ValueError('PREPARED_PROGRAM_DUPLICATE_STAGE')
    if not expected or actual!=expected:raise ValueError('PREPARED_PROGRAM_ADMISSION_MEMBERSHIP_OR_HASH_CHANGED')
    result=dict(preflight)
    result['canonical_admission']=assess_canonical_particle_admission(data['programs'],repo)
    return result


def assess_prepared_particle_input_closure(preflight, repo):
    """Inventory every independent external read; never execute guessed inputs.

    Normalized source stages are already prepared. Reuse exact body hashes and
    keep code ownership distinct from current parent producer registration.
    Pure SSA instructions do not require a new external provider per module.
    """
    artifact=preflight.get('prepared_program_artifact') or {}
    path=Path(artifact.get('path',''))
    roots=[repo.resolve(),Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS').resolve()]
    if not any(path.resolve().is_relative_to(root) for root in roots):
        raise ValueError('INPUT_CLOSURE_CACHE_OUTSIDE_MISSION_ROOTS')
    if path.stat().st_size>8*1024*1024:raise ValueError('INPUT_CLOSURE_CACHE_BUDGET')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=artifact.get('sha256'):
        raise ValueError('INPUT_CLOSURE_CACHE_CHANGED')
    data=json.loads(raw)
    if data.get('schema')!='solum.prepared-source-particle-stages/v1' or not preflight.get('current_credit_allowed'):
        raise ValueError('INPUT_CLOSURE_SOURCE_IDENTITY_NOT_CURRENT')
    expected={r['id']:r['program_sha256'] for r in preflight.get('canonical_admission',{}).get('rows',[])}
    owners={
        'OWNER_POSE':('SolumFilamentVfxBackend.java','copyOwner'),
        'CURRENT_STATE':('SolumFilamentHeroVfxPresenter.java','prepareSourceParticleInputs'),
        'INITIAL_STATE':('SolumFilamentHeroVfxPresenter.java','initial.copyFrom'),
        'STEP_DELTA':('SolumFilamentHeroVfxPresenter.java','prepareSourceUpdate'),
        'NATIVE_CURVE':('SolumVfxBirthProgram.java','CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE'),
        'RNG_CONTEXT':('SolumVfxBirthProgram.java','cpuSeed')}
    source_dir=repo/'apps/engine/src/main/java/com/solum/engine/vfx'
    owner_witnesses={};owner_inputs=[]
    for family,(relative,symbol) in owners.items():
        candidate=source_dir/relative;text=candidate.read_text()
        owner_witnesses[family]=dict(path=str(candidate.relative_to(repo)),symbol=symbol,
            symbol_present=symbol in text,sha256=hashlib.sha256(candidate.read_bytes()).hexdigest(),
            scope='CURRENT_CODE_LOCATION_NOT_PARENT_PRODUCER_REGISTRATION')
    families={};diagnostics=[];seen=set();valid_stages=0;instruction_total=0
    for stage in data['programs']:
        identity=stage.get('emitter','')+'::'+stage.get('phase','')
        try:
            if identity in seen:raise ValueError('DUPLICATE_SOURCE_STAGE')
            seen.add(identity)
            program=stage['program'];digest=hashlib.sha256(json.dumps(program,sort_keys=True).encode()).hexdigest()
            if expected.get(identity)!=digest:raise ValueError('ORIGINAL_NORMALIZED_STAGE_CHANGED')
            instructions=program['instructions']
            if len(instructions)>8192:raise ValueError('STAGE_INSTRUCTION_BUDGET')
            valid_stages+=1;instruction_total+=len(instructions)
            for index,instruction in enumerate(instructions):
                op=instruction['op'];selector=None
                if op=='OWNER_POSITION' or op.startswith('OWNER_') and op.endswith('_ROW'):
                    family='OWNER_POSE';selector=op
                elif op in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD'):
                    family='CURRENT_STATE' if op=='CURRENT_PARTICLE_FIELD' else 'INITIAL_STATE'
                    selector=instruction.get('source_field')
                elif op=='CURRENT_STEP_DELTA':family='STEP_DELTA'
                elif op=='NATIVE_CURVE':family='NATIVE_CURVE';selector=instruction.get('curve_receiver')
                elif op.startswith('Numeric::') and 'Rand' in op:family='RNG_CONTEXT';selector=op
                else:continue
                # Missing one field/receiver never hides siblings in the stage.
                if family in ('CURRENT_STATE','INITIAL_STATE','NATIVE_CURVE') and not selector:
                    diagnostics.append(dict(OWNER=identity,REASON_CODE='SOURCE_EXTERNAL_READ_SELECTOR_MISSING',
                        INPUT_STATE=dict(instruction=index,op=op),EXPECTED='Exact original field or receiver',
                        ACTUAL=selector,ACTION_TAKEN='KEEP_THIS_READ_OPEN_CONTINUE_OTHER_INSTRUCTIONS'))
                key=family+'::'+str(selector or 'SOURCE_STEP_DELTA')
                row=families.setdefault(key,dict(id=key,family=family,source_selector=selector,
                    kind=instruction.get('kind'),width=instruction.get('width'),consumers=[],
                    current_owner=owner_witnesses[family],implementation_credit=False,binding_credit=False,
                    current_parent_binding='UNASSESSED_CURRENT_PRODUCER_AND_HISTORY',
                    action='Join selected stage to current producer/history; do not invent defaults or duplicate the existing owner'))
                if (row['kind'],row['width'])!=(instruction.get('kind'),instruction.get('width')):
                    # Random scalar/vector callers are legitimately different;
                    # retain all declared shapes instead of merging their ABI.
                    row['multiple_typed_shapes']=True
                row['consumers'].append(dict(stage=identity,instruction=index,kind=instruction.get('kind'),
                    width=instruction.get('width'),program_sha256=digest,
                    argument_registers=instruction.get('args',[]),
                    receiver_source_sha256=instruction.get('curve_source_sha256')))
        except (ValueError,KeyError,TypeError) as error:
            diagnostics.append(dict(OWNER=identity,REASON_CODE='PARTICLE_INPUT_STAGE_UNASSESSED',
                INPUT_STATE=artifact,EXPECTED='Current original normalized stage identity',ACTUAL=str(error),
                ACTION_TAKEN='NO_CREDIT_CONTINUE_OTHER_STAGES'))
    if set(expected)!=seen:
        diagnostics.append(dict(OWNER='SOURCE_STAGE_MEMBERSHIP',REASON_CODE='INPUT_STAGE_MEMBERSHIP_CHANGED',
            INPUT_STATE=sorted(seen),EXPECTED=sorted(expected),ACTUAL='MISSING_OR_ADDITIONAL_STAGES',
            ACTION_TAKEN='NO_COMPLETE_INVENTORY_CREDIT'))
    rows=sorted(families.values(),key=lambda row:row['id'])
    return dict(schema='solum.source-particle-current-input-closure/v1',artifact=artifact,rows=rows,
        verified_stage_count=valid_stages,expected_stage_count=len(expected),instruction_count=instruction_total,
        independent_external_reads=sum(len(r['consumers']) for r in rows),
        family_counts=dict(Counter(r['family'] for r in rows)),independent_diagnostics=diagnostics,
        inventory_complete=bool(expected and valid_stages==len(expected) and not diagnostics),
        implementation_credit=False,binding_credit=False,execution_credit=False,
        meaning='All external reads of the retained prepared stage subset, not all parent stages/controllers/renderers. Existing owner location is not an actual instance binding.')


def assess_particle_producer_boundaries(closure, repo):
    """One shared queue for all external reads, without mistaking ports for bindings.

    This reviews the existing producer boundary, not the mathematical correctness
    of every field or actual registration on the selected parent. Keep those
    obligations open even when the owning methods are present.
    """
    contracts={
        'CURRENT_STATE':('SolumFilamentHeroVfxPresenter.java',
            ('prepareSourceParticleInputs','currentParticleState'),
            'Current controller inputs are published into the same borrowed particle State before source dispatch',
            'Join each selected field to its producer, source ordering and current dispatch; do not seed absent fields'),
        'INITIAL_STATE':('SolumFilamentHeroVfxPresenter.java',
            ('initial.copyFrom(state)','initialParticleState'),
            'Initial particle snapshot is distinct from the current update State',
            'Verify snapshot timing for regular/interpolated birth and retained GPU mirror independently'),
        'STEP_DELTA':('SolumFilamentHeroVfxPresenter.java',
            ('currentStepDeltaSeconds!=delta','prepareSourceUpdate'),
            'Update provider must preserve the actual current particle step delta',
            'Join source component step and interpolation residual; renderer-clipped time is not source time'),
        'OWNER_POSE':('SolumFilamentVfxBackend.java',
            ('copyOwner','ownerMatricesAvailable','currentComponentNativeEntity'),
            'Bound source component provides current pose and matrices; interpolated birth has a distinct position port',
            'Verify current/previous source pose and local/world mapping at the selected component binding'),
        'NATIVE_CURVE':('SolumVfxBirthProgram.java',
            ('currentCurveResolver.resolve(c.curveReceiver)','CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE'),
            'Execution requires a receiver-resolved native LUT; default LUT core proof is not receiver registration',
            'Join receiver identity, source LUT hash and host overrides to selected instance resolver before dispatch'),
        'RNG_CONTEXT':('SolumVfxBirthProgram.java',
            ('cpuSeed','cpuLane','deterministicCounter','nondeterministicCounter'),
            'RNG consumes current execution context; a controlled proof seed is not original instance stream history',
            'Join CPU/GPU backend, original instance seed, lane/exec index, tick, stream reset and draw history')}
    rows=closure.get('rows',[]);groups=[];diagnostics=[];assigned=[]
    source_dir=repo/'apps/engine/src/main/java/com/solum/engine/vfx'
    for family,(filename,symbols,contract,action) in contracts.items():
        members=[row for row in rows if row.get('family')==family]
        if not members:continue
        path=source_dir/filename
        try:
            raw=path.read_bytes();text=raw.decode();missing=[s for s in symbols if s not in text]
        except (OSError,UnicodeError) as error:
            raw=b'';missing=list(symbols)
            diagnostics.append(dict(OWNER=family,REASON_CODE='PRODUCER_OWNER_UNREADABLE',
                INPUT_STATE=str(path),EXPECTED='Existing scoped producer owner',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_THIS_FAMILY_OPEN_CONTINUE_SIBLINGS'))
        identities=[row['id'] for row in members];assigned.extend(identities)
        groups.append(dict(id='PARTICLE_PRODUCER::'+family,family=family,
            input_group_ids=identities,external_reads=sum(len(r.get('consumers',[])) for r in members),
            owner=dict(path=str(path.relative_to(repo)),sha256=hashlib.sha256(raw).hexdigest(),
                inspected_boundary_symbols=list(symbols),missing_symbols=missing),
            boundary_review='OWNER_CONTRACT_CHANGED_REASSESS' if missing else 'EXISTING_PORT_NOT_SELECTED_PARENT_BINDING',
            contract=contract,next_action=action,current_parent_binding='UNASSESSED',
            implementation_credit=False,binding_credit=False,execution_credit=False))
    unassigned=[row['id'] for row in rows if row['id'] not in set(assigned)]
    duplicates=[identity for identity,count in Counter(assigned).items() if count!=1]
    return dict(schema='solum.particle-producer-boundaries/v1',groups=groups,
        input_group_count=len(rows),assigned_input_groups=len(assigned),unassigned_input_groups=unassigned,
        duplicate_input_groups=duplicates,independent_diagnostics=diagnostics,
        accounting_complete=bool(rows) and not unassigned and not duplicates and not diagnostics,
        implementation_credit=False,binding_credit=False,execution_credit=False,
        meaning='Shared existing owner boundary review; symbol presence does not certify core math, current registration or source parity')


def retain_particle_stage_preflight(previous, allowed_roots):
    """Revoke current lowering credit on any changed input; never auto-recompile."""
    refs=[r for system in previous.get('rows',[]) for r in system.get('current_lowering_input_identities',[])]
    if not refs:return dict(previous,replay_state='HISTORICAL_NO_CURRENT_INPUT_IDENTITIES',current_credit_allowed=False)
    checked={};changed=[]
    fingerprint=hashlib.sha256(inspect.getsource(assess_cached_particle_stages).encode()).hexdigest()
    for system in previous.get('rows',[]):
        if system.get('current_lowering_input_identities') and system.get('preflight_function_sha256')!=fingerprint:
            changed.append('DIAGNOSTIC_FUNCTION::assess_cached_particle_stages')
    roots=[Path(root).resolve() for root in allowed_roots]
    for ref in refs:
        path=ref.get('path');expected=ref.get('sha256')
        if path not in checked:
            try:
                resolved=Path(path).resolve()
                if not any(resolved==root or root in resolved.parents for root in roots):
                    raise OSError('PARTICLE_INPUT_OUTSIDE_ALLOWED_ROOTS')
                with Path(path).open('rb') as stream:checked[path]=hashlib.file_digest(stream,'sha256').hexdigest()
            except (OSError,TypeError):checked[path]=None
        if checked[path]!=expected:changed.append(path)
    result=dict(previous,replay_state='CURRENT_INPUT_HASHES_MATCH' if not changed else 'STALE_EXPLICIT_REFRESH_REQUIRED',
        current_credit_allowed=not changed,changed_inputs=sorted(set(changed)))
    admission=previous.get('canonical_admission')
    if isinstance(admission,dict) and admission.get('input_identities'):
        admission_changes=[]
        for ref in admission['input_identities']:
            try:
                candidate=Path(ref['path']).resolve()
                if not any(candidate.is_relative_to(root) for root in roots):raise ValueError('ADMISSION_INPUT_OUTSIDE_ROOTS')
                digest=hashlib.sha256(candidate.read_bytes()).hexdigest()
                if digest!=ref['sha256']:admission_changes.append(ref['path'])
            except (OSError,ValueError,KeyError,TypeError):admission_changes.append(ref.get('path'))
        if admission.get('factory_function_sha256')!=hashlib.sha256(
                inspect.getsource(assess_canonical_particle_admission).encode()).hexdigest():
            admission_changes.append('DIAGNOSTIC_FUNCTION::assess_canonical_particle_admission')
        result['canonical_admission']=dict(admission,current_credit_allowed=not changed and not admission_changes,
            replay_state='CURRENT_ADMISSION_INPUTS_MATCH' if not changed and not admission_changes else 'STALE_ADMISSION_ONLY',
            changed_inputs=admission_changes)
    return result


def acquire_particle_module_candidates(report, directory):
    """Prepare all supplied independent missing module IR once, not tune VFX.

    Only exact retained source candidates are read. Missing original bytes and
    unsupported selections remain visible; no UE5.0 substitution or execution.
    """
    from ueassettool.module_graph import compile_module_source, _atomic_json
    candidates={};rows=[];ambiguous=set()
    verified_references={r['identity']:r for r in report.get('current_source_gitdeps_acquisition',{}).get('rows',[])
        if r.get('status') in ('ACQUIRED_VERIFIED_ORIGINAL_REFERENCE','REUSED_VERIFIED_ORIGINAL_REFERENCE')}
    for system in report.get('current_particle_stage_preflight',{}).get('rows',[]):
        for row in system.get('unresolved_source_graph_candidates',[]):
            key=row['identity']+'|'+row['selected_version']
            paths=tuple(row['available_source_paths'])
            if not paths and row['identity'] in verified_references:
                reference=verified_references[row['identity']]
                raw=Path(reference['path']).read_bytes()
                if hashlib.sha1(raw).hexdigest()!=reference['sha1']:
                    raise ValueError('PARTICLE_ORIGINAL_REFERENCE_CHANGED')
                paths=(reference['path'],)
            if key in candidates and candidates[key]!=paths:ambiguous.add(key)
            candidates[key]=paths
    for key,paths in sorted(candidates.items()):
        identity,version=key.rsplit('|',1)
        receipt=dict(identity=identity,requested_version=version,runtime_admitted=False)
        try:
            if key in ambiguous:raise ValueError('PARTICLE_MODULE_SOURCE_CANDIDATE_COLLISION')
            if len(paths)!=1:raise ValueError('PARTICLE_MODULE_SOURCE_NOT_UNIQUE_OR_ABSENT')
            path=Path(paths[0]);relative=identity.split('.',1)[0][len('/Niagara/'):]+'.uasset'
            if not identity.startswith('/Niagara/') or not str(path).endswith('/'+relative):
                raise ValueError('PARTICLE_MODULE_MOUNT_IDENTITY_INVALID')
            if path.stat().st_size>8*1024*1024:raise ValueError('PARTICLE_MODULE_SOURCE_BUDGET')
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            destination=Path(directory)/('selected_'+hashlib.sha256(key.encode()).hexdigest()[:24]+'.json')
            if destination.exists():
                graph=json.loads(destination.read_bytes())
                if graph.get('source_identity')!=identity or graph.get('source_sha256')!=digest:
                    raise ValueError('PARTICLE_MODULE_RETAINED_IDENTITY_CHANGED')
                if version!='None' and graph.get('selected_version')!=version:
                    raise ValueError('PARTICLE_MODULE_RETAINED_VERSION_CHANGED')
                status='REUSED_SOURCE_MODULE_IR'
            else:
                graph=compile_module_source(path,identity,None if version=='None' else version,digest)
                graph['source_enum_root']=str(Path(str(path)[:-len(relative)])/'Enums')
                _atomic_json(destination,graph);status='PREPARED_SOURCE_MODULE_IR'
            receipt.update(status=status,path=str(destination),source_sha256=digest,
                selected_version=graph.get('selected_version'),version_mode=graph.get('version_mode'))
        except (OSError,ValueError,TypeError,KeyError,MemoryError) as error:
            receipt.update(status='UNASSESSED_SOURCE_MODULE',diagnostic=dict(OWNER=key,
                REASON_CODE='PARTICLE_MODULE_IR_PREPARATION_REJECT',INPUT_STATE=list(paths),
                EXPECTED='One exact original module/version with verified structural IR',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_DEPENDENCY_OPEN_CONTINUE_ALL_INDEPENDENT_MODULES'))
        rows.append(receipt)
    return dict(rows=rows,runtime_credit=False,policy='First-time source module IR preparation only; no behavior or implementation acceptance')


def join_retained_enum_references(shared_motion, destination):
    """Reuse the small existing UE5.1 enum reference set, without ordinal guesses."""
    motion=json.loads(Path(shared_motion).read_bytes())
    if motion['source_engine']!='5.1.1-23901901 ++UE5+Release-5.1':raise ValueError('ENUM_REFERENCE_SOURCE_VERSION')
    roots={Path(g['source_enum_root']) for g in motion.get('source_module_graphs',{}).values() if g.get('source_enum_root')}
    refs=[]
    for root in sorted(roots):
        for source in sorted(root.rglob('*.uasset')):
            if source.stat().st_size>128*1024:raise ValueError('ENUM_REFERENCE_BUDGET')
            target=Path(destination)/'Enums'/source.relative_to(root)
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            if target.exists():
                if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:raise ValueError('ENUM_REFERENCE_CONFLICT_PRESERVED')
            else:
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
            refs.append(dict(source=str(source),path=str(target),sha256=digest,
                scope='Existing exact source enum reference,not runtime/ordinal parity'))
    return dict(rows=refs,runtime_credit=False)


def inspect_source_gitdeps(report, revision, selected_references=()):
    """Read pinned official binary dependency metadata, not an Editor install.

    No pack download or source mutation. Exact path matching avoids confusing
    a material function/template with a Niagara module of the same basename.
    """
    if not re.fullmatch('[0-9a-f]{40}',revision):raise ValueError('SOURCE_GITDEPS_REVISION_REQUIRED')
    # Retain already acquired source dependencies when the frontier advances.
    # Looking up a newly discovered nested function must not erase provenance
    # for the earlier modules from this same parent report.
    wanted={r['path']:r['identity'] for r in report.get('current_source_gitdeps_locations',{}).get('rows',[])
        if isinstance(r,dict) and isinstance(r.get('path'),str)
        and r['path'].startswith('Engine/Plugins/FX/Niagara/Content/')
        and isinstance(r.get('identity'),str) and r['identity'].startswith('/Niagara/')}
    for identity in selected_references:
        if not isinstance(identity,str) or not re.fullmatch(r'/Engine/[A-Za-z0-9_/-]+\.[A-Za-z0-9_-]+',identity) or '..' in identity:
            raise ValueError('SOURCE_ENGINE_REFERENCE_IDENTITY_REQUIRED')
        package=identity.split('.',1)[0]
        wanted['Engine/Content/'+package[len('/Engine/'):]+'.uasset']=identity
    cached_root=report.get('diagnostic_inputs',{}).get('paths',{}).get('builtin_source_root')
    if cached_root:
        root=Path(cached_root).resolve()
        for system in report.get('current_particle_stage_preflight',{}).get('rows',[]):
            for ref in system.get('current_lowering_input_identities',[]):
                path=Path(ref['path']).resolve()
                if root not in path.parents or path.suffix!='.uasset':continue
                relative=path.relative_to(root).as_posix()
                if relative.startswith('Enums/'):continue
                package='/Niagara/'+relative[:-len('.uasset')]
                wanted['Engine/Plugins/FX/Niagara/Content/'+relative]=package+'.'+package.rsplit('/',1)[-1]
    for system in report.get('current_particle_stage_preflight',{}).get('rows',[]):
        for item in system.get('unresolved_source_graph_candidates',[]):
            identity=item['identity']
            if identity.startswith('/Niagara/'):
                path='Engine/Plugins/FX/Niagara/Content/'+identity.split('.',1)[0][len('/Niagara/'):]+'.uasset'
                wanted[path]=identity
    command=['gh','api','repos/EpicGames/UnrealEngine/contents/Engine/Build/Commit.gitdeps.xml?ref='+revision,
        '-H','Accept: application/vnd.github.raw+json']
    files={};blobs={};packs={};blob_hashes=set();pack_hashes=set()
    process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for event,element in ET.iterparse(process.stdout,events=('end',)):
            tag=element.tag.rsplit('}',1)[-1];a=dict(element.attrib)
            if tag=='File' and a.get('Name') in wanted:
                if a['Name'] in files:raise ValueError('SOURCE_GITDEPS_DUPLICATE_FILE')
                files[a['Name']]=a;blob_hashes.add(a['Hash'])
            elif tag=='Blob' and a.get('Hash') in blob_hashes:
                blobs[a['Hash']]=a;pack_hashes.add(a['PackHash'])
            elif tag=='Pack' and a.get('Hash') in pack_hashes:packs[a['Hash']]=a
            element.clear()
        stderr=process.stderr.read(1000).decode(errors='replace');code=process.wait(timeout=10)
        if code:raise ValueError('SOURCE_GITDEPS_GH_EXIT_'+str(code)+':'+stderr)
    finally:
        if process.poll() is None:process.kill();process.wait()
    rows=[]
    for path,identity in sorted(wanted.items()):
        file=files.get(path);blob=blobs.get(file['Hash']) if file else None
        pack=packs.get(blob['PackHash']) if blob else None
        rows.append(dict(identity=identity,path=path,file=file,blob=blob,pack=pack,
            status='OFFICIAL_BINARY_LOCATION_FOUND_NOT_ACQUIRED' if pack else 'SOURCE_GITDEPS_LOCATION_UNASSESSED',
            runtime_credit=False,exact_editor_graph_parity_verified=False))
    return dict(schema='solum.source-gitdeps-location/v1',source_revision=revision,
        source_tag='REVISION_PINNED_NO_BRANCH_FALLBACK',rows=rows,unique_packs=len(packs),
        compressed_pack_bytes=sum(int(p['CompressedSize']) for p in packs.values()),
        scope='Pinned official dependency locations only; verify bytes/selected versions/Editor provenance before use')


def acquire_source_gitdeps(report, directory, prefix='Engine/Plugins/FX/Niagara/Content/'):
    """Acquire only selected original binary references, no Editor installation.

    Updated pack transport is allowed ONLY for identical original file SHA1.
    Files are reference inputs, not a license claim for runtime redistribution.
    Whole packages are temporary RAM buffers; only necessary verified blobs
    persist. Corrupt/existing conflicting sources are preserved, not replaced.
    """
    root=Path(directory)
    if prefix not in ('Engine/Plugins/FX/Niagara/Content/','Engine/Content/'):
        raise ValueError('SOURCE_REFERENCE_CONTENT_ROOT_REQUIRED')
    originals={r['path']:r for r in report['current_source_gitdeps_locations']['rows']}
    rows=[];groups={}
    for row in report.get('current_source_gitdeps_transport',{}).get('rows',[]):
        if not row.get('original_binary_identity_preserved'):continue
        if not row['path'].startswith(prefix):raise ValueError('SOURCE_BINARY_REFERENCE_PATH_SCOPE')
        original=originals.get(row['path'],{})
        if row.get('file',{}).get('Hash')!=original.get('file',{}).get('Hash'):
            raise ValueError('SOURCE_BINARY_REFERENCE_IDENTITY_CHANGED')
        groups.setdefault(row['pack']['Hash'],[]).append(row)
    for pack_hash,members in sorted(groups.items()):
        pack=members[0]['pack']
        try:
            if not re.fullmatch('[0-9a-f]{40}',pack_hash) or not re.fullmatch('UnrealEngine-[0-9]+',pack['RemotePath']):
                raise ValueError('SOURCE_PACK_TRANSPORT_IDENTITY_INVALID')
            size=int(pack['Size']);compressed_size=int(pack['CompressedSize'])
            if not 0<size<=8*1024*1024 or not 0<compressed_size<=4*1024*1024:
                raise ValueError('SOURCE_PACK_REFERENCE_BUDGET')
            missing=[]
            for row in members:
                destination=root/row['path'][len(prefix):]
                if root.resolve() not in destination.resolve().parents:raise ValueError('SOURCE_REFERENCE_CACHE_ESCAPE')
                if not destination.exists():missing.append(row);continue
                expected=originals[row['path']]['file']['Hash']
                length=int(row['blob']['Size'])
                if not 0<length<=size or destination.stat().st_size!=length:
                    raise ValueError('SOURCE_REFERENCE_CACHE_CONFLICT_PRESERVED')
                value=destination.read_bytes()
                if hashlib.sha1(value).hexdigest()!=expected:
                    raise ValueError('SOURCE_REFERENCE_CACHE_CONFLICT_PRESERVED')
                rows.append(dict(identity=row['identity'],path=str(destination),sha1=expected,
                    sha256=hashlib.sha256(value).hexdigest(),bytes=length,
                    status='REUSED_VERIFIED_ORIGINAL_REFERENCE',
                    source_revision=report['current_source_gitdeps_locations']['source_revision'],
                    transport_revision=report['current_source_gitdeps_transport']['source_revision'],runtime_credit=False))
            if not missing:continue
            url='https://cdn.unrealengine.com/dependencies/'+pack['RemotePath']+'/'+pack_hash
            with urllib.request.urlopen(url,timeout=20) as response:compressed=response.read(compressed_size+1)
            if len(compressed)!=compressed_size:raise ValueError('SOURCE_PACK_COMPRESSED_LENGTH_MISMATCH')
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:unpacked=stream.read(size+1)
            if len(unpacked)!=size:raise ValueError('SOURCE_PACK_DECOMPRESSED_LENGTH_MISMATCH')
            for row in missing:
                blob=row['blob'];start=int(blob['PackOffset']);length=int(blob['Size'])
                if start<0 or length<1 or start+length>size:raise ValueError('SOURCE_BLOB_RANGE_INVALID')
                value=unpacked[start:start+length]
                expected=originals[row['path']]['file']['Hash']
                if hashlib.sha1(value).hexdigest()!=expected:raise ValueError('SOURCE_ORIGINAL_BLOB_SHA1_MISMATCH')
                destination=root/row['path'][len(prefix):]
                if root.resolve() not in destination.resolve().parents:raise ValueError('SOURCE_REFERENCE_CACHE_ESCAPE')
                if destination.exists():
                    if hashlib.sha1(destination.read_bytes()).hexdigest()!=expected:
                        raise ValueError('SOURCE_REFERENCE_CACHE_CONFLICT_PRESERVED')
                    status='REUSED_VERIFIED_ORIGINAL_REFERENCE'
                else:
                    destination.parent.mkdir(parents=True,exist_ok=True)
                    with tempfile.NamedTemporaryFile('wb',dir=destination.parent,prefix='.source-builtin-',delete=False) as stream:
                        temporary=Path(stream.name);stream.write(value)
                    temporary.replace(destination);status='ACQUIRED_VERIFIED_ORIGINAL_REFERENCE'
                rows.append(dict(identity=row['identity'],path=str(destination),sha1=expected,
                    sha256=hashlib.sha256(value).hexdigest(),bytes=length,status=status,
                    source_revision=report['current_source_gitdeps_locations']['source_revision'],
                    transport_revision=report['current_source_gitdeps_transport']['source_revision'],runtime_credit=False))
        except (OSError,ValueError,KeyError,TypeError) as error:
            rows.append(dict(pack_hash=pack_hash,status='SOURCE_PACK_UNASSESSED',diagnostic=dict(
                OWNER=pack_hash,REASON_CODE='SOURCE_PACK_REFERENCE_ACQUISITION_FAILED',
                INPUT_STATE=[r['identity'] for r in members],EXPECTED='Only original hash-identical verified binary references',
                ACTUAL=str(error),ACTION_TAKEN='PRESERVE_WRITTEN_SOURCE_CONTINUE_OTHER_PACKS')))
    return dict(rows=rows,source_root=str(root),runtime_credit=False,
        policy='Reference inputs only; version/graph/semantic/runtime acceptance remains separate')


def assess_environment_frame_boundary(repo):
    """Pin the current environment's frame-input wiring, not any asset design.

    This narrow current-code shape detector fails unassessed on refactors.
    It does not claim absence of an API or reject separate explicit-context
    fixtures. Source frame methods intentionally reject missing authority.
    """
    names={
        'environment':'apps/engine/src/main/java/com/solum/engine/environment/p63/SolumFilamentEnvironmentAdapter.java',
        'runtime':'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java',
        'context':'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxFrameContext.java'}
    texts={};refs=[];diagnostics=[]
    try:
        for role,name in names.items():
            path=repo/name
            if path.stat().st_size>2*1024*1024:raise ValueError('FRAME_OWNER_SOURCE_BUDGET')
            raw=path.read_bytes();texts[role]=re.sub(r'\s+',' ',raw.decode())
            refs.append(dict(role=role,path=name,sha256=hashlib.sha256(raw).hexdigest()))
        env=texts['environment'];runtime=texts['runtime'];context=texts['context']
        legacy_call=('vfxRuntime.beginFrame( state.frameRevision, dt, runtimeActive || heroEnabled, '
            'vfxSceneQuery, vfxCameraPositionScratch[0], vfxCameraPositionScratch[1], vfxCameraPositionScratch[2], '
            'vfxCameraForwardScratch[0], vfxCameraForwardScratch[1], vfxCameraForwardScratch[2], '
            'state.fog.color[0], state.fog.color[1], state.fog.color[2])')
        known=(legacy_call in env and 'public void beginFrame(SolumVfxFrameContext context)' in runtime
            and 'frameContext = context;' in runtime and 'ambientFogB, null);' in context
            and 'this.worldValues = worldValues;' in context and 'worldValues==null?Float.NaN:' in context)
        if not known:raise ValueError('CURRENT_FRAME_WIRING_SHAPE_CHANGED_REVIEW_REQUIRED')
        diagnostics.append(dict(OWNER=names['environment']+'::updateVfxRuntime',
            REASON_CODE='CURRENT_ENVIRONMENT_SOURCE_WORLD_RESOLVER_UNBOUND',
            INPUT_STATE='Legacy environment beginFrame overload; implicit FrameContext resolver=null',
            EXPECTED='Authoritative game/real clocks and per-component source tick-policy delta when imported consumers need them',
            ACTUAL='Current environment path supplies view/fog/render delta but not worldValues resolver',
            ACTION_TAKEN='KEEP_ENVIRONMENT_SOURCE_CONSUMERS_UNADMITTED;EXPLICIT_CONTEXT_FIXTURES_UNCHANGED;REVIEW_COMMON_PRODUCER_WIRING'))
        state='CONFIRMED_ENVIRONMENT_CONNECTION_GAP_NOT_MISSING_RUNTIME_API'
    except (OSError,ValueError,UnicodeError) as error:
        state='UNASSESSED_CURRENT_ENVIRONMENT_FRAME_WIRING'
        diagnostics.append(dict(OWNER='Environment -> VFX frame input boundary',
            REASON_CODE='CURRENT_FRAME_WIRING_UNASSESSED',INPUT_STATE=list(names.values()),
            EXPECTED='Pinned current overload/delegation shape',ACTUAL=str(error),
            ACTION_TAKEN='NO_CONNECTION_CREDIT_CONTINUE_INDEPENDENT_FAMILIES'))
    return dict(schema='solum.environment-source-frame-boundary/v1',state=state,
        current_code_refs=refs,independent_diagnostics=diagnostics,
        scope='Existing environment entry only;NOT all possible explicit context callers or Ultimate fixture execution',
        runtime_context_api_missing=False if state.startswith('CONFIRMED_') else None,
        selected_parent_gap_certified=False,
        fixed_parent_membership_unchanged=True)


def print_implementation_summary(summary):
    c=summary['counts']
    print('ULTIMATE — СРЕЗ РЕАЛИЗАЦИИ ПО ИЗВЕСТНОМУ ОБЪЁМУ')
    print('Обязательных крупных блоков: '+str(summary['total_blocks']))
    print('Полностью подтверждено: {IMPLEMENTED}; частично: {PARTIAL}; не реализовано: {NOT_IMPLEMENTED}; не проверено: {UNASSESSED}'.format(**c))
    for row in summary['blocks']:
        print(row['id']+' | '+row['status']+' | '+row['title_ru'])
    print('Отдельные требования: '+json.dumps(summary['requirement_counts'],ensure_ascii=False))
    print('Это консервативный срез подключения Ultimate,не процент написанного движка;непроверенные ветви сохранены.')


DIAGNOSTIC_PATH_INPUTS=('parent','output','matrix','coverage','owner_routes','owner_source_audit',
    'semantic_audit','source_cache','source_export_archive','renderer_inputs','component_defaults',
    'component_identities','component_material_root','native_curve_bindings','source_caller_cache','builtin_source_root')
DIAGNOSTIC_LIST_INPUTS=('bindings','controller_receipts','prepared_programs')
DIAGNOSTIC_BOOL_INPUTS=('current_owner_inventory','saved_system_resources','reuse_reviewed_prerequisites')


def diagnostic_inputs(args):
    """Typed replay data in the SAME report. No effect-name rule or shell recipe."""
    paths={name:str(getattr(args,name)) if getattr(args,name) is not None else None
           for name in DIAGNOSTIC_PATH_INPUTS}
    lists={name:[str(p) for p in getattr(args,name)] if getattr(args,name) is not None else None
           for name in DIAGNOSTIC_LIST_INPUTS}
    flags={name:bool(getattr(args,name)) for name in DIAGNOSTIC_BOOL_INPUTS}
    return dict(schema='solum.parent-diagnostic-inputs/v1',paths=paths,lists=lists,flags=flags,
        repeat_policy='Replay same bounded pipeline;validate current hashes;reuse old scoped proof;never execute shell commands or admit unknown source')


def apply_resume_inputs(args, path):
    """Resume any configured parent with one command, not an Ultimate-only path.

    Explicit arguments take precedence; current-controller-preflight remains an
    explicit request and is NEVER silently restored from an earlier long run.
    """
    if path.stat().st_size>16*1024*1024:raise ValueError('RESUME_REPORT_BUDGET')
    document=json.loads(path.read_bytes());profile=document.get('diagnostic_inputs')
    if not isinstance(profile,dict) or profile.get('schema')!='solum.parent-diagnostic-inputs/v1':
        raise ValueError('RESUME_INPUT_PROFILE_MISSING_OR_UNSUPPORTED')
    for category,names in (('paths',DIAGNOSTIC_PATH_INPUTS),('lists',DIAGNOSTIC_LIST_INPUTS),
                           ('flags',DIAGNOSTIC_BOOL_INPUTS)):
        values=profile.get(category)
        if not isinstance(values,dict) or set(values)-set(names):
            raise ValueError('RESUME_INPUT_FIELDS_INVALID:'+category)
        for name,value in values.items():
            if category=='flags':
                if type(value) is not bool:raise ValueError('RESUME_FLAG_INVALID:'+name)
                if value:setattr(args,name,True)
            elif category=='paths':
                if value is not None and (not isinstance(value,str) or not value):
                    raise ValueError('RESUME_PATH_INVALID:'+name)
                if name!='output' and getattr(args,name) is None and value is not None:
                    setattr(args,name,Path(value))
            else:
                if value is not None and (not isinstance(value,list) or len(value)>64 or
                        any(not isinstance(v,str) or not v for v in value)):
                    raise ValueError('RESUME_PATH_LIST_INVALID:'+name)
                if getattr(args,name) is None and value is not None:setattr(args,name,[Path(v) for v in value])
    # Continue the canonical report rather than a possibly stale stored output alias.
    if args.output is None:args.output=path


def load_previous_report(path, budget=16*1024*1024):
    """Never erase the only completion ledger on a damaged/oversized replay.

    Failure is explicit and leaves the original bytes untouched. A missing
    report is a first run, not a damaged baseline. No automatic new baseline.
    """
    if not path.exists():return {}
    if not path.is_file():raise ValueError('PREVIOUS_REPORT_NOT_REGULAR_FILE')
    if path.stat().st_size>budget:raise ValueError('PREVIOUS_REPORT_BUDGET_PRESERVE_BASELINE')
    document=json.loads(path.read_bytes())
    if not isinstance(document,dict):raise ValueError('PREVIOUS_REPORT_SCHEMA_INVALID_PRESERVE_BASELINE')
    return document


def inspect_json_inputs(paths, budget=16*1024*1024):
    """Check every independent inventory input once, with causal receipts.

    Parsing failures do not manufacture an empty source inventory. Callers
    must preserve the previous baseline instead of publishing a smaller one.
    This is inventory validation, not execution admission or asset semantics.
    """
    documents={};provenance=[];diagnostics=[];cache={}
    for role,path in paths.items():
        if path is None:continue
        path=Path(path);key=str(path)
        if key not in cache:
            try:
                if path.stat().st_size>budget:raise ValueError('JSON_INPUT_BYTE_BUDGET')
                raw=path.read_bytes();document=json.loads(raw)
                if not isinstance(document,dict):raise ValueError('JSON_INPUT_OBJECT_REQUIRED')
                cache[key]=(document,hashlib.sha256(raw).hexdigest(),None)
            except (OSError,ValueError,TypeError) as error:
                cache[key]=(None,None,str(error))
        document,digest,error=cache[key]
        if error is not None:
            diagnostics.append(dict(OWNER=role,REASON_CODE='INVENTORY_INPUT_UNAVAILABLE',
                INPUT_STATE=key,EXPECTED='Bounded valid JSON object with original input identity',
                ACTUAL=error,ACTION_TAKEN='NO_BASELINE_REPLACEMENT_CONTINUE_INDEPENDENT_INPUTS'))
        else:
            documents[role]=document;provenance.append(dict(path=key,sha256=digest))
    return documents,provenance,diagnostics


def reconcile_saved_effect_delivery(catalog, matrix, summaries, previous=None):
    """Join the retained finite delivery set without inventing runtime credit.

    Hash joins handle old None.* package names without asset-name heuristics.
    Source-selected renderer consumers only; authored siblings are retained
    separately. Shared calls preserve versions and unknown selection boundaries.
    This is an index into existing evidence, not a second capability registry.
    """
    if (previous or {}).get('ready_effects',0):
        raise ValueError('DELIVERY_ACCEPTED_REVIEWS_REQUIRE_REVALIDATION_NOT_RESET')
    effects=catalog.get('niagara_systems',[]);rows=matrix.get('rows',[])
    by_hash={};diagnostics=[];result=[];calls={};renderer_consumers={}
    prior={r['id']:r for r in (previous or {}).get('effects',[])}
    def issue(owner,reason,actual):
        diagnostics.append(dict(OWNER=owner,REASON_CODE=reason,INPUT_STATE='RETAINED_ALL_EFFECTS',
            EXPECTED='Unique hash/version-matched selected source chain',ACTUAL=actual,
            ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_INDEPENDENT_EFFECTS'))
    for row in rows:by_hash.setdefault(row.get('source_sha256'),[]).append(row)
    seen=set()
    for effect in effects:
        sha=effect.get('source_sha256');identity=effect.get('object');pack=effect.get('pack')
        stable='EFFECT::'+str(pack)+'::'+str(sha)
        if stable in seen:
            issue(identity,'DELIVERY_SOURCE_ID_DUPLICATE',stable);continue
        seen.add(stable)
        current=dict(id=stable,pack=pack,catalog_identity=identity,source_sha256=sha,
            source_path=effect.get('source_path'),source_engine=effect.get('engine'),
            inventory='UNASSESSED',selected_renderer_ids=[],authored_only_renderer_ids=[],
            selected_call_refs=[],required_gates=['SOURCE_BEHAVIOR_AND_OWNER_CONTEXT',
                'AUTONOMOUS_SIMULATION_AND_LIFECYCLE','CURRENT_RESOURCE_AND_RENDERER_BINDINGS',
                'PHYSICAL_EXECUTION_AND_RESTORE','UE_NUMERICAL_AND_TEMPORAL_PARITY','SCENE_IMAGE_PARITY'],
            gate_evidence_refs=prior.get(stable,{}).get('gate_evidence_refs',{}),
            ready=False,closure_review='NOT_CERTIFIED_BY_INVENTORY')
        matches=by_hash.get(sha,[])
        if len(matches)!=1:
            issue(identity,'DELIVERY_MATRIX_HASH_JOIN_NOT_UNIQUE',len(matches));result.append(current);continue
        row=matches[0];current['effect']=row['effect'];current['summary_ref']=row.get('source_summary')
        summary=summaries.get(row.get('source_summary'))
        if not summary or summary.get('source',{}).get('sha256')!=sha or summary['source'].get('engine')!=effect.get('engine'):
            issue(identity,'DELIVERY_SOURCE_SUMMARY_IDENTITY_MISMATCH',row.get('source_summary'))
            result.append(current);continue
        active={owner['emitter'] for owner in row.get('owners',[])}
        selected=[r for r in summary.get('renderers',[]) if r.get('object','').rsplit('.',1)[0] in active]
        current['authored_only_renderer_ids']=[r['object'] for r in summary.get('renderers',[]) if r not in selected]
        current['selected_renderer_ids']=[r['object'] for r in selected]
        if len(active)!=row.get('active_emitters') or len(selected)!=row.get('active_renderers'):
            issue(identity,'DELIVERY_SELECTED_CONSUMER_COUNT_MISMATCH',dict(emitters=len(active),renderers=len(selected)))
        else:current['inventory']='RETAINED_SOURCE_IDENTITIES_JOINED_NOT_SEMANTIC_CLOSURE'
        for index,call in enumerate(row.get('calls',[])):
            # An unresolved version is not merged with a selected version or
            # an unknown branch from another asset. Grouping != equivalence.
            key=(call.get('function'),call.get('version'),call.get('stage'))
            if not call.get('version'):key+= (stable,call.get('emitter'),index)
            group='CALL::'+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24]
            calls.setdefault(group,dict(id=group,function=call.get('function'),version=call.get('version'),
                stage=call.get('stage'),selection='SELECTED_VERSION_REFERENCE' if call.get('version') else 'UNASSESSED_VERSION',
                semantic_equivalence_claim=False,consumers=[]))['consumers'].append(
                    dict(effect_id=stable,emitter=call.get('emitter'),matrix_call_index=index))
            current['selected_call_refs'].append(group)
        for renderer in selected:
            renderer_consumers.setdefault(renderer['class'],[]).append(dict(effect_id=stable,
                renderer=renderer['object'],sort_mode=renderer.get('sort_mode'),
                serialized_properties=renderer.get('serialized_property_names',[]),
                source_summary=row['source_summary'],current_execution='UNASSESSED'))
        result.append(current)
    source_set=sorted((r['id'],r['source_engine']) for r in result)
    digest=hashlib.sha256(json.dumps(source_set).encode()).hexdigest()
    old=(previous or {}).get('baseline_digest')
    if old and old!=digest:
        raise ValueError('DELIVERY_BASELINE_CHANGED_REQUIRES_EXPLICIT_REVISION')
    return dict(schema='solum.saved-effect-delivery/v1',baseline_digest=digest,effects=result,
        source_inventory_total=len(effects),joined_source_inventory=sum(r['inventory'].startswith('RETAINED_') for r in result),
        ready_effects=0,ready_effect_percent=0.0,implementation_percent=None,
        scope_complete=False,semantic_call_index=list(calls.values()),renderer_consumer_index=renderer_consumers,
        independent_diagnostics=diagnostics,
        meaning='0 ready is end-to-end acceptance, NOT 0 implemented engine code; inventory is not semantic/runtime/parity proof.',
        next_action='Reuse source/evidence and close shared current renderer policy/space/material consumers; no new export.')


def update_saved_effect_delivery(registry_path,catalog_path,matrix_path,refresh_summary_projection=False):
    """Explicit scoped update of the existing registry, preserving other axes."""
    catalog=json.loads(catalog_path.read_bytes());matrix=json.loads(matrix_path.read_bytes());summaries={}
    inputs=[catalog_path,matrix_path];input_diagnostics=[];invalid_sources=set();projection_revisions=[]
    def input_issue(path,reason,actual):
        input_diagnostics.append(dict(OWNER=str(path),REASON_CODE=reason,INPUT_STATE='SAVED_SOURCE_INPUT',
            EXPECTED='Existing source bytes match retained SHA256',ACTUAL=str(actual),
            ACTION_TAKEN='KEEP_CHAIN_UNASSESSED_CONTINUE_INDEPENDENT_SIBLINGS'))
    for effect in catalog.get('niagara_systems',[]):
        path=Path(effect['source_path'])
        try:
            actual=hashlib.sha256(path.read_bytes()).hexdigest()
            if actual!=effect['source_sha256']:
                invalid_sources.add(effect['source_sha256']);input_issue(path,'DELIVERY_ORIGINAL_SOURCE_SHA_CHANGED',actual)
            inputs.append(path)
        except OSError as error:
            invalid_sources.add(effect['source_sha256']);input_issue(path,'DELIVERY_ORIGINAL_SOURCE_UNAVAILABLE',error)
    for row in matrix.get('rows',[]):
        path=Path(row['source_summary'])
        try:
            raw=path.read_bytes();actual=hashlib.sha256(raw).hexdigest();inputs.append(path)
            if actual!=row.get('source_summary_sha256'):
                if not refresh_summary_projection:
                    input_issue(path,'DELIVERY_SAVED_SUMMARY_SHA_CHANGED',actual);continue
                summary=json.loads(raw)
                candidates=[e for e in catalog['niagara_systems'] if e['source_sha256']==row['source_sha256']]
                if len(candidates)!=1 or summary.get('source',{}).get('sha256')!=row['source_sha256'] or row['source_sha256'] in invalid_sources:
                    input_issue(path,'DELIVERY_REFRESH_ORIGINAL_IDENTITY_UNPROVEN',actual);continue
                # Reproject retained summary with the EXISTING matrix owner.
                # Preserve old matrix/hash; revision records the changed view.
                # No uasset decode, Editor, compiled-semantics/runtime credit.
                from ueassettool.effect_matrix import _active_row
                before={k:row.get(k) for k in ('active_emitters','active_renderers','active_calls','source_summary_sha256')}
                refreshed=_active_row(candidates[0],summary)
                refreshed['effect']=row['effect']
                refreshed.update(source_summary=str(path),source_summary_sha256=actual)
                projection_revisions.append(dict(effect=row['effect'],source_sha256=row['source_sha256'],
                    prior=before,current={k:refreshed.get(k) for k in before},
                    meaning='Saved summary projection only;old evidence not silently revalidated'))
                row.clear();row.update(refreshed)
            if row['source_sha256'] not in invalid_sources:summaries[str(path)]=json.loads(raw)
        except (OSError,ValueError) as error:input_issue(path,'DELIVERY_SAVED_SUMMARY_UNAVAILABLE',error)
    original=registry_path.read_bytes();registry=json.loads(original)
    delivery=reconcile_saved_effect_delivery(catalog,matrix,summaries,registry.get('saved_effect_delivery'))
    delivery['independent_diagnostics'].extend(input_diagnostics)
    delivery['summary_projection_revisions']=projection_revisions
    delivery['provenance']=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in inputs]
    registry['saved_effect_delivery']=delivery
    registry['current_authority']['saved_effect_delivery_pointer']='/saved_effect_delivery'
    registry['active_workflow']['current_user_priority']='ULTIMATE_AND_REMAINING49_SHARED_CAPABILITY_COMPLETION'
    # A concurrent writer must not be overwritten by this offline index join.
    if registry_path.read_bytes()!=original:raise ValueError('DELIVERY_REGISTRY_CONCURRENT_CHANGE')
    temporary=registry_path.with_suffix('.json.delivery.tmp')
    temporary.write_text(json.dumps(registry,ensure_ascii=False,indent=2)+'\n')
    temporary.replace(registry_path)
    print(json.dumps(dict(source_inventory_total=delivery['source_inventory_total'],
        joined_source_inventory=delivery['joined_source_inventory'],ready_effects=delivery['ready_effects'],
        implementation_percent=None,diagnostics=len(delivery['independent_diagnostics']),
        registry=str(registry_path),pointer='/saved_effect_delivery'),ensure_ascii=False))
    return 0 if not delivery['independent_diagnostics'] else 2


def record_renderer_policy_proof(registry_path,proof_path,restage_path):
    """Retain independently audited physical mechanics, never ready-VFX credit.

    Existing registry is the sole writer target. Source/code identities are
    checked before attaching a finite recorded fixture to global consumers.
    """
    registry_path=Path(registry_path);proof=Path(proof_path);restage_path=Path(restage_path)
    audit_path=proof/'owner_command_audit.json';receipt_path=proof/'recorded_render_receipt.json'
    identity_path=proof/'proof_source.sha256';command_path=proof/'proof_command.txt'
    audit=json.loads(audit_path.read_bytes());receipt=json.loads(receipt_path.read_bytes())
    restage=json.loads(restage_path.read_bytes());command=command_path.read_text()
    if audit.get('status')!='PASS' or audit.get('failures') or audit.get('source_or_duplicate_commands')!=0:
        raise ValueError('RENDERER_POLICY_INDEPENDENT_COMMAND_AUDIT_REQUIRED')
    if (receipt.get('mode')!='RECORDED_SOURCE_RENDER' or receipt.get('restore_matches_source') is not True
            or receipt.get('restore_changed_pixels')!=0 or receipt.get('native_admission_trace_requested') is not True
            or receipt.get('native_material_trace_requested') is not True or not audit.get('native_material_readback')):
        raise ValueError('RENDERER_POLICY_EXECUTION_AND_RESTORE_RECEIPTS_REQUIRED')
    if restage.get('status')!='STAGED_NOT_PHYSICALLY_PROVEN' or restage.get('failures'):
        raise ValueError('RENDERER_POLICY_RESTAGE_SOURCE_REQUIRED')
    layers=sum(row['layers'] for row in audit['instances'])
    if (receipt['owner_instances']!=len(audit['instances']) or restage['components']!=len(audit['instances'])
            or restage['examined']!=layers or audit['checked_layer_frames']!=layers*receipt['rendered_frames']
            or audit['nonempty_commands']!=audit['expected_nonempty_commands']):
        raise ValueError('RENDERER_POLICY_PROOF_SCOPE_MISMATCH')
    repo=Path(__file__).resolve().parents[2];identities={}
    for line in identity_path.read_text().splitlines():
        sha,name=line.split(maxsplit=1);path=Path(name.strip())
        if not path.is_absolute():path=repo/path
        identities[str(path)]=sha
    required=[repo/'apps/engine/src/main/java/com/solum/engine/vfx'/name for name in
        ('SolumVfxSourceRendererOrder.java','SolumFilamentHeroVfxPresenter.java','SolumVfxBirthProgram.java',
         'SolumVfxIndexedMeshBatch.java','SolumVfxMeshFacing.java','SolumVfxHeroResources.java','SolumFilamentVfxBackend.java')]
    required.append(repo/'tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java')
    required.append(repo/'tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java')
    required.append(repo/'tools/device_reality_lab/stage_recorded_vfx_materials.py')
    for path in required:
        if identities.get(str(path))!=hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError('RENDERER_POLICY_CODE_PROVENANCE_MISMATCH:'+str(path))
    native=next((line.split('=',1)[1] for line in command.splitlines() if line.startswith('NATIVE_LIBRARY=')),None)
    if not native or identities.get(str(Path(native)))!=hashlib.sha256(Path(native).read_bytes()).hexdigest():
        raise ValueError('RENDERER_POLICY_NATIVE_PROVENANCE_MISMATCH')
    for name,sha in restage['binding_sha256'].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=sha:
            raise ValueError('RENDERER_POLICY_STAGED_BINDING_CHANGED:'+name)
    evidence=dict(kind='RECORDED_RENDERER_MECHANICS_ONLY',status='PASS_SCOPED_NOT_NIAGARA_PARITY',
        checked_layer_frames=audit['checked_layer_frames'],nonempty_commands=audit['nonempty_commands'],
        source_or_duplicate_commands=0,restore_changed_pixels=0,instances=len(audit['instances']),layers=layers,
        code_identities={str(p):identities[str(p)] for p in required},native_sha256=identities[str(Path(native))],
        provenance={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (audit_path,receipt_path,identity_path,command_path,restage_path)},
        source_join_sha256=restage['source_join_sha256'],
        implementation_scope='Source typed sort/visibility policy and signed renderer order through existing presenter',
        source_cpu_sort_key_contract='HOST_TESTED',source_gpu_sort_precision='UNVERIFIED',
        equal_key_order='SOURCE_STABILITY_UNSPECIFIED',geometry_and_material_shape_parity='UNVERIFIED',
        autonomous_simulation=False,visual_parity=False,ready_effect_credit=0,
        source_selected_frames=receipt.get('source_selected_frames'),
        view_exposure=receipt.get('camera_exposure',dict(policy='UNKNOWN')),
        next_action='Trace source intrinsic mesh/TRS/emitted geometry/material WPO across shared consumers;no visual fitting')
    geometry_path=proof/'owner_geometry_audit.json'
    if geometry_path.exists():
        geometry=json.loads(geometry_path.read_bytes())
        if (geometry.get('status')!='PASS' or geometry.get('failures') or geometry.get('unassessed')
                or not geometry.get('checked_particles') or geometry.get('checked_particles')!=geometry.get('expected_particles')
                or geometry.get('receipts')!=geometry.get('expected_particles')
                or geometry.get('max_error_m',float('inf'))>geometry.get('tolerance_m',0)
                or geometry.get('boundary')!='CPU_UPLOAD_PRE_WPO_PLUS_NATIVE_DRAW_ADMISSION'):
            raise ValueError('RENDERER_GEOMETRY_INDEPENDENT_AUDIT_REQUIRED')
        frames_line=next((line.split('=',1)[1] for line in command.splitlines() if line.startswith('GEOMETRY_TRACE_FRAMES=')),None)
        if not frames_line or sorted(set(map(int,frames_line.split(','))))!=geometry['source_frames']:
            raise ValueError('RENDERER_GEOMETRY_CAPTURE_SCOPE_MISMATCH')
        evidence['geometry_proof']=dict(status='PASS_PRE_WPO_UPLOAD_ONLY',
            checked_particles=geometry['checked_particles'],source_frames=geometry['source_frames'],
            max_error_m=geometry['max_error_m'],tolerance_m=geometry['tolerance_m'],
            provenance={str(geometry_path):hashlib.sha256(geometry_path.read_bytes()).hexdigest()},
            gpu_vertex_positions='UNAVAILABLE',world_position_offset_parity='NOT_TESTED',
            native_model_status=geometry.get('native_model_status','UNAVAILABLE'),checked_native_models=geometry.get('checked_native_models',0),
            implementation_scope='Actual indexed CPU upload samples and bounds match original UE datasets,meshes,TRS;native draw ranges admitted')
        evidence['geometry_proof']['material_attribute_audit']=geometry.get('material_attribute_audit',dict(requested=False))
        evidence['texture_decode_proof']=geometry.get('texture_decode_audit',dict(status='NOT_REQUESTED'))
        evidence['next_action']='Verify GPU attribute/texture fetch and source WPO/current-view/image parity;CPU geometry/model and scoped upload proof retained,not autonomous Niagara'
    original=registry_path.read_bytes();registry=json.loads(original)
    registry['saved_effect_delivery']['shared_renderer_policy_proof']=evidence
    registry['active_workflow']['last_completed']='All50 source inventory joined;shared renderer-policy recorded Mali command/restore gate PASS,no ready effect credit'
    registry['active_workflow']['next_exact_action']=evidence['next_action']
    registry['saved_effect_delivery']['next_action']=evidence['next_action']
    if registry_path.read_bytes()!=original:raise ValueError('DELIVERY_REGISTRY_CONCURRENT_CHANGE')
    temporary=registry_path.with_suffix('.json.renderer.tmp')
    temporary.write_text(json.dumps(registry,ensure_ascii=False,indent=2)+'\n');temporary.replace(registry_path)
    print(json.dumps({k:evidence[k] for k in ('status','checked_layer_frames','nonempty_commands','ready_effect_credit')}))
    return 0


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('--reconcile-delivery-set',type=Path,help='Reconcile retained all-effect source index into SAME registry;no extraction/build/GPU or readiness credit')
    parser.add_argument('--effect-catalog',type=Path)
    parser.add_argument('--record-renderer-policy-proof',type=Path,help='Attach independently audited finite Mali renderer mechanics to SAME delivery registry;no readiness credit')
    parser.add_argument('--delivery-registry',type=Path)
    parser.add_argument('--renderer-policy-restage',type=Path)
    parser.add_argument('--refresh-delivery-summary-projection',action='store_true',help='Explicitly reproject changed retained summaries after verifying original asset SHA;keep original matrix and evidence, no extraction')
    parser.add_argument('--verbose-summary',action='store_true',help='Also print historical prerequisite counters, never whole-VFX percentages')
    parser.add_argument('--ultimate',action='store_true',help='One-command retained Ultimate diagnostic, no build/GPU/export')
    parser.add_argument('--resume',type=Path,help='Replay the recorded inputs for ANY parent report;no asset-specific preset or fresh export')
    parser.add_argument('--renderer-inputs',type=Path,help='Existing shared source renderer/dataset reconciliation')
    parser.add_argument('--component-defaults',type=Path,help='Existing physical source component-default receipt')
    parser.add_argument('--component-identities',type=Path,help='Existing component proof SHA256 sidecar;no implicit full-build credit')
    parser.add_argument('--component-material-root',type=Path,help='Existing shared owner_materials package root')
    parser.add_argument('--native-curve-bindings',type=Path,help='Existing source DI lookup/receiver catalog; inspect all selected rows without current execution credit')
    parser.add_argument('--source-caller-cache',type=Path,help='Original source caller IR cache; normal replay only reuses existing entries')
    parser.add_argument('--acquire-source-callers',action='store_true',help='Explicitly acquire only absent original caller IR in bounded workers;no Editor/GPU')
    parser.add_argument('--current-particle-preflight',action='store_true',help='Bounded full Spawn/Update lowerer check from retained caller/module IR;no runtime or source re-export')
    parser.add_argument('--acquire-particle-modules',action='store_true',help='Explicit first-time local structural IR preparation for all retained missing module candidates;no Editor')
    parser.add_argument('--inspect-source-gitdeps',help='Read official binary locations at an explicit pinned Git revision;no packs downloaded')
    parser.add_argument('--inspect-source-transport',help='Inspect another official manifest ONLY for byte-identical transport of already pinned source files')
    parser.add_argument('--builtin-source-root',type=Path,help='Pinned original reference cache; never prefer it over existing original bytes')
    parser.add_argument('--acquire-source-gitdeps',action='store_true',help='Acquire only original hash-identical required references via official dependency transport;no Editor')
    parser.add_argument('--join-retained-enums',action='store_true',help='Reuse original bounded UE5.1 enum reference bytes in the acquired module reference cache')
    parser.add_argument('--current-controller-preflight',action='store_true',
                        help='Bounded current lowerer pass using saved source summaries/shared controller graphs, no extraction/runtime')
    parser.add_argument('--current-material-preflight',action='store_true',
                        help='Batch exact material parent/function closure from retained source assets;prepare missing contracts only,no Editor or shader binary build')
    parser.add_argument('--current-native-core-preflight',action='store_true',
                        help='One bounded selected original LUT/typed host operation batch;not current DI binding or native GPU proof')
    parser.add_argument('--current-particle-admission',action='store_true',
                        help='Reuse original prepared body cache and recheck current Java admission;no source lowering/export')
    parser.add_argument('--current-owner-control-core',action='store_true',
                        help='Reuse saved source routes/keys and check current ordered control core;no world/device binding credit')
    parser.add_argument('--current-particle-clock-core',action='store_true',
                        help='Review two exact selected clock core versions against byte-identical retained source;no full-stage/GPU credit')
    parser.add_argument('--current-curve-signature-core',action='store_true',
                        help='One batch of original scriptless curve nodes through existing typed bridge/current Java executor;no parent/GPU credit')
    parser.add_argument('--current-renderer-material-core',action='store_true',
                        help='Review shared bank/typed-stream subset for all joined particle renderer members;PARTIAL only,no complete-renderer/draw credit')
    parser.add_argument('--parent',type=Path)
    parser.add_argument('--bindings',type=Path,nargs='+')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--matrix',type=Path)
    parser.add_argument('--coverage',type=Path)
    parser.add_argument('--owner-routes',type=Path)
    parser.add_argument('--current-owner-inventory',action='store_true')
    parser.add_argument('--saved-system-resources',action='store_true')
    parser.add_argument('--owner-source-audit',type=Path)
    parser.add_argument('--controller-receipts',type=Path,nargs='+')
    parser.add_argument('--prepared-programs',type=Path,nargs='+')
    parser.add_argument('--semantic-audit',type=Path)
    parser.add_argument('--source-cache',type=Path)
    parser.add_argument('--source-export-archive',type=Path,help='Existing original Editor export for omitted script fields;no new export')
    parser.add_argument('--reuse-reviewed-prerequisites',action='store_true',
                        help='reuse accepted shared 17-step baseline; no full-effect credit')
    args=parser.parse_args()
    if args.record_renderer_policy_proof:
        if not args.delivery_registry or not args.renderer_policy_restage:parser.error('Renderer proof requires registry/restage receipt')
        return record_renderer_policy_proof(args.delivery_registry,args.record_renderer_policy_proof,args.renderer_policy_restage)
    if args.reconcile_delivery_set:
        if not args.effect_catalog or not args.matrix:parser.error('Delivery join requires --effect-catalog and --matrix')
        return update_saved_effect_delivery(args.reconcile_delivery_set,args.effect_catalog,args.matrix,args.refresh_delivery_summary_projection)
    if args.resume:
        if args.ultimate:parser.error('--resume and --ultimate are alternatives')
        try:apply_resume_inputs(args,args.resume)
        except (OSError,ValueError,TypeError,KeyError) as error:parser.error('RESUME_REJECTED: '+str(error))
    if args.ultimate:
        root=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated')
        state=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        base=root/'warrior/ultimate_chain_shield/import_pipeline'
        defaults=dict(parent=root/'warrior/owner_components/BP_BarBar_Skill_Ultimate.actor_plan.json',
            bindings=[base/'runtime_bindings.json'],output=base/'parent_closure.json',
            matrix=root/'three_pack_active_gap_matrix.json',coverage=root/'warrior/stage3_runtime_coverage.json',
            owner_routes=root/'warrior/owner_execution_routes.json',
            owner_source_audit=state/'stage2_owner_activation_completion_audit.json',
            source_cache=state/'stage2_export_cache',semantic_audit=root/'three_pack_semantic_gap_matrix.json',
            source_export_archive=root.parent/'editor_native_export_v1/run_repair_v1/ue_editor_all50_export.tar.gz',
            renderer_inputs=state/'SOLUM_VFX_RENDERER_CONSUMER_RECONCILIATION.json',
            component_defaults=root.parent/'proof/source_component_defaults_v1/truth.json',
            component_identities=root.parent/'proof/source_component_defaults_v1/identity.sha256',
            component_material_root=root/'warrior',
            native_curve_bindings=root/'warrior/source_native_curve_bindings.json',
            controller_receipts=[base/'source_controller_gpu_native_proof.json'],prepared_programs=[base/'programs.json'])
        for key,value in defaults.items():
            if getattr(args,key) is None:setattr(args,key,value)
        args.current_owner_inventory=True;args.saved_system_resources=True;args.reuse_reviewed_prerequisites=True
    if not args.parent or not args.bindings or not args.output:
        parser.error('Supply --ultimate OR --parent, --bindings and --output')
    if bool(args.matrix)!=bool(args.coverage):
        parser.error('--matrix and --coverage must be supplied together')
    if args.reuse_reviewed_prerequisites and not args.coverage:
        parser.error('--reuse-reviewed-prerequisites requires --coverage and --matrix')
    if args.owner_source_audit and not args.owner_routes:
        parser.error('--owner-source-audit requires --owner-routes')
    if args.source_cache and not args.owner_source_audit:
        parser.error('--source-cache requires --owner-source-audit and --owner-routes')
    if args.controller_receipts and not args.matrix:
        parser.error('--controller-receipts requires --matrix and --coverage')
    previous_report={};previous_error=None
    try:previous_report=load_previous_report(args.output)
    except (OSError,ValueError,TypeError) as error:
        previous_error=dict(OWNER=str(args.output),REASON_CODE='PREVIOUS_REPORT_NOT_REPLACED',
            INPUT_STATE='Saved completion baseline',EXPECTED='Valid bounded existing report',
            ACTUAL=str(error),ACTION_TAKEN='PRESERVE_ORIGINAL_BYTES_CONTINUE_INDEPENDENT_INPUT_DIAGNOSTICS')
    documents,provenance,inventory_errors=inspect_json_inputs(dict(
        parent=args.parent,owner_routes=args.owner_routes,owner_source_audit=args.owner_source_audit,
        matrix=args.matrix,coverage=args.coverage))
    bindings,binding_provenance,input_diagnostics=read_binding_inputs(args.bindings)
    provenance.extend(binding_provenance)
    if previous_error:
        materials=assess_prepared_material_programs(args.prepared_programs or [])
        print(json.dumps(dict(independent_diagnostics=[previous_error]+inventory_errors+input_diagnostics,
            prepared_material_diagnostics=materials.get('independent_diagnostics',[]),
            baseline_replaced=False,current_credit_allowed=False),ensure_ascii=False))
        return 2
    if inventory_errors:
        # No guessed partial source baseline. Preserve old completed work and
        # expose ALL invalid inventory inputs together with independent binding
        # and prepared-material failures, not just the first JSON traceback.
        preserved=previous_report or dict(schema='solum.vfx-parent-closure/v1')
        preserved['last_failed_input_batch']=dict(independent_diagnostics=inventory_errors+input_diagnostics,
            input_provenance=provenance,baseline_replaced=False,current_credit_allowed=False,
            prepared_materials=assess_prepared_material_programs(args.prepared_programs or []),
            bindings_checked=len(bindings),actual_implementation_percent=None,
            action='Restore exactly listed inputs;reuse unchanged sibling data and preserved completion ledger')
        from ueassettool.module_graph import _atomic_json
        _atomic_json(args.output,preserved)
        print(json.dumps(dict(independent_diagnostics=inventory_errors+input_diagnostics,
            baseline_replaced=False,current_credit_allowed=False,
            prepared_material_diagnostics=preserved['last_failed_input_batch']['prepared_materials'].get('independent_diagnostics',[])),
            ensure_ascii=False))
        return 2
    result=assess_parent(documents['parent'],bindings)
    result['input_assessment']=dict(independent_diagnostics=input_diagnostics,
        admission='NO_FULL_PARENT_ADMISSION' if input_diagnostics else 'INVENTORY_ONLY')
    result['independent_binding_findings']=assess_binding_findings(result,bindings)
    if args.prepared_programs:
        result['retained_material_programs']=assess_prepared_material_programs(args.prepared_programs)
    if args.owner_routes:
        result['owner_operation_assessment']=assess_owner_operations(result,documents['owner_routes'])
        if args.owner_source_audit:
            result['nested_owner_dependency_join']=assess_nested_owner_dependencies(
                result['owner_operation_assessment'],documents['owner_source_audit'])
            if args.source_cache:
                result['nested_source_cache']=assess_cached_nested_packages(
                    result['nested_owner_dependency_join'],args.source_cache)
    if args.matrix:
        result['retained_dependency_join']=assess_retained_dependencies(result,
            documents['matrix'],documents['coverage'])
        if args.semantic_audit:
            result['retained_semantic_audit']=assess_retained_semantic_audit(
                result['retained_dependency_join'],args.semantic_audit)
        if args.controller_receipts:
            result['retained_controller_receipts']=assess_controller_receipts(
                result['retained_dependency_join'],args.controller_receipts,provenance[0]['sha256'])
        if args.saved_system_resources:
            result['saved_system_resources']=assess_saved_system_resources(result['retained_dependency_join'])
        if args.current_owner_inventory:
            result['current_owner_inventory']=assess_current_owner_inventory(
                result['retained_dependency_join'],Path(__file__).resolve().parents[2])
        if args.reuse_reviewed_prerequisites:
            result['completion_worklist']=completion_worklist(documents['coverage'])
    result['renderer_reconciliation']=reconcile_retained_renderer_audit(result)
    if args.source_cache and result.get('retained_dependency_join'):
        result['retained_version_inputs']=assess_retained_version_inputs(result['retained_dependency_join'],args.source_cache,
            args.source_export_archive,previous_report.get('retained_version_inputs'))
    result['shared_work_queue']=build_shared_work_queue(result)
    result['implementation_summary']=summarize_implementation(result)
    result['current_delivery_reconciliation']=reconcile_delivery_slices(
        result,Path(__file__).resolve().parents[2])
    if args.current_controller_preflight:
        result['current_controller_preflight']=assess_current_controller_preflight(result)
    else:
        retained=retain_current_controller_preflight(previous_report.get('current_controller_preflight'))
        if retained is not None:result['current_controller_preflight']=retained
    previous_ledger=previous_report.get('completion_ledger')
    result['completion_ledger']=build_completion_ledger(result,previous_ledger)
    result['completion_ledger']['current_delivery_ref']='#/current_delivery_reconciliation'
    if result.get('current_controller_preflight'):
        result['completion_ledger']['current_controller_preflight_ref']='#/current_controller_preflight'
        preflight=result['current_controller_preflight']
        # Keep implementation causes actionable in the SAME ledger. These
        # overlap existing selected controller requirements; no denominator
        # inflation and no full-family closure from successful call counts.
        current=preflight.get('reuse_validation',{}).get('current_credit_allowed',True)
        for cause in preflight.get('shared_causes',[]):
            if cause['status'] not in ('CONFIRMED_GAP','BLOCKED_BY_DEPENDENCY','UNASSESSED'):continue
            identity=cause['status']+'::'+str(cause['reason'])+'::'+str(cause.get('detail'))
            result['completion_ledger']['remaining_work'].append(dict(
                id='CURRENT_CONTROLLER_CAUSE::'+hashlib.sha256(identity.encode()).hexdigest()[:24],
                kind='CURRENT_HOST_CONTROLLER_CAUSE',status=cause['status'] if current else 'STALE',
                source_ref='#/current_controller_preflight',consumers=cause['consumers'],
                reason=cause['reason'],detail=cause.get('detail'),existing_owner='ueassettool.birth_program / module_eval',
                action='Resolve exact current shared lowering/binding cause;do not repeat proved siblings or source export',
                checks='Recompute only affected source callers,then same five-system controller batch;native scheduling still separate',
                scope='Current controller host lowering only;overlaps existing source requirements,not new VFX capability baseline'))
    if args.component_material_root:
        result['retained_parent_decals']=assess_retained_parent_decals(result,args.component_material_root)
    if args.renderer_inputs:
        result['current_renderer_inputs']=reconcile_renderer_inputs(result,
            args.renderer_inputs,Path(__file__).resolve().parents[2])
    if args.component_defaults:
        result['retained_component_defaults']=reconcile_component_defaults(result,
            args.component_defaults,args.component_identities,
            [Path(__file__).resolve().parents[2],args.component_defaults.parent,
             args.parent.parent,Path('/storage/emulated/0/Download/SOLUM_APK')]+
             ([args.component_material_root] if args.component_material_root else []))
    result['completion_ledger']['current_finish_queue_ref']='#/current_finish_queue'
    if args.native_curve_bindings:
        result['current_native_curve_catalog']=reconcile_native_curve_catalog(result,args.native_curve_bindings)
    if args.source_caller_cache:
        result['source_caller_graphs']=reconcile_source_caller_graph_cache(result,args.source_caller_cache,
            acquire=args.acquire_source_callers)
    if args.current_particle_preflight:
        if not args.source_caller_cache or not args.native_curve_bindings:
            parser.error('PARTICLE_PREFLIGHT_REQUIRES_RETAINED_CALLER_AND_CURVE_INPUTS')
        receipts=result.get('retained_controller_receipts',{}).get('receipts',[])
        shared=[Path(r['path']).parent/'motion_bindings.json' for r in receipts]
        if len(set(shared))!=1:parser.error('PARTICLE_PREFLIGHT_SHARED_MOTION_OWNER_NOT_UNIQUE')
        if args.join_retained_enums:
            if not args.builtin_source_root:parser.error('ENUM_REFERENCE_CACHE_REQUIRED')
            result['current_retained_enum_references']=join_retained_enum_references(shared[0],args.builtin_source_root)
        if args.acquire_particle_modules:
            worker=('import sys,json,resource;from pathlib import Path;'
                'resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024));'
                'resource.setrlimit(resource.RLIMIT_CPU,(120,120));'
                'sys.path.insert(0,str(Path(sys.argv[1]).parent));'
                'from vfx_parent_closure import acquire_particle_module_candidates;'
                'p=json.load(sys.stdin);print(json.dumps(acquire_particle_module_candidates(p,sys.argv[2])))')
            try:
                acquired=subprocess.run([sys.executable,'-c',worker,str(Path(__file__).resolve()),
                    str(shared[0].parent/'module_graphs')],input=json.dumps(dict(
                        current_particle_stage_preflight=previous_report.get('current_particle_stage_preflight',{}),
                        current_source_gitdeps_acquisition=previous_report.get('current_source_gitdeps_acquisition',{}))),
                    capture_output=True,text=True,timeout=150)
                if acquired.returncode:raise ValueError('PARTICLE_MODULE_WORKER_EXIT_'+str(acquired.returncode)+':'+acquired.stderr[-500:])
                result['current_particle_module_preparation']=json.loads(acquired.stdout)
            except (OSError,ValueError,subprocess.TimeoutExpired) as error:
                result['current_particle_module_preparation']=dict(runtime_credit=False,
                    diagnostic=dict(OWNER='SOURCE_MODULE_IR',REASON_CODE='PARTICLE_MODULE_WORKER_FAILED',
                        INPUT_STATE='RETAINED_CANDIDATES',EXPECTED='Bounded independent module preparation',
                        ACTUAL=str(error),ACTION_TAKEN='REUSE_WRITTEN_IR_KEEP_REMAINDER_UNASSESSED'))
        result['current_particle_stage_preflight']=reconcile_particle_stage_preflight(result,
            args.source_caller_cache,shared[0],args.native_curve_bindings,args.source_cache,args.builtin_source_root,
            args.output.parent/'source_particle_stage_programs.json')
    elif previous_report.get('current_particle_stage_preflight'):
        result['current_particle_stage_preflight']=retain_particle_stage_preflight(previous_report['current_particle_stage_preflight'],
            [Path(__file__).resolve().parents[2],args.source_cache.parent,args.native_curve_bindings.parent.parent.parent])
    if args.current_particle_admission:
        try:
            result['current_particle_stage_preflight']=refresh_cached_particle_admission(
                result['current_particle_stage_preflight'],Path(__file__).resolve().parents[2])
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_particle_stage_preflight']['canonical_admission']=dict(diagnostic=dict(
                OWNER='CURRENT_PARTICLE_ADMISSION',REASON_CODE='PREPARED_BODY_ADMISSION_UNASSESSED',
                INPUT_STATE='Retained typed source programs',EXPECTED='Current source identities and matching prepared body cache',
                ACTUAL=str(error),ACTION_TAKEN='KEEP_LOWERING_SCOPE_NO_ADMISSION_CREDIT_CONTINUE_SIBLINGS'))
    if 'current_retained_enum_references' not in result and previous_report.get('current_retained_enum_references'):
        result['current_retained_enum_references']=previous_report['current_retained_enum_references']
    if 'current_particle_module_preparation' not in result and previous_report.get('current_particle_module_preparation'):
        result['current_particle_module_preparation']=dict(previous_report['current_particle_module_preparation'],
            replay_state='RETAINED_SOURCE_IR_PREPARATION_NO_RUNTIME_CREDIT')
    if args.inspect_source_gitdeps:
        result['diagnostic_inputs']=diagnostic_inputs(args)
        if previous_report.get('current_source_gitdeps_locations'):
            result['current_source_gitdeps_locations']=previous_report['current_source_gitdeps_locations']
        try:result['current_source_gitdeps_locations']=inspect_source_gitdeps(result,args.inspect_source_gitdeps)
        except (OSError,ValueError,KeyError,TypeError,ET.ParseError,subprocess.TimeoutExpired) as error:
            result['current_source_gitdeps_locations']=dict(source_revision=args.inspect_source_gitdeps,
                runtime_credit=False,diagnostic=dict(OWNER='UE_BINARY_DEPENDENCIES',
                    REASON_CODE='SOURCE_GITDEPS_METADATA_UNASSESSED',INPUT_STATE=args.inspect_source_gitdeps,
                    EXPECTED='Pinned exact official file/blob/pack locations',ACTUAL=str(error),
                    ACTION_TAKEN='KEEP_SOURCE_UNASSESSED_PRESERVE_INDEPENDENT_LOCAL_RESULTS'))
    elif previous_report.get('current_source_gitdeps_locations'):
        result['current_source_gitdeps_locations']=previous_report['current_source_gitdeps_locations']
    if args.inspect_source_transport:
        try:
            transport=inspect_source_gitdeps(result,args.inspect_source_transport)
            original={r['path']:r for r in result.get('current_source_gitdeps_locations',{}).get('rows',[])}
            for row in transport['rows']:
                baseline=original.get(row['path'],{})
                same=(bool(row.get('file')) and bool(baseline.get('file')) and
                    row['file']['Hash']==baseline['file']['Hash'] and
                    row.get('blob',{}).get('Size')==baseline.get('blob',{}).get('Size'))
                row['original_binary_identity_preserved']=same
                row['status']='BYTE_IDENTICAL_TRANSPORT_FOUND' if same else 'TRANSPORT_SOURCE_MISMATCH_NO_USE'
            transport['policy']='Transport metadata only; source authority stays the original pinned revision/file SHA1; reject changed binaries'
            result['current_source_gitdeps_transport']=transport
        except (OSError,ValueError,KeyError,TypeError,ET.ParseError,subprocess.TimeoutExpired) as error:
            result['current_source_gitdeps_transport']=dict(diagnostic=dict(OWNER='SOURCE_TRANSPORT',
                REASON_CODE='SOURCE_TRANSPORT_UNASSESSED',INPUT_STATE=args.inspect_source_transport,
                EXPECTED='Byte-identical official replacement transport',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_ORIGINAL_AUTHORITY_NO_BINARY_SUBSTITUTION'))
    elif previous_report.get('current_source_gitdeps_transport'):
        result['current_source_gitdeps_transport']=previous_report['current_source_gitdeps_transport']
    if args.acquire_source_gitdeps:
        if not args.builtin_source_root:parser.error('SOURCE_REFERENCE_CACHE_REQUIRED')
        result['current_source_gitdeps_acquisition']=acquire_source_gitdeps(result,args.builtin_source_root)
    elif previous_report.get('current_source_gitdeps_acquisition'):
        result['current_source_gitdeps_acquisition']=previous_report['current_source_gitdeps_acquisition']
    if args.source_cache:
        result['current_renderer_property_transport']=assess_renderer_property_transport(result,args.source_cache,bindings)
        result['current_indexed_facing_composition']=assess_indexed_facing_composition(result,
            Path(__file__).resolve().parents[2],args.source_cache.parent/'stage2_ue_source')
        result['current_renderer_conditional_requirements']=assess_renderer_conditional_requirements(result,
            args.source_cache.parent/'stage2_ue_source')
    if args.current_material_preflight:
        result['current_material_closure']=assess_current_material_closure(result,args.output.parent/'contracts')
    elif previous_report.get('current_material_closure'):
        result['current_material_closure']=retain_current_material_closure(previous_report['current_material_closure'])
    if args.current_native_core_preflight:
        try:
            result['current_native_core_preflight']=assess_selected_native_lut_core(result,
                args.native_curve_bindings,args.source_cache.parent/'stage2_ue_source',
                Path(__file__).resolve().parents[2],args.output.parent/'native_lut_core_check.json')
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_native_core_preflight']=dict(diagnostic=dict(OWNER='CURRENT_NATIVE_LUT_CORE',
                REASON_CODE='NATIVE_CORE_PREFLIGHT_UNASSESSED',INPUT_STATE='Retained exact selected resources',
                EXPECTED='Pinned source and successful bounded host core batch',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_OTHER_FAMILIES'))
    if result.get('current_particle_stage_preflight',{}).get('prepared_program_artifact'):
        try:
            result['current_particle_input_closure']=assess_prepared_particle_input_closure(
                result['current_particle_stage_preflight'],Path(__file__).resolve().parents[2])
            result['current_particle_input_closure']['producer_boundaries']=assess_particle_producer_boundaries(
                result['current_particle_input_closure'],Path(__file__).resolve().parents[2])
        except (OSError,ValueError,KeyError,TypeError) as error:
            result['current_particle_input_closure']=dict(diagnostic=dict(OWNER='CURRENT_PARTICLE_INPUT_CLOSURE',
                REASON_CODE='PREPARED_INPUT_CLOSURE_UNASSESSED',INPUT_STATE='Existing prepared stage cache',
                EXPECTED='Current all-independent external-read inventory',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_INPUTS_OPEN_NO_RELOWERING'))
    if args.current_owner_control_core:
        try:
            result['current_owner_control_core']=assess_selected_owner_control_core(result,
                Path(__file__).resolve().parents[2],args.parent,args.owner_routes,
                args.owner_routes.parent/'owner_timeline_bindings.json',
                args.output.parent/'owner_control_core_check.json')
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_owner_control_core']=dict(diagnostic=dict(OWNER='CURRENT_OWNER_CONTROL_CORE',
                REASON_CODE='OWNER_CORE_PREFLIGHT_UNASSESSED',INPUT_STATE='Saved source routes and tracks',
                EXPECTED='Exact selected source join and bounded current core checks',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_OTHER_FAMILIES'))
    elif previous_report.get('current_owner_control_core'):
        result['current_owner_control_core']=previous_report['current_owner_control_core']
    if args.current_curve_signature_core:
        try:
            result['current_curve_signature_core']=assess_selected_curve_signature_core(result,
                Path(__file__).resolve().parents[2],args.output.parent/'curve_signature_core_check.json')
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_curve_signature_core']=dict(diagnostic=dict(OWNER='CURRENT_CURVE_SIGNATURE_CORE',
                REASON_CODE='CURVE_SIGNATURE_CORE_CHECK_UNASSESSED',INPUT_STATE='Retained original scriptless nodes',
                EXPECTED='Exact source/current bridge and executor evidence',ACTUAL=str(error),
                ACTION_TAKEN='NO_NEW_CREDIT_PRESERVE_EXISTING_REVIEWS'))
    elif previous_report.get('current_curve_signature_core'):
        result['current_curve_signature_core']=previous_report['current_curve_signature_core']
    if args.current_particle_clock_core:
        try:
            result['current_particle_clock_core']=assess_selected_particle_clock_core(result,
                Path(__file__).resolve().parents[2],args.output.parent/'particle_clock_core_check.json')
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_particle_clock_core']=dict(diagnostic=dict(OWNER='CURRENT_PARTICLE_CLOCK_CORE',
                REASON_CODE='CLOCK_CORE_SOURCE_JOIN_OR_CHECK_FAILED',INPUT_STATE='Retained selected source/version and current core',
                EXPECTED='Exact source-byte/version join and successful bounded host check',ACTUAL=str(error),
                ACTION_TAKEN='KEEP_UNASSESSED_CONTINUE_INDEPENDENT_FAMILIES'))
    elif previous_report.get('current_particle_clock_core'):
        result['current_particle_clock_core']=previous_report['current_particle_clock_core']
    if args.current_renderer_material_core:
        try:
            result['current_renderer_material_core']=assess_selected_renderer_material_core(result,
                Path(__file__).resolve().parents[2],args.renderer_inputs,
                args.output.parent/'renderer_material_core_check.json')
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as error:
            result['current_renderer_material_core']=dict(diagnostic=dict(OWNER='CURRENT_RENDERER_MATERIAL_CORE',
                REASON_CODE='RENDERER_CORE_SOURCE_JOIN_OR_CHECK_FAILED',INPUT_STATE='Saved selected source renderer/input members',
                EXPECTED='Exact current source/code/check subset joins',ACTUAL=str(error),
                ACTION_TAKEN='NO_NEW_REVIEW_KEEP_UNASSESSED_CONTINUE_OTHER_FAMILIES'))
    elif previous_report.get('current_renderer_material_core'):
        result['current_renderer_material_core']=previous_report['current_renderer_material_core']
    reconcile_implementation_reviews(result,Path(__file__).resolve().parents[2])
    result['current_finish_queue']=reconcile_current_finish_queue(result)
    attach_finish_plan(result)
    audit_completion_links(result,Path(__file__).resolve().parents[2])
    result['shared_semantic_review_index']=build_semantic_reuse_index(result)
    result['diagnostic_inputs']=diagnostic_inputs(args)
    result['provenance']=provenance
    result['current_environment_frame_boundary']=assess_environment_frame_boundary(Path(__file__).resolve().parents[2])
    result['batch_diagnostics']=collect_batch_diagnostics(result)
    from ueassettool.module_graph import _atomic_json
    _atomic_json(args.output,result)
    plan=result['finish_plan'];q=result['current_finish_queue']
    progress=plan['user_phase_progress']
    print('Этап классификации сделанного и оставшегося: '+str(progress['classified'])+'/'+str(progress['total'])+
        ' ('+str(progress['percent'])+'%); ещё не проверено '+str(progress['remaining_unassessed'])+'. НЕ готовность VFX.')
    print(str(result.get('parent_source',{}).get('package','PARENT'))+
          ' — фиксированный список завершения: '+str(plan['total_contracts'])+' пунктов.')
    print('Полностью принятые контракты: '+str(plan['accepted_contracts'])+'/'+str(plan['total_contracts'])+
          '; осталось подтвердить '+str(plan['remaining_contracts'])+'. Это НЕ доля уже написанного кода.')
    print('Частично подтверждено: '+str(q['counts'].get('PARTIAL',0))+
          '; конкретные пробелы: '+str(q['counts'].get('CONFIRMED_GAP',0))+
          '; заблокированные подключения: '+str(q['counts'].get('BLOCKED_BY_DEPENDENCY',0))+
          '; непроверенные контракты: '+str(q['counts'].get('UNASSESSED',0))+'.')
    print('Пакетов: '+str(plan['shared_batches'])+'; пунктов без пакета: '+str(plan['unassigned_remaining'])+'.')
    axis=result.get('implementation_axis',{})
    if axis:
        print('Реализация отдельно от подключения: подтверждено '+str(axis['implemented'])+'/'+str(axis['total'])+
            ' ('+str(axis['verified_implementation_percent'])+'%, нижняя подтверждённая граница). '+
            'Не завершена проверка '+str(axis['counts'].get('UNASSESSED',0))+' пунктов; это НЕ число отсутствующих возможностей.')
    print('Точный процент фактической реализации пока НЕ ДОКАЗАН; задача получения этого процента остаётся открытой.')
    print('Список и действия: '+str(args.output)+'#/completion_ledger/items и #/current_finish_queue/shared_batches')
    if not args.verbose_summary:return
    print(json.dumps({'systems':len(result['systems']),'niagara_instances':result['niagara_instances'],
                      'decal_instances':result['decal_instances'],
                      'classifications':dict(Counter(s['classification'] for s in result['systems'])),
                      'runtime_parity':False,'video_ready':False}))
    print_implementation_summary(result['implementation_summary'])
    if result.get('current_controller_preflight'):
        preflight=result['current_controller_preflight'];p=preflight.get('lowering_progress',{})
        allowed=preflight.get('reuse_validation',{}).get('current_credit_allowed',True)
        print('Контроллеры,только текущий host lowering: '+str(p.get('closed'))+'/'+str(p.get('total'))+
              ' = '+str(p.get('percent'))+'%; остаток '+str(p.get('remaining'))+
              '; актуальность '+('PASS' if allowed else 'STALE')+'. НЕ общий процент адаптации.')
    body=result['current_delivery_reconciliation']['source_body_execution_coverage']
    print('Подтверждённое ограниченное исполнение исходных тел: '+str(body['closed'])+'/'+str(body['total'])+
          ' = '+str(body['percent'])+'%; осталось '+str(body['remaining'])+
          '. Это НЕ общий процент адаптации/визуального соответствия.')
    ledger=result['completion_ledger'];progress=ledger['user_progress']
    print('Список завершения: '+str(progress['closed'])+'/'+str(progress['total'])+
          '; остаток '+str(progress['remaining'])+'; честный общий % пока UNKNOWN: baseline не сертифицирован.')
    print('Полностью подтверждённые известные блоки: '+str(progress['known_scope_acceptance_percent'])+
          '% (не доля кода); учёт предоставленного списка: '+
          str(ledger['accounting']['supplied_scope_accounted_percent'])+'% (не готовность VFX).')
    print('Сопоставление выбранных вызовов: '+str(ledger['source_mapping']['mapped'])+'/'+
          str(ledger['source_mapping']['total'])+' = '+str(ledger['source_mapping']['percent'])+'% (не исполнение VFX).')
    print('Подтверждённые общие причины: '+str(ledger['confirmed_shared_gap_count'])+
          '; диагностические сообщения (включая предупреждения): '+str(len(ledger['run_diagnostics']))+
          '; изменение списка: '+str(ledger['baseline_change']['changed']))


if __name__=='__main__': sys.exit(main() or 0)
