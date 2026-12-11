#!/usr/bin/env python3
"""Compare java_dump.txt and cpp_dump.txt of the environment parity run.
Exact for ints, strings, booleans, enums, sizes and NaN/Inf. Floats/doubles may differ by at most ULP_MAX ulp:
the host JVM's Math.sin/cos/exp/log/pow/cbrt are HotSpot intrinsics that differ from bionic libm by 1 ulp in
4-10% of calls (measured: tools/orrery/parity/LibmProbe.java), whereas Android's java.lang.Math calls bionic
libm itself — the same functions the C++ port uses on device. Such lines are counted as a separate class.
usage: diff_env_dump.py <dir> [shown]"""
import itertools, struct, sys, collections
ULP_MAX = 16

def ulp(x, y):
    kind = x[0]
    if kind == 'f':
        a, b = int(x[1:], 16), int(y[1:], 16)
        fa, fb = struct.unpack('<f', struct.pack('<I', a))[0], struct.unpack('<f', struct.pack('<I', b))[0]
        bits = 32
    else:
        a, b = int(x[1:], 16), int(y[1:], 16)
        fa, fb = struct.unpack('<d', struct.pack('<Q', a))[0], struct.unpack('<d', struct.pack('<Q', b))[0]
        bits = 64
    if fa != fa or fb != fb or fa in (float('inf'), float('-inf')) or fb in (float('inf'), float('-inf')):
        return None
    def ordered(v):  # map sign-magnitude bits to a monotonic integer line
        return v if v < (1 << (bits - 1)) else (1 << (bits - 1)) - v
    return abs(ordered(a) - ordered(b))

d = sys.argv[1]
shown = int(sys.argv[2]) if len(sys.argv) > 2 else 30
a = open(d + '/java_dump.txt').read().split('\n'); b = open(d + '/cpp_dump.txt').read().split('\n')
step = None; hard = 0; soft = 0; maxulp = 0; first = collections.OrderedDict(); hard_steps = set()
for x, y in itertools.zip_longest(a, b):
    if x and x.startswith('STEP'): step = x
    if x == y: continue
    px, py = (x or '').split('\t'), (y or '').split('\t')
    if len(px) == 2 and len(py) == 2 and px[0] == py[0] and px[1][:1] == py[1][:1] and px[1][:1] in 'fd':
        u = ulp(px[1], py[1])
        if u is not None and u <= ULP_MAX:
            soft += 1; maxulp = max(maxulp, u); continue
    hard += 1; hard_steps.add(step)
    key = px[0]
    if key not in first: first[key] = (step, x, y)
nsteps = sum(1 for x in a if x.startswith('STEP'))
print(f"{'PASS' if hard == 0 else 'FAIL'} environment controller parity: {nsteps} steps, {len(a)} values, exact {len(a) - hard - soft}, "
      f"libm-ulp class {soft} (max {maxulp} ulp), hard mismatches {hard} in {len(hard_steps)} steps")
for k, (st, x, y) in list(first.items())[:shown]:
    print(f"  {st} | java {x} | cpp {y}")
sys.exit(1 if hard else 0)
