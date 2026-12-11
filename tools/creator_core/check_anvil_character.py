#!/usr/bin/env python3
"""MCP creates and resizes a licensed source topology; no Blender app dependency."""
from copy import deepcopy
import hashlib
import json

from check_anvil_architecture import ROOT, call, need, pack, save

OUT = ROOT/"_work/anvil_3d_20261121/character_01"
MODEL = "model:22a00000-25a0-4a00-a110-000000000001"


def bounds(points):
    return [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    base = need(call("anvil.character.create",model_id=MODEL,dry_run=False))["character"]
    changes = dict(character=base,expected_revision=base["revision"],torso_width=.8,height_scale=1.045,dry_run=False)
    reject = call("anvil.character.shape",**dict(changes,torso_width=2))
    assert not reject["ok"] and reject["errors"]==["ANVIL_CHARACTER_TORSO_WEIGHT"]
    grown = need(call("anvil.character.shape",**changes))["character"]
    stale = call("anvil.character.shape",**dict(changes,character=grown))
    assert not stale["ok"] and stale["errors"]==["SCENE_REVISION_STALE"]
    local = OUT/"hero.anvil.character.json"
    save(local,grown)
    old = need(call("anvil.character.inspect",character=base,dry_run=False))["geometry"]
    new = need(call("anvil.character.inspect",character=json.loads(local.read_bytes()),dry_run=False))["geometry"]
    assert old["documentId"] == new["documentId"]==MODEL and new["revision"]==old["revision"]+1
    evidence = {}
    for a,b in zip(old["objects"],new["objects"]):
        assert a["id"]==b["id"] and a["sourceVertices"]==b["sourceVertices"] and a["triangles"]==b["triangles"]
        assert len(set(b["sourceVertices"]))==len(b["sourceVertices"])
        w = sum(abs(p[0]-q[0])>1.e-6 for p,q in zip(a["points"],b["points"]))
        if b["id"] in ("body","garment"):
            assert w>150
        lo,hi= bounds(b["points"])
        evidence[b["id"]]=dict(vertices=len(b["points"]),triangles=len(b["triangles"]),changed_width=w,bounds=[lo,hi])
    body_min,body_max=evidence["body"]["bounds"]
    assert abs(body_min[1])<1.e-6 and 1.5<body_max[1]<2.2
    scene = deepcopy(new)
    # Side-by-side views of two revisions; vertex topology comes wholly from C++.
    scene["objects"]=[]
    for variation,offset in ((old,-.72),(new,.72)):
        for obj in variation["objects"]:
            item = dict(obj,placementId="base" if offset<0 else "sculpt",
                        points=[[x+offset,y,z] for x,y,z in obj["points"]])
            scene["objects"].append(item)
    palette=dict(body=(.36,.405,.44,0.,.62), garment=(.055,.145,.19,.0,.84), eyes=(.24,.27,.31,.0,.62))
    report=dict(owner="ANVIL_CHARACTER",stat="MCP_HOST_PASS", revision=new["revision"],
        source_sha256=hashlib.sha256(local.read_bytes()).hexdigest(),solids=len(new["objects"]),derived={},
        topology="SAME_PINNED_VERTEX_ORDER",parts=evidence,licensed_base="MakeHuman CC0, a8bc2d54",
        rig=False,material_authoring=False)
    for name,geometry,angle,target,distance in (
        ("character_compare",scene,.10,(0,.86,0),3.15),("character_side",new,1.29,(0,.94,0),2.85)):
        glb,n=pack(geometry,angle,target,distance,palette,smooth=True)
        (OUT/(name+".glb")).write_bytes(glb)
        report["derived"][name]=dict(sha256=hashlib.sha256(glb).hexdigest(),triangles=n,
                                    renderables=len(geometry["objects"]))
    save(OUT/"receipt.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    main()
