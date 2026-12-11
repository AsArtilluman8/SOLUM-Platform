#!/usr/bin/env python3
"""One small serial native build. Does not rebuild Jolt, Filament or an APK."""
from pathlib import Path
import subprocess
import hashlib
import json
import os

root=Path(__file__).resolve().parents[2]
out=root/'_work/matter_foundation_20261106/cpp'
out.mkdir(parents=True,exist_ok=True)
core=root/'apps/engine/src/main/cpp/matter/SolumMatterCore.h'
jni=core.with_name('SolumMatterJni.cpp')
test=root/'tools/matter_foundation/NativeCoreCheck.cpp'
receipt={'owner':'MATTER_CPP_BUILD','stage':'STARTED','source_sha256':{
    str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (core,jni,test)}}
try:
    flags=['clang++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-fno-fast-math']
    subprocess.run(flags+[str(test),'-o',str(out/'core_check')],check=True,timeout=90)
    run=subprocess.run([str(out/'core_check')],check=True,capture_output=True,text=True,timeout=10)
    (out/'core_check.log').write_text(run.stdout);print(run.stdout,end='')
    library=out/'libsolum_matter.so'
    subprocess.run(flags+['-shared','-fPIC','-Wl,--no-undefined',
        '-I/data/data/com.termux/files/usr/include',str(jni),'-o',str(library)],check=True,timeout=90)
    receipt.update(stage='PASS',library_sha256=hashlib.sha256(library.read_bytes()).hexdigest())
except Exception as error:
    receipt.update(stage='FAILED',reason=type(error).__name__)
    raise
finally:
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
