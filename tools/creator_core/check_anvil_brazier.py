#!/usr/bin/env python3
"""Production asset from one Anvil recipe: a bronze brazier (tools/creator_core/examples/bronze_brazier.json).

One `solum.anvil.mesh_recipe`: a rib with rounded chamfers (bevel, 2 segments) -> array_path of 12 ribs around
the bowl -> Boolean union of bowl, lip flange, 4 legs, 4 feet, ash shelf -> Boolean difference of the hollow and
12 vent slots. Checks: MCP `anvil.mesh.eval` (stdio) agrees with the C++ helper run directly; mesh QA (closed,
exact Euler of 12 slots + 3 leg loops, stack QA from anvil_tools.mesh_checks, no degenerate triangles, unit normals,
full UV, stands on y=0, size); measure (eval_ms median of 5, helper process ms and peak RSS, triangles, GPU buffer
bytes); three headless views (CPU z-buffer, no screen) in one frame.

    python3 -B tools/creator_core/check_anvil_brazier.py [outdir]     (Manifold: check_anvil_brazier.sh deps)
"""
import json, os, statistics, subprocess, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MCP = ROOT / 'tools/mcp_server/solum_mcp_server.py'
RECIPE = ROOT / 'tools/creator_core/examples/bronze_brazier.json'
sys.path.insert(0, str(MCP.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import anvil_tools  # noqa: E402
from render_obj_clay import png, render  # noqa: E402

SLOTS, LEG_LOOPS = 12, 3          # 4 legs tie bowl and shelf: 4 - 1 independent loops
EULER = 2 - 2 * (SLOTS + LEG_LOOPS)
TRIANGLE_BUDGET = 20000           # one hero prop on the phone
BRONZE = (0.62, 0.40, 0.19)
fails = 0


def need(ok, what):
    global fails
    print(('PASS ' if ok else 'FAIL ') + what)
    fails += not ok
    return ok


def mcp(name, **arguments):
    req = dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=arguments))
    run = subprocess.run([sys.executable, str(MCP), 'serve-stdio'], input=json.dumps(req) + '\n',
                         capture_output=True, text=True, check=True, timeout=300)
    return json.loads(json.loads(run.stdout)['result']['content'][0]['text'])


def helper_run(native, recipe, with_mesh):
    """The same C++ helper the MCP tool runs, called directly so its own peak RSS can be read (wait4)."""
    body = json.dumps(dict(action='mesh_eval', recipe=recipe, with_mesh=with_mesh), separators=(',', ':')).encode()
    t0 = time.perf_counter()
    proc = subprocess.Popen([str(native)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    proc.stdin.write(body)
    proc.stdin.close()
    out = proc.stdout.read()
    _, status, usage = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    wall = (time.perf_counter() - t0) * 1000
    value = json.loads(out)
    if not value.get('accepted'):
        raise SystemExit(f'FAIL helper rejected the recipe: {value.get("reason")} at {value.get("at")}')
    return value['mesh_result'], wall, usage.ru_maxrss  # KiB on Linux


def view(mesh):
    """Anvil Y-up triangle payload -> renderer Z-up arrays."""
    v = np.array(mesh['positions'], float).reshape(-1, 3)
    n = np.array(mesh['normals'], float).reshape(-1, 3)
    f = np.array(mesh['indices'], np.int64).reshape(-1, 3)
    return v[:, [0, 2, 1]] * [1, -1, 1], n[:, [0, 2, 1]] * [1, -1, 1], f


def write_obj(mesh, path):
    v = np.array(mesh['positions'], float).reshape(-1, 3)
    n = np.array(mesh['normals'], float).reshape(-1, 3)
    uv = np.array(mesh['uv0'], float).reshape(-1, 2)
    f = np.array(mesh['indices'], np.int64).reshape(-1, 3) + 1
    with open(path, 'w') as out:
        out.write('# SOLUM Anvil bronze_brazier.json (Y up, metres)\n')
        out.writelines(f'v {a:.6f} {b:.6f} {c:.6f}\n' for a, b, c in v)
        out.writelines(f'vt {a:.6f} {b:.6f}\n' for a, b in uv)
        out.writelines(f'vn {a:.5f} {b:.5f} {c:.5f}\n' for a, b, c in n)
        out.writelines(f'f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n' for a, b, c in f)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'out/anvil_brazier')
    out.mkdir(parents=True, exist_ok=True)
    recipe = json.loads(RECIPE.read_text())
    if not need(bool(anvil_tools.manifold_inputs()[0]), 'Manifold Boolean backend present (_work/anvil-manifold)'):
        print('     run: bash tools/creator_core/check_anvil_brazier.sh deps')
        return 1
    os.environ.setdefault('SOLUM_ANVIL_COMPILE_TIMEOUT', '540')
    anvil_tools.CACHE.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        native = anvil_tools.helper()
    except ValueError as exc:
        log = anvil_tools.CACHE / 'compile_error.txt'
        print('FAIL C++ helper', exc, log.read_text(errors='replace')[-3000:] if log.is_file() else '')
        return 1
    print(f'PASS C++ helper ready ({time.perf_counter() - t0:.0f} s)')

    # 1. the recipe uses the full edit set: bevel op, path array, Boolean union and difference
    kinds = [m['kind'] for m in recipe['modifiers']]
    ops = [o['op'] for o in recipe['ops']]
    unions = sum(m.get('operation') == 'union' for m in recipe['modifiers'])
    cuts = sum(m.get('operation') == 'difference' for m in recipe['modifiers'])
    need(ops == ['bevel'] and kinds[0] == 'array_path' and recipe['modifiers'][0]['count'] == 12
         and unions == 11 and cuts == 1 + 6, f'recipe: bevel + array_path(12) + {unions} unions + {cuts} differences')

    # 2. MCP tool (agent route) and the direct helper must give the same model
    t0 = time.perf_counter()
    res = mcp('anvil.mesh.eval', recipe=recipe, with_mesh=False, dry_run=False)
    mcp_ms = (time.perf_counter() - t0) * 1000
    if not need(res['ok'], f'MCP anvil.mesh.eval accepted the recipe {res.get("errors")} '
                f'{(res.get("result") or {}).get("receipt", {}).get("LOCATION", "")}'):
        return 1
    via_mcp = res['result']['mesh_result']
    m, wall, rss = helper_run(native, recipe, True)
    mesh = m.pop('mesh')
    same = {k: (via_mcp[k], m[k]) for k in ('verts', 'faces', 'triangles', 'euler', 'closed') if via_mcp[k] != m[k]}
    need(not same and abs(via_mcp['volume_m3'] - m['volume_m3']) < 1e-12, f'MCP == direct helper {same or ""}')
    print(f'     selected={m["selected"]} source_faces={m["source_faces"]} creases={m["creases"]}')

    # 3. mesh QA
    qa = anvil_tools.mesh_checks(dict(m, mesh=mesh))
    need(qa['closed'] and qa['even_euler'] and qa['positive_volume'] and qa['surface'] and qa['uv_complete'],
         f'stack QA (anvil_tools.mesh_checks) {qa}')
    need(m['euler'] == EULER, f'topology: Euler {m["euler"]} == {EULER} (one solid, genus {SLOTS} slots + {LEG_LOOPS} leg loops)')
    v = np.array(mesh['positions'], float).reshape(-1, 3)
    nrm = np.array(mesh['normals'], float).reshape(-1, 3)
    tri = np.array(mesh['indices'], np.int64).reshape(-1, 3)
    area = np.linalg.norm(np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]]), axis=1) / 2
    need(area.min() > 1e-10, f'no degenerate triangles (min area {area.min():.2e} m2, {int((area < 1e-8).sum())} under 1e-8)')
    need(abs(area.sum() - m['area_m2']) < 1e-6 * max(1, m['area_m2']), f'triangle area {area.sum():.5f} == reported {m["area_m2"]:.5f}')
    need(np.abs(np.linalg.norm(nrm, axis=1) - 1).max() < 1e-6, 'unit normals')
    need(len(mesh['uv0']) // 2 == len(v) and np.isfinite(mesh['uv0']).all(), 'UV0 on every vertex')
    lo, hi = m['bounds']
    need(abs(lo[1]) < 1e-9 and abs(hi[1] - 0.72) < 1e-9, f'stands on y=0, lip top at 0.72 m (y {lo[1]:.4f}..{hi[1]:.4f})')
    radius = float(np.hypot(v[:, 0], v[:, 2]).max())
    need(0.355 < radius <= 0.3601, f'footprint radius {radius:.4f} m (lip flange 0.36)')
    need(0.025 < m['volume_m3'] < 0.06, f'solid volume {m["volume_m3"]:.5f} m3 (hand estimate ~0.041)')
    need(m['triangles'] <= TRIANGLE_BUDGET, f'{m["triangles"]} triangles within the {TRIANGLE_BUDGET} prop budget')
    # vents: only the slot sills and heads lie on y=0.585 / 0.675; every one of the 12 slots has its 4+ corners
    # there, in 4 groups of 3 facing +-X and +-Z
    for y in (0.585, 0.675):
        at = v[np.abs(v[:, 1] - y) < 1e-6]
        sides = {('x' if abs(p[0]) > abs(p[2]) else 'z') + ('+' if max(p[0], p[2], key=abs) > 0 else '-') for p in at}
        need(len(at) >= 4 * SLOTS and sides == {'x+', 'x-', 'z+', 'z-'}
             and all(min(abs(p[0]), abs(p[2])) < 0.06 for p in at),
             f'slot plane y={y}: {len(at)} corners on sides {sorted(sides)}, all inside the four vent groups')

    # 4. measure: eval_ms is the native recipe evaluation (bevel, array, 18 Booleans) inside the helper
    runs = [helper_run(native, recipe, False) for _ in range(5)]
    eval_ms = statistics.median(r[0]['eval_ms'] for r in runs)
    process_ms = statistics.median(r[1] for r in runs)
    peak_kib = max(r[2] for r in runs)
    vbytes = len(v) * (12 + 12 + 8)                      # float32 position, normal, uv0
    ibytes = len(tri) * 3 * (2 if len(v) < 65536 else 4)  # uint16 when it fits
    need(len({(r[0]['triangles'], r[0]['euler']) for r in runs}) == 1, 'same result on every run (deterministic)')
    print(f'     eval_ms median {eval_ms:.2f} (min {min(r[0]["eval_ms"] for r in runs):.2f}), helper process '
          f'{process_ms:.1f} ms, MCP round trip {mcp_ms:.0f} ms, helper peak RSS {peak_kib / 1024:.1f} MiB, '
          f'GPU buffers {(vbytes + ibytes) / 1024:.1f} KiB ({len(v)} verts, {len(tri)} tris)')

    # 5. three headless views in one frame: 3/4 front, low side (slots, legs, shelf), top (hollow, lip, ribs)
    t0 = time.perf_counter()
    rv, rn, rf = view(mesh)
    r = float(np.linalg.norm(rv - (rv.min(0) + rv.max(0)) / 2, axis=1).max())
    views = [('three_quarter', 35, 22), ('side_low', 105, 4), ('top', 20, 68)]
    frames = []
    for name, yaw, pitch in views:
        img = render(rv, rn, rf, 640, yaw, pitch, radius=r, albedo=BRONZE, spec=0.55, shine=40)
        png(out / f'brazier_{name}.png', img)
        frames += [img, np.full((640, 4, 3), 27, np.uint8)]
    png(out / 'brazier_3views.png', np.concatenate(frames[:-1], axis=1))
    render_ms = (time.perf_counter() - t0) * 1000
    need((out / 'brazier_3views.png').stat().st_size > 20000, f'frame {out / "brazier_3views.png"} ({render_ms:.0f} ms, '
         + ', '.join(f'{n} yaw {y} pitch {p}' for n, y, p in views) + ')')
    write_obj(mesh, out / 'bronze_brazier.obj')

    report = dict(failures=fails, recipe=str(RECIPE.relative_to(ROOT)), qa=qa, euler=m['euler'], expected_euler=EULER,
                  triangles=m['triangles'], verts=m['verts'], faces=m['faces'], volume_m3=m['volume_m3'],
                  area_m2=m['area_m2'], bounds=m['bounds'], selected=m['selected'],
                  measure=dict(eval_ms_median=round(eval_ms, 3), eval_ms_runs=[round(r[0]['eval_ms'], 3) for r in runs],
                               helper_process_ms=round(process_ms, 1), mcp_round_trip_ms=round(mcp_ms, 1),
                               helper_peak_rss_mib=round(peak_kib / 1024, 2), gpu_vertex_bytes=vbytes,
                               gpu_index_bytes=ibytes, render_ms=round(render_ms, 1),
                               note='helper is the MCP build (-O0 recipe code, Release Manifold)'))
    (out / 'measure.json').write_text(json.dumps(report, indent=1))
    print('PASS' if not fails else f'FAIL ({fails})')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
