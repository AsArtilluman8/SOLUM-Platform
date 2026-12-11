#!/usr/bin/env python3
"""Load exact EditorShell/shared QML with real C++ owners; not Android proof."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import argparse

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/'tools/ui_qt_probe'
parser=argparse.ArgumentParser()
parser.add_argument('--loading-only',action='store_true',help='Native foundation plus focused loading, navigation and Orrery controls')
args=parser.parse_args()
CACHE=ROOT/'_work/ui_editor_shell'
CACHE.mkdir(parents=True,exist_ok=True)
OUT=ROOT/('_work/ui_editor_shell_loading' if args.loading_only else '_work/ui_editor_shell')
OUT.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,PKG_CONFIG_LIBDIR='/data/data/com.termux/files/usr/lib/pkgconfig',
         QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic')
inputs=list(UI.glob('*.qml'))+[UI/'android/EditorShell.qml',UI/'UiPreferences.h',UI/'UiFileBrowser.h',UI/'UiGameplayDocument.h',UI/'UiEditorSession.h',UI/'UiGameplayWorkspace.h',
    UI/'tests/editor_shell.cpp',Path(__file__).resolve()]
inputs+=list((ROOT/'apps/engine/src/main/cpp/creator').glob('*.h'))
inputs += [UI/'UiProjectStore.h', UI/'UiProjectSession.h', UI/'tests/prepared_project.h', UI/'tests/project_session.h']
inputs+=list((UI/'assets/fonts').glob('*'))
inputs+=list((UI/'assets/icons').rglob('*.svg'))+[UI/'assets/icons/LICENSE.txt']
inputs+=list((UI/'assets/brand').glob('*.png'))+list((UI/'assets/brand').glob('*.jpg'))
inputs+=list((UI/'previews').glob('*.qml'))+list((UI/'previews/assets').glob('*.svg'))
def hashes():return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
before=hashes()
(OUT/'receipt.json').write_text(json.dumps(dict(owner='QT_EDITOR_SHELL',status='RUNNING_NOT_ACCEPTED',
    source_sha256=before,android_runtime='UNAVAILABLE',apk_build=False),indent=2)+'\n')
flags=shlex.split(subprocess.check_output(['pkg-config','--cflags','--libs','Qt6Quick','Qt6Qml'],env=env,text=True))
compiler=subprocess.check_output(['clang++','--version'],env=env,text=True)
rapidjson=Path(os.environ.get('SOLUM_RAPIDJSON_INCLUDE',
    ROOT/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'))
if not (rapidjson/'rapidjson/document.h').is_file():
    raise SystemExit('Set SOLUM_RAPIDJSON_INCLUDE to the directory containing rapidjson/document.h')
resources=list((UI/'assets/fonts').glob('*'))+list((UI/'assets/icons/original').glob('*.svg'))+[UI/'assets/icons/LICENSE.txt']+list((UI/'assets/brand').glob('*.png'))+list((UI/'assets/brand').glob('*.jpg'))+list((UI/'previews/assets').glob('*.svg'))
cpp_key=hashlib.sha256(json.dumps(dict(inputs={k:v for k,v in before.items() if k.endswith(('.h','.cpp'))},
    resources={str(p.relative_to(ROOT)):before[str(p.relative_to(ROOT))] for p in resources},
    generator=before[str(Path(__file__).resolve().relative_to(ROOT))],flags=flags,compiler=compiler,
    rapidjson=str(rapidjson.resolve())),sort_keys=True).encode()).hexdigest()
binary=CACHE/'shell';cache=CACHE/'shell_compile_key.txt'
with tempfile.TemporaryDirectory(prefix='solum-editor-shell-') as folder:
    temp=Path(folder)
    for qml in UI.glob('*.qml'):(temp/qml.name).symlink_to(qml)
    (temp/'EditorShell.qml').symlink_to(UI/'android/EditorShell.qml')
    (temp/'assets').symlink_to(UI/'assets',target_is_directory=True)
    (temp/'previews').symlink_to(UI/'previews',target_is_directory=True)
    if not binary.is_file() or not cache.is_file() or cache.read_text()!=cpp_key:
        # Identical resource prefix/aliases to the Android module. Exercise the real
        # font, license getter and original-SVG tint path, not a filesystem fallback.
        rcc=ET.Element('RCC');group=ET.SubElement(rcc,'qresource',prefix='/qt/qml/Solum/EditorProbe')
        for resource in resources:ET.SubElement(group,'file',alias=str(resource.relative_to(UI))).text=str(resource)
        ET.ElementTree(rcc).write(temp/'ui_assets.qrc',encoding='utf-8')
        subprocess.run(['/data/data/com.termux/files/usr/lib/qt6/rcc','-name','solum_ui_test_assets',
            str(temp/'ui_assets.qrc'),'-o',str(temp/'assets_rc.cpp')],env=env,check=True,timeout=15)
        moc=[]
        for header in ['UiPreferences','UiFileBrowser','UiGameplayDocument','UiEditorSession','UiGameplayWorkspace','UiProjectSession']:
            output=temp/(header+'_moc.cpp');moc.append(str(output))
            subprocess.run(['/data/data/com.termux/files/usr/lib/qt6/moc',str(UI/(header+'.h')),
                            '-o',str(output)],env=env,check=True,timeout=15)
        # Five MOC files include the same header-only core. Compile them as one
        # bounded translation unit instead of parsing it six times per iteration.
        unity=temp/'editor_shell_unity.cpp'
        unity.write_text('\n'.join('#include '+json.dumps(path) for path in
            [str(UI/'tests/editor_shell.cpp'),*moc])+'\n')
        compile=subprocess.run(['clang++','-std=c++17','-O0','-fPIC','-I'+str(UI),
            '-isystem',str(rapidjson),
            str(unity),str(temp/'assets_rc.cpp'),'-o',str(temp/'shell'),*flags],env=env,capture_output=True,text=True,timeout=150)
        (OUT/'compile.txt').write_text(compile.stdout+compile.stderr)
        if compile.returncode:raise RuntimeError('EDITOR_SHELL_COMPILE_SEE_LOG')
        os.replace(temp/'shell',binary);cache.write_text(cpp_key)
    try:
        run=subprocess.run([str(binary),str(temp/'EditorShell.qml'),str(OUT)]+(['--loading-only'] if args.loading_only else []),env=env,capture_output=True,text=True,timeout=60 if args.loading_only else 150)
    except subprocess.TimeoutExpired as error:
        def decoded(value):return value.decode(errors='replace') if isinstance(value,bytes) else value or ''
        (OUT/'trace.txt').write_text((decoded(error.stdout)+decoded(error.stderr))[-30000:])
        (OUT/'receipt.json').write_text(json.dumps(dict(owner='QT_EDITOR_SHELL',status='FAIL',
            reason='HOST_TEST_TIMEOUT',source_sha256=before,android_runtime='UNAVAILABLE',apk_build=False),indent=2)+'\n')
        raise
trace=run.stdout+run.stderr
(OUT/'trace.txt').write_text(trace[-30000:])
count=re.search(r'EDITOR_SHELL_CHECKS=(\d+) PASS',trace)
bad=['ReferenceError','TypeError','Unable to assign','is not a type','is not defined',
     'Binding loop','Cannot assign','No such file','SHELL_FAIL=',
     'Detected recursive rearrange','is a read-only property','Error decoding']
passed=run.returncode==0 and bool(count) and before==hashes() and not any(s in trace for s in bad)
receipt=dict(owner='QT_EDITOR_SHELL',status='PASS' if passed else 'FAIL',checks=int(count[1]) if count else 0,
    scope='NATIVE_FOUNDATION_LOADING_NAVIGATION_AND_ORRERY' if args.loading_only else 'FULL_EDITOR_REGRESSION',
    source_sha256=before,source_unchanged=before==hashes(),exit_code=run.returncode,
    evidence='ACTUAL_QML_WITH_CPP_SINGLETONS',scene_transport='AUTHORED_HOST_FIXTURE_NOT_ANDROID',
    android_runtime='UNAVAILABLE',apk_build=False)
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({k:receipt[k] for k in ['status','checks','exit_code']}))
if not passed:raise RuntimeError('EDITOR_SHELL_FAILED_SEE_TRACE')
