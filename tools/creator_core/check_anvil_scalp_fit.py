#!/usr/bin/env python3
"""Author a crown support loft against the existing C++-cooked scalp."""
import json
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from check_anvil_architecture import Design, call, need, save, verify
from check_anvil_custom_head import BASE, ROUNDED_FIGURE, sha

OUT = BASE / "portrait_brunette_scalp_fit_22"
DOC = "scene:22a00000-25a0-4a00-a110-200000000022"


def triangle_sections(body):
    points = np.asarray(body["points"])
    f = np.asarray(body["triangles"])[:, :3]
    tri = points[f]
    return tri.reshape(-1,3), np.roll(tri,1,axis=1).reshape(-1,3)


def cut(a,b,z,floor):
    cross = (a[:,2]<z)!=(b[:,2]<z)
    use = cross.reshape(-1,3).sum(axis=1)==2
    assert np.any(use)
    use = np.repeat(use,3)&cross
    p,q = a[use],b[use]
    uv = (p+(q-p)*((z-p[:,2])/(q[:,2]-p[:,2]))[:,None])[:,:2].reshape(-1,2,2)
    l,r = uv.transpose(1,0,2)
    spans=(l[:,1]<floor)!=(r[:,1]<floor)
    above=uv[uv[...,1]>=floor]
    k,w=l[spans],r[spans]
    clipped=k+(w-k)*((floor-k[:,1])/(w[:,1]-k[:,1]))[:,None]
    return np.concatenate((above,clipped))


def hull(points):
    p = sorted({tuple(x) for x in np.round(points,9)})
    assert len(p)>3
    def half(rows):
        out=[]
        for c in rows:
            while len(out)>1:
                a,b=out[-2:]
                if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1.e-12:
                    break
                out.pop()
            out.append(c)
        return out[:-1]
    return np.asarray(half(p)+half(reversed(p)))


def radii(poly,rays):
    # Positive ray exits of a convex CCW section containing the origin.
    e=np.roll(poly,-1,axis=0)-poly
    numerator=e[:,0]*poly[:,1]-e[:,1]*poly[:,0]
    assert np.all(numerator<0.)
    d=rays[:,1:]*e[:,0]-rays[:,:1]*e[:,1]
    return np.divide(numerator,d,out=np.full_like(d,np.inf),where=d< -1.e-12).min(axis=1)


def cap_author(body):
    a,b=triangle_sections(body)
    d=Design()
    z=np.array([-.099,-.088,-.072,-.055,-.035,-.010,.017,.041,.065,.087,.106,.123,.136,.144,.151])
    yaw=2.*math.pi*np.arange(24)/24.
    rays=np.column_stack((np.cos(yaw),np.sin(yaw)))
    keys,weights,measure=[],[],[]
    # Copy the actual crown above the hairline, retaining a small exact
    # margin; endpoints taper toward nape / upper fringe respectively.
    for q in z:
        f=1.534+.027*np.clip((q+.06)/.17,0.,1.)
        samples=cut(a,b,float(np.clip(q,-.083,.140)),float(f))
        poly=hull(samples)
        centre=(np.min(poly,axis=0)+np.max(poly,axis=0))*.5
        poly-=centre
        r=radii(poly,rays)
        span=float(np.max(r))
        # Keep the inner rim attached while the outward hair profile has
        # room for fibre detail. Interior overlap is intentional volume.
        mm=np.where(rays[:,1]>=0.,.0065,.003)
        keys.append([(q-z[0])/(z[-1]-z[0]),span/.1,span/.1,*centre])
        weights.append(((r+mm)/span).tolist())
        measure.append(dict(z_m=float(q),skin_top_y_m=float((poly+centre)[:,1].max()),
                            top_margin_m=float(mm[6]),skin_section_width_m=float(np.ptp(poly[:,0]))))
    op=d.profile(0.,0.,z[0],z[-1]-z[0],(rays*.1).tolist())
    op["finish"]=dict(mode="loft",steps=2,stations=keys,radial=dict(samples=2,pivot=[0.,0.],weights=weights))
    return d,measure


def main():
    model=ROUNDED_FIGURE/"hero.anvil.character.json"
    src=json.loads((ROUNDED_FIGURE/"native_refined.json").read_text())
    assert src["source_sha256"]==sha(model)
    body=src["geometry"]["objects"][0]
    d,measure=cap_author(body)
    blank=need(call("anvil.create",document_id=DOC,dry_run=False))["document"]
    doc=need(call("anvil.apply",document=blank,expected_revision=blank["revision"],
                  operations=d.edits,dry_run=False))["document"]
    geometry=need(call("anvil.inspect",document=doc,dry_run=False))["geometry"]
    assert verify(geometry)==1
    cap=geometry["objects"][0]
    p,q=(np.asarray(x["points"]) for x in (cap,body))
    assert .004 < p[:,1].max()-q[:,1].max() < .012
    a,b=triangle_sections(cap)
    c,s=triangle_sections(body)
    compare=[]
    for z in np.linspace(-.064,.130,23):
        # Exact cross sections of the two native meshes. Exclude the
        # intended lower inner edge and check the crown separately.
        f=1.582
        cp,sk=(cut(u,v,z,f) for u,v in ((a,b),(c,s)))
        compare.append([float(z),float(cp[:,1].max()-sk[:,1].max())])
    values=np.asarray(compare)[:,1]
    assert values.min()>.003 and values.max()<.013, compare
    OUT.mkdir(exist_ok=False)
    asset=OUT/"scalp_support.anvil.scene.json"
    save(asset,doc)
    save(OUT/"scalp_support_audit.json",dict(scope="CENTRAL_CROWN_ONLY_NOT_HAIRSTYLE",head_source_sha256=sha(model),
         loft_source_sha256=sha(asset),cap_max_raise_mm=float((p[:,1].max()-q[:,1].max())*1000),
         finite_section_gap_mm=[float(values.min()*1000),float(values.max()*1000)],slices=compare,stations=measure,
         triangles=len(cap["triangles"]),status="NATIVE_TOPOLOGY_AND_CENTRAL_CROWN_VERIFIED",
         remaining=["nape/fringe silhouette and clearance","side locks and puffs","fibre flow material","Vulkan visual proof"]))
    print(json.dumps(dict(crown_minmax_mm=[float(values.min()*1000),float(values.max()*1000)],
                          crown_triangles=len(cap["triangles"]),sha256=sha(asset))))


if __name__=="__main__":
    main()
