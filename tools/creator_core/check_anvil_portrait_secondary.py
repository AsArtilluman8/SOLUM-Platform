#!/usr/bin/env python3
"""Integrate secondary facial forms and test contact on native cooked geometry."""
from copy import deepcopy
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import numpy as np

from anvil_portrait import Portrait, ellipse
from anvil_surface_witness import TriangleWitness
from check_anvil_architecture import Design, call, pack, save, verify
from check_anvil_portrait_aperture import OUT as PRIOR, cooked
from check_anvil_portrait_blockout import WORK, project
from check_anvil_portrait_face import eye_map, front_field, preserved_delta, replace
from check_anvil_portrait_reseat import seated
from review_anvil_character import digest


OUT=WORK/'portrait_brunette_secondary_11'


def sculpt_head(source):
    piece=deepcopy(source)
    orbit=piece['finish']['frontStamps'][:2]
    # Secondary forms share the head surface. Keep old orbit and brow volumes.
    piece['finish']['frontStamps']=orbit+[
        [-.104,-.069,.105,.090,.019],[.103,-.069,.108,.092,.018],  # malar planes
        [.004,-.141,.094,.067,.004],  # oral mound
        [.002,-.032,.043,.093,.027],  # continuous bridge and tip
        [.002,-.090,.044,.034,-.003], # subnasal separation
    ]
    return piece


def lip_triplet(x,y,skin,parts,*,fuller=False):
    p=Portrait(Design())
    samples=(-.055,-.041,-.025,-.009,.007,.025,.041,.055)
    seam=(-.001,.0005,-.0005,.000,-.0010,.0002,.0005,.001)
    upper=(0.,.004,.006,.0088,.0068,.0075,.0045,0.)
    lower=(0.,.0045,.008,.0095,.010,.0085,.0045,0.)
    ribs=(.22,.55,.83,1.,.99,.85,.56,.22)
    entries=[]; tints={}
    for name,offsets,half,depth,seat,tint in (
            ('mouth.upper_lip',upper,.006,.0054,.0024,(.38,.095,.108,0.,.55)),
            ('mouth.lower_lip',tuple(-v for v in lower),.0072,.0062,.0028,(.54,.176,.158,0.,.56)),
            ('mouth.inner_seam',(0.,)*8,.0045,.0044,.0021,(.095,.021,.027,0.,.76))):
        if fuller and name!='mouth.inner_seam':
            offsets=tuple(v*1.58 for v in offsets)
            half*=1.75; depth*=1.55; seat*=1.3
        path=[(x+u,y+v+w) for u,v,w in zip(samples,seam,offsets,strict=True)]
        points=[(u,v,z-seat) for (u,v),z in zip(path,skin(path),strict=True)]
        prism=p.strand(name,points,[half*r for r in ribs],[max(.0009,depth*r) for r in ribs],
                       tint,steps=3,profile=ellipse(.032,.032,12))
        for row in prism['finish']['knots']:
            row[3]*=.10/.032; row[4]*=.10/.032
        prism['id']=parts[name]; entries.append(dict(op='replace',prism=prism)); tints[prism['id']]=tint
    return entries,tints


def cap_points(mesh,entity):
    # For this spine finish, last ring is the native front cap edge.
    assert entity['finish']['mode']=='spine'
    points=np.asarray(mesh['points'],dtype=float); n=len(entity['ring'])
    cap=points[-n:]; center=cap.mean(0)
    samples=np.concatenate((cap,center[None,:],(cap+center)*.5),axis=0)
    return center,samples


def tip_quality(mesh,entity,lips,face):
    center,samples=cap_points(mesh,entity)
    distances=[[mesh.closest(p)['distance_m'] for p in samples] for mesh in lips]
    dz=[float(z-f) for (x,y,z),f in zip(samples,face([p[:2] for p in samples]),strict=True)]
    return dict(tip_center_m=center.tolist(),sample_count=len(samples),
        upper_mm=1000.*min(distances[0]),lower_mm=1000.*min(distances[1]),
        closest_mm=1000.*min(min(row) for row in distances),near_lip_samples=sum(min(row)<=.002 for row in zip(*distances)),
        min_cap_head_z_clearance_mm=1000.*min(dz),cap_samples_behind_head_over_1mm=sum(d<-.001 for d in dz))


def check_erase(doc,removed,kept):
    args=dict(document=doc,expected_revision=doc['revision'],dry_run=False)
    # Fail after a successful write in the internal candidate, never release that candidate.
    result=call('anvil.apply',operations=[dict(op='erase',entity=removed),dict(op='erase',entity=removed)],**args)
    assert not result['ok'] and result['errors']==['BLOCKOUT_TARGET_MISSING'] and 'document' not in result['result'], result
    stale=call('anvil.apply',operations=[dict(op='erase',entity=kept)],**dict(args,expected_revision=doc['revision']-1))
    assert not stale['ok'] and stale['errors']==['SCENE_REVISION_STALE'],stale
    return dict(duplicate_then_rollback=result['errors'][0],stale=stale['errors'][0])


def main():
    raw=(PRIOR/'brunette.anvil.scene.json').read_bytes(); base=json.loads(raw)
    proof10=json.loads((PRIOR/'receipt.json').read_text()); assert proof10['source_sha256']==digest(raw)
    recipe=json.loads((WORK/'portrait_brunette_04/brunette.recipe.json').read_text())
    face_ids=json.loads((WORK/'portrait_brunette_face_06/receipt.json').read_text())['face_parts']
    parts=dict(recipe['parts'],**face_ids); entities={e['id']:e for e in base['entities']}
    nid=lambda key:parts[key]
    head=nid('head.surface'); straw=nid('drink.straw'); tip0=entities[straw]; tape=nid('face.nose_tape')
    erased={nid(key):key for key in ('nose.bridge','nose.tip','nose.l.nostril','nose.r.nostril','eye.l.outline','eye.r.outline')}
    failures=check_erase(base,next(iter(erased)),head)
    _,old=cooked(base); skin0=front_field(old[head]); sculpt=sculpt_head(entities[head]); x,y,_=sculpt['origin']
    ops=[dict(op='replace',prism=sculpt)]+[dict(op='erase',entity=i) for i in erased]
    mid=replace(base,ops); _,new=cooked(mid); skin=front_field(new[head])
    probes={'malar_left':(x-.109,y-.070),'malar_right':(x+.108,y-.072),
            'nose_bridge':(x,y-.005),'nose_tip':(x+.003,y-.051),'nose_base':(x,y-.099)}
    stats={key:1000*(b-a) for key,a,b in zip(probes,skin0(probes.values()),skin(probes.values()),strict=True)}
    assert all(3.<stats[k]<18 for k in ('malar_left','malar_right')),stats
    assert stats['nose_bridge']>8 and stats['nose_tip']>stats['nose_bridge']*.75,stats
    tape_change=seated(entities[tape],[new[head]],.0016)
    edits,tints=lip_triplet(x-.002,y-.135,skin,parts)
    edits.append(dict(op='replace',prism=tape_change))
    ready=replace(mid,edits); _,form=cooked(ready)
    keys=('mouth.upper_lip','mouth.lower_lip')
    witness=lambda mesh:[TriangleWitness(mesh[nid(key)]['points'],mesh[nid(key)]['triangles']) for key in keys]
    before=tip_quality(old[straw],tip0,witness(old),skin0)
    rims=[front_field(form[nid(key)]) for key in (*keys,'mouth.inner_seam')]
    tx,ty=x-.019,y-.135
    surface=max(v for f in rims if (v:=f([(tx,ty)])[0]) is not None)
    # Aim at the existing new lip surface. Keep entry/root and first tangent at the cup unchanged.
    straw_candidate=deepcopy(tip0); ox,oy,oz=tip0['origin']
    end=np.array((tx,ty,surface+.0020))-np.array((ox,oy,oz))
    tail=straw_candidate['finish']['knots']; old_end=np.array(tail[-1][:3]); delta=end-old_end
    assert np.linalg.norm(delta)<.065
    tail[-1][:3]=end.tolist()
    tail[-1][3:5]=[.062,.062]
    final=replace(ready,[dict(op='replace',prism=straw_candidate)]); g,mesh=cooked(final)
    assert verify(g)==len(old)-len(erased) and set(mesh)==set(old)-set(erased)
    affected={head,straw,tape,*[nid(key) for key in (*keys,'mouth.inner_seam')]}
    assert all(preserved_delta(old[i],mesh[i])<1.e-12 for i in mesh if i not in affected)
    anchored=len(tip0['ring'])*tip0['finish']['steps']
    assert preserved_delta(old[straw]['points'][:anchored],mesh[straw]['points'][:anchored])<1.e-12
    after=tip_quality(mesh[straw],straw_candidate,witness(mesh),skin)
    assert after['closest_mm']<2.5 and after['near_lip_samples']>0,after
    assert after['cap_samples_behind_head_over_1mm']<=2,after
    shot=proof10['derived']['brunette_front']['camera']; xy0=project(np.array([before['tip_center_m']]),shot)[0]
    xy1=project(np.array([after['tip_center_m']]),shot)[0]
    # Keep the same aperture texture recipe/hashes installed by 10; this packet only resculpts its backing skin.
    maps,uv={},{}
    for name,w,h in [('eye.l.',.058,.030),('eye.r.',.055,.033)]:
        i=nid(name+'sclera'); ex,ey,_=entities[i]['origin']
        baked=eye_map(w,h,tuple(proof10['measurements'][name]['pupil_uv_offset_m']),True,iris_radius=.027)
        assert digest(bytes.fromhex(baked['baseColorSrgb']))==proof10['maps'][i]
        maps[i]=('anvil_common_aperture_iris_'+name,baked)
        uv[i]=[(.5+(a-ex)/(2.2*w),.5-(b-ey)/(2.2*h)) for a,b,_ in mesh[i]['points']]
        tints[i]=(1.,1.,1.,0.,.35)
        tints[nid(name+'upper_lid')]=(.075,.025,.031,0.,.58)
        tints[nid(name+'lower_lid')]=(.49,.204,.182,0.,.59)
        tints[nid(name+'crease')]=(.41,.28,.26,0.,.65)
    roles={v:k for k,v in parts.items()}
    for i in mesh:
        tone=.27 if roles.get(i,'').startswith('hair.') else .43
        tints.setdefault(i,(tone,tone,tone,0.,.80))
    tints[straw]=(.105,.081,.079,0.,.59)
    results={}; OUT.mkdir(exist_ok=False)
    scene=OUT/'brunette.anvil.scene.json'; save(scene,final)
    save(OUT/'operations.json',dict(prior_revision=base['revision'],sculpt=ops,attachments=edits,
                                  end=dict(op='replace',prism=straw_candidate)))
    for key,row in proof10['derived'].items():
        cam=row['camera']; glb,n=pack(g,cam['yaw'],cam['target'],cam['distance'],tints,smooth=True,
                                    elevation=cam['elevation'],authored_uv=uv,preview_maps=maps)
        (OUT/(key+'.glb')).write_bytes(glb)
        results[key]=dict(sha256=digest(glb),triangles=n,renderables=len(mesh),camera=cam)
    result=dict(owner='ANVIL_PORTRAIT_SECONDARY',status='NATIVE_SECONDARY_FORMS_NOT_ART_ACCEPTANCE',
          source_sha256=digest(scene.read_bytes()),prior_sha256=digest(raw),solids=len(mesh),linked_placements=1,
          derived=results,erased=erased,unchanged=len(mesh)-len(affected),rollback=failures,head_front_delta_mm=stats,
          straw_contact=dict(before=before,after=after,anchored_vertices=anchored,before_px=xy0.tolist(),after_px=xy1.tolist(),
          evidence_limit='BOUNDED_CAP_SAMPLES_NEAREST_TRIANGLE_AND_FRONT_Z_NOT_SOLID_COLLISION_OR_CHEWING'))
    save(OUT/'receipt.json',result); print(json.dumps(result))


if __name__=='__main__': main()
