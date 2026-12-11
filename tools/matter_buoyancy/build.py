#!/usr/bin/env python3
"""Serial tiny adapter relink, pinned existing libJolt.a. Never rebuilds renderer/Jolt core."""
from pathlib import Path
import hashlib,json,subprocess
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/matter_buoyancy_20261107';OUT.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(c):return subprocess.run(list(map(str,c)),check=True,timeout=120,capture_output=True,text=True)
def main():
    sources=[ROOT/p for p in ('apps/engine/src/main/cpp/matter/SolumMatterCore.h','apps/engine/src/main/cpp/matter/SolumMatterFluid.h',
        'apps/engine/src/main/cpp/matter/SolumMatterJni.cpp','tools/physics_p2/solum_jolt_physics_jni.cpp','tools/matter_buoyancy/CoreCheck.cpp',
        'apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h')]
    archive=ROOT/'_work/jolt_p2_android_arm64_termux/jolt/libJolt.a'
    report={'OWNER':'MATTER_BUOYANCY_BUILD','stage':'STARTED','jolt_archive_sha256':sha(archive),'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in sources}}
    try:
        pin=subprocess.check_output(['git','-C',str(ROOT/'_work/jolt_p1_source'),'rev-parse','HEAD'],text=True).strip()
        if pin!='0373ec0dd762e4bc2f6acdb08371ee84fa23c6db':raise RuntimeError('JOLT_PIN_MISMATCH')
        flags=['clang++','-std=c++17','-O2','-fno-fast-math','-Wall','-Wextra']
        run(flags+[ROOT/'tools/matter_buoyancy/CoreCheck.cpp','-o',OUT/'core_check'])
        result=run([OUT/'core_check']);(OUT/'core.log').write_text(result.stdout);print(result.stdout,flush=True)
        run(flags+['-shared','-fPIC','-Wl,--no-undefined',ROOT/'apps/engine/src/main/cpp/matter/SolumMatterJni.cpp','-o',OUT/'libsolum_matter.so'])
        run(['clang++','-std=c++17','-O2','-DNDEBUG','-DJPH_OBJECT_STREAM','-fPIC','--target=aarch64-linux-android26','-pthread',
            '-I'+str(ROOT/'_work/jolt_p1_source'),'-shared','-Wl,--no-undefined','-Wl,-soname,libsolum_jolt_physics.so',
            ROOT/'tools/physics_p2/solum_jolt_physics_jni.cpp',archive,'-llog','-landroid','-o',OUT/'libsolum_jolt_physics.so'])
        report.update(stage='PASS',libraries={p.name:sha(p) for p in OUT.glob('*.so')})
        print('NATIVE_ADAPTER_BUILD_PASS',flush=True)
    except Exception as error:
        report.update(stage='FAILED',REASON_CODE=type(error).__name__,INPUT_STATE='pinned_sources',EXPECTED='serial_compile_link',ACTUAL=str(error),ACTION_TAKEN='KEEP_PREVIOUS_ARTIFACTS')
        if isinstance(error,subprocess.CalledProcessError):(OUT/'build_error.log').write_text(error.stdout+'\n'+error.stderr)
        raise
    finally:(OUT/'build_receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
