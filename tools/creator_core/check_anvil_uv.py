#!/usr/bin/env python3
"""Host gate. Adapter reads one recipe on stdin and returns JSON with flat
positions, indices and normalized uv0Corners (two scalars per index).
Pass --fuzz with the stage-one JSON array of recipes and --unwrap COMMAND ... last.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess

from check_anvil_mesh_recipe import CASES

# Per triangle, not averages: a small visible face must not disappear in a mean.
# Limit directional blur to 2:1, and linear texel density variation to less
# than one mip level across the mesh. Shared edges are legal; shared interiors
# would alias baked details even if just one pair of triangles is affected.
LIMITS = dict(stretch=2.0, density_ratio=1.5, overlap_pairs=0)


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def overlaps(a, b):
    # Separating axes of both triangles. Project relative to each edge origin
    # to avoid cancellation; ignore contact within 1e-12 of a unit atlas.
    for tri in (a, b):
        for i, p in enumerate(tri):
            x, y = sub(tri[i-1], p)
            n = (-y, x)
            u = [dot(n, sub(q, p)) for q in a]
            v = [dot(n, sub(q, p)) for q in b]
            if min(max(u), max(v)) - max(min(u), min(v)) <= 1e-12*math.hypot(x, y):
                return False
    return True


def audit(mesh):
    pos, idx, uv = (mesh[k] for k in ('positions', 'indices', 'uv0Corners'))
    if (not idx or len(idx)%3 or len(pos)%3 or len(uv) != 2*len(idx)
            or not all(type(i) is int and 0 <= i < len(pos)//3 for i in idx)
            or not all(math.isfinite(x) for x in pos)
            or not all(0 <= x <= 1 for x in uv)):
        raise ValueError('invalid mesh or UV bounds')
    boxes, densities, stretches = [], [], []
    for k in range(0, len(idx), 3):
        p, q, r = (pos[3*i:3*i+3] for i in idx[k:k+3])
        t = [uv[i:i+2] for i in range(2*k, 2*k+6, 2)]
        e, f = sub(q, p), sub(r, p)
        u, v = sub(t[1], t[0]), sub(t[2], t[0])
        area = math.hypot(*(e[i-1]*f[i]-e[i]*f[i-1] for i in range(3)))
        mapped = abs(u[0]*v[1]-u[1]*v[0])
        if not area or not mapped:
            raise ValueError(f'degenerate triangle {k//3}')
        densities.append(math.sqrt(mapped/area))
        # trace(J^T J)/abs(det J) = condition number + its reciprocal.
        h = (dot(f,f)*dot(u,u)+dot(e,e)*dot(v,v)-2*dot(e,f)*dot(u,v))/(2*area*mapped)
        stretch = h + math.sqrt(max(0, h*h-1))
        if not math.isfinite(stretch) or stretch < 0.99999:
            raise ValueError('unstable Jacobian')
        stretches.append(max(1, stretch))
        x, y = zip(*t)
        boxes.append((min(x), max(x), min(y), max(y), t))
    active = []
    pairs = 0
    for box in sorted(boxes):
        left, _, low, high, tri = box
        active = [b for b in active if b[1] > left]
        pairs += sum(overlaps(tri, b[4]) for b in active if low < b[3] and high > b[2])
        active.append(box)
    ratio = max(densities)/min(densities)
    if not math.isfinite(ratio):
        raise ValueError('invalid density')
    metrics = dict(stretch=max(stretches), density_ratio=ratio, overlap_pairs=pairs)
    return dict(metrics, triangles=len(idx)//3, failed=[k for k in LIMITS if metrics[k] > LIMITS[k]])


def self_test():
    mesh = dict(positions=[0,0,0, 1,0,0, 1,1,0, 0,1,0], indices=[0,1,2, 0,2,3])
    for expected, corners in [
        ([], [0,0,1,0,1,1, 0,0,1,1,0,1]),
        (['stretch'], [0,0,1,0,1,.25, 0,0,1,.25,0,.25]),
        (['density_ratio'], [0,0,1,0,1,1, 0,.75,.25,1,0,1]),
        (['overlap_pairs'], [0,0,1,0,1,1, 0,0,1,1,1,0]),
    ]:
        result = audit(dict(mesh, uv0Corners=corners))
        if result['failed'] != expected:
            raise AssertionError(result)
    print(json.dumps(dict(self_test='pass', limits=LIMITS)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--fuzz', type=Path)
    parser.add_argument('--unwrap', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    results = {}
    report = dict(limits=LIMITS, cases=results, passed=False)
    try:
        if not args.fuzz or not args.unwrap:
            raise ValueError('required: --fuzz FILE --unwrap COMMAND ...')
        fuzz = json.loads(args.fuzz.read_text())
        if not isinstance(fuzz, list) or not fuzz:
            raise ValueError('missing stage-one recipes')
        cases = dict(CASES)
        example = Path(__file__).with_name('examples')/'modifier_stack.json'
        cases[example.stem] = json.loads(example.read_text())
        cases.update((f'fuzz/{i}', r) for i, r in enumerate(fuzz))
        for name, recipe in cases.items():
            try:
                run = subprocess.run(args.unwrap, input=json.dumps(recipe), text=True,
                                     stdout=subprocess.PIPE, check=True, timeout=30)
                results[name] = audit(json.loads(run.stdout))
            except Exception as exc:
                results[name] = dict(failed=['execution'], error=str(exc))
        report['passed'] = all(not r['failed'] for r in results.values())
    except Exception as exc:
        report['error'] = str(exc)
    print(json.dumps(report, allow_nan=False))
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
