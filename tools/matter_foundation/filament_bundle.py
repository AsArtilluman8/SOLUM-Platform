#!/usr/bin/env python3
"""Isolate existing fork caches, refresh changed closure and package a matched production bundle.

No active JNI/cache overwrite. Existing renderer implementation/resources are reused;
diagnostic panic/compute probes and optional author tone-mapping bridges are not admitted.
"""
from pathlib import Path
import argparse, hashlib, json, os, shlex, shutil, subprocess, sys

ROOT=Path(__file__).resolve().parents[2]
FORK=ROOT/'_work/filament_v1714_patchcheck'
BASE=ROOT/'_work/vfx_compute_native_v1'
OUT=ROOT/'_work/matter_foundation_20261106/filament_bundle'
VERSION='1.71.4-ci-source-runtime-matter-v1'
OLD='1.71.4-ci-perf-r30f-tessera-working-copy-v1'
MAVEN=ROOT/'third_party/filament-solum/maven/com/solum/filament'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
HASHES={}
def digest(p):
    p=Path(p)
    if str(p) not in HASHES:HASHES[str(p)]=sha(p) if p.is_file() else None
    return HASHES[str(p)]
def run(command,**kw):return subprocess.run(list(map(str,command)),check=True,timeout=kw.pop('timeout',180),**kw)

def audit_cache(area,renderer=False):
    manifest=json.loads((area/'manifest.json').read_text())
    current=subprocess.check_output(['clang++','--version'],text=True).splitlines()[0]
    objects=[]
    for source in manifest['source_identity']:
        name=Path(source).name+'.o' if not renderer else source.split('/filament/',1)[1].replace('/','__')+'.o'
        obj=area/name;stamp=obj.with_suffix('.json') if renderer else area/(name+'.json')
        saved=json.loads(stamp.read_text()) if stamp.is_file() else {}
        deps=saved.get('dependencies',{})
        ready=(digest(obj)==saved.get('object_sha256') and saved.get('flags')==manifest['flags']
            and saved.get('compiler_version')==current and bool(deps)
            and all(digest(p)==h for p,h in deps.items()))
        objects.append(dict(name=name,reusable=ready))
    return objects

def clone_cache(source,target):
    target.mkdir(parents=True,exist_ok=True)
    for pattern in ('*.o','*.json','*.d'):
        for p in source.glob(pattern):
            dest=target/p.name
            if not dest.exists():shutil.copy2(p,dest)

def build_native():
    sys.path.insert(0,str(ROOT/'tools/device_reality_lab'))
    import build_vfx_compute_candidate as backend
    import build_vfx_renderer_candidate as renderer
    clone_cache(BASE,OUT/'backend_cache');clone_cache(BASE/'renderer_candidate',OUT/'renderer_cache')
    backend.OUT=OUT/'backend_cache';renderer.OUT=OUT/'renderer_cache'
    saved_argv=sys.argv;sys.argv=[saved_argv[0]]
    try:
        if backend.main()!=0:raise RuntimeError('BACKEND_REFRESH_FAILED')
        if renderer.main()!=0:raise RuntimeError('RENDERER_REFRESH_FAILED')
    finally:sys.argv=saved_argv
    original=json.loads((BASE/'renderer_candidate/manifest.json').read_text())
    command=original['link_command']
    native=OUT/'native';native.mkdir(exist_ok=True)
    # No probe object in production. Keep original utils/Panic implementation.
    command=[a for a in command if not a.endswith('/diagnostic_panic.o')]
    replacements={str(BASE/'libbackend.a'):str(backend.OUT/'libbackend.a'),
        str(BASE/'renderer_candidate/libfilament.a'):str(renderer.OUT/'libfilament.a')}
    command=[replacements.get(a,a) for a in command]
    for name in ('View','MaterialInstance'):
        src=FORK/('android/filament-android/src/main/cpp/'+name+'.cpp')
        old=BASE/'renderer_candidate'/('jni_'+name+'.o');new=native/old.name
        # Existing JNI compile recipes carry the accepted Android/common ABI flags.
        build=FORK/'out/cmake-filament-jni-arm64-v5'
        lines=subprocess.check_output(['ninja','-C',str(build),'-t','commands','libfilament-jni.so'],text=True).splitlines()
        rows=[line for line in lines if ' -c ' in line and line.endswith('/src/main/cpp/'+name+'.cpp')]
        if len(rows)!=1:raise RuntimeError('JNI_RECIPE_AMBIGUOUS_'+name)
        compile=shlex.split(rows[0]);compile[compile.index('-o')+1]=str(new)
        for flag in ('-MF','-MT'):
            if flag in compile:compile[compile.index(flag)+1]=str(new)+('.d' if flag=='-MF' else '')
        compile.insert(1,'-I'+str(FORK/'filament/include'))
        run(compile,cwd=build)
        if command.count(str(old))!=1:raise RuntimeError('JNI_INPUT_NOT_UNIQUE_'+name)
        command[command.index(str(old))]=str(new)
    # Preserve public exports required by existing utils/gltfio companions, no color profile bridge.
    exports=BASE/'renderer_candidate/source_view_meadow_profile/scene-companion-exports.map'
    command=[('-Wl,--version-script='+str(exports)) if a.startswith('-Wl,--version-script=') else a for a in command]
    bridge=json.loads((BASE/'renderer_candidate/source_view_meadow_profile/manifest.json').read_text())
    command[1:1]=['-Wl,--undefined='+s for s in bridge['scene_exports']]
    output=native/'libfilament-jni.so';command[command.index('-o')+1]=str(output)
    command=[('--dependency-file='+str(native/'link.d')) if a.startswith('--dependency-file=')
        else ('-Wl,--dependency-file='+str(native/'link.d')) if a.startswith('-Wl,--dependency-file=') else a for a in command]
    run(command,cwd=FORK/'out/cmake-filament-jni-arm64-v5')
    return output

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--build',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    baseline={str(p):sha(p) for p in (BASE/'libbackend.a',BASE/'renderer_candidate/libfilament.a',BASE/'renderer_candidate/libfilament-jni.so')}
    audit={name:audit_cache(path,renderer) for name,path,renderer in (
        ('backend',BASE,False),('renderer',BASE/'renderer_candidate',True))}
    report={'owner':'FILAMENT_MATCHED_BUNDLE','stage':'AUDITED',
        'audit':{name:{'total':len(rows),'reuse':sum(r['reusable'] for r in rows),
            'refresh':[r['name'] for r in rows if not r['reusable']]} for name,rows in audit.items()},
        'baseline_sha256':baseline,'new_version':VERSION,'old_version':OLD,
        'diagnostic_objects_admitted':False,'default_color_profile_changed':False}
    (OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['audit']),flush=True)
    if not args.build:return
    try:
        native=build_native()
        if any(sha(p)!=h for p,h in baseline.items()):raise RuntimeError('SHARED_BASELINE_MUTATED')
        report.update(stage='NATIVE_LINK_PASS',native_sha256=sha(native),native=str(native))
    except Exception as error:
        report.update(stage='FAILED',reason=str(error));raise
    finally:(OUT/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
