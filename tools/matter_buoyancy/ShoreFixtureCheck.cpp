#include "../../apps/engine/src/main/cpp/matter/SolumMatterFluid.h"
#include <iostream>

using namespace solum::matter;

static double smooth(double a,double b,double p){
    double s=std::clamp((p-a)/(b-a),0.,1.);return s*s*(3-2*s);
}

int main(){
    FluidPlane plane;
    FluidBed bed;
    FluidSurface s;
    std::cin>>bed.columns>>bed.rows>>plane.surface_y_m>>bed.runup_blend_m
        >>bed.min_x>>bed.max_x>>bed.min_z>>bed.max_z>>bed.mask_depth
        >>s.min_x>>s.max_x>>s.min_z>>s.max_z>>s.amplitude>>s.cycles_x>>s.cycles_z
        >>s.speed_a>>s.speed_b>>s.flow_x>>s.flow_z>>s.wave_model>>s.wind_radians;
    if(!std::cin||bed.columns!=256||bed.rows!=256||s.wave_model!=2||bed.runup_blend_m<=0)
        throw std::runtime_error("SHORE_FIXTURE_HEADER_INVALID");
    bed.heights.resize(size_t(bed.columns)*bed.rows);
    for(float& height:bed.heights)std::cin>>height;
    if(!std::cin)throw std::runtime_error("SHORE_FIXTURE_GRID_TRUNCATED");
    s.bounded=true;validate(plane);validate(bed);validate(s);
    auto old=bed;old.runup_blend_m=0;
    int probes=0,wet=0,receded=0,retained=0,sourceWet=0,retainedWithoutContact=0;
    double maxFilm=0,maxAdvance=0,peakFoamDriver=0;
    constexpr double ages[]{0,.19,.43,.78},memory[]{1,.86,.64,.35};
    for(double z:{-18.,-9.,0.,9.,18.}) {
        double lo=-40,hi=10;
        for(int i=0;i<30;++i){
            double mid=(lo+hi)*.5;
            if(sample_bed(&bed,mid,z).height>plane.surface_y_m)lo=mid;
            else hi=mid;
        }
        double stillEdge=(lo+hi)*.5;
        for(int d=1;d<=20;++d){
            double advance=d*.05,x=stillEdge-advance;
            auto ground=sample_bed(&bed,x,z);
            if(!ground.available||ground.height<=plane.surface_y_m)
                throw std::runtime_error("SHORE_PROBE_NOT_ON_DRY_SAND");
            const double depth=plane.surface_y_m-ground.height;
            double ds=0,mask=-std::expm1(-solumWaterWetDepth(depth,bed.runup_blend_m,ds)/(bed.mask_depth*.5));
            bool wasWet=false,everWet=false;
            for(int tick=0;tick<=540;++tick){
                double time=tick/60.;
                auto source=sample_surface(plane,s,x,z,time,&old);
                auto sample=sample_surface(plane,s,x,z,time,&bed);
                double film=sample.height-ground.height,wetness=0;
                for(int i=0;i<4;++i) {
                    // Shader approximation uses original label near shore:
                    // check if its trail persists after actual native retreat.
                    double past=depth+mask*gerstner_point(s,x,z,std::max(0.,time-ages[i])).h;
                    wetness=std::max(wetness,smooth(.001,.022,past)*memory[i]);
                }
                ++probes;sourceWet+=source.inside;wet+=sample.inside;
                if(sample.inside){
                    everWet=true;maxFilm=std::max(maxFilm,film);maxAdvance=std::max(maxAdvance,advance);
                }else if(wasWet)++receded;
                if(!sample.inside&&wetness>.18) {
                    if(everWet)++retained;else ++retainedWithoutContact;
                }
                double gate=smooth(.004,.026,film)*(1-smooth(.32,1.05,film));
                if(!sample.inside&&gate!=0)throw std::runtime_error("SHORE_FOAM_ON_DRY_SAND");
                auto p=gerstner_point(s,x,z,time);
                double compression=1-(p.jxx*p.jzz-p.jxz*p.jxz);
                peakFoamDriver=std::max(peakFoamDriver,gate*smooth(.035,.22,compression));
                wasWet=sample.inside;
            }
        }
    }
    if(sourceWet!=0||wet==0||receded==0||retained==0||maxAdvance<.25||peakFoamDriver<.25)
        throw std::runtime_error("SHORE_CREST_CONTACT_OR_DECAY_MISSING");
    std::cout<<"SHORE_FIXTURE_HOST_PASS samples="<<probes<<" source_wet="<<sourceWet
        <<" surf_wet="<<wet<<" wet_to_dry_crossings="<<receded<<" peak_film_m="<<maxFilm
        <<" sampled_landward_advance_m="<<maxAdvance<<" wet_sand_after_retreat_samples="<<retained
        <<" approximate_wet_before_first_native_contact_samples="<<retainedWithoutContact
        <<" peak_foam_driver="<<peakFoamDriver<<"\n";
}
