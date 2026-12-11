#!/usr/bin/env python3
"""End-to-end: author models through the real MCP stdio tool anvil.mesh.eval (C++ helper), check results,
write OBJ for stills.  python3 -B tools/creator_core/check_anvil_mesh_recipe.py <outdir>"""
import json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MCP = ROOT / "tools/mcp_server/solum_mcp_server.py"


def call(name, **arguments):
    req = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=arguments))
    run = subprocess.run([sys.executable, str(MCP), "serve-stdio"], input=json.dumps(req) + "\n",
                         capture_output=True, text=True, check=True, timeout=300)
    return json.loads(json.loads(run.stdout)["result"]["content"][0]["text"])


def recipe(base, ops, modifiers=()):
    return dict(schema="solum.anvil.mesh_recipe", version=1, base=base, ops=list(ops), modifiers=list(modifiers))


def evaluate(r, with_mesh=True):
    res = call("anvil.mesh.eval", recipe=r, with_mesh=with_mesh, dry_run=False)
    return res


def obj(mesh, path):
    p, n, i = mesh["positions"], mesh["normals"], mesh["indices"]
    with open(path, "w") as f:
        for k in range(0, len(p), 3):
            f.write(f"v {p[k]} {p[k+1]} {p[k+2]}\n")
        for k in range(0, len(n), 3):
            f.write(f"vn {n[k]} {n[k+1]} {n[k+2]}\n")
        for k in range(0, len(i), 3):
            a, b, c = i[k] + 1, i[k + 1] + 1, i[k + 2] + 1
            f.write(f"f {a}//{a} {b}//{b} {c}//{c}\n")


import math
down = lambda box=None: dict(normal=[0, -1, 0], **({"box": box} if box else {}))
corner = lambda sx, sz, hx, hz: dict(min=[-9 if sx < 0 else hx, -9, -9 if sz < 0 else hz],
                                     max=[-hx if sx < 0 else 9, 9, -hz if sz < 0 else 9])
legs = lambda hx, hz, d: [dict(op="extrude", faces=down(corner(sx, sz, hx, hz)), distance=d, individual=True)
                          for sx in (-1, 1) for sz in (-1, 1)]
CASES = {  # Y up, metres (same frame as SceneDocument / glTF)
    # Bistro table: slab, loop cuts isolate the corners, bottom corner faces extrude into legs.
    "table": recipe(dict(primitive="box", size=[1.2, 0.05, 0.8], center=[0, 0.75, 0]), [
        dict(op="loop_cut", axis=0, at=-0.52), dict(op="loop_cut", axis=0, at=0.52),
        dict(op="loop_cut", axis=2, at=-0.32), dict(op="loop_cut", axis=2, at=0.32),
        *legs(0.52, 0.32, 0.7),
        dict(op="assign_group", faces=dict(normal=[0, 1, 0], box=dict(min=[-9, 0.77, -9], max=[9, 9, 9])), group=1),
    ]),
    # Chair: seat slab, legs, back raised from the rear strip, hard edges kept through subdivision.
    "chair": recipe(dict(primitive="box", size=[0.46, 0.04, 0.46], center=[0, 0.45, 0]), [
        dict(op="loop_cut", axis=0, at=-0.19), dict(op="loop_cut", axis=0, at=0.19),
        dict(op="loop_cut", axis=2, at=-0.19), dict(op="loop_cut", axis=2, at=0.19),
        *legs(0.19, 0.19, 0.43),
        dict(op="extrude", faces=dict(normal=[0, 1, 0], box=dict(min=[-9, -9, 0.19], max=[9, 9, 9])), distance=0.5, individual=False),
        dict(op="crease_by_angle", degrees=60),
    ], [dict(kind="subdivide", levels=1)]),
    # Crate: every hard edge rounded (2-segment bevel), so the blockout catches light on its edges.
    "crate": recipe(dict(primitive="box", size=[0.6, 0.4, 0.4], center=[0, 0.2, 0]), [
        dict(op="bevel", edges=dict(min_angle=45), width=0.02, segments=2),
    ]),
    # Cornice dentils on a curved wall: one dentil + path array.
    "cornice": recipe(dict(primitive="box", size=[0.04, 0.06, 0.05], center=[0, 0, 0]), [],
                      [dict(kind="array_path", path=[[2 * math.cos(a / 24 * math.pi), 3.0, 2 * math.sin(a / 24 * math.pi)] for a in range(25)],
                            count=0, spacing=0.1, closed=False)]),
}


def crate_expect(m):
    """Box a*b*c, all 12 edges, width w, 2 segments: 6 faces + 12*2 strips + 8 caps (6-gons), 8*6 verts, euler 2.
    Volume lies strictly between the flat chamfer abc - w^2/2*sum(edges) + 16/3 w^3 and the plain box."""
    a, b, c, w = 0.6, 0.4, 0.4, 0.02
    chamfer = a * b * c - w * w / 2 * 4 * (a + b + c) + 16 / 3 * w ** 3
    probs = []
    if m["selected"].get("0:bevel") != 12: probs.append(f"selected {m['selected']} != 12 edges")
    if (m["faces"], m["verts"], m["euler"]) != (38, 48, 2): probs.append(f"faces/verts/euler {m['faces']}/{m['verts']}/{m['euler']} != 38/48/2")
    if not chamfer + 1e-6 < m["volume_m3"] < a * b * c: probs.append(f"volume {m['volume_m3']:.6f} not in ({chamfer:.6f}, {a * b * c:.6f})")
    return probs


EXPECT = {"crate": crate_expect}


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "_work/anvil_3d_20261121/claude_level_design_01/editmesh_02")
    out.mkdir(parents=True, exist_ok=True)
    fails, report = 0, {}
    for name, r in CASES.items():
        t0 = time.time()
        res = evaluate(r)
        wall = (time.time() - t0) * 1000
        if not res["ok"]:
            print("FAIL", name, res["errors"]); fails += 1; continue
        m = res["result"]["mesh_result"]
        mesh = m.pop("mesh")
        obj(mesh, out / f"{name}.obj")
        report[name] = dict(m, mcp_roundtrip_ms=round(wall, 1))
        probs = EXPECT[name](m) if name in EXPECT else []
        for p in probs:
            print("FAIL", name, p)
        ok = m["closed"] and not probs
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: tris={m['triangles']} closed={m['closed']} "
              f"vol={m['volume_m3']:.5f} eval={m['eval_ms']:.2f}ms mcp={wall:.0f}ms selected={m['selected']}")
    # Replay saved recipe revisions, not a cached mesh or inverse vertex edits.
    base = dict(primitive="box", size=[1, 1, 1], center=[0, 0, 0])
    previous = json.dumps(recipe(base, []))
    current = json.dumps(recipe(base, [], [dict(kind="subdivide", levels=1)]))

    def replay(saved):
        res = evaluate(json.loads(saved))
        if not res["ok"]:
            return None
        result = res["result"]["mesh_result"]
        return result["triangles"], result["mesh"]

    before, after = replay(previous), replay(current)
    undone, redone = replay(previous), replay(current)
    good = (before is not None and after is not None and before[0] < after[0]
            and undone == before and redone == after)
    fails += not good
    print(f"{'PASS' if good else 'FAIL'} recipe revision replay (undo/redo inputs)")
    # an agent mistake must come back with the failing op index, not a silent result
    bad = recipe(dict(primitive="box", size=[1, 1, 1], center=[0, 0, 0]),
                 [dict(op="subdivide", levels=1), dict(op="inset", faces=dict(indices=[0]), amount=0.6)])
    res = evaluate(bad, with_mesh=False)
    err = (res.get("errors") or [""])[0]
    good = (not res["ok"]) and err.endswith("_OP1")
    fails += not good
    print(f"{'PASS' if good else 'FAIL'} error names op: {err}")
    (out / "report.json").write_text(json.dumps(dict(failures=fails, cases=report), indent=1))
    print("PASS" if not fails else f"FAIL ({fails})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
