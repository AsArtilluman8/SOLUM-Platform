#!/usr/bin/env python3
"""Recover REAL resgen headers from the existing archive, never dummy shaders.

Filaflat ChunkContainer is uint64 tag / uint32 size / bounded payload.
MaterialVersion starts each concatenated resgen input. MaterialName is matched
to the exact local .mat name, then resgen reconstructs the original package.
Only byte-identical packages are accepted; no shader package is replaced.
Ambiguous material identities may require bounded exact-byte recompilation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import struct
import subprocess


def elf_package(blob, prefix):
    if len(blob) < 64 or blob[:6] != b'\x7fELF\x02\x01':
        raise ValueError('RESOURCE_ELF64_LE_REQUIRED')
    if struct.unpack_from('<H', blob, 18)[0] != 183:
        raise ValueError('RESOURCE_AARCH64_REQUIRED')
    start = struct.unpack_from('<Q', blob, 40)[0]
    stride, count, names_index = struct.unpack_from('<HHH', blob, 58)
    if stride != 64 or not 0 < count <= 256 or names_index >= count or start+stride*count > len(blob):
        raise ValueError('RESOURCE_SECTION_TABLE_INVALID')
    sections = [struct.unpack_from('<IIQQQQIIQQ', blob, start+i*stride) for i in range(count)]
    def data(section):
        offset, size = section[4:6]
        if offset+size > len(blob):
            raise ValueError('RESOURCE_SECTION_BOUNDS')
        return blob[offset:offset+size]
    name_bytes = data(sections[names_index])
    matches = []
    for section in sections:
        if section[1] != 2:
            continue
        if section[9] != 24 or section[5] % 24 or section[6] >= count:
            raise ValueError('RESOURCE_SYMBOL_TABLE_INVALID')
        symbols, strings = data(section), data(sections[section[6]])
        for pos in range(0, len(symbols), 24):
            name, info, _, index, value, size = struct.unpack_from('<IBBHQQ', symbols, pos)
            if name >= len(strings):
                raise ValueError('RESOURCE_SYMBOL_NAME_BOUNDS')
            if strings[name:].split(b'\0', 1)[0] != (prefix.upper()+'_PACKAGE').encode():
                continue
            if index >= count or info >> 4 != 1:
                raise ValueError('RESOURCE_PACKAGE_SYMBOL_INVALID')
            section = sections[index]
            section_name = name_bytes[section[0]:].split(b'\0', 1)[0]
            if section_name != b'.rodata':
                raise ValueError('RESOURCE_PACKAGE_NOT_RODATA')
            raw = data(section)
            # resgen assembly sometimes omits .size: accept only a whole-section
            # package starting at zero; chunk parser must consume every byte.
            if not size:
                if value:
                    raise ValueError('RESOURCE_ZERO_SIZE_SYMBOL_NOT_WHOLE_SECTION')
                size = len(raw)
            if value+size > len(raw) or size > 16*1024*1024:
                raise ValueError('RESOURCE_PACKAGE_BOUNDS')
            matches.append(raw[value:value+size])
    if len(matches) != 1:
        raise ValueError('RESOURCE_PACKAGE_SYMBOL_AMBIGUOUS_OR_MISSING')
    return matches[0]


def material_packets(data):
    pos, packets, current = 0, [], None
    while pos < len(data):
        if pos+12 > len(data):
            raise ValueError('RESOURCE_CHUNK_HEADER_TRUNCATED')
        tag, size = struct.unpack_from('<8sI', data, pos)
        end = pos+12+size
        if end > len(data):
            raise ValueError('RESOURCE_CHUNK_PAYLOAD_TRUNCATED')
        payload = data[pos+12:end]
        if tag == b'SREV_TAM':
            if size != 4 or struct.unpack('<I', payload)[0] != 71:
                raise ValueError('RESOURCE_MATERIAL_VERSION_UNSUPPORTED')
            if current is not None:
                current['bytes'] = data[current['offset']:pos]
                packets.append(current)
            current = {'offset': pos}
        elif current is None:
            raise ValueError('RESOURCE_FIRST_CHUNK_NOT_VERSION')
        if tag in (b'EMAN_TAM', b'MRPC_TAM'):
            if not payload or payload[-1:] != b'\0' or len(payload) > 4096:
                raise ValueError('RESOURCE_METADATA_STRING_INVALID')
            key = 'name' if tag == b'EMAN_TAM' else 'compiler'
            if key in current:
                raise ValueError('RESOURCE_DUPLICATE_METADATA')
            current[key] = payload[:-1].decode('utf-8')
        pos = end
    if current is not None:
        current['bytes'] = data[current['offset']:pos]
        packets.append(current)
    if not packets or len(packets) > 256 or any('name' not in p or 'compiler' not in p for p in packets):
        raise ValueError('RESOURCE_MATERIAL_METADATA_INCOMPLETE')
    return packets


def compiler_options(text):
    options = shlex.split(text)
    pos = 0
    while pos < len(options):
        flag = options[pos]
        if flag in ('-a', '-p'):
            if pos+1 >= len(options) or options[pos+1] not in (
                    'opengl','vulkan','metal','mobile','desktop'):
                raise ValueError('RESOURCE_COMPILER_OPTIONS_UNSUPPORTED')
            pos += 2
        elif flag == '-PstereoscopicType=multiview':
            pos += 1
        else:
            raise ValueError('RESOURCE_COMPILER_OPTIONS_UNSUPPORTED')
    return options


def recover_dfg(archive, output, ar, resgen):
    """Retain the original LUT, including its compression; never synthesize it."""
    members = subprocess.check_output([str(ar), 't', str(archive)], text=True).splitlines()
    if members.count('dfg.S.o') != 1:
        raise ValueError('RESOURCE_DFG_MEMBER_AMBIGUOUS_OR_MISSING')
    raw = elf_package(subprocess.check_output([str(ar), 'p', str(archive), 'dfg.S.o']), 'dfg')
    retained = output/'retained_materials/dfg'
    retained.mkdir(parents=True, exist_ok=True)
    target = retained/'dfg.bin'
    target.write_bytes(raw)
    generated = output/'generated/resources'
    generated.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(resgen), '-q', '-x', str(generated), '-p', 'dfg', str(target)], check=True)
    if (generated/'dfg.bin').read_bytes() != raw:
        (generated/'dfg.h').unlink()
        raise ValueError('RESOURCE_DFG_RECONSTRUCTED_NOT_IDENTICAL')
    return {'package': 'dfg', 'bytes': len(raw),
            'package_sha256': hashlib.sha256(raw).hexdigest(),
            'header_sha256': hashlib.sha256((generated/'dfg.h').read_bytes()).hexdigest(),
            'binary_package_identity': 'BYTE_IDENTICAL'}


def recover(fork, archive, output, ar, resgen):
    members = subprocess.check_output([str(ar), 't', str(archive)], text=True).splitlines()
    material_sources = list((fork/'filament/src/materials').rglob('*.mat'))
    recovered = []
    for member in members:
        if not member.endswith('.S.o') or member == 'dfg.S.o':
            continue
        if members.count(member) != 1:
            raise ValueError('RESOURCE_ARCHIVE_MEMBER_AMBIGUOUS')
        prefix = member[:-4]
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', prefix):
            raise ValueError('RESOURCE_PACKAGE_NAME_INVALID')
        raw = elf_package(subprocess.check_output([str(ar), 'p', str(archive), member]), prefix)
        packets = material_packets(raw)
        selected = []
        for packet in packets:
            candidates = []
            for source in material_sources:
                if source.parent.name != prefix:
                    continue
                match = re.search(r'\bname\s*:\s*("[^"]*"|[^,\n}]+)', source.read_text())
                if match and match[1].strip().strip('"') == packet['name']:
                    candidates.append(source)
            if len(candidates) > 1:
                # e.g. gtao and gtaoBentNormals deliberately serialize the same
                # MaterialName. Never assign by ordinal/filename resemblance.
                # Recompile only these tiny ambiguous inputs using saved flags;
                # exact package-byte equality proves which original it is.
                check_dir = output/'identity_checks'/prefix
                check_dir.mkdir(parents=True, exist_ok=True)
                exact = []
                matc = resgen.parent/'matc'
                for candidate in candidates:
                    binary = check_dir/(candidate.stem+'.filamat')
                    subprocess.run([str(matc), *compiler_options(packet['compiler']),
                                    '-o', str(binary), str(candidate)], check=True,
                                   capture_output=True, timeout=60)
                    if binary.read_bytes() == packet['bytes']:
                        exact.append(candidate)
                candidates = exact
                packet['identity_proof'] = 'RECOMPILED_BYTE_MATCH'
            if len(candidates) != 1:
                raise ValueError('RESOURCE_SOURCE_NAME_AMBIGUOUS_OR_MISSING:'+prefix+':'+packet['name'])
            source = candidates[0]
            suffix = '_multiview' if 'stereoscopicType=multiview' in packet['compiler'] else ''
            selected.append((source, suffix, packet))
        material_dir = output/'retained_materials'/prefix
        material_dir.mkdir(parents=True, exist_ok=True)
        inputs = []
        for source, suffix, packet in selected:
            target = material_dir/(source.stem+suffix+'.filamat')
            if target in inputs:
                raise ValueError('RESOURCE_OUTPUT_IDENTITY_DUPLICATE')
            target.write_bytes(packet['bytes'])
            inputs.append(target)
        generated = output/'generated/resources'
        generated.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(resgen), '-q', '-x', str(generated), '-p', prefix,
                        *map(str, inputs)], check=True)
        actual = (generated/(prefix+'.bin')).read_bytes()
        if actual != raw:
            # Fail closed: never expose a mismatched generated header.
            (generated/(prefix+'.h')).unlink()
            raise ValueError('RESOURCE_RECONSTRUCTED_PACKAGE_NOT_IDENTICAL:'+prefix)
        recovered.append({'package': prefix, 'materials': len(packets),
                          'package_sha256': hashlib.sha256(raw).hexdigest(),
                          'header_sha256': hashlib.sha256((generated/(prefix+'.h')).read_bytes()).hexdigest()})
    if not recovered:
        raise ValueError('RESOURCE_ARCHIVE_HAS_NO_MATERIAL_PACKAGES')
    receipt = {'schema': 'solum.retained-filament-resources/v1',
               'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
               'resgen_sha256': hashlib.sha256(resgen.read_bytes()).hexdigest(),
               'packages': recovered, 'shader_package_replaced': False,
               'ambiguous_identity_inputs_recompiled': True,
               'binary_package_identity': 'BYTE_IDENTICAL', 'linked': False}
    (output/'resource_header_recovery.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    fork = root/'_work/filament_v1714_patchcheck'
    result = recover(fork, fork/'out/android-release/filament/lib/arm64-v8a/libfilament.a',
                     args.output.resolve(), Path('/data/data/com.termux/files/usr/bin/llvm-ar'),
                     root/'_work/toolchains/filament_1_71_4_arm/filament/bin/resgen')
    print(json.dumps({'packages': len(result['packages']), 'binary_package_identity': result['binary_package_identity'],
                      'shader_package_replaced': False, 'linked': False}))
