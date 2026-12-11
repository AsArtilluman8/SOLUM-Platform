#!/usr/bin/env python3
"""Author an architecture model using the actual MCP stdio; pack C++ output only."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"tools/ui_qt_probe"))
from blockout_review import pack

OUT = ROOT/"_work/anvil_3d_20261121/architecture_01"
MCP = ROOT/"tools/mcp_server/solum_mcp_server.py"
DOC_ID = "scene:22a00000-25a0-4a00-a110-000000000001"


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")


def call(name, **arguments):
    request = dict(jsonrpc="2.0", id=1, method="tools/call",
                   params=dict(name=name, arguments=arguments))
    run = subprocess.run([sys.executable, str(MCP), "serve-stdio"], input=json.dumps(request)+"\n",
                         capture_output=True, text=True, check=True, timeout=55)
    return json.loads(json.loads(run.stdout)["result"]["content"][0]["text"])


def need(response):
    if not response["ok"]:
        raise RuntimeError(response)
    return response["result"]


class Design:
    def __init__(self):
        self.edits = []

    def profile(self, x, y, z, length, ring, yaw=0):
        n = len(self.edits)+1
        prism = dict(kind="blockout.prism", id=f"entity:22a00000-25a0-4a00-a110-{n:012x}",
                     origin=[x,y,z], depth=length, yawDegrees=yaw,
                     ring=[[3+i, *p] for i,p in enumerate(ring)])
        self.edits.append(dict(op="insert", prism=prism))
        return prism

    def rect(self, x, y, z, w, h, length):
        return self.profile(x,y,z,length,[(-w/2,0),(w/2,0),(w/2,h),(-w/2,h)])

    def opening(self, x, y, z, depth, outer, width, spring, crown, top):
        return self.profile(x,y,z,depth,[(-outer,0),(-width,0),(-width,spring),
            (-.83*width,spring+.31*(crown-spring)),(-.51*width,spring+.63*(crown-spring)),
            (0,crown),(.51*width,spring+.63*(crown-spring)),(.83*width,spring+.31*(crown-spring)),
            (width,spring),(width,0),(outer,0),(outer,top),(-outer,top)])


def verify(mesh):
    checks = 0
    for o in mesh["objects"]:
        edges = {}
        for a,b,c,f in o["triangles"]:
            assert 0 < f and a != b and b != c and a != c
            for u,v in ((a,b),(b,c),(c,a)):
                assert 0 <= u < len(o["points"])
                key = tuple(sorted((u,v)))
                count, direction = edges.get(key,(0,0))
                edges[key] = (count+1,direction+(1 if u<v else -1))
        assert all(v==(2,0) for v in edges.values())
        checks += 1
    return checks


def aperture_air(o, x, y):
    def cross(a,b):
        return (b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0])
    for i,j,k,face in o["triangles"]:
        if face != 2:
            continue
        a,b,c = (o["points"][i],o["points"][j],o["points"][k])
        if min(cross(a,b),cross(b,c),cross(c,a)) >= -1.e-9:
            return False
    return True


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    empty = need(call("anvil.create", document_id=DOC_ID,dry_run=False))["document"]
    assert empty["revision"] == 1 and not empty["entities"]
    design = Design()
    # Authoring inputs in metres. The client has no triangulation or face geometry.
    design.rect(0,-.44,-3.7,17,.44,12.8)
    design.rect(0,0,-1.45,13.5,.30,4)
    door = design.opening(0,.30,-.35,1.48,2.80,1.24,2.10,3.65,4.58)
    trim = design.opening(0,.30,1.05,.38,2.01,1.28,2.10,3.73,4.10)
    design.opening(0,.30,1.43,.10,1.88,1.34,2.09,3.79,3.98)
    design.rect(0,4.86,-.48,5.95,.22,2.22)
    design.rect(0,5.08,-.35,5.55,.22,1.99)
    # Wings, slender inset niches and stepped pier buttresses.
    for sign in (-1,1):
        x = sign*4.29
        design.rect(x,.30,-.48,2.98,3.53,.86)
        design.opening(x,.30,.37,.74,1.49,.64,1.58,2.80,3.53)
        design.rect(x,3.83,-.64,3.12,.20,1.92)
        p = sign*5.95
        design.rect(p,.30,-.58,.70,4.30,2.30)
        design.rect(p,.30,1.72,.86,.34,.31)
        design.rect(p,.64,1.72,.62,3.60,.22)
        design.rect(p,4.47,-.68,.95,.42,2.52)
    for s in range(3):
        design.rect(0,0,2.55+.39*s,5.20+.30*s,.3-.1*s,.39)
    request = dict(document=empty, expected_revision=1, operations=design.edits)
    dry = need(call("anvil.apply", **request))
    assert not dry["executed"]
    source = need(call("anvil.apply", **request, dry_run=False))["document"]
    assert source["revision"] == 1+len(design.edits)
    # Move the trim cap and its profile: exercise both operation types, derive
    # both before/after from the same source, then save and reopen the candidate.
    next_trim = deepcopy(trim)
    # Form new opening width while retaining all semantic corner IDs.
    for j in range(1,10):
        next_trim["ring"][j][1] *= 1.035
    changes = [dict(op="depth",entity=door["id"],value=1.4),dict(op="replace",prism=next_trim)]
    invalid = changes + [dict(op="depth",entity=trim["id"],value=.001)]
    reject = call("anvil.apply", document=source,expected_revision=source["revision"],operations=invalid,dry_run=False)
    assert not reject["ok"] and reject["errors"]==["BLOCKOUT_DEPTH"] and "document" not in reject["result"]
    stale = call("anvil.apply", document=source,expected_revision=1,operations=changes,dry_run=False)
    assert not stale["ok"] and stale["errors"]==["SCENE_REVISION_STALE"]
    before = need(call("anvil.inspect",document=source,dry_run=False))["geometry"]
    out = need(call("anvil.apply", document=source,expected_revision=source["revision"],operations=changes,dry_run=False))
    saved = OUT/"facade.anvil.scene.json"
    save(saved, out["document"])
    reopened = json.loads(saved.read_bytes())
    after = need(call("anvil.inspect",document=reopened,dry_run=False))["geometry"]
    assert before["documentId"] == after["documentId"] == DOC_ID
    assert after["revision"] == before["revision"]+2
    objects = {m["id"]:m for m in after["objects"]}
    b = {m["id"]:m for m in before["objects"]}
    for prism in (door,trim):
        a0,a1 = b[prism["id"]],objects[prism["id"]]
        assert a0["points"] != a1["points"]
        assert {t[3] for t in a0["triangles"]} == {t[3] for t in a1["triangles"]}
        assert aperture_air(a1,0,1.7) and not aperture_air(a1,0,4.2)
    closed = verify(after)
    layout_path = OUT/"courtyard.anvil.layout.json"
    save(layout_path, dict(model_id=DOC_ID,placements=[
        dict(id="west",origin=[-9,0,0],yaw_degrees=0),dict(id="east",origin=[9,0,0],yaw_degrees=0)]))
    layout = json.loads(layout_path.read_bytes())
    def linked(doc):
        return need(call("anvil.layout",document=doc,expected_revision=doc["revision"],
                         layout=layout,dry_run=False))["geometry"]
    old_links,new_links = linked(source),linked(reopened)
    assert new_links["revision"]==after["revision"] and len(new_links["objects"])==2*closed
    def lookup(mesh, placement):
        return next(o for o in mesh["objects"] if o["placementId"]==placement and o["id"]==door["id"])
    for place,x in (("west",-9),("east",9)):
        old_part,new_part = lookup(old_links,place),lookup(new_links,place)
        assert old_part["points"]!=new_part["points"] and old_part["triangles"]==new_part["triangles"]
        assert all(abs(p[0]-raw[0]-x)<1.e-6 and p[1:]==raw[1:]
                   for p,raw in zip(new_part["points"],objects[door["id"]]["points"]))
    wrong = dict(layout,model_id="scene:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    unavailable = call("anvil.layout",document=reopened,expected_revision=after["revision"],
                       layout=wrong,dry_run=False)
    assert "ANVIL_LAYOUT_MODEL_MISMATCH" in unavailable["errors"]
    receipts = dict(owner="ANVIL_ARCHITECTURE", stat="MCP_HOST_PASS", revision=after["revision"],
        solids=closed, operations=len(design.edits)+len(changes), reject=reject["result"]["receipt"],
        stale=stale["result"]["receipt"], source_sha256=hashlib.sha256(saved.read_bytes()).hexdigest(),
        layout_sha256=hashlib.sha256(layout_path.read_bytes()).hexdigest(), linked_placements=2,
        transport="MCP_JSONRPC_STDIO", device="NOT_RUN_BY_THIS_COMMAND", derived={})
    save(OUT/"geometry.json",after)
    for name,geometry,a,t,d in (("facade",after,.32,(0,2.1,1.15),16.5),
                                ("detail",after,.33,(0,2.6,1.28),9.1),
                                ("linked",new_links,.12,(0,2.1,1.15),35)):
        glb,n = pack(geometry,a,t,d)
        (OUT/f"{name}.glb").write_bytes(glb)
        receipts["derived"][name] = dict(sha256=hashlib.sha256(glb).hexdigest(),triangles=n)
    save(OUT/"receipt.json",receipts)
    print(json.dumps(receipts))


if __name__ == "__main__":
    main()
