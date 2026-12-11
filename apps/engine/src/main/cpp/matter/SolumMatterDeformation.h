#pragma once
#include "SolumMatterCore.h"

namespace solum::matter {
// Thin-sheet, discrete hinge approximation. SI: E Pa, density kg/m3, thickness m.
// Authoring values are explicit; no material-name or effect-name branching.
struct DeformationProfile {
    double density, young_modulus, poisson, thickness, yield_strain, fracture_strain;
    double plastic_rate=25;
    double fracture_toughness=1e8; // Pa*sqrt(m), mode-I crack-tip approximation, geometry factor Y=1.
};
inline void validate(const DeformationProfile& p) {
    require(std::isfinite(p.density)&&p.density>0&&p.density<=1e5,"DEFORM_DENSITY");
    require(std::isfinite(p.young_modulus)&&p.young_modulus>=1e3&&p.young_modulus<=1e13,"DEFORM_YOUNG_MODULUS");
    require(std::isfinite(p.poisson)&&p.poisson>=0&&p.poisson<.49,"DEFORM_POISSON");
    require(std::isfinite(p.thickness)&&p.thickness>=1e-5&&p.thickness<=.1,"DEFORM_THICKNESS");
    require(std::isfinite(p.yield_strain)&&p.yield_strain>0&&std::isfinite(p.fracture_strain)
        &&p.fracture_strain>0,"DEFORM_STRAIN_LIMIT");
    require(std::isfinite(p.plastic_rate)&&p.plastic_rate>=0&&p.plastic_rate<=1000,"DEFORM_PLASTIC_RATE");
    require(std::isfinite(p.fracture_toughness)&&p.fracture_toughness>0,"DEFORM_FRACTURE_TOUGHNESS");
}
inline double bending_rigidity(const DeformationProfile& p) {
    validate(p);return p.young_modulus*p.thickness*p.thickness*p.thickness/(12*(1-p.poisson*p.poisson));
}
struct HingeState { double rest_angle=0,plastic_work_j=0;bool broken=false; };
inline double angle_difference(double a,double b){
    return std::remainder(a-b,2*3.14159265358979323846);
}
// Barycentric dual width of the two adjacent triangles. Same geometric weight
// must be used for solver stiffness, curvature/yield and dissipated energy.
inline double hinge_stiffness(const DeformationProfile& p,double edge,double dual_width){
    require(std::isfinite(edge)&&edge>0&&std::isfinite(dual_width)&&dual_width>0,"DEFORM_HINGE_GEOMETRY");
    return bending_rigidity(p)*edge/dual_width;
}
inline bool crack_can_propagate(const DeformationProfile& p,double elastic_surface_strain,double crack_length){
    // Sub-grid LEFM estimate. Not a calibrated FEM stress-intensity solution.
    return crack_length>0&&elastic_surface_strain>=0&&
        p.young_modulus*elastic_surface_strain*std::sqrt(3.141592653589793*crack_length)>=p.fracture_toughness;
}
// Called at a joined, safe simulation boundary. Angle/strain come from actual solver geometry.
inline HingeState update_hinge(const DeformationProfile& p,HingeState state,double angle,
        double opening_strain,double spacing,double dt,double geometry_weight=1) {
    require(std::isfinite(angle)&&std::abs(angle)<=3.142&&std::isfinite(opening_strain)
        &&opening_strain>=0&&std::isfinite(spacing)&&spacing>0&&std::isfinite(dt)&&dt>0&&dt<=.1,
        "DEFORM_HINGE_INPUT");
    require(std::isfinite(geometry_weight)&&geometry_weight>0,"DEFORM_HINGE_WEIGHT");
    if(state.broken)return state;
    double delta=angle_difference(angle,state.rest_angle);
    double strain=std::max(opening_strain,p.thickness*std::abs(delta)/(2*spacing));
    if(strain>=p.fracture_strain){state.broken=true;return state;}
    double yield_angle=2*spacing*p.yield_strain/p.thickness;
    if(std::abs(delta)>yield_angle){
        double correction=std::copysign((std::abs(delta)-yield_angle)*(-std::expm1(-p.plastic_rate*dt)),delta);
        double before=delta;state.rest_angle+=correction;delta-=correction;
        state.rest_angle=std::remainder(state.rest_angle,2*3.14159265358979323846);
        state.plastic_work_j+=.5*bending_rigidity(p)*geometry_weight*(before*before-delta*delta);
    }
    return state;
}
// Scalar bar plasticity for the declared discrete membrane approximation.
// Rest length changes only beyond yield. No resetting vertices/velocities.
inline double plastic_rest_length(const DeformationProfile& p,double rest,double length,double dt){
    require(std::isfinite(rest)&&rest>0&&std::isfinite(length)&&length>0&&std::isfinite(dt)&&dt>0&&dt<=.1,
        "DEFORM_MEMBRANE_INPUT");
    double elastic=length/rest-1;
    if(std::abs(elastic)<=p.yield_strain)return rest;
    double target=length/(1+std::copysign(std::min(p.yield_strain,.49),elastic));
    return rest+(target-rest)*(-std::expm1(-p.plastic_rate*dt));
}
// Demonstration presets: bounded sheet experiments, NOT certified measured substances.
inline constexpr std::array<DeformationProfile,3> kSheetExamples {{
    {1000,20e6,.35,.012,10,20,25,1e8},
    {2700,70e9,.33,.001,.0006,.08,35,25e6},
    {2500,70e9,.22,.002,.1,.0007,25,.75e6}
}};
} // namespace solum::matter
