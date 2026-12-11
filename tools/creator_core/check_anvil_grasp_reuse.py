#!/usr/bin/env python3
"""Test the same reusable sampler on two kinds of prop and on the current portrait."""

import argparse
import hashlib
import json
import math

from check_anvil_architecture import Design, call, need
from check_anvil_grip_contact import CASE, CUP, FINGERS
from check_anvil_brunette import author
from anvil_portrait import Portrait, ellipse
from review_anvil_grasp import review


def controls():
    design=Design(); build=Portrait(design)
    def make_digit(n,p):
        build.strand(n,p,.009,.009,(.6,.3,.2,0.,.6),steps=3)
    points=[(-.035,.015,.030),(-.018,.030,.034),(-.006,.047,.038),(.009,.062,.042)]
    make_digit('intrusion',points)
    make_digit('separated',[(x+.40,y,z) for x,y,z in points])
    pose=[math.dist(a,b) for a,b in zip(points,points[1:])]
    box=design.profile(0,0,0,.09,[[-.095,-.095],[.095,-.095],[.095,.095],[-.095,.095]])
    circle=design.profile(0,0,0,.09,ellipse(.085,.085,24))
    start=need(call('anvil.create',document_id='scene:22a00000-25a0-4a00-a110-220000000009',dry_run=False))['document']
    doc=need(call('anvil.apply',document=start,expected_revision=start['revision'],operations=design.edits,dry_run=False))['document']
    for name,subject in (('box',box),('cylinder',circle)):
        spec=dict(digits=[dict(id='intrusion',entity=build.tags['intrusion'],role='support',lengths_m=pose),
                          dict(id='separated',entity=build.tags['separated'],role='opposition',
                               lengths_m=[pose[0]+.002,*pose[1:]])],
                  objects=[dict(id=name,entity=subject['id'])])
        result=review(doc,spec)['summary']
        assert result['intrusion']['overlap_samples']>0 and result['intrusion']['axes_with_closed_spans']==2,result
        assert not result['separated']['overlap_samples'],result
        assert 'REQUIRED_PAD_CONTACT_NOT_DEMONSTRATED' in result['separated']['reasons'],result
        assert 'LINK_LENGTH_DRIFT' in result['separated']['reasons'],result
    print('ANVIL_GRASP_REUSE_PASS BOX + CYLINDER')


def portrait():
    model=CASE/'brunette.anvil.scene.json'
    source=model.read_bytes()
    parts=json.loads((CASE/'brunette.recipe.json').read_text())['parts']
    pose=author(detail=True,continuity=True).grip_pose
    spec=dict(digits=[dict(id=n,entity=parts['hand.grip.'+n],role='support',
                           lengths_m=[r*l for r in (.34,.28,.22,.16)])
                      for n,l in zip(FINGERS,pose.finger_length,strict=True)]+
                      [dict(id='thumb',entity=parts['hand.grip.thumb'],role='opposition')],
              objects=[dict(id=n,entity=parts[n]) for n in CUP])
    results=review(json.loads(source),spec)
    results['INPUT_STATE']['document_sha256']=hashlib.sha256(source).hexdigest()
    assert all(results['summary'][n]['overlap_samples'] for n in FINGERS),results['summary']
    assert results['coverage']['thumb_opposition']=='UNVERIFIED'
    out=CASE/'quality_phase1_calibrated'
    for name,value in (('grasp_bindings_01.json',spec),('grasp_reuse_review_01.json',results)):
        with (out/name).open('x') as f:
            json.dump(value,f,indent=2)
            f.write('\n')
    print(json.dumps(results['summary']))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--portrait',action='store_true',help='Additionally save the portrait evidence')
    args=p.parse_args()
    controls()
    if args.portrait:
        portrait()


if __name__=='__main__':
    main()
