#!/usr/bin/env python3
"""Anvil mesh ops bisect / delete_faces / fill_holes through the real MCP stdio tools (C++ helper).
Exact topology/volume expectations, error codes that name the step, the compose `cut H` route, and one
clay still of the cut models.   python3 -B tools/creator_core/check_anvil_mesh_cut.py [outdir]"""
import importlib.util, json, math, subprocess, sys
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


def box(size, center=(0, 0, 0)):
    return dict(primitive="box", size=list(size), center=list(center))


def bisect(normal, offset, keep):
    return dict(op="bisect", normal=list(normal), offset=offset, keep=keep)


FILL = dict(op="fill_holes")
near = lambda a, b, eps=1e-6: abs(a - b) <= eps

# name -> (recipe, expected fields, extra predicate)
CASES = {
    # top 0.3 of a unit cube cut away and capped: a 1 x 0.7 x 1 block
    "cut_cap": (recipe(box([1, 1, 1]), [bisect([0, 1, 0], 0.2, "negative"), FILL]),
                dict(faces=6, verts=8, euler=2, closed=True),
                lambda m: near(m["volume_m3"], 0.7) and near(m["bounds"][1][1], 0.2)
                and m["selected"] == {"0:bisect": 4, "1:fill_holes": 1}),
    # cut without fill stays open (5 faces), the border is reported, not silently closed
    "cut_open": (recipe(box([1, 1, 1]), [bisect([0, 1, 0], 0.2, "negative")]),
                 dict(faces=5, verts=8, closed=False), lambda m: True),
    # keep both: a split line through four faces, still one closed solid of the same volume
    "split": (recipe(box([1, 1, 1]), [bisect([1, 0, 0], 0.1, "both")]),
              dict(faces=10, verts=12, euler=2, closed=True),
              lambda m: near(m["volume_m3"], 1.0) and m["selected"] == {"0:bisect": 4}),
    # split, then extrude only the +X half of the top: a stepped block 0.4 + 0.5*0.3
    "split_step": (recipe(box([1, 0.4, 1], [0, 0.2, 0]), [
        bisect([1, 0, 0], 0.0, "both"),
        dict(op="extrude", faces=dict(normal=[0, 1, 0], box=dict(min=[0, -9, -9], max=[9, 9, 9])),
             distance=0.3, individual=False)]),
        dict(euler=2, closed=True),
        lambda m: near(m["volume_m3"], 0.55) and m["selected"] == {"0:bisect": 4, "1:extrude": 1}),
    # delete the top face, then close the same hole again
    "delete_fill": (recipe(box([1, 1, 1]), [dict(op="delete_faces", faces=dict(normal=[0, 1, 0])), FILL]),
                    dict(faces=6, verts=8, euler=2, closed=True),
                    lambda m: near(m["volume_m3"], 1.0) and m["selected"] == {"0:delete_faces": 1, "1:fill_holes": 1}),
    # slanted cut through a 24-segment cylinder, capped: one closed solid lighter than the full cylinder
    "cylinder_slant": (recipe(dict(primitive="cylinder", radius=0.3, height=1.0, segments=24, base=[0, 0, 0]),
                              [bisect([0.45, 1, 0], 0.65, "negative"), FILL]),
                       dict(euler=2, closed=True),
                       lambda m: 0.1 < m["volume_m3"] < 12 * 0.09 * math.sin(math.pi / 12) * 1.0
                       and m["selected"]["0:bisect"] == 24),
    # bevelled crate cut low and capped: the cap follows the rounded outline (12-gon)
    "bevel_cut": (recipe(box([0.6, 0.6, 0.6], [0, 0.3, 0]), [
        dict(op="bevel", edges=dict(min_angle=45), width=0.05, segments=2),
        bisect([0, 1, 0], 0.35, "negative"), FILL]),
        dict(euler=2, closed=True), lambda m: m["selected"]["2:fill_holes"] == 1 and near(m["bounds"][1][1], 0.35)),
    # the documented example recipe (ANVIL_AUTHORING.md) must keep working as written
    "doc_example": (json.loads((ROOT / "tools/creator_core/examples/cut_cap.json").read_text()),
                    dict(euler=2, closed=True),
                    lambda m: m["selected"]["2:assign_group"] == 1 and m["selected"]["4:delete_faces"] == 1
                    and m["selected"]["5:fill_holes"] == 1),
}

# mistakes come back with a stable code naming the op index, never a silent result
REJECTS = {
    "EDITMESH_BISECT_NO_CUT_OP0": recipe(box([1, 1, 1]), [bisect([0, 1, 0], 3.0, "both")]),
    "EDITMESH_BISECT_EMPTY_OP0": recipe(box([1, 1, 1]), [bisect([0, 1, 0], 3.0, "positive")]),
    "EDITMESH_FILL_NO_HOLES_OP1": recipe(box([1, 1, 1]), [dict(op="subdivide", levels=1), FILL]),
    "EDITMESH_DELETE_ALL_OP0": recipe(box([1, 1, 1]), [dict(op="delete_faces", faces=dict(box=dict(min=[-9] * 3, max=[9] * 3)))]),
    "EDITMESH_BISECT_PLANE_OP0": recipe(box([1, 1, 1]), [bisect([0, 0, 0], 0.0, "both")]),
}

SHOTS = ["cylinder_slant", "bevel_cut", "split_step"]


def still(meshes, path):
    spec = importlib.util.spec_from_file_location("render_obj_clay", ROOT / "tools/creator_core/render_obj_clay.py")
    clay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(clay)
    np = clay.np
    frames = []
    for mesh in meshes:
        v = np.array(mesh["positions"], float).reshape(-1, 3)
        n = np.array(mesh["normals"], float).reshape(-1, 3)
        f = np.array(mesh["indices"], np.int64).reshape(-1, 3)
        v, n = v[:, [0, 2, 1]] * [1, -1, 1], n[:, [0, 2, 1]] * [1, -1, 1]  # Anvil Y-up -> renderer Z-up
        frames += [clay.render(v, n, f, 480, 35, 25), np.full((480, 4, 3), 27, np.uint8)]
    clay.png(str(path), np.concatenate(frames[:-1], axis=1))


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "out/anvil_mesh_cut")
    out.mkdir(parents=True, exist_ok=True)
    fails, report, shots = 0, {}, {}
    for name, (r, expect, extra) in CASES.items():
        res = call("anvil.mesh.eval", recipe=r, with_mesh=name in SHOTS, dry_run=False)
        if not res["ok"]:
            print("FAIL", name, res["errors"]); fails += 1; continue
        m = res["result"]["mesh_result"]
        if "mesh" in m:
            shots[name] = m.pop("mesh")
        wrong = {k: m[k] for k, v in expect.items() if m[k] != v}
        ok = not wrong and extra(m)
        fails += not ok
        report[name] = m
        print(f"{'PASS' if ok else 'FAIL'} {name}: faces={m['faces']} verts={m['verts']} euler={m['euler']} "
              f"closed={m['closed']} vol={m['volume_m3']:.5f} selected={m['selected']}" + (f" wrong={wrong}" if wrong else ""))
    for code, r in REJECTS.items():
        res = call("anvil.mesh.eval", recipe=r, with_mesh=False, dry_run=False)
        got = (res.get("errors") or [""])[0]
        ok = not res["ok"] and got == code
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} reject {code}: got {got or 'ACCEPTED'}")
    # natural-language route in anvil_tools.compose -> same native ops, QA closed/euler/volume/UV
    res = call("anvil.mesh.compose", description="cylinder 0.3x1 cut 0.6 group 2", dry_run=False)
    want = 12 * 0.09 * math.sin(math.pi / 12) * 0.6
    ok = res["ok"] and near(res["result"]["mesh_result"]["volume_m3"], want, 1e-6) \
        and [o["op"] for o in res["result"]["recipe"]["ops"]] == ["bisect", "fill_holes", "assign_group"]
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} compose cut: {res['errors'] or round(res['result']['mesh_result']['volume_m3'], 6)} (want {want:.6f})")
    res = call("anvil.mesh.compose", description="box 1x1x1 cut 5", dry_run=False)
    ok = not res["ok"] and res["errors"] == ["ANVIL_BRIEF_CUT"]
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} compose cut outside the model rejects: {res['errors']}")
    # the edit transport accepts the new op and returns a candidate recipe
    res = call("anvil.mesh.edit", recipe=recipe(box([1, 1, 1]), []), dry_run=False,
               actions=[dict(action="add", target="ops", index=0, value=bisect([0, 1, 0], 0.2, "negative")),
                        dict(action="add", target="ops", index=1, value=FILL)])
    ops = json.loads(res["result"]["recipe"])["ops"] if res["ok"] and isinstance(res["result"].get("recipe"), str) \
        else (res["result"].get("recipe") or {}).get("ops") if res["ok"] else None
    ok = bool(ops) and [o["op"] for o in ops] == ["bisect", "fill_holes"]
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} mesh.edit adds bisect + fill_holes: {res['errors'] or [o['op'] for o in ops or []]}")
    if len(shots) == len(SHOTS):
        still([shots[k] for k in SHOTS], out / "anvil_mesh_cut.png")
        print("still", out / "anvil_mesh_cut.png", "(left to right:", ", ".join(SHOTS) + ")")
    (out / "report.json").write_text(json.dumps(dict(failures=fails, cases=report), indent=1))
    print("PASS" if not fails else f"FAIL ({fails})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
