"""Cold local public-bundle boundary, not publishing or a legal-rights inference.
Canonical Java owners verify the pack; trusted explicit per-payload declarations
are hash-bound. Unknown/private/reference assets fail closed, even if inactive.
"""
import hashlib,json,os,tempfile,zipfile,errno
from pathlib import Path,PurePosixPath
MAX_FILES=128
MAX_TOTAL=64*1024**2
MAX_POLICY=256*1024

class PublicBundleError(ValueError):
    def __init__(self,reason,item='bundle'):
        self.receipt=dict(status='REJECTED',OWNER='VFX_PUBLIC_BUNDLE',REASON_CODE=reason,
            INPUT_STATE={'item':item},EXPECTED='VERIFIED_CLOSURE_AND_EXPLICIT_REDISTRIBUTION_DECLARATIONS',
            ACTUAL='PUBLIC_BUNDLE_NOT_PUBLISHED',ACTION_TAKEN='PRESERVE_PROJECT_AND_EXISTING_OUTPUT')
        super().__init__(reason)
def fail(reason,item='bundle'):raise PublicBundleError(reason,item)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def relative(root,name):
    if not isinstance(name,str) or not name or '\\'in name or len(name)>256:fail('PATH_INVALID')
    path=PurePosixPath(name)
    if path.is_absolute() or '..'in path.parts or str(path)!=name:fail('PATH_ESCAPE',name)
    target=root/name
    if not target.is_file() or target.is_symlink() or not target.resolve().is_relative_to(root):fail('PATH_OR_SYMLINK_INVALID',name)
    return target
def read(root,name,limit=20*1024**2):
    path=relative(root,name)
    if path.stat().st_size>limit:fail('FILE_BUDGET',name)
    with path.open('rb') as stream:raw=stream.read(limit+1)
    if len(raw)>limit:fail('FILE_BUDGET',name)
    return raw
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:fail('DUPLICATE_POLICY_KEY')
        out[k]=v
    return out
def policy_entries(document):
    if not isinstance(document,dict):fail('POLICY_SCHEMA')
    v2=document.get('schema')=='solum.vfx.public-rights/v2'
    if set(document)!=({'schema','assets','attachments'}if v2 else {'schema','assets'}) or document.get('schema')not in ('solum.vfx.public-rights/v1','solum.vfx.public-rights/v2'):fail('POLICY_SCHEMA')
    rows=document['assets']
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_FILES:fail('POLICY_BUDGET')
    result={}
    for r in rows:
        if not isinstance(r,dict) or set(r)!={'path','sha256','permission','basis','license','evidence','attribution','notices'}:fail('POLICY_ASSET_SCHEMA')
        if not isinstance(r['path'],str) or r['path']in result:fail('POLICY_DUPLICATE_PATH')
        if r['permission']!='REDISTRIBUTABLE':fail('PUBLIC_PERMISSION_DENIED',r['path'])
        if r['basis']not in ('OWN_PROCEDURAL','LICENSE_GRANT'):fail('RIGHTS_BASIS_UNSUPPORTED',r['path'])
        if any(not isinstance(r[k],str) or not r[k].strip() or len(r[k])>4096 for k in ('license','evidence','attribution')):fail('RIGHTS_DECLARATION_MISSING',r['path'])
        if r['license'].strip().upper()in ('UNKNOWN','UNASSESSED','PRIVATE','REFERENCE_ONLY'):fail('LICENSE_UNASSESSED',r['path'])
        if not isinstance(r['sha256'],str) or len(r['sha256'])!=64 or any(x not in '0123456789abcdef' for x in r['sha256']):fail('POLICY_HASH_FORMAT')
        if not isinstance(r['notices'],list) or len(r['notices'])>8 or (r['basis']=='LICENSE_GRANT' and not r['notices']):fail('LICENSE_NOTICE_REQUIRED',r['path'])
        result[r['path']]=r
    return result

def preview_profile(raw):
    """Cold settings for the existing bounded native host,not a world policy."""
    if len(raw)>8192:fail('PREVIEW_PROFILE_BUDGET')
    try:p=json.loads(raw,object_pairs_hook=unique)
    except (UnicodeError,ValueError):fail('PREVIEW_PROFILE_JSON')
    keys={'schema','backend','width','height','bloom','ambient_lux','receiver_lit','view_profile','clock_profile'}
    if not isinstance(p,dict)or not keys<=set(p)or set(p)-keys-{'origin','camera'} or p['schema']!='solum.vfx.preview-profile/v1':fail('PREVIEW_PROFILE_SCHEMA')
    if 'origin' in p:
        import math
        if not isinstance(p['origin'],list) or len(p['origin'])!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in p['origin']):fail('PREVIEW_PROFILE_ORIGIN')
    if 'camera' in p:
        import math
        c=p['camera']
        if not isinstance(c,list) or len(c)!=9 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in c):fail('PREVIEW_PROFILE_CAMERA')
        forward=[c[i+3]-c[i] for i in range(3)];up=c[6:]
        cross=[forward[1]*up[2]-forward[2]*up[1],forward[2]*up[0]-forward[0]*up[2],forward[0]*up[1]-forward[1]*up[0]]
        if sum(v*v for v in cross)<1e-10:fail('PREVIEW_PROFILE_CAMERA_DEGENERATE')
    if (p['backend']!='VULKAN'or p['view_profile']!='FILAMENT_DEFAULT'
            or p['clock_profile']!='ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME'):fail('PREVIEW_PROFILE_UNSUPPORTED')
    if any(type(p[k])is not int or not 384<=p[k]<=1280 for k in ('width','height'))or p['width']*p['height']>1024*1024:fail('PREVIEW_PROFILE_SIZE')
    if any(type(p[k])is not bool for k in ('bloom','receiver_lit')):fail('PREVIEW_PROFILE_BOOL')
    if type(p['ambient_lux'])not in (int,float)or not 0<=p['ambient_lux']<=100000:fail('PREVIEW_PROFILE_AMBIENT')
    return p

def attachments(root,policy,material_paths):
    rows=policy['attachments']
    if not isinstance(rows,list)or not 1<=len(rows)<=32:fail('ATTACHMENT_BUDGET')
    result={};masters=set();receipts=[];profiles=0
    for row in rows:
        if not isinstance(row,dict)or set(row)!={'path','role'}or not isinstance(row['path'],str)or row['path']in result:fail('ATTACHMENT_SCHEMA')
        raw=read(root,row['path'],256*1024);result[row['path']]=raw
        if row['role']=='MATERIAL_MASTER':
            from vfx_material_program import compile_program,strict_json
            try:masters.add(compile_program(strict_json(raw.decode()))['source_sha256'])
            except (ValueError,KeyError):fail('MATERIAL_MASTER_INVALID',row['path'])
        elif row['role']=='MATERIAL_INSTANCE_RECEIPT':
            try:receipt=json.loads(raw,object_pairs_hook=unique)
            except (ValueError,UnicodeError):fail('MATERIAL_INSTANCE_RECEIPT_INVALID',row['path'])
            receipts.append(receipt)
        elif row['role']=='PREVIEW_PROFILE':preview_profile(raw);profiles+=1
        else:fail('ATTACHMENT_ROLE',row['path'])
    if profiles!=1:fail('ONE_PREVIEW_PROFILE_REQUIRED')
    bindings={};sources=set()
    for name in material_paths:
        raw=read(root,name)
        try:fields=dict(line.split('\t',1)for line in raw.decode().splitlines()[1:]if '\t'in line)
        except UnicodeError:continue
        if fields.get('origin')!='SOLUM_AUTHORED':continue
        sources.add(fields.get('source.sha256'));bindings[digest(raw)]=(fields.get('source.sha256'),fields.get('program.sha256'))
    if sources!=masters:fail('EDITABLE_MATERIAL_SOURCE_CLOSURE')
    covered=set()
    for receipt in receipts:
        if (not isinstance(receipt,dict)or receipt.get('schema')!='solum.vfx.material-build/v1'
                or receipt.get('binding_sha256')not in bindings
                or bindings[receipt['binding_sha256']]!=(receipt.get('source_sha256'),receipt.get('binary_sha256'))):fail('INSTANCE_SOURCE_BINDING_MISMATCH')
        covered.add(receipt['binding_sha256'])
    if covered!=set(bindings):fail('MATERIAL_INSTANCE_RECEIPT_CLOSURE')
    return result

def publish_noreplace(source,target):
    """Linux/Android atomic publication; never fall back to overwriting rename."""
    try:
        import ctypes
        libc=ctypes.CDLL(None,use_errno=True)
        rename=getattr(libc,'renameat2',None)
        if rename is None:fail('ATOMIC_PUBLICATION_UNAVAILABLE')
        rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        rename.restype=ctypes.c_int
        if rename(-100,os.fsencode(source),-100,os.fsencode(target),1)!=0:
            if ctypes.get_errno()==errno.EEXIST:fail('OUTPUT_EXISTS')
            fail('ATOMIC_PUBLICATION_UNAVAILABLE')
    except (ImportError,AttributeError,OSError):fail('ATOMIC_PUBLICATION_UNAVAILABLE')

def export_bundle(project,output,*,rights,document='effect.svfx',pack='resources.svfxpack',authoring_config=None):
    from vfx_author import run
    root=Path(project).resolve(strict=True);output=Path(output).absolute()
    if output.exists() or output.is_symlink():fail('OUTPUT_EXISTS')
    policy_raw=read(root,rights,MAX_POLICY)
    try:policy=json.loads(policy_raw,object_pairs_hook=unique)
    except (UnicodeError,json.JSONDecodeError):fail('POLICY_JSON')
    grants=policy_entries(policy)
    payloads={document:read(root,document,4*1024**2),pack:read(root,pack,4*1024**2)}
    if len(payloads)!=2 or rights in payloads:fail('CONTROL_PATH_COLLISION')
    rows=run(root,dict(schema='solum.vfx.commands/v1',commands=[dict(op='pack.inventory',path=pack),
        dict(op='pack.open',path=pack),dict(op='load',path=document),dict(op='export'),dict(op='dependencies')]),**(authoring_config or {}))['results']
    if len(rows)!=5 or any(r['status']!='PASS' for r in rows):
        error=PublicBundleError('CANONICAL_PROJECT_REJECTED')
        error.receipt['ACTUAL']=dict(result_count=len(rows),rejected=[dict(op=str(r.get('op',''))[:64],
            reason=str(r.get('REASON_CODE','MISSING_REASON_FIELD'))[:256]) for r in rows if r.get('status')!='PASS'][:8])
        raise error
    if rows[3]['document'].encode()!=payloads[document]:fail('DOCUMENT_NONCANONICAL_OR_CHANGED')
    required={};sizes={}
    for r in rows[0]['resources']:
        name=r['path']
        if name in payloads:fail('RESOURCE_CONTROL_COLLISION',name)
        if name in required and required[name]!=r['sha256']:fail('ALIASED_RESOURCE_HASH_MISMATCH',name)
        required[name]=r['sha256'];sizes[name]=r['bytes']
    extra={}
    if policy['schema']=='solum.vfx.public-rights/v2':
        extra=attachments(root,policy,[r['path']for r in rows[0]['resources']if r['type']=='MATERIAL'])
        for name,raw in extra.items():
            if name in payloads or name in required or name==rights:fail('ATTACHMENT_PATH_COLLISION',name)
            required[name]=digest(raw);sizes[name]=len(raw)
    if set(required)!=set(grants):fail('RIGHTS_CLOSURE_MISMATCH')
    used=sum(map(len,payloads.values()))+len(policy_raw)
    # Admission precedes payload allocations, not merely the final ZIP write.
    if len(required)+3>MAX_FILES or used+sum(sizes.values())>MAX_TOTAL:fail('BUNDLE_BUDGET')
    notices={}
    for name,expected in required.items():
        raw=read(root,name)
        if digest(raw)!=expected or grants[name]['sha256']!=expected:fail('RESOURCE_OR_RIGHTS_HASH_MISMATCH',name)
        if len(raw)!=sizes[name]:fail('RESOURCE_SIZE_CHANGED',name)
        if used+len(raw)>MAX_TOTAL:fail('BUNDLE_BUDGET')
        used+=len(raw)
        payloads[name]=raw
        for notice in grants[name]['notices']:
            if not isinstance(notice,dict) or set(notice)!={'path','sha256'}:fail('NOTICE_SCHEMA',name)
            raw=read(root,notice['path'],65536)
            if digest(raw)!=notice['sha256']:fail('NOTICE_HASH_MISMATCH',name)
            if notice['path']in payloads or notice['path']in required or notice['path']==rights:fail('NOTICE_PATH_COLLISION',name)
            if notice['path']in notices and notices[notice['path']]!=raw:fail('NOTICE_CONFLICT',name)
            if notice['path']not in notices:
                if len(payloads)+len(notices)+2>MAX_FILES or used+len(raw)>MAX_TOTAL:fail('BUNDLE_BUDGET')
                used+=len(raw)
            notices[notice['path']]=raw
    payloads.update(notices);payloads[rights]=policy_raw
    if len(payloads)>MAX_FILES or sum(map(len,payloads.values()))>MAX_TOTAL:fail('BUNDLE_BUDGET')
    # Recheck every captured source immediately before publication. A changed
    # policy/payload cannot silently ride the earlier canonical verification.
    for name,raw in payloads.items():
        if read(root,name,max(len(raw),1))!=raw:fail('SOURCE_CHANGED_DURING_EXPORT',name)
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.solum-public-',suffix='.tmp',dir=output.parent)
    try:
        with os.fdopen(fd,'w+b') as stream:
            with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
                for name in sorted(payloads):
                    entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED
                    entry.external_attr=0o100644<<16;archive.writestr(entry,payloads[name])
            stream.flush();os.fsync(stream.fileno())
        publish_noreplace(temp,output)
    finally:
        Path(temp).unlink(missing_ok=True)
    return dict(status='LOCAL_PUBLIC_BUNDLE_BUILT_NOT_PUBLISHED',files=len(payloads),
        editable_composition=policy['schema']=='solum.vfx.public-rights/v2',
        source_payload_bytes=sum(map(len,payloads.values())),archive_bytes=output.stat().st_size,
        sha256=digest(output.read_bytes()),rights_basis='EXPLICIT_HASH_BOUND_DECLARATIONS_NOT_AUTOMATIC_LEGAL_DETERMINATION')
