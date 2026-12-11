#!/usr/bin/env python3
"""Reusable read-only grasp preflight for Anvil documents; never edits a model."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from check_anvil_architecture import MCP, need
from check_anvil_grip_contact import compare, distal_footprint


def mcp_round(requests):
    """One stdio invocation per dependency round, using the existing MCP owners."""
    rows=[dict(jsonrpc='2.0',id=i,method='tools/call',
               params=dict(name=name,arguments=dict(args,dry_run=False)))
          for i,(name,args) in enumerate(requests)]
    p=subprocess.run([sys.executable,str(MCP),'serve-stdio'],
                     input=''.join(json.dumps(row)+'\n' for row in rows),
                     capture_output=True,text=True,check=True,timeout=120)
    replies=[json.loads(line) for line in p.stdout.splitlines()]
    if [r.get('id') for r in replies]!=list(range(len(rows))) or any('error' in r for r in replies):
        raise ValueError('ANVIL_GRASP_MCP_ROUND_INCOMPLETE')
    return [need(json.loads(r['result']['content'][0]['text'])) for r in replies]


def contract(spec):
    if not isinstance(spec,dict) or not all(isinstance(spec.get(k),list) for k in ('digits','objects')):
        raise ValueError('ANVIL_GRASP_REVIEW_SCOPE')
    axes=spec.get('axes',['z','x'])
    digits=spec['digits']; objects=spec['objects']
    if (not isinstance(axes,list) or not 2<=len(axes)<=3 or any(a not in ('x','y','z') for a in axes)
            or len(set(axes))!=len(axes) or not 1<=len(digits)<=5 or not 1<=len(objects)<=3):
        raise ValueError('ANVIL_GRASP_REVIEW_SCOPE')
    ids=set(); nodes=set()
    for value in (*digits,*objects):
        if (not isinstance(value,dict) or not isinstance(value.get('id'),str) or not 1<=len(value['id'])<=48
                or not isinstance(value.get('entity'),str) or len(value['entity'])!=43
                or value['id'] in ids or value['entity'] in nodes):
            raise ValueError('ANVIL_GRASP_REVIEW_BINDING')
        ids.add(value['id']); nodes.add(value['entity'])
    for digit in digits:
        if digit.get('role') not in ('support','opposition','optional'):
            raise ValueError('ANVIL_GRASP_REVIEW_DIGIT_ROLE')
        lengths=digit.get('lengths_m')
        if lengths is not None and (not isinstance(lengths,list) or not 1<=len(lengths)<=8 or
                not all(type(x) in (int,float) and .001<=x<=.25 for x in lengths)):
            raise ValueError('ANVIL_GRASP_REVIEW_NOMINAL_LENGTHS')
    return axes,digits,objects


def diagnose(digit, measured, checks):
    rows=[r for models in checks.values() for batch in models.values() for r in batch]
    valid=[r for r in rows if r['status']!='NO_MATCHED_CLOSED_SPANS']
    wrong=sum(r['status']=='OVERLAP' for r in rows)
    axes_with_valid=sum(any(r['status']!='NO_MATCHED_CLOSED_SPANS'
                            for batch in models.values() for r in batch) for models in checks.values())
    reasons=[]
    lengths=digit.get('lengths_m')
    error=None
    if lengths is None:
        reasons.append('NOMINAL_LENGTHS_NOT_DECLARED')
    elif len(lengths)!=len(measured['joint_span_m']):
        reasons.append('LINK_COUNT_MISMATCH')
    else:
        error=max(abs(a-b) for a,b in zip(lengths,measured['joint_span_m'],strict=True))
        if error>.001:
            reasons.append('LINK_LENGTH_DRIFT')
    if wrong:
        reasons.append('COOKED_SOLIDS_OVERLAP')
    if axes_with_valid<2:
        reasons.append('SECOND_AXIS_NOT_VERIFIED')
    near=sum(r['status']!='OVERLAP' and r['gap_m']<=.0015 for r in valid)
    if digit['role']!='optional' and not near:
        reasons.append('REQUIRED_PAD_CONTACT_NOT_DEMONSTRATED')
    return dict(role=digit['role'],max_link_error_m=error,overlap_samples=wrong,
                max_ray_overlap_m=max((r['overlap_m'] for r in valid),default=0.),
                measured_samples=len(valid),near_samples=near,axes_with_closed_spans=axes_with_valid,
                reasons=reasons)


def review(doc,spec):
    axes,digits,objects=contract(spec)
    targets=[{k:d[k] for k in ('id','entity')} for d in digits]
    spine,=mcp_round([('anvil.review.spine',dict(document=doc,targets=targets))])
    if spine['revision']!=doc['revision']:
        raise ValueError('ANVIL_GRASP_REVIEW_REVISION')
    requests=[]; groups=[]; reports={d['id']:{} for d in digits}
    for digit in digits:
        key=digit['id']; track=spine['measurements'][key]
        if track['entity']!=digit['entity']:
            raise ValueError('ANVIL_GRASP_REVIEW_SPINE_IDENTITY')
        for axis in axes:
            try:
                rays=distal_footprint(*track['ring_centerline_m'][-2:],axis=axis)
            except ValueError as exc:
                if str(exc)!='ANVIL_GRIP_PAD_PROJECTION_DEGENERATE':
                    raise
                reports[key][axis]={}
                continue
            groups.append((key,axis,rays,len(requests)))
            requests.extend(('anvil.measure',dict(document=doc,entity=b['entity'],queries=rays))
                            for b in (digit,*objects))
    measured=mcp_round(requests) if requests else []
    for key,axis,rays,start in groups:
        values=[v['measure']['queries'] for v in measured[start:start+1+len(objects)]]
        if len(values)!=1+len(objects) or any(len(v)!=len(rays) for v in values):
            raise ValueError('ANVIL_GRASP_REVIEW_RAY_COUNT')
        reports[key][axis]={b['id']:[dict(compare(i,j),ray=q)
                                    for i,j,q in zip(values[0],v,rays,strict=True)]
                            for b,v in zip(objects,values[1:],strict=True)}
    summary={d['id']:diagnose(d,spine['measurements'][d['id']],reports[d['id']]) for d in digits}
    return dict(OWNER='ANVIL_REUSABLE_GRASP_REVIEW',EXPECTED='COOKED_SPINES_AND_AXIS_SPANS',
                ACTUAL='SAMPLED_GEOMETRY_NOT_CONTACT_DYNAMICS',INPUT_STATE=dict(revision=doc['revision'],axes=axes),
                REASON_CODE='SAMPLED_REPORT_READY',ACTION_TAKEN='DO_NOT_WRITE_MODEL',
                coverage={'thumb_opposition':'UNVERIFIED' if any(d['role']=='opposition' for d in digits) else 'NOT_DECLARED',
                          'cuff_and_self_collision':'UNASSESSED','force_and_artistic_acceptance':'UNASSESSED'},
                summary=summary,spine=spine['measurements'],samples=reports)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--document',type=Path,required=True)
    p.add_argument('--bindings',type=Path,required=True,help='Digit roles and editable part IDs, not image landmarks')
    p.add_argument('--output',type=Path,required=True,help='Fresh diagnostics receipt')
    args=p.parse_args()
    if args.output.exists():
        p.error('Use a fresh --output path')
    data=args.document.read_bytes(); binding=args.bindings.read_bytes()
    out=review(json.loads(data),json.loads(binding))
    out['INPUT_STATE'].update(document_sha256=hashlib.sha256(data).hexdigest(),
                              binding_sha256=hashlib.sha256(binding).hexdigest())
    with args.output.open('x') as f:
        json.dump(out,f,indent=2)
        f.write('\n')
    print(json.dumps(out['summary']))


if __name__=='__main__':
    main()
