#!/usr/bin/env python3
"""Relink one patched Filament JNI object without touching the current bundle or APK."""

import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import zipfile
from xml.etree import ElementTree

from render_anvil_stills import BASE, LIB, ROOT, AdmissionBlocked, run, sha, thermal_admission

FORK = ROOT / '_work/filament_v1714_patchcheck'
RECIPE = FORK / 'out/cmake-filament-jni-arm64-v5'
PROD = ROOT / '_work/matter_foundation_20261106/filament_bundle'
PRIOR = ROOT / '_work/vfx_compute_native_v1'
RENDERER = PRIOR / 'renderer_candidate'
PATCH = ROOT / 'third_party/filament-solum/patches/0028-solum-android-shadow-slope-forwarding.patch'
BASE_SOURCE = FORK / 'android/filament-android/src/main/cpp/LightManager.cpp'
MAVEN = ROOT / 'third_party/filament-solum/maven/com/solum/filament/filament-android'
JNI_MEMBER = 'jni/arm64-v8a/libfilament-jni.so'


def relink(out, receipt):
    receipt['preflight'] = thermal_admission(out)
    package = json.loads((PROD / 'package_receipt.json').read_text())
    active = LIB / 'libfilament-jni.so'
    if sha(active) != package['native_sha256'] or sha(PROD / 'native/libfilament-jni.so') != sha(active):
        raise ValueError('JNI_BASELINE_PACKAGE_MISMATCH')
    patched = out / BASE_SOURCE.name
    run(['patch', '--batch', '--forward', '--fuzz=0', '-o', patched, BASE_SOURCE, PATCH], out, 'patch')
    # This patch has one responsibility; detect stray changes before building the object.
    old = BASE_SOURCE.read_text()
    original = '.polygonOffsetSlope = polygonOffsetConstant,'
    if old.count(original) != 1 or patched.read_text() != old.replace(original, '.polygonOffsetSlope = polygonOffsetSlope,'):
        raise ValueError('JNI_PATCH_SCOPE_MISMATCH')
    receipt['inputs'] = {str(p.relative_to(ROOT)): sha(p) for p in (active, BASE_SOURCE, PATCH)}
    rows = subprocess.check_output(['ninja', '-C', RECIPE, '-t', 'commands', 'libfilament-jni.so'],
                                   text=True, timeout=10).splitlines()
    rows = [r for r in rows if ' -c ' in r and r.endswith('/src/main/cpp/LightManager.cpp')]
    if len(rows) != 1:
        raise ValueError('JNI_COMPILE_RECIPE_AMBIGUOUS')
    new_object = out / 'LightManager.o'
    compile_args = shlex.split(rows[0])
    compile_args[compile_args.index('-o') + 1] = str(new_object)
    compile_args[-1] = str(patched)
    for flag in ('-MF', '-MT'):
        if flag in compile_args:
            compile_args[compile_args.index(flag) + 1] = str(new_object) + ('.d' if flag == '-MF' else '')
    compile_args.insert(1, '-I' + str(FORK / 'filament/include'))
    run(compile_args, out, 'cxx', timeout=35, process_cwd=RECIPE)
    link = json.loads((RENDERER / 'manifest.json').read_text())['link_command']
    link = [a for a in link if not a.endswith('/diagnostic_panic.o')]
    replacements = {
        str(PRIOR / 'libbackend.a'): PROD / 'backend_cache/libbackend.a',
        str(RENDERER / 'libfilament.a'): PROD / 'renderer_cache/libfilament.a',
        str(RENDERER / 'jni_MaterialInstance.o'): PROD / 'native/jni_MaterialInstance.o',
        str(RENDERER / 'jni_View.o'): PROD / 'native/jni_View.o',
        'CMakeFiles/filament-jni.dir/src/main/cpp/LightManager.cpp.o': new_object,
    }
    if any(link.count(k) != 1 or not v.is_file() for k, v in replacements.items()):
        raise ValueError('JNI_LINK_RECIPE_INPUT_MISMATCH')
    link = [str(replacements[a]) if a in replacements else a for a in link]
    profile = RENDERER / 'source_view_meadow_profile'
    exports = profile / 'scene-companion-exports.map'
    link = [('-Wl,--version-script=' + str(exports)) if a.startswith('-Wl,--version-script=') else a for a in link]
    link[1:1] = ['-Wl,--undefined=' + s for s in json.loads((profile / 'manifest.json').read_text())['scene_exports']]
    target = out / active.name
    link[link.index('-o') + 1] = str(target)
    link = [a.split('=', 1)[0] + '=' + str(out / 'link.d') if a.startswith(('--dependency-file=', '-Wl,--dependency-file='))
            else a for a in link]
    run(link, out, 'link', timeout=35, process_cwd=RECIPE)
    if sha(active) != package['native_sha256']:
        raise ValueError('ACTIVE_JNI_CHANGED')
    receipt.update(candidate_sha256=sha(target), candidate_path=str(target), patched_object_sha256=sha(new_object))


def package_candidate(out, proofs):
    build = json.loads((out / 'receipt.json').read_text())
    module = out / 'libfilament-jni.so'
    candidate_sha = sha(module)
    if build.get('REASON_CODE') != 'JNI_RELINK_PASS' or build.get('candidate_sha256') != candidate_sha:
        raise ValueError('JNI_SHADOW_RELINK_UNVERIFIED')
    required = {'portrait_brunette_04', 'character_01'}
    coverage = {}
    for name in proofs:
        if not re.fullmatch(r'shading_ab_[a-z0-9_]+', name):
            raise ValueError('INVALID_CANDIDATE_PROOF_NAME')
        proof_dir = BASE / name
        record = json.loads((proof_dir / 'receipt.json').read_text())
        if record.get('REASON_CODE') != 'READBACKS_CAPTURED' or record.get('jni_candidate_sha256') != candidate_sha:
            raise ValueError('JNI_SHADOW_PROOF_IDENTITY_MISMATCH')
        for case, metadata in record['cases'].items():
            frame = metadata['frames'].get('ao-compact', {})
            if (case in required and frame.get('backend_actual') == 'VULKAN' and frame.get('shadows') is True
                    and frame.get('ao') is True and frame.get('ao_radius') == 0.55
                    and frame.get('shadow_filter') == 'PCF' and not frame.get('excluded_shadow_caster')
                    and re.fullmatch(r'[a-z_]+-compact\.png', frame.get('png', ''))
                    and sha(proof_dir / frame['png']) == frame['png_sha256']):
                coverage[case] = name
    if set(coverage) != required:
        raise ValueError('JNI_SHADOW_PROOF_INCOMPLETE')
    pack = json.loads((PROD / 'package_receipt.json').read_text())
    prior = pack['version']
    aar = MAVEN / prior / f'filament-android-{prior}.aar'
    pom = MAVEN / prior / f'filament-android-{prior}.pom'
    old_hash = sha(aar)
    if old_hash != next(r['sha256'] for r in pack['artifacts'] if r['artifact'] == 'filament-android'):
        raise ValueError('JNI_SHADOW_PRIOR_AAR_CHANGED')
    version = prior + '-shadow-slope-' + candidate_sha[:12]
    dest = MAVEN / version
    dest.mkdir()
    artifact = dest / f'filament-android-{version}.aar'
    pom_out = dest / f'filament-android-{version}.pom'
    with zipfile.ZipFile(aar) as previous, zipfile.ZipFile(artifact, 'x') as fixed:
        if previous.namelist().count(JNI_MEMBER) != 1:
            raise ValueError('JNI_SHADOW_AAR_MEMBER_MISSING')
        for entry in previous.infolist():
            fixed.writestr(entry, module.read_bytes() if entry.filename == JNI_MEMBER else previous.read(entry))
    with zipfile.ZipFile(aar) as previous, zipfile.ZipFile(artifact) as fixed:
        if (previous.namelist() != fixed.namelist() or fixed.read(JNI_MEMBER) != module.read_bytes()
                or any(previous.read(p) != fixed.read(p) for p in previous.namelist() if p != JNI_MEMBER)):
            raise ValueError('JNI_SHADOW_AAR_PAYLOAD_MISMATCH')
    with pom_out.open('x') as output:
        output.write(pom.read_text().replace(f'<version>{prior}</version>', f'<version>{version}</version>'))
    if sha(aar) != old_hash:
        raise ValueError('JNI_SHADOW_PRIOR_AAR_CHANGED')
    receipt = dict(OWNER='ANVIL_SHADOW_JNI_LOCAL_MAVEN', EXPECTED='ONLY_FILAMENT_ANDROID_JNI_REPLACED',
                   ACTUAL='ONLY_FILAMENT_ANDROID_JNI_REPLACED', INPUT_STATE=coverage,
                   REASON_CODE='JNI_SHADOW_AAR_VERIFIED', ACTION_TAKEN='USE_VERSION_FOR_NEXT_APK_BUILD',
                   old_version=prior, version=version, candidate_sha256=candidate_sha,
                   aar_path=str(artifact.relative_to(ROOT)), aar_sha256=sha(artifact),
                   unchanged_companions=['gltfio-android', 'filament-utils-android'], apk_build=False)
    (out / 'package_receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(version)


def verify_package(out):
    """Cold regression gate: the next engine build resolves the exact Vulkan-proven module."""
    release = json.loads((out / 'package_receipt.json').read_text())
    version, baseline = release['version'], release['old_version']
    source = (ROOT / 'apps/engine/build.gradle').read_text()
    expected = {'filament-android': version, **{name: baseline for name in release['unchanged_companions']}}
    for artifact, want in expected.items():
        actual = re.findall(r'com\.solum\.filament:' + re.escape(artifact) + r':([^"\s]+)', source)
        if actual != [want]:
            raise ValueError('JNI_SHADOW_GRADLE_PIN_CHANGED_' + artifact)
    aar = MAVEN / version / f'filament-android-{version}.aar'
    pom = ElementTree.parse(aar.with_suffix('.pom'))
    if pom.findtext('{*}version') != version or sha(aar) != release['aar_sha256']:
        raise ValueError('JNI_SHADOW_MAVEN_IDENTITY_MISMATCH')
    with zipfile.ZipFile(aar) as artifact:
        if artifact.testzip() or artifact.read(JNI_MEMBER) != (out / 'libfilament-jni.so').read_bytes():
            raise ValueError('JNI_SHADOW_MAVEN_PAYLOAD_MISMATCH')
    print('APK_DEPENDENCY_PIN_AND_BYTES_PASS (no APK build)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_name')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--package-verified', nargs=2, metavar=('PORTRAIT_PROOF', 'CONTROL_PROOF'))
    actions.add_argument('--verify-package', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'shadow_jni_[a-z0-9_]+', args.run_name):
        parser.error('Expected fresh shadow_jni_* output name')
    out = BASE / args.run_name
    if args.package_verified:
        package_candidate(out, args.package_verified)
        return
    if args.verify_package:
        verify_package(out)
        return
    out.mkdir()
    receipt = dict(OWNER='ANVIL_SHADOW_JNI_CANDIDATE', EXPECTED='ONE_OBJECT_RELINK', INPUT_STATE=args.run_name,
                   visual_verdict='UNASSESSED', apk_build=False)
    try:
        relink(out, receipt)
        receipt.update(REASON_CODE='JNI_RELINK_PASS', ACTUAL='ONE_OBJECT_RELINK', ACTION_TAKEN='ISOLATED_CANDIDATE')
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        receipt.update(REASON_CODE=str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__,
                       ACTUAL='INCOMPLETE', ACTION_TAKEN='PRESERVE_ACTIVE_BUNDLE')
        if isinstance(exc, AdmissionBlocked):
            receipt['blocked_preflight'] = exc.state
        raise
    finally:
        (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')


if __name__ == '__main__':
    main()
