#!/usr/bin/env python3
"""One existing VFX JNI module + C++ kernel tests; no Filament/APK build."""
import argparse,hashlib,json,subprocess,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--compiler-only',action='store_true',help='Build cold source compiler only; no JNI/kernel artefact claim')
    parser.add_argument('--path-resource-cli',action='store_true',help='Also build cold neutral mesh consumer of existing PathGeometry; no new renderer')
    parser.add_argument('--stage-compiler',action='store_true',help='Only reusable authored C++ graph frontend/shaderc CLI;requires compiler-only')
    parser.add_argument('--compiler-optimization',choices=('0','1'),default='1',help='Cold compiler-only debug build may use0; not a runtime performance claim')
    parser.add_argument('--resume-stage-jni',action='store_true',help='Reuse completed same-source CLI after interrupted JNI compilation;compiler-only stage target only')
    args=parser.parse_args()
    if args.stage_compiler and (not args.compiler_only or args.path_resource_cli):parser.error('stage compiler is an isolated compiler-only target')
    if args.resume_stage_jni and not args.stage_compiler:parser.error('JNI resume requires isolated stage compiler')
    if not args.compiler_only and args.compiler_optimization!='1':parser.error('optimization override is compiler-only')
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    source=ROOT/'apps/engine/src/main/cpp/vfx'
    compiler=Path('/data/data/com.termux/files/usr/bin/clang++')
    include=Path('/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk/include')
    math=ROOT/'_work/filament_v1714_patchcheck/libs/math/include'
    rapid=ROOT/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'
    notice=source/'third_party/RAPIDJSON_NOTICE.txt'
    inputs=[*sorted(source.glob('*.h')),Path(__file__)]
    if not args.compiler_only:inputs += [source/'SolumVfxMeshFacingJni.cpp',source/'SolumVfxSurfaceFramesTest.cpp']
    inputs+=sorted(rapid.rglob('*.h'))
    inputs.append(notice)
    compiler_source=ROOT/'tools/native/SolumVfxConstructionCompiler.cpp'
    if args.stage_compiler:
        compiler_source=ROOT/'tools/native/SolumVfxStageCompiler.cpp'
        installed=Path('/data/data/com.termux/files/usr')
        inputs=[source/'SolumVfxStageSource.h',source/'SolumVfxStageStochastic.h',source/'SolumVfxResourceData.h',source/'SolumVfxStageShaderCompiler.h',source/'SolumVfxStageCompilerJni.cpp',
            Path(__file__),notice,*sorted(rapid.rglob('*.h')),
            installed/'include/shaderc/shaderc.h',installed/'lib/libshaderc_shared.so',installed/'lib/libglslang.so']
    inputs.append(compiler_source)
    path_source=ROOT/'tools/native/SolumVfxPathResource.cpp'
    if args.path_resource_cli:inputs.append(path_source)
    identity={str(p):sha(p) for p in inputs}
    retained=None
    if args.resume_stage_jni:
        previous=output/'build_receipt.json';raw=previous.read_bytes();retained=json.loads(raw)
        if retained['status']not in('BUILDING','FAIL')or len(retained['commands'])!=2:
            raise RuntimeError('STAGE_JNI_RESUME_REQUIRES_INTERRUPTED_SECOND_COMMAND')
        if any(identity.get(p)!=h for p,h in retained['inputs_sha256'].items()if p!=str(Path(__file__))):
            raise RuntimeError('STAGE_JNI_RESUME_SOURCE_DRIFT')
        binary=output/'solum-vfx-stage-compiler'
        if retained['commands'][0][-1]!=str(binary)or not binary.is_file():raise RuntimeError('STAGE_JNI_RESUME_CLI_NOT_PROVEN')
        archive=output/('interrupted_'+hashlib.sha256(raw).hexdigest()+'.json')
        if not archive.exists():archive.write_bytes(raw)
        retained=dict(path=str(archive),sha256=sha(archive),completed_cli_sha256=sha(binary),
            evidence='First subprocess returned0 before entry into second JNI command;all compiled source hashes unchanged. Failed JNI output is not reused.')
    receipt=dict(status='BUILDING',cpp_owner=True,second_renderer=False,apk=False,filament_build=False,
                 inputs_sha256=identity,commands=[],runtime_visual_proof='NOT_RUN')
    if retained:receipt['resumed_cli']=retained
    def save():(output/'build_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def run(command):
        receipt['commands'].append(list(map(str,command)));save()
        p=subprocess.run(list(map(str,command)),capture_output=True,text=True,timeout=90)
        with (output/'build.log').open('a') as log:log.write(p.stdout+p.stderr)
        if p.returncode:raise RuntimeError('CPP_BUILD_OR_TEST_NONZERO_SEE_LOG')
    save()
    try:
        shutil.copyfile(notice,output/'RAPIDJSON_NOTICE.txt')
        flags=['-std=c++17','-O'+args.compiler_optimization,'-g0','-Wall','-Wextra',f'-I{math}',f'-I{source}',f'-I{rapid}']
        if not args.compiler_only:
            run([compiler,*flags,source/'SolumVfxSurfaceFramesTest.cpp','-o',output/'surface_test'])
            run([output/'surface_test'])
        compiler_binary=output/('solum-vfx-stage-compiler'if args.stage_compiler else'solum-vfx-construction-compiler')
        if not args.resume_stage_jni:
            run([compiler,*flags,compiler_source,*(['-lshaderc_shared']if args.stage_compiler else[]),'-o',compiler_binary])
        if args.stage_compiler:
            run([compiler,*flags,'-fPIC','-shared',f'-I{include}',f'-I{include}/linux',
                source/'SolumVfxStageCompilerJni.cpp','-lshaderc_shared','-o',output/'libsolum-vfx-stage-compiler.so'])
        if args.path_resource_cli:run([compiler,*flags,path_source,'-o',output/'solum-vfx-path-resource'])
        if not args.compiler_only:
            run([compiler,*flags,'-fPIC','-shared',f'-I{include}',f'-I{include}/linux',
                 source/'SolumVfxMeshFacingJni.cpp','-o',output/'libsolum-vfx-facing.so'])
        if any(sha(Path(p))!=digest for p,digest in identity.items()):raise RuntimeError('CPP_INPUT_CHANGED')
        receipt.update(status='CPP_STAGE_SOURCE_COMPILER_BUILD_PASS' if args.stage_compiler else'CPP_SOURCE_COMPILER_BUILD_PASS' if args.compiler_only else 'CPP_KERNEL_AND_JNI_BUILD_PASS',
            library_sha256=None if args.compiler_only else sha(output/'libsolum-vfx-facing.so'),
            test_sha256=None if args.compiler_only else sha(output/'surface_test'),
            semantic_compiler_sha256=None if args.stage_compiler else sha(compiler_binary),
            stage_compiler_sha256=sha(compiler_binary)if args.stage_compiler else None,
            path_resource_cli_sha256=sha(output/'solum-vfx-path-resource') if args.path_resource_cli else None,
            compiler_version=subprocess.check_output([str(compiler),'--version'],text=True).splitlines()[0])
        save();print(json.dumps({k:receipt[k] for k in ('status','library_sha256','runtime_visual_proof')}))
    except Exception as error:
        receipt.update(status='FAIL',OWNER='VFX_CPP_SURFACE_BUILD',REASON_CODE=str(error),
            EXPECTED='source_compiler_only' if args.compiler_only else 'C++test_and_existingJNI_build',
            ACTUAL='not_verified',ACTION_TAKEN='preserve_log_no_install')
        save();raise
if __name__=='__main__':main()
