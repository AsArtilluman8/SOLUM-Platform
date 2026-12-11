#!/usr/bin/env python3
"""Derive editable eye parts from common aperture, measured orbit and look target."""
import hashlib
import json
import math
import os

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import numpy as np

from anvil_portrait import Portrait, ellipse
from check_anvil_architecture import Design, call, need, pack, save, verify
from check_anvil_brunette import FACE04
from check_anvil_portrait_blockout import SOURCE, OUT as BLOCKOUT, WORK
from check_anvil_portrait_face import eye_map, front_field, preserved_delta, replace
from review_anvil_character import digest


OUT = WORK / 'portrait_brunette_aperture_10'


class Aperture:
    def __init__(self, x, y, sign, width, upper, lower, tilt):
        self.x, self.y, self.sign, self.w = x, y, sign, width
        self.upper, self.lower, self.tilt = upper, lower, tilt

    def local(self, angle, scale=1.):
        u, v = math.cos(angle), math.sin(angle)
        return scale * self.sign * self.w * u, scale * (v * (self.upper if v >= 0 else self.lower) + self.tilt * u)

    def world(self, angle, scale=1.):
        x, y = self.local(angle, scale)
        return self.x + x, self.y + y

    def lens(self, entity, skin):
        # Fit a supported cap from samples of the cooked orbit, not a new mesh in Python.
        # C++ owns the convex prism, triangulation, bounded warp and saved source.
        # Authored ring edges meet the normal 10 mm minimum. Native warp
        # subdivisions provide denser support samples without bypassing it.
        boundary = [self.local(self.sign * k * math.tau / 12) for k in range(12)]
        train = [(self.local(k * math.tau / 16, r), r) for r in (0., .5, 1.)
                 for k in (range(1) if r == 0 else range(16))]
        coords = [(self.x + p[0], self.y + p[1]) for p, _ in train]
        target = np.asarray([z + .0006 + .009 * (1. - r*r) for z, (_, r) in zip(skin(coords), train, strict=True)])
        bands = [(0., 0., self.w*1.27, .055)] + [(u*self.w*.67, v*.025, self.w*1.10, .060)
                    for u, v in ((-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 0), (1, 1))]
        field = np.array([[1., *(max(0., 1.-((x-a)/sx)**2-((y-b)/sy)**2)**2
                                for a, b, sx, sy in bands)] for (x, y), _ in train])
        regularization = np.diag([0.] + [.05]*len(bands))
        base, *amp = np.linalg.lstsq(np.vstack([field, regularization]),
                                    np.r_[target, np.zeros(len(bands)+1)], rcond=None)[0]
        assert sum(map(abs, amp)) < .45
        return dict(kind='blockout.prism', id=entity, origin=[self.x, self.y, base-.022], depth=.022,
                    yawDegrees=0., ring=[[3+i,u,v] for i,(u,v) in enumerate(boundary)],
                    finish=dict(mode='warp', steps=2, stamps=[[*b,a] for b,a in zip(bands,amp,strict=True)]))


def shell_depth(skin, lens, xy):
    return [max(a, b) if b is not None else a for a,b in zip(skin(xy),lens(xy),strict=True)]


def role_recipe(a, role, skin, lens):
    settings = {
        'upper_lid': (0., math.pi, .992, .0027, .0019, (.075,.025,.031,0.,.58)),
        'lower_lid': (math.pi, math.tau, .992, .0028, .0017, (.49,.204,.182,0.,.59)),
        'crease': (.38, 2.7, 1.29, .0020, .0009, (.48,.183,.164,0.,.65)),
        'tear_duct': (2.84, 3.46, .953, .0018, .0010, (.54,.192,.174,0.,.58)),
        'waterline': (3.52, 5.86, .960, .0011, .0008, (.55,.244,.226,0.,.54)),
        'outline': (.28, 2.86, 1.024, .0016, .0008, (.39,.123,.125,0.,.62)),
    }
    begin,end,scale,width,depth,tint=settings[role]
    n = 3 if role == 'tear_duct' else 9
    path=[a.world(t,scale) for t in np.linspace(begin,end,n)]
    depths=shell_depth(skin,lens,path)
    if any(math.dist(u,v)<.005 for u,v in zip(path,path[1:])):
        raise ValueError('ANVIL_APERTURE_LID_CONTROLS_TOO_CLOSE:'+role)
    widths=[max(.0008, width * (.52+.48*math.sin(math.pi*i/(n-1)))) for i in range(n)]
    # Center sits inside the support by design: highlights on a thin lip, not tubes floating in front.
    p=Portrait(Design())
    seat=.00155 if role in ('upper_lid','lower_lid') else .00055
    result=p.strand(role,[(x,y,z-seat) for (x,y),z in zip(path,depths,strict=True)],
                    widths,[depth]*n,tint,steps=2,profile=ellipse(.030,.030,12))
    for knot in result['finish']['knots']:
        knot[3]*=.1/.030; knot[4]*=.1/.030
    return result,tint


def cooked(doc):
    g=need(call('anvil.inspect',document=doc,dry_run=False))['geometry']
    return g,{o['id']:o for o in g['objects']}


def rim_lift(mesh, skin, lens):
    points=mesh['points']; d=shell_depth(skin,lens,[p[:2] for p in points]);
    if any(x is None for x in d): raise ValueError('ANVIL_APERTURE_RIM_WITHOUT_SKIN')
    z=np.asarray([p[2] for p in points])-d
    return dict(vertices=len(z),p95_mm=float(np.percentile(z,95)*1000.),max_mm=float(z.max()*1000.),
                above_3mm=int(np.count_nonzero(z>.003)))


def main():
    raw=(SOURCE/'brunette.anvil.scene.json').read_bytes(); baser=json.loads((SOURCE/'receipt.json').read_text())
    assert digest(raw)==baser['source_sha256']
    doc=json.loads(raw); designs=json.loads((WORK/'portrait_brunette_04/brunette.recipe.json').read_text())
    parts=json.loads((WORK/'portrait_brunette_face_06/receipt.json').read_text())['face_parts']
    assert len(set(parts.values()))==len(parts)
    _,old=cooked(doc); skin=front_field(old[designs['parts']['head.surface']]); ops=[]; eyes={}
    for i,(s,label) in enumerate(((-1,'l'),(1,'r'))):
        face=FACE04; dx,dy=face.eye_offsets[i]
        a=Aperture(face.origin[0]+s*face.eye_separation*.5+dx, face.origin[1]+face.eye_y+dy-.001,
                   s,.058 if i==0 else .055,.030 if i==0 else .033,.025 if i==0 else .022,.006 if i==0 else .009)
        name=f'eye.{label}.'; lens=parts[name+'sclera']; eyes[name]=(a,lens)
        ops.append(dict(op='replace',prism=a.lens(lens,skin)))
    cap=replace(doc,ops); _,base=cooked(cap); lids=[]; tints={}; uv={}; maps={}; result={}
    target=np.array([.83,1.72,2.65]); axes=[]
    for name,(a,lens_id) in eyes.items():
        field=front_field(base[lens_id]); old_field=front_field(old[lens_id]); offset_radius=.078
        center=np.array([a.x,a.y,skin([(a.x,a.y)])[0]-.045]); delta=target-center
        axis=delta/np.linalg.norm(delta); axes.append((center,axis))
        ox,oy=tuple((offset_radius*axis[:2]).tolist())
        pupil_z=field([(a.x+ox,a.y+oy)])[0]; assert pupil_z is not None
        assert all(abs(o)<.6*s for o,s in zip((ox,oy),(a.w,max(a.upper,a.lower)),strict=True))
        # Interior lens heights are witnessed half-way between fit rays, independent of authoring samples.
        probes=[a.world((k+.5)*math.tau/16, .75) for k in range(16)]
        lift=[(z-h)*1000 if z is not None else None for h,z in zip(skin(probes),field(probes),strict=True)]
        assert all(z is not None and -2.5<z<12. for z in lift),lift
        assert (pupil_z-skin([(a.x+ox,a.y+oy)])[0])>.003
        baked=eye_map(a.w,max(a.upper,a.lower),(ox,oy),True,iris_radius=.027)
        maps[lens_id]=('anvil_common_aperture_iris_'+name,baked)
        tints[lens_id]=(1.,1.,1.,0.,.35)
        old_lift={}
        for role in ('upper_lid','lower_lid','outline','crease','tear_duct','waterline'):
            if name+role not in parts: continue
            part=parts[name+role]; entity,tint=role_recipe(a,role,skin,field)
            entity['id']=part; lids.append(dict(op='replace',prism=entity));tints[part]=tint
            if role in ('upper_lid','lower_lid'): old_lift[role]=rim_lift(old[part],skin,old_field)
        result[name]=dict(lens_midband_min_mm=min(lift),lens_midband_max_mm=max(lift),
                          pupil_uv_offset_m=[ox,oy],old_rim=old_lift)
    # The virtual look axes converge at one point; this aspect is not inferred from a hidden 3D ref.
    for center,direction in axes:
        assert np.linalg.norm(np.cross(target-center,direction))<1.e-10
    final=replace(cap,lids); g,mesh=cooked(final)
    changed={op['prism']['id'] for op in ops+lids}; assert verify(g)==len(old)==len(mesh)
    assert set(old)==set(mesh) and all(preserved_delta(old[i],mesh[i])<1.e-12 for i in old if i not in changed)
    for name,(a,lens_id) in eyes.items():
        lens=front_field(mesh[lens_id]); bounds=result[name]
        bounds['new_rim']={key:rim_lift(mesh[parts[name+key]],skin,lens) for key in ('upper_lid','lower_lid')}
        assert all(row['p95_mm']<3.5 for row in bounds['new_rim'].values()),bounds
        h=max(a.upper,a.lower)
        uv[lens_id]=[(.5+(x-a.x)/(2.2*a.w),.5-(y-a.y)/(2.2*h)) for x,y,_ in mesh[lens_id]['points']]
    camr=json.loads((BLOCKOUT/'receipt.json').read_text()); camera={k:v['camera'] for k,v in camr['derived'].items()}
    assert camr['source_sha256']==digest(raw)
    for ident in mesh:
        role=next((k for k,i in designs['parts'].items() if i==ident),'')
        tone=.27 if role.startswith('hair.') else .43
        tints.setdefault(ident,(tone,tone,tone,0.,.8))
    rendered={}
    for name,v in camera.items():
        glb,triangles=pack(g,v['yaw'],v['target'],v['distance'],tints,smooth=True,
                          elevation=v['elevation'],preview_maps=maps,authored_uv=uv)
        rendered[name]=(glb,dict(sha256=digest(glb),triangles=triangles,renderables=len(old),camera=v))
    OUT.mkdir(exist_ok=False)
    scene=OUT/'brunette.anvil.scene.json'; save(scene,final)
    save(OUT/'operations.json',dict(prior_revision=doc['revision'],apertures=ops,rims=lids))
    for name,(glb,_) in rendered.items(): (OUT/(name+'.glb')).write_bytes(glb)
    proof=dict(source_sha256=digest(scene.read_bytes()), prior_sha256=digest(raw), solids=len(old),
               owner='ANVIL_EYE_APERTURE',status='NATIVE_VIRTUAL_EYE_AXES_NOT_ART_ACCEPTANCE',linked_placements=1,
               gaze_target_m=target.tolist(),gaze_scope='UV_PLACEMENT_NOT_RIG_OR_EYEBALL_ROTATION',
               measurements=result,preserved_entities=len(old)-len(changed),
               maps={i:hashlib.sha256(bytes.fromhex(m[1]['baseColorSrgb'])).hexdigest() for i,m in maps.items()},
               derived={k:v[1] for k,v in rendered.items()})
    save(OUT/'receipt.json',proof); print(json.dumps(result))


if __name__=='__main__': main()
