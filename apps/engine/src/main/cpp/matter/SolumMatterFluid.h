#pragma once
#include "SolumMatterCore.h"
#include <vector>

namespace solum::matter {
#define SOLUM_WET_INLINE inline
#define SOLUM_WET_REAL double
#define SOLUM_WET_OUT double&
#include "SolumWaterWetDepth.inc"
#undef SOLUM_WET_OUT
#undef SOLUM_WET_REAL
#undef SOLUM_WET_INLINE
// Authored, sealed, concentric box. wall_m==0 means certified solid. Full contents
// are entrained homogeneous payload; partial fill/sloshing/open cavities are NOT supported.
struct BoxConstruction {
    double outer_volume_m3, material_volume_m3, cavity_volume_m3, mass_kg;
    std::array<double,3> inertia_kg_m2;
};
inline BoxConstruction box_construction(float hx,float hy,float hz,double material_density,
        float wall_m,bool full,double contents_density) {
    double outer=box_volume(hx,hy,hz);
    require(std::isfinite(material_density)&&material_density>0,"CONSTRUCTION_DENSITY_INVALID");
    require(std::isfinite(wall_m)&&wall_m>=0,"WALL_INVALID");
    require(std::isfinite(contents_density)&&contents_density>0,"CONTENTS_DENSITY_INVALID");
    const bool shell=wall_m>0;
    require(shell||!full,"SOLID_HAS_NO_CAVITY");
    require(!shell||wall_m<std::min({hx,hy,hz}),"WALL_EXCEEDS_ENVELOPE");
    double ix=shell?double(hx)-wall_m:0,iy=shell?double(hy)-wall_m:0,iz=shell?double(hz)-wall_m:0;
    double cavity=8*ix*iy*iz;
    double material=outer-cavity;
    double material_mass=material_density*material;
    double contents_mass=full?contents_density*cavity:0;
    BoxConstruction out {outer,material,cavity,material_mass+contents_mass,{}};
    // I_shell = I_outer - I_cavity, not a solid-box approximation at shell mass.
    std::array<double,3> h {hx,hy,hz},inner {ix,iy,iz};
    for(int axis=0;axis<3;++axis){
        int a=(axis+1)%3,b=(axis+2)%3;
        out.inertia_kg_m2[axis]=(material_density*outer*(h[a]*h[a]+h[b]*h[b])
            +(contents_mass-material_density*cavity)*(inner[a]*inner[a]+inner[b]*inner[b]))/3;
        require(std::isfinite(out.inertia_kg_m2[axis])&&out.inertia_kg_m2[axis]>0,
            "CONSTRUCTION_INERTIA_INVALID");
    }
    require(std::isfinite(out.mass_kg)&&out.mass_kg>0&&material>0,"CONSTRUCTION_MASS_INVALID");
    return out;
}
struct FluidPlane {
    double surface_y_m=0,density_kg_m3=1000;
    float linear_drag=.5f,angular_drag=.05f;
};
// Optional finite surface of the SAME Matter fluid. No solver, clock or renderer
// ownership here. SI units; caller supplies the current fixed-step simulation time.
struct FluidSurface {
    bool bounded=false;
    double min_x=-1e6,max_x=1e6,min_z=-1e6,max_z=1e6;
    double amplitude=0,cycles_x=1,cycles_z=1,speed_a=1,speed_b=1;
    double flow_x=0,flow_z=0;
    int wave_model=0; //0 legacy,1 vertical spectrum,2 bounded choppy Gerstner.
    double wind_radians=0;
};
// Authored bed-height data,not another fluid solver. Cold replacement validates
// the complete grid before publishing. Native queries and render use these SAME
// SI samples/bounds. Outside its coverage retains the unattenuated SOURCE field.
struct FluidBed {
    unsigned columns=0,rows=0;
    double min_x=0,max_x=0,min_z=0,max_z=0,mask_depth=2;
    std::vector<float> heights;
    double runup_blend_m=0;
    bool empty()const{return heights.empty();}
};
struct FluidBedSample {bool available;double height,dx,dz;};
inline void validate(const FluidBed& b){
    require(b.columns>=2&&b.columns<=512&&b.rows>=2&&b.rows<=512
        &&b.heights.size()==size_t(b.columns)*b.rows,"FLUID_BED_SIZE_INVALID");
    for(double v:{b.min_x,b.max_x,b.min_z,b.max_z,b.mask_depth})
        require(std::isfinite(v)&&std::abs(v)<=1e6,"FLUID_BED_RANGE_INVALID");
    require(b.max_x>b.min_x&&b.max_z>b.min_z&&b.mask_depth>=.01,"FLUID_BED_BOUNDS_INVALID");
    require(std::isfinite(b.runup_blend_m)&&b.runup_blend_m>=0&&b.runup_blend_m<=2,
        "FLUID_BED_RUNUP_BLEND_INVALID");
    for(float y:b.heights)require(std::isfinite(y)&&std::abs(y)<=1e6,"FLUID_BED_HEIGHT_INVALID");
}
inline FluidBedSample sample_bed(const FluidBed* b,double x,double z){
    if(!b||b->empty()||x<b->min_x||x>b->max_x||z<b->min_z||z>b->max_z)
        return {false,0,0,0};
    double sx=(b->columns-1)/(b->max_x-b->min_x),sz=(b->rows-1)/(b->max_z-b->min_z);
    double u=(x-b->min_x)*sx,v=(z-b->min_z)*sz;
    unsigned ix=std::min(unsigned(u),b->columns-2),iz=std::min(unsigned(v),b->rows-2);
    double a=u-ix,c=v-iz;
    double h00=b->heights[iz*b->columns+ix],h10=b->heights[iz*b->columns+ix+1];
    double h01=b->heights[(iz+1)*b->columns+ix],h11=b->heights[(iz+1)*b->columns+ix+1];
    return {true,(1-c)*((1-a)*h00+a*h10)+c*((1-a)*h01+a*h11),
        sx*((1-c)*(h10-h00)+c*(h11-h01)),sz*((1-a)*(h01-h00)+a*(h11-h10))};
}
inline constexpr std::array<std::array<double,7>,8> water_waves={{
#define SOLUM_WAVE(DX,DZ,F,R,W,P,M) {{DX,DZ,F,R,W,P,M}},
#include "SolumWaterSpectrum.inc"
#undef SOLUM_WAVE
}};
struct FluidSurfaceSample {
    bool inside;
    double height,nx,ny,nz,vx,vy,vz;
};
inline void validate(const FluidSurface& s) {
    for(double v:{s.min_x,s.max_x,s.min_z,s.max_z,s.amplitude,s.cycles_x,
            s.cycles_z,s.speed_a,s.speed_b,s.flow_x,s.flow_z})
        require(std::isfinite(v)&&std::abs(v)<=1e6,"FLUID_SURFACE_NONFINITE_OR_RANGE");
    require(s.max_x>s.min_x&&s.max_z>s.min_z,"FLUID_SURFACE_BOUNDS_INVALID");
    require(s.amplitude>=0&&s.amplitude<=10&&s.cycles_x>0&&s.cycles_z>0,
        "FLUID_SURFACE_WAVE_INVALID");
    require(s.wave_model>=0&&s.wave_model<=2,"FLUID_SURFACE_MODEL_UNSUPPORTED");
    require(std::isfinite(s.wind_radians)&&std::abs(s.wind_radians)<=6.28318530718
        &&(s.wave_model==2||s.wind_radians==0),"FLUID_WIND_INVALID");
}
struct GerstnerPoint {
    double x,z,h,jxx,jxz,jzz,hx,hz,vx,vy,vz;
};
inline double water_chop(const FluidSurface&s,double base){
    double slope=0;for(const auto&w:water_waves)slope+=s.amplitude*w[4]*base*w[2];
    // Symmetric horizontal Jacobian eigenvalues >=.35,even at max amplitude.
    return .65/std::max(1.0,slope);
}
inline GerstnerPoint gerstner_point(const FluidSurface&s,double x,double z,double t){
    constexpr double tau=6.2831853071795864769;
    double base=tau*std::sqrt(s.cycles_x*s.cycles_z/((s.max_x-s.min_x)*(s.max_z-s.min_z)));
    double omega=std::sqrt(9.80665*base),chop=water_chop(s,base);
    double cs=std::cos(s.wind_radians),sn=std::sin(s.wind_radians);
    double px=x-(s.min_x+s.max_x)*.5,pz=z-(s.min_z+s.max_z)*.5;
    GerstnerPoint p{x,z,0,1,0,1,0,0,0,0,0};
    for(const auto&w:water_waves){
        double dx=cs*w[0]-sn*w[1],dz=sn*w[0]+cs*w[1],k=base*w[2],a=s.amplitude*w[4];
        double speed=omega*w[3]*(s.speed_a+(s.speed_b-s.speed_a)*w[6]);
        double phase=k*(dx*px+dz*pz)-speed*t+w[5],si=std::sin(phase),co=std::cos(phase);
        p.x-=chop*a*si*dx;p.z-=chop*a*si*dz;p.h+=a*co;
        double j=-chop*a*k*co;p.jxx+=j*dx*dx;p.jxz+=j*dx*dz;p.jzz+=j*dz*dz;
        p.hx-=a*k*si*dx;p.hz-=a*k*si*dz;
        p.vx+=chop*a*speed*co*dx;p.vz+=chop*a*speed*co*dz;p.vy+=a*speed*si;
    }
    return p;
}
// Same two-wave profile as existing SolumWaterSurfaceProfile. Bounds are
// inclusive; outside is dry. A tangent-plane body query is not clipped-volume
// integration across a shoreline and must not be presented as one.
inline FluidSurfaceSample sample_surface(const FluidPlane& f,const FluidSurface& s,
        double x,double z,double seconds,const FluidBed* bed=nullptr) {
    require(std::isfinite(x)&&std::isfinite(z)&&std::isfinite(seconds)&&seconds>=0,
        "FLUID_QUERY_NONFINITE_OR_TIME");
    bool inside=!s.bounded||(x>=s.min_x&&x<=s.max_x&&z>=s.min_z&&z<=s.max_z);
    constexpr double tau=6.2831853071795864769;
    double kx=tau*s.cycles_x/(s.max_x-s.min_x),kz=tau*s.cycles_z/(s.max_z-s.min_z);
    if(s.wave_model==2){
        // Inverse horizontal query: physics asks at a world XZ,not the original
        // particle label. Bounded Newton solve of the positive-definite map.
        double qx=x,qz=z;
        for(int i=0;i<8;++i){
            auto p=gerstner_point(s,qx,qz,seconds);double ex=p.x-x,ez=p.z-z;
            if(std::max(std::abs(ex),std::abs(ez))<1e-9)break;
            double det=p.jxx*p.jzz-p.jxz*p.jxz;
            qx-=(p.jzz*ex-p.jxz*ez)/det;qz-=(p.jxx*ez-p.jxz*ex)/det;
        }
        auto p=gerstner_point(s,qx,qz,seconds);
        require(std::max(std::abs(p.x-x),std::abs(p.z-z))<1e-5,"FLUID_GERSTNER_INVERSE_FAILED");
        double det=p.jxx*p.jzz-p.jxz*p.jxz;
        double hx=(p.jzz*p.hx-p.jxz*p.hz)/det,hz=(p.jxx*p.hz-p.jxz*p.hx)/det;
        const auto b=sample_bed(bed,x,z);double mask=1,mx=0,mz=0;
        if(b.available){
            double slope=0,depth=solumWaterWetDepth(f.surface_y_m-b.height,bed->runup_blend_m,slope);
            double e=std::exp(-depth/(bed->mask_depth*.5));
            mask=1-e;
            if(slope>0){double m=-e/(bed->mask_depth*.5)*slope;mx=m*b.dx;mz=m*b.dz;}
        }
        // Velocity of the water particle evaluated at the requested world XZ.
        // Include its motion along the bed mask;dH/dt at fixed XZ is instead
        // vy-gradient(H).horizontalVelocity (checked independently below).
        double vy=mask*p.vy+p.h*(mx*p.vx+mz*p.vz);
        hx=mask*hx+p.h*mx;hz=mask*hz+p.h*mz;
        double inv=1/std::sqrt(1+hx*hx+hz*hz),height=f.surface_y_m+mask*p.h;
        return {inside&&(!b.available||height>b.height),height,-hx*inv,inv,-hz*inv,
            s.flow_x+p.vx,vy,s.flow_z+p.vz};
    }
    if(s.wave_model==1){
        // Fixed8 terms, no allocation/history/texture/JNI in a body query.
        // One base wavelength and deep-water dispersion, not uniform scrolling
        // or a short two-sine loop. Small Stokes harmonic sharpens the crests.
        double base=std::sqrt(kx*kz),omega=std::sqrt(9.80665*base);
        double px=x-(s.min_x+s.max_x)*.5,pz=z-(s.min_z+s.max_z)*.5;
        double height=0,dx=0,dz=0,vy=0;
        for(const auto& w:water_waves){
            double ax=base*w[2]*w[0],az=base*w[2]*w[1];
            double speed=omega*w[3]*(s.speed_a+(s.speed_b-s.speed_a)*w[6]);
            double phase=px*ax+pz*az-seconds*speed+w[5];
            double sn=std::sin(phase),cs=std::cos(phase),amp=s.amplitude*w[4];
            height+=amp*(cs+.15*(2*cs*cs-1));
            double derivative=-amp*sn*(1+.6*cs);
            dx+=derivative*ax;dz+=derivative*az;vy-=derivative*speed;
        }
        double inv=1/std::sqrt(1+dx*dx+dz*dz);
        return {inside,f.surface_y_m+height,-dx*inv,inv,-dz*inv,s.flow_x,vy,s.flow_z};
    }
    double a=(x-s.min_x)*kx+seconds*s.speed_a,b=(z-s.min_z)*kz-seconds*s.speed_b;
    double dx=s.amplitude*.62*std::cos(a)*kx,dz=s.amplitude*.38*std::cos(b)*kz;
    double inv=1/std::sqrt(1+dx*dx+dz*dz);
    return {inside,f.surface_y_m+s.amplitude*(.62*std::sin(a)+.38*std::sin(b)),
        -dx*inv,inv,-dz*inv,s.flow_x,
        s.amplitude*(.62*std::cos(a)*s.speed_a-.38*std::cos(b)*s.speed_b),s.flow_z};
}
inline void validate(const FluidPlane& f) {
    require(std::isfinite(f.surface_y_m)&&std::abs(f.surface_y_m)<=1e6,"FLUID_SURFACE_INVALID");
    require(std::isfinite(f.density_kg_m3)&&f.density_kg_m3>0&&f.density_kg_m3<=1e6,
        "FLUID_DENSITY_INVALID");
    require(std::isfinite(f.linear_drag)&&f.linear_drag>=0&&f.linear_drag<=10
        &&std::isfinite(f.angular_drag)&&f.angular_drag>=0&&f.angular_drag<=10,"FLUID_DRAG_INVALID");
}
inline double buoyancy_factor(double fluid_density,double envelope_volume,double actual_mass) {
    require(std::isfinite(fluid_density)&&fluid_density>0&&std::isfinite(envelope_volume)
        &&envelope_volume>0&&std::isfinite(actual_mass)&&actual_mass>0,"BUOYANCY_INPUT_INVALID");
    double factor=fluid_density*envelope_volume/actual_mass;
    require(std::isfinite(factor)&&factor>0&&factor<=1e6,"BUOYANCY_FACTOR_UNREPRESENTABLE");
    return factor;
}
} // namespace solum::matter
