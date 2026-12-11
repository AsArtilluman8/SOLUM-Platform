#!/usr/bin/env python3
"""Exercise the rigid, no-write palm proposal on native measured cup surface targets."""

import argparse
import hashlib
import json
import math
import re
import sys

from check_anvil_architecture import ROOT, call, need
from check_anvil_grip_contact import CASE, CUP, FINGERS, measure
from check_anvil_brunette import author

sys.path.insert(0,str(ROOT/'tools/mcp_server'))
from anvil_grip import add, cross, dot, mul, palm_rotation, sub, unit


def front_surface(candidates, rays):
    """Prefer the outer shell and require a coherent five-point footprint."""
    step=rays[1]['at'][0]-rays[0]['at'][0]
    available=[]
    for name,row in candidates.items():
        if len(row)!=5 or any(hit['status']!='MEASURED' or not hit['spans'] for hit in row):
            continue
        z,xp,xm,yp,ym=(hit['spans'][-1][1] for hit in row)
        # Do not infer a surface normal across discontinuities or replace missing measurements.
        if max(abs(b-z) for b in (xp,xm,yp,ym))>4.*step:
            continue
        normal=unit((-(xp-xm)/(2.*step),-(yp-ym)/(2.*step),1.))
        available.append((z,name,normal))
    if not available:
        raise ValueError('ANVIL_GRIP_CUP_SURFACE_UNAVAILABLE')
    z,name,normal=max(available)
    return name,(*rays[0]['at'],z),normal


def request(chains,forward,normal,shift,pivot,rotation,tolerance=.002):
    return need(call('anvil.solve.grip',chains=chains,forward=list(forward),normal=list(normal),
                     max_wrist_shift_m=list(shift),wrist_pivot=list(pivot),max_wrist_rotation_deg=list(rotation),
                     tolerance_m=tolerance,dry_run=False))


def validate(result,chains):
    for c in chains:
        assert result['proposed'][c['id']]['max_segment_error_m']<1.e-10
    assert result['applied'] is False and 1<=result['pose_evaluations']<=481
    for i,a in enumerate(chains):
        for b in chains[:i]:
            p,q=[result['proposed'][v['id']]['points'][0] for v in (a,b)]
            assert math.isclose(math.dist(p,q),math.dist(a['root'],b['root']),abs_tol=1.e-10)


def synthetic():
    # A common rotation crosses the spread limit of the straight fingers.
    rotate=palm_rotation((0.,1.,0.),(0.,0.,1.),(0.,0.,40.))
    roots=[(-.02,0.,0.),(.02,0.,0.)]
    chains=[dict(id=str(i),root=list(r),lengths=[.034,.028,.022,.016],target=list(rotate(add(r,(0.,.1,0.)))))
            for i,r in enumerate(roots)]
    fit=request(chains,(0,1,0),(0,0,1),(0,0,0),(0,0,0),(0,0,40),.001)
    validate(fit,chains)
    assert max(o['endpoint_residual_m'] for o in fit['fixed_orientation'].values())>.01,fit
    assert fit['reason']=='PROPOSAL_WITHIN_ENDPOINT_TOLERANCE',fit
    args=dict(chains=chains,forward=[0,1,0],normal=[0,0,1],max_wrist_shift_m=[0,0,0],
              tolerance_m=.001,dry_run=False)
    fixed=need(call('anvil.solve.grip',**args))
    assert 'wrist_rotation_deg' not in fixed and fixed['reason']=='WRIST_SEARCH_RESIDUAL_REMAINS'
    unpaired=call('anvil.solve.grip',**args,max_wrist_rotation_deg=[0,0,40])
    assert not unpaired['ok'] and unpaired['errors']==['ANVIL_GRIP_PALM_SEARCH_BOUNDS']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic-only',action='store_true')
    parser.add_argument('--out',default='grip_rigid_palm_proposal_01.json',help='Fresh JSON artifact basename')
    args=parser.parse_args()
    if not re.fullmatch(r'grip_rigid_palm_proposal_[a-z0-9_]+\.json',args.out):
        parser.error('Invalid proposal artifact name')
    synthetic()
    if args.synthetic_only:
        print('ANVIL_RIGID_PALM_SYNTHETIC_AND_MCP_COMPATIBILITY_PASS')
        return
    data=(CASE/'brunette.anvil.scene.json').read_bytes()
    doc=json.loads(data)
    recipe=json.loads((CASE/'brunette.recipe.json').read_text())
    spines=json.loads((CASE/'quality_phase1_calibrated/hand_curves.json').read_text())
    if spines['revision']!=doc['revision']:
        raise ValueError('ANVIL_GRIP_SPINE_STALE')
    pose=author(detail=True,continuity=True).grip_pose
    forward=unit(pose.axis)
    across=unit(sub(pose.across,mul(forward,dot(pose.across,forward))))
    normal=cross(across,forward)
    chains=[]; targets={}
    for i,name in enumerate(FINGERS):
        track=spines['measurements'][name]
        assert track['entity']==recipe['parts']['hand.grip.'+name]
        prev,end=track['ring_centerline_m'][-2:]
        length=pose.finger_length[i]; width=pose.palm_half_width*(.255-i*.017)
        pad=add(prev,mul(sub(end,prev),.55))
        step=.0015
        rays=[dict(op='ray',axis='z',at=[pad[0]+x*step,pad[1]+y*step])
              for x,y in ((0,0),(1,0),(-1,0),(0,1),(0,-1))]
        surfaces={n:measure(doc,recipe['parts'][n],rays) for n in CUP}
        surface,point,n=front_surface(surfaces,rays)
        # Outward offset is a modelling assumption for the pad, not a photo depth sample.
        # The solver still targets the endpoint and final mesh contact must be checked separately.
        radius=width*(.77*(1.-.55)+.47*.55)
        center=add(point,mul(n,radius+.0007))
        target=add(center,mul(unit(sub(end,prev)),.45*.16*length))
        targets[name]=dict(surface=surface,point_m=point,normal=n,assumed_pad_radius_m=radius,
                           pad_center_m=center,endpoint_target_m=target)
        chains.append(dict(id=name,root=track['ring_centerline_m'][0],target=list(target),
                           lengths=[f*length for f in (.34,.28,.22,.16)]))
    # Meters bounded by the existing cuff: modest shift, tilt and spread about the same wrist.
    fit=request(chains,forward,normal,(.012,.012,.018),pose.wrist,(30.,25.,25.))
    validate(fit,chains)
    summary={key:{n:round(1000*p['endpoint_residual_m'],3) for n,p in fit[key].items()}
             for key in ('fixed_orientation','proposed')}
    output=CASE/'quality_phase1_calibrated'/args.out
    with output.open('x') as stream:
        json.dump(dict(OWNER='ANVIL_RIGID_PALM_REVIEW', REASON_CODE=fit['reason'],
                       INPUT_STATE={'scene_sha256':hashlib.sha256(data).hexdigest(),'revision':doc['revision']},
                       EXPECTED='MEASURABLE_NO_STRETCH_POSE_PROPOSAL',ACTUAL='ENDPOINT_RESIDUALS_ONLY',
                       ACTION_TAKEN='KEEP_SOURCE_CHECK_THUMB_CUFF_AND_NATIVE_CONTACT_BEFORE_APPLY',
                       residual_mm=summary,targets=targets,fit=fit,synthetic_rigid_fixture='PASS'),stream,indent=2)
        stream.write('\n')
    print(json.dumps(dict(residual_mm=summary,reason=fit['reason'],pose_evaluations=fit['pose_evaluations'])))


if __name__=='__main__':
    main()
