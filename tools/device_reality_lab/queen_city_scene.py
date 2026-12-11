"""Small real 3D street set using existing Filament GLTF fixture admission.

Architectural geometry is authored for this film, not an imported AAA building.
CC0 scanned surfaces remain source materials. No sky or renderer modification.
"""
import argparse,hashlib,json,struct
from pathlib import Path
import numpy as np

ROOT=Path('_work/queen_promo_20261015')
def street_closure(portal_z):
    """Opaque building shells behind donor facades, plus continuous ground.

    Facade fronts remain unmodified. Shell fronts are recessed behind their
    authored geometry; the doorway aperture remains open for the portal.
    """
    return [
        ('FOUNDATION_GROUND',[0,-.20,-15],[80,.18,100]),
        ('RIGHT_BUILDING_VOLUME',[7.85,6,-12.5],[8.5,12,55]),
        ('LEFT_BUILDING_VOLUME',[-15.85,6,-12.5],[8.5,12,55]),
        ('REVERSE_BUILDING_VOLUME',[0,6,12.2],[40,12,4]),
        # Explicit masonry returns bridge the module junction. Recessed
        # backing alone leaves the facade edge/window reveals open to sky.
        ('REVERSE_RIGHT_CORNER_RETURN',[3.6,6,10.05],[.4,12,.5]),
        ('REVERSE_LEFT_CORNER_RETURN',[-11.6,6,10.05],[.4,12,.5]),
        ('FORWARD_LEFT_CLOSURE',[-10.36,6,portal_z-2.3],[19.28,12,4]),
        ('FORWARD_RIGHT_CLOSURE',[10.36,6,portal_z-2.3],[19.28,12,4]),
        ('FORWARD_UPPER_CLOSURE',[0,7.4,portal_z-2.3],[1.44,9.2,4]),
    ]

def qa_cameras(portal_z):
    """Eight bounded frames inspect four views in one cold GPU admission.

    These are diagnostic cameras, not the film's authored camera motion.
    Each view is held for two 60Hz samples, avoiding four full cold loads.
    """
    views=[
        ('STREET_WIDE',[0,3,10,-2,1.2,-6,0,1,0,50]),
        ('RIGHT_FRONT_JUNCTION',[-.5,2,-16,3.5,4,portal_z,0,1,0,55]),
        ('REVERSE_STREET',[0,2,-8,-1,3,10,0,1,0,55]),
        ('FORWARD_LEFT_JUNCTION',[0,2,portal_z+8,-9,4,portal_z,0,1,0,55]),
    ]
    # Native presentation admission requires an initial key at t=0 even
    # though recorded-source frames begin at 1/60s.
    keys=[[0,*views[0][1]]]
    for i,(_,pose) in enumerate(views):
        for j in [1,2]:keys.append([(2*i+j)/60,*pose])
    return dict(schema='solum.vfx-presentation-poses/v1',keys=keys,
                authority='DIAGNOSTIC_STATIC_VIEW_BATCH_NOT_MOVIE_CAMERA',
                diagnostic_views=[dict(name=name,frames=[2*i,2*i+1]) for i,(name,_) in enumerate(views)])

def entry_anchor(transform):
    matrix=np.asarray(transform).reshape(4,4,order='F');origin=matrix[:3,3]
    scale=float(np.linalg.norm(matrix[:3,1]));top=float(origin[1]+2.11996337890625*scale)
    return dict(portal=origin.tolist(),door_top=top,half_width=.56996337890625*float(np.linalg.norm(matrix[:3,0])),
                sign=(origin+np.array([0,2.11996337890625*scale+.65,.43])).tolist())

def box_faces(center,size,tile=2):
    center=np.asarray(center);size=np.asarray(size)
    if np.any(size<=0) or tile<=0:raise ValueError('CITY_GEOMETRY_DIMENSIONS')
    positions=[];normals=[];uv=[];indices=[]
    for axis,u,v,sign in [(0,1,2,1),(0,2,1,-1),(1,2,0,1),(1,0,2,-1),(2,0,1,1),(2,1,0,-1)]:
        n=np.zeros(3);n[axis]=sign
        start=len(positions)
        for a,b in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]:
            p=center.astype(float).copy();p[axis]+=sign*size[axis]/2;p[u]+=a*size[u];p[v]+=b*size[v]
            positions.append(p);normals.append(n.copy())
            # Brick courses stay horizontal on either facade axis; UV layout
            # is independent of the vertex order needed for outward winding.
            horizontal=2 if axis==0 else 0
            vertical=2 if axis==1 else 1
            uv.append([(p[horizontal]-center[horizontal]+size[horizontal]/2)/tile,
                       (size[vertical]/2-(p[vertical]-center[vertical]))/tile])
        indices.extend([start,start+1,start+2,start,start+2,start+3])
    return np.array(positions,dtype='<f4'),np.array(normals,dtype='<f4'),np.array(uv,dtype='<f4'),indices


class Builder:
    def __init__(self):
        self.binary=bytearray();self.d=dict(asset=dict(version='2.0',generator='SOLUM personal promo street set'),
            buffers=[],bufferViews=[],accessors=[],materials=[],images=[],textures=[],
            samplers=[dict(magFilter=9729,minFilter=9987,wrapS=10497,wrapT=10497)],meshes=[],nodes=[],scenes=[dict(nodes=[])],scene=0)
    def view(self,data):
        self.binary.extend(b'\0'*((-len(self.binary))%4));offset=len(self.binary);self.binary.extend(data)
        self.d['bufferViews'].append(dict(buffer=0,byteOffset=offset,byteLength=len(data)));return len(self.d['bufferViews'])-1
    def accessor(self,array,typ,component=5126):
        a=np.asarray(array,dtype='<f4' if component==5126 else '<u2')
        entry=dict(bufferView=self.view(a.tobytes()),componentType=component,count=len(a),type=typ)
        if typ=='VEC3':entry.update(min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist())
        self.d['accessors'].append(entry);return len(self.d['accessors'])-1
    def texture(self,path):
        self.d['images'].append(dict(bufferView=self.view(path.read_bytes()),mimeType='image/png' if path.suffix=='.png' else 'image/jpeg'))
        self.d['textures'].append(dict(source=len(self.d['images'])-1,sampler=0));return len(self.d['textures'])-1
    def material(self,name,color,rough=.7,metal=0,scan=None,sign=None):
        pbr=dict(baseColorFactor=[*color,1],roughnessFactor=rough,metallicFactor=metal)
        material=dict(name=name,pbrMetallicRoughness=pbr)
        if scan:
            pbr['baseColorTexture']=dict(index=self.texture(ROOT/'city/materials'/(scan+'_diff.jpg')))
            material['normalTexture']=dict(index=self.texture(ROOT/'city/materials'/(scan+'_nor_gl.jpg')),scale=.6)
        if sign:
            tex=self.texture(sign);pbr['baseColorTexture']=dict(index=tex)
            material.update(alphaMode='BLEND',doubleSided=True,emissiveTexture=dict(index=tex),emissiveFactor=[.5,.5,.5])
        self.d['materials'].append(material);return len(self.d['materials'])-1
    def box(self,name,center,size,material,tile=2):
        p,n,uv,indices=box_faces(center,size,tile)
        primitive=dict(attributes=dict(POSITION=self.accessor(p,'VEC3'),NORMAL=self.accessor(n,'VEC3'),TEXCOORD_0=self.accessor(uv,'VEC2')),indices=self.accessor(indices,'SCALAR',5123),material=material)
        self.d['meshes'].append(dict(name=name,primitives=[primitive]));self.d['nodes'].append(dict(name=name,mesh=len(self.d['meshes'])-1));self.d['scenes'][0]['nodes'].append(len(self.d['nodes'])-1)
    def panel(self,name,x,y,z,width,height,material,facing=-1):
        p=np.array([[x-width/2,y-height/2,z],[x+width/2,y-height/2,z],[x+width/2,y+height/2,z],[x-width/2,y+height/2,z]],dtype='<f4')
        uv=[[1,1],[0,1],[0,0],[1,0]] if facing==-1 else [[0,1],[1,1],[1,0],[0,0]]
        indices=[0,2,1,0,3,2] if facing==-1 else [0,1,2,0,2,3]
        primitive=dict(attributes=dict(POSITION=self.accessor(p,'VEC3'),NORMAL=self.accessor(np.tile([0,0,facing],(4,1)),'VEC3'),TEXCOORD_0=self.accessor(uv,'VEC2')),indices=self.accessor(indices,'SCALAR',5123),material=material)
        self.d['meshes'].append(dict(primitives=[primitive]));self.d['nodes'].append(dict(name=name,mesh=len(self.d['meshes'])-1));self.d['scenes'][0]['nodes'].append(len(self.d['nodes'])-1)
    def save(self,path):
        self.binary.extend(b'\0'*((-len(self.binary))%4));self.d['buffers']=[dict(byteLength=len(self.binary))]
        doc=json.dumps(self.d,separators=(',',':')).encode();doc+=b' '*((-len(doc))%4)
        data=struct.pack('<III',0x46546c67,2,12+8+len(doc)+8+len(self.binary))+struct.pack('<II',len(doc),0x4e4f534a)+doc+struct.pack('<II',len(self.binary),0x004e4942)+self.binary
        if len(data)>8*1024**2:raise ValueError('CITY_STATIC_FIXTURE_8MIB_BUDGET')
        path.write_bytes(data)


def build(character,out,modern=False,facade_path=None,street_review=False):
    if out.exists():raise FileExistsError(out)
    b=Builder()
    door_source=Path('/root/.local/state/solum-codex/644af050bc09e8fe/queen_trial/scene_fixture.json')
    door=json.loads(door_source.read_text());entry=entry_anchor(door['transform']);px,py,pz=entry['portal']
    asphalt=b.material('Scanned asphalt CC0',[1,1,1],.94,scan='asphalt_02')
    paving=b.material('Scanned paving CC0',[1,1,1],.82,scan='brick_pavement_02')
    brick=b.material('Warm facade plaster' if modern else 'Scanned brick CC0',[.72,.70,.65] if modern else [1,1,1],.65 if modern else .8,scan=None if modern else 'brick_wall_001')
    stone=b.material('Warm limestone trim',[.46,.44,.40],.75)
    metal=b.material('Dark shopfront aluminum',[.055,.065,.075],.32,.7)
    glass=b.material('Blue-gray reflective glass',[.12,.18,.22],.15,.5)
    paint=b.material('Road paint',[.68,.66,.57],.82)
    sign=b.material('Generated SOLUM sign',[1,1,1],sign=ROOT/'graphics/solum_vfx_sign.png')
    shopstone=b.material('Storefront gray stone',[.22,.24,.26],.65) if modern else brick
    if modern:
        for name,center,size in street_closure(pz):
            b.box(name,center,size,paving if name=='FOUNDATION_GROUND' else brick)
    b.box('ROAD',[-6,-.09,-14],[9,.16,52],asphalt,3)
    b.box('SIDEWALK',[.8 if modern else -.3,-.045,-14],[5.8,.08,52] if modern else [3.6,.08,52],paving,2)
    b.box('CURB',[-1.98,-.015,-14],[.18,.13,52],stone,.8)
    for z in range(-36,10,5):b.box('LANE_MARK',[-6,.001,z],[.10,.012,2.5],paint)
    # Facade modules, deep reveals, stone courses and window mullions, not a
    # generated background image. Real geometry receives the existing lights.
    for side,x in ([] if modern else [('LEFT',-2.6),('RIGHT',12.1)]):
        for number,z in enumerate(range(-34,8,7)):
            b.box(side+' BUILDING'+str(number),[x,4.5,z],[1.1,9,6.9],brick,2)
            face=x+(.58 if side=='LEFT' else -.58)
            for y in [.22,3.05,6.05,9.05]:b.box('STONE_COURSE',[face,y,z],[.18,.16,7],stone)
            for y in [1.5,4.65,7.5]:
                for dz in [-2.1,0,2.1]:
                    b.box('WINDOW_REVEAL',[face+(.02 if side=='LEFT' else -.02),y,z+dz],[.10,1.85,1.5],metal)
                    b.box('WINDOW_GLASS',[face+(.08 if side=='LEFT' else -.08),y,z+dz],[.03,1.65,1.30],glass)
                    b.box('WINDOW_SILL',[face,y-.93,z+dz],[.30,.09,1.7],stone)
                    b.box('WINDOW_MULLION',[face+(.1 if side=='LEFT' else -.1),y,z+dz],[.04,1.70,.035],metal)
    # The existing portal/door transform is the single placement authority.
    # Actor moves toward -Z: doorway is distant ahead, NEVER behind her.
    half=entry['half_width']+.005;top=entry['door_top']+.02
    # Recess the structural backing behind the source plaster facade. The
    # previous front plane (-.02) occluded its wall surface at -.05, producing
    # white lower floors and an apparently floating brown top floor.
    backing_z=pz-(.65 if modern else .42)
    for side in [-1,1]:b.box('ENTRY_WING',[px+side*(half+3),4.5,backing_z],[6,9,.8],shopstone)
    b.box('ENTRY_LINTEL',[px,(top+9)/2,backing_z],[half*2,9-top,.8],shopstone)
    b.box('ENTRY_CORNICE',[px,3.02 if modern else 4,pz+.02],[13.5,.16,.24],stone)
    b.panel('SOLUM_VFX_SIGN',*entry['sign'],2.6,.87,sign,facing=1)
    if modern:
        # Authored matte architectural backing, NOT a substitute portal image.
        # It prevents the transparent effect exposing the diagnostic world.
        backing=b.material('Portal recess backing',[.006,.009,.014],.85)
        b.box('OPAQUE_PORTAL_RECESS',[px,1.22,pz-.22],[half*2,2.48,.035],backing)
        # Ground-floor shopfront glazing and real mullions frame the entrance.
        # Cover the newly closed left street corner with the same shopfront,
        # not an untextured blank wall. Keep the central doorway aperture.
        # Split the base around the portal; never put a solid panel across it.
        b.box('STOREFRONT_LEFT_BASE',[-6.1,1.5,pz-.18],[10.7,3,.18],shopstone)
        b.box('STOREFRONT_RIGHT_BASE',[2.1,1.5,pz-.18],[2.7,3,.18],shopstone)
        for x in [-10,-7.5,-5,-2.5,2.5]:
            b.box('STOREFRONT_FRAME',[x,1.4,pz+.015],[2.3,2.8,.12],metal)
            b.box('STOREFRONT_GLASS',[x,1.4,pz+.085],[2.12,2.61,.025],glass)
            b.box('SHOPFRONT_MULLION',[x,1.4,pz+.11],[.045,2.65,.03],metal)
        for z in ([] if street_review else [2.3,3.3,4.3,5.3,6.3]):
            b.box('PEDESTRIAN_CROSSING',[-6,.006,z],[7.5,.014,.45],paint)
        if not street_review:
            b.box('TRAFFIC_SIGNAL_POLE',[-2.2,1.7,4.8],[.10,3.4,.10],metal)
            b.box('TRAFFIC_SIGNAL_HOUSING',[-2.2,2.75,4.72],[.40,.95,.22],metal)
            for y,color in [(3.02,[.6,.01,.005]),(2.75,[.055,.045,.005]),(2.48,[.004,.04,.01])]:
                lens=b.material('Traffic lens',color,.3);b.d['materials'][lens]['emissiveFactor']=color
                b.box('SIGNAL_LENS',[-2.2,y,4.59],[.22,.20,.025],lens)
    # Background architecture behind the start is plain street frontage, not
    # another portal/sign. It prevents an empty black horizon in reverse shots.
    if not modern:b.box('REVERSE_BACKGROUND',[0,4.5,9],[28,9,.8],brick)
    out.mkdir(parents=True);glb=out/'city.glb';b.save(glb)
    door['child_fixture']=str(character.resolve());door['visible_end']=17.4
    (out/'door_fixture.json').write_text(json.dumps(door,indent=2))
    child=out/'door_fixture.json'
    if modern:
        car=Path('_work/character_foundation/closeout_v1/car_materials/glb/SKM_SportsCar_Material_Mobile.glb').resolve()
        car_matrix=np.eye(4);car_matrix[:3,3]=[-3.6,.15267,7] if street_review else [-6,.15267,-8]
        car_fixture=dict(schema='solum.source-static-review-fixture/v1',glb=str(car),glb_sha256=hashlib.sha256(car.read_bytes()).hexdigest(),transform=car_matrix.flatten(order='F').tolist(),proof_glb_budget_mib=32,child_fixture=str(child.resolve()),visible_end=17.4)
        (out/'car_fixture.json').write_text(json.dumps(car_fixture,indent=2));child=out/'car_fixture.json'
        facade=facade_path or ROOT/'city/modern_facade_v1.glb'
        facade_fixture=dict(schema='solum.source-static-review-fixture/v1',glb=str(facade.resolve()),glb_sha256=hashlib.sha256(facade.read_bytes()).hexdigest(),transform=np.eye(4).flatten(order='F').tolist(),proof_glb_budget_mib=32,child_fixture=str(child.resolve()),visible_end=17.4)
        (out/'facade_fixture.json').write_text(json.dumps(facade_fixture,indent=2));child=out/'facade_fixture.json'
    fixture=dict(schema='solum.source-static-review-fixture/v1',glb=str(glb.resolve()),glb_sha256=hashlib.sha256(glb.read_bytes()).hexdigest(),transform=np.eye(4).flatten(order='F').tolist(),child_fixture=str(child.resolve()),visible_end=17.4)
    if modern:fixture['proof_retire_cold_source_buffers']=True
    (out/'scene_fixture.json').write_text(json.dumps(fixture,indent=2))
    camera=dict(schema='solum.vfx-presentation-poses/v1',keys=[[t,0,3,10,-2,1.2,-6,0,1,0,50] for t in [0,17]])
    (out/'camera_review.json').write_text(json.dumps(camera,indent=2))
    close=dict(schema='solum.vfx-presentation-poses/v1',keys=[[0,px+2.3,1.9,pz+6,px,1.45,pz,0,1,0,42],[17,px+2.3,1.9,pz+6,px,1.45,pz,0,1,0,42]])
    (out/'camera_entry.json').write_text(json.dumps(close,indent=2))
    (out/'camera_scene_qa.json').write_text(json.dumps(qa_cameras(pz),indent=2))
    receipt=dict(schema='solum.movie-city-set/v1',diagnostic_views=4,glb_bytes=glb.stat().st_size,glb_sha256=fixture['glb_sha256'],nodes=len(b.d['nodes']),materials=len(b.d['materials']),pbr='CC0 diffuse+OpenGL normal; constant roughness, source roughness retained but not yet packed',sky='SELECT_AT_CAPTURE_NEUTRAL_OR_CANONICAL_CITY_DAY_NIGHT',geometry='Source CC0 facade and existing ULS car with authored opaque architectural shells' if modern else 'Authored architectural movie set; not a purchased AAA building',portal=dict(source_fixture=str(door_source),anchor=entry,existing_native_origin=[0,1.12,-34],door_frame_reused=True),status='REQUIRES_DEVICE_FRAME_REVIEW')
    (out/'motion_recipe.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('character',type=Path);p.add_argument('output',type=Path);p.add_argument('--modern',action='store_true');p.add_argument('--facade',type=Path);p.add_argument('--street-review',action='store_true');a=p.parse_args();build(a.character,a.output,a.modern,a.facade,a.street_review)
