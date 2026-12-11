#!/usr/bin/env python3
"""Independent native face package; preserves the cup, clothes, and paused hand."""

import argparse
from copy import deepcopy
import hashlib
import json
import math
import numpy as np

from anvil_portrait import Portrait, ellipse
from check_anvil_architecture import Design, call, need, save, verify, pack
from check_anvil_brunette import FACE04, author, materials, xyz
from check_anvil_grip_contact import CASE


OUT=CASE.with_name('portrait_brunette_face_05')
SKIN=(.63,.315,.255,0.,.56)


def replace(doc,ops):
    return need(call('anvil.apply',document=doc,expected_revision=doc['revision'],
                     operations=ops,dry_run=False))['document']


def measure(doc,part,coords):
    rays=[dict(op='ray',axis='z',at=list(p)) for p in coords]
    data=need(call('anvil.measure',document=doc,entity=part,queries=rays,dry_run=False))['measure']['queries']
    return [q['spans'][-1][1] if q['status']=='MEASURED' and q['spans'] else None for q in data]


def front_field(mesh):
    """Reuse a native-cooked face for all feature anchors in one transaction."""
    verts=np.asarray(mesh['points'])
    a,b,c=verts[np.asarray(mesh['triangles'])[:,:3]].transpose(1,0,2)
    ab,ac=b-a,c-a
    determinant=ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0]
    valid=np.abs(determinant)>1.e-12
    a,ab,ac,det=a[valid],ab[valid],ac[valid],determinant[valid]
    def sample(coords):
        points=[]
        for x,y in coords:
            dx=x-a[:,0]; dy=y-a[:,1]
            u=(dx*ac[:,1]-dy*ac[:,0])/det
            v=(ab[:,0]*dy-ab[:,1]*dx)/det
            hit=(u>=-1.e-9)&(v>=-1.e-9)&(u+v<=1.+1.e-9)
            z=a[:,2]+u*ab[:,2]+v*ac[:,2]
            points.append(float(z[hit].max()) if hit.any() else None)
        return points
    return sample


def preserved_delta(a,b):
    if isinstance(a,dict) and isinstance(b,dict) and a.keys()==b.keys():
        return max((preserved_delta(a[k],b[k]) for k in a),default=0.)
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        return max((preserved_delta(x,y) for x,y in zip(a,b,strict=True)),default=0.)
    if type(a) in (int,float) and type(b) in (int,float):
        return abs(a-b)
    return 0. if a==b else float('inf')


def eye_map(w,h,offset,tuned=False,*,iris_radius=None):
    """Sclera, fibers in iris and pupil share one curved textured surface."""
    side=128; rgb=bytearray(); mr=bytearray(); normals=bytearray()
    ox,oy=offset if isinstance(offset,tuple) else (offset,-.001)
    radius=iris_radius if iris_radius is not None else (.034 if tuned else .031)
    for v in range(side):
        y=(.5-(v+.5)/side)*2.2*h
        for u in range(side):
            x=((u+.5)/side-.5)*2.2*w
            dx,dy=x-ox,y-oy
            angle=math.atan2(dy,dx)
            r=math.hypot(dx,dy)/radius
            limit=lambda n:max(0.,min(1.,n))
            ring=limit((1.-r)*62.)
            pupil=limit((.39-r)*65.)
            streak=.43*math.sin(53.*angle+.6*math.sin(17.*angle)+7.*r)+.32*math.sin(109.*angle-10.*r)+.25*math.sin(29.*angle+5.*r)
            tone=limit(.51+.19*streak+.15*math.exp(-((r-.55)/.21)**2)-.33*limit((r-.87)*10.))
            sclera=(.80,.77,.73) if tuned else (.86,.812,.74)
            amber=tuple(a+(b-a)*tone for a,b in zip((.18,.071,.037),(.75,.47,.19),strict=True)) if tuned else tuple(
                a+(b-a)*tone for a,b in zip((.23,.085,.039),(.83,.56,.21),strict=True))
            base=tuple((s*(1.-ring)+a*ring)*(1.-pupil)+p*pupil for s,a,p in zip(sclera,amber,(.075,.046,.035)))
            if tuned:
                catchlight=.72*math.exp(-((dx+.009)/.0043)**2-((dy-.012)/.005)**2)
                base=tuple(a+(b-a)*catchlight for a,b in zip(base,(.94,.91,.85)))
            rgb.extend(round(255*limit(c)) for c in base)
            mr.extend((255,64,0)); normals.extend((128,128,255))
    return dict(size=side,baseColorSrgb=rgb.hex(),metallicRoughnessLinear=mr.hex(),normalLinear=normals.hex())


def author_features(doc,parts,tuned=False):
    native={e['id']:e for e in doc['entities']}
    head=deepcopy(native[parts['head.surface']]); head['finish']['steps']=2
    # Shawled back unchanged: negative orbit stamps and positive cheek/philtrum relief.
    head['finish']['frontStamps']=([[-.113,.055,.100,.082,-.018],[.12,.064,.100,.086,-.019],
        [-.116,-.041,.128,.114,.015],[.122,-.049,.122,.124,.016],[0.,-.135,.124,.080,.012]] if tuned else
        [[-.113,.055,.102,.077,-.023],[.12,.064,.098,.078,-.021],
         [-.116,-.041,.103,.100,.021],[.122,-.049,.103,.106,.021],[0.,-.135,.110,.067,.015]])
    probes=[(-.113,.055),(.12,.064),(-.116,-.041),(.122,-.049),(0.,-.135)]
    cx,cy,_=head['origin']
    probes=[(cx+x,cy+y) for x,y in probes]
    before=measure(doc,head['id'],probes)
    sculpt=replace(doc,[dict(op='replace',prism=head)])
    after=measure(sculpt,head['id'],probes)
    assert all(z is not None for z in before+after),(before,after)
    delta=[b-a for a,b in zip(before,after)]
    assert all(d<-.006 for d in delta[:2]) and all(d>.006 for d in delta[2:]),delta
    shape=need(call('anvil.inspect',document=sculpt,dry_run=False))['geometry']
    sample=front_field(next(o for o in shape['objects'] if o['id']==head['id']))
    assert max(abs(a-b) for a,b in zip(sample(probes),after))<1.e-8
    p=Portrait(Design()); eye_uv={}; role_alias={}; rules={}
    def link(new,old):
        role_alias[new]=old
    def fine_strand(name,points,widths,depths,tint,steps):
        basis=.028
        piece=p.strand(name,points,widths,depths,tint,steps=steps,profile=ellipse(basis,basis,12))
        for row in piece['finish']['knots']:
            row[3]*=.1/basis; row[4]*=.1/basis

    s=FACE04
    for sign,label,org in ((-1,'l',0),(1,'r',1)):
        q=f'eye.{label}.'
        dx,dy=s.eye_offsets[org]
        x=s.origin[0]+sign*s.eye_separation/2+dx; y=s.origin[1]+s.eye_y+dy-.001
        w,h=(.074,.042 if label=='l' else .041) if tuned else (.072,.034 if label=='l' else .035)
        def around(a,b):
            return x+sign*w*a,y+h*b+.009*a
        center,inner,outer=sample([(x,y),around(-.94,0),around(.94,0)])
        assert all(z is not None for z in (center,inner,outer))
        z=min(center+.003,(inner+outer)/2-.009) if tuned else min(center+.007,(inner+outer)/2-.014)
        contour=[(2*a*w,2*(b*h*(.68+.32*(1.-a*a))+.009*sign*a)) for a,b in ellipse(1.,1.,24)]
        profile=((0,.32),(.18,.73),(.42,1.),(.68,.97),(.88,.88),(1,.69)) if tuned else ((0,.25),(.18,.70),(.43,1.),(.66,.90),(.85,.65),(1,.11))
        keys=[[t,s*.5,s*.5,0,0] for t,s in profile]
        # The iris and pupil live on the same continuous lens, not stacked solids.
        p.volume(q+'sclera',(x,y,z),(w,h,.021),(.82,.75,.70,0.,.25),contour=contour,stations=keys,steps=3)
        p.volume(q+'outline',(x,y,z-.006),(w,h,.015),(.073,.028,.035,0.,.64),
                 contour=[(u*1.055,v*1.105) for u,v in contour],stations=keys,steps=2)
        eye_uv[q+'sclera']=(x,y,w,h,.011 if tuned else s.gaze[0])
        rules[label]=dict(socket_m=center,inner_skin_m=inner,outer_skin_m=outer,authored_lens_center_m=z)
        strips=(('upper_lid','upper_lid',[(-.98,.02),(-.64,.57),(-.16,.89),(.39,.91),(.79,.59),(.99,.02)],
                 [.0019,.0038,.0055,.0062,.0054,.002],(.041,.013,.027,0.,.53)),
                ('lower_lid','iris_rim',[(-.96,-.06),(-.65,-.41),(-.19,-.68),(.38,-.66),(.77,-.41),(.98,.00)],
                 [.0015,.004,.006,.0055,.0038,.0015],(.53,.232,.192,0.,.57)),
                ('crease','iris',[(-.66,1.19),(-.24,1.30),(.25,1.36),(.64,1.22),(.88,.89)],
                 [.0015,.0026,.0032,.0025,.0012],(.36,.132,.139,0.,.70)),
                ('tear_duct','pupil',[(-1.03,-.05),(-.93,-.13),(-.86,.00)],
                 [.0015,.0038,.0015],(.57,.21,.213,0.,.52)),
                ('waterline','spark',[(-.67,-.40),(-.25,-.64),(.16,-.71),(.59,-.54),(.80,-.27)],
                 [.0012,.0017,.002,.0015,.0012],(.58,.30,.26,0.,.39)))
        for name,key,marks,radii,tint in strips:
            if tuned and name=='waterline' and label=='l':
                continue
            if tuned and name in ('upper_lid','lower_lid'):
                # Softer transition at the corners; move the lower rim just under the opening.
                marks=[(a,b*(1.06 if name=='lower_lid' else .95)) for a,b in marks]
                radii=[r*.88 for r in radii]
            world=[around(a,b) for a,b in marks]
            # At the corner the contour is skin-supported; the iris texture cannot lift it.
            depths=sample(world)
            assert all(a is not None for a in depths)
            lens_edge=(.013 if tuned else .008)
            path=[(vx,vy,max(d,z+(lens_edge if name in ('upper_lid','lower_lid','waterline') else .003))+.0013)
                  for (vx,vy),d in zip(world,depths)]
            fine_strand(q+name,path,radii,[r*.65 for r in radii],tint,3)
            link(q+name,q+key)

    x,y=s.origin[0],s.origin[1]+s.mouth_y+.002
    # Cupid bow: upper and lower lip are separately editable, both connected visually at the corners.
    for n,old,marks,radii,tint in (
        ('mouth.upper_lip','mouth.seam',[(-.062,-.003),(-.035,.010),(-.013,.014),(.001,.009),(.023,.012),(.045,.004),(.062,-.004)],
         [.003,.008,.010,.008,.009,.006,.002],(.51,.119,.132,0.,.49)),
        ('mouth.lower_lip','mouth.lower_lip',[(-.061,-.007),(-.036,-.014),(-.007,-.021),(.024,-.019),(.046,-.012),(.061,-.006)],
         [.0025,.007,.011,.010,.006,.002],(.68,.222,.208,0.,.45))):
        if tuned:
            marks=[(a*.93,b*.78) for a,b in marks]
            radii=[r*.85 for r in radii]
        xy=[(x+a,y+b) for a,b in marks]
        depths=sample(xy)
        assert all(v is not None for v in depths)
        points=[(u,v,z+(.0038 if tuned else .005)+r*.65) for (u,v),z,r in zip(xy,depths,radii)]
        fine_strand(n,points,radii,[r*.90 for r in radii],tint,4)
        link(n,old)
    if tuned:
        xy=[(x+a,y+b) for a,b in ((-.052,-.003),(-.029,-.004),(-.008,-.005),(.016,-.005),(.038,-.004),(.052,-.003))]
        depths=sample(xy); assert all(v is not None for v in depths)
        fine_strand('mouth.inner_seam',[(u,v,z+.0065) for (u,v),z in zip(xy,depths)],
                    [.0015,.0048,.0056,.0053,.0036,.0015],[.0012,.0024,.0027,.0024,.0019,.0012],
                    (.101,.025,.033,0.,.73),3)
        link('mouth.inner_seam','eye.l.spark')

    operations=[]; face_palette={}; aliases={}
    for name,new_id in p.tags.items():
        old_name=role_alias.get(name,name); old_id=parts[old_name]
        prism=deepcopy(next(e['prism'] for e in p.d.edits if e['prism']['id']==new_id));prism['id']=old_id
        operations.append(dict(op='replace',prism=prism));face_palette[old_id]=p.palette[new_id]
        aliases[name]=old_id
    if tuned:
        # Extend the existing volume beneath the clothing, not a flat patch in screen space.
        # Boundary chosen from inverse camera rays through the measured missing backing.
        collar=deepcopy(native[parts['garment.choker']]); ring=[xyz(a,b,0.)[:2] for a,b in
            [(340,447),(372,459),(408,449),(430,437),(441,455),(443,483),(465,519),(480,581),
             (472,642),(350,654),(285,638),(244,594),(240,551),(261,518),(303,498),(329,509)]]
        if sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1]))<0.:
            ring.reverse()
        collar['ring']=[[3+i,*p] for i,p in enumerate(ring)]
        operations.append(dict(op='replace',prism=collar))
    final=replace(sculpt,operations)
    return final,face_palette,{aliases[n]:value for n,value in eye_uv.items()},aliases,dict(
        surface_depth_delta_m=delta,anchor_names=['orbit_l','orbit_r','cheek_l','cheek_r','philtrum'],eye=rules)


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--tuned',action='store_true')
    tuned=args.parse_args().tuned
    out=OUT.with_name('portrait_brunette_face_06') if tuned else OUT
    out.mkdir(exist_ok=True)
    if (out/'receipt.json').exists():
        raise ValueError('ANVIL_PORTRAIT_FACE_EVIDENCE_ALREADY_EXISTS')
    raw=(CASE/'brunette.anvil.scene.json').read_bytes(); doc=json.loads(raw)
    recipe=json.loads((CASE/'brunette.recipe.json').read_text())
    parts=recipe['parts']; p=author(detail=True,continuity=True)
    final,face_palette,eyes,aliases,proof=author_features(doc,parts,tuned)
    ids={v for k,v in parts.items() if k.startswith(('hand.','drink.','garment.','hair.'))}
    if tuned:
        ids.remove(parts['garment.choker'])
    prior={v['id']:v for v in doc['entities'] if v['id'] in ids}
    preserved={v['id']:v for v in final['entities'] if v['id'] in ids}
    numeric_drift=preserved_delta(prior,preserved)
    assert numeric_drift<1.e-12,numeric_drift
    scene=out/'brunette.anvil.scene.json';save(scene,final)
    geo=need(call('anvil.inspect',document=final,dry_run=False))['geometry']
    meshes={x['id']:x['points'] for x in geo['objects']}
    assert verify(geo)==len(parts)
    p.palette={k:tuple(v) for k,v in recipe['palette'].items()};p.palette.update(face_palette)
    maps,uv,material_info=materials(p,geo,out)
    for entity,(x,y,w,h,offset) in eyes.items():
        baked=eye_map(w,h,offset,tuned)
        uv[entity]=[(.5+(u-x)/(2.2*w),.5-(v-y)/(2.2*h)) for u,v,z in meshes[entity]]
        maps[entity]=('portrait_eye_ambertis_'+entity[-2:],baked)
        material_info[entity]=dict(baseColorSrgb=hashlib.sha256(bytes.fromhex(baked['baseColorSrgb'])).hexdigest())
    head=parts['head.surface']; vertex_tints={head:[]};p.palette[head]=(1.,1.,1.,0.,.54)
    for x,y,z in meshes[head]:
        front=min(1.,max(0.,(z-.060)/.065))
        crease=.21*math.exp(-((abs(x)-.118)/.074)**2-((y-1.711)/.039)**2)*front
        blush=.24*math.exp(-((abs(x)-.123)/.070)**2-((y-1.589)/.059)**2)*front
        vertex_tints[head].append([c+(a-c)*crease+(b-c)*blush for c,a,b in
                                   zip(SKIN[:3],(.35,.123,.128),(.72,.203,.186))])
    glb,tris=pack(geo,.035,xyz(384,358,.04),1.90,p.palette,smooth=True,elevation=.035,
                  preview_maps=maps,authored_uv=uv,vertex_tints=vertex_tints)
    (out/'brunette_front.glb').write_bytes(glb)
    save(out/'receipt.json',dict(owner='ANVIL_PORTRAIT_FACE_SCULPT',status='NATIVE_GEOMETRY_NOT_VISUALLY_ACCEPTED',
         prior_sha256=hashlib.sha256(raw).hexdigest(),source_sha256=hashlib.sha256(scene.read_bytes()).hexdigest(),
         solids=len(parts),linked_placements=1,face_parts=aliases,metrics=proof,material_maps=material_info,
         extended_existing_choker=tuned,
         preserved_entities=len(ids),preserved_numeric_drift=numeric_drift,
         derived=dict(brunette_front=dict(sha256=hashlib.sha256(glb).hexdigest(),
                                                                 triangles=tris,renderables=len(parts)))))
    print(json.dumps(proof))


if __name__=='__main__':
    main()
