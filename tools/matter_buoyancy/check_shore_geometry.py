#!/usr/bin/env python3
"""Historical mismatch and current shared-grid bound;not GPU parity/acceptance."""
import json
import math
from array import array


def shore(z):
    return -16+3*math.sin(z*.025)+1.8*math.sin(z*.053)


def authored(x,z):
    d=x-shore(z)
    return -(max(d,0)*.09+min(d,0)*.06)


def authored_open_shelf(x,z):
    def smooth(t):
        t=max(0,min(1,t))
        return t*t*(3-2*t)
    return authored(x,z)-64*(1-(1-smooth((x-28)/100))*(1-smooth((-z-110)/390)))


def bed(x,z):
    u=max(0,min(255,(x+64)/192*255))
    v=max(0,min(255,(z+500)/900*255))
    i=min(int(u),254);j=min(int(v),254);a=u-i;b=v-j
    h=lambda ix,iz:authored(-64+ix*192/255,-500+iz*900/255)
    return ((1-b)*((1-a)*h(i,j)+a*h(i+1,j))+
            b*((1-a)*h(i,j+1)+a*h(i+1,j+1)))


def vertex(x,z):
    along=2*z/64-1;cross=2*x/64-1
    pz=20+math.copysign(math.expm1(5.5*abs(along))/math.expm1(5.5),along)*(520 if along<0 else 380)
    d=math.copysign(math.expm1(5*abs(cross))/math.expm1(5),cross)*(120 if cross<0 else 180)
    px=shore(pz)+d
    return px,bed(px,pz),pz


def main():
    errors=[];near=[];camera_near=[];worst=None
    # Real indices a,b,a+1 and a+1,b,b+1,not bilinear mesh interpolation.
    for z in range(64):
        for x in range(28,37):
            a=vertex(x,z);b=vertex(x,z+1);c=vertex(x+1,z);d=vertex(x+1,z+1)
            for tri in ((a,b,c),(c,b,d)):
                for weights in ((1/3,1/3,1/3),(.8,.1,.1),(.1,.8,.1),(.1,.1,.8)):
                    p=[sum(w*v[k] for w,v in zip(weights,tri)) for k in range(3)]
                    delta=p[1]-bed(p[0],p[2]);errors.append(abs(delta))
                    if abs(p[0]-shore(p[2]))<2:
                        near.append(abs(delta))
                        if -30<=p[2]<=50:camera_near.append(abs(delta))
                        if worst is None or abs(delta)>abs(worst['mesh_minus_bed_m']):
                            worst={'position_xz':p[::2],'mesh_minus_bed_m':delta}
    assert all(math.isfinite(v) for v in errors)
    print(json.dumps({'scope':'HISTORICAL_64_EXPONENTIAL_SHORE_VS_256_BILINEAR_BED',
        'samples':len(errors),'maximum_m':max(errors),'near_shore_samples':len(near),
        'near_shore_maximum_m':max(near),'worst_near_shore':worst,
        'camera_near_shore_maximum_m':max(camera_near),
        'verdict':'QUANTIFIED_NOT_GPU_PROOF_NOT_FIXED'},indent=2))
    # Current rendered vertices are the native R32F data nodes. For each cell,
    # h(u,v)=a+b*u+c*v+d*u*v. The two rendered affine triangles differ from
    # this bilinear patch by at most |d|/4,attained at the shared diagonal.
    heights=array('f',(authored(-64+x*192/255,-500+z*900/255)
                       for z in range(256) for x in range(256)))
    bound=0
    for z in range(255):
        for x in range(255):
            a=z*256+x
            mixed=heights[a+257]-heights[a+1]-heights[a+256]+heights[a]
            bound=max(bound,abs(mixed)/4)
    assert 256*256-1==65535 # valid maximum unsigned16 index
    assert bound+.00002<.03 # numerical coordinate budget included
    print(json.dumps({'scope':'CURRENT_NATIVE_GRID_RENDER_TRIANGLES',
        'cells':255*255,'vertices':256*256,'triangles':2*255*255,
        'exact_bilinear_triangle_bound_m':bound,'numeric_margin_m':.00002,
        'validation_tolerance_m':.03,
        'verdict':'SHARED_GRID_HEIGHT_BOUND_PASS_NOT_GPU_PROOF'},indent=2))
    # The visible seaward boundaries end optically deep, not in clear sand.
    shelf=array('f',(authored_open_shelf(-64+x*192/255,-500+z*900/255)
                     for z in range(256) for x in range(256)))
    edge_depth=min(-max(shelf[:256]),-max(shelf[255::256]))
    edge_transmission=math.exp(-.085203*min(edge_depth-.65,64))
    shelf_bound=max(abs(shelf[i+257]-shelf[i+1]-shelf[i+256]+shelf[i])/4
                    for j in range(255) for i in range(j*256,j*256+255))
    assert edge_transmission<.01 and shelf_bound+.00002<.03
    assert all(authored(x,z)==authored_open_shelf(x,z)
               for x in range(-16,29) for z in range(-110,31))
    print(json.dumps({'scope':'OPEN_OCEAN_SHELF_FIXTURE',
        'minimum_visible_edge_depth_m':edge_depth,
        'worst_edge_transmittance_with_wave_margin':edge_transmission,
        'bilinear_triangle_bound_m':shelf_bound,
        'local_bed_unchanged':True,'verdict':'ANALYTIC_PASS_NOT_VISUAL_PROOF'},indent=2))


if __name__=='__main__':main()
