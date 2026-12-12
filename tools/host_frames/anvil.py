#!/usr/bin/env python3
"""Anvil geometry goldens and same-host CPU A/B benchmark."""
import argparse
import ctypes as C
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXAMPLES = ROOT / 'tools/creator_core/examples'
sys.path[:0] = [str(EXAMPLES.parent), str(ROOT / 'tools/ue_asset_tool/src')]
from check_anvil_mesh_recipe import CASES, recipe
from ueassettool.map import quaternion_rotate

DEFAULT_REF = '/srv/solum/reference/p63-work/anvil_3d_20261121'
GOLDEN = HERE / 'anvil_golden'
FRAME_LIMIT = 0.005  # fraction of pixels differing by more than 8/255 in any RGB channel
SIZE = (640, 272)


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def inputs(ref, out, substitution):
    scenes = dict(arch=ref/'architecture_01/facade.anvil.scene.json',
                  props=ref/'props_01/lantern.anvil.scene.json',
                  bistro=ref/'claude_level_design_01/stage2/restaurant/bistro_r01.anvil.json')
    if substitution:
        scenes['arch'] = substitution
    stack = load(EXAMPLES/'modifier_stack.json')
    stack['modifiers'].append(dict(kind='weld', distance=0.0001))
    crate = CASES['crate']
    recipes = dict(CASES, modifier_stack=stack, cut_cap=load(EXAMPLES/'cut_cap.json'),
                   panel=recipe(crate['base'], [dict(op='inset', faces=dict(indices=[0]), amount=.04),
                         dict(op='subdivide', levels=1), dict(op='weld', distance=.0001)]))
    cases = {k: ('scene', v) for k, v in scenes.items()}
    for name, value in recipes.items():
        path = out/f'{name}.recipe.json'
        save(path, value)
        cases[name] = ('recipe', path)
    return cases


def native(exe, name, case, out, count):
    out.mkdir(exist_ok=True)
    mode, src = case
    stat, mesh = (out/f'{name}.{ext}.json' for ext in ('metrics', 'mesh'))
    subprocess.run([exe.resolve(), mode, src.resolve(), str(count), stat, mesh], check=True, timeout=60)
    return load(stat)


def restaurant_data(ref):
    source = ref/'claude_level_design_01/rebuild'
    yp = ref/'gothic_street_01/ue_yellow_parrot_01'
    rows = load(yp/'batch/placement.json')['rows']
    basis = np.array([[0., 1., 0.], [0., 0., 1.], [-1., 0., 0.]])
    cache, instances = {}, []
    for i, row in enumerate(rows):
        name = row['mesh'].rsplit('/', 1)[-1]
        path = source/'auto'/f'{name}.npy'
        if not path.is_file():
            continue  # original v1 has known missing objects; validate the assembled count below
        if name not in cache:
            cache[name] = np.load(path, allow_pickle=False)
        x = row['xform']
        r = np.array([quaternion_rotate(x['quaternion'], v) for v in np.eye(3)]).T
        instances.append((cache[name], basis @ r @ np.diag(x['scale']) @ basis.T,
                          basis @ np.asarray(x['translation']) * .01, i))
    expected = load(source/'scene_metrics.json')
    if len(cache) != expected['meshes_rebuilt'] or sum(len(a) for a, *_ in instances) != expected['triangles']:
        raise ValueError('incomplete restaurant v1 fixture')
    if (expected['meshes_rebuilt'], expected['triangles']) != (46, 594132):
        raise ValueError('wrong restaurant v1 fixture')
    camera = load(yp/'vulkan_66/device_receipt.json')['frames']['CineCam_Shot1']['camera']
    return instances, camera


def restaurant(instances):
    return (np.concatenate([a @ r.T + t for a, r, t, _ in instances], dtype=np.float32),
            np.concatenate([np.full(len(a), i, dtype=np.int32) for a, _, _, i in instances]))


def mesh(path):
    triangles, ids = [], []
    for i, obj in enumerate(load(path)['objects']):
        points = np.asarray(obj['points'], dtype=np.float32)
        idx = np.asarray(obj['triangles'], dtype=np.int32)
        triangles.append(points[idx[:, :3]])
        # Recipe groups are visible as a palette on the exported single object.
        ids.append(np.full(len(idx), i, dtype=np.int32) if 'id' in obj else idx[:, 3].copy())
    return np.concatenate(triangles), np.concatenate(ids)


CAMERAS = {
    'modifier_stack': ((8, 5, 9), (2, 0, 1), (0, 1, 0), 54),
    'chair': ((1.8, 1.6, 2.4), (0, .45, 0), (0, 1, 0), 47),
    'cut_cap': ((1.5, 1.35, 2.2), (0, .35, 0), (0, 1, 0), 48),
    'arch': ((10, 6, 14), (0, 2, 0), (0, 1, 0), 55),
    'props': ((3.1, 2.5, 5.5), (-.21, 1.47, .23), (0, 1, 0), 49),
    'bistro': ((16.5, 13.5, -6.5), (6, 0, 4), (0, 1, 0), 55),
}


def render(lib, tris, ids, camera, dst):
    lib.raster.argtypes = [C.c_void_p]*2 + [C.c_int64, C.c_void_p] + [C.c_double]*5 + [C.c_int]*2 + [C.c_void_p]*3
    lib.raster.restype = C.c_int
    eye, target, up, hfov = camera
    eye = np.asarray(eye, dtype=np.float64)
    direction = np.array(target) - eye
    direction /= np.linalg.norm(direction)
    right = np.cross(direction, up)
    right /= np.linalg.norm(right)
    view = np.eye(4)
    view[:3, :3] = [right, np.cross(right, direction), -direction]
    view[:3, 3] = -view[:3, :3] @ eye
    w, h = SIZE
    focal = w / (2 * math.tan(math.radians(hfov)/2))
    depth, visible, normals = (np.empty((h,w), np.float32), np.empty((h,w), np.int32), np.empty((h,w,3), np.float32))
    tris = np.ascontiguousarray(tris, dtype=np.float32)
    if not np.isfinite(tris).all():
        raise ValueError(f'nonfinite frame geometry: {dst}')
    lib.raster(tris.ctypes.data, ids.ctypes.data, len(tris), view.ctypes.data, focal, focal, w/2, h/2,
               .05, w, h, depth.ctypes.data, visible.ctypes.data, normals.ctypes.data)
    light = np.array([.3, .8, .5]); light /= np.linalg.norm(light)
    lit = (.27 + .73*np.maximum(0, normals @ light))[..., None]
    palette = np.array([[219, 194, 157], [165, 181, 177], [173, 151, 129], [215, 206, 190]])
    rgb = np.where((visible >= 0)[..., None], lit * palette[visible % len(palette)], [24, 27, 33])
    if not (visible >= 0).any():
        raise ValueError(f'empty frame: {dst}')
    Image.fromarray(rgb.astype(np.uint8)).save(dst)


def compare_frame(actual, baseline):
    with Image.open(actual) as a, Image.open(baseline) as b:
        if a.size != SIZE or a.size != b.size:
            raise ValueError(f'frame size mismatch: {actual}')
        delta = np.abs(np.asarray(a.convert('RGB'), dtype=np.int16) - np.asarray(b.convert('RGB'), dtype=np.int16))
    return float(np.mean(delta.max(axis=2) > 8))


def compare_metrics(pairs):
    result, failures = {}, []
    names = set(pairs[0][0])
    if any(set(a) != names or set(b) != names for a, b in pairs):
        raise ValueError('benchmark case mismatch')
    for name in pairs[0][0]:
        stages = set(pairs[0][0][name])
        if any(set(a[name]) != stages or set(b[name]) != stages for a, b in pairs):
            raise ValueError(f'benchmark stage mismatch: {name}')
        timings = {}
        result[name] = timings
        for stage in pairs[0][0][name]:
            aa, bb = zip(*[(a[name][stage], b[name][stage]) for a,b in pairs])
            ratios = [a['cpu_ns']/b['cpu_ns'] for a, b in zip(aa, bb)]
            ratio = statistics.median(ratios)
            confirmed = sum(r > 1.10 for r in ratios)
            timings[stage] = dict(candidate=aa[-1] | dict(cpu_ns=statistics.median(v['cpu_ns'] for v in aa)),
                                  baseline=bb[-1] | dict(cpu_ns=statistics.median(v['cpu_ns'] for v in bb)),
                                  cpu_ratio=ratio, pairs_over_10_percent=confirmed, pairs=len(ratios),
                                  triangles_delta=aa[-1]['triangles']-bb[-1]['triangles'],
                                  payload_bytes_delta=aa[-1]['payload_bytes']-bb[-1]['payload_bytes'])
            if confirmed >= math.ceil(.8 * len(ratios)):
                failures.append(f'performance/{name}/{stage}')
    return result, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'_work/anvil-bench')
    parser.add_argument('--reference', type=Path, default=Path(os.environ.get('SOLUM_ANVIL_REFERENCE', DEFAULT_REF)))
    parser.add_argument('--baseline-native', type=Path, help='same toolchain, built against accepted engine headers')
    parser.add_argument('--golden', type=Path, default=GOLDEN)
    parser.add_argument('--capture', action='store_true', help='write new frames to --out only, never update goldens')
    parser.add_argument('--arch-document', type=Path, help='override the candidate arch (negative test)')
    parser.add_argument('--self-test', action='store_true', help='check that a model substitution exits with a frame regression')
    args = parser.parse_args()
    if args.capture and (args.self_test or args.out.resolve() == args.golden.resolve()):
        parser.error('capture requires a separate output directory and cannot run self-test')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    candidate = out/'native'
    report = dict(schema='solum.anvil.benchmark/v1', status='error', failures=[], frames={})
    try:
        cases = inputs(args.reference, out, args.arch_document)
        report['input_sha256'] = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, (_,path) in cases.items()}
        instances, raw_camera = restaurant_data(args.reference)
        restaurant_camera = (raw_camera[:3], raw_camera[3:6], raw_camera[6:9], raw_camera[9])
        lib = C.CDLL(str(out/'raster.so'))
        ns = []
        for _ in range(3):
            start = time.thread_time_ns()
            tris, ids = restaurant(instances)
            ns.append(time.thread_time_ns()-start)
        baked = {'scene/assemble_baked': dict(cpu_ns=statistics.median(ns),
                 triangles=len(tris), payload_bytes=tris.nbytes+ids.nbytes)}
        trials = 5 if args.baseline_native else 1
        pairs = [({}, {}) for _ in range(trials)]
        affinity = os.sched_getaffinity(0)
        os.sched_setaffinity(0, {min(affinity)})
        try:
            for name, case in cases.items():
                for trial, (actual, baseline) in enumerate(pairs):
                    runs = [(candidate, out/'candidate', actual)]
                    if args.baseline_native:
                        runs.append((args.baseline_native, out/'baseline', baseline))
                    for exe, folder, batch in runs[::(-1 if trial % 2 else 1)]:
                        batch[name] = native(exe, name, case, folder, 31)
                    if not args.baseline_native:
                        baseline[name] = actual[name]
        finally:
            os.sched_setaffinity(0, affinity)
        report['timings'], failures = compare_metrics(pairs)
        report['timings']['restaurant_v1'] = {name: dict(candidate=value, note='baked reference; not timed A/B')
                                              for name, value in baked.items()}
        report['baseline'] = 'same-host A/B' if args.baseline_native else 'self (timing gate disabled)'
        if args.baseline_native:
            report['failures'].extend(failures)
        for name, camera in dict(CAMERAS, restaurant_v1=restaurant_camera).items():
            actual = out/f'{name}.png'
            data = (tris, ids) if name == 'restaurant_v1' else mesh(out/'candidate'/f'{name}.mesh.json')
            render(lib, *data, camera, actual)
            if not args.capture:
                delta = compare_frame(actual, args.golden/actual.name)
                report['frames'][name] = dict(changed_fraction=delta, limit=FRAME_LIMIT)
                if delta > FRAME_LIMIT:
                    report['failures'].append(f'frame/{name}')
        report['status'] = 'regression' if report['failures'] else 'captured' if args.capture else 'pass'
        if args.self_test and report['status'] == 'pass':
            report['self_test'] = self_test(args, out, cases['arch'][1])
    except (OSError, TypeError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
        report.update(status='error', error=str(e))
        print(e, file=sys.stderr)
    save(out/'report.json', report)
    print(out/'report.json', report['status'], *report['failures'])
    return {'pass': 0, 'captured': 0, 'regression': 1, 'error': 2}[report['status']]


def self_test(args, out, arch):
    # Keep vertex/triangle counts and camera unchanged; shift the arch model.
    mutated = load(arch)
    for entity in mutated['entities']:
        entity['origin'][0] += 2
    folder = out/'negative'
    folder.mkdir(exist_ok=True)
    path = folder/'substituted.anvil.json'
    save(path, mutated)
    for name in ('native', 'raster.so'):
        (folder/name).unlink(missing_ok=True)
        (folder/name).symlink_to(out/name)
    proc = subprocess.run([sys.executable, __file__, '--out', folder, '--reference', args.reference,
                           '--golden', args.golden, '--arch-document', path], timeout=180)
    negative = load(folder/'report.json')
    if proc.returncode != 1 or negative['failures'] != ['frame/arch']:
        raise RuntimeError(f'model substitution did not fail the golden gate: {negative["failures"]}')
    def synthetic(a):
        def row(ns):
            return {'probe': {'operation': dict(cpu_ns=ns, triangles=1, payload_bytes=40)}}
        return compare_metrics([(row(ns), row(100)) for ns in a])[1]

    if synthetic([110] * 5) or synthetic([100, 111, 111, 111, 111]) != ['performance/probe/operation']:
        raise RuntimeError('timing gate did not discriminate 10% from repeated 11% slowdown')
    return dict(substituted_model=negative['failures'][0], slowdown_probe_ratio=1.11)


if __name__ == '__main__':
    sys.exit(main())
