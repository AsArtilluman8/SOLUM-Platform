#!/usr/bin/env python3
"""Cold check of actual cooked fingertip / cup solids, independent of nail pixels."""

import argparse
import hashlib
import json
import math

from check_anvil_architecture import ROOT, call, need

CASE = ROOT / '_work/anvil_3d_20261121/portrait_brunette_04'
FINGERS = ('index', 'middle', 'ring', 'little')
CUP = ('drink.cup_body', 'drink.lid')
EPSILON = 0.0005


def interval_relation(a, b):
    """Returns penetration length and gap along the ray, not Euclidean distance."""
    # Native anvil.measure includes an optional third value: interval thickness.
    overlap = max(min(a1, b1) - max(a0, b0) for a0, a1, *_ in a for b0, b1, *_ in b)
    return (max(0., overlap), max(0., -overlap))


def distal_footprint(a, b, axis='z'):
    """Nine rays around the authored distal segment; no hidden-photo measurements."""
    i,j={'x':(1,2),'y':(2,0),'z':(0,1)}[axis]
    dx, dy = b[i] - a[i], b[j] - a[j]
    length = math.hypot(dx, dy)
    if length < 1.e-6:
        raise ValueError('ANVIL_GRIP_PAD_PROJECTION_DEGENERATE')
    nx, ny = -dy/length, dx/length
    return [dict(op='ray', axis=axis, at=[a[i]+t*dx+w*nx, a[j]+t*dy+w*ny])
            for t in (.25, .55, .8) for w in (0., -.0015, .0015)]


def measure(doc, entity, rays):
    result = need(call('anvil.measure', document=doc, entity=entity, queries=rays, dry_run=False))
    hits = result['measure']['queries']
    if len(hits) != len(rays):
        raise ValueError('ANVIL_GRIP_PAD_RAY_COUNT_MISMATCH')
    return hits


def compare(finger, cup):
    if finger['status'] != 'MEASURED' or cup['status'] != 'MEASURED':
        return {'status': 'NO_MATCHED_CLOSED_SPANS', 'finger': finger['status'], 'cup': cup['status']}
    depth, gap = interval_relation(finger['spans'], cup['spans'])
    return dict(status='OVERLAP' if depth > EPSILON else 'SEPARATE' if gap > EPSILON else 'NEAR_BOUNDARY',
                overlap_m=depth, gap_m=gap, finger_spans_m=finger['spans'], cup_spans_m=cup['spans'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--axis',choices=('x','y','z'),default='z')
    args=parser.parse_args()
    assert interval_relation([(0., 3.)], [(1., 2.)]) == (1., 0.)
    assert interval_relation([(0., 1.), (5., 6.)], [(2., 4.)]) == (0., 1.)
    assert interval_relation([(0., 1.)], [(1., 2.)]) == (0., 0.)
    assert interval_relation([(0., 3., 3.)], [(1., 2., 1.)]) == (1., 0.)
    source = (CASE / 'brunette.anvil.scene.json').read_bytes()
    doc = json.loads(source)
    parts = json.loads((CASE / 'brunette.recipe.json').read_text())['parts']
    spine = json.loads((CASE / 'quality_phase1_calibrated/hand_curves.json').read_text())
    if spine['revision'] != doc['revision']:
        raise ValueError('ANVIL_GRIP_SPINE_STALE')
    result = {}
    for finger in FINGERS:
        entity = parts['hand.grip.' + finger]
        entry = spine['measurements'][finger]
        if entry['entity'] != entity:
            raise ValueError('ANVIL_GRIP_SPINE_ENTITY_MISMATCH')
        rays = distal_footprint(*entry['ring_centerline_m'][-2:],axis=args.axis)
        shape = measure(doc, entity, rays)
        result[finger] = {'rays': rays, 'cup_surfaces': {}}
        for surface in CUP:
            target = measure(doc, parts[surface], rays)
            comparisons = [compare(a, b) for a, b in zip(shape, target, strict=True)]
            result[finger]['cup_surfaces'][surface] = comparisons
    summary = {f: {'confirmed_overlap_samples': sum(r['status'] == 'OVERLAP' for r in group),
                   'max_overlap_m': max((r.get('overlap_m', 0.) for r in group), default=0.),
                   'unmatched_samples': sum(r['status'] == 'NO_MATCHED_CLOSED_SPANS' for r in group)}
               for f, info in result.items() for group in [[r for s in info['cup_surfaces'].values() for r in s]]}
    receipt = dict(OWNER='ANVIL_CUP_PAD_MEASUREMENT', EXPECTED='HASH_BOUND_NATIVE_SPAN_COMPARISON',
                   ACTUAL='NATIVE_SPANS_SAMPLED_NOT_CONTACT_VALIDATED', REASON_CODE='PAD_FOOTPRINT_SAMPLED',
                   INPUT_STATE={'revision': doc['revision'], 'sha256': hashlib.sha256(source).hexdigest(),
                                'axis': 'world_'+args.axis, 'sample_count_per_finger': 9},
                   ACTION_TAKEN='KEEP_DOCUMENT_USE_REAL_SURFACE_SPANS_FOR_PALM_SOLVER',
                   uncertainty=['No inferred hidden photo landmarks', 'Projection coverage is sparse',
                                'A ray gap is not Euclidean clearance or contact dynamics'],
                   summary=summary, fingers=result)
    name='grip_pad_spans_01.json' if args.axis=='z' else f'grip_pad_spans_{args.axis}_01.json'
    out = CASE / 'quality_phase1_calibrated' / name
    with out.open('x') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
