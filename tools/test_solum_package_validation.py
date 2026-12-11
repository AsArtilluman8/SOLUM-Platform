#!/usr/bin/env python3
"""Actual Java cold-owner checks, independently generated SLPK/GLB bytes; no APK build."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import tempfile
import solum_package_mvp as package

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'apps/engine/src/main/java/com/solum/engine'
OUT = ROOT / '_work/asset_validation_20261112'
HARNESS = r'''
package com.solum.engine;
import java.nio.file.*;
import java.util.*;
import java.io.IOException;
public final class PackageValidationCheck {
    public static void main(String[] args) throws Exception {
        int checks = 0;
        for (String line : Files.readAllLines(Paths.get(args[0], "cases.tsv"))) {
            String[] fields = line.split("\t");
            byte[] bytes = Files.readAllBytes(Paths.get(args[0], fields[0]));
            try {
                if (fields[1].equals("glb")) SolumPackageReaderMvp.validateGlbContainer(bytes);
                else SolumPackageReaderMvp.open(bytes).readValidatedGlb();
                if (!fields[2].equals("PASS")) throw new AssertionError("accepted_bad_" + fields[0]);
            } catch (IOException error) {
                if (fields[2].equals("PASS") || !error.getMessage().contains(fields[2]))
                    throw new AssertionError(fields[0] + ":" + error.getMessage());
            }
            checks++;
        }
        System.out.println("PACKAGE_GLB_VALIDATION_PASS checks=" + checks);
    }
}
'''


def glb(chunks, version=2):
    body = b''.join(struct.pack('<II', len(data), kind) + data for kind, data in chunks)
    return b'glTF' + struct.pack('<II', version, 12 + len(body)) + body


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sources = [JAVA / 'SolumPackageReaderMvp.java', JAVA / 'SolumSlpkGlbRouteMvp.java']
    report = dict(OWNER='SolumPackageReaderMvp', stage='STARTED',
                  scope='SLPK spans, GLB framing, empty DEPS support; NOT full glTF semantics/hashes',
                  installed_apk='NOT_TOUCHED')
    try:
        with tempfile.TemporaryDirectory(prefix='solum-package-validation-') as temp:
            work = Path(temp)
            cases = []

            def case(name, data, mode='glb', expected='PASS'):
                (work / name).write_bytes(data)
                cases.append((name, mode, expected))

            js, binary, extra = 0x4e4f534a, 0x004e4942, 0x12345678
            minimal_json = b'{"asset":{"version":"2.0"}} '
            assert len(minimal_json) % 4 == 0
            valid = glb([(js, minimal_json), (binary, bytes(8))])
            case('valid.glb', valid)
            case('json_only.glb', glb([(js, minimal_json)]))
            case('extension.glb', glb([(js, minimal_json), (binary, b'1234'), (extra, b'5678')]))
            case('unknown_without_bin.glb', glb([(js, minimal_json), (extra, b'1234')]))
            case('bad_magic.glb', b'nope' + valid[4:], expected='GLB_HEADER_INVALID')
            case('version1.glb', glb([(js, minimal_json)], 1), expected='GLB_HEADER_INVALID')
            case('length.glb', valid[:8] + struct.pack('<I', 0xffffffff) + valid[12:], expected='GLB_LENGTH_MISMATCH')
            case('first_bin.glb', glb([(binary, bytes(4))]), expected='GLB_CHUNK_ORDER')
            case('empty_json.glb', glb([(js, b'')]), expected='GLB_CHUNK_ORDER')
            case('duplicate_json.glb', glb([(js, minimal_json), (js, b'{}  ')]), expected='GLB_CHUNK_ORDER')
            case('duplicate_bin.glb', glb([(js, minimal_json), (binary, b'1234'), (binary, b'5678')]), expected='GLB_CHUNK_ORDER')
            case('late_bin.glb', glb([(js, minimal_json), (extra, b'1234'), (binary, b'5678')]), expected='GLB_CHUNK_ORDER')
            case('unaligned.glb', glb([(js, b'{} ')]), expected='GLB_CHUNK_BOUNDS')
            case('unsigned_length.glb', valid[:12] + struct.pack('<I', 0xfffffffc) + valid[16:], expected='GLB_CHUNK_BOUNDS')
            trailing = valid + b'1234'
            case('short_chunk_header.glb', trailing[:8] + struct.pack('<I', len(trailing)) + trailing[12:], expected='GLB_CHUNK_TRUNCATED')
            for size in range(len(valid)):
                case('truncate_%03d.glb' % size, valid[:size], expected='REASON_CODE=GLB_')

            def chunk(kind, data):
                return dict(type=kind, schema=1, flags=0, data=data, name_off=0)

            chunks = [chunk(b'MANI', bytes(28)), chunk(b'SCNE', bytes(4)),
                      chunk(b'GLB ', valid), chunk(b'DEPS', bytes(4))]
            base = package.write_package(chunks, b'\x00')
            case('valid.slpk', base, 'package')
            case('no_deps.slpk', package.write_package(chunks[:3], b'\x00'), 'package')
            mutations = [
                ('version', package.patch_header(base, version=0), 'ERR_UNSUPPORTED_VERSION'),
                ('negative_count', package.patch_header(base, n_chunks=0xffffffff), 'ERR_TRUNCATED'),
                ('pool_negative', package.patch_header(base, sp_size=0xffffffffffffffff), 'STRING_POOL_BOUNDS'),
                ('pool_overflow', package.patch_header(base, sp_off=0x7fffffffffffffff, sp_size=100), 'STRING_POOL_BOUNDS'),
                ('header_alias', package.patch_chunk(base, 0, offset=0), 'CHUNK_METADATA_OVERLAP'),
                ('pool_alias', package.patch_chunk(base, 1, offset=struct.unpack_from('<Q', base, 24)[0], csize=1, usize=1), 'CHUNK_METADATA_OVERLAP'),
                ('span_alias', package.patch_chunk(base, 1, offset=struct.unpack_from('<I', base, 72)[0]), 'CHUNK_PAYLOAD_OVERLAP'),
                ('size_mismatch', package.patch_chunk(base, 0, usize=29), 'CHUNK_SIZE_MISMATCH'),
                ('deps_schema', package.patch_chunk(base, 3, schema=2), 'DEPENDENCY_SCHEMA_UNSUPPORTED'),
            ]
            for name, payload, reason in mutations:
                case(name + '.slpk', payload, 'package', reason)
            case('unresolved_deps.slpk', package.write_package(chunks[:3] + [chunk(b'DEPS', struct.pack('<I', 1))], b'\x00'), 'package', 'DEPENDENCY_SCHEMA_UNSUPPORTED')
            case('duplicate_glb.slpk', package.write_package(chunks + [chunks[2]], b'\x00'), 'package', 'GLB_DEPENDENCY_CHUNKS_AMBIGUOUS')
            case('duplicate_deps.slpk', package.write_package(chunks + [chunks[3]], b'\x00'), 'package', 'GLB_DEPENDENCY_CHUNKS_AMBIGUOUS')
            # Exact source-tree asset path, not a historical capture or synthetic proof substitute.
            real = ROOT / 'apps/engine/src/main/assets/solum/f5e_sample_cooked_scene.slpk'
            case('existing_cooked.slpk', real.read_bytes(), 'package')
            (work / 'cases.tsv').write_text('\n'.join('\t'.join(row) for row in cases))
            harness = work / 'PackageValidationCheck.java'
            harness.write_text(HARNESS)
            android = Path('/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar')
            build = subprocess.run(['javac', '-J-Xmx160m', '-source', '11', '-target', '11',
                '-proc:none', '-cp', str(android), '-d', str(work), *map(str, sources), str(harness)],
                capture_output=True, text=True, timeout=60)
            if build.returncode:
                raise RuntimeError(build.stderr)
            result = subprocess.run(['java', '-Xmx128m', '-cp', str(work),
                'com.solum.engine.PackageValidationCheck', str(work)], capture_output=True,
                text=True, timeout=30)
            (OUT / 'package_validation.log').write_text(result.stdout + result.stderr)
            if result.returncode:
                raise RuntimeError(result.stderr)
            print(result.stdout, end='')
            route = sources[1].read_text()
            assert route.count('reader.readValidatedGlb()') == 2
            report.update(stage='PASS', checks=len(cases),
                route_binding='BOTH_EXISTING_EXTRACTION_PATHS_SOURCE_CHECKED',
                source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in sources})
    except Exception as error:
        report.update(stage='FAIL', REASON_CODE=type(error).__name__, INPUT_STATE='package_fixtures',
            EXPECTED='all_valid_and_malformed_cases_classified', ACTUAL=str(error),
            ACTION_TAKEN='KEEP_EXISTING_APK_AND_SOURCE_ASSETS')
        raise
    finally:
        (OUT / 'package_receipt.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
