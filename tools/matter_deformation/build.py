#!/usr/bin/env python3
"""One tiny native adapter relink; existing Jolt archive and renderer remain untouched."""
from pathlib import Path
import subprocess,json,hashlib
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/matter_deformation_20261107';OUT.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(c):return subprocess.run(list(map(str,c)),check=True,timeout=120,capture_output=True,text=True)
def main():
    paths=[ROOT/p for p in ('apps/engine/src/main/cpp/matter/SolumMatterDeformation.h','apps/engine/src/main/cpp/physics/SolumJoltDeformablePanel.h',
        'tools/physics_p2/solum_jolt_physics_jni.cpp','tools/matter_deformation/CoreCheck.cpp')]
    dependencies=paths+[ROOT/p for p in ('apps/engine/src/main/cpp/matter/SolumMatterCore.h','apps/engine/src/main/cpp/matter/SolumMatterFluid.h',
        'apps/engine/src/main/cpp/matter/SolumMatterFracture.h','apps/engine/src/main/cpp/physics/SolumJoltFractureSlab.h',
        'apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h','tools/matter_deformation/FractureCoreCheck.cpp')]
    report={'OWNER':'MATTER_DEFORMATION_BUILD','stage':'STARTED','source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in dependencies}}
    try:
        result=run(['clang++','-std=c++17','-O2','-Wall','-Wextra','-Werror',paths[-1],'-o',OUT/'core_check'])
        result=run([OUT/'core_check']);(OUT/'core.log').write_text(result.stdout);print(result.stdout,flush=True)
        run(['clang++','-std=c++17','-O2','-Wall','-Wextra','-Werror',ROOT/'tools/matter_deformation/FractureCoreCheck.cpp','-o',OUT/'fracture_core_check'])
        result=run([OUT/'fracture_core_check']);(OUT/'fracture_core.log').write_text(result.stdout);print(result.stdout,flush=True)
        archive=ROOT/'_work/jolt_p2_android_arm64_termux/jolt/libJolt.a';report['jolt_archive_sha256']=sha(archive)
        run(['clang++','-std=c++17','-O2','-DNDEBUG','-DJPH_OBJECT_STREAM','-fPIC','--target=aarch64-linux-android26','-pthread',
            '-I'+str(ROOT/'_work/jolt_p1_source'),'-shared','-Wl,--no-undefined','-Wl,-soname,libsolum_jolt_physics.so',
            paths[2],archive,'-llog','-landroid','-o',OUT/'libsolum_jolt_physics.so'])
        report.update(stage='PASS',library_sha256=sha(OUT/'libsolum_jolt_physics.so'));print('DEFORMATION_NATIVE_LINK_PASS')
    except Exception as e:
        report.update(stage='FAILED',REASON_CODE=type(e).__name__,INPUT_STATE='panel_sources',EXPECTED='serial_native_link',ACTUAL=str(e),ACTION_TAKEN='KEEP_WATER_ARTIFACTS')
        if isinstance(e,subprocess.CalledProcessError):(OUT/'build_error.log').write_text(e.stdout+'\n'+e.stderr);print(e.stderr[-3500:])
        raise
    finally:(OUT/'build_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
