#!/usr/bin/env python3
"""Check that the APK ships exactly the verified arm64 adapter, not a stale copy."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / '_work/jolt_p2_artifacts'
NAME = 'libsolum_jolt_physics.so'
ENTRY = f'lib/arm64-v8a/{NAME}'


def main(apk):
    subprocess.run(['sha256sum', '--check', '--quiet', str(ARTIFACTS / 'provenance.sha256')],
                   cwd=ROOT, check=True)
    expected = hashlib.sha256((ARTIFACTS / NAME).read_bytes()).digest()
    with zipfile.ZipFile(apk) as archive:
        adapters = [name for name in archive.namelist() if name.endswith('/' + NAME)]
        if adapters != [ENTRY]:
            sys.exit(f'PHYSICS_NATIVE_PACKAGE_PROVENANCE_MISMATCH: entries {adapters}')
        packaged = archive.read(ENTRY)
    # ELF64, little-endian, ET_DYN, EM_AARCH64.
    if packaged[:6] != b'\x7fELF\x02\x01' or packaged[16:20] != b'\x03\x00\xb7\x00':
        sys.exit('PHYSICS_NATIVE_PACKAGE_PROVENANCE_MISMATCH: expected an arm64 shared library')
    if hashlib.sha256(packaged).digest() != expected:
        sys.exit('PHYSICS_NATIVE_PACKAGE_PROVENANCE_MISMATCH: packaged bytes differ')
    print('PHYSICS_NATIVE_PACKAGE_PROVENANCE=PASS')


if __name__ == '__main__':
    main(sys.argv[1])
