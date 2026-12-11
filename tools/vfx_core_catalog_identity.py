"""Reuse only the retained content identity section,not the whole old registry.
No downloading,asset re-export,engine builds or implementation credit.
"""
import collections,hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,RUNTIME,need,read
def main():
    plan,_=read();need(plan['active_stage']=='C1' and plan['baseline']['state']=='NOT_FROZEN','C1_ONLY')
    path=RUNTIME/'SOLUM_VFX_NIAGARA_REGISTRY.json';before=path.stat();parts=[];offset=None;size=0
    with path.open('rb') as stream:
        while True:
            at=stream.tell();line=stream.readline()
            if not line:break
            if offset is None:
                if line.startswith(b'  "content_identity_acquisition": {'):offset=at
                else:continue
            size+=len(line);need(size<=20*1024*1024,'C1_IDENTITY_SECTION_BUDGET')
            parts.append(line)
            if line.rstrip() in (b'  },',b'  }'):break
    need(offset is not None and parts[-1].rstrip() in (b'  },',b'  }'),'C1_IDENTITY_SECTION_FORMAT')
    section=b''.join(parts);del parts
    acquisition=json.loads(b'{'+section.rstrip().rstrip(b',')+b'}')['content_identity_acquisition']
    commit='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
    need(acquisition['source_commit']==commit,'C1_IDENTITY_SOURCE_VERSION')
    index=RUNTIME/'SOLUM_VFX_NIAGARA51_CONTENT_INDEX.json';index_raw=index.read_bytes()
    content=json.loads(index_raw);expected={r['path']:r['gitdeps_sha1'] for r in content['rows']}
    need(set(acquisition['rows'])==set(expected),'C1_CONTENT_IDENTITY_PATH_CLOSURE')
    rows=[];examples={}
    keys=('status','source_file','source_sha1','source_sha256','source_commit','source_class','root_name',
        'saved_engine','redirector_destination','redirector_identity_chain')
    for name,record in acquisition['rows'].items():
        need(record['status']=='ORIGINAL_HASH_AND_HEADER_TYPE_VERIFIED_NOT_BEHAVIOR','C1_CONTENT_TYPE_UNKNOWN')
        need(record['source_sha1']==expected[name] and record['source_commit']==commit,'C1_CONTENT_IDENTITY_MISMATCH')
        row={k:record[k] for k in keys if k in record};row['path']=name;rows.append(row)
        if record['source_class'] not in examples:examples[record['source_class']]=list(record)
    after=path.stat();need((before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns),'C1_REGISTRY_CHANGED_DURING_READ')
    out=LAB/'core_content_identities.jsonl'
    with out.open('w') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    summary=dict(owner='CORE5_C1_RETAINED_CONTENT_IDENTITIES',status='IDENTITY_REUSE_PASS_NOT_C1_COMPLETION',
        source_registry=str(path),source_registry_bytes=before.st_size,section_offset=offset,section_bytes=size,
        section_sha256=hashlib.sha256(section).hexdigest(),content_index_sha256=hashlib.sha256(index_raw).hexdigest(),
        source_commit=commit,rows=len(rows),by_class=dict(collections.Counter(r['source_class'] for r in rows)),
        output=str(out),output_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
        cached_redirect_chain_batch=acquisition.get('redirect_chain_batch'),
        cached_native_enum_batch=acquisition.get('native_enum_batch'),record_schema_examples=examples,
        meaning='Original saved identity/class/version/redirect records reused;not current execution semantics or SOLUM readiness',
        implementation_credit=0)
    (LAB/'evidence/core_c1_content_identities.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ('status','rows','by_class','section_bytes','implementation_credit')}))
if __name__=='__main__':main()
