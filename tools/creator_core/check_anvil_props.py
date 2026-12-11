#!/usr/bin/env python3
"""Exercise actual reusable C++ profile rounding and arcs via MCP, using a lantern."""
from copy import deepcopy
import hashlib
import json
import math

from check_anvil_architecture import ROOT, Design, call, need, pack, save, verify

OUT = ROOT/"_work/anvil_3d_20261121/props_01"
DOC_ID = "scene:22a00000-25a0-4a00-a110-000000000002"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shape = Design()
    tint = {}
    iron = (.058,.073,.089,.72,.37)
    bronze = (.24,.12,.044,.62,.34)
    stone = (.25,.28,.31,0.,.84)
    # Opaque preview panel, not glass transmission or final material authoring.
    enamel = (.62,.32,.077,.12,.25)

    def finish(prism, color, mode=None, amount=0, steps=0):
        tint[prism["id"]] = color
        if mode:
            prism["finish"] = dict(mode=mode, amount=amount, steps=steps)
        return prism

    def rod(x,y,z,depth,r,yaw, color=iron, arc=0, steps=18):
        polygon = [(r*math.cos(i*math.tau/10),r*math.sin(i*math.tau/10)) for i in range(10)]
        p = shape.profile(x,y,z,depth,polygon,yaw)
        return finish(p,color,"arc_vertical" if arc else None,arc,steps)

    ground = shape.rect(0,-.18,-.7,3.65,.18,2.2)
    finish(ground,stone)
    base = shape.rect(-1.04,0,-.42,.66,.17,.76)
    finish(base,stone,"round_caps",.06,4)
    finish(shape.rect(-1.04,.17,-.28,.42,2.67,.49),stone,"round_caps",.052,4)
    finish(shape.rect(-1.04,2.84,-.36,.58,.15,.66),stone,"round_caps",.052,4)
    plate = shape.profile(-.85,1.58,.215,.124,[(-.16,0),(.06,0),(.14,.14),(.14,1.15),
        (.02,1.31),(-.16,1.31),(-.24,1.13),(-.24,.16)])
    finish(plate,iron,"round_caps",.032,5)

    # Full-size scroll joins the back plate twice and supports the cantilever.
    # In local coordinates depth controls arc length, not the radius twice.
    bend = rod(-.88,1.69,.3,math.pi*.48,.039,90,arc=180,steps=24)
    rod(-.81,1.86,.305,math.radians(144)*.31,.024,90,color=bronze,arc=144,steps=15)
    rod(-.61,2.62,.3,math.radians(170)*.20,.030,90,color=iron,arc=-170,steps=18)
    rod(-.89,2.65,.30,1.76,.049,90)
    rod(.63,2.46,.30,math.radians(174)*.075,.021,90,color=bronze,arc=174,steps=16)
    rod(.63,2.45,.30,math.radians(180)*.046,.019,90,color=iron,arc=-180,steps=16)

    # Closed lantern bodies with independent support frame. Authentic geometry,
    # no postprocess painted-on ornament; the tint just separates the parts.
    roof = shape.profile(.63,2.11,.047,.51,[(-.295,0),(.295,0),(.30,.055),
        (.12,.20),(.028,.266),(-.028,.266),(-.12,.20),(-.30,.055)])
    finish(roof,iron,"round_caps",.018,3)
    shade = shape.profile(.63,1.64,.091,.42,[(-.148,0),(.148,0),(.219,.46),(-.219,.46)])
    finish(shade,enamel,"round_caps",.023,3)
    finish(shape.rect(.63,2.09,.048,.56,.055,.51),bronze,"round_caps",.016,3)
    for x in (.43,.83):
        finish(shape.rect(x,1.62,.51,.029,.49,.026),iron,"round_caps",.006,2)
    finish(shape.rect(.63,1.59,.08,.36,.060,.44),iron,"round_caps",.018,3)
    finish(shape.rect(.63,1.56,.10,.27,.058,.40),bronze,"round_caps",.018,3)

    empty = need(call("anvil.create",document_id=DOC_ID,dry_run=False))["document"]
    before = need(call("anvil.apply",document=empty,expected_revision=1,
                       operations=shape.edits,dry_run=False))["document"]
    more = deepcopy(plate)
    more["finish"]["amount"] = .045
    applied = need(call("anvil.apply",document=before,expected_revision=before["revision"],
                        operations=[dict(op="replace",prism=more)],dry_run=False))["document"]
    invalid = call("anvil.apply",document=applied,expected_revision=applied["revision"],
                   operations=[dict(op="depth",entity=plate["id"],value=.05)],dry_run=False)
    assert invalid["errors"]==["ANVIL_ROUND_RADIUS"] and "document" not in invalid["result"]
    too_tight = deepcopy(bend)
    too_tight["depth"] = .10
    rotated = call("anvil.apply",document=applied,expected_revision=applied["revision"],
                   operations=[dict(op="replace",prism=too_tight)],dry_run=False)
    assert rotated["errors"]==["ANVIL_ARC_PROFILE_CROSSES_AXIS"]
    path = OUT/"lantern.anvil.scene.json"
    save(path,applied)
    reopened = json.loads(path.read_bytes())
    assert reopened["revision"]==before["revision"]+1
    mesh = need(call("anvil.inspect",document=reopened,dry_run=False))["geometry"]
    count = verify(mesh)
    byid = {m["id"]:m for m in mesh["objects"]}
    p = byid[plate["id"]]
    n = len(plate["ring"])
    assert len(p["points"])==2*(plate["finish"]["steps"]+1)*n
    assert abs(p["points"][n*plate["finish"]["steps"]][2]-.260)<1.e-8
    assert {t[3] for t in p["triangles"]}=={1,2,*[x[0] for x in plate["ring"]]}
    b = byid[bend["id"]]["points"]
    assert len(b)==25*len(bend["ring"])
    # Rigid orbit in world XY, with unchanged local thickness in Z.
    for i,v in enumerate(b):
        radius = .48-bend["ring"][i%10][2]
        assert abs(math.hypot(v[0]+.88,v[1]-(1.69+.48))-radius)<1.e-8
    report = dict(owner="ANVIL_PROPS",stat="MCP_HOST_PASS",revision=reopened["revision"],
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),solids=count,
        round_methods=["convex_caps"],sweep_methods=["circular_vertical","circular_horizontal"],
        material_authoring=False,derived={},bad_bevel=invalid["result"]["receipt"],
        bad_arc=rotated["result"]["receipt"])
    for name,yaw,target,dist in (("lantern",.40,(-.21,1.47,.23),5.1),
                                ("scroll",.55,(-.1,2.22,.30),3.45)):
        glb,triangles=pack(mesh,yaw,target,dist,tint)
        (OUT/(name+".glb")).write_bytes(glb)
        report["derived"][name] = dict(sha256=hashlib.sha256(glb).hexdigest(),triangles=triangles)
    save(OUT/"receipt.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    main()
