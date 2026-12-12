#!/usr/bin/env python3
"""Fail if any arm64 .so in an APK needs a library that neither the APK nor Android provides.

Catches the Test Lab crash 'dlopen failed: library "libc++_shared.so" not found' on the host,
before a device run. Usage: check_apk_needed.py path/to/app.apk
"""
import struct
import sys
import zipfile

# Public NDK system libraries available to apps (API 26+).
SYSTEM = {
    'libc.so', 'libm.so', 'libdl.so', 'liblog.so', 'libz.so', 'libandroid.so', 'libjnigraphics.so',
    'libEGL.so', 'libGLESv1_CM.so', 'libGLESv2.so', 'libGLESv3.so', 'libvulkan.so',
    'libOpenSLES.so', 'libOpenMAXAL.so', 'libaaudio.so', 'libamidi.so', 'libmediandk.so',
    'libcamera2ndk.so', 'libnativewindow.so', 'libneuralnetworks.so', 'libsync.so',
    'libbinder_ndk.so', 'libicu.so', 'libstdc++.so',
}
ABI = 'lib/arm64-v8a/'


def needed(data):
    if data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        raise ValueError('not a little-endian ELF64')
    shoff, = struct.unpack_from('<Q', data, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', data, 0x3A)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * shentsize) for i in range(shnum)]
    for sec in sections:
        if sec[1] != 6:  # SHT_DYNAMIC
            continue
        strtab = sections[sec[6]][4]
        out = []
        for pos in range(sec[4], sec[4] + sec[5], 16):
            tag, val = struct.unpack_from('<qQ', data, pos)
            if tag == 0:
                break
            if tag == 1:  # DT_NEEDED
                end = data.index(b'\0', strtab + val)
                out.append(data[strtab + val:end].decode())
        return out
    raise ValueError('no .dynamic section')


def main(path):
    with zipfile.ZipFile(path) as apk:
        libs = {n[len(ABI):]: n for n in apk.namelist() if n.startswith(ABI) and n.endswith('.so')}
        if not libs:
            print('FAIL no ' + ABI + '*.so in APK')
            return 1
        bad = 0
        for name in sorted(libs):
            deps = needed(apk.read(libs[name]))
            missing = [d for d in deps if d not in libs and d not in SYSTEM]
            print(('FAIL ' if missing else 'ok   ') + name + ' needs ' + ', '.join(deps)
                  + ('  MISSING: ' + ', '.join(missing) if missing else ''))
            bad += bool(missing)
    print(('FAIL' if bad else 'PASS') + ' native deps: %d libs, %d with missing deps' % (len(libs), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
