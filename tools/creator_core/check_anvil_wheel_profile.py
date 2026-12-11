#!/usr/bin/env python3
"""Wheel gate: distinguish a connected Y, a radial fan, and axial dish."""
import argparse
import json
import math
from collections import Counter
from hashlib import sha256
from pathlib import Path

from check_anvil_architecture import ROOT, call, need, save

PIN = Path("/storage/emulated/0/Pictures/100PINT/Pins/756a1c672f75ea2adbab3685258f15da.jpg")


def reference_signature():
    # Luminance periodicity is corroboration for the visual trace, not a
    # classifier for arbitrary meshes or a depth estimate from grayscale.
    from PIL import Image
    with Image.open(PIN) as source:
        image=source.convert("L")
    angles=[i*math.tau/256 for i in range(256)]
    def strongest(x,y,r):
        samples=[image.getpixel((round(x+r*math.cos(t)),round(y+r*math.sin(t)))) for t in angles]
        return max(range(4,24),key=lambda k:abs(sum(v*complex(math.cos(k*t),math.sin(k*t))
                                                    for v,t in zip(samples,angles))))
    centers=[(161,465),(162,466),(163,467)]
    inner=Counter(strongest(x,y,r) for x,y in centers for r in (13,16))
    outer=Counter(strongest(x,y,r) for x,y in centers for r in (22,25))
    stems=inner.most_common(1)[0][0]
    tips=outer.most_common(1)[0][0]
    assert tips==2*stems and inner[stems]>=5 and outer[tips]>=5, (inner,outer)
    return dict(stems=stems,tips=tips,inner_votes=inner,outer_votes=outer,
                pin_sha256=sha256(PIN.read_bytes()).hexdigest())


def cuts(ring, coordinate):
    hits = []
    for i, (_, x, y) in enumerate(ring):
        _, u, v = ring[(i+1) % len(ring)]
        if (x <= coordinate < u) or (u <= coordinate < x):
            hits.append(y+(v-y)*(coordinate-x)/(u-x))
    hits.sort()
    assert len(hits)%2==0
    return list(zip(hits[::2], hits[1::2]))


def components(obj):
    parent = list(range(len(obj["points"])))
    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for a,b,c,_ in obj["triangles"]:
        parent[root(b)] = root(a)
        parent[root(c)] = root(a)
    return len({root(i) for i in range(len(parent))})


def audit(doc, geom):
    by_id = {o["id"]: o for o in geom["objects"]}
    wheel = [p for p in doc["entities"] if p["origin"][0]>.70 and
             abs(p["origin"][1]-.352)<1.e-7 and abs(p["origin"][2]-1.40)<1.e-7 and
             abs(p["yawDegrees"]-90)<1.e-7]
    tire,rim = sorted((p for p in wheel if p.get("finish",{}).get("mode")=="hollow"),
                      key=lambda p: max(math.hypot(x,y) for _,x,y in p["ring"]),reverse=True)
    spokes = [p for p in wheel if p.get("polar",{}).get("count",0)>5]
    assert spokes
    def radius(p):
        return max(math.hypot(x,y) for _,x,y in p["ring"])
    rr = radius(rim)
    lip = max(x for x,*_ in by_id[rim["id"]]["points"])
    def axial(lo,hi):
        points = [x for p in spokes for x,y,z in by_id[p["id"]]["points"]
                  if lo<=math.hypot(y-.352,z-1.40)/rr<=hi]
        assert points, [lo,hi]
        return max(points)
    stem, tip = axial(.17,.46), axial(.79,.99)
    motifs = [dict(id=p["id"],copies=p["polar"]["count"],
                   inside_intervals=len(cuts(p["ring"],rr*.34)),
                   outside_intervals=len(cuts(p["ring"],rr*.85)),
                   mesh_components=components(by_id[p["id"]])) for p in spokes]
    connected_y = len(motifs)==1 and all(m["inside_intervals"]==1 and m["outside_intervals"]==2 and
                                       m["mesh_components"]==m["copies"] for m in motifs)
    return dict(owner="ANVIL_WHEEL_STUDY",case_rev=doc["revision"],rim_to_tire=rr/radius(tire),
                motifs=motifs,connected_y=connected_y,stem_behind_lip_m=lip-stem,
                tip_behind_lip_m=lip-tip,axial_dish_m=tip-stem,
                dish_pass=.025<=tip-stem<=.115 and lip-tip>=-.002,
                dish_band="AUTHORING_ESTIMATE_FROM_FRONT_AND_REAR_3Q_NOT_MEASURED_PIN_DEPTH")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=("pins_coupe_04","pins_coupe_05"))
    args = p.parse_args()
    out = ROOT/"_work/anvil_3d_20261121"/args.case
    doc = json.loads((out/"coupe.anvil.scene.json").read_bytes())
    geom = need(call("anvil.inspect",document=doc,dry_run=False))["geometry"]
    r = audit(doc, geom)
    r["reference_signature"]=reference_signature()
    if args.case=="pins_coupe_04":
        assert not r["connected_y"] and not r["dish_pass"]
    else:
        assert r["connected_y"] and r["dish_pass"]
        assert r["motifs"][0]["copies"]==r["reference_signature"]["stems"]
    save(out/"wheel_profile_audit.json",r)
    print(json.dumps(r))


if __name__=="__main__":
    main()
