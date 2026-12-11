"""Point-to-triangle witnesses on existing native-cooked meshes, for cold review.

Unsigned distance is exact for each submitted vertex and triangulated surface.
Nearest-face orientation is diagnostic only, never a solid penetration test.
"""

import numpy as np


class TriangleWitness:
    def __init__(self, points, triangles):
        pts=np.asarray(points,dtype=float)
        ids=np.asarray(triangles,dtype=int)[:,:3]
        if pts.ndim!=2 or pts.shape[1]!=3 or not len(ids) or ids.min()<0 or ids.max()>=len(pts):
            raise ValueError('ANVIL_SURFACE_WITNESS_INPUT')
        self.tris=pts[ids]
        self.a,self.b,self.c=self.tris.transpose(1,0,2)
        self.ab=self.b-self.a; self.ac=self.c-self.a
        normal=np.cross(self.ab,self.ac)
        size=np.linalg.norm(normal,axis=-1)
        if np.any(size<=1.e-11):
            raise ValueError('ANVIL_SURFACE_WITNESS_ZERO_AREA')
        self.n=normal/size[:,None]
        self.ab2=np.sum(self.ab**2,axis=-1)
        self.ac2=np.sum(self.ac**2,axis=-1)
        self.cross_dot=np.sum(self.ab*self.ac,axis=-1)
        self.denom=size**2

    def closest(self,p):
        delta=p-self.a
        plane=np.sum(delta*self.n,axis=-1)
        app=np.sum(delta*self.ab,axis=-1)
        bpp=np.sum(delta*self.ac,axis=-1)
        u=(self.ac2*app-self.cross_dot*bpp)/self.denom
        v=(self.ab2*bpp-self.cross_dot*app)/self.denom
        inside=(u>=0.)&(v>=0.)&(u+v<=1.)
        best=np.where(inside,plane**2,np.inf)
        where=p-plane[:,None]*self.n
        for start,end in ((self.a,self.b),(self.b,self.c),(self.c,self.a)):
            edge=end-start
            t=np.clip(np.sum((p-start)*edge,axis=-1)/np.sum(edge**2,axis=-1),0.,1.)
            candidate=start+edge*t[:,None]
            dsq=np.sum((candidate-p)**2,axis=-1)
            keep=dsq<best
            best=np.where(keep,dsq,best)
            where=np.where(keep[:,None],candidate,where)
        i=int(np.argmin(best))
        return {'distance_m':float(np.sqrt(best[i])),'triangle':i,'point_m':where[i].tolist(),
                'vertex_m':p.tolist(),'face_normal':self.n[i].tolist(),
                'nearest_face_side_m':float(np.dot(p-where[i],self.n[i]))}


def witnesses_for(points, named_surfaces):
    result=[]
    for p in points:
        nearest=min((dict(surface=name,**mesh.closest(p)) for name,mesh in named_surfaces.items()),
                    key=lambda x:x['distance_m'])
        result.append(nearest)
    if not result:
        raise ValueError('ANVIL_SURFACE_WITNESS_EMPTY_SAMPLE')
    return sorted(result,key=lambda x:x['distance_m'])


def self_test():
    t=TriangleWitness([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],[[0,1,2,0]])
    for p,expected in (([.2,.2,.3],.3),([.5,-.4,0.],.4),([-3.,-4.,0.],5.)):
        assert abs(t.closest(np.array(p))['distance_m']-expected)<1.e-12


if __name__=='__main__':
    self_test()
