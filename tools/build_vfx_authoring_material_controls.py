#!/usr/bin/env python3
"""Recompile only the three native VFX materials with raw frame-blend transport."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MATERIALS = {
    'FILAMENT_MATERIAL': 'solum_vfx_hero_energy_v1',
    'SMOKE_FILAMENT_MATERIAL': 'solum_vfx_smoke_v1',
    'LIT_SMOKE_FILAMENT_MATERIAL': 'solum_vfx_lit_smoke_v1',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup', type=Path, required=True)
    args = parser.parse_args()
    args.backup.mkdir(parents=True, exist_ok=True)
    manifest_path = ROOT / 'apps/engine/src/main/assets/env/p63/vfx/hero/hero_resource_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    assets = ROOT / 'apps/engine/src/main/assets'
    matc = ROOT / '_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    receipt_path = args.backup / 'build_receipt.json'
    receipt = {'kind': 'SOLUM_VFX_RAW_FRAME_BLEND_MATERIAL_BUILD_V1', 'status': 'STARTED',
               'native_build': False, 'apk_build': False, 'runtime_visual_proof': 'NOT_RUN', 'materials': []}

    def save():
        temporary = receipt_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(receipt, indent=2) + '\n')
        temporary.replace(receipt_path)

    try:
        if shutil.disk_usage(args.backup).free < 64 * 1024 * 1024:
            raise ValueError('BOUNDED_MATERIAL_COMPILE_STORAGE_REQUIRED')
        if not (args.backup / 'hero_resource_manifest.json').exists():
            shutil.copyfile(manifest_path, args.backup / 'hero_resource_manifest.json')
        selected = [item for item in manifest['artifacts'] if item['role'] in MATERIALS]
        if len(selected) != 3 or len({item['role'] for item in selected}) != 3:
            raise ValueError('MATERIAL_ROLE_SET_MISMATCH')
        receipt['compiler_sha256'] = digest(matc)
        save()
        with tempfile.TemporaryDirectory(prefix='solum-vfx-raw-controls-') as temporary:
            work = Path(temporary)
            pending = []
            for artifact in selected:
                name = MATERIALS[artifact['role']]
                target = assets / artifact['path']
                if target.name != name + '.filamat' or assets.resolve() not in target.resolve().parents:
                    raise ValueError('MATERIAL_TARGET_PATH_MISMATCH')
                if digest(target) != artifact['sha256'] or target.stat().st_size != artifact['bytes']:
                    raise ValueError('PREVIOUS_MATERIAL_NOT_MANIFEST_MATCHED:' + name)
                backup = args.backup / target.name
                if not backup.exists(): shutil.copyfile(target, backup)
                source = ROOT / 'apps/engine/src/main/materials' / (name + '.mat')
                text = source.read_text()
                if 'getUV1().y' in text or 'variable_surfaceControls.y' not in text or 'getCustom0()' not in text:
                    raise ValueError('RAW_BLEND_SOURCE_CONTRACT_MISSING:' + name)
                source_sha = digest(source)
                output = work / target.name
                subprocess.run([str(matc), '-p', 'mobile', '-a', 'all', '-S', '-o', str(output), str(source)],
                               check=True, timeout=120)
                if digest(source) != source_sha: raise ValueError('MATERIAL_SOURCE_CHANGED:' + name)
                row = {'role': artifact['role'], 'source_sha256': source_sha, 'previous_sha256': artifact['sha256'],
                       'compiled_sha256': digest(output), 'bytes': output.stat().st_size, 'backup': str(backup)}
                receipt['materials'].append(row)
                pending.append((artifact, target, output, row))
            for artifact, target, output, row in pending:
                if digest(target) != row['previous_sha256']: raise ValueError('MATERIAL_TARGET_CHANGED_BEFORE_PUBLICATION')
            # Manifest last: any interrupted partial set rejects its hash checks, never silently mixes versions.
            for artifact, target, output, row in pending:
                staged = target.with_suffix('.filamat.tmp')
                shutil.copyfile(output, staged)
                staged.replace(target)
                artifact.update(sha256=row['compiled_sha256'], bytes=row['bytes'])
            staged_manifest = manifest_path.with_suffix('.json.tmp')
            staged_manifest.write_text(json.dumps(manifest, indent=2) + '\n')
            staged_manifest.replace(manifest_path)
        receipt['status'] = 'THREE_MATERIAL_COMPILE_PASS'
        save()
        print(json.dumps({'status': receipt['status'], 'materials': len(receipt['materials']), 'runtime_visual_proof': 'NOT_RUN'}))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        receipt.update(status='FAIL', OWNER='build_vfx_authoring_material_controls', REASON_CODE=str(error)[:1024],
                       INPUT_STATE='THREE_RAW_CONTROL_MATERIALS', EXPECTED='COHERENT_MANIFEST_MATCHED_ARTIFACTS',
                       ACTUAL='NOT_PROVEN', ACTION_TAKEN='STOP_NO_RENDER_BACKUPS_PRESERVED')
        save()
        print(json.dumps({'status': 'FAIL', 'reason': receipt['REASON_CODE']}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
