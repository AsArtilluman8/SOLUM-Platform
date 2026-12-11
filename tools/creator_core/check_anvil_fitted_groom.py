#!/usr/bin/env python3
"""Build a revisioned Pins-inspired groom on the measured Anvil scalp."""
import argparse
from copy import deepcopy
import json
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from anvil_portrait import Portrait, ellipse
from anvil_surface_witness import TriangleWitness
from check_anvil_architecture import Design, call, need, pack, save, verify
from check_anvil_custom_head import ROUNDED_FIGURE, sha, skin_wrap
from check_anvil_portrait_face import front_field
from check_anvil_scalp_fit import OUT as SCALP
from review_anvil_character import glb_chunks, material_audit

PRIOR=SCALP.with_name("portrait_brunette_fitted_groom_23")
OUT=SCALP.with_name("portrait_brunette_fitted_groom_24")
TINT=(.035,.026,.026,0.,.55)
FRINGE_EDGE=[(-.097,1.550),(-.076,1.555),(-.050,1.557),(-.026,1.555),(0.,1.552),
             (.026,1.551),(.051,1.553),(.076,1.552),(.097,1.544)]


def surface_inputs():
    doc=SCALP/"scalp_support.anvil.scene.json"
    man=ROUNDED_FIGURE/"hero.anvil.character.json"
    native=json.loads((ROUNDED_FIGURE/"native_refined.json").read_text())
    proof=json.loads((SCALP/"scalp_support_audit.json").read_text())
    assert sha(doc)==proof["loft_source_sha256"]
    assert sha(man)==proof["head_source_sha256"]==native["source_sha256"]
    return json.loads(doc.read_text()), native["geometry"], sha(man)


def front_envelope(*surfaces):
    fields=[front_field(o) for o in surfaces]
    def sample(xy):
        values=[f(xy) for f in fields]
        return [max((x for x in hit if x is not None),default=None) for hit in zip(*values)]
    return sample


def fringe(design,surface):
    ring=FRINGE_EDGE+[(.099,1.574),(.096,1.601),(.077,1.627),(.048,1.653),
                      (0.,1.667),(-.042,1.657),(-.071,1.639),(-.092,1.614),(-.101,1.581)]
    centres=[(-.072,1.567,.059,.051),(0.,1.569,.075,.065),(.072,1.566,.058,.053),
             (-.051,1.625,.059,.059),(.052,1.624,.063,.061),(0.,1.655,.060,.048),
             (0.,1.602,.099,.032),(.047,1.550,.037,.035)]
    tight=FRINGE_EDGE[1:-1]+[(x,1.601) for x in (-.052,-.026,0.,.026,.052)]
    sample=ring+tight+[(x,y) for y in (1.562,1.580,1.598,1.618,1.637,1.651)
               for x in (-.084,-.069,-.047,-.024,0.,.024,.047,.069,.084)
               if abs(x)<.101-.72*max(0.,y-1.61)]
    hits=list(zip(sample,surface(sample)))
    evidence=[(q,z) for q,z in hits if z is not None]
    assert len(evidence)>38
    def basis(x,y):
        return [1.,*(max(0.,1.-((x-a)/w)**2-((y-b)/h)**2)**2 for a,b,w,h in centres)]
    matrix=np.asarray([basis(*p) for p,z in evidence])
    target=np.asarray([z+(.0009 if y<1.560 else .004) for (_,y),z in evidence])
    reg=np.diag([0.]+[.14]*len(centres))
    emphasis=np.asarray([3.5 if q in tight else 1. for q,_ in evidence])
    base,*relief=np.linalg.lstsq(np.vstack((matrix*emphasis[:,None],reg)),
                np.r_[target*emphasis,np.zeros(len(centres)+1)],rcond=None)[0]
    assert abs(base)<.22 and sum(abs(x) for x in relief)<.52, (base,relief.tolist())
    profile=design.d.profile(0.,0.,float(base-.020),.020,ring)
    return design.part("hair.fringe",profile,TINT,mode="warp",steps=2,
                       stamps=[[a,b,w,h,float(z)] for (a,b,w,h),z in zip(centres,relief)])


def rooted_shapes(design,cap,surface):
    roots={}
    for sign,label in ((-1.,"l"),(1.,"r")):
        stem_xy=(sign*.080,1.606)
        stem=surface([stem_xy])[0]
        assert stem is not None
        loft=[(*stem_xy,stem-.001), (sign*.095,1.573,stem+.011),
              (sign*.110,1.529,stem+.007), (sign*.109,1.475,stem-.005),
              (sign*.105,1.421,stem+.008)]
        if label=="r":loft.extend([(sign*.104,1.368,stem+.023),(sign*.107,1.311,stem+.033)])
        else:loft.append((sign*.103,1.383,stem+.016))
        width=[.007,.012,.013,.012,.011]+([.009,.0027] if label=="r" else [.0027])
        # Keep the curtain off the ears and shoulder. Sample the entire
        # local width, not just the spine center.
        for i,(x,y,z) in enumerate(loft):
            if not i:continue
            skin=surface([(x+w*width[i],y) for w in (-.80,0.,.80)])
            front=max((v for v in skin if v is not None),default=-1.)
            loft[i]=(x,y,max(z,front+.0085))
        key="hair.lock."+label
        piece=design.strand(key,loft,width,[.006,.007,.007,.006,.006]+([.005,.0027] if label=="r" else [.0027]),
                   TINT,steps=4,guide=(0.,0.,1.),profile=ellipse(.10,.10,12))
        roots[key]=dict(entity=piece["id"],root=list(loft[0]),contact_surface="crown_front")
        # Lateral scan in the scalp frame. This places the root on the
        # measured cap, not on a guessed bun transform from old anatomy.
        xy=(.001 if label=="l" else -.008,1.621 if label=="l" else 1.633)
        rotated={**cap,"points":[[z,y,sign*x] for x,y,z in cap["points"]]}
        side=front_field(rotated)([xy])[0]
        assert side is not None and .040<side<.125
        x,y,z=sign*(side-.002),xy[1],xy[0]
        spine=[(x,y,z),(x+sign*.014,y+.012,z-.012),(x+sign*.033,y+.027,z-.023),
               (x+sign*.051,y+.042,z-.028),(x+sign*.061,y+.053,z-.027),
               (x+sign*.065,y+.061,z-.021),(x+sign*.067,y+.064,z-.015)]
        key="hair.bun."+label
        piece=design.strand(key,spine,[.010,.029,.042,.042,.036,.023,.007],
                 [.009,.025,.035,.036,.031,.021,.007],TINT,
                 steps=4,roll=[-17,-8,6,16,27,34,40],profile=ellipse(.1,.1,20))
        roots[key]=dict(entity=piece["id"],root=list(spine[0]),contact_surface="crown_lateral")
    return roots


def cook():
    support,g,body_sha=surface_inputs()
    skull=g["objects"][0]
    cap=need(call("anvil.inspect",document=support,dry_run=False))["geometry"]["objects"][0]
    surface=front_envelope(skull,cap)
    p=Portrait(Design())
    # Keep stable IDs distinct from that of the existing support.
    p.d.edits[:]=[None]
    fringe(p,surface)
    roots=rooted_shapes(p,cap,surface)
    prior_recipe=PRIOR/"brunette_groom.anvil.scene.json"
    assert sha(prior_recipe)==json.loads((PRIOR/"groom_roles.json").read_text())["source_sha256"]
    old=json.loads(prior_recipe.read_text())
    operations=[dict(op="replace",prism=edit["prism"]) for edit in p.d.edits[1:]]
    design=need(call("anvil.apply",document=old,expected_revision=old["revision"],
                    operations=operations,dry_run=False))["document"]
    parts=need(call("anvil.inspect",document=design,uv0=True,dry_run=False))["geometry"]
    assert verify(parts)==6
    role={ident:name for name,ident in p.tags.items()}
    role[cap["id"]]="hair.cap"
    by_name={role[o["id"]]:o for o in parts["objects"]}
    assert by_name["hair.cap"]==cap
    witness=TriangleWitness(cap["points"],cap["triangles"])
    for name,root in roots.items():
        o=by_name[name]
        assert o["uv0Basis"]=="SPINE_ARCLENGTH_PERIODIC_V1"
        where=witness.closest(np.asarray(root["root"]))
        assert where["distance_m"]<.005, (name,where)
        root["nearest_crown_distance_mm"]=where["distance_m"]*1000
    check_fringe=front_field(by_name["hair.fringe"])
    test_xy=FRINGE_EDGE[1:-1]+[(x,1.601) for x in (-.052,-.026,0.,.026,.052)]
    fz,sz=check_fringe(test_xy),surface(test_xy)
    fringe_gaps=[(a-b)*1000 for a,b in zip(fz,sz) if a is not None and b is not None]
    assert len(fringe_gaps)>=9 and min(fringe_gaps)>-7.5 and max(fringe_gaps)<11., fringe_gaps
    OUT.mkdir(exist_ok=False)
    path=OUT/"brunette_groom.anvil.scene.json"
    save(path,design)
    save(OUT/"groom_roles.json",dict(role=role,root_sites=roots,fringe_front_samples_mm=fringe_gaps,
                                  source_body_sha256=body_sha,source_sha256=sha(path)))
    print("PASS: six editable hair parts and four measured root seats",flush=True)


def surface_chart(mesh,cap_document):
    # The face IDs distinguish the ends/rims; never switch to another
    # world projection when a curved outward normal crosses a threshold.
    pos=np.asarray(mesh["points"])
    tri=np.asarray(mesh["triangles"])
    pts=pos[tri[:,:3]]
    span=pos.max(0)-pos.min(0)
    xyz=(pts-pos.min(0))/span
    if mesh["id"]=="hair.cap":
        cap=cap_document["entities"][0]
        keys=np.asarray(cap["finish"]["stations"])
        guide=np.interp(pts[...,2],cap["origin"][2]+keys[:,0]*cap["depth"],keys[:,4])
        angle=np.arctan2(pts[...,0],pts[...,1]-guide)/(2.*math.pi)
        uv=np.stack((angle,1.-xyz[...,2]),axis=-1)
        wrap=np.ptp(uv[...,0],axis=1)>.5
        uv[wrap,:,0]+=uv[wrap,:,0]<0.
        back=tri[:,3]==1
        front=tri[:,3]==2
        uv[back]=xyz[back][:,:,[0,1]]
        uv[front]=xyz[front][:,:,[0,1]]
    else:
        uv=np.stack((xyz[...,0],1.-xyz[...,1]),axis=-1)
        rim=tri[:,3]>2
        dx=np.ptp(xyz[rim,:,0],axis=1)
        dy=np.ptp(xyz[rim,:,1],axis=1)
        raw=pts[rim]
        # Front/back are parallel sheets. Measure rim depth relative
        # to paired vertices so warp does not re-project its sides.
        xyz_map={}
        for x,y,z in pos:
            xyz_map.setdefault((round(x,8),round(y,8)),[]).append(z)
        local=np.asarray([[z-min(xyz_map[(round(x,8),round(y,8))]) for x,y,z in row] for row in raw])
        uv[rim]=np.stack((np.where((dx>=dy)[:,None],xyz[rim,:,0],xyz[rim,:,1]),local/.020),axis=-1)
    return uv.reshape(-1,2).tolist()


def preview():
    support,g,body_sha=surface_inputs()
    audit=json.loads((OUT/"groom_roles.json").read_text())
    model=OUT/"brunette_groom.anvil.scene.json"
    assert audit["source_body_sha256"]==body_sha and audit["source_sha256"]==sha(model)
    doc=json.loads(model.read_text())
    parts=need(call("anvil.inspect",document=doc,uv0=True,dry_run=False))["geometry"]["objects"]
    names=audit["role"]; meshes=[]
    for mesh in parts:
        copy=deepcopy(mesh);copy["id"]=names[copy["id"]];meshes.append(copy)
    body=g["objects"][0]; centre=g["headWeld"]["origin"]
    uv,skin,_=skin_wrap(body,centre)
    paint=dict(schema="solum.anvil.material",version=1,pattern="fibers",size=128,cells=14,seed=831,
               roughness=.66,metallic=0.,relief=.20,dark=[.010,.012,.019],light=[.048,.041,.052])
    tex=need(call("anvil.material.bake",recipe=paint,dry_run=False))["maps"]
    maps={"body":("diagnostic skin",skin),**{o["id"]:("midnight aubergine hair",tex) for o in meshes}}
    charts={"body":uv,**{o["id"]:surface_chart(o,support) for o in meshes if "uv0Corners" not in o}}
    context=dict(g,objects=[body,*meshes])
    derived={}
    for name,yaw in (("groom_front",0.),("groom_three_quarter",.70),("groom_profile",math.pi/2)):
        target=[0.,1.56,.025]
        raw,n=pack(context,yaw,target,.80,smooth=True,preview_maps=maps,authored_corner_uv=charts,
                   elevation=.002)
        gltf,data=glb_chunks(raw)
        result=material_audit(gltf,data,{})
        assert not result["collapsed_uv"], result["collapsed_uv"]
        path=OUT/(name+".glb");path.write_bytes(raw)
        derived[name]=dict(sha256=sha(path),triangles=n,renderables=len(context["objects"]),
                           camera=dict(yaw=yaw,target=target,distance=.80,elevation=.002))
    save(OUT/"groom_fibers.anvil.material.json",paint)
    save(OUT/"receipt.json",dict(source_sha256=sha(model),body_sha256=body_sha,solids=len(context["objects"]),
                                scope="HAIR_SILHOUETTE_AND_FIBER_DIRECTION_NOT_FINAL_FACE",derived=derived))
    print("PASS: three Vulkan inputs",flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=("cook","preview"))
    {"cook":cook,"preview":preview}[cli.parse_args().stage]()
