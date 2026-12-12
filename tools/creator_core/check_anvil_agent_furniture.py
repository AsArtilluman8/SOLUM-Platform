#!/usr/bin/env python3
"""Agent script: a restaurant table and chair through the real MCP stdio Anvil tools (C++ helper).

One call per model (anvil.model.build), then typed edits with undo/redo (anvil.mesh.edit), QA gate
(anvil.mesh.qa), UV + material binding on the table top (anvil.mesh.surface), headless clay frames and a
measure file with time per operation and triangle counts.

    python3 -B tools/creator_core/check_anvil_agent_furniture.py out/anvil_agent_furniture
"""
import json, os, subprocess, sys, time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_anvil_mesh_recipe import MCP, call, obj  # noqa: E402
from render_obj_clay import png, render  # noqa: E402

fails = 0
measure = []


def need(ok, what):
    global fails
    print(("PASS " if ok else "FAIL ") + what)
    fails += not ok
    return ok


def timed(tool, **args):
    """One MCP tool call, logged into the measure: round trip, native eval, triangles."""
    t0 = time.perf_counter()
    res = call(tool, dry_run=False, **args)
    wall = (time.perf_counter() - t0) * 1000
    body = res.get('result') or {}
    row = dict(tool=tool, ok=res['ok'], mcp_ms=round(wall, 1), errors=res.get('errors', []))
    if res['ok'] and 'timing' in body:
        row.update(eval_ms=round(body['timing']['eval_ms'], 3), process_ms=body['timing']['process_ms'],
                   triangles=body['triangles'])
    measure.append(row)
    return res


def view(mesh, origin=(0, 0, 0), yaw180=False):
    """MCP triangle payload (Y up) -> renderer arrays (Z up), optionally turned 180° and placed."""
    v = np.array(mesh['positions'], float).reshape(-1, 3)
    n = np.array(mesh['normals'], float).reshape(-1, 3)
    if yaw180:
        v, n = v * [-1, 1, -1], n * [-1, 1, -1]
    v = v + origin
    f = np.array(mesh['indices'], np.int64).reshape(-1, 3)
    return v[:, [0, 2, 1]] * [1, -1, 1], n[:, [0, 2, 1]] * [1, -1, 1], f


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'out/anvil_agent_furniture')
    out.mkdir(parents=True, exist_ok=True)
    # Build the C++ helper once up front with a cold-host limit; MCP calls then reuse the cached binary.
    sys.path.insert(0, str(MCP.parent))
    import anvil_tools
    os.environ.setdefault('SOLUM_ANVIL_COMPILE_TIMEOUT', '540')
    anvil_tools.CACHE.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        anvil_tools.helper()
    except ValueError as exc:
        log = anvil_tools.CACHE / 'compile_error.txt'
        print('FAIL C++ helper', exc, log.read_text(errors='replace')[-3000:] if log.is_file() else '')
        return 1
    build_ms = (time.perf_counter() - t0) * 1000
    print(f'PASS C++ helper ready ({build_ms / 1000:.0f} s)')
    listing = subprocess.check_output([sys.executable, str(MCP), 'serve-stdio'], text=True, input=json.dumps(
        dict(jsonrpc='2.0', id=1, method='tools/list')) + '\n')
    names = {t['name'] for t in json.loads(listing)['result']['tools']}
    need({'anvil.model.build', 'anvil.mesh.qa', 'anvil.mesh.edit', 'anvil.mesh.surface'} <= names,
         'MCP lists model.build, mesh.qa, mesh.edit, mesh.surface')

    # 1. one call per model
    models = {}
    for kind in ('restaurant_table', 'restaurant_chair'):
        res = timed('anvil.model.build', model=dict(kind=kind), with_mesh=True)
        if not need(res['ok'], f'{kind}: built in one call {res.get("errors")}'):
            continue
        r = res['result']
        m = r['mesh_result']
        need(all(r['qa'].values()), f'{kind}: QA {r["qa"]}')
        need(abs(m['bounds'][0][1]) < 0.02,f'{kind}: stands on the floor {m["bounds"]}')
        print(f'     tris={r["triangles"]} eval={r["timing"]["eval_ms"]:.2f}ms selected={m["selected"]}')
        obj(m['mesh'], out / f'{kind}.obj')
        models[kind] = r
    if len(models) < 2:
        print(f'FAIL ({fails})')
        return 1
    table, chair = models['restaurant_table'], models['restaurant_chair']
    need(table['mesh_result']['selected'].get('4:bevel', 0) > 0, 'table: bevel rounded the slab edges')
    need(1 in table['mesh_result']['mesh']['groups'], 'table: top is group 1')

    # 2. typed edits + undo/redo on the chair recipe (same C++ history the editor UI uses)
    add = dict(action='add', target='modifiers', index=1, value=dict(kind='mirror', axis=0, enabled=False))
    redone = timed('anvil.mesh.edit', recipe=chair['recipe'], actions=[add, dict(action='undo'), dict(action='redo')])
    need(redone['ok'] and len(redone['result']['recipe']['modifiers']) == 2, 'chair: add modifier, undo, redo')
    undone = timed('anvil.mesh.edit', recipe=chair['recipe'], actions=[add, dict(action='undo')])
    need(undone['ok'] and undone['result']['recipe'] == chair['recipe'], 'chair: undo restores the exact recipe')
    taller = json.loads(json.dumps(chair['recipe']))
    taller['ops'][-2]['distance'] = 0.6
    bad = dict(action='add', target='ops', index=0, value=dict(op='inset', faces=dict(indices=[0]), amount=5))
    rejected = timed('anvil.mesh.edit', recipe=chair['recipe'], actions=[bad])
    need(not rejected['ok'] and rejected['errors'][0].startswith('EDITMESH_') and rejected['errors'][0].endswith('_OP0'),
         f'chair: impossible edit rejected with the step {rejected["errors"]}')

    # 3. QA gate on the edited recipes
    for label, rec in (('chair+mirror(off)', redone['result']['recipe'] if redone['ok'] else None),
                       ('chair taller back', taller)):
        res = timed('anvil.mesh.qa', recipe=rec)
        need(res['ok'] and all(res['result']['qa'].values()) and 'mesh' not in res['result']['mesh_result'],
             f'QA {label} {res.get("errors")}')
    open_box = dict(schema='solum.anvil.mesh_recipe', version=1, base=dict(primitive='box', size=[1, 1, 1], center=[0, 0, 0]),
                    ops=[dict(op='delete_faces', faces=dict(normal=[0, 1, 0]))], modifiers=[])
    res = timed('anvil.mesh.qa', recipe=open_box)
    need(not res['ok'] and res['errors'] == ['ANVIL_QA_CLOSED'], f'QA rejects an open box {res.get("errors")}')

    # 4. UV + material on the table top
    material = dict(schema='solum.anvil.material', version=1, pattern='brushed', size=64, cells=4, seed=7,
                    roughness=.55, metallic=0, relief=.4, dark=[.24, .14, .08], light=[.52, .34, .2])
    res = timed('anvil.mesh.surface', recipe=table['recipe'], group=1, material=material, uv=dict(scale=[1, 1], offset=[0, 0]))
    top = [i for i, g in enumerate(table['mesh_result']['mesh']['groups']) if g == 1]
    need(res['ok'] and [row[0] for row in res['result']['triangles']] == top and res['result']['maps'],
         f'table top: UV rows for {len(top)} group-1 triangles and baked maps {res.get("errors")}')

    # 5. headless frames: each model and the set (table + two chairs facing it)
    t0 = time.perf_counter()
    frames = [render(*view(table['mesh_result']['mesh']), 640, 35, 25),
              render(*view(chair['mesh_result']['mesh']), 640, 35, 25)]
    png(out / 'table_chair.png', np.concatenate([frames[0], np.full((640, 4, 3), 27, np.uint8), frames[1]], axis=1))
    parts = [view(table['mesh_result']['mesh']), view(chair['mesh_result']['mesh'], (0, 0, -0.62), True),
             view(chair['mesh_result']['mesh'], (0, 0, 0.62))]
    base, faces = 0, []
    for v, _, f in parts:
        faces.append(f + base)
        base += len(v)
    png(out / 'dining_set.png', render(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]),
                                       np.concatenate(faces), 720, 30, 28))
    render_ms = (time.perf_counter() - t0) * 1000
    need((out / 'table_chair.png').stat().st_size > 5000 and (out / 'dining_set.png').stat().st_size > 5000,
         f'headless frames written ({render_ms:.0f} ms)')

    report = dict(failures=fails, render_ms=round(render_ms, 1), helper_build_ms=round(build_ms),
                  models={k: dict(triangles=v['triangles'], timing=v['timing'], qa=v['qa'], bounds=v['mesh_result']['bounds'],
                                  volume_m3=v['mesh_result']['volume_m3']) for k, v in models.items()},
                  operations=measure)
    (out / 'measure.json').write_text(json.dumps(report, indent=1))
    for k, v in models.items():
        (out / f'{k}.recipe.json').write_text(json.dumps(v['recipe'], indent=1))
    print('PASS' if not fails else f'FAIL ({fails})')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
