#!/usr/bin/env python3
"""Bounded UI-only Android build. Links existing Filament JNI, never another Engine.
No Gradle, APK, renderer rebuild, download, or automatic device execution.
"""
import argparse
import hashlib
import json
import shutil
import shlex
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILAMENT = ROOT / '_work/filament_v1714_patchcheck'
COMPILER = Path('/data/data/com.termux/files/usr/bin/clang++')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--native', type=Path, default=FILAMENT / 'out/cmake-filament-jni-arm64-v5/libfilament-jni.so')
    parser.add_argument('--relink-ui-exports',action='store_true',help='Separate JNI candidate, existing objects, public Path/EntityManager/Fence exports only')
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / '_work' not in output.parents:
        raise ValueError('STUDIO_BUILD_OUTPUT_MUST_BE_WORK_CHILD')
    output.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output).free < 512*1024*1024:
        raise ValueError('STUDIO_BUILD_FREE_STORAGE_512MIB_REQUIRED')
    generated = output / 'generated/resources'
    generated.mkdir(parents=True, exist_ok=True)
    obj = output / 'objects'
    obj.mkdir(exist_ok=True)
    receipt = dict(schema='solum.vfx.native-studio-build/v1', status='BUILDING',
                   native_sha256=sha(args.native), native_path=str(args.native.resolve()),
                   second_filament_copy=False, apk=False, commands=[])
    started = time.monotonic()
    def save():
        (output / 'build_receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    def run(command,cwd=None):
        receipt['commands'].append(list(map(str, command)))
        save()
        with (output / 'build.log').open('a') as log:
            log.write('\nCOMMAND '+json.dumps(list(map(str, command)))+'\n');log.flush()
            subprocess.run(list(map(str, command)), cwd=cwd, stdout=log, stderr=log, check=True, timeout=150)
    save()
    try:
        native=args.native.resolve()
        if args.relink_ui_exports:
            build=FILAMENT/'out/cmake-filament-jni-arm64-v5'
            originalMap=FILAMENT/'android/filament-android/libfilament-jni.map'
            mapText=originalMap.read_text()
            if mapText.count('local: *;')!=1:raise ValueError('JNI_EXPORT_MAP_SHAPE_CHANGED')
            exported='*utils*Path*;\n    *utils*EntityManager*;\n    *utils*Panic*;\n    *filament*Fence*;\n\n  local: *;'
            candidateMap=output/'ui-public-exports.map'
            candidateMap.write_text(mapText.replace('local: *;',exported))
            raw=subprocess.run(['ninja','-C',str(build),'-t','commands','libfilament-jni.so'],
                check=True,capture_output=True,text=True,timeout=20).stdout.splitlines()[-1]
            command=shlex.split(raw)
            if command[:2]!=[':','&&'] or command[-2:]!=['&&',':']:
                raise ValueError('JNI_LINK_COMMAND_SHAPE_CHANGED')
            command=command[2:-2]
            if command.count('-o')!=1:raise ValueError('JNI_LINK_OUTPUT_AMBIGUOUS')
            native=output/'libfilament-jni.so'
            command[command.index('-o')+1]=str(native)
            command=[f'-Wl,--version-script={candidateMap}' if arg.startswith('-Wl,--version-script=') else
                     f'--dependency-file={output}/jni-link.d' if arg.startswith('--dependency-file=') else arg
                     for arg in command]
            command.insert(1,'-Wl,-u,_ZN5utils4PathC1EPKc')
            run(command,cwd=build)
            receipt.update(native_path=str(native),native_sha256=sha(native),
                native_relink_only=True,original_export_map_sha256=sha(originalMap),
                candidate_export_map_sha256=sha(candidateMap))
        tools = ROOT / '_work/toolchains/filament_1_71_4_arm/filament/bin'
        materials = []
        for name in ('uiBlit', 'uiBlitExternal'):
            source = FILAMENT / f'libs/filagui/src/materials/{name}.mat'
            destination = generated / (name+'.filamat')
            run([tools/'matc', '-a', 'opengl', '-a', 'vulkan', '-p', 'mobile', '-o', destination, source])
            materials.append(destination)
        run([tools/'resgen','-p','filagui_resources','-x',generated,'-c',*materials])
        sources = [FILAMENT/f'third_party/imgui/{name}.cpp' for name in
                   ('imgui','imgui_draw','imgui_tables','imgui_widgets')]
        sources += [FILAMENT/'libs/filagui/src/ImGuiHelper.cpp',
                    ROOT/'apps/engine/src/main/cpp/vfx/SolumVfxStudioUi.cpp',
                    generated/'filagui_resources.c']
        includes = [FILAMENT/'out/android-release/filament/include',
                    FILAMENT/'filament/backend/include',
                    FILAMENT/'third_party/imgui', FILAMENT/'libs/filagui/include', output]
        flags = ['-std=c++20','-O1','-g0','-fPIC','-fvisibility=hidden','-pthread',
                 '-Wno-deprecated-declarations',*[f'-I{p}' for p in includes]]
        objects=[]
        receipt['inputs_sha256']={str(p):sha(p) for p in sources if p.exists()}
        receipt['inputs_sha256'].update({str(FILAMENT/f'libs/filagui/src/materials/{name}.mat'):
            sha(FILAMENT/f'libs/filagui/src/materials/{name}.mat') for name in ('uiBlit','uiBlitExternal')})
        receipt['inputs_sha256'][str(tools/'matc')]=sha(tools/'matc')
        receipt['inputs_sha256'][str(Path(__file__).resolve())]=sha(Path(__file__))
        for index, source in enumerate(sources):
            target=obj/f'{index}_{source.stem}.o'
            # imgui sources are independent of Filament headers. Reuse only the
            # exact compiler/flags/source+local-header identity recorded here.
            signature=hashlib.sha256(json.dumps(dict(source=sha(source),flags=flags,
                compiler=sha(COMPILER.resolve()),headers={str(p):sha(p) for p in sorted(
                (FILAMENT/'third_party/imgui').glob('*.h'))})).encode()).hexdigest()
            stamp=target.with_suffix('.key')
            if index<4 and target.is_file() and stamp.is_file() and stamp.read_text()==signature:
                objects.append(target);continue
            compileFlags=flags if source.suffix!='.c' else [f for f in flags if f!='-std=c++20']+['-x','c']
            run([COMPILER,*compileFlags,'-c',source,'-o',target]);objects.append(target)
            if index<4:stamp.write_text(signature)
        library=output/'libsolum-vfx-studio.so'
        run([COMPILER,'-shared','-pthread','-Wl,--no-undefined','-Wl,-z,max-page-size=16384',
             *objects,native,'-o',library])
        if any(sha(Path(path))!=value for path,value in receipt['inputs_sha256'].items()):
            raise ValueError('STUDIO_SOURCE_CHANGED_DURING_BUILD')
        shutil.copyfile(FILAMENT/'third_party/imgui/LICENSE.txt',output/'LICENSE_IMGUI.txt')
        shutil.copyfile(FILAMENT/'LICENSE',output/'LICENSE_FILAGUI_APACHE2.txt')
        receipt.update(status='NATIVE_UI_BUILD_PASS',artifact_sha256=sha(library),
                       artifact_bytes=library.stat().st_size,runtime='NOT_RUN')
    except Exception as error:
        receipt.update(status='NATIVE_UI_BUILD_FAILED',error=str(error),
                       owner='native_studio_build',action='INSPECT_FIRST_CAUSAL_ERROR_NO_BLIND_RETRY')
        raise
    finally:
        receipt['elapsed_seconds']=round(time.monotonic()-started,3);save()
    print(json.dumps(receipt,ensure_ascii=False))


if __name__ == '__main__':
    main()
