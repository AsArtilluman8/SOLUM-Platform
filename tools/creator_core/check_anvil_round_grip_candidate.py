#!/usr/bin/env python3
"""Search, then validate one editable portrait hand candidate against cooked geometry."""

import argparse
from copy import deepcopy
import hashlib
import json
import re

import numpy as np

from anvil_grasp_round import RoundEnvelope, RoundHandSearch, normalized
from check_anvil_architecture import call, need
from check_anvil_brunette import GRIP, author, xyz
from check_anvil_grip_contact import CASE, CUP, FINGERS
from review_anvil_grasp import review


def stations(prism):
    finish=prism['finish']
    if finish['mode']!='spine' or prism['depth']!=1. or prism['yawDegrees']!=0.:
        raise ValueError('ANVIL_GRASP_EXPECTED_UNSCALED_SPINE')
    return np.array(finish['knots'])


def reframe(prism,world,guide):
    candidate=deepcopy(prism)
    old=stations(candidate)
    old[:,:3]=world-world[0]
    candidate['origin']=world[0].tolist()
    candidate['finish']['knots']=old.tolist()
    candidate['finish']['guide']=guide.tolist()
    return {'op':'replace','prism':candidate}


def origin_and_axis(arm):
    c=stations(arm)[:,:3]+arm['origin']
    return c[-1],normalized(c[-1]-c[-2])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',required=True)
    p.add_argument('--rank',type=int,default=0,choices=range(12))
    args=p.parse_args()
    if not re.fullmatch(r'[a-z0-9_]{1,20}',args.run):
        p.error('Expected simple run name')
    o=CASE/'quality_phase1_calibrated'/('round_grip_'+args.run)
    o.mkdir()
    raw=(CASE/'brunette.anvil.scene.json').read_bytes()
    doc=json.loads(raw)
    recipe=json.loads((CASE/'brunette.recipe.json').read_text())
    parts=recipe['parts']; by_id={e['id']:e for e in doc['entities']}
    tracked=json.loads((CASE/'quality_phase1_calibrated/grasp_reuse_review_01.json').read_text())
    if tracked['INPUT_STATE']['document_sha256']!=hashlib.sha256(raw).hexdigest():
        raise ValueError('ANVIL_GRASP_PRIOR_REVIEW_STALE')
    pose=author(detail=True,continuity=True).grip_pose
    forward=normalized(np.array(pose.axis))
    across=normalized(np.array(pose.across)-forward*np.dot(pose.across,forward))
    normal=np.cross(across,forward)
    basis=np.stack((across,forward,normal),axis=-1)
    wrist=np.array(pose.wrist)
    get=lambda name:by_id[parts[name]]
    digit_names=(*FINGERS,'thumb')
    fingers={n:get('hand.grip.'+n) for n in digit_names}
    palm=get('hand.grip.palm')
    roots=np.array([(np.array(fingers[n]['origin'])-wrist)@basis for n in digit_names])
    lengths=np.array([[f*l for f in (.34,.28,.22,.16)] for l in pose.finger_length]+
                     [tracked['spine']['thumb']['joint_span_m']])
    widths=.1*np.array([stations(fingers[n])[:,3:5].max(axis=1) for n in digit_names])
    palm_points=(stations(palm)[:,:3]+palm['origin']-wrist)@basis
    geos={x['id']:x for x in need(call('anvil.inspect',document=doc,dry_run=False))['geometry']['objects']}
    envelope=[RoundEnvelope(np.array(geos[parts[n]]['points']).reshape(-1,len(get(n)['ring']),3)) for n in CUP]
    anchors=np.array([xyz(x,y,0.)[:2] for _,x,y,_ in GRIP])
    wanted=[True,True,True,False,True]
    arm_center,arm_axis=origin_and_axis(get('garment.outer_sleeve'))
    numerical=RoundHandSearch(wrist,basis,roots,lengths,widths,palm_points,stations(palm)[:,3]*.1,
                             anchors,wanted,envelope,arm_center,arm_axis)
    states,merit,est=numerical.solve()
    paths,palms,wrists,frames=numerical.path(states)
    k=args.rank
    bend=np.diff(states[k,6:].reshape(5,3)[:,0,None]+states[k,6:].reshape(5,3)[:,1,None]*[0,.16,.48,1.],axis=1)
    assert np.all(bend <= np.array([30.,55.,65.])) and np.all(bend>=0.)
    assert np.max(np.abs(np.linalg.norm(np.diff(paths[k],axis=1),axis=-1)-lengths))<1.e-10
    changes=[reframe(palm,palms[k],frames[k,:,2])]
    for i,n in enumerate(digit_names):
        d=paths[k,i]
        changes.append(reframe(fingers[n],d,frames[k,:,2]))
        if i>=4:
            continue
        axis=normalized(d[-1]-d[-2]); up=frames[k,:,2]
        up=normalized(up-axis*np.dot(axis,up))
        width=widths[i,1]
        nail=np.array([d[-2]+(d[-1]-d[-2])*t+up*(width*lift)
                       for t,lift in ((.04,.70),(.44,.67),(.81,.47))])
        changes.append(reframe(get('hand.grip.nail.'+n),nail,up))
    cuff_gap=palms[k,0]-arm_center
    diagnostic=dict(wrist=wrists[k].tolist(),wrist_shift_m=states[k,:3].tolist(),
                    rotation_deg=states[k,3:6].tolist(),max_link_bend_deg=bend.max(axis=0).tolist(),
                    palm_start_to_cuff_axis_m=float(np.linalg.norm(cuff_gap-arm_axis*np.dot(cuff_gap,arm_axis))),
                    palm_start_to_cuff_plane_m=float(np.dot(cuff_gap,arm_axis)),
                    proxy={a:b[k].tolist() for a,b in est.items()}, merit=float(merit[k]))
    payload=dict(OWNER='ANVIL_ROUND_GRASP_PORTRAIT',EXPECTED='NATIVE_PREVIEW_CANDIDATE',
                 INPUT_STATE={'document_revision':doc['revision'],'rank':k,'sha256':hashlib.sha256(raw).hexdigest()},
                 ACTUAL='NUMERICAL_CANDIDATE',REASON_CODE='ROUND_PROXY_NOT_AUTHORITATIVE',
                 ACTION_TAKEN='KEEP_ORIGINAL_DOCUMENT',proposal=diagnostic)
    (o/'proposal.json').write_text(json.dumps(payload,indent=2)+'\n')
    native=call('anvil.apply',document=doc,expected_revision=doc['revision'],operations=changes,dry_run=False)
    if not native['ok']:
        (o/'native_rejection.json').write_text(json.dumps(native,indent=2)+'\n')
        print(json.dumps({'proposal':diagnostic,'native_errors':native['errors']}))
        return
    candidate=need(native)['document']
    bindings=dict(digits=[{'id':n,'entity':parts['hand.grip.'+n],'lengths_m':lengths[i].tolist(),
                           'role':'opposition' if n=='thumb' else 'support' if wanted[i] else 'optional'}
                          for i,n in enumerate(digit_names)],objects=[dict(id=n,entity=parts[n]) for n in CUP])
    receipt=review(candidate,bindings)
    receipt['INPUT_STATE'].update(original_sha256=hashlib.sha256(raw).hexdigest(),candidate_revision=candidate['revision'])
    (o/'native_review.json').write_text(json.dumps(receipt,indent=2)+'\n')
    (o/'candidate.anvil.scene.json').write_text(json.dumps(candidate,indent=2)+'\n')
    print(json.dumps({'proposal':diagnostic,'native_summary':receipt['summary']}))


if __name__=='__main__':
    main()
