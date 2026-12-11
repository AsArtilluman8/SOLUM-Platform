#!/usr/bin/env python3
"""Direct-edit models saved in the scene document through real MCP anvil.create/apply/inspect.
python3 -B tools/creator_core/check_anvil_scene_models.py [outdir]"""
import hashlib, json, sys, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_anvil_mesh_recipe import CASES, call  # same recipes as the mesh.eval check

ROOT = Path(__file__).resolve().parents[2]
NS = uuid.UUID("5a0f1c3e-6b7d-4e21-9c0a-2d4b8e6f1a70")
eid = lambda name: "entity:" + str(uuid.uuid5(NS, name))
fails = 0


def need(ok, what):
    global fails
    print(("PASS " if ok else "FAIL ") + what)
    fails += not ok


def apply(doc, ops):
    return call("anvil.apply", document=doc, expected_revision=doc["revision"], operations=ops, dry_run=False)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "_work/anvil_3d_20261121/claude_level_design_01/editmesh_03")
    out.mkdir(parents=True, exist_ok=True)
    doc = call("anvil.create", document_id="scene:" + str(uuid.uuid5(NS, "dining-set")), dry_run=False)["result"]["document"]
    table = dict(id=eid("table"), role="table", origin=[0, 0, 0], yaw_degrees=0, recipe=CASES["table"])
    chair = dict(id=eid("chair"), role="chair", origin=[0, 0, -0.62], yaw_degrees=180, recipe=CASES["chair"])  # back away from table
    r = apply(doc, [dict(op="model_set", model=table), dict(op="model_set", model=chair),
                    dict(op="instance", instance=dict(id="chairs", role="chair", placements=[
                        dict(id="far", origin=[0, 0, 0], yaw_degrees=180),
                        dict(id="left", origin=[-0.3, 0, 0], yaw_degrees=90),
                        dict(id="right", origin=[0.3, 0, 0], yaw_degrees=-90)]))])
    need(r["ok"], f"apply models + instances {r.get('errors')}")
    doc = r["result"]["document"]
    need("models" in doc and len(doc["models"]) == 2, "document stores 2 recipes (not vertices)")
    geo = call("anvil.inspect", document=doc, dry_run=False)["result"]["geometry"]["objects"]
    need(len(geo) == 5, f"inspect emits table + chair + 3 chair copies ({len(geo)})")
    # reopen: the saved JSON decodes to the same geometry
    again = call("anvil.inspect", document=json.loads(json.dumps(doc)), dry_run=False)["result"]["geometry"]["objects"]
    h = lambda g: hashlib.sha256(json.dumps(g, sort_keys=True).encode()).hexdigest()
    need(h(geo) == h(again), "save/reopen gives identical geometry")
    # one edit to the chair recipe updates every copy: taller back
    taller = json.loads(json.dumps(CASES["chair"]))
    for op in taller["ops"]:
        if op["op"] == "extrude" and not op["individual"]:
            op["distance"] = 0.62
    r2 = apply(doc, [dict(op="model_set", model=dict(chair, recipe=taller))])
    need(r2["ok"], "edit chair recipe")
    geo2 = call("anvil.inspect", document=r2["result"]["document"], dry_run=False)["result"]["geometry"]["objects"]
    tops = sorted({round(max(p[1] for p in o["points"]), 4) for o in geo2 if o["id"] == chair["id"]})
    need(tops == [round(0.47 + 0.62, 4)], f"all 4 chairs got the new back height {tops}")
    # rejects keep the document unchanged
    bad = apply(doc, [dict(op="model_erase", entity=chair["id"])])
    need(not bad["ok"] and bad["errors"][0] == "SCENE_INSTANCE_ROLE_EMPTY", f"erase used model rejected {bad['errors']}")
    stale = call("anvil.apply", document=doc, expected_revision=doc["revision"] - 1,
                 operations=[dict(op="model_erase", entity=table["id"])], dry_run=False)
    need(not stale["ok"] and stale["errors"][0] == "SCENE_REVISION_STALE", "stale revision rejected")
    broken = json.loads(json.dumps(CASES["table"]))
    broken["ops"].append(dict(op="inset", faces=dict(indices=[0]), amount=5))
    bad2 = apply(doc, [dict(op="model_set", model=dict(table, recipe=broken))])
    need(not bad2["ok"] and bad2["errors"][0].startswith("EDITMESH_INSET"), f"broken recipe rejected {bad2['errors']}")
    # OBJ of the whole set for the still
    with open(out / "dining_set.obj", "w") as f:
        base = 1
        for o in geo2:
            pts = o["points"]
            for p in pts:
                f.write(f"v {p[0]} {p[1]} {p[2]}\n")
            for t in o["triangles"]:
                f.write(f"f {t[0]+base} {t[1]+base} {t[2]+base}\n")
            base += len(pts)
    (out / "document.json").write_text(json.dumps(r2["result"]["document"], indent=1))
    print("PASS" if not fails else f"FAIL ({fails})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
