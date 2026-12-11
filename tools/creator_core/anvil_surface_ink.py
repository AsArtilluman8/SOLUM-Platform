"""Author etched/ink marks in a bounded color-only head atlas, not a mesh."""
import math

import numpy as np
from PIL import Image, ImageDraw


def face_anchor(pixel, size, projection, skin, seed):
    uv=np.array(seed,dtype=float); want=np.array(pixel,dtype=float)
    def screen(xy):
        z=skin([xy])[0]
        if z is None: raise ValueError('ANVIL_INK_OUTSIDE_BOUND_SUPPORT')
        return np.array(projection((*xy,z)))*size
    for _ in range(14):
        current=screen(uv); error=want-current
        if np.linalg.norm(error)<.035: return uv
        jac=np.column_stack([(screen(uv+d*.0005)-current)/.0005 for d in np.eye(2)])
        change=np.linalg.solve(jac,error)
        length=np.linalg.norm(change)
        if not np.isfinite(length) or length>.18:raise ValueError('ANVIL_INK_INVERSE_STEP_RANGE')
        uv+=change*min(1.,.027/max(length,1.e-12))
    raise ValueError('ANVIL_INK_INVERSE_NOT_CONVERGED')


def bake_ink(mesh,skin,view,extent,strokes,seed,*,size=256):
    """Return ordered triangle-corner UVs and color patch for one native head.

    Front gets a common XY chart. Other triangles sample a neutral tile from
    their dominant geometric plane, so no mark wraps onto the back of the head.
    An explicit oriented mesh is required; this is not an arbitrary UV unwrap.
    """
    vertices=np.asarray(mesh['points'],dtype=float); triangles=np.asarray(mesh['triangles'])[:,:3]
    lo=vertices.min(0); span=np.ptp(vertices,axis=0)
    if size not in (128,256) or len(strokes)>8 or any(s<=.02 for s in span):
        raise ValueError('ANVIL_INK_ATLAS_BUDGET')
    def facial(xy):
        x,y=(xy-lo[:2])/span[:2]
        return .015+.64*x,.016+.966*(1-y)
    mark_image=Image.new('RGB',(size*2,size*2),(175,175,175)); draw=ImageDraw.Draw(mark_image)
    marks=[]
    for stroke in strokes:
        pts=stroke['points_px']
        if not 2<=len(pts)<=16 or not 1.0<=stroke['width_px']<=8.:
            raise ValueError('ANVIL_INK_STROKE_BUDGET')
        world=[face_anchor(p,extent,view,skin,seed) for p in pts]; chart=[facial(p) for p in world]
        authored=[tuple(a*size*2 for a in p) for p in chart]
        width=max(2,round(stroke['width_px']*size*2*.64/(.60*extent[0])))
        draw.line(authored,fill=(34,24,30),width=width,joint='curve')
        marks.append(dict(points_px=pts,width_px=stroke['width_px'],model_xy_m=[p.tolist() for p in world],uv=chart))
    image=mark_image.resize((size,size),Image.Resampling.LANCZOS)
    pixels=np.asarray(image); ink=int(np.count_nonzero(pixels[:,:,0]<100))
    if not 15<=ink<=size*size//16 or np.any(pixels[:,math.ceil(.67*size):,:]!=175):
        raise ValueError('ANVIL_INK_ATLAS_MASK_NOT_ISOLATED')
    corner=[]; face_count=0
    for tri in triangles:
        points=vertices[tri]; cross=np.cross(points[1]-points[0],points[2]-points[0]); norm=np.linalg.norm(cross)
        if norm<=1.e-12: raise ValueError('ANVIL_INK_DEGENERATE_SOURCE')
        if cross[2]>.18*norm and points[:,2].mean()>.045:
            corner.extend(facial(v[:2]) for v in points);face_count+=1
        else:
            axis=int(np.argmax(np.abs(cross)));i,j=((1,2),(0,2),(0,1))[axis]
            corner.extend((.72+.23*(v[i]-lo[i])/span[i],.09+.82*(v[j]-lo[j])/span[j]) for v in points)
    if not face_count:raise ValueError('ANVIL_INK_NO_FRONT_UV_FACES')
    return corner,dict(size=size,baseColorSrgb=image.tobytes().hex(),
             metallicRoughnessLinear=(bytes((255,204,0))*size*size).hex(),
             normalLinear=(bytes((128,128,255))*size*size).hex()),dict(strokes=marks,ink_texels=ink,front_faces=face_count,
             material_role='BASE_COLOR_ONLY_NO_HEIGHT_OR_NORMAL_PERTURBATION')
