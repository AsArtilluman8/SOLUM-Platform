#include "../../apps/engine/src/main/cpp/matter/SolumMatterFluid.h"
#include <iostream>
using namespace solum::matter;
namespace shader_precision {
#define SOLUM_WET_INLINE inline
#define SOLUM_WET_REAL float
#define SOLUM_WET_OUT float&
#include "../../apps/engine/src/main/cpp/matter/SolumWaterWetDepth.inc"
#undef SOLUM_WET_OUT
#undef SOLUM_WET_REAL
#undef SOLUM_WET_INLINE
}
int main(){
    int checks=0;auto check=[&](bool v,const char* s){if(!v)throw std::runtime_error(s);++checks;};
    FluidPlane p{2,1000,.5f,.05f};FluidSurface s{true,-5,5,-3,3,.08,2,3,1.1,.8,.2,.1};
    validate(s);auto a=sample_surface(p,s,0,0,0);
    check(a.inside&&std::abs(a.height-2)<1e-12,"centre_initial_height");
    check(!sample_surface(p,s,5.01,0,0).inside,"outside_dry");
    check(sample_surface(p,s,5,3,0).inside,"inclusive_edge");
    for(int i=0;i<100;i++){
        double x=-4.8+i*.093,z=-2.8+i*.053,t=i*.017;
        auto v=sample_surface(p,s,x,z,t);double e=1e-5;
        double dx=(sample_surface(p,s,x+e,z,t).height-sample_surface(p,s,x-e,z,t).height)/(2*e);
        double dz=(sample_surface(p,s,x,z+e,t).height-sample_surface(p,s,x,z-e,t).height)/(2*e);
        check(std::abs(v.nx/v.ny+dx)<1e-8&&std::abs(v.nz/v.ny+dz)<1e-8,"analytic_normal");
        check(std::abs(v.nx*v.nx+v.ny*v.ny+v.nz*v.nz-1)<1e-12,"unit_normal");
        double vy=(sample_surface(p,s,x,z,t+e).height-sample_surface(p,s,x,z,t).height)/e;
        check(std::abs(vy-v.vy)<1e-6,"surface_velocity");
    }
    FluidSurface flat;auto f=sample_surface(p,flat,123,-456,10);
    check(f.inside&&f.height==2&&f.ny==1&&f.vy==0,"legacy_flat_parity");
    for(double invalid:{std::numeric_limits<double>::quiet_NaN(),std::numeric_limits<double>::infinity()}){
        bool rejected=false;auto bad=s;bad.amplitude=invalid;
        try{validate(bad);}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"invalid_profile");
    }
    bool rejected=false;try{sample_surface(p,s,0,0,-1);}catch(const std::invalid_argument&){rejected=true;}
    check(rejected,"invalid_time");
    // Large ocean fixture uses the SAME native formula. Quantify the float
    // evaluation used by the material at representative positions/times.
    FluidSurface ocean{true,-1500,1500,-1494,1506,.18,500,600,1.1,.8,0,0};validate(ocean);
    double max_error=0;
    for(double x:{-1499.,-100.,0.,13.,1499.})for(double z:{-1493.,-50.,6.,47.,1505.})for(double t:{0.,.5,2.,6.}){
        auto native=sample_surface(p,ocean,x,z,t);
        float kx=6.2831853f*500.f/3000.f,kz=6.2831853f*600.f/3000.f;
        float a=(float(x)+1500.f)*kx+float(t)*1.1f;
        float b=(float(z)+1494.f)*kz-float(t)*.8f;
        float shader=float(p.surface_y_m)+.18f*(.62f*std::sin(a)+.38f*std::sin(b));
        double error=std::abs(shader-native.height);max_error=std::max(max_error,error);
        check(native.inside&&error<.002,"ocean_float_wave_reference_under_2mm");
    }
    std::cout<<"OCEAN_FORMULA_REFERENCE_MAX_ERROR_M="<<max_error<<" (not GPU readback)\n";
    ocean.wave_model=1;validate(ocean);
    for(int i=0;i<100;i++){
        double x=-100+i*2.13,z=-43+i*.97,t=.2+i*.113,e=1e-5;
        auto n=sample_surface(p,ocean,x,z,t);
        double dx=(sample_surface(p,ocean,x+e,z,t).height-sample_surface(p,ocean,x-e,z,t).height)/(2*e);
        double dz=(sample_surface(p,ocean,x,z+e,t).height-sample_surface(p,ocean,x,z-e,t).height)/(2*e);
        double vy=(sample_surface(p,ocean,x,z,t+e).height-sample_surface(p,ocean,x,z,t-e).height)/(2*e);
        check(std::abs(n.nx/n.ny+dx)<1e-8&&std::abs(n.nz/n.ny+dz)<1e-8,"spectrum_analytic_normal");
        check(std::abs(n.vy-vy)<1e-8,"spectrum_fixed_clock_velocity");
        check(std::abs(n.height-p.surface_y_m)<=ocean.amplitude*1.15+1e-10,"spectrum_bounded_height");
    }
    rejected=false;auto bad=ocean;bad.wave_model=3;try{validate(bad);}catch(const std::invalid_argument&){rejected=true;}
    check(rejected,"unknown_spectrum_rejected");
    // Deterministic coefficient sharing is not a GPU readback claim. Verify no
    // short old 2pi/speedA loop at the same point,not mathematical aperiodicity.
    auto q=sample_surface(p,ocean,13,47,.5),r=sample_surface(p,ocean,13,47,.5+6.283185307/ocean.speed_a);
    check(std::abs(q.height-r.height)>1e-4,"no_legacy_short_phase_loop");
    FluidBed bed;bed.columns=4;bed.rows=4;bed.min_x=-120;bed.max_x=120;bed.min_z=-64;bed.max_z=64;bed.mask_depth=2;
    for(int z=0;z<4;++z)for(int x=0;x<4;++x)
        bed.heights.push_back(float(1.8+.01*(-120+80*x)+.003*(-64+128.0*z/3)));
    validate(bed);
    auto bs=sample_bed(&bed,1,2);
    check(bs.available&&std::abs(bs.height-1.816)<2e-7&&std::abs(bs.dx-.01)<1e-8&&std::abs(bs.dz-.003)<1e-8,"bed_bilinear_world_not_texel_corner");
    check(!sample_bed(&bed,121,0).available,"bed_outside_retains_source");
    auto wrong=bed;wrong.heights[0]=std::numeric_limits<float>::quiet_NaN();rejected=false;
    try{validate(wrong);}catch(const std::invalid_argument&){rejected=true;}check(rejected,"bed_nonfinite_rejected");
    ocean.wave_model=2;ocean.amplitude=.65;ocean.cycles_x=150;ocean.cycles_z=180;
    for(double wind:{0.,1.9,3.141592653589793})for(double amplitude:{0.,.65,10.}){
        ocean.wind_radians=wind;ocean.amplitude=amplitude;validate(ocean);
        for(int i=0;i<80;i++){
            double x=-15+i*.321,z=-23+i*.217,t=.3+i*.173,e=1e-5;
            auto gp=gerstner_point(ocean,x,z,t);
            auto queried=sample_surface(p,ocean,gp.x,gp.z,t);
            check(std::abs(queried.height-p.surface_y_m-gp.h)<1e-7,"inverse_particle_label_to_world_query");
            check(gp.jxx>.349&&gp.jzz>.349&&gp.jxx*gp.jzz-gp.jxz*gp.jxz>.12,"bounded_chop_no_fold");
            auto n=sample_surface(p,ocean,x,z,t,&bed);
            double hx=(sample_surface(p,ocean,x+e,z,t,&bed).height-sample_surface(p,ocean,x-e,z,t,&bed).height)/(2*e);
            double hz=(sample_surface(p,ocean,x,z+e,t,&bed).height-sample_surface(p,ocean,x,z-e,t,&bed).height)/(2*e);
            double ht=(sample_surface(p,ocean,x,z,t+e,&bed).height-sample_surface(p,ocean,x,z,t-e,&bed).height)/(2*e);
            check(std::abs(hx+n.nx/n.ny)<1e-6&&std::abs(hz+n.nz/n.ny)<1e-6,"bed_mask_and_inverse_normal");
            check(std::abs(ht-(n.vy-hx*n.vx-hz*n.vz))<1e-6,"eulerian_height_vs_particle_velocity");
        }
    }
    check(!sample_surface(p,ocean,100,0,1,&bed).inside,"bed_dry_side_not_buoyant");
    auto noBed=sample_surface(p,ocean,500,0,1),outsideBed=sample_surface(p,ocean,500,0,1,&bed);
    check(noBed.height==outsideBed.height,"missing_bed_coverage_source_field");
    auto runup=bed;
    runup.runup_blend_m=.55;
    validate(runup);
    for(double width:{0.,.2,.55,2.}){
        for(int i=-160;i<=160;++i){
            double d=i*.016,slope=0,l=0,r=0,e=1e-6;
            double effective=solumWaterWetDepth(d,width,slope);
            float fs=0,fd=shader_precision::solumWaterWetDepth(float(d),float(width),fs);
            check(std::abs(fd-effective)<6e-7&&std::abs(fs-slope)<6e-7,"runup_shared_float_reference");
            if(width==0||std::abs(d)>=width)
                check(effective==std::max(d,0.),"runup_keeps_source_outside_shore_band");
            if(width>0){
                double lo=solumWaterWetDepth(d-e,width,l),hi=solumWaterWetDepth(d+e,width,r);
                check(std::abs((hi-lo)/(2*e)-slope)<2e-6,"runup_continuous_depth_slope");
            }
        }
    }
    for(double width:{-1.,2.1,std::numeric_limits<double>::quiet_NaN()}){
        auto invalid=runup;invalid.runup_blend_m=width;rejected=false;
        try{validate(invalid);}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"invalid_runup_width_rejected");
    }
    ocean.amplitude=.65;
    int covered=0,retreated=0;double max_film=0;
    for(int i=1;i<=480;++i){
        const double x=20.5,z=0,t=i/60.0,e=1e-4;
        auto ground=sample_bed(&bed,x,z);
        auto open=sample_surface(p,ocean,x,z,t);
        auto before=sample_surface(p,ocean,x,z,t,&bed);
        auto after=sample_surface(p,ocean,x,z,t,&runup);
        check(ground.height>p.surface_y_m&&!before.inside,"source_edge_pinned_at_mean_level");
        check(!after.inside||open.height>p.surface_y_m,"runup_only_wets_during_above_mean_phase");
        if(after.inside){++covered;max_film=std::max(max_film,after.height-ground.height);}
        else ++retreated;
        double hx=(sample_surface(p,ocean,x+e,z,t,&runup).height-sample_surface(p,ocean,x-e,z,t,&runup).height)/(2*e);
        double hz=(sample_surface(p,ocean,x,z+e,t,&runup).height-sample_surface(p,ocean,x,z-e,t,&runup).height)/(2*e);
        double ht=(sample_surface(p,ocean,x,z,t+e,&runup).height-sample_surface(p,ocean,x,z,t-e,&runup).height)/(2*e);
        check(std::abs(hx+after.nx/after.ny)<1e-6&&std::abs(hz+after.nz/after.ny)<1e-6,
            "runup_normal_follows_same_surface");
        check(std::abs(ht-(after.vy-hx*after.vx-hz*after.vz))<1e-6,"runup_velocity_follows_same_surface");
        check(sample_surface(p,ocean,-100,0,t,&bed).height==sample_surface(p,ocean,-100,0,t,&runup).height
            &&!sample_surface(p,ocean,100,0,t,&runup).inside,"runup_deep_and_dry_boundaries");
    }
    check(covered>0&&retreated>0,"runup_wets_and_retreats_at_originally_dry_probe");
    ocean.amplitude=0;
    check(!sample_surface(p,ocean,20.5,0,1,&runup).inside,"runup_flat_surface_does_not_add_water");
    std::cout<<"RUNUP_ORIGINALLY_DRY_PROBE wet="<<covered<<" dry="<<retreated
        <<" max_film_m="<<max_film<<" (host numerical proof)\n";
    std::cout<<"FLUID_SURFACE_PASS checks="<<checks<<"\n";
}
