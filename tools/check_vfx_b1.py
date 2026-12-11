"""B1 scoped compile/topology evidence; never runtime/visual acceptance or APK install."""
import hashlib,json,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'_work/vfx_b1_20261108'
JAVA=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx'
NATIVE=ROOT/'apps/engine/src/main/cpp/vfx'
BASE=ROOT/'_work/vfx_programme_native_linked_01/manifest.json'
LAB=Path('/root/.local/state/solum-codex/644af050bc09e8fe/vfx_inverse_lab_20261024')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    OUT.mkdir(exist_ok=True);checks=[]
    receipt={'owner':'SOLUM_VFX_B1_SCOPED_CHECK','status':'RUNNING','gpu_executed':False,'device_visual':'UNAVAILABLE','production_scene_connected':False,'checks':checks}
    def save():(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def run(name,command,timeout=90):
        start=time.monotonic();r=subprocess.run(list(map(str,command)),capture_output=True,text=True,timeout=timeout)
        (OUT/(name+'.log')).write_text(r.stdout+r.stderr)
        checks.append({'name':name,'pass':r.returncode==0,'exit':r.returncode,'seconds':time.monotonic()-start})
        save();print(name,r.returncode,flush=True)
        if r.returncode:raise RuntimeError(name+':'+r.stderr[-1600:])
        return r
    save()
    try:
        sources=[NATIVE/n for n in ('SolumVfxStageExecutionJni.cpp','SolumVfxGpuProgramme.h','SolumVfxSourceGpuResources.h','SolumVfxParticleMeshDomain.h','SolumVfxGpuVertexPort.h')]
        sources+=[JAVA/n for n in ('SolumVfxStageExecution.java','SolumVfxStageMeshInput.java','SolumVfxStageProgramme.java','SolumVfxIndexedMesh.java','SolumVfxParameterSource.java')]
        receipt['inputs_sha256']={str(p):sha(p) for p in sources}
        compiler='/data/data/com.termux/files/usr/bin/clang++'
        run('mesh_domain_compile',[compiler,'-std=c++17','-Wall','-Wextra','-Werror','-I'+str(NATIVE.parent),ROOT/'tools/native/SolumVfxParticleMeshDomainTest.cpp','-o',OUT/'mesh-domain-test'])
        run('mesh_domain_contract',[OUT/'mesh-domain-test'])
        baseline=json.loads(BASE.read_bytes());flags=baseline['factory_compile_flags']
        receipt['compile_flags']=flags;receipt['flags_origin_sha256']=sha(BASE)
        run('native_factory_compile',[compiler,*flags,'-c',NATIVE/'SolumVfxStageExecutionJni.cpp','-o',OUT/'SolumVfxStageExecutionJni.o'])
        classpath=[LAB/'target_integration/stage_project_java_04/classes.jar',ROOT/'_work/device_twin_java_prereq/filament/classes.jar',Path('/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar')]
        receipt['classpath_sha256']={str(p):sha(p) for p in classpath};classes=OUT/'classes';classes.mkdir(exist_ok=True)
        java_sources=[JAVA/n for n in ('SolumVfxStageExecution.java','SolumVfxStageMeshInput.java','SolumVfxStageProgramme.java','SolumVfxIndexedMesh.java','SolumVfxParameterSource.java')]
        run('java_factory_compile',['javac','-J-Xmx128m','-source','8','-target','8','-proc:none','-sourcepath','','-cp',':'.join(map(str,classpath)),'-d',classes,*java_sources])
        if any(sha(p)!=digest for p,digest in receipt['inputs_sha256'].items()):raise RuntimeError('SOURCE_CHANGED_DURING_CHECK')
        receipt['status']='SCOPED_COMPILE_AND_DOMAIN_PASS_NOT_RUNTIME';save();return 0
    except Exception as error:
        receipt.update(status='INCOMPLETE',reason=str(error)[-2000:],action='NO_RUNTIME_CREDIT_FIX_CAUSE');save();print(str(error)[-2000:]);return 1
if __name__=='__main__':raise SystemExit(main())
