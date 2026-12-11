"""Freeze the explicitly reviewed CORE5 C1 scope, not SOLUM readiness.

This command is a phase-boundary tool, not an automatic completeness oracle.
All source members remain mandatory; grouping never certifies behavior.
"""
import argparse,collections,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,RUNTIME,DOWNLOAD,read,need
from vfx_core_catalog import COMMIT,identity
from vfx_core_semantic_groups import DEFINITIONS

def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--freeze-reviewed',action='store_true',required=True);parser.parse_args()
    p,_=read();need(p['active_stage']=='C1' and p['baseline']['state']=='NOT_FROZEN','FREEZE_C1_ONLY')
    closure=json.loads((LAB/'evidence/core_c1_source_closure_review.json').read_text())
    need(not closure['unclassified'] and closure['raw_rows']==closure['joined_or_excluded'],'C1_NO_UNCLASSIFIED_SOURCES')
    raw=list(map(json.loads,Path(p['source_inventory']).open()))
    coverage=list(map(json.loads,(LAB/'core_source_coverage_review.jsonl').open()))
    need(len({r['source'] for r in coverage})==len(raw) and {r['source'] for r in coverage}=={r['id'] for r in raw},'C1_EXACT_SOURCE_COVERAGE')
    groups={r['identity']:r for r in map(json.loads,(LAB/'core_capabilities_source_review.jsonl').open())}
    semantic=json.loads((LAB/'evidence/core_c1_semantic_group_draft.json').read_text())
    need(len(semantic['decisions'])==semantic['input_candidates']==1534,'C1_CANDIDATE_DISPOSITIONS')
    classes=json.loads((RUNTIME/'SOLUM_VFX_NIAGARA51_CALLABLE_CANDIDATES.json').read_text())
    need(classes['source_commit']==COMMIT,'C1_CLASS_VERSION')
    class_receipts=[]
    for cls in classes['data_interface_class_reconciliation']:
        providers=cls['callable_body_providers']
        need(cls['abstract'] or providers,'C1_CONCRETE_CLASS_WITHOUT_PROVIDER:'+cls['owner'])
        class_receipts.append(dict(owner=cls['owner'],abstract=cls['abstract'],inheritance=cls['inheritance_chain'],
            providers=providers,template_binding=cls.get('template_proxy_binding'),
            status='ENUMERATION_REVIEWED_PLATFORM_SIGNATURE_AND_BEHAVIOR_NOT_CERTIFIED'))
    need(len(class_receipts)==68,'C1_CLASS_CLOSURE_CHANGED_REVIEW_REQUIRED')
    # Material/presentation are external dependencies of Niagara,not extra
    # Niagara renderers or a request to port the entire Unreal renderer.
    cache=RUNTIME/'stage2_ue_source'/COMMIT
    specs=[
        ('material_surface','Engine/Source/Runtime/Engine/Classes/Materials/Material.h',('MaterialDomain','BlendMode'),
            'VFX material domain,blend/opacity/emissive/normal/shading and geometry-offset channels;not all Unreal surface systems'),
        ('surface_decals','Engine/Source/Runtime/Engine/Classes/Materials/Material.h',('MD_DeferredDecal','EDecalBlendMode'),
            'Surface/decal effect output and receiver contract;external material/component representation,not sixth Niagara renderer'),
        ('material_depth','Engine/Source/Runtime/Engine/Private/Materials/MaterialExpressions.cpp',('UMaterialExpressionDepthFade::Compile','65500.f'),
            'DepthFade inputs scene/pixel depth and fade distance,including source ES3_1 depth-limit branch;scene data supplied externally'),
        ('material_distortion','Engine/Shaders/Private/MaterialTemplate.ush',('DecodeSceneColorForMaterialNode','GetMaterialRefraction'),
            'Scene-color/refraction and view/depth contract;no promise to copy Unreal full render pipeline'),
        ('presentation_hdr','Engine/Shaders/Private/MaterialTemplate.ush',('GetMaterialEmissive','OneOverPreExposure'),
            'Linear/HDR emissive/exposure boundary;SOLUM bloom/tone presentation is an explicit target contract,not a Niagara simulation module')]
    external=[]
    for family,path,markers,meaning in specs:
        data=(cache/path).read_bytes();text=data.decode('utf-8');need(all(m in text for m in markers),'C1_EXTERNAL_SOURCE_MARKER:'+family)
        uid=identity('EXTERNAL_BOUNDARY',family+':'+path)
        source=dict(id=uid,kind='EXTERNAL_VFX_BOUNDARY',key=path+'#'+family,source_commit=COMMIT,path=path,
            source_cache=str(cache/path),git_blob=blob(data),sha256=hashlib.sha256(data).hexdigest(),
            source_authority='Retained commit-keyed source cache;no new remote fetch or claim of full material-engine enumeration',
            markers=[dict(marker=m,line=text[:text.index(m)].count('\n')+1) for m in markers],meaning=meaning)
        raw.append(source);external.append(source)
        if family not in groups:
            groups[family]=dict(id='VFX_'+family.upper(),identity=family,title=DEFINITIONS[family],definition_ru=DEFINITIONS[family],
                status='UNASSESSED',origins=[],variants=[],owner_assessment=None,documentation=None,evidence=[],
                acceptance='Исполняемый общий VFX контракт с реальными входами сцены/материала,обычным consumer и проверкой результата;не объявлять parity по декларации или одному кадру.')
        groups[family]['origins'].append(uid)
        groups[family]['variants'].append(dict(candidate_id=uid,identity=family,kind='EXTERNAL_VFX_BOUNDARY',source_variants=[dict(requirement=meaning)]))
        coverage.append(dict(source=uid,key=source['key'],classification='EXTERNAL_BOUNDARY_REQUIREMENT',capabilities=[family]))
    facets=dict(
        class_provider_receipts=class_receipts,
        conditional_admission='CPU/GPU,feature level,platform,target flags and resource availability are per-source requirements,not every operation on every backend',
        typed_array_rule='Retain all template element traits;int32 atomic capabilities do not imply float/other-type atomic support',
        version_rule='Saved asset engine version is not active script version;caller-selected version,redirect load flags and source commit remain separate',
        identity_rule='Particle array position is not stable identity;source ID/order semantics are obligations',
        component_rule='UE5.1.1 component renderer declares CPU simulation support only;do not invent GPU parity',
        material_rule='VFX material/presentation dependencies are included as boundary groups;not a full Unreal Material Editor clone')
    for g in groups.values():
        g['catalogue_state']='REVIEWED';g['origins']=sorted(set(g['origins']))
        g['catalogue_revision']=1;g['source_commit']=COMMIT
        g['closure_facets']='evidence/core_c1_source_closure.json#facets'
    need(all(g['origins'] and g['variants'] or g['origins'] for g in groups.values()),'C1_GROUP_WITHOUT_SOURCE')
    source_ids={r['id'] for r in raw}
    need(all(set(g['origins'])<=source_ids for g in groups.values()),'C1_ORPHAN_GROUP_SOURCE')
    reference=json.loads((LAB/'evidence/core_c1_reference_review.json').read_text())
    scope=dict(
        version='UE5.1.1-release',commit=COMMIT,
        included='Standard Niagara plugin native/operators/content/renderers/data interfaces/shaders;semantic groups retain all named source members plus explicit SOLUM VFX material/presentation boundaries',
        excluded=['Editor panels/widgets/visual-only diagnostics/build/directory entries are not executable VFX capabilities',
            'Whole Unreal physics/world/audio/animation/renderer implementations:include VFX input/output contracts,not host-engine rewrite',
            'Optional separate plugins such as NiagaraFluids,third-party modules and arbitrary custom HLSL/Blueprint are not silently claimed standard-plugin coverage',
            'New Studio UI/MCP/visual Blueprint editor/ML/generators remain later product work;core composition/execution/asset contracts stay included'],
        complete_claim='Complete reviewed inventory for this pinned agreed source boundary,not exhaustive semantic reading of every source line or universal Unreal compatibility',
        unresolved_semantics='Signature/platform/selected script version and actual SOLUM behavior are C2/C4 work;no implementation credit from this list',
        counting='One semantic capability group closes only when all applicable source members/facets close. Groups differ greatly in effort;group percentage is not time or visual quality.')
    receipt=dict(owner='CORE5_C1_REVIEW',status='CATALOGUE_SCOPE_REVIEW_PASS_NOT_IMPLEMENTATION',
        raw_rows=len(raw),classified_rows=len(coverage),semantic_groups=len(groups),candidate_input=1534,
        candidate_decisions=semantic['decision_counts'],class_count=len(class_receipts),scope=scope,facets=facets,
        independent_reference_review=reference,source_coverage='core_source_coverage_review.jsonl',
        reviewed_findings=['SourceMode retained as emitter-vs-particle representation,not a binding alias',
            'Math folder was not accepted as one catch-all:random,curve,coordinate/time/constraints/geometry variants separately assigned',
            'Actual object types disambiguate693function-looking paths:625NiagaraScripts,60redirects,5MaterialFunctions,3enums',
            'Five concrete renderer classes,abstract base retained only as support',
            'Source trees untruncated;all support paths have explicit dispositions;path coverage does not prove code behavior'],
        implementation_credit=0,remaining_at_C1=[],next_stage='C2_ACTUAL_SOLUM_BIDIRECTIONAL_MAPPING')
    def jsonl(path,rows):
        temp=path.with_suffix('.jsonl.tmp')
        with temp.open('w') as stream:
            for r in rows:stream.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
        temp.replace(path)
    jsonl(Path(p['source_inventory']),raw)
    jsonl(Path(p['canonical_registry']),sorted(groups.values(),key=lambda g:g['id']))
    jsonl(LAB/'core_source_coverage_review.jsonl',coverage)
    (LAB/'evidence/core_c1_source_closure.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    lines=['SOLUM VFX — СОГЛАСОВАННЫЙ СПИСОК ВОЗМОЖНОСТЕЙ, REVISION1',
        f'Всего:{len(groups)} смысловых групп. Это не число классов/пинов и не оценка времени.',
        'В каждой группе сохраняются исходные варианты:проверка одного варианта не закрывает всю группу.',
        'Сейчас список завершён,готовность SOLUM ещё не оценена. UNASSESSED не означает,что кода нет.',
        'Версия:UE5.1.1-release;commit:'+COMMIT,'','ГРАНИЦЫ',scope['included'],*scope['excluded'],'','ВОЗМОЖНОСТИ']
    for g in sorted(groups.values(),key=lambda g:g['id']):lines.append(g['id']+' — '+g['definition_ru']+f" [исходных вариантов:{len(g['variants'])};статус:ещё не сверено]")
    lines+=['','ИСТОЧНИКИ И ПРОВЕРКА','Машинный список:'+p['canonical_registry'],
        'Сверка охвата:'+str(LAB/'evidence/core_c1_source_closure.json'),scope['counting'],
        'Следующий этап:сопоставить этот список с настоящими владельцами,вызовами и доказательствами SOLUM;не писать всё заново.']
    (DOWNLOAD/'CORE_CAPABILITY_CATALOGUE_RU.txt').write_text('\n'.join(lines)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_text());plan=ledger['core_readiness_v1']
    plan['baseline'].update(state='FROZEN',revision=1,total_capabilities=len(groups),verified_capabilities=0,
        source_closure_receipt='evidence/core_c1_source_closure.json')
    plan['stages'][0].update(state='COMPLETE',result_ru=f'Составлен и проверен список:{len(groups)} групп VFX-возможностей. Пины,старые пути и вспомогательные файлы не считаются отдельными функциями;исходные варианты сохранены. Это список требований,не заявление готовности движка. Дальше сверяю с кодом SOLUM:что уже работает,что частично подключено и чего не хватает.')
    plan['stages'][1]['state']='IN_PROGRESS';plan['active_stage']='C2';plan['completed_stages']=1
    plan['next_action']='C2:reuse existing F01-F11/K01-K20/registry/source-adaptation evidence and relevant code index;map111reviewed capability groups in BOTH directions to actual owner/callers/consumer/proof. Classify partial/legacy/adapters/duplicates,do not assume missing code from UNASSESSED. Do not reopen C1 inventories or implement core before C4.'
    # Keep generated text correct if the reviewed group count changes before execution.
    plan['next_action']=plan['next_action'].replace('111reviewed',str(len(groups))+'reviewed')
    ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=receipt['status'],completed_stages='1/5',groups=len(groups),implementation_credit=0)))
if __name__=='__main__':main()
