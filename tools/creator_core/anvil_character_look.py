"""Cold color/roughness/normal atlas recipes on the connected character."""
import math

import numpy as np
from PIL import Image, ImageDraw

from check_anvil_portrait_face import eye_map
from check_anvil_portrait_face import front_field


def rgb8(a):
    return np.uint8(np.round(np.clip(a,0.,255.))).tobytes().hex()


def recipe(size,color,roughness,normal=None):
    rm=np.zeros((size,size,3)); rm[...,0]=255.; rm[...,1]=roughness
    return dict(size=size,baseColorSrgb=rgb8(color),metallicRoughnessLinear=rgb8(rm),
                normalLinear=(bytes((128,128,255))*size*size).hex() if normal is None else rgb8(normal))


def chart(mesh,mode,front):
    """Split projection islands at cooked triangle corners with stable order."""
    v=np.asarray(mesh['points']); lo=v.min(0); dx=np.ptp(v,axis=0); coordinates=[]
    for a,b,c,*_ in mesh['triangles']:
        t=v[[a,b,c]]
        cross=np.cross(t[1]-t[0],t[2]-t[0])
        if np.linalg.norm(cross)<1.e-12:raise ValueError('ANVIL_LOOK_MESH_DEGENERATE')
        uv=front(t,cross)
        if uv is None:
            idx=int(np.argmax(np.abs(cross)))
            i,j=((1,2),(0,2),(0,1))[idx]
            st=(t[:,[i,j]]-lo[[i,j]])/dx[[i,j]]
            c0,c1,w,h=mode
            uv=st*[w,h]+[c0,c1]
        coordinates.extend(uv)
    return coordinates


def visible_lip_seam(body,m):
    origin=m['mouth'][1]
    field=front_field(body)
    base=np.linspace(origin-.048,origin-.018,31)
    levels=[]
    for y in base:
        bands=field([(0.,y+d) for d in (-.005,0.,.005)])
        levels.append(min(bands[0],bands[2])-bands[1] if all(z is not None for z in bands) else -1.)
    i=int(np.argmax(levels))
    if not 0<i<len(base)-1 or levels[i]<.00045:
        raise ValueError('ANVIL_LOOK_LIP_SEAM_UNVERIFIED')
    return float(base[i]),float(levels[i])


def skin(body,m):
    size=256; base=np.array([196.,147.,123.]); eye=m['l-eye']; mouth=m['mouth']
    bounds=(-.113,.113,mouth[1]-.070,eye[1]+.118)
    X0,X1,Y0,Y1=bounds
    def uv(x,y): return .016+.66*(x-X0)/(X1-X0),.018+.962*(Y1-y)/(Y1-Y0)
    v,u=np.indices((size,size),dtype=float)
    x=X0+((u+.5)/size-.016)/.66*(X1-X0); y=Y1-((v+.5)/size-.018)/.962*(Y1-Y0)
    face=u<.687*size
    rng=np.random.default_rng(714)
    noise=rng.normal(0.,.68,(size,size))
    # Very low amplitude skin tonal/roughness breaks; no fabricated pores in geometry.
    grain=.85*np.sin(u*.41+v*.75)+.55*np.sin(v*1.33-u*.24)+.56*noise
    cheek=np.exp(-((np.abs(x)-eye[0]-.017)/.027)**2-((y-eye[1]+.033)/.019)**2)*face
    lid=np.exp(-((np.abs(x)-eye[0])/.023)**2-((y-eye[1]-.015)/.009)**2)*face
    # A soft tint follows the actual lips; depth remains native geometry.
    mouth_y,seam_relief=visible_lip_seam(body,m)
    envelope=np.maximum(0.,1.-(x/.026)**2)
    tint=np.clip((envelope*1.35-((y-mouth_y)/.0105)**2)*1.75,0.,1.)*face
    seam=np.exp(-((y-mouth_y)/.00135)**2)*(envelope**2)*tint
    color=base+grain[...,None]+cheek[...,None]*[17,-11,-8]+lid[...,None]*[-26,-20,-12]+tint[...,None]*[-41,-66,-50]+seam[...,None]*[-21,-24,-23]
    f=Image.frombytes('RGB',(size,size),bytes.fromhex(rgb8(color))).resize((2*size,2*size),Image.Resampling.BILINEAR)
    draw=ImageDraw.Draw(f)
    def stroke(knots,color,width):
        draw.line([tuple(q*2*size for q in uv(a,b)) for a,b in knots],fill=color,width=width,joint='curve')
    for s in (-1,1):
        stroke([(s*(eye[0]+d),eye[1]+h) for d,h in
                ((-.020,.022),(-.012,.027),(.001,.029),(.013,.026),(.022,.022))],(60,36,35),3)
    side_x=eye[0]+.022; y0=eye[1]-.031
    stroke([(side_x-.005,y0+.002),(side_x+.010,y0+.009),(side_x+.004,y0-.010),(side_x-.005,y0+.002)],
           (60,32,40),3)
    stroke([(side_x-.001,y0-.002),(side_x+.007,y0+.003)],(60,32,40),2)
    a=np.asarray(f.resize((size,size),Image.Resampling.LANCZOS))
    if np.mean(a)<65: raise ValueError('ANVIL_LOOK_NO_SKIN_ATLAS')
    def patch(t,n):
        if n[2]>.18*np.linalg.norm(n) and t[:,1].min()>Y0 and t[:,1].max()<Y1 and np.abs(t[:,0]).max()<X1 and t[:,2].mean()>.055:
            return np.column_stack(uv(t[:,0],t[:,1]))
    corner=chart(body,(.704,.04,.26,.89),patch)
    return corner,recipe(size,a,132.+1.4*grain-14*tint),dict(lip_seam_y_m=mouth_y,
        mouth_marker_y_m=mouth[1],valley_witness_m=seam_relief)


def eyes(mesh):
    matrix=np.asarray(mesh['points'])
    def patch(t,n):
        if n[2]<.10*np.linalg.norm(n): return
        part=matrix[(matrix[:,0]>0)==(t[:,0].mean()>0)]
        ctr=(part.min(0)+part.max(0))*.5
        return .5+(t[:,:2]-ctr[:2])*[1.,-1.]/[.043,.042]
    return chart(mesh,(.022,.05,.16,.28),patch),eye_map(.021,.020,(.0028,.001),True,iris_radius=.0067)


def fibers(mesh):
    pts=np.asarray(mesh['points']); hi=np.ptp(pts,axis=0); lo=pts.min(0)
    def patch(t,n):
        if abs(n[2])<.11*np.linalg.norm(n):return
        q=(t-lo)/hi
        return np.column_stack((q[:,0]+.12*(1-q[:,1]),1-q[:,1]))
    return chart(mesh,(.01,.04,.83,.91),patch)
