#!/usr/bin/env python3
"""Exercise the same native chart on a curved lock and a garment trim."""
import json
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from anvil_portrait import Portrait, ellipse
from check_anvil_architecture import Design, ROOT, call, need, pack, save, verify
from review_anvil_character import digest, glb_access, glb_chunks, material_audit

OUT=ROOT/"_work/anvil_3d_20261121/authoring_spine_uv_01"
DOC="scene:22a00000-25a0-4a00-a110-200000000030"


def audit(obj,spec):
    assert obj["uv0Basis"]=="SPINE_ARCLENGTH_PERIODIC_V1"
    face=np.asarray(obj["triangles"])
    uv=np.asarray(obj["uv0Corners"]).reshape(-1,3,2)
    assert len(face)==len(uv) and np.isfinite(uv).all() and np.min(uv)>=0. and np.max(uv)<=1.
    s,t=(uv[:,i]-uv[:,0] for i in (1,2))
    area2=s[:,0]*t[:,1]-s[:,1]*t[:,0]
    assert np.min(area2)>1.e-7
    count=len(spec["ring"])
    points=np.asarray(obj["points"]).reshape(-1,count,3)
    centre=points.mean(axis=1)
    v=np.r_[0., np.cumsum(np.linalg.norm(np.diff(centre,axis=0),axis=1))]
    v/=v[-1]
    side=face[:,3]>2
    assert np.allclose(uv[side,:,1],v[face[side,:3]//count],atol=1.e-11,rtol=0.)
    at_seam=side[:,None] & (face[:,:3]%count==0)
    assert np.array_equal(np.unique(uv[...,0][at_seam]),[0.,1.])
    assert np.min(np.diff(v))>0. and np.ptp(np.diff(v))>.019
    return dict(vertices=len(obj["points"]),triangles=len(face),min_chart_area2=float(np.min(area2)),
                arc_segments=len(v)-1,periodic_seam_corners=int(np.count_nonzero(at_seam)))


def main():
    p=Portrait(Design())
    tint=(.09,.06,.04,0.,.54)
    p.strand("curved hair lock",[(-.12,.22,.0),(-.105,.12,.025),(-.13,.015,.044),(-.10,-.15,.019)],
             [.019,.022,.018,.006],[.010,.009,.008,.004],tint,steps=4,profile=ellipse(.10,.10,12))
    p.strand("woven seam trim",[(.01,-.06,-.06),(.065,-.035,-.02),(.12,.035,.013),(.23,.054,.040)],
             [.015,.015,.014,.013],[.005,.006,.006,.006],tint,steps=4,profile=ellipse(.10,.10,12))
    blank=need(call("anvil.create",document_id=DOC,dry_run=False))["document"]
    model=need(call("anvil.apply",document=blank,expected_revision=blank["revision"],
                    operations=p.d.edits,dry_run=False))["document"]
    base=need(call("anvil.inspect",document=model,dry_run=False))["geometry"]
    new=need(call("anvil.inspect",document=model,uv0=True,dry_run=False))["geometry"]
    assert dict(new,objects=[{k:v for k,v in o.items() if k not in ("uv0Basis","uv0Corners")}
                             for o in new["objects"]])==base
    assert verify(new)==2
    results={}
    maps={}
    for (label,ident),pattern,o,spec in zip(p.tags.items(),("fibers","weave"),new["objects"],model["entities"],strict=True):
        assert o["id"]==spec["id"]==ident
        results[label]=audit(o,spec)
        st=dict(schema="solum.anvil.material",version=1,pattern=pattern,size=64,cells=8,seed=835,
                roughness=.53,metallic=0.,relief=.6,dark=(.035,.018,.013),light=(.27,.11,.068))
        maps[ident]=(label,need(call("anvil.material.bake",recipe=st,dry_run=False))["maps"])
    blob,n=pack(new,.5,[.057,.01,0.],.9,smooth=True,preview_maps=maps)
    gltf,data=glb_chunks(blob)
    for mesh,src in zip(gltf["meshes"],new["objects"],strict=True):
        acc=mesh["primitives"][0]["attributes"]["TEXCOORD_0"]
        assert np.array_equal(glb_access(gltf,data,acc,"VEC2",2)[2],np.float32(src["uv0Corners"]))
    assert n==sum(t["triangles"] for t in results.values())
    mat=material_audit(gltf,data,p.tags)
    assert not mat["collapsed_uv"]
    OUT.mkdir(exist_ok=False)
    path=OUT/"hair_and_trim.anvil.scene.json"
    save(path,model)
    (OUT/"hair_and_trim.glb").write_bytes(blob)
    save(OUT/"receipt.json",dict(status="NATIVE_AND_GLB_PASS",native=results,triangle_count=n,
        source_sha256=digest(path.read_bytes()),glb_sha256=digest(blob),device_visual="NOT_RUN",
        scope="SPINE_UV_ONLY_NOT_AUTOMATIC_UNWRAP_OR_TANGENT_GENERATION"))
    print(json.dumps(results))


if __name__=="__main__":
    main()
