#!/usr/bin/env python3
"""Host gate. Adapter reads one recipe on stdin and returns JSON with flat
positions, indices and normalized uv0Corners (two scalars per index).
Adapters with split render vertices also return sourceVertices (original
vertex ID per render vertex) so shared edges can be reconstructed.
By default builds the engine adapter and generates a seeded stage-one corpus.
Use --fuzz FILE or --unwrap COMMAND ... last to override either.
"""
import argparse
import json
import math
from pathlib import Path
import random
import subprocess

from check_anvil_mesh_recipe import CASES, ROOT, recipe

# Per triangle, not averages: a small visible face must not disappear in a mean.
# Limit directional blur to 2:1, and linear texel density variation to less
# than one mip level across the mesh. Shared edges are legal; shared interiors
# would alias baked details even if just one pair of triangles is affected.
LIMITS = dict(stretch=2.0, density_ratio=1.5, overlap_pairs=0)
ATLAS_PIXELS = 1024
# A 4-texel gap leaves 2 texels of dilation on either side at bake resolution.
# At least one fifth of the atlas should carry surface data even for thin,
# heavily subdivided pieces with padded seams. At most two charts per three
# triangles leaves room for hard bevels while rejecting a per-triangle atlas.
MINIMUMS = dict(fill=0.20, gap_texels=4 - 1e-8)
LIMITS.update(charts_per_triangle=2/3)
SEED = 1797007609
FUZZ_COUNT = 48


def stage_one(seed):
    """Valid recipe families with varied aspect ratios, scales and topology."""
    rng = random.Random(seed)
    for i in range(FUZZ_COUNT):
        scale = 10 ** rng.uniform(-1.5, 1.5)
        x, y, z = [scale * rng.uniform(.25, 2) for _ in range(3)]
        center = [rng.uniform(-1, 1) * scale for _ in range(3)]
        box = dict(primitive='box', size=[x, y, z], center=center)
        top = dict(normal=[0, 1, 0])
        family = i % 6
        if family == 0:
            yield recipe(box, [dict(op='loop_cut', axis=0, at=center[0] + x*rng.uniform(-.45, .45)),
                               dict(op='extrude', faces=top, distance=y*rng.uniform(.05, .8), individual=False)])
        elif family == 1:
            yield recipe(box, [dict(op='bevel', edges=dict(min_angle=45),
                                    width=min(x, y, z)*rng.uniform(.02, .15), segments=rng.randint(1, 4))])
        elif family == 2:
            cylinder = dict(primitive='cylinder', radius=x, height=y, segments=rng.randint(3, 32), base=center)
            yield recipe(cylinder, [], [dict(kind='subdivide', levels=rng.randint(1, 2))])
        elif family == 3:
            grid = dict(primitive='grid', size=[x, z], divisions=[rng.randint(1, 5), rng.randint(1, 5)], center=center)
            yield recipe(grid, [], [dict(kind='solidify', thickness=y*.1),
                                    dict(kind='array', count=rng.randint(2, 4), offset=[2*x, 0, 0])])
        elif family == 4:
            yield recipe(box, [dict(op='inset', faces=top, amount=min(x, z)*rng.uniform(.03, .15)),
                               dict(op='assign_group', faces=top, group=rng.randint(1, 63))])
        else:
            cutter = dict(primitive='cylinder', radius=min(x, z)*rng.uniform(.1, .4), height=2*y,
                          segments=rng.randint(6, 24), base=[center[0], center[1]-y, center[2]])
            yield recipe(box, [], [dict(kind='boolean', operation='difference', operand=cutter)])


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


def bounds(points):
    x, y = zip(*points)
    return min(x), max(x), min(y), max(y)


def box_gap(a, b):
    return math.hypot(max(0, a[0]-b[1], b[0]-a[1]), max(0, a[2]-b[3], b[2]-a[3]))


def cross2(a, b):
    return a[0]*b[1] - a[1]*b[0]


def segment_gap(a, b, c, d):
    ab, cd = sub(b, a), sub(d, c)
    # Proper intersections; endpoint and collinear contact are covered by
    # the point-to-segment distances below.
    if (cross2(ab, sub(c, a))*cross2(ab, sub(d, a)) < 0 and
            cross2(cd, sub(a, c))*cross2(cd, sub(b, c)) < 0):
        return 0.0

    def distance(p, q, edge):
        delta = sub(p, q)
        t = min(1, max(0, dot(delta, edge)/dot(edge, edge)))
        return math.hypot(*(x-t*y for x, y in zip(delta, edge)))

    return min(distance(a, c, cd), distance(b, c, cd),
               distance(c, a, ab), distance(d, a, ab))


def islands(idx, uv, topology):
    count = len(idx)//3
    parent = list(range(count))
    edges = {}

    def root(t):
        while t != parent[t]:
            parent[t] = parent[parent[t]]
            t = parent[t]
        return t

    for k in range(0, len(idx), 3):
        for j in range(3):
            a, b = k+j, k+(j+1)%3
            if topology[idx[a]] > topology[idx[b]]:
                a, b = b, a
            key = topology[idx[a]], topology[idx[b]]
            edge = k//3, tuple(uv[2*a:2*a+2]), tuple(uv[2*b:2*b+2])
            edges.setdefault(key, []).append(edge)
    boundary = []
    for uses in edges.values():
        if len(uses) == 2 and uses[0][1:] == uses[1][1:]:
            parent[root(uses[0][0])] = root(uses[1][0])
        else:
            boundary.extend(uses)
    groups = {root(i): [] for i in range(count)}
    if len(groups) == 1:
        return 1, None
    for t, a, b in boundary:
        groups[root(t)].append((bounds((a, b)), a, b))
    charts = [(bounds(p for _, a, b in g for p in (a, b)), g) for g in groups.values()]
    # Measure edge-to-edge separation, not distance between chart centers.
    # Bounds are only used to skip pairs that cannot improve the minimum.
    best = math.sqrt(2)
    charts.sort(key=lambda c: c[0][0])
    for i, (box, segments) in enumerate(charts):
        for j in range(i+1, len(charts)):
            other, candidates = charts[j]
            if other[0]-box[1] >= best:
                break
            if box_gap(box, other) >= best:
                continue
            for bound, a, b in segments:
                if box_gap(bound, other) < best:
                    for target, c, d in candidates:
                        if box_gap(bound, target) < best:
                            best = min(best, segment_gap(a, b, c, d))
    return len(groups), best*ATLAS_PIXELS


def audit(mesh):
    pos, idx, uv = (mesh[k] for k in ('positions', 'indices', 'uv0Corners'))
    if (not idx or len(idx)%3 or len(pos)%3 or len(uv) != 2*len(idx)
            or not all(type(i) is int and 0 <= i < len(pos)//3 for i in idx)
            or not all(math.isfinite(x) for x in pos)
            or not all(0 <= x <= 1 for x in uv)):
        raise ValueError('invalid mesh or UV bounds')
    topology = mesh.get('sourceVertices', list(range(len(pos)//3)))
    if (len(topology) != len(pos)//3 or
            not all(type(v) is int and v >= 0 for v in topology)):
        raise ValueError('invalid source vertex IDs')
    boxes, densities, stretches = [], [], []
    fill = 0.0
    for k in range(0, len(idx), 3):
        p, q, r = (pos[3*i:3*i+3] for i in idx[k:k+3])
        t = [uv[i:i+2] for i in range(2*k, 2*k+6, 2)]
        e, f = sub(q, p), sub(r, p)
        u, v = sub(t[1], t[0]), sub(t[2], t[0])
        area = math.hypot(*(e[i-1]*f[i]-e[i]*f[i-1] for i in range(3)))
        mapped = abs(u[0]*v[1]-u[1]*v[0])
        if not area or not mapped:
            raise ValueError(f'degenerate triangle {k//3}')
        fill += mapped/2
        densities.append(math.sqrt(mapped/area))
        # trace(J^T J)/abs(det J) = condition number + its reciprocal.
        # Build J in an orthonormal surface basis to avoid cancellation in
        # the Gram-matrix formula on narrow triangles from Boolean cuts.
        edge = math.hypot(*e)
        along = dot(e, f)/edge
        across = area/edge
        j0 = tuple(x/edge for x in u)
        j1 = tuple((y-along*x)/across for x, y in zip(j0, v))
        h = (dot(j0, j0) + dot(j1, j1))/(2*(mapped/area))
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
    charts, gap = islands(idx, uv, topology)
    if pairs and gap is not None:
        gap = 0.0  # Intersecting islands have no usable padding.
    metrics.update(charts_per_triangle=charts/(len(idx)//3), fill=fill, gap_texels=gap)
    failed = [k for k, limit in LIMITS.items() if metrics[k] > limit]
    failed += [k for k, limit in MINIMUMS.items() if metrics[k] is not None and metrics[k] < limit]
    return dict(metrics, triangles=len(idx)//3, charts=charts, failed=failed)


def self_test():
    mesh = dict(positions=[0,0,0, 1,0,0, 1,1,0, 0,1,0], indices=[0,1,2, 0,2,3])
    for expected, corners in [
        ([], [0,0,1,0,1,1, 0,0,1,1,0,1]),
        (['stretch'], [0,0,1,0,1,.25, 0,0,1,.25,0,.25]),
        (['density_ratio'], [0,0,1,0,1,1, 0,.75,.25,1,0,1]),
        (['overlap_pairs'], [0,0,1,0,1,1, 0,0,1,1,1,0]),
    ]:
        result = audit(dict(mesh, uv0Corners=corners))
        if [k for k in result['failed'] if k in ('stretch', 'density_ratio', 'overlap_pairs')] != expected:
            raise AssertionError(result)
    # Split render vertices must still form one island when their UVs agree.
    split = dict(positions=[0,0,0, 1,0,0, 1,1,0, 0,0,0, 1,1,0, 0,1,0],
                 indices=list(range(6)), sourceVertices=[0,1,2,0,2,3])
    joined = audit(dict(split, uv0Corners=[0,0,1,0,1,1, 0,0,1,1,0,1]))
    assert joined['charts'] == 1 and joined['gap_texels'] is None and not joined['failed'], joined
    # Isometric, disjoint, but one triangle per chart, too small and too close.
    fragmented = audit(dict(split, uv0Corners=[0,0,.25,0,.25,.25, .251,0,.501,.25,.251,.25]))
    assert fragmented['failed'] == ['charts_per_triangle', 'fill', 'gap_texels'], fragmented
    assert math.isclose(fragmented['gap_texels'], 1.024), fragmented
    print(json.dumps(dict(self_test='pass', maximums=LIMITS, minimums=MINIMUMS)))


def error_detail(exc):
    if isinstance(exc, subprocess.CalledProcessError):
        return (exc.stderr or exc.stdout or str(exc)).strip()[-4000:]
    return str(exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--fuzz', type=Path)
    parser.add_argument('--seed', type=int, default=SEED)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--unwrap', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    results = {}
    report = dict(limits=LIMITS, minimums=MINIMUMS, atlas_pixels=ATLAS_PIXELS, cases=results, passed=False)
    try:
        fuzz = json.loads(args.fuzz.read_text()) if args.fuzz else list(stage_one(args.seed))
        if not isinstance(fuzz, list) or not fuzz:
            raise ValueError('missing stage-one recipes')
        cases = dict(CASES)
        for example in sorted(Path(__file__).with_name('examples').glob('*.json')):
            value = json.loads(example.read_text())
            if value.get('schema') == 'solum.anvil.mesh_recipe':
                cases[example.stem] = value
        report.update(seed=None if args.fuzz else args.seed, fuzz_count=len(fuzz), case_count=len(cases)+len(fuzz))
        cases.update((f'fuzz/{i}', r) for i, r in enumerate(fuzz))
        command = args.unwrap
        if command is None:
            subprocess.run(['bash', 'tools/creator_core/build_anvil_uv.sh'], cwd=ROOT, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=480)
            command = [str(ROOT / '_work/anvil-uv/unwrap')]
        if not command:
            raise ValueError('--unwrap needs an adapter command')
        for name, value in cases.items():
            try:
                run = subprocess.run(command, input=json.dumps(value), text=True,
                                     capture_output=True, check=True, timeout=30)
                results[name] = audit(json.loads(run.stdout))
            except Exception as exc:
                results[name] = dict(failed=['execution'], error=error_detail(exc), recipe=value)
            else:
                if results[name]['failed']:
                    results[name]['recipe'] = value
        report['passed'] = all(not r['failed'] for r in results.values())
    except Exception as exc:
        report['error'] = error_detail(exc)
    payload = json.dumps(report, allow_nan=False)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload + '\n')
    print(payload)
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
