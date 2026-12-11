#!/usr/bin/env python3
"""Stage only the tested tiny native artifacts; preserve previous binaries/provenance."""
from pathlib import Path
import json,hashlib,shutil
ROOT=Path(__file__).resolve().parents[2];BASE=ROOT/'_work/matter_buoyancy_20261107'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    build=json.loads((BASE/'build_receipt.json').read_text());device=json.loads((BASE/'device_receipt.json').read_text());lab=json.loads((BASE/'lab_receipt.json').read_text())
    if any(r['stage']!='PASS' for r in (build,device,lab)):raise RuntimeError('NATIVE_OR_LAB_PROOF_MISSING')
    for path,digest in {**build['source_sha256'],**lab['source_sha256']}.items():
        if sha(ROOT/path)!=digest:raise RuntimeError('PROOF_SOURCE_CHANGED:'+path)
    for name,digest in build['libraries'].items():
        if sha(BASE/name)!=digest or device['libraries'][name]!=digest:raise RuntimeError('LIBRARY_PROOF_MISMATCH')
    material='env/p63/solum_physics_water_v1.filamat'
    import zipfile
    with zipfile.ZipFile(BASE/'water_assets.zip') as z:
        if hashlib.sha256(z.read('assets/'+material)).hexdigest()!=sha(ROOT/'apps/engine/src/main/assets'/material):
            raise RuntimeError('WATER_MATERIAL_CHANGED')
    p2=ROOT/'_work/jolt_p2_artifacts';before=BASE/'before';records={}
    for source,target in ((BASE/'libsolum_matter.so',ROOT/'apps/engine/src/main/jniLibs/arm64-v8a/libsolum_matter.so'),
        (BASE/'libsolum_jolt_physics.so',p2/'libsolum_jolt_physics.so'),
        (BASE/'libsolum_jolt_physics.so',p2/'packaging/arm64-v8a/libsolum_jolt_physics.so')):
        backup=before/('packaging_'+target.name if 'packaging' in target.parts else target.name)
        if target.exists() and not backup.exists():shutil.copyfile(target,backup)
        shutil.copyfile(source,target);records[str(target.relative_to(ROOT))]=sha(target)
    for name in ('provenance.sha256','provenance.txt'):
        if (p2/name).exists() and not(before/name).exists():shutil.copyfile(p2/name,before/name)
    paths=[p2/'libsolum_jolt_physics.so',ROOT/'tools/physics_p2/solum_jolt_physics_jni.cpp',ROOT/'tools/physics_p2/CMakeLists.txt',
        ROOT/'_work/jolt_p1_source/LICENSE',ROOT/'apps/engine/src/main/cpp/matter/SolumMatterFluid.h']
    (p2/'provenance.sha256').write_text(''.join(sha(p)+'  '+str(p)+'\n' for p in paths))
    (BASE/'stage_receipt.json').write_text(json.dumps({'stage':'PASS','OWNER':'BUOYANCY_NATIVE_STAGE','staged':records,'previous_artifacts_preserved':True},indent=2)+'\n')
    print('BUOYANCY_NATIVE_STAGE_PASS')
if __name__=='__main__':main()
