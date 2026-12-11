#!/usr/bin/env python3
"""First Pins portrait: reusable controls, actual C++ geometry and device review input."""
import argparse
from copy import deepcopy
from dataclasses import asdict,replace
import hashlib
import json
import math
from pathlib import Path

from anvil_portrait import Face,Hand,Portrait
from check_anvil_architecture import ROOT,Design,call,need,pack,save,verify


OUT=ROOT/'_work/anvil_3d_20261121/portrait_pins_01'
SOURCE=Path('/storage/emulated/0/Pictures/100PINT/Pins/ba6961eacd9b3078c195a27acef4d115.jpg')
DOC='scene:22a00000-25a0-4a00-a110-200000000001'


HANDS=Hand(wrist=(.012,1.283,.270),axis=(.104,.984,-.142),across=(.94,-.26,.22),
           finger_length=(.084,.092,.073,.068),finger_curl=(.15,.20,1.25,1.27))


def author(face,hand=HANDS):
    p=Portrait(Design())
    skin=(.84,.57,.46,0.,.62)
    cloth=(.073,.050,.066,0.,.84)
    ivory=(.82,.76,.64,0.,.77)
    pink=(.60,.155,.285,0.,.49)
    deep=(.35,.061,.139,0.,.52)
    lime=(.347,.55,.135)
    p.bust(neck_size=(.106,.139,.089),shoulders=(.32,.229,.18),skin=skin,garment=cloth,trim=ivory)
    p.face(face,skin,(.398,.54,.12,0.,.43),(.47,.080,.18,0.,.40))
    for s,label in ((-1,'l'),(1,'r')):
        p.volume('ear.'+label,(s*.231,1.596,-.005),(.036,.059,.044),skin)
        p.volume('earring.'+label,(s*.241,1.489,.038),(.018,.038,.013),ivory,steps=2)
    p.volume('hair.cap',(0,1.780,-.089),(.280,.249,.193),deep,steps=3)
    # Border locks hug the temples, then turn away; the bangs are not mirrored.
    strands=[
        ('fringe.left', [(-.055,1.965,.029),(-.134,1.916,.114),(-.194,1.805,.154),
            (-.217,1.678,.159),(-.175,1.588,.167),(-.121,1.578,.181)],
            [.035,.066,.058,.048,.030,.004],[.024,.044,.035,.027,.018,.003],lime),
        ('fringe.center',[(-.031,1.984,.064),(-.024,1.927,.135),(-.022,1.848,.193),
            (.026,1.753,.174),(.108,1.701,.179)],
            [.033,.060,.050,.040,.003],[.022,.045,.037,.022,.003],lime),
        ('fringe.right',[(.007,1.971,.074),(.132,1.925,.109),(.206,1.852,.112),
            (.242,1.757,.092),(.272,1.685,.119),(.318,1.671,.136)],
            [.035,.084,.065,.048,.037,.003],[.034,.048,.041,.030,.022,.003],lime),
        ('fringe.left_outer',[(-.014,1.979,-.022),(-.164,1.957,-.002),(-.277,1.881,.021),
            (-.285,1.752,.034),(-.313,1.693,.042)],
            [.035,.071,.085,.052,.003],[.030,.045,.048,.025,.003],lime),
        ('fringe.loop',[(-.068,1.992,.020),(-.032,2.100,.002),(.059,2.163,-.013),
            (.149,2.135,-.016),(.167,2.049,.004),(.113,2.015,.022)],
            [.029,.043,.050,.043,.039,.003],[.020,.016,.016,.017,.022,.003],lime),
        ('fringe.accent',[(-.103,1.938,.123),(-.057,1.839,.184),(.011,1.783,.206),
            (.104,1.766,.179),(.163,1.809,.145)],
            [.015,.028,.035,.024,.003],[.010,.017,.018,.012,.003],None),
    ]
    for name,points,w,h,tip in strands:
        p.strand('hair.'+name,points,w,h,pink,tip,steps=5)
    for s,label in ((-1,'l'),(1,'r')):
        for i in range(3):
            p.strand(f'hair.{label}.wave{i}',[(s*(.154+.023*i),1.905-.098*i,-.144),
                (s*(.246+.020*i),1.859-.102*i,-.118),
                (s*(.341+.024*i),1.828-.079*i,-.029),
                (s*(.338+.023*i),1.752-.101*i,.014),
                (s*(.393+.020*i),1.772-.100*i,.026)],
                [.045,.060,.066,.041,.003],[.034,.052,.047,.026,.003],pink if i%2==0 else deep,steps=4)
    # Three continuous strands weave over/under by alternating depth; not beads.
    for strand in range(3):
        knots=[]; widths=[]; thicknesses=[]
        for i in range(13):
            t=i/12
            phase=t*2.5*math.tau+strand*math.tau/3
            knots.append((.220+.110*t+(.050-.016*t)*math.cos(phase),
                         1.666-.548*t,.027+.036*t+(.055-.020*t)*math.sin(phase)))
            widths.append(.051*(1-.55*t))
            thicknesses.append(.044*(1-.55*t))
        widths[-1]=thicknesses[-1]=.006
        p.strand(f'hair.braid.{strand}',knots,widths,thicknesses,pink,lime,steps=3)
    p.strand('garment.forearm',[(-.300,1.211,-.012),(-.235,1.125,.081),(-.146,1.154,.180),
        (-.064,1.216,.244),(.011,1.268,.267)],
        [.090,.114,.093,.071,.043],[.094,.094,.081,.054,.031],cloth,
        steps=4,roll=[18,26,16,4,-11])
    p.strand('garment.cuff',[(-.033,1.239,.259),(-.010,1.255,.264),(.012,1.274,.270)],
        [.044,.043,.032],[.035,.036,.025],ivory,steps=3)
    p.hand('hand.raised',hand,skin)
    return p


def flt(p):
    return [min(x[0] for x in p), min(x[1] for x in p),max(x[0] for x in p),max(x[1] for x in p)]


def precheck(prism):
    """Catch undersized art controls before calling the guarded native helper."""
    r=prism['ring']; f=prism['finish']; depth=prism['depth']
    assert all(math.dist(a[1:],b[1:])>=.01 for a,b in zip(r,r[1:]+r[:1]))
    if f['mode']=='loft':
        rows=f['stations']
        assert all(x>=.05 and y>=.05 for _,x,y,*_ in rows)
        assert all((b[0]-a[0])*depth/f['steps']>=.0005 for a,b in zip(rows,rows[1:])),f
    else:
        rows=f['knots']
        ds=[math.dist(a[:3],b[:3]) for a,b in zip(rows,rows[1:])]
        assert len(r)*((len(rows)-1)*f['steps']+1)<=2048
        assert min(ds)*depth>=.005 and all(min(row[3:5])>=.025 for row in rows)
        for a,b,c,ab,bc in zip(rows,rows[1:],rows[2:],ds,ds[1:]):
            assert sum((b[i]-a[i])*(c[i]-b[i]) for i in range(3))/(ab*bc)>-.70,rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prepare-only',action='store_true',help='Save typed inputs, no native or visual claim')
    args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    p=author(Face())
    shape_trial=author(replace(Face(),eye_separation=.198,mouth_smile=.009))
    parts=lambda h:{e['prism']['id']:e['prism'] for e in h.d.edits}
    # Perturb controls independently: the eye and mouth move, the rest does not.
    a,b=parts(p),parts(shape_trial)
    def estimate(prisms):
        points=triangles=0
        for prism in prisms.values():
            precheck(prism)
            p=prism['finish']
            layers=(len(p['knots'] if p['mode']=='spine' else p['stations'])-1)*p['steps']+1
            n=len(prism['ring'])
            points+=layers*n
            triangles+=2*(layers-1)*n+2*(n-2)
        assert len(prisms)<=64 and points<=16384 and triangles<=32000,(len(prisms),points,triangles)
        return {'entities':len(prisms),'cooked_points_upper_bound':points,'triangles_upper_bound':triangles}
    limits=estimate(a)
    estimate(b)
    varied={name for name,key in p.tags.items() if a[key]!=b[key]}
    assert varied=={name for name in p.tags if name.startswith(('eye.','brow.'))}|{'mouth.seam'},varied
    curl_trial=parts(author(Face(),replace(HANDS,finger_curl=(.15,.20,1.32,1.27))))
    hand_delta={name for name,key in p.tags.items() if a[key]!=curl_trial[key]}
    assert hand_delta=={'hand.raised.ring'},hand_delta
    for name in hand_delta:
        precheck(curl_trial[p.tags[name]])
    source_info=dict(name=SOURCE.name,sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        observations=['asymmetric fringe','arched curl','large green round irises, pink pupil',
                      'separate three-dimensional side braid','high dark collar and cream layer',
                      'wrist by the chin, index and middle extended above folded ring and little finger'],
        not_in_slice=['foreground prop','full body from missing angles','rigged animation','welded unified hand surface'],
        absolute_3d_dimensions='not inferred from image')
    save(OUT/'portrait.recipe.json',dict(reference=source_info,layout=asdict(Face()),
         hand=asdict(HANDS),parts=p.tags,palette=p.palette,color_ramps=p.ramps,operations=p.d.edits))
    if args.prepare_only:
        print(json.dumps(dict(status='AUTHORING_INPUTS_ONLY',limits=limits,
                              independent_parameter_changes=sorted(varied),independent_hand_changes=sorted(hand_delta))))
        return
    document=need(call('anvil.create',document_id=DOC,dry_run=False))['document']
    for i in range(0,len(p.d.edits),24):
        document=need(call('anvil.apply',document=document,expected_revision=document['revision'],
            operations=p.d.edits[i:i+24],dry_run=False))['document']
    scene=OUT/'portrait.anvil.scene.json'
    save(scene,document)
    reopened=json.loads(scene.read_bytes())
    geo=need(call('anvil.inspect',document=reopened,dry_run=False))['geometry']
    assert verify(geo)==len(p.tags)
    ids={o['id']:o for o in geo['objects']}
    by_name={k:ids[v]['points'] for k,v in p.tags.items()}
    hd=flt(by_name['head.surface'])
    ew=flt(by_name['eye.r.sclera'])
    ir=flt(by_name['eye.r.iris'])
    eye_ratio=(ew[2]-ew[0])/(hd[2]-hd[0]); iris_ratio=(ir[2]-ir[0])/(ew[2]-ew[0])
    assert .32<eye_ratio<.39 and .52<iris_ratio<.70,(eye_ratio,iris_ratio)
    assert max(y for _,y,_ in by_name['hair.fringe.loop'])>hd[3]+.15
    assert min(y for _,y,_ in by_name['hair.braid.0'])<hd[1]-.20
    lip_points=by_name['mouth.seam']
    assert min(y for _,y,_ in lip_points)+.010<max(y for _,y,_ in lip_points)
    palm=by_name['hand.raised.palm']
    high=lambda name:max(y for _,y,_ in by_name['hand.raised.'+name])
    assert min(high('index'),high('middle'))>max(high('ring'),high('little'))+.020,{
        n:high(n) for n in ('index','middle','ring','little')}
    assert max(y for _,y,_ in by_name['garment.cuff'])>min(y for _,y,_ in palm)
    for name in ('thumb','index','middle','ring','little'):
        assert min(math.dist(p,q) for p in by_name['hand.raised.'+name][:12] for q in palm)<.016,name
    curve=deepcopy(a[p.tags['hair.fringe.loop']])
    # Duplicate adjacent controls must not publish the preceding valid edit in the batch.
    bad=deepcopy(curve)
    bad['finish']['knots'][1][:3]=bad['finish']['knots'][0][:3]
    # A separate valid edit proves the original keeps its IDs, bands and all other geometry.
    curve['finish']['knots'][2][1]+=.022
    edits=[dict(op='replace',prism=x) for x in (curve,bad)]
    args=dict(document=reopened,expected_revision=reopened['revision'],dry_run=False)
    rejected=call('anvil.apply',operations=edits,**args)
    assert rejected['errors']==['ANVIL_SPINE_SEGMENT_SHORT'] and 'document' not in rejected['result']
    variant=need(call('anvil.apply',operations=edits[:1],**args))['document']
    inspected=need(call('anvil.inspect',document=variant,dry_run=False))['geometry']
    edited={o['id']:o for o in inspected['objects']}
    assert edited.keys()==ids.keys()
    deltas={}
    for key,x in ids.items():
        y=edited[key]
        assert x['triangles']==y['triangles'] and x['triangleBands']==y['triangleBands']
        deltas[key]=max(math.dist(u,v) for u,v in zip(x['points'],y['points'],strict=True))
    target=deltas.pop(curve['id'])
    assert .015<target<.040 and max(deltas.values())<1.e-10,(target,max(deltas.values()))
    colors={}
    for key,spec in p.ramps.items():
        rows=(spec['knots']-1)*spec['steps']+1
        points=ids[key]['points']
        assert len(points)%rows==0
        span=len(points)//rows
        def color(i):
            t=max(0,min(1,(i//span/(rows-1)-.48)/.44))
            t=t*t*(3-2*t)
            return [a+(b-a)*t for a,b in zip(spec['root'],spec['tip'])]
        colors[key]=[color(i) for i in range(len(points))]
        assert colors[key][0]==list(spec['root']) and all(abs(a-b)<1.e-6 for a,b in zip(colors[key][-1],spec['tip']))
    # Soft cheek/forehead transition as a preview-only color operation on native head geometry.
    head=p.tags['head.surface']; p.palette[head]=(1,1,1,0.,.62)
    colors[head]=[]
    for x,y,z in ids[head]['points']:
        weight=.24*math.exp(-((abs(x)-.135)/.072)**2-((y-1.569)/.059)**2)*max(0,min(1,(z-.06)/.06))
        colors[head].append([a+(b-a)*weight for a,b in zip((.84,.57,.46),(.90,.26,.24))])
    blob,count=pack(geo,-.14,(0,1.643,.03),1.91,p.palette,smooth=True,elevation=.058,vertex_tints=colors)
    image=OUT/'portrait_front.glb'; image.write_bytes(blob)
    report=dict(owner='ANVIL_PINS_PORTRAIT',status='NATIVE_MCP_PREVIEW_INPUT_NOT_VISUAL_ACCEPTANCE',reference=source_info,
        solids=len(p.tags),source_sha256=hashlib.sha256(scene.read_bytes()).hexdigest(),
        recipe_sha256=hashlib.sha256((OUT/'portrait.recipe.json').read_bytes()).hexdigest(),
        checks=dict(independent_profile_controls=sorted(varied),eye_width_face_ratio=eye_ratio,
                    iris_width_eye_ratio=iris_ratio,connected_mesh_parts=len(p.tags),
                    spine_reopen_and_edit=True,invalid_spine_batch_rollback=True,
                    cap_and_side_ids_stable=True,preview_only_vertex_color_parts=len(colors),
                    edited_spine_max_point_delta_m=target,untouched_max_point_delta_m=max(deltas.values()),
                    hand_controls=sorted(hand_delta),finger_tip_heights={n:high(n) for n in
                    ('index','middle','ring','little','thumb')}),
        derived=dict(portrait_front=dict(sha256=hashlib.sha256(blob).hexdigest(),triangles=count,renderables=len(p.tags))))
    save(OUT/'receipt.json',report)
    print(json.dumps(report))


if __name__=='__main__':
    main()
