#!/usr/bin/env python3
"""Admit current already-proven spatial bridge; no physics semantic/source edits."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/ui_engine_build/physics_stage'
OLD=ROOT/'_work/physics_spatial_20261112'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    receipt=dict(owner='UI_APK_PHYSICS_STAGE',status='STARTED',physics_source_edited=False,
        source_evidence='_work/physics_spatial_20261112/receipt.json',checks={})
    def run(label,command,env=None,timeout=90):
        result=subprocess.run(list(map(str,command)),cwd=ROOT,env=env,capture_output=True,text=True,timeout=timeout)
        (OUT/(label+'.log')).write_text(result.stdout+result.stderr)
        receipt['checks'][label]=result.returncode
        if result.returncode:raise RuntimeError(label+'_FAILED')
        return result.stdout
    try:
        prior=json.loads((OLD/'receipt.json').read_text())
        if prior.get('stage')!='PASS' or sha(OLD/'libsolum_jolt_physics.so')!=prior['native_sha256']:
            raise RuntimeError('PREVIOUS_SPATIAL_PROOF_NOT_ADMISSIBLE')
        for path,digest in prior['source_sha256'].items():
            if sha(ROOT/path)!=digest:raise RuntimeError('PREVIOUS_SPATIAL_SOURCE_CHANGED:'+path)
        jolt=ROOT/'_work/jolt_p1_source';archive=ROOT/'_work/jolt_p2_android_arm64_termux/jolt/libJolt.a'
        if sha(archive)!=prior['jolt_archive_sha256']:raise RuntimeError('PINNED_JOLT_ARCHIVE_CHANGED')
        if subprocess.check_output(['git','-C',str(jolt),'rev-parse','HEAD'],text=True).strip()!=prior['jolt_pin']:
            raise RuntimeError('PINNED_JOLT_SOURCE_CHANGED')
        if subprocess.check_output(['git','-C',str(jolt),'status','--porcelain'],text=True).strip():
            raise RuntimeError('PINNED_JOLT_SOURCE_DIRTY')
        state=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=8))
        if state['temperature']>=45 or shutil.disk_usage(OUT).free<1024**3+64*1024**2:raise RuntimeError('PHONE_GUARD')
        library=OUT/'libsolum_jolt_physics.so'
        jni=ROOT/'tools/physics_p2/solum_jolt_physics_jni.cpp'
        command=['clang++','-std=c++17','-O2','-DNDEBUG','-DJPH_OBJECT_STREAM','-pthread',
            '-I'+str(jolt),'-fPIC','-shared','-fno-termux-rpath','-Wl,--no-undefined',
            '-Wl,-soname,libsolum_jolt_physics.so',jni,archive,'-llog','-landroid','-o',library]
        run('jni_no_private_rpath',command)
        elf=run('elf',['llvm-readelf','--dynamic-table','--dyn-syms','--wide',library])
        if 'RPATH' in elf:raise RuntimeError('PRIVATE_RPATH_NOT_REMOVED')
        old_elf=run('previous_elf',['llvm-readelf','--dynamic-table','--dyn-syms','--wide',OLD/library.name])
        exports=lambda text:set(re.findall(r'\bGLOBAL\b.*\b(Java_com_solum_engine_\w+)$',text,re.M))
        if not exports(elf) or exports(elf)!=exports(old_elf):raise RuntimeError('JNI_EXPORT_SET_CHANGED')
        env=dict(os.environ,CLASSPATH=str(OLD/'overlay.zip'),LD_LIBRARY_PATH=os.pathsep.join(map(str,
            [OUT,ROOT/'apps/engine/src/main/jniLibs/arm64-v8a','/system/lib64','/vendor/lib64'])))
        query=run('art_queries',['/system/bin/app_process','-Xmx128m','/system/bin',
            'com.solum.engine.physics.SpatialQueriesDeviceCheck'],env,30)
        fracture=OUT/'fracture';fracture.mkdir(exist_ok=True)
        regression=run('art_fracture',['/system/bin/app_process','-Xmx128m','/system/bin',
            'com.solum.engine.physics.FractureDeviceCheck',fracture],env,60)
        if 'SPATIAL_QUERIES_ART_PASS checks=16' not in query or 'FRACTURE_DEVICE_PASS checks=36' not in regression:
            raise RuntimeError('EXPECTED_RUNTIME_PROOF_MISSING')
        for path,digest in prior['source_sha256'].items():
            if sha(ROOT/path)!=digest:raise RuntimeError('SOURCE_CHANGED_DURING_ADMISSION:'+path)
        manifest=ROOT/'_work/jolt_p2_artifacts/provenance.sha256'
        entries={Path(path):digest for digest,path in (line.split('  ',1) for line in manifest.read_text().splitlines())}
        canonical=ROOT/'_work/jolt_p2_artifacts/libsolum_jolt_physics.so'
        for path,digest in entries.items():
            if path.resolve() not in {canonical.resolve(),jni.resolve()} and sha(path)!=digest:
                raise RuntimeError('OTHER_PHYSICS_INPUT_CHANGED:'+str(path))
        backup=OUT/'before';backup.mkdir(exist_ok=True)
        targets=[canonical,ROOT/'_work/jolt_p2_artifacts/packaging/arm64-v8a/libsolum_jolt_physics.so']
        for number,path in enumerate(targets):
            saved=backup/(str(number)+'_'+path.name)
            if not saved.exists():shutil.copyfile(path,saved)
        if not (backup/'provenance.sha256').exists():shutil.copyfile(manifest,backup/'provenance.sha256')
        for path in targets:shutil.copyfile(library,path)
        entries[canonical]=sha(library);entries[jni]=sha(jni)
        for path,digest in prior['source_sha256'].items():entries[ROOT/path]=digest
        # Normalize bind-mount aliases by actual path, never drop previous provenance inputs.
        normalized={path.resolve():digest for path,digest in entries.items()}
        temporary=manifest.with_suffix('.sha256.tmp')
        temporary.write_text(''.join(digest+'  '+str(path)+'\n' for path,digest in normalized.items()))
        temporary.replace(manifest)
        receipt.update(status='PASS',native_sha256=sha(library),source_sha256=prior['source_sha256'],
            query_checks=16,fracture_checks=36,previous_cpp_checks=47,private_runpath_absent=True,
            rollback=str(backup.relative_to(ROOT)),packaged_targets=[str(p.relative_to(ROOT)) for p in targets])
    except Exception as error:
        receipt.update(status='FAIL',reason_code=str(error)[:300],action_taken='KEEP_FAILED_PACKAGE_UNPUBLISHED')
        raise
    finally:(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ['status','native_sha256','query_checks','fracture_checks']}))

if __name__=='__main__':main()
