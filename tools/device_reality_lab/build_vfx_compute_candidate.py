#!/usr/bin/env python3
"""Bounded existing-backend rebuild; never replaces the active JNI library.

Changed Vulkan private layouts require all archive Vulkan users, not only five
edited cpp files. Preserve other archive members. Existing compiler/toolchain
only, sequential compilation, dependency-aware resume in one fixed cache.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
FORK=ROOT/'_work/filament_v1714_patchcheck'
OUT=ROOT/'_work/vfx_compute_native_v1'
CLANG=Path('/data/data/com.termux/files/usr/bin/clang++')
AR=Path('/data/data/com.termux/files/usr/bin/llvm-ar')
BASE=FORK/'out/android-release/filament/lib/arm64-v8a/libbackend.a'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_receipt(receipt):
    OUT.mkdir(parents=True,exist_ok=True)
    temporary=OUT/'manifest.json.tmp'
    temporary.write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    os.replace(temporary,OUT/'manifest.json')


def link_candidate(receipt, candidate):
    """Reuse the existing JNI recipe/objects, replacing only the backend input/output."""
    build=FORK/'out/cmake-filament-jni-arm64-v5'
    active=build/'libfilament-jni.so'
    active_identity=sha(active)
    commands=subprocess.check_output(['/usr/bin/ninja','-C',str(build),'-t','commands','libfilament-jni.so'],text=True)
    links=[line for line in commands.splitlines() if ' -shared ' in line and 'libfilament-jni.so' in line]
    if len(links)!=1:raise RuntimeError('NATIVE_COMPUTE_JNI_LINK_RECIPE_AMBIGUOUS')
    tokens=shlex.split(links[0])
    begin=tokens.index('&&')+1 if '&&' in tokens else 0
    end=tokens.index('&&',begin) if '&&' in tokens[begin:] else len(tokens)
    command=tokens[begin:end]
    output=OUT/'libfilament-jni.so'
    if command.count(str(BASE))!=1:raise RuntimeError('NATIVE_COMPUTE_JNI_BASELINE_BINDING_MISMATCH')
    command[command.index(str(BASE))]=str(candidate)
    command[command.index('-o')+1]=str(output)
    command.insert(command.index('-shared'),'-Wl,--no-undefined')
    if '--compute-probe' in sys.argv:
        probe=ROOT/'tools/device_reality_lab/probes/SolumVfxComputeProbe.cpp'
        resource_owner=ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxSourceGpuResources.h'
        probe_identity={str(path):sha(path) for path in (probe,resource_owner)}
        probe_flags=list(receipt['flags'])
        probe_flags.append('-I'+str(ROOT/'apps/engine/src/main/cpp'))
        for directory in ('filament/src','filament/include','libs/filabridge/include',
                'libs/filaflat/include','libs/ibl/include','libs/geometry/include'):
            probe_flags.append('-I'+str(FORK/directory))
        probe_object=OUT/'SolumVfxComputeProbe.o'
        compiled=subprocess.run([str(CLANG),*probe_flags,'-c',str(probe),'-o',str(probe_object)],
                capture_output=True,text=True,timeout=120)
        if compiled.returncode:
            raise RuntimeError('NATIVE_COMPUTE_PROBE_COMPILE:'+compiled.stderr[-5000:])
        if any(sha(path)!=digest for path,digest in probe_identity.items()):
            raise RuntimeError('NATIVE_COMPUTE_PROBE_SOURCE_CHANGED_DURING_COMPILE')
        command.insert(command.index('-shared'),str(probe_object))
        receipt['diagnostic_probe']={'source':str(probe),'sha256':sha(probe),
            'object_sha256':sha(probe_object),'production_runtime':False,
            'native_resource_owner':str(resource_owner),'native_resource_owner_sha256':sha(resource_owner)}
    command=[('-Wl,--dependency-file='+str(OUT/'jni-link.d')) if arg.startswith('-Wl,--dependency-file=')
        else ('--dependency-file='+str(OUT/'jni-link.d')) if arg.startswith('--dependency-file=') else arg for arg in command]
    receipt['link_command']=command;receipt['status']='JNI_LINK_RUNNING';write_receipt(receipt)
    run=subprocess.run(command,cwd=build,capture_output=True,text=True,timeout=180)
    if run.returncode:
        receipt.update(status='FAIL',REASON_CODE='NATIVE_COMPUTE_JNI_LINK',INPUT_STATE=str(candidate),
            EXPECTED='isolated JNI candidate',ACTUAL=run.stderr[-5000:],
            ACTION_TAKEN='PRESERVE_ARCHIVE_AND_ACTIVE_JNI')
        write_receipt(receipt);return False
    if sha(active)!=active_identity:raise RuntimeError('NATIVE_COMPUTE_ACTIVE_JNI_CHANGED')
    receipt.update(status='JNI_CANDIDATE_LINK_PASS',linked_jni=True,candidate_jni=str(output),
        candidate_jni_sha256=sha(output),active_jni_sha256=active_identity,
        NEXT_EXACT_ACTION='Execute bounded source compute/readback proof;then persistent native pools/source inputs/renderer integration. Active JNI unchanged.')
    write_receipt(receipt);return True


def main():
    if shutil.disk_usage(ROOT).free < 200*1024*1024:
        raise RuntimeError('NATIVE_COMPUTE_CANDIDATE_STORAGE_UNSAFE')
    flags=['--target=aarch64-linux-android26',
        '--sysroot=/data/data/com.termux/files/home/android-sdk/ndk/25.1.8937393/toolchains/llvm/prebuilt/linux-x86_64/sysroot',
        '-std=c++20','-O3','-DNDEBUG','-fPIC','-fno-rtti','-ffunction-sections','-fdata-sections',
        '-ffast-math','-fno-finite-math-only','-ffp-contract=fast','-fvisibility-inlines-hidden',
        '-DFILAMENT_SUPPORTS_VULKAN=1','-DUTILS_HAS_THREADING=1']
    for directory in ('filament/backend/include','filament/backend/src','libs/utils/include','libs/bluevk/include',
            'libs/math/include','third_party/robin-map/include','third_party/vkmemalloc/include',
            'third_party/vulkan-headers/include','third_party/perfetto','third_party/smol-v/source',
            'third_party/spirv-headers/include'):
        flags.append('-I'+str(FORK/directory))
    members=subprocess.check_output([str(AR),'t',str(BASE)],text=True).splitlines()
    names=[name for name in members if name.startswith('Vulkan') or name in ('Resource.cpp.o','ResourceManager.cpp.o','Conversion.cpp.o','Spirv.cpp.o')]
    if len(names)!=len(set(names)) or len(names)<20:raise RuntimeError('NATIVE_COMPUTE_ARCHIVE_CLOSURE_AMBIGUOUS')
    files=list((FORK/'filament/backend/src/vulkan').rglob('*.cpp'))
    sources=[]
    for name in names:
        candidates=[p for p in files if p.name+'.o'==name]
        if len(candidates)!=1:raise RuntimeError('NATIVE_COMPUTE_SOURCE_NOT_UNIQUE:'+name)
        sources.append((name,candidates[0]))
    source_identity={str(p.relative_to(ROOT)):sha(p) for _,p in sources}
    header_identity={str(p):sha(p) for p in (FORK/'filament/backend/src/vulkan').rglob('*.h')}
    forced={arg.split('=',1)[1] for arg in sys.argv if arg.startswith('--force-object=')}
    if not forced.issubset(set(names)):raise RuntimeError('NATIVE_COMPUTE_FORCE_OBJECT_NOT_IN_CLOSURE')
    receipt={'status':'RUNNING','OWNER':'ExistingFilamentVulkanComputeCandidate','archive_baseline_sha256':sha(BASE),
        'compiler_version':subprocess.check_output([str(CLANG),'--version'],text=True).splitlines()[0],
        'source_identity':source_identity,'flags':flags,'completed':0,'required':len(sources),'compiled':[],'reused':[],
        'active_jni_replaced':False,'linked_jni':False,'gpu_executed':False,'runtime_admitted':False}
    write_receipt(receipt)
    try:
        for name,source in sources:
            receipt['current_source']=str(source.relative_to(ROOT));write_receipt(receipt)
            object_path=OUT/name;dependency=OUT/(name+'.d');stamp=OUT/(name+'.json')
            previous=json.loads(stamp.read_bytes()) if stamp.exists() else {}
            deps=previous.get('dependencies',{})
            reusable=name not in forced and object_path.exists() and sha(object_path)==previous.get('object_sha256') and previous.get('flags')==flags and previous.get('compiler_version')==receipt['compiler_version'] \
                and deps and all(Path(p).exists() and sha(p)==digest for p,digest in deps.items())
            if reusable:
                receipt['reused'].append(name)
            else:
                before=sha(source)
                existing_dependencies={p:sha(p) for p in deps if Path(p).exists()}
                command=[str(CLANG),*flags,'-MMD','-MF',str(dependency),'-c',str(source),'-o',str(object_path)]
                run=subprocess.run(command,capture_output=True,text=True,timeout=240)
                if run.returncode:
                    receipt.update(status='FAIL',REASON_CODE='NATIVE_COMPUTE_SOURCE_COMPILE',INPUT_STATE=str(source),
                        EXPECTED='Android arm64 object',ACTUAL=run.stderr[-5000:],ACTION_TAKEN='PRESERVE_COMPLETED_OBJECTS_NO_ACTIVE_REPLACEMENT')
                    write_receipt(receipt);return 1
                if sha(source)!=before or any(sha(p)!=digest for p,digest in header_identity.items()) \
                        or any(sha(p)!=digest for p,digest in existing_dependencies.items()):
                    if stamp.exists():stamp.unlink()  # Generated cache only; never trust a mixed-version object.
                    raise RuntimeError('NATIVE_COMPUTE_DEPENDENCY_CHANGED_DURING_OBJECT_COMPILE:'+name)
                dependencies=dependency.read_text().replace('\\\n',' ').split(':',1)[1].split()
                stamp.write_text(json.dumps({'flags':flags,'compiler_version':receipt['compiler_version'],
                    'dependencies':{p:sha(p) for p in dependencies},'object_sha256':sha(object_path)},sort_keys=True)+'\n')
                receipt['compiled'].append(name)
            receipt['completed']+=1;write_receipt(receipt)
            if not reusable:
                print(json.dumps({'compiled_or_reused':receipt['completed'],'required':len(sources),'source':source.name}),flush=True)
        if any(sha(ROOT/p)!=digest for p,digest in source_identity.items()):raise RuntimeError('NATIVE_COMPUTE_SOURCE_CHANGED_DURING_BUILD')
        if sha(BASE)!=receipt['archive_baseline_sha256']:raise RuntimeError('NATIVE_COMPUTE_BASELINE_CHANGED_DURING_BUILD')
        candidate=OUT/'libbackend.a';shutil.copyfile(BASE,candidate)
        subprocess.run([str(AR),'r',str(candidate),*[str(OUT/name) for name in names]],check=True,capture_output=True)
        subprocess.run([str(AR),'s',str(candidate)],check=True,capture_output=True)
        receipt.update(status='BACKEND_ARCHIVE_PASS',candidate_archive=str(candidate),candidate_sha256=sha(candidate),
            NEXT_EXACT_ACTION='Relink isolated candidate JNI against this archive;physical source compute/readback gate;active JNI remains unchanged.')
        write_receipt(receipt);print(json.dumps({k:v for k,v in receipt.items() if k in ('status','completed','required','candidate_sha256','active_jni_replaced','gpu_executed')}))
        if ('--link-jni' in sys.argv or '--compute-probe' in sys.argv) and not link_candidate(receipt,candidate):return 1
        return 0
    except Exception as failure:
        receipt.update(status='FAIL',REASON_CODE=type(failure).__name__,ACTUAL=str(failure),
            ACTION_TAKEN='PRESERVE_RESUME_CACHE_NO_ACTIVE_REPLACEMENT')
        write_receipt(receipt);raise


if __name__=='__main__':sys.exit(main())
