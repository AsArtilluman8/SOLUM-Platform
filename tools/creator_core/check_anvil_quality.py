#!/usr/bin/env python3
"""Negative controls plus two real assets for the read-only quality tool."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from check_anvil_portrait_blockout import WORK
from review_anvil_quality import audit, sagittal, topology, view_region


def self_test():
    vertices=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]]
    faces=[[0,2,1],[0,1,3],[0,3,2],[1,2,3]]
    mesh=lambda f:dict(points=vertices,triangles=f)
    assert topology(mesh(faces))[0]['status']=='PASS'
    wrong=topology(mesh(faces+[faces[0]]))[0]
    assert wrong['duplicates']==1 and wrong['nonmanifold_edges']==3 and wrong['status']=='DEFECT'
    short=topology(mesh(faces[1:]))[0]
    assert short['open_edges']==3 and short['status']=='DEFECT'
    assert topology(mesh(faces+[[0,0,1]]))[0]['degenerate']==1
    assert topology(mesh([*faces[:3],faces[-1][::-1]]))[0]['bad_winding_edges']==3
    assert topology(mesh(faces+[[1,2,4]]))[0]['reason']=='INDEX_OUT_OF_RANGE'
    s=sagittal(np.array([[-1.,0.,0.]]),np.array([[1.,.15,0.]]),dict(normal=[1,0,0],origin=[0,0,0]))
    assert abs(s['mirror_distance_m']-.15)<1.e-12
    same=sagittal(np.array([[0.,-2.,0.]]),np.array([[0.,2.,0.]]),dict(normal=[0,2,0],origin=[0,0,0]))
    assert same['mirror_distance_m']==0.
    pts=np.array([[.24,.23,.0],[.55,.54,.1]]); shape=view_region(pts,lambda p:p[:2],np.array([100,100]),[20,21,55,55],3)
    assert shape['edges_beyond_annotation']==1 and np.allclose(shape['delta_edges_px'],[4.,2.,0.,-1.],atol=1.e-12)


def portrait_bindings():
    parts=json.loads((WORK/'portrait_brunette_04/brunette.recipe.json').read_text())['parts']
    parts.update(json.loads((WORK/'portrait_brunette_face_06/receipt.json').read_text())['face_parts'])
    c=json.loads((WORK/'portrait_brunette_secondary_11/receipt.json').read_text())['derived']['brunette_front']['camera']
    camera=dict(c,yaw=math.degrees(c['yaw']),elevation=math.degrees(c['elevation']),aspect=1.,fov_y=40.)
    def region(name, keys, corners, uncertainty):
        return dict(id=name,entities=[parts[k] for k in keys],reference_bbox_px=corners,uncertainty_px=uncertainty)
    return dict(character=True,display=parts,camera=camera,extent_px=[736,736],
                reference_note='Pins v1 manually traced exterior proxies; face extrema include occluded native vertices.',
                sagittal_plane=dict(origin=[.0054,1.6364,0],normal=[1,0,0]),
                mirror_pairs=[dict(id='eye_centers',left=parts['eye.l.sclera'],right=parts['eye.r.sclera']),
                              dict(id='upper_lids',left=parts['eye.l.upper_lid'],right=parts['eye.r.upper_lid'])],
                surface_marks=[dict(id='cheek_ink',host_entity=parts['head.surface'],forbidden_solid_id=parts['face.cheek_symbol'])],
                view_regions=[region('l_eye_aperture',['eye.l.sclera'],[285,269,346,308],5),
                              region('r_eye_aperture',['eye.r.sclera'],[418,262,482,307],5),
                              region('lip_mass',['mouth.upper_lip','mouth.lower_lip'],[349,379,414,418],5),
                              region('bridge_tape',['face.nose_tape'],[332,300,426,341],4),
                              region('cup_lid',['drink.lid'],[257,379,383,516],8),
                              region('hand_exposed',['hand.grip.palm','hand.grip.index','hand.grip.middle',
                                  'hand.grip.ring','hand.grip.little'],[148,384,286,489],12)],
                spines=[dict(id=d,entity=parts['hand.grip.'+d]) for d in ('index','middle','ring','little','thumb')])


def asset(case,source,view,spec):
    folder=WORK/case; raw=(folder/source).read_bytes(); receipt=json.loads((folder/'receipt.json').read_text())
    report=audit(json.loads(raw),raw,spec,{v:k for k,v in spec.get('display',{}).items()},
                 ((folder/(view+'.glb')).read_bytes(),receipt,view))
    # These assets legitimately contain directional/sliver findings and unknown art.
    assert report['object_count']>4 and not any(q['status']=='DEFECT' and q['code'] not in ('TEXTURED_UV_COLLAPSE','SURFACE_MARK_ROLE')
                                                  for q in report['findings'])
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,help='Optional new report, includes two actual native models')
    p.add_argument('--ink-comparison',action='store_true',help='Also validate fixed texture role and UV on candidate 13')
    a=p.parse_args(); self_test()
    if not a.output: print('ANVIL_QUALITY_NEGATIVE_CONTROLS_PASS'); return
    if a.output.exists(): p.error('Evidence file already exists')
    spec=portrait_bindings()
    portrait=asset('portrait_brunette_secondary_11','brunette.anvil.scene.json','brunette_front',spec)
    coupe=asset('pins_coupe_05','coupe.anvil.scene.json','coupe_wheel',{})
    assert len([q for q in portrait['findings'] if q['code']=='REFERENCE_REGION' and q['status']=='OBSERVED'])==6
    assert len([q for q in portrait['findings'] if q['code']=='SPINE_LENGTHS' and q['status']=='OBSERVED'])==5
    assert any(q['status']=='UNASSESSED' and q['code']=='RIG_AND_IK' for q in portrait['findings'])
    assert any(q['code']=='SURFACE_MARK_ROLE' and q['status']=='DEFECT' for q in portrait['findings'])
    derived={}
    if a.ink_comparison:
        fixed=asset('portrait_brunette_ink_13','brunette.anvil.scene.json','brunette_front',spec)
        assert not any(q['status']=='DEFECT' for q in fixed['findings'])
        assert any(q['code']=='SURFACE_MARK_ROLE' and q['status']=='WITHIN_AUTHORED_RANGE' for q in fixed['findings'])
        assert len([q for q in portrait['findings'] if q['code']=='TEXTURED_UV_COLLAPSE'])==2
        derived['fixed_portrait']=fixed
    with a.output.open('x') as f:
        json.dump(dict(portrait_bindings=spec,portrait=portrait,coupe=coupe,**derived),f,indent=2,allow_nan=False); f.write('\n')
    print(json.dumps(dict(portrait=portrait['summary'],coupe=coupe['summary'],controls='PASS')))


if __name__=='__main__': main()
