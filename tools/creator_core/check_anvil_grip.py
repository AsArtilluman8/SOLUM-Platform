#!/usr/bin/env python3
"""Replay exact chain cases and the measured portrait grip through MCP."""
import json
import math
import sys

from anvil_portrait import Portrait
from check_anvil_architecture import ROOT,Design,call,need,save
from check_anvil_brunette import GRIP,OUT,author,xyz

sys.path.insert(0,str(ROOT/'tools/mcp_server'))
from anvil_grip import dot,mul,sub,unit


def request(chains,frame=([0,1,0],[0,0,1]),max_shift=(0,0,0),tolerance=.001):
    return need(call('anvil.solve.grip',chains=chains,forward=frame[0],normal=frame[1],
                     max_wrist_shift_m=max_shift,tolerance_m=tolerance,dry_run=False))


def invariants(answer):
    for cohort in ('before','proposed'):
        for r in answer[cohort].values():
            assert r['max_segment_error_m']<1.e-10,r
            assert abs(r['spread_deg'])<=28.+1.e-9,r
            assert -28.-1.e-9<=r['base_flex_deg']<=65.+1.e-9,r
            assert all(0<=a<=b+1.e-9 for a,b in zip(r['turn_deg'],(30.,55.,65.),strict=True)),r
    assert answer['applied'] is False


def main():
    straight=dict(id='chain',root=[0,0,0],lengths=[.034,.028,.022,.016])
    a=request([dict(straight,target=[0,.10,0])]);invariants(a)
    assert a['reason']=='PROPOSAL_WITHIN_ENDPOINT_TOLERANCE'
    b=request([dict(straight,target=[0,.15,0])]);invariants(b)
    assert b['proposed']['chain']['reason']=='BEYOND_FULL_EXTENSION'
    assert abs(b['proposed']['chain']['endpoint_residual_m']-.05)<1.e-9
    c=request([dict(straight,target=[0,.115,0])],max_shift=(0,.020,0));invariants(c)
    assert c['reason']=='PROPOSAL_WITHIN_ENDPOINT_TOLERANCE' and .014<=c['wrist_shift_m'][1]<=.016
    rejected=call('anvil.solve.grip',chains=[dict(straight,target=[0,.10,0])],forward=[0,1,0],normal=[0,1,0],
                  max_wrist_shift_m=[0,0,0],tolerance_m=.001,dry_run=False)
    assert rejected['errors']==['ANVIL_GRIP_DEGENERATE_FRAME'],rejected
    # Pass a closed, reachable solution through the native edit and inspect
    # owners; compare real cooked sections, not only the Python controls.
    src=need(call('anvil.create',document_id='scene:22a00000-25a0-4a00-a110-220000000001',dry_run=False))['document']
    probe=Portrait(Design()); probe.strand('reachable_probe',c['proposed']['chain']['points'],
                    .006,.006,(.4,.3,.2,0.,.6),steps=3)
    actual=need(call('anvil.apply',document=src,expected_revision=src['revision'],
                     operations=probe.d.edits,dry_run=False))['document']
    baked=need(call('anvil.review.spine',document=actual,targets=[dict(id='probe',entity=probe.tags['reachable_probe'])],
                    dry_run=False))['measurements']['probe']['joint_span_m']
    assert max(abs(a-b) for a,b in zip(baked,straight['lengths'],strict=True))<1.e-10,baked
    p=OUT.with_name('portrait_brunette_04');recipe=json.loads((p/'brunette.recipe.json').read_bytes())
    d=json.loads((p/'brunette.anvil.scene.json').read_bytes())
    depths=json.loads((p/'surface_fit.json').read_bytes())['grip_surface']
    entities={x['id']:x for x in d['entities']};pose=author(detail=True,continuity=True).grip_pose
    unedited=Portrait(Design())
    try:
        unedited.hand('unsafe',pose,(.4,.3,.2,0.,.6),pins={n:xyz(x,y,z) for n,x,y,z in GRIP})
    except ValueError as exc:
        assert str(exc)=='PORTRAIT_HAND_UNCONSTRAINED_PINS_REJECTED' and not unedited.d.edits
    else:
        raise AssertionError('Default authoring must not silently stretch the fingers')
    y=unit(pose.axis);x=unit(sub(pose.across,mul(y,dot(pose.across,y))))
    z=(x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
    targets=[dict(id=n,root=entities[recipe['parts']['hand.grip.'+n]]['origin'],
                  lengths=[r*l for r in (.34,.28,.22,.16)],target=xyz(x,y,depths[n][0]+.0015))
             for (n,x,y,_),l in zip(GRIP,pose.finger_length,strict=True)]
    g=request(targets,(y,z),(.029,.041,.034));invariants(g)
    assert g['reason']=='WRIST_SEARCH_RESIDUAL_REMAINS'
    g['source_document_revision']=d['revision'];g['cooked_surface_targets']=depths
    g['action']='KEEP_OLD_DRAFT_AND_REDESIGN_GRIP_TARGETS_OR_PALM_FRAME'
    g['search_extent_m']=[.029,.041,.034]
    g['tests']=['EXACT_STRAIGHT','BEYOND_FULL_EXTENSION','SHARED_TRANSLATION_RECOVERS_REACH',
                'DEGENERATE_FRAME_REJECTED','NATIVE_COOKED_LINK_LENGTHS_PRESERVED','DEFAULT_NO_PIN_STRETCH']
    o=p/'quality_phase1_calibrated';o.mkdir(exist_ok=True);save(o/'grip_constraint.json',g)
    print(json.dumps(dict(tests=g['tests'],reason=g['reason'],shift=g['wrist_shift_m'],
                          residual_m={k:r['endpoint_residual_m'] for k,r in g['proposed'].items()})))


if __name__=='__main__':
    main()
