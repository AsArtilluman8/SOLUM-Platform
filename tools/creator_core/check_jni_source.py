#!/usr/bin/env python3
"""JNI syntax/signature + Java unavailable-library test. No native-library or APK build/load."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / 'apps/engine/src/main/cpp/creator'
JAVA = ROOT / 'apps/engine/src/main/java/com/solum/engine/creator/SolumGameplayCore.java'
INCLUDE = ROOT / '_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include'
SOURCES = [JAVA, CORE / 'SolumCreatorCoreJni.cpp', Path(__file__).resolve(),
           ROOT / 'tools/creator_core/CreatorNativeUnavailableTest.java',
           ROOT / 'tools/creator_core/CMakeLists.txt',
           ROOT / 'apps/engine/src/main/cpp/matter/SolumMatterCore.h'] + sorted(CORE.glob('*.h'))
before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}

subprocess.run([shutil.which('clang++') or 'clang++', '-std=c++17', '-fsyntax-only', '-Wall', '-Wextra',
                '-Werror', '-Wno-deprecated-declarations', '-isystem', str(INCLUDE),
                str(CORE / 'SolumCreatorCoreJni.cpp')], check=True, timeout=60)

with tempfile.TemporaryDirectory(prefix='solum-creator-jni-') as temporary:
    path = Path(temporary)
    subprocess.run(['javac', '-source', '11', '-target', '11', '-proc:none', '-h', str(path),
                    '-d', str(path), str(JAVA),
                    str(ROOT / 'tools/creator_core/CreatorNativeUnavailableTest.java')], check=True, timeout=30)
    declarations = (path / 'com_solum_engine_creator_SolumGameplayCore.h').read_text()
    native = (CORE / 'SolumCreatorCoreJni.cpp').read_text()
    java_symbols = set(re.findall(r'Java_com_solum_engine_creator_SolumGameplayCore_\w+', declarations))
    cpp_symbols = set(re.findall(r'Java_com_solum_engine_creator_SolumGameplayCore_\w+', native))
    assert len(java_symbols) == 17 and java_symbols == cpp_symbols, (java_symbols, cpp_symbols)
    # Compile the C++ definitions with javac's declarations forcibly included: type/signature drift fails.
    subprocess.run([shutil.which('clang++') or 'clang++', '-std=c++17', '-fsyntax-only', '-Wall', '-Wextra',
                    '-Werror', '-Wno-deprecated-declarations', '-isystem', str(INCLUDE),
                    '-include', str(path / 'com_solum_engine_creator_SolumGameplayCore.h'),
                    str(CORE / 'SolumCreatorCoreJni.cpp')], check=True, timeout=60)
    # Run in a plain bounded JVM with an empty native-library path; no Java semantic substitute.
    checked = subprocess.run(['java', '-Xmx64m', '-Djava.library.path=' + str(path), '-cp', str(path),
                              'CreatorNativeUnavailableTest'], capture_output=True, text=True, timeout=15)
    assert checked.returncode == 0 and 'CREATOR_JAVA_FAIL_CLOSED=PASS' in checked.stdout, checked
    assert 'CREATOR_JAVA_UTF8_AND_DTO_OWNERSHIP=PASS' in checked.stdout, checked
    assert 'Exception' not in checked.stdout and 'Error:' not in checked.stdout, checked.stdout
    constructor = subprocess.check_output(['javap', '-s', '-p', '-classpath', str(path),
        'com.solum.engine.creator.SolumGameplayCore$Result'], text=True)
    assert '(ZZLjava/lang/String;JLjava/lang/String;[B)V' in constructor

after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
assert before == after, 'CREATOR_JNI_SOURCE_CHANGED_DURING_CHECK'
receipt = dict(owner='CreatorNative', status='PASS', native_entry_signatures=17,
    checks=['C++_SYNTAX', 'JAVAC_NATIVE_HEADER_SIGNATURES', 'JAVA_FAIL_CLOSED_NO_LIBRARY',
            'RESULT_DTO_DESCRIPTOR', 'UTF8_SUPPLEMENTARY_AND_SURROGATE_REJECTION', 'DTO_BYTE_OWNERSHIP'],
    source_sha256=before, source_unchanged=True,
    native_library_build=False, apk_build=False, jni_execution='UNAVAILABLE_NOT_LINKED',
    world_binding='NOT_IMPLEMENTED')
out = ROOT / '_work/creator_core_checks/jni_source'
out.mkdir(parents=True, exist_ok=True)
(out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt))
