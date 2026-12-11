#!/usr/bin/env python3
"""Independent analytic flat-plane controls, NOT shader/runtime parity proof."""
import math

def main():
    checks=0
    for degrees in range(0,81):
        angle=math.radians(degrees)
        cos_air=math.cos(angle)
        cos_water=math.sqrt(1-(math.sin(angle)/1.333)**2)
        # Opaque sample depth along camera ray for a plane1m below surface.
        air_ray=1/cos_air
        normal_depth=air_ray*cos_air
        water_ray=normal_depth/cos_water
        assert math.isclose(water_ray*cos_water,1,abs_tol=1e-12)
        assert water_ray<=air_ray+1e-12
        # IOR1 control must project to the original opaque pixel.
        assert math.isclose(normal_depth/cos_air,air_ray,abs_tol=1e-12)
        checks+=3
    for t in (.85,.95,.98):
        coefficient=-math.log(t)
        assert math.isclose(math.exp(-coefficient),t,abs_tol=1e-12)
        checks+=1
    for absorb in (0,.02,.16,2):
        for scatter in (0,.025,.065,.5):
            for distance in (0,.001,.5,2,20):
                extinction=absorb+scatter
                transmittance=math.exp(-extinction*distance)
                amount=scatter*(1-transmittance)/extinction if extinction>0 else 0
                assert 0<=amount<=1 and 0<=transmittance<=1
                assert amount+transmittance<=1+1e-12
                if distance==0 or scatter==0:assert amount==0
                if absorb==0 and extinction>0:assert abs(amount+transmittance-1)<1e-12
                checks+=1
    for sigma in (0,.02,.16,2):
        for original in (0,.3,2):
            for traced in (0,.5,20):
                for confidence in (0,.1,.5,1):
                    path=(1-confidence)*original+confidence*traced
                    displayed=confidence*traced
                    tint=math.exp(-sigma*max(path-displayed,0))
                    assert abs(tint*math.exp(-sigma*displayed)-math.exp(-sigma*path))<1e-12
                    checks+=1
    # Counterexample to projected-depth fixed-point refinement at a grazing
    # shore. Camera(0,H),surface(S,0),flat bottom y=-depth; z points forward.
    H,S,depth=1.85,100,.1
    rz,ry=.75,-math.sqrt(1-.75**2)
    exact=depth/-ry
    def projected_depth_update(d):
        scene_z=(S+rz*d)*(H+depth)/(H-ry*d)
        return (scene_z-S)/rz
    eps=1e-6
    contraction=(projected_depth_update(exact+eps)-projected_depth_update(exact-eps))/(2*eps)
    assert abs(contraction)>10
    assert abs(projected_depth_update(exact+eps)-exact)>10*eps
    checks+=2
    # World-space heightfield Newton uses the bed's existing analytic gradient.
    # For planar beds it must recover the analytic answer independently of
    # the camera's grazing angle or depth-buffer projection.
    for depth in (.001,.01,.1,1,5):
        for slope in (-.09,0,.03,.09):
            for vertical in (-.3,-.5,-.75,-1):
                horizontal=math.sqrt(1-vertical*vertical)
                derivative=vertical-slope*horizontal
                expected=depth/-derivative
                distance=depth/max(-derivative,.001)
                for _ in range(2):
                    bed=-depth+slope*horizontal*distance
                    residual=vertical*distance-bed
                    distance=max(0,min(20,distance-residual/min(derivative,-.001)))
                assert abs(distance-min(20,expected))<1e-10
                if expected>20:
                    # Authored optical cap is not a proven bed hit. Shader's
                    # final residual check must reject this candidate.
                    residual=vertical*distance-(-depth+slope*horizontal*distance)
                    assert residual>.015
                checks+=1
    print(f'GRAZING_DEPTH_FIXED_POINT_NONCONTRACTIVE derivative={contraction:.3f}; world_bed_plane_controls_PASS')
    # Original air-ray coverage and validated refracted coverage are distinct.
    # If original sky is unavailable,never blend the ray endpoint into it.
    for original in (0,1):
        for confidence in (0,.1,.5,1):
            transmission=max(original,confidence)
            sample_weight=confidence if original else float(confidence>=1e-5)
            if original==0 and confidence>0:assert sample_weight==1
            if transmission==0:assert sample_weight==0
            for original_path in (0,.3,2):
                for traced in (0,.5,20):
                    source_path=original_path if original else traced
                    transport=(1-confidence)*source_path+confidence*traced
                    displayed=traced*sample_weight
                    for sigma in (0,.02,.16,2):
                        tint=math.exp(-sigma*max(transport-displayed,0))
                        assert abs(tint*math.exp(-sigma*displayed)-math.exp(-sigma*transport))<1e-12
                        checks+=1
    # Concrete grazing plane:the unrefracted line never reaches the descending
    # bed,but refraction does. Known bed must not be gated by original depth.
    camera_height,range_z,bed_depth=1.85,150,1.5
    along_bed_slope=-.0225
    air_y=-camera_height/range_z
    assert air_y-along_bed_slope>0 # gap grows:no air-ray/bed intersection
    water_y=-math.sqrt(1-(1/1.333)**2);water_z=1/1.333
    derivative=water_y-along_bed_slope*water_z
    hit=bed_depth/-derivative
    assert derivative<0 and 0<hit<20
    checks+=2
    print('GRAZING_SKY_ORIGINAL_WITH_VALID_REFRACTED_BED_CONTROL_PASS')
    # Projective depth is affine over a triangle;interpolate BEFORE inversion.
    # Nearest screen-depth lookup amplifies a fraction-of-texel offset at range.
    for i in range(1,100):
        x=i/101;y=(i*17%99+1)/101
        c,a,b=.0002,.000001,.00002
        values=(c,c+a,c+b,c+a+b)
        interpolated=(1-y)*((1-x)*values[0]+x*values[1])+y*((1-x)*values[2]+x*values[3])
        expected=c+a*x+b*y
        assert abs(interpolated-expected)<1e-15
        assert abs(-.1/interpolated-(-.1/expected))<1e-9
        checks+=1
    expected=.0002+.000001*.37+.00002*.63
    nearest=.00022
    assert abs(-.1/nearest-(-.1/expected))>10
    assert min(.0002,.00021,.00022,0)==0 # missing corner must reject,not be invented
    checks+=2
    print('PROJECTIVE_BILINEAR_DEPTH_CONTROL_PASS; no_missing_corner_invention')
    # Same object ray traverses terrain that rises toward its opaque hit.
    # Comparing with bed under the entry falsely calls the uphill bed an
    # object; evaluating the actual opaque position distinguishes both.
    entry_y=0
    for entry_depth in (1,4,16):
        for slope in (.25,.5,1):
            x_hit=(entry_depth-.25)/slope
            hit_bed=-entry_depth+slope*x_hit
            assert entry_y-hit_bed+.15<entry_depth
            for clearance in (0,.002,.1,.4):
                y_hit=hit_bed+clearance
                assert (abs(y_hit-hit_bed)<.03)==(clearance<.03)
                checks+=1
    print('OPAQUE_HIT_WORLD_BED_CLASSIFICATION_CONTROL_PASS')
    for energy in (0,.02,.1,.5,.9,1):
        single=1-energy
        thin=(1-energy)/(1+energy)
        assert 0<=thin<=single<=1
        for absorb in (0,.02,.16,2):
            for scatter in (0,.025,.065):
                for distance in (0,.01,1,20):
                    sigma=absorb+scatter
                    T=math.exp(-sigma*distance)
                    S=scatter*(1-T)/sigma if sigma else 0
                    assert energy+single*(T+S)<=1+1e-12
                    checks+=1
    def water_lod(path,camera_distance,r=.35):
        ratio=max(path*.75/camera_distance,.00001)
        return max(0,(2*math.log2(r)+7.5+math.log2(ratio))*.8614)
    assert water_lod(0,100)==0
    assert water_lod(3,100)==0
    assert water_lod(20,10)>water_lod(3,100)
    for path in (.01,.1,1,3,20):
        assert water_lod(path,100)<=water_lod(path,10)
        checks+=1
    print('SINGLE_LAYER_ENERGY_AND_PATH_SCALED_FOOTPRINT_CONTROLS_PASS')
    # Screen-depth fixed point alternates between object and background.
    # The final endpoint must be coherent, not just two positive iterates.
    def endpoint_confidence(surface_z,expected_z,depths):
        tolerance=.025+.002*abs(expected_z)
        if max(depths)>surface_z-.002:return 0
        deviation=max(abs(z-expected_z) for z in depths)
        u=min(1,max(0,(deviation-tolerance)/tolerance))
        return 1-u*u*(3-2*u)
    assert endpoint_confidence(-16,-16.6,(-16.6,-16.61))==1
    assert endpoint_confidence(-16,-16.6,(-16.7,-16.9))==0
    assert endpoint_confidence(-16,-16.6,(-16.6,-15.9))==0
    # A slope crossing inside the available tile is recoverable even if the
    # Newton guess is outside. No sign change means no terrain hit to colour.
    for initial in (.1,1,8,20):
        for slope in (.35,.65,1.1):
            height_gap=lambda s:initial-slope*s+.002*s*s
            lo,hi=0.,64.
            g_lo,g_hi=height_gap(lo),height_gap(hi)
            assert g_lo>0
            if g_hi>=0:
                # This family is strictly descending over [0,64], so a
                # positive endpoint really has no bracket in this budget.
                assert -.35+.004*hi<0 and min(height_gap(i) for i in range(65))>=0
                checks+=1
                continue
            for _ in range(8):
                mid=(lo+hi)*.5
                g_mid=height_gap(mid)
                if g_mid>0:lo,g_lo=mid,g_mid
                else:hi,g_hi=mid,g_mid
            hit=lo+(hi-lo)*g_lo/(g_lo-g_hi)
            assert lo<=hit<=hi and abs(height_gap(hit))<.03
            checks+=1
    for i in range(11):
        d=.006*i
        u=min(1,d/.06);film=u*u*(3-2*u)
        assert 0<=film<=1
        if i==0:assert film==0
        if i==10:assert math.isclose(film,1)
        checks+=1
    checks+=3
    print('OPTICS_REPAIR_ENDPOINT_BRACKET_AND_SHORE_LIMIT_CONTROLS_PASS')
    # Single weighted receiver partition. A rejected displaced ray cannot
    # leave both full-strength bed and original foreground on screen.
    for hit in (0,.2,.5,.9,1):
        for known_bed in (0,.25,.75,1):
            bed_weight=known_bed*(1-hit)
            original=max(0,1-hit-bed_weight)
            assert math.isclose(hit+bed_weight+original,1)
            if known_bed==1:assert original==0
            if known_bed==0:assert original==1-hit
            checks+=1
    print('OBJECT_SOURCE_RECEIVER_PARTITION_CONTROLS_PASS')
    # A screen depth sign flip is not itself an intersection: if the depth
    # jumps to a different foreground receiver, shrinking the bracket still
    # leaves a large positive endpoint residual. A continuous face closes.
    for first_hit in (.1,.6,1.3,2.1):
        end=3.
        for gap in (lambda t:t-first_hit,
                    lambda t:-1. if t<first_hit else .65):
            old=0.;old_gap=gap(old);residual=None
            for j in range(1,13):
                new=end*j/12;new_gap=gap(new)
                if old_gap<0<=new_gap:
                    lo,hi=old,new
                    for _ in range(4):
                        mid=(lo+hi)*.5
                        if gap(mid)<0:lo=mid
                        else:hi=mid
                    residual=gap(hi)
                    break
                old,old_gap=new,new_gap
            assert residual is not None
            if gap(end)>.65: assert residual<.06
            else: assert residual==.65
            checks+=1
    print('OBJECT_RAY_DEPTH_CROSSING_CONTROL_PASS_NOT_HIDDEN_LAYER_PROOF')
    # The grazing film changes shading only. Under any permitted footprint
    # the source owns zero depth, the full interface owns the outer endpoint,
    # and no scene object is handed to the terrain branch.
    for derivative in (0.,.01,.04,.07,.13,1.):
        band=min(.19,max(.085,2*derivative))
        last=-1.
        for step in range(13):
            u=min(1,step/12)
            weight=u*u*(3-2*u)
            assert 0<=weight<=1 and last<=weight and .085<=band<=.19
            if not step: assert weight==0
            if step==12: assert weight==1
            last=weight
            checks+=1
    # The dedicated target's transparent black neighbours contribute zero
    # energy, not a second multiplier after receiver validation.
    for coverage in (.01,.49,.5,.51,.65,.8,.99,1.):
        for radiance in (.04,.6,4.):
            u=max(0,min(1,(coverage-.5)/.49))
            weight=u*u*(3-2*u)
            recovered=radiance*coverage/max(coverage,.5)*weight
            assert math.isclose(recovered,radiance*weight) and 0<=recovered<=radiance
            checks+=1
    print('POND_WET_EDGE_CONTINUITY_AND_BED_COVERAGE_PASS')
    print(f'OPTICS_ANALYTIC_PASS checks={checks}; not GPU/visual acceptance')

if __name__=='__main__':main()
