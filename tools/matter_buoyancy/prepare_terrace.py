#!/usr/bin/env python3
"""Build the bounded terrace review GLBs, no Blender/ML or live generation."""
import array, hashlib, io, json, math, random, struct, sys, zipfile
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, urlopen
from PIL import Image

tau=math.tau
def h(data): return hashlib.sha256(data).hexdigest()
def norm(v):
    s=math.sqrt(sum(a*a for a in v))
    return tuple(a/s for a in v)

class Mesh:
    def __init__(self):
        self.parts=defaultdict(lambda: ([],[],[],[]))
    def patch(self,mat,nu,nv,sampler,reverse=False):
        p,n,uv,idx=self.parts[mat]; start=len(p)
        for j in range(nv+1):
            for i in range(nu+1):
                pos,normal,st=sampler(i/nu,j/nv)
                p.append(pos);n.append(normal);uv.append(st)
        for j in range(nv):
            for i in range(nu):
                a=start+j*(nu+1)+i;b=a+nu+1
                idx.extend((a,b,a+1,a+1,b,b+1) if reverse else (a,a+1,b,a+1,b+1,b))
    def box(self,mat,c,dim,r=.014,tex=1.,pitch=0.):
        hd=tuple(a*.5 for a in dim);r=min(r,*hd)
        for axis in range(3):
            j,k=(axis+1)%3,(axis+2)%3
            for sign in (-1,1):
                def sample(u,v):
                    q=[0.,0.,0.];q[axis]=hd[axis]*sign
                    # Extra samples strictly around the rounded edge, not an
                    # evenly tessellated giant face with one corner triangle.
                    def edge(t,a):
                        f=(max(0,t-.25)*2) if t<=.75 else 1.
                        if t<.25:return -a+4*t*r
                        if t>.75:return a-4*(1-t)*r
                        return (2*f-1)*(a-r)
                    q[j]=edge(u,hd[j]);q[k]=edge(v,hd[k])
                    inner=[min(max(q[a],-hd[a]+r),hd[a]-r) for a in range(3)]
                    normal=norm(tuple(q[a]-inner[a] for a in range(3))) if r else tuple(sign if a==axis else 0. for a in range(3))
                    q=[inner[a]+normal[a]*r if r else q[a] for a in range(3)]
                    st=((q[j]+c[j])/tex,(q[k]+c[k])/tex)
                    co,si=math.cos(pitch),math.sin(pitch)
                    pp=(q[0]+c[0],q[1]*co-q[2]*si+c[1],q[1]*si+q[2]*co+c[2])
                    nn=(normal[0],normal[1]*co-normal[2]*si,normal[1]*si+normal[2]*co)
                    return pp,nn,st
                self.patch(mat,8 if r else 1,8 if r else 1,sample,sign<0)
    def leaf(self,mat,c,length,width,yaw,tilt):
        co,si=math.cos(yaw),math.sin(yaw)
        def s(u,v):
            b=(v-.5)*width*math.sin(math.pi*u)**.68
            dy=length*(u*tilt+.17*math.sin(math.pi*u))-.35*abs(b)
            x=u*length
            return (c[0]+co*x-si*b,c[1]+dy,c[2]+si*x+co*b),norm((-co*tilt,1,-si*tilt)),(u,v)
        self.patch(mat,4,2,s,True)
    def torus(self,mat,R,rx,ry,offset=0.,vmin=0.,span=1.):
        def s(u,v):
            a=u*tau;b=(vmin+v*span)*tau
            ridges=1+.012*math.cos(9*a)+.006*math.sin(17*a)
            rad=R+rx*ridges*math.cos(b)
            return (rad*math.cos(a),offset+ry*ridges*math.sin(b),rad*math.sin(a)),norm((math.cos(a)*math.cos(b)/rx,math.sin(b)/ry,math.sin(a)*math.cos(b)/rx)),(u,v)
        self.patch(mat,120,max(2,int(36*span)),s,True)

def glb(path,mesh,materials,maps):
    d=dict(asset=dict(version="2.0",generator="SOLUM Pond Terrace"),scene=0,scenes=[dict(nodes=[0])],
           nodes=[dict(mesh=0,name=path.stem)],meshes=[dict(primitives=[])],
           materials=[],accessors=[],bufferViews=[],images=[],textures=[])
    data=bytearray()
    def view(payload,target=None):
        data.extend(b'\0'*(-len(data)%4))
        b=dict(buffer=0,byteOffset=len(data),byteLength=len(payload))
        if target:b['target']=target
        d['bufferViews'].append(b);data.extend(payload)
        return len(d['bufferViews'])-1
    image_refs={}
    def tex(buf):
        digest=h(buf)
        if digest in image_refs:return dict(index=image_refs[digest])
        d['images'].append(dict(bufferView=view(buf),mimeType='image/jpeg'))
        d['textures'].append(dict(source=len(d['images'])-1))
        image_refs[digest]=len(d['textures'])-1
        return dict(index=image_refs[digest])
    def attr(seq,kind,indices=False):
        q=array.array('I' if indices else 'f',(x for item in seq for x in (item if not indices else (item,))))
        if sys.byteorder!='little':q.byteswap()
        a=dict(bufferView=view(q.tobytes(),34963 if indices else 34962),componentType=5125 if indices else 5126,count=len(seq),type=kind)
        if kind=='VEC3':
            a['min']=[min(v[i] for v in seq) for i in range(3)];a['max']=[max(v[i] for v in seq) for i in range(3)]
        d['accessors'].append(a);return len(d['accessors'])-1
    tri=0
    for name,(p,n,uv,i) in mesh.parts.items():
        color,rough,metal,mapname,two=materials[name]
        m=dict(name=name,doubleSided=two,pbrMetallicRoughness=dict(baseColorFactor=[*color,1],metallicFactor=metal,roughnessFactor=rough))
        if mapname:
            m['pbrMetallicRoughness']['baseColorTexture']=tex(maps[mapname]['Color'])
            m['normalTexture']={**tex(maps[mapname]['NormalGL']),'scale':.24}
        d['materials'].append(m)
        d['meshes'][0]['primitives'].append(dict(material=len(d['materials'])-1,indices=attr(i,'SCALAR',True),
                       attributes=dict(POSITION=attr(p,'VEC3'),NORMAL=attr(n,'VEC3'),TEXCOORD_0=attr(uv,'VEC2'))))
        tri+=len(i)//3
    if not 500<tri<235000:raise ValueError('TERRACE_TRIANGLE_BUDGET:'+str(tri))
    data.extend(b'\0'*(-len(data)%4));d['buffers']=[dict(byteLength=len(data))]
    js=json.dumps(d,separators=(',',':')).encode();js+=b' '*(-len(js)%4)
    payload=struct.pack('<4sII',b'glTF',2,28+len(js)+len(data))+struct.pack('<II',len(js),0x4E4F534A)+js+struct.pack('<II',len(data),0x004E4942)+data
    if len(payload)>8*1024**2:raise ValueError('TERRACE_GLB_BYTE_BUDGET')
    path.write_bytes(payload)
    return tri

def maps_from(owner):
    url=f'https://ambientcg.com/get?file={owner}_1K-JPG.zip'
    with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=22) as response:
        raw=response.read(12*1024**2+1)
    if len(raw)>12*1024**2:raise ValueError('AMBIENTCG_ZIP_BUDGET:'+owner)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        out={}
        for role in ('Color','NormalGL','Roughness'):
            f=z.getinfo(f'{owner}_1K-JPG_{role}.jpg')
            if f.file_size>5*1024**2:raise ValueError('AMBIENTCG_MAP_BUDGET')
            with Image.open(io.BytesIO(z.read(f))) as image:
                if min(image.size)<256 or max(image.size)>2048:
                    raise ValueError(f'AMBIENTCG_TEXTURE_SIZE:{owner}/{role}/{image.size}')
                output=io.BytesIO();image.convert('RGB').save(output,format='JPEG',quality=88,subsampling=0)
                out[role]=output.getvalue()
    return out

def reuse_maps(root):
    manifest=json.loads((root/'PROVENANCE.json').read_bytes())
    for name,entry in manifest['assets'].items():
        if h((root/name).read_bytes())!=entry['sha256']:raise ValueError('TERRACE_SOURCE_SHA:'+name)
    glb=(root/'terrace.glb').read_bytes()
    json_size=struct.unpack_from('<I',glb,12)[0];bin_start=28+json_size
    d=json.loads(glb[20:20+json_size]); materials={m['name']:m for m in d['materials']}
    def image(texture):
        i=d['textures'][texture['index']]['source']
        v=d['bufferViews'][d['images'][i]['bufferView']]
        a=bin_start+v.get('byteOffset',0)
        return glb[a:a+v['byteLength']]
    out={}
    for material,key in [('stone','Tiles074'),('lawn','Grass001'),('slats','WoodFloor051'),('wall','Concrete034')]:
        m=materials[material]
        out[key]={'Color':image(m['pbrMetallicRoughness']['baseColorTexture']),'NormalGL':image(m['normalTexture'])}
    return out,manifest

def build(dst,reuse=None):
    dst.mkdir(exist_ok=True)
    if reuse:maps,source_manifest=reuse_maps(reuse)
    else:maps={key:maps_from(key) for key in ('Tiles074','Grass001','WoodFloor051','Concrete034')}
    materials={
        'stone':((.63,.58,.49),.65,0,'Tiles074',False),
        'wall':((.84,.79,.69),.57,0,'Concrete034',False),
        'slats':((.53,.32,.19),.53,0,'WoodFloor051',False),
        'lawn':((.56,.74,.48),.96,0,'Grass001',False),
        'metal':((.035,.047,.050),.34,.78,None,False),
        'rail':((.041,.052,.054),.56,.37,None,False),
        'screen':((.18,.083,.036),.74,0,None,False),
        'backdrop':((.43,.59,.35),.98,0,'Grass001',False),
        'glass':((.14,.21,.27),.16,.58,None,False),
        'linen':((.80,.70,.53),.77,0,'Concrete034',False),
        'weave':((.105,.16,.14),.86,0,None,False),
        'gold':((.56,.28,.09),.28,.68,None,False),
        'leaf0':((.075,.16,.036),.68,0,None,True),
        'leaf1':((.13,.27,.054),.61,0,None,True),
        'leaf2':((.24,.34,.081),.73,0,None,True),
        'coral':((.86,.12,.205),.235,0,None,False),
        'orange':((.91,.26,.08),.25,0,None,False),
        'seam':((.86,.52,.33),.29,0,None,False),
        'ivory':((.87,.79,.57),.24,0,None,False),
    }
    m=Mesh(); box=m.box
    # Split the deck at the inner rim. No plane or terrain covers the water.
    box('stone',(0,3.47,-11.4),(26.4,.22,12.0),.022,2.1)
    box('stone',(0,3.47,8.6),(26.4,.22,3.0),.022,2.1)
    for g in (-1,1):
        box('stone',(g*9.35,3.47,.85),(8,.22,12.5),.022,2.1)
        box('wall',(g*5.32,3.50,.86),(.26,.24,12.55),.027,1.1)
        box('lawn',(g*12.3,3.60,1.0),(1.6,.06,9.5),.024,1.4)
    for z in (-5.35,7.10):
        box('wall',(0,3.50,z),(10.42,.24,.26),.027,1.1)
    # Recessed curtain glazing, limestone wings and layered cantilever.
    box('wall',(-2.55,3.68,-10.2),(14,.27,6.7),.030,1.1)
    box('wall',(-2.55,7.40,-10.2),(15.6,.38,7.3),.028,1.1)
    box('slats',(-2.55,7.18,-10.2),(14.8,.13,7.0),.015,1.6)
    box('wall',(-8.62,5.45,-10.2),(1.85,3.45,6.4),.042,1.1)
    box('wall',(4.05,5.45,-10.2),(1.,3.45,6.4),.041,1.1)
    box('slats',(-2.55,5.45,-13.41),(11,3.45,.21),.014,1.5)
    for i in range(8):
        x=-7.15+i*1.32
        box('glass',(x,5.44,-7.38),(1.27,3.19,.07),.015)
        box('metal',(x-.65,5.44,-7.31),(.052,3.22,.085),.01)
        box('metal',(x,4.20,-7.31),(1.32,.018,.084),.004)
    # Resolve the screen as broad, matte slats with a real backing.
    # Thin through-gaps showed repeated flashes of sky during the pan.
    box('screen',(4.95,5.43,-7.20),(2.6,3.51,.18),.012)
    for i in range(9):
        box('screen',(3.80+i*.288,5.43,-7.07),(.248,3.52,.106),.012)
    box('wall',(-4,7.94,-11.0),(9.2,.65,4.6),.025,1.1)
    box('glass',(-4.0,7.95,-8.675),(8.9,.44,.06),.01)
    for g in (-1,1):
        x=g*13.11
        box('rail',(x,4.44,-.35),(.086,.073,14.3),.012)
        for i in range(13):
            z=-7.23+i*1.14
            box('rail',(x,4.00,z),(.081,.91,.086),.011)
        for j in range(2):
            box('rail',(x,3.86+j*.28,-.35),(.053,.058,14.3),.008)
    # Modelled ground in world space. The deck and the landscape meet behind
    # the house; the opaque hills remain valid as reflection geometry.
    def terrain_y(x,z):
        depth=max(0,-z-17.35)
        ramp=1-math.exp(-depth/14)
        return 3.56+ramp*(.95+3.0*math.exp(-((x+22)/27)**2)
            +1.45*math.sin(x*.057+z*.039)+1.05*math.cos(z*.096-x*.041))
    def landscape(u,v):
        x=-72+144*u;z=-17.35-73*v
        y=terrain_y(x,z)
        n=norm((terrain_y(x-.2,z)-terrain_y(x+.2,z),.4,
                terrain_y(x,z-.2)-terrain_y(x,z+.2)))
        return (x,y,z),n,(x/3.5,-z/3.5)
    m.patch('backdrop',64,32,landscape)
    # Cover the entire side domain up to the hill mesh's X extent. A short
    # decorative shoulder ends abruptly and exposes the clear sky beneath
    # the back hill when viewed diagonally during the pullback.
    for g in (-1,1):
        box('backdrop',(g*43.65,3.445,-3.60),(61.0,.24,28.0),.010,3.5)
    box('backdrop',(0,3.445,28.24),(148.3,.24,36.6),.010,3.5)
    for x,z in ((6.9,-4.1),(8.6,-4.1),(10.3,-4.1),(-8.6,-3.35),(-10.15,-3.35)):
        box('metal',(x,3.84,z),(.88,.13,2.18),.035)
        box('linen',(x,3.96,z+.34),(.82,.135,1.24),.058,.61)
        box('linen',(x,4.16,z-.57),(.82,.13,.91),.055,.55,-.52)
        box('weave',(x,4.41,z-.88),(.57,.13,.23),.05)
        for t in (-.78,.78):
            box('metal',(x,3.70,z+t),(.77,.28,.055),.015)
    for x,z in ((7.76,-3.10),(9.44,-3.14),(-9.38,-2.31)):
        box('slats',(x,3.92,z),(.50,.056,.50),.024,.61)
        box('metal',(x,3.72,z),(.32,.37,.32),.029)
        box('weave',(x+.08,3.971,z),(.20,.039,.28),.019)
    for x in (-10,-6,6.5,10):
        box('metal',(x,3.77,-6.39),(.90,.44,.72),.057)
    rng=random.Random(7318)
    for x,z in ((-10,-6.39),(-6,-6.39),(6.5,-6.39),(10,-6.39),(-11.8,2.4),(11.8,1.5),(12.15,5.5),(-12.15,5.8)):
        for i in range(360):
            a=rng.random()*tau;b=rng.random()**.57
            radius=.65*b
            y=4.3-.43*b*b+(rng.random()-.5)*.49
            m.leaf('leaf'+str(rng.randrange(3)),(x+radius*math.cos(a),y,z+radius*math.sin(a)),
                   rng.uniform(.10,.23),rng.uniform(.043,.10),a+rng.uniform(-.55,.55),rng.uniform(-.55,.63))
    files={}
    files['terrace.glb']=glb(dst/'terrace.glb',m,materials,maps)
    if reuse:
        for name,entry in source_manifest['assets'].items():
            if name=='terrace.glb':continue
            (dst/name).symlink_to((reuse/name).resolve(strict=True))
            files[name]=entry['triangles']
    else:
        build_props(dst,maps,materials,files)
    manifest=dict(schema='solum.terrace_review_assets/v1',origin='original SOLUM scene/meshes; ambientCG maps',
                  licenses={**{key:f'https://ambientcg.com/a/{key} (CC0)' for key in maps},
                            'chair.glb':'Wayfair / Eric Chadwick, CC0; https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/SheenChair'},
                  assets={f.name:dict(bytes=f.stat().st_size,sha256=h(f.read_bytes()),triangles=files.get(f.name)) for f in sorted(dst.glob('*')) if f.suffix in ('.glb','.jpg')},
                  no_polyhaven=True)
    (dst/'PROVENANCE.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))

def build_props(dst,maps,materials,files):
    for i,color in enumerate(('coral','orange')):
        m=Mesh()
        m.torus(color,.63,.186,.144,vmin=.0,span=.51)
        m.torus('ivory' if i else color,.63,.186,.144,vmin=.51,span=.49)
        m.torus('seam',.819,.007,.006)
        m.torus('seam',.444,.005,.004)
        files[f'ring{i}.glb']=glb(dst/f'ring{i}.glb',m,materials,maps)
    for role,key in [('Color','diff'),('NormalGL','nor_gl'),('Roughness','rough')]:
        # Same surface in the renderer and depth-matched optical fallback.
        (dst/f'pool_{key}.jpg').write_bytes(maps['Tiles074'][role])
    chair='https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/SheenChair/glTF-Binary/SheenChair.glb'
    with urlopen(chair,timeout=22) as response:
        payload=response.read(5*1024**2+1)
    if len(payload)>5*1024**2 or payload[:4]!=b'glTF':raise ValueError('KHRONOS_CHAIR_FORMAT_OR_SIZE')
    (dst/'chair.glb').write_bytes(payload)
if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
