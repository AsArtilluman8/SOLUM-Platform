#!/usr/bin/env python3
"""Author the second Pins portrait in Anvil from image landmarks, not a recolor."""
import argparse
from dataclasses import asdict,replace
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

from anvil_portrait import Face,Hand,Portrait,ellipse
from check_anvil_architecture import ROOT,Design,call,need,pack,save,verify
from check_anvil_pins_portrait import precheck

OUT=ROOT/'_work/anvil_3d_20261121/portrait_brunette_01'
SOURCE=Path('/storage/emulated/0/Pictures/100PINT/Pins/d93cdb94051e79b8d944fceb27d2bfe9.jpg')
DOC='scene:22a00000-25a0-4a00-a110-200000000002'

# Manually annotated in the source 736x736 image, with no claim about depth.
MARKS={'eye_l':(322,286),'eye_r':(451,278),'face_edge_l':(274,303),'face_edge_r':(522,301),
       'chin':(393,454),'nose_tape':(377,313),'mouth':(377,398),'bangs_edge_c':(378,253),
       'bun_l':(272,123),'bun_r':(538,112),'side_lock_r':(502,548),
       'cup_base':(183,565),'cup_opening':(307,449),'wrist':(183,479)}


def xyz(x,y,z):
    return ((x-381)*.0018,1.64+(314-y)*.0018,z)


def line(a,b,t):
    return tuple(v+(w-v)*t for v,w in zip(a,b))


FACE=Face(origin=xyz(384,316,0),width=.226,height=.266,depth=.387,jaw=.82,
          eye_separation=.232,eye_y=.052,eye_width=.068,eye_height=.040,
          iris_scale=.81,outer_eye_lift=.009,eye_tilt=.125,gaze=(.016,.003),iris_rim=(.079,.034,.015),
          brow_visibility=False,nose_y=-.044,nose_width=.029,nose_length=.062,nose_projection=.036,
          mouth_width=.101,mouth_y=-.151,mouth_smile=-.008,mouth_open=.013)
FACE04=replace(FACE,eye_offsets=((.004,0),(.004,.016)),nose_projection=.027,iris_scale=.88,
               gaze=(.014,-.002),mouth_open=.009)


def author(detail=False,continuity=False):
    p=Portrait(Design())
    skin=(.63,.315,.255,0.,.56); ink=(.019,.026,.036,0.,.79)
    hair=(.023,.031,.046,0.,.57); dark=(.034,.046,.063,0.,.73)
    weave=(.047,.053,.066,0.,.90); gold=(.43,.237,.060,.54,.40)
    p.face(FACE04 if continuity else FACE,skin,(.48,.204,.062,0.,.41),(.066,.021,.012,0.,.39))
    # High neck, bare shoulder under the straight neckline, and a separate front cloth shell.
    p.volume('body.neck',xyz(393,472,-.015),(.113,.132,.113),skin)
    if detail:
        authored_dress(p,continuity)
    else:
        p.volume('body.torso',xyz(398,589,-.082),(.40,.316,.196),ink)
        p.volume('body.shoulder.r',xyz(525,546,-.088),(.237,.132,.153),skin,tilt=-.53)
        p.volume('garment.choker',xyz(399,501,.016),(.137,.113,.116),dark)
        p.strand('garment.fold_top',[xyz(113,623,.036),xyz(249,597,.105),xyz(392,604,.12),
                 xyz(532,618,.11),xyz(657,625,.035)],
                 [.042,.057,.069,.060,.033],[.053,.064,.071,.061,.031],weave)
    p.strand('garment.outer_sleeve',[xyz(97,707,-.040),xyz(113,630,.036),xyz(133,564,.18),
             xyz(168,507,.274),xyz(181,482,.299)],
             [.110,.121,.089,.060,.046],[.082,.091,.068,.051,.034],weave,roll=[-15,-5,8,10,-6])
    p.strand('jewelry.front_chain',[xyz(335,526,.124),xyz(371,555,.154),xyz(419,558,.151),
             xyz(475,521,.107)],[.005,.006,.006,.004],[.004,.005,.005,.003],gold)
    # Hair is a blunt curtain with two long slim pieces, not the first portrait's ribbons.
    p.volume('hair.cap',xyz(390,162,-.083),(.265,.242,.215),hair)
    for label,center,angle in (('l',xyz(270,123,-.088),-.60),('r',xyz(539,112,-.097),.58)):
        p.volume('hair.bun.'+label,center,(.148,.179,.146),hair,tilt=angle)
    fringe=[(237,236),(251,172),(271,117),(310,81),(354,60),(411,61),(456,77),
            (488,104),(511,151),(521,208),(513,237),(485,249),(458,252),(431,254),
            (404,258),(378,258),(350,254),(324,250),(298,248),(271,246),(249,240)]
    # Pixel Y points down, reversing gives the native CCW ring.
    ring=[xyz(x,y,0)[:2] for x,y in reversed(fringe)]
    p.part('hair.fringe',p.d.profile(0,0,.069,.040,ring),hair,mode='warp',steps=2,
           stamps=[[0,1.90,.264,.277,.086],[-.113,1.795,.148,.153,.028],
                   [.126,1.812,.166,.151,.040]])
    if continuity:
        # Adjacent solid sweep groups share a rooted flow but narrow at
        # different rates; unlike UV-only marks they are independently editable.
        guides=[((273,172),(271,193),(265,216),(262,236)),
                ((303,137),(297,171),(292,210),(288,243)),
                ((339,116),(328,154),(322,205),(320,245)),
                ((377,105),(376,150),(374,203),(377,253)),
                ((418,121),(428,161),(433,207),(434,248)),
                ((459,145),(468,176),(477,214),(480,241))]
        for i,path in enumerate(guides):
            p.strand(f'hair.guide.{i}',[xyz(x,y,.13) for x,y in path],
                     [.009,.014,.016,.004],[.003,.006,.006,.003],hair,steps=2,profile=ellipse(.1,.1,8))
    p.strand('hair.lock.l',[xyz(260,208,.069),xyz(253,264,.123),xyz(249,337,.125),
        xyz(250,405,.142),xyz(254,461,.123)],
        [.027,.032,.026,.022,.006],[.028,.027,.019,.015,.006],hair)
    p.strand('hair.lock.r',[xyz(494,178,.054),xyz(502,248,.102),xyz(507,340,.147),
        xyz(509,452,.139),xyz(501,550,.142)],
        [.033,.043,.037,.032,.011],[.033,.031,.023,.022,.012],hair)
    p.strand('face.nose_tape',[xyz(335,331,.171),xyz(352,324,.182),xyz(373,312,.208),
        xyz(389,312,.209),xyz(410,323,.186),xyz(425,330,.173)],
        [.012,.015,.017,.017,.015,.011],[.004,.004,.005,.005,.004,.003],ink)
    p.strand('face.cheek_symbol',[xyz(448,320,.169),xyz(476,312,.157),xyz(464,343,.160),
             xyz(454,327,.168),xyz(472,325,.163)],[.003]*5,[.003]*5,ink,steps=3)
    # Cup axis and mouth are based on two independent image anchors. First cup
    # shell is opaque preview geometry; transparency and tapioca details are not claimed.
    bottom=xyz(*MARKS['cup_base'],.290); opening=xyz(*MARKS['cup_opening'],.318)
    sleeve=(.43,.310,.214,0.,.83)
    cup=(.66,.72,.75,0.,.19,.23) if continuity else (.138,.142,.134,0.,.31)
    p.strand('drink.cup_body',[bottom,line(bottom,opening,.23),line(bottom,opening,.54),
        line(bottom,opening,.83),opening],[.099,.103,.115,.127,.137],
        [.096,.100,.112,.126,.137],cup,steps=4,profile=ellipse(.1,.1,24))
    if continuity:
        p.strand('drink.tea',[line(bottom,opening,.035),line(bottom,opening,.24),
            line(bottom,opening,.48),line(bottom,opening,.61)],
            [.086,.088,.099,.106],[.083,.086,.097,.102],sleeve,profile=ellipse(.1,.1,24))
        cross_axis=math.hypot(opening[0]-bottom[0],opening[1]-bottom[1])
        ux=(opening[1]-bottom[1])/cross_axis;uy=(bottom[0]-opening[0])/cross_axis
        for i,(along,across,size) in enumerate(((.12,-.042,.0068),(.15,.019,.0074),(.22,.053,.0069),
                (.28,-.054,.0075),(.36,.031,.0065),(.48,.011,.0066))):
            x,y,z=line(bottom,opening,along)
            p.volume(f'drink.pearl.{i}',(x+ux*across,y+uy*across,z+.080),(size,size,.010),
                     (.056,.031,.018,0.,.37),steps=1)
    else:
        p.strand('drink.paper_sleeve',[line(bottom,opening,.10),line(bottom,opening,.28),
            line(bottom,opening,.54),line(bottom,opening,.62)],
            [.106,.115,.124,.129],[.104,.113,.123,.128],sleeve,profile=ellipse(.1,.1,24))
    p.strand('drink.lid',[line(bottom,opening,.93),opening,line(bottom,opening,1.05)],
        [.139,.146,.138],[.138,.145,.137],ink,steps=3,profile=ellipse(.1,.1,24))
    p.strand('drink.straw',[line(bottom,opening,1.00),xyz(329,430,.315),xyz(353,412,.262),xyz(374,397,.173)],
        [.007,.009,.009,.008],[.007,.009,.009,.008],ink,steps=3)
    p.grip_pose=Hand(wrist=xyz(*MARKS['wrist'],.347),axis=(.50,.79,-.14),across=(.80,-.50,-.18),
          finger_length=(.111,.105,.098,.086) if detail else (.090,.094,.088,.074),
          finger_curl=(.48,.63,.76,.90) if detail else (.84,1.04,1.21,1.33),
          palm_half_width=.043,palm_length=.090,thumb_side=1,spread=.10)
    p.hand('hand.grip',p.grip_pose,skin,pins={label:xyz(x,y,z) for label,x,y,z in GRIP} if detail else None,
           nails=ink if detail else None,legacy_diagnostic_pins=detail)
    return p


def authored_dress(p,continuity):
    """A continuous silhouette for the off-shoulder dress, not a loose horizontal strip."""
    skin=(.63,.315,.255,0.,.56); weave=(.047,.053,.066,0.,.90); dark=(.030,.036,.052,0.,.83)
    def panel(name,points,z,thickness,tint,stamps):
        ring=[xyz(x,y,0)[:2] for x,y in points]
        if sum(u[0]*v[1]-u[1]*v[0] for u,v in zip(ring,ring[1:]+ring[:1]))<0:
            ring.reverse()
        return p.part(name,p.d.profile(0,0,z,thickness,ring),tint,mode='warp',steps=2,stamps=stamps)
    shoulder=[(429,446),(451,449),(465,478),(487,486),(535,484),
          (580,488),(618,502),(641,529),(650,570),(656,622),(616,636),(564,627),
          *(([(524,656),(480,657),(450,640),(430,591),(433,545)]) if continuity else [(512,596),(474,562)]),
          (447,512)]
    panel('body.shoulder.r',shoulder,-.085,.081,skin,
          [[.335,1.228,.32,.25,.115],[.139,1.23,.228,.266,.049]])
    panel('garment.choker',[(340,447),(372,459),(408,449),(430,437),(441,455),(443,483),
          (465,519),(480,581),(472,642),(350,654),(309,592),(304,552),(329,509)],
          -.046,.095,dark,[[0,1.28,.178,.264,.080],[.12,1.128,.24,.192,.029]])
    panel('garment.dress_bodice',[(84,780),(95,718),(114,669),(142,624),(186,601),
          (229,595),(291,599),(354,599),(418,610),(470,616),(519,625),(557,630),
          (602,618),(642,622),(671,630),(692,663),(708,722),(712,774)],
          -.040,.098,weave,[[.004,1.05,.545,.22,.093],[-.292,1.093,.20,.224,.056],
                [.265,1.041,.249,.229,.044]])
    for name,x,y,z in [('l',188,640,.114),('c',376,642,.143),('r',590,652,.130)]:
        p.strand('garment.fold.'+name,[xyz(x-17,y-31,z-.03),xyz(x-8,y+7,z+.014),
            xyz(x+5,y+52,z+.021),xyz(x+22,y+104,z-.005)],
            [.012,.029,.026,.006],[.009,.012,.015,.006],weave,steps=3)


GRIP=(('index',256,402,.369),('middle',259,421,.402),('ring',246,439,.409),('little',223,459,.413))


def materials(p,geometry,out):
    common=dict(schema='solum.anvil.material',version=1,size=128,metallic=0.)
    specs={
        'fibers':dict(common,pattern='fibers',cells=12,seed=831,roughness=.37,relief=.64,
                      dark=[.009,.014,.024],light=[.103,.127,.174]),
        'weave':dict(common,pattern='weave',cells=16,seed=430,roughness=.86,relief=.26,
                      dark=[.018,.024,.037],light=[.060,.069,.088])}
    baked={};evidence={}
    for kind,spec in specs.items():
        source=out/(kind+'.anvil.material.json');save(source,spec)
        maps=need(call('anvil.material.bake',recipe=spec,dry_run=False))['maps']
        assert maps['size']==128
        for m in ('baseColorSrgb','normalLinear','metallicRoughnessLinear'):
            assert len(bytes.fromhex(maps[m]))==3*128*128
        baked[kind]=maps
        evidence[kind]={m:hashlib.sha256(bytes.fromhex(v)).hexdigest()
                        for m,v in maps.items() if m.endswith(('Linear','Srgb'))}
    # Longitudinal map coordinates, not the exporter default dominant axis per triangle.
    # Project onto the planes of visible hair and of the draped dress; rear UVs not accepted.
    binding={};uv={}; names={v:k for k,v in p.tags.items()}
    for obj in geometry['objects']:
        name=names[obj['id']]
        kind='fibers' if name.startswith('hair.') else 'weave' if name.startswith('garment.') else None
        if not kind: continue
        position=obj['points']; a=min(v[0] for v in position); b=max(v[0] for v in position)
        l=min(v[1] for v in position); h=max(v[1] for v in position)
        tilt=-.37 if name=='hair.bun.l' else .36 if name=='hair.bun.r' else .035
        uv[obj['id']]=[((x-a)/(b-a)+tilt*((y-l)/(h-l)-.5),1-(y-l)/(h-l)) for x,y,z in position]
        binding[obj['id']]=(kind,baked[kind])
    return binding,uv,evidence


SHOULDER_PROBES=((467,590),(482,592),(496,595),(503,601),(518,608),(536,614),(551,618),(503,626))


def front_depth(p, names, pixels, measure):
    rays=[dict(op='ray',axis='z',at=xyz(x,y,0)[:2]) for x,y in pixels]
    columns=[[] for _ in rays]
    for name in names:
        for col,hit in zip(columns,measure(p.tags[name],rays),strict=True):
            if hit['status']=='MEASURED':
                col.append((hit['spans'][-1][1],name))
    return [max(col) if col else None for col in columns]


def fit_grip(p,document,measure):
    grip_depths=front_depth(p,('drink.cup_body','drink.lid'),[(x,y) for _,x,y,_ in GRIP],measure)
    assert all(result is not None for result in grip_depths),grip_depths
    local=Portrait(Design())
    local.hand('hand.grip',p.grip_pose,(.63,.315,.255,0.,.56),
               pins={label:xyz(x,y,z+.0015) for (label,x,y,_),(z,_) in zip(GRIP,grip_depths)},
               nails=(.019,.026,.036,0.,.79),legacy_diagnostic_pins=True)
    edits=[]
    for name,id_ in local.tags.items():
        if name.endswith(('.palm','.thumb')):
            continue
        entry=next(e for e in local.d.edits if e['prism']['id']==id_)
        prism=deepcopy(entry['prism']);prism['id']=p.tags[name]
        edits.append(dict(op='replace',prism=prism))
    return edits,dict(zip((label for label,*_ in GRIP),grip_depths))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--fit-front',action='store_true',help='Bind named front curves to measured native surfaces')
    parser.add_argument('--detail',action='store_true',help='Build fitted dress and hand and native hair/fabric maps')
    parser.add_argument('--continuity',action='store_true',help='Fit shoulder, finger pads and physical fringe guides')
    args=parser.parse_args()
    args.detail|=args.continuity
    out=OUT.with_name('portrait_brunette_04') if args.continuity else OUT.with_name('portrait_brunette_03') if args.detail else OUT.with_name('portrait_brunette_02') if args.fit_front else OUT
    out.mkdir(parents=True,exist_ok=True)
    p=author(detail=args.detail,continuity=args.continuity)
    for entry in p.d.edits:
        if entry['prism']['finish']['mode'] in ('spine','loft'):
            precheck(entry['prism'])
    manifest=dict(reference=SOURCE.name,source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                  pixels=MARKS,face=asdict(FACE04 if args.continuity else FACE),parts=p.tags,palette=p.palette,operations=p.d.edits)
    assert len(p.tags)<=64
    save(out/'brunette.recipe.json',manifest)
    if args.prepare_only:
        print(json.dumps({'status':'AUTHORING_INPUTS_ONLY','parts':len(p.tags),'landmarks':len(MARKS)}))
        return
    document=need(call('anvil.create',document_id=DOC,dry_run=False))['document']
    for i in range(0,len(p.d.edits),24):
        batch=p.d.edits[i:i+24]
        candidate=call('anvil.apply',document=document,expected_revision=document['revision'],operations=batch,dry_run=False)
        if not candidate['ok'] and all(x.startswith(('ANVIL_LOFT_','ANVIL_SPINE_','BLOCKOUT_','ANVIL_WARP_'))
                                       for x in candidate['errors']):
            # Isolate a failing authored part only for diagnosis, preserving the original batch.
            for edit in batch:
                one=call('anvil.apply',document=document,expected_revision=document['revision'],operations=[edit],dry_run=False)
                if not one['ok']:
                    name=next(k for k,v in p.tags.items() if v==edit['prism']['id'])
                    raise RuntimeError((name,one['errors']))
        document=need(candidate)['document']
    seated={};grip_depths={};shoulder={};pearl_seating={}
    if args.fit_front or args.detail:
        def measure(entity,rays):
            return need(call('anvil.measure',document=document,entity=entity,queries=rays,dry_run=False))['measure']['queries']
        features=[('face.nose_tape',('head.surface','nose.bridge','nose.tip'),.003),
                    ('face.cheek_symbol',('head.surface',),.0017),
                    ('mouth.seam',('head.surface',),-.0008),('mouth.lower_lip',('head.surface',),.001)]
        if args.continuity:
            features.extend((f'hair.guide.{i}',('hair.fringe',),.0024) for i in range(6))
        edits,seated=p.fit_front(document,features,measure)
        assert all(x['max_depth_adjustment_m']<.105 for x in seated.values()),seated
        if args.continuity:
            grip_edits,grip_depths=fit_grip(p,document,measure)
            edits.extend(grip_edits)
            shoulder=list(zip(SHOULDER_PROBES,front_depth(p,('body.shoulder.r','garment.choker','garment.dress_bodice'),
                                                          SHOULDER_PROBES,measure)))
            assert all(hit is not None for _,hit in shoulder),shoulder
            pearls=[e['prism'] for e in p.d.edits if e['prism']['id'] in
                    {v for k,v in p.tags.items() if k.startswith('drink.pearl.')}]
            rays=[dict(op='ray',axis='z',at=o['origin'][:2]) for o in pearls]
            a=measure(p.tags['drink.tea'],rays);b=measure(p.tags['drink.cup_body'],rays)
            for i,(prism,tea,outer) in enumerate(zip(pearls,a,b,strict=True)):
                assert tea['status']==outer['status']=='MEASURED',(i,tea,outer)
                ta=tea['spans'][-1][1];tb=outer['spans'][-1][1]
                available=tb-ta
                assert available>.005,(i,available)
                pearl=deepcopy(prism)
                # Keep the visible crown behind the outer shell and overlap the tea,
                # rather than forcing the same absolute immersion on a tapered cup.
                crown=ta+min(.014,available-.0015)
                pearl['origin'][2]=crown-pearl['depth']
                edits.append(dict(op='replace',prism=pearl))
                pearl_seating[f'pearl_{i}']=available
        document=need(call('anvil.apply',document=document,expected_revision=document['revision'],operations=edits,
                           dry_run=False))['document']
        save(out/'surface_fit.json',dict(checked=seated,operations=edits,shoulder=shoulder,
                                       grip_surface=grip_depths,pearl_available_depth=pearl_seating))
    scene=out/'brunette.anvil.scene.json';save(scene,document)
    geo=need(call('anvil.inspect',document=json.loads(scene.read_text()),dry_run=False))['geometry']
    assert verify(geo)==len(p.tags)
    props={o['id']:o['points'] for o in geo['objects']}
    get=lambda k:props[p.tags[k]]
    assert max(v[1] for v in get('hair.bun.l'))>max(v[1] for v in get('hair.fringe'))
    assert max(v[1] for v in get('hair.bun.r'))>max(v[1] for v in get('hair.fringe'))
    assert min(v[1] for v in get('hair.lock.r'))<min(v[1] for v in get('head.surface'))-.12
    straw=get('drink.straw'); mouth=get('mouth.seam')
    mouth_distance=min(math.dist(a,b) for a in straw[-12:] for b in mouth)
    assert mouth_distance<.018,mouth_distance
    maps,uv,material_receipt=materials(p,geo,out) if args.detail else ({},{},{})
    grip={}
    if args.detail:
        for label,x,y,z in GRIP:
            end=get('hand.grip.'+label)[-12:]
            center=[sum(a[i] for a in end)/len(end) for i in range(3)]
            if args.continuity:
                z=grip_depths[label][0]+.0015
            dist=math.dist(center,xyz(x,y,z))
            assert dist<.001, (label,dist)
            grip[label]=dist
        assert 'garment.fold_top' not in p.tags and 'garment.dress_bodice' in p.tags
    vertex_tints={}
    if args.continuity:
        head=p.tags['head.surface']
        rgb=(.63,.315,.255);p.palette[head]=(1.,1.,1.,0.,.56)
        vertex_tints[head]=[]
        for x,y,z in get('head.surface'):
            face_front=min(1.,max(0.,(z-.055)/.060))
            shadow=.29*math.exp(-((abs(x)-.122)/.066)**2-((y-1.712)/.040)**2)*face_front
            blush=.15*math.exp(-((abs(x)-.138)/.080)**2-((y-1.570)/.053)**2)*face_front
            vertex_tints[head].append([c+(s-c)*shadow+(b-c)*blush for c,s,b in
                                       zip(rgb,(.39,.13,.14),(.76,.25,.24))])
    glb,triangles=pack(geo,.035 if args.continuity else -.056,xyz(384,358,.04),1.90,p.palette,
                       smooth=True,elevation=.035 if args.continuity else .051,
                       preview_maps=maps,authored_uv=uv,vertex_tints=vertex_tints)
    (out/'brunette_front.glb').write_bytes(glb)
    report=dict(owner='ANVIL_PINS_BRUNETTE',status='NATIVE_MCP_PREVIEW_INPUT_NOT_VISUAL_ACCEPTANCE',
        reference=manifest['reference'],reference_landmarks=len(MARKS),source_sha256=hashlib.sha256(scene.read_bytes()).hexdigest(),
        solids=len(p.tags),straw_to_mouth_m=mouth_distance,surface_fit=seated,
        grip_pin_delta_m=grip,grip_surface=grip_depths,shoulder_probes=shoulder,
        tea_pearl_depth=pearl_seating,material_maps=material_receipt,
        remaining=['hair strand microstructure','translucent cup and tapioca','makeup and costume detail','visual matching'],
        derived=dict(brunette_front=dict(sha256=hashlib.sha256(glb).hexdigest(),triangles=triangles,renderables=len(p.tags))))
    save(out/'receipt.json',report);print(json.dumps(report))


if __name__=='__main__':
    main()
