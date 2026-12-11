#!/usr/bin/env python3
"""Bounded source/ABI preflight against actual installed Android kit; no APK/.so build."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import argparse

parser=argparse.ArgumentParser()
parser.add_argument('--presentation-only',action='store_true',help='Android/Qt Java API and startup assets only, NOT native freshness or runtime proof')
options=parser.parse_args()

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'tools/ui_qt_probe/android'
KIT = ROOT / '_work/toolchains/qt_android_6.11.1/kit'
SDK = Path('/data/data/com.termux/files/home/android-sdk')
# Headers/arm64 stubs are host-independent. Do not execute the bundled x86 compiler.
NDK_SYSROOT = SDK / 'ndk/25.1.8937393/toolchains/llvm/prebuilt/linux-x86_64/sysroot'
STL = ROOT / 'apps/engine/src/main/jniLibs/arm64-v8a/libc++_shared.so'
HOST_TOOLS = KIT.parent / 'host_tools'
OUT = ROOT / ('_work/ui_android_presentation_preflight' if options.presentation_only else '_work/ui_android_host_preflight')
INTERFACE = ROOT / 'apps/engine/src/main/java/com/solum/engine/editor/SolumEditorOverlay.java'
FILES = [p for p in SOURCE.iterdir() if p.is_file()] + [Path(__file__).resolve(),INTERFACE]
FILES += list(SOURCE.parent.glob('*.qml')) + [SOURCE.parent / 'UiPreferences.h', SOURCE.parent / 'UiFileBrowser.h', SOURCE.parent / 'UiGameplayDocument.h', SOURCE.parent / 'UiEditorSession.h', SOURCE.parent / 'UiGameplayWorkspace.h']
FILES += list((ROOT / 'apps/engine/src/main/cpp/creator').glob('*.h'))
FILES += sorted((SOURCE.parent / 'assets/icons').rglob('*.svg'))
FILES += sorted((SOURCE.parent / 'assets/fonts').glob('*'))
FILES += sorted((SOURCE.parent / 'assets/brand').glob('*.png'))
FILES += sorted((SOURCE.parent / 'assets/brand').glob('*.jpg'))
FILES += [ROOT / 'apps/engine/src/main/assets/solum/ui/loading-loop.mp4']
FILES += [SOURCE.parent/'UiProjectSession.h',SOURCE.parent/'UiProjectStore.h']
FILES += list((SOURCE.parent/'previews').glob('*.qml'))+list((SOURCE.parent/'previews/assets').glob('*.svg'))
STARTUP_RES=ROOT/'apps/engine/src/main/res'
FILES += [STARTUP_RES/'values/styles.xml',STARTUP_RES/'drawable/solum_boot_background.xml',
          STARTUP_RES/'drawable-nodpi/solum_boot_poster.png',STARTUP_RES/'drawable-nodpi/solum_boot_logo.png']


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            h.update(block)
    return h.hexdigest()


def run(command, timeout=30):
    return subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=timeout)


def dyn_symbols(path):
    result = run(['llvm-readelf', '--dyn-syms', '--wide', path])
    if result.returncode:
        raise RuntimeError('HOST_ELF_SYMBOLS_UNAVAILABLE')
    defined, undefined = set(), set()
    for line in result.stdout.splitlines():
        row = line.split()
        if len(row) >= 8 and row[0].endswith(':'):
            name = row[7].split('@')[0]
            if row[6] != 'UND':
                defined.add(name)
            elif row[4] != 'WEAK':
                undefined.add(name)
    return defined, undefined


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = {str(p.relative_to(ROOT)): sha(p) for p in FILES}
    checks = []

    def record(name, passed, **details):
        checks.append(dict(check=name, status='PASS' if passed else 'FAIL', **details))
        (OUT / 'receipt.json').write_text(json.dumps(dict(owner='QT_ANDROID_HOST_PREFLIGHT',
            status='STARTED_NOT_READY', checks=checks, apk_build=False), indent=2) + '\n')

    host_receipt = HOST_TOOLS / 'receipt.json'
    host_binary = HOST_TOOLS / 'androiddeployqt'
    helper_ready = False
    if host_receipt.is_file() and host_receipt.stat().st_size <= 65536 and host_binary.is_file():
        host_record = json.loads(host_receipt.read_text())
        helper_ready = host_record.get('status') == 'PASS_HOST_TOOL_ONLY' \
            and host_record.get('version') == '6.11.1' \
            and host_record.get('binary_sha256') == sha(host_binary)
        for entry in host_record.get('sources', []):
            path = HOST_TOOLS / entry['path']
            helper_ready = helper_ready and path.resolve().is_relative_to(HOST_TOOLS.resolve()) \
                and path.is_file() and sha(path) == entry['sha256']
    record('HOST_DEPLOYMENT_TOOL_INTEGRITY', helper_ready,
           note='Same-version upstream helper help-tested, not Android package/runtime proof')

    qt_jars = [KIT / 'jar/Qt6Android.jar', KIT / 'jar/Qt6AndroidQuick.jar']
    android_jar = SDK / 'platforms/android-34/android.jar'
    with tempfile.TemporaryDirectory(prefix='solum-qt-host-') as temporary:
        classes = Path(temporary)
        result = run(['javac', '--release', '17', '-proc:none', '-classpath',
            os.pathsep.join(map(str, [android_jar] + qt_jars)), '-d', classes,
            SOURCE / 'SolumQtEditorOverlay.java',INTERFACE])
        (OUT / 'javac.txt').write_text((result.stdout + result.stderr)[-20000:])
        record('REAL_ANDROID34_QT6111_JAVA_API_COMPILE', result.returncode == 0,
               note='API/type proof only; no Android View/native execution')

    style=ET.parse(STARTUP_RES/'values/styles.xml').getroot()
    background=any(item.attrib.get('name')=='android:windowBackground' and item.text=='@drawable/solum_boot_background'
        for item in style.iter('item'))
    background=background and ET.parse(STARTUP_RES/'drawable/solum_boot_background.xml').getroot().tag=='layer-list'
    record('STARTING_WINDOW_ACCEPTED_ASSETS',background
        and sha(STARTUP_RES/'drawable-nodpi/solum_boot_poster.png')==sha(SOURCE.parent/'assets/brand/project-alpine-concept.png')
        and sha(STARTUP_RES/'drawable-nodpi/solum_boot_logo.png')==sha(SOURCE.parent/'assets/brand/solum-lockup-teal.png'),
        note='Exact accepted assets, not Android first-frame/lifecycle evidence')
    if options.presentation_only:
        passed=all(row['status']=='PASS' for row in checks) and source=={str(p.relative_to(ROOT)):sha(p) for p in FILES}
        receipt=dict(owner='QT_ANDROID_PRESENTATION_PREFLIGHT',status='PASS_PRESENTATION_API_NOT_RUNTIME' if passed else 'FAIL',
            checks=checks,source_sha256=source,android_runtime='UNAVAILABLE',native_freshness='NOT_CHECKED',apk_build=False)
        (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(json.dumps(dict(status=receipt['status'],checks=len(checks))))
        if not passed:raise RuntimeError('PRESENTATION_PREFLIGHT_FAILED_SEE_LOG')
        return

    include = KIT / 'include'
    command = ['clang++', '-target', 'aarch64-linux-android28', '-std=c++17', '-fPIC',
        '-fsyntax-only', '--sysroot=' + str(NDK_SYSROOT), '-nostdinc++',
        '-isystem', str(NDK_SYSROOT / 'usr/include/c++/v1'),
        '-isystem', str(NDK_SYSROOT / 'usr/include/aarch64-linux-android'),
        '-isystem', str(ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'),
        '-I' + str(SOURCE.parent), '-I' + str(include), '-I' + str(include / 'QtCore'), '-I' + str(include / 'QtGui'),
        '-I' + str(include / 'QtQml'), '-I' + str(include / 'QtQuick'), '-I' + str(include / 'QtQuickControls2'),
        str(SOURCE / 'host_main.cpp')]
    result = run(command, timeout=45)
    (OUT / 'native_syntax.txt').write_text((result.stdout + result.stderr)[-20000:])
    record('ACTUAL_ANDROID_QT_HEADERS_MAIN_SYNTAX', result.returncode == 0,
           note='Existing adapted NDK25 headers/Termux compiler; no link/runtime claim', command=command)

    libraries = sorted((KIT / 'lib').glob('libQt6*_arm64-v8a.so'))
    if not 1 <= len(libraries) <= 128:
        raise RuntimeError('HOST_QT_LIBRARY_SET_BUDGET')
    exports, _ = dyn_symbols(STL)
    # __cxa_atexit/finalize are bionic libc symbols, not missing libc++ exports.
    libc = NDK_SYSROOT / 'usr/lib/aarch64-linux-android/28/libc.so'
    libc_exports, _ = dyn_symbols(libc)
    undefined = set()
    for library in libraries:
        undefined |= dyn_symbols(library)[1]
    mangled = sorted(n for n in undefined if n.startswith('_Z') or n.startswith('__cxa_')
                     or n.startswith('__gxx_'))
    demangled = subprocess.run(['llvm-cxxfilt'], input='\n'.join(mangled) + '\n',
                              text=True, capture_output=True, timeout=15)
    if demangled.returncode or len(demangled.stdout.splitlines()) != len(mangled):
        raise RuntimeError('HOST_DEMANGLER_PROTOCOL')
    prefixes = ('std::', 'typeinfo for std::', 'typeinfo name for std::', 'vtable for std::',
                'VTT for std::', 'non-virtual thunk to std::', 'virtual thunk to std::',
                'operator new', 'operator delete', '__cxa_', '__gxx_')
    needed = {name for name, label in zip(mangled, demangled.stdout.splitlines())
              if label.startswith(prefixes)}
    missing = sorted(needed - exports - libc_exports)
    record('PACKAGED_STL_QT_REQUIRED_SYMBOL_SUBSET', not missing,
           qt_libraries=len(libraries), symbols=len(needed), missing=missing[:128],
           stl_sha256=sha(STL), android_libc_stub_sha256=sha(libc),
           note='Strong dynamic C++ symbol subset only, NOT full ABI/loader/runtime compatibility')

    build = ROOT / '_work/ui_android_cmake_preflight/v3'
    binary = build / 'libsolum_editor_probe_arm64-v8a.so'
    # The editor now executes native document validation/preview too. Checking only
    # Qt libraries would miss additional libc++ requirements of that actual host.
    host_mangled=sorted(n for n in dyn_symbols(binary)[1]
        if n.startswith('_Z') or n.startswith('__cxa_') or n.startswith('__gxx_'))
    host_labels=subprocess.run(['llvm-cxxfilt'],input='\n'.join(host_mangled)+'\n',
        text=True,capture_output=True,timeout=15)
    if host_labels.returncode or len(host_labels.stdout.splitlines())!=len(host_mangled):
        raise RuntimeError('HOST_DOCUMENT_DEMANGLER_PROTOCOL')
    host_needed={name for name,label in zip(host_mangled,host_labels.stdout.splitlines()) if label.startswith(prefixes)}
    host_missing=sorted(host_needed-exports-libc_exports)
    record('PACKAGED_STL_NATIVE_DOCUMENT_SYMBOL_SUBSET',not host_missing,
        symbols=len(host_needed),missing=host_missing[:128],binary_sha256=sha(binary),
        note='Actual built gameplay document host C++ requirements; not Android execution proof')
    elf = run(['llvm-readelf', '--file-header', '--dynamic-table', '--dyn-syms', '--wide', binary])
    qrc = build / '.qt/rcc/solum_editor_probe_raw_qml_0.qrc'
    uri = 'qrc:/qt/qml/Solum/EditorProbe/EditorHostProbe.qml'
    shell_uri = 'qrc:/qt/qml/Solum/EditorProbe/EditorShell.qml'
    embedded = False
    shell_embedded = False
    if qrc.is_file():
        for resource in ET.parse(qrc).getroot().findall('qresource'):
            for item in resource.findall('file'):
                actual = 'qrc:' + resource.attrib['prefix'].rstrip('/') + '/' + item.attrib.get('alias', '')
                embedded |= actual == uri and Path(item.text).resolve() == (SOURCE / 'EditorHostProbe.qml').resolve()
                shell_embedded |= actual == shell_uri and Path(item.text).resolve() == (SOURCE / 'EditorShell.qml').resolve()
    icon_qrc = build / '.qt/rcc/solum_editor_icons.qrc'
    intended_icons = {p.resolve() for p in (SOURCE.parent / 'assets/icons').rglob('*.svg')}
    bundled_icons = set()
    if icon_qrc.is_file():
        bundled_icons = {Path(item.text).resolve() for item in ET.parse(icon_qrc).getroot().iter('file')}
    icons_complete = bool(intended_icons) and intended_icons == bundled_icons
    # Verify the actual resource declarations produced by THIS native recipe.
    bundled_qml={}
    if qrc.is_file():
        for resource in ET.parse(qrc).getroot().findall('qresource'):
            for item in resource.findall('file'):
                bundled_qml['qrc:'+resource.attrib['prefix'].rstrip('/')+'/'+item.attrib.get('alias','')]=Path(item.text).resolve()
    launcher_names=['ProjectHomePresentation','ProjectCreatePresentation','BrandHeader','LauncherArt','LauncherButton','LauncherSurface','LauncherText']
    launcher_qml=all(bundled_qml.get('qrc:/qt/qml/Solum/EditorProbe/previews/'+name+'.qml')==(SOURCE.parent/'previews'/(name+'.qml')).resolve() for name in launcher_names)
    def rcc_sources(name):
        path=build/'.qt/rcc'/name
        return {Path(item.text).resolve() for item in ET.parse(path).getroot().iter('file')} if path.is_file() else set()
    brand_sources=rcc_sources('solum_editor_brand.qrc');font_sources=rcc_sources('solum_editor_fonts.qrc')
    launcher_icons=rcc_sources('solum_launcher_icons.qrc')
    folders={p.resolve() for p in (SOURCE.parent/'assets/icons/original').glob('folder-*-*.svg')}
    record('ACCEPTED_LAUNCHER_FOLDER_FONT_AND_COVER_QRC',launcher_qml and len(folders)==9 and folders.issubset(bundled_icons)
        and all((SOURCE.parent/'assets/brand'/name).resolve() in brand_sources for name in ['solum-lockup-teal.png','project-world-template.jpg','project-scene-template.jpg'])
        and (SOURCE.parent/'assets/fonts/Exo2.ttf').resolve() in font_sources
        and (SOURCE.parent/'assets/fonts/EXO2-OFL.txt').resolve() in font_sources
        and all((SOURCE.parent/'previews/assets'/(name+'.svg')).resolve() in launcher_icons for name in ['user-circle','projects-light','search-light','back-light']),
        qml_components=len(launcher_names),original_folder_states=len(folders),note='Resource inclusion, not Android rendering proof')
    freshness = run(['cmake', '--build', build, '--target', 'solum_editor_probe', '--', '-n'])
    fresh = freshness.returncode == 0 and 'no work to do' in freshness.stdout
    verified = elf.returncode == 0 and 'AArch64' in elf.stdout and bool(re.search(r'\bGLOBAL\b.*\bmain$',
        elf.stdout, re.M)) and 'RUNPATH' not in elf.stdout and 'RPATH' not in elf.stdout \
        and embedded and shell_embedded and icons_complete and fresh and 'libQt6Quick_arm64-v8a.so' in elf.stdout \
        and 'libfilament' not in elf.stdout and uri in (SOURCE / 'SolumQtEditorOverlay.java').read_text() \
        and shell_uri in (SOURCE / 'SolumQtEditorOverlay.java').read_text()
    record('BUILT_HOST_ELF_QML_URI_AND_FRESHNESS', verified,
           availability='PRESENT_UNLOADED' if binary.is_file() else 'UNAVAILABLE_NOT_BUILT',
           binary_sha256=sha(binary) if binary.is_file() else None,
           binary_bytes=binary.stat().st_size if binary.is_file() else None,
           qml_uri_matches=embedded, editor_shell_uri_matches=shell_embedded, native_recipe_up_to_date=fresh,
           icon_resource_set_complete=icons_complete, icon_count=len(intended_icons),
           absolute_rpath_absent='RUNPATH' not in elf.stdout and 'RPATH' not in elf.stdout,
           note='Real linked isolated arm64 host, not loaded on Android; does not include engine/Filament')

    after = {str(p.relative_to(ROOT)): sha(p) for p in FILES}
    record('OWNED_SOURCE_UNCHANGED', source == after)
    status = 'PASS' if all(c['status'] == 'PASS' for c in checks) else 'FAIL'
    receipt = dict(owner='QT_ANDROID_HOST_PREFLIGHT', status=status, checks=checks,
        source_sha256=source,
        dependencies={str(p.relative_to(ROOT)): sha(p) for p in qt_jars + [STL]},
        android_api_jar_sha256=sha(android_jar),
        qt_elf_sha256={str(p.relative_to(KIT)): sha(p) for p in libraries},
        engine_source_changed=False, apk_build=False, shared_library_build=False,
        existing_isolated_native_artifact_inspected=True,
        installed_device_runtime='UNAVAILABLE_NOT_PACKAGED',
        ime_lifecycle_surface_composition='UNAVAILABLE_NEEDS_TARGET_HOST',
        ui_memory_frame_pacing='UNAVAILABLE_NEEDS_TARGET_MEASUREMENTS',
        androiddeployqt='VERIFIED_LOCAL_HOST_TOOL' if helper_ready else 'UNAVAILABLE',
        api26_app_compatibility='UNRESOLVED_QT_REQUIRES_API28')
    (OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(dict(status=status, checks=[(c['check'], c['status']) for c in checks])))
    if status != 'PASS':
        raise RuntimeError('QT_ANDROID_PREFLIGHT_FAILED_SEE_RECEIPT')


if __name__ == '__main__':
    main()
