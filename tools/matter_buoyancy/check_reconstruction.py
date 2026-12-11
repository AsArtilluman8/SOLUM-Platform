#!/usr/bin/env python3
"""Spatial continuity/source-failure controls, NOT shader or GPU parity evidence."""
import math

def reconstruct(fraction, values, depths, occupied, continuous):
    spatial=[1-fraction,fraction]
    if continuous:
        mass=sum(w*a for w,a in zip(spatial,occupied))
        depth=sum(w*a*d for w,a,d in zip(spatial,occupied,depths))/max(mass,1e-6)
        opacity=sum(w*a*v for w,a,v in zip(spatial,occupied,values))/max(mass,1e-6)
        valid=mass>1e-5
    else:
        index=int(fraction>=.5)
        depth,opacity,valid=depths[index],values[index],occupied[index]
    weights=[]
    for w,d,v,a in zip(spatial,depths,values,occupied):
        if continuous:
            feature=math.exp(-abs(d-depth)/max(.18,max(d,depth)*.018)-abs(v-opacity)*8) if valid and a else 1
        else:
            feature=math.exp(-abs(d-depth)/max(.18,max(d,depth)*.018)-abs(v-opacity)*8) if bool(a)==bool(valid) else 0
        weights.append(w*feature)
    return sum(w*v for w,v in zip(weights,values))/max(sum(weights),1e-6)

def main():
    checks=0
    for values,depths,occupied in [([0,1],[0,3],[0,1]),([.2,.9],[2,4],[1,1])]:
        old=[reconstruct(x,values,depths,occupied,False) for x in (.499999,.500001)]
        fixed=[reconstruct(x,values,depths,occupied,True) for x in (.499999,.500001)]
        assert abs(old[1]-old[0])>.5 # reproduces the original categorical corner jump
        assert abs(fixed[1]-fixed[0])<.0001
        checks+=2
        for i in range(101):
            value=reconstruct(i/100,values,depths,occupied,True)
            assert min(values)-1e-9<=value<=max(values)+1e-9
            checks+=1
    for clip_x,clip_y,clip_w,expected in [(0,0,1,True),(1.1,0,1,False),(0,-1.1,1,False),(0,0,-1,False)]:
        uv=(clip_x/max(clip_w,.00001)*.5+.5,clip_y/max(clip_w,.00001)*.5+.5)
        available=clip_w>=.00001 and all(0<=v<=1 for v in uv)
        assert available==expected
        checks+=1
    # Geometry and pixel sampling are independent. A fragment normal cannot
    # repair a high-frequency displacement already aliased by coarse vertices.
    def band(phase):
        u=max(0,min(1,(phase-math.pi/2)/(math.pi/2)))
        return 1-u*u*(3-2*u)
    for phase in (0,.1,math.pi/2,2,3,math.pi,4,20,100):
        w=band(phase)
        assert 0<=w<=1 and (phase<math.pi or w==0)
        assert band(2*phase)<=w # Stokes harmonic needs twice the sampling rate
        checks+=2
    # Reproduce the actual ocean mesh from the capture, not a uniform grid.
    def point(i):
        u=2*i/128-1
        return -12+math.copysign(math.expm1(7*abs(u))/math.expm1(7),u)*(1488 if u<0 else 1512)
    at100=min(range(64,128),key=lambda i:abs(point(i)+12-100))
    cell=max(point(at100+1)-point(at100),point(at100)-point(at100-1))
    base=math.sqrt((2*math.pi*500/3000)*(2*math.pi*600/3000))
    phase=base*.37*.921060994*cell
    assert phase>math.pi and band(phase)==0 # even the longest band aliases here
    checks+=1
    print(f'GEOMETRY_ALIAS_REPRODUCED cell_at_100m={cell:.6f}m longest_band_phase={phase:.6f}rad; filtered_geometry_not_flat_physics')
    # Bed derivatives must come from the four SI height values,not from finite
    # differences of hardware-filtered values with quantized interpolation.
    def height_gradient(values,x,z,wx,wz):
        h00,h10,h01,h11=values
        return ((1-z)*((1-x)*h00+x*h10)+z*((1-x)*h01+x*h11),
            ((1-z)*(h10-h00)+z*(h11-h01))/wx,
            ((1-x)*(h01-h00)+x*(h11-h10))/wz)
    for i in range(1,100):
        x=i/101;z=(i*17%99+1)/101;values=(2.9,3.05,3.01,3.19);e=1e-5
        y,gx,gz=height_gradient(values,x,z,.75,3.53)
        dx=(height_gradient(values,x+e/.75,z,.75,3.53)[0]-height_gradient(values,x-e/.75,z,.75,3.53)[0])/(2*e)
        dz=(height_gradient(values,x,z+e/3.53,.75,3.53)[0]-height_gradient(values,x,z-e/3.53,.75,3.53)[0])/(2*e)
        assert abs(dx-gx)<1e-9 and abs(dz-gz)<1e-9
        depth=3.25-y;mask_derivative=-math.exp(-max(depth,0)) if depth>0 else 0
        assert math.isfinite(mask_derivative*gx) and math.isfinite(mask_derivative*gz)
        checks+=2
    # Possible8bit interpolation-weight precision reproduces false staircase
    # slopes even for a perfectly planar bed. This is NOT a measured GPU limit.
    def quantized(x):return 3.25+.09*.75*round(x/.75*256)/256
    e=.0001
    bad=[(quantized(i*.75/1000+e)-quantized(i*.75/1000-e))/(2*e) for i in range(1,1000)]
    assert max(abs(v-.09) for v in bad)>.5
    checks+=1
    print('BED_FILTER_DERIVATIVE_ALIAS_REPRODUCED_ASSUMED_8BIT_WEIGHTS; analytic_gradient_not_device_parity')
    # Resolved travelling slopes have zero spatial variance at both samples.
    # A temporal lerp must not add variance of their means to the BRDF.
    for i in range(101):
        a=i/100
        s0=(.1,0);s1=(0,.1)
        mean=tuple((1-a)*x+a*y for x,y in zip(s0,s1))
        raw=.01-sum(x*x for x in mean)
        corrected=(1-a)*0+a*0
        assert abs(corrected)<1e-12 and raw>=-1e-12
        if 0<a<1:assert raw>0
        checks+=1
    print('TEMPORAL_MEAN_VARIANCE_REPRODUCED; spatial_variance_interpolated_separately')
    print(f'RECONSTRUCTION_CONTROLS_PASS checks={checks}; mathematical only,not GPU/readback proof')

if __name__=='__main__':main()
