"""Download named small capture/probe evidence only, never the whole payload."""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path
import urllib.parse
import urllib.request
import submit_ue_stage2_material_field as prior

def output_relative_path(name, trace=False):
    suffix='.jsonl.gz' if trace else '.json'
    if not name or name.startswith('/') or '\\' in name or any(part in ('','.', '..') for part in name.split('/')) or not name.endswith(suffix):
        raise ValueError('INVALID_SMALL_JSON_OUTPUT_PATH:'+name)
    return Path(name)

def validate_trace(raw, audit):
    """Verify the saved UE receipt, not a new self-derived source identity."""
    if len(raw)!=audit['bytes'] or len(raw)>24*1024*1024:
        raise ValueError('OWNER_TRACE_COMPRESSED_SIZE_MISMATCH')
    import io
    digest=hashlib.sha256(); size=0; steps=0
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        for line in stream:
            size+=len(line)
            if size>256*1024*1024:raise ValueError('OWNER_TRACE_DECOMPRESSED_LIMIT')
            row=json.loads(line)
            if row['step']!=audit['first_step']+steps:
                raise ValueError('OWNER_TRACE_SHARED_STEP_MISMATCH')
            digest.update(line);steps+=1
    if digest.hexdigest()!=audit['canonical_state_sha256'] or steps!=audit['steps']:
        raise ValueError('OWNER_TRACE_SOURCE_RECEIPT_MISMATCH')
    return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                canonical_state_sha256=digest.hexdigest(),steps=steps)

def collect_owner_traces(slug,capture_path,destination):
    """Only the ten explicitly named traces from a verified owner receipt."""
    capture=json.loads(capture_path.read_text())
    if capture['owner_gate']['status']!='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY':
        raise ValueError('OWNER_CAPTURE_GATE_REQUIRED')
    names={}
    relative=capture_path.relative_to(destination).parent.as_posix()
    for track in capture['component_tracks']:
        identity=track['instance_id']
        names[relative+'/components/'+identity+'/frames.jsonl.gz']=capture['trace_audit'][identity]
    names[relative+'/world_frames.jsonl.gz']=capture['world_trace']
    headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()}
    remote=list_outputs(slug,headers); files={x['fileName']:x for x in remote.get('files',[])}
    result=dict(job=slug,capture_sha256=hashlib.sha256(capture_path.read_bytes()).hexdigest(),downloaded={})
    for name,audit in names.items():
        target=destination/output_relative_path(name,trace=True)
        if not target.resolve().is_relative_to(destination.resolve()):raise ValueError('OUTPUT_PATH_ESCAPE')
        if audit['issues']:raise ValueError('SOURCE_TRACE_AUDIT_HAS_ISSUES')
        if target.exists():raw=target.read_bytes()
        else:
            if name not in files:raise ValueError('NAMED_OUTPUT_UNAVAILABLE:'+name)
            with urllib.request.urlopen(files[name]['url'],timeout=90) as response:
                raw=response.read(audit['bytes']+1)
        proof=validate_trace(raw,audit)
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes(raw)
        result['downloaded'][name]=proof
        # Keep verified retrieval durable even if a later independent download fails.
        (destination/'owner_trace_collection_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

def collect_owner_resources(slug,destination):
    """Small diagnosed resource supplement; never fetch the UE installation."""
    import tarfile
    import io
    result=collect(slug,['stage2_index.json','stage2_execution_receipt.json'],destination)
    index=json.loads((destination/'stage2_index.json').read_text())
    receipt=json.loads((destination/'stage2_execution_receipt.json').read_text())
    if index.get('schema')!='SOLUM_UE51_OWNER_RESOURCE_SUPPLEMENT_V1' or index['errors'] or receipt['editor_exit']!=0:
        raise ValueError('OWNER_SOURCE_RESOURCE_SUPPLEMENT_REJECTED')
    if not receipt['input_files_unchanged'] or receipt['original_assets_resaved']:
        raise ValueError('OWNER_SOURCE_RESOURCE_INPUT_MUTATED')
    files=list_outputs(slug,{'Authorization':'Bearer '+prior.TOKEN.read_text().strip()})['files']
    remote=next(r for r in files if r['fileName']=='stage2_supplement.tar.gz')
    expected=receipt['output_files']['stage2_supplement.tar.gz']
    if expected['bytes']>8*1024*1024:raise ValueError('OWNER_RESOURCE_ARCHIVE_LIMIT')
    saved=destination/'stage2_supplement.tar.gz'
    if saved.exists():raw=saved.read_bytes()
    else:
        with urllib.request.urlopen(remote['url'],timeout=40) as response:raw=response.read(expected['bytes']+1)
    if len(raw)!=expected['bytes'] or hashlib.sha256(raw).hexdigest()!=expected['sha256']:
        raise ValueError('OWNER_RESOURCE_ARCHIVE_HASH_MISMATCH')
    allowed={'built_mesh.json','sprite_global_settings.json','stage2_index.json'}
    allowed.update(function['package'].rsplit('/',1)[-1]+'.editor.json' for function in index['functions'])
    resources=index['functions']+index.get('extra_resources',[])
    allowed.update(r['package'].rsplit('/',1)[-1]+'.editor.json' for r in index.get('extra_resources',[]))
    if index.get('owner_mesh_bounds_file'):
        if index['owner_mesh_bounds_file']!='owner_mesh_bounds.json':raise ValueError('OWNER_RESOURCE_BOUNDS_FILE_SCOPE')
        allowed.add(index['owner_mesh_bounds_file'])
    binaries={r['path']:r for function in resources for r in function['files']};allowed.update(binaries)
    retained={};expanded=0
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        for member in archive:
            name=member.name.removeprefix('./').removeprefix('export/').removeprefix('stage2/')
            if Path(name).is_absolute() or '..' in Path(name).parts or member.issym() or member.islnk():
                raise ValueError('OWNER_RESOURCE_UNSAFE_ARCHIVE_MEMBER')
            if not member.isfile() or name not in allowed:continue
            expanded+=member.size
            if expanded>16*1024*1024:raise ValueError('OWNER_RESOURCE_EXPANDED_LIMIT')
            data=archive.extractfile(member).read(member.size+1)
            if len(data)!=member.size:raise ValueError('OWNER_RESOURCE_TRUNCATED_MEMBER')
            sha=hashlib.sha256(data).hexdigest()
            if name in binaries and (sha!=binaries[name]['sha256'] or len(data)!=binaries[name]['bytes']):
                raise ValueError('OWNER_RESOURCE_BINARY_SOURCE_HASH_MISMATCH')
            if name.endswith('.json'):json.loads(data)
            target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and target.read_bytes()!=data:raise ValueError('OWNER_RESOURCE_EXISTING_EVIDENCE_DIFFERS')
            target.write_bytes(data);retained[name]=dict(bytes=len(data),sha256=sha)
    if allowed-set(retained):raise ValueError('OWNER_RESOURCE_ARCHIVE_MEMBER_MISSING:'+','.join(sorted(allowed-set(retained))))
    result['resource_files']=retained;result['archive']=expected
    (destination/'collection_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def list_outputs(slug,headers):
    if not slug.startswith('solum-') or '/' in slug:raise ValueError('INVALID_JOB_SLUG')
    remote=None;files=[];seen=set();token=None
    for _ in range(64):
        query=dict(userName='illuman8',kernelSlug=slug)
        if token:query['pageToken']=token
        request=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/output?'+urllib.parse.urlencode(query),headers=headers)
        page=json.load(urllib.request.urlopen(request,timeout=30))
        if remote is None:remote=page
        files.extend(page.get('files',[]))
        token=page.get('nextPageToken') if page.get('hasNextPageToken') else None
        if not token:
            remote['files']=files
            return remote
        if token in seen:raise ValueError('OUTPUT_PAGINATION_LOOP')
        seen.add(token)
    raise ValueError('OUTPUT_PAGE_LIMIT')

def collect_reference_video(slug,name,destination):
    """Retrieve one existing small source recording, not another capture job."""
    if not name.endswith('/reference.mp4') or not name.startswith('runtime_capture/'):
        raise ValueError('SOURCE_REFERENCE_VIDEO_SCOPE')
    relative=output_relative_path(name[:-4]+'.json').with_suffix('.mp4')
    headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()}
    files={x['fileName']:x for x in list_outputs(slug,headers).get('files',[])}
    if name not in files:raise ValueError('NAMED_OUTPUT_UNAVAILABLE:'+name)
    with urllib.request.urlopen(files[name]['url'],timeout=40) as response:raw=response.read(8*1024*1024+1)
    if len(raw)>8*1024*1024 or len(raw)<12 or raw[4:8]!=b'ftyp':
        raise ValueError('SOURCE_REFERENCE_VIDEO_SIZE_OR_MP4_CONTRACT')
    target=destination/relative
    if not target.resolve().is_relative_to(destination.resolve()):raise ValueError('OUTPUT_PATH_ESCAPE')
    if target.exists() and target.read_bytes()!=raw:raise ValueError('EXISTING_EVIDENCE_DIFFERS')
    target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    result=dict(job=slug,downloaded={name:dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())},
        source='EXISTING_EDITOR_OWNER_FIXTURE_NOT_AUTHOR_GAMEPLAY',remote_checksum='UNAVAILABLE')
    (destination/'reference_collection_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

def collect(slug,names,destination,continue_independent=False):
    if not slug.startswith('solum-') or '/' in slug:raise ValueError('INVALID_JOB_SLUG')
    headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()}
    remote=list_outputs(slug,headers)
    files={x['fileName']:x for x in remote.get('files',[])}
    destination.mkdir(parents=True,exist_ok=True)
    receipt_path=destination/'collection_receipt.json'
    previous=json.loads(receipt_path.read_text()) if receipt_path.is_file() else {}
    if previous and previous.get('job')!=slug:raise ValueError('COLLECTION_JOB_IDENTITY_MISMATCH')
    result=dict(job=slug,available_names=sorted(files),downloaded=previous.get('downloaded',{}),errors=[],reused=[])
    for name in names:
        try:
            relative=output_relative_path(name)
            if name not in files:raise ValueError('NAMED_OUTPUT_UNAVAILABLE')
            target=destination/relative
            if not target.resolve().is_relative_to(destination.resolve()):raise ValueError('OUTPUT_PATH_ESCAPE')
            old=result['downloaded'].get(name)
            if target.is_file() and old:
                if target.stat().st_size>8*1024*1024:raise ValueError('SMALL_OUTPUT_LIMIT')
                raw=target.read_bytes()
                if len(raw)!=old['bytes'] or hashlib.sha256(raw).hexdigest()!=old['sha256']:
                    raise ValueError('EXISTING_RECEIPT_HASH_MISMATCH')
                json.loads(raw);result['reused'].append(name)
            else:
                with urllib.request.urlopen(files[name]['url'],timeout=40) as response:
                    raw=response.read(8*1024*1024+1)
                if len(raw)>8*1024*1024:raise ValueError('SMALL_OUTPUT_LIMIT')
                json.loads(raw)
                if target.exists() and target.read_bytes()!=raw:raise ValueError('EXISTING_EVIDENCE_DIFFERS')
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
                result['downloaded'][name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        except (OSError,ValueError,KeyError,TypeError) as error:
            # Do not print signed URLs, response bodies or credentials.
            reason=str(error) if type(error) is ValueError and str(error).isupper() else type(error).__name__
            result['errors'].append(dict(OWNER='UE_CAPTURE_COLLECTION',REASON_CODE=reason,
                INPUT_STATE=name,EXPECTED='bounded verified existing JSON output',
                ACTUAL='retrieval or validation failed',ACTION_TAKEN='retain successes; continue siblings'))
            receipt_path.write_text(json.dumps(result,indent=2))
            if not continue_independent:raise
        receipt_path.write_text(json.dumps(result,indent=2))
    events=remote.get('log') or '[]'
    events=json.loads(events) if isinstance(events,str) else events
    stages=[]
    driver_messages=[]
    for event in events:
        line=event.get('data','').strip()
        for part in line.splitlines():
            if any(word in part for word in ('libGLX','libGLdispatch','libX11','libEGL','vkCreateInstance','Failed to open','Could not get','loader_scanned_icd')) and 'https://' not in part and len(driver_messages)<40:
                driver_messages.append(part[:500])
        if not line.startswith('{'):continue
        try:row=json.loads(line)
        except ValueError:continue
        if 'stage' in row:
            stages.append({k:row[k] for k in ('stage','status','exit_code','reason','number','seconds','build_id','counts','actual') if k in row})
    result['stages']=stages
    result['vulkan_loader_messages']=driver_messages
    result['status']='PARTIAL' if result['errors'] else 'COLLECTED'
    receipt_path.write_text(json.dumps(result,indent=2))
    return result

def collect_capture_resource_subset(slug,destination):
    """Hash-verified resources from an existing capture archive, not another job.

    Keep fresh capture authority separate from resource-only supplement and old
    recordings. Stream tar; never extract logs, frames or an entire UE cache.
    """
    import tarfile
    destination=Path(destination)
    execution_path=destination/'stage2_execution_receipt.json'
    execution=json.loads(execution_path.read_text())
    if (execution.get('schema')!='SOLUM_STAGE2_EXECUTION_RECEIPT_V1'
            or execution.get('editor_exit')!=0 or execution.get('input_files_unchanged') is not True
            or execution.get('original_assets_resaved') is not False):
        raise ValueError('CAPTURE_RESOURCE_EXECUTION_AUTHORITY_REQUIRED')
    expected=execution['output_files']['runtime_capture_all50.tar.gz']
    if not 0<expected['bytes']<=64*1024*1024:raise ValueError('CAPTURE_RESOURCE_ARCHIVE_SIZE_LIMIT')
    saved=destination/'runtime_capture_all50.tar.gz'
    def file_digest(path):
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
        return h.hexdigest()
    if not saved.exists():
        headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()}
        remote={x['fileName']:x for x in list_outputs(slug,headers)['files']}['runtime_capture_all50.tar.gz']
        partial=saved.with_suffix(saved.suffix+'.part')
        offset=partial.stat().st_size if partial.exists() else 0
        if offset>expected['bytes']:raise ValueError('CAPTURE_RESOURCE_PARTIAL_OVERSIZE')
        request=urllib.request.Request(remote['url'],headers={'Range':f'bytes={offset}-'} if offset else {})
        if offset<expected['bytes']:
            with urllib.request.urlopen(request,timeout=60) as response:
                if offset and (response.status!=206 or not response.headers.get('Content-Range','').startswith(f'bytes {offset}-')):
                    raise ValueError('CAPTURE_RESOURCE_RESUME_RANGE_UNAVAILABLE')
                with partial.open('ab' if offset else 'wb') as stream:
                    size=offset
                    while True:
                        block=response.read(min(1024*1024,expected['bytes']-size+1))
                        if not block:break
                        size+=len(block)
                        if size>expected['bytes']:raise ValueError('CAPTURE_RESOURCE_ARCHIVE_OVERSIZE')
                        stream.write(block)
        if partial.stat().st_size!=expected['bytes'] or file_digest(partial)!=expected['sha256']:
            raise ValueError('CAPTURE_RESOURCE_ARCHIVE_HASH_MISMATCH')
        partial.replace(saved)
    if saved.stat().st_size!=expected['bytes'] or file_digest(saved)!=expected['sha256']:
        raise ValueError('CAPTURE_RESOURCE_EXISTING_ARCHIVE_HASH_MISMATCH')
    index=json.loads((destination/'runtime_capture/stage2_index.json').read_text())
    folders={row['folder'] for row in index['roots']}
    if execution['editor_version']!=index['engine_version']:raise ValueError('CAPTURE_RESOURCE_ENGINE_MISMATCH')
    allowed=set();binary_identities={}
    for folder in folders:
        if not re.fullmatch('[0-9a-f]{32}',folder):raise ValueError('CAPTURE_RESOURCE_FOLDER_INVALID')
        for row in json.loads((destination/'runtime_capture'/folder/'selected_resource_index.json').read_text())['rows']:
            if row.get('file'):allowed.add('runtime_capture/'+folder+'/'+row['file'])
            for source in row.get('files',[]):
                name='runtime_capture/'+folder+'/'+source['path']
                allowed.add(name);binary_identities[name]=source
    retained={};expanded=0
    with tarfile.open(saved,mode='r|gz') as archive:
        for member in archive:
            name=member.name.removeprefix('stage2/').removeprefix('./')
            if Path(name).is_absolute() or '..' in Path(name).parts or member.issym() or member.islnk():
                raise ValueError('CAPTURE_RESOURCE_UNSAFE_ARCHIVE_MEMBER')
            # Capture worker archives its output directory as stage2/, whereas
            # API individual outputs include the runtime_capture/ prefix.
            if name.split('/',1)[0] in folders:name='runtime_capture/'+name
            if name not in allowed:continue
            if not member.isfile() or not 0<member.size<=8*1024*1024:raise ValueError('CAPTURE_RESOURCE_MEMBER_SIZE_OR_TYPE')
            expanded+=member.size
            if expanded>32*1024*1024:raise ValueError('CAPTURE_RESOURCE_EXPANDED_LIMIT')
            data=archive.extractfile(member).read(member.size+1)
            if len(data)!=member.size:raise ValueError('CAPTURE_RESOURCE_MEMBER_TRUNCATED')
            identity=binary_identities.get(name)
            if identity and (identity['bytes']!=len(data) or identity['sha256']!=hashlib.sha256(data).hexdigest()):
                raise ValueError('CAPTURE_RESOURCE_ORIGINAL_BINARY_HASH_MISMATCH')
            target=destination/name
            if not target.resolve().is_relative_to(destination.resolve()):raise ValueError('CAPTURE_RESOURCE_TARGET_ESCAPE')
            if target.exists() and file_digest(target)!=hashlib.sha256(data).hexdigest():
                raise ValueError('CAPTURE_RESOURCE_EXISTING_DATA_DIFFERS')
            if not target.exists():target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
            retained[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    if allowed-set(retained):raise ValueError('CAPTURE_RESOURCE_MEMBERS_MISSING')
    result=dict(schema='solum.recorded-capture-resource-collection/v1',job=slug,
        execution_receipt=str(execution_path),execution_receipt_sha256=file_digest(execution_path),
        engine_version=execution['editor_version'],archive=expected,files=retained,
        particles_recaptured=True,old_capture_context_certified=False)
    (destination/'resource_collection_receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def collect_catalog_traces(slug,index_path,metadata_root,destination,
                           max_trace_bytes=24*1024*1024,total_budget_bytes=96*1024*1024):
    """Batch retrieval of EXISTING recorded states. Bounded RAM/disk, no UE job.

    Source hashes come from saved headers/recovery summaries, never downloads.
    Continue independent roots; resume verified files without redownloading.
    Oversized/unverified roots stay explicit rather than exhausting a phone.
    """
    if not slug.startswith('solum-') or '/' in slug:raise ValueError('INVALID_JOB_SLUG')
    index_path=Path(index_path);metadata_root=Path(metadata_root);destination=Path(destination)
    index=json.loads(index_path.read_text());destination.mkdir(parents=True,exist_ok=True)
    receipt_path=destination/'catalog_trace_collection_receipt.json'
    previous=json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
    if previous and previous.get('job')!=slug:raise ValueError('COLLECTION_JOB_IDENTITY_MISMATCH')
    result=dict(job=slug,index_sha256=hashlib.sha256(index_path.read_bytes()).hexdigest(),
        downloaded=dict(previous.get('downloaded',{})),reused=[],errors=[],deferred=[],
        scope='EXISTING_RECORDED_STATE_NOT_EXECUTION_PARITY')
    files={x['fileName']:x for x in list_outputs(slug,
        {'Authorization':'Bearer '+prior.TOKEN.read_text().strip()})['files']}
    spent=0
    def save():receipt_path.write_text(json.dumps(result,indent=2)+'\n')
    for source in index['roots']:
        folder=source.get('folder');name=None
        try:
            if not isinstance(folder,str) or not re.fullmatch('[0-9a-f]{32}',folder):
                raise ValueError('CATALOG_FOLDER_INVALID')
            # Failed partial traces never become complete playback inputs.
            if source.get('status')=='FAILED':continue
            candidates=[n for n in files if n in (
                'runtime_capture/'+folder+'/frames.jsonl.gz','recovered/'+folder+'/frames.jsonl.gz')]
            if not candidates:continue # Other completed job owns this root.
            if len(candidates)!=1:raise ValueError('CATALOG_REMOTE_TRACE_AMBIGUOUS')
            name=candidates[0];metadata_path=metadata_root/folder/'capture.json'
            if not metadata_path.is_file():raise ValueError('CATALOG_TRACE_SOURCE_HEADER_MISSING')
            metadata=json.loads(metadata_path.read_text());expected=metadata.get('canonical_state_sha256')
            if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):
                raise ValueError('CATALOG_TRACE_SOURCE_HASH_MISSING')
            if metadata.get('schema')=='SOLUM_UE_RECORDED_STATE_RECOVERY_V1':
                if expected!=source.get('canonical_state_sha256'):
                    raise ValueError('CATALOG_RECOVERY_INDEX_HASH_MISMATCH')
            elif metadata.get('system')!=source.get('asset_path'):
                raise ValueError('CATALOG_TRACE_SYSTEM_IDENTITY_MISMATCH')
            size=metadata.get('compressed_bytes')
            if size is not None and (size>max_trace_bytes or size>total_budget_bytes-spent):
                result['deferred'].append(dict(folder=folder,reason='TRACE_STORAGE_BUDGET',bytes=size));save();continue
            target=destination/output_relative_path(name,trace=True)
            old=result['downloaded'].get(name,{})
            if target.is_file() and old.get('canonical_state_sha256')==expected:
                raw=target.read_bytes()
                if len(raw)>max_trace_bytes or hashlib.sha256(raw).hexdigest()!=old.get('sha256'):
                    raise ValueError('CATALOG_TRACE_LOCAL_HASH_MISMATCH')
                result['reused'].append(name);save();continue
            allowance=min(max_trace_bytes,total_budget_bytes-spent)
            if allowance<=0:
                result['deferred'].append(dict(folder=folder,reason='TRACE_STORAGE_BUDGET'));save();continue
            with urllib.request.urlopen(files[name]['url'],timeout=90) as response:
                raw=response.read(allowance+1)
            if len(raw)>allowance:raise ValueError('CATALOG_TRACE_COMPRESSED_BOUND')
            # Stream decompression and JSON validation; no entire lifetime JSON.
            import io
            digest=hashlib.sha256();expanded=0;steps=0;last=-1
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                while True:
                    line=stream.readline(8*1024*1024+1)
                    if not line:break
                    expanded+=len(line)
                    if len(line)>8*1024*1024 or expanded>256*1024*1024:
                        raise ValueError('CATALOG_TRACE_EXPANDED_BOUND')
                    frame=json.loads(line);step=frame['step']
                    if not isinstance(step,int) or step!=last+1:
                        raise ValueError('CATALOG_TRACE_STEP_GAP')
                    last=step;steps+=1;digest.update(line)
            if not steps or digest.hexdigest()!=expected:
                raise ValueError('CATALOG_TRACE_SOURCE_HASH_MISMATCH')
            if target.exists() and hashlib.sha256(target.read_bytes()).digest()!=hashlib.sha256(raw).digest():
                raise ValueError('EXISTING_EVIDENCE_DIFFERS')
            target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():target.write_bytes(raw)
            result['downloaded'][name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                canonical_state_sha256=expected,steps=steps,source_header=str(metadata_path),
                source_header_sha256=hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
                source_asset=source['asset_path'],identity=metadata.get('identity','UNASSESSED'))
            spent+=len(raw);save()
        except (OSError,ValueError,KeyError,TypeError) as error:
            reason=str(error) if type(error) is ValueError and str(error).isupper() else type(error).__name__
            result['errors'].append(dict(OWNER='UE_CATALOG_TRACE_COLLECTION',REASON_CODE=reason,
                INPUT_STATE=name or folder,EXPECTED='bounded source-hash verified existing trace',
                ACTUAL='retrieval/validation failed',ACTION_TAKEN='quarantine root; continue siblings'))
            save()
    result['status']='PARTIAL' if result['errors'] or result['deferred'] else 'COLLECTED'
    result['new_bytes']=spent;save();return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--slug',required=True);p.add_argument('--names',nargs='+');p.add_argument('--destination',type=Path,required=True)
    p.add_argument('--owner-capture',type=Path)
    p.add_argument('--owner-resources',action='store_true')
    p.add_argument('--reference-video')
    p.add_argument('--continue-independent',action='store_true')
    p.add_argument('--catalog-traces',type=Path,help='Existing all-root source index; no new UE job')
    p.add_argument('--metadata-root',type=Path)
    a=p.parse_args()
    if a.catalog_traces:
        if not a.metadata_root:p.error('--catalog-traces requires --metadata-root')
        r=collect_catalog_traces(a.slug,a.catalog_traces,a.metadata_root,a.destination)
    elif a.reference_video:r=collect_reference_video(a.slug,a.reference_video,a.destination)
    elif a.owner_resources:r=collect_owner_resources(a.slug,a.destination)
    elif a.owner_capture:r=collect_owner_traces(a.slug,a.owner_capture,a.destination)
    elif a.names:r=collect(a.slug,a.names,a.destination,a.continue_independent)
    else:p.error('provide --names or --owner-capture')
    if a.catalog_traces:
        print(json.dumps(dict(job=r['job'],status=r['status'],downloaded=len(r['downloaded']),
            reused=len(r['reused']),new_bytes=r['new_bytes'],errors=r['errors'],deferred=r['deferred'])))
    else:print(json.dumps(dict(job=r['job'],downloaded=r['downloaded'],errors=r.get('errors',[]))))
