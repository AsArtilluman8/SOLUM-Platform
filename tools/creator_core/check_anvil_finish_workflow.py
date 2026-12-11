#!/usr/bin/env python3
"""Create three reusable authoring recipes with native Anvil operations and typed MCP."""
from copy import deepcopy
import hashlib
import json
import math
import re
import sys
import uuid

from check_anvil_architecture import ROOT, Design, call, need, pack, save, verify

NS=uuid.UUID('114380d7-b385-48ef-827d-6d91fbf72077')
OUT=ROOT/'_work/anvil_3d_20261121/gothic_street_01/anvil_finish_bench_01'
SHA=lambda data: hashlib.sha256(data).hexdigest()


class Form:
    def __init__(self,name):
        self.name=name
        self.doc_id='scene:'+str(uuid.uuid5(NS,name))
        self.design=Design()
        self.names={}
        self.tints={}

    def profile(self,name,at,depth,boundary,tint,yaw=0,**finish):
        part=self.design.profile(*at,depth,boundary,yaw)
        key='entity:'+str(uuid.uuid5(NS,self.name+'/'+name))
        assert name not in self.names
        part['id']=key
        if finish:part['finish']=finish
        self.names[name]=key;self.tints[key]=tint
        return part

    def round(self,name,at,width,height,depth,radius,tint,yaw=0):
        return self.profile(name,at,depth,[(-width/2,0),(width/2,0),(width/2,height),(-width/2,height)],
                   tint,yaw,mode='round_caps',steps=4,amount=radius)

    def follow(self,name,points,radius,tint,steps=5,guide=(0,0,1)):
        origin=points[0][:3]
        # The native source profile edge floor is 10 mm. Apply smaller
        # authored cross-sections via the existing per-knot scale contract.
        template_radius=max(.024,radius)
        scale=radius/template_radius
        knots=[[x-origin[0],y-origin[1],z-origin[2],s*scale,s*scale,roll] for x,y,z,s,roll in points]
        return self.profile(name,origin,1.,ellipse(template_radius,template_radius,12),tint,
            mode='spine',steps=steps,guide=guide,knots=knots)


def ellipse(xradius,yradius,n=24):
    return [(xradius*math.cos(k*math.tau/n),yradius*math.sin(k*math.tau/n)) for k in range(n)]


IRON=(.16,.175,.182,.65,.37)
BRONZE=(.53,.27,.083,.58,.39)
STONE=(.47,.40,.30,0,.76)
LIMESTONE=(.63,.54,.425,0,.67)
TEAL=(.034,.116,.112,0,.51)
GLAZE=(.87,.57,.21,.16,.28,.76)


def lamp():
    f=Form('lantern')
    plate=f.round('wall mount', (0,.68,-.11),.28,1.12,.12,.042,IRON)
    f.round('raised escutcheon',(0,.81,.002),.19,.86,.077,.023,BRONZE)
    main=f.follow('forged scroll',[(0,1.66,.06,1,0),(0,1.76,.21,.97,0),
        (.045,1.76,.44,.90,8),(.062,1.64,.66,.79,16),(.030,1.49,.78,.65,12),
        (0,1.42,.88,.52,0)],.047,IRON)
    f.follow('diagonal strut',[(0,.88,.065,1,0),(.02,.95,.29,.93,6),(.025,1.14,.63,.78,13),(0,1.40,.86,.58,0)],
        .028,BRONZE)
    for side in (-1,1):
        f.follow('forged leaf '+str(side),[(0,1.63,.48,1,0),(.12*side,1.66,.52,.94,10),
            (.21*side,1.58,.56,.69,31),(.23*side,1.49,.635,.38,60),
            (.195*side,1.46,.72,.12,78)],.025,IRON)
    f.follow('ceiling finial',[(0,1.40,.89,1,0),(0,1.30,.89,.76,0),(0,1.22,.89,.85,0)],.043,BRONZE)
    foot=f.follow('turned bronze foot',[(0,.538,.89,.56,0),(0,.576,.89,.78,0),(0,.614,.89,1.,0),
        (0,.658,.89,1.,0),(0,.692,.89,.86,0)],.216,BRONZE)
    f.follow('flared roof',[(0,1.131,.89,1,0),(0,1.16,.89,1,0),(0,1.192,.89,.90,0),(0,1.227,.89,.73,0),
        (0,1.28,.89,.47,0),(0,1.298,.89,.31,0)],.26,IRON,steps=5)
    f.follow('glass tapered sleeve',[(0,.682,.89,.84,0),(0,.725,.89,.86,0),(0,1.10,.89,1.,0),(0,1.15,.89,.92,0)],
        .202,GLAZE)
    for k in range(6):
        a=math.tau*k/6
        pts=[(r*math.cos(a),y,.89+r*math.sin(a),s,0) for r,y,s in
             [(.175,.65,1),(.196,.73,.83),(.222,1.08,.83),(.243,1.16,1)]]
        f.follow('bronze cage rib '+str(k),pts,.016,BRONZE,steps=4)
    edited=deepcopy(plate);edited['finish']['amount']=.048
    armed=deepcopy(main);armed['finish']['knots'][-2][0]+=.025
    return f,[edited,armed],(.025,1.19,.47),2.62


def gothic(w,spring,tip,base,n=10):
    points=[(-w,base),(w,base),(w,spring)]
    for sign,order in [(1,range(1,n+1)),(-1,range(n-1,-1,-1))]:
        points.extend((sign*w*math.cos(math.pi*.5*k/n)**.79,
                    spring+(tip-spring)*math.sin(math.pi*.5*k/n)) for k in order)
    points[n+2]=(0.,tip)
    return points


def aperture(f,name,at,depth,outer,holes,tint):
    drops=[]
    end=len(outer)+8
    for hole in holes:
        drops.append([[end+i,*p] for i,p in enumerate(hole)]);end+=len(hole)
    return f.profile(name,at,depth,outer,tint,mode='pierced',steps=0,stamps=[],holes=drops)


def window():
    f=Form('tracery')
    surround=aperture(f,'outer chamfered reveal',(0,0,-.14),.28,
        gothic(.92,1.64,2.56,.10),[gothic(.68,1.58,2.29,.31)],STONE)
    aperture(f,'forward moulded band',(0,0,.12),.072,gothic(.855,1.64,2.49,.14),
        [gothic(.72,1.58,2.34,.27)],LIMESTONE)
    aperture(f,'inner stepped margin',(0,0,.095),.047,gothic(.725,1.59,2.342,.26),
        [gothic(.66,1.55,2.26,.33)],STONE)
    f.round('drip sill', (0,.065,.07),1.98,.16,.34,.043,LIMESTONE)
    f.round('inset sill', (0,.22,.052),1.61,.12,.29,.026,STONE)
    for side in (-1,1):
        x=.326*side
        aperture(f,'lancet grouping '+str(side),(x,0,.074),.092,
            gothic(.316,1.36,1.95,.28,8),[gothic(.263,1.35,1.85,.394,8)],LIMESTONE)
        f.round('border column '+str(side),(side*.685,.33,.154),.073,1.185,.095,.022,LIMESTONE)
        f.round('springer '+str(side),(side*.688,1.48,.143),.123,.085,.13,.025,STONE)
        f.round('cap at sill '+str(side),(side*.67,.32,.131),.124,.108,.137,.030,STONE)
    f.round('center mullion',(0,.305,.083),.088,1.26,.143,.023,LIMESTONE)
    f.round('mullion cap',(0,1.485,.092),.128,.060,.149,.020,STONE)
    ox=[(x,y+2.045) for x,y in ellipse(.206,.205,18)]
    ix=[(x*.54,(y-2.045)*.54+2.045) for x,y in ox]
    aperture(f,'upper open rose',(0,0,.08),.097,ox,[ix],LIMESTONE)
    for k in range(5):
        a=math.tau*k/5
        x=.15*math.cos(a);y=2.045+.15*math.sin(a)
        f.profile('rose pin '+str(k),(x,y,.174),.050,ellipse(.026,.026,8),BRONZE,
                  mode='round_caps',steps=3,amount=.007)
    edited=deepcopy(surround);edited['depth']=.34
    return f,[edited],(0,1.32,.07),4.25


def ivy():
    f=Form('vine')
    f.round('weathered trellis post',(0,.00,-.14),.224,2.16,.246,.030,(.33,.21,.106,0.,.84))
    f.round('stone anchorage',(0,-.055,-.205),.43,.19,.385,.045,STONE)
    f.round('eave beam',(.39,1.97,-.15),1.16,.19,.25,.040,(.35,.232,.135,0.,.86))
    def twist(t):
        th=.23+t*math.tau*1.8
        return (.208*math.cos(th),.07+t*1.90,.02+.195*math.sin(th),1.-.72*t,42*t)
    trunk=f.follow('living stem around support',[twist(k/12) for k in range(13)],.025,
        (.194,.112,.042,0,.84),steps=5,guide=(0,0,1))
    f.follow('branch along eave',[(.14,1.61,.18,1.,0),(.30,1.82,.174,.89,5),(.476,1.99,.150,.77,15),
               (.66,1.975,.125,.65,20),(.82,1.87,.092,.39,28),(.94,1.77,.15,.21,40)],.016,
               (.197,.127,.047,0,.84),steps=5)
    greens=[(.125,.30,.054,0,.71),(.28,.43,.09,0,.74),(.125,.237,.064,0,.66)]
    for k in range(12):
        t=.125+.067*k
        x,y,z,_,_=twist(t)
        side=1 if k%2==0 else -1
        leaf_pos=(x+.105*side,y+.072,z+.085)
        f.follow('rooted leaf stalk '+str(k),[(x,y,z,1,0),
              (x+.060*side,y+.036,z+.037,.68,5),(*leaf_pos,.37,7)],.010,
              (.155,.196,.051,0,.83),steps=3)
        scale=.125+.018*math.sin(k*2)
        ring=ellipse(scale,.588*scale,14)
        a=.46*side
        shaped=[(u*math.cos(a)-v*math.sin(a),u*math.sin(a)+v*math.cos(a)) for u,v in ring]
        f.profile('creased living leaf '+str(k),leaf_pos,.02,shaped,greens[k%3],yaw=12*side,
            mode='warp',steps=2,stamps=[[0.,0.,scale,.59*scale,.023]])
    edit=deepcopy(trunk);edit['finish']['knots'][-1][-1]+=12
    return f,[edit],(.30,1.12,.06),3.52


def run():
    name=sys.argv[1] if len(sys.argv)>1 else OUT.name
    assert re.fullmatch(r'anvil_finish_bench_[0-9]{2}',name), 'NEW_REVIEW_OUTPUT_SCOPE'
    out=OUT.parent/name
    out.mkdir(exist_ok=False)
    reports={}
    for make in (lamp,window,ivy):
        f,updates,target,distance=make()
        dst=out/f.name
        dst.mkdir()
        empty=need(call('anvil.create',document_id=f.doc_id,dry_run=False))['document']
        before=empty
        for j in range(0,len(f.design.edits),24):
            before=need(call('anvil.apply',document=before,expected_revision=before['revision'],
                         operations=f.design.edits[j:j+24],dry_run=False))['document']
        edits=[dict(op='replace',prism=p) for p in updates]
        after=need(call('anvil.apply',document=before,expected_revision=before['revision'],
                operations=edits,dry_run=False))['document']
        assert after['revision']==before['revision']+len(edits)
        reject=call('anvil.apply',document=after,expected_revision=before['revision'],operations=edits,dry_run=False)
        assert not reject['ok'] and 'SCENE_REVISION_STALE' in reject['errors']
        save(dst/'authoring.before.json',before);save(dst/'authoring.after.json',after)
        geometry=need(call('anvil.inspect',document=json.loads((dst/'authoring.after.json').read_bytes()),
                           uv0=True,dry_run=False))['geometry']
        prior=need(call('anvil.inspect',document=before,dry_run=False))['geometry']
        assert verify(geometry)==len(f.names)==verify(prior)
        by={o['id']:o for o in geometry['objects']}
        old={o['id']:o for o in prior['objects']}
        assert set(by)==set(f.names.values())==set(old)
        expected={p['id'] for p in updates}
        def differs(a,b):
            return (a['triangles']!=b['triangles'] or len(a['points'])!=len(b['points'])
                or any(abs(u-v)>1.e-7 for p,q in zip(a['points'],b['points']) for u,v in zip(p,q)))
        actual={k for k in by if differs(old[k],by[k])}
        assert expected==actual, (f.name,'INCORRECT_EDIT_EFFECT',sorted(expected),sorted(actual))
        layout=dict(model_id=f.doc_id,placements=[dict(id='gothic_workshop_bay',origin=[1.12,.31,-.49],yaw_degrees=17.)])
        placed=need(call('anvil.layout',document=after,expected_revision=after['revision'],
                       layout=layout,dry_run=False))['geometry']
        assert {o['id'] for o in placed['objects']}==set(by)
        assert all(o['placementId']=='gothic_workshop_bay' for o in placed['objects'])
        if f.name=='tracery':
            m=need(call('anvil.measure',document=after,entity=f.names['outer chamfered reveal'],
                        queries=[dict(op='ray',axis='z',at=[.12,1.2]),dict(op='ray',axis='z',at=[.81,1.2])],
                        dry_run=False))['measure']
            assert [q['status'] for q in m['queries']]==['MISS','MEASURED']
        save(dst/'layout.json',layout);save(dst/'geometry.json',geometry)
        save(dst/'semantic_ids.json',dict(names=f.names,edited=sorted(expected)))
        save(dst/'palette.json',f.tints)
        for label,ang,elev in [('front',.15,.10),('detail',.57,.20)]:
            blob,faces=pack(geometry,ang,target,distance,f.tints,smooth=True,elevation=elev)
            path=dst/(label+'.glb')
            path.write_bytes(blob)
            reports.setdefault(f.name,dict(native='MCP_CPP_MEASURED',revision=after['revision'],
                operator_modes=sorted({o['finish']['mode'] for o in after['entities'] if 'finish' in o}),
                solids=len(by),source_sha256=SHA((dst/'authoring.after.json').read_bytes()),actual_views={}))
            reports[f.name]['actual_views'][label]=dict(path=str(path),sha256=SHA(blob),triangles=faces)
        save(dst/'fixture.json',reports[f.name])
    save(out/'receipt.json',dict(owner='ANVIL_FINISH_WORKFLOW',models=reports,
         save_reopen=True,stable_ids=True,layout_scope='TRANSFORMED_NATIVE_GEOMETRY_NOT_CITY_INTEGRATION',
         runtime_editor='NOT_TESTED',device_png='PENDING',visual='NOT_ACCEPTED'))
    print(out)


if __name__=='__main__':
    run()
