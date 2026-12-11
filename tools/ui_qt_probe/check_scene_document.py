#!/usr/bin/env python3
"""Native scene codec and bounded blockout proof, not renderer/UI/MCP acceptance."""
import hashlib,json,os,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'_work/level_design_20261121/native_scene';OUT.mkdir(parents=True,exist_ok=True)
sources=[ROOT/'apps/engine/src/main/cpp/creator/SolumSceneDocument.h',
         ROOT/'apps/engine/src/main/cpp/creator/SolumCreatorContract.h',
         Path(__file__).with_name('tests')/'scene_document.cpp',
         ROOT/'apps/engine/src/main/cpp/creator/SolumBlockoutPrism.h',Path(__file__).resolve()]
def hashes():return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
before=hashes()
build=subprocess.run(['clang++','-std=c++17','-O0','-isystem',
    str(ROOT/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'),
    str(sources[2]),'-o',str(OUT/'codec')],capture_output=True,text=True,timeout=60)
(OUT/'compile.txt').write_text(build.stdout+build.stderr)
if build.returncode:raise RuntimeError('NATIVE_SCENE_COMPILE_FAILED')
run=subprocess.run([str(OUT/'codec')],capture_output=True,text=True,timeout=10)
(OUT/'trace.txt').write_text(run.stdout+run.stderr)
match=re.search(r'SCENE_DOCUMENT_CHECKS=(\d+) PASS',run.stdout)
fixture=re.search(r'^BLOCKOUT_ARCH_JSON=(\{.+\})$',run.stdout,re.MULTILINE)
status=bool(run.returncode==0 and match and fixture and before==hashes())
fixture_sha=None
if status:
    candidate=fixture[1].encode('utf-8')
    if json.loads(candidate)['version']!=3:raise RuntimeError('BLOCKOUT_FIXTURE_VERSION')
    (OUT/'arch_v3.json').write_bytes(candidate)
    fixture_sha=hashlib.sha256(candidate).hexdigest()
receipt=dict(owner='NATIVE_SCENE_DOCUMENT',status='PASS' if status else 'FAIL',
    checks=int(match[1]) if match else 0,source_sha256=before,source_unchanged=before==hashes(),
    profiles=['empty/v1','meadow/v2','blockout/v3'],renderer='NOT_EXECUTED',
    generic_entity_crud='NOT_IMPLEMENTED',mcp='NOT_BOUND',apk_build=False,arch_fixture_sha256=fixture_sha)
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({k:receipt[k] for k in ['owner','status','checks']}))
raise SystemExit(0 if receipt['status']=='PASS' else 1)
