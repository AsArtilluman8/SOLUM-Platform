#!/usr/bin/env python3
"""Isolated post-specialization compiler probe, not a production material policy."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import time
from pathlib import Path


def fnv(data):
    h = 14695981039346656037
    for b in data:
        h = ((h ^ b) * 1099511628211) & ((1 << 64) - 1)
    return h


def run(*args):
    return subprocess.check_output(args, text=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--surface-only', action='store_true')
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for source in sorted(a.input.glob('*.source.spv')):
        data = source.read_bytes()
        text = run('spirv-dis', str(source))
        if a.surface_only:
            # Existing Filament surface-varying ABI: current world position and
            # world normal. Exclude fullscreen cloud/post/depth-only programs;
            # admission is structural, not an asset or material name allowlist.
            locations = dict((int(loc), ident) for ident, loc in re.findall(
                r'OpDecorate\s+(%\w+)\s+Location\s+(\d+)', text))
            surface = all(loc in locations and re.search(
                re.escape(locations[loc]) + r'\s*=\s*OpVariable\s+%\w+\s+Input\b', text)
                for loc in (6, 7))
            if not surface or not re.search(r'OpDecorate\s+%\w+\s+DescriptorSet\s+2\b', text):
                rows.append(dict(source=str(source), status='SOURCE_OUTSIDE_SURFACE_CONTRACT'))
                continue
        # Filament replaces specialization leaves but leaves OpSpecConstantOp
        # expressions whose operands are now ordinary constants. Those are exactly
        # foldable, not unknown specialization inputs. Never freeze a remaining leaf.
        if re.search(r'\bOpSpecConstant(?:True|False|Composite)?\s', text):
            rows.append(dict(source=str(source), status='SOURCE_UNFROZEN_SPECIALIZATION'))
            continue
        ident = f'{fnv(data):016x}'
        if ident != source.name.split('.')[0]:
            raise ValueError('SOURCE_ID_MISMATCH:' + str(source))
        target = a.output / (ident + '.optimized.spv')
        start = time.monotonic()
        run('spirv-val', '--target-env', 'vulkan1.1', str(source))
        run('spirv-opt', '--target-env=vulkan1.1', '--fold-spec-const-op-composite',
            '-O', str(source), '-o', str(target))
        run('spirv-val', '--target-env', 'vulkan1.1', str(target))
        optimized = target.read_bytes()
        after = run('spirv-dis', str(target))
        # Only compiler semantics-preserving optimization: no relaxed precision injection,
        # sample/loop budget change, texture replacement, or changed specialization values.
        (a.output / (ident + '.probe')).write_bytes(
            struct.pack('<QQQQ', fnv(data), fnv(optimized), len(data), len(optimized)) + optimized)
        rows.append(dict(source=str(source), name=source.with_name(ident+'.name.txt').read_text(),
            sourceId=ident, sourceSha256=hashlib.sha256(data).hexdigest(),
            candidateSha256=hashlib.sha256(optimized).hexdigest(),
            sourceBytes=len(data), candidateBytes=len(optimized),
            sourceInstructions=len(re.findall(r'\bOp\w+', text)),
            candidateInstructions=len(re.findall(r'\bOp\w+', after)),
            preparationSeconds=time.monotonic()-start, status='VALIDATED_PROBE_ONLY'))
    result = dict(schema='solum.post_specialized_program_probe/v1',
        mechanism='OFFLINE_OPTIMIZE_EXACT_POST_SPECIALIZATION_PROGRAM',
        optimizer=run('spirv-opt', '--version').strip(), programs=rows,
        physicalPerformance='NOT_RUN', sceneQuality='NOT_RUN',
        runtimePreparation=False, productionDefault=False)
    (a.output/'preparation.json').write_text(json.dumps(result, indent=2)+'\n')
    for r in rows:
        print(r.get('name', r['source']), r['status'], r.get('sourceInstructions'),
              r.get('candidateInstructions'), flush=True)


if __name__ == '__main__':
    main()
