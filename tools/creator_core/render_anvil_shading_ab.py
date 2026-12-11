#!/usr/bin/env python3
"""Isolate shadow and AO artifacts with paired Anvil Android/Vulkan stills."""

import argparse
import gzip
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from render_anvil_stills import (APK, BASE, FILAMENT, GLTFIO, LIB, SOURCE, AdmissionBlocked,
                                 compile_overlay, run, sha, thermal_admission)
MODES = {'source': (True, True, 2.5, 0.5, 'LOW'), 'shadows-off': (False, True, 2.5, 0.5, 'LOW'),
         'ao-off': (True, False, 2.5, 0.5, 'LOW'), 'both-off': (False, False, 2.5, 0.5, 'LOW'),
         'ao-depth': (True, True, 2.5, 0.5, 'HIGH'),
         'ao-full': (True, True, 2.5, 1.0, 'LOW'), 'ao-compact': (True, True, 0.55, 0.5, 'LOW'),
         'compact-pcf-bias': (True, True, 0.55, 0.5, 'LOW'),
         'compact-pcf-2048': (True, True, 0.55, 0.5, 'LOW'),
         'compact-dpcf': (True, True, 0.55, 0.5, 'LOW'), 'compact-vsm': (True, True, 0.55, 0.5, 'LOW'),
         'isolate-caster': (True, True, 0.55, 0.5, 'LOW')}
SHADOW_MODES = {'compact-pcf-bias': (1024, 2.5, 0.12), 'compact-pcf-2048': (2048, 1.0, 0.001)}
CASES = {'portrait_brunette_04': 'brunette_front', 'character_01': 'character_compare'}


def capture(out, report, selected, cases, excluded_caster, candidate):
    report['preflight'] = thermal_admission(out)
    report['inputs'] = {path.name: sha(path) for path in
                        (SOURCE, APK, FILAMENT, GLTFIO, LIB / 'libfilament-jni.so')}
    overlay = compile_overlay(out)
    report['overlay_sha256'] = sha(overlay)
    library_path = str(LIB)
    if candidate:
        candidate_receipt = json.loads((candidate / 'receipt.json').read_text())
        module = candidate / 'libfilament-jni.so'
        if (candidate_receipt.get('REASON_CODE') != 'JNI_RELINK_PASS'
                or sha(module) != candidate_receipt.get('candidate_sha256')
                or sorted(p.name for p in candidate.glob('*.so')) != [module.name]):
            raise ValueError('UNVERIFIED_SHADOW_JNI_CANDIDATE')
        report['jni_candidate_sha256'] = sha(module)
        library_path = f'{candidate}:{LIB}'
    env = dict(os.environ, CLASSPATH=f'{overlay}:{APK}',
               LD_LIBRARY_PATH=f'{library_path}:/system/lib64:/vendor/lib64')
    env.pop('SOLUM_ANVIL_EXPECTED_JNI_SUFFIX', None)
    if candidate:
        env['SOLUM_ANVIL_EXPECTED_JNI_SUFFIX'] = f'/{candidate.name}/libfilament-jni.so'
    for case in cases:
        name = CASES[case]
        metadata = json.loads((BASE / case / 'receipt.json').read_text())['derived'][name]
        asset = BASE / case / (name + '.glb')
        if not asset.is_file():
            with gzip.open(str(asset) + '.gz', 'rb') as stream:
                restored = stream.read((8 << 20) + 1)
            asset = out / (name + '.glb')
            asset.write_bytes(restored)
        asset_hash = sha(asset)
        if not 0 < asset.stat().st_size <= 8 << 20 or asset_hash != metadata['sha256']:
            raise ValueError('MODEL_IDENTITY_MISMATCH_' + case)
        captures = report['cases'][case] = {'glb_sha256': asset_hash, 'frames': {}}
        for mode in selected:
            shadow, ao, radius, resolution, upsampling = MODES[mode]
            map_size, normal_bias, constant_bias = SHADOW_MODES.get(mode, (1024, 1.0, 0.001))
            shadow_filter = {'compact-dpcf': 'DPCF', 'compact-vsm': 'VSM'}.get(mode, 'PCF')
            extra = [excluded_caster] if mode == 'isolate-caster' else []
            pre = thermal_admission(out)
            label = f'{name}_{mode}'
            png = out / (label + '.png')
            stamp = (f'LAYOUT_READBACK_PASS backend=VULKAN renderables={metadata["renderables"]}'
                     f' extent=1280x720 simulation=NOT_EXECUTED review={mode}'
                     f' shadowing={str(shadow).lower()} ao={str(ao).lower()}'
                     f' radius={radius} resolution={resolution} upsampling={upsampling}'
                     f' map={map_size} normalBias={normal_bias} constantBias={constant_bias}'
                     f' shadowFilter={shadow_filter} casterExclusions={len(extra)}')
            trace = run(['/system/bin/app_process', '-Xmx128m', '/system/bin',
                         'com.solum.engine.vfx.WaterLayoutStill', asset, png, mode, *extra],
                        out, label, env, timeout=25)
            if (not re.search('^' + re.escape(stamp) + '$', trace, re.M)
                    or candidate and 'LAYOUT_JNI_CANDIDATE_MAPPED' not in trace.splitlines()):
                raise RuntimeError('UNVERIFIED_READBACK_' + label)
            with png.open('rb') as stream:
                header = stream.read(24)
            if header[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', header[16:24]) != (1280, 720):
                raise RuntimeError('INVALID_READBACK_PNG_' + label)
            captures['frames'][mode] = {'png_sha256': sha(png), 'png': png.name, 'preflight': pre,
                                        'backend_actual': 'VULKAN', 'shadows': shadow, 'ao': ao,
                                        'ao_radius': radius, 'ao_resolution': resolution, 'ao_upsampling': upsampling,
                                        'shadow_map': map_size, 'normal_bias': normal_bias,
                                        'constant_bias': constant_bias, 'shadow_filter': shadow_filter,
                                        'excluded_shadow_caster': excluded_caster if extra else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_name', help='Fresh Anvil artifact directory name')
    parser.add_argument('--modes', nargs='+', choices=MODES, default=['source', 'shadows-off', 'ao-off'])
    parser.add_argument('--cases', nargs='+', choices=CASES, default=list(CASES))
    parser.add_argument('--exclude-caster', help='Exact glTF node name for one diagnostic caster exemption')
    parser.add_argument('--jni-candidate', help='Verified shadow_jni_* artifact directory; no installed binaries change')
    arg = parser.parse_args()
    if not re.fullmatch(r'shading_ab_[a-z0-9_]+', arg.run_name):
        parser.error('Run name must start with shading_ab_')
    selected = list(dict.fromkeys(arg.modes))
    cases = list(dict.fromkeys(arg.cases))
    if ('isolate-caster' in selected) != bool(arg.exclude_caster) or (arg.exclude_caster and len(cases) != 1):
        parser.error('One case and an exact node name are required for isolate-caster')
    candidate = None
    if arg.jni_candidate:
        if not re.fullmatch(r'shadow_jni_[a-z0-9_]+', arg.jni_candidate):
            parser.error('Invalid JNI candidate directory')
        candidate = BASE / arg.jni_candidate
    out = BASE / arg.run_name
    out.mkdir()
    expected = f'{len(selected) * len(cases)}_VULKAN_PNGS'
    report = dict(OWNER='ANVIL_FILAMENT_SHADING_AB', EXPECTED=expected,
                  INPUT_STATE={'cases': cases, 'modes': selected}, backend_requested='VULKAN', in_app=False,
                  visual_verdict='UNASSESSED', cases={})
    try:
        capture(out, report, selected, cases, arg.exclude_caster, candidate)
        report.update(REASON_CODE='READBACKS_CAPTURED', ACTUAL=expected,
                      ACTION_TAKEN='COMPARE_PIXELS_AND_INSPECT_REGIONS_BEFORE_PATCH')
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        report.update(REASON_CODE=str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__,
                      ACTUAL='INCOMPLETE', ACTION_TAKEN='PRESERVE_EVIDENCE_DO_NOT_CLAIM_ROOT_CAUSE')
        if isinstance(exc, AdmissionBlocked):
            report['blocked_preflight'] = exc.state
        raise
    finally:
        (out / 'receipt.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
