#!/usr/bin/env python3
"""Read-only, bounded quality evidence for native Anvil assets, not art scoring."""
import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import sys

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

from check_anvil_architecture import MCP, call, need
from review_anvil_character import digest, glb_chunks, material_audit

sys.path.insert(0,str(MCP.parent))
from anvil_review import projection


def read_bounded(path, limit):
    if not 0 < path.stat().st_size <= limit:
        raise ValueError('ANVIL_QUALITY_INPUT_SIZE')
    return path.read_bytes()


def row(code, status, **data):
    return dict(code=code,status=status,**data)


def topology(obj):
    v=np.asarray(obj['points'],dtype=float)
    raw=np.asarray(obj['triangles'])
    if (v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all() or raw.ndim!=2
            or raw.shape[1]<3 or not np.issubdtype(raw.dtype,np.integer) or not len(raw)):
        return [row('MESH_RECORD','DEFECT',reason='INVALID_POINT_OR_TRIANGLE_ARRAY')]
    t=raw[:,:3]; n=len(v)
    if np.any(t<0) or np.any(t>=n):
        return [row('MESH_INDICES','DEFECT',reason='INDEX_OUT_OF_RANGE')]
    tris=v[t]; double_area=np.linalg.norm(np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0]),axis=1)
    if not np.isfinite(double_area).all():
        return [row('MESH_AREA','UNASSESSED',reason='NUMERIC_OVERFLOW')]
    degenerate=int(np.count_nonzero(double_area==0))
    bins=defaultdict(list); faces=Counter(tuple(sorted(f)) for f in t.tolist())
    for a,b,c in t.tolist():
        for i,j in ((a,b),(b,c),(c,a)):
            bins[min(i,j),max(i,j)].append(1 if i<j else -1)
    counts=dict(degenerate=degenerate,duplicates=sum(n-1 for n in faces.values()),
                open_edges=sum(len(x)==1 for x in bins.values()),nonmanifold_edges=sum(len(x)>2 for x in bins.values()),
                bad_winding_edges=sum(len(x)==2 and x[0]==x[1] for x in bins.values()))
    results=[row('CLOSED_NATIVE_TOPOLOGY','DEFECT' if any(counts.values()) else 'PASS',**counts)]
    unused=n-len(set(t.flat))
    if unused: results.append(row('UNUSED_POINTS','OBSERVED',count=unused))
    extent=np.ptp(v,axis=0); small=double_area<max(float(np.linalg.norm(extent)**2)*1.e-9,1.e-18)
    results.append(row('SLIVER_AREA','OBSERVED' if small.any() else 'PASS',
                       small_faces=int(np.count_nonzero(small)),extent_m=extent.tolist(),
                       note='Scale-relative candidate; not an automatic defect.'))
    return results


def entities(index,ids):
    return [np.asarray(index[i]['points'],dtype=float) for i in ids]


def sagittal(box_l,box_r,plane):
    # The current declared local sagittal plane, never inferred from a beauty render.
    normal=np.asarray(plane['normal'],dtype=float); origin=np.asarray(plane['origin'],dtype=float)
    if normal.shape!=(3,) or origin.shape!=(3,) or not np.isfinite([normal,origin]).all() or np.linalg.norm(normal)<1.e-9:
        raise ValueError('ANVIL_QUALITY_SAGITTAL_PLANE')
    normal/=np.linalg.norm(normal)
    center=lambda v:(v.min(0)+v.max(0))*.5
    a,b=(center(x) for x in (box_l,box_r)); al=float(np.dot(a-origin,normal)); br=float(np.dot(b-origin,normal))
    mirrored=a-2*al*normal; delta=b-mirrored
    return dict(left_signed_offset_m=al,right_signed_offset_m=br,mirror_delta_m=delta.tolist(),
                mirror_distance_m=float(np.linalg.norm(delta)),size_delta_m=(np.ptp(box_r,0)-np.ptp(box_l,0)).tolist(),
                note='AABB center proxy; optional declared tolerance only, no forced symmetry.')


def view_region(mesh,project,extent,reference,uncertainty):
    if (len(reference)!=4 or not all(math.isfinite(x) for x in reference)
            or not (0<=reference[0]<reference[2]<=extent[0] and 0<=reference[1]<reference[3]<=extent[1])
            or not 0<=uncertainty<=40):
        raise ValueError('ANVIL_QUALITY_REFERENCE_RECT')
    screen=np.asarray([project(p) for p in mesh])*extent
    box=np.r_[screen.min(0),screen.max(0)]; ref=np.asarray(reference)
    diff=box-ref; size=box[2:]-box[:2]; want=ref[2:]-ref[:2]
    return dict(model_bbox_px=box.tolist(),reference_marked_bbox_px=reference,delta_edges_px=diff.tolist(),
                size_mismatch_px=(size-want).tolist(),aspect_delta=float(size[0]/max(1.e-8,size[1])-want[0]/want[1]),
                annotation_uncertainty_px=uncertainty,edges_beyond_annotation=sum(bool(abs(x)>uncertainty) for x in diff),
                scope='PROJECTED_GEOMETRY_BOUNDS_NOT_VISIBLE_PIXELS_OR_ANATOMY')


def optional(rows, code, operation):
    try:
        rows.append(operation())
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError) as exc:
        rows.append(row(code,'UNASSESSED',reason=type(exc).__name__,detail=str(exc)[:160]))


def role_checks(doc,index,spec):
    plane=spec.get('sagittal_plane'); rows=[]
    pairs=spec.get('mirror_pairs',[]); bounds=spec.get('view_regions',[]); links=spec.get('spines',[])
    if not all(isinstance(x,list) and len(x)<=24 for x in (pairs,bounds,links)) or len(links)>12:
        raise ValueError('ANVIL_QUALITY_BINDING_BUDGET')
    for value in pairs:
        def measure_pair():
            target=value['id']; outputs=sagittal(*entities(index,[value['left'],value['right']]),plane)
            status='OBSERVED'; tolerance=value.get('mirror_tolerance_m')
            if tolerance is not None:
                if not 0<tolerance<=10:
                    raise ValueError('ANVIL_QUALITY_MIRROR_TOLERANCE')
                status='OUTSIDE_AUTHORED_RANGE' if outputs['mirror_distance_m']>tolerance else 'WITHIN_AUTHORED_RANGE'
            return row('PAIR_OFFSETS',status,id=target,declared_tolerance_m=tolerance,**outputs)
        optional(rows,'PAIR_OFFSETS',measure_pair)
    for value in bounds:
        def measure_bounds():
            view=projection(spec['camera']); extent=spec['extent_px']
            if len(extent)!=2 or not all(16<=x<=4096 for x in extent) or abs(extent[0]/extent[1]-spec['camera']['aspect'])>1.e-7:
                raise ValueError('ANVIL_QUALITY_CAMERA_EXTENT')
            ids=value['entities']
            if not 1<=len(ids)<=12 or len(set(ids))!=len(ids):
                raise ValueError('ANVIL_QUALITY_REGION_ENTITY_BUDGET')
            result=view_region(np.concatenate(entities(index,ids)),view,np.asarray(extent),
                               value['reference_bbox_px'],value['uncertainty_px'])
            return row('REFERENCE_REGION','OBSERVED',id=value['id'],**result)
        optional(rows,'REFERENCE_REGION',measure_bounds)
    if links:
        try:
            native=need(call('anvil.review.spine',document=doc,
                        targets=[{k:r[k] for k in ('id','entity')} for r in links],dry_run=False))
            if native['revision']!=doc['revision']: raise ValueError('ANVIL_QUALITY_SPINE_REVISION')
        except (ValueError,RuntimeError,KeyError,TypeError) as exc:
            rows.append(row('SPINE_LENGTHS','UNASSESSED',reason=str(exc)[:160])); native=None
        for link in links if native else ():
            def measure_link():
                measured=native['measurements'][link['id']]
                if measured['entity']!=link['entity']:raise ValueError('ANVIL_QUALITY_SPINE_IDENTITY')
                lengths=measured['joint_span_m']; nominal=link.get('nominal_m'); delta=None
                status='OBSERVED'; tolerance=link.get('tolerance_m'); reason='AUTHORED_LENGTHS_NOT_DECLARED'
                if nominal is not None:
                    if len(nominal)!=len(lengths) or not all(0<x<=10 for x in nominal) or not 0<tolerance<=.10:
                        raise ValueError('ANVIL_QUALITY_SPINE_BASELINE')
                    delta=[x-y for x,y in zip(lengths,nominal,strict=True)]; reason='DECLARED_AUTHORING_BASELINE'
                    status='OUTSIDE_AUTHORED_RANGE' if max(map(abs,delta))>tolerance else 'WITHIN_AUTHORED_RANGE'
                return row('SPINE_LENGTHS',status,id=link['id'],lengths_m=lengths,delta_m=delta,tolerance_m=tolerance,
                           reason=reason,scope='COOKED_SWEEP_TRACK_NOT_SKELETON_WEIGHTS_OR_IK')
            optional(rows,'SPINE_LENGTHS',measure_link)
    if spec.get('character'):
        rows.append(row('RIG_AND_IK','UNASSESSED',reason='NO_CANONICAL_SKELETON_BIND_OR_POSE_PROOF_IN_ANVIL_BLOCKOUT_V3'))
    return rows


def audit(doc, raw, spec, display, preview=None):
    g=need(call('anvil.inspect',document=doc,dry_run=False))['geometry']
    if (g['documentId'],g['revision'])!=(doc['documentId'],doc['revision']):
        raise ValueError('ANVIL_QUALITY_MESH_SOURCE_IDENTITY')
    index={o['id']:o for o in g['objects']}
    if len(index)!=len(g['objects']) or set(index)!={e['id'] for e in doc['entities']}:
        raise ValueError('ANVIL_QUALITY_ENTITY_SET')
    model=[dict(x,entity=i,part=display.get(i,i)) for i,o in index.items() for x in topology(o)]
    model.extend(role_checks(doc,index,spec))
    extra=None
    if preview is not None:
        payload,receipt,view=preview
        if receipt['source_sha256']!=digest(raw) or receipt['derived'][view]['sha256']!=digest(payload):
            raise ValueError('ANVIL_QUALITY_UNPAIRED_PREVIEW')
        glb,data=glb_chunks(payload); written=glb['asset']['extras']
        if (written['documentId'],written['revision'])!=(doc['documentId'],doc['revision']):
            raise ValueError('ANVIL_QUALITY_PREVIEW_IDENTITY')
        extra=material_audit(glb,data,display)
        for issue in extra['collapsed_uv']:
            model.append(row('TEXTURED_UV_COLLAPSE','DEFECT',**issue))
        for image in extra['same_image_as_srgb_and_linear']:
            model.append(row('TEXTURE_COLORSPACE_REUSE','OBSERVED',image=image,
                             note='Check intent; one payload can be deliberately sampled in two spaces.'))
        model.append(row('LOOKDEV_PARITY','UNASSESSED',reason='MAP_WIRING_AND_UV_DO_NOT_MEASURE_LOOK_OR_REFLECTANCE'))
    else:
        model.append(row('PREVIEW_UV_AND_TEXTURE','UNASSESSED',reason='NO_HASH_PAIRED_PREVIEW'))
    marks=spec.get('surface_marks',[])
    if not isinstance(marks,list) or len(marks)>16:
        raise ValueError('ANVIL_QUALITY_SURFACE_MARK_BUDGET')
    for mark in marks:
        def assess_mark():
            host=mark['host_entity']; retired=mark['forbidden_solid_id']; label=mark['id']
            if host==retired or host not in index:
                raise ValueError('ANVIL_QUALITY_SURFACE_MARK_BINDING')
            if retired in index:
                return row('SURFACE_MARK_ROLE','DEFECT',id=label,reason='DECLARED_FLAT_MARK_IS_A_SOLID',entity=retired)
            materials=[] if not extra else extra['parts'].get(display.get(host,host),[])
            base_map=any('base_color' in m['maps'] for m in materials)
            if not base_map:
                return row('SURFACE_MARK_ROLE','UNASSESSED',id=label,reason='NO_BASE_COLOR_WITNESS_ON_HOST')
            return row('SURFACE_MARK_ROLE','WITHIN_AUTHORED_RANGE',id=label,
                       reason='NO_DECLARED_EXTRUSION_HOST_COLOR_BOUND',scope='ROLE_WIRING_ONLY_NOT_PATTERN_OR_LOOK')
        optional(model,'SURFACE_MARK_ROLE',assess_mark)
    return dict(owner='ANVIL_MODEL_QUALITY',document_sha256=digest(raw),revision=doc['revision'],
                object_count=len(index),summary=dict(Counter(r['status'] for r in model)),findings=model,
                material_evidence=extra,output_authority='MECHANICS_AND_DIAGNOSTICS_ONLY_NO_VISUAL_ACCEPTANCE')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('document','bindings','preview','receipt','output'):
        p.add_argument('--'+k,type=Path,required=k in ('document','output'))
    a=p.parse_args()
    if a.output.exists() or bool(a.preview)!=bool(a.receipt):
        p.error('Use new --output and pair --preview with --receipt')
    raw=read_bounded(a.document,512*1024); spec_raw=read_bounded(a.bindings,64*1024) if a.bindings else b'{}'
    spec=json.loads(spec_raw); display={v:k for k,v in spec.get('display',{}).items()}
    preview=None if not a.preview else (read_bounded(a.preview,8*2**20),
        json.loads(read_bounded(a.receipt,512*1024)),a.preview.stem)
    report=audit(json.loads(raw),raw,spec,display,preview); report['bindings_sha256']=digest(spec_raw)
    with a.output.open('x') as f:
        json.dump(report,f,indent=2,allow_nan=False); f.write('\n')
    print(json.dumps(dict(summary=report['summary'],object_count=report['object_count'])))


if __name__=='__main__': main()
