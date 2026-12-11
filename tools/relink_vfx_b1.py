"""Reuse checked B1 object and unchanged backend; no compiler/fork rebuild/install."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_programme_native_b1_02'
BASE=ROOT/'_work/vfx_programme_native_b1_01'
CHECK=ROOT/'_work/vfx_b1_20261108'
FACTORY=ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStageExecutionJni.cpp'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def need(ok,reason):
    if not ok:raise RuntimeError(reason)
def main():
    global OUT,CHECK
    args=argparse.ArgumentParser();args.add_argument('--app',action='store_true');args.add_argument('--revision',default='01');options=args.parse_args()
    if options.app:
        need(options.revision.isdigit(),'NUMERIC_REVISION_REQUIRED');OUT=ROOT/('_work/vfx_programme_native_b1_app_'+options.revision)
        CHECK=ROOT/'_work/vfx_b1_app_20261108/compile_01'
    OUT.mkdir(exist_ok=False)
    old=json.loads((BASE/'manifest.json').read_bytes());checked=json.loads((CHECK/'receipt.json').read_bytes())
    need(old['status']=='NATIVE_PHASE_PASS' and checked['status']==('CURRENT_APP_LINK_COMPILE_PASS_NOT_RUNTIME'if options.app else'SCOPED_COMPILE_AND_DOMAIN_PASS_NOT_RUNTIME'),'PRIOR_PHASE_REQUIRED')
    need(old['factory_compile_flags']==checked['compile_flags'],'OBJECT_FLAGS_DIFFER')
    for p,digest in checked['inputs_sha256'].items():need(sha(p)==digest,'CHECKED_SOURCE_CHANGED:'+p)
    for group in ('native_source_sha256','native_dependencies'):
        for p,digest in old[group].items():
            if Path(p).resolve()!=FACTORY.resolve():need(sha(p)==digest,'UNEXPECTED_NATIVE_CHANGE:'+p)
    obj=CHECK/'SolumVfxStageExecutionJni.o';obj_hash=sha(obj)
    need(sha(BASE/'SolumVfxComputeProbe.o')==old['object_sha256'],'PROBE_OBJECT_CHANGED')
    need(sha(BASE/'SolumVfxDiagnosticPanic.o')==old['panic_object_sha256'],'PANIC_OBJECT_CHANGED')
    command=list(old['link_command'])
    command=[str(obj) if value==str(BASE/'SolumVfxStageExecutionJni.o') else value for value in command]
    command[command.index('-o')+1]=str(OUT/'libfilament-jni.so')
    command=[value.split('=',1)[0]+'='+str(OUT/'link.d') if value.startswith(('--dependency-file=','-Wl,--dependency-file=')) else value for value in command]
    cwd=ROOT/'_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5'
    # Actual link inputs, not just names in an old baseline manifest.
    names=(BASE/'link.d').read_text().replace('\\\n',' ').splitlines()[0].split(':',1)[1].split()
    dependencies={}
    for name in names:
        p=Path(name);p=p if p.is_absolute() else cwd/p
        if p.resolve()==(BASE/'SolumVfxStageExecutionJni.o').resolve():p=obj
        dependencies[str(p)]=sha(p)
    r=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=45)
    (OUT/'link.log').write_text(r.stdout+r.stderr);need(r.returncode==0,'B1_LINK_REJECTED:'+r.stderr[-1000:])
    need(sha(obj)==obj_hash and all(sha(p)==h for p,h in dependencies.items()),'LINK_INPUT_CHANGED')
    symbols=subprocess.check_output(['llvm-nm','-D','--defined-only',str(OUT/'libfilament-jni.so')],text=True)
    for name in ('nCreateSource','nAdvanceSource','nSourceReady','nCloseSource','nCreateLinked','nLinkedParticleApi'):
        need('Java_com_solum_engine_vfx_SolumVfxStageExecution_'+name in symbols,'B1_EXPORT_MISSING:'+name)
    if options.app:
        for name in ('nSourceControllerApi','nAdvanceSourceController','nPublishedSourceCount'):
            need('Java_com_solum_engine_vfx_SolumVfxStageExecution_'+name in symbols,'B1_APP_EXPORT_MISSING:'+name)
    result=dict(old)
    for group in ('native_source_sha256','native_dependencies'):result[group][str(FACTORY)]=sha(FACTORY)
    result.update(native_sha256=sha(OUT/'libfilament-jni.so'),factory_object_sha256=obj_hash,
        reused_from=str(BASE),recompiled_objects=0,link_inputs_sha256=dependencies,link_command=command,
        checked_receipt_sha256=sha(CHECK/'receipt.json'),active_jni_replaced=False,gpu_executed=False)
    (OUT/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print('B1_RELINK_PASS_NOT_RUNTIME')
if __name__=='__main__':main()
