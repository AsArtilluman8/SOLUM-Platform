"""Isolated Android Scene proof using existing backend; run under live run_bounded guard.
No install, active-library replacement or ordinary-app success claim.
"""
import hashlib,json,os,subprocess,zipfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b1_20261108/scene_08'
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
SDK=Path('/data/data/com.termux/files/home/android-sdk')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def need(ok,reason):
    if not ok:raise RuntimeError(reason)
def main():
    OUT.mkdir(exist_ok=False);receipt=dict(owner='SOLUM_VFX_B1_TARGET_RUN',status='RUNNING',gpu_executed=False,ordinary_app_connected=False)
    def save():(OUT/'run.json').write_text(json.dumps(receipt,indent=2)+'\n')
    save()
    try:
        compile_receipt=ROOT/'_work/vfx_b1_20261108/receipt.json';checked=json.loads(compile_receipt.read_bytes())
        need(checked['status']=='SCOPED_COMPILE_AND_DOMAIN_PASS_NOT_RUNTIME','CURRENT_SCOPED_COMPILE_REQUIRED')
        for file,digest in checked['inputs_sha256'].items():need(sha(file)==digest,'B1_SOURCE_CHANGED:'+file)
        native=ROOT/'_work/vfx_programme_native_b1_02';built=json.loads((native/'manifest.json').read_bytes())
        need(built['status']=='NATIVE_PHASE_PASS' and built['native_ready'] and not built['active_jni_replaced'],'B1_NATIVE_PHASE_REQUIRED')
        need(sha(native/'libfilament-jni.so')==built['native_sha256'],'B1_NATIVE_BYTES_CHANGED')
        for file,digest in built['native_source_sha256'].items():need(sha(file)==digest,'B1_NATIVE_SOURCE_CHANGED:'+file)
        compiler=ROOT/'_work/vfx_stage_compiler_native_29';cold=json.loads((compiler/'build_receipt.json').read_bytes())
        for file,digest in cold['inputs_sha256'].items():need(sha(file)==digest,'COLD_COMPILER_SOURCE_CHANGED:'+file)
        cold_proof=LAB/'target_integration/core_bindings29_main_gpu/cold_compiler_check.json'
        identity=json.loads(cold_proof.read_bytes())
        need(identity['status']=='SCOPED_NATIVE_COLD_PASS_NOT_GPU' and identity['native_sha256']==cold['stage_compiler_sha256']
            and sha(compiler/'libsolum-vfx-stage-compiler.so')==identity['native_module_sha256'],'COLD_COMPILER_LIBRARY_CHANGED')
        receipt['compiler_identity_sha256']=sha(cold_proof)
        fixture=ROOT/'_work/vfx_b1_20261108/fixture';manifest=json.loads((fixture/'manifest.json').read_bytes())
        for file,digest in manifest['files'].items():need(sha(fixture/file)==digest,'B1_FIXTURE_CHANGED')
        classes=OUT/'classes';classes.mkdir()
        jar=SDK/'platforms/android-34/android.jar'
        classpath=[ROOT/'_work/vfx_b1_20261108/classes',LAB/'target_integration/stage_project_java_04/classes.jar',ROOT/'_work/device_twin_java_prereq/filament/classes.jar',jar]
        sources=[ROOT/'tools/device_reality_lab/probes'/name for name in ('SolumVfxB1Proof.java','SolumVfxVertexPortProof.java','SolumVfxComputeProbe.java','SolumVfxDiagnosticPanic.java')]
        sources.append(ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStageCompiler.java')
        receipt['proof_sources_sha256']={str(p):sha(p)for p in sources}
        def run(name,command,timeout=60,**kwargs):
            r=subprocess.run(list(map(str,command)),capture_output=True,text=True,timeout=timeout,**kwargs)
            (OUT/(name+'.log')).write_text(r.stdout+r.stderr)
            receipt[name+'_exit']=r.returncode;save()
            need(r.returncode==0,name+':exit='+str(r.returncode)+':'+r.stderr[-1200:]);return r
        run('javac',['javac','-J-Xmx128m','-source','8','-target','8','-proc:none','-sourcepath','','-cp',':'.join(map(str,classpath)),'-d',classes,*sources])
        bundle=OUT/'classes.jar';entries={}
        # Retained standalone core + actual Filament Java API; newest compiled
        # owners override exact class names once, no duplicate DEX definitions.
        for archived in (classpath[1],classpath[2]):
            with zipfile.ZipFile(archived)as z:
                for name in z.namelist():
                    if name.endswith('.class'):entries[name]=z.read(name)
        for directory in (ROOT/'_work/vfx_b1_20261108/classes',classes):
            for p in directory.rglob('*.class'):entries[p.relative_to(directory).as_posix()]=p.read_bytes()
        with zipfile.ZipFile(bundle,'w')as z:
            for name,raw in sorted(entries.items()):z.writestr(name,raw)
        overlay=OUT/'overlay.zip'
        run('d8',[SDK/'build-tools/35.0.0/d8','-JXmx128M','--debug','--min-api','26','--lib',jar,'--output',overlay,bundle])
        retained_lib=LAB/'target_integration/core_c4_linked_particle_gpu_01/lib';lib=OUT/'lib';lib.mkdir()
        receipt['retained_libraries_sha256']={}
        for name in ('libc++_shared.so','libfilament-utils-jni.so','libgltfio-jni.so','libsolum_engine.so'):
            path=retained_lib/name;need(path.is_file() and path.stat().st_size<16*1024*1024,'LIB_BUDGET');receipt['retained_libraries_sha256'][str(path)]=sha(path);shutil.copyfile(path,lib/name)
        (lib/'libfilament-jni.so').symlink_to(native/'libfilament-jni.so')
        (lib/'libsolum-vfx-stage-compiler.so').symlink_to(compiler/'libsolum-vfx-stage-compiler.so')
        for name in ('libshaderc_shared.so','libglslang.so'):
            shutil.copyfile(Path('/data/data/com.termux/files/usr/lib')/name,lib/name)
        env=dict(os.environ,CLASSPATH=str(overlay),LD_LIBRARY_PATH=str(lib)+':/system/lib64:/vendor/lib64')
        receipt.update(apk='NOT_USED_RETAINED_STANDALONE_CORE_AND_API_JAR',native_sha256=built['native_sha256'],overlay_sha256=sha(overlay),fixture_sha256=sha(fixture/'manifest.json'));save()
        os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        run('process',['/system/bin/app_process','/system/bin','com.solum.engine.vfx.SolumVfxB1Proof',fixture,OUT/'native.json'],timeout=45,env=env)
        proof=json.loads((OUT/'native.json').read_bytes());need(proof['status']=='PASS' and proof['gpu_executed'],'TARGET_PROOF_REQUIRED')
        receipt.update(status='ISOLATED_SCENE_PASS_NOT_ORDINARY_APP_ACCEPTANCE',gpu_executed=True,remaining='ordinary presenter publication/source capsule and current app integration');save();return 0
    except Exception as error:
        receipt.update(status='INCOMPLETE',reason=str(error)[-2000:],action='PRESERVE_EVIDENCE_NO_APP_REPLACEMENT');save();print(receipt['reason']);return 1
if __name__=='__main__':raise SystemExit(main())
