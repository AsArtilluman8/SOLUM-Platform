"""Current compiled-recipe/presenter target check. No install or full B1 credit."""
import argparse,hashlib,json,os,subprocess,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
SDK=Path('/data/data/com.termux/files/home/android-sdk')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def need(ok,reason):
    if not ok:raise RuntimeError(reason)
def main():
    p=argparse.ArgumentParser();p.add_argument('--attempt',required=True);p.add_argument('--component',action='store_true');p.add_argument('--native-revision',default='02');p.add_argument('--fixture',choices=['fixture','fixture_typed'],default='fixture');p.add_argument('--material',action='store_true');p.add_argument('--dex-base-attempt');args=p.parse_args()
    sprite=os.environ.get('SOLUM_B3_SPRITE')=='1'
    need(not sprite or args.material and args.component,'SPRITE_REQUIRES_AUTHORED_COMPONENT_PATH')
    scope='vfx_b3_sprite_20261108' if sprite else 'vfx_b2_material_20261108' if args.material else 'vfx_b1_app_20261108'
    need(args.attempt.isdigit(),'NUMERIC_ATTEMPT_REQUIRED')
    need(args.native_revision.isdigit(),'NUMERIC_NATIVE_REVISION_REQUIRED')
    need(args.dex_base_attempt is None or(args.material and args.dex_base_attempt.isdigit()and args.dex_base_attempt!=args.attempt),'DEX_BASE_ATTEMPT_SCOPE')
    out=ROOT/('_work/'+scope+'/presenter_'+args.attempt);out.mkdir(exist_ok=False)
    receipt=dict(owner='SOLUM_VFX_B1_APP_TARGET',status='RUNNING',gpu_executed=False,component_tree_proven=False)
    def save():(out/'run.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def run(name,cmd,timeout=60,**kwargs):
        started=time.monotonic()
        try:r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=timeout,**kwargs)
        except subprocess.TimeoutExpired as failure:
            def txt(value):return value.decode(errors='replace')if isinstance(value,bytes)else(value or'')
            (out/(name+'.log')).write_text(txt(failure.stdout)+txt(failure.stderr))
            receipt[name+'_seconds']=time.monotonic()-started;receipt[name+'_timeout']=timeout;save();raise
        (out/(name+'.log')).write_text(r.stdout+r.stderr);receipt[name+'_exit']=r.returncode;save()
        receipt[name+'_seconds']=time.monotonic()-started;save()
        need(r.returncode==0,name+':'+r.stderr[-2500:]);return r
    save()
    try:
        check=ROOT/('_work/'+scope+'/compile_01');checked=json.loads((check/'receipt.json').read_bytes())
        need(checked['status']=='CURRENT_APP_LINK_COMPILE_PASS_NOT_RUNTIME','APP_COMPILE_REQUIRED')
        for file,h in checked['inputs_sha256'].items():need(sha(file)==h,'APP_SOURCE_CHANGED:'+file)
        native=ROOT/('_work/vfx_programme_native_b1_app_'+args.native_revision);built=json.loads((native/'manifest.json').read_bytes())
        need(built['status']=='NATIVE_PHASE_PASS'and sha(native/'libfilament-jni.so')==built['native_sha256'],'CURRENT_JNI_REQUIRED')
        for file,h in built['native_source_sha256'].items():need(sha(file)==h,'NATIVE_SOURCE_CHANGED:'+file)
        fixture=ROOT/('_work/'+scope+'/fixture')if args.material else ROOT/'_work/vfx_b1_app_20261108'/args.fixture;data=json.loads((fixture/'manifest.json').read_bytes())
        for name,h in data['files'].items():need(sha(fixture/name)==h,'FIXTURE_CHANGED')
        for file,h in data['provenance'].items():need(sha(file)==h,'PROVENANCE_CHANGED')
        classes=out/'classes';classes.mkdir();android=SDK/'platforms/android-34/android.jar'
        core=LAB/'target_integration/stage_project_java_04/classes.jar';filament=ROOT/'_work/device_twin_java_prereq/filament/classes.jar'
        cold=ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so'
        cold_identity=LAB/'target_integration/core_bindings29_main_gpu/cold_compiler_check.json'
        identity=json.loads(cold_identity.read_bytes())
        need(identity['status']=='SCOPED_NATIVE_COLD_PASS_NOT_GPU'and sha(cold)==identity['native_module_sha256'],'CURRENT_COLD_COMPILER_IDENTITY_REQUIRED')
        receipt['runtime_inputs_sha256']={str(f):sha(f)for f in (core,filament,cold,cold_identity,native/'libfilament-jni.so')}
        cp=[check/'classes',core,filament,android]
        sources=[ROOT/'tools/device_reality_lab/probes'/n for n in ('SolumVfxB1AppProof.java','SolumVfxVertexPortProof.java','SolumVfxDiagnosticPanic.java','SolumVfxComputeProbe.java')]
        sources.append(ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStageCompiler.java')
        if sprite:sources.append(ROOT/'tools/device_reality_lab/probes/SolumVfxSpriteFrameTest.java')
        receipt['proof_sources_sha256']={str(f):sha(f)for f in sources}
        run('javac',['javac','-J-Xmx128m','-J-XX:ActiveProcessorCount=1','-source','8','-target','8','-proc:none','-sourcepath','','-cp',':'.join(map(str,cp)),'-d',classes,*sources])
        if sprite:run('sprite_host_transport',['java','-Xmx64m','-XX:ActiveProcessorCount=1','-cp',':'.join(map(str,[classes,*cp])),'com.solum.engine.vfx.SolumVfxSpriteFrameTest'])
        entries={}
        for jar in (core,filament):
            with zipfile.ZipFile(jar)as z:
                for name in z.namelist():
                    if name.endswith('.class'):entries[name]=z.read(name)
        for directory in (check/'classes',classes):
            for file in directory.rglob('*.class'):entries[file.relative_to(directory).as_posix()]=file.read_bytes()
        dex_bases=[];dex_classpath=[]
        if args.material:
            # Same already accepted app/native base,not a new runtime. Compile
            # only changed bytecode; Android loads this overlay before the base.
            retained=ROOT/'_work/vfx_b1_app_20261108/presenter_15'
            accepted=json.loads((retained/'run.json').read_bytes())
            need(accepted['status']=='COMPONENT_TREE_MECHANICS_PASS','B1_DEX_BASE_NOT_ACCEPTED')
            need(sha(retained/'classes.jar')==accepted['prepared_classes_jar_sha256']
                and sha(retained/'overlay.zip')==accepted['overlay_sha256'],'B1_DEX_BASE_CHANGED')
            with zipfile.ZipFile(retained/'classes.jar')as z:
                base_entries={name:z.read(name)for name in z.namelist()if name.endswith('.class')}
            dex_bases=[retained/'overlay.zip']
            if args.dex_base_attempt is not None:
                cached=(ROOT/'_work/vfx_b2_material_20261108' if sprite else out.parent)/('presenter_'+args.dex_base_attempt);prior=json.loads((cached/'run.json').read_bytes())
                need(prior.get('d8_exit')==0 and sha(cached/'classes.jar')==prior['prepared_classes_jar_sha256']
                    and sha(cached/'overlay.zip')==prior['overlay_sha256'],'DEX_COMPILE_CACHE_CHANGED')
                need(prior.get('dex_mode')=='VERIFIED_B1_BASE_WITH_CHANGED_CLASSES','DEX_CACHE_CHAIN_DEPTH')
                with zipfile.ZipFile(cached/'classes.jar')as z:
                    base_entries.update({name:z.read(name)for name in z.namelist()if name.endswith('.class')})
                dex_bases.insert(0,cached/'overlay.zip');dex_classpath=['--classpath',cached/'classes.jar']
                receipt['dex_compile_cache_runtime_acceptance']=False
                for file in(cached/'classes.jar',cached/'overlay.zip',cached/'run.json'):
                    receipt['runtime_inputs_sha256'][str(file)]=sha(file)
            need(not(set(base_entries)-set(entries)),'DEX_OVERLAY_CANNOT_REMOVE_BASE_CLASSES')
            entries={name:raw for name,raw in entries.items()if base_entries.get(name)!=raw}
            need(bool(entries),'EMPTY_MATERIAL_OVERLAY')
            receipt['changed_class_count']=len(entries)
            receipt['dex_mode']='VERIFIED_COMPILE_CACHE_WITH_CHANGED_CLASSES'if args.dex_base_attempt else'VERIFIED_B1_BASE_WITH_CHANGED_CLASSES'
            dex_classpath+=['--classpath',retained/'classes.jar']
            for file in (retained/'classes.jar',retained/'overlay.zip'):receipt['runtime_inputs_sha256'][str(file)]=sha(file)
        bundle=out/'classes.jar'
        with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED)as z:
            for name,raw in sorted(entries.items()):z.writestr(name,raw)
        overlay=out/'overlay.zip'
        receipt['prepared_classes_jar_sha256']=sha(bundle);save()
        run('d8',[SDK/'build-tools/35.0.0/d8','-JXmx128M'if args.material else'-JXmx96M','-JXX:ActiveProcessorCount=1',
            *(['-JXlog:gc']if args.material else[]),'--debug','--min-api','26','--lib',android,*dex_classpath,'--output',overlay,bundle],timeout=110 if args.material else 60)
        # Reuse immutable retained libraries through Android-visible repo paths.
        # Avoid another 12 MiB copy; no namespace traversal through /root.
        old=ROOT/'_work/vfx_b1_20261108/scene_08/lib';lib=out/'lib';lib.mkdir()
        for name in ('libc++_shared.so','libfilament-utils-jni.so','libgltfio-jni.so','libsolum_engine.so','libshaderc_shared.so','libglslang.so'):
            (lib/name).symlink_to(old/name)
        (lib/'libfilament-jni.so').symlink_to(native/'libfilament-jni.so')
        compiler=ROOT/'_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so'
        (lib/compiler.name).symlink_to(compiler)
        assets=ROOT/'_work/vfx_programme_native_presenter_core_p1_01/assets.zip'
        receipt.update(native_sha256=built['native_sha256'],overlay_sha256=sha(overlay),assets_sha256=sha(assets),fixture_sha256=sha(fixture/'manifest.json'));save()
        diagnostic_args=[]
        if args.material and os.environ.get('SOLUM_B2_MATERIAL_DIAGNOSTICS')=='1':
            from prepare_vfx_b2_material import prepare_diagnostics
            diagnostic_root=out/'material_diagnostics';prepare_diagnostics(diagnostic_root,data['texture_id'])
            for file in diagnostic_root.rglob('*'):
                if file.is_file():receipt['runtime_inputs_sha256'][str(file)]=sha(file)
            diagnostic_args=[diagnostic_root];save()
        env=dict(os.environ,CLASSPATH=':'.join(map(str,[overlay,*dex_bases])),LD_LIBRARY_PATH=str(lib)+':/system/lib64:/vendor/lib64')
        os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        run('process',['/system/bin/app_process','/system/bin','com.solum.engine.vfx.SolumVfxB1AppProof',fixture,out/'native.json',assets,*(['component']if args.component else[]),*diagnostic_args],timeout=70,env=env)
        proof=json.loads((out/'native.json').read_bytes());need(proof['status']==('COMPONENT_TREE_MECHANICS_PASS'if args.component else'PRESENTER_PASS_NOT_COMPONENT_TREE_ACCEPTANCE'),'PRESENTER_PROOF_REQUIRED')
        if args.material:need(args.component and proof.get('authored_material_parameter_update_proven')and proof.get('resource_scope_restored'),'B2_MATERIAL_PROOF_REQUIRED')
        for file,h in receipt['runtime_inputs_sha256'].items():need(sha(file)==h,'RUNTIME_INPUT_CHANGED_DURING_PROOF')
        for file,h in receipt['proof_sources_sha256'].items():need(sha(file)==h,'PROOF_SOURCE_CHANGED_DURING_RUN')
        for file,h in checked['inputs_sha256'].items():need(sha(file)==h,'APP_SOURCE_CHANGED_DURING_PROOF')
        receipt.update(status=proof['status'],gpu_executed=True,component_tree_proven=proof['component_tree_proven']);save();return 0
    except Exception as e:
        receipt.update(status='INCOMPLETE',reason=str(e)[-3000:],action='PRESERVE_FIRST_FAILURE_NO_INSTALL');save();print(receipt['reason']);return 1
if __name__=='__main__':raise SystemExit(main())
