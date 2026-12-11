"""CORE5 C1: reuse pinned inventories;build a REVIEW DRAFT,not readiness credit.

No whole repo scan,network request,UE launch,raw54MB adaptation registry load or
behavior claims. Preserve every origin/variant;do not guess aliases by spelling.
"""
import argparse,collections,hashlib,json,re
from pathlib import Path
from vfx_core_readiness import LAB,RUNTIME,read,need
COMMIT='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
FILES={
 'tree':'SOLUM_VFX_NIAGARA51_GIT_SOURCE_INDEX.json',
 'content':'SOLUM_VFX_NIAGARA51_CONTENT_INDEX.json',
 'operators':'SOLUM_VFX_NIAGARA51_OPERATOR_INDEX.json',
 'interfaces':'SOLUM_VFX_NIAGARA51_INTERFACE_SCOPE.json',
 'callables':'SOLUM_VFX_NIAGARA51_CALLABLE_CANDIDATES.json',
 'expansion':'SOLUM_VFX_NIAGARA51_CALLABLE_TABLE_EXPANSION.json',
 'renderers':'SOLUM_VFX_NIAGARA51_RENDERER_PROPERTY_SCOPE.json'}
def digest(raw):return hashlib.sha256(raw).hexdigest()
def identity(kind,key):return kind+'_'+digest(key.encode())[:20]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--draft',action='store_true',required=True);parser.parse_args()
    plan,_=read();need(plan['active_stage']=='C1' and plan['baseline']['state']=='NOT_FROZEN','C1_DRAFT_ONLY')
    sources={};inputs={}
    for key,name in FILES.items():
        path=RUNTIME/name;raw=path.read_bytes();value=json.loads(raw)
        need(value['source_commit']==COMMIT,'C1_SOURCE_VERSION_MISMATCH')
        sources[key]=value;inputs[key]=dict(path=str(path),sha256=digest(raw),bytes=len(raw))
    raw_rows=[];caps={};serial=collections.Counter()
    def raw(kind,key,source,**facts):
        serial[(kind,key)]+=1;uid=identity(kind,key+'#'+str(serial[(kind,key)]))
        row=dict(id=uid,kind=kind,key=key,source_index=source,source_commit=COMMIT,
            evidence_scope='SOURCE_IDENTITY_OR_DECLARATION_NOT_EXECUTION',**facts)
        raw_rows.append(row);return uid
    def capability(kind,key,title,family,origin,**variant):
        # Only exact source identities are grouped at this first pass. Different
        # spelling/types/compositions are candidate aliases for HUMAN review,
        # never automatically erased as equivalent behavior.
        cap_id=identity('CAP',kind+':'+key)
        if cap_id not in caps:caps[cap_id]=dict(id=cap_id,kind=kind,identity=key,title=title,
            family=family,catalogue_state='CANDIDATE_REQUIRES_SEMANTIC_REVIEW',status='UNASSESSED',
            origins=[],variants=[],owner_assessment=None,documentation=None,evidence=[])
        caps[cap_id]['origins'].append(origin);caps[cap_id]['variants'].append(variant)
    tree=sources['tree'];tree_counts={}
    for scope,table in tree['scopes'].items():
        need(table['truncated'] is False,'C1_TRUNCATED_SOURCE_TREE')
        tree_counts[scope]=collections.Counter()
        for item in table['tree']:
            path=item['path'];module=path.split('/')[0];tree_counts[scope][item['type']]+=1
            role='SOURCE_SUPPORT_REQUIRES_FAMILY_JOIN'
            if item['type']=='tree':role='TREE_STRUCTURE_NOT_CAPABILITY'
            elif scope=='Shaders':role='SHADER_SUPPORT_REQUIRES_FAMILY_JOIN'
            elif module=='NiagaraEditorWidgets':role='EDITOR_WIDGET_UI_OUTSIDE_CORE'
            elif module=='NiagaraEditor':role='EDITOR_OR_COMPILER_SOURCE_REVIEW_REQUIRED'
            raw('SOURCE_PATH',scope+'/'+path,'tree',path=path,git_blob=item['sha'],bytes=item.get('size'),role=role)
    for row in sources['content']['rows']:
        path=row['path'];relative=path.split('/Content/',1)[1];parts=relative.split('/');root=parts[0]
        uid=raw('CONTENT_PATH',relative,'content',path=path,git_blob=row['gitdeps_sha1'],
            role='FUNCTIONAL_CONTENT_CANDIDATE' if root in ('Modules','DynamicInputs','Functions','MaterialFunctions') else 'RESOURCE_TEMPLATE_ENUM_OR_UI_REVIEW')
        if root in ('Modules','DynamicInputs','Functions','MaterialFunctions'):
            family='/'.join(parts[:2]) if len(parts)>2 else root
            capability('CONTENT_FUNCTION',relative,Path(path).stem,family,uid,path=path,
                classification='MODULE_COMPOSITION' if root=='Modules' else 'FUNCTION_OR_INPUT')
    for row in sources['operators']['rows']:
        key=row['identity'];uid=raw('OPERATOR',key,'operators',declaration=row)
        capability('OPERATOR',key,key,'Typed math/logic',uid,typed_variants='retain original declaration restrictions')
    unresolved=[]
    for body in sources['callables']['get_functions_bodies']:
        for row in body['callable_candidates']:
            key=body['owner']+'::'+str(row.get('resolved_name') or row['name_expression'])
            uid=raw('CALLABLE',key,'callables',owner=body['owner'],path=body['source_path'],
                git_blob=body['git_blob'],line=row['source_line'],name_expression=row['name_expression'],
                resolved_name=row.get('resolved_name'),pins=row.get('pins',[]),flags=row.get('flags',{}),
                signature_complete=row.get('signature_complete',False))
            if row.get('resolved_name'):
                capability('DATA_CALLABLE',key,row['resolved_name'],body['owner'],uid,
                    source_line=row['source_line'],conditional=True,signature_complete=False)
            else:unresolved.append(dict(owner=body['owner'],expression=row['name_expression'],origin=uid))
    expansion_owners=set()
    for row in sources['expansion']['rows']:
        uid=raw('CALLABLE_TABLE_ENTRY',row['identity'],'expansion',declaration=row)
        expansion_owners.add(row['owner']);capability('DATA_CALLABLE',row['identity'],row['name'],row['owner'],uid,
            source_line=row['source_line'],conditional=True,signature_complete=False)
    expansion_roots=[]
    for row in unresolved:
        if row['owner'] in expansion_owners:expansion_roots.append(dict(**row,status='EXPANDED_BY_RETAINED_SOURCE_TABLE'))
        else:expansion_roots.append(dict(**row,status='UNRESOLVED_NAME_BLOCKS_BASELINE_FREEZE'))
    for row in sources['interfaces']['rows']:
        for declaration in row.get('declared_classes',[]):
            raw('DECLARED_CLASS',declaration['class'],'interfaces',path=row['path'],git_blob=row['git_blob'],declaration=declaration)
    for row in sources['renderers']['renderer_owners']:
        uid=raw('RENDERER_CLASS',row['owner'],'renderers',declaration=row)
        if not row['abstract']:capability('RENDERER',row['owner'],row['owner'],'Rendering representations',uid)
    for row in sources['renderers']['fields']:
        uid=raw('RENDERER_PROPERTY',row['identity'],'renderers',declaration=row)
        capability('RENDERER_PROPERTY',row['identity'],row['name'],row['owner'],uid,
            note='May group bindings/aliases only after semantic review;not one engine feature per field by default')
    need(len({r['id'] for r in raw_rows})==len(raw_rows),'C1_RAW_ID_COLLISION')
    for cap in caps.values():need(len(cap['origins'])==len(set(cap['origins'])),'C1_ORIGIN_DUPLICATE')
    # Draft output is explicit. It does not set N/freeze/VERIFIED/complete C1.
    for path,rows in ((Path(plan['source_inventory']),raw_rows),(Path(plan['canonical_registry']),list(caps.values()))):
        temporary=path.with_suffix('.jsonl.tmp')
        with temporary.open('w') as stream:
            for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
        temporary.replace(path)
    summary=dict(owner='CORE5_C1_SOURCE_CATALOGUE_DRAFT',status='DRAFT_NOT_STAGE_PASS',
        source_version='UE5.1.1-release',source_commit=COMMIT,inputs=inputs,
        tree_counts={k:dict(v) for k,v in tree_counts.items()},raw_rows=len(raw_rows),
        raw_by_kind=dict(collections.Counter(r['kind'] for r in raw_rows)),
        candidate_rows=len(caps),candidate_by_kind=dict(collections.Counter(r['kind'] for r in caps.values())),
        expanded_name_roots=expansion_roots,baseline_N=None,implementation_credit=0,
        remaining=['Semantic grouping/aliases vs composed recipes:do not use this raw candidate count as N',
            'Join runtime/shader/core/material/lifecycle obligations to semantic capabilities,not only named content',
            'Class/inherited/template/platform API coverage review;declarations do not prove effective callable behavior',
            'Independent exact-version reference taxonomy crosscheck and explicit exclusions',
            'Record source version/scope/unknowns,then freeze semantic N with review evidence'])
    (LAB/'evidence/core_c1_source_draft.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('status','raw_rows','candidate_rows','baseline_N','implementation_credit')}))
if __name__=='__main__':main()
