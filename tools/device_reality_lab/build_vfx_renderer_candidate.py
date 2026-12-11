#!/usr/bin/env python3
"""Sequential, resumable renderer-layout closure; isolated archive only.

All CMake source objects are rebuilt under unique path-derived names. Original
resource objects are retained verbatim. Independent compile failures accumulate;
no archive is admitted until every source succeeds. Active JNI is never touched.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
FORK = ROOT/'_work/filament_v1714_patchcheck'
OUT = ROOT/'_work/vfx_compute_native_v1/renderer_candidate'
BASE = FORK/'out/android-release/filament/lib/arm64-v8a/libfilament.a'
AR = '/data/data/com.termux/files/usr/bin/llvm-ar'
CLANG = '/data/data/com.termux/files/usr/bin/clang++'


def source_closure(cmake):
    match = re.search(r'set\(SRCS\s+(.*?)\)', cmake, re.S)
    if not match:
        raise ValueError('RENDERER_SOURCE_LIST_MISSING')
    tokens = re.sub(r'#[^\n]*', '', match[1]).split()
    if not tokens or any(not re.fullmatch(r'src/[A-Za-z0-9_/]+\.cpp', x) for x in tokens):
        raise ValueError('RENDERER_SOURCE_TOKEN_UNSUPPORTED')
    if len(tokens) != len(set(tokens)):
        raise ValueError('RENDERER_SOURCE_DUPLICATE')
    return tokens


def object_name(source):
    return source.replace('/', '__')+'.o'


def retained_members(members, sources):
    rest = Counter(members)
    required = Counter(Path(s).name+'.o' for s in sources)
    if any(rest[n] != count for n, count in required.items()):
        raise ValueError('RENDERER_CLOSURE_MEMBER_MISMATCH')
    rest.subtract(required)
    retained = list(rest.elements())
    if any(n != 'Resource.cpp.o' and not re.fullmatch(r'[A-Za-z0-9_]+\.S\.o', n) for n in retained):
        raise ValueError('RENDERER_UNCLASSIFIED_MEMBER')
    if len(retained) != len(set(retained)):
        raise ValueError('RENDERER_RETAINED_MEMBER_AMBIGUOUS')
    return retained


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def publish(receipt):
    tmp = OUT/'manifest.json.tmp'
    tmp.write_text(json.dumps(receipt, indent=2)+'\n')
    os.replace(tmp, OUT/'manifest.json')


def link_jni(receipt, candidate):
    """Keep active JNI and its object tree read-only; compile only new wrappers."""
    build=FORK/'out/cmake-filament-jni-arm64-v5'
    active=build/'libfilament-jni.so'; active_sha=sha(active)
    backend=ROOT/'_work/vfx_compute_native_v1/libbackend.a'
    if not backend.is_file(): raise RuntimeError('RENDERER_BACKEND_CANDIDATE_MISSING')
    lines=subprocess.check_output(['ninja','-C',str(build),'-t','commands','libfilament-jni.so'],text=True).splitlines()
    links=[s for s in lines if ' -shared ' in s and 'libfilament-jni.so' in s]
    if len(links)!=1: raise RuntimeError('RENDERER_JNI_LINK_RECIPE_AMBIGUOUS')
    tokens=shlex.split(links[0]); start=tokens.index('&&')+1 if '&&' in tokens else 0
    end=tokens.index('&&',start) if '&&' in tokens[start:] else len(tokens)
    command=tokens[start:end]
    for old,new in [(BASE,candidate),(BASE.with_name('libbackend.a'),backend)]:
        hits=[i for i,a in enumerate(command) if a==str(old) or
              (a.endswith('/'+old.name) and Path(a).resolve()==old.resolve())]
        if len(hits)!=1: raise RuntimeError('RENDERER_JNI_ARCHIVE_BINDING_AMBIGUOUS:'+old.name)
        command[hits[0]]=str(new)
    for name in ('View','MaterialInstance'):
        matches=[s for s in lines if ' -c ' in s and s.endswith('/src/main/cpp/'+name+'.cpp')]
        if len(matches)!=1: raise RuntimeError('RENDERER_JNI_WRAPPER_RECIPE_AMBIGUOUS:'+name)
        compile_command=shlex.split(matches[0]); obj=OUT/('jni_'+name+'.o')
        old_object=compile_command[compile_command.index('-o')+1]
        compile_command[compile_command.index('-o')+1]=str(obj)
        for flag in ('-MF','-MT'):
            if flag in compile_command:
                compile_command[compile_command.index(flag)+1]=str(obj)+('.d' if flag=='-MF' else '')
        compile_command.insert(1,'-I'+str(FORK/'filament/include'))
        run=subprocess.run(compile_command,cwd=build,capture_output=True,text=True,timeout=180)
        if run.returncode: raise RuntimeError('RENDERER_JNI_WRAPPER_COMPILE:'+name+':'+run.stderr[-4000:])
        if command.count(old_object)!=1: raise RuntimeError('RENDERER_JNI_WRAPPER_LINK_BINDING:'+name)
        command[command.index(old_object)]=str(obj)
    output=OUT/'libfilament-jni.so'; command[command.index('-o')+1]=str(output)
    if '--diagnostic-panic' in sys.argv:
        probe=ROOT/'tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.cpp'
        obj=OUT/'diagnostic_panic.o'
        # Match retained libutils exception-enabled Panic ABI in the diagnostic bridge.
        flags=[f for f in receipt['flags'] if f!='-fno-exceptions']
        flags.append('-I'+str(FORK/'android'))
        run=subprocess.run([CLANG,*flags,'-c',str(probe),'-o',str(obj)],capture_output=True,text=True,timeout=120)
        if run.returncode:raise RuntimeError('RENDERER_PANIC_BRIDGE_COMPILE:'+run.stderr[-4000:])
        command.insert(command.index('-shared'),str(obj))
        receipt['diagnostic_panic_bridge']={'source_sha256':sha(probe),'object_sha256':sha(obj),
                                          'production_runtime':False}
    command.insert(command.index('-shared'),'-Wl,--no-undefined')
    command=[('-Wl,--dependency-file='+str(OUT/'jni-link.d')) if a.startswith('-Wl,--dependency-file=')
             else ('--dependency-file='+str(OUT/'jni-link.d')) if a.startswith('--dependency-file=') else a for a in command]
    receipt.update(status='JNI_LINK_RUNNING',link_command=command); publish(receipt)
    run=subprocess.run(command,cwd=build,capture_output=True,text=True,timeout=180)
    if run.returncode: raise RuntimeError('RENDERER_JNI_LINK_FAILED:'+run.stderr[-5000:])
    if sha(active)!=active_sha: raise RuntimeError('RENDERER_ACTIVE_JNI_CHANGED')
    receipt.update(status='JNI_CANDIDATE_LINK_PASS',linked_jni=True,candidate_jni=str(output),
                   candidate_jni_sha256=sha(output),active_jni_sha256=active_sha,
                   NEXT_EXACT_ACTION='Current source publisher/paired geometry;bounded Mali command/image controls,not compile-only admission.')
    publish(receipt)


def main():
    if shutil.disk_usage(ROOT).free < 350*1024*1024:
        raise RuntimeError('RENDERER_CANDIDATE_STORAGE_UNSAFE')
    OUT.mkdir(parents=True, exist_ok=True)
    resources = ROOT/'_work/vfx_compute_native_v1/renderer_resources'
    recovery = json.loads((resources/'resource_header_recovery.json').read_text())
    if recovery['archive_sha256'] != sha(BASE) or recovery['binary_package_identity'] != 'BYTE_IDENTICAL':
        raise RuntimeError('RENDERER_RESOURCE_IDENTITY_MISMATCH')
    from recover_filament_resource_headers import recover_dfg
    dfg = recover_dfg(BASE, resources, Path(AR), ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/resgen')
    sources = source_closure((FORK/'filament/CMakeLists.txt').read_text())
    members = subprocess.check_output([AR, 't', str(BASE)], text=True).splitlines()
    retained = retained_members(members, sources)
    flags = ['--target=aarch64-linux-android26',
             '--sysroot=/data/data/com.termux/files/home/android-sdk/ndk/25.1.8937393/toolchains/llvm/prebuilt/linux-x86_64/sysroot',
             '-std=c++20', '-O3', '-DNDEBUG', '-fPIC', '-fno-rtti', '-fno-exceptions',
             '-ffunction-sections', '-fdata-sections', '-ffast-math', '-fno-finite-math-only',
             '-ffp-contract=fast', '-fvisibility-inlines-hidden',
             '-DFILAMENT_SUPPORTS_VULKAN=1', '-DUTILS_HAS_THREADING=1',
             '-DFILAMENT_TARGET_MOBILE=1', '-DFILAMENT_DFG_LUT_SIZE=64',
             '-Wno-nullability-completeness', '-Wno-nullability-completeness-on-arrays',
             '-I'+str(resources)]
    for directory in ('filament/src','filament/include','filament/backend/include','filament/backend/src',
            'libs/utils/include','libs/math/include','libs/filabridge/include','libs/filaflat/include',
            'libs/ibl/include','libs/geometry/include','libs/bluevk/include','libs/bluegl/include',
            'libs/filameshio/include','libs/ktxreader/include','libs/filamat/include',
            'third_party/robin-map/include','third_party/robin-map','third_party/perfetto',
            'third_party/stb','third_party/tsl/include','third_party/zstd/lib'):
        flags.append('-I'+str(FORK/directory))
    version = subprocess.check_output([CLANG, '--version'], text=True).splitlines()[0]
    identities = {str(FORK/'filament'/s): sha(FORK/'filament'/s) for s in sources}
    header_identities = {str(p):sha(p) for area in ('src','include')
                         for p in (FORK/'filament'/area).rglob('*.h')}
    receipt = {'schema':'solum.renderer-candidate/v1', 'status':'COMPILING',
               'required':len(sources), 'completed':0, 'compiled':[], 'reused':[], 'failures':[],
               'source_identity':identities, 'header_identity':header_identities,
               'baseline_sha256':sha(BASE), 'flags':flags,
               'compiler_version':version, 'retained_members':retained, 'dfg':dfg,
               'active_jni_replaced':False, 'linked_jni':False, 'gpu_executed':False}
    publish(receipt)
    for s in sources:
        if shutil.disk_usage(ROOT).free < 180*1024*1024:
            receipt.update(status='STORAGE_BLOCKER', current_source=s); publish(receipt)
            return 1
        src = FORK/'filament'/s; obj = OUT/object_name(s)
        dep = obj.with_suffix('.d'); stamp = obj.with_suffix('.json')
        previous = json.loads(stamp.read_text()) if stamp.exists() else {}
        dependencies = previous.get('dependencies', {})
        cached = (obj.exists() and previous.get('flags') == flags and
                  previous.get('compiler_version') == version and
                  previous.get('object_sha256') == sha(obj) and dependencies and
                  all(Path(p).exists() and sha(p) == h for p,h in dependencies.items()))
        receipt['current_source'] = s; publish(receipt)
        if not cached:
            start = time.monotonic()
            run = subprocess.run([CLANG,*flags,'-MMD','-MF',str(dep),'-c',str(src),'-o',str(obj)],
                                 capture_output=True,text=True,timeout=240)
            if run.returncode:
                receipt['failures'].append({'source':s,'OWNER':'FilamentRendererCandidate',
                    'REASON_CODE':'OBJECT_COMPILE_FAILED','INPUT_STATE':s,
                    'EXPECTED':'Android arm64 object','ACTUAL':run.stderr[-5000:],
                    'ACTION_TAKEN':'CONTINUE_INDEPENDENT_COMPILES_NO_ARCHIVE_ADMISSION'})
                publish(receipt)
                print(json.dumps({'failed':s,'seconds':round(time.monotonic()-start,2)}),flush=True)
                continue
            deps = shlex.split(dep.read_text().replace('\\\n',' ').split(':',1)[1])
            if sha(src) != identities[str(src)]:
                raise RuntimeError('RENDERER_SOURCE_CHANGED_DURING_COMPILE:'+s)
            stamp.write_text(json.dumps({'flags':flags,'compiler_version':version,
                             'dependencies':{p:sha(p) for p in deps},'object_sha256':sha(obj)})+'\n')
        receipt['reused' if cached else 'compiled'].append(s)
        receipt['completed'] += 1; publish(receipt)
        print(json.dumps({'completed':receipt['completed'],'required':len(sources),'source':s,'cached':bool(cached)}),flush=True)
    if receipt['failures']:
        receipt['status']='COMPILE_FAILURE_BATCH';publish(receipt);return 1
    if (sha(BASE) != receipt['baseline_sha256'] or any(sha(p)!=h for p,h in identities.items())
            or any(not Path(p).exists() or sha(p)!=h for p,h in header_identities.items())):
        raise RuntimeError('RENDERER_BUILD_IDENTITY_CHANGED')
    originals = OUT/'original_resources'; originals.mkdir(exist_ok=True)
    for member in retained:
        (originals/member).write_bytes(subprocess.check_output([AR,'p',str(BASE),member]))
    candidate = OUT/'libfilament.a'
    # A new unique-name archive, not basename replacement of public/private objects.
    staging = OUT/'libfilament.staging.a'
    if staging.exists(): staging.unlink()  # Only this tool's incomplete generated archive.
    subprocess.run([AR,'rcs',str(staging),*[str(OUT/object_name(s)) for s in sources],
                    *[str(originals/m) for m in retained]],check=True,capture_output=True)
    os.replace(staging,candidate)
    receipt.update(status='RENDERER_ARCHIVE_PASS',candidate_archive=str(candidate),
                   candidate_sha256=sha(candidate),NEXT_EXACT_ACTION='Relink isolated JNI with updated View/MaterialInstance wrappers and backend candidate;active library unchanged.')
    publish(receipt)
    if '--link-jni' in sys.argv:
        link_jni(receipt,candidate)
    return 0


if __name__ == '__main__':
    try:
        result = main()
    except Exception as failure:
        if OUT.exists():
            previous = json.loads((OUT/'manifest.json').read_text()) if (OUT/'manifest.json').exists() else {}
            previous.update(status='FAIL',OWNER='FilamentRendererCandidate',
                REASON_CODE=type(failure).__name__,INPUT_STATE=previous.get('current_source','BUILD_SETUP'),
                EXPECTED='Complete isolated dependency-consistent candidate',ACTUAL=str(failure)[-6000:],
                ACTION_TAKEN='PRESERVE_RESUME_CACHE_AND_ACTIVE_JNI')
            publish(previous)
        raise
    raise SystemExit(result)
