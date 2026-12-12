#!/usr/bin/env python3
"""Arena span (Colosseum-type arcade bay) through `anvil.mesh.step` over real MCP stdio.

Six typed steps on one revisioned journal (bevel, uv, solidify, mirror, boolean, array_path), rejects
with OWNER/REASON (stale revision, empty selection, Boolean without backend), undo + redo, a QA step,
then byte comparison with a direct call of the same C++ helper on the hand-written final recipe.
Frame: <out>/arena_span.png (left: one bay after undo, right: the arcade after redo).

    python3 -B tools/creator_core/check_anvil_mesh_step.py out/anvil_mesh_step
"""
import json, math, os, re, subprocess, sys, time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_anvil_mesh_recipe import MCP, call, recipe  # noqa: E402
from render_obj_clay import png, render  # noqa: E402

fails = 0


def need(ok, what):
    global fails
    print(("PASS " if ok else "FAIL ") + what)
    fails += not ok
    return ok


def view(mesh):
    """MCP triangle payload (Y up) -> renderer arrays (Z up)."""
    v = np.array(mesh['positions'], float).reshape(-1, 3)
    n = np.array(mesh['normals'], float).reshape(-1, 3)
    f = np.array(mesh['indices'], np.int64).reshape(-1, 3)
    return v[:, [0, 2, 1]] * [1, -1, 1], n[:, [0, 2, 1]] * [1, -1, 1], f


def native(helper, body):
    """Direct C++ call: the helper binary, no MCP, no Python history."""
    run = subprocess.run([str(helper)], input=json.dumps(body, separators=(',', ':')).encode(),
                         capture_output=True, timeout=60)
    return run.returncode, run.stdout


def no_timing(raw):
    return re.sub(rb'"eval_ms":[-+0-9.eE]+,?', b'', raw)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'out/anvil_mesh_step')
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(MCP.parent))
    import anvil_tools
    os.environ.setdefault('SOLUM_ANVIL_COMPILE_TIMEOUT', '540')
    anvil_tools.CACHE.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        helper = anvil_tools.helper()
    except ValueError as exc:
        log = anvil_tools.CACHE / 'compile_error.txt'
        print('FAIL C++ helper', exc, log.read_text(errors='replace')[-3000:] if log.is_file() else '')
        return 1
    print(f'PASS C++ helper ready ({time.perf_counter() - t0:.0f} s)')
    listing = subprocess.check_output([sys.executable, str(MCP), 'serve-stdio'], text=True, input=json.dumps(
        dict(jsonrpc='2.0', id=1, method='tools/list')) + '\n')
    tools = {t['name']: t for t in json.loads(listing)['result']['tools']}
    need('anvil.mesh.step' in tools, 'MCP lists anvil.mesh.step')
    boolean_on = bool(anvil_tools.manifold_inputs()[0])
    print(f'     Boolean backend (Manifold) linked: {boolean_on}')

    # one pier of the bay, x 0.7..1.6, floor at y=0; mirror makes the second pier
    start = recipe(dict(primitive='box', size=[0.9, 4.0, 1.2], center=[1.15, 2.0, 0.0]), [])
    radius = 20.0
    arc = [[round(radius * math.sin(math.radians(a)), 6), 0.0, round(-radius * math.cos(math.radians(a)), 6)]
           for a in np.linspace(-22.5, 22.5, 19)]
    lintel = dict(primitive='box', size=[3.4, 0.8, 1.3], center=[0.0, 3.7, 0.0])
    chain = [
        dict(op='bevel', edges=dict(min_angle=45), width=0.04, segments=1),
        dict(op='uv', faces=dict(normal=[0, 0, 1]), axis=2),
        dict(op='solidify', thickness=0.12),
        dict(op='mirror', axis=0),
        dict(op='boolean', operation='union', operand=lintel, enabled=boolean_on),
        dict(op='array_path', path=arc, count=0, spacing=3.6, closed=False),
    ]

    def step(journal, revision, s, with_mesh=False):
        args = dict(expected_revision=revision, step=s, dry_run=False, with_mesh=with_mesh)
        args.update(journal=journal) if journal else args.update(recipe=start)
        return call('anvil.mesh.step', **args)

    journal, states = None, []
    for i, s in enumerate(chain):
        res = step(journal, i, s)
        if not need(res['ok'] and res['result']['revision'] == i + 1, f'step {i + 1} {s["op"]}: revision '
                    f'{res["result"].get("revision") if res["ok"] else res["errors"]}'):
            print(f'FAIL ({fails})')
            return 1
        journal = res['result']['journal']
        states.append(res['result']['recipe'])
        print(f'     tris={res["result"]["mesh_result"]["triangles"]} selected={res["result"]["mesh_result"]["selected"]}')
    need(len(journal['actions']) == 6 and journal['current']['modifiers'][3]['kind'] == 'array_path',
         'journal holds 6 actions, array_path last in the modifier stack')

    # rejects: OWNER/REASON receipt, journal untouched (the next call still uses revision 6)
    stale = step(journal, 3, dict(op='mirror', axis=2))
    rc = (stale.get('result') or {}).get('receipt', {})
    need(not stale['ok'] and stale['errors'] == ['ANVIL_STEP_REVISION_STALE'] and rc.get('OWNER')
         and rc.get('REASON_CODE') == 'ANVIL_STEP_REVISION_STALE', f'stale revision rejected {stale["errors"]} {rc.get("OWNER")}')
    empty = step(journal, 6, dict(op='uv', faces=dict(box=dict(min=[100, 100, 100], max=[101, 101, 101])), axis=0))
    rc = (empty.get('result') or {}).get('receipt', {})
    need(not empty['ok'] and empty['errors'][0].endswith('_OP2') and rc.get('REASON_CODE') == empty['errors'][0],
         f'empty UV selection rejected with the step index {empty["errors"]} {rc.get("OWNER")}')
    if not boolean_on:
        b = step(journal, 6, dict(op='boolean', operation='union', operand=lintel))
        need(not b['ok'] and b['errors'] == ['EDITMESH_BOOLEAN_BACKEND_UNAVAILABLE_MODIFIERS'],
             f'enabled Boolean without backend rejected, not ignored {b["errors"]}')
    unknown = step(journal, 6, dict(op='twist', angle=3))
    need(not unknown['ok'] and unknown['errors'] == ['ANVIL_STEP_UNKNOWN'], f'unknown step rejected {unknown["errors"]}')

    # undo + redo on the same native history
    undo = step(journal, 6, dict(op='undo'), with_mesh=True)
    need(undo['ok'] and undo['result']['revision'] == 7 and undo['result']['recipe'] == states[4],
         'undo: revision 7, recipe equals the state after step 5')
    bay = undo['result']['mesh_result']['mesh'] if undo['ok'] else None
    redo = step(undo['result']['journal'], 7, dict(op='redo'), with_mesh=True) if undo['ok'] else dict(ok=False, errors=[])
    need(redo['ok'] and redo['result']['revision'] == 8 and redo['result']['recipe'] == states[5],
         f'redo: revision 8, recipe equals the state after step 6 {redo["errors"]}')
    if not redo['ok']:
        print(f'FAIL ({fails})')
        return 1
    final = redo['result']
    qa = step(final['journal'], 8, dict(op='qa'))
    q = qa['result']['qa'] if qa['ok'] else {}
    need(qa['ok'] and qa['result']['revision'] == 8 and q.get('closed') and q.get('positive_volume')
         and q.get('uv_complete') and q.get('even_euler'), f'QA step: no history entry, mesh closed with UVs {q}')

    # direct C++: hand-written final recipe, no history
    hand = recipe(start['base'], [
        dict(op='bevel', edges=dict(min_angle=45), width=0.04, segments=1),
        dict(op='uv_project', faces=dict(normal=[0, 0, 1]), axis=2)], [
        dict(kind='solidify', thickness=0.12), dict(kind='mirror', axis=0),
        dict(kind='boolean', operation='union', operand=lintel, enabled=boolean_on),
        dict(kind='array_path', path=arc, count=0, spacing=3.6, closed=False)])
    code_a, direct = native(helper, dict(action='mesh_eval', recipe=hand, with_mesh=True))
    code_b, replay = native(helper, dict(action='mesh_eval', recipe=final['recipe'], with_mesh=True))
    need(code_a == code_b == 0 and no_timing(direct) == no_timing(replay),
         f'mesh bytes: history result == direct C++ ({len(direct)} bytes)')
    keyed = json.loads(direct)['mesh_result']
    keyed.pop('eval_ms')
    mcp_mesh = dict(final['mesh_result'])
    mcp_mesh.pop('eval_ms')
    need(keyed == mcp_mesh, 'MCP mesh_result (parsed) == direct C++ mesh_result')
    # C++ keeps JSON member order; the MCP transport returns everything with sorted keys (the journal
    # included), so the direct call gets the hand recipe in the same canonical key order.
    canonical = lambda value: json.loads(json.dumps(value, sort_keys=True))
    _, encoded = native(helper, dict(action='mesh_edit', recipe=canonical(hand), actions=[]))
    _, journaled = native(helper, dict(action='mesh_edit', recipe=final['journal']['recipe'],
                                       actions=final['journal']['actions']))
    strip = lambda raw: re.sub(rb',"revision":\d+\}\s*$', b'}', raw)
    same = strip(encoded) == strip(journaled)
    if not same:
        a, b = strip(encoded), strip(journaled)
        at = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
        print('     first difference at byte', at, a[max(0, at - 60):at + 60], b[max(0, at - 60):at + 60])
    need(same and b'"revision":8' in journaled,
         'recipe bytes: journal replay == direct C++ encoding of the hand recipe (native revision 8)')

    # frame: one bay (after undo) | arcade on the arena curve (after redo)
    frames = [render(*view(bay), 640, 20, 14), render(*view(final['mesh_result']['mesh']), 640, 12, 16)]
    png(out / 'arena_span.png', np.concatenate([frames[0], np.full((640, 4, 3), 27, np.uint8), frames[1]], axis=1))
    need((out / 'arena_span.png').stat().st_size > 5000, f'frame {out / "arena_span.png"}')
    (out / 'journal.json').write_text(json.dumps(final['journal'], indent=1))
    (out / 'qa.json').write_text(json.dumps(dict(qa=q, boolean_backend=boolean_on,
                                                 triangles=final['mesh_result']['triangles']), indent=1))
    print('PASS' if not fails else f'FAIL ({fails})')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
