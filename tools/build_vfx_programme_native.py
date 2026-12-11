"""Relink only changed SOLUM binding object against verified existing backend.

Cold diagnostic artefacts;never installs/replaces active JNI or rebuilds fork.
Run only under run_bounded CPU guard. Existing SDK/clang/JDK only.
"""
import argparse,hashlib,json,os,subprocess,zipfile,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SDK=Path('/data/data/com.termux/files/home/android-sdk')
FORK=ROOT/'_work/filament_v1714_patchcheck'
CACHE=ROOT/'_work/vfx_compute_native_v1'
SOURCES=[ROOT/'tools/device_reality_lab/probes/SolumVfxComputeProbe.cpp',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h',
    ROOT/'tools/device_reality_lab/probes/SolumVfxComputeProbe.java',
    ROOT/'tools/device_reality_lab/probes/SolumVfxAuthoredProgrammeProof.java',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxGpuProgramme.h',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxGpuResourceArena.h',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxResourceData.h',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxGpuVertexPort.h',
    ROOT/'tools/device_reality_lab/probes/SolumVfxVertexPortProof.java',
    ROOT/'tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.cpp',
    ROOT/'tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.java',
    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStageExecutionJni.cpp',
    ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxStageExecution.java',
    ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxStageProgramme.java',
    ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxIndexedMesh.java',
    ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxStageMeshInput.java',
    ROOT/'tools/device_reality_lab/probes/SolumVfxStageFactoryProof.java']

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def need(ok,reason):
    if not ok:raise RuntimeError(reason)
def run(command,**kwargs):
    r=subprocess.run([str(a) for a in command],capture_output=True,text=True,timeout=60,**kwargs)
    if r.returncode:raise RuntimeError('PROGRAMME_BUILD_COMMAND:'+str(command[0])+':'+r.stderr[-4000:])
def core_context(folder):
    if folder is None:return None,{}
    folder=Path(folder).resolve();path=folder/'compile_receipt.json';receipt=json.loads(path.read_bytes());jar=folder/'classes.jar'
    need(receipt.get('status')=='TARGETED_JAVA_COMPILE_PASS' and sha(jar)==receipt.get('artifact_sha256'),'CORE_JAR_IDENTITY')
    deps=dict(receipt['inputs_sha256'])
    for name,digest in deps.items():need(sha(name)==digest,'CORE_SOURCE_CHANGED:'+name)
    deps[str(jar)]=sha(jar);deps[str(path)]=sha(path)
    return jar,deps
def overlay_jar(target,classes,core):
    paths={p.relative_to(classes).as_posix():p for p in classes.rglob('*.class')}
    with zipfile.ZipFile(target,'w') as output:
        # Factory transport explicitly compiles its complete low-level source
        # closure. A compiler classpath is NOT permission to package the whole
        # editor/core jar (or accidentally depend on stale APK model classes).
        for name,path in paths.items():output.write(path,name)

def presenter_overlay(out,core,java_only=False,base_overlay=None):
    """Hash-verified changed-owner DEX over a retained full-core baseline.
    Never packages/recompiles the entire editor for a three-owner change.
    The baseline is an explicit previously executed diagnostic,not an APK guess.
    """
    lab=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
    current,deps=core_context(core);need(current is not None,'PRESENTER_CURRENT_CORE_REQUIRED')
    chain=[]
    if base_overlay:
        base_overlay=Path(base_overlay).resolve()
        need(base_overlay.parent==(ROOT/'_work').resolve() and base_overlay.name.startswith('vfx_programme_native_presenter_'),'PRESENTER_BASE_OVERLAY_SCOPE')
        previous=json.loads((base_overlay/'manifest.json').read_bytes())
        need(previous['status']=='PASS' and sha(base_overlay/'overlay.zip')==previous['overlay_sha256'],'PRESENTER_BASE_OVERLAY_IDENTITY')
        jars=[Path(p) for p in previous['inputs_sha256'] if p.endswith('/classes.jar') and '/target_integration/' in p]
        need(len(jars)==1,'PRESENTER_BASE_CORE_CLOSURE')
        base=jars[0].parent
        need(sha(jars[0])==previous['inputs_sha256'][str(jars[0])],'PRESENTER_BASE_CORE_BYTES_CHANGED')
        chain=[str(base_overlay/'overlay.zip'),*previous.get('base_chain',[previous['base_dex']])]
        need(len(chain)<=8 and len(chain)==len(set(chain)),'PRESENTER_OVERLAY_CHAIN_BUDGET')
        deps[str(base_overlay/'manifest.json')]=sha(base_overlay/'manifest.json')
        for p in chain:
            expected=previous['overlay_sha256'] if p==chain[0] else previous['inputs_sha256'].get(p)
            need(expected is not None and sha(p)==expected,'PRESENTER_BASE_CHAIN_CHANGED')
            deps[p]=expected
    else:base=lab/'target_integration/construction_instance_java_03'
    baseline=json.loads((base/'compile_receipt.json').read_bytes());basejar=base/'classes.jar'
    need(baseline['status']=='TARGETED_JAVA_COMPILE_PASS' and sha(basejar)==baseline['artifact_sha256'],'PRESENTER_BASE_CORE_IDENTITY')
    if base_overlay:cached=base_overlay/'overlay.zip'
    else:
        prior=json.loads((lab/'target_integration/material_roles_gpu_02/run_receipt.json').read_bytes())
        need(prior['compiled_artifact_sha256']==sha(basejar),'PRESENTER_BASE_EXECUTION_IDENTITY')
        cached=ROOT/'_work/vfx_studio_dex_cache'/prior['dex_cache_key']/'classes.dex'
        need(sha(cached)==cached.with_name('sha256.txt').read_text().strip(),'PRESENTER_BASE_DEX_IDENTITY')
        chain=[str(cached)]
    now=json.loads((Path(core)/'compile_receipt.json').read_bytes())['inputs_sha256'];old=baseline['inputs_sha256']
    need(not set(old)-set(now),'PRESENTER_REMOVED_SOURCE_REQUIRES_FULL_DEX')
    owners=[]
    import re
    for name,digest in now.items():
        if name.endswith('.java') and old.get(name)!=digest:
            source=Path(name);package=re.search(r'^package\s+([A-Za-z0-9_.]+)\s*;',source.read_text(),re.M)
            need(package is not None,'PRESENTER_OWNER_PACKAGE');owners.append(package[1].replace('.','/')+'/'+source.stem)
    out.mkdir(exist_ok=False);classes=out/'classes';classes.mkdir()
    probes=[ROOT/'tools/device_reality_lab/probes'/name for name in
        ('SolumVfxStagePresenterProof.java','SolumVfxVertexPortProof.java','SolumVfxDiagnosticPanic.java','SolumVfxComputeProbe.java')]
    deps.update({str(p):sha(p) for p in probes});deps[str(cached)]=sha(cached)
    receipt=dict(OWNER='F01_MAIN_PRESENTER_OVERLAY',status='RUNNING',inputs_sha256=deps,
        base_core_sha256=sha(basejar),base_dex=str(cached),base_dex_sha256=sha(cached),base_chain=chain,changed_owners=owners)
    def save():(out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    try:
        run(['javac','-J-Xmx128m','-source','8','-target','8','-proc:none','-sourcepath','',
            '-cp',':'.join(map(str,(current,SDK/'platforms/android-34/android.jar',ROOT/'_work/device_twin_java_prereq/filament/classes.jar'))),
            '-d',classes,*probes])
        jar=out/'changed.jar';written=set()
        with zipfile.ZipFile(jar,'w',compression=zipfile.ZIP_DEFLATED) as dst,zipfile.ZipFile(current) as src:
            for name in src.namelist():
                if any(name==owner+'.class' or name.startswith(owner+'$') for owner in owners):
                    dst.writestr(name,src.read(name));written.add(name)
            for path in classes.rglob('*.class'):
                name=path.relative_to(classes).as_posix();need(name not in written,'PRESENTER_CLASS_COLLISION');dst.write(path,name)
        receipt.update(status='JAVA_READY',java_ready=True,jar_sha256=sha(jar));save()
        if not java_only:
            presenter_dex(out);receipt.update(json.loads((out/'manifest.json').read_bytes()))
        return
    except BaseException as error:
        receipt.update(status='FAIL',REASON_CODE=type(error).__name__,ACTUAL=str(error),ACTION_TAKEN='PRESERVE_PHASE_NO_NATIVE_REBUILD');raise
    finally:save()

def presenter_dex(out,mode='release',seconds=80):
    receipt=json.loads((out/'manifest.json').read_bytes());jar=out/'changed.jar'
    need(receipt.get('java_ready') and receipt['jar_sha256']==sha(jar),'PRESENTER_STAMPED_JAVA_REQUIRED')
    deps=receipt['inputs_sha256']
    need(all(sha(p)==digest for p,digest in deps.items()),'PRESENTER_JAVA_INPUT_CHANGED')
    need(mode in('release','debug')and seconds in(80,160),'PRESENTER_DEX_BOUNDED_PROFILE')
    if receipt.get('status')=='FAIL':
        tag=sha(out/'manifest.json')[:16]
        for source in(out/'manifest.json',out/'dex_gc.log'):
            target=out/(source.stem+'_failed_'+tag+source.suffix)
            if source.exists()and not target.exists():shutil.copyfile(source,target)
    # Process-local affinity only;longer cold DEX uses the normal live thermal
    # guard,not an increase in CPU parallelism/RSS or a device setting change.
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    receipt.update(dex_mode=mode,dex_time_budget_seconds=seconds)
    def save():(out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    try:
        # Separate operation;do not recompile the stamped Java phase. Debug is
        # an opt-in diagnostic class transport,NOT release/performance proof.
        command=[str(SDK/'build-tools/35.0.0/d8'),'-JXmx256M',
            '-JXX:ActiveProcessorCount=1','-JXX:CICompilerCount=2',
            '-JXlog:gc:file='+str(out/'dex_gc.log')+':uptime:filecount=1,filesize=64K',
            '--'+mode,'--min-api','26','--lib',str(SDK/'platforms/android-34/android.jar'),
            '--output',str(out/'overlay.zip'),str(jar)]
        result=subprocess.run(command,capture_output=True,text=True,timeout=seconds)
        need(result.returncode==0,'PRESENTER_DEX_FAILED:'+result.stderr[-2000:])
        # Only declared hero payloads;no city/character/whole-repository scan.
        assets=ROOT/'apps/engine/src/main/assets';manifest='env/p63/vfx/hero/hero_resource_manifest.json'
        rows=json.loads((assets/manifest).read_bytes())['artifacts'];paths={manifest:sha(assets/manifest)}
        for row in rows:
            p=(assets/row['path']).resolve();need(p.is_relative_to(assets.resolve()) and sha(p)==row['sha256'],'PRESENTER_ASSET_IDENTITY')
            paths[row['path']]=sha(p)
        with zipfile.ZipFile(out/'assets.zip','w') as dst:
            for name,digest in paths.items():dst.write(assets/name,'assets/'+name)
        need(all(sha(p)==digest for p,digest in deps.items()),'PRESENTER_INPUT_CHANGED')
        previous={key:receipt.pop(key) for key in ('REASON_CODE','ACTUAL','ACTION_TAKEN') if key in receipt}
        if previous:receipt['previous_attempt']=previous
        receipt.update(status='PASS',overlay_sha256=sha(out/'overlay.zip'),assets_sha256=sha(out/'assets.zip'),asset_inputs=paths)
    except BaseException as error:
        receipt.update(status='FAIL',REASON_CODE=type(error).__name__,ACTUAL=str(error),ACTION_TAKEN='PRESERVE_PHASE_NO_NATIVE_REBUILD');raise
    finally:save()
    print(json.dumps(dict(status=receipt['status'],path=str(out),changed_owners=len(receipt['changed_owners']),native_recompiled=False)))
def refresh_link(out):
    path=out/'manifest.json';receipt=json.loads(path.read_text())
    need(receipt.get('native_ready') and receipt['status']=='NATIVE_PHASE_PASS','STAMPED_NATIVE_LINK_PHASE_REQUIRED')
    library=out/'libfilament-jni.so';need(sha(library)==receipt['native_sha256'],'PRE_LINK_NATIVE_CHANGED')
    for name,digest in receipt['native_source_sha256'].items():need(sha(name)==digest,'RELINK_NATIVE_SOURCE_CHANGED')
    for name,digest in receipt['native_dependencies'].items():need(sha(name)==digest,'RELINK_NATIVE_DEPENDENCY_CHANGED')
    for name,key in (('SolumVfxComputeProbe.o','object_sha256'),('SolumVfxDiagnosticPanic.o','panic_object_sha256'),
            ('SolumVfxStageExecutionJni.o','factory_object_sha256')):
        need(sha(out/name)==receipt[key],'RELINK_NATIVE_OBJECT_CHANGED')
    tag=receipt['native_sha256'][:16]
    for source,target in ((path,out/('manifest_pre_exports_'+tag+'.json')),(library,out/('native_pre_exports_'+tag+'.so'))):
        if not target.exists():shutil.copyfile(source,target)
        else:need(sha(target)==sha(source),'RELINK_ARCHIVE_CONFLICT')
    command=receipt['link_command'];active=FORK/'out/cmake-filament-jni-arm64-v5/libfilament-jni.so';active_hash=sha(active)
    # The previous link.d identifies actual object/archive/script inputs;hash
    # before/after this relink. Only the reviewed export map is intentionally new.
    dependency_text=(out/'link.d').read_text().replace('\\\n',' ')
    # LLD appends empty phony dependency rules after the first logical rule.
    # Those "file:" targets are not additional linker input filenames.
    names=dependency_text.splitlines()[0].split(':',1)[1].split();inputs={}
    for name in names:
        p=Path(name)
        if not p.is_absolute():p=active.parent/p
        p=p.resolve();need(p.is_file(),'RELINK_DEPENDENCY_MISSING:'+str(p));inputs[str(p)]=sha(p)
    script=FORK/'android/filament-android/libfilament-jni.map';inputs[str(script)]=sha(script)
    run(command,cwd=active.parent)
    need(all(sha(p)==digest for p,digest in inputs.items()),'RELINK_INPUT_CHANGED')
    need(sha(active)==active_hash,'RELINK_ACTIVE_JNI_CHANGED')
    symbols=subprocess.check_output(['/data/data/com.termux/files/usr/bin/llvm-nm','-D','--defined-only',str(library)],text=True)
    need(all('Java_com_solum_engine_vfx_SolumVfxStageExecution_'+name in symbols
        for name in ('nApi','nCreate','nEntity','nReady','nStep','nClose')),'PRODUCT_JNI_EXPORTS_MISSING')
    receipt.update(native_sha256=sha(library),link_inputs=inputs,product_jni_exports=True,native_recompiled=False)
    path.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status='NATIVE_EXPORT_RELINK_PASS',path=str(out),native_recompiled=False)))
def resume_overlay(out,refresh=False,core=None):
    # An interrupted DEX phase must not trigger another backend/native build.
    # Fresh Java compilation is required when its earlier phase was unstamped.
    path=out/'manifest.json';receipt=json.loads(path.read_text())
    need(receipt.get('native_ready') and receipt.get('status') in
        (('RUNNING','FAIL','NATIVE_PHASE_PASS','PASS') if refresh else ('RUNNING','FAIL','NATIVE_PHASE_PASS')),'RESUMABLE_NATIVE_PHASE_REQUIRED')
    if receipt.get('status')=='PASS':
        old=out/'overlay.zip';need(sha(old)==receipt['overlay_sha256'],'PREVIOUS_OVERLAY_CHANGED')
        tag=receipt['overlay_sha256'][:16]
        for source,target in ((path,out/('manifest_prior_'+tag+'.json')),(old,out/('overlay_prior_'+tag+'.zip'))):
            if target.exists():need(sha(source)==sha(target),'PREVIOUS_EVIDENCE_ARCHIVE_CONFLICT')
            else:shutil.copyfile(source,target)
    for name,digest in receipt['native_source_sha256'].items():need(sha(name)==digest,'RESUME_NATIVE_SOURCE_CHANGED')
    for name,digest in receipt['native_dependencies'].items():need(sha(name)==digest,'RESUME_NATIVE_DEPENDENCY_CHANGED')
    need(sha(out/'libfilament-jni.so')==receipt['native_sha256'],'RESUME_NATIVE_BYTES_CHANGED')
    cache=ROOT/'_work/vfx_vertex_storage_backend_01' if receipt['backend_profile']=='OPT_IN_STORAGE_VERTEX' else CACHE
    backend=json.loads((cache/'manifest.json').read_text());archive=cache/'libbackend.a'
    need(sha(archive)==backend['candidate_sha256'] and str(archive) in receipt['link_command'],'RESUME_LINKED_BACKEND_MISMATCH')
    active=FORK/'out/cmake-filament-jni-arm64-v5/libfilament-jni.so';active_hash=sha(active)
    corejar,coredeps=core_context(core)
    inputs={str(p):sha(p) for p in SOURCES};inputs.update(coredeps)
    receipt.update(status='RUNNING_OVERLAY_RESUME',source_sha256=inputs,archive_sha256=sha(archive),
        active_jni_sha256=active_hash,backend_recompiled=False,native_recompiled=False)
    def save():path.write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    try:
        classes=Path(tempfile.mkdtemp(prefix='overlay_classes_',dir=out))
        run(['javac','-J-Xmx128m','-source','8','-target','8','-cp',
            (str(corejar)+':' if corejar else '')+str(SDK/'platforms/android-34/android.jar')+':'+str(ROOT/'_work/device_twin_java_prereq/filament/classes.jar'),
            '-d',classes,*[p for p in SOURCES if p.suffix=='.java']])
        jarfile=classes.with_suffix('.jar');overlay=classes.with_suffix('.zip')
        overlay_jar(jarfile,classes,corejar)
        receipt.update(java_ready=True,classes_jar=str(jarfile),classes_jar_sha256=sha(jarfile));save()
        run([SDK/'build-tools/35.0.0/d8','-JXmx128M','--release','--min-api','26',
            '--lib',SDK/'platforms/android-34/android.jar','--output',overlay,jarfile])
        with zipfile.ZipFile(overlay) as jar:
            need(jar.testzip() is None and 'classes.dex' in jar.namelist(),'RESUME_DEX_ARCHIVE_INVALID')
            need(jar.read('classes.dex').startswith(b'dex\n'),'RESUME_DEX_HEADER_INVALID')
        need(all(sha(p)==digest for p,digest in inputs.items()),'RESUME_SOURCE_CHANGED')
        need(all(sha(p)==digest for p,digest in receipt['native_dependencies'].items()),'RESUME_NATIVE_DEPENDENCY_CHANGED')
        need(sha(active)==active_hash,'RESUME_ACTIVE_JNI_CHANGED')
        overlay.replace(out/'overlay.zip')
        prior_failure={key:receipt.pop(key) for key in
            ('REASON_CODE','INPUT_STATE','EXPECTED','ACTUAL','ACTION_TAKEN') if key in receipt}
        if prior_failure:receipt['previous_attempt']=prior_failure
        receipt.update(status='PASS',overlay_sha256=sha(out/'overlay.zip'),
            NEXT_ACTION='Actual guarded vertex consumer/SOURCE regression;not product factory/history acceptance')
    except BaseException as error:
        receipt.update(status='FAIL',REASON_CODE=type(error).__name__,INPUT_STATE='Stamped native-ready candidate,Java overlay resume',
            EXPECTED='fresh Java+DEX with same pinned native dependency closure',ACTUAL=str(error),
            ACTION_TAKEN='Preserve candidate/phase receipts;no native rebuild or active replacement')
        raise
    finally:save()
    print(json.dumps(dict(status=receipt['status'],path=str(out),native_recompiled=False)))
def reuse_native_candidate(source,out,core):
    """New Java-only candidate over a strictly unchanged retained native phase.

    Keep the old candidate and all its receipts byte-identical. No linker,
    backend rebuild or APK change is authorized by this operation.
    """
    source=Path(source).resolve()
    need(source.parent==(ROOT/'_work').resolve() and source.name.startswith('vfx_programme_native_'),'REUSE_NATIVE_SCOPE')
    old=source/'manifest.json';receipt=json.loads(old.read_bytes())
    need(receipt.get('status')=='PASS' and receipt.get('native_ready') and not receipt.get('active_jni_replaced'),'REUSE_NATIVE_READY_REQUIRED')
    for key in ('native_source_sha256','native_dependencies'):
        need(bool(receipt.get(key)),'REUSE_NATIVE_CLOSURE_REQUIRED:'+key)
        for name,digest in receipt[key].items():need(sha(name)==digest,'REUSE_NATIVE_DEPENDENCY_CHANGED:'+name)
    library=source/'libfilament-jni.so'
    need(sha(library)==receipt['native_sha256'],'REUSE_NATIVE_BYTES_CHANGED')
    # Preflight core identity BEFORE publishing a candidate directory.
    core_context(core)
    out.mkdir(exist_ok=False)
    (out/'libfilament-jni.so').symlink_to(library)
    receipt.update(status='NATIVE_PHASE_PASS',gpu_executed=False,
        reused_native_from=str(source),reused_native_manifest_sha256=sha(old),
        native_recompiled=False,backend_recompiled=False,
        NEXT_ACTION='Fresh current Java/DEX only;old native and old evidence preserved')
    inherited={key:receipt.pop(key) for key in
        ('REASON_CODE','INPUT_STATE','EXPECTED','ACTUAL','ACTION_TAKEN') if key in receipt}
    if inherited:receipt['retained_manifest_previous_attempt']=inherited
    (out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    resume_overlay(out,core=core)

def population_overlay(out):
    """Small diagnostic DEX,not the main presenter or a generic factory DEX.
    Reuse native phase;never restart its backend/compiler work for transport.
    """
    path=out/'manifest.json';receipt=json.loads(path.read_bytes())
    need(receipt['status']=='NATIVE_PHASE_PASS'and receipt.get('native_ready'),'POPULATION_NATIVE_PHASE_REQUIRED')
    for key in('native_source_sha256','native_dependencies'):
        for name,digest in receipt[key].items():need(sha(name)==digest,'POPULATION_NATIVE_DEPENDENCY_CHANGED:'+name)
    need(sha(out/'libfilament-jni.so')==receipt['native_sha256'],'POPULATION_NATIVE_BYTES_CHANGED')
    sources=[ROOT/'tools/device_reality_lab/probes'/name for name in('SolumVfxComputeProbe.java','SolumVfxDiagnosticPanic.java')]
    inputs={str(p):sha(p)for p in sources};classes=out/'population_classes';classes.mkdir(exist_ok=False)
    run(['javac','-J-Xmx128m','-source','8','-target','8','-sourcepath','',
        '-cp',str(SDK/'platforms/android-34/android.jar')+':'+str(ROOT/'_work/device_twin_java_prereq/filament/classes.jar'),
        '-d',classes,*sources])
    jarfile=out/'population_classes.jar';overlay_jar(jarfile,classes,None)
    run([SDK/'build-tools/35.0.0/d8','-JXmx128M','--debug','--min-api','26',
        '--lib',SDK/'platforms/android-34/android.jar','--output',out/'overlay.zip',jarfile])
    need(all(sha(p)==digest for p,digest in inputs.items()),'POPULATION_JAVA_CHANGED_DURING_BUILD')
    with zipfile.ZipFile(out/'overlay.zip')as z:
        need(z.testzip()is None and z.read('classes.dex').startswith(b'dex\n'),'POPULATION_DEX_INVALID')
    receipt.update(status='PASS',overlay_scope='SOURCE_POPULATION_DIAGNOSTIC_ONLY',overlay_mode='DEBUG',
        overlay_sha256=sha(out/'overlay.zip'),population_java_sha256=inputs,
        source_sha256={str(p):sha(p)for p in SOURCES},
        NEXT_ACTION='Guarded aggregate source-population GPU packet;not main renderer or whole-group proof')
    path.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(dict(status=receipt['status'],scope=receipt['overlay_scope'])))

def dex_class_names(path):
    """Read class definitions ONLY,not a DEX rewriter/verifier.
    AOSP https://source.android.com/docs/core/runtime/dex-format
    Classic035..040 little-endian only;unknown/container formats fail closed.
    """
    import struct
    path=Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path)as archive:
            entries=[i for i in archive.infolist()if i.filename.startswith('classes')and i.filename.endswith('.dex')]
            need(entries and sum(i.file_size for i in entries)<=32*1024*1024,'OVERLAY_DEX_READ_BUDGET')
            blobs=[archive.read(i)for i in entries]
    else:
        need(path.stat().st_size<=32*1024*1024,'OVERLAY_DEX_READ_BUDGET');blobs=[path.read_bytes()]
    names=set()
    for raw in blobs:
        need(len(raw)>=112 and raw[:4]==b'dex\n'and raw[4:7]in(b'035',b'037',b'038',b'039',b'040')
            and raw[7]==0,'OVERLAY_DEX_CLASSIC_FORMAT_REQUIRED')
        def word(at):
            need(0<=at<=len(raw)-4,'OVERLAY_DEX_OFFSET_RANGE');return struct.unpack_from('<I',raw,at)[0]
        need(word(32)==len(raw)and word(36)==112 and word(40)==0x12345678,'OVERLAY_DEX_HEADER_REQUIRED')
        strings,string_at=word(56),word(60);types,type_at=word(64),word(68);classes,class_at=word(96),word(100)
        for count,start,stride in((strings,string_at,4),(types,type_at,4),(classes,class_at,32)):
            need(count<=1000000 and start%4==0 and start+count*stride<=len(raw),'OVERLAY_DEX_TABLE_RANGE')
        for index in range(classes):
            type_index=word(class_at+index*32);need(type_index<types,'OVERLAY_DEX_CLASS_TYPE_RANGE')
            string_index=word(type_at+type_index*4);need(string_index<strings,'OVERLAY_DEX_DESCRIPTOR_RANGE')
            at=word(string_at+string_index*4)
            for byte in range(5):
                need(at<len(raw),'OVERLAY_DEX_STRING_RANGE');value=raw[at];at+=1
                if not value&128:break
            else:raise ValueError('OVERLAY_DEX_STRING_LENGTH_ENCODING')
            end=raw.find(b'\0',at,min(at+2049,len(raw)))
            need(end>at and raw[at:at+1]==b'L'and raw[end-1:end]==b';','OVERLAY_DEX_CLASS_DESCRIPTOR')
            name=raw[at:end];need(name not in names,'OVERLAY_DEX_DUPLICATE_CLASS');names.add(name)
    return names

def compose_presenter_overlay(out,base,override):
    """Reuse proven main classes,override ONLY the changed diagnostic helpers.
    No D8/core/backend rebuild and no overwrite of either retained revision.
    Binary public API inclusion is checked before publishing the class chain.
    """
    base=Path(base).resolve();override=Path(override).resolve()
    for path in(base,override):
        need(path.parent==(ROOT/'_work').resolve()and path.name.startswith('vfx_programme_native_'),
            'COMPOSE_OVERLAY_REPO_SCOPE')
    prior=json.loads((base/'manifest.json').read_bytes());current=json.loads((override/'manifest.json').read_bytes())
    need(prior['status']=='PASS'and current['status']=='PASS'
        and current.get('overlay_scope')=='SOURCE_POPULATION_DIAGNOSTIC_ONLY','COMPOSE_OVERLAY_INPUT_PROFILES')
    need(sha(base/'overlay.zip')==prior['overlay_sha256']and sha(base/'changed.jar')==prior['jar_sha256']
        and sha(base/'assets.zip')==prior['assets_sha256'],'COMPOSE_OVERLAY_RETAINED_BYTES')
    need(sha(override/'overlay.zip')==current['overlay_sha256'],'COMPOSE_OVERLAY_CURRENT_BYTES')
    replacements=current['population_java_sha256'];deps=dict(prior['inputs_sha256'])
    for path,digest in deps.items():
        actual=sha(path)
        need(actual==digest or path in replacements and actual==replacements[path],'COMPOSE_OVERLAY_UNREVIEWED_DRIFT:'+path)
    for path,digest in replacements.items():need(sha(path)==digest,'COMPOSE_OVERLAY_HELPER_DRIFT')
    classes=['com.google.android.filament.SolumVfxComputeProbe','com.google.android.filament.SolumVfxDiagnosticPanic']
    api=[]
    for owner in classes:
        surfaces=[]
        for jar in(base/'changed.jar',override/'population_classes.jar'):
            r=subprocess.run(['javap','-public','-s','-classpath',str(jar),owner],capture_output=True,text=True,timeout=15)
            need(r.returncode==0,'COMPOSE_OVERLAY_PUBLIC_API_UNAVAILABLE:'+owner)
            lines=[line.strip()for line in r.stdout.splitlines()]
            surface=set()
            for index,line in enumerate(lines):
                if line.startswith('public ')and line.endswith(';'):
                    need(index+1<len(lines)and lines[index+1].startswith('descriptor:'),'COMPOSE_OVERLAY_API_DESCRIPTOR')
                    surface.add(line+' '+lines[index+1])
            need(surface,'COMPOSE_OVERLAY_EMPTY_PUBLIC_API');surfaces.append(surface)
        need(surfaces[0]<=surfaces[1],'COMPOSE_OVERLAY_REMOVED_PUBLIC_API:'+owner)
        api.append(dict(owner=owner,retained_members=len(surfaces[0]),current_members=len(surfaces[1])))
    candidates=[str(base/'overlay.zip'),*prior.get('base_chain',[prior['base_dex']])]
    need(len(candidates)==len(set(candidates)),'COMPOSE_OVERLAY_DUPLICATE_CHAIN')
    deps.update(replacements)
    seen=dex_class_names(override/'overlay.zip');chain=[];shadowed=[]
    for path in candidates:
        digest=sha(path)
        need(path==str(base/'overlay.zip')or digest==prior['inputs_sha256'].get(path),'COMPOSE_OVERLAY_BASE_CHAIN_CHANGED')
        deps[path]=digest
        definitions=dex_class_names(path)
        # Android resolves the earlier definition. Drop ONLY a layer whose
        # EVERY definition already exists earlier,including D8 synthetics.
        # No file deletion,no guessed dependency pruning,no raised chain cap.
        if definitions and definitions<=seen:shadowed.append(dict(path=path,sha256=digest,classes=len(definitions)))
        else:chain.append(path);seen.update(definitions)
    need(len(chain)<=8,'COMPOSE_OVERLAY_CHAIN_BUDGET')
    deps[str(base/'manifest.json')]=sha(base/'manifest.json')
    deps[str(override/'manifest.json')]=sha(override/'manifest.json')
    out.mkdir(exist_ok=False)
    (out/'overlay.zip').symlink_to(override/'overlay.zip');(out/'assets.zip').symlink_to(base/'assets.zip')
    receipt=dict(prior,OWNER='EXISTING_MAIN_OVERLAY_WITH_VERIFIED_HELPER_OVERRIDE',inputs_sha256=deps,
        base_chain=chain,overlay_sha256=current['overlay_sha256'],composition_public_api=api,
        composition_base=str(base),composition_override=str(override),classes_recompiled=0,shader_compiles=0,
        fully_shadowed_layers=shadowed,
        scope='Diagnostic classpath reuse only;main runtime must be executed separately,not new VFX readiness')
    (out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(dict(status='PASS',scope=receipt['scope'],classes_recompiled=0)))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True)
    parser.add_argument('--projection-only',action='store_true',help='Compile fixed pure GPU vertex projection to a reproducible header candidate only')
    parser.add_argument('--vertex-port',action='store_true',help='Use separately guarded authorized opt-in backend archive')
    parser.add_argument('--resume-overlay',action='store_true',help='Reuse stamped native-ready phase;fresh Java/D8 only')
    parser.add_argument('--refresh-overlay',action='store_true',help='Preserve PASS manifest/DEX before refreshing Java-only diagnostic')
    parser.add_argument('--native-only',action='store_true',help='Stamp native link then finish Java in a separate guarded phase')
    parser.add_argument('--population-overlay',action='store_true',help='Small source-population diagnostic DEX over native-ready phase;not main renderer')
    parser.add_argument('--compose-presenter-overlay',action='store_true',help='Compose retained main DEX with current helper DEX after public-API/identity checks')
    parser.add_argument('--prepare-native-objects',action='store_true',help='Stamp first binding objects before separate factory/link audit;requires native-only')
    parser.add_argument('--resume-native-objects',action='store_true',help='Resume exact hash-pinned binding objects;no repeated compilation')
    parser.add_argument('--refresh-link',action='store_true',help='Relink stamped objects after bounded JNI export-map integration')
    parser.add_argument('--core',type=Path,help='Current source/hash-verified targeted VFX core jar;not an asset-selected classpath')
    parser.add_argument('--presenter-overlay',action='store_true',help='Build only changed main-consumer owners over verified retained full-core DEX')
    parser.add_argument('--presenter-java-only',action='store_true',help='Stamp only Java phase of main-consumer overlay')
    parser.add_argument('--presenter-dex-only',action='store_true',help='Resume stamped main-consumer Java phase without compiling it again')
    parser.add_argument('--presenter-dex-mode',choices=('release','debug'),default='release',help='Diagnostic class transport only;debug is not release/performance evidence')
    parser.add_argument('--presenter-dex-seconds',type=int,choices=(80,160),default=80,help='160 requires outer live-thermal guard;one CPU/RSS unchanged')
    parser.add_argument('--presenter-base',type=Path,help='Verified prior main-consumer overlay;rebuild only subsequent changed owners')
    parser.add_argument('--reuse-native-from',type=Path,help='New current Java-only candidate over unchanged verified native;old proof preserved')
    args=parser.parse_args()
    need(not(args.prepare_native_objects and args.resume_native_objects),'NATIVE_OBJECT_PHASE_CONFLICT')
    need(not(args.prepare_native_objects or args.resume_native_objects)or args.native_only,'NATIVE_OBJECT_PHASE_REQUIRES_NATIVE_ONLY')
    out=Path(args.output).absolute();need(out.parent.resolve()==(ROOT/'_work').resolve() and out.name.startswith('vfx_programme_native_'),'OUTPUT_SCOPE')
    if args.compose_presenter_overlay:
        need(args.presenter_base and args.reuse_native_from and not any((args.population_overlay,args.native_only,args.presenter_overlay)),
            'COMPOSE_OVERLAY_EXPLICIT_INPUTS_REQUIRED')
        return compose_presenter_overlay(out,args.presenter_base,args.reuse_native_from)
    if args.population_overlay:
        need(not any((args.native_only,args.presenter_overlay,args.resume_overlay)),
            'POPULATION_OVERLAY_MODE_CONFLICT')
        if args.reuse_native_from:
            source=args.reuse_native_from.resolve()
            need(source.parent==(ROOT/'_work').resolve()and source.name.startswith('vfx_programme_native_'),
                'POPULATION_REUSE_NATIVE_SCOPE')
            prior=source/'manifest.json';retained=json.loads(prior.read_bytes())
            need(retained['status']=='PASS'and retained.get('overlay_scope')=='SOURCE_POPULATION_DIAGNOSTIC_ONLY',
                'POPULATION_REUSE_READY_REQUIRED')
            for key in('native_source_sha256','native_dependencies'):
                for name,digest in retained[key].items():need(sha(name)==digest,'POPULATION_REUSE_NATIVE_CHANGED:'+name)
            need(sha(source/'libfilament-jni.so')==retained['native_sha256'],'POPULATION_REUSE_NATIVE_BYTES_CHANGED')
            out.mkdir(exist_ok=False);(out/'libfilament-jni.so').symlink_to(source/'libfilament-jni.so')
            retained.update(status='NATIVE_PHASE_PASS',reused_native_from=str(source),
                reused_native_manifest_sha256=sha(prior),native_recompiled=False)
            (out/'manifest.json').write_text(json.dumps(retained,indent=2)+'\n')
        return population_overlay(out)
    if args.projection_only:
        need(not out.exists(),'OUTPUT_EXISTS');out.mkdir()
        source=ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxVertexProjection.comp'
        compiler=Path('/data/data/com.termux/files/usr/bin/glslc');binary=out/'vertex_projection.spv'
        run([compiler,'--target-env=vulkan1.1','-O',source,'-o',binary])
        import struct
        raw=binary.read_bytes();need(len(raw)>=20 and len(raw)%4==0,'PROJECTION_SPIRV_INVALID')
        words=struct.unpack('<'+'I'*(len(raw)//4),raw);need(words[0]==0x07230203,'PROJECTION_SPIRV_MAGIC')
        header='#pragma once\n#include <cstdint>\nnamespace solum::vfx {\n'
        header+='// Generated from SolumVfxVertexProjection.comp with glslc Vulkan1.1 -O.\n'
        header+='inline constexpr char VERTEX_PROJECTION_SOURCE_SHA256[]="'+sha(source)+'";\n'
        header+='inline constexpr uint32_t VERTEX_PROJECTION_SPIRV[]={\n'
        header+='\n'.join('    '+','.join('0x%08xu'%v for v in words[i:i+8])+','for i in range(0,len(words),8))
        header+='\n};\n}\n'
        (out/'SolumVfxVertexProjectionShader.h').write_text(header)
        (out/'manifest.json').write_text(json.dumps(dict(status='PROJECTION_SHADER_COMPILE_PASS_NOT_RUNTIME',
            source=str(source),source_sha256=sha(source),compiler=str(compiler),compiler_sha256=sha(compiler),
            spirv_sha256=sha(binary),words=len(words),header_sha256=sha(out/'SolumVfxVertexProjectionShader.h')),indent=2)+'\n')
        print(json.dumps(dict(status='PROJECTION_SHADER_COMPILE_PASS_NOT_RUNTIME',words=len(words),output=str(out))))
        return
    if args.reuse_native_from:
        need(not any((args.presenter_dex_only,args.presenter_overlay,args.refresh_link,args.resume_overlay,args.refresh_overlay,args.native_only,args.vertex_port)),'REUSE_NATIVE_MODE_CONFLICT')
        return reuse_native_candidate(args.reuse_native_from,out,args.core)
    if args.presenter_dex_only:return presenter_dex(out,args.presenter_dex_mode,args.presenter_dex_seconds)
    if args.presenter_overlay:return presenter_overlay(out,args.core,args.presenter_java_only,args.presenter_base)
    if args.refresh_link:return refresh_link(out)
    need(not(args.resume_overlay and args.refresh_overlay),'OVERLAY_MODE_CONFLICT')
    if args.resume_overlay or args.refresh_overlay:return resume_overlay(out,args.refresh_overlay,args.core)
    corejar,coredeps=(None,{}) if args.native_only else core_context(args.core)
    previous=None
    if args.resume_native_objects:
        previous=json.loads((out/'manifest.json').read_bytes())
        need(previous['status']=='NATIVE_BINDING_OBJECTS_READY','NATIVE_OBJECT_PHASE_REQUIRED')
        for name,digest in previous['prepared_source_sha256'].items():need(sha(name)==digest,'PREPARED_NATIVE_SOURCE_CHANGED')
        for name,digest in previous['prepared_dependencies'].items():need(sha(name)==digest,'PREPARED_NATIVE_DEPENDENCY_CHANGED')
        for name,digest in previous['prepared_objects'].items():need(sha(out/name)==digest,'PREPARED_NATIVE_OBJECT_CHANGED')
    else:out.mkdir(exist_ok=False)
    receipt=dict(OWNER='F01_EXISTING_BACKEND_RELINK',status='RUNNING',production_runtime=False,active_jni_replaced=False,gpu_executed=False)
    def save():(out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    try:
        baseline=json.loads((CACHE/'manifest.json').read_bytes())
        need(baseline['status']=='JNI_CANDIDATE_LINK_PASS','VERIFIED_NATIVE_CACHE_REQUIRED')
        cache=ROOT/'_work/vfx_vertex_storage_backend_01' if args.vertex_port else CACHE
        backend=json.loads((cache/'manifest.json').read_bytes())
        need(backend['status']==('BACKEND_ARCHIVE_PASS' if args.vertex_port else 'JNI_CANDIDATE_LINK_PASS'),'BACKEND_CANDIDATE_NOT_READY')
        need(backend['flags']==baseline['flags'] and backend['required']==baseline['required'],'BACKEND_PROFILE_CHANGED')
        archive=cache/'libbackend.a';need(sha(archive)==backend['candidate_sha256'],'BACKEND_ARCHIVE_CHANGED')
        # No stale ABI:check source closure and each archived object's retained
        # dependency stamp before reusing it. Hash each dependency only once.
        dependencies={}
        for stamp in cache.glob('*.cpp.o.json'):
            entry=json.loads(stamp.read_bytes())
            need(entry['flags']==baseline['flags'],'BACKEND_OBJECT_FLAGS_CHANGED')
            obj=stamp.with_suffix('');need(sha(obj)==entry['object_sha256'],'BACKEND_OBJECT_CHANGED')
            for name,digest in entry['dependencies'].items():
                need(name not in dependencies or dependencies[name]==digest,'BACKEND_DEPENDENCY_CONFLICT')
                dependencies[name]=digest
        need(len(list(cache.glob('*.cpp.o.json')))==baseline['required'],'BACKEND_OBJECT_CLOSURE_INCOMPLETE')
        for name,digest in dependencies.items():need(sha(name)==digest,'BACKEND_DEPENDENCY_CHANGED:'+name)
        source_hashes={str(p):sha(p) for p in SOURCES};source_hashes.update(coredeps)
        snapshots=out/'native_sources';snapshots.mkdir(exist_ok=bool(previous))
        for source in SOURCES:
            if source.suffix in ('.cpp','.h'):
                target=snapshots/source.name
                if previous:need(target.exists(),'NATIVE_SNAPSHOT_MISSING')
                else:need(not target.exists(),'NATIVE_SNAPSHOT_NAME_CONFLICT');shutil.copyfile(source,target)
                need(sha(target)==source_hashes[str(source)],'NATIVE_SNAPSHOT_CHANGED')
        active=FORK/'out/cmake-filament-jni-arm64-v5/libfilament-jni.so';active_hash=sha(active)
        flags=list(baseline['flags'])+['-I'+str(ROOT/'apps/engine/src/main/cpp')]
        flags+=['-I'+str(FORK/d) for d in ('filament/src','filament/include','libs/filabridge/include',
            'libs/filaflat/include','libs/ibl/include','libs/geometry/include')]
        obj=out/'SolumVfxComputeProbe.o'
        compiler='/data/data/com.termux/files/usr/bin/clang++'
        dependency_probe=subprocess.run([compiler,*flags,'-MM','-MT','native_binding',str(SOURCES[0])],
            capture_output=True,text=True,timeout=15)
        need(dependency_probe.returncode==0,'NATIVE_DEPENDENCY_PROBE:'+dependency_probe.stderr[-1200:])
        dependency_text=dependency_probe.stdout.replace('\\\n',' ')
        need(dependency_text.startswith('native_binding:'),'NATIVE_DEPENDENCY_FORMAT')
        native_deps={str(Path(p).resolve()):sha(p) for p in dependency_text.split(':',1)[1].split()}
        need(native_deps,'NATIVE_DEPENDENCY_CLOSURE_EMPTY')
        if previous:need(flags==previous['prepared_flags'],'PREPARED_NATIVE_FLAGS_CHANGED')
        else:run(['/data/data/com.termux/files/usr/bin/clang++',*flags,'-c',SOURCES[0],'-o',obj])
        need(all(sha(p)==digest for p,digest in native_deps.items()),'NATIVE_DEPENDENCY_CHANGED_DURING_COMPILE')
        # Reuse existing bounded panic receipt handler,not a second crash owner.
        panic_source=ROOT/'tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.cpp'
        panic_obj=out/'SolumVfxDiagnosticPanic.o'
        if not previous:run([compiler,*flags,'-c',panic_source,'-o',panic_obj])
        if args.prepare_native_objects:
            need(all(sha(p)==digest for p,digest in source_hashes.items()),'NATIVE_SOURCE_CHANGED_DURING_PREPARE')
            receipt.update(status='NATIVE_BINDING_OBJECTS_READY',prepared_flags=flags,
                prepared_source_sha256=source_hashes,prepared_dependencies=native_deps,
                prepared_objects={p.name:sha(p)for p in (obj,panic_obj)},
                NEXT_ACTION='Same --vertex-port --native-only --resume-native-objects;factory/link only,not backend rebuild')
            save();print(json.dumps(dict(status=receipt['status'],path=str(out))));return
        factory_source=ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStageExecutionJni.cpp'
        factory_obj=out/'SolumVfxStageExecutionJni.o'
        factory_flags=flags+['-DSOLUM_VFX_OPT_IN_VERTEX_BACKEND='+('1' if args.vertex_port else '0')]
        factory_probe=subprocess.run([compiler,*factory_flags,'-MM','-MT','factory_binding',str(factory_source)],
            capture_output=True,text=True,timeout=15)
        need(factory_probe.returncode==0,'FACTORY_DEPENDENCY_PROBE:'+factory_probe.stderr[-1200:])
        factory_text=factory_probe.stdout.replace('\\\n',' ')
        need(factory_text.startswith('factory_binding:'),'FACTORY_DEPENDENCY_FORMAT')
        factory_deps={str(Path(p).resolve()):sha(p) for p in factory_text.split(':',1)[1].split()}
        projection=ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxVertexProjection.comp'
        projection_header=projection.with_name('SolumVfxVertexProjectionShader.h')
        need('VERTEX_PROJECTION_SOURCE_SHA256[]="'+sha(projection)+'"'in projection_header.read_text(),
            'PROJECTION_SHADER_SOURCE_DRIFT_REGENERATE_HEADER')
        factory_deps[str(projection)]=sha(projection)
        run([compiler,*factory_flags,'-c',factory_source,'-o',factory_obj])
        need(all(sha(p)==digest for p,digest in factory_deps.items()),'FACTORY_DEPENDENCY_CHANGED_DURING_COMPILE')
        for path,digest in factory_deps.items():
            need(path not in native_deps or native_deps[path]==digest,'NATIVE_FACTORY_DEPENDENCY_CONFLICT');native_deps[path]=digest
        command=list(baseline['link_command']);oldobj=str(CACHE/'SolumVfxComputeProbe.o')
        oldarchive=str(CACHE/'libbackend.a')
        need(command.count(oldobj)==1 and command.count(oldarchive)==1,'NATIVE_LINK_RECIPE_BINDING')
        command[command.index(oldarchive)]=str(archive)
        command[command.index(oldobj)]=str(obj);command[command.index('-o')+1]=str(out/'libfilament-jni.so')
        command.insert(command.index(str(obj))+1,str(panic_obj))
        command.insert(command.index(str(obj))+1,str(factory_obj))
        command=[('-Wl,--dependency-file='+str(out/'link.d')) if a.startswith('-Wl,--dependency-file=') else
            ('--dependency-file='+str(out/'link.d')) if a.startswith('--dependency-file=') else a for a in command]
        command.insert(command.index('-shared'),'-Wl,--threads=1')
        run(command,cwd=active.parent)
        symbols=subprocess.check_output(['/data/data/com.termux/files/usr/bin/llvm-nm','-D','--defined-only',str(out/'libfilament-jni.so')],text=True)
        exported=all('Java_com_solum_engine_vfx_SolumVfxStageExecution_'+name in symbols
            for name in ('nApi','nCreate','nEntity','nReady','nStep','nClose','nProjectionApi','nFrameInputsApi','nCreateWithInputs','nStepWithInputs',
                         'nResourcesApi','nCreateResources','nCloseResources','nCreateWithResources'))
        need(exported,'PRODUCT_JNI_EXPORTS_MISSING')
        # Durable phase receipt survives later Java/dex failure. Do not confuse
        # it with complete build/native execution or repeat backend work.
        receipt.update(native_ready=True,native_source_sha256={str(p):digest for p,digest in
            ((p,source_hashes[str(p)]) for p in SOURCES) if p.suffix in ('.cpp','.h')},
            native_sha256=sha(out/'libfilament-jni.so'),object_sha256=sha(obj),panic_object_sha256=sha(panic_obj),
            factory_object_sha256=sha(factory_obj),factory_compile_flags=factory_flags,
            product_jni_exports=exported,product_native_api=2 if args.vertex_port else 0,link_command=command,
            native_dependencies=native_deps,backend_profile='OPT_IN_STORAGE_VERTEX' if args.vertex_port else 'LEGACY_COMPUTE',
            source_sha256=source_hashes,archive_sha256=sha(archive),active_jni_sha256=active_hash)
        save()
        if args.native_only:
            receipt.update(status='NATIVE_PHASE_PASS',NEXT_ACTION='Separate guarded --resume-overlay;do not repeat native/backend build')
            save();print(json.dumps(dict(status=receipt['status'],path=str(out))));return
        classes=out/'classes';classes.mkdir()
        java=[source for source in SOURCES if source.suffix=='.java']
        run(['javac','-J-Xmx128m','-source','8','-target','8','-cp',
            (str(corejar)+':' if corejar else '')+str(SDK/'platforms/android-34/android.jar')+':'+str(ROOT/'_work/device_twin_java_prereq/filament/classes.jar'),
            '-d',classes,*java])
        overlay_jar(out/'classes.jar',classes,corejar)
        run([SDK/'build-tools/35.0.0/d8','-JXmx128M','--release','--min-api','26',
            '--lib',SDK/'platforms/android-34/android.jar','--output',out/'overlay.zip',out/'classes.jar'])
        need(all(sha(p)==digest for p,digest in source_hashes.items()),'SOURCE_CHANGED_DURING_BUILD')
        need(all(sha(p)==digest for p,digest in native_deps.items()),'NATIVE_DEPENDENCY_CHANGED_DURING_BUILD')
        need(sha(active)==active_hash,'ACTIVE_JNI_CHANGED')
        receipt.update(status='PASS',source_sha256=source_hashes,archive_sha256=sha(archive),
            dependency_count=len(dependencies),active_jni_sha256=active_hash,
            native_sha256=sha(out/'libfilament-jni.so'),overlay_sha256=sha(out/'overlay.zip'),
            link_command=command,backend_recompiled=False,NEXT_ACTION='Bounded actual device typed staged/initial snapshot/health fixture;not product acceptance')
    except BaseException as e:
        receipt.update(status='FAIL',REASON_CODE=type(e).__name__,INPUT_STATE='Existing verified archive and SOLUM bindings',
            EXPECTED='isolated compatible diagnostic JNI/dex',ACTUAL=str(e),ACTION_TAKEN='PRESERVE_OUTPUT_AND_ACTIVE_JNI_NO_RETRY')
        raise
    finally:save()
    print(json.dumps(dict(status=receipt['status'],path=str(out))))
if __name__=='__main__':main()
