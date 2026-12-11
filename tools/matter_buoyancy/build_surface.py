#!/usr/bin/env python3
"""New output only: native Matter/Jolt adapter, no Jolt/Filament/Qt rebuild."""
import argparse,hashlib,json,os,signal,subprocess,time,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/water_system_20261119';OUT.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def available():
    return next(int(s.split()[1])*1024 for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
def temperature():
    from run_surface import temp
    return temp()
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--native-build-tag')
    args=parser.parse_args()
    out=OUT
    if args.native_build_tag:
        if not args.native_build_tag.isalnum():parser.error('native build tag must be alphanumeric')
        out=OUT/('native_'+args.native_build_tag)
        out.mkdir(exist_ok=False)
    report=dict(owner='WATER_NATIVE_SURFACE_BUILD',status='STARTED',no_renderer_build=True,commands=[])
    def save():(out/'native_build.json').write_text(json.dumps(report,indent=2)+'\n')
    def run(cmd,name):
        if shutil.disk_usage(OUT).free<1024**3:raise RuntimeError('DISK_RESERVE_STOP_1GIB')
        if available()<1024**3 or temperature()>=45:raise RuntimeError('DEVICE_RESERVE_OR_THERMAL_PREFLIGHT')
        report['commands'].append(list(map(str,cmd)));save()
        with (out/(name+'.log')).open('w') as log:
            p=subprocess.Popen(list(map(str,cmd)),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                start=time.monotonic();last=start
                while p.poll() is None:
                    if available()<768*1024**2:raise RuntimeError('MEMORY_RESERVE_STOP')
                    if shutil.disk_usage(OUT).free<1024**3:raise RuntimeError('DISK_RESERVE_STOP_1GIB')
                    if time.monotonic()-start>180:raise RuntimeError('COMMAND_TIMEOUT')
                    if time.monotonic()-last>12:
                        last=time.monotonic()
                        if temperature()>=45:raise RuntimeError('THERMAL_STOP')
                    time.sleep(.4)
                if p.returncode:raise RuntimeError(name+'_FAILED_SEE_LOG')
            finally:
                if p.poll() is None:
                    os.killpg(p.pid,signal.SIGTERM)
                    try:p.wait(timeout=4)
                    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
    try:
        archive=ROOT/'_work/jolt_p2_android_arm64_termux/jolt/libJolt.a'
        assert sha(archive)=='e162d4019bd6f0a60f679cf68212d653d5cf6e59fc03c09eba2d8f2c62442e06'
        matter=ROOT/'apps/engine/src/main/cpp/matter'
        files=[matter/p for p in ('SolumMatterFluid.h','SolumWaterSpectrum.inc','SolumWaterWetDepth.inc')]
        files+=[ROOT/'tools/physics_p2/solum_jolt_physics_jni.cpp',Path(__file__),ROOT/'tools/matter_buoyancy/run_surface.py']
        report['source_sha256']={str(p):sha(p) for p in files};save()
        run(['clang++','-std=c++17','-O1','-DNDEBUG','-DJPH_OBJECT_STREAM','-fPIC','--target=aarch64-linux-android26','-pthread',
            '-I'+str(ROOT/'_work/jolt_p1_source'),'-shared','-Wl,--no-undefined','-Wl,-soname,libsolum_jolt_physics.so',
            ROOT/'tools/physics_p2/solum_jolt_physics_jni.cpp',archive,'-llog','-landroid','-o',out/'libsolum_jolt_physics.so'],'jolt_adapter')
        run([ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc','-p','mobile','-a','vulkan','-o',out/'water.filamat',
            ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat'],'water_material')
        report.update(status='PASS_NOT_RUNTIME',artifacts={p.name:sha(p) for p in (out/'libsolum_jolt_physics.so',out/'water.filamat')})
    except Exception as e:
        report.update(status='INCOMPLETE',OWNER='WATER_BUILD',REASON_CODE=str(e),EXPECTED='bounded_native_and_material',ACTUAL='not_complete',ACTION_TAKEN='PRESERVE_PRIOR_BINARIES');save();raise
    save();print(report['status'])
if __name__=='__main__':main()
