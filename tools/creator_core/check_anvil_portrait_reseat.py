#!/usr/bin/env python3
"""Review v06 by stage and submit tightly scoped native accessory/cuff edits."""
from copy import deepcopy
import argparse
import json
import math
import struct

from check_anvil_architecture import ROOT,call,need,pack,save,verify
from check_anvil_brunette import xyz
from check_anvil_portrait_face import front_field,preserved_delta,replace
from review_anvil_character import cuff_clearance,digest,glb_access,glb_chunks,material_audit,screen_zones,surface_clearance,unwrap_projected_walls


BASE=ROOT/'_work/anvil_3d_20261121/portrait_brunette_face_06'
OUT=BASE.with_name('portrait_brunette_finish_07')
ZONES={'character_left_shoulder':(721,497,861,583,16),'character_right_grip':(404,417,495,508,13),
       'screen_left_eye':(540,267,623,309,8),'screen_right_eye':(669,264,740,305,8)}
SUPPORT={'jewelry.front_chain':('garment.choker','body.shoulder.r','garment.dress_bodice'),
         'face.cheek_symbol':('head.surface',)}


def positions(entity):
    assert entity['depth']==1 and entity['yawDegrees']==0
    return [[o+x for x,o in zip(k[:3],entity['origin'],strict=True)] for k in entity['finish']['knots']]


def seated(entity,supports,offset):
    target=deepcopy(entity);anchors=positions(target)
    rows=zip(*(front_field(o)([p[:2] for p in anchors]) for o in supports),strict=True)
    origin=target['origin'][2]
    for knot,row in zip(target['finish']['knots'],rows,strict=True):
        z=[d for d in row if d is not None]
        if not z:raise ValueError('ANVIL_FINISH_ATTACHMENT_WITHOUT_SUPPORT')
        knot[2]=max(z)+offset-origin
    return target


def serialize_glb(old,dst):
    enc=json.dumps(old,separators=(',',':'),allow_nan=False).encode()
    enc+=b' '*((-len(enc))%4)
    return (struct.pack('<4sIII4s',b'glTF',2,28+len(enc)+len(dst),len(enc),b'JSON')+enc+
            struct.pack('<I4s',len(dst),b'BIN\0')+dst)


def splice_display(raw,geo,edit_ids):
    # GLB is a review derivative only. Keep every original material/image/UV
    # and swap equal-sized POSITION/NORMAL streams for the native cooked parts.
    old,oldbin=glb_chunks(raw)
    changed=dict(geo,objects=[o for o in geo['objects'] if o['id'] in edit_ids]);assert len(changed['objects'])==len(edit_ids)
    converted,_=pack(changed,.035,xyz(384,358,.04),1.90,smooth=True,elevation=.035)
    src,srcbin=glb_chunks(converted);dst=bytearray(oldbin)
    assert src['nodes'][0]['matrix']==old['nodes'][0]['matrix']
    nodes=lambda g:{n['name']:g['meshes'][n['mesh']]['primitives'] for n in g['nodes'] if 'mesh' in n}
    a,b=nodes(old),nodes(src)
    assert set(b)==edit_ids and edit_ids<=a.keys()
    for ident in edit_ids:
        p,=a[ident];q,=b[ident]
        assert 'indices' not in p and 'indices' not in q
        for attr in ('POSITION','NORMAL'):
            i=p['attributes'][attr];j=q['attributes'][attr]
            off,size,_=glb_access(old,oldbin,i,'VEC3',3);qoff,qs,values=glb_access(src,srcbin,j,'VEC3',3)
            assert size==qs
            dst[off:off+size]=srcbin[qoff:qoff+qs]
            if attr=='POSITION':old['accessors'][i].update(min=values.min(axis=0).tolist(),max=values.max(axis=0).tolist())
    old['asset']['extras']['revision']=geo['revision']
    return serialize_glb(old,dst)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wall-uv',action='store_true',help='Also correct flagged planar UV sidewalls')
    args=parser.parse_args();out=OUT.with_name('portrait_brunette_finish_08') if args.wall_uv else OUT
    prior_raw=(BASE/'brunette.anvil.scene.json').read_bytes();prior=json.loads(prior_raw)
    raw=(BASE/'brunette_front.glb').read_bytes();receipt=json.loads((BASE/'receipt.json').read_text())
    device=json.loads((BASE/'face_vulkan_01/device_stills.json').read_text())['frames']['brunette_front']
    assert digest(prior_raw)==receipt['source_sha256'] and digest(raw)==device['glb_sha256']==receipt['derived']['brunette_front']['sha256']
    parts=json.loads((BASE.with_name('portrait_brunette_04')/'brunette.recipe.json').read_text())['parts']
    display={v:k for k,v in parts.items()};display.update({v:k for k,v in receipt['face_parts'].items()})
    index={e['id']:e for e in prior['entities']}
    before=need(call('anvil.inspect',document=prior,dry_run=False))['geometry']
    by=lambda geo:{o['id']:o for o in geo['objects']}
    start=by(before)
    def fields(geom):
        out={k:surface_clearance(geom[parts[k]],[geom[parts[s]] for s in supports]) for k,supports in SUPPORT.items()}
        palm=index[parts['hand.grip.palm']]
        out['palm_to_cuff']=cuff_clearance(geom[palm['id']],geom[parts['garment.outer_sleeve']],len(palm['ring']))
        return out
    oldstats=fields(start)
    candidate=[]
    for key,offset in [('jewelry.front_chain',.008),('face.cheek_symbol',.0045)]:
        entity=seated(index[parts[key]],[start[parts[n]] for n in SUPPORT[key]],offset)
        candidate.append(dict(op='replace',prism=entity))
    cuff=deepcopy(index[parts['garment.outer_sleeve']]);tail=positions(cuff)[-1]
    root=positions(index[parts['hand.grip.palm']])[0];delta=[a-b for a,b in zip(root,tail,strict=True)]
    assert .020<math.hypot(*delta)<.075
    for i,f in ((-2,.42),(-1,1.06)):
        knot=cuff['finish']['knots'][i]
        knot[:3]=[x+d*f for x,d in zip(knot[:3],delta,strict=True)]
    candidate.append(dict(op='replace',prism=cuff))
    final=replace(prior,candidate);geo=need(call('anvil.inspect',document=final,dry_run=False))['geometry']
    assert verify(geo)==len(parts)
    touched={op['prism']['id'] for op in candidate};end=by(geo)
    assert all(preserved_delta(start[i],end[i])<1.e-12 for i in start if i not in touched)
    for i in touched:assert start[i]['triangles']==end[i]['triangles']
    newstats=fields(end)
    a,b=oldstats['jewelry.front_chain'],newstats['jewelry.front_chain']
    assert b['median_m']<a['median_m']*.60 and b['behind_by_more_than_1mm']<8,(a,b)
    a,b=oldstats['face.cheek_symbol'],newstats['face.cheek_symbol']
    assert b['behind_by_more_than_1mm']<=a['behind_by_more_than_1mm']//3,(a,b)
    assert newstats['palm_to_cuff']['min_m']<.0025,newstats['palm_to_cuff']
    altered=splice_display(raw,geo,touched)
    g,data=glb_chunks(raw);g1,data1=glb_chunks(altered)
    assert g['materials']==g1['materials'] and g['images']==g1['images']
    mat=material_audit(g1,data1,display);uv_before=mat['collapsed_uv'];uv_edits={}
    if args.wall_uv:
        names={r['part'] for r in uv_before}
        assert names=={'hair.fringe','garment.choker','garment.dress_bodice'},names
        data1,uv_edits=unwrap_projected_walls(g1,data1,final,{parts[n] for n in names})
        mat=material_audit(g1,data1,display)
        assert not mat['collapsed_uv'],mat['collapsed_uv']
        altered=serialize_glb(g1,data1)
    audit=dict(owner='ANVIL_CHARACTER_REVIEW',baseline_capture=device,source_revision=prior['revision'],target_revision=final['revision'],
               before=oldstats,after=newstats,materials=mat,uv_before=uv_before,sidewall_uv_edits=uv_edits,
               baseline_screen_zones=screen_zones(raw,display,ZONES),
               candidate_screen_zones=screen_zones(altered,display,ZONES),
               outstanding=['finger and thumb pose / native contact gate','artistic eye and expression review',
                            'cause of isolated shoulder mark needs paired identical-geometry light evidence',
                            'UV overlap/art quality not inferred from texture wiring'])
    out.mkdir(exist_ok=False);save(out/'brunette.anvil.scene.json',final)
    (out/'brunette_front.glb').write_bytes(altered)
    save(out/'character_review.json',audit);save(out/'operations.json',candidate)
    save(out/'receipt.json',dict(owner='ANVIL_CHARACTER_RESEAT',status='NATIVE_GEOMETRY_NOT_VISUALLY_ACCEPTED',
         source_sha256=digest((out/'brunette.anvil.scene.json').read_bytes()),prior_sha256=digest(prior_raw),
         solids=len(parts),linked_placements=1,changed_parts=sorted(display[i] for i in touched),
         derived=dict(brunette_front=dict(sha256=digest(altered),triangles=receipt['derived']['brunette_front']['triangles'],renderables=len(parts)))))
    print(json.dumps(dict(before=oldstats,after=newstats,uv_flags=len(mat['collapsed_uv']),
                          shoulder=audit['baseline_screen_zones']['character_left_shoulder']['front_hit_counts'])))


if __name__=='__main__':main()
