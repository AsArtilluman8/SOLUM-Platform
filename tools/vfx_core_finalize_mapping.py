"""C2 aggregate source/caller/owner map closure,not engine readiness.

Dependency propagation is explicitly SUPPORT_ONLY,not another way to count
an importer/parser as an implemented runtime capability.
"""
import collections,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,DOWNLOAD,read,need
def render_code_map(groups,code_path,important_findings,current=False):
    """Read-only view of the existing map;does not redo C2 or grant credit."""
    counts=collections.Counter(g['status']for g in groups)
    if current:
        important_findings=[('Ordinary stage preflight and default native C++ compiler provider now exist;phone in-process API/save/reopen/main-GPU proof PASS. APK/compiler-library packaging still unverified.'
            if finding.startswith('Ordinary stage preflight exists;')and any('authored_default_provider'in g['owner_assessment']['owner']for g in groups)else finding)for finding in important_findings]
    current_source_files=sum(1 for line in Path(code_path).read_text().splitlines()if line.strip())
    lines=['SOLUM VFX — СВЕРКА КОДА'+(' / ТЕКУЩИЕ ДОПОЛНЕНИЯ C4'if current else' / ЭТАП2'),
        f'{len(groups)}/{len(groups)} групп сопоставлены с существующим кодом,входами,вызовами и ограничениями.',
        f"{counts['CODE_ONLY']} групп имеют частичные механизмы;у{counts['GAP']} зафиксирован пробел обычного пути.",
        f"{counts['VERIFIED']} групп подтверждены целиком. Это НЕ означает,что остального готового кода нет.",
        'Обратная карта C2:173файла;текущая карта с явными C4добавлениями:'+str(current_source_files)+'. Полностью одинаковых файлов в исходной выборке:0;это не доказательство отсутствия всех семантических дублей.',
        'Ни один файл не удалён. Найденный caller не доказывает исполнение.',
        '', 'ВАЖНО НЕ ПИСАТЬ ПОВТОРНО',*important_findings,'','КАРТА ВОЗМОЖНОСТЕЙ']
    for group in groups:
        a=group['owner_assessment'];lines+=['',group['id']+' — '+group['definition_ru'],
            'Статус:'+group['status'],a['reviewed_finding'],'Точные места:']
        lines += [f"  {ref['path']}:{ref['line']}"for ref in a['source_refs']]
    lines+=['','МАШИННАЯ КАРТА И ДОКАЗАТЕЛЬСТВА',str(LAB/'core_capabilities.jsonl'),str(code_path),str(LAB/'evidence/core_c2_mapping_closure.json'),
        'Текущий этап:C4общие пакеты ядра;C1-C3не повторять.'if current else'Следующий этап:C3понятный справочник. Затем C4общие пакеты ядра.']
    (DOWNLOAD/'CORE_CODE_MAP_RU.txt').write_text('\n'.join(lines)+'\n')

def main():
    p,groups=read();need(p['active_stage']=='C2','C2_FINALIZE_ONLY')
    reverse=json.loads((LAB/'evidence/core_c2_reverse_closure.json').read_text())
    code_path=LAB/'core_code_inventory_review.jsonl';code=list(map(json.loads,code_path.open()));by_path={r['path']:r for r in code}
    need(len(code)==reverse['source_files']==reverse['classified']==173,'C2_REVERSE_SCOPE_CHANGED_REVIEW_REQUIRED')
    need(len(groups)==111 and all(g.get('owner_assessment') for g in groups),'C2_ALL_CAPABILITIES_ASSESSED')
    hashes={};markers=0
    for row in code:
        need(row['status']=='ROLE_AND_CONSUMER_CLASSIFIED_NOT_RUNTIME_PARITY','C2_UNCLASSIFIED_CODE:'+row['path'])
        data=(ROOT/row['path']).read_bytes();sha=hashlib.sha256(data).hexdigest();need(sha==row['sha256'],'C2_CODE_CHANGED:'+row['path']);hashes[row['path']]=sha
    for group in groups:
        assessment=group['owner_assessment'];need(assessment['remaining'] and assessment['source_refs'] and assessment['reviewed_finding'],'C2_MISSING_MEANING:'+group['id'])
        need(assessment['acceptance_credit']==0 and not assessment['all_source_members_implemented'],'C2_NO_FAKE_RUNTIME_PROOF')
        for ref in assessment['source_refs']:
            need(ref['path']in hashes and hashes[ref['path']]==ref['sha256'],'C2_STALE_CAPABILITY_SOURCE:'+group['id'])
            text=(ROOT/ref['path']).read_text();need(ref['marker']in text,'C2_SOURCE_MARKER_CHANGED');markers+=1
        assessment['owner_scope']='Existing owner/dependency interfaces. GAP rows require extending these owners;the listed dependencies are not an implemented missing feature.'
        assessment['closure_queue']='C4_SHARED_CORE_PACKAGES_AFTER_C3_REFERENCE'
    direct={r['path']:set(r['capabilities']) for r in code};support={s:set(v) for s,v in direct.items()}
    # A dependency inherits a relation to its known caller's feature scope,
    # never implementation status. Disconnected helpers retain explicit state.
    for _ in range(len(code)):
        changed=False
        for row in code:
            target=row['path'];before=len(support[target])
            for caller in row['consumer_references']:
                if caller['path']in support:support[target]|=support[caller['path']]
            changed|=len(support[target])!=before
        if not changed:break
    else:raise ValueError('C2_DEPENDENCY_RELATION_DID_NOT_CONVERGE')
    for row in code:
        source=row['path'];row['direct_capabilities']=sorted(direct[source]);row['dependency_capabilities']=sorted(support[source]-direct[source])
        role=row['role']
        if 'DEFERRED' in role:relation='DEFERRED_STUDIO_TOOL_NOT_CORE_IMPLEMENTATION'
        elif 'TEST_ONLY' in role:relation='SCOPED_TEST_NOT_RUNTIME_IMPLEMENTATION'
        elif direct[source]:relation='REVIEWED_CAPABILITY_SOURCE_WITH_EXPLICIT_PROFILE_LIMITS'
        elif support[source]:relation='SUPPORT_DEPENDENCY_NOT_INDEPENDENT_IMPLEMENTATION'
        else:relation='DECLARED_HELPER_OR_EXTERNAL_API_NO_CORE_ROUTE_PROVEN'
        row['core_relationship']=relation;row['implementation_credit']=0
    for path,rows in ((code_path,code),(Path(p['canonical_registry']),groups)):
        temp=path.with_suffix('.jsonl.tmp')
        with temp.open('w')as stream:
            for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
        temp.replace(path)
    counts=dict(collections.Counter(g['status']for g in groups));need(counts=={'CODE_ONLY':93,'GAP':18},'C2_STATUS_REVIEW_REQUIRED')
    receipt=dict(owner='CORE5_C2_ACTUAL_CODE_MAPPING',status='SOURCE_MAPPING_STAGE_PASS_NOT_IMPLEMENTATION_OR_VISUAL_PASS',
        assessed_capabilities=111,total_capabilities=111,capability_states=counts,whole_groups_verified=0,
        classified_source_files=len(code),validated_source_hashes=len(hashes),validated_capability_source_markers=markers,
        reverse_map='core_code_inventory_review.jsonl',capability_map='core_capabilities.jsonl',
        reverse_receipt='evidence/core_c2_reverse_closure.json',semantic_overlap='evidence/core_c2_reverse_role_review.json',
        exact_byte_duplicate_groups=reverse['exact_byte_duplicate_groups'],
        no_static_consumer=reverse['no_static_consumer'],
        important_findings=['Ordinary stage preflight exists;old CPU-only-preflight TODO is stale. Main trusted compiler provider remains uninjected',
            'DepthFade,source distortion and native ribbon/surface math already exist;ordinary/profile/provider closure is narrower',
            'Finite native ConstructionCompiler and PathResource CLIs already exist;not every cold producer is Python',
            'Java admission/transport is not duplicate native simulation,but real legacy Java evaluation/scheduling remains',
            'No byte-identical duplicate files found in this scope;semantic overlap is classified with an explicit C4consolidation plan,not declared all clean'],
        readiness_interpretation='93CODE_ONLY means some relevant mechanisms exist,not93complete groups;18GAPs are concrete ordinary-profile/provider/admission gaps,not absence of all underlying building blocks',
        unresolved_scope='Runtime/parity/all named source variants,unproved static route consumers,native migration and final quality remain C4/C5. Missing proof is not PASS.',
        next='C3 usable TXT reference for all111groups,using actual entrypoints/profiles and explicit unsupported cases;then C4shared repairs,not C1rediscovery')
    (LAB/'evidence/core_c2_mapping_closure.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    render_code_map(groups,code_path,receipt['important_findings'])
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_text());plan=ledger['core_readiness_v1']
    plan['stages'][1].update(state='COMPLETE',result_ru='Сверил все111групп с кодом SOLUM и разобрал роли173файлов. В93группах уже есть частичные механизмы,у18нашёл конкретный пробел обычного пути. Это не111готовых возможностей. Полностью одинаковых файлов в этой выборке0;старые и перекрывающиеся пути отмечены,ничего не удалял. Уже существующие DepthFade,искажение,следы и native-подготовку заново писать не нужно. Дальше — понятный справочник,затем доработка пробелов.')
    plan['stages'][2]['state']='IN_PROGRESS';plan['active_stage']='C3';plan['completed_stages']=2
    plan['next_action']='C3:document all111frozen capability groups from actual current owner/source/profile assessments,not invented API. Give RU TXT purpose/use/inputs/outputs/units/space/time/params/actual example/entrypoint/limits/status/proof;GAP rows explicitly unavailable. Reuse retained real fixtures/entrypoints,not new engine/UI/ML work. C2mapping/source role closure complete;do not repeat C1/C2audits.'
    ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k]for k in ('status','assessed_capabilities','classified_source_files','capability_states','whole_groups_verified')}))
if __name__=='__main__':main()
