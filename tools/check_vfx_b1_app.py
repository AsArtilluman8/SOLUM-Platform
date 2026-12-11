"""Scoped current app-link compilation; no APK,backend build or runtime credit."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b1_app_20261108/compile_01'
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
J=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx'
N=ROOT/'apps/engine/src/main/cpp/vfx'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    global OUT
    p=argparse.ArgumentParser();p.add_argument('--java-only',action='store_true');p.add_argument('--output',type=Path);p.add_argument('--reuse-native-from',type=Path);options=p.parse_args()
    if options.output:
        OUT=options.output.resolve()
        if not OUT.is_relative_to(ROOT/'_work'):raise RuntimeError('CHECK_OUTPUT_SCOPE')
    OUT.mkdir(parents=True,exist_ok=True)
    retained=options.reuse_native_from.resolve()if options.reuse_native_from else OUT
    if options.reuse_native_from and (not options.java_only or retained==OUT):raise RuntimeError('REUSE_SCOPE')
    previous=json.loads((retained/'receipt.json').read_bytes())if options.java_only else None
    previous_sha=sha(retained/'receipt.json')if options.java_only else None
    if options.reuse_native_from:
        (OUT/'SolumVfxStageExecutionJni.o').symlink_to(retained/'SolumVfxStageExecutionJni.o')
    receipt=dict(owner='SOLUM_VFX_B1_APP_CHECK',status='RUNNING',gpu_executed=False,ordinary_app_proven=False,checks=[])
    def save():(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def run(name,args):
        started=time.monotonic();r=subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=100)
        (OUT/(name+'.log')).write_text(r.stdout+r.stderr)
        receipt['checks'].append(dict(name=name,exit=r.returncode,seconds=time.monotonic()-started));save()
        print(name,r.returncode,flush=True)
        if r.returncode:raise RuntimeError(r.stderr[-4000:])
    inputs=list(J.glob('*.java'))+list(N.glob('*.h'))+[N/'SolumVfxStageExecutionJni.cpp']
    receipt['inputs_sha256']={str(p):sha(p)for p in inputs};save()
    try:
        flags=json.loads((ROOT/'_work/vfx_programme_native_linked_01/manifest.json').read_bytes())['factory_compile_flags']
        receipt['compile_flags']=flags
        if options.java_only:
            if previous['status']!='CURRENT_APP_LINK_COMPILE_PASS_NOT_RUNTIME':raise RuntimeError('PRIOR_NATIVE_COMPILE_REQUIRED')
            for f,h in previous['inputs_sha256'].items():
                if '/cpp/'in f and sha(f)!=h:raise RuntimeError('NATIVE_INPUT_CHANGED')
            expected=previous.get('native_object_sha256')
            if expected is None:
                linked=json.loads((ROOT/'_work/vfx_programme_native_b1_app_01/manifest.json').read_bytes())
                if linked['checked_receipt_sha256']!=previous_sha:raise RuntimeError('RELINK_PRIOR_COMPILE_IDENTITY')
                expected=linked['factory_object_sha256']
            if sha(OUT/'SolumVfxStageExecutionJni.o')!=expected:raise RuntimeError('NATIVE_OBJECT_CHANGED')
            receipt['checks'].append(dict(name='native_unchanged_object_reused',exit=0))
        else:
            run('native',['/data/data/com.termux/files/usr/bin/clang++',*flags,'-c',N/'SolumVfxStageExecutionJni.cpp','-o',OUT/'SolumVfxStageExecutionJni.o'])
        receipt['native_object_sha256']=sha(OUT/'SolumVfxStageExecutionJni.o')
        cp=[LAB/'target_integration/stage_project_java_04/classes.jar',ROOT/'_work/device_twin_java_prereq/filament/classes.jar',Path('/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar')]
        receipt['classpath_sha256']={str(p):sha(p)for p in cp}
        names=['SolumVfxSourceGpuProgramme','SolumVfxSourceGpuTick','SolumVfxStageExecution','SolumVfxCompiledRecipe',
            'SolumVfxRecipeCompiler','SolumVfxBirthProgram','SolumVfxRuntime','SolumVfxAuthoringApi','SolumFilamentHeroVfxPresenter','SolumFilamentVfxBackend']
        classes=OUT/'classes';classes.mkdir(exist_ok=True)
        run('java',['javac','-J-Xmx192m','-J-XX:ActiveProcessorCount=1','-source','8','-target','8','-proc:none','-Xprefer:source',
            '-sourcepath',ROOT/'apps/engine/src/main/java','-cp',':'.join(map(str,cp)),'-d',classes,*[J/(n+'.java')for n in names]])
        if any(sha(p)!=h for p,h in receipt['inputs_sha256'].items()):raise RuntimeError('SOURCE_CHANGED_DURING_CHECK')
        receipt['status']='CURRENT_APP_LINK_COMPILE_PASS_NOT_RUNTIME';save();return 0
    except Exception as error:
        receipt.update(status='INCOMPLETE',reason=str(error)[-4000:],action='FIX_CAUSE_NO_RUNTIME_CREDIT');save();print(receipt['reason']);return 1
if __name__=='__main__':raise SystemExit(main())
