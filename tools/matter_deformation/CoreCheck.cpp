#include "../../apps/engine/src/main/cpp/matter/SolumMatterDeformation.h"
#include <iostream>
using namespace solum::matter;
int main(){
    int n=0;auto check=[&](bool ok,const char* name){if(!ok)throw std::runtime_error(name);n++;};
    for(auto p:kSheetExamples){validate(p);check(bending_rigidity(p)>0,"positive_stiffness");}
    auto p=kSheetExamples[1];p.yield_strain=.001;p.fracture_strain=.1;
    auto s=update_hinge(p,{},.01,0,.2,1.0/60);check(s.rest_angle==0,"below_yield");
    s=update_hinge(p,{},.6,0,.2,1.0/60);check(s.rest_angle>0&&s.rest_angle<.6,"yield_permanent_reference");
    check(s.plastic_work_j>0,"plastic_dissipation");
    auto neg=update_hinge(p,{},-.6,0,.2,1.0/60);check(neg.rest_angle<0,"signed_plasticity");
    auto b=update_hinge(kSheetExamples[2],{},1,0,.2,1.0/60);check(b.broken,"brittle_failure");
    check(update_hinge(kSheetExamples[2],b,0,0,.2,1.0/60).broken,"no_healing");
    check(!crack_can_propagate(kSheetExamples[2],0,.2),"no_unloaded_propagation");
    check(crack_can_propagate(kSheetExamples[2],.0001,.2),"loaded_brittle_crack_tip");
    check(!crack_can_propagate(kSheetExamples[1],.0001,.2),"toughness_independent_of_modulus");
    b=update_hinge(p,{},0,.2,.2,1.0/60);check(b.broken,"opening_failure");
    auto thicker=p;thicker.thickness*=2;check(std::abs(bending_rigidity(thicker)/bending_rigidity(p)-8)<1e-10,"thickness_cubed");
    check(std::abs(angle_difference(-3.13,3.13))<.024,"angle_wrap_not_full_rotation");
    check(std::abs(hinge_stiffness(p,.2,.1)/bending_rigidity(p)-2)<1e-10,"dual_geometry_weight");
    check(plastic_rest_length(p,.2,.2001,1./60)==.2,"membrane_below_yield");
    double stretched=plastic_rest_length(p,.2,.22,1./60);
    check(stretched>.2&&stretched<.22,"membrane_tensile_yield");
    double compressed=plastic_rest_length(p,.2,.18,1./60);
    check(compressed<.2&&compressed>.18,"membrane_compressive_yield");
    auto weighted=update_hinge(p,{},.6,0,.2,1./60,2);
    check(std::abs(weighted.plastic_work_j/s.plastic_work_j-2)<1e-10,"work_matches_solver_geometry");
    for(double E:{0.,-1.,std::numeric_limits<double>::infinity()}){
        bool rejected=false;try{auto bad=p;bad.young_modulus=E;validate(bad);}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"invalid_modulus");
    }
    std::cout<<"DEFORMATION_CORE_PASS checks="<<n<<"\n";
}
