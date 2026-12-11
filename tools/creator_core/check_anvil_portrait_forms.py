#!/usr/bin/env python3
"""Refine measured portrait defects without editing camera, lighting or grip."""
from copy import deepcopy
import argparse
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

from check_anvil_architecture import pack, save, verify
from check_anvil_portrait_aperture import Aperture, cooked, role_recipe
from check_anvil_portrait_face import eye_map, front_field, preserved_delta, replace
from check_anvil_portrait_reseat import serialize_glb
from check_anvil_portrait_secondary import OUT as PRIOR, lip_triplet, tip_quality
from check_anvil_quality import portrait_bindings
from anvil_surface_witness import TriangleWitness
from anvil_surface_ink import bake_ink
from review_anvil_character import digest, glb_chunks, material_audit, unwrap_projected_walls
from review_anvil_quality import projection, view_region


OUT=PRIOR.with_name('portrait_brunette_forms_12')
EYE_PROFILE=(('l',-1,.058,.030,.031,.006),('r',1,.055,.033,.035,.009))


def head_form(src):
    head=deepcopy(src)
    for vertex in head['ring']:
        _,_,y=vertex
        vertex[1]*=1.+.057*math.exp(-((y-.102)/.165)**2)
    f=head['finish']['frontStamps']; f[5]=[.002,-.019,.057,.092,.020]
    f[6]=[.003,-.058,.059,.043,.006]
    f.append([.002,-.091,.046,.031,-.003])
    return head


def tape_surface(entity,skin):
    # Build an actual continuous band fitted against the cooked skin under
    # both sides, rather than matching only the six spine center controls.
    path=np.array(entity['origin'])+np.array([a[:3] for a in entity['finish']['knots']]); path=path[:,:2]
    path+=np.array([.007,.007]); widths=np.array([.011,.012,.013,.013,.012,.011]); bottom=path.copy(); top=path.copy()
    bottom[:,1]-=widths; top[:,1]+=widths
    xy=np.concatenate((bottom,top[::-1]),axis=0); anchor=path.mean(0); ring=xy-anchor
    fit=np.concatenate((bottom,top,path,(top[1:]+top[:-1])*.5,(bottom[1:]+bottom[:-1])*.5))
    stamps=[(x,y,.053,.048) for x,y in path-anchor]
    def basis(points):
        return np.array([[1.,*(max(0.,1.-((x-a)/rx)**2-((y-b)/ry)**2)**2 for a,b,rx,ry in stamps)] for x,y in points])
    A=basis(fit-anchor); expected=np.asarray(skin(fit))+.0011
    regular=np.diag([0.]+[.027]*len(stamps)); base,*amps=np.linalg.lstsq(np.vstack((A,regular)),
               np.r_[expected,np.zeros(len(stamps)+1)],rcond=None)[0]
    assert sum(map(abs,amps))<.35
    return dict(kind='blockout.prism',id=entity['id'],origin=[*anchor,base-.021],depth=.021,yawDegrees=0.,
          ring=[[i+3,*v] for i,v in enumerate(ring)],finish=dict(mode='warp',steps=2,
               stamps=[[*p,a] for p,a in zip(stamps,amps,strict=True)])), path


def surface_profile(obj,y):
    v=np.asarray(obj['points']); result=[]
    for a,b,c,*_ in obj['triangles']:
        for i,j in ((a,b),(b,c),(c,a)):
            u,w=v[i],v[j]
            if min(u[1],w[1])<y<max(u[1],w[1]): result.append(u+(w-u)*(y-u[1])/(w[1]-u[1]))
    return float(np.ptp(np.asarray(result)[:,0]))


def taped_gap(tape,key,skin,path):
    support=front_field(tape); gaps=[]
    for a,b in zip(path,path[1:]):
        for t in (.29,.71):
            midpoint=a*(1.-t)+b*t
            test=[midpoint+[0,v] for v in (-.006,0.,.006)]
            for face,band in zip(skin(test),support(test),strict=True):
                if face is not None and band is not None:gaps.append(1000.*(band-face))
    return dict(kind=key,samples=len(gaps),min_mm=min(gaps),max_mm=max(gaps),
                abs_p95_mm=float(np.percentile(np.abs(gaps),95)),under_1mm=sum(g<-1 for g in gaps))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--surface-art',action='store_true',help='Retire the raised mark and publish the color-only skin variant')
    ink=parser.parse_args().surface_art; out=OUT.with_name('portrait_brunette_ink_13') if ink else OUT
    raw=(PRIOR/'brunette.anvil.scene.json').read_bytes(); doc=json.loads(raw)
    prior=json.loads((PRIOR/'receipt.json').read_text()); assert prior['source_sha256']==digest(raw)
    bindings=portrait_bindings(); parts=bindings['display']; nid=lambda key:parts[key]
    byid={e['id']:e for e in doc['entities']}; _,initial=cooked(doc)
    head=nid('head.surface'); tape=nid('face.nose_tape'); piece=head_form(byid[head]); x,y,_=piece['origin']
    head_op=dict(op='replace',prism=piece); reshaped=replace(doc,[head_op]); _,rmesh=cooked(reshaped)
    skin=front_field(rmesh[head]); old_skin=front_field(initial[head]); rim_fields={}
    tape_entity,path=tape_surface(byid[tape],skin); updates=[dict(op='replace',prism=tape_entity)]
    mouth,tints=lip_triplet(x, y-.135,skin,parts,fuller=True); updates+=mouth
    for label,sign,w,h,lower,tilt in EYE_PROFILE:
        name=f'eye.{label}.'; i=nid(name+'sclera'); ex,ey,_=byid[i]['origin']
        ap=Aperture(ex,ey,sign,w,h,lower,tilt); updates.append(dict(op='replace',prism=ap.lens(i,skin)))
        rim_fields[name]=(ap,i)
    surfaced=replace(reshaped,updates); _,pmesh=cooked(surfaced); rims=[]
    for name,(ap,i) in rim_fields.items():
        lens=front_field(pmesh[i])
        for role in ('upper_lid','lower_lid','crease','tear_duct','waterline'):
            ident=parts.get(name+role)
            if ident not in pmesh:continue
            entity,color=role_recipe(ap,role,skin,lens); entity['id']=ident
            tints[ident]=color if role!='crease' else (.42,.31,.28,0.,.69)
            rims.append(dict(op='replace',prism=entity))
    retired={nid('face.cheek_symbol')} if ink else set()
    end_ops=[*rims,*[dict(op='erase',entity=i) for i in sorted(retired)]]
    final=replace(surfaced,end_ops); g,mesh=cooked(final)
    changed={r['prism']['id'] for r in [head_op,*updates,*rims]}
    assert verify(g)==len(mesh)==len(initial)-len(retired) and set(mesh)==set(initial)-retired
    assert all(preserved_delta(initial[i],mesh[i])<1.e-12 for i in mesh if i not in changed)
    contact=tip_quality(mesh[nid('drink.straw')],byid[nid('drink.straw')],
                        [TriangleWitness(mesh[i]['points'],mesh[i]['triangles']) for i in
                         (nid('mouth.upper_lip'),nid('mouth.lower_lip'))],skin)
    assert contact['closest_mm']<2.5 and contact['cap_samples_behind_head_over_1mm']<=2,contact
    compare_glb=json.loads((PRIOR/'model_quality_01.json').read_text())['portrait']; assert compare_glb['document_sha256']==digest(raw)
    before={r['id']:r for r in compare_glb['findings'] if r['code']=='REFERENCE_REGION'}
    view=projection(bindings['camera']); extent=np.array(bindings['extent_px']); delta={}
    for region in bindings['view_regions'][:4]:
        ident=region['id']; result=view_region(np.concatenate([mesh[i]['points'] for i in region['entities']]),view,extent,
                  region['reference_bbox_px'],region['uncertainty_px'])
        delta[ident]=dict(before=before[ident]['size_mismatch_px'],after=result['size_mismatch_px'],region=result)
    assert abs(delta['lip_mass']['after'][1])<abs(delta['lip_mass']['before'][1])*.65,delta['lip_mass']
    assert all(abs(delta[n]['after'][1])<abs(delta[n]['before'][1]) for n in ('l_eye_aperture','r_eye_aperture')),delta
    gaps=dict(before=taped_gap(initial[tape],'FRONT_Z_SAMPLES',old_skin,path),after=taped_gap(mesh[tape],'FRONT_Z_SAMPLES',skin,path))
    assert gaps['after']['samples']==30 and gaps['after']['abs_p95_mm']<6,gaps
    temple=[dict(y_m=y+t,before_m=surface_profile(initial[head],y+t),after_m=surface_profile(mesh[head],y+t)) for t in (.08,.11,.14)]
    assert any(r['after_m']-r['before_m']>.006 for r in temple),temple
    eyes=json.loads((PRIOR.with_name('portrait_brunette_aperture_10')/'receipt.json').read_text()); maps={}; uv={}
    for name,(ap,i) in rim_fields.items():
        h=max(ap.upper,ap.lower); w=ap.w
        baked=eye_map(w,h,tuple(eyes['measurements'][name]['pupil_uv_offset_m']),True,iris_radius=.027)
        maps[i]=('anvil_common_aperture_iris_'+name,baked); tints[i]=(1.,1.,1.,0.,.35)
        uv[i]=[(.5+(u-ap.x)/(2.2*w),.5-(v-ap.y)/(2.2*h)) for u,v,_ in mesh[i]['points']]
    by_role={v:k for k,v in parts.items()}; tints[tape]=(.07,.044,.061,0.,.81)
    tints[nid('drink.straw')]=(.105,.081,.079,0.,.59)
    for i in mesh:
        tone=.27 if by_role.get(i,'').startswith('hair.') else .43
        tints.setdefault(i,(tone,tone,tone,0.,.8))
    corner_uv={}; mark=None; eyelenses=set(maps)
    if ink:
        strokes=[dict(points_px=[[451,325],[474,313],[465,343],[451,325]],width_px=3.2),
                 dict(points_px=[[456,332],[470,325]],width_px=2.6)]
        corner,atlas,mark=bake_ink(mesh[head],skin,view,extent,strokes,[.147,1.62])
        corner_uv[head]=corner; maps[head]=('anvil_cheek_ink_color_only',atlas)
        mark.update(host_entity=head,retired_entities=sorted(retired),
                    base_rgb_receipt_hash=digest(bytes.fromhex(atlas['baseColorSrgb'])))
    derived={}; blobs={}; uv_report={}
    for key,datum in prior['derived'].items():
        cam=datum['camera']; blob,n=pack(g,cam['yaw'],cam['target'],cam['distance'],tints,smooth=True,elevation=cam['elevation'],
                            authored_uv=uv,authored_corner_uv=corner_uv,preview_maps=maps)
        gltf,bin_data=glb_chunks(blob); initial_map=material_audit(gltf,bin_data,by_role)
        new_bin,repaired=unwrap_projected_walls(gltf,bin_data,final,eyelenses); after_map=material_audit(gltf,new_bin,by_role)
        assert sum(r['collapsed_uv_triangles'] for r in initial_map['collapsed_uv'])>=300
        assert not after_map['collapsed_uv'],after_map['collapsed_uv']
        assert initial_map['embedded_images']==after_map['embedded_images'] and sum(repaired.values())>0
        blob=serialize_glb(gltf,new_bin); blobs[key]=blob
        uv_report[key]=dict(before=initial_map['collapsed_uv'],after=after_map['collapsed_uv'],side_faces_recharted=repaired)
        derived[key]=dict(sha256=digest(blob),triangles=n,renderables=len(mesh),camera=cam)
    out.mkdir(exist_ok=False); scene=out/'brunette.anvil.scene.json'; save(scene,final)
    save(out/'operations.json',dict(prior_revision=doc['revision'],head=[head_op],surface=updates,rims=end_ops,skin_art=mark))
    for key,value in blobs.items():(out/(key+'.glb')).write_bytes(value)
    receipt=dict(owner='ANVIL_PORTRAIT_FORMS',status='NATIVE_PARTS_AND_UV_CHECKED_NOT_ART_ACCEPTANCE',
                 source_sha256=digest(scene.read_bytes()),prior_sha256=digest(raw),derived=derived,solids=len(mesh),
                 linked_placements=1,temple_sections=temple,tape=gaps,regions=delta,uv=uv_report,straw=contact,
                 unchanged=len(mesh)-len(changed),surface_ink=mark); save(out/'receipt.json',receipt)
    print(json.dumps(dict(delta={k:[r['before'],r['after']] for k,r in delta.items()},tape=gaps,temple=temple,
                          uv=uv_report['brunette_front'],straw=contact)))


if __name__=='__main__': main()
