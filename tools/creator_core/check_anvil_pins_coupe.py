#!/usr/bin/env python3
"""First repeatable Anvil tool test based on the user's three-view coupe Pin."""
import argparse
from copy import deepcopy
import hashlib
import json
import math

from check_anvil_architecture import ROOT, Design, call, need, pack, save, verify

OUT=ROOT/"_work/anvil_3d_20261121/pins_coupe_07"
DOC="scene:22a00000-25a0-4a00-a110-100000000001"

def fascia(d,paint,white,black,lamp,grille):
    # Approximate authored sections traced from the original three views.
    # All pieces use the same x/y frame and bow; no overlays on a solid cap.
    def mirrored(loop):
        return [(-x,y) for x,y in reversed(loop)]
    def centre(loop):
        return tuple(sum(p[i] for p in loop)/len(loop) for i in (0,1))
    outline=[(-.891,.245),(-.811,.168),(.811,.168),(.891,.245),(.901,.423),
             (.857,.575),(.766,.672),(.595,.741),(.311,.737),(.034,.697),
             (-.311,.736),(-.595,.74),(-.766,.672),(-.857,.575),(-.901,.423)]
    middle=[(-.395,.242),(.393,.237),(.475,.277),(.492,.341),(.451,.392),
            (.346,.419),(-.34,.414),(-.456,.388),(-.492,.332),(-.473,.28)]
    side=[(.559,.267),(.794,.256),(.843,.29),(.843,.379),(.806,.439),
          (.698,.47),(.576,.445),(.535,.405),(.526,.342)]
    kidney=[(.043,.484),(.103,.454),(.203,.457),(.275,.49),(.294,.545),
            (.269,.585),(.217,.603),(.084,.592),(.036,.552)]
    head=[(.329,.548),(.451,.548),(.630,.577),(.783,.613),(.75,.657),
          (.675,.695),(.553,.673),(.422,.641),(.347,.604)]
    openings=[("main_intake",middle,black),("side_intake_r",side,black),
              ("side_intake_l",mirrored(side),black),("kidney_r",kidney,black),
              ("kidney_l",mirrored(kidney),black),("lens_r",head,lamp),
              ("lens_l",mirrored(head),lamp)]
    stamps=[[0,.459,.96,.39,.128],[.48,.589,.40,.213,.034],
            [-.48,.589,.40,.213,.034]]
    holes=[]
    next_id=200
    for _,loop,_ in openings:
        holes.append([[next_id+i,*p] for i,p in enumerate(loop)])
        next_id+=len(loop)
    skin=paint(d.profile(0,0,2.161,.112,outline),white,mode="pierced",
               steps=1,stamps=stamps,holes=holes)
    parts=[]
    for name,loop,tint in openings:
        inlet_c=centre(loop)
        inset=.945 if name.startswith("lens") else .961
        inner=[(inlet_c[0]+(x-inlet_c[0])*inset,inlet_c[1]+(y-inlet_c[1])*inset) for x,y in loop]
        plate=paint(d.profile(0,0,2.168,.045 if name.startswith("lens") else .025,inner),tint,
                    mode="warp",steps=1,stamps=stamps)
        parts.append((name,inlet_c,plate["id"]))
    vanes=[]
    def limits(x):
        hits=sorted(a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0])
                    for a,b in zip(kidney,kidney[1:]+kidney[:1])
                    if min(a[0],b[0])<x<max(a[0],b[0]))
        assert len(hits)==2
        return hits
    for sign in (-1,1):
        for x in (.076,.106,.136,.166,.196,.226,.256):
            w=.006
            left,right=limits(x-w),limits(x+w)
            bottom=max(left[0],right[0])+.010
            top=min(left[1],right[1])-.009
            ring=[(x-w,bottom),(x+w,bottom+.003),(x+w,top-.003),(x-w,top)]
            vane=paint(d.profile(0,0,2.182,.040,ring if sign>0 else mirrored(ring)),
                       grille,mode="warp",steps=1,stamps=stamps)
            vanes.append((sign,[sign*x,(top+bottom)/2],vane["id"],top-bottom))
    return skin,parts,vanes


def check_fascia_blueprint(skin):
    # Authoring input sanity only. Native admission still owns triangulation
    # and the actual apertures, wall thickness, and visibility checks.
    outlines=[skin["ring"],*skin["finish"]["holes"]]
    loops=[[(x,y) for _,x,y in loop] for loop in outlines]
    assert len({i for loop in outlines for i,*_ in loop})==sum(map(len,loops))
    def edges(loop):
        return zip(loop,loop[1:]+loop[:1])
    def turn(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def inside(p,loop):
        return sum((a[1]>p[1])!=(b[1]>p[1]) and
                   p[0]<a[0]+(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])
                   for a,b in edges(loop))%2==1
    def cross(a,b,c,d):
        return turn(a,b,c)*turn(a,b,d)<0 and turn(c,d,a)*turn(c,d,b)<0
    for loop in loops:
        assert sum(a[0]*b[1]-b[0]*a[1] for a,b in edges(loop))>0
        assert all(math.dist(a,b)>=.01 for a,b in edges(loop))
        assert all(abs(turn(loop[i-1],p,loop[(i+1)%len(loop)]))>1.e-8 for i,p in enumerate(loop))
    for i,hole in enumerate(loops[1:],1):
        assert all(inside(p,loops[0]) for p in hole)
        for earlier in loops[:i]:
            assert not any(cross(a,b,c,d) for a,b in edges(hole) for c,d in edges(earlier))
        assert not any(inside(hole[0],earlier) or inside(earlier[0],hole) for earlier in loops[1:i])
    return dict(holes=len(loops)-1,corners=sum(map(len,loops)),stage="INPUT_BLUEPRINT_ONLY")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    view=parser.add_mutually_exclusive_group()
    view.add_argument("--wheel-detail",action="store_true",help="Only export the inspected front wheel")
    view.add_argument("--front-only",action="store_true",help="Only export the updated front three-quarter view")
    parser.add_argument("--layout-only",action="store_true",help="Check authored front contours without a build")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    d=Design()
    tints={}
    white=(.57,.59,.61,.23,.31)
    glass=(.055,.075,.094,.52,.23)
    black=(.020,.025,.031,0.,.69)
    chrome=(.21,.23,.26,.73,.31)
    lamp=(.044,.061,.08,.40,.31)
    alloy=(.35,.37,.40,.64,.37)
    tail=(.31,.031,.020,.27,.38)
    floor=(.09,.10,.12,0.,.86)

    def paint(obj,tint,**finish):
        tints[obj["id"]]=tint
        if finish:
            obj["finish"]=finish
        return obj

    roof_section=[(-.98,0),(.98,0),(.86,.64),(.68,.91),(.39,1),(-.39,1),(-.68,.91),(-.86,.64)]
    def loft(z,length,section,keys,tint,steps=4,basis=1):
        return paint(d.profile(0,0,z,length,[(x,y*basis) for x,y in section]),tint,
            mode="loft",steps=steps,stations=[[p,w,h/basis,0,y] for p,w,h,y in keys])

    paint(d.rect(0,-.18,-4.2,11,.18,8.8),floor)
    body_section=[(-.65,.235),(.65,.235),(.82,.289),(.925,.421),(.948,.565),
         (.887,.682),(.741,.781),(.452,.816),(0,.808),(-.452,.816),(-.741,.781),
         (-.887,.682),(-.948,.565),(-.925,.421),(-.82,.289)]
    body_keys=[
        (0,.85,.018),(.08,.94,.029),(.18,1,.035),(.25,.98,.025),
        (.35,.94,.033),(.47,.97,.022),(.56,.95,.024),(.65,.97,.027),
        (.783,1,.005),(.862,.99,-.013),(.938,.96,-.028),(1,.87,-.048)]
    # End the solid behind the fascia; preserve longitudinal wheel stations.
    axial=4.64/4.45
    body=loft(-2.28,4.45,body_section,[(s*axial if s<1 else 1.,w,w,y) for s,w,y in body_keys],white,3)
    body["finish"]["radial"]=dict(samples=3,pivot=[0,.52],weights=[
        [1.]*len(body_section) for _ in body_keys])
    radial_press=[]
    def press(subset,center,span,amount):
        radial_press.append(dict(op="press_loft",entity=body["id"],
            corners=[3+i for i in subset],center=center*axial,span=span*axial,amount=amount))
    for center in (.18,.783):
        press((4,5,6,10,11,12),center,.16,.14)
        press((0,1,2,3,13,14),center,.112,-.56)
        press((2,3,4,12,13,14),center,.12,-.35)
    press((3,4,12,13),.47,.19,-.14)
    press((7,8,9),.83,.21,-.15)
    roof=loft(-1.76,3.04,roof_section,[(0,.66,.034,.823),(.16,.70,.199,.839),
       (.32,.72,.382,.854),(.40,.73,.461,.850),(.50,.73,.492,.850),
       (.527,.73,.493,.85),(.66,.71,.445,.849),(.72,.70,.385,.846),
       (.79,.68,.280,.845),(.89,.67,.154,.837),(1,.74,.030,.826)],glass,basis=.5)
    roof_bands={(f,b):white for f in (6,7,8) for b in range(4,8)}
    # Body-colored roof; dark narrow B-pillar follows the very same mesh.
    roof_bands.update({(f,5):black for f in (4,5,9,10)})

    # Two genuine open wheel cutouts per sill. The template remains editable.
    def side_profile():
        result=[(-2.10,.267)]
        for center in (-1.40,1.415):
            r=.453
            result.append((center-r,.263))
            result.extend((center+r*math.cos(i*math.pi/12),.345+r*math.sin(i*math.pi/12))
                          for i in range(12,-1,-1))
            result.append((center+r,.264))
        result.extend([(2.11,.269),(2.18,.54),(2.03,.744),(1.51,.887),(1.10,.824),(0,.793),
                       (-1.03,.819),(-1.46,.878),(-1.84,.796),(-2.14,.698),(-2.2,.48)])
        return result
    sides=[]
    for sign in (-1,1):
        x=-.900 if sign<0 else .815
        stamps=[[-1.41,.744,.62,.333,sign*.118],[1.415,.76,.63,.325,sign*.121],
                [.03,.545,.96,.242,sign*-.093],[.13,.313,.87,.134,sign*.051],
                [-1.9,.48,.38,.22,sign*-.050],[1.93,.45,.36,.28,sign*-.046]]
        sides.append(paint(d.profile(x,0,0,.085,side_profile(),90),white,
                           mode="warp",steps=2,stamps=stamps))
        paint(d.profile(sign*.823,.24,-.82,1.62,
            [(-.039,0),(.039,0),(.057,.044),(.027,.085),(-.033,.078),(-.056,.038)]),white,
            mode="loft",steps=3,stations=[[0,.5,.5,0,.015],[.22,.98,.75,0,0],
            [.71,1,.71,0,0],[1,.4,.45,0,.025]])
        # Mirror pod runs across the car; the inner end explicitly meets its
        # separate slanted mount at the base of the A-pillar.
        mirror_cross=[(-.102,-.033),(.059,-.032),(.108,-.008),
                      (.096,.034),(.026,.058),(-.060,.049),(-.104,.013)]
        mirror=paint(d.profile(sign*.69-(.212 if sign<0 else 0),.948,.636,.212,
            mirror_cross,90),white,mode="loft",steps=3,
            stations=[[0,.42,.48,-.012,0],[.24,.95,.92,0,.007],
                      [.53,1,1,.012,.004],[.82,.87,.83,.014,.002],[1,.34,.45,.022,0]])
        if sign<0:
            mirror["finish"]["stations"]=[[1-t,w,h,a,b] for t,w,h,a,b in
                                           reversed(mirror["finish"]["stations"])]
        mount_x=-.745 if sign<0 else .646
        paint(d.profile(mount_x,.865,.652,.098,
            [(-.072,0),(.072,0),(.056,.049),(.013,.107),(-.028,.110),(-.064,.068)],
            90),black,mode="round_caps",amount=.018,steps=3)
        handle_x=-.868 if sign<0 else .85
        paint(d.profile(handle_x,.687,-.31,.022,
            [(-.084,0),(.093,0),(.080,.019),(-.062,.027)],90),chrome)

    def disc(x,y,z,r,depth,tint,ratio=None,count=34,rings=None):
        ring=[(r*math.cos(i*math.tau/count),r*math.sin(i*math.tau/count)) for i in range(count)]
        shape=d.profile(x,y,z,depth,ring,90)
        if ratio:
            settings=dict(mode="hollow",steps=1,amount=ratio)
            if rings:settings["rings"]=rings
            return paint(shape,tint,**settings)
        return paint(shape,tint)
    tires=[]
    spokes=[]
    for side in (-1,1):
        for z in (-1.415,1.40):
            x=-.973 if side<0 else .741
            tires.append(disc(x,.352,z,.352,.232,black,.72,count=40,
                rings=[[0,.82,.905],[.062,.79,.958],[.16,.775,.988],[.29,.76,1],
                       [.71,.76,1],[.84,.775,.988],[.938,.79,.958],[1,.82,.905]]))
            end=x-.004 if side<0 else x+.176
            disc(end,.352,z,.289,.062,alloy,.86,count=36,
                 rings=[[0,.89,.987],[.17,.87,1.],[.32,.89,1.],
                        [.69,.89,1.],[.83,.87,1.],[1,.89,.987]])
            inset=-side*.086
            hub=disc(end+.001+inset,.352,z,.083,.061,chrome,count=16)
            hub["finish"]=dict(mode="round_caps",amount=.009,steps=3)
            # One connected Y per repeat. Bend the *same solid* axially,
            # inward at its stem and almost flush with the inner rim at tips.
            profile=[(.050,-.016),(.158,-.018),(.204,-.034),(.264,-.068),
                     (.270,-.046),(.224,-.022),(.199,0),(.224,.022),
                     (.270,.046),(.264,.068),(.204,.034),(.158,.018),(.050,.016)]
            pr=paint(d.profile(end+.016,.352,z,.034,profile,90),alloy,
                     mode="warp",steps=1,stamps=[[0,0,.281,.281,-side*.110]])
            pr["polar"]=dict(count=7,pivot=[0,0],phase=18)
            spokes.append(pr)
            bolt=[(.048+.012*math.cos(i*math.tau/5),.012*math.sin(i*math.tau/5)) for i in range(5)]
            screws=paint(d.profile(end+inset+(.048 if side>0 else -.006),.352,z,.021,bolt,90),alloy)
            screws["polar"]=dict(count=5,pivot=[0,0],phase=18)

    # Thin, tapered, body-colored lip; the outer ridges climb into the fascia.
    # A rectangular dark shelf passes generic mesh checks but contradicts all three Pins views.
    lip=[(-.170,.012),(-.106,0),(.117,.002),(.172,.017),(.143,.043),
         (-.110,.045),(-.164,.035)]
    splitter=paint(d.profile(-.891,.101,2.233,1.782,lip,90),white,mode="loft",steps=3,
        stations=[[0,.46,.81,.127,.034],[.072,.77,1.08,.057,.030],
                  [.185,.94,1.02,.012,.025],[.32,.98,1.,0,.006],[.50,1.,1.,0,0],
                  [.68,.98,1.,0,.006],[.815,.94,1.02,.012,.025],
                  [.928,.77,1.08,.057,.030],[1,.46,.81,.127,.034]])
    front,front_parts,vanes=fascia(d,paint,white,black,lamp,(.31,.33,.36,.55,.40))
    blueprint=check_fascia_blueprint(front)
    if args.layout_only:
        print(json.dumps(blueprint))
        return
    paint(d.rect(0,.212,-2.30,1.29,.202,.060),black,mode="round_caps",amount=.021,steps=3)
    mirror_part=next(e["prism"] for e in d.edits if e["prism"]["origin"]==[.69,.948,.636])
    for s in (-1,1):
        paint(d.profile(s*.63,.57,-2.234,.052,[(-.24,0),(.24,0),(.216,.12),(-.19,.14)],0),tail)
        strut_x=s*.694-(.057 if s<0 else 0)
        paint(d.profile(strut_x,.785,-1.89,.057,
            [(-.15,0),(.042,0),(.074,.086),(.176,.345),(.109,.43),(-.029,.36),(-.084,.153)],90),
            white)
    foil=[(-.230,-.017),(-.161,-.038),(.092,-.036),(.228,-.007),
          (.161,.033),(-.071,.057),(-.205,.034)]
    paint(d.profile(-1.117,1.178,-2.052,2.234,foil,90),white,mode="loft",steps=4,
          stations=[[0,.73,.67,-.054,.049],[.14,.885,.85,-.032,.022],
                   [.32,.97,.96,-.01,0],[.50,1,1,0,-.002],[.68,.97,.96,-.01,0],
                   [.86,.885,.85,-.032,.022],[1,.73,.67,-.054,.049]])
    tips=[]
    for sign in (-1,1):
        tips.append(paint(d.profile(sign*1.105-(.035 if sign<0 else 0),1.181,-2.02,.035,
            [(-.246,-.020),(.155,-.036),(.274,.060),(.256,.154),
             (.102,.164),(-.161,.079)],90),white))
    empty=need(call("anvil.create",document_id=DOC,dry_run=False))["document"]
    recipe=OUT/"coupe.mcp.recipe.json"
    save(recipe,d.edits+radial_press)
    ops=json.loads(recipe.read_bytes())
    doc=empty
    for i in range(0,len(ops),24):
        doc=need(call("anvil.apply",document=doc,expected_revision=doc["revision"],
                      operations=ops[i:i+24],dry_run=False))["document"]
    saved=OUT/"coupe.anvil.scene.json"
    save(saved,doc)
    invalid=deepcopy(body)
    invalid["finish"]["stations"][3][0]=invalid["finish"]["stations"][2][0]
    reject=call("anvil.apply",document=doc,expected_revision=doc["revision"],
                operations=[dict(op="replace",prism=invalid)],dry_run=False)
    assert reject["errors"]==["ANVIL_LOFT_STATION_T"] and "document" not in reject["result"]
    geom=need(call("anvil.inspect",document=json.loads(saved.read_bytes()),dry_run=False))["geometry"]
    count=verify(geom)
    pieces={o["id"]:o for o in geom["objects"]}
    rays=[dict(op="ray",axis="z",at=at) for _,at,_ in front_parts]
    near_web=dict(op="ray",axis="z",at=[0,.555])
    skins=need(call("anvil.measure",document=doc,entity=front["id"],queries=rays+[near_web],
                    dry_run=False))["measure"]["queries"]
    body_rays=need(call("anvil.measure",document=doc,entity=body["id"],queries=rays,
                        dry_run=False))["measure"]["queries"]
    assert all(r["status"]=="MISS" for r in skins[:-1]),skins
    assert skins[-1]["status"]=="MEASURED" and abs(skins[-1]["spans"][0][2]-.112)<1.e-7,skins[-1]
    unpierced=deepcopy(front)
    unpierced["finish"]["mode"]="warp"
    del unpierced["finish"]["holes"]
    baseline=need(call("anvil.apply",document=doc,expected_revision=doc["revision"],
        operations=[dict(op="replace",prism=unpierced)],dry_run=False))["document"]
    cover_rays=need(call("anvil.measure",document=baseline,entity=front["id"],queries=rays,
                         dry_run=False))["measure"]["queries"]
    assert all(p["status"]=="MEASURED" for p in cover_rays),cover_rays
    front_audit=[]
    for (name,at,insert),q,behind,cover in zip(front_parts,rays,body_rays,cover_rays):
        fitted=need(call("anvil.measure",document=doc,entity=insert,queries=[q],dry_run=False))["measure"]["queries"][0]
        assert fitted["status"]=="MEASURED", (name,fitted)
        end=fitted["spans"][-1][1]
        assert not behind["spans"] or end>behind["spans"][-1][1]+.02, (name,behind,fitted)
        setback=cover["spans"][-1][1]-end
        assert .025<=setback<=.14, (name,setback)
        front_audit.append(dict(name=name,xy=at,skin="MISS",insert_front_z=end,
            body_front_z=behind["spans"][-1][1] if behind["spans"] else None,
            setback_from_unpierced_cover=setback))
    outside=deepcopy(front)
    outside["finish"]["holes"][0]=[[id,x+4,y] for id,x,y in outside["finish"]["holes"][0]]
    refused=call("anvil.apply",document=doc,expected_revision=doc["revision"],
        operations=[dict(op="replace",prism=outside)],dry_run=False)
    assert refused["errors"]==["ANVIL_PIERCE_OUTSIDE"] and "document" not in refused["result"]
    save(OUT/"fascia_measure.json",dict(openings=front_audit,web=skins[-1],invalid_cut_rejected=True))
    vane_rays=[dict(op="ray",axis="z",at=at) for _,at,_,_ in vanes]
    def measure_rays(entity,queries):
        return need(call("anvil.measure",document=doc,entity=entity,queries=queries,
                         dry_run=False))["measure"]["queries"]
    kidney_ids={-1: next(i for name,_,i in front_parts if name=="kidney_l"),
                 1: next(i for name,_,i in front_parts if name=="kidney_r")}
    grille_audit=[]
    for sign in (-1,1):
        offset=0 if sign<0 else 7
        local=vanes[offset:offset+7]
        probes=vane_rays[offset:offset+7]
        assert len(local)==7 and min(height for _,_,_,height in local)>.055
        assert all(v["status"]=="MISS" for v in measure_rays(front["id"],probes))
        backs=measure_rays(kidney_ids[sign],probes)
        # Across each window, measure each physical vane's own ray and that same
        # ray against the backing. Blank black windows fail despite having open holes.
        for (_,at,part,height),q,back in zip(local,probes,backs):
            span=measure_rays(part,[q])[0]["spans"]
            assert len(span)==1 and len(back["spans"])==1,(span,back)
            separation=span[-1][1]-back["spans"][-1][1]
            assert .025<separation<.050,separation
            grille_audit.append(dict(xy=at,height_m=height,front_of_backing_m=separation))
    lip_probes=[dict(op="ray",axis="y",at=[2.25,x]) for x in (0,.70,-.70)]
    lip_dims=measure_rays(splitter["id"],lip_probes)
    assert all(v["status"]=="MEASURED" for v in lip_dims),lip_dims
    base=lip_dims[0]["spans"][0]
    assert .030<base[2]<.060 and all(v["spans"][-1][1]>base[1]+.012 for v in lip_dims[1:]),lip_dims
    save(OUT/"front_identity.json",dict(grille=grille_audit,lip=lip_dims,
        original_observations=["twin recessed vertical slat grilles","thin curved lip with lifted ends"],
        dimensions_are_model_checks_not_exact_reference_metrology=True))
    shell=pieces[body["id"]]
    samples=body["finish"]["radial"]["samples"]
    columns=samples*len(body["ring"])
    assert len(shell["points"])==((len(body_keys)-1)*3+1)*columns+2
    # Same station, independent rays: the upper fender moved out while the
    # lower wheelhouse drew inward, not an object scale or normal-map trick.
    shaped=next(p for p in doc["entities"] if p["id"]==body["id"])
    weights=shaped["finish"]["radial"]["weights"][2]
    assert weights[5]>1.10 and weights[2]<.5
    assert any(shell["points"][i*columns+samples*5][0]>.96 for i in range(2*3,3*3+1))
    dimensions=need(call("anvil.measure",document=doc,entity=sides[1]["id"],
        queries=[dict(op="ray",axis="x",at=[.445,1.407]),
                 dict(op="ray",axis="x",at=[.836,1.367]),
                 dict(op="section",axis="z",at=1.373)],dry_run=False))["measure"]
    opening, skin, section=dimensions["queries"]
    assert opening["status"]=="MISS", opening
    assert skin["status"]=="MEASURED" and len(skin["spans"])==1, skin
    assert abs(skin["spans"][0][2]-.085)<1.e-6, skin
    assert section["bounds"][1][0]>1. and len(section["segments"])>4, section["bounds"]
    save(OUT/"panel_measure.json",dimensions)
    canopy=pieces[roof["id"]]
    assert set(canopy["triangleBands"])==set(range(len(roof["finish"]["stations"])))
    assert all((f,b) in set(zip((t[3] for t in canopy["triangles"]),canopy["triangleBands"]))
               for f,b in roof_bands)
    p=pieces[tires[0]["id"]]
    assert len(p["triangles"])==4*len(tires[0]["ring"])*len(tires[0]["finish"]["rings"])
    assert any(t[3]>=2**31 for t in p["triangles"])
    from check_anvil_wheel_profile import audit, reference_signature
    wheel_profile=audit(doc,geom)
    wheel_profile["reference_signature"]=reference_signature()
    assert wheel_profile["connected_y"] and wheel_profile["dish_pass"], wheel_profile
    assert wheel_profile["motifs"][0]["copies"]==wheel_profile["reference_signature"]["stems"]
    save(OUT/"wheel_profile_audit.json",wheel_profile)
    wheel_probe=need(call("anvil.measure",document=doc,entity=tires[-1]["id"],queries=[
        dict(op="ray",axis="x",at=[.359,1.417])],dry_run=False))["measure"]
    assert wheel_probe["queries"][0]["status"]=="MISS"
    save(OUT/"reference_entities.json",dict(front_wheel=tires[-1]["id"],rear_wheel=tires[-2]["id"],
        roof=roof["id"],mirror=mirror_part["id"],splitter_tip=splitter["id"],
        rear_bumper=body["id"],wing_tip=tips[-1]["id"]))
    edited=deepcopy(roof)
    edited["finish"]["stations"][2][2]+=.013
    other=need(call("anvil.apply",document=doc,expected_revision=doc["revision"],
        operations=[dict(op="replace",prism=edited)],dry_run=False))["document"]
    geom2=need(call("anvil.inspect",document=other,dry_run=False))["geometry"]
    assert [a["id"] for a,b in zip(geom["objects"],geom2["objects"]) if a["points"]!=b["points"]]==[roof["id"]]
    report=dict(owner="ANVIL_PINS_COUPE",stat="FIRST_SURFACE_PASS_NOT_VISUAL_PARITY",
        source_sha256=hashlib.sha256(saved.read_bytes()).hexdigest(),solids=count,
        reference="756a1c672f75ea2adbab3685258f15da.jpg",loft_station_edit_isolated=True,
        local_shape_edits=len(radial_press),control_weight_slots=len(body_keys)*len(body_section),
        panel_probe=dict(arch=opening["status"],skin_depth_m=skin["spans"][0][2],
                         section_segments=len(section["segments"])),
        wheel_probe=wheel_probe["queries"][0]["status"],wheel_y_motifs=7,
        fascia=dict(openings=len(front_audit),web_depth_m=.112,outside_rejected=True),
        expected_remaining=["same-camera overlays", "panel seams", "rim and intake design",
                            "detailed interior", "material and silhouette acceptance"],derived={})
    previews=(("coupe_front",.70,(0,.59,.12),6.2,.15),
              ("coupe_side",math.pi/2,(0,.63,.03),6.4,.052),
              ("coupe_rear",2.48,(0,.59,-.13),6.3,.18))
    selected=geom
    if args.front_only:
        previews=previews[:1]
    if args.wheel_detail:
        ids={p["id"] for p in doc["entities"] if p["origin"][0]>.70 and
             abs(p["origin"][1]-.352)<1.e-7 and abs(p["origin"][2]-1.4)<1.e-7 and p["yawDegrees"]==90}
        selected=dict(geom,objects=[m for m in geom["objects"] if m["id"] in ids])
        assert len(selected["objects"])==5
        previews=(("coupe_wheel",1.01,(.87,.35,1.40),1.42,.13),)
    for name,a,target,dist,elev in previews:
        blob,n=pack(selected,a,target,dist,tints,smooth=True,
            surface_tints={roof["id"]:roof_bands},elevation=elev)
        (OUT/(name+".glb")).write_bytes(blob)
        report["derived"][name]=dict(sha256=hashlib.sha256(blob).hexdigest(),triangles=n,
                                      renderables=len(selected["objects"]))
    save(OUT/"receipt.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    main()
