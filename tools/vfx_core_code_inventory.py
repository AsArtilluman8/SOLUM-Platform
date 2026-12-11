"""C2 bounded reverse code index. Literal references are not callgraph proof.

No whole-repository walk,engine edits,tests/renders or readiness credits.
"""
import collections,hashlib,json,re
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,read,need
ROOTS=('apps/engine/src/main/cpp/vfx','apps/engine/src/main/java/com/solum/engine/vfx',
       'tools/ue_asset_tool/src/ueassettool')
def main():
    p,_=read();need(p['active_stage']=='C2','C2_CODE_INVENTORY_ONLY')
    paths=sorted(f for root in ROOTS for f in (ROOT/root).rglob('*') if f.is_file() and f.suffix in ('.h','.cpp','.java','.py'))
    symbols=collections.defaultdict(list)
    for f in paths:
        if f.stem.startswith('Solum'):symbols[f.stem].append(f.relative_to(ROOT).as_posix())
    references=collections.defaultdict(list);texts={};hashes=collections.defaultdict(list)
    for f in paths:
        data=f.read_bytes();rel=f.relative_to(ROOT).as_posix();texts[rel]=data.decode('utf-8');hashes[hashlib.sha256(data).hexdigest()].append(rel)
        for line,text in enumerate(texts[rel].splitlines(),1):
            for symbol in set(re.findall(r'\bSolum\w+\b',text))&symbols.keys():
                for target in symbols[symbol]:
                    if target!=rel:references[target].append(dict(path=rel,line=line,symbol=symbol,evidence_scope='LITERAL_REFERENCE_NOT_CONTROL_FLOW_PROOF'))
    rows=[]
    for rel,text in texts.items():
        if rel.startswith(ROOTS[2]):role='UE_COLD_EXTRACTION_TRANSLATION_SUPPORT_NOT_RUNTIME'
        elif rel.endswith('Test.cpp'):role='NATIVE_TEST_NOT_RUNTIME_OWNER'
        elif rel.endswith('Jni.cpp'):role='NATIVE_TRANSPORT_BOUNDARY_REQUIRES_REVIEW'
        else:role='REQUIRES_OWNER_AND_HOTPATH_REVIEW'
        rows.append(dict(path=rel,sha256=hashlib.sha256(text.encode()).hexdigest(),lines=len(text.splitlines()),
            role=role,capabilities=[],consumer_references=references[rel],status='UNASSESSED',
            classification_basis='Exact bounded source roots and literal references only;language/filename is not execution ownership proof'))
    out=LAB/'core_code_inventory_review.jsonl'
    with out.open('w') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    ledger=json.loads((LAB/'ledger.json').read_text());old=ledger['studio_stage_plan_v2']['foundation_first']
    reuse=[dict(id=k['id'],need=k['need'],old_state=k['state'],reuse=k.get('reuse'),contract=k.get('contract'),
        evidence_scope='HISTORICAL_PARTIAL_REQUIREMENT_MAP_NOT_CURRENT_CAPABILITY_STATUS') for k in old['capabilities']]
    (LAB/'core_existing_requirements_reuse.json').write_text(json.dumps(reuse,ensure_ascii=False,indent=2)+'\n')
    exact_dups=[dict(sha256=h,paths=files,meaning='Byte identical only;ownership and deletion authority still require review') for h,files in hashes.items() if len(files)>1]
    receipt=dict(owner='CORE5_C2_REVERSE_CODE_DRAFT',status='INDEX_DRAFT_NOT_C2_PASS',roots=ROOTS,
        source_files=len(rows),role_counts=dict(collections.Counter(r['role'] for r in rows)),
        literal_reference_edges=sum(len(v) for v in references.values()),exact_byte_duplicate_groups=exact_dups,
        historical_K_requirements=len(reuse),implementation_credit=0,
        next='Review actual owners/entrypoints/callers and attach111capabilities;separate native executor,Java control,legacyJava evaluation,source replay and import tooling;broader callsites only by exact referenced symbols. Do not count literal edges as connected execution.')
    (LAB/'evidence/core_c2_reverse_index_draft.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','source_files','literal_reference_edges','historical_K_requirements','implementation_credit')}))
if __name__=='__main__':main()
