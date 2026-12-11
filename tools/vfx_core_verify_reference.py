"""C3 documentation gate:real source/API/example links,not VFX execution proof."""
import argparse,copy,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,DOWNLOAD,read,need
from vfx_core_reference import api_reference
from vfx_core_reference_contracts import CONTRACTS

REQUIRED=('inputs_ru','outputs_ru','units_ru','time_ru','parameters_ru','notes_ru','example_id')
HEADINGS=('НАЗНАЧЕНИЕ','КАК ИСПОЛЬЗОВАТЬ СЕЙЧАС','Единицы/пространство:',
    'Время:','Входы:','Выходы:','Параметры/различия:','ДЕЙСТВИТЕЛЬНЫЕ МЕСТА КОДА/ГРАНИЦЫ',
    'ВЛАДЕЛЬЦЫ/СВЯЗИ','ОГРАНИЧЕНИЯ И ДОКАЗАТЕЛЬСТВА','ИСХОДНЫЕ ВАРИАНТЫ')
def validate_card(group,facade,examples):
    doc=group.get('documentation');need(doc and all(doc['contract'].get(k)for k in REQUIRED),'DOC_REQUIRED_FIELDS')
    need(doc['current_availability']==group['status'],'DOC_AVAILABILITY_DRIFT')
    path=Path(doc['path']);raw=path.read_bytes();text=raw.decode('utf-8')
    need(hashlib.sha256(raw).hexdigest()==doc['sha256'],'DOC_FILE_DRIFT')
    need(group['id']in text and all(h in text for h in HEADINGS),'DOC_REQUIRED_CONTENT')
    need(doc['api_source_sha256']==hashlib.sha256(facade.encode()).hexdigest(),'DOC_API_SOURCE_DRIFT')
    if group['status']=='GAP':
        need(not doc['api'] and 'Обычный вызов полной возможности сейчас недоступен.'in text,'DOC_GAP_MUST_NOT_INVENT_API')
        need('Пример полной возможности' in text or 'ПРИМЕР ПОЛНОЙ ВОЗМОЖНОСТИ'in text,'DOC_GAP_EXAMPLE_EXPLICIT')
    for method in doc['api']:
        need(api_reference(method['method'],facade)==method,'DOC_ACTUAL_METHOD_SIGNATURE')
    example=examples[doc['example_id']];source=json.loads(Path(example['example_path']).read_text())
    need(hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':')).encode()).hexdigest()==example['source_sha256'],'DOC_EXAMPLE_DRIFT')
    return dict(id=group['id'],path=str(path),bytes=len(raw),api_count=len(doc['api']),
        example=doc['example_id'],scope=doc['example_scope'])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true',required=True);parser.parse_args()
    p,rows=read();need(p['active_stage']in('C3','C4'),'REFERENCE_REVIEW_STAGE_SCOPE')
    need(set(CONTRACTS)=={r['identity']for r in rows},'DOC_COMPLETE_GROUP_COVERAGE')
    current=p['active_stage']=='C4'
    receipt=json.loads((LAB/'evidence'/('core_c4_examples_current.json'if current else'core_c3_examples.json')).read_text());examples={r['id']:r for r in receipt['checks']}
    need(len(examples)==(22 if current else 18) and receipt['renderer_started']is False and receipt['shader_binaries_compiled']is False,'DOC_EVIDENCE_SCOPE')
    facade=(ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxAuthoringApi.java').read_text()
    checked=[validate_card(row,facade,examples)for row in rows]
    negatives=[]
    def denied(name,fn):
        try:fn()
        except (ValueError,KeyError):negatives.append(name)
        else:raise ValueError('DOC_NEGATIVE_CONTROL_DID_NOT_FAIL:'+name)
    denied('UNKNOWN_ORDINARY_API',lambda:api_reference('inventedAwesomeVfxMethod',facade))
    first=copy.deepcopy(rows[0]);first['documentation']['contract']['units_ru']=''
    denied('MISSING_UNITS',lambda:validate_card(first,facade,examples))
    first=copy.deepcopy(rows[0]);first['documentation']['current_availability']='VERIFIED'
    denied('FAKE_AVAILABILITY',lambda:validate_card(first,facade,examples))
    gap=copy.deepcopy(next(r for r in rows if r['status']=='GAP'));gap['documentation']['api']=[api_reference('play',facade)]
    denied('GAP_WITH_INVENTED_AVAILABLE_ROUTE',lambda:validate_card(gap,facade,examples))
    result=dict(owner='CORE5_C3_REFERENCE_REVIEW',status='DOCUMENT_STRUCTURE_API_AND_COLD_EXAMPLES_PASS_NOT_RUNTIME_ACCEPTANCE',
        cards=len(checked),checked=checked,negative_controls=negatives,
        actual_api_method_names=sorted({m['method']for row in rows for m in row['documentation']['api']}),
        human_readable_bytes=sum(c['bytes']for c in checked),
        semantic_review_required=['Space profiles UE cm vs constructor Zup metres vs canonical stage LOCAL',
            'Angle/ribbon length/UV/material color conventions and partial availability',
            'GAP example unavailable vs partial building-block cold example',
            'Ordinary facade setter is not direct source feature call;stage JSON vs ConstructionProgram type',
            'Retained evidence scope vs fresh cold checks;no visual/performance/AAA claim'],
        engine_implementation_credit=0)
    (LAB/'evidence'/('core_c4_reference_checks.json'if current else'core_c3_reference_checks.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    if current:
        for row in rows:
            row['documentation'].update(state='REVIEWED_CURRENT_SOURCE_REFERENCE_NOT_FEATURE_ACCEPTANCE',
                review_receipt='evidence/core_c4_reference_checks.json')
        target=Path(p['canonical_registry']);temporary=target.with_suffix('.jsonl.tmp')
        temporary.write_text(''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n'for r in rows));temporary.replace(target)
    print(json.dumps({k:result[k]for k in ('status','cards','negative_controls','human_readable_bytes','engine_implementation_credit')}))
if __name__=='__main__':main()
