"""CORE5 progress/doc routing and explicitly authorized private stage reports.
No engine build,particle execution,credential display or alternate task queue.
"""
import argparse,datetime,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
RUNTIME=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
LAB=RUNTIME/'vfx_inverse_lab_20261024'
DOWNLOAD=Path('/storage/emulated/0/Download/SOLUM_VFX_INVERSE_LAB')
def need(ok,reason):
    if not ok:raise ValueError(reason)
def read():
    d=json.loads((LAB/'ledger.json').read_text());p=d['core_readiness_v1']
    need(p['version']==1 and p['total_stages']==5,'CORE5_PLAN_VERSION')
    need([s['id'] for s in p['stages']]==['C1','C2','C3','C4','C5'],'CORE5_STAGE_IDENTITIES')
    done=[s for s in p['stages'] if s['state']=='COMPLETE']
    need(len(done)==p['completed_stages'],'CORE5_STAGE_COUNT')
    need([s['id'] for s in done]==['C'+str(i+1) for i in range(len(done))],'CORE5_STAGE_ORDER')
    need(p['active_stage']=='C'+str(min(len(done)+1,5)),'CORE5_ACTIVE_STAGE')
    rows=[];registry=Path(p['canonical_registry'])
    if registry.is_file():
        with registry.open() as stream:
            for line in stream:
                if line.strip():rows.append(json.loads(line))
    need(len({v['id'] for v in rows})==len(rows),'CORE5_DUPLICATE_CAPABILITY_ID')
    for row in rows:need(row['status'] in p['status_vocabulary'],'CORE5_CAPABILITY_STATUS')
    baseline=p['baseline']
    if baseline['state']=='FROZEN':
        need(type(baseline['revision']) is int and baseline['revision']>=1,'CORE5_BASELINE_REVISION')
        need(baseline['total_capabilities']==len(rows) and len(rows)>0,'CORE5_FIXED_DENOMINATOR')
        verified=sum(row['status']=='VERIFIED' for row in rows)
        need(baseline['verified_capabilities']==verified,'CORE5_VERIFIED_COUNT')
    else:
        need(baseline['total_capabilities'] is None and baseline['verified_capabilities'] is None,
            'CORE5_UNKNOWN_BASELINE_NOT_FAKE_PERCENT')
    if len(done)>=1:
        need(baseline['state']=='FROZEN','CORE5_C1_MUST_FREEZE_REVIEWED_BASELINE')
        need(all(row.get('catalogue_state')=='REVIEWED' and row.get('definition_ru')
            and row.get('acceptance') and row.get('origins') for row in rows),
            'CORE5_C1_RAW_NAME_CANDIDATES_ARE_NOT_SEMANTIC_REVIEW')
        coverage=baseline.get('source_closure_receipt')
        need(coverage and (LAB/coverage).is_file(),'CORE5_C1_SOURCE_CLOSURE_RECEIPT_REQUIRED')
    if len(done)>=2:
        need(all(row.get('owner_assessment',{}).get('source_refs')
            and row['owner_assessment'].get('reviewed_finding')
            and (row['owner_assessment'].get('remaining') or
                 (row['status']=='VERIFIED' and row.get('whole_group_acceptance'))) for row in rows),
            'CORE5_C2_REQUIRES_ACTUAL_SOURCE_ASSESSMENTS')
        map_path=LAB/'evidence/core_c2_mapping_closure.json'
        need(map_path.is_file(),'CORE5_C2_MAPPING_RECEIPT_REQUIRED')
        mapping=json.loads(map_path.read_text())
        need(mapping.get('status')=='SOURCE_MAPPING_STAGE_PASS_NOT_IMPLEMENTATION_OR_VISUAL_PASS'
            and mapping.get('assessed_capabilities')==len(rows)
            and mapping.get('classified_source_files',0)>0,'CORE5_C2_MAPPING_SCOPE')
    if len(done)>=3:
        need(all(row.get('documentation',{}).get('path')
            and Path(row['documentation']['path']).is_file() for row in rows),
            'CORE5_C3_REFERENCE_CARDS_REQUIRED')
        reference_path=LAB/'evidence/core_c3_reference_closure.json'
        need(reference_path.is_file(),'CORE5_C3_REFERENCE_RECEIPT_REQUIRED')
        reference=json.loads(reference_path.read_text())
        need(reference.get('status')=='REFERENCE_STAGE_PASS_NOT_IMPLEMENTATION_OR_VISUAL_PASS'
            and reference.get('cards')==len(rows),'CORE5_C3_REFERENCE_SCOPE')
    need('core_readiness_v1' in d['next_action'],'CORE5_ROOT_NEXT_ROUTE')
    old=d['studio_stage_plan_v2']
    need(old['foundation_first']['run_state']=='SUPERSEDED_BY_CORE5','CORE5_OLD_QUEUE_NOT_DISABLED')
    need(all('core_readiness_v1' in v for v in (old['next_exact_action'],old['foundation_first']['next_exact_action'])),
        'CORE5_OLD_NEXT_ROUTE')
    return p,rows
def render_views():
    p,rows=read();baseline=p['baseline'];current=next(s for s in p['stages'] if s['id']==p['active_stage'])
    lines=['SOLUM VFX — ГОТОВНОСТЬ ЯДРА: ПЯТЬ ЭТАПОВ',
        'Единственная очередь:ledger.core_readiness_v1. Старые66/F01-F11 — сохранённые входные данные.',
        f"Завершено этапов:{p['completed_stages']}/5. Сейчас:{current['name_ru']}."]
    if baseline['state']=='FROZEN':
        n=baseline['total_capabilities'];x=baseline['verified_capabilities']
        lines.append(f'Возможности:{x}/{n} подтверждено;осталось{n-x}. Это покрытие,не процент времени/красоты.')
        assessed=sum(row.get('owner_assessment') is not None for row in rows)
        lines.append(f'Сверка кода этапа2:{assessed}/{n} групп разобрано;осталось{n-assessed}. Это карта существующего кода,не готовность ядра.')
        lines.append('Сверка этапа2 также включает обратную классификацию файлов/вызовов и дублей;одного счётчика групп для её завершения недостаточно.')
    else:lines.append('Общее число возможностей N ещё не зафиксировано. Число500 было примером,процент готовности неизвестен.')
    lines+=['','ЭТАПЫ']
    labels={'IN_PROGRESS':'В РАБОТЕ','QUEUED':'СЛЕДОМ','COMPLETE':'ЗАВЕРШЕНО','BLOCKED':'БЛОКЕР'}
    for s in p['stages']:lines.append(f"{s['id']}: {s['name_ru']} — {labels.get(s['state'],s['state'])}")
    lines+=['','СЛЕДУЮЩЕЕ ДЕЙСТВИЕ',p['next_action'],'','ПЛАН:CORE_READY_5STAGES_RU.txt',
        'После каждого завершённого этапа — короткий отчёт в личный Telegram.',
        'После приёмки этапа5 — CORE_READY в объявленных границах и остановка. Новые инструменты не начинать.',
        'Наличие старого кода или красивого кадра само по себе не означает VERIFIED.']
    if p.get('latest_result_ru'):lines+=['','ПОСЛЕДНИЙ ПРОВЕРЕННЫЙ РЕЗУЛЬТАТ',p['latest_result_ru']]
    (DOWNLOAD/'TASKS_AND_DEFECTS_RU.txt').write_text('\n'.join(lines)+'\n')
    receipt=dict(owner='CORE5_PLAN_ROUTING',status='PASS',completed_stages=p['completed_stages'],
        active_stage=p['active_stage'],baseline=baseline,capability_rows=len(rows),
        scope='routing/schema/count consistency only;not source coverage/implementation/visual proof')
    (LAB/'evidence/core_plan_check.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    return receipt

def mass_frontier():
    """Derive one cross-core work frontier from the existing111-row truth.

    Shared review boilerplate is NOT a confirmed common implementation gap.
    This records every open group/obligation without inventing readiness.
    """
    import hashlib
    p,rows=read();open_rows=[r for r in rows if r['status']!='VERIFIED'];statements={}
    packages=p['implementation_packages'];by_package={key:[]for key in packages['order']}
    stale='Current main stage compiler provider remains uninjected;prepared fixture support does not close ordinary authoring'
    generic=('Retain exact source','Close ordinary authoring','Existing partial source','No implementation/readiness',
             'Map every retained','Use existing native','Review native/source','Actual whole-effect',
             'Reconcile all named','Every retained source','Known-source two-mesh')
    for row in open_rows:
        by_package[row['implementation_package']].append(row['id'])
        for reason in row['owner_assessment']['remaining']:
            key=hashlib.sha256(reason.encode()).hexdigest()[:16]
            if reason==stale:kind='SUPERSEDED_ONLY_IN_PROVEN_MAIN_PROFILE'
            elif reason.startswith(generic):kind='ASSESSMENT_OR_ACCEPTANCE_REQUIREMENT_NOT_CONFIRMED_CODE_GAP'
            elif 'packaging'in reason.lower()or'distribution'in reason.lower()or'module is available'in reason:
                kind='DEPLOYMENT_PROFILE_REMAINDER'
            else:kind='REVIEWED_REMAINDER_NEEDS_SOURCE_OWNER_CLOSURE'
            item=statements.setdefault(key,dict(id=key,statement=reason,kind=kind,groups=[]))
            item['groups'].append(row['id'])
    composition=[r for r in open_rows if r['implementation_package']=='P1_PROGRAMME'
                 and any(v['kind']=='CONTENT_FUNCTION'for v in r['variants'])]
    members=sorted({v['identity']for r in composition for v in r['variants']if v['kind']=='CONTENT_FUNCTION'})
    frontier=dict(status='DERIVED_MASS_WORK_FRONTIER_NOT_IMPLEMENTATION_PROOF',baseline_total=111,
        verified=p['baseline']['verified_capabilities'],open_groups=len(open_rows),
        registry_sha256=hashlib.sha256(Path(p['canonical_registry']).read_bytes()).hexdigest(),
        packages=by_package,statements=list(statements.values()),
        first_shared_bundle=dict(id='P1_SOURCE_COMPOSITION_MASS_01',groups=[r['id']for r in composition],
            retained_content_members=members,confirmed_local_gaps=['nested exact-version calls','selected multi-output',
                'formal/default/generic type propagation','static/backend selection and bounded custom helpers'],
            existing_owners=['tools/ue_asset_tool/src/ueassettool/module_graph.py',
                'apps/engine/src/main/cpp/vfx/SolumVfxStageSource.h'],
            closure='Independent all-selected graph admission/remaining map,shared code batch,aggregate native numerical+ordinary proof;whole groups accepted only with every original facet.'),
        rule='No new capability denominator;21-style unique statements are NOT21code fixes. Generic requirements stay UNASSESSED until actual source/member closure;all105groups retained. One guarded heavychild,no per-operator build loop.')
    output=LAB/'evidence/core_c4_mass_frontier_01.json';output.write_text(json.dumps(frontier,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    plan['implementation_packages']['mass_execution']=dict(state='ACTIVE',frontier=str(output),
        active_bundle='P1_SOURCE_COMPOSITION_MASS_01',policy='GLOBAL_SHARED_CAUSES_BATCH_CODE_AGGREGATE_CHECK_THEN_WHOLE_GROUPS',
        selected_groups=frontier['first_shared_bundle']['groups'],baseline_open_groups=len(open_rows),
        review_requirements_not_code_gaps=True)
    plan['next_action']='C4 MASS:existing105group frontier at evidence/core_c4_mass_frontier_01.json. First shared source-composition packet across'+str(len(composition))+'P1groups/'+str(len(members))+'retained content identities;reuse currentformalWIP/native10. Implement nested/version/multioutput/static/type closure together,aggregate checks,then record all fullyclosedgroups. No newinventory or per-op builds.'
    ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n')
    return dict(status=frontier['status'],open_groups=len(open_rows),unique_statements=len(statements),
        shared_content_groups=len(composition),unique_content_members=len(members))
def global_integration_frontier():
    """Executable structural sweep of existing111;NOT111runtime tests.

    Keep importer fidelity separate from native capability and its evidence.
    No shader builds,source re-export,new catalogue or implicit group credit.
    """
    import hashlib
    p,rows=read();packages=p['implementation_packages'];observed={};result=[]
    wave_specs=(('W1_EXECUTION',('P1_PROGRAMME','P2_SIMULATION')),
                ('W2_REPRESENTATION',('P3_REPRESENTATION','P4_MATERIAL')),
                ('W3_CONNECTIONS',('P5_EXTERNAL','P6_FIELDS','P7_CLOSURE')))
    owner_wave={package:name for name,names in wave_specs for package in names}
    need(set(owner_wave)==set(packages['order']),'GLOBAL_EXISTING_PACKAGE_COVERAGE')
    for row in rows:
        assessment=row['owner_assessment'];problems=[]
        for ref in assessment['source_refs']:
            name=ref['path']
            if name not in observed:
                file=ROOT/name
                observed[name]=dict(exists=file.is_file(),sha256=hashlib.sha256(file.read_bytes()).hexdigest()if file.is_file()else None)
            check=observed[name]
            if not check['exists']:problems.append(dict(kind='SOURCE_FILE_UNAVAILABLE',path=name))
            elif check['sha256']!=ref['sha256']:problems.append(dict(kind='CHANGED_DEPENDENCY_REVIEW_REQUIRED',path=name,
                recorded_sha256=ref['sha256'],actual_sha256=check['sha256']))
        result.append(dict(id=row['id'],package=row['implementation_package'],wave=owner_wave[row['implementation_package']],
            accepted=row['status']=='VERIFIED',catalogue_status=row['status'],definition=row['definition_ru'],
            source_members=len(row['variants']),owner=assessment['owner'],consumer=assessment['consumer'],
            existing_assessment=assessment['reviewed_finding'],remaining=assessment['remaining'],structural_problems=problems,
            contract=row['documentation']['contract'],
            implementation_lane='REUSE_ACCEPTED'if row['status']=='VERIFIED'else
                'KNOWN_MISSING_OR_UNBOUND'if row['status']=='GAP'else'EXISTING_IMPLEMENTATION_SCOPE_NEEDS_CLOSURE',
            interpretation='Classification reuses reviewed C2facts;not inferred implementation from filenames/booleans. No runtime acceptance.'))
    need(len(result)==111 and len({r['id']for r in result})==111,'GLOBAL_FROZEN111_COVERAGE')
    waves=[dict(id=name,packages=list(names),groups=[r['id']for r in result if r['wave']==name],state='IN_PROGRESS'if i==0 else'QUEUED')
           for i,(name,names)in enumerate(wave_specs)]
    waves.append(dict(id='W4_AGGREGATE_ACCEPTANCE',packages=[],groups=[r['id']for r in result],state='QUEUED',
        scope='AllC4requirements/current docs/ordinarypath proof,then existingC5wholeeffects/heldout/device/userverdict. Not a replacement baseline.'))
    receipt=dict(status='GLOBAL_STRUCTURAL_RESIDUAL_NOT_RUNTIME_ACCEPTANCE',groups=result,source_files=observed,
        verified=sum(r['accepted']for r in result),open_groups=sum(not r['accepted']for r in result),
        scope='All111existing requirements/owners included;no fullNiagara graph compatibility prerequisite or newregistry. Missing behavior/unsupported input/importer/evidence remain distinct.',
        runtime_tests_started=0,whole_group_credit=0)
    target=LAB/'evidence/core_c4_global_residual_01.json'
    if target.exists():
        raw=target.read_bytes();archive=LAB/'evidence/core4_receipts'/(hashlib.sha256(raw).hexdigest()+'.json')
        if not archive.exists():archive.write_bytes(raw)
    target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    routing=plan['implementation_packages'];mass=routing['mass_execution'];mass['state']='ACTIVE'
    mass['global_integration']=dict(state='ACTIVE',passes_target=[3,10],passes_are_not_sessions=True,waves=waves,
        all_groups=[r['id']for r in result],structural_residual=str(target),no_readiness_credit=True,
        work_policy=['Existing111requirements retained;7packages remain ownership map,not serial stopping gates.',
            'Native behavior is authoritative product target;importer failures are separate obligations,not automatically missingenginefeatures.',
            'Compose/desugar pure wrappers and fold actual constants;preserve time/state/RNG/coordinates/material resources.',
            'External UObject/world/mesh/audio dependencies become explicit SOLUM input/resource contracts;no wholeUEsubsystem copies.',
            'Batch all independent missing causes before fixes;connect full native/consumer path,not disconnected helpers.',
            'Only risk-relevant short checks inside code batch;one aggregate relevant test after batch. Reuse unchanged evidence.',
            'No fake111runtimePASS from structural scan,compile,providers without actual consumers or beautifulvideo.'],
        next='Inspect common native resource/input/operation boundaries across allwaves from existing source refs;finish current staticWIP as part of one complete execution bundle,then aggregate affectedchecks. No further broad donor-graph crawling.')
    plan['next_action']='C4 GLOBAL MASS:all111mapped to4integrationwaves in SAMEledger;use evidence/core_c4_global_residual_01.json and existingowners. Close execution/render/resource/scene shared causes in complete native packets;importer obstructions separate. Preserve6VERIFIED and priorproof;no inventoryrestart/per-opcheckpoints. CurrentstaticWIPnotyettested.'
    temporary=ledger_path.with_suffix('.json.tmp');temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(ledger_path)
    render_views()
    return dict(status=receipt['status'],groups=len(result),verified=receipt['verified'],open=receipt['open_groups'],
        source_files=len(observed),changed_dependencies=sorted({x['path']for r in result for x in r['structural_problems']}),
        waves=[dict(id=w['id'],groups=len(w['groups']))for w in waves],runtime_tests=0)

def diagnose_batch(native_folder,source_admission=None):
    """One collect-all pass over the SAME111,not another inventory or PASS.

    Ask the actual native admission switch once for all retained operator
    names. Reuse reviewed owner findings and source-output diagnostics;keep
    importer,missing implementation,changed dependency and missing proof apart.
    No unsafe operation is executed and no GPU/runtime claim is manufactured.
    """
    import hashlib,subprocess
    from collections import Counter
    p,rows=read();need(len(rows)==111 and p['active_stage']=='C4','BATCH_FROZEN111_C4_REQUIRED')
    native=Path(native_folder).resolve()
    need(native.parent==(ROOT/'_work').resolve()and native.name.startswith('vfx_stage_compiler_native_'),'BATCH_NATIVE_SCOPE')
    observed={};read_bytes=0
    def file_state(path,expected=None):
        nonlocal read_bytes
        path=Path(path)
        if not path.is_absolute():path=ROOT/path
        path=path.resolve();key=str(path)
        # Exact already-built shaderc dependencies,not a general home/auth read.
        build_dependencies={Path('/data/data/com.termux/files/usr/'+name).resolve()for name in
            ('include/shaderc/shaderc.h','lib/libshaderc_shared.so','lib/libglslang.so')}
        if path not in build_dependencies and not any(path.is_relative_to(base.resolve())for base in(ROOT,LAB,DOWNLOAD)):
            return dict(path=key,state='EXTERNAL_REFERENCE_NOT_OPENED',expected_sha256=expected)
        if key not in observed:
            try:
                size=path.stat().st_size
                if not path.is_file():raise ValueError('NOT_FILE')
                if size>32*1024*1024 or read_bytes+size>96*1024*1024:
                    observed[key]=dict(path=key,state='UNASSESSED_READ_BUDGET',bytes=size)
                else:
                    digest=hashlib.sha256()
                    with path.open('rb')as stream:
                        for block in iter(lambda:stream.read(65536),b''):digest.update(block)
                    read_bytes+=size;observed[key]=dict(path=key,state='PRESENT',bytes=size,sha256=digest.hexdigest())
            except (OSError,ValueError)as error:
                observed[key]=dict(path=key,state='UNAVAILABLE',reason=str(error)[:160])
        result=dict(observed[key])
        if expected and result.get('sha256')and expected!=result['sha256']:
            result.update(state='DEPENDENCY_CHANGED_REVIEW_REQUIRED',expected_sha256=expected)
        return result
    operator_groups={}
    for row in rows:
        for member in row['variants']:
            if member['kind']=='OPERATOR':operator_groups.setdefault(member['identity'],[]).append(row['id'])
    query=dict(state='UNAVAILABLE',operations=[],scope='ARITY_ONLY_NOT_TYPES_SEMANTICS_OR_RUNTIME')
    try:
        build=json.loads((native/'build_receipt.json').read_bytes())
        need(build['status']=='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS','BATCH_NATIVE_BUILD_REQUIRED')
        for name,digest in build['inputs_sha256'].items():
            state=file_state(name,digest)
            need(state['state']=='PRESENT','BATCH_NATIVE_INPUT_CHANGED:'+name)
        binary=native/'solum-vfx-stage-compiler'
        need(file_state(binary,build['stage_compiler_sha256'])['state']=='PRESENT','BATCH_NATIVE_BINARY_CHANGED')
        result=subprocess.run([str(binary),'--capabilities'],input=json.dumps(sorted(operator_groups)).encode(),
            capture_output=True,timeout=15)
        need(result.returncode==0,'BATCH_NATIVE_QUERY_REJECT:'+result.stderr.decode(errors='replace')[-240:])
        reply=json.loads(result.stdout)
        need(reply['schema']=='solum.vfx.native-admission-query/v1','BATCH_NATIVE_QUERY_SCHEMA')
        need({r['op']for r in reply['operations']}==set(operator_groups),'BATCH_NATIVE_QUERY_COVERAGE')
        query=dict(state='QUERIED_ACTUAL_NATIVE_SWITCH',operations=reply['operations'],scope=reply['scope'],
            binary=str(binary),binary_sha256=build['stage_compiler_sha256'])
    except (ValueError,KeyError,OSError,subprocess.SubprocessError)as error:
        query.update(OWNER='VFX_NATIVE_ADMISSION_QUERY',REASON_CODE='NATIVE_QUERY_UNAVAILABLE',
            INPUT_STATE=str(native),EXPECTED='one current native operation query',ACTUAL=str(error)[:600],
            ACTION_TAKEN='continue all111other checks;do not infer unsupported from unavailable query')
    native_names={v['op']:v for v in query['operations']}
    # Reuse the explicitly pinned current admission, not an ancient hardcoded
    # revision which resurrects already repaired boundaries on every account.
    if source_admission is None:
        pins=p['implementation_packages'].get('finish_work',{}).get('source_pins',{})
        candidates=[name for name in pins if Path(name).name.startswith('core_c4_mass_composition_admission_')]
        need(len(candidates)==1,'BATCH_CURRENT_SOURCE_ADMISSION_REQUIRED')
        source_input=Path(candidates[0]).resolve()
        need(file_state(source_input,pins[candidates[0]])['state']=='PRESENT','BATCH_PINNED_SOURCE_ADMISSION_DRIFT')
    else:source_input=Path(source_admission).resolve()
    need(source_input.parent==(LAB/'evidence').resolve(),'BATCH_SOURCE_ADMISSION_SCOPE')
    source_receipt=json.loads(source_input.read_bytes())
    need(source_receipt['status']=='BATCH_ADMISSION_NOT_GROUP_ACCEPTANCE','BATCH_SOURCE_ADMISSION_STATUS')
    # Collect changed source dependencies without aborting111 independent
    # siblings. Retained boundaries remain useful context,not a fresh verdict.
    source_frontend_checks=[file_state(name,digest)
        for name,digest in source_receipt['frontend_inputs_sha256'].items()]
    source_current=all(s['state']=='PRESENT'for s in source_frontend_checks)
    source_profiles=source_receipt['profiles']
    by_content={}
    for profile in source_profiles:by_content.setdefault(profile['path'],[]).append(profile)
    families={
        'EXECUTION':dict(packages=['P1_PROGRAMME','P2_SIMULATION'],action='One native execution/context/ordered-state bundle;reuse existing compiler/sourceGPU;do not copy editor graphs as a prerequisite.'),
        'REPRESENTATION_MATERIAL':dict(packages=['P3_REPRESENTATION','P4_MATERIAL'],action='Connect existing geometry/material/renderer owners to admitted native outputs and resources together;no per-effect visual tuning.'),
        'RESOURCES_EXTERNAL':dict(packages=['P5_EXTERNAL','P6_FIELDS'],action='Shared typed resource and explicit provider snapshots;counter/array/grid/mesh/audio/world adapters,not whole UE subsystem copies.'),
        'PUBLICATION_RECOVERY':dict(packages=['P7_CLOSURE'],action='Use current canonical publication/storage/diagnostics and finish new shared contracts;no second undo or asset manager.')}
    result_rows=[];shared={}
    for row in rows:
        assessment=row['owner_assessment'];checks=[];issues=[]
        for ref in assessment['source_refs']:
            state=file_state(ref['path'],ref['sha256']);checks.append(state)
            if state['state']!='PRESENT':issues.append(dict(kind=state['state'],path=state['path']))
        native_ops=[];content=[];profile_gaps=[]
        for member in row['variants']:
            if member['kind']=='OPERATOR':
                name=member['identity'];state=native_names.get(name)
                native_ops.append(dict(identity=name,query=state or{'state':'UNASSESSED_NATIVE_QUERY_UNAVAILABLE'}))
                if state and not state['admitted_name']:
                    issues.append(dict(kind='NATIVE_NAME_ABSENT_OR_NEEDS_DESUGARING',requirement=name,
                        note='Not automatically a missing engine capability;source aliases/composition must be accounted for.'))
            if member['identity'].endswith('.uasset'):
                source='Engine/Plugins/FX/Niagara/Content/'+member['identity'];profiles=by_content.get(source,[])
                content.append(dict(identity=member['identity'],retained_profiles=len(profiles),
                    state=('RETAINED_SOURCE_ADMISSION_NOT_RUNTIME'if source_current else
                        'RETAINED_PROFILE_CHANGED_DEPENDENCY_NOT_CURRENT')if profiles else'OUTSIDE_RETAINED_PURE_FUNCTION_PROFILE'))
                for profile in profiles:
                    if profile['status']=='REMAINING_BOUNDARY':
                        gap=dict(kind='SOURCE_ADAPTER_CONTEXT_OR_PROVIDER_BOUNDARY'if source_current else
                            'RETAINED_SOURCE_BOUNDARY_NOT_CURRENT_VERDICT',requirement=member['identity'],
                            version=profile['version'],output=profile['output'],reason_code=profile['REASON_CODE'])
                        issues.append(gap);profile_gaps.append(gap)
        if row['status']=='GAP':
            issues.append(dict(kind='RETAINED_REVIEWED_IMPLEMENTATION_GAP',reason=assessment['reviewed_finding'],
                authority=assessment['review_id'],note='Existing C2review reused;not a new filename-based inference.'))
        if row['status']!='VERIFIED':
            issues.append(dict(kind='WHOLE_GROUP_ACCEPTANCE_NOT_COMPLETE',requirements=assessment['remaining'],
                note='Missing proof is NOT automatically missing implementation.'))
        accepted=row.get('whole_group_acceptance')
        if accepted:
            state=file_state(accepted['path'],accepted['sha256']);checks.append(state)
            if state['state']!='PRESENT':issues.append(dict(kind='ACCEPTANCE_RECEIPT_INTEGRITY',actual=state))
        family=next(name for name,value in families.items()if row['implementation_package']in value['packages'])
        for issue in issues:
            key=issue.get('reason_code',issue['kind'])
            cause=shared.setdefault(key,dict(kind=issue['kind'],groups=[],requirements=[],status='DIAGNOSTIC_NOT_IMPLEMENTATION_CREDIT'))
            if row['id']not in cause['groups']:cause['groups'].append(row['id'])
            requirement=issue.get('requirement')
            if requirement and requirement not in cause['requirements']:cause['requirements'].append(requirement)
        result_rows.append(dict(id=row['id'],family=family,package=row['implementation_package'],
            accepted_status=row['status'],original_requirements=[dict(identity=m['identity'],kind=m['kind'])for m in row['variants']],
            reviewed_current_finding=assessment['reviewed_finding'],owners=assessment['owner'],consumer=assessment['consumer'],
            source_checks=checks,native_operations=native_ops,source_content=content,independent_issues=issues,
            runtime_verdict='PREVIOUS_ACCEPTED_SCOPE_RETAINED'if accepted else'UNASSESSED_WHOLE_GROUP',
            new_whole_group_credit=0))
    for name,family in families.items():
        family['groups']=[r['id']for r in result_rows if r['family']==name]
        family['open_groups']=[r['id']for r in result_rows if r['family']==name and r['accepted_status']!='VERIFIED']
        family['implementation_gaps']=[dict(id=r['id'],finding=r['reviewed_current_finding'])
            for r in result_rows if r['family']==name and r['accepted_status']=='GAP']
        family['state']='COLLECTED_NOT_IMPLEMENTED'
    need(sum(len(v['groups'])for v in families.values())==111,'BATCH_NO_SCOPE_LOSS')
    receipt=dict(status='GLOBAL_DIAGNOSTIC_COLLECTED_NOT_C4_RUNTIME_PASS',baseline=111,
        accepted=p['baseline']['verified_capabilities'],new_verified=0,scope='All111requirements/current source integrity/native-name query/retained independent source boundaries;not full runtime proof.',
        rows=result_rows,families=families,shared_causes=shared,native_query=query,
        source_admission=dict(path=str(source_input),sha256=hashlib.sha256(source_input.read_bytes()).hexdigest(),
            frontend_checks=source_frontend_checks,current_dependencies=source_current,
            note='Retained controlled source profile;not all111runtime tests or full importer coverage'),
        counts=dict(groups=111,reviewed_gaps=sum(r['accepted_status']=='GAP'for r in result_rows),
            queried_operator_names=len(native_names),native_names_admitted=sum(v['admitted_name']for v in native_names.values()),
            native_names_not_admitted=sum(not v['admitted_name']for v in native_names.values()),
            source_files_checked=len(observed),bytes_hashed=read_bytes,
            issue_kinds=dict(Counter(i['kind']for r in result_rows for i in r['independent_issues']))),
        policy=['All independent siblings inspected;unknown operations not executed.',
            '3-10means global diagnosis->shared code->aggregate validation passes,not per-feature micro-missions.',
            'Do not resume arithmetic25/unary edge as next isolated task;include in the complete execution repair bundle.',
            'No group credit from arity query,source integrity,importer success or missing known rejects.'])
    path=LAB/'evidence/core_c4_global_batch_diagnostic.json'
    if path.exists():
        raw=path.read_bytes();archive=LAB/'evidence/core4_receipts'/(hashlib.sha256(raw).hexdigest()+'.json')
        if not archive.exists():archive.write_bytes(raw)
    path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    integration=plan['implementation_packages']['mass_execution']['global_integration']
    integration.update(state='GLOBAL_BATCH_DIAGNOSIS_COLLECTED',latest_diagnostic=str(path),
        diagnostic_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),micro_mission_next_superseded=True,
        repair_families=families,pass_definition='All111diagnose ->shared connected implementation ->aggregate changed/current proof ->all complete groups;not oneoperator/test/session')
    plan['next_action']=('C4 GLOBAL:use all111 collected diagnostic at evidence/core_c4_global_batch_diagnostic.json. '
        'Merge shared execution/state/input/resource/renderer/material causes into connected repair bundles,then aggregate '
        'changed checks and publish every fully reviewed group together. Reuse unchanged current proofs;importer/context '
        'boundaries are not automatically missing runtime. Keep111baseline and'
        +str(p['baseline']['verified_capabilities'])+'accepted;onewriter/no subagents/one guardedheavyjob.')
    integration['next']=plan['next_action']
    routing=plan['implementation_packages'];mass=routing['mass_execution']
    # Old source-composition selection was10P1groups. Preserve its evidence,
    # but prevent an old helper from silently turning it into the active scope.
    if 'selected_groups'in mass:
        mass['legacy_source_selection']=dict(state='RETAINED_NOT_ACTIVE_WORK_QUEUE',
            groups=mass.pop('selected_groups'),bundle=mass.get('active_bundle'))
    mass.update(active_bundle='C4_GLOBAL_SHARED_REPAIR',active_groups=[r['id']for r in rows])
    previous=routing.get('active_bundle')
    if previous and previous.get('id')!='C4_GLOBAL_SHARED_REPAIR':
        history=routing.setdefault('bundle_history',[])
        if previous not in history:history.append(previous)
    routing['active_bundle']=dict(id='C4_GLOBAL_SHARED_REPAIR',state='COLLECT_ALL_SHARED_REPAIR_ACTIVE',
        groups=[r['id']for r in rows],diagnostic=str(path),next=plan['next_action'])
    routing['active_package_role']='Compatibility ownership pointer,NOTa sequential work-scope gate;all111active in global integration.'
    plan['latest_result_ru']=('Общий диагностический проход111групп использует текущий закреплённый source-профиль '
        +source_input.name+' и текущий native-компилятор. Ошибки импорта/контекста,реальные пробелы исполнения и '
        'недостающая приёмка разделены. Это не111runtimePASS. Закрыто'
        +str(p['baseline']['verified_capabilities'])+'/111;дальше общий подключённый пакет и массовая приёмка готовых групп.')
    temp=ledger_path.with_suffix('.json.tmp');temp.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temp.replace(ledger_path)
    render_views()
    return dict(status=receipt['status'],**receipt['counts'],families={k:len(v['groups'])for k,v in families.items()},new_verified=0)

def finish_work_queue():
    """Reconcile the CURRENT canonical queue,never resurrect source08/tasks.

    Owner assessments and explicit C4 deltas are authority. This operation
    grants no readiness and does not infer missing code from missing evidence.
    Preserve independent source boundaries,selected work and the active NEXT.
    """
    import copy,hashlib
    p,rows=read()
    path=LAB/'ledger.json';ledger=json.loads(path.read_bytes())
    plan=ledger['core_readiness_v1'];routing=plan['implementation_packages']
    old=routing.get('finish_work')
    need(old is not None,'FINISH_QUEUE_RETAINED_INPUT_REQUIRED')
    need(old['baseline']==len(rows)==p['baseline']['total_capabilities'],'FINISH_QUEUE_FROZEN_BASELINE')
    packages={v['id']:dict(id=v['id'],state='OPEN',groups=[],obligations=[])for v in old['packages']}
    need(set(packages)==set(routing['order']),'FINISH_QUEUE_OWNER_COVERAGE')
    previous={(v['group'],v['requirement']):v for pack in old['packages']for v in pack['obligations']}
    kept=set();created=0
    for row in rows:
        if row['status']=='VERIFIED':continue
        package=packages[row['implementation_package']];package['groups'].append(row['id'])
        for statement in row['owner_assessment']['remaining']:
            key=(row['id'],statement);kept.add(key)
            if key in previous:entry=copy.deepcopy(previous[key])
            else:
                created+=1
                entry=dict(group=row['id'],requirement=statement,
                    category='REVIEWED_REMAINDER_NOT_INFERRED_CODE_GAP',
                    note='Current owner assessment;no code/evidence completion inferred by this routing operation.',
                    owners=copy.deepcopy(row['owner_assessment']['owner']))
            package['obligations'].append(entry)
    removed=[dict(copy.deepcopy(v),routing_state='SUPERSEDED_CURRENT_ASSESSMENT_NOT_FEATURE_CREDIT')
        for key,v in previous.items()if key not in kept]
    queue=copy.deepcopy(old)
    for item in packages.values():
        if not item['groups']:item['state']='COMPLETE'
    queue.update(packages=list(packages.values()),
        verified=sum(r['status']=='VERIFIED'for r in rows),
        open_groups=sum(r['status']!='VERIFIED'for r in rows),
        status='RECONCILED_CURRENT_OWNER_QUEUE_NOT_RUNTIME_ACCEPTANCE')
    queue['counts']=dict(queue.get('counts',{}),
        open_ownership_packages=sum(bool(v['groups'])for v in packages.values()),
        retained_obligations=sum(len(v['obligations'])for v in packages.values()))
    old_bytes=json.dumps(old,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    digest=hashlib.sha256(old_bytes).hexdigest()
    history=queue.setdefault('reconciliation_history',[])
    if removed or created or queue['verified']!=old['verified']:
        archive=LAB/'evidence/core4_receipts'/('finish_queue_'+digest+'.json')
        archive.parent.mkdir(parents=True,exist_ok=True)
        if archive.exists():need(archive.read_bytes()==old_bytes,'FINISH_QUEUE_ARCHIVE_COLLISION')
        else:archive.write_bytes(old_bytes)
        history.append(dict(previous_queue=str(archive),sha256=digest,
            superseded_obligations=removed,new_current_statements=created,
            source_boundaries_recomputed=False,whole_group_credit=0))
    queue['reconciliation_scope']='Current reviewed owner remainder only;no source export/audit/old compiler8 snapshot,stage reset,scope change or readiness credit.'
    routing['finish_work']=queue
    # Do not modify active_stage,NEXT,accepted counts,package selection or other
    # active packets. A routing helper cannot silently replace the mission.
    temporary=path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(path)
    render_views()
    return dict(status=queue['status'],verified=queue['verified'],open_groups=queue['open_groups'],
        superseded_obligations=len(removed),new_current_statements=created,whole_group_credit=0,
        source_boundaries_recomputed=False)

def collect_batch(receipts=()):
    """One collect-all view of the SAME frozen queue and available proofs.

    This is dependency/evidence diagnosis, NOT execution of 111 runtime cases.
    Exact duplicate requirements share one repair bucket; no semantic merging,
    acceptance, source edit, build, device job, or routing mutation occurs here.
    Missing whole proofs remain UNAVAILABLE even when scoped GPU tests passed.
    """
    import hashlib
    from collections import Counter
    plan,rows=read();routing=plan['implementation_packages']
    hashes={};failures=[];groups=[];buckets={};candidates={}
    def digest(path):
        path=Path(path).resolve()
        if path not in hashes:
            value=hashlib.sha256()
            with path.open('rb') as stream:
                for block in iter(lambda:stream.read(65536),b''):value.update(block)
            hashes[path]=value.hexdigest()
        return hashes[path]
    def failed(owner,reason,state,expected,actual):
        failures.append(dict(OWNER=owner,REASON_CODE=reason,INPUT_STATE=state,
            EXPECTED=expected,ACTUAL=actual,ACTION_TAKEN='continue independent groups;no readiness credit'))
    # Validate all supplied candidates, not merely the first failed review.
    for path in receipts:
        try:
            row,proof,raw,path=_validate_group(path,rows)
            need(row['id']not in candidates,'CORE5_GROUP_DUPLICATE_CAPABILITY')
            candidates[row['id']]=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        except (ValueError,KeyError,TypeError,StopIteration,OSError) as error:
            failed('CORE_C4_WHOLE_REVIEW','WHOLE_REVIEW_REJECTED',str(path),
                'all frozen facets and current pinned ordinary target',str(error))
    for row in rows:
        identity=row['id'];assessment=row['owner_assessment']
        item=dict(id=identity,owner=row['implementation_package'],registry_status=row['status'],
            frozen_scope_sha256=hashlib.sha256(json.dumps(
                {k:row[k]for k in('id','source_commit','variants','acceptance')},
                sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            members=len(row['variants']),requirements=[],sources=[],
            runtime_execution='NOT_RUN_BY_THIS_DIAGNOSTIC')
        for source in assessment['source_refs']:
            path=(ROOT/source['path']).resolve()
            try:item['sources'].append(dict(path=str(path),sha256=digest(path)))
            except OSError as error:
                failed(identity,'SOURCE_UNAVAILABLE',str(path),'current owner source',type(error).__name__)
                item['sources'].append(dict(path=str(path),state='UNAVAILABLE'))
        for requirement in assessment.get('remaining',[]):
            # No keyword-based inference of missing code: the reviewed original
            # text remains authority, including repeated conditional obligations.
            key=hashlib.sha256(requirement.encode()).hexdigest()
            item['requirements'].append(key)
            bucket=buckets.setdefault(key,dict(id=key,requirement=requirement,
                classification='REVIEWED_REMAINDER_NOT_AUTOMATIC_CODE_GAP',groups=[],owners=[]))
            if identity not in bucket['groups']:bucket['groups'].append(identity)
            if item['owner']not in bucket['owners']:bucket['owners'].append(item['owner'])
        if row['status']=='VERIFIED':
            acceptance=row.get('whole_group_acceptance',{})
            item['proof_state']='RETAINED_ACCEPTANCE_NOT_FRESH_RUNTIME'
            try:
                path=Path(acceptance['path'])
                need(digest(path)==acceptance['sha256'],'RETAINED_PROOF_HASH_MISMATCH')
                proof=json.loads(path.read_bytes())
                need(proof['capability_id']==identity,'RETAINED_PROOF_WRONG_GROUP')
                need(proof['frozen_scope']=={k:row[k]for k in('id','source_commit','variants','acceptance')},
                    'RETAINED_PROOF_SCOPE_MISMATCH')
                changed=[];missing=[]
                for name,pin in proof['source_pins'].items():
                    try:
                        if digest(name)!=pin:changed.append(name)
                    except OSError:missing.append(name)
                item['retained_dependency_review']=dict(changed=changed,unavailable=missing)
                if changed or missing:item['proof_state']='RETAINED_ACCEPTANCE_DEPENDENCY_REVIEW_REQUIRED'
                for evidence in proof['evidence_files']:
                    need(digest(evidence['path'])==evidence['sha256'],'RETAINED_EVIDENCE_HASH_MISMATCH')
            except (ValueError,KeyError,TypeError,OSError) as error:
                item['proof_state']='RETAINED_ACCEPTANCE_EVIDENCE_UNAVAILABLE'
                failed(identity,'RETAINED_PROOF_REVIEW_REQUIRED',acceptance,
                    'retained immutable proof and evidence match hashes',str(error))
        elif identity in candidates:
            item['proof_state']='WHOLE_REVIEW_VALIDATED_NOT_PUBLISHED'
            item['candidate']=candidates[identity]
        else:item['proof_state']='UNAVAILABLE_CURRENT_WHOLE_GROUP_PROOF'
        groups.append(item)
    slices={}
    for package in routing['packages']:
        for entry in package.get('scoped_implementation_receipts',[]):
            key=entry['path'];item=slices.setdefault(key,dict(path=key,owners=[],
                scope='PARTIAL_SLICE_NOT_WHOLE_GROUP',whole_group_credit=0))
            item['owners'].append(package['id'])
            try:need(digest(key)==entry['sha256'],'PARTIAL_RECEIPT_HASH_MISMATCH')
            except (ValueError,OSError) as error:
                item['state']='EVIDENCE_UNAVAILABLE'
                failed(package['id'],'PARTIAL_RECEIPT_REVIEW_REQUIRED',key,'retained receipt hash',str(error))
            else:item.setdefault('state','RETAINED_HASH_MATCH_NOT_FRESH_RUNTIME')
    result=dict(status='COLLECT_ALL_DIAGNOSIS_NOT_RUNTIME_PASS',
        owner='CORE_C4',baseline=len(rows),verified=plan['baseline']['verified_capabilities'],
        whole_group_credit=0,registry_modified=False,runtime_cases_executed=0,
        counts=dict(groups=len(groups),requirements=sum(len(g['requirements'])for g in groups),
            exact_requirement_buckets=len(buckets),proof_states=dict(Counter(g['proof_state']for g in groups)),
            independent_failures=len(failures)),groups=groups,
        shared_repairs=sorted(buckets.values(),key=lambda b:(-len(b['groups']),b['id'])),
        retained_partial_receipts=list(slices.values()),independent_failures=failures,
        next_action='Shared code bundle from current owner queue;one affected runtime aggregate, then record-groups for every whole-ready review. Missing cases are UNAVAILABLE,not PASS.')
    target=LAB/'evidence/core_c4_collect_all_latest.json'
    temporary=target.with_suffix('.json.tmp');temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');temporary.replace(target)
    return dict(status=result['status'],baseline=result['baseline'],verified=result['verified'],
        whole_group_credit=0,runtime_cases_executed=0,counts=result['counts'],report=str(target))

def record_partial(path,package_id,next_action,result_ru):
    """Attach a verified scoped C4 delta to the SAME queue,no fake group count."""
    p,rows=read();need(p['active_stage']=='C4','CORE5_RECORD_C4_ONLY')
    path=Path(path).resolve();need(path.parent==(LAB/'evidence').resolve(),'CORE5_RECORD_RECEIPT_SCOPE')
    receipt=json.loads(path.read_bytes())
    need(receipt['status']=='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF'and receipt['whole_group_credit']==0,'CORE5_RECORD_PARTIAL_SCOPE')
    import hashlib
    for name,change in receipt['changed_sources'].items():
        need(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==change['after_sha256'],'CORE5_RECORD_SOURCE_DRIFT')
    need(all(r['documentation']['state']=='REVIEWED_CURRENT_SOURCE_REFERENCE_NOT_FEATURE_ACCEPTANCE'for r in rows),'CORE5_RECORD_CURRENT_DOCS_REQUIRED')
    checks=json.loads((LAB/'evidence/core_c4_reference_checks.json').read_bytes())
    need(checks['cards']==len(rows),'CORE5_RECORD_DOC_COVERAGE')
    need(next_action.startswith('C4 ')and len(result_ru)<=1800,'CORE5_RECORD_NEXT_SCOPE')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    routing=plan['implementation_packages']
    declared={v['id']:v for v in routing['packages']}
    if package_id is None:
        updates=receipt.get('capability_updates',{})
        need(updates and set(updates)<={v['id']for v in rows},'CORE5_RECORD_EXPLICIT_SHARED_GROUPS_REQUIRED')
        selected=[]
        for row in rows:
            if row['id']not in updates:continue
            owner=row['implementation_package']
            need(owner in declared and row['id']in declared[owner]['primary_capabilities'],'CORE5_RECORD_SHARED_OWNER_MISMATCH')
            if owner not in selected:selected.append(owner)
    else:
        need(routing['active_package']==package_id,'CORE5_RECORD_SELECTED_PACKAGE_ONLY');selected=[package_id]
    # Validate every independent owner before publishing any partial routing.
    for owner in selected:need(declared[owner]['state']in('QUEUED','IN_PROGRESS'),'CORE5_RECORD_PACKAGE_NOT_ACTIVE')
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    immutable=LAB/'evidence/core4_receipts'/ (digest+'.json');immutable.parent.mkdir(parents=True,exist_ok=True)
    raw=path.read_bytes()
    if immutable.exists():need(immutable.read_bytes()==raw,'CORE5_RECORD_IMMUTABLE_COLLISION')
    else:immutable.write_bytes(raw)
    entry=dict(path=str(immutable),source_receipt=str(path),sha256=digest,
        scope='PARTIAL_SLICE_NOT_WHOLE_PACKAGE_OR_CAPABILITY_ACCEPTANCE')
    for owner in selected:
        package=declared[owner];package['state']='IN_PROGRESS'
        slices=package.setdefault('scoped_implementation_receipts',[])
        previous=next((s for s in slices if s.get('source_receipt',s['path'])==str(path)),None)
        if previous is None:slices.append(dict(entry))
        elif previous['sha256']!=digest:
            history=previous.get('superseded_revisions',[])
            history.append({key:value for key,value in previous.items()if key!='superseded_revisions'})
            previous.clear();previous.update(entry,superseded_revisions=history)
    plan.update(next_action=next_action,latest_result_ru=result_ru)
    temporary=ledger_path.with_suffix('.json.tmp');temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(ledger_path)
    return render_views()

def _validate_group(path,rows):
    """Read-only proof validation shared by single and collect-all publication.

    Does not execute tests,change routing,or reinterpret an agent's semantic
    review. Every original facet and actual ordinary consumer remains required.
    """
    import hashlib
    path=Path(path).resolve();need(path.parent==(LAB/'evidence').resolve(),'CORE5_GROUP_RECEIPT_SCOPE')
    raw=path.read_bytes();proof=json.loads(raw)
    need(proof['status']=='CORE_C4_WHOLE_GROUP_REVIEWED' and proof['whole_group_credit']==1,'CORE5_GROUP_NOT_PARTIAL')
    row=next(r for r in rows if r['id']==proof['capability_id'])
    frozen={key:row[key]for key in ('id','source_commit','variants','acceptance')}
    need(proof['frozen_scope']==frozen,'CORE5_GROUP_NO_SCOPE_REDUCTION')
    need(not proof['remaining_required'] and proof['semantic_review_ru'],'CORE5_GROUP_UNFINISHED')
    members=proof['member_requirements']
    need({m['identity']for m in members}=={v['identity']for v in row['variants']}
        and len(members)==len(row['variants']),'CORE5_GROUP_ALL_SOURCE_MEMBERS')
    for m in members:
        need(all(m.get(k)for k in ('types','arity','semantics','edges','source_authority','target_evidence')),'CORE5_GROUP_MEMBER_FACETS')
    need(all(proof['shared_requirements'].get(k)for k in
        ('ordinary_consumer','resources','time_space','lifetime_restore','error_behavior','conditional_facets')),'CORE5_GROUP_SHARED_OBLIGATIONS')
    need({str((ROOT/r['path']).resolve())for r in row['owner_assessment']['source_refs']}
        <=set(proof['source_pins']),'CORE5_GROUP_SOURCE_PINS')
    for name,digest in proof['source_pins'].items():
        need(hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,'CORE5_GROUP_SOURCE_DRIFT:'+name)
    evidence=proof['evidence_files'];need(evidence,'CORE5_GROUP_EVIDENCE_REQUIRED')
    for entry in evidence:
        file=Path(entry['path']);need(hashlib.sha256(file.read_bytes()).hexdigest()==entry['sha256'],'CORE5_GROUP_EVIDENCE_DRIFT')
        if entry.get('required_status'):
            need(json.loads(file.read_bytes())['status']==entry['required_status'],'CORE5_GROUP_EVIDENCE_NOT_PASS')
    need(proof['ordinary_target']['main_component_connected'] and proof['ordinary_target']['default_native_provider_connected']
        and proof['ordinary_target']['renderer_material_evidence_scope'],'CORE5_GROUP_ORDINARY_TARGET')
    main_path=proof['ordinary_target']['native_receipt']
    need(main_path in {e['path']for e in evidence},'CORE5_GROUP_TARGET_NOT_PINNED')
    target=json.loads(Path(main_path).read_bytes())
    need(target['status']=='PASS' and target['main_component_connected'] and target['default_native_provider_connected']
        and target['canonical_publication_restore'] and target['restored_document_gpu_executed'],'CORE5_GROUP_TARGET_NOT_EXECUTED')
    return row,proof,raw,path

def record_groups(paths,next_action,result_ru,package_id=None):
    """Validate ALL independent reviews,then publish the complete ready batch.

    One bad receipt prevents publication;it does not hide failures of siblings.
    This is not automatic acceptance from tests. Only complete agent-reviewed
    original groups can enter;missing variants cannot be waived for a percent.
    Multiple ownership packages share one publication,not repeated pointer
    switches or111-view regeneration per accepted group.
    """
    import hashlib
    p,rows=read();need(p['active_stage']=='C4','CORE5_GROUP_C4_ONLY')
    need(paths and len(paths)<=111,'CORE5_GROUP_BATCH_SIZE')
    need(next_action.startswith('C4 ')and len(result_ru)<=1800,'CORE5_GROUP_NEXT')
    need(len({str(Path(v).resolve())for v in paths})==len(paths),'CORE5_GROUP_DUPLICATE_RECEIPT')
    declared_owners={v['id']:v for v in p['implementation_packages']['packages']}
    validated=[];errors=[]
    for path in paths:
        try:
            checked=_validate_group(path,rows);row=checked[0];owner=row['implementation_package']
            need(owner in declared_owners and row['id']in declared_owners[owner]['primary_capabilities'],
                'CORE5_GROUP_WRONG_OWNER_PACKAGE')
            need(package_id is None or owner==package_id,'CORE5_GROUP_WRONG_OWNER_PACKAGE')
            validated.append(checked)
        except (ValueError,KeyError,OSError,StopIteration,TypeError) as error:
            errors.append(dict(OWNER='VFX_CORE_GROUP_PUBLICATION',REASON_CODE='WHOLE_GROUP_PROOF_REJECTED',
                INPUT_STATE=Path(path).name,EXPECTED='complete original facets and pinned source/ordinary GPU proof',
                ACTUAL=str(error)[:480],ACTION_TAKEN='continue independent reviews;publish no group from this batch'))
    if errors:
        error=ValueError('CORE5_GROUP_BATCH_REJECTED:'+json.dumps(errors,ensure_ascii=False))
        error.receipts=errors
        raise error
    need(len({r['id']for r,_,_,_ in validated})==len(validated),'CORE5_GROUP_DUPLICATE_CAPABILITY')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_bytes());plan=ledger['core_readiness_v1']
    route=plan['implementation_packages']
    if package_id is not None:need(route['active_package']==package_id,'CORE5_GROUP_PACKAGE')
    owners={v['id']:v for v in route['packages']}
    for row,proof,raw,path in validated:
        owner=row['implementation_package']
        need(package_id is None or owner==package_id,'CORE5_GROUP_WRONG_OWNER_PACKAGE')
        need(owner in owners and row['id']in owners[owner]['primary_capabilities'],'CORE5_GROUP_WRONG_OWNER_PACKAGE')
        # Archive all validated reviews before changing either current truth.
        digest=hashlib.sha256(raw).hexdigest();immutable=LAB/'evidence/core4_receipts'/(digest+'.json')
        if immutable.exists():need(immutable.read_bytes()==raw,'CORE5_GROUP_IMMUTABLE_COLLISION')
        else:immutable.write_bytes(raw)
        acceptance=dict(path=str(immutable),sha256=digest,scope='WHOLE_FROZEN_GROUP_NOT_WHOLE_CORE_OR_C5_VISUAL_ACCEPTANCE')
        assessment=row['owner_assessment']
        if row['status']!='VERIFIED':
            assessment['previous_remaining_before_whole_group_review']=assessment['remaining']
        row.update(status='VERIFIED',whole_group_acceptance=acceptance)
        assessment.update(remaining=[],reviewed_finding=proof['semantic_review_ru'],review_state='WHOLE_GROUP_SOURCE_AND_ORDINARY_TARGET_REVIEWED')
        if not any(e['path']==str(immutable)for e in assessment['retained_evidence']):
            assessment['retained_evidence'].append(dict(path=str(immutable),scope=proof['semantic_review_ru']))
        owners[owner].setdefault('whole_group_receipts',{})[row['id']]=acceptance
    plan['baseline']['verified_capabilities']=sum(r['status']=='VERIFIED'for r in rows)
    plan.update(next_action=next_action,latest_result_ru=result_ru)
    # Keep the existing derived finish queue current without rebuilding old
    # source08 profiles or changing its frozen original obligations.
    finish=route.get('finish_work')
    if finish is not None:
        finish['verified']=plan['baseline']['verified_capabilities'];finish['open_groups']=len(rows)-finish['verified']
        accepted={r['id']for r in rows if r['status']=='VERIFIED'}
        for package in finish.get('packages',[]):
            package['groups']=[g for g in package['groups']if g not in accepted]
            package['obligations']=[o for o in package['obligations']if o['group']not in accepted]
        if 'counts'in finish:
            finish['counts']['retained_obligations']=sum(len(v['obligations'])for v in finish['packages'])
            finish['counts']['open_ownership_packages']=sum(bool(v['groups'])for v in finish['packages'])
    registry=Path(plan['canonical_registry']);temporary=registry.with_suffix('.jsonl.tmp')
    temporary.write_text(''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n'for r in rows));temporary.replace(registry)
    temporary=ledger_path.with_suffix('.json.tmp');temporary.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n');temporary.replace(ledger_path)
    return render_views()

def record_group(path,package_id,next_action,result_ru):
    return record_groups([path],next_action,result_ru,package_id)
def telegram(stage_id=None):
    # Existing authenticated helper is used normally;never read/display token
    # files manually or print network exception URLs/responses.
    from send_telegram_report import load_telegram_config
    from urllib import request,parse
    p,rows=read();receipt_path=Path(p['notifications']['receipts']);old=[]
    if receipt_path.is_file():old=[json.loads(line) for line in receipt_path.read_text().splitlines() if line.strip()]
    if stage_id:
        need(stage_id in ['C1','C2','C3','C4','C5'],'CORE5_NOTIFY_STAGE')
        stage=next(s for s in p['stages'] if s['id']==stage_id)
        need(stage['state']=='COMPLETE' and stage.get('result_ru'),'CORE5_NOTIFY_ONLY_COMPLETE_STAGE')
        prior=[r for r in old if r.get('stage')==stage_id and r['status'] in ('SEND_ATTEMPT','DELIVERY_UNKNOWN','SENT')]
        if prior:
            return dict(status='ALREADY_SENT' if prior[-1]['status']=='SENT' else 'DELIVERY_UNCERTAIN_NO_AUTOMATIC_RETRY',stage=stage_id)
        text=f"SOLUM VFX · этап{stage_id[1:]}/5 завершён\n\n"+stage['result_ru']
        need(len(text)<=1800,'CORE5_NOTIFY_PLAIN_SHORT_REPORT')
    c=load_telegram_config();base='https://api.telegram.org/bot'+parse.quote(c['TELEGRAM_BOT_TOKEN'],safe='')+'/'
    chat=c['TELEGRAM_CHAT_ID']
    def call(method,data,timeout):
        req=request.Request(base+method,data=parse.urlencode(data).encode())
        with request.urlopen(req,timeout=timeout) as stream:return json.load(stream)
    answer=call('getChat',{'chat_id':chat},15)
    need(answer.get('ok') and answer['result']['type']=='private'
        and str(answer['result']['id'])==str(chat),'CORE5_PRIVATE_RECIPIENT_REQUIRED')
    if not stage_id:return dict(status='PRIVATE_CHANNEL_VERIFIED',message_sent=False)
    def append(status,**fields):
        entry=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=stage_id,status=status,**fields)
        with receipt_path.open('a') as stream:stream.write(json.dumps(entry,ensure_ascii=False)+'\n')
    append('SEND_ATTEMPT',private_verified=True)
    try:
        result=call('sendMessage',{'chat_id':chat,'text':text,'disable_web_page_preview':'true'},20)
        need(result.get('ok'),'CORE5_TELEGRAM_SEND_REJECTED')
        append('SENT',message_id=result['result']['message_id'],private_verified=True)
        return dict(status='SENT',stage=stage_id)
    except Exception:
        append('DELIVERY_UNKNOWN',action='NO_AUTOMATIC_RETRY_OR_FALSE_SENT_CLAIM');raise
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('check','views','channel','notify','record-partial','record-group','record-groups','collect-batch','mass-frontier','global-integration','diagnose-batch','finish-work'));p.add_argument('--stage')
    p.add_argument('--native',default=str(ROOT/'_work/vfx_stage_compiler_native_23'))
    p.add_argument('--source-admission',type=Path,help='Pinned current source admission;default resolves the single existing ledger pin')
    p.add_argument('--receipt',type=Path);p.add_argument('--package');p.add_argument('--next');p.add_argument('--result-ru')
    p.add_argument('--receipts',type=Path,nargs='+',help='Complete whole-group reviews from any of the existing ownership packages')
    a=p.parse_args()
    if a.action=='views':result=render_views()
    elif a.action=='collect-batch':result=collect_batch(a.receipts or ())
    elif a.action=='finish-work':result=finish_work_queue()
    # Routing aliases cannot restore a superseded narrow NEXT or reset proofs.
    elif a.action in('mass-frontier','global-integration'):result=diagnose_batch(a.native,a.source_admission)
    elif a.action=='diagnose-batch':result=diagnose_batch(a.native,a.source_admission)
    elif a.action=='check':
        plan,rows=read();result=dict(status='PASS',active_stage=plan['active_stage'],
            catalogue_rows=len(rows),baseline_state=plan['baseline']['state'])
    elif a.action=='record-partial':result=record_partial(a.receipt,a.package,a.next,a.result_ru)
    elif a.action=='record-group':result=record_group(a.receipt,a.package,a.next,a.result_ru)
    elif a.action=='record-groups':result=record_groups(a.receipts,a.next,a.result_ru)
    else:result=telegram(a.stage if a.action=='notify' else None)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps(dict(status='FAILED',owner='CORE5_WORKFLOW',reason_code=type(error).__name__,
            **({'independent_failures':error.receipts}if hasattr(error,'receipts')else{}),
            action='preserve state;no secrets/network URLs or automatic message retry')));raise SystemExit(1)
