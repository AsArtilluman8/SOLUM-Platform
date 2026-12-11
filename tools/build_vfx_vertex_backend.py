"""Bounded one-object incremental backend candidate;no installation/active replace.
Run under existing CPU/resource guard. Retain old compute cache unchanged.
"""
import hashlib,json,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FORK=ROOT/'_work/filament_v1714_patchcheck'
OLD=ROOT/'_work/vfx_compute_native_v1'
OUT=ROOT/'_work/vfx_vertex_storage_backend_01'
BASE=FORK/'out/android-release/filament/lib/arm64-v8a/libbackend.a'
CLANG=Path('/data/data/com.termux/files/usr/bin/clang++')
AR=Path('/data/data/com.termux/files/usr/bin/llvm-ar')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def need(ok,why):
    if not ok:raise RuntimeError(why)
def save(value):
    temporary=OUT/'manifest.json.tmp';temporary.write_text(json.dumps(value,indent=2)+'\n');temporary.replace(OUT/'manifest.json')
def valid(folder,name,source,flags,hashes=None,compiler_version=None,resolved=None):
    obj=folder/name;stamp=folder/(name+'.json')
    if not obj.is_file() or not stamp.is_file():return None
    entry=json.loads(stamp.read_text());deps=entry.get('dependencies',{})
    if compiler_version is not None and entry.get('compiler_version')!=compiler_version:return None
    if entry.get('flags')!=flags or sha(obj)!=entry.get('object_sha256') or not deps:return None
    resolved={} if resolved is None else resolved
    normalized={}
    for p,digest in deps.items():
        if p not in resolved:resolved[p]=str(Path(p).resolve())
        normalized[resolved[p]]=digest
    if str(source.resolve()) not in normalized:return None
    # One immutable input snapshot per validation phase,not repeated hashing of
    # the same hundreds of headers for every completed object. Never cache
    # across invocations or across the compile/final-validation boundary.
    hashes={} if hashes is None else hashes
    for p,digest in normalized.items():
        if not Path(p).is_file():return None
        if p not in hashes:hashes[p]=sha(p)
        if hashes[p]!=digest:return None
    return entry
def main():
    OUT.mkdir(exist_ok=True)
    baseline=json.loads((OLD/'manifest.json').read_text())
    need(baseline['status']=='JNI_CANDIDATE_LINK_PASS','VERIFIED_COMPUTE_CACHE_REQUIRED')
    need(sha(BASE)==baseline['archive_baseline_sha256'],'BASE_ARCHIVE_CHANGED')
    flags=baseline['flags'];sources=[ROOT/path for path in sorted(baseline['source_identity'])]
    names=[p.name+'.o' for p in sources]
    need(len(sources)==baseline['required'] and len(set(names))==len(names),'ARCHIVE_MEMBER_CLOSURE')
    need(all(p.resolve().is_relative_to((FORK/'filament/backend/src/vulkan').resolve()) for p in sources),'SOURCE_SCOPE')
    receipt=dict(OWNER='F01_OPT_IN_VERTEX_STORAGE_BACKEND',status='SCANNING',required=len(names),completed=0,
        flags=flags,archive_baseline_sha256=sha(BASE),active_jni_replaced=False,gpu_executed=False,compiled_this_call=[])
    compiler_version=subprocess.check_output([str(CLANG),'--version'],text=True).splitlines()[0]
    receipt['compiler_version']=compiler_version
    save(receipt);pending=[];input_hashes={};resolved_paths={}
    for name,source in zip(names,sources):
        entry=valid(OUT,name,source,flags,input_hashes,compiler_version,resolved_paths)
        if entry is None:
            entry=valid(OLD,name,source,flags,input_hashes,compiler_version,resolved_paths)
            if entry is not None:
                shutil.copyfile(OLD/name,OUT/name)
                (OUT/(name+'.json')).write_text(json.dumps(entry,sort_keys=True)+'\n')
        if entry is not None:receipt['completed']+=1
        else:pending.append((name,source))
    if pending:
        name,source=pending[0];receipt.update(status='COMPILING',current_source=str(source));save(receipt)
        obj=OUT/(name+'.tmp.o');dep=OUT/(name+'.tmp.d')
        # Snapshot complete fork header closure once. A changing header cannot
        # create a trusted mixed-version object,even on the first new compile.
        before={}
        def snapshot(path):
            name=str(path.resolve())
            if name not in input_hashes:input_hashes[name]=sha(path)
            before[name]=input_hashes[name]
        for path in (FORK/'filament/backend').rglob('*.h'):snapshot(path)
        for p in (OLD/(name+'.json'),):
            if p.is_file():
                for path in json.loads(p.read_text()).get('dependencies',{}):
                    path=Path(path)
                    if path.is_file():snapshot(path)
        snapshot(source)
        command=[str(CLANG),*flags,'-MMD','-MF',str(dep),'-c',str(source),'-o',str(obj)]
        receipt['command']=command;save(receipt)
        run=subprocess.run(command,capture_output=True,text=True,timeout=80)
        (OUT/(name+'.log')).write_text(run.stdout+run.stderr)
        need(run.returncode==0,'COMPILE_NONZERO:'+name+':'+run.stderr[-1800:])
        dependencies=dep.read_text().replace('\\\n',' ').split(':',1)[1].split()
        dependencies=list(dict.fromkeys(str(Path(p).resolve()) for p in dependencies))
        need(all(p in before for p in dependencies),'NEW_DEPENDENCY_REQUIRES_REVIEW:'+name)
        need(all(sha(p)==before[p] for p in dependencies),'DEPENDENCY_CHANGED_DURING_COMPILE')
        obj.replace(OUT/name)
        entry=dict(flags=flags,dependencies={p:before[p] for p in dependencies},object_sha256=sha(OUT/name),
            compiler_version=compiler_version)
        (OUT/(name+'.json')).write_text(json.dumps(entry,sort_keys=True)+'\n')
        receipt['completed']+=1;receipt['compiled_this_call']=[name]
    if receipt['completed']==len(names):
        final_hashes={};final_paths={}
        need(all(valid(OUT,n,s,flags,final_hashes,compiler_version,final_paths) for n,s in zip(names,sources)),'FINAL_OBJECT_CLOSURE_CHANGED')
        candidate=OUT/'libbackend.tmp.a';shutil.copyfile(BASE,candidate)
        for mode,objects in [('r',[str(OUT/n) for n in names]),('s',[])]:
            p=subprocess.run([str(AR),mode,str(candidate),*objects],capture_output=True,text=True,timeout=20)
            need(p.returncode==0,'ARCHIVE_NONZERO:'+p.stderr[-1000:])
        candidate.replace(OUT/'libbackend.a')
        receipt.update(status='BACKEND_ARCHIVE_PASS',candidate_sha256=sha(OUT/'libbackend.a'))
    else:receipt['status']='OBJECT_BATCH_PASS'
    save(receipt);print(json.dumps({k:receipt[k] for k in ('status','completed','required','compiled_this_call')}))
if __name__=='__main__':
    try:main()
    except Exception as error:
        if OUT.is_dir():
            path=OUT/'manifest.json';r=json.loads(path.read_text()) if path.exists() else {}
            r.update(status='FAILED',REASON_CODE=type(error).__name__,ACTUAL=str(error)[-2500:],
                ACTION_TAKEN='preserve completed objects/active renderer;do not automatically repeat same failure');save(r)
        raise
